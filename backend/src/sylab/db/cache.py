"""The reply cache in the database. Satisfies ``CacheStore``.

Calls are synchronous: they take about a millisecond, next to model calls that take seconds.
"""

from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from sylab.db.models import CachedCall
from sylab.providers.base import Completion


class DatabaseCache:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    async def get(self, key: str) -> Completion | None:
        with Session(self._engine) as session:
            row = session.get(CachedCall, key)
            return Completion.model_validate(row.completion) if row else None

    async def set(self, key: str, completion: Completion) -> None:
        """Store a reply. An existing one is kept, because stored turns may already quote it."""
        row = insert(CachedCall).values(
            key=key,
            provider=completion.provider,
            model=completion.model,
            completion=completion.model_dump(mode="json"),
        )
        with self._engine.begin() as connection:
            connection.execute(row.on_conflict_do_nothing())
