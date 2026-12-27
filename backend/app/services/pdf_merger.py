"""Merge multiple PDFs preserving page dimensions, orientations, and optional bookmarks."""

from __future__ import annotations

import pymupdf

from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename


def merge_pdfs_task(
    job: JobRecord,
    documents: list[DocumentRecord],
    *,
    preserve_bookmarks: bool = True,
    output_filename: str | None = None,
    max_files: int = 50,
    max_combined_bytes: int = 1024 * 1024 * 1024,
) -> None:
    if len(documents) < 2:
        raise ValidationError("Upload at least 2 PDF files to merge.", code="INSUFFICIENT_FILES")
    if len(documents) > max_files:
        raise ValidationError(f"Maximum of {max_files} PDFs can be merged at once.")

    total_bytes = sum(d.size_bytes for d in documents)
    if total_bytes > max_combined_bytes:
        limit_mb = max_combined_bytes // (1024 * 1024)
        raise ValidationError(f"Combined file size exceeds {limit_mb} MB.")

    for doc in documents:
        if doc.extension != ".pdf":
            raise ValidationError(f"'{doc.filename}' is not a PDF file.")
        if doc.is_encrypted:
            raise ValidationError(
                f"'{doc.filename}' is password-protected and cannot be merged.",
                code="PASSWORD_REQUIRED",
            )

    total_pages = sum(d.page_count for d in documents)
    job.update_progress(
        status=JobStatus.PROCESSING,
        stage="Merging PDF files",
        total_pages=max(1, total_pages),
        processed_pages=0,
    )

    out_doc = pymupdf.open()
    combined_toc: list[list] = []
    page_offset = 0
    processed = 0

    try:
        for index, item in enumerate(documents, start=1):
            job.check_cancelled()
            job.update_progress(stage=f"Merging file {index} of {len(documents)}: {item.filename}")
            src = pymupdf.open(str(item.file_path))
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
                    processed += 1
                    if processed % 5 == 0 or processed == total_pages:
                        job.update_progress(processed_pages=processed)
                page_offset += src.page_count
            finally:
                src.close()

        if preserve_bookmarks and combined_toc:
            try:
                out_doc.set_toc(combined_toc)
            except Exception:
                job.warnings.append("Some source bookmarks could not be preserved.")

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
        "total_pages": processed,
        "bookmarks_preserved": preserve_bookmarks and bool(combined_toc),
        "original_combined_bytes": total_bytes,
        "output_size_bytes": out_path.stat().st_size,
    }
