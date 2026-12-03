"""A fake ProjectX gateway behind ``httpx.MockTransport``. Nothing here touches the network."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest

from ilqs.broker.projectx import ProjectXClient

Handler = Callable[[dict[str, Any]], tuple[int, Any] | None]


@dataclass
class FakeGateway:
    """Scriptable gateway state. ``calls`` records (path, body, auth header) per request."""

    accounts: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {
                "id": 11,
                "name": "PRAC-V2-1",
                "balance": 50_000.0,
                "canTrade": True,
                "simulated": True,
            },
            {"id": 22, "name": "LFA-123", "balance": 9_000.0, "canTrade": True, "simulated": False},
        ]
    )
    contracts: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"id": "CON.F.US.MNQ.H25", "activeContract": True},
        ]
    )
    orders: list[dict[str, Any]] = field(default_factory=list)
    positions: list[dict[str, Any]] = field(default_factory=list)
    bars: list[dict[str, Any]] = field(default_factory=list)
    trades: list[dict[str, Any]] = field(default_factory=list)
    calls: list[tuple[str, dict[str, Any], str | None]] = field(default_factory=list)
    overrides: dict[str, list[tuple[int, Any]]] = field(default_factory=dict)
    tokens_issued: int = 0
    next_order_id: int = 100

    def script(self, path: str, *responses: tuple[int, Any]) -> None:
        """Queue raw responses for ``path``; each request pops one before normal handling."""
        self.overrides.setdefault(path, []).extend(responses)

    def paths(self) -> list[str]:
        return [p for p, _, _ in self.calls]

    def _ok(self, **data: Any) -> tuple[int, Any]:
        return 200, {"success": True, "errorCode": 0, **data}

    def _route(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        if path == "/api/Auth/loginKey":
            self.tokens_issued += 1
            return self._ok(token=f"tok-{self.tokens_issued}")
        if path == "/api/Auth/validate":
            self.tokens_issued += 1
            return self._ok(newToken=f"tok-{self.tokens_issued}")
        if path == "/api/Account/search":
            return self._ok(accounts=self.accounts)
        if path == "/api/Contract/search":
            return self._ok(contracts=self.contracts)
        if path == "/api/History/retrieveBars":
            return self._ok(bars=self.bars)
        if path == "/api/Order/searchOpen":
            return self._ok(orders=self.orders)
        if path == "/api/Position/searchOpen":
            return self._ok(positions=self.positions)
        if path == "/api/Order/place":
            self.next_order_id += 1
            self.orders.append({"id": self.next_order_id, "customTag": body.get("customTag")})
            return self._ok(orderId=self.next_order_id)
        if path == "/api/Order/modify":
            for o in self.orders:
                if o["id"] == body["orderId"]:
                    o.update({k: body[k] for k in ("limitPrice", "stopPrice") if k in body})
                    return self._ok()
            return 200, {"success": False, "errorCode": 2, "errorMessage": "order not found"}
        if path == "/api/Trade/search":
            return self._ok(trades=self.trades)
        if path == "/api/Order/cancel":
            self.orders = [o for o in self.orders if o["id"] != body["orderId"]]
            return self._ok()
        if path == "/api/Position/closeContract":
            self.positions = []
            return self._ok()
        return 404, {"success": False}

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        self.calls.append((request.url.path, body, request.headers.get("Authorization")))
        queued = self.overrides.get(request.url.path)
        status, payload = queued.pop(0) if queued else self._route(request.url.path, body)
        headers = payload.pop("_headers", {}) if isinstance(payload, dict) else {}
        return httpx.Response(status, json=payload, headers=headers)


class FakeClock:
    """Monotonic seconds that only move when told to; async ``sleep`` advances them."""

    def __init__(self) -> None:
        self.t = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.t += s


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_client(gateway: FakeGateway, clock: FakeClock) -> Callable[..., ProjectXClient]:
    """``make_client(allow_execution=False, **kw)``: a client wired to the fake gateway."""

    def make(allow_execution: bool = False, **kw: Any) -> ProjectXClient:
        return ProjectXClient(
            "trader",
            "secret-key",
            transport=httpx.MockTransport(gateway.handler),
            clock=clock,
            sleep=clock.sleep,
            allow_execution=allow_execution,
            **kw,
        )

    return make
