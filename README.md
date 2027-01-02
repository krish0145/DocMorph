<div align="center">

# DocMorph

### Smart Document Toolkit

**Free, local-first, privacy-focused, open-source document processing — no accounts, no subscriptions, no paid APIs, no tracking.**

![Version](https://img.shields.io/badge/version-1.0.0-6366F1)
![License](https://img.shields.io/badge/license-AGPL--3.0--or--later-22C55E)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3%20%2B%20TypeScript-61DAFB?logo=react&logoColor=111827)
![Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)
![Live Demo](https://img.shields.io/badge/demo-Render%20Free-6366F1)
![Local First](https://img.shields.io/badge/self--hosted-local--first-8B5CF6)

[Live Demo](https://docmorph-992a.onrender.com/) · [Quick Start](#quick-start) · [All 12 Tools](#all-12-tools) · [Cloud Limits](#live-demo--public-cloud-deployment) · [Architecture](#architecture) · [Performance](#measured-performance) · [Security](#security--privacy) · [Documentation](#documentation)

</div>

---

## Live Demo & Public Cloud Deployment

- **Public Demo URL:** [https://docmorph-992a.onrender.com/](https://docmorph-992a.onrender.com/) *(Render Free tier — ₹0 budget, all 12 tools enabled, no account required)*
- **Status:** Publicly accessible beta/demo with cloud-mode resource limits and privacy notices.

### Hosted Demo Limits & Privacy Policy
| Setting | Hosted Cloud Demo (Render Free) | Local Self-Hosted Mode |
| :--- | :--- | :--- |
| Max single file | **`20 MiB`** | `500 MiB` *(target ceiling)* |
| Max combined merge | **`50 MiB` / `10` files** | `1 GiB` / `50` files |
| Max PDF pages | **`100` pages** | `2,000` pages |
| Max OCR pages | **`10` pages** | `500` pages |
| Concurrent heavy jobs | **`1`** *(queue max `3`)* | `2` |
| Temporary file TTL | **`15 minutes`** *(auto-cleaned every 2 min)* | `30–60 minutes` |
| Runtime storage ceiling | **`250 MiB`** | Configurable |

> **Privacy Warning (Public Demo):** Files uploaded to the public Render demo are transmitted over HTTPS and processed temporarily on a remote server, then deleted automatically after ~15 minutes (or earlier on restart/sleep). Standard filesystem deletion does **not** guarantee cryptographic disk erasure, and hosting infrastructure may record network access metadata (IP, timestamp, HTTP status). **Do not upload highly sensitive personal, legal, medical, or confidential records** — run DocMorph locally for 100% offline privacy.
>
> **Cold-Start Limitation:** Render Free Web Services (`512 MB RAM`, `0.1 CPU`, ephemeral disk) spin down after ~15 minutes of inactivity. The first request after sleep may take ~30–60+ seconds while the container wakes up, and in-memory job/session state resets on restart.

---

## Why DocMorph?

Most online document tools lock basic features behind subscriptions, add watermarks, or track users. **DocMorph** is free, open-source (`AGPL-3.0-or-later`), and built primarily to run locally on your own machine — with an optional Docker-packaged hosted cloud demo.

- **Local-first by default** — when run locally on `127.0.0.1`, files never leave your computer (zero external APIs, zero analytics, zero cloud uploads).
- **₹0 / free forever** — unlimited daily usage, no login, no database, no Redis, no paid services.
- **Open-source (`AGPL-3.0-or-later`)** — transparent licensing compatible with PyMuPDF.
- **Universal format support** — PDF (`.pdf`), Microsoft Word (`.docx`), legacy Word (`.doc`), plain text (`.txt`), Markdown (`.md`), and images (`.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff`) wherever technically supported.
- **Multilingual OCR & Unicode PDFs** — English (`eng`), Hindi (`hin`), and Gujarati (`guj`) OCR via Tesseract, plus properly shaped Hindi/Gujarati `TXT/MD → PDF` output via LibreOffice/HarfBuzz.

---

## All 12 Tools

| # | Tool | What It Does | Supported Inputs | Outputs |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Smart Replace** *(Flagship)* | Unified 3-tab workspace combining **Text Replace** (true PDF redaction removal + OOXML run-preserving DOCX edits), **Smart Dates** (`DD/MM/YYYY` auto-formatting, leap-year validation, calendar picker, format preservation), and **Page Numbers** (PDF margin-band safety + native Word `PAGE`/`NUMPAGES` XML fields) | `.pdf`, `.docx`, `.doc` | `.pdf` / `.docx` *(native editable)* |
| 2 | **Extract Text** | Modes A (Text Only), B (Text + OCR), and C (Text + Images ZIP with JSON manifest) | `.pdf`, `.docx`, `.doc`, `.txt`, `.md` | `.txt`, `.md`, `.docx`, `.zip` |
| 3 | **OCR Scanner** | Local Tesseract OCR (`eng`, `hin`, `guj`) with optional OpenCV/Pillow preprocessing and confidence scores | `.pdf`, `.docx`, `.doc`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff` | `.txt`, `.docx`, searchable `.pdf` |
| 4 | **Remove Pages** | Visual thumbnail selection, range expressions (`1,3-5,8`), odd/even/invert, blank-page detection, zero-page guard | `.pdf`, `.docx`, `.doc` | `.pdf` *(explicit conversion for Word)* |
| 5 | **Merge Documents** | Mixed-format merge (`10` files cloud / up to `50` local) with drag/keyboard reordering and optional bookmarks | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff` | `.pdf` |
| 6 | **Split Documents** | 6 modes: selected, custom ranges, every page, every N pages, odd, even | `.pdf`, `.docx`, `.doc` | `.pdf` / `.zip` |
| 7 | **Convert Files** | Universal converter (`pdf2docx`, LibreOffice, PyMuPDF, Pillow, ReportLab, HarfBuzz Unicode `TXT/MD → PDF`) | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | `.pdf`, `.docx`, `.txt`, `.md`, `.png`, `.jpg`, `.webp`, `.zip` |
| 8 | **Compress Documents** | Ghostscript-free compression (Low / Balanced / High / Custom) with honest `no_savings` byte-for-byte fallback | `.pdf`, `.docx`, `.doc`, `.png`, `.jpg`, `.jpeg`, `.webp` | Matches input *(or `.pdf`/`.docx`)* |
| 9 | **Organize Documents** | Reorder, rotate (`90°/180°/270°`), duplicate, reverse, insert blank pages, with undo/redo | `.pdf`, `.docx`, `.doc` | `.pdf` |
| 10 | **Extract Images** | Native PDF raster & Word `word/media/*` extraction with SHA-256 deduplication and min-size filter | `.pdf`, `.docx`, `.doc` | `.png`, `.jpg`, `.zip` |
| 11 | **Add Watermark** | Custom text (centered or tiled) and PNG/JPG image watermarks with opacity, rotation, and page targeting | `.pdf`, `.docx`, `.doc` (+ `.png`/`.jpg` mark) | `.pdf` |
| 12 | **Live Document Preview** | Locally bundled PDF.js viewer with zoom, fit width/page, thumbnails, text search, fullscreen, and before/after compare | `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images | Read-only preview |

> **Flagship — Unified Smart Replace Workspace:** Upload once, configure any combination of **Text Replace**, **Smart Dates**, and **Page Numbers** across persistent tabs with **Undo/Redo**, **Conflict Detection**, **Match Review/Exclusion**, **Zero-Match Byte-for-Byte Preservation**, and a single final download. Never silently converts `.docx` to `.pdf`.

---

## Measured Performance

Real measurements captured on Windows 11 (12 logical CPUs, `max_workers=4`, Python 3.12.10, no GPU, no Ghostscript) using synthetic fixtures via [`scripts/benchmark_phase4.py`](scripts/benchmark_phase4.py). Full details in [`PERFORMANCE_REPORT.md`](PERFORMANCE_REPORT.md).

| Synthetic Workload | Duration (After) | Temp Disk Change | Peak Python RAM |
| :--- | ---: | :--- | ---: |
| OCR 4-page scanned PDF → Searchable PDF | **`1.158s`** *(was `2.650s`, **2.29× faster**)* | — | `1.74 MB` |
| OCR 4-page scanned PDF → TXT | **`1.202s`** *(was `1.751s`, **1.46× faster**)* | — | `1.75 MB` |
| Smart Replace PDF 500p (Text+Date+Page#) | **`7.647s`** *(was `7.856s`)* | **`0.26 MB`** *(was `0.76 MB`, **-65.8%**)* | `1.35 MB` |
| Smart Replace DOCX 40s (Text+Date+Page#) | **`0.094s`** | **`0.04 MB`** *(was `0.11 MB`, **-63.6%**)* | `2.69 MB` |
| Remove Pages PDF 2,000p (drop 20) | **`1.553s`** *(was `1.712s`)* | — | `0.09 MB` |
| Split PDF 1,000p (every 250p → ZIP) | **`0.396s`** *(was `0.468s`)* | **`0.07 MB`** *(was `0.53 MB`, **-86.8%**)* | `0.37 MB` |
| Mixed Merge (100p PDF + 40s DOCX + PNG) | **`6.394s`** *(was `7.160s`)* | **`0.35 MB`** *(was `0.60 MB`, **-41.7%**)* | `3.12 MB` |
| 50 MiB streamed disk copy (1 MiB buf) | **`0.055s`** | `50.00 MB` | `2.02 MB` |

> _Note:_ `tracemalloc` measures Python-managed memory only; native C/C++ buffers in PyMuPDF, OpenCV, Tesseract, and LibreOffice live outside `tracemalloc`. Configured upper limits (`500 MiB` file, `1 GiB` merge, `50` files, `500` OCR pages) are target ceilings, not full-scale verified runs.

---

## Architecture

```mermaid
flowchart LR
    UI["React 18 + TypeScript + Vite\n(Tailwind, PDF.js local worker, Inter OFL)"]
    Proxy["Vite Dev Proxy / Localhost\n(127.0.0.1:5173 -> 127.0.0.1:8000)"]
    API["FastAPI Backend (127.0.0.1:8000)\nTrustedHost + CORS + Security Headers"]
    Sec["Security & Validation Layer\nMagic bytes, DOCX ZIP-bomb & macro checks,\nsession cookies, path-traversal guards"]
    Store["Temp Storage (TTL cleanup)\nuploads/ | documents/ | jobs/"]
    Jobs["Bounded ThreadPool JobManager\nSSE progress, cooperative cancel & timeout"]
    Eng["Processing Services\nPyMuPDF | python-docx | ReportLab\npdf2docx | Pillow | OpenCV"]
    Ext["Optional Local Binaries (shell=False)\nTesseract OCR (eng/hin/guj) | LibreOffice"]

    UI <--> Proxy <--> API
    API --> Sec --> Store
    API --> Jobs --> Eng
    Eng --> Store
    Eng -.-> Ext
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for detailed pipeline diagrams and security boundaries.

---

## Quick Start

### Prerequisites
- **Python 3.12+** (tested on `3.12.10`; required by installed `numpy 2.5.5`)
- **Node.js 20+** (`20` or `22+` LTS; tested on `v24.14.0` / `npm 11.9.0`; required by React Router v7 & PDF.js)
- **Optional (recommended for full functionality):**
  - **Tesseract OCR** (enables OCR Scanner, Extract Text Mode B, Searchable PDF; install `hin` & `guj` packs for Hindi/Gujarati)
  - **LibreOffice** (enables `.doc`/`.docx` preview, Word page-based tools, Office conversions, and Hindi/Gujarati `TXT/MD → PDF` Unicode shaping)

### Windows
```bat
git clone https://github.com/krish0145/DocMorph.git
cd DocMorph
setup.bat
start.bat
```

### Linux / macOS
```bash
git clone https://github.com/krish0145/DocMorph.git
cd DocMorph
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

> **Note:** Linux/macOS scripts (`setup.sh`, `start.sh`) are included for cross-platform convenience and have not been runtime-tested on Linux/macOS hosts yet. Windows scripts (`setup.bat`, `start.bat`) are verified on Windows 11.

### Local URLs
- **Frontend UI:** http://127.0.0.1:5173/
- **Backend API:** http://127.0.0.1:8000/
- **Interactive API Docs (Swagger):** http://127.0.0.1:8000/docs

See [`docs/INSTALLATION.md`](docs/INSTALLATION.md) for manual setup steps, optional dependency installation, and environment variables.

---

## Usage Examples

- **Update a reusable document template:** Open **Smart Replace**, upload a `.pdf`, `.docx`, or `.doc` once, add text rules (e.g. `Rahul Sharma → Aarav Patel`), add a **Smart Date** rule (`15/06/2025 → 29/02/2024`), enable **Page Numbers** (`Page 1 of N`), click **Analyze All Changes**, exclude any unwanted matches, click **Apply All Changes**, preview, and download once.
- **Scan multilingual documents:** Open **OCR Scanner**, upload a scanned PDF, `.docx`, `.doc`, or image, choose `eng`, `hin`, `guj` (or combine e.g. `eng+hin`), optionally toggle preprocessing, and export as **TXT**, **DOCX**, or **Searchable PDF**.
- **Merge mixed formats:** Open **Merge Documents**, drop a PDF, a DOCX, a PNG, and a Markdown file, reorder them with drag-and-drop or move-up/down buttons, and download a single combined PDF.

---

## Screenshots

All screenshots below were captured from the live local application using synthetic demonstration files only.

| Dark Theme | Light Theme |
| :---: | :---: |
| ![DocMorph Homepage Dark Theme](docs/screenshots/home-dark.png) | ![DocMorph Homepage Light Theme](docs/screenshots/home-light.png) |

| Unified Smart Replace Workspace | OCR Scanner (Searchable PDF + Preview) |
| :---: | :---: |
| ![Smart Replace Workspace](docs/screenshots/smart-replace-workspace.png) | ![OCR Scanner Result](docs/screenshots/ocr-scanner.png) |

| Remove Pages (Thumbnails & Range Selection) | Live Document Preview (Local PDF.js) |
| :---: | :---: |
| ![Remove Pages](docs/screenshots/remove-pages.png) | ![Live Document Preview](docs/screenshots/live-preview.png) |

| Compress Documents (Real Measured Savings) | Responsive Mobile View |
| :---: | :---: |
| ![Compression Result](docs/screenshots/compression-result.png) | <img src="docs/screenshots/mobile-view.png" alt="DocMorph Mobile View" width="260" /> |

---

## Directory Structure

```text
DocMorph/
├── backend/                  # FastAPI + Python document engine
│   ├── app/
│   │   ├── api/routes/       # Versioned REST endpoints (/api/v1/*)
│   │   ├── core/             # Config, security, upload/doc/job/file managers
│   │   ├── services/         # Processing engines for all 12 tools
│   │   └── utils/            # Runtime dependency detection & page ranges
│   ├── tests/                # 90 automated pytest unit/integration/security tests
│   └── requirements.txt
├── frontend/                 # React 18 + TypeScript + Vite + Tailwind CSS
│   └── src/
│       ├── components/       # Reusable UploadZone, LivePreview, Processing/Results, DateInput
│       ├── data/tools.ts     # Single source of truth for the 12 tools
│       ├── pages/            # Home, About, Privacy & 12 lazy-loaded tool pages
│       └── services/api.ts   # Typed REST client
├── docs/                     # INSTALLATION, USER_GUIDE, ARCHITECTURE, TROUBLESHOOTING, release draft
├── scripts/                  # benchmark_phase4.py
├── .github/                  # Issue/PR templates & free GitHub Actions CI workflows
├── setup.bat / start.bat     # Windows beginner setup & launcher
├── setup.sh / start.sh       # Linux/macOS setup & launcher
├── PERFORMANCE_REPORT.md     # Real measured before/after benchmarks
├── SECURITY_REPORT.md        # Security, privacy, npm audit & pip-audit report
├── THIRD_PARTY_LICENSES.md   # Full dependency version & license inventory
└── LICENSE                   # GNU AGPL-3.0-or-later
```

---

## Security & Privacy

- **Local-first by default; honest cloud disclosures** — zero external paid APIs, zero telemetry, zero CDN fonts or workers. Public cloud mode displays explicit remote-processing warnings, TTL deletion notices, and AGPL-3.0 Corresponding Source links.
- **Strict upload hardening** — allowlisted extensions, magic-byte validation, DOCX ZIP-bomb/path-traversal/VBA-macro blocking, image decompression-bomb ceiling (`Pillow MAX_IMAGE_PIXELS`), and signed 32-bit mode-`I` / `>64`-frame TIFF blocking across every untrusted `Image.open` path.
- **API & proxy hardening** — localhost-only default binding (`127.0.0.1`), `TrustedHostMiddleware` (exact read-only `GET`/`HEAD /api/v1/health` exempt for Render internal probes), strict CORS allowlist, `HttpOnly` + `SameSite=Lax` (+ `Secure` in cloud) session cookies, constant-time session isolation, sliding-window rate limiting with `Retry-After`, Uvicorn `--no-proxy-headers` with `_ForwardedProtoMiddleware` (preserving true socket peer in `scope["client"]`), minimized cloud `/api/v1/health`, HSTS, PDF.js-compatible CSP, disabled `/docs`/`/redoc`/`/openapi.json` and diagnostics in production.
- **Safe subprocesses** — `100% shell=False` with isolated LibreOffice profiles, timeouts, and POSIX process-group cleanup under `tini`.
- **Dependency audits (Phase 7H):** `npm audit` → **`0 vulnerabilities`** (`react-router-dom@7.18.8`); `pip-audit` → **`1` unpatched upstream advisory** (`pillow 13.0.0`, `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`, `fix_versions: []`, affecting `PIL.ImageMath` which has **zero usage** in DocMorph or installed packages; defense-in-depth guards active). See [`CLOUD_SECURITY_REPORT.md`](CLOUD_SECURITY_REPORT.md), [`SECURITY_REPORT.md`](SECURITY_REPORT.md), and [`SECURITY.md`](SECURITY.md).

> **Honest notice:** No software is completely vulnerability-free. Temporary files are unlinked with standard OS deletion (`shutil.rmtree`), not cryptographic disk erasure.

---

## Known Limitations

- LibreOffice preview/conversion of `.docx`/`.doc` may differ slightly in pagination, tab stops, or font metrics compared to Microsoft Word.
- Dynamic Word pagination means page-based Word operations (`Remove Pages`, `Split`, `Organize`, `Watermark`) export **explicit PDFs**.
- Ghostscript is intentionally not installed; already-optimized or vector-heavy PDFs return the original file untouched (`no_savings: true`).
- OCR accuracy drops on handwriting, complex equations, or noisy/low-contrast scans.
- In-memory upload, document, and job registries reset on backend restart (startup cleanup removes orphaned temp folders automatically).
- **Image OCR Edit** (editing text directly inside embedded/standalone raster images) is **deferred** to a future release (preserved in Git history at `15bad28`, `888e1f9`, `af0f3ac`).

---

## Documentation

- [`docs/INSTALLATION.md`](docs/INSTALLATION.md) — Detailed setup & optional dependency guide
- [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) — Tool-by-tool guide & compatibility matrix
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System architecture & data flow diagrams
- [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) — Common errors & fixes
- [`PERFORMANCE_REPORT.md`](PERFORMANCE_REPORT.md) — Measured before/after benchmarks
- [`SECURITY_REPORT.md`](SECURITY_REPORT.md) — Local security, privacy & vulnerability audit
- [`CLOUD_SECURITY_REPORT.md`](CLOUD_SECURITY_REPORT.md) — Cloud hardening, proxy, Docker & Pillow `CVE-2026-137940` report
- [`RENDER_DEPLOYMENT_GUIDE.md`](RENDER_DEPLOYMENT_GUIDE.md) — Render Free Docker deployment guide
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — Development & PR guidelines
- [`SECURITY.md`](SECURITY.md) — Responsible vulnerability disclosure
- [`CHANGELOG.md`](CHANGELOG.md) — Release history

---

## Roadmap

Planned post-`v1.0.0` possibilities (not implemented yet):
- Optional revisit of **Image OCR Edit** with improved font/background fidelity.
- Dedicated `TXT/MD → PDF` embedded SIL OFL font option for systems without LibreOffice.
- Automated `pip-audit` patch tracking once Pillow resolves `CVE-2026-137940`.
- Optional Docker profile for self-hosted local/LAN teams.

---

## Contributing & License

Contributions are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md).

DocMorph is licensed under **`AGPL-3.0-or-later`** (see [`LICENSE`](LICENSE)) due to strong copyleft compatibility with PyMuPDF. Full third-party notices and licenses are listed in [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

Built with ❤️ using FastAPI, PyMuPDF, python-docx, Pillow, OpenCV, Tesseract OCR, LibreOffice, React, TypeScript, Vite, Tailwind CSS, and PDF.js.
