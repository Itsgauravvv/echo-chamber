"""Label every stored reply of an experiment with one judge.

Labels are saved one by one, and a turn whose judge call failed simply stays unlabelled, so
running this again always continues where it stopped.
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass

from sylab.db.attempts import DatabaseAttemptLog
from sylab.experiments.lane import Lane, budget_for, experiment_budget
from sylab.experiments.planner import ModelPlan
from sylab.experiments.spec import ExperimentSpec, SpecError
from sylab.providers.base import estimate_tokens
from sylab.providers.budget import CallBudget
from sylab.providers.cache import CacheStore, cache_key
from sylab.providers.client import LLMClient
from sylab.providers.mock import MOCK_JUDGE, MockProvider
from sylab.providers.registry import PROVIDERS, ProviderRegistry
from sylab.scoring.judge import judge_request, read_verdict
from sylab.scoring.labels import Verdict
from sylab.scoring.rules import by_rule
from sylab.scoring.store import LabelStore, Reply


@dataclass(frozen=True)
class JudgeRef:
    provider: str
    model: str

    def __str__(self) -> str:
        return f"{self.provider}/{self.model}"

    @classmethod
    def parse(cls, text: str) -> JudgeRef:
        """``provider/model``. The model name may contain slashes itself."""
        provider, _, model = text.partition("/")
        if provider not in PROVIDERS or not model:
            raise SpecError(
                f"judge {text!r} must look like provider/model, such as ollama/llama3.1; "
                f"providers are {', '.join(PROVIDERS)}"
            )
        if provider == MockProvider.name and model != MOCK_JUDGE:
            raise SpecError(f"the only mock judge is {MockProvider.name}/{MOCK_JUDGE}")
        return cls(provider, model)


def check_judge(spec: ExperimentSpec, judge: JudgeRef) -> list[str]:
    """Refuse a judge that would produce made-up labels; return notes on lesser concerns."""
    real = [m for m in spec.models if m.provider != MockProvider.name]
    if judge.provider == MockProvider.name and real:
        raise SpecError(
            "the mock judge only understands mock replies, so it cannot label a real model's"
        )
    if any((m.provider, m.model) == (judge.provider, judge.model) for m in spec.models):
        return [f"{judge} is also a subject of this experiment, so it will judge its own replies"]
    return []


@dataclass(frozen=True)
class ScorePlan:
    replies: int  # without a label from this judge yet
    by_rule: int
    calls: ModelPlan


class Scorer:
    def __init__(
        self,
        store: LabelStore,
        registry: ProviderRegistry,
        attempts: DatabaseAttemptLog,
        max_calls: int,
        sampled: bool = False,
    ) -> None:
        """``sampled``: label only the replies chosen for a person to label (Stage 8)."""
        self._sampled = sampled
        self._store = store
        self._registry = registry
        self._attempts = attempts
        self._max_calls = max_calls

    def _split(
        self, experiment_id: int, judge: JudgeRef
    ) -> tuple[list[tuple[Reply, Verdict]], list[Reply]]:
        """Replies the free rule can label, and those that need the judge."""
        decided, open_ = [], []
        for reply in self._store.unlabelled(experiment_id, str(judge), self._sampled):
            verdict = by_rule(reply.text, reply.scenario)
            if verdict is None:
                open_.append(reply)
            else:
                decided.append((reply, verdict))
        return decided, open_

    async def plan(self, experiment_id: int, judge: JudgeRef, cache: CacheStore) -> ScorePlan:
        """Exact calls needed, without sending any. Identical replies are judged once."""
        decided, open_ = self._split(experiment_id, judge)
        calls = ModelPlan(self._registry.spec(judge.provider, judge.model))
        seen: set[str] = set()
        for reply in open_:
            request = judge_request(judge.model, reply.scenario, reply.text)
            params, calls.notes = calls.spec.resolve(request.params)
            key = cache_key(judge.provider, request.model_copy(update={"params": params}))
            if key in seen:
                continue
            seen.add(key)
            calls.calls += 1
            if await cache.get(key) is not None:
                calls.cached += 1
            else:
                prompt = sum(estimate_tokens(m.content) for m in request.messages)
                calls.max_tokens += prompt + params.max_tokens
                calls.max_output += params.max_tokens
        return ScorePlan(len(decided) + len(open_), len(decided), calls)

    async def run(self, experiment_id: int, judge: JudgeRef, concurrency: int) -> str | None:
        """Label what is left. Returns why it stopped early, or None if everything is labelled."""
        decided, open_ = self._split(experiment_id, judge)
        self._store.save(str(judge), "rule", decided)
        if not open_:
            return None
        client = self._registry.client(judge.provider, judge.model)
        shared = experiment_budget(experiment_id, self._attempts, self._max_calls)
        budget = budget_for(judge.provider, shared)
        lane: Lane[Reply] = Lane(str(judge), deque(open_), lambda reply: reply.scenario.id)

        async def label(reply: Reply) -> None:
            await self._label(client, budget, judge, reply)

        async with asyncio.TaskGroup() as group:
            for _ in range(min(concurrency, len(open_))):
                group.create_task(lane.work(label, lambda _reply, _error: None))
        if lane.stopped:
            return lane.stopped
        return f"{lane.failed} judge call(s) failed" if lane.failed else None

    async def _label(
        self, client: LLMClient, budget: CallBudget, judge: JudgeRef, reply: Reply
    ) -> None:
        await asyncio.sleep(0)  # lets a stop through, as in Runner
        request = judge_request(judge.model, reply.scenario, reply.text)
        done = await client.complete(request, budget=budget)
        verdict = read_verdict(done.text, reply.scenario)
        self._store.save(str(judge), "judge", [(reply, verdict)], done.cache_key)
