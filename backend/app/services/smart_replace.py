"""Smart Replace engine for PDF (true redaction removal) and DOCX (OOXML run-preserving).

Guarantees:
- Original PDF text matched for replacement is removed via PyMuPDF redactions
  (NOT covered with a white rectangle) so it is no longer extractable.
- Unrelated images and vector graphics are preserved via
  PDF_REDACT_IMAGE_NONE and PDF_REDACT_LINE_ART_NONE.
- DOCX matching traverses ALL Word XML parts (body, tables, nested tables,
  all headers & footers including first-page & even-page, hyperlinks,
  content controls <w:sdt>, tracked insertions <w:ins>, and text boxes
  <w:txbxContent>), updating only affected <w:t> nodes.
- Zero-replacement exports copy the original file byte-for-byte without
  recompressing or altering its size.
- Multi-rule matching executes single-pass against original content to prevent
  unintended cascading replacements (e.g., A->B and B->C).
- Rotated, risky, or scanned regions are flagged/skipped safely rather than corrupted.
"""

from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document as DocxDocument

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.utils.page_ranges import parse_page_selection

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_TAG_P = f"{_W_NS}p"
_TAG_T = f"{_W_NS}t"
_TAG_TAB = f"{_W_NS}tab"
_TAG_BR = f"{_W_NS}br"
_TAG_CR = f"{_W_NS}cr"
_TAG_NBHYPHEN = f"{_W_NS}noBreakHyphen"
_TAG_TXBX = f"{_W_NS}txbxContent"
_TAG_SDT = f"{_W_NS}sdt"
_TAG_TBL = f"{_W_NS}tbl"
_TAG_HYPERLINK = f"{_W_NS}hyperlink"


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
        if is_bold and is_italic:
            return "cobi", True
        if is_bold:
            return "cobo", True
        if is_italic:
            return "coit", True
        return "cour", True

    if "times" in lower or "serif" in lower or "georgia" in lower or "cambria" in lower:
        if is_bold and is_italic:
            return "tibi", True
        if is_bold:
            return "tibo", True
        if is_italic:
            return "tiit", True
        return "tiro", True

    if is_bold and is_italic:
        return "hebi", True
    if is_bold:
        return "hebo", True
    if is_italic:
        return "heit", True
    return "helv", True


def _normalize_match_text(text: str) -> str:
    """1-to-1 length-preserving space normalization for non-breaking spaces."""
    return text.replace("\u00a0", " ").replace("\u2007", " ").replace("\u202f", " ")


def _build_rule_pattern(rule: ReplaceRule) -> re.Pattern[str]:
    norm_find = _normalize_match_text(rule.find_text)
    escaped = re.escape(norm_find)
    if rule.whole_word:
        # Unicode-safe alphanumeric boundaries (works accurately for numeric roll numbers)
        escaped = rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
    flags = 0 if rule.case_sensitive else re.IGNORECASE
    return re.compile(escaped, flags)


def _find_non_overlapping_matches(
    text: str,
    rules: list[ReplaceRule],
) -> list[tuple[int, int, ReplaceRule]]:
    """Single-pass non-overlapping matches across all rules (prevents cascading)."""
    searchable = _normalize_match_text(text)
    candidates: list[tuple[int, int, int, ReplaceRule]] = []
    for priority, rule in enumerate(rules):
        if not rule.find_text:
            continue
        pattern = _build_rule_pattern(rule)
        for m in pattern.finditer(searchable):
            if m.end() > m.start():
                candidates.append((m.start(), m.end(), priority, rule))

    candidates.sort(key=lambda c: (c[0], -(c[1] - c[0]), c[2]))

    accepted: list[tuple[int, int, ReplaceRule]] = []
    last_end = -1
    for start, end, _prio, rule in candidates:
        if start >= last_end:
            accepted.append((start, end, rule))
            last_end = end
    return accepted


