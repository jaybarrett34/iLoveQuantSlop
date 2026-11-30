"""Operational statistics of a run's calls: failures, cache share, latency, tokens.

Report:
    Operational evidence (M6). Feeds ``metrics.json``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np

from ilqs.core.models import LLMStatus
from ilqs.eval.estimates import (
    Estimate,
    Proportion,
    pct,
    pct_ci,
)
from ilqs.eval.records import CallRecord

# ── call statistics ──────────────────────────────────────────────────────────


class CallStats(Estimate):
    """Operational statistics of the calls: failures, cache, latency, tokens."""

    n: int
    by_status: dict[str, int]
    by_arm: dict[str, int]
    failure_rate: Proportion
    parse_error_rate: Proportion
    cached_share: float | None
    latency_ms_p50: float | None
    latency_ms_p95: float | None
    tokens_in: int
    tokens_out: int
    interpretation: str


def call_stats(records: Sequence[CallRecord]) -> CallStats:
    """Count failures and summarise latency and token use.

    Args:
        records: Every record of a run.

    Returns:
        The summary. Latency percentiles are over uncached calls only.

    Report:
        Operational evidence (M6): how often the model failed to return valid
        JSON, how long calls took, and how many tokens the experiment used.
    """
    n = len(records)
    status = Counter(str(r.status) for r in records)
    lat = [r.latency_ms for r in records if not r.cached]
    q = np.quantile(lat, [0.5, 0.95]).tolist() if lat else [None, None]
    fails = Proportion.of_flags([not r.ok for r in records])
    parse = Proportion.of_flags([r.status is LLMStatus.PARSE_ERROR for r in records])
    text = "No calls were made."
    if n:
        text = (
            f"{n} calls were made; {pct_ci(fails)} failed, and {pct(parse.estimate)} of all "
            "calls returned a reply that did not match the schema."
        )
    return CallStats(
        n=n,
        by_status=dict(status),
        by_arm=dict(Counter(r.arm for r in records)),
        failure_rate=fails,
        parse_error_rate=parse,
        cached_share=sum(r.cached for r in records) / n if n else None,
        latency_ms_p50=q[0],
        latency_ms_p95=q[1],
        tokens_in=sum(r.tokens_in for r in records),
        tokens_out=sum(r.tokens_out for r in records),
        interpretation=text,
    )
