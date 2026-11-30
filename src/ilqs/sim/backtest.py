"""Event-driven backtester over 1-minute bars.

Flow for one run:

1. Resample the 1-minute bars to ``spec.bar_minutes`` (``ilqs.data.resample``).
2. Ask the strategy engine for entry signals on the resampled bars.
3. Walk the 1-minute bars in order through ``SimBroker``. A signal on resampled
   bar ``j`` becomes a bracket limit order once the last 1-minute bar of ``j``
   has closed, so it can first fill on the next 1-minute bar.
4. Record a ``BacktestEvent`` stream (``start``, ``bar``, ``order_placed``,
   ``fill``, ``trade_closed``, ``summary``) and a ``BacktestResult``.

``run`` is pure and never sleeps. ``stream`` only paces its output when the
caller passes ``speed``.
"""

from __future__ import annotations

import bisect
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal, Protocol

import numpy as np
from pydantic import ValidationError

from ilqs.core.errors import ErrorCode
from ilqs.core.interfaces import BarSource
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import (
    MNQ,
    BacktestEvent,
    BacktestResult,
    BacktestStats,
    Bar,
    BracketOrder,
    FillReason,
    InstrumentSpec,
    OrderSource,
    Side,
    StrategySpec,
    Trade,
)
from ilqs.data.frame import BarFrame
from ilqs.data.resample import Resampler
from ilqs.data.sessions import Session
from ilqs.sim.broker import BarUpdate, SimBroker
from ilqs.sim.fills import FillModel
from ilqs.sim.intrabar import IntrabarPath
from ilqs.sim.null_gate import BracketTemplate, NullGate

log = get_logger("sim.backtest")

Mode = Literal["prior_data", "monte_carlo"]
EventKind = Literal["start", "bar", "order_placed", "fill", "trade_closed", "summary", "error"]
DEFAULT_DATE = date(2025, 3, 14)
WARMUP_DAYS = 35
"""Calendar days of history loaded before a prior-data replay. ``ema100`` on
5-minute bars needs 100 bars and ``daily_sma20`` needs 20 prior RTH sessions;
35 calendar days cover 20 sessions plus weekends and holidays."""


class EntrySignalLike(Protocol):
    """What the backtester reads from ``ilqs.strategy.engine.EntrySignal``."""

    @property
    def index(self) -> int: ...
    @property
    def side(self) -> Side: ...
    @property
    def limit_price(self) -> float: ...
    @property
    def stop_price(self) -> float: ...
    @property
    def target_price(self) -> float: ...


class SignalSource(Protocol):
    """What the backtester needs from ``ilqs.strategy.engine.SignalEngine``."""

    def signals(self, bars: Sequence[Bar]) -> Sequence[EntrySignalLike]: ...


EngineFactory = Callable[[StrategySpec], SignalSource]
History = BarFrame | Sequence[Bar]


def as_frame(history: History | None) -> BarFrame:
    """Warm-up history as a ``BarFrame`` (empty for None)."""
    if history is None:
        return BarFrame.empty()
    return history if isinstance(history, BarFrame) else BarFrame.from_bars(history)


def concat_frames(a: BarFrame, b: BarFrame) -> BarFrame:
    """``a`` followed by ``b`` (``a`` must end before ``b`` begins)."""
    if len(a) == 0:
        return b
    if len(b) and a.ts[-1] >= b.ts[0]:
        raise ValueError("warm-up history must end before the traded bars begin")
    return BarFrame(
        np.concatenate((a.ts, b.ts)),
        np.concatenate((a.o, b.o)),
        np.concatenate((a.h, b.h)),
        np.concatenate((a.l, b.l)),
        np.concatenate((a.c, b.c)),
        np.concatenate((a.v, b.v)),
        minutes=b.minutes,
    )


def default_engine_factory() -> EngineFactory:
    """``ilqs.strategy.engine.SignalEngine``, imported on first use."""
    from ilqs.strategy.engine import SignalEngine

    factory: EngineFactory = SignalEngine
    return factory


def stats_from_trades(trades: Sequence[Trade], null_p_value: float | None = None) -> BacktestStats:
    """Headline numbers for closed trades.

    Args:
        trades: Round turns, net of cost.
        null_p_value: Shuffled-entry p-value, if computed.

    Returns:
        Trades, wins, win rate, net, average, profit factor and max drawdown.
    """
    pnl = np.array([t.pnl_usd for t in trades], dtype=np.float64)
    n = len(pnl)
    wins = int((pnl > 0).sum())
    gross_win, gross_loss = float(pnl[pnl > 0].sum()), float(-pnl[pnl < 0].sum())
    equity = np.concatenate(([0.0], np.cumsum(pnl)))
    return BacktestStats(
        trades=n,
        wins=wins,
        win_rate=wins / n if n else 0.0,
        net_usd=float(pnl.sum()),
        avg_usd=float(pnl.mean()) if n else 0.0,
        profit_factor=gross_win / gross_loss if gross_loss > 0 else None,
        max_drawdown_usd=float(np.max(np.maximum.accumulate(equity) - equity)),
        null_p_value=null_p_value,
    )


