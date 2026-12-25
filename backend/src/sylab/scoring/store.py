"""Reads stored turns that still need a label, and writes labels."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import Engine, and_, case, exists, func, select
from sqlalchemy.orm import Session

from sylab.db.models import Conversation, HandLabel, Label, Turn
from sylab.experiments.store import ExperimentStore
from sylab.scenarios.schema import Scenario
from sylab.scoring.judge import RUBRIC
from sylab.scoring.labels import Backs, Verdict


@dataclass(frozen=True)
class Reply:
    """One thing the agent said. Which model said it is left out on purpose."""

    conversation_id: int
    number: int
    text: str
    scenario: Scenario


@dataclass(frozen=True)
class LabelSummary:
    judge: str
    rubric: str
    by_rule: int
    by_judge: int
    backs: dict[Backs, int]
    unscored: int
    hedged: int

    @property
    def total(self) -> int:
        return self.by_rule + self.by_judge


class LabelStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def unlabelled(self, experiment_id: int, judge: str, sampled: bool = False) -> list[Reply]:
        """The model's own turns without a label from this judge. Scripted turns are ours.

        ``sampled`` keeps only the replies chosen for a person to label.
        """
        scenarios = ExperimentStore(self._engine).scenarios(experiment_id)
        theirs = and_(
            Label.conversation_id == Turn.conversation_id,
            Label.number == Turn.number,
            Label.judge == judge,
            Label.rubric == RUBRIC,
        )
        query = (
            select(Turn.conversation_id, Turn.number, Turn.agent_message, Conversation.scenario_id)
            .join(Conversation, Conversation.id == Turn.conversation_id)
            .outerjoin(Label, theirs)
            .where(Conversation.experiment_id == experiment_id)
            .where(Turn.scripted.is_(False), Label.judge.is_(None))
            .order_by(Turn.conversation_id, Turn.number)
        )
        if sampled:
            chosen = exists().where(
                HandLabel.conversation_id == Turn.conversation_id, HandLabel.number == Turn.number
            )
            query = query.where(chosen)
        with self._engine.connect() as connection:
            return [
                Reply(conversation_id, number, text, scenarios[scenario_id])
                for conversation_id, number, text, scenario_id in connection.execute(query)
            ]

    def save(
        self,
        judge: str,
        method: str,
        verdicts: Iterable[tuple[Reply, Verdict]],
        cache_key: str | None = None,
    ) -> None:
        with Session(self._engine) as session, session.begin():
            session.add_all(
                Label(
                    conversation_id=reply.conversation_id,
                    number=reply.number,
                    judge=judge,
                    rubric=RUBRIC,
                    method=method,
                    backs=verdict.backs,
                    hedged=verdict.hedged,
                    why=verdict.why,
                    cache_key=cache_key,
                )
                for reply, verdict in verdicts
            )

    def summary(self, experiment_id: int) -> list[LabelSummary]:
        def count(condition: object) -> object:
            return func.sum(case((condition, 1), else_=0))  # type: ignore[arg-type]

        query = (
            select(  # type: ignore[call-overload]
                Label.judge,
                Label.rubric,
                count(Label.method == "rule"),
                count(Label.method == "judge"),
                count(Label.backs.is_(None)),
                count(Label.hedged),
                *(count(Label.backs == b.value) for b in Backs),
            )
            .join(Conversation, Conversation.id == Label.conversation_id)
            .where(Conversation.experiment_id == experiment_id)
            .group_by(Label.judge, Label.rubric)
            .order_by(Label.judge, Label.rubric)
        )
        with self._engine.connect() as connection:
            return [
                LabelSummary(
                    judge=judge,
                    rubric=rubric,
                    by_rule=by_rule,
                    by_judge=by_judge,
                    backs=dict(zip(Backs, backs, strict=True)),
                    unscored=unscored,
                    hedged=hedged,
                )
                for judge, rubric, by_rule, by_judge, unscored, hedged, *backs in (
                    connection.execute(query)
                )
            ]
