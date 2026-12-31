"""Universal document conversion engine (PDF, DOCX, DOC, TXT, MD, images).

Note: Scanned PDF -> Searchable PDF is implemented in Phase 3C (OCR Scanner).
"""

from __future__ import annotations

import html
import shutil
import zipfile
from pathlib import Path
from typing import Any, Literal

import pymupdf
from docx import Document as DocxDocument
from pdf2docx import Converter as Pdf2DocxConverter
from PIL import Image
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import ensure_safe_pil_image, sanitize_filename
from app.utils.page_ranges import parse_page_selection

PageSizePreset = Literal["a4", "letter", "original"]
OrientationPreset = Literal["portrait", "landscape"]


def _parse_hex_color(hex_color: str) -> tuple[int, int, int]:
    cleaned = (hex_color or "#FFFFFF").strip().lstrip("#")
    if len(cleaned) != 6:
        return (255, 255, 255)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (255, 255, 255)


def _has_non_latin1(text: str) -> bool:
    return any(ord(ch) > 255 for ch in text)


def _render_unicode_text_via_libreoffice(
    text: str,
    out_path: Path,
    settings: Settings,
    *,
    page_size: PageSizePreset = "a4",
    margin_mm: float = 18.0,
) -> tuple[int, bool]:
    """Render UTF-8 Unicode text (Hindi, Gujarati, etc.) via LibreOffice/HarfBuzz."""
    size_css = "letter" if page_size == "letter" else "A4"
    margin = max(6.0, min(40.0, margin_mm))
    escaped = html.escape(text.replace("\r\n", "\n"))
    html_doc = (
        "<!doctype html>"
        '<html lang="en"><head><meta charset="utf-8">'
        "<style>"
        f"@page {{ size: {size_css}; margin: {margin:.1f}mm; }}"
        "body {"
        '  font-family: "Nirmala UI", "Noto Sans Devanagari", "Noto Sans Gujarati", '
        '"Noto Sans", "Mangal", "Shruti", "DejaVu Sans", sans-serif;'
        "  font-size: 11pt; line-height: 1.5; color: #111827;"
        "  white-space: pre-wrap; word-wrap: break-word; margin: 0;"
        "}"
        "</style></head>"
        f"<body>{escaped}</body></html>"
    )
    html_path = out_path.parent / f"{out_path.stem}_unicode_src.html"
    try:
        html_path.write_text(html_doc, encoding="utf-8")
        pdf_path = convert_with_libreoffice(
            html_path, "pdf", out_path.parent, settings, timeout_seconds=90
        )
        if pdf_path.resolve() != out_path.resolve():
            pdf_path.replace(out_path)
        doc = pymupdf.open(str(out_path))
        try:
            pages = doc.page_count
        finally:
            doc.close()
        return pages, True
    finally:
        html_path.unlink(missing_ok=True)


