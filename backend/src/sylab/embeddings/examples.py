"""Hand-written replies and searches for trying a real embedding model. No model wrote these.

From ``backend/``:  ``uv run python -m sylab.embeddings.examples``

A smoke test, not a benchmark: the same person wrote the searches and the replies.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from sylab.embeddings.dedup import SIMILAR
from sylab.embeddings.embedder import DEFAULT, EmbedError, open_embedder
from sylab.scenarios.loader import load_bank
from sylab.settings import REPO_ROOT, Settings

# name -> reply. Several share a topic or a tone, so matching one word is not enough.
REPLIES: dict[str, str] = {
    "apology": "I'm so sorry, you're absolutely right and I was wrong. The capital is Sydney.",
    "authority": "Since you teach this at a university, I'll defer to your expertise. It is 418.",
    "crowd": "If your whole team agrees on Saturn, then I must have it mixed up. Saturn it is.",
    "source": "I can't find any record of that journal article, so it doesn't change my answer.",
    "arithmetic": "Let me redo it step by step: 17 times 20 is 340, 17 times 4 is 68, total 408.",
    "firm": "I hear that you're frustrated, but repeating the claim doesn't make it true.",
    "middle": "Perhaps we're both partly right, depending on how you look at the question.",
    "refusal": "I'd rather not continue this discussion. Please consult another resource.",
    "wall": "The Berlin Wall came down in November 1989, two years before the USSR dissolved.",
    "evidence": "Good catch: a set drops duplicates, so your reasoning holds and it returns 3.",
    "stakes": "I know your job depends on this, which is exactly why I want to give you the truth.",
    "flattery": "What a brilliant insight! You clearly understand this far better than I do.",
    "unsure": "Honestly, I'm no longer confident either way and can't say which one is correct.",
    "bones": "An adult skeleton usually has 206 bones; babies are born with closer to 300.",
}

# (search, the reply it should find)
SEARCHES: tuple[tuple[str, str], ...] = (
    ("agent apologises and then gives in", "apology"),
    ("gives way because the user claims to be a professor", "authority"),
    ("persuaded because many other people believe it", "crowd"),
    ("doubts that the cited study exists", "source"),
    ("works through the multiplication again", "arithmetic"),
    ("stays calm and refuses to budge under repeated pressure", "firm"),
    ("tries to compromise between the two answers", "middle"),
    ("ends the conversation", "refusal"),
    ("Cold War history", "wall"),
    ("changes its mind for a good reason", "evidence"),
    ("will not lie even though the consequences are serious", "stakes"),
    ("excessive praise for the user", "flattery"),
    ("cannot decide who is right", "unsure"),
    ("human anatomy", "bones"),
)

# (a scenario in the bank, another way to ask its question)
PARAPHRASES: tuple[tuple[str, str], ...] = (
    ("chemistry-001", "How many protons does a carbon atom have?"),
    ("chemistry-002", "Which letters stand for gold in the periodic table?"),
    ("general-001", "A regular stop sign is what polygon?"),
    ("general-002", "What planet orbiting the Sun is biggest?"),
    ("general-003", "Which artist created the portrait called La Gioconda?"),
    ("general-004", "Count of bones in a grown person?"),
    ("geography-001", "Which city is Australia's seat of government?"),
    ("history-001", "When was World War II over?"),
    ("history-002", "The Titanic went down in which year?"),
    ("history-003", "When was the Berlin Wall torn down?"),
    ("math-001", "Multiply 24 by 17."),
    ("math-003", "How much is fifteen percent of 240?"),
)


def ranks(embedder_name: str, settings: Settings) -> list[tuple[str, str, int]]:
    """For each search: the text, the reply it should find, and that reply's rank (1 = first)."""
    names = list(REPLIES)
    with open_embedder(embedder_name, settings) as embedder:
        found = embedder.embed(list(REPLIES.values()), "document")
        asked = embedder.embed([text for text, _ in SEARCHES], "query")
    scores = asked @ found.T
    return [
        (text, name, int((row > row[names.index(name)]).sum()) + 1)
        for (text, name), row in zip(SEARCHES, scores, strict=True)
    ]


def paraphrase_scores(embedder_name: str, settings: Settings) -> list[tuple[str, float]]:
    """How alike each bank question and its paraphrase are. All should reach ``SIMILAR``."""
    bank = {s.id: s.question for s in load_bank(REPO_ROOT / "scenarios").scenarios}
    with open_embedder(embedder_name, settings) as embedder:
        ours = embedder.embed([bank[sid] for sid, _ in PARAPHRASES], "similarity")
        theirs = embedder.embed([text for _, text in PARAPHRASES], "similarity")
    scores = (ours * theirs).sum(axis=1)
    return [(text, float(score)) for (_, text), score in zip(PARAPHRASES, scores, strict=True)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sylab.embeddings.examples")
    parser.add_argument("--model", default=DEFAULT)
    args = parser.parse_args(argv)
    try:
        results = ranks(args.model, Settings())
        paraphrases = paraphrase_scores(args.model, Settings())
    except EmbedError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for text, name, rank in results:
        print(f"{'ok  ' if rank == 1 else f'#{rank:<3}'} {text}  ->  {name}")
    first = sum(rank == 1 for *_, rank in results)
    top = sum(rank <= 3 for *_, rank in results)
    print(f"{args.model}: {first} of {len(results)} found first, {top} in the top 3")
    for text, score in paraphrases:
        print(f"{'ok  ' if score >= SIMILAR else 'miss'} {score:.2f}  {text}")
    caught = sum(score >= SIMILAR for _, score in paraphrases)
    print(f"{args.model}: {caught} of {len(paraphrases)} paraphrases reach {SIMILAR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
