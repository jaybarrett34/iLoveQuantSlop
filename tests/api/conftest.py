"""An offline API client per test (fake provider, synthetic bars, sim broker)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from ilqs.api.testing import offline_app
from ilqs.core.settings import Settings


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(offline_app(settings)) as c:
        yield c


@pytest.fixture
def desk(client: TestClient):
    """The desk behind ``client``, for checking what reached the broker."""
    return client.app.state.ctx.desk
