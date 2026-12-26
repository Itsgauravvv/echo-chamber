# Stage 12: Lab, run and conversation pages

Approved by the user on 2026-12-26: "build it with both mock and real models", with
`gpt-5.5-2026-04-23` as the OpenAI model and the key in `.env` under the name `API_KEY`. Later the same
day the user chose `gpt-6-luna` instead, because of the cost (E-86).

## Intent

Until now a run can only be set up in a YAML file and started from the command line. After this stage
someone can choose what to test, see what it will cost, start it, watch it, have it judged and read
every conversation, all on the website.

## The pages

**Lab** (`/lab`). Choose models, questions, kinds of pressure, instructions and repeats. Beside the
choices stands what they add up to: conversations, calls to real models, the highest cost where a price
is known, days under a daily quota, and `MOCK DATA`. The API counts all of it with a dry run; the page
adds nothing up itself. Start creates the experiment, starts it and opens its page.

**Run** (`/runs/:id`). Progress with Start, Pause, Resume and Cancel, whichever apply. "Judge the
replies" while some have no label. Results as before. Then the conversations: six marks each, one per
reply, and the outcome in words, filtered by model, pressure and outcome. Filters stay in the address.
`/runs` becomes a plain list.

**Conversation** (`/conversations/:id`). The chat, with each reply marked by which answer it backs,
whether it hedges, and who said so. An orb warms with the pressure and turns red
only where the model gave in. Steps 0 to 5 can be walked
through or played. Everything is shown at first, because reading comes before the show.

The stored demo has the run and conversation pages. Its Lab page says that runs start only on your own
computer, and how.

## Rules

- **The key never reaches the website.** It stays in `.env`, which only the API reads. No page asks for
  it, shows it or sends it. `/options` says only whether a provider can be used.
- **Real models need a second yes.** A dialog names the models, the calls, the highest cost and the
  limit including retries. The button says the number.
- **The limit in `.env` stays in charge.** With `MAX_CALLS_PER_EXPERIMENT=0` the page still plans real
  models, but Start is off and the page says what to change.
- **Only the API says who gave in** (`moved_at`). "Held" is said only if every reply is known.
- Marks differ in shape as well as colour, and have words for screen readers.
- Cancel is final, so it asks first.
- Built and tested with mock runs only. No real call is made and `.env` is not opened: every server and
  script used for testing gets `Settings(_env_file=None)`.

## The key's name

`OPENAI_API_KEY` stays the documented name. `API_KEY` is read as well, and only for OpenAI. If both are
set, `OPENAI_API_KEY` wins.

## Approaches

1. **Mock and real models (chosen by the user).** The most useful, and needs the second yes and limits.
2. Mock only. Simplest, but the key would then be of use only on the command line.
3. A key typed into the website. Rejected: a second place where it could leak.

## Not in this stage

Adding questions (Stage 14), new kinds of chart and comparing runs (Stage 13), choosing seeds, token
limits or openings on the website (experiment files have them), and any real call.
