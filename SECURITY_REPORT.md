# DocMorph — Phase 5.1 Security, Privacy & QA Report (Final Closure)

_Audited & Closed: 2026-12-27 | Release Target: `v0.5.1` (Local-First Open Source, `AGPL-3.0-or-later`)_

## 1. Executive Summary
DocMorph passed Phase 5.1 final security closure with:
- **Frontend (`npm audit`):** **`0 vulnerabilities`** (`react-router-dom` cleanly migrated from `6.28.1` → `7.18.8`).
- **Backend (`pip-audit`):** Reduced from **`195 known vulnerabilities` → `1` unpatched upstream advisory** (`pillow 13.0.0`, `CVE-2026-137940`, no fix version yet — affects `PIL.ImageMath` only, which DocMorph never imports or calls).
- **DNS rebinding / Host header protection:** Added `TrustedHostMiddleware` (`127.0.0.1`, `localhost`, `testserver`, configurable via `DOCMORPH_ALLOWED_HOSTS`).
- **Zero secrets, zero personal documents, zero `shell=True`, zero external APIs or trackers.**

## 2. Security Findings & Mitigations

| ID | Severity | Finding | Status | Fix / Rationale |
| :--- | :--- | :--- | :--- | :--- |
| SEC-01 | **Medium** | `.docx` signature check checked ZIP magic bytes only | **Fixed** | `validate_docx_archive_safety()` in `backend/app/core/security.py` blocks ZIP bombs (`>100×` ratio or `>512 MiB` uncompressed), `>5,000` entries, path-traversal members, and embedded VBA macros (`word/vbaProject.bin`, `vbaData.xml`) |
| SEC-02 | **Low** | Missing HTTP security response headers on API responses | **Fixed** | Middleware in `backend/app/main.py` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), microphone=(), geolocation=()` |
| SEC-03 | **Low** | `stream_document_file` did not re-sanitize `Content-Disposition` filename | **Fixed** | Applied `sanitize_filename(record.filename)` before header emission in `backend/app/api/routes/documents.py` |
| SEC-04 | **High (Resolved)** | `npm audit` flagged `react-router` `<7.18.3` (ReDoS & open-redirect advisories) | **Fixed** | Upgraded `react-router-dom` to `7.18.8` (app uses only `BrowserRouter`, `Routes`, `Route`, `Link`, `NavLink`, `useParams`). `npm audit` now reports **`0 vulnerabilities`** |
| SEC-05 | **High (Resolved)** | `pip-audit` flagged `pillow 11.3.0` (77), `pypdf 5.9.0` (104), `pip 25.0.1` (12), `pytest 8.4.2` (2) = **195 total** | **Fixed (194/195)** | Upgraded inside `backend/.venv` to `pillow 13.0.0`, `pypdf 7.4.2`, `pip 26.3.1`, and `pytest 9.2.0`; updated `backend/requirements.txt` (`pillow>=13.0.0,<14.0`, `pypdf>=7.2.0,<8.0`) |
| SEC-06 | **Medium (Upstream, Unpatched)** | `pip-audit` reports 1 advisory on `pillow 13.0.0`: `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`, `fix_versions: []`) | **Documented (Not Reachable)** | Integer divide/modulo crash (`INT32_MIN % -1`) strictly inside `PIL.ImageMath` on signed 32-bit mode-`I` TIFFs. Verified **zero** `ImageMath` usage anywhere in DocMorph (`git grep ImageMath`). Will update Pillow once an upstream patch ships |
| SEC-07 | **Medium** | No `Host` header allowlist against DNS rebinding to `127.0.0.1:8000` | **Fixed** | Added `TrustedHostMiddleware` in `backend/app/main.py` defaulting to `127.0.0.1,localhost,testserver` (configurable via `DOCMORPH_ALLOWED_HOSTS`). Verified `Host: evil.example.com` returns `400` |
| SEC-08 | **Low** | Terminal job status published before `work_dir` deletion | **Fixed** | Reordered `job_manager.py` to delete `record.work_dir` before setting `CANCELLED`/`FAILED` |
| SEC-09 | **Info** | Standard OS `shutil.rmtree` unlinks temp files rather than cryptographically zero-overwriting disk blocks | **Documented** | Standard OS/SSD behavior; secure disk erasure is not claimed |

## 3. Code, Network & Privacy Verification
- **Localhost binding:** Backend defaults to `127.0.0.1:8000`, frontend dev/preview bind to `127.0.0.1:5173` / `4173`.
- **Host / Origin / CORS:** Live probe confirmed `Host: evil.example.com` → `400`, disallowed `Origin: https://evil.example.com` → no `Access-Control-Allow-Origin` header, Vite proxy `127.0.0.1:5173/api/v1/health` → `200`.
- **Subprocess safety:** 100% `shell=False` with isolated LibreOffice temp profile (`-env:UserInstallation=...`) and strict timeouts.
- **Dangerous primitives:** Zero `eval(`, `exec(`, `pickle`, `yaml.load`, or `PIL.ImageMath` calls in `backend/app/`.
- **Session isolation:** `secrets.token_urlsafe(24)` IDs, `HttpOnly` + `SameSite=Lax` cookies, constant-time `secrets.compare_digest` ownership verification on every document & job endpoint.
- **Privacy & logging:** Zero external APIs, zero analytics/CDNs, zero document contents/PII in logs.

## 4. Git History & License Audit
- Audited all commits on `main`: zero `.env` files (only `.env.example`), zero API keys/tokens/private keys, zero user documents, zero `.venv` or `node_modules`, zero machine-specific `C:\Users\...` paths in source code.
- License: `AGPL-3.0-or-later` (complete verbatim GNU AGPLv3 text in `LICENSE`), compatible with `PyMuPDF 1.28.2`, `pdf2docx 0.5.13`, `pillow 13.0.0`, `pypdf 7.4.2`, `opencv-python-headless 5.1.0.95`, Tesseract (`Apache-2.0`), LibreOffice (`MPL-2.0`), and `@fontsource/inter` (`OFL-1.1`). See `THIRD_PARTY_LICENSES.md`.

## 5. Final Verification Status
- `npm audit`: **`0 vulnerabilities`**
- `pip-audit`: **`1` unpatched upstream (`CVE-2026-137940`, not reachable)**
- `ruff check app tests`: **`All checks passed!`**
- Frontend `tsc --noEmit && vite build`: **Passed (`5.28s`)**
- Live Host/CORS/proxy/headers checks: **Passed (`proxy_ok: 200`, `bad_host: 400`, `evil_cors: None`)**
- Backend `pytest`: **`65 passed, 2 warnings in 76.71s`** (100% green single full run!)

## 6. Release Readiness
**Phase 5 fully closed — ready for Phase 6 (Documentation, Setup Scripts, CI & GitHub Release Prep).** Keep `pip-audit` & `npm audit` in GitHub Actions CI so `CVE-2026-137940` is picked up automatically once Pillow ships a patch.
