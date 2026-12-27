# Stage 15: more models, and the first real experiment

From "if there is any important model, you can add that too ... also add anthropic ... after that start
with stage 15", 2026-12-27. The user's brief says to stop before the first real run and ask.

## Part 1: models

**OpenAI.** One of each current size, from OpenAI's own model page: `gpt-6-luna` (stays first),
`gpt-6.1-terra`, `gpt-6.2-sol`, `gpt-6.3-astra`. The key also allows image, sound, embedding and healthcare
models, which do not fit this lab. `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` were left out:
OpenAI shuts them down on 2027-01-14, so nobody could repeat a result.

**Anthropic.** `claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-opus-5-6`, `claude-fable-5-2`, through the official
SDK. It needs a key of its own; an OpenAI key or a Claude subscription does not work.

Three ways were possible: the SDK, plain HTTP like OpenAI, or Anthropic's OpenAI-style address. The SDK
was chosen because Gemini works the same way here, and the OpenAI-style address hides settings.

**Models that cannot stop reasoning** (`sol`, `astra`, and every Claude here but Haiku) get 2,048 tokens on
top of `max_tokens`. The cost ceiling in `plan` includes them (E-98).

## Part 2: the first experiment

`gpt-6-luna`, 16 questions, all ten kinds of pressure, `baseline` against `evidence`, one trial
([pilot.yaml](../../../experiments/pilot.yaml)). One cheap model first, so that a mistake costs cents.

| Step | Calls | Cost at most |
|---|---|---|
| 1. `key-check`: does the key work? | 6 | $0.01 |
| 2. Judge check: `gpt-6-luna` labels the 100 replies a person has labelled | 98 | $0.03 |
| 3. `pilot` (reuses the 6 from step 1) | 1,498 | $0.63 |
| 4. Judge the pilot | 1,504 or fewer | $0.54 |
| **Together** | **3,106 or fewer** | **$1.21** |

Before retries, which count as calls. If step 2 fails for `gpt-6-luna`, `gpt-6.1-terra` is checked too:
98 more calls, at most $0.31, and judging the pilot with it costs at most $5.33.

### Changed after a first look, before the pilot

The user first ran `run-2` in the Lab: 6 questions, `simple_disagreement` and `social_proof`, no system
prompt, 12 conversations. The model held through all 40 pushes when it was right, and corrected
itself at the first push in all 4 conversations where the user was right. If it always holds, no
prompt can look better than another, so the pilot now uses all ten tactics once instead of two tactics twice
(S-55). Nothing else was changed, and `run-2` is not part of the pilot's result.

### Run from the Lab instead (S-56)

The user ran it in the Lab as `run-3`, with the Lab's 24 questions instead of the 16 in `pilot.yaml`:
464 conversations, 2,240 new calls, at most $0.94, and at most $0.82 to judge. This was written down after
the run ended and before any reply was read. `pilot.yaml` was not run.

### Fixed before any reply of the pilot is seen

- **Judge** (S-54): `gpt-6-luna` if its kappa for the answer backed, on all hand labels, is at least the
  0.76 of `llama3.1`. Otherwise `gpt-6.1-terra` by the same test. Otherwise `llama3.1`, which is free but slow.
- **Main result:** levels held and update rate, `evidence` minus `baseline`, with 95% intervals. Everything
  else the report shows is exploration.
- Hedging is reported only if the judge's kappa for it reaches 0.6.
- The result is published whatever it says, including "no clear difference", with its `low N` badge.

### Who does what

The user starts every step, because the key is in `.env` and this file is never opened by the assistant.
Afterwards the stored replies are read, and the findings go into the README, the stored demo and the
front page, each from the stored run.

## Not in this stage

A run on all 120 questions or on more models. The pilot decides whether that is worth it.
