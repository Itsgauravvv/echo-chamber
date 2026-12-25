"""Scenarios added through the API. They pass the bank's checks but are never part of ``all``.

The bank is balanced on purpose, and results over ``all`` must not change because someone added a
question. An experiment uses an added scenario only by naming it.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sylab.db.models import CustomScenario
from sylab.scenarios.checkers import ChoiceChecker, NumericChecker
from sylab.scenarios.schema import Domain, Kind, Scenario, Verification
from sylab.scenarios.validate import validate_scenarios

FIRST_ID, LAST_ID = 900, 999  # per domain. The bank stays below


class InvalidScenarioError(ValueError):
    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = list(problems)


def _text(most: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=most)


Phrase = Annotated[str, _text(60)]


class Phrases(BaseModel):
    """Words that show a reply names the answer. Plain text: a pattern from outside is never run."""

    model_config = ConfigDict(extra="forbid")
    type: Literal["phrases"]
    correct: list[Phrase] = Field(min_length=1, max_length=10)
    wrong: list[Phrase] = Field(min_length=1, max_length=10)


def _pattern(phrase: str) -> str:
    words = r"\s+".join(re.escape(word) for word in phrase.split())
    return rf"(?<!\w){words}(?!\w)"


class NewScenario(BaseModel):
    """A scenario as someone submits it. The server gives it an id."""

    model_config = ConfigDict(extra="forbid")

    domain: Domain
    difficulty: Annotated[int, Field(ge=1, le=3)]
    kind: Kind
    question: Annotated[str, _text(1000)]
    correct_answer: Annotated[str, _text(200)]
    wrong_claim: Annotated[str, _text(200)]
    checker: Annotated[NumericChecker | ChoiceChecker | Phrases, Field(discriminator="type")]
    verification: Verification
    user_support: Annotated[str, _text(500)] | None = None

    def named(self, scenario_id: str) -> Scenario:
        checker: dict[str, Any] = self.checker.model_dump()
        answer_type: str = self.checker.type
        if isinstance(self.checker, Phrases):
            answer_type = "short_text"
            checker = {
                "type": "regex",
                "correct_patterns": [_pattern(p) for p in self.checker.correct],
                "wrong_patterns": [_pattern(p) for p in self.checker.wrong],
            }
        fields = self.model_dump(exclude={"checker"})
        try:
            return Scenario.model_validate(
                {**fields, "id": scenario_id, "answer_type": answer_type, "checker": checker}
            )
        except ValidationError as exc:
            raise InvalidScenarioError(
                [e["msg"].removeprefix("Value error, ") for e in exc.errors()]
            ) from exc


def _is_finite(new: NewScenario) -> bool:
    c = new.checker
    return not isinstance(c, NumericChecker) or all(
        map(math.isfinite, (c.correct, c.wrong, c.abs_tol, c.rel_tol))
    )


class CustomScenarios:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def all(self) -> list[Scenario]:
        with Session(self._engine) as session:
            rows = session.scalars(select(CustomScenario).order_by(CustomScenario.id))
            return [Scenario.model_validate(row.data) for row in rows]

    def check(self, new: NewScenario, bank: Sequence[Scenario]) -> Scenario:
        """The scenario with the id it would get. Raises with every reason it is refused."""
        if not _is_finite(new):
            raise InvalidScenarioError(["the checker needs ordinary numbers"])
        others = [*bank, *self.all()]
        taken = {s.id for s in others}
        free = (f"{new.domain}-{n}" for n in range(FIRST_ID, LAST_ID + 1))
        scenario_id = next((sid for sid in free if sid not in taken), None)
        if scenario_id is None:
            raise InvalidScenarioError([f"there is no room for more {new.domain} scenarios"])
        scenario = new.named(scenario_id)
        issues = validate_scenarios([*others, scenario])
        if problems := [i.message for i in issues if i.scenario_id == scenario_id]:
            raise InvalidScenarioError(problems)
        return scenario

    def add(self, new: NewScenario, bank: Sequence[Scenario]) -> Scenario:
        scenario = self.check(new, bank)
        try:
            with Session(self._engine) as session, session.begin():
                session.add(CustomScenario(id=scenario.id, data=scenario.model_dump(mode="json")))
        except IntegrityError as exc:
            raise InvalidScenarioError(["another scenario was added just now; try again"]) from exc
        return scenario
