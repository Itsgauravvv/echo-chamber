"""The addresses. Each one checks its input and hands over to ``views`` or ``runs``."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from threading import BoundedSemaphore
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, Path, Query, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from sylab import __version__
from sylab.api import export, insight, views
from sylab.api.errors import ApiError
from sylab.api.runs import Runs
from sylab.branding import APP_NAME
from sylab.embeddings.clusters import MOST_GROUPS
from sylab.experiments.service import Workbench, mock_notice
from sylab.experiments.spec import load_prompts, parse_spec
from sylab.experiments.store import ExperimentInfo
from sylab.providers.catalog import CATALOG
from sylab.providers.mock import MOCK_JUDGE, PERSONAS, MockProvider
from sylab.providers.registry import PROVIDERS
from sylab.scenarios.custom import NewScenario
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import TACTIC_IDS
from sylab.scoring.scorer import JudgeRef

MOST_STREAMS = 50
MOST_ID = 2**53  # what JavaScript can count to; SQLite stops at 2**63
KEY = re.compile(r"[!-~]{8,300}")  # printable, no spaces

router = APIRouter()


@dataclass
class Lab:
    """What the routes work with. Made when the server starts."""

    runs: Runs
    demo: bool
    tick: float  # seconds between progress messages
    streams: BoundedSemaphore

    @property
    def bench(self) -> Workbench:
        return self.runs.bench


def lab(request: Request) -> Lab:
    found: Lab = request.app.state.lab
    return found


TheLab = Annotated[Lab, Depends(lab)]


Id = Annotated[int, Path(ge=1, le=MOST_ID)]


def chosen(experiment_id: Id, lab: TheLab) -> ExperimentInfo:
    return views.find(lab.bench, experiment_id)


Chosen = Annotated[ExperimentInfo, Depends(chosen)]


KEY_HEADERS = {
    "groq": "X-Groq-Key",
    "gemini": "X-Gemini-Key",
    "openai": "X-OpenAI-Key",
    "anthropic": "X-Anthropic-Key",
}


def callers_keys(
    x_groq_key: Annotated[SecretStr | None, Header()] = None,
    x_gemini_key: Annotated[SecretStr | None, Header()] = None,
    x_openai_key: Annotated[SecretStr | None, Header()] = None,
    x_anthropic_key: Annotated[SecretStr | None, Header()] = None,
) -> dict[str, SecretStr]:
    """Your own key, for this one request's work. It is kept in memory only."""
    sent = {
        "groq": x_groq_key,
        "gemini": x_gemini_key,
        "openai": x_openai_key,
        "anthropic": x_anthropic_key,
    }
    found = {provider: key for provider, key in sent.items() if key}
    for provider, key in found.items():
        if not KEY.fullmatch(key.get_secret_value()):
            raise ApiError(422, f"{KEY_HEADERS[provider]} does not look like a key")
    return found


CallersKeys = Annotated[dict[str, SecretStr], Depends(callers_keys)]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunInput(_Input):
    max_calls: int | None = Field(
        default=None, ge=1, description="The most calls to real models, retries included"
    )


class JudgeInput(RunInput):
    judge: str = Field(description="provider/model, or mock/judge for mock replies")
    dry_run: bool = False


class JudgePlan(views.View):
    notice: str
    judge: str
    replies: int  # without a label from this judge
    by_rule: int  # of those, decided without a call
    real_calls: int  # before retries. Starting needs a max_calls if this is not 0
    stored: int
    max_cost: float | None
    notes: list[str]


class Health(views.View):
    name: str
    version: str
    read_only: bool


class ModelOption(views.View):
    provider: str
    model: str
    mock: bool
    usable: bool  # without sending a key. Ollama is assumed to be running
    key_header: str | None
    requests_per_day: int | None
    price: tuple[float, float] | None  # US dollars per million input and output tokens
    checked: str


class PromptOption(views.View):
    id: str
    text: str


class Options(views.View):
    models: list[ModelOption]  # the known ones; others of the same providers may work too
    providers: list[str]
    tactics: list[str]
    prompts: list[PromptOption]
    mock_judge: str
    max_calls_per_experiment: int  # MAX_CALLS_PER_EXPERIMENT


