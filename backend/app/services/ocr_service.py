"""Local Tesseract OCR service (English, Hindi, Gujarati & installed packs).

Supports:
- Scanned/multi-page PDFs, PNG/JPG/JPEG/TIFF/WEBP, and legacy .DOC (via LibreOffice)
- Optional OpenCV/Pillow preprocessing (grayscale, denoise, contrast, threshold, deskew)
- Outputs: TXT, DOCX, or Searchable PDF (invisible text layer preserving original visuals)
- Reusable single-image OCR helper for Extract Text Mode B
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import pymupdf
import pytesseract
from docx import Document as DocxDocument
from PIL import Image, ImageOps

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import DependencyMissingError, ValidationError
from app.core.format_manager import convert_with_libreoffice
from app.core.job_manager import JobRecord, JobStatus
from app.core.security import ensure_safe_pil_image, sanitize_filename
from app.utils.dependencies import detect_dependencies, get_user_tessdata_dir
from app.utils.page_ranges import parse_page_selection

OcrExportFormat = Literal["txt", "docx", "pdf"]


def _configure_tesseract(settings: Settings) -> tuple[str, list[str], str]:
    deps = detect_dependencies(settings)
    tess = deps["external"]["tesseract"]
    if not tess["available"]:
        raise DependencyMissingError(
            "Tesseract OCR",
            "Install Tesseract OCR to enable local text recognition.",
        )
    # Locate binary cleanly
    import os
    import shutil

    candidates = [
        settings.tesseract_cmd,
        shutil.which("tesseract") or "",
    ]
    if os.name == "nt":
        candidates.extend(
            [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            ]
        )
    cmd = next((p for p in candidates if p and Path(p).is_file()), "")
    if not cmd:
        raise DependencyMissingError("Tesseract OCR", "Tesseract executable not found.")
    pytesseract.pytesseract.tesseract_cmd = cmd
    tessdata_dir = get_user_tessdata_dir()
    if tessdata_dir:
        # TESSDATA_PREFIX avoids shell/quote splitting bugs on paths containing spaces
        os.environ["TESSDATA_PREFIX"] = tessdata_dir
    return cmd, list(tess["languages"]), ""


def preprocess_image(
    pil_img: Image.Image,
    *,
    grayscale: bool = False,
    denoise: bool = False,
    contrast: bool = False,
    threshold: bool = False,
    deskew: bool = False,
) -> Image.Image:
    """Apply optional non-destructive preprocessing to improve OCR accuracy."""
    img = ImageOps.exif_transpose(pil_img)
    if not any((grayscale, denoise, contrast, threshold, deskew)):
        return img.convert("RGB")

    arr = np.array(img.convert("RGB"))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)

    if denoise:
        gray = cv2.fastNlMeansDenoising(gray, h=10)
    if contrast:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)
    if deskew:
        coords = np.column_stack(np.where(gray < 200))
        if len(coords) > 100:
            angle = cv2.minAreaRect(coords)[-1]
            angle = -(90 + angle) if angle < -45 else -angle
            if 0.3 < abs(angle) < 15.0:
                h, w = gray.shape[:2]
                center = (w // 2, h // 2)
                rot = cv2.getRotationMatrix2D(center, angle, 1.0)
                gray = cv2.warpAffine(
                    gray,
                    rot,
                    (w, h),
                    flags=cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_REPLICATE,
                )
    if threshold:
        gray = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            11,
        )

    if grayscale or denoise or contrast or threshold or deskew:
        return Image.fromarray(gray)
    return img


def _reconstruct_text_and_conf(data: dict) -> tuple[str, float | None]:
    """Reconstruct readable lines/paragraphs and mean confidence from ONE image_to_data dict."""
    n = len(data.get("text", []))
    confs: list[float] = []
    paragraphs: dict[tuple[int, int], list[str]] = {}
    lines: dict[tuple[int, int, int], list[str]] = {}
    line_order: list[tuple[int, int, int]] = []
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        try:
            c_val = float(data["conf"][i])
            if c_val >= 0:
                confs.append(c_val)
        except (ValueError, TypeError):
            pass
        blk = int(data.get("block_num", [0] * n)[i])
        par = int(data.get("par_num", [0] * n)[i])
        ln = int(data.get("line_num", [0] * n)[i])
        key = (blk, par, ln)
        if key not in lines:
            lines[key] = []
            line_order.append(key)
        lines[key].append(word)
    for blk, par, ln in line_order:
        line_text = " ".join(lines[(blk, par, ln)])
        paragraphs.setdefault((blk, par), []).append(line_text)
    text = "\n\n".join("\n".join(p_lines) for p_lines in paragraphs.values()).strip()
    mean_conf = round(sum(confs) / len(confs), 1) if confs else None
    return text, mean_conf


def ocr_image_to_text_and_conf(
    pil_img: Image.Image,
    *,
    lang: str,
    settings: Settings,
    preprocess_opts: dict[str, bool] | None = None,
) -> tuple[str, float | None]:
    """Run local Tesseract OCR ONCE and return (text, mean_confidence_0_100)."""
    _cmd, installed_langs, tess_cfg = _configure_tesseract(settings)
    requested = [part.strip() for part in lang.split("+") if part.strip()]
    if not requested:
        requested = ["eng"]
    missing = [code for code in requested if code not in installed_langs]
    if missing:
        raise ValidationError(
            f"OCR language pack(s) not installed: {', '.join(missing)}.",
            code="OCR_LANG_MISSING",
            recovery_hint=f"Available languages: {', '.join(installed_langs)}",
        )

    proc_img = preprocess_image(pil_img, **(preprocess_opts or {}))
    lang_arg = "+".join(requested)

    data = pytesseract.image_to_data(
        proc_img,
        lang=lang_arg,
        config=tess_cfg,
        output_type=pytesseract.Output.DICT,
    )
    return _reconstruct_text_and_conf(data)


def ocr_scan_task(
    job: JobRecord,
    documents: list[DocumentRecord],
    settings: Settings,
    *,
    language: str = "eng",
    export_format: OcrExportFormat = "txt",
    page_range: str | None = None,
    grayscale: bool = False,
    denoise: bool = False,
    contrast: bool = False,
    threshold: bool = False,
    deskew: bool = False,
    output_filename: str | None = None,
) -> None:
    if not documents:
        raise ValidationError("Upload at least one image or PDF document for OCR.")

    _cmd, installed_langs, tess_cfg = _configure_tesseract(settings)
    requested = [part.strip() for part in language.split("+") if part.strip()]
    if not requested:
        requested = ["eng"]
    missing = [code for code in requested if code not in installed_langs]
    if missing:
        raise ValidationError(
            f"OCR language pack(s) not installed: {', '.join(missing)}.",
            code="OCR_LANG_MISSING",
            recovery_hint=f"Available languages: {', '.join(installed_langs)}",
        )
    lang_arg = "+".join(requested)

    prep_opts = {
        "grayscale": grayscale,
        "denoise": denoise,
        "contrast": contrast,
        "threshold": threshold,
        "deskew": deskew,
    }

    primary = documents[0]
    stem = Path(primary.filename).stem
    image_exts = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}

    def _ocr_single_page(
        pno: int,
        orig_img: Image.Image,
        native_text: str | None,
        searchable_doc: pymupdf.Document | None,
        texts_out: list[tuple[int, str]],
        confs_out: list[float],
    ) -> None:
        proc_img: Image.Image | None = None
        try:
            use_prep = any(prep_opts.values())
            if native_text is not None:
                texts_out.append((pno, native_text))
                if searchable_doc is not None:
                    target_img = preprocess_image(orig_img, **prep_opts) if use_prep else orig_img
                    if target_img is not orig_img:
                        proc_img = target_img
                    pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                        target_img, lang=lang_arg, config=tess_cfg, extension="pdf"
                    )
                    one_page = pymupdf.open(stream=pdf_bytes, filetype="pdf")
                    try:
                        searchable_doc.insert_pdf(one_page)
                    finally:
                        one_page.close()
                return

            proc_img = preprocess_image(orig_img, **prep_opts) if use_prep else orig_img
            if searchable_doc is not None:
                # Single Tesseract invocation builds searchable PDF + extractable text layer
                pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                    proc_img, lang=lang_arg, config=tess_cfg, extension="pdf"
                )
                one_page = pymupdf.open(stream=pdf_bytes, filetype="pdf")
                try:
                    page_text = (one_page[0].get_text("text") or "").strip()
                    searchable_doc.insert_pdf(one_page)
                finally:
                    one_page.close()
                texts_out.append((pno, page_text))
            else:
                # Single Tesseract image_to_data invocation extracts BOTH text & confidence
                data = pytesseract.image_to_data(
                    proc_img,
                    lang=lang_arg,
                    config=tess_cfg,
                    output_type=pytesseract.Output.DICT,
                )
                page_text, page_conf = _reconstruct_text_and_conf(data)
                if page_conf is not None:
                    confs_out.append(page_conf)
                texts_out.append((pno, page_text))
        finally:
            if proc_img is not None and proc_img is not orig_img:
                proc_img.close()
            orig_img.close()

    texts: list[tuple[int, str]] = []
    confs: list[float] = []
    searchable_doc = pymupdf.open() if export_format == "pdf" else None
    word_conv_dir: Path | None = None

    try:
        if len(documents) == 1 and primary.extension in {".pdf", ".docx", ".doc"}:
            if primary.is_encrypted:
                raise ValidationError(
                    "Cannot OCR a password-protected PDF.", code="PASSWORD_REQUIRED"
                )
            pdf_path = primary.file_path
            if primary.extension in {".docx", ".doc"}:
                word_conv_dir = job.work_dir / "_ocr_word_conv"
                pdf_path = convert_with_libreoffice(
                    primary.file_path, "pdf", word_conv_dir, settings
                )
                job.warnings.append(
                    f"Word document ({primary.extension.upper()}) rendered via LibreOffice prior "
                    "to OCR. Original Word document is preserved untouched."
                )

            doc = pymupdf.open(str(pdf_path))
            try:
                total = doc.page_count
                selected = (
                    parse_page_selection(page_range, total)
                    if page_range and page_range.strip()
                    else list(range(1, total + 1))
                )
                if len(selected) > settings.max_ocr_pages:
                    raise ValidationError(
                        f"OCR limit is {settings.max_ocr_pages} pages per job; "
                        f"selected {len(selected)}."
                    )
                job.update_progress(
                    status=JobStatus.PROCESSING,
                    stage=f"Running OCR ({lang_arg})",
                    total_pages=len(selected),
                    processed_pages=0,
                )
                # Incremental page-by-page rendering keeps RAM flat even on large scanned PDFs
                for idx, pno in enumerate(selected, start=1):
                    job.check_cancelled()
                    job.update_progress(
                        stage=f"Recognizing page {idx} of {len(selected)} ({lang_arg})"
                    )
                    page = doc[pno - 1]
                    existing_text = (page.get_text("text") or "").strip()
                    has_images = bool(page.get_images(full=False))
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0), alpha=False)
                    pil_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    pix = None
                    native_text = (
                        existing_text
                        if (
                            primary.extension in {".docx", ".doc"}
                            and not has_images
                            and len(existing_text) >= 15
                        )
                        else None
                    )
                    _ocr_single_page(pno, pil_img, native_text, searchable_doc, texts, confs)
                    job.update_progress(processed_pages=idx)
            finally:
                doc.close()
                if word_conv_dir and word_conv_dir.exists():
                    shutil.rmtree(word_conv_dir, ignore_errors=True)
        else:
            job.update_progress(
                status=JobStatus.PROCESSING,
                stage=f"Running OCR ({lang_arg})",
                total_pages=len(documents),
                processed_pages=0,
            )
            for idx, doc_rec in enumerate(documents, start=1):
                job.check_cancelled()
                if doc_rec.extension not in image_exts:
                    raise ValidationError(
                        f"Unsupported input '{doc_rec.filename}' for OCR batch.",
                    )
                job.update_progress(
                    stage=f"Recognizing image {idx} of {len(documents)} ({lang_arg})"
                )
                with Image.open(doc_rec.file_path) as im:
                    ensure_safe_pil_image(im)
                    pil_img = ImageOps.exif_transpose(im).convert("RGB").copy()
                _ocr_single_page(idx, pil_img, None, searchable_doc, texts, confs)
                job.update_progress(processed_pages=idx)

        combined = "\n\n".join(
            f"--- Page {pno} ---\n{txt}" if len(texts) > 1 else txt for pno, txt in texts if txt
        )
        mean_conf = round(sum(confs) / len(confs), 1) if confs else None
        if not combined.strip():
            job.warnings.append("No text was recognized. Check image quality and language pack.")
        if mean_conf is not None and mean_conf < 65:
            job.warnings.append(
                f"Low average OCR confidence ({mean_conf}%). Review recognized text carefully."
            )
        job.warnings.append(
            "OCR accuracy is reduced on handwriting, complex equations, diagrams, and blurry scans."
        )

        job.update_progress(status=JobStatus.FINALIZING, stage="Saving OCR output")
        if export_format == "pdf" and searchable_doc is not None:
            final_name = sanitize_filename(output_filename or f"{stem}_searchable.pdf")
            if not final_name.lower().endswith(".pdf"):
                final_name = sanitize_filename(f"{final_name}.pdf")
            out_path = job.work_dir / final_name
            searchable_doc.save(str(out_path), garbage=3, deflate=True)
            media_type = "application/pdf"
        elif export_format == "docx":
            final_name = sanitize_filename(output_filename or f"{stem}_ocr.docx")
            if not final_name.lower().endswith(".docx"):
                final_name = sanitize_filename(f"{final_name}.docx")
            out_path = job.work_dir / final_name
            docx = DocxDocument()
            for idx, (pno, txt) in enumerate(texts):
                if idx > 0:
                    docx.add_page_break()
                if len(texts) > 1:
                    docx.add_heading(f"Page {pno}", level=2)
                for block in txt.split("\n\n"):
                    if block.strip():
                        docx.add_paragraph(block.strip())
            docx.save(str(out_path))
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        else:
            final_name = sanitize_filename(output_filename or f"{stem}_ocr.txt")
            if not final_name.lower().endswith(".txt"):
                final_name = sanitize_filename(f"{final_name}.txt")
            out_path = job.work_dir / final_name
            out_path.write_text(combined, encoding="utf-8")
            media_type = "text/plain; charset=utf-8"
    finally:
        if searchable_doc is not None:
            searchable_doc.close()

    job.output_path = out_path
    job.output_filename = final_name
    job.output_media_type = media_type
    job.metadata = {
        "language": lang_arg,
        "export_format": export_format,
        "pages_processed": len(texts),
        "average_confidence": mean_conf,
        "word_count": len(combined.split()),
        "char_count": len(combined),
        "preview_text": combined[:20000],
        "preview_truncated": len(combined) > 20000,
        "original_size_bytes": sum(d.size_bytes for d in documents),
        "output_size_bytes": out_path.stat().st_size,
    }
