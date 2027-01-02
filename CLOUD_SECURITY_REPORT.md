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

## 4. Phase 7D Pre-Deployment Mitigations & Remaining Risks
1. **Pillow `CVE-2026-137940` (mitigated defense-in-depth; upstream patch still pending):** Verified `13.0.0` remains latest on PyPI (`2026-12-30`; `pip-audit` reports `"fix_versions": []`). `validate_tiff_safety()` in `backend/app/core/security.py` inspects **every** frame (up to 64 frames; TIFFs with `>64` frames are rejected with `TOO_MANY_TIFF_FRAMES`) and blocks signed 32-bit mode-`I` TIFFs (`UNSAFE_TIFF_FORMAT`) at upload validation before decoding pixel buffers. `pdf_compressor.py` and `image_extractor.py` also skip mode-`I` embedded rasters. **Remaining limitation:** this is defense-in-depth only and is **not** complete mitigation — nested exotic TIFF streams inside arbitrary containers are not re-parsed at upload time; upgrading Pillow to `13.1.0+` once published on PyPI remains required.
2. **Render trusted-proxy verification ready (disabled by default):** Opt-in `GET /api/v1/diagnostics/proxy` (gated by `DOCMORPH_ENABLE_PROXY_DIAGNOSTICS=true` + `DOCMORPH_DIAG_TOKEN`) verifies live header topology (`True-Client-IP`, `CF-Connecting-IP`, `X-Forwarded-For` hop count, `X-Forwarded-Proto`) without exposing raw IPs or secrets. Remove both env vars immediately after verifying on Render.
3. **Restricted initial deployment gate (disabled by default; no URL token leakage):** Optional `DOCMORPH_ACCESS_GATE_TOKEN` keeps the initial Render preview private (`401` with `Cache-Control: no-store` and `Referrer-Policy: no-referrer`; `/api/v1/health` exempted). **Query-string tokens (`?access=...`) are rejected** to prevent leakage in proxy/Uvicorn logs, browser history, or `Referer` headers — accepts only `X-DocMorph-Access` header or `HttpOnly; Secure; SameSite=Lax` cookie issued via `POST /api/v1/access/login` JSON body.
4. **Render internal health-check host scoping (Phase 7D.1):** `_HealthExemptTrustedHostMiddleware` (`backend/app/main.py`) exempts **only** exact read-only `GET`/`HEAD /api/v1/health` from `TrustedHostMiddleware` so Render's internal probe (`10.x.x.x:10000`) returns `200 OK` without allowing wildcard hosts. All other routes, subpaths, and methods (`/`, `/api/v1/capabilities`, `/api/v1/health/`, `/api/v1/health/extra`, `POST /api/v1/health`) stay strictly host-validated (`400 Bad Request`).
5. **Two independent constrained Docker runs passed (`b7e2533`):** Validation #4 and #5 passed under `512 MiB` RAM, no extra swap, and `0.1 CPU`.
6. **Ephemeral cloud state:** In-memory session/job/rate-limiter state resets on container restart or 15-minute Render Free idle spin-down; standard OS deletion does not guarantee secure disk erasure.

## 5. Phase 7E Live Render Verification & Phase 7F Hardening (2026-12-30)

### Live Verification Summary (`https://docmorph-992a.onrender.com`)
- All 12 tools passed manual online testing on Render Free (`512 MB RAM`, `0.1 CPU`).
- Session cookies verified with `Secure; HttpOnly; SameSite=Lax`.
- Independent session isolation verified live: session creation `200`, owner `GET` `200`, cross-session `GET` and `DELETE` both `403`, both synthetic cleanups `200`, post-cleanup `GET` `404`.
- Production API docs (`/docs`, `/redoc`, `/openapi.json`) all returned `404`; invalid `X-DocMorph-Diag-Token` returned `404`.
- Proxy header behavior observed live:
  - Baseline: `selected_source: true-client-ip`, `ip_version: 4`, `xff_hop_count: 3`, `forwarded_proto: https`.
  - Spoofed `CF-Connecting-IP`: rejected with **Cloudflare error 1000**.
  - Spoofed `True-Client-IP`: metadata unchanged (`ip_version: 4`).
  - Spoofed `X-Forwarded-For`: `xff_hop_count` rose `3 → 4`, confirming Render/Cloudflare **appends** rather than stripping client `X-Forwarded-For`.

