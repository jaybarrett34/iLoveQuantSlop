"""Token-bucket rate limiting per provider.

Report:
    Keeps experiment runs inside each provider's request quota (for example
    Gemini's free tier) so a long run slows down instead of failing.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from ilqs.core.models import LLMRequest, LLMResult
from ilqs.llm.base import LLMProvider
from ilqs.llm.wrappers import ProviderWrapper

Clock = Callable[[], float]
Sleep = Callable[[float], None]


class TokenBucket:
    """Classic token bucket. Tokens refill continuously at ``rate`` per second.

    Args:
        rate: Tokens added per second (> 0).
        capacity: Maximum tokens held, i.e. the burst size (>= 1).
        clock: Monotonic seconds; injectable for tests.
        sleep: Blocking sleep; injectable for tests.
    """

    def __init__(
        self,
        rate: float,
        capacity: float,
        clock: Clock = time.monotonic,
        sleep: Sleep = time.sleep,
    ) -> None:
        if rate <= 0 or capacity < 1:
            raise ValueError("rate must be > 0 and capacity >= 1")
        self.rate = rate
        self.capacity = capacity
        self._clock = clock
        self._sleep = sleep
        self._tokens = capacity
        self._last = clock()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = self._clock()
        self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.rate)
        self._last = now

    def try_acquire(self, n: float = 1.0) -> bool:
        """Take ``n`` tokens if available now. Never blocks."""
        with self._lock:
            self._refill()
            if self._tokens >= n:
                self._tokens -= n
                return True
            return False

    def wait_time(self, n: float = 1.0) -> float:
        """Seconds until ``n`` tokens would be available (0 if available now)."""
        with self._lock:
            self._refill()
            return max(0.0, (n - self._tokens) / self.rate)

    def acquire(self, n: float = 1.0) -> float:
        """Block until ``n`` tokens are taken.

        Returns:
            Total seconds slept.
        """
        if n > self.capacity:
            raise ValueError("cannot acquire more tokens than the bucket holds")
        slept = 0.0
        while not self.try_acquire(n):
            delay = self.wait_time(n)
            self._sleep(delay)
            slept += delay
        return slept


class RateLimitedProvider(ProviderWrapper):
    """Takes one token from ``bucket`` before every call to ``inner``.

    Args:
        inner: Provider to call.
        bucket: Shared bucket for this provider.
    """

    def __init__(self, inner: LLMProvider, bucket: TokenBucket) -> None:
        super().__init__(inner)
        self.bucket = bucket

    def complete(self, req: LLMRequest) -> LLMResult:
        self.bucket.acquire()
        return self.inner.complete(req)
