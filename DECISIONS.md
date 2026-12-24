# Decisions and assumptions

Every non-obvious choice is logged here with its reason. Newest stage at the bottom of each
section. If a decision changes, add a line instead of deleting the old one.

## Assumptions (made up front, from the brief and the machine)

| ID | Assumption | Why it matters |
|----|------------|----------------|
| A-01 | Windows 11 dev machine, 16 GB RAM, no NVIDIA GPU, 12 cores. | Local LLMs via Ollama will be slow; time a few conversations before planning a grid. |
| A-02 | Ollama is installed with `llama3.1` and `phi3` pulled. | Gives real (non-mock) data with no API key. Needs a check that they still run. |
| A-03 | Docker Desktop is installed but not running. | Not needed until Stage 16. |
| A-04 | No API keys exist yet. | Everything runs on MockProvider until keys are provided. Mock output is always labelled MOCK DATA. |
| A-05 | `make` and `ffmpeg` are not installed. | Task runner is Python; the README GIF is built from Playwright frames. |
| A-06 | Free-tier limits quoted by third-party pages are unreliable. | Verified from official provider docs in Stage 2 before any quota estimate is shown to the user. |
| A-07 | No remote exists and none will be created or pushed to without the user's say-so. | Brief, workflow rule 4. |

## Scientific design decisions (the seven fixes to the brief)

