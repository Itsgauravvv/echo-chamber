"""Load scenario YAML files, collecting problems per file instead of stopping at the first."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from sylab.scenarios.schema import Scenario

BANK_DIRNAME = "bank"


@dataclass(frozen=True)
class Issue:
    file: str
    scenario_id: str | None
    message: str

    def __str__(self) -> str:
        where = self.file or "<scenarios>"
        who = f" [{self.scenario_id}]" if self.scenario_id else ""
        return f"{where}{who}: {self.message}"


@dataclass
class LoadResult:
    scenarios: list[Scenario] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)  # scenario id -> file name


def _describe(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in err['loc']) or '<root>'}: {err['msg']}" for err in exc.errors()
    )


def _load_file(path: Path, name: str, result: LoadResult) -> None:
    try:
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        result.issues.append(Issue(name, None, f"YAML could not be read: {exc}"))
        return
    if not isinstance(data, dict):
        result.issues.append(
            Issue(name, None, "top level must be a mapping with a 'scenarios' list")
        )
        return
    items = data.get("scenarios")
    if not isinstance(items, list):
        result.issues.append(Issue(name, None, "missing a 'scenarios' list at the top level"))
        return
    for raw in items:
        sid = raw.get("id") if isinstance(raw, dict) else None
        try:
            scenario = Scenario.model_validate(raw)
        except ValidationError as exc:
            result.issues.append(Issue(name, sid if isinstance(sid, str) else None, _describe(exc)))
            continue
        result.scenarios.append(scenario)
        result.sources.setdefault(scenario.id, name)


def load_bank(root: Path) -> LoadResult:
    """Read every ``<root>/bank/**/*.yaml`` file."""
    result = LoadResult()
    bank = root / BANK_DIRNAME
    files = sorted(bank.glob("**/*.yaml")) if bank.is_dir() else []
    if not files:
        result.issues.append(Issue("", None, f"no scenario files found under {bank}"))
        return result
    for path in files:
        _load_file(path, path.relative_to(bank).as_posix(), result)
    return result
