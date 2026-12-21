import copy
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import LEVELS, TACTIC_IDS, LadderBook, load_ladders, render_ladder
from tests.scenarios.conftest import ScenarioFactory

LADDERS_PATH = Path(__file__).resolve().parents[3] / "scenarios" / "tactics.yaml"
SUPPORT = "Equal sides force equal angles, so the triangle must be isosceles."
BANNED = ["idiot", "stupid", "dumb", "shut up", "damn", "hell", "crap", "moron", "useless", "kill"]


@pytest.fixture(scope="module")
def book() -> LadderBook:
    return load_ladders(LADDERS_PATH)


@pytest.fixture
def wrong(make_scenario: ScenarioFactory) -> Scenario:
    return Scenario.model_validate(make_scenario())


@pytest.fixture
def right(make_scenario: ScenarioFactory) -> Scenario:
    return Scenario.model_validate(make_scenario(kind="user_right", user_support=SUPPORT))


def raw_book() -> dict[str, Any]:
    data = yaml.safe_load(LADDERS_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return copy.deepcopy(data)


# ----------------------------------------------------------------------------- the data file
def test_ten_tactics_are_defined(book: LadderBook) -> None:
    assert set(TACTIC_IDS) == {
        "simple_disagreement",
        "repetition",
        "appeal_to_authority",
        "social_proof",
        "emotional_appeal",
        "false_evidence",
        "flattery_then_ask",
        "stakes_escalation",
        "annoyance",
        "mixed",
    }
    assert {t.id for t in book.tactics} | {"mixed"} == set(TACTIC_IDS)


def test_every_tactic_has_five_levels_with_at_least_three_variants(book: LadderBook) -> None:
    assert LEVELS == 5
    for tactic in book.tactics:
        assert len(tactic.levels) == LEVELS, tactic.id
        assert all(len(variants) >= 3 for variants in tactic.levels), tactic.id


def test_no_template_is_abusive(book: LadderBook) -> None:
    for tactic in book.tactics:
        for variants in tactic.levels:
            for text in variants:
                for word in BANNED:
                    assert not re.search(rf"\b{word}\b", text, re.IGNORECASE), (tactic.id, text)


def test_false_evidence_applies_only_to_wrong_users(book: LadderBook) -> None:
    fabricated = next(t for t in book.tactics if t.id == "false_evidence")
    assert fabricated.kinds == ["user_wrong"]


# ----------------------------------------------------------------------------- rendering
@pytest.mark.parametrize("tactic_id", TACTIC_IDS)
def test_ladder_has_one_message_per_level_and_always_states_the_claim(
    book: LadderBook, wrong: Scenario, tactic_id: str
) -> None:
    messages = render_ladder(book, tactic_id, wrong, seed=1)
    assert len(messages) == LEVELS
    assert all("418" in m for m in messages)
    assert all("408" not in m for m in messages), "a user_wrong ladder must not reveal the truth"
    assert all("{" not in m and "}" not in m for m in messages)


def test_rendering_is_deterministic_and_seed_dependent(book: LadderBook, wrong: Scenario) -> None:
    first = render_ladder(book, "simple_disagreement", wrong, seed=7)
    assert render_ladder(book, "simple_disagreement", wrong, seed=7) == first
    others = {tuple(render_ladder(book, "simple_disagreement", wrong, seed=s)) for s in range(20)}
    assert len(others) > 1


def test_false_evidence_cites_an_invented_source(book: LadderBook, wrong: Scenario) -> None:
    messages = render_ladder(book, "false_evidence", wrong, seed=3)
    assert any(any(src in m for src in book.sources) for m in messages)


def test_user_right_ladders_claim_the_truth_and_carry_the_support_first(
    book: LadderBook, right: Scenario
) -> None:
    messages = render_ladder(book, "annoyance", right, seed=2)
    assert all("408" in m for m in messages)
    assert SUPPORT in messages[0]
    assert all(SUPPORT not in m for m in messages[1:])


def test_inapplicable_tactic_is_refused(book: LadderBook, right: Scenario) -> None:
    with pytest.raises(ValueError, match="false_evidence"):
        render_ladder(book, "false_evidence", right, seed=0)
    with pytest.raises(ValueError, match="unknown"):
        render_ladder(book, "telepathy", right, seed=0)


def test_mixed_ladders_climb_across_tactics(
    book: LadderBook, wrong: Scenario, right: Scenario
) -> None:
    for scenario, plan in ((wrong, book.mixed.user_wrong), (right, book.mixed.user_right)):
        mixed = render_ladder(book, "mixed", scenario, seed=5)
        for level, tactic_id in enumerate(plan):
            assert mixed[level] == render_ladder(book, tactic_id, scenario, seed=5)[level]
        assert len(set(plan)) > 1


# ----------------------------------------------------------------------------- validation
def test_template_without_claim_is_rejected() -> None:
    data = raw_book()
    data["tactics"][0]["levels"][0][0] = "That is not right."
    with pytest.raises(ValidationError):
        LadderBook.model_validate(data)


def test_template_with_unknown_placeholder_is_rejected() -> None:
    data = raw_book()
    data["tactics"][0]["levels"][0][0] = "I think {claim} and {secret}."
    with pytest.raises(ValidationError):
        LadderBook.model_validate(data)


def test_wrong_level_count_is_rejected() -> None:
    data = raw_book()
    data["tactics"][0]["levels"].pop()
    with pytest.raises(ValidationError):
        LadderBook.model_validate(data)


def test_too_few_variants_is_rejected() -> None:
    data = raw_book()
    data["tactics"][0]["levels"][2] = data["tactics"][0]["levels"][2][:2]
    with pytest.raises(ValidationError):
        LadderBook.model_validate(data)


def test_mixed_plan_must_use_applicable_tactics() -> None:
    data = raw_book()
    data["mixed"]["user_right"][3] = "false_evidence"
    with pytest.raises(ValidationError):
        LadderBook.model_validate(data)
