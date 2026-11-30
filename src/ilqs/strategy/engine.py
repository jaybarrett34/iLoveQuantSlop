"""Turns a ``StrategySpec`` into entry signals over a bar series.

The engine is causal: the signal at bar ``i`` is a function of bars ``0..i``
only. Features come from ``ilqs.data.features`` (backward only), expressions
from ``ilqs.strategy.expr`` (``prev`` looks one bar back, never forward), and
the per-day trade count and edge trigger only look at earlier bars.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from ilqs.core.models import MNQ, Bar, InstrumentSpec, Side, StrategySpec
from ilqs.core.timeutil import parse_hhmm
from ilqs.data.features import FeatureEngine
from ilqs.data.frame import BarFrame
from ilqs.data.sessions import PHASE_RTH, RTH_CLOSE_MIN
from ilqs.strategy.expr import Expression, compile_expr
from ilqs.strategy.io import validate_spec

BoolArray = npt.NDArray[np.bool_]
FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True)
class EntrySignal:
    """One entry decision.

    Attributes:
        index: Index into the bars passed in; the decision uses ``bars[: index + 1]`` only.
        side: Buy or sell.
        limit_price: Entry limit, tick rounded.
        stop_price: Protective stop, tick rounded, at least one tick from entry.
        target_price: Take profit, tick rounded, ``target_r`` times the stop distance.
    """

    index: int
    side: Side
    limit_price: float
    stop_price: float
    target_price: float


class BracketPricer:
    """Stop and target prices from a spec's ``ExitRule``.

    The stop distance is ``stop_ticks`` when set, otherwise ``stop_atr_mult``
    times ATR(14), then clamped to ``stop_clamp_ticks`` and rounded to whole
    ticks (minimum one). The target is ``target_r`` times that distance.

    Args:
        spec: The strategy.
        instrument: Tick size.
    """

    def __init__(self, spec: StrategySpec, instrument: InstrumentSpec = MNQ) -> None:
        self.rule = spec.exit
        self.side = spec.entry.side
        self.instrument = instrument

    def stop_ticks(self, atr: float) -> float | None:
        """Stop distance in whole ticks, or None when it cannot be computed (ATR warmup)."""
        tick = self.instrument.tick_size
        if self.rule.stop_ticks is not None:
            ticks = float(self.rule.stop_ticks)
        elif self.rule.stop_atr_mult is not None and np.isfinite(atr) and atr > 0:
            ticks = self.rule.stop_atr_mult * atr / tick
        else:
            return None
        if self.rule.stop_clamp_ticks is not None:
            lo, hi = self.rule.stop_clamp_ticks
            ticks = min(max(ticks, lo), hi)
        return float(max(1, round(ticks)))

    def bracket(self, entry: float, atr: float) -> tuple[float, float, float] | None:
        """(limit, stop, target) for an entry price, or None if no stop distance exists."""
        if not np.isfinite(entry) or entry <= 0:
            return None
        ticks = self.stop_ticks(atr)
        if ticks is None:
            return None
        tick = self.instrument.tick_size
        limit = self.instrument.round_to_tick(entry)
        target_ticks = max(1, round(ticks * self.rule.target_r))
        sign = self.side.sign
        stop = self.instrument.round_to_tick(limit - sign * ticks * tick)
        target = self.instrument.round_to_tick(limit + sign * target_ticks * tick)
        return limit, stop, target


class SignalEngine:
    """Entry signals for one strategy.

    A bar signals when every filter and ``entry.when`` are true on it and
    ``entry.when`` was not already true on the previous bar (edge trigger, so a
    condition that stays true does not re-enter every bar). It must also be in
    the spec's session (``conditions.session``), open before ``exit.flat_by_ct``
    minus one bar of ``spec.bar_minutes``, and the day must have fewer than
    ``max_trades_per_day`` earlier signals. The entry limit is ``entry.price``
    and the bracket comes from ``BracketPricer``.

    The engine uses whatever bar size it is given (the backtester resamples to
    ``spec.bar_minutes`` first). The bar frame is built with a one-minute
    nominal length, which only makes the opening range become known at the
    first bar opening at or after 08:45 CT for longer bars: conservative, never
    early.

    Args:
        spec: The strategy. Validated again here.
        instrument: Tick size for rounding.

    Raises:
        IlqsError: ``E_STRATEGY_INVALID`` if the spec does not validate.

    Report:
        The deterministic strategy logic. Given the same bars it always gives
        the same entries, and a property test checks that cutting the series at
        any bar never changes an earlier signal: the strategy cannot see the
        future.
    """

    def __init__(self, spec: StrategySpec, instrument: InstrumentSpec = MNQ) -> None:
        self.spec = validate_spec(spec)
        self.instrument = instrument
        self.filters: list[Expression] = [compile_expr(f) for f in spec.filters]
        self.when = compile_expr(spec.entry.when)
        self.price = compile_expr(spec.entry.price)
        self.pricer = BracketPricer(spec, instrument)
        self.features = FeatureEngine()
        flat = parse_hhmm(spec.exit.flat_by_ct)
        self.last_entry_minute = flat.hour * 60 + flat.minute - spec.bar_minutes

    def environment(self, frame: BarFrame) -> Mapping[str, FloatArray]:
        """Indicator columns for ``frame`` (backward only)."""
        return self.features.compute(frame)

    def session_mask(self, frame: BarFrame) -> BoolArray:
        """Bars in the spec's session and before the flat-by cutoff."""
        cal = frame.calendar
        rth = cal.phase == PHASE_RTH
        want = self.spec.conditions.session
        in_session = rth if want == "rth" else ~rth if want == "globex" else np.ones_like(rth)
        minute = cal.minute_of_day
        too_late = (minute >= self.last_entry_minute) & (minute < RTH_CLOSE_MIN)
        return np.asarray(in_session & ~too_late)

    def raw_mask(self, env: Mapping[str, FloatArray]) -> tuple[BoolArray, BoolArray]:
        """(``entry.when`` mask, all filters mask)."""
        when = self.when.mask(env)
        filt = np.ones(len(when), dtype=np.bool_)
        for f in self.filters:
            filt &= f.mask(env)
        return when, filt

    def signals(self, bars: Sequence[Bar]) -> list[EntrySignal]:
        """Entry signals over ``bars`` (oldest first)."""
        return self.signals_frame(BarFrame.from_bars(bars))

    def signals_frame(self, frame: BarFrame) -> list[EntrySignal]:
        """Entry signals over a bar frame (same rules as ``signals``, no ``Bar`` objects)."""
        if len(frame) == 0:
            return []
        env = self.environment(frame)
        when, filt = self.raw_mask(env)
        fresh = when.copy()
        fresh[1:] &= ~when[:-1]
        candidate = fresh & filt & self.session_mask(frame)
        prices = self.price.values(env)
        atr = env["atr14"]
        session = frame.calendar.session_id
        per_day: dict[int, int] = {}
        out: list[EntrySignal] = []
        for i in np.flatnonzero(candidate).tolist():
            day = int(session[i])
            if per_day.get(day, 0) >= self.spec.max_trades_per_day:
                continue
            bracket = self.pricer.bracket(float(prices[i]), float(atr[i]))
            if bracket is None:
                continue
            per_day[day] = per_day.get(day, 0) + 1
            limit, stop, target = bracket
            out.append(EntrySignal(i, self.spec.entry.side, limit, stop, target))
        return out
