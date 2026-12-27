"""Phase 3E final integration tests: Unicode TXT/MD->PDF, DOCX header XML, matrix & errors."""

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
from docx.enum.text import WD_ALIGN_PARAGRAPH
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


def _upload(client: TestClient, filename: str, data: bytes) -> dict:
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": filename, "size_bytes": len(data), "total_chunks": 1},
    )
    assert init.status_code == 200, init.text
    uid = init.json()["upload_id"]
    client.put(f"/api/v1/uploads/{uid}/chunks/0", content=data).raise_for_status()
    done = client.post(f"/api/v1/uploads/{uid}/complete")
    assert done.status_code == 200, done.text
    return done.json()


def _wait(client: TestClient, job_id: str, timeout: float = 90.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/v1/jobs/{job_id}").json()
        if body["status"] in {"completed", "failed", "cancelled", "expired"}:
            return body
        time.sleep(0.15)
    raise AssertionError(f"Job {job_id} timed out")


def test_unicode_txt_to_pdf_renders_hindi_and_gujarati_without_question_marks(
    client: TestClient,
) -> None:
    sample = "English: Hello DocMorph\nHindi: नमस्ते दुनिया\nGujarati: નમસ્તે દુનિયા\n"
    doc = _upload(client, "unicode_notes.txt", sample.encode("utf-8"))

    job = client.post(
        "/api/v1/convert",
        json={"document_ids": [doc["document_id"]], "target_format": "pdf"},
    ).json()
    done = _wait(client, job["job_id"])
    assert done["status"] == "completed", done
    assert done["metadata"]["render_engine"] == "libreoffice_unicode"

    pdf_bytes = client.get(f"/api/v1/jobs/{job['job_id']}/download").content
    pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        extracted = "\n".join(pg.get_text("text") for pg in pdf)
        assert "Hello DocMorph" in extracted
        assert "?" not in extracted
        assert "नम" in extracted or "\u0928" in extracted
        assert "નમ" in extracted or "\u0aa8" in extracted
    finally:
        pdf.close()


def test_docx_smart_replace_preserves_header_alignment_xml(client: TestClient) -> None:
    wdoc = DocxDocument()
    hp = wdoc.sections[0].header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = hp.add_run("Author: Rahul Sharma")
    r.bold = True
    wdoc.add_paragraph("Body reference.")
    buf = io.BytesIO()
    wdoc.save(buf)

    doc = _upload(client, "aligned_header.docx", buf.getvalue())
    job = client.post(
        "/api/v1/smart-replace/workspace/apply",
        json={
            "document_id": doc["document_id"],
            "text_rules": [
                {"rule_id": "r1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}
            ],
        },
    ).json()
    done = _wait(client, job["job_id"])
    assert done["status"] == "completed", done
    out_bytes = client.get(f"/api/v1/jobs/{job['job_id']}/download").content

    with zipfile.ZipFile(io.BytesIO(out_bytes)) as zf:
        hdr_xml = "\n".join(
            zf.read(n).decode("utf-8", errors="ignore")
            for n in zf.namelist()
            if "header" in n.lower() and n.endswith(".xml")
        )
    assert "Aarav Patel" in hdr_xml
    assert "Rahul Sharma" not in hdr_xml
    assert 'w:val="right"' in hdr_xml
    assert "<w:b/>" in hdr_xml or "<w:b " in hdr_xml


def test_compatibility_matrix_parity_across_all_12_tools(client: TestClient) -> None:
    caps = client.get("/api/v1/capabilities").json()
    tools = caps["compatibility"]["tools"]
    assert len(tools) == 12

    sr_inputs = {e["input"] for e in tools["smart-replace"]}
    assert sr_inputs == {".pdf", ".docx", ".doc"}

    et_inputs = {e["input"] for e in tools["extract-text"]}
    assert et_inputs == {".pdf", ".docx", ".doc", ".txt", ".md"}

    merge_inputs = {e["input"] for e in tools["merge-pdf"]}
    assert {".pdf", ".docx", ".doc", ".txt", ".md", ".tif", ".tiff"}.issubset(merge_inputs)

    conv_inputs = {e["input"] for e in tools["convert-files"]}
    assert {".tif", ".tiff"}.issubset(conv_inputs)


def test_invalid_inputs_corrupted_pdf_and_bad_page_range(client: TestClient) -> None:
    # Unsupported extension rejected at upload init
    bad_ext = client.post(
        "/api/v1/uploads/init",
        json={"filename": "payload.exe", "size_bytes": 128, "total_chunks": 1},
    )
    assert bad_ext.status_code == 400

    # Corrupted PDF bytes rejected cleanly
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": "corrupt.pdf", "size_bytes": 32, "total_chunks": 1},
    ).json()
    client.put(
        f"/api/v1/uploads/{init['upload_id']}/chunks/0", content=b"%PDF-1.4\nBROKEN!!"
    ).raise_for_status()
    comp = client.post(f"/api/v1/uploads/{init['upload_id']}/complete")
    assert comp.status_code in {400, 422}

    # Invalid page range on valid PDF fails job cleanly without crashing
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "Single page")
    valid = _upload(client, "one.pdf", pdf.tobytes())
    pdf.close()

    job = client.post(
        "/api/v1/remove-pages",
        json={"document_id": valid["document_id"], "page_range": "99"},
    ).json()
    done = _wait(client, job["job_id"])
    assert done["status"] == "failed"
    assert done["error_code"] in {"INVALID_PAGE_RANGE", "VALIDATION_ERROR"}


def test_multilingual_tesseract_packs_available(client: TestClient) -> None:
    caps = client.get("/api/v1/capabilities").json()
    tess = caps["dependencies"]["external"]["tesseract"]
    assert tess["available"] is True
    for lang in ("eng", "hin", "guj"):
        assert lang in tess["languages"]
