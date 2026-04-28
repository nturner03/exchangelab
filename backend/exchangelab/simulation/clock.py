from __future__ import annotations

from datetime import datetime, time, timedelta


class TradingClock:
    minutes_per_day = 390

    def __init__(self, start_date: datetime | None = None) -> None:
        base = start_date or datetime(2035, 1, 2, 9, 30)
        self.start_date = datetime.combine(base.date(), time(9, 30))

    def timestamp_for_minute(self, minute_index: int) -> datetime:
        day_index = minute_index // self.minutes_per_day
        minute_in_day = minute_index % self.minutes_per_day
        return self.start_date + timedelta(days=day_index, minutes=minute_in_day)

    def day_index_for_minute(self, minute_index: int) -> int:
        return minute_index // self.minutes_per_day

    def minute_in_day(self, minute_index: int) -> int:
        return minute_index % self.minutes_per_day
