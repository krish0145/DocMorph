"""Document metadata, preview thumbnails, file streaming, and blank-page detection."""

from __future__ import annotations

import pymupdf
from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, Response

from app.core.exceptions import ValidationError
from app.core.session import get_session_id

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("/{document_id}/info", summary="Get metadata for an uploaded document")
async def get_document_info(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    return record.to_public_dict()


@router.get("/{document_id}/file", summary="Stream uploaded file bytes (for local PDF.js preview)")
async def stream_document_file(document_id: str, request: Request) -> FileResponse:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    return FileResponse(
        path=record.file_path,
        media_type=record.media_type,
        filename=record.filename,
        headers={"Content-Disposition": f'inline; filename="{record.filename}"'},
    )


@router.get("/{document_id}/preview", summary="Render a single PDF page thumbnail as PNG")
async def preview_document_page(
    document_id: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    width: int = Query(default=280, ge=80, le=1200),
) -> Response:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    if record.extension != ".pdf":
        raise ValidationError(
            "Page thumbnail preview is only available for PDF files.",
            code="UNSUPPORTED_PREVIEW",
        )
    if record.is_encrypted:
        raise ValidationError(
            "Cannot preview a password-protected PDF without unlocking it.",
            code="PASSWORD_REQUIRED",
        )

    doc = pymupdf.open(str(record.file_path))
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


@router.get("/{document_id}/blank-pages", summary="Detect potentially blank pages in a PDF")
async def detect_blank_pages(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    record = request.app.state.document_store.get(document_id, session_id)
    if record.extension != ".pdf":
        raise ValidationError("Blank page detection only applies to PDF files.")
    if record.is_encrypted:
        raise ValidationError("Cannot inspect a password-protected PDF.", code="PASSWORD_REQUIRED")

    blank_pages: list[int] = []
    doc = pymupdf.open(str(record.file_path))
    try:
        for idx in range(doc.page_count):
            page = doc[idx]
            if (page.get_text("text") or "").strip():
                continue
            if page.get_images(full=False):
                continue
            # Check drawings / vector ink conservatively
            if len(page.get_drawings()) > 2:
                continue
            blank_pages.append(idx + 1)
    finally:
        doc.close()

    return {"document_id": document_id, "blank_pages": blank_pages, "count": len(blank_pages)}


@router.delete("/{document_id}", summary="Delete an uploaded document immediately")
async def delete_document(document_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    request.app.state.document_store.delete(document_id, session_id)
    return {"deleted": True, "document_id": document_id}
