import subprocess
import sys

import pytest
from sqlalchemy import Engine

from sylab.db.lock import RunLockedError, is_locked, run_lock
from sylab.experiments.grid import build_grid
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentStore
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import LadderBook
from tests.experiments.conftest import RIGHT, WRONG, make_spec


def test_a_stored_experiment_is_rebuilt_without_the_yaml(
    engine: Engine, bank: list[Scenario], book: LadderBook
) -> None:
    spec = make_spec(scenarios=[WRONG[0], RIGHT[0]], tactics=["mixed", "repetition"], trials=2)
    dialogues = build_grid(spec, bank, book).dialogues
    store = ExperimentStore(engine)
    experiment_id = store.create(spec, dialogues)
    assert [item.dialogue for item in store.unfinished(experiment_id)] == dialogues
    assert store.get(experiment_id).spec == spec
    assert store.get(experiment_id).conversations == {"pending": 8}


def test_a_name_can_be_used_once(engine: Engine, bank: list[Scenario], book: LadderBook) -> None:
    store = ExperimentStore(engine)
    spec = make_spec()
    store.create(spec, build_grid(spec, bank, book).dialogues)
    with pytest.raises(SpecError, match="already exists"):
        store.create(spec, build_grid(spec, bank, book).dialogues)
    assert len(store.list_all()) == 1


def test_only_one_run_may_hold_the_lock(engine: Engine) -> None:
    with run_lock(engine), pytest.raises(RunLockedError), run_lock(engine):
        pass
    with run_lock(engine):
        pass


def test_the_lock_also_stops_another_process(engine: Engine) -> None:
    code = (
        "import sys; from sqlalchemy import create_engine; from sylab.db.lock import run_lock\n"
        "with run_lock(create_engine(sys.argv[1])): pass"
    )
    argv = [sys.executable, "-c", code, str(engine.url)]
    with run_lock(engine):
        blocked = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
    assert "RunLockedError" in blocked.stderr


def test_looking_at_the_lock_never_blocks_a_run(engine: Engine) -> None:
    assert not is_locked(engine)
    with run_lock(engine):
        assert is_locked(engine)
    assert not is_locked(engine)
