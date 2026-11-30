"""Small protocols for the API's dependencies that ``ilqs.core.interfaces`` does not cover.

The real implementations live in other packages (agents, strategy). The API
depends only on these shapes, so each can be swapped for the stand-ins in
``ilqs.api.fallbacks`` without touching a route.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ilqs.core.models import StrategySpec


@runtime_checkable
class Assistant(Protocol):
    """One chat turn in, ``{messages, tool_calls, ui_actions}`` out (a dict or a model)."""

    def turn(self, text: str, history: list[dict[str, str]]) -> Any: ...


@runtime_checkable
class StrategyStore(Protocol):
    """Strategy specs saved as ``strategies/<name>.yml``."""

    def list(self) -> list[StrategySpec]: ...

    def get(self, name: str) -> StrategySpec: ...

    def save(self, spec: StrategySpec) -> object:
        """Write the spec; return where it went."""
        ...


@runtime_checkable
class ResultsStore(Protocol):
    """Curated evaluation results, ``results/<name>.json``."""

    def names(self) -> list[str]: ...

    def get(self, name: str) -> dict[str, Any]: ...
