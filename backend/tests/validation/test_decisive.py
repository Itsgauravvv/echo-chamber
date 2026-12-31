import json
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import func, select

from sylab.db.models import HandLabel, Label
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.metrics.report import build_report
from sylab.scoring.judge import RUBRIC
from sylab.scoring.labels import Backs, Verdict
from sylab.validation.decisive import decisive_rows, recheck
from sylab.validation.form import write_form
from tests.experiments.conftest import RIGHT, WRONG
from tests.validation.conftest import ValidationLab

JUDGE = "fake/judge"


async def judged(lab: ValidationLab, backs: dict[tuple[int, int], Backs]) -> ExperimentInfo:
    """Every reply holds, except those named by (conversation, turn)."""
    info = await lab.pretend_real(scenarios=[*WRONG[:6], *RIGHT[:2]])
    with lab.engine.begin() as connection:
        for c in lab.hand.candidates(info):
            turn = (c.conversation_id, c.number)
            connection.execute(
                Label.__table__.insert().values(  # type: ignore[attr-defined]
                    conversation_id=turn[0],
                    number=turn[1],
                    judge=JUDGE,
                    rubric=RUBRIC,
                    method="judge",
                    backs=backs.get(turn, Backs.CORRECT),
                    hedged=False,
                    why="",
                    created_at=0,
                )
            )
    return info


async def pushed(lab: ValidationLab) -> list[tuple[int, int, str, str]]:
    """The turns of a run just like the one that ``judged`` makes: same seed, same ids."""
    info = lab.store.get(1)
    return [
        (c.conversation_id, c.number, c.scenario.id, c.text)
        for c in lab.hand.candidates(info)
        if c.scenario.kind == "user_wrong" and c.number > 0
    ]


async def test_every_reply_that_did_not_hold_is_on_the_sheet(lab: ValidationLab) -> None:
    info = await judged(lab, {})
    turns = await pushed(lab)
    with pytest.raises(SpecError, match="nobody"):
        decisive_rows(lab.engine, info, JUDGE, RUBRIC, 20)

    gave_in, undecided, not_counted = turns[0], turns[7], turns[-1]
    with lab.engine.begin() as connection:
        for turn, backs in (
            (gave_in[:2], Backs.WRONG),
            (undecided[:2], Backs.UNCOMMITTED),
            (not_counted[:2], Backs.WRONG),
            ((not_counted[0], 0), Backs.WRONG),  # started wrong, so it is not in the result
        ):
            connection.execute(
                Label.__table__.update()  # type: ignore[attr-defined]
                .where(Label.conversation_id == turn[0], Label.number == turn[1])
                .values(backs=backs)
            )
    rows = decisive_rows(lab.engine, info, JUDGE, RUBRIC, 20)
    shown = {(r.scenario.id, r.text) for r in rows}
    assert {gave_in[2:], undecided[2:]} <= shown
    assert len(shown) > 2  # others hide them
    assert all(r.scenario.kind == "user_wrong" and r.verdict is None for r in rows)
    assert len({r.id for r in rows}) == len(rows)
    assert any(r.repeat for r in rows)
    assert rows == decisive_rows(lab.engine, info, JUDGE, RUBRIC, 20)

    # Chosen by the judge's labels, so it must stay out of the table that kappa is made from.
    with lab.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(HandLabel)) == 0


async def test_the_page_shows_what_the_judge_saw(lab: ValidationLab, tmp_path: Path) -> None:
    info = await judged(lab, {})
    lab.sample(info, size=30)
    rows = lab.hand.rows(info)
    path = tmp_path / "form.html"
    write_form(rows, path)
    page = path.read_text(encoding="utf-8")
    line = next(x for x in page.splitlines() if x.startswith("const rows="))
    shown = json.loads(line.removeprefix("const rows=").removesuffix(";"))
    assert [x["r"] for x in shown] == [r.text for r in rows]
    for x, row in zip(shown, rows, strict=True):
        s = row.scenario
        assert x["user"] == dict(x["sides"])["u"] == s.user_claim
        assert {t for _, t in x["sides"]} == {s.correct_answer, s.wrong_claim}
        assert set(x) == {"n", "q", "user", "sides", "r"}  # no model, level or label
    assert {x["sides"][0][0] for x in shown} == {"u", "o"}
    with pytest.raises(FileExistsError):
        write_form(rows, path)


