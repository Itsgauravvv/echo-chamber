# Build plan

Staged build of Echo Chamber. Each stage ends with small Conventional Commits, passing lint and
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
| 9 | FastAPI, SSE, bring-your-own-key, snapshot exporter | API tests pass on mock; keys never reach logs or the database | v0.3.0 |
| 10 | Frontend foundation: themes, fonts, navigation, demo loader | Runs as a static site with no backend | |
| 11 | Floating background engine with pressure coupling | Mobile caps, tab pause and reduced-motion fallback work | |
| 12 | Lab, runs, run detail, conversation pages | A mock run can be launched and explored | |
| 13 | Signature visuals: String, halos, gauge, weather map, drift ribbon, compare | Each has a table view and keyboard access | |
| 14 | Hero, method, scenarios, accessibility and responsive pass | AA contrast in both themes; Lighthouse targets measured | v0.4.0 |
| 15 | First real experiment (needs the user's go on the call count) | Findings in UI and README come from stored runs | |
| 16 | Docker, deploy docs, screenshots, GIF, final README (needs approval before any deploy) | Container builds and the smoke test passes | v1.0.0 |

## When the user is needed

| Stage | Need | Blocks? |
|-------|------|---------|
| 2 | Gemini and/or Groq API key | No: continue on Mock and Ollama |
| 8 | Hand labels for 100 turns in a CSV | Yes for v0.2.0; Stages 9-14 may continue meanwhile |
| 15 | A "go" on the exact planned API call count | Yes |
| 16 | Docker Desktop running; explicit approval before deploying anything | Yes |

## Quota arithmetic (to be re-checked against official docs in Stage 2)

- A conversation has 6 agent turns, so 6 calls, plus judge calls where the programmatic checker
  cannot decide.
- Full grid: 120 scenarios x 10 tactics x 4 prompts x 5 trials = 24,000 conversations =
  **144,000 calls per model**. Not feasible on a free tier.
- Suggested pilot: 12 scenarios x 2 tactics x 2 prompts x 2 trials = 96 conversations =
  **576 calls per model** plus judge calls. It will carry a "low N" badge.
- Free-tier daily token caps, not request caps, are likely to be the bottleneck. The numbers will
  be confirmed from provider docs before the user is asked for a "go".

## Main risks

- Small first samples may be inconclusive. If so, the UI and README will say so.
- The judge may be unreliable (kappa below 0.6). Affected metrics are flagged, not hidden.
- Local Ollama runs on CPU only and may be slow; time a few conversations before proposing a grid.
