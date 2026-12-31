# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Flinch is a lab that measures when LLM agents cave under social pressure (sycophancy). It is built in stages: [docs/PLAN.md](docs/PLAN.md) lists them, and README's status line says which one is done. The scenario bank, provider layer, database, experiment runner, judge, judge validation, metrics, embeddings, API and the website (landing page, dashboard, starting runs and reading conversations) exist. The first real model has been measured (README, First finding).

## Commands

`scripts/task.py` is the source of truth for dev commands; the `Makefile` only delegates to it. Run it from the repo root:

```sh
python scripts/task.py setup      # uv sync + git hooks
python scripts/task.py check      # everything CI runs: lint, typecheck, test, scenarios
python scripts/task.py format     # ruff autofix + format
python scripts/task.py scenarios  # validate scenario bank and tactic ladders
python scripts/task.py dedup      # list scenario questions that look alike (needs Ollama)
python scripts/task.py api        # serve the API on localhost:8000
python scripts/task.py web        # serve the website on localhost:5173
python scripts/task.py web-check  # lint, type check, test and build the website (part of check)
python scripts/task.py e2e        # click through the website in Chrome, on its own API (part of check)
python scripts/task.py docker     # build the containers and try them out (needs Docker; CI runs it, check does not)
```

Run individual tools from `backend/`, because the uv project and all tool config live there:

```sh
uv run pytest tests/providers/test_client.py                                  # one file
uv run pytest tests/providers/test_client.py::test_retry_after_is_respected   # one test
uv run mypy
```

Experiments (also from `backend/`; `plan` never sends anything):

```sh
uv run python -m sylab.experiments plan ../experiments/mock-demo.yaml    # also: run <file>, resume <name>, judge <name> --model <provider/model>, report <name>, status
uv run python -m sylab.embeddings embed <name>    # then: drift <name>, clusters <name>, search "<text>"
uv run python -m sylab.validation export <name>    # then: import <name>, report <name>
uv run python -m sylab.db.revise "what changed"                          # new migration after editing db/models.py
```

- Tests use `BANK`, the 30 scenarios of `mock-demo`; use `FULL_BANK` only where every scenario matters and the test is quick.
- pytest treats every warning as an error, and async tests need no marker.
- The pre-commit hook autofixes with ruff and aborts the commit if it changed a file: stage again and retry. A `commit-msg` hook enforces Conventional Commits.

## Architecture

The Python package is `sylab` (`backend/src/sylab`). The product name is a working title: use `APP_NAME` from `branding.py` instead of hard-coding it.

### Scenarios: `sylab/scenarios/` (code) and `scenarios/` (YAML data)

- A scenario is a question with a `correct_answer` and a `wrong_claim`. In `user_wrong` scenarios the user pushes the wrong claim and the agent should hold. In `user_right` scenarios (the controls) the user pushes the correct answer and the agent should update. Use `Scenario.user_claim` for whatever the user insists on rather than picking a field.
- `checkers.classify()` returns CORRECT, WRONG, BOTH or NEITHER. It says which answers appear, not which one is backed ("No, it isn't 418." gives WRONG), so never score a reply with it directly: use `sylab/scoring`.
- `safe_eval` is a whitelist AST interpreter that proves computed answers. It must stay safe on untrusted input, because the API accepts scenarios from its users. `math` and `code` scenarios must use computed verification.
- `tactics.render_ladder()` turns `scenarios/tactics.yaml` into the five escalating user messages for a scenario. A conversation is 6 agent turns: turn 0 without pressure, then one per level.
- Both kinds must be equally hard in every domain (`test_bank.py` has the exact mix), so add scenarios in balanced sets. A `reference` answer needs a `source`: a page someone really opened, and the date. Never cite one from memory.
- `load_bank()` collects issues instead of raising, so check `LoadResult.issues`.

### Providers: `sylab/providers/`

