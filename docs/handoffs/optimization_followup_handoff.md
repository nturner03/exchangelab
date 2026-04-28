# ExchangeLab Optimization Follow-up Handoff

This report evaluates whether ExchangeLab should continue from the completed JSONL batching work into the next proposed optimizations: Pydantic/internal-state refactoring and live snapshot cadence decoupling.

## Recommendation

Do not move directly into a full Pydantic/internal-state refactor for the MVP path.

The latest benchmark shows the original bottleneck was addressed successfully. Persisted throughput is now high enough for the documented personal-prototype scale, and the remaining performance costs are spread across engine math, random generation, Pydantic model construction, Pydantic JSON serialization, and file I/O. A broad internal representation rewrite would be invasive relative to the likely near-term payoff.

It is worth continuing only with targeted, measured optimizations if faster max-speed historical runs are still a priority. The next best candidate is live snapshot decoupling, but only if implemented narrowly: persist every simulated minute, while constructing full `MarketSnapshot` objects less often during automatic fast/max runs. This is lower risk than rewriting all hot-loop history objects and directly addresses work the frontend cannot consume.

## Current Optimized Baseline

Command:

```text
uv run python scripts/benchmark_simulation.py
```

Most recent local results after batched JSONL writes, Pydantic direct JSON serialization, and top-k snapshot selection:

| Scenario | Throughput |
| --- | ---: |
| Engine only, 40 stocks, 1 day | about 5,582 simulated minutes/sec |
| Engine plus JSONL store, 40 stocks, 1 day | about 2,627 simulated minutes/sec |
| Engine only, 40 stocks, 5 days | about 5,519 simulated minutes/sec |
| Engine plus JSONL store, 40 stocks, 5 days | about 2,627 simulated minutes/sec |
| Engine only, 200 stocks, 1 day | about 1,604 simulated minutes/sec |
| Engine plus JSONL store, 200 stocks, 1 day | about 916 simulated minutes/sec |
| Engine only, 200 stocks, 5 days | about 1,612 simulated minutes/sec |
| Engine plus JSONL store, 200 stocks, 5 days | about 906 simulated minutes/sec |

The 200-stock persisted path improved from roughly 146 simulated minutes/sec before storage optimization to roughly 900 simulated minutes/sec after. That is about a 6x improvement for the largest currently allowed stock universe.

At 200 stocks, 1 simulated trading day is 390 minutes. At roughly 900 persisted simulated minutes/sec, a 1-day max-speed run takes about 0.4 seconds of backend simulation/persistence time, and a full 252-day run would be roughly 1.8 minutes before frontend/API overhead.

## Fresh Profile Notes

A local `cProfile` pass on 200 stocks for 1 simulated day produced these directional results.

Engine-only profile:

| Area | Cumulative time |
| --- | ---: |
| Total engine-only run | about 0.646 sec |
| `SimulationEngine.step` | about 0.636 sec |
| Pydantic model construction and validation | about 0.113 sec |
| Random Gaussian generation | about 0.085 sec |
| `_snapshot` | about 0.055 sec |
| `heapq.nlargest` + `heapq.nsmallest` | about 0.044 sec |

Engine plus store profile:

| Area | Cumulative time |
| --- | ---: |
| Total persisted run | about 0.933 sec |
| `SimulationEngine.step` | about 0.649 sec |
| `RunStore.append_step` | about 0.267 sec |
| `model_dump_json` / Pydantic JSON serialization | about 0.150 sec |
| Pydantic model construction and validation | about 0.117 sec |
| `_append_jsonl_many` and file opening/writing | about 0.070 sec |
| `_snapshot` | about 0.057 sec |

Interpretation:

- Storage is no longer an order-of-magnitude bottleneck.
- Pydantic is visible, but not isolated to one low-risk seam.
- Snapshot construction is a measurable cost, but not the dominant cost.
- Random generation and scalar stock-loop math remain unavoidable under the current scalar engine design.

## Pydantic/Internal-State Refactor Decision

