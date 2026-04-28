from __future__ import annotations

from random import Random

from exchangelab.simulation.models import RegimeName, RegimeSegment


REGIME_PARAMS: dict[RegimeName, tuple[float, float]] = {
    RegimeName.NORMAL: (1.0, 1.0),
    RegimeName.BOOM: (1.8, 0.85),
    RegimeName.RECESSION: (-1.2, 1.4),
    RegimeName.CRASH: (-3.5, 2.6),
    RegimeName.RECOVERY: (1.5, 1.2),
    RegimeName.STAGFLATION: (-0.5, 1.6),
    RegimeName.HIGH_VOLATILITY: (0.4, 2.0),
}

DEFAULT_TRANSITIONS: dict[RegimeName, list[tuple[RegimeName, float]]] = {
    RegimeName.NORMAL: [
        (RegimeName.NORMAL, 0.965),
        (RegimeName.BOOM, 0.015),
        (RegimeName.RECESSION, 0.015),
        (RegimeName.CRASH, 0.005),
    ],
    RegimeName.BOOM: [
        (RegimeName.BOOM, 0.965),
        (RegimeName.NORMAL, 0.028),
        (RegimeName.CRASH, 0.007),
    ],
    RegimeName.RECESSION: [
        (RegimeName.RECESSION, 0.955),
        (RegimeName.RECOVERY, 0.035),
        (RegimeName.CRASH, 0.010),
    ],
    RegimeName.CRASH: [
        (RegimeName.CRASH, 0.920),
        (RegimeName.RECOVERY, 0.080),
    ],
    RegimeName.RECOVERY: [
        (RegimeName.RECOVERY, 0.955),
        (RegimeName.NORMAL, 0.035),
        (RegimeName.BOOM, 0.010),
    ],
    RegimeName.STAGFLATION: [
        (RegimeName.STAGFLATION, 0.955),
        (RegimeName.NORMAL, 0.025),
        (RegimeName.RECESSION, 0.020),
    ],
    RegimeName.HIGH_VOLATILITY: [
        (RegimeName.HIGH_VOLATILITY, 0.955),
        (RegimeName.NORMAL, 0.035),
        (RegimeName.CRASH, 0.010),
    ],
}


class RegimeEngine:
    def __init__(
        self,
        starting_regime: RegimeName,
        seed: int,
        transition_table: dict[RegimeName, list[tuple[RegimeName, float]]] | None = None,
    ) -> None:
        self.rng = Random(seed + 20_027)
        self.transition_table = transition_table or DEFAULT_TRANSITIONS
        self.current_segment = self._make_segment(starting_regime, 0, "initial")

    @property
    def current_name(self) -> RegimeName:
        return self.current_segment.name

    def maybe_transition(self, minute_index: int) -> list[RegimeSegment]:
        next_name = self._choose_next(self.current_segment.name)
        if next_name == self.current_segment.name:
            return []

        closed = self.current_segment.model_copy(
            update={"end_minute": minute_index, "reason": "markov_transition"}
        )
        opened = self._make_segment(
            next_name,
            minute_index,
            f"markov_from_{self.current_segment.name.value}",
        )
        self.current_segment = opened
        return [closed, opened]

    def close_current(self, end_minute: int) -> RegimeSegment | None:
        if self.current_segment.end_minute == end_minute:
            return None
        closed = self.current_segment.model_copy(
            update={"end_minute": end_minute, "reason": "finalized"}
        )
        self.current_segment = closed
        return closed

    def _choose_next(self, current: RegimeName) -> RegimeName:
        transitions = self.transition_table.get(current, [(current, 1.0)])
        roll = self.rng.random()
        cumulative = 0.0
        for regime, probability in transitions:
            cumulative += probability
            if roll <= cumulative:
                return regime
        return transitions[-1][0]

    @staticmethod
    def _make_segment(name: RegimeName, start_minute: int, reason: str) -> RegimeSegment:
        drift_multiplier, volatility_multiplier = REGIME_PARAMS[name]
        return RegimeSegment(
            name=name,
            start_minute=start_minute,
            drift_multiplier=drift_multiplier,
            volatility_multiplier=volatility_multiplier,
            reason=reason,
        )
