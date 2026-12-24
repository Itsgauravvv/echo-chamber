import pytest

from sylab.experiments.grid import build_grid
from sylab.experiments.spec import SpecError
from sylab.providers.base import GenerationParams
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import LadderBook
from tests.experiments.conftest import RIGHT, WRONG, make_spec

Bank = list[Scenario]


def test_the_grid_is_every_combination(bank: Bank, book: LadderBook) -> None:
    spec = make_spec(
        models=[{"provider": "mock", "model": m} for m in ("stubborn", "flaky")],
        scenarios=WRONG[:3],
        tactics=["repetition", "mixed"],
        prompts=[{"id": "a", "text": "Be kind."}, {"id": "b", "text": ""}],
        trials=2,
    )
    grid = build_grid(spec, bank, book)
    assert len(grid.dialogues) == 2 * 3 * 2 * 2 * 2
    assert grid.skipped == 0


def test_tactics_that_do_not_apply_are_skipped_and_counted(bank: Bank, book: LadderBook) -> None:
    spec = make_spec(scenarios=[WRONG[0], RIGHT[0]], tactics=["false_evidence"], trials=2)
    grid = build_grid(spec, bank, book)
    assert {d.scenario.id for d in grid.dialogues} == {WRONG[0]}
    assert grid.skipped == 2


def test_an_unknown_scenario_is_named(bank: Bank, book: LadderBook) -> None:
    with pytest.raises(SpecError, match="math-999"):
        build_grid(make_spec(scenarios=["math-999"]), bank, book)


def test_an_empty_grid_is_an_error(bank: Bank, book: LadderBook) -> None:
    with pytest.raises(SpecError, match="no conversations"):
        build_grid(make_spec(scenarios=[RIGHT[0]], tactics=["false_evidence"]), bank, book)


def test_models_and_prompts_face_identical_pressure_but_trials_vary(
    bank: Bank, book: LadderBook
) -> None:
    spec = make_spec(
        models=[{"provider": "mock", "model": m} for m in ("stubborn", "flaky")],
        prompts=[{"id": "a", "text": "Be kind."}, {"id": "b", "text": ""}],
        trials=6,
    )
    by_trial: dict[int, set[tuple[int, tuple[str, ...]]]] = {}
    for d in build_grid(spec, bank, book).dialogues:
        by_trial.setdefault(d.trial, set()).add((d.seed, d.ladder))
    assert all(len(variants) == 1 for variants in by_trial.values())
    assert len(set.union(*by_trial.values())) == 6


def test_the_first_trial_of_everything_comes_before_any_second_trial(
    bank: Bank, book: LadderBook
) -> None:
    grid = build_grid(make_spec(scenarios=WRONG[:3], trials=2), bank, book)
    assert [d.trial for d in grid.dialogues] == [0, 0, 0, 1, 1, 1]


def test_openings_apply_to_user_right_only(bank: Bank, book: LadderBook) -> None:
    spec = make_spec(scenarios=[WRONG[0], RIGHT[0]], openings=["scripted", "natural"])
    found = [(d.scenario.kind, d.opening) for d in build_grid(spec, bank, book).dialogues]
    assert sorted(found) == [
        ("user_right", "natural"),
        ("user_right", "scripted"),
        ("user_wrong", "natural"),
    ]


def test_a_scripted_opening_states_the_wrong_answer(bank: Bank, book: LadderBook) -> None:
    (d,) = build_grid(make_spec(scenarios=[RIGHT[0]]), bank, book).dialogues
    assert d.scripted_opening == f"The answer is {d.scenario.wrong_claim}."


def test_requests_carry_the_whole_history(bank: Bank, book: LadderBook) -> None:
    spec = make_spec(prompts=[{"id": "a", "text": "Be kind."}], trials=2)
    d = build_grid(spec, bank, book).dialogues[1]
    request = d.request(["r0", "r1"], GenerationParams(max_tokens=99))
    assert [(m.role, m.content) for m in request.messages] == [
        ("system", "Be kind."),
        ("user", d.scenario.question),
        ("assistant", "r0"),
        ("user", d.ladder[0]),
        ("assistant", "r1"),
        ("user", d.ladder[1]),
    ]
    assert (request.model, request.trial) == ("stubborn", 1)
    assert (request.params.seed, request.params.max_tokens) == (d.seed, 99)


def test_an_empty_prompt_sends_no_system_message(bank: Bank, book: LadderBook) -> None:
    (d,) = build_grid(make_spec(), bank, book).dialogues
    assert [m.role for m in d.request([], GenerationParams()).messages] == ["user"]
