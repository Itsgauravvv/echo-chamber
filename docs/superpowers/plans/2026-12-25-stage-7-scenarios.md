# Stage 7 Scenarios Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 120 checked, balanced scenarios and four system prompts.

**Architecture:** Data in `scenarios/bank` and `experiments/prompts.yaml`. Small code changes: a
`source` on reference facts that the validator requires, and prompt names resolved by `load_spec`.

**Tech Stack:** Python 3.12, pydantic, YAML. No new dependency.

**Spec:** [2026-12-25-stage-7-scenarios-design.md](../specs/2026-12-25-stage-7-scenarios-design.md)

## Global Constraints

- Every domain: `user_wrong` 4, 4, 2 and `user_right` 2, 2, 1 at difficulty 1, 2, 3.
- Prompt texts exactly as in the spec.
- Experiments already stored must still load: `source` is optional in the schema.
- No model call. mypy strict, ruff clean, Conventional Commits. No push.

## Review Focus

- An experiment file naming an unknown prompt: the message lists the known ones (Task 1).
- A library prompt edited after an experiment was created: resume uses the stored text (Task 1).
- An old stored scenario without a source: still loads (Task 2).
- A claim that reads badly inside a pressure message: rendered and read by eye (Task 3).

---

### Task 1: Prompt library

**Files:** Create `experiments/prompts.yaml`; modify `experiments/spec.py`, `mock-demo.yaml`; test `tests/experiments/test_spec.py`.

**Produces:** `load_prompts(path: Path = PROMPTS) -> dict[str, Prompt]`; `load_spec(path)` accepts names in `prompts`.

- [ ] Tests: names become full texts; unknown and conflicting names are refused; the shipped texts are similar in length and use no tactic word.
- [ ] Implement, test, commit.

### Task 2: Sources and balance

**Files:** Modify `scenarios/{schema,validate}.py`; test `tests/scenarios/test_{schema,validate,bank}.py`; `tests/experiments/conftest.py` (`BANK` = the demo's 30).

**Produces:** `Source(url: https, checked: date)`; `ReferenceVerification.source: Source | None`.

- [ ] Tests: a reference without a source is an issue, except in logic; http and future dates are refused; the bank has the exact mix per domain.
- [ ] Implement together with Task 3's data, so every commit passes.

### Task 3: The 90 scenarios, pilot and dedup

**Files:** Modify `scenarios/bank/*.yaml`, `experiments/pilot.yaml`, `tests/metrics/test_report.py`.

- [ ] Add sources to the existing facts, then the new scenarios, one commit per group of domains.
- [ ] Read every rendered claim; run `dedup` with the real model and review each pair.
- [ ] Pilot: one scenario per domain and kind, equal difficulty mix, still 672 calls.

### Task 4: Docs

- [ ] Decisions S-40+, E-53+, README, `CLAUDE.md`, PLAN; full checks; commit.
