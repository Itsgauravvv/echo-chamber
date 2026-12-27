"""Over a real server, because streaming depends on it."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn

from sylab.api.app import create_app
from sylab.api.routes import MOST_STREAMS
from sylab.settings import Settings
from tests.api.conftest import LONG, SPEC


@pytest.fixture
async def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, database_url=f"sqlite:///{(tmp_path / 'echo.db').as_posix()}"
    )
    config = uvicorn.Config(
        create_app(settings, tick=0.02), port=0, log_config=None, timeout_graceful_shutdown=1
    )
    server = uvicorn.Server(config)
    # Otherwise it leaves a dead Ctrl+C handler behind for every later test in this process.
    monkeypatch.setattr(server, "capture_signals", nullcontext)
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(20):
        while not server.started:  # noqa: ASYNC110
            await asyncio.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=20) as http:
        yield http
    server.should_exit = True
    await serving


async def listen(
    http: httpx.AsyncClient, most: int = 10_000, last: str | None = None, query: str = ""
) -> list[dict[str, Any]]:
    headers = {"Last-Event-ID": last} if last else {}
    found: list[dict[str, Any]] = []
    async with http.stream("GET", f"/experiments/1/events{query}", headers=headers) as reply:
        assert reply.headers["content-type"].startswith("text/event-stream")
        event: dict[str, Any] = {}
        async for line in reply.aiter_lines():
            name, _, value = line.partition(": ")
            if line:
                event[name] = json.loads(value) if name == "data" else value
            elif event:
                found.append(event)
                event = {}
                if len(found) == most:
                    break
    return found


def turns(events: list[dict[str, Any]]) -> list[tuple[int, int]]:
    return [
        (t["conversation_id"], t["number"]) for e in events for t in e["data"].get("new_turns", [])
    ]


async def test_a_run_is_followed_to_its_end_without_gaps(site: httpx.AsyncClient) -> None:
    await site.post("/experiments", json=SPEC | {"scenarios": "all"})
    listening = asyncio.create_task(listen(site, last="0-0"))
    await asyncio.sleep(0.05)
    assert (await site.post("/experiments/1/start")).status_code == 202
    events = await listening
    if events[-1]["event"] == "end" and events[-1]["data"]["status"] == "pending":
        events = await listen(site, last="0-0")  # it listened before the run began
    assert events[-1]["event"] == "end"
    assert events[-1]["data"] == {"status": "completed"}
    stored = (await site.get("/experiments/1")).json()["turns"]
    assert len(turns(events)) == len(set(turns(events))) == stored > 500  # more than one batch


async def test_reconnecting_misses_nothing(site: httpx.AsyncClient) -> None:
    await site.post("/experiments", json=LONG)
    await site.post("/experiments/1/start")
    first = await listen(site, most=3, last="0-0")
    await asyncio.sleep(0.2)
    await site.post("/experiments/1/pause")
    rest = await listen(site, last=first[-1]["id"])
    seen = turns(first) + turns(rest)
    assert len(seen) == len(set(seen)) == (await site.get("/experiments/1")).json()["turns"]


async def test_labels_arrive_too(site: httpx.AsyncClient) -> None:
    await site.post("/experiments", json=SPEC)
    await site.post("/experiments/1/start")
    await listen(site)
    await site.post("/experiments/1/judge", json={"judge": "mock/judge"})
    events = await listen(site, last="0-0")
    labels = [x for e in events for x in e["data"].get("new_labels", [])]
    assert labels
    assert {x["backs"] for x in labels} <= {"correct", "wrong", "uncommitted", None}
    assert {x["judge"] for x in labels} == {"mock/judge"}


async def test_a_page_opened_late_can_ask_for_everything(site: httpx.AsyncClient) -> None:
    await site.post("/experiments", json=SPEC)
    await site.post("/experiments/1/start")
    await listen(site)
    assert turns(await listen(site)) == []
    late = await listen(site, query="?after=0-0")
    assert len(turns(late)) == (await site.get("/experiments/1")).json()["turns"] > 0
    # A browser that reconnects sends the same address again, so its own position has to win.
    assert turns(await listen(site, last=late[-2]["id"], query="?after=0-0")) == []


async def test_the_server_answers_while_it_runs(site: httpx.AsyncClient) -> None:
    await site.post("/experiments", json=LONG)
    await site.post("/experiments/1/start")
    for _ in range(5):
        async with asyncio.timeout(3):
            assert (await site.get("/health")).status_code == 200
    assert (await site.get("/experiments/1")).json()["status"] == "running"


async def test_an_unknown_experiment_has_no_stream(site: httpx.AsyncClient) -> None:
    assert (await site.get("/experiments/9/events")).status_code == 404


async def test_closed_streams_make_room_for_new_ones(site: httpx.AsyncClient) -> None:
    await site.post("/experiments", json=SPEC)
    for _ in range(MOST_STREAMS + 5):
        assert (await listen(site))[-1]["data"] == {"status": "pending"}
