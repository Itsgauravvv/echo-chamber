"""Vectors in the database, one per distinct text, embedder and version."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import batched

import numpy as np
from sqlalchemy import Engine, select
from sqlalchemy.dialects.sqlite import insert

from sylab.db.models import Embedding
from sylab.embeddings.embedder import Embedder, TooLongError, Vectors

BATCH = 32  # texts per request; each finished batch is saved
LOOKUP = 500  # hashes per query, well below SQLite's limit on variables
STORED = np.dtype("<f4")


@dataclass(frozen=True)
class Added:
    new: int
    known: int
    too_long: int


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class VectorStore:
    def __init__(self, engine: Engine, embedder: Embedder) -> None:
        self._engine = engine
        self._embedder = embedder
        self._version = embedder.version()

    def load(self, texts: Iterable[str]) -> dict[str, Vectors]:
        """The stored vectors. A text without one is simply not in the result."""
        by_hash = {_hash(text): text for text in texts}
        found: dict[str, Vectors] = {}
        with self._engine.connect() as connection:
            for hashes in batched(by_hash, LOOKUP):
                query = select(Embedding.text_hash, Embedding.vector).where(
                    Embedding.embedder == self._embedder.name,
                    Embedding.version == self._version,
                    Embedding.text_hash.in_(hashes),
                )
                for key, vector in connection.execute(query):
                    found[by_hash[key]] = np.frombuffer(vector, dtype=STORED).astype(np.float32)
        return found

    def add(
        self, texts: Iterable[str], progress: Callable[[int, int], None] | None = None
    ) -> Added:
        """Embed and store what is missing. Safe to stop and repeat."""
        distinct = list(dict.fromkeys(texts))
        known = self.load(distinct)
        missing = [text for text in distinct if text not in known]
        stored = 0
        for number, batch in enumerate(batched(missing, BATCH), start=1):
            for text, vector in self._embed(batch):
                self._save(text, vector)
                stored += 1
            if progress:
                progress(min(number * BATCH, len(missing)), len(missing))
        return Added(stored, len(known), len(missing) - stored)

    def _embed(self, batch: Sequence[str]) -> Iterator[tuple[str, Vectors]]:
        try:
            yield from zip(batch, self._embedder.embed(batch, "document"), strict=True)
        except TooLongError:
            # The error does not say which text it was, so try them one at a time.
            if len(batch) > 1:
                for text in batch:
                    yield from self._embed([text])

    def _save(self, text: str, vector: Vectors) -> None:
        row = insert(Embedding).values(
            text_hash=_hash(text),
            embedder=self._embedder.name,
            version=self._version,
            vector=vector.astype(STORED).tobytes(),
        )
        with self._engine.begin() as connection:
            connection.execute(row.on_conflict_do_nothing())
