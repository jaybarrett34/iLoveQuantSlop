"""``BrokerClient`` over the async ProjectX REST client, for one account and one contract.

Report:
    The adapter that lets the same order manager drive the paper broker or a
    Topstep practice/Combine account. The broker's view is the truth: open
    orders and positions are read back from the gateway, and a bracket whose
    ``customTag`` is already working is never placed twice.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar
from zoneinfo import ZoneInfo

from ilqs.broker.account_guard import AccountGuard
from ilqs.broker.bridge import AsyncBridge
from ilqs.broker.projectx import JsonDict, ProjectXClient
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import MNQ, AccountInfo, Bar, BracketOrder, DayStats, Fill, OrderLine, Side

T = TypeVar("T")

CT = ZoneInfo("America/Chicago")
LIMIT, STOP, TRAIL_STOP = 1, 4, 5


def session_start(now: datetime) -> datetime:
    """Start of the CME trading day containing ``now``: 17:00 Central the evening before."""
    ct = now.astimezone(CT)
    day = ct.date() if ct.hour >= 17 else (ct - timedelta(days=1)).date()
    return datetime(day.year, day.month, day.day, 17, tzinfo=CT).astimezone(UTC)


class ProjectXBroker:
    """Implements ``ilqs.core.interfaces.BrokerClient`` against ProjectX.

    Args:
        client: An async ``ProjectXClient``.
        account: Account id or exact name to trade. Never guessed.
        symbol: Root symbol used to find the active contract.
        guard: Account classifier.
        bridge: Event loop the client runs on; one is created if not given.
    """

    paper = False

    def __init__(
        self,
        client: ProjectXClient,
        account: str | None,
        symbol: str = "MNQ",
        guard: AccountGuard | None = None,
        bridge: AsyncBridge | None = None,
    ) -> None:
        self.client = client
        self.account_ref = account
        self.symbol = symbol
        self.guard = guard or AccountGuard()
        self.bridge = bridge or AsyncBridge()
        self._account: AccountInfo | None = None
        self._contract: str | None = None
        self._orders: dict[str, BracketOrder] = {}
        self._cache: dict[str, tuple[float, Any]] = {}

    CACHE_S = 1.5
    STATS_CACHE_S = 5.0

    def _cached(self, key: str, fn: Callable[[], T], ttl: float | None = None) -> T:
        """Short-lived read cache so frequent state polls stay under the gateway limit."""
        hit = self._cache.get(key)
        now = time.monotonic()
        if hit is not None and now - hit[0] < (self.CACHE_S if ttl is None else ttl):
            return hit[1]  # type: ignore[no-any-return]
        value = fn()
        self._cache[key] = (now, value)
        return value

    def _invalidate(self) -> None:
        self._cache.clear()

    def _run(self, coro: Coroutine[Any, Any, T]) -> T:
        return self.bridge.run(coro)

    def account(self) -> AccountInfo:
        """The configured account, classified. Raises ``E_CONFIG`` if not found."""
        if self._account is None:
            if not self.account_ref:
                raise IlqsError(ErrorCode.E_CONFIG, "set TSX_ACCOUNT to the account id or name")
            for row in self._run(self.client.accounts()):
                if self.account_ref in (str(row.get("id")), str(row.get("name"))):
                    self._account = self.guard.account_info(row)
                    break
            else:
                raise IlqsError(ErrorCode.E_CONFIG, "account not found")
        return self._account

    def contract_id(self) -> str:
        """The active front-month contract for ``symbol``."""
        if self._contract is None:
            rows = self._run(self.client.search_contracts(self.symbol))
            active = [
                r
                for r in rows
                if r.get("activeContract", True) and f".{self.symbol}." in str(r.get("id", ""))
            ]
            if not active:
                raise IlqsError(ErrorCode.E_DATA_MISSING, "no active contract", symbol=self.symbol)
            self._contract = str(active[0]["id"])
        return self._contract

    def token(self) -> str:
        """A valid session token (for the market hub)."""
        self._run(self.client.ensure_token())
        return self.client.token or ""

    def fetch_bars(self, start: datetime, end: datetime) -> list[Bar]:
        """1-minute bars of the active contract in ``[start, end]``."""
        return self._run(self.client.retrieve_bars(self.contract_id(), start, end))

    def _open_rows(self) -> list[JsonDict]:
        acct = self.account().account_id
        return self._cached("orders", lambda: self._run(self.client.open_orders(acct)))

    def _open_by_tag(self) -> dict[str, JsonDict]:
        return {str(r["customTag"]): r for r in self._open_rows() if r.get("customTag")}

    def submit(self, order: BracketOrder) -> str:
        """Place the bracket unless an order with its ``client_id`` tag is already working."""
        existing = self._open_by_tag().get(order.client_id)
        self._orders[order.client_id] = order
        if existing is not None:
            return str(existing.get("id", ""))
        acct = self.account().account_id
        self._invalidate()
        return self._run(self.client.place_bracket(acct, self.contract_id(), order))

    def cancel_all(self) -> int:
        """Cancel every working order on the account. Returns how many."""
        acct = self.account().account_id
        rows = self._run(self.client.open_orders(acct))
        for r in rows:
            self._run(self.client.cancel_order(acct, str(r["id"])))
        self._orders.clear()
        self._invalidate()
        return len(rows)

    def flatten(self) -> list[Fill]:
        """Cancel working orders and close the position.

        Returns:
            An empty list: real fills arrive later through ``Trade/search``.
        """
        self.cancel_all()
        qty, _ = self.position()
        if qty:
            self._run(self.client.close_position(self.account().account_id, self.contract_id()))
        self._invalidate()
        return []

    def working_orders(self) -> list[BracketOrder]:
        """Brackets we placed whose tag is still working at the broker."""
        tags = self._open_by_tag()
        return [o for cid, o in self._orders.items() if cid in tags]

    def position(self) -> tuple[int, float | None]:
        """Signed size and average price in the active contract."""
        contract = self.contract_id()
        acct = self.account().account_id
        rows = self._cached("positions", lambda: self._run(self.client.open_positions(acct)))
        for p in rows:
            if p.get("contractId") == contract:
                sign = 1 if int(p.get("type", 1)) == 1 else -1
                return sign * int(p.get("size", 0)), float(p.get("averagePrice", 0.0))
        return 0, None

    def order_lines(self) -> list[OrderLine]:
        """Every working price level in the contract, read from the gateway.

        A limit or stop on the opposite side of an open position is its target or
        stop; anything else is an entry. A known bracket whose entry has not filled
        also gets its implied stop and target (``order_id`` empty: they do not exist
        at the broker until the fill).
        """
        contract = self.contract_id()
        qty, _ = self.position()
        out: list[OrderLine] = []
        for r in self._open_rows():
            if r.get("contractId") != contract:
                continue
            side = Side.BUY if int(r.get("side", 0)) == 0 else Side.SELL
            typ = int(r.get("type", 0))
            is_stop = typ in (STOP, TRAIL_STOP)
            raw = r.get("stopPrice") if is_stop else r.get("limitPrice")
            if raw is None:
                continue
            exit_leg = qty != 0 and (side is Side.SELL) == (qty > 0)
            kind = ("stop" if is_stop else "target") if exit_leg else "entry"
            out.append(
                OrderLine(
                    order_id=str(r.get("id", "")),
                    kind=kind,
                    side=side,
                    qty=int(r.get("size", 0)),
                    price=float(raw),
                )
            )
            order = self._orders.get(str(r.get("customTag") or ""))
            if kind == "entry" and order is not None:
                exit_side = Side.SELL if side is Side.BUY else Side.BUY
                for k, px in (("stop", order.stop_loss), ("target", order.take_profit)):
                    out.append(
                        OrderLine(order_id="", kind=k, side=exit_side, qty=order.qty, price=px)
                    )
        return out

    def modify_line(self, order_id: str, price: float) -> None:
        """Move one working order (entry limit, stop or target) to ``price``."""
        row = next((r for r in self._open_rows() if str(r.get("id")) == order_id), None)
        if row is None:
            raise IlqsError(ErrorCode.E_DATA_MISSING, "no such working order", order_id=order_id)
        px = MNQ.round_to_tick(price)
        acct = self.account().account_id
        if int(row.get("type", 0)) in (STOP, TRAIL_STOP):
            self._run(self.client.modify_order(acct, order_id, stop_price=px))
        else:
            self._run(self.client.modify_order(acct, order_id, limit_price=px))
        self._invalidate()

    def day_stats(self) -> DayStats:
        """Realized P&L, fees and round trips since the 17:00 CT session open."""

        def load() -> DayStats:
            now = datetime.now(UTC)
            acct = self.account().account_id
            rows = self._run(self.client.search_trades(acct, session_start(now), now))
            closed = [r for r in rows if r.get("profitAndLoss") is not None and not r.get("voided")]
            return DayStats(
                realized_pnl_usd=sum(float(r["profitAndLoss"]) for r in closed),
                fees_usd=sum(float(r.get("fees") or 0.0) for r in rows if not r.get("voided")),
                trades=len(closed),
            )

        return self._cached("stats", load, self.STATS_CACHE_S)
