# Stage 3 Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run experiments that survive being killed, with their exact call count known first.

**Architecture:** `sylab/db` owns tables, migrations, the stored cache and the attempt log.
`LLMClient` gains an in-flight guard, an attempt log and a call budget. `sylab/experiments` turns a
YAML spec into frozen conversations, plans them, runs them and exposes the CLI.

**Tech Stack:** Python 3.12, SQLAlchemy 2, Alembic, SQLite, pydantic, asyncio.

**Spec:** [2026-12-24-stage-3-runner-design.md](../specs/2026-12-24-stage-3-runner-design.md)

## Global Constraints

- No real provider calls. Tests use `MockProvider` or scripted fakes.
- `MAX_CALLS_PER_EXPERIMENT` default 0: refuse everything except the mock, including Ollama.
- Bring-your-own-key clients: no cache, no attempt log. Keys are never stored; error text goes
  through `redact()`.
- Anything from `MockProvider` is labelled `MOCK DATA`.
- mypy strict, ruff clean, pytest warnings are errors. Conventional Commits.

## Review Focus

- Running a file whose experiment name already exists: refuse, point to `resume`, make no calls (Task 6).
- A typo in the YAML (unknown scenario, tactic, provider, persona): one readable line, no traceback (Tasks 3, 6).
- Two runs started at once on one database: the second refuses (Task 5).
- Scenario or tactic YAML edited between run and resume: the stored version is used (Task 5).
- Ctrl+C: status becomes `paused`, finished turns are kept (Task 5).

---

### Task 1: Database, migrations, stored cache

**Files:** Create `sylab/db/{__init__,models,engine,cache}.py`, `sylab/db/migrations/{env.py,script.py.mako,versions/0001_initial.py}`; modify `sylab/settings.py`, `pyproject.toml`; test `tests/db/`.

**Produces:** `open_database(url: str) -> Engine` (migrates to head); `resolve_url(url, root) -> str`;
tables `Experiment`, `ExperimentScenario`, `Conversation`, `Turn`, `CachedCall` (`llm_calls_cache`),
`Attempt` (`llm_attempts`); `DatabaseCache(engine)` satisfying `CacheStore`;
`Settings.database_url`, `Settings.max_calls_per_experiment`.

- [ ] Tests: migrated schema equals the models (`compare_metadata(...) == []`); opening twice keeps data; relative SQLite paths resolve against the repo root; non-SQLite URLs raise `ValueError`; a cached completion survives reopening the file; setting an existing key keeps the first reply.
- [ ] Implement, run `uv run pytest tests/db`, commit `feat(db): ...`.

### Task 2: Attempt log, call budget, in-flight guard, limiter restore

**Files:** Create `sylab/providers/budget.py`, `sylab/db/attempts.py`; modify `client.py`, `ratelimit.py`, `registry.py`; test `tests/providers/`, `tests/db/test_attempts.py`.

**Produces:** `CallBudget(experiment_id: int | None, cap: int | None, used: int = 0)` with `take()` and
`give_back()`; `CallCapReachedError(ProviderError)`; protocol `AttemptLog` with
`start(provider, model, tokens, experiment_id) -> int`, `finish(attempt_id, tokens, error)`,
`recent(provider, model) -> list[tuple[float, int]]` (age in seconds, tokens);
`DatabaseAttemptLog(engine)`, plus `count(experiment_id) -> int` excluding mock;
`RateLimiter.restore(history)`; `LLMClient.complete(request, *, budget=None)`;
`ProviderRegistry(..., attempts=None)` and public `ProviderRegistry.spec(provider, model)`.

- [ ] Tests: two identical concurrent requests make one provider call; different trials make two; a waiter takes over if the first caller fails; retries spend the budget and the cap stops them; an attempt is logged before the provider is called; a restarted limiter refuses at the daily limit and paces the first request; own-key clients log nothing.
- [ ] Implement, run `uv run pytest tests/providers tests/db`, commit in two parts.

### Task 3: Experiment file and grid

**Files:** Create `sylab/experiments/{__init__,spec,grid}.py`, `experiments/mock-demo.yaml`; test `tests/experiments/test_{spec,grid}.py`.

**Produces:** `ExperimentSpec`, `load_spec(path) -> ExperimentSpec`, `SpecError(ValueError)`;
`Dialogue` (frozen dataclass: provider, model, scenario, tactic, prompt_id, system_prompt, trial,
opening, ladder, seed) with `messages(replies: Sequence[str]) -> tuple[Message, ...]` and
`scripted_opening -> str | None`; `Grid(dialogues, skipped)`; `build_grid(spec, bank, book) -> Grid`.

- [ ] Tests: grid size; `false_evidence` skipped for `user_right`; wording and seed differ between trials but match across models and prompts; scripted opening is the wrong claim; unknown scenario, tactic, provider and persona are named in a `SpecError`; duplicate axis values rejected.
- [ ] Implement, test, commit.

### Task 4: Dry-run planner

**Files:** Create `sylab/experiments/planner.py`; test `tests/experiments/test_planner.py`.

**Produces:** `async make_plan(dialogues, params, spec_for, cache) -> Plan`; `Plan.models:
list[ModelPlan]` (conversations, calls, cached, new, min_days, max_days, warnings); `Plan.new_real_calls`.

- [ ] Tests: turn 0 counted once across tactics; `mixed` shares level 1 with `simple_disagreement`; `user_right` scripted conversations need 5 calls; the planned number equals the calls a mock run really makes, for the fresh and half-finished case; day range from `rpd` and `tpd`.
- [ ] Implement, test, commit.

### Task 5: Store and runner

**Files:** Create `sylab/experiments/{store,runner}.py`, `sylab/db/lock.py`; test `tests/experiments/test_{store,runner}.py`.

**Produces:** `ExperimentStore(engine)`; `Runner(store, registry, attempts, max_calls)` with
`async run(experiment_id) -> str` (final status); `run_lock(engine)` context manager raising `RunLockedError`.

- [ ] Tests: a run stores 6 turns each and completes; scripted turns are marked; quota stop pauses one model while another finishes, and resume completes it; cap pauses and holds across resume; three failures in a row pause; a failed conversation is retried on resume; blocked reply ends the conversation; cancellation leaves `paused`; the lock refuses a second holder.
- [ ] Implement, test, commit.

### Task 6: CLI and the kill test

**Files:** Create `sylab/experiments/{cli,__main__}.py`; test `tests/experiments/{test_cli,test_kill,killable}.py`.

- [ ] Tests: `plan` stores no experiment; `run` with cap 0 refuses a real provider and names the planned calls; duplicate name refuses; spec errors exit 2 without a traceback; mock output says `MOCK DATA`.
- [ ] Kill test: start a real process on a slowed mock that logs every call to a file outside the database, kill it mid-run, resume. Every reply stored before the kill was requested exactly once, repeats never exceed the concurrency, and the final transcripts equal an uninterrupted run's.
- [ ] Implement, test, commit.

### Task 7: Docs and tag

- [ ] Log S- and E- decisions, correct the quota arithmetic from the planner's output, update README, `CLAUDE.md` and version `0.1.0`; run `python scripts/task.py check`; commit; `git tag -a v0.1.0`. No push.
