"""IsotonicCalibrator and Stacker: hand-worked values, seeded properties, persistence."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.settings import Settings
from ilqs.llm.calibration import IsotonicCalibrator, Stacker, calibration_path

SEEDS = ("cal-a", "cal-b", "cal-c")
Gen = Callable[[str], np.random.Generator]


def test_isotonic_matches_hand_worked_pool_adjacent_violators() -> None:
    # PAV on y = [0, 1, 0, 1]: the violating pair (1, 0) pools to 0.5 -> [0, .5, .5, 1].
    cal = IsotonicCalibrator().fit([0.1, 0.2, 0.3, 0.4], [0, 1, 0, 1])
    assert cal.apply([0.1, 0.2, 0.3, 0.4]) == pytest.approx([0.0, 0.5, 0.5, 1.0])


def test_isotonic_clips_outside_the_fitted_range() -> None:
    cal = IsotonicCalibrator().fit([0.3, 0.4, 0.5, 0.6], [0, 0, 1, 1])
    assert cal.apply([0.0, 1.0]) == pytest.approx([0.0, 1.0])


def _overconfident(g: np.random.Generator, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Stated confidence in [0.5, 1]; true hit rate shrinks it 60% toward a coin flip."""
    conf = g.uniform(0.5, 1.0, n)
    true_p = 0.5 + 0.4 * (conf - 0.5)
    hits = (g.uniform(0, 1, n) < true_p).astype(float)
    return conf, hits


@pytest.mark.parametrize("seed", SEEDS)
def test_isotonic_moves_overconfident_scores_toward_true_rate(seeded: Gen, seed: str) -> None:
    conf, hits = _overconfident(seeded(seed), 4000)
    cal = IsotonicCalibrator().fit(conf.tolist(), hits.tolist())
    grid = np.linspace(0.5, 1.0, 51)
    out = cal.apply(grid)
    assert np.all(np.diff(out) >= 0)
    # Stated error on the grid averages 0.6 * 0.25 = 0.15; with n=4000 the fitted
    # curve's error is a few hundredths, so half the stated error is a safe bound.
    truth = 0.5 + 0.4 * (grid - 0.5)
    assert np.mean(np.abs(out - truth)) < 0.5 * np.mean(np.abs(grid - truth))


def test_isotonic_save_load_round_trip(settings: Settings, seeded: Gen) -> None:
    conf, hits = _overconfident(seeded("cal-save"), 500)
    cal = IsotonicCalibrator().fit(conf.tolist(), hits.tolist())
    path = cal.save(calibration_path(settings, "claude-dev"))
    assert path.is_relative_to(settings.cache_dir)
    loaded = IsotonicCalibrator()
    loaded.load(path)
    grid = np.linspace(0, 1, 37)
    assert loaded.apply(grid) == pytest.approx(cal.apply(grid))


def test_unfitted_calibrator_refuses_to_apply_or_save(tmp_path: Path) -> None:
    with pytest.raises(IlqsError) as info:
        IsotonicCalibrator().apply([0.5])
    assert info.value.code is ErrorCode.E_CONFIG
    with pytest.raises(IlqsError):
        IsotonicCalibrator().save(tmp_path / "x.json")


def test_loading_the_wrong_kind_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text(
        json.dumps({"kind": "stacker", "feature_names": [], "coef": [1, 1], "intercept": 0})
    )
    with pytest.raises(IlqsError):
        IsotonicCalibrator().load(path)


def _calls(
    g: np.random.Generator, n: int, llm_skill: float, feature_skill: float
) -> dict[str, list]:
    """Synthetic calls: outcome depends on the LLM's direction and/or a feature ``ret``."""
    direction = g.choice(["up", "down"], n)
    sign = np.where(direction == "up", 1.0, -1.0)
    conf = g.uniform(0.5, 0.9, n)
    ret = g.normal(0, 1, n)
    logit = llm_skill * sign + feature_skill * ret
    up = (g.uniform(0, 1, n) < 1 / (1 + np.exp(-logit))).astype(int)
    return {
        "directions": direction.tolist(),
        "confidence": conf.tolist(),
        "features": [{"ret": float(r)} for r in ret],
        "went_up": up.tolist(),
    }


@pytest.mark.parametrize("seed", SEEDS)
def test_stacker_learns_to_follow_a_skilled_llm(seeded: Gen, seed: str) -> None:
    d = _calls(seeded(seed), 3000, llm_skill=1.0, feature_skill=0.0)
    st = Stacker(["ret"]).fit(**d)
    up = st.predict_up(["up", "down"], [0.7, 0.7], [{"ret": 0.0}, {"ret": 0.0}])
    # True P(up | up call) = sigmoid(1) = 0.731. About 1500 calls per direction, so the
    # binomial SE of each fitted rate is sqrt(0.73 * 0.27 / 1500) = 0.0115; 0.06 is about 5 SE,
    # which leaves room for the extra fitted weights (confidence, ret) on three named seeds.
    assert up[0] == pytest.approx(0.73, abs=0.06)
    assert up[1] == pytest.approx(0.27, abs=0.06)


@pytest.mark.parametrize("seed", SEEDS)
def test_stacker_gives_no_weight_to_an_unskilled_llm(seeded: Gen, seed: str) -> None:
    d = _calls(seeded(seed), 3000, llm_skill=0.0, feature_skill=1.5)
    st = Stacker(["ret"]).fit(**d)
    assert st.coef is not None
    # Standard error of the sign weight at n=3000 is about 0.05; 0.25 is five SEs.
    assert abs(st.coef[0]) < 0.25
    assert st.coef[2] > 1.0


def test_stacker_needs_both_outcomes() -> None:
    with pytest.raises(IlqsError) as info:
        Stacker().fit(["up", "down"], [0.6, 0.7], [{}, {}], [1, 1])
    assert info.value.code is ErrorCode.E_DATA_INVALID


def test_stacker_save_load_round_trip(settings: Settings, seeded: Gen) -> None:
    d = _calls(seeded("stack-save"), 400, llm_skill=0.5, feature_skill=0.5)
    st = Stacker(["ret"]).fit(**d)
    path = st.save(calibration_path(settings, "stacker-claude"))
    loaded = Stacker()
    loaded.load(path)
    assert loaded.feature_names == ("ret",)
    probe = (["up", "flat"], [0.8, 0.55], [{"ret": 0.3}, {}])
    assert loaded.predict_up(*probe) == pytest.approx(st.predict_up(*probe))
