# Changelog

All notable changes to DocMorph will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-27 (Phase 2 — Core Document Tools)

### Added
- Chunked streaming upload endpoints (`/api/v1/uploads/init`, `chunks/{index}`, `complete`, `DELETE`) with duplicate-chunk safety and session isolation (`HttpOnly` cookie).
- Document endpoints (`/api/v1/documents/{id}/info`, `/file`, `/preview`, `/blank-pages`, `DELETE`).
- Job endpoints (`/api/v1/jobs/{id}`, SSE `/events`, `/cancel`, streaming `/download`, `DELETE`).
- Reusable frontend workflow components: `UploadZone`, `LivePreview` (locally bundled `pdfjs-dist` worker, zero CDN), `ProcessingPanel`, and `ResultsPanel`.
- **Smart Replace** (PDF true redaction removal preserving images/vector graphics; DOCX run-preserving replacement across paragraphs, tables, headers & footers; non-cascading multi-rule matching; match review & exclusion; scanned-page detection; full report).
- **Extract Text** (Mode A Text Only, Mode C Text + Images ZIP with JSON manifest, Mode B honestly gated on Tesseract OCR; TXT/MD/DOCX export; editable text preview).
- **Live Document Preview** (zoom, fit width/page, thumbnails, text search, fullscreen, side-by-side comparison).
- **Remove Pages** (lazy thumbnails, range parser, odd/even/invert, blank-page detection, zero-page export guard).
- **Merge PDF** (up to 50 files, accessible move-up/down reordering, bookmark preservation).
- **Split PDF** (selected, custom ranges, every page, every N pages, odd, even; individual or ZIP export).
- Complete verbatim GNU AGPLv3 license text embedded in `LICENSE`.
- Comprehensive Phase 2 backend E2E test suite (`15/15` tests passing).

## [0.1.0] - 2026-12-27 (Phase 1 — Foundation)

### Added
- Initialized local Git repository on `main` branch with `.gitignore`.
- Added `LICENSE` (`AGPL-3.0-or-later`), `THIRD_PARTY_LICENSES.md`, `.env.example`, and continuity documentation (`AGENTS.md`, `PROJECT_STATUS.md`, `TASKS.md`, `HANDOVER.md`).
- Added FastAPI backend foundation with configurable limits, runtime dependency detection, security helpers, temporary file manager, chunked upload manager skeleton, and in-memory async job manager.
- Added `/api/v1/health` and `/api/v1/capabilities` endpoints with Swagger UI docs.
- Added React + TypeScript + Vite + Tailwind CSS + Framer Motion + Lucide React + React Router frontend with dark/light themes, local Inter font, original SVG logo/favicon, responsive homepage, tool catalog with honest planned phase statuses, About, Privacy, and live backend status integration.
- Added backend `pytest` unit/integration tests and `ruff` configuration.