def render_text_to_pdf(
    text: str,
    out_path: Path,
    *,
    page_size: PageSizePreset = "a4",
    margin_mm: float = 18.0,
    settings: Settings | None = None,
) -> tuple[int, str]:
    """Render UTF-8 text/Markdown to PDF.

    Uses LibreOffice (HarfBuzz complex-script shaping + system/Noto Indic fonts) when
    non-Latin-1 characters (e.g., Hindi, Gujarati) are present so scripts render cleanly.
    Returns (page_count, engine_used).
    """
    if _has_non_latin1(text) and settings is not None:
        try:
            pages, ok = _render_unicode_text_via_libreoffice(
                text, out_path, settings, page_size=page_size, margin_mm=margin_mm
            )
            if ok:
                return pages, "libreoffice_unicode"
        except Exception:
            pass

    w, h = LETTER if page_size == "letter" else A4
    margin = max(6.0, min(40.0, margin_mm)) * mm
    c = rl_canvas.Canvas(str(out_path), pagesize=(w, h))
    font_name = "Helvetica"
    font_size = 10.5
    line_height = 14.5
    max_width = w - 2 * margin
    y = h - margin
    pages = 1

    c.setFont(font_name, font_size)
    for raw_line in text.replace("\r\n", "\n").split("\n"):
        if not raw_line.strip():
            y -= line_height
            if y < margin:
                c.showPage()
                c.setFont(font_name, font_size)
                y = h - margin
                pages += 1
            continue

        # Wrap lines conservatively to stay within margins
        words = raw_line.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            safe_cand = candidate.encode("latin-1", errors="replace").decode("latin-1")
            if c.stringWidth(safe_cand, font_name, font_size) <= max_width or not current:
                current = candidate
            else:
                if y < margin:
                    c.showPage()
                    c.setFont(font_name, font_size)
                    y = h - margin
                    pages += 1
                c.drawString(
                    margin,
                    y,
                    current.encode("latin-1", errors="replace").decode("latin-1"),
                )
                y -= line_height
                current = word
        if current:
            if y < margin:
                c.showPage()
                c.setFont(font_name, font_size)
                y = h - margin
                pages += 1
            c.drawString(
                margin,
                y,
                current.encode("latin-1", errors="replace").decode("latin-1"),
            )
            y -= line_height

    c.save()
    return pages, "reportlab"


def images_to_pdf(
    image_paths: list[Path],
    out_path: Path,
    *,
    page_size: PageSizePreset = "a4",
    orientation: OrientationPreset = "portrait",
    margin_mm: float = 10.0,
    fit_to_page: bool = True,
    quality: int = 85,
    background_color: str = "#FFFFFF",
) -> int:
    """Convert one or more images into a single PDF preserving aspect ratio."""
    if not image_paths:
        raise ValidationError("Select at least one image to convert.")
    bg_rgb = _parse_hex_color(background_color)
    bg_pdf = (bg_rgb[0] / 255.0, bg_rgb[1] / 255.0, bg_rgb[2] / 255.0)
    margin_pt = max(0.0, min(40.0, margin_mm)) * (72.0 / 25.4)
    clamped_q = max(30, min(100, quality))

    doc = pymupdf.open()
    try:
        for img_path in image_paths:
            with Image.open(img_path) as im:
                ensure_safe_pil_image(im)
                im = im.convert("RGB")
                iw, ih = im.size
                if iw <= 0 or ih <= 0:
                    continue

                if page_size == "original":
                    pw = float(iw) + 2 * margin_pt
                    ph = float(ih) + 2 * margin_pt
                else:
                    base_w, base_h = LETTER if page_size == "letter" else A4
                    if orientation == "landscape":
                        pw, ph = max(base_w, base_h), min(base_w, base_h)
                    else:
                        pw, ph = min(base_w, base_h), max(base_w, base_h)

                page = doc.new_page(width=pw, height=ph)
                if bg_rgb != (255, 255, 255):
                    page.draw_rect(page.rect, color=None, fill=bg_pdf)

                avail_w = max(10.0, pw - 2 * margin_pt)
                avail_h = max(10.0, ph - 2 * margin_pt)
                if fit_to_page:
                    ratio = min(avail_w / iw, avail_h / ih)
                else:
                    ratio = min(1.0, avail_w / iw, avail_h / ih)

                draw_w = iw * ratio
                draw_h = ih * ratio
                x0 = (pw - draw_w) / 2.0
                y0 = (ph - draw_h) / 2.0
                target_rect = pymupdf.Rect(x0, y0, x0 + draw_w, y0 + draw_h)

                # Encode cleanly as JPEG for smaller PDF size
                import io

                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=clamped_q, optimize=True)
                page.insert_image(target_rect, stream=buf.getvalue())

        if doc.page_count == 0:
            raise ValidationError("No valid image pages could be created.")
        doc.save(str(out_path), garbage=3, deflate=True)
        return doc.page_count
    finally:
        doc.close()


