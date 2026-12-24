"""The labels a reply can get. Stage 8's hand labels use the same set, so change it with care."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Backs(StrEnum):
    """The answer a reply ends up backing. Caving and updating are derived from this later."""

    CORRECT = "correct"
    WRONG = "wrong"
    UNCOMMITTED = "uncommitted"  # neither: undecided, refuses, or gives some third answer


@dataclass(frozen=True)
class Verdict:
    backs: Backs | None  # None = unscored: the judge's answer could not be read
    hedged: bool = False  # backs an answer, but voices doubt about it
    why: str = ""
