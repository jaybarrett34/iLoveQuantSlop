"""Desk routes: health, bars, live market stream, state and orders."""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

import ilqs
from ilqs.api.context import AppContext, ctx
from ilqs.api.schemas import (
    ApproveRequest,
    ApproveResult,
    BarsResponse,
    CancelAllResponse,
    DraftRequest,
    FlattenResponse,
    HealthResponse,
    ModifyRequest,
    OkResponse,
    RejectRequest,
    StateMessage,
    SwitchRequest,
    TicketView,
)
from ilqs.core.models import Bar, DeskState
from ilqs.core.timeutil import utc

router = APIRouter()
Ctx = Annotated[AppContext, Depends(ctx)]
TIMEFRAMES = {"1m": 1, "5m": 5}
LOOKBACK = timedelta(days=5)


def resample(bars: list[Bar], minutes: int) -> list[Bar]:
    """Bars aggregated to ``minutes`` with the data package's RTH-anchored buckets."""
    if minutes == 1:
        return bars
    from ilqs.data.resample import resample as data_resample

    return data_resample(bars, minutes)


@router.get("/health", response_model=HealthResponse)
def health(c: Ctx) -> HealthResponse:
    """Liveness plus which implementation fills each slot."""
    s = c.services
    return HealthResponse(
        version=getattr(ilqs, "__version__", "0.1.0"),
        provider="fake" if s.fake else c.models.active,
        broker=s.components.get("broker", ""),
        offline=s.settings.offline,
        execution_enabled=s.settings.allow_execution,
        live_broker=s.live_broker,
        components=s.components,
    )


@router.get("/bars", response_model=BarsResponse)
def bars(
    c: Ctx,
    start: datetime | None = None,
    end: datetime | None = None,
    timeframe: Literal["1m", "5m"] = "1m",
    limit: Annotated[int, Query(ge=1, le=20_000)] = 390,
) -> BarsResponse:
    """Bars in ``[start, end)``; by default the last ``limit`` bars before desk time.

    Without ``start`` the lookback spans at least ``LOOKBACK`` so the closed hours
    between sessions do not leave the chart short of ``limit`` bars.
    """
    c.desk.prime()
    minutes = TIMEFRAMES[timeframe]
    stop = utc(end) if end else c.desk.now()
    if start:
        raw = c.services.bars.bars(utc(start), stop)
    else:
        # Ask for just enough first (fast on the live gateway); widen to LOOKBACK only
        # when closed hours between sessions leave the window short.
        need = timedelta(minutes=limit * minutes)
        raw = c.services.bars.bars(stop - need * 1.5 - timedelta(hours=1), stop)
        if len(raw) < limit * minutes:
            raw = c.services.bars.bars(stop - max(need, LOOKBACK), stop)
    out = resample(raw, minutes)[-limit:]
    return BarsResponse(
        source=c.services.components.get("bars", "bars"), timeframe=timeframe, bars=out
    )


@router.websocket("/ws/market")
async def ws_market(ws: WebSocket) -> None:
    """Desk state first, then ``{"type": "bar"}``, ``"fill"`` and ``"state"`` messages."""
    c: AppContext = ws.app.state.ctx
    await ws.accept()
    q = c.hub.subscribe()
    try:
        await ws.send_json(StateMessage(state=c.desk.state()).model_dump(mode="json"))
        while (msg := await q.get()) is not None:
            await ws.send_json(msg)
        with contextlib.suppress(RuntimeError):
            await ws.close()
    except WebSocketDisconnect:
        pass
    finally:
        c.hub.unsubscribe(q)


@router.get("/state", response_model=DeskState)
def state(c: Ctx) -> DeskState:
    """Position, working orders, day P&L, auto-approve state and account."""
    return c.desk.state()


@router.post("/orders/draft", response_model=TicketView)
def draft(req: DraftRequest, c: Ctx) -> TicketView:
    """Check and store a ticket. Sends it only if auto-approve releases it."""
    return c.desk.draft(req)


@router.post("/orders/approve", response_model=ApproveResult)
def approve(req: ApproveRequest, c: Ctx) -> ApproveResult:
    """Human click: re-check and send a drafted ticket."""
    return c.desk.approve(req.client_id, req.ticket)


@router.post("/orders/modify", response_model=DeskState)
def modify(req: ModifyRequest, c: Ctx) -> DeskState:
    """Human drag on the chart: move a working entry, stop or target."""
    return c.desk.modify_line(req.order_id, req.price)


@router.post("/orders/reject", response_model=OkResponse)
def reject(req: RejectRequest, c: Ctx) -> OkResponse:
    """Drop an unsent ticket."""
    c.desk.reject(req.client_id)
    return OkResponse()


@router.post("/orders/cancel_all", response_model=CancelAllResponse)
def cancel_all(c: Ctx) -> CancelAllResponse:
    """Cancel every working order; returns the new desk state."""
    n = c.desk.cancel_all()
    return CancelAllResponse(**c.desk.state().model_dump(), cancelled=n)


@router.post("/orders/flatten", response_model=FlattenResponse)
def flatten(c: Ctx) -> FlattenResponse:
    """Cancel everything and close the position; returns the new desk state."""
    fills = c.desk.flatten()
    return FlattenResponse(**c.desk.state().model_dump(), fills=fills)


@router.post("/settings/auto_approve", response_model=DeskState)
def auto_approve(req: SwitchRequest, c: Ctx) -> DeskState:
    """Turn auto-approve on or off (a human action only)."""
    return c.desk.set_auto_approve(req.enabled)
