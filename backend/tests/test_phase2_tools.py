"""Comprehensive Phase 2 automated & E2E tests using synthetic PDF/DOCX fixtures."""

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


def _make_sample_pdf(
    pages: list[str],
    *,
    with_image: bool = False,
    rotated_text: bool = False,
    blank_page_idx: int | None = None,
) -> bytes:
    doc = pymupdf.open()
    for i, text in enumerate(pages):
        page = doc.new_page(width=595, height=842)
        if blank_page_idx == i:
            continue
        if text:
            page.insert_text((72, 100), text, fontsize=12, color=(0.1, 0.1, 0.2))
        if rotated_text and i == 0:
            page.insert_text((200, 300), "Rahul Sharma", fontsize=12, rotate=90)
        if with_image and i == 0:
            img = Image.new("RGB", (80, 60), color=(99, 102, 241))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            page.insert_image(pymupdf.Rect(72, 200, 152, 260), stream=buf.getvalue())
    data = doc.tobytes()
    doc.close()
    return data


def _make_scanned_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    img = Image.new("RGB", (200, 200), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    page.insert_image(pymupdf.Rect(50, 50, 250, 250), stream=buf.getvalue())
    data = doc.tobytes()
    doc.close()
    return data


def _make_sample_docx() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Student Record", level=1)
    # Text intentionally split across multiple runs!
    p = doc.add_paragraph()
    r1 = p.add_run("Student: Rahul ")
    r1.bold = True
    p.add_run("Sharma")
    p.add_run(" | Roll: 2400112001")

    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Rahul Sharma"
    table.cell(1, 0).text = "Roll"
    table.cell(1, 1).text = "2400112001"

    doc.sections[0].header.paragraphs[0].text = "Header - Rahul Sharma"
    doc.sections[0].footer.paragraphs[0].text = "Footer - 2400112001"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _upload_bytes(
    client: TestClient,
    filename: str,
    data: bytes,
    *,
    chunk_size: int = 1024 * 1024,
    duplicate_first: bool = False,
) -> dict:
    total_chunks = max(1, (len(data) + chunk_size - 1) // chunk_size)
    init = client.post(
        "/api/v1/uploads/init",
        json={
            "filename": filename,
            "size_bytes": len(data),
            "total_chunks": total_chunks,
        },
    )
    assert init.status_code == 200, init.text
    upload_id = init.json()["upload_id"]

    for i in range(total_chunks):
        chunk = data[i * chunk_size : (i + 1) * chunk_size]
        res = client.put(f"/api/v1/uploads/{upload_id}/chunks/{i}", content=chunk)
        assert res.status_code == 200, res.text
        if duplicate_first and i == 0:
            dup = client.put(f"/api/v1/uploads/{upload_id}/chunks/0", content=chunk)
            assert dup.status_code == 200
            assert dup.json()["duplicate_replaced"] is True

    complete = client.post(f"/api/v1/uploads/{upload_id}/complete")
    assert complete.status_code == 200, complete.text
    return complete.json()


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/v1/jobs/{job_id}")
        assert res.status_code == 200, res.text
        data = res.json()
        if data["status"] in {"completed", "failed", "cancelled", "expired"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_chunked_upload_duplicate_safety_and_session_isolation(
    client: TestClient, tmp_path: Path
) -> None:
    pdf_bytes = _make_sample_pdf(["Page 1 text", "Page 2 text"])
    doc = _upload_bytes(client, "multi_chunk.pdf", pdf_bytes, chunk_size=300, duplicate_first=True)
    doc_id = doc["document_id"]
    assert doc["page_count"] == 2

    # Info, preview PNG, raw stream
    info = client.get(f"/api/v1/documents/{doc_id}/info")
    assert info.status_code == 200
    thumb = client.get(f"/api/v1/documents/{doc_id}/preview?page=1&width=200")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/png"
    assert thumb.content.startswith(b"\x89PNG")

    raw = client.get(f"/api/v1/documents/{doc_id}/file")
    assert raw.status_code == 200
    assert raw.content.startswith(b"%PDF-")

    # Another isolated session cannot access this document.
    # Clear and restore the cookie jar so httpx2 sends only the intruder cookie
    # (per-request cookies= is deprecated in Starlette and keeps domain-scoped cookies).
    original_cookies = list(client.cookies.jar)
    try:
        client.cookies.clear()
        client.cookies.set("docmorph_session", "ses_intruder_token")
        blocked = client.get(f"/api/v1/documents/{doc_id}/info")
        assert blocked.status_code == 403
    finally:
        client.cookies.clear()
        for cookie in original_cookies:
            client.cookies.jar.set_cookie(cookie)

    # Cancel incomplete upload cleans up
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": "abort.pdf", "size_bytes": 100, "total_chunks": 1},
    )
    uid = init.json()["upload_id"]
    assert client.delete(f"/api/v1/uploads/{uid}").status_code == 200


def test_smart_replace_pdf_true_removal_and_image_preservation(client: TestClient) -> None:
    pdf_bytes = _make_sample_pdf(
        [
            "Student: Rahul Sharma | Roll: 2400112001",
            "Certificate for Rahul Sharma (ID 2400112001)",
        ],
        with_image=True,
        rotated_text=True,
    )
    doc = _upload_bytes(client, "template.pdf", pdf_bytes)
    doc_id = doc["document_id"]

    rules = [
        {
            "rule_id": "r1",
            "find_text": "Rahul Sharma",
            "replace_text": "Aarav Patel",
            "case_sensitive": True,
        },
        {"rule_id": "r2", "find_text": "2400112001", "replace_text": "2400112050"},
        # Rule that tests non-cascading replacement (should NOT replace Aarav Patel from r1)
        {"rule_id": "r3", "find_text": "Aarav Patel", "replace_text": "SHOULD_NOT_APPEAR"},
    ]

    analysis = client.post(
        "/api/v1/smart-replace/analyze", json={"document_id": doc_id, "rules": rules}
    )
    assert analysis.status_code == 200
    adata = analysis.json()
    assert adata["matches_count"] >= 4
    # Rotated match should be flagged as skipped
    assert any(m["safety"] == "skipped" and m["rotated"] for m in adata["matches"])

    job = client.post(
        "/api/v1/smart-replace",
        json={"document_id": doc_id, "rules": rules, "output_filename": "updated.pdf"},
    ).json()
    done = _wait_for_job(client, job["job_id"])
    assert done["status"] == "completed", done
    assert done["metadata"]["succeeded"] >= 4
    assert done["metadata"]["skipped"] >= 1
    assert done["metadata"]["redaction_mode"] == "true_content_removal"

    dl = client.get(f"/api/v1/jobs/{job['job_id']}/download")
    assert dl.status_code == 200

    out_pdf = pymupdf.open(stream=dl.content, filetype="pdf")
    try:
        full_text = "\n".join(p.get_text("text") for p in out_pdf)
        assert "Aarav Patel" in full_text
        assert "2400112050" in full_text
        assert "2400112001" not in full_text
        assert "SHOULD_NOT_APPEAR" not in full_text
        # Page 2's non-rotated original name MUST be genuinely purged
        assert "Rahul Sharma" not in out_pdf[1].get_text("text")
        # Embedded image on page 1 MUST be preserved
        assert len(out_pdf[0].get_images()) == 1
    finally:
        out_pdf.close()


def test_smart_replace_scanned_pdf_detection(client: TestClient) -> None:
    doc = _upload_bytes(client, "scanned.pdf", _make_scanned_pdf())
    res = client.post(
        "/api/v1/smart-replace/analyze",
        json={
            "document_id": doc["document_id"],
            "rules": [{"rule_id": "r1", "find_text": "Rahul", "replace_text": "Aarav"}],
        },
    )
    assert res.status_code == 200
    assert res.json()["scanned_pages"] == [1]
    assert res.json()["matches_count"] == 0


def test_smart_replace_docx_runs_tables_headers_footers(client: TestClient) -> None:
    doc = _upload_bytes(client, "student.docx", _make_sample_docx())
    rules = [
        {"rule_id": "r1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"},
        {"rule_id": "r2", "find_text": "2400112001", "replace_text": "2400112050"},
    ]
    analysis = client.post(
        "/api/v1/smart-replace/analyze",
        json={"document_id": doc["document_id"], "rules": rules},
    ).json()
    assert analysis["matches_count"] == 6

    # Exclude 1 match intentionally
    excluded = [analysis["matches"][0]["match_id"]]
    job = client.post(
        "/api/v1/smart-replace",
        json={
            "document_id": doc["document_id"],
            "rules": rules,
            "excluded_match_ids": excluded,
        },
    ).json()
    done = _wait_for_job(client, job["job_id"])
    assert done["status"] == "completed"
    assert done["metadata"]["succeeded"] == 5
    assert done["metadata"]["skipped"] == 1

    dl = client.get(f"/api/v1/jobs/{job['job_id']}/download")
    updated = DocxDocument(io.BytesIO(dl.content))
    all_text = "\n".join(
        [p.text for p in updated.paragraphs]
        + [c.text for t in updated.tables for r in t.rows for c in r.cells]
        + [updated.sections[0].header.paragraphs[0].text]
        + [updated.sections[0].footer.paragraphs[0].text]
    )
    assert "Aarav Patel" in all_text
    assert "2400112050" in all_text


def test_extract_text_modes_and_ocr_gate(client: TestClient) -> None:
    doc = _upload_bytes(
        client,
        "report.pdf",
        _make_sample_pdf(["Hello DocMorph Page 1", "Unicode café Page 2"], with_image=True),
    )
    doc_id = doc["document_id"]

    # Mode A: Markdown
    job_a = client.post(
        "/api/v1/extract-text",
        json={"document_id": doc_id, "mode": "text_only", "export_format": "md"},
    ).json()
    done_a = _wait_for_job(client, job_a["job_id"])
    assert done_a["status"] == "completed"
    assert "café" in done_a["metadata"]["preview_text"]
    assert done_a["metadata"]["word_count"] >= 5

    # Mode C: Text + Images ZIP with manifest
    job_c = client.post(
        "/api/v1/extract-text",
        json={"document_id": doc_id, "mode": "text_and_images", "export_format": "txt"},
    ).json()
    done_c = _wait_for_job(client, job_c["job_id"])
    assert done_c["status"] == "completed"
    assert done_c["metadata"]["images_extracted"] == 1
    zf_bytes = client.get(f"/api/v1/jobs/{job_c['job_id']}/download").content
    with zipfile.ZipFile(io.BytesIO(zf_bytes)) as zf:
        names = zf.namelist()
        assert "manifest.json" in names
        assert any(n.startswith("images/") for n in names)

    # Mode B: Now live with local Tesseract OCR (runs cleanly on searchable PDF without error)
    job_b = client.post(
        "/api/v1/extract-text",
        json={"document_id": doc_id, "mode": "text_and_ocr"},
    ).json()
    done_b = _wait_for_job(client, job_b["job_id"])
    assert done_b["status"] == "completed"
    assert "Hello DocMorph" in done_b["metadata"]["preview_text"]


def test_remove_pages_and_blank_detection(client: TestClient) -> None:
    doc = _upload_bytes(
        client,
        "four_pages.pdf",
        _make_sample_pdf(["P1", "", "P3", "P4"], blank_page_idx=1),
    )
    doc_id = doc["document_id"]

    blanks = client.get(f"/api/v1/documents/{doc_id}/blank-pages").json()
    assert blanks["blank_pages"] == [2]

    # Removing all pages MUST be blocked
    bad_job = client.post(
        "/api/v1/remove-pages",
        json={"document_id": doc_id, "page_range": "1-4"},
    ).json()
    bad_done = _wait_for_job(client, bad_job["job_id"])
    assert bad_done["status"] == "failed"
    assert bad_done["error_code"] == "ZERO_PAGES_BLOCKED"

    # Remove page 2 and 4
    ok_job = client.post(
        "/api/v1/remove-pages",
        json={"document_id": doc_id, "page_range": "2,4"},
    ).json()
    ok_done = _wait_for_job(client, ok_job["job_id"])
    assert ok_done["status"] == "completed"
    assert ok_done["metadata"]["remaining_pages"] == 2
    out = pymupdf.open(
        stream=client.get(f"/api/v1/jobs/{ok_job['job_id']}/download").content,
        filetype="pdf",
    )
    assert out.page_count == 2
    out.close()


def test_merge_and_split_pdfs(client: TestClient) -> None:
    d1 = _upload_bytes(client, "first.pdf", _make_sample_pdf(["Alpha 1", "Alpha 2"]))
    d2 = _upload_bytes(client, "second.pdf", _make_sample_pdf(["Beta 1"]))

    merge_job = client.post(
        "/api/v1/merge",
        json={
            "document_ids": [d2["document_id"], d1["document_id"]],
            "preserve_bookmarks": True,
            "output_filename": "combined.pdf",
        },
    ).json()
    merged = _wait_for_job(client, merge_job["job_id"])
    assert merged["status"] == "completed"
    assert merged["metadata"]["total_pages"] == 3

    merged_bytes = client.get(f"/api/v1/jobs/{merge_job['job_id']}/download").content
    m_doc = pymupdf.open(stream=merged_bytes, filetype="pdf")
    assert "Beta 1" in m_doc[0].get_text("text")
    assert "Alpha 1" in m_doc[1].get_text("text")
    m_doc.close()

    # Split merged PDF into custom ranges -> ZIP
    d_merged = _upload_bytes(client, "merged.pdf", merged_bytes)
    split_job = client.post(
        "/api/v1/split",
        json={
            "document_id": d_merged["document_id"],
            "mode": "ranges",
            "page_range": "1-2, 3",
        },
    ).json()
    split_done = _wait_for_job(client, split_job["job_id"])
    assert split_done["status"] == "completed"
    assert split_done["metadata"]["is_zip"] is True
    assert split_done["metadata"]["output_files_count"] == 2

    zbytes = client.get(f"/api/v1/jobs/{split_job['job_id']}/download").content
    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        assert len(zf.namelist()) == 2


def _make_complex_docx() -> bytes:
    """Create a synthetic DOCX with first-page header, even-page header, hyperlink,
    content control (<w:sdt>), text box (<w:txbxContent>), nested table, and NBSP."""
    from lxml import etree

    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    doc = DocxDocument()
    doc.settings.odd_and_even_pages_header_footer = True
    section = doc.sections[0]
    section.different_first_page_header_footer = True

    # Default, First-page, Even-page headers
    section.header.paragraphs[0].text = "Default Header: Rahul Sharma"
    section.first_page_header.paragraphs[0].text = "First Page Header: Rahul\u00a0Sharma"
    section.even_page_header.paragraphs[0].text = "Even Header: 2400112001"

    # Text box inside default header XML
    txbx_xml = f"""
    <w:r xmlns:w="{w_ns}">
      <w:pict>
        <v:shape xmlns:v="urn:schemas-microsoft-com:vml">
          <v:textbox>
            <w:txbxContent>
              <w:p><w:r><w:t>Header Box: Rahul Sharma (2400112001)</w:t></w:r></w:p>
            </w:txbxContent>
          </v:textbox>
        </v:shape>
      </w:pict>
    </w:r>
    """
    section.header.paragraphs[0]._p.append(etree.fromstring(txbx_xml))

    # Content control (<w:sdt>) inside body
    sdt_xml = f"""
    <w:sdt xmlns:w="{w_ns}">
      <w:sdtContent>
        <w:p><w:r><w:t>SDT Control: Rahul Sharma</w:t></w:r></w:p>
      </w:sdtContent>
    </w:sdt>
    """
    doc.element.body.append(etree.fromstring(sdt_xml))

    # Hyperlink inside body paragraph
    rel_id = doc.part.relate_to(
        "https://example.org",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hl_para = doc.add_paragraph()
    hl_xml = f"""
    <w:hyperlink xmlns:w="{w_ns}" xmlns:r="{r_ns}" r:id="{rel_id}">
      <w:r><w:t>Link: Rahul Sharma</w:t></w:r>
    </w:hyperlink>
    """
    hl_para._p.append(etree.fromstring(hl_xml))

    # Nested table
    outer = doc.add_table(rows=1, cols=1)
    inner = outer.cell(0, 0).add_table(rows=1, cols=1)
    inner.cell(0, 0).text = "Nested Cell: 2400112001"

    # Numeric whole-word boundary check paragraph
    doc.add_paragraph("Valid: (2400112001) | NotWhole: 12400112001 24001120010")

    # Preserve bold style across split runs
    p_styled = doc.add_paragraph()
    r1 = p_styled.add_run("Rahul ")
    r1.bold = True
    p_styled.add_run("Sharma")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_smart_replace_docx_complex_structures_and_whole_word_numbers(
    client: TestClient,
) -> None:
    raw = _make_complex_docx()
    doc = _upload_bytes(client, "complex.docx", raw)
    rules = [
        {"rule_id": "name", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"},
        {
            "rule_id": "roll",
            "find_text": "2400112001",
            "replace_text": "2400112050",
            "whole_word": True,
        },
    ]

    analysis = client.post(
        "/api/v1/smart-replace/analyze",
        json={"document_id": doc["document_id"], "rules": rules},
    ).json()
    # Expected name matches: default hdr, first-page hdr (NBSP), header box, SDT, link, styled = 6
    assert analysis["rule_counts"]["name"] == 6
    # Expected whole-word roll matches: even hdr, header box, nested table, "(2400112001)" = 4
    # Must NOT match 12400112001 or 24001120010!
    assert analysis["rule_counts"]["roll"] == 4

    job = client.post(
        "/api/v1/smart-replace",
        json={"document_id": doc["document_id"], "rules": rules},
    ).json()
    done = _wait_for_job(client, job["job_id"])
    assert done["status"] == "completed"
    assert done["metadata"]["no_changes"] is False
    assert done["metadata"]["succeeded"] == 10
    assert done["metadata"]["rule_counts"] == {"name": 6, "roll": 4}

    dl = client.get(f"/api/v1/jobs/{job['job_id']}/download")
    assert dl.status_code == 200
    # Verify non-whole numbers stayed untouched and replaced text is present in XML
    with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
        all_xml = "\n".join(
            zf.read(name).decode("utf-8", errors="ignore")
            for name in zf.namelist()
            if name.startswith("word/") and name.endswith(".xml")
        )
    assert "Aarav Patel" in all_xml
    assert "2400112050" in all_xml
    assert "12400112001" in all_xml
    assert "24001120010" in all_xml
    # Ensure bold run style persisted
    reopened = DocxDocument(io.BytesIO(dl.content))
    styled_runs = [
        r for p in reopened.paragraphs for r in p.runs if "Aarav Patel" in r.text and r.bold
    ]
    assert len(styled_runs) >= 1


def test_smart_replace_zero_matches_preserves_original_bytes(client: TestClient) -> None:
    import hashlib

    # DOCX byte-for-byte preservation (fixes 541 KB -> 388 KB shrinkage bug!)
    docx_raw = _make_sample_docx()
    docx_doc = _upload_bytes(client, "untouched.docx", docx_raw)
    docx_job = client.post(
        "/api/v1/smart-replace",
        json={
            "document_id": docx_doc["document_id"],
            "rules": [
                {"rule_id": "miss", "find_text": "NONEXISTENT_TOKEN_XYZ", "replace_text": "X"}
            ],
        },
    ).json()
    docx_done = _wait_for_job(client, docx_job["job_id"])
    assert docx_done["status"] == "completed"
    assert docx_done["metadata"]["no_changes"] is True
    assert docx_done["metadata"]["succeeded"] == 0
    assert docx_done["metadata"]["output_size_bytes"] == len(docx_raw)
    docx_out = client.get(f"/api/v1/jobs/{docx_job['job_id']}/download").content
    assert hashlib.sha256(docx_out).digest() == hashlib.sha256(docx_raw).digest()

    # PDF byte-for-byte preservation on zero matches
    pdf_raw = _make_sample_pdf(["Nothing matching here"])
    pdf_doc = _upload_bytes(client, "untouched.pdf", pdf_raw)
    pdf_job = client.post(
        "/api/v1/smart-replace",
        json={
            "document_id": pdf_doc["document_id"],
            "rules": [{"rule_id": "miss", "find_text": "MISSING_XYZ", "replace_text": "Y"}],
        },
    ).json()
    pdf_done = _wait_for_job(client, pdf_job["job_id"])
    assert pdf_done["status"] == "completed"
    assert pdf_done["metadata"]["no_changes"] is True
    assert pdf_done["metadata"]["output_size_bytes"] == len(pdf_raw)
    pdf_out = client.get(f"/api/v1/jobs/{pdf_job['job_id']}/download").content
    assert hashlib.sha256(pdf_out).digest() == hashlib.sha256(pdf_raw).digest()
