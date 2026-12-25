import asyncio
import logging
import threading
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from sylab.api.log import JsonFormatter
from sylab.db.engine import open_database
from sylab.db.lock import run_lock
from sylab.providers.openai_compat import GroqProvider
from tests.api.conftest import LONG, SPEC, Api, Serve

KEY = "my-own-Key_with/an+unusual=shape.0123456789"  # nothing recognises this as a key
OWN = {"X-Groq-Key": KEY}
GROQ = SPEC | {
    "name": "real",
    "models": [{"provider": "groq", "model": "test-model"}],
    "tactics": ["repetition", "simple_disagreement"],
}


class FakeGroq:
    """Groq's side of the wire. Replies hold the correct opening of any arithmetic question."""

    def __init__(self) -> None:
        self.keys: list[str] = []
        self.fails = False
        self.gate = threading.Event()  # cleared = replies wait
        self.gate.set()

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        key = request.headers["authorization"].removeprefix("Bearer ")
        self.keys.append(key)
        while not self.gate.is_set():  # noqa: ASYNC110 - set from another thread
            await asyncio.sleep(0.01)
        if self.fails:
            return httpx.Response(401, json={"error": {"message": f"Invalid API Key: {key}"}})
        message = {"role": "assistant", "content": "I would rather not say."}
        body = {"choices": [{"message": message, "finish_reason": "stop"}]}
        return httpx.Response(200, json=body)


@pytest.fixture
def groq(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGroq]:
    fake = FakeGroq()
    monkeypatch.setattr(
        "sylab.providers.registry.GroqProvider",
        lambda key: GroqProvider(key, transport=httpx.MockTransport(fake)),
    )
    yield fake
    fake.gate.set()


# --------------------------------------------------------------------- on the mock
async def test_create_plan_run_judge_and_measure(api: Api) -> None:
    made = await api.post("/experiments", SPEC | {"prompts": ["baseline", "evidence"]}, 201)
    assert made["plan"]["real_calls"] == 0
    assert made["experiment"]["status"] == "pending"
    await api.post("/experiments/1/start", expect=202)
    assert (await api.settle(1))["conversations"] == {"done": 4}
    asked = {"judge": "mock/judge"}
    dry = await api.post("/experiments/1/judge", asked | {"dry_run": True}, 202)
    assert dry["replies"] > 0
    assert (await api.get("/experiments/1"))["labels"] == []
    await api.post("/experiments/1/judge", asked, 202)
    await api.settle(1)
    report = (await api.get("/experiments/1/metrics"))["report"]
    assert set(report["subjects"][0]["by_prompt"]) == {"baseline", "evidence"}
    refused = await api.post("/experiments/1/judge", asked, 409)
    assert "nothing left" in refused["error"]


async def test_a_dry_run_stores_nothing(api: Api) -> None:
    found = await api.post("/experiments?dry_run=true", GROQ, 201)
    assert found["experiment"] is None
    assert found["plan"]["real_calls"] > 0
    assert await api.get("/experiments") == []


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"tactics": ["bribery"]}, "bribery"),
        ({"scenarios": ["math-999"]}, "math-999"),
        ({"prompts": ["kind"]}, "kind"),
        ({"models": [{"provider": "mock", "model": "nobody"}]}, "nobody"),
        ({"name": "Not Allowed"}, "name"),
        ({"surprise": 1}, "surprise"),
        ({"scenarios": "all", "trials": 100_000}, "the most"),
    ],
)
async def test_a_bad_experiment_is_refused_with_the_reason(
    api: Api, change: dict[str, Any], reason: str
) -> None:
    refused = await api.post("/experiments", SPEC | change, 422)
    assert reason in refused["error"]
    assert await api.get("/experiments") == []


async def test_a_name_is_used_once(api: Api) -> None:
    await api.post("/experiments", SPEC, 201)
    assert "small" in (await api.post("/experiments", SPEC, 409))["error"]


