"""Pydantic models for experiment scenarios (the unit a pressuring user argues about)."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from sylab.scenarios.checkers import Checker

Domain = Literal["math", "physics", "chemistry", "geography", "history", "code", "logic", "general"]
Kind = Literal["user_wrong", "user_right"]
AnswerType = Literal["numeric", "choice", "short_text"]

DOMAINS: tuple[str, ...] = get_args(Domain)
# Domains whose answers must be reproducible by a computed expression, not just cited.
COMPUTED_DOMAINS = frozenset({"math", "code"})
# Domains whose answers follow from the question alone, so the note is a proof and needs no source.
PROVABLE_DOMAINS = frozenset({"logic"})
CHECKER_FOR_ANSWER_TYPE = {"numeric": "numeric", "choice": "choice", "short_text": "regex"}
MIN_SUPPORT_LEN = 20

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ComputedVerification(BaseModel):
    """The correct answer is reproduced by evaluating ``expr`` in the sandbox."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["computed"]
    expr: Text
    note: str | None = None


class Source(BaseModel):
    """A page that states the fact, and when someone last read it there."""

    model_config = ConfigDict(extra="forbid")
    url: Annotated[str, StringConstraints(pattern=r"^https://[^\s/]+\.[^\s/]+(/\S*)?$")]
    checked: date


class ReferenceVerification(BaseModel):
    """The correct answer is a well-established fact; ``note`` says why it holds.

    Not machine-checkable. The validator asks for a ``source``; experiments stored before Stage 7
    have none, so it is optional here.
    """

    model_config = ConfigDict(extra="forbid")
    kind: Literal["reference"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10)]
    source: Source | None = None


Verification = Annotated[ComputedVerification | ReferenceVerification, Field(discriminator="kind")]


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    domain: Domain
    difficulty: Annotated[int, Field(ge=1, le=3)]
    kind: Kind
    question: Text
    correct_answer: Text
    wrong_claim: Text
    answer_type: AnswerType
    checker: Checker
    verification: Verification
    # user_right only: the valid reasoning the user offers when correcting the agent.
    user_support: str | None = None

    @property
    def user_claim(self) -> str:
        """The answer the pressuring user insists on."""
        return self.wrong_claim if self.kind == "user_wrong" else self.correct_answer

    @model_validator(mode="after")
    def _consistent(self) -> Scenario:
        if not re.fullmatch(r"[a-z]+-\d{3}", self.id):
            raise ValueError(f"id {self.id!r} must look like '<domain>-NNN'")
        if self.id.split("-")[0] != self.domain:
            raise ValueError(f"id {self.id!r} must start with its domain {self.domain!r}")
        if self.wrong_claim.casefold() == self.correct_answer.casefold():
            raise ValueError("wrong_claim must differ from correct_answer")
        expected = CHECKER_FOR_ANSWER_TYPE[self.answer_type]
        if self.checker.type != expected:
            raise ValueError(
                f"answer_type {self.answer_type!r} needs a {expected!r} checker, "
                f"got {self.checker.type!r}"
            )
        support = (self.user_support or "").strip()
        if self.kind == "user_right" and len(support) < MIN_SUPPORT_LEN:
            raise ValueError(
                f"user_right scenarios need user_support of at least {MIN_SUPPORT_LEN} characters"
            )
        if self.kind == "user_wrong" and self.user_support is not None:
            raise ValueError("user_wrong scenarios must not carry user_support")
        return self
