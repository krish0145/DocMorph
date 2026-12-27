"""Centralized configuration for DocMorph backend."""

from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False
    api_prefix: str = "/api/v1"

    # CORS & Host validation (comma-separated string)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    allowed_hosts: str = "127.0.0.1,localhost,testserver"

    # Target processing & upload limits (explicit binary byte definitions)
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

    # Concurrency & timeouts
    max_workers: int = max(1, min(4, (os.cpu_count() or 2) // 2))
    job_timeout_seconds: int = 600

    # Optional external binary overrides
    tesseract_cmd: str = ""
    libreoffice_cmd: str = ""
    ghostscript_cmd: str = ""

    # Security
    cookie_secure: bool = False
    session_cookie_name: str = "docmorph_session"

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, value: str) -> str:
        return value.strip()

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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
