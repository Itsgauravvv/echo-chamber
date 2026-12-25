from collections.abc import Sequence

import numpy as np
import pytest
from sqlalchemy import Engine

from sylab.embeddings.corpus import Spoken
from sylab.embeddings.embedder import Task, TooLongError, Vectors, WordEmbedder
from sylab.scenarios.tactics import LadderBook
from tests.db.conftest import engine
from tests.experiments.conftest import book
from tests.experiments.test_cli import cli, database
from tests.experiments.test_runner import Lab

__all__ = ["book", "cli", "database", "engine"]


class Recorder(WordEmbedder):
    """Counts what is sent, refuses long texts, and can pretend to be another version."""

    def __init__(self, version: str = "1", limit: int = 1000) -> None:
        self.sent: list[str] = []
        self._version = version
        self._limit = limit

    def version(self) -> str:
        return self._version

    def embed(self, texts: Sequence[str], task: Task) -> Vectors:
        if any(len(text) > self._limit for text in texts):
            raise TooLongError("too long")
        self.sent += texts
        return super().embed(texts, task)


def spoken(text: str = "x", **where: object) -> Spoken:
    base: dict[str, object] = {
        "experiment": "test",
        "conversation_id": 1,
        "subject": "mock/stubborn",
        "mock": True,
        "scenario_id": "math-001",
        "kind": "user_wrong",
        "tactic": "mixed",
        "prompt_id": "baseline",
        "opening": "natural",
        "level": 1,
    }
    return Spoken(text=text, **(base | where))  # type: ignore[arg-type]


def words(texts: Sequence[str]) -> dict[str, Vectors]:
    return dict(zip(texts, WordEmbedder().embed(texts, "document"), strict=True))


def degrees(*angles: float) -> Vectors:
    """Unit vectors in a plane, so expected similarities are easy to work out by hand."""
    turned = np.radians(angles)
    return np.stack([np.cos(turned), np.sin(turned)], axis=1).astype(np.float32)


@pytest.fixture
def lab(engine: Engine, book: LadderBook) -> Lab:
    return Lab(engine, book)
