#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ ! -x "$ROOT/backend/.venv/bin/uvicorn" ]; then
  echo "[ERROR] Backend environment not found. Run ./setup.sh first."
  exit 1
fi
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "[ERROR] Frontend dependencies not found. Run ./setup.sh first."
  exit 1
fi

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo ""
  echo "Stopping DocMorph..."
  [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

port_in_use() {
  python3 -c "import socket,sys; s=socket.socket(); rc=s.connect_ex(('127.0.0.1',int(sys.argv[1]))); s.close(); sys.exit(0 if rc==0 else 1)" "$1" 2>/dev/null
}

if port_in_use 8000; then
  echo "[WARN] Port 8000 already in use; not starting duplicate backend."
else
  (cd "$ROOT/backend" && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) &
  BACKEND_PID=$!
fi

if port_in_use 5173; then
  echo "[WARN] Port 5173 already in use; not starting duplicate frontend."
else
  (cd "$ROOT/frontend" && exec npm run dev) &
  FRONTEND_PID=$!
fi

echo "============================================================"
echo "  DocMorph Local URLs"
echo "  Frontend : http://127.0.0.1:5173/"
echo "  Backend  : http://127.0.0.1:8000/"
echo "  API Docs : http://127.0.0.1:8000/docs"
echo "  Press Ctrl+C to stop gracefully."
echo "============================================================"

wait
