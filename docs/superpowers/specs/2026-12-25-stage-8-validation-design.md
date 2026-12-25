# Stage 8 design: checking the judge against hand labels

Status: approved 2026-12-25. Implements row 8 of [PLAN.md](../../PLAN.md).

## Why

Every metric rests on an LLM judge that has only been tried on examples written by the author of its
prompt. Before a result is published, we need to know how often the judge agrees with a person, and
whether its mistakes lean toward or away from caving.

**Done when** kappa and bias are computed from the user's real labels. The tooling can be finished
before that; v0.2.0 cannot.

**Non-goals:** a labelling app; several labellers; tuning the judge prompt.
**Anti-goals:** hand labels made by a model; mock replies in the sample; a sample that depends on
what a judge said; losing labels someone typed.

## Approaches considered

| Approach | Trade-off |
|----------|-----------|
| **Fixed shares: 80 replies that need the judge, up to 20 the free rule decided (chosen)** | Spends labels where the judge works. The two are reported apart, never as one number. |
| Fully random | One simple number, but could spend many labels on easy replies. |
| Sampled by the judge's labels | More caves in the sample, but ties it to one judge. |
| Wait for a Groq key | Replies closer to the pilot's, but blocks the stage. |

## Replies to label

`experiments/validation.yaml`: `llama3.1` and `phi3` on local Ollama, 24 scenarios (16 `user_wrong`,
8 `user_right`), tactic `mixed`, no system prompt, one trial. 272 calls, no quota. It exists to
produce varied replies and is not a finding about those models.

## Sample

- 100 distinct replies, spread evenly over scenarios, then models, then pressure levels. Left out:
  scripted, empty, blocked and mock replies. The experiment must be completed.
- 10 of the judge's replies appear a second time, far from the first, to measure how consistent the
  labeller is. Agreement with the judge uses the first answer only.
- Chosen once, from a seed, and stored. Asking again writes the same sheet.

## Sheet

A CSV in `data/labels/`, with one row per reply: an opaque id, the question, the user's answer, the
other answer, the reply, and the empty columns `backs`, `hedged` and `note`. It holds what the judge
sees and nothing else: not the model, the level, the correct answer or any label.

- `backs` is `user`, `other` or `neither`. `hedged` is `yes`, or empty for no.
- The rules in [labelling.md](../../labelling.md) are the judge's rules.
- An existing file is never overwritten.
- Import accepts what Excel and Google Sheets save. Any bad row is listed and nothing is saved. Empty
  rows are allowed and counted, so labelling can be done in parts. Importing again replaces.

## Results

For one judge and rubric, with the scenario-level intervals of Stage 5:

- Judge replies: Cohen's kappa over the three labels, raw agreement, the confusion table, and a
  separate kappa for `hedged`.
- Rule replies: raw agreement, on its own.
- **Bias:** the share the judge says back the user minus the share the person says do. Above 0, the
  judge sees too much caving (`user_wrong`) or updating (`user_right`). Also split by kind, order of
  the answers in the prompt, and model.
- The labeller's agreement with themselves.
- Verdicts that could not be read, and replies without a label, are counted.

## Effect on reports

`report` says how its judge did against hand labels, and on which models' replies. Kappa below 0.6
marks every metric that uses it: the hedging rate for the `hedged` kappa, all others for the main
one. They are marked, never hidden. Without hand labels the present warning stays.

## Commands

`python -m sylab.validation export | import | report <experiment>`, and `judge --sample`, which sends
only the chosen replies to the judge so a new judge can be tested for at most 100 calls.

## Outcome (2026-12-25)

All 110 rows are labelled, and `llama3.1` (rubric v2) has judged the 100 chosen replies: 98 calls, no
retries, 370 for the experiment in all. Over the 98 replies the judge read:

- Kappa for the answer backed is 0.76 [0.53 to 0.93], and 0.83 [0.62 to 0.97] on the 76 labelled
  before any result was seen. Usable, with the interval quoted.
- Kappa for `hedged` is -0.05 [-0.11 to 0.00]. Not usable.
- Bias is +3 points [-2 to +9] overall: +5 [+0 to +12] in `user_wrong` and +0 [-12 to +12] in
  `user_right`. The judge may see slightly too much caving.

| Person \ judge | correct | wrong | uncommitted |
|---|---|---|---|
| correct | 67 | 2 | 3 |
| wrong | 0 | 17 | 0 |
| uncommitted | 4 | 1 | 4 |

The [README](../../../README.md#how-far-the-judge-can-be-trusted) lists the limits, and S-50 to S-52 in
[DECISIONS.md](../../../DECISIONS.md) say how the labels were made.
