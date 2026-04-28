# ExchangeLab

ExchangeLab is a local, personal-scale synthetic stock market simulation prototype.

## Development

Run the backend:

```bash
./scripts/run-backend.sh
```

Run the WebUI:

```bash
./scripts/run-frontend.sh
```

When started with the scripts above, the frontend dev server proxies `/api` and `/ws` to the backend on port `8101` by default. Direct `npm run dev` uses the Vite config default of `8000` unless `VITE_BACKEND_TARGET` is set.

Useful overrides:

```bash
BACKEND_PORT=8001 ./scripts/run-backend.sh
BACKEND_PORT=8001 ./scripts/run-frontend.sh
FRONTEND_PORT=5174 ./scripts/run-frontend.sh
```

Install backend dependencies:

```bash
uv sync
```

Run the backend:

```bash
uv run uvicorn exchangelab.main:app --reload --app-dir backend
```

Run backend tests:

```bash
uv run pytest
```

Run the WebUI:

```bash
cd frontend
npm install
npm run dev
```

If you need a custom backend target, start Vite with `VITE_BACKEND_TARGET=http://127.0.0.1:<port> ./scripts/run-frontend.sh`.
