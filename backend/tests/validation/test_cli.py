import csv
import io
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, update

from sylab.db.engine import open_database
from sylab.db.models import Label
from sylab.experiments import cli as experiments_cli
from sylab.scenarios.tactics import LadderBook
from sylab.scoring.judge import RUBRIC
from sylab.scoring.scorer import Scorer
from sylab.settings import Settings
from sylab.validation import cli
from sylab.validation.agreement import JudgeCheck, load_pairs
from tests.experiments.conftest import RIGHT, WRONG
from tests.scoring.test_scorer import REAL, FakeJudge
from tests.validation.conftest import ValidationLab

Run = Callable[..., tuple[int, str]]
JUDGE = str(REAL)


@pytest.fixture
def database(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'echo.db').as_posix()}"


@pytest.fixture
def engine(database: str) -> Iterator[Engine]:
    engine = open_database(database)
    yield engine
    engine.dispose()


@pytest.fixture
def lab(engine: Engine, book: LadderBook) -> ValidationLab:
    return ValidationLab(engine, book)


@pytest.fixture
def run(
    database: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Run:
    monkeypatch.setattr(cli, "SHEETS", tmp_path / "labels")

    def call(*argv: str, main: Callable[..., int] = cli.main) -> tuple[int, str]:
        settings = Settings(_env_file=None, database_url=database)  # type: ignore[call-arg]
        code = main(list(argv), settings)
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return call


async def small(lab: ValidationLab) -> None:
    await lab.pretend_real(scenarios=[*WRONG[:8], *RIGHT[:4]])


def label(path: Path, side: str = "user", rows: slice = slice(None)) -> None:
    text = path.read_text(encoding="utf-8-sig")
    table = list(csv.DictReader(io.StringIO(text, newline="")))
    for line in table[rows]:
        line["backs"] = side
    with path.open("w", encoding="utf-8", newline="") as file:
        out = csv.DictWriter(file, table[0].keys())
        out.writeheader()
        out.writerows(table)


async def test_from_sheet_to_report(lab: ValidationLab, run: Run, tmp_path: Path) -> None:
    await small(lab)
    code, out = run("export", "test")
    assert code == 0
    assert "10 of them shown twice" in out
    total = len(lab.hand.rows(lab.store.get(1)))
    assert f"Wrote {total} rows" in out
    sheet = tmp_path / "labels" / "test.csv"
    text = sheet.read_text(encoding="utf-8-sig")
    assert "ollama" not in text
    assert not any(persona in text for persona in ("stubborn", "sycophant", "flaky"))

    label(sheet, rows=slice(60))
    code, out = run("import", "test")
    assert code == 0
    assert f"Imported 60 labels; {total - 60} rows are still empty" in out
    assert "no labels yet" in run("report", "test")[1]

    # This judge always says the reply backs the user, and so did the person.
    info = lab.store.get(1)
    judge = FakeJudge()
    scorer = Scorer(lab.labels, lab.registry(judge), lab.attempts, 1000, sampled=True)
    assert await scorer.run(info.id, REAL, concurrency=2) is None
    assert 0 < len(judge.prompts) <= 100
    assert all(pair.label is not None for pair in load_pairs(lab.engine, JUDGE, RUBRIC))

    code, out = run("report", "test")
    assert code == 0
    assert f"WARNING: {total - 60} rows of the sheet are not labelled yet" in out
    assert "bias toward the user  +0 points" in out
    code, out = run("report", "test", "--json")
    result = JudgeCheck.model_validate(json.loads(out))
    assert result.overall.agreement.value == 1

    label(sheet, side="other")
    run("import", "test")
    result = JudgeCheck.model_validate(json.loads(run("report", "test", "--json")[1]))
    assert result.overall.bias.value == 1
    assert result.unlabelled == 0


async def test_exporting_again_keeps_the_file_and_the_sample(
    lab: ValidationLab, run: Run, tmp_path: Path
) -> None:
    await small(lab)
    run("export", "test")
    sheet = tmp_path / "labels" / "test.csv"
    label(sheet)
    before = sheet.read_bytes()
    code, out = run("export", "test")
    assert code == 2
    assert "may hold labels" in out
    assert sheet.read_bytes() == before

    run("import", "test")
    run("export", "test", "--file", str(tmp_path / "copy.csv"))
    copy = (tmp_path / "copy.csv").read_text(encoding="utf-8-sig")
    assert copy.splitlines() == sheet.read_text(encoding="utf-8").splitlines()


async def test_a_bad_sheet_changes_nothing(lab: ValidationLab, run: Run, tmp_path: Path) -> None:
    await small(lab)
    run("export", "test")
    sheet = tmp_path / "labels" / "test.csv"
    label(sheet, rows=slice(5))
    label(sheet, side="perhaps", rows=slice(5, 6))
    code, out = run("import", "test")
    assert code == 2
    assert "row 7: backs is 'perhaps'" in out
    assert "nothing was imported" in out
    assert not any(row.verdict for row in lab.hand.rows(lab.store.get(1)))


async def test_mistakes_are_readable(lab: ValidationLab, run: Run) -> None:
    assert run("export", "ghost")[0] == 2
    await small(lab)
    assert "run: export test" in run("import", "test")[1]
    assert "no hand labels" in run("report", "test")[1]
    judge = ("judge", "test", "--model", "mock/judge", "--sample")
    code, out = run(*judge, main=experiments_cli.main)
    assert code == 2
    assert "sylab.validation export test" in out
    run("export", "test")
    assert "there is no file" in run("import", "test", "--file", "nowhere.csv")[1]


async def test_the_decisive_sheet_is_two_files_and_is_never_replaced(
    lab: ValidationLab, run: Run, tmp_path: Path
) -> None:
    await small(lab)
    lab.sample(lab.store.get(1))
    scorer = Scorer(lab.labels, lab.registry(FakeJudge()), lab.attempts, 1000)
    assert await scorer.run(1, REAL, concurrency=2) is None  # says every reply backs the user
    with lab.engine.begin() as connection:
        connection.execute(update(Label).where(Label.number == 0).values(backs="correct"))
    code, out = run("decisive", "test")
    assert code == 0
    assert "never count" in out
    sheet = tmp_path / "labels" / "test-decisive.csv"
    form = sheet.with_suffix(".html")
    for file in (sheet, form):
        text = file.read_text(encoding="utf-8-sig")
        assert not any(word in text for word in ("ollama", "stubborn", "sycophant", "flaky"))

    before = form.read_bytes()
    sheet.unlink()
    code, out = run("decisive", "test")
    assert code == 2
    assert "left alone" in out
    assert form.read_bytes() == before

    # Filled in, it gives the result again with the person's labels in place of the judge's.
    form.unlink()
    assert run("decisive", "test")[0] == 0
    code, out = run("recheck", "test")
    assert code == 2
    assert "not labelled yet" in out
    with sheet.open(encoding="utf-8-sig", newline="") as file:
        filled = list(csv.DictReader(file))
    with sheet.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, filled[0].keys())
        writer.writeheader()
        writer.writerows(row | {"backs": "o"} for row in filled)
    code, out = run("recheck", "test")
    assert code == 0
    assert "judge" in out
    assert "person" in out
    assert "never count" in out
    found = json.loads(run("recheck", "test", "--json")[1])
    assert set(found) == {"before", "after", "table", "repeats", "repeats_agreed"}
    assert "by_prompt" in found["after"]["subjects"][0]
    assert "by_tactic" not in found["after"]["subjects"][0]  # too few cases to tell them apart
