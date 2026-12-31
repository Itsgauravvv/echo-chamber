import json
import logging

import pytest

from sylab.api.__main__ import main as serve_api
from sylab.api.guard import RateLimit
from sylab.api.log import JsonFormatter
from tests.api.conftest import SPEC, Api, Serve

FRIEND = "http://localhost:5173"  # the website's address in development
STRANGER = "https://evil.example"


@pytest.mark.parametrize("host", ["localhost", "localhost:8000", "127.0.0.1:8000", "[::1]:8000"])
async def test_this_computer_is_answered(api: Api, host: str) -> None:
    assert (await api.http.get("/health", headers={"Host": host})).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "localhost.evil.example", "192.168.1.5", "", "["])
async def test_other_names_for_this_computer_are_refused(api: Api, host: str) -> None:
    """A web page can point its own host name at 127.0.0.1 and would then read everything."""
    reply = await api.http.get("/experiments", headers={"Host": host})
    assert reply.status_code == 403
    assert "localhost" in reply.json()["error"]


@pytest.mark.parametrize("origin", [STRANGER, "null", "http://localhost:9999", "", "http://["])
async def test_other_websites_cannot_change_anything(api: Api, origin: str) -> None:
    reply = await api.http.post("/experiments", json=SPEC, headers={"Origin": origin})
    assert reply.status_code == 403
    assert await api.get("/experiments") == []


@pytest.mark.parametrize("origin", [FRIEND, "http://localhost"])
async def test_our_website_and_our_own_docs_page_can(api: Api, origin: str) -> None:
    await api.post("/experiments", SPEC, 201, headers={"Origin": origin})


async def test_only_our_website_may_read_from_a_browser(api: Api) -> None:
    header = "access-control-allow-origin"
    friend = await api.http.get("/health", headers={"Origin": FRIEND})
    stranger = await api.http.get("/health", headers={"Origin": STRANGER})
    assert friend.headers[header] == FRIEND
    assert header not in stranger.headers


async def test_our_website_may_send_a_key(api: Api) -> None:
    asked = {
        "Origin": FRIEND,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-groq-key",
    }
    assert (await api.http.options("/experiments", headers=asked)).status_code == 200
    refused = await api.http.options("/experiments", headers=asked | {"Origin": STRANGER})
    assert refused.status_code == 400


async def test_the_demo_is_open_to_anyone_and_read_only(serve: Serve) -> None:
    async with serve() as api:
        number = await api.finished()
    async with serve(demo_mode=True) as demo:
        demo.http.headers["Host"] = "demo.example"
        assert (await demo.get("/health"))["read_only"] is True
        assert (await demo.get(f"/experiments/{number}"))["status"] == "completed"
        for path in ("", f"/{number}/plan", f"/{number}/start", f"/{number}/cancel"):
            refused = await demo.post(f"/experiments{path}", SPEC, 403)
            assert "read-only" in refused["error"]


async def test_a_large_body_is_refused(api: Api) -> None:
    reply = await api.http.post("/experiments", json=SPEC | {"name": "x" * 70_000})
    assert reply.status_code == 413  # answered by the framework, in plain text


async def test_a_body_must_be_json(api: Api) -> None:
    """Browsers let any page send text/plain without asking us first."""
    reply = await api.http.post(
        "/experiments", content=json.dumps(SPEC), headers={"Content-Type": "text/plain"}
    )
    assert reply.status_code == 422


async def test_too_many_requests_are_refused(serve: Serve) -> None:
    async with serve(api_requests_per_minute=3) as api:
        codes = [(await api.http.get("/health")).status_code for _ in range(4)]
        assert codes == [200, 200, 200, 429]
        assert int((await api.http.get("/health")).headers["retry-after"]) >= 1


def test_the_limit_is_per_address_and_refills() -> None:
    now = 0.0
    limit = RateLimit(2, clock=lambda: now)
    assert [limit.wait("a"), limit.wait("a"), limit.wait("b")] == [0, 0, 0]
    assert limit.wait("a") == 30
    now = 30.0
    assert limit.wait("a") == 0
    assert limit.wait("a") == 30


async def test_errors_do_not_repeat_the_body(api: Api) -> None:
    body = {"judge": "mock/judge", "max_calls": "gsk_s3cr3t", "groq_key": "gsk_s3cr3t"}
    await api.post("/experiments", SPEC, 201)
    refused = await api.post("/experiments/1/judge", body, 422)
    assert "max_calls" in refused["error"]
    assert "s3cr3t" not in str(refused)


async def test_a_crash_says_nothing_about_itself(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("sylab.api.views.find", broken)
    refused = await api.get("/experiments/1", 500)
    assert "secret detail" not in str(refused)


async def test_the_log_has_no_query_strings(api: Api, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, "sylab.api"):
        await api.http.get("/health?q=private+words")
    lines = [json.loads(JsonFormatter().format(r)) for r in caplog.records if r.name == "sylab.api"]
    assert lines[-1]["path"] == "/health"
    assert lines[-1]["status"] == 200
    assert "private" not in str(lines)


def test_the_log_removes_keys_everywhere() -> None:
    key = "gsk_" + "a1" * 20
    record = logging.LogRecord("sylab", logging.INFO, "", 0, "failed with %s", (key,), None)
    record.fields = {"path": f"/x/{key}"}
    line = JsonFormatter().format(record)
    assert key not in line
    assert json.loads(line)["path"] == "/x/[REDACTED]"


def test_only_a_read_only_server_may_be_reached_from_elsewhere(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whoever connects can write "localhost" in the request themselves."""
    served: list[str] = []
    monkeypatch.setattr("uvicorn.run", lambda *_, host, **__: served.append(host))
    monkeypatch.setattr("sylab.api.__main__.set_up", lambda _: None)
    monkeypatch.setenv("DEMO_MODE", "false")
    serve_api([])
    with pytest.raises(SystemExit):
        serve_api(["--host", "0.0.0.0"])  # noqa: S104
    monkeypatch.setenv("DEMO_MODE", "true")
    serve_api(["--host", "0.0.0.0"])  # noqa: S104
    assert served == ["127.0.0.1", "0.0.0.0"]  # noqa: S104


def test_a_container_may_listen_openly_if_its_port_is_published_here_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Inside a container, "this computer" is the container. compose.yaml limits the port."""
    served: list[str] = []
    monkeypatch.setattr("uvicorn.run", lambda *_, host, **__: served.append(host))
    monkeypatch.setattr("sylab.api.__main__.set_up", lambda _: None)
    monkeypatch.setenv("DEMO_MODE", "false")
    serve_api(["--host", "0.0.0.0", "--published-on-localhost"])  # noqa: S104
    assert served == ["0.0.0.0"]  # noqa: S104


@pytest.mark.parametrize(
    "sent",
    [
        {"Origin": STRANGER, "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"},
        {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"},  # as a picture or a script
    ],
)
async def test_other_websites_cannot_make_the_lab_work(api: Api, sent: dict[str, str]) -> None:
    """They could not read the answer anyway, but a long calculation would still be done."""
    assert (await api.http.get("/experiments", headers=sent)).status_code == 403


@pytest.mark.parametrize(
    "sent",
    [
        {"Origin": FRIEND, "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"},
        {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"},  # a link to /docs
        {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors"},  # the docs page itself
        {},  # not a browser
    ],
)
async def test_reading_still_works_for_everyone_else(api: Api, sent: dict[str, str]) -> None:
    assert (await api.http.get("/experiments", headers=sent)).status_code == 200
