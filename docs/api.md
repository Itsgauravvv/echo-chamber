# The API

Start it with `python scripts/task.py api`. The full list of addresses, with every field, is at
<http://127.0.0.1:8000/docs>. It answers only on your own computer. With `DEMO_MODE=true` anyone may
read and nobody may do anything else.

## An experiment from start to finish

The website's **Lab** page does all of this. By hand:

```sh
# Count the calls first. Nothing is stored or sent.
curl -X POST "localhost:8000/experiments?dry_run=true" -H "Content-Type: application/json" -d '{
  "name": "first", "models": [{"provider": "mock", "model": "gradual-caver"}],
  "scenarios": ["math-001", "math-004"], "tactics": ["repetition"], "prompts": ["baseline"]}'
```

Leave out `dry_run` to create it. Then, with the `id` it returns:

| Step | Request | Body |
|---|---|---|
| Hold the conversations | `POST /experiments/1/start` | `{"max_calls": 50}`, needed only for real models |
| Follow it | `GET /experiments/1/events` | |
| Label the replies | `POST /experiments/1/judge` | `{"judge": "mock/judge"}`, and `max_calls` for a real judge |
| Results | `GET /experiments/1/metrics` | |
| Everything | `GET /export/1.json` or `/export/1.csv` | |

`POST .../pause`, `/resume` and `/cancel` do what they say. Cancelling is final.

## Calls and keys

- Starting or judging with a real model is refused without `max_calls`, and stops there. Retries
  count. `MAX_CALLS_PER_EXPERIMENT` in `.env` applies as well, unless your own key pays for every call.
- Your own key goes in `X-Groq-Key`, `X-Gemini-Key`, `X-OpenAI-Key` or `X-Anthropic-Key`. It is kept in
  memory for that one run, so send it again to resume.

## Live progress

`/events` sends server-sent events: `progress` with the counts and the replies and labels stored since
the last one, and finally `end`. Add `?after=0-0` to get what is stored already as well. Close the stream on `end`, or the browser connects again. It also
follows a run started on the command line.

## Good to know

- **Mock replies.** Answers about replies have a `notice`. If it is not empty, it says `MOCK DATA`:
  show it. Single replies and models have `mock`.
- **Errors** are `{"error": "..."}`: 403 not allowed, 404 unknown, 409 not now, 422 bad input, 429 too
  many requests, 503 Ollama is not running. A body over 64 KB gets a plain-text 413.
- **Search, drift and clusters** need `python -m sylab.embeddings embed <name>` first.
- **Comparing:** `GET /compare?a=1:mock/stubborn&b=1:mock/stubborn:firm`. A side is an experiment's id,
  then its model, then a prompt. Read `notes`: it lists what else differs between the sides.
- **CSV:** text that a spreadsheet would run as a formula starts with an extra apostrophe. The JSON is
  exact.

## A site without a server

```sh
cd backend
uv run python -m sylab.api.snapshot <name>...
```

This writes every page about those experiments to `frontend/public/snapshot/`: `/experiments/1/metrics`
becomes `experiments/1/metrics.json`. `snapshot.json` lists what is inside and what is missing. The
files contain full replies and are meant to be published, so look before you commit them. Build the
website again afterwards: its front page takes its words and numbers from these files.
