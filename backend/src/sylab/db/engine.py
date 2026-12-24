"""Open the database, creating it and applying migrations as needed."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

MIGRATIONS = Path(__file__).with_name("migrations")


def resolve_url(url: str, root: Path) -> str:
    """Anchor a relative SQLite path at ``root``, so the working directory never matters."""
    try:
        parsed = make_url(url)
    except ArgumentError:
        parsed = None
    if parsed is None or parsed.drivername != "sqlite" or not parsed.database:
        # The value is not shown: a database URL may contain a password.
        raise ValueError("DATABASE_URL must be a SQLite file, such as sqlite:///data/echo.db")
    return f"sqlite:///{(root / parsed.database).as_posix()}"


def _configure(connection: Any, _record: object) -> None:
    # WAL lets `status` read during a run. FULL sync: a lost reply would cost quota to replace.
    for pragma in ("journal_mode=WAL", "synchronous=FULL", "foreign_keys=ON"):
        connection.execute(f"PRAGMA {pragma}")


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS.as_posix().replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    return config


def open_database(url: str) -> Engine:
    path = make_url(url).database
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url)
    event.listen(engine, "connect", _configure)
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    return engine
