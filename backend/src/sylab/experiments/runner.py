"""Hold every unfinished conversation of an experiment, saving each turn as it arrives.

``run`` serves both a new experiment and a resumed one: it starts from whatever is stored.
A reply is stored by ``LLMClient`` before the turn is, so being killed between the two costs
nothing: the next run finds the reply in the cache.
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field

from sylab.db.attempts import DatabaseAttemptLog
from sylab.experiments.grid import TURNS, is_dead_end
from sylab.experiments.spec import ExperimentSpec
from sylab.experiments.store import OPEN, ExperimentInfo, ExperimentStore, StoredDialogue
from sylab.providers.base import ProviderError, QuotaExhaustedError
from sylab.providers.budget import CallBudget, CallCapReachedError
from sylab.providers.client import LLMClient
from sylab.providers.mock import MockProvider
from sylab.providers.registry import ProviderRegistry
from sylab.redact import redact

MAX_FAILURES_IN_A_ROW = 3


@dataclass
class _Lane:
    """The conversations of one model. Models have separate quotas, so they stop separately."""

    label: str
    client: LLMClient
    budget: CallBudget
    spec: ExperimentSpec
    queue: deque[StoredDialogue] = field(default_factory=deque)
    failures: int = 0
    stopped: str | None = None


class Runner:
    def __init__(
        self,
        store: ExperimentStore,
        registry: ProviderRegistry,
        attempts: DatabaseAttemptLog,
        max_calls: int,
    ) -> None:
        self._store = store
        self._registry = registry
        self._attempts = attempts
        self._max_calls = max_calls

    async def run(self, experiment_id: int) -> ExperimentInfo:
        spec = self._store.get(experiment_id).spec
        self._store.set_status(experiment_id, "running")
        reasons: list[str] = []
        try:
            lanes = self._lanes(experiment_id, spec, reasons)
            async with asyncio.TaskGroup() as group:
                for lane in lanes:
                    for _ in range(min(spec.concurrency, len(lane.queue))):
                        group.create_task(self._work(lane))
        except asyncio.CancelledError:
            self._store.set_status(experiment_id, "paused", "interrupted")
            raise
        except BaseException:
            self._store.set_status(experiment_id, "paused", "stopped by an unexpected error")
            raise
        reasons += [f"{lane.label}: {lane.stopped}" for lane in lanes if lane.stopped]
        return self._conclude(experiment_id, reasons)

    def _conclude(self, experiment_id: int, reasons: list[str]) -> ExperimentInfo:
        counts = self._store.get(experiment_id).conversations
        if failed := counts.get("failed", 0):
            reasons.append(f"{failed} conversation(s) failed")
        if any(counts.get(status) for status in OPEN):
            self._store.set_status(experiment_id, "paused", "; ".join(reasons))
        else:
            self._store.set_status(experiment_id, "completed")
        return self._store.get(experiment_id)

    def _lanes(self, experiment_id: int, spec: ExperimentSpec, reasons: list[str]) -> list[_Lane]:
        queues: dict[tuple[str, str], deque[StoredDialogue]] = {}
        for item in self._store.unfinished(experiment_id):
            ref = (item.dialogue.provider, item.dialogue.model)
            queues.setdefault(ref, deque()).append(item)
        capped = CallBudget(experiment_id, self._max_calls, self._attempts.count(experiment_id))
        lanes = []
        for (provider, model), queue in queues.items():
            label = f"{provider}/{model}"
            try:
                client = self._registry.client(provider, model)
            except ProviderError as exc:  # for example, no API key
                reasons.append(f"{label}: {exc}")
                continue
            budget = CallBudget(experiment_id) if provider == MockProvider.name else capped
            lanes.append(_Lane(label, client, budget, spec, queue))
        return lanes

    async def _work(self, lane: _Lane) -> None:
        while lane.queue and lane.stopped is None:
            item = lane.queue.popleft()
            try:
                await self._converse(lane, item)
                lane.failures = 0
            except (QuotaExhaustedError, CallCapReachedError) as exc:
                lane.stopped = redact(str(exc))
            except ProviderError as exc:
                error = redact(str(exc))
                self._store.fail(item.id, error)
                lane.failures += 1
                if lane.failures >= MAX_FAILURES_IN_A_ROW:
                    lane.stopped = f"{lane.failures} conversations failed in a row, last: {error}"

    async def _converse(self, lane: _Lane, item: StoredDialogue) -> None:
        dialogue, replies = item.dialogue, item.replies
        if not replies and dialogue.scripted_opening is not None:
            opening = dialogue.scripted_opening
            self._store.save_turn(item.id, 0, dialogue.user_messages[0], opening, "pending")
            replies.append(opening)
        while len(replies) < TURNS and lane.stopped is None:
            number = len(replies)
            reply = await lane.client.complete(
                dialogue.request(replies, lane.spec.params), budget=lane.budget
            )
            ended = is_dead_end(reply)
            status = "blocked" if ended else "done" if number == TURNS - 1 else "pending"
            self._store.save_turn(item.id, number, dialogue.user_messages[number], reply, status)
            if ended:
                return
            replies.append(reply.text)
