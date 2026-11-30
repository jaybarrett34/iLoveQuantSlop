"""Data shapes the agents return to the API and the app.

These are agent-local. ``TurnResult.to_api`` produces the
``{messages, tool_calls, ui_actions}`` dict the API's ``Assistant`` protocol
expects, so nothing here has to live in ``ilqs.core``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ilqs.agents.router import RouteDecision
from ilqs.core.errors import ErrorCode

Role = Literal["user", "assistant", "tool"]


class ChatMessage(BaseModel):
    """One message in the conversation transcript.

    ``tool`` messages carry the tool name and the JSON result shown to the model.
    """

    role: Role
    content: str
    name: str | None = None
    tool_call_id: str | None = None


class ToolCallRecord(BaseModel):
    """One tool call made during a turn, with its outcome.

    Attributes:
        id: Call id (from the provider when it gives one).
        name: Tool name that actually ran.
        args: Arguments that actually ran.
        ok: Whether the tool succeeded.
        output: Tool output (``None`` on failure).
        error_code: ``E_TOOL_FAILED`` on failure.
        error: Failure message.
        external: True when the call ran outside the assistant (MCP via ``claude -p``).
        rerouted_from: Tool the model asked for, when the backtest router replaced it.
    """

    id: str
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    ok: bool
    output: Any = None
    error_code: str | None = None
    error: str | None = None
    external: bool = False
    rerouted_from: str | None = None


class NumberFlag(BaseModel):
    """A number, date or time in the reply that no tool output or user text supports."""

    model_config = ConfigDict(frozen=True)

    token: str
    error_code: str = str(ErrorCode.E_HALLUCINATED_NUMBER)


TurnStatus = Literal["ok", "tool_limit", "provider_error"]


class TurnResult(BaseModel):
    """Everything one assistant turn produced.

    Attributes:
        messages: Messages added this turn (user, tool results, final assistant reply).
        tool_calls: Every tool call, in order.
        ui_actions: What the app should show: ``backtest``, ``ticket``, ``confirm_strategy``.
        final_text: The assistant's reply.
        flags: Ungrounded numbers in the reply (``E_HALLUCINATED_NUMBER``).
        route: The backtest routing decision, when the request was a backtest.
        rounds: Provider calls made.
        status: ``ok``, ``tool_limit`` (stopped at the cap) or ``provider_error``.
        error_code: Set when ``status`` is ``provider_error``.
    """

    messages: list[ChatMessage] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    final_text: str = ""
    flags: list[NumberFlag] = Field(default_factory=list)
    route: RouteDecision | None = None
    rounds: int = 0
    status: TurnStatus = "ok"
    error_code: str | None = None

    def to_api(self) -> dict[str, Any]:
        """The ``{messages, tool_calls, ui_actions, flags}`` dict for ``ilqs.api``."""
        return {
            "messages": [{"role": m.role, "content": m.content} for m in self.messages],
            "tool_calls": [t.model_dump(mode="json") for t in self.tool_calls],
            "ui_actions": list(self.ui_actions),
            "flags": [f.token for f in self.flags],
        }
