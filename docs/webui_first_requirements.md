# WebUI-First Requirements

The WebUI is the main ExchangeLab entry point. Implementation should start from the workflows the browser must support, then build backend APIs and simulation internals to serve those workflows.

## Required User Workflows

### Create And Start A Run

The user can open the WebUI, choose or accept default simulation settings, and start a run.

Minimum controls:

- Run name.
- Random seed.
- Number of stocks.
- Number of simulated days.
- Starting regime.
- Simulation speed: `1x`, `10x`, `100x`, `max`.
- Event generation enabled or disabled.

Expected behavior:

- Starting a run creates backend run metadata.
- The run immediately appears in the run list.
- The WebUI navigates to the live run dashboard.
- The live dashboard connects to the run WebSocket.

### Pause, Resume, Stop, And Step

The live dashboard must expose run controls:

- Pause a running simulation.
- Resume a paused simulation.
- Stop a running or paused simulation.
- Change speed while running.
- Step one simulated minute while paused.

Expected behavior:

- Pausing freezes simulated time and status changes to `paused`.
- Resuming continues from the same simulated timestamp.
- Stopping marks the run as `stopped`, finalizes stored data, and keeps the run inspectable.
- Completion marks the run as `completed`.
- The UI should disable invalid actions, such as resuming a completed run.

### Inspect Live State

The live dashboard should make the currently active run understandable at a glance:

- Current simulated timestamp.
- Run status and speed.
- Market index chart.
- Sector index chart.
- Selected stock watchlist chart.
- Current regime.
- Latest events.
- Top gainers and losers.
- Volume and volatility summary.

The WebUI should prefer clear default views over dense configuration. Advanced panels can come later.

Live spectating is transient. It should use the live WebSocket snapshot stream and a bounded in-memory chart buffer. It should not be treated as the source of truth for future analysis.

### Inspect Saved Past Runs

Every completed or stopped run should be saved locally and remain available for future inspection after the live session ends, after the browser reloads, and after backend restart if local storage is still present.

The user can return to any saved run and inspect:

- Summary metrics.
- Market timeline.
- Sector performance.
- Stock detail history.
- Event list.
- Regime timeline.
- Original run configuration.

Saved-run analysis is separate from live simulation spectating. These views should use persisted run history through historical REST endpoints or static file-backed APIs, not the live snapshot stream or live chart buffers.

## Backend API Contract

Use REST for commands, saved-run listing, and historical reads. Use WebSocket only for live snapshots and live status notifications.

### Run Lifecycle Endpoints

```text
POST /api/runs
POST /api/runs/{run_id}/pause
POST /api/runs/{run_id}/resume
POST /api/runs/{run_id}/stop
POST /api/runs/{run_id}/step
PATCH /api/runs/{run_id}/speed
GET  /api/runs
GET  /api/runs/{run_id}
```

Use `POST /api/runs` rather than `POST /api/runs/start`; creating a run starts it unless the request explicitly asks for an initially paused run.

### Historical Inspection Endpoints

```text
GET /api/runs/{run_id}/summary
GET /api/runs/{run_id}/market-history
GET /api/runs/{run_id}/sector-history
GET /api/runs/{run_id}/stocks
GET /api/runs/{run_id}/stocks/{symbol}/history
GET /api/runs/{run_id}/events
GET /api/runs/{run_id}/regimes
```

These endpoints must read from persisted run data for terminal runs. They should not depend on an active simulation task or an active WebSocket connection.

Each history endpoint should support optional query parameters for range and aggregation:

```text
from
to
interval=minute|5m|hour|day
limit
```

### Live WebSocket

```text
WS /ws/runs/{run_id}/live
```

The WebSocket should send:

- Snapshot messages.
- Event notifications.
- Status changes.
- Completion or stop notification.
- Error messages when the run cannot be streamed.

## Run Status Model

Use a small explicit status enum:

```text
created
running
paused
stopping
stopped
completed
failed
```

Rules:

- `created` should be brief unless initially paused runs are supported.
- `running` advances simulated time.
- `paused` keeps the run live but does not advance simulated time.
- `stopping` is a transitional state while finalizing storage.
- `stopped`, `completed`, and `failed` are terminal.

## Live Snapshot Shape

Keep live messages small and stable:

```json
{
  "type": "market_snapshot",
  "run_id": "run_20260427_001",
  "status": "running",
  "speed": "100x",
  "sim_time": "2035-01-04T10:45:00",
  "minute_index": 75,
  "day_index": 3,
  "regime": "normal",
  "market": {
    "index": 102.4,
    "return_day": 0.006,
    "return_total": 0.024,
    "volatility": 0.18,
    "volume": 125000000
  },
  "sectors": [
    {
      "name": "Technology",
      "index": 104.8,
      "return_day": 0.011,
      "volatility": 0.24,
      "volume": 34000000
    }
  ],
  "watchlist": [
    {
      "symbol": "SYN001",
      "price": 84.12,
      "return_day": 0.042,
      "volume": 1203000
    }
  ],
  "top_gainers": [],
  "top_losers": [],
  "recent_events": []
}
```

Do not stream full per-minute history in this payload. The backend stores full history for saved-run inspection, and the UI fetches that history separately when needed.

## Frontend State Guidance

Recommended state slices:

- Run list state.
- Current run metadata.
- Live snapshot buffer.
- User-selected watchlist.
- Chart viewport and aggregation preferences.
- Saved-run historical query cache.

The live dashboard should keep only the latest useful snapshots in memory. If snapshots arrive faster than the chart can render, skip stale snapshots and render the newest one.

Saved-run analysis state should be separate from live state. Opening a saved run should not require reconnecting to the live WebSocket or replaying live snapshots.

## Acceptance Criteria

- A user can run the complete lifecycle from the WebUI without directly invoking a Python script.
- The WebUI can start a run, pause it, resume it, change speed, step while paused, stop it, and inspect the saved result later.
- A run remains deterministic when restarted with the same seed and config.
- The live WebSocket stream remains lightweight and does not include full history.
- Saved-run analysis uses persisted history rather than relying on in-memory live chart data or the live WebSocket stream.
