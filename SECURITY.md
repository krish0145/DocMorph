# Security Policy — DocMorph

## Supported Versions
| Version | Supported |
| :--- | :--- |
| `1.0.0-draft` / `main` | Yes |

## Reporting a Vulnerability
Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report suspected vulnerabilities privately via **GitHub Private Vulnerability Reporting** on https://github.com/krish0145/DocMorph/security/advisories (once enabled) with:
- Clear reproduction steps using synthetic/non-sensitive test files only.
- Affected endpoint, tool, or dependency version.
- Potential impact and any suggested mitigation.

## Security Design Summary
- Localhost-only default binding (`127.0.0.1:8000` / `127.0.0.1:5173`).
- `TrustedHostMiddleware` + strict CORS allowlist + HTTP security headers (`nosniff`, `SAMEORIGIN`, `no-referrer`, `Permissions-Policy`).
- Strict extension allowlist, magic-byte validation, DOCX ZIP-bomb/traversal/macro rejection, and Pillow decompression-bomb limit.
- `100% shell=False` subprocess execution with isolated LibreOffice profiles and timeouts.
- Session-isolated documents/jobs (`HttpOnly`, `SameSite=Lax`, constant-time ownership checks).
- No telemetry, no external APIs, and no document content in logs.

## Current Known Advisory Disclosure
As of Phase 5.1 (`2026-12-27`):
- `npm audit`: `0` known vulnerabilities (`react-router-dom@7.18.8`).
- `pip-audit`: `1` unpatched upstream advisory (`pillow 13.0.0`, `CVE-2026-137940`, no fix version yet). Applies strictly to `PIL.ImageMath` integer divide/modulo on crafted signed 32-bit TIFFs; DocMorph never imports or uses `PIL.ImageMath`.
- Temporary files are removed via standard OS deletion (`shutil.rmtree`), not forensic zero-overwrite erasure.

No software is guaranteed vulnerability-free. Please review [`SECURITY_REPORT.md`](SECURITY_REPORT.md) for the full audit record.
