"""Plain helpers for tests/sim: hypothesis bar strategies and fake signal engines.

Unique module name so it cannot clash with other packages' helpers.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hypothesis import strategies as st

from ilqs.core.models import MNQ, Bar, EntryRule, ExitRule, Side, StrategySpec

T0 = datetime(2025, 3, 14, 13, 30, tzinfo=UTC)  # 08:30 CT
TICK = MNQ.tick_size


@dataclass(frozen=True)
class EntrySignal:
    """Mirror of the ``ilqs.strategy.engine.EntrySignal`` contract."""

    index: int
    side: Side
    limit_price: float
    stop_price: float
    target_price: float


class ListEngine:
    """Returns a fixed signal list, and records the bars it was shown."""

    def __init__(self, signals: Sequence[EntrySignal]) -> None:
        self._signals = list(signals)
        self.seen: list[Bar] = []

    def signals(self, bars: Sequence[Bar]) -> list[EntrySignal]:
        self.seen = list(bars)
        return [s for s in self._signals if s.index < len(bars)]


class RuleEngine:
    """Builds one signal per decision bar from ``rule(bars, j)`` (None means no signal)."""

    def __init__(self, rule: Callable[[Sequence[Bar], int], EntrySignal | None]) -> None:
        self.rule = rule

    def signals(self, bars: Sequence[Bar]) -> list[EntrySignal]:
        return [s for j in range(len(bars)) if (s := self.rule(bars, j)) is not None]


def bracket_every_bar(risk_ticks: int, reward_r: float = 2.0, side: Side = Side.BUY) -> RuleEngine:
    """A no-edge engine: every bar, a marketable limit 2 ticks past the close, fixed bracket.

    The limit sits 2 ticks beyond the close, so on a bar whose open equals the
    previous close it fills at the open; the stop and target are measured from
    the close, which is then the entry.
    """
    risk = risk_ticks * TICK
    s = side.sign

    def rule(bars: Sequence[Bar], j: int) -> EntrySignal:
        c = bars[j].c
        return EntrySignal(j, side, c + s * 2 * TICK, c - s * risk, c + s * reward_r * risk)

    return RuleEngine(rule)


def make_spec(bar_minutes: int = 1, max_trades: int = 20, flat_by: str = "14:45") -> StrategySpec:
    """A minimal valid spec; the fake engines ignore its expressions."""
    return StrategySpec(
        name="sim_test",
        description="test spec",
        bar_minutes=bar_minutes,
        entry=EntryRule(when="close > 0"),
        exit=ExitRule(target_r=2.0, flat_by_ct=flat_by),
        max_trades_per_day=max_trades,
    )


@st.composite
def tick_bar(draw: st.DrawFn, ts: datetime = T0, open_ticks: int | None = None) -> Bar:
    """A tick-aligned MNQ bar with a random range and close."""
    o_t = draw(st.integers(-200, 200)) if open_ticks is None else open_ticks
    up = draw(st.integers(0, 40))
    down = draw(st.integers(0, 40))
    c_t = draw(st.integers(o_t - down, o_t + up))
    base = 20_000.0
    return Bar(
        ts=ts,
        o=base + o_t * TICK,
        h=base + (o_t + up) * TICK,
        l=base + (o_t - down) * TICK,
        c=base + c_t * TICK,
    )


@st.composite
def bar_chain(draw: st.DrawFn, min_size: int = 1, max_size: int = 12) -> list[Bar]:
    """Consecutive 1-minute bars, each opening at the previous close (gaps of up to 8 ticks)."""
    n = draw(st.integers(min_size, max_size))
    out: list[Bar] = []
    open_ticks = 0
    for i in range(n):
        b = draw(tick_bar(ts=T0 + timedelta(minutes=i), open_ticks=open_ticks))
        out.append(b)
        open_ticks = round((b.c - 20_000.0) / TICK) + draw(st.integers(-8, 8))
    return out
