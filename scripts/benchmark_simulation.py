from __future__ import annotations

import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from exchangelab.runs.store import RunStore
from exchangelab.simulation.engine import SimulationEngine
from exchangelab.simulation.models import RunConfig, RunMetadata, RunStatus, Speed


CASES = (
    (40, 1),
    (40, 5),
    (200, 1),
    (200, 5),
)


def main() -> None:
    print("| scenario | stocks | days | simulated minutes/sec | stock updates/sec |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for stock_count, days in CASES:
        config = RunConfig(
            seed=7,
            stock_count=stock_count,
            simulated_days=days,
            speed=Speed.MAX,
            events_enabled=True,
        )
        engine_minutes_per_sec = _benchmark_engine_only(config)
        store_minutes_per_sec = _benchmark_engine_with_store(config)
        print(_row("engine only", stock_count, days, engine_minutes_per_sec))
        print(_row("engine + JSONL store", stock_count, days, store_minutes_per_sec))


def _benchmark_engine_only(config: RunConfig) -> float:
    engine = SimulationEngine(_run_id("engine", config), config)
    started_at = time.perf_counter()
    while not engine.is_complete:
        engine.step(RunStatus.RUNNING, Speed.MAX)
    return engine.total_minutes / (time.perf_counter() - started_at)


def _benchmark_engine_with_store(config: RunConfig) -> float:
    with tempfile.TemporaryDirectory(prefix="exchangelab-benchmark-") as tmp_dir:
        run_id = _run_id("store", config)
        engine = SimulationEngine(run_id, config)
        store = RunStore(Path(tmp_dir))
        now = datetime.now(timezone.utc)
        store.create_run(
            RunMetadata(
                run_id=run_id,
                config=config,
                status=RunStatus.RUNNING,
                created_at=now,
                updated_at=now,
                total_minutes=engine.total_minutes,
            ),
            engine.regime_segments,
        )

        started_at = time.perf_counter()
        while not engine.is_complete:
            step = engine.step(RunStatus.RUNNING, Speed.MAX)
            store.append_step(run_id, step.market, step.sectors, step.stocks, step.events)
        return engine.total_minutes / (time.perf_counter() - started_at)


def _run_id(prefix: str, config: RunConfig) -> str:
    return f"{prefix}_{config.stock_count}_{config.simulated_days}"


def _row(scenario: str, stock_count: int, days: int, minutes_per_sec: float) -> str:
    stock_updates_per_sec = minutes_per_sec * stock_count
    return (
        f"| {scenario} | {stock_count} | {days} | "
        f"{minutes_per_sec:,.0f} | {stock_updates_per_sec:,.0f} |"
    )


if __name__ == "__main__":
    main()
