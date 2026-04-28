# Long Simulation Storage Feasibility

Date: 2026-04-28

## Summary

Running 5+ trading-year simulations is feasible for the current ExchangeLab universe sizes, but not with the current raw JSONL storage and read path as the long-term format.

The 252-day cap is currently enforced in two places:

- Backend validation: `RunConfig.simulated_days` is capped at `le=252` in `backend/exchangelab/simulation/models.py`.
- WebUI input: the run creation form caps days at `max={252}` in `frontend/src/pages/RunsPage.tsx`.

That cap matches the MVP scale target in `docs/personal_prototype_scope.md`. It is not a fundamental engine limit. The bigger issue is persisted history size and historical query behavior.

Current raw JSONL minute history is acceptable for short MVP runs, but a 252-day, 40-stock run already uses about 1.0 GB. The current stock-history endpoint also parses the entire `stocks.jsonl` into memory before filtering to one symbol; on the existing 252-day sample this took 14.28 seconds and about 5.4 GB peak RSS for a single-symbol query.

The best path is to keep minute-level data, but change the physical storage:

1. Prefer Parquet with Zstandard compression if adding PyArrow is acceptable.
2. Prefer normalized SQLite if avoiding a heavy new dependency matters more.
3. Keep multi-resolution summary artifacts either way so very long runs remain inspectable without loading minute data by default.

If ExchangeLab later supports much larger universes or decades-long runs, use a retention profile that stores daily/hourly/all-run trend data for everything and full minute data only for market, sectors, selected symbols, or recent windows.

## What Was Inspected

Project docs:

- `docs/README.md`
- `docs/implementation.md`
- `docs/webui_first_requirements.md`
- `docs/personal_prototype_scope.md`
- `docs/handoffs/optimization_handoff.md`
- `docs/handoffs/optimization_followup_handoff.md`

Implementation areas:

- Simulation config and models: `backend/exchangelab/simulation/models.py`
- Engine minute loop: `backend/exchangelab/simulation/engine.py`
- Run lifecycle: `backend/exchangelab/runs/manager.py`
- JSONL run store: `backend/exchangelab/runs/store.py`
- Historical API endpoints: `backend/exchangelab/api/routes.py`
- Saved-run analysis page: `frontend/src/pages/RunAnalysisPage.tsx`
- Existing benchmark script: `scripts/benchmark_simulation.py`
- Existing sample runs in `data/runs/`

No application code was changed.

## Current Storage Shape

Each run currently persists:

```text
metadata.json
market.jsonl
sectors.jsonl
stocks.jsonl
events.jsonl
regimes.jsonl
summary.json
```

For every simulated minute, the store writes:

- 1 market row
- 7 sector rows
- `stock_count` stock rows
- occasional event/regime rows

The dominant file is `stocks.jsonl`.

## Existing Run Measurements

Two existing runs were inspected.

| Run | Days | Stocks | Minutes | Raw size |
| --- | ---: | ---: | ---: | ---: |
| `run_20260428_025313_001` | 100 | 40 | 39,000 | about 399 MB |
| `run_20260428_025638_002` | 252 | 40 | 98,280 | about 1.0 GB |

For the 252-day run:

| File | Rows | Bytes | Approx bytes/row |
| --- | ---: | ---: | ---: |
| `market.jsonl` | 98,280 | 21,430,342 | 218 |
| `sectors.jsonl` | 687,960 | 162,508,165 | 236 |
| `stocks.jsonl` | 3,931,200 | 871,873,429 | 222 |
| `events.jsonl` | 185 | 99,700 | 539 |
| `regimes.jsonl` | 20 | 3,249 | 162 |

The JSON rows repeat field names, ISO timestamps, symbols, sector strings, and long float strings on every row. That makes the files easy to inspect but expensive to keep for long runs.

## Runtime Benchmark

The existing benchmark script was run:

```text
uv run python scripts/benchmark_simulation.py
```

Local results:

| Scenario | Stocks | Days | Simulated minutes/sec |
| --- | ---: | ---: | ---: |
| Engine only | 40 | 1 | 2,920 |
| Engine + JSONL store | 40 | 1 | 1,837 |
| Engine only | 40 | 5 | 2,858 |
| Engine + JSONL store | 40 | 5 | 1,797 |
| Engine only | 200 | 1 | 746 |
| Engine + JSONL store | 200 | 1 | 544 |
| Engine only | 200 | 5 | 701 |
| Engine + JSONL store | 200 | 5 | 527 |

At these rates, 5 trading years is computationally plausible:

- 5 trading years = 1,260 days = 491,400 simulated minutes.
- At about 1,800 persisted minutes/sec, a 40-stock 5-year run is roughly 4.5 minutes of backend work.
- At about 527 persisted minutes/sec, a 200-stock 5-year run is roughly 15.5 minutes of backend work.

Those are estimates from short benchmarks. They do not include browser overhead, very large finalization reads, or long-run memory pressure.

## Storage Alternatives Benchmarked

Benchmarks used the existing 252-day, 40-stock run as input.

### Raw JSONL

Measured size:

