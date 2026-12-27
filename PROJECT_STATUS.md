# PROJECT_STATUS.md — DocMorph

_Last updated: 2026-12-27 (Phase 3D.4 completed & verified — 40/40 tests green)_

## Current Phase
- **Phase 3D.4 — Simplify Smart Replace & Defer Image OCR Edit** (Completed & Verified — stopped for user manual testing before Phase 3E)
- **Next milestone:** Wait for user approval to begin **Phase 3E** (final integration, regression polish, UI consistency & verified compatibility matrix).

## Feature Status Matrix (12 / 12 Live!)
| # | Feature | Formats Verified | Engine | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Smart Replace *(Unified 3-Feature Workspace)* | `.pdf`, `.docx`, `.doc` | Single-upload orchestrator: **Text Replace**, **Smart Dates** (`DD/MM/YYYY`, leap-year validation, calendar picker), and **Page Numbers** (PDF margin-band / native Word `PAGE` fields) | **Live** |
| 2 | Extract Text | `.pdf`, `.docx`, `.doc`, `.txt`, `.md` | Modes A, B (OCR), C | **Live** |
| 3 | OCR Scanner | `.pdf`, **`.docx`**, `.doc`, `.png`, `.jpg`, `.tiff`, `.webp` | Tesseract (`eng`, `hin`, `guj`) + LO + OpenCV | **Live** |
| 4 | Remove Pages | `.pdf`, `.docx`, `.doc` | PyMuPDF + LO (explicit PDF export) | **Live** |
| 5 | Merge Documents | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | PyMuPDF + LO mixed merge | **Live** |
| 6 | Split Documents | `.pdf`, `.docx`, `.doc` | 6 modes + ZIP export | **Live** |
| 7 | Convert Files | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | `pdf2docx`, LO, PyMuPDF, Pillow, ReportLab | **Live** |
| 8 | Compress Documents | `.pdf`, `.docx`, `.doc`, `.png`, `.jpg`, `.webp` | PyMuPDF + Pillow (NO Ghostscript) | **Live** |
| 9 | Organize Documents | `.pdf`, `.docx`, `.doc` | Reorder, rotate, duplicate, blank + undo/redo | **Live** |
| 10 | Extract Images | `.pdf`, `.docx`, `.doc` | Native raster + `word/media/*` + SHA-256 dedupe | **Live** |
| 11 | Add Watermark | `.pdf`, `.docx`, `.doc`, `.png`/`.jpg` mark | ReportLab overlay + PyMuPDF | **Live** |
| 12 | Live Document Preview | `.pdf`, `.docx`, `.doc` | Locally bundled PDF.js + LO temp PDF | **Live** |

## External Dependencies
| Dependency | Status | Notes |
| :--- | :--- | :--- |
| Tesseract OCR | **Installed & verified** (`5.4.0.20240606`) | `eng`, `guj`, `hin`, `osd`, `pdf.ttf`, `configs`, `tessconfigs` in `%LOCALAPPDATA%\DocMorph\tessdata` |
| LibreOffice | **Installed & verified** (`26.8.4.1`) | Isolated temp profile headless conversion |
| Ghostscript | Not installed | Intentionally excluded per user decision |

## Recorded Limitations (For Final Release Improvements)
- **Word preview formatting differences:** LibreOffice conversion to temporary PDF may shift pagination, fonts, or complex SmartArt/macros compared to Microsoft Word.
- **Non-Latin `TXT/MD → PDF` rendering:** ReportLab currently uses standard Helvetica, so Hindi/Gujarati/non-Latin characters in `TXT/MD → PDF` render as `?`. (Embedding Noto Sans / TTF fonts is recommended in final polish.)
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
