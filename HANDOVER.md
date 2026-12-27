# HANDOVER.md — DocMorph Agent Resume Guide

_Last updated: 2026-12-27_

## Current State
- **Phase:** Phase 3C — Remaining 5 Advanced Tools & OCR Mode B (**Complete & Verified — ALL 12/12 TOOLS LIVE**; paused awaiting user approval for Phase 3D)
- **Branch:** `main` (local only; no GitHub remote configured yet)
- **Dev servers:** Backend `http://127.0.0.1:8000` (Swagger `/docs`), Frontend `http://127.0.0.1:5173`
- **Last verified commit:** Phase 3C milestone commit (see `git log -1`)
- **Dependencies ready:** LibreOffice `26.8.4.1`, Tesseract `5.4.0.20240606` (`eng`, `guj`, `hin`, `osd`, `pdf.ttf`, `configs`, `tessconfigs` in `%LOCALAPPDATA%\DocMorph\tessdata`), `pdf2docx 0.5.13`, `opencv-python-headless 5.1.0.95`. Ghostscript excluded.
- **Live tools (12/12):** Smart Replace, Extract Text (A/B/C), OCR Scanner, Remove Pages, Merge Documents, Split Documents, Convert Files, Compress Documents, Organize Documents, Extract Images, Add Watermark, Live Document Preview.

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
