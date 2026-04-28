# ExchangeLab Optimization Handoff

This document summarizes a read-only feasibility pass on simulation performance. No application code was changed during the investigation.

## Summary

The current simulation is not primarily limited by price math. For the existing prototype scale, the biggest measured bottleneck is JSONL persistence: each simulated minute writes market, sector, stock, and event rows with many separate open/write/close operations.

GPU acceleration is technically possible on the local machine, but it is not the right first optimization. The current workload is dominated by Python object creation, Pydantic model validation/serialization, and file I/O. A GPU would only help after the engine is redesigned around larger array batches and after persistence is decoupled from per-row writes.

## Current Hardware Observation

Local machine observed during the investigation:

- CPU: Intel Core i7-9700K, 8 cores.
- GPU: NVIDIA GeForce RTX 3070, 8 GB VRAM.
- CUDA driver reported by `nvidia-smi`: CUDA 13.0.
- No NumPy/CuPy/PyTorch/JAX/Numba/orjson/pyarrow/polars packages were installed in the project environment at investigation time.

Treat these as local observations, not project assumptions.

## Relevant Files

- `backend/exchangelab/simulation/engine.py`
  - Main hot loop is `SimulationEngine.step`.
  - Per minute, it calculates market return, sector returns, stock returns, volume, Pydantic history points, and live snapshot data.
- `backend/exchangelab/runs/manager.py`
  - `_run_loop` calls `engine.step` and immediately persists every step.
  - `SPEED_STEPS_PER_TICK` controls batching at the run-loop level, but storage is still performed step-by-step.
- `backend/exchangelab/runs/store.py`
  - `append_step` writes each market row, each sector row, each stock row, and each event row.
  - `_append_jsonl` opens and closes the target file for every single row.
- `backend/exchangelab/analytics/metrics.py`
  - Reads persisted JSONL rows to summarize terminal runs.

## Benchmark Findings

Benchmarks were run against the current code with a simple Python harness using `SimulationEngine` directly and then using `RunStore.append_step`.

Measured throughput:

| Scenario | Throughput |
| --- | ---: |
| Engine only, 40 stocks, 1 day | about 5,887 simulated minutes/sec |
| Engine only, 40 stocks, 5 days | about 5,921 simulated minutes/sec |
| Engine only, 200 stocks, 1 day | about 1,668 simulated minutes/sec |
| Engine only, 200 stocks, 5 days | about 1,655 simulated minutes/sec |
| Engine plus JSONL store, 40 stocks, 1 day | about 587 simulated minutes/sec |
| Engine plus JSONL store, 200 stocks, 1 day | about 142 simulated minutes/sec |

The persisted path is roughly an order of magnitude slower than engine-only execution for these cases.

For 1 simulated day with 200 stocks, each run performs roughly:

```text
390 minutes * (1 market row + 7 sector rows + 200 stock rows) = 81,120 row appends
```

The current storage implementation opens and closes files for each append. Profiling showed `RunStore.append_step` and `_append_jsonl` dominating persisted runtime, with file opening/path handling and JSON serialization taking much more cumulative time than `engine.step`.

## Engine-Only Profile Notes

Within `SimulationEngine.step`, the largest costs are:

- Stock loop calculations for each stock each minute.
- Pydantic model construction and validation for `MarketPoint`, `SectorPoint`, `StockPoint`, and `MarketSnapshot`.
- Random number generation through `random.Random.gauss`.
- Full sorting of all stock points every minute to produce top gainers and top losers.
- Repeated scalar math calls such as `sqrt`, `exp`, `abs`, and `max`.

This is acceptable for the current prototype limits, but it is not optimized for high-throughput backtests or large universes.

## GPU Feasibility

GPU acceleration is possible in theory, but it should be deferred.

Reasons:

- The current engine is scalar Python, not array-oriented.
- The current hot persisted path is file I/O and serialization, which a GPU will not improve.
- The stock universe is currently capped at 200 stocks in `RunConfig`, which is too small to reliably amortize CPU-to-GPU transfer overhead.
- Deterministic replay would need careful handling if switching random generation from Python `random.Random` to a GPU or vectorized RNG.
- A GPU implementation would add dependency, packaging, and fallback complexity.

GPU or array acceleration becomes more reasonable if ExchangeLab later needs thousands of stocks, many concurrent runs, Monte Carlo batches, or offline backtesting where large matrix operations can be done in chunks.

## Best Optimization Path

### 1. Batch JSONL writes or keep file handles open

This is the highest-value first change.

Current issue:

- `RunStore.append_step` calls `_append_jsonl` once per row.
- `_append_jsonl` opens the file, serializes one row, writes it, and closes the file.

Recommended implementation direction:

- Add a batch write method that writes all rows for a file in one open call.
- For each simulation step, write:
  - one market row to `market.jsonl`;
  - all sector rows in one append to `sectors.jsonl`;
  - all stock rows in one append to `stocks.jsonl`;
  - all event rows in one append to `events.jsonl`.
- Keep the public storage contract stable if possible: `RunStore.append_step(run_id, market, sectors, stocks, events)`.
- Replace `_append_jsonl` row-by-row use inside `append_step` with a private `_append_jsonl_many`.

