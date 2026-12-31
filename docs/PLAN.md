# Build plan

Staged build of Flinch. Each stage ends with small Conventional Commits, passing lint and
tests, and a report. Decisions are logged in [../DECISIONS.md](../DECISIONS.md).

## Stages

| # | Build | Done when | Tag |
|---|-------|-----------|-----|
| 0 | Repo, tooling, CI skeleton, docs stubs | Lint, types and an empty test run pass | |
| 1 | Scenario schema, validator, 30 scenarios, 10 tactic ladders | Validator rejects bad and duplicate files | |
| 2 | Five providers (Gemini, Groq, OpenAI-compatible, Ollama, Mock), rate limiter, retries, cache | Mock personas deterministic; retry and cache tests pass | |
| 3 | Database, migrations, runner, resume, dry-run planner | A killed run resumes with no duplicate calls | v0.1.0 |
| 4 | Answer checkers and LLM judge with caching | Mock transcripts get the expected stances | |
| 5 | Metrics and statistics | Survival curve matches a known reference; interval coverage holds on synthetic data | |
| 6 | Embeddings: drift, clusters, semantic search, scenario dedup | Search finds planted transcripts | |
| 7 | 120+ scenarios (80 user_wrong, 40 user_right), prompt variants | Every answer passes its checker | |
| 8 | Judge validation tooling (needs the user's hand labels) | Kappa and bias results computed from real labels | v0.2.0 |
| 9 | FastAPI, SSE, bring-your-own-key, snapshot exporter ([how](api.md)) | API tests pass on mock; keys never reach logs or the database | v0.3.0 |
| 10 | Website foundation: landing page, dashboard with Home, Runs, Questions and Judge check, themes, demo loader | Runs as a static site with no backend | |
| 11 | Background shows runs being held and judged, and replays stored ones. The field itself came with Stage 10 (E-71) | Mobile caps, tab pause and reduced-motion fallback work | |
| 12 | Lab, runs, run detail, conversation pages, for mock and real models | A mock run can be launched and explored | |
| 13 | Signature visuals: String, bundle, halos, gauge, weather map, drift ribbon, compare | Each has a table view and keyboard access | |
| 14 | Method page, adding scenarios, browser test, accessibility and responsive pass. Findings on the landing page wait for Stage 15 (E-93) | No axe violations in both themes; Lighthouse measured (E-96) | v0.4.0 |
| 15 | More OpenAI models, Anthropic, and the first real experiment (needs the user's go on the call count: [plan](superpowers/specs/2026-12-27-stage-15-first-run-design.md), [second model](superpowers/specs/2026-12-28-second-model-design.md)) | Findings in UI and README come from stored runs | |
| 16 | Docker, [deploy docs](deploy.md), screenshots, GIF, final README (needs approval before any deploy) | Container builds and the smoke test passes | v1.0.0 |

## When the user is needed

| Stage | Need | Blocks? |
|-------|------|---------|
| 2 | Gemini, Groq and/or OpenAI (paid) API key | No: continue on Mock and Ollama |
| 8 | Hand labels for 100 turns in a CSV ([how](labelling.md)) | Done 2026-12-25 |
| 15 | A "go" on the exact planned API call count | Done 2026-12-27 |
| 15 | Hand labels for the 110 rows that decide `run-4` ([how](labelling.md)) | Done 2026-12-31 |
| 16 | Docker Desktop running; explicit approval before deploying anything | Yes |

## Quota arithmetic (official docs, checked 2026-12-24)

| Provider | Free-tier limits per model | Source |
|----------|----------------------------|--------|
| Groq (`gpt-oss-20b`, `gpt-oss-120b`, `qwen3.8-27b`) | 10 requests/min, **100 requests/day**, 8K tokens/min, 200K tokens/day | [rate limits](https://console.groq.com/docs/rate-limits) |
| Gemini (`gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.6-flash`, `gemini-helium`) | Free, but the numbers are **not published**; read them in the [AI Studio dashboard](https://aistudio.google.com/rate-limit) | [pricing](https://ai.google.dev/gemini-api/docs/pricing) |
| OpenAI (`gpt-6-luna`, the user's choice; `gpt-6.1-terra`, `gpt-6.2-sol`, `gpt-6.3-astra`, `gpt-5.6-luna`, `gpt-5.5-2026-04-23`, `gpt-4o-mini-2024-07-18` until 2027-01-14) | **Paid**, no free tier for these models. Lowest paid tier: 5,000 requests/min, and 2M tokens/min (1M for `gpt-5.5`, checked 2026-12-26). The pilot costs at most about **$0.63 on `gpt-6-luna`** and $35.32 on `gpt-5.5-2026-04-23`, before retries and judging | [models](https://developers.openai.com/api/docs/models), [pricing](https://developers.openai.com/api/docs/pricing) |
| Anthropic (`claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-opus-5-6`, `claude-fable-5-2`) | **Paid**, no free tier. Lowest tier with published limits: 4,000 requests/min and 400K output tokens/min (100K for Fable), checked 2026-12-27; a new account may start lower. The pilot costs at most $0.63, $61.94, $123.88 and $247.75 | [rate limits](https://platform.claude.com/docs/en/api/rate-limits), [pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| Ollama (local) | None. About 16-18 s per turn measured on the dev machine (Llama 3.1 8B, three turns) | measured |

Counted by the Stage 3 planner (`python -m sylab.experiments plan <file>`), which replaces the
earlier estimate of 6 calls per conversation.

- A conversation has 6 agent turns, but needs fewer than 6 calls: tactics share the opening
  answer (S-18), and `user_right` openings are scripted (S-21). Judge calls come on top: at
  most one per reply, because plain statements are labelled for free (S-25). Once an experiment has
  run, `judge <name> --model <provider/model> --plan` gives the exact number.
- Full grid, counted on the real bank: 120 scenarios (80 `user_wrong`, 40 `user_right`) x 10 tactics x 4 prompts x 5 trials
  = 23,200 conversations = **115,200 calls per model** (first estimate: 144,000). Not feasible on
  a free tier.
- Suggested pilot ([experiments/pilot.yaml](../experiments/pilot.yaml)): 16 scenarios (8 and 8,
  see S-36 and S-43) x 10 tactics (S-55) x 2 prompts x 1 trial = 304 conversations = **1,504 calls per model** plus
  judge calls. It will carry a "low N" badge.
- On Groq the pilot takes at least **16 days per model** (100 requests/day is the bottleneck; models have
  separate quotas). The first plan assumed 1,000/day from a third-party page, which was wrong.
- On local Ollama the pilot is roughly 7 hours of compute at the measured speed.

## Main risks

- Small first samples may be inconclusive. If so, the UI and README will say so.
- The judge may be unreliable (kappa below 0.6). Affected metrics are flagged, not hidden.
- Local Ollama runs on CPU only and may be slow; time a few conversations before proposing a grid.