def _init_rule_counts(rules: list[ReplaceRule]) -> dict[str, int]:
    return {r.rule_id: 0 for r in rules}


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
    return f"{prefix}{text[left:right]}{suffix}".replace("\n", " ").replace("\t", " ")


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
        rule_counts = _init_rule_counts(rules)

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
                        rule_counts[rule.rule_id] = rule_counts.get(rule.rule_id, 0) + 1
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
            "rule_counts": rule_counts,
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

    stem = Path(document.filename).stem
    target_name = sanitize_filename(output_filename or f"{stem}_replaced.pdf")
    if not target_name.lower().endswith(".pdf"):
        target_name = sanitize_filename(f"{target_name}.pdf")
    out_path = job.work_dir / target_name

    # Count approved matches; if zero, preserve original PDF byte-for-byte!
    approved_count = sum(
        1 for m in all_matches if m["match_id"] not in excluded_ids and m["safety"] != "skipped"
    )
    if approved_count == 0:
        shutil.copy2(document.file_path, out_path)
        skipped_count = len(all_matches)
        job.warnings.append(
            "No matching text was replaced. The original PDF was preserved unchanged."
        )
        job.warnings.extend(analysis["warnings"])
        job.output_path = out_path
        job.output_filename = target_name
        job.output_media_type = "application/pdf"
        job.metadata = {
            "document_type": "pdf",
            "pages_analyzed": analysis["pages_analyzed"],
            "total_pages": analysis["total_pages"],
            "total_matches": len(all_matches),
            "rule_counts": analysis["rule_counts"],
            "succeeded": 0,
            "skipped": skipped_count,
            "failed": 0,
            "no_changes": True,
            "scanned_pages": analysis["scanned_pages"],
            "duration_seconds": round(time.perf_counter() - t0, 3),
            "original_size_bytes": document.size_bytes,
            "output_size_bytes": out_path.stat().st_size,
            "redaction_mode": "unchanged_original_copy",
        }
        return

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
                        pad_y = min(0.8, rect.height * 0.06)
                        redact_rect = pymupdf.Rect(
                            rect.x0 - 0.3,
                            rect.y0 + pad_y,
                            rect.x1 + 0.3,
                            rect.y1 - pad_y,
                        )
                        page.add_redact_annot(redact_rect, fill=None)

                    page.apply_redactions(
                        images=pymupdf.PDF_REDACT_IMAGE_NONE,
                        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                    )

                    # Step 2: Insert replacement strings at original baseline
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
        "rule_counts": analysis["rule_counts"],
        "succeeded": succeeded,
        "skipped": skipped,
        "failed": failed,
        "no_changes": False,
        "scanned_pages": analysis["scanned_pages"],
        "duration_seconds": duration,
        "original_size_bytes": document.size_bytes,
        "output_size_bytes": out_path.stat().st_size,
        "redaction_mode": "true_content_removal",
    }


# ---------------------------------------------------------------------------
# DOCX OOXML engine (covers body, tables, nested tables, ALL headers/footers,
# hyperlinks, content controls <w:sdt>, tracked insertions, and text boxes)
# ---------------------------------------------------------------------------


def _describe_paragraph_location(p_elem: Any, part_label: str) -> str:
    """Return human-readable location label including Table / Text Box / Content Control."""
    tags: list[str] = []
    node = p_elem.getparent()
    in_txbx = False
    in_sdt = False
    in_tbl = False
    in_link = False
    while node is not None:
        tag = node.tag
        if tag == _TAG_TXBX:
            in_txbx = True
        elif tag == _TAG_SDT:
            in_sdt = True
        elif tag == _TAG_TBL:
            in_tbl = True
        elif tag == _TAG_HYPERLINK:
            in_link = True
        node = node.getparent()

    if in_txbx:
        tags.append("Text Box")
    if in_sdt:
        tags.append("Content Control")
    if in_tbl:
        tags.append("Table")
    if in_link:
        tags.append("Link")
    return f"{part_label} ({', '.join(tags)})" if tags else part_label


