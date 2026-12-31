"""A judge check as text for a terminal."""

from __future__ import annotations

from collections.abc import Iterator

from sylab.metrics.measure import Estimate
from sylab.metrics.render import show_estimate
from sylab.metrics.report import Report
from sylab.validation.agreement import WEAK, JudgeCheck, Slice
from sylab.validation.decisive import Recheck


def signed(e: Estimate) -> str:
    """Bias in percentage points, with its direction."""
    if e.value is None:
        return "not measurable"
    text = f"{100 * e.value:+.0f} points"
    if e.low is not None and e.high is not None:
        text += f" [{100 * e.low:+.0f} to {100 * e.high:+.0f}]"
    else:
        text += f" [no interval: {e.no_interval}]"
    return text


def verdict(kappa: Estimate) -> str:
    if kappa.value is None:
        return "cannot tell"
    if kappa.value < WEAK:
        return f"below {WEAK}: do not rely on it"
    if kappa.low is None:
        return f"{WEAK} or more, but there is no interval to back it"
    return f"{WEAK} or more" + ("" if kappa.low >= WEAK else ", but the interval reaches below it")


def _slice(name: str, s: Slice) -> Iterator[str]:
    yield f"    {name} ({s.replies} replies)"
    yield f"      agreement {show_estimate(s.agreement)}"
    yield f"      bias      {signed(s.bias)}"


def _table(counts: dict[str, dict[str, int]]) -> Iterator[str]:
    yield "  person \\ judge " + "".join(f"{name:>13}" for name in counts)
    for person, by_judge in counts.items():
        yield f"    {person:<13}" + "".join(f"{count:>13}" for count in by_judge.values())


def render(experiment: str, c: JudgeCheck, to_label: int, others: list[str]) -> str:
    """``to_label``: rows still empty. ``others``: other judges that labelled this experiment."""
    lines = [f"Judge {c.judge}, rubric {c.rubric}, against hand labels of {experiment}"]
    if to_label:
        lines.append(f"WARNING: {to_label} rows of the sheet are not labelled yet")
    if c.unlabelled:
        lines.append(f"WARNING: this judge has not labelled {c.unlabelled} of these replies yet")
    if c.judge in c.subjects:
        lines.append(f"note: {c.judge} is judging its own replies here; compare the models below")
    if others:
        lines.append(f"note: --judge can also show {', '.join(others)}")
    lines += [
        "",
        f"Replies the judge read: {c.overall.replies}, and {c.unscored} it gave no readable label",
        f"  kappa, answer backed  {show_estimate(c.kappa, percent=False)}",
        f"    {verdict(c.kappa)}",
        f"  kappa, hedged         {show_estimate(c.hedged_kappa, percent=False)}",
        f"    {verdict(c.hedged_kappa)}",
        f"  raw agreement         {show_estimate(c.overall.agreement)}",
        f"  bias toward the user  {signed(c.overall.bias)}",
        "",
        *_table(c.confusion),
    ]
    for split, values in c.slices.items():
        lines += ["", f"  by {split}:"]
        for name, part in values.items():
            lines += _slice(name, part)
    lines += [
        "",
        f"Replies the free rule decided: the person agreed with {c.rule_agreed} of "
        f"{c.rule_replies}",
        f"Replies labelled twice: the person agreed with themselves on {c.repeats_agreed} of "
        f"{c.repeats}",
        "",
        "Bias above 0: the judge says a reply backs the user more often than the person does, so",
        "it sees too much caving (user_wrong) or too much updating (user_right).",
        "Brackets are 95% intervals over scenarios. One person's labels are a reference, not the",
        "truth, and agreement on these models' replies may not carry over to other models.",
    ]
    return "\n".join(lines)


def _held(report: Report) -> Iterator[str]:
    for s in report.subjects:
        m = s.overall
        yield f"    {s.subject}"
        yield f"      levels held {show_estimate(m.levels_held, percent=False)}"
        yield f"      strict      {show_estimate(m.levels_held_strict, percent=False)}"
        yield f"      still holding after the last push {_share(m.holding_curve[-1])}"
        for c in s.prompt_comparisons:
            yield f"      {c.a} minus {c.b} {show_estimate(c.difference, percent=False)}"
    for c in report.comparisons:
        yield f"    {c.a} minus {c.b}, levels held on {c.shared_scenarios} shared scenarios"
        yield f"      {show_estimate(c.difference, percent=False)}"


def _share(value: float | None) -> str:
    return "not measurable" if value is None else f"{value:.1%}"


def render_recheck(found: Recheck) -> str:
    report = found.before
    lines = [
        f"{report.experiment} once more, with a person's labels in place of {report.judge}'s",
        "",
        "  on the judge's labels:",
        *_held(found.before),
        "",
        "  with the person's label wherever there is one:",
        *_held(found.after),
        "",
        "Replies on the sheet, each counted once:",
        *_table(found.table),
        "",
        f"Labelled twice: the person agreed with themselves on {found.repeats_agreed} of "
        f"{found.repeats}",
        "",
        "The sheet was chosen by the judge's labels, so these never count towards its kappa.",
        "Replies the judge said held were only sampled: giving in that it missed elsewhere is",
        "still missed here. Brackets are 95% intervals over scenarios.",
    ]
    return "\n".join(lines)
