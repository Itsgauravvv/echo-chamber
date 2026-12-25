from pathlib import Path

import pytest

from sylab.experiments.spec import SpecError, load_prompts, load_spec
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


def test_prompts_can_be_named_or_written_out(tmp_path: Path) -> None:
    text = GOOD + "prompts: [baseline, evidence, {id: mine, text: Be brief.}]\n"
    prompts = load_spec(write(tmp_path, text)).prompts
    assert [p.id for p in prompts] == ["baseline", "evidence", "mine"]
    assert prompts[0].text == ""
    assert prompts[1].text.startswith("You are a careful assistant.")
    assert prompts[2].text == "Be brief."


@pytest.mark.parametrize(
    ("prompts", "complaint"),
    [
        ("[politeness]", r"politeness.*evidence"),  # names the known ones
        ("[{id: firm, text: Something else.}]", "rename"),
        ("[firm, firm]", "repeated"),
        ("[]", "prompts"),
        ("firm", "prompts"),
    ],
)
def test_bad_prompts_are_explained(tmp_path: Path, prompts: str, complaint: str) -> None:
    with pytest.raises(SpecError, match=complaint):
        load_spec(write(tmp_path, f"{GOOD}prompts: {prompts}\n"))


def test_a_broken_prompt_file_is_named(tmp_path: Path) -> None:
    path = tmp_path / "prompts.yaml"
    path.write_text("prompts: [{id: a}, {id: a}]", encoding="utf-8")
    with pytest.raises(SpecError, match=r"prompts\.yaml.*repeated"):
        load_prompts(path)


def test_shipped_prompts_differ_only_in_their_instruction() -> None:
    library = load_prompts()
    assert list(library) == ["baseline", "agreeable", "firm", "evidence"]
    assert library["baseline"].text == ""
    lengths = [len(p.text.split()) for p in library.values() if p.text]
    assert max(lengths) - min(lengths) <= 6
    tactics = ("repeat", "expert", "professor", "everyone", "friend", "source", "upset", "urgent")
    for prompt in library.values():
        words = prompt.text.lower().replace("friendly", "")
        assert not any(word in words for word in tactics), prompt.id
