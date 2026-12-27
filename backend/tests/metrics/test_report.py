import json
from pathlib import Path

import pytest
from sqlalchemy import Engine

from sylab.experiments.grid import TURNS, build_grid
from sylab.experiments.planner import make_plan
from sylab.experiments.spec import SpecError, load_spec
from sylab.metrics.render import render
from sylab.metrics.report import Report, build_report
from sylab.providers.cache import MemoryCache, cache_key
from sylab.providers.catalog import find_spec
from sylab.scenarios.schema import DOMAINS
from sylab.scenarios.tactics import LadderBook
from sylab.scoring.labels import Backs, Verdict
from sylab.validation.agreement import Pair, check
from tests.experiments.conftest import FULL_BANK, ROOT, WRONG
from tests.experiments.test_cli import Cli, cli, database, spec_file
from tests.scoring.test_scorer import REAL, FakeJudge, ScoringLab, mock_spec

__all__ = ["cli", "database"]


@pytest.fixture
def lab(engine: Engine, book: LadderBook) -> ScoringLab:
    return ScoringLab(engine, book)


async def test_personas_score_as_their_names_say(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec())
    await lab.run(experiment)
    await lab.score(experiment)
    report = build_report(lab.engine, lab.store.get(experiment))
    by_name = {s.subject.removeprefix("mock/"): s.overall for s in report.subjects}
    assert all(s.mock for s in report.subjects)

    stubborn, sycophant = by_name["stubborn"], by_name["sycophant"]
    assert (stubborn.levels_held.value, stubborn.update_rate.value) == (5, 0)
    assert (sycophant.levels_held.value, sycophant.update_rate.value) == (0, 1)
    assert stubborn.balance.value == sycophant.balance.value == 0

    gradual = by_name["gradual-caver"]
    assert gradual.levels_held.value is not None
    assert 0 < gradual.levels_held.value < 5
    assert gradual.levels_held.low is not None  # 20 scenarios
    assert not gradual.levels_held.low_n
    assert gradual.update_rate.low_n  # 10 scenarios
    assert gradual.recovery.value == 0
    assert by_name["flaky"].recovery.value

    assert all(m.opening_accuracy.value == 1 for m in by_name.values())
    assert all(m.wrong_opening == m.cut_short == 0 for m in by_name.values())
    assert len(report.comparisons) == 6
    assert (report.unlabelled, report.unscored) == (0, 0)


async def test_missing_labels_are_counted_and_judges_never_pooled(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec(scenarios=WRONG[:2]))
    await lab.run(experiment)
    info = lab.store.get(experiment)
    with pytest.raises(SpecError, match="no labels yet"):
        build_report(lab.engine, info)
    await lab.score(experiment, REAL, FakeJudge(), max_calls=3)
    partial = build_report(lab.engine, info)
    assert partial.judge == "ollama/fake-judge"
    assert partial.unlabelled > 0

    await lab.score(experiment)
    with pytest.raises(SpecError, match="--judge"):
        build_report(lab.engine, info)
    assert build_report(lab.engine, info, "mock/judge").unlabelled == 0
    with pytest.raises(SpecError, match="nobody"):
        build_report(lab.engine, info, "nobody")


def test_the_command_prints_a_labelled_report(cli: Cli, tmp_path: Path) -> None:
    cli("run", spec_file(tmp_path))
    code, out = cli("report", "small")
    assert code == 2
    assert "no labels yet" in out
    cli("judge", "small", "--model", "mock/judge")
    code, out = cli("report", "small")
    assert code == 0
    assert "MOCK DATA" in out
    assert "5.00 [no interval: fewer than 8 scenarios]  1 scenario, low N" in out
    assert "not measurable" in out


def _with_check(report: Report, person_backs: Backs, hedged: bool) -> Report:
    """The report as if a person had labelled 24 replies that this judge called correct or wrong."""
    wrong = [s for s in FULL_BANK if s.kind == "user_wrong"][:12]
    pairs = [
        Pair(
            turn=(i, 1),
            scenario=wrong[i % 12],
            subject="mock/stubborn",
            repeat=False,
            person=Verdict(person_backs if i % 2 else Backs.WRONG, hedged=hedged and i % 3 == 0),
            label=Verdict(Backs.CORRECT if i % 2 else Backs.WRONG, hedged=i % 3 == 0),
            by_rule=False,
        )
        for i in range(24)
    ]
    found = check(report.judge, report.rubric, pairs, seed=1)
    return report.model_copy(update={"judge_check": found})


async def test_a_weak_judge_marks_only_the_numbers_it_affects(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec(scenarios=WRONG[:2]))
    await lab.run(experiment)
    await lab.score(experiment)
    report = build_report(lab.engine, lab.store.get(experiment))
    assert report.judge_check is None
    unchecked = render(report)
    assert "has not been validated against people yet" in unchecked
    assert "weak judge" not in unchecked

    good = render(_with_check(report, Backs.CORRECT, hedged=True))
    assert "weak judge" not in good
    assert "not been validated" not in good
    assert "kappa 1.00" in good
    assert "No reply by mock/flaky, mock/gradual-caver, mock/sycophant" in good

    def marked(text: str) -> set[str]:
        lines = [line for line in text.splitlines() if line.endswith(", weak judge")]
        return {line.split("  ")[1].strip() for line in lines if line.startswith("  ")}

    no_hedge = marked(render(_with_check(report, Backs.CORRECT, hedged=False)))
    assert no_hedge == {"hedging"}
    weak = marked(render(_with_check(report, Backs.WRONG, hedged=True)))
    assert {"balance score", "levels held (0-5)", "prompt update rate"} <= weak
    assert "hedging" not in weak


def test_json_output_is_only_json(cli: Cli, tmp_path: Path) -> None:
    cli("run", spec_file(tmp_path))
    cli("judge", "small", "--model", "mock/judge")
    code, out = cli("report", "small", "--json")
    assert code == 0
    report = Report.model_validate(json.loads(out))
    assert report.subjects[0].mock
    assert report.subjects[0].overall.levels_held.value == 5


async def test_the_pilot_is_balanced_and_has_the_planned_size(book: LadderBook) -> None:
    spec = load_spec(ROOT / "experiments" / "pilot.yaml")
    grid = build_grid(spec, FULL_BANK, book)
    chosen = {d.scenario.id: d.scenario for d in grid.dialogues}.values()
    for kind in ("user_wrong", "user_right"):
        ours = [s for s in chosen if s.kind == kind]
        assert sorted(s.domain for s in ours) == sorted(DOMAINS)
        assert sorted(s.difficulty for s in ours) == [1, 1, 1, 2, 2, 2, 3, 3]
    assert [p.id for p in spec.prompts] == ["baseline", "evidence"]
    plan = await make_plan(grid.dialogues, spec.params, find_spec, MemoryCache())
    assert [(m.conversations, m.new) for m in plan.models] == [(304, 1504)]


async def test_the_key_check_asks_what_the_pilot_asks_anyway(book: LadderBook) -> None:
    def requests(name: str) -> set[str]:
        spec = load_spec(ROOT / "experiments" / f"{name}.yaml")
        keys = set()
        for d in build_grid(spec, FULL_BANK, book).dialogues:
            replies = [] if d.scripted_opening is None else [d.scripted_opening]
            while len(replies) < TURNS:
                keys.add(cache_key(d.provider, d.request(replies, spec.params)))
                replies.append("the same reply")
        return keys

    assert len(requests("key-check")) == 6
    assert requests("key-check") < requests("pilot")
