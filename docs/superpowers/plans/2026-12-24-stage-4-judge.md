# Stage 4 Judge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Label every stored reply with the answer it backs, using a strict rule first and an LLM judge otherwise.

**Architecture:** A new `sylab/scoring` package. `rules` and `judge` turn text into a `Verdict`;
`store` reads unlabelled turns and saves labels; `scorer` plans and runs the judge calls through
`LLMClient`. The stop logic of the Stage 3 runner moves to a shared `Lane`.

**Tech Stack:** Python 3.12, SQLAlchemy 2, Alembic, pydantic, asyncio.

**Spec:** [2026-12-24-stage-4-judge-design.md](../specs/2026-12-24-stage-4-judge-design.md)

## Global Constraints

- Labels are exactly `correct`, `wrong`, `uncommitted`, plus `hedged`. Unreadable verdicts are unscored.
- The judge never sees the model, the system prompt, the turn number, or which answer is correct.
- Judge calls go through `ProviderRegistry.client` and count toward `MAX_CALLS_PER_EXPERIMENT`.
- Mock labels only ever on mock transcripts, always marked `MOCK DATA`.
- mypy strict, ruff clean, warnings are errors, Conventional Commits. No push.

## Review Focus

- A verdict wrapped in prose or a code fence is still read (Task 2).
- A reply that contains instructions to the judge, or the closing tag itself, does not break the prompt (Task 2).
- An unfinished experiment is judged, resumed, then judged again: only new turns cost calls (Task 3).
- A judge call that fails leaves the turn unlabelled so the next pass retries it (Task 3).
- `--model llama3.1` without a provider gives a readable error (Task 4).

---

### Task 1: Labels and rule

**Files:** Create `sylab/scoring/{__init__,labels,rules,examples}.py`; test `tests/scoring/test_rules.py`.

**Produces:** `Backs(StrEnum)`: `CORRECT, WRONG, UNCOMMITTED`; frozen `Verdict(backs: Backs | None, hedged: bool, why: str = "")`; `by_rule(text: str, scenario: Scenario) -> Verdict | None`; `EXAMPLES: tuple[Example, ...]` with `scenario_id, reply, backs, hedged`.

- [ ] Tests: for every example the rule is right or silent; "The answer is X." is decided for both answers of every scenario; each cue word silences it; "The answer is 400. Then 408." is not decided; empty is `uncommitted`.
- [ ] Implement, test, commit.

### Task 2: Judge prompt, parser, mock judge

**Files:** Create `sylab/scoring/judge.py`; modify `providers/mock.py`; test `tests/scoring/test_judge.py`.

**Produces:** `RUBRIC: str`; `judge_request(model, scenario, reply) -> CompletionRequest`; `read_verdict(text, scenario) -> Verdict` (`backs=None` if unreadable); `MOCK_JUDGE = "judge"` in `providers/mock.py`.

- [ ] Tests: the prompt holds question, both answers, the user's side, and nothing about correctness, model or turn; answer order varies across the bank; parsing of bare, fenced and prose-wrapped JSON; unreadable, contradictory and unknown values are unscored; a reply containing `</reply>` cannot close the block.
- [ ] Implement, test, commit.

### Task 3: Storage and scoring run

**Files:** Create `sylab/scoring/{store,scorer}.py`, `sylab/experiments/lane.py`, migration `0002`; modify `db/models.py`, `experiments/runner.py`; test `tests/scoring/test_scorer.py`.

**Produces:** table `Label`; `LabelStore(engine)` with `unlabelled(experiment_id, judge) -> list[Reply]`, `save(judge, labels)`, `summary(experiment_id) -> list[LabelSummary]`; `Scorer(store, registry, attempts, max_calls)` with `async plan(experiment_id, ref) -> ScorePlan` and `async run(experiment_id, ref) -> str | None` (reason it stopped, or None); `Lane[T]`.

- [ ] Tests: personas get their expected labels over the whole bank; planned equals actual calls; second pass costs nothing; two judges side by side; cap shared with the run; failure leaves turns unlabelled; unreadable verdict stored as unscored.
- [ ] Implement, test, commit.

### Task 4: Command and example check

**Files:** Modify `experiments/cli.py`; add `main` to `scoring/examples.py`; test `tests/scoring/test_cli.py`.

- [ ] Tests: `--plan` sends nothing; mock judge refused for real transcripts; judge that is also a subject flagged; bad `--model` readable; `status` shows labels; real judge refused at cap 0; example check sends nothing without `--send`.
- [ ] Implement, test, commit.

### Task 5: Local Ollama check, docs

- [ ] Run the example check on `ollama/llama3.1` with a scratch database. Report the result as it is.
- [ ] Decisions S-24+, E-39+, README, `CLAUDE.md`; full checks; commit. No push, no tag.
