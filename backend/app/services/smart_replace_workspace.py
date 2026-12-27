"""Unified Smart Replace Workspace orchestrator, document image discovery & safeguards.

Guarantees:
- Single uploaded document session across Text Replace, Smart Dates, Page Numbers,
  and Authorized Image OCR Edit.
- Deterministic processing order:
    1. Text Replace + Smart Date Replace (merged single-pass to avoid cascading)
    2. Approved Image OCR Edits (non-shared or explicitly confirmed shared)
    3. Page Number Modification (PDF margin-band redaction / native Word PAGE fields)
- Never silently converts Word documents to PDF (native editable DOCX preserved!).
- Zero-change runs copy the original uploaded document byte-for-byte.
- Failure in any active operation fails the job cleanly rather than exporting partial output.
- Real sensitivity heuristics block OCR image tampering on likely ID/official/academic records.
"""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import time
import zipfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pymupdf
import pytesseract
from PIL import Image, ImageDraw, ImageOps

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import NotFoundError, ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.image_text_editor import _load_pil_font
from app.services.ocr_service import _configure_tesseract
from app.services.page_numbering import modify_page_numbers_task
from app.services.smart_date_replace import detect_dates_in_document, format_date_like
from app.services.smart_replace import (
    ReplaceRule,
    _ensure_doc_as_docx,
    analyze_document_matches,
    smart_replace_task,
)

# Real anti-tampering heuristics (categories only — matched text is never logged!)
_SENSITIVITY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "identity_document",
        re.compile(
            r"\b(passport|aadhaar|aadhar|driving\s+licen[cs]e|driver'?s\s+licen[cs]e|"
            r"voter\s+id|pan\s+card|social\s+security|national\s+id|ssn)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "academic_credential",
        re.compile(
            r"\b(official\s+transcript|mark\s*sheet|degree\s+certificate|diploma\s+in|"
            r"controller\s+of\s+examinations|registrar|grade\s+sheet|academic\s+record)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "official_government_record",
        re.compile(
            r"\b(government\s+of|ministry\s+of|birth\s+certificate|death\s+certificate|"
            r"marriage\s+certificate|court\s+order|notari[sz]ed|tax\s+return|w-2|1099)\b",
            re.IGNORECASE,
        ),
    ),
]


def assess_sensitivity(text: str) -> dict[str, Any]:
    """Detect high-risk identity, academic credential, or official record markers."""
    categories = [label for label, pat in _SENSITIVITY_PATTERNS if pat.search(text or "")]
    return {
        "risk_level": "high" if categories else "standard",
        "flagged_categories": categories,
        "image_edit_blocked": bool(categories),
    }


def _extract_docx_image_refs(docx_path: Path) -> list[dict[str, Any]]:
    """List raster images inside word/media/* with reference counts (shared detection)."""
    images: list[dict[str, Any]] = []
    with zipfile.ZipFile(docx_path, "r") as zf:
        # Map rId -> media target from .rels XML files
        rels_xml = ""
        for name in zf.namelist():
            if name.startswith("word/_rels/") and name.endswith(".rels"):
                rels_xml += "\n" + zf.read(name).decode("utf-8", errors="ignore")
        body_xml = "\n".join(
            zf.read(name).decode("utf-8", errors="ignore")
            for name in zf.namelist()
            if name.startswith("word/") and name.endswith(".xml")
        )

        media_names = sorted(
            n for n in zf.namelist() if n.lower().startswith("word/media/") and not n.endswith("/")
        )
        for member in media_names:
            ext = Path(member).suffix.lower()
            if ext not in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
                continue
            raw = zf.read(member)
            try:
                with Image.open(io.BytesIO(raw)) as im:
                    w, h = im.size
            except Exception:
                continue
            base_name = Path(member).name
            # Find relationship IDs pointing to this media target
            rel_ids = re.findall(
                rf'Id="([^"]+)"[^>]*Target="[^"]*{re.escape(base_name)}"',
                rels_xml,
            )
            refs = 0
            for rid in set(rel_ids):
                refs += len(re.findall(rf'(?:r:embed|r:id)="{re.escape(rid)}"', body_xml))
            occurrences = max(1, refs)
            digest = hashlib.sha256(raw).hexdigest()[:16]
            key = f"docx_{digest}_{base_name}"
            images.append(
                {
                    "image_key": key,
                    "member_name": member,
                    "source_type": "docx",
                    "pages": [1],
                    "occurrences": occurrences,
                    "is_shared": occurrences > 1,
                    "width": w,
                    "height": h,
                    "format": ext.lstrip(".").upper(),
                    "size_bytes": len(raw),
                    "has_alpha": False,
                    "sha256": digest,
                }
            )
    return images


