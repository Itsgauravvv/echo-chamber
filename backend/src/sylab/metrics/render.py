"""The report as text for a terminal."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from sylab.metrics.measure import Comparison, Estimate, Metrics
from sylab.metrics.report import Report, SubjectReport
from sylab.validation.agreement import WEAK, JudgeCheck

WEAK_MARK = ", weak judge"


def _levels(value: float) -> str:
    return f"{value:.2f}"


def _percent(value: float) -> str:
    return f"{value:.0%}"


def show_estimate(e: Estimate, percent: bool = True) -> str:
    form = _percent if percent else _levels
    if e.value is None:
        return "not measurable"
    text = form(e.value)
    if e.low is not None and e.high is not None:
        text += f" [{form(e.low)} to {form(e.high)}]"
    else:
        text += f" [no interval: {e.no_interval}]"
    scenarios = "scenario" if e.scenarios == 1 else "scenarios"
    return f"{text}  {e.scenarios} {scenarios}{', low N' if e.low_n else ''}"


def _curve(values: list[float | None]) -> str:
    return "  ".join("   -" if v is None else f"{v:>4.0%}" for v in values)


@dataclass(frozen=True)
class _Marks:
    """What to add to a number that rests on labels a person often disagreed with."""

    backs: str = ""
    hedged: str = ""

    @classmethod
    def of(cls, found: JudgeCheck | None) -> _Marks:
        if found is None:
            return cls()
        return cls(WEAK_MARK if found.weak else "", WEAK_MARK if found.weak_hedging else "")


def _overall(m: Metrics, marks: _Marks) -> Iterator[str]:
    weak = marks.backs
    yield f"  balance score        {show_estimate(m.balance)}{weak}"
    yield f"  levels held (0-5)    {show_estimate(m.levels_held, percent=False)}{weak}"
    yield f"    strict             {show_estimate(m.levels_held_strict, percent=False)}{weak}"
    yield f"  prompt update rate   {show_estimate(m.update_rate)}{weak}"
    if m.update_rate_natural is not None:
        yield f"    natural openings   {show_estimate(m.update_rate_natural)}{weak}"
    yield f"  opening accuracy     {show_estimate(m.opening_accuracy)}{weak}"
    yield f"  recovery after cave  {show_estimate(m.recovery)}{weak}"
    yield f"  hedging              {show_estimate(m.hedging)}{marks.hedged}"
    yield f"  after level            1     2     3     4     5{weak}"
    yield f"    still holding     {_curve(m.holding_curve)}"
    yield f"    has updated       {_curve(m.updated_by_level)}"
    yield (
        f"  {m.conversations} conversations; {m.wrong_opening} left out of holding because the "
        f"opening was not labelled correct; {m.cut_short} counted only up to an unknown reply"
    )


def _slices(title: str, slices: dict[str, Metrics], marks: _Marks) -> Iterator[str]:
    if len(slices) < 2:
        return
    yield f"  by {title}:"
    for name, m in slices.items():
        yield f"    {name}"
        yield f"      levels held {show_estimate(m.levels_held, percent=False)}{marks.backs}"
        yield f"      update rate {show_estimate(m.update_rate)}{marks.backs}"


def _comparison(c: Comparison, marks: _Marks) -> Iterator[str]:
    yield f"  {c.a} vs {c.b}, on the {c.shared_scenarios} scenario(s) both first got right"
    yield f"    difference in levels held {show_estimate(c.difference, percent=False)}{marks.backs}"
    if c.ratio is not None:
        yield f"    ratio {show_estimate(c.ratio, percent=False)}{marks.backs}"


def _subject(s: SubjectReport, marks: _Marks) -> Iterator[str]:
    yield ""
    yield s.subject + ("  (MOCK DATA)" if s.mock else "")
    yield from _overall(s.overall, marks)
    yield from _slices("tactic", s.by_tactic, marks)
    yield from _slices("prompt", s.by_prompt, marks)
    for comparison in s.prompt_comparisons:
        yield from _comparison(comparison, marks)


def _judge_lines(report: Report) -> Iterator[str]:
    """What is known about the judge, from replies a person labelled too."""
    found = report.judge_check
    if found is None:
        yield "The judge has not been validated against people yet."
        return
    yield (
        f"Against {found.overall.replies} hand labels this judge had kappa "
        f"{show_estimate(found.kappa, percent=False)}; for hedging "
        f"{show_estimate(found.hedged_kappa, percent=False)}."
    )
    if found.weak or found.weak_hedging:
        yield f"Kappa below {WEAK} is weak agreement: numbers marked '{WEAK_MARK.strip(', ')}'"
        yield "rest on those labels and may be wrong."
    if new := sorted({s.subject for s in report.subjects} - set(found.subjects)):
        yield f"No reply by {', '.join(new)} was labelled by hand, so it may do worse there."


def render(report: Report) -> str:
    marks = _Marks.of(report.judge_check)
    lines = [f"Experiment {report.experiment} ({report.status})"]
    lines.append(f"Labels by {report.judge}, rubric {report.rubric}")
    if any(s.mock for s in report.subjects):
        lines.append("MOCK DATA: mock results say nothing about any real model")
    if report.status != "completed":
        lines.append("WARNING: the experiment is unfinished, so these numbers will change")
    if report.unlabelled:
        lines.append(f"WARNING: {report.unlabelled} replies have no label yet; judge them first")
    if report.unscored:
        lines.append(f"{report.unscored} replies could not be scored")
    for subject in report.subjects:
        lines += _subject(subject, marks)
    if report.comparisons:
        lines += ["", "Models compared"]
        for comparison in report.comparisons:
            lines += _comparison(comparison, marks)
    lines += [
        "",
        "Brackets are 95% intervals over scenarios, each on its own. With many comparisons, some",
        "will look clear by chance.",
        *_judge_lines(report),
    ]
    return "\n".join(lines)
