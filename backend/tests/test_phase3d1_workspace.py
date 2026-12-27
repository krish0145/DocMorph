"""Phase 3D.1 tests: Unified Smart Replace Workspace, image discovery & safeguards."""

from __future__ import annotations

import hashlib
import io
import time
import zipfile
from pathlib import Path

import pymupdf
import pytest
from app.config import Settings
from app.main import create_app
from docx import Document as DocxDocument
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


def _upload(client: TestClient, filename: str, data: bytes) -> dict:
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": filename, "size_bytes": len(data), "total_chunks": 1},
    )
    assert init.status_code == 200, init.text
    uid = init.json()["upload_id"]
    client.put(f"/api/v1/uploads/{uid}/chunks/0", content=data).raise_for_status()
    return client.post(f"/api/v1/uploads/{uid}/complete").json()


def _wait(client: TestClient, job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/v1/jobs/{job_id}").json()
        if data["status"] in {"completed", "failed", "cancelled", "expired"}:
            return data
        time.sleep(0.15)
    raise AssertionError(f"Job {job_id} timed out")


def _make_text_png(text: str) -> bytes:
    im = Image.new("RGB", (680, 120), color="white")
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("arial.ttf", 38)
    except Exception:
        font = ImageFont.load_default()
    draw.text((24, 34), text, fill="black", font=font)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_unified_workspace_combined_pdf_text_dates_page_numbers(client: TestClient) -> None:
    pdf = pymupdf.open()
    for i in range(2):
        pg = pdf.new_page(width=595, height=842)
        pg.insert_text(
            (72, 100), f"Student: Rahul Sharma | Date: 25/12/2026 (p{i + 1})", fontsize=12
        )
    d = _upload(client, "combined.pdf", pdf.tobytes())
    pdf.close()

    # Conflict check: duplicate text + date rule for '25/12/2026'
    analysis = client.post(
        "/api/v1/smart-replace/workspace/analyze",
        json={
            "document_id": d["document_id"],
            "text_rules": [
                {"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"},
                {"rule_id": "t2", "find_text": "25/12/2026", "replace_text": "01/01/2027"},
            ],
            "date_rules": [{"rule_id": "d1", "old_date": "25/12/2026", "new_date": "2027-02-10"}],
            "page_numbers": {
                "enabled": True,
                "mode": "add",
                "fmt": "page_x_of_y",
                "start_number": 1,
                "position": "footer",
                "alignment": "center",
            },
        },
    ).json()
    assert len(analysis["conflicts"]) >= 1
    assert analysis["expected_output_format"] == ".pdf"

    # Apply combined non-conflicting Text + Date + Page Numbers in ONE job
    job = client.post(
        "/api/v1/smart-replace/workspace/apply",
        json={
            "document_id": d["document_id"],
            "text_rules": [
                {"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}
            ],
            "date_rules": [{"rule_id": "d1", "old_date": "25/12/2026", "new_date": "2027-02-10"}],
            "page_numbers": {
                "enabled": True,
                "mode": "add",
                "fmt": "page_x_of_y",
                "start_number": 1,
                "position": "footer",
                "alignment": "center",
            },
        },
    ).json()
    done = _wait(client, job["job_id"])
    assert done["status"] == "completed", done
    assert done["metadata"]["operations"]["text_and_dates_replaced"] >= 4
    assert done["metadata"]["operations"]["page_numbers_added"] == 2

    out = pymupdf.open(
        stream=client.get(f"/api/v1/jobs/{job['job_id']}/download").content,
        filetype="pdf",
    )
    try:
        p1 = out[0].get_text("text")
        assert "Aarav Patel" in p1
        assert "10/02/2027" in p1
        assert "Rahul Sharma" not in p1
        assert "Page 1 of 2" in p1
    finally:
        out.close()


def test_unified_workspace_docx_native_output_and_noop_preservation(client: TestClient) -> None:
    wdoc = DocxDocument()
    wdoc.sections[0].header.paragraphs[0].text = "Template: Rahul Sharma"
    wdoc.add_paragraph("Issued: 25/12/2026")
    buf = io.BytesIO()
    wdoc.save(buf)
    raw = buf.getvalue()
    d = _upload(client, "native.docx", raw)

    # Zero effective changes -> exact SHA-256 original preservation
    j_noop = client.post(
        "/api/v1/smart-replace/workspace/apply",
        json={
            "document_id": d["document_id"],
            "text_rules": [{"rule_id": "t1", "find_text": "NO_SUCH_TEXT", "replace_text": "X"}],
        },
    ).json()
    s_noop = _wait(client, j_noop["job_id"])
    assert s_noop["status"] == "completed"
    assert s_noop["metadata"]["no_changes"] is True
    out_noop = client.get(f"/api/v1/jobs/{j_noop['job_id']}/download").content
    assert hashlib.sha256(out_noop).digest() == hashlib.sha256(raw).digest()

    # Combined Text + Date + Native Word Page Numbers -> stays native .DOCX!
    j_ok = client.post(
        "/api/v1/smart-replace/workspace/apply",
        json={
            "document_id": d["document_id"],
            "text_rules": [
                {"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}
            ],
            "date_rules": [{"rule_id": "d1", "old_date": "25/12/2026", "new_date": "2027-03-01"}],
            "page_numbers": {
                "enabled": True,
                "mode": "add",
                "fmt": "numeric",
                "start_number": 1,
                "position": "footer",
                "alignment": "center",
            },
        },
    ).json()
    s_ok = _wait(client, j_ok["job_id"])
    assert s_ok["status"] == "completed", s_ok
    assert s_ok["metadata"]["output_format"] == ".docx"
    out_bytes = client.get(f"/api/v1/jobs/{j_ok['job_id']}/download").content
    with zipfile.ZipFile(io.BytesIO(out_bytes)) as zf:
        all_xml = "\n".join(
            zf.read(n).decode("utf-8", errors="ignore")
            for n in zf.namelist()
            if n.startswith("word/") and n.endswith(".xml")
        )
    assert "Aarav Patel" in all_xml
    assert "01/03/2027" in all_xml
    assert "PAGE" in all_xml


def test_document_image_discovery_shared_detection_and_sensitivity_block(
    client: TestClient,
) -> None:
    # 1. PDF with a shared template image on 2 pages
    template_png = _make_text_png("TEMPLATE 2026")
    pdf = pymupdf.open()
    for _ in range(2):
        pdf.new_page().insert_image(pymupdf.Rect(50, 50, 500, 140), stream=template_png)
    d_pdf = _upload(client, "shared.pdf", pdf.tobytes())
    pdf.close()

    disc = client.get(f"/api/v1/smart-replace/workspace/{d_pdf['document_id']}/images").json()
    assert disc["images_count"] == 1
    assert disc["images"][0]["is_shared"] is True
    assert disc["images"][0]["occurrences"] == 2
    img_key = disc["images"][0]["image_key"]

    # Preview stream works
    prev = client.get(f"/api/v1/smart-replace/workspace/{d_pdf['document_id']}/images/{img_key}")
    assert prev.status_code == 200
    assert prev.content.startswith(b"\x89PNG")

    # 2. High-risk identity document image MUST be blocked even with auth ack = True!
    id_png = _make_text_png("PASSPORT REPUBLIC OF TEST")
    d_id = _upload(client, "mock_id.png", id_png)
    det = client.post(
        "/api/v1/smart-replace/workspace/image-ocr/detect",
        json={"document_id": d_id["document_id"], "image_key": "standalone_0"},
    ).json()
    assert det["sensitivity"]["image_edit_blocked"] is True
    assert "identity_document" in det["sensitivity"]["flagged_categories"]

    r = det["regions"][0]
    j_blk = client.post(
        "/api/v1/smart-replace/workspace/apply",
        json={
            "document_id": d_id["document_id"],
            "image_edits": [
                {
                    "image_key": "standalone_0",
                    "edits": [{**{k: r[k] for k in ("x", "y", "w", "h")}, "replacement_text": "X"}],
                }
            ],
            "acknowledged_authorized_use": True,
        },
    ).json()
    s_blk = _wait(client, j_blk["job_id"])
    assert s_blk["status"] == "failed"
    assert s_blk["error_code"] == "HIGH_RISK_IMAGE_EDIT_BLOCKED"
