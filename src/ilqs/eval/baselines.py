"""Baselines: the paired coin, a persistence rule, and gradient boosting on backward features.

The gradient-boosting baseline ports trade-tape's ``bin/edge/ml_ceiling.py``
(MIT, same author): a flexible tree ensemble with enough capacity to fit noise
in sample, scored out of sample with walk-forward folds, and run a second time
on shuffled labels so a null out-of-sample result cannot be blamed on
underfitting. The fold construction ports trade-tape's
``src/tradetape/validation.py`` (expanding walk-forward with purging), using
window end times instead of indices.

Report:
    Baselines section (M3 and M4: when is a classical model the right tool?).
    trade-tape found AUC 0.979 in sample and 0.498 out of sample on four years
    of MNQ; the expectation here is the same, about 0.5 out of sample. That
    tells the reader what "no signal in these features" looks like before the
    LLM's numbers are read. Feeds ``baselines.json``.
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

import numpy as np
from pydantic import Field
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from ilqs.core.models import MNQ, Direction, InstrumentSpec, Window, WindowLabel
from ilqs.core.seeds import stable_seed
from ilqs.core.timeutil import to_ct
from ilqs.eval.config import GBMSpec
from ilqs.eval.estimates import Estimate, EvalResult, MeanEstimate, Proportion, num, pct_ci, pval
from ilqs.eval.experiments import coin_direction
from ilqs.eval.probe import trailing_realized_vol
from ilqs.eval.records import is_hit, pnl_ticks
from ilqs.eval.stats import FloatArray, binomial_test, bootstrap_indices_ci

_RET_LAGS = (1, 5, 15, 30, 60)


# ── features ─────────────────────────────────────────────────────────────────


def backward_features(window: Window) -> dict[str, float]:
    """Features computed from the window's own bars, so only from data at or before its end.

    Missing history gives NaN, which the gradient-boosting model handles natively.

    Args:
        window: The window.

    Returns:
        Returns over several lags, realized volatility, range position, a
        normalised average bar range, relative volume and the CT minute of day.
    """
    bars = window.bars
    nan = float("nan")
    if not bars:
        return {}
    c = np.array([b.c for b in bars])
    h = np.array([b.h for b in bars])
    lo = np.array([b.l for b in bars])
    v = np.array([b.v for b in bars])
    out: dict[str, float] = {}
    for k in _RET_LAGS:
        out[f"ret_{k}"] = float(c[-1] / c[-1 - k] - 1) if len(c) > k and c[-1 - k] else nan
    for k in (30, 60):
        rv = trailing_realized_vol(window, k)
        out[f"rv_{k}"] = nan if rv is None else rv
    hi60, lo60 = float(h[-60:].max()), float(lo[-60:].min())
    out["range_pos_60"] = (float(c[-1]) - lo60) / (hi60 - lo60) if hi60 > lo60 else 0.5
    out["avg_range_14"] = float(np.mean(h[-14:] - lo[-14:]) / c[-1]) if c[-1] else nan
    base = float(np.mean(v[-60:]))
    out["rel_volume_5"] = float(np.mean(v[-5:]) / base) if base > 0 else nan
    ct = to_ct(window.end)
    out["minute_of_day_ct"] = float(ct.hour * 60 + ct.minute)
    return out


def feature_matrix(windows: Sequence[Window]) -> tuple[FloatArray, list[str]]:
    """Stack backward features plus any precomputed ``Window.features`` into a matrix.

    Only precomputed feature names present in every window are used, so the
    columns mean the same thing in every row.

    Args:
        windows: Windows, in the row order wanted.

    Returns:
        (x, column names).
    """
    rows = [backward_features(w) for w in windows]
    shared = set.intersection(*(set(w.features) for w in windows)) if windows else set()
    names = sorted(set().union(*(r.keys() for r in rows))) + sorted(f"pre_{k}" for k in shared)
    data = [
        [r.get(n, float("nan")) for n in names if not n.startswith("pre_")]
        + [w.features[k] for k in sorted(shared)]
        for r, w in zip(rows, windows, strict=True)
    ]
    return np.asarray(data, dtype=np.float64).reshape(len(windows), len(names)), names


# ── walk-forward folds ───────────────────────────────────────────────────────


class Fold(Estimate):
    """Row indices of one walk-forward fold (rows sorted by window end)."""

    index: int
    train: list[int]
    test: list[int]


def walk_forward_splits(
    ends: Sequence[datetime], horizon_minutes: int, n_splits: int
) -> list[Fold]:
    """Expanding walk-forward folds with purging.

    Rows must be sorted by end time. Test blocks are contiguous; training rows
    are all earlier rows whose label interval (end, end + horizon] closes before
    the first test window ends, so no training label overlaps the test period.

    Args:
        ends: Window end times, ascending.
        horizon_minutes: Label horizon.
        n_splits: Number of test blocks.

    Returns:
        The folds; empty if there are too few rows.
    """
    n = len(ends)
    if any(b < a for a, b in itertools.pairwise(ends)):
        raise ValueError("ends must be sorted ascending")
    size = n // (n_splits + 1)
    if size < 1:
        return []
    horizon = timedelta(minutes=horizon_minutes)
    folds: list[Fold] = []
    for k in range(n_splits):
        start = size * (k + 1)
        stop = n if k == n_splits - 1 else start + size
        first_test_end = ends[start]
        train = [i for i in range(start) if ends[i] + horizon < first_test_end]
        folds.append(Fold(index=k, train=train, test=list(range(start, stop))))
    return folds


def leakage_violations(
    folds: Sequence[Fold], ends: Sequence[datetime], horizon_minutes: int
) -> list[tuple[int, int]]:
    """(fold, row) pairs where a training label overlaps the test period; should be empty.

    Port of trade-tape ``validation.leakage_report`` for time-based folds.
    """
    horizon = timedelta(minutes=horizon_minutes)
    out: list[tuple[int, int]] = []
    for f in folds:
        if not f.test:
            continue
        lo, hi = ends[min(f.test)], ends[max(f.test)]
        test = set(f.test)
        out.extend(
            (f.index, i)
            for i in f.train
            if i in test or (ends[i] + horizon >= lo and ends[i] <= hi + horizon)
        )
    return out


# ── classifier ───────────────────────────────────────────────────────────────


def _auc(y: FloatArray, p: FloatArray) -> float:
    if len(np.unique(y)) < 2:
        return float("nan")
    return float(roc_auc_score(y, p))


class FoldScore(Estimate):
    """In-sample and out-of-sample AUC of one fold."""

    index: int
    n_train: int
    n_test: int
    auc_in: float | None
    auc_out: float | None


class ClassifierReport(Estimate):
    """Walk-forward AUCs for one target, with the shuffled-label control.

    Attributes:
        auc_in_mean: Mean training-set AUC over folds (capacity to fit).
        auc_out_pooled: AUC of all out-of-sample predictions pooled.
        auc_out_ci: Seeded bootstrap 95% interval of ``auc_out_pooled``.
        shuffled_auc_in_mean: Same model on permuted labels, in sample.
        shuffled_auc_out_pooled: Same model on permuted labels, out of sample.
    """

    target: str
    n: int
    n_oos: int
    features: list[str]
    folds: list[FoldScore]
    auc_in_mean: float | None
    auc_out_mean: float | None
    auc_out_pooled: float | None
    auc_out_ci: tuple[float | None, float | None]
    shuffled_auc_in_mean: float | None
    shuffled_auc_out_pooled: float | None
    capacity: dict[str, float | int | None] = Field(default_factory=dict)


def _nan_to_none(x: float) -> float | None:
    return None if math.isnan(x) else x


def _mean_or_none(xs: Sequence[float]) -> float | None:
    vals = [x for x in xs if not math.isnan(x)]
    return statistics.fmean(vals) if vals else None


def _fit_folds(
    x: FloatArray, y: FloatArray, folds: Sequence[Fold], spec: GBMSpec, seed: int
) -> tuple[list[FoldScore], FloatArray]:
    oos = np.full(len(y), np.nan)
    scores: list[FoldScore] = []
    for f in folds:
        tr, te = np.array(f.train, dtype=int), np.array(f.test, dtype=int)
        if len(tr) < 2 or len(np.unique(y[tr])) < 2:
            scores.append(
                FoldScore(index=f.index, n_train=len(tr), n_test=len(te), auc_in=None, auc_out=None)
            )
            continue
        m = HistGradientBoostingClassifier(random_state=seed, **spec.capacity())
        m.fit(x[tr], y[tr])
        p_in = m.predict_proba(x[tr])[:, 1]
        oos[te] = m.predict_proba(x[te])[:, 1]
        scores.append(
            FoldScore(
                index=f.index,
                n_train=len(tr),
                n_test=len(te),
                auc_in=_nan_to_none(_auc(y[tr], p_in)),
                auc_out=_nan_to_none(_auc(y[te], oos[te])),
            )
        )
    return scores, oos


def walk_forward_classifier(
    x: FloatArray,
    y: FloatArray,
    ends: Sequence[datetime],
    *,
    horizon_minutes: int,
    spec: GBMSpec,
    seed: int,
    target: str,
    names: Sequence[str] = (),
) -> tuple[ClassifierReport, FloatArray]:
    """Fit gradient boosting fold by fold, on real and on shuffled labels.

    Args:
        x: Feature matrix, rows sorted by ``ends``.
        y: 0/1 target.
        ends: Window end times, ascending.
        horizon_minutes: Label horizon, for purging.
        spec: Model capacity and number of folds.
        seed: Model, shuffle and bootstrap seed.
        target: Name of the target, for the report.
        names: Feature names.

    Returns:
        (report, out-of-sample probabilities with NaN for rows never tested).
    """
    folds = walk_forward_splits(ends, horizon_minutes, spec.n_splits)
    scores, oos = _fit_folds(x, y, folds, spec, seed)
    shuffled = np.random.default_rng(stable_seed("shuffle", seed, target)).permutation(y)
    s_scores, s_oos = _fit_folds(x, shuffled, folds, spec, seed)
    tested = ~np.isnan(oos)
    yt, pt = y[tested], oos[tested]
    pooled = _auc(yt, pt)
    lo, hi = (
        bootstrap_indices_ci(
            int(tested.sum()),
            lambda i: _auc(yt[i], pt[i]),
            seed=stable_seed("auc_ci", seed, target),
            n_boot=500,
        )
        if tested.sum()
        else (float("nan"), float("nan"))
    )
    s_tested = ~np.isnan(s_oos)
    report = ClassifierReport(
        target=target,
        n=len(y),
        n_oos=int(tested.sum()),
        features=list(names),
        folds=scores,
        auc_in_mean=_mean_or_none([s.auc_in for s in scores if s.auc_in is not None]),
        auc_out_mean=_mean_or_none([s.auc_out for s in scores if s.auc_out is not None]),
        auc_out_pooled=_nan_to_none(pooled),
        auc_out_ci=(_nan_to_none(lo), _nan_to_none(hi)),
        shuffled_auc_in_mean=_mean_or_none([s.auc_in for s in s_scores if s.auc_in is not None]),
        shuffled_auc_out_pooled=_nan_to_none(_auc(shuffled[s_tested], s_oos[s_tested])),
        capacity=spec.capacity(),
    )
    return report, oos


# ── baselines on windows ─────────────────────────────────────────────────────


class GBMBaselineResult(EvalResult):
    """Gradient-boosting direction baseline, scored like the LLM on its out-of-sample calls."""

    status: str
    report: ClassifierReport | None
    hit_rate: Proportion | None
    pnl_ticks: MeanEstimate | None


def _sorted_pairs(pairs: Sequence[tuple[Window, WindowLabel]]) -> list[tuple[Window, WindowLabel]]:
    return sorted(pairs, key=lambda p: (p[0].end, p[0].window_id))


def gbm_direction_baseline(
    pairs: Sequence[tuple[Window, WindowLabel]],
    *,
    spec: GBMSpec,
    seed: int,
    alpha: float = 0.05,
    n_boot: int = 2000,
    instrument: InstrumentSpec = MNQ,
) -> tuple[GBMBaselineResult, dict[str, Direction]]:
    """Gradient boosting on backward features, predicting the sign of the next move.

    Args:
        pairs: (window, label) pairs; any order.
        spec: Capacity, folds and minimum sample size.
        seed: Seed for the model, the shuffle and the bootstrap.
        alpha: Significance level.
        n_boot: Bootstrap replicates for P&L.
        instrument: Instrument for P&L after cost.

    Returns:
        (result, out-of-sample direction calls by window id). The result's
        p-value is the one-sided binomial test of its out-of-sample hit rate.
    """
    rows = _sorted_pairs(pairs)
    h0 = "Out-of-sample hit rate of the boosted model is at most 50%."
    if not spec.enabled or len(rows) < spec.min_windows:
        why = "disabled" if not spec.enabled else f"needs {spec.min_windows} windows"
        return GBMBaselineResult(
            test="gbm_baseline",
            null_hypothesis=h0,
            n=len(rows),
            p_value=None,
            interpretation=f"The gradient-boosting baseline was not run ({why}; have {len(rows)}).",
            status="skipped",
            report=None,
            hit_rate=None,
            pnl_ticks=None,
        ), {}
    windows = [w for w, _ in rows]
    x, names = feature_matrix(windows)
    y = np.array([1.0 if lab.move_points > 0 else 0.0 for _, lab in rows])
    report, oos = walk_forward_classifier(
        x,
        y,
        [w.end for w in windows],
        horizon_minutes=max(lab.horizon_minutes for _, lab in rows),
        spec=spec,
        seed=seed,
        target="direction_up",
        names=names,
    )
    preds = {
        w.window_id: Direction.UP if p > 0.5 else Direction.DOWN
        for w, p in zip(windows, oos, strict=True)
        if not np.isnan(p)
    }
    moves = {w.window_id: lab.move_points for w, lab in rows}
    hits = [is_hit(d, moves[wid]) for wid, d in preds.items()]
    hit = Proportion.of_flags(hits, alpha)
    pnl = MeanEstimate.of(
        [pnl_ticks(d, moves[wid], instrument) for wid, d in preds.items()],
        seed=stable_seed("gbm_pnl", seed),
        n_boot=n_boot,
        alpha=alpha,
    )
    p = binomial_test(hit.k, hit.n, 0.5) if hit.n else None
    lo, hi = report.auc_out_ci
    clears = lo is not None and lo > 0.5
    text = (
        f"Gradient boosting on {len(names)} backward features reached AUC "
        f"{_fmt(report.auc_in_mean)} in sample but {_fmt(report.auc_out_pooled)} out of sample "
        f"(95% CI {_fmt(lo)} to {_fmt(hi)}, n={report.n_oos}; shuffled labels "
        f"{_fmt(report.shuffled_auc_out_pooled)}), so "
        + (
            "its out-of-sample signal clears 0.5"
            if clears
            else "it found no direction signal that survives out of sample"
        )
        + f"; its calls were right {pct_ci(hit)} ({pval(p)}) and made "
        f"{num(pnl.mean)} ticks per call after cost."
    )
    return GBMBaselineResult(
        test="gbm_baseline",
        null_hypothesis=h0,
        n=hit.n,
        p_value=p,
        interpretation=text,
        status="ok",
        report=report,
        hit_rate=hit,
        pnl_ticks=pnl,
    ), preds


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def coin_baseline(window_ids: Sequence[str], seed: int) -> dict[str, Direction]:
    """The paired coin's call for each window (same coin the net-skill test uses)."""
    return {w: coin_direction(w, seed) for w in window_ids}


