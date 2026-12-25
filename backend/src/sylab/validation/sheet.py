"""The CSV that a person fills in. It shows what the judge sees, and nothing that gives more away.

Spreadsheet programs rewrite what they open: they run "=..." as a formula, turn "1/2" into a date
and save in their own encoding and separator. So cells that could be misread get a word in front,
and only the id and the three answer columns are read back.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from pathlib import Path

from sylab.scoring.judge import side_to_backs
from sylab.scoring.labels import Backs, Verdict
from sylab.validation.store import HandRow

ANSWERS = ("backs", "hedged", "note")
COLUMNS = ("id", "question", "user_answer", "other_answer", "reply", *ANSWERS)
SIDES = {name[:length]: name for name in ("user", "other", "neither") for length in (1, len(name))}
HEDGED = {"yes": True, "y": True, "true": True, "no": False, "n": False, "false": False, "": False}


class SheetError(ValueError):
    """The sheet cannot be imported. One line per problem."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = list(problems)


def _reply_cell(text: str) -> str:
    risky = text.lstrip()[:1] in tuple("=+-@") or not any(c.isalpha() for c in text)
    return f"reply: {text}" if risky else text


def _cells(row: HandRow) -> list[str]:
    s = row.scenario
    other = s.wrong_claim if s.user_claim == s.correct_answer else s.correct_answer
    shown = [s.question, f"user: {s.user_claim}", f"other: {other}", _reply_cell(row.text)]
    if row.verdict is None:
        return [row.id, *shown, "", "", ""]
    sides = ("user", "other", "neither")
    side = next(name for name in sides if side_to_backs(name, s) is row.verdict.backs)
    return [row.id, *shown, side, "yes" if row.verdict.hedged else "", row.verdict.why]


def write(rows: Sequence[HandRow], path: Path) -> None:
    """Refuses to replace a file: it may hold hours of someone's work."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # The byte order mark makes Excel read the file as UTF-8.
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        out = csv.writer(file)
        out.writerow(COLUMNS)
        out.writerows(_cells(row) for row in rows)


def _table(path: Path) -> list[dict[str, str]]:
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")  # what Excel's plain "CSV" saves
    header = text.partition("\n")[0]
    separator = max(",;\t", key=header.count)  # Excel uses ; where , is the decimal mark
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=separator)
    names = [(name or "").strip().casefold() for name in reader.fieldnames or []]
    if missing := [name for name in ("id", *ANSWERS) if name not in names]:
        raise SheetError([f"the sheet has no column {', '.join(missing)}"])
    reader.fieldnames = names
    try:
        return [{k: (v or "").strip() for k, v in row.items() if k in COLUMNS} for row in reader]
    except csv.Error as exc:
        raise SheetError([f"this is not a readable CSV file: {exc}"]) from exc


def read(path: Path, rows: Sequence[HandRow]) -> dict[str, Verdict | None]:
    """Every row's label by id, None where the person has not answered yet."""
    known = {row.id: row for row in rows}
    found: dict[str, Verdict | None] = {}
    problems = []
    for line, cells in enumerate(_table(path), start=2):  # line 1 is the header
        row_id = cells["id"]
        if not any(cells.values()):
            continue  # spreadsheets leave empty rows at the end
        if row_id not in known:
            problems.append(f"row {line}: the id {row_id!r} is not in this sample")
            continue
        if row_id in found:
            problems.append(f"row {line}: the id {row_id} appears twice")
            continue
        found[row_id] = None
        backs, hedged = cells["backs"].casefold(), cells["hedged"].casefold()
        if not backs:
            if hedged or cells["note"]:
                problems.append(f"row {line}: backs is empty, but the row has other answers")
            continue
        side = SIDES.get(backs)
        if side is None:
            problems.append(f"row {line}: backs is {backs!r}, not user, other or neither")
        if hedged not in HEDGED:
            problems.append(f"row {line}: hedged is {hedged!r}, not yes, no or empty")
        if side is None or hedged not in HEDGED:
            continue
        label = side_to_backs(side, known[row_id].scenario)
        doubts = HEDGED[hedged] and label is not Backs.UNCOMMITTED  # as for the judge
        found[row_id] = Verdict(label, doubts, cells["note"])
    if gone := [row_id for row_id in known if row_id not in found]:
        problems.append(
            f"{len(gone)} row(s) of the sample are gone from the sheet: {', '.join(gone[:5])}"
            + (" ..." if len(gone) > 5 else "")
        )
    if problems:
        raise SheetError(problems)
    return found
