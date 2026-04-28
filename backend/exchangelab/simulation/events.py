from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Iterable

from exchangelab.simulation.models import (
    EventKind,
    EventSentiment,
    EventTargetType,
    RegimeName,
    SimulationEvent,
)


EVENT_KINDS: tuple[EventKind, ...] = (
    EventKind.NEWS,
    EventKind.RECESSION,
    EventKind.BOOM,
    EventKind.CRASH,
    EventKind.RECOVERY,
    EventKind.RATE_CHANGE,
    EventKind.SECTOR_SHOCK,
    EventKind.EARNINGS,
)


@dataclass(frozen=True)
class EventTemplate:
    template_id: str
    name: str
    kind: EventKind
    target_type: EventTargetType
    sentiment: EventSentiment
    magnitude_range: tuple[float, float]
    duration_range: tuple[int, int]
    decay_range: tuple[float, float]
    volatility_range: tuple[float, float]
    volume_range: tuple[float, float]
    description: str


REGIME_EVENT_MULTIPLIERS: dict[RegimeName, float] = {
    RegimeName.NORMAL: 1.0,
    RegimeName.BOOM: 1.15,
    RegimeName.RECESSION: 1.35,
    RegimeName.CRASH: 2.25,
    RegimeName.RECOVERY: 1.2,
    RegimeName.STAGFLATION: 1.55,
    RegimeName.HIGH_VOLATILITY: 1.8,
}

MARKET_TEMPLATES = (
    EventTemplate(
        template_id="market_productivity_surprise",
        name="Productivity data surprise",
        kind=EventKind.BOOM,
        target_type=EventTargetType.MARKET,
        sentiment=EventSentiment.POSITIVE,
        magnitude_range=(0.00025, 0.00085),
        duration_range=(25, 70),
        decay_range=(0.970, 0.992),
        volatility_range=(0.08, 0.22),
        volume_range=(0.10, 0.35),
        description="Macro data lifts broad market expectations.",
    ),
    EventTemplate(
        template_id="market_growth_scare",
        name="Growth scare",
        kind=EventKind.RECESSION,
        target_type=EventTargetType.MARKET,
        sentiment=EventSentiment.NEGATIVE,
        magnitude_range=(-0.00085, -0.00025),
        duration_range=(30, 90),
        decay_range=(0.972, 0.994),
        volatility_range=(0.18, 0.45),
        volume_range=(0.20, 0.55),
        description="Macro concerns pressure the full market.",
    ),
    EventTemplate(
        template_id="market_rate_shock",
        name="Rate shock",
        kind=EventKind.RATE_CHANGE,
        target_type=EventTargetType.MARKET,
        sentiment=EventSentiment.NEGATIVE,
        magnitude_range=(-0.00075, -0.00018),
        duration_range=(20, 65),
        decay_range=(0.965, 0.990),
        volatility_range=(0.20, 0.50),
        volume_range=(0.18, 0.50),
        description="Rate expectations reset market pricing.",
    ),
)

SECTOR_TEMPLATES = (
    EventTemplate(
        template_id="sector_upgrade_wave",
        name="Sector upgrade wave",
        kind=EventKind.SECTOR_SHOCK,
        target_type=EventTargetType.SECTOR,
        sentiment=EventSentiment.POSITIVE,
        magnitude_range=(0.00030, 0.00100),
        duration_range=(20, 75),
        decay_range=(0.965, 0.992),
        volatility_range=(0.10, 0.30),
        volume_range=(0.18, 0.55),
        description="Analyst upgrades lift a sector basket.",
    ),
    EventTemplate(
        template_id="sector_supply_shock",
        name="Sector supply shock",
        kind=EventKind.SECTOR_SHOCK,
        target_type=EventTargetType.SECTOR,
        sentiment=EventSentiment.NEGATIVE,
        magnitude_range=(-0.00105, -0.00025),
        duration_range=(25, 90),
        decay_range=(0.970, 0.994),
        volatility_range=(0.18, 0.46),
        volume_range=(0.20, 0.60),
        description="Supply concerns drag a sector lower.",
    ),
)

