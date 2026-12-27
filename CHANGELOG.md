# Changelog

All notable changes to DocMorph will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-27 (Phase 1 — Foundation)

### Added
- Initialized local Git repository on `main` branch with `.gitignore`.
- Added `LICENSE` (`AGPL-3.0-or-later`), `THIRD_PARTY_LICENSES.md`, `.env.example`, and continuity documentation (`AGENTS.md`, `PROJECT_STATUS.md`, `TASKS.md`, `HANDOVER.md`).
- Added FastAPI backend foundation with configurable limits, runtime dependency detection, security helpers, temporary file manager, chunked upload manager skeleton, and in-memory async job manager.
- Added `/api/v1/health` and `/api/v1/capabilities` endpoints with Swagger UI docs.
- Added React + TypeScript + Vite + Tailwind CSS + Framer Motion + Lucide React + React Router frontend with dark/light themes, local Inter font, original SVG logo/favicon, responsive homepage, tool catalog with honest planned phase statuses, About, Privacy, and live backend status integration.
- Added backend `pytest` unit/integration tests and `ruff` configuration.
