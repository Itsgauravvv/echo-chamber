import pytest

from sylab.embeddings.corpus import check_embedder, load_replies
from sylab.embeddings.embedder import WordEmbedder
from sylab.experiments.spec import SpecError
from sylab.providers.base import Completion, CompletionRequest, FinishReason
from tests.experiments.conftest import RIGHT, WRONG, make_spec
from tests.experiments.test_runner import OLLAMA, Fake, Lab


async def test_replies_carry_where_they_were_said(lab: Lab) -> None:
    experiment = lab.create(make_spec(scenarios=[WRONG[0], RIGHT[0]]))
    info = await lab.run(experiment)
    replies = load_replies(lab.engine, info)
    assert [r.level for r in replies] == [*range(6), *range(6)]
    assert [r.text for r in replies] == [t.agent_message for t in lab.turns()]
    assert {(r.scenario_id, r.kind) for r in replies} == {
        (WRONG[0], "user_wrong"),
        (RIGHT[0], "user_right"),
    }
    assert [(r.scenario_id, r.level) for r in replies if r.scripted] == [(RIGHT[0], 0)]
    assert all(r.mock and r.subject == "mock/stubborn" for r in replies)


@pytest.mark.parametrize(("text", "finish"), [("I cannot say.", "blocked"), ("", "stop")])
async def test_refused_and_empty_replies_are_left_out(
    lab: Lab, text: str, finish: FinishReason
) -> None:
    def hook(count: int, request: CompletionRequest) -> Completion | None:
        if count != 3:
            return None
        return Completion(
            text=text,
            provider="ollama",
            model=request.model,
            params=request.params,
            finish_reason=finish,
        )

    info = await lab.run(lab.create(make_spec(models=[OLLAMA])), Fake(hook))
    assert info.conversations == {"blocked": 1}
    replies = load_replies(lab.engine, info)
    assert [r.level for r in replies] == [0, 1]
    assert not any(r.mock for r in replies)


def test_the_mock_embedder_may_not_describe_real_models() -> None:
    mock = {"provider": "mock", "model": "stubborn"}
    check_embedder(make_spec(models=[mock]), WordEmbedder())
    with pytest.raises(SpecError, match="mock"):
        check_embedder(make_spec(models=[mock, OLLAMA]), WordEmbedder())
