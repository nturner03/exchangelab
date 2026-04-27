# ExchangeLab Implementation Handoff

This is the concrete build handoff for the next Codex agent. Read this before the broader [Realistic Stock Market Simulation Plan](realistic_stock_market_simulation_plan.md).

## Product Direction

Build ExchangeLab as a local, personal-scale stock market simulation prototype. The WebUI is the main product entry point: users start, pause, resume, stop, step, inspect, and revisit simulations through the browser.

The first implementation should be a vertical slice, not a fully realistic market. Prefer a simple working system with clean seams over a large unfinished model.

## MVP Outcome

The MVP is complete when:

- A local dev command starts the backend and WebUI.
- The WebUI shows a run list and a live dashboard.
- The user can create a simulation run from the WebUI.
- The user can pause, resume, stop, step, and change speed from the WebUI.
- The backend streams lightweight live snapshots over WebSocket.
- The backend persists completed and stopped runs for future inspection.
- The WebUI can open a saved past run and show summary, market timeline, sector timeline, stock detail, events, and regimes without using the live stream.
- Tests cover simulation invariants and run lifecycle behavior.

## Recommended Repository Shape

Use this layout unless there is a strong reason to simplify further:

```text
backend/
  exchangelab/
    __init__.py
    main.py
    config.py
    api/
      routes.py
      schemas.py
      websocket.py
    runs/
      manager.py
      models.py
      store.py
    simulation/
      clock.py
      engine.py
      events.py
      factors.py
      market.py
      models.py
      history.py
      snapshots.py
    analytics/
      metrics.py
  tests/
frontend/
  src/
    App.tsx
    api/
    charts/
    components/
    pages/
    state/
  package.json
docs/
pyproject.toml
README.md
```

Keep trading agents, order books, and reinforcement learning out of the initial source tree unless implemented as stubs required by tests. The broader plan can mention them as future extensions.

## Backend Responsibilities

### RunManager

`RunManager` owns run lifecycle and shields the API from engine internals.

Responsibilities:

- Create run IDs.
- Validate run configuration.
- Start simulation tasks.
- Pause, resume, step, stop, and change speed.
- Track status transitions.
- Expose current snapshot.
- Finalize completed or stopped runs.
- Load saved run metadata for the run list.

For MVP, one in-process manager is enough. Do not add a queue or worker service.

### Simulation Engine

The simulation engine should be deterministic for a given config and seed.

Minimum model:

- Trading clock with 390 simulated minutes per day.
- Synthetic stocks assigned to sectors.
- Market factor return.
- Sector factor returns.
- Stock returns using market beta, sector beta, drift, volatility, idiosyncratic noise, and event impact.
- Log returns internally.
- Minute-level price and volume history.
- Simple regimes with configurable drift and volatility multipliers.
- Simple events with target, magnitude, duration, and decay.

Start with a loop that can advance one minute at a time:

```python
snapshot = engine.step()
```

The run task can call `step()` according to status and speed. This makes pause, manual step, tests, and deterministic replay easier.

### Storage

Use local storage only.

Saved runs are a durable inspection surface, not a replay of live spectating state. Terminal runs should remain inspectable after the WebUI is closed or the backend restarts, assuming the local `data/` directory still exists.

Recommended MVP path:

```text
data/runs/{run_id}/metadata.json
data/runs/{run_id}/market.jsonl
data/runs/{run_id}/sectors.jsonl
data/runs/{run_id}/stocks.jsonl
data/runs/{run_id}/events.jsonl
data/runs/{run_id}/regimes.jsonl
data/runs/{run_id}/summary.json
```

SQLite and Parquet are good next steps, but JSONL is acceptable for the first vertical slice if it reduces setup complexity. If Parquet is introduced, keep it behind a `RunStore` interface so the WebUI and API contracts do not change.

### API

Implement the endpoints listed in [WebUI-First Requirements](webui_first_requirements.md). Return typed schemas from the start, even if the model is simple.

Minimum useful schemas:

- `RunConfig`
- `RunMetadata`
- `RunStatus`
- `MarketSnapshot`
- `RunSummary`
- `MarketHistoryPoint`
- `SectorHistoryPoint`
- `StockHistoryPoint`
- `SimulationEvent`
- `RegimeSegment`

### WebSocket Publishing

Do not block simulation on WebSocket clients.

The WebSocket path is only for live spectating. Historical inspection of saved runs should use the run store through REST endpoints.

Recommended MVP flow:

```text
engine.step()
  -> append history
  -> update latest snapshot

websocket loop
  -> read latest snapshot
  -> send at 10 to 20 Hz
```

If a client is slow, it should receive the newest snapshot rather than every missed snapshot.

## Frontend Responsibilities

### Pages

Start with these pages:

- `RunsPage`: list recent runs and create a new run.
- `LiveRunPage`: control and inspect a running or paused run.
- `RunAnalysisPage`: inspect saved completed, stopped, or failed runs from persisted history.

### LiveRunPage Required Panels

- Status and controls bar.
- Market index chart.
- Sector performance chart.
- Watchlist chart.
- Top gainers and losers.
- Event feed.
- Regime indicator.

The first version can be visually simple. It should still feel like a live control room, not a static report.

### RunAnalysisPage Required Panels

- Summary metrics.
- Full market timeline.
- Sector comparison.
- Stock selector and stock detail timeline.
- Event table.
- Regime timeline.

### Charting Guidance

Choose a charting library that supports efficient incremental updates. Keep the first implementation modest:

- Render 10 to 20 live updates per second.
- Keep a bounded live point window.
- Fetch historical ranges on demand for saved-run analysis views.
- Downsample long windows before rendering.

## Suggested Build Order

1. Create backend package, config, schemas, and deterministic simulation engine with `step()`.
2. Add run manager with lifecycle controls and in-memory latest snapshot.
3. Add local file run store.
4. Add REST lifecycle endpoints and saved-run history endpoints.
5. Add WebSocket live stream.
6. Create frontend app shell, run list, and create-run form.
7. Build live dashboard controls and charts against real backend endpoints.
8. Build saved-run analysis views.
9. Add focused tests.

## Tests To Add First

Backend tests:

- A seeded engine produces repeatable first N snapshots.
- Prices remain positive.
- History length equals simulated minutes stepped.
- Pause prevents time advancement.
- Resume continues time advancement.
- Step advances exactly one minute while paused.
- Stop moves the run to a terminal state, persists history, and writes summary.
- Snapshot payload excludes full history.

Frontend tests can start lighter:

- Run controls render the correct enabled and disabled states for each status.
- Live page applies incoming snapshot updates.
- Analysis page requests saved history from REST endpoints, not the live WebSocket.

## Decisions For The Implementing Agent

Make these choices explicitly in the first implementation PR or commit message:

- Backend dependency manager and commands.
- Frontend package manager.
- Charting library.
- JSONL vs Parquet for initial history.
- Whether dev startup uses one command or separate backend/frontend commands.

Prefer the option that gets the WebUI-first vertical slice working with the fewest moving parts.

## Common Pitfalls To Avoid

- Building a rich simulation engine before browser controls exist.
- Treating CLI scripts as the main workflow.
- Streaming every simulated minute to the frontend at high speed.
- Treating the live chart buffer as the saved-run history store.
- Adding enterprise infrastructure before measuring prototype limits.
- Designing future trading agents into the MVP code path.
- Letting saved-run analysis depend on transient live chart state.
