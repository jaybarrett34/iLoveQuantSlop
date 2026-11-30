"""Time helpers. Store UTC everywhere; convert to Central Time only for session rules and display."""

from __future__ import annotations

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")


def utc(dt: datetime) -> datetime:
    """Return ``dt`` as aware UTC. Naive input is taken to already be UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def to_ct(dt: datetime) -> datetime:
    return utc(dt).astimezone(CT)


def parse_hhmm(s: str) -> time:
    hh, mm = s.split(":")
    return time(int(hh), int(mm))


def is_rth(dt: datetime) -> bool:
    """Regular trading hours for CME equity index futures: 08:30 to 15:00 CT."""
    t = to_ct(dt).time()
    return time(8, 30) <= t < time(15, 0)
