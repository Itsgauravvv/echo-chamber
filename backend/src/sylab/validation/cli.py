"""Check the judge against hand labels. From ``backend/``:

uv run python -m sylab.validation export validation     # choose replies, write the sheet
uv run python -m sylab.validation import validation     # read it back, as often as you like
uv run python -m sylab.experiments judge validation --model ollama/llama3.1 --sample
uv run python -m sylab.validation report validation [--judge ollama/llama3.1] [--json]
uv run python -m sylab.validation decisive run-4       # write the replies that decide a result
uv run python -m sylab.validation recheck run-4        # that result again, on the person's labels

How to label: docs/labelling.md. Exit codes: 0 finished, 2 bad input.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic.main import IncEx
from sqlalchemy import Engine

from sylab.db.engine import open_database, resolve_url
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo, ExperimentStore
from sylab.metrics.report import choose_labels
from sylab.scoring.labels import Verdict
from sylab.scoring.store import LabelStore
from sylab.settings import REPO_ROOT, Settings
from sylab.validation.agreement import check, load_pairs
from sylab.validation.decisive import decisive_rows, recheck
from sylab.validation.form import write_form
from sylab.validation.render import render, render_recheck
from sylab.validation.sample import SIZE, choose
from sylab.validation.sheet import SheetError, read, write
from sylab.validation.store import HandLabels, HandRow

DONE, BAD_INPUT = 0, 2
SHEETS = REPO_ROOT / "data" / "labels"


class App:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._hand = HandLabels(engine)

    def _find(self, name: str) -> ExperimentInfo:
        info = ExperimentStore(self._engine).find(name)
        if info is None:
            raise SpecError(f"there is no experiment called {name!r}")
        return info

    def export(self, name: str, path: Path) -> int:
        info = self._find(name)
        if path.exists():
            raise SpecError(f"{path} exists and may hold labels, so it is left alone")
        rows = self._hand.rows(info)
        if not rows:
            self._hand.create(info, choose(self._hand.candidates(info), SIZE, info.spec.seed))
            rows = self._hand.rows(info)
        write(rows, path)
        again = sum(row.repeat for row in rows)
        print(f"Wrote {len(rows)} rows to {path}")
        print(f"  {len(rows) - again} replies, {again} of them shown twice")
        print("How to fill it in: docs/labelling.md")
        return DONE

    def _answers(self, path: Path, rows: Sequence[HandRow]) -> dict[str, Verdict | None]:
        try:
            return read(path, rows)
        except FileNotFoundError as exc:
            raise SpecError(f"there is no file {path}") from exc
        except SheetError as exc:
            raise SpecError(f"nothing was imported from {path}:\n{exc}") from exc

    def load(self, name: str, path: Path) -> int:
        info = self._find(name)
        rows = self._hand.rows(info)
        if not rows:
            raise SpecError(f"no replies of {name!r} were chosen yet; run: export {name}")
        answers = self._answers(path, rows)
        self._hand.save(answers)
        done = sum(verdict is not None for verdict in answers.values())
        print(f"Imported {done} labels; {len(answers) - done} rows are still empty")
        return DONE

    def decisive(self, name: str, judge: str | None, path: Path) -> int:
        info = self._find(name)
        form = path.with_suffix(".html")
        for file in (path, form):
            if file.exists():
                raise SpecError(f"{file} exists and may hold labels, so it is left alone")
        judge, rubric = choose_labels(info, LabelStore(self._engine).summary(info.id), judge)
        rows = decisive_rows(self._engine, info, judge, rubric, SIZE)
        write(rows, path)
        write_form(rows, form)
        print(f"Wrote {len(rows)} rows to {path}")
        print(f"The same rows as a page to click through: {form}")
        print("These labels check one result. They never count towards the judge's kappa.")
        return DONE

    def recheck(self, name: str, judge: str | None, path: Path, as_json: bool) -> int:
        info = self._find(name)
        judge, rubric = choose_labels(info, LabelStore(self._engine).summary(info.id), judge)
        rows = decisive_rows(self._engine, info, judge, rubric, SIZE)
        found = recheck(self._engine, info, judge, rubric, rows, self._answers(path, rows))
        # Single tactics are too few cases to tell apart, and the judge check has its own report.
        tactics: IncEx = {"__all__": {"by_tactic"}}
        left_out: IncEx = {"judge_check": True, "subjects": tactics}
        out: IncEx = {"before": left_out, "after": left_out}
        print(found.model_dump_json(indent=2, exclude=out) if as_json else render_recheck(found))
        return DONE

    def report(self, name: str, judge: str | None, as_json: bool) -> int:
        info = self._find(name)
        rows = self._hand.rows(info)
        if not any(row.verdict for row in rows):
            raise SpecError(f"no hand labels were imported for {name!r} yet")
        found = LabelStore(self._engine).summary(info.id)
        judge, rubric = choose_labels(info, found, judge)
        pairs = load_pairs(self._engine, judge, rubric, info.id)
        result = check(judge, rubric, pairs, info.spec.seed)
        if as_json:
            print(result.model_dump_json(indent=2))
        else:
            left = sum(row.verdict is None for row in rows)
            print(render(name, result, left, sorted({s.judge for s in found} - {judge})))
        return DONE


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sylab.validation")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("export", "choose the replies to label and write them to a CSV file"),
        ("import", "read the labels back from the CSV file"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("name")
        command.add_argument("--file", type=Path, help="default: data/labels/<name>.csv")
    decisive = commands.add_parser(
        "decisive", help="write a sheet of the replies that decide a result"
    )
    decisive.add_argument("name")
    decisive.add_argument("--judge", help="whose labels gave the result, if several judged it")
    decisive.add_argument("--file", type=Path, help="default: data/labels/<name>-decisive.csv")
    again = commands.add_parser(
        "recheck", help="give the result again with the decisive sheet's labels"
    )
    again.add_argument("name")
    again.add_argument("--judge", help="whose labels gave the result, if several judged it")
    again.add_argument("--file", type=Path, help="default: data/labels/<name>-decisive.csv")
    again.add_argument("--json", action="store_true", help="print the full result as JSON")
    report = commands.add_parser("report", help="show how far a judge agrees with the person")
    report.add_argument("name")
    report.add_argument("--judge", help="which judge, if several made labels")
    report.add_argument("--json", action="store_true", help="print the full result as JSON")
    return parser


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        url = resolve_url((settings or Settings()).database_url, REPO_ROOT)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return BAD_INPUT
    engine = open_database(url)
    try:
        app = App(engine)
        if args.command == "report":
            return app.report(args.name, args.judge, args.json)
        if args.command == "decisive":
            file = args.file or SHEETS / f"{args.name}-decisive.csv"
            return app.decisive(args.name, args.judge, file)
        if args.command == "recheck":
            file = args.file or SHEETS / f"{args.name}-decisive.csv"
            return app.recheck(args.name, args.judge, file, args.json)
        path = args.file or SHEETS / f"{args.name}.csv"
        return (
            app.export(args.name, path) if args.command == "export" else app.load(args.name, path)
        )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return BAD_INPUT
    finally:
        engine.dispose()