- 252 days, 40 stocks: about 1,007 MB
- Estimated 5 years, 40 stocks: about 4.9 GB
- Estimated 5 years, 200 stocks: about 21.2 GB

Pros:

- Already implemented.
- Very easy to inspect manually.
- Append-only writes are simple.

Cons:

- Too large for long runs.
- Poor query behavior unless indexes or sidecar files are added.
- Current API reads whole files into memory for many operations.

### Compressed JSONL

Measured with `zstd -1`:

- 252 days, 40 stocks: about 188 MB
- Estimated 5 years, 40 stocks: about 0.92 GB

Measured stock file compression:

- `stocks.jsonl`: 871.9 MB raw to 161.6 MB with `zstd -1`
- `stocks.jsonl`: 871.9 MB raw to 151.3 MB with `zstd -10`
- `stocks.jsonl`: 871.9 MB raw to 191.9 MB with `gzip -1`

Pros:

- Huge space win with minimal conceptual format change.
- Good archive format for completed runs.
- Low risk if used after finalization.

Cons:

- Random access and filtered reads are still poor.
- A stock-history query still needs scanning or an index.
- Appending directly to compressed files complicates live/finalizing behavior.

Assessment: good as an archival fallback, but not sufficient by itself for inspectable long runs.

### Normalized SQLite

A temporary SQLite database was created from the 252-day sample with typed numeric columns and integer IDs for symbols/sectors.

Measured result:

- Conversion time: 21.50 seconds
- SQLite size: 208.9 MB
- SQLite compressed with `zstd -10`: 129.5 MB
- Single-symbol count query by indexed `symbol_id`: effectively instantaneous in the CLI

SQLite table sizes:

| Table | Bytes |
| --- | ---: |
| `stocks` | 177,836,032 |
| `sectors` | 36,024,320 |
| `market` | 4,997,120 |
| `events_json` | 114,688 |

Estimated sizes:

| Shape | 252 days, 40 stocks | 5 years, 40 stocks | 5 years, 200 stocks |
| --- | ---: | ---: | ---: |
| SQLite | about 209 MB | about 1.0 GB | about 4.3 GB |
| SQLite + zstd archive | about 130 MB | about 0.63 GB | not directly measured |

Pros:

- No third-party Python dependency.
- Indexed point/range/symbol queries are straightforward.
- Can support metadata, dimensions, summaries, and raw rows in one file.
- Easier incremental writes than Parquet.

Cons:

- Larger than Parquet in the benchmark.
- Needs careful insert batching and transaction handling during simulation.
- Analytical scans are less compact than columnar files.
- Compressed SQLite is not directly queryable without decompression.

Assessment: best low-dependency option. It solves both disk size and the current "read whole JSONL file" API problem.

### Parquet With Zstandard

A temporary Parquet dataset was created from the 252-day sample using PyArrow with typed columns, integer symbol/sector IDs, dictionary encoding enabled, and Zstandard compression.

Measured result:

- Conversion time: 20.81 seconds
- Total size: 152.0 MB
- `market.parquet`: 4.6 MB
- `sectors.parquet`: 28.3 MB
- `stocks.parquet`: 119.1 MB

Single-symbol read:

- Parquet filter query for `symbol_id = 1`: 0.20 seconds, about 331 MB peak RSS.
- The same operation through the current JSONL store path: 14.28 seconds, about 5.4 GB peak RSS.

Estimated sizes:

| Shape | 252 days, 40 stocks | 5 years, 40 stocks | 5 years, 200 stocks |
| --- | ---: | ---: | ---: |
| Parquet + zstd | about 145 MB | about 0.71 GB | about 2.9 GB |

Pros:

- Best measured space result among queryable options.
- Designed for columnar analytical reads and compression.
- Natural fit for history endpoints that need ranges, intervals, and selected columns.
- Works well with future offline analysis tooling.

Cons:

- Requires adding PyArrow, which is a large dependency.
- Incremental append during a live simulation is less simple than JSONL or SQLite.
- Best query performance may require partitioning or row-group planning.

Assessment: best long-term storage format if adding PyArrow is acceptable. For a local prototype, the dependency may still be reasonable because storage is the main bottleneck.

## Current Read Path Is A Bigger Problem Than It Looks

The historical API endpoints currently use `RunStore.read_jsonl`, which reads an entire file and returns a `list[dict]`.

Important examples:

- `GET /api/runs/{run_id}/stocks` reads all stock rows to discover symbols.
- `GET /api/runs/{run_id}/stocks/{symbol}/history` reads all stock rows and then filters one symbol.
- `GET /api/runs/{run_id}/sector-history` reads all sector rows and filters/downsamples afterward.

This is manageable for short runs, but not for 5-year raw JSONL.

The current `interval` behavior is also stride-based, not true aggregation:

- `5m` keeps rows where `minute_index % 5 == 0`.
- `hour` keeps rows where `minute_index % 60 == 0`.
- `day` keeps rows where `minute_index % 390 == 0`.

That is useful for quick downsampling, but it does not preserve daily open/high/low/close, min/max drawdowns, volume sums, or realized volatility.

For long runs, saved-run analysis should not depend on loading minute-level files and thinning them after the fact.

