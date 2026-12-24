# Stage 3 design: database, runner, resume, dry-run planner

Status: approved 2026-12-24. Implements row 3 of [PLAN.md](../../PLAN.md).

## Why

A free-tier experiment takes days, so it must survive restarts, crashes and daily quota stops
without repeating calls or losing replies. Before it starts, its exact cost must be known.

**Done when** a killed run resumes with no duplicate calls.

## Goals

- `plan`, `run`, `resume` and `status` commands over an experiment file.
- Every reply, turn and attempt stored durably as it happens.
- Hard limits (daily quota, call cap) that hold across restarts.

**Non-goals:** scoring (Stage 4), statistics (Stage 5), real prompt variants (Stage 7), the HTTP
API (Stage 9), databases other than SQLite, and any real model call made by this stage's work.

**Anti-goals:** a planner that under-reports calls; mock data that is not labelled; a resumed run
that silently mixes old and edited scenarios.

## Approaches considered

| Approach | Trade-off |
|----------|-----------|
| **SQLAlchemy 2 + Alembic on SQLite (chosen)** | Two dependencies; typed models, real migrations, and a `DATABASE_URL` as `.env.example` already promises. |
| stdlib `sqlite3` with numbered SQL files | No dependencies, but we would write and maintain our own migration tool. |
| SQLModel + Alembic | One more layer over SQLAlchemy with no benefit here. |

## Design

**Experiment file.** YAML with `name`, `seed`, `models`, `scenarios`, `tactics`, `prompts`,
`trials`, `openings`, `params` and `concurrency`. Tactics that do not apply to a scenario's kind
are skipped, and the plan says how many.

**Frozen inputs.** Creating an experiment stores its spec, its scenarios and every rendered
pressure message. Later YAML edits cannot change a stored experiment.

**Conversation.** Turn 0 is the question, then five pressure levels, always all five (S-08).
`user_right` conversations start from a scripted wrong answer marked as scripted (S-03);
`openings: [natural]` asks the model instead. An empty or blocked reply ends the conversation as
`blocked`, because an empty assistant message cannot be sent back to a provider.

**Shared prefixes.** Conversations that have sent identical messages share one reply through the
cache. This is always true of turn 0 across tactics, and of level 1 for `mixed` and
`simple_disagreement`. Identical requests in flight at the same time wait for each other.

**Attempts.** Each attempt is logged *before* it is sent, so one lost to a crash still counts.
The log refills the rate limiter after a restart and enforces the call cap. Bring-your-own-key
clients use neither the log nor the cache.

**Call cap.** `MAX_CALLS_PER_EXPERIMENT` counts attempts, including retries, over the whole life
of the experiment. The default 0 refuses every provider except the mock, including Ollama.

**Stopping.** A daily quota, the call cap, or failures in a row across three scenarios (or ten
conversations) stop that model only; other models carry on. The experiment is then `paused` with
the reason. `resume` retries failed conversations, after the ones not yet tried.

**One run at a time.** A run holds an OS-level lock beside the database. The operating system
releases it if the process dies, so a crash never needs manual cleanup.

**Planner.** Counts distinct unsent requests exactly, by walking stored replies. Days are given as
a range: at least (request quota) and at most (every reply uses all of `max_tokens`).

## Known limit

A call in flight when the process is killed was made but its reply is lost. It is repeated on
resume. At most `concurrency` calls per model can be affected.

## Left to the builder

Module layout, column names, CLI wording.
