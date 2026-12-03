#!/usr/bin/env bash
# Desarrollo local sin Docker: API (SQLite, hilos, auth simulada) + Vite. Datos sinteticos.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PIANOFLOW_ENV=development
export PIANOFLOW_DEV_AUTH=true
export PIANOFLOW_JOB_BACKEND=thread
export DATABASE_URL="${DATABASE_URL:-sqlite:///$ROOT/data/pianoflow-dev.db}"
export PIANOFLOW_STORAGE_DIR="${PIANOFLOW_STORAGE_DIR:-$ROOT/data/storage}"
export PIANOFLOW_RECIPES_DIR="${PIANOFLOW_RECIPES_DIR:-$ROOT/recipes/examples}"
mkdir -p "$ROOT/data/storage"
(cd "$ROOT/backend" && uv sync --frozen)
[ -d "$ROOT/frontend/node_modules" ] || (cd "$ROOT/frontend" && npm ci)
cd "$ROOT/backend"
# TODO(backend): si no hay alembic.ini aun, la API debe crear el esquema al iniciar en SQLite.
[ -f alembic.ini ] && uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 &
API=$!
trap 'kill $API 2>/dev/null || true' EXIT INT TERM
cd "$ROOT/frontend"
VITE_DEV_USER="${VITE_DEV_USER:-op_demo}" npm run dev