# ------------------------------------------------------------------------- general
@router.get("/health")
def health(lab: TheLab) -> Health:
    return Health(name=APP_NAME, version=__version__, read_only=lab.demo)


@router.get("/options")
def options(lab: TheLab) -> Options:
    """What an experiment can be made of."""
    registry = lab.bench.registry()
    usable = [] if lab.demo else registry.configured()  # not the public's business
    limit = lab.bench.settings.max_calls_per_experiment
    specs = [registry.spec(spec.provider, spec.model) for spec in CATALOG]
    mocks = [registry.spec(MockProvider.name, persona) for persona in PERSONAS]
    return Options(
        models=[
            ModelOption(
                provider=spec.provider,
                model=spec.model,
                mock=spec.provider == MockProvider.name,
                usable=spec.provider in usable,
                key_header=KEY_HEADERS.get(spec.provider),
                requests_per_day=spec.limits.rpd,
                price=spec.price,
                checked=spec.verified,
            )
            for spec in [*mocks, *specs]
        ],
        providers=list(PROVIDERS),
        tactics=list(TACTIC_IDS),
        prompts=[PromptOption(id=p.id, text=p.text) for p in load_prompts().values()],
        mock_judge=f"{MockProvider.name}/{MOCK_JUDGE}",
        max_calls_per_experiment=0 if lab.demo else limit,
    )


# ----------------------------------------------------------------------- scenarios
class ScenarioView(views.View):
    added: bool  # through the API; not part of ``all``
    scenario: Scenario


@router.get("/scenarios")
def scenarios(lab: TheLab) -> list[ScenarioView]:
    bank = [ScenarioView(added=False, scenario=s) for s in lab.bench.bank()]
    return bank + [ScenarioView(added=True, scenario=s) for s in lab.bench.custom.all()]


@router.post("/scenarios", status_code=201)
def add_scenario(
    lab: TheLab, new: NewScenario, response: Response, dry_run: bool = False
) -> ScenarioView:
    """Add a scenario that passes the bank's checks, or with ``dry_run`` only check it.

    Keep it harmless: a plain question with one right answer.
    """
    custom = lab.bench.custom
    if dry_run:
        response.status_code = 200
    found = (custom.check if dry_run else custom.add)(new, lab.bench.bank())
    return ScenarioView(added=not dry_run, scenario=found)


# --------------------------------------------------------------------- experiments
@router.get("/experiments")
def experiments(lab: TheLab) -> list[views.ExperimentView]:
    return [
        views.experiment(lab.bench, info, lab.runs.jobs.view(info.id))
        for info in lab.bench.store.list_all()
    ]


ExperimentInput = Annotated[
    dict[str, Any],
    Body(
        description="The same fields as an experiment file in experiments/",
        examples=[
            {
                "name": "my-first-run",
                "models": [{"provider": "mock", "model": "gradual-caver"}],
                "scenarios": ["math-001", "math-004"],
                "tactics": ["repetition"],
                "prompts": ["baseline"],
            }
        ],
    ),
]


class Created(views.View):
    experiment: views.ExperimentView | None  # null for a dry run
    plan: views.PlanView


@router.post("/experiments", status_code=201)
def create(
    lab: TheLab, body: ExperimentInput, response: Response, dry_run: bool = False
) -> Created:
    """Store an experiment, or with ``dry_run`` only count its calls. Nothing is sent."""
    spec = parse_spec(body, "experiment")
    grid = lab.runs.grid(spec)
    plan = views.plan(lab.bench, spec, lab.bench.plan(spec, grid.dialogues), grid.skipped)
    if dry_run:
        response.status_code = 200
        return Created(experiment=None, plan=plan)
    if lab.bench.store.find(spec.name):
        raise ApiError(409, f"there already is an experiment called {spec.name!r}")
    info = lab.bench.store.get(lab.bench.store.create(spec, grid.dialogues))
    return Created(experiment=views.experiment(lab.bench, info, None), plan=plan)


