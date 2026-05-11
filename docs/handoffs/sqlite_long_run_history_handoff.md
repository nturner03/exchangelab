# SQLite Long-Run History Handoff

Last assessed: 2026-04-29

## Purpose

Move ExchangeLab from raw JSONL run history to a SQLite-backed run history backend, then raise the practical simulation horizon beyond the current 252-day MVP cap.

This handoff is based on:

- `docs/reports/long_simulation_storage_feasibility.md`
- `docs/implementation.md`
- `docs/webui_first_requirements.md`
- `docs/personal_prototype_scope.md`
- `docs/handoffs/optimization_followup_handoff.md`

The target direction is SQLite, not Parquet. The reason is pragmatic: SQLite gives a major storage/queryability improvement over raw JSONL without adding a large third-party runtime dependency, and it supports incremental writes during active simulations more naturally than Parquet.

## Product Target

ExchangeLab should support three storage horizons:

| Horizon | Simulated days | Storage mode | Intent |
| --- | ---: | --- | --- |
| MVP/normal | 1 to 252 | full minute history | Current workflow, but backed by SQLite |
| Multi-year | 253 to 2,520 | full minute history | Up to 10 trading years for testing and inspection |
| Extreme Long Mode | above 2,520 | aggregate history only | Runs longer than 10 trading years without all-stock minute storage |

Use the existing convention of 252 trading days per simulated year and 390 minutes per trading day.

Ten trading years is:

```text
10 * 252 days = 2,520 trading days
2,520 * 390 minutes = 982,800 simulated minutes
```

For 40 stocks, full minute market + sectors + stocks is about 47.2 million rows over 10 years. For 200 stocks, it is about 204.4 million rows. That is large, but the storage feasibility report measured SQLite at roughly 209 MB for a 252-day, 40-stock run, implying about 2.0 GB for a 10-year, 40-stock run and about 17.3 GB for a 10-year, 200-stock run by stock-row scaling. These are high but acceptable for explicit testing on a local prototype.

Anything above 10 trading years must use Extreme Long Mode automatically.

## Current State

The current run store writes SQLite history under `data/runs/{run_id}/`:

```text
metadata.json
history.sqlite
summary.json
```

Important files:

- `backend/exchangelab/runs/store.py`
- `backend/exchangelab/runs/manager.py`
- `backend/exchangelab/api/routes.py`
- `backend/exchangelab/simulation/models.py`
- `frontend/src/pages/RunsPage.tsx`
- `frontend/src/pages/RunAnalysisPage.tsx`
- `frontend/src/api/client.ts`
- `frontend/src/api/types.ts`

Current limitations:

- The WebUI days input is capped at 252.
- History endpoints have only been lightly wired to SQLite query methods and still need full range/filter pushdown for `from` and `to`.
- The saved-run analysis page only requests limited minute rows and does not communicate long-run storage mode.

## Implementation Strategy

Keep the public REST/WebSocket shapes stable. Replace the physical storage and read implementation behind the run store.

### Progress Update: 2026-04-29

Implementation strategy steps 1 through 5 have been implemented in the backend.

Completed:

- Added `StorageMode` to `backend/exchangelab/simulation/models.py`.
- Raised backend `RunConfig.simulated_days` validation from 252 to 25,200 days.
- Added persisted run metadata fields:
  - `storage_mode`
  - `available_intervals`
  - `minute_stock_history`
- Updated `RunManager.create_run` to choose storage mode server-side:
  - `full_minute` for `simulated_days <= 2,520`
  - `extreme_long` for `simulated_days > 2,520`
- Added `RunStore.append_steps(...)` and updated the max-speed run loop to batch storage writes per loop tick.
- Replaced new-run JSONL history writing with per-run SQLite storage at:
  - `data/runs/{run_id}/history.sqlite`
- Kept `metadata.json` and `summary.json` as JSON files.
- Removed legacy JSONL read/write compatibility. SQLite is now the only run-history backend.
- Preserved/adapted the existing `RunStore` public methods, including:
  - `append_step`
  - `append_regimes`
  - `read_regimes`
  - `read_events`
  - `list_stock_symbols`
  - `load_summary`
  - `finalize`
- Added query-specific store methods for the next API phase:
  - `read_market_history(...)`
  - `read_sector_history(...)`
  - `read_stock_history(...)`
