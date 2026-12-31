"""Phase 7H regression tests for Pillow CVE-2026-137940 defense-in-depth."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from app.config import Settings
from app.core.exceptions import ValidationError
from app.core.security import ensure_safe_pil_image, validate_file_signature
from app.main import create_app
from app.services.pdf_compressor import _recompress_image_bytes
from fastapi.testclient import TestClient
from PIL import Image


def _make_mode_i_tiff_bytes(value: int = -2147483648) -> bytes:
    """Create a synthetic signed 32-bit mode-I TIFF carrying INT32_MIN."""
    im = Image.new("I", (16, 16))
    im.putpixel((0, 0), value)
    buf = io.BytesIO()
    im.save(buf, format="TIFF")
    return buf.getvalue()


def _make_rgb_tiff_bytes() -> bytes:
    im = Image.new("RGB", (64, 64), color=(120, 140, 220))
    buf = io.BytesIO()
    im.save(buf, format="TIFF")
    return buf.getvalue()


def _make_multiframe_tiff_bytes(frames: list[Image.Image]) -> bytes:
    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="TIFF",
        save_all=True,
        append_images=frames[1:],
    )
    return buf.getvalue()


def _cloud_settings(tmp_path: Path) -> Settings:
    return Settings(
        env="production",
        deployment_mode="cloud",
        temp_dir=str(tmp_path / "cloud_rt"),
        allowed_hosts="testserver",
        cors_origins="https://docmorph.onrender.com",
        cookie_secure=False,
    )


def _upload_bytes(client: TestClient, filename: str, payload: bytes):
    init = client.post(
        "/api/v1/uploads/init",
        json={"filename": filename, "size_bytes": len(payload), "total_chunks": 1},
    )
    assert init.status_code == 200, init.text
    uid = init.json()["upload_id"]
    put = client.put(f"/api/v1/uploads/{uid}/chunks/0", content=payload)
    assert put.status_code == 200, put.text
    return client.post(f"/api/v1/uploads/{uid}/complete", json={})


def test_mode_i_tiff_with_int32_min_blocked_on_upload(tmp_path: Path) -> None:
    app = create_app(_cloud_settings(tmp_path))
    raw = _make_mode_i_tiff_bytes(-2147483648)
    with TestClient(app) as client:
        res = _upload_bytes(client, "crafted_int32_min.tiff", raw)
        assert res.status_code == 400
        assert res.json()["code"] == "UNSAFE_TIFF_FORMAT"


def test_multiframe_tiff_trailing_mode_i_frame_blocked(tmp_path: Path) -> None:
    safe_frame = Image.new("RGB", (16, 16), color=(255, 255, 255))
    bad_frame = Image.new("I", (16, 16))
    bad_frame.putpixel((0, 0), -2147483648)
    tiff_path = tmp_path / "mixed.tiff"
    tiff_path.write_bytes(_make_multiframe_tiff_bytes([safe_frame, bad_frame]))

    with pytest.raises(ValidationError) as exc_info:
        validate_file_signature(tiff_path, ".tiff")
    assert exc_info.value.code == "UNSAFE_TIFF_FORMAT"


def test_multiframe_tiff_over_64_frames_blocked(tmp_path: Path) -> None:
    frames = [Image.new("L", (4, 4), color=i % 256) for i in range(65)]
    tiff_path = tmp_path / "too_many.tiff"
    tiff_path.write_bytes(_make_multiframe_tiff_bytes(frames))

    with pytest.raises(ValidationError) as exc_info:
        validate_file_signature(tiff_path, ".tiff")
    assert exc_info.value.code == "TOO_MANY_TIFF_FRAMES"


def test_spoofed_png_extension_with_tiff_bytes_rejected(tmp_path: Path) -> None:
    fake_png = tmp_path / "spoofed.png"
    fake_png.write_bytes(_make_mode_i_tiff_bytes())
    with pytest.raises(ValidationError) as exc_info:
        validate_file_signature(fake_png, ".png")
    assert exc_info.value.code == "INVALID_SIGNATURE"


def test_ensure_safe_pil_image_helper_and_compressor_skip() -> None:
    bad = Image.new("I", (16, 16))
    bad.putpixel((0, 0), -2147483648)
    with pytest.raises(ValidationError) as exc_info:
        ensure_safe_pil_image(bad)
    assert exc_info.value.code == "UNSAFE_TIFF_FORMAT"

    for mode in ("RGB", "RGBA", "L"):
        ensure_safe_pil_image(Image.new(mode, (16, 16)))

    raw = _make_mode_i_tiff_bytes()
    out, changed = _recompress_image_bytes(raw, max_dim=1000, quality=75)
    assert changed is False
    assert out == raw


def test_docx_image_extractor_skips_embedded_mode_i_tiff(tmp_path: Path) -> None:
    from docx import Document as DocxDocument

    docx_path = tmp_path / "mixed_media.docx"
    doc = DocxDocument()
    doc.add_paragraph("Synthetic mixed media document.")
    doc.save(str(docx_path))

    safe_buf = io.BytesIO()
    Image.new("RGB", (120, 120), color=(40, 120, 200)).save(safe_buf, format="PNG")
    safe_png = safe_buf.getvalue()
    bad_tiff = _make_mode_i_tiff_bytes()

    # Inject both safe PNG and unsafe mode-I TIFF under word/media/
    patched_path = tmp_path / "mixed_media_patched.docx"
    with (
        zipfile.ZipFile(docx_path, "r") as zin,
        zipfile.ZipFile(patched_path, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("word/media/safe_image.png", safe_png)
        zout.writestr("word/media/bad_mode_i.tiff", bad_tiff)

    from app.services.image_extractor import _extract_from_docx

    img_dir = tmp_path / "imgs"
    img_dir.mkdir()
    items, _dupes = _extract_from_docx(
        patched_path,
        min_dimension=10,
        deduplicate=True,
        img_dir=img_dir,
    )
    assert len(items) == 1
    assert items[0]["format"] == "PNG"


def test_safe_8bit_rgb_tiff_still_supported_in_cloud_mode(tmp_path: Path) -> None:
    app = create_app(_cloud_settings(tmp_path))
    with TestClient(app) as client:
        res = _upload_bytes(client, "safe_scan.tiff", _make_rgb_tiff_bytes())
        assert res.status_code == 200, res.text
        assert res.json()["extension"] == ".tiff"

        caps = client.get("/api/v1/capabilities")
        assert caps.status_code == 200
        body = caps.json()
        assert any("CVE-2026-137940" in n for n in body["notes"])


def test_no_imagemath_usage_in_backend_app() -> None:
    app_dir = Path(__file__).resolve().parents[1] / "app"
    hits = []
    for py_file in app_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        for token in ("ImageMath", "_imagingmath", "lambda_eval"):
            if token in text:
                hits.append((str(py_file), token))
    assert hits == [], f"Unexpected ImageMath references found: {hits}"
