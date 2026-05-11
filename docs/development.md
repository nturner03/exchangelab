# Development

## Requirements

- Python 3.13 or newer.
- `uv` for backend dependency management.
- Node.js and npm for the WebUI.

On WSL or other Debian/Ubuntu Python installs, `pip install uv` may fail outside a virtual environment because the system Python is externally managed. Prefer a standalone `uv` install or `pipx install uv`. If `uv` is only installed inside this project's `.venv`, `./scripts/run-backend.sh` will ignore that copy and bootstrap a private tool copy into `.uv-bootstrap/` so `uv sync` can safely recreate `.venv`.

## Install Backend Dependencies

```bash
uv sync
```

Backend dependencies are declared in `pyproject.toml`. The backend package is loaded from `backend/`.

Do not install `uv` into the project `.venv` as the only available `uv` executable. `uv sync` owns and may recreate `.venv`, so the backend script needs `uv` to live outside that environment.

## Run The Backend

Preferred script:

```bash
./scripts/run-backend.sh
```

The script defaults to:

- Host: `127.0.0.1`
- Port: `8101`
- Reload: enabled
- Dependency sync: enabled

Useful overrides:

```bash
BACKEND_PORT=8000 ./scripts/run-backend.sh
BACKEND_HOST=0.0.0.0 RELOAD=0 ./scripts/run-backend.sh
SYNC_DEPS=0 ./scripts/run-backend.sh
```

Equivalent direct command:

```bash
uv run uvicorn exchangelab.main:app --reload --app-dir backend --host 127.0.0.1 --port 8101
```

## Run The WebUI

Preferred script:

```bash
./scripts/run-frontend.sh
```

The script starts Vite from `frontend/` and sets `VITE_BACKEND_TARGET` to `http://127.0.0.1:${BACKEND_PORT}`. By default, both scripts use backend port `8101`.

Useful overrides:

```bash
FRONTEND_PORT=5174 ./scripts/run-frontend.sh
BACKEND_PORT=8000 ./scripts/run-frontend.sh
VITE_BACKEND_TARGET=http://127.0.0.1:9000 ./scripts/run-frontend.sh
NPM_INSTALL=1 ./scripts/run-frontend.sh
```

## Run Tests

```bash
uv run pytest
```

If pytest crashes in WSL while cleaning up temporary capture files, run it with Linux temp paths:

```bash
TMPDIR=/tmp TMP=/tmp TEMP=/tmp uv run pytest
```

The current automated test suite is backend-only and lives in `backend/tests/`. It covers simulation determinism, event and regime behavior, run lifecycle behavior, and SQLite persistence.

## Build The WebUI

```bash
cd frontend
npm run build
```

The Vite development server proxies `/api` and `/ws` to the configured backend target.

## Benchmark The Simulation

```bash
uv run python scripts/benchmark_simulation.py
```

The benchmark compares engine-only throughput against engine plus persisted storage for several stock-count and day-count combinations.
