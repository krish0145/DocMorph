"""Document metadata, universal PDF/Word preview rendering, streaming, and blank detection."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, Response

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ServiceBusyError, ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.security import sanitize_filename
from app.core.session import get_session_id

router = APIRouter(prefix="/documents", tags=["Documents"])
_preview_locks_guard = threading.Lock()
_preview_locks: dict[str, threading.Lock] = {}


def _get_doc_lock(document_id: str) -> threading.Lock:
    with _preview_locks_guard:
        lock = _preview_locks.get(document_id)
        if lock is None:
            lock = threading.Lock()
            _preview_locks[document_id] = lock
        return lock


def prune_preview_locks(active_document_ids: set[str]) -> int:
    """Drop lock entries for expired or deleted documents to prevent memory growth."""
    removed = 0
    with _preview_locks_guard:
        for doc_id in list(_preview_locks.keys()):
            if doc_id not in active_document_ids:
                lock = _preview_locks[doc_id]
                if not lock.locked():
                    _preview_locks.pop(doc_id, None)
                    removed += 1
    return removed


def _ensure_preview_pdf(
    record: DocumentRecord,
    settings: Settings,
    heavy_semaphore: threading.Semaphore | None = None,
) -> tuple[Path, bool]:
    """Return a PDF path for previewing PDF/DOCX/DOC (cached in isolated doc dir)."""
    if record.extension == ".pdf":
        return record.file_path, False
    if record.extension not in {".docx", ".doc"}:
        raise ValidationError(
            "PDF preview conversion applies to PDF, DOCX, and DOC files.",
            code="UNSUPPORTED_PREVIEW",
        )

    lock = _get_doc_lock(record.document_id)
    with lock:
        cached = record.work_dir / "_preview.pdf"
        if cached.exists() and cached.stat().st_size > 0:
            return cached, True

        acquired = False
        if heavy_semaphore is not None:
            acquired = heavy_semaphore.acquire(timeout=30.0)
            if not acquired:
                raise ServiceBusyError(
                    "Server is busy converting another document. Please retry shortly."
                )

        preview_dir = record.work_dir / "_preview_tmp"
        preview_dir.mkdir(parents=True, exist_ok=True)
        try:
            out_pdf = convert_with_libreoffice(
                record.file_path,
                "pdf",
                preview_dir,
                settings,
                timeout_seconds=min(120, settings.job_timeout_seconds),
            )
            out_pdf.replace(cached)
        finally:
            shutil.rmtree(preview_dir, ignore_errors=True)
            if acquired and heavy_semaphore is not None:
                heavy_semaphore.release()
        # Update accurate rendered page count on the record
        pdf_doc = pymupdf.open(str(cached))
        try:
            record.page_count = pdf_doc.page_count
        finally:
            pdf_doc.close()
        return cached, True


@router.get("/{document_id}/info", summary="Get metadata for an uploaded document")
async def get_document_info(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    return record.to_public_dict()


@router.get("/{document_id}/file", summary="Stream original uploaded file bytes")
async def stream_document_file(document_id: str, request: Request) -> FileResponse:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    safe_name = sanitize_filename(record.filename)
    return FileResponse(
        path=record.file_path,
        media_type=record.media_type,
        filename=safe_name,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@router.get(
    "/{document_id}/preview-pdf",
    summary="Stream PDF preview (converts DOCX/DOC via LibreOffice to cached temp PDF)",
)
def stream_preview_pdf(document_id: str, request: Request) -> FileResponse:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    if record.is_encrypted:
        raise ValidationError(
            "Cannot preview a password-protected PDF without unlocking it.",
            code="PASSWORD_REQUIRED",
        )
    pdf_path, converted = _ensure_preview_pdf(
        record,
        request.app.state.settings,
        request.app.state.job_manager.heavy_job_semaphore,
    )
    safe_preview_name = sanitize_filename(f"{Path(record.filename).stem}_preview.pdf")
    headers = {
        "Content-Disposition": f'inline; filename="{safe_preview_name}"',
        "X-DocMorph-Converted": "true" if converted else "false",
        "X-DocMorph-Page-Count": str(record.page_count),
    }
    return FileResponse(path=pdf_path, media_type="application/pdf", headers=headers)


@router.get("/{document_id}/preview", summary="Render a single page thumbnail as PNG")
def preview_document_page(
    document_id: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    width: int = Query(default=280, ge=80, le=1200),
) -> Response:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    if record.is_encrypted:
        raise ValidationError(
            "Cannot preview a password-protected PDF without unlocking it.",
            code="PASSWORD_REQUIRED",
        )
    pdf_path, _converted = _ensure_preview_pdf(
        record,
        request.app.state.settings,
        request.app.state.job_manager.heavy_job_semaphore,
    )

    doc = pymupdf.open(str(pdf_path))
    try:
        if page > doc.page_count:
            raise ValidationError(
                f"Page {page} exceeds document page count ({doc.page_count}).",
                code="INVALID_PAGE_RANGE",
            )
        pdf_page = doc[page - 1]
        scale = min(2.0, max(0.15, width / max(1.0, float(pdf_page.rect.width))))
        pix = pdf_page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        png_bytes = pix.tobytes("png")
    finally:
        doc.close()

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/{document_id}/blank-pages", summary="Detect potentially blank pages in a document")
def detect_blank_pages(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    if record.extension not in {".pdf", ".docx", ".doc"}:
        raise ValidationError("Blank page detection applies to PDF, DOCX, and DOC files.")
    if record.is_encrypted:
        raise ValidationError("Cannot inspect a password-protected PDF.", code="PASSWORD_REQUIRED")

    pdf_path, converted = _ensure_preview_pdf(
        record,
        request.app.state.settings,
        request.app.state.job_manager.heavy_job_semaphore,
    )
    blank_pages: list[int] = []
    doc = pymupdf.open(str(pdf_path))
    try:
        for idx in range(doc.page_count):
            page = doc[idx]
            if (page.get_text("text") or "").strip():
                continue
            if page.get_images(full=False):
                continue
            if len(page.get_drawings()) > 2:
                continue
            blank_pages.append(idx + 1)
    finally:
        doc.close()

    return {
        "document_id": document_id,
        "blank_pages": blank_pages,
        "count": len(blank_pages),
        "converted_preview": converted,
    }


@router.delete("/{document_id}", summary="Delete an uploaded document immediately")
async def delete_document(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    request.app.state.document_store.delete(document_id, session_id)
    with _preview_locks_guard:
        _preview_locks.pop(document_id, None)
    return {"deleted": True, "document_id": document_id}