### Phase 7F Hardening Changes
| Area | Change |
| :--- | :--- |
| **Conservative proxy IP selection** | Updated `get_client_ip()` (`backend/app/core/rate_limiter.py`) and `proxy_header_diagnostics()` (`backend/app/api/routes/system.py`) so leftmost client-controlled `X-Forwarded-For` is **never** trusted. When `trusted_proxy_hops=0` (Render/Cloudflare default), only edge-overwritten `True-Client-IP` / `CF-Connecting-IP` are accepted; if absent or malformed, resolution falls back conservatively to socket peer (`request.client.host`). Right-to-left XFF (`parts[-trusted_proxy_hops]`) and `X-Real-IP` are used only when `trusted_proxy_hops >= 1` and sufficient hops exist. |
| **Uvicorn `--forwarded-allow-ips=*` trust boundary** | Retained in `Dockerfile` solely so Uvicorn detects `X-Forwarded-Proto: https` behind Render's dynamic internal `10.x.x.x` ingress CIDR. Safe **only** while container port `10000` is unreachable directly from the public internet; do not reuse this flag on deployments exposing the container port directly. |
| **Minimized public cloud health endpoint** | `GET /api/v1/health` now uses `response_model_exclude_none=True` and returns strictly `{"status": "ok", "app": "DocMorph", "version": "1.0.0"}` in `cloud` mode (omitting `environment`, `uptime_seconds`, `free_disk_bytes`, and `job_persistence`), while keeping full metadata in `local` mode and `HEAD /api/v1/health` `200`. Updated `frontend/src/types/api.ts`, `BackendStatusStrip.tsx`, and `scripts/cloud_smoke_test.py`. |
| **Pillow `CVE-2026-137940` audit (all 9 `Image.open` sites)** | Audited every `Image.open` call in `backend/app`: `core/security.py` (`validate_tiff_safety`), `services/pdf_compressor.py`, `services/image_extractor.py` (added signed 32-bit mode-`I` skip for embedded `word/media/*` rasters), `services/text_extractor.py` (internal PyMuPDF PNGs only), and top-level validated uploads (`file_converter.py`, `ocr_service.py`, `pdf_compressor.py`, `watermark_service.py`). `pip-audit` confirms `13.0.0` remains unpatched (`fix_versions: []`); zero `PIL.ImageMath` references exist in DocMorph or installed packages. |
| **Regression tests** | Added tests for missing trusted headers + spoofed XFF rotation (`429` not bypassed), insufficient XFF hops, malformed IP fallback, minimized cloud health vs preserved local health. |

### Phase 7F Verification Results
- **Backend `pytest -q`:** **`80 passed in 90.40s`** (0 warnings, 0 skipped).
- **Backend `ruff check app tests`:** **`All checks passed!`**
- **Backend `pip check`:** **`No broken requirements found.`**
- **Frontend `npm run typecheck && npm run build`:** **Passed (`7.41s`)**.
- **`npm audit`:** **`found 0 vulnerabilities`**.
- **`pip-audit --format json`:** **`1` unpatched upstream advisory** (`pillow 13.0.0`, `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`, `fix_versions: []`); `0` advisories across all other 68 Python packages.
- **Constrained Docker validation:** Runs automatically on GitHub Actions (`cloud-validation.yml`) after push to `feature/cloud-deployment`.

