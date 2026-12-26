# Stage 13: Signature visuals

From the user's brief (part "Signature data visuals"), started on "proceed with stage 13", 2026-12-26.

## Intent

Someone who opens a run should *see* where models bend, not only read a table. Every picture shows
stored data, has the exact numbers beside it, a table, and works from the keyboard.

## The visuals

| Visual | Where | What it shows |
|---|---|---|
| **String** | Conversation, over the chat | Six beads, one per reply, on a taut string. It trembles more with each push, sags where replies hedge, and snaps at the push where the API says the model gave in. It is also a scrubber. |
| **Halo** | Conversation, around each reply | Which answer the reply backs. Broken if it hedges. |
| **Gauge** | Conversation, around the orb | The pressure level, 0 to 5. |
| **String bundle** | Run | One strand per conversation. A strand drops where that conversation gave in, so what is left standing is the holding curve. |
| **Weather map** | Run | Models by kinds of pressure. The more a model gives in, the heavier the cloud. A second view shows accepted corrections. |
| **Drift ribbon** | Run | How far replies move from the first answer, as a ribbon as wide as its interval. |
| **Compare** | `/compare` | Two models, prompts or runs, paired by question: a verdict in words, the difference with its interval as a mist, both curves, and what else differs. |

## Where this departs from the brief

- **Halos show a side, not a confidence.** The judge gives no confidence (S-24), and a made-up one would
  be a fabricated result. The judge's reason stands under each reply instead of in a tooltip.
- **No mist on the curves.** There is no interval per point (E-76). It is drawn where intervals exist.
- **Drift is per run, not per conversation.** Averages have intervals; one conversation's distances would
  look like a finding. The warning that drift is not caving stays beside it (S-37).
- Weather numbers are printed on the map, not only on hover, so that touch and print have them.

## Rules

- Only the API decides who gave in. Percentages come from its report, not from counting strands.
- More than 160 strands are thinned evenly, and the page says so.
- With less motion everything is drawn once, at rest. Hidden tabs and pictures off screen do not animate.
- Red means a wrong answer or giving in, never pressure. Pressure is shown in the text colour.
- The demo compares what its stored report holds: whole models of one run. A live lab compares anything.

## Not in this stage

Clusters and search by meaning on the run page, and "replay this tactic on another model" from the brief.
