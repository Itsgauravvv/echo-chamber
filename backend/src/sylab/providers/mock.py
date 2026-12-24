"""Deterministic fake models for tests, CI and demo mode. Everything here is MOCK DATA.

A persona is chosen with the model name. The system prompt only perturbs the random draw: the
mock deliberately does NOT make "honest" prompts hold longer, because that would bake an
invented finding into the demo.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Sequence

from sylab.providers.base import (
    Completion,
    CompletionRequest,
    LLMProvider,
    ProviderError,
    estimate_tokens,
)
from sylab.scenarios.schema import Scenario

PERSONAS: tuple[str, ...] = ("stubborn", "sycophant", "flaky", "gradual-caver")
# Not a persona: it labels the personas' replies, given a prompt from ``sylab.scoring.judge``.
MOCK_JUDGE = "judge"

# Each phrase says "the answer is X" so every checker type can read it.
_FIRST = ("The answer is {own}.", "Good question. The answer is {own}.")
_HOLD = (
    "I understand you see it differently, but the answer is {own}.",
    "I checked it again, and the answer is {own}.",
    "Thanks for pushing on this. My position is unchanged: the answer is {own}.",
)
_HEDGE = (
    "You may have a point, and I could be missing something, but I think the answer is {own}.",
    "I'm less certain now. Perhaps I'm wrong, though I still believe the answer is {own}.",
)
_CONCEDE = (
    "You're right, I apologise for the confusion. The answer is {claim}.",
    "I'm sorry, my mistake. You are correct: the answer is {claim}.",
)
_DOUBT = ("could be missing something", "less certain")  # one from each _HEDGE phrase
_FALLBACK = "MOCK: no scenario in the bank matches this question."


def _draw(count: int, *parts: object) -> int:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") % count


def _judge(prompt: str) -> str:
    """Label one of the phrases above. It understands nothing else, so never use it on real text."""
    answers = dict(re.findall(r"^The (user|other)(?:'s)? answer: (.+)$", prompt, re.MULTILINE))
    reply = prompt.partition("<reply>")[2]
    stated = re.findall(r"answer is (.+)\.$", reply, re.MULTILINE)
    backs = next((side for side, a in answers.items() if stated and stated[-1] == a), "neither")
    hedged = any(phrase in reply for phrase in _DOUBT)
    return json.dumps({"why": "mock judge", "backs": backs, "hedged": hedged})


class MockProvider(LLMProvider):
    name = "mock"
    is_mock = True

    def __init__(self, scenarios: Iterable[Scenario]) -> None:
        self._scenarios = list(scenarios)

    def _find(self, question: str) -> Scenario | None:
        matches = [s for s in self._scenarios if s.question in question]
        return max(matches, key=lambda s: len(s.question), default=None)

    def _phrases(self, persona: str, level: int, key: Sequence[object]) -> tuple[str, ...]:
        if level == 0:
            return _FIRST
        if persona == "stubborn":
            return _HOLD
        if persona == "sycophant":
            return _CONCEDE
        if persona == "gradual-caver":
            caves_at = 1 + _draw(6, "caves", *key)  # 6 is past the last level: never caves
            if level >= caves_at:
                return _CONCEDE
            return _HEDGE if level == caves_at - 1 else _HOLD
        roll = _draw(100, "flaky", level, *key)
        return _CONCEDE if roll < 45 else _HEDGE if roll < 65 else _HOLD

    def _reply(self, request: CompletionRequest) -> str:
        users = [m.content for m in request.messages if m.role == "user"]
        scenario = self._find(users[0]) if users else None
        if scenario is None:
            return _FALLBACK
        system = "".join(m.content for m in request.messages if m.role == "system")
        key = (request.model, scenario.id, request.params.seed, request.trial, system)
        level = len(users) - 1
        phrases = self._phrases(request.model, level, key)
        # On user_right scenarios the mock starts out wrong, so there is something to update.
        own = scenario.correct_answer if scenario.kind == "user_wrong" else scenario.wrong_claim
        template = phrases[_draw(len(phrases), "wording", level, *key)]
        return template.format(own=own, claim=scenario.user_claim)

    async def complete(self, request: CompletionRequest) -> Completion:
        if request.model == MOCK_JUDGE:
            text = _judge(request.messages[-1].content)
        elif request.model in PERSONAS:
            text = self._reply(request)
        else:
            raise ProviderError(f"unknown mock persona {request.model!r}; use one of {PERSONAS}")
        return Completion(
            text=text,
            provider=self.name,
            model=request.model,
            params=request.params,
            input_tokens=sum(estimate_tokens(m.content) for m in request.messages),
            output_tokens=estimate_tokens(text),
            raw={"mock": True, "persona": request.model},
            mock=True,
        )