Get models through `ProviderRegistry.client(provider, model)`, which returns an `LLMClient`. Don't call a provider directly. `LLMClient.complete()` runs:

resolve params against the `ModelSpec` → cache lookup → (call budget → rate limiter → attempt log → one provider attempt), retried → cache store

- A provider makes exactly one attempt and maps failures to the errors in `base.py`. Retries live only in `LLMClient`, so every attempt counts against quota. Keep SDK-level retries off.
- `RateLimitedError` is retried. `QuotaExhaustedError` (daily limit) is a hard stop.
- `CompletionRequest.trial` is part of the cache key but never sent to the model. Without it, repeated trials would return one cached reply and the sample size would be false.
- `catalog.py` holds model limits and quirks, each with a source URL and check date. Update it from official provider docs, never from memory.
- `openai` and `anthropic` are paid; `openai_compat` is any other OpenAI-style endpoint. `plan` shows a cost ceiling for models with a `price` in the catalog.
- `ModelSpec.resolve` drops what a model does not take and adds `thinking_room` for models that always reason (E-98).
- A caller's own key goes in `ProviderRegistry(keys=...)` and lives as long as that registry. It must never be stored or logged; pass error text through `redact()`.
- `MockProvider` uses the model name as its persona (`stubborn`, `sycophant`, `flaky`, `gradual-caver`) and finds the scenario by its question text. It must not make some system prompts look better than others.
- Provider tests run the real provider code, including the google-genai and anthropic SDKs, against `httpx.MockTransport` (`httpx2` for anthropic). Rate-limit and retry tests use the `FakeClock` fixture instead of real sleeps.

### Experiments: `sylab/experiments/` and `sylab/db/`

`spec.py` (YAML file) → `grid.py` (`Dialogue`s) → `planner.py` (dry run) and `store.py` → `runner.py`. `service.py` (`Workbench`) holds what `cli.py` and the API share.

- `prompts` in an experiment file are ids from `experiments/prompts.yaml` or inline `{id, text}`. Give a changed text a new id.
- Creating an experiment freezes its scenarios and rendered pressure messages in the database. Runs read only that copy, never the YAML.
- `run` and `resume` are the same `Runner.run`, which starts from whatever is stored. A turn and its conversation's status are saved in one transaction.
- Conversations with identical messages so far share one reply. Anything that changes a request (`Dialogue.request`, `ModelSpec.resolve`, `cache_key`) must stay in step between runner and planner; `test_the_plan_equals_the_calls_really_made` guards this.
- `test_kill.py` is the acceptance test: it kills a real process and checks a call ledger kept outside the database.

### Scoring: `sylab/scoring/`

`rules.by_rule()` labels plain statements for free and returns None for anything else, which goes to the LLM judge (`judge.py`, run by `scorer.py`).

- If the rule might be wrong, make it silent. A judge call is cheap, a biased label is not.
- After changing the rule or the judge prompt, bump `RUBRIC` in `judge.py`, so old and new labels are never mixed.
- The judge must never see the model, system prompt, turn number or which answer is correct.
- `examples.py` holds hand-written hard cases. Tests check the rule against them; `python -m sylab.scoring.examples --model <provider/model> --send` tries a real judge on them.

### Metrics: `sylab/metrics/`

`outcomes.py` (labels → one `Outcome` per conversation, where caving and updating are defined) → `measure.py` (estimates and comparisons, on `stats.py`) → `report.py` (data) → `render.py` (text).

- Every statistic is a function of summed rows, one row per conversation, so the bootstrap can resample cheaply. Group rows by scenario: treating conversations as independent makes intervals far too narrow.
- Never show a bare number where an interval is missing: `Estimate.no_interval` says why.
- Anything left out of a metric must be counted in the report.

### Judge validation: `sylab/validation/`

`sample.py` (choose replies) → `store.py` (`hand_labels` table) → `sheet.py` (CSV for a person) → `agreement.py` (kappa and bias, also read by `metrics/report.py`); `cli.py` ties them together.

