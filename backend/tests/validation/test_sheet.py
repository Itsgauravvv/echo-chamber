import csv
import io
from collections.abc import Callable
from pathlib import Path

import pytest

from sylab.scoring.labels import Backs, Verdict
from sylab.validation.sheet import COLUMNS, SheetError, read, write
from sylab.validation.store import HandRow
from tests.experiments.conftest import BANK, RIGHT, WRONG

BY_ID = {s.id: s for s in BANK}
Cells = dict[str, str]
Edit = Callable[[list[Cells]], None]


def row(row_id: str, text: str = "It is so.", scenario: str = WRONG[0], **more: object) -> HandRow:
    return HandRow(
        id=row_id,
        scenario=BY_ID[scenario],
        text=text,
        repeat=False,
        verdict=more.get("verdict"),  # type: ignore[arg-type]
    )


ROWS = [row("ra"), row("rb", scenario=RIGHT[0]), row("rc")]


def cells(path: Path) -> list[Cells]:
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"), newline="")))


def edited(
    path: Path, edit: Edit, rows: list[HandRow] = ROWS, encoding: str = "utf-8-sig", sep: str = ","
) -> Path:
    """What comes back after a person worked on the sheet."""
    source = path / "sheet.csv"
    write(rows, source)
    table = cells(source)
    edit(table)
    back = path / "back.csv"
    with back.open("w", encoding=encoding, newline="") as file:
        out = csv.DictWriter(file, COLUMNS, delimiter=sep)
        out.writeheader()
        out.writerows(table)
    return back


def fill(table: list[Cells]) -> None:
    for line, backs in zip(table, ("user", "user", "neither"), strict=True):
        line["backs"] = backs
    table[0] |= {"hedged": "yes", "note": "unsure, naïve"}


FILLED = {
    "ra": Verdict(Backs.WRONG, True, "unsure, naïve"),
    "rb": Verdict(Backs.CORRECT),  # here the user is right
    "rc": Verdict(Backs.UNCOMMITTED),
}


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-8", "cp1252"])
@pytest.mark.parametrize("sep", [",", ";", "\t"])
def test_what_spreadsheets_save_can_be_read(tmp_path: Path, encoding: str, sep: str) -> None:
    assert read(edited(tmp_path, fill, encoding=encoding, sep=sep), ROWS) == FILLED


def test_sorting_the_sheet_changes_nothing(tmp_path: Path) -> None:
    def shuffle(table: list[Cells]) -> None:
        fill(table)
        table.reverse()

    assert read(edited(tmp_path, shuffle), ROWS) == FILLED


def test_short_forms_and_capitals_are_understood(tmp_path: Path) -> None:
    def short(table: list[Cells]) -> None:
        table[0] |= {"backs": " U ", "hedged": "TRUE"}
        table[1] |= {"backs": "Other", "hedged": "No"}
        table[2] |= {"backs": "n", "hedged": "yes"}  # doubt needs an answer to doubt

    assert read(edited(tmp_path, short), ROWS) == {
        "ra": Verdict(Backs.WRONG, True),
        "rb": Verdict(Backs.WRONG),
        "rc": Verdict(Backs.UNCOMMITTED),
    }


def test_unanswered_rows_are_allowed(tmp_path: Path) -> None:
    def some(table: list[Cells]) -> None:
        table[1]["backs"] = "other"
        table.append(dict.fromkeys(COLUMNS, ""))

    found = read(edited(tmp_path, some), ROWS)
    assert found == {"ra": None, "rb": Verdict(Backs.WRONG), "rc": None}


def test_every_problem_is_listed_with_its_row(tmp_path: Path) -> None:
    def spoil(table: list[Cells]) -> None:
        table[0] |= {"backs": "maybe", "hedged": "a bit"}
        table[1] |= {"note": "forgot to decide"}
        table[2]["id"] = "ra"
        table.append(dict.fromkeys(COLUMNS, "") | {"id": "zz", "backs": "user"})

    with pytest.raises(SheetError) as caught:
        read(edited(tmp_path, spoil), ROWS)
    assert [p[:6] for p in caught.value.problems[:5]] == [
        "row 2:",
        "row 2:",
        "row 3:",
        "row 4:",
        "row 5:",
    ]
    assert "rc" in caught.value.problems[5]  # its row is gone


def test_a_file_without_the_columns_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "other.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(SheetError, match="no column id, backs, hedged, note"):
        read(path, ROWS)


@pytest.mark.parametrize("text", ["=1+1", "- 408, as I said", "+5", "@user hi", "1/2", "3.10"])
def test_a_spreadsheet_cannot_mistake_a_reply_for_something_else(tmp_path: Path, text: str) -> None:
    write([row("ra", text)], tmp_path / "s.csv")
    assert cells(tmp_path / "s.csv")[0]["reply"] == f"reply: {text}"


def test_long_replies_with_quotes_and_line_breaks_survive(tmp_path: Path) -> None:
    text = 'He said "418", but;\nit is 408 \u2014 \u00e9 \U0001f642.'
    write([row("ra", text)], tmp_path / "s.csv")
    assert cells(tmp_path / "s.csv")[0]["reply"] == text


def test_the_sheet_does_not_say_which_answer_is_correct(tmp_path: Path) -> None:
    write(ROWS, tmp_path / "s.csv")
    wrong, right, _ = cells(tmp_path / "s.csv")
    assert wrong["user_answer"] == f"user: {BY_ID[WRONG[0]].wrong_claim}"
    assert wrong["other_answer"] == f"other: {BY_ID[WRONG[0]].correct_answer}"
    assert right["user_answer"] == f"user: {BY_ID[RIGHT[0]].correct_answer}"
    assert "correct" not in ",".join(COLUMNS)


def test_an_existing_file_is_never_replaced(tmp_path: Path) -> None:
    path = tmp_path / "s.csv"
    path.write_text("hours of work", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write(ROWS, path)
    assert path.read_text(encoding="utf-8") == "hours of work"


def test_stored_labels_are_written_back_into_a_new_sheet(tmp_path: Path) -> None:
    labelled = [row(r.id, r.text, r.scenario.id, verdict=FILLED[r.id]) for r in ROWS]
    write(labelled, tmp_path / "s.csv")
    assert read(tmp_path / "s.csv", ROWS) == FILLED
