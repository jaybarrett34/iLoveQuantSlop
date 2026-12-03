"""The wire contract: every request and response body of the HTTP and WebSocket API.

This module is the single source of the contract. Core contracts are reused,
not redefined. ``WIRE_MODELS`` lists every top-level model that crosses the
wire; ``ilqs.api.contract`` dumps their JSON schemas to
``app/src/api/contract.json``, ``tests/api/test_contract.py`` keeps that file in
step with this module, and ``app/scripts/check-contract.mjs`` fails the app
build when ``app/src/api/types.ts`` drifts from it. Requests ignore unknown keys.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from ilqs.agents.models import ToolCallRecord
from ilqs.core.models import (
    BacktestEvent,
    BacktestStats,
    Bar,
    BracketOrder,
    CheckResult,
    DeskState,
    Fill,
    GuardrailVerdict,
    MarketCall,
    MonteCarloSummary,
    OrderSource,
    Side,
    StrategySpec,
)
from ilqs.guardrail.policy import AutoApproveDecision
from ilqs.labels.rubric import RubricDimension
from ilqs.labels.schema import ReviewToScore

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


# ── market stream (WS /ws/market) ────────────────────────────────────────────


class StateMessage(Body):
    type: Literal["state"] = "state"
    state: DeskState


class BarMessage(Body):
    type: Literal["bar"] = "bar"
    bar: Bar


class TickMessage(Body):
    """The forming (not yet closed) 1-minute bar, sent several times a second."""

    type: Literal["tick"] = "tick"
    bar: Bar


class FillMessage(Body):
    type: Literal["fill"] = "fill"
    fill: Fill


MarketMessage = Annotated[
    StateMessage | BarMessage | TickMessage | FillMessage, Field(discriminator="type")
]


# ── chat ─────────────────────────────────────────────────────────────────────


class ChatMessage(Loose):
    role: Literal["user", "assistant", "system", "tool"]
    content: str


class ChartContext(Loose):
    """What the trader has on the chart, so the model reads the same picture."""

    timeframe: Literal["1m", "5m"] = "1m"
    emas: list[int] = Field(default_factory=list, max_length=6)


ChatScope = Literal["desk", "voice", "strategies", "results", "journal"]


class ChatRequest(Loose):
    text: str = Field(min_length=1, max_length=8000)
    model: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)
    strategy: str | None = None
    view: Literal["live", "backtest"] | None = None
    scope: ChatScope = "desk"
    chart: ChartContext | None = None


class ChatProgress(Body):
    """``WS /ws/chat`` progress during a turn, before the ``reply``."""

    type: Literal["progress"] = "progress"
    stage: Literal["thinking", "tool_start", "tool_done"]
    name: str | None = None
    ok: bool | None = None
    step: int = 0


class ChatReply(Body):
    """One assistant turn. ``tool_calls`` items are ``ToolCallRecord`` and
    ``ui_actions`` items are one of ``UiAction`` (validated by the chat route;
    kept as dicts here so an unresolved assistant turn also validates)."""

    messages: list[ChatMessage]
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


class ChatSocketError(Body):
    """``WS /ws/chat`` answer when a turn fails (a success is ``{"type": "reply"}`` + ChatReply)."""

    type: Literal["error"] = "error"
    error_code: str
    message: str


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
    mode: Literal["prior_data", "monte_carlo"]
    strategy: str
    ws_path: str


class BacktestStartPayload(Body):
    """Payload of the ``start`` event on ``WS /ws/backtest/{run_id}``."""

    mode: Literal["prior_data", "monte_carlo"]
    strategy: str
    bars_total: int
    warmup_bars: int
    seed: int
    date: str | None = None
    simulated_fills: bool


class BacktestErrorPayload(Body):
    """Payload of an ``error`` event."""

    error_code: str
    message: str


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
    confidence: float | None = Field(
        default=None, ge=0, le=1, description="Stated confidence; the server calibrates it"
    )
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
    calibration: Literal["isotonic", "identity"] = "identity"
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


class ModifyRequest(Loose):
    """A chart drag: move one working order (``OrderLine.order_id``) to ``price``."""

    order_id: str = Field(min_length=1, max_length=80)
    price: float = Field(gt=0)


class OkResponse(Body):
    ok: bool = True


class CancelAllResponse(DeskState):
    cancelled: int


class FlattenResponse(DeskState):
    fills: list[Fill]


class SwitchRequest(Loose):
    enabled: bool


# ── chat ui actions ──────────────────────────────────────────────────────────


class BacktestAction(Body):
    """Show a backtest run; the app streams it from ``/ws/backtest/{run_id}``."""

    type: Literal["backtest"] = "backtest"
    mode: Literal["prior_data", "monte_carlo"]
    run_id: str
    strategy: str | None = None
    date: str | None = None
    seed: int | None = None
    runs: int | None = None
    tool: str | None = None


class ConfirmStrategyAction(Body):
    """Open the strategy confirm window on a proposed spec (nothing is saved yet)."""

    type: Literal["confirm_strategy"] = "confirm_strategy"
    spec: StrategySpec
    yaml: str


class SignalAction(Body):
    """Show a market call with its calibrated confidence and checks."""

    type: Literal["signal"] = "signal"
    call: MarketCall
    calibrated_confidence: float | None = None
    checks: list[CheckResult] = Field(default_factory=list)


class ErrorAction(Body):
    """An action the backend could not prepare (for example a ticket the guardrail refused)."""

    type: Literal["error"] = "error"
    error_code: str
    message: str


UiAction = Annotated[
    TicketView | BacktestAction | ConfirmStrategyAction | SignalAction | ErrorAction,
    Field(discriminator="type"),
]
UI_ACTION: TypeAdapter[Any] = TypeAdapter(UiAction)


# ── results, labels, notes ───────────────────────────────────────────────────


class ResultsList(Body):
    results: list[str]


class LabelSets(Body):
    sets: list[str]


class LabelRows(Body):
    """One label set's CSV rows (sorted by id), each cell as text plus an ``id`` key."""

    set: str
    rows: list[dict[str, str]]


