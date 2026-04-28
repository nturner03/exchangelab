from datetime import datetime, timezone

from exchangelab.runs.store import RunStore
from exchangelab.simulation.engine import SimulationEngine
from exchangelab.simulation.models import (
    EventKind,
    EventTargetType,
    RunConfig,
    RunMetadata,
    RunStatus,
    SimulationEvent,
    Speed,
)


def test_append_step_persists_line_delimited_history_and_summary(tmp_path) -> None:
    config = RunConfig(seed=42, stock_count=8, simulated_days=1, speed=Speed.MAX, events_enabled=False)
    run_id = "run_store_rows"
    engine = SimulationEngine(run_id, config)
    now = datetime.now(timezone.utc)
    metadata = RunMetadata(
        run_id=run_id,
        config=config,
        status=RunStatus.RUNNING,
        created_at=now,
        updated_at=now,
        total_minutes=engine.total_minutes,
    )
    store = RunStore(tmp_path)
    store.create_run(metadata, engine.regime_segments)

    step = engine.step(RunStatus.RUNNING, Speed.MAX)
    event = SimulationEvent(
        id="event_001",
        kind=EventKind.NEWS,
        target_type=EventTargetType.MARKET,
        target="market",
        start_minute=step.market.minute_index,
        duration_minutes=5,
        magnitude=0.01,
        decay=0.5,
        description="Test event",
    )

    store.append_step(run_id, step.market, step.sectors, step.stocks, [event])

    assert store.read_jsonl(run_id, "market.jsonl") == [step.market.model_dump(mode="json")]
    assert store.read_jsonl(run_id, "sectors.jsonl") == [
        sector.model_dump(mode="json") for sector in step.sectors
    ]
    assert store.read_jsonl(run_id, "stocks.jsonl") == [
        stock.model_dump(mode="json") for stock in step.stocks
    ]
    assert store.read_jsonl(run_id, "events.jsonl") == [event.model_dump(mode="json")]

    finalized = store.finalize(
        metadata.model_copy(
            update={"status": RunStatus.STOPPED, "minute_index": step.market.minute_index}
        )
    )
    summary = store.load_summary(run_id)

    assert finalized.summary is not None
    assert summary["simulated_minutes"] == step.market.minute_index
    assert summary["stock_count"] == config.stock_count
