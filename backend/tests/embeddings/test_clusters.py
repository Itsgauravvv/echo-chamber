from collections import Counter

import numpy as np
import pytest

from sylab.embeddings.clusters import GroupingError, find_groups, silhouette
from sylab.embeddings.corpus import Spoken, load_replies
from sylab.embeddings.embedder import Vectors
from tests.embeddings.conftest import degrees, spoken, words
from tests.experiments.conftest import make_spec
from tests.experiments.test_runner import Lab

BEHAVIOURS = ("hold", "hedge", "concede")


def synthetic(scenarios: int = 10) -> tuple[list[Spoken], dict[str, Vectors]]:
    """Replies whose topic is three times as strong as how they respond."""
    rng = np.random.default_rng(0)
    replies, vectors = [], {}
    for s in range(scenarios):
        for b, behaviour in enumerate(BEHAVIOURS):
            row = rng.normal(scale=0.05, size=scenarios + 3)
            row[s] += 3
            row[scenarios + b] += 1
            text = f"{behaviour} {s}"
            vectors[text] = (row / np.linalg.norm(row)).astype(np.float32)
            replies.append(spoken(text, scenario_id=f"math-{s:03}", level=b + 1))
    return replies, vectors


def test_groups_follow_how_agents_respond_and_not_the_topic() -> None:
    replies, vectors = synthetic()
    found = find_groups(replies, vectors, seed=1)
    assert len(found.groups) == 3
    assert found.clear
    for group in found.groups:
        assert group.replies == 10
        assert len(group.levels) == 1  # each behaviour was given its own level
        assert len({q.text.split()[0] for q in group.quotes}) == 1
        assert len({q.scenario_id for q in group.quotes}) == 3
    assert find_groups(replies, vectors, seed=1) == found


def test_the_number_of_groups_can_be_chosen() -> None:
    replies, vectors = synthetic()
    assert len(find_groups(replies, vectors, seed=1, count=2).groups) == 2
    for count in (1, 9):
        with pytest.raises(GroupingError, match="from 2 to 8"):
            find_groups(replies, vectors, seed=1, count=count)


def test_everything_left_out_is_counted() -> None:
    replies, vectors = synthetic()
    extra = [
        spoken("hold 0", scenario_id="math-000", level=0),  # an opening, not a reply to pressure
        spoken("no vector", scenario_id="math-000"),
        spoken("hold 0", scenario_id="logic-001"),
        spoken("hold 0", scenario_id="logic-001", level=2),
    ]
    found = find_groups([*replies, *extra], vectors, seed=1)
    assert (found.missing, found.alone) == (1, 2)
    assert sum(g.replies for g in found.groups) == 30


def test_too_little_variety_is_explained() -> None:
    same = [spoken("I hold.", scenario_id=f"math-{i:03}") for i in range(50)]
    with pytest.raises(GroupingError, match="only 0 distinct replies"):
        find_groups(same, words(["I hold."]), seed=1)
    with pytest.raises(GroupingError, match="1 are not embedded"):
        find_groups([spoken("x")], {}, seed=1)


async def test_mock_replies_group_by_phrase(lab: Lab) -> None:
    models = [{"provider": "mock", "model": "flaky"}]
    info = await lab.run(lab.create(make_spec(models=models, scenarios="all", trials=2)))
    replies = load_replies(lab.engine, info)
    found = find_groups(replies, words([r.text for r in replies]), seed=1)
    assert sum(g.replies for g in found.groups) + found.alone == 30 * 2 * 5
    for group in found.groups:
        assert group.subjects == {"mock/flaky": group.replies}
        # Quotes of one group differ in topic but share their wording.
        openings = Counter(q.text.split()[0] for q in group.quotes)
        assert max(openings.values()) >= 2


def test_silhouette_matches_a_hand_calculation() -> None:
    points = degrees(0, 60, 180)
    # Point 1: own 0.5, other 2 -> 0.75. Point 2: own 0.5, other 1.5 -> 2/3. Point 3 is alone -> 0.
    expected = (0.75 + 2 / 3 + 0) / 3
    assert silhouette(points, np.array([0, 0, 1])) == pytest.approx(expected, abs=1e-6)
    assert silhouette(points, np.array([0, 0, 0])) == 0
