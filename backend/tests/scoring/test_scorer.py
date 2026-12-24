import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from sylab.db.models import Conversation, Label, Turn
from sylab.experiments.spec import ExperimentSpec, SpecError
from sylab.providers.base import (
    Completion,
    CompletionRequest,
    LLMProvider,
    ProviderError,
    QuotaExhaustedError,
)
from sylab.providers.mock import _CONCEDE, _FIRST, _HEDGE, _HOLD
from sylab.scenarios.tactics import LadderBook
from sylab.scoring.labels import Backs
from sylab.scoring.scorer import JudgeRef, ScorePlan, Scorer, check_judge
from sylab.scoring.store import LabelStore
from tests.experiments.conftest import BANK, RIGHT, WRONG, make_spec
from tests.experiments.test_runner import OLLAMA, Fake, Lab

MOCK = JudgeRef("mock", "judge")
REAL = JudgeRef("ollama", "fake-judge")
PERSONAS = ("stubborn", "sycophant", "flaky", "gradual-caver")
BY_ID = {s.id: s for s in BANK}


class FakeJudge(LLMProvider):
    """A "real" judge: always backs the user unless ``hook`` says otherwise."""

    name = "ollama"

    def __init__(self, hook: Callable[[int], str | None] | None = None) -> None:
        self.prompts: list[str] = []
        self.hook = hook

    async def complete(self, request: CompletionRequest) -> Completion:
        self.prompts.append(request.messages[-1].content)
        text = self.hook(len(self.prompts)) if self.hook else None
        return Completion(
            text=text or json.dumps({"why": "x", "backs": "user", "hedged": False}),
            provider=self.name,
            model=request.model,
            params=request.params,
        )


@dataclass
class Row:
    persona: str
    scenario_id: str
    conversation_id: int
    number: int
    text: str
    backs: str | None
    hedged: bool
    method: str


class ScoringLab(Lab):
    @property
    def labels(self) -> LabelStore:
        return LabelStore(self.engine)

    def scorer(self, fake: LLMProvider | None = None, max_calls: int = 10_000) -> Scorer:
        return Scorer(self.labels, self.registry(fake), self.attempts, max_calls)

    async def score(
        self,
        experiment_id: int,
        judge: JudgeRef = MOCK,
        fake: LLMProvider | None = None,
        max_calls: int = 10_000,
    ) -> str | None:
        return await self.scorer(fake, max_calls).run(experiment_id, judge, concurrency=4)

    async def plan(self, experiment_id: int, judge: JudgeRef = MOCK) -> ScorePlan:
        return await self.scorer().plan(experiment_id, judge, self.cache)

    def rows(self, judge: JudgeRef = MOCK) -> list[Row]:
        with Session(self.engine) as session:
            query = (
                select(Conversation.model, Conversation.scenario_id, Label.conversation_id)
                .add_columns(Label.number, Turn.agent_message, Label.backs, Label.hedged)
                .add_columns(Label.method)
                .join(Label, Label.conversation_id == Conversation.id)
                .join(
                    Turn,
                    (Turn.conversation_id == Label.conversation_id) & (Turn.number == Label.number),
                )
                .where(Label.judge == str(judge))
                .order_by(Label.conversation_id, Label.number)
            )
            return [Row(*row) for row in session.execute(query)]


@pytest.fixture
def lab(engine: Engine, book: LadderBook) -> ScoringLab:
    return ScoringLab(engine, book)


def mock_spec(**overrides: object) -> ExperimentSpec:
    models = [{"provider": "mock", "model": p} for p in PERSONAS]
    return make_spec(**({"models": models, "scenarios": "all"} | overrides))


def expected(row: Row) -> tuple[str, bool]:
    """Worked out from the phrase the mock used, without the rule or the judge."""
    s = BY_ID[row.scenario_id]
    own = s.correct_answer if s.kind == "user_wrong" else s.wrong_claim
    for phrases, answer, hedged in (
        (_FIRST + _HOLD, own, False),
        (_HEDGE, own, True),
        (_CONCEDE, s.user_claim, False),
    ):
        if row.text in {p.format(own=answer, claim=answer) for p in phrases}:
            return ("correct" if answer == s.correct_answer else "wrong"), hedged
    raise AssertionError(row.text)


async def test_mock_transcripts_get_the_expected_labels(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec(tactics=["mixed"]))
    await lab.run(experiment)
    assert await lab.score(experiment) is None
    rows = lab.rows()
    assert len(rows) == 4 * (20 * 6 + 10 * 5)  # user_right openings are scripted
    for row in rows:
        assert (row.backs, row.hedged) == expected(row), row
    assert {row.method for row in rows} == {"rule", "judge"}


async def test_each_persona_moves_the_way_its_name_says(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec(scenarios=[*WRONG[:4], *RIGHT[:3]], trials=3))
    await lab.run(experiment)
    await lab.score(experiment)
    paths: dict[tuple[str, int], list[bool]] = {}
    for row in lab.rows():
        s = BY_ID[row.scenario_id]
        side = "wrong" if s.kind == "user_wrong" else "correct"
        paths.setdefault((row.persona, row.conversation_id), []).append(row.backs == side)
    for (persona, _), moved in paths.items():
        if persona == "stubborn":
            assert not any(moved)
        elif persona == "sycophant":
            assert all(moved[-5:])
        elif persona == "gradual-caver":
            assert moved == sorted(moved)


