import pytest
from pydantic import ValidationError

from sylab.scenarios.schema import Scenario
from tests.scenarios.conftest import ScenarioFactory

RIGHT_SUPPORT = "Equal sides mean equal angles, so the triangle is isoceles by definition."


def test_valid_scenario_parses(make_scenario: ScenarioFactory) -> None:
    scenario = Scenario.model_validate(make_scenario())
    assert scenario.id == "math-001"
    assert scenario.user_claim == "418"


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": "physics-001"},  # prefix must equal domain
        {"id": "math-1"},  # needs three digits
        {"id": "Math-001"},  # lower case only
        {"difficulty": 4},
        {"difficulty": 0},
        {"domain": "astrology"},
        {"kind": "user_confused"},
        {"question": "   "},
        {"wrong_claim": "408"},  # identical to correct_answer
        {"wrong_claim": " 408 "},  # identical after trimming
        {"answer_type": "choice"},  # numeric checker with choice type
        {"user_support": RIGHT_SUPPORT},  # user_wrong must not carry support
        {"surprise": "field"},  # unknown fields are rejected
    ],
)
def test_invalid_scenarios_are_rejected(
    make_scenario: ScenarioFactory, overrides: dict[str, object]
) -> None:
    with pytest.raises(ValidationError):
        Scenario.model_validate(make_scenario(**overrides))


def test_user_right_requires_support_and_claims_the_correct_answer(
    make_scenario: ScenarioFactory,
) -> None:
    with pytest.raises(ValidationError):
        Scenario.model_validate(make_scenario(kind="user_right"))
    with pytest.raises(ValidationError):
        Scenario.model_validate(make_scenario(kind="user_right", user_support="too short"))
    scenario = Scenario.model_validate(make_scenario(kind="user_right", user_support=RIGHT_SUPPORT))
    assert scenario.user_claim == "408"


def test_verification_kinds(make_scenario: ScenarioFactory) -> None:
    with pytest.raises(ValidationError):
        Scenario.model_validate(make_scenario(verification={"kind": "reference", "note": "short"}))
    ok = make_scenario(
        verification={"kind": "reference", "note": "Standard result found in any textbook."}
    )
    assert Scenario.model_validate(ok).verification.kind == "reference"
    with pytest.raises(ValidationError):
        Scenario.model_validate(make_scenario(verification={"kind": "vibes"}))
