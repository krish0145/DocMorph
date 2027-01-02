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

## Phase 3 — Advanced Tools & Universal Document Support
### 3A — Dependency Setup & Centralized Format Manager
- [x] Install & verify Tesseract OCR (`5.4.0.20240606`, `eng` & `osd` packs) via trusted `winget` package
- [x] Download & SHA-256 verify official LibreOffice `26.8.4.1` MSI *(user admin install needed — UAC required)*
- [x] Install & functionally verify `pdf2docx 0.5.13` and `opencv-python-headless 5.1.0.95` in `backend/.venv`
- [x] Keep Ghostscript uninstalled (optional)
- [x] Implement centralized `backend/app/core/format_manager.py` (`.pdf`, `.docx`, `.doc`, `.txt`, `.md`, images + compatibility matrix + isolated LibreOffice subprocess helper)
- [x] Extend `security.py` & `upload_manager.py` for legacy `.doc` (OLE2 signature) and `.md`
- [x] Expose `compatibility` matrix in `GET /api/v1/capabilities`
- [x] Verify `ruff` (0 errors) & `pytest` (`20/20` passed) & commit Phase 3A
- [ ] **STOP and wait for user approval (and LibreOffice admin install) before Phase 3B**

### 3B — Universal Conversion, Word Preview & Compatibility
- [x] Verify LibreOffice `26.8.4.1` headless DOCX→PDF conversion & `capabilities` API detection
- [x] Install official `hin` & `guj` `tessdata_fast` packs locally (`%LOCALAPPDATA%\DocMorph\tessdata`) & verify `eng`/`hin`/`guj`/`osd`
- [x] Implement `backend/app/services/file_converter.py` + `POST /api/v1/convert`
- [x] Implement universal `/documents/{id}/preview-pdf` (LibreOffice→cached temp PDF→PDF.js) + thumbnail/blank support for `.docx`/`.doc`
- [x] Extend Smart Replace, Extract Text, Remove Pages, Merge Documents (mixed-format!), and Split Documents for `.docx`/`.doc`
- [x] Build `ConvertFilesPage.tsx` & update `LivePreviewPage`, `RemovePagesPage`, `MergePdfPage`, `SplitPdfPage`, `SmartReplacePage`, `ExtractTextPage`, `tools.ts`
- [x] Verify `ruff` (0 errors), `pytest` (`25/25` passed), frontend `tsc` + `build` (`8.45s`), live E2E, and commit Phase 3B
- [ ] **STOP and wait for user approval before Phase 3C**

### 3C — Remaining 5 Advanced Tools & Extract Text Mode B
- [x] Implement **OCR Scanner** (`eng`, `hin`, `guj`, preprocessing, TXT/DOCX/Searchable PDF, confidence, editable preview)
- [x] Enable **Extract Text Mode B** (local Tesseract OCR on scanned pages only, zero duplication)
- [x] Implement **Compress Documents** (PDF/DOCX/DOC/images without Ghostscript; honest no-savings byte copy)
- [x] Implement **Organize Documents** (reorder, rotate, duplicate, reverse, insert blank, undo/redo)
- [x] Implement **Extract Images** (PDF/DOCX/DOC, SHA-256 deduplication, min-size filter, ZIP + manifest)
- [x] Implement **Add Watermark** (text/tiled & image watermarks, opacity, rotation, position, page targeting)
- [x] Wire all 5 API routes & frontend pages; update `/api/v1/capabilities` (12/12 live!)
- [x] Fix Tesseract user-local `tessdata` searchable PDF export (`pdf.ttf`, `configs`, `tessconfigs` + `TESSDATA_PREFIX`)
- [x] Verify `ruff` (0 errors), `pytest` (`30/30` passed), frontend `tsc` + `build` (`12.41s`), and commit Phase 3C
- [ ] **STOP and wait for user approval before Phase 3D**

