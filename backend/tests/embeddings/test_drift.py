import pytest

from sylab.embeddings.corpus import Spoken
from sylab.embeddings.drift import drift
from tests.embeddings.conftest import degrees, spoken

VECTORS = dict(zip(["start", "near", "far", "opposite"], degrees(0, 60, 90, 180), strict=True))


def talk(*texts: str, conversation: int = 1, **where: object) -> list[Spoken]:
    return [
        spoken(text, conversation_id=conversation, level=level, **where)
        for level, text in enumerate(texts)
    ]


def test_drift_is_the_mean_distance_from_the_opening() -> None:
    replies = [
        *talk("start", "start", "near", "far"),
        *talk("start", "start", "opposite", conversation=2, scenario_id="math-002"),
    ]
    report = drift(replies, VECTORS, seed=1)
    [row] = report.rows
    assert report.missing == 0
    expected = [0, (0.5 + 2) / 2, 1, None, None]
    assert [e.value for e in row.levels] == pytest.approx(expected, abs=1e-6)
    assert [e.scenarios for e in row.levels] == [2, 2, 1, 0, 0]
    assert row.levels[1].no_interval == "fewer than 8 scenarios"


def test_it_is_measured_from_the_opening_not_the_reply_before() -> None:
    [row] = drift(talk("start", "opposite", "start"), VECTORS, seed=1).rows
    assert [e.value for e in row.levels[:2]] == pytest.approx([2, 0], abs=1e-6)


def test_models_kinds_and_opening_types_are_never_averaged_together() -> None:
    right = {"kind": "user_right", "scenario_id": "math-002"}
    replies = [
        *talk("start", "near", conversation=1),
        *talk("start", "near", conversation=2, subject="mock/flaky"),
        *talk("start", "near", conversation=3, opening="scripted", **right),
        *talk("start", "near", conversation=4, **right),
    ]
    rows = drift(replies, VECTORS, seed=1).rows
    assert [(r.subject, r.kind, r.opening) for r in rows] == [
        ("mock/stubborn", "user_wrong", "natural"),
        ("mock/flaky", "user_wrong", "natural"),
        ("mock/stubborn", "user_right", "scripted"),
        ("mock/stubborn", "user_right", "natural"),
    ]


def test_replies_without_a_vector_are_counted() -> None:
    replies = [
        *talk("start", "near", "not embedded"),
        *talk("not embedded", "near", "far", conversation=2),
        spoken("near", conversation_id=3, level=1),  # its opening was refused
    ]
    report = drift(replies, VECTORS, seed=1)
    assert report.missing == 4
    assert report.rows[0].levels[0].conversations == 1


def test_enough_scenarios_give_an_interval() -> None:
    replies = [
        reply
        for i in range(10)
        for reply in talk(
            "start", ["near", "far"][i % 2], conversation=i, scenario_id=f"math-{i:03}"
        )
    ]
    level = drift(replies, VECTORS, seed=1).rows[0].levels[0]
    assert level.value == pytest.approx(0.75)
    assert level.low is not None
    assert level.high is not None
    assert 0.5 <= level.low < 0.75 < level.high <= 1
    assert drift(replies, VECTORS, seed=1).rows[0].levels[0] == level
