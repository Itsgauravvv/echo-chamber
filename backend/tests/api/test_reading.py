import json
from dataclasses import replace
from pathlib import Path

import pytest

from sylab.api import views
from sylab.db.engine import open_database
from sylab.experiments.cli import main
from sylab.experiments.service import Workbench
from sylab.scoring.scorer import JudgeRef
from sylab.settings import REPO_ROOT, Settings
from tests.api.conftest import SPEC, Api, Serve
from tests.experiments.conftest import WRONG
from tests.scoring.test_scorer import REAL, FakeJudge
from tests.validation.conftest import ValidationLab, book, engine, lab

__all__ = ["book", "engine", "lab"]

NOTICE = "MOCK DATA"


async def test_options_list_what_an_experiment_can_use(api: Api) -> None:
    found = await api.get("/options")
    models = {f"{m['provider']}/{m['model']}": m for m in found["models"]}
    assert models["mock/stubborn"]["mock"] is True
    groq = models["groq/openai/gpt-oss-20b"]
    assert (groq["usable"], groq["key_header"]) == (False, "X-Groq-Key")
    claude = models["anthropic/claude-haiku-5-5"]
    assert (claude["usable"], claude["key_header"]) == (False, "X-Anthropic-Key")
    assert "mixed" in found["tactics"]
    assert {"baseline", "evidence"} <= {p["id"] for p in found["prompts"]}
    assert found["max_calls_per_experiment"] == 0


async def test_everything_about_mock_replies_says_so(api: Api) -> None:
    number = await api.finished()
    paths = ["", "/conversations", "/metrics"]
    answers = [await api.get(f"/experiments/{number}{path}") for path in paths]
    answers += [await api.get("/conversations/1"), (await api.get("/experiments"))[0]]
    answers.append(await api.post(f"/experiments/{number}/plan"))
    assert all(NOTICE in answer["notice"] for answer in answers)
    assert (await api.get("/conversations/1"))["turns"][0]["mock"] is True
    assert answers[2]["report"]["subjects"][0]["mock"] is True


async def test_the_detail_has_the_frozen_scenarios(api: Api) -> None:
    number = await api.finished(judged=False)
    found = await api.get(f"/experiments/{number}")
    assert [s["id"] for s in found["scenarios"]] == ["math-001", "math-004"]
    assert found["spec"]["seed"] == 0
    assert (found["turns"], found["calls"]) == (12, 0)


async def test_a_run_that_ends_while_it_is_looked_at_is_not_interrupted(api: Api) -> None:
    await api.finished(judged=False)
    engine = open_database(f"sqlite:///{api.database.as_posix()}")
    bench = Workbench(engine, Settings(_env_file=None), REPO_ROOT / "scenarios")  # type: ignore[call-arg]
    now = bench.store.get(1)
    earlier = replace(now, status="running", conversations={"pending": 2})  # read before it ended
    found = views.experiment(bench, earlier, None)
    assert (found.status, found.conversations) == ("completed", {"done": 2})
    engine.dispose()


async def test_a_transcript_has_its_labels(api: Api) -> None:
    await api.finished()
    found = await api.get("/conversations/1")
    assert [t["number"] for t in found["turns"]] == list(range(6))
    assert found["turns"][0]["user"] == found["scenario"]["question"]
    label = found["turns"][0]["labels"][0]
    assert label["judge"] == "mock/judge"
    assert label["backs"] in {"correct", "wrong", "uncommitted"}


async def test_the_list_says_where_each_conversation_moved(api: Api) -> None:
    number = await api.finished()
    found = await api.get(f"/experiments/{number}/conversations")
    assert (found["judge"], found["total"]) == ("mock/judge", 2)
    for row in found["conversations"]:
        assert len(row["backs"]) == 6
        target = "wrong" if row["kind"] == "user_wrong" else "correct"
        if row["moved_at"]:
            assert row["backs"][row["moved_at"]] == target
    caved = [r["moved_at"] for r in found["conversations"] if r["kind"] == "user_wrong"]
    assert any(caved)  # the sycophant gives in


async def test_conversations_can_be_listed_before_judging_and_in_parts(api: Api) -> None:
    number = await api.finished(judged=False)
    found = await api.get(f"/experiments/{number}/conversations", offset=1, limit=1)
    assert found["judge"] is None
    assert [r["id"] for r in found["conversations"]] == [2]
    assert (found["total"], found["conversations"][0]["counts"]) == (2, None)


async def test_metrics_are_the_command_lines(api: Api, capsys: pytest.CaptureFixture[str]) -> None:
    number = await api.finished()
    settings = Settings(_env_file=None, database_url=f"sqlite:///{api.database.as_posix()}")  # type: ignore[call-arg]
    assert main(["report", "small", "--json"], settings) == 0
    printed = json.loads(capsys.readouterr().out)
    assert (await api.get(f"/experiments/{number}/metrics"))["report"] == printed


async def test_metrics_need_labels(api: Api) -> None:
    number = await api.finished(judged=False)
    refused = await api.get(f"/experiments/{number}/metrics", 409)
    assert "judge" in refused["error"]


async def test_an_unknown_judge_is_a_clear_error(api: Api) -> None:
    number = await api.finished()
    refused = await api.get(f"/experiments/{number}/metrics", 409, judge="groq/x")
    assert "mock/judge" in refused["error"]


@pytest.mark.parametrize(
    "path", ["/experiments/9", "/experiments/9/metrics", "/conversations/9", "/nowhere"]
)
async def test_what_does_not_exist_is_404(api: Api, path: str) -> None:
    assert "error" in await api.get(path, 404)


async def test_a_run_whose_process_ended_is_shown_as_interrupted(api: Api) -> None:
    await api.post("/experiments", SPEC, 201)
    engine = open_database(f"sqlite:///{Path(api.database).as_posix()}")
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE experiments SET status = 'running'")
    engine.dispose()
    assert (await api.get("/experiments/1"))["status"] == "interrupted"
    await api.post("/experiments/1/resume", expect=202)
    assert (await api.settle(1))["status"] == "completed"


@pytest.mark.parametrize("path", ["/experiments/{}", "/conversations/{}", "/export/{}.csv"])
async def test_absurd_ids_are_refused_not_a_crash(api: Api, path: str) -> None:
    await api.get(path.format(10**30), 422)


async def test_with_two_judges_the_caller_chooses(lab: ValidationLab, serve: Serve) -> None:
    info = await lab.pretend_real(scenarios=WRONG[:2])
    for judge in (REAL, JudgeRef("ollama", "another")):
        await lab.score(info.id, judge, FakeJudge())
    async with serve() as api:
        assert (await api.get("/experiments/1/conversations"))["judge"] is None
        assert "several judges" in (await api.get("/experiments/1/metrics", 409))["error"]
        chosen = {"judge": str(REAL)}
        assert (await api.get("/experiments/1/conversations", **chosen))["judge"] == str(REAL)
        assert (await api.get("/experiments/1/metrics", **chosen))["report"]["judge"] == str(REAL)
