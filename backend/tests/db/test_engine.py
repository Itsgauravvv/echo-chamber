from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sylab.db.engine import open_database, resolve_url
from sylab.db.models import Attempt, Base, Turn
from sylab.settings import Settings


def test_migrations_build_exactly_the_schema_the_models_describe(engine: Engine) -> None:
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []


def test_reopening_a_database_keeps_its_data(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'sub' / 'echo.db').as_posix()}"  # the folder is created too
    first = open_database(url)
    with Session(first) as session, session.begin():
        session.add(Attempt(provider="mock", model="m", tokens=3, at=1.0))
    first.dispose()
    second = open_database(url)
    with Session(second) as session:
        assert session.scalars(select(Attempt.tokens)).all() == [3]
    second.dispose()


def test_foreign_keys_are_enforced(engine: Engine) -> None:
    with pytest.raises(IntegrityError), Session(engine) as session, session.begin():
        session.add(Turn(conversation_id=99, number=0, user_message="q", agent_message="a"))


def test_writes_are_fully_synced_because_replies_cannot_be_bought_back(engine: Engine) -> None:
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert connection.execute(text("PRAGMA synchronous")).scalar() == 2


def test_relative_sqlite_paths_do_not_depend_on_the_working_directory(tmp_path: Path) -> None:
    assert resolve_url("sqlite:///data/echo.db", tmp_path) == (
        f"sqlite:///{(tmp_path / 'data' / 'echo.db').as_posix()}"
    )
    absolute = f"sqlite:///{(tmp_path / 'x.db').as_posix()}"
    assert resolve_url(absolute, Path("elsewhere")) == absolute


@pytest.mark.parametrize("url", ["postgresql://u:hunter2@host/db", "sqlite://", "nonsense"])
def test_other_databases_are_refused_without_echoing_the_url(url: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="DATABASE_URL") as caught:
        resolve_url(url, tmp_path)
    assert "hunter2" not in str(caught.value)


def test_real_calls_are_refused_unless_a_cap_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MAX_CALLS_PER_EXPERIMENT", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.max_calls_per_experiment == 0
    assert settings.database_url == "sqlite:///data/echo.db"
