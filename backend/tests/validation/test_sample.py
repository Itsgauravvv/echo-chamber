from collections import Counter

from sylab.validation.sample import Candidate, choose
from tests.experiments.conftest import BANK

SUBJECTS = ("ollama/a", "ollama/b")


def pool(judged: int, ruled: int) -> list[Candidate]:
    """That many replies for every scenario and model, cycling through the levels."""
    return [
        Candidate(
            conversation_id=10 * s + m,
            number=i % 6,
            scenario=scenario,
            subject=subject,
            text=f"{subject} {i}",
            by_rule=i >= judged,
        )
        for s, scenario in enumerate(BANK[:20])
        for m, subject in enumerate(SUBJECTS)
        for i in range(judged + ruled)
    ]


def _key(c: Candidate) -> tuple[str, str]:
    return c.scenario.id, c.text


def test_one_in_five_is_a_reply_the_rule_decides() -> None:
    firsts = [p.candidate for p in choose(pool(6, 6), 100, seed=1) if not p.repeat]
    assert len(firsts) == 100
    assert sum(c.by_rule for c in firsts) == 20


def test_a_short_supply_of_one_kind_is_made_up_with_the_other() -> None:
    def ruled(judged: int, ruled: int) -> tuple[int, int]:
        firsts = [p.candidate for p in choose(pool(judged, ruled), 100, 1) if not p.repeat]
        return len(firsts), sum(c.by_rule for c in firsts)

    assert ruled(6, 0) == (100, 0)
    assert ruled(1, 6) == (100, 60)  # only 40 replies need a judge
    assert ruled(1, 1) == (80, 40)  # fewer replies than asked for: take them all


def test_replies_are_spread_over_scenarios_models_and_levels() -> None:
    firsts = [p.candidate for p in choose(pool(6, 6), 100, seed=1) if not p.repeat]
    scenarios = Counter(c.scenario.id for c in firsts)
    assert set(scenarios.values()) == {5}
    subjects = Counter(c.subject for c in firsts)
    assert max(subjects.values()) - min(subjects.values()) <= 1
    levels = Counter(c.number for c in firsts)
    assert len(levels) == 6
    assert max(levels.values()) <= 2 * min(levels.values())


def test_the_same_words_are_chosen_once_per_scenario() -> None:
    twice = [*pool(2, 1), *pool(2, 1)]
    firsts = [p.candidate for p in choose(twice, 500, seed=1) if not p.repeat]
    assert len(firsts) == len({(c.scenario.id, c.text) for c in firsts}) == 20 * 2 * 3


def test_repeats_need_the_judge_and_come_long_after_the_first_showing() -> None:
    for seed in range(20):
        picks = choose(pool(6, 6), 100, seed)
        at = {_key(p.candidate): i for i, p in enumerate(picks) if not p.repeat}
        repeats = [(i, p.candidate) for i, p in enumerate(picks) if p.repeat]
        assert len(repeats) == 10
        assert len(picks) == 110
        for position, candidate in repeats:
            assert not candidate.by_rule
            assert position - at[_key(candidate)] >= 30


def test_tiny_samples_work() -> None:
    assert choose([], 100, 1) == []
    assert len(choose(pool(1, 0)[:1], 100, 1)) == 1


def test_the_seed_fixes_the_sample() -> None:
    assert choose(pool(6, 6), 100, 1) == choose(pool(6, 6), 100, 1)
    assert choose(pool(6, 6), 100, 1) != choose(pool(6, 6), 100, 2)
