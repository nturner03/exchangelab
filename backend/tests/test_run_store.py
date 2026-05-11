import sqlite3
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
    StorageMode,
)


def test_append_step_persists_sqlite_history_and_summary(tmp_path) -> None:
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

    assert (tmp_path / run_id / "history.sqlite").exists()
    loaded_metadata = store.load_metadata(run_id)
    assert loaded_metadata.storage_mode == StorageMode.FULL_MINUTE

    assert store.read_market_history(run_id) == [step.market.model_dump(mode="json")]
    assert store.read_sector_history(run_id) == [
        sector.model_dump(mode="json") for sector in step.sectors
    ]
    assert store.read_stock_history(run_id, step.stocks[0].symbol) == [step.stocks[0].model_dump(mode="json")]
    assert store.read_events(run_id) == [event.model_dump(mode="json")]

    finalized = store.finalize(
        metadata.model_copy(
            update={"status": RunStatus.STOPPED, "minute_index": step.market.minute_index}
        )
    )
    summary = store.load_summary(run_id)

    assert finalized.summary is not None
    assert summary["simulated_minutes"] == step.market.minute_index
    assert summary["stock_count"] == config.stock_count

    with sqlite3.connect(tmp_path / run_id / "history.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM market_hourly").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM market_daily").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM stock_hourly").fetchone()[0] == config.stock_count
        assert connection.execute("SELECT COUNT(*) FROM stock_daily").fetchone()[0] == config.stock_count


def test_extreme_long_mode_skips_stock_minute_rows_but_writes_stock_aggregates(tmp_path) -> None:
    config = RunConfig(seed=43, stock_count=8, simulated_days=2_521, speed=Speed.MAX, events_enabled=False)
    run_id = "run_store_extreme"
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
    store.append_step(run_id, step.market, step.sectors, step.stocks, [])
    finalized = store.finalize(
        metadata.model_copy(
            update={"status": RunStatus.STOPPED, "minute_index": step.market.minute_index}
        )
    )

    loaded_metadata = store.load_metadata(run_id)
    summary = store.load_summary(run_id)

    assert loaded_metadata.storage_mode == StorageMode.EXTREME_LONG
    assert loaded_metadata.minute_stock_history is False
    assert loaded_metadata.available_intervals == ["hour", "day"]
    assert finalized.summary is not None
    assert summary["storage_mode"] == StorageMode.EXTREME_LONG
    assert store.read_stock_history(run_id, step.stocks[0].symbol) == []
    assert store.list_stock_symbols(run_id) == [stock.symbol for stock in step.stocks]

    with sqlite3.connect(tmp_path / run_id / "history.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM stock_minute").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM market_minute").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM sector_minute").fetchone()[0] == len(step.sectors)
        assert connection.execute("SELECT COUNT(*) FROM stock_hourly").fetchone()[0] == config.stock_count
        assert connection.execute("SELECT COUNT(*) FROM stock_daily").fetchone()[0] == config.stock_count


def test_history_queries_filter_ranges_intervals_and_symbols_in_sqlite(tmp_path) -> None:
    config = RunConfig(seed=44, stock_count=8, simulated_days=1, speed=Speed.MAX, events_enabled=False)
    run_id = "run_store_query_filters"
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

    steps = [engine.step(RunStatus.RUNNING, Speed.MAX) for _ in range(65)]
    store.append_steps(
        run_id,
        [(step.market, step.sectors, step.stocks, step.events, step.regimes) for step in steps],
    )
    store.finalize(
        metadata.model_copy(update={"status": RunStatus.STOPPED, "minute_index": engine.minute_index})
    )

    market_rows = store.read_market_history(run_id, from_minute=10, to_minute=12)
    assert [row["minute_index"] for row in market_rows] == [10, 11, 12]

    five_minute_rows = store.read_market_history(run_id, interval="5m", from_minute=1, to_minute=15)
    assert [row["minute_index"] for row in five_minute_rows] == [5, 10, 15]

    hour_rows = store.read_market_history(run_id, interval="hour")
    assert len(hour_rows) == 2
    assert hour_rows[0]["minute_index"] == 60

    symbol = steps[-1].stocks[0].symbol
    stock_rows = store.read_stock_history(run_id, symbol, from_minute=63, to_minute=65)
    assert [row["symbol"] for row in stock_rows] == [symbol, symbol, symbol]
    assert [row["minute_index"] for row in stock_rows] == [63, 64, 65]


def test_capabilities_replay_frame_and_delete(tmp_path) -> None:
    config = RunConfig(seed=45, stock_count=8, simulated_days=1, speed=Speed.MAX, events_enabled=False)
    run_id = "run_store_replay_delete"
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
    steps = [engine.step(RunStatus.RUNNING, Speed.MAX) for _ in range(3)]
    store.append_steps(
        run_id,
        [(step.market, step.sectors, step.stocks, step.events, step.regimes) for step in steps],
    )

    capabilities = store.read_history_capabilities(run_id)
    assert capabilities["available_intervals"]["stocks"] == ["minute", "5m", "hour", "day"]

    symbol = steps[-1].stocks[0].symbol
    frame = store.read_replay_frame(run_id, cursor=2, interval="minute", symbols=[symbol])
    assert frame["market"]["minute_index"] == 2
    assert frame["stocks"][0]["symbol"] == symbol
    assert frame["regime"]["start_minute"] == 0

    store.delete_run(run_id)
    assert not (tmp_path / run_id).exists()
