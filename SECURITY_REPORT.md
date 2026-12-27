# DocMorph — Phase 5 Security, Privacy & QA Report

_Audited: 2026-12-27 | Release Target: `v0.5.0` (Local-First Open Source, `AGPL-3.0-or-later`)_

## 1. Executive Summary
DocMorph passed its Phase 5 security, privacy, licensing, and Git-history audit with **no critical vulnerabilities**, **zero secrets or personal documents in Git history**, **zero `shell=True` subprocess calls**, **zero external API or tracking calls**, and **all 12 tools operational**. Two defense-in-depth gaps discovered during review (DOCX ZIP-bomb/macro validation and HTTP security headers) were fixed and verified with automated regression tests. One upstream major-version npm advisory (`react-router-dom` v6 → v7) is documented with explicit risk assessment and deferred rather than blindly upgraded.

## 2. Security Findings & Mitigations

| ID | Severity | Finding | Status | Fix / Rationale |
| :--- | :--- | :--- | :--- | :--- |
| SEC-01 | **Medium** | `.docx` signature check verified ZIP magic bytes only (did not inspect entry count, expansion ratio, traversal member names, or embedded VBA macros) | **Fixed** | Added `validate_docx_archive_safety()` in `backend/app/core/security.py`: blocks `word/vbaProject.bin` / `vbaData.xml` (`MACROS_BLOCKED`), `../` or absolute entry paths (`UNSAFE_ARCHIVE`), `> 5,000` entries, `> 512 MiB` uncompressed total, and `> 100×` compression ratio on entries `>= 1 MiB` (`ZIP_BOMB_BLOCKED`) |
| SEC-02 | **Low** | Missing HTTP security response headers on API responses | **Fixed** | Added middleware in `backend/app/main.py` setting `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, and `Permissions-Policy: camera=(), microphone=(), geolocation=()` |
| SEC-03 | **Low** | `stream_document_file` interpolated `record.filename` directly without re-sanitizing at header emission | **Fixed** | Applied `sanitize_filename(record.filename)` before building `Content-Disposition` in `backend/app/api/routes/documents.py` |
| SEC-04 | **High (Upstream)** | `npm audit` flagged `react-router` `<7.18.3` (`GHSA-x8j4-g9rr-8j87` high ReDoS; `GHSA-wrjc-x8rr-h8h6` / `GHSA-7m2v-44vx-v55w` moderate open-redirect bypass; `GHSA-337j-9hxr-rhxg` moderate SSR hydration) | **Documented (Mitigated)** | Requires breaking major bump (`react-router-dom` `6.x → 7.18.8`). **Mitigated in DocMorph:** pure client-side Vite SPA (no SSR hydration), fixed static route table (no arbitrary user-controlled redirect URLs). Planned for dedicated post-release `react-router-dom` v7 migration |
| SEC-05 | **Info** | `pip-audit` is not installed in `backend/.venv` | **Documented** | No Python CVE claim is fabricated. Installed Python package versions and licenses were audited directly via `importlib.metadata` and recorded in `THIRD_PARTY_LICENSES.md` |
| SEC-06 | **Info** | Standard OS file deletion (`shutil.rmtree`) unlinks temp files rather than cryptographically zero-overwriting disk blocks | **Documented** | Standard behavior on SSD/NTFS/APFS; secure disk erasure is not claimed |

## 3. Code & Architecture Security Audit
- **Subprocess & Command Injection:** Only `run_safe_subprocess()` (`backend/app/core/security.py`) and `dependencies.py` invoke subprocesses — **100% `shell=False`**, explicit argument lists, isolated LibreOffice profile (`-env:UserInstallation=...`), and strict timeouts.
- **Dangerous Python Primitives:** `git grep` confirmed zero `eval(`, `exec(`, `pickle`, or `yaml.load` calls across `backend/app/`.
- **Session & Download Isolation:** Unguessable `secrets.token_urlsafe(24)` IDs, `HttpOnly` + `SameSite=Lax` cookies (`docmorph_session`), constant-time `secrets.compare_digest` ownership verification on every document and job route, and `ensure_within_directory()` path-traversal guards.
- **Binding & CORS:** Defaults to `127.0.0.1:8000` (localhost only) with explicit `cors_origins` allowlist (`http://localhost:5173,http://127.0.0.1:5173`).
- **Privacy & Logging:** Only 5 `logger.*` calls exist across the entire backend; none log document contents, extracted text, filenames with PII, roll numbers, or passwords. Zero external APIs, analytics, or CDN requests (`@fontsource/inter` and `pdf.worker.min.mjs` are locally bundled).
- **Macro & Script Blocking:** Strict upload extension allowlist blocks `.docm`, `.dotm`, `.xlsm`, `.pptm`, `.svg`, `.html`, `.js`, `.ps1`, `.exe`, etc.; `.docx` archives containing VBA macros are blocked even if renamed to `.docx`.

## 4. Git History & Repository Hygiene
- Audited all commits on `main` via `git log --all --name-only` and `git grep`:
  - **Zero** `.env` files (only `.env.example`), **zero** API keys/tokens/private keys, **zero** `.pdf`/`.docx`/`.doc`/`.png`/`.jpg` user documents, **zero** `.venv` or `node_modules` committed, and **zero** machine-specific `C:\Users\...` paths in source code.
  - `.gitignore` excludes secrets, `.env*`, virtual environments, `node_modules`, build artifacts, logs, temp storage, and arbitrary documents.

## 5. Dependency & License Verification
- **Project License:** `AGPL-3.0-or-later` (full verbatim GNU AGPLv3 text in `LICENSE`), required for compatibility with `PyMuPDF 1.28.2` (AGPL-3.0 dual-licensed).
- **Updated `THIRD_PARTY_LICENSES.md`** with exact verified installed Python versions and licenses (`fastapi 0.168.5`, `uvicorn 0.58.0`, `pydantic 2.14.4`, `pymupdf 1.28.2`, `pypdf 5.9.0`, `pillow 11.3.0`, `python-docx 1.2.0`, `reportlab 4.5.1`, `pytesseract 0.3.13`, `pdf2docx 0.5.13`, `opencv-python-headless 5.1.0.95`, `numpy 2.5.5`, `lxml 6.2.1`, `certifi 2026.11.20`).
- **Fonts:** Only `@fontsource/inter` (`OFL-1.1`) is bundled. Hindi/Gujarati `TXT/MD → PDF` uses local LibreOffice + OS/Noto fonts without redistributing proprietary system fonts.
- **External Binaries (not bundled):** Tesseract OCR (`Apache-2.0`), LibreOffice (`MPL-2.0`), Ghostscript (`AGPL-3.0`, intentionally not installed).

## 6. Release Readiness Assessment
- **Ready for public GitHub publication** as a **local-first** open-source release once Phase 6 documentation/CI/setup scripts are added.
- **Known pre-release follow-up (non-blocking for local use):** Upgrade `react-router-dom` from `6.x` to `7.18.8+` in a dedicated tested branch to clear `npm audit` findings, and run `pip-audit` in CI once configured in Phase 6.
- **Unverified ceilings remain documented honestly** (see `PERFORMANCE_REPORT.md`): full `500 MiB` upload, `1 GiB` combined merge, `50`-file merge, and `500`-page OCR CPU runs.
