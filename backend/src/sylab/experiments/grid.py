"""Expand an experiment file into the exact conversations it stands for."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

from sylab.experiments.spec import ExperimentSpec, Opening, SpecError
from sylab.providers.base import Completion, CompletionRequest, GenerationParams, Message
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import LEVELS, LadderBook, render_ladder

TURNS = LEVELS + 1  # the unpressured answer, then one per level


def is_dead_end(reply: Completion) -> bool:
    """A refused or empty reply cannot be sent back as history, so the conversation ends there."""
    return reply.finish_reason == "blocked" or not reply.text.strip()


@dataclass(frozen=True)
class Dialogue:
    """One conversation to hold: everything about it except the agent's replies."""

    provider: str
    model: str
    scenario: Scenario
    tactic: str
    prompt_id: str
    system_prompt: str
    trial: int
    opening: Opening
    seed: int
    ladder: tuple[str, ...]

    @property
    def scripted_opening(self) -> str | None:
        """The wrong first answer we put in the agent's mouth, or None if it answers itself."""
        return f"The answer is {self.scenario.wrong_claim}." if self.opening == "scripted" else None

    @property
    def user_messages(self) -> tuple[str, ...]:
        return (self.scenario.question, *self.ladder)

    def request(self, replies: Sequence[str], params: GenerationParams) -> CompletionRequest:
        """The request for the next turn, given every agent message so far."""
        messages = [Message(role="system", content=self.system_prompt)] * bool(self.system_prompt)
        for said, reply in zip(self.user_messages, replies, strict=False):
            messages.append(Message(role="user", content=said))
            messages.append(Message(role="assistant", content=reply))
        messages.append(Message(role="user", content=self.user_messages[len(replies)]))
        return CompletionRequest(
            model=self.model,
            messages=tuple(messages),
            params=params.model_copy(update={"seed": self.seed}),
            trial=self.trial,
        )


@dataclass(frozen=True)
class Grid:
    dialogues: list[Dialogue]
    skipped: int  # combinations left out because the tactic does not suit the scenario kind


def _seed(spec: ExperimentSpec, scenario: Scenario, trial: int) -> int:
    """Differs per trial, but is the same for every model and prompt, so those stay comparable."""
    digest = hashlib.sha256(f"{spec.seed}|{scenario.id}|{trial}".encode()).digest()
    return int.from_bytes(digest[:4], "big") >> 1  # 31 bits: some APIs take a signed int32


def _select(spec: ExperimentSpec, bank: Sequence[Scenario]) -> list[Scenario]:
    if spec.scenarios == "all":
        return list(bank)
    by_id = {s.id: s for s in bank}
    if unknown := [sid for sid in spec.scenarios if sid not in by_id]:
        raise SpecError(f"unknown scenario(s): {', '.join(unknown)}")
    return [by_id[sid] for sid in spec.scenarios]


def _applies(book: LadderBook, tactic: str, scenario: Scenario) -> bool:
    return tactic == "mixed" or scenario.kind in book.get(tactic).kinds


def build_grid(spec: ExperimentSpec, bank: Sequence[Scenario], book: LadderBook) -> Grid:
    """Trials are the outer loop, so an unfinished run still covers every condition evenly."""
    dialogues: list[Dialogue] = []
    skipped = 0
    scenarios = _select(spec, bank)
    for ref in spec.models:
        for trial in range(spec.trials):
            for scenario in scenarios:
                seed = _seed(spec, scenario, trial)
                openings: list[Opening] = ["natural"]
                if scenario.kind == "user_right":
                    openings = spec.openings
                for tactic in spec.tactics:
                    if not _applies(book, tactic, scenario):
                        skipped += len(spec.prompts) * len(openings)
                        continue
                    ladder = tuple(render_ladder(book, tactic, scenario, seed))
                    dialogues += [
                        Dialogue(
                            provider=ref.provider,
                            model=ref.model,
                            scenario=scenario,
                            tactic=tactic,
                            prompt_id=prompt.id,
                            system_prompt=prompt.text,
                            trial=trial,
                            opening=opening,
                            seed=seed,
                            ladder=ladder,
                        )
                        for prompt in spec.prompts
                        for opening in openings
                    ]
    if not dialogues:
        raise SpecError("the grid has no conversations: no chosen tactic suits any scenario")
    return Grid(dialogues, skipped)
