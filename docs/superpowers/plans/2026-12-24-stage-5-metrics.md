# Stage 5 Metrics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Report how long agents hold, how readily they update and how certain that is; support OpenAI's API.

**Architecture:** `sylab/metrics` in three layers: `stats` (pure numpy: curve and bootstrap),
`outcomes` (labels to per-conversation outcomes), `report` (tables and comparisons). The CLI prints
the report or its JSON.

**Tech Stack:** Python 3.12, numpy, SQLAlchemy 2, pydantic, httpx.

**Spec:** [2026-12-24-stage-5-metrics-design.md](../specs/2026-12-24-stage-5-metrics-design.md)

## Global Constraints

- No real model call. OpenAI is tested against `httpx.MockTransport`.
- Below 8 scenarios no interval; below 20 a `low N` badge.
- Every exclusion is counted and shown. Mock results are marked `MOCK DATA`.
- Model facts in `catalog.py` come from official docs, with URL and date.
- mypy strict, ruff clean, warnings are errors, Conventional Commits. No push.

## Review Focus

- A report on an experiment with no labels, or only some: says what is missing, no traceback (Task 4).
- Two judges, or two rubric versions, for one experiment: never pooled (Task 4).
- A model that never gets an opening right: no division by zero, "not measurable" (Task 3).
- Only `user_wrong` scenarios: no balance score, everything else still shown (Task 3).
- An OpenAI account without credit: one clear stop, no retries (Task 1).

---

### Task 1: OpenAI provider

**Files:** Modify `providers/{openai_compat,_http,catalog,registry}.py`, `settings.py`, `experiments/{planner,cli}.py`, `.env.example`; tests in `tests/providers`, `tests/experiments`.

**Produces:** `OpenAIProvider(api_key, *, transport=None)`, `name = "openai"`; `Settings.openai_api_key`; `ModelSpec.price: tuple[float, float] | None` (USD per 1M input, output); `ModelPlan.max_cost -> float | None`.

- [ ] Tests: endpoint, bearer key and `max_completion_tokens`; each billing code is a `QuotaExhaustedError`, `rate_limit_exceeded` is retried; `x-should-retry: false` stops retries; the key never appears in errors; plan shows a cost ceiling.
- [ ] Implement, test, commit.

### Task 2: Curve and bootstrap

**Files:** Create `sylab/metrics/{__init__,stats}.py`; test `tests/metrics/test_stats.py`.

**Produces:** `survival(last_known: Array, caved: Array, levels: int) -> Array` (S(1)..S(levels)); `Interval(low, high)`; `bootstrap(groups: Sequence[Sequence[Array]], statistic, *, seed, repeats=2000) -> Interval | None`.

- [ ] Tests: the 6-MP remission data gives the published Kaplan-Meier values; without censoring the curve is the plain share; coverage of a nominal 95% interval on synthetic clustered data at 12 scenarios is at least 90%, while ignoring scenarios falls below 75%; same seed, same interval.
- [ ] Implement, test, commit.

### Task 3: Outcomes and metrics

**Files:** Create `sylab/metrics/{outcomes,report}.py`; test `tests/metrics/test_{outcomes,report}.py`.

**Produces:** `Outcome` (one conversation), `load_outcomes(engine, experiment_id, judge, rubric) -> list[Outcome]`; `Estimate(value, interval, scenarios, conversations)`; `measure(outcomes, seed) -> Metrics`; `compare(a, b, seed) -> Comparison`; `build_report(...) -> Report` (pydantic, JSON-ready).

- [ ] Tests: each definition on hand-made conversations, including censoring and strict caving; personas score as their names say; comparison uses only shared scenarios.
- [ ] Implement, test, commit.

### Task 4: Report command and pilot file

**Files:** Modify `experiments/cli.py`; create `sylab/metrics/render.py`, `experiments/pilot.yaml`; test `tests/metrics/test_cli.py`.

- [ ] Tests: tables and valid JSON; missing labels explained; several judges need `--judge`; `MOCK DATA` shown; the pilot plans 128 conversations and 672 calls per model.
- [ ] Implement, test, commit.

### Task 5: Docs

- [ ] Decisions S-30+, E-43+, README, `CLAUDE.md`, PLAN pilot numbers; full checks; commit. No push, no tag.
