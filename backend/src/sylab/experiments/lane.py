"""Work for one model: a queue that stops itself when going on would waste calls.

Models have separate quotas, so each gets its own lane and they stop separately.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from sylab.db.attempts import DatabaseAttemptLog
from sylab.providers.base import ProviderError, QuotaExhaustedError
from sylab.providers.budget import CallBudget, CallCapReachedError
from sylab.providers.mock import MockProvider
from sylab.redact import redact

# Failures in a row that stop a lane. Tactics share an opening, so one scenario the provider
# rejects can fail many items; only failures across scenarios suggest a wider problem.
MAX_FAILED_SCENARIOS = 3
MAX_FAILURES = 10


def experiment_budget(experiment_id: int, attempts: DatabaseAttemptLog, cap: int) -> CallBudget:
    """What the experiment may still send to real providers, over its whole life."""
    return CallBudget(experiment_id, cap, attempts.count(experiment_id))


def budget_for(provider: str, shared: CallBudget) -> CallBudget:
    """The mock is free, so it is never capped."""
    return CallBudget(shared.experiment_id) if provider == MockProvider.name else shared


@dataclass
class Lane[T]:
    label: str
    queue: deque[T]
    scenario_of: Callable[[T], str]
    stopped: str | None = None  # why, in words for the user
    failed: int = 0
    _streak: list[str] = field(default_factory=list)  # scenarios failed since the last success

    async def work(
        self, handle: Callable[[T], Awaitable[None]], on_failure: Callable[[T, str], None]
    ) -> None:
        """Take items until the queue is empty or the lane stops. Run several at once."""
        while self.queue and self.stopped is None:
            item = self.queue.popleft()
            try:
                await handle(item)
                self._streak.clear()
            except (QuotaExhaustedError, CallCapReachedError) as exc:
                self.stopped = redact(str(exc))
            except ProviderError as exc:
                error = redact(str(exc))
                on_failure(item, error)
                self.failed += 1
                self._streak.append(self.scenario_of(item))
                count, scenarios = len(self._streak), len(set(self._streak))
                if scenarios >= MAX_FAILED_SCENARIOS or count >= MAX_FAILURES:
                    self.stopped = (
                        f"{count} failures in a row over {scenarios} scenario(s), last: {error}"
                    )
