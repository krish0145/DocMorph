# Contributing to DocMorph

Thank you for helping improve **DocMorph**! Please read `AGENTS.md` and `LICENSE` (`AGPL-3.0-or-later`) before submitting changes.

## Local Development Setup
See [`docs/INSTALLATION.md`](docs/INSTALLATION.md) or run `setup.bat` (Windows) / `./setup.sh` (Linux/macOS).

## Branch & Commit Guidelines
1. Fork https://github.com/krish0145/DocMorph and create a feature branch from `main`.
2. Keep changes focused and minimal — avoid unrelated formatting churn.
3. Use synthetic test documents only. **Never commit personal documents, `.env` files, uploads, or outputs.**
4. Write meaningful Conventional Commit messages (e.g., `fix(ocr): ...`, `docs: ...`).

## Checks Before Opening a Pull Request
### Backend
```bash
cd backend
pip install -r requirements-dev.txt
.venv/Scripts/ruff.exe check app tests   # or .venv/bin/ruff
.venv/Scripts/pytest.exe                 # or .venv/bin/pytest
```
### Frontend
```bash
cd frontend
npm run typecheck
npm run build
```

## Non-Negotiable Project Rules
- Local-first processing only — no paid APIs, no tracking, no external cloud uploads.
- Zero `shell=True` subprocesses; validate all uploaded files as untrusted input.
- Do not log document contents, extracted text, names, roll numbers, or passwords.
- Every new dependency must be compatible with `AGPL-3.0-or-later` and documented in `THIRD_PARTY_LICENSES.md`.
- Do not claim features work until tested with real backend logic and automated tests.

## Reporting Bugs & Suggesting Features
Use the GitHub issue templates under `.github/ISSUE_TEMPLATE/`. For security vulnerabilities, follow [`SECURITY.md`](SECURITY.md) instead of opening a public issue.