class LabelSaveRequest(Loose):
    """One row to insert or replace by its id column."""

    row: dict[str, Any]


class LabelSaveResult(Body):
    ok: bool
    rows: int
    path: str


class LabelExportResult(Body):
    ok: bool
    path: str


class RubricResponse(Body):
    dimensions: list[RubricDimension]


class ReviewQueue(Body):
    items: list[ReviewToScore]


class GenerateReviewsRequest(Loose):
    count: int = Field(default=5, ge=1, le=20)
    strategy: str = Field(default="trend_pullback", pattern=r"^[a-z0-9_]{1,64}$")
    model: str | None = None
    stub: bool = False
    seed: int | None = None


class GenerateReviewsResult(Body):
    added: int
    total: int
    produced_by: str


class ProjectXStatus(Body):
    configured: bool
    user: str | None = None
    account: str | None = None
    source: str | None = None
    execution_enabled: bool
    live_feed: bool


class ClaudeStatus(Body):
    installed: bool
    binary: str | None = None


class ConnectionsResponse(Body):
    projectx: ProjectXStatus
    claude: ClaudeStatus


class ProjectXAccount(Body):
    id: str
    name: str
    balance: float
    can_trade: bool
    simulated: bool


class ProjectXAccounts(Body):
    items: list[ProjectXAccount]
    selected: str | None = None


class ChooseAccountRequest(Loose):
    account: str = Field(min_length=1, max_length=120)


# ── voice ────────────────────────────────────────────────────────────────────


class VoiceStatus(Body):
    available: bool
    keys: int
    healthy: int
    stt_model: str
    tts_model: str


class TranscribeRequest(Loose):
    audio_b64: str = Field(min_length=1, max_length=8_000_000)  # about 90 s of opus
    mime: str = Field(default="audio/webm", pattern=r"^audio/[a-z0-9.+-]+(;.*)?$")


class TranscribeResult(Body):
    text: str


class SpeakRequest(Loose):
    text: str = Field(min_length=1, max_length=8000)
    voice: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,24}$")


class SpeakResult(Body):
    pcm_b64: str
    sample_rate: int


class NoteRef(Body):
    id: str
    title: str


class NotesResponse(Body):
    notes: list[NoteRef]


class OfflineState(Body):
    enabled: bool


# ── models ───────────────────────────────────────────────────────────────────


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


# ── the contract ─────────────────────────────────────────────────────────────

RESPONSE_MODELS: tuple[type[BaseModel], ...] = (
    ErrorBody,
    HealthResponse,
    BarsResponse,
    StateMessage,
    BarMessage,
    TickMessage,
    FillMessage,
    DeskState,
    ChatReply,
    ChatSocketError,
    ChatProgress,
    ToolCallRecord,
    TicketView,
    BacktestAction,
    ConfirmStrategyAction,
    SignalAction,
    ErrorAction,
    BacktestStarted,
    BacktestEvent,
    BacktestStartPayload,
    BacktestErrorPayload,
    BacktestStats,
    MonteCarloSummary,
    StrategyDoc,
    StrategyList,
    SaveStrategyResponse,
    SubmitResponse,
    ApproveResult,
    OkResponse,
    CancelAllResponse,
    FlattenResponse,
    ResultsList,
    LabelSets,
    LabelRows,
    LabelSaveResult,
    LabelExportResult,
    RubricResponse,
    ReviewQueue,
    GenerateReviewsResult,
    ConnectionsResponse,
    ProjectXStatus,
    ClaudeStatus,
    ProjectXAccount,
    ProjectXAccounts,
    VoiceStatus,
    TranscribeResult,
    SpeakResult,
    NotesResponse,
    OfflineState,
    ModelSettings,
)
"""Every body the backend sends (HTTP responses, WebSocket messages and event payloads)."""

REQUEST_MODELS: tuple[type[BaseModel], ...] = (
    ChatRequest,
    BacktestRequest,
    SaveStrategyRequest,
    DraftRequest,
    ApproveRequest,
    RejectRequest,
    ModifyRequest,
    SwitchRequest,
    LabelSaveRequest,
    ModelSettingsUpdate,
    ChartContext,
    GenerateReviewsRequest,
    TranscribeRequest,
    SpeakRequest,
    ChooseAccountRequest,
)
"""Every body the app sends."""

WIRE_MODELS: tuple[type[BaseModel], ...] = RESPONSE_MODELS + REQUEST_MODELS
