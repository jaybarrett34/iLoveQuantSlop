"""Shared data contracts.

Every object that crosses a module boundary (API payload, LLM output, artifact
row, broker message) is defined here, once. Modules import these; they never
redefine them.

Report:
    The schemas below are the "structured output" the system relies on. Every
    LLM answer is validated against one of them before anything else may use it,
    which is how free text is kept out of order placement.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Frozen(BaseModel):
    """Base for immutable value objects."""

    model_config = ConfigDict(frozen=True, extra="forbid")


# ── market data ──────────────────────────────────────────────────────────────


class Bar(Frozen):
    """One OHLCV bar. ``ts`` is the bar's open time, timezone-aware UTC."""

    ts: datetime
    o: float
    h: float
    l: float  # noqa: E741  (OHLC convention)
    c: float
    v: float = 0.0

    @model_validator(mode="after")
    def _consistent(self) -> Bar:
        if self.ts.tzinfo is None:
            raise ValueError("Bar.ts must be timezone-aware (UTC)")
        if not (self.l <= min(self.o, self.c) and self.h >= max(self.o, self.c)):
            raise ValueError(f"inconsistent OHLC at {self.ts}: {self.o} {self.h} {self.l} {self.c}")
        return self


class InstrumentSpec(Frozen):
    """Contract specification. MNQ defaults are CME's published micro Nasdaq values."""

    root: str = "MNQ"
    tick_size: float = 0.25
    tick_value: float = 0.50
    cost_ticks_round_turn: float = 2.77

    @property
    def point_value(self) -> float:
        return self.tick_value / self.tick_size

    @property
    def cost_usd_round_turn(self) -> float:
        return self.cost_ticks_round_turn * self.tick_value

    def round_to_tick(self, price: float) -> float:
        return round(round(price / self.tick_size) * self.tick_size, 10)


MNQ = InstrumentSpec()


# ── LLM analysis ─────────────────────────────────────────────────────────────


class Direction(StrEnum):
    UP = "up"
    DOWN = "down"
    FLAT = "flat"


class MarketCall(Frozen):
    """The analyst's structured call. This is the JSON schema every provider must return."""

    direction: Direction
    confidence: float = Field(ge=0.0, le=1.0)
    horizon_minutes: int = Field(ge=1, le=390)
    rationale: str = Field(min_length=1, max_length=2000)
    key_levels: list[float] = Field(default_factory=list, max_length=8)
    cited_sources: list[str] = Field(default_factory=list)


class LLMStatus(StrEnum):
    OK = "ok"
    PARSE_ERROR = "parse_error"
    PROVIDER_ERROR = "provider_error"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"


class LLMRequest(Frozen):
    """A provider-agnostic request. ``schema_name`` selects the Pydantic model to validate."""

    system: str = ""
    prompt: str
    schema_name: str | None = None
    temperature: float | None = None
    max_tokens: int = 2048
    tools: list[dict[str, Any]] = Field(default_factory=list)
    tag: str = ""  # experiment label, for logs only


class LLMResult(Frozen):
    """What every provider returns, success or failure. Failures are data, not exceptions."""

    provider: str
    model: str
    status: LLMStatus
    text: str = ""
    parsed: dict[str, Any] | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    latency_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    cached: bool = False
    error_code: str | None = None
    error_detail: str | None = None


# ── orders, fills, trades ────────────────────────────────────────────────────


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"

    @property
    def sign(self) -> int:
        return 1 if self is Side.BUY else -1


class OrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"


class OrderSource(StrEnum):
    HUMAN = "human"
    AI_APPROVED = "ai_approved"  # drafted by the model, clicked by a human
    AI_AUTO = "ai_auto"  # drafted by the model, released by the human-set auto-approve policy
    STRATEGY = "strategy"  # deterministic strategy in backtest / replay