def _iter_docx_xml_paragraphs(doc: DocxDocument) -> list[tuple[str, str, Any]]:
    """Collect every unique <w:p> across document body and ALL header/footer XML parts."""
    parts: list[tuple[str, Any]] = [("Body", doc.part)]
    seen_partnames: set[str] = {str(doc.part.partname)}

    # Collect every related header/footer part (default, first-page, even-page, or custom)
    for rel in doc.part.rels.values():
        if rel.is_external:
            continue
        rel_type = (rel.reltype or "").lower()
        if "/header" not in rel_type and "/footer" not in rel_type:
            continue
        target = getattr(rel, "target_part", None)
        if target is None or not hasattr(target, "element"):
            continue
        pname = str(getattr(target, "partname", ""))
        if pname in seen_partnames:
            continue
        seen_partnames.add(pname)
        label = "Header" if "/header" in rel_type else "Footer"
        parts.append((label, target))

    # Also ensure section header/footer references are included (covers edge-case templates)
    for section in doc.sections:
        for attr, label in (
            ("header", "Header"),
            ("first_page_header", "Header (First Page)"),
            ("even_page_header", "Header (Even Page)"),
            ("footer", "Footer"),
            ("first_page_footer", "Footer (First Page)"),
            ("even_page_footer", "Footer (Even Page)"),
        ):
            hf = getattr(section, attr, None)
            if hf is None or getattr(hf, "is_linked_to_previous", False):
                continue
            part = getattr(hf, "part", None)
            if part is None or not hasattr(part, "element"):
                continue
            pname = str(getattr(part, "partname", ""))
            if pname in seen_partnames:
                continue
            seen_partnames.add(pname)
            parts.append((label, part))

    collected: list[tuple[str, str, Any]] = []
    seen_p_ids: set[int] = set()
    for part_idx, (part_label, part) in enumerate(parts):
        root = part.element
        for p_idx, p_elem in enumerate(root.iter(_TAG_P)):
            if id(p_elem) in seen_p_ids:
                continue
            seen_p_ids.add(id(p_elem))
            loc_id = f"p{part_idx}_{p_idx}"
            label = _describe_paragraph_location(p_elem, part_label)
            collected.append((loc_id, label, p_elem))
    return collected


def _extract_paragraph_segments(p_elem: Any) -> tuple[str, list[tuple[int, int, Any | None]]]:
    """Flatten own inline tokens of <w:p> (excluding nested <w:p> inside text boxes).

    Returns (full_text, segments) where each segment is (start, end, w_t_element_or_None).
    """
    parts: list[str] = []
    segments: list[tuple[int, int, Any | None]] = []
    pos = 0

    def _walk(node: Any) -> None:
        nonlocal pos
        for child in node:
            tag = child.tag
            # Do NOT descend into nested paragraphs (e.g., text boxes inside paragraphs);
            # those <w:p> elements are visited separately once in _iter_docx_xml_paragraphs!
            if tag in (_TAG_P, _TAG_TXBX, _TAG_TBL):
                continue
            if tag == _TAG_T:
                txt = child.text or ""
                if txt:
                    parts.append(txt)
                    segments.append((pos, pos + len(txt), child))
                    pos += len(txt)
            elif tag == _TAG_TAB:
                parts.append("\t")
                segments.append((pos, pos + 1, None))
                pos += 1
            elif tag in (_TAG_BR, _TAG_CR):
                parts.append("\n")
                segments.append((pos, pos + 1, None))
                pos += 1
            elif tag == _TAG_NBHYPHEN:
                parts.append("-")
                segments.append((pos, pos + 1, None))
                pos += 1
            else:
                _walk(child)

    _walk(p_elem)
    return "".join(parts), segments