- Added SQLite schema for:
  - dimensions: `sectors`, `symbols`
  - run state: `run_info`
  - minute history: `market_minute`, `sector_minute`, `stock_minute`
  - hourly aggregates: `market_hourly`, `sector_hourly`, `stock_hourly`
  - daily aggregates: `market_daily`, `sector_daily`, `stock_daily`
  - sparse data: `events`, `regimes`
- Full-minute mode stores market, sector, and stock minute rows.
- Extreme Long Mode stores market and sector minute rows but skips `stock_minute` rows.
- Both modes maintain stock symbols and write hourly/daily stock aggregates.
- Aggregates are generated incrementally by `RunStore` and any open aggregate periods are flushed at finalization.
- SQLite finalization no longer reads all stock minute rows into memory. Summary values are queried from SQLite and aggregate/dimension tables.
- Added focused backend tests in `backend/tests/test_run_store.py` for:
  - SQLite-backed full-minute persistence
  - hourly/daily aggregate flush at finalization
  - Extreme Long Mode skipping stock minute rows while preserving stock aggregates

Verification performed in this shell:

- `python3 -m py_compile backend/exchangelab/runs/store.py backend/exchangelab/runs/manager.py backend/exchangelab/simulation/models.py backend/exchangelab/api/routes.py backend/tests/test_run_store.py backend/tests/test_run_manager.py`

Verification not performed:

- `uv run pytest` could not run because `uv` is not installed in this shell.
- `python3 -m pytest` could not run because the system Python lacks `pytest` and `pydantic`, and `pip` is also unavailable.

Important remaining work for the next agent:

- Steps 6 through 8 are still pending.
- The REST history endpoints now call query-specific store methods, but `from` and `to` are still applied after the SQL read. Finish pushing those filters into SQL.
- The API does not yet expose a history-capabilities endpoint.
- `interval=hour` and `interval=day` endpoint reads are backed by aggregate store methods, but need API-level validation and tests.
- Extreme Long Mode stock minute-history API requests do not yet return a structured unsupported response; they currently return an empty list from `stock_minute`.
- The optional/suggested `stock_daily_rankings` table has not been added yet.
- The frontend still has the 252-day creation cap and does not display storage mode or aggregate interval availability.
- Replay APIs/views are not implemented.

Recommended high-level steps:

1. Introduce SQLite storage behind the existing `RunStore` boundary.
2. Preserve or adapt the existing `RunStore` public methods first, then add query-specific methods.
3. Store full minute rows for runs up to 2,520 simulated days.
4. For runs above 2,520 days, automatically set `storage_mode = "extreme_long"` and skip all-stock minute persistence.
5. Add aggregate hourly and daily artifacts for both full-minute and extreme runs.
6. Update historical API endpoints to query SQLite directly with range, symbol, interval, and limit filters.
7. Update the frontend to understand storage mode, multi-year date ranges, and minute-data availability.
8. Add replay APIs/views that work from persisted SQLite history and gracefully degrade in Extreme Long Mode.

Do not raise the frontend/backend day cap until SQLite read/write and summary paths are in place.

## Storage Modes

Add an explicit storage mode to persisted metadata and frontend types.

Suggested enum:

```text
full_minute
extreme_long
```

Selection rules:

- If `simulated_days <= 2520`, use `full_minute`.
- If `simulated_days > 2520`, use `extreme_long`.
- The backend should decide this, not the frontend.
- The frontend should display the selected mode before/after run creation when possible.

Optional future mode:

```text
compact_minute
```

Do not implement `compact_minute` in the first pass unless it falls out naturally. The immediate need is full minute history up to 10 years, then aggregate-only above 10 years.

## SQLite File Layout

Keep one directory per run. Replace JSONL history files with one SQLite database.

Suggested layout:

```text
data/runs/{run_id}/metadata.json
data/runs/{run_id}/history.sqlite
data/runs/{run_id}/summary.json
```

It is acceptable to keep `metadata.json` and `summary.json` as JSON files for easy inspection and compatibility with the run list. The SQLite database should own all time-series history, dimensions, events, regimes, and aggregate artifacts.

Legacy JSONL support has been removed. There are no saved runs that require migration.

## Suggested SQLite Schema

Use integer IDs for repeated strings. Reconstruct public API strings at read time.

Dimensions:

```sql
CREATE TABLE sectors (
  sector_id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE
);

CREATE TABLE symbols (
  symbol_id INTEGER PRIMARY KEY,
  symbol TEXT NOT NULL UNIQUE,
  sector_id INTEGER NOT NULL REFERENCES sectors(sector_id)
);
```

