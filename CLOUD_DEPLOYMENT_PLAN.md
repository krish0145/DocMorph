# DocMorph — Cloud Deployment Plan (Phase 7A Audit)

_Status: **Phase 7B Complete (Local Code & Config Ready; Docker Runtime Test Blocked — Docker Not Installed)**_  
_Branch: `feature/cloud-deployment` (existing `v1.0.0` tag untouched at `cbba88b`)_  
_Target Budget: **₹0 / month** (Render Free Web Service, Docker single-origin)_  
_Date: 2026-12-29_

> **Phase 7B/7C update:** Implemented `local`/`cloud` config profiles, bounded chunk streaming, per-IP rate limiting (with Render/CF `True-Client-IP`/`CF-Connecting-IP` & configurable `DOCMORPH_TRUSTED_PROXY_HOPS`), global storage/queue caps, unified `heavy_job_semaphore` across all 14 jobs + `.doc` analyze routes, POSIX process-group cleanup, non-blocking preview/analyze routes, HSTS/CSP, same-origin SPA serving, cloud privacy & AGPL-3.0 UI notices, `Dockerfile`, `.dockerignore`, `render.yaml`, `scripts/cloud_smoke_test.py`, and `.github/workflows/cloud-validation.yml`. Verified **`73/73`** backend pytest, Ruff, `pip check`, `npm audit` (0 vulns), `tsc` + `vite build`, and `pip-audit` (`pillow 13.0.0` latest on PyPI; `13.1.0` not yet released). See [CLOUD_SECURITY_REPORT.md](CLOUD_SECURITY_REPORT.md) and [CLOUD_VALIDATION_REPORT.md](CLOUD_VALIDATION_REPORT.md). **Constrained 512 MB / 0.1 CPU Docker validation awaits pushing `feature/cloud-deployment` to trigger GitHub Actions.**

---

## 1. Executive Summary

DocMorph v1.0.0 is technically compatible with Linux Docker hosting for **most** of its 12 tools, and its single-origin architecture (FastAPI serving the built React SPA + `/api/v1/*`) eliminates cross-origin cookie issues cleanly.

**However, it is NOT safe to deploy as-is to Render Free (`512 MB RAM`, `0.1 CPU`, ephemeral disk).** The current defaults are tuned for a multi-core laptop (`500 MiB` files, `1 GiB` merge ceiling, `2,000` pages, `max_workers=4`, `1 GiB` free-disk guard, no rate limits, no chunk-body cap, and `127.0.0.1` binding).

Deploying safely on ₹0 Render Free requires **Phase 7B hardening** before any live rollout:
- A dedicated **cloud runtime profile** (`DOCMORPH_DEPLOYMENT_MODE=cloud`) keeping local defaults untouched.
- **Strict cloud limits** (`max_workers=1`, `20 MiB` single file, `2 MiB` chunks, `100` pages, `15` OCR pages, `128 MiB` free-disk guard, `90–120s` timeout).
- **Single-process LibreOffice/OCR concurrency gate** so two heavy subprocesses never co-exist and OOM-kill the `512 MB` container.
- **Public security hardening** (`Pillow >= 13.1.0` for `CVE-2026-137940`, chunk-size streaming guard, rate limiting, global storage/job quotas, Linux process-group kill on timeout, HSTS/CSP, `cookie_secure=True`).
- **Transparent hosted privacy & AGPL-3.0 Section 13 disclosures** (remote processing notice + prominent source-code link).

> **Honest feasibility note:** Because no Docker build or Render Free container test has been run yet in Phase 7A, **this document does not claim all 12 tools will reliably fit inside 512 MB RAM** — especially LibreOffice headless conversions and `pdf2docx` on large files. Phase 7B/7C must empirically verify memory peaks inside a `512 MB`-capped Linux container before declaring cloud compatibility.

---

## 2. Target Architecture (Same-Origin Docker on Render Free)

