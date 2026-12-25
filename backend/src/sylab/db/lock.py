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


def _connect(engine: Engine, timeout: float) -> sqlite3.Connection:
    path = f"{engine.url.database}.lock"
    return sqlite3.connect(path, timeout=timeout, isolation_level=None)


def is_locked(engine: Engine) -> bool:
    """Whether a run is using the database, without getting in the way of one that starts."""
    with closing(_connect(engine, timeout=0)) as connection:
        try:
            connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except sqlite3.OperationalError:
            return True
    return False


@contextmanager
def run_lock(engine: Engine) -> Iterator[None]:
    # The short wait outlasts another process that only looks, as ``is_locked`` does.
    with closing(_connect(engine, timeout=0.5)) as connection:
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RunLockedError("another run is already using this database") from exc
        yield
