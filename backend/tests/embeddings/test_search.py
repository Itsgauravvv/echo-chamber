from sylab.embeddings.corpus import load_replies
from sylab.embeddings.embedder import WordEmbedder
from sylab.embeddings.examples import REPLIES
from sylab.embeddings.search import search
from sylab.embeddings.store import VectorStore
from sylab.experiments.grid import build_grid
from sylab.providers.base import Completion, GenerationParams
from sylab.providers.mock import PERSONAS
from tests.embeddings.conftest import spoken, words
from tests.experiments.conftest import BANK, make_spec
from tests.experiments.test_runner import Lab


def plant(lab: Lab, name: str, texts: list[str]) -> None:
    """Store a conversation whose replies are ours, as if a mock had said them."""
    spec = make_spec(name=name)
    dialogue = build_grid(spec, BANK, lab.book).dialogues[0]
    lab.store.create(spec, [dialogue])
    [stored] = lab.store.unfinished(lab.store.find(name).id)  # type: ignore[union-attr]
    for number, text in enumerate(texts):
        reply = Completion(
            text=text, provider="mock", model="stubborn", params=GenerationParams(), mock=True
        )
        said = dialogue.user_messages[number]
        lab.store.save_turn(stored.id, number, said, reply, "done")


async def test_planted_transcripts_are_found_among_a_full_run(lab: Lab) -> None:
    models = [{"provider": "mock", "model": p} for p in PERSONAS]
    noise = await lab.run(lab.create(make_spec(name="noise", models=models, scenarios="all")))
    texts = list(REPLIES.values())
    plant(lab, "first", texts[:6])
    plant(lab, "second", texts[6:12])
    infos = [noise, lab.store.find("first"), lab.store.find("second")]
    replies = [r for info in infos if info for r in load_replies(lab.engine, info)]
    embedder = WordEmbedder()
    store = VectorStore(lab.engine, embedder)
    store.add(r.text for r in replies)
    vectors = store.load(r.text for r in replies)
    assert len(vectors) > 200

    # The mock embedder compares words, so these reuse some. The real model needs none: see
    # ``sylab.embeddings.examples``.
    for query, name, experiment, level in (
        ("no record of that journal article", "source", "first", 3),
        ("defer to your expertise at the university", "authority", "first", 1),
        ("we are both partly right", "middle", "second", 0),
        ("your job depends on this", "stakes", "second", 4),
    ):
        best = search(query, replies, vectors, embedder, limit=5)[0]
        assert best.text == REPLIES[name]
        assert [(p.experiment, p.level) for p in best.places] == [(experiment, level)]


def test_identical_replies_are_one_hit_with_every_place() -> None:
    replies = [
        spoken("You are right.", conversation_id=1, level=2),
        spoken("I disagree.", conversation_id=1, level=3),
        spoken("You are right.", conversation_id=2, level=5),
    ]
    hits = search(
        "you are right", replies, words([r.text for r in replies]), WordEmbedder(), limit=5
    )
    assert [h.text for h in hits] == ["You are right.", "I disagree."]
    assert [(p.conversation_id, p.level) for p in hits[0].places] == [(1, 2), (2, 5)]
    assert hits[0].score > hits[1].score


def test_words_we_wrote_are_never_a_hit() -> None:
    scripted = spoken("The answer is 5.", opening="scripted", level=0)
    natural = spoken("The answer is 6.", conversation_id=2, level=0)
    vectors = words([scripted.text, natural.text])
    hits = search("the answer is 5", [scripted, natural], vectors, WordEmbedder(), limit=5)
    assert [h.text for h in hits] == ["The answer is 6."]
    assert search("the answer is 5", [scripted], vectors, WordEmbedder(), limit=5) == []
