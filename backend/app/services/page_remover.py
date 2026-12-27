"""Remove selected pages from a PDF safely while preventing zero-page output."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.utils.page_ranges import parse_page_selection


def remove_pages_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    pages_to_remove: list[int] | None = None,
    page_range: str | None = None,
    output_filename: str | None = None,
) -> None:
    if document.extension != ".pdf":
        raise ValidationError("Remove Pages supports PDF documents only.")
    if document.is_encrypted:
        raise ValidationError("Cannot modify a password-protected PDF.", code="PASSWORD_REQUIRED")

    doc = pymupdf.open(str(document.file_path))
    try:
        total = doc.page_count
        remove_set: set[int] = set()
        if pages_to_remove:
            for p in pages_to_remove:
                if p < 1 or p > total:
                    raise ValidationError(
                        f"Page {p} is outside valid range (1-{total}).",
                        code="INVALID_PAGE_RANGE",
                    )
                remove_set.add(p)
        if page_range and page_range.strip():
            remove_set.update(parse_page_selection(page_range, total))

        if not remove_set:
            raise ValidationError("Select at least one page to remove.", code="NO_PAGES_SELECTED")

        keep_indices = [i for i in range(total) if (i + 1) not in remove_set]
        if not keep_indices:
            raise ValidationError(
                "Cannot remove every page from the PDF.",
                code="ZERO_PAGES_BLOCKED",
                recovery_hint="Leave at least one page remaining before exporting.",
            )

        job.update_progress(
            status=JobStatus.PROCESSING,
            stage=f"Removing {len(remove_set)} page(s)",
            total_pages=len(keep_indices),
            processed_pages=0,
        )

        out_doc = pymupdf.open()
        try:
            for idx, src_page in enumerate(keep_indices):
                job.check_cancelled()
                out_doc.insert_pdf(doc, from_page=src_page, to_page=src_page)
                job.update_progress(processed_pages=idx + 1)

            job.update_progress(status=JobStatus.FINALIZING, stage="Writing output PDF")
            stem = Path(document.filename).stem
            target_name = sanitize_filename(output_filename or f"{stem}_pages_removed.pdf")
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
            "original_pages": total,
            "removed_pages": sorted(remove_set),
            "removed_count": len(remove_set),
            "remaining_pages": len(keep_indices),
            "original_size_bytes": document.size_bytes,
            "output_size_bytes": out_path.stat().st_size,
        }
    finally:
        doc.close()
