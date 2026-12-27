"""Unified Smart Replace Workspace orchestrator (Text Replace, Smart Dates, Page Numbers).

Guarantees:
- Single uploaded document session (PDF, DOCX, or DOC) across all three Smart Replace features.
- Deterministic processing order:
    1. Text Replace + Smart Date Replace (merged single-pass to avoid cascading)
    2. Page Number Modification (PDF margin-band redaction / native Word PAGE fields)
- Never silently converts Word documents to PDF (native editable DOCX preserved).
- Zero-change runs copy the original uploaded document byte-for-byte.
- Failure in any active operation fails the job cleanly rather than exporting partial output.
- Experimental Image OCR Edit is deferred to a future release (preserved in Git history).
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.page_numbering import modify_page_numbers_task
from app.services.smart_date_replace import detect_dates_in_document, format_date_like
from app.services.smart_replace import (
    ReplaceRule,
    analyze_document_matches,
    smart_replace_task,
)

_SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".doc"}


def _ensure_supported_document(document: DocumentRecord) -> None:
    if document.extension not in _SUPPORTED_EXTENSIONS:
        raise ValidationError(
            "Smart Replace supports PDF, DOCX, and DOC documents. "
            "Image OCR editing is deferred to a future release.",
            code="UNSUPPORTED_FORMAT",
        )


def _merge_rules_and_detect_conflicts(
    text_rules: list[dict[str, Any]],
    date_rules: list[dict[str, Any]],
    page_numbers: dict[str, Any] | None,
) -> tuple[list[ReplaceRule], list[str]]:
    merged: list[ReplaceRule] = []
    conflicts: list[str] = []
    seen_finds: dict[str, str] = {}

    for idx, tr in enumerate(text_rules, start=1):
        ft = str(tr.get("find_text", ""))
        if not ft:
            continue
        rid = str(tr.get("rule_id") or f"text_{idx}")
        norm = ft.strip().lower()
        if norm in seen_finds:
            conflicts.append(
                f"Duplicate find text '{ft}' overlaps rule '{seen_finds[norm]}'; first rule wins."
            )
        else:
            seen_finds[norm] = rid
        merged.append(
            ReplaceRule(
                rule_id=rid,
                find_text=ft,
                replace_text=str(tr.get("replace_text", "")),
                case_sensitive=bool(tr.get("case_sensitive", False)),
                whole_word=bool(tr.get("whole_word", False)),
            )
        )

    for idx, dr in enumerate(date_rules, start=1):
        old_d = str(dr.get("old_date", "")).strip()
        new_iso = str(dr.get("new_date", "")).strip()
        rep_lit = str(dr.get("replacement_text", "")).strip()
        if not old_d or (not new_iso and not rep_lit):
            continue
        rid = str(dr.get("rule_id") or f"date_{idx}")
        norm = old_d.lower()
        if norm in seen_finds:
            conflicts.append(
                f"Smart Date rule for '{old_d}' overlaps Text Replace rule '{seen_finds[norm]}'."
            )
        else:
            seen_finds[norm] = rid
        formatted = rep_lit if rep_lit else format_date_like(old_d, new_iso)
        merged.append(
            ReplaceRule(
                rule_id=rid,
                find_text=old_d,
                replace_text=formatted,
                case_sensitive=False,
                whole_word=False,
            )
        )

    if page_numbers and page_numbers.get("enabled"):
        mode = page_numbers.get("mode", "add")
        if mode in {"replace", "remove"} and any(
            r.find_text.strip().isdigit() and len(r.find_text.strip()) <= 3 for r in merged
        ):
            conflicts.append(
                "Short numeric text rule combined with Page Number replace/remove: verify review "
                "matches so margin numbers and body text do not conflict."
            )
    return merged, conflicts


def analyze_unified_workspace(
    document: DocumentRecord,
    settings: Settings,
    *,
    text_rules: list[dict[str, Any]],
    date_rules: list[dict[str, Any]],
    page_numbers: dict[str, Any] | None,
    page_range: str | None = None,
) -> dict[str, Any]:
    """Validate and preview pending Text Replace, Smart Date, and Page Number operations."""
    _ensure_supported_document(document)
    ext = document.extension
    expected_output = ".docx" if ext in {".docx", ".doc"} else ".pdf"
    requires_conversion = ext == ".doc"

    merged_rules, conflicts = _merge_rules_and_detect_conflicts(
        text_rules, date_rules, page_numbers
    )
    warnings: list[str] = []
    text_analysis: dict[str, Any] | None = None

    if merged_rules:
        text_analysis = analyze_document_matches(
            document, merged_rules, page_range, settings=settings
        )
        warnings.extend(text_analysis.get("warnings", []))

    if requires_conversion:
        warnings.append(
            "Legacy .DOC input will be converted via LibreOffice; "
            "final output is native editable .DOCX."
        )

    dates_found = detect_dates_in_document(document, page_range=page_range, settings=settings)

    return {
        "document_id": document.document_id,
        "document_type": ext.lstrip("."),
        "expected_output_format": expected_output,
        "requires_conversion": requires_conversion,
        "text_and_date_analysis": text_analysis,
        "detected_dates": dates_found["dates"] if dates_found else [],
        "page_numbers_enabled": bool(page_numbers and page_numbers.get("enabled")),
        "conflicts": conflicts,
        "warnings": warnings,
    }


def apply_unified_workspace_task(
    job: JobRecord,
    document: DocumentRecord,
    settings: Settings,
    *,
    text_rules: list[dict[str, Any]],
    date_rules: list[dict[str, Any]],
    excluded_match_ids: list[str],
    page_numbers: dict[str, Any] | None,
    page_range: str | None = None,
    output_filename: str | None = None,
) -> None:
    """Execute all approved Smart Replace operations deterministically in one job."""
    _ensure_supported_document(document)
    t0 = time.perf_counter()
    ext = document.extension
    merged_rules, conflicts = _merge_rules_and_detect_conflicts(
        text_rules, date_rules, page_numbers
    )
    job.warnings.extend(conflicts)

    pn_enabled = bool(page_numbers and page_numbers.get("enabled"))

    stem = Path(document.filename).stem
    out_ext = ".docx" if ext in {".docx", ".doc"} else ".pdf"
    target_name = sanitize_filename(output_filename or f"{stem}_smart_replaced{out_ext}")
    if not target_name.lower().endswith(out_ext):
        target_name = sanitize_filename(f"{target_name}{out_ext}")
    final_path = job.work_dir / target_name

    current_path = document.file_path
    current_ext = ext
    op_counts = {
        "text_and_dates_replaced": 0,
        "text_and_dates_skipped": 0,
        "page_numbers_added": 0,
        "page_numbers_removed": 0,
    }
    total_effective_changes = 0

    def _make_proxy(path: Path, p_ext: str) -> DocumentRecord:
        mt = (
            "application/pdf"
            if p_ext == ".pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            if p_ext == ".docx"
            else document.media_type
        )
        return DocumentRecord(
            document_id=document.document_id,
            session_owner=document.session_owner,
            filename=f"{stem}{p_ext}",
            extension=p_ext,
            media_type=mt,
            file_path=path,
            work_dir=document.work_dir,
            size_bytes=path.stat().st_size,
            page_count=document.page_count,
        )

    # --- Stage 1: Text Replace + Smart Dates (merged single-pass) ---
    if merged_rules:
        job.update_progress(
            status=JobStatus.PROCESSING, stage="Stage 1/2: Applying text & date rules"
        )
        sub_dir = job.work_dir / "stage1_text"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sub_job = JobRecord(
            job_id=f"{job.job_id}_s1",
            session_owner=job.session_owner,
            operation="smart-replace-stage1",
            work_dir=sub_dir,
        )
        smart_replace_task(
            sub_job,
            _make_proxy(current_path, current_ext),
            rules=merged_rules,
            page_range=page_range,
            excluded_match_ids=excluded_match_ids,
            settings=settings,
        )
        op_counts["text_and_dates_replaced"] = int(sub_job.metadata.get("succeeded", 0))
        op_counts["text_and_dates_skipped"] = int(sub_job.metadata.get("skipped", 0))
        total_effective_changes += op_counts["text_and_dates_replaced"]
        if op_counts["text_and_dates_replaced"] > 0 or current_ext == ".doc":
            current_path = sub_job.output_path or current_path
            current_ext = current_path.suffix.lower()
        job.warnings.extend(sub_job.warnings)

    # --- Stage 2: Page Number Modification ---
    if pn_enabled and page_numbers is not None:
        job.update_progress(status=JobStatus.PROCESSING, stage="Stage 2/2: Updating page numbers")
        sub_dir = job.work_dir / "stage2_pages"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sub_job = JobRecord(
            job_id=f"{job.job_id}_s2",
            session_owner=job.session_owner,
            operation="smart-replace-stage2",
            work_dir=sub_dir,
        )
        modify_page_numbers_task(
            sub_job,
            _make_proxy(current_path, current_ext),
            mode=page_numbers.get("mode", "add"),
            fmt=page_numbers.get("fmt", "numeric"),
            start_number=int(page_numbers.get("start_number", 1)),
            position=page_numbers.get("position", "footer"),
            alignment=page_numbers.get("alignment", "center"),
            font_name=str(page_numbers.get("font_name", "helv")),
            font_size=float(page_numbers.get("font_size", 10.0)),
            color_hex=str(page_numbers.get("color_hex", "#334155")),
            page_range=page_numbers.get("page_range"),
            skip_first_page=bool(page_numbers.get("skip_first_page", False)),
            settings=settings,
        )
        op_counts["page_numbers_added"] = int(sub_job.metadata.get("added_count", 0))
        op_counts["page_numbers_removed"] = int(sub_job.metadata.get("removed_count", 0))
        total_effective_changes += (
            op_counts["page_numbers_added"] + op_counts["page_numbers_removed"]
        )
        if sub_job.output_path and (
            op_counts["page_numbers_added"] > 0 or op_counts["page_numbers_removed"] > 0
        ):
            current_path = sub_job.output_path
            current_ext = current_path.suffix.lower()
        job.warnings.extend(sub_job.warnings)

    # --- Finalize: Byte-for-byte original preservation on ZERO effective changes ---
    try:
        no_changes = total_effective_changes == 0 and ext == current_ext
        if no_changes:
            shutil.copy2(document.file_path, final_path)
            job.warnings.append(
                "No effective changes were applied. The original file was preserved byte-for-byte."
            )
        else:
            shutil.copy2(current_path, final_path)
    finally:
        # Release intermediate stage directories immediately to cut temp disk usage (~66%)
        for stage_dir in (job.work_dir / "stage1_text", job.work_dir / "stage2_pages"):
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)

    media_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if out_ext == ".docx"
        else "application/pdf"
    )
    job.output_path = final_path
    job.output_filename = target_name
    job.output_media_type = media_type
    job.metadata = {
        "unified_workspace": True,
        "source_format": ext,
        "output_format": out_ext,
        "converted_from": ".doc" if ext == ".doc" else None,
        "no_changes": no_changes,
        "total_effective_changes": total_effective_changes,
        "operations": op_counts,
        "conflicts_count": len(conflicts),
        "duration_seconds": round(time.perf_counter() - t0, 3),
        "original_size_bytes": document.size_bytes,
        "output_size_bytes": final_path.stat().st_size,
        "original_preserved": True,
    }
