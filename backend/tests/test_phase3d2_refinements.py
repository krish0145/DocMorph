"""Phase 3D.2/3D.4 regression tests: DD/MM/YYYY date validation & Smart Replace API checks."""

from __future__ import annotations

import time
from pathlib import Path

import pymupdf
import pytest
from app.config import Settings
from app.core.exceptions import ValidationError
from app.main import create_app
from app.services.smart_date_replace import format_date_like, parse_replacement_date
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path):
    test_settings = Settings(
        env="test",
        temp_dir=str(tmp_path / "docmorph_runtime"),
        cors_origins="http://localhost:5173",
        max_workers=2,
    )
    app = create_app(test_settings)
    with TestClient(app) as c:
        yield c


def _upload_bytes(client: TestClient, filename: str, content: bytes) -> dict:
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": filename, "size_bytes": len(content), "total_chunks": 1},
    )
    assert init.status_code == 200, init.text
    upload_id = init.json()["upload_id"]
    client.put(f"/api/v1/uploads/{upload_id}/chunks/0", content=content).raise_for_status()
    done = client.post(f"/api/v1/uploads/{upload_id}/complete")
    assert done.status_code == 200, done.text
    return done.json()


def _wait_job(client: TestClient, job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/v1/jobs/{job_id}")
        res.raise_for_status()
        body = res.json()
        if body["status"] in {"completed", "failed", "cancelled"}:
            return body
        time.sleep(0.15)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_dmy_date_validation_and_leap_years() -> None:
    assert parse_replacement_date("29/02/2024").isoformat() == "2024-02-29"
    assert parse_replacement_date("25/12/2026").isoformat() == "2026-12-25"
    assert parse_replacement_date("2024-02-29").isoformat() == "2024-02-29"

    for bad in ("29/02/2025", "31/04/2026", "15/13/2026", "00/01/2026", "99/99/2026"):
        with pytest.raises(ValidationError):
            parse_replacement_date(bad)

    assert format_date_like("14/03/2025", "29/02/2024") == "29/02/2024"
    assert format_date_like("14-03-2025", "29/02/2024") == "29-02-2024"
    assert format_date_like("2025-03-14", "29/02/2024") == "2024-02-29"
    assert format_date_like("14 March 2025", "29/02/2024") == "29 February 2024"


def test_workspace_apply_accepts_dmy_new_date_and_preserves_format(client: TestClient) -> None:
    pdoc = pymupdf.open()
    page = pdoc.new_page()
    page.insert_text((72, 100), "Schedule Date: 15/06/2025", fontsize=12)
    pdf_bytes = pdoc.tobytes()
    pdoc.close()

    doc = _upload_bytes(client, "dates_dmy.pdf", pdf_bytes)
    apply_res = client.post(
        "/api/v1/smart-replace/workspace/apply",
        json={
            "document_id": doc["document_id"],
            "text_rules": [],
            "date_rules": [
                {"rule_id": "d1", "old_date": "15/06/2025", "new_date": "29/02/2024"}
            ],
            "excluded_match_ids": [],
            "page_numbers": None,
        },
    )
    assert apply_res.status_code in {200, 202}, apply_res.text
    job_id = apply_res.json()["job_id"]
    job = _wait_job(client, job_id)
    assert job["status"] == "completed", job
    out = client.get(f"/api/v1/jobs/{job_id}/download")
    assert out.status_code == 200
    out_doc = pymupdf.open(stream=out.content, filetype="pdf")
    try:
        text = out_doc[0].get_text()
        assert "29/02/2024" in text
        assert "15/06/2025" not in text
    finally:
        out_doc.close()


def test_standalone_ocr_and_extract_images_remain_available(client: TestClient) -> None:
    caps = client.get("/api/v1/capabilities").json()
    tess = caps["dependencies"]["external"]["tesseract"]
    assert tess["available"] is True
    assert {"eng", "hin", "guj"}.issubset(set(tess["languages"]))
    tools = caps["compatibility"]["tools"]
    assert len(tools) == 12
    assert "ocr-scanner" in tools
    assert "extract-images" in tools
    assert "extract-text" in tools
