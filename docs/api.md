# API

The backend exposes REST endpoints under `/api` and a live WebSocket under `/ws`.

## Run Lifecycle

### `POST /api/runs`

Creates a run and starts it unless `start_paused` is true.

Request body:

```json
{
  "name": "Synthetic market run",
  "seed": 7,
  "stock_count": 40,
  "simulated_days": 5,
  "starting_regime": "normal",
  "speed": "10x",
  "events_enabled": true,
  "start_paused": false
}
```

Returns `RunMetadata`.

### `GET /api/runs`

Returns all known active and persisted runs, newest first.

### `GET /api/runs/{run_id}`

Returns metadata for an active or persisted run.

### `DELETE /api/runs/{run_id}`

Stops and removes an active or persisted run, then deletes its local run directory including SQLite files.

### `POST /api/runs/{run_id}/pause`

Pauses a running active run. Invalid statuses return `409`.

### `POST /api/runs/{run_id}/resume`

Resumes a paused active run. Invalid statuses return `409`.

### `POST /api/runs/{run_id}/stop`

Stops a running, paused, or created active run. The backend finalizes the run and writes a summary. Calling stop on an already terminal persisted run returns its metadata.

### `POST /api/runs/{run_id}/step`

Advances a paused active run by exactly one simulated minute and returns a `MarketSnapshot`.

### `PATCH /api/runs/{run_id}/speed`

Changes speed for a non-terminal active run.

Request body:

```json
{ "speed": "max" }
```

## Historical Reads

These endpoints read persisted files through `RunStore`. They do not require an active WebSocket connection.

### `GET /api/runs/{run_id}/summary`

Returns `RunSummary`. If `summary.json` does not exist yet, the backend derives the summary from persisted rows.

### `GET /api/runs/{run_id}/history-capabilities`

Returns storage mode, available market/sector/stock intervals, and replay support for the run.

### `GET /api/runs/{run_id}/market-history`

Returns market history rows.

Query parameters:

- `from`: ISO datetime lower bound.
- `to`: ISO datetime upper bound.
- `interval`: `minute`, `5m`, `hour`, or `day`.
- `limit`: maximum returned rows, capped at `5000`.

### `GET /api/runs/{run_id}/sector-history`

Returns sector history rows. Supports the same query parameters as market history, with `limit` capped at `10000`.

### `GET /api/runs/{run_id}/stocks`

Returns sorted stock symbols present in stored stock history.

### `GET /api/runs/{run_id}/stocks/{symbol}/history`

Returns history for one symbol. Supports the same range and interval parameters as market history, with `limit` capped at `5000`.

For Extreme Long Mode runs, stock `interval=minute` and `interval=5m` requests return `409` with a structured detail. Use `interval=hour` or `interval=day` for stock history.

### `GET /api/runs/{run_id}/events`

Returns persisted events.

Optional filters:

- `target_type`: `market`, `sector`, or `stock`.
- `target`: target name or symbol.
- `kind`: event kind.
- `sentiment`: `positive`, `negative`, or `neutral`.
- `from`: minimum `start_minute`.
- `to`: maximum `start_minute`.

### `GET /api/runs/{run_id}/regimes`

Returns normalized regime segments, deduplicated by `start_minute`.

### `GET /api/runs/{run_id}/replay-frame`

Returns a persisted replay frame at or before the requested cursor.

Query parameters:

- `cursor`: minute, hour, or day cursor depending on `interval`.
- `interval`: `minute`, `5m`, `hour`, or `day`.
- `symbols`: optional comma-separated stock symbols.

## Live WebSocket

### `WS /ws/runs/{run_id}/live`

Streams the latest active snapshot about every `0.075` seconds. The stream sends the current snapshot repeatedly rather than every internal simulation minute.

If the run is not active and no terminal snapshot is available, the server sends:

```json
{ "type": "error", "message": "Run is not active" }
```

Snapshot payloads have `type: "market_snapshot"` and include run status, speed, simulated time, current regime, market point, sector points, watchlist, top gainers, top losers, and recent events. They intentionally do not include full stock or minute-level history.
