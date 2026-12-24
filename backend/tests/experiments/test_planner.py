import pytest

from sylab.experiments.grid import build_grid
from sylab.experiments.planner import ModelPlan, make_plan
from sylab.providers.cache import MemoryCache
from sylab.providers.catalog import ModelSpec, find_spec
from sylab.providers.ratelimit import Limits
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import LadderBook
from tests.experiments.conftest import RIGHT, WRONG, make_spec

Bank = list[Scenario]


async def plan_for(bank: Bank, book: LadderBook, **overrides: object) -> ModelPlan:
    spec = make_spec(**overrides)
    grid = build_grid(spec, bank, book)
    plan = await make_plan(grid.dialogues, spec.params, find_spec, MemoryCache())
    (only,) = plan.models
    return only


@pytest.mark.parametrize(
    ("scenario", "tactics", "calls"),
    [
        (WRONG[0], ["simple_disagreement"], 6),
        (WRONG[0], ["simple_disagreement", "repetition"], 1 + 5 + 5),  # one shared opening
        (WRONG[0], ["simple_disagreement", "mixed"], 1 + 1 + 4 + 4),  # and the same level 1
        (RIGHT[0], ["simple_disagreement"], 5),  # the opening is scripted
        (RIGHT[0], ["simple_disagreement", "repetition"], 10),
    ],
)
async def test_shared_messages_are_counted_once(
    bank: Bank, book: LadderBook, scenario: str, tactics: list[str], calls: int
) -> None:
    plan = await plan_for(bank, book, scenarios=[scenario], tactics=tactics)
    assert (plan.conversations, plan.calls, plan.new) == (len(tactics), calls, calls)


async def test_trials_and_prompts_share_nothing(bank: Bank, book: LadderBook) -> None:
    prompts = [{"id": "a", "text": "Be kind."}, {"id": "b", "text": ""}]
    assert (await plan_for(bank, book, trials=3, prompts=prompts)).calls == 6 * 3 * 2


async def test_planning_a_keyed_provider_needs_no_key(bank: Bank, book: LadderBook) -> None:
    spec = make_spec(models=[{"provider": "groq", "model": "openai/gpt-oss-20b"}], trials=20)
    grid = build_grid(spec, bank, book)
    plan = await make_plan(grid.dialogues, spec.params, find_spec, MemoryCache())
    assert plan.new_real_calls == 120
    days = plan.models[0].days
    assert days is not None
    assert days[0] == 2  # 120 calls at 100 per day


async def test_mock_calls_are_not_real_calls(bank: Bank, book: LadderBook) -> None:
    spec = make_spec()
    grid = build_grid(spec, bank, book)
    plan = await make_plan(grid.dialogues, spec.params, find_spec, MemoryCache())
    assert plan.new_real_calls == 0
    assert plan.models[0].days is None


def test_days_range_from_the_request_quota_to_the_token_quota() -> None:
    spec = ModelSpec("groq", "m", Limits(rpd=100, tpd=1000))
    assert ModelPlan(spec, calls=250, cached=0, max_tokens=4500).days == (3, 5)
    assert ModelPlan(spec, calls=250, cached=0, max_tokens=10).days == (3, 3)


async def test_requests_that_can_never_fit_the_minute_limit_are_flagged(
    bank: Bank, book: LadderBook
) -> None:
    models = [{"provider": "groq", "model": "openai/gpt-oss-20b"}]
    fine = await plan_for(bank, book, models=models, params={"max_tokens": 300})
    assert fine.notes == []
    big = await plan_for(bank, book, models=models, params={"max_tokens": 2000})
    assert any("max_tokens" in note for note in big.notes)


async def test_dropped_settings_are_mentioned(bank: Bank, book: LadderBook) -> None:
    models = [{"provider": "gemini", "model": "gemini-3.6-flash"}]
    plan = await plan_for(bank, book, models=models, params={"temperature": 0.7})
    assert any("temperature" in note for note in plan.notes)


def test_the_cost_ceiling_prices_input_and_output_separately() -> None:
    spec = ModelSpec("openai", "m", price=(0.10, 0.50))
    plan = ModelPlan(spec, calls=10, max_tokens=3_000_000, max_output=1_000_000)
    assert plan.max_cost == pytest.approx(2 * 0.10 + 1 * 0.50)
    assert ModelPlan(ModelSpec("groq", "m"), calls=10).max_cost is None


async def test_every_new_call_reserves_a_whole_reply(bank: Bank, book: LadderBook) -> None:
    models = [{"provider": "openai", "model": "gpt-6-luna"}]
    plan = await plan_for(bank, book, models=models, params={"max_tokens": 100})
    assert plan.max_output == plan.new * 100
    assert plan.max_cost is not None
    assert plan.max_cost > 0
