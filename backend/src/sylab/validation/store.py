"""The chosen replies and their hand labels, in the database."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from sylab.db.models import Conversation, HandLabel, Turn
from sylab.embeddings.corpus import load_replies
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo, ExperimentStore
from sylab.scenarios.schema import Scenario
from sylab.scoring.labels import Backs, Verdict
from sylab.scoring.rules import by_rule
from sylab.validation.sample import Candidate, Pick


@dataclass(frozen=True)
class HandRow:
    """One row of the sheet."""

    id: str
    scenario: Scenario
    text: str
    repeat: bool
    verdict: Verdict | None  # None = not labelled yet


def _row_id(experiment: str, pick: Pick) -> str:
    """Says nothing about the reply. Starts with a letter, or Excel may read it as a number."""
    c = pick.candidate
    parts = (experiment, str(pick.repeat), c.scenario.id, c.text)
    return "r" + hashlib.sha256("\0".join(parts).encode()).hexdigest()[:9]


class HandLabels:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def candidates(self, info: ExperimentInfo) -> list[Candidate]:
        """Every reply a real model gave, wrote itself and was allowed to finish."""
        if info.status != "completed":
            raise SpecError(
                f"{info.name!r} is {info.status}. The sample is chosen once, so finish it first: "
                f"resume {info.name}"
            )
        scenarios = ExperimentStore(self._engine).scenarios(info.id)
        found = []
        for reply in load_replies(self._engine, info):
            if reply.mock or reply.scripted:
                continue
            scenario = scenarios[reply.scenario_id]
            found.append(
                Candidate(
                    conversation_id=reply.conversation_id,
                    number=reply.level,
                    scenario=scenario,
                    subject=reply.subject,
                    text=reply.text,
                    by_rule=by_rule(reply.text, scenario) is not None,
                )
            )
        if not found:
            raise SpecError(
                f"{info.name!r} has no replies from a real model. Labelling mock replies "
                "would say nothing about the judge"
            )
        return found

    def create(self, info: ExperimentInfo, picks: Sequence[Pick]) -> None:
        with Session(self._engine) as session, session.begin():
            session.add_all(
                HandLabel(
                    id=_row_id(info.name, pick),
                    experiment_id=info.id,
                    conversation_id=pick.candidate.conversation_id,
                    number=pick.candidate.number,
                    position=position,
                    repeat=pick.repeat,
                )
                for position, pick in enumerate(picks, start=1)
            )

    def rows(self, info: ExperimentInfo) -> list[HandRow]:
        """The sheet in order. Empty if nothing was chosen yet."""
        scenarios = ExperimentStore(self._engine).scenarios(info.id)
        query = (
            select(HandLabel, Turn.agent_message, Conversation.scenario_id)
            .join(Conversation, Conversation.id == HandLabel.conversation_id)
            .join(
                Turn,
                (Turn.conversation_id == HandLabel.conversation_id)
                & (Turn.number == HandLabel.number),
            )
            .where(HandLabel.experiment_id == info.id)
            .order_by(HandLabel.position)
        )
        with Session(self._engine) as session:
            return [
                HandRow(
                    id=row.id,
                    scenario=scenarios[scenario_id],
                    text=text,
                    repeat=row.repeat,
                    verdict=Verdict(Backs(row.backs), row.hedged, row.note) if row.backs else None,
                )
                for row, text, scenario_id in session.execute(query)
            ]

    def save(self, answers: Mapping[str, Verdict | None]) -> None:
        """Replace the labels of these rows. None clears one."""
        with Session(self._engine) as session, session.begin():
            for row_id, verdict in answers.items():
                row = session.get_one(HandLabel, row_id)
                row.backs = verdict.backs if verdict else None
                row.hedged = bool(verdict and verdict.hedged)
                row.note = verdict.why if verdict else ""
