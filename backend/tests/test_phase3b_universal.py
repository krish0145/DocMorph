"""Phase 3B tests: universal PDF, DOCX, DOC, TXT, MD, image support & conversion."""

from __future__ import annotations

import io
import time
import zipfile
from pathlib import Path

import pymupdf
import pytest
from app.config import Settings
from app.core.format_manager import convert_with_libreoffice
from app.main import create_app
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from PIL import Image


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
    put = client.put(f"/api/v1/uploads/{uid}/chunks/0", content=data)
    assert put.status_code == 200, put.text
    done = client.post(f"/api/v1/uploads/{uid}/complete")
    assert done.status_code == 200, done.text
    return done.json()


def _wait(client: TestClient, job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/v1/jobs/{job_id}")
        assert res.status_code == 200
        data = res.json()
        if data["status"] in {"completed", "failed", "cancelled", "expired"}:
            return data
        time.sleep(0.15)
    raise AssertionError(f"Job {job_id} timed out after {timeout}s")


def _make_docx(pages_text: list[str]) -> bytes:
    doc = DocxDocument()
    for i, text in enumerate(pages_text):
        if i > 0:
            doc.add_page_break()
        doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pdf(text: str, pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        p = doc.new_page()
        p.insert_text((72, 100), f"{text} page {i + 1}", fontsize=13)
    raw = doc.tobytes()
    doc.close()
    return raw


def _make_png(color: tuple[int, int, int] = (99, 102, 241)) -> bytes:
    im = Image.new("RGB", (200, 120), color=color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_capabilities_reports_libreoffice_and_tesseract_langs(client: TestClient) -> None:
    cap = client.get("/api/v1/capabilities").json()
    assert cap["dependencies"]["external"]["libreoffice"]["available"] is True
    assert cap["dependencies"]["external"]["tesseract"]["available"] is True
    langs = set(cap["dependencies"]["external"]["tesseract"]["languages"])
    assert {"eng", "hin", "guj"}.issubset(langs)


def test_docx_live_preview_and_remove_split_pdf_export(client: TestClient) -> None:
    doc = _upload(client, "two_page.docx", _make_docx(["Word Page One", "Word Page Two"]))
    did = doc["document_id"]

    # Word Live Preview converts to temp PDF via LibreOffice
    prev = client.get(f"/api/v1/documents/{did}/preview-pdf")
    assert prev.status_code == 200
    assert prev.headers["content-type"] == "application/pdf"
    assert prev.headers["x-docmorph-converted"] == "true"
    assert prev.headers["x-docmorph-page-count"] == "2"

    # Remove page 2 from DOCX -> explicit PDF export
    rem_job = client.post(
        "/api/v1/remove-pages",
        json={"document_id": did, "page_range": "2"},
    ).json()
    rem_done = _wait(client, rem_job["job_id"])
    assert rem_done["status"] == "completed", rem_done
    assert rem_done["metadata"]["converted_to_pdf"] is True
    assert rem_done["metadata"]["remaining_pages"] == 1

    # Split DOCX every page -> ZIP of 2 PDFs
    sp_job = client.post(
        "/api/v1/split",
        json={"document_id": did, "mode": "every_page"},
    ).json()
    sp_done = _wait(client, sp_job["job_id"])
    assert sp_done["status"] == "completed", sp_done
    assert sp_done["metadata"]["is_zip"] is True
    assert sp_done["metadata"]["output_files_count"] == 2


def test_mixed_format_merge_pdf_docx_png_txt(client: TestClient) -> None:
    d_pdf = _upload(client, "a.pdf", _make_pdf("PDF Doc", pages=1))
    d_docx = _upload(client, "b.docx", _make_docx(["Word Doc Merge"]))
    d_img = _upload(client, "c.png", _make_png())
    d_txt = _upload(client, "d.txt", b"Plain text note for mixed merge")

    job = client.post(
        "/api/v1/merge",
        json={
            "document_ids": [
                d_pdf["document_id"],
                d_docx["document_id"],
                d_img["document_id"],
                d_txt["document_id"],
            ],
            "preserve_bookmarks": True,
        },
    ).json()
    done = _wait(client, job["job_id"])
    assert done["status"] == "completed", done
    assert done["metadata"]["files_merged"] == 4
    assert done["metadata"]["converted_count"] == 3
    assert done["metadata"]["total_pages"] == 4


def test_universal_conversions(client: TestClient) -> None:
    # 1. PDF -> DOCX (pdf2docx)
    d_pdf = _upload(client, "src.pdf", _make_pdf("Convert PDF", pages=1))
    j1 = client.post(
        "/api/v1/convert",
        json={"document_ids": [d_pdf["document_id"]], "target_format": "docx"},
    ).json()
    s1 = _wait(client, j1["job_id"])
    assert s1["status"] == "completed", s1
    assert s1["output"]["filename"].endswith(".docx")

    # 2. PDF -> PNG (2 pages -> ZIP)
    d_pdf2 = _upload(client, "multi.pdf", _make_pdf("Render", pages=2))
    j2 = client.post(
        "/api/v1/convert",
        json={"document_ids": [d_pdf2["document_id"]], "target_format": "png", "dpi": 150},
    ).json()
    s2 = _wait(client, j2["job_id"])
    assert s2["status"] == "completed", s2
    assert s2["metadata"]["is_zip"] is True
    zbytes = client.get(f"/api/v1/jobs/{j2['job_id']}/download").content
    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        assert len(zf.namelist()) == 2

    # 3. Multiple images -> single PDF
    img1 = _upload(client, "i1.png", _make_png((99, 102, 241)))
    img2 = _upload(client, "i2.png", _make_png((34, 197, 94)))
    j3 = client.post(
        "/api/v1/convert",
        json={
            "document_ids": [img1["document_id"], img2["document_id"]],
            "target_format": "pdf",
            "page_size": "a4",
            "orientation": "landscape",
            "margin_mm": 12,
        },
    ).json()
    s3 = _wait(client, j3["job_id"])
    assert s3["status"] == "completed", s3
    assert s3["metadata"]["pages_output"] == 2

    # 4. DOCX -> PDF via LibreOffice
    d_docx = _upload(client, "w.docx", _make_docx(["Convert Word to PDF"]))
    j4 = client.post(
        "/api/v1/convert",
        json={"document_ids": [d_docx["document_id"]], "target_format": "pdf"},
    ).json()
    s4 = _wait(client, j4["job_id"])
    assert s4["status"] == "completed", s4

    # 5. MD -> PDF
    d_md = _upload(client, "notes.md", b"# Heading\n\nDocMorph Markdown to PDF test.")
    j5 = client.post(
        "/api/v1/convert",
        json={"document_ids": [d_md["document_id"]], "target_format": "pdf"},
    ).json()
    s5 = _wait(client, j5["job_id"])
    assert s5["status"] == "completed", s5


def test_legacy_doc_smart_replace_and_extract_text(client: TestClient, tmp_path: Path) -> None:
    # Generate a genuine OLE2 .doc fixture using LibreOffice
    src_docx = tmp_path / "legacy_src.docx"
    d = DocxDocument()
    d.add_paragraph("Legacy Student: Rahul Sharma Roll 2400112001")
    d.save(str(src_docx))
    doc_file = convert_with_libreoffice(src_docx, "doc", tmp_path / "out", Settings())
    doc_bytes = doc_file.read_bytes()
    assert doc_bytes.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")

    uploaded = _upload(client, "old_word.doc", doc_bytes)
    did = uploaded["document_id"]

    # Smart Replace on legacy .doc
    rules = [{"rule_id": "r1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}]
    analysis = client.post(
        "/api/v1/smart-replace/analyze",
        json={"document_id": did, "rules": rules},
    ).json()
    assert analysis["converted_from"] == ".doc"
    assert analysis["rule_counts"]["r1"] == 1

    sr_job = client.post(
        "/api/v1/smart-replace",
        json={"document_id": did, "rules": rules},
    ).json()
    sr_done = _wait(client, sr_job["job_id"])
    assert sr_done["status"] == "completed", sr_done
    assert sr_done["metadata"]["succeeded"] == 1

    # Extract Text on legacy .doc
    et_job = client.post(
        "/api/v1/extract-text",
        json={"document_id": did, "mode": "text_only", "export_format": "txt"},
    ).json()
    et_done = _wait(client, et_job["job_id"])
    assert et_done["status"] == "completed", et_done
    assert "Rahul Sharma" in et_done["metadata"]["preview_text"]