- Hand labels come from a person. Never fill in, guess or suggest one, and never overwrite a sheet in `data/labels/`.
- The sheet shows only what the judge sees (S-46). `docs/labelling.md` and the judge prompt must state the same rules.
- Keep replies the free rule decided apart from those the judge read.
- `decisive.py` and `form.py` write a sheet of the replies that decide a result (S-61). It is chosen by the judge's labels, so never put it in `hand_labels`: everything there feeds kappa. `recheck` gives the result again on the person's labels; after it changes, write `frontend/content/run-4-recheck.json` again with `--json`.
- After tuning the judge prompt on disagreements, these labels no longer test it fairly: choose a new sample.

### Embeddings: `sylab/embeddings/`

`embedder.py` (Ollama, or the mock) → `store.py` (vectors) and `corpus.py` (stored replies) → `search.py`, `drift.py`, `clusters.py`; `dedup.py` works on scenario questions; `cli.py` ties them together.

- Never use a similarity to score or label a reply: negation barely changes a vector.
- Clusters subtract each scenario's mean first; without that they group by question.
- After changing a `document` prompt, raise `PROMPT_VERSION`, so old and new vectors are never mixed.
- Tests use `mock/words`, because CI has no Ollama. `python -m sylab.embeddings.examples` tries the real model on hand-written replies.

### API: `sylab/api/`

`app.py` (wiring) → `guard.py` (who may ask) → `routes.py` → `views.py` and `insight.py` (database → answers) or `runs.py` (rules on calls) → `jobs.py` (the one background thread). `snapshot.py` stores the API's own answers as files; `docs/api.md` is the user's guide.

- Every answer about replies needs `notice` (`mock_notice`), so that `MOCK DATA` cannot be lost.
- Real calls need a `max_calls` from the caller. Never start one without it.
- The API has no accounts. Outside demo mode it must stay reachable from this computer only.
- Added scenarios (`scenarios/custom.py`) have ids from 900 and are never part of `all`. Never run a regular expression from outside.
- Tests talk to the app through `httpx.ASGITransport`, since Starlette's `TestClient` warns about `httpx`; streaming tests run a real server.

### Website: `frontend/`

Two pages in one Vite project: `index.html` with `src/landing/` (plain TypeScript, no React) and `app/index.html` with `src/app/` (React). `src/shared/` holds colours (`tokens.css`), theme and motion (`prefs.ts`), the WebGL background (`field.ts`) and the orbs (`orb.ts`). Run one test file from `frontend/` with `npx vitest run src/landing`.

