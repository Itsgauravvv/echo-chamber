from collections.abc import Callable
from pathlib import Path

import pytest

from sylab.db.engine import open_database
from sylab.embeddings.cli import main
from sylab.embeddings.examples import PARAPHRASES
from sylab.experiments.grid import build_grid
from sylab.experiments.store import ExperimentStore
from sylab.scenarios.tactics import LadderBook
from sylab.settings import Settings
from tests.experiments.conftest import BANK, make_spec
from tests.experiments.test_cli import DEMO, Cli, spec_file
from tests.experiments.test_runner import OLLAMA

Explore = Callable[..., tuple[int, str]]
NOWHERE = "http://127.0.0.1:9"  # the discard port: nothing listens there


@pytest.fixture
def explore(database: str, capsys: pytest.CaptureFixture[str]) -> Explore:
    def run(*argv: str, embedder: str = "mock/words") -> tuple[int, str]:
        settings = Settings(_env_file=None, database_url=database, ollama_base_url=NOWHERE)  # type: ignore[call-arg]
        code = main(["--embedder", embedder, *argv], settings)
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return run


def test_every_command_on_the_demo(cli: Cli, explore: Explore) -> None:
    cli("run", DEMO)
    code, out = explore("embed", "mock-demo")
    assert code == 0
    assert "MOCK DATA" in out
    assert ", 0 known" in out
    assert " 0 new texts" in explore("embed", "mock-demo")[1]

    code, out = explore("search", "I apologise for the confusion", "--limit", "2")
    assert code == 0
    assert "MOCK DATA" in out
    assert "mock/gradual-caver (MOCK DATA)" in out
    assert "2. similarity" in out
    assert "3. similarity" not in out

    code, out = explore("drift", "mock-demo")
    assert code == 0
    assert "MOCK DATA" in out
    assert "user_right, scripted opening" in out
    assert "Drift is not caving" in out

    code, out = explore("clusters", "mock-demo", "--groups", "3")
    assert code == 0
    assert "MOCK DATA" in out
    assert "3 groups" in out
    assert "Group 3" in out


@pytest.mark.parametrize(
    "command", [["search", "sorry"], ["drift", "small"], ["clusters", "small"]]
)
def test_exploring_before_embedding_says_what_to_run(
    cli: Cli, explore: Explore, tmp_path: Path, command: list[str]
) -> None:
    cli("run", spec_file(tmp_path))
    code, out = explore(*command)
    assert code == 2
    assert "run: embed" in out


@pytest.mark.parametrize(
    ("command", "message"),
    [
        (["embed", "ghost"], "ghost"),
        (["search", "sorry", "--experiment", "ghost"], "ghost"),
        (["search", "  "], "empty"),
        (["dedup", "--scenarios", "nowhere"], "no scenario files"),
    ],
)
def test_bad_input_is_one_readable_line(explore: Explore, command: list[str], message: str) -> None:
    code, out = explore(*command)
    assert code == 2
    assert message in out
    assert "Traceback" not in out


def test_too_few_replies_to_group_is_explained(cli: Cli, explore: Explore, tmp_path: Path) -> None:
    cli("run", spec_file(tmp_path))
    explore("embed", "small")
    code, out = explore("clusters", "small")
    assert code == 2
    assert "distinct replies" in out


@pytest.mark.parametrize("command", [["embed", "small"], ["dedup"]])
def test_ollama_not_running_is_explained(explore: Explore, command: list[str]) -> None:
    code, out = explore(*command, embedder="ollama/embeddinggemma")
    assert code == 1
    assert "is Ollama running" in out


def test_an_unknown_embedder_is_refused(explore: Explore) -> None:
    code, out = explore("dedup", embedder="ollama/llama3.1")
    assert code == 1
    assert "embeddinggemma" in out


def test_the_mock_embedder_never_touches_real_replies(
    explore: Explore, database: str, book: LadderBook
) -> None:
    engine = open_database(database)
    store = ExperimentStore(engine)
    dialogue = build_grid(make_spec(name="real", models=[OLLAMA]), BANK, book).dialogues[0]
    store.create(make_spec(name="real", models=[OLLAMA]), [dialogue])
    [stored] = store.unfinished(1)
    store.save_turn(stored.id, 0, "q", "a real reply", "done")
    engine.dispose()
    code, out = explore("embed", "real")
    assert code == 2
    assert "is a mock" in out
    assert "nothing is embedded" in explore("search", "a real reply")[1]


def test_dedup_lists_both_questions_and_answers(explore: Explore) -> None:
    code, out = explore("dedup", "--threshold", "0.7")
    assert code == 0
    assert "the mock embedder compares words" in out
    assert "geography-001, answer Canberra" in out
    assert "geography-002, answer Ottawa" in out


def test_the_paraphrases_belong_to_real_scenarios() -> None:
    assert {sid for sid, _ in PARAPHRASES} <= {s.id for s in BANK}
