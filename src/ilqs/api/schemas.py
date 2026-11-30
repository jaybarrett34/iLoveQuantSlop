"""Request and response bodies for the HTTP API. Core contracts are reused, not redefined.

Shapes follow the app's wire contract (``app/src/api/types.ts``). Requests that
the app decorates with view-only fields (for example the chat ``view``) ignore
unknown keys.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ilqs.core.models import (
    Bar,
    BracketOrder,
    DeskState,
    Fill,
    GuardrailVerdict,
    OrderSource,
    Side,
    StrategySpec,
)
from ilqs.guardrail.policy import AutoApproveDecision

CLIENT_ID = r"^[A-Za-z0-9_.:-]{1,64}$"


class Body(BaseModel):
    """Base for API responses: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class Loose(BaseModel):
    """Base for requests the app decorates with extra view state: unknown fields are ignored."""

    model_config = ConfigDict(extra="ignore")


class ErrorBody(Body):
    error_code: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(Body):
    status: Literal["ok"] = "ok"
    version: str
    provider: str
    broker: str
    offline: bool
    execution_enabled: bool
    live_broker: bool
    components: dict[str, str]


class BarsResponse(Body):
    source: str
    timeframe: str
    bars: list[Bar]


# ── chat ─────────────────────────────────────────────────────────────────────


class ChatMessage(Loose):
    role: Literal["user", "assistant", "system", "tool"]
    content: str


class ChatRequest(Loose):
    text: str = Field(min_length=1, max_length=8000)
    model: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)
    strategy: str | None = None
    view: Literal["live", "backtest"] | None = None


class ChatReply(Body):
    messages: list[ChatMessage]
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


# ── backtests ────────────────────────────────────────────────────────────────


class BacktestRequest(Loose):
    strategy: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    mode: Literal["prior_data", "monte_carlo"] = "prior_data"
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    seed: int = Field(default=7, ge=0)
    runs: int = Field(default=100, ge=1, le=1000)
    speed: float = Field(default=1.0, gt=0, le=10_000)


class BacktestStarted(Body):
    run_id: str
    mode: str
    strategy: str
    ws_path: str


# ── strategies ───────────────────────────────────────────────────────────────


class StrategyDoc(Body):
    spec: StrategySpec
    yaml: str


class StrategyList(Body):
    strategies: list[StrategyDoc]


class SaveStrategyRequest(Loose):
    spec: StrategySpec | None = None
    yaml: str | None = None


class SaveStrategyResponse(Body):
    ok: bool
    name: str
    path: str
    spec: StrategySpec
    yaml: str


# ── orders ───────────────────────────────────────────────────────────────────


class DraftRequest(Loose):
    side: Side
    qty: int = Field(default=1, ge=1, le=50)
    price: float = Field(gt=0)
    stop_loss: float = Field(gt=0)
    take_profit: float = Field(gt=0)
    note: str = ""
    calibrated_confidence: float | None = Field(default=None, ge=0, le=1)
    source: OrderSource = OrderSource.HUMAN
    client_id: str | None = Field(default=None, pattern=CLIENT_ID)


class SubmitResponse(Body):
    client_id: str
    broker_order_id: str
    duplicate: bool
    source: OrderSource


class TicketView(Body):
    """A checked ticket as the order card shows it; ``type`` makes it a ui_action."""

    type: Literal["ticket"] = "ticket"
    ticket: BracketOrder
    verdict: GuardrailVerdict
    auto: AutoApproveDecision
    risk_usd: float
    reward_usd: float
    calibrated_confidence: float | None = None
    submitted: SubmitResponse | None = None


class ApproveRequest(Loose):
    client_id: str = Field(pattern=CLIENT_ID)
    ticket: BracketOrder | None = None


class ApproveResult(Body):
    accepted: bool
    message: str
    verdict: GuardrailVerdict | None = None
    submitted: SubmitResponse | None = None
    error_code: str | None = None
    state: DeskState


class RejectRequest(Loose):
    client_id: str = Field(pattern=CLIENT_ID)


class OkResponse(Body):
    ok: bool = True


class CancelAllResponse(DeskState):
    cancelled: int


class FlattenResponse(DeskState):
    fills: list[Fill]


class SwitchRequest(Loose):
    enabled: bool


# ── results, labels, models ──────────────────────────────────────────────────


class ResultsList(Body):
    results: list[str]


class LabelSets(Body):
    sets: list[str]


class LabelSaveResult(Body):
    ok: bool
    rows: int
    path: str


class LabelExportResult(Body):
    ok: bool
    path: str


class NewModel(Loose):
    name: str = Field(min_length=1, max_length=64)
    kind: Literal["openai_compat", "ollama"] = "openai_compat"
    base_url: str = Field(pattern=r"^https?://")
    model: str = Field(min_length=1)


class ModelSettingsUpdate(Loose):
    add: NewModel | None = None
    active: str | None = None
    offline: bool | None = None


class ModelEntry(Body):
    name: str
    kind: Literal["claude", "gemini", "openai_compat", "ollama"]
    model: str
    base_url: str | None = None
    available: bool
    builtin: bool
    detail: str = ""


class ModelSettings(Body):
    models: list[ModelEntry]
    active: str
    offline: bool
