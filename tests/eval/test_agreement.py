"""Judge versus human agreement from the label files, against scikit-learn."""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import cohen_kappa_score

from ilqs.eval.agreement import (
    DIMENSIONS,
    agreement,
    landis_koch,
    read_human_scores,
    read_judge_scores,
)

HEADER = ["review_id", "rater", *DIMENSIONS, "note", "saved_at"]


def _write(tmp: Path, human: np.ndarray, judge: np.ndarray) -> tuple[Path, Path]:
    hp, jp = tmp / "review_scores.csv", tmp / "judge.jsonl"
    with hp.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for i, row in enumerate(human):
            w.writerow([f"r{i:03d}", "osamah", *row.tolist(), "", "2026-11-30T00:00:00Z"])
    jp.write_text(
        "".join(
            json.dumps(
                {
                    "review_id": f"r{i:03d}",
                    "scores": dict(zip(DIMENSIONS, map(int, row), strict=True)),
                }
            )
            + "\n"
            for i, row in enumerate(judge)
        )
    )
    return hp, jp


def test_kappa_from_files_matches_sklearn(
    tmp_path: Path, seeded: Callable[[str], np.random.Generator]
) -> None:
    g = seeded("agreement")
    human = g.integers(1, 6, size=(20, 5))
    judge = np.clip(human + g.integers(-1, 2, size=(20, 5)), 1, 5)
    hp, jp = _write(tmp_path, human, judge)
    r = agreement(read_human_scores(hp), read_judge_scores(jp), n_boot=200)
    assert r.n == 20
    for k, d in enumerate(r.dimensions):
        ref = cohen_kappa_score(
            human[:, k], judge[:, k], weights="quadratic", labels=[1, 2, 3, 4, 5]
        )
        assert d.kappa == pytest.approx(ref, abs=1e-12)
        assert d.within_one.k == 20  # judge never differs by more than one point


def test_only_reviews_scored_by_both_count(tmp_path: Path) -> None:
    human = np.array([[3, 3, 3, 3, 3], [4, 4, 4, 4, 4], [2, 2, 2, 2, 2]])
    hp, jp = _write(tmp_path, human, human[:2])
    r = agreement(read_human_scores(hp), read_judge_scores(jp), n_boot=100)
    assert (r.n, r.n_human, r.n_judge) == (2, 3, 2)


def test_empty_human_file_is_not_measured(tmp_path: Path) -> None:
    hp, jp = _write(tmp_path, np.zeros((0, 5), dtype=int), np.zeros((0, 5), dtype=int))
    r = agreement(read_human_scores(hp), read_judge_scores(jp), n_boot=100)
    assert (r.n, r.mean_kappa) == (0, None)


def test_landis_koch_bands() -> None:
    assert [landis_koch(k) for k in (-0.1, 0.2, 0.21, 0.5, 0.7, 0.81)] == [
        "poor",
        "slight",
        "fair",
        "moderate",
        "substantial",
        "almost perfect",
    ]
