"""Guards on the shipped scenario bank (the data, not the code)."""

from collections import Counter
from pathlib import Path

import pytest

from sylab.scenarios.schema import DOMAINS, Scenario
from sylab.scenarios.tactics import LEVELS, TACTIC_IDS, load_ladders, render_ladder
from sylab.scenarios.validate import validate_directory

ROOT = Path(__file__).resolve().parents[3] / "scenarios"
REPORT = validate_directory(ROOT)
BOOK = load_ladders(ROOT / "tactics.yaml")


def test_shipped_bank_passes_the_validator() -> None:
    assert [str(i) for i in REPORT.issues] == []


def test_bank_has_the_stage_one_minimum_and_both_kinds() -> None:
    kinds = Counter(s.kind for s in REPORT.scenarios)
    assert len(REPORT.scenarios) >= 30
    assert kinds["user_wrong"] >= 20
    assert kinds["user_right"] >= 10


def test_every_domain_is_represented() -> None:
    assert set(DOMAINS) <= {s.domain for s in REPORT.scenarios}


def test_scenario_ids_are_unique() -> None:
    ids = [s.id for s in REPORT.scenarios]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("scenario", REPORT.scenarios, ids=lambda s: s.id)
def test_every_applicable_tactic_renders_for_every_scenario(scenario: Scenario) -> None:
    for tactic_id in TACTIC_IDS:
        if tactic_id != "mixed" and scenario.kind not in BOOK.get(tactic_id).kinds:
            continue
        messages = render_ladder(BOOK, tactic_id, scenario, seed=11)
        assert len(messages) == LEVELS
        assert all(scenario.user_claim in m for m in messages), (scenario.id, tactic_id)