Run state:

```sql
CREATE TABLE run_info (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
```

Minute history for `full_minute` runs:

```sql
CREATE TABLE market_minute (
  minute_index INTEGER PRIMARY KEY,
  day_index INTEGER NOT NULL,
  index_value REAL NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  volatility REAL NOT NULL,
  volume INTEGER NOT NULL
);

CREATE TABLE sector_minute (
  sector_id INTEGER NOT NULL,
  minute_index INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  index_value REAL NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  volatility REAL NOT NULL,
  volume INTEGER NOT NULL,
  PRIMARY KEY (sector_id, minute_index)
) WITHOUT ROWID;

CREATE TABLE stock_minute (
  symbol_id INTEGER NOT NULL,
  minute_index INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  price REAL NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  PRIMARY KEY (symbol_id, minute_index)
) WITHOUT ROWID;
```

Aggregates for all runs:

```sql
CREATE TABLE market_hourly (
  hour_index INTEGER PRIMARY KEY,
  start_minute INTEGER NOT NULL,
  end_minute INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  open_value REAL NOT NULL,
  high_value REAL NOT NULL,
  low_value REAL NOT NULL,
  close_value REAL NOT NULL,
  return_period REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  realized_volatility REAL NOT NULL
);

CREATE TABLE sector_hourly (
  sector_id INTEGER NOT NULL,
  hour_index INTEGER NOT NULL,
  start_minute INTEGER NOT NULL,
  end_minute INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  open_value REAL NOT NULL,
  high_value REAL NOT NULL,
  low_value REAL NOT NULL,
  close_value REAL NOT NULL,
  return_period REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  realized_volatility REAL NOT NULL,
  PRIMARY KEY (sector_id, hour_index)
) WITHOUT ROWID;

CREATE TABLE stock_hourly (
  symbol_id INTEGER NOT NULL,
  hour_index INTEGER NOT NULL,
  start_minute INTEGER NOT NULL,
  end_minute INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  open_price REAL NOT NULL,
  high_price REAL NOT NULL,
  low_price REAL NOT NULL,
  close_price REAL NOT NULL,
  return_period REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  realized_volatility REAL NOT NULL,
  PRIMARY KEY (symbol_id, hour_index)
) WITHOUT ROWID;
```

Daily aggregates:

```sql
CREATE TABLE market_daily (
  day_index INTEGER PRIMARY KEY,
  start_minute INTEGER NOT NULL,
  end_minute INTEGER NOT NULL,
  open_value REAL NOT NULL,
  high_value REAL NOT NULL,
  low_value REAL NOT NULL,
  close_value REAL NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  realized_volatility REAL NOT NULL
);

CREATE TABLE sector_daily (
  sector_id INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  start_minute INTEGER NOT NULL,
  end_minute INTEGER NOT NULL,
  open_value REAL NOT NULL,
  high_value REAL NOT NULL,
  low_value REAL NOT NULL,
  close_value REAL NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  realized_volatility REAL NOT NULL,
  PRIMARY KEY (sector_id, day_index)
) WITHOUT ROWID;

CREATE TABLE stock_daily (
  symbol_id INTEGER NOT NULL,
  day_index INTEGER NOT NULL,
  start_minute INTEGER NOT NULL,
  end_minute INTEGER NOT NULL,
  open_price REAL NOT NULL,
  high_price REAL NOT NULL,
  low_price REAL NOT NULL,
  close_price REAL NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  volume INTEGER NOT NULL,
  realized_volatility REAL NOT NULL,
  PRIMARY KEY (symbol_id, day_index)
) WITHOUT ROWID;
```

Sparse data:

```sql
CREATE TABLE events (
  event_id TEXT PRIMARY KEY,
  payload_json TEXT NOT NULL,
  start_minute INTEGER NOT NULL,
  target_type TEXT NOT NULL,
  target TEXT NOT NULL,
  kind TEXT NOT NULL,
  sentiment TEXT NOT NULL
);

CREATE TABLE regimes (
  start_minute INTEGER PRIMARY KEY,
  payload_json TEXT NOT NULL,
  name TEXT NOT NULL,
  end_minute INTEGER
);
```

Rankings for fast long-run inspection:

