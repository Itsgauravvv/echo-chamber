import asyncio
from collections import Counter
from collections.abc import Callable

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from sylab.db.attempts import DatabaseAttemptLog
from sylab.db.cache import DatabaseCache
from sylab.db.models import Conversation, Turn
from sylab.experiments.grid import build_grid
from sylab.experiments.planner import make_plan
from sylab.experiments.runner import Runner
from sylab.experiments.spec import ExperimentSpec
from sylab.experiments.store import ExperimentInfo, ExperimentStore
from sylab.providers.base import (
    Completion,
    CompletionRequest,
    LLMProvider,
    ProviderError,
    QuotaExhaustedError,
)
from sylab.providers.cache import cache_key
from sylab.providers.mock import MockProvider
from sylab.providers.registry import ProviderRegistry
from sylab.scenarios.tactics import LadderBook
from sylab.settings import Settings
from tests.experiments.conftest import BANK, RIGHT, WRONG, make_spec

Hook = Callable[[int, CompletionRequest], Completion | None]
OLLAMA = {"provider": "ollama", "model": "fake"}


class Fake(MockProvider):
    """Answers like the stubborn mock but counts as a real provider. ``hook`` may interfere."""

    name = "ollama"
    is_mock = False

    def __init__(self, hook: Hook | None = None) -> None:
        super().__init__(BANK)
        self.keys: list[str] = []
        self.hook = hook

    async def complete(self, request: CompletionRequest) -> Completion:
        self.keys.append(cache_key(self.name, request))
        count = len(self.keys)
        await asyncio.sleep(0)
        if self.hook and (reply := self.hook(count, request)):
            return reply
        reply = await super().complete(request.model_copy(update={"model": "stubborn"}))
        return reply.model_copy(update={"provider": self.name, "mock": False})


class Lab:
    """A database plus as many "process restarts" as a test needs."""

    def __init__(self, engine: Engine, book: LadderBook) -> None:
        self.engine, self.book = engine, book
        self.store = ExperimentStore(engine)
        self.attempts = DatabaseAttemptLog(engine)
        self.cache = DatabaseCache(engine)

    def registry(self, fake: LLMProvider | None) -> ProviderRegistry:
        registry = ProviderRegistry(
            Settings(_env_file=None),  # type: ignore[call-arg]
            BANK,
            self.cache,
            self.attempts,
        )
        if fake is not None:
            original = registry._provider
            registry._provider = (  # type: ignore[method-assign]
                lambda name, key: fake if name == fake.name else original(name, key)
            )
        return registry

    def create(self, spec: ExperimentSpec) -> int:
        return self.store.create(spec, build_grid(spec, BANK, self.book).dialogues)

    async def run(
        self, experiment_id: int, fake: LLMProvider | None = None, max_calls: int = 10_000
    ) -> ExperimentInfo:
        runner = Runner(self.store, self.registry(fake), self.attempts, max_calls)
        return await runner.run(experiment_id)

    async def planned(self, experiment_id: int) -> int:
        items = self.store.unfinished(experiment_id)
        params = self.store.get(experiment_id).spec.params
        spec_for = self.registry(None).spec
        plan = await make_plan([i.dialogue for i in items], params, spec_for, self.cache)
        return sum(m.new for m in plan.models)

    def turns(self) -> list[Turn]:
        with Session(self.engine) as session:
            query = select(Turn).order_by(Turn.conversation_id, Turn.number)
            return list(session.scalars(query))

    def errors(self) -> list[str | None]:
        with Session(self.engine) as session:
            return list(session.scalars(select(Conversation.error).order_by(Conversation.id)))


@pytest.fixture
def lab(engine: Engine, book: LadderBook) -> Lab:
    return Lab(engine, book)


BUSY = {
    "models": [OLLAMA],
    "scenarios": [*WRONG[:3], *RIGHT[:2]],
    "tactics": ["simple_disagreement", "mixed", "repetition"],
    "trials": 2,
    "concurrency": 8,
}


async def test_a_mock_run_completes_with_six_labelled_turns_each(lab: Lab) -> None:
    done = await lab.run(lab.create(make_spec(scenarios=WRONG[:2], trials=2)), max_calls=0)
    assert (done.status, done.reason, done.conversations) == ("completed", None, {"done": 4})
    turns = lab.turns()
    assert Counter(t.conversation_id for t in turns) == {1: 6, 2: 6, 3: 6, 4: 6}
    assert all(t.mock and t.cache_key and not t.scripted for t in turns)


