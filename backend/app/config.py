"""Centralized configuration for DocMorph backend."""

from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_CLOUD_DEFAULTS: dict[str, object] = {
    "max_file_size_bytes": 20 * 1024 * 1024,  # 20 MiB
    "max_combined_upload_bytes": 50 * 1024 * 1024,  # 50 MiB
    "chunk_size_bytes": 2 * 1024 * 1024,  # 2 MiB
    "max_pdf_pages": 100,
    "max_merge_files": 10,
    "max_ocr_pages": 10,
    "max_image_pixels": 40_000_000,
    "max_workers": 1,
    "max_concurrent_heavy_jobs": 1,
    "max_queued_jobs": 3,
    "max_docs_per_session": 15,
    "max_runtime_storage_bytes": 250 * 1024 * 1024,  # 250 MiB
    "job_timeout_seconds": 120,
    "output_ttl_seconds": 900,  # 15 minutes
    "upload_ttl_seconds": 900,  # 15 minutes
    "cleanup_interval_seconds": 120,  # 2 minutes
    "min_free_disk_bytes": 128 * 1024 * 1024,  # 128 MiB
    "cookie_secure": True,
    "trust_proxy_headers": True,
    "rate_limit_enabled": True,
    "rate_limit_uploads_per_minute": 20,
    "rate_limit_jobs_per_minute": 10,
    "rate_limit_job_status_per_minute": 60,
    "rate_limit_api_per_minute": 60,
    "enable_api_docs": False,
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables (DOCMORPH_*)."""

    model_config = SettingsConfigDict(
        env_prefix="DOCMORPH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # General
    app_name: str = "DocMorph"
    app_tagline: str = "Transform. Simplify. Empower."
    app_version: str = "1.0.0"
    env: str = "development"
    deployment_mode: Literal["local", "cloud"] = "local"
    source_url: str = "https://github.com/krish0145/DocMorph"
    frontend_dist_dir: str = ""
    enable_api_docs: bool = True
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False
    api_prefix: str = "/api/v1"

    # CORS, Host & proxy validation (comma-separated strings)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    allowed_hosts: str = "127.0.0.1,localhost,testserver"
    trust_proxy_headers: bool = False
    # 0 = Render/CF (True-Client-IP/CF-Connecting-IP only; never leftmost XFF);
    # >=1 = right-to-left hop in X-Forwarded-For
    trusted_proxy_hops: int = 0

    # Target processing & upload limits (explicit binary byte definitions; local defaults preserved)
    max_file_size_bytes: int = 500 * 1024 * 1024  # 500 MiB
    max_combined_upload_bytes: int = 1024 * 1024 * 1024  # 1 GiB
    max_pdf_pages: int = 2000
    max_merge_files: int = 50
    max_ocr_pages: int = 500
    chunk_size_bytes: int = 5 * 1024 * 1024  # 5 MiB

    # Image safety (decompression bomb protection)
    max_image_pixels: int = 178_956_970  # Pillow safe default ceiling

    # Temporary storage & TTLs
    temp_dir: str = ""
    output_ttl_seconds: int = 1800  # 30 minutes
    upload_ttl_seconds: int = 3600  # 60 minutes
    cleanup_interval_seconds: int = 300  # 5 minutes
    min_free_disk_bytes: int = 1024 * 1024 * 1024  # 1 GiB safety buffer
    max_runtime_storage_bytes: int = 0  # 0 = no artificial cap in local mode
    max_docs_per_session: int = 100

    # Concurrency & timeouts
    max_workers: int = max(1, min(4, (os.cpu_count() or 2) // 2))
    max_concurrent_heavy_jobs: int = 2
    max_queued_jobs: int = 20
    job_timeout_seconds: int = 600

    # Rate limiting (enabled automatically in cloud mode)
    rate_limit_enabled: bool = False
    rate_limit_uploads_per_minute: int = 30
    rate_limit_jobs_per_minute: int = 20
    rate_limit_job_status_per_minute: int = 120
    rate_limit_api_per_minute: int = 120

    # Optional external binary overrides
    tesseract_cmd: str = ""
    libreoffice_cmd: str = ""
    ghostscript_cmd: str = ""

    # Security
    cookie_secure: bool = False
    session_cookie_name: str = "docmorph_session"
    # Optional restricted-preview access gate (empty = disabled)
    access_gate_token: str = ""
    access_gate_cookie_name: str = "docmorph_gate"
    # Opt-in non-sensitive proxy header diagnostics (disabled by default; requires diag_token)
    enable_proxy_diagnostics: bool = False
    diag_token: str = ""

    @model_validator(mode="after")
    def _apply_cloud_profile_defaults(self) -> Settings:
        """Apply conservative cloud-tier defaults for any unset fields in cloud mode."""
        if self.deployment_mode == "cloud":
            for field_name, default_val in _CLOUD_DEFAULTS.items():
                if field_name not in self.model_fields_set:
                    object.__setattr__(self, field_name, default_val)
        return self

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, value: str) -> str:
        return value.strip()

    @property
    def is_cloud(self) -> bool:
        return self.deployment_mode == "cloud"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def runtime_root(self) -> Path:
        """Isolated root directory for temporary uploads, work dirs, and outputs."""
        if self.temp_dir:
            return Path(self.temp_dir).expanduser().resolve()
        return (Path(tempfile.gettempdir()) / "docmorph_runtime").resolve()

    @property
    def resolved_frontend_dist(self) -> Path | None:
        """Return compiled frontend dist path if explicitly set or auto-discovered."""
        if self.frontend_dist_dir:
            candidate = Path(self.frontend_dist_dir).expanduser().resolve()
            if candidate.is_dir() and (candidate / "index.html").is_file():
                return candidate
            return None
        # Default repo layout: <repo>/backend/app/config.py -> <repo>/frontend/dist
        auto_dist = Path(__file__).resolve().parents[2].parent / "frontend" / "dist"
        if auto_dist.is_dir() and (auto_dist / "index.html").is_file():
            return auto_dist
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