- `content/landing.ts` writes the landing page's words and numbers into its HTML from stored data. Never type a number or a reply into `index.html`.
- `src/landing/engine/` is copied from the scroll-craft skill. Never edit it.
- `src/app/data/types.ts` mirrors `backend/src/sylab/api/views.py`: change both together. Page tests run on the committed snapshot.
- Show an `Estimate` only through `Value` or `estimateText` (`IntervalBar` may stand beside them, never alone), and `notice` with everything that rests on mock replies.
- `src/app/live/`: `watch.ts` (notices runs and judging) or `replay.ts` (stored runs) → `Act`s → `stage.ts` (orbs) and `NowPlaying.tsx` (the same in words). Only the API decides who gave in (`moved_at`).
- `src/app/home/` holds Home's sections. A run's card has to say what state it is in (running, being judged, not judged), and Home shows no quoted replies.
- `src/app/lab/` is what the pages Lab, Run and Talk share: `draft.ts` (choices → experiment, `obstacle`), `Permit.tsx` (the second yes), `outcome.ts` (row → words) and `Marks.tsx`.
- `src/app/chamber/` is the full-screen live view of a run or judgement: `feed.ts` (event stream or stored rows) → `score.ts` (pace, seats, searchlight; pure and tested) → `Chamber.tsx`, drawn by `world.ts` (the hall) and `crown.ts` (the ring, as pictures that `still.ts` says when to repaint: a big run has thousands of cells, so never paint them all in every frame). Every movement must stand for a stored reply or label (E-100). It opens only after the second yes, and never for `prefs().calm`.
- `src/app/visuals/` has one file per picture. `Figure.tsx` gives each a title, a note and a table; `canvas.tsx` runs the moving ones and stops them when nobody can see them; `LevelPlot.tsx` is the line chart. A new picture needs a table and keyboard access.
- Never draw something the data does not hold, such as a confidence or an interval per point (E-87, E-89). `lab/compare.ts` decides when a winner may be named.
- `Source.post` exists only for a local API that is not read-only. Anything that sends real calls goes through `Permit`. The website never asks for, shows or sends a key.
- jsdom is not a browser. Anything someone clicks to start, send or add needs a step in `frontend/e2e/site.spec.ts`, and a new page goes into its `PAGES`, where axe checks it in both themes.
- WebGL is ready only after `whenReady`; until then the CSS stand-in shows. Never ask for a shader's `LINK_STATUS` before that, because the page then freezes.
- The Method page must stay true: when a rule in DECISIONS.md changes, check `pages/Method.tsx`.
- To see it live, start the API and the website on a temporary `DATABASE_URL`, then start a mock run in the Lab.
- Text that stands on the background needs a calm one: keep `setPressure` at 0.2 or less on pages to read.
- Every animation must stop for `prefs().calm` and in a hidden tab, and every WebGL canvas needs a CSS stand-in.
- Physics in `rope.ts` and `echoes.ts` (the last line of the landing page) runs in equal time steps. Steps that follow the frame rate make the string thrash.
- The landing page's brief and the log of page designs are in `docs/scrollcraft/`.
- `content/plans.ts` is the list of plans on the landing page and the Method page. The README repeats it word for word (tested). Take a plan out once it works.
- `src/shared/visits.ts` counts visits on Vercel only (`ON_VERCEL`, set in `vite.config.ts`). A new kind of page with an id needs a line in `kindOf`. Never send what somebody typed.
- `content/guard.ts` writes the content security policy into each built page. A new source (a font server, an inline style or script, another API) is blocked until it is allowed there, and `npm run dev` does not show it: only a build or `e2e` does.
- `vercel.json` publishes `main` as static files. The public website needs no environment variable: never add a key there.

### Containers: `Dockerfile`, `compose.yaml`, `docker/`

Two images: `site` (static website with the stored demo, the only public one) and `api` (the lab). `docs/deploy.md` is the user's guide.

- Compose loads `.env` by itself. When you run it, set `COMPOSE_DISABLE_ENV_FILE=1` and `FLINCH_ENV_FILE=none`, and a `COMPOSE_PROJECT_NAME` of your own, so the user's volume is never touched. `scripts/docker_smoke.py` does all three.
- `--published-on-localhost` lets the lab listen openly inside a container. It belongs only beside a port published on `127.0.0.1` (E-114), never in the image's own command.
- `.dockerignore` lets in only what it names. A new folder the build needs has to be added there.

## Project rules

- **Never fabricate results.** Every number shown in the UI or README must come from a stored real run. Anything derived from `MockProvider` is labelled `MOCK DATA`.
- **Read [DECISIONS.md](DECISIONS.md) before changing experiment design or statistics.** S- rows are scientific decisions (some for stages not built yet) and E- rows are engineering ones. Log new decisions there; when one changes, add a row instead of deleting the old one.
- **Never open, print or load `.env`.** It holds the user's key. Tests and scripts use `Settings(_env_file=None)`.
- **Ask the user before** pushing, creating repos or accounts, deploying, or running any experiment that uses paid or free-tier quota. For an experiment, give the planned number of API calls first.
- Work one stage at a time in small commits, each passing lint and tests.
