"""End-to-end API fixtures: the offline app with a scripted fake model."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from ilqs.api.testing import offline_app
from ilqs.core.settings import Settings
from ilqs.llm.base import FakeProvider


@pytest.fixture
def make_client(settings: Settings) -> Iterator[Callable[..., TestClient]]:
    """``make_client(scripted_replies)``: an app whose chat model answers from the script."""
    opened: list[TestClient] = []

    def make(replies: list[str] | None = None) -> TestClient:
        provider = FakeProvider(scripted={"text": list(replies or [])})
        client = TestClient(offline_app(settings, chat_provider=provider))
        client.__enter__()
        opened.append(client)
        return client

    yield make
    for c in opened:
        c.__exit__(None, None, None)
