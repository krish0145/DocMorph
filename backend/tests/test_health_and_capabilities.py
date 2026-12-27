"""Phase 1 tests for health, capabilities, config limits, and security helpers."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.config import Settings
from app.core.exceptions import UnauthorizedAccessError, ValidationError
from app.core.file_manager import FileManager
from app.core.security import (
    ensure_within_directory,
    generate_secure_id,
    sanitize_filename,
    validate_file_extension,
    validate_file_signature,
    verify_session_owner,
)
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path):
    test_settings = Settings(
        env="test",
        temp_dir=str(tmp_path / "docmorph_runtime"),
        cors_origins="http://localhost:5173",
    )
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "DocMorph"
    assert data["version"] == "0.1.0"
    assert data["free_disk_bytes"] > 0
    assert "in-memory" in data["job_persistence"]


def test_capabilities_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/capabilities")
    assert response.status_code == 200
    data = response.json()
    assert data["license"] == "AGPL-3.0-or-later"
    assert data["limits"]["max_file_size_bytes"] == 500 * 1024 * 1024
    assert data["limits"]["max_combined_upload_bytes"] == 1024 * 1024 * 1024
    assert data["limits"]["max_pdf_pages"] == 2000
    assert data["limits"]["max_merge_files"] == 50
    assert data["limits"]["max_ocr_pages"] == 500
    assert data["limits"]["daily_usage_limit"] == "unlimited"

    tools = data["tools"]
    assert len(tools) == 12
    implemented_ids = {t["id"] for t in tools if t["implemented"]}
    assert implemented_ids == {
        "smart-replace",
        "extract-text",
        "remove-pages",
        "merge-pdf",
        "split-pdf",
        "live-preview",
        "convert-files",
    }
    pending_phase3 = [t for t in tools if t["phase"] == 3 and t["id"] != "convert-files"]
    assert all(not t["implemented"] and not t["available"] for t in pending_phase3)


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["health"] == "/api/v1/health"


def test_sanitize_filename_blocks_traversal_and_reserved_names() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename(r"C:\Windows\System32\evil.pdf") == "evil.pdf"
    assert sanitize_filename("CON.pdf") == "safe_CON.pdf"
    assert sanitize_filename("my report (final)!.pdf") == "my_report_final.pdf"
    assert sanitize_filename("") == "document"


def test_ensure_within_directory(tmp_path: Path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    safe_target = ensure_within_directory(base, base / "child.pdf")
    assert safe_target.parent == base.resolve()

    with pytest.raises(ValidationError):
        ensure_within_directory(base, base / ".." / "outside.pdf")


def test_validate_extension_and_signature(tmp_path: Path) -> None:
    assert validate_file_extension("sample.PDF") == ".pdf"
    with pytest.raises(ValidationError):
        validate_file_extension("malware.exe")

    fake_pdf = tmp_path / "fake.pdf"
    fake_pdf.write_bytes(b"not actually a pdf")
    with pytest.raises(ValidationError):
        validate_file_signature(fake_pdf, ".pdf")

    real_pdf = tmp_path / "real.pdf"
    real_pdf.write_bytes(b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n")
    validate_file_signature(real_pdf, ".pdf")

    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(ValidationError):
        validate_file_signature(empty, ".pdf")


def test_session_ownership_and_secure_id() -> None:
    token_a = generate_secure_id("job_")
    token_b = generate_secure_id("job_")
    assert token_a.startswith("job_")
    assert token_a != token_b
    verify_session_owner(token_a, token_a)
    with pytest.raises(UnauthorizedAccessError):
        verify_session_owner(token_a, token_b)


def test_file_manager_cleanup_respects_active_ids(tmp_path: Path) -> None:
    settings = Settings(temp_dir=str(tmp_path / "runtime"))
    fm = FileManager(settings)
    active_dir = fm.create_scoped_dir(fm.jobs_dir, "job_active")
    stale_dir = fm.create_scoped_dir(fm.jobs_dir, "job_stale")
    assert active_dir.exists() and stale_dir.exists()

    removed = fm.cleanup_stale(active_ids={"job_active"}, startup=True)
    assert removed == 1
    assert active_dir.exists()
    assert not stale_dir.exists()
