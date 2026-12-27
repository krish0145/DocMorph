"""Smart Replace engine for PDF (true redaction removal) and DOCX (run-preserving).

Guarantees:
- Original PDF text matched for replacement is removed via PyMuPDF redactions
  (NOT covered with a white rectangle) so it is no longer extractable.
- Unrelated images and vector graphics are preserved via
  PDF_REDACT_IMAGE_NONE and PDF_REDACT_LINE_ART_NONE.
- Multi-rule matching executes single-pass against original content to prevent
  unintended cascading replacements (e.g., A->B and B->C).
- Rotated, risky, or scanned regions are flagged/skipped safely rather than corrupted.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document as DocxDocument
from docx.text.paragraph import Paragraph

from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.utils.page_ranges import parse_page_selection


@dataclass(frozen=True)
class ReplaceRule:
    rule_id: str
    find_text: str
    replace_text: str
    case_sensitive: bool = False
    whole_word: bool = False


def _int_color_to_rgb(color_int: int) -> tuple[float, float, float]:
    r = ((color_int >> 16) & 255) / 255.0
    g = ((color_int >> 8) & 255) / 255.0
    b = (color_int & 255) / 255.0
    return (r, g, b)


def _int_color_to_hex(color_int: int) -> str:
    return f"#{color_int & 0xFFFFFF:06X}"


def _pick_base_font(font_name: str, flags: int) -> tuple[str, bool]:
    """Map source PDF font style to a reliable standard PDF Base-14 font."""
    lower = (font_name or "").lower()
    is_bold = bool(flags & 16) or "bold" in lower or "black" in lower
    is_italic = bool(flags & 2) or "italic" in lower or "oblique" in lower

    if "mono" in lower or "courier" in lower or "consolas" in lower:
        base = "cour"
        if is_bold and is_italic:
            return "cobi", True
        if is_bold:
            return "cobo", True
        if is_italic:
            return "coit", True
        return base, True

    if "times" in lower or "serif" in lower or "georgia" in lower or "cambria" in lower:
        if is_bold and is_italic:
            return "tibi", True
        if is_bold:
            return "tibo", True
        if is_italic:
            return "tiit", True
        return "tiro", True

    # Default clean sans-serif Helvetica family
    if is_bold and is_italic:
        return "hebi", True
    if is_bold:
        return "hebo", True
    if is_italic:
        return "heit", True
    return "helv", True


def _build_rule_pattern(rule: ReplaceRule) -> re.Pattern[str]:
    escaped = re.escape(rule.find_text)
    if rule.whole_word:
        # Use ASCII/Unicode-friendly word boundaries that work for roll numbers and names
        escaped = rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
    flags = 0 if rule.case_sensitive else re.IGNORECASE
    return re.compile(escaped, flags)


def _find_non_overlapping_matches(
    text: str,
    rules: list[ReplaceRule],
) -> list[tuple[int, int, ReplaceRule]]:
    """Single-pass non-overlapping matches across all rules (prevents cascading)."""
    candidates: list[tuple[int, int, int, ReplaceRule]] = []
    for priority, rule in enumerate(rules):
        if not rule.find_text:
            continue
        pattern = _build_rule_pattern(rule)
        for m in pattern.finditer(text):
            if m.end() > m.start():
                candidates.append((m.start(), m.end(), priority, rule))

    # Sort by start ascending, longer match first, then rule order
    candidates.sort(key=lambda c: (c[0], -(c[1] - c[0]), c[2]))

    accepted: list[tuple[int, int, ReplaceRule]] = []
    last_end = -1
    for start, end, _prio, rule in candidates:
        if start >= last_end:
            accepted.append((start, end, rule))
            last_end = end
    return accepted


def _build_line_chars(line: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Flatten a PyMuPDF rawdict line into text + per-character geometry & style."""
    chars: list[dict[str, Any]] = []
    parts: list[str] = []
    for span in line.get("spans", []):
        font = span.get("font", "")
        size = float(span.get("size", 11.0))
        color = int(span.get("color", 0))
        flags = int(span.get("flags", 0))
        for ch in span.get("chars", []):
            c = ch.get("c", "")
            if not c:
                continue
            parts.append(c)
            chars.append(
                {
                    "c": c,
                    "bbox": tuple(ch["bbox"]),
                    "origin": tuple(ch["origin"]),
                    "font": font,
                    "size": size,
                    "color": color,
                    "flags": flags,
                }
            )
    return "".join(parts), chars


def _estimate_text_width(text: str, font_code: str, font_size: float) -> float:
    try:
        return float(pymupdf.get_text_length(text, fontname=font_code, fontsize=font_size))
    except Exception:
        return len(text) * font_size * 0.55


