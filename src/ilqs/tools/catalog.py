"""The desk's tools (PRD 4.6): argument models, injected dependencies, handlers.

Every external capability arrives through ``ToolDeps`` as a core Protocol or a
plain callable, so this module depends only on ``ilqs.core``. A tool whose
dependency is missing is still registered (models always see the same list)
but answers ``E_TOOL_FAILED`` with "unavailable".

Safety rules enforced here, in code:

- ``draft_order`` returns a limit bracket ticket with a fresh client id and
  never sends anything.
- ``propose_strategy`` validates and returns a spec for the confirm window; it
  never saves.
- ``save_strategy`` needs an explicit ``confirmed=True`` argument and saves
  only a spec the human has confirmed
  (``ToolDeps.is_confirmed``); with no confirmation hook it always refuses.
- ``get_indicators`` only reads bars that closed by ``end`` (``ts < end``).

Report:
    The agent's action space (M5 tool use). Numbers the assistant reports
    come from these handlers, which call deterministic code (backtester,
    Monte Carlo, indicators), never from the model.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.interfaces import BacktestRunner, BarSource, BrokerClient
from ilqs.core.models import (
    MNQ,
    BacktestEvent,
    BracketOrder,
    InstrumentSpec,
    OrderSource,
    OrderType,
    Side,
    StrategySpec,
)
from ilqs.core.timeutil import utc
from ilqs.tools.registry import Tool, ToolOutput, ToolRegistry, ToolUnavailableError

MAX_BAR_SPAN = timedelta(days=7)


# ── injected capabilities ────────────────────────────────────────────────────


class StrategyStore(Protocol):
    """Reads and writes saved strategy specs (implemented by ``ilqs.strategy.io``)."""

    def list(self) -> Sequence[StrategySpec]:
        """All saved specs."""
        ...

    def get(self, name: str) -> StrategySpec:
        """One spec by name; raises ``KeyError`` or ``FileNotFoundError`` when missing."""
        ...

    def save(self, spec: StrategySpec) -> object:
        """Persist a spec; returns where it went."""
        ...


IndicatorFn = Callable[[Sequence[Any]], Mapping[str, float]]
NotesSearchFn = Callable[[str, int], Sequence[Any]]
SpecValidator = Callable[[StrategySpec], None]
ConfirmationCheck = Callable[[StrategySpec], bool]


@dataclass
class ToolDeps:
    """Everything the tool handlers need. ``None`` means "not wired in".

    Attributes:
        bar_source: 1-minute MNQ bars (``get_bars``, ``get_indicators``).
        indicators: Backward-only indicator function over bars (``get_indicators``).
        strategies: Saved strategy store (``list_strategies``, ``get_strategy``,
            ``save_strategy``, and spec lookup for backtests).
        backtester: Replay and Monte Carlo runner (``replay_strategy``, ``run_monte_carlo``).
        notes_search: ``(query, k) -> hits`` over the research notes (``search_notes``).
        broker: Current account state (``get_position``).
        desk_state: The desk's full state (balance, open and realized P&L, order
            levels); ``get_position`` returns it when wired in.
        validate_spec: Extra validation for proposed specs (expression whitelist);
            raises on an invalid spec.
        is_confirmed: True only for a spec the human confirmed in the app.
        instrument: Tick size for rounding ticket prices.
        max_qty: Largest qty ``draft_order`` accepts.
    """

    bar_source: BarSource | None = None
    indicators: IndicatorFn | None = None
    strategies: StrategyStore | None = None
    backtester: BacktestRunner | None = None
    notes_search: NotesSearchFn | None = None
    broker: BrokerClient | None = None
    desk_state: Callable[[], BaseModel] | None = None
    validate_spec: SpecValidator | None = None
    is_confirmed: ConfirmationCheck | None = None
    instrument: InstrumentSpec = MNQ
    max_qty: int = 10


def _need(value: Any, tool: str, what: str) -> Any:
    if value is None:
        raise ToolUnavailableError(tool, what)
    return value


# ── argument models ──────────────────────────────────────────────────────────


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    """No arguments."""


class GetBarsArgs(_Args):
    """Bars with ``start <= ts < end`` (UTC; naive times are taken as UTC).

    Leave out both ``start`` and ``end`` for the latest ``limit`` bars on the chart.
    """

    start: datetime | None = Field(default=None, description="Window start, ISO 8601, UTC")
    end: datetime | None = Field(default=None, description="Window end (exclusive), ISO 8601, UTC")
    limit: int = Field(default=500, ge=1, le=2000, description="Keep only the last N bars")

    @field_validator("start", "end")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return utc(v) if v is not None else None

    @model_validator(mode="after")
    def _span(self) -> GetBarsArgs:
        if (self.start is None) != (self.end is None):
            raise ValueError("give both start and end, or neither for the latest bars")
        if self.start is None or self.end is None:
            return self
        if self.end <= self.start:
            raise ValueError("end must be after start")
        if self.end - self.start > MAX_BAR_SPAN:
            raise ValueError("span must be at most 7 days")
        return self


class GetIndicatorsArgs(_Args):
    """Indicators computed from bars that closed by ``end``."""

    end: datetime = Field(description="As-of time, ISO 8601, UTC. Only bars with ts < end are used")
    lookback_minutes: int = Field(
        default=390, ge=20, le=10080, description="Minutes of history to use"
    )

    @field_validator("end")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        return utc(v)


class StrategyNameArgs(_Args):
    """A saved strategy, by name."""

    name: str = Field(
        pattern=r"^[a-z0-9_]{2,48}$", description="Strategy name, e.g. trend_pullback"
    )


class StrategySpecArgs(_Args):
    """A full strategy spec (the StrategySpec JSON fields)."""

    spec: dict[str, Any] = Field(
        description="StrategySpec fields: name, description, entry, exit, filters, ..."
    )


class SaveStrategyArgs(StrategySpecArgs):
    """A spec to save, plus the explicit confirmation flag."""

    confirmed: bool = Field(
        default=False,
        description="True only after the human clicked Confirm on this exact spec in the app",
    )


class ReplayArgs(_Args):
    """Replay a saved strategy on prior data."""

    strategy: str = Field(pattern=r"^[a-z0-9_]{2,48}$")
    date: dt.date | None = Field(default=None, description="One session date, YYYY-MM-DD")
    start: dt.date | None = Field(default=None, description="First session date of a range")
    end: dt.date | None = Field(default=None, description="Last session date of a range")
    seed: int = Field(default=0, ge=0, description="Seed for the intrabar path")

    @model_validator(mode="after")
    def _dates(self) -> ReplayArgs:
        if self.date is not None and (self.start or self.end):
            raise ValueError("give either date or start/end, not both")
        if self.start and self.end and self.end < self.start:
            raise ValueError("end must not be before start")
        return self


class MonteCarloArgs(_Args):
    """Run a saved strategy on simulated sessions."""

    strategy: str = Field(pattern=r"^[a-z0-9_]{2,48}$")
    runs: int = Field(default=100, ge=1, le=1000)
    seed: int = Field(default=7, ge=0)
    generator: Literal["random_walk", "block_bootstrap"] = "block_bootstrap"


class DraftOrderArgs(_Args):
    """A limit entry with a bracket. Drafting never sends the order."""

    side: Side
    qty: int = Field(ge=1, le=50)
    limit_price: float = Field(gt=0)
    stop_loss: float = Field(gt=0)
    take_profit: float = Field(gt=0)
    confidence: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Stated confidence, 0 to 1"
    )
    note: str = Field(default="", max_length=500)


class SearchNotesArgs(_Args):
    """Search the research notes."""

    query: str = Field(min_length=3, max_length=500)
    k: int = Field(default=5, ge=1, le=10)


# ── handlers ─────────────────────────────────────────────────────────────────


class DeskTools:
    """Handlers for the desk tools, bound to one ``ToolDeps``.

    Report:
        Each method is one tool the assistant can call (M5). They are thin:
        validation and wiring here, the real work in the injected backends.
    """

    def __init__(self, deps: ToolDeps) -> None:
        self.deps = deps

    def get_bars(self, a: GetBarsArgs) -> dict[str, Any]:
        """Bars in the window, newest last, capped at ``limit``."""
        src: BarSource = _need(self.deps.bar_source, "get_bars", "bar source")
        if a.start is None or a.end is None:
            latest = getattr(src, "latest", None)
            if latest is None:
                raise IlqsError(ErrorCode.E_TOOL_FAILED, "this bar source needs start and end")
            bars = list(latest(a.limit))
        else:
            bars = src.bars(a.start, a.end)
        kept = bars[-a.limit :]
        return {
            "count": len(kept),
            "truncated": len(bars) > len(kept),
            "bars": [b.model_dump(mode="json") for b in kept],
        }

    def get_indicators(self, a: GetIndicatorsArgs) -> dict[str, Any]:
        """Indicator values as of ``end`` from bars that closed by then."""
        src: BarSource = _need(self.deps.bar_source, "get_indicators", "bar source")
        fn: IndicatorFn = _need(self.deps.indicators, "get_indicators", "indicator function")
        bars = [
            b
            for b in src.bars(a.end - timedelta(minutes=a.lookback_minutes), a.end)
            if b.ts < a.end
        ]
        if not bars:
            raise IlqsError(
                ErrorCode.E_DATA_MISSING, "no bars in the lookback window", end=str(a.end)
            )
        values = {k: float(v) for k, v in fn(bars).items()}
        return {
            "as_of": bars[-1].ts.isoformat(),
            "bars_used": len(bars),
            "last_close": bars[-1].c,
            "indicators": values,
        }

    def _store(self, tool: str) -> StrategyStore:
        store: StrategyStore = _need(self.deps.strategies, tool, "strategy store")
        return store

    def list_strategies(self, a: NoArgs) -> dict[str, Any]:
        """Name, description and conditions of every saved strategy."""
        specs = self._store("list_strategies").list()
        return {
            "strategies": [
                {
                    "name": s.name,
                    "description": s.description,
                    "conditions": s.conditions.model_dump(mode="json"),
                }
                for s in specs
            ]
        }

    def get_strategy(self, a: StrategyNameArgs) -> dict[str, Any]:
        """One saved strategy spec."""
        return self._get_spec("get_strategy", a.name).model_dump(mode="json")

    def _get_spec(self, tool: str, name: str) -> StrategySpec:
        try:
            return self._store(tool).get(name)
        except (KeyError, FileNotFoundError) as e:
            raise IlqsError(ErrorCode.E_STRATEGY_INVALID, f"no saved strategy named {name}") from e

    def _validated_spec(self, raw: Mapping[str, Any]) -> StrategySpec:
        spec = StrategySpec.model_validate({**raw, "source": "assistant"})
        if self.deps.validate_spec is not None:
            self.deps.validate_spec(spec)
        return spec

    def propose_strategy(self, a: StrategySpecArgs) -> ToolOutput:
        """Validate a spec and hand it to the confirm window. Does not save."""
        spec = self._validated_spec(a.spec)
        data = spec.model_dump(mode="json")
        return ToolOutput(
            data={
                "spec": data,
                "saved": False,
                "next": (
                    "Shown in the confirm window. Stop here: do not call propose_strategy "
                    "again this turn. The human saves or discards it."
                ),
            },
            ui_actions=[{"type": "confirm_strategy", "spec": data}],
        )

    def save_strategy(self, a: SaveStrategyArgs) -> dict[str, Any]:
        """Save a spec, only with ``confirmed=True`` and the human's recorded confirmation.

        Two locks: the caller must pass the explicit flag, and the app's
        confirmation hook must agree that the human confirmed exactly this spec.
        A model cannot satisfy the second lock by setting the first.
        """
        spec = self._validated_spec(a.spec)
        if not a.confirmed:
            raise IlqsError(
                ErrorCode.E_TOOL_FAILED,
                "not saved: confirmed flag not set; call propose_strategy and wait for the human",
                strategy=spec.name,
            )
        check = self.deps.is_confirmed
        if check is None or not check(spec):
            raise IlqsError(
                ErrorCode.E_TOOL_FAILED,
                "not saved: the human has not confirmed this spec",
                strategy=spec.name,
            )
        where = self._store("save_strategy").save(spec)
        return {"saved": True, "name": spec.name, "path": str(where)}

    def _run(
        self, tool: str, spec: StrategySpec, mode: str, seed: int, **opts: object
    ) -> dict[str, Any]:
        runner: BacktestRunner = _need(self.deps.backtester, tool, "backtest runner")
        run_id, summary, trades, n = None, None, 0, 0
        for ev in runner.stream(spec, mode, seed, **opts):
            ev = ev if isinstance(ev, BacktestEvent) else BacktestEvent.model_validate(ev)
            run_id, n = ev.run_id, n + 1
            if ev.kind == "trade_closed":
                trades += 1
            elif ev.kind == "summary":
                summary = ev.payload
            elif ev.kind == "error":
                raise IlqsError(
                    ErrorCode.E_TOOL_FAILED, str(ev.payload.get("message", "backtest error"))
                )
        if summary is None:
            raise IlqsError(ErrorCode.E_TOOL_FAILED, "backtest ended without a summary")
        return {
            "run_id": run_id,
            "mode": mode,
            "strategy": spec.name,
            "seed": seed,
            "events": n,
            "trades_streamed": trades,
            "summary": summary,
        }

    def replay_strategy(self, a: ReplayArgs) -> ToolOutput:
        """Replay on prior data; the app animates the run by ``run_id``."""
        spec = self._get_spec("replay_strategy", a.strategy)
        opts = {
            k: v
            for k, v in {"date": a.date, "start": a.start, "end": a.end}.items()
            if v is not None
        }
        out = self._run("replay_strategy", spec, "prior_data", a.seed, **opts)
        return ToolOutput(
            data=out,
            ui_actions=[{"type": "backtest", "mode": "prior_data", "run_id": out["run_id"]}],
        )

    def run_monte_carlo(self, a: MonteCarloArgs) -> ToolOutput:
        """Monte Carlo over simulated sessions; one run is kept for display."""
        spec = self._get_spec("run_monte_carlo", a.strategy)
        out = self._run(
            "run_monte_carlo", spec, "monte_carlo", a.seed, runs=a.runs, generator=a.generator
        )
        return ToolOutput(
            data=out,
            ui_actions=[{"type": "backtest", "mode": "monte_carlo", "run_id": out["run_id"]}],
        )

    def draft_order(self, a: DraftOrderArgs) -> ToolOutput:
        """Build a limit bracket ticket for the human to approve. Never sends."""
        if a.qty > self.deps.max_qty:
            raise IlqsError(
                ErrorCode.E_TOOL_FAILED, f"qty {a.qty} exceeds the desk maximum {self.deps.max_qty}"
            )
        r = self.deps.instrument.round_to_tick
        price, stop, target = r(a.limit_price), r(a.stop_loss), r(a.take_profit)
        # One fresh id per draft: a redraft of the same prices after the first
        # ticket was sent and cancelled is a new order, not a duplicate. Retries
        # of one submission reuse this ticket's id, so the order manager still
        # sends it at most once.
        cid = f"ai-{uuid.uuid4().hex[:16]}"
        ticket = BracketOrder(
            client_id=cid,
            side=a.side,
            qty=a.qty,
            type=OrderType.LIMIT,
            price=price,
            stop_loss=stop,
            take_profit=target,
            source=OrderSource.AI_APPROVED,
            note=a.note,
        )
        data = ticket.model_dump(mode="json")
        risk_ticks = abs(price - stop) / self.deps.instrument.tick_size
        reward_ticks = abs(target - price) / self.deps.instrument.tick_size
        out = {
            "ticket": data,
            "sent": False,
            "risk_ticks": risk_ticks,
            "reward_ticks": reward_ticks,
            "risk_usd": risk_ticks * self.deps.instrument.tick_value * a.qty,
            "confidence": a.confidence,
        }
        return ToolOutput(
            data=out, ui_actions=[{"type": "ticket", "ticket": data, "confidence": a.confidence}]
        )

    def search_notes(self, a: SearchNotesArgs) -> dict[str, Any]:
        """Top notes for a query, with the chunk id to cite."""
        fn: NotesSearchFn = _need(self.deps.notes_search, "search_notes", "notes index")
        hits = [
            h.model_dump(mode="json") if isinstance(h, BaseModel) else dict(h)
            for h in fn(a.query, a.k)
        ]
        return {"query": a.query, "hits": hits}

    def get_position(self, a: NoArgs) -> dict[str, Any]:
        """Account stats: balance, position, open and realized P&L, working orders and levels."""
        if self.deps.desk_state is not None:
            state = self.deps.desk_state().model_dump(mode="json")
            return state | {"as_of": datetime.now(UTC).isoformat()}
        broker: BrokerClient = _need(self.deps.broker, "get_position", "broker")
        qty, avg = broker.position()
        return {
            "qty": qty,
            "avg_price": avg,
            "as_of": datetime.now(UTC).isoformat(),
            "working": [o.model_dump(mode="json") for o in broker.working_orders()],
        }


TOOL_DESCRIPTIONS: dict[str, tuple[str, type[BaseModel]]] = {
    "get_bars": (
        "Get 1-minute MNQ bars (UTC) between start and end, or the latest bars if both "
        "are left out.",
        GetBarsArgs,
    ),
    "get_indicators": (
        "Get backward-only indicators (EMA, ATR, VWAP, RSI, ...) as of a time.",
        GetIndicatorsArgs,
    ),
    "list_strategies": ("List saved strategies with descriptions.", NoArgs),
    "get_strategy": ("Get one saved strategy spec by name.", StrategyNameArgs),
    "propose_strategy": (
        "Validate a new strategy spec and show it to the human for confirmation. Does not save.",
        StrategySpecArgs,
    ),
    "save_strategy": (
        "Save a strategy spec. Only works with confirmed=true after the human confirmed it.",
        SaveStrategyArgs,
    ),
    "replay_strategy": (
        "Backtest a saved strategy on prior market data (a date or date range).",
        ReplayArgs,
    ),
    "run_monte_carlo": (
        "Backtest a saved strategy on Monte Carlo simulated sessions.",
        MonteCarloArgs,
    ),
    "draft_order": (
        "Draft a limit bracket order ticket for the human to approve. Never sends it.",
        DraftOrderArgs,
    ),
    "search_notes": (
        "Search the trading research notes; returns note ids, titles and snippets.",
        SearchNotesArgs,
    ),
    "get_position": (
        "Get account stats: balance, position and average price, open (unrealized) and "
        "realized day P&L, fees, trades today, working orders and their price levels.",
        NoArgs,
    ),
}
TOOL_NAMES: tuple[str, ...] = tuple(TOOL_DESCRIPTIONS)


def build_registry(deps: ToolDeps | None = None) -> ToolRegistry:
    """Register every desk tool against ``deps``.

    Args:
        deps: Injected capabilities; missing ones make their tools answer "unavailable".

    Returns:
        A registry with the tools in ``TOOL_NAMES`` order.
    """
    handlers = DeskTools(deps or ToolDeps())
    return ToolRegistry(
        [
            Tool(name=name, description=desc, args_model=model, handler=getattr(handlers, name))
            for name, (desc, model) in TOOL_DESCRIPTIONS.items()
        ]
    )
