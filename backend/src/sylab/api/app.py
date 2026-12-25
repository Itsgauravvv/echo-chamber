"""Puts the API together."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware

from sylab import __version__
from sylab.api.errors import add_handlers
from sylab.api.guard import Guard, RateLimit
from sylab.api.jobs import Jobs
from sylab.api.log import RequestLog
from sylab.api.routes import KEY_HEADERS, MOST_STREAMS, Lab, router
from sylab.api.runs import Runs
from sylab.branding import APP_NAME, APP_TAGLINE
from sylab.db.engine import open_database, resolve_url
from sylab.experiments.service import Workbench
from sylab.settings import REPO_ROOT, Settings

MOST_BYTES = 64 * 1024  # of a request body


def create_app(
    settings: Settings | None = None, scenarios: Path = REPO_ROOT / "scenarios", tick: float = 1.0
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = open_database(resolve_url(settings.database_url, REPO_ROOT))
        jobs = Jobs(engine)
        runs = Runs(Workbench(engine, settings, scenarios), jobs)
        app.state.lab = Lab(runs, settings.demo_mode, tick, BoundedSemaphore(MOST_STREAMS))
        try:
            yield
        finally:
            await run_in_threadpool(jobs.close)
            engine.dispose()

    app = FastAPI(
        title=APP_NAME,
        summary=APP_TAGLINE,
        version=__version__,
        lifespan=lifespan,
        max_body_size=MOST_BYTES,
    )
    add_handlers(app)
    app.include_router(router)
    # The last one added runs first.
    app.add_middleware(
        Guard,
        demo=settings.demo_mode,
        origins=settings.allowed_origins,
        limit=RateLimit(settings.api_requests_per_minute),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Last-Event-ID", *KEY_HEADERS.values()],
    )
    app.add_middleware(RequestLog)
    return app
