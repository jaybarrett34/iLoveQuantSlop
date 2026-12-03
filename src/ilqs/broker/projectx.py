"""REST client for the ProjectX gateway behind TopstepX.

Ported from trade-tape's ``broker.ProjectXClient`` and ``transport`` (MIT, same
author). Async ``httpx`` with an injectable transport, so tests drive it with
``httpx.MockTransport`` and nothing touches the network. ``ProjectXBroker``
wraps it for the synchronous ``BrokerClient`` protocol.

Endpoint map (``https://api.topstepx.com``):

    POST /api/Auth/loginKey          {userName, apiKey} -> {token}
    POST /api/Auth/validate          -> {newToken}
    POST /api/Account/search         {onlyActiveAccounts}
    POST /api/Contract/search        {searchText, live}
    POST /api/History/retrieveBars   {contractId, live, startTime, endTime, unit, unitNumber,
                                      limit, includePartialBar}
    POST /api/Order/place            {accountId, contractId, type, side, size, limitPrice,
                                      stopLossBracket, takeProfitBracket, customTag}
    POST /api/Order/cancel           {accountId, orderId}
    POST /api/Order/modify           {accountId, orderId, limitPrice | stopPrice}
    POST /api/Order/searchOpen       {accountId}
    POST /api/Position/searchOpen    {accountId}
    POST /api/Position/closeContract {accountId, contractId}
    POST /api/Trade/search           {accountId, startTimestamp, endTimestamp}

Topstep rules this client respects: automation is allowed in Practice, Combine
and XFA accounts and never in a Live Funded Account (see ``account_guard``);
no high-frequency use (client-side rate limits below the documented caps); and
requests originate from the user's own machine (no hosted deployment).

Report:
    The live side of the desk. Orders are limit entries with a native bracket
    attached, so the broker holds the stop even if this process dies. Order
    methods are disabled unless ``TSX_ALLOW_EXECUTION=1``.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, ClassVar

import httpx

from ilqs.broker.rate_limit import SlidingWindowLimiter
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import MNQ, Bar, BracketOrder, InstrumentSpec, OrderType, Side

log = get_logger("broker.projectx")

JsonDict = dict[str, Any]


def iso_z(dt: datetime) -> str:
    """UTC ISO-8601 with a ``Z`` suffix; the gateway rejects ``+00:00``."""
    aware = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return aware.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(value: object) -> datetime:
    """Parse a gateway timestamp into aware UTC."""
    d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)


def to_bar(row: JsonDict) -> Bar:
    """Convert one ``retrieveBars`` row ``{t, o, h, l, c, v}`` into a ``Bar``."""
    return Bar(
        ts=parse_ts(row["t"]),
        o=float(row["o"]),
        h=float(row["h"]),
        l=float(row["l"]),
        c=float(row["c"]),
        v=float(row.get("v", 0.0)),
    )


#: ``/api/Auth/loginKey`` errorCode values (gateway docs, "Authenticate with API key").
#: Gateway messages that need a setting changed in TopstepX, with what to do.
GATEWAY_HINTS = {
    "Auto OCO": (
        "TopstepX is on Position Brackets. In TopstepX open Settings > Risk Settings and "
        "click Switch to Auto OCO Brackets (per account), then approve again."
    ),
}


def gateway_hint(message: str) -> str:
    """The gateway's message, plus the fix when it is a known account-setting problem."""
    for needle, hint in GATEWAY_HINTS.items():
        if needle.lower() in message.lower():
            return f"{message} {hint}"
    return message


LOGIN_ERRORS = {
    3: "InvalidCredentials: login and API key don't match an active key "
    "(try the email on your Topstep profile as the user name; check the key wasn't revoked)",
    7: "AgreementsNotSigned: accept the pending agreements in TopstepX",
    9: "ApiSubscriptionNotFound: no active ProjectX API Access subscription linked to this user",
    10: "ApiKeyAuthenticationDisabled: the firm has turned off API key login",
}


