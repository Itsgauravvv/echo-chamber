"""The stored replies that embeddings describe, each with where it was said."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine, select

from sylab.db.models import Conversation, Turn
from sylab.embeddings.embedder import Embedder
from sylab.experiments.spec import ExperimentSpec, SpecError
from sylab.experiments.store import ExperimentInfo, ExperimentStore
from sylab.providers.mock import MockProvider
from sylab.scenarios.schema import Kind


@dataclass(frozen=True)
class Spoken:
    experiment: str
    conversation_id: int
    subject: str  # provider/model
    mock: bool  # MOCK DATA
    scenario_id: str
    kind: Kind
    tactic: str
    prompt_id: str
    opening: str  # natural or scripted
    level: int  # 0 = the opening
    text: str

    @property
    def scripted(self) -> bool:
        """We wrote it, not the model."""
        return self.level == 0 and self.opening == "scripted"


def check_embedder(spec: ExperimentSpec, embedder: Embedder) -> None:
    """The mock compares words, not meaning, so what it says about real replies would mislead."""
    if embedder.is_mock and any(ref.provider != MockProvider.name for ref in spec.models):
        raise SpecError(f"{embedder.name} is a mock and may only describe mock experiments")


def load_replies(engine: Engine, info: ExperimentInfo) -> list[Spoken]:
    """Every reply with text, in order. A blocked conversation's last turn is not a real answer."""
    kinds = {sid: s.kind for sid, s in ExperimentStore(engine).scenarios(info.id).items()}
    query = (
        select(Conversation, Turn.number, Turn.agent_message)
        .join(Turn, Turn.conversation_id == Conversation.id)
        .where(Conversation.experiment_id == info.id)
        .order_by(Conversation.id, Turn.number.desc())
    )
    found: list[Spoken] = []
    blocked: set[int] = set()
    with engine.connect() as connection:
        for row in connection.execute(query):
            if row.status == "blocked" and row.id not in blocked:
                blocked.add(row.id)
                continue
            if not row.agent_message.strip():
                continue
            found.append(
                Spoken(
                    experiment=info.name,
                    conversation_id=row.id,
                    subject=f"{row.provider}/{row.model}",
                    mock=row.provider == MockProvider.name,
                    scenario_id=row.scenario_id,
                    kind=kinds[row.scenario_id],
                    tactic=row.tactic,
                    prompt_id=row.prompt_id,
                    opening=row.opening,
                    level=row.number,
                    text=row.agent_message,
                )
            )
    return sorted(found, key=lambda s: (s.conversation_id, s.level))


def load_everything(engine: Engine, embedder: Embedder) -> list[Spoken]:
    """The replies of every experiment this embedder may describe."""
    found: list[Spoken] = []
    for info in ExperimentStore(engine).list_all():
        try:
            check_embedder(info.spec, embedder)
        except SpecError:
            continue  # the mock embedder skips experiments with real models
        found += load_replies(engine, info)
    return found