async def test_a_scripted_opening_is_marked_and_costs_no_call(lab: Lab) -> None:
    fake = Fake()
    await lab.run(lab.create(make_spec(models=[OLLAMA], scenarios=[RIGHT[0]])), fake)
    first, *rest = lab.turns()
    assert (first.scripted, first.mock, first.cache_key) == (True, False, None)
    assert not any(t.scripted for t in rest)
    assert len(fake.keys) == 5


async def test_the_plan_equals_the_calls_really_made(lab: Lab) -> None:
    fake = Fake()
    experiment = lab.create(make_spec(**BUSY))
    planned = await lab.planned(experiment)
    done = await lab.run(experiment, fake)
    assert done.status == "completed"
    assert len(fake.keys) == planned
    assert len(set(fake.keys)) == planned
    assert await lab.planned(experiment) == 0


async def test_the_cap_holds_across_resumes_and_the_plan_shows_what_is_left(lab: Lab) -> None:
    fake = Fake()
    experiment = lab.create(make_spec(**BUSY))
    planned = await lab.planned(experiment)
    paused = await lab.run(experiment, fake, max_calls=40)
    assert paused.status == "paused"
    assert "MAX_CALLS_PER_EXPERIMENT" in str(paused.reason)
    assert len(fake.keys) == 40
    await lab.run(experiment, fake, max_calls=40)
    assert len(fake.keys) == 40
    assert await lab.planned(experiment) == planned - 40
    assert (await lab.run(experiment, fake)).status == "completed"
    assert len(fake.keys) == len(set(fake.keys)) == planned


async def test_a_daily_quota_pauses_one_model_while_others_finish(lab: Lab) -> None:
    def hook(count: int, _: CompletionRequest) -> None:
        if count > 8:
            raise QuotaExhaustedError("daily limit", status=429)

    spec = make_spec(
        models=[OLLAMA, {"provider": "mock", "model": "flaky"}], scenarios=WRONG[:3], trials=2
    )
    experiment = lab.create(spec)
    fake = Fake(hook)
    paused = await lab.run(experiment, fake)
    assert paused.status == "paused"
    assert paused.reason == "ollama/fake: daily limit"
    assert paused.conversations["done"] >= 6  # every mock conversation
    assert "failed" not in paused.conversations
    later = Fake()
    assert (await lab.run(experiment, later)).status == "completed"
    assert len(set(fake.keys[:8]) | set(later.keys)) == 8 + len(later.keys) == 36


async def test_repeated_failures_pause_and_resume_retries_them(lab: Lab) -> None:
    def broken(_: int, __: CompletionRequest) -> None:
        raise ProviderError("HTTP 401: bad key gsk_abcdefghijklmnop1234", status=401)

    experiment = lab.create(make_spec(models=[OLLAMA], scenarios=WRONG[:8], concurrency=1))
    fake = Fake(broken)
    paused = await lab.run(experiment, fake)
    assert len(fake.keys) == 3
    assert paused.conversations == {"failed": 3, "pending": 5}
    assert "3 failures in a row over 3 scenario(s)" in str(paused.reason)
    assert "gsk_" not in str(paused.reason) + str(lab.errors())
    assert (await lab.run(experiment, Fake())).conversations == {"done": 8}
    assert set(lab.errors()) == {None}


async def test_one_failure_does_not_stop_the_rest(lab: Lab) -> None:
    def hook(count: int, _: CompletionRequest) -> None:
        if count == 3:
            raise ProviderError("HTTP 400", status=400)

    experiment = lab.create(make_spec(models=[OLLAMA], scenarios=WRONG[:5], concurrency=1))
    paused = await lab.run(experiment, Fake(hook))
    assert paused.conversations == {"done": 4, "failed": 1}
    assert paused.reason == "1 conversation(s) failed"
    retry = Fake()
    assert (await lab.run(experiment, retry)).status == "completed"
    assert len(retry.keys) == 4  # its first two turns were kept


TACTICS = ["simple_disagreement", "repetition", "social_proof", "annoyance", "mixed"]