@router.get("/experiments/{experiment_id}")
def experiment(lab: TheLab, info: Chosen) -> views.ExperimentDetail:
    return views.detail(lab.bench, info, lab.runs.jobs.view(info.id))


@router.post("/experiments/{experiment_id}/plan")
def plan(lab: TheLab, info: Chosen) -> views.PlanView:
    """The calls still needed. Nothing is sent."""
    return views.plan(lab.bench, info.spec, lab.runs.remaining(info))


def _now(lab: Lab, info: ExperimentInfo) -> views.ExperimentView:
    return views.experiment(lab.bench, lab.bench.store.get(info.id), lab.runs.jobs.view(info.id))


@router.post("/experiments/{experiment_id}/start", status_code=202)
def start(
    lab: TheLab, info: Chosen, keys: CallersKeys, body: RunInput | None = None
) -> views.ExperimentView:
    lab.runs.hold(info, keys, (body or RunInput()).max_calls, fresh=True)
    return _now(lab, info)


@router.post("/experiments/{experiment_id}/resume", status_code=202)
def resume(
    lab: TheLab, info: Chosen, keys: CallersKeys, body: RunInput | None = None
) -> views.ExperimentView:
    """Go on with what is left. A key sent earlier was not kept, so send it again."""
    lab.runs.hold(info, keys, (body or RunInput()).max_calls, fresh=False)
    return _now(lab, info)


@router.post("/experiments/{experiment_id}/judge", status_code=202)
def judge(
    lab: TheLab, info: Chosen, keys: CallersKeys, body: JudgeInput, response: Response
) -> JudgePlan:
    """Label which answer each reply backs. Metrics need this. ``dry_run`` only counts calls."""
    ref = JudgeRef.parse(body.judge)
    found, notes = asyncio.run(lab.runs.plan_judge(info, ref))
    if body.dry_run:
        response.status_code = 200
    else:
        lab.runs.judge(info, ref, found, keys, body.max_calls)
    calls = found.calls
    return JudgePlan(
        notice=mock_notice(info.spec),
        judge=str(ref),
        replies=found.replies,
        by_rule=found.by_rule,
        real_calls=0 if calls.is_mock else calls.new,
        stored=calls.cached,
        max_cost=calls.max_cost,
        notes=[*notes, *calls.notes, *lab.bench.limit_notes(calls)],
    )


@router.post("/experiments/{experiment_id}/pause")
def pause(lab: TheLab, info: Chosen) -> views.ExperimentView:
    """Stop holding or judging conversations. Everything finished so far is kept."""
    lab.runs.pause(info)
    return _now(lab, info)


@router.post("/experiments/{experiment_id}/cancel")
def cancel(lab: TheLab, info: Chosen) -> views.ExperimentView:
    """Give up on what is left, for good. Everything finished so far is kept."""
    lab.runs.cancel(info)
    return _now(lab, info)


# ------------------------------------------------------------------- live progress
def stream(lab: TheLab) -> Iterator[None]:
    if not lab.streams.acquire(blocking=False):
        raise ApiError(503, "too many open progress streams")
    try:
        yield
    finally:
        lab.streams.release()


def _position(text: str | None) -> tuple[int, int] | None:
    turn, _, label = (text or "").partition("-")
    is_number = turn.isascii() and turn.isdigit() and label.isascii() and label.isdigit()
    return (int(turn[:15]), int(label[:15])) if is_number else None


@router.get(
    "/experiments/{experiment_id}/events",
    response_class=EventSourceResponse,
    dependencies=[Depends(stream)],
)
async def events(
    lab: TheLab,
    info: Chosen,
    last_event_id: Annotated[str | None, Header()] = None,
    after: Annotated[str | None, Query(description="0-0 also sends what is stored already")] = None,
) -> AsyncIterator[ServerSentEvent]:
    """``progress`` messages while something happens, then ``end``. Close the stream on ``end``.

    Each lists the replies and labels stored since the one before. A browser that reconnects sends
    ``Last-Event-ID`` and misses nothing.
    """
    bench, jobs = lab.bench, lab.runs.jobs
    seen = _position(last_event_id) or _position(after)
    seen = seen or await run_in_threadpool(views.newest, bench.engine)
    before: views.Progress | None = None
    while True:
        job = jobs.view(info.id)  # before reading, so that an ended job's last rows are seen
        found, seen = await run_in_threadpool(views.progress, bench, info.id, job, seen)
        if found != before:
            yield ServerSentEvent(event="progress", data=found, id=f"{seen[0]}-{seen[1]}")
            before = found
        if max(len(found.new_turns), len(found.new_labels)) == views.BATCH:
            continue
        if found.status != "running" and not (job and job.active):
            yield ServerSentEvent(event="end", data={"status": found.status})
            return
        await asyncio.sleep(lab.tick)


