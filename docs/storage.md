# Storage

## Location

Generated run data is stored locally under:

```text
data/runs/{run_id}/
```

`data/` is intended to be local generated state, not source-controlled project data.

## Files Per Run

Each run directory contains:

```text
metadata.json
history.sqlite
summary.json
```

`metadata.json` keeps the run list fast and easy to inspect. `summary.json` is written when a run is finalized. If it is missing, the summary endpoint derives summary values from `history.sqlite`.

## SQLite History

`history.sqlite` owns persisted time-series history, dimensions, events, regimes, and aggregate artifacts.

Core tables include:

- `sectors` and `symbols` for repeated dimension strings.
- `market_minute`, `sector_minute`, and `stock_minute` for full-minute runs.
- `market_hourly`, `sector_hourly`, and `stock_hourly` for aggregate history.
- `market_daily`, `sector_daily`, and `stock_daily` for aggregate history.
- `events` for generated simulation events.
- `regimes` for regime segments.
- `run_info` for storage-side run state.

## Storage Modes

Runs use one of two storage modes:

- `full_minute`: runs up to 2,520 simulated days. Stores market, sector, and stock minute rows plus hourly and daily aggregates.
- `extreme_long`: runs above 2,520 simulated days. Stores market and sector minute rows, skips all-stock minute rows, and stores hourly and daily stock aggregates.

The backend chooses the storage mode when creating the run.

## Metadata

`metadata.json` stores:

- Run ID.
- Original run config.
- Current or terminal status.
- Created, updated, and completed timestamps.
- Current minute index.
- Total expected minutes.
- Storage mode and available intervals.
- Whether stock minute history is available.
- Summary payload when finalized.

## Current Limitations

- There is no migration path for older pre-SQLite run directories.
