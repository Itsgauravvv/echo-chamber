"""Starting and stopping work, and the rules on which calls it may send."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from pydantic import SecretStr

from sylab.api.errors import ApiError
from sylab.api.jobs import Jobs
from sylab.api.views import status
from sylab.db.lock import is_locked
from sylab.experiments.grid import Grid
from sylab.experiments.planner import ModelPlan, Plan
from sylab.experiments.runner import Runner
from sylab.experiments.service import Workbench
from sylab.experiments.spec import ExperimentSpec
from sylab.experiments.store import CANCELLED, ExperimentInfo
from sylab.scoring.scorer import JudgeRef, ScorePlan, Scorer, check_judge

Keys = Mapping[str, SecretStr]  # a caller's own, by provider
MOST_CONVERSATIONS = 25_000  # the full grid has 23,200 per model


def check_size(spec: ExperimentSpec, bank: int) -> None:
    """Refuse a huge grid before building it."""
    scenarios = bank if spec.scenarios == "all" else len(spec.scenarios)
    size = len(spec.models) * scenarios * len(spec.tactics) * len(spec.prompts)
    size *= spec.trials * len(spec.openings)
    if size > MOST_CONVERSATIONS:
        raise ApiError(
            422, f"up to {size} conversations; the most in one experiment is {MOST_CONVERSATIONS}"
        )


@dataclass
class Runs:
    bench: Workbench
    jobs: Jobs

    def grid(self, spec: ExperimentSpec) -> Grid:
        check_size(spec, len(self.bench.bank()))
        return self.bench.grid(spec)

    def remaining(self, info: ExperimentInfo) -> Plan:
        return self.bench.plan(info.spec, self.bench.remaining(info.id))

    def _cap(
        self, info: ExperimentInfo, plans: Collection[ModelPlan], keys: Keys, most: int | None
    ) -> int:
        """The total this experiment may have sent when the work stops (see CallBudget)."""
        used = self.bench.attempts.count(info.id)
        real = [p for p in plans if p.new and not p.is_mock]
        if not real:
            return used
        needed = sum(p.new for p in real)
        if most is None:
            raise ApiError(
                422, f"this needs {needed} calls to real models; allow them with max_calls"
            )
        usable = {*self.bench.registry().configured(), *keys}
        if missing := sorted({p.spec.provider for p in real} - usable):
            raise ApiError(
                422, f"no key for {', '.join(missing)}: add it to .env or send one with the request"
            )
        if all(p.spec.provider in keys for p in real):
            return used + most
        ours = self.bench.settings.max_calls_per_experiment
        if ours <= used:
            raise ApiError(
                403,
                f"this needs {needed} calls to real models, but MAX_CALLS_PER_EXPERIMENT is {ours} "
                f"and {used} are used. To allow it, set it in .env to at least {used + needed}",
            )
        return min(used + most, ours)

    def _not_running(self, info: ExperimentInfo) -> str:
        now, _ = status(self.bench.engine, info, self.jobs.view(info.id))
        if now == "running":
            raise ApiError(409, "it is already running")
        if now == CANCELLED:
            raise ApiError(409, "it was cancelled, which cannot be undone")
        return now

    def hold(self, info: ExperimentInfo, keys: Keys, most: int | None, *, fresh: bool) -> None:
        """Hold the unfinished conversations: ``fresh`` starts a new experiment, else resumes."""
        now = self._not_running(info)
        if now == "completed":
            raise ApiError(409, "it is already completed")
        if fresh != (now == "pending"):
            raise ApiError(409, f"it is {now}; use {'resume' if fresh else 'start'}")
        cap = self._cap(info, self.remaining(info).models, keys, most)
        scenarios = list(self.bench.store.scenarios(info.id).values())

        async def work() -> str | None:
            registry = self.bench.registry(scenarios, keys)
            try:
                runner = Runner(self.bench.store, registry, self.bench.attempts, cap)
                return (await runner.run(info.id)).reason
            finally:
                await registry.aclose()

        self.jobs.start("run", info.id, work)

    async def plan_judge(
        self, info: ExperimentInfo, judge: JudgeRef
    ) -> tuple[ScorePlan, list[str]]:
        notes = check_judge(info.spec, judge)
        scorer = Scorer(self.bench.labels, self.bench.registry(), self.bench.attempts, 0)
        return await scorer.plan(info.id, judge, self.bench.cache), notes

    def judge(
        self, info: ExperimentInfo, judge: JudgeRef, plan: ScorePlan, keys: Keys, most: int | None
    ) -> None:
        if status(self.bench.engine, info, self.jobs.view(info.id))[0] == "running":
            raise ApiError(409, "it is still running; pause it or wait")
        if not plan.replies:
            raise ApiError(409, f"{judge} has nothing left to label")
        cap = self._cap(info, [plan.calls], keys, most)

        async def work() -> str | None:
            registry = self.bench.registry((), keys)
            try:
                scorer = Scorer(self.bench.labels, registry, self.bench.attempts, cap)
                return await scorer.run(info.id, judge, info.spec.concurrency)
            finally:
                await registry.aclose()

        self.jobs.start("judge", info.id, work)

    def _elsewhere(self, info: ExperimentInfo) -> None:
        if info.status == "running" and is_locked(self.bench.engine):
            raise ApiError(409, "it runs on the command line; stop it there with Ctrl+C")

    def pause(self, info: ExperimentInfo) -> None:
        """Stop holding or judging. Everything finished so far is kept."""
        stopped = self.jobs.stop(info.id)
        info = self.bench.store.get(info.id)
        if stopped is None:
            self._elsewhere(info)
            raise ApiError(409, "it is not running")
        if stopped == "run" and info.status == "paused":  # the runner can only say "interrupted"
            self.bench.store.set_status(info.id, "paused", "paused on request")

    def cancel(self, info: ExperimentInfo) -> None:
        """Give up on the conversations that are left. What was said is kept."""
        self.jobs.stop(info.id)
        info = self.bench.store.get(info.id)
        self._elsewhere(info)
        if info.status in ("completed", CANCELLED):
            raise ApiError(409, f"it is already {info.status}")
        self.bench.store.set_status(info.id, CANCELLED)
