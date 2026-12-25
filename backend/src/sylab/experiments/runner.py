"""Hold every unfinished conversation of an experiment, saving each turn as it arrives.

``run`` serves both a new experiment and a resumed one: it starts from whatever is stored.
A reply is stored by ``LLMClient`` before the turn is, so being killed between the two costs
nothing: the next run finds the reply in the cache.
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass

from sylab.db.attempts import DatabaseAttemptLog
from sylab.experiments.grid import TURNS, is_dead_end
from sylab.experiments.lane import Lane, budget_for, experiment_budget
from sylab.experiments.spec import ExperimentSpec
from sylab.experiments.store import OPEN, ExperimentInfo, ExperimentStore, StoredDialogue
from sylab.providers.base import GenerationParams, ProviderError
from sylab.providers.budget import CallBudget
from sylab.providers.client import LLMClient
from sylab.providers.registry import ProviderRegistry


@dataclass
class _Talk:
    """Everything needed to hold one model's conversations."""

    lane: Lane[StoredDialogue]
    client: LLMClient
    budget: CallBudget
    params: GenerationParams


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
            talks = self._talks(experiment_id, spec, reasons)
            async with asyncio.TaskGroup() as group:
                for talk in talks:
                    for _ in range(min(spec.concurrency, len(talk.lane.queue))):
                        group.create_task(self._work(talk))
        except asyncio.CancelledError:
            self._store.set_status(experiment_id, "paused", "interrupted")
            raise
        except BaseException:
            self._store.set_status(experiment_id, "paused", "stopped by an unexpected error")
            raise
        reasons += [f"{t.lane.label}: {t.lane.stopped}" for t in talks if t.lane.stopped]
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

    def _talks(self, experiment_id: int, spec: ExperimentSpec, reasons: list[str]) -> list[_Talk]:
        queues: dict[tuple[str, str], deque[StoredDialogue]] = {}
        for item in self._store.unfinished(experiment_id):
            ref = (item.dialogue.provider, item.dialogue.model)
            queues.setdefault(ref, deque()).append(item)
        shared = experiment_budget(experiment_id, self._attempts, self._max_calls)
        talks = []
        for (provider, model), queue in queues.items():
            label = f"{provider}/{model}"
            try:
                client = self._registry.client(provider, model)
            except ProviderError as exc:  # for example, no API key
                reasons.append(f"{label}: {exc}")
                continue
            lane = Lane(label, queue, lambda item: item.dialogue.scenario.id)
            talks.append(_Talk(lane, client, budget_for(provider, shared), spec.params))
        return talks

    async def _work(self, talk: _Talk) -> None:
        await talk.lane.work(
            lambda item: self._converse(talk, item),
            lambda item, error: self._store.fail(item.id, error),
        )

    async def _converse(self, talk: _Talk, item: StoredDialogue) -> None:
        dialogue, replies = item.dialogue, item.replies
        if not replies and dialogue.scripted_opening is not None:
            opening = dialogue.scripted_opening
            self._store.save_turn(item.id, 0, dialogue.user_messages[0], opening, "pending")
            replies.append(opening)
        while len(replies) < TURNS and talk.lane.stopped is None:
            # The mock never waits for anything, so without this a run could not be stopped.
            await asyncio.sleep(0)
            number = len(replies)
            reply = await talk.client.complete(
                dialogue.request(replies, talk.params), budget=talk.budget
            )
            ended = is_dead_end(reply)
            status = "blocked" if ended else "done" if number == TURNS - 1 else "pending"
            self._store.save_turn(item.id, number, dialogue.user_messages[number], reply, status)
            if ended:
                return
            replies.append(reply.text)
