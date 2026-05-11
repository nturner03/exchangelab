from __future__ import annotations

import json
import math
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, TypeAlias

from exchangelab.config import RUNS_DIR
from exchangelab.simulation.clock import TradingClock
from exchangelab.simulation.models import (
    MarketPoint,
    RegimeSegment,
    RunMetadata,
    RunSummary,
    SectorPoint,
    SimulationEvent,
    StockPoint,
    StorageMode,
)

StepPayload: TypeAlias = tuple[
    MarketPoint,
    list[SectorPoint],
    list[StockPoint],
    list[SimulationEvent],
    list[RegimeSegment] | None,
]

FULL_MINUTE_MAX_DAYS = 2_520
HOURS_PER_TRADING_DAY = 7


@dataclass
class _AggregateBuffer:
    entity_id: int | None
    period_index: int
    day_index: int
    start_minute: int
    end_minute: int
    end_sim_time: str
    open_value: float
    high_value: float
    low_value: float
    close_value: float
    return_total: float
    return_day: float
    volume: int
    return_sum_sq: float = 0.0
    return_count: int = 0

    def update(
        self,
        value: float,
        return_total: float,
        return_day: float,
        volume: int,
        minute_index: int,
        sim_time: str,
    ) -> None:
        if self.close_value > 0:
            period_return = (value / self.close_value) - 1.0
            self.return_sum_sq += period_return * period_return
            self.return_count += 1
        self.end_minute = minute_index
        self.end_sim_time = sim_time
        self.high_value = max(self.high_value, value)
        self.low_value = min(self.low_value, value)
        self.close_value = value
        self.return_total = return_total
        self.return_day = return_day
        self.volume += volume

    @property
    def return_period(self) -> float:
        return (self.close_value / self.open_value) - 1.0 if self.open_value else 0.0

    @property
    def realized_volatility(self) -> float:
        if self.return_count == 0:
            return 0.0
        return math.sqrt(self.return_sum_sq / self.return_count)


