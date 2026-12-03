"""Shared fixtures.

Conventions (see docs/TESTING.md):
- Randomness comes from ``seeded``: a factory that builds a NumPy generator from a
  stable name, so every test names its seed and failures reproduce exactly.
- Expensive data is built lazily and cached per session (``bars_factory``), so a
  test only pays for what it asks for. Prefer one well-named fixture call over a
  ballooned ``parametrize`` grid.
- Nothing here touches the network. Real data is opt-in via ``needs_data``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

from ilqs.core.models import MNQ, Bar, StrategySpec
from ilqs.core.seeds import rng
from ilqs.core.settings import Settings
from ilqs.llm.base import FakeProvider

SESSION_START = datetime(2025, 3, 14, 13, 30, tzinfo=UTC)  # 08:30 CT


@lru_cache(maxsize=64)
def _bars(seed_name: str, n: int, drift: float, sd: float, start: datetime) -> tuple[Bar, ...]:
    g = rng("bars", seed_name)
    out: list[Bar] = []
    p = 20000.0
    for i in range(n):
        o = p
        c = MNQ.round_to_tick(o + drift + g.normal(0, sd))
        h = MNQ.round_to_tick(max(o, c) + abs(g.normal(0, sd * 0.6)))
        lo = MNQ.round_to_tick(min(o, c) - abs(g.normal(0, sd * 0.6)))
        out.append(Bar(ts=start + timedelta(minutes=i), o=o, h=h, l=lo, c=c, v=float(100 + i)))
        p = c
    return tuple(out)


@pytest.fixture(scope="session")
def bars_factory() -> Callable[..., list[Bar]]:
    """Lazily build synthetic 1-minute MNQ bars. Same arguments, same bars, built once."""

    def make(
        seed_name: str = "default",
        n: int = 390,
        drift: float = 0.0,
        sd: float = 2.5,
        start: datetime = SESSION_START,
    ) -> list[Bar]:
        return list(_bars(seed_name, n, drift, sd, start))

    return make


@pytest.fixture
def seeded() -> Callable[[str], np.random.Generator]:
    """``seeded("name")`` returns a generator whose stream depends only on the name."""
    return lambda name: rng("test", name)


class MemoryStrategies:
    """In-memory ``StrategyStore``: list, get and save over a dict. Records every save."""

    def __init__(self, specs: Sequence[StrategySpec] = ()) -> None:
        self.specs = {s.name: s for s in specs}
        self.saved: list[StrategySpec] = []

    def list(self) -> list[StrategySpec]:
        return list(self.specs.values())

    def get(self, name: str) -> StrategySpec:
        return self.specs[name]

    def save(self, spec: StrategySpec) -> str:
        self.saved.append(spec)
        self.specs[spec.name] = spec
        return f"memory://{spec.name}"


@pytest.fixture
def memory_strategies() -> Callable[..., MemoryStrategies]:
    """``memory_strategies(specs)``: an in-memory strategy store shared by tools and agents."""
    return MemoryStrategies


@pytest.fixture
def fake_provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings pointed at a throwaway tree so tests never write into the repo."""
    for d in ("cache", "artifacts", "results", "strategies", "labels", "logs"):
        (tmp_path / d).mkdir()
    # Gemini keys are cleared: otherwise the developer's .env or shell leaks in. Tests opt in.
    return Settings(
        data_dir=tmp_path / "data",
        cache_dir=tmp_path / "cache",
        artifacts_dir=tmp_path / "artifacts",
        results_dir=tmp_path / "results",
        strategies_dir=tmp_path / "strategies",
        labels_dir=tmp_path / "labels",
        log_dir=tmp_path / "logs",
        # Most tests pin the strict auto-approve policy; relaxed practice has its own tests.
        practice_relaxed_auto=False,
    ).model_copy(
        # A developer .env (keys, the execution switch) must not leak into tests.
        update={"gemini_api_key": None, "gemini_api_keys": None, "allow_execution": False}
    )


@pytest.fixture(scope="session")
def real_data_dir() -> Path:
    """The local data folder, or skip. Mark tests that use it with ``needs_data``."""
    d = Settings().data_dir
    if not (d / "data_upload" / "mnq_history_full.csv.gz").exists():
        pytest.skip("local Databento extract not present")
    return d
