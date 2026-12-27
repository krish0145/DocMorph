"""Smart Page Number Modification for PDF (safe margin-band detection) and DOCX/DOC.

Guarantees:
- PDF detection inspects ONLY isolated margin bands (top 10% / bottom 10%) so body
  numbers, roll numbers, and dates are never altered.
- DOCX/DOC supports native automatic Word `<w:fldSimple w:instr="PAGE"/>` and
  `NUMPAGES` XML fields plus `<w:pgNumType w:start="N"/>` restart!
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import pymupdf
from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.smart_replace import _ensure_doc_as_docx
from app.utils.page_ranges import parse_page_selection

PageNumMode = Literal["add", "remove", "replace", "restart"]
PageNumFormat = Literal["numeric", "roman_lower", "roman_upper", "page_x_of_y", "x_of_y"]
PageNumPosition = Literal["header", "footer"]
PageNumAlign = Literal["left", "center", "right"]

_MARGIN_PAGE_NUM_RE = re.compile(
    r"^\s*(?:page\s+)?(?:\d{1,5}|[ivxlcdm]{1,8})(?:\s*(?:of|/)\s*(?:\d{1,5}|[ivxlcdm]{1,8}))?\s*$",
    re.IGNORECASE,
)


def _to_roman(num: int, *, upper: bool = True) -> str:
    if num <= 0:
        return str(num)
    pairs = [
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ]
    out: list[str] = []
    rem = num
    for val, sym in pairs:
        while rem >= val:
            out.append(sym)
            rem -= val
    result = "".join(out)
    return result if upper else result.lower()


def format_page_number(
    index_num: int,
    total_display: int,
    fmt: PageNumFormat,
) -> str:
    if fmt == "roman_lower":
        return _to_roman(index_num, upper=False)
    if fmt == "roman_upper":
        return _to_roman(index_num, upper=True)
    if fmt == "page_x_of_y":
        return f"Page {index_num} of {total_display}"
    if fmt == "x_of_y":
        return f"{index_num} / {total_display}"
    return str(index_num)


def _hex_to_rgb_floats(hex_color: str) -> tuple[float, float, float]:
    c = (hex_color or "#334155").strip().lstrip("#")
    if len(c) != 6:
        return (0.2, 0.25, 0.33)
    try:
        return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)
    except ValueError:
        return (0.2, 0.25, 0.33)


def _detect_pdf_margin_page_number_rects(
    page: pymupdf.Page,
) -> list[tuple[pymupdf.Rect, str]]:
    """Detect strictly isolated page-number text inside top 10% or bottom 10% margin bands."""
    h = float(page.rect.height)
    top_limit = h * 0.10
    bottom_limit = h * 0.90
    hits: list[tuple[pymupdf.Rect, str]] = []

    raw = page.get_text("dict")
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            rect = pymupdf.Rect(line["bbox"])
            in_band = rect.y1 <= top_limit or rect.y0 >= bottom_limit
            if not in_band:
                continue
            text = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
            if text and _MARGIN_PAGE_NUM_RE.match(text):
                hits.append((rect, text))
    return hits


def _process_pdf_page_numbers(
    job: JobRecord,
    document: DocumentRecord,
    *,
    mode: PageNumMode,
    fmt: PageNumFormat,
    start_number: int,
    position: PageNumPosition,
    alignment: PageNumAlign,
    font_name: str,
    font_size: float,
    color_hex: str,
    page_range: str | None,
    skip_first_page: bool,
    output_filename: str | None,
) -> None:
    doc = pymupdf.open(str(document.file_path))
    try:
        total = doc.page_count
        target_pages = (
            parse_page_selection(page_range, total)
            if page_range and page_range.strip()
            else list(range(1, total + 1))
        )
        if skip_first_page and 1 in target_pages:
            target_pages.remove(1)
        target_set = set(target_pages)

        job.update_progress(
            status=JobStatus.PROCESSING,
            stage=f"Applying page numbers ({mode})",
            total_pages=total,
            processed_pages=0,
        )

        removed_count = 0
        added_count = 0
        rgb = _hex_to_rgb_floats(color_hex)
        safe_font = font_name if font_name in {"helv", "tiro", "cour"} else "helv"
        fsize = max(7.0, min(28.0, font_size))
        total_display = start_number + len(target_pages) - 1 if target_pages else total

        seq_num = start_number
        for pno in range(1, total + 1):
            job.check_cancelled()
            page = doc[pno - 1]
            if pno in target_set:
                if mode in {"remove", "replace", "restart"}:
                    hits = _detect_pdf_margin_page_number_rects(page)
                    if hits:
                        for rect, _txt in hits:
                            page.add_redact_annot(
                                pymupdf.Rect(rect.x0 - 1, rect.y0 - 1, rect.x1 + 1, rect.y1 + 1),
                                fill=None,
                            )
                        page.apply_redactions(
                            images=pymupdf.PDF_REDACT_IMAGE_NONE,
                            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                        )
                        removed_count += len(hits)

                if mode in {"add", "replace", "restart"}:
                    label = format_page_number(seq_num, total_display, fmt)
                    seq_num += 1
                    pw = float(page.rect.width)
                    ph = float(page.rect.height)
                    tw = pymupdf.get_text_length(label, fontname=safe_font, fontsize=fsize)
                    if alignment == "left":
                        x = 36.0
                    elif alignment == "right":
                        x = max(36.0, pw - tw - 36.0)
                    else:
                        x = max(12.0, (pw - tw) / 2.0)
                    y = 28.0 if position == "header" else ph - 20.0
                    page.insert_text(
                        pymupdf.Point(x, y),
                        label,
                        fontname=safe_font,
                        fontsize=fsize,
                        color=rgb,
                        overlay=True,
                    )
                    added_count += 1
            job.update_progress(processed_pages=pno)

        stem = Path(document.filename).stem
        target_name = sanitize_filename(output_filename or f"{stem}_numbered.pdf")
        if not target_name.lower().endswith(".pdf"):
            target_name = sanitize_filename(f"{target_name}.pdf")
        out_path = job.work_dir / target_name
        doc.save(str(out_path), garbage=4, deflate=True, clean=True)
    finally:
        doc.close()

    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = "application/pdf"
    job.metadata = {
        "document_type": "pdf",
        "mode": mode,
        "format": fmt,
        "position": position,
        "alignment": alignment,
        "start_number": start_number,
        "removed_count": removed_count,
        "added_count": added_count,
        "native_word_fields": False,
        "output_size_bytes": out_path.stat().st_size,
    }


def _append_word_field(paragraph: object, instr: str) -> None:
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), instr)
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    paragraph._p.append(fld)


def _process_docx_page_numbers(
    job: JobRecord,
    document: DocumentRecord,
    *,
    mode: PageNumMode,
    fmt: PageNumFormat,
    start_number: int,
    position: PageNumPosition,
    alignment: PageNumAlign,
    font_size: float,
    color_hex: str,
    skip_first_page: bool,
    output_filename: str | None,
    settings: Settings | None,
) -> None:
    src_path = (
        _ensure_doc_as_docx(document, settings)
        if document.extension == ".doc"
        else document.file_path
    )
    doc = DocxDocument(str(src_path))
    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }
    hex_clean = (color_hex or "#334155").strip().lstrip("#")
    rgb = (
        RGBColor.from_string(hex_clean.upper())
        if len(hex_clean) == 6
        else RGBColor(0x33, 0x41, 0x55)
    )

    removed_count = 0
    added_count = 0

    for section in doc.sections:
        if skip_first_page:
            section.different_first_page_header_footer = True
        container = section.header if position == "header" else section.footer
        container.is_linked_to_previous = False

        if mode in {"remove", "replace", "restart"}:
            # Remove only PAGE / NUMPAGES field nodes safely without deleting custom header text
            for p in container.paragraphs:
                xml_elem = p._p
                for fld in list(xml_elem.findall(qn("w:fldSimple"))):
                    instr = (fld.get(qn("w:instr")) or "").upper()
                    if "PAGE" in instr or "NUMPAGES" in instr:
                        xml_elem.remove(fld)
                        removed_count += 1

        if mode in {"add", "replace", "restart"}:
            sect_pr = section._sectPr
            pg_num_type = sect_pr.find(qn("w:pgNumType"))
            if pg_num_type is None:
                pg_num_type = parse_xml(f'<w:pgNumType xmlns:w="{sect_pr.nsmap["w"]}"/>')
                sect_pr.append(pg_num_type)
            pg_num_type.set(qn("w:start"), str(max(1, start_number)))
            if fmt == "roman_lower":
                pg_num_type.set(qn("w:fmt"), "lowerRoman")
            elif fmt == "roman_upper":
                pg_num_type.set(qn("w:fmt"), "upperRoman")
            else:
                pg_num_type.set(qn("w:fmt"), "decimal")

            p = container.add_paragraph()
            p.alignment = align_map.get(alignment, WD_ALIGN_PARAGRAPH.CENTER)
            if fmt in {"page_x_of_y", "x_of_y"}:
                prefix = p.add_run("Page " if fmt == "page_x_of_y" else "")
                prefix.font.size = Pt(font_size)
                prefix.font.color.rgb = rgb
                _append_word_field(p, " PAGE ")
                mid = p.add_run(" of " if fmt == "page_x_of_y" else " / ")
                mid.font.size = Pt(font_size)
                mid.font.color.rgb = rgb
                _append_word_field(p, " NUMPAGES ")
            else:
                _append_word_field(p, " PAGE ")
            added_count += 1

    stem = Path(document.filename).stem
    target_name = sanitize_filename(output_filename or f"{stem}_numbered.docx")
    if not target_name.lower().endswith(".docx"):
        target_name = sanitize_filename(f"{target_name}.docx")
    out_path = job.work_dir / target_name
    doc.save(str(out_path))

    job.warnings.append(
        "Word page numbers use native automatic PAGE / NUMPAGES fields; Word and LibreOffice "
        "update rendered numbers dynamically when opened."
    )
    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    job.metadata = {
        "document_type": "docx",
        "converted_from": ".doc" if document.extension == ".doc" else None,
        "mode": mode,
        "format": fmt,
        "position": position,
        "alignment": alignment,
        "start_number": start_number,
        "removed_count": removed_count,
        "added_count": added_count,
        "native_word_fields": True,
        "output_size_bytes": out_path.stat().st_size,
    }


def modify_page_numbers_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    mode: PageNumMode = "add",
    fmt: PageNumFormat = "numeric",
    start_number: int = 1,
    position: PageNumPosition = "footer",
    alignment: PageNumAlign = "center",
    font_name: str = "helv",
    font_size: float = 10.0,
    color_hex: str = "#334155",
    page_range: str | None = None,
    skip_first_page: bool = False,
    output_filename: str | None = None,
    settings: Settings | None = None,
) -> None:
    if document.is_encrypted:
        raise ValidationError("Cannot modify a password-protected PDF.", code="PASSWORD_REQUIRED")
    if start_number < 1:
        raise ValidationError("Starting page number must be at least 1.")

    if document.extension == ".pdf":
        _process_pdf_page_numbers(
            job,
            document,
            mode=mode,
            fmt=fmt,
            start_number=start_number,
            position=position,
            alignment=alignment,
            font_name=font_name,
            font_size=font_size,
            color_hex=color_hex,
            page_range=page_range,
            skip_first_page=skip_first_page,
            output_filename=output_filename,
        )
    elif document.extension in {".docx", ".doc"}:
        _process_docx_page_numbers(
            job,
            document,
            mode=mode,
            fmt=fmt,
            start_number=start_number,
            position=position,
            alignment=alignment,
            font_size=font_size,
            color_hex=color_hex,
            skip_first_page=skip_first_page,
            output_filename=output_filename,
            settings=settings,
        )
    else:
        raise ValidationError("Page Number Modification supports PDF, DOCX, and DOC files.")