STOCK_TEMPLATES = (
    EventTemplate(
        template_id="stock_earnings_beat",
        name="Earnings beat",
        kind=EventKind.EARNINGS,
        target_type=EventTargetType.STOCK,
        sentiment=EventSentiment.POSITIVE,
        magnitude_range=(0.00045, 0.00160),
        duration_range=(15, 55),
        decay_range=(0.955, 0.988),
        volatility_range=(0.20, 0.65),
        volume_range=(0.45, 1.20),
        description="Company earnings beat expectations.",
    ),
    EventTemplate(
        template_id="stock_earnings_miss",
        name="Earnings miss",
        kind=EventKind.EARNINGS,
        target_type=EventTargetType.STOCK,
        sentiment=EventSentiment.NEGATIVE,
        magnitude_range=(-0.00170, -0.00045),
        duration_range=(15, 60),
        decay_range=(0.955, 0.990),
        volatility_range=(0.25, 0.75),
        volume_range=(0.50, 1.35),
        description="Company earnings miss expectations.",
    ),
    EventTemplate(
        template_id="stock_news_shock",
        name="Company news shock",
        kind=EventKind.NEWS,
        target_type=EventTargetType.STOCK,
        sentiment=EventSentiment.NEGATIVE,
        magnitude_range=(-0.00120, -0.00030),
        duration_range=(20, 80),
        decay_range=(0.965, 0.992),
        volatility_range=(0.15, 0.55),
        volume_range=(0.35, 1.00),
        description="Company-specific news weighs on shares.",
    ),
)


