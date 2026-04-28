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
market.jsonl
sectors.jsonl
stocks.jsonl
events.jsonl
regimes.jsonl
summary.json
```

`summary.json` is written when a run is finalized. If it is missing, the summary endpoint can derive a summary from the JSONL files.

## JSONL Rows

`market.jsonl` contains one row per simulated minute.

`sectors.jsonl` contains one row per sector per simulated minute.

`stocks.jsonl` contains one row per stock per simulated minute.

`events.jsonl` contains newly generated event rows.

`regimes.jsonl` contains regime segments. The store normalizes reads by keeping the latest row for each `start_minute`, because a segment can be written first as open and later as closed.

## Metadata

`metadata.json` stores:

- Run ID.
- Original run config.
- Current or terminal status.
- Created, updated, and completed timestamps.
- Current minute index.
- Total expected minutes.
- Summary payload when finalized.

## Current Limitations

- There is no SQLite metadata database yet.
- There is no Parquet or compressed time-series store yet.
- Historical reads parse JSONL files into memory and then filter.
- Single-symbol history scans the full stock JSONL file.
- There is no WebUI delete action for run directories.
- There is no migration layer for persisted run formats.

These limitations are acceptable for the current personal-scale prototype but are the main storage pressure points for longer runs.
