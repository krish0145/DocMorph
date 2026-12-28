"""Phase 3C tests: OCR Scanner, Compress, Organize, Extract Images, Watermark, Mode B."""

from __future__ import annotations

import io
import time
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


def _make_text_png(text: str = "DocMorph OCR Test 123") -> bytes:
    """Render deterministic high-resolution text using PyMuPDF's bundled Helvetica font."""
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=680, height=120)
        page.insert_text((28, 76), text, fontsize=44, fontname="helv", color=(0, 0, 0))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()
    buf = io.BytesIO()
    im.save(buf, format="PNG", dpi=(300, 300))
    return buf.getvalue()


def _make_noisy_image(size: tuple[int, int] = (1200, 900)) -> bytes:
    import numpy as np

    rng = np.random.default_rng(42)
    arr = rng.integers(0, 255, size=(size[1], size[0], 3), dtype=np.uint8)
    im = Image.fromarray(arr)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_ocr_scanner_txt_and_searchable_pdf_plus_mode_b(client: TestClient) -> None:
    png_bytes = _make_text_png("DocMorph OCR 2026")
    d_img = _upload(client, "scan.png", png_bytes)

    # OCR -> TXT
    j_txt = client.post(
        "/api/v1/ocr",
        json={"document_ids": [d_img["document_id"]], "language": "eng", "export_format": "txt"},
    ).json()
    s_txt = _wait(client, j_txt["job_id"])
    assert s_txt["status"] == "completed", s_txt
    assert "DocMorph" in s_txt["metadata"]["preview_text"]
    assert s_txt["metadata"]["average_confidence"] is not None

    # OCR -> Searchable PDF
    j_pdf = client.post(
        "/api/v1/ocr",
        json={"document_ids": [d_img["document_id"]], "language": "eng", "export_format": "pdf"},
    ).json()
    s_pdf = _wait(client, j_pdf["job_id"])
    assert s_pdf["status"] == "completed", s_pdf
    pdf_bytes = client.get(f"/api/v1/jobs/{j_pdf['job_id']}/download").content
    out_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert "DocMorph" in out_doc[0].get_text("text")
    finally:
        out_doc.close()

    # Extract Text Mode B on scanned image-only PDF
    scan_pdf = pymupdf.open()
    pg = scan_pdf.new_page(width=680, height=200)
    pg.insert_image(pymupdf.Rect(0, 40, 680, 160), stream=png_bytes)
    d_scan = _upload(client, "scanned_only.pdf", scan_pdf.tobytes())
    scan_pdf.close()

    j_b = client.post(
        "/api/v1/extract-text",
        json={"document_id": d_scan["document_id"], "mode": "text_and_ocr"},
    ).json()
    s_b = _wait(client, j_b["job_id"])
    assert s_b["status"] == "completed", s_b
    assert "DocMorph" in s_b["metadata"]["preview_text"]


def test_compress_pdf_and_no_savings_honesty(client: TestClient) -> None:
    # Build PDF with large compressible raster image
    big_pdf = pymupdf.open()
    pg = big_pdf.new_page(width=600, height=600)
    pg.insert_text((30, 30), "Keep searchable text", fontsize=12)
    pg.insert_image(pymupdf.Rect(30, 50, 570, 550), stream=_make_noisy_image())
    big_bytes = big_pdf.tobytes()
    big_pdf.close()

    d_big = _upload(client, "heavy.pdf", big_bytes)
    j_comp = client.post(
        "/api/v1/compress",
        json={"document_id": d_big["document_id"], "preset": "high", "strip_metadata": True},
    ).json()
    s_comp = _wait(client, j_comp["job_id"])
    assert s_comp["status"] == "completed", s_comp
    assert s_comp["metadata"]["engine"] == "pymupdf_pillow_no_ghostscript"
    assert s_comp["metadata"]["output_size_bytes"] <= s_comp["metadata"]["original_size_bytes"]

    # Verify tiny text PDF returns honest no_savings without inflating
    tiny_pdf = pymupdf.open()
    tiny_pdf.new_page().insert_text((72, 72), "Tiny text")
    tiny_bytes = tiny_pdf.tobytes()
    tiny_pdf.close()
    d_tiny = _upload(client, "tiny.pdf", tiny_bytes)
    j_tiny = client.post(
        "/api/v1/compress",
        json={"document_id": d_tiny["document_id"], "preset": "balanced"},
    ).json()
    s_tiny = _wait(client, j_tiny["job_id"])
    assert s_tiny["status"] == "completed"
    assert s_tiny["metadata"]["output_size_bytes"] <= len(tiny_bytes)


