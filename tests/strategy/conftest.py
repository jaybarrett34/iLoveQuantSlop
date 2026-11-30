"""Fixtures for tests/strategy: multi-day 5-minute bars and spec builders."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from ilqs.core.models import Bar, EntryRule, ExitRule, StrategySpec
from ilqs.data.resample import resample

# Sunday 2025-03-09 17:00 CT (22:00 UTC): Globex open of Monday's trading day.
GLOBEX_OPEN = datetime(2025, 3, 9, 22, 0, tzinfo=UTC)


@pytest.fixture(scope="session")
def five_minute_bars(bars_factory: Callable[..., list[Bar]]) -> Callable[..., list[Bar]]:
    """``five_minute_bars(seed_name, days, drift)``: around-the-clock 5-minute bars."""
    cache: dict[tuple[str, int, float], list[Bar]] = {}

    def make(seed_name: str = "strategy", days: int = 4, drift: float = 0.0) -> list[Bar]:
        key = (seed_name, days, drift)
        if key not in cache:
            one = bars_factory(seed_name=seed_name, n=days * 1440, drift=drift, start=GLOBEX_OPEN)
            cache[key] = resample(one, 5)
        return cache[key]

    return make


@pytest.fixture
def make_spec() -> Callable[..., StrategySpec]:
    """``make_spec(when=..., **overrides)``: a minimal valid spec for engine tests."""

    def make(when: str = "close > prev(close)", **kw: Any) -> StrategySpec:
        entry = kw.pop("entry", EntryRule(when=when))
        exit_rule = kw.pop("exit", ExitRule(stop_atr_mult=1.5, target_r=2.0, flat_by_ct="14:45"))
        return StrategySpec(
            name=kw.pop("name", "test_spec"), description="test", entry=entry, exit=exit_rule, **kw
        )

    return make
