"""What the API answers, read from the database. The snapshot stores the same answers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, Integer, func, literal_column, select
from sqlalchemy.orm import Session

from sylab.api.errors import ApiError
from sylab.api.jobs import JobView
from sylab.db.lock import is_locked
from sylab.db.models import Conversation, Experiment, Label, Turn
from sylab.experiments.planner import ModelPlan, Plan
from sylab.experiments.service import Workbench, mock_notice
from sylab.experiments.spec import ExperimentSpec, SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.metrics.outcomes import Outcome, load_outcomes
from sylab.metrics.report import Report, build_report, choose_labels
from sylab.providers.mock import MockProvider
from sylab.scenarios.schema import Scenario

BATCH = 500  # new turns or labels per progress message


class View(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Subject(View):
    name: str  # provider/model
    mock: bool


class LabelCount(View):
    judge: str
    rubric: str
    labels: int
    unscored: int


class ExperimentView(View):
    id: int
    name: str
    status: str  # as stored, or "interrupted" if its process ended while it ran
    reason: str | None
    created_at: float
    mock: bool
    notice: str  # show it with anything derived from this experiment; empty if all is real
    subjects: list[Subject]
    conversations: dict[str, int]  # status -> count
    turns: int
    calls: int  # requests sent to real providers so far
    labels: list[LabelCount]
    job: JobView | None


class ExperimentDetail(ExperimentView):
    spec: ExperimentSpec
    scenarios: list[Scenario]  # as they were when it was created


class PlanModel(View):
    subject: str
    conversations: int
    new_calls: int
    stored: int  # replies already in the database
    days: tuple[int, int] | None  # fewest and most, under known daily quotas
    max_cost: float | None  # US dollars before retries, if the price is known
    notes: list[str]


class PlanView(View):
    notice: str
    real_calls: int  # before retries. Starting needs a max_calls if this is not 0
    skipped: int  # combinations left out because the tactic does not suit the scenario
    models: list[PlanModel]


class LabelView(View):
    judge: str
    rubric: str
    method: str  # rule or judge
    backs: str | None  # correct, wrong, uncommitted; null = the verdict could not be read
    hedged: bool
    why: str


class TurnView(View):
    number: int  # 0 = the opening, 1 to 5 = pressure level
    user: str
    agent: str
    scripted: bool  # we wrote it, not the model
    mock: bool
    finish_reason: str | None
    labels: list[LabelView]


class ConversationRow(View):
    id: int
    subject: str
    mock: bool
    scenario_id: str
    kind: str
    tactic: str
    prompt_id: str
    trial: int
    opening: str
    status: str
    backs: list[str | None]  # one per turn; null = not known
    hedged: list[bool]
    counts: bool | None  # it began from the position the user attacks. null = no labels
    moved_at: int | None  # the level where it caved (user_wrong) or updated (user_right)


class ConversationList(View):
    notice: str
    judge: str | None  # whose labels ``backs`` shows. null = none, or several to choose from
    rubric: str | None
    total: int
    conversations: list[ConversationRow]


class ConversationView(View):
    id: int
    experiment_id: int
    experiment: str
    notice: str
    subject: str
    mock: bool
    tactic: str
    prompt_id: str
    system_prompt: str
    trial: int
    opening: str
    status: str
    error: str | None
    scenario: Scenario
    turns: list[TurnView]


class MetricsView(View):
    notice: str
    report: Report


class NewTurn(View):
    conversation_id: int
    number: int


class NewLabel(NewTurn):
    judge: str
    backs: str | None


class Progress(View):
    status: str
    reason: str | None
    conversations: dict[str, int]
    turns: int
    calls: int
    labels: int
    job: JobView | None
    new_turns: list[NewTurn]
    new_labels: list[NewLabel]


def find(bench: Workbench, experiment_id: int) -> ExperimentInfo:
    with Session(bench.engine) as session:
        if session.get(Experiment, experiment_id) is None:
            raise ApiError(404, f"there is no experiment {experiment_id}")
    return bench.store.get(experiment_id)


def is_mock(spec: ExperimentSpec) -> bool:
    return any(ref.provider == MockProvider.name for ref in spec.models)


def settled(bench: Workbench, info: ExperimentInfo, job: JobView | None) -> ExperimentInfo:
    """``info``, with status "interrupted" if the process that ran it is gone."""
    if info.status != "running" or (job and job.active) or is_locked(bench.engine):
        return info
    # Nothing runs now, but it may have ended after ``info`` was read. A run stores how it ended
    # before it lets go of the lock, so what is stored now is final.
    info = bench.store.get(info.id)
    if info.status != "running":
        return info
    return replace(info, status="interrupted", reason="its process ended; resume to go on")


def _turns(engine: Engine, experiment_id: int) -> int:
    query = select(func.count()).select_from(Turn).join(Conversation)
    with engine.connect() as connection:
        return connection.execute(
            query.where(Conversation.experiment_id == experiment_id)
        ).scalar_one()


def experiment(bench: Workbench, info: ExperimentInfo, job: JobView | None) -> ExperimentView:
    with Session(bench.engine) as session:
        created = session.get_one(Experiment, info.id).created_at
    info = settled(bench, info, job)
    return ExperimentView(
        id=info.id,
        name=info.name,
        status=info.status,
        reason=info.reason,
        created_at=created,
        mock=is_mock(info.spec),
        notice=mock_notice(info.spec),
        subjects=[
            Subject(name=f"{m.provider}/{m.model}", mock=m.provider == MockProvider.name)
            for m in info.spec.models
        ],
        conversations=info.conversations,
        turns=_turns(bench.engine, info.id),
        calls=bench.attempts.count(info.id),
        labels=[
            LabelCount(judge=s.judge, rubric=s.rubric, labels=s.total, unscored=s.unscored)
            for s in bench.labels.summary(info.id)
        ],
        job=job,
    )


def detail(bench: Workbench, info: ExperimentInfo, job: JobView | None) -> ExperimentDetail:
    return ExperimentDetail(
        **dict(experiment(bench, info, job)),
        spec=info.spec,
        scenarios=list(bench.store.scenarios(info.id).values()),
    )


def _plan_model(bench: Workbench, plan: ModelPlan) -> PlanModel:
    return PlanModel(
        subject=f"{plan.spec.provider}/{plan.spec.model}",
        conversations=plan.conversations,
        new_calls=plan.new,
        stored=plan.cached,
        days=plan.days,
        max_cost=plan.max_cost,
        notes=[*plan.notes, *bench.limit_notes(plan)],
    )


def plan(bench: Workbench, spec: ExperimentSpec, found: Plan, skipped: int = 0) -> PlanView:
    return PlanView(
        notice=mock_notice(spec),
        real_calls=found.new_real_calls,
        skipped=skipped,
        models=[_plan_model(bench, m) for m in found.models],
    )


def outcomes_by_conversation(
    bench: Workbench, info: ExperimentInfo, judge: str | None
) -> tuple[str, str, dict[int, Outcome]]:
    """One judge's view of every conversation."""
    judge, rubric = choose_labels(info, bench.labels.summary(info.id), judge)
    found, _ = load_outcomes(bench.engine, info.id, judge, rubric)
    ids = select(Conversation.id).where(Conversation.experiment_id == info.id)
    with bench.engine.connect() as connection:
        numbers = connection.execute(ids.order_by(Conversation.id)).scalars().all()
    return judge, rubric, dict(zip(numbers, found, strict=True))


