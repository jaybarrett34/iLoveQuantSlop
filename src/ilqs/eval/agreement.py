"""Judge-versus-human agreement on trade-review scores.

Inputs: the human rater's ``labels/review_scores.csv`` (one row per review:
``trade_id`` plus the five ``ReviewScores`` dimensions, other columns ignored)
and the LLM judge's scores as JSON lines (``{"trade_id": ..., "scores": {...}}``
or the five dimensions at the top level). Both use the same rubric
(``src/ilqs/labels/rubric.md``).

Report:
    LLM-as-judge validation (M5). Before a judge's scores are trusted they are
    compared with a human's on the same reviews: quadratic-weighted Cohen's
    kappa per dimension (near misses get partial credit), exact agreement and
    agreement within one point. Bands follow Landis and Koch (1977). Feeds
    ``results/agreement.json``.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ilqs.core.models import ReviewScores
from ilqs.core.seeds import stable_seed
from ilqs.eval.estimates import Estimate, EvalResult, Proportion, pct
from ilqs.eval.stats import bootstrap_indices_ci, cohen_kappa_weighted

DIMENSIONS: tuple[str, ...] = tuple(ReviewScores.model_fields)
_ID_KEYS = ("trade_id", "review_id", "id")


def _row_id(row: Mapping[str, Any]) -> str:
    for k in _ID_KEYS:
        if row.get(k) not in (None, ""):
            return str(row[k])
    raise ValueError(f"row has none of the id columns {_ID_KEYS}: {dict(row)}")


def _scores(row: Mapping[str, Any]) -> ReviewScores:
    body = row.get("scores", row)
    if isinstance(body, str):
        body = json.loads(body)
    return ReviewScores.model_validate({d: int(float(body[d])) for d in DIMENSIONS})


def read_human_scores(path: Path) -> dict[str, ReviewScores]:
    """Read the human score CSV; the first row per id wins.

    Args:
        path: ``labels/review_scores.csv``.

    Returns:
        Scores by trade id.
    """
    out: dict[str, ReviewScores] = {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            out.setdefault(_row_id(row), _scores(row))
    return out


def read_judge_scores(path: Path) -> dict[str, ReviewScores]:
    """Read judge scores from JSON lines; the first row per id wins.

    Args:
        path: A JSONL file of judge outputs.

    Returns:
        Scores by trade id.
    """
    out: dict[str, ReviewScores] = {}
    with path.open() as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                out.setdefault(_row_id(row), _scores(row))
    return out


class DimensionAgreement(Estimate):
    """Agreement on one rubric dimension."""

    dimension: str
    n: int
    kappa: float | None
    kappa_ci: tuple[float | None, float | None]
    exact: Proportion
    within_one: Proportion
    mean_human: float | None
    mean_judge: float | None


class AgreementResult(EvalResult):
    """Per-dimension agreement between the human rater and the judge."""

    n_human: int
    n_judge: int
    dimensions: list[DimensionAgreement]
    mean_kappa: float | None


def landis_koch(kappa: float) -> str:
    """Landis and Koch (1977) label for a kappa value."""
    for bound, name in (
        (0.0, "poor"),
        (0.2, "slight"),
        (0.4, "fair"),
        (0.6, "moderate"),
        (0.8, "substantial"),
    ):
        if kappa <= bound:
            return name
    return "almost perfect"


def _finite(x: float) -> float | None:
    return x if math.isfinite(x) else None


def agreement(
    human: Mapping[str, ReviewScores],
    judge: Mapping[str, ReviewScores],
    *,
    seed: int = 7,
    n_boot: int = 2000,
    alpha: float = 0.05,
) -> AgreementResult:
    """Weighted kappa, exact and within-one agreement per dimension.

    Args:
        human: Human scores by trade id.
        judge: Judge scores by trade id.
        seed: Bootstrap seed for the kappa intervals.
        n_boot: Bootstrap replicates.
        alpha: Two-sided error rate.

    Returns:
        The result; descriptive, so ``p_value`` is None.
    """
    ids = sorted(set(human) & set(judge))
    dims: list[DimensionAgreement] = []
    for d in DIMENSIONS:
        h = [int(getattr(human[i], d)) for i in ids]
        j = [int(getattr(judge[i], d)) for i in ids]
        kappa = _finite(cohen_kappa_weighted(h, j)) if ids else None
        lo, hi = bootstrap_indices_ci(
            len(ids),
            lambda idx, h=h, j=j: cohen_kappa_weighted([h[k] for k in idx], [j[k] for k in idx]),
            seed=stable_seed("kappa", seed, d),
            n_boot=n_boot,
            alpha=alpha,
        )
        dims.append(
            DimensionAgreement(
                dimension=d,
                n=len(ids),
                kappa=kappa,
                kappa_ci=(_finite(lo), _finite(hi)),
                exact=Proportion.of_flags([a == b for a, b in zip(h, j, strict=True)], alpha),
                within_one=Proportion.of_flags(
                    [abs(a - b) <= 1 for a, b in zip(h, j, strict=True)], alpha
                ),
                mean_human=statistics.fmean(h) if h else None,
                mean_judge=statistics.fmean(j) if j else None,
            )
        )
    kappas = [x.kappa for x in dims if x.kappa is not None]
    mean_k = statistics.fmean(kappas) if kappas else None
    if not ids:
        text = (
            "No review was scored by both the human and the judge, so agreement was not measured."
        )
    else:
        overall = next(x for x in dims if x.dimension == "overall")
        text = (
            f"On {len(ids)} reviews scored by both, the judge's agreement with the human was "
            + (
                f"{landis_koch(mean_k)} (mean weighted kappa {mean_k:.2f})"
                if mean_k is not None
                else "undefined (no variation in scores)"
            )
            + f", and the two gave the identical overall score {pct(overall.exact.estimate)} "
            "of the time."
        )
    return AgreementResult(
        test="judge_agreement",
        null_hypothesis="Descriptive; no test.",
        n=len(ids),
        p_value=None,
        interpretation=text,
        n_human=len(human),
        n_judge=len(judge),
        dimensions=dims,
        mean_kappa=mean_k,
    )