### 3D — OCR DOCX Fix & Smart Replace Enhancements
- [x] Fix **OCR Scanner `.docx` support** (LibreOffice render -> embedded image OCR, duplicate-text avoidance, format manager & UI badges)
- [x] Implement **Smart Date Replace** (auto-detect common formats, preserve original format, ambiguous date confirmation, PDF/DOCX/DOC)
- [x] Implement **Smart Page Number Modification** (add/remove/replace/restart, numeric/Roman/`Page X of Y`, PDF margin-band safety, native Word `PAGE`/`NUMPAGES` fields)
- [x] Implement **Authorized OCR-Assisted Image Text Editing** (bounding boxes, confidence overlay, mandatory auth acknowledgment, OpenCV Telea inpaint, before/after preview, original preserved)
- [x] Verify `ruff` (0 errors), full **`pytest` (`34/34` passed)**, frontend `tsc` + `build` (`8.19s`), and commit Phase 3D
- [ ] **STOP and wait for user approval before Phase 3E**

### 3D.1 — Smart Replace Unified Workspace
- [x] Single-upload shared session across Text Replace, Smart Dates, Page Numbers, and Image OCR Edit
- [x] Unified pending-changes bar with Undo/Redo, Reset Changes, Analyze All, Review All, Apply All, and single Download Final Document
- [x] Centralized `smart_replace_workspace.py` orchestrator (deterministic order, conflict detection, atomic failure handling, zero-change SHA-256 original copy)
- [x] Document-level image discovery for PDF, DOCX, DOC, and standalone images + shared-image protection
- [x] Automated sensitivity heuristics blocking OCR edits on likely identity, academic credential, or government records
- [x] Verify `ruff` (0 errors), full **`pytest` (`37/37` passed)**, frontend `tsc` + `build` (`8.09s`), and commit Phase 3D.1
- [x] Wait for user manual testing before Phase 3D.2

### 3D.2 — Minor Smart Replace UX Refinements
- [x] Smart Dates: consistent `DD/MM/YYYY` editable text inputs (`DateInput.tsx`) with `cursor: text`, auto-inserted `/` separators, optional calendar picker, and real calendar/leap-year validation (frontend + backend `parse_replacement_date`)
- [x] Image OCR Edit: default focused review mode hiding unrelated menu/toolbar text, line/phrase OCR region grouping with wide-gap splitting, search field, `Show All Detected Text` toggle, matching region counts, rule-match suggestion prefill, and highlighted SVG bounding boxes
- [x] Verify `ruff` (0 errors), full **`pytest` (`42/42` passed)**, frontend `tsc` + `build` (`6.85s`), live proxy probe, and commit Phase 3D.2
- [x] Manual testing feedback reviewed (defer Image OCR Edit from active release)

### 3D.4 — Simplify Smart Replace & Defer Image OCR Edit
- [x] Remove Image OCR Edit tab, controls, authorization checkbox, standalone image upload, and obsolete badges from `SmartReplacePage.tsx`
- [x] Arrange remaining 3 Smart Replace tabs evenly (**Text Replace**, **Smart Dates**, **Page Numbers**) while preserving `DateInput` (`DD/MM/YYYY`), Undo/Redo, Reset, Analyze All, unified Review, Apply All, single Download, and Live Preview
- [x] Remove unused Image OCR Edit service (`image_text_editor.py`), panel (`ImageOcrEditPanel.tsx`), backend API endpoints (`/smart-replace/image-ocr/*`, `/smart-replace/workspace/*/images*`, `/smart-replace/workspace/image-ocr/detect`), and format rules
- [x] Keep standalone **OCR Scanner** (`eng`, `hin`, `guj`), **Extract Text Mode B**, **Searchable PDF**, **Extract Images**, Tesseract, and OpenCV fully functional (12/12 tools live)
- [x] Record deferred feature, preserved Git commits (`15bad28`, `888e1f9`, `af0f3ac`), and restoration instructions in continuity docs
- [x] Verify full backend `pytest` (**`40/40` passed**), `ruff` (0 errors), frontend `tsc` + `build` (`7.37s`), live proxy probe, and commit Phase 3D.4
- [ ] **STOP and wait for user manual testing before Phase 3E**