```sql
CREATE TABLE stock_daily_rankings (
  day_index INTEGER NOT NULL,
  rank_type TEXT NOT NULL,
  rank_position INTEGER NOT NULL,
  symbol_id INTEGER NOT NULL,
  return_day REAL NOT NULL,
  return_total REAL NOT NULL,
  close_price REAL NOT NULL,
  volume INTEGER NOT NULL,
  PRIMARY KEY (day_index, rank_type, rank_position)
) WITHOUT ROWID;
```

Useful indexes:

```sql
CREATE INDEX idx_market_daily_range ON market_daily(day_index);
CREATE INDEX idx_stock_minute_symbol_range ON stock_minute(symbol_id, minute_index);
CREATE INDEX idx_stock_daily_symbol_range ON stock_daily(symbol_id, day_index);
CREATE INDEX idx_events_start_minute ON events(start_minute);
CREATE INDEX idx_regimes_range ON regimes(start_minute, end_minute);
```

Avoid redundant indexes that duplicate primary keys.

## Write Path

SQLite writes should be batched.

Recommended details:

- Open one SQLite connection per active run.
- Use `PRAGMA journal_mode=WAL` for active runs unless tests reveal issues.
- Use explicit transactions around batches from the run loop.
- Insert minute rows with `executemany`.
- Keep dimension IDs cached in memory for the active run.
- Do not open/close a connection for every simulated minute.
- Flush metadata status updates through the existing metadata file or a SQLite `run_info` row, but keep the run list fast.

The current run loop advances up to 50 simulated minutes per tick at max speed. The SQLite store should accept batches at least at that granularity.

Consider adding a new store method:

```text
append_steps(run_id, steps)
```

Then keep `append_step` as a compatibility wrapper for tests and manual stepping.

## Aggregate Generation

Generate hourly and daily aggregates during the run, not only at finalization.

Reasons:

- Extreme Long Mode needs aggregate artifacts because all-stock minute rows are intentionally skipped.
- Finalizing a 10-year run should not require rereading hundreds of millions of rows.
- Live progress and saved-run inspection can show useful trend data before completion.

Implementation options:

1. Add an aggregation buffer inside `RunStore`.
2. Add an aggregation component owned by `RunManager`.
3. Add aggregate state to `SimulationEngine`.

Preferred option: keep aggregation in storage or a storage-adjacent component. The engine should remain focused on producing minute-step data.

Aggregate logic must preserve:

- open
- high
- low
- close
- period return
- total return
- volume sum
- realized volatility or a simple per-period volatility proxy

For hourly aggregation, remember that a trading day has 390 minutes. Six 60-minute periods plus one 30-minute period is acceptable if documented.

## Extreme Long Mode

Extreme Long Mode applies when `simulated_days > 2520`.

Storage behavior:

- Store `market_minute`: optional but recommended if size remains acceptable.
- Store `sector_minute`: optional.
- Do not store `stock_minute` for every stock.
- Always store hourly and daily market/sector/stock aggregates.
- Always store events, regimes, metadata, summary, and daily rankings.

Recommended first implementation:

- Keep market and sector minute rows in Extreme Long Mode.
- Skip all stock minute rows.
- Store stock hourly and stock daily rows for every stock.

This keeps stock-level inspection useful while avoiding the largest storage table.

API behavior:

- Minute stock-history requests in Extreme Long Mode should return a clear response, not an empty success that looks like missing data.
- Either return `409 Conflict` with a structured detail explaining minute stock history is unavailable, or return daily/hourly rows when the requested `interval` is compatible.
- Historical endpoints should expose available intervals for a run.

Suggested metadata field:

```json
{
  "storage_mode": "extreme_long",
  "available_intervals": ["hour", "day"],
  "minute_stock_history": false
}
```

## API Updates

Keep existing endpoints, but make them storage-aware.

Existing endpoints:

```text
GET /api/runs/{run_id}/summary
GET /api/runs/{run_id}/market-history
GET /api/runs/{run_id}/sector-history
GET /api/runs/{run_id}/stocks
GET /api/runs/{run_id}/stocks/{symbol}/history
GET /api/runs/{run_id}/events
GET /api/runs/{run_id}/regimes
```

Add a delete endpoint:

```text
DELETE /api/runs/{run_id}
```

Delete behavior:

