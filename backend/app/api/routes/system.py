"""System health and capabilities endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Request

from app.core.format_manager import build_compatibility_matrix
from app.schemas.common import (
    CapabilitiesResponse,
    HealthResponse,
    LimitsSchema,
    ToolCapability,
)
from app.utils.dependencies import detect_dependencies

router = APIRouter(tags=["System"])


def _build_tool_catalog(deps: dict) -> list[ToolCapability]:
    """Return honest implementation & dependency status for all 12 scoped tools."""
    has_tesseract = bool(deps["external"]["tesseract"]["available"])
    has_libreoffice = bool(deps["external"]["libreoffice"]["available"])

    specs = [
        ("smart-replace", "Smart Replace", 2, True, []),
        ("extract-text", "Extract Text", 2, True, [] if has_tesseract else ["tesseract"]),
        ("ocr-scanner", "OCR Scanner", 3, has_tesseract, [] if has_tesseract else ["tesseract"]),
        ("remove-pages", "Remove Pages", 2, True, []),
        ("merge-pdf", "Merge Documents", 2, True, []),
        ("split-pdf", "Split Documents", 2, True, []),
        (
            "convert-files",
            "Convert Files",
            3,
            True,
            ([] if has_libreoffice else ["libreoffice"])
            + ([] if has_tesseract else ["tesseract (for searchable PDF)"]),
        ),
        ("compress-pdf", "Compress Documents", 3, True, []),
        ("organize-pdf", "Organize Documents", 3, True, []),
        ("extract-images", "Extract Images", 3, True, []),
        ("add-watermark", "Add Watermark", 3, True, []),
        ("live-preview", "Live Document Preview", 2, True, []),
    ]
    return [
        ToolCapability(
            id=tid,
            name=name,
            phase=phase,
            implemented=implemented,
            available=implemented,
            status_label="Available" if implemented else f"Planned — Phase {phase}",
            missing_dependencies=missing,
        )
        for tid, name, phase, implemented, missing in specs
    ]


@router.get("/health", response_model=HealthResponse, summary="Backend health check")
async def health_check(request: Request) -> HealthResponse:
    settings = request.app.state.settings
    file_manager = request.app.state.file_manager
    start_time: float = request.app.state.start_time
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.env,
        uptime_seconds=round(max(0.0, time.time() - start_time), 2),
        free_disk_bytes=file_manager.get_free_disk_bytes(),
    )


@router.get(
    "/capabilities",
    response_model=CapabilitiesResponse,
    summary="Runtime limits, detected dependencies, and honest tool status",
)
async def get_capabilities(request: Request) -> CapabilitiesResponse:
    settings = request.app.state.settings
    deps = detect_dependencies(settings)
    notes = [
        "All 12 core & advanced document tools are implemented.",
        "Configured file size and page limits are provisional ceilings, not hardware guarantees.",
        "In-memory upload, document, and job records do not persist across backend restarts.",
    ]
    if settings.is_cloud:
        notes.append(
            "Hosted cloud mode: documents are processed on this remote server and removed "
            f"automatically after TTL ({settings.output_ttl_seconds // 60} min). "
            "Avoid uploading highly sensitive documents."
        )
    else:
        notes.append(
            "Local execution processes documents on this computer; "
            "hosted deployments process on the host server."
        )

    return CapabilitiesResponse(
        app=settings.app_name,
        tagline=settings.app_tagline,
        version=settings.app_version,
        deployment_mode=settings.deployment_mode,
        source_url=settings.source_url,
        limits=LimitsSchema(
            max_file_size_bytes=settings.max_file_size_bytes,
            max_combined_upload_bytes=settings.max_combined_upload_bytes,
            max_pdf_pages=settings.max_pdf_pages,
            max_merge_files=settings.max_merge_files,
            max_ocr_pages=settings.max_ocr_pages,
            chunk_size_bytes=settings.chunk_size_bytes,
            output_ttl_seconds=settings.output_ttl_seconds,
            upload_ttl_seconds=settings.upload_ttl_seconds,
            max_workers=settings.max_workers,
            max_concurrent_heavy_jobs=settings.max_concurrent_heavy_jobs,
            max_queued_jobs=settings.max_queued_jobs,
            max_docs_per_session=settings.max_docs_per_session,
            max_runtime_storage_bytes=settings.max_runtime_storage_bytes,
            job_timeout_seconds=settings.job_timeout_seconds,
            rate_limit_enabled=settings.rate_limit_enabled,
        ),
        dependencies=deps,
        tools=_build_tool_catalog(deps),
        compatibility=build_compatibility_matrix(settings),
        notes=notes,
    )
