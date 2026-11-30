"""Chat routes: one assistant turn over HTTP or WebSocket."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from ilqs.api.context import AppContext, ctx
from ilqs.api.schemas import ChatReply, ChatRequest
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error

router = APIRouter()
Ctx = Annotated[AppContext, Depends(ctx)]
log = get_logger("api.chat")


def run_turn(c: AppContext, req: ChatRequest) -> ChatReply:
    """Call the assistant, then make its ui_actions ready for the app (see ``resolve_actions``)."""
    history = [m.model_dump() for m in req.history]
    raw = c.assistant.turn(req.text, history, req.model or c.models.active)
    reply = ChatReply.model_validate(
        {
            "messages": [m for m in raw.get("messages", []) if m.get("role") != "user"],
            "tool_calls": raw.get("tool_calls", []),
            "ui_actions": c.resolve_actions(list(raw.get("ui_actions", []))),
        }
    )
    c.desk.events.emit(
        "chat_turn",
        tool_calls=[t.get("name") for t in reply.tool_calls],
        ui_actions=[a.get("type") for a in reply.ui_actions],
    )
    return reply


@router.post("/chat", response_model=ChatReply)
def chat(req: ChatRequest, c: Ctx) -> ChatReply:
    """One turn: ``{messages, tool_calls, ui_actions}``."""
    return run_turn(c, req)


@router.websocket("/ws/chat")
async def ws_chat(ws: WebSocket) -> None:
    """Send ``ChatRequest`` JSON; receive ``{"type": "reply", ...}`` or ``{"type": "error"}``."""
    c: AppContext = ws.app.state.ctx
    await ws.accept()
    try:
        while True:
            data = await ws.receive_json()
            try:
                reply = await asyncio.to_thread(run_turn, c, ChatRequest.model_validate(data))
                await ws.send_json({"type": "reply", **reply.model_dump(mode="json")})
            except (IlqsError, ValidationError) as e:
                code = e.code if isinstance(e, IlqsError) else ErrorCode.E_TOOL_FAILED
                log_error(log, code, "chat turn failed", detail=str(e)[:300])
                await ws.send_json(
                    {"type": "error", "error_code": str(code), "message": str(e)[:300]}
                )
    except WebSocketDisconnect:
        return
