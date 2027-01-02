# Changelog

All notable changes to DocMorph will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] - Phase 7I (`feature/cloud-deployment`, local commit)

### Changed
- **Documentation & Live Demo (`README.md`):** Added public Live Demo link (`https://docmorph-992a.onrender.com/`), hosted vs. local limits table, cloud privacy warning, 15-minute TTL deletion policy, Render Free cold-start limitations, updated `90` test count, and Phase 7H security audit summary.
- **Cloud-accurate UI copy (`DocMorphLogo.tsx`, `tools.ts`, `HomePage.tsx`, `OcrScannerPage.tsx`, `ExtractTextPage.tsx`, `CompressDocumentsPage.tsx`, `MergePdfPage.tsx`):** Replaced remaining static `"Local Toolkit"` / `"locally"` / `"up to 50"` / `"1 GB"` text with mode-neutral or live-limit-driven copy (merge queue now shows dynamic `max_merge_files` and `max_combined_upload_bytes`, OCR shows `Server` vs. `Local`).

### Verified
- Public Render Free deployment live at `https://docmorph-992a.onrender.com/` (all 12 tools accessible without token, minimized `/api/v1/health`, disabled `/docs` & diagnostics, manual merge verified); **Cloud Docker Validation Run #9 (`1c4e70d`) `success`**.
- Identified outdated live AGPL link (`https://github.com/krish0145/DocMorph/tree/4f8539c`) originates in Render's `DOCMORPH_SOURCE_URL` environment variable (zero matches in Git; `render.yaml` already uses `feature/cloud-deployment`). Documented for owner update in Render Dashboard.
- **`90/90` backend `pytest` passed (`84.41s`)**, `ruff` clean, `pip check` clean, frontend `tsc` + `vite build` passed (`6.32s`), `npm audit` `0` vulnerabilities, `pip-audit` (`2027-01-02`) `1` unpatched upstream (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []`).

## [Unreleased] - Phase 7H (`feature/cloud-deployment`, local commit)

### Security
- **Unified Pillow `CVE-2026-137940` defense-in-depth (`security.py`, `file_converter.py`, `ocr_service.py`, `pdf_compressor.py`, `image_extractor.py`, `watermark_service.py`):** Added shared `ensure_safe_pil_image(im)` helper rejecting signed 32-bit mode-`I` images and TIFF tag `BitsPerSample >= 32` + `SampleFormat == 2` across **every** untrusted `Image.open` decode path (preserving safe embedded images in PDF/DOCX and normal 8-bit TIFF workflows).
- **Honest cloud capability disclosure (`system.py`):** Added cloud-mode `capabilities` note stating signed 32-bit mode-`I` TIFFs and `>64`-frame TIFFs are blocked pending upstream Pillow `13.1.0+`.

### Verified
- Confirmed via PyPI JSON, GitHub Advisory API (`GHSA-rr9w-vmjp-9cg9`), `python-pillow/Pillow` tags, and `pip-audit` that `pillow 13.0.0` remains latest with no patched release (`fix_versions: []`). Scanned `backend/app` and all installed third-party packages: **0 `ImageMath` / `_imagingmath` / `lambda_eval` references**.
- Added `backend/tests/test_phase7h_pillow_security.py` (8 regression tests), verified **`90/90` backend `pytest` passed (`82.74s`)**, `ruff` clean, `pip check` clean, frontend build `9.03s`, `npm audit` `0` vulnerabilities, and Cloud Docker Validation **Run #8 (`60a4051`) `success`**.

## [Unreleased] - Phase 7G (`feature/cloud-deployment`)

### Security
- **Disable Uvicorn proxy header rewriting (`Dockerfile`, `main.py`):** Replaced `--proxy-headers --forwarded-allow-ips=*` with explicit `--no-proxy-headers` so `scope["client"]` always preserves the real socket peer address instead of being overwritten by client-controlled leftmost `X-Forwarded-For`. Added pure-ASGI `_ForwardedProtoMiddleware` (enabled only when `trust_proxy_headers=True`) to propagate rightmost `x-forwarded-proto` (`http`/`https`) into `scope["scheme"]` without touching `scope["client"]`.
- **Live Uvicorn & smoke-test verification (`test_phase7b_cloud_security.py`, `scripts/cloud_smoke_test.py`):** Added live `uvicorn --no-proxy-headers` integration test verifying `selected_source == "socket"`, `forwarded_proto == "https"`, and `429` enforcement under rotating spoofed `X-Forwarded-For` without edge headers; fixed `HttpSession` to omit `True-Client-IP` when `client_ip=""` and added a no-edge spoofed-XFF check to `scripts/cloud_smoke_test.py`.

### Fixed
- **Cloud-mode homepage copy (`HomePage.tsx`):** Updated catalog subtitle so cloud deployments display temporary hosted processing (`{ttlMinutes}-minute auto-delete`) instead of `"live locally ... zero cloud uploads"`.
- **Config comment & CI queue hygiene (`config.py`, `cloud-validation.yml`):** Removed outdated `leftmost XFF` comment and added `concurrency` (`cancel-in-progress: true`) to `cloud-validation.yml`.

### Verified
- `82/82` backend `pytest` passed (`100.16s`), `ruff` clean, `pip check` clean, YAML/syntax checks passed, frontend `tsc` + `vite build` passed (`6.00s`), `npm audit` `0` vulnerabilities, `pip-audit` `1` unpatched upstream (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []`). Prior Cloud Docker Validation Runs #6 (`42fefef`) and #7 (`f2785cc`) both completed `success`.

