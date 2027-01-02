# PROJECT_STATUS.md — DocMorph

_Last updated: 2027-01-02 (Phase 7I final public launch closure on `feature/cloud-deployment`; local commit only; `v1.0.0` release untouched)_

## Current Phase
- **Published Release:** `v1.0.0` on `main` (tag `cbba88b`, untouched)
- **Live Public Cloud Demo:** [https://docmorph-992a.onrender.com/](https://docmorph-992a.onrender.com/) (Render Free tier, ₹0, all 12 tools publicly accessible without access token; `/api/v1/health` returns minimized `{"status":"ok","app":"DocMorph","version":"1.0.0"}`)
- **Active Feature Branch:** `feature/cloud-deployment` — **Phase 7I Complete (local commit, awaiting approval to push)** (`Cloud Docker Validation` Run #9 on `1c4e70d` **passed**; updated `README.md` with Live Demo/limits/privacy/cold-starts; audited & fixed remaining local-only copy and dynamic merge limits in `DocMorphLogo.tsx`, `tools.ts`, `HomePage.tsx`, `OcrScannerPage.tsx`, `ExtractTextPage.tsx`, `CompressDocumentsPage.tsx`, `MergePdfPage.tsx`; flagged outdated live `DOCMORPH_SOURCE_URL=https://github.com/krish0145/DocMorph/tree/4f8539c` in Render env vars — **must be updated in Render Dashboard by owner**; **`90/90` pytest green**, `ruff` clean, `pip check` clean, frontend build `6.32s`, `npm audit` 0, `pip-audit` 1 unpatched upstream `CVE-2026-137940`). See [CLOUD_SECURITY_REPORT.md](CLOUD_SECURITY_REPORT.md) and [RENDER_DEPLOYMENT_GUIDE.md](RENDER_DEPLOYMENT_GUIDE.md).
- **Visual assets:** 8 real high-resolution synthetic screenshots saved under `docs/screenshots/` and embedded in `README.md`.
- **Security report:** See [SECURITY_REPORT.md](SECURITY_REPORT.md) and [CLOUD_SECURITY_REPORT.md](CLOUD_SECURITY_REPORT.md).
- **Performance report:** See [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md).

## Verified 12-Tool Compatibility Matrix
| # | Tool | Native Inputs | Converted Inputs | Outputs | Engine | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Smart Replace *(3-Feature Workspace)* | `.pdf`, `.docx` | `.doc` → `.docx` | `.pdf` / `.docx` | Text Replace, Smart Dates (`DD/MM/YYYY`), Page Numbers | **Live** |
| 2 | Extract Text | `.pdf`, `.docx`, `.txt`, `.md` | `.doc` | `.txt`, `.md`, `.docx`, `.zip` | Modes A, B (OCR), C | **Live** |
| 3 | OCR Scanner | — | `.pdf`, `.docx`, `.doc`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff` | `.txt`, `.docx`, searchable `.pdf` | Tesseract (`eng`, `hin`, `guj`) + LO + OpenCV | **Live** |
| 4 | Remove Pages | `.pdf` | `.docx`, `.doc` → `.pdf` | `.pdf` | PyMuPDF + LO (explicit PDF export) | **Live** |
| 5 | Merge Documents | `.pdf` | `.docx`, `.doc`, `.txt`, `.md`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff` | `.pdf` | PyMuPDF + LO mixed merge | **Live** |
| 6 | Split Documents | `.pdf` | `.docx`, `.doc` → `.pdf` | `.pdf`, `.zip` | 6 modes + ZIP export | **Live** |
| 7 | Convert Files | `.pdf`, `.txt`, `.md`, images | `.docx`, `.doc` (LO) + Unicode `TXT/MD → PDF` (LO/HarfBuzz) | `.pdf`, `.docx`, `.txt`, `.md`, `.png`, `.jpg`, `.webp`, `.zip` | `pdf2docx`, LO, PyMuPDF, Pillow, ReportLab | **Live** |
| 8 | Compress Documents | `.pdf`, `.docx`, `.png`, `.jpg`, `.jpeg`, `.webp` | `.doc` → `.docx`/`.pdf` | matches input (or `.pdf`/`.docx`) | PyMuPDF + Pillow (NO Ghostscript) | **Live** |
| 9 | Organize Documents | `.pdf` | `.docx`, `.doc` → `.pdf` | `.pdf` | Reorder, rotate, duplicate, blank + undo/redo | **Live** |
| 10 | Extract Images | `.pdf`, `.docx` | `.doc` → `.docx` | `.png`, `.jpg`, `.zip` | Native raster + `word/media/*` + SHA-256 dedupe | **Live** |
| 11 | Add Watermark | `.pdf` | `.docx`, `.doc` → `.pdf` | `.pdf` | ReportLab overlay + PyMuPDF (`.png`/`.jpg` mark) | **Live** |
| 12 | Live Document Preview | `.pdf`, `.txt`, `.md`, images | `.docx`, `.doc` → temp `.pdf` | Read-only preview | Locally bundled PDF.js + LO | **Live** |

## External Dependencies
| Dependency | Status | Notes |
| :--- | :--- | :--- |
| Tesseract OCR | **Installed & verified** (`5.4.0.20240606`) | `eng`, `guj`, `hin`, `osd`, `pdf.ttf`, `configs`, `tessconfigs` in `%LOCALAPPDATA%\DocMorph\tessdata` |
| LibreOffice | **Installed & verified** (`26.8.4.1`) | Isolated temp profile headless conversion |
| Ghostscript | Not installed | Intentionally excluded per user decision |

## Recorded Limitations (For Final Release Improvements)
- **Word preview formatting differences:** LibreOffice conversion to temporary PDF may shift pagination, fonts, or tab stops compared to Microsoft Word. Verified by automated XML regression test that Smart Replace preserves DOCX header `<w:jc>` alignment and run formatting intact in exported `.docx` files.
- **Unicode `TXT/MD → PDF` rendering (Resolved with LibreOffice):** When LibreOffice is installed, non-Latin text (Hindi, Gujarati, etc.) routes through isolated LibreOffice/HarfBuzz HTML→PDF rendering for properly shaped, searchable Unicode PDFs using system/Noto Indic fonts without redistributing proprietary fonts. Without LibreOffice, ReportLab Helvetica fallback warns clearly.
- **Dynamic Word pagination:** Page-based operations on `.docx`/`.doc` (`Remove`, `Split`, `Organize`, `Watermark`) export **explicit PDFs**.
- **OCR limitations:** Handwriting, complex equations, blurry scans, and heavy backgrounds reduce OCR accuracy.
- **Ghostscript-free compression:** Relies on PyMuPDF object optimization + Pillow JPEG recompression; vector-heavy or already-compressed PDFs return the original file untouched (`no_savings: true`).
- **Tesseract `pdf.ttf` note:** User-local `tessdata` directories must contain `pdf.ttf`, `configs/`, and `tessconfigs/` for searchable PDF export.
- **In-memory registries:** Upload, document, and job records reset on backend restart.

## Deferred Future Features (Preserved in Git History)
- **Image OCR Edit (inside Smart Replace):** Removed from the active release in Phase 3D.4 after manual testing showed font/color/background matching and UX did not yet meet DocMorph quality standards. Standalone OCR Scanner, Extract Text Mode B, and Extract Images remain **100% live**.
  - **Preserved Git commits:**
    - `15bad28` — Initial `backend/app/services/image_text_editor.py` and `frontend/src/components/smart-replace/ImageOcrEditPanel.tsx`
    - `888e1f9` — Document-level image discovery, shared-image tracking, and automated sensitivity blocking in `smart_replace_workspace.py`
    - `af0f3ac` — Line/phrase OCR region grouping with wide-gap splitting and focused review UI
  - **How to restore later (reference only):**
    - `git show af0f3ac:backend/app/services/smart_replace_workspace.py`
    - `git show 888e1f9:backend/app/services/image_text_editor.py`
    - `git show af0f3ac:frontend/src/pages/tools/SmartReplacePage.tsx`
    - `git show 15bad28:frontend/src/components/smart-replace/ImageOcrEditPanel.tsx`
