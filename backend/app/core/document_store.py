"""In-memory registry for uploaded documents isolated by session."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document as DocxDocument

from app.config import Settings
from app.core.exceptions import NotFoundError, PayloadTooLargeError, ValidationError
from app.core.file_manager import FileManager
from app.core.security import (
    generate_secure_id,
    sanitize_filename,
    verify_session_owner,
)


@dataclass
class DocumentRecord:
    """Metadata for a validated uploaded document residing in an isolated temp dir."""

    document_id: str
    session_owner: str
    filename: str
    extension: str
    media_type: str
    file_path: Path
    work_dir: Path
    size_bytes: int
    page_count: int = 0
    is_encrypted: bool = False
    has_searchable_text: bool = True
    scanned_pages: list[int] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        """Return safe client metadata without filesystem paths."""
        return {
            "document_id": self.document_id,
            "filename": self.filename,
            "extension": self.extension,
            "media_type": self.media_type,
            "size_bytes": self.size_bytes,
            "page_count": self.page_count,
            "is_encrypted": self.is_encrypted,
            "has_searchable_text": self.has_searchable_text,
            "scanned_page_count": len(self.scanned_pages),
            "created_at": self.created_at,
            "metadata": self.metadata,
        }


def inspect_document(
    file_path: Path,
    extension: str,
    settings: Settings,
) -> tuple[int, bool, bool, list[int], dict[str, Any]]:
    """Inspect basic structure, page count, encryption, and scanned pages safely."""
    if extension == ".pdf":
        try:
            doc = pymupdf.open(str(file_path))
        except Exception as exc:
            raise ValidationError(
                "The PDF file appears corrupted or cannot be opened.",
                code="CORRUPTED_PDF",
                recovery_hint="Verify the PDF opens in a viewer and try uploading again.",
            ) from exc

        try:
            is_encrypted = bool(doc.is_encrypted)
            if is_encrypted:
                # Try empty password (some PDFs have owner permissions only)
                if not doc.authenticate(""):
                    return 0, True, False, [], {"requires_password": True}
                is_encrypted = False

            page_count = doc.page_count
            if page_count <= 0:
                raise ValidationError("The PDF contains no pages.", code="EMPTY_PDF")
            if page_count > settings.max_pdf_pages:
                raise PayloadTooLargeError(
                    f"PDF has {page_count} pages, exceeding the configured limit of "
                    f"{settings.max_pdf_pages} pages.",
                )

            # Sample scanned-page detection efficiently (scan all pages up to 120)
            scanned_pages: list[int] = []
            any_text = False
            sample_limit = min(page_count, 120)
            for idx in range(sample_limit):
                page = doc[idx]
                text = (page.get_text("text") or "").strip()
                if len(text) >= 15:
                    any_text = True
                else:
                    # Likely scanned or blank; check for embedded images
                    if page.get_images(full=False):
                        scanned_pages.append(idx + 1)

            meta: dict[str, Any] = {
                "scanned_sample_pages": sample_limit,
                "has_toc": bool(doc.get_toc()),
            }
            if page_count > 0:
                rect = doc[0].rect
                meta["first_page_width_pt"] = round(float(rect.width), 1)
                meta["first_page_height_pt"] = round(float(rect.height), 1)
            return page_count, False, any_text, scanned_pages, meta
        finally:
            doc.close()

    if extension == ".docx":
        try:
            docx = DocxDocument(str(file_path))
            para_count = len(docx.paragraphs)
            table_count = len(docx.tables)
            has_text = any(p.text.strip() for p in docx.paragraphs) or any(
                cell.text.strip() for t in docx.tables for row in t.rows for cell in row.cells
            )
            return (
                0,
                False,
                has_text,
                [],
                {
                    "paragraphs": para_count,
                    "tables": table_count,
                    "sections": len(docx.sections),
                },
            )
        except Exception as exc:
            raise ValidationError(
                "The DOCX file appears corrupted or invalid.",
                code="CORRUPTED_DOCX",
            ) from exc

    if extension == ".doc":
        return (
            0,
            False,
            False,
            [],
            {"requires_libreoffice": True, "legacy_word": True},
        )

    if extension in {".txt", ".md"}:
        return 1, False, True, [], {}

    return 1, False, False, [], {}


class DocumentStore:
    """Thread-safe in-memory document store backed by isolated temp folders."""

    def __init__(self, settings: Settings, file_manager: FileManager) -> None:
        self.settings = settings
        self.file_manager = file_manager
        self._lock = threading.Lock()
        self._docs: dict[str, DocumentRecord] = {}

    def register(
        self,
        *,
        session_owner: str,
        filename: str,
        extension: str,
        media_type: str,
        file_path: Path,
        work_dir: Path,
        size_bytes: int,
    ) -> DocumentRecord:
        page_count, is_encrypted, has_text, scanned, meta = inspect_document(
            file_path, extension, self.settings
        )
        doc_id = generate_secure_id("doc_")
        record = DocumentRecord(
            document_id=doc_id,
            session_owner=session_owner,
            filename=sanitize_filename(filename),
            extension=extension,
            media_type=media_type,
            file_path=file_path,
            work_dir=work_dir,
            size_bytes=size_bytes,
            page_count=page_count,
            is_encrypted=is_encrypted,
            has_searchable_text=has_text,
            scanned_pages=scanned,
            metadata=meta,
        )
        with self._lock:
            self._docs[doc_id] = record
        return record

    def get(self, document_id: str, session_owner: str | None) -> DocumentRecord:
        with self._lock:
            record = self._docs.get(document_id)
        if not record:
            raise NotFoundError(
                "Document not found or has expired.",
                code="DOCUMENT_NOT_FOUND",
            )
        verify_session_owner(record.session_owner, session_owner)
        if not record.file_path.exists():
            raise NotFoundError(
                "Document file is no longer available.",
                code="DOCUMENT_EXPIRED",
            )
        record.last_accessed = time.time()
        return record

    def delete(self, document_id: str, session_owner: str | None) -> None:
        record = self.get(document_id, session_owner)
        with self._lock:
            self._docs.pop(document_id, None)
        self.file_manager.safe_remove_dir(self.file_manager.documents_dir, record.work_dir)

    def get_active_ids(self) -> set[str]:
        with self._lock:
            return {rec.work_dir.name for rec in self._docs.values()}

    def get_active_document_ids(self) -> set[str]:
        with self._lock:
            return set(self._docs.keys())

    def count_for_session(self, session_owner: str) -> int:
        with self._lock:
            return sum(1 for rec in self._docs.values() if rec.session_owner == session_owner)

    def cleanup_expired(self) -> int:
        now = time.time()
        removed = 0
        with self._lock:
            for did, rec in list(self._docs.items()):
                if now - rec.last_accessed > self.settings.upload_ttl_seconds:
                    self._docs.pop(did, None)
                    self.file_manager.safe_remove_dir(self.file_manager.documents_dir, rec.work_dir)
                    removed += 1
        return removed
