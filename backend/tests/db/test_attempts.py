import time

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from sylab.db.attempts import DatabaseAttemptLog
from sylab.db.models import Attempt, Experiment
from tests.providers.test_registry import KEY


def add_experiment(engine: Engine) -> int:
    with Session(engine) as session, session.begin():
        row = Experiment(name="x", spec={})
        session.add(row)
        session.flush()
        return row.id


def test_recent_returns_age_and_tokens_for_one_model_within_a_day(engine: Engine) -> None:
    log = DatabaseAttemptLog(engine)
    old = log.start("groq", "m", 5, None)
    kept = log.start("groq", "m", 500, None)
    log.start("groq", "other", 7, None)
    log.finish(kept, 42, None)
    with engine.begin() as connection:
        connection.execute(update(Attempt).where(Attempt.id == old).values(at=time.time() - 90_000))
    ((age, tokens),) = log.recent("groq", "m")
    assert 0 <= age < 60
    assert tokens == 42


def test_an_attempt_that_never_finished_still_counts(engine: Engine) -> None:
    experiment = add_experiment(engine)
    log = DatabaseAttemptLog(engine)
    log.start("groq", "m", 500, experiment)
    assert log.count(experiment) == 1
    assert [tokens for _, tokens in log.recent("groq", "m")] == [500]


def test_mock_attempts_do_not_use_up_the_cap(engine: Engine) -> None:
    experiment = add_experiment(engine)
    log = DatabaseAttemptLog(engine)
    log.start("mock", "stubborn", 5, experiment)
    log.start("ollama", "phi3", 5, experiment)
    assert log.count(experiment) == 1


def test_errors_are_stored_without_keys(engine: Engine) -> None:
    log = DatabaseAttemptLog(engine)
    log.finish(log.start("groq", "m", 5, None), 0, f"bad key {KEY}")
    with Session(engine) as session:
        row = session.scalars(select(Attempt)).one()
    assert row.status == "error"
    assert row.error is not None
    assert KEY not in row.error