Recommendation: defer for now.

Reasons:

- Current throughput is acceptable for the MVP scale described in `docs/personal_prototype_scope.md`.
- The refactor would touch the simulation engine, run store, summaries, API schemas, WebSocket payloads, and tests.
- The likely gain at current caps is moderate, not transformational, because stock-loop math and RNG still remain.
- Deterministic seeded behavior and response schema compatibility would need careful re-baselining.

When it becomes worth doing:

- 200-stock, 252-day persisted runs need to complete in seconds rather than around a minute or two.
- The stock cap rises significantly above 200.
- The product adds batch backtesting, Monte Carlo sweeps, or many concurrent runs.
- Profiling after snapshot decoupling still shows Pydantic construction and serialization as the main remaining bottleneck.

If a future agent does this refactor, keep it incremental:

1. Introduce lightweight internal history row dataclasses or typed dicts behind the existing public schemas.
2. Preserve `backend/exchangelab/simulation/models.py` as the API/WebSocket schema surface.
3. Convert to Pydantic only at REST/WebSocket boundaries and where tests explicitly expect schema objects.
4. Keep persisted JSONL row keys and value shapes unchanged.
5. Add deterministic golden-output tests before changing internals.

## Live Snapshot Cadence Decision

Recommendation: worth considering as the next optimization, but keep it narrow.

Current state:

- `backend/exchangelab/api/websocket.py` already sends snapshots on a wall-clock loop with `asyncio.sleep(0.075)`, roughly 13 Hz.
- `backend/exchangelab/runs/manager.py` advances up to 50 simulated minutes per loop at `Speed.MAX`.
- `SimulationEngine.step` still constructs a full `MarketSnapshot` for every simulated minute, even though the WebSocket can only send a small fraction of those snapshots at max speed.

Recommended direction:

- Continue persisting every simulated minute.
- Preserve `RunManager.step` behavior for manual paused stepping; manual steps should still return an immediate snapshot.
- During automatic running, allow `SimulationEngine.step` to skip full snapshot construction on most internal minutes.
- Ensure `latest_snapshot` is updated at least once per run-loop tick, on status changes, and on terminal completion.
- Keep terminal snapshots correct for completed, stopped, and failed runs.

Possible implementation shape:

```text
SimulationEngine.step(status, speed, build_snapshot=True)
```

or:

```text
SimulationEngine.step_history(...)
SimulationEngine.build_snapshot(...)
```

The first option is a smaller patch. The second option is cleaner if a later Pydantic refactor is expected.

Acceptance criteria:

- Historical JSONL files still contain every simulated minute.
- Manual `POST /api/runs/{run_id}/step` still advances exactly one minute and returns a snapshot.
- `RunManager.latest_snapshot(run_id)` reaches terminal status for completed and stopped runs.
- WebSocket payload shape does not change.
- Backend tests cover max-speed completion and terminal latest snapshot.
- Benchmark shows a measurable gain before proceeding further.

## Suggested Next-Agent Plan

1. Re-run `uv run pytest backend/tests`.
2. Re-run `uv run python scripts/benchmark_simulation.py` and record the local baseline.
3. Add a small benchmark mode or profiling snippet to estimate the upper bound of skipping per-minute snapshot construction.
4. Implement narrow snapshot cadence decoupling in the engine/run manager.
5. Add tests for manual step snapshots, max-speed persisted minute counts, and terminal latest snapshot status.
6. Run tests and benchmark again.
7. Only consider the Pydantic/internal-state refactor if the profile still shows it as the dominant remaining blocker for a concrete target workload.

## Guardrails

- Do not change REST or WebSocket response schemas while optimizing internals.
- Do not drop persisted minute history to make live views faster.
- Do not make the live chart buffer the source of truth for saved-run analysis.
- Do not change deterministic seeded results unless tests are intentionally re-baselined and the reason is documented.
- Do not add GPU, NumPy, Parquet, or new storage dependencies for this optimization phase.