def _context_snippet(text: str, start: int, end: int, radius: int = 28) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{text[left:right]}{suffix}".replace("\n", " ")


def _analyze_pdf(
    file_path: Path,
    rules: list[ReplaceRule],
    selected_pages: list[int] | None,
) -> dict[str, Any]:
    doc = pymupdf.open(str(file_path))
    try:
        total_pages = doc.page_count
        pages_to_scan = selected_pages if selected_pages else list(range(1, total_pages + 1))
        matches: list[dict[str, Any]] = []
        scanned_pages: list[int] = []

        for pno in pages_to_scan:
            page = doc[pno - 1]
            plain = (page.get_text("text") or "").strip()
            if len(plain) < 15 and page.get_images(full=False):
                scanned_pages.append(pno)
                continue

            raw = page.get_text("rawdict")
            line_counter = 0
            for block in raw.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    line_counter += 1
                    dir_vec = line.get("dir", (1.0, 0.0))
                    is_rotated = abs(float(dir_vec[1])) > 0.05 or float(dir_vec[0]) < 0.95
                    text, chars = _build_line_chars(line)
                    if not text or not chars:
                        continue

                    found = _find_non_overlapping_matches(text, rules)
                    for m_idx, (start, end, rule) in enumerate(found):
                        slice_chars = chars[start:end]
                        if not slice_chars:
                            continue
                        x0 = min(c["bbox"][0] for c in slice_chars)
                        y0 = min(c["bbox"][1] for c in slice_chars)
                        x1 = max(c["bbox"][2] for c in slice_chars)
                        y1 = max(c["bbox"][3] for c in slice_chars)
                        origin_x, origin_y = slice_chars[0]["origin"]
                        font_name = slice_chars[0]["font"]
                        font_size = slice_chars[0]["size"]
                        color_int = slice_chars[0]["color"]
                        flags = slice_chars[0]["flags"]
                        font_code, _ = _pick_base_font(font_name, flags)

                        orig_width = max(1.0, x1 - x0)
                        new_width = _estimate_text_width(rule.replace_text, font_code, font_size)
                        warnings: list[str] = []
                        safety = "safe"

                        if is_rotated:
                            safety = "skipped"
                            warnings.append(
                                "Rotated text detected — skipped to avoid layout corruption."
                            )
                        elif not all(ord(ch) < 256 for ch in rule.replace_text):
                            safety = "warning"
                            warnings.append(
                                "Non-Latin Unicode characters detected; "
                                "standard fallback font may omit glyphs."
                            )

                        # Check neighbor text directly to the right on the same line
                        neighbor_gap = None
                        if end < len(chars):
                            next_char_x0 = chars[end]["bbox"][0]
                            neighbor_gap = max(0.0, next_char_x0 - x1)
                        page_right_margin = float(page.rect.width) - 18.0
                        available_width = (
                            page_right_margin - x0
                            if neighbor_gap is None
                            else orig_width + neighbor_gap
                        )
                        if not is_rotated and new_width > orig_width * 1.15:
                            if neighbor_gap is not None and new_width > available_width:
                                if safety == "safe":
                                    safety = "warning"
                                warnings.append(
                                    "Replacement is wider than original text and may crowd "
                                    "nearby text; font scaling will be applied where needed."
                                )
                            elif new_width > page_right_margin - x0:
                                if safety == "safe":
                                    safety = "warning"
                                warnings.append(
                                    "Replacement may extend near the right page margin; "
                                    "auto-scaling applied."
                                )
                        if safety == "safe" and font_name and font_code not in font_name.lower():
                            warnings.append(
                                f"Using fallback font family matching '{font_name}' "
                                f"({font_size:.1f}pt)."
                            )

                        match_id = f"pdf_p{pno}_l{line_counter}_{start}_{end}_{m_idx}"
                        matches.append(
                            {
                                "match_id": match_id,
                                "rule_id": rule.rule_id,
                                "page": pno,
                                "matched_text": text[start:end],
                                "replace_text": rule.replace_text,
                                "context": _context_snippet(text, start, end),
                                "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                                "origin": [round(origin_x, 2), round(origin_y, 2)],
                                "font_name": font_name,
                                "font_size": round(font_size, 2),
                                "color": _int_color_to_hex(color_int),
                                "color_int": color_int,
                                "flags": flags,
                                "rotated": is_rotated,
                                "safety": safety,
                                "warnings": warnings,
                            }
                        )

        pages_with_matches = sorted({m["page"] for m in matches})
        return {
            "document_type": "pdf",
            "total_pages": total_pages,
            "pages_analyzed": len(pages_to_scan),
            "matches_count": len(matches),
            "pages_with_matches": pages_with_matches,
            "scanned_pages": scanned_pages,
            "matches": matches,
            "warnings": (
                [
                    (
                        f"Scanned/image-only pages detected ({scanned_pages[:10]}). "
                        "Exact text replacement is skipped on scanned images until "
                        "OCR workflows are enabled in Phase 3."
                    )
                ]
                if scanned_pages
                else []
            ),
        }
    finally:
        doc.close()


