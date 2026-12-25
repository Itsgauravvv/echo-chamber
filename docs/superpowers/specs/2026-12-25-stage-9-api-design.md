# Stage 9 design: the API and the static snapshot

Approved 2026-12-25, with option A below.

**Goal:** everything the command line does with experiments, over HTTP, so the website of Stages
10-14 can start runs and show results. The same data can be written to files, so a demo site works
with no server.

**Done when** API tests pass on the mock model, and a planted key appears in no log, response or
database file.

**Non-goals:** the website; public hosting (Stage 16); accounts; embedding replies over HTTP; the
LLM adversary.
**Anti-goals:** a call nobody agreed to; a stored key; mock numbers that look real; an API answer
that differs from the command line or the snapshot.

## Approaches: what may a stranger do on a public copy?

- **A. Look only (chosen).** `DEMO_MODE=true` refuses everything but reading. Nothing to abuse and
  no strangers' keys, but running needs an installed copy.
- **B. Run with their own key.** Anyone could try it, but we would hold strangers' keys and
  transcripts, and need private runs and clean-up. It can be added in Stage 16.

## Two modes

| | Default: your own computer | `DEMO_MODE=true` |
|---|---|---|
| Who can reach it | Requests addressed to `localhost`, `127.0.0.1` or `[::1]` | Anyone |
| Reading | Yes | Yes |
| Everything else | Yes, from the same address or `CORS_ALLOWED_ORIGINS` | 403 |

Checking the Host and Origin headers matters even locally: any website open in the browser can send
requests to `localhost`.

Both: a body of at most 64 KB, a request limit per address, JSON logs without query strings,
headers or bodies.

## Endpoints

| Method and path | Does |
|---|---|
| `GET /health`, `GET /options` | Version and mode; the models, tactics, prompts and providers to choose from |
| `GET /experiments`, `GET /experiments/{id}` | List and detail |
| `POST /experiments[?dry_run=true]` | Create, or only plan |
| `POST /experiments/{id}/plan` | Calls still needed |
| `POST /experiments/{id}/start`, `/resume` | Hold the conversations. Body: `max_calls` |
| `POST /experiments/{id}/judge` | Label the replies. Body: `judge`, `max_calls`, `dry_run` |
| `POST /experiments/{id}/pause`, `/cancel` | Stop; a cancelled experiment cannot be resumed |
| `GET /experiments/{id}/events` | Live progress (server-sent events) |
| `GET /experiments/{id}/conversations`, `GET /conversations/{id}` | Transcripts with labels |
| `GET /experiments/{id}/metrics`, `/drift`, `/clusters` | Reports |
| `GET /compare?a=&b=` | Two sides, paired by scenario. A side is `id`, or `id:provider/model[:prompt]` |
| `GET /scenarios`, `POST /scenarios[?dry_run=true]` | The bank and added scenarios; add one |
| `GET /search?q=` | Replies by meaning |
| `GET /judge/validation` | Every judge against the hand labels |
| `GET /export/{id}.json`, `.csv` | Everything about one experiment |

## Rules

- **Calls.** Starting or judging says how many real calls it needs. If that is not 0, the request
  must carry `max_calls`, and the run stops there. `MAX_CALLS_PER_EXPERIMENT` still applies unless
  the caller's own key pays for every real call.
- **Keys.** `X-Groq-Key`, `X-Gemini-Key` or `X-OpenAI-Key`, for one run, in memory only. Resuming
  needs it again. There is none for `openai_compat`, whose address is the server's setting.
- **One job at a time**, under the same lock as the command line. It runs in its own thread, so the
  API stays responsive. Stopping the server pauses it.
- **Progress** is read from the database, so runs started on the command line show up too.
- **Mock.** Every response about replies has `mock`, and everything resting on mock replies carries
  the words `MOCK DATA`.
- **Added scenarios** pass the bank's checks and live in their own table with ids from 900. `all`
  never includes them. Short answers are given as phrases, not regular expressions, so none from
  outside is ever run. The expression checker gets limits on memory first.
- **Errors** are `{"error": ...}` and never repeat the input.

## Snapshot

`python -m sylab.api.snapshot <name>...` asks the API itself for each page and stores it under the
same path plus `.json`, so the site only changes its base address. Only named experiments are
included. It refuses to write anything that looks like a key, or over a folder it did not make.
