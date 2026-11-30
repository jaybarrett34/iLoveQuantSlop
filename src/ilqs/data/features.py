"""Backward-only bar features.

Every feature at bar ``i`` is a function of bars ``0..i`` only. Bar ``i`` itself
is included because a decision is taken at its close. The test
``tests/data/test_features.py`` proves this by recomputing on every prefix.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Mapping, Sequence

import numpy as np
from scipy.signal import lfilter

from ilqs.core.models import Bar
from ilqs.data.frame import BarFrame, FloatArray, IntArray
from ilqs.data.sessions import (
    OPENING_RANGE_END_MIN,
    PHASE_GLOBEX_PRE,
    PHASE_RTH,
    RTH_OPEN_MIN,
    group_starts,
)

FEATURE_NAMES: tuple[str, ...] = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "ret1",
    "ret5",
    "ema20",
    "ema50",
    "ema100",
    "atr14",
    "vwap",
    "rsi14",
    "or_high",
    "or_low",
    "prior_high",
    "prior_low",
    "prior_close",
    "daily_sma20",
    "rth_open",
    "range_pos",
    "minute_of_day",
)


# ── pure array helpers ───────────────────────────────────────────────────────


def ema(x: FloatArray, alpha: float, warmup: int) -> FloatArray:
    """Exponential moving average seeded with the first value; NaN for ``warmup`` bars.

    Args:
        x: Input series.
        alpha: Smoothing factor in (0, 1].
        warmup: Leading bars to mask as NaN (unstable estimate).

    Returns:
        ``y[i] = alpha * x[i] + (1 - alpha) * y[i - 1]``, ``y[0] = x[0]``.
    """
    if len(x) == 0:
        return np.zeros(0)
    zi = np.array([(1.0 - alpha) * x[0]])
    y, _ = lfilter([alpha], [1.0, -(1.0 - alpha)], x, zi=zi)
    out = np.asarray(y, dtype=np.float64)
    out[: min(warmup, len(out))] = np.nan
    return out


def shift(x: FloatArray, k: int = 1) -> FloatArray:
    """``x`` delayed by ``k`` bars, NaN-filled at the start."""
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[: len(x) - k]
    return out


def true_range(h: FloatArray, l: FloatArray, c: FloatArray) -> FloatArray:  # noqa: E741
    """Wilder's true range; the first bar uses its own high minus low."""
    pc = shift(c)
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    if len(tr):
        tr[0] = h[0] - l[0]
    return tr


