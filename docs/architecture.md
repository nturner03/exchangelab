# Architecture

## Repository Shape

```text
backend/
  exchangelab/
    main.py
    config.py
    api/
      routes.py
      schemas.py
      websocket.py
    analytics/
      metrics.py
    runs/
      manager.py
      store.py
    simulation/
      clock.py
      engine.py
      events.py
      models.py
      regimes.py
  tests/
frontend/
  src/
    api/
    charts/
    components/
    pages/
    App.tsx
scripts/
docs/
```

## Runtime Shape

```text
React WebUI
  -> REST commands and history reads
  -> WebSocket live snapshots

FastAPI backend
  -> RunManager
  -> SimulationEngine per active run
  -> RunStore writing local SQLite history
```

The app is intentionally local and in-process. There is no external database server, message broker, worker service, auth layer, or deployment configuration.

## Backend Responsibilities

`backend/exchangelab/main.py` creates the FastAPI app, installs permissive development CORS for the Vite origin, and includes REST and WebSocket routers.

`RunManager` in `backend/exchangelab/runs/manager.py` owns:

- Run ID creation.
- Active run bookkeeping.
- Status transitions.
- Pause, resume, stop, step, and speed changes.
- Background stepping tasks for running simulations.
- Latest snapshot access for WebSocket streaming.
- Finalization of completed or stopped runs.

`RunStore` in `backend/exchangelab/runs/store.py` owns local persistence under `data/runs/`.

`SimulationEngine` in `backend/exchangelab/simulation/engine.py` owns deterministic minute stepping and snapshot construction.

## Frontend Responsibilities

The WebUI is a React/Vite app with hash-based local navigation:

- `RunsPage` lists runs and creates new runs.
- `LiveRunPage` controls active runs and consumes the live WebSocket stream.
- `RunAnalysisPage` reads saved run data over REST.

Charts use Recharts through `LinePanel`. Icons use `lucide-react`.

## Status Model

The backend and frontend share these statuses:

```text
created
running
paused
stopping
stopped
completed
failed
```

Terminal statuses are `stopped`, `completed`, and `failed`.

## Speed Model

Supported speed values:

```text
1x
10x
100x
max
```

The current speed implementation controls backend loop delay and number of simulation steps per loop tick. It is a prototype pacing model, not wall-clock-accurate realtime simulation.
