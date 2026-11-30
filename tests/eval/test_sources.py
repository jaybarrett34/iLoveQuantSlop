"""Window sources: the stratified sample and the extra post-cutoff draw."""

from __future__ import annotations

import datetime as dt

from ilqs.eval.config import SampleSpec
from ilqs.eval.sources import SyntheticBars, WindowSource

SPEC = SampleSpec(
    source="synthetic",
    n_windows=12,
    start=dt.date(2025, 11, 3),
    end=dt.date(2026, 6, 30),
    n_post_cutoff=5,
    post_cutoff_start=dt.date(2026, 7, 1),
    post_cutoff_end=dt.date(2026, 10, 9),
    synthetic_days=24,
)
CLOSE_JUNE_30 = dt.datetime(2026, 6, 30, 20, 0, tzinfo=dt.UTC)  # 15:00 CT


def test_post_cutoff_draw_adds_exactly_its_windows_after_the_cutoff() -> None:
    pairs = WindowSource(SyntheticBars(7)).pairs(SPEC, seed=7)
    post = [w for w, _ in pairs if w.end >= CLOSE_JUNE_30]
    assert len(post) == 5
    assert len(pairs) == 17


def test_windows_never_hold_bars_after_their_end() -> None:
    for w, lab in WindowSource(SyntheticBars(7)).pairs(SPEC, seed=7):
        assert w.bars[-1].ts == w.end
        assert lab.window_id == w.window_id


def test_same_seed_same_windows_other_seed_different() -> None:
    def ids(seed: int) -> list[str]:
        return [w.window_id for w, _ in WindowSource(SyntheticBars(seed)).pairs(SPEC, seed=seed)]

    assert ids(7) == ids(7)
    assert ids(7) != ids(8)
