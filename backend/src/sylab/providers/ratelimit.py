"""Async rate limiter: token buckets per minute plus hard rolling 24-hour quotas.

Bucket sizes are chosen so that NO 60-second window can exceed the published limit. A naive
bucket holding a full minute's worth allows almost double in its first minute.

* requests: capacity 1, refilled at rpm/60 per second (even pacing, no bursts);
* tokens: capacity tpm/2, refilled at (tpm/2)/60 per second.

Daily quotas use a rolling 24 hours, which is at least as strict as any fixed reset time.
They are in-memory: after a restart, ``restore`` refills them from the attempt log.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field

from sylab.providers.base import QuotaExhaustedError, RequestTooLargeError

DAY = 86_400.0


@dataclass(frozen=True)
class Limits:
    """Published limits; ``None`` means unlimited or unknown."""

    rpm: int | None = None
    rpd: int | None = None
    tpm: int | None = None
    tpd: int | None = None


@dataclass
class _Bucket:
    capacity: float
    rate: float  # units per second
    updated: float
    level: float = field(init=False)

    def __post_init__(self) -> None:
        self.level = self.capacity

    def refill(self, now: float) -> None:
        self.level = min(self.capacity, self.level + (now - self.updated) * self.rate)
        self.updated = now

    def wait_for(self, cost: float) -> float:
        return max(0.0, (cost - self.level) / self.rate)


@dataclass
class Reservation:
    time: float
    tokens: int


class RateLimiter:
    def __init__(
        self,
        limits: Limits,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.limits = limits
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._paused_until = 0.0
        self._day: deque[Reservation] = deque()
        now = clock()
        self._requests = _Bucket(1, limits.rpm / 60, now) if limits.rpm else None
        self._tokens = _Bucket(limits.tpm / 2, limits.tpm / 120, now) if limits.tpm else None

    def restore(self, history: Iterable[tuple[float, int]]) -> None:
        """Replay past requests, given as (age in seconds, tokens). Call before first use."""
        now = self._clock()
        past = [Reservation(now - age, tokens) for age, tokens in sorted(history, reverse=True)]
        for bucket, use_tokens in ((self._requests, False), (self._tokens, True)):
            if bucket is None or not past:
                continue
            bucket.updated = past[0].time
            for request in past:
                bucket.refill(request.time)
                bucket.level -= request.tokens if use_tokens else 1
        self._day.extend(past)

    def pause(self, seconds: float) -> None:
        """Hold back all callers, e.g. after a 429 with a Retry-After header."""
        self._paused_until = max(self._paused_until, self._clock() + seconds)

    def _check_day(self, tokens: int) -> None:
        cutoff = self._clock() - DAY
        while self._day and self._day[0].time <= cutoff:
            self._day.popleft()
        if self.limits.rpd is not None and len(self._day) >= self.limits.rpd:
            raise QuotaExhaustedError(f"reached {self.limits.rpd} requests per day")
        used = sum(r.tokens for r in self._day)
        if self.limits.tpd is not None and used + tokens > self.limits.tpd:
            raise QuotaExhaustedError(f"would exceed {self.limits.tpd} tokens per day")

    def _wait(self, tokens: int) -> float:
        now = self._clock()
        wait = self._paused_until - now
        for bucket, cost in ((self._requests, 1), (self._tokens, tokens)):
            if bucket is not None:
                bucket.refill(now)
                wait = max(wait, bucket.wait_for(cost))
        return wait

    async def acquire(self, tokens: int) -> Reservation:
        """Wait until one request of about ``tokens`` tokens may be sent."""
        if self._tokens is not None and tokens > self._tokens.capacity:
            raise RequestTooLargeError(
                f"request needs about {tokens} tokens; "
                f"at most {self._tokens.capacity:.0f} fit under {self.limits.tpm} per minute"
            )
        async with self._lock:
            self._check_day(tokens)
            # Loop: a pause may be extended by another task while this one sleeps.
            while (wait := self._wait(tokens)) > 1e-6:
                await self._sleep(wait)
            if self._requests is not None:
                self._requests.level -= 1
            if self._tokens is not None:
                self._tokens.level -= tokens
            reservation = Reservation(self._clock(), tokens)
            self._day.append(reservation)
            return reservation

    def settle(self, reservation: Reservation, actual_tokens: int) -> None:
        """Replace the estimate with the real usage once the response is known."""
        if self._tokens is not None:
            level = self._tokens.level + reservation.tokens - actual_tokens
            self._tokens.level = min(self._tokens.capacity, level)
        reservation.tokens = actual_tokens
