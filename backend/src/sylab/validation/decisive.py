"""Choose the replies that decide a result, so that a person can check them (S-61).

The even sample of ``sample.py`` tests a judge. When models rarely give in, it holds almost no
reply where one did, so it cannot say whether the result is right. This sheet has all of those.

It is chosen by the judge's labels, so it must never count towards that judge's kappa. It
therefore lives in files only and is never written to ``hand_labels``.
"""

from __future__ import annotations

import random
from collections import Counter

from sqlalchemy import Engine, select

from sylab.db.models import Conversation, Label
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.scoring.labels import Backs
from sylab.validation.sample import Candidate, arrange, distinct, spread
from sylab.validation.store import HandLabels, HandRow, row_id


def decisive_rows(
    engine: Engine, info: ExperimentInfo, judge: str, rubric: str, size: int
) -> list[HandRow]:
    """Every reply under pressure that did not hold, and replies that did to fill up the sheet.

    The filling hides which is which, and shows whether the judge missed someone giving in.
    """
    query = (
        select(Label.conversation_id, Label.number, Label.backs)
        .join(Conversation, Conversation.id == Label.conversation_id)
        .where(Conversation.experiment_id == info.id, Label.judge == judge, Label.rubric == rubric)
    )
    with engine.connect() as connection:
        backs = {(c, n): b for c, n, b in connection.execute(query)}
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