- Deleting a terminal run should remove the whole `data/runs/{run_id}` directory, including `history.sqlite`, `metadata.json`, `summary.json`, and SQLite WAL/SHM files.
- Deleting an active run should first transition it out of the active manager safely: stop the task, close/flush SQLite resources, remove active snapshots, and then delete the run directory.
- The endpoint should return 404 if the run does not exist.
- The endpoint should be idempotent after a successful delete from the WebUI perspective: once the delete succeeds, the run should disappear from the run list and no history endpoints should return data for it.
- The delete path must be careful with path traversal. Resolve the run directory under `RUNS_DIR` and only delete directories that are direct children matching known run IDs.
- If a SQLite connection is still open, close it before deletion so disk space from `history.sqlite`, `history.sqlite-wal`, and `history.sqlite-shm` is actually released.

Required behavior changes:

- `interval=minute` reads minute tables when available.
- `interval=hour` reads hourly aggregate tables.
- `interval=day` reads daily aggregate tables.
- `limit`, `from`, and `to` must be pushed into SQL queries.
- Stock symbol filtering must be pushed into SQL.
- `GET /stocks` should read the `symbols` table, not scan history.
- Summary loading should not scan all history rows.

Add a run capabilities endpoint or include capabilities in `GET /api/runs/{run_id}`.

Suggested endpoint:

```text
GET /api/runs/{run_id}/history-capabilities
```

Suggested payload:

```json
{
  "run_id": "run_...",
  "storage_mode": "full_minute",
  "simulated_days": 2520,
  "available_intervals": {
    "market": ["minute", "hour", "day"],
    "sectors": ["minute", "hour", "day"],
    "stocks": ["minute", "hour", "day"]
  },
  "replay": {
    "minute": true,
    "hour": true,
    "day": true
  }
}
```

## Replay Requirements

Run replay should work from persisted history, not from live WebSocket buffers.

Minimum replay behavior:

- For `full_minute` runs, replay can step through minute, hour, or day intervals.
- For `extreme_long` runs, replay defaults to daily or hourly.
- The replay UI should show market, sectors, selected stock, events, and current regime at the replay cursor.
- Replay should support jump-to-start, jump-to-end, play/pause, step forward/back, speed selection, and interval selection.

Backend support:

- Add history cursor endpoints or use existing history endpoints with range/limit queries.
- Provide efficient "frame at cursor" reads:
  - market row at or before cursor
  - sector rows at or before cursor
  - selected stock row at or before cursor
  - active regime at cursor
  - events near cursor
  - top/bottom rankings for day cursor

Suggested endpoint:

```text
GET /api/runs/{run_id}/replay-frame?cursor=...&interval=minute|hour|day&symbols=SYN001,SYN002
```

For `full_minute`, `cursor` can be a minute index. For Extreme Long Mode, the frontend should use an hour/day cursor unless the endpoint advertises market/sector minute replay only.

## Frontend Updates

Run creation:

- Replace the hard `max={252}` days input with a range that supports long simulations.
- Show storage mode implications before starting:
  - `1-2520 days`: full minute history.
  - `>2520 days`: Extreme Long Mode.
- Use trading-year language where useful, but keep the actual input in days unless a year control is added.
- Prevent accidental enormous runs with a confirmation state for Extreme Long Mode.

Run list:

- Display simulated years/days clearly.
- Display storage mode.
- Display completion and inspection availability.
- Provide a delete action for each run.
- Use a confirmation step before deleting, with stronger wording for multi-year and Extreme Long Mode runs because they may represent expensive simulations.
- After deletion succeeds, remove the run from local state and navigate away if the deleted run is currently open.
- If deletion fails because a run is active or finalizing, show a clear error and allow retry. The preferred backend behavior is to safely stop and delete active runs, but the frontend should handle either policy.
- Do not leave deleted runs visible in the list after the backend confirms deletion.

Live run page:

- Multi-year runs at max speed may run for minutes. Show progress as both percent and `day / total days`.
- Keep live chart buffers bounded.
- Do not attempt to render every minute in live charts.

Analysis page:

- Load capabilities first.
- Default multi-year charts to daily interval.
- Let the user switch interval only among available intervals.
- For Extreme Long Mode, hide or disable minute stock history controls and explain the available hourly/daily detail.
- Make chart labels work over multi-year spans. Minute indices alone are insufficient for long-run inspection; include day/year labels or derived dates.
- Fetch history with SQL-backed `from`, `to`, `interval`, and `limit` parameters rather than fetching broad data and downsampling in React.

Replay page or replay panel:

- Add replay controls for saved runs.
- Use persisted history endpoints, not live WebSocket.
- For Extreme Long Mode, replay at hourly/daily cadence.
- If market/sector minute rows are retained in Extreme Long Mode, allow market/sector minute replay but keep stock detail hourly/daily.