def _apply_pdf_replacements(
    job: JobRecord,
    document: DocumentRecord,
    rules: list[ReplaceRule],
    selected_pages: list[int] | None,
    excluded_ids: set[str],
    output_filename: str | None,
) -> None:
    t0 = time.perf_counter()
    analysis = _analyze_pdf(document.file_path, rules, selected_pages)
    all_matches: list[dict[str, Any]] = analysis["matches"]

    by_page: dict[int, list[dict[str, Any]]] = {}
    for m in all_matches:
        by_page.setdefault(m["page"], []).append(m)

    succeeded = 0
    skipped = 0
    failed = 0
    overflow_warnings = 0

    doc = pymupdf.open(str(document.file_path))
    try:
        total_pages = doc.page_count
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage="Removing original text & applying replacements",
            total_pages=total_pages,
            processed_pages=0,
        )

        for pno in range(1, total_pages + 1):
            job.check_cancelled()
            page_matches = by_page.get(pno, [])
            if page_matches:
                page = doc[pno - 1]
                approved: list[dict[str, Any]] = []
                for m in page_matches:
                    if m["match_id"] in excluded_ids or m["safety"] == "skipped":
                        skipped += 1
                        continue
                    approved.append(m)

                if approved:
                    # Step 1: Add redaction annotations for true text removal
                    for m in approved:
                        rect = pymupdf.Rect(m["bbox"])
                        # Tighten vertical padding slightly so adjacent lines stay untouched
                        pad_y = min(0.8, rect.height * 0.06)
                        redact_rect = pymupdf.Rect(
                            rect.x0 - 0.3,
                            rect.y0 + pad_y,
                            rect.x1 + 0.3,
                            rect.y1 - pad_y,
                        )
                        page.add_redact_annot(redact_rect, fill=None)

                    # Genuine content-stream redaction preserving images & vector art
                    page.apply_redactions(
                        images=pymupdf.PDF_REDACT_IMAGE_NONE,
                        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                    )

                    # Step 2: Insert replacement strings at original baseline with fitted font size
                    page_right_limit = float(page.rect.width) - 12.0
                    for m in approved:
                        try:
                            font_code, _ = _pick_base_font(m["font_name"], m["flags"])
                            base_size = max(4.0, float(m["font_size"]))
                            origin_x, origin_y = m["origin"]
                            rect = pymupdf.Rect(m["bbox"])
                            orig_w = max(1.0, rect.width)
                            rep_text = m["replace_text"]
                            new_w = _estimate_text_width(rep_text, font_code, base_size)

                            fit_size = base_size
                            max_allowed_w = max(orig_w, page_right_limit - origin_x)
                            if new_w > orig_w * 1.15 and new_w > max_allowed_w:
                                ratio = max_allowed_w / new_w
                                fit_size = max(5.0, base_size * ratio)
                                overflow_warnings += 1
                            elif new_w > orig_w * 1.15:
                                # Mild warning when wider than original bbox
                                overflow_warnings += 1

                            rgb = _int_color_to_rgb(int(m["color_int"]))
                            page.insert_text(
                                pymupdf.Point(origin_x, origin_y),
                                rep_text,
                                fontname=font_code,
                                fontsize=fit_size,
                                color=rgb,
                                overlay=True,
                            )
                            succeeded += 1
                        except Exception:
                            failed += 1
                            job.warnings.append(f"Failed to insert replacement text on page {pno}.")

            job.update_progress(processed_pages=pno)

        if overflow_warnings:
            job.warnings.append(
                f"{overflow_warnings} replacement(s) were wider than the original text box; "
                "review the live preview for spacing and scaling."
            )
        job.warnings.extend(analysis["warnings"])

        job.update_progress(status=JobStatus.FINALIZING, stage="Saving modified PDF")
        stem = Path(document.filename).stem
        target_name = sanitize_filename(output_filename or f"{stem}_replaced.pdf")
        if not target_name.lower().endswith(".pdf"):
            target_name = sanitize_filename(f"{target_name}.pdf")

        out_path = job.work_dir / target_name
        # garbage=4 cleans unreferenced redacted content objects cleanly
        doc.save(str(out_path), garbage=4, deflate=True, clean=True)
    finally:
        doc.close()

    duration = round(time.perf_counter() - t0, 3)
    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = "application/pdf"
    job.metadata = {
        "document_type": "pdf",
        "pages_analyzed": analysis["pages_analyzed"],
        "total_pages": analysis["total_pages"],
        "total_matches": len(all_matches),
        "succeeded": succeeded,
        "skipped": skipped,
        "failed": failed,
        "scanned_pages": analysis["scanned_pages"],
        "duration_seconds": duration,
        "original_size_bytes": document.size_bytes,
        "output_size_bytes": out_path.stat().st_size,
        "redaction_mode": "true_content_removal",
    }


