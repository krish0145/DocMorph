# PROJECT_STATUS.md — DocMorph

_Last updated: 2026-12-27 (Phase 3A completed — awaiting LibreOffice admin install & Phase 3B approval)_

## Current Phase
- **Phase 3A — Dependency Setup & Centralized Format Manager** (Completed & Verified)
- **Next milestone:** Wait for user to complete LibreOffice MSI admin install (already downloaded & SHA-256 verified) and approve **Phase 3B**.

## Feature Status Matrix (Honest)
| # | Feature | Phase | Backend | Frontend | Verified |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Smart Replace | Phase 2 | Fixed OOXML XML traversal (all headers/footers, text boxes, SDTs, hyperlinks, nested tables, NBSP), byte-for-byte no-op copy, per-rule counts | Fixed stale result invalidation, per-rule counts, honest "No Matching Text Found" banner | Yes (`17/17 pytest` + live E2E) |
| 2 | Extract Text | Phase 2 | Modes A & C implemented; Mode B gated on Tesseract | Implemented + Editable preview + Copy/Search | Yes (`pytest`) |
| 3 | OCR Scanner | Phase 3 | Not started | Honest planned UI page | No |
| 4 | Remove Pages | Phase 2 | Implemented + blank-page detection + zero-page guard | Implemented + Thumbnails + Range input | Yes (`pytest`) |
| 5 | Merge PDF | Phase 2 | Implemented + bookmarks + reorder | Implemented + Move up/down queue | Yes (`pytest`) |
| 6 | Split PDF | Phase 2 | 6 modes implemented + ZIP export | Implemented + Mode picker + Preview | Yes (`pytest`) |
| 7 | Convert Files | Phase 3 | Not started | Honest planned UI page | No |
| 8 | Compress PDF | Phase 3 | Not started | Honest planned UI page | No |
| 9 | Organize PDF | Phase 3 | Not started | Honest planned UI page | No |
| 10 | Extract Images | Phase 3 | Not started | Honest planned UI page | No |
| 11 | Add Watermark | Phase 3 | Not started | Honest planned UI page | No |
| 12 | Live Document Preview | Phase 2 | Streaming `/file` + PNG `/preview` endpoints | Locally bundled PDF.js viewer + compare mode | Yes (`pytest` + build) |

## External Optional Dependencies
| Dependency | Status | Required For |
| :--- | :--- | :--- |
| Tesseract OCR | **Installed & verified** (`5.4.0.20240606`; `eng`, `osd` — `hin`/`guj` not bundled in default installer) | Extract Text Mode B, OCR Scanner, scanned PDF OCR |
| LibreOffice | **MSI downloaded & SHA-256 verified** (`26.8.4.1`; blocked on UAC admin privilege for silent MSI install) | DOCX/DOC preview & conversion, legacy `.doc` support |
| Ghostscript | Not installed (kept optional per user decision) | Optional advanced PDF compression engine |
| `pdf2docx` | **Installed & verified** (`0.5.13` in `backend/.venv`) | `PDF -> DOCX` conversion |
| `opencv-python-headless` | **Installed & verified** (`5.1.0.95` in `backend/.venv`) | Image preprocessing & authorized OCR-assisted editing |

## Licensing
- `LICENSE` now contains the complete verbatim GNU Affero General Public License v3 (`AGPL-3.0-or-later`) text with DocMorph copyright notice.
- `THIRD_PARTY_LICENSES.md` tracks all dependencies (`pdfjs-dist` Apache-2.0 added in Phase 2).

## Known Limitations
- In-memory upload, document, and job registries do not persist across backend restarts.
- Smart Replace PDF maps source font families to standard PDF Base-14 fonts (Helvetica/Times/Courier); exact embedded subset fonts and non-Latin Unicode scripts may substitute/omit glyphs and are warned.
- Smart Replace skips rotated text and scanned image regions safely (no destructive image editing).
- Extract Text Mode B (Text + OCR) stays disabled until Tesseract OCR is installed.
- `VITE_GITHUB_URL` remains an empty placeholder until the public GitHub repository is created.