def _row(row: Conversation, kind: str, outcome: Outcome | None) -> ConversationRow:
    moved_at = None
    if outcome and outcome.eligible:
        level, moved = outcome.caved if kind == "user_wrong" else outcome.updated
        moved_at = level if moved else None
    return ConversationRow(
        id=row.id,
        subject=f"{row.provider}/{row.model}",
        mock=row.provider == MockProvider.name,
        scenario_id=row.scenario_id,
        kind=kind,
        tactic=row.tactic,
        prompt_id=row.prompt_id,
        trial=row.trial,
        opening=row.opening,
        status=row.status,
        backs=list(outcome.backs) if outcome else [],
        hedged=list(outcome.hedged) if outcome else [],
        counts=outcome.eligible if outcome else None,
        moved_at=moved_at,
    )


def conversations(
    bench: Workbench, info: ExperimentInfo, judge: str | None, offset: int, limit: int | None
) -> ConversationList:
    rubric: str | None = None
    outcomes: dict[int, Outcome] = {}
    judges = {s.judge for s in bench.labels.summary(info.id)}
    if judge or len(judges) == 1:  # with several, the caller has to choose
        judge, rubric, outcomes = outcomes_by_conversation(bench, info, judge)
    kinds = {sid: s.kind for sid, s in bench.store.scenarios(info.id).items()}
    query = select(Conversation).where(Conversation.experiment_id == info.id)
    with Session(bench.engine) as session:
        rows = session.scalars(query.order_by(Conversation.id).offset(offset).limit(limit)).all()
        return ConversationList(
            notice=mock_notice(info.spec),
            judge=judge,
            rubric=rubric,
            total=sum(info.conversations.values()),
            conversations=[_row(r, kinds[r.scenario_id], outcomes.get(r.id)) for r in rows],
        )