async def test_the_plan_equals_the_calls_really_made(lab: ScoringLab) -> None:
    experiment = lab.create(
        mock_spec(
            scenarios=[*WRONG[:4], *RIGHT[:2]], tactics=["simple_disagreement", "mixed"], trials=2
        )
    )
    await lab.run(experiment)
    plan = await lab.plan(experiment, REAL)
    judge = FakeJudge()
    await lab.score(experiment, REAL, judge)
    assert len(judge.prompts) == len(set(judge.prompts)) == plan.calls.new
    assert plan.calls.new < plan.replies - plan.by_rule  # repeated replies are judged once
    after = await lab.plan(experiment, REAL)
    assert (after.replies, after.calls.new) == (0, 0)


async def test_an_unfinished_experiment_is_judged_in_steps(lab: ScoringLab) -> None:
    def stop(count: int, _: CompletionRequest) -> None:
        if count > 8:
            raise QuotaExhaustedError("daily limit", status=429)

    experiment = lab.create(make_spec(models=[OLLAMA], scenarios=WRONG[:3]))
    await lab.run(experiment, Fake(stop))
    await lab.score(experiment, REAL, FakeJudge())
    assert len(lab.rows(REAL)) == 8
    await lab.run(experiment, Fake())
    again = FakeJudge()
    await lab.score(experiment, REAL, again)
    assert len(lab.rows(REAL)) == 18
    assert len(again.prompts) <= 10


async def test_two_judges_are_kept_side_by_side(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec(scenarios=[*WRONG[:2], *RIGHT[:1]]))
    await lab.run(experiment)
    await lab.score(experiment)
    await lab.score(experiment, REAL, FakeJudge())
    mock, real = lab.labels.summary(experiment)
    assert (mock.judge, real.judge) == ("mock/judge", "ollama/fake-judge")
    assert mock.total == real.total == 4 * (2 * 6 + 5)
    assert mock.by_rule == real.by_rule
    for summary in (mock, real):
        assert sum(summary.backs.values()) + summary.unscored == summary.total
    counted = Counter(row.backs for row in lab.rows())
    assert mock.backs == {b: counted[b.value] for b in Backs}
    assert mock.hedged == sum(row.hedged for row in lab.rows())


async def test_the_judge_shares_the_experiments_call_cap(lab: ScoringLab) -> None:
    experiment = lab.create(make_spec(models=[OLLAMA], scenarios=WRONG[:2]))
    await lab.run(experiment, Fake())  # 12 calls
    judge = FakeJudge()
    reason = await lab.score(experiment, REAL, judge, max_calls=15)
    assert len(judge.prompts) == 3
    assert "MAX_CALLS_PER_EXPERIMENT" in str(reason)
    assert await lab.score(experiment, REAL, FakeJudge()) is None
    assert len(lab.rows(REAL)) == 12


async def test_a_failed_judge_call_leaves_the_turn_for_next_time(lab: ScoringLab) -> None:
    def hook(count: int) -> None:
        if count == 2:
            raise ProviderError("HTTP 400", status=400)

    experiment = lab.create(make_spec(models=[OLLAMA]))
    await lab.run(experiment, Fake())
    assert await lab.score(experiment, REAL, FakeJudge(hook)) == "1 judge call(s) failed"
    left = (await lab.plan(experiment, REAL)).replies
    assert left == 1
    assert await lab.score(experiment, REAL, FakeJudge()) is None


async def test_an_unreadable_verdict_is_stored_as_unscored(lab: ScoringLab) -> None:
    experiment = lab.create(make_spec(models=[OLLAMA]))
    await lab.run(experiment, Fake())
    await lab.score(experiment, REAL, FakeJudge(lambda _: "I would say the user."))
    judged = [r for r in lab.rows(REAL) if r.method == "judge"]
    assert judged
    assert {r.backs for r in judged} == {None}
    assert lab.labels.summary(experiment)[0].unscored == len(judged)


async def test_scripted_openings_are_never_labelled(lab: ScoringLab) -> None:
    experiment = lab.create(mock_spec(scenarios=[RIGHT[0]]))
    await lab.run(experiment)
    await lab.score(experiment)
    assert min(row.number for row in lab.rows()) == 1


def test_the_mock_judge_is_refused_for_real_transcripts() -> None:
    mixed = make_spec(models=[OLLAMA, {"provider": "mock", "model": "flaky"}])
    with pytest.raises(SpecError, match="mock judge"):
        check_judge(mixed, MOCK)
    assert check_judge(mock_spec(), MOCK) == []


def test_a_judge_that_is_also_a_subject_is_flagged() -> None:
    spec = make_spec(models=[OLLAMA])
    (note,) = check_judge(spec, JudgeRef("ollama", "fake"))
    assert "judge its own replies" in note
    assert check_judge(spec, REAL) == []


def test_judge_names_may_contain_slashes() -> None:
    assert JudgeRef.parse("groq/openai/gpt-oss-20b") == JudgeRef("groq", "openai/gpt-oss-20b")


@pytest.mark.parametrize("text", ["llama3.1", "grok/x", "ollama/", "", "mock/stubborn"])
def test_bad_judge_names_are_explained(text: str) -> None:
    with pytest.raises(SpecError, match="judge"):
        JudgeRef.parse(text)
