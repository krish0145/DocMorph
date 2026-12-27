"""Reproducible synthetic performance benchmark for DocMorph Phase 4.

Measures real wall-clock duration, peak Python memory (tracemalloc), and temp disk
usage using synthetic PDF, DOCX, and image fixtures (zero private documents).
"""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pymupdf
from docx import Document as DocxDocument
from PIL import Image, ImageDraw, ImageFont

# Allow running from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.core.document_store import DocumentRecord  # noqa: E402
from app.core.job_manager import JobRecord  # noqa: E402
from app.services.ocr_service import ocr_scan_task  # noqa: E402
from app.services.page_remover import remove_pages_task  # noqa: E402
from app.services.pdf_compressor import compress_document_task  # noqa: E402
from app.services.pdf_merger import merge_pdfs_task  # noqa: E402
from app.services.pdf_splitter import split_pdf_task  # noqa: E402
from app.services.smart_replace_workspace import apply_unified_workspace_task  # noqa: E402


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _make_pdf(path: Path, pages: int) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        pg = doc.new_page(width=595, height=842)
        pg.insert_text(
            (72, 90),
            f"DocMorph Synthetic Report — Page {i + 1}\n"
            f"Owner: Rahul Sharma | Roll: 2400112001 | Date: 15/06/2025\n"
            + ("Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 6),
            fontsize=11,
        )
    doc.save(str(path), deflate=True)
    doc.close()
    return path


def _make_docx(path: Path, sections: int = 40) -> Path:
    doc = DocxDocument()
    doc.sections[0].header.paragraphs[0].text = "Template Owner: Rahul Sharma"
    for i in range(sections):
        doc.add_heading(f"Section {i + 1}", level=2)
        doc.add_paragraph(
            "Assigned to Rahul Sharma (Roll 2400112001) on 15/06/2025. "
            "Synthetic content for repeatable Phase 4 performance benchmarking."
        )
    doc.save(str(path))
    return path


def _make_high_entropy_png(path: Path, size: int = 1800) -> Path:
    rng = np.random.default_rng(42)
    # Mix smooth gradients + subtle noise so JPEG actually compresses well
    yy, xx = np.mgrid[0:size, 0:size]
    base = np.stack(
        [
            ((xx / size) * 255).astype(np.uint8),
            ((yy / size) * 255).astype(np.uint8),
            (((xx + yy) / (2 * size)) * 255).astype(np.uint8),
        ],
        axis=-1,
    )
    noise = rng.integers(0, 12, size=base.shape, dtype=np.uint8)
    arr = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    Image.fromarray(arr).save(path, format="PNG")
    return path


def _make_scanned_pdf(path: Path, pages: int = 4) -> Path:
    doc = pymupdf.open()
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 34)
    except Exception:
        font = ImageFont.load_default()
    for i in range(pages):
        im = Image.new("RGB", (1200, 500), color="white")
        draw = ImageDraw.Draw(im)
        draw.text((60, 80), f"DocMorph OCR Benchmark Page {i + 1}", fill="black", font=font)
        draw.text((60, 160), "Sample line for repeatable Tesseract speed test.", fill="black", font=font)
        draw.text((60, 240), "Date: 25/12/2026   Ref: DM-BENCH-2026", fill="black", font=font)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        pg = doc.new_page(width=600, height=250)
        pg.insert_image(pg.rect, stream=buf.getvalue())
    doc.save(str(path), deflate=True)
    doc.close()
    return path


def _doc_rec(path: Path, ext: str, media: str, pages: int = 0) -> DocumentRecord:
    return DocumentRecord(
        document_id=f"bench_{path.stem}",
        session_owner="bench",
        filename=path.name,
        extension=ext,
        media_type=media,
        file_path=path,
        work_dir=path.parent,
        size_bytes=path.stat().st_size,
        page_count=pages,
    )


def _measure(label: str, fn, job_dir: Path) -> dict:
    job_dir.mkdir(parents=True, exist_ok=True)
    tracemalloc.start()
    t0 = time.perf_counter()
    job = fn(job_dir)
    elapsed = time.perf_counter() - t0
    _curr, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    disk_bytes = _dir_size_bytes(job_dir)
    out_bytes = job.output_path.stat().st_size if job.output_path and job.output_path.exists() else 0
    row = {
        "label": label,
        "duration_s": round(elapsed, 3),
        "peak_py_mb": round(peak / (1024 * 1024), 2),
        "temp_disk_mb": round(disk_bytes / (1024 * 1024), 2),
        "output_mb": round(out_bytes / (1024 * 1024), 2),
    }
    print(
        f"{row['label']:<42} | {row['duration_s']:>7.3f}s | "
        f"py_peak {row['peak_py_mb']:>6.2f} MB | disk {row['temp_disk_mb']:>6.2f} MB | "
        f"out {row['output_mb']:>6.2f} MB"
    )
    return row


