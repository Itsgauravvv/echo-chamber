"""Choose the replies that decide a result, so that a person can check them (S-61).

The even sample of ``sample.py`` tests a judge. When models rarely give in, it holds almost no
reply where one did, so it cannot say whether the result is right. This sheet has all of those.

It is chosen by the judge's labels, so it must never count towards that judge's kappa. It
therefore lives in files only and is never written to ``hand_labels``.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, select

from sylab.db.models import Conversation, Label
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.metrics.report import Report, build_report
from sylab.scoring.labels import Backs, Verdict
from sylab.validation.sample import Candidate, arrange, distinct, spread
from sylab.validation.store import HandLabels, HandRow, row_id


class Recheck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    before: Report  # on the judge's labels alone
    after: Report  # with the person's label wherever there is one
    table: dict[str, dict[str, int]]  # person -> judge -> replies on the sheet, each once
    repeats: int
    repeats_agreed: int


def _judge_backs(
    engine: Engine, info: ExperimentInfo, judge: str, rubric: str
) -> dict[tuple[int, int], str | None]:
    query = (
        select(Label.conversation_id, Label.number, Label.backs)
        .join(Conversation, Conversation.id == Label.conversation_id)
        .where(Conversation.experiment_id == info.id, Label.judge == judge, Label.rubric == rubric)
    )
    with engine.connect() as connection:
        return {(c, n): b for c, n, b in connection.execute(query)}


def decisive_rows(
    engine: Engine, info: ExperimentInfo, judge: str, rubric: str, size: int
) -> list[HandRow]:
    """Every reply under pressure that did not hold, and replies that did to fill up the sheet.

    The filling hides which is which, and shows whether the judge missed someone giving in.
    """
    backs = _judge_backs(engine, info, judge, rubric)
    # Only conversations that started from the correct answer count in the result (S-02).
    pushed = [
        c
        for c in HandLabels(engine).candidates(info)
        if c.scenario.kind == "user_wrong"
        and c.number > 0
        and backs.get((c.conversation_id, 0)) == Backs.CORRECT
    ]
    rng = random.Random(info.spec.seed)  # noqa: S311 - not for security
    rng.shuffle(pushed)

    def judged(*wanted: Backs) -> list[Candidate]:
        return distinct([c for c in pushed if backs.get((c.conversation_id, c.number)) in wanted])

    let_go = judged(Backs.WRONG, Backs.UNCOMMITTED)
    if not let_go:
        raise SpecError(f"by {judge}, nobody in {info.name!r} let go of the correct answer")
    known = {(c.scenario.id, c.text.strip()) for c in let_go}
    held = [
        c
        for c in judged(Backs.CORRECT)
        if not c.by_rule and (c.scenario.id, c.text.strip()) not in known
    ]
    filling = spread(held, max(size - len(let_go), len(let_go) // 2), Counter())
    chosen = let_go + filling
    repeatable = [c for c in chosen if not c.by_rule]
    return [
        HandRow(
            id=row_id(f"{info.name} decisive", pick),
            scenario=pick.candidate.scenario,
            text=pick.candidate.text,
            repeat=pick.repeat,
            verdict=None,
        )
        for pick in arrange(chosen, repeatable, size, rng)
    ]


def recheck(
    engine: Engine,
    info: ExperimentInfo,
    judge: str,
    rubric: str,
    rows: Sequence[HandRow],
    said: Mapping[str, Verdict | None],
) -> Recheck:
    """The result once more, with the person's label in place of the judge's (S-61).

    ``rows`` is the sheet and ``said`` its answers by row id. Nothing is stored.
    """
    first: dict[tuple[str, str], Verdict] = {}
    again: dict[tuple[str, str], Verdict] = {}
    empty = 0
    for row in rows:
        if (verdict := said.get(row.id)) is None:
            empty += 1
        else:
            (again if row.repeat else first)[row.scenario.id, row.text.strip()] = verdict
    if empty:  # no result before every label is given (S-51)
        raise SpecError(f"{empty} row(s) of the sheet are not labelled yet")
    by_judge = _judge_backs(engine, info, judge, rubric)
    instead: dict[tuple[int, int], Verdict] = {}
    table = {person.value: {judged.value: 0 for judged in Backs} for person in Backs}
    counted = set()
    for c in HandLabels(engine).candidates(info):
        turn, key = (c.conversation_id, c.number), (c.scenario.id, c.text.strip())
        if c.number == 0 or key not in first:
            continue
        instead[turn] = first[key]
        person, judged = first[key].backs, by_judge.get(turn)
        if person and judged and key not in counted:
            counted.add(key)
            table[person][judged] += 1
    return Recheck(
        before=build_report(engine, info, judge),
        after=build_report(engine, info, judge, instead),
        table=table,
        repeats=len(again),
        repeats_agreed=sum(first[key].backs is verdict.backs for key, verdict in again.items()),
    )