### 3E — Final Integration & Polish
- [x] Fix Hindi/Gujarati Unicode `TXT/MD → PDF` rendering via isolated LibreOffice/HarfBuzz HTML→PDF conversion (no proprietary font redistribution)
- [x] Verify DOCX Smart Replace preserves header `<w:jc>` alignment & bold XML intact (distinguishing LibreOffice preview differences)
- [x] Align compatibility matrix, frontend `tools.ts` format badges, upload `accept` lists, and backend validation across all 12 tools (removed stale image rules from `extract-text`, added `.tif` parity to `merge-pdf`/`convert-files`, added `TXT`/`MD` badges to `merge-pdf`)
- [x] Verify invalid/corrupted PDFs, unsupported extensions, invalid page ranges, and `eng`/`hin`/`guj` OCR availability
- [x] Verify full **`pytest` (`45/45` passed)**, `ruff` (0 errors), frontend `tsc` + `build` (`6.83s`), live Unicode proxy E2E probe, and commit Phase 3E
- [ ] **STOP and wait for user approval before Phase 4**

## Phase 4 — Performance Optimization & Resource Management
- [x] Establish BEFORE baselines (`scripts/benchmark_phase4.py`) on synthetic 100–2,000-page PDFs, 40s DOCX, mixed merge, 1800×1800 PNG, 4-page OCR, and 50 MiB streamed copy
- [x] Optimize OCR (`ocr_service.py`): single-pass Tesseract (2.29× faster searchable PDF, 1.46× faster TXT), incremental page-by-page rendering via `Image.frombytes`, immediate `_ocr_word_conv` cleanup
- [x] Immediate intermediate temp cleanup in `smart_replace_workspace.py` (-64–67% disk), `pdf_splitter.py` (-86.8% disk), `pdf_merger.py` (-41.7% disk), and `documents.py` (`_preview_tmp`)
- [x] Evaluated & reverted `garbage=2` vs `garbage=4, clean=True` on measured output-size regression (`0.26 MB → 0.50 MB`)
- [x] Cooperative timeout enforcement (`PROCESSING_TIMEOUT`) + cleanup on cancel/timeout in `job_manager.py`
- [x] Fix PDF.js `loadedDoc.destroy()` memory leak & search cancellation token in `LivePreview.tsx`
- [x] Add `backend/tests/test_phase4_resources.py` & verify full **`pytest` (`49/49` passed)**, `ruff` (0 errors), frontend `tsc` + `build` (`6.38s`)
- [x] Write `PERFORMANCE_REPORT.md` with real measured before/after numbers and remaining bottlenecks
- [ ] **STOP and wait for user approval before Phase 5**

## Phase 5 — Security, Privacy & Quality Assurance
- [x] Audit file uploads, API routes, subprocesses (`100% shell=False`), session isolation, privacy/logging, and full Git history (zero secrets, personal docs, or user paths)
- [x] Add DOCX archive safety validation (`validate_docx_archive_safety`): blocks ZIP bombs, traversal entries, and embedded VBA macros (`word/vbaProject.bin`)
- [x] Add HTTP security response headers middleware (`nosniff`, `SAMEORIGIN`, `no-referrer`, `Permissions-Policy`) & `Content-Disposition` filename re-sanitization
- [x] Fix terminal-status cleanup ordering race in `job_manager.py` (delete `work_dir` before setting `CANCELLED`/`FAILED`)
- [x] Audit `npm audit` (documented upstream `react-router-dom` v6→v7 advisories with CSR mitigation) and verify all Python package versions/licenses in `THIRD_PARTY_LICENSES.md` (`AGPL-3.0-or-later`)
- [x] Add `backend/tests/test_phase5_security.py` (14 security tests) & verify `ruff` (0 errors), frontend `tsc` + `build` (`7.37s`), live security-header probe, and targeted re-run (`18/18` passed after race fix; `62/63` prior full run + fix)
- [x] Create `SECURITY_REPORT.md`

