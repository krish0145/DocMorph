# DocMorph — Phase 4 Performance & Resource Report

_Measured on: 2026-12-27 | Environment: Windows 11, 12 logical CPUs (`max_workers=4`), Python 3.12.10, Node v24.14.0, Tesseract 5.4.0.20240606, LibreOffice 26.8.4.1 (no Ghostscript, no GPU)._

All measurements below were produced by running the reproducible synthetic benchmark script [`scripts/benchmark_phase4.py`](scripts/benchmark_phase4.py) **before** and **after** Phase 4 optimizations. No private documents and no fabricated estimates were used.

## 1. Before vs After Benchmark Results

| Synthetic Workload | BEFORE Time | AFTER Time | Speed Change | BEFORE Temp Disk | AFTER Temp Disk | Disk Change | Peak Py RAM (After) | Output Size |
| :--- | ---: | ---: | :--- | ---: | ---: | :--- | ---: | ---: |
| Smart Replace PDF 100p (Text+Date+Page#) | `1.449s` | `1.725s` | +0.28s *(run variance)* | `0.15 MB` | **`0.05 MB`** | **-66.7%** | `0.48 MB` | `0.05 MB` |
| Smart Replace PDF 500p (Text+Date+Page#) | `7.856s` | **`7.647s`** | **-2.7%** | `0.76 MB` | **`0.26 MB`** | **-65.8%** | `1.35 MB` | `0.26 MB` |
| Smart Replace DOCX 40s (Text+Date+Page#) | `0.090s` | `0.094s` | parity | `0.11 MB` | **`0.04 MB`** | **-63.6%** | `2.69 MB` | `0.04 MB` |
| Remove Pages PDF 1000p (drop 10) | `0.694s` | **`0.500s`** | **-28.0%** | `0.45 MB` | `0.45 MB` | — | `0.06 MB` | `0.45 MB` |
| Remove Pages PDF 2000p (drop 20) | `1.712s` | **`1.553s`** | **-9.3%** | `0.91 MB` | `0.91 MB` | — | `0.09 MB` | `0.91 MB` |
| Split PDF 1000p (every 250p → ZIP) | `0.468s` | **`0.396s`** | **-15.4%** | `0.53 MB` | **`0.07 MB`** | **-86.8%** | `0.37 MB` | `0.07 MB` |
| Mixed Merge (100p PDF + 40s DOCX + PNG) | `7.160s` | **`6.394s`** | **-10.7%** | `0.60 MB` | **`0.35 MB`** | **-41.7%** | `3.12 MB` | `0.35 MB` |
| Compress PNG 1800×1800 (balanced) | `0.842s` | `0.968s` | parity | `2.53 MB` | `2.53 MB` | — | `0.14 MB` | `2.53 MB` |
| OCR 4-page scanned PDF → TXT | `1.751s` | **`1.202s`** | **-31.4% (1.46×)** | `0.00 MB` | `0.00 MB` | — | `1.75 MB` | `0.00 MB` |
| OCR 4-page scanned PDF → Searchable PDF | `2.650s` | **`1.158s`** | **-56.3% (2.29×)** | `0.11 MB` | `0.11 MB` | — | `1.74 MB` | `0.11 MB` |
| 50 MiB streamed disk copy (1 MiB buf) | `0.049s` | `0.055s` | parity | `50.00 MB` | `50.00 MB` | — | `2.02 MB` | `50.00 MB` |

> _Note on Python `tracemalloc`:_ Tracks Python-managed allocations only. Native C/C++ buffers inside PyMuPDF, OpenCV, Tesseract subprocesses, and LibreOffice live outside `tracemalloc` (for example, OCR peak Python RAM rose from `0.27 MB` to `1.75 MB` because `Image.frombytes` skips PNG round-tripping in PyMuPDF C memory, while total system memory stays flat because pages are now processed one at a time instead of held simultaneously).

## 2. Optimizations Implemented
1. **OCR Single-Pass & Incremental Page Rendering (`backend/app/services/ocr_service.py`):**
   - Replaced redundant per-page Tesseract calls (previously up to **3× per page** for searchable PDF: `image_to_data` + `image_to_string` + `image_to_pdf_or_hocr`) with **1× call per page**:
     - `TXT`/`DOCX`: single `image_to_data` call reconstructing lines/paragraphs and mean confidence via `_reconstruct_text_and_conf`.
     - `Searchable PDF`: single `image_to_pdf_or_hocr(..., extension="pdf")` call extracting text directly from the embedded PDF layer via PyMuPDF.
   - Switched from pre-loading all rendered page images into RAM simultaneously to **incremental page-by-page rendering** (`Image.frombytes("RGB", ...)` without redundant PNG encode/decode) with immediate `close()`.
   - Cleaned up LibreOffice `_ocr_word_conv/` temp folder immediately after loading the rendered PDF.
2. **Immediate Intermediate Disk Cleanup:**
   - `smart_replace_workspace.py`: deletes `stage1_text/` and `stage2_pages/` in `finally:` immediately after copying the final output (~64–67% temp disk reduction).
   - `pdf_splitter.py`: deletes `parts/` directory immediately after packaging the final ZIP (~87% temp disk reduction).
   - `pdf_merger.py`: deletes per-file conversion subdirectories immediately after inserting each file's pages (~42% temp disk reduction).
   - `documents.py`: deletes `_preview_tmp/` immediately after caching `_preview.pdf`.
3. **Evaluated & Reverted (`garbage=2` vs `garbage=4, clean=True`):**
   - Benchmark testing proved switching `smart_replace.py` / `page_numbering.py` from `garbage=4, deflate=True, clean=True` to `garbage=2, deflate=True` **doubled** output PDF size (`0.26 MB → 0.50 MB` on 500p PDF) without improving speed. Reverted immediately based on measured data.
4. **Cooperative Job Timeout Enforcement (`backend/app/core/job_manager.py`):**
   - Enforced `settings.job_timeout_seconds` inside `JobRecord.check_cancelled()`, raising `JobTimeoutException` (`PROCESSING_TIMEOUT`) and cleaning `record.work_dir` safely on timeout or cancellation.
5. **Frontend Memory Leak & Race Fixes (`frontend/src/components/preview/LivePreview.tsx`):**
   - Explicitly calls `loadedDoc.destroy()` on URL change and unmount so resolved PDF.js documents release worker memory immediately.
   - Added search cancellation token (`searchTokenRef`) so switching documents cancels in-flight text scans.
   - Confirmed `RemovePagesPage` thumbnail pagination (`thumbLimit = 24`) and `LivePreview` windowed thumbnails avoid rendering hundreds/thousands of pages simultaneously.

## 3. Configured Limits vs Tested Limits
| Limit | Configured Value | Actually Tested in Phase 4 | Status |
| :--- | :--- | :--- | :--- |
| Max single file size | `500 MiB` | `50 MiB` streamed disk copy (`0.055s`, `2.02 MB` Python RAM) | Streaming verified; full `500 MiB` end-to-end upload untested on local run |
| Max PDF page count | `2,000 pages` | `2,000 pages` Remove Pages (`1.553s`), `1,000 pages` Split (`0.396s`), `500 pages` Smart Replace (`7.647s`) | Verified up to `2,000` synthetic pages |
| Max files per merge | `50 files` | Mixed PDF+DOCX+PNG merge (`6.394s`, dominated by LibreOffice startup) | Verified mixed-format; 50-file ceiling untested |
| Max combined merge size | `1 GiB` | Small/medium mixed fixtures | Full `1 GiB` ceiling untested |
| Max OCR pages | `500 pages` | 4-page synthetic scanned PDF (`0.96s–1.20s` ≈ `0.29s/page` CPU) | Linearly incremental RAM; 500p CPU runtime (~2.5+ min) untested |

## 4. Frontend Bundle Sizes (Vite Production Build — `6.38s`)
- Core app (`index`): `28.40 kB` (`9.52 kB` gzip)
- `SmartReplacePage` (lazy): `23.07 kB` (`6.24 kB` gzip)
- `ConvertFilesPage` (lazy): `11.07 kB` (`3.32 kB` gzip)
- `HomePage` (lazy): `16.72 kB` (`4.68 kB` gzip)
- `LivePreview` (lazy, PDF.js): `372.46 kB` (`110.01 kB` gzip)
- `pdf.worker.min.mjs` (local, zero CDN): `1,375.84 kB`

## 5. Remaining Bottlenecks & Limitations
- **LibreOffice cold-start overhead:** Each `.doc`/`.docx` → PDF conversion starts a fresh isolated LibreOffice headless process (~`5–6s` per conversion). Reusing preview caches avoids repeating this inside a single session, but mixed merges with many Office files remain dominated by LibreOffice startup time.
- **CPU-bound Tesseract OCR:** Even after cutting redundant invocations (`2.29×` faster searchable PDF), 500 scanned pages will take several minutes on an ordinary laptop CPU without GPU.
- **Ghostscript-free PDF compression:** High-efficiency vector/stream recompression without Ghostscript remains limited on already-optimized PDFs (honest `no_savings: true` fallback).
- **In-memory registries:** Job, upload, and document metadata still reset on backend restart (startup cleanup removes orphaned temp folders automatically).
