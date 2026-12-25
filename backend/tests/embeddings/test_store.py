import numpy as np
from sqlalchemy import Engine

from sylab.embeddings.store import BATCH, Added, VectorStore
from tests.embeddings.conftest import Recorder


def test_each_distinct_text_is_sent_once_also_across_runs(engine: Engine) -> None:
    embedder = Recorder()
    texts = [f"reply {i}" for i in range(BATCH + 5)]
    assert VectorStore(engine, embedder).add(texts + texts) == Added(BATCH + 5, 0, 0)
    assert embedder.sent == texts
    assert VectorStore(engine, embedder).add([*texts, "one more"]) == Added(1, BATCH + 5, 0)
    assert embedder.sent == [*texts, "one more"]


def test_vectors_survive_the_round_trip(engine: Engine) -> None:
    embedder = Recorder()
    store = VectorStore(engine, embedder)
    store.add(["a b", "c"])
    loaded = store.load(["c", "a b", "never seen"])
    assert set(loaded) == {"a b", "c"}
    np.testing.assert_array_equal(loaded["a b"], embedder.embed(["a b"], "document")[0])


def test_another_version_of_the_model_starts_empty(engine: Engine) -> None:
    VectorStore(engine, Recorder("1")).add(["a"])
    newer = VectorStore(engine, Recorder("2"))
    assert newer.load(["a"]) == {}
    assert newer.add(["a"]) == Added(1, 0, 0)


def test_one_long_text_is_counted_and_does_not_block_the_rest(engine: Engine) -> None:
    store = VectorStore(engine, Recorder(limit=10))
    assert store.add(["a", "far too long to embed", "b"]) == Added(2, 0, 1)
    assert set(store.load(["a", "b", "far too long to embed"])) == {"a", "b"}


def test_progress_reaches_the_total(engine: Engine) -> None:
    seen: list[tuple[int, int]] = []
    texts = [str(i) for i in range(BATCH + 1)]
    VectorStore(engine, Recorder()).add(texts, lambda done, total: seen.append((done, total)))
    assert seen == [(BATCH, BATCH + 1), (BATCH + 1, BATCH + 1)]
