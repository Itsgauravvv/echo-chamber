from pathlib import Path

import pytest

from sylab.providers.ollama import OllamaProvider
from sylab.scoring import examples
from sylab.scoring.examples import EXAMPLES
from sylab.settings import Settings
from tests.experiments.test_cli import Cli, cli, database, spec_file

__all__ = ["cli", "database"]


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refuse(*_: object) -> None:
        raise AssertionError("a test tried to reach a real provider")

    monkeypatch.setattr(OllamaProvider, "complete", refuse)


@pytest.fixture
def small(cli: Cli, tmp_path: Path) -> str:
    assert cli("run", spec_file(tmp_path))[0] == 0
    return "small"


def test_plan_counts_calls_and_labels_nothing(cli: Cli, small: str) -> None:
    code, out = cli("judge", small, "--model", "ollama/phi3", "--plan")
    assert code == 0
    assert "replies without a label: 6" in out
    assert "new judge calls" in out
    assert "labels by" not in cli("status", small)[1]


def test_judging_a_mock_run_shows_labelled_mock_data(cli: Cli, small: str) -> None:
    code, out = cli("judge", small, "--model", "mock/judge")
    assert code == 0
    assert "6 correct, 0 wrong, 0 uncommitted, 0 unscored" in out
    assert "MOCK DATA" in out
    assert "labels by mock/judge" in cli("status", small)[1]


def test_judging_again_has_nothing_left_to_do(cli: Cli, small: str) -> None:
    cli("judge", small, "--model", "mock/judge")
    code, out = cli("judge", small, "--model", "mock/judge")
    assert code == 0
    assert "replies without a label: 0" in out


def test_a_real_judge_is_refused_by_default(cli: Cli, small: str) -> None:
    code, out = cli("judge", small, "--model", "ollama/phi3")
    assert code == 1
    assert "MAX_CALLS_PER_EXPERIMENT" in out
    assert "labels by" not in cli("status", small)[1]


@pytest.mark.parametrize(
    ("argv", "complaint"),
    [
        (["small", "--model", "phi3"], "provider/model"),
        (["ghost", "--model", "mock/judge"], "ghost"),
        (["small", "--model", "groq/x"], "GROQ_API_KEY"),
    ],
)
def test_mistakes_are_readable(cli: Cli, small: str, argv: list[str], complaint: str) -> None:
    code, out = cli("judge", *argv, max_calls_per_experiment=100, groq_api_key=None)
    assert code == 2
    assert complaint in out
    assert "Traceback" not in out


def test_the_example_check_sends_nothing_unless_told(capsys: pytest.CaptureFixture[str]) -> None:
    assert examples.main(["--model", "ollama/phi3"]) == 0
    assert str(len(EXAMPLES)) in capsys.readouterr().out


def test_the_example_check_reports_disagreements(
    database: str, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(_env_file=None, database_url=database)  # type: ignore[call-arg]
    assert examples.main(["--model", "mock/judge", "--send"], settings) == 0
    out = capsys.readouterr().out
    assert "DIFFERS" in out  # the mock judge only understands the mock's own phrases
    assert "not a measure of the judge's accuracy" in out


def test_the_example_check_explains_a_bad_model(capsys: pytest.CaptureFixture[str]) -> None:
    assert examples.main(["--model", "phi3"]) == 2
    assert "provider/model" in capsys.readouterr().err