```mermaid
flowchart LR
    User["User Browser\n(HTTPS)"] -->|"*.onrender.com"| RenderTLS["Render TLS Proxy\n(X-Forwarded-Proto: https)"]
    RenderTLS --> Container["Single Docker Container\n(512 MB RAM · 0.1 CPU · Ephemeral Disk)"]

    subgraph Container
        Uvicorn["Uvicorn (--workers 1, 0.0.0.0:$PORT)\nFastAPI Backend"]
        Static["Built React SPA (frontend/dist)\n+ Local PDF.js Worker + Inter Font"]
        API["/api/v1/*\nRate Limit · Session Cookie (Secure, HttpOnly)"]
        Gate["Single-Slot Heavy Subprocess Semaphore\n(max_workers=1)"]
        Engines["PyMuPDF | python-docx | ReportLab\nPillow >= 13.1.0 | OpenCV | pdf2docx"]
        Bins["Tesseract (eng/hin/guj)\nLibreOffice headless | Noto Indic fonts"]
        Tmp["/tmp/docmorph_runtime\n(TTL 10-15 min, startup wipe)"]
    end

    Uvicorn --> Static
    Uvicorn --> API --> Gate --> Engines --> Bins
    Engines --> Tmp
```

**Why same-origin Docker is ideal for ₹0:**
- Avoids separate frontend/backend cold starts and cross-site cookie (`SameSite=None`) complications.
- `frontend/src/services/api.ts` already defaults `API_BASE_URL` to `''` (relative `/api/v1/*`), so zero frontend API URL rewrite is needed when `VITE_API_BASE_URL` is unset!
- `vite build` output (`frontend/dist`) is pure static assets (~2 MB including local `pdf.worker.min.mjs`) served directly by FastAPI with an SPA fallback route.
- **Note:** Currently `backend/app/main.py` does **not** mount `frontend/dist` and returns JSON at `/` — static mounting + SPA fallback must be added in Phase 7B (guarded so local dev stays unchanged when `frontend/dist` is absent).

---

## 3. Render Free Web Service Constraints (Verified)

| Constraint | Render Free Limit | Impact on DocMorph |
| :--- | :--- | :--- |
| **RAM** | **512 MB** (no swap, hard OOM kill) | Critical bottleneck. Python + FastAPI + libraries ≈ `100–150 MB` baseline. LibreOffice headless spikes `~180–320 MB` RSS; `tesseract` spikes `~80–180 MB`; `pdf2docx` can spike on image-heavy PDFs. **Concurrency must be `1`.** |
| **CPU** | **0.1 CPU** (shared/fractional) | CPU-bound OCR (`0.29s/page` on laptop) may take **~2–10s/page** on 0.1 CPU. LibreOffice cold start (~5s locally) may take **15–35s**. |
| **Disk** | **Ephemeral filesystem** (no persistent disk) | All files wipe on restart, redeploy, or sleep. **Current `min_free_disk_bytes = 1 GiB` is unsafe** if container reports modest free overlay space — lower in cloud mode. |
| **Idle Spin-Down** | **15 minutes** of no inbound traffic | Container sleeps; **in-memory upload/document/job registries reset**. Users lose active sessions if idle > 15 min. |
| **Cold Start** | **~50–60 seconds** | First request after sleep sees Render's loading screen. Keep Docker image lean to avoid slow pulls. |
| **HTTP Timeout** | Platform allows up to **100 min** | Render won't cut off SSE early, **but** Uvicorn/app timeouts and user browser patience still matter. Keep jobs short (`90–120s` cloud timeout). |
| **Bandwidth / Hours** | **5 GB/month** outbound · **750 hrs/month** | Heavy PDF downloads consume bandwidth quickly; capping cloud file size protects monthly quota. |
| **Build Limits** | `16 GB` build disk · `120 min` timeout | Installing `libreoffice` + `tesseract-ocr-{eng,hin,guj}` + `fonts-noto-core` will likely produce a **~1.2–1.8 GB** Docker image — fits build disk, monitor cold-start pull time. |

---

## 4. Full 12-Tool Linux & Docker Compatibility Audit

