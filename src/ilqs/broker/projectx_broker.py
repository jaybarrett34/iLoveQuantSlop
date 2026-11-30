"""``BrokerClient`` over the async ProjectX REST client, for one account and one contract.

Report:
    The adapter that lets the same order manager drive the paper broker or a
    Topstep practice/Combine account. The broker's view is the truth: open
    orders and positions are read back from the gateway, and a bracket whose
    ``customTag`` is already working is never placed twice.
"""

from __future__ import annotations

from collections.abc import Coroutine
from datetime import datetime
from typing import Any, TypeVar

from ilqs.broker.account_guard import AccountGuard
from ilqs.broker.bridge import AsyncBridge
from ilqs.broker.projectx import JsonDict, ProjectXClient
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import AccountInfo, Bar, BracketOrder, Fill

T = TypeVar("T")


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

    def _open_by_tag(self) -> dict[str, JsonDict]:
        rows = self._run(self.client.open_orders(self.account().account_id))
        return {str(r["customTag"]): r for r in rows if r.get("customTag")}

    def submit(self, order: BracketOrder) -> str:
        """Place the bracket unless an order with its ``client_id`` tag is already working."""
        existing = self._open_by_tag().get(order.client_id)
        self._orders[order.client_id] = order
        if existing is not None:
            return str(existing.get("id", ""))
        acct = self.account().account_id
        return self._run(self.client.place_bracket(acct, self.contract_id(), order))

    def cancel_all(self) -> int:
        """Cancel every working order on the account. Returns how many."""
        acct = self.account().account_id
        rows = self._run(self.client.open_orders(acct))
        for r in rows:
            self._run(self.client.cancel_order(acct, str(r["id"])))
        self._orders.clear()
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
        return []

    def working_orders(self) -> list[BracketOrder]:
        """Brackets we placed whose tag is still working at the broker."""
        tags = self._open_by_tag()
        return [o for cid, o in self._orders.items() if cid in tags]

    def position(self) -> tuple[int, float | None]:
        """Signed size and average price in the active contract."""
        contract = self.contract_id()
        for p in self._run(self.client.open_positions(self.account().account_id)):
            if p.get("contractId") == contract:
                sign = 1 if int(p.get("type", 1)) == 1 else -1
                return sign * int(p.get("size", 0)), float(p.get("averagePrice", 0.0))
        return 0, None