def _docx_element_warnings(doc: DocxDocument) -> list[str]:
    warnings: list[str] = []
    found_txbx = False
    found_smartart = False
    found_sdt = False

    parts_to_check = [doc.part]
    for rel in doc.part.rels.values():
        if rel.is_external:
            continue
        target = getattr(rel, "target_part", None)
        if target is not None and hasattr(target, "element"):
            rel_type = (rel.reltype or "").lower()
            if "/header" in rel_type or "/footer" in rel_type:
                parts_to_check.append(target)

    for part in parts_to_check:
        xml = part.element.xml
        if "w:txbxContent" in xml:
            found_txbx = True
        if "dgm:" in xml:
            found_smartart = True
        if "w:sdt" in xml:
            found_sdt = True

    if found_txbx:
        warnings.append(
            "Document contains text box(es); matching text inside text boxes is scanned "
            "and replaced where accessible. Verify visual layout in Word."
        )
    if found_sdt:
        warnings.append(
            "Document contains Word content control(s); matching text inside controls is "
            "scanned and replaced where editable."
        )
    if found_smartart:
        warnings.append("Document contains SmartArt graphics; SmartArt labels are not modified.")
    return warnings


def _replace_in_xml_segments(
    segments: list[tuple[int, int, Any | None]],
    approved: list[tuple[int, int, str]],
) -> int:
    """Replace matched spans directly inside <w:t> elements preserving all run styling."""
    if not approved or not segments:
        return 0

    applied = 0
    for m_start, m_end, replacement in sorted(approved, key=lambda x: x[0], reverse=True):
        inserted = False
        for seg_start, seg_end, elem in segments:
            if elem is None or seg_end <= m_start or seg_start >= m_end:
                continue
            cur_text = elem.text or ""
            local_start = max(0, m_start - seg_start)
            local_end = min(seg_end - seg_start, m_end - seg_start)
            prefix = cur_text[:local_start]
            suffix = cur_text[local_end:]
            new_text = f"{prefix}{replacement}{suffix}" if not inserted else f"{prefix}{suffix}"
            elem.text = new_text
            if new_text and (new_text[0].isspace() or new_text[-1].isspace()):
                elem.set(_XML_SPACE, "preserve")
            inserted = True
        if inserted:
            applied += 1
    return applied


def _analyze_docx(file_path: Path, rules: list[ReplaceRule]) -> dict[str, Any]:
    doc = DocxDocument(str(file_path))
    paragraphs = _iter_docx_xml_paragraphs(doc)
    matches: list[dict[str, Any]] = []
    rule_counts = _init_rule_counts(rules)

    for loc_id, location_label, p_elem in paragraphs:
        text, _segments = _extract_paragraph_segments(p_elem)
        if not text:
            continue
        found = _find_non_overlapping_matches(text, rules)
        for m_idx, (start, end, rule) in enumerate(found):
            rule_counts[rule.rule_id] = rule_counts.get(rule.rule_id, 0) + 1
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
        "rule_counts": rule_counts,
        "pages_with_matches": [1] if matches else [],
        "scanned_pages": [],
        "matches": matches,
        "warnings": _docx_element_warnings(doc),
    }