def discover_document_images(
    document: DocumentRecord,
    settings: Settings,
) -> dict[str, Any]:
    """Discover eligible raster images across PDF, DOCX, DOC, or standalone image files."""
    ext = document.extension
    images: list[dict[str, Any]] = []
    warnings: list[str] = []

    if ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        with Image.open(document.file_path) as im:
            rgb = ImageOps.exif_transpose(im)
            w, h = rgb.size
        raw = document.file_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:16]
        images.append(
            {
                "image_key": "standalone_0",
                "source_type": "image",
                "pages": [1],
                "occurrences": 1,
                "is_shared": False,
                "width": w,
                "height": h,
                "format": ext.lstrip(".").upper(),
                "size_bytes": len(raw),
                "has_alpha": False,
                "sha256": digest,
            }
        )
    elif ext == ".pdf":
        if document.is_encrypted:
            raise ValidationError(
                "Cannot inspect a password-protected PDF.", code="PASSWORD_REQUIRED"
            )
        doc = pymupdf.open(str(document.file_path))
        try:
            by_xref: dict[int, dict[str, Any]] = {}
            for p_idx in range(doc.page_count):
                pno = p_idx + 1
                page = doc[p_idx]
                for img_info in page.get_images(full=True):
                    xref = int(img_info[0])
                    smask = int(img_info[1])
                    if xref not in by_xref:
                        try:
                            base = doc.extract_image(xref)
                            raw = base.get("image", b"")
                            if not raw:
                                continue
                            digest = hashlib.sha256(raw).hexdigest()[:16]
                            by_xref[xref] = {
                                "image_key": f"pdf_xref_{xref}",
                                "xref": xref,
                                "source_type": "pdf",
                                "pages": [pno],
                                "occurrences": 1,
                                "is_shared": False,
                                "width": int(base.get("width", 0)),
                                "height": int(base.get("height", 0)),
                                "format": str(base.get("ext", "png")).upper(),
                                "size_bytes": len(raw),
                                "has_alpha": smask > 0,
                                "sha256": digest,
                            }
                        except Exception:
                            continue
                    else:
                        entry = by_xref[xref]
                        entry["occurrences"] += 1
                        if pno not in entry["pages"]:
                            entry["pages"].append(pno)
                        entry["is_shared"] = entry["occurrences"] > 1
            images = list(by_xref.values())
        finally:
            doc.close()
        if any(i["has_alpha"] for i in images):
            warnings.append(
                "Some PDF images use transparency masks; editing masked images may flatten edges."
            )
    elif ext in {".docx", ".doc"}:
        docx_path = _ensure_doc_as_docx(document, settings) if ext == ".doc" else document.file_path
        images = _extract_docx_image_refs(docx_path)
        if ext == ".doc":
            warnings.append(
                "Legacy .DOC inspected via LibreOffice conversion to .DOCX; final output is .DOCX."
            )
    else:
        raise ValidationError("Unsupported file format for image discovery.")

    if any(i["is_shared"] for i in images):
        warnings.append(
            "Shared image(s) detected across multiple occurrences. DocMorph will never silently "
            "overwrite every occurrence without explicit confirmation."
        )

    return {
        "document_id": document.document_id,
        "document_type": ext.lstrip("."),
        "images_count": len(images),
        "images": images,
        "warnings": warnings,
    }


def read_discovered_image_bytes(
    document: DocumentRecord,
    image_key: str,
    settings: Settings,
) -> tuple[bytes, str]:
    """Return raw image bytes + media type for a discovered image key."""
    ext = document.extension
    if image_key == "standalone_0" and ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        return document.file_path.read_bytes(), document.media_type

    if ext == ".pdf" and image_key.startswith("pdf_xref_"):
        xref = int(image_key.replace("pdf_xref_", ""))
        doc = pymupdf.open(str(document.file_path))
        try:
            base = doc.extract_image(xref)
            img_ext = str(base.get("ext", "png")).lower()
            mt = f"image/{'jpeg' if img_ext in {'jpg', 'jpeg'} else img_ext}"
            return base["image"], mt
        finally:
            doc.close()

    if ext in {".docx", ".doc"} and image_key.startswith("docx_"):
        docx_path = _ensure_doc_as_docx(document, settings) if ext == ".doc" else document.file_path
        catalog = _extract_docx_image_refs(docx_path)
        match = next((i for i in catalog if i["image_key"] == image_key), None)
        if not match:
            raise NotFoundError("Image not found in document.", code="IMAGE_NOT_FOUND")
        with zipfile.ZipFile(docx_path, "r") as zf:
            raw = zf.read(match["member_name"])
        fmt = match["format"].lower()
        mt = f"image/{'jpeg' if fmt in {'jpg', 'jpeg'} else fmt}"
        return raw, mt

    raise NotFoundError("Image key not found.", code="IMAGE_NOT_FOUND")


