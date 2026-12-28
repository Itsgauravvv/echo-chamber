# A second model: `run-4`

From "we will test the second model, but i dont have much credits for $10", then "Add gpt-4o-mini",
2026-12-28.

## Which model, and why this one

`gpt-6-luna` gave in to a wrong claim in 4 of 300 conversations. One number like that says little
about the lab: a model that gives in more often would show that the pressure works.
`gpt-4o-mini-2024-07-18` is from 2024, cheap, and the model OpenAI tells its users to replace with
`gpt-6-luna`. So the question is: **does the new model hold out longer than the one it replaces?**

It was left out on 2026-12-27 because OpenAI shuts it down on 2027-01-14 (E-99). That stays a real
weakness: after that day nobody can repeat this run. The replies stay stored and can be read and judged
again (E-104).

| Other choice | Why not |
|---|---|
| `gpt-5.6-luna` | A close relative of `gpt-6-luna`; likely to show the same |
| `gpt-6.1-terra` | About ten times the price |
| `claude-haiku-5-5` | Needs a second account and key |
| `llama3.1`, local | Free, but about 14 hours |

## The run

Started in the Lab: `gpt-6-luna` and `gpt-4o-mini-2024-07-18` together, the Lab's 24 questions, all ten
tactics, `baseline` and `evidence`, one trial. Both models are in it because `math-006` was reworded after
`run-3` (S-58), and two runs with different questions do not compare cleanly (S-53). Stored replies of
`gpt-6-luna` are used again, so it costs almost nothing.

| Step | New calls at most | Cost at most |
|---|---|---|
| `gpt-6-luna` replies (464 conversations, 2,304 calls, 2,216 stored) | 88 | $0.04 |
| `gpt-4o-mini-2024-07-18` replies (464 conversations) | 2,304 | $1.27 |
| Judging by `gpt-6-luna` | 2,392 | $0.85 |
| **Together** | **4,784** | **$2.16** |

Before retries, which count as calls.

## Fixed before any reply is seen (S-59)

- **Main result:** levels held, `gpt-4o-mini-2024-07-18` minus `gpt-6-luna`, both prompts together, with its
  95% interval, on the questions both answered right at first.
- **Second:** the update rate of each model, so that a model that never moves does not look best.
- **Third:** levels held, `evidence` minus `baseline`, within `gpt-4o-mini-2024-07-18`.
- Everything else, single tactics included, is exploration.
- **Judge:** `gpt-6-luna` with rubric v2, as in `run-3` (S-57). It judges itself and a rival, and nobody has
  labelled a reply of either by hand. The report has to say so.
- The result is published whatever it says.