def test_organize_pdf_reorder_rotate_and_blank(client: TestClient) -> None:
    doc = pymupdf.open()
    for label in ("One", "Two"):
        doc.new_page().insert_text((72, 72), label)
    d = _upload(client, "org.pdf", doc.tobytes())
    doc.close()

    j = client.post(
        "/api/v1/organize",
        json={
            "document_id": d["document_id"],
            "pages": [
                {"source_page": 2, "rotation": 90},
                {"source_page": None, "rotation": 0},
                {"source_page": 1, "rotation": 180},
            ],
        },
    ).json()
    s = _wait(client, j["job_id"])
    assert s["status"] == "completed", s
    assert s["metadata"]["output_pages"] == 3
    assert s["metadata"]["blank_pages_added"] == 1
    assert s["metadata"]["pages_rotated"] == 2

    out = pymupdf.open(
        stream=client.get(f"/api/v1/jobs/{j['job_id']}/download").content, filetype="pdf"
    )
    try:
        assert "Two" in out[0].get_text("text")
        assert out[0].rotation == 90
        assert out[2].rotation == 180
    finally:
        out.close()


def test_extract_images_pdf_docx_doc_and_dedupe(client: TestClient, tmp_path: Path) -> None:
    img_bytes = _make_text_png("Logo")
    # PDF with duplicated image on 2 pages -> deduplicated to 1
    pdf = pymupdf.open()
    for _ in range(2):
        pdf.new_page().insert_image(pymupdf.Rect(50, 50, 300, 120), stream=img_bytes)
    d_pdf = _upload(client, "dup_imgs.pdf", pdf.tobytes())
    pdf.close()

    j_pdf = client.post(
        "/api/v1/extract-images",
        json={"document_id": d_pdf["document_id"], "deduplicate": True, "min_dimension": 10},
    ).json()
    s_pdf = _wait(client, j_pdf["job_id"])
    assert s_pdf["status"] == "completed", s_pdf
    assert s_pdf["metadata"]["images_count"] == 1
    assert s_pdf["metadata"]["duplicates_skipped"] == 1

    # DOCX with embedded image
    wdoc = DocxDocument()
    wdoc.add_paragraph("Docx image")
    img_file = tmp_path / "embed.png"
    img_file.write_bytes(img_bytes)
    wdoc.add_picture(str(img_file))
    buf = io.BytesIO()
    wdoc.save(buf)
    d_docx = _upload(client, "with_img.docx", buf.getvalue())

    j_docx = client.post(
        "/api/v1/extract-images",
        json={"document_id": d_docx["document_id"], "min_dimension": 10},
    ).json()
    s_docx = _wait(client, j_docx["job_id"])
    assert s_docx["status"] == "completed", s_docx
    assert s_docx["metadata"]["images_count"] == 1

    # Legacy .doc converted & extracted
    docx_src = tmp_path / "src_img.docx"
    docx_src.write_bytes(buf.getvalue())
    doc_path = convert_with_libreoffice(docx_src, "doc", tmp_path / "lo_out", Settings())
    d_doc = _upload(client, "legacy_img.doc", doc_path.read_bytes())
    j_doc = client.post(
        "/api/v1/extract-images",
        json={"document_id": d_doc["document_id"], "min_dimension": 10},
    ).json()
    s_doc = _wait(client, j_doc["job_id"])
    assert s_doc["status"] == "completed", s_doc
    assert s_doc["metadata"]["images_count"] >= 1


def test_add_watermark_text_and_image(client: TestClient) -> None:
    pdf = pymupdf.open()
    for _ in range(2):
        pdf.new_page().insert_text((72, 100), "Body content")
    d_pdf = _upload(client, "wm.pdf", pdf.tobytes())
    pdf.close()

    # Tiled text watermark on all pages
    j_txt = client.post(
        "/api/v1/watermark",
        json={
            "document_id": d_pdf["document_id"],
            "kind": "text",
            "text": "DRAFT",
            "position": "tiled",
            "opacity": 0.2,
            "rotation": 35,
            "page_target": "all",
        },
    ).json()
    s_txt = _wait(client, j_txt["job_id"])
    assert s_txt["status"] == "completed", s_txt
    assert s_txt["metadata"]["pages_watermarked"] == 2
    out_bytes = client.get(f"/api/v1/jobs/{j_txt['job_id']}/download").content
    out_pdf = pymupdf.open(stream=out_bytes, filetype="pdf")
    try:
        assert "DRAFT" in out_pdf[0].get_text("text")
        assert "Body content" in out_pdf[0].get_text("text")
    finally:
        out_pdf.close()

    # Image watermark on odd pages only
    wm_png = _upload(client, "mark.png", _make_text_png("LOGO"))
    j_img = client.post(
        "/api/v1/watermark",
        json={
            "document_id": d_pdf["document_id"],
            "kind": "image",
            "watermark_document_id": wm_png["document_id"],
            "position": "bottom_right",
            "page_target": "odd",
        },
    ).json()
    s_img = _wait(client, j_img["job_id"])
    assert s_img["status"] == "completed", s_img
    assert s_img["metadata"]["pages_watermarked"] == 1