| # | Tool | Linux/Docker Ready? | External Deps | 512 MB / 0.1 CPU Risk | Notes & Required Cloud Adjustments |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **Smart Replace** *(3-tab workspace)* | **Yes** (PDF/DOCX); `.doc` needs LO | LibreOffice for `.doc` only | **Low** (PDF/DOCX) · **High** (`.doc` / huge files) | Uses Base-14 `helv`/`tiro`/`cour` on PDF; OOXML native on DOCX. Enforce cloud page/size cap. |
| 2 | **Extract Text** | **Yes** | Tesseract (Mode B only); LO (`.doc` only) | **Low** (Mode A/C) · **Medium** (Mode B) | Mode B renders pages at `2.0×` (`~150 DPI`); keep cloud OCR page cap tight. |
| 3 | **OCR Scanner** | **Yes** | Tesseract + `eng`/`hin`/`guj` + LO (Word) | **Medium–High** (`.pdf`/images) · **High** (`.docx`/`.doc`) | Single-pass incremental OCR (Phase 4) keeps RAM flat; `0.1 CPU` makes >15 pages slow. |
| 4 | **Remove Pages** | **Yes** | LO (`.docx`/`.doc` only) | **Low** (PDF) · **High** (Word) | Pure PyMuPDF on PDF; fast and lightweight. |
| 5 | **Merge Documents** | **Yes** | LO (`.docx`/`.doc` & Indic TXT/MD) | **Low** (PDF/small images) · **High** (multiple Word files) | Sequential conversion deletes temp files per item, but multiple LO cold starts are very slow on `0.1 CPU`. |
| 6 | **Split Documents** | **Yes** | LO (`.docx`/`.doc` only) | **Low** (PDF) · **High** (Word) | Immediate `parts/` cleanup (Phase 4) keeps disk minimal. |
| 7 | **Convert Files** | **Yes** | LO (Word/Unicode TXT→PDF); Tesseract (searchable); `pdf2docx` | **Medium–High** (`pdf2docx`, high-DPI render) · **High** (LO) | Cap PDF→image DPI in cloud (e.g. `<= 200 DPI` default / `300` max on few pages). `pdf2docx` may OOM on complex PDFs. |
| 8 | **Compress Documents** | **Yes** | LO (`.doc` only); NO Ghostscript | **Low–Medium** | Downsamples embedded images with Pillow; limit max pixel dimensions to prevent transient RAM spikes. |
| 9 | **Organize Documents** | **Yes** | LO (`.docx`/`.doc` only) | **Low** (PDF) · **High** (Word) | Lazy thumbnails (`thumbLimit=24`); fast on PDF. |
| 10 | **Extract Images** | **Yes** | LO (`.doc` only) | **Low** | Native PDF raster + OOXML `word/media/*` + SHA-256 dedupe. |
| 11 | **Add Watermark** | **Yes** | LO (`.docx`/`.doc` only) | **Low** (PDF) · **High** (Word) | ReportLab `Helvetica-Bold` overlay; **note:** non-Latin text watermarks fall back to `?` (existing limitation). |
| 12 | **Live Document Preview** | **Yes** | Local PDF.js; LO (`.docx`/`.doc`) | **Low** (PDF/TXT/images) · **High** (Word) | PDF.js runs in **client browser** (zero server RAM!). Word preview spawns LibreOffice once and caches `_preview.pdf`. |

> **Critical event-loop finding:** Currently these `async def` routes run synchronous LibreOffice / PyMuPDF work directly on the FastAPI event loop thread:
> - `documents.py`: `stream_preview_pdf`, `preview_document_page`, `detect_blank_pages`
> - `tools.py`: `smart_replace_analyze`, `analyze_dates`, `workspace_analyze`
>
> On a single-worker cloud container (`0.1 CPU`), **one blocking LibreOffice preview freezes `/api/v1/health` and SSE streams for 15–35s**. In Phase 7B, convert these to `def` (threadpool) or run via `starlette.concurrency.run_in_threadpool` gated by the heavy-task semaphore.

---

## 5. Codebase Audit: Windows Paths, Localhost & Linux Issues

