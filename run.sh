#!/usr/bin/env bash
# One-command local run without Docker: builds the frontend and starts the app on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Add your FRED_API_KEY to .env and run this again."
  exit 1
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt

(cd frontend && npm ci --silent && npm run build)

echo "Dashboard running at http://localhost:8000"
exec .venv/bin/uvicorn main:app --host 127.0.0.1 --port "${PORT:-8000}"
