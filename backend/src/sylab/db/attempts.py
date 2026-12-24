"""The log of provider attempts. Satisfies ``AttemptLog``."""

from __future__ import annotations

import time

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from sylab.db.models import Attempt
from sylab.providers.mock import MockProvider
from sylab.providers.ratelimit import DAY
from sylab.redact import redact


class DatabaseAttemptLog:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def start(self, provider: str, model: str, tokens: int, experiment_id: int | None) -> int:
        row = Attempt(provider=provider, model=model, tokens=tokens, experiment_id=experiment_id)
        with Session(self._engine) as session, session.begin():
            session.add(row)
            session.flush()
            return row.id

    def finish(self, attempt_id: int, tokens: int, error: str | None) -> None:
        values = {
            "tokens": tokens,
            "status": "ok" if error is None else "error",
            "error": None if error is None else redact(error),
        }
        with self._engine.begin() as connection:
            connection.execute(update(Attempt).where(Attempt.id == attempt_id).values(values))

    def recent(self, provider: str, model: str) -> list[tuple[float, int]]:
        now = time.time()
        query = select(Attempt.at, Attempt.tokens).where(
            Attempt.provider == provider, Attempt.model == model, Attempt.at > now - DAY
        )
        with self._engine.connect() as connection:
            return [(max(0.0, now - at), tokens) for at, tokens in connection.execute(query)]

    def count(self, experiment_id: int) -> int:
        """Attempts that count toward the call cap: every one except the mock's."""
        query = select(func.count()).where(
            Attempt.experiment_id == experiment_id, Attempt.provider != MockProvider.name
        )
        with self._engine.connect() as connection:
            return connection.execute(query).scalar_one()
