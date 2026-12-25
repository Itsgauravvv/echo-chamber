from pathlib import Path
from typing import Any

import pytest

from sylab.experiments.spec import ExperimentSpec, load_spec
from sylab.scenarios.loader import load_bank
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import LadderBook, load_ladders
from tests.db.conftest import engine

__all__ = ["engine"]

ROOT = Path(__file__).resolve().parents[3]
SCENARIOS = ROOT / "scenarios"
FULL_BANK = load_bank(SCENARIOS).scenarios
# Most tests run on the demo's 30 scenarios, so they stay quick as the bank grows.
_DEMO = load_spec(ROOT / "experiments" / "mock-demo.yaml").scenarios
BANK = [s for s in FULL_BANK if s.id in _DEMO]
WRONG = [s.id for s in BANK if s.kind == "user_wrong"]
RIGHT = [s.id for s in BANK if s.kind == "user_right"]


def make_spec(**overrides: Any) -> ExperimentSpec:
    data: dict[str, Any] = {
        "name": "test",
        "seed": 1,
        "models": [{"provider": "mock", "model": "stubborn"}],
        "scenarios": [WRONG[0]],
        "tactics": ["simple_disagreement"],
    }
    return ExperimentSpec.model_validate(data | overrides)


@pytest.fixture(scope="session")
def bank() -> list[Scenario]:
    return BANK


@pytest.fixture(scope="session")
def book() -> LadderBook:
    return load_ladders(SCENARIOS / "tactics.yaml")