## [Unreleased] - Phase 7F (`feature/cloud-deployment`)

### Security
- **Conservative proxy IP fallback (`rate_limiter.py`, `system.py`):** Never trusts client-controlled leftmost `X-Forwarded-For` values. With `trusted_proxy_hops=0` (Render/Cloudflare default), accepts only edge-overwritten `True-Client-IP` / `CF-Connecting-IP` and falls back to socket peer if absent or malformed; reads `X-Forwarded-For` right-to-left (`parts[-trusted_proxy_hops]`) and `X-Real-IP` only when `trusted_proxy_hops >= 1` and sufficient hops exist.
- **Minimized cloud health response (`system.py`, `schemas/common.py`, `frontend/src/types/api.ts`, `BackendStatusStrip.tsx`):** Public cloud `GET /api/v1/health` now returns strictly `{"status": "ok", "app": "DocMorph", "version": "1.0.0"}` (`response_model_exclude_none=True`); full operational fields remain preserved in `local` mode and `HEAD /api/v1/health` remains `200`.
- **Pillow `CVE-2026-137940` defense-in-depth (`image_extractor.py`):** Audited all 9 `Image.open` sites and added signed 32-bit mode-`I` raster skipping for embedded `word/media/*` images. Re-verified `pip-audit` (`pillow 13.0.0`, `fix_versions: []` — upstream patch still pending) and `npm audit` (`0` vulnerabilities).

### Verified
- Phase 7E live Render Free checks passed on `https://docmorph-992a.onrender.com` (12/12 tools, `Secure; HttpOnly; SameSite=Lax` cookies, cross-session `GET`/`DELETE` `403`, cleanups `200`, post-cleanup `404`, docs & invalid diag token `404`, proxy header behavior recorded).
- Added Phase 7F regression tests (`80/80` backend pytest passed in `90.40s`, `ruff` clean, `pip check` clean, frontend `tsc` + `vite build` `7.41s`, `scripts/cloud_smoke_test.py` updated to assert minimized cloud health keys).

## [Unreleased] - Phase 7D (`feature/cloud-deployment`)

### Fixed (Phase 7D.1)
- Resolved Render internal health-check HTTP `400` (`Invalid host header` from `10.237.24.252`): added pure-ASGI `_HealthExemptTrustedHostMiddleware` (`backend/app/main.py`) exempting **only** exact `GET`/`HEAD /api/v1/health` from `TrustedHostMiddleware` while keeping strict host validation on all other routes/subpaths/methods (no wildcard hosts, no weakened access gate or rate limiter).
- Added `HEAD` support to `/api/v1/health` (`system.py`), updated `render.yaml` hostname (`docmorph-992a.onrender.com`), added regression tests (`test_phase5_security.py`, `test_phase7b_cloud_security.py`), and added internal probe simulation to `scripts/cloud_smoke_test.py`.

### Added
- Defense-in-depth `validate_tiff_safety()` (`backend/app/core/security.py`) rejecting signed 32-bit mode-`I` TIFFs (`UNSAFE_TIFF_FORMAT`) as an interim mitigation for `CVE-2026-137940` while `pillow 13.0.0` remains latest on PyPI.
- Opt-in non-sensitive `GET /api/v1/diagnostics/proxy` (`system.py`), disabled by default and gated by `DOCMORPH_ENABLE_PROXY_DIAGNOSTICS` + `DOCMORPH_DIAG_TOKEN`, returning header-presence metadata without raw IPs, tokens, or PII.
- Optional restricted-preview access gate (`DOCMORPH_ACCESS_GATE_TOKEN` in `main.py`, `/api/v1/health` exempted) supporting `X-DocMorph-Access` header and one-time `/?access=<token>` `303` cookie handshake.
- `RENDER_DEPLOYMENT_GUIDE.md` with step-by-step Render Free setup, staging verification, and go-public checklists; updated `render.yaml` (`branch: feature/cloud-deployment`, exact AGPL `DOCMORPH_SOURCE_URL`, `DOCMORPH_RATE_LIMIT_JOB_STATUS_PER_MINUTE="60"`).

