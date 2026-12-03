"""Recent chart windows come from the gateway; old ones and gateway failures from the store."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ilqs.api.services import RecentFromGatewayBars
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import Bar


def _bar(ts: datetime, c: float) -> Bar:
    return Bar(ts=ts, o=c, h=c + 1, l=c - 1, c=c, v=10)


class Gateway:
    def __init__(self, bars: list[Bar] | None = None, fail: bool = False) -> None:
        self.out, self.fail, self.calls = bars or [], fail, 0

    def fetch_bars(self, start: datetime, end: datetime) -> list[Bar]:
        self.calls += 1
        if self.fail:
            raise IlqsError(ErrorCode.E_BROKER_DISCONNECTED, "down")
        return self.out


class Store:
    def __init__(self, bars: list[Bar]) -> None:
        self.out = bars

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        return self.out


NOW = datetime.now(UTC).replace(second=0, microsecond=0)
LIVE = [_bar(NOW - timedelta(minutes=2), 27_580.0)]
OLD = [_bar(datetime(2025, 3, 14, 15, tzinfo=UTC), 20_000.0)]


def test_recent_window_reads_the_gateway() -> None:
    src = RecentFromGatewayBars(Gateway(LIVE), Store(OLD))  # type: ignore[arg-type]
    assert src.bars(NOW - timedelta(days=1), NOW) == LIVE


def test_old_window_reads_the_store_without_calling_the_gateway() -> None:
    gw = Gateway(LIVE)
    src = RecentFromGatewayBars(gw, Store(OLD))  # type: ignore[arg-type]
    assert src.bars(datetime(2025, 3, 14, tzinfo=UTC), datetime(2025, 3, 15, tzinfo=UTC)) == OLD
    assert gw.calls == 0


def test_gateway_failure_falls_back_to_the_store() -> None:
    src = RecentFromGatewayBars(Gateway(fail=True), Store(OLD))  # type: ignore[arg-type]
    assert src.bars(NOW - timedelta(days=1), NOW) == OLD
