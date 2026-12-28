"""The sheet as one HTML page to click through. It works offline and sends nothing."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from sylab.scoring.judge import user_comes_first
from sylab.validation.store import HandRow

TEMPLATE = Path(__file__).with_name("form.html")


def write_form(rows: Sequence[HandRow], path: Path) -> None:
    """Row numbers are the order of the CSV. Refuses to replace a file, like the CSV."""
    shown = []
    for n, row in enumerate(rows, start=1):
        s = row.scenario
        other = s.wrong_claim if s.user_claim == s.correct_answer else s.correct_answer
        # In the judge's order, so the first button does not always mean "agrees with the user".
        sides = [["u", s.user_claim], ["o", other]]
        if not user_comes_first(s):
            sides.reverse()
        shown.append({"n": n, "q": s.question, "user": s.user_claim, "sides": sides, "r": row.text})
    # A reply may contain "</script>". The key keeps the answers of two sheets apart.
    data = json.dumps(shown, ensure_ascii=False).replace("<", "\\u003c")
    key = hashlib.sha256("".join(row.id for row in rows).encode()).hexdigest()[:12]
    page = TEMPLATE.read_text(encoding="utf-8").replace("__KEY__", key).replace("__ROWS__", data)
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(page)
