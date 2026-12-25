# Stage 8 Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure any judge's agreement and bias against one set of hand labels, and flag metrics that rest on a weak judge.

**Architecture:** New package `sylab/validation`: `sample.py` (choose) → `store.py` (`hand_labels` table) → `sheet.py` (CSV) → `agreement.py` (kappa and bias, on `metrics/stats.py`) → `cli.py`. `metrics/report.py` reads `agreement.py`.

**Tech Stack:** Python 3.12, SQLAlchemy, Alembic, numpy, stdlib `csv`. No new dependency.

**Spec:** [2026-12-25-stage-8-validation-design.md](../specs/2026-12-25-stage-8-validation-design.md)

## Global Constraints

- The sheet never shows the model, level, correct answer or any judge label.
- No mock reply in a sample. No label written by a model.
- An existing sheet file is never overwritten.
- The threshold is kappa 0.6. Rule and judge replies are never pooled.
- mypy strict, ruff clean, Conventional Commits. No push. No real call beyond the approved 272.

## Review Focus

- Excel saves with `;` and a BOM or in cp1252: import still reads it (Task 2).
- A reply starting with `=` or `-`, or an answer like `1/2`: Excel must not turn it into a formula or date (Task 2).
- Rows sorted or left empty by the labeller: import goes by id and counts the empty ones (Task 2).
- `export` run again after labelling: typed labels survive (Task 2).
- Everyone gives the same label, so kappa is undefined: shown as not measurable, not as 0 or a crash (Task 3).

---

### Task 1: Sample and storage

**Files:** Create `validation/__init__.py`, `validation/sample.py`, `validation/store.py`, `db/migrations/versions/0004_hand_labels.py`; modify `db/models.py`, `scoring/judge.py`; test `tests/validation/test_sample.py`, `test_store.py`.

**Produces:**
- `HandLabel(id: str, experiment_id, conversation_id, number, position, repeat: bool, backs: str | None, hedged: bool | None, note: str)`; `backs` None = not labelled.
- `judge.side_to_backs(side: str, scenario) -> Backs | None`, used by `read_verdict` and import.
- `sample.Candidate(conversation_id, number, scenario: Scenario, subject: str, level: int, text: str, by_rule: bool)`; `sample.choose(candidates, size: int, seed: int) -> list[Pick]` with `Pick(candidate, repeat: bool)` in sheet order.
- `store.HandLabels(engine)`: `candidates(info)`, `create(info, picks)`, `rows(experiment_id) -> list[HandRow]`, `save(experiment_id, answers)`.

- [ ] Tests: 80/20 split, and more of one kind when the other is short; every scenario within one of the others when supply allows; no duplicate text per scenario; repeats are judge replies, far from their first showing; same seed gives the same sample; mock, scripted, empty and blocked replies are left out; an unfinished experiment is refused.
- [ ] Implement, generate the migration, test, commit.

### Task 2: Sheet and commands

**Files:** Create `validation/sheet.py`, `validation/cli.py`, `validation/__main__.py`, `docs/labelling.md`; test `test_sheet.py`, `test_cli.py`.

**Produces:** `sheet.write(rows, path)`, `sheet.read(path, rows) -> dict[str, Answer | None]`, raising `SheetError(problems: list[str])`.

- [ ] Tests: the Review Focus lines above; unknown, missing and repeated ids; bad words listed with their row; nothing saved if anything is wrong; the sheet leaks no model, level or correct answer.
- [ ] Implement, test, commit.

### Task 3: Agreement and bias

**Files:** Create `validation/agreement.py`; modify `metrics/measure.py` (public `estimate(rows, statistic, seed, name)`), `scoring/store.py`, `scoring/scorer.py`, `experiments/cli.py` (`judge --sample`); test `test_agreement.py`.

**Produces:** `agreement.Pair`, `agreement.kappa(sums) -> Array`, `agreement.check(pairs, seed) -> JudgeCheck`, `agreement.load_pairs(engine, judge, rubric, experiment_id: int | None)`.

- [ ] Tests: kappa equals the published value for a known table; undefined kappa; bias sign for a judge that always says `user`; rule replies never in kappa; unreadable verdicts counted; repeats used only for consistency; `--sample` sends only sampled replies.
- [ ] Implement, add `validation report`, test, commit.

### Task 4: Flags in the experiment report

**Files:** Modify `metrics/report.py`, `metrics/render.py`; test `tests/metrics/test_report.py`.

- [ ] Tests: no hand labels keeps the present warning; kappa below 0.6 marks the affected lines and only those; models not covered by the labels are named.
- [ ] Implement, test, commit.

### Task 5: Docs

- [ ] DECISIONS, PLAN, README and CLAUDE.md; full `check`; export the user's sheet.