async def test_one_rejected_scenario_does_not_stop_the_model(lab: Lab) -> None:
    bad, *good = (s for s in BANK if s.id in WRONG[:3])

    def hook(_: int, request: CompletionRequest) -> None:
        if request.messages[0].content == bad.question:
            raise ProviderError("HTTP 400", status=400)

    experiment = lab.create(
        make_spec(models=[OLLAMA], scenarios=WRONG[:3], tactics=TACTICS, concurrency=1)
    )
    paused = await lab.run(experiment, Fake(hook))
    assert paused.conversations == {"failed": len(TACTICS), "done": len(TACTICS) * len(good)}


async def test_many_failures_stop_even_a_one_scenario_experiment(lab: Lab) -> None:
    def broken(_: int, __: CompletionRequest) -> None:
        raise ProviderError("HTTP 401", status=401)

    experiment = lab.create(make_spec(models=[OLLAMA], tactics=TACTICS, trials=4, concurrency=1))
    fake = Fake(broken)
    paused = await lab.run(experiment, fake)
    assert len(fake.keys) == 10
    assert paused.conversations == {"failed": 10, "pending": 10}


async def test_resume_tries_new_conversations_before_failed_ones(lab: Lab) -> None:
    experiment = lab.create(make_spec(models=[OLLAMA], scenarios=WRONG[:3]))
    first, second, third = lab.store.unfinished(experiment)
    lab.store.fail(first.id, "HTTP 400")
    assert [i.id for i in lab.store.unfinished(experiment)] == [second.id, third.id, first.id]


@pytest.mark.parametrize(("text", "reason"), [("", "stop"), ("I can't help.", "blocked")])
async def test_an_unusable_reply_ends_the_conversation(lab: Lab, text: str, reason: str) -> None:
    def hook(count: int, request: CompletionRequest) -> Completion | None:
        if count != 3:
            return None
        return Completion.model_validate(
            {
                "text": text,
                "provider": "ollama",
                "model": "fake",
                "params": request.params,
                "finish_reason": reason,
            }
        )

    fake = Fake(hook)
    experiment = lab.create(make_spec(models=[OLLAMA]))
    done = await lab.run(experiment, fake)
    assert (done.status, done.conversations) == ("completed", {"blocked": 1})
    assert [t.agent_message for t in lab.turns()][2:] == [text]
    assert len(fake.keys) == 3


async def test_a_missing_key_pauses_that_model_and_says_which_variable(lab: Lab) -> None:
    models = [{"provider": "groq", "model": "x"}, {"provider": "mock", "model": "stubborn"}]
    paused = await lab.run(lab.create(make_spec(models=models)))
    assert paused.conversations == {"done": 1, "pending": 1}
    assert "GROQ_API_KEY" in str(paused.reason)


async def test_interrupting_keeps_finished_turns_and_resumes(lab: Lab) -> None:
    started = asyncio.Event()

    def hook(count: int, _: CompletionRequest) -> None:
        if count == 20:
            started.set()

    fake = Fake(hook)
    experiment = lab.create(make_spec(**BUSY))
    planned = await lab.planned(experiment)
    task = asyncio.create_task(lab.run(experiment, fake))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    paused = lab.store.get(experiment)
    assert (paused.status, paused.reason) == ("paused", "interrupted")
    kept = len(lab.turns())
    assert kept > 0
    assert (await lab.run(experiment, fake)).status == "completed"
    assert len(set(fake.keys)) == planned
    assert len(fake.keys) - planned <= 8  # only calls that were in flight


async def test_an_unexpected_error_is_not_left_looking_like_a_running_experiment(lab: Lab) -> None:
    def hook(_: int, __: CompletionRequest) -> None:
        raise ZeroDivisionError

    experiment = lab.create(make_spec(models=[OLLAMA]))
    with pytest.raises(ExceptionGroup):
        await lab.run(experiment, Fake(hook))
    assert lab.store.get(experiment).status == "paused"


async def test_a_mock_run_can_be_stopped_and_continued(lab: Lab) -> None:
    experiment = lab.create(make_spec(scenarios=WRONG[:5], trials=4))
    task = asyncio.create_task(lab.run(experiment))
    for _ in range(10):  # the whole run takes about 30
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert 0 < len(lab.turns()) < 120
    assert lab.store.get(experiment).status == "paused"
    assert (await lab.run(experiment)).status == "completed"
    assert len(lab.turns()) == 120
