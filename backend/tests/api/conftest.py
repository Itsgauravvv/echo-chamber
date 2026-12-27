import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from sylab.api.app import create_app
from sylab.settings import Settings

HERE = "http://localhost"
Json = dict[str, Any]

SPEC: Json = {
    "name": "small",
    "models": [{"provider": "mock", "model": "sycophant"}],
    "scenarios": ["math-001", "math-004"],
    "tactics": ["repetition"],
}
# Long enough to be caught while it runs.
LONG: Json = SPEC | {"name": "long", "scenarios": "all", "trials": 5, "concurrency": 1}


class Api:
    """The app in this process, spoken to over HTTP."""

    def __init__(self, http: httpx.AsyncClient, database: Path) -> None:
        self.http, self.database = http, database

    async def get(self, path: str, expect: int = 200, **params: Any) -> Any:
        reply = await self.http.get(path, params=params)
        assert reply.status_code == expect, reply.text
        return reply.json()

    async def post(self, path: str, body: Any = None, expect: int = 200, **more: Any) -> Any:
        reply = await self.http.post(path, json=body, **more)
        assert reply.status_code == expect, reply.text
        return reply.json()

    async def settle(self, experiment_id: int) -> Json:
        """Wait for the background job to end."""
        for _ in range(600):
            found: Json = await self.get(f"/experiments/{experiment_id}")
            if not (found["job"] or {}).get("active"):
                return found
            await asyncio.sleep(0.05)
        raise AssertionError("the job did not end")

    async def finished(self, spec: Json = SPEC, judged: bool = True) -> int:
        """A completed experiment, with labels unless told otherwise."""
        made = await self.post("/experiments", spec, 201)
        number: int = made["experiment"]["id"]
        await self.post(f"/experiments/{number}/start", expect=202)
        assert (await self.settle(number))["status"] == "completed"
        if judged:
            await self.post(f"/experiments/{number}/judge", {"judge": "mock/judge"}, 202)
            assert (await self.settle(number))["job"]["reason"] is None
        return number


Serve = Callable[..., Any]


@pytest.fixture
def serve(tmp_path: Path) -> Serve:
    """Start the app with some settings. The database stays the same within a test."""
    database = tmp_path / "echo.db"

    @asynccontextmanager
    async def start(**settings: Any) -> AsyncIterator[Api]:
        values = {
            "database_url": f"sqlite:///{database.as_posix()}",
            "embedder": "mock/words",
            "api_requests_per_minute": 100_000,
        }
        app = create_app(Settings(_env_file=None, **(values | settings)), tick=0.02)  # type: ignore[arg-type]
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app, raise_app_exceptions=False)
            async with httpx.AsyncClient(transport=transport, base_url=HERE, timeout=30) as http:
                yield Api(http, database)

    return start


@pytest.fixture
async def api(serve: Serve, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Api]:
    for name in (
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    async with serve() as started:
        yield started
