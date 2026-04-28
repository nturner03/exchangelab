from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from exchangelab.runs.manager import manager

router = APIRouter()


@router.websocket("/ws/runs/{run_id}/live")
async def live_run(websocket: WebSocket, run_id: str) -> None:
    await websocket.accept()
    try:
        while True:
            snapshot = manager.latest_snapshot(run_id)
            if snapshot is None:
                await websocket.send_json({"type": "error", "message": "Run is not active"})
                return
            await websocket.send_json(snapshot.model_dump(mode="json"))
            if snapshot.status.value in {"stopped", "completed", "failed"}:
                return
            await asyncio.sleep(0.075)
    except WebSocketDisconnect:
        return
