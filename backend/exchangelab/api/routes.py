from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from exchangelab.api.schemas import HistoryCapabilities, SpeedUpdate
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

HISTORY_INTERVALS = {"minute", "5m", "hour", "day"}
AGGREGATE_INTERVALS = {"hour", "day"}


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


@router.delete("/runs/{run_id}", status_code=204)
async def delete_run(run_id: str) -> None:
    try:
        await manager.delete_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/history-capabilities", response_model=HistoryCapabilities)
async def get_history_capabilities(run_id: str) -> dict:
    try:
        return manager.store.read_history_capabilities(run_id)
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
    _validate_interval(interval)
    try:
        manager.get_run(run_id)
        return manager.store.read_market_history(
            run_id,
            interval=interval,
            from_time=_history_time(from_time),
            to_time=_history_time(to_time),
            limit=limit,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/sector-history")
async def get_sector_history(
    run_id: str,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    interval: str = "minute",
    limit: int | None = Query(default=None, ge=1, le=10000),
) -> list[dict]:
    _validate_interval(interval)
    try:
        manager.get_run(run_id)
        return manager.store.read_sector_history(
            run_id,
            interval=interval,
            from_time=_history_time(from_time),
            to_time=_history_time(to_time),
            limit=limit,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/stocks")
async def get_stocks(run_id: str) -> list[str]:
    try:
        manager.get_run(run_id)
        return manager.store.list_stock_symbols(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/stocks/{symbol}/history")
async def get_stock_history(
    run_id: str,
    symbol: str,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    interval: str = "minute",
    limit: int | None = Query(default=None, ge=1, le=5000),
) -> list[dict]:
    _validate_interval(interval)
    try:
        metadata = manager.get_run(run_id)
        if interval not in AGGREGATE_INTERVALS and not metadata.minute_stock_history:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "stock_minute_history_unavailable",
                    "message": "Stock minute history is unavailable for this run. Use interval=hour or interval=day.",
                    "storage_mode": metadata.storage_mode.value,
                    "available_intervals": ["hour", "day"],
                },
            )
        return manager.store.read_stock_history(
            run_id,
            symbol,
            interval=interval,
            from_time=_history_time(from_time),
            to_time=_history_time(to_time),
            limit=limit,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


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
    try:
        manager.get_run(run_id)
        return manager.store.read_events(
            run_id,
            target_type=target_type.value if target_type is not None else None,
            target=target,
            kind=kind.value if kind is not None else None,
            sentiment=sentiment.value if sentiment is not None else None,
            from_minute=from_minute,
            to_minute=to_minute,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/regimes", response_model=list[RegimeSegment])
async def get_regimes(run_id: str) -> list[dict]:
    try:
        manager.get_run(run_id)
        return manager.store.read_regimes(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


@router.get("/runs/{run_id}/replay-frame")
async def get_replay_frame(
    run_id: str,
    cursor: int = Query(default=0, ge=0),
    interval: str = "minute",
    symbols: str | None = None,
) -> dict:
    _validate_interval(interval)
    selected_symbols = [symbol.strip() for symbol in symbols.split(",") if symbol.strip()] if symbols else None
    try:
        metadata = manager.get_run(run_id)
        if interval not in AGGREGATE_INTERVALS and not metadata.minute_stock_history and selected_symbols:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "stock_minute_history_unavailable",
                    "message": "Stock minute replay is unavailable for this run. Use interval=hour or interval=day.",
                    "storage_mode": metadata.storage_mode.value,
                    "available_intervals": ["hour", "day"],
                },
            )
        return manager.store.read_replay_frame(run_id, cursor=cursor, interval=interval, symbols=selected_symbols)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc


def _validate_interval(interval: str) -> None:
    if interval not in HISTORY_INTERVALS:
        raise HTTPException(status_code=422, detail=f"Unsupported interval {interval!r}")


def _history_time(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.replace(tzinfo=None)
    return value.isoformat()
