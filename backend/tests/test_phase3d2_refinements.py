"""Phase 3D.2 regression tests: DD/MM/YYYY date validation & grouped OCR review regions."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pymupdf
import pytest
from app.config import Settings
from app.core.exceptions import ValidationError
from app.main import create_app
from app.services.smart_date_replace import format_date_like, parse_replacement_date
from app.services.smart_replace_workspace import _group_ocr_words_into_regions
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont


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


def _make_font(size: int = 26) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for path in (
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _make_synthetic_screenshot_png(lines: list[tuple[int, int, str]]) -> bytes:
    img = Image.new("RGB", (900, 320), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font_menu = _make_font(18)
    font_body = _make_font(28)
    draw.rectangle([0, 0, 900, 48], fill=(241, 245, 249))
    for x, y, txt in lines:
        draw.text((x, y), txt, fill=(15, 23, 42), font=font_menu if y < 48 else font_body)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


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


def test_group_ocr_words_groups_phrases_and_splits_wide_gaps() -> None:
    data = {
        "text": ["File", "Edit", "Template", "Name:", "Rahul", "Sharma"],
        "conf": [95, 94, 92, 90, 96, 95],
        "left": [20, 220, 40, 145, 225, 300],
        "top": [10, 10, 90, 90, 90, 90],
        "width": [35, 35, 95, 70, 65, 80],
        "height": [18, 18, 22, 22, 22, 22],
        "block_num": [1, 1, 2, 2, 2, 2],
        "par_num": [1, 1, 1, 1, 1, 1],
        "line_num": [1, 1, 1, 1, 1, 1],
    }
    regions, full_words = _group_ocr_words_into_regions(data, "img0")
    assert len(full_words) == 6
    texts = [r["text"] for r in regions]
    assert "File" in texts
    assert "Edit" in texts
    assert "Template Name: Rahul Sharma" in texts
    phrase = next(r for r in regions if r["text"] == "Template Name: Rahul Sharma")
    assert phrase["word_count"] == 4
    assert phrase["x"] == 40
    assert phrase["w"] == 340
    assert phrase["low_confidence"] is False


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


def test_ocr_detect_endpoint_returns_grouped_regions_on_synthetic_screenshot(
    client: TestClient,
) -> None:
    png_bytes = _make_synthetic_screenshot_png(
        [
            (20, 14, "File"),
            (180, 14, "Edit"),
            (340, 14, "View"),
            (500, 14, "Help"),
            (40, 120, "Template Name: Sample Placeholder"),
            (40, 200, "Event Date: 25/12/2026"),
        ]
    )
    doc = _upload_bytes(client, "mock_screenshot.png", png_bytes)
    res = client.post(
        "/api/v1/smart-replace/workspace/image-ocr/detect",
        json={"document_id": doc["document_id"], "image_key": "standalone_0"},
    )
    assert res.status_code == 200, res.text
    payload = res.json()
    assert payload["sensitivity"]["image_edit_blocked"] is False
    assert payload["raw_word_count"] >= payload["regions_count"]
    assert payload["regions_count"] > 0
    assert any("Template" in r["text"] and "Sample" in r["text"] for r in payload["regions"])


def test_ocr_detect_still_blocks_high_risk_document_with_grouping(client: TestClient) -> None:
    png_bytes = _make_synthetic_screenshot_png(
        [
            (40, 100, "Official Transcript"),
            (40, 170, "Controller of Examinations"),
        ]
    )
    doc = _upload_bytes(client, "transcript_mock.png", png_bytes)
    res = client.post(
        "/api/v1/smart-replace/workspace/image-ocr/detect",
        json={"document_id": doc["document_id"], "image_key": "standalone_0"},
    )
    assert res.status_code == 200, res.text
    payload = res.json()
    assert payload["sensitivity"]["image_edit_blocked"] is True
    assert "academic_credential" in payload["sensitivity"]["flagged_categories"]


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
            "image_edits": [],
            "acknowledged_authorized_use": False,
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
