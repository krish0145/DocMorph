"""Lightweight in-memory async job manager with bounded worker pool and cancellation.

Note: In-memory job records do not survive application restarts.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.exceptions import DocMorphError, NotFoundError, ServiceBusyError
from app.core.file_manager import FileManager
from app.core.security import generate_secure_id, verify_session_owner

logger = logging.getLogger("docmorph.jobs")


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


class JobCancelledException(Exception):
    """Raised internally inside worker tasks when cooperative cancellation triggers."""


class JobTimeoutException(Exception):
    """Raised internally when a job exceeds settings.job_timeout_seconds."""


@dataclass
class JobRecord:
    """State record for a single document-processing job."""

    job_id: str
    session_owner: str
    operation: str
    work_dir: Path
    source_filename: str = ""
    source_size_bytes: int = 0
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    timeout_seconds: float | None = None
    status: JobStatus = JobStatus.QUEUED
    progress_percent: float | None = None
    processed_pages: int = 0
    total_pages: int = 0
    stage: str = "Queued"
    warnings: list[str] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    recovery_hint: str | None = None
    output_path: Path | None = None
    output_filename: str | None = None
    output_media_type: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise JobCancelledException()
        if (
            self.timeout_seconds
            and self.started_at is not None
            and (time.time() - self.started_at) > self.timeout_seconds
        ):
            raise JobTimeoutException()

    def update_progress(
        self,
        *,
        status: JobStatus | None = None,
        stage: str | None = None,
        processed_pages: int | None = None,
        total_pages: int | None = None,
        progress_percent: float | None = None,
    ) -> None:
        if status is not None:
            self.status = status
        if stage is not None:
            self.stage = stage
        if processed_pages is not None:
            self.processed_pages = processed_pages
        if total_pages is not None:
            self.total_pages = total_pages
        if progress_percent is not None:
            self.progress_percent = round(max(0.0, min(100.0, progress_percent)), 1)
        elif self.total_pages > 0:
            pct = (self.processed_pages / self.total_pages) * 100.0
            self.progress_percent = round(max(0.0, min(100.0, pct)), 1)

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
            "source_filename": self.source_filename,
            "source_size_bytes": self.source_size_bytes,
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
            "recovery_hint": self.recovery_hint,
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
        self.heavy_job_semaphore = threading.Semaphore(max(1, settings.max_concurrent_heavy_jobs))

    def active_job_count(self) -> int:
        with self._lock:
            return sum(1 for rec in self._jobs.values() if rec.status in ACTIVE_JOB_STATUSES)

    def create_job(
        self,
        *,
        session_owner: str,
        operation: str,
        source_filename: str = "",
        source_size_bytes: int = 0,
        total_pages: int = 0,
    ) -> JobRecord:
        with self._lock:
            queued_or_active = sum(
                1 for rec in self._jobs.values() if rec.status in ACTIVE_JOB_STATUSES
            )
            if queued_or_active >= self.settings.max_queued_jobs:
                raise ServiceBusyError(
                    "The processing queue is currently full. Please retry shortly.",
                    recovery_hint="Wait for an active job to finish and try again.",
                )
            job_id = generate_secure_id("job_")
            work_dir = self.file_manager.create_scoped_dir(self.file_manager.jobs_dir, job_id)
            record = JobRecord(
                job_id=job_id,
                session_owner=session_owner,
                operation=operation,
                work_dir=work_dir,
                source_filename=source_filename,
                source_size_bytes=source_size_bytes,
                total_pages=total_pages,
                timeout_seconds=float(self.settings.job_timeout_seconds),
            )
            self._jobs[job_id] = record
        return record

    def submit_job(self, record: JobRecord, task_fn: Callable[[JobRecord], None]) -> JobRecord:
        """Dispatch CPU/IO-intensive job onto the bounded worker pool."""

        def _runner() -> None:
            record.started_at = time.time()
            # Every document-processing job shares heavy_job_semaphore so LibreOffice,
            # Tesseract, pdf2docx, and large PDF renders never overlap past the cloud cap.
            heavy_ops = {
                "ocr-scanner",
                "extract-text",
                "convert-files",
                "merge-pdf",
                "split-pdf",
                "remove-pages",
                "compress-pdf",
                "organize-pdf",
                "extract-images",
                "add-watermark",
                "smart-replace",
                "smart-date-replace",
                "smart-page-numbers",
                "smart-replace-workspace",
            }
            acquired_heavy = False
            try:
                if record.operation in heavy_ops:
                    wait_budget = min(
                        float(record.timeout_seconds or self.settings.job_timeout_seconds),
                        60.0,
                    )
                    acquired_heavy = self.heavy_job_semaphore.acquire(timeout=wait_budget)
                    if not acquired_heavy:
                        raise ServiceBusyError(
                            "Server is busy handling another heavy document operation.",
                            recovery_hint="Please wait a moment and try again.",
                        )
                record.check_cancelled()
                record.update_progress(status=JobStatus.PROCESSING, stage="Processing document")
                task_fn(record)
                record.check_cancelled()
                record.status = JobStatus.COMPLETED
                record.progress_percent = 100.0
                record.stage = "Completed"
                record.finished_at = time.time()
            except JobCancelledException:
                self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, record.work_dir)
                record.stage = "Cancelled"
                record.finished_at = time.time()
                record.status = JobStatus.CANCELLED
            except JobTimeoutException:
                self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, record.work_dir)
                record.stage = "Timed out"
                record.error_code = "PROCESSING_TIMEOUT"
                record.error_message = (
                    f"Processing exceeded the configured timeout "
                    f"({int(record.timeout_seconds or self.settings.job_timeout_seconds)}s)."
                )
                record.recovery_hint = (
                    "Try a smaller page range or raise DOCMORPH_JOB_TIMEOUT_SECONDS."
                )
                record.finished_at = time.time()
                record.status = JobStatus.FAILED
            except DocMorphError as exc:
                self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, record.work_dir)
                record.stage = "Failed"
                record.error_code = exc.code
                record.error_message = exc.message
                record.recovery_hint = exc.recovery_hint
                record.finished_at = time.time()
                record.status = JobStatus.FAILED
            except Exception:
                logger.error("Job %s failed with an unexpected internal error.", record.operation)
                self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, record.work_dir)
                record.stage = "Failed"
                record.error_code = "PROCESSING_ERROR"
                record.error_message = "Document processing failed unexpectedly."
                record.recovery_hint = "Verify the input file is valid and try again."
                record.finished_at = time.time()
                record.status = JobStatus.FAILED
            finally:
                if acquired_heavy:
                    self.heavy_job_semaphore.release()

        self.executor.submit(_runner)
        return record

    def get_job(self, job_id: str, session_owner: str | None) -> JobRecord:
        with self._lock:
            record = self._jobs.get(job_id)
        if not record:
            raise NotFoundError("Job not found or has expired.", code="JOB_NOT_FOUND")
        verify_session_owner(record.session_owner, session_owner)
        return record

    def cancel_job(self, job_id: str, session_owner: str | None) -> JobRecord:
        record = self.get_job(job_id, session_owner)
        record.cancel_event.set()
        if record.status == JobStatus.QUEUED:
            record.status = JobStatus.CANCELLED
            record.stage = "Cancelled"
            record.finished_at = time.time()
            self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, record.work_dir)
        return record

    def delete_job(self, job_id: str, session_owner: str | None) -> None:
        record = self.get_job(job_id, session_owner)
        record.cancel_event.set()
        with self._lock:
            self._jobs.pop(job_id, None)
        self.file_manager.safe_remove_dir(self.file_manager.jobs_dir, record.work_dir)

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