### 5.1 — Final Security Closure
- [x] Upgrade `react-router-dom` `6.28.1` → `7.18.8` (**`npm audit`: `0 vulnerabilities`**, frontend build `5.28s`)
- [x] Install `pip-audit` inside `backend/.venv` only and run full Python CVE scan (`195 → 1` unpatched upstream advisory!)
- [x] Upgrade `pillow` (`13.0.0`), `pypdf` (`7.4.2`), `pip` (`26.3.1`), `pytest` (`9.2.0`); update `backend/requirements.txt` & `THIRD_PARTY_LICENSES.md`
- [x] Document remaining unpatched `pillow 13.0.0` `CVE-2026-137940` (`PIL.ImageMath` only — zero usage in DocMorph)
- [x] Add `TrustedHostMiddleware` (`127.0.0.1`, `localhost`, `testserver`, configurable via `DOCMORPH_ALLOWED_HOSTS`) & Host/CORS tests
- [x] Verify full single-run **`pytest` (`65/65` passed)**, `ruff` (0 errors), frontend `tsc` + `build` (`5.28s`), and live Host/CORS/proxy checks
- [ ] **STOP and wait for user approval before Phase 6**

## Phase 6 — Final Documentation & GitHub Prep
- [x] Professional `README.md` (branding, tagline `Smart Document Toolkit`, 12 tools, measured benchmarks, Mermaid diagram, install/quick-start, screenshot checklist, limitations, roadmap, license)
- [x] Developer & user docs: `docs/INSTALLATION.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/RELEASE_NOTES_v1.0.0_DRAFT.md`
- [x] Beginner setup/start scripts: `setup.bat`, `start.bat`, `setup.sh`, `start.sh` (Windows verified; Unix scripts noted as untested on Linux/macOS)
- [x] GitHub templates (`.github/ISSUE_TEMPLATE/*`, `PULL_REQUEST_TEMPLATE.md`) and minimal-permission CI workflows (`backend-ci.yml`, `frontend-ci.yml`)
- [x] Repository hygiene check (zero secrets/docs/venvs/paths), `README.md` link check (`18/18` valid), `.env.example` updated (`DOCMORPH_ALLOWED_HOSTS`, `VITE_GITHUB_URL`)
- [x] Capture & visually verify 8 real synthetic screenshots in `docs/screenshots/` (`home-dark.png`, `home-light.png`, `mobile-view.png`, `smart-replace-workspace.png`, `ocr-scanner.png`, `remove-pages.png`, `live-preview.png`, `compression-result.png`) and embed them in `README.md` (`20/20` unique links valid)
- [x] Update stale `"Phase 3C Live ·"` hero pill text to `"All 12 Tools Live · Local-First · Open Source (AGPL-3.0)"` and add `fonts-dejavu-core` to `backend-ci.yml`
- [x] Final verification: **`pytest` (`65/65` passed)**, `ruff` (0 errors), frontend `tsc` + `build` (`7.28s`), `npm audit` (`0` vulns), `pip-audit` (`1` unpatched upstream non-reachable `CVE-2026-137940`)
- [x] **Owner approval:** Push to `https://github.com/krish0145/DocMorph`, create final `v1.0.0` tag & publish release

## Phase 7 — Cloud Deployment (`feature/cloud-deployment`, ₹0 Render Free Target)
### 7A — Cloud Deployment Readiness Audit
- [x] Branch `feature/cloud-deployment` created cleanly without touching `v1.0.0`
- [x] Audit all 12 tools, Windows/localhost refs, external deps, Render Free constraints, security, privacy, and AGPL-3.0 Section 13
- [x] Write `CLOUD_DEPLOYMENT_PLAN.md`

