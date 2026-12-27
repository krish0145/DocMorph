"""Phase 3A tests for centralized document format manager & legacy DOC/MD validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.config import Settings
from app.core.exceptions import ValidationError
from app.core.format_manager import (
    SUPPORTED_FORMATS,
    build_compatibility_matrix,
    detect_file_format,
)


def test_supported_formats_include_primary_and_secondary() -> None:
    for ext in (".pdf", ".docx", ".doc", ".txt", ".md", ".png", ".jpg", ".jpeg", ".webp", ".tiff"):
        assert ext in SUPPORTED_FORMATS


def test_detect_file_format_validates_doc_ole2_and_md(tmp_path: Path) -> None:
    valid_doc = tmp_path / "legacy.doc"
    valid_doc.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    spec = detect_file_format("legacy.doc", valid_doc)
    assert spec.ext == ".doc"
    assert spec.media_type == "application/msword"

    fake_doc = tmp_path / "fake.doc"
    fake_doc.write_bytes(b"not an ole2 file")
    with pytest.raises(ValidationError):
        detect_file_format("fake.doc", fake_doc)

    valid_md = tmp_path / "notes.md"
    valid_md.write_text("# DocMorph\nHello world\n", encoding="utf-8")
    md_spec = detect_file_format("notes.md", valid_md)
    assert md_spec.ext == ".md"

    with pytest.raises(ValidationError):
        detect_file_format("script.exe")


def test_compatibility_matrix_covers_all_12_tools() -> None:
    matrix = build_compatibility_matrix(Settings())
    assert len(matrix["tools"]) == 12
    assert len(matrix["formats"]) >= 10
    assert any(
        entry["input"] == ".doc" and entry["mode"] == "converted"
        for entry in matrix["tools"]["smart-replace"]
    )
    assert any(
        entry["input"] == ".docx" and entry["mode"] == "native"
        for entry in matrix["tools"]["smart-replace"]
    )
