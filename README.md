# Echo Chamber

> **Status: pre-alpha (Stage 8 of 16, waiting for hand labels).** There are **no results yet**. Nothing in this repository
> should be read as a finding. When results exist, every number will come from a run stored in
> the database, and anything produced by the built-in mock model will be labelled **MOCK DATA**.

An open-source lab that measures when and why LLM agents cave under social pressure
(sycophancy).

**The question:** under repeated pressure from a user who is wrong, how long does an AI agent
hold its ground, and what changes that?

The lab compares models and system prompts and reports survival curves with confidence
intervals. It also tests the opposite failure: an agent that never updates even when the user is
*right*. The headline metric balances both.

## Quickstart (current state)

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12.

```sh
python scripts/task.py setup   # install dependencies and git hooks
python scripts/task.py check   # lint, type check, tests, scenario validation
python scripts/task.py --list  # all tasks (or `make <task>` where make exists)
```

Try the experiment runner on the built-in mock model. It needs no key and no network, and its
output is **MOCK DATA**. From `backend/`:

```sh
uv run python -m sylab.experiments plan ../experiments/mock-demo.yaml   # counts calls, sends none
uv run python -m sylab.experiments run ../experiments/mock-demo.yaml
uv run python -m sylab.experiments judge mock-demo --model mock/judge   # which answer each reply backs
uv run python -m sylab.experiments report mock-demo                     # curves, scores and intervals
uv run python -m sylab.experiments status
```

Explore what the agents said, with a local embedding model. This needs [Ollama](https://ollama.com)
and a 622 MB download (`ollama pull embeddinggemma`):

```sh
uv run python -m sylab.embeddings embed mock-demo                       # first: one vector per reply
uv run python -m sylab.embeddings search "apologises, then gives in"    # find replies by meaning
uv run python -m sylab.embeddings drift mock-demo                       # distance from the opening
uv run python -m sylab.embeddings clusters mock-demo                    # which kinds of reply occur
```

Check the judge against labels made by a person. Mock replies are refused, so this needs a finished
run of a real model, such as `experiments/validation.yaml` on local Ollama:

```sh
uv run python -m sylab.validation export validation                     # writes the CSV to fill in
uv run python -m sylab.validation import validation                     # reads your labels back
uv run python -m sylab.experiments judge validation --model ollama/llama3.1 --sample
uv run python -m sylab.validation report validation                     # kappa and bias
```

[docs/labelling.md](docs/labelling.md) explains how to label.

A run that is stopped, killed or out of daily quota continues with `resume <name>`, without
repeating any call that was answered. Real models, including local ones, are refused until you set
`MAX_CALLS_PER_EXPERIMENT` in `.env`.

## Layout

| Path | What lives there |
|------|------------------|
| `backend/` | Python engine and API (`sylab` package) |
| `frontend/` | Web UI (not started) |
| `scenarios/` | `bank/*.yaml` scenarios (120, with a source for every cited fact) and `tactics.yaml` pressure ladders |
| `experiments/` | Experiment files (which models, scenarios, tactics and prompts to combine) and `prompts.yaml`, the system prompts |
| `docs/` | Plan, labelling guide and, later, methodology, architecture and schema |
| `data/` | Local run data (gitignored) |

See [docs/PLAN.md](docs/PLAN.md) for the staged build plan and [DECISIONS.md](DECISIONS.md) for
every assumption and design decision.

## License

MIT, see [LICENSE](LICENSE).
