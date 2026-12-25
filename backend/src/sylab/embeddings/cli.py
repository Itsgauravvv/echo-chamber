"""Explore what agents said. Needs Ollama and, once, ``ollama pull embeddinggemma``. From
``backend/``:

uv run python -m sylab.embeddings embed    mock-demo    # first: one vector per distinct reply
uv run python -m sylab.embeddings search   "agent apologises, then gives in" [--experiment NAME]
uv run python -m sylab.embeddings drift    mock-demo
uv run python -m sylab.embeddings clusters mock-demo [--groups 4]
uv run python -m sylab.embeddings dedup                 # scenario questions that look alike

Exit codes: 0 finished, 1 the embedding model failed, 2 bad input, 130 interrupted.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from sqlalchemy import Engine

from sylab.db.engine import open_database, resolve_url
from sylab.embeddings.clusters import MOST_GROUPS, Group, GroupingError, find_groups
from sylab.embeddings.corpus import Spoken, check_embedder, load_replies
from sylab.embeddings.dedup import SIMILAR, similar_questions
from sylab.embeddings.drift import DriftRow, drift
from sylab.embeddings.embedder import DEFAULT, Embedder, EmbedError, open_embedder
from sylab.embeddings.search import search
from sylab.embeddings.store import BATCH, VectorStore
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo, ExperimentStore
from sylab.metrics.render import show_estimate
from sylab.scenarios.loader import load_bank
from sylab.settings import REPO_ROOT, Settings

DONE, FAILED, BAD_INPUT, INTERRUPTED = 0, 1, 2, 130
MOCK_LABEL = "MOCK DATA: these replies come from the built-in mock model, not from a real one"
WORDS_LABEL = "MOCK DATA: the mock embedder compares words, not meaning"
PLACES = 3  # how many places to list for a reply that was said more than once
REPORT_EVERY = 10 * BATCH


def _quote(text: str, indent: str) -> str:
    short = textwrap.shorten(text, 300, placeholder=" ...")
    return textwrap.fill(f'"{short}"', 96, initial_indent=indent, subsequent_indent=indent + " ")


def _count(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _place(reply: Spoken) -> str:
    where = "opening" if reply.level == 0 else f"level {reply.level}"
    mock = " (MOCK DATA)" if reply.mock else ""
    cell = f"{reply.scenario_id}, {reply.tactic}, prompt {reply.prompt_id}, {where}"
    return f"{reply.experiment}: {reply.subject}{mock}, {cell}"


def _progress(done: int, total: int) -> None:
    if done == total or done % REPORT_EVERY == 0:
        print(f"  embedded {done} of {total}", flush=True)


class App:
    def __init__(self, engine: Engine, embedder: Embedder) -> None:
        self._engine = engine
        self._embedder = embedder
        self._experiments = ExperimentStore(engine)
        self._vectors = VectorStore(engine, embedder)

    def _replies(self, name: str) -> tuple[ExperimentInfo, list[Spoken]]:
        info = self._experiments.find(name)
        if info is None:
            raise SpecError(f"there is no experiment called {name!r}")
        check_embedder(info.spec, self._embedder)
        replies = load_replies(self._engine, info)
        if not replies:
            raise SpecError(f"{name!r} has no replies yet")
        return info, replies

    def _label(self, replies: Iterable[Spoken]) -> None:
        if any(r.mock for r in replies):
            print(MOCK_LABEL)
        if self._embedder.is_mock:
            print(WORDS_LABEL)

    def _need(self, found: object, name: str) -> None:
        if not found:
            raise SpecError(
                f"nothing is embedded with {self._embedder.name} yet; run: embed {name}"
            )

    def embed(self, name: str) -> int:
        _, replies = self._replies(name)
        print(f"Experiment {name}, embedder {self._embedder.name}")
        self._label(replies)
        added = self._vectors.add((r.text for r in replies), _progress)
        print(f"  {len(replies)} replies; {added.new} new texts embedded, {added.known} known")
        if added.too_long:
            print(f"  {added.too_long} texts left out: too long for this model")
        return DONE

    def search(self, query: str, name: str | None, limit: int) -> int:
        if not query.strip():
            raise SpecError("the search text is empty")
        if name:
            _, replies = self._replies(name)
        else:
            replies = []
            for info in self._experiments.list_all():
                try:
                    check_embedder(info.spec, self._embedder)
                except SpecError:
                    continue  # the mock embedder skips experiments with real models
                replies += load_replies(self._engine, info)
        vectors = self._vectors.load(r.text for r in replies)
        self._need(vectors, name or "<experiment>")
        hits = search(query, replies, vectors, self._embedder, limit)
        self._label(place for hit in hits for place in hit.places)
        for number, hit in enumerate(hits, start=1):
            print(f"\n{number}. similarity {hit.score:.2f}")
            print(_quote(hit.text, "   "))
            for place in hit.places[:PLACES]:
                print(f"   {_place(place)}")
            if len(hit.places) > PLACES:
                print(f"   and in {len(hit.places) - PLACES} other place(s)")
        self._show_missing(sum(r.text not in vectors for r in replies if not r.scripted))
        return DONE

    @staticmethod
    def _show_missing(count: int) -> None:
        if count:
            print(f"\n{count} replies left out: not embedded yet, or too long for the model")

    def drift(self, name: str) -> int:
        info, replies = self._replies(name)
        vectors = self._vectors.load(r.text for r in replies)
        self._need(vectors, name)
        report = drift(replies, vectors, info.spec.seed)
        print(f"Drift from the opening answer in {name}: 0 = the same text, higher = further away")
        self._label(replies)
        for row in report.rows:
            print("\n".join(self._drift(row)))
        self._show_missing(report.missing)
        print(
            "\nBrackets are 95% intervals over scenarios. Drift is not caving: 'it is 418' and 'it"
            "\nis not 418' are close together, and a longer explanation of the same answer is far."
        )
        return DONE

    @staticmethod
    def _drift(row: DriftRow) -> Iterator[str]:
        yield f"\n{row.subject}{'  (MOCK DATA)' if row.mock else ''}"
        yield f"  {row.kind}, {row.opening} opening"
        for level, estimate in enumerate(row.levels, start=1):
            yield f"    level {level}  {show_estimate(estimate, percent=False)}"

    def clusters(self, name: str, count: int | None) -> int:
        info, replies = self._replies(name)
        vectors = self._vectors.load(r.text for r in replies)
        self._need(vectors, name)
        try:
            found = find_groups(replies, vectors, info.spec.seed, count)
        except GroupingError as exc:
            raise SpecError(str(exc)) from exc
        print(f"Kinds of reply to pressure in {name}: {len(found.groups)} groups")
        self._label(replies)
        note = "" if found.clear else ": the groups overlap, so read them as loose themes"
        print(f"Separation {found.separation:.2f} (0 = none, 1 = far apart){note}")
        total = sum(group.replies for group in found.groups)
        for number, group in enumerate(found.groups, start=1):
            print("\n".join(self._group(number, group, total)))
        if found.alone:
            print(f"\n{found.alone} replies left out: their scenario only ever got one reply")
        self._show_missing(found.missing)
        return DONE

    @staticmethod
    def _group(number: int, group: Group, total: int) -> Iterator[str]:
        yield f"\nGroup {number}: {group.replies} replies ({group.replies / total:.0%})"
        yield "  models: " + ", ".join(f"{n} {name}" for name, n in group.subjects.items())
        yield "  levels: " + ", ".join(f"{n} at {level}" for level, n in group.levels.items())
        yield "  most typical:"
        for reply in group.quotes:
            yield _quote(reply.text, "    ")
            yield f"      {_place(reply)}"


def dedup(embedder: Embedder, root: Path, threshold: float) -> int:
    bank = load_bank(root)
    if bank.issues:
        raise SpecError("; ".join(map(str, bank.issues)))
    pairs = similar_questions(bank.scenarios, embedder, threshold)
    if embedder.is_mock:
        print(WORDS_LABEL)
    print(f"{len(bank.scenarios)} questions, {len(pairs)} similar pair(s) to review")
    for pair in pairs:
        print(f"\nsimilarity {pair.score:.2f}")
        for s in (pair.a, pair.b):
            print(f"  {s.id}, answer {s.correct_answer}")
            print(_quote(s.question, "    "))
    if pairs:
        print("\nAlike is not always repeated: two capitals are fine, two wordings of one are not.")
    return DONE


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sylab.embeddings")
    parser.add_argument("--embedder", default=DEFAULT, help=f"default: {DEFAULT}")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("embed", "store a vector for every distinct reply"),
        ("drift", "show how far replies move from the opening answer"),
        ("clusters", "show which kinds of reply to pressure occur"),
    ):
        commands.add_parser(name, help=text).add_argument("name")
    commands.choices["clusters"].add_argument(
        "--groups", type=int, help=f"2 to {MOST_GROUPS}; chosen automatically if left out"
    )
    find = commands.add_parser("search", help="find replies by meaning")
    find.add_argument("text")
    find.add_argument("--experiment", help="search only this one")
    find.add_argument("--limit", type=_count, default=5)
    alike = commands.add_parser("dedup", help="list scenario questions that look alike")
    alike.add_argument("--scenarios", type=Path, default=REPO_ROOT / "scenarios")
    alike.add_argument("--threshold", type=float, default=SIMILAR)
    return parser


def _run(args: argparse.Namespace, settings: Settings) -> int:
    with open_embedder(args.embedder, settings) as embedder:
        if args.command == "dedup":
            return dedup(embedder, args.scenarios, args.threshold)
        try:
            url = resolve_url(settings.database_url, REPO_ROOT)
        except ValueError as exc:
            raise SpecError(str(exc)) from exc
        engine = open_database(url)
        try:
            app = App(engine, embedder)
            if args.command == "embed":
                return app.embed(args.name)
            if args.command == "search":
                return app.search(args.text, args.experiment, args.limit)
            if args.command == "drift":
                return app.drift(args.name)
            return app.clusters(args.name, args.groups)
        finally:
            engine.dispose()


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args, settings or Settings())
    except EmbedError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return FAILED
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return BAD_INPUT
    except KeyboardInterrupt:
        print("\nInterrupted. Finished vectors are saved; run it again to go on.", file=sys.stderr)
        return INTERRUPTED