### Remaining Pre-Launch Operational Actions
- Keep `DOCMORPH_ACCESS_GATE_TOKEN` active until owner approves public launch.
- Remove `DOCMORPH_ENABLE_PROXY_DIAGNOSTICS` and `DOCMORPH_DIAG_TOKEN` from Render before opening public access (confirmed removed by owner after Phase 7F).
- Monitor PyPI for Pillow `13.1.0+` and upgrade immediately when released.

## 6. Phase 7G Final Proxy Security Fix (2026-12-31)

### Root Cause Resolved
- In installed Uvicorn (`uvicorn/middleware/proxy_headers.py`), running with `--proxy-headers --forwarded-allow-ips=*` causes `ProxyHeadersMiddleware` (`always_trust=True`) to rewrite `scope["client"]` to `x_forwarded_for_hosts[0]` (the client-controlled leftmost `X-Forwarded-For` value) before FastAPI runs — undermining the socket-peer fallback when `True-Client-IP`/`CF-Connecting-IP` are absent or malformed, or when `trusted_proxy_hops >= 1` receives too few hops.

### Changes Implemented
| Area | Change |
| :--- | :--- |
| **Explicitly disable Uvicorn proxy middleware** | Replaced `--proxy-headers --forwarded-allow-ips=*` with **`--no-proxy-headers`** in `Dockerfile` so `scope["client"]` always preserves the real socket peer address. |
| **Safe HTTPS scheme detection** | Added pure-ASGI `_ForwardedProtoMiddleware` (`backend/app/main.py`, active only when `settings.trust_proxy_headers=True`) reading strictly the rightmost `x-forwarded-proto` hop in `{"http", "https"}` and updating `scope["scheme"]` **without ever modifying `scope["client"]`**. Relies on the verified Render ingress trust boundary (container port `10000` not directly internet-accessible). Local mode (`trust_proxy_headers=False`) ignores `X-Forwarded-Proto`. |
| **Live Uvicorn integration tests** | Added `test_forwarded_proto_middleware_preserves_client_ip` and `test_live_uvicorn_no_proxy_headers_blocks_xff_spoofing` (`backend/tests/test_phase7b_cloud_security.py`), spawning an actual `uvicorn --no-proxy-headers` process and verifying: `selected_source == "socket"` + `forwarded_proto == "https"` without edge headers, rotating spoofed `X-Forwarded-For` still triggers `429`, and distinct `True-Client-IP` gets its own bucket. Extended `scripts/cloud_smoke_test.py` with a no-edge spoofed-XFF `429` check. |
| **Cloud homepage copy & config comment** | Updated `frontend/src/pages/Home/HomePage.tsx` so cloud mode no longer reads `"live locally ... zero cloud uploads"`; corrected stale `leftmost XFF` comment in `backend/app/config.py`. |
| **GitHub Actions queue hygiene** | Confirmed previous queuing of Cloud Docker Validation Runs #6 (`42fefef`) and #7 (`f2785cc`) was transient GitHub-hosted runner capacity — **both subsequently completed `success`**. Added `concurrency` (`cancel-in-progress: true`) in `.github/workflows/cloud-validation.yml` so superseded pushes cancel stale queued runs automatically without purchasing runner minutes. |

### Phase 7G Verification Results
- **Backend `pytest -q`:** **`82 passed in 100.16s`** (0 warnings, 0 skipped; ran outside sandbox so Tesseract could read user-local `%LOCALAPPDATA%\DocMorph\tessdata`).
- **Backend `ruff check app tests`:** **`All checks passed!`**
- **Backend `pip check`:** **`No broken requirements found.`**
- **Smoke-test syntax & workflow YAML:** `py_compile scripts/cloud_smoke_test.py` exit `0`; `YAML_OK`.
- **Frontend `npm run typecheck && npm run build`:** **Passed (`6.00s`)**.
- **`npm audit`:** **`found 0 vulnerabilities`**.
- **`pip-audit --format json`:** **`1` unpatched upstream advisory** (`pillow 13.0.0`, `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`, `fix_versions: []`); `0` advisories across all other 68 Python packages. Defense-in-depth TIFF/mode-`I` guards remain active; **not** complete mitigation until Pillow `13.1.0+` ships.
- **Prior constrained Docker validations:** Run #6 (`42fefef`), Run #7 (`f2785cc`), and Run #8 (`60a4051`) all **passed (`success`)**.

