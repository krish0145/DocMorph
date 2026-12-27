"""In-memory chunked upload registry (foundation for Phase 2/4 streaming uploads)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.config import Settings
from app.core.file_manager import FileManager
from app.core.security import generate_secure_id, sanitize_filename


@dataclass
class UploadSession:
    """Tracks an active chunked upload stored on disk inside an isolated directory."""

    upload_id: str
    session_owner: str
    filename: str
    expected_size: int
    total_chunks: int
    work_dir: Path
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    received_chunks: set[int] = field(default_factory=set)
    received_bytes: int = 0
    cancelled: bool = False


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
    ) -> UploadSession:
        upload_id = generate_secure_id("upl_")
        safe_name = sanitize_filename(filename)
        work_dir = self.file_manager.create_scoped_dir(self.file_manager.uploads_dir, upload_id)
        session = UploadSession(
            upload_id=upload_id,
            session_owner=session_owner,
            filename=safe_name,
            expected_size=expected_size,
            total_chunks=total_chunks,
            work_dir=work_dir,
        )
        with self._lock:
            self._uploads[upload_id] = session
        return session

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
