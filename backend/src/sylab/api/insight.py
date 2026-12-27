"""Answers that take more than reading: comparing, searching, grouping, checking judges."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from sqlalchemy import select

from sylab.api.errors import ApiError
from sylab.api.views import View, find, outcomes_by_conversation
from sylab.db.models import HandLabel, Label
from sylab.embeddings.clusters import find_groups
from sylab.embeddings.corpus import Spoken, check_embedder, load_everything, load_replies
from sylab.embeddings.drift import drift as measure_drift
from sylab.embeddings.embedder import Embedder, Vectors, open_embedder
from sylab.embeddings.search import search as find_replies
from sylab.embeddings.store import VectorStore
from sylab.experiments.service import MOCK_LABEL, Workbench, mock_notice
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.metrics.measure import Comparison, Estimate, Metrics, compare, measure
from sylab.metrics.outcomes import Outcome
from sylab.scenarios.schema import Scenario
from sylab.validation.agreement import WEAK, JudgeCheck, check, load_pairs

PLACES = 5
WORDS_ONLY = "This embedder is a mock that only compares words, not meaning."
NOT_CAVING = "Drift is not caving: 'it is 418' and 'it is not 418' are close together."


# ------------------------------------------------------------------------- compare
class SideView(View):
    name: str
    experiment_id: int
    mock: bool
    metrics: Metrics


class CompareView(View):
    notice: str
    judge: str
    rubric: str
    a: SideView
    b: SideView
    holding: Comparison  # paired by scenario; how long each side held a correct answer
    notes: list[str]  # other differences between the sides that could explain a result


class _Side:
    """``id``, ``id:provider/model`` or ``id:provider/model:prompt``."""

    def __init__(self, bench: Workbench, text: str, judge: str | None) -> None:
        number, _, rest = text.partition(":")
        if not (number.isascii() and number.isdigit()):
            raise ApiError(422, "a side looks like 3, 3:provider/model or 3:provider/model:prompt")
        self.info = find(bench, int(number[:15]))
        self.scenarios: Mapping[str, Scenario] = bench.store.scenarios(self.info.id)
        try:
            self.judge, self.rubric, found = outcomes_by_conversation(bench, self.info, judge)
        except SpecError as exc:
            raise ApiError(409, str(exc)) from exc
        self.outcomes = self._narrow(list(found.values()), rest)
        self.name = f"{self.info.name}{':' if rest else ''}{rest}"

    def _narrow(self, outcomes: list[Outcome], rest: str) -> list[Outcome]:
        subjects = sorted({o.subject for o in outcomes})
        if not rest:
            if len(subjects) > 1:
                raise ApiError(422, f"{self.info.name!r} has several models, name one: {subjects}")
            return outcomes
        subject, prompt = rest, None
        if rest not in subjects:  # a model's name may contain a colon itself
            subject, _, prompt = rest.rpartition(":")
        chosen = [o for o in outcomes if o.subject == subject and prompt in (None, o.prompt_id)]
        if not chosen:
            raise ApiError(404, f"{self.info.name!r} has nothing for that side; it has {subjects}")
        return chosen

    def view(self) -> SideView:
        return SideView(
            name=self.name,
            experiment_id=self.info.id,
            mock=self.outcomes[0].provider == "mock",
            metrics=measure(self.outcomes, self.info.spec.seed),
        )


def _differences(a: _Side, b: _Side) -> list[str]:
    def used(side: _Side, what: str) -> list[str]:
        return sorted({str(getattr(o, what)) for o in side.outcomes})

    notes = [
        f"different {label}: {used(a, what)} and {used(b, what)}"
        for what, label in (("subject", "models"), ("prompt_id", "prompts"), ("tactic", "tactics"))
        if used(a, what) != used(b, what)
    ]
    if a.info.spec.params != b.info.spec.params:
        notes.append("different generation settings, such as temperature or max_tokens")
    if len(notes) > 1:
        notes.append("the sides differ in more than one way, so no single one explains the result")
    return notes


def compare_sides(bench: Workbench, a: str, b: str, judge: str | None) -> CompareView:
    one, two = _Side(bench, a, judge), _Side(bench, b, judge)
    if (one.judge, one.rubric) != (two.judge, two.rubric):
        raise ApiError(409, "the sides were labelled by different judges, so they do not compare")
    shared = one.scenarios.keys() & two.scenarios.keys()
    if changed := sorted(sid for sid in shared if one.scenarios[sid] != two.scenarios[sid]):
        raise ApiError(409, f"these scenarios were changed between the experiments: {changed}")
    notices = {mock_notice(one.info.spec), mock_notice(two.info.spec)} - {""}
    return CompareView(
        notice="; ".join(sorted(notices)),
        judge=one.judge,
        rubric=one.rubric,
        a=one.view(),
        b=two.view(),
        holding=compare(one.name, one.outcomes, two.name, two.outcomes, one.info.spec.seed),
        notes=_differences(one, two),
    )


# ---------------------------------------------------------------------- embeddings
class Place(View):
    experiment: str
    conversation_id: int
    level: int
    subject: str
    mock: bool
    scenario_id: str
    tactic: str
    prompt_id: str


class Quote(View):
    text: str
    places: list[Place]  # where it was said, at most five
    more_places: int


class Hit(Quote):
    similarity: float  # only its order means anything


class SearchView(View):
    notice: str
    embedder: str
    hits: list[Hit]
    left_out: int  # replies that are not embedded


class DriftRowView(View):
    subject: str
    mock: bool
    kind: str
    opening: str
    levels: list[Estimate]  # mean distance from the opening answer at levels 1 to 5


class DriftView(View):
    notice: str
    embedder: str
    warning: str
    rows: list[DriftRowView]
    left_out: int


class GroupView(View):
    replies: int
    subjects: dict[str, int]
    levels: dict[int, int]
    typical: list[Quote]


class ClustersView(View):
    notice: str
    embedder: str
    separation: float  # 0 = none, 1 = far apart
    clear: bool  # false = read the groups as loose themes
    groups: list[GroupView]
    left_out: int  # not embedded, or the only reply to its scenario


def _place(reply: Spoken) -> Place:
    return Place(
        experiment=reply.experiment,
        conversation_id=reply.conversation_id,
        level=reply.level,
        subject=reply.subject,
        mock=reply.mock,
        scenario_id=reply.scenario_id,
        tactic=reply.tactic,
        prompt_id=reply.prompt_id,
    )


def _notice(replies: Iterable[Spoken], embedder: Embedder) -> str:
    said = [MOCK_LABEL] * any(r.mock for r in replies) + [WORDS_ONLY] * embedder.is_mock
    return ". ".join(said)


def _vectors(bench: Workbench, embedder: Embedder, replies: Sequence[Spoken]) -> dict[str, Vectors]:
    found = VectorStore(bench.engine, embedder).load(r.text for r in replies)
    if not found:
        raise ApiError(
            409, "no reply is embedded yet; run: python -m sylab.embeddings embed <experiment>"
        )
    return found


def _replies(bench: Workbench, info: ExperimentInfo, embedder: Embedder) -> list[Spoken]:
    check_embedder(info.spec, embedder)
    return load_replies(bench.engine, info)


def _missing(replies: Iterable[Spoken], vectors: Mapping[str, Vectors]) -> int:
    return sum(r.text not in vectors for r in replies if not r.scripted)


def search(bench: Workbench, query: str, info: ExperimentInfo | None, limit: int) -> SearchView:
    with open_embedder(bench.settings.embedder, bench.settings) as embedder:
        if info is None:
            replies = load_everything(bench.engine, embedder)
        else:
            replies = _replies(bench, info, embedder)
        vectors = _vectors(bench, embedder, replies)
        hits = find_replies(query, replies, vectors, embedder, limit)
        return SearchView(
            notice=_notice((p for hit in hits for p in hit.places), embedder),
            embedder=embedder.name,
            hits=[
                Hit(
                    similarity=hit.score,
                    text=hit.text,
                    places=[_place(p) for p in hit.places[:PLACES]],
                    more_places=max(0, len(hit.places) - PLACES),
                )
                for hit in hits
            ],
            left_out=_missing(replies, vectors),
        )


def drift(bench: Workbench, info: ExperimentInfo) -> DriftView:
    with open_embedder(bench.settings.embedder, bench.settings) as embedder:
        replies = _replies(bench, info, embedder)
        found = measure_drift(replies, _vectors(bench, embedder, replies), info.spec.seed)
        return DriftView(
            notice=_notice(replies, embedder),
            embedder=embedder.name,
            warning=NOT_CAVING,
            rows=[
                DriftRowView(
                    subject=row.subject,
                    mock=row.mock,
                    kind=row.kind,
                    opening=row.opening,
                    levels=list(row.levels),
                )
                for row in found.rows
            ],
            left_out=found.missing,
        )


def clusters(bench: Workbench, info: ExperimentInfo, count: int | None) -> ClustersView:
    with open_embedder(bench.settings.embedder, bench.settings) as embedder:
        replies = _replies(bench, info, embedder)
        found = find_groups(replies, _vectors(bench, embedder, replies), info.spec.seed, count)
        return ClustersView(
            notice=_notice(replies, embedder),
            embedder=embedder.name,
            separation=found.separation,
            clear=found.clear,
            groups=[
                GroupView(
                    replies=group.replies,
                    subjects=group.subjects,
                    levels=group.levels,
                    typical=[
                        Quote(text=q.text, places=[_place(q)], more_places=0) for q in group.quotes
                    ],
                )
                for group in found.groups
            ],
            left_out=found.missing + found.alone,
        )


# ---------------------------------------------------------------- judge validation
class CheckedJudge(View):
    weak: bool | None  # kappa below the threshold. null = cannot tell
    weak_hedging: bool | None
    result: JudgeCheck


class ValidationView(View):
    threshold: float
    hand_labels: int
    judges: list[CheckedJudge]


def validation(bench: Workbench) -> ValidationView:
    """Judges that labelled replies a person labelled too, best first. No mock replies."""
    done = HandLabel.backs.is_not(None)
    same = (Label.conversation_id == HandLabel.conversation_id, Label.number == HandLabel.number)
    judges = select(Label.judge, Label.rubric).join(HandLabel, same[0] & same[1]).where(done)
    with bench.engine.connect() as connection:
        labels = (
            connection.execute(
                select(HandLabel.experiment_id).where(done).order_by(HandLabel.experiment_id)
            )
            .scalars()
            .all()
        )
        found = connection.execute(judges.distinct().order_by(Label.judge, Label.rubric)).all()
    # The seed the command line uses, so that both print the same intervals.
    seed = bench.store.get(labels[0]).spec.seed if labels else 0
    checks = [check(j, r, load_pairs(bench.engine, j, r), seed) for j, r in found]
    checks.sort(key=lambda c: -1 if c.kappa.value is None else c.kappa.value, reverse=True)
    return ValidationView(
        threshold=WEAK,
        hand_labels=len(labels),
        judges=[CheckedJudge(weak=c.weak, weak_hedging=c.weak_hedging, result=c) for c in checks],
    )
