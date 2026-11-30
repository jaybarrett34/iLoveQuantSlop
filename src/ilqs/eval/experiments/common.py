"""Helpers shared by every test: record selection, the paired coin, paired McNemar.

Report:
    The paired coin (trade-tape research note 107) is defined once here, so the
    net-skill test and the coin baseline always flip the same coin.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from ilqs.core.models import Direction
from ilqs.core.seeds import stable_seed
from ilqs.eval.records import CallRecord
from ilqs.eval.stats import (
    mcnemar_exact,
)

# ── selection helpers ────────────────────────────────────────────────────────


def select(
    records: Iterable[CallRecord],
    *,
    arms: Sequence[str] | None = None,
    strategy: str | None = None,
    framing: str | None = None,
    sample_idx: int | None = None,
) -> list[CallRecord]:
    """Filter records by arm, strategy, framing and sample index (None means any).

    Args:
        records: All records of a run.
        arms: Arm names to keep.
        strategy: Prompt strategy to keep.
        framing: Framing to keep.
        sample_idx: Repeat index to keep.

    Returns:
        Matching records in input order.
    """
    return [
        r
        for r in records
        if (arms is None or r.arm in arms)
        and (strategy is None or r.strategy == strategy)
        and (framing is None or r.framing == framing)
        and (sample_idx is None or r.sample_idx == sample_idx)
    ]


def one_per_window(records: Iterable[CallRecord]) -> dict[str, CallRecord]:
    """The lowest-sample-index record for each window (first arm wins on ties)."""
    out: dict[str, CallRecord] = {}
    for r in records:
        cur = out.get(r.window_id)
        if cur is None or r.sample_idx < cur.sample_idx:
            out[r.window_id] = r
    return out


def coin_direction(window_id: str, seed: int) -> Direction:
    """The paired coin's call for a window: a fair, seeded up or down.

    Args:
        window_id: The window.
        seed: Experiment seed; the same (seed, window) always gives the same side.

    Returns:
        ``Direction.UP`` or ``Direction.DOWN``.
    """
    return Direction.UP if stable_seed("coin", seed, window_id) % 2 == 0 else Direction.DOWN


def mcnemar_flags(a: Sequence[bool], b: Sequence[bool]) -> float:
    """Exact two-sided McNemar test on two aligned lists of paired booleans.

    Args:
        a: Outcome under condition A, one entry per pair.
        b: Outcome under condition B, aligned with ``a``.

    Returns:
        The exact McNemar p-value on the discordant counts.
    """
    return mcnemar_exact(
        sum(x and not y for x, y in zip(a, b, strict=True)),
        sum(y and not x for x, y in zip(a, b, strict=True)),
    )
