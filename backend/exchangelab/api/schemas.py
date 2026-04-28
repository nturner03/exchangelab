from __future__ import annotations

from pydantic import BaseModel

from exchangelab.simulation.models import Speed


class SpeedUpdate(BaseModel):
    speed: Speed
