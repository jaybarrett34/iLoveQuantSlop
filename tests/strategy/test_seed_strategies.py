"""The five seed YAMLs in strategies/ load, validate and run on synthetic bars."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ilqs.core.models import Bar, Side, StrategySpec
from ilqs.core.settings import REPO_ROOT
from ilqs.strategy.engine import SignalEngine
from ilqs.strategy.io import list_strategies

SEEDS = {"trend_pullback", "vwap_trend", "noise_band", "orb", "prior_day"}


@pytest.fixture(scope="module")
def seeds() -> dict[str, StrategySpec]:
    return {s.name: s for s in list_strategies(REPO_ROOT / "strategies")}


def test_all_five_seeds_load_with_descriptions_and_conditions(
    seeds: dict[str, StrategySpec],
) -> None:
    assert set(seeds) >= SEEDS
    for name in SEEDS:
        spec = seeds[name]
        assert spec.source == "seed"
        assert len(spec.description) > 40
        assert spec.conditions.notes


def test_every_seed_runs_and_emits_valid_brackets(
    seeds: dict[str, StrategySpec], five_minute_bars: Callable[..., list[Bar]]
) -> None:
    # 25 days so the daily SMA20 filter and EMA100 have warmed up; drift so trends exist.
    bars = five_minute_bars(seed_name="seeds", days=25, drift=0.05)
    for name in sorted(SEEDS):
        sigs = SignalEngine(seeds[name]).signals(bars)
        assert sigs, f"{name} never fires on 25 drifting synthetic days"
        for s in sigs:
            assert 0 <= s.index < len(bars)
            if s.side is Side.BUY:
                assert s.stop_price < s.limit_price < s.target_price, name
            else:
                assert s.target_price < s.limit_price < s.stop_price, name