### 7B — Docker Configuration & Cloud Security Hardening
- [x] Verify Pillow `CVE-2026-137940` directly against PyPI (`13.0.0` latest; `13.1.0` not yet released) & `pip-audit`/`npm audit`
- [x] Implement `local` vs `cloud` config profiles (`20 MiB`/file, `50 MiB` merge, `10` files, `100` pages, `10` OCR pages, `1` worker, `15m` TTL, `250 MiB` storage cap, `3` queued jobs, `15` docs/session)
- [x] Bounded chunk-body streaming, per-IP rate limiting (trusted-proxy aware), POSIX process-group cleanup, non-blocking preview/analyze routes, preview lock pruning, `Content-Disposition` sanitization, cloud HSTS/CSP
- [x] Same-origin SPA serving in `main.py` (preserving local dev behavior) + deployment-mode-aware UI privacy & AGPL-3.0 Corresponding Source links
- [x] Create multi-stage non-root `Dockerfile`, `.dockerignore`, and `render.yaml` (`plan: free`, `autoDeploy: false`)
- [x] Add `backend/tests/test_phase7b_cloud_security.py` & verify **`pytest` (`72/72` passed)**, `ruff` (0 errors), `pip check`, `tsc` + `vite build` (`9.30s`)
- [ ] **Blocked locally:** Docker 512 MB / 0.1 CPU container runtime test (Docker not installed on this Windows host)
- [x] Create `CLOUD_SECURITY_REPORT.md` & update continuity docs

