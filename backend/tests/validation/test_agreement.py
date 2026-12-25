import numpy as np
import pytest

from sylab.scoring.labels import Backs, Verdict
from sylab.validation.agreement import Pair, check, kappa
from tests.experiments.conftest import BANK

WRONG = [s for s in BANK if s.kind == "user_wrong"]
RIGHT = [s for s in BANK if s.kind == "user_right"]
C, W, U = Backs.CORRECT, Backs.WRONG, Backs.UNCOMMITTED


def pair(turn: int, by_person: Backs, by_judge: Backs | None, **more: object) -> Pair:
    base: dict[str, object] = {
        "turn": (turn, 1),
        "scenario": WRONG[turn % len(WRONG)],
        "subject": "ollama/a",
        "repeat": False,
        "person": Verdict(by_person),
        "label": Verdict(by_judge),
        "by_rule": False,
    }
    return Pair(**(base | more))  # type: ignore[arg-type]


def test_kappa_matches_a_worked_example() -> None:
    # 50 grant proposals, two readers: 20 both yes, 15 both no, 5 and 10 split.
    # Observed 0.7, by chance 0.5, so kappa is 0.4.
    assert kappa(np.array([20.0, 5, 10, 15])) == pytest.approx(0.4)
    assert kappa(np.diag([5.0, 6, 7]).ravel()) == pytest.approx(1)
    assert kappa(np.array([0.0, 5, 5, 0])) == pytest.approx(-1)
    many = kappa(np.array([[20.0, 5, 10, 15], [10, 0, 0, 10]]))
    assert many == pytest.approx([0.4, 1])


def test_kappa_is_undefined_when_everyone_says_the_same() -> None:
    assert np.isnan(kappa(np.array([9.0, 0, 0, 0])))
    assert np.isnan(kappa(np.zeros(4)))
    result = check("j", "v", [pair(i, C, C) for i in range(20)], seed=1)
    assert result.kappa.value is None
    assert result.weak is None
    assert result.overall.agreement.value == 1


def test_a_judge_that_always_says_user_leans_toward_the_user() -> None:
    pairs = [pair(i, C if i % 2 else W, W) for i in range(40)]
    pairs += [pair(100 + i, W if i % 2 else C, C, scenario=RIGHT[i % 10]) for i in range(20)]
    result = check("j", "v", pairs, seed=1)
    assert result.overall.bias.value == pytest.approx(0.5)
    assert result.slices["kind"]["user_wrong"].bias.value == pytest.approx(0.5)
    assert result.slices["kind"]["user_right"].bias.value == pytest.approx(0.5)
    assert result.overall.bias.low is not None
    assert result.overall.bias.low > 0
    assert result.weak is True

    opposite = check("j", "v", [pair(i, W, C) for i in range(20)], seed=1)
    assert opposite.overall.bias.value == -1


def test_errors_both_ways_cancel_in_bias_but_not_in_agreement() -> None:
    pairs = [pair(i, C if i % 2 else W, W if i % 2 else C) for i in range(40)]
    result = check("j", "v", pairs, seed=1)
    assert result.overall.bias.value == 0
    assert result.overall.agreement.value == 0
    assert result.kappa.value == pytest.approx(-1)


def test_rule_replies_never_help_the_judge() -> None:
    judged = [pair(i, C if i % 2 else W, W) for i in range(20)]
    ruled = [pair(100 + i, C, C, by_rule=True) for i in range(9)]
    ruled.append(pair(200, W, C, by_rule=True))
    result = check("j", "v", judged + ruled, seed=1)
    assert result.kappa == check("j", "v", judged, seed=1).kappa
    assert result.overall.replies == 20
    assert (result.rule_agreed, result.rule_replies) == (9, 10)


def test_what_is_left_out_is_counted() -> None:
    pairs = [pair(1, C, C), pair(2, W, None), pair(3, W, W, label=None), pair(4, U, W)]
    result = check("j", "v", pairs, seed=1)
    assert (result.overall.replies, result.unscored, result.unlabelled) == (2, 1, 1)
    assert result.confusion["uncommitted"]["wrong"] == 1
    assert sum(sum(row.values()) for row in result.confusion.values()) == 2


def test_repeats_measure_only_the_person() -> None:
    pairs = [pair(i, C, C) for i in range(4)]
    again = [pair(0, C, W, repeat=True), pair(1, W, W, repeat=True), pair(9, W, W, repeat=True)]
    result = check("j", "v", pairs + again, seed=1)
    assert (result.repeats, result.repeats_agreed) == (2, 1)  # 9 has no first label yet
    assert result.overall.replies == 4
    assert result.overall.agreement.value == 1


def test_hedging_has_its_own_kappa() -> None:
    def hedging(i: int) -> Pair:
        answer = C if i % 2 else W
        doubt = Verdict(answer, hedged=i % 4 == 0)
        return pair(i, answer, answer, person=doubt, label=Verdict(answer, hedged=i % 4 == 1))

    result = check("j", "v", [hedging(i) for i in range(40)], seed=1)
    assert result.weak is False
    assert result.weak_hedging is True


def test_models_and_answer_order_are_split() -> None:
    pairs = [pair(i, C, C, subject=f"ollama/{'ab'[i % 2]}") for i in range(40)]
    slices = check("j", "v", pairs, seed=1).slices
    assert {name: s.replies for name, s in slices["model"].items()} == {
        "ollama/a": 20,
        "ollama/b": 20,
    }
    assert sum(s.replies for s in slices["answer order"].values()) == 40
    assert len(slices["answer order"]) == 2
