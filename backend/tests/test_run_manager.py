import asyncio

import pytest

from exchangelab.runs.manager import RunManager
from exchangelab.runs.store import RunStore
from exchangelab.simulation.models import RunConfig, RunStatus, Speed


@pytest.mark.asyncio
async def test_paused_run_does_not_advance_until_step(tmp_path) -> None:
    manager = RunManager(RunStore(tmp_path))
    config = RunConfig(seed=1, stock_count=8, simulated_days=1, speed=Speed.ONE_X, start_paused=True)

    metadata = await manager.create_run(config)
    await asyncio.sleep(0.02)

    assert manager.get_run(metadata.run_id).minute_index == 0

    snapshot = await manager.step(metadata.run_id)

    assert snapshot.minute_index == 1
    assert manager.get_run(metadata.run_id).minute_index == 1
    assert len(manager.store.read_market_history(metadata.run_id)) == 1

    stopped = await manager.stop(metadata.run_id)
    assert stopped.status == RunStatus.STOPPED
    assert manager.store.load_summary(metadata.run_id)["simulated_minutes"] == 1


@pytest.mark.asyncio
async def test_resume_advances_and_pause_freezes(tmp_path) -> None:
    manager = RunManager(RunStore(tmp_path))
    config = RunConfig(seed=2, stock_count=8, simulated_days=1, speed=Speed.ONE_X, start_paused=True)

    metadata = await manager.create_run(config)
    await manager.resume(metadata.run_id)
    await asyncio.sleep(0.07)
    await manager.pause(metadata.run_id)
    advanced = manager.get_run(metadata.run_id).minute_index
    await asyncio.sleep(0.07)

    assert advanced > 0
    assert manager.get_run(metadata.run_id).minute_index == advanced

    stopped = await manager.stop(metadata.run_id)
    assert stopped.status == RunStatus.STOPPED


@pytest.mark.asyncio
async def test_running_run_completes_without_stop(tmp_path) -> None:
    manager = RunManager(RunStore(tmp_path))
    config = RunConfig(seed=3, stock_count=8, simulated_days=1, speed=Speed.MAX)

    metadata = await manager.create_run(config)

    for _ in range(100):
        current = manager.get_run(metadata.run_id)
        if current.status == RunStatus.COMPLETED:
            break
        await asyncio.sleep(0.01)

    completed = manager.get_run(metadata.run_id)
    latest_snapshot = manager.latest_snapshot(metadata.run_id)

    assert completed.status == RunStatus.COMPLETED
    assert completed.minute_index == completed.total_minutes
    assert manager.store.load_summary(metadata.run_id)["status"] == RunStatus.COMPLETED
    assert manager.store.read_regimes(metadata.run_id)[-1]["end_minute"] == completed.total_minutes
    assert latest_snapshot is not None
    assert latest_snapshot.status == RunStatus.COMPLETED


@pytest.mark.asyncio
async def test_delete_active_run_removes_persisted_files(tmp_path) -> None:
    manager = RunManager(RunStore(tmp_path))
    config = RunConfig(seed=4, stock_count=8, simulated_days=1, speed=Speed.ONE_X)

    metadata = await manager.create_run(config)
    await asyncio.sleep(0.02)
    await manager.delete_run(metadata.run_id)

    assert not (tmp_path / metadata.run_id).exists()
    with pytest.raises(FileNotFoundError):
        manager.get_run(metadata.run_id)
