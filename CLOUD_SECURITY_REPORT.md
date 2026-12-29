# DocMorph — Phase 7B Cloud Security & Deployment Hardening Report

_Date: 2026-12-29 | Branch: `feature/cloud-deployment` | Existing Release: `v1.0.0` (unchanged)_

## 1. Executive Summary
Phase 7B implemented Docker packaging, `local` vs `cloud` configuration profiles, public-facing security controls, same-origin SPA serving, and deployment-mode-aware privacy/AGPL disclosures — **without modifying local defaults, merging to `main`, pushing to GitHub, or deploying publicly.**

- **Backend `pytest`:** **`72 passed in 95.48s`** (65 existing + 7 new Phase 7B tests; 0 warnings, 0 skipped).
- **Backend `ruff check app tests`:** **`All checks passed!`**
- **Backend `pip check`:** **`No broken requirements found.`**
- **Frontend `tsc --noEmit && vite build`:** **Passed (`9.30s`)**.
- **`npm audit`:** **`0 vulnerabilities`**.
- **`pip-audit`:** **`1` unpatched upstream advisory on PyPI** (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []` — see Section 2).
- **Docker container test:** **BLOCKED — Docker is not installed on this Windows host.** No container build or 512 MB/0.1 CPU runtime test was performed or claimed.

## 2. Dependency Security Verification (Honest Status)
| Check | Result | Evidence & Decision |
| :--- | :--- | :--- |
| **Pillow `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`)** | **Still unpatched on PyPI** | `pip index versions pillow` confirmed `INSTALLED: 13.0.0` and `LATEST: 13.0.0`. `pip-audit --format json` returned `"fix_versions": []`. Although secondary advisory summaries mentioned `13.1.0` as the planned target fix version, `13.1.0` is **not yet published on PyPI**. Kept `pillow>=13.0.0,<14.0` so installs/Docker builds do not break. |
| **Reachability in DocMorph** | **Not reachable** | Affects only `PIL.ImageMath` integer divide/modulo (`INT32_MIN / -1`) on mode-`I` TIFFs. Zero `ImageMath` imports or calls exist anywhere in DocMorph. |
| **All other Python packages** | **0 advisories** | Verified via `pip-audit --format json` inside `backend/.venv`. |
| **Frontend npm packages** | **0 advisories** | Verified via `npm audit` (`found 0 vulnerabilities`). |

> Re-run `pip-audit` and upgrade `pillow` immediately once `13.1.0` (or newer) publishes to PyPI. No advisories were suppressed or ignored.

## 3. Implemented Cloud Security Protections
| Control | Location | Details |
| :--- | :--- | :--- |
| **Separate `local` / `cloud` profiles** | `backend/app/config.py` | Default `deployment_mode="local"` preserves all existing local limits (`500 MiB`, `1 GiB`, `2,000` pages, `500` OCR pages). Setting `DOCMORPH_DEPLOYMENT_MODE=cloud` applies provisional limits (`20 MiB`/file, `50 MiB` merge, `10` merge files, `100` PDF pages, `10` OCR pages, `2 MiB` chunks, `40M` image pixels, `1` worker, `1` heavy job, `3` queued jobs, `15` docs/session, `250 MiB` runtime storage, `900s` TTL, `120s` timeout, `128 MiB` free-disk floor, `cookie_secure=True`, `trust_proxy_headers=True`, `rate_limit_enabled=True`, `enable_api_docs=False`). |
| **Bounded streaming chunk reads** | `backend/app/api/routes/uploads.py` | Replaced unbounded `await request.body()` with `Content-Length` pre-check + `request.stream()` byte counter capped at `chunk_size_bytes + 64 KiB` (returns `413 FILE_TOO_LARGE` immediately), validating session ownership before buffering bytes. |
| **Rate limiting & trusted-proxy IP** | `backend/app/core/rate_limiter.py`, `backend/app/main.py` | Thread-safe bounded-key sliding-window limiter (`uploads`: 20/min, `jobs`: 10/min, `api`: 60/min in cloud mode; `/api/v1/health` and `OPTIONS` exempted). Reads `X-Forwarded-For` leftmost valid IP **only** when `trust_proxy_headers=True`. Returns `429` with `Retry-After: 60`. |
| **Per-session & global resource caps** | `uploads.py`, `file_manager.py`, `job_manager.py`, `document_store.py` | Enforces `max_docs_per_session` (`SESSION_LIMIT_REACHED`), `max_runtime_storage_bytes` (`507 INSUFFICIENT_RESOURCES`), `max_queued_jobs` (`503 SERVER_BUSY`), and single-slot `heavy_job_semaphore` across OCR/conversion/merge/Smart Replace/LibreOffice preview. |
| **POSIX process-group timeout cleanup** | `backend/app/core/security.py`, `format_manager.py` | Uses `start_new_session=True` + `os.killpg(SIGKILL)` on `TimeoutExpired` on POSIX so orphaned child processes (e.g. LibreOffice `soffice.bin`) are terminated cleanly. Converts timeout into structured `CONVERSION_TIMEOUT` error. |
| **Non-blocking event loop** | `documents.py`, `tools.py` | Converted `stream_preview_pdf`, `preview_document_page`, `detect_blank_pages`, `smart_replace_analyze`, `analyze_dates`, and `workspace_analyze` from `async def` to `def` (threadpool execution) so LibreOffice/PyMuPDF never block `/api/v1/health` or SSE streams. |
| **Header hygiene & lock pruning** | `documents.py`, `main.py` | Sanitized `stream_preview_pdf` `Content-Disposition` filename; added `prune_preview_locks()` inside periodic cleanup; added `os.name == "nt"` guards in `format_manager.py` and `ocr_service.py`. |
| **HTTPS / HSTS / CSP / Docs** | `backend/app/main.py` | Emits `Strict-Transport-Security` and PDF.js-compatible `Content-Security-Policy` (`default-src 'self'`, `worker-src 'self' blob:`, `script-src 'self' 'wasm-unsafe-eval'`) in cloud mode; disables `/docs`, `/redoc`, and `/openapi.json` by default in cloud mode. |
| **Same-origin SPA serving** | `backend/app/main.py` | Serves compiled `frontend/dist` with `/assets` mount, traversal-checked static files, SPA fallback, and strict `404` JSON on unknown `/api/*` paths. Local dev mode (no `dist`) retains existing root JSON. |
| **Non-root Docker packaging** | `Dockerfile`, `.dockerignore`, `render.yaml` | Two-stage build (`node:22-alpine` → `python:3.12-slim`), unprivileged `docmorph` user (`uid 10001`), `libreoffice-writer` + `libreoffice-core`, `tesseract-ocr-{eng,hin,guj,osd}`, Noto/Lohit/DejaVu Indic fonts, `--workers 1 --proxy-headers`, `/api/v1/health` check, `autoDeploy: false`. |
| **Cloud privacy & AGPL-3.0 UI** | `useDeploymentInfo.tsx`, `ToolPageShell.tsx`, `UploadZone.tsx`, `HomePage.tsx`, `PrivacyPage.tsx`, `Footer.tsx`, `AboutPage.tsx`, `BackendStatusStrip.tsx`, `HeroVisual.tsx` | Dynamically switches hero, benefits, upload hints, status strip, and privacy page disclosures when `deployment_mode === "cloud"`, warning against sensitive uploads and displaying TTL/limits. Footer, Privacy, and About expose a prominent AGPL-3.0 Corresponding Source link powered by `source_url`. |
| **Log hygiene** | Audited via `git grep logger\. backend/app` | Only 5 log lines across the backend; zero filenames, document contents, extracted text, or PII logged. |

## 4. Remaining Risks & Blockers
1. **Docker runtime test not executed (Blocker):** Docker is not installed locally, so **no `512 MB` RAM / `0.1 CPU` container test** has been run yet. LibreOffice and `pdf2docx` memory peaks under `512 MB` remain **unverified** until Phase 7C / container testing.
2. **Pillow `CVE-2026-137940`:** Unpatched on PyPI as of `2026-12-29` (`13.0.0` latest); unreachable in DocMorph (`PIL.ImageMath` unused).
3. **Ephemeral cloud state:** In-memory session/job/rate-limiter state resets on container restart or 15-minute Render Free idle spin-down; standard OS deletion does not guarantee secure disk erasure.
4. **POSIX `os.killpg` path not exercised on Windows:** `test_subprocess_timeout_and_preview_lock_pruning` verified timeout raising on Windows; the POSIX `os.killpg` branch must be verified inside Linux CI or Docker.
5. **No production deployment yet:** `render.yaml` has `autoDeploy: false` and placeholder hostname `docmorph.onrender.com`; update to the actual Render domain before deploying in Phase 7C.
6. **Note on `X-Forwarded-For` trust:** `trust_proxy_headers=True` relies on Render's ingress proxy setting `X-Forwarded-For` accurately; do not expose the container port directly without a trusted reverse proxy.
