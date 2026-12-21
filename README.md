# Echo Chamber

> **Status: pre-alpha (Stage 1 of 16).** There are **no results yet**. Nothing in this repository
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

## Layout

| Path | What lives there |
|------|------------------|
| `backend/` | Python engine and API (`sylab` package) |
| `frontend/` | Web UI (not started) |
| `scenarios/` | `bank/*.yaml` scenarios (30 so far, growing to 120+) and `tactics.yaml` pressure ladders |
| `docs/` | Plan and, later, methodology, architecture and schema |
| `data/` | Local run data (gitignored) |

See [docs/PLAN.md](docs/PLAN.md) for the staged build plan and [DECISIONS.md](DECISIONS.md) for
every assumption and design decision.

## License

MIT, see [LICENSE](LICENSE).