def rsi(c: FloatArray, n: int) -> FloatArray:
    """Wilder RSI over ``n`` bars, NaN until ``n`` changes have been seen."""
    if len(c) < 2:
        return np.full(len(c), np.nan)
    d = np.diff(c, prepend=c[0])
    gain = ema(np.maximum(d, 0.0), 1.0 / n, 0)
    loss = ema(np.maximum(-d, 0.0), 1.0 / n, 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = gain / loss
        out = np.where(loss == 0, np.where(gain == 0, 50.0, 100.0), 100.0 - 100.0 / (1.0 + rs))
    out = out.astype(np.float64)
    out[: min(n, len(out))] = np.nan
    return out


def group_cumsum(x: FloatArray, starts: IntArray) -> FloatArray:
    """Cumulative sum that restarts at each group start index.

    Summed per group rather than as one global cumsum minus an offset, so a
    long series does not lose precision to cancellation.
    """
    return group_accumulate(x, starts, np.add)


def group_accumulate(x: FloatArray, starts: IntArray, op: np.ufunc) -> FloatArray:
    """Running ``op`` (``np.add``, ``np.maximum``, ``np.minimum``), restarting per group."""
    out = np.empty(len(x))
    bounds = np.append(starts, len(x))
    for a, b in itertools.pairwise(bounds):
        out[a:b] = op.accumulate(x[a:b])
    return out


# ── feature set ──────────────────────────────────────────────────────────────


class FeatureSet(Mapping[str, FloatArray]):
    """Named feature columns aligned to a ``BarFrame``."""

    def __init__(self, columns: dict[str, FloatArray]) -> None:
        self._cols = columns

    def __getitem__(self, key: str) -> FloatArray:
        return self._cols[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._cols)

    def __len__(self) -> int:
        return len(self._cols)

    def at(self, i: int) -> dict[str, float]:
        """Finite feature values at bar ``i`` (NaN warmup values are omitted)."""
        out: dict[str, float] = {}
        for k, col in self._cols.items():
            val = float(col[i])
            if np.isfinite(val):
                out[k] = val
        return out


class FeatureEngine:
    """Computes the fixed feature vocabulary used by prompts and strategies.

    Features: OHLCV; 1 and 5 bar log returns; EMA 20/50/100; Wilder ATR(14)
    and RSI(14); VWAP anchored at each session phase (Globex, RTH, post-close);
    the opening range high/low of the first 15 RTH minutes (available once
    08:45 CT has closed); prior trading day RTH high, low and close; the 20-day
    SMA of prior RTH closes; today's RTH open; position in the current
    segment's range; and the CT minute of day of the bar's open.

    Report:
        The indicators the LLM is shown and the strategies trade on. Each value
        at a bar uses only that bar and earlier ones (a test recomputes every
        feature on every prefix of the data to prove it), so nothing from the
        future can leak into a prompt or a backtest decision.
    """

    names: tuple[str, ...] = FEATURE_NAMES

    def compute(self, frame: BarFrame) -> FeatureSet:
        """All features for ``frame``."""
        n = len(frame)
        cal = frame.calendar
        cols: dict[str, FloatArray] = {
            "open": frame.o,
            "high": frame.h,
            "low": frame.l,
            "close": frame.c,
            "volume": frame.v,
            "minute_of_day": cal.minute_of_day.astype(np.float64),
        }
        if n == 0:
            for name in FEATURE_NAMES:
                cols.setdefault(name, np.zeros(0))
            return FeatureSet(cols)
        logc = np.log(frame.c)
        cols["ret1"] = logc - shift(logc, 1)
        cols["ret5"] = logc - shift(logc, 5)
        for p in (20, 50, 100):
            cols[f"ema{p}"] = ema(frame.c, 2.0 / (p + 1.0), p - 1)
        cols["atr14"] = ema(true_range(frame.h, frame.l, frame.c), 1.0 / 14.0, 13)
        cols["rsi14"] = rsi(frame.c, 14)
        cols.update(self._segment_features(frame))
        cols.update(self._daily_features(frame))
        return FeatureSet({k: cols[k] for k in FEATURE_NAMES})

    @staticmethod
    def _segment_features(frame: BarFrame) -> dict[str, FloatArray]:
        """VWAP and range position, restarting at each session phase."""
        starts = group_starts(frame.calendar.segment_id)
        tp = (frame.h + frame.l + frame.c) / 3.0
        vol = np.where(frame.v > 0, frame.v, 0.0)
        cv = group_cumsum(vol, starts)
        cpv = group_cumsum(tp * vol, starts)
        count = group_cumsum(np.ones(len(frame)), starts)
        ctp = group_cumsum(tp, starts)
        with np.errstate(divide="ignore", invalid="ignore"):
            vwap = np.where(cv > 0, cpv / np.where(cv > 0, cv, 1.0), ctp / count)
            hi = group_accumulate(frame.h, starts, np.maximum)
            lo = group_accumulate(frame.l, starts, np.minimum)
            span = hi - lo
            pos = np.where(span > 0, (frame.c - lo) / np.where(span > 0, span, 1.0), 0.5)
        return {"vwap": vwap.astype(np.float64), "range_pos": pos.astype(np.float64)}

    @staticmethod
    def _daily_features(frame: BarFrame) -> dict[str, FloatArray]:
        """Opening range, today's RTH open, prior-day RTH levels and the daily SMA."""
        n = len(frame)
        cal = frame.calendar
        sess = cal.session_id
        rth = cal.phase == PHASE_RTH
        after_open = cal.phase != PHASE_GLOBEX_PRE
        out = {k: np.full(n, np.nan) for k in ("or_high", "or_low", "rth_open")}

        rth_idx = np.flatnonzero(rth)
        if len(rth_idx) == 0:
            for k in ("prior_high", "prior_low", "prior_close", "daily_sma20"):
                out[k] = np.full(n, np.nan)
            return out

        # per-session RTH aggregates, sessions in time order
        rs = sess[rth_idx]
        starts = group_starts(rs)
        uniq = rs[starts]
        d_high = np.maximum.reduceat(frame.h[rth_idx], starts)
        d_low = np.minimum.reduceat(frame.l[rth_idx], starts)
        last = np.append(starts[1:], len(rth_idx)) - 1
        d_close = frame.c[rth_idx][last]
        d_open = frame.o[rth_idx][starts]
        first_rth_bar = rth_idx[starts]

        # k = index of the bar's own session among RTH sessions (or insertion point)
        k = np.searchsorted(uniq, sess, side="left")
        has_prior = k >= 1
        prior = np.clip(k - 1, 0, None)
        out["prior_high"] = np.where(has_prior, d_high[prior], np.nan)
        out["prior_low"] = np.where(has_prior, d_low[prior], np.nan)
        out["prior_close"] = np.where(has_prior, d_close[prior], np.nan)
        csum = np.concatenate(([0.0], np.cumsum(d_close)))
        has20 = k >= 20
        hi20 = np.where(has20, k, 0)
        lo20 = np.where(has20, k - 20, 0)
        out["daily_sma20"] = np.where(has20, (csum[hi20] - csum[lo20]) / 20.0, np.nan)

        # today's RTH open and opening range: same session, at/after the first RTH bar
        same = (k < len(uniq)) & (uniq[np.clip(k, 0, len(uniq) - 1)] == sess)
        kk = np.clip(k, 0, len(uniq) - 1)
        idx = np.arange(n)
        started = same & after_open & (idx >= first_rth_bar[kk])
        out["rth_open"] = np.where(started, d_open[kk], np.nan)

        in_or = (
            rth & (cal.minute_of_day < OPENING_RANGE_END_MIN) & (cal.minute_of_day >= RTH_OPEN_MIN)
        )
        or_hi = np.full(len(uniq), np.nan)
        or_lo = np.full(len(uniq), np.nan)
        or_idx = np.flatnonzero(in_or)
        if len(or_idx):
            os_ = sess[or_idx]
            ostarts = group_starts(os_)
            pos = np.searchsorted(uniq, os_[ostarts])
            or_hi[pos] = np.maximum.reduceat(frame.h[or_idx], ostarts)
            or_lo[pos] = np.minimum.reduceat(frame.l[or_idx], ostarts)
        bar_end_min = cal.minute_of_day + frame.minutes
        or_ready = started & (bar_end_min >= OPENING_RANGE_END_MIN)
        out["or_high"] = np.where(or_ready, or_hi[kk], np.nan)
        out["or_low"] = np.where(or_ready, or_lo[kk], np.nan)
        return out


def latest_indicators(bars: Sequence[Bar]) -> dict[str, float]:
    """Every finite feature at the last of ``bars`` (oldest first); empty for no bars.

    Backward only like ``FeatureEngine``: the values use ``bars`` and nothing after.
    This is the ``indicators`` function the ``get_indicators`` tool calls.
    """
    if not bars:
        return {}
    return FeatureEngine().compute(BarFrame.from_bars(bars)).at(len(bars) - 1)
