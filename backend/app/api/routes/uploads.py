"""Chunked upload endpoints (/api/v1/uploads/*)."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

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
        "chunk_size_bytes": request.app.state.settings.chunk_size_bytes,
    }


@router.put("/{upload_id}/chunks/{index}", summary="Upload a single binary chunk")
async def upload_chunk(upload_id: str, index: int, request: Request) -> dict:
    session_id = get_session_id(request)
    upload_manager = request.app.state.upload_manager
    data = await request.body()
    return upload_manager.write_chunk(
        upload_id=upload_id,
        session_owner=session_id,
        index=index,
        data_bytes=data,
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
