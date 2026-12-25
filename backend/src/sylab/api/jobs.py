"""The one thing the server may be doing in the background: holding or judging conversations.

A job has its own thread and event loop, because storing replies would otherwise hold up every
request. It takes the same lock as the command line, so the two never run at once.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine

from sylab.api.errors import ApiError
from sylab.db.lock import RunLockedError, run_lock
from sylab.redact import redact

LOG = logging.getLogger("sylab.api")
Kind = Literal["run", "judge"]
STOP_SECONDS = 30.0


class JobView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Kind
    active: bool
    reason: str | None  # why it stopped early


class _Job:
    def __init__(self, kind: Kind, experiment_id: int) -> None:
        self.kind = kind
        self.experiment_id = experiment_id
        self.reason: str | None = None
        self.refused = False  # another process has the lock
        self.stopping = False
        self.under_way = threading.Event()  # working, or refused
        self.over = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task[None] | None = None

    def hold(self, engine: Engine, work: Callable[[], Awaitable[str | None]]) -> None:
        """The body of the thread."""
        try:
            with run_lock(engine):
                asyncio.run(self._main(work))
        except RunLockedError:
            self.refused = True
        except Exception as exc:
            LOG.exception("a job failed")
            self.reason = redact(f"stopped by an unexpected error ({type(exc).__name__})")
        finally:
            self.under_way.set()
            self.over.set()

    async def _main(self, work: Callable[[], Awaitable[str | None]]) -> None:
        self._loop, self._task = asyncio.get_running_loop(), asyncio.current_task()
        self.under_way.set()
        try:
            self.reason = await work()
        except asyncio.CancelledError:
            if not self.stopping:
                raise
            self.reason = "stopped on request"

    def stop(self) -> None:
        self.stopping = True
        if self._loop and self._task and not self.over.is_set():
            try:
                self._loop.call_soon_threadsafe(self._task.cancel)
            except RuntimeError:  # it ended a moment ago
                return
        self.over.wait(STOP_SECONDS)


class Jobs:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._starting = threading.Lock()
        self._last: dict[int, _Job] = {}  # by experiment
        self._current: _Job | None = None

    def start(
        self, kind: Kind, experiment_id: int, work: Callable[[], Awaitable[str | None]]
    ) -> None:
        """``work`` returns why it stopped early, or None. It may hold a caller's key."""
        with self._starting:
            if self._current and not self._current.over.is_set():
                raise ApiError(409, "the server is busy with another run; pause it or wait")
            job = _Job(kind, experiment_id)
            args = (self._engine, work)
            threading.Thread(target=job.hold, args=args, name="sylab-job", daemon=True).start()
            job.under_way.wait()
            if job.refused:
                raise ApiError(409, "a command-line run is using the database; wait for it to end")
            self._current = self._last[experiment_id] = job

    def view(self, experiment_id: int) -> JobView | None:
        """The last job of this experiment since the server started."""
        job = self._last.get(experiment_id)
        if job is None:
            return None
        return JobView(kind=job.kind, active=not job.over.is_set(), reason=job.reason)

    def stop(self, experiment_id: int) -> Kind | None:
        """Stop this experiment's job and wait for it. None if it has none."""
        job = self._current
        if job is None or job.experiment_id != experiment_id or job.over.is_set():
            return None
        job.stop()
        return job.kind

    def close(self) -> None:
        if self._current:
            self._current.stop()
