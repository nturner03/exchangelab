from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from datetime import datetime, timezone

from exchangelab.runs.store import RunStore
from exchangelab.simulation.engine import SimulationEngine
from exchangelab.simulation.models import (
    MarketSnapshot,
    RunConfig,
    RunMetadata,
    RunStatus,
    Speed,
    StorageMode,
)

SPEED_INTERVAL_SECONDS = {
    Speed.ONE_X: 0.05,
    Speed.TEN_X: 0.02,
    Speed.HUNDRED_X: 0.005,
    Speed.MAX: 0.0,
}

SPEED_STEPS_PER_TICK = {
    Speed.ONE_X: 1,
    Speed.TEN_X: 1,
    Speed.HUNDRED_X: 3,
    Speed.MAX: 50,
}

FULL_MINUTE_MAX_DAYS = 2_520


@dataclass
class ActiveRun:
    metadata: RunMetadata
    engine: SimulationEngine
    task: asyncio.Task | None = None
    lock: asyncio.Lock | None = None


class RunManager:
    def __init__(self, store: RunStore | None = None) -> None:
        self.store = store or RunStore()
        self._active: dict[str, ActiveRun] = {}
        self._terminal_snapshots: dict[str, MarketSnapshot] = {}
        self._sequence = 0

    async def create_run(self, config: RunConfig) -> RunMetadata:
        self._sequence += 1
        run_id = datetime.now(timezone.utc).strftime(f"run_%Y%m%d_%H%M%S_{self._sequence:03d}")
        engine = SimulationEngine(run_id, config)
        now = datetime.now(timezone.utc)
        status = RunStatus.PAUSED if config.start_paused else RunStatus.RUNNING
        storage_mode = (
            StorageMode.FULL_MINUTE
            if config.simulated_days <= FULL_MINUTE_MAX_DAYS
            else StorageMode.EXTREME_LONG
        )
        available_intervals = (
            ["minute", "hour", "day"]
            if storage_mode == StorageMode.FULL_MINUTE
            else ["hour", "day"]
        )
        metadata = RunMetadata(
            run_id=run_id,
            config=config,
            status=status,
            created_at=now,
            updated_at=now,
            minute_index=0,
            total_minutes=engine.total_minutes,
            storage_mode=storage_mode,
            available_intervals=available_intervals,
            minute_stock_history=storage_mode == StorageMode.FULL_MINUTE,
        )
        self.store.create_run(metadata, engine.regime_segments)
        active = ActiveRun(metadata=metadata, engine=engine, lock=asyncio.Lock())
        self._active[run_id] = active
        self._terminal_snapshots.pop(run_id, None)
        engine.set_snapshot_status(status, config.speed)
        if status == RunStatus.RUNNING:
            active.task = asyncio.create_task(self._run_loop(run_id))
        return metadata

    async def pause(self, run_id: str) -> RunMetadata:
        active = self._require_active(run_id)
        self._assert_status(active.metadata.status, {RunStatus.RUNNING})
        async with active.lock:
            active.metadata = self._update_metadata(active.metadata, status=RunStatus.PAUSED)
            active.engine.set_snapshot_status(RunStatus.PAUSED, active.metadata.config.speed)
            self.store.write_metadata(active.metadata)
            return active.metadata

    async def resume(self, run_id: str) -> RunMetadata:
        active = self._require_active(run_id)
        self._assert_status(active.metadata.status, {RunStatus.PAUSED})
        async with active.lock:
            active.metadata = self._update_metadata(active.metadata, status=RunStatus.RUNNING)
            active.engine.set_snapshot_status(RunStatus.RUNNING, active.metadata.config.speed)
            self.store.write_metadata(active.metadata)
            if active.task is None or active.task.done():
                active.task = asyncio.create_task(self._run_loop(run_id))
            return active.metadata

    async def stop(self, run_id: str) -> RunMetadata:
        active = self._active.get(run_id)
        if active is None:
            metadata = self.store.load_metadata(run_id)
            if metadata.status in {RunStatus.STOPPED, RunStatus.COMPLETED, RunStatus.FAILED}:
                return metadata
            raise KeyError(run_id)
        self._assert_status(active.metadata.status, {RunStatus.RUNNING, RunStatus.PAUSED, RunStatus.CREATED})
        async with active.lock:
            active.metadata = self._update_metadata(active.metadata, status=RunStatus.STOPPING)
            self.store.write_metadata(active.metadata)
            active.metadata = self._finalize_active(active, RunStatus.STOPPED)
            self._active.pop(run_id, None)
            return active.metadata

    async def step(self, run_id: str) -> MarketSnapshot:
        active = self._require_active(run_id)
        self._assert_status(active.metadata.status, {RunStatus.PAUSED})
        async with active.lock:
            step = active.engine.step(RunStatus.PAUSED, active.metadata.config.speed)
            self.store.append_step(run_id, step.market, step.sectors, step.stocks, step.events, step.regimes)
            status = RunStatus.COMPLETED if active.engine.is_complete else RunStatus.PAUSED
            active.metadata = self._update_metadata(
                active.metadata,
                status=status,
                minute_index=active.engine.minute_index,
            )
            if status == RunStatus.COMPLETED:
                active.metadata = self._finalize_active(active, RunStatus.COMPLETED)
                self._active.pop(run_id, None)
            else:
                self.store.write_metadata(active.metadata)
            return step.snapshot.model_copy(update={"status": status})

    async def change_speed(self, run_id: str, speed: Speed) -> RunMetadata:
        active = self._require_active(run_id)
        if active.metadata.status in {RunStatus.STOPPED, RunStatus.COMPLETED, RunStatus.FAILED}:
            raise ValueError("Cannot change speed for a terminal run")
        async with active.lock:
            config = active.metadata.config.model_copy(update={"speed": speed})
            active.metadata = self._update_metadata(active.metadata, config=config)
            active.engine.config = config
            active.engine.set_snapshot_status(active.metadata.status, speed)
            self.store.write_metadata(active.metadata)
            return active.metadata

    def list_runs(self) -> list[RunMetadata]:
        by_id = {metadata.run_id: metadata for metadata in self.store.list_runs()}
        for run_id, active in self._active.items():
            by_id[run_id] = active.metadata
        return sorted(by_id.values(), key=lambda run: run.created_at, reverse=True)

    def get_run(self, run_id: str) -> RunMetadata:
        active = self._active.get(run_id)
        if active:
            return active.metadata
        return self.store.load_metadata(run_id)

    def latest_snapshot(self, run_id: str) -> MarketSnapshot | None:
        active = self._active.get(run_id)
        if active:
            return active.engine.latest_snapshot.model_copy(
                update={"status": active.metadata.status, "speed": active.metadata.config.speed}
            )
        return self._terminal_snapshots.get(run_id)

    async def delete_run(self, run_id: str) -> None:
        active = self._active.get(run_id)
        if active is not None:
            if active.lock is None:
                active.lock = asyncio.Lock()
            async with active.lock:
                active.metadata = self._update_metadata(active.metadata, status=RunStatus.STOPPING)
                self.store.write_metadata(active.metadata)
                if active.task is not None and not active.task.done():
                    active.task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await active.task
                active.engine.set_snapshot_status(RunStatus.STOPPED, active.metadata.config.speed)
                self._terminal_snapshots.pop(run_id, None)
                self._active.pop(run_id, None)
        elif not (self.store.runs_dir / run_id / "metadata.json").exists():
            raise FileNotFoundError(run_id)
        self._terminal_snapshots.pop(run_id, None)
        self.store.delete_run(run_id)

    async def _run_loop(self, run_id: str) -> None:
        active = self._require_active(run_id)
        try:
            while active.metadata.status == RunStatus.RUNNING and not active.engine.is_complete:
                steps = SPEED_STEPS_PER_TICK[active.metadata.config.speed]
                async with active.lock:
                    step_batch = []
                    for _ in range(steps):
                        if active.metadata.status != RunStatus.RUNNING or active.engine.is_complete:
                            break
                        step = active.engine.step(RunStatus.RUNNING, active.metadata.config.speed)
                        step_batch.append(
                            (step.market, step.sectors, step.stocks, step.events, step.regimes)
                        )
                    self.store.append_steps(run_id, step_batch)
                    status = RunStatus.COMPLETED if active.engine.is_complete else RunStatus.RUNNING
                    active.metadata = self._update_metadata(
                        active.metadata,
                        status=status,
                        minute_index=active.engine.minute_index,
                    )
                    if status == RunStatus.COMPLETED:
                        active.metadata = self._finalize_active(active, RunStatus.COMPLETED)
                        self._active.pop(run_id, None)
                        return
                    self.store.write_metadata(active.metadata)
                interval = SPEED_INTERVAL_SECONDS[active.metadata.config.speed]
                if interval:
                    await asyncio.sleep(interval)
                else:
                    await asyncio.sleep(0)
        except Exception:
            async with active.lock:
                active.metadata = self._update_metadata(active.metadata, status=RunStatus.FAILED)
                self.store.write_metadata(active.metadata)
            raise

    def _finalize_active(self, active: ActiveRun, status: RunStatus) -> RunMetadata:
        completed_at = datetime.now(timezone.utc)
        active.metadata = self._update_metadata(
            active.metadata,
            status=status,
            completed_at=completed_at,
            minute_index=active.engine.minute_index,
        )
        closed_regime = active.engine.close_open_regime()
        if closed_regime is not None:
            self.store.append_regimes(active.metadata.run_id, [closed_regime])
        active.engine.set_snapshot_status(status, active.metadata.config.speed)
        self._terminal_snapshots[active.metadata.run_id] = active.engine.latest_snapshot
        return self.store.finalize(active.metadata)

    @staticmethod
    def _update_metadata(metadata: RunMetadata, **updates) -> RunMetadata:
        updates.setdefault("updated_at", datetime.now(timezone.utc))
        return metadata.model_copy(update=updates)

    @staticmethod
    def _assert_status(status: RunStatus, allowed: set[RunStatus]) -> None:
        if status not in allowed:
            raise ValueError(f"Run status {status.value!r} is not valid for this action")

    def _require_active(self, run_id: str) -> ActiveRun:
        active = self._active.get(run_id)
        if active is None:
            raise KeyError(run_id)
        if active.lock is None:
            active.lock = asyncio.Lock()
        return active


manager = RunManager()