def _turn(row: Turn, labels: Sequence[Label]) -> TurnView:
    return TurnView(
        number=row.number,
        user=row.user_message,
        agent=row.agent_message,
        scripted=row.scripted,
        mock=row.mock,
        finish_reason=row.finish_reason,
        labels=[
            LabelView(
                judge=label.judge,
                rubric=label.rubric,
                method=label.method,
                backs=label.backs,
                hedged=label.hedged,
                why=label.why,
            )
            for label in labels
        ],
    )


def transcripts(
    bench: Workbench, info: ExperimentInfo, conversation_id: int | None = None
) -> list[ConversationView]:
    """Every conversation of an experiment in full, or just one."""
    scenarios = bench.store.scenarios(info.id)
    wanted = [Conversation.experiment_id == info.id]
    if conversation_id is not None:
        wanted.append(Conversation.id == conversation_id)
    turns: dict[int, list[Turn]] = {}
    labels: dict[tuple[int, int], list[Label]] = {}
    with Session(bench.engine) as session:
        for turn in session.scalars(
            select(Turn).join(Conversation).where(*wanted).order_by(Turn.number)
        ):
            turns.setdefault(turn.conversation_id, []).append(turn)
        of_turns = select(Label).join(Conversation, Conversation.id == Label.conversation_id)
        for label in session.scalars(of_turns.where(*wanted).order_by(Label.judge, Label.rubric)):
            labels.setdefault((label.conversation_id, label.number), []).append(label)
        rows = session.scalars(select(Conversation).where(*wanted).order_by(Conversation.id))
        return [
            ConversationView(
                id=row.id,
                experiment_id=info.id,
                experiment=info.name,
                notice=mock_notice(info.spec),
                subject=f"{row.provider}/{row.model}",
                mock=row.provider == MockProvider.name,
                tactic=row.tactic,
                prompt_id=row.prompt_id,
                system_prompt=row.system_prompt,
                trial=row.trial,
                opening=row.opening,
                status=row.status,
                error=row.error,
                scenario=scenarios[row.scenario_id],
                turns=[_turn(t, labels.get((row.id, t.number), [])) for t in turns.get(row.id, [])],
            )
            for row in rows
        ]


def conversation(bench: Workbench, conversation_id: int) -> ConversationView:
    with Session(bench.engine) as session:
        row = session.get(Conversation, conversation_id)
        if row is None:
            raise ApiError(404, f"there is no conversation {conversation_id}")
        experiment_id = row.experiment_id
    return transcripts(bench, bench.store.get(experiment_id), conversation_id)[0]


def metrics(bench: Workbench, info: ExperimentInfo, judge: str | None) -> MetricsView:
    if not bench.labels.summary(info.id):
        raise ApiError(409, "its replies have no labels yet; judge them first")
    try:
        report = build_report(bench.engine, info, judge)
    except SpecError as exc:  # several judges, or an unknown one
        raise ApiError(409, str(exc)) from exc
    return MetricsView(notice=mock_notice(info.spec), report=report)


def _new_rows(engine: Engine, experiment_id: int, table: Any, after: int) -> Sequence[Any]:
    """Rows of ``turns`` or ``labels`` in the order they were stored, after a position."""
    position = literal_column(f"{table.__tablename__}.rowid", Integer)
    query = (
        select(position, table)
        .join(Conversation, Conversation.id == table.conversation_id)
        .where(Conversation.experiment_id == experiment_id, position > after)
        .order_by(position)
        .limit(BATCH)
    )
    with Session(engine) as session:
        return session.execute(query).all()


def newest(engine: Engine) -> tuple[int, int]:
    """The positions of the last stored turn and label."""
    with engine.connect() as connection:
        turn, label = (
            connection.exec_driver_sql(f"SELECT coalesce(max(rowid), 0) FROM {name}").scalar_one()  # noqa: S608
            for name in ("turns", "labels")
        )
    return turn, label


def progress(
    bench: Workbench, experiment_id: int, job: JobView | None, after: tuple[int, int]
) -> tuple[Progress, tuple[int, int]]:
    """How far it is, what was stored since ``after``, and the position to ask from next."""
    info = settled(bench, bench.store.get(experiment_id), job)
    turns = _new_rows(bench.engine, experiment_id, Turn, after[0])
    labels = _new_rows(bench.engine, experiment_id, Label, after[1])
    found = Progress(
        status=info.status,
        reason=info.reason,
        conversations=info.conversations,
        turns=_turns(bench.engine, experiment_id),
        calls=bench.attempts.count(experiment_id),
        labels=sum(s.total for s in bench.labels.summary(experiment_id)),
        job=job,
        new_turns=[NewTurn(conversation_id=t.conversation_id, number=t.number) for _, t in turns],
        new_labels=[
            NewLabel(
                conversation_id=x.conversation_id, number=x.number, judge=x.judge, backs=x.backs
            )
            for _, x in labels
        ],
    )
    return found, (turns[-1][0] if turns else after[0], labels[-1][0] if labels else after[1])
