# ExchangeLab Documentation

ExchangeLab is a local WebUI-first synthetic stock market simulation prototype. The current implementation includes a FastAPI backend, a React/Vite frontend, an in-process simulation runner, and local SQLite run storage under `data/runs/`.

The browser is the primary product surface. CLI scripts exist to start development servers, run tests, and benchmark the simulation, but users create, control, inspect, and revisit runs through the WebUI.

## Current Documentation

Read these docs in this order:

1. [Development](development.md) - install, run, test, and benchmark the project.
2. [Architecture](architecture.md) - current repository shape and runtime responsibilities.
3. [API](api.md) - REST and WebSocket contracts exposed by the backend.
4. [Simulation](simulation.md) - implemented market, sector, stock, event, and regime behavior.
5. [Storage](storage.md) - local run persistence format and limitations.
6. [WebUI](webui.md) - implemented browser workflows and screen behavior.
7. [Implementation Status](implementation_status.md) - what is implemented and what remains from the overall plan.
8. [Realistic Stock Market Simulation Plan](realistic_stock_market_simulation_plan.md) - long-term project plan and future feature vision.

## Implemented Vertical Slice

The current app supports:

- Creating simulation runs from the WebUI.
- Pausing, resuming, stopping, stepping, and changing speed for active runs.
- Streaming lightweight live snapshots over WebSocket.
- Persisting run metadata, market history, sector history, stock history, events, regimes, and summary metrics locally.
- Inspecting saved runs through REST-backed analysis views.
- Deterministic seeded simulation for repeatable engine behavior.
- Basic event generation and decayed event effects.
- Basic Markov regime switching at day boundaries.

## Current Boundaries

ExchangeLab remains a personal-scale prototype:

- One local backend process owns active runs.
- There is no auth, account system, worker queue, cloud deployment, or external market data integration.
- Time-series storage is local SQLite, not an external database service.
- Saved-run history reads still need fuller SQL pushdown and frontend storage-mode handling.
- The frontend has no automated test suite yet.