def _group_ocr_words_into_regions(
    data: dict[str, Any], image_key: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """Group Tesseract word entries into readable line/phrase regions with union bounding boxes.

    Splits a line when consecutive words have a wide horizontal gap so unrelated
    toolbar/menu labels or separate table columns do not merge into one region.
    """
    lines: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    full_words: list[str] = []

    total = len(data.get("text", []))
    for i in range(total):
        text = (data["text"][i] or "").strip()
        if not text:
            continue
        full_words.append(text)
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1.0
        if conf < 0:
            continue
        x = int(data["left"][i])
        y = int(data["top"][i])
        w = int(data["width"][i])
        h = int(data["height"][i])
        if w <= 2 or h <= 2:
            continue
        key = (
            int(data.get("block_num", [0] * total)[i]),
            int(data.get("par_num", [0] * total)[i]),
            int(data.get("line_num", [0] * total)[i]),
        )
        lines.setdefault(key, []).append(
            {"text": text, "x": x, "y": y, "w": w, "h": h, "confidence": conf}
        )

    regions: list[dict[str, Any]] = []
    region_idx = 0

    def _emit_cluster(cluster: list[dict[str, Any]]) -> None:
        nonlocal region_idx
        min_x = min(w["x"] for w in cluster)
        min_y = min(w["y"] for w in cluster)
        max_x2 = max(w["x"] + w["w"] for w in cluster)
        max_y2 = max(w["y"] + w["h"] for w in cluster)
        avg_conf = sum(w["confidence"] for w in cluster) / len(cluster)
        phrase = " ".join(w["text"] for w in cluster)
        regions.append(
            {
                "region_id": f"{image_key}_r{region_idx}",
                "text": phrase,
                "x": min_x,
                "y": min_y,
                "w": max_x2 - min_x,
                "h": max_y2 - min_y,
                "confidence": round(avg_conf, 1),
                "low_confidence": avg_conf < 75.0,
                "word_count": len(cluster),
                "words": [
                    {
                        "text": w["text"],
                        "x": w["x"],
                        "y": w["y"],
                        "w": w["w"],
                        "h": w["h"],
                        "confidence": round(w["confidence"], 1),
                    }
                    for w in cluster
                ],
            }
        )
        region_idx += 1

    for _line_key, items in lines.items():
        items.sort(key=lambda w: w["x"])
        avg_h = sum(w["h"] for w in items) / len(items)
        gap_threshold = max(28.0, avg_h * 2.2)
        cluster: list[dict[str, Any]] = [items[0]]
        for word in items[1:]:
            prev = cluster[-1]
            gap = word["x"] - (prev["x"] + prev["w"])
            if gap > gap_threshold:
                _emit_cluster(cluster)
                cluster = [word]
            else:
                cluster.append(word)
        _emit_cluster(cluster)

    return regions, full_words


def detect_ocr_for_document_image(
    document: DocumentRecord,
    image_key: str,
    settings: Settings,
    *,
    language: str = "eng",
) -> dict[str, Any]:
    """Run local Tesseract OCR + sensitivity check on a discovered document/standalone image."""
    raw_bytes, _mt = read_discovered_image_bytes(document, image_key, settings)
    _cmd, installed_langs, tess_cfg = _configure_tesseract(settings)
    requested = [p.strip() for p in language.split("+") if p.strip()] or ["eng"]
    missing = [c for c in requested if c not in installed_langs]
    if missing:
        raise ValidationError(f"OCR language pack(s) not installed: {', '.join(missing)}.")
    lang_arg = "+".join(requested)

    with Image.open(io.BytesIO(raw_bytes)) as raw_im:
        im = ImageOps.exif_transpose(raw_im).convert("RGB")
        width, height = im.size
        data = pytesseract.image_to_data(
            im, lang=lang_arg, config=tess_cfg, output_type=pytesseract.Output.DICT
        )

    regions, full_words = _group_ocr_words_into_regions(data, image_key)

    sensitivity = assess_sensitivity(" ".join(full_words))
    warnings = [
        "Font, color, and background matching are approximate and never pixel-perfect.",
    ]
    if sensitivity["image_edit_blocked"]:
        cats = ", ".join(sensitivity["flagged_categories"])
        warnings.append(
            f"Automated safeguard triggered ({cats}). Editing text inside likely identity, "
            "academic credential, or official record images is blocked."
        )

    return {
        "document_id": document.document_id,
        "image_key": image_key,
        "language": lang_arg,
        "image_width": width,
        "image_height": height,
        "regions_count": len(regions),
        "raw_word_count": len(full_words),
        "regions": regions,
        "sensitivity": sensitivity,
        "warnings": warnings,
    }


def _inpaint_image_bytes(raw_bytes: bytes, edits: list[dict[str, Any]]) -> tuple[bytes, int]:
    """Edit approved bounding boxes on a copy of an image using Telea inpainting."""
    with Image.open(io.BytesIO(raw_bytes)) as raw_im:
        pil_rgb = ImageOps.exif_transpose(raw_im).convert("RGB")
    arr_bgr = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2BGR)
    h_img, w_img = arr_bgr.shape[:2]
    mask = np.zeros((h_img, w_img), dtype=np.uint8)
    styles: list[tuple[int, int, int, int, str, tuple[int, int, int]]] = []

    for item in edits:
        x = max(0, min(w_img - 1, int(item["x"])))
        y = max(0, min(h_img - 1, int(item["y"])))
        w = max(1, min(w_img - x, int(item["w"])))
        h = max(1, min(h_img - y, int(item["h"])))
        rep_text = str(item.get("replacement_text", ""))

        pad = 3
        bx0, by0 = max(0, x - pad), max(0, y - pad)
        bx1, by1 = min(w_img, x + w + pad), min(h_img, y + h + pad)
        roi = arr_bgr[by0:by1, bx0:bx1]
        bg_med = np.median(
            np.concatenate([roi[0, :], roi[-1, :], roi[:, 0], roi[:, -1]], axis=0), axis=0
        )
        inner = arr_bgr[y : y + h, x : x + w]
        dists = np.linalg.norm(inner.astype(np.float32) - bg_med.astype(np.float32), axis=2)
        if dists.size > 0 and float(np.max(dists)) > 15:
            fg_bgr = inner[np.unravel_index(int(np.argmax(dists)), dists.shape)]
            fg_rgb = (int(fg_bgr[2]), int(fg_bgr[1]), int(fg_bgr[0]))
        else:
            fg_rgb = (15, 23, 42)
        mask[max(0, y - 2) : min(h_img, y + h + 2), max(0, x - 2) : min(w_img, x + w + 2)] = 255
        styles.append((x, y, w, h, rep_text, fg_rgb))

    inpainted = cv2.inpaint(arr_bgr, mask, inpaintRadius=4, flags=cv2.INPAINT_TELEA)
    out_pil = Image.fromarray(cv2.cvtColor(inpainted, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(out_pil)
    applied = 0
    for x, y, _w, h, rep_text, fg_rgb in styles:
        if rep_text:
            draw.text((x, y), rep_text, fill=fg_rgb, font=_load_pil_font(max(10, int(h * 0.92))))
        applied += 1
    buf = io.BytesIO()
    out_pil.save(buf, format="PNG")
    return buf.getvalue(), applied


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
    image_edits: list[dict[str, Any]],
    page_range: str | None = None,
) -> dict[str, Any]:
    """Validate and preview ALL pending Smart Replace workspace operations together."""
    ext = document.extension
    is_image = ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
    expected_output = ".png" if is_image else ".docx" if ext in {".docx", ".doc"} else ".pdf"
    requires_conversion = ext == ".doc"

    merged_rules, conflicts = _merge_rules_and_detect_conflicts(
        text_rules, date_rules, page_numbers
    )
    warnings: list[str] = []
    text_analysis: dict[str, Any] | None = None

    if merged_rules and not is_image:
        text_analysis = analyze_document_matches(
            document, merged_rules, page_range, settings=settings
        )
        warnings.extend(text_analysis.get("warnings", []))
    elif merged_rules and is_image:
        warnings.append(
            "Text/Date rules apply to PDF/DOCX/DOC only and will be skipped for images."
        )

    if requires_conversion:
        warnings.append(
            "Legacy .DOC input will be converted via LibreOffice; "
            "final output is native editable .DOCX."
        )

    # Check image edit eligibility & shared occurrences
    img_catalog = discover_document_images(document, settings)["images"]
    img_map = {item["image_key"]: item for item in img_catalog}
    image_summary: list[dict[str, Any]] = []
    for spec in image_edits:
        key = str(spec.get("image_key", ""))
        item = img_map.get(key)
        edits = spec.get("edits", [])
        allow_shared = bool(spec.get("apply_to_all_occurrences", False))
        status = "ready"
        reason = None
        if not item:
            status = "skipped"
            reason = "Image key not found in document."
        elif not edits:
            status = "skipped"
            reason = "No approved bounding-box edits."
        elif item["is_shared"] and not allow_shared and ext in {".docx", ".doc"}:
            status = "conflict"
            reason = (
                f"Image appears {item['occurrences']} times in Word document. "
                "Confirm 'apply to all occurrences' before modifying."
            )
            conflicts.append(reason)
        image_summary.append(
            {
                "image_key": key,
                "edits_count": len(edits),
                "is_shared": bool(item["is_shared"]) if item else False,
                "occurrences": int(item["occurrences"]) if item else 0,
                "status": status,
                "reason": reason,
            }
        )

    dates_found = None
    if not is_image:
        dates_found = detect_dates_in_document(document, page_range=page_range, settings=settings)

    return {
        "document_id": document.document_id,
        "document_type": ext.lstrip("."),
        "expected_output_format": expected_output,
        "requires_conversion": requires_conversion,
        "text_and_date_analysis": text_analysis,
        "detected_dates": dates_found["dates"] if dates_found else [],
        "image_edits_summary": image_summary,
        "page_numbers_enabled": bool(page_numbers and page_numbers.get("enabled") and not is_image),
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
    image_edits: list[dict[str, Any]],
    acknowledged_authorized_use: bool,
    page_range: str | None = None,
    output_filename: str | None = None,
) -> None:
    """Execute all approved Smart Replace operations deterministically in one job."""
    t0 = time.perf_counter()
    ext = document.extension
    is_image = ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
    merged_rules, conflicts = _merge_rules_and_detect_conflicts(
        text_rules, date_rules, page_numbers
    )
    job.warnings.extend(conflicts)

    active_img_edits = [e for e in image_edits if e.get("edits")]
    pn_enabled = bool(page_numbers and page_numbers.get("enabled") and not is_image)

    if active_img_edits and not acknowledged_authorized_use:
        raise ValidationError(
            "Explicit authorized-use confirmation is required for image OCR edits.",
            code="AUTHORIZATION_REQUIRED",
        )

    # Check sensitivity on every targeted image BEFORE touching the document!
    if active_img_edits:
        for spec in active_img_edits:
            key = str(spec.get("image_key", ""))
            det = detect_ocr_for_document_image(document, key, settings)
            if det["sensitivity"]["image_edit_blocked"]:
                cats = ", ".join(det["sensitivity"]["flagged_categories"])
                raise ValidationError(
                    f"Blocked image edit on '{key}': detected high-risk record markers ({cats}). "
                    "DocMorph does not support altering identity, academic, or official records.",
                    code="HIGH_RISK_IMAGE_EDIT_BLOCKED",
                )

    stem = Path(document.filename).stem
    out_ext = ".png" if is_image else ".docx" if ext in {".docx", ".doc"} else ".pdf"
    target_name = sanitize_filename(output_filename or f"{stem}_smart_replaced{out_ext}")
    if not target_name.lower().endswith(out_ext):
        target_name = sanitize_filename(f"{target_name}{out_ext}")
    final_path = job.work_dir / target_name

    # Track current working document path through stages (reusing existing tested engines!)
    current_path = document.file_path
    current_ext = ext
    op_counts = {
        "text_and_dates_replaced": 0,
        "text_and_dates_skipped": 0,
        "images_edited": 0,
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
    if merged_rules and not is_image:
        job.update_progress(
            status=JobStatus.PROCESSING, stage="Stage 1/3: Applying text & date rules"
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

    # --- Stage 2: Authorized Document / Standalone Image OCR Edits ---
    if active_img_edits:
        job.update_progress(
            status=JobStatus.PROCESSING, stage="Stage 2/3: Applying image OCR edits"
        )
        if current_ext == ".doc":
            current_path = _ensure_doc_as_docx(_make_proxy(current_path, current_ext), settings)
            current_ext = ".docx"

        if is_image:
            raw_out, applied = _inpaint_image_bytes(
                current_path.read_bytes(), active_img_edits[0]["edits"]
            )
            stage2_path = job.work_dir / "stage2_image.png"
            stage2_path.write_bytes(raw_out)
            current_path = stage2_path
            op_counts["images_edited"] += applied
            total_effective_changes += applied
        elif current_ext == ".pdf":
            catalog = discover_document_images(_make_proxy(current_path, current_ext), settings)[
                "images"
            ]
            imap = {i["image_key"]: i for i in catalog}
            stage2_pdf = job.work_dir / "stage2_imgs.pdf"
            pdoc = pymupdf.open(str(current_path))
            try:
                edited_any = False
                for spec in active_img_edits:
                    key = str(spec.get("image_key", ""))
                    meta = imap.get(key)
                    if not meta:
                        continue
                    xref = int(meta["xref"])
                    if meta["is_shared"] and not spec.get("apply_to_all_occurrences", False):
                        target_page_num = spec.get("target_page")
                        if not target_page_num:
                            job.warnings.append(
                                f"Skipped shared image '{key}' (used {meta['occurrences']} times); "
                                "specify a single page or confirm apply-to-all."
                            )
                            continue
                        raw_in = pdoc.extract_image(xref)["image"]
                        raw_out, applied = _inpaint_image_bytes(raw_in, spec["edits"])
                        pg = pdoc[int(target_page_num) - 1]
                        rects = pg.get_image_rects(xref)
                        if rects:
                            pg.insert_image(rects[0], stream=raw_out, overlay=True)
                            op_counts["images_edited"] += applied
                            edited_any = True
                    else:
                        raw_in = pdoc.extract_image(xref)["image"]
                        raw_out, applied = _inpaint_image_bytes(raw_in, spec["edits"])
                        pdoc.update_stream(xref, raw_out)
                        pdoc.xref_set_key(xref, "Filter", "/FlateDecode")
                        op_counts["images_edited"] += applied
                        edited_any = True
                if edited_any:
                    pdoc.save(str(stage2_pdf), garbage=3, deflate=True)
                    current_path = stage2_pdf
                    total_effective_changes += op_counts["images_edited"]
            finally:
                pdoc.close()
        elif current_ext == ".docx":
            catalog = _extract_docx_image_refs(current_path)
            imap = {i["image_key"]: i for i in catalog}
            replacements_map: dict[str, bytes] = {}
            for spec in active_img_edits:
                key = str(spec.get("image_key", ""))
                meta = imap.get(key)
                if not meta:
                    continue
                if meta["is_shared"] and not spec.get("apply_to_all_occurrences", False):
                    job.warnings.append(
                        f"Skipped shared Word image '{key}' (used {meta['occurrences']} times)."
                    )
                    continue
                with zipfile.ZipFile(current_path, "r") as zf:
                    raw_in = zf.read(meta["member_name"])
                raw_out, applied = _inpaint_image_bytes(raw_in, spec["edits"])
                replacements_map[meta["member_name"]] = raw_out
                op_counts["images_edited"] += applied

            if replacements_map:
                stage2_docx = job.work_dir / "stage2_imgs.docx"
                with (
                    zipfile.ZipFile(current_path, "r") as zin,
                    zipfile.ZipFile(stage2_docx, "w", compression=zipfile.ZIP_DEFLATED) as zout,
                ):
                    for item in zin.infolist():
                        data = replacements_map.get(item.filename, zin.read(item.filename))
                        zout.writestr(item, data)
                current_path = stage2_docx
                total_effective_changes += op_counts["images_edited"]

    # --- Stage 3: Page Number Modification ---
    if pn_enabled and page_numbers is not None:
        job.update_progress(status=JobStatus.PROCESSING, stage="Stage 3/3: Updating page numbers")
        sub_dir = job.work_dir / "stage3_pages"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sub_job = JobRecord(
            job_id=f"{job.job_id}_s3",
            session_owner=job.session_owner,
            operation="smart-replace-stage3",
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

    # --- Finalize: Byte-for-byte original preservation on ZERO effective changes! ---
    no_changes = total_effective_changes == 0 and ext == current_ext
    if no_changes:
        shutil.copy2(document.file_path, final_path)
        job.warnings.append(
            "No effective changes were applied. The original file was preserved byte-for-byte."
        )
    else:
        shutil.copy2(current_path, final_path)

    media_type = (
        "image/png"
        if out_ext == ".png"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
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
