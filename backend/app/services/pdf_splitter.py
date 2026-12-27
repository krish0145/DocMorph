"""Split PDF, DOCX, or DOC into single/multiple PDFs (ZIP when > 1 output file)."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
from typing import Literal

import pymupdf

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.file_converter import ensure_document_as_pdf
from app.utils.page_ranges import parse_page_selection, parse_split_ranges

SplitMode = Literal["selected", "ranges", "every_page", "every_n", "odd", "even"]


def split_pdf_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    settings: Settings | None = None,
    mode: SplitMode,
    page_range: str | None = None,
    every_n: int = 1,
    output_filename: str | None = None,
) -> None:
    if document.extension not in {".pdf", ".docx", ".doc"}:
        raise ValidationError("Split Documents supports PDF, DOCX, and DOC files.")
    if document.is_encrypted:
        raise ValidationError("Cannot split a password-protected PDF.", code="PASSWORD_REQUIRED")

    if document.extension == ".pdf":
        source_pdf = document.file_path
        was_converted = False
    else:
        if settings is None:
            raise ValidationError("Server configuration unavailable for Word conversion.")
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage=f"Converting {document.extension.upper()} to PDF via LibreOffice",
        )
        source_pdf, was_converted = ensure_document_as_pdf(document, job.work_dir, settings)
        job.warnings.append(
            f"Word document ({document.extension.upper()}) converted via LibreOffice before "
            "splitting; output parts are explicit PDF files."
        )

    doc = pymupdf.open(str(source_pdf))
    stem = Path(document.filename).stem

    try:
        total = doc.page_count
        groups: list[tuple[str, list[int]]] = []

        if mode == "selected":
            pages = parse_page_selection(page_range or "", total)
            groups.append((f"{stem}_selected.pdf", pages))
        elif mode == "ranges":
            ranges = parse_split_ranges(page_range or "", total)
            for idx, (start, end) in enumerate(ranges, start=1):
                label = (
                    f"{stem}_part{idx}_p{start}-{end}.pdf"
                    if start != end
                    else f"{stem}_part{idx}_p{start}.pdf"
                )
                groups.append((label, list(range(start, end + 1))))
        elif mode == "every_page":
            for p in range(1, total + 1):
                groups.append((f"{stem}_page_{p:04d}.pdf", [p]))
        elif mode == "every_n":
            if every_n < 1 or every_n > total:
                raise ValidationError(
                    f"Split interval must be between 1 and {total}.",
                    code="INVALID_PAGE_RANGE",
                )
            for idx, start in enumerate(range(1, total + 1, every_n), start=1):
                end = min(total, start + every_n - 1)
                groups.append(
                    (f"{stem}_chunk{idx}_p{start}-{end}.pdf", list(range(start, end + 1)))
                )
        elif mode == "odd":
            pages = [p for p in range(1, total + 1) if p % 2 == 1]
            if not pages:
                raise ValidationError("No odd pages exist in this document.")
            groups.append((f"{stem}_odd_pages.pdf", pages))
        elif mode == "even":
            pages = [p for p in range(1, total + 1) if p % 2 == 0]
            if not pages:
                raise ValidationError("No even pages exist in this 1-page document.")
            groups.append((f"{stem}_even_pages.pdf", pages))
        else:
            raise ValidationError(f"Unsupported split mode '{mode}'.")

        job.update_progress(
            status=JobStatus.PROCESSING,
            stage=f"Generating {len(groups)} output file(s)",
            total_pages=len(groups),
            processed_pages=0,
        )

        generated: list[tuple[str, Path, int]] = []
        parts_dir = job.work_dir / "parts"
        parts_dir.mkdir(parents=True, exist_ok=True)

        for idx, (part_name, pages) in enumerate(groups, start=1):
            job.check_cancelled()
            safe_part = sanitize_filename(part_name)
            part_path = parts_dir / safe_part
            part_doc = pymupdf.open()
            try:
                for pno in pages:
                    part_doc.insert_pdf(doc, from_page=pno - 1, to_page=pno - 1)
                part_doc.save(str(part_path), garbage=3, deflate=True)
            finally:
                part_doc.close()
            generated.append((safe_part, part_path, len(pages)))
            job.update_progress(processed_pages=idx)

        job.update_progress(status=JobStatus.FINALIZING, stage="Preparing download package")

        if len(generated) == 1:
            part_name, part_path, _cnt = generated[0]
            final_name = sanitize_filename(output_filename or part_name)
            if not final_name.lower().endswith(".pdf"):
                final_name = sanitize_filename(f"{final_name}.pdf")
            out_path = job.work_dir / final_name
            part_path.replace(out_path)
            media_type = "application/pdf"
            is_zip = False
        else:
            final_name = sanitize_filename(output_filename or f"{stem}_split.zip")
            if not final_name.lower().endswith(".zip"):
                final_name = sanitize_filename(f"{final_name}.zip")
            out_path = job.work_dir / final_name
            with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for name, pth, _ in generated:
                    zf.write(pth, arcname=name)
            media_type = "application/zip"
            is_zip = True

        # Clean up intermediate split PDFs once packaged into final output
        shutil.rmtree(parts_dir, ignore_errors=True)

        job.output_path = out_path
        job.output_filename = final_name
        job.output_media_type = media_type
        job.metadata = {
            "source_format": document.extension,
            "converted_to_pdf": was_converted,
            "mode": mode,
            "original_pages": total,
            "output_files_count": len(generated),
            "is_zip": is_zip,
            "files": [
                {
                    "name": name,
                    "pages": cnt,
                    "size_bytes": pth.stat().st_size if pth.exists() else 0,
                }
                for name, pth, cnt in generated[:100]
            ],
            "output_size_bytes": out_path.stat().st_size,
        }
    finally:
        doc.close()
