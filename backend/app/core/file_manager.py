"""Isolated temporary directory management, disk monitoring, and TTL cleanup."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from app.config import Settings
from app.core.exceptions import InsufficientResourcesError
from app.core.security import ensure_within_directory

logger = logging.getLogger("docmorph.files")


class FileManager:
    """Manages isolated temporary workspaces strictly inside settings.runtime_root."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.root: Path = settings.runtime_root
        self.uploads_dir: Path = self.root / "uploads"
        self.documents_dir: Path = self.root / "documents"
        self.jobs_dir: Path = self.root / "jobs"

    def ensure_directories(self) -> None:
        """Create runtime subdirectories safely."""
        for directory in (self.root, self.uploads_dir, self.documents_dir, self.jobs_dir):
            directory.mkdir(parents=True, exist_ok=True)

    def get_free_disk_bytes(self) -> int:
        """Return currently available free bytes on the runtime storage volume."""
        self.ensure_directories()
        usage = shutil.disk_usage(self.root)
        return int(usage.free)

    def get_runtime_used_bytes(self) -> int:
        """Return total bytes currently stored inside the managed runtime root."""
        self.ensure_directories()
        total = 0
        for entry in self.root.rglob("*"):
            try:
                if entry.is_file():
                    total += entry.stat().st_size
            except OSError:
                continue
        return total

    def check_disk_space(self, required_bytes: int = 0) -> None:
        """Raise InsufficientResourcesError if disk space or cloud quota is exceeded."""
        free_bytes = self.get_free_disk_bytes()
        needed = required_bytes + self.settings.min_free_disk_bytes
        if free_bytes < needed:
            free_mb = round(free_bytes / (1024 * 1024))
            raise InsufficientResourcesError(
                f"Insufficient temporary disk space ({free_mb} MB available).",
                recovery_hint="Free up disk space and try again.",
            )
        if self.settings.max_runtime_storage_bytes > 0:
            used_bytes = self.get_runtime_used_bytes()
            if (used_bytes + required_bytes) > self.settings.max_runtime_storage_bytes:
                limit_mb = self.settings.max_runtime_storage_bytes // (1024 * 1024)
                raise InsufficientResourcesError(
                    f"Temporary server storage quota ({limit_mb} MB) is currently full.",
                    recovery_hint="Wait a few minutes for expired files to clear and try again.",
                )

    def create_scoped_dir(self, parent: Path, identifier: str) -> Path:
        """Create an isolated subdirectory inside parent with traversal protection."""
        self.ensure_directories()
        target = ensure_within_directory(parent, parent / identifier)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def safe_remove_dir(self, parent: Path, target: Path) -> bool:
        """Safely delete a directory strictly within parent."""
        try:
            resolved = ensure_within_directory(parent, target)
        except Exception:
            logger.warning("Blocked unsafe deletion attempt outside runtime directory.")
            return False
        if resolved.exists():
            shutil.rmtree(resolved, ignore_errors=True)
            return True
        return False

    def cleanup_stale(self, *, active_ids: set[str] | None = None, startup: bool = False) -> int:
        """Remove expired temporary folders without touching active resources."""
        self.ensure_directories()
        protected = active_ids or set()
        now = time.time()
        removed = 0

        targets = [
            (self.uploads_dir, self.settings.upload_ttl_seconds),
            (self.documents_dir, self.settings.output_ttl_seconds),
            (self.jobs_dir, self.settings.output_ttl_seconds),
        ]
        for parent, ttl in targets:
            if not parent.exists():
                continue
            for entry in parent.iterdir():
                if not entry.is_dir() or entry.name in protected:
                    continue
                age = now - entry.stat().st_mtime
                if (startup or age > ttl) and self.safe_remove_dir(parent, entry):
                    removed += 1
        return removed
