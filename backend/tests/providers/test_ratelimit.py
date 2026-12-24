import asyncio

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from sylab.providers.base import QuotaExhaustedError, RequestTooLargeError
from sylab.providers.ratelimit import DAY, Limits, RateLimiter
from tests.providers.conftest import FakeClock


def limiter(clock: FakeClock, **limits: int) -> RateLimiter:
    return RateLimiter(Limits(**limits), clock=clock, sleep=clock.sleep)


async def test_unlimited_never_waits(clock: FakeClock) -> None:
    rl = limiter(clock)
    for _ in range(100):
        await rl.acquire(10_000)
    assert clock.slept == []


@settings(max_examples=40, deadline=None)
@given(rpm=st.integers(1, 60), count=st.integers(1, 150))
def test_no_sixty_second_window_ever_exceeds_rpm(rpm: int, count: int) -> None:
    clock = FakeClock()
    rl = limiter(clock, rpm=rpm)
    stamps: list[float] = []

    async def run() -> None:
        for _ in range(count):
            await rl.acquire(1)
            stamps.append(clock.now)

    asyncio.run(run())
    for start in stamps:
        assert sum(start <= t < start + 59.999 for t in stamps) <= rpm


@settings(max_examples=40, deadline=None)
@given(costs=st.lists(st.integers(1, 4000), min_size=1, max_size=60))
def test_no_sixty_second_window_ever_exceeds_tpm(costs: list[int]) -> None:
    clock = FakeClock()
    rl = limiter(clock, tpm=8000)
    spent: list[tuple[float, int]] = []

    async def run() -> None:
        for cost in costs:
            await rl.acquire(cost)
            spent.append((clock.now, cost))

    asyncio.run(run())
    for start, _ in spent:
        assert sum(c for t, c in spent if start <= t < start + 59.999) <= 8000


async def test_daily_request_quota_is_a_hard_stop_until_a_day_passes(clock: FakeClock) -> None:
    rl = limiter(clock, rpd=3)
    for _ in range(3):
        await rl.acquire(1)
    with pytest.raises(QuotaExhaustedError, match="requests per day"):
        await rl.acquire(1)
    clock.now += DAY + 1
    await rl.acquire(1)


async def test_daily_token_quota_uses_settled_not_estimated_tokens(clock: FakeClock) -> None:
    rl = limiter(clock, tpd=1000)
    reservation = await rl.acquire(900)
    rl.settle(reservation, 100)
    await rl.acquire(850)
    with pytest.raises(QuotaExhaustedError, match="tokens per day"):
        await rl.acquire(100)


async def test_request_larger_than_the_minute_budget_is_refused(clock: FakeClock) -> None:
    with pytest.raises(RequestTooLargeError):
        await limiter(clock, tpm=1000).acquire(5000)


async def test_pause_delays_every_later_request(clock: FakeClock) -> None:
    rl = limiter(clock)
    rl.pause(12.5)
    await rl.acquire(1)
    assert sum(clock.slept) == pytest.approx(12.5)


async def test_concurrent_callers_are_all_paced(clock: FakeClock) -> None:
    rl = limiter(clock, rpm=10)
    stamps: list[float] = []

    async def one() -> None:
        await rl.acquire(1)
        stamps.append(clock.now)

    await asyncio.gather(*(one() for _ in range(25)))
    assert max(stamps) - min(stamps) >= 60
