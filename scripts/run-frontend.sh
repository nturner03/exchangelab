#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_HOST="${FRONTEND_HOST:-0.0.0.0}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
BACKEND_PORT="${BACKEND_PORT:-8101}"
VITE_BACKEND_TARGET="${VITE_BACKEND_TARGET:-http://127.0.0.1:${BACKEND_PORT}}"

cd "$ROOT_DIR/frontend"

if [[ ! -d node_modules || "${NPM_INSTALL:-0}" == "1" ]]; then
  npm install
fi

export VITE_BACKEND_TARGET

exec npm run dev -- --host "$FRONTEND_HOST" --port "$FRONTEND_PORT"
