# PROJECT_STATUS.md — DocMorph

_Last updated: 2026-12-27 (Phase 1 in progress)_

## Current Phase
- **Phase 1 — Foundation** (Completed & Verified — awaiting user approval for Phase 2)
- **Next milestone:** Wait for user approval to begin Phase 2 (Core Document Tools).

## Feature Status Matrix (Honest)
| # | Feature | Phase | Backend | Frontend | Verified |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Smart Replace | Phase 2 | Not started | Planned UI badge only | No |
| 2 | Extract Text | Phase 2 | Not started | Planned UI badge only | No |
| 3 | OCR Scanner | Phase 3 | Not started | Planned UI badge only | No |
| 4 | Remove Pages | Phase 2 | Not started | Planned UI badge only | No |
| 5 | Merge PDF | Phase 2 | Not started | Planned UI badge only | No |
| 6 | Split PDF | Phase 2 | Not started | Planned UI badge only | No |
| 7 | Convert Files | Phase 3 | Not started | Planned UI badge only | No |
| 8 | Compress PDF | Phase 3 | Not started | Planned UI badge only | No |
| 9 | Organize PDF | Phase 3 | Not started | Planned UI badge only | No |
| 10 | Extract Images | Phase 3 | Not started | Planned UI badge only | No |
| 11 | Add Watermark | Phase 3 | Not started | Planned UI badge only | No |
| 12 | Live Document Preview | Phase 2 | Not started | Planned UI badge only | No |

## Foundation Status (Phase 1)
- Git repository initialized on `main` branch.
- `.gitignore`, `LICENSE`, `THIRD_PARTY_LICENSES.md`, `.env.example`, continuity docs created.
- Backend FastAPI skeleton, `backend/.venv`, security/file/upload/job core modules, and `/api/v1/health` + `/api/v1/capabilities` verified (`pytest`: 8/8 passed; `ruff`: 0 errors; live endpoints HTTP 200).
- Frontend React + TypeScript + Vite + Tailwind + Framer Motion + local Inter font built (`tsc --noEmit && vite build` passed) and running on `http://127.0.0.1:5173/` with live Vite proxy to `http://127.0.0.1:8000`.

## External Optional Dependencies
| Dependency | Status | Required For |
| :--- | :--- | :--- |
| Tesseract OCR | Not installed (by user decision until Phase 3) | OCR Scanner, Extract Text Mode B, scanned PDF search/OCR |
| LibreOffice | Not installed (by user decision until Phase 3) | DOCX -> PDF conversion |
| Ghostscript | Not installed (optional) | Optional advanced PDF compression engine |

## Known Limitations / Risks
- In-memory job & upload registries do not persist across backend restarts.
- `LICENSE` contains the AGPL-3.0-or-later grant notice; include verbatim official GNU AGPLv3 text before final public release if not yet embedded.
- GitHub remote URL (`VITE_GITHUB_URL`) is empty placeholder until user creates the repository.
