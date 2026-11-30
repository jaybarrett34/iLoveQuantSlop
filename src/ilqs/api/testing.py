"""An offline app for tests: fake provider, synthetic bars, sim broker, no pacing.

Used by ``tests/api`` and ``tests/integration`` so both build the app the same way.
"""

from __future__ import annotations

import shutil
from typing import Any

from fastapi import FastAPI

from ilqs.api.app import create_app
from ilqs.api.services import build_services
from ilqs.core.settings import REPO_ROOT, Settings
from ilqs.llm.base import LLMProvider


def offline_app(
    settings: Settings,
    chat_provider: LLMProvider | None = None,
    seed_strategies: bool = True,
    **overrides: Any,
) -> FastAPI:
    """Build the API exactly as ``ILQS_PROVIDER=fake`` does, with backtests unpaced.

    Args:
        settings: Settings pointed at a throwaway tree.
        chat_provider: Provider for chat turns (a scripted ``FakeProvider`` in tests).
        seed_strategies: Copy the repo's seed strategy YAMLs into ``strategies_dir``.
        **overrides: ``Services`` fields to replace.

    Returns:
        The app; wrap it in ``fastapi.testclient.TestClient``.
    """
    if seed_strategies:
        settings.strategies_dir.mkdir(parents=True, exist_ok=True)
        for path in (REPO_ROOT / "strategies").glob("*.yml"):
            shutil.copy(path, settings.strategies_dir / path.name)
    services = build_services(
        settings, env={"ILQS_PROVIDER": "fake"}, **{"pace_seconds": 0.0, **overrides}
    )
    return create_app(services=services, chat_provider=chat_provider)
