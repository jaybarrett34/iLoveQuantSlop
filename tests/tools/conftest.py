"""Fixtures for tests/tools. Fakes live in ``tools_fakes``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from tools_fakes import SPEC, SpyBroker

from ilqs.core.models import StrategySpec
from ilqs.tools.catalog import ToolDeps, build_registry
from ilqs.tools.registry import ToolRegistry


@pytest.fixture
def spec_dict() -> dict[str, Any]:
    return dict(SPEC)


@pytest.fixture
def spy_broker() -> SpyBroker:
    return SpyBroker()


@pytest.fixture
def store(memory_strategies: Callable[..., Any]) -> Any:
    """The shared in-memory strategy store holding the one seed spec."""
    return memory_strategies([StrategySpec.model_validate({**SPEC, "source": "seed"})])


@pytest.fixture
def registry_with() -> Callable[..., ToolRegistry]:
    """``registry_with(**deps)``: the real desk registry over the given fakes."""

    def make(**deps: Any) -> ToolRegistry:
        return build_registry(ToolDeps(**deps))

    return make
