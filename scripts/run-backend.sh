#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-8101}"
RELOAD="${RELOAD:-1}"
PROJECT_VENV="$ROOT_DIR/.venv"
UV_BOOTSTRAP_DIR="${UV_BOOTSTRAP_DIR:-$ROOT_DIR/.uv-bootstrap}"

is_project_venv_uv() {
  local uv_path="$1"
  if [[ "$uv_path" != /* ]]; then
    uv_path="$PWD/$uv_path"
  fi
  if command -v realpath >/dev/null 2>&1; then
    uv_path="$(realpath -m "$uv_path")"
  fi

  case "$uv_path" in
    "$PROJECT_VENV"/bin/uv | "$PROJECT_VENV"/Scripts/uv | "$PROJECT_VENV"/Scripts/uv.exe)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

resolve_uv() {
  local candidate=""

  if [[ -n "${UV:-}" ]]; then
    candidate="$UV"
    if is_project_venv_uv "$candidate"; then
      echo "Ignoring UV=$candidate because uv sync recreates $PROJECT_VENV." >&2
    elif [[ -x "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    else
      echo "UV is set to '$candidate', but it is not executable." >&2
      exit 1
    fi
  fi

  candidate="$(command -v uv || true)"
  if [[ -n "$candidate" ]]; then
    if is_project_venv_uv "$candidate"; then
      echo "Ignoring $candidate because uv sync recreates $PROJECT_VENV." >&2
    else
      printf '%s\n' "$candidate"
      return 0
    fi
  fi

  candidate="$UV_BOOTSTRAP_DIR/bin/uv"
  if [[ ! -x "$candidate" ]]; then
    echo "Bootstrapping uv into $UV_BOOTSTRAP_DIR..." >&2
    python3 -m venv "$UV_BOOTSTRAP_DIR" >&2
    "$UV_BOOTSTRAP_DIR/bin/python" -m pip install --upgrade uv >&2
  fi

  printf '%s\n' "$candidate"
}

cd "$ROOT_DIR"

UV_BIN="$(resolve_uv)"

if [[ "${SYNC_DEPS:-1}" == "1" ]]; then
  "$UV_BIN" sync
fi

reload_args=()
if [[ "$RELOAD" == "1" ]]; then
  reload_args=(--reload)
fi

exec "$UV_BIN" run uvicorn exchangelab.main:app \
  --app-dir backend \
  --host "$BACKEND_HOST" \
  --port "$BACKEND_PORT" \
  "${reload_args[@]}"
