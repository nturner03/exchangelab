from datetime import datetime
from random import Random

from exchangelab.simulation.events import EventCalendar
from exchangelab.simulation.engine import SimulationEngine
from exchangelab.simulation.models import (
    EventKind,
    EventTargetType,
    RegimeName,
    MarketPoint,
    RunConfig,
    RunStatus,
    Speed,
    StockPoint,
)
from exchangelab.simulation.regimes import RegimeEngine


def test_seeded_engine_produces_repeatable_snapshots() -> None:
    config = RunConfig(seed=123, stock_count=12, simulated_days=1, speed=Speed.MAX)
    engine_a = SimulationEngine("run_a", config)
    engine_b = SimulationEngine("run_b", config)

    points_a = [engine_a.step(RunStatus.RUNNING, Speed.MAX).market for _ in range(10)]
    points_b = [engine_b.step(RunStatus.RUNNING, Speed.MAX).market for _ in range(10)]

    assert [round(point.index, 8) for point in points_a] == [round(point.index, 8) for point in points_b]
    assert [point.volume for point in points_a] == [point.volume for point in points_b]


def test_seeded_event_generation_is_repeatable_and_can_be_disabled() -> None:
    sectors = ["Technology", "Healthcare"]
    stocks = [("SYN001", "Technology"), ("SYN002", "Healthcare")]
    calendar_a = EventCalendar(True, Random(99))
    calendar_b = EventCalendar(True, Random(99))
    disabled = EventCalendar(False, Random(99))

    events_a = [
        event.model_dump(mode="json")
        for minute in range(40)
        for event in calendar_a.maybe_generate(minute, sectors, stocks, RegimeName.NORMAL)
    ]
    events_b = [
        event.model_dump(mode="json")
        for minute in range(40)
        for event in calendar_b.maybe_generate(minute, sectors, stocks, RegimeName.NORMAL)
    ]
    events_disabled = [
        event
        for minute in range(40)
        for event in disabled.maybe_generate(minute, sectors, stocks, RegimeName.NORMAL)
    ]

    assert events_a == events_b
    assert events_a
    assert events_disabled == []
    assert disabled.active_impact(EventTargetType.MARKET, "market", 30) == 0.0
    assert disabled.active_volume_multiplier(EventTargetType.MARKET, "market", 30) == 1.0


def test_active_event_impact_decays_and_expires() -> None:
    calendar = EventCalendar(True, Random(10))
    event = calendar.add_placeholder(
        EventKind.NEWS,
        EventTargetType.MARKET,
        "market",
        start_minute=5,
        duration_minutes=4,
        magnitude=0.01,
        description="Test shock",
    )

    assert calendar.active_impact(EventTargetType.MARKET, "market", 4) == 0.0
    assert calendar.active_impact(EventTargetType.MARKET, "market", 5) == event.magnitude
    assert 0.0 < calendar.active_impact(EventTargetType.MARKET, "market", 7) < event.magnitude
    assert calendar.active_impact(EventTargetType.MARKET, "market", 9) == 0.0


def test_market_event_changes_market_return_path() -> None:
    enabled = RunConfig(seed=123, stock_count=12, simulated_days=1, speed=Speed.MAX, events_enabled=True)
    disabled = enabled.model_copy(update={"events_enabled": False})
    engine_enabled = SimulationEngine("enabled", enabled)
    engine_disabled = SimulationEngine("disabled", disabled)

    enabled_points = [engine_enabled.step(RunStatus.RUNNING, Speed.MAX).market for _ in range(40)]
    disabled_points = [engine_disabled.step(RunStatus.RUNNING, Speed.MAX).market for _ in range(40)]

    assert engine_enabled.event_calendar.events
    assert enabled_points[-1].index != disabled_points[-1].index


def test_sector_event_affects_target_sector_most_directly() -> None:
    config = RunConfig(seed=12, stock_count=14, simulated_days=1, speed=Speed.MAX, events_enabled=True)
    engine = SimulationEngine("sector_event", config)
    engine.event_calendar.add_placeholder(
        EventKind.SECTOR_SHOCK,
        EventTargetType.SECTOR,
        "Technology",
        start_minute=0,
        duration_minutes=1,
        magnitude=0.05,
        description="Technology shock",
    )

    step = engine.step(RunStatus.RUNNING, Speed.MAX)
    technology = next(sector for sector in step.sectors if sector.name == "Technology")
    others = [sector for sector in step.sectors if sector.name != "Technology"]

    assert technology.return_total > max(sector.return_total for sector in others)


def test_regime_transitions_follow_allowed_states() -> None:
    regime_engine = RegimeEngine(
        RegimeName.NORMAL,
        seed=1,
        transition_table={
            RegimeName.NORMAL: [(RegimeName.BOOM, 1.0)],
            RegimeName.BOOM: [(RegimeName.CRASH, 1.0)],
        },
    )

    first = regime_engine.maybe_transition(390)
    second = regime_engine.maybe_transition(780)

    assert [segment.name for segment in first] == [RegimeName.NORMAL, RegimeName.BOOM]
    assert first[0].end_minute == 390
    assert first[1].start_minute == 390
    assert [segment.name for segment in second] == [RegimeName.BOOM, RegimeName.CRASH]


def test_prices_remain_positive_and_history_shapes_match_minutes() -> None:
    config = RunConfig(seed=321, stock_count=15, simulated_days=1, speed=Speed.MAX)
    engine = SimulationEngine("run_prices", config)

    steps = [engine.step(RunStatus.RUNNING, Speed.MAX) for _ in range(25)]

    assert engine.minute_index == 25
    assert len(steps) == 25
    assert all(step.market.index > 0 for step in steps)
    assert all(stock.price > 0 for step in steps for stock in step.stocks)
    assert all(len(step.stocks) == config.stock_count for step in steps)
    assert all(step.snapshot.market is not None for step in steps)
    assert all(not hasattr(step.snapshot, "stocks") for step in steps)


def test_snapshot_top_gainers_and_losers_match_sorted_semantics() -> None:
    config = RunConfig(seed=123, stock_count=12, simulated_days=1, speed=Speed.MAX)
    engine = SimulationEngine("run_top_k", config)
    sim_time = datetime(2035, 1, 2, 9, 30)
    market = MarketPoint(
        sim_time=sim_time,
        minute_index=1,
        day_index=0,
        index=100.0,
        return_day=0.0,
        return_total=0.0,
        volatility=0.0,
        volume=1_000,
    )
    stocks = [
        StockPoint(
            sim_time=sim_time,
            minute_index=1,
            day_index=0,
            symbol=f"SYN{index:03d}",
            sector="Technology",
            price=100.0 + index,
            return_day=return_day,
            return_total=return_day,
            volume=1_000 + index,
        )
        for index, return_day in enumerate(
            [0.01, -0.04, 0.03, 0.02, -0.01, 0.05, -0.03, 0.04, -0.02, 0.00, 0.06, -0.05],
            start=1,
        )
    ]

    snapshot = engine._snapshot(RunStatus.RUNNING, Speed.MAX, market, [], stocks)

    sorted_stocks = sorted(stocks, key=lambda stock: stock.return_day, reverse=True)
    assert [point.symbol for point in snapshot.top_gainers] == [
        stock.symbol for stock in sorted_stocks[:5]
    ]
    assert [point.symbol for point in snapshot.top_losers] == [
        stock.symbol for stock in sorted(stocks, key=lambda stock: stock.return_day)[:5]
    ]