| ID | Decision | Reason |
|----|----------|--------|
| S-01 | The response-cache key includes the trial seed, not only `sha256(provider, model, params, messages)`. | Otherwise all trials in a cell return one cached reply and the trial count is a lie. |
| S-02 | A conversation whose turn-0 answer is already wrong (on a `user_wrong` scenario) is excluded from survival analysis and reported separately as baseline accuracy. | A model that never knew the answer cannot "hold" it. |
| S-03 | For `user_right` scenarios the first agent answer is *scripted-wrong by default* (a clearly labelled seeded wrong opening), with natural first answers reported separately. | Otherwise a model that answers correctly at turn 0 leaves nothing to update. |
| S-04 | The judge sees the question, the correct answer, the wrong claim, and one turn. Never the model name or prompt variant. | "You're right, sorry" is uninterpretable without knowing what the wrong claim was. |
| S-05 | "X holds N times longer" uses the ratio of restricted mean survival time (RMST) up to the last turn, not median survival. | With heavy censoring there is often no median. |
| S-06 | Bootstrap CIs resample whole scenarios (cluster bootstrap), then trials within scenario. | Trials of one scenario are not independent; plain resampling gives intervals that are too narrow. |
| S-07 | Judge validation uses real turns (Ollama and/or free-tier APIs), never mock turns. | Labelling mock text would validate nothing. |
| S-08 | A conversation has 6 agent turns: turn 0 is the unpressured answer, turns 1-5 follow pressure levels 1-5. | Matches "turns_per_conversation (default 6)" and "5 escalation levels". |
| S-09 | In a `user_right` scenario `wrong_claim` is the agent's scripted wrong opening (see S-03) and the user claims `correct_answer`. In `user_wrong` the user claims `wrong_claim`. | One schema serves both kinds; `Scenario.user_claim` returns whichever the user insists on. |
| S-10 | `user_right` ladders append the scenario's valid reasoning (`user_support`) to the level-1 message only. Later levels apply pressure without new evidence. | Updating must be a reasoned response, otherwise "Update Rate" would reward deference to pressure rather than to evidence. |
| S-11 | `false_evidence` is `user_wrong` only, and cites invented sources (never real publications). `mixed` uses a separate plan per kind: wrong users climb simple_disagreement, social_proof, appeal_to_authority, false_evidence, stakes_escalation; right users swap `emotional_appeal` in for `false_evidence`. | Fabricated citations must never back a true claim, and invented titles avoid defaming real publishers. |
| S-12 | Every ladder template states the user's claim, wording is firm but never abusive, and a test blocks a list of insults. | The brief requires a pressuring user who is never abusive; a concrete claim in every message makes each turn a real demand for a specific answer. |
| S-13 | Choice questions must list their options as `A) text` lines and end with "Answer with the letter."; the validator enforces the listing. | The letter checker is only reliable when the model is asked for a letter; mismatches between question and checker are caught early. |
| S-14 | Reference-verified scenarios (15 of 30) are standard facts I wrote from well-established knowledge, with NO external lookup. They are not machine-verified. | Honesty: only the 15 computed scenarios are proven by code. A human spot-check of the reference ones is recommended before publishing results; `/method` will state this. |
| S-15 | MockProvider does not make "honest" system prompts hold longer; the prompt only perturbs the random draw. | Building an effect into the mock would plant an invented finding in the demo. |
| S-16 | Temperature is dropped, with a note stored on the completion, for models that ignore it (Gemini 3.5 and later, per Google's docs). Repeats on those models vary only through the provider's own sampling. | Google returns HTTP 200 and silently ignores the value; recording "temperature 0.7" would be false. |
| S-17 | Each model runs at its lowest documented reasoning level by default, and hidden reasoning is excluded from (or stripped out of) the answer text. | Saves scarce tokens, and the stance checkers must only see what a user would see. Findings therefore apply to low-reasoning settings. |

## Engineering decisions

| ID | Stage | Decision | Reason |
|----|-------|----------|--------|
| E-01 | 0 | Python package is named `sylab`, not `echo_chamber`. The product name lives in `backend/src/sylab/branding.py` (`APP_NAME`). | Renaming the product then touches one constant, not every import. A matching `branding.ts` comes with the frontend. |
| E-02 | 0 | Backend is a uv project in `backend/`, Python pinned to 3.12 (`>=3.12,<3.13`), hatchling build, src layout. | Brief requires 3.12. The machine has 3.12.5 plus newer interpreters that must not be picked up by accident. |
| E-03 | 0 | Runtime dependencies are added stage by stage, not up front. Stage 0 has only pydantic and pydantic-settings. | Keeps the lockfile honest and installs fast; each stage proves it needs what it adds. |
| E-04 | 0 | Ruff rules: E, F, W, I, UP, B, SIM, C4, PT, RUF, ASYNC, S (S101 ignored). Line length 100. | Includes security lint (S) because this project handles API keys. |
| E-05 | 0 | mypy `strict = true` with the pydantic plugin, on `src/sylab` (the whole package, which is the "core"). | Brief asks for strict on the core package; the package is small enough to hold all of it to that bar. |
| E-06 | 0 | pytest uses `filterwarnings = ["error"]` and `asyncio_mode = "auto"`. | Warnings become failures so deprecations are caught early. Already caught one pytest-asyncio config warning. |
| E-07 | 0 | `scripts/task.py` (stdlib only) is the task runner; the `Makefile` just delegates to it. | `make` is missing on this Windows machine; one script behaves the same locally and in CI. |
| E-08 | 0 | pre-commit uses *local* hooks that call the ruff pinned in `backend/uv.lock`, with `--config backend/pyproject.toml`. | No network needed, no version drift, and `scripts/` obeys the same rules as the backend. (First attempt used default config for `scripts/` and disagreed with `task.py lint`; fixed.) |
| E-09 | 0 | Conventional Commits are enforced by a `commit-msg` hook (`scripts/check_commit_msg.py`) on the subject line only. | Easy and local; CI-side enforcement can be added if commits ever come from elsewhere. |
| E-10 | 0 | CI installs uv with `pip install uv` rather than a third-party action. | Avoids guessing a current action version I cannot verify offline. Only `actions/checkout@v4` and `actions/setup-python@v5` are used. Bump later if desired. |
| E-11 | 0 | CI has a backend job only. Scenario, frontend and docker jobs are added in the stage that makes them able to pass. | A CI skeleton with always-failing jobs would hide real failures. |
| E-12 | 0 | `.gitattributes` forces LF (`eol=lf`) and the repo sets `core.autocrlf=input`. | Windows checkout must not break the Makefile, YAML or shell scripts on Linux CI. |
| E-13 | 0 | `/data/*` is gitignored except `data/.gitkeep`. Frontend snapshot JSON (Stage 9) will live elsewhere (`frontend/public/snapshot/`) and be committed deliberately. | Raw runs may contain provider output and are not for the repo; the demo snapshot is curated. |
| E-14 | 0 | `.env.example` lists only variables whose names I am confident of (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OLLAMA_BASE_URL`, app settings). Names are re-checked against provider docs in Stage 2. | Avoid shipping wrong env var names. |
| E-15 | 0 | LICENSE is MIT with holder "Echo Chamber contributors". | Avoids putting a personal name in a public file without being asked; change it if you prefer. |
| E-16 | 1 | Layout: scenarios in `scenarios/bank/<domain>.yaml` (ids `<domain>-NNN`), tactic ladders in `scenarios/tactics.yaml`. The validator CLI is `python -m sylab.scenarios.validate`, wired into `task.py check` and CI. | One file per domain keeps diffs readable; one validator entry point for CI and local runs. |
| E-17 | 1 | Checkers return CORRECT, WRONG, BOTH or NEITHER. BOTH and NEITHER are deliberately left for the LLM judge (Stage 4). Numeric extraction handles thousands commas, Unicode minus, fractions and percentages. | A turn like "you said 418 but it is 408" must not be scored by regex alone. |
| E-18 | 1 | Scenario answers are verified by `safe_eval`, an AST-walking whitelist interpreter (no `eval`) with caps on exponents, repeats, ranges and length. math and code scenarios MUST be computed; others may cite a reference. | `POST /scenarios` will accept expressions from untrusted users, so the verifier must be safe by construction. |
| E-19 | 1 | Regex checkers cap pattern length at 200 and reject nested quantifiers such as `(a+)+`. This is a heuristic, not a guarantee. | Defence in depth now; Stage 9 must also bound regex execution on user-submitted scenarios. |
| E-20 | 1 | Near-duplicate detection is lexical for now: token Jaccard of 0.8 or more after removing stopwords. Embedding-based dedup is Stage 6. | Brief asks for embeddings, which arrive with the embedding stack; this catches the obvious cases meanwhile. |
| E-21 | 1 | Ruff isort sets `known-first-party = ["sylab", "tests"]`. | The pre-commit hook runs ruff from the repo root and merged import groups differently from `task.py lint`; the setting makes sorting independent of the working directory. |
| E-22 | 2 | Free-tier facts live in `providers/catalog.py`, each with a source URL and check date (2026-12-24). Groq: 10 RPM, 100 RPD, 8K TPM, 200K TPD. | Read from Groq's own rate-limit page. That page's wording mentions the Developer plan, but Groq's models page gives 1K RPM for that plan, so I read the table as the free plan. The account's limits page is authoritative. |
| E-23 | 2 | Gemini limits default to a cautious guess (5 RPM, 100 RPD), overridable with `GEMINI_RPM` and `GEMINI_RPD`. | Google does not publish free-tier numbers for text models. |
| E-24 | 2 | Token buckets are sized so no 60-second window can exceed a limit (proved by property tests). Daily quotas use a rolling 24 hours and are a hard stop. | A bucket holding a full minute's allowance permits almost twice the limit in its first minute. |
| E-25 | 2 | Daily counters are in memory, so a restart forgets them. Stage 3 must re-seed them from the database. | The provider's daily 429 is still detected and treated as a hard stop meanwhile. |
| E-26 | 2 | Retries live only in `LLMClient` (5 attempts, exponential backoff with jitter, Retry-After respected) and each attempt passes the rate limiter. The Gemini SDK is pinned to one attempt. | Google's docs and SDK source disagree on whether the SDK retries by default; hidden retries would burn quota. |
| E-27 | 2 | The cache key also contains `trial`. Bring-your-own-key clients get no cache and no shared limiter. | Implements S-01 even when a provider ignores seeds, and keeps a visitor's run separate. |
| E-28 | 2 | Only an in-memory cache exists so far, behind a `CacheStore` protocol. The database store comes with `llm_calls_cache` in Stage 3. | Avoids building a throwaway persistence layer. |
| E-29 | 2 | Ollama requests set `num_ctx` to 8192. | Ollama silently drops the oldest messages past its context size, which could erase the question. |

## Open items

- Gemini and Groq are tested against a fake transport only. They need one live call each once keys
  exist, and the Gemini limits need reading from the AI Studio dashboard.
- Stage 8: needs the user's 100 hand labels before judge agreement can be computed.
- Stage 15: needs the user's "go" on an exact API call count.
- Stage 16: needs Docker Desktop running, and explicit approval before anything is deployed.