Expected effect:

- Large reduction in file open/close overhead.
- Lowest-risk performance win because persisted file shape can remain unchanged.

Tests to update or add:

- Existing run manager lifecycle tests should still pass.
- Add or extend a store-focused test that confirms `market.jsonl`, `sectors.jsonl`, `stocks.jsonl`, and `events.jsonl` contain the same rows after append.
- Confirm terminal summaries still read persisted history correctly.

Acceptance criteria:

- No API or frontend contract change.
- Existing JSONL files remain line-delimited JSON.
- Throughput for `engine + JSONL store` improves meaningfully for 200-stock runs.

### 2. Reduce Pydantic object creation in the hot loop

Current issue:

- Every simulated minute creates many Pydantic model instances.
- Pydantic is valuable at boundaries, but expensive inside the tight loop.

Recommended implementation direction:

- Keep internal engine state and history rows as lightweight dataclasses, typed dicts, or plain dicts.
- Convert to Pydantic only at API/WebSocket boundaries and when returning public schemas.
- Preserve current response schemas in `backend/exchangelab/simulation/models.py`.

Risk:

- This is more invasive than batching storage writes.
- It can break type assumptions in `RunStore`, summaries, and frontend payloads if done too broadly.

Tests to update or add:

- Engine deterministic snapshot tests.
- Run lifecycle persistence tests.
- Snapshot payload tests to ensure API shape remains unchanged.

Acceptance criteria:

- Same deterministic results for seeded runs, or an explicitly documented deterministic change.
- Same REST/WebSocket schema.
- Lower engine-only profile time for 200-stock runs.

### 3. Avoid full sort for top and bottom 5

Current issue:

- `_snapshot` sorts every stock point each minute to produce top gainers and losers.
- For current limits this is not the main bottleneck, but it scales poorly.

Recommended implementation direction:

- Replace full sort with `heapq.nlargest(5, stocks, key=...)` and `heapq.nsmallest(5, stocks, key=...)`.
- Keep output order deterministic.

Risk:

- Low, but verify ordering and ties.

Tests to add:

- Unit test `_snapshot` or a small helper if extracted, confirming top gainers and losers match sorted behavior.

Acceptance criteria:

- Same displayed top/bottom stock semantics.
- Lower cost for larger stock counts.

### 4. Decouple live snapshot frequency from simulated minute frequency

Current issue:

- At `max` speed, the engine may produce more snapshots than the frontend can use.
- The docs say the live WebSocket should send lightweight snapshots and skip stale updates when needed.

Recommended implementation direction:

- Continue persisting all simulated minutes.
- Update `latest_snapshot` less frequently during fast/max runs, or publish at a fixed wall-clock cadence.
- Ensure terminal snapshots are always published.

Risk:

- The live dashboard may appear less granular during high-speed runs, but it should be smoother and cheaper.

Tests to add:

- A run still persists every minute.
- WebSocket/latest snapshot reaches terminal status.

Acceptance criteria:

- Historical analysis remains complete.
- Live UI remains responsive and shows terminal completion.

### 5. Consider NumPy vectorization before GPU

This is a later step if larger stock universes or batch simulations become important.

Recommended implementation direction:

- Store stock properties in arrays:
  - prices;
  - initial prices;
  - previous closes;
  - market betas;
  - sector betas;
  - drift;
  - volatility;
  - baseline volume;
  - sector index mapping.
- Generate random shocks in arrays.
- Compute all stock returns and prices with vectorized operations.
- Convert only selected outputs to schema objects or JSON rows.

Risk:

- Changes deterministic behavior unless RNG compatibility is deliberately managed.
- Adds a new dependency and a more complex engine state representation.

Acceptance criteria:

- Clear benchmark win at target stock counts.
- Deterministic behavior is either preserved or intentionally re-baselined in tests.

## Suggested Implementation Order For Next Agent

1. Re-run the benchmark harness or create a small committed benchmark script under `scripts/` or `backend/tests/perf/` if the project wants repeatable local performance checks.
2. Implement batched JSONL writes in `RunStore` without changing file formats.
3. Run backend tests and manually test a max-speed run from the WebUI.
4. Compare before/after throughput for `engine + JSONL store`, especially 200 stocks for 1 simulated day.
5. If storage is no longer dominant, profile again before touching engine internals.
6. Only then consider Pydantic reduction, top-k selection, or array/vectorized compute.

## Suggested Benchmark Command

The investigation used an ad hoc `uv run python` script. A future agent can formalize it, but the core comparison should measure:

- engine-only runtime;
- engine plus `RunStore.append_step`;
- 40-stock and 200-stock runs;
- 1-day and 5-day runs;
- throughput in simulated minutes/sec and stock updates/sec.

Keep benchmark output out of normal tests unless marked optional, because performance numbers vary by machine.

## Optimization Guardrails

- Do not change API schemas while optimizing internals.
- Do not break deterministic seeded runs without explicitly updating tests and documenting why.
- Do not make the live chart buffer the source of truth for saved-run analysis.
- Keep completed and stopped runs persisted and inspectable.
- Re-profile after each phase. The next bottleneck will likely move after batched writes.
