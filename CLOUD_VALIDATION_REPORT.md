# DocMorph — Phase 7C Cloud Validation Report

_Date: 2026-12-29 | Branch: `feature/cloud-deployment` | Existing Release: `v1.0.0` (unchanged)_

## 1. Execution Status Summary

This report strictly distinguishes **tests executed locally on Windows**, **GitHub Actions Cloud Docker Validation #1 (completed)**, and **Cloud Docker Validation #2 (triggered after Phase 7C.1 push)**.

| Category | Executed? | Result | Environment |
| :--- | :--- | :--- | :--- |
| Full backend `pytest` suite | **Yes (local)** | **`73 passed in 79.24s`** (0 failed, 0 warnings, 0 skipped) | Windows 11, Python `3.12.10` |
| Backend `ruff check app tests` | **Yes (local)** | **`All checks passed!`** | Windows 11 |
| Frontend `tsc --noEmit && vite build` | **Yes (local)** | **Passed (`5.86s`)** | Windows 11, Node `v24.14.0` |
| `npm audit` | **Yes (local)** | **`0 vulnerabilities`** | Windows 11 |
| `pip-audit --format json` | **Yes (local)** | **`1` unpatched upstream** (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []`) | Windows 11 |
| Workflow YAML & smoke script AST checks | **Yes (local)** | **Passed** (`cloud-validation.yml`, `render.yaml`, `cloud_smoke_test.py` + embedded scripts) | Windows 11 |
| **Cloud Docker Validation #1 (`1a3e1ff`)** | **Yes (GitHub Actions)** | **11 / 12 tools passed**; peak **`174.1 MB / 512 MB`**; Tool 4 `KeyError: 'output_pages'`, Tool 5 `Nonep` | `ubuntu-latest` (`512m`, no extra swap, `0.1 CPU`) |
| **Cloud Docker Validation #2 (`57a644c`)** | **Yes (GitHub Actions)** | **12 / 12 tools passed** (`startup: 12.03s`, `baseline: 81.6 MiB`, `peak: 173.4 MiB / 512 MiB`, `OOMKilled: False`, `UID: 10001`); 2 infra checks failed (`/docs` `200`, `chk_posix_killpg`), `1` self-matched orphan reported, `153,452 B` completed job outputs remained | `ubuntu-latest` (`512m`, no extra swap, `0.1 CPU`) |
| **Cloud Docker Validation #3 (`c8e4900`)** | **Yes (GitHub Actions)** | **All infra, security & cleanup checks PASSED** (`peak: 185.6 MiB / 512 MiB`, `OOMKilled: False`, `0` live orphans, `0` zombies, `0 B` temp storage after explicit cleanup, `/docs` `404` PASS, POSIX `os.killpg` PASS); Merge Files polling hit `HTTP 429` (`60/min` `api` bucket) | `ubuntu-latest` (`512m`, no extra swap, `0.1 CPU`) |
| **Cloud Docker Validation #4 (`b7e2533`)** | **Yes (GitHub Actions)** | **PASS — 100% green** (all 12 tools, security, lifecycle, cleanup & rate-limit checks passed under `512 MiB`, no extra swap, `0.1 CPU`) | `ubuntu-latest` (`512m`, no extra swap, `0.1 CPU`) |
| **Cloud Docker Validation #5 (`b7e2533`, independent rerun)** | **Yes (GitHub Actions)** | **PASS — 100% green** (repeatability confirmed across two independent constrained runs) | `ubuntu-latest` (`512m`, no extra swap, `0.1 CPU`) |

> **Artifact access note:** This sandbox cannot download authenticated GitHub Actions artifacts directly; per-run results above reflect the owner-verified GitHub Actions outcomes for `b7e2533`.

## 1D. Phase 7D Render Free Deployment Preparation
- **Pillow `CVE-2026-137940` interim mitigation (`backend/app/core/security.py`):** Re-verified `pip index versions pillow` (`LATEST: 13.0.0`; `13.1.0` still unpublished on PyPI). Added defense-in-depth `validate_tiff_safety()` rejecting signed 32-bit mode-`I` TIFFs (`BitsPerSample >= 32` & `SampleFormat == 2`, code `UNSAFE_TIFF_FORMAT`) across up to 64 frames before any processing engine opens the file, while allowing standard 8/16-bit photographic/document TIFFs normally.
- **Safe opt-in Render proxy diagnostics (`backend/app/api/routes/system.py`):** Added `GET /api/v1/diagnostics/proxy`, returning `404` unless **both** `DOCMORPH_ENABLE_PROXY_DIAGNOSTICS=true` and `X-DocMorph-Diag-Token` matches `DOCMORPH_DIAG_TOKEN` (constant-time). Emits **only** non-sensitive booleans/shape metadata (`selected_source`, `ip_version`, `has_true_client_ip`, `has_cf_connecting_ip`, `xff_hop_count`, `forwarded_proto`) — never raw IPs, tokens, or cookies.
- **Optional restricted initial deployment gate (`backend/app/main.py`):** When `DOCMORPH_ACCESS_GATE_TOKEN` is set (empty/disabled by default), protects all routes except `/api/v1/health` with constant-time check against `X-DocMorph-Access` header or `docmorph_gate` `HttpOnly; Secure; SameSite=Lax` cookie (`/?access=<token>` performs a one-time `303` redirect stripping the token from the URL bar).
- **Render Blueprint & Guide:** Updated `render.yaml` (`branch: feature/cloud-deployment`, exact `DOCMORPH_SOURCE_URL` pointing to `feature/cloud-deployment` for AGPL-3.0 Section 13 compliance, `DOCMORPH_RATE_LIMIT_JOB_STATUS_PER_MINUTE="60"`, `autoDeploy: false`) and created `RENDER_DEPLOYMENT_GUIDE.md` with exact Render UI settings, staging checklist, proxy verification command, and go-public steps.

## 1C. Phase 7C.3 Root Cause & Rate-Limit Recovery Fixes
- **Root cause:** Both `scripts/cloud_smoke_test.py` (`wait_job`) and `frontend/src/hooks/useJobMonitor.ts` polled every **`0.5s`** (`120 req/min`), exhausting the **`60 req/min`** general `api` bucket during slow LibreOffice runs under `0.1 CPU`. In addition, `RateLimitError` sent a hardcoded `Retry-After: 60` instead of the remaining window duration, and `useJobMonitor.ts` aborted permanently on the first `429`.
- **Fixes applied (without raising or disabling rate limits):**
  - **Accurate `Retry-After` (`rate_limiter.py`, `exceptions.py`, `main.py`):** Computes exact remaining sliding-window seconds (`max(1, min(window, ceil(expires_at - now)))`).
  - **Dedicated bounded `job_status` bucket (`config.py`, `main.py`):** Read-only `GET /api/v1/jobs/{job_id}` polling uses its own bounded `60 req/min` bucket (`DOCMORPH_RATE_LIMIT_JOB_STATUS_PER_MINUTE`) so status checks never starve upload/download budgets, while abusive polling is still blocked with `429`.
  - **Frontend recovery (`api.ts`, `useJobMonitor.ts`):** `ApiError` preserves `status` and parsed `retryAfterSeconds`. `useJobMonitor` polls adaptively (`1.5s → 2s → 3s → 4s`), recovers cleanly from temporary `429` responses honoring bounded `Retry-After` (`<= 6` consecutive retries, `<= 180s` wait budget) **without** resubmitting the job. `uploadFileChunked` retries only idempotent chunk `PUT`s on `429` (max 3 retries, abort-aware).
  - **Smoke-test hardening (`scripts/cloud_smoke_test.py`):** `wait_job` polls at `2.0s → 4.0s` (`<= 30 req/min`), respects bounded `Retry-After` (`<= 6` retries, `180s` deadline), and `chk_rate_limit` validates `1 <= int(Retry-After) <= 60`.
- **Security readiness review:**
  - **Pillow `CVE-2026-137940`:** Still unpatched on PyPI (`13.0.0` latest). Defensible interim options before unrestricted public launch: upgrade immediately on `13.1.0` publication (monitored by CI `pip-audit`) and optionally reject signed 32-bit mode-`I` TIFFs (`SampleFormat=2, BitsPerSample=32`) at upload validation if needed as defense-in-depth. Zero `ImageMath` usage across DocMorph and installed dependencies reduces exposure but does not replace a patch.
  - **`--forwarded-allow-ips=*` & proxy headers:** Safe **only** behind a managed ingress proxy (Render) that prevents direct public access to the container port. Must be empirically checked live on Render during Phase 7D (`True-Client-IP`, `CF-Connecting-IP`, `X-Forwarded-For`).

## 1B. Phase 7C.2 Root Causes & Fixes
1. **`/docs` returned `200` in cloud mode (`backend/app/main.py`):**
   - FastAPI properly disabled `/docs`, `/redoc`, and `/openapi.json` (`docs_url=None`), so the SPA catch-all fallback swallowed `/docs` and served `index.html` (`200`).
   - Fix: `serve_spa` now returns explicit `404` JSON (`NOT_FOUND`) for `/docs`, `/docs/*`, `/redoc`, `/redoc/*`, and `/openapi.json` when `not settings.enable_api_docs`. Local mode (`enable_api_docs=True`) preserves full Swagger/ReDoc/OpenAPI (regression-tested with `dist` mounted!).
2. **`Orphaned subprocesses: 1` & `chk_posix_killpg` failure (`Dockerfile`, `security.py`, `cloud_smoke_test.py`):**
   - **Self-match bug:** `_check_orphans` scanned `/proc/*/cmdline` for `soffice`/`tesseract` without excluding its own PID — matching its own `python -c` invocation!
   - **Zombie reaping bug:** Under PID 1 `uvicorn` (without an init process), killed grandchildren reparented to PID 1 remained as `<defunct>` zombies (`State: Z`), and `os.kill(cpid, 0)` still returns `0` for zombies. In addition, `timeout=1` was tight under `0.1 CPU`.
   - Fix: Installed **`tini`** as PID 1 (`ENTRYPOINT ["/usr/bin/tini", "--"]`) in `Dockerfile`, hardened `ProcessLookupError`/`OSError` handling in `run_safe_subprocess`, excluded self/parent/PID 1 in `_check_orphans` while separating live orphans vs zombies via `/proc/<pid>/stat`, and updated `chk_posix_killpg` to use `timeout=3` and poll `/proc/{cpid}/stat` for complete reaping with full PID/PPID/PGID/state diagnostics.
3. **`Temporary directory after cleanup: 153,452 bytes` (`cloud_smoke_test.py`):**
   - The smoke script deleted uploaded `documents/` but did **not** delete completed `jobs/` output files (intentionally retained for the 15-minute `output_ttl_seconds` download window).
   - Fix: Track every created `job_id`, report `/tmp/docmorph_runtime/` breakdown (`uploads/`, `documents/`, `jobs/` file counts & byte sizes) before and after cleanup, delete all test jobs explicitly, and assert **`0` leaked bytes**. Added regression test `test_failed_and_timed_out_jobs_remove_temp_files` proving failed and timed-out jobs immediately delete their `work_dir`.
4. **Remaining production security caveats:**
   - **Pillow `CVE-2026-137940`:** Still unpatched on PyPI (`13.0.0` latest). Zero `ImageMath` references across DocMorph and installed dependencies reduce exposure, but this does not replace an upstream patch.
   - **Render trusted-proxy behavior:** Synthetic `True-Client-IP` / `X-Forwarded-For` tests verify code logic, not Render's live edge topology. After deploying in Phase 7D, verify actual incoming headers (`True-Client-IP`, `CF-Connecting-IP`, `X-Forwarded-For`) on a real Render Free instance before relying on IP rate limiting against abuse.

## 1A. Phase 7C.1 Root Cause & Strengthened Smoke Validation
Both Run #1 anomalies were **smoke-test response-field mismatches**, not backend application defects:
- **Tool 4 (`Remove Pages`):** `backend/app/services/page_remover.py` returns `remaining_pages`, `original_pages`, and `removed_pages` (not `output_pages`).
- **Tool 5 (`Merge Files`):** `backend/app/services/pdf_merger.py` returns `total_pages` and `files_merged` (not `output_pages`, which caused `.get('output_pages')` to print `Nonep`).
- **Strengthened checks in `scripts/cloud_smoke_test.py`:**
  - Verified actual keys across all backend services (`page_remover`, `pdf_merger`, `pdf_splitter`, `pdf_organizer`, `image_extractor`, `watermark_service`).
  - Added `_inspect_pdf_in_container()` to **download and open** the real output PDF bytes via PyMuPDF for both Remove Pages (`page_count == 2`, `Page 1` & `Page 3` retained, `Page 2` absent) and Merge Files (`page_count == 5`, text from both PDF and DOCX verified).
  - Tightened Split PDF assertions (`output_files_count == 3`, `is_zip is True`).
  - Updated live `chk_rate_limit()` to rotate spoofed `X-Forwarded-For` headers while holding `True-Client-IP` constant (confirming `429` still fires against spoofed XFF on Render/Cloudflare).
  - Declared `DOCMORPH_TRUSTED_PROXY_HOPS="0"` explicitly in both `render.yaml` and `.github/workflows/cloud-validation.yml`.

> **Honest claim:** DocMorph will claim all 12 tools pass under `512 MB` RAM / `0.1 CPU` only after Cloud Docker Validation #2 completes green.

## 2. Phase 7C Hardening & Audit Fixes Completed Locally
1. **Shared `heavy_job_semaphore` coverage (`backend/app/core/job_manager.py`, `backend/app/api/routes/tools.py`):**
   - Previously only 6 job operations acquired `heavy_job_semaphore`, leaving `remove-pages`, `split-pdf`, `compress-pdf`, `organize-pdf`, `extract-images`, `add-watermark`, `smart-date-replace`, `smart-page-numbers`, and `.doc` calls in the 3 synchronous `analyze` routes unguarded.
   - Now **all 14 job operations** AND all **3 `.doc` analyze routes** (`_doc_conversion_guard`) share the exact same `heavy_job_semaphore`, eliminating overlapping LibreOffice/Tesseract/PDF-processing runs in cloud mode.
2. **Trusted-proxy spoofing hardening (`backend/app/core/rate_limiter.py`, `backend/app/config.py`, `backend/app/main.py`):**
   - When `trust_proxy_headers=True` and `trusted_proxy_hops=0` (Render/Cloudflare default), prefers spoof-resistant `True-Client-IP` and `CF-Connecting-IP` headers before `X-Forwarded-For`.
   - Added configurable `DOCMORPH_TRUSTED_PROXY_HOPS` (`>=1`) to read the Nth hop from the right on standard appending reverse proxies (ignoring client-injected leftmost `X-Forwarded-For`).
   - Strictly ignores all proxy headers when `trust_proxy_headers=False` (local mode).
   - Added regression tests in `backend/tests/test_phase7b_cloud_security.py` covering spoofing resistance and shared semaphore serialization (`peak == 1`).
3. **Pillow `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`) deeper review:**
   - **Authoritative advisory details:** Disclosed `2026-11-27`; integer overflow (`INT32_MIN / -1` / `INT32_MIN % -1`) in `PIL.ImageMath` on signed 32-bit mode-`I` TIFFs; upstream target fix version listed as `Pillow 13.1.0`.
   - **PyPI status:** Verified via `pip index versions pillow` (`LATEST: 13.0.0`) and `pip-audit --format json` (`"fix_versions": []`) — `13.1.0` is **not yet released on PyPI**.
   - **Transitive scan:** Scanned installed `PIL`, `pdf2docx`, `pytesseract`, `reportlab`, `docx`, `cv2`, and `pymupdf` packages; only 2 docstring references exist inside `PIL/ImageMath.py` itself.
   - **Important caveat:** Absence of direct/transitive `ImageMath` imports **reduces exposure** but is **not a substitute for an upstream patch**. Keep `pip-audit` running in CI and upgrade immediately once `Pillow 13.1.0` publishes to PyPI.

## 3. GitHub Actions Constrained Docker Validation Prepared
- **Workflow:** `.github/workflows/cloud-validation.yml` (`permissions: contents: read`, triggers on `workflow_dispatch` and `feature/cloud-deployment` pushes touching Docker/smoke-test files).
- **Container constraints:** `--memory=512m --memory-swap=512m --cpus=0.1` (zero extra swap allowed to mask memory spikes!).
- **Smoke test suite:** `scripts/cloud_smoke_test.py` (pure stdlib, generates synthetic PDF/DOCX/PNG/Unicode-TXT fixtures inside the container — zero real user documents).
  - Infrastructure & security: non-root UID check, same-origin SPA & `/api/*` 404, HSTS + PDF.js-compatible CSP headers, disabled `/docs`, LibreOffice + Tesseract (`eng`, `hin`, `guj`) detection, `Secure`/`HttpOnly` cookie flags, cross-session `403`, bad `Host` `400`, oversized chunk `413`, per-IP `429` rate limit (using **unmodified** production cloud limits across distinct `True-Client-IP` headers), simultaneous LO preview + job serialization, and POSIX `os.killpg` **grandchild PID kill** verification.
  - All 12 tools: Smart Replace (PDF unified workspace), Extract Text (Mode A + Mode B OCR), OCR Scanner (searchable PDF), Remove Pages, Merge Files (mixed PDF+DOCX+PNG), Split PDF, Convert Files (Unicode Hindi/Gujarati `TXT→PDF`, `PDF→DOCX`, `DOCX→PDF`), Compress Files, Organize PDF, Extract Images, Add Watermark, Live Preview (PDF + DOCX via LibreOffice + PNG thumbnail).
  - Diagnostics: startup time, baseline & per-tool peak container memory (`docker stats`), `OOMKilled` flag, orphaned `soffice`/`tesseract` process check, temp dir size after cleanup, Markdown summary in `$GITHUB_STEP_SUMMARY`, and JSON report artifact (`cloud-validation-report`).

## 4. Provisional Cloud Limits (Unchanged Pending Empirical Results)
- Local-mode limits are **100% unchanged** (`500 MiB`/file, `1 GiB` merge, `2,000` pages, `500` OCR pages).
- Provisional cloud limits remain: `20 MiB`/file, `50 MiB` merge, `10` merge files, `100` PDF pages, `10` OCR pages, `1` worker, `1` heavy job, `3` queued jobs, `15` docs/session, `250 MiB` runtime storage, `900s` TTL, `120s` timeout.
- No tools were silently disabled and no document quality settings were reduced.

## 5. Remaining Public Deployment Blockers
1. **Constrained Docker CI run pending:** Push `feature/cloud-deployment` (after approval) and inspect actual `cloud-validation.yml` results (`OOMKilled`, peak MiB per tool, LibreOffice/OCR/`pdf2docx` durations, orphaned process count, POSIX `os.killpg` check).
2. **Render hostname & build config:** Update `docmorph.onrender.com` placeholder in `render.yaml` to the real Render service URL before deploying.
3. **Pillow `CVE-2026-137940`:** Still unpatched on PyPI (`13.0.0` latest); upgrade once `13.1.0` ships.
4. **Live browser CSP verification:** Confirm PDF.js worker/canvas rendering in a real browser against the container's `Content-Security-Policy` header after the container image is built.