class BracketOrder(Frozen):
    """An entry with an attached stop loss and take profit.

    ``client_id`` is an idempotency key: submitting the same id twice must never
    create two orders.
    """

    client_id: str
    side: Side
    qty: int = Field(ge=1, le=50)
    type: OrderType = OrderType.LIMIT
    price: float | None = None  # limit or stop trigger; None for market
    stop_loss: float
    take_profit: float
    source: OrderSource = OrderSource.HUMAN
    note: str = ""

    @model_validator(mode="after")
    def _bracket_sides(self) -> BracketOrder:
        if self.type is not OrderType.MARKET and self.price is None:
            raise ValueError("limit/stop orders need a price")
        ref = self.price
        if ref is not None:
            if self.side is Side.BUY and not (self.stop_loss < ref < self.take_profit):
                raise ValueError("buy bracket must satisfy stop < entry < target")
            if self.side is Side.SELL and not (self.take_profit < ref < self.stop_loss):
                raise ValueError("sell bracket must satisfy target < entry < stop")
        return self


class FillReason(StrEnum):
    ENTRY = "entry"
    TAKE_PROFIT = "take_profit"
    STOP_LOSS = "stop_loss"
    FLATTEN = "flatten"
    SESSION_END = "session_end"


class Fill(Frozen):
    client_id: str
    ts: datetime
    side: Side
    qty: int
    price: float
    reason: FillReason


class Trade(Frozen):
    """A closed round turn. P&L is net of the round-turn cost."""

    client_id: str
    side: Side
    qty: int
    entry_ts: datetime
    entry_price: float
    exit_ts: datetime
    exit_price: float
    exit_reason: FillReason
    pnl_ticks: float
    pnl_usd: float
    source: OrderSource = OrderSource.STRATEGY


# ── guardrail ────────────────────────────────────────────────────────────────


class CheckResult(Frozen):
    name: str
    passed: bool
    reason: str


class GuardrailVerdict(Frozen):
    passed: bool
    checks: list[CheckResult]

    @classmethod
    def from_checks(cls, checks: list[CheckResult]) -> GuardrailVerdict:
        return cls(passed=all(c.passed for c in checks), checks=checks)


class AccountKind(StrEnum):
    PRACTICE = "practice"
    COMBINE = "combine"
    XFA = "xfa"
    LIVE_FUNDED = "live_funded"  # automation is never allowed here


# ── strategies ───────────────────────────────────────────────────────────────


class EntryRule(Frozen):
    when: str  # boolean expression over indicator names, evaluated by ilqs.strategy.expr
    side: Side = Side.BUY
    order: OrderType = OrderType.LIMIT
    price: str = "close"  # price expression


class ExitRule(Frozen):
    stop_atr_mult: float | None = Field(default=1.5, gt=0)
    stop_ticks: float | None = Field(default=None, gt=0)
    stop_clamp_ticks: tuple[float, float] | None = None
    target_r: float = Field(default=2.0, gt=0)
    flat_by_ct: str = "14:45"  # HH:MM Central Time


class MarketConditions(Frozen):
    """Plain-language and machine-readable notes on when a strategy is meant to work."""

    regime: Literal["trend", "range", "any"] = "any"
    volatility: Literal["low", "mid", "high", "any"] = "any"
    session: Literal["rth", "globex", "any"] = "rth"
    notes: str = ""


class StrategySpec(Frozen):
    """A strategy as saved to ``strategies/<name>.yml``. The single source of truth."""

    name: str = Field(pattern=r"^[a-z0-9_]{2,48}$")
    version: int = Field(default=1, ge=1)
    description: str
    instrument: str = "MNQ"
    bar_minutes: int = Field(default=5, ge=1, le=60)
    filters: list[str] = Field(default_factory=list)
    entry: EntryRule
    exit: ExitRule = Field(default_factory=ExitRule)
    qty: int = Field(default=1, ge=1, le=10)
    max_trades_per_day: int = Field(default=3, ge=1, le=20)
    conditions: MarketConditions = Field(default_factory=MarketConditions)
    source: Literal["seed", "user", "assistant"] = "user"


class BacktestStats(Frozen):
    trades: int
    wins: int
    win_rate: float
    net_usd: float
    avg_usd: float
    profit_factor: float | None
    max_drawdown_usd: float
    null_p_value: float | None = None


