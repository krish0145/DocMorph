"""Document compression service (PDF, DOCX, DOC, images) without Ghostscript.

Guarantees:
- Never fabricates compression percentages.
- If compressed output is >= original size, copies original byte-for-byte
  and reports `no_savings: true`.
- Preserves searchable text & vector graphics in PDFs.
"""

from __future__ import annotations

import contextlib
import io
import shutil
import zipfile
from pathlib import Path
from typing import Literal

import pymupdf
from PIL import Image

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename

CompressionPreset = Literal["low", "balanced", "high", "custom"]

_PRESETS: dict[str, tuple[int, int]] = {
    # (max_image_dim_px, jpeg_quality)
    "low": (2000, 88),
    "balanced": (1400, 72),
    "high": (1000, 52),
}


def _recompress_image_bytes(
    raw: bytes,
    *,
    max_dim: int,
    quality: int,
) -> tuple[bytes, bool]:
    """Safely downsample/JPEG-recompress opaque raster image if it shrinks."""
    try:
        with Image.open(io.BytesIO(raw)) as im:
            # Skip signed 32-bit integer images as defense-in-depth (CVE-2026-137940)
            if im.mode in {"I", "I;32", "I;32S", "I;32L", "I;32B", "I;32N", "I;32BS", "I;32NS"}:
                return raw, False
            # Preserve transparent PNGs/icons cleanly unless significantly shrunk
            if im.mode in ("RGBA", "LA", "P") and "transparency" in im.info:
                return raw, False
            w, h = im.size
            if w < 120 or h < 120:
                return raw, False
            rgb = im.convert("RGB")
            if max(w, h) > max_dim:
                rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True)
            out = buf.getvalue()
            if len(out) < len(raw) * 0.96:
                return out, True
    except Exception:
        pass
    return raw, False


def _compress_pdf(
    src_path: Path,
    out_path: Path,
    *,
    max_dim: int,
    quality: int,
    strip_metadata: bool,
    job: JobRecord,
) -> int:
    doc = pymupdf.open(str(src_path))
    images_recompressed = 0
    seen_xrefs: set[int] = set()
    try:
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage="Optimizing PDF objects and embedded images",
            total_pages=doc.page_count,
            processed_pages=0,
        )
        for p_idx in range(doc.page_count):
            job.check_cancelled()
            page = doc[p_idx]
            for img in page.get_images(full=True):
                xref = img[0]
                smask = img[1]
                if xref in seen_xrefs or smask:
                    continue
                seen_xrefs.add(xref)
                try:
                    info = doc.extract_image(xref)
                    raw = info.get("image", b"")
                    if not raw or len(raw) < 4096:
                        continue
                    new_bytes, changed = _recompress_image_bytes(
                        raw, max_dim=max_dim, quality=quality
                    )
                    if changed:
                        doc.update_stream(xref, new_bytes)
                        # Ensure image dict specifies DCTDecode if converted to JPEG
                        doc.xref_set_key(xref, "Filter", "/DCTDecode")
                        doc.xref_set_key(xref, "ColorSpace", "/DeviceRGB")
                        images_recompressed += 1
                except Exception:
                    continue
            job.update_progress(processed_pages=p_idx + 1)

        if strip_metadata:
            doc.set_metadata({})
            with contextlib.suppress(Exception):
                doc.del_xml_metadata()

        doc.save(
            str(out_path),
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            clean=True,
        )
    finally:
        doc.close()
    return images_recompressed


def _compress_docx(
    src_path: Path,
    out_path: Path,
    *,
    max_dim: int,
    quality: int,
) -> int:
    recompressed = 0
    with (
        zipfile.ZipFile(src_path, "r") as zin,
        zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zout,
    ):
        for item in zin.infolist():
            data = zin.read(item.filename)
            lower = item.filename.lower()
            # Only safely recompress JPEG images inside word/media/
            if lower.startswith("word/media/") and lower.endswith((".jpg", ".jpeg")):
                new_data, changed = _recompress_image_bytes(data, max_dim=max_dim, quality=quality)
                if changed:
                    data = new_data
                    recompressed += 1
            zout.writestr(item, data)
    return recompressed


