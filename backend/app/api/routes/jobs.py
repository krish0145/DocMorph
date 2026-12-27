"""Job status, SSE progress stream, cancellation, download, and deletion endpoints."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

from app.core.exceptions import NotFoundError, ValidationError
from app.core.job_manager import JobStatus
from app.core.security import sanitize_filename
from app.core.session import get_session_id

router = APIRouter(prefix="/jobs", tags=["Jobs"])

_TERMINAL_STATES = {
    JobStatus.COMPLETED,
    JobStatus.FAILED,
    JobStatus.CANCELLED,
    JobStatus.EXPIRED,
}


@router.get("/{job_id}", summary="Get current job status and metadata")
async def get_job_status(job_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    record = request.app.state.job_manager.get_job(job_id, session_id)
    return record.to_public_dict()


@router.get("/{job_id}/events", summary="Stream job progress updates via SSE")
async def stream_job_events(job_id: str, request: Request) -> StreamingResponse:
    session_id = get_session_id(request)
    job_manager = request.app.state.job_manager
    # Verify ownership immediately before opening stream
    job_manager.get_job(job_id, session_id)

    async def event_generator() -> AsyncIterator[str]:
        last_payload = ""
        while True:
            if await request.is_disconnected():
                break
            try:
                rec = job_manager.get_job(job_id, session_id)
            except NotFoundError:
                yield 'event: done\ndata: {"status":"expired"}\n\n'
                break

            payload = json.dumps(rec.to_public_dict())
            if payload != last_payload:
                yield f"data: {payload}\n\n"
                last_payload = payload

            if rec.status in _TERMINAL_STATES:
                yield f"event: done\ndata: {payload}\n\n"
                break
            await asyncio.sleep(0.25)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{job_id}/cancel", summary="Request cooperative cancellation of a job")
async def cancel_job(job_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    record = request.app.state.job_manager.cancel_job(job_id, session_id)
    return record.to_public_dict()


@router.get("/{job_id}/download", summary="Download the completed job output file")
async def download_job_output(
    job_id: str,
    request: Request,
    filename: str | None = Query(default=None, max_length=150),
    inline: bool = Query(default=False),
) -> FileResponse:
    session_id = get_session_id(request)
    record = request.app.state.job_manager.get_job(job_id, session_id)
    if record.status != JobStatus.COMPLETED:
        raise ValidationError("Job output is not ready for download yet.", code="JOB_NOT_READY")
    if not record.output_path or not record.output_path.exists():
        raise NotFoundError("Output file has expired or been removed.", code="OUTPUT_EXPIRED")

    default_name = record.output_filename or "docmorph_output"
    if filename:
        safe = sanitize_filename(filename)
        # Preserve original extension if user omitted it
        orig_ext = record.output_path.suffix.lower()
        if orig_ext and not safe.lower().endswith(orig_ext):
            safe = sanitize_filename(f"{safe}{orig_ext}")
    else:
        safe = sanitize_filename(default_name)

    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=record.output_path,
        media_type=record.output_media_type or "application/octet-stream",
        filename=safe,
        headers={"Content-Disposition": f'{disposition}; filename="{safe}"'},
    )


@router.delete("/{job_id}", summary="Cancel and delete a job and its output immediately")
async def delete_job(job_id: str, request: Request) -> dict:
    session_id = get_session_id(request)
    request.app.state.job_manager.delete_job(job_id, session_id)
    return {"deleted": True, "job_id": job_id}
