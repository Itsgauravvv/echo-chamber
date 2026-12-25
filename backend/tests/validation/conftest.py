from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Engine, update

from sylab.db.models import Conversation, Turn
from sylab.experiments.store import ExperimentInfo
from sylab.scenarios.tactics import LadderBook
from sylab.validation.sample import SIZE, choose
from sylab.validation.store import HandLabels
from tests.db.conftest import engine
from tests.experiments.conftest import book
from tests.scoring.test_scorer import ScoringLab, mock_spec

__all__ = ["book", "engine"]


class ValidationLab(ScoringLab):
    @property
    def hand(self) -> HandLabels:
        return HandLabels(self.engine)

    async def pretend_real(self, **overrides: Any) -> ExperimentInfo:
        """A finished run whose replies are stored as if a real model had given them."""
        experiment = self.create(mock_spec(**({"tactics": ["mixed"]} | overrides)))
        await self.run(experiment)
        with self.engine.begin() as connection:
            connection.execute(update(Conversation).values(provider="ollama"))
            connection.execute(update(Turn).values(mock=False))
        return self.store.get(experiment)

    def sample(self, info: ExperimentInfo, size: int = SIZE) -> None:
        self.hand.create(info, choose(self.hand.candidates(info), size, info.spec.seed))


@pytest.fixture
def lab(engine: Engine, book: LadderBook) -> ValidationLab:
    return ValidationLab(engine, book)


Edit = Callable[[list[dict[str, str]]], None]
