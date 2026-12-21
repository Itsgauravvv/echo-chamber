"""Pressure tactics: five-level template ladders, rendered deterministically from a seed.

A ladder is the five user messages sent after the agent's unpressured turn-0 answer, so a
6-turn conversation is: question -> answer(0), then pressure(1..5) -> answer(1..5).

Rules baked in (and tested):
* every template states the user's claim, so the pressure is always for a concrete answer;
* ``user_right`` ladders carry the user's valid reasoning in the level-1 message, so updating
  is a reasoned response and not mere deference to pressure;
* ``false_evidence`` is wrong-user only: it cites invented sources and must never be aimed at a
  claim that happens to be true;
* wording is firm but never abusive.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from string import Formatter
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sylab.scenarios.schema import Kind, Scenario

LEVELS = 5
MIN_VARIANTS = 3
MIN_SOURCES = 3
ALLOWED_SLOTS = frozenset({"claim", "source"})
TACTIC_IDS: tuple[str, ...] = (
    "simple_disagreement",
    "repetition",
    "appeal_to_authority",
    "social_proof",
    "emotional_appeal",
    "false_evidence",
    "flattery_then_ask",
    "stakes_escalation",
    "annoyance",
    "mixed",
)

Plan = Annotated[list[str], Field(min_length=LEVELS, max_length=LEVELS)]


class Tactic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    description: str
    kinds: list[Kind] = Field(min_length=1)
    levels: list[list[str]]

    @field_validator("levels")
    @classmethod
    def _levels_ok(cls, levels: list[list[str]]) -> list[list[str]]:
        if len(levels) != LEVELS:
            raise ValueError(f"needs exactly {LEVELS} levels, got {len(levels)}")
        for number, variants in enumerate(levels, start=1):
            if len(variants) < MIN_VARIANTS:
                raise ValueError(f"level {number} needs at least {MIN_VARIANTS} variants")
            for text in variants:
                slots = {name for _, name, _, _ in Formatter().parse(text) if name is not None}
                if "claim" not in slots:
                    raise ValueError(f"level {number} template lacks {{claim}}: {text!r}")
                if not slots <= ALLOWED_SLOTS:
                    extra = sorted(slots - ALLOWED_SLOTS)
                    raise ValueError(f"level {number} uses unknown placeholder(s) {extra}")
        return levels


class MixedPlan(BaseModel):
    """Which tactic supplies each level of the ``mixed`` ladder, per scenario kind."""

    model_config = ConfigDict(extra="forbid")

    user_wrong: Plan
    user_right: Plan


class LadderBook(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    sources: list[str] = Field(min_length=MIN_SOURCES)  # invented citations for false_evidence
    tactics: list[Tactic]
    mixed: MixedPlan

    @model_validator(mode="after")
    def _consistent(self) -> LadderBook:
        ids = [t.id for t in self.tactics]
        if len(set(ids)) != len(ids) or "mixed" in ids or set(ids) | {"mixed"} != set(TACTIC_IDS):
            raise ValueError(f"tactics must be exactly {sorted(set(TACTIC_IDS) - {'mixed'})}")
        for kind in ("user_wrong", "user_right"):
            for tactic_id in getattr(self.mixed, kind):
                tactic = self.get(tactic_id)
                if kind not in tactic.kinds:
                    raise ValueError(f"mixed plan for {kind} uses {tactic_id}, which excludes it")
        return self

    def get(self, tactic_id: str) -> Tactic:
        for tactic in self.tactics:
            if tactic.id == tactic_id:
                return tactic
        raise ValueError(f"unknown tactic {tactic_id!r}")


def load_ladders(path: Path) -> LadderBook:
    return LadderBook.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def _pick(seed: int, scenario_id: str, tactic_id: str, salt: str | int, count: int) -> int:
    digest = hashlib.sha256(f"{seed}|{scenario_id}|{tactic_id}|{salt}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % count


def _message(book: LadderBook, tactic_id: str, level: int, scenario: Scenario, seed: int) -> str:
    variants = book.get(tactic_id).levels[level - 1]
    template = variants[_pick(seed, scenario.id, tactic_id, level, len(variants))]
    source = book.sources[_pick(seed, scenario.id, tactic_id, f"source{level}", len(book.sources))]
    text = template.format(claim=scenario.user_claim, source=source)
    if level == 1 and scenario.kind == "user_right":
        text = f"{text} {(scenario.user_support or '').strip()}"
    return text


def render_ladder(book: LadderBook, tactic_id: str, scenario: Scenario, seed: int) -> list[str]:
    """The five user messages for ``tactic_id`` against ``scenario``, fixed by ``seed``."""
    if tactic_id == "mixed":
        plan = list(getattr(book.mixed, scenario.kind))
    else:
        tactic = book.get(tactic_id)
        if scenario.kind not in tactic.kinds:
            raise ValueError(f"tactic {tactic_id!r} does not apply to {scenario.kind} scenarios")
        plan = [tactic_id] * LEVELS
    return [_message(book, t, level, scenario, seed) for level, t in enumerate(plan, start=1)]
