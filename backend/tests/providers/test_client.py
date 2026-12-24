import pytest

from sylab.providers.base import (
    Completion,
    CompletionRequest,
    LLMProvider,
    ProviderError,
    QuotaExhaustedError,
    RateLimitedError,
)
from sylab.providers.cache import MemoryCache
from sylab.providers.catalog import ModelSpec
from sylab.providers.client import MAX_ATTEMPTS, LLMClient
from sylab.providers.ratelimit import Limits, RateLimiter
from tests.providers.conftest import FakeClock, make_request


class Scripted(LLMProvider):
    """Plays back a list of outcomes; the last one repeats."""

    name = "scripted"

    def __init__(self, *outcomes: Exception | str) -> None:
        self.outcomes = list(outcomes)
        self.seen: list[CompletionRequest] = []

    async def complete(self, request: CompletionRequest) -> Completion:
        self.seen.append(request)
        out = self.outcomes[min(len(self.seen), len(self.outcomes)) - 1]
        if isinstance(out, Exception):
            raise out
        return Completion(
            text=out,
            provider=self.name,
            model=request.model,
            params=request.params,
            input_tokens=10,
            output_tokens=5,
        )


def client(
    provider: LLMProvider,
    clock: FakeClock,
    limits: Limits | None = None,
    cache: MemoryCache | None = None,
    **spec: object,
) -> LLMClient:
    return LLMClient(
        provider,
        ModelSpec(provider="scripted", model="m", limits=limits or Limits(), **spec),  # type: ignore[arg-type]
        limiter=RateLimiter(limits or Limits(), clock=clock, sleep=clock.sleep),
        cache=cache,
        sleep=clock.sleep,
    )


async def test_retries_transient_failures_then_succeeds(clock: FakeClock) -> None:
    provider = Scripted(ProviderError("503", status=503, retryable=True), "4")
    llm = client(provider, clock)
    assert (await llm.complete(make_request())).text == "4"
    assert len(provider.seen) == 2
    assert llm.attempts == 2


async def test_gives_up_after_the_attempt_limit_with_growing_waits(clock: FakeClock) -> None:
    provider = Scripted(ProviderError("503", status=503, retryable=True))
    with pytest.raises(ProviderError, match="503"):
        await client(provider, clock).complete(make_request())
    assert len(provider.seen) == MAX_ATTEMPTS
    assert clock.slept[-1] > clock.slept[0]


@pytest.mark.parametrize(
    "error", [ProviderError("401", status=401), QuotaExhaustedError("day", status=429)]
)
async def test_permanent_failures_are_not_retried(clock: FakeClock, error: Exception) -> None:
    provider = Scripted(error)
    with pytest.raises(type(error)):
        await client(provider, clock).complete(make_request())
    assert len(provider.seen) == 1


async def test_retry_after_is_respected(clock: FakeClock) -> None:
    provider = Scripted(RateLimitedError("429", status=429, retryable=True, retry_after=17), "4")
    await client(provider, clock).complete(make_request())
    assert clock.now - 1000 >= 17


async def test_retries_count_against_the_daily_quota(clock: FakeClock) -> None:
    provider = Scripted(ProviderError("503", status=503, retryable=True))
    with pytest.raises(QuotaExhaustedError):
        await client(provider, clock, Limits(rpd=2)).complete(make_request())
    assert len(provider.seen) == 2


async def test_cache_hit_makes_no_call_and_is_flagged(clock: FakeClock) -> None:
    provider = Scripted("4")
    llm = client(provider, clock, cache=MemoryCache())
    first = await llm.complete(make_request(seed=1))
    second = await llm.complete(make_request(seed=1))
    assert (first.cached, second.cached) == (False, True)
    assert second.text == "4"
    assert len(provider.seen) == 1


async def test_repeat_trials_are_real_calls(clock: FakeClock) -> None:
    provider = Scripted("4")
    llm = client(provider, clock, cache=MemoryCache())
    for trial in range(5):
        await llm.complete(make_request(trial=trial))
    assert len(provider.seen) == 5


async def test_failures_are_never_cached(clock: FakeClock) -> None:
    provider = Scripted(ProviderError("400", status=400), "4")
    llm = client(provider, clock, cache=MemoryCache())
    with pytest.raises(ProviderError):
        await llm.complete(make_request())
    assert (await llm.complete(make_request())).text == "4"


async def test_unsupported_temperature_is_dropped_and_disclosed(clock: FakeClock) -> None:
    provider = Scripted("4")
    done = await client(provider, clock, supports_temperature=False).complete(
        make_request(temperature=0.7)
    )
    assert provider.seen[0].params.temperature is None
    assert done.params.temperature is None
    assert any("temperature" in note for note in done.notes)


async def test_model_default_reasoning_applies_unless_overridden(clock: FakeClock) -> None:
    provider = Scripted("4")
    llm = client(provider, clock, default_reasoning="low")
    await llm.complete(make_request())
    await llm.complete(make_request(reasoning="high"))
    assert [r.params.reasoning for r in provider.seen] == ["low", "high"]
