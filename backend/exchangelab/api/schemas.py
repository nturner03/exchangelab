from __future__ import annotations

from pydantic import BaseModel

from exchangelab.simulation.models import Speed


class SpeedUpdate(BaseModel):
    speed: Speed


class HistoryCapabilities(BaseModel):
    run_id: str
    storage_mode: str
    simulated_days: int
    available_intervals: dict[str, list[str]]
    minute_stock_history: bool
    replay: dict[str, bool]
