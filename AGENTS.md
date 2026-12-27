# AGENTS.md — DocMorph Continuity & Engineering Rules

> Read this file first before making any changes to DocMorph.

## Project Summary
- **Name:** DocMorph (`Transform. Simplify. Empower.`)
- **Goal:** Free, local-first, privacy-focused, open-source document-processing web app (₹0 budget, no accounts, no DB/Redis, no paid APIs).
- **License:** `AGPL-3.0-or-later` (required for PyMuPDF compatibility; see `THIRD_PARTY_LICENSES.md`).
- **Scope:** 12 defined tools (NO direct visual PDF editor, NO AI/LLM features, NO fake/mocked tool processing).

## Non-Negotiable Rules
1. Never claim a feature works until implemented and verified with real backend logic + tests.
2. Never use fake processing results, simulated progress percentages, or non-functional buttons.
3. Never commit `.env` files, secrets, uploads, outputs, temp files, `.venv`, or `node_modules`.
4. Never push to GitHub or install global system software (`Tesseract`, `LibreOffice`, `Ghostscript`) without explicit user approval.
5. Never log document contents, extracted text, names, roll numbers, or passwords.
6. Never use `shell=True` for subprocesses or expose absolute server paths/stack traces to clients.
7. Maintain `AGENTS.md`, `PROJECT_STATUS.md`, `TASKS.md`, and `HANDOVER.md` after every milestone.
8. Create meaningful local Git commits on `main` after each tested milestone.
9. Stop after each phase and wait for user approval before proceeding to the next phase.

## Architecture & Directory Map
- `backend/` — FastAPI + Python 3.12 (`backend/.venv`)
  - `app/main.py` — FastAPI app factory, CORS, exception handlers, lifespan cleanup
  - `app/config.py` — Centralized configurable limits & settings (`DOCMORPH_*` env vars)
  - `app/api/routes/` — Versioned REST routes under `/api/v1/*`
  - `app/core/` — `exceptions.py`, `security.py`, `file_manager.py`, `upload_manager.py`, `job_manager.py`
  - `app/services/` — Document-processing engines (Phases 2 & 3)
  - `app/schemas/` — Pydantic v2 request/response models
  - `app/utils/` — Runtime dependency detection (`dependencies.py`)
  - `tests/` — `pytest` test suite
- `frontend/` — React + TypeScript + Vite + Tailwind CSS + Framer Motion + Lucide React + React Router
  - `src/components/` — `common/`, `layout/`, `branding/`, `home/`
  - `src/pages/` — Route-level lazy-loaded pages (`Home`, `ToolStatusPage`, `About`, `Privacy`)
  - `src/data/tools.ts` — Single source of truth for the 12 tool definitions & phase statuses
  - `src/services/api.ts` — Typed REST client reading `VITE_API_BASE_URL`
  - `src/hooks/` — Theme & capability hooks
  - `src/styles/` — CSS tokens for dark (`#080B14`) & light themes

## Local Development Commands (Windows PowerShell)
- **Backend venv:** `backend\.venv\Scripts\python.exe`
- **Backend server:** `backend\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000` (cwd: `backend/`)
- **Backend tests:** `backend\.venv\Scripts\pytest.exe` (cwd: `backend/`)
- **Backend lint:** `backend\.venv\Scripts\ruff.exe check app tests` (cwd: `backend/`)
- **Frontend server:** `npm run dev` (cwd: `frontend/`, port `5173`, proxies `/api` to `http://127.0.0.1:8000`)
- **Frontend typecheck:** `npm run typecheck` (cwd: `frontend/`)
- **Frontend build:** `npm run build` (cwd: `frontend/`)

## Default Environment Notes
- OS: Windows 11, Python 3.12.10, Node v24.14.0, npm 11.9.0, Git 2.55.0.
- Optional binaries NOT currently installed: `Tesseract OCR`, `LibreOffice`, `Ghostscript` (ask user in Phase 3 before installing `Tesseract` and `LibreOffice`; keep `Ghostscript` optional).
- `VITE_GITHUB_URL` is a configurable placeholder until the user creates the GitHub repository.