### Verified
- Recorded two independent green constrained Docker validation runs (**#4 & #5** on `b7e2533`, `512 MiB` RAM / no extra swap / `0.1 CPU`).

## [Unreleased] - Phase 7C (`feature/cloud-deployment`)

### Fixed (Phase 7C.3)
- Computed accurate remaining-window `Retry-After` seconds inside `SlidingWindowRateLimiter` (`rate_limiter.py`, `exceptions.py`, `main.py`) instead of hardcoded `60`.
- Added dedicated bounded `job_status` rate-limit bucket (`DOCMORPH_RATE_LIMIT_JOB_STATUS_PER_MINUTE=60` in cloud mode) for read-only `GET /api/v1/jobs/{job_id}` polling so status checks never starve upload/download budgets while still blocking abusive polling.
- Upgraded `frontend/src/services/api.ts` (`ApiError.status`/`retryAfterSeconds`, bounded `429` retry on idempotent chunk `PUT`s only) and `frontend/src/hooks/useJobMonitor.ts` (adaptive `1.5s–4s` polling, bounded `429` recovery without resubmitting jobs).
- Updated `scripts/cloud_smoke_test.py` `wait_job()` to poll adaptively (`2.0s–4.0s`) and respect bounded `Retry-After`, plus added regression tests (`75/75` backend pytest passing, frontend build `6.64s`).

### Fixed (Phase 7C.2)
- Explicit `404` JSON response for disabled `/docs`, `/docs/*`, `/redoc`, `/redoc/*`, and `/openapi.json` inside `serve_spa` (`main.py`) so SPA fallback never returns `200 index.html` in cloud mode; local-mode Swagger verified intact with SPA `dist` mounted.
- Added **`tini`** as PID 1 (`ENTRYPOINT ["/usr/bin/tini", "--"]`) in `Dockerfile` to reap reparented zombie descendants and forward `SIGTERM`; hardened `ProcessLookupError`/`OSError` handling in `run_safe_subprocess` (`security.py`).
- Fixed `_check_orphans` self-match bug in `scripts/cloud_smoke_test.py` (excludes self/parent/PID 1, separates live orphans from zombies via `/proc/<pid>/stat`), updated `chk_posix_killpg` (`timeout=3` for `0.1 CPU`, polls `/proc/{cpid}/stat` for reaping with full diagnostics), and added explicit job deletion + `uploads/`/`documents/`/`jobs/` byte breakdown verifying `0` leaked bytes (Run #2's `153,452 B` were completed job outputs awaiting TTL expiration).
- Added regression tests for disabled docs vs local Swagger with SPA mounted and failed/timed-out job temp cleanup (`74/74` backend pytest passing).

### Fixed (Phase 7C.1)
- Fixed smoke-test response-field mismatches discovered in Cloud Docker Validation #1 (`11/12` passed, `174.1 MB / 512 MB` peak RAM): `page_remover.py` returns `remaining_pages` (not `output_pages`) and `pdf_merger.py` returns `total_pages` (not `output_pages`, which logged `Nonep`).
- Strengthened `scripts/cloud_smoke_test.py` to download and inspect actual PDF bytes via PyMuPDF for Remove Pages (`Page 1` & `Page 3` retained, `Page 2` removed) and Merge Files (`5` pages with PDF + DOCX content), verify Split ZIP flags, and rotate spoofed `X-Forwarded-For` headers during live `429` rate-limit testing.
- Explicitly configured `DOCMORPH_TRUSTED_PROXY_HOPS="0"` in `render.yaml` and `.github/workflows/cloud-validation.yml`.

### Added
- Constrained Docker validation workflow (`.github/workflows/cloud-validation.yml`) running the production image under `--memory=512m --memory-swap=512m --cpus=0.1` on `ubuntu-latest` with `permissions: contents: read`.
- Zero-dependency synthetic smoke test script (`scripts/cloud_smoke_test.py`) covering all 12 tools, non-root execution, SPA/HSTS/CSP/404, LibreOffice + Tesseract (`eng`/`hin`/`guj`), cookie flags, cross-session isolation, oversized chunk cap, per-IP rate limiting, simultaneous heavy-job serialization, POSIX `os.killpg` grandchild cleanup, peak memory (`docker stats`), OOM flag, orphan process check, and temp storage cleanup.
- `CLOUD_VALIDATION_REPORT.md` distinguishing locally executed tests from pending GitHub Actions container tests.

### Fixed
- Expanded `heavy_job_semaphore` coverage to **all 14 job operations** (`job_manager.py`) and guarded legacy `.doc` calls inside all 3 synchronous `analyze` routes (`tools.py`) via `_doc_conversion_guard`.
- Hardened proxy IP resolution (`rate_limiter.py`, `config.py`): prefers `True-Client-IP` / `CF-Connecting-IP` on Render/Cloudflare, adds `DOCMORPH_TRUSTED_PROXY_HOPS` for right-to-left hop selection on standard appending proxies, and strictly ignores proxy headers when `trust_proxy_headers=False`.
- Verified transitive `ImageMath` scan across installed Python deps and noted honestly that unused imports reduce exposure without replacing an upstream Pillow patch (`73/73` backend pytest passing).

## [Unreleased] - Phase 7B (`feature/cloud-deployment`)

### Added
- **Local vs. cloud deployment profiles (`backend/app/config.py`):** Preserves all local defaults (`500 MiB`/file, `2,000` pages, `500` OCR pages); `DOCMORPH_DEPLOYMENT_MODE=cloud` applies conservative Render Free provisional limits (`20 MiB`/file, `50 MiB` merge, `10` merge files, `100` PDF pages, `10` OCR pages, `2 MiB` chunks, `1` worker, `1` heavy job, `3` queued jobs, `15` docs/session, `250 MiB` runtime storage, `900s` TTL, `120s` timeout, `128 MiB` free-disk floor, `cookie_secure=True`, `trust_proxy_headers=True`, `rate_limit_enabled=True`, `enable_api_docs=False`).
- **Cloud security hardening:** Bounded streaming chunk reads (`uploads.py`), sliding-window per-IP rate limiter (`rate_limiter.py`), global runtime storage & job queue bounds, single-slot heavy-job semaphore (`job_manager.py`, `documents.py`), POSIX process-group cleanup on subprocess timeout (`security.py`), threadpool execution for blocking preview/analyze routes, preview lock pruning, `Content-Disposition` filename sanitization on `stream_preview_pdf`, and cloud HSTS + PDF.js-compatible CSP headers (`main.py`).
- **Docker & Render blueprint:** Multi-stage non-root `Dockerfile` (`node:22-alpine` → `python:3.12-slim`, `libreoffice-writer`/`core`, `tesseract-ocr-{eng,hin,guj,osd}`, Noto/Lohit/DejaVu Indic fonts, health check), `.dockerignore`, and `render.yaml` (`plan: free`, `autoDeploy: false`).
- **Same-origin SPA serving (`main.py`):** Serves compiled `frontend/dist` with `/assets` mount, traversal protection, SPA fallback, and `404` JSON on unknown `/api/*` paths when present; local dev behavior unchanged.
- **Deployment-mode-aware UI & AGPL-3.0 disclosures:** Added `DeploymentProvider` (`useDeploymentInfo.tsx`), cloud banners/copy on `ToolPageShell`, `UploadZone`, `HomePage`, `PrivacyPage`, `BackendStatusStrip`, and `HeroVisual`, and prominent AGPL-3.0 Corresponding Source links in `Footer`, `PrivacyPage`, and `AboutPage`.
- **Tests & docs:** `backend/tests/test_phase7b_cloud_security.py` (7 tests) and `CLOUD_SECURITY_REPORT.md` (`72/72` backend pytest passing, `ruff` 0 errors, frontend build `9.30s`).

### Verified
- Confirmed directly via `pip index versions pillow` and `pip-audit --format json` that `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`, unused `PIL.ImageMath`) remains unpatched on PyPI (`pillow 13.0.0` latest; `13.1.0` not yet released). `npm audit`: `0 vulnerabilities`. Docker is not installed on this host, so container runtime testing remains pending.

## [1.0.0] - 2026-12-27 (Release Candidate — All 12 Tools Live)

### Changed
- Synchronized application version metadata to **`1.0.0`** across `Footer.tsx` (`v1.0.0 · All 12 Tools Live`), `frontend/package.json`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/pyproject.toml`, `README.md`, `SECURITY.md`, and backend health tests.
- Updated documented minimum runtime versions to match actual installed dependency requirements: **`Python 3.12+`** (required by `numpy 2.5.5`) and **`Node.js 20+`** (required by `react-router-dom` v7 & `pdfjs-dist`; added `"engines": { "node": ">=20.0.0" }` to `frontend/package.json`).
- Refreshed `home-dark.png`, `home-light.png`, and `compression-result.png` screenshots showing `v1.0.0` labels.

## [1.0.0-draft] - 2026-12-27 (Phase 6 — Documentation, Installation & Release Prep)

### Added
- Professional `README.md` with branding, tagline (`Smart Document Toolkit`), all 12 tools, measured Phase 4 benchmarks, Mermaid architecture diagram, quick-start, screenshot checklist, limitations, roadmap, and license notices.
- Documentation suite: `docs/INSTALLATION.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `docs/RELEASE_NOTES_v1.0.0_DRAFT.md`, `CONTRIBUTING.md`, and `SECURITY.md`.
- Beginner setup & launcher scripts: `setup.bat`, `start.bat`, `setup.sh`, `start.sh` (localhost binding, port checks, space-safe paths, optional Tesseract/LibreOffice detection).
- GitHub templates (`.github/ISSUE_TEMPLATE/bug_report.yml`, `feature_request.yml`, `PULL_REQUEST_TEMPLATE.md`) and free public GitHub Actions CI workflows (`backend-ci.yml`, `frontend-ci.yml`, minimal `contents: read` permissions).
- Updated `.env.example` with `DOCMORPH_ALLOWED_HOSTS` and `VITE_GITHUB_URL=https://github.com/krish0145/DocMorph`.

### Added (Final Release Prep)
- Captured and embedded 8 real application screenshots (`docs/screenshots/*.png`) using clean synthetic fixtures only: `home-dark.png`, `home-light.png`, `mobile-view.png`, `smart-replace-workspace.png`, `ocr-scanner.png`, `remove-pages.png`, `live-preview.png`, and `compression-result.png`.
- Added `fonts-dejavu-core` to `.github/workflows/backend-ci.yml` for crisp Ubuntu CI OCR test rendering.
- Updated homepage hero pill text from stale `"Phase 3C Live"` to `"All 12 Tools Live · Local-First · Open Source (AGPL-3.0)"`.

### Verified
- `pytest`: `65/65` passed (`84.80s`). `ruff`: 0 errors. Frontend `tsc --noEmit && vite build`: passed (`7.28s`). `npm audit`: `0` vulnerabilities. `pip-audit`: `1` unpatched upstream (`CVE-2026-137940`, unused `PIL.ImageMath`). `README.md` links & images: `20/20` valid. Hygiene scan: clean.

## [0.5.1] - 2026-12-27 (Phase 5.1 — Final Security Closure)

### Security
- Upgraded `react-router-dom` from `6.28.1` to `7.18.8` (**`npm audit`: `0 vulnerabilities`**).
- Installed `pip-audit` inside `backend/.venv` only and upgraded vulnerable Python packages: `pillow` `11.3.0 → 13.0.0`, `pypdf` `5.9.0 → 7.4.2`, `pip` `25.0.1 → 26.3.1`, and `pytest` `8.4.2 → 9.2.0` (`195 → 1` unpatched upstream advisory `CVE-2026-137940` in `PIL.ImageMath`, unused by DocMorph).
- Added `TrustedHostMiddleware` (`DOCMORPH_ALLOWED_HOSTS`, defaulting to `127.0.0.1,localhost,testserver`) to prevent DNS rebinding against local FastAPI.
- Verified full single-run backend `pytest` (`65/65` passed, `76.71s`), `ruff` (0 errors), frontend `tsc --noEmit && vite build` (`5.28s`), and live Host/CORS/proxy checks.

## [0.5.0] - 2026-12-27 (Phase 5 — Security, Privacy & Quality Assurance)

### Security
- Added `validate_docx_archive_safety()` in `backend/app/core/security.py` blocking ZIP bombs (`>100×` ratio or `>512 MiB` uncompressed), `>5,000` entries, path-traversal ZIP members (`../` or absolute), and embedded VBA macros (`word/vbaProject.bin`, `vbaData.xml`).
- Added HTTP security headers middleware in `backend/app/main.py` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`).
- Re-sanitized `Content-Disposition` filename in `stream_document_file` (`backend/app/api/routes/documents.py`).
- Fixed terminal-status cleanup ordering race in `backend/app/core/job_manager.py` (removes `record.work_dir` before publishing `FAILED`/`CANCELLED` status).

### Added / Updated
- Created `SECURITY_REPORT.md` documenting findings, mitigations, `npm audit` upstream advisories (`react-router-dom` v6→v7 deferred cleanly), Git-history secret/hygiene audit, privacy verification, and release readiness.
- Updated `THIRD_PARTY_LICENSES.md` with exact installed Python package versions and verified licenses via `importlib.metadata`.
- Added 14 synthetic security tests in `backend/tests/test_phase5_security.py`.

## [0.4.0] - 2026-12-27 (Phase 4 — Performance Optimization & Resource Management)

### Improved
- **Single-pass incremental OCR (`ocr_service.py`):** Replaced redundant per-page Tesseract calls (up to 3× per page) with single-pass `image_to_data` (TXT/DOCX) and single-pass `image_to_pdf_or_hocr` + PyMuPDF text extraction (searchable PDF), plus incremental page-by-page `Image.frombytes` rendering (2.29× faster searchable PDF OCR, 1.46× faster TXT OCR).
- **Immediate temp storage cleanup:** Removed intermediate subdirectories right after final output assembly in `smart_replace_workspace.py` (-64–67% disk), `pdf_splitter.py` (-86.8% disk), `pdf_merger.py` (-41.7% disk), and `documents.py` (`_preview_tmp`).
- **Cooperative job timeout (`job_manager.py`):** Enforced `settings.job_timeout_seconds` inside `JobRecord.check_cancelled()`, returning `PROCESSING_TIMEOUT` and cleaning `work_dir` automatically.
- **PDF.js memory safety (`LivePreview.tsx`):** Added explicit `loadedDoc.destroy()` cleanup on URL change/unmount and a search cancellation token.

### Added
- Reproducible synthetic benchmark script `scripts/benchmark_phase4.py` and measured before/after report `PERFORMANCE_REPORT.md`.
- Phase 4 resource tests in `backend/tests/test_phase4_resources.py` (`49/49` backend tests passing, `ruff`: 0 errors, frontend build: `6.38s`).

## [0.3.0] - 2026-12-27 (Phase 3E — Final Integration & Polish)

### Fixed
- **Unicode `TXT/MD → PDF` rendering (`file_converter.py`):** Non-Latin-1 text (Hindi Devanagari, Gujarati, etc.) now renders via isolated LibreOffice/HarfBuzz HTML→PDF conversion using system/Noto Indic fonts (`Nirmala UI`, `Noto Sans Devanagari`, `Noto Sans Gujarati`, `DejaVu Sans`), eliminating `?` placeholders and preserving searchable Unicode text without redistributing proprietary fonts.
- **Compatibility matrix parity (`format_manager.py`, `tools.ts`):** Removed unused image rules from `extract-text` (matching `text_extractor.py` and `ExtractTextPage.tsx`), added `.tif` alongside `.tiff` on `merge-pdf` and `convert-files`, and added `'TXT'`, `'MD'` badges to `Merge Documents`.

### Verified
- Added `backend/tests/test_phase3e_integration.py` covering Unicode Hindi/Gujarati `TXT → PDF`, DOCX header `<w:jc>` right-alignment & bold XML preservation after Smart Replace, 12-tool compatibility matrix parity, invalid/corrupted/bad-page-range handling, and `eng`/`hin`/`guj` Tesseract packs.
- Full backend `pytest`: `45/45` passed (`87.55s`). Backend `ruff check app tests`: 0 errors. Frontend `tsc --noEmit && vite build`: passed (`6.83s`). Live Vite proxy E2E probe verified Unicode `TXT → PDF` (`render_engine: libreoffice_unicode`, `has_qmark: False`, `has_en: True`, `has_hi: True`, `has_gu: True`).

## [0.3.0-rc.5] - 2026-12-27 (Phase 3D.4 — Simplify Smart Replace & Defer Image OCR Edit)

### Removed / Deferred
- Removed experimental **Image OCR Edit** from the active Smart Replace release and deferred it to a future post-launch roadmap item. Preserved in Git history at commits `15bad28`, `888e1f9`, and `af0f3ac` (see `PROJECT_STATUS.md` for restoration commands).
- Removed `backend/app/services/image_text_editor.py`, `frontend/src/components/smart-replace/ImageOcrEditPanel.tsx`, and endpoints:
  - `POST /api/v1/smart-replace/image-ocr/detect`
  - `POST /api/v1/smart-replace/image-ocr/edit`
  - `GET /api/v1/smart-replace/workspace/{document_id}/images`
  - `GET /api/v1/smart-replace/workspace/{document_id}/images/{image_key}`
  - `POST /api/v1/smart-replace/workspace/image-ocr/detect`
- Removed standalone image formats (`.png`, `.jpg`, `.jpeg`, `.webp`) from `smart-replace` rules in `format_manager.py`, `tools.ts`, and `SmartReplacePage.tsx` upload validation.

### Improved
- Streamlined **Smart Replace** into a clean, evenly distributed 3-tab unified workspace (**Text Replace**, **Smart Dates**, **Page Numbers**) for **PDF, DOCX, and DOC**, preserving `DD/MM/YYYY` auto-formatting, leap-year validation, calendar picker, Undo/Redo, Reset Changes, conflict detection, unified review, single export, and byte-for-byte no-op preservation.
- All standalone OCR features (**OCR Scanner** with `eng`/`hin`/`guj`, **Extract Text Mode B**, **Searchable PDF**, **Extract Images**) and all **12 main tools** remain fully functional.

### Verification
- Full backend `pytest`: `40/40` passed (`78.82s`). Backend `ruff check app tests`: 0 errors. Frontend `tsc --noEmit && vite build`: passed (`7.37s`). Live Vite proxy E2E probe passed (12/12 tools, removed endpoints return `404`, combined PDF Text + Date + Page Numbers verified).

## [0.3.0-rc.4] - 2026-12-27 (Phase 3D.2 — Smart Replace UX Refinements)

### Improved
- **Smart Dates inputs (`DateInput.tsx`, `SmartReplacePage.tsx`, `smart_date_replace.py`):** Unified both Existing Date and Replacement Date fields with visible `DD/MM/YYYY` placeholders, normal vertical text caret (`cursor: text`), automatic `/` separator insertion while typing, optional calendar picker button, and real calendar/leap-year validation (e.g., `29/02/2024` valid, `29/02/2025` rejected) while preserving ambiguity confirmation, textual date detection, and original format preservation.
- **Focused Image OCR Review (`smart_replace_workspace.py`, `SmartReplacePage.tsx`):** Grouped OCR words into readable phrase/line regions (with wide-gap splitting so toolbar menus stay separated), enabled focused review mode by default showing only regions matching active authorized Text Replace rules or the new OCR search box, added a **Show All Detected Text** toggle with region counts and confidence scores, prefilled replacement text using matching rules, and highlighted matching/selected regions prominently in the bounding-box SVG preview while preserving all sensitivity blocks and shared-image safeguards.

### Added
- Added synthetic regression tests in `backend/tests/test_phase3d2_refinements.py` (`42/42` backend tests passing, `ruff`: 0 errors, frontend `tsc` + `vite build`: `6.85s`).

## [0.3.0-rc.3] - 2026-12-27 (Phase 3D.1 — Smart Replace Unified Workspace)

### Added
- Redesigned **Smart Replace** into a single-upload unified workspace (`smart_replace_workspace.py`, redesigned `SmartReplacePage.tsx`) combining Text Replace, Smart Dates, Page Numbers, and Document/Image OCR Edit with persistent tabs, Undo/Redo, Reset Changes, Analyze All, unified Review, Apply All, and one Final Download.
- Document-level raster image discovery across **PDF, DOCX, DOC, and standalone images** with shared-image occurrence tracking (never silently overwriting every occurrence).
- Automated sensitivity heuristics blocking OCR image edits on likely identity documents, academic credentials, or official government records (beyond checkbox acknowledgment).
- Conflict & overlap detection, deterministic 3-stage pipeline, atomic failure handling, and zero-change byte-for-byte original preservation (`37/37` tests passing).

## [0.3.0-rc.2] - 2026-12-27 (Phase 3D — OCR DOCX Fix & Smart Replace Enhancements)

### Fixed
- **OCR Scanner `.docx` support:** Added `.docx` input support across `format_manager.py`, `ocr_service.py`, `OcrScannerPage.tsx`, and `tools.ts` using the LibreOffice conversion pipeline, preserving the original DOCX and avoiding duplicate extraction of existing searchable text.

### Added
- **Smart Date Replace** (`smart_date_replace.py`, `SmartDateReplacePanel.tsx`, `/api/v1/smart-replace/dates/*`) detecting numeric/ISO/textual dates, preserving original date formats, and requiring confirmation for ambiguous numeric dates (`DD/MM` vs `MM/DD`).
- **Smart Page Number Modification** (`page_numbering.py`, `PageNumbersPanel.tsx`, `/api/v1/smart-replace/page-numbers`) supporting add/remove/replace/restart, numeric/Roman/`Page X of Y`, safe PDF margin-band detection, and native automatic Word `PAGE`/`NUMPAGES` XML fields.
- **Authorized OCR-Assisted Image Editing** (`image_text_editor.py`, `ImageOcrEditPanel.tsx`, `/api/v1/smart-replace/image-ocr/*`) with bounding-box overlay, confidence scores, mandatory authorization confirmation, OpenCV Telea inpainting, before/after preview, and original preservation.

## [0.3.0-rc.1] - 2026-12-27 (Phase 3C — All 12 Tools Live)

### Added
- **OCR Scanner** (`ocr_service.py`, `POST /api/v1/ocr`, `OcrScannerPage.tsx`) supporting `eng`, `hin`, `guj`, optional OpenCV/Pillow preprocessing, confidence score, editable preview, TXT/DOCX/Searchable PDF export.
- Enabled **Extract Text Mode B (Text + OCR)** on scanned pages without duplicating searchable text.
- **Compress Documents** (`pdf_compressor.py`, `POST /api/v1/compress`, `CompressDocumentsPage.tsx`) for PDF, DOCX, DOC, and images **without Ghostscript**, with honest `no_savings` byte-for-byte fallback.
- **Organize Documents** (`pdf_organizer.py`, `POST /api/v1/organize`, `OrganizeDocumentsPage.tsx`) with reorder, rotate, duplicate, reverse, blank insertion, and undo/redo.
- **Extract Images** (`image_extractor.py`, `POST /api/v1/extract-images`, `ExtractImagesPage.tsx`) for PDF, DOCX, and DOC with SHA-256 deduplication and JSON manifest ZIP export.
- **Add Watermark** (`watermark_service.py`, `POST /api/v1/watermark`, `AddWatermarkPage.tsx`) supporting text/tiled and PNG/JPG image watermarks across all/odd/even/range pages.

### Fixed
- Copied Tesseract `pdf.ttf`, `configs/`, and `tessconfigs/` into user-local `%LOCALAPPDATA%\DocMorph\tessdata` and used `TESSDATA_PREFIX` so searchable PDF OCR export works reliably on Windows without quoting bugs.

## [0.3.0-beta.1] - 2026-12-27 (Phase 3B — Universal Conversion & Word Support)

### Added
- Verified **LibreOffice `26.8.4.1`** headless conversion (`DOCX -> PDF` & `DOCX -> DOC`).
- Installed official **`hin`** and **`guj`** `tessdata_fast` language packs into user-local `%LOCALAPPDATA%\DocMorph\tessdata` (auto-detected by `dependencies.py`; `eng`, `guj`, `hin`, `osd` available).
- Implemented **`Convert Files`** (`backend/app/services/file_converter.py`, `POST /api/v1/convert`, `ConvertFilesPage.tsx`) supporting PDF, DOCX, DOC, TXT, MD, PNG, JPG, JPEG, WEBP, and TIFF with explicit output format selection and native/converted badges.
- Extended **Live Document Preview** (`/documents/{id}/preview-pdf`) to support `.docx` and `.doc` via cached isolated LibreOffice conversion with Word rendering disclaimer.
- Extended **Smart Replace**, **Extract Text**, **Remove Pages**, **Merge Documents** (mixed-format merging!), and **Split Documents** to handle `.docx` and legacy `.doc` seamlessly while preserving all Smart Replace fixes.
- Added `backend/tests/test_phase3b_universal.py` (`25/25` tests passing, `ruff`: 0 errors, frontend build passing).

## [0.3.0-alpha.1] - 2026-12-27 (Phase 3A — Dependencies & Format Manager)

### Added
- Installed & functionally verified **Tesseract OCR `5.4.0.20240606`** (`eng`, `osd`), **`pdf2docx 0.5.13`**, **`opencv-python-headless 5.1.0.95`**, and **`numpy 2.5.5`**. Kept Ghostscript optional/uninstalled.
- Downloaded & SHA-256 verified official **LibreOffice `26.8.4.1`** MSI (`ee44cbdb...`); silent install blocked on non-elevated shell (ready for 1-click admin install).
- Implemented centralized `backend/app/core/format_manager.py` covering `.pdf`, `.docx`, `.doc` (OLE2), `.txt`, `.md`, and image formats with native/converted rules, dependency gating, and isolated headless LibreOffice conversion helper.
- Extended `security.py` and `upload_manager.py` for legacy `.doc` (OLE2 magic bytes) and `.md` validation.
- Exposed live `compatibility` matrix in `GET /api/v1/capabilities`.
- Added `backend/tests/test_format_manager.py` (`20/20` tests passing, `ruff`: 0 errors).

## [0.2.1] - 2026-12-27 (Phase 2 Stabilization)

### Fixed
- **Smart Replace DOCX matching:** Upgraded OOXML engine to scan ALL Word XML parts (`word/document.xml`, default/first-page/even-page/custom headers & footers), `<w:txbxContent>` text boxes, `<w:sdt>` content controls, `<w:hyperlink>`, `<w:ins>`, nested tables, `<w:tab/>`, `<w:br/>`, and non-breaking spaces (`\u00a0`, `\u2007`, `\u202f`).
- **Smart Replace external relationship crash:** Guarded `rel.target_part` access with `if rel.is_external: continue` (caught by regression test with external hyperlinks).
- **Zero-match file shrinkage bug:** When `succeeded == 0` (DOCX or PDF), output is now a byte-for-byte copy of the original file (`shutil.copy2`) instead of re-serializing/shrinking the archive (fixes 541 KB → 388 KB DOCX bug).
- **Smart Replace UI:** Invalidates stale analysis/job/preview whenever rules, page ranges, or uploaded documents change; displays per-rule match counts; shows amber **"No Matching Text Found"** banner instead of misleading green success when zero replacements occur.

### Added
- Synthetic DOCX regression tests covering complex Word structures, numeric whole-word boundaries, bold run preservation, and SHA-256 byte-for-byte no-op verification (`17/17` tests passing).
- `docs/PHASE3_PLAN.md` detailing OCR-assisted image text editing, DOCX Live Preview, DOCX Remove Pages, and the Universal Document Format compatibility matrix.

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