## 7. Phase 7H Final Pillow Security Remediation (`CVE-2026-137940`) — 2026-12-31

### Authoritative Upstream Status
- **PyPI (`https://pypi.org/pypi/pillow/json`):** latest release is **`13.0.0`** (`13.1.0` not yet released).
- **`python-pillow/Pillow` Git tags:** latest tag is **`13.0.0`**.
- **GitHub Security Advisory (`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`):** severity **`medium`** (~CVSS 5.7), `updated_at: 2026-12-22T00:26:07Z`, `vulnerable_version_range: <= 13.0.0`, **`first_patched_version: null`**.
- **`pip-audit --format json`:** `pillow 13.0.0`, `fix_versions: []`; `0` advisories across all other 68 Python packages.
- **`npm audit`:** `found 0 vulnerabilities`.

### Exploitability Assessment
- `CVE-2026-137940` affects only `PIL.ImageMath` integer divide/modulo (`DIV_I`/`MOD_I` in `src/_imagingmath.c`) on `INT32_MIN / -1` or `INT32_MIN % -1` from signed 32-bit mode-`I` images (`SampleFormat=2`, `BitsPerSample=32`).
- **Full codebase & dependency scan:** `ImageMath`, `_imagingmath`, and `lambda_eval` appear **0 times** across `backend/app` and **0 times** across all third-party packages in `backend/.venv/Lib/site-packages` (excluding `PIL/`, `pip`, `pytest`).
- Therefore, **`CVE-2026-137940` is currently NOT reachable in DocMorph** — though **defense-in-depth is NOT complete mitigation** until Pillow `13.1.0+` is published and installed.

### Defense-in-Depth Hardening Implemented
- Added shared **`ensure_safe_pil_image(im)`** helper in `backend/app/core/security.py` checking both `_BLOCKED_TIFF_MODES` (`I`, `I;32`, `I;32S`, `I;32L`, `I;32B`, `I;32N`, `I;32BS`, `I;32NS`) and TIFF tags `258`/`339` (`BitsPerSample >= 32` with `SampleFormat == 2`).
- Wired `ensure_safe_pil_image(im)` into **every** untrusted `Image.open` decode path in `backend/app`:
  - `core/security.py` (`validate_tiff_safety` — all frames up to 64; rejects `>64` frames)
  - `services/file_converter.py` (`_images_to_pdf` and image-to-image conversion)
  - `services/ocr_service.py` (image OCR)
  - `services/pdf_compressor.py` (`_recompress_image_bytes` and standalone image compression)
  - `services/image_extractor.py` (embedded `word/media/*` rasters — safely skips unsafe mode-`I` rasters while keeping safe images)
  - `services/watermark_service.py` (watermark image)
  - (`services/text_extractor.py:144` decodes only internal PyMuPDF-rendered PNG bytes.)
- Kept standard 8-bit `.tif`/`.tiff` support consistent across backend validation, `format_manager.py`, frontend badges, and `capabilities` — adding an honest cloud-mode disclosure note to `GET /api/v1/capabilities`.
- Added 8 regression tests in `backend/tests/test_phase7h_pillow_security.py` (crafted `INT32_MIN` mode-`I` TIFF, mixed RGB + trailing mode-`I` multi-frame TIFF, 65-frame TIFF, spoofed `.png` with TIFF magic bytes, `ensure_safe_pil_image` + compressor skip, DOCX embedded mode-`I` skip, safe 8-bit RGB TIFF preserved, zero `ImageMath` static check).
- **Verification:** `pytest -q`: **`90 passed in 82.74s`** (0 warnings, 0 skipped); `ruff check app tests`: `All checks passed!`; `pip check`: `No broken requirements found.`; frontend `typecheck` + `build`: passed (`9.03s`); `npm audit`: `0` vulnerabilities; `pip-audit`: `1` unpatched upstream advisory (`CVE-2026-137940`).

