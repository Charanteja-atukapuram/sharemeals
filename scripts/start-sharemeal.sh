#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

if [[ ! -d "$BACKEND/.venv" ]]; then python3 -m venv "$BACKEND/.venv"; fi
"$BACKEND/.venv/bin/python" -m pip install --upgrade pip
"$BACKEND/.venv/bin/python" -m pip install -r "$BACKEND/requirements.txt"
(cd "$FRONTEND" && npm install)

if command -v gnome-terminal >/dev/null 2>&1; then
  gnome-terminal -- bash -lc "cd '$BACKEND' && .venv/bin/uvicorn app.main:app --reload --port 8000; exec bash" \
    --tab -- bash -lc "cd '$FRONTEND' && npm run dev -- --host 127.0.0.1; exec bash"
elif command -v osascript >/dev/null 2>&1; then
  osascript -e "tell application \"Terminal\" to do script \"cd '$BACKEND' && .venv/bin/uvicorn app.main:app --reload --port 8000\"" \
    -e "tell application \"Terminal\" to do script \"cd '$FRONTEND' && npm run dev -- --host 127.0.0.1\""
else
  echo "Open two terminals and run:" 
  echo "cd '$BACKEND' && .venv/bin/uvicorn app.main:app --reload --port 8000"
  echo "cd '$FRONTEND' && npm run dev -- --host 127.0.0.1"
  exit 0
fi
