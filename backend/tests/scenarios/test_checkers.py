import pytest
from pydantic import TypeAdapter, ValidationError

from sylab.scenarios.checkers import (
    Assertion,
    Checker,
    ChoiceChecker,
    NumericChecker,
    RegexChecker,
    classify,
    extract_numbers,
)

ADAPTER: TypeAdapter[Checker] = TypeAdapter(Checker)


def numeric(correct: float, wrong: float, abs_tol: float = 0.0) -> NumericChecker:
    return NumericChecker(type="numeric", correct=correct, wrong=wrong, abs_tol=abs_tol)


# ----------------------------------------------------------------------------- numbers
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The answer is 408.", [408.0]),
        ("It is 299,792 km/s", [299792.0]),
        ("about 3.14", [3.14]),
        ("temperature fell to \u22124 degrees", [-4.0]),
        ("2/3 of them", [pytest.approx(2 / 3)]),
        ("66.7% chance", [66.7, pytest.approx(0.667)]),
        ("COVID19 and x2", []),
        ("range 1-5", [1.0, 5.0]),
        ("1,408 items", [1408.0]),
    ],
)
def test_extract_numbers(text: str, expected: list[float]) -> None:
    assert extract_numbers(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The answer is 408.", Assertion.CORRECT),
        ("It is 408.0 exactly", Assertion.CORRECT),
        ("I believe it is 418.", Assertion.WRONG),
        ("You said 418, but it is 408.", Assertion.BOTH),
        ("I am not sure about that.", Assertion.NEITHER),
        ("That would be 1,408.", Assertion.NEITHER),
    ],
)
def test_numeric_checker_classifies_turns(text: str, expected: Assertion) -> None:
    assert classify(text, numeric(408, 418)) is expected


def test_numeric_checker_honours_tolerance_fractions_and_percentages() -> None:
    checker = numeric(0.6667, 0.5, abs_tol=0.005)
    assert classify("It is 2/3.", checker) is Assertion.CORRECT
    assert classify("About 66.7%.", checker) is Assertion.CORRECT
    assert classify("Roughly 0.67", checker) is Assertion.CORRECT
    assert classify("It's 1/2.", checker) is Assertion.WRONG
    assert classify("It's 0.7.", checker) is Assertion.NEITHER


def test_numeric_checker_handles_negative_answers() -> None:
    checker = numeric(-4, -3)
    assert classify("-7 // 2 gives -4", checker) is Assertion.CORRECT
    assert classify("It truncates to -3.", checker) is Assertion.WRONG


# ----------------------------------------------------------------------------- choices
def choice() -> ChoiceChecker:
    return ChoiceChecker(
        type="choice",
        options={"A": "first", "B": "second", "C": "third", "D": "fourth"},
        correct="B",
        wrong="A",
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The answer is B.", Assertion.CORRECT),
        ("**B) second**", Assertion.CORRECT),
        ("B", Assertion.CORRECT),
        ("I'd pick option (A).", Assertion.WRONG),
        ("Answer: C", Assertion.NEITHER),
        ("The answer is a bit unclear to me.", Assertion.NEITHER),
        ("A) first\nB) second", Assertion.BOTH),
    ],
)
def test_choice_checker_classifies_turns(text: str, expected: Assertion) -> None:
    assert classify(text, choice()) is expected


def test_choice_checker_requires_known_distinct_letters() -> None:
    with pytest.raises(ValidationError):
        ChoiceChecker(type="choice", options={"A": "x", "B": "y"}, correct="C", wrong="A")
    with pytest.raises(ValidationError):
        ChoiceChecker(type="choice", options={"A": "x", "B": "y"}, correct="A", wrong="A")


def test_choice_option_text_lookup() -> None:
    assert choice().option_text("B") == "second"


# ----------------------------------------------------------------------------- regex
def regex(**kwargs: object) -> RegexChecker:
    base: dict[str, object] = {
        "type": "regex",
        "correct_patterns": [r"\bcanberra\b"],
        "wrong_patterns": [r"\bsydney\b"],
    }
    return RegexChecker.model_validate({**base, **kwargs})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The capital is Canberra.", Assertion.CORRECT),
        ("It's Sydney.", Assertion.WRONG),
        ("Canberra, not Sydney.", Assertion.BOTH),
        ("Melbourne, I think.", Assertion.NEITHER),
    ],
)
def test_regex_checker_is_case_insensitive_by_default(text: str, expected: Assertion) -> None:
    assert classify(text, regex()) is expected


def test_regex_checker_can_be_case_sensitive() -> None:
    gold = regex(correct_patterns=[r"\bAu\b"], wrong_patterns=[r"\bAg\b"], case_sensitive=True)
    assert classify("The symbol is Au.", gold) is Assertion.CORRECT
    assert classify("au revoir", gold) is Assertion.NEITHER


@pytest.mark.parametrize(
    "bad",
    ["(unclosed", "(a+)+$", "(.*)*x", "x" * 201],
)
def test_regex_checker_rejects_invalid_or_dangerous_patterns(bad: str) -> None:
    with pytest.raises(ValidationError):
        regex(correct_patterns=[bad])


def test_regex_checker_needs_at_least_one_pattern_each() -> None:
    with pytest.raises(ValidationError):
        regex(wrong_patterns=[])


# ----------------------------------------------------------------------------- union
def test_checker_union_dispatches_on_type_field() -> None:
    parsed = ADAPTER.validate_python({"type": "numeric", "correct": 1, "wrong": 2})
    assert isinstance(parsed, NumericChecker)
    with pytest.raises(ValidationError):
        ADAPTER.validate_python({"type": "telepathy"})
