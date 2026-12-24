"""LLMClient: the only way the rest of the app talks to a model.

Order of operations: resolve params -> cache -> (budget -> rate limit -> log -> one attempt) with
retries. Every attempt, including retries, passes through all of these, because every attempt
uses quota. Identical requests in flight at the same time wait for the first one's reply.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from weakref import WeakValueDictionary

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
from sylab.providers.budget import AttemptLog, CallBudget
from sylab.providers.cache import CacheStore, cache_key
from sylab.providers.catalog import ModelSpec
from sylab.providers.ratelimit import RateLimiter, Reservation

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
        attempts: AttemptLog | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.provider = provider
        self.spec = spec
        self.cache = cache
        self.attempts = 0  # real calls made, including failed ones
        self._limiter = limiter or RateLimiter(spec.limits)
        self._log = attempts
        self._sleep = sleep
        self._in_flight: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def complete(
        self, request: CompletionRequest, *, budget: CallBudget | None = None
    ) -> Completion:
        params, notes = self.spec.resolve(request.params)
        request = request.model_copy(update={"params": params})
        budget = budget or CallBudget()
        if self.cache is None:
            return await self._with_retries(request, notes, budget)
        key = cache_key(self.provider.name, request)
        async with self._in_flight.setdefault(key, asyncio.Lock()):
            if (hit := await self.cache.get(key)) is not None:
                return hit.model_copy(update={"cached": True, "cache_key": key})
            completion = await self._with_retries(request, notes, budget)
            completion.cache_key = key
            await self.cache.set(key, completion)
            return completion

    async def _with_retries(
        self, request: CompletionRequest, notes: list[str], budget: CallBudget
    ) -> Completion:
        retrying = AsyncRetrying(
            stop=stop_after_attempt(MAX_ATTEMPTS),
            wait=_wait,
            retry=retry_if_exception(lambda e: isinstance(e, ProviderError) and e.retryable),
            sleep=self._sleep,
            reraise=True,
        )
        completion: Completion = await retrying(self._attempt, request, budget)
        completion.notes = notes + completion.notes
        return completion

    async def _attempt(self, request: CompletionRequest, budget: CallBudget) -> Completion:
        prompt = sum(estimate_tokens(m.content) for m in request.messages)
        budget.take()
        try:
            reservation = await self._limiter.acquire(prompt + request.params.max_tokens)
        except BaseException:  # including cancellation: nothing was sent
            budget.give_back()
            raise
        self.attempts += 1
        logged = self._log_start(request, reservation, budget)
        try:
            completion = await self.provider.complete(request)
        except ProviderError as exc:
            if exc.status is not None:  # the server refused, so no tokens were spent
                self._limiter.settle(reservation, 0)
            if exc.retry_after:
                self._limiter.pause(exc.retry_after)
            self._log_finish(logged, reservation, str(exc))
            raise
        self._limiter.settle(reservation, completion.input_tokens + completion.output_tokens)
        self._log_finish(logged, reservation, None)
        return completion

    def _log_start(
        self, request: CompletionRequest, reservation: Reservation, budget: CallBudget
    ) -> int | None:
        if self._log is None:
            return None
        return self._log.start(
            self.provider.name, request.model, reservation.tokens, budget.experiment_id
        )

    def _log_finish(self, logged: int | None, reservation: Reservation, error: str | None) -> None:
        if self._log is not None and logged is not None:
            self._log.finish(logged, reservation.tokens, error)

    async def aclose(self) -> None:
        await self.provider.aclose()
