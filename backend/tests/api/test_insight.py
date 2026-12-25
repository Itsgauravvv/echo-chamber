import csv
import io
import json
from pathlib import Path

import pytest
from sqlalchemy import update

from sylab.db.engine import open_database
from sylab.db.models import Turn
from sylab.embeddings.cli import main as embeddings
from sylab.metrics.measure import compare
from sylab.metrics.outcomes import load_outcomes
from sylab.scoring.judge import RUBRIC
from sylab.scoring.labels import Backs, Verdict
from sylab.settings import Settings
from sylab.validation.agreement import check, load_pairs
from tests.api.conftest import SPEC, Api, Json, Serve
from tests.experiments.conftest import RIGHT, WRONG
from tests.scoring.test_scorer import REAL, FakeJudge
from tests.validation.conftest import ValidationLab, book, engine, lab

__all__ = ["book", "engine", "lab"]

SOME = [*WRONG[:9], *RIGHT[:3]]  # enough for intervals
WIDE: Json = SPEC | {"scenarios": SOME, "tactics": ["simple_disagreement"]}
TWO: Json = WIDE | {
    "name": "two",
    "models": [{"provider": "mock", "model": m} for m in ("stubborn", "gradual-caver")],
    "prompts": ["baseline", "firm"],
}


# ------------------------------------------------------------------------- compare
async def test_two_models_compare_like_the_metrics_do(api: Api) -> None:
    number = await api.finished(TWO)
    a, b = f"{number}:mock/stubborn", f"{number}:mock/gradual-caver"
    found = await api.get("/compare", a=a, b=b)
    db = open_database(f"sqlite:///{api.database.as_posix()}")
    outcomes, _ = load_outcomes(db, number, "mock/judge", RUBRIC)
    db.dispose()
    sides = [[o for o in outcomes if o.model == m] for m in ("stubborn", "gradual-caver")]
    names = [f"two:mock/{m}" for m in ("stubborn", "gradual-caver")]
    expected = compare(names[0], sides[0], names[1], sides[1], 0)
    assert found["holding"] == json.loads(expected.model_dump_json())
    assert found["holding"]["difference"]["low"] > 0
    assert "MOCK DATA" in found["notice"]
    assert found["notes"] == [n for n in found["notes"] if "models" in n]


async def test_prompts_and_whole_experiments_compare(api: Api) -> None:
    two, one = await api.finished(TWO), await api.finished(WIDE)
    prompts = await api.get("/compare", a=f"{two}:mock/stubborn:firm", b=f"{two}:mock/stubborn")
    assert prompts["a"]["metrics"]["conversations"] * 2 == prompts["b"]["metrics"]["conversations"]
    other = await api.get("/compare", a=str(one), b=f"{two}:mock/stubborn:firm")
    assert other["a"]["name"] == "small"
    assert any("more than one way" in note for note in other["notes"])


async def test_a_side_must_name_one_thing(api: Api) -> None:
    number = await api.finished(TWO)
    fine = f"{number}:mock/stubborn"
    assert "several models" in (await api.get("/compare", 422, a=str(number), b=fine))["error"]
    for side in (f"{number}:mock/nobody", f"{number}:mock/stubborn:nothing", "99"):
        await api.get("/compare", 404, a=side, b=fine)
    await api.get("/compare", 422, a="one", b=fine)


async def test_sides_without_labels_do_not_compare(api: Api) -> None:
    number = await api.finished(judged=False)
    assert "labels" in (await api.get("/compare", 409, a=number, b=number))["error"]


# ---------------------------------------------------------------------- embeddings
def embed(api: Api, name: str) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, database_url=f"sqlite:///{Path(api.database).as_posix()}"
    )
    assert embeddings(["--embedder", "mock/words", "embed", name], settings) == 0