## Summary Metrics

Do not finalize by loading all minute stock rows into memory.

Track or compute these incrementally:

- final market index
- total return
- high/low market index
- total volume
- best/worst symbol by final return
- event count
- regime change count
- simulated minutes/days
- storage mode
- available intervals

For long runs, add:

- best/worst day
- max drawdown if cheap to maintain
- annualized return estimate
- annualized volatility estimate
- number of positive/negative days

These can be added gradually. The blocker is avoiding whole-history finalization scans.

## Testing Plan

Backend tests:

- `RunConfig` accepts at least 2,520 days.
- Runs above 2,520 days are assigned Extreme Long Mode automatically.
- SQLite store persists and reads market, sector, stock, event, regime, hourly, and daily rows.
- Full-minute mode writes stock minute rows.
- Extreme Long Mode does not write all-stock minute rows.
- `GET /stocks/{symbol}/history?interval=minute` works for full-minute mode.
- Extreme Long Mode stock minute requests return a clear unsupported response or compatible aggregate response.
- `interval=hour` and `interval=day` use aggregate tables.
- `from`, `to`, `limit`, and symbol filters are pushed down and return correct rows.
- Summary finalization does not require full stock-history scans.
- `DELETE /api/runs/{run_id}` removes SQLite-backed terminal runs from disk.
- Delete closes any active SQLite connection and removes `history.sqlite`, `history.sqlite-wal`, and `history.sqlite-shm`.
- Deleting an active run either safely stops and deletes it or returns a clear conflict response; implement one policy and test it.
- Deleted runs no longer appear in `GET /api/runs`, and subsequent history reads return 404.

Frontend tests:

- Run creation shows full-minute mode up to 10 years.
- Run creation shows Extreme Long Mode above 10 years.
- Analysis page defaults to daily interval for multi-year runs.
- Analysis page disables unavailable minute stock history in Extreme Long Mode.
- Replay controls choose valid intervals based on capabilities.
- Run list delete action asks for confirmation, calls the delete endpoint, and removes the deleted run from the list.
- Deleting the currently open run navigates back to a valid view.

Benchmark checks:

- Add or extend a benchmark for SQLite-backed runs:
  - 40 stocks, 252 days
  - 40 stocks, 2,520 days if runtime is acceptable
  - 200 stocks, at least 252 days
- Report:
  - simulated minutes/sec
  - rows/sec
  - final database size
  - stock-history query time for one symbol
  - summary finalization time

Keep long benchmarks optional, not part of normal tests.

## Migration And Compatibility

No migration path is needed. Legacy JSONL persistence has been removed, and future runs should all use `history.sqlite`.

Run deletion should remove the run directory and SQLite sidecar files directly.

## Guardrails

- Keep REST/WebSocket response schemas stable unless a schema change is explicitly required for storage capabilities.
- Do not make live WebSocket buffers the replay or saved-analysis source of truth.
- Do not raise simulation caps before SQLite read/write paths and aggregate artifacts exist.
- Do not load all stock minute rows into memory for summary, stock list, stock history, or replay.
- Do not silently return empty minute stock data for Extreme Long Mode; make unavailable detail explicit.
- Preserve deterministic simulation behavior for the same seed/config except for documented storage-mode differences.
- Keep local-only architecture. Do not introduce external database servers or job queues for this work.
- Do not delete paths outside `RUNS_DIR`.
- Do not leave active SQLite WAL/SHM files behind after deleting a run.
- Do not make deletion a soft-delete only. The user needs to free local disk space from large SQLite histories.

## Acceptance Criteria

The next implementation phase is complete when:

- New runs write history to SQLite.
- Runs up to 2,520 simulated days can store full minute stock history.
- Runs above 2,520 simulated days automatically use Extreme Long Mode.
- Extreme Long Mode stores daily/hourly artifacts and remains inspectable after completion.
- Historical API endpoints use SQL queries for range, interval, limit, and symbol filtering.
- Saved-run analysis works for normal, multi-year, and Extreme Long Mode runs.
- Replay works from persisted history for full-minute and Extreme Long Mode runs.
- The WebUI can delete saved runs, and deleting a run removes its SQLite/history files from disk and frees space.
- Summary finalization does not perform whole-history JSONL-style scans.
- Existing backend tests pass, with focused new tests for SQLite storage modes and aggregate history.
