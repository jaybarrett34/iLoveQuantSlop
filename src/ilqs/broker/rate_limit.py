"""Client-side sliding-window rate limiter for the ProjectX gateway.

Ported from trade-tape's ``ProjectXClient.rate_check`` (MIT, same author).
"""

from __future__ import annotations

from collections.abc import Callable


class SlidingWindowLimiter:
    """Counts calls per bucket in a sliding window and says how long to wait.

    Args:
        limits: Path to (max calls, window seconds). Key ``"*"`` is the default bucket.
        clock: Monotonic seconds; injectable for tests.
    """

    def __init__(self, limits: dict[str, tuple[int, float]], clock: Callable[[], float]) -> None:
        self.limits = limits
        self.clock = clock
        self._hits: dict[str, list[float]] = {}

    def bucket(self, path: str) -> str:
        """Bucket name for a path."""
        return path if path in self.limits else "*"

    def wait_time(self, path: str) -> float:
        """Seconds to wait before a call on ``path`` stays within limits; 0 means go.

        Args:
            path: API path, for example ``/api/History/retrieveBars``.

        Returns:
            Seconds, never negative.
        """
        key = self.bucket(path)
        cap, window = self.limits[key]
        now = self.clock()
        hits = [t for t in self._hits.get(key, []) if now - t < window]
        self._hits[key] = hits
        return 0.0 if len(hits) < cap else max(0.0, window - (now - hits[0]))

    def record(self, path: str) -> None:
        """Count one call on ``path`` now."""
        self._hits.setdefault(self.bucket(path), []).append(self.clock())
