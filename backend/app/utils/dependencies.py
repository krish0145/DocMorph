"""Runtime detection for Python libraries and optional external binaries."""

from __future__ import annotations

import importlib.metadata
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.config import Settings

_TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]
_LIBREOFFICE_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def _resolve_binary(override: str, names: list[str], candidates: list[str]) -> str | None:
    if override and Path(override).is_file():
        return str(Path(override).resolve())
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    for candidate in candidates:
        if os.name == "nt" and Path(candidate).is_file():
            return candidate
    return None


def _package_version(dist_name: str) -> str | None:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def get_user_tessdata_dir() -> str | None:
    """Return user-local DocMorph tessdata directory if it contains traineddata files."""
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            candidate = Path(local_app) / "DocMorph" / "tessdata"
            if candidate.is_dir() and any(candidate.glob("*.traineddata")):
                return str(candidate)
    return None


def _detect_tesseract_languages(tesseract_path: str) -> tuple[list[str], str | None]:
    tessdata_dir = get_user_tessdata_dir()
    args = [tesseract_path]
    if tessdata_dir:
        args.extend(["--tessdata-dir", tessdata_dir])
    args.append("--list-langs")
    try:
        result = subprocess.run(
            args,
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        langs: list[str] = []
        for line in output.splitlines():
            line = line.strip()
            if not line or line.lower().startswith("list of available"):
                continue
            if " " not in line and len(line) <= 20:
                langs.append(line)
        return sorted(set(langs)), tessdata_dir
    except Exception:
        return [], tessdata_dir


def detect_dependencies(settings: Settings) -> dict[str, Any]:
    """Detect installed core libraries and optional external tools."""
    tesseract_path = _resolve_binary(
        settings.tesseract_cmd,
        ["tesseract"],
        _TESSERACT_CANDIDATES,
    )
    libreoffice_path = _resolve_binary(
        settings.libreoffice_cmd,
        ["soffice", "libreoffice"],
        _LIBREOFFICE_CANDIDATES,
    )
    ghostscript_path = _resolve_binary(
        settings.ghostscript_cmd,
        ["gswin64c", "gswin32c", "gs"],
        [],
    )

    tesseract_langs, tessdata_dir = (
        _detect_tesseract_languages(tesseract_path) if tesseract_path else ([], None)
    )

    python_packages = {
        "pymupdf": _package_version("PyMuPDF"),
        "pypdf": _package_version("pypdf"),
        "pillow": _package_version("pillow"),
        "python_docx": _package_version("python-docx"),
        "reportlab": _package_version("reportlab"),
        "pytesseract": _package_version("pytesseract"),
        "pdf2docx": _package_version("pdf2docx"),
        "opencv_python_headless": _package_version("opencv-python-headless"),
        "numpy": _package_version("numpy"),
    }

    return {
        "python_packages": {
            name: {"available": ver is not None, "version": ver}
            for name, ver in python_packages.items()
        },
        "external": {
            "tesseract": {
                "available": tesseract_path is not None,
                "languages": tesseract_langs,
                "tessdata_dir_override": tessdata_dir is not None,
                "required_for": [
                    "OCR Scanner",
                    "Extract Text (Text + OCR mode)",
                    "Smart Replace (scanned PDF OCR inspection)",
                    "Convert Files (Scanned PDF to Searchable PDF)",
                ],
                "install_hint": (
                    "Windows: winget install UB-Mannheim.TesseractOCR | "
                    "macOS: brew install tesseract | "
                    "Linux: sudo apt install tesseract-ocr"
                ),
            },
            "libreoffice": {
                "available": libreoffice_path is not None,
                "required_for": ["Convert Files (DOCX to PDF)"],
                "install_hint": (
                    "Windows: winget install TheDocumentFoundation.LibreOffice | "
                    "macOS: brew install --cask libreoffice | "
                    "Linux: sudo apt install libreoffice"
                ),
            },
            "ghostscript": {
                "available": ghostscript_path is not None,
                "optional": True,
                "required_for": ["Compress PDF (optional advanced engine)"],
                "install_hint": (
                    "Windows: winget install ArtifexSoftware.Ghostscript | "
                    "macOS: brew install ghostscript | "
                    "Linux: sudo apt install ghostscript"
                ),
            },
        },
    }
