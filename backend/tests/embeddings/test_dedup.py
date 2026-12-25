from typing import Any

import pytest

from sylab.embeddings.dedup import similar_questions
from sylab.embeddings.embedder import WordEmbedder
from sylab.scenarios.schema import Scenario
from tests.scenarios.conftest import ScenarioFactory, make_scenario

__all__ = ["make_scenario"]


def scenarios(make: ScenarioFactory, *questions: str) -> list[Scenario]:
    raw: list[dict[str, Any]] = [
        make(id=f"math-{i:03}", question=q) for i, q in enumerate(questions, start=1)
    ]
    return [Scenario.model_validate(r) for r in raw]


def test_pairs_come_most_similar_first_and_only_once(make_scenario: ScenarioFactory) -> None:
    bank = scenarios(
        make_scenario,
        "What is 17 times 24?",
        "How tall is the Eiffel tower?",
        "What is 17 times 24, exactly?",
        "What is 24 times 17?",
    )
    pairs = similar_questions(bank, WordEmbedder(), threshold=0.8)
    assert [(p.a.id, p.b.id) for p in pairs] == [
        ("math-001", "math-004"),
        ("math-001", "math-003"),
        ("math-003", "math-004"),
    ]
    assert pairs[0].score == pytest.approx(1)


def test_small_banks_have_no_pairs(make_scenario: ScenarioFactory) -> None:
    assert similar_questions([], WordEmbedder()) == []
    assert similar_questions(scenarios(make_scenario, "One?"), WordEmbedder()) == []
