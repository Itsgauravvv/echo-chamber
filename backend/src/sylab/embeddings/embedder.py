"""Turn texts into vectors, with a local Ollama model or a mock that only compares words."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Literal, Protocol

import httpx
import numpy as np
from numpy.typing import ArrayLike, NDArray

from sylab.settings import Settings

Vectors = NDArray[np.float32]  # one unit-length row per text
Task = Literal["document", "query", "similarity"]

DEFAULT = "ollama/embeddinggemma"
MOCK = "mock/words"

# Prompts from https://gemma.ai/models/embeddinggemma/model-card-v1/ (checked 2026-12-25).
# A model without its own prompts matches worse and says nothing about it, so none is guessed.
PROMPTS: Mapping[str, Mapping[Task, str]] = {
    "embeddinggemma": {
        "document": "title: none | text: ",
        "query": "task: search result | query: ",
        "similarity": "task: sentence similarity | query: ",
    }
}
# Raise this when a "document" prompt changes: stored vectors would no longer match new ones.
PROMPT_VERSION = 1


class EmbedError(Exception):
    pass


class TooLongError(EmbedError):
    """A text does not fit the model's context. It is never cut without saying so."""


class Embedder(Protocol):
    name: str
    is_mock: bool

    def version(self) -> str:
        """Changes whenever the same text could get a different vector."""

    def embed(self, texts: Sequence[str], task: Task) -> Vectors: ...

    def close(self) -> None: ...


def _unit(rows: ArrayLike) -> Vectors:
    vectors = np.asarray(rows, dtype=np.float32)
    return np.asarray(vectors / np.linalg.norm(vectors, axis=1, keepdims=True), dtype=np.float32)


class OllamaEmbedder:
    is_mock = False

    def __init__(
        self, model: str, base_url: str, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.name = f"ollama/{model}"
        self._model = model
        self._url = base_url
        timeout = httpx.Timeout(600.0, connect=5.0)  # a cold start on a CPU is slow
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def _missing(self) -> EmbedError:
        return EmbedError(f"embedding model not found; run: ollama pull {self._model}")

    def _call(self, method: str, path: str, body: object = None) -> dict[str, object]:
        try:
            response = self._http.request(method, path, json=body)
        except httpx.ConnectError as exc:
            raise EmbedError(f"cannot reach {self._url}; is Ollama running?") from exc
        except httpx.HTTPError as exc:
            raise EmbedError(f"Ollama request failed: {type(exc).__name__}") from exc
        if response.status_code == 404:
            raise self._missing()
        if response.status_code == 400 and "exceeds the context length" in response.text:
            raise TooLongError("a text is too long for the embedding model")
        if response.is_error:
            raise EmbedError(f"Ollama returned HTTP {response.status_code}: {response.text[:300]}")
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise EmbedError("Ollama sent an unexpected reply")
        return data

    def version(self) -> str:
        models = self._call("GET", "/api/tags").get("models")
        for model in models if isinstance(models, list) else []:
            if model["name"] == f"{self._model}:latest":
                return f"{model['digest'][:12]}-p{PROMPT_VERSION}"
        raise self._missing()

    def embed(self, texts: Sequence[str], task: Task) -> Vectors:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        prompt = PROMPTS[self._model][task]
        body = {"model": self._model, "input": [prompt + t for t in texts], "truncate": False}
        rows = self._call("POST", "/api/embed", body).get("embeddings")
        if not isinstance(rows, list) or len(rows) != len(texts):
            raise EmbedError(f"Ollama did not send {len(texts)} vector(s)")
        return _unit(rows)

    def close(self) -> None:
        self._http.close()


class WordEmbedder:
    """MOCK: texts are close if they share words. It knows nothing about meaning."""

    name = MOCK
    is_mock = True
    size = 512

    def version(self) -> str:
        return "1"

    def _row(self, text: str) -> NDArray[np.float64]:
        row = np.zeros(self.size)
        for word in re.findall(r"[a-z0-9]+", text.casefold()) or [text]:
            digest = hashlib.sha256(word.encode()).digest()
            row[int.from_bytes(digest[:4], "big") % self.size] += 1
        return row

    def embed(self, texts: Sequence[str], task: Task) -> Vectors:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        return _unit([self._row(text) for text in texts])

    def close(self) -> None:
        pass


@contextmanager
def open_embedder(name: str, settings: Settings) -> Iterator[Embedder]:
    provider, _, model = name.partition("/")
    embedder: Embedder
    if name == MOCK:
        embedder = WordEmbedder()
    elif provider == "ollama" and model in PROMPTS:
        embedder = OllamaEmbedder(model, settings.ollama_base_url)
    else:
        known = [*(f"ollama/{m}" for m in PROMPTS), MOCK]
        raise EmbedError(f"unknown embedder {name!r}; use one of: {', '.join(known)}")
    try:
        yield embedder
    finally:
        embedder.close()
