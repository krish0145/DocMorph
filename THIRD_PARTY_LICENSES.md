# Third-Party Licenses — DocMorph

DocMorph is licensed under **`AGPL-3.0-or-later`** (subject to final verification in Phase 5).
This document tracks every direct dependency and optional external binary, its license, and copyleft obligations.

> Exact installed versions and license strings will be re-verified programmatically (`pip-licenses` / package metadata & `npm`) during Phase 5.

## Backend Python Dependencies (`backend/requirements.txt`)

| Package | Declared License | Role | Obligation / Notes |
| :--- | :--- | :--- | :--- |
| `fastapi` | MIT | REST API framework | Permissive |
| `uvicorn` | BSD-3-Clause | ASGI server | Permissive |
| `pydantic` | MIT | Schema & settings validation | Permissive |
| `pydantic-settings` | MIT | Environment config | Permissive |
| `python-multipart` | Apache-2.0 | Multipart upload parsing | Permissive |
| `pymupdf` (`fitz`) | **AGPL-3.0** (dual commercial) | PDF parsing, text extraction, redaction, rendering | **Strong copyleft** — drives DocMorph's AGPL-3.0-or-later license |
| `pypdf` | BSD-3-Clause | PDF structure, merge/split/metadata | Permissive |
| `pillow` | MIT-CMU (HPND) | Image processing & preprocessing | Permissive |
| `python-docx` | MIT | DOCX reading/writing | Permissive |
| `reportlab` | BSD-3-Clause | PDF generation (TXT→PDF, watermarks) | Permissive |
| `pytesseract` | Apache-2.0 | Python wrapper for Tesseract CLI | Permissive |
| `pdf2docx` *(verified in Phase 1)* | MIT | PDF→DOCX conversion (uses PyMuPDF) | Inherits PyMuPDF AGPL-3.0 at distribution |
| `pytest` *(dev)* | MIT | Automated testing | Dev-only |
| `httpx` *(dev)* | BSD-3-Clause | FastAPI TestClient transport | Dev-only |
| `ruff` *(dev)* | MIT | Linting & formatting | Dev-only |

## Optional External System Binaries (Not Bundled)

| Binary | License | Status on Dev Machine | Notes |
| :--- | :--- | :--- | :--- |
| Tesseract OCR | Apache-2.0 | Not installed yet | Invoked as subprocess (`shell=False`) |
| LibreOffice (`soffice`) | MPL-2.0 | Not installed yet | Invoked as subprocess (`shell=False`) with isolated profile |
| Ghostscript (`gs`/`gswin64c`) | **AGPL-3.0** (dual commercial) | Not installed yet (optional) | Compatible with AGPL-3.0-or-later |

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
| `pdfjs-dist` *(Phase 2)* | Apache-2.0 | Client-side PDF preview | Permissive; planned for Phase 2 |

## Summary
All permissive licenses (MIT, BSD-3-Clause, Apache-2.0, ISC, OFL-1.1, MPL-2.0 subprocess) are compatible with `AGPL-3.0-or-later`.
`PyMuPDF` (and optional `Ghostscript`) require AGPL-3.0 compatibility for free open-source distribution without a commercial license.
