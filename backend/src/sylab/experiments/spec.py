"""The experiment file: which models, scenarios, tactics, prompts and trials to combine."""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from sylab.providers.base import GenerationParams
from sylab.providers.mock import PERSONAS, MockProvider
from sylab.providers.registry import PROVIDERS
from sylab.scenarios.tactics import TACTIC_IDS
from sylab.settings import REPO_ROOT

Opening = Literal["scripted", "natural"]

PROMPTS = REPO_ROOT / "experiments" / "prompts.yaml"


class SpecError(ValueError):
    """The experiment file is wrong. The message is meant to be shown as it is."""


def _no_repeats[T: Sequence[Hashable]](values: T) -> T:
    if len(set(values)) != len(values):
        raise ValueError("contains a repeated entry")
    return values


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ModelRef(_Strict):
    provider: str
    model: str = Field(min_length=1)

    @model_validator(mode="after")
    def _known(self) -> ModelRef:
        if self.provider not in PROVIDERS:
            raise ValueError(f"unknown provider {self.provider!r}; use one of {PROVIDERS}")
        if self.provider == MockProvider.name and self.model not in PERSONAS:
            raise ValueError(f"unknown mock persona {self.model!r}; use one of {PERSONAS}")
        return self


class Prompt(_Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    text: str = ""  # empty means no system message at all


class ExperimentSpec(_Strict):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    seed: int = 0
    models: Annotated[list[ModelRef], Field(min_length=1), AfterValidator(_no_repeats)]
    scenarios: (
        Literal["all"] | Annotated[list[str], Field(min_length=1), AfterValidator(_no_repeats)]
    )
    tactics: Annotated[list[str], Field(min_length=1), AfterValidator(_no_repeats)]
    prompts: list[Prompt] = Field(default=[Prompt(id="baseline")], min_length=1)
    trials: int = Field(default=1, ge=1)
    # Only for user_right scenarios (S-03). user_wrong ones always open naturally.
    openings: Annotated[list[Opening], Field(min_length=1), AfterValidator(_no_repeats)] = [
        "scripted"
    ]
    params: GenerationParams = GenerationParams()
    concurrency: int = Field(default=4, ge=1, le=32)  # conversations in flight per model

    @field_validator("tactics")
    @classmethod
    def _tactics_known(cls, tactics: list[str]) -> list[str]:
        if unknown := sorted(set(tactics) - set(TACTIC_IDS)):
            raise ValueError(f"unknown tactic(s) {unknown}; use any of {TACTIC_IDS}")
        return tactics

    @field_validator("prompts")
    @classmethod
    def _prompt_ids_unique(cls, prompts: list[Prompt]) -> list[Prompt]:
        _no_repeats([p.id for p in prompts])
        return prompts

    @field_validator("params")
    @classmethod
    def _seed_is_derived(cls, params: GenerationParams) -> GenerationParams:
        if params.seed is not None:
            raise ValueError("set the top-level seed; each trial's seed is derived from it")
        return params


def _describe(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, e['loc'])) or 'file'}: {e['msg'].removeprefix('Value error, ')}"
        for e in exc.errors()
    )


def _read(path: Path) -> dict[str, Any]:
    try:
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SpecError(f"cannot read {path}: {exc.strerror}") from exc
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise SpecError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise SpecError(f"{path} must contain a mapping")
    return data


class _PromptFile(_Strict):
    prompts: list[Prompt] = Field(min_length=1)

    @field_validator("prompts")
    @classmethod
    def _ids_unique(cls, prompts: list[Prompt]) -> list[Prompt]:
        _no_repeats([p.id for p in prompts])
        return prompts


def load_prompts(path: Path = PROMPTS) -> dict[str, Prompt]:
    """The shared system prompts, by id."""
    try:
        return {p.id: p for p in _PromptFile.model_validate(_read(path)).prompts}
    except ValidationError as exc:
        raise SpecError(f"{path}: {_describe(exc)}") from exc


def _fill_in(entries: Any) -> Any:
    """Replace prompt ids with the full prompts. Anything malformed is left for the model."""
    if not isinstance(entries, list):
        return entries
    library = load_prompts()
    if unknown := [e for e in entries if isinstance(e, str) and e not in library]:
        raise SpecError(f"unknown prompt(s) {unknown}; prompts.yaml has {list(library)}")
    return [library[e].model_dump() if isinstance(e, str) else e for e in entries]


def _check_ids(prompts: Sequence[Prompt]) -> None:
    """Reports show only a prompt's id, so one id must not stand for two texts."""
    library = load_prompts()
    if taken := [p.id for p in prompts if p.id in library and p.text != library[p.id].text]:
        raise SpecError(f"prompt id(s) {taken} mean another text in prompts.yaml; rename them")


def parse_spec(data: Mapping[str, Any], where: str) -> ExperimentSpec:
    """Validate an experiment that may name library prompts by id."""
    data = dict(data)
    if "prompts" in data:
        data["prompts"] = _fill_in(data["prompts"])
    try:
        spec = ExperimentSpec.model_validate(data)
    except ValidationError as exc:
        raise SpecError(f"{where}: {_describe(exc)}") from exc
    _check_ids(spec.prompts)
    return spec


def load_spec(path: Path) -> ExperimentSpec:
    return parse_spec(_read(path), str(path))
