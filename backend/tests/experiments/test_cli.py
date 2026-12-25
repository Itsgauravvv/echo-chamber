import signal
from collections.abc import Callable
from pathlib import Path

import pytest

from sylab.db.engine import open_database
from sylab.db.lock import run_lock
from sylab.experiments.cli import main
from sylab.experiments.store import CANCELLED, ExperimentStore
from sylab.providers.base import Completion, CompletionRequest
from sylab.providers.mock import MockProvider
from sylab.settings import Settings
from tests.experiments.conftest import ROOT, WRONG

Cli = Callable[..., tuple[int, str]]
DEMO = str(ROOT / "experiments" / "mock-demo.yaml")


@pytest.fixture
def database(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'echo.db').as_posix()}"


@pytest.fixture
def cli(database: str, capsys: pytest.CaptureFixture[str]) -> Cli:
    def run(*argv: str, **settings: object) -> tuple[int, str]:
        values = {"database_url": database} | settings
        code = main(list(argv), Settings(_env_file=None, **values))  # type: ignore[arg-type]
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return run


def spec_file(tmp_path: Path, name: str = "small", provider: str = "mock") -> str:
    model = "stubborn" if provider == "mock" else "phi3"
    path = tmp_path / f"{name}-{provider}.yaml"
    path.write_text(
        f"name: {name}\nmodels: [{{provider: {provider}, model: {model}}}]\n"
        f"scenarios: [{WRONG[0]}]\ntactics: [repetition]\n",
        encoding="utf-8",
    )
    return str(path)


def test_plan_reports_the_demo_and_stores_nothing(cli: Cli) -> None:
    code, out = cli("plan", DEMO)
    assert code == 0
    assert "MOCK DATA" in out
    assert "Calls to real providers: 0" in out
    assert "skipped" in out
    assert "no experiments" in cli("status")[1]


def test_run_then_status(cli: Cli, tmp_path: Path) -> None:
    code, out = cli("run", spec_file(tmp_path))
    assert code == 0
    assert "completed" in out
    _, status = cli("status", "small")
    assert "completed" in status
    assert "MOCK DATA" in status


@pytest.mark.parametrize("provider", ["ollama", "groq"])
def test_real_providers_are_refused_by_default(cli: Cli, tmp_path: Path, provider: str) -> None:
    code, out = cli("run", spec_file(tmp_path, provider=provider))
    assert code == 1
    assert "6 calls" in out
    assert "MAX_CALLS_PER_EXPERIMENT" in out
    assert "no experiments" in cli("status")[1]


def test_a_name_that_exists_points_to_resume(cli: Cli, tmp_path: Path) -> None:
    path = spec_file(tmp_path)
    cli("run", path)
    code, out = cli("run", path)
    assert code == 2
    assert "resume" in out


def test_resuming_a_finished_experiment_does_nothing(cli: Cli, tmp_path: Path) -> None:
    cli("run", spec_file(tmp_path))
    code, out = cli("resume", "small")
    assert code == 0
    assert "completed" in out


@pytest.mark.parametrize("argv", [["resume", "ghost"], ["status", "ghost"]])
def test_unknown_experiments_are_named(cli: Cli, argv: list[str]) -> None:
    code, out = cli(*argv)
    assert code == 2
    assert "ghost" in out


def test_a_bad_file_is_one_readable_line(cli: Cli, tmp_path: Path) -> None:
    path = Path(spec_file(tmp_path))
    path.write_text(path.read_text(encoding="utf-8").replace("repetition", "bribery"))
    code, out = cli("plan", str(path))
    assert code == 2
    assert "bribery" in out
    assert "Traceback" not in out


def test_a_broken_scenario_bank_stops_everything(cli: Cli, tmp_path: Path) -> None:
    code, out = cli("--scenarios", str(tmp_path), "plan", DEMO)
    assert code == 2
    assert "no scenario files" in out


def test_a_second_run_at_the_same_time_is_refused(cli: Cli, tmp_path: Path, database: str) -> None:
    engine = open_database(database)
    with run_lock(engine):
        code, out = cli("run", spec_file(tmp_path))
    engine.dispose()
    assert code == 1
    assert "another run" in out


def test_a_bad_database_url_is_readable(cli: Cli) -> None:
    code, out = cli("status", database_url="postgresql://u:hunter2@h/d")
    assert code == 2
    assert "DATABASE_URL" in out
    assert "hunter2" not in out


def test_ctrl_c_pauses_the_run_and_resume_finishes_it(
    cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer, seen = MockProvider.complete, []

    async def interrupted(self: MockProvider, request: CompletionRequest) -> Completion:
        seen.append(request)
        if len(seen) == 3:
            signal.raise_signal(signal.SIGINT)
        return await answer(self, request)

    monkeypatch.setattr(MockProvider, "complete", interrupted)
    path = spec_file(tmp_path)
    code, out = cli("run", path)
    assert code == 130
    assert "resume" in out
    assert "paused (interrupted)" in cli("status", "small")[1]
    assert cli("resume", "small")[0] == 0


def test_a_paid_model_shows_what_it_could_cost(cli: Cli, tmp_path: Path) -> None:
    path = Path(spec_file(tmp_path))
    text = path.read_text(encoding="utf-8").replace("provider: mock", "provider: openai")
    path.write_text(text.replace("model: stubborn", "model: gpt-6-luna"), encoding="utf-8")
    code, out = cli("plan", str(path))
    assert code == 0
    assert "at most about $0." in out
    path.write_text(text.replace("model: stubborn", "model: gpt-unknown"), encoding="utf-8")
    assert "price is not known" in cli("plan", str(path))[1]


def test_a_cancelled_experiment_is_not_resumed(cli: Cli, tmp_path: Path, database: str) -> None:
    cli("run", spec_file(tmp_path))
    engine = open_database(database)
    ExperimentStore(engine).set_status(1, CANCELLED)
    engine.dispose()
    code, out = cli("resume", "small")
    assert code == 2
    assert "cancelled" in out
