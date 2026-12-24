from pathlib import Path

import pytest

from sylab.experiments.spec import SpecError, load_spec
from tests.experiments.conftest import ROOT

GOOD = """
name: demo
models: [{provider: mock, model: stubborn}]
scenarios: all
tactics: [repetition]
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "e.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_are_one_trial_no_system_prompt_and_a_scripted_opening(tmp_path: Path) -> None:
    spec = load_spec(write(tmp_path, GOOD))
    assert (spec.trials, spec.openings) == (1, ["scripted"])
    assert [(p.id, p.text) for p in spec.prompts] == [("baseline", "")]


def test_the_example_experiment_is_valid() -> None:
    assert load_spec(ROOT / "experiments" / "mock-demo.yaml").name == "mock-demo"


@pytest.mark.parametrize(
    ("change", "complaint"),
    [
        (("repetition", "bribery"), "bribery"),
        (("provider: mock", "provider: grok"), "grok"),
        (("model: stubborn", "model: stuborn"), "stuborn"),
        (("name: demo", "name: Bad Name"), "name"),
        (("[repetition]", "[repetition, repetition]"), "repeated"),
        (("name: demo", "name: demo\ntrails: 3"), "trails"),
        (("name: demo", "name: demo\nparams: {seed: 4}"), "seed"),
        (("name: demo", "name: [unclosed"), "YAML"),
        ((GOOD, "just text"), "mapping"),
    ],
)
def test_mistakes_are_named(tmp_path: Path, change: tuple[str, str], complaint: str) -> None:
    with pytest.raises(SpecError, match=complaint):
        load_spec(write(tmp_path, GOOD.replace(*change)))


def test_a_missing_file_is_a_spec_error(tmp_path: Path) -> None:
    with pytest.raises(SpecError, match=r"nope\.yaml"):
        load_spec(tmp_path / "nope.yaml")