| Location | Finding | Linux/Docker Impact | Phase 7B Action |
| :--- | :--- | :--- | :--- |
| `backend/app/config.py:29` | `host = "127.0.0.1"`, `port = 8000` | Render cannot route external traffic to `127.0.0.1`. | Run Uvicorn with `--host 0.0.0.0 --port ${PORT:-8000}` in Docker `CMD`. |
| `backend/app/config.py:35-36` | `cors_origins = localhost:5173`, `allowed_hosts = 127.0.0.1,localhost,testserver` | `TrustedHostMiddleware` will return **`400 Invalid host header`** on `*.onrender.com`. | Set `DOCMORPH_ALLOWED_HOSTS` & `DOCMORPH_CORS_ORIGINS` via Render env vars (e.g., `your-app.onrender.com`). Avoid `*` in production. |
| `backend/app/config.py:66` | `cookie_secure = False` | Session cookies sent over plain HTTP if not enabled. | Set `DOCMORPH_COOKIE_SECURE=true` in cloud + configure Uvicorn `--proxy-headers --forwarded-allow-ips=*` behind Render's TLS proxy. |
| `backend/app/config.py:54` | `min_free_disk_bytes = 1 GiB` | May reject uploads immediately on small container overlay disks. | Lower to `128 MiB` in cloud profile via `DOCMORPH_MIN_FREE_DISK_BYTES`. |
| `backend/app/core/format_manager.py:360-361` | Hardcoded `C:\Program Files\LibreOffice\...` without `os.name == "nt"` guard | Harmless on Linux (`is_file()` returns `False`, `shutil.which("soffice")` succeeds first), minor cleanliness gap. | Add `os.name == "nt"` guard alongside `dependencies.py`. |
| `backend/app/services/ocr_service.py:50-51` | Hardcoded `C:\Program Files\Tesseract-OCR\...` without `os.name == "nt"` guard | Harmless on Linux (`shutil.which("tesseract")` succeeds first). | Reuse `_resolve_binary` helper from `dependencies.py`. |
| `backend/app/utils/dependencies.py:44-52` | `get_user_tessdata_dir()` checks `%LOCALAPPDATA%\DocMorph\tessdata` only on Windows | Clean on Linux: returns `None`, so Debian `tesseract-ocr-{eng,hin,guj}` packs in `/usr/share/tesseract-ocr/5/tessdata/` are auto-detected. | Verify `eng`, `hin`, `guj`, `osd`, and `pdf.ttf` in Docker build check. |
| `backend/app/services/file_converter.py:66` | Font stack lists `"Nirmala UI", "Noto Sans Devanagari", "Noto Sans Gujarati", "Noto Sans", "Mangal", "Shruti", "DejaVu Sans"` | `Nirmala UI`/`Mangal`/`Shruti` are Windows-only. Without Noto fonts on Linux, Hindi/Gujarati TXT/MD→PDF renders tofu boxes (`□`). | Install `fonts-noto-core` (or `fonts-noto-extra` selectively / `fonts-lohit-deva` + `fonts-lohit-gujr` to save image size) + `fonts-dejavu-core` in Dockerfile. |
| `backend/app/core/security.py:212` | `run_safe_subprocess` uses `subprocess.run(..., timeout=...)` | On Linux, LibreOffice (`soffice`) can spawn `soffice.bin` child processes that survive timeout kills and leak `~250 MB` RAM. | Add `start_new_session=True` on POSIX and kill entire process group (`os.killpg`) on `TimeoutExpired` in Phase 7B. |
| `backend/app/api/routes/documents.py:102` | `stream_preview_pdf` interpolates `Path(record.filename).stem` without `sanitize_filename()` | Minor header-hygiene gap vs `stream_document_file`. | Wrap filename with `sanitize_filename()`. |
| `backend/app/api/routes/documents.py:25-31` | `_preview_locks` dict never pruned on TTL expiration | Slow unbounded dict growth in long-running public server. | Prune stale lock entries during periodic cleanup. |
| `backend/app/main.py:159-168` | Root `/` returns JSON metadata instead of SPA | Browser visiting `https://app.onrender.com/` wouldn't see DocMorph UI. | Mount `frontend/dist` static files + SPA fallback route when `frontend/dist` exists. |
| `backend/app/core/file_manager.py:72` | Startup cleanup checks `DOCMORPH_TEMP_DIR` | Good — container `/tmp/docmorph_runtime` starts clean on restart/redeploy. | Explicitly set `DOCMORPH_TEMP_DIR=/tmp/docmorph_runtime`. |

---

## 6. External Dependencies Evaluation for Linux Docker

