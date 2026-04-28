# Development

## Requirements

- Python 3.13 or newer.
- `uv` for backend dependency management.
- Node.js and npm for the WebUI.

## Install Backend Dependencies

```bash
uv sync
```

Backend dependencies are declared in `pyproject.toml`. The backend package is loaded from `backend/`.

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

The current automated test suite is backend-only and lives in `backend/tests/`. It covers simulation determinism, event and regime behavior, run lifecycle behavior, and JSONL persistence.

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

The benchmark compares engine-only throughput against engine plus JSONL persistence for several stock-count and day-count combinations.
