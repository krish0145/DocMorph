"""FastAPI application entry point for DocMorph."""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

from app.api.routes.documents import prune_preview_locks
from app.api.routes.documents import router as documents_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.system import router as system_router
from app.api.routes.tools import router as tools_router
from app.api.routes.uploads import router as uploads_router
from app.config import Settings, get_settings
from app.core.document_store import DocumentStore
from app.core.exceptions import DocMorphError, RateLimitError
from app.core.file_manager import FileManager
from app.core.job_manager import JobManager
from app.core.rate_limiter import SlidingWindowRateLimiter, get_client_ip
from app.core.security import ensure_within_directory
from app.core.upload_manager import UploadManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("docmorph")

_CLOUD_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'wasm-unsafe-eval'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self' blob:; "
    "frame-src 'self' blob:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)


class _ForwardedProtoMiddleware:
    """Safely propagate X-Forwarded-Proto scheme behind trusted ingress WITHOUT touching client IP.

    Replaces Uvicorn's ProxyHeadersMiddleware (--no-proxy-headers) so client-controlled
    leftmost X-Forwarded-For values can NEVER overwrite scope["client"].
    Only active when `settings.trust_proxy_headers` is True (cloud deployments behind a
    non-directly-exposed ingress proxy such as Render).
    """

    def __init__(self, app) -> None:
        self.inner_app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            headers = scope.get("headers") or ()
            proto_raw: bytes | None = None
            for name, value in headers:
                if name == b"x-forwarded-proto":
                    proto_raw = value
            if proto_raw is not None:
                # Take the rightmost hop appended by the trusted edge proxy.
                proto = proto_raw.decode("latin1").split(",")[-1].strip().lower()
                if proto in {"http", "https"}:
                    scope = dict(scope)
                    scope["scheme"] = proto
        await self.inner_app(scope, receive, send)


class _HealthExemptTrustedHostMiddleware:
    """Enforce Starlette TrustedHostMiddleware on every route except exact GET/HEAD health probes.

    Render's internal health checker probes port 10000 using an internal IP/host header
    (e.g. `10.x.x.x:10000`), which is not listed in `DOCMORPH_ALLOWED_HOSTS`. Exempting
    only the exact read-only health path preserves strict host validation on all other routes.
    """

    def __init__(self, app, *, allowed_hosts: list[str], health_path: str) -> None:
        self.inner_app = app
        self.trusted = TrustedHostMiddleware(app, allowed_hosts=allowed_hosts)
        self.health_path = health_path

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope["type"] == "http"
            and scope.get("method") in {"GET", "HEAD"}
            and scope.get("path") == self.health_path
        ):
            await self.inner_app(scope, receive, send)
            return
        await self.trusted(scope, receive, send)


