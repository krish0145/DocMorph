"""Phase 3D tests: OCR Scanner DOCX, Smart Date Replace, Page Numbers, Image OCR Edit."""

from __future__ import annotations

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


def _make_text_png(text: str = "Template 2026") -> bytes:
    im = Image.new("RGB", (600, 120), color="white")
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("arial.ttf", 40)
    except Exception:
        font = ImageFont.load_default()
    draw.text((24, 34), text, fill="black", font=font)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_ocr_scanner_accepts_docx_with_embedded_image(client: TestClient, tmp_path: Path) -> None:
    wdoc = DocxDocument()
    wdoc.add_paragraph("Header Note")
    img_path = tmp_path / "ocr_embed.png"
    img_path.write_bytes(_make_text_png("DocMorph 2026"))
    wdoc.add_picture(str(img_path))
    buf = io.BytesIO()
    wdoc.save(buf)

    d = _upload(client, "word_with_scan.docx", buf.getvalue())
    j = client.post(
        "/api/v1/ocr",
        json={"document_ids": [d["document_id"]], "language": "eng", "export_format": "txt"},
    ).json()
    res = _wait(client, j["job_id"])
    assert res["status"] == "completed", res
    assert "DocMorph" in res["metadata"]["preview_text"]

    # Also verify searchable PDF output from DOCX
    j_pdf = client.post(
        "/api/v1/ocr",
        json={"document_ids": [d["document_id"]], "language": "eng", "export_format": "pdf"},
    ).json()
    res_pdf = _wait(client, j_pdf["job_id"])
    assert res_pdf["status"] == "completed", res_pdf


def test_smart_date_replace_detection_ambiguity_and_format_preservation(client: TestClient) -> None:
    pdf = pymupdf.open()
    pg = pdf.new_page()
    pg.insert_text((72, 100), "Issued: 25/12/2026 | Ambig: 05/08/2026", fontsize=12)
    pg.insert_text((72, 130), "Textual: 12 December 2026 | ISO: 2026-12-25", fontsize=12)
    d = _upload(client, "dates.pdf", pdf.tobytes())
    pdf.close()

    det = client.post(
        "/api/v1/smart-replace/dates/analyze",
        json={"document_id": d["document_id"]},
    ).json()
    assert det["unique_dates_count"] >= 4
    ambig_flags = {item["date_text"]: item["ambiguous"] for item in det["dates"]}
    assert ambig_flags["05/08/2026"] is True
    assert ambig_flags["25/12/2026"] is False

    # Replace non-ambiguous dates -> format preserved
    j = client.post(
        "/api/v1/smart-replace/dates/apply",
        json={
            "document_id": d["document_id"],
            "replacements": [
                {"old_date": "25/12/2026", "new_date": "2027-01-15"},
                {"old_date": "12 December 2026", "new_date": "2027-01-15"},
            ],
        },
    ).json()
    done = _wait(client, j["job_id"])
    assert done["status"] == "completed", done
    out = pymupdf.open(
        stream=client.get(f"/api/v1/jobs/{j['job_id']}/download").content,
        filetype="pdf",
    )
    try:
        txt = out[0].get_text("text")
        assert "15/01/2027" in txt
        assert "15 January 2027" in txt
        assert "25/12/2026" not in txt
    finally:
        out.close()


def test_smart_page_numbers_pdf_and_docx_native_fields(client: TestClient) -> None:
    # PDF: body number 2400112001 MUST NOT be touched while footer number is added/replaced
    pdf = pymupdf.open()
    for i in range(2):
        pg = pdf.new_page(width=595, height=842)
        pg.insert_text((72, 400), f"Roll 240011200{i + 1}", fontsize=12)
        pg.insert_text((280, 822), str(i + 1), fontsize=10)
    d_pdf = _upload(client, "numbered.pdf", pdf.tobytes())
    pdf.close()

    j_pdf = client.post(
        "/api/v1/smart-replace/page-numbers",
        json={
            "document_id": d_pdf["document_id"],
            "mode": "replace",
            "fmt": "roman_upper",
            "start_number": 4,
            "position": "footer",
            "alignment": "center",
        },
    ).json()
    s_pdf = _wait(client, j_pdf["job_id"])
    assert s_pdf["status"] == "completed", s_pdf
    assert s_pdf["metadata"]["removed_count"] == 2
    assert s_pdf["metadata"]["added_count"] == 2
    out_pdf = pymupdf.open(
        stream=client.get(f"/api/v1/jobs/{j_pdf['job_id']}/download").content,
        filetype="pdf",
    )
    try:
        assert "2400112001" in out_pdf[0].get_text("text")
        assert "IV" in out_pdf[0].get_text("text")
        assert "V" in out_pdf[1].get_text("text")
    finally:
        out_pdf.close()

    # DOCX: native automatic PAGE / NUMPAGES XML fields
    wdoc = DocxDocument()
    wdoc.add_paragraph("Body paragraph")
    buf = io.BytesIO()
    wdoc.save(buf)
    d_docx = _upload(client, "word_num.docx", buf.getvalue())
    j_docx = client.post(
        "/api/v1/smart-replace/page-numbers",
        json={
            "document_id": d_docx["document_id"],
            "mode": "add",
            "fmt": "page_x_of_y",
            "start_number": 3,
            "position": "footer",
            "alignment": "right",
        },
    ).json()
    s_docx = _wait(client, j_docx["job_id"])
    assert s_docx["status"] == "completed", s_docx
    assert s_docx["metadata"]["native_word_fields"] is True
    docx_bytes = client.get(f"/api/v1/jobs/{j_docx['job_id']}/download").content
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        ftr_xml = "\n".join(
            zf.read(n).decode("utf-8", errors="ignore")
            for n in zf.namelist()
            if "footer" in n.lower()
        )
    assert "PAGE" in ftr_xml and "NUMPAGES" in ftr_xml


def test_authorized_image_ocr_edit_requires_ack_and_preserves_original(client: TestClient) -> None:
    raw = _make_text_png("Hello 2026")
    d = _upload(client, "template.png", raw)

    det = client.post(
        "/api/v1/smart-replace/image-ocr/detect",
        json={"document_id": d["document_id"], "language": "eng"},
    ).json()
    assert det["regions_count"] >= 1
    first = det["regions"][0]

    # Without authorization acknowledgment -> MUST fail!
    j_deny = client.post(
        "/api/v1/smart-replace/image-ocr/edit",
        json={
            "document_id": d["document_id"],
            "edits": [{**{k: first[k] for k in ("x", "y", "w", "h")}, "replacement_text": "Hi"}],
            "acknowledged_authorized_use": False,
        },
    ).json()
    s_deny = _wait(client, j_deny["job_id"])
    assert s_deny["status"] == "failed"
    assert s_deny["error_code"] == "AUTHORIZATION_REQUIRED"

    # With explicit authorization -> succeeds and outputs PNG copy
    j_ok = client.post(
        "/api/v1/smart-replace/image-ocr/edit",
        json={
            "document_id": d["document_id"],
            "edits": [{**{k: first[k] for k in ("x", "y", "w", "h")}, "replacement_text": "2027"}],
            "acknowledged_authorized_use": True,
        },
    ).json()
    s_ok = _wait(client, j_ok["job_id"])
    assert s_ok["status"] == "completed", s_ok
    assert s_ok["metadata"]["original_preserved"] is True
    out_bytes = client.get(f"/api/v1/jobs/{j_ok['job_id']}/download").content
    assert out_bytes.startswith(b"\x89PNG")
