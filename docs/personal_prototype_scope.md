# Personal Prototype Scope

ExchangeLab is an experimentation tool for one user on one machine. The early implementation should optimize for clarity, iteration speed, and a satisfying WebUI workflow, not production scale.

## In Scope For MVP

- Single local backend process.
- Single active user.
- A small number of active or recent simulation runs.
- Synthetic stock universe generated from configuration.
- Minute-level simulated prices, returns, volume, regimes, and events.
- Browser controls for start, pause, resume, stop, step, speed changes, and inspection.
- Local storage under a repo-ignored data directory.
- Completed and stopped runs remain saved for future inspection until the user deletes them.
- SQLite for run metadata.
- Parquet, JSONL, or compressed JSON for time-series data; choose the simplest reliable format available after dependencies are chosen.
- Focused tests for simulation invariants, run lifecycle, and API payload contracts.

## Explicitly Out Of Scope For MVP

- Multi-user accounts, permissions, auth, billing, teams, or tenant isolation.
- Distributed simulation workers, job queues, Kubernetes, or cloud deployment.
- Real broker integrations or real market data ingestion.
- Enterprise-scale datasets or years of many-thousand-symbol minute bars.
- Agent-based order books, matching engines, market impact, and RL environments.
- Complex plugin systems, background task orchestration frameworks, or service meshes.
- Perfect financial realism.

## Scale Targets

Design the first working version around these practical limits:

```text
stocks: 25 to 100
sectors: 5 to 11
simulated days per run: 5 to 252
live WebSocket updates: 10 to 20 per second
visible live chart points: 500 to 2,000
concurrent active runs: 1 required, 2 to 3 nice-to-have
storage: local files only
```

If performance becomes a problem, reduce default stock count, visible chart points, or live update rate before adding infrastructure.

## Architecture Bias

Prefer this simple shape:

```text
React WebUI
  -> REST commands and historical queries
  -> WebSocket live snapshots

FastAPI backend
  -> in-process RunManager
  -> simulation engine task/thread
  -> local run store
```

Do not introduce a database server, message broker, or separate simulation service unless a measured prototype bottleneck requires it.

## Data Retention

Treat generated runs as disposable experiments:

- Store run outputs locally.
- Keep saved runs inspectable independently from the live WebSocket stream.
- Add a WebUI action to delete runs once run listing exists.
- Keep metadata enough to identify config, seed, created time, status, and summary metrics.
- Do not design archival retention, backups, replication, or migrations for the MVP.

## Quality Bar

The prototype should feel coherent, not exhaustive:

- The WebUI should work end to end without needing a terminal once the dev server is running.
- Simulation outputs should be deterministic when a random seed is provided.
- A paused run should stop advancing simulated time.
- A resumed run should continue from the same simulated time.
- A stopped run should finalize cleanly and remain inspectable.
- Live charts should stay smooth by rendering snapshots, not every internal simulation step.
