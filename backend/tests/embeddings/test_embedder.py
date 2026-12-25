import json
from collections.abc import Callable

import httpx
import numpy as np
import pytest

from sylab.embeddings.embedder import (
    EmbedError,
    OllamaEmbedder,
    TooLongError,
    WordEmbedder,
    open_embedder,
)
from sylab.settings import Settings

Handler = Callable[[httpx.Request], httpx.Response]
TAGS = {"models": [{"name": "embeddinggemma:latest", "digest": "85462619ee72aabbccdd"}]}


def ollama(handler: Handler) -> OllamaEmbedder:
    return OllamaEmbedder(
        "embeddinggemma", "http://localhost:11434", transport=httpx.MockTransport(handler)
    )


@pytest.mark.parametrize(
    ("task", "sent"),
    [
        ("document", "title: none | text: hello"),
        ("query", "task: search result | query: hello"),
        ("similarity", "task: sentence similarity | query: hello"),
    ],
)
def test_the_documented_prompt_is_sent_and_nothing_is_cut(task: str, sent: str) -> None:
    bodies = []

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"embeddings": [[3.0, 4.0]]})

    embedder = ollama(reply)
    vectors = embedder.embed(["hello"], task)  # type: ignore[arg-type]
    embedder.close()
    assert bodies == [{"model": "embeddinggemma", "input": [sent], "truncate": False}]
    assert vectors.dtype == np.float32
    np.testing.assert_allclose(vectors, [[0.6, 0.8]])


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        (
            httpx.Response(400, json={"error": "the input length exceeds the context length"}),
            TooLongError,
            "too long",
        ),
        (
            httpx.Response(404, json={"error": "model 'embeddinggemma' not found"}),
            EmbedError,
            "ollama pull embeddinggemma",
        ),
        (httpx.Response(500, json={"error": "boom"}), EmbedError, "boom"),
        (httpx.Response(200, json={"embeddings": []}), EmbedError, "1 vector"),
        (httpx.Response(200, text="<html>"), EmbedError, "unexpected"),
    ],
)
def test_failures_say_what_to_do(
    response: httpx.Response, error: type[EmbedError], message: str
) -> None:
    embedder = ollama(lambda _: response)
    with pytest.raises(error, match=message):
        embedder.embed(["hello"], "document")
    embedder.close()


def test_ollama_not_running_is_explained() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    embedder = ollama(refuse)
    for call in (embedder.version, lambda: embedder.embed(["x"], "query")):
        with pytest.raises(EmbedError, match="is Ollama running"):
            call()
    embedder.close()


def test_the_version_follows_the_model_file() -> None:
    embedder = ollama(lambda _: httpx.Response(200, json=TAGS))
    assert "85462619ee72" in embedder.version()
    embedder.close()
    missing = ollama(lambda _: httpx.Response(200, json={"models": []}))
    with pytest.raises(EmbedError, match="ollama pull"):
        missing.version()
    missing.close()


def test_nothing_is_sent_for_no_texts() -> None:
    embedder = ollama(lambda _: pytest.fail("sent a request"))
    assert len(embedder.embed([], "document")) == 0
    embedder.close()


def test_the_mock_is_deterministic_and_compares_words() -> None:
    mock = WordEmbedder()
    a, b, c, blank = mock.embed(
        ["the sky is blue", "Blue is the sky!", "wombats dig", "?!"], "document"
    )
    np.testing.assert_allclose(np.linalg.norm([a, b, c, blank], axis=1), 1, rtol=1e-5)
    assert a @ b == pytest.approx(1)
    assert abs(a @ c) < 0.5
    np.testing.assert_array_equal(a, WordEmbedder().embed(["the sky is blue"], "query")[0])


@pytest.mark.parametrize("name", ["ollama/llama3.1", "mock/judge", "nonsense"])
def test_unknown_embedders_are_refused(name: str) -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    with pytest.raises(EmbedError, match="ollama/embeddinggemma"), open_embedder(name, settings):
        pass
