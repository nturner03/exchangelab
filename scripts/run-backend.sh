#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-8101}"
RELOAD="${RELOAD:-1}"

cd "$ROOT_DIR"

if [[ "${SYNC_DEPS:-1}" == "1" ]]; then
  uv sync
fi

reload_args=()
if [[ "$RELOAD" == "1" ]]; then
  reload_args=(--reload)
fi

exec uv run uvicorn exchangelab.main:app \
  --app-dir backend \
  --host "$BACKEND_HOST" \
  --port "$BACKEND_PORT" \
  "${reload_args[@]}"
