"""Headline test 1: does the call beat a paired coin after costs?

Report:
    Net skill (trade-tape research note 107, "Scoring the read against a coin").
    Hit rate with a Wilson interval, one-sided exact binomial test against 50%,
    and P&L after 2.77 ticks of round-turn cost against a coin on the same
    windows. Feeds ``artifacts/<run_id>/net_skill.json`` and the net-skill panel.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ilqs.core.models import MNQ, Direction, InstrumentSpec, WindowLabel
from ilqs.core.seeds import stable_seed
from ilqs.eval.estimates import (
    EvalResult,
    MeanEstimate,
    Proportion,
    num,
    pct,
    pct_ci,
    pval,
    verdict,
)
from ilqs.eval.experiments.common import coin_direction, one_per_window
from ilqs.eval.records import CallRecord, is_hit, pnl_ticks
from ilqs.eval.stats import (
    binomial_test,
)

# ── net skill ────────────────────────────────────────────────────────────────


class NetSkillResult(EvalResult):
    """Hit rate and P&L after cost of directional calls, against a paired coin."""

    n_calls: int
    n_ok: int
    flat_rate: Proportion
    hit_rate: Proportion
    coin_hit_rate: Proportion
    always_up_hit_rate: Proportion
    pnl_ticks: MeanEstimate
    coin_pnl_ticks: MeanEstimate
    pnl_minus_coin_ticks: MeanEstimate
    mean_pnl_usd: float | None
    cost_ticks: float
    coin_seed: int


def net_skill(
    records: Sequence[CallRecord],
    labels: Mapping[str, WindowLabel],
    *,
    seed: int,
    alpha: float = 0.05,
    n_boot: int = 2000,
    spec: InstrumentSpec = MNQ,
) -> NetSkillResult:
    """Net-skill test: directional hit rate and P&L after cost versus a paired coin.

    A call hits when the realized close-to-close move over the label horizon has
    the called sign. Flat calls are abstentions: counted in ``flat_rate``, not
    traded, not scored. The coin calls the same windows the model traded.

    Args:
        records: One market call per window (primary strategy and framing).
        labels: Labels by window id.
        seed: Seed for the coin and the bootstrap.
        alpha: Significance level for the wording.
        n_boot: Bootstrap replicates for the P&L intervals.
        spec: Instrument (cost 2.77 ticks per round turn for MNQ).

    Returns:
        The result; ``p_value`` is the one-sided exact binomial test of the hit
        rate against 0.5.

    Report:
        Headline test 1. A read is interesting only if its interval clears the
        coin's; the pre-registered expectation (trade-tape note 107) is that it
        does not.
    """
    per_window = one_per_window(records)
    ok = [r for r in per_window.values() if r.ok]
    traded = [r for r in ok if r.is_directional and r.window_id in labels]
    moves = [labels[r.window_id].move_points for r in traded]
    hits = [is_hit(r.direction, m) for r, m in zip(traded, moves, strict=True)]
    coins = [coin_direction(r.window_id, seed) for r in traded]
    coin_hits = [is_hit(c, m) for c, m in zip(coins, moves, strict=True)]
    up_hits = [m > 0 for m in moves]
    pnl = [pnl_ticks(r.direction, m, spec) for r, m in zip(traded, moves, strict=True)]
    coin_pnl = [pnl_ticks(c, m, spec) for c, m in zip(coins, moves, strict=True)]
    diff = [a - b for a, b in zip(pnl, coin_pnl, strict=True)]
    hit = Proportion.of_flags(hits, alpha)
    p = binomial_test(hit.k, hit.n, 0.5) if hit.n else None
    pnl_est = MeanEstimate.of(pnl, seed=stable_seed("pnl", seed), n_boot=n_boot, alpha=alpha)
    coin_hit = Proportion.of_flags(coin_hits, alpha)
    if hit.n == 0:
        text = "No directional calls with labels were available, so net skill was not measured."
    else:
        text = (
            f"On {hit.n} directional calls the model was right {pct_ci(hit)}, against "
            f"{pct(coin_hit.estimate)} for a paired coin on the same windows, which is "
            + verdict(p, alpha, "better than a coin", "not better than a coin")
            + f" ({pval(p)}, one-sided); after {spec.cost_ticks_round_turn} ticks of cost "
            f"the average call made {num(pnl_est.mean)} ticks."
        )
    return NetSkillResult(
        test="net_skill",
        null_hypothesis="The directional hit rate is at most 50% (a coin).",
        n=hit.n,
        p_value=p,
        interpretation=text,
        n_calls=len(per_window),
        n_ok=len(ok),
        flat_rate=Proportion.of_flags([r.direction is Direction.FLAT for r in ok], alpha),
        hit_rate=hit,
        coin_hit_rate=coin_hit,
        always_up_hit_rate=Proportion.of_flags(up_hits, alpha),
        pnl_ticks=pnl_est,
        coin_pnl_ticks=MeanEstimate.of(
            coin_pnl, seed=stable_seed("coin_pnl", seed), n_boot=n_boot, alpha=alpha
        ),
        pnl_minus_coin_ticks=MeanEstimate.of(
            diff, seed=stable_seed("diff", seed), n_boot=n_boot, alpha=alpha
        ),
        mean_pnl_usd=None if pnl_est.mean is None else pnl_est.mean * spec.tick_value,
        cost_ticks=spec.cost_ticks_round_turn,
        coin_seed=seed,
    )
