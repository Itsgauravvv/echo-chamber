"""One run at a time per database, enforced by the operating system.

Two runs at once would each keep their own rate limiter and could repeat each other's calls. The
lock is a SQLite lock on a file beside the database: the OS drops it when the process ends for
any reason, so a crash never leaves a stale lock to clean up.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager

from sqlalchemy import Engine


class RunLockedError(RuntimeError):
    pass


@contextmanager
def run_lock(engine: Engine) -> Iterator[None]:
    path = f"{engine.url.database}.lock"
    with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as connection:
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RunLockedError("another run is already using this database") from exc
        yield
