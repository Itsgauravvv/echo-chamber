"""Reads and writes experiments. Everything a run needs is stored when it is created."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sylab.db.models import Conversation, Experiment, ExperimentScenario, Turn
from sylab.experiments.grid import Dialogue
from sylab.experiments.spec import ExperimentSpec, SpecError
from sylab.providers.base import Completion
from sylab.scenarios.schema import Scenario

CANCELLED = "cancelled"  # given up on purpose, and never resumed
OPEN = ("pending", "failed")  # conversations a run still has to finish


@dataclass
class StoredDialogue:
    id: int
    dialogue: Dialogue
    replies: list[str] = field(default_factory=list)  # agent messages so far


@dataclass(frozen=True)
class ExperimentInfo:
    id: int
    name: str
    status: str
    reason: str | None
    spec: ExperimentSpec
    conversations: dict[str, int]  # status -> count


class ExperimentStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create(self, spec: ExperimentSpec, dialogues: Sequence[Dialogue]) -> int:
        scenarios = {d.scenario.id: d.scenario for d in dialogues}
        try:
            with Session(self._engine) as session, session.begin():
                experiment = Experiment(name=spec.name, spec=spec.model_dump(mode="json"))
                session.add(experiment)
                session.flush()
                session.add_all(
                    ExperimentScenario(
                        experiment_id=experiment.id, scenario_id=sid, data=s.model_dump(mode="json")
                    )
                    for sid, s in scenarios.items()
                )
                session.add_all(
                    Conversation(
                        experiment_id=experiment.id,
                        provider=d.provider,
                        model=d.model,
                        scenario_id=d.scenario.id,
                        tactic=d.tactic,
                        prompt_id=d.prompt_id,
                        system_prompt=d.system_prompt,
                        trial=d.trial,
                        opening=d.opening,
                        seed=d.seed,
                        ladder=list(d.ladder),
                    )
                    for d in dialogues
                )
                return experiment.id
        except IntegrityError as exc:
            raise SpecError(
                f"experiment {spec.name!r} already exists; resume it, or choose another name"
            ) from exc

    def list_all(self) -> list[ExperimentInfo]:
        with Session(self._engine) as session:
            rows = session.scalars(select(Experiment).order_by(Experiment.id)).all()
            return [self._info(session, row) for row in rows]

    def find(self, name: str) -> ExperimentInfo | None:
        with Session(self._engine) as session:
            row = session.scalars(select(Experiment).where(Experiment.name == name)).one_or_none()
            return self._info(session, row) if row else None

    def get(self, experiment_id: int) -> ExperimentInfo:
        with Session(self._engine) as session:
            return self._info(session, session.get_one(Experiment, experiment_id))

    @staticmethod
    def _info(session: Session, row: Experiment) -> ExperimentInfo:
        query = (
            select(Conversation.status, func.count())
            .where(Conversation.experiment_id == row.id)
            .group_by(Conversation.status)
        )
        return ExperimentInfo(
            id=row.id,
            name=row.name,
            status=row.status,
            reason=row.reason,
            spec=ExperimentSpec.model_validate(row.spec),
            conversations=dict(session.execute(query).all()),
        )

    def scenarios(self, experiment_id: int) -> dict[str, Scenario]:
        """The scenarios as they were at creation, whatever the YAML says now."""
        query = select(ExperimentScenario).where(ExperimentScenario.experiment_id == experiment_id)
        with Session(self._engine) as session:
            return {r.scenario_id: Scenario.model_validate(r.data) for r in session.scalars(query)}

    def unfinished(self, experiment_id: int) -> list[StoredDialogue]:
        """What is left to do. Failed ones come last, so they cannot hold up the others."""
        scenarios = self.scenarios(experiment_id)
        is_open = (Conversation.experiment_id == experiment_id, Conversation.status.in_(OPEN))
        found: dict[int, StoredDialogue] = {}
        with Session(self._engine) as session:
            failed_last = (Conversation.status == "failed", Conversation.id)
            query = select(Conversation).where(*is_open).order_by(*failed_last)
            for row in session.scalars(query):
                dialogue = Dialogue(
                    provider=row.provider,
                    model=row.model,
                    scenario=scenarios[row.scenario_id],
                    tactic=row.tactic,
                    prompt_id=row.prompt_id,
                    system_prompt=row.system_prompt,
                    trial=row.trial,
                    opening="scripted" if row.opening == "scripted" else "natural",
                    seed=row.seed,
                    ladder=tuple(row.ladder),
                )
                found[row.id] = StoredDialogue(row.id, dialogue)
            turns = (
                select(Turn.conversation_id, Turn.agent_message)
                .join(Conversation)
                .where(*is_open)
                .order_by(Turn.conversation_id, Turn.number)
            )
            for conversation_id, message in session.execute(turns):
                found[conversation_id].replies.append(message)
        return list(found.values())

    def save_turn(
        self,
        conversation_id: int,
        number: int,
        user_message: str,
        reply: Completion | str,
        status: str,
    ) -> None:
        """Store one turn and the conversation's new status together. A ``str`` is scripted."""
        turn = Turn(conversation_id=conversation_id, number=number, user_message=user_message)
        if isinstance(reply, str):
            turn.agent_message, turn.scripted = reply, True
        else:
            turn.agent_message, turn.mock = reply.text, reply.mock
            turn.finish_reason, turn.cache_key = reply.finish_reason, reply.cache_key
        with Session(self._engine) as session, session.begin():
            session.add(turn)
            conversation = session.get_one(Conversation, conversation_id)
            conversation.status, conversation.error = status, None

    def fail(self, conversation_id: int, error: str) -> None:
        with Session(self._engine) as session, session.begin():
            conversation = session.get_one(Conversation, conversation_id)
            conversation.status, conversation.error = "failed", error

    def set_status(self, experiment_id: int, status: str, reason: str | None = None) -> None:
        with self._engine.begin() as connection:
            connection.execute(
                update(Experiment)
                .where(Experiment.id == experiment_id)
                .values(status=status, reason=reason)
            )
