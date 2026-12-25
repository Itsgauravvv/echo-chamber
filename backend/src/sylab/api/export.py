"""One experiment as a table, one row per turn."""

from __future__ import annotations

import csv
import io

from sylab.api.errors import ApiError
from sylab.api.views import ConversationView, LabelView, TurnView, transcripts
from sylab.experiments.service import Workbench
from sylab.experiments.spec import SpecError
from sylab.experiments.store import ExperimentInfo
from sylab.metrics.report import choose_labels

COLUMNS = [
    *("data", "experiment", "conversation", "model", "scenario", "kind", "tactic", "prompt"),
    *("trial", "opening", "level", "scripted", "correct_answer", "user_claim", "user", "agent"),
    *("judge", "rubric", "backs", "hedged"),
]


def _safe(value: object) -> object:
    """Spreadsheets run a cell that starts like a formula, and a model may write anything."""
    if isinstance(value, str) and value.lstrip()[:1] in tuple("=+-@"):
        return f"'{value}"
    return value


def _cells(talk: ConversationView, turn: TurnView, label: LabelView | None) -> list[object]:
    s = talk.scenario
    return [
        *("MOCK DATA" if talk.mock else "real", talk.experiment, talk.id, talk.subject, s.id),
        *(s.kind, talk.tactic, talk.prompt_id, talk.trial, talk.opening, turn.number),
        *(turn.scripted, s.correct_answer, s.user_claim, turn.user, turn.agent),
        *((label.judge, label.rubric, label.backs, label.hedged) if label else ("", "", "", "")),
    ]


def as_csv(bench: Workbench, info: ExperimentInfo, judge: str | None) -> str:
    chosen: tuple[str, str] | None = None
    summary = bench.labels.summary(info.id)
    if judge or summary:
        try:
            chosen = choose_labels(info, summary, judge)
        except SpecError as exc:
            raise ApiError(409, str(exc)) from exc
    file = io.StringIO(newline="")
    file.write("\ufeff")  # makes Excel read it as UTF-8
    out = csv.writer(file)
    out.writerow(COLUMNS)
    for talk in transcripts(bench, info):
        for turn in talk.turns:
            theirs = (x for x in turn.labels if (x.judge, x.rubric) == chosen)
            out.writerow(map(_safe, _cells(talk, turn, next(theirs, None))))
    return file.getvalue()