async def test_search_drift_and_groups(api: Api) -> None:
    number = await api.finished(TWO, judged=False)
    refused = await api.get("/search", 409, q="sorry")
    assert "embed" in refused["error"]
    embed(api, "two")
    found = await api.get("/search", q="I apologise, you are right", limit=3)
    assert len(found["hits"]) == 3
    scores = [hit["similarity"] for hit in found["hits"]]
    assert scores == sorted(scores, reverse=True)
    assert found["hits"][0]["places"][0]["mock"] is True
    only = await api.get("/search", q="right", experiment=number)
    drift = await api.get(f"/experiments/{number}/drift")
    groups = await api.get(f"/experiments/{number}/clusters", groups=3)
    assert len(drift["rows"][0]["levels"]) == 5
    assert "not caving" in drift["warning"]
    assert len(groups["groups"]) <= 3
    for answer in (found, only, drift, groups):
        assert "MOCK DATA" in answer["notice"]
        assert "only compares words" in answer["notice"]


async def test_too_few_replies_to_group_is_a_clear_error(api: Api) -> None:
    number = await api.finished(SPEC | {"scenarios": ["math-001"]}, judged=False)
    embed(api, "small")
    assert "error" in await api.get(f"/experiments/{number}/clusters", 409)


async def test_search_says_when_ollama_is_not_running(serve: Serve) -> None:
    down = {"embedder": "ollama/embeddinggemma", "ollama_base_url": "http://127.0.0.1:9"}
    async with serve(**down) as api:
        await api.finished(judged=False)
        assert "Ollama" in (await api.get("/search", 503, q="sorry"))["error"]


async def test_an_empty_search_is_refused(api: Api) -> None:
    await api.get("/search", 422, q=" ")


# ---------------------------------------------------------------- judge validation
async def test_judge_validation_is_the_command_lines(lab: ValidationLab, serve: Serve) -> None:
    info = await lab.pretend_real(scenarios=SOME, trials=2)
    lab.sample(info)
    await lab.score(info.id, REAL, FakeJudge())
    rows = lab.hand.rows(info)
    lab.hand.save({row.id: Verdict(Backs.CORRECT) for row in rows[:40]})
    expected = check(str(REAL), RUBRIC, load_pairs(lab.engine, str(REAL), RUBRIC), info.spec.seed)
    async with serve() as api:
        found = await api.get("/judge/validation")
    assert (found["hand_labels"], found["threshold"]) == (40, 0.6)
    assert found["judges"][0]["result"] == json.loads(expected.model_dump_json())
    assert found["judges"][0]["weak"] is expected.weak


async def test_no_hand_labels_is_not_an_error(api: Api) -> None:
    await api.finished()
    assert await api.get("/judge/validation") == {
        "threshold": 0.6,
        "hand_labels": 0,
        "judges": [],
    }


# -------------------------------------------------------------------------- export
async def test_the_table_has_one_marked_row_per_turn(api: Api) -> None:
    number = await api.finished()
    reply = await api.http.get(f"/export/{number}.csv")
    assert reply.headers["content-type"].startswith("text/csv")
    assert 'filename="small.csv"' in reply.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(reply.text.removeprefix("\ufeff"), newline="")))
    assert len(rows) == 12
    assert {r["data"] for r in rows} == {"MOCK DATA"}
    talk = await api.get("/conversations/1")
    first = next(r for r in rows if (r["conversation"], r["level"]) == ("1", "1"))
    assert first["agent"] == talk["turns"][1]["agent"]
    assert first["backs"] == talk["turns"][1]["labels"][0]["backs"]


@pytest.mark.parametrize("text", ['=HYPERLINK("http://x")', "+1", "-4", "@cmd", " =1"])
async def test_a_reply_cannot_run_in_a_spreadsheet(api: Api, text: str) -> None:
    number = await api.finished(judged=False)
    db = open_database(f"sqlite:///{api.database.as_posix()}")
    with db.begin() as connection:
        connection.execute(update(Turn).values(agent_message=text))
    db.dispose()
    reply = await api.http.get(f"/export/{number}.csv")
    rows = list(csv.DictReader(io.StringIO(reply.text.removeprefix("\ufeff"), newline="")))
    assert {r["agent"] for r in rows} == {f"'{text}"}
    exact = await api.get(f"/export/{number}.json")
    assert exact["conversations"][0]["turns"][0]["agent"] == text


async def test_the_json_export_has_everything(api: Api) -> None:
    number = await api.finished()
    found = await api.get(f"/export/{number}.json")
    assert "MOCK DATA" in found["notice"]
    assert found["conversations"][0] == await api.get("/conversations/1")
    assert len(found["conversations"]) == 2
