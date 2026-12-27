# DocMorph v1.0.0 — Draft Release Notes

> **Status:** DRAFT — awaiting final manual approval, screenshots, and tag creation. Do not publish yet.

## Overview
**DocMorph — Smart Document Toolkit** is a free, local-first, privacy-focused, open-source (`AGPL-3.0-or-later`) document-processing web app built with React, TypeScript, Vite, Tailwind CSS, PDF.js, FastAPI, and Python. Run it completely offline on your own computer with zero accounts, zero subscriptions, zero paid APIs, and zero tracking.

## All 12 Tools Included
1. **Smart Replace *(Flagship 3-Tab Workspace)*** — Single-upload workspace combining **Text Replace** (true PDF content removal & OOXML run-preserving DOCX edits), **Smart Dates** (`DD/MM/YYYY` validation, leap years, calendar picker, format preservation), and **Page Numbers** (PDF margin-band redaction & native Word `PAGE`/`NUMPAGES` XML fields), with Undo/Redo, conflict detection, match review, and byte-for-byte no-op preservation.
2. **Extract Text** — Modes A (Text Only), B (Text + OCR), and C (Text + Images ZIP with JSON manifest).
3. **OCR Scanner** — Local Tesseract OCR supporting English (`eng`), Hindi (`hin`), and Gujarati (`guj`) across PDF, DOCX, DOC, and images with TXT, DOCX, and Searchable PDF exports.
4. **Remove Pages** — Visual thumbnails, range expressions, odd/even/invert, blank-page detection, zero-page guard.
5. **Merge Documents** — Mixed-format merge (PDF, DOCX, DOC, TXT, MD, images) up to 50 files.
6. **Split Documents** — 6 split modes with individual PDF or ZIP export.
7. **Convert Files** — PDF, DOCX, DOC, TXT, MD, and image conversions plus properly shaped Hindi/Gujarati Unicode `TXT/MD → PDF` via LibreOffice/HarfBuzz.
8. **Compress Documents** — Ghostscript-free compression with honest `no_savings` byte-for-byte fallback.
9. **Organize Documents** — Reorder, rotate, duplicate, reverse, insert blank pages, with undo/redo.
10. **Extract Images** — Native PDF/DOCX/DOC raster extraction with SHA-256 deduplication and JSON manifest.
11. **Add Watermark** — Text (centered/tiled) and PNG/JPG image watermarks.
12. **Live Document Preview** — Locally bundled PDF.js viewer with zoom, fit width/page, thumbnails, text search, fullscreen, and before/after comparison.

## Performance Highlights (Phase 4 Benchmarks)
Measured via `scripts/benchmark_phase4.py` on Windows 11 (12 CPUs, no GPU, no Ghostscript):
- Searchable PDF OCR (4p): `2.650s → 1.158s` (**2.29× faster**)
- TXT OCR (4p): `1.751s → 1.202s` (**1.46× faster**)
- Split PDF 1,000p → ZIP temp disk: `0.53 MB → 0.07 MB` (**-86.8%**)
- Smart Replace PDF 500p temp disk: `0.76 MB → 0.26 MB` (**-65.8%**)
- Mixed Merge temp disk: `0.60 MB → 0.35 MB` (**-41.7%**)
- Remove Pages PDF 2,000p: `1.553s` (`0.09 MB` Python RAM)

## Security & Privacy Highlights (Phase 5 / 5.1)
- 100% local processing (`127.0.0.1` binding), zero external APIs, zero analytics/CDNs.
- Strict upload validation, magic-byte checks, DOCX ZIP-bomb/path-traversal/VBA-macro rejection, `100% shell=False` subprocesses, `TrustedHostMiddleware`, CORS allowlist, HTTP security headers, and session isolation.
- `npm audit`: **`0 vulnerabilities`** (`react-router-dom@7.18.8`).
- `pip-audit`: reduced from `195` → **`1`** unpatched upstream advisory (`pillow 13.0.0`, `CVE-2026-137940`, strictly in unused `PIL.ImageMath`).
- Test suite: **`65/65` backend tests passing**, `ruff` clean, frontend typecheck & production build green.

## Requirements
- Python `3.12+`, Node.js `20+` (`20` or `22+` LTS)
- Optional (recommended): **Tesseract OCR** (`eng`, `hin`, `guj`) and **LibreOffice**

## Known Limitations & Disclosures
- **LibreOffice vs Microsoft Word:** Rendered previews/conversions may differ slightly in tab stops, font metrics, or pagination compared to MS Word. Original `.docx` header alignment XML is preserved intact on Smart Replace.
- **Configured vs verified workload limits:** `2,000` PDF pages tested synthetically via Remove Pages (`1.553s`). Full `500 MiB` upload, `1 GiB` combined merge, `50`-file merge, and `500`-page OCR CPU ceilings are configured limits, not full-scale verified runs.
- **OCR accuracy:** Lower on handwriting, complex equations, diagrams, or noisy/low-contrast scans.
- **Remaining upstream advisory:** `pillow 13.0.0` `CVE-2026-137940` has no upstream fix yet (`PIL.ImageMath` unused in DocMorph).
- **Temp deletion:** Standard OS file deletion (`shutil.rmtree`), not forensic zero-overwrite disk erasure.
- **Restarts:** In-memory upload, document, and job records reset on backend restart (orphaned temp files are pruned automatically on startup).
- **Deferred feature:** Experimental **Image OCR Edit** is deferred to a future release (preserved in Git history at `15bad28`, `888e1f9`, `af0f3ac`).
- **Linux/macOS scripts:** `setup.sh` / `start.sh` are provided unverified on Unix hosts; Windows scripts are verified on Windows 11.

## License
GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`). See `LICENSE` and `THIRD_PARTY_LICENSES.md`.
