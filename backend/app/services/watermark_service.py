"""Add customizable text or image watermarks to PDF, DOCX, and DOC (exports PDF)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Literal

import pymupdf
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import ensure_safe_pil_image, sanitize_filename
from app.services.file_converter import ensure_document_as_pdf
from app.utils.page_ranges import parse_page_selection

WatermarkPosition = Literal[
    "center",
    "tiled",
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
]
PageTarget = Literal["all", "odd", "even", "range"]


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    cleaned = (hex_color or "#6366F1").strip().lstrip("#")
    if len(cleaned) != 6:
        return (0.39, 0.4, 0.95)
    try:
        return (
            int(cleaned[0:2], 16) / 255.0,
            int(cleaned[2:4], 16) / 255.0,
            int(cleaned[4:6], 16) / 255.0,
        )
    except ValueError:
        return (0.39, 0.4, 0.95)


def _anchor_xy(pw: float, ph: float, pos: WatermarkPosition) -> tuple[float, float]:
    if pos == "top_left":
        return (pw * 0.2, ph * 0.85)
    if pos == "top_right":
        return (pw * 0.8, ph * 0.85)
    if pos == "bottom_left":
        return (pw * 0.2, ph * 0.15)
    if pos == "bottom_right":
        return (pw * 0.8, ph * 0.15)
    return (pw * 0.5, ph * 0.5)


def _build_overlay_pdf(
    pw: float,
    ph: float,
    *,
    kind: Literal["text", "image"],
    text: str,
    font_size: float,
    color_hex: str,
    opacity: float,
    rotation: float,
    position: WatermarkPosition,
    image_path: Path | None,
    image_scale_pct: float,
) -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(pw, ph))
    safe_opacity = max(0.05, min(1.0, opacity))
    c.setFillAlpha(safe_opacity)
    c.setStrokeAlpha(safe_opacity)

    if kind == "text":
        r, g, b = _hex_to_rgb01(color_hex)
        c.setFillColorRGB(r, g, b)
        fsize = max(8.0, min(160.0, font_size))
        c.setFont("Helvetica-Bold", fsize)
        safe_txt = text.encode("latin-1", errors="replace").decode("latin-1")

        if position == "tiled":
            step_x = max(140.0, pw / 2.5)
            step_y = max(120.0, ph / 4.0)
            y = step_y * 0.5
            while y < ph + step_y:
                x = step_x * 0.35
                while x < pw + step_x:
                    c.saveState()
                    c.translate(x, y)
                    c.rotate(rotation)
                    c.drawCentredString(0, 0, safe_txt)
                    c.restoreState()
                    x += step_x
                y += step_y
        else:
            ax, ay = _anchor_xy(pw, ph, position)
            c.saveState()
            c.translate(ax, ay)
            c.rotate(rotation)
            c.drawCentredString(0, 0, safe_txt)
            c.restoreState()
    else:
        if image_path is None or not image_path.exists():
            raise ValidationError("Upload a PNG or JPG image for image watermarking.")
        with Image.open(image_path) as im:
            ensure_safe_pil_image(im)
            im_rgba = im.convert("RGBA")
            iw, ih = im_rgba.size
            max_w = pw * (max(5.0, min(95.0, image_scale_pct)) / 100.0)
            ratio = max_w / max(1.0, float(iw))
            draw_w = iw * ratio
            draw_h = ih * ratio
            ibuf = io.BytesIO()
            im_rgba.save(ibuf, format="PNG")
            ibuf.seek(0)
            reader = ImageReader(ibuf)
            ax, ay = _anchor_xy(pw, ph, position)
            c.saveState()
            c.translate(ax, ay)
            c.rotate(rotation)
            c.drawImage(
                reader,
                -draw_w / 2.0,
                -draw_h / 2.0,
                width=draw_w,
                height=draw_h,
                mask="auto",
            )
            c.restoreState()

    c.save()
    return buf.getvalue()


def add_watermark_task(
    job: JobRecord,
    document: DocumentRecord,
    settings: Settings,
    *,
    kind: Literal["text", "image"] = "text",
    text: str = "CONFIDENTIAL",
    font_size: float = 42.0,
    color_hex: str = "#6366F1",
    opacity: float = 0.25,
    rotation: float = 35.0,
    position: WatermarkPosition = "center",
    watermark_image: DocumentRecord | None = None,
    image_scale_pct: float = 35.0,
    page_target: PageTarget = "all",
    page_range: str | None = None,
    output_filename: str | None = None,
) -> None:
    if document.extension not in {".pdf", ".docx", ".doc"}:
        raise ValidationError("Add Watermark supports PDF, DOCX, and DOC documents.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot watermark a password-protected PDF.", code="PASSWORD_REQUIRED"
        )
    if kind == "text" and not text.strip():
        raise ValidationError("Enter watermark text.")
    if kind == "image" and (
        watermark_image is None or watermark_image.extension not in {".png", ".jpg", ".jpeg"}
    ):
        raise ValidationError("Upload a valid PNG or JPG watermark image.")

    src_pdf = document.file_path
    was_converted = False
    if document.extension != ".pdf":
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage=f"Converting {document.extension.upper()} to PDF via LibreOffice",
        )
        src_pdf, was_converted = ensure_document_as_pdf(document, job.work_dir, settings)
        job.warnings.append(
            f"Word document ({document.extension.upper()}) converted via LibreOffice; "
            "output is exported as PDF for consistent watermark placement."
        )

    doc = pymupdf.open(str(src_pdf))
    try:
        total = doc.page_count
        if page_target == "odd":
            targets = {p for p in range(1, total + 1) if p % 2 == 1}
        elif page_target == "even":
            targets = {p for p in range(1, total + 1) if p % 2 == 0}
        elif page_target == "range":
            targets = set(parse_page_selection(page_range or "", total))
        else:
            targets = set(range(1, total + 1))

        job.update_progress(
            status=JobStatus.PROCESSING,
            stage="Applying watermark overlay",
            total_pages=total,
            processed_pages=0,
        )

        applied = 0
        for pno in range(1, total + 1):
            job.check_cancelled()
            if pno in targets:
                page = doc[pno - 1]
                overlay_bytes = _build_overlay_pdf(
                    float(page.rect.width),
                    float(page.rect.height),
                    kind=kind,
                    text=text,
                    font_size=font_size,
                    color_hex=color_hex,
                    opacity=opacity,
                    rotation=rotation,
                    position=position,
                    image_path=watermark_image.file_path if watermark_image else None,
                    image_scale_pct=image_scale_pct,
                )
                ov_doc = pymupdf.open(stream=overlay_bytes, filetype="pdf")
                try:
                    page.show_pdf_page(page.rect, ov_doc, 0, overlay=True)
                    applied += 1
                finally:
                    ov_doc.close()
            job.update_progress(processed_pages=pno)

        job.update_progress(status=JobStatus.FINALIZING, stage="Saving watermarked PDF")
        stem = Path(document.filename).stem
        target_name = sanitize_filename(output_filename or f"{stem}_watermarked.pdf")
        if not target_name.lower().endswith(".pdf"):
            target_name = sanitize_filename(f"{target_name}.pdf")
        out_path = job.work_dir / target_name
        doc.save(str(out_path), garbage=3, deflate=True)
    finally:
        doc.close()

    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = "application/pdf"
    job.metadata = {
        "source_format": document.extension,
        "converted_to_pdf": was_converted,
        "kind": kind,
        "position": position,
        "pages_watermarked": applied,
        "total_pages": total,
        "output_size_bytes": out_path.stat().st_size,
    }
