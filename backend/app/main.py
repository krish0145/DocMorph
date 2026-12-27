"""FastAPI application entry point for DocMorph."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from PIL import Image

from app.api.routes.documents import router as documents_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.system import router as system_router
from app.api.routes.tools import router as tools_router
from app.api.routes.uploads import router as uploads_router
from app.config import Settings, get_settings
from app.core.document_store import DocumentStore
from app.core.exceptions import DocMorphError
from app.core.file_manager import FileManager
from app.core.job_manager import JobManager
from app.core.upload_manager import UploadManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("docmorph")


async def _periodic_cleanup_loop(
    file_manager: FileManager,
    upload_manager: UploadManager,
    document_store: DocumentStore,
    job_manager: JobManager,
    interval_seconds: int,
) -> None:
    """Periodically prune expired temporary files, uploads, docs, and job artifacts."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            upload_manager.cleanup_expired()
            document_store.cleanup_expired()
            job_manager.cleanup_expired()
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

        app.state.settings = settings
        app.state.start_time = time.time()
        app.state.file_manager = file_manager
        app.state.upload_manager = upload_manager
        app.state.document_store = document_store
        app.state.job_manager = job_manager

        cleanup_task = asyncio.create_task(
            _periodic_cleanup_loop(
                file_manager,
                upload_manager,
                document_store,
                job_manager,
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

    app = FastAPI(
        title=f"{settings.app_name} API",
        description=(
            f"{settings.app_tagline} Privacy-focused, local-first document processing API. "
            "Licensed under AGPL-3.0-or-later."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.allowed_host_list,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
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

    app.include_router(system_router, prefix=settings.api_prefix)
    app.include_router(uploads_router, prefix=settings.api_prefix)
    app.include_router(documents_router, prefix=settings.api_prefix)
    app.include_router(jobs_router, prefix=settings.api_prefix)
    app.include_router(tools_router, prefix=settings.api_prefix)
    return app


app = create_app()
