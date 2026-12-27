"""Authorized OCR-assisted image text editing (user-owned images & templates only).

Safeguards:
- Requires explicit authorization acknowledgment before applying edits.
- Never modifies the original uploaded image; always outputs a copy.
- Discloses approximate font, color, and background matching limitations.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import sanitize_filename
from app.services.ocr_service import _configure_tesseract


def detect_image_text_regions(
    document: DocumentRecord,
    settings: Settings,
    *,
    language: str = "eng",
) -> dict[str, Any]:
    if document.extension not in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        raise ValidationError(
            "OCR Image Text Editor currently supports PNG, JPG, JPEG, WEBP, and TIFF images."
        )

    _cmd, installed_langs, tess_cfg = _configure_tesseract(settings)
    requested = [p.strip() for p in language.split("+") if p.strip()] or ["eng"]
    missing = [c for c in requested if c not in installed_langs]
    if missing:
        raise ValidationError(f"OCR language pack(s) not installed: {', '.join(missing)}.")
    lang_arg = "+".join(requested)

    with Image.open(document.file_path) as raw_im:
        im = ImageOps.exif_transpose(raw_im).convert("RGB")
        width, height = im.size
        data = pytesseract.image_to_data(
            im, lang=lang_arg, config=tess_cfg, output_type=pytesseract.Output.DICT
        )

    regions: list[dict[str, Any]] = []
    n = len(data.get("text", []))
    for i in range(n):
        text = (data["text"][i] or "").strip()
        if not text:
            continue
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1.0
        if conf < 0:
            continue
        x = int(data["left"][i])
        y = int(data["top"][i])
        w = int(data["width"][i])
        h = int(data["height"][i])
        if w <= 2 or h <= 2:
            continue
        regions.append(
            {
                "region_id": f"ocr_reg_{i}",
                "text": text,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "confidence": round(conf, 1),
                "low_confidence": conf < 75.0,
            }
        )

    return {
        "document_id": document.document_id,
        "filename": document.filename,
        "language": lang_arg,
        "image_width": width,
        "image_height": height,
        "regions_count": len(regions),
        "regions": regions,
        "warnings": [
            "Authorized use only: Do not use image text editing to falsify academic submissions, "
            "identity documents, certificates, or official records.",
            "Font, color, and background matching are approximate and will not be pixel-perfect "
            "on complex, textured, or gradient backgrounds.",
        ],
    }


def _load_pil_font(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in ("arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(candidate, max(8, size_px))
        except Exception:
            continue
    return ImageFont.load_default()


def apply_image_text_edits_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    edits: list[dict[str, Any]],
    acknowledged_authorized_use: bool,
    output_filename: str | None = None,
) -> None:
    if not acknowledged_authorized_use:
        raise ValidationError(
            "Explicit authorization confirmation is required before editing image text.",
            code="AUTHORIZATION_REQUIRED",
        )
    if document.extension not in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        raise ValidationError("Unsupported image format for OCR-assisted editing.")
    if not edits:
        raise ValidationError("Select and approve at least one text region to edit.")

    job.update_progress(
        status=JobStatus.PROCESSING,
        stage="Inpainting selected regions & rendering replacements",
        total_pages=len(edits),
        processed_pages=0,
    )

    with Image.open(document.file_path) as raw_im:
        pil_rgb = ImageOps.exif_transpose(raw_im).convert("RGB")
    arr_bgr = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2BGR)
    h_img, w_img = arr_bgr.shape[:2]
    mask = np.zeros((h_img, w_img), dtype=np.uint8)

    text_styles: list[tuple[int, int, int, int, str, tuple[int, int, int]]] = []
    for item in edits:
        x = max(0, min(w_img - 1, int(item["x"])))
        y = max(0, min(h_img - 1, int(item["y"])))
        w = max(1, min(w_img - x, int(item["w"])))
        h = max(1, min(h_img - y, int(item["h"])))
        rep_text = str(item.get("replacement_text", ""))

        # Approximate foreground text color as darkest/furthest pixel from border median
        pad = 3
        bx0, by0 = max(0, x - pad), max(0, y - pad)
        bx1, by1 = min(w_img, x + w + pad), min(h_img, y + h + pad)
        roi = arr_bgr[by0:by1, bx0:bx1]
        bg_med = np.median(
            np.concatenate([roi[0, :], roi[-1, :], roi[:, 0], roi[:, -1]], axis=0), axis=0
        )
        inner = arr_bgr[y : y + h, x : x + w]
        dists = np.linalg.norm(inner.astype(np.float32) - bg_med.astype(np.float32), axis=2)
        if dists.size > 0 and float(np.max(dists)) > 15:
            fg_bgr = inner[np.unravel_index(int(np.argmax(dists)), dists.shape)]
            fg_rgb = (int(fg_bgr[2]), int(fg_bgr[1]), int(fg_bgr[0]))
        else:
            fg_rgb = (15, 23, 42)

        mask[max(0, y - 2) : min(h_img, y + h + 2), max(0, x - 2) : min(w_img, x + w + 2)] = 255
        text_styles.append((x, y, w, h, rep_text, fg_rgb))

    # Approximate background restoration using Telea inpainting
    inpainted_bgr = cv2.inpaint(arr_bgr, mask, inpaintRadius=4, flags=cv2.INPAINT_TELEA)
    out_pil = Image.fromarray(cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(out_pil)

    applied = 0
    for idx, (x, y, _w, h, rep_text, fg_rgb) in enumerate(text_styles, start=1):
        job.check_cancelled()
        if rep_text:
            font = _load_pil_font(max(10, int(h * 0.92)))
            draw.text((x, y), rep_text, fill=fg_rgb, font=font)
        applied += 1
        job.update_progress(processed_pages=idx)

    stem = Path(document.filename).stem
    target_name = sanitize_filename(output_filename or f"{stem}_edited.png")
    if not target_name.lower().endswith(".png"):
        target_name = sanitize_filename(f"{target_name}.png")
    out_path = job.work_dir / target_name
    out_pil.save(str(out_path), format="PNG")

    job.warnings.append(
        "Approximate font, color, and background reconstruction applied. Always inspect the "
        "before-and-after preview before use."
    )
    job.output_path = out_path
    job.output_filename = target_name
    job.output_media_type = "image/png"
    job.metadata = {
        "regions_edited": applied,
        "approximate_matching": True,
        "original_preserved": True,
        "output_size_bytes": out_path.stat().st_size,
    }