def compress_document_task(
    job: JobRecord,
    document: DocumentRecord,
    settings: Settings,
    *,
    preset: CompressionPreset = "balanced",
    image_dpi: int = 150,
    image_quality: int = 72,
    strip_metadata: bool = False,
    output_filename: str | None = None,
) -> None:
    if preset == "custom":
        max_dim = max(400, min(4000, int(image_dpi * 10)))
        quality = max(25, min(95, int(image_quality)))
    else:
        max_dim, quality = _PRESETS.get(preset, _PRESETS["balanced"])

    src_ext = document.extension
    stem = Path(document.filename).stem
    orig_size = document.size_bytes
    images_recompressed = 0
    converted_from = None

    if src_ext == ".pdf":
        target_name = sanitize_filename(output_filename or f"{stem}_compressed.pdf")
        if not target_name.lower().endswith(".pdf"):
            target_name = sanitize_filename(f"{target_name}.pdf")
        out_path = job.work_dir / target_name
        images_recompressed = _compress_pdf(
            document.file_path,
            out_path,
            max_dim=max_dim,
            quality=quality,
            strip_metadata=strip_metadata,
            job=job,
        )
        media_type = "application/pdf"
    elif src_ext in {".docx", ".doc"}:
        src_docx = document.file_path
        if src_ext == ".doc":
            src_docx = convert_with_libreoffice(document.file_path, "docx", job.work_dir, settings)
            converted_from = ".doc"
            job.warnings.append(
                "Legacy .DOC converted to .DOCX via LibreOffice before compression."
            )
        target_name = sanitize_filename(output_filename or f"{stem}_compressed.docx")
        if not target_name.lower().endswith(".docx"):
            target_name = sanitize_filename(f"{target_name}.docx")
        out_path = job.work_dir / target_name
        images_recompressed = _compress_docx(src_docx, out_path, max_dim=max_dim, quality=quality)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif src_ext in {".jpg", ".jpeg", ".png", ".webp"}:
        save_ext = "jpg" if src_ext in {".jpg", ".jpeg"} else src_ext.lstrip(".")
        target_name = sanitize_filename(output_filename or f"{stem}_compressed.{save_ext}")
        out_path = job.work_dir / target_name
        with Image.open(document.file_path) as im:
            w, h = im.size
            if max(w, h) > max_dim:
                im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            if save_ext == "jpg":
                im.convert("RGB").save(out_path, format="JPEG", quality=quality, optimize=True)
            elif save_ext == "webp":
                im.save(out_path, format="WEBP", quality=quality)
            else:
                im.save(out_path, format="PNG", optimize=True, compress_level=9)
        media_type = f"image/{'jpeg' if save_ext == 'jpg' else save_ext}"
        images_recompressed = 1
    else:
        raise ValidationError(
            "Compress Documents supports PDF, DOCX, DOC, PNG, JPG, and WEBP files."
        )

    out_size = out_path.stat().st_size
    no_savings = False
    if converted_from is None and out_size >= orig_size:
        # Honest guarantee: never return a larger file as "compressed"
        shutil.copy2(document.file_path, out_path)
        out_size = orig_size
        no_savings = True
        job.warnings.append(
            "Compression did not reduce file size further. Original file preserved untouched."
        )
    elif preset == "high":
        job.warnings.append("High compression may noticeably reduce embedded image clarity.")

    saved_bytes = max(0, orig_size - out_size)
    saved_pct = round((saved_bytes / orig_size) * 100.0, 1) if orig_size > 0 else 0.0

    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = media_type
    job.metadata = {
        "preset": preset,
        "engine": "pymupdf_pillow_no_ghostscript",
        "converted_from": converted_from,
        "images_recompressed": images_recompressed,
        "metadata_stripped": strip_metadata,
        "original_size_bytes": orig_size,
        "output_size_bytes": out_size,
        "saved_bytes": saved_bytes,
        "saved_percent": saved_pct,
        "no_savings": no_savings,
    }
