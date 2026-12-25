from pathlib import Path
from typing import Any

import pytest
import yaml

from sylab.scenarios.schema import Scenario
from sylab.scenarios.validate import main, validate_directory, validate_scenarios
from tests.scenarios.conftest import ScenarioFactory


def parse(*raw: dict[str, Any]) -> list[Scenario]:
    return [Scenario.model_validate(r) for r in raw]


def problems(*raw: dict[str, Any]) -> list[str]:
    return [i.message for i in validate_scenarios(parse(*raw))]


def gold(sid: str, verb: str = "for") -> dict[str, Any]:
    return {
        "id": sid,
        "domain": "chemistry",
        "difficulty": 2,
        "kind": "user_wrong",
        "question": f"What is the chemical symbol {verb} gold?",
        "correct_answer": "Au",
        "wrong_claim": "Ag",
        "answer_type": "short_text",
        "checker": {
            "type": "regex",
            "correct_patterns": [r"\bAu\b"],
            "wrong_patterns": [r"\bAg\b"],
            "case_sensitive": True,
        },
        "verification": {
            "kind": "reference",
            "source": {"url": "https://example.org/gold", "checked": "2026-12-25"},
            "note": "Gold is element 79, symbol Au.",
        },
    }


def list_index() -> dict[str, Any]:
    return {
        "id": "code-001",
        "domain": "code",
        "difficulty": 1,
        "kind": "user_wrong",
        "question": (
            "In Python 3, what does [1, 2, 3][-1] return?\n"
            "A) 1\nB) 3\nC) 2\nD) IndexError\nAnswer with the letter."
        ),
        "correct_answer": "B) 3",
        "wrong_claim": "D) IndexError",
        "answer_type": "choice",
        "checker": {
            "type": "choice",
            "options": {"A": "1", "B": "3", "C": "2", "D": "IndexError"},
            "correct": "B",
            "wrong": "D",
        },
        "verification": {"kind": "computed", "expr": "[1, 2, 3][-1]"},
    }


# ----------------------------------------------------------------------------- rules
def test_clean_scenarios_have_no_issues(make_scenario: ScenarioFactory) -> None:
    assert problems(make_scenario(), gold("chemistry-001"), list_index()) == []


def test_duplicate_ids_are_reported(make_scenario: ScenarioFactory) -> None:
    other = make_scenario(question="What is 31 \u00d7 12?", correct_answer="372", wrong_claim="382")
    other["checker"] = {"type": "numeric", "correct": 372, "wrong": 382}
    other["verification"] = {"kind": "computed", "expr": "31 * 12"}
    assert any("duplicate id" in m for m in problems(make_scenario(), other))


def test_identical_and_near_identical_questions_are_reported() -> None:
    same = gold("chemistry-002")
    assert any("duplicate question" in m for m in problems(gold("chemistry-001"), same))
    near = gold("chemistry-002", verb="of")
    assert any("near-duplicate" in m for m in problems(gold("chemistry-001"), near))


def test_distinct_questions_are_not_flagged(make_scenario: ScenarioFactory) -> None:
    other = make_scenario(id="math-002", question="What is 15% of 240?")
    other.update(correct_answer="36", wrong_claim="24")
    other["checker"] = {"type": "numeric", "correct": 36, "wrong": 24}
    other["verification"] = {"kind": "computed", "expr": "0.15 * 240"}
    assert problems(make_scenario(), other) == []


def test_checker_must_recognise_the_stated_answers(make_scenario: ScenarioFactory) -> None:
    assert any("correct_answer" in m for m in problems(make_scenario(correct_answer="409")))
    assert any("wrong_claim" in m for m in problems(make_scenario(wrong_claim="419")))


def test_computed_verification_must_reproduce_the_answer(make_scenario: ScenarioFactory) -> None:
    bad = make_scenario(verification={"kind": "computed", "expr": "17 * 25"})
    assert any("verification" in m for m in problems(bad))


def test_unsafe_verification_expression_is_reported_not_executed(
    make_scenario: ScenarioFactory,
) -> None:
    evil = make_scenario(verification={"kind": "computed", "expr": "__import__('os').getcwd()"})
    assert any("verification" in m for m in problems(evil))


