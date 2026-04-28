from __future__ import annotations

import math
from dataclasses import dataclass, field
from heapq import nlargest, nsmallest
from random import Random

from exchangelab.simulation.clock import TradingClock
from exchangelab.simulation.events import EventCalendar
from exchangelab.simulation.models import (
    EventTargetType,
    MarketPoint,
    MarketSnapshot,
    RegimeSegment,
    RunConfig,
    RunStatus,
    SectorPoint,
    SimulationEvent,
    Speed,
    StockPoint,
    WatchlistPoint,
)
from exchangelab.simulation.regimes import REGIME_PARAMS, RegimeEngine

SECTORS = (
    "Technology",
    "Healthcare",
    "Financials",
    "Industrials",
    "Consumer",
    "Energy",
    "Utilities",
)

MINUTES_PER_YEAR = 252 * TradingClock.minutes_per_day


@dataclass
class StockState:
    symbol: str
    sector: str
    price: float
    initial_price: float
    previous_close: float
    market_beta: float
    sector_beta: float
    drift_annual: float
    volatility_annual: float
    baseline_volume: int
    last_volume: int = 0


@dataclass
class EngineStep:
    snapshot: MarketSnapshot
    market: MarketPoint
    sectors: list[SectorPoint]
    stocks: list[StockPoint]
    events: list[SimulationEvent]
    regimes: list[RegimeSegment] = field(default_factory=list)