def main() -> None:
    root = Path(tempfile.mkdtemp(prefix="docmorph_bench_"))
    settings = Settings(env="bench", temp_dir=str(root / "runtime"))
    print(f"CPU count: {os.cpu_count()} | Runtime max_workers: {settings.max_workers}")
    print("-" * 105)
    try:
        # Fixtures
        pdf_100 = _make_pdf(root / "p100.pdf", 100)
        pdf_500 = _make_pdf(root / "p500.pdf", 500)
        pdf_1000 = _make_pdf(root / "p1000.pdf", 1000)
        pdf_2000 = _make_pdf(root / "p2000.pdf", 2000)
        docx_40 = _make_docx(root / "d40.docx", 40)
        big_png = _make_high_entropy_png(root / "big.png", 1800)
        scan_4 = _make_scanned_pdf(root / "scan4.pdf", 4)

        d100 = _doc_rec(pdf_100, ".pdf", "application/pdf", 100)
        d500 = _doc_rec(pdf_500, ".pdf", "application/pdf", 500)
        d1000 = _doc_rec(pdf_1000, ".pdf", "application/pdf", 1000)
        d2000 = _doc_rec(pdf_2000, ".pdf", "application/pdf", 2000)
        ddocx = _doc_rec(
            docx_40,
            ".docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            0,
        )
        dpng = _doc_rec(big_png, ".png", "image/png", 1)
        dscan4 = _doc_rec(scan_4, ".pdf", "application/pdf", 4)

        # Benchmarks
        def _sr_pdf(doc, jdir):
            j = JobRecord(job_id="j", session_owner="bench", operation="sr", work_dir=jdir)
            apply_unified_workspace_task(
                j,
                doc,
                settings,
                text_rules=[
                    {"rule_id": "t1", "find_text": "Rahul Sharma", "replace_text": "Aarav Patel"}
                ],
                date_rules=[{"rule_id": "d1", "old_date": "15/06/2025", "new_date": "29/02/2024"}],
                excluded_match_ids=[],
                page_numbers={
                    "enabled": True,
                    "mode": "add",
                    "fmt": "page_x_of_y",
                    "start_number": 1,
                    "position": "footer",
                    "alignment": "center",
                },
            )
            return j

        _measure("Smart Replace PDF 100p (Text+Date+Page#)", lambda jd: _sr_pdf(d100, jd), root / "j_sr100")
        _measure("Smart Replace PDF 500p (Text+Date+Page#)", lambda jd: _sr_pdf(d500, jd), root / "j_sr500")
        _measure("Smart Replace DOCX 40s (Text+Date+Page#)", lambda jd: _sr_pdf(ddocx, jd), root / "j_srdocx")

        def _rem(doc, jdir, pages):
            j = JobRecord(job_id="j", session_owner="bench", operation="rem", work_dir=jdir)
            remove_pages_task(j, doc, settings=settings, pages_to_remove=pages)
            return j

        _measure("Remove Pages PDF 1000p (drop 10)", lambda jd: _rem(d1000, jd, list(range(1, 11))), root / "j_rem1000")
        _measure("Remove Pages PDF 2000p (drop 20)", lambda jd: _rem(d2000, jd, list(range(1, 21))), root / "j_rem2000")

        def _split(doc, jdir):
            j = JobRecord(job_id="j", session_owner="bench", operation="split", work_dir=jdir)
            split_pdf_task(j, doc, settings=settings, mode="every_n", every_n=250)
            return j

        _measure("Split PDF 1000p (every 250p -> ZIP)", lambda jd: _split(d1000, jd), root / "j_spl1000")

        def _merge(jdir):
            j = JobRecord(job_id="j", session_owner="bench", operation="merge", work_dir=jdir)
            merge_pdfs_task(j, [d100, ddocx, dpng], settings=settings)
            return j

        _measure("Mixed Merge (100p PDF + 40s DOCX + PNG)", _merge, root / "j_merge")

        def _comp(doc, jdir):
            j = JobRecord(job_id="j", session_owner="bench", operation="comp", work_dir=jdir)
            compress_document_task(j, doc, settings, preset="balanced")
            return j

        _measure("Compress PNG 1800x1800 (balanced)", lambda jd: _comp(dpng, jd), root / "j_cpng")

        def _ocr(doc, jdir, fmt):
            j = JobRecord(job_id="j", session_owner="bench", operation="ocr", work_dir=jdir)
            ocr_scan_task(j, [doc], settings, language="eng", export_format=fmt)
            return j

        _measure("OCR 4-page scanned PDF -> TXT", lambda jd: _ocr(dscan4, jd, "txt"), root / "j_ocrtxt")
        _measure("OCR 4-page scanned PDF -> Searchable PDF", lambda jd: _ocr(dscan4, jd, "pdf"), root / "j_ocrpdf")

        # Streaming chunked copy baseline (50 MB synthetic payload)
        big_bin = root / "fifty_mb.bin"
        chunk = os.urandom(1024 * 1024)
        t0 = time.perf_counter()
        with big_bin.open("wb") as f:
            for _ in range(50):
                f.write(chunk)
        copy_target = root / "fifty_mb_copy.bin"
        tracemalloc.start()
        t_cp = time.perf_counter()
        with big_bin.open("rb") as src, copy_target.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
        dt_cp = time.perf_counter() - t_cp
        _, pk_cp = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(
            f"{'50 MiB streamed disk copy (1 MiB buf)':<42} | {dt_cp:>7.3f}s | "
            f"py_peak {pk_cp / (1024 * 1024):>6.2f} MB | disk {50.00:>6.2f} MB | "
            f"out {copy_target.stat().st_size / (1024 * 1024):>6.2f} MB"
        )
        print("-" * 105)
        print(f"50 MiB fixture sizes: p100={pdf_100.stat().st_size/1024:.1f}KB, "
              f"p500={pdf_500.stat().st_size/1024:.1f}KB, "
              f"p1000={pdf_1000.stat().st_size/1024:.1f}KB, "
              f"p2000={pdf_2000.stat().st_size/1024:.1f}KB, "
              f"png={big_png.stat().st_size/1024:.1f}KB")
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
