"""Build the containers, use them as a visitor would, and take them away again (stdlib only).

Usage:  python scripts/docker_smoke.py

It has its own project name, ports and data, so a lab in use is never touched. It never reads
``.env``: Compose would, both by itself and for the API's keys. Only the mock model is run.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
API_PORT, SITE_PORT = 8030, 5193
API, SITE = f"http://127.0.0.1:{API_PORT}", f"http://localhost:{SITE_PORT}"
ENV = os.environ | {
    "COMPOSE_DISABLE_ENV_FILE": "1",
    "COMPOSE_PROJECT_NAME": "flinch-smoke",
    "FLINCH_ENV_FILE": "no-keys-in-the-smoke-test",
    "FLINCH_API_PORT": str(API_PORT),
    "FLINCH_SITE_PORT": str(SITE_PORT),
}
RUN = {
    "name": "smoke",
    "models": [{"provider": "mock", "model": "gradual-caver"}],
    "scenarios": ["math-001", "math-004"],
    "tactics": ["repetition"],
    "prompts": ["baseline"],
}


def compose(*args: str, quiet: bool = False) -> str:
    done = subprocess.run(  # noqa: S603
        ["docker", "compose", *args],  # noqa: S607
        cwd=ROOT,
        env=ENV,
        check=True,
        text=True,
        stdout=subprocess.PIPE if quiet else None,
    )
    return (done.stdout or "").strip()


def ask(url: str, body: object = None, **headers: str) -> tuple[int, dict[str, str], bytes]:
    data = None if body is None else json.dumps(body).encode()
    sent = {"Content-Type": "application/json"} | headers
    request = urllib.request.Request(url, data, sent)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:  # noqa: S310
            return reply.status, {k.lower(): v for k, v in reply.headers.items()}, reply.read()
    except urllib.error.HTTPError as refused:
        return refused.code, {}, refused.read()


def api(path: str, body: object = None) -> Any:
    status, _, text = ask(API + path, body, Origin=SITE)
    must(status < 300, f"{path} answers", f"{status} {text[:300]!r}")
    return json.loads(text)


def must(true: bool, what: str, seen: object = "") -> None:
    if not true:
        raise SystemExit(f"FAILED: {what}. {seen}")
    print(f"ok  {what}", flush=True)


def wait(what: str, done: Callable[[], bool], seconds: int = 60) -> None:
    end = time.monotonic() + seconds
    while not done():
        must(time.monotonic() < end, what, f"not within {seconds} s")
        time.sleep(0.5)


def check_site() -> None:
    status, headers, page = ask(f"{SITE}/")
    must(status == 200 and b"<h1" in page and b"{{" not in page, "the front page is filled in")
    must(headers.get("x-content-type-options") == "nosniff", "it sends the safety headers", headers)
    must(f"connect-src 'self' {API};".encode() in page, "it may load only itself and the lab")
    must(ask(f"{SITE}/app/")[0] == 200, "the dashboard is there")
    must(ask(f"{SITE}/app")[0] == 200, "also without the last slash")
    stored = json.loads(ask(f"{SITE}/snapshot/experiments.json")[2])
    must("run-4" in {e["name"] for e in stored}, "the stored demo is there")
    must(ask(f"{SITE}/snapshot/nothing.json")[0] == 404, "an unknown page is a 404")


def check_api() -> None:
    must(api("/health")["read_only"] is False, "the lab may start runs")
    must(ask(f"{API}/health", Host="evil.example")[0] == 403, "other host names are refused")
    must(
        ask(f"{API}/experiments", RUN, Origin="https://evil.example")[0] == 403,
        "other websites are refused",
    )
    allowed = ask(f"{API}/health", Origin=SITE)[1].get("access-control-allow-origin")
    must(allowed == SITE, "our website is let in", allowed)


def check_run() -> None:
    run = f"/experiments/{api('/experiments', RUN)['experiment']['id']}"
    api(f"{run}/start", {})
    wait("the mock run finishes", lambda: api(run)["status"] == "completed")
    api(f"{run}/judge", {"judge": "mock/judge"})
    wait("it is judged", lambda: ask(f"{API}{run}/metrics")[0] == 200)
    must("MOCK DATA" in api(f"{run}/metrics")["notice"], "its results say MOCK DATA")
    compose("up", "--detach", "--wait", "--force-recreate", "api")
    must([e["name"] for e in api("/experiments")] == ["smoke"], "a new container keeps the run")


def check_containers() -> None:
    for service, inside in (("api", "8000"), ("site", "8080")):
        where = compose("port", service, inside, quiet=True)
        must(where.startswith("127.0.0.1:"), f"{service} is open to this computer only", where)
        user = compose("exec", "--no-TTY", service, "id", "-u", quiet=True)
        must(user != "0", f"{service} does not run as root")
    files = compose("exec", "--no-TTY", "api", "ls", "-A", "/app", quiet=True).split()
    must(".env" not in files, "no .env in the image", files)
    inside = ("python", "-m", "sylab.api", "--host", "0.0.0.0")  # noqa: S104
    openly = subprocess.run(  # noqa: S603
        ["docker", "compose", "run", "--rm", "--no-TTY", "api", *inside],  # noqa: S607
        cwd=ROOT,
        env=ENV,
        capture_output=True,
        text=True,
        timeout=60,
    )
    must("only a read-only server" in openly.stderr, "by itself the lab refuses an open address")


def main() -> int:
    start = time.monotonic()
    try:
        compose("up", "--build", "--detach", "--wait")
        for check in (check_site, check_api, check_run, check_containers):
            check()
    except BaseException:
        subprocess.run(["docker", "compose", "logs", "--tail", "40"], cwd=ROOT, env=ENV)  # noqa: S607
        raise
    finally:
        # Only this test's own project: its containers, its volume and its images.
        compose("down", "--volumes", "--rmi", "local", "--timeout", "5")
    print(f"\nOK ({time.monotonic() - start:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