class ProjectXClient:
    """ProjectX REST calls with login, token refresh, rate limits and error mapping.

    Args:
        username: TopstepX username.
        api_key: ProjectX API key. Never logged.
        base_url: Gateway root.
        transport: ``httpx`` async transport; pass ``httpx.MockTransport`` in tests.
        clock: Monotonic seconds, for the limiter and token age.
        sleep: Async sleep, used for limiter waits and 429 back-off.
        allow_execution: The ``TSX_ALLOW_EXECUTION`` switch; order methods
            raise ``E_EXECUTION_DISABLED`` without it.
        max_wait: Longest limiter wait to sit through before failing.
        max_retries: Retries after a 429.
        timeout: Per-request timeout in seconds.
    """

    BASE = "https://api.topstepx.com"
    TOKEN_REFRESH_AFTER_S = 23 * 3600.0  # tokens last about 24h
    LIMITS: ClassVar[dict[str, tuple[int, float]]] = {
        "/api/History/retrieveBars": (50, 30.0),
        "*": (200, 60.0),
    }
    ORDER_TYPE: ClassVar[dict[OrderType, int]] = {
        OrderType.LIMIT: 1,
        OrderType.MARKET: 2,
        OrderType.STOP: 4,
    }
    SIDE: ClassVar[dict[Side, int]] = {Side.BUY: 0, Side.SELL: 1}
    MAX_BARS = 20_000

    def __init__(
        self,
        username: str,
        api_key: str,
        *,
        base_url: str = BASE,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        allow_execution: bool = False,
        max_wait: float = 5.0,
        max_retries: int = 3,
        timeout: float = 30.0,
    ) -> None:
        self.username = username
        self._api_key = api_key
        self.allow_execution = allow_execution
        self.clock = clock
        self.sleep = sleep
        self.max_wait = max_wait
        self.max_retries = max_retries
        self.limiter = SlidingWindowLimiter(self.LIMITS, clock)
        self.http = httpx.AsyncClient(base_url=base_url, transport=transport, timeout=timeout)
        self.token: str | None = None
        self._token_at = 0.0

    # ── plumbing ────────────────────────────────────────────────────────────

    async def _throttle(self, path: str) -> None:
        wait = self.limiter.wait_time(path)
        if wait > self.max_wait:
            raise IlqsError(ErrorCode.E_BROKER_REJECT, "client rate limit", path=path, wait_s=wait)
        if wait > 0:
            await self.sleep(wait)
        self.limiter.record(path)

    async def _send(self, path: str, payload: JsonDict) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            return await self.http.post(path, json=payload, headers=headers)
        except httpx.TransportError as e:
            log_error(
                log, ErrorCode.E_BROKER_DISCONNECTED, "transport error", path=path, exc=str(e)
            )
            raise IlqsError(ErrorCode.E_BROKER_DISCONNECTED, "network error", path=path) from e

    @staticmethod
    def _retry_after(resp: httpx.Response, attempt: int) -> float:
        try:
            return float(resp.headers.get("Retry-After", ""))
        except ValueError:
            return float(2**attempt)

    async def _post(
        self, path: str, payload: JsonDict | None = None, auth: bool = True
    ) -> JsonDict:
        """POST with throttling, one re-login on 401, and back-off on 429."""
        body = payload or {}
        if auth:
            await self.ensure_token()
        relogged = False
        attempt = 0
        while True:
            await self._throttle(path)
            resp = await self._send(path, body)
            if resp.status_code == 401 and auth and not relogged:
                relogged = True
                await self.login()
                continue
            if resp.status_code == 429 and attempt < self.max_retries:
                await self.sleep(self._retry_after(resp, attempt))
                attempt += 1
                continue
            return self._unwrap(path, resp)

    @staticmethod
    def _unwrap(path: str, resp: httpx.Response) -> JsonDict:
        if resp.status_code == 401:
            raise IlqsError(
                ErrorCode.E_BROKER_DISCONNECTED, "unauthorized after re-login", path=path
            )
        if resp.status_code == 429:
            raise IlqsError(ErrorCode.E_BROKER_REJECT, "rate limited by gateway", path=path)
        if resp.status_code >= 400:
            raise IlqsError(
                ErrorCode.E_BROKER_REJECT,
                f"HTTP {resp.status_code}",
                path=path,
                body=resp.text[:300],
            )
        try:
            data = resp.json()
        except ValueError as e:
            raise IlqsError(ErrorCode.E_BROKER_REJECT, "non-JSON response", path=path) from e
        if isinstance(data, dict) and data.get("success") is False:
            code = data.get("errorCode")
            ecode = (
                ErrorCode.E_CONFIG if path.startswith("/api/Auth/") else ErrorCode.E_BROKER_REJECT
            )
            why = data.get("errorMessage") or (
                LOGIN_ERRORS.get(code, f"login failed (errorCode {code})")
                if path.startswith("/api/Auth/")
                else f"request failed (errorCode {code})"
            )
            raise IlqsError(ecode, gateway_hint(str(why)), path=path, api_code=code)
        return data if isinstance(data, dict) else {"data": data}

    def _require_execution(self) -> None:
        if not self.allow_execution:
            raise IlqsError(
                ErrorCode.E_EXECUTION_DISABLED, "order methods need TSX_ALLOW_EXECUTION=1"
            )

    # ── auth ────────────────────────────────────────────────────────────────

    async def login(self) -> str:
        """Log in with the API key and keep the token.

        Returns:
            The session token.

        Raises:
            IlqsError: ``E_CONFIG`` for bad credentials.
        """
        self.token = None
        data = await self._post(
            "/api/Auth/loginKey", {"userName": self.username, "apiKey": self._api_key}, auth=False
        )
        token = data.get("token")
        if not token:
            raise IlqsError(ErrorCode.E_CONFIG, "login returned no token")
        self.token, self._token_at = str(token), self.clock()
        return self.token

    async def validate(self) -> str:
        """Refresh the token through ``Auth/validate``; falls back to a fresh login."""
        try:
            data = await self._post("/api/Auth/validate", {}, auth=False)
        except IlqsError:
            return await self.login()
        fresh = data.get("newToken") or data.get("token")
        if not fresh:
            return await self.login()
        self.token, self._token_at = str(fresh), self.clock()
        return self.token

    async def ensure_token(self) -> None:
        """Log in when there is no token; refresh it when it is near the 24h expiry."""
        if self.token is None:
            await self.login()
        elif self.clock() - self._token_at >= self.TOKEN_REFRESH_AFTER_S:
            await self.validate()

    # ── read ────────────────────────────────────────────────────────────────

    async def accounts(self, only_active: bool = True) -> list[JsonDict]:
        """Accounts on the profile: id, name, balance, canTrade, simulated."""
        data = await self._post("/api/Account/search", {"onlyActiveAccounts": only_active})
        return list(data.get("accounts", []))

    async def search_contracts(self, text: str, live: bool = False) -> list[JsonDict]:
        """Contracts matching ``text``, for example ``CON.F.US.MNQ.Z26``."""
        data = await self._post("/api/Contract/search", {"searchText": text, "live": live})
        return list(data.get("contracts", []))

    async def retrieve_bars(
        self,
        contract_id: str,
        start: datetime,
        end: datetime,
        *,
        unit: int = 2,
        unit_number: int = 1,
        limit: int = MAX_BARS,
        live: bool = False,
        include_partial: bool = False,
    ) -> list[Bar]:
        """Bars in ``[start, end]``, oldest first. ``unit=2`` is minutes.

        Rows that fail OHLC validation are logged and dropped, never repaired.
        """
        payload = {
            "contractId": contract_id,
            "live": live,
            "startTime": iso_z(start),
            "endTime": iso_z(end),
            "unit": unit,
            "unitNumber": unit_number,
            "limit": min(limit, self.MAX_BARS),
            "includePartialBar": include_partial,
        }
        out: list[Bar] = []
        data = await self._post("/api/History/retrieveBars", payload)
        for row in data.get("bars", []):
            try:
                out.append(to_bar(row))
            except (KeyError, ValueError) as e:
                log_error(log, ErrorCode.E_DATA_INVALID, "bad bar", row=row, exc=str(e))
        return sorted(out, key=lambda b: b.ts)

    async def open_positions(self, account_id: str) -> list[JsonDict]:
        """Open positions: contractId, size, averagePrice, type (1 long, 2 short)."""
        data = await self._post("/api/Position/searchOpen", {"accountId": int(account_id)})
        return list(data.get("positions", []))

    async def open_orders(self, account_id: str) -> list[JsonDict]:
        """Working orders, including bracket legs."""
        data = await self._post("/api/Order/searchOpen", {"accountId": int(account_id)})
        return list(data.get("orders", []))

    async def search_trades(
        self, account_id: str, start: datetime, end: datetime
    ) -> list[JsonDict]:
        """Fill legs between two times; ``profitAndLoss`` is null on entry legs."""
        payload = {
            "accountId": int(account_id),
            "startTimestamp": iso_z(start),
            "endTimestamp": iso_z(end),
        }
        data = await self._post("/api/Trade/search", payload)
        return list(data.get("trades", []))

    # ── write (execution switch required) ───────────────────────────────────

    def bracket_body(
        self, account_id: str, contract_id: str, order: BracketOrder, spec: InstrumentSpec = MNQ
    ) -> JsonDict:
        """The ``Order/place`` body for a bracket order, ticks signed by side.

        Args:
            account_id: Numeric account id as a string.
            contract_id: Contract id.
            order: The bracket. Its ``client_id`` goes in ``customTag``.
            spec: Instrument for tick conversion.

        Returns:
            JSON body.
        """
        ref = order.price
        if ref is None:
            raise IlqsError(ErrorCode.E_BROKER_REJECT, "bracket needs an entry price")
        sl = round(abs(ref - order.stop_loss) / spec.tick_size)
        tp = round(abs(order.take_profit - ref) / spec.tick_size)
        sign = 1 if order.side is Side.BUY else -1
        body: JsonDict = {
            "accountId": int(account_id),
            "contractId": contract_id,
            "type": self.ORDER_TYPE[order.type],
            "side": self.SIDE[order.side],
            "size": order.qty,
            "customTag": order.client_id,
            "stopLossBracket": {"ticks": -sign * sl, "type": self.ORDER_TYPE[OrderType.STOP]},
            "takeProfitBracket": {"ticks": sign * tp, "type": self.ORDER_TYPE[OrderType.LIMIT]},
        }
        if order.type is OrderType.LIMIT:
            body["limitPrice"] = ref
        elif order.type is OrderType.STOP:
            body["stopPrice"] = ref
        return body

    async def place_bracket(self, account_id: str, contract_id: str, order: BracketOrder) -> str:
        """Place a bracket order. Returns the broker order id."""
        self._require_execution()
        data = await self._post(
            "/api/Order/place", self.bracket_body(account_id, contract_id, order)
        )
        return str(data.get("orderId", ""))

    async def cancel_order(self, account_id: str, order_id: str) -> None:
        """Cancel one working order."""
        self._require_execution()
        await self._post(
            "/api/Order/cancel", {"accountId": int(account_id), "orderId": int(order_id)}
        )

    async def modify_order(
        self,
        account_id: str,
        order_id: str,
        *,
        limit_price: float | None = None,
        stop_price: float | None = None,
    ) -> None:
        """Move a working order's limit or stop price."""
        self._require_execution()
        body: JsonDict = {"accountId": int(account_id), "orderId": int(order_id)}
        if limit_price is not None:
            body["limitPrice"] = limit_price
        if stop_price is not None:
            body["stopPrice"] = stop_price
        await self._post("/api/Order/modify", body)

    async def close_position(self, account_id: str, contract_id: str) -> None:
        """Market-close the position in one contract."""
        self._require_execution()
        await self._post(
            "/api/Position/closeContract", {"accountId": int(account_id), "contractId": contract_id}
        )

    async def aclose(self) -> None:
        """Close the HTTP connection pool."""
        await self.http.aclose()
