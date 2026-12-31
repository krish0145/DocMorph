"""System health and capabilities endpoints."""

from __future__ import annotations

import ipaddress
import secrets
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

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


@router.get(
    "/health",
    response_model=HealthResponse,
    response_model_exclude_none=True,
    summary="Backend health check",
)
async def health_check(request: Request) -> HealthResponse:
    settings = request.app.state.settings
    if settings.is_cloud:
        # Minimize unauthenticated public cloud health output (no disk/uptime/env metadata).
        return HealthResponse(
            status="ok",
            app=settings.app_name,
            version=settings.app_version,
        )
    file_manager = request.app.state.file_manager
    start_time: float = request.app.state.start_time
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.env,
        uptime_seconds=round(max(0.0, time.time() - start_time), 2),
        free_disk_bytes=file_manager.get_free_disk_bytes(),
        job_persistence="in-memory (resets on restart)",
    )


@router.head("/health", include_in_schema=False)
async def health_check_head() -> Response:
    return Response(status_code=200)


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
        notes.append(
            "Signed 32-bit mode-I TIFF images and TIFFs exceeding 64 frames are blocked "
            "as defense-in-depth (CVE-2026-137940 pending upstream Pillow 13.1.0+)."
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


@router.get(
    "/diagnostics/proxy",
    include_in_schema=False,
    summary="Opt-in non-sensitive proxy header shape diagnostic",
)
async def proxy_header_diagnostics(request: Request) -> JSONResponse:
    """Verify reverse-proxy header topology without returning raw IPs, tokens, or PII."""
    settings = request.app.state.settings
    if not settings.enable_proxy_diagnostics or not settings.diag_token:
        return JSONResponse(
            status_code=404,
            content={"code": "NOT_FOUND", "message": "API endpoint not found."},
        )
    supplied = request.headers.get("x-docmorph-diag-token", "")
    if not supplied or not secrets.compare_digest(supplied, settings.diag_token):
        return JSONResponse(
            status_code=404,
            content={"code": "NOT_FOUND", "message": "API endpoint not found."},
        )

    def _valid_ip(val: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
        try:
            return ipaddress.ip_address(val.strip())
        except ValueError:
            return None

    true_client = request.headers.get("true-client-ip", "").strip()
    cf_ip = request.headers.get("cf-connecting-ip", "").strip()
    xff = request.headers.get("x-forwarded-for", "").strip()
    real_ip = request.headers.get("x-real-ip", "").strip()
    xff_parts = [p.strip() for p in xff.split(",") if p.strip()] if xff else []
    fwd_proto = request.headers.get("x-forwarded-proto", "").strip().lower()
    if fwd_proto not in {"http", "https"}:
        fwd_proto = ""

    selected_source = "socket"
    selected_ip = _valid_ip(request.client.host) if request.client and request.client.host else None
    if settings.trust_proxy_headers:
        if true_client and _valid_ip(true_client):
            selected_source = "true-client-ip"
            selected_ip = _valid_ip(true_client)
        elif cf_ip and _valid_ip(cf_ip):
            selected_source = "cf-connecting-ip"
            selected_ip = _valid_ip(cf_ip)
        elif settings.trusted_proxy_hops > 0:
            if xff_parts and len(xff_parts) >= settings.trusted_proxy_hops:
                cand = _valid_ip(xff_parts[-settings.trusted_proxy_hops])
                if cand:
                    selected_source = "x-forwarded-for"
                    selected_ip = cand
            if selected_source == "socket" and real_ip and _valid_ip(real_ip):
                selected_source = "x-real-ip"
                selected_ip = _valid_ip(real_ip)

    return JSONResponse(
        content={
            "deployment_mode": settings.deployment_mode,
            "trust_proxy_headers": settings.trust_proxy_headers,
            "trusted_proxy_hops": settings.trusted_proxy_hops,
            "selected_source": selected_source,
            "ip_version": selected_ip.version if selected_ip else None,
            "has_true_client_ip": bool(true_client and _valid_ip(true_client)),
            "has_cf_connecting_ip": bool(cf_ip and _valid_ip(cf_ip)),
            "has_x_forwarded_for": bool(xff_parts),
            "xff_hop_count": len(xff_parts),
            "has_x_real_ip": bool(real_ip and _valid_ip(real_ip)),
            "forwarded_proto": fwd_proto,
        }
    )


class AccessLoginRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


@router.post(
    "/access/login",
    include_in_schema=False,
    summary="Exchange restricted-preview token via JSON body for HttpOnly cookie",
)
async def access_gate_login(payload: AccessLoginRequest, request: Request) -> JSONResponse:
    """Header-free alternative avoiding URL query-string token leakage."""
    settings = request.app.state.settings
    expected = settings.access_gate_token.strip()
    if not expected:
        return JSONResponse(
            status_code=404,
            content={"code": "NOT_FOUND", "message": "Access gate is not enabled."},
        )
    if not secrets.compare_digest(payload.token, expected):
        return JSONResponse(
            status_code=401,
            content={"code": "ACCESS_RESTRICTED", "message": "Invalid access token."},
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )
    resp = JSONResponse(
        content={"authenticated": True},
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
    resp.set_cookie(
        key=settings.access_gate_cookie_name,
        value=expected,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return resp
