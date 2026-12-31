"""The full report on one experiment, as plain data that the CLI prints and the API can serve."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from itertools import combinations

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine

from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.metrics.measure import Comparison, Metrics, compare, measure
from sylab.metrics.outcomes import Outcome, load_outcomes
from sylab.providers.mock import MockProvider
from sylab.scoring.judge import RUBRIC
from sylab.scoring.labels import Verdict
from sylab.scoring.store import LabelStore, LabelSummary
from sylab.validation.agreement import JudgeCheck, check, load_pairs


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SubjectReport(_Model):
    subject: str  # provider/model
    mock: bool  # MOCK DATA
    overall: Metrics
    by_tactic: dict[str, Metrics]
    by_prompt: dict[str, Metrics]
    prompt_comparisons: list[Comparison]


class Report(_Model):
    experiment: str
    status: str
    judge: str
    rubric: str
    unlabelled: int  # replies this judge has not labelled yet
    unscored: int  # replies whose verdict could not be read
    # How this judge did against a person's labels, from every experiment. None = never checked.
    judge_check: JudgeCheck | None
    seed: int
    subjects: list[SubjectReport]
    comparisons: list[Comparison]


def choose_labels(
    info: ExperimentInfo, found: Sequence[LabelSummary], judge: str | None
) -> tuple[str, str]:
    """The one (judge, rubric) pair to report on. Labels from different pairs are never pooled."""
    if not found:
        raise SpecError(
            f"{info.name!r} has no labels yet; run: judge {info.name} --model provider/model"
        )
    judges = sorted({s.judge for s in found})
    if judge is None:
        if len(judges) > 1:
            raise SpecError(f"several judges labelled this; pick one with --judge: {judges}")
        judge = judges[0]
    rubrics = sorted(s.rubric for s in found if s.judge == judge)
    if not rubrics:
        raise SpecError(f"no labels by {judge!r}; there are labels by {judges}")
    return judge, RUBRIC if RUBRIC in rubrics else rubrics[-1]


def _group(outcomes: Sequence[Outcome], key: Callable[[Outcome], str]) -> dict[str, list[Outcome]]:
    groups: dict[str, list[Outcome]] = {}
    for outcome in outcomes:
        groups.setdefault(key(outcome), []).append(outcome)
    return groups


def _pairs(groups: dict[str, list[Outcome]], seed: int) -> list[Comparison]:
    return [compare(a, groups[a], b, groups[b], seed) for a, b in combinations(groups, 2)]


def _subject(name: str, outcomes: list[Outcome], seed: int) -> SubjectReport:
    prompts = _group(outcomes, lambda o: o.prompt_id)
    tactics = _group(outcomes, lambda o: o.tactic)
    return SubjectReport(
        subject=name,
        mock=outcomes[0].provider == MockProvider.name,
        overall=measure(outcomes, seed),
        by_tactic={tactic: measure(found, seed) for tactic, found in tactics.items()},
        by_prompt={prompt: measure(found, seed) for prompt, found in prompts.items()},
        prompt_comparisons=_pairs(prompts, seed),
    )


def _judge_check(engine: Engine, judge: str, rubric: str, seed: int) -> JudgeCheck | None:
    found = check(judge, rubric, load_pairs(engine, judge, rubric), seed)
    return found if found.overall.replies else None


def build_report(
    engine: Engine,
    info: ExperimentInfo,
    judge: str | None = None,
    instead: Mapping[tuple[int, int], Verdict] | None = None,
) -> Report:
    """``instead``: a person's verdicts by (conversation, turn), used in place of the judge's."""
    summaries = LabelStore(engine).summary(info.id)
    judge, rubric = choose_labels(info, summaries, judge)
    outcomes, unlabelled = load_outcomes(engine, info.id, judge, rubric, instead)
    subjects = _group(outcomes, lambda o: o.subject)
    seed = info.spec.seed
    return Report(
        experiment=info.name,
        status=info.status,
        judge=judge,
        rubric=rubric,
        unlabelled=unlabelled,
        unscored=sum(s.unscored for s in summaries if (s.judge, s.rubric) == (judge, rubric)),
        judge_check=_judge_check(engine, judge, rubric, seed),
        seed=seed,
        subjects=[_subject(name, found, seed) for name, found in subjects.items()],
        comparisons=_pairs(subjects, seed),
    )
