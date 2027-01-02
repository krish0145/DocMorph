"""Security, file validation, path safety, and safe subprocess utilities."""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import signal
import subprocess
import unicodedata
import zipfile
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


def validate_docx_archive_safety(
    file_path: Path,
    *,
    max_entries: int = 5000,
    max_uncompressed_bytes: int = 512 * 1024 * 1024,
    max_ratio: int = 100,
) -> None:
    """Reject ZIP bombs, path-traversal members, and embedded VBA macros in DOCX files."""
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > max_entries:
                raise ValidationError(
                    "DOCX archive contains too many internal entries.",
                    code="UNSAFE_ARCHIVE",
                )
            total_uncompressed = 0
            for info in infos:
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    raise ValidationError(
                        "DOCX archive contains an unsafe path entry.",
                        code="UNSAFE_ARCHIVE",
                    )
                lower = name.lower()
                if lower.endswith(("vbaproject.bin", "vbadata.xml")):
                    raise ValidationError(
                        "Macro-enabled Word documents are not supported for security reasons.",
                        code="MACROS_BLOCKED",
                    )
                total_uncompressed += max(0, info.file_size)
                if total_uncompressed > max_uncompressed_bytes:
                    raise ValidationError(
                        "DOCX archive expands beyond safe uncompressed size limits.",
                        code="ZIP_BOMB_BLOCKED",
                    )
                if info.file_size >= 1024 * 1024:
                    compressed = max(1, info.compress_size)
                    if (info.file_size / compressed) > max_ratio:
                        raise ValidationError(
                            "DOCX archive exhibits suspicious compression ratio.",
                            code="ZIP_BOMB_BLOCKED",
                        )
    except zipfile.BadZipFile as exc:
        raise ValidationError(
            "The file is not a valid DOCX archive.",
            code="CORRUPTED_DOCX",
        ) from exc


_BLOCKED_TIFF_MODES = {"I", "I;32", "I;32S", "I;32L", "I;32B", "I;32N", "I;32BS", "I;32NS"}


def ensure_safe_pil_image(im: object) -> None:
    """Reject signed 32-bit integer images as defense-in-depth (CVE-2026-137940).

    Shared across upload validation and every untrusted Image.open decode site.
    """
    if getattr(im, "mode", None) in _BLOCKED_TIFF_MODES:
        raise ValidationError(
            "Signed 32-bit integer images are not supported for security reasons.",
            code="UNSAFE_TIFF_FORMAT",
            recovery_hint="Convert the image to standard 8-bit RGB, RGBA, or PNG.",
        )
    tags = getattr(im, "tag_v2", None)
    if tags is not None:
        bps = tags.get(258)  # BitsPerSample
        sfmt = tags.get(339)  # SampleFormat (2 = signed two's complement integer)
        bps_vals = bps if isinstance(bps, tuple) else (bps,)
        sfmt_vals = sfmt if isinstance(sfmt, tuple) else (sfmt,)
        has_32bit = any(isinstance(v, int) and v >= 32 for v in bps_vals)
        has_signed_int = any(v == 2 for v in sfmt_vals)
        if has_32bit and has_signed_int:
            raise ValidationError(
                "Signed 32-bit integer TIFF images are not supported for security reasons.",
                code="UNSAFE_TIFF_FORMAT",
                recovery_hint="Convert the TIFF to standard 8-bit RGB, RGBA, or PNG.",
            )


def validate_tiff_safety(file_path: Path, *, max_frames: int = 64) -> None:
    """Defense-in-depth guard rejecting signed 32-bit mode-I TIFFs (CVE-2026-137940).

    Inspects EVERY frame up to max_frames and rejects TIFFs exceeding max_frames
    so unchecked trailing frames cannot bypass validation.
    """
    from PIL import Image

    try:
        with Image.open(file_path) as im:
            n_frames = int(getattr(im, "n_frames", 1) or 1)
            if n_frames > max_frames:
                raise ValidationError(
                    f"Multi-page TIFF exceeds maximum supported frame count ({max_frames}).",
                    code="TOO_MANY_TIFF_FRAMES",
                    recovery_hint="Split the TIFF into smaller files or convert to PDF first.",
                )
            for idx in range(n_frames):
                if n_frames > 1:
                    im.seek(idx)
                ensure_safe_pil_image(im)
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(
            "The file is not a valid TIFF image.",
            code="CORRUPTED_TIFF",
        ) from exc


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
        validate_docx_archive_safety(file_path)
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
        validate_tiff_safety(file_path)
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
    """Execute an external binary safely with no shell interpolation and strict timeout.

    On POSIX (Linux/macOS), spawns in a new process group so timed-out commands
    (e.g., LibreOffice soffice -> soffice.bin) have their entire child tree killed.
    """
    cmd = list(args)
    cwd_str = str(cwd) if cwd else None

    if os.name == "nt":
        return subprocess.run(
            cmd,
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd_str,
        )

    proc = subprocess.Popen(
        cmd,
        shell=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=cwd_str,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            with contextlib.suppress(ProcessLookupError, OSError):
                proc.kill()
        stdout, stderr = proc.communicate()
        raise subprocess.TimeoutExpired(cmd, timeout, output=stdout, stderr=stderr) from None
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)