class BacktestResult(Frozen):
    strategy: str
    mode: Literal["prior_data", "monte_carlo"]
    seed: int | None
    bars: int
    trades: list[Trade]
    equity: list[float]
    stats: BacktestStats


class MonteCarloSummary(Frozen):
    runs: int
    seed: int
    generator: Literal["random_walk", "block_bootstrap"]
    trades: int
    win_rate: float
    avg_usd: float
    p5_run_usd: float
    p50_run_usd: float
    p95_run_usd: float
    shown_run: BacktestResult


# ── trade review (agent output) and human scores ─────────────────────────────


class TradeReview(Frozen):
    """The trade-review agent's output. Human raters score these same five fields."""

    trade_id: str
    setup: str
    execution: str
    mistakes: str
    rule_violations: list[str] = Field(default_factory=list)
    lesson: str
    self_scores: ReviewScores | None = None


class ReviewScores(Frozen):
    """1 to 5 per dimension. Shared by the agent's self-score, the LLM judge and the human."""

    setup_read: int = Field(ge=1, le=5)
    execution: int = Field(ge=1, le=5)
    rule_adherence: int = Field(ge=1, le=5)
    lesson_quality: int = Field(ge=1, le=5)
    overall: int = Field(ge=1, le=5)

    @field_validator("*")
    @classmethod
    def _int(cls, v: int) -> int:
        return int(v)


TradeReview.model_rebuild()


# ── events (stdout JSONL and artifacts) ──────────────────────────────────────


class Event(Frozen):
    ts: datetime
    run_id: str
    event: str
    payload: dict[str, Any] = Field(default_factory=dict)


# ── windows and streaming events (cross-agent contracts) ─────────────────────


class Window(Frozen):
    """A decision point. ``bars`` end at ``end`` inclusive; nothing later is in here.

    The outcome label lives in ``WindowLabel`` and is stored separately, so prompt
    builders physically cannot see it.
    """

    window_id: str
    instrument: str = "MNQ"
    end: datetime
    bars: tuple[Bar, ...]
    features: dict[str, float] = Field(default_factory=dict)
    split: Literal["dev", "holdout", "post_cutoff"] = "dev"


class WindowLabel(Frozen):
    window_id: str
    horizon_minutes: int
    direction: Direction
    move_points: float
    realized_vol_next_hour: float | None = None


class BacktestEvent(Frozen):
    """One step of an animated backtest, streamed to the app over WebSocket.

    kinds: ``start`` (payload: mode, strategy, bars_total, seed), ``bar`` (payload: Bar
    fields), ``order_placed`` (BracketOrder fields), ``fill`` (Fill fields),
    ``trade_closed`` (Trade fields), ``summary`` (BacktestStats or MonteCarloSummary
    fields), ``error`` (error_code, message).
    """

    run_id: str
    seq: int
    kind: Literal["start", "bar", "order_placed", "fill", "trade_closed", "summary", "error"]
    payload: dict[str, Any] = Field(default_factory=dict)


class AccountInfo(Frozen):
    account_id: str
    name: str
    kind: AccountKind
    balance: float
    can_trade: bool


class OrderLine(Frozen):
    """One price level working at the broker, as the chart draws it.

    ``order_id`` is what ``POST /orders/modify`` takes; empty means the level is
    implied (a bracket leg that only exists once the entry fills) and cannot be moved.
    """

    order_id: str
    kind: Literal["entry", "stop", "target"]
    side: Side
    qty: int
    price: float


class DayStats(Frozen):
    """Realized results for the trading day, as the broker reports them."""

    realized_pnl_usd: float = 0.0
    fees_usd: float = 0.0
    trades: int = 0


class DeskState(Frozen):
    """Everything the live-orders bar shows."""

    last_price: float | None
    position_qty: int
    position_avg: float | None
    working: list[BracketOrder]
    day_pnl_usd: float
    auto_approve: bool
    auto_approved_today: int
    account: AccountInfo | None
    lines: list[OrderLine] = Field(default_factory=list)
    unrealized_pnl_usd: float = 0.0
    realized_pnl_usd: float = 0.0
    fees_usd: float = 0.0
    trades_today: int = 0
