"""Chunked upload endpoints (/api/v1/uploads/*)."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.core.exceptions import PayloadTooLargeError, ValidationError
from app.core.session import get_or_create_session_id, get_session_id

router = APIRouter(prefix="/uploads", tags=["Uploads"])


class InitUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)
    total_chunks: int = Field(gt=0, le=2000)
    content_type: str = ""


@router.post("/init", summary="Initialize a chunked streaming upload")
async def init_upload(
    payload: InitUploadRequest,
    request: Request,
    response: Response,
) -> dict:
    session_id = get_or_create_session_id(request, response)
    settings = request.app.state.settings
    document_store = request.app.state.document_store
    if document_store.count_for_session(session_id) >= settings.max_docs_per_session:
        raise ValidationError(
            f"Session document limit reached ({settings.max_docs_per_session}).",
            code="SESSION_LIMIT_REACHED",
            recovery_hint="Delete an existing document before uploading another.",
        )
    upload_manager = request.app.state.upload_manager
    session = upload_manager.create_session(
        session_owner=session_id,
        filename=payload.filename,
        expected_size=payload.size_bytes,
        total_chunks=payload.total_chunks,
        content_type=payload.content_type,
    )
    return {
        "upload_id": session.upload_id,
        "filename": session.filename,
        "expected_size": session.expected_size,
        "total_chunks": session.total_chunks,
        "chunk_size_bytes": settings.chunk_size_bytes,
    }


@router.put("/{upload_id}/chunks/{index}", summary="Upload a single binary chunk")
async def upload_chunk(upload_id: str, index: int, request: Request) -> dict:
    session_id = get_session_id(request)
    settings = request.app.state.settings
    upload_manager = request.app.state.upload_manager
    # Bounded streaming read prevents unbounded RAM buffering from crafted requests.
    max_chunk_bytes = settings.chunk_size_bytes + 64 * 1024
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_chunk_bytes:
                raise PayloadTooLargeError(
                    f"Chunk exceeds maximum allowed chunk size "
                    f"({settings.chunk_size_bytes // (1024 * 1024)} MiB)."
                )
        except ValueError:
            raise ValidationError("Invalid Content-Length header.") from None

    # Validate session ownership before buffering payload bytes.
    upload_manager.get_session(upload_id, session_id)

    buf = bytearray()
    async for piece in request.stream():
        if len(buf) + len(piece) > max_chunk_bytes:
            raise PayloadTooLargeError(
                f"Chunk exceeds maximum allowed chunk size "
                f"({settings.chunk_size_bytes // (1024 * 1024)} MiB)."
            )
        buf.extend(piece)

    return upload_manager.write_chunk(
        upload_id=upload_id,
        session_owner=session_id,
        index=index,
        data_bytes=bytes(buf),
    )


@router.post("/{upload_id}/complete", summary="Assemble chunks and register validated document")
async def complete_upload(upload_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    upload_manager = request.app.state.upload_manager
    document_store = request.app.state.document_store
    record = upload_manager.complete_upload(
        upload_id=upload_id,
        session_owner=session_id,
        document_store=document_store,
    )
    return record.to_public_dict()


@router.delete("/{upload_id}", summary="Cancel and delete an incomplete upload")
async def cancel_upload(upload_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    upload_manager = request.app.state.upload_manager
    upload_manager.cancel_upload(upload_id, session_id)
    return {"deleted": True, "upload_id": upload_id}
