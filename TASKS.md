# TASKS.md — DocMorph Phased Checklist

## Phase 1 — Foundation
- [x] Inspect workspace and development environment
- [x] Confirm architecture, AGPL-3.0-or-later license, and optional dependency plan
- [x] Initialize local Git repository on `main`
- [x] Create `.gitignore` before generating project files
- [x] Create `AGENTS.md`, `PROJECT_STATUS.md`, `TASKS.md`, `HANDOVER.md`, `LICENSE`, `THIRD_PARTY_LICENSES.md`, `.env.example`, `CHANGELOG.md`
- [x] Create `backend/.venv` and install project-level Python dependencies (core deps installed; `pdf2docx` compatibility check deferred to Phase 3)
- [x] Implement FastAPI backend skeleton (`config`, `security`, `exceptions`, `file_manager`, `upload_manager`, `job_manager`, `dependencies`, `/api/v1/health`, `/api/v1/capabilities`)
- [x] Scaffold React + TypeScript + Vite + Tailwind + Framer Motion + Lucide + React Router + local `@fontsource/inter`
- [x] Build original DocMorph SVG logo, favicon, dark/light theme tokens, navbar, responsive homepage, tool catalog (honest planned status), About, Privacy, footer, toast system
- [x] Run backend tests (`pytest`: 8/8 passed), lint (`ruff`: 0 errors), live endpoint verification, frontend `typecheck` & `build`
- [x] Start backend and frontend dev servers for user preview
- [x] Update `PROJECT_STATUS.md` / `HANDOVER.md` and create Phase 1 local Git commit
- [ ] **STOP and wait for user approval before Phase 2**

## Phase 2 — Core Document Tools
- [x] Chunked upload endpoints (`/api/v1/uploads/*`) + document info/preview/blank-pages endpoints + SSE/cancel/download job endpoints
- [x] Reusable `UploadZone`, `LivePreview` (locally bundled PDF.js), `ProcessingPanel`, `ResultsPanel`
- [x] Smart Replace (PDF true redaction removal, DOCX run-preserving, multi-rule non-cascading, match review/exclusion, scanned detection, report)
- [x] Extract Text (Modes A & C live; Mode B honestly disabled until Tesseract; TXT/MD/DOCX export)
- [x] Live Document Preview (PDF.js zoom, fit width/page, thumbnails, text search, fullscreen, side-by-side comparison)
- [x] Remove Pages (lazy thumbnails, range input, odd/even/invert, blank-page detection, zero-page guard)
- [x] Merge PDF (reorder queue, bookmarks toggle, custom filename)
- [x] Split PDF (6 modes, custom ranges, single PDF & ZIP export)
- [x] Embed complete verbatim GNU AGPLv3 text in `LICENSE`
- [x] Phase 2 automated & E2E tests (`pytest`: 15/15 passed, `ruff`: 0 errors, frontend `tsc` + `build` passed) & commit
- [x] **Phase 2 Stabilization:** Fix DOCX Smart Replace (all headers/footers, `<w:txbxContent>`, `<w:sdt>`, `<w:hyperlink>`, nested tables, NBSP, `rel.is_external` guard), zero-match byte-for-byte copy, per-rule counts, stale UI invalidation, amber "No Matching Text Found" banner (`pytest`: 17/17 passed, `ruff`: 0 errors, frontend build passed)
- [x] Draft `docs/PHASE3_PLAN.md` (OCR-assisted image text editing, DOCX Live Preview, DOCX Remove Pages, Universal Document Format matrix)
- [ ] **STOP and wait for user approval before Phase 3**

## Phase 3 — Advanced Tools (Pending Approval; ask before installing Tesseract & LibreOffice)
- [ ] Request permission for Tesseract OCR & LibreOffice installation
- [ ] OCR Scanner
- [ ] Convert Files
- [ ] Compress PDF
- [ ] Organize PDF (virtualized thumbnails, undo/redo)
- [ ] Extract Images (SHA-256 dedupe, vector fallback)
- [ ] Add Watermark (text & image + live preview)
- [ ] Phase 3 automated tests & commit

## Phase 4 — Large-File Hardening (Pending Approval)
- [ ] End-to-end chunked upload resume/cancel/duplicate tests
- [ ] SSE progress + cooperative cancellation + subprocess termination
- [ ] Streaming downloads, disk/memory safeguards, TTL cleanup verification
- [ ] Synthetic 100 / 500 / 1,000 / 2,000-page benchmarks

## Phase 5 — Quality Assurance & Security (Pending Approval)
- [ ] Full backend + frontend automated test suites
- [ ] Responsive & accessibility audit
- [ ] Security audit (malicious filenames, corrupt/encrypted PDFs, unauthorized job access)
- [ ] Final dependency license audit

## Phase 6 — Final Documentation & GitHub Prep (Pending Approval)
- [ ] `README.md` with Mermaid architecture diagram
- [ ] `docs/` (`ARCHITECTURE.md`, `API.md`, `SECURITY.md`, `TESTING.md`, `LIMITATIONS.md`, `CONTRIBUTING.md`)
- [ ] `scripts/` (`setup.ps1`, `setup.sh`, `start.ps1`, `start.sh`)
- [ ] `.github/workflows/ci.yml`
- [ ] Final clean commit (do NOT push without user approval)