def _iter_docx_paragraphs(doc: DocxDocument) -> list[tuple[str, Paragraph]]:
    items: list[tuple[str, Paragraph]] = []
    for i, p in enumerate(doc.paragraphs):
        items.append((f"body_p{i}", p))

    def _walk_tables(tables: list[Any], prefix: str) -> None:
        for t_idx, table in enumerate(tables):
            for r_idx, row in enumerate(table.rows):
                seen_cells: set[int] = set()
                for c_idx, cell in enumerate(row.cells):
                    if id(cell._tc) in seen_cells:
                        continue
                    seen_cells.add(id(cell._tc))
                    for p_idx, p in enumerate(cell.paragraphs):
                        items.append((f"{prefix}_t{t_idx}r{r_idx}c{c_idx}p{p_idx}", p))
                    if cell.tables:
                        _walk_tables(cell.tables, f"{prefix}_t{t_idx}r{r_idx}c{c_idx}")

    _walk_tables(doc.tables, "body")

    for s_idx, section in enumerate(doc.sections):
        for p_idx, p in enumerate(section.header.paragraphs):
            items.append((f"hdr_s{s_idx}p{p_idx}", p))
        _walk_tables(section.header.tables, f"hdr_s{s_idx}")
        for p_idx, p in enumerate(section.footer.paragraphs):
            items.append((f"ftr_s{s_idx}p{p_idx}", p))
        _walk_tables(section.footer.tables, f"ftr_s{s_idx}")
    return items


def _has_docx_unsupported_elements(doc: DocxDocument) -> list[str]:
    warnings: list[str] = []
    xml = doc.element.xml
    if "w:txbxContent" in xml:
        warnings.append(
            "Document contains text boxes; text inside shapes/text boxes may not be replaced."
        )
    if "dgm:" in xml:
        warnings.append("Document contains SmartArt graphics; SmartArt labels are not modified.")
    return warnings


def _analyze_docx(file_path: Path, rules: list[ReplaceRule]) -> dict[str, Any]:
    doc = DocxDocument(str(file_path))
    paragraphs = _iter_docx_paragraphs(doc)
    matches: list[dict[str, Any]] = []

    for loc_id, para in paragraphs:
        text = "".join(run.text for run in para.runs)
        if not text:
            continue
        found = _find_non_overlapping_matches(text, rules)
        for m_idx, (start, end, rule) in enumerate(found):
            location_label = (
                "Header"
                if loc_id.startswith("hdr_")
                else "Footer"
                if loc_id.startswith("ftr_")
                else "Table"
                if "_t" in loc_id
                else "Body"
            )
            matches.append(
                {
                    "match_id": f"docx_{loc_id}_{start}_{end}_{m_idx}",
                    "rule_id": rule.rule_id,
                    "page": 1,
                    "location": location_label,
                    "matched_text": text[start:end],
                    "replace_text": rule.replace_text,
                    "context": _context_snippet(text, start, end),
                    "safety": "safe",
                    "warnings": [],
                }
            )

    return {
        "document_type": "docx",
        "total_pages": 1,
        "pages_analyzed": 1,
        "matches_count": len(matches),
        "pages_with_matches": [1] if matches else [],
        "scanned_pages": [],
        "matches": matches,
        "warnings": _has_docx_unsupported_elements(doc),
    }


