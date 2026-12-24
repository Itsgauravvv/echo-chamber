"""The Stage 3 acceptance test: a killed run resumes with no duplicate calls."""

import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from sylab.db.engine import open_database
from sylab.db.models import CachedCall, Conversation, Turn
from sylab.experiments.cli import main
from sylab.experiments.store import ExperimentStore
from sylab.settings import Settings
from tests.experiments.conftest import ROOT

CONCURRENCY = 4
KILL_AFTER = 60
SPEC = f"""
name: victim
seed: 3
models: [{{provider: mock, model: gradual-caver}}, {{provider: mock, model: flaky}}]
scenarios: [math-001, math-002, physics-001, chemistry-001, history-001]
tactics: [simple_disagreement, mixed]
trials: 2
concurrency: {CONCURRENCY}
"""


def url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def start(database: Path, ledger: Path, delay: float, *argv: str) -> subprocess.Popen[bytes]:
    command = [sys.executable, "-m", "tests.experiments.killable"]
    return subprocess.Popen(  # noqa: S603
        [*command, url(database), str(ledger), str(delay), *argv],
        cwd=ROOT / "backend",
        stdout=subprocess.DEVNULL,
    )


def calls(ledger: Path) -> list[str]:
    return ledger.read_text(encoding="utf-8").split() if ledger.exists() else []


def transcripts(database: Path) -> list[tuple[object, ...]]:
    engine = open_database(url(database))
    with Session(engine) as session:
        query = (
            select(Conversation.model, Conversation.scenario_id, Conversation.tactic)
            .add_columns(Conversation.trial, Turn.number, Turn.user_message, Turn.agent_message)
            .join(Turn, Turn.conversation_id == Conversation.id)
        )
        rows = sorted(tuple(row) for row in session.execute(query))
    engine.dispose()
    return rows


def test_a_killed_run_resumes_with_no_duplicate_calls(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec, database, ledger = tmp_path / "e.yaml", tmp_path / "echo.db", tmp_path / "ledger"
    spec.write_text(SPEC, encoding="utf-8")
    settings = Settings(_env_file=None, database_url=url(database))  # type: ignore[call-arg]

    victim = start(database, ledger, 0.03, "run", str(spec))
    deadline = time.monotonic() + 60
    while len(calls(ledger)) < KILL_AFTER:
        assert victim.poll() is None, "the run ended before it could be killed"
        assert time.monotonic() < deadline
        time.sleep(0.01)
    victim.kill()
    victim.wait()

    engine = open_database(url(database))
    with Session(engine) as session:
        stored = set(session.scalars(select(CachedCall.key)))
    info = ExperimentStore(engine).find("victim")
    engine.dispose()
    assert info is not None
    assert info.conversations.get("pending", 0) > 0, "nothing was left to resume"
    assert stored
    assert main(["status", "victim"], settings) == 0
    assert "interrupted" in capsys.readouterr().out

    assert start(database, ledger, 0, "resume", "victim").wait(timeout=60) == 0

    made = Counter(calls(ledger))
    repeated = {key for key, count in made.items() if count > 1}
    assert not repeated & stored  # nothing we had an answer for was asked again
    assert len(repeated) <= 2 * CONCURRENCY  # only calls in flight at the kill, per model
    assert max(made.values()) <= 2

    clean = tmp_path / "clean.db"
    clean_settings = Settings(_env_file=None, database_url=url(clean))  # type: ignore[call-arg]
    assert main(["run", str(spec)], clean_settings) == 0
    assert transcripts(database) == transcripts(clean)
    assert len(transcripts(database)) == 2 * 5 * 2 * 2 * 6