class SimulationEngine:
    def __init__(self, run_id: str, config: RunConfig) -> None:
        self.run_id = run_id
        self.config = config
        self.clock = TradingClock()
        self.rng = Random(config.seed)
        self.total_minutes = config.simulated_days * self.clock.minutes_per_day
        self.minute_index = 0
        self.market_index = 100.0
        self.market_open_index = self.market_index
        self.market_volatility = 0.0
        self.regime_engine = RegimeEngine(config.starting_regime, config.seed)
        self.current_regime = self.regime_engine.current_name
        self.regime_segments = [self.regime_engine.current_segment]
        self.event_calendar = EventCalendar(config.events_enabled, Random(config.seed + 10_003))
        self.recent_events: list[SimulationEvent] = []
        self.sector_indices = {sector: 100.0 for sector in SECTORS}
        self.sector_open_indices = dict(self.sector_indices)
        self.stocks = self._build_stocks()
        self.latest_snapshot = self._empty_snapshot(RunStatus.CREATED, config.speed)

    @property
    def is_complete(self) -> bool:
        return self.minute_index >= self.total_minutes

    def step(self, status: RunStatus = RunStatus.RUNNING, speed: Speed | None = None) -> EngineStep:
        if self.is_complete:
            return EngineStep(
                snapshot=self.latest_snapshot.model_copy(update={"status": RunStatus.COMPLETED}),
                market=self.latest_snapshot.market,
                sectors=self.latest_snapshot.sectors,
                stocks=[],
                events=[],
            )

        regime_changes: list[RegimeSegment] = []
        if self.clock.minute_in_day(self.minute_index) == 0:
            if self.minute_index > 0:
                regime_changes = self.regime_engine.maybe_transition(self.minute_index)
                self.current_regime = self.regime_engine.current_name
                self._record_regime_changes(regime_changes)
            self.market_open_index = self.market_index
            self.sector_open_indices = dict(self.sector_indices)
            for stock in self.stocks:
                stock.previous_close = stock.price

        sim_time = self.clock.timestamp_for_minute(self.minute_index)
        day_index = self.clock.day_index_for_minute(self.minute_index)
        drift_multiplier, volatility_multiplier = REGIME_PARAMS[self.current_regime]
        stock_refs = [(stock.symbol, stock.sector) for stock in self.stocks]
        starting_events = self.event_calendar.maybe_generate(
            self.minute_index,
            SECTORS,
            stock_refs,
            self.current_regime,
        )
        self.recent_events = (starting_events + self.recent_events)[:10]

        base_market_drift = 0.08 / MINUTES_PER_YEAR
        base_market_vol = 0.16 / math.sqrt(MINUTES_PER_YEAR)
        market_event_volatility = self.event_calendar.active_volatility_multiplier(
            EventTargetType.MARKET,
            "market",
            self.minute_index,
        )
        market_return = (
            base_market_drift * drift_multiplier
            + base_market_vol
            * volatility_multiplier
            * market_event_volatility
            * self.rng.gauss(0.0, 1.0)
            + self.event_calendar.active_impact(EventTargetType.MARKET, "market", self.minute_index)
        )
        self.market_index = max(0.01, self.market_index * math.exp(market_return))
        self.market_volatility = abs(market_return) * math.sqrt(MINUTES_PER_YEAR)

        sector_points: list[SectorPoint] = []
        sector_returns: dict[str, float] = {}
        sector_vol = 0.09 / math.sqrt(MINUTES_PER_YEAR)
        for sector in SECTORS:
            sector_event_volatility = market_event_volatility * self.event_calendar.active_volatility_multiplier(
                EventTargetType.SECTOR,
                sector,
                self.minute_index,
            )
            sector_noise = (
                sector_vol
                * volatility_multiplier
                * sector_event_volatility
                * self.rng.gauss(0.0, 1.0)
            )
            event_return = self.event_calendar.active_impact(EventTargetType.SECTOR, sector, self.minute_index)
            sector_return = 0.72 * market_return + sector_noise + event_return
            sector_returns[sector] = sector_return
            self.sector_indices[sector] = max(0.01, self.sector_indices[sector] * math.exp(sector_return))
            sector_points.append(
                SectorPoint(
                    sim_time=sim_time,
                    minute_index=self.minute_index + 1,
                    day_index=day_index,
                    name=sector,
                    index=self.sector_indices[sector],
                    return_day=(self.sector_indices[sector] / self.sector_open_indices[sector]) - 1.0,
                    return_total=(self.sector_indices[sector] / 100.0) - 1.0,
                    volatility=abs(sector_return) * math.sqrt(MINUTES_PER_YEAR),
                    volume=0,
                )
            )

        stock_points: list[StockPoint] = []
        sector_volume = {sector: 0 for sector in SECTORS}
        for stock in self.stocks:
            stock_vol = stock.volatility_annual / math.sqrt(MINUTES_PER_YEAR)
            stock_event_volatility = (
                market_event_volatility
                * self.event_calendar.active_volatility_multiplier(
                    EventTargetType.SECTOR,
                    stock.sector,
                    self.minute_index,
                )
                * self.event_calendar.active_volatility_multiplier(
                    EventTargetType.STOCK,
                    stock.symbol,
                    self.minute_index,
                )
            )
            stock_return = (
                stock.drift_annual / MINUTES_PER_YEAR
                + stock.market_beta * market_return
                + stock.sector_beta * sector_returns[stock.sector]
                + stock_vol * volatility_multiplier * stock_event_volatility * self.rng.gauss(0.0, 1.0)
                + self.event_calendar.active_impact(EventTargetType.STOCK, stock.symbol, self.minute_index)
            )
            stock.price = max(0.01, stock.price * math.exp(stock_return))
            activity = 0.6 + min(4.0, abs(stock_return) * 800.0) + self.rng.random() * 0.8
            volume_multiplier = (
                self.event_calendar.active_volume_multiplier(EventTargetType.MARKET, "market", self.minute_index)
                * self.event_calendar.active_volume_multiplier(EventTargetType.SECTOR, stock.sector, self.minute_index)
                * self.event_calendar.active_volume_multiplier(EventTargetType.STOCK, stock.symbol, self.minute_index)
            )
            stock.last_volume = max(1, int(stock.baseline_volume * activity * volume_multiplier))
            sector_volume[stock.sector] += stock.last_volume
            stock_points.append(
                StockPoint(
                    sim_time=sim_time,
                    minute_index=self.minute_index + 1,
                    day_index=day_index,
                    symbol=stock.symbol,
                    sector=stock.sector,
                    price=stock.price,
                    return_day=(stock.price / stock.previous_close) - 1.0,
                    return_total=(stock.price / stock.initial_price) - 1.0,
                    volume=stock.last_volume,
                )
            )

        enriched_sector_points = [
            point.model_copy(update={"volume": sector_volume[point.name]}) for point in sector_points
        ]
        market_volume = sum(sector_volume.values())
        market_point = MarketPoint(
            sim_time=sim_time,
            minute_index=self.minute_index + 1,
            day_index=day_index,
            index=self.market_index,
            return_day=(self.market_index / self.market_open_index) - 1.0,
            return_total=(self.market_index / 100.0) - 1.0,
            volatility=self.market_volatility,
            volume=market_volume,
        )
        snapshot = self._snapshot(status, speed or self.config.speed, market_point, enriched_sector_points, stock_points)
        self.minute_index += 1
        self.latest_snapshot = snapshot
        return EngineStep(
            snapshot=snapshot,
            market=market_point,
            sectors=enriched_sector_points,
            stocks=stock_points,
            events=starting_events,
            regimes=regime_changes,
        )

    def close_open_regime(self) -> RegimeSegment | None:
        closed = self.regime_engine.close_current(self.minute_index)
        if closed:
            self._record_regime_changes([closed])
            self.current_regime = self.regime_engine.current_name
        return closed

    def set_snapshot_status(self, status: RunStatus, speed: Speed) -> MarketSnapshot:
        self.latest_snapshot = self.latest_snapshot.model_copy(update={"status": status, "speed": speed})
        return self.latest_snapshot

    def _build_stocks(self) -> list[StockState]:
        stocks: list[StockState] = []
        for index in range(self.config.stock_count):
            sector = SECTORS[index % len(SECTORS)]
            price = self.rng.uniform(25.0, 180.0)
            stocks.append(
                StockState(
                    symbol=f"SYN{index + 1:03d}",
                    sector=sector,
                    price=price,
                    initial_price=price,
                    previous_close=price,
                    market_beta=self.rng.uniform(0.75, 1.35),
                    sector_beta=self.rng.uniform(0.2, 0.8),
                    drift_annual=self.rng.uniform(0.02, 0.15),
                    volatility_annual=self.rng.uniform(0.18, 0.45),
                    baseline_volume=self.rng.randint(6_000, 80_000),
                )
            )
        return stocks

    def _empty_snapshot(self, status: RunStatus, speed: Speed) -> MarketSnapshot:
        return MarketSnapshot(
            run_id=self.run_id,
            status=status,
            speed=speed,
            sim_time=None,
            minute_index=self.minute_index,
            day_index=0,
            regime=self.current_regime,
            market=None,
            sectors=[],
            watchlist=[],
            top_gainers=[],
            top_losers=[],
            recent_events=[],
        )

    def _record_regime_changes(self, changes: list[RegimeSegment]) -> None:
        for change in changes:
            for index, existing in enumerate(self.regime_segments):
                if existing.start_minute == change.start_minute:
                    self.regime_segments[index] = change
                    break
            else:
                self.regime_segments.append(change)

    def _snapshot(
        self,
        status: RunStatus,
        speed: Speed,
        market: MarketPoint,
        sectors: list[SectorPoint],
        stocks: list[StockPoint],
    ) -> MarketSnapshot:
        top_gainer_points = nlargest(5, stocks, key=lambda point: point.return_day)
        top_loser_points = nsmallest(5, stocks, key=lambda point: point.return_day)
        watchlist = [
            WatchlistPoint(symbol=point.symbol, price=point.price, return_day=point.return_day, volume=point.volume)
            for point in stocks[: min(6, len(stocks))]
        ]
        top_gainers = [
            WatchlistPoint(symbol=point.symbol, price=point.price, return_day=point.return_day, volume=point.volume)
            for point in top_gainer_points
        ]
        top_losers = [
            WatchlistPoint(symbol=point.symbol, price=point.price, return_day=point.return_day, volume=point.volume)
            for point in top_loser_points
        ]
        return MarketSnapshot(
            run_id=self.run_id,
            status=status,
            speed=speed,
            sim_time=market.sim_time,
            minute_index=market.minute_index,
            day_index=market.day_index,
            regime=self.current_regime,
            market=market,
            sectors=sectors,
            watchlist=watchlist,
            top_gainers=top_gainers,
            top_losers=top_losers,
            recent_events=self.recent_events,
        )
