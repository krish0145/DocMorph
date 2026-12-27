#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "============================================================"
echo "  DocMorph - Smart Document Toolkit (Linux/macOS Setup)"
echo "============================================================"

# 1. Check Python 3.11+
if command -v python3 >/dev/null 2>&1; then
  PY_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PY_BIN="python"
else
  echo "[ERROR] Python 3.11+ not found. Please install Python 3.11 or newer."
  exit 1
fi

"$PY_BIN" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" || {
  echo "[ERROR] Python 3.11+ is required. Found: $("$PY_BIN" --version)"
  exit 1
}
echo "[OK] $("$PY_BIN" --version)"

# 2. Check Node.js 18+
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "[ERROR] Node.js 18+ and npm are required. Install from https://nodejs.org/"
  exit 1
fi
node -e "process.exit(parseInt(process.versions.node.split('.')[0], 10) >= 18 ? 0 : 1)" || {
  echo "[ERROR] Node.js 18+ is required. Found: $(node --version)"
  exit 1
}
echo "[OK] Node.js $(node --version)"

# 3. Backend virtualenv & deps
echo ""
echo "[1/2] Setting up backend virtual environment..."
if [ ! -x "$ROOT/backend/.venv/bin/python" ]; then
  "$PY_BIN" -m venv "$ROOT/backend/.venv"
fi
"$ROOT/backend/.venv/bin/python" -m pip install --upgrade pip >/dev/null
"$ROOT/backend/.venv/bin/python" -m pip install -r "$ROOT/backend/requirements.txt"
echo "[OK] Backend dependencies installed."

# 4. Frontend deps via lockfile
echo ""
echo "[2/2] Installing frontend dependencies (npm ci)..."
(
  cd "$ROOT/frontend"
  if [ -f package-lock.json ]; then
    npm ci
  else
    npm install
  fi
)
echo "[OK] Frontend dependencies installed."

# 5. Optional dependency checks
echo ""
echo "Checking optional external tools..."
if command -v soffice >/dev/null 2>&1 || command -v libreoffice >/dev/null 2>&1; then
  echo "[OK] LibreOffice detected."
else
  echo "[INFO] LibreOffice not found (optional). Install via apt/brew for Word preview & .doc conversion."
fi

if command -v tesseract >/dev/null 2>&1; then
  echo "[OK] Tesseract OCR detected."
  tesseract --list-langs 2>/dev/null | sed 's/^/       /' || true
else
  echo "[INFO] Tesseract OCR not found (optional). Install via apt/brew for OCR Scanner & Mode B."
fi

echo ""
echo "Setup complete! Run ./start.sh to launch DocMorph."