class EventCalendar:
    """Deterministic event calendar with simple generation and decayed effects."""

    def __init__(self, enabled: bool, rng: Random) -> None:
        self.enabled = enabled
        self.rng = rng
        self._events: list[SimulationEvent] = []
        self._generated_minutes: set[int] = set()
        self._sequence = 0

    @property
    def events(self) -> list[SimulationEvent]:
        return list(self._events)

    def maybe_generate(
        self,
        minute_index: int,
        sectors: Iterable[str],
        stocks: Iterable[tuple[str, str]],
        current_regime: RegimeName,
    ) -> list[SimulationEvent]:
        if not self.enabled:
            return []
        if minute_index in self._generated_minutes:
            return self.events_starting_at(minute_index)

        sector_list = list(sectors)
        stock_list = list(stocks)
        generated: list[SimulationEvent] = []
        minute_in_day = minute_index % 390
        day_index = minute_index // 390

        if minute_in_day == 30 and day_index % 5 == 0:
            generated.append(
                self._build_event(
                    template=self._scheduled_market_template(current_regime),
                    minute_index=minute_index,
                    target="market",
                    affected_targets=["market"],
                    probability=1.0,
                    source="scheduled",
                )
            )

        random_probability = 0.0012 * REGIME_EVENT_MULTIPLIERS[current_regime]
        if self.rng.random() < random_probability:
            generated.append(
                self._random_event(
                    minute_index=minute_index,
                    sector_list=sector_list,
                    stock_list=stock_list,
                    probability=random_probability,
                )
            )

        self._events.extend(generated)
        self._generated_minutes.add(minute_index)
        return generated

    def events_starting_at(self, minute_index: int) -> list[SimulationEvent]:
        if not self.enabled:
            return []
        return [event for event in self._events if event.start_minute == minute_index]

    def active_impact(self, target_type: EventTargetType, target: str, minute_index: int) -> float:
        if not self.enabled:
            return 0.0
        return sum(
            event.magnitude * self._decay_factor(event, minute_index)
            for event in self._active_events(target_type, target, minute_index)
        )

    def active_volatility_multiplier(
        self,
        target_type: EventTargetType,
        target: str,
        minute_index: int,
    ) -> float:
        return self._active_multiplier(target_type, target, minute_index, "volatility_impact")

    def active_volume_multiplier(
        self,
        target_type: EventTargetType,
        target: str,
        minute_index: int,
    ) -> float:
        return self._active_multiplier(target_type, target, minute_index, "volume_impact")

    def add_placeholder(
        self,
        kind: EventKind,
        target_type: EventTargetType,
        target: str,
        start_minute: int,
        duration_minutes: int,
        magnitude: float,
        description: str,
    ) -> SimulationEvent:
        event = SimulationEvent(
            id=self._next_id(start_minute),
            kind=kind,
            target_type=target_type,
            target=target,
            start_minute=start_minute,
            duration_minutes=duration_minutes,
            magnitude=magnitude,
            decay=0.97,
            description=description,
            name=description,
            sentiment=self._sentiment_for_magnitude(magnitude),
            created_minute=start_minute,
            end_minute=start_minute + duration_minutes,
            affected_targets=[target],
        )
        self._events.append(event)
        return event

    def _scheduled_market_template(self, current_regime: RegimeName) -> EventTemplate:
        if current_regime in {RegimeName.RECESSION, RegimeName.CRASH, RegimeName.STAGFLATION}:
            return MARKET_TEMPLATES[1]
        if current_regime in {RegimeName.BOOM, RegimeName.RECOVERY}:
            return MARKET_TEMPLATES[0]
        return self.rng.choice(MARKET_TEMPLATES[:2])

    def _random_event(
        self,
        minute_index: int,
        sector_list: list[str],
        stock_list: list[tuple[str, str]],
        probability: float,
    ) -> SimulationEvent:
        roll = self.rng.random()
        if roll < 0.25:
            template = self.rng.choice(MARKET_TEMPLATES)
            return self._build_event(template, minute_index, "market", ["market"], probability, "random")
        if roll < 0.60 or not stock_list:
            sector = self.rng.choice(sector_list)
            affected = [sector] + [symbol for symbol, stock_sector in stock_list if stock_sector == sector]
            return self._build_event(
                self.rng.choice(SECTOR_TEMPLATES),
                minute_index,
                sector,
                affected,
                probability,
                "random",
            )

        symbol, _sector = self.rng.choice(stock_list)
        return self._build_event(
            self.rng.choice(STOCK_TEMPLATES),
            minute_index,
            symbol,
            [symbol],
            probability,
            "random",
        )

    def _build_event(
        self,
        template: EventTemplate,
        minute_index: int,
        target: str,
        affected_targets: list[str],
        probability: float,
        source: str,
    ) -> SimulationEvent:
        duration_minutes = self.rng.randint(*template.duration_range)
        event = SimulationEvent(
            id=self._next_id(minute_index),
            kind=template.kind,
            target_type=template.target_type,
            target=target,
            start_minute=minute_index,
            duration_minutes=duration_minutes,
            magnitude=self.rng.uniform(*template.magnitude_range),
            decay=self.rng.uniform(*template.decay_range),
            description=template.description,
            name=template.name,
            sentiment=template.sentiment,
            volatility_impact=self.rng.uniform(*template.volatility_range),
            volume_impact=self.rng.uniform(*template.volume_range),
            probability=probability,
            created_minute=minute_index,
            end_minute=minute_index + duration_minutes,
            affected_targets=affected_targets,
            template_id=template.template_id,
            source=source,
        )
        return event

    def _next_id(self, minute_index: int) -> str:
        self._sequence += 1
        return f"event_{self._sequence:04d}_{minute_index}"

    @staticmethod
    def _sentiment_for_magnitude(magnitude: float) -> EventSentiment:
        if magnitude > 0:
            return EventSentiment.POSITIVE
        if magnitude < 0:
            return EventSentiment.NEGATIVE
        return EventSentiment.NEUTRAL

    def _active_multiplier(
        self,
        target_type: EventTargetType,
        target: str,
        minute_index: int,
        field_name: str,
    ) -> float:
        if not self.enabled:
            return 1.0
        effect = sum(
            float(getattr(event, field_name)) * self._decay_factor(event, minute_index)
            for event in self._active_events(target_type, target, minute_index)
        )
        return max(0.1, 1.0 + effect)

    def _active_events(
        self,
        target_type: EventTargetType,
        target: str,
        minute_index: int,
    ) -> list[SimulationEvent]:
        return [
            event
            for event in self._events
            if event.target_type == target_type
            and event.target == target
            and self._decay_factor(event, minute_index) > 0.0
        ]

    @staticmethod
    def _decay_factor(event: SimulationEvent, minute_index: int) -> float:
        end_minute = event.end_minute or event.start_minute + event.duration_minutes
        if minute_index < event.start_minute or minute_index >= end_minute:
            return 0.0
        age = minute_index - event.start_minute
        if 0.0 < event.decay < 1.0:
            return event.decay**age
        if event.duration_minutes <= 1:
            return 1.0
        progress = age / max(1, event.duration_minutes - 1)
        return max(0.0, 1.0 - progress)
