"""Backtest routes: create a run, then stream its events over WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from ilqs.api.context import AppContext, ctx
from ilqs.api.schemas import BacktestErrorPayload, BacktestRequest, BacktestStarted
from ilqs.api.streams import bar_delay
from ilqs.core.errors import IlqsError
from ilqs.core.models import BacktestEvent

router = APIRouter()
Ctx = Annotated[AppContext, Depends(ctx)]


@router.post("/backtest", response_model=BacktestStarted)
def start(req: BacktestRequest, c: Ctx) -> BacktestStarted:
    """Register a run. The strategy must exist; events stream from ``ws_path``."""
    c.services.strategies.get(req.strategy)
    run_id = c.jobs.create(req)
    return BacktestStarted(
        run_id=run_id, mode=req.mode, strategy=req.strategy, ws_path=f"/ws/backtest/{run_id}"
    )


@router.websocket("/ws/backtest/{run_id}")
async def stream(
    ws: WebSocket, run_id: str, speed: Annotated[float | None, Query(gt=0, le=10_000)] = None
) -> None:
    """Send each ``BacktestEvent`` as JSON, pacing ``bar`` events; the last is ``summary``."""
    c: AppContext = ws.app.state.ctx
    await ws.accept()
    req = c.jobs.pending.get(run_id)
    try:
        events = await asyncio.to_thread(c.jobs.events, run_id)
    except IlqsError as e:
        events = [
            BacktestEvent(
                run_id=run_id,
                seq=0,
                kind="error",
                payload=BacktestErrorPayload(error_code=str(e.code), message=e.message).model_dump(
                    mode="json"
                ),
            )
        ]
    delay = bar_delay(events, c.services.pace_seconds, speed or (req.speed if req else 1.0))
    try:
        for ev in events:
            await ws.send_json(ev.model_dump(mode="json"))
            if ev.kind == "bar" and delay > 0:
                await asyncio.sleep(delay)
        with contextlib.suppress(RuntimeError):
            await ws.close()
    except WebSocketDisconnect:
        return