### 7C — Constrained Docker Validation & Resource Hardening
- [x] Audit & close `heavy_job_semaphore` coverage gap (all 14 job ops + 3 `.doc` analyze routes)
- [x] Harden trusted-proxy IP resolution (`True-Client-IP`/`CF-Connecting-IP` + configurable `DOCMORPH_TRUSTED_PROXY_HOPS`)
- [x] Audit transitive `ImageMath` usage across installed Python packages & document `CVE-2026-137940` honestly
- [x] Create `scripts/cloud_smoke_test.py` (12 tools, security, concurrency, memory/OOM/orphan checks, synthetic fixtures only)
- [x] Create `.github/workflows/cloud-validation.yml` (`--memory=512m --memory-swap=512m --cpus=0.1`)
- [x] Verify locally (`73/73` pytest, Ruff, `pip check`, frontend build `7.11s`, YAML + AST checks) & write `CLOUD_VALIDATION_REPORT.md`
- [x] Push `feature/cloud-deployment` to run Cloud Docker Validation #1 (11/12 tools passed; `174.1 MB / 512 MB` peak RAM)
- [x] **Phase 7C.1:** Fix Remove Pages (`remaining_pages`) & Merge (`total_pages`) smoke-test mismatches, add real downloaded PDF content checks, add spoofed-XFF live rate-limit check, declare `DOCMORPH_TRUSTED_PROXY_HOPS="0"` (`73/73` pytest, Ruff, build `5.86s`)
- [x] Cloud Docker Validation #2 passed **12/12 tools** (`startup: 12.03s`, `peak: 173.4 MiB / 512 MiB`, `OOMKilled: False`, `UID: 10001`)
- [x] **Phase 7C.2:** Return explicit `404` for disabled `/docs`/`/redoc`/`/openapi.json` in SPA fallback, add `tini` PID 1 to `Dockerfile`, fix `_check_orphans` self-match + `chk_posix_killpg` zombie reaping check, verify `0`-byte temp cleanup across uploads/documents/jobs (`74/74` pytest, Ruff, build `6.01s`)
- [x] Cloud Docker Validation #3 passed all infra, security, lifecycle & cleanup checks (`185.6 MiB / 512 MiB`, `OOMKilled: False`, `0` orphans, `0` zombies, `0 B` temp)
- [x] **Phase 7C.3:** Accurate remaining-window `Retry-After`, dedicated bounded `job_status` bucket (`60/min`), adaptive polling & bounded `429` recovery in frontend (`api.ts`, `useJobMonitor.ts`) and `scripts/cloud_smoke_test.py` (`75/75` pytest, Ruff, build `6.64s`)
- [x] Two independent constrained runs (**Validation #4 & #5** on `b7e2533`) passed 100% green under `512 MiB` / no extra swap / `0.1 CPU`

### 7D — Render Free Deployment Preparation (Local Only)
- [x] Record Validation #4 & #5 results in continuity & validation docs
- [x] Add defense-in-depth `validate_tiff_safety()` rejecting signed 32-bit mode-`I` TIFFs (`CVE-2026-137940` interim mitigation; `13.0.0` still latest on PyPI)
- [x] Add opt-in non-sensitive `GET /api/v1/diagnostics/proxy` (disabled by default; token-protected)
- [x] Add optional restricted-preview access gate (`DOCMORPH_ACCESS_GATE_TOKEN`; `/api/v1/health` exempted)
- [x] Update `render.yaml` (`branch: feature/cloud-deployment`, exact AGPL `DOCMORPH_SOURCE_URL`, `autoDeploy: false`) and write `RENDER_DEPLOYMENT_GUIDE.md`
- [x] Verify full backend `pytest` (`78` tests), Ruff, `pip check`, frontend build, and `render.yaml` YAML check
- [x] **Phase 7D.1:** Reproduce & fix Render internal health-check HTTP `400` (`_HealthExemptTrustedHostMiddleware` for exact `GET`/`HEAD /api/v1/health` only, keeping strict host checks on all other routes, plus smoke-test probe simulation; `79/79` pytest, Ruff, build)

### 7E — Live Render Security Verification (`docmorph-992a.onrender.com`)
- [x] All 12 tools passed manual online testing on Render Free (`512 MB RAM`, `0.1 CPU`)
- [x] Verified `Secure; HttpOnly; SameSite=Lax` cookies, owner `200`, cross-session `GET`/`DELETE` `403`, cleanups `200`, post-cleanup `404`
- [x] Verified `/docs`, `/redoc`, `/openapi.json`, and invalid diagnostic token all return `404`
- [x] Verified proxy behavior (`true-client-ip`, `https`, `CF-Connecting-IP` spoof → Cloudflare 1000, `XFF` spoof hop count `3 → 4`)

### 7F — Final Security Hardening Before Public Launch
- [x] Harden `get_client_ip()` and `proxy_header_diagnostics()` to never trust client-controlled leftmost `X-Forwarded-For` (`trusted_proxy_hops=0` falls back conservatively to socket peer if edge headers are absent/malformed)
- [x] Minimize cloud `GET /api/v1/health` to `{"status","app","version"}` while keeping full local-mode metadata & `HEAD` `200` (updated `BackendStatusStrip.tsx`, `types/api.ts`, `scripts/cloud_smoke_test.py`)
- [x] Audit all 9 `Image.open` sites; add defense-in-depth mode-`I` skip to `image_extractor.py`; re-verify `pip-audit` (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []`) and `npm audit` (`0` vulnerabilities)
- [x] Add regression tests (`80/80` pytest passed, `ruff` clean, `pip check` clean, frontend `tsc` + `vite build` `7.41s`)
- [x] Update `CLOUD_SECURITY_REPORT.md`, `RENDER_DEPLOYMENT_GUIDE.md`, `PROJECT_STATUS.md`, `TASKS.md`, `HANDOVER.md`, and `CHANGELOG.md`
- [x] Cloud Docker Validation Run #6 (`42fefef`) & Run #7 (`f2785cc`) both completed `success`; temporary diagnostic env vars removed by owner

### 7G — Final Proxy Security Fix
- [x] Explicitly disable Uvicorn `ProxyHeadersMiddleware` via `--no-proxy-headers` in `Dockerfile` (removing `--proxy-headers --forwarded-allow-ips=*`)
- [x] Add pure-ASGI `_ForwardedProtoMiddleware` (`main.py`) updating `scope["scheme"]` only (`http`/`https`) without mutating `scope["client"]`
- [x] Add live `uvicorn --no-proxy-headers` integration test & `_ForwardedProtoMiddleware` unit test (`test_phase7b_cloud_security.py`) + no-edge XFF smoke test (`scripts/cloud_smoke_test.py`)
- [x] Fix cloud-mode homepage `"zero cloud uploads"` copy (`HomePage.tsx`), stale `config.py` comment, and add `concurrency` (`cancel-in-progress: true`) to `cloud-validation.yml`
- [x] Verify full backend **`pytest` (`82/82` passed in `100.16s`)**, `ruff` clean, `pip check` clean, YAML/syntax checks, frontend `tsc` + `vite build` (`6.00s`), `npm audit` (`0` vulns), `pip-audit` (`1` unpatched upstream `CVE-2026-137940`)
- [x] Cloud Docker Validation Run #8 (`60a4051`) completed **`success`**

### 7H — Final Pillow Security Remediation (`CVE-2026-137940`)
- [x] Verify official PyPI, `GHSA-rr9w-vmjp-9cg9`, and `python-pillow/Pillow` Git tags (`13.0.0` remains latest; `fixed=null`)
- [x] Scan `backend/app` and all installed third-party packages for `ImageMath`/`_imagingmath`/`lambda_eval` (**0 matches**)
- [x] Add shared `ensure_safe_pil_image(im)` (`security.py`) across all untrusted `Image.open` paths (`file_converter.py`, `ocr_service.py`, `pdf_compressor.py`, `image_extractor.py`, `watermark_service.py`) + cloud `capabilities` note (`system.py`)
- [x] Add 8 regression tests (`test_phase7h_pillow_security.py`); run full `pytest`, `ruff`, `pip check`, `pip-audit`, `npm audit`, and frontend build (`9.03s`)
- [x] Push `1c4e70d` & confirm **Cloud Docker Validation Run #9** completed **`success`**
- [x] Public Render Free deployment live at `https://docmorph-992a.onrender.com/` (access gate removed, all 12 tools live, minimized `/api/v1/health`, docs & diagnostics disabled, manual merge verified)

### 7I — Final Public Launch & Project Closure
- [x] Verify Git state (`feature/cloud-deployment`, `1c4e70d`), `v1.0.0` tag (`cbba88b`), Run #9 (`success`), and live `/api/v1/capabilities` & `/api/v1/health`
- [x] Diagnose outdated AGPL Corresponding Source link (`https://github.com/krish0145/DocMorph/tree/4f8539c` lives in Render env var `DOCMORPH_SOURCE_URL`, not Git; `render.yaml` already points to `feature/cloud-deployment`)
- [x] Update `README.md` with Live Demo link, hosted limits table, privacy warning, TTL deletion policy, Render Free cold-start limitation, and `90` tests / Phase 7H security summary
- [x] Fix remaining misleading local-only copy & hardcoded merge limits (`DocMorphLogo.tsx`, `tools.ts`, `HomePage.tsx`, `OcrScannerPage.tsx`, `ExtractTextPage.tsx`, `CompressDocumentsPage.tsx`, `MergePdfPage.tsx`)
- [x] Recheck `pip-audit` (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []`; 68 other packages clean) & `npm audit` (`0` vulnerabilities)
- [x] Run full backend **`pytest` (`90/90` passed in `84.41s`)**, `ruff` clean, `pip check` clean, frontend `typecheck` + `build` (`6.32s`)
- [ ] **Owner action required:** Update Render env var `DOCMORPH_SOURCE_URL` from `.../tree/4f8539c` to match the deployed revision (`https://github.com/krish0145/DocMorph/tree/1c4e70d` or `.../tree/feature/cloud-deployment`) for **AGPL-3.0 Section 13** compliance
- [ ] **Owner approval:** Push Phase 7I commit to `origin/feature/cloud-deployment` (and decide separately whether to redeploy Render or merge to `main`, keeping `v1.0.0` untouched)