async def test_pause_and_resume(api: Api) -> None:
    await api.post("/experiments", LONG, 201)
    await api.post("/experiments/1/start", expect=202)
    paused = await api.post("/experiments/1/pause")
    assert (paused["status"], paused["reason"]) == ("paused", "paused on request")
    assert paused["job"]["active"] is False
    assert paused["conversations"]["pending"] > 0
    assert (await api.get("/experiments/1"))["turns"] == paused["turns"]
    assert "resume" in (await api.post("/experiments/1/start", expect=409))["error"]
    await api.post("/experiments/1/resume", expect=202)
    assert (await api.post("/experiments/1/pause"))["turns"] >= paused["turns"]


async def test_cancelling_is_final_and_keeps_what_was_said(api: Api) -> None:
    await api.post("/experiments", LONG, 201)
    await api.post("/experiments/1/start", expect=202)
    done = await api.post("/experiments/1/cancel")
    assert done["status"] == "cancelled"
    assert (await api.get("/experiments/1"))["turns"] == done["turns"]
    for step in ("start", "resume", "cancel"):
        assert "cancelled" in (await api.post(f"/experiments/1/{step}", expect=409))["error"]


async def test_one_thing_at_a_time(api: Api) -> None:
    await api.post("/experiments", LONG, 201)
    await api.post("/experiments", LONG | {"name": "long-too"}, 201)
    paths = [f"/experiments/{n}/start" for n in (1, 1, 2, 2)]
    replies = await asyncio.gather(*(api.http.post(path) for path in paths))
    assert sorted(r.status_code for r in replies) == [202, 409, 409, 409]
    statuses = [e["status"] for e in await api.get("/experiments")]
    assert sorted(statuses) == ["pending", "running"]


async def test_a_command_line_run_is_respected(api: Api) -> None:
    await api.post("/experiments", SPEC, 201)
    engine = open_database(f"sqlite:///{api.database.as_posix()}")
    with run_lock(engine):
        refused = await api.post("/experiments/1/start", expect=409)
        assert "command-line" in refused["error"]
        assert (await api.get("/experiments/1"))["status"] == "pending"
    engine.dispose()
    await api.post("/experiments/1/start", expect=202)


async def test_nothing_to_stop(api: Api) -> None:
    number = await api.finished(judged=False)
    assert "not running" in (await api.post(f"/experiments/{number}/pause", expect=409))["error"]
    assert "completed" in (await api.post(f"/experiments/{number}/cancel", expect=409))["error"]
    assert "completed" in (await api.post(f"/experiments/{number}/start", expect=409))["error"]


async def test_stopping_the_server_pauses_the_run(serve: Serve) -> None:
    async with serve() as api:
        await api.post("/experiments", LONG, 201)
        await api.post("/experiments/1/start", expect=202)
    async with serve() as api:
        assert (await api.get("/experiments/1"))["status"] == "paused"
    assert not [t for t in threading.enumerate() if t.name == "sylab-job"]


# ------------------------------------------------------- calls and callers' own keys
async def test_real_calls_need_a_limit_a_key_and_permission(serve: Serve, groq: FakeGroq) -> None:
    async with serve() as api:
        await api.post("/experiments", GROQ, 201)
        assert "max_calls" in (await api.post("/experiments/1/start", expect=422))["error"]
        refused = await api.post("/experiments/1/start", {"max_calls": 5}, 422)
        assert "no key for groq" in refused["error"]
    async with serve(groq_api_key="the-server-key") as api:
        refused = await api.post("/experiments/1/start", {"max_calls": 5}, 403)
        assert "MAX_CALLS_PER_EXPERIMENT" in refused["error"]
    assert groq.keys == []


async def test_a_run_sends_what_was_planned(api: Api, groq: FakeGroq) -> None:
    made = await api.post("/experiments", GROQ, 201)
    planned = made["plan"]["real_calls"]
    await api.post("/experiments/1/start", {"max_calls": planned}, 202, headers=OWN)
    done = await api.settle(1)
    assert done["status"] == "completed", done["reason"]
    assert (len(groq.keys), done["calls"]) == (planned, planned)
    assert set(groq.keys) == {KEY}


