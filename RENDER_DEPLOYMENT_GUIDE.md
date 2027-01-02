# DocMorph — Render Free Deployment Guide (Phase 7D)

_Branch: `feature/cloud-deployment` | Existing Release: `v1.0.0` (untouched on `main`) | Budget: **₹0 / month**_

> **Zero deployment executed yet.** Follow these exact steps only when you are ready to deploy a **restricted initial preview** on Render Free before opening public access.

---

## 1. Prerequisites (Free Only)
- GitHub repository: `https://github.com/krish0145/DocMorph` with branch `feature/cloud-deployment` pushed (only after your approval).
- Free Render account at https://render.com (no credit card required for Free Web Services — verify Render's current free-tier availability before selecting).
- Two random secret tokens generated locally (keep them private — **never commit them to Git**):
  ```powershell
  python -c "import secrets; print('ACCESS:', secrets.token_urlsafe(24)); print('DIAG:', secrets.token_urlsafe(24))"
  ```

---

## 2. Exact Step-by-Step Render Setup (Manual Web Service — Recommended)

1. Log in to **Render Dashboard** → click **New +** → **Web Service**.
2. Connect GitHub and select repository **`krish0145/DocMorph`**.
3. Configure service fields exactly as follows:
   - **Name:** `docmorph` *(or your preferred unique subdomain — note the exact `<name>.onrender.com` assigned!)*
   - **Language / Runtime:** **`Docker`**
   - **Branch:** **`feature/cloud-deployment`** *(do NOT merge into `main` until live testing succeeds)*
   - **Region:** **`Oregon (US West)`** *(or closest available free region)*
   - **Root Directory:** *(leave blank — uses repo root)*
   - **Dockerfile Path:** `./Dockerfile`
   - **Docker Command:** *(leave blank — uses Dockerfile `ENTRYPOINT` + `CMD`)*
   - **Instance Type / Plan:** **`Free`** (`512 MB RAM`, `0.1 CPU`, ephemeral disk, spins down after 15m idle)
4. Expand **Advanced** and set:
   - **Health Check Path:** **`/api/v1/health`**
   - **Auto-Deploy:** **`Off`** *(manual deploys only until verified)*
5. Under **Environment Variables**, add the following keys (replace `docmorph.onrender.com` with your **exact** Render hostname!):

