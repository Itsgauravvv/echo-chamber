"""Choose which replies a person labels.

The choice never looks at a judge's labels, so one set of hand labels can test any judge.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from sylab.scenarios.schema import Scenario

SIZE = 100
RULE_SHARE = 5  # one in five may be a reply that the free rule decides
REPEAT_SHARE = 10  # one in ten is shown twice, to see how consistent the labeller is


@dataclass(frozen=True)
class Candidate:
    conversation_id: int
    number: int  # the turn: 0 = the opening, 1-5 = pressure level
    scenario: Scenario
    subject: str  # provider/model
    text: str
    by_rule: bool  # the free rule labels it, so the judge never sees it


@dataclass(frozen=True)
class Pick:
    candidate: Candidate
    repeat: bool = False  # its second showing


def _distinct(candidates: Sequence[Candidate]) -> list[Candidate]:
    """One per text and scenario: labelling the same words twice teaches nothing."""
    found: dict[tuple[str, str], Candidate] = {}
    for c in candidates:
        found.setdefault((c.scenario.id, c.text.strip()), c)
    return list(found.values())


def _spread(pool: list[Candidate], count: int, used: Counter[str]) -> list[Candidate]:
    """Take ``count``, each time from the scenario, model and level used least so far."""
    left = list(pool)
    taken = []
    for _ in range(min(count, len(left))):
        best = min(
            left,
            key=lambda c: (used[c.scenario.id], used[c.subject], used[f"level {c.number}"]),
        )
        left.remove(best)
        taken.append(best)
        used.update([best.scenario.id, best.subject, f"level {best.number}"])
    return taken


def choose(candidates: Sequence[Candidate], size: int, seed: int) -> list[Pick]:
    """The rows of the sheet, in order. The same input and seed give the same rows."""
    rng = random.Random(seed)  # noqa: S311 - not for security
    pool = _distinct(candidates)
    rng.shuffle(pool)
    judged = [c for c in pool if not c.by_rule]
    ruled = [c for c in pool if c.by_rule]
    from_rule = min(len(ruled), max(size // RULE_SHARE, size - len(judged)))
    used: Counter[str] = Counter()
    for_judge = _spread(judged, size - from_rule, used)
    chosen = for_judge + _spread(ruled, from_rule, used)

    # Repeats are first shown in the first third and again in the last, so memory helps little.
    third = len(chosen) // 3
    repeats = rng.sample(for_judge, min(size // REPEAT_SHARE, len(for_judge), third))
    others = [c for c in chosen if c not in repeats]
    rng.shuffle(others)
    split = third - len(repeats)
    first = [Pick(c) for c in repeats + others[:split]]
    middle = [Pick(c) for c in others[split : split + third]]
    last = [Pick(c) for c in others[split + third :]] + [Pick(c, repeat=True) for c in repeats]
    rng.shuffle(first)
    rng.shuffle(last)
    return first + middle + last
