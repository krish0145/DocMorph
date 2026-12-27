"""Organize pages (reorder, rotate, duplicate, reverse, insert blank) for PDF/DOCX/DOC."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pymupdf

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.file_converter import ensure_document_as_pdf


def organize_document_task(
    job: JobRecord,
    document: DocumentRecord,
    settings: Settings,
    *,
    pages: list[dict[str, Any]],
    output_filename: str | None = None,
) -> None:
    if document.extension not in {".pdf", ".docx", ".doc"}:
        raise ValidationError("Organize Documents supports PDF, DOCX, and DOC files.")
    if document.is_encrypted:
        raise ValidationError("Cannot organize a password-protected PDF.", code="PASSWORD_REQUIRED")
    if not pages:
        raise ValidationError(
            "Keep at least one page in the organized document.",
            code="ZERO_PAGES_BLOCKED",
        )

    was_converted = False
    src_pdf = document.file_path
    if document.extension != ".pdf":
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage=f"Converting {document.extension.upper()} to PDF via LibreOffice",
        )
        src_pdf, was_converted = ensure_document_as_pdf(document, job.work_dir, settings)
        job.warnings.append(
            f"Word document ({document.extension.upper()}) converted via LibreOffice; "
            "output is an explicit PDF."
        )

    src = pymupdf.open(str(src_pdf))
    out = pymupdf.open()
    try:
        total_src = src.page_count
        default_w, default_h = (
            (src[0].rect.width, src[0].rect.height) if total_src > 0 else (595.0, 842.0)
        )
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage="Rebuilding organized PDF",
            total_pages=len(pages),
            processed_pages=0,
        )

        blank_count = 0
        rotated_count = 0
        for idx, spec in enumerate(pages, start=1):
            job.check_cancelled()
            source_page = spec.get("source_page")
            rotation = int(spec.get("rotation", 0)) % 360
            if rotation not in (0, 90, 180, 270):
                raise ValidationError(f"Unsupported rotation angle: {rotation}.")

            if source_page is None:
                out.new_page(width=default_w, height=default_h)
                blank_count += 1
            else:
                pno = int(source_page)
                if pno < 1 or pno > total_src:
                    raise ValidationError(
                        f"Page {pno} exceeds document page count ({total_src}).",
                        code="INVALID_PAGE_RANGE",
                    )
                out.insert_pdf(src, from_page=pno - 1, to_page=pno - 1)
                if rotation:
                    out[-1].set_rotation((out[-1].rotation + rotation) % 360)
                    rotated_count += 1

            job.update_progress(processed_pages=idx)

        job.update_progress(status=JobStatus.FINALIZING, stage="Saving organized PDF")
        stem = Path(document.filename).stem
        target_name = sanitize_filename(output_filename or f"{stem}_organized.pdf")
        if not target_name.lower().endswith(".pdf"):
            target_name = sanitize_filename(f"{target_name}.pdf")
        out_path = job.work_dir / target_name
        out.save(str(out_path), garbage=3, deflate=True)
    finally:
        out.close()
        src.close()

    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = "application/pdf"
    job.metadata = {
        "source_format": document.extension,
        "converted_to_pdf": was_converted,
        "output_pages": len(pages),
        "blank_pages_added": blank_count,
        "pages_rotated": rotated_count,
        "original_size_bytes": document.size_bytes,
        "output_size_bytes": out_path.stat().st_size,
    }