| Component | Debian/Ubuntu Package (`python:3.12-slim` base) | Approx. Disk Size | Purpose | Recommendation |
| :--- | :--- | :--- | :--- | :--- |
| **Tesseract OCR + Indic packs** | `tesseract-ocr`, `tesseract-ocr-eng`, `tesseract-ocr-hin`, `tesseract-ocr-guj` | ~120–160 MB | OCR Scanner, Mode B, Searchable PDF | **Include** (verify `pdf.ttf` & `--list-langs` at build time). |
| **LibreOffice Headless (slim)** | `libreoffice-writer`, `libreoffice-core` *(avoid full `libreoffice` meta-package!)* | ~350–500 MB *(vs ~900+ MB full suite)* | `.doc`/`.docx` preview, conversion, Unicode PDF | **Include writer+core only** with `--no-install-recommends` — test exact conversion parity in Docker. |
| **Indic & Latin Fonts** | `fonts-dejavu-core`, `fonts-noto-core` *(or `fonts-lohit-deva` + `fonts-lohit-gujr`)* | ~40–150 MB | Hindi/Gujarati `TXT/MD → PDF` & Word rendering | **Include** (`lohit` + `dejavu` if slimming image, or `fonts-noto-core` for best Indic quality). |
| **OpenCV / PyMuPDF libs** | `libglib2.0-0`, `libgl1` *(only if wheel requires; `opencv-python-headless` usually needs minimal libs)* | ~10–30 MB | OpenCV headless & PyMuPDF | Verify at build time with `--no-install-recommends`. |
| **Ghostscript** | `ghostscript` | ~50 MB | Optional advanced PDF compression | **Exclude** (consistent with existing project decision; saves image size). |
| **Python packages** | `backend/requirements.txt` *(upgrade `pillow>=13.1.0,<14.0`)* | ~200 MB | Core API & document engines | **Include**; use multi-stage Docker build to keep Node/npm & build caches out of final image. |

> **Docker Optimization Tip:** Use a **2-stage Dockerfile**: Stage 1 (`node:22-alpine`) builds `frontend/dist`; Stage 2 (`python:3.12-slim`) installs only runtime apt/pip packages + copies `backend/` and `frontend/dist`, running as a **non-root user** (`docmorph`).

---

## 7. Recommended Cloud Limits vs. Local Limits

Local defaults **MUST remain completely unchanged**. Introduce `DOCMORPH_DEPLOYMENT_MODE=local|cloud` (default: `local`) with these recommended **cloud-mode** overrides via env vars:

| Setting (`DOCMORPH_*`) | Local Default (Unchanged) | Recommended Cloud Free (`512 MB` / `0.1 CPU`) | Rationale |
| :--- | ---: | ---: | :--- |
| `MAX_FILE_SIZE_BYTES` | `500 MiB` | **`20 MiB`** (`20971520`) | Prevents RAM/disk spikes & protects `5 GB/mo` bandwidth |
| `MAX_COMBINED_UPLOAD_BYTES` | `1 GiB` | **`40 MiB`** (`41943040`) | Safe combined limit for merges on ephemeral disk |
| `CHUNK_SIZE_BYTES` | `5 MiB` | **`2 MiB`** (`2097152`) | Lowers peak HTTP request buffer RAM |
| `MAX_PDF_PAGES` | `2,000` | **`100`** | Keeps Smart Replace / Render / Split fast on `0.1 CPU` |
| `MAX_MERGE_FILES` | `50` | **`10`** | Avoids 20+ sequential LibreOffice startups |
| `MAX_OCR_PAGES` | `500` | **`15`** | Keeps CPU OCR jobs within `120s` timeout |
| `MAX_IMAGE_PIXELS` | `178,956,970` | **`40,000,000`** (~6300×6300) | Prevents huge PNG/TIFF decode from OOM-killing `512 MB` |
| `MAX_WORKERS` | `min(4, cpu//2)` | **`1`** | **Mandatory** to prevent concurrent LO/Tesseract OOM kills |
| `JOB_TIMEOUT_SECONDS` | `600s` | **`120s`** | Releases stuck workers promptly |
| `OUTPUT_TTL_SECONDS` | `1800s` (30m) | **`600s`** (10m) | Reclaims ephemeral disk aggressively |
| `UPLOAD_TTL_SECONDS` | `3600s` (60m) | **`900s`** (15m) | Matches Render's 15m idle spin-down |
| `CLEANUP_INTERVAL_SECONDS` | `300s` (5m) | **`120s`** (2m) | Keeps ephemeral disk usage low |
| `MIN_FREE_DISK_BYTES` | `1 GiB` | **`128 MiB`** (`134217728`) | Prevents false rejections on small container overlays |
| `COOKIE_SECURE` | `false` | **`true`** | HTTPS-only cookies behind Render TLS proxy |
| `ALLOWED_HOSTS` | `127.0.0.1,localhost,testserver` | `<app>.onrender.com` | Blocks spoofed `Host` headers / DNS rebinding |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | `https://<app>.onrender.com` | Strict same-origin allowlist |

