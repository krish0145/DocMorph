# DocMorph — Phase 7C Cloud Validation Report

_Date: 2026-12-29 | Branch: `feature/cloud-deployment` | Existing Release: `v1.0.0` (unchanged)_

## 1. Execution Status Summary

This report strictly distinguishes **tests executed locally on Windows** from **constrained Docker container tests prepared for GitHub Actions** (not yet executed because `feature/cloud-deployment` has not been pushed yet).

| Category | Executed? | Result | Environment |
| :--- | :--- | :--- | :--- |
| Full backend `pytest` suite | **Yes (local)** | **`73 passed in 90.71s`** (0 failed, 0 warnings, 0 skipped) | Windows 11, Python `3.12.10` |
| Backend `ruff check app tests` | **Yes (local)** | **`All checks passed!`** | Windows 11 |
| Backend `pip check` | **Yes (local)** | **`No broken requirements found.`** | Windows 11 |
| Frontend `tsc --noEmit && vite build` | **Yes (local)** | **Passed (`7.11s`)** | Windows 11, Node `v24.14.0` |
| `npm audit` | **Yes (local)** | **`0 vulnerabilities`** | Windows 11 |
| `pip-audit --format json` | **Yes (local)** | **`1` unpatched upstream** (`pillow 13.0.0`, `CVE-2026-137940`, `fix_versions: []`) | Windows 11 |
| Workflow YAML & smoke script AST checks | **Yes (local)** | **Passed** (`cloud-validation.yml`, `cloud_smoke_test.py` + embedded scripts) | Windows 11 |
| **Docker build + `512 MB` / `0.1 CPU` / no-extra-swap run** | **Pending GitHub Actions** | **Not yet executed** (Docker is not installed locally; branch not pushed yet) | `ubuntu-latest` CI |
| **All 12 tools + LibreOffice + Tesseract + `pdf2docx` RSS/latency** | **Pending GitHub Actions** | **Not yet measured** | `ubuntu-latest` CI |
| **POSIX `os.killpg` grandchild-kill test** | **Pending GitHub Actions** | **Not yet executed** (script ready in `scripts/cloud_smoke_test.py`) | `ubuntu-latest` CI |

> **Honest claim:** DocMorph does **not** yet claim all 12 tools fit within Render Free's `512 MB` RAM / `0.1 CPU` envelope until `cloud-validation.yml` runs on GitHub Actions and reports actual peak memory, latency, and `OOMKilled=false`.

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