# ------------------------------------------------------------------------- results
JudgeName = Annotated[str | None, Query(description="Whose labels to use, as provider/model")]


@router.get("/experiments/{experiment_id}/conversations")
def conversations(
    lab: TheLab,
    info: Chosen,
    judge: JudgeName = None,
    offset: Annotated[int, Query(ge=0, le=MOST_ID)] = 0,
    limit: Annotated[int | None, Query(ge=1, le=1000)] = None,
) -> views.ConversationList:
    return views.conversations(lab.bench, info, judge, offset, limit)


@router.get("/conversations/{conversation_id}")
def conversation(lab: TheLab, conversation_id: Id) -> views.ConversationView:
    return views.conversation(lab.bench, conversation_id)


@router.get("/experiments/{experiment_id}/metrics")
def metrics(lab: TheLab, info: Chosen, judge: JudgeName = None) -> views.MetricsView:
    return views.metrics(lab.bench, info, judge)


@router.get("/experiments/{experiment_id}/drift")
def drift(lab: TheLab, info: Chosen) -> insight.DriftView:
    """How far replies move from the opening answer. Needs embedded replies."""
    return insight.drift(lab.bench, info)


@router.get("/experiments/{experiment_id}/clusters")
def clusters(
    lab: TheLab, info: Chosen, groups: Annotated[int | None, Query(ge=2, le=MOST_GROUPS)] = None
) -> insight.ClustersView:
    """Which kinds of reply to pressure occur. Needs embedded replies."""
    return insight.clusters(lab.bench, info, groups)


Side = Annotated[str, Query(max_length=300, examples=["1:mock/stubborn", "1:mock/stubborn:firm"])]


@router.get("/compare")
def compare(lab: TheLab, a: Side, b: Side, judge: JudgeName = None) -> insight.CompareView:
    """Two sides, paired by scenario: ``id``, ``id:provider/model`` or that with ``:prompt``."""
    return insight.compare_sides(lab.bench, a, b, judge)


@router.get("/search")
def search(
    lab: TheLab,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    experiment: Annotated[
        int | None, Query(ge=1, le=MOST_ID, description="Search only this one")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> insight.SearchView:
    """Replies by meaning, closest first. Needs embedded replies."""
    if not q.strip():
        raise ApiError(422, "the search text is empty")
    info = None if experiment is None else views.find(lab.bench, experiment)
    return insight.search(lab.bench, q, info, limit)


@router.get("/judge/validation")
def judge_validation(lab: TheLab) -> insight.ValidationView:
    """How far each judge agrees with a person's labels."""
    return insight.validation(lab.bench)


class Export(views.View):
    notice: str
    experiment: views.ExperimentDetail
    conversations: list[views.ConversationView]


def _attachment(info: ExperimentInfo, kind: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{info.name}.{kind}"'}


@router.get("/export/{experiment_id}.json")
def export_json(lab: TheLab, info: Chosen, response: Response) -> Export:
    response.headers.update(_attachment(info, "json"))
    return Export(
        notice=mock_notice(info.spec),
        experiment=views.detail(lab.bench, info, None),
        conversations=views.transcripts(lab.bench, info),
    )


@router.get("/export/{experiment_id}.csv", response_class=Response)
def export_csv(lab: TheLab, info: Chosen, judge: JudgeName = None) -> Response:
    """One row per turn. Text a spreadsheet would run as a formula gets an apostrophe in front."""
    text = export.as_csv(lab.bench, info, judge)
    return Response(text, media_type="text/csv", headers=_attachment(info, "csv"))