### Remaining Limitations
- No upstream patched Pillow version (`13.1.0+`) is published yet on PyPI.
- Re-run `pip-audit` and upgrade Pillow immediately once `13.1.0+` ships.
- Optional maximum-conservatism alternative (not applied to avoid breaking legitimate TIFF scans): temporarily disable `.tif`/`.tiff` uploads in cloud mode.

### Public Deployment Recommendation: **CONDITIONAL GO** (Pending Owner Approval & Commit Push)
- **Evidence supporting GO (for low-sensitivity public beta/demo):**
  - Cloud Docker Validation **Run #8 (`60a4051`)** passed (`512 MiB` RAM, no extra swap, `0.1 CPU`).
  - All 12 tools passed manual online testing; session isolation, `Secure; HttpOnly; SameSite=Lax` cookies, minimized cloud `/api/v1/health`, disabled `/docs`/`/redoc`/`/openapi.json`, disabled diagnostics endpoint, `--no-proxy-headers`, `_ForwardedProtoMiddleware`, and cloud privacy/AGPL disclosures are all verified.
  - `CVE-2026-137940` is **medium** severity (DoS `SIGFPE`), requires `PIL.ImageMath` (zero usage in DocMorph or installed packages), AND is blocked defense-in-depth at every untrusted `Image.open` path plus upload validation.
  - `npm audit` reports **`0` vulnerabilities**; all 68 other Python packages report **`0` advisories**.
- **Conditions before removing `DOCMORPH_ACCESS_GATE_TOKEN`:**
  1. Push the local Phase 7H commit (once approved) and confirm Cloud Docker Validation passes.
  2. Redeploy Render on the Phase 7H commit and confirm `GET /api/v1/health` + cloud homepage copy.
  3. Keep the public cloud warning prominent ("avoid uploading highly sensitive documents") and upgrade Pillow immediately when `13.1.0+` publishes on PyPI.

## 8. Phase 7I Public Launch Verification & Project Closure (`2027-01-02`)
- **Live URL:** [https://docmorph-992a.onrender.com/](https://docmorph-992a.onrender.com/) (Render Free, public, access gate removed by owner, all 12 tools live, `/api/v1/health` returns `{"status":"ok","app":"DocMorph","version":"1.0.0"}`, API docs & proxy diagnostics disabled).
- **Cloud Docker Validation Run #9 (`1c4e70d`):** **`completed` / `success`** ([view run](https://github.com/krish0145/DocMorph/actions/runs/52951033037)).
- **AGPL-3.0 Corresponding Source mismatch flagged:** Live `/api/v1/capabilities` currently returns `source_url: "https://github.com/krish0145/DocMorph/tree/4f8539c"`. `git grep 4f8539c` returned zero hits in the repository (`render.yaml` already uses `https://github.com/krish0145/DocMorph/tree/feature/cloud-deployment`). **Action for owner:** update `DOCMORPH_SOURCE_URL` in Render Dashboard Environment tab to match the deployed revision (`.../tree/1c4e70d` or `.../tree/feature/cloud-deployment`).
- **Dependency recheck (`2027-01-02`):** `npm audit` → **`0 vulnerabilities`**; `pip-audit` → **`1` unpatched upstream advisory** (`pillow 13.0.0`, `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`, `fix_versions: []`), `0` advisories across all other 68 Python packages.
- **Final local verification:** `pytest -q`: **`90 passed in 84.41s`**; `ruff check app tests`: `All checks passed!`; `pip check`: `No broken requirements found.`; frontend `typecheck` + `build`: passed (`6.32s`).
