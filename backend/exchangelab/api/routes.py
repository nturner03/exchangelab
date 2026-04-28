from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from exchangelab.api.schemas import SpeedUpdate
from exchangelab.runs.manager import manager
from exchangelab.simulation.models import (
    EventKind,
    EventSentiment,
    EventTargetType,
    MarketSnapshot,
    RegimeSegment,
    RunConfig,
    RunMetadata,
    RunSummary,
    SimulationEvent,
)

router = APIRouter()


@router.post("/runs", response_model=RunMetadata)
async def create_run(config: RunConfig) -> RunMetadata:
    return await manager.create_run(config)


@router.get("/runs", response_model=list[RunMetadata])
async def list_runs() -> list[RunMetadata]:
    return manager.list_runs()


@router.get("/runs/{run_id}", response_model=RunMetadata)
async def get_run(run_id: str) -> RunMetadata:
    try:
        return manager.get_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.post("/runs/{run_id}/pause", response_model=RunMetadata)
async def pause_run(run_id: str) -> RunMetadata:
    try:
        return await manager.pause(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Active run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runs/{run_id}/resume", response_model=RunMetadata)
async def resume_run(run_id: str) -> RunMetadata:
    try:
        return await manager.resume(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Active run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runs/{run_id}/stop", response_model=RunMetadata)
async def stop_run(run_id: str) -> RunMetadata:
    try:
        return await manager.stop(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Active run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runs/{run_id}/step", response_model=MarketSnapshot)
async def step_run(run_id: str) -> MarketSnapshot:
    try:
        return await manager.step(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Active run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/runs/{run_id}/speed", response_model=RunMetadata)
async def update_speed(run_id: str, update: SpeedUpdate) -> RunMetadata:
    try:
        return await manager.change_speed(run_id, update.speed)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Active run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/runs/{run_id}/summary", response_model=RunSummary)
async def get_summary(run_id: str) -> dict:
    try:
        return manager.store.load_summary(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/market-history")
async def get_market_history(
    run_id: str,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    interval: str = "minute",
    limit: int | None = Query(default=None, ge=1, le=5000),
) -> list[dict]:
    return _filter_history(manager.store.read_jsonl(run_id, "market.jsonl"), from_time, to_time, interval, limit)


@router.get("/runs/{run_id}/sector-history")
async def get_sector_history(
    run_id: str,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    interval: str = "minute",
    limit: int | None = Query(default=None, ge=1, le=10000),
) -> list[dict]:
    return _filter_history(manager.store.read_jsonl(run_id, "sectors.jsonl"), from_time, to_time, interval, limit)


@router.get("/runs/{run_id}/stocks")
async def get_stocks(run_id: str) -> list[str]:
    return manager.store.list_stock_symbols(run_id)


@router.get("/runs/{run_id}/stocks/{symbol}/history")
async def get_stock_history(
    run_id: str,
    symbol: str,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    interval: str = "minute",
    limit: int | None = Query(default=None, ge=1, le=5000),
) -> list[dict]:
    rows = [row for row in manager.store.read_jsonl(run_id, "stocks.jsonl") if row["symbol"] == symbol]
    return _filter_history(rows, from_time, to_time, interval, limit)


@router.get("/runs/{run_id}/events", response_model=list[SimulationEvent])
async def get_events(
    run_id: str,
    target_type: EventTargetType | None = None,
    target: str | None = None,
    kind: EventKind | None = None,
    sentiment: EventSentiment | None = None,
    from_minute: int | None = Query(default=None, alias="from"),
    to_minute: int | None = Query(default=None, alias="to"),
) -> list[dict]:
    rows = manager.store.read_jsonl(run_id, "events.jsonl")
    if target_type is not None:
        rows = [row for row in rows if row.get("target_type") == target_type.value]
    if target is not None:
        rows = [row for row in rows if row.get("target") == target]
    if kind is not None:
        rows = [row for row in rows if row.get("kind") == kind.value]
    if sentiment is not None:
        rows = [row for row in rows if row.get("sentiment") == sentiment.value]
    if from_minute is not None:
        rows = [row for row in rows if int(row.get("start_minute", 0)) >= from_minute]
    if to_minute is not None:
        rows = [row for row in rows if int(row.get("start_minute", 0)) <= to_minute]
    return rows


@router.get("/runs/{run_id}/regimes", response_model=list[RegimeSegment])
async def get_regimes(run_id: str) -> list[dict]:
    return manager.store.read_regimes(run_id)


def _filter_history(
    rows: list[dict],
    from_time: datetime | None,
    to_time: datetime | None,
    interval: str,
    limit: int | None,
) -> list[dict]:
    filtered = rows
    if from_time:
        filtered = [row for row in filtered if datetime.fromisoformat(row["sim_time"]) >= from_time]
    if to_time:
        filtered = [row for row in filtered if datetime.fromisoformat(row["sim_time"]) <= to_time]
    stride = {"minute": 1, "5m": 5, "hour": 60, "day": 390}.get(interval, 1)
    if stride > 1:
        filtered = [row for row in filtered if int(row["minute_index"]) % stride == 0]
    if limit:
        filtered = filtered[-limit:]
    return filtered