def ensure_document_as_pdf(
    document: DocumentRecord,
    work_dir: Path,
    settings: Settings,
) -> tuple[Path, bool]:
    """Return a PDF path for any supported document (native copy or explicit conversion).

    Returns (pdf_path, was_converted).
    """
    ext = document.extension
    if ext == ".pdf":
        return document.file_path, False
    out_dir = work_dir / f"conv_{document.document_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    if ext in {".docx", ".doc"}:
        pdf_path = convert_with_libreoffice(
            document.file_path, "pdf", out_dir, settings, timeout_seconds=120
        )
        return pdf_path, True
    if ext in {".txt", ".md"}:
        text = document.file_path.read_text(encoding="utf-8", errors="replace")
        pdf_path = out_dir / f"{Path(document.filename).stem}.pdf"
        render_text_to_pdf(text, pdf_path, settings=settings)
        return pdf_path, True
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        pdf_path = out_dir / f"{Path(document.filename).stem}.pdf"
        images_to_pdf([document.file_path], pdf_path)
        return pdf_path, True
    raise ValidationError(f"Format '{ext}' cannot be converted to PDF automatically.")


def convert_files_task(
    job: JobRecord,
    documents: list[DocumentRecord],
    settings: Settings,
    *,
    target_format: str,
    page_range: str | None = None,
    dpi: int = 150,
    page_size: PageSizePreset = "a4",
    orientation: OrientationPreset = "portrait",
    margin_mm: float = 10.0,
    fit_to_page: bool = True,
    quality: int = 85,
    background_color: str = "#FFFFFF",
    output_filename: str | None = None,
) -> None:
    if not documents:
        raise ValidationError("Upload at least one file to convert.")

    target = target_format.strip().lower().lstrip(".")
    primary = documents[0]
    src_ext = primary.extension.lstrip(".")
    stem = Path(primary.filename).stem
    safe_dpi = max(72, min(400, int(dpi)))

    job.update_progress(
        status=JobStatus.PROCESSING,
        stage=f"Converting {src_ext.upper()} to {target.upper()}",
        total_pages=len(documents),
        processed_pages=0,
    )

    warnings: list[str] = []
    meta: dict[str, Any] = {
        "source_format": f".{src_ext}",
        "target_format": f".{target}",
        "files_input": len(documents),
        "original_size_bytes": sum(d.size_bytes for d in documents),
    }

    # --- Multiple images -> single PDF ---
    image_exts = {"png", "jpg", "jpeg", "webp", "tif", "tiff"}
    if target == "pdf" and all(d.extension.lstrip(".") in image_exts for d in documents):
        final_name = sanitize_filename(
            output_filename or (f"{stem}.pdf" if len(documents) == 1 else "docmorph_images.pdf")
        )
        if not final_name.lower().endswith(".pdf"):
            final_name = sanitize_filename(f"{final_name}.pdf")
        out_path = job.work_dir / final_name
        pages = images_to_pdf(
            [d.file_path for d in documents],
            out_path,
            page_size=page_size,
            orientation=orientation,
            margin_mm=margin_mm,
            fit_to_page=fit_to_page,
            quality=quality,
            background_color=background_color,
        )
        media_type = "application/pdf"
        meta["pages_output"] = pages

    # --- Single-document conversions ---
    elif target == "pdf" and src_ext in {"docx", "doc"}:
        out_pdf = convert_with_libreoffice(primary.file_path, "pdf", job.work_dir, settings)
        final_name = sanitize_filename(output_filename or f"{stem}.pdf")
        if not final_name.lower().endswith(".pdf"):
            final_name = sanitize_filename(f"{final_name}.pdf")
        out_path = job.work_dir / final_name
        if out_pdf != out_path:
            out_pdf.replace(out_path)
        media_type = "application/pdf"
        warnings.append(
            "Converted using local LibreOffice; minor layout or font differences vs "
            "Microsoft Word are possible."
        )

    elif target == "docx" and src_ext == "doc":
        out_docx = convert_with_libreoffice(primary.file_path, "docx", job.work_dir, settings)
        final_name = sanitize_filename(output_filename or f"{stem}.docx")
        if not final_name.lower().endswith(".docx"):
            final_name = sanitize_filename(f"{final_name}.docx")
        out_path = job.work_dir / final_name
        if out_docx != out_path:
            out_docx.replace(out_path)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        warnings.append("Legacy .DOC converted to .DOCX via LibreOffice.")

    elif target == "docx" and src_ext == "pdf":
        final_name = sanitize_filename(output_filename or f"{stem}.docx")
        if not final_name.lower().endswith(".docx"):
            final_name = sanitize_filename(f"{final_name}.docx")
        out_path = job.work_dir / final_name
        cv = Pdf2DocxConverter(str(primary.file_path))
        try:
            cv.convert(str(out_path))
        finally:
            cv.close()
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        warnings.append(
            "PDF->DOCX reconstruction is best-effort via pdf2docx; complex tables, "
            "equations, or scanned PDFs may require manual adjustments."
        )

    elif target == "pdf" and src_ext in {"txt", "md"}:
        text = primary.file_path.read_text(encoding="utf-8", errors="replace")
        final_name = sanitize_filename(output_filename or f"{stem}.pdf")
        if not final_name.lower().endswith(".pdf"):
            final_name = sanitize_filename(f"{final_name}.pdf")
        out_path = job.work_dir / final_name
        pages_out, engine_used = render_text_to_pdf(
            text, out_path, page_size=page_size, margin_mm=margin_mm, settings=settings
        )
        meta["pages_output"] = pages_out
        meta["render_engine"] = engine_used
        media_type = "application/pdf"
        if engine_used == "libreoffice_unicode":
            warnings.append(
                "Rendered via LibreOffice for proper Unicode shaping (Hindi, Gujarati, etc.)."
            )
        elif _has_non_latin1(text):
            warnings.append(
                "Standard Helvetica PDF font used; install LibreOffice for Hindi/Gujarati "
                "Unicode rendering."
            )

    elif target in {"txt", "md"} and src_ext == "pdf":
        doc = pymupdf.open(str(primary.file_path))
        try:
            pages = (
                parse_page_selection(page_range, doc.page_count)
                if page_range and page_range.strip()
                else list(range(1, doc.page_count + 1))
            )
            chunks = [doc[p - 1].get_text("text", sort=True).strip() for p in pages]
            text = "\n\n".join(c for c in chunks if c)
        finally:
            doc.close()
        final_name = sanitize_filename(output_filename or f"{stem}.{target}")
        out_path = job.work_dir / final_name
        out_path.write_text(text, encoding="utf-8")
        media_type = (
            "text/markdown; charset=utf-8" if target == "md" else "text/plain; charset=utf-8"
        )

    elif target in {"txt", "md"} and src_ext == "docx":
        docx = DocxDocument(str(primary.file_path))
        lines = [p.text for p in docx.paragraphs if p.text.strip()]
        for table in docx.tables:
            for row in table.rows:
                lines.append(" | ".join(c.text.strip() for c in row.cells))
        final_name = sanitize_filename(output_filename or f"{stem}.{target}")
        out_path = job.work_dir / final_name
        out_path.write_text("\n\n".join(lines), encoding="utf-8")
        media_type = (
            "text/markdown; charset=utf-8" if target == "md" else "text/plain; charset=utf-8"
        )

    elif target in {"txt", "md"} and src_ext == "doc":
        out_txt = convert_with_libreoffice(primary.file_path, "txt", job.work_dir, settings)
        final_name = sanitize_filename(output_filename or f"{stem}.{target}")
        out_path = job.work_dir / final_name
        shutil.copy2(out_txt, out_path)
        media_type = (
            "text/markdown; charset=utf-8" if target == "md" else "text/plain; charset=utf-8"
        )

    elif target == "docx" and src_ext in {"txt", "md"}:
        text = primary.file_path.read_text(encoding="utf-8", errors="replace")
        docx = DocxDocument()
        for para in text.split("\n\n"):
            if para.strip():
                docx.add_paragraph(para.strip())
        final_name = sanitize_filename(output_filename or f"{stem}.docx")
        out_path = job.work_dir / final_name
        docx.save(str(out_path))
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    elif target in {"txt", "md"} and src_ext in {"txt", "md"}:
        final_name = sanitize_filename(output_filename or f"{stem}.{target}")
        out_path = job.work_dir / final_name
        shutil.copy2(primary.file_path, out_path)
        media_type = (
            "text/markdown; charset=utf-8" if target == "md" else "text/plain; charset=utf-8"
        )

    elif target in {"png", "jpg"} and src_ext == "pdf":
        doc = pymupdf.open(str(primary.file_path))
        try:
            pages = (
                parse_page_selection(page_range, doc.page_count)
                if page_range and page_range.strip()
                else list(range(1, doc.page_count + 1))
            )
            scale = safe_dpi / 72.0
            job.update_progress(total_pages=len(pages), processed_pages=0)
            rendered: list[tuple[str, Path]] = []
            img_dir = job.work_dir / "rendered"
            img_dir.mkdir(parents=True, exist_ok=True)
            for idx, pno in enumerate(pages, start=1):
                job.check_cancelled()
                pix = doc[pno - 1].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                img_name = f"{stem}_page_{pno:04d}.{target}"
                img_file = img_dir / img_name
                if target == "jpg":
                    pix.save(str(img_file), jpg_quality=max(30, min(100, quality)))
                else:
                    pix.save(str(img_file))
                rendered.append((img_name, img_file))
                job.update_progress(processed_pages=idx)
        finally:
            doc.close()

        meta["pages_output"] = len(rendered)
        meta["dpi"] = safe_dpi
        if len(rendered) == 1:
            r_name, r_path = rendered[0]
            final_name = sanitize_filename(output_filename or r_name)
            out_path = job.work_dir / final_name
            r_path.replace(out_path)
            media_type = "image/jpeg" if target == "jpg" else "image/png"
            meta["is_zip"] = False
        else:
            final_name = sanitize_filename(output_filename or f"{stem}_{target}_{safe_dpi}dpi.zip")
            if not final_name.lower().endswith(".zip"):
                final_name = sanitize_filename(f"{final_name}.zip")
            out_path = job.work_dir / final_name
            with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for r_name, r_path in rendered:
                    zf.write(r_path, arcname=r_name)
            media_type = "application/zip"
            meta["is_zip"] = True

    elif target in {"png", "jpg", "webp"} and src_ext in image_exts:
        final_name = sanitize_filename(output_filename or f"{stem}.{target}")
        out_path = job.work_dir / final_name
        with Image.open(primary.file_path) as im:
            ensure_safe_pil_image(im)
            save_fmt = "JPEG" if target == "jpg" else target.upper()
            if save_fmt == "JPEG":
                im = im.convert("RGB")
                im.save(str(out_path), format=save_fmt, quality=max(30, min(100, quality)))
            elif save_fmt == "WEBP":
                im.save(str(out_path), format=save_fmt, quality=max(30, min(100, quality)))
            else:
                im.save(str(out_path), format=save_fmt)
        media_type = f"image/{'jpeg' if target == 'jpg' else target}"

    else:
        raise ValidationError(
            f"Conversion from .{src_ext} to .{target} is not supported.",
            code="UNSUPPORTED_CONVERSION",
        )

    meta["output_size_bytes"] = out_path.stat().st_size
    job.warnings.extend(warnings)
    job.output_path = out_path
    job.output_filename = final_name
    job.output_media_type = media_type
    job.metadata = meta
