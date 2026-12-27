# PROJECT_STATUS.md — DocMorph

_Last updated: 2026-12-27 (Phase 3D.1 completed & verified — 37/37 tests green)_

## Current Phase
- **Phase 3D.1 — Smart Replace Unified Workspace** (Completed & Verified — stopped for manual testing before Phase 3E)
- **Next milestone:** Wait for user manual testing approval to begin **Phase 3E** (final integration, regression polish, UI consistency & verified compatibility matrix).

## Feature Status Matrix (12 / 12 Live!)
| # | Feature | Formats Verified | Engine | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Smart Replace *(Unified Workspace)* | `.pdf`, `.docx`, `.doc`, images | Single-upload orchestrator combining Text + Dates + Page Numbers + Document Image OCR w/ sensitivity block & shared-image protection | **Live** |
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
