"""Merge PDF and mixed-format documents (DOCX, DOC, TXT, MD, images) into one PDF."""

from __future__ import annotations

import shutil

import pymupdf

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.file_converter import ensure_document_as_pdf

_MERGEABLE_EXTS = {
    ".pdf",
    ".docx",
    ".doc",
    ".txt",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".tif",
    ".tiff",
}


def merge_pdfs_task(
    job: JobRecord,
    documents: list[DocumentRecord],
    *,
    settings: Settings | None = None,
    preserve_bookmarks: bool = True,
    output_filename: str | None = None,
    max_files: int = 50,
    max_combined_bytes: int = 1024 * 1024 * 1024,
) -> None:
    if len(documents) < 2:
        raise ValidationError("Upload at least 2 files to merge.", code="INSUFFICIENT_FILES")
    if len(documents) > max_files:
        raise ValidationError(f"Maximum of {max_files} files can be merged at once.")

    total_bytes = sum(d.size_bytes for d in documents)
    if total_bytes > max_combined_bytes:
        limit_mb = max_combined_bytes // (1024 * 1024)
        raise ValidationError(f"Combined file size exceeds {limit_mb} MB.")

    for doc in documents:
        if doc.extension not in _MERGEABLE_EXTS:
            raise ValidationError(f"'{doc.filename}' ({doc.extension}) is not supported for merge.")
        if doc.is_encrypted:
            raise ValidationError(
                f"'{doc.filename}' is password-protected and cannot be merged.",
                code="PASSWORD_REQUIRED",
            )

    job.update_progress(
        status=JobStatus.PROCESSING,
        stage="Preparing files for merge",
        total_pages=max(1, len(documents)),
        processed_pages=0,
    )

    out_doc = pymupdf.open()
    combined_toc: list[list] = []
    page_offset = 0
    total_pages_merged = 0
    converted_files: list[str] = []

    try:
        for index, item in enumerate(documents, start=1):
            job.check_cancelled()
            job.update_progress(stage=f"Merging file {index} of {len(documents)}: {item.filename}")

            if item.extension == ".pdf":
                src_path = item.file_path
                conv_dir = None
            else:
                if settings is None:
                    raise ValidationError("Server settings required to convert non-PDF documents.")
                src_path, was_converted = ensure_document_as_pdf(item, job.work_dir, settings)
                conv_dir = src_path.parent if was_converted else None
                if was_converted:
                    converted_files.append(item.filename)

            src = pymupdf.open(str(src_path))
            try:
                if preserve_bookmarks:
                    toc = src.get_toc(simple=True)
                    if toc:
                        for level, title, pno in toc:
                            combined_toc.append([level, title, max(1, pno + page_offset)])
                    else:
                        combined_toc.append([1, item.filename.rsplit(".", 1)[0], page_offset + 1])

                for p_idx in range(src.page_count):
                    job.check_cancelled()
                    out_doc.insert_pdf(src, from_page=p_idx, to_page=p_idx)
                    total_pages_merged += 1
                page_offset += src.page_count
            finally:
                src.close()
                if conv_dir and conv_dir.exists() and conv_dir.parent == job.work_dir:
                    shutil.rmtree(conv_dir, ignore_errors=True)

            job.update_progress(processed_pages=index)

        if preserve_bookmarks and combined_toc:
            try:
                out_doc.set_toc(combined_toc)
            except Exception:
                job.warnings.append("Some source bookmarks could not be preserved.")

        if converted_files:
            job.warnings.append(
                f"Converted {len(converted_files)} non-PDF file(s) to PDF for merging "
                f"({', '.join(converted_files[:5])}). Minor Word layout shifts are possible."
            )

        job.update_progress(status=JobStatus.FINALIZING, stage="Saving merged PDF")
        target_name = sanitize_filename(output_filename or "docmorph_merged.pdf")
        if not target_name.lower().endswith(".pdf"):
            target_name = sanitize_filename(f"{target_name}.pdf")

        out_path = job.work_dir / target_name
        out_doc.save(str(out_path), garbage=3, deflate=True)
    finally:
        out_doc.close()

    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = "application/pdf"
    job.metadata = {
        "files_merged": len(documents),
        "converted_count": len(converted_files),
        "total_pages": total_pages_merged,
        "bookmarks_preserved": preserve_bookmarks and bool(combined_toc),
        "original_combined_bytes": total_bytes,
        "output_size_bytes": out_path.stat().st_size,
    }
