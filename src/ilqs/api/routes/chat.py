"""Chat routes: one assistant turn over HTTP or WebSocket."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from ilqs.agents.models import ToolCallRecord
from ilqs.api import chat_context
from ilqs.api.context import AppContext, ctx
from ilqs.api.schemas import UI_ACTION, ChatProgress, ChatReply, ChatRequest, ChatSocketError
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error

router = APIRouter()
Ctx = Annotated[AppContext, Depends(ctx)]
log = get_logger("api.chat")


def run_turn(
    c: AppContext,
    req: ChatRequest,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> ChatReply:
    """Call the assistant, then make its ui_actions ready for the app (see ``resolve_actions``).

    Every tool call is checked as a ``ToolCallRecord`` and every resolved ui_action
    as one ``UiAction``, so the reply always matches the wire contract.
    """
    history = [m.model_dump() for m in req.history]
    context = chat_context.build(c, req)
    raw = c.assistant.turn(
        req.text, history, req.model or c.models.active, context=context, on_event=on_event
    )
    actions = c.resolve_actions(list(raw.get("ui_actions", [])))
    reply = ChatReply.model_validate(
        {
            "messages": [m for m in raw.get("messages", []) if m.get("role") != "user"],
            "tool_calls": [
                ToolCallRecord.model_validate(t).model_dump(mode="json")
                for t in raw.get("tool_calls", [])
            ],
            "ui_actions": [
                UI_ACTION.dump_python(UI_ACTION.validate_python(a), mode="json") for a in actions
            ],
            "flags": raw.get("flags", []),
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
    """Send ``ChatRequest`` JSON; receive ``progress`` events, then ``reply`` or ``error``.

    Progress is per step (thinking, tool start, tool done). The reply text arrives whole:
    the Claude CLI provider returns it in one piece, and the app reveals it progressively.
    """
    c: AppContext = ws.app.state.ctx
    await ws.accept()
    loop = asyncio.get_running_loop()
    try:
        while True:
            data = await ws.receive_json()
            queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

            def sink(ev: dict[str, Any], q: asyncio.Queue[dict[str, Any]] = queue) -> None:
                msg = ChatProgress.model_validate(ev).model_dump(mode="json")
                loop.call_soon_threadsafe(q.put_nowait, msg)

            try:
                req = ChatRequest.model_validate(data)
                task = asyncio.create_task(asyncio.to_thread(run_turn, c, req, sink))
                while not task.done() or not queue.empty():
                    try:
                        msg = await asyncio.wait_for(queue.get(), timeout=0.1)
                    except TimeoutError:
                        continue
                    await ws.send_json(msg)
                reply = task.result()
                await ws.send_json({"type": "reply", **reply.model_dump(mode="json")})
            except (IlqsError, ValidationError) as e:
                code = e.code if isinstance(e, IlqsError) else ErrorCode.E_TOOL_FAILED
                log_error(log, code, "chat turn failed", detail=str(e)[:300])
                err = ChatSocketError(error_code=str(code), message=str(e)[:300])
                await ws.send_json(err.model_dump(mode="json"))
    except WebSocketDisconnect:
        return
