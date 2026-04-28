from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, TypeAlias

from exchangelab.analytics.metrics import summarize_run
from exchangelab.config import RUNS_DIR
from exchangelab.simulation.models import (
    MarketPoint,
    RegimeSegment,
    RunMetadata,
    RunStatus,
    SectorPoint,
    SimulationEvent,
    StockPoint,
)

JsonlRow: TypeAlias = dict | str


class RunStore:
    def __init__(self, runs_dir: Path = RUNS_DIR) -> None:
        self.runs_dir = runs_dir
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    def create_run(self, metadata: RunMetadata, regimes: Iterable[RegimeSegment]) -> None:
        run_dir = self._run_dir(metadata.run_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        self.write_metadata(metadata)
        for filename in ("market.jsonl", "sectors.jsonl", "stocks.jsonl", "events.jsonl"):
            (run_dir / filename).write_text("")
        self._append_jsonl_many(
            run_dir / "regimes.jsonl",
            [regime.model_dump_json() for regime in regimes],
        )

    def write_metadata(self, metadata: RunMetadata) -> None:
        path = self._run_dir(metadata.run_id) / "metadata.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(metadata.model_dump(mode="json"), indent=2))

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
        run_dir = self._run_dir(run_id)
        self._append_jsonl_many(run_dir / "market.jsonl", [market.model_dump_json()])
        self._append_jsonl_many(
            run_dir / "sectors.jsonl",
            [sector.model_dump_json() for sector in sectors],
        )
        self._append_jsonl_many(
            run_dir / "stocks.jsonl",
            [stock.model_dump_json() for stock in stocks],
        )
        self._append_jsonl_many(
            run_dir / "events.jsonl",
            [event.model_dump_json() for event in events],
        )
        self.append_regimes(run_id, regimes or [])

    def append_regimes(self, run_id: str, regimes: Iterable[RegimeSegment]) -> None:
        self._append_jsonl_many(
            self._run_dir(run_id) / "regimes.jsonl",
            [regime.model_dump_json() for regime in regimes],
        )

    def finalize(self, metadata: RunMetadata) -> RunMetadata:
        market_rows = self.read_jsonl(metadata.run_id, "market.jsonl")
        stock_rows = self.read_jsonl(metadata.run_id, "stocks.jsonl")
        summary = summarize_run(
            metadata.run_id,
            metadata.status,
            metadata.config.simulated_days,
            market_rows,
            stock_rows,
            self.read_jsonl(metadata.run_id, "events.jsonl"),
            self.read_regimes(metadata.run_id),
            metadata.config.stock_count,
        )
        run_dir = self._run_dir(metadata.run_id)
        (run_dir / "summary.json").write_text(json.dumps(summary.model_dump(mode="json"), indent=2))
        finalized = metadata.model_copy(update={"summary": summary.model_dump(mode="json")})
        self.write_metadata(finalized)
        return finalized

    def load_summary(self, run_id: str) -> dict:
        path = self._run_dir(run_id) / "summary.json"
        if path.exists():
            return json.loads(path.read_text())
        metadata = self.load_metadata(run_id)
        summary = summarize_run(
            metadata.run_id,
            metadata.status,
            metadata.config.simulated_days,
            self.read_jsonl(run_id, "market.jsonl"),
            self.read_jsonl(run_id, "stocks.jsonl"),
            self.read_jsonl(run_id, "events.jsonl"),
            self.read_regimes(run_id),
            metadata.config.stock_count,
        )
        return summary.model_dump(mode="json")

    def read_jsonl(self, run_id: str, filename: str) -> list[dict]:
        path = self._run_dir(run_id) / filename
        if not path.exists():
            return []
        rows = []
        for line in path.read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows

    def list_stock_symbols(self, run_id: str) -> list[str]:
        rows = self.read_jsonl(run_id, "stocks.jsonl")
        return sorted({row["symbol"] for row in rows})

    def read_regimes(self, run_id: str) -> list[dict]:
        rows = self.read_jsonl(run_id, "regimes.jsonl")
        latest_by_start: dict[int, dict] = {}
        for row in rows:
            latest_by_start[int(row["start_minute"])] = row
        return [latest_by_start[start] for start in sorted(latest_by_start)]

    def _run_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    @staticmethod
    def _append_jsonl(path: Path, row: dict) -> None:
        RunStore._append_jsonl_many(path, [row])

    @staticmethod
    def _append_jsonl_many(path: Path, rows: Iterable[JsonlRow]) -> None:
        serialized_rows = [
            row if isinstance(row, str) else json.dumps(row, separators=(",", ":"))
            for row in rows
        ]
        if not serialized_rows:
            return
        with path.open("a", encoding="utf-8") as file:
            file.write("\n".join(serialized_rows))
            file.write("\n")
