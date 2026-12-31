# How the parts fit together

A Python package (`backend/src/sylab`) runs the experiments, a SQLite file keeps everything, and a
website shows it. The website works without the rest, on files written beforehand.

```mermaid
flowchart LR
  yaml["scenarios/*.yaml<br>experiments/*.yaml"] --> plan["planner<br>counts the calls"]
  plan --> run["runner<br>holds conversations"]
  run <--> client["LLMClient<br>cache, budget, rate limit, retries"]
  client <--> models["Gemini, Groq, OpenAI, Anthropic,<br>Ollama, mock"]
  run --> db[("SQLite")]
  db --> score["scoring<br>fixed rule, then a judge"]
  score --> db
  score <--> client
  db --> metrics["metrics<br>curves and intervals"]
  metrics --> api["API<br>this computer only"]
  metrics --> report["report on the command line"]
  api --> site["website"]
  api --> files["snapshot<br>stored answers of the API"]
  files --> site
```

## From a question to a number

1. **Plan.** An experiment names models, questions, kinds of pressure and system prompts. The planner
   turns them into conversations and counts the calls. It sends nothing.
2. **Store.** Creating the experiment copies its questions and all pressure messages into the database.
   Later edits to the YAML files never change a run.
3. **Run.** Each reply is saved in the same transaction as the state of its conversation. A run that is
   stopped or killed goes on from there, and no answered call is sent again.
4. **Judge.** A fixed rule labels plain statements. A second model labels the rest. Labels carry the
   judge's name and the version of its instructions, so different ones are never mixed.
5. **Measure.** Labels become one outcome per conversation, and outcomes become estimates with intervals.
   [methodology.md](methodology.md) defines them.

## Every call goes one way

`LLMClient.complete()`: settings the model takes → stored reply, if there is one → call budget → rate limit
→ log of attempts → one attempt by the provider. A failed attempt goes through the budget and the limit
again. Two rules follow from this:

- The trial number is part of the key under which a reply is stored, but is never sent. Otherwise ten
  repeats would be one reply counted ten times.
- A daily limit stops the run instead of retrying. It can be resumed the next day.

## The database

SQLite, one file, changed only through migrations (`sylab/db/migrations`). No table may hold a key.

| Table | One row is |
|---|---|
| `experiments` | an experiment, its settings and its state |
| `experiment_scenarios` | a question as it was when the experiment was created |
| `custom_scenarios` | a question added on the website |
| `conversations` | one model, question, kind of pressure, prompt and trial, with the messages it will get |
| `turns` | one message and its reply, marked if we wrote it or the mock model did |
| `labels` | which answer a reply backs, by one judge under one version of its instructions |
| `hand_labels` | a reply chosen for a person to label, and their label |
| `embeddings` | the vector of one reply text |
| `llm_calls_cache` | a stored reply, so that the same request is never paid for twice |
| `llm_attempts` | one request sent to a provider, successful or not |

## The website

Two pages built by Vite: the front page (plain TypeScript) and the dashboard under `/app/` (React). Its
source of data is chosen when it opens:

- On `localhost` it looks for the API on this computer, and can then start runs.
- Anywhere else, and if no API answers, it reads the files in `frontend/public/snapshot/`. They are the
  API's own answers, so both ways show the same pages.

The front page takes its words and numbers from those files while it is built.

## Who may do what

The API has no accounts, so it answers only requests from and addressed to the computer it runs on. With
`DEMO_MODE=true` anyone may read and nobody may change anything. [deploy.md](deploy.md) says what follows
for hosting.
