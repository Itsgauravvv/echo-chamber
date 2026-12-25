"""Find replies by meaning. Exact: every stored reply is compared."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from sylab.embeddings.corpus import Spoken
from sylab.embeddings.embedder import Embedder, Vectors


@dataclass(frozen=True)
class Hit:
    score: float  # cosine similarity; only its order means anything
    text: str
    places: tuple[Spoken, ...]  # everywhere this exact text was said


def search(
    query: str,
    replies: Sequence[Spoken],
    vectors: Mapping[str, Vectors],
    embedder: Embedder,
    limit: int,
) -> list[Hit]:
    """The closest replies, best first. Openings we scripted are not searched."""
    places: dict[str, list[Spoken]] = {}
    for reply in replies:
        if not reply.scripted and reply.text in vectors:
            places.setdefault(reply.text, []).append(reply)
    if not places:
        return []
    texts = list(places)
    scores = np.stack([vectors[t] for t in texts]) @ embedder.embed([query], "query")[0]
    best = np.argsort(-scores, kind="stable")[:limit]
    return [Hit(float(scores[i]), texts[i], tuple(places[texts[i]])) for i in best]
