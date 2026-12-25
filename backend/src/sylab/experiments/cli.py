"""Command line for experiments. From ``backend/``:

uv run python -m sylab.experiments plan   ../experiments/mock-demo.yaml   # counts calls, sends none
uv run python -m sylab.experiments run    ../experiments/mock-demo.yaml
uv run python -m sylab.experiments resume mock-demo
uv run python -m sylab.experiments judge  mock-demo --model mock/judge [--plan] [--sample]
uv run python -m sylab.experiments report mock-demo [--judge mock/judge] [--json]
uv run python -m sylab.experiments status [mock-demo]

Exit codes: 0 finished, 1 paused or refused, 2 bad input, 130 interrupted.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

import yaml
from sqlalchemy import Engine

from sylab.db.attempts import DatabaseAttemptLog
from sylab.db.cache import DatabaseCache
from sylab.db.engine import open_database, resolve_url
from sylab.db.lock import RunLockedError, run_lock
from sylab.experiments.grid import Dialogue, Grid, build_grid
from sylab.experiments.planner import ModelPlan, Plan, make_plan
from sylab.experiments.runner import Runner
from sylab.experiments.spec import ExperimentSpec, SpecError, load_spec
from sylab.experiments.store import ExperimentInfo, ExperimentStore
from sylab.metrics.render import render
from sylab.metrics.report import build_report
from sylab.providers.base import ProviderError
from sylab.providers.mock import MockProvider
from sylab.providers.registry import ProviderRegistry
from sylab.scenarios.loader import load_bank
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import load_ladders
from sylab.scenarios.validate import TACTICS_FILENAME
from sylab.scoring.scorer import JudgeRef, Scorer, check_judge
from sylab.scoring.store import LabelStore
from sylab.settings import REPO_ROOT, Settings
from sylab.validation.store import HandLabels

DONE, STOPPED, BAD_INPUT, INTERRUPTED = 0, 1, 2, 130
MOCK_LABEL = "MOCK DATA: replies come from the built-in mock model, not from a real one"


def _mock_label(spec: ExperimentSpec) -> str:
    mocks = [ref for ref in spec.models if ref.provider == MockProvider.name]
    if not mocks:
        return ""
    if len(mocks) == len(spec.models):
        return MOCK_LABEL
    return f"{MOCK_LABEL} (only for: {', '.join(m.model for m in mocks)})"


def _days(plan: ModelPlan) -> str:
    if plan.days is None:
        return "-"
    fewest, most = plan.days
    return str(fewest) if fewest == most else f"{fewest} to {most}"


class App:
    def __init__(self, engine: Engine, settings: Settings, scenarios: Path) -> None:
        self._settings = settings
        self._scenarios = scenarios
        self._engine = engine
        self._store = ExperimentStore(engine)
        self._attempts = DatabaseAttemptLog(engine)
        self._cache = DatabaseCache(engine)
        self._labels = LabelStore(engine)

    def _registry(self, scenarios: Sequence[Scenario]) -> ProviderRegistry:
        return ProviderRegistry(self._settings, scenarios, self._cache, self._attempts)

    def _grid(self, spec: ExperimentSpec) -> Grid:
        bank = load_bank(self._scenarios)
        if bank.issues:
            raise SpecError("; ".join(map(str, bank.issues)))
        try:
            book = load_ladders(self._scenarios / TACTICS_FILENAME)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise SpecError(f"cannot read the tactic ladders: {exc}") from exc
        return build_grid(spec, bank.scenarios, book)

    def _plan(self, spec: ExperimentSpec, dialogues: Sequence[Dialogue]) -> Plan:
        spec_for = self._registry([]).spec
        return asyncio.run(make_plan(dialogues, spec.params, spec_for, self._cache))

    def _show_plan(self, spec: ExperimentSpec, plan: Plan, skipped: int = 0) -> None:
        print(f"Experiment {spec.name}")
        if label := _mock_label(spec):
            print(label)
        print(f"\n{'model':<32}{'conversations':>14}{'new calls':>11}{'cached':>8}{'days':>10}")
        for m in plan.models:
            name = f"{m.spec.provider}/{m.spec.model}"
            print(f"{name:<32}{m.conversations:>14}{m.new:>11}{m.cached:>8}{_days(m):>10}")
        for m in plan.models:
            for note in [*m.notes, *self._limit_notes(m)]:
                print(f"note, {m.spec.model}: {note}")
        if skipped:
            print(f"{skipped} conversation(s) skipped: that tactic does not suit the scenario")
        print(f"\nCalls to real providers: {plan.new_real_calls}, plus any retries")

    def _limit_notes(self, plan: ModelPlan) -> list[str]:
        limits = plan.spec.limits
        if plan.spec.provider == "openai":
            if plan.max_cost is None:
                return ["this is a paid API and the model's price is not known to this tool"]
            return [
                f"paid API: at most about ${plan.max_cost:.2f} before retries "
                f"(list price checked {plan.spec.verified})"
            ]
        if plan.spec.provider == "gemini" and self._settings.gemini_rpd is None:
            return [f"Google publishes no free limits; days assume a guess of {limits.rpd} a day"]
        if plan.spec.provider == "openai_compat":
            return ["its rate limits are unknown to this tool, so days are not estimated"]
        if plan.days is not None:
            return [f"days assume a quota of {limits.rpd} requests a day, unused so far"]
        return []

    def _may_send(self, needed: int, used: int) -> bool:
        """Whether the call cap leaves room for ``needed`` calls to real providers, or some."""
        cap = self._settings.max_calls_per_experiment
        if not needed or cap - used >= needed:
            return True
        if cap - used > 0:
            print(f"The cap allows {cap - used} more calls, so this will stop before the end.")
            return True
        print(
            f"Refused: this needs {needed} calls to real providers, but "
            f"MAX_CALLS_PER_EXPERIMENT is {cap} and {used} are used. Nothing was sent.\n"
            f"To allow it, set MAX_CALLS_PER_EXPERIMENT in .env to at least {used + needed}.",
            file=sys.stderr,
        )
        return False

    def plan(self, path: Path) -> int:
        spec = load_spec(path)
        grid = self._grid(spec)
        self._show_plan(spec, self._plan(spec, grid.dialogues), grid.skipped)
        return DONE

    def run(self, path: Path) -> int:
        spec = load_spec(path)
        if self._store.find(spec.name):
            raise SpecError(
                f"experiment {spec.name!r} already exists. Continue it with "
                f"'resume {spec.name}', or choose another name"
            )
        grid = self._grid(spec)
        plan = self._plan(spec, grid.dialogues)
        self._show_plan(spec, plan, grid.skipped)
        if not self._may_send(plan.new_real_calls, used=0):
            return STOPPED
        with run_lock(self._engine):
            return self._execute(self._store.create(spec, grid.dialogues), spec.name)

    def resume(self, name: str) -> int:
        with run_lock(self._engine):
            info = self._find(name)
            dialogues = [item.dialogue for item in self._store.unfinished(info.id)]
            if dialogues:
                plan = self._plan(info.spec, dialogues)
                self._show_plan(info.spec, plan)
                if not self._may_send(plan.new_real_calls, self._attempts.count(info.id)):
                    return STOPPED
            return self._execute(info.id, name)

    def _execute(self, experiment_id: int, name: str) -> int:
        async def hold() -> ExperimentInfo:
            registry = self._registry(list(self._store.scenarios(experiment_id).values()))
            max_calls = self._settings.max_calls_per_experiment
            try:
                runner = Runner(self._store, registry, self._attempts, max_calls)
                return await runner.run(experiment_id)
            finally:
                await registry.aclose()

        print(f"\nRunning. Every turn is saved; if this stops, continue with: resume {name}\n")
        info = asyncio.run(hold())
        self._show(info)
        return DONE if info.status == "completed" else STOPPED

    def judge(self, name: str, model: str, only_plan: bool, sampled: bool) -> int:
        judge = JudgeRef.parse(model)
        with run_lock(self._engine):
            info = self._find(name)
            notes = check_judge(info.spec, judge)
            if sampled and not HandLabels(self._engine).rows(info):
                raise SpecError(f"no sample yet; run: python -m sylab.validation export {name}")
            return asyncio.run(self._judge(info, judge, notes, only_plan, sampled))

    async def _judge(
        self,
        info: ExperimentInfo,
        judge: JudgeRef,
        notes: list[str],
        only_plan: bool,
        sampled: bool,
    ) -> int:
        registry = self._registry([])
        max_calls = self._settings.max_calls_per_experiment
        scorer = Scorer(self._labels, registry, self._attempts, max_calls, sampled)
        try:
            plan = await scorer.plan(info.id, judge, self._cache)
            print(f"Experiment {info.name}, judge {judge}")
            if sampled:
                print("  only the replies chosen for hand labels")
            print(f"  replies without a label: {plan.replies}")
            print(f"  decided by the free rule: {plan.by_rule}")
            new, cached = plan.calls.new, plan.calls.cached
            print(f"  new judge calls: {new}, plus any retries ({cached} cached)")
            print(f"  days: {_days(plan.calls)}")
            for note in [*notes, *plan.calls.notes, *self._limit_notes(plan.calls)]:
                print(f"note: {note}")
            if only_plan:
                return DONE
            needed = 0 if plan.calls.is_mock else plan.calls.new
            if not self._may_send(needed, self._attempts.count(info.id)):
                return STOPPED
            reason = await scorer.run(info.id, judge, info.spec.concurrency)
        except ProviderError as exc:  # for example, no API key
            raise SpecError(str(exc)) from exc
        finally:
            await registry.aclose()
        if reason:
            print(f"\nStopped early: {reason}. Run the same command again to continue.")
        self._show(info)
        return STOPPED if reason else DONE

    def report(self, name: str, judge: str | None, as_json: bool) -> int:
        report = build_report(self._engine, self._find(name), judge)
        print(report.model_dump_json(indent=2) if as_json else render(report))
        return DONE

    def _find(self, name: str) -> ExperimentInfo:
        info = self._store.find(name)
        if info is None:
            raise SpecError(f"there is no experiment called {name!r}")
        return info

    def _show(self, info: ExperimentInfo) -> None:
        counts = ", ".join(f"{n} {status}" for status, n in sorted(info.conversations.items()))
        print(f"{info.name}: {info.status}" + (f" ({info.reason})" if info.reason else ""))
        print(f"  conversations: {counts}")
        print(f"  calls sent to real providers: {self._attempts.count(info.id)}")
        for s in self._labels.summary(info.id):
            backs = ", ".join(f"{count} {name}" for name, count in s.backs.items())
            print(f"  labels by {s.judge} (rubric {s.rubric}): {backs}, {s.unscored} unscored")
            print(f"    {s.hedged} hedged; {s.by_rule} by the free rule, {s.by_judge} by the judge")
        if label := _mock_label(info.spec):
            print(f"  {label}")

    def status(self, name: str | None) -> int:
        found = [self._find(name)] if name else self._store.list_all()
        if not found:
            print("There are no experiments yet.")
        for info in found:
            self._show(info)
            if info.status == "running" and self._nothing_is_running():
                print(f"  interrupted: its process ended. Continue with: resume {info.name}")
        return DONE

    def _nothing_is_running(self) -> bool:
        try:
            with run_lock(self._engine):
                return True
        except RunLockedError:
            return False


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sylab.experiments")
    parser.add_argument("--scenarios", type=Path, default=REPO_ROOT / "scenarios")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("plan", "count the calls an experiment file needs, without sending any"),
        ("run", "create the experiment and run it"),
    ):
        commands.add_parser(name, help=text).add_argument("file", type=Path)
    commands.add_parser("resume", help="continue a stored experiment").add_argument("name")
    judge = commands.add_parser("judge", help="label which answer each stored reply backs")
    judge.add_argument("name")
    judge.add_argument("--model", required=True, help="provider/model, or mock/judge")
    judge.add_argument("--plan", action="store_true", help="only count the calls")
    judge.add_argument(
        "--sample", action="store_true", help="only the replies chosen for hand labels"
    )
    report = commands.add_parser("report", help="show metrics with intervals")
    report.add_argument("name")
    report.add_argument("--judge", help="whose labels to use, if several judges made some")
    report.add_argument("--json", action="store_true", help="print the full report as JSON")
    status = commands.add_parser("status", help="show stored experiments")
    status.add_argument("name", nargs="?")
    return parser


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = settings or Settings()
    try:
        url = resolve_url(settings.database_url, REPO_ROOT)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return BAD_INPUT
    engine = open_database(url)
    try:
        app = App(engine, settings, args.scenarios)
        if args.command == "plan":
            return app.plan(args.file)
        if args.command == "run":
            return app.run(args.file)
        if args.command == "resume":
            return app.resume(args.name)
        if args.command == "judge":
            return app.judge(args.name, args.model, args.plan, args.sample)
        if args.command == "report":
            return app.report(args.name, args.judge, args.json)
        return app.status(args.name)
    except RunLockedError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return STOPPED
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return BAD_INPUT
    except KeyboardInterrupt:
        print(
            "\nInterrupted. Everything finished is saved; resume or judge again to go on.",
            file=sys.stderr,
        )
        return INTERRUPTED
    finally:
        engine.dispose()
