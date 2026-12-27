"""Chunked streaming upload manager with duplicate-chunk safety and validation."""

from __future__ import annotations

import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.config import Settings
from app.core.document_store import DocumentRecord, DocumentStore
from app.core.exceptions import NotFoundError, PayloadTooLargeError, ValidationError
from app.core.file_manager import FileManager
from app.core.security import (
    ensure_within_directory,
    generate_secure_id,
    sanitize_filename,
    validate_file_extension,
    validate_file_signature,
    verify_session_owner,
)

MEDIA_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".webp": "image/webp",
}


@dataclass
class UploadSession:
    """Tracks an active chunked upload stored strictly on disk inside an isolated dir."""

    upload_id: str
    session_owner: str
    filename: str
    extension: str
    content_type: str
    expected_size: int
    total_chunks: int
    work_dir: Path
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    chunk_sizes: dict[int, int] = field(default_factory=dict)
    cancelled: bool = False
    completed: bool = False

    @property
    def received_bytes(self) -> int:
        return sum(self.chunk_sizes.values())


class UploadManager:
    """Thread-safe registry for chunked uploads (does not persist across restarts)."""

    def __init__(self, settings: Settings, file_manager: FileManager) -> None:
        self.settings = settings
        self.file_manager = file_manager
        self._lock = threading.Lock()
        self._uploads: dict[str, UploadSession] = {}

    def create_session(
        self,
        *,
        session_owner: str,
        filename: str,
        expected_size: int,
        total_chunks: int,
        content_type: str = "",
    ) -> UploadSession:
        safe_name = sanitize_filename(filename)
        ext = validate_file_extension(safe_name)

        if expected_size <= 0:
            raise ValidationError("The uploaded file appears to be empty.", code="EMPTY_FILE")
        if expected_size > self.settings.max_file_size_bytes:
            limit_mb = self.settings.max_file_size_bytes // (1024 * 1024)
            raise PayloadTooLargeError(
                f"File exceeds the maximum single-file limit of {limit_mb} MB.",
            )
        if total_chunks <= 0 or total_chunks > 2000:
            raise ValidationError("Invalid chunk count.", code="INVALID_CHUNKS")

        self.file_manager.check_disk_space(expected_size)

        upload_id = generate_secure_id("upl_")
        work_dir = self.file_manager.create_scoped_dir(self.file_manager.uploads_dir, upload_id)
        resolved_type = MEDIA_TYPES.get(ext, content_type or "application/octet-stream")

        session = UploadSession(
            upload_id=upload_id,
            session_owner=session_owner,
            filename=safe_name,
            extension=ext,
            content_type=resolved_type,
            expected_size=expected_size,
            total_chunks=total_chunks,
            work_dir=work_dir,
        )
        with self._lock:
            self._uploads[upload_id] = session
        return session

    def get_session(self, upload_id: str, session_owner: str | None) -> UploadSession:
        with self._lock:
            session = self._uploads.get(upload_id)
        if not session or session.cancelled:
            raise NotFoundError(
                "Upload session not found or has expired.",
                code="UPLOAD_NOT_FOUND",
            )
        verify_session_owner(session.session_owner, session_owner)
        return session

    def write_chunk(
        self,
        *,
        upload_id: str,
        session_owner: str | None,
        index: int,
        data_bytes: bytes,
    ) -> dict[str, int | bool]:
        session = self.get_session(upload_id, session_owner)
        if session.completed:
            raise ValidationError("Upload session is already completed.", code="UPLOAD_COMPLETE")
        if index < 0 or index >= session.total_chunks:
            raise ValidationError("Chunk index is out of range.", code="INVALID_CHUNK_INDEX")
        if not data_bytes:
            raise ValidationError("Chunk payload is empty.", code="EMPTY_CHUNK")

        previous_size = session.chunk_sizes.get(index, 0)
        projected_total = session.received_bytes - previous_size + len(data_bytes)
        if (
            projected_total > session.expected_size
            or projected_total > self.settings.max_file_size_bytes
        ):
            raise PayloadTooLargeError("Uploaded bytes exceed the declared file size.")

        chunk_path = ensure_within_directory(
            session.work_dir, session.work_dir / f"{index:06d}.part"
        )
        temp_path = ensure_within_directory(
            session.work_dir, session.work_dir / f"{index:06d}.part.tmp"
        )
        temp_path.write_bytes(data_bytes)
        temp_path.replace(chunk_path)

        with self._lock:
            session.chunk_sizes[index] = len(data_bytes)
            session.updated_at = time.time()

        return {
            "chunk_index": index,
            "received_chunks": len(session.chunk_sizes),
            "total_chunks": session.total_chunks,
            "received_bytes": session.received_bytes,
            "duplicate_replaced": previous_size > 0,
        }

    def complete_upload(
        self,
        *,
        upload_id: str,
        session_owner: str | None,
        document_store: DocumentStore,
    ) -> DocumentRecord:
        session = self.get_session(upload_id, session_owner)
        missing = [i for i in range(session.total_chunks) if i not in session.chunk_sizes]
        if missing:
            raise ValidationError(
                f"Upload incomplete: {len(missing)} chunk(s) missing.",
                code="INCOMPLETE_UPLOAD",
            )
        if session.received_bytes != session.expected_size:
            raise ValidationError(
                "Uploaded byte count does not match declared file size.",
                code="SIZE_MISMATCH",
            )

        doc_dir_id = generate_secure_id("docdir_")
        doc_dir = self.file_manager.create_scoped_dir(self.file_manager.documents_dir, doc_dir_id)
        final_path = ensure_within_directory(doc_dir, doc_dir / f"source{session.extension}")

        try:
            with final_path.open("wb") as outfile:
                for idx in range(session.total_chunks):
                    part_path = ensure_within_directory(
                        session.work_dir, session.work_dir / f"{idx:06d}.part"
                    )
                    with part_path.open("rb") as infile:
                        shutil.copyfileobj(infile, outfile, length=1024 * 1024)

            validate_file_signature(final_path, session.extension)
            record = document_store.register(
                session_owner=session.session_owner,
                filename=session.filename,
                extension=session.extension,
                media_type=session.content_type,
                file_path=final_path,
                work_dir=doc_dir,
                size_bytes=final_path.stat().st_size,
            )
        except Exception:
            self.file_manager.safe_remove_dir(self.file_manager.documents_dir, doc_dir)
            raise
        finally:
            with self._lock:
                session.completed = True
                self._uploads.pop(upload_id, None)
            self.file_manager.safe_remove_dir(self.file_manager.uploads_dir, session.work_dir)

        return record

    def cancel_upload(self, upload_id: str, session_owner: str | None) -> None:
        session = self.get_session(upload_id, session_owner)
        with self._lock:
            session.cancelled = True
            self._uploads.pop(upload_id, None)
        self.file_manager.safe_remove_dir(self.file_manager.uploads_dir, session.work_dir)

    def get_active_ids(self) -> set[str]:
        with self._lock:
            return set(self._uploads.keys())

    def cleanup_expired(self) -> int:
        now = time.time()
        expired_ids: list[str] = []
        with self._lock:
            for uid, session in list(self._uploads.items()):
                if now - session.updated_at > self.settings.upload_ttl_seconds:
                    expired_ids.append(uid)
                    self._uploads.pop(uid, None)
                    self.file_manager.safe_remove_dir(
                        self.file_manager.uploads_dir,
                        session.work_dir,
                    )
        return len(expired_ids)