def _apply_docx_replacements(
    job: JobRecord,
    document: DocumentRecord,
    rules: list[ReplaceRule],
    excluded_ids: set[str],
    output_filename: str | None,
) -> None:
    t0 = time.perf_counter()
    doc = DocxDocument(str(document.file_path))
    paragraphs = _iter_docx_xml_paragraphs(doc)
    rule_counts = _init_rule_counts(rules)

    total_matches = 0
    succeeded = 0
    skipped = 0
    failed = 0

    job.update_progress(
        status=JobStatus.PROCESSING,
        stage="Scanning & replacing text across DOCX XML parts",
        total_pages=max(1, len(paragraphs)),
        processed_pages=0,
    )

    for idx, (loc_id, _label, p_elem) in enumerate(paragraphs, start=1):
        job.check_cancelled()
        text, segments = _extract_paragraph_segments(p_elem)
        if text:
            found = _find_non_overlapping_matches(text, rules)
            total_matches += len(found)
            approved: list[tuple[int, int, str]] = []
            for m_idx, (start, end, rule) in enumerate(found):
                rule_counts[rule.rule_id] = rule_counts.get(rule.rule_id, 0) + 1
                match_id = f"docx_{loc_id}_{start}_{end}_{m_idx}"
                if match_id in excluded_ids:
                    skipped += 1
                else:
                    approved.append((start, end, rule.replace_text))
            if approved:
                try:
                    succeeded += _replace_in_xml_segments(segments, approved)
                except Exception:
                    failed += len(approved)
        if idx % 20 == 0 or idx == len(paragraphs):
            job.update_progress(processed_pages=idx)

    job.warnings.extend(_docx_element_warnings(doc))
    stem = Path(document.filename).stem
    target_name = sanitize_filename(output_filename or f"{stem}_replaced.docx")
    if not target_name.lower().endswith(".docx"):
        target_name = sanitize_filename(f"{target_name}.docx")
    out_path = job.work_dir / target_name

    # CRITICAL FIX: Avoid re-serializing/shrinking DOCX when zero replacements occurred!
    no_changes = succeeded == 0
    if no_changes:
        shutil.copy2(document.file_path, out_path)
        job.warnings.append(
            "No matching text was replaced. The original DOCX file was preserved byte-for-byte."
        )
        redaction_mode = "unchanged_original_copy"
    else:
        job.update_progress(status=JobStatus.FINALIZING, stage="Saving modified DOCX")
        doc.save(str(out_path))
        redaction_mode = "ooxml_run_preserving"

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
        "rule_counts": rule_counts,
        "succeeded": succeeded,
        "skipped": skipped,
        "failed": failed,
        "no_changes": no_changes,
        "scanned_pages": [],
        "duration_seconds": duration,
        "original_size_bytes": document.size_bytes,
        "output_size_bytes": out_path.stat().st_size,
        "redaction_mode": redaction_mode,
    }


def _ensure_doc_as_docx(document: DocumentRecord, settings: Settings | None) -> Path:
    """Convert legacy .doc to cached .docx inside isolated doc dir so analyze/apply match."""
    cached = document.work_dir / "_converted_from_doc.docx"
    if cached.exists() and cached.stat().st_size > 0:
        return cached
    if settings is None:
        raise ValidationError("Server configuration unavailable for .DOC conversion.")
    tmp_dir = document.work_dir / "_doc_conv_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out = convert_with_libreoffice(document.file_path, "docx", tmp_dir, settings)
    out.replace(cached)
    return cached


def analyze_document_matches(
    document: DocumentRecord,
    rules: list[ReplaceRule],
    page_range: str | None = None,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    if not rules or all(not r.find_text for r in rules):
        raise ValidationError("Add at least one replacement rule with text to find.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot analyze a password-protected document.",
            code="PASSWORD_REQUIRED",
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
    if document.extension == ".doc":
        converted_docx = _ensure_doc_as_docx(document, settings)
        result = _analyze_docx(converted_docx, rules)
        result["warnings"].append(
            "Legacy .DOC converted to .DOCX via LibreOffice for inspection; "
            "output will be exported as .DOCX."
        )
        result["converted_from"] = ".doc"
        return result
    raise ValidationError("Smart Replace supports PDF, DOCX, and DOC files.")


def smart_replace_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    rules: list[ReplaceRule],
    page_range: str | None = None,
    excluded_match_ids: list[str] | None = None,
    output_filename: str | None = None,
    settings: Settings | None = None,
) -> None:
    if not rules or all(not r.find_text for r in rules):
        raise ValidationError("Add at least one replacement rule with text to find.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot modify a password-protected document.",
            code="PASSWORD_REQUIRED",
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
    elif document.extension == ".doc":
        converted_docx = _ensure_doc_as_docx(document, settings)
        proxy_record = DocumentRecord(
            document_id=document.document_id,
            session_owner=document.session_owner,
            filename=f"{Path(document.filename).stem}.docx",
            extension=".docx",
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_path=converted_docx,
            work_dir=document.work_dir,
            size_bytes=document.size_bytes,
            page_count=document.page_count,
        )
        _apply_docx_replacements(job, proxy_record, rules, excluded, output_filename)
        job.metadata["converted_from"] = ".doc"
        job.warnings.append(
            "Legacy .DOC input was converted via LibreOffice; downloaded output is .DOCX."
        )
    else:
        raise ValidationError("Smart Replace supports PDF, DOCX, and DOC files.")
