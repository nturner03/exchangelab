from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class RunStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    COMPLETED = "completed"
    FAILED = "failed"


class Speed(StrEnum):
    ONE_X = "1x"
    TEN_X = "10x"
    HUNDRED_X = "100x"
    MAX = "max"


class StorageMode(StrEnum):
    FULL_MINUTE = "full_minute"
    EXTREME_LONG = "extreme_long"


class RegimeName(StrEnum):
    NORMAL = "normal"
    BOOM = "boom"
    RECESSION = "recession"
    CRASH = "crash"
    RECOVERY = "recovery"
    STAGFLATION = "stagflation"
    HIGH_VOLATILITY = "high_volatility"


class EventKind(StrEnum):
    NEWS = "news"
    RECESSION = "recession"
    BOOM = "boom"
    CRASH = "crash"
    RECOVERY = "recovery"
    RATE_CHANGE = "rate_change"
    SECTOR_SHOCK = "sector_shock"
    EARNINGS = "earnings"


class EventTargetType(StrEnum):
    MARKET = "market"
    SECTOR = "sector"
    STOCK = "stock"


class EventSentiment(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class RunConfig(BaseModel):
    name: str = Field(default="Untitled run", min_length=1, max_length=80)
    seed: int = 7
    stock_count: int = Field(default=40, ge=5, le=200)
    simulated_days: int = Field(default=5, ge=1, le=25_200)
    starting_regime: RegimeName = RegimeName.NORMAL
    speed: Speed = Speed.TEN_X
    events_enabled: bool = True
    start_paused: bool = False


class MarketPoint(BaseModel):
    sim_time: datetime
    minute_index: int
    day_index: int
    index: float
    return_day: float
    return_total: float
    volatility: float
    volume: int


class SectorPoint(BaseModel):
    sim_time: datetime
    minute_index: int
    day_index: int
    name: str
    index: float
    return_day: float
    return_total: float
    volatility: float
    volume: int


class StockPoint(BaseModel):
    sim_time: datetime
    minute_index: int
    day_index: int
    symbol: str
    sector: str
    price: float
    return_day: float
    return_total: float
    volume: int


class SimulationEvent(BaseModel):
    id: str
    kind: EventKind
    target_type: EventTargetType
    target: str
    start_minute: int
    duration_minutes: int
    magnitude: float
    decay: float
    description: str
    name: str = ""
    sentiment: EventSentiment = EventSentiment.NEUTRAL
    volatility_impact: float = 0.0
    volume_impact: float = 0.0
    probability: float = 1.0
    created_minute: int | None = None
    end_minute: int | None = None
    affected_targets: list[str] = Field(default_factory=list)
    template_id: str | None = None
    source: str = "manual"


class RegimeSegment(BaseModel):
    name: RegimeName
    start_minute: int
    end_minute: int | None = None
    drift_multiplier: float
    volatility_multiplier: float
    reason: str = "initial"
    trigger_event_id: str | None = None


class WatchlistPoint(BaseModel):
    symbol: str
    price: float
    return_day: float
    volume: int


class MarketSnapshot(BaseModel):
    type: str = "market_snapshot"
    run_id: str
    status: RunStatus
    speed: Speed
    sim_time: datetime | None
    minute_index: int
    day_index: int
    regime: RegimeName
    market: MarketPoint | None
    sectors: list[SectorPoint]
    watchlist: list[WatchlistPoint]
    top_gainers: list[WatchlistPoint]
    top_losers: list[WatchlistPoint]
    recent_events: list[SimulationEvent]


class RunMetadata(BaseModel):
    run_id: str
    config: RunConfig
    status: RunStatus
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    minute_index: int = 0
    total_minutes: int
    storage_mode: StorageMode = StorageMode.FULL_MINUTE
    available_intervals: list[str] = Field(default_factory=lambda: ["minute"])
    minute_stock_history: bool = True
    summary: dict[str, float | int | str | bool | None] | None = None


class RunSummary(BaseModel):
    run_id: str
    status: RunStatus
    simulated_minutes: int
    simulated_days: int
    final_index: float
    return_total: float
    high_index: float
    low_index: float
    total_volume: int
    stock_count: int
    best_symbol: str | None = None
    worst_symbol: str | None = None
    event_count: int = 0
    regime_change_count: int = 0
    storage_mode: StorageMode = StorageMode.FULL_MINUTE
