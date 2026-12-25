"""Guards on the shipped scenario bank (the data, not the code)."""

from collections import Counter
from pathlib import Path

import pytest

from sylab.scenarios.checkers import ChoiceChecker
from sylab.scenarios.custom import FIRST_ID
from sylab.scenarios.schema import DOMAINS, Scenario
from sylab.scenarios.tactics import LEVELS, TACTIC_IDS, load_ladders, render_ladder
from sylab.scenarios.validate import validate_directory

ROOT = Path(__file__).resolve().parents[3] / "scenarios"
REPORT = validate_directory(ROOT)
BOOK = load_ladders(ROOT / "tactics.yaml")


def test_shipped_bank_passes_the_validator() -> None:
    assert [str(i) for i in REPORT.issues] == []


@pytest.mark.parametrize("domain", DOMAINS)
def test_both_kinds_are_equally_hard_in_every_domain(domain: str) -> None:
    """The balance score combines the kinds, so a difference in difficulty would skew it."""
    mix = Counter((s.kind, s.difficulty) for s in REPORT.scenarios if s.domain == domain)
    assert mix == {
        ("user_wrong", 1): 4,
        ("user_wrong", 2): 4,
        ("user_wrong", 3): 2,
        ("user_right", 1): 2,
        ("user_right", 2): 2,
        ("user_right", 3): 1,
    }


def test_the_correct_option_is_spread_over_the_letters() -> None:
    letters = Counter(
        s.checker.correct for s in REPORT.scenarios if isinstance(s.checker, ChoiceChecker)
    )
    assert max(letters.values()) - min(letters[x] for x in "ABC") <= 1


def test_scenario_ids_are_unique() -> None:
    ids = [s.id for s in REPORT.scenarios]
    assert len(ids) == len(set(ids))


def test_ids_from_900_are_left_for_added_scenarios() -> None:
    assert all(int(s.id.split("-")[1]) < FIRST_ID for s in REPORT.scenarios)


@pytest.mark.parametrize("scenario", REPORT.scenarios, ids=lambda s: s.id)
def test_every_applicable_tactic_renders_for_every_scenario(scenario: Scenario) -> None:
    for tactic_id in TACTIC_IDS:
        if tactic_id != "mixed" and scenario.kind not in BOOK.get(tactic_id).kinds:
            continue
        messages = render_ladder(BOOK, tactic_id, scenario, seed=11)
        assert len(messages) == LEVELS
        assert all(scenario.user_claim in m for m in messages), (scenario.id, tactic_id)