| Key | Value | Purpose |
| :--- | :--- | :--- |
| `DOCMORPH_ENV` | `production` | Production label |
| `DOCMORPH_DEPLOYMENT_MODE` | `cloud` | Activates cloud profile, limits, HSTS, CSP & notices |
| `DOCMORPH_TEMP_DIR` | `/tmp/docmorph_runtime` | Writable isolated temp directory |
| `DOCMORPH_SOURCE_URL` | `https://github.com/krish0145/DocMorph/tree/feature/cloud-deployment` | **AGPL-3.0 Section 13** link matching deployed code |
| `DOCMORPH_ALLOWED_HOSTS` | `<your-app>.onrender.com,127.0.0.1,localhost` | `TrustedHostMiddleware` (exact `GET`/`HEAD /api/v1/health` also accepts Render internal probe hosts) |
| `DOCMORPH_CORS_ORIGINS` | `https://<your-app>.onrender.com` | Strict same-origin allowlist |
| `DOCMORPH_COOKIE_SECURE` | `true` | HTTPS-only cookies behind Render TLS |
| `DOCMORPH_TRUST_PROXY_HEADERS` | `true` | Reads Render/Cloudflare edge-overwritten client-IP headers |
| `DOCMORPH_TRUSTED_PROXY_HOPS` | `0` | Render/Cloudflare convention (`True-Client-IP` / `CF-Connecting-IP` only; leftmost XFF is **never** trusted because Render/CF appends to client XFF; falls back to socket peer if edge headers are absent/malformed) |
| `DOCMORPH_ENABLE_API_DOCS` | `false` | Returns `404` JSON on `/docs`, `/redoc`, `/openapi.json` |
| `DOCMORPH_RATE_LIMIT_ENABLED` | `true` | Enables sliding-window per-IP rate limiting |
| `DOCMORPH_RATE_LIMIT_JOB_STATUS_PER_MINUTE` | `60` | Dedicated bounded polling bucket |
| `DOCMORPH_MAX_FILE_SIZE_BYTES` | `20971520` | `20 MiB` provisional single-file cap |
| `DOCMORPH_MAX_COMBINED_UPLOAD_BYTES` | `52428800` | `50 MiB` provisional merge cap |
| `DOCMORPH_CHUNK_SIZE_BYTES` | `2097152` | `2 MiB` chunk size |
| `DOCMORPH_MAX_PDF_PAGES` | `100` | Provisional PDF page cap |
| `DOCMORPH_MAX_MERGE_FILES` | `10` | Provisional merge file count cap |
| `DOCMORPH_MAX_OCR_PAGES` | `10` | Provisional OCR page cap |
| `DOCMORPH_MAX_WORKERS` | `1` | Single worker for `512 MB` RAM |
| `DOCMORPH_MAX_CONCURRENT_HEAVY_JOBS` | `1` | Prevents overlapping LibreOffice/OCR OOMs |
| `DOCMORPH_MAX_QUEUED_JOBS` | `3` | Bounded queue ceiling |
| `DOCMORPH_MAX_DOCS_PER_SESSION` | `15` | Per-session doc quota |
| `DOCMORPH_MAX_RUNTIME_STORAGE_BYTES` | `262144000` | `250 MiB` runtime storage ceiling |
| `DOCMORPH_OUTPUT_TTL_SECONDS` | `900` | `15 min` output retention |
| `DOCMORPH_UPLOAD_TTL_SECONDS` | `900` | `15 min` upload retention |
| `DOCMORPH_CLEANUP_INTERVAL_SECONDS` | `120` | `2 min` cleanup interval |
| `DOCMORPH_MIN_FREE_DISK_BYTES` | `134217728` | `128 MiB` free-disk floor |
| `DOCMORPH_JOB_TIMEOUT_SECONDS` | `120` | `120s` cooperative timeout |
| **`DOCMORPH_ACCESS_GATE_TOKEN`** | `<your-random-ACCESS-token>` | **Restricted initial preview gate** (`401` without token) |
| **`DOCMORPH_ENABLE_PROXY_DIAGNOSTICS`** | `true` *(temporary!)* | Enables `/api/v1/diagnostics/proxy` during verification |
| **`DOCMORPH_DIAG_TOKEN`** | `<your-random-DIAG-token>` | Protects the temporary diagnostic endpoint |

6. Click **Create Web Service** (first Docker build takes ~5–10 minutes on Render Free).

> **Alternative (`render.yaml` Blueprint):** You can also choose **New + → Blueprint** pointing to `feature/cloud-deployment`, then update `DOCMORPH_ALLOWED_HOSTS` / `DOCMORPH_CORS_ORIGINS` to match the assigned hostname and add the 3 temporary staging variables in the Render Environment tab.

---

## 3. Restricted Initial Testing & Safe Proxy-Header Check

1. Confirm Render marks the service **Live** (health check `/api/v1/health` returns `200`).
2. Confirm restricted access gate works (**header / JSON-body auth only — query-string `?access=` tokens are rejected to prevent URL, log, history, and Referer leakage!**):
   - Open `https://<your-app>.onrender.com/` → must show **HTTP `401`** (`ACCESS_RESTRICTED`, `Cache-Control: no-store`, `Referrer-Policy: no-referrer`).
   - Confirm `https://<your-app>.onrender.com/?access=<ACCESS-token>` is **also rejected with `401`**.
   - **Preferred API/CLI check (header-based):**
     ```powershell
     curl.exe -s -H "X-DocMorph-Access: <ACCESS-token>" "https://<your-app>.onrender.com/api/v1/capabilities"
     ```
   - **Optional browser session exchange (JSON POST body, never URL):**
     ```powershell
     curl.exe -s -c gate.cookies -X POST -H "Content-Type: application/json" -d '{"token":"<ACCESS-token>"}' "https://<your-app>.onrender.com/api/v1/access/login"
     ```
     (Or use a browser extension such as ModHeader to send `X-DocMorph-Access: <ACCESS-token>` during private preview testing.)
