"""Text extraction service (Modes A & C active; Mode B gated on Tesseract)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Literal

import pymupdf
from docx import Document as DocxDocument
from PIL import Image

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import DependencyMissingError, ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.ocr_service import ocr_image_to_text_and_conf
from app.utils.page_ranges import parse_page_selection

ExtractMode = Literal["text_only", "text_and_ocr", "text_and_images"]
ExportFormat = Literal["txt", "md", "docx"]


def _write_text_export(
    out_path: Path,
    export_format: ExportFormat,
    page_texts: list[tuple[int, str]],
    include_page_separators: bool,
) -> str:
    if export_format == "docx":
        doc = DocxDocument()
        for idx, (pno, text) in enumerate(page_texts):
            if idx > 0:
                doc.add_page_break()
            if include_page_separators:
                doc.add_heading(f"Page {pno}", level=2)
            for block in text.split("\n\n"):
                cleaned = block.strip()
                if cleaned:
                    doc.add_paragraph(cleaned)
        doc.save(str(out_path))
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    parts: list[str] = []
    for pno, text in page_texts:
        if include_page_separators:
            sep = f"## Page {pno}\n\n" if export_format == "md" else f"--- Page {pno} ---\n"
            parts.append(f"{sep}{text.strip()}")
        else:
            parts.append(text.strip())
    full = "\n\n".join(p for p in parts if p)
    out_path.write_text(full, encoding="utf-8")
    return "text/markdown; charset=utf-8" if export_format == "md" else "text/plain; charset=utf-8"


def extract_text_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    mode: ExtractMode = "text_only",
    export_format: ExportFormat = "txt",
    page_range: str | None = None,
    include_page_separators: bool = True,
    tesseract_available: bool = False,
    settings: Settings | None = None,
    output_filename: str | None = None,
) -> None:
    if mode == "text_and_ocr" and not tesseract_available:
        raise DependencyMissingError(
            "Tesseract OCR",
            "Install Tesseract OCR to enable Text + OCR extraction.",
        )

    if document.extension not in {".pdf", ".docx", ".doc", ".txt", ".md"}:
        raise ValidationError("Extract Text supports PDF, DOCX, DOC, TXT, and MD files.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot extract text from a password-protected PDF.", code="PASSWORD_REQUIRED"
        )

    stem = Path(document.filename).stem
    page_texts: list[tuple[int, str]] = []
    images_manifest: list[dict] = []
    images_dir = job.work_dir / "images"
    scanned_detected: list[int] = []

    if document.extension in {".txt", ".md"}:
        content = document.file_path.read_text(encoding="utf-8", errors="replace")
        page_texts.append((1, content))
        job.update_progress(total_pages=1, processed_pages=1)
    elif document.extension in {".docx", ".doc"}:
        docx_source = document.file_path
        if document.extension == ".doc":
            if settings is None:
                raise ValidationError("Server settings unavailable for .DOC conversion.")
            docx_source = convert_with_libreoffice(
                document.file_path, "docx", job.work_dir, settings
            )
            job.warnings.append("Legacy .DOC converted to .DOCX via LibreOffice for extraction.")
        docx = DocxDocument(str(docx_source))
        paragraphs = [p.text for p in docx.paragraphs if p.text.strip()]
        for table in docx.tables:
            for row in table.rows:
                row_text = " | ".join(c.text.strip() for c in row.cells)
                if row_text.strip():
                    paragraphs.append(row_text)
        page_texts.append((1, "\n\n".join(paragraphs)))
        job.update_progress(total_pages=1, processed_pages=1)
        if mode == "text_and_images":
            job.warnings.append(
                "Embedded image bundling is supported for PDF inputs; DOCX text was extracted."
            )
    else:
        doc = pymupdf.open(str(document.file_path))
        try:
            total = doc.page_count
            selected_pages = (
                parse_page_selection(page_range, total)
                if page_range and page_range.strip()
                else list(range(1, total + 1))
            )
            job.update_progress(
                status=JobStatus.PROCESSING,
                stage="Extracting text",
                total_pages=len(selected_pages),
                processed_pages=0,
            )

            seen_xrefs: set[int] = set()
            if mode == "text_and_images":
                images_dir.mkdir(parents=True, exist_ok=True)

            for idx, pno in enumerate(selected_pages, start=1):
                job.check_cancelled()
                page = doc[pno - 1]
                text = (page.get_text("text", sort=True) or "").strip()
                if len(text) < 15 and page.get_images(full=False):
                    if mode == "text_and_ocr" and settings is not None:
                        pix = page.get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), alpha=False)
                        with Image.open(io.BytesIO(pix.tobytes("png"))) as pil_page:
                            ocr_txt, _conf = ocr_image_to_text_and_conf(
                                pil_page, lang="eng", settings=settings
                            )
                            if ocr_txt:
                                text = ocr_txt
                    else:
                        scanned_detected.append(pno)
                page_texts.append((pno, text))

                if mode == "text_and_images":
                    for img_i, img_info in enumerate(page.get_images(full=True), start=1):
                        xref = img_info[0]
                        if xref in seen_xrefs:
                            continue
                        seen_xrefs.add(xref)
                        try:
                            base = doc.extract_image(xref)
                            ext = base.get("ext", "png")
                            img_name = f"page_{pno:04d}_img_{img_i:02d}.{ext}"
                            (images_dir / img_name).write_bytes(base["image"])
                            images_manifest.append(
                                {
                                    "filename": img_name,
                                    "source_page": pno,
                                    "width": base.get("width"),
                                    "height": base.get("height"),
                                    "format": ext.upper(),
                                }
                            )
                        except Exception:
                            job.warnings.append(
                                f"Skipped an unreadable embedded image on page {pno}."
                            )

                job.update_progress(processed_pages=idx)
        finally:
            doc.close()

    combined_text = "\n\n".join(t for _, t in page_texts if t.strip())
    if not combined_text.strip() and not images_manifest:
        job.warnings.append(
            "No searchable text was detected. The document may contain scanned images."
        )
    if scanned_detected:
        job.warnings.append(
            f"Pages {scanned_detected[:10]} appear to contain scanned images; "
            "install Tesseract OCR for Mode B."
        )
    job.warnings.append(
        "Complex multi-column layouts, tables, and mathematical equations may affect reading order."
    )

    char_count = len(combined_text)
    word_count = len(combined_text.split())
    preview_text = combined_text[:20000]

    job.update_progress(status=JobStatus.FINALIZING, stage="Writing output file")

    if mode == "text_and_images":
        text_ext = export_format
        text_filename = f"{stem}_text.{text_ext}"
        text_path = job.work_dir / text_filename
        _write_text_export(text_path, export_format, page_texts, include_page_separators)

        manifest = {
            "source_filename": document.filename,
            "mode": mode,
            "text_file": text_filename,
            "word_count": word_count,
            "char_count": char_count,
            "images_count": len(images_manifest),
            "images": images_manifest,
        }
        manifest_path = job.work_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        final_name = sanitize_filename(output_filename or f"{stem}_text_and_images.zip")
        if not final_name.lower().endswith(".zip"):
            final_name = sanitize_filename(f"{final_name}.zip")
        out_path = job.work_dir / final_name
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(text_path, arcname=text_filename)
            zf.write(manifest_path, arcname="manifest.json")
            for img in images_manifest:
                p = images_dir / img["filename"]
                if p.exists():
                    zf.write(p, arcname=f"images/{img['filename']}")
        media_type = "application/zip"
    else:
        final_name = sanitize_filename(output_filename or f"{stem}_extracted.{export_format}")
        if not final_name.lower().endswith(f".{export_format}"):
            final_name = sanitize_filename(f"{final_name}.{export_format}")
        out_path = job.work_dir / final_name
        media_type = _write_text_export(
            out_path, export_format, page_texts, include_page_separators
        )

    job.output_path = out_path
    job.output_filename = final_name
    job.output_media_type = media_type
    job.metadata = {
        "mode": mode,
        "export_format": export_format,
        "pages_processed": len(page_texts),
        "word_count": word_count,
        "char_count": char_count,
        "images_extracted": len(images_manifest),
        "scanned_pages": scanned_detected[:50],
        "preview_text": preview_text,
        "preview_truncated": char_count > len(preview_text),
        "output_size_bytes": out_path.stat().st_size,
    }