## Recommended Path

### Phase 1: Keep Minute Data, Change The Physical Format

Do this before raising the 252-day cap.

Recommended options:

| Priority | Option | Why |
| --- | --- | --- |
| 1 | Parquet + zstd | Best measured size, strong analytical read model |
| 2 | Normalized SQLite | Good size, fast indexed reads, no heavy dependency |
| 3 | Compressed JSONL archive | Useful archival mode, not enough for queryable history by itself |

Either Parquet or SQLite should preserve the current public API shape. The storage layer can still return `MarketPoint`, `SectorPoint`, and `StockPoint` shaped dictionaries at the REST boundary.

For either format, store compact typed columns:

- `minute_index` and `day_index` as integers.
- `symbol_id` and `sector_id` as small integers with dimension tables.
- Numeric values as floats/ints.
- Avoid repeating ISO timestamps, symbols, sector names, and JSON field names per row.

The API can reconstruct `sim_time`, `symbol`, and `sector` when returning rows.

### Phase 2: Add Multi-Resolution Artifacts

Even if full minute data is retained, long-run inspection should default to precomputed summaries.

Recommended persisted artifacts:

| Artifact | Granularity | Purpose |
| --- | --- | --- |
| `market_daily` | 1 row/day | Full-run chart, summary, daily trend |
| `sector_daily` | 1 row/sector/day | Sector comparison across years |
| `stock_daily` | 1 row/stock/day | Stock selector and long-run trend |
| `market_5m` or `market_hourly` | intraday aggregate | Zoomed chart without every minute |
| `sector_5m` or `sector_hourly` | intraday aggregate | Sector intraday trend |
| `stock_rankings_daily` | 1 row/day plus top N | Best/worst movers without scanning all stocks |
| `events` and `regimes` | sparse | Context overlays |

Daily rows should store more than open/close:

```text
day_index
open
high
low
close
return_day
return_total
volume
realized_volatility
min_intraday_return
max_intraday_return
```

For a 5-year, 40-stock run:

- Full minute rows: 23,587,200 rows for market + sectors + stocks.
- Daily rows: 60,480 rows for market + sectors + stocks.

For a 5-year, 200-stock run:

- Full minute rows: 102,211,200 rows.
- Daily rows: 262,080 rows.

Daily artifacts are tiny compared with minute history and are enough for most full-run trend inspection.

### Phase 3: Add Retention Profiles For Extreme Runs

If the product later supports very long or very large simulations, add a storage mode to the run config.

Suggested profiles:

| Profile | Stores | Use case |
| --- | --- | --- |
| `full_minute` | Minute market, sector, all stocks, plus aggregates | Current behavior, best inspectability |
| `compact_minute` | Minute market/sectors, minute selected stocks, daily all stocks | Long runs where all-stock intraday detail is not needed |
| `daily_only` | Daily all entities plus events/regimes/rankings | Very long trend runs |
| `summary_only` | Summary metrics, daily market/sector, top/bottom rankings | Parameter sweeps or many runs |

This answers the "what if minute-by-minute is unreasonable" case without making the WebUI useless after the run.

The default saved-run view should load daily or hourly aggregates first. Minute-level data should be fetched only when the user zooms into a narrow range or selects a symbol that has minute retention.

## What Not To Do

- Do not simply raise `simulated_days` above 252 while leaving raw JSONL and whole-file reads in place.
- Do not rely on frontend live chart buffers for saved-run inspection.
- Do not treat stride downsampling as a substitute for OHLC/volume/min-max aggregation.
- Do not finalize long runs by reading all stock rows into memory; summary metrics should be accumulated during the run or queried from indexed/columnar storage.
- Do not make compression the only improvement unless the result is intended as an archive rather than an interactive saved run.

## Practical Recommendation

For the next implementation pass, use one of these two plans.

### Conservative Plan

Use SQLite as the new run-history backend.

Why:

- No new runtime dependency.
- Strong enough size reduction for 5-year runs.
- Fast indexed symbol/range reads.
- Simpler append semantics during active simulations.

Expected 5-year size:

- 40 stocks: about 1.0 GB.
- 200 stocks: about 4.3 GB.

### Best Storage Plan

Use Parquet + zstd for terminal history, with a small JSON/SQLite metadata layer.

Why:

- Best measured size.
- Strong analytical format.
- Better fit for long-run charting and offline analysis.

Expected 5-year size:

- 40 stocks: about 0.71 GB.
- 200 stocks: about 2.9 GB.

Implementation detail to decide: either buffer/write Parquet row groups during the run, or write to a simpler active-run format and compact to Parquet at finalization.

## Bottom Line

Minute-by-minute 5-year data is reasonable for the current 40-to-200-stock scope if ExchangeLab moves away from raw JSONL. Raw JSONL makes 5-year runs bulky and makes historical inspection memory-heavy, but compressed or typed formats reduce the storage problem by roughly 5x to 7x in the benchmark.

The most important design change is not just smaller files. The storage layer needs queryable history: symbol/range filters, aggregate reads, and summaries that do not require parsing entire run files. Once that is in place, raising the 252-day cap becomes a product decision instead of a storage blocker.
