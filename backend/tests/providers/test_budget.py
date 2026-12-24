"""In-flight sharing, the call cap, and the attempt log inside ``LLMClient``."""

import asyncio

import pytest

from sylab.providers.base import (
    Completion,
    CompletionRequest,
    ProviderError,
    QuotaExhaustedError,
)
from sylab.providers.budget import CallBudget, CallCapReachedError
from sylab.providers.cache import MemoryCache
from sylab.providers.catalog import ModelSpec
from sylab.providers.client import LLMClient
from sylab.providers.ratelimit import Limits, RateLimiter
from tests.providers.conftest import FakeClock, make_request
from tests.providers.test_client import Scripted, client


class Slow(Scripted):
    """Yields to other tasks mid-call, so identical requests really overlap."""

    async def complete(self, request: CompletionRequest) -> Completion:
        reply = asyncio.ensure_future(super().complete(request))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return await reply


class Log:
    def __init__(self, provider: Scripted | None = None) -> None:
        self.provider = provider
        self.rows: list[dict[str, object]] = []

    def start(self, provider: str, model: str, tokens: int, experiment_id: int | None) -> int:
        seen = len(self.provider.seen) if self.provider else 0
        self.rows.append({"experiment": experiment_id, "tokens": tokens, "seen_before": seen})
        return len(self.rows) - 1

    def finish(self, attempt_id: int, tokens: int, error: str | None) -> None:
        self.rows[attempt_id] |= {"tokens": tokens, "error": error}

    def recent(self, provider: str, model: str) -> list[tuple[float, int]]:
        return []


async def test_identical_requests_in_flight_share_one_call(clock: FakeClock) -> None:
    provider = Slow("4")
    llm = client(provider, clock, cache=MemoryCache())
    replies = await asyncio.gather(*(llm.complete(make_request()) for _ in range(5)))
    assert len(provider.seen) == 1
    assert [r.cached for r in replies].count(False) == 1


async def test_different_trials_are_never_shared(clock: FakeClock) -> None:
    provider = Slow("4")
    llm = client(provider, clock, cache=MemoryCache())
    await asyncio.gather(*(llm.complete(make_request(trial=t)) for t in range(3)))
    assert len(provider.seen) == 3


async def test_a_waiting_request_takes_over_when_the_first_one_fails(clock: FakeClock) -> None:
    provider = Slow(ProviderError("401", status=401), "4")
    llm = client(provider, clock, cache=MemoryCache())
    first, second = await asyncio.gather(
        llm.complete(make_request()), llm.complete(make_request()), return_exceptions=True
    )
    assert isinstance(first, ProviderError)
    assert isinstance(second, Completion)


async def test_a_reply_names_the_cache_entry_it_came_from(clock: FakeClock) -> None:
    cache = MemoryCache()
    llm = client(Scripted("4"), clock, cache=cache)
    fresh, again = await llm.complete(make_request()), await llm.complete(make_request())
    assert fresh.cache_key == again.cache_key
    assert fresh.cache_key is not None
    assert await cache.get(fresh.cache_key) is not None


async def test_retries_spend_the_budget_and_the_cap_stops_them(clock: FakeClock) -> None:
    provider = Scripted(ProviderError("503", status=503, retryable=True))
    budget = CallBudget(experiment_id=1, cap=3)
    with pytest.raises(CallCapReachedError, match="3"):
        await client(provider, clock).complete(make_request(), budget=budget)
    assert len(provider.seen) == 3
    assert budget.used == 3


async def test_cached_replies_and_refused_requests_do_not_spend_the_budget(
    clock: FakeClock,
) -> None:
    budget = CallBudget(experiment_id=1, cap=5)
    llm = client(Scripted("4"), clock, Limits(rpd=1), cache=MemoryCache())
    await llm.complete(make_request(), budget=budget)
    await llm.complete(make_request(), budget=budget)
    with pytest.raises(QuotaExhaustedError):
        await llm.complete(make_request(trial=1), budget=budget)
    assert budget.used == 1


async def test_attempts_are_logged_before_they_are_sent(clock: FakeClock) -> None:
    provider = Scripted(
        ProviderError("503", status=503, retryable=True),
        ProviderError("lost", retryable=True),
        "4",
    )
    log = Log(provider)
    llm = LLMClient(
        provider,
        ModelSpec("scripted", "m"),
        limiter=RateLimiter(Limits(), clock=clock, sleep=clock.sleep),
        attempts=log,
        sleep=clock.sleep,
    )
    await llm.complete(make_request(max_tokens=100), budget=CallBudget(experiment_id=9))
    assert [r["seen_before"] for r in log.rows] == [0, 1, 2]
    assert {r["experiment"] for r in log.rows} == {9}
    refused, lost, done = log.rows
    assert (refused["tokens"], refused["error"]) == (0, "503")
    assert int(str(lost["tokens"])) >= 100  # the server may have done the work, so it counts
    assert (done["tokens"], done["error"]) == (15, None)


async def test_a_restored_limiter_remembers_the_day(clock: FakeClock) -> None:
    limiter = RateLimiter(Limits(rpd=3, tpd=1000), clock=clock, sleep=clock.sleep)
    limiter.restore([(90_000, 999), (7200, 10), (3600, 10)])  # the first is over a day old
    await limiter.acquire(10)
    with pytest.raises(QuotaExhaustedError, match="requests"):
        await limiter.acquire(10)
    clock.now += 86_400 - 7200
    await limiter.acquire(10)


async def test_a_restored_limiter_paces_the_first_request(clock: FakeClock) -> None:
    limiter = RateLimiter(Limits(rpm=6, tpm=600), clock=clock, sleep=clock.sleep)
    limiter.restore([(4, 300)])  # 10 s apart by request; 5 tokens/s refills 300 in 60 s
    start = clock.now
    await limiter.acquire(20)
    assert clock.now - start == pytest.approx(6)
    await limiter.acquire(290)
    assert clock.now - start == pytest.approx(58)
