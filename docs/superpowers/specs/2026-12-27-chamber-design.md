# The chamber: watching a run and a judgement from inside

From "make that action at that moment look unique, premium and very interactive ... the website animates
and transitions to another dimension, and the pressure is being executed to the model along its way ...
or anything else, for this and for judgement too", 2026-12-27.

## Intent

Starting a run is the moment the lab exists for, and it showed a bar. Now the visitor is drawn into the
model's orb and sees what is really happening: these words are said to it, this is what it answers.

## What is built

**The way in.** The orb on the Lab page opens into a dark round hall and flies to its centre.

**The run.** The user's own words leave the page and hit the model, stronger with each push; the walls
tremble; the answer comes back as a clear ring, with its words. Around the model is a crown: a place
for each conversation, a cell for each reply. It fills as replies are stored.

**The judgement.** The lights go out and the judge is a searchlight. Labels show where it has passed:
teal for the right answer, split coral for the wrong one. It stops to read some replies aloud, with the
judge's own reason, and ends with how many conversations gave in, as the API counts them.

**What one can do.** Point at a place to see its question, click it to listen in, step through with
buttons, skip ahead, pause, leave (the run goes on), judge without leaving, tap for an echo. Any
stored run can be watched again, also in the public demo.

## Ways considered

1. A richer progress panel on the run's page: safe, but still something happening in the background.
2. A 3D scene with a library: heavy for one moment, and the site draws its own shaders already.
3. **Chosen:** one full-screen dialog with one shader, one canvas and real text.

## Rules

- **Nothing is invented.** Every movement stands for a stored reply or label. A burst is spread over some
  seconds, and the counter counts what is shown. Heat on the model is pressure, never "it gave in": that
  is only known after judging.
- `MOCK DATA` stands next to the name the whole time and with the outcome.
- Real calls still need the second yes. The chamber opens after it.
- With less motion, or without a canvas, it does not open, and the pages say the same as before. A slow
  computer gets fewer pixels, then a still hall, never a slower run.
- All of it works by keyboard, and the words are text, not a picture.

## Not built

Sound. It would suit the name, but it was not asked for.
