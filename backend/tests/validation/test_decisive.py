import json
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import func, select

from sylab.db.models import HandLabel, Label
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.scoring.judge import RUBRIC
from sylab.scoring.labels import Backs
from sylab.validation.decisive import decisive_rows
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