async def _periodic_cleanup_loop(
    file_manager: FileManager,
    upload_manager: UploadManager,
    document_store: DocumentStore,
    job_manager: JobManager,
    rate_limiter: SlidingWindowRateLimiter,
    interval_seconds: int,
) -> None:
    """Periodically prune expired temporary files, uploads, docs, locks, and job artifacts."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            upload_manager.cleanup_expired()
            document_store.cleanup_expired()
            job_manager.cleanup_expired()
            prune_preview_locks(document_store.get_active_document_ids())
            rate_limiter.prune()
            active = (
                upload_manager.get_active_ids()
                | document_store.get_active_ids()
                | job_manager.get_active_ids()
            )
            file_manager.cleanup_stale(active_ids=active)
        except Exception:
            logger.warning("Periodic temp cleanup encountered an error.")


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    frontend_dist = settings.resolved_frontend_dist

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        file_manager = FileManager(settings)
        file_manager.ensure_directories()
        removed = file_manager.cleanup_stale(startup=True)
        if removed:
            logger.info("Startup cleanup removed %d stale temporary directories.", removed)

        upload_manager = UploadManager(settings, file_manager)
        document_store = DocumentStore(settings, file_manager)
        job_manager = JobManager(settings, file_manager)
        rate_limiter = SlidingWindowRateLimiter()

        app.state.settings = settings
        app.state.start_time = time.time()
        app.state.file_manager = file_manager
        app.state.upload_manager = upload_manager
        app.state.document_store = document_store
        app.state.job_manager = job_manager
        app.state.rate_limiter = rate_limiter

        cleanup_task = asyncio.create_task(
            _periodic_cleanup_loop(
                file_manager,
                upload_manager,
                document_store,
                job_manager,
                rate_limiter,
                settings.cleanup_interval_seconds,
            )
        )
        try:
            yield
        finally:
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task
            job_manager.shutdown()

    mode_desc = (
        "Hosted cloud deployment — uploaded documents are processed temporarily on this server."
        if settings.is_cloud
        else "Privacy-focused, local-first document processing API."
    )
    app = FastAPI(
        title=f"{settings.app_name} API",
        description=(
            f"{settings.app_tagline} {mode_desc} Licensed under AGPL-3.0-or-later."
        ),
        version=settings.app_version,
        docs_url="/docs" if settings.enable_api_docs else None,
        redoc_url="/redoc" if settings.enable_api_docs else None,
        openapi_url="/openapi.json" if settings.enable_api_docs else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def access_gate_middleware(request: Request, call_next):
        """Optional restricted-preview gate (enabled only when DOCMORPH_ACCESS_GATE_TOKEN set).

        Accepts header authentication (`X-DocMorph-Access`) or an HttpOnly session cookie
        issued via `POST /api/v1/access/login` (never query-string tokens, which leak into
        URLs, browser history, proxy access logs, and Referer headers).
        """
        expected = settings.access_gate_token.strip()
        if not expected:
            return await call_next(request)

        path = request.url.path
        if (
            path == f"{settings.api_prefix}/health"
            or (request.method == "POST" and path == f"{settings.api_prefix}/access/login")
            or request.method == "OPTIONS"
        ):
            return await call_next(request)

        header_token = request.headers.get("x-docmorph-access", "")
        cookie_token = request.cookies.get(settings.access_gate_cookie_name, "")
        if (header_token and secrets.compare_digest(header_token, expected)) or (
            cookie_token and secrets.compare_digest(cookie_token, expected)
        ):
            return await call_next(request)

        return JSONResponse(
            status_code=401,
            content={
                "code": "ACCESS_RESTRICTED",
                "message": "Restricted preview deployment. A valid access token is required.",
                "recovery_hint": (
                    "Send header X-DocMorph-Access or exchange a token via "
                    "POST /api/v1/access/login."
                ),
            },
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
            },
        )

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if settings.rate_limit_enabled and request.url.path.startswith(settings.api_prefix):
            path = request.url.path
            health_path = f"{settings.api_prefix}/health"
            if path != health_path and request.method != "OPTIONS":
                limiter: SlidingWindowRateLimiter | None = getattr(
                    request.app.state, "rate_limiter", None
                )
                if limiter is not None:
                    ip = get_client_ip(
                        request,
                        trust_proxy_headers=settings.trust_proxy_headers,
                        trusted_proxy_hops=settings.trusted_proxy_hops,
                    )
                    try:
                        jobs_prefix = f"{settings.api_prefix}/jobs/"
                        if (
                            request.method == "POST"
                            and path == f"{settings.api_prefix}/uploads/init"
                        ):
                            limiter.check("uploads", ip, settings.rate_limit_uploads_per_minute)
                        elif (
                            request.method == "POST"
                            and "/uploads/" not in path
                            and not path.endswith("/analyze")
                            and not path.endswith("/cancel")
                        ):
                            limiter.check("jobs", ip, settings.rate_limit_jobs_per_minute)
                        elif (
                            request.method == "GET"
                            and path.startswith(jobs_prefix)
                            and "/" not in path[len(jobs_prefix) :]
                        ):
                            # Dedicated bounded bucket for read-only job status polling so
                            # legitimate status checks never starve upload/download budgets.
                            limiter.check(
                                "job_status",
                                ip,
                                settings.rate_limit_job_status_per_minute,
                            )
                        else:
                            limiter.check("api", ip, settings.rate_limit_api_per_minute)
                    except RateLimitError as exc:
                        return JSONResponse(
                            status_code=exc.status_code,
                            content={
                                "code": exc.code,
                                "message": exc.message,
                                "recovery_hint": exc.recovery_hint,
                            },
                            headers={"Retry-After": str(exc.retry_after_seconds)},
                        )
        return await call_next(request)

    # Register host validation OUTSIDE access_gate and rate_limit so untrusted Host
    # headers are rejected with HTTP 400 immediately before consuming rate-limit state.
    app.add_middleware(
        _HealthExemptTrustedHostMiddleware,
        allowed_hosts=settings.allowed_host_list,
        health_path=f"{settings.api_prefix}/health",
    )
    if settings.trust_proxy_headers:
        app.add_middleware(_ForwardedProtoMiddleware)

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if settings.is_cloud or settings.cookie_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
            response.headers.setdefault("Content-Security-Policy", _CLOUD_CSP)
        return response

    @app.exception_handler(DocMorphError)
    async def docmorph_exception_handler(_: Request, exc: DocMorphError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "recovery_hint": exc.recovery_hint,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
        # Never expose absolute paths, document content, or internal stack traces.
        logger.error("Unhandled internal server error.")
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred while handling your request.",
                "recovery_hint": "Please try again or restart the backend service.",
            },
        )

    app.include_router(system_router, prefix=settings.api_prefix)
    app.include_router(uploads_router, prefix=settings.api_prefix)
    app.include_router(documents_router, prefix=settings.api_prefix)
    app.include_router(jobs_router, prefix=settings.api_prefix)
    app.include_router(tools_router, prefix=settings.api_prefix)

    if frontend_dist is not None:
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            # Never swallow unknown API routes or disabled OpenAPI docs routes with index.html.
            normalized = full_path.strip("/")
            api_prefix_bare = settings.api_prefix.lstrip("/")
            if normalized == api_prefix_bare or normalized.startswith(f"{api_prefix_bare}/"):
                return JSONResponse(
                    status_code=404,
                    content={"code": "NOT_FOUND", "message": "API endpoint not found."},
                )
            if not settings.enable_api_docs and (
                normalized in {"docs", "redoc", "openapi.json"}
                or normalized.startswith(("docs/", "redoc/"))
            ):
                return JSONResponse(
                    status_code=404,
                    content={"code": "NOT_FOUND", "message": "API documentation is disabled."},
                )
            if full_path:
                try:
                    candidate = ensure_within_directory(frontend_dist, frontend_dist / full_path)
                    if candidate.is_file():
                        return FileResponse(path=candidate)
                except DocMorphError:
                    return JSONResponse(
                        status_code=400,
                        content={"code": "INVALID_PATH", "message": "Invalid asset path."},
                    )
            return FileResponse(path=frontend_dist / "index.html", media_type="text/html")
    else:

        @app.get("/", include_in_schema=False)
        async def root() -> dict[str, str]:
            return {
                "app": settings.app_name,
                "tagline": settings.app_tagline,
                "version": settings.app_version,
                "docs": "/docs",
                "health": f"{settings.api_prefix}/health",
                "capabilities": f"{settings.api_prefix}/capabilities",
            }

    return app


app = create_app()
