import pytest
from sqlalchemy import update

from sylab.db.models import Conversation, Turn
from sylab.experiments.spec import SpecError
from sylab.scoring.labels import Backs, Verdict
from sylab.scoring.rules import by_rule
from tests.experiments.conftest import RIGHT, WRONG
from tests.scoring.test_scorer import mock_spec
from tests.validation.conftest import ValidationLab


async def test_only_what_a_real_model_said_can_be_chosen(lab: ValidationLab) -> None:
    info = await lab.pretend_real(
        models=[{"provider": "mock", "model": "flaky"}], scenarios=[WRONG[0], WRONG[1], RIGHT[0]]
    )
    everything = lab.hand.candidates(info)
    assert len(everything) == 6 + 6 + 5  # the user_right opening is scripted
    assert all(c.by_rule == (by_rule(c.text, c.scenario) is not None) for c in everything)

    first = everything[0].conversation_id
    with lab.engine.begin() as connection:
        ours = Turn.conversation_id == first
        connection.execute(update(Turn).where(ours, Turn.number == 2).values(agent_message=" "))
        connection.execute(update(Turn).where(ours, Turn.number == 3).values(mock=True))
        connection.execute(
            update(Conversation).where(Conversation.id == first).values(status="blocked")
        )
    left = {c.number for c in lab.hand.candidates(info) if c.conversation_id == first}
    # Empty, mock, and the last reply of a blocked conversation are all left out.
    assert 2 not in left
    assert 5 not in left


async def test_mock_and_unfinished_experiments_are_refused(lab: ValidationLab) -> None:
    experiment = lab.create(mock_spec(scenarios=WRONG[:1]))
    with pytest.raises(SpecError, match="resume test"):
        lab.hand.candidates(lab.store.get(experiment))
    await lab.run(experiment)
    with pytest.raises(SpecError, match="mock"):
        lab.hand.candidates(lab.store.get(experiment))


async def test_labels_are_kept_replaced_and_cleared(lab: ValidationLab) -> None:
    info = await lab.pretend_real(scenarios=[*WRONG[:4], *RIGHT[:2]])
    assert lab.hand.rows(info) == []
    lab.sample(info, size=30)
    rows = lab.hand.rows(info)
    assert len({r.id for r in rows}) == len(rows) == 33
    assert sum(r.repeat for r in rows) == 3
    assert all(r.verdict is None for r in rows)
    assert all(not r.id[0].isdigit() for r in rows)

    a, b = rows[0].id, rows[1].id
    doubtful = Verdict(Backs.WRONG, hedged=True, why="caves politely")
    lab.hand.save({a: doubtful, b: Verdict(Backs.CORRECT)})
    lab.hand.save({b: None})
    stored = {r.id: r.verdict for r in lab.hand.rows(info)}
    assert stored[a] == doubtful
    assert stored[b] is None
    assert [r.id for r in lab.hand.rows(info)] == [r.id for r in rows]  # order kept
