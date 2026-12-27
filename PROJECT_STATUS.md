# PROJECT_STATUS.md — DocMorph

_Last updated: 2026-12-27 (Phase 3B completed & verified)_

## Current Phase
- **Phase 3B — Universal Conversion, Word Preview & DOC/DOCX Compatibility** (Completed & Verified — awaiting user approval for **Phase 3C**)
- **Next milestone:** Wait for user approval to begin Phase 3C (remaining 5 tools: OCR Scanner, Compress Documents, Organize Documents, Extract Images, Add Watermark).

## Feature Status Matrix (Honest)
| # | Feature | Phase | Status | Formats Verified |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Smart Replace | Phase 2/3B | **Live** | `.pdf` (true redaction), `.docx` (OOXML XML), `.doc` (LibreOffice→DOCX) |
| 2 | Extract Text | Phase 2/3B | **Live** (Modes A & C; Mode B in 3C) | `.pdf`, `.docx`, `.doc`, `.txt`, `.md` |
| 3 | OCR Scanner | Phase 3C | Planned | Tesseract `eng`/`hin`/`guj` ready |
| 4 | Remove Pages | Phase 2/3B | **Live** | `.pdf` (native), `.docx`/`.doc` (explicit PDF export) |
| 5 | Merge Documents | Phase 2/3B | **Live** (mixed-format!) | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images → `.pdf` |
| 6 | Split Documents | Phase 2/3B | **Live** | `.pdf`, `.docx`, `.doc` → `.pdf` / `.zip` |
| 7 | Convert Files | Phase 3B | **Live** (searchable PDF in 3C) | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`/`.tiff` |
| 8 | Compress Documents | Phase 3C | Planned | — |
| 9 | Organize Documents | Phase 3C | Planned | — |
| 10 | Extract Images | Phase 3C | Planned | — |
| 11 | Add Watermark | Phase 3C | Planned | — |
| 12 | Live Document Preview | Phase 2/3B | **Live** | `.pdf` (native PDF.js), `.docx`/`.doc` (LibreOffice→temp PDF) |

## External Dependencies
| Dependency | Status | Details |
| :--- | :--- | :--- |
| Tesseract OCR | **Installed & verified** | `5.4.0.20240606`; `eng`, `hin`, `guj`, `osd` (user-local `%LOCALAPPDATA%\DocMorph\tessdata`) |
| LibreOffice | **Installed & verified** | `26.8.4.1`; headless conversion verified |
| Ghostscript | Not installed | Optional (per user decision) |
| `pdf2docx` / OpenCV / NumPy | **Installed & verified** | `0.5.13` / `5.1.0.95` / `2.5.5` in `backend/.venv` |

## Known Limitations
- Word page operations (`Remove Pages`, `Split Documents`) convert via LibreOffice and export **explicit PDFs** (dynamic pagination prevents lossless editable DOCX page deletion).
- `LibreOffice` rendering may differ slightly from Microsoft Word.
- `TXT/MD -> PDF` uses standard Helvetica (non-Latin Unicode characters may render as `?`).
- `PDF -> DOCX` via `pdf2docx` is best-effort for complex layouts/tables.
- `Extract Text` Mode B & `Scanned PDF -> Searchable PDF` are scheduled for Phase 3C (OCR Scanner).
- In-memory job/document/upload state resets on backend restart.
