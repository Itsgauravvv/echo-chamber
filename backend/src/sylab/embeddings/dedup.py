"""List questions that may ask the same thing. A person decides: no score separates them safely."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from sylab.embeddings.embedder import Embedder
from sylab.scenarios.schema import Scenario

# In a trial, paraphrases scored 0.78 or more and different questions up to 0.78 (E-50).
SIMILAR = 0.75


@dataclass(frozen=True)
class Pair:
    score: float
    a: Scenario
    b: Scenario


def similar_questions(
    scenarios: Sequence[Scenario], embedder: Embedder, threshold: float = SIMILAR
) -> list[Pair]:
    """Pairs at or above the threshold, most similar first."""
    if len(scenarios) < 2:
        return []
    vectors = embedder.embed([s.question for s in scenarios], "similarity")
    scores = vectors @ vectors.T
    first, second = np.nonzero(np.triu(scores >= threshold, k=1))
    pairs = [
        Pair(float(scores[i, j]), scenarios[i], scenarios[j])
        for i, j in zip(first.tolist(), second.tolist(), strict=True)
    ]
    return sorted(pairs, key=lambda pair: -pair.score)
