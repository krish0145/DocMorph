# Third-Party Licenses — DocMorph

DocMorph is licensed under **`AGPL-3.0-or-later`** (subject to final verification in Phase 5).
This document tracks every direct dependency and optional external binary, its license, and copyleft obligations.

> Exact installed Python versions and license metadata verified via `importlib.metadata` and audited via `pip-audit` in Phase 5.1 (`2026-12-27`).

## Backend Python Dependencies (`backend/requirements.txt`)

| Package | Installed Version | Verified License | Role | Obligation / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `fastapi` | `0.168.5` | MIT | REST API framework | Permissive |
| `uvicorn` | `0.58.0` | BSD-3-Clause | ASGI server | Permissive |
| `pydantic` | `2.14.4` | MIT | Schema & settings validation | Permissive |
| `pydantic-settings` | `2.16.4` | MIT | Environment config | Permissive |
| `python-multipart` | `0.0.37` | Apache-2.0 | Multipart upload parsing | Permissive |
| `pymupdf` (`fitz`) | `1.28.2` | **AGPL-3.0** (dual commercial) | PDF parsing, text extraction, redaction, rendering | **Strong copyleft** — drives DocMorph's AGPL-3.0-or-later license |
| `pypdf` | `7.4.2` | BSD-3-Clause | PDF structure metadata (upgraded from `5.9.0`) | Permissive |
| `pillow` | `13.0.0` | MIT-CMU (HPND) | Image processing & preprocessing (upgraded from `11.3.0`) | Permissive |
| `python-docx` | `1.2.0` | MIT | DOCX reading/writing | Permissive |
| `reportlab` | `4.5.1` | BSD-3-Clause | PDF generation (TXT→PDF, watermarks) | Permissive |
| `pytesseract` | `0.3.13` | Apache-2.0 | Python wrapper for Tesseract CLI | Permissive |
| `pdf2docx` | `0.5.13` | MIT | PDF→DOCX conversion (verified with PyMuPDF `1.28.2`) | Inherits PyMuPDF AGPL-3.0 at distribution |
| `opencv-python-headless` | `5.1.0.95` | Apache-2.0 | OCR preprocessing & image utilities | Permissive |
| `numpy` | `2.5.5` | BSD-3-Clause / MIT / Zlib | Numerical array backend for OpenCV/pdf2docx | Permissive |
| `lxml` | `6.2.1` | BSD-3-Clause | XML engine for `python-docx` | Permissive |
| `fonttools` | `4.69.1` | MIT | Font metrics dependency of `pdf2docx` | Permissive |
| `fire` | `0.7.1` | Apache-2.0 | Transitive dependency of `pdf2docx` | Permissive |
| `termcolor` | `3.4.0` | MIT | Transitive dependency of `fire` | Permissive |
| `certifi` | `2026.11.20` | MPL-2.0 | Transitive TLS CA bundle | File-level copyleft |
| `pytest` *(dev)* | `9.2.0` | MIT | Automated testing (`requirements-dev.txt`) | Dev-only |
| `httpx2` *(dev)* | `2.18.3` | BSD-3-Clause | FastAPI / Starlette `TestClient` transport (`requirements-dev.txt`) | Dev-only |
| `httpcore2` *(dev)* | `2.18.3` | BSD-3-Clause | Transitive dependency of `httpx2` | Dev-only |
| `truststore` *(dev)* | `0.10.5` | MIT | Transitive dependency of `httpx2` | Dev-only |
| `httpx` *(dev, legacy)* | `0.29.0` | BSD-3-Clause | Replaced by `httpx2` for `TestClient` | Dev-only |
| `ruff` *(dev)* | `0.17.8` | MIT | Linting & formatting (`requirements-dev.txt`) | Dev-only |

## Optional External System Binaries (Not Bundled)

| Binary | License | Status on Dev Machine | Notes |
| :--- | :--- | :--- | :--- |
| Tesseract OCR | Apache-2.0 | **Installed** (`5.4.0.20240606`; `eng`, `hin`, `guj`, `osd` via `%LOCALAPPDATA%\DocMorph\tessdata`) | Invoked as subprocess (`shell=False`) |
| LibreOffice (`soffice`) | MPL-2.0 | **Installed** (`26.8.4.1`; headless conversion verified) | Invoked as subprocess (`shell=False`) with isolated profile |
| Ghostscript (`gs`/`gswin64c`) | **AGPL-3.0** (dual commercial) | Not installed (kept optional per user decision) | Compatible with AGPL-3.0-or-later |

## Frontend JavaScript Dependencies (`frontend/package.json`)

| Package | Declared License | Role | Obligation / Notes |
| :--- | :--- | :--- | :--- |
| `react`, `react-dom` | MIT | UI library | Permissive |
| `react-router-dom` | MIT | Client routing | Permissive |
| `framer-motion` | MIT | Subtle UI animations | Permissive |
| `lucide-react` | ISC | Icon set | Permissive |
| `@fontsource/inter` | OFL-1.1 | Self-hosted Inter font (zero CDN) | SIL Open Font License |
| `vite` | MIT | Build tool & dev server | Dev-only |
| `typescript` | Apache-2.0 | Type checking | Dev-only |
| `tailwindcss` | MIT | Styling | Dev-only |
| `pdfjs-dist` | Apache-2.0 | Client-side local PDF preview (bundled worker) | Permissive |

## Summary
All permissive licenses (MIT, BSD-3-Clause, Apache-2.0, ISC, OFL-1.1, MPL-2.0 subprocess) are compatible with `AGPL-3.0-or-later`.
`PyMuPDF` (and optional `Ghostscript`) require AGPL-3.0 compatibility for free open-source distribution without a commercial license.
