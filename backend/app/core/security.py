"""Security, file validation, path safety, and safe subprocess utilities."""

from __future__ import annotations

import re
import secrets
import subprocess
import unicodedata
from collections.abc import Sequence
from pathlib import Path

from app.core.exceptions import UnauthorizedAccessError, ValidationError

# Allowed upload extensions mapped to expected magic bytes / signature checks
ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".doc": {
        "application/msword",
        "application/x-msword",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".tif": {"image/tiff"},
    ".tiff": {"image/tiff"},
    ".webp": {"image/webp"},
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def generate_secure_id(prefix: str = "") -> str:
    """Return a URL-safe unguessable identifier."""
    token = secrets.token_urlsafe(24)
    return f"{prefix}{token}" if prefix else token


def sanitize_filename(filename: str, *, default_name: str = "document") -> str:
    """Strip directory traversal, control chars, and unsafe characters from filenames."""
    raw = unicodedata.normalize("NFKC", filename or "")
    # Drop any Windows or POSIX directory components
    raw = raw.replace("\\", "/").split("/")[-1].strip()
    raw = _SAFE_FILENAME_RE.sub("_", raw).strip("._ ")
    if not raw:
        raw = default_name

    stem, dot, ext = raw.rpartition(".")
    if not dot:
        stem, ext = raw, ""
    # Limit total filename length safely across OSes
    ext = ext[:16].lower()
    max_stem = 120 - (len(ext) + 1 if ext else 0)
    stem = stem[:max_stem].strip("._ ") or default_name
    if stem.upper() in _WINDOWS_RESERVED:
        stem = f"safe_{stem}"[:max_stem]
    return f"{stem}.{ext}" if ext else stem


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    """Prevent path traversal by asserting target resolves inside base_dir."""
    base_resolved = base_dir.resolve()
    target_resolved = target_path.resolve()
    if target_resolved == base_resolved or base_resolved not in target_resolved.parents:
        raise ValidationError(
            "Invalid file path.",
            code="PATH_TRAVERSAL_BLOCKED",
        )
    return target_resolved


def verify_session_owner(expected_session: str, actual_session: str | None) -> None:
    """Constant-time session ownership check for isolated documents and jobs."""
    if not actual_session or not secrets.compare_digest(expected_session, actual_session):
        raise UnauthorizedAccessError()


def validate_file_extension(filename: str, allowed: set[str] | None = None) -> str:
    """Validate and return normalized lowercase file extension."""
    ext = Path(filename).suffix.lower()
    allowed_set = allowed if allowed is not None else set(ALLOWED_EXTENSIONS.keys())
    if ext not in allowed_set:
        supported = ", ".join(sorted(allowed_set))
        raise ValidationError(
            f"Unsupported file type '{ext or 'unknown'}'.",
            code="UNSUPPORTED_FILE_TYPE",
            recovery_hint=f"Supported formats: {supported}",
        )
    return ext


def validate_file_signature(file_path: Path, expected_ext: str) -> None:
    """Inspect magic bytes so spoofed extensions are rejected."""
    with file_path.open("rb") as handle:
        header = handle.read(32)

    if not header:
        raise ValidationError("The uploaded file is empty.", code="EMPTY_FILE")

    if expected_ext == ".pdf":
        # PDF header typically starts at byte 0 (allow slight leading whitespace/BOM)
        if b"%PDF-" not in header[:1024]:
            raise ValidationError(
                "The file does not appear to be a valid PDF document.",
                code="INVALID_SIGNATURE",
            )
    elif expected_ext == ".docx":
        if not header.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
            raise ValidationError(
                "The file does not appear to be a valid DOCX archive.",
                code="INVALID_SIGNATURE",
            )
    elif expected_ext == ".doc":
        if not header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise ValidationError(
                "The file does not appear to be a valid legacy DOC (OLE2) document.",
                code="INVALID_SIGNATURE",
            )
    elif expected_ext == ".png":
        if not header.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationError("Invalid PNG image signature.", code="INVALID_SIGNATURE")
    elif expected_ext in {".jpg", ".jpeg"}:
        if not header.startswith(b"\xff\xd8\xff"):
            raise ValidationError("Invalid JPEG image signature.", code="INVALID_SIGNATURE")
    elif expected_ext in {".tif", ".tiff"}:
        if not header.startswith((b"II*\x00", b"MM\x00*")):
            raise ValidationError("Invalid TIFF image signature.", code="INVALID_SIGNATURE")
    elif expected_ext == ".webp":
        if not (header.startswith(b"RIFF") and header[8:12] == b"WEBP"):
            raise ValidationError("Invalid WEBP image signature.", code="INVALID_SIGNATURE")
    elif expected_ext in {".txt", ".md"} and b"\x00" in header:
        raise ValidationError(
            "Binary content detected in a text/Markdown file.",
            code="INVALID_SIGNATURE",
        )


def run_safe_subprocess(
    args: Sequence[str],
    *,
    timeout: int = 120,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute an external binary safely with no shell interpolation and strict timeout."""
    return subprocess.run(
        list(args),
        shell=False,
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(cwd) if cwd else None,
    )