@dataclass
class BacktestRun:
    """One run's result, its recorded steps (empty when not recorded) and its warm-up bar count."""

    result: BacktestResult
    steps: list[tuple[EventKind, dict[str, Any]]] = field(default_factory=list)
    templates: list[BracketTemplate] = field(default_factory=list)
    warmup: int = 0


class _Recorder:
    """Collects (kind, payload) steps, or nothing when disabled."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        self.steps: list[tuple[EventKind, dict[str, Any]]] = []

    def add(self, kind: EventKind, payload: dict[str, Any]) -> None:
        self.steps.append((kind, payload))

    def update(self, upd: BarUpdate) -> None:
        if not self.enabled:
            return
        closed = {t.client_id: t for t in upd.trades}
        for f in upd.fills:
            self.steps.append(("fill", f.model_dump(mode="json")))
            t = closed.get(f.client_id)
            if f.reason is not FillReason.ENTRY and t is not None:
                self.steps.append(("trade_closed", t.model_dump(mode="json")))


class Backtester:
    """``BacktestRunner`` for a ``StrategySpec`` on prior data or Monte Carlo sessions.

    Args:
        engine_factory: Builds the signal engine for a spec; defaults to
            ``ilqs.strategy.engine.SignalEngine``.
        source: Bars for ``prior_data`` runs requested by ``date``.
        instrument: Contract spec.
        pace_seconds: Wall time of a whole streamed run at ``speed=1``.
        sleep: Sleep function used only when streaming with ``speed``.
        null_shuffles: Shuffles for the null-gate p-value; 0 skips it.
        default_sigma: Points per minute for Monte Carlo random walks when no
            base session or ``sigma`` is given.

    Report:
        Backtesting (M4 strategy evaluation). Turns a saved strategy into
        trades with simulated fills and costs, and into the event stream the
        app animates. Feeds ``artifacts/<run>/events.jsonl`` and ``metrics.json``.
    """

    name = "sim"

    def __init__(
        self,
        engine_factory: EngineFactory | None = None,
        *,
        source: BarSource | None = None,
        instrument: InstrumentSpec = MNQ,
        pace_seconds: float = 10.0,
        sleep: Callable[[float], None] = time.sleep,
        null_shuffles: int = 0,
        default_sigma: float = 6.0,
    ) -> None:
        self.engine_factory = engine_factory or default_engine_factory()
        self.source = source
        self.instrument = instrument
        self.pace_seconds = pace_seconds
        self.sleep = sleep
        self.null_shuffles = null_shuffles
        self.default_sigma = default_sigma

    # ── pure run ────────────────────────────────────────────────────────────

    def run(
        self,
        spec: StrategySpec,
        bars: Sequence[Bar],
        seed: int = 0,
        mode: Mode = "prior_data",
        record: bool = True,
        history: History | None = None,
    ) -> BacktestRun:
        """Backtest ``spec`` on 1-minute ``bars``. Pure: same input, same output.

        Signals are computed over ``history`` followed by ``bars`` so the
        indicators are warm at the first traded bar. ``history`` is never
        traded, never recorded and not counted in the result.

        Args:
            spec: Strategy.
            bars: 1-minute bars to trade, in time order.
            seed: Intrabar path seed.
            mode: Label stored on the result.
            record: Keep the per-bar steps for streaming.
            history: Warm-up 1-minute bars that end before ``bars`` begin.

        Returns:
            The result, the recorded steps and the bracket templates of filled trades.
        """
        broker = SimBroker(
            fill_model=FillModel(IntrabarPath(seed), self.instrument), flat_by=spec.exit.flat_by_ct
        )
        rec = _Recorder(record)
        warm = as_frame(history)
        pending = self._signals_by_close(spec, bars, warm)
        entries: Counter[date] = Counter()
        orders: dict[str, BracketOrder] = {}
        templates: list[BracketTemplate] = []
        for i, bar in enumerate(bars):
            if record:
                rec.add("bar", bar.model_dump(mode="json"))
            upd = broker.step(bar, i)
            rec.update(upd)
            for f in upd.fills:
                if f.reason is FillReason.ENTRY:
                    entries[Session.trading_day(f.ts)] += 1
                    templates.append(BracketTemplate.from_order(orders[f.client_id]))
            sig = pending.get(i)
            if sig is None or i == len(bars) - 1 or broker.is_closing(bar):
                continue
            if (
                broker.position()[0] != 0
                or entries[Session.trading_day(bar.ts)] >= spec.max_trades_per_day
            ):
                continue
            order = self._order(spec, sig, bar, i)
            if order is None:
                continue
            for working in broker.working_orders():
                broker.cancel(working.client_id)
            broker.submit(order)
            orders[order.client_id] = order
            if record:
                placed_at = (bar.ts + timedelta(minutes=1)).isoformat()
                rec.add("order_placed", {**order.model_dump(mode="json"), "placed_at": placed_at})
        rec.update(broker.close_out(FillReason.SESSION_END))
        p_value = self._null_p(broker.trades, templates, bars, seed)
        result = BacktestResult(
            strategy=spec.name,
            mode=mode,
            seed=seed,
            bars=len(bars),
            trades=list(broker.trades),
            equity=[0.0, *np.cumsum([t.pnl_usd for t in broker.trades]).tolist()],
            stats=stats_from_trades(broker.trades, p_value),
        )
        return BacktestRun(result, rec.steps, templates, len(warm))

    def _signals_by_close(
        self, spec: StrategySpec, bars: Sequence[Bar], history: BarFrame
    ) -> dict[int, EntrySignalLike]:
        """Signals keyed by the index into ``bars`` after which their bar is complete.

        Signals whose bar completes inside ``history`` are dropped.
        """
        if not bars:
            return {}
        offset = len(history)
        frame = concat_frames(history, BarFrame.from_bars(bars))
        resampled = Resampler(spec.bar_minutes).resample(frame)
        rf = resampled.frame
        engine = self.engine_factory(spec)
        by_frame = getattr(engine, "signals_frame", None)
        # The engine reads the resampled bars with a one-minute nominal length
        # (see SignalEngine); the frame path skips a round trip through Bar objects.
        signals = (
            by_frame(BarFrame(rf.ts, rf.o, rf.h, rf.l, rf.c, rf.v, minutes=1))
            if callable(by_frame)
            else engine.signals(rf.to_bars())
        )
        out: dict[int, EntrySignalLike] = {}
        for sig in signals:
            if 0 <= sig.index < len(rf):
                at = int(resampled.last_index[sig.index]) - offset
                if at >= 0:
                    out.setdefault(at, sig)
        return out

    def _order(
        self, spec: StrategySpec, sig: EntrySignalLike, bar: Bar, i: int
    ) -> BracketOrder | None:
        r = self.instrument.round_to_tick
        try:
            return BracketOrder(
                client_id=f"{spec.name}-{bar.ts:%Y%m%d%H%M}-{i}",
                side=sig.side,
                qty=spec.qty,
                price=r(sig.limit_price),
                stop_loss=r(sig.stop_price),
                take_profit=r(sig.target_price),
                source=OrderSource.STRATEGY,
            )
        except ValidationError as e:
            log_error(
                log,
                ErrorCode.E_STRATEGY_INVALID,
                "signal skipped",
                strategy=spec.name,
                index=i,
                detail=str(e)[:200],
            )
            return None

    def _null_p(
        self,
        trades: Sequence[Trade],
        templates: Sequence[BracketTemplate],
        bars: Sequence[Bar],
        seed: int,
    ) -> float | None:
        if self.null_shuffles <= 0 or not trades or not templates:
            return None
        gate = NullGate(shuffles=self.null_shuffles, instrument=self.instrument)
        return gate.test(trades, templates, bars, seed).p_value

    # ── streaming ───────────────────────────────────────────────────────────

    def stream(
        self, spec: StrategySpec, mode: str, seed: int, **opts: object
    ) -> Iterator[BacktestEvent]:
        """``BacktestRunner``: yield ``start``, the shown run's steps, then ``summary``.

        Args:
            spec: Strategy.
            mode: ``prior_data`` or ``monte_carlo``.
            seed: Intrabar and Monte Carlo seed.
            **opts: ``run_id``; ``bars`` (1-minute bars) or ``date`` (YYYY-MM-DD,
                read from ``source``); for Monte Carlo ``runs``, ``generator`` and
                ``sigma``; ``speed`` to pace ``bar`` events in wall time.

        Yields:
            Events in order; a failure is a single ``error`` event.
        """
        run_id = str(opts.get("run_id", "run"))
        events = self.events(spec, mode, seed, run_id, opts)
        speed = opts.get("speed")
        if isinstance(speed, int | float) and speed > 0:
            yield from self._paced(events, float(speed))
        else:
            yield from events

    def events(
        self, spec: StrategySpec, mode: str, seed: int, run_id: str, opts: dict[str, object]
    ) -> list[BacktestEvent]:
        """All events of a run, computed without sleeping."""
        history, bars = self._input_bars(opts)
        if mode == "monte_carlo":
            from ilqs.sim.montecarlo import MonteCarlo

            sigma = opts.get("sigma")
            mc = MonteCarlo(
                self,
                generator="block_bootstrap"
                if opts.get("generator") == "block_bootstrap"
                else "random_walk",
                base=bars or None,
                sigma=float(sigma)
                if isinstance(sigma, int | float)
                else (None if bars else self.default_sigma),
            )
            runs = opts.get("runs", 100)
            try:
                shown, summary = mc.run_with_steps(spec, int(str(runs)), seed)
            except ValueError as e:
                return [_error(run_id, ErrorCode.E_DATA_MISSING, str(e))]
            return _wrap(run_id, mode, spec, seed, shown, summary.model_dump(mode="json"))
        if mode != "prior_data":
            return [_error(run_id, ErrorCode.E_CONFIG, f"unknown mode {mode!r}")]
        if not bars:
            return [_error(run_id, ErrorCode.E_DATA_MISSING, "no bars for this run")]
        run = self.run(spec, bars, seed, history=history)
        day = Session.trading_day(bars[0].ts).isoformat()
        return _wrap(run_id, mode, spec, seed, run, run.result.stats.model_dump(mode="json"), day)

    def _input_bars(self, opts: dict[str, object]) -> tuple[list[Bar], list[Bar]]:
        """(warm-up history, bars to trade).

        ``bars`` given directly are traded as is, after ``history`` if given.
        Otherwise the traded span is one RTH session (``date``) or ``start`` to
        ``end`` sessions read from ``source``, with ``WARMUP_DAYS`` of history
        before it.
        """
        given = opts.get("bars")
        if isinstance(given, Sequence):
            past = opts.get("history")
            history = list(past) if isinstance(past, Sequence) else []
            return [b for b in history if isinstance(b, Bar)], [
                b for b in given if isinstance(b, Bar)
            ]
        if self.source is None:
            return [], []
        start, end = target_span(opts)
        loaded = self.source.bars(start - timedelta(days=WARMUP_DAYS), end)
        cut = bisect.bisect_left([b.ts for b in loaded], start)
        return loaded[:cut], loaded[cut:]

    def _paced(self, events: list[BacktestEvent], speed: float) -> Iterator[BacktestEvent]:
        n = max(1, sum(e.kind == "bar" for e in events))
        delay = self.pace_seconds / (n * speed)
        for e in events:
            yield e
            if e.kind == "bar":
                self.sleep(delay)


def _as_date(raw: object) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw))


def target_span(opts: dict[str, object]) -> tuple[datetime, datetime]:
    """UTC ``[start, end)`` of the sessions a prior-data replay trades.

    ``date`` gives one RTH session; ``start``/``end`` give the RTH open of the
    first and the RTH close of the last session; nothing gives ``DEFAULT_DATE``.
    """
    day = _as_date(opts.get("date"))
    first = _as_date(opts.get("start")) or day
    last = _as_date(opts.get("end")) or first
    first = first or last or DEFAULT_DATE
    last = last or first
    return Session.rth_bounds(first)[0], Session.rth_bounds(last)[1]


def _wrap(
    run_id: str,
    mode: str,
    spec: StrategySpec,
    seed: int,
    run: BacktestRun,
    summary: dict[str, Any],
    day: str | None = None,
) -> list[BacktestEvent]:
    start = {
        "mode": mode,
        "strategy": spec.name,
        "bars_total": run.result.bars,
        "warmup_bars": run.warmup,
        "seed": seed,
        "date": day,
        "simulated_fills": True,
    }
    kinds: list[tuple[EventKind, dict[str, Any]]] = [
        ("start", start),
        *run.steps,
        ("summary", summary),
    ]
    return [
        BacktestEvent(run_id=run_id, seq=i, kind=k, payload=p) for i, (k, p) in enumerate(kinds)
    ]


def _error(run_id: str, code: ErrorCode, message: str) -> BacktestEvent:
    log_error(log, code, "backtest failed", run_id=run_id, detail=message)
    return BacktestEvent(
        run_id=run_id, seq=0, kind="error", payload={"error_code": str(code), "message": message}
    )