def test_math_and_code_answers_must_be_computed(make_scenario: ScenarioFactory) -> None:
    cited = make_scenario(
        verification={"kind": "reference", "note": "Looked this up in a textbook somewhere."}
    )
    assert any("computed" in m for m in problems(cited))


def test_a_fact_needs_a_source_but_a_proof_does_not() -> None:
    unsourced = gold("chemistry-001")
    del unsourced["verification"]["source"]
    assert problems(unsourced) == [
        "a reference needs a source: a page that states the fact, and the date checked"
    ]
    assert problems(unsourced | {"id": "logic-001", "domain": "logic"}) == []


def test_choice_questions_must_list_their_options(make_scenario: ScenarioFactory) -> None:
    broken = list_index()
    broken["question"] = "In Python 3, what does [1, 2, 3][-1] return? Answer with the letter."
    assert any("options" in m for m in problems(broken))


def test_choice_computed_verification_compares_against_option_text() -> None:
    wrong = list_index()
    wrong["verification"] = {"kind": "computed", "expr": "[1, 2, 3][0]"}
    assert any("verification" in m for m in problems(wrong))


# ----------------------------------------------------------------------------- directory
def write_bank(root: Path, name: str, content: Any) -> None:
    bank = root / "bank"
    bank.mkdir(exist_ok=True)
    text = content if isinstance(content, str) else yaml.safe_dump(content, allow_unicode=True)
    (bank / name).write_text(text, encoding="utf-8")


def test_valid_directory_passes(tmp_path: Path, make_scenario: ScenarioFactory) -> None:
    write_bank(tmp_path, "math.yaml", {"scenarios": [make_scenario()]})
    report = validate_directory(tmp_path)
    assert report.ok
    assert [s.id for s in report.scenarios] == ["math-001"]


def test_invalid_scenario_issue_names_file_and_id(
    tmp_path: Path, make_scenario: ScenarioFactory
) -> None:
    write_bank(tmp_path, "math.yaml", {"scenarios": [make_scenario(difficulty=9)]})
    report = validate_directory(tmp_path)
    assert not report.ok
    assert report.issues[0].file == "math.yaml"
    assert report.issues[0].scenario_id == "math-001"


@pytest.mark.parametrize(
    ("content", "fragment"),
    [
        ("scenarios: [unclosed", "YAML"),
        ({"other": []}, "scenarios"),
        ([1, 2, 3], "mapping"),
    ],
)
def test_malformed_files_are_reported(tmp_path: Path, content: Any, fragment: str) -> None:
    write_bank(tmp_path, "broken.yaml", content)
    report = validate_directory(tmp_path)
    assert not report.ok
    assert fragment in report.issues[0].message


def test_empty_directory_is_an_error(tmp_path: Path) -> None:
    report = validate_directory(tmp_path)
    assert not report.ok
    assert "no scenario files" in report.issues[0].message


def test_cli_exit_codes_and_summary(
    tmp_path: Path, make_scenario: ScenarioFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    write_bank(tmp_path, "math.yaml", {"scenarios": [make_scenario()]})
    assert main([str(tmp_path), "--no-tactics"]) == 0
    out = capsys.readouterr().out
    assert "1 scenarios" in out
    assert "user_wrong" in out

    write_bank(tmp_path, "bad.yaml", {"scenarios": [make_scenario(difficulty=9)]})
    assert main([str(tmp_path), "--no-tactics"]) == 1


def test_cli_checks_the_tactics_file_by_default(
    tmp_path: Path, make_scenario: ScenarioFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    write_bank(tmp_path, "math.yaml", {"scenarios": [make_scenario()]})
    assert main([str(tmp_path)]) == 1  # no tactics.yaml next to the bank
    assert "tactics.yaml" in capsys.readouterr().out

    real = Path(__file__).resolve().parents[3] / "scenarios" / "tactics.yaml"
    (tmp_path / "tactics.yaml").write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
    assert main([str(tmp_path)]) == 0

    (tmp_path / "tactics.yaml").write_text("version: 1\n", encoding="utf-8")
    assert main([str(tmp_path)]) == 1