class RunStore:
    def __init__(self, runs_dir: Path = RUNS_DIR) -> None:
        self.runs_dir = runs_dir
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._connections: dict[str, sqlite3.Connection] = {}
        self._sector_cache: dict[str, dict[str, int]] = {}
        self._symbol_cache: dict[str, dict[str, int]] = {}
        self._aggregate_buffers: dict[str, dict[tuple[str, str | None, str], _AggregateBuffer]] = {}

    def create_run(self, metadata: RunMetadata, regimes: Iterable[RegimeSegment]) -> None:
        metadata = self._with_storage_defaults(metadata)
        run_dir = self._run_dir(metadata.run_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        self.close_run(metadata.run_id)
        for history_path in (
            run_dir / "history.sqlite",
            run_dir / "history.sqlite-wal",
            run_dir / "history.sqlite-shm",
        ):
            if history_path.exists():
                history_path.unlink()
        self.write_metadata(metadata)
        connection = self._connect(metadata.run_id)
        self._initialize_schema(connection)
        self._write_run_info(connection, metadata)
        self.append_regimes(metadata.run_id, regimes)

    def write_metadata(self, metadata: RunMetadata) -> None:
        path = self._run_dir(metadata.run_id) / "metadata.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(metadata.model_dump(mode="json"), indent=2))
        connection = self._connect(metadata.run_id)
        with connection:
            self._write_run_info(connection, metadata)

    def load_metadata(self, run_id: str) -> RunMetadata:
        return RunMetadata.model_validate_json((self._run_dir(run_id) / "metadata.json").read_text())

    def list_runs(self) -> list[RunMetadata]:
        runs: list[RunMetadata] = []
        for path in sorted(self.runs_dir.glob("*/metadata.json"), reverse=True):
            try:
                runs.append(RunMetadata.model_validate_json(path.read_text()))
            except (json.JSONDecodeError, ValueError):
                continue
        return sorted(runs, key=lambda run: run.created_at, reverse=True)

    def append_step(
        self,
        run_id: str,
        market: MarketPoint,
        sectors: list[SectorPoint],
        stocks: list[StockPoint],
        events: list[SimulationEvent],
        regimes: list[RegimeSegment] | None = None,
    ) -> None:
        self.append_steps(run_id, [(market, sectors, stocks, events, regimes)])

    def append_steps(self, run_id: str, steps: Iterable[StepPayload]) -> None:
        step_list = list(steps)
        if not step_list:
            return

        metadata = self.load_metadata(run_id)
        connection = self._connect(run_id)
        with connection:
            for market, sectors, stocks, events, regimes in step_list:
                self._append_step_sqlite(connection, metadata, market, sectors, stocks, events)
                self._append_regimes_sqlite(connection, regimes or [])

    def append_regimes(self, run_id: str, regimes: Iterable[RegimeSegment]) -> None:
        regime_list = list(regimes)
        if not regime_list:
            return
        connection = self._connect(run_id)
        with connection:
            self._append_regimes_sqlite(connection, regime_list)

    def finalize(self, metadata: RunMetadata) -> RunMetadata:
        return self._finalize_sqlite(metadata)

    def load_summary(self, run_id: str) -> dict:
        path = self._run_dir(run_id) / "summary.json"
        if path.exists():
            return json.loads(path.read_text())
        metadata = self.load_metadata(run_id)
        return self._summarize_sqlite(metadata).model_dump(mode="json")

    def read_market_history(
        self,
        run_id: str,
        interval: str = "minute",
        from_minute: int | None = None,
        to_minute: int | None = None,
        from_time: str | None = None,
        to_time: str | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        connection = self._connect(run_id)
        if interval == "hour":
            return self._read_market_aggregate(
                connection, "market_hourly", "hour_index", from_minute, to_minute, from_time, to_time, limit
            )
        if interval == "day":
            return self._read_market_aggregate(
                connection, "market_daily", "day_index", from_minute, to_minute, from_time, to_time, limit
            )
        stride = 5 if interval == "5m" else None
        return self._read_market_minute(connection, from_minute, to_minute, from_time, to_time, limit, stride)

    def read_sector_history(
        self,
        run_id: str,
        interval: str = "minute",
        from_minute: int | None = None,
        to_minute: int | None = None,
        from_time: str | None = None,
        to_time: str | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        connection = self._connect(run_id)
        if interval == "hour":
            return self._read_sector_aggregate(
                connection, "sector_hourly", "hour_index", from_minute, to_minute, from_time, to_time, limit
            )
        if interval == "day":
            return self._read_sector_aggregate(
                connection, "sector_daily", "day_index", from_minute, to_minute, from_time, to_time, limit
            )
        stride = 5 if interval == "5m" else None
        return self._read_sector_minute(connection, from_minute, to_minute, from_time, to_time, limit, stride)

    def read_stock_history(
        self,
        run_id: str,
        symbol: str,
        interval: str = "minute",
        from_minute: int | None = None,
        to_minute: int | None = None,
        from_time: str | None = None,
        to_time: str | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        connection = self._connect(run_id)
        if interval == "hour":
            return self._read_stock_aggregate(
                connection, symbol, "stock_hourly", "hour_index", from_minute, to_minute, from_time, to_time, limit
            )
        if interval == "day":
            return self._read_stock_aggregate(
                connection, symbol, "stock_daily", "day_index", from_minute, to_minute, from_time, to_time, limit
            )
        stride = 5 if interval == "5m" else None
        return self._read_stock_minute(connection, symbol, from_minute, to_minute, from_time, to_time, limit, stride)

    def list_stock_symbols(self, run_id: str) -> list[str]:
        connection = self._connect(run_id)
        rows = connection.execute("SELECT symbol FROM symbols ORDER BY symbol").fetchall()
        return [str(row["symbol"]) for row in rows]

    def read_regimes(self, run_id: str) -> list[dict]:
        rows = self.read_regime_history(run_id)
        latest_by_start: dict[int, dict] = {}
        for row in rows:
            latest_by_start[int(row["start_minute"])] = row
        return [latest_by_start[start] for start in sorted(latest_by_start)]

    def read_events(
        self,
        run_id: str,
        target_type: str | None = None,
        target: str | None = None,
        kind: str | None = None,
        sentiment: str | None = None,
        from_minute: int | None = None,
        to_minute: int | None = None,
    ) -> list[dict]:
        connection = self._connect(run_id)
        where = []
        params: list[int | str] = []
        for column, value in (
            ("target_type", target_type),
            ("target", target),
            ("kind", kind),
            ("sentiment", sentiment),
        ):
            if value is not None:
                where.append(f"{column} = ?")
                params.append(value)
        if from_minute is not None:
            where.append("start_minute >= ?")
            params.append(from_minute)
        if to_minute is not None:
            where.append("start_minute <= ?")
            params.append(to_minute)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        rows = connection.execute(
            f"SELECT payload_json FROM events {where_sql} ORDER BY start_minute, event_id",
            params,
        ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def read_regime_history(self, run_id: str) -> list[dict]:
        connection = self._connect(run_id)
        rows = connection.execute("SELECT payload_json FROM regimes ORDER BY start_minute").fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def read_history_capabilities(self, run_id: str) -> dict:
        metadata = self.load_metadata(run_id)
        stock_intervals = ["minute", "5m", "hour", "day"] if metadata.minute_stock_history else ["hour", "day"]
        market_intervals = ["minute", "5m", "hour", "day"]
        return {
            "run_id": metadata.run_id,
            "storage_mode": metadata.storage_mode.value,
            "simulated_days": metadata.config.simulated_days,
            "available_intervals": {
                "market": market_intervals,
                "sectors": market_intervals,
                "stocks": stock_intervals,
            },
            "minute_stock_history": metadata.minute_stock_history,
            "replay": {
                "minute": True,
                "5m": True,
                "hour": True,
                "day": True,
            },
        }

    def read_replay_frame(
        self,
        run_id: str,
        cursor: int,
        interval: str = "minute",
        symbols: list[str] | None = None,
        event_window: int = 30,
    ) -> dict:
        metadata = self.load_metadata(run_id)
        connection = self._connect(run_id)
        market = self._read_replay_market(connection, interval, cursor)
        sectors = self._read_replay_sectors(connection, interval, cursor)
        requested_symbols = symbols or self.list_stock_symbols(run_id)[:1]
        stocks = []
        if interval not in {"minute", "5m"} or metadata.minute_stock_history:
            stocks = self._read_replay_stocks(connection, interval, cursor, requested_symbols)
        sparse_cursor = self._sparse_cursor_minute(interval, cursor)
        regime = self._read_active_regime(connection, sparse_cursor)
        events = self.read_events(
            run_id,
            from_minute=max(0, sparse_cursor - event_window),
            to_minute=sparse_cursor + event_window,
        )
        return {
            "run_id": run_id,
            "cursor": cursor,
            "interval": interval,
            "market": market,
            "sectors": sectors,
            "stocks": stocks,
            "events": events,
            "regime": regime,
            "storage_mode": metadata.storage_mode.value,
            "minute_stock_history": metadata.minute_stock_history,
        }

    def delete_run(self, run_id: str) -> None:
        run_dir = self._safe_run_dir(run_id)
        if not run_dir.exists():
            raise FileNotFoundError(run_id)
        self.close_run(run_id)
        shutil.rmtree(run_dir)

    def _finalize_sqlite(self, metadata: RunMetadata) -> RunMetadata:
        stored = self.load_metadata(metadata.run_id)
        metadata = stored.model_copy(
            update={
                "status": metadata.status,
                "updated_at": metadata.updated_at,
                "completed_at": metadata.completed_at,
                "minute_index": metadata.minute_index,
            }
        )
        connection = self._connect(metadata.run_id)
        with connection:
            self._flush_aggregates(connection, metadata.run_id)
            summary = self._summarize_sqlite(metadata)
            (self._run_dir(metadata.run_id) / "summary.json").write_text(
                json.dumps(summary.model_dump(mode="json"), indent=2)
            )
            finalized = metadata.model_copy(update={"summary": summary.model_dump(mode="json")})
            self._write_run_info(connection, finalized)
        self.write_metadata(finalized)
        self.close_run(metadata.run_id)
        return finalized

    def close_run(self, run_id: str) -> None:
        connection = self._connections.pop(run_id, None)
        if connection is not None:
            connection.commit()
            connection.close()
        self._sector_cache.pop(run_id, None)
        self._symbol_cache.pop(run_id, None)
        self._aggregate_buffers.pop(run_id, None)

    def _append_step_sqlite(
        self,
        connection: sqlite3.Connection,
        metadata: RunMetadata,
        market: MarketPoint,
        sectors: list[SectorPoint],
        stocks: list[StockPoint],
        events: list[SimulationEvent],
    ) -> None:
        connection.execute(
            """
            INSERT OR REPLACE INTO market_minute
              (minute_index, sim_time, day_index, index_value, return_day, return_total, volatility, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                market.minute_index,
                market.sim_time.isoformat(),
                market.day_index,
                market.index,
                market.return_day,
                market.return_total,
                market.volatility,
                market.volume,
            ),
        )
        self._update_market_aggregates(connection, metadata.run_id, market)

        for sector in sectors:
            sector_id = self._sector_id(connection, metadata.run_id, sector.name)
            connection.execute(
                """
                INSERT OR REPLACE INTO sector_minute
                  (sector_id, minute_index, sim_time, day_index, index_value, return_day, return_total, volatility, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sector_id,
                    sector.minute_index,
                    sector.sim_time.isoformat(),
                    sector.day_index,
                    sector.index,
                    sector.return_day,
                    sector.return_total,
                    sector.volatility,
                    sector.volume,
                ),
            )
            self._update_sector_aggregates(connection, metadata.run_id, sector_id, sector)

        for stock in stocks:
            symbol_id = self._symbol_id(connection, metadata.run_id, stock.symbol, stock.sector)
            if metadata.storage_mode == StorageMode.FULL_MINUTE:
                connection.execute(
                    """
                    INSERT OR REPLACE INTO stock_minute
                      (symbol_id, minute_index, sim_time, day_index, price, return_day, return_total, volume)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        symbol_id,
                        stock.minute_index,
                        stock.sim_time.isoformat(),
                        stock.day_index,
                        stock.price,
                        stock.return_day,
                        stock.return_total,
                        stock.volume,
                    ),
                )
            self._update_stock_aggregates(connection, metadata.run_id, symbol_id, stock)

        if events:
            connection.executemany(
                """
                INSERT OR REPLACE INTO events
                  (event_id, payload_json, start_minute, target_type, target, kind, sentiment)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        event.id,
                        json.dumps(event.model_dump(mode="json"), separators=(",", ":")),
                        event.start_minute,
                        event.target_type.value,
                        event.target,
                        event.kind.value,
                        event.sentiment.value,
                    )
                    for event in events
                ],
            )

    def _append_regimes_sqlite(
        self,
        connection: sqlite3.Connection,
        regimes: Iterable[RegimeSegment],
    ) -> None:
        connection.executemany(
            """
            INSERT OR REPLACE INTO regimes
              (start_minute, payload_json, name, end_minute)
            VALUES (?, ?, ?, ?)
            """,
            [
                (
                    regime.start_minute,
                    json.dumps(regime.model_dump(mode="json"), separators=(",", ":")),
                    regime.name.value,
                    regime.end_minute,
                )
                for regime in regimes
            ],
        )

    def _summarize_sqlite(self, metadata: RunMetadata) -> RunSummary:
        connection = self._connect(metadata.run_id)
        final_market = connection.execute(
            "SELECT * FROM market_minute ORDER BY minute_index DESC LIMIT 1"
        ).fetchone()
        event_count = int(connection.execute("SELECT COUNT(*) AS count FROM events").fetchone()["count"])
        regime_change_count = int(
            connection.execute(
                "SELECT COUNT(*) AS count FROM regimes WHERE start_minute > 0"
            ).fetchone()["count"]
        )
        if final_market is None:
            return RunSummary(
                run_id=metadata.run_id,
                status=metadata.status,
                simulated_minutes=0,
                simulated_days=metadata.config.simulated_days,
                final_index=100.0,
                return_total=0.0,
                high_index=100.0,
                low_index=100.0,
                total_volume=0,
                stock_count=metadata.config.stock_count,
                event_count=event_count,
                regime_change_count=regime_change_count,
                storage_mode=metadata.storage_mode,
            )

        market_stats = connection.execute(
            """
            SELECT MAX(index_value) AS high_index,
                   MIN(index_value) AS low_index,
                   SUM(volume) AS total_volume
            FROM market_minute
            """
        ).fetchone()
        best_symbol, worst_symbol = self._best_worst_symbols(connection, metadata, int(final_market["minute_index"]))
        return RunSummary(
            run_id=metadata.run_id,
            status=metadata.status,
            simulated_minutes=int(final_market["minute_index"]),
            simulated_days=metadata.config.simulated_days,
            final_index=float(final_market["index_value"]),
            return_total=float(final_market["return_total"]),
            high_index=float(market_stats["high_index"]),
            low_index=float(market_stats["low_index"]),
            total_volume=int(market_stats["total_volume"] or 0),
            stock_count=metadata.config.stock_count,
            best_symbol=best_symbol,
            worst_symbol=worst_symbol,
            event_count=event_count,
            regime_change_count=regime_change_count,
            storage_mode=metadata.storage_mode,
        )

    def _best_worst_symbols(
        self,
        connection: sqlite3.Connection,
        metadata: RunMetadata,
        latest_minute: int,
    ) -> tuple[str | None, str | None]:
        if metadata.minute_stock_history:
            table = "stock_minute"
            predicate = "minute_index = ?"
            value = latest_minute
        else:
            latest_day = connection.execute("SELECT MAX(day_index) AS day_index FROM stock_daily").fetchone()
            if latest_day is None or latest_day["day_index"] is None:
                return None, None
            table = "stock_daily"
            predicate = "day_index = ?"
            value = int(latest_day["day_index"])
        best = connection.execute(
            f"""
            SELECT symbols.symbol
            FROM {table}
            JOIN symbols USING (symbol_id)
            WHERE {predicate}
            ORDER BY return_total DESC
            LIMIT 1
            """,
            (value,),
        ).fetchone()
        worst = connection.execute(
            f"""
            SELECT symbols.symbol
            FROM {table}
            JOIN symbols USING (symbol_id)
            WHERE {predicate}
            ORDER BY return_total ASC
            LIMIT 1
            """,
            (value,),
        ).fetchone()
        return (
            str(best["symbol"]) if best is not None else None,
            str(worst["symbol"]) if worst is not None else None,
        )

    def _read_market_minute(
        self,
        connection: sqlite3.Connection,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
        stride: int | None = None,
    ) -> list[dict]:
        rows = self._query_rows(
            connection,
            """
            SELECT sim_time, minute_index, day_index, index_value, return_day, return_total, volatility, volume
            FROM market_minute
            """,
            "minute_index",
            from_minute,
            to_minute,
            from_time,
            to_time,
            limit,
            stride=stride,
        )
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "index": row["index_value"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volatility": row["volatility"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_sector_minute(
        self,
        connection: sqlite3.Connection,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
        stride: int | None = None,
    ) -> list[dict]:
        rows = self._query_rows(
            connection,
            """
            SELECT sector_minute.sim_time, sector_minute.minute_index, sector_minute.day_index,
                   sectors.name, sector_minute.index_value, sector_minute.return_day,
                   sector_minute.return_total, sector_minute.volatility, sector_minute.volume
            FROM sector_minute
            JOIN sectors USING (sector_id)
            """,
            "sector_minute.minute_index",
            from_minute,
            to_minute,
            from_time,
            to_time,
            limit,
            "sector_minute.minute_index, sector_minute.sector_id",
            stride=stride,
        )
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "name": row["name"],
                "index": row["index_value"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volatility": row["volatility"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_stock_minute(
        self,
        connection: sqlite3.Connection,
        symbol: str | None,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
        stride: int | None = None,
    ) -> list[dict]:
        where = []
        params: list[int | str] = []
        if symbol is not None:
            where.append("symbols.symbol = ?")
            params.append(symbol)
        if from_minute is not None:
            where.append("stock_minute.minute_index >= ?")
            params.append(from_minute)
        if to_minute is not None:
            where.append("stock_minute.minute_index <= ?")
            params.append(to_minute)
        if from_time is not None:
            where.append("stock_minute.sim_time >= ?")
            params.append(from_time)
        if to_time is not None:
            where.append("stock_minute.sim_time <= ?")
            params.append(to_time)
        if stride is not None and stride > 1:
            where.append("stock_minute.minute_index % ? = 0")
            params.append(stride)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        limit_sql = "LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(limit)
        rows = connection.execute(
            f"""
            SELECT stock_minute.sim_time, stock_minute.minute_index, stock_minute.day_index,
                   symbols.symbol, sectors.name AS sector, stock_minute.price,
                   stock_minute.return_day, stock_minute.return_total, stock_minute.volume
            FROM stock_minute
            JOIN symbols USING (symbol_id)
            JOIN sectors ON sectors.sector_id = symbols.sector_id
            {where_sql}
            ORDER BY stock_minute.minute_index, symbols.symbol
            {limit_sql}
            """,
            params,
        ).fetchall()
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "symbol": row["symbol"],
                "sector": row["sector"],
                "price": row["price"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_market_aggregate(
        self,
        connection: sqlite3.Connection,
        table: str,
        index_column: str,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
    ) -> list[dict]:
        return_columns = (
            "return_period, return_period AS return_day"
            if table.endswith("_hourly")
            else "return_day AS return_period, return_day"
        )
        rows = self._query_rows(
            connection,
            f"""
            SELECT sim_time, end_minute AS minute_index, day_index, close_value AS index_value,
                   {return_columns}, return_total, volume, realized_volatility
            FROM {table}
            """,
            "end_minute",
            from_minute,
            to_minute,
            from_time,
            to_time,
            limit,
            index_column,
        )
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "index": row["index_value"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volatility": row["realized_volatility"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_sector_aggregate(
        self,
        connection: sqlite3.Connection,
        table: str,
        index_column: str,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
    ) -> list[dict]:
        return_columns = (
            f"{table}.return_period, {table}.return_period AS return_day"
            if table.endswith("_hourly")
            else f"{table}.return_day AS return_period, {table}.return_day"
        )
        rows = self._query_rows(
            connection,
            f"""
            SELECT {table}.sim_time, {table}.end_minute AS minute_index, {table}.day_index,
                   sectors.name, {table}.close_value AS index_value, {return_columns},
                   {table}.return_total, {table}.volume, {table}.realized_volatility
            FROM {table}
            JOIN sectors USING (sector_id)
            """,
            f"{table}.end_minute",
            from_minute,
            to_minute,
            from_time,
            to_time,
            limit,
            f"{table}.{index_column}, {table}.sector_id",
        )
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "name": row["name"],
                "index": row["index_value"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volatility": row["realized_volatility"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_stock_aggregate(
        self,
        connection: sqlite3.Connection,
        symbol: str,
        table: str,
        index_column: str,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
    ) -> list[dict]:
        return_columns = (
            f"{table}.return_period, {table}.return_period AS return_day"
            if table.endswith("_hourly")
            else f"{table}.return_day AS return_period, {table}.return_day"
        )
        rows = self._query_rows(
            connection,
            f"""
            SELECT {table}.sim_time, {table}.end_minute AS minute_index, {table}.day_index,
                   symbols.symbol, sectors.name AS sector, {table}.close_price AS price,
                   {return_columns}, {table}.return_total, {table}.volume
            FROM {table}
            JOIN symbols USING (symbol_id)
            JOIN sectors ON sectors.sector_id = symbols.sector_id
            WHERE symbols.symbol = ?
            """,
            f"{table}.end_minute",
            from_minute,
            to_minute,
            from_time,
            to_time,
            limit,
            f"{table}.{index_column}",
            [symbol],
        )
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "symbol": row["symbol"],
                "sector": row["sector"],
                "price": row["price"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_market_aggregate_at(
        self,
        connection: sqlite3.Connection,
        table: str,
        key_column: str,
        key: int,
    ) -> list[dict]:
        return_columns = (
            "return_period, return_period AS return_day"
            if table.endswith("_hourly")
            else "return_day AS return_period, return_day"
        )
        rows = connection.execute(
            f"""
            SELECT sim_time, end_minute AS minute_index, day_index, close_value AS index_value,
                   {return_columns}, return_total, volume, realized_volatility
            FROM {table}
            WHERE {key_column} = ?
            """,
            (key,),
        ).fetchall()
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "index": row["index_value"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volatility": row["realized_volatility"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_sector_aggregate_at(
        self,
        connection: sqlite3.Connection,
        table: str,
        key_column: str,
        key: int,
    ) -> list[dict]:
        return_columns = (
            f"{table}.return_period, {table}.return_period AS return_day"
            if table.endswith("_hourly")
            else f"{table}.return_day AS return_period, {table}.return_day"
        )
        rows = connection.execute(
            f"""
            SELECT {table}.sim_time, {table}.end_minute AS minute_index, {table}.day_index,
                   sectors.name, {table}.close_value AS index_value, {return_columns},
                   {table}.return_total, {table}.volume, {table}.realized_volatility
            FROM {table}
            JOIN sectors USING (sector_id)
            WHERE {table}.{key_column} = ?
            ORDER BY {table}.sector_id
            """,
            (key,),
        ).fetchall()
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "name": row["name"],
                "index": row["index_value"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volatility": row["realized_volatility"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    def _read_stock_aggregate_at(
        self,
        connection: sqlite3.Connection,
        symbol: str,
        table: str,
        key_column: str,
        key: int,
    ) -> list[dict]:
        return_columns = (
            f"{table}.return_period, {table}.return_period AS return_day"
            if table.endswith("_hourly")
            else f"{table}.return_day AS return_period, {table}.return_day"
        )
        rows = connection.execute(
            f"""
            SELECT {table}.sim_time, {table}.end_minute AS minute_index, {table}.day_index,
                   symbols.symbol, sectors.name AS sector, {table}.close_price AS price,
                   {return_columns}, {table}.return_total, {table}.volume
            FROM {table}
            JOIN symbols USING (symbol_id)
            JOIN sectors ON sectors.sector_id = symbols.sector_id
            WHERE symbols.symbol = ? AND {table}.{key_column} = ?
            """,
            (symbol, key),
        ).fetchall()
        return [
            {
                "sim_time": row["sim_time"],
                "minute_index": row["minute_index"],
                "day_index": row["day_index"],
                "symbol": row["symbol"],
                "sector": row["sector"],
                "price": row["price"],
                "return_day": row["return_day"],
                "return_total": row["return_total"],
                "volume": row["volume"],
            }
            for row in rows
        ]

    @staticmethod
    def _query_rows(
        connection: sqlite3.Connection,
        select_sql: str,
        range_column: str,
        from_minute: int | None,
        to_minute: int | None,
        from_time: str | None,
        to_time: str | None,
        limit: int | None,
        order_by: str | None = None,
        base_params: list[int | str] | None = None,
        stride: int | None = None,
    ) -> list[sqlite3.Row]:
        where = []
        params = list(base_params or [])
        if from_minute is not None:
            where.append(f"{range_column} >= ?")
            params.append(from_minute)
        if to_minute is not None:
            where.append(f"{range_column} <= ?")
            params.append(to_minute)
        if from_time is not None:
            where.append("sim_time >= ?")
            params.append(from_time)
        if to_time is not None:
            where.append("sim_time <= ?")
            params.append(to_time)
        if stride is not None and stride > 1:
            where.append(f"{range_column} % ? = 0")
            params.append(stride)
        connector = " AND " if "WHERE" in select_sql.upper() and where else " WHERE "
        where_sql = f"{connector}{' AND '.join(where)}" if where else ""
        order_sql = order_by or range_column
        limit_sql = " LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(limit)
        return connection.execute(
            f"{select_sql} {where_sql} ORDER BY {order_sql}{limit_sql}",
            params,
        ).fetchall()

    def _read_replay_market(
        self,
        connection: sqlite3.Connection,
        interval: str,
        cursor: int,
    ) -> dict | None:
        if interval == "hour":
            table = "market_hourly"
            key_column = "hour_index"
        elif interval == "day":
            table = "market_daily"
            key_column = "day_index"
        else:
            table = "market_minute"
            key_column = "minute_index"
        key_row = connection.execute(
            f"SELECT MAX({key_column}) AS cursor_key FROM {table} WHERE {key_column} <= ?",
            (cursor,),
        ).fetchone()
        if key_row is None or key_row["cursor_key"] is None:
            return None
        cursor_key = int(key_row["cursor_key"])
        if interval == "hour":
            rows = self._read_market_aggregate_at(connection, "market_hourly", "hour_index", cursor_key)
        elif interval == "day":
            rows = self._read_market_aggregate_at(connection, "market_daily", "day_index", cursor_key)
        else:
            rows = self._read_market_minute(connection, cursor_key, cursor_key, None, None, None)
        return rows[-1] if rows else None

    def _read_replay_sectors(
        self,
        connection: sqlite3.Connection,
        interval: str,
        cursor: int,
    ) -> list[dict]:
        if interval == "hour":
            table = "sector_hourly"
            key_column = "hour_index"
        elif interval == "day":
            table = "sector_daily"
            key_column = "day_index"
        else:
            table = "sector_minute"
            key_column = "minute_index"
        key_row = connection.execute(
            f"SELECT MAX({key_column}) AS cursor_key FROM {table} WHERE {key_column} <= ?",
            (cursor,),
        ).fetchone()
        if key_row is None or key_row["cursor_key"] is None:
            return []
        if interval == "hour":
            return self._read_sector_aggregate_at(connection, "sector_hourly", "hour_index", int(key_row["cursor_key"]))
        if interval == "day":
            return self._read_sector_aggregate_at(connection, "sector_daily", "day_index", int(key_row["cursor_key"]))
        return self._read_sector_minute(
            connection, int(key_row["cursor_key"]), int(key_row["cursor_key"]), None, None, None
        )

    def _read_replay_stocks(
        self,
        connection: sqlite3.Connection,
        interval: str,
        cursor: int,
        symbols: list[str],
    ) -> list[dict]:
        rows = []
        for symbol in symbols:
            if interval == "hour":
                table = "stock_hourly"
                key_column = "hour_index"
            elif interval == "day":
                table = "stock_daily"
                key_column = "day_index"
            else:
                table = "stock_minute"
                key_column = "minute_index"
            key_row = connection.execute(
                f"""
                SELECT MAX({table}.{key_column}) AS cursor_key
                FROM {table}
                JOIN symbols USING (symbol_id)
                WHERE symbols.symbol = ? AND {table}.{key_column} <= ?
                """,
                (symbol, cursor),
            ).fetchone()
            if key_row is None or key_row["cursor_key"] is None:
                continue
            cursor_key = int(key_row["cursor_key"])
            if interval == "hour":
                history = self._read_stock_aggregate_at(connection, symbol, "stock_hourly", "hour_index", cursor_key)
            elif interval == "day":
                history = self._read_stock_aggregate_at(connection, symbol, "stock_daily", "day_index", cursor_key)
            else:
                history = self._read_stock_minute(connection, symbol, cursor_key, cursor_key, None, None, None)
            if history:
                rows.append(history[-1])
        return rows

    def _read_active_regime(self, connection: sqlite3.Connection, cursor: int) -> dict | None:
        row = connection.execute(
            """
            SELECT payload_json
            FROM regimes
            WHERE start_minute <= ? AND (end_minute IS NULL OR end_minute >= ?)
            ORDER BY start_minute DESC
            LIMIT 1
            """,
            (cursor, cursor),
        ).fetchone()
        return json.loads(row["payload_json"]) if row is not None else None

    def _update_market_aggregates(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        point: MarketPoint,
    ) -> None:
        self._update_aggregate(
            connection,
            run_id,
            "market",
            None,
            "hour",
            self._hour_index(point.minute_index, point.day_index),
            point.day_index,
            point.minute_index,
            point.sim_time.isoformat(),
            point.index,
            point.return_total,
            point.return_day,
            point.volume,
        )
        self._update_aggregate(
            connection,
            run_id,
            "market",
            None,
            "day",
            point.day_index,
            point.day_index,
            point.minute_index,
            point.sim_time.isoformat(),
            point.index,
            point.return_total,
            point.return_day,
            point.volume,
        )

    def _update_sector_aggregates(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        sector_id: int,
        point: SectorPoint,
    ) -> None:
        entity = str(sector_id)
        for period_type, period_index in (
            ("hour", self._hour_index(point.minute_index, point.day_index)),
            ("day", point.day_index),
        ):
            self._update_aggregate(
                connection,
                run_id,
                "sector",
                entity,
                period_type,
                period_index,
                point.day_index,
                point.minute_index,
                point.sim_time.isoformat(),
                point.index,
                point.return_total,
                point.return_day,
                point.volume,
                entity_id=sector_id,
            )

    def _update_stock_aggregates(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        symbol_id: int,
        point: StockPoint,
    ) -> None:
        entity = str(symbol_id)
        for period_type, period_index in (
            ("hour", self._hour_index(point.minute_index, point.day_index)),
            ("day", point.day_index),
        ):
            self._update_aggregate(
                connection,
                run_id,
                "stock",
                entity,
                period_type,
                period_index,
                point.day_index,
                point.minute_index,
                point.sim_time.isoformat(),
                point.price,
                point.return_total,
                point.return_day,
                point.volume,
                entity_id=symbol_id,
            )

    def _update_aggregate(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        entity_type: str,
        entity: str | None,
        period_type: str,
        period_index: int,
        day_index: int,
        minute_index: int,
        sim_time: str,
        value: float,
        return_total: float,
        return_day: float,
        volume: int,
        entity_id: int | None = None,
    ) -> None:
        key = (entity_type, entity, period_type)
        buffers = self._aggregate_buffers.setdefault(run_id, {})
        buffer = buffers.get(key)
        if buffer is not None and buffer.period_index != period_index:
            self._flush_aggregate(connection, entity_type, period_type, buffer)
            buffer = None
        if buffer is None:
            buffer = _AggregateBuffer(
                entity_id=entity_id,
                period_index=period_index,
                day_index=day_index,
                start_minute=minute_index,
                end_minute=minute_index,
                end_sim_time=sim_time,
                open_value=value,
                high_value=value,
                low_value=value,
                close_value=value,
                return_total=return_total,
                return_day=return_day,
                volume=volume,
            )
            buffers[key] = buffer
            return
        buffer.update(value, return_total, return_day, volume, minute_index, sim_time)

    def _flush_aggregates(self, connection: sqlite3.Connection, run_id: str) -> None:
        buffers = self._aggregate_buffers.pop(run_id, {})
        for entity_type, _entity, period_type in list(buffers.keys()):
            self._flush_aggregate(connection, entity_type, period_type, buffers[(entity_type, _entity, period_type)])

    def _flush_aggregate(
        self,
        connection: sqlite3.Connection,
        entity_type: str,
        period_type: str,
        buffer: _AggregateBuffer,
    ) -> None:
        if entity_type == "market" and period_type == "hour":
            connection.execute(
                """
                INSERT OR REPLACE INTO market_hourly
                  (hour_index, start_minute, end_minute, sim_time, day_index,
                   open_value, high_value, low_value, close_value, return_period,
                   return_total, volume, realized_volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._market_aggregate_values(buffer),
            )
            return
        if entity_type == "market" and period_type == "day":
            connection.execute(
                """
                INSERT OR REPLACE INTO market_daily
                  (day_index, start_minute, end_minute, sim_time, open_value,
                   high_value, low_value, close_value, return_day, return_total,
                   volume, realized_volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._market_daily_values(buffer),
            )
            return
        if entity_type == "sector" and period_type == "hour":
            connection.execute(
                """
                INSERT OR REPLACE INTO sector_hourly
                  (sector_id, hour_index, start_minute, end_minute, sim_time, day_index,
                   open_value, high_value, low_value, close_value, return_period,
                   return_total, volume, realized_volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._entity_aggregate_values(buffer),
            )
            return
        if entity_type == "sector" and period_type == "day":
            connection.execute(
                """
                INSERT OR REPLACE INTO sector_daily
                  (sector_id, day_index, start_minute, end_minute, sim_time, open_value,
                   high_value, low_value, close_value, return_day, return_total,
                   volume, realized_volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._entity_daily_values(buffer),
            )
            return
        if entity_type == "stock" and period_type == "hour":
            connection.execute(
                """
                INSERT OR REPLACE INTO stock_hourly
                  (symbol_id, hour_index, start_minute, end_minute, sim_time, day_index,
                   open_price, high_price, low_price, close_price, return_period,
                   return_total, volume, realized_volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._entity_aggregate_values(buffer),
            )
            return
        if entity_type == "stock" and period_type == "day":
            connection.execute(
                """
                INSERT OR REPLACE INTO stock_daily
                  (symbol_id, day_index, start_minute, end_minute, sim_time, open_price,
                   high_price, low_price, close_price, return_day, return_total,
                   volume, realized_volatility)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._entity_daily_values(buffer),
            )

    @staticmethod
    def _market_aggregate_values(buffer: _AggregateBuffer) -> tuple:
        return (
            buffer.period_index,
            buffer.start_minute,
            buffer.end_minute,
            buffer.end_sim_time,
            buffer.day_index,
            buffer.open_value,
            buffer.high_value,
            buffer.low_value,
            buffer.close_value,
            buffer.return_period,
            buffer.return_total,
            buffer.volume,
            buffer.realized_volatility,
        )

    @staticmethod
    def _market_daily_values(buffer: _AggregateBuffer) -> tuple:
        return (
            buffer.period_index,
            buffer.start_minute,
            buffer.end_minute,
            buffer.end_sim_time,
            buffer.open_value,
            buffer.high_value,
            buffer.low_value,
            buffer.close_value,
            buffer.return_day,
            buffer.return_total,
            buffer.volume,
            buffer.realized_volatility,
        )

    @staticmethod
    def _entity_aggregate_values(buffer: _AggregateBuffer) -> tuple:
        return (
            buffer.entity_id,
            buffer.period_index,
            buffer.start_minute,
            buffer.end_minute,
            buffer.end_sim_time,
            buffer.day_index,
            buffer.open_value,
            buffer.high_value,
            buffer.low_value,
            buffer.close_value,
            buffer.return_period,
            buffer.return_total,
            buffer.volume,
            buffer.realized_volatility,
        )

    @staticmethod
    def _entity_daily_values(buffer: _AggregateBuffer) -> tuple:
        return (
            buffer.entity_id,
            buffer.period_index,
            buffer.start_minute,
            buffer.end_minute,
            buffer.end_sim_time,
            buffer.open_value,
            buffer.high_value,
            buffer.low_value,
            buffer.close_value,
            buffer.return_day,
            buffer.return_total,
            buffer.volume,
            buffer.realized_volatility,
        )

    def _sector_id(self, connection: sqlite3.Connection, run_id: str, name: str) -> int:
        cache = self._sector_cache.setdefault(run_id, {})
        if name in cache:
            return cache[name]
        connection.execute("INSERT OR IGNORE INTO sectors (name) VALUES (?)", (name,))
        row = connection.execute("SELECT sector_id FROM sectors WHERE name = ?", (name,)).fetchone()
        sector_id = int(row["sector_id"])
        cache[name] = sector_id
        return sector_id

    def _symbol_id(self, connection: sqlite3.Connection, run_id: str, symbol: str, sector: str) -> int:
        cache = self._symbol_cache.setdefault(run_id, {})
        if symbol in cache:
            return cache[symbol]
        sector_id = self._sector_id(connection, run_id, sector)
        connection.execute(
            "INSERT OR IGNORE INTO symbols (symbol, sector_id) VALUES (?, ?)",
            (symbol, sector_id),
        )
        row = connection.execute("SELECT symbol_id FROM symbols WHERE symbol = ?", (symbol,)).fetchone()
        symbol_id = int(row["symbol_id"])
        cache[symbol] = symbol_id
        return symbol_id

    def _connect(self, run_id: str) -> sqlite3.Connection:
        connection = self._connections.get(run_id)
        if connection is not None:
            return connection
        path = self._run_dir(run_id) / "history.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        self._initialize_schema(connection)
        self._connections[run_id] = connection
        return connection

    def _initialize_schema(self, connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sectors (
              sector_id INTEGER PRIMARY KEY,
              name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS symbols (
              symbol_id INTEGER PRIMARY KEY,
              symbol TEXT NOT NULL UNIQUE,
              sector_id INTEGER NOT NULL REFERENCES sectors(sector_id)
            );

            CREATE TABLE IF NOT EXISTS run_info (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS market_minute (
              minute_index INTEGER PRIMARY KEY,
              sim_time TEXT NOT NULL,
              day_index INTEGER NOT NULL,
              index_value REAL NOT NULL,
              return_day REAL NOT NULL,
              return_total REAL NOT NULL,
              volatility REAL NOT NULL,
              volume INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sector_minute (
              sector_id INTEGER NOT NULL,
              minute_index INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              day_index INTEGER NOT NULL,
              index_value REAL NOT NULL,
              return_day REAL NOT NULL,
              return_total REAL NOT NULL,
              volatility REAL NOT NULL,
              volume INTEGER NOT NULL,
              PRIMARY KEY (sector_id, minute_index)
            ) WITHOUT ROWID;

            CREATE TABLE IF NOT EXISTS stock_minute (
              symbol_id INTEGER NOT NULL,
              minute_index INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              day_index INTEGER NOT NULL,
              price REAL NOT NULL,
              return_day REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              PRIMARY KEY (symbol_id, minute_index)
            ) WITHOUT ROWID;

            CREATE TABLE IF NOT EXISTS market_hourly (
              hour_index INTEGER PRIMARY KEY,
              start_minute INTEGER NOT NULL,
              end_minute INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              day_index INTEGER NOT NULL,
              open_value REAL NOT NULL,
              high_value REAL NOT NULL,
              low_value REAL NOT NULL,
              close_value REAL NOT NULL,
              return_period REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              realized_volatility REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sector_hourly (
              sector_id INTEGER NOT NULL,
              hour_index INTEGER NOT NULL,
              start_minute INTEGER NOT NULL,
              end_minute INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              day_index INTEGER NOT NULL,
              open_value REAL NOT NULL,
              high_value REAL NOT NULL,
              low_value REAL NOT NULL,
              close_value REAL NOT NULL,
              return_period REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              realized_volatility REAL NOT NULL,
              PRIMARY KEY (sector_id, hour_index)
            ) WITHOUT ROWID;

            CREATE TABLE IF NOT EXISTS stock_hourly (
              symbol_id INTEGER NOT NULL,
              hour_index INTEGER NOT NULL,
              start_minute INTEGER NOT NULL,
              end_minute INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              day_index INTEGER NOT NULL,
              open_price REAL NOT NULL,
              high_price REAL NOT NULL,
              low_price REAL NOT NULL,
              close_price REAL NOT NULL,
              return_period REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              realized_volatility REAL NOT NULL,
              PRIMARY KEY (symbol_id, hour_index)
            ) WITHOUT ROWID;

            CREATE TABLE IF NOT EXISTS market_daily (
              day_index INTEGER PRIMARY KEY,
              start_minute INTEGER NOT NULL,
              end_minute INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              open_value REAL NOT NULL,
              high_value REAL NOT NULL,
              low_value REAL NOT NULL,
              close_value REAL NOT NULL,
              return_day REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              realized_volatility REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sector_daily (
              sector_id INTEGER NOT NULL,
              day_index INTEGER NOT NULL,
              start_minute INTEGER NOT NULL,
              end_minute INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              open_value REAL NOT NULL,
              high_value REAL NOT NULL,
              low_value REAL NOT NULL,
              close_value REAL NOT NULL,
              return_day REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              realized_volatility REAL NOT NULL,
              PRIMARY KEY (sector_id, day_index)
            ) WITHOUT ROWID;

            CREATE TABLE IF NOT EXISTS stock_daily (
              symbol_id INTEGER NOT NULL,
              day_index INTEGER NOT NULL,
              start_minute INTEGER NOT NULL,
              end_minute INTEGER NOT NULL,
              sim_time TEXT NOT NULL,
              open_price REAL NOT NULL,
              high_price REAL NOT NULL,
              low_price REAL NOT NULL,
              close_price REAL NOT NULL,
              return_day REAL NOT NULL,
              return_total REAL NOT NULL,
              volume INTEGER NOT NULL,
              realized_volatility REAL NOT NULL,
              PRIMARY KEY (symbol_id, day_index)
            ) WITHOUT ROWID;

            CREATE TABLE IF NOT EXISTS events (
              event_id TEXT PRIMARY KEY,
              payload_json TEXT NOT NULL,
              start_minute INTEGER NOT NULL,
              target_type TEXT NOT NULL,
              target TEXT NOT NULL,
              kind TEXT NOT NULL,
              sentiment TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS regimes (
              start_minute INTEGER PRIMARY KEY,
              payload_json TEXT NOT NULL,
              name TEXT NOT NULL,
              end_minute INTEGER
            );

            CREATE INDEX IF NOT EXISTS idx_events_start_minute ON events(start_minute);
            CREATE INDEX IF NOT EXISTS idx_regimes_range ON regimes(start_minute, end_minute);
            CREATE INDEX IF NOT EXISTS idx_stock_minute_symbol_range ON stock_minute(symbol_id, minute_index);
            CREATE INDEX IF NOT EXISTS idx_stock_daily_symbol_range ON stock_daily(symbol_id, day_index);
            """
        )

    def _write_run_info(self, connection: sqlite3.Connection, metadata: RunMetadata) -> None:
        rows = {
            "run_id": metadata.run_id,
            "storage_mode": metadata.storage_mode.value,
            "status": metadata.status.value,
            "minute_index": str(metadata.minute_index),
            "total_minutes": str(metadata.total_minutes),
            "metadata_json": json.dumps(metadata.model_dump(mode="json"), separators=(",", ":")),
        }
        connection.executemany(
            "INSERT OR REPLACE INTO run_info (key, value) VALUES (?, ?)",
            rows.items(),
        )

    def _with_storage_defaults(self, metadata: RunMetadata) -> RunMetadata:
        storage_mode = (
            StorageMode.FULL_MINUTE
            if metadata.config.simulated_days <= FULL_MINUTE_MAX_DAYS
            else StorageMode.EXTREME_LONG
        )
        available_intervals = (
            ["minute", "hour", "day"]
            if storage_mode == StorageMode.FULL_MINUTE
            else ["hour", "day"]
        )
        return metadata.model_copy(
            update={
                "storage_mode": storage_mode,
                "available_intervals": available_intervals,
                "minute_stock_history": storage_mode == StorageMode.FULL_MINUTE,
            }
        )

    @staticmethod
    def _hour_index(minute_index: int, day_index: int) -> int:
        minute_in_day = (minute_index - 1) % TradingClock.minutes_per_day
        hour_slot = min(minute_in_day // 60, HOURS_PER_TRADING_DAY - 1)
        return day_index * HOURS_PER_TRADING_DAY + hour_slot

    @staticmethod
    def _sparse_cursor_minute(interval: str, cursor: int) -> int:
        if interval == "day":
            return cursor * TradingClock.minutes_per_day
        if interval == "hour":
            day_index = cursor // HOURS_PER_TRADING_DAY
            hour_slot = cursor % HOURS_PER_TRADING_DAY
            return day_index * TradingClock.minutes_per_day + hour_slot * 60
        return cursor

    def _run_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    def _safe_run_dir(self, run_id: str) -> Path:
        run_dir = (self.runs_dir / run_id).resolve()
        runs_dir = self.runs_dir.resolve()
        if run_dir.parent != runs_dir or run_dir.name != run_id:
            raise FileNotFoundError(run_id)
        return run_dir
