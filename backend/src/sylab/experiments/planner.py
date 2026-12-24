"""Dry run: exactly how many calls an experiment still needs, without making any.

Conversations that have sent identical messages share one reply through the cache, so the unit
counted here is a distinct sequence of user messages, not a turn. Retries come on top.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from sylab.experiments.grid import TURNS, Dialogue, is_dead_end
from sylab.providers.base import Completion, GenerationParams, estimate_tokens
from sylab.providers.cache import CacheStore, cache_key
from sylab.providers.catalog import ModelSpec
from sylab.providers.mock import MockProvider


@dataclass
class ModelPlan:
    spec: ModelSpec
    conversations: int = 0
    calls: int = 0  # distinct replies needed, stored or not
    cached: int = 0
    max_tokens: int = 0  # for the new calls, if every reply uses its whole allowance
    max_output: int = 0  # the part of max_tokens that is new replies
    largest_request: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def new(self) -> int:
        return self.calls - self.cached

    @property
    def is_mock(self) -> bool:
        return self.spec.provider == MockProvider.name

    @property
    def max_cost(self) -> float | None:
        """Dollars if every reply uses its whole allowance, before retries. None = no price."""
        if self.spec.price is None:
            return None
        per_input, per_output = self.spec.price
        sent = self.max_tokens - self.max_output
        return (sent * per_input + self.max_output * per_output) / 1_000_000

    @property
    def days(self) -> tuple[int, int] | None:
        """(fewest, most) days under the daily quotas, or None if there are none."""
        limits = self.spec.limits
        if limits.rpd is None and limits.tpd is None:
            return None
        fewest = math.ceil(self.new / limits.rpd) if limits.rpd else 0
        most = math.ceil(self.max_tokens / limits.tpd) if limits.tpd else 0
        return fewest, max(fewest, most)


@dataclass
class Plan:
    models: list[ModelPlan]

    @property
    def new_real_calls(self) -> int:
        return sum(m.new for m in self.models if not m.is_mock)


def _worst_case(dialogue: Dialogue, turn: int, max_tokens: int) -> int:
    """Tokens for one call if every earlier reply also used its whole allowance."""
    said = [dialogue.system_prompt, *dialogue.user_messages[: turn + 1]]
    return sum(estimate_tokens(text) for text in said) + (turn + 1) * max_tokens


async def _add(
    plan: ModelPlan,
    dialogue: Dialogue,
    params: GenerationParams,
    cache: CacheStore,
    replies_after: dict[tuple[object, ...], Completion | None],
) -> None:
    plan.conversations += 1
    replies: list[str] = []
    if dialogue.scripted_opening is not None:
        replies.append(dialogue.scripted_opening)
    history_known = True
    for turn in range(len(replies), TURNS):
        said = dialogue.user_messages[: turn + 1]
        prefix = (dialogue.system_prompt, dialogue.opening, dialogue.trial, dialogue.seed, said)
        if prefix not in replies_after:
            stored = None
            if history_known:
                request = dialogue.request(replies, params)
                stored = await cache.get(cache_key(plan.spec.provider, request))
            replies_after[prefix] = stored
            plan.calls += 1
            if stored is not None:
                plan.cached += 1
            else:
                tokens = _worst_case(dialogue, turn, params.max_tokens)
                plan.max_tokens += tokens
                plan.max_output += params.max_tokens
                plan.largest_request = max(plan.largest_request, tokens)
        reply = replies_after[prefix]
        if reply is None:
            history_known = False
        elif is_dead_end(reply):
            return
        else:
            replies.append(reply.text)


async def make_plan(
    dialogues: Iterable[Dialogue],
    params: GenerationParams,
    spec_for: Callable[[str, str], ModelSpec],
    cache: CacheStore,
) -> Plan:
    plans: dict[tuple[str, str], ModelPlan] = {}
    seen: dict[tuple[str, str], dict[tuple[object, ...], Completion | None]] = {}
    for dialogue in dialogues:
        ref = (dialogue.provider, dialogue.model)
        if ref not in plans:
            plans[ref] = ModelPlan(spec_for(*ref))
            seen[ref] = {}
        plan = plans[ref]
        resolved, notes = plan.spec.resolve(params)
        plan.notes = notes
        await _add(plan, dialogue, resolved, cache, seen[ref])
    for plan in plans.values():
        tpm = plan.spec.limits.tpm
        if tpm is not None and plan.largest_request > tpm / 2:  # see RateLimiter
            plan.notes.append(
                f"a late turn could need {plan.largest_request} tokens but at most {tpm // 2} "
                "fit the per-minute limit; lower max_tokens"
            )
    return Plan(list(plans.values()))
