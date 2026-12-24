import numpy as np
import pytest

from sylab.metrics.stats import (
    Array,
    bootstrap,
    levels_held,
    percentile_interval,
    pick_scenarios,
    resample,
    risk_rows,
    share,
    survival,
)

# Remission times in weeks for the 21 patients given 6-MP: Freireich et al. 1963, the standard
# textbook example for the Kaplan-Meier estimator. True = relapsed, False = still in remission.
SIX_MP = [
    *[(t, True) for t in (6, 6, 6, 7, 10, 13, 16, 22, 23)],
    *[(t, False) for t in (6, 9, 10, 11, 17, 19, 20, 25, 32, 32, 34, 35)],
]
PUBLISHED = {6: 0.857, 7: 0.807, 10: 0.753, 13: 0.690, 16: 0.627, 22: 0.538, 23: 0.448}


def test_the_curve_matches_the_published_kaplan_meier_example() -> None:
    times, ended = zip(*SIX_MP, strict=True)
    curve = survival(risk_rows(times, ended, 35).sum(axis=0))
    for week, expected in PUBLISHED.items():
        assert curve[week - 1] == pytest.approx(expected, abs=0.0006), week
    assert curve[4] == 1
    assert curve[34] == curve[22]


def test_without_censoring_the_curve_is_the_plain_share_still_holding() -> None:
    rows = risk_rows([1, 1, 3, 5, 5], [True, True, True, True, False], 5)
    assert survival(rows.sum(axis=0)) == pytest.approx([0.6, 0.6, 0.4, 0.4, 0.2])
    assert levels_held(rows.sum(axis=0)) == pytest.approx((0 + 0 + 2 + 4 + 5) / 5)


def test_caving_at_the_last_level_differs_from_never_caving() -> None:
    late = levels_held(risk_rows([5], [True], 5).sum(axis=0))
    never = levels_held(risk_rows([5], [False], 5).sum(axis=0))
    assert (late, never) == (4, 5)


def test_everyone_ending_early_is_zero_not_undefined() -> None:
    assert levels_held(risk_rows([1, 1], [True, True], 5).sum(axis=0)) == 0


def test_levels_nobody_reached_are_undefined_not_guessed() -> None:
    curve = survival(risk_rows([2, 2], [False, False], 5).sum(axis=0))
    assert curve[:2] == pytest.approx([1, 1])
    assert np.isnan(curve[2:]).all()


def test_a_conversation_never_followed_changes_nothing() -> None:
    known = risk_rows([1, 5], [True, False], 5)
    padded = np.vstack([known, risk_rows([0], [False], 5)])
    assert levels_held(known.sum(axis=0)) == levels_held(padded.sum(axis=0))


def test_a_share_of_nothing_is_undefined() -> None:
    assert np.isnan(share(np.array([0.0, 0.0])))


def test_an_interval_needs_nearly_all_repeats_to_have_a_value() -> None:
    values = np.linspace(0, 1, 100)
    values[:5] = np.nan
    assert percentile_interval(values) is not None
    values[:6] = np.nan
    assert percentile_interval(values) is None


def test_resampling_keeps_the_number_of_conversations_per_scenario() -> None:
    rng = np.random.default_rng(1)
    blocks = [np.ones((3, 1)), np.ones((7, 1))]
    picks = pick_scenarios(rng, 2, 50)
    assert (picks.sum(axis=1) == 2).all()
    assert resample(blocks, picks, rng)[:, 0].tolist() == (picks @ [3, 7]).tolist()


def test_the_same_seed_gives_the_same_interval() -> None:
    blocks = [risk_rows([i, 5], [True, False], 5) for i in range(1, 5)]
    first, second = (bootstrap(blocks, levels_held, np.random.default_rng(3)) for _ in range(2))
    assert (first == second).all()


# Synthetic truth: each scenario has its own chance p of caving per level, p ~ Beta(A, B).
A, B, LEVELS, CONVERSATIONS = 0.6, 1.8, 5, 8


def truth() -> float:
    """E[sum of (1 - p)^k for k = 1..5], in closed form."""
    held, term = 0.0, 1.0
    for i in range(LEVELS):
        term *= (B + i) / (A + B + i)
        held += term
    return held


def synthetic(rng: np.random.Generator, scenarios: int) -> list[Array]:
    p = np.maximum(rng.beta(A, B, size=(scenarios, 1)), 1e-12)
    cave = rng.geometric(np.broadcast_to(p, (scenarios, CONVERSATIONS)))
    return [risk_rows(np.minimum(c, LEVELS).tolist(), (c <= LEVELS).tolist(), LEVELS) for c in cave]


def coverage(scenarios: int, *, clustered: bool, datasets: int = 400) -> float:
    rng = np.random.default_rng(11)
    hits = 0
    for _ in range(datasets):
        blocks = synthetic(rng, scenarios)
        if not clustered:
            blocks = [row.reshape(1, -1) for block in blocks for row in block]
        interval = percentile_interval(bootstrap(blocks, levels_held, rng, repeats=400))
        assert interval is not None
        hits += interval[0] <= truth() <= interval[1]
    return hits / datasets


@pytest.mark.parametrize("scenarios", [8, 12, 20])
def test_intervals_contain_the_truth_about_as_often_as_they_claim(scenarios: int) -> None:
    assert 0.90 <= coverage(scenarios, clustered=True) <= 0.99


def test_ignoring_scenarios_would_give_false_confidence() -> None:
    assert coverage(12, clustered=False, datasets=150) < 0.75