def persistence_vol_baseline(windows: Sequence[Window]) -> dict[str, bool]:
    """Predict "high next-hour volatility" when trailing volatility is above its running median.

    The median is over earlier windows only (by end time), so the rule never
    uses information from a later window. The first window gets no prediction.

    Args:
        windows: Windows, any order.

    Returns:
        {window_id: predicted high?}.
    """
    out: dict[str, bool] = {}
    seen: list[float] = []
    for w in sorted(windows, key=lambda w: (w.end, w.window_id)):
        rv = trailing_realized_vol(w)
        if rv is None:
            continue
        if seen:
            out[w.window_id] = rv > statistics.median(seen)
        seen.append(rv)
    return out


def gbm_vol_baseline(
    pairs: Sequence[tuple[Window, WindowLabel]], *, spec: GBMSpec, seed: int
) -> tuple[ClassifierReport | None, dict[str, bool]]:
    """Gradient boosting predicting above-median next-hour realized volatility.

    Args:
        pairs: (window, label) pairs; windows without a volatility label are dropped.
        spec: Capacity and folds.
        seed: Seed.

    Returns:
        (report or None if too few windows, out-of-sample predictions).
    """
    rows = [p for p in _sorted_pairs(pairs) if p[1].realized_vol_next_hour is not None]
    if not spec.enabled or len(rows) < spec.min_windows:
        return None, {}
    vols = [float(lab.realized_vol_next_hour or 0.0) for _, lab in rows]
    thr = statistics.median(vols)
    windows = [w for w, _ in rows]
    x, names = feature_matrix(windows)
    y = np.array([1.0 if v > thr else 0.0 for v in vols])
    report, oos = walk_forward_classifier(
        x,
        y,
        [w.end for w in windows],
        horizon_minutes=60,
        spec=spec,
        seed=seed,
        target="vol_above_median",
        names=names,
    )
    preds = {
        w.window_id: bool(p > 0.5) for w, p in zip(windows, oos, strict=True) if not np.isnan(p)
    }
    return report, preds


def window_ends(pairs: Sequence[tuple[Window, WindowLabel]]) -> Mapping[str, datetime]:
    """Window end times by id."""
    return {w.window_id: w.end for w, _ in pairs}
