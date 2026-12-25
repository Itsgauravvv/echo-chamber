"""What limits and records provider attempts: a per-experiment call cap and a durable log."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sylab.providers.base import ProviderError


class CallCapReachedError(ProviderError):
    """The experiment may not send any more requests. Never retried."""


@dataclass
class CallBudget:
    """Attempts an experiment may still send. ``cap=None`` means no limit."""

    experiment_id: int | None = None
    cap: int | None = None
    used: int = 0

    def take(self) -> None:
        if self.cap is not None and self.used >= self.cap:
            raise CallCapReachedError(
                f"reached the limit of {self.cap} calls for this experiment "
                "(MAX_CALLS_PER_EXPERIMENT, or the max_calls of the request)"
            )
        self.used += 1

    def give_back(self) -> None:
        """Undo ``take`` for a request that was never sent."""
        self.used -= 1


class AttemptLog(Protocol):
    def start(self, provider: str, model: str, tokens: int, experiment_id: int | None) -> int:
        """Record an attempt BEFORE it is sent, so one lost to a crash still counts."""
        ...

    def finish(self, attempt_id: int, tokens: int, error: str | None) -> None: ...

    def recent(self, provider: str, model: str) -> list[tuple[float, int]]:
        """(age in seconds, tokens) for each attempt in the last 24 hours."""
        ...
