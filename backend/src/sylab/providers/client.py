"""LLMClient: the only way the rest of the app talks to a model.

Order of operations: resolve params -> cache -> (rate limit -> one attempt) with retries.
Every attempt, including retries, passes through the limiter, because every attempt uses quota.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
    wait_random,
)

from sylab.providers.base import (
    Completion,
    CompletionRequest,
    LLMProvider,
    ProviderError,
    estimate_tokens,
)
from sylab.providers.cache import CacheStore, cache_key
from sylab.providers.catalog import ModelSpec
from sylab.providers.ratelimit import RateLimiter

MAX_ATTEMPTS = 5
_BACKOFF = wait_exponential(multiplier=1, max=60) + wait_random(0, 1)


def _wait(state: RetryCallState) -> float:
    error = state.outcome.exception() if state.outcome else None
    asked = error.retry_after if isinstance(error, ProviderError) else None
    return max(_BACKOFF(state), asked or 0.0)


class LLMClient:
    def __init__(
        self,
        provider: LLMProvider,
        spec: ModelSpec,
        *,
        limiter: RateLimiter | None = None,
        cache: CacheStore | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.provider = provider
        self.spec = spec
        self.cache = cache
        self.attempts = 0  # real calls made, including failed ones
        self._limiter = limiter or RateLimiter(spec.limits)
        self._sleep = sleep

    async def complete(self, request: CompletionRequest) -> Completion:
        params, notes = self.spec.resolve(request.params)
        request = request.model_copy(update={"params": params})
        key = cache_key(self.provider.name, request)
        if self.cache is not None and (hit := await self.cache.get(key)) is not None:
            return hit.model_copy(update={"cached": True})

        retrying = AsyncRetrying(
            stop=stop_after_attempt(MAX_ATTEMPTS),
            wait=_wait,
            retry=retry_if_exception(lambda e: isinstance(e, ProviderError) and e.retryable),
            sleep=self._sleep,
            reraise=True,
        )
        completion: Completion = await retrying(self._attempt, request)
        completion.notes = notes + completion.notes
        if self.cache is not None:
            await self.cache.set(key, completion)
        return completion

    async def _attempt(self, request: CompletionRequest) -> Completion:
        prompt = sum(estimate_tokens(m.content) for m in request.messages)
        reservation = await self._limiter.acquire(prompt + request.params.max_tokens)
        self.attempts += 1
        try:
            completion = await self.provider.complete(request)
        except ProviderError as exc:
            if exc.status is not None:  # the server refused, so no tokens were spent
                self._limiter.settle(reservation, 0)
            if exc.retry_after:
                self._limiter.pause(exc.retry_after)
            raise
        self._limiter.settle(reservation, completion.input_tokens + completion.output_tokens)
        return completion

    async def aclose(self) -> None:
        await self.provider.aclose()
