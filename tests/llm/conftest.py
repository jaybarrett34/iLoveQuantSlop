"""Fixtures for tests/llm. Nothing here runs the real CLI or touches the network."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from llm_helpers import make_window

from ilqs.core.models import Bar, Window


@pytest.fixture
def window_from_bars(bars_factory: Callable[..., list[Bar]]) -> Callable[..., Window]:
    """``window_from_bars(seed_name, n)``: a synthetic window ending at its ``n``-th bar."""

    def make(
        seed_name: str = "llm", n: int = 90, features: dict[str, float] | None = None
    ) -> Window:
        bars = bars_factory(seed_name=seed_name, n=n)
        feats = features if features is not None else {"ema20": bars[-1].c - 3.0, "rsi14": 55.0}
        return make_window(bars, feats, window_id=f"{seed_name}-{n}")

    return make
