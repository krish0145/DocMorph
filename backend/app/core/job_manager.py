"""Lightweight in-memory async job manager with bounded worker pool.

Note: In-memory job records do not survive application restarts.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.file_manager import FileManager
from app.core.security import generate_secure_id


class JobStatus(StrEnum):
    UPLOADING = "uploading"
    QUEUED = "queued"
    VALIDATING = "validating"
    PROCESSING = "processing"
    FINALIZING = "finalizing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


ACTIVE_JOB_STATUSES = {
    JobStatus.UPLOADING,
    JobStatus.QUEUED,
    JobStatus.VALIDATING,
    JobStatus.PROCESSING,
    JobStatus.FINALIZING,
}


@dataclass
class JobRecord:
    """State record for a single document-processing job."""

    job_id: str
    session_owner: str
    operation: str
    work_dir: Path
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    status: JobStatus = JobStatus.QUEUED
    progress_percent: float | None = None
    processed_pages: int = 0
    total_pages: int = 0
    stage: str = "Queued"
    warnings: list[str] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    output_path: Path | None = None
    output_filename: str | None = None
    output_media_type: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize job status without exposing internal server filesystem paths."""
        elapsed = None
        if self.started_at is not None:
            end = self.finished_at if self.finished_at is not None else time.time()
            elapsed = round(max(0.0, end - self.started_at), 2)

        eta = None
        if (
            self.status == JobStatus.PROCESSING
            and self.processed_pages >= 2
            and self.total_pages > self.processed_pages
            and elapsed
            and elapsed > 0.5
        ):
            rate = self.processed_pages / elapsed
            if rate > 0:
                eta = round((self.total_pages - self.processed_pages) / rate, 1)

        output_size = None
        if self.output_path and self.output_path.exists():
            output_size = self.output_path.stat().st_size

        return {
            "job_id": self.job_id,
            "operation": self.operation,
            "status": self.status.value,
            "stage": self.stage,
            "progress_percent": self.progress_percent,
            "processed_pages": self.processed_pages,
            "total_pages": self.total_pages,
            "created_at": self.created_at,
            "elapsed_seconds": elapsed,
            "estimated_remaining_seconds": eta,
            "warnings": list(self.warnings),
            "error_code": self.error_code,
            "error_message": self.error_message,
            "cancelled": self.cancel_event.is_set(),
            "output": (
                {
                    "filename": self.output_filename,
                    "size_bytes": output_size,
                    "media_type": self.output_media_type,
                }
                if self.status == JobStatus.COMPLETED and self.output_filename
                else None
            ),
            "metadata": self.metadata,
        }


class JobManager:
    """Coordinates bounded background workers and job lifecycle."""

    def __init__(self, settings: Settings, file_manager: FileManager) -> None:
        self.settings = settings
        self.file_manager = file_manager
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self.executor = ThreadPoolExecutor(
            max_workers=settings.max_workers,
            thread_name_prefix="docmorph-worker",
        )

    def create_job(self, *, session_owner: str, operation: str) -> JobRecord:
        job_id = generate_secure_id("job_")
        work_dir = self.file_manager.create_scoped_dir(self.file_manager.jobs_dir, job_id)
        record = JobRecord(
            job_id=job_id,
            session_owner=session_owner,
            operation=operation,
            work_dir=work_dir,
        )
        with self._lock:
            self._jobs[job_id] = record
        return record

    def get_active_ids(self) -> set[str]:
        with self._lock:
            return {
                jid
                for jid, rec in self._jobs.items()
                if rec.status in ACTIVE_JOB_STATUSES or rec.status == JobStatus.COMPLETED
            }

    def cleanup_expired(self) -> int:
        now = time.time()
        removed = 0
        with self._lock:
            for jid, rec in list(self._jobs.items()):
                if rec.status in ACTIVE_JOB_STATUSES:
                    continue
                ref_time = rec.finished_at or rec.created_at
                if now - ref_time > self.settings.output_ttl_seconds:
                    rec.status = JobStatus.EXPIRED
                    self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, rec.work_dir)
                    self._jobs.pop(jid, None)
                    removed += 1
        return removed

    def shutdown(self) -> None:
        """Gracefully cancel worker pool without blocking indefinitely."""
        self.executor.shutdown(wait=False, cancel_futures=True)
