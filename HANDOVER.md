# HANDOVER.md — DocMorph Agent Resume Guide

_Last updated: 2026-12-31_

## Current State
- **Phase:** **Phase 7G Complete** on branch `feature/cloud-deployment` (explicitly disabled Uvicorn proxy middleware with `--no-proxy-headers`, added `_ForwardedProtoMiddleware` keeping real socket peer in `scope["client"]`, added live Uvicorn integration test, fixed cloud-mode homepage `"zero cloud uploads"` copy, updated `config.py` comment, added `concurrency` cancellation to `cloud-validation.yml`; prior Runs #6 & #7 succeeded; **`82/82` pytest green**, `ruff` clean, frontend build `6.00s`, `npm audit` 0, `pip-audit` 1 unpatched upstream `CVE-2026-137940`; awaiting owner approval before redeploying Render or removing the access gate).
- **Published Release:** `v1.0.0` on `main` (tag `cbba88b`, untouched)
- **Active Branch:** `feature/cloud-deployment` (pushed for CI validation only; not merged into `main`)
- **Dev servers:** Backend `http://127.0.0.1:8000` (Swagger `/docs`), Frontend `http://127.0.0.1:5173`
- **Last verified commit:** Phase 7G commit on `feature/cloud-deployment` (see `git log -1`)
- **Key docs:** `RENDER_DEPLOYMENT_GUIDE.md`, `CLOUD_VALIDATION_REPORT.md`, `CLOUD_DEPLOYMENT_PLAN.md`, `CLOUD_SECURITY_REPORT.md`, `README.md`, `docs/INSTALLATION.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `CONTRIBUTING.md`, `SECURITY.md`, `PERFORMANCE_REPORT.md`, `SECURITY_REPORT.md`, `THIRD_PARTY_LICENSES.md`.
- **Smart Replace workspace:** Single upload for **PDF, DOCX, and DOC** combining **Text Replace**, **Smart Dates** (`DD/MM/YYYY` auto-formatting + leap-year validation + calendar picker), and **Page Numbers** (PDF margin-band / native Word `PAGE`/`NUMPAGES` XML fields).
- **Unicode TXT/MD → PDF:** Non-Latin text (Hindi, Gujarati, etc.) routes through isolated LibreOffice/HarfBuzz rendering for properly shaped, searchable Unicode PDFs when LibreOffice is installed.
- **Deferred feature:** Experimental **Image OCR Edit** removed from the active release in Phase 3D.4 and preserved in Git commits `15bad28`, `888e1f9`, and `af0f3ac`. Standalone OCR Scanner, Extract Text Mode B, and Extract Images remain live.

## Quick Resume Instructions for Any Future Agent
1. Read `AGENTS.md`, `PROJECT_STATUS.md`, and `TASKS.md` (do not re-audit the whole repo blindly).
2. Confirm virtual environment exists at `backend/.venv` and `frontend/node_modules` is installed.
3. Run verification baseline:
   - `cd backend && .venv\Scripts\pytest.exe`
   - `cd frontend && npm run typecheck && npm run build`
4. Respect user decision: **Do NOT install Tesseract, LibreOffice, or Ghostscript without asking** (scheduled for Phase 3 prompt).
5. Check `TASKS.md` for the next unchecked item under the currently approved phase.
6. Update `PROJECT_STATUS.md`, `TASKS.md`, and this file at the end of every milestone before committing locally.

## User Decisions Locked In
- License: `AGPL-3.0-or-later` (subject to final dependency license audit; documented in `THIRD_PARTY_LICENSES.md`).
- Optional tools: Tesseract OCR, LibreOffice, Ghostscript left uninstalled until Phase 3 approval.
- `VITE_GITHUB_URL`: placeholder env variable until user creates the public GitHub repository.
- GitHub push: prohibited until explicit user approval.
- Scope: no direct visual PDF editor, no AI features, no accounts/DB/Redis, no fake processing.