---

## 8. Public Deployment Security Audit

DocMorph already has strong baseline security (extension allowlist, magic-byte validation, DOCX ZIP-bomb/macro blocking, `shell=False`, `secrets.compare_digest` session checks, `TrustedHostMiddleware`, HTTP security headers, zero PII logging). **Before exposing publicly on the internet, close these gaps:**

1. **Chunk-Body RAM Exhaustion (`uploads.py:48` — High):** `await request.body()` reads unbounded bytes into RAM before checking size. Stream the body with a hard cap (`chunk_size_bytes + margin`, e.g., `2.5 MiB` in cloud mode) and return `413` immediately if exceeded.
2. **Rate Limiting & Global Resource Quotas (High):** There is currently **no rate limiting** and **no cap** on total concurrent queued jobs, total active uploads, total documents per session, or total runtime disk usage. Add lightweight in-memory controls (zero Redis/DB needed):
   - Per-IP sliding window limit (using Render's `X-Forwarded-For` carefully) on upload init, job creation, and preview-PDF conversion (e.g., `20 uploads/min`, `10 jobs/min`, `60 req/min` API general).
   - Global caps: max `3` queued/active jobs total, max `1` active LibreOffice/OCR subprocess, max `250 MiB` total temp dir size, max `15` stored docs per session.
3. **Subprocess Process-Group Termination (`security.py:212` — Medium):** Kill entire process group (`start_new_session=True` + `os.killpg`) when LibreOffice or Tesseract times out so orphaned `soffice.bin` workers cannot linger and consume RAM.
4. **Reverse Proxy Trust & Cookie Security (Medium):** Enable `--proxy-headers` on Uvicorn (trusted only from Render's loopback/proxy) and set `DOCMORPH_COOKIE_SECURE=true`.
5. **Security Headers Expansion (`main.py:125` — Low–Medium):** Add for hosted HTTPS mode:
   - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
   - `Content-Security-Policy` allowing `'self'`, `'wasm-unsafe-eval'` / worker `'self' blob:` (verify PDF.js worker compatibility!), `'unsafe-inline'` styles only if required by Tailwind/Framer Motion, and `img-src 'self' data: blob:`
6. **Non-Root Container & Minimal Attack Surface (Medium):** Run Docker container as non-root UID, disable `/docs` & `/redoc` optionally in public cloud mode (or keep if desired for open-source transparency), and never mount secrets into the image.
7. **Preview PDF Header Hygiene & Lock Pruning (Low):** Sanitize `Content-Disposition` filename in `stream_preview_pdf` (`documents.py:102`) and clean expired `_preview_locks` entries during periodic cleanup.
8. **Session Cookie Caveat:** Users can clear cookies or open incognito sessions to bypass *per-session* quotas — pair session quotas with *global* disk/job caps and *per-IP* rate limits.

---

## 9. Dependency & Pillow Security Advisory Review

| Package | Current Repo Version | Advisory | Status as of 2026-12-28 | Phase 7B Action |
| :--- | :--- | :--- | :--- | :--- |
| **`pillow`** | `13.0.0` | **`CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`** (Medium: `INT32_MIN % -1` crash in `PIL.ImageMath` on mode-`I` TIFFs) | **FIXED in `Pillow 13.1.0`** (verified via NVD/Tenable advisory search; previously unpatched when Phase 5.1 ran!) | **Upgrade `backend/requirements.txt` to `pillow>=13.1.0,<14.0`**, verify `pip-audit` reports **`0 known vulnerabilities`**, and re-run full 65-test suite. |
| **Other Python deps** | Various | None reported in Phase 5.1 / CI `pip-audit` | Clean | Re-run `pip-audit` after Pillow upgrade during Phase 7B. |
| **Frontend npm deps** | `react-router-dom@7.18.8`, etc. | None (`npm audit`: `0 vulnerabilities`) | Clean | Re-run `npm audit` during Phase 7B Docker build verification. |
| **Debian OS packages** | `python:3.12-slim` + apt | OS-level CVEs ship periodically | Needs fresh image build | Run `apt-get upgrade -y` or rebuild Docker image on major security updates. |

> Note: DocMorph still has **zero** `PIL.ImageMath` usage, so `CVE-2026-137940` is not currently reachable — upgrading to `13.1.0` eliminates the last remaining advisory cleanly before public cloud exposure.

---

## 10. Privacy Policy & UI Disclosure Changes Required

Because Render Free processes uploaded documents on a **remote server** (not on the user's device), local-only claims must dynamically adapt when `deployment_mode === "cloud"` (exposed via `/api/v1/capabilities`):

| Location | Current Local-First Copy | Required Change for Cloud Mode |
| :--- | :--- | :--- |
| **Homepage Hero Pill** (`HomePage.tsx:113`) | `All 12 Tools Live · Local-First · Open Source (AGPL-3.0)` | Show `All 12 Tools Live · Hosted Demo (Temporary Processing) · AGPL-3.0` when cloud mode is active. |
| **Homepage Benefits Card** (`HomePage.tsx:33`) & **HeroVisual** (`HeroVisual.tsx:79`) | `Local-First Processing` / `Zero accounts · Local-first` | Clearly distinguish: *"Temporary Cloud Processing — files are processed on our server and auto-deleted after 10–15 minutes (or run locally for 100% offline privacy)."* |
| **Upload Zones (All Tools)** | No remote-upload warning | Add concise notice on public hosted instance: *"Hosted demo: do not upload highly sensitive personal, legal, or confidential records. Files are deleted automatically after processing/TTL."* |
| **Privacy Page** (`PrivacyPage.tsx:18-68`) | Already includes *"Local Execution vs. Hosted Execution"*! | Expand for hosted mode: disclose **hosting provider (Render, ephemeral server storage, HTTPS in transit)**, exact cloud TTLs (`10–15 min`), **zero guaranteed secure disk erasure**, Render standard access/network logs (IP/HTTP metadata), and link to **self-hosting locally** for sensitive docs. |
| **Footer** (`Footer.tsx:19`) | `...built for local-first workflows...` | Keep accurate for both modes (e.g., *"built for privacy-focused local or self-hosted workflows"*); ensure **Source Code link** is always visible (see Section 11). |
| **Backend OpenAPI Description** (`main.py:103`) | `Privacy-focused, local-first document processing API.` | Reflect actual mode (`hosted` vs `local-first`). |

---

## 11. AGPL-3.0-or-Later Licensing Review for Network Deployment

DocMorph is licensed under **`AGPL-3.0-or-later`** (required due to `PyMuPDF 1.28.2`).

Under **AGPL-3.0 Section 13 (Remote Network Interaction)**:
1. **Trigger:** Users interact with DocMorph remotely over the network (public Render web app), and DocMorph contains modifications/application code licensed under AGPL-3.0-or-later.
2. **Obligation:** Every user interacting with the hosted web app **must be prominently offered an opportunity to receive the Corresponding Source** of the exact running version, free of charge, over a network server.
3. **Practical Compliance Checklist for Phase 7B/7C:**
   - **Set `VITE_GITHUB_URL=https://github.com/krish0145/DocMorph`** in the Docker build args so the Footer displays a **real, working link** (never `"GitHub (Pending Repo)"`!).
   - Keep a prominent **"Source Code (AGPL-3.0)"** link in the persistent Footer (and About/Privacy pages) pointing to the exact public repository & matching release/commit tag deployed on Render.
   - Ensure the **exact code deployed** (including Dockerfile, cloud config, and any Phase 7B patches) is committed and published publicly in the linked GitHub repo before announcing the public URL.
   - Confirm no proprietary fonts or non-redistributable binaries are bundled into the Docker image (only Debian/FOSS packages: `tesseract-ocr`, `libreoffice`, `fonts-noto-core`/`fonts-dejavu-core`, `@fontsource/inter`).
   - Add a `source_url` field in `/api/v1/capabilities` so API users also see the AGPL-3.0 Corresponding Source link.

---

## 12. Key Risks & Mitigations

| Risk | Likelihood | Severity | Mitigation |
| :--- | :--- | :--- | :--- |
| **LibreOffice OOM kills 512 MB container** | **High** | Critical | `max_workers=1` + single heavy-task semaphore + `libreoffice-writer` slim install + empirical Docker `--memory=512m` stress test in Phase 7B. Fallback: disable `.doc`/LO-heavy ops or warn clearly if OOM occurs. |
| **Ephemeral sleep wipes active user uploads** | High | Medium | Match `UPLOAD_TTL=15m` / `OUTPUT_TTL=10m`, show clear banner on `DOCUMENT_NOT_FOUND` / cold start, never promise persistent storage. |
| **Abuse / bot traffic exhausts 5 GB/mo bandwidth or CPU** | Medium | High | Strict cloud file caps (`20 MiB`), per-IP rate limiting, global job/disk caps, streaming chunk cap, `robots.txt` optional. |
| **Slow UX on 0.1 CPU (especially OCR & Word preview)** | High | Medium | Tight page limits (`15` OCR pages, `100` PDF pages), clear honest ETAs, non-blocking event loop (`run_in_threadpool`). |
| **Docker build/image bloat slows cold starts** | Medium | Medium | Multi-stage build, `libreoffice-writer` instead of full meta-package, `--no-install-recommends`, no Ghostscript, clean apt cache. |
| **Unpatched container OS CVEs** | Low–Medium | Medium | Pin major base tags, document periodic redeploy/rebuild habit, keep `pip-audit` + `npm audit` green. |

---

## 13. Phased Implementation Plan (Zero Paid Services)

### Phase 7B — Cloud Hardening, Dockerfile & Local Container Verification *(No Render deploy yet)*
1. **Upgrade Pillow** (`backend/requirements.txt`: `pillow>=13.1.0,<14.0`), verify `pip-audit` reports **0 vulnerabilities**, update `THIRD_PARTY_LICENSES.md` & `SECURITY_REPORT.md`.
2. **Add `deployment_mode` (`local` | `cloud`)** to `Settings` (`config.py`) + expose `deployment_mode` & `source_url` in `/api/v1/capabilities` — keeping all local defaults 100% unchanged.
3. **Cloud security & stability fixes:**
   - Stream/cap `PUT /uploads/{id}/chunks/{index}` request body size.
   - Add lightweight in-memory per-IP rate limiter + global caps (active jobs, heavy subprocess semaphore `1`, max temp dir bytes, docs per session).
   - Move blocking preview/analyze endpoints off the async event loop (`def` / `run_in_threadpool`).
   - Add POSIX process-group cleanup (`start_new_session=True`, `os.killpg`) on subprocess timeout in `security.py`.
   - Fix `stream_preview_pdf` filename sanitization, prune expired `_preview_locks`, add `os.name == "nt"` guards in `format_manager.py` / `ocr_service.py`, add optional HSTS/CSP headers in cloud mode.
4. **Same-origin SPA serving** in `main.py` (serve `frontend/dist` + SPA fallback when directory exists; local dev unchanged).
5. **Cloud-aware UI & AGPL disclosures** (`HomePage`, `PrivacyPage`, `Footer`, `UploadZone` notice when `deployment_mode === 'cloud'`).
6. **Create `Dockerfile`, `.dockerignore`, and `render.yaml`** (multi-stage build, non-root user, `tesseract-ocr-{eng,hin,guj}`, `libreoffice-writer`, Noto/DejaVu fonts, `--proxy-headers`, `VITE_GITHUB_URL` build arg, `/api/v1/health` health check).
7. **Verification:** Full `pytest`, `ruff`, `pip-audit`, `npm run typecheck`, `npm run build`, `npm audit`. If Docker is available locally, test inside **`docker run --memory=512m --cpus=0.1` (or lowest supported)** measuring actual RSS for all 12 tools!

### Phase 7C — Render Free Deployment & Live Smoke Testing *(Requires explicit user approval)*
1. Review & push `feature/cloud-deployment` (or merge to `main` so AGPL source matches deployed app!).
2. Connect GitHub repo to Render Free Web Service using `render.yaml` / Dockerfile (`env` vars from Section 7).
3. Empirically test all **12 tools** on the live `*.onrender.com` URL using tiny & medium synthetic documents (PDF, DOCX, `.doc`, Hindi/Gujarati OCR & Unicode TXT→PDF).
4. Record actual live cold-start time, conversion times, any OOM/timeout failures, and honestly adjust cloud tool limits/warnings if any tool exceeds `512 MB`.
5. Update `README.md`, `PROJECT_STATUS.md`, `TASKS.md`, `HANDOVER.md`, and `CHANGELOG.md` with the live URL and honest hosted limitations.