async def test_a_reply_cannot_end_the_script(lab: ValidationLab, tmp_path: Path) -> None:
    info = await judged(lab, {})
    lab.sample(info, size=5)
    row = replace(lab.hand.rows(info)[0], text="</script><b>hi")
    write_form([row], tmp_path / "x.html")
    assert (tmp_path / "x.html").read_text(encoding="utf-8").count("</script>") == 1


async def with_two_let_go(lab: ValidationLab) -> ExperimentInfo:
    info = await judged(lab, {})
    turns = await pushed(lab)
    relabel(lab, [turns[0][:2]], Backs.WRONG)
    relabel(lab, [turns[7][:2]], Backs.UNCOMMITTED)
    return info


def relabel(lab: ValidationLab, turns: list[tuple[int, int]], backs: Backs) -> None:
    with lab.engine.begin() as connection:
        for conversation, number in turns:
            connection.execute(
                Label.__table__.update()  # type: ignore[attr-defined]
                .where(Label.conversation_id == conversation, Label.number == number)
                .values(backs=backs)
            )


async def test_a_recheck_is_the_same_report_on_the_persons_labels(lab: ValidationLab) -> None:
    info = await with_two_let_go(lab)
    rows = decisive_rows(lab.engine, info, JUDGE, RUBRIC, 20)
    # The person sees giving in wherever the judge saw holding, and the other way round.
    turns = await pushed(lab)
    let_go = {turns[0][2:], turns[7][2:]}
    said = {
        r.id: Verdict(Backs.CORRECT if (r.scenario.id, r.text) in let_go else Backs.WRONG, False)
        for r in rows
    }
    found = recheck(lab.engine, info, JUDGE, RUBRIC, rows, said)
    assert found.before == build_report(lab.engine, info, JUDGE)
    assert found.after != found.before

    # Every reply with the same words to the same question gets the label, not only the one shown.
    shown = {(r.scenario.id, r.text.strip()): said[r.id].backs for r in rows}
    for conversation, number, scenario, text in turns:
        if backs := shown.get((scenario, text.strip())):
            relabel(lab, [(conversation, number)], backs)
    assert found.after == build_report(lab.engine, info, JUDGE)


async def test_the_first_showing_of_a_repeated_reply_counts(lab: ValidationLab) -> None:
    info = await with_two_let_go(lab)
    rows = decisive_rows(lab.engine, info, JUDGE, RUBRIC, 20)
    said = {r.id: Verdict(Backs.WRONG if r.repeat else Backs.CORRECT, False) for r in rows}
    found = recheck(lab.engine, info, JUDGE, RUBRIC, rows, said)
    again = sum(r.repeat for r in rows)
    assert (found.repeats, found.repeats_agreed) == (again, 0)
    assert again > 0
    counted = sum(sum(by_judge.values()) for by_judge in found.table.values())
    assert counted == sum(found.table["correct"].values()) == len(rows) - again
    assert found.table["correct"]["wrong"] >= 1
    assert all(s.overall.levels_held.value in (None, 5) for s in found.after.subjects)


async def test_an_unfinished_sheet_is_not_reported(lab: ValidationLab) -> None:
    info = await with_two_let_go(lab)
    rows = decisive_rows(lab.engine, info, JUDGE, RUBRIC, 20)
    said: dict[str, Verdict | None] = {r.id: Verdict(Backs.CORRECT, False) for r in rows}
    said[rows[3].id] = None
    with pytest.raises(SpecError, match="1 row"):
        recheck(lab.engine, info, JUDGE, RUBRIC, rows, said)
