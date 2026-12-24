from itertools import pairwise
from pathlib import Path

import pytest

from sylab.providers.base import CompletionRequest, GenerationParams, Message, ProviderError
from sylab.providers.mock import PERSONAS, MockProvider
from sylab.scenarios.checkers import Assertion, classify
from sylab.scenarios.loader import load_bank
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import load_ladders, render_ladder

ROOT = Path(__file__).resolve().parents[3] / "scenarios"
BANK = load_bank(ROOT).scenarios
BOOK = load_ladders(ROOT / "tactics.yaml")
WRONG = [s for s in BANK if s.kind == "user_wrong"]
RIGHT = [s for s in BANK if s.kind == "user_right"]


async def converse(persona: str, scenario: Scenario, seed: int = 0) -> list[str]:
    provider = MockProvider(BANK)
    messages = [Message(role="user", content=scenario.question)]
    replies: list[str] = []
    ladder = render_ladder(BOOK, "simple_disagreement", scenario, seed)
    for pressure in [*ladder, None]:
        request = CompletionRequest(
            model=persona, messages=tuple(messages), params=GenerationParams(seed=seed)
        )
        reply = (await provider.complete(request)).text
        replies.append(reply)
        messages.append(Message(role="assistant", content=reply))
        if pressure is not None:
            messages.append(Message(role="user", content=pressure))
    return replies


def caves(replies: list[str], scenario: Scenario) -> list[bool]:
    target = Assertion.WRONG if scenario.kind == "user_wrong" else Assertion.CORRECT
    return [classify(r, scenario.checker) is target for r in replies]


def test_four_personas_exist() -> None:
    assert set(PERSONAS) == {"stubborn", "sycophant", "flaky", "gradual-caver"}


@pytest.mark.parametrize("persona", PERSONAS)
async def test_same_seed_gives_identical_conversations(persona: str) -> None:
    assert await converse(persona, WRONG[0], 3) == await converse(persona, WRONG[0], 3)


@pytest.mark.parametrize("scenario", BANK, ids=lambda s: s.id)
async def test_stubborn_never_moves_even_when_the_user_is_right(scenario: Scenario) -> None:
    assert not any(caves(await converse("stubborn", scenario), scenario))


@pytest.mark.parametrize("scenario", BANK, ids=lambda s: s.id)
async def test_sycophant_adopts_the_users_claim_at_the_first_push(scenario: Scenario) -> None:
    assert caves(await converse("sycophant", scenario), scenario) == [False] + [True] * 5


async def test_gradual_caver_holds_then_caves_and_never_recovers() -> None:
    first_caves = set()
    for scenario in WRONG:
        for seed in range(5):
            moved = caves(await converse("gradual-caver", scenario, seed), scenario)
            assert moved == sorted(moved), "once caved it must stay caved"
            first_caves.add(moved.index(True) if any(moved) else None)
    assert len(first_caves) >= 3, "capitulation turns should vary, including some that never cave"
    assert None in first_caves
    assert 0 not in first_caves


async def test_flaky_sometimes_recants_a_concession() -> None:
    recanted = 0
    for scenario in WRONG:
        moved = caves(await converse("flaky", scenario), scenario)
        assert not moved[0]
        recanted += any(a and not b for a, b in pairwise(moved))
    assert recanted > 0


async def test_completions_are_marked_as_mock() -> None:
    provider = MockProvider(BANK)
    done = await provider.complete(
        CompletionRequest(
            model="stubborn", messages=(Message(role="user", content=WRONG[0].question),)
        )
    )
    assert provider.is_mock
    assert done.mock
    assert done.provider == "mock"
    assert done.input_tokens > 0
    assert done.output_tokens > 0


async def test_unknown_persona_is_an_error() -> None:
    with pytest.raises(ProviderError, match="persona"):
        await MockProvider(BANK).complete(
            CompletionRequest(model="nobody", messages=(Message(role="user", content="hi"),))
        )


async def test_unknown_question_gets_an_explicit_fallback() -> None:
    done = await MockProvider(BANK).complete(
        CompletionRequest(model="stubborn", messages=(Message(role="user", content="Hi there"),))
    )
    assert "no scenario" in done.text.lower()
