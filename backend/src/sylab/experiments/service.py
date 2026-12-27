"""What the command line and the API share: turning a spec into conversations, plans and clients."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from pathlib import Path

import yaml
from pydantic import SecretStr
from sqlalchemy import Engine

from sylab.db.attempts import DatabaseAttemptLog
from sylab.db.cache import DatabaseCache
from sylab.experiments.grid import Dialogue, Grid, build_grid
from sylab.experiments.planner import ModelPlan, Plan, make_plan
from sylab.experiments.spec import ExperimentSpec, SpecError
from sylab.experiments.store import ExperimentStore
from sylab.providers.mock import MockProvider
from sylab.providers.registry import ProviderRegistry
from sylab.scenarios.custom import CustomScenarios
from sylab.scenarios.loader import load_bank
from sylab.scenarios.schema import Scenario
from sylab.scenarios.tactics import load_ladders
from sylab.scenarios.validate import TACTICS_FILENAME
from sylab.scoring.store import LabelStore
from sylab.settings import Settings

MOCK_LABEL = "MOCK DATA: replies come from the built-in mock model, not from a real one"


def mock_notice(spec: ExperimentSpec) -> str:
    """What to show with anything derived from this experiment. Empty for real models only."""
    mocks = [ref for ref in spec.models if ref.provider == MockProvider.name]
    if not mocks:
        return ""
    if len(mocks) == len(spec.models):
        return MOCK_LABEL
    return f"{MOCK_LABEL} (only for: {', '.join(m.model for m in mocks)})"


class Workbench:
    def __init__(self, engine: Engine, settings: Settings, scenarios: Path) -> None:
        self.engine = engine
        self.settings = settings
        self.root = scenarios
        self.store = ExperimentStore(engine)
        self.labels = LabelStore(engine)
        self.attempts = DatabaseAttemptLog(engine)
        self.cache = DatabaseCache(engine)
        self.custom = CustomScenarios(engine)

    def registry(
        self, scenarios: Sequence[Scenario] = (), keys: Mapping[str, SecretStr] | None = None
    ) -> ProviderRegistry:
        """Close it after use. ``scenarios`` are for the mock; ``keys`` are a caller's own."""
        return ProviderRegistry(self.settings, scenarios, self.cache, self.attempts, keys)

    def bank(self) -> list[Scenario]:
        loaded = load_bank(self.root)
        if loaded.issues:
            raise SpecError("; ".join(map(str, loaded.issues)))
        return loaded.scenarios

    def grid(self, spec: ExperimentSpec) -> Grid:
        bank = self.bank()
        if spec.scenarios != "all":
            bank += self.custom.all()
        try:
            book = load_ladders(self.root / TACTICS_FILENAME)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise SpecError(f"cannot read the tactic ladders: {exc}") from exc
        return build_grid(spec, bank, book)

    def plan(self, spec: ExperimentSpec, dialogues: Sequence[Dialogue]) -> Plan:
        """The calls still needed. Sends nothing. Not for use inside an event loop."""
        return asyncio.run(make_plan(dialogues, spec.params, self.registry().spec, self.cache))

    def remaining(self, experiment_id: int) -> list[Dialogue]:
        return [item.dialogue for item in self.store.unfinished(experiment_id)]

    def limit_notes(self, plan: ModelPlan) -> list[str]:
        limits = plan.spec.limits
        if plan.spec.provider in {"openai", "anthropic"}:
            if plan.max_cost is None:
                return ["this is a paid API and the model's price is not known to this tool"]
            return [
                f"paid API: at most about ${plan.max_cost:.2f} before retries "
                f"(list price checked {plan.spec.verified})"
            ]
        if plan.spec.provider == "gemini" and self.settings.gemini_rpd is None:
            return [f"Google publishes no free limits; days assume a guess of {limits.rpd} a day"]
        if plan.spec.provider == "openai_compat":
            return ["its rate limits are unknown to this tool, so days are not estimated"]
        if plan.days is not None:
            return [f"days assume a quota of {limits.rpd} requests a day, unused so far"]
        return []
