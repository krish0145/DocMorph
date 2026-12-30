"""Shared API response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    code: str
    message: str
    recovery_hint: str | None = None


class HealthResponse(BaseModel):
    status: str = "ok"
    app: str
    version: str
    environment: str | None = None
    uptime_seconds: float | None = None
    free_disk_bytes: int | None = None
    job_persistence: str | None = None


class LimitsSchema(BaseModel):
    max_file_size_bytes: int
    max_combined_upload_bytes: int
    max_pdf_pages: int
    max_merge_files: int
    max_ocr_pages: int
    chunk_size_bytes: int
    output_ttl_seconds: int
    upload_ttl_seconds: int
    max_workers: int
    max_concurrent_heavy_jobs: int = 2
    max_queued_jobs: int = 20
    max_docs_per_session: int = 100
    max_runtime_storage_bytes: int = 0
    job_timeout_seconds: int
    rate_limit_enabled: bool = False
    daily_usage_limit: str = "unlimited"


class ToolCapability(BaseModel):
    id: str
    name: str
    phase: int
    implemented: bool = False
    available: bool = False
    status_label: str
    missing_dependencies: list[str] = Field(default_factory=list)


class CapabilitiesResponse(BaseModel):
    app: str
    tagline: str
    version: str
    deployment_mode: str = "local"
    source_url: str = "https://github.com/krish0145/DocMorph"
    license: str = "AGPL-3.0-or-later"
    limits: LimitsSchema
    dependencies: dict[str, Any]
    tools: list[ToolCapability]
    compatibility: dict[str, Any] = Field(default_factory=dict)
    notes: list[str]
