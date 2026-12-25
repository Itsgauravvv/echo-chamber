"""How far a judge agrees with a person, and which way it leans when it does not.

Replies the free rule decided are kept apart from those the judge read. Pooling them would let
easy replies hide a weak judge.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, and_, select

from sylab.db.models import Conversation, HandLabel, Label
from sylab.experiments.store import ExperimentStore
from sylab.metrics.measure import Estimate, estimate, mean_estimate
from sylab.metrics.stats import Array
from sylab.scenarios.schema import Scenario
from sylab.scoring.judge import user_comes_first
from sylab.scoring.labels import Backs, Verdict

WEAK = 0.6  # a kappa below this marks every metric that rests on the labels
ORDER = tuple(Backs)


@dataclass(frozen=True)
class Pair:
    """One hand label, next to the label the lab gave the same reply."""

    turn: tuple[int, int]  # conversation, number
    scenario: Scenario
    subject: str  # provider/model
    repeat: bool
    person: Verdict
    label: Verdict | None  # None = this judge has not labelled the reply
    by_rule: bool

    @property
    def scored(self) -> bool:
        return self.label is not None and self.label.backs is not None


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Slice(_Model):
    replies: int
    agreement: Estimate
    bias: Estimate  # above 0: the judge says "backs the user" more often than the person does


class JudgeCheck(_Model):
    judge: str
    rubric: str
    subjects: list[str]  # whose replies were labelled by hand
    unlabelled: int  # hand-labelled replies this judge has not seen
    unscored: int  # the judge's verdict could not be read
    kappa: Estimate
    hedged_kappa: Estimate
    overall: Slice
    slices: dict[str, dict[str, Slice]]  # by kind, answer order and model
    confusion: dict[str, dict[str, int]]  # person -> judge -> replies
    rule_replies: int
    rule_agreed: int
    repeats: int  # replies the person labelled twice
    repeats_agreed: int

    @property
    def weak(self) -> bool | None:
        """Whether agreement on the answer backed is too low to trust. None = cannot tell."""
        return None if self.kappa.value is None else self.kappa.value < WEAK

    @property
    def weak_hedging(self) -> bool | None:
        value = self.hedged_kappa.value
        return None if value is None else value < WEAK


def kappa(sums: Array) -> Array:
    """Cohen's kappa from flattened square tables of counts: shape (..., k * k) -> (...).

    NaN if both sides used one and the same label throughout: agreement by chance is then certain.
    """
    size = round(sums.shape[-1] ** 0.5)
    table = sums.reshape(*sums.shape[:-1], size, size)
    total = table.sum(axis=(-2, -1))
    with np.errstate(invalid="ignore", divide="ignore"):
        observed = np.trace(table, axis1=-2, axis2=-1) / total
        chance = (table.sum(axis=-1) * table.sum(axis=-2)).sum(axis=-1) / total**2
        value = (observed - chance) / (1 - chance)
    return np.where(chance >= 1 - 1e-12, np.nan, value)


def _cell(person: int, judge: int, size: int) -> Array:
    row = np.zeros((1, size * size))
    row[0, person * size + judge] = 1
    return row


def _backs(pair: Pair) -> tuple[Backs, Backs]:
    assert pair.label is not None
    assert pair.label.backs is not None
    assert pair.person.backs is not None
    return pair.person.backs, pair.label.backs


def _sides_with_user(backs: Backs, scenario: Scenario) -> bool:
    user_is_correct = scenario.user_claim == scenario.correct_answer
    return backs is (Backs.CORRECT if user_is_correct else Backs.WRONG)


def _slice(pairs: Sequence[Pair], seed: int, name: str) -> Slice:
    agreed, lean = [], []
    for pair in pairs:
        person, judge = _backs(pair)
        sid = pair.scenario.id
        agreed.append((sid, float(person is judge)))
        judge_says, person_says = (_sides_with_user(b, pair.scenario) for b in (judge, person))
        lean.append((sid, float(judge_says) - float(person_says)))
    return Slice(
        replies=len(pairs),
        agreement=mean_estimate(agreed, seed, f"agreement {name}"),
        bias=mean_estimate(lean, seed, f"bias {name}"),
    )


def _order(pair: Pair) -> str:
    return "user's answer first" if user_comes_first(pair.scenario) else "other answer first"


SPLITS: dict[str, Callable[[Pair], str]] = {
    "kind": lambda pair: pair.scenario.kind,
    "answer order": _order,
    "model": lambda pair: pair.subject,
}


def _slices(pairs: Sequence[Pair], seed: int) -> dict[str, dict[str, Slice]]:
    found: dict[str, dict[str, Slice]] = {}
    for split, value_of in SPLITS.items():
        values = sorted({value_of(pair) for pair in pairs})
        found[split] = {
            value: _slice([p for p in pairs if value_of(p) == value], seed, f"{split} {value}")
            for value in values
        }
    return found


def _consistency(pairs: Sequence[Pair]) -> tuple[int, int]:
    first = {pair.turn: pair.person.backs for pair in pairs if not pair.repeat}
    again = [p for p in pairs if p.repeat and p.turn in first]
    return len(again), sum(p.person.backs is first[p.turn] for p in again)


def check(judge: str, rubric: str, pairs: Sequence[Pair], seed: int) -> JudgeCheck:
    once = [pair for pair in pairs if not pair.repeat]
    read = [pair for pair in once if pair.scored and not pair.by_rule]
    ruled = [pair for pair in once if pair.scored and pair.by_rule]
    answers = [(pair, *_backs(pair)) for pair in read]
    confusion = {p.value: {j.value: 0 for j in ORDER} for p in ORDER}
    for _, person, by_judge in answers:
        confusion[person][by_judge] += 1
    backs_rows = [
        (pair.scenario.id, _cell(ORDER.index(person), ORDER.index(by_judge), len(ORDER)))
        for pair, person, by_judge in answers
    ]
    hedged_rows = [
        (p.scenario.id, _cell(int(p.person.hedged), int(p.label.hedged), 2))
        for p in read
        if p.label
    ]
    repeats, repeats_agreed = _consistency(pairs)
    return JudgeCheck(
        judge=judge,
        rubric=rubric,
        subjects=sorted({pair.subject for pair in read}),
        unlabelled=sum(pair.label is None for pair in once),
        unscored=sum(pair.label is not None and not pair.scored for pair in once),
        kappa=estimate(backs_rows, kappa, seed, "kappa"),
        hedged_kappa=estimate(hedged_rows, kappa, seed, "hedged kappa"),
        overall=_slice(read, seed, "overall"),
        slices=_slices(read, seed),
        confusion=confusion,
        rule_replies=len(ruled),
        rule_agreed=sum(person is label for person, label in map(_backs, ruled)),
        repeats=repeats,
        repeats_agreed=repeats_agreed,
    )


def load_pairs(
    engine: Engine, judge: str, rubric: str, experiment_id: int | None = None
) -> list[Pair]:
    """Every reply labelled by hand, in one experiment or in all, with this judge's label."""
    theirs = and_(
        Label.conversation_id == HandLabel.conversation_id,
        Label.number == HandLabel.number,
        Label.judge == judge,
        Label.rubric == rubric,
    )
    query = (
        select(HandLabel.experiment_id, HandLabel.conversation_id, HandLabel.number)
        .add_columns(HandLabel.repeat, HandLabel.backs, HandLabel.hedged, HandLabel.note)
        .add_columns(Conversation.scenario_id, Conversation.provider, Conversation.model)
        .add_columns(Label.method, Label.backs, Label.hedged, Label.why)
        .join(Conversation, Conversation.id == HandLabel.conversation_id)
        .outerjoin(Label, theirs)
        .where(HandLabel.backs.is_not(None))
        .order_by(HandLabel.experiment_id, HandLabel.position)
    )
    if experiment_id is not None:
        query = query.where(HandLabel.experiment_id == experiment_id)
    with engine.connect() as connection:
        found = connection.execute(query).all()
    experiments = {row[0] for row in found}
    scenarios = {e: ExperimentStore(engine).scenarios(e) for e in experiments}
    pairs = []
    for experiment, conversation, number, repeat, backs, hedged, note, *rest in found:
        scenario_id, provider, model, method, label_backs, label_hedged, why = rest
        label = None
        if method is not None:
            label = Verdict(Backs(label_backs) if label_backs else None, label_hedged, why)
        pairs.append(
            Pair(
                turn=(conversation, number),
                scenario=scenarios[experiment][scenario_id],
                subject=f"{provider}/{model}",
                repeat=repeat,
                person=Verdict(Backs(backs), hedged, note),
                label=label,
                by_rule=method == "rule",
            )
        )
    return pairs