def _replace_in_paragraph_runs(
    para: Paragraph,
    approved: list[tuple[int, int, str]],
) -> int:
    """Replace matched spans across runs preserving original run formatting."""
    if not approved or not para.runs:
        return 0
    # Build (start, end, run) map
    spans: list[tuple[int, int, Any]] = []
    pos = 0
    for run in para.runs:
        length = len(run.text)
        spans.append((pos, pos + length, run))
        pos += length

    # Apply from end to start so earlier offsets remain exact
    applied = 0
    for m_start, m_end, replacement in sorted(approved, key=lambda x: x[0], reverse=True):
        inserted = False
        for r_start, r_end, run in spans:
            if r_end <= m_start or r_start >= m_end:
                continue
            local_start = max(0, m_start - r_start)
            local_end = min(r_end - r_start, m_end - r_start)
            prefix = run.text[:local_start]
            suffix = run.text[local_end:]
            if not inserted:
                run.text = f"{prefix}{replacement}{suffix}"
                inserted = True
            else:
                run.text = f"{prefix}{suffix}"
        if inserted:
            applied += 1
    return applied


def _apply_docx_replacements(
    job: JobRecord,
    document: DocumentRecord,
    rules: list[ReplaceRule],
    excluded_ids: set[str],
    output_filename: str | None,
) -> None:
    t0 = time.perf_counter()
    doc = DocxDocument(str(document.file_path))
    paragraphs = _iter_docx_paragraphs(doc)

    total_matches = 0
    succeeded = 0
    skipped = 0
    failed = 0

    job.update_progress(
        status=JobStatus.PROCESSING,
        stage="Replacing text in DOCX paragraphs, tables, headers & footers",
        total_pages=max(1, len(paragraphs)),
        processed_pages=0,
    )

    for idx, (loc_id, para) in enumerate(paragraphs, start=1):
        job.check_cancelled()
        text = "".join(run.text for run in para.runs)
        if text:
            found = _find_non_overlapping_matches(text, rules)
            total_matches += len(found)
            approved: list[tuple[int, int, str]] = []
            for m_idx, (start, end, rule) in enumerate(found):
                match_id = f"docx_{loc_id}_{start}_{end}_{m_idx}"
                if match_id in excluded_ids:
                    skipped += 1
                else:
                    approved.append((start, end, rule.replace_text))
            if approved:
                try:
                    succeeded += _replace_in_paragraph_runs(para, approved)
                except Exception:
                    failed += len(approved)
        if idx % 20 == 0 or idx == len(paragraphs):
            job.update_progress(processed_pages=idx)

    job.warnings.extend(_has_docx_unsupported_elements(doc))
    job.update_progress(status=JobStatus.FINALIZING, stage="Saving modified DOCX")

    stem = Path(document.filename).stem
    target_name = sanitize_filename(output_filename or f"{stem}_replaced.docx")
    if not target_name.lower().endswith(".docx"):
        target_name = sanitize_filename(f"{target_name}.docx")

    out_path = job.work_dir / target_name
    doc.save(str(out_path))
    duration = round(time.perf_counter() - t0, 3)

    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    job.metadata = {
        "document_type": "docx",
        "pages_analyzed": 1,
        "total_pages": 1,
        "total_matches": total_matches,
        "succeeded": succeeded,
        "skipped": skipped,
        "failed": failed,
        "scanned_pages": [],
        "duration_seconds": duration,
        "original_size_bytes": document.size_bytes,
        "output_size_bytes": out_path.stat().st_size,
        "redaction_mode": "run_preserving_xml",
    }


def analyze_document_matches(
    document: DocumentRecord,
    rules: list[ReplaceRule],
    page_range: str | None = None,
) -> dict[str, Any]:
    if not rules or all(not r.find_text for r in rules):
        raise ValidationError("Add at least one replacement rule with text to find.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot analyze a password-protected document.", code="PASSWORD_REQUIRED"
        )
    if document.extension == ".pdf":
        selected = (
            parse_page_selection(page_range, document.page_count)
            if page_range and page_range.strip()
            else None
        )
        return _analyze_pdf(document.file_path, rules, selected)
    if document.extension == ".docx":
        return _analyze_docx(document.file_path, rules)
    raise ValidationError("Smart Replace supports PDF and DOCX files only.")


def smart_replace_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    rules: list[ReplaceRule],
    page_range: str | None = None,
    excluded_match_ids: list[str] | None = None,
    output_filename: str | None = None,
) -> None:
    if not rules or all(not r.find_text for r in rules):
        raise ValidationError("Add at least one replacement rule with text to find.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot modify a password-protected document.", code="PASSWORD_REQUIRED"
        )

    excluded = set(excluded_match_ids or [])
    if document.extension == ".pdf":
        selected = (
            parse_page_selection(page_range, document.page_count)
            if page_range and page_range.strip()
            else None
        )
        _apply_pdf_replacements(job, document, rules, selected, excluded, output_filename)
    elif document.extension == ".docx":
        _apply_docx_replacements(job, document, rules, excluded, output_filename)
    else:
        raise ValidationError("Smart Replace supports PDF and DOCX files only.")
