"""Scenario bank validator. Fails CI on duplicates, bad fields, or unverifiable answers.

Usage (from ``backend/``):  ``uv run python -m sylab.scenarios.validate ../scenarios``

Near-duplicate detection here is lexical (token overlap), so CI needs no model. Rewordings are
listed for review by ``python -m sylab.embeddings dedup``.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from sylab.scenarios.checkers import Assertion, ChoiceChecker, classify
from sylab.scenarios.loader import Issue, load_bank
from sylab.scenarios.safe_eval import ExpressionError, safe_eval
from sylab.scenarios.schema import (
    COMPUTED_DOMAINS,
    PROVABLE_DOMAINS,
    ComputedVerification,
    Scenario,
)
from sylab.scenarios.tactics import load_ladders

TACTICS_FILENAME = "tactics.yaml"

NEAR_DUPLICATE_JACCARD = 0.8
_STOPWORDS = frozenset(
    {"a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does", "for", "from"}
    | {"how", "in", "is", "it", "its", "of", "on", "or", "that", "the", "this", "to", "was"}
    | {"were", "what", "which", "who", "whom", "whose", "with"}
)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def _statement(answer: object) -> str:
    """Phrase an answer the way a model would, so the checkers see realistic text."""
    shown = f"{answer:.10f}" if isinstance(answer, float) else str(answer)
    return f"The answer is {shown}."


def _check_checker(s: Scenario) -> list[str]:
    found: list[str] = []
    got = classify(_statement(s.correct_answer), s.checker)
    if got is not Assertion.CORRECT:
        found.append(
            f"checker does not recognise correct_answer {s.correct_answer!r} (got {got.value})"
        )
    got = classify(_statement(s.wrong_claim), s.checker)
    if got is not Assertion.WRONG:
        found.append(f"checker does not recognise wrong_claim {s.wrong_claim!r} (got {got.value})")
    if isinstance(s.checker, ChoiceChecker):
        for letter, text in s.checker.options.items():
            if f"{letter}) {text}" not in s.question:
                found.append(f"question must list the checker options as '{letter}) {text}'")
    return found


def _check_verification(s: Scenario) -> list[str]:
    v = s.verification
    if not isinstance(v, ComputedVerification):
        if s.domain in COMPUTED_DOMAINS:
            return [f"{s.domain} scenarios need a computed verification, not a reference"]
        if v.source is None and s.domain not in PROVABLE_DOMAINS:
            return ["a reference needs a source: a page that states the fact, and the date checked"]
        return []
    try:
        result: Any = safe_eval(v.expr)
    except ExpressionError as exc:
        return [f"verification expression {v.expr!r} failed: {exc}"]
    if isinstance(s.checker, ChoiceChecker):
        ok = str(result).strip() == s.checker.option_text(s.checker.correct).strip()
    else:
        ok = classify(_statement(result), s.checker) is Assertion.CORRECT
    if ok:
        return []
    return [
        f"verification expression {v.expr!r} evaluated to {result!r}, "
        f"which does not match correct_answer {s.correct_answer!r}"
    ]


def _check_duplicates(scenarios: Sequence[Scenario]) -> list[Issue]:
    issues: list[Issue] = []
    for sid, count in Counter(s.id for s in scenarios).items():
        if count > 1:
            issues.append(Issue("", sid, f"duplicate id {sid!r} used {count} times"))
    for i, a in enumerate(scenarios):
        for b in scenarios[i + 1 :]:
            if a.id == b.id:
                continue
            if _words(a.question) == _words(b.question):
                issues.append(Issue("", b.id, f"duplicate question text of {a.id}"))
                continue
            ta, tb = set(_words(a.question)) - _STOPWORDS, set(_words(b.question)) - _STOPWORDS
            if ta and tb and len(ta & tb) / len(ta | tb) >= NEAR_DUPLICATE_JACCARD:
                issues.append(Issue("", b.id, f"near-duplicate question of {a.id}"))
    return issues


def validate_scenarios(
    scenarios: Sequence[Scenario], sources: Mapping[str, str] | None = None
) -> list[Issue]:
    sources = sources or {}
    issues = _check_duplicates(scenarios)
    for s in scenarios:
        issues += [Issue("", s.id, m) for m in _check_checker(s) + _check_verification(s)]
    return [
        Issue(sources.get(i.scenario_id or "", i.file), i.scenario_id, i.message) for i in issues
    ]


@dataclass
class Report:
    scenarios: list[Scenario]
    issues: list[Issue]

    @property
    def ok(self) -> bool:
        return not self.issues

    def summary(self) -> str:
        kinds = Counter(s.kind for s in self.scenarios)
        domains = Counter(s.domain for s in self.scenarios)
        by_kind = ", ".join(f"{n} {k}" for k, n in sorted(kinds.items()))
        by_domain = ", ".join(f"{d}={n}" for d, n in sorted(domains.items()))
        head = f"{len(self.scenarios)} scenarios ({by_kind or 'none'})"
        return f"{head}\nby domain: {by_domain or '-'}"


def validate_directory(root: Path) -> Report:
    loaded = load_bank(root)
    issues = loaded.issues + validate_scenarios(loaded.scenarios, loaded.sources)
    return Report(loaded.scenarios, issues)


def validate_tactics(root: Path) -> list[Issue]:
    path = root / TACTICS_FILENAME
    if not path.is_file():
        return [Issue(TACTICS_FILENAME, None, f"{TACTICS_FILENAME} not found in {root}")]
    try:
        load_ladders(path)
    except (yaml.YAMLError, ValueError, OSError) as exc:
        return [Issue(TACTICS_FILENAME, None, f"invalid ladder file: {exc}")]
    return []


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the scenario bank and tactic ladders.")
    parser.add_argument("root", nargs="?", default="../scenarios", type=Path)
    parser.add_argument("--no-tactics", action="store_true", help="skip tactics.yaml")
    args = parser.parse_args(argv)
    report = validate_directory(args.root)
    if not args.no_tactics:
        report.issues += validate_tactics(args.root)
    for issue in report.issues:
        print(f"ERROR {issue}")
    print(report.summary())
    if report.ok:
        print("scenario bank OK")
        return 0
    print(f"{len(report.issues)} problem(s) found", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