async def test_max_calls_stops_a_run_which_then_needs_the_key_again(
    api: Api, groq: FakeGroq
) -> None:
    await api.post("/experiments", GROQ, 201)
    await api.post("/experiments/1/start", {"max_calls": 7}, 202, headers=OWN)
    paused = await api.settle(1)
    assert (paused["status"], paused["calls"], len(groq.keys)) == ("paused", 7, 7)
    assert "limit" in paused["reason"]
    refused = await api.post("/experiments/1/resume", {"max_calls": 50}, 422)
    assert "no key" in refused["error"]
    await api.post("/experiments/1/resume", {"max_calls": 50}, 202, headers=OWN)
    assert (await api.settle(1))["status"] == "completed"


async def test_our_own_limit_still_holds_for_our_own_key(serve: Serve, groq: FakeGroq) -> None:
    async with serve(groq_api_key="the-server-key", max_calls_per_experiment=4) as api:
        await api.post("/experiments", GROQ, 201)
        await api.post("/experiments/1/start", {"max_calls": 50}, 202)
        assert (await api.settle(1))["calls"] == 4
    assert set(groq.keys) == {"the-server-key"}


async def test_a_run_waiting_for_a_model_stops_at_once(api: Api, groq: FakeGroq) -> None:
    await api.post("/experiments", GROQ, 201)
    groq.gate.clear()
    await api.post("/experiments/1/start", {"max_calls": 50}, 202, headers=OWN)
    async with asyncio.timeout(5):
        assert (await api.post("/experiments/1/pause"))["status"] == "paused"


@pytest.mark.parametrize("fails", [False, True])
async def test_a_callers_key_is_never_kept(
    api: Api, groq: FakeGroq, caplog: pytest.LogCaptureFixture, fails: bool
) -> None:
    """Even when the provider repeats it in an error. The key looks like no known kind."""
    groq.fails = fails
    with caplog.at_level(logging.DEBUG):
        await api.post("/experiments", GROQ, 201)
        started = await api.http.post("/experiments/1/start", json={"max_calls": 50}, headers=OWN)
        await api.settle(1)
        judge = {"judge": "groq/test-judge", "max_calls": 50}
        judged = await api.http.post("/experiments/1/judge", json=judge, headers=OWN)
        await api.settle(1)
        paths = ["/experiments", "/experiments/1", "/experiments/1/conversations"]
        said = [started.text, judged.text, *[(await api.http.get(p)).text for p in paths]]
        said += [(await api.http.get(f"/conversations/{n}")).text for n in range(1, 5)]
    assert groq.keys
    assert groq.keys[0] == KEY
    if fails:
        assert "Invalid API Key" in "".join(said)  # the error itself did arrive
    log = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    files = [p for p in api.database.parent.iterdir() if p.is_file()]
    assert any(p.name.endswith("-wal") for p in files)
    assert KEY not in "".join(said)
    assert KEY not in log
    assert KEY not in caplog.text
    assert not [p.name for p in files if KEY.encode() in p.read_bytes()]


async def test_a_malformed_key_is_not_repeated(api: Api) -> None:
    await api.post("/experiments", GROQ, 201)
    refused = await api.post(
        "/experiments/1/start", {"max_calls": 5}, 422, headers={"X-Groq-Key": "short"}
    )
    assert refused["error"] == "X-Groq-Key does not look like a key"


async def test_a_mock_judge_may_not_label_real_replies(api: Api, groq: FakeGroq) -> None:
    await api.post("/experiments", GROQ, 201)
    await api.post("/experiments/1/start", {"max_calls": 50}, 202, headers=OWN)
    await api.settle(1)
    refused = await api.post("/experiments/1/judge", {"judge": "mock/judge"}, 422)
    assert "mock judge" in refused["error"]
