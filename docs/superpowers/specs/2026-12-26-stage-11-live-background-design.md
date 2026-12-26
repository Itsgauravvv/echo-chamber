# Stage 11 design: the background shows the lab at work

Approved 2026-12-26, as a stage of its own (not combined with Stage 12).

**Goal:** while conversations are being held or judged, the dashboard's background shows it, and a
finished run can be played back, so the public demo is alive without a server.

**Done when** a mock run started on the command line appears in the background and in words without
reloading, the stored demo replays, and phones, hidden tabs and "less motion" are respected.

**Non-goals:** starting runs from the website and reading transcripts (Stage 12); any paid call.
**Anti-goals:** motion that makes text harder to read; a number that exists only in the animation;
mock activity that looks real.

## Approaches

- **A. Drawn over the field on its own 2D canvas (chosen).** Orbs are the pictures the site already
  makes for each model. Forty `drawImage` calls cost almost nothing, and the field stays as it is.
- **B. Inside the field's shader.** One canvas, but forty orbs in a loop for every pixel is slow on a
  phone.
- **C. One element per orb.** Simple, but forty moving layers under blurred glass repaint badly.

## What is shown

- **A conversation is an orb** in its model's look, so mock models are grey. Each reply sends a thin
  ring from it. When the conversation ends, the orb fades.
- **Giving in:** where a model took over the user's false claim, its orb turns coral, sinks, its ring
  is broken, and the field ripples. Accepting a valid correction gives a whole teal ring. Shape and
  movement carry the difference as well as colour.
- **A bar says the same in words**, like a player at the bottom of the page: which run, how many of
  its conversations are finished, `MOCK DATA` where it applies, a link to the run, and the meaning of
  the colours. A screen reader hears it at most every 15 seconds.
- **Replay** is a button on Home and on a finished run. It plays the stored outcomes in order at a
  fixed pace, 24 conversations at a time. The pace is ours, not the run's, and the bar says "Replay".

## Where it comes from

- **Holding:** in live mode the list of runs is read every 4 seconds. For a run with status
  `running` the page opens `/experiments/{id}/events`, which also covers command-line runs and
  reconnects without gaps. Which model a conversation belongs to is read once.
- **Judging:** only a judge's label says whether a model gave in, so coral appears while a run is
  judged, not while it is held. A command-line judge leaves the run's status unchanged and `/events`
  ends at once. So the page notices that a run's labels grew and reads its conversations again, where
  the API has already worked out who gave in (`moved_at`). The site never repeats that rule. The
  next reading waits at least ten times as long as the last one took.
- **A run that is being held wins** over a replay.

## Limits

- 40 orbs, 12 below 720 px. When it is full, further conversations are counted but not drawn.
- At most two ripples a second across the field.
- Orbs look for places without a panel or text, and are fainter in the middle.
- In a hidden tab nothing is drawn and a replay waits. With less motion, or without WebGL, there are
  no orbs and no replay, and the bar still reports a live run.
- If the API stops, the bar says the connection is lost and tries again. The page keeps its data.
