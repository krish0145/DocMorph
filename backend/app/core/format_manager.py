"""Centralized universal document format manager shared across all 12 tools.

Single source of truth for:
- Supported format definitions, MIME types, and magic-byte classification
- Per-tool input/output compatibility with processing mode ('native' vs 'converted')
- Runtime dependency gating (LibreOffice, Tesseract, pdf2docx, Ghostscript)
- Safe isolated LibreOffice headless conversion helper (shell=False, temp profile, timeout)
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.config import Settings
from app.core.exceptions import DependencyMissingError, ValidationError
from app.core.security import run_safe_subprocess, validate_file_signature
from app.utils.dependencies import detect_dependencies

ProcessingMode = Literal["native", "converted", "unsupported"]


@dataclass(frozen=True)
class FormatSpec:
    ext: str
    label: str
    media_type: str
    category: Literal["document", "text", "image"]


SUPPORTED_FORMATS: dict[str, FormatSpec] = {
    ".pdf": FormatSpec(".pdf", "PDF", "application/pdf", "document"),
    ".docx": FormatSpec(
        ".docx",
        "DOCX",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "document",
    ),
    ".doc": FormatSpec(".doc", "DOC (Legacy)", "application/msword", "document"),
    ".txt": FormatSpec(".txt", "TXT", "text/plain; charset=utf-8", "text"),
    ".md": FormatSpec(".md", "Markdown", "text/markdown; charset=utf-8", "text"),
    ".png": FormatSpec(".png", "PNG", "image/png", "image"),
    ".jpg": FormatSpec(".jpg", "JPG", "image/jpeg", "image"),
    ".jpeg": FormatSpec(".jpeg", "JPEG", "image/jpeg", "image"),
    ".webp": FormatSpec(".webp", "WEBP", "image/webp", "image"),
    ".tif": FormatSpec(".tif", "TIF", "image/tiff", "image"),
    ".tiff": FormatSpec(".tiff", "TIFF", "image/tiff", "image"),
}


@dataclass(frozen=True)
class ToolFormatRule:
    input_ext: str
    mode: ProcessingMode
    outputs: tuple[str, ...]
    requires: tuple[str, ...] = ()
    note: str = ""


# Declarative tool-by-tool compatibility rules (verified status tracked in capabilities API)
TOOL_FORMAT_RULES: dict[str, tuple[ToolFormatRule, ...]] = {
    "smart-replace": (
        ToolFormatRule(
            ".pdf",
            "native",
            (".pdf",),
            note="Unified workspace: true redaction, dates, page numbers & image OCR.",
        ),
        ToolFormatRule(
            ".docx",
            "native",
            (".docx",),
            note="Unified workspace: OOXML XML, dates, native PAGE fields & embedded image OCR.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".docx",),
            requires=("libreoffice",),
            note="Converted via LibreOffice to native editable .DOCX before editing.",
        ),
        ToolFormatRule(
            ".png",
            "native",
            (".png",),
            requires=("tesseract",),
            note="Authorized OCR-assisted image text editing only.",
        ),
        ToolFormatRule(
            ".jpg",
            "native",
            (".png",),
            requires=("tesseract",),
            note="Authorized OCR-assisted image text editing only.",
        ),
        ToolFormatRule(
            ".jpeg",
            "native",
            (".png",),
            requires=("tesseract",),
            note="Authorized OCR-assisted image text editing only.",
        ),
        ToolFormatRule(
            ".webp",
            "native",
            (".png",),
            requires=("tesseract",),
            note="Authorized OCR-assisted image text editing only.",
        ),
    ),
    "extract-text": (
        ToolFormatRule(".pdf", "native", (".txt", ".md", ".docx", ".zip")),
        ToolFormatRule(".docx", "native", (".txt", ".md", ".docx")),
        ToolFormatRule(".txt", "native", (".txt", ".md", ".docx")),
        ToolFormatRule(".md", "native", (".txt", ".md", ".docx")),
        ToolFormatRule(
            ".doc",
            "converted",
            (".txt", ".md", ".docx"),
            requires=("libreoffice",),
            note="Converted via LibreOffice before extraction.",
        ),
        ToolFormatRule(
            ".png",
            "converted",
            (".txt", ".docx"),
            requires=("tesseract",),
            note="OCR extraction via Tesseract.",
        ),
        ToolFormatRule(
            ".jpg",
            "converted",
            (".txt", ".docx"),
            requires=("tesseract",),
            note="OCR extraction via Tesseract.",
        ),
        ToolFormatRule(
            ".jpeg",
            "converted",
            (".txt", ".docx"),
            requires=("tesseract",),
            note="OCR extraction via Tesseract.",
        ),
        ToolFormatRule(
            ".webp",
            "converted",
            (".txt", ".docx"),
            requires=("tesseract",),
            note="OCR extraction via Tesseract.",
        ),
        ToolFormatRule(
            ".tiff",
            "converted",
            (".txt", ".docx"),
            requires=("tesseract",),
            note="OCR extraction via Tesseract.",
        ),
    ),
    "ocr-scanner": (
        ToolFormatRule(".pdf", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(
            ".docx",
            "converted",
            (".txt", ".docx", ".pdf"),
            requires=("libreoffice", "tesseract"),
            note="Rendered via LibreOffice before OCR; original DOCX is preserved.",
        ),
        ToolFormatRule(".png", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(".jpg", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(".jpeg", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(".webp", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(".tif", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(".tiff", "converted", (".txt", ".docx", ".pdf"), requires=("tesseract",)),
        ToolFormatRule(
            ".doc",
            "converted",
            (".txt", ".docx", ".pdf"),
            requires=("libreoffice", "tesseract"),
        ),
    ),
    "remove-pages": (
        ToolFormatRule(".pdf", "native", (".pdf",)),
        ToolFormatRule(
            ".docx",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
            note="Dynamic Word pagination rendered via LibreOffice; exports explicit PDF.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
            note="Rendered via LibreOffice; exports explicit PDF.",
        ),
    ),
    "merge-pdf": (
        ToolFormatRule(".pdf", "native", (".pdf",)),
        ToolFormatRule(
            ".docx",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
            note="Converted to PDF via LibreOffice for mixed-format merge.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
            note="Converted to PDF via LibreOffice for mixed-format merge.",
        ),
        ToolFormatRule(".txt", "converted", (".pdf",), note="Rendered to PDF."),
        ToolFormatRule(".md", "converted", (".pdf",), note="Rendered to PDF."),
        ToolFormatRule(".png", "converted", (".pdf",)),
        ToolFormatRule(".jpg", "converted", (".pdf",)),
        ToolFormatRule(".jpeg", "converted", (".pdf",)),
        ToolFormatRule(".webp", "converted", (".pdf",)),
        ToolFormatRule(".tiff", "converted", (".pdf",)),
    ),
    "split-pdf": (
        ToolFormatRule(".pdf", "native", (".pdf", ".zip")),
        ToolFormatRule(
            ".docx",
            "converted",
            (".pdf", ".zip"),
            requires=("libreoffice",),
            note="Rendered via LibreOffice before page splitting.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".pdf", ".zip"),
            requires=("libreoffice",),
            note="Rendered via LibreOffice before page splitting.",
        ),
    ),
    "convert-files": (
        ToolFormatRule(
            ".pdf",
            "native",
            (".txt", ".png", ".jpg", ".docx", ".zip"),
            requires=(),
            note="PDF->DOCX uses pdf2docx; searchable PDF requires Tesseract.",
        ),
        ToolFormatRule(
            ".docx",
            "converted",
            (".pdf", ".txt", ".md"),
            requires=("libreoffice",),
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".pdf", ".docx", ".txt"),
            requires=("libreoffice",),
        ),
        ToolFormatRule(".txt", "native", (".pdf", ".md", ".docx")),
        ToolFormatRule(".md", "native", (".pdf", ".txt", ".docx")),
        ToolFormatRule(".png", "native", (".pdf", ".jpg", ".webp")),
        ToolFormatRule(".jpg", "native", (".pdf", ".png", ".webp")),
        ToolFormatRule(".jpeg", "native", (".pdf", ".png", ".webp")),
        ToolFormatRule(".webp", "native", (".pdf", ".png", ".jpg")),
        ToolFormatRule(".tiff", "native", (".pdf", ".png", ".jpg")),
    ),
    "compress-pdf": (
        ToolFormatRule(".pdf", "native", (".pdf",)),
        ToolFormatRule(
            ".docx",
            "native",
            (".docx",),
            note="Recompresses embedded images inside OOXML ZIP safely.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".docx", ".pdf"),
            requires=("libreoffice",),
        ),
        ToolFormatRule(".png", "native", (".png", ".jpg", ".webp")),
        ToolFormatRule(".jpg", "native", (".jpg", ".webp")),
        ToolFormatRule(".jpeg", "native", (".jpg", ".webp")),
        ToolFormatRule(".webp", "native", (".webp",)),
    ),
    "organize-pdf": (
        ToolFormatRule(".pdf", "native", (".pdf",)),
        ToolFormatRule(
            ".docx",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
        ),
    ),
    "extract-images": (
        ToolFormatRule(".pdf", "native", (".png", ".jpg", ".zip")),
        ToolFormatRule(".docx", "native", (".png", ".jpg", ".zip")),
        ToolFormatRule(
            ".doc",
            "converted",
            (".png", ".jpg", ".zip"),
            requires=("libreoffice",),
        ),
    ),
    "add-watermark": (
        ToolFormatRule(".pdf", "native", (".pdf",)),
        ToolFormatRule(
            ".docx",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
            note="Rendered via LibreOffice for consistent watermark placement.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (".pdf",),
            requires=("libreoffice",),
        ),
    ),
    "live-preview": (
        ToolFormatRule(".pdf", "native", ()),
        ToolFormatRule(
            ".docx",
            "converted",
            (),
            requires=("libreoffice",),
            note="Temporary PDF via LibreOffice; minor layout differences vs MS Word possible.",
        ),
        ToolFormatRule(
            ".doc",
            "converted",
            (),
            requires=("libreoffice",),
            note="Temporary PDF via LibreOffice; minor layout differences vs MS Word possible.",
        ),
        ToolFormatRule(".png", "native", ()),
        ToolFormatRule(".jpg", "native", ()),
        ToolFormatRule(".jpeg", "native", ()),
        ToolFormatRule(".webp", "native", ()),
        ToolFormatRule(".txt", "native", ()),
        ToolFormatRule(".md", "native", ()),
    ),
}


def detect_file_format(filename: str, file_path: Path | None = None) -> FormatSpec:
    """Resolve and optionally magic-byte verify a file against SUPPORTED_FORMATS."""
    ext = Path(filename).suffix.lower()
    spec = SUPPORTED_FORMATS.get(ext)
    if spec is None:
        supported = ", ".join(sorted(SUPPORTED_FORMATS.keys()))
        raise ValidationError(
            f"Unsupported file format '{ext or 'unknown'}'.",
            code="UNSUPPORTED_FILE_TYPE",
            recovery_hint=f"Supported formats: {supported}",
        )
    if file_path is not None:
        validate_file_signature(file_path, ext)
    return spec


def _dep_is_available(dep_name: str, deps: dict[str, Any]) -> bool:
    if dep_name in deps.get("external", {}):
        return bool(deps["external"][dep_name]["available"])
    if dep_name in deps.get("python_packages", {}):
        return bool(deps["python_packages"][dep_name]["available"])
    return False


def build_compatibility_matrix(settings: Settings) -> dict[str, Any]:
    """Return dependency-aware tool-by-tool input/output compatibility metadata."""
    deps = detect_dependencies(settings)
    matrix: dict[str, list[dict[str, Any]]] = {}

    for tool_id, rules in TOOL_FORMAT_RULES.items():
        entries: list[dict[str, Any]] = []
        for rule in rules:
            missing = [d for d in rule.requires if not _dep_is_available(d, deps)]
            entries.append(
                {
                    "input": rule.input_ext,
                    "mode": rule.mode,
                    "outputs": list(rule.outputs),
                    "requires": list(rule.requires),
                    "missing_dependencies": missing,
                    "available": len(missing) == 0 and rule.mode != "unsupported",
                    "note": rule.note,
                }
            )
        matrix[tool_id] = entries
    return {
        "formats": [
            {
                "ext": s.ext,
                "label": s.label,
                "media_type": s.media_type,
                "category": s.category,
            }
            for s in SUPPORTED_FORMATS.values()
        ],
        "tools": matrix,
    }


def resolve_libreoffice_binary(settings: Settings) -> str:
    """Locate soffice/libreoffice executable or raise DependencyMissingError."""
    candidates = [
        settings.libreoffice_cmd,
        shutil.which("soffice") or "",
        shutil.which("libreoffice") or "",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return str(Path(path).resolve())
    raise DependencyMissingError(
        "LibreOffice",
        (
            "Install LibreOffice (winget install TheDocumentFoundation.LibreOffice) "
            "to enable Word/DOC conversions."
        ),
    )


def convert_with_libreoffice(
    source_path: Path,
    target_format: Literal["pdf", "docx", "doc", "txt"],
    output_dir: Path,
    settings: Settings,
    *,
    timeout_seconds: int = 120,
) -> Path:
    """Run headless LibreOffice inside an isolated temporary profile safely."""
    soffice = resolve_libreoffice_binary(settings)
    output_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = Path(tempfile.mkdtemp(prefix="docmorph_lo_profile_"))
    try:
        profile_uri = profile_dir.resolve().as_uri()
        args = [
            soffice,
            f"-env:UserInstallation={profile_uri}",
            "--headless",
            "--nologo",
            "--nodefault",
            "--norestore",
            "--convert-to",
            target_format,
            "--outdir",
            str(output_dir.resolve()),
            str(source_path.resolve()),
        ]
        result = run_safe_subprocess(args, timeout=timeout_seconds)
        expected = output_dir / f"{source_path.stem}.{target_format}"
        if result.returncode != 0 or not expected.exists():
            raise ValidationError(
                f"LibreOffice conversion to {target_format.upper()} failed.",
                code="CONVERSION_FAILED",
                recovery_hint="Verify the input document is valid and not password-protected.",
            )
        return expected
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)
