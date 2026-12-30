"""Extract embedded raster images from PDF, DOCX, and legacy DOC with SHA-256 deduplication."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.utils.page_ranges import parse_page_selection


def _extract_from_pdf(
    file_path: Path,
    *,
    page_range: str | None,
    min_dimension: int,
    deduplicate: bool,
    job: JobRecord,
    img_dir: Path,
) -> tuple[list[dict[str, Any]], int]:
    doc = pymupdf.open(str(file_path))
    extracted: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    duplicates_skipped = 0

    try:
        pages = (
            parse_page_selection(page_range, doc.page_count)
            if page_range and page_range.strip()
            else list(range(1, doc.page_count + 1))
        )
        job.update_progress(
            status=JobStatus.PROCESSING,
            stage="Scanning PDF for embedded raster images",
            total_pages=len(pages),
            processed_pages=0,
        )
        for idx, pno in enumerate(pages, start=1):
            job.check_cancelled()
            page = doc[pno - 1]
            for img_i, info in enumerate(page.get_images(full=True), start=1):
                xref = info[0]
                try:
                    base = doc.extract_image(xref)
                    raw = base.get("image", b"")
                    if not raw:
                        continue
                    w = int(base.get("width", 0))
                    h = int(base.get("height", 0))
                    if min_dimension > 0 and max(w, h) < min_dimension:
                        continue
                    digest = hashlib.sha256(raw).hexdigest()
                    if deduplicate and digest in seen_hashes:
                        duplicates_skipped += 1
                        continue
                    seen_hashes.add(digest)
                    ext = str(base.get("ext", "png")).lower()
                    name = f"page_{pno:04d}_img_{img_i:02d}.{ext}"
                    (img_dir / name).write_bytes(raw)
                    extracted.append(
                        {
                            "filename": name,
                            "source_page": pno,
                            "width": w,
                            "height": h,
                            "format": ext.upper(),
                            "size_bytes": len(raw),
                            "sha256": digest[:16],
                        }
                    )
                except Exception:
                    continue
            job.update_progress(processed_pages=idx)
    finally:
        doc.close()
    return extracted, duplicates_skipped


def _extract_from_docx(
    file_path: Path,
    *,
    min_dimension: int,
    deduplicate: bool,
    img_dir: Path,
) -> tuple[list[dict[str, Any]], int]:
    extracted: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    duplicates_skipped = 0

    with zipfile.ZipFile(file_path, "r") as zf:
        media_names = [
            n for n in zf.namelist() if n.lower().startswith("word/media/") and not n.endswith("/")
        ]
        for idx, member in enumerate(sorted(media_names), start=1):
            raw = zf.read(member)
            if not raw:
                continue
            ext = Path(member).suffix.lstrip(".").lower() or "bin"
            w, h = 0, 0
            try:
                with Image.open(io.BytesIO(raw)) as im:
                    # Skip signed 32-bit mode-I rasters as defense-in-depth (CVE-2026-137940)
                    if im.mode in {
                        "I",
                        "I;32",
                        "I;32S",
                        "I;32L",
                        "I;32B",
                        "I;32N",
                        "I;32BS",
                        "I;32NS",
                    }:
                        continue
                    w, h = im.size
            except Exception:
                continue
            if min_dimension > 0 and max(w, h) < min_dimension:
                continue
            digest = hashlib.sha256(raw).hexdigest()
            if deduplicate and digest in seen_hashes:
                duplicates_skipped += 1
                continue
            seen_hashes.add(digest)
            name = sanitize_filename(f"word_img_{idx:03d}.{ext}")
            (img_dir / name).write_bytes(raw)
            extracted.append(
                {
                    "filename": name,
                    "source_page": 1,
                    "width": w,
                    "height": h,
                    "format": ext.upper(),
                    "size_bytes": len(raw),
                    "sha256": digest[:16],
                }
            )
    return extracted, duplicates_skipped


def extract_images_task(
    job: JobRecord,
    document: DocumentRecord,
    settings: Settings,
    *,
    page_range: str | None = None,
    min_dimension: int = 32,
    deduplicate: bool = True,
    output_filename: str | None = None,
) -> None:
    if document.extension not in {".pdf", ".docx", ".doc"}:
        raise ValidationError("Extract Images supports PDF, DOCX, and DOC documents.")
    if document.is_encrypted:
        raise ValidationError(
            "Cannot extract images from a password-protected PDF.",
            code="PASSWORD_REQUIRED",
        )

    img_dir = job.work_dir / "extracted_images"
    img_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(document.filename).stem

    if document.extension == ".pdf":
        extracted, dup_skipped = _extract_from_pdf(
            document.file_path,
            page_range=page_range,
            min_dimension=min_dimension,
            deduplicate=deduplicate,
            job=job,
            img_dir=img_dir,
        )
    elif document.extension == ".docx":
        extracted, dup_skipped = _extract_from_docx(
            document.file_path,
            min_dimension=min_dimension,
            deduplicate=deduplicate,
            img_dir=img_dir,
        )
    else:
        docx_path = convert_with_libreoffice(document.file_path, "docx", job.work_dir, settings)
        job.warnings.append("Legacy .DOC converted to .DOCX via LibreOffice before extraction.")
        extracted, dup_skipped = _extract_from_docx(
            docx_path,
            min_dimension=min_dimension,
            deduplicate=deduplicate,
            img_dir=img_dir,
        )

    if not extracted:
        job.warnings.append(
            "No embedded raster images matched your filter. Vector diagrams/charts are not "
            "stored as standalone raster files (use Convert Files -> PDF to PNG to render pages)."
        )

    job.update_progress(status=JobStatus.FINALIZING, stage="Packaging extracted images")
    manifest = {
        "source_filename": document.filename,
        "source_format": document.extension,
        "images_count": len(extracted),
        "duplicates_skipped": dup_skipped,
        "images": extracted,
    }
    manifest_path = job.work_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    final_name = sanitize_filename(output_filename or f"{stem}_images.zip")
    if not final_name.lower().endswith(".zip"):
        final_name = sanitize_filename(f"{final_name}.zip")
    out_path = job.work_dir / final_name
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(manifest_path, arcname="manifest.json")
        for item in extracted:
            fpath = img_dir / item["filename"]
            if fpath.exists():
                zf.write(fpath, arcname=item["filename"])

    job.output_path = out_path
    job.output_filename = final_name
    job.output_media_type = "application/zip"
    job.metadata = {
        "source_format": document.extension,
        "images_count": len(extracted),
        "duplicates_skipped": dup_skipped,
        "images": extracted[:100],
        "output_size_bytes": out_path.stat().st_size,
    }
