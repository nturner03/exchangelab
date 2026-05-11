from fastapi.testclient import TestClient

from exchangelab.api import routes
from exchangelab.main import app
from exchangelab.runs.manager import RunManager
from exchangelab.runs.store import RunStore
from exchangelab.simulation.models import RunConfig, Speed


def test_extreme_long_stock_minute_history_returns_conflict(tmp_path, monkeypatch) -> None:
    manager = RunManager(RunStore(tmp_path))
    monkeypatch.setattr(routes, "manager", manager)
    client = TestClient(app)

    response = client.post(
        "/api/runs",
        json=RunConfig(
            seed=46,
            stock_count=8,
            simulated_days=2_521,
            speed=Speed.MAX,
            start_paused=True,
            events_enabled=False,
        ).model_dump(mode="json"),
    )
    assert response.status_code == 200
    run_id = response.json()["run_id"]

    step_response = client.post(f"/api/runs/{run_id}/step")
    assert step_response.status_code == 200
    symbols = client.get(f"/api/runs/{run_id}/stocks").json()
    conflict = client.get(f"/api/runs/{run_id}/stocks/{symbols[0]}/history?interval=minute")

    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "stock_minute_history_unavailable"

    hour_response = client.get(f"/api/runs/{run_id}/stocks/{symbols[0]}/history?interval=hour")
    assert hour_response.status_code == 200
