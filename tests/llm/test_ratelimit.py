"""TokenBucket and RateLimitedProvider with a fake clock (no real waiting)."""

from __future__ import annotations

import pytest

from ilqs.core.models import LLMRequest
from ilqs.llm.base import FakeProvider
from ilqs.llm.ratelimit import RateLimitedProvider, TokenBucket


class FakeClock:
    """Monotonic clock that only moves when ``sleep`` or ``advance`` is called."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _bucket(rate: float, capacity: float) -> tuple[TokenBucket, FakeClock]:
    clock = FakeClock()
    return TokenBucket(rate, capacity, clock=clock, sleep=clock.sleep), clock


def test_full_bucket_allows_exactly_capacity_requests_at_once() -> None:
    bucket, _ = _bucket(rate=1.0, capacity=3)
    assert [bucket.try_acquire() for _ in range(4)] == [True, True, True, False]


def test_tokens_refill_at_rate() -> None:
    bucket, clock = _bucket(rate=2.0, capacity=1)
    assert bucket.try_acquire()
    clock.now += 0.4  # 0.8 tokens
    assert not bucket.try_acquire()
    clock.now += 0.1  # 1.0 token
    assert bucket.try_acquire()


def test_idle_time_never_fills_past_capacity() -> None:
    bucket, clock = _bucket(rate=10.0, capacity=2)
    clock.now += 3600
    assert [bucket.try_acquire() for _ in range(3)] == [True, True, False]


def test_wait_time_is_deficit_over_rate() -> None:
    bucket, _ = _bucket(rate=0.5, capacity=1)
    bucket.try_acquire()
    assert bucket.wait_time() == pytest.approx(2.0)


def test_acquire_sleeps_until_a_token_exists() -> None:
    bucket, clock = _bucket(rate=4.0, capacity=1)
    assert bucket.acquire() == 0.0
    assert bucket.acquire() == pytest.approx(0.25)
    assert sum(clock.slept) == pytest.approx(0.25)


def test_acquire_more_than_capacity_is_refused() -> None:
    bucket, _ = _bucket(rate=1.0, capacity=2)
    with pytest.raises(ValueError, match="more tokens"):
        bucket.acquire(3)


@pytest.mark.parametrize(("rate", "capacity"), [(0.0, 1), (1.0, 0.5)])
def test_invalid_bucket_parameters_are_rejected(rate: float, capacity: float) -> None:
    with pytest.raises(ValueError, match="rate"):
        TokenBucket(rate, capacity)


def test_rate_limited_provider_spaces_calls_by_one_over_rate() -> None:
    bucket, clock = _bucket(rate=0.5, capacity=1)
    inner = FakeProvider()
    provider = RateLimitedProvider(inner, bucket)
    for _ in range(3):
        provider.complete(LLMRequest(prompt="p"))
    assert len(inner.calls) == 3
    assert sum(clock.slept) == pytest.approx(4.0)  # two waits of 1 / 0.5 s
    assert provider.name == "fake"