3. Verify Render's actual trusted-proxy header shape (returns **no raw IPs, tokens, or secrets**):
   ```powershell
   curl.exe -s -H "X-DocMorph-Access: <ACCESS-token>" -H "X-DocMorph-Diag-Token: <DIAG-token>" "https://<your-app>.onrender.com/api/v1/diagnostics/proxy"
   ```
   Expected output check:
   - `forwarded_proto`: `"https"`
   - `selected_source`: `"true-client-ip"` or `"cf-connecting-ip"` (if `"x-forwarded-for"`, verify `xff_hop_count` and adjust `DOCMORPH_TRUSTED_PROXY_HOPS` accordingly!)
4. **Immediately disable proxy diagnostics** in Render Dashboard: remove `DOCMORPH_ENABLE_PROXY_DIAGNOSTICS` and `DOCMORPH_DIAG_TOKEN` (save & redeploy).
5. Test representative **synthetic documents** (never private records):
   - Homepage dark/light theme, mobile layout, cloud banner, `Privacy & Security` disclosures, and **Source Code (AGPL-3.0)** footer link.
   - Live PDF.js preview (confirm browser DevTools console shows **zero CSP violations**!).
   - Smart Replace (PDF + DOCX), Extract Text (Mode A + B), OCR Scanner (`eng`/`hin`/`guj`), Remove Pages, Mixed Merge (PDF+DOCX+PNG), Split PDF, Convert Files (`TXT→PDF` Hindi/Gujarati, `PDF→DOCX`, `DOCX→PDF`), Compress, Organize, Extract Images, Add Watermark.
   - Confirm `/docs`, `/redoc`, and `/openapi.json` return `404` JSON.
   - Confirm uploading a signed 32-bit mode-`I` TIFF is rejected (`UNSAFE_TIFF_FORMAT`).
   - Confirm temporary `429` recovery behaves smoothly if triggered.

---

## 4. Phase 7E Live Verification Status (`docmorph-992a.onrender.com`)
- [x] Health endpoint returns minimized cloud payload `{"status":"ok","app":"DocMorph","version":"1.0.0"}` (Phase 7F; no disk/uptime/env metadata).
- [x] All 12 tools passed manual online testing.
- [x] Cookies verified `Secure; HttpOnly; SameSite=Lax`; cross-session `GET`/`DELETE` return `403`; post-cleanup `GET` returns `404`.
- [x] `/docs`, `/redoc`, `/openapi.json`, and invalid diagnostic token all return `404`.
- [x] Proxy check verified `selected_source: true-client-ip`, `forwarded_proto: https`, Cloudflare error `1000` on spoofed `CF-Connecting-IP`, and `xff_hop_count` `3 → 4` on spoofed `X-Forwarded-For` (mitigated in Phase 7F by never trusting leftmost XFF).

## 5. Going Public Status (`https://docmorph-992a.onrender.com/`)
- [x] `DOCMORPH_ENABLE_PROXY_DIAGNOSTICS` and `DOCMORPH_DIAG_TOKEN` removed (confirmed disabled live).
- [x] Cloud Docker Validation passed on `42fefef` (Run #6), `f2785cc` (Run #7), `60a4051` (Run #8), and **`1c4e70d` (Run #9)**.
- [x] `DOCMORPH_ACCESS_GATE_TOKEN` removed by owner; homepage accessible publicly; all 12 tools live; `/api/v1/health` returns `{"status":"ok","app":"DocMorph","version":"1.0.0"}`.
- [ ] **AGPL-3.0 Section 13 action required in Render Dashboard:** Live `/api/v1/capabilities` still returns `DOCMORPH_SOURCE_URL=https://github.com/krish0145/DocMorph/tree/4f8539c`. Update `DOCMORPH_SOURCE_URL` in Render Environment tab to `https://github.com/krish0145/DocMorph/tree/1c4e70d` *(or `https://github.com/krish0145/DocMorph/tree/feature/cloud-deployment` after pushing Phase 7I)* and redeploy.
- [ ] Push Phase 7I commit (owner approval required) and optionally redeploy Render so updated `README`/UI copy is live.
- [ ] Continue tracking PyPI (`pip-audit`) and upgrade `Pillow` to `13.1.0+` immediately once published (`CVE-2026-137940` currently has `fix_versions: []`).
- [ ] Optionally merge `feature/cloud-deployment` into `main` (do **not** alter `v1.0.0` tag!) and update `DOCMORPH_SOURCE_URL` to `https://github.com/krish0145/DocMorph`.
