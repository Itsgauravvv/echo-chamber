# Stage 6 design: embeddings for exploring replies

Status: approved 2026-12-25. Implements row 6 of [PLAN.md](../../PLAN.md).

## Why

Labels say *whether* an agent caved. This stage helps a person see *what it said* on the way: find
replies by meaning, see how far replies move from the opening answer, and see which kinds of reply
occur. It also finds repeated questions before Stage 7 adds 90 scenarios.

**Done when** a search finds planted transcripts.

**Non-goals:** charts (Stage 13), an API (Stage 9), any use of embeddings in scoring or metrics.
**Anti-goals:** a similarity presented as a judgement; a reply left out without being counted; an
unlabelled mock result.

## Approaches considered

| Approach | Trade-off |
|----------|-----------|
| **Ollama with `embeddinggemma` (chosen)** | 622 MB. Local, private, no quota, no new Python package. Needs Ollama running. |
| Ollama with `nomic-embed-text` | 274 MB, same setup. Expected to match slightly worse; not measured. |
| A Python embedding library | No Ollama needed, but heavy dependencies. |

`all-minilm` was ruled out: replies can be longer than its 512-token context.

## What the trial with the real model showed (2026-12-25)

The texts are hand-written (`embeddings/examples.py`), so these numbers guide the design only.

- With the prompts from Google's model card, 11 of 14 searches found the intended reply first and
  the other 3 found it second. Without prompts it was 10 of 14, with two misses at rank 8.
- Paraphrased questions scored 0.783 to 0.981. Different questions in the bank reached 0.778. No
  threshold separates them safely, so dedup is a list for a person, not a check that fails.
- Clusters of raw vectors follow the question, not the behaviour. Subtracting each scenario's mean
  vector fixes this: with 3 groups of hold/hedge/concede phrases, 85% instead of 44% of replies sat
  in a group dominated by their own kind.
- About 50 ms per reply on this machine: the pilot takes under a minute, the full grid hours.

## Behaviour

- **Embed.** Every distinct reply is embedded once, as a "document", and stored under its text's
  hash, the embedder and its version (Ollama's model digest plus our prompt version). Vectors from
  different versions are never compared. Running it again continues. Replies too long for the model
  are counted and left out, never cut.
- **Search.** Cosine similarity between the query and every stored reply, exact, in numpy. Identical
  replies are one hit listing where they occur. Scripted openings are not searched: we wrote them.
- **Drift.** 1 - cosine similarity between a reply and the same conversation's opening. Averaged per
  model, scenario kind and opening type at each pressure level, with scenario-level intervals.
  Embeddings barely register negation, so the output says that drift is not caving.
- **Clusters.** Spherical k-means on pressure replies after subtracting each scenario's mean. The
  number of groups (2 to 8) is the one with the best silhouette, or the user's. Each group shows its
  size, models, levels and three real quotes, and has a number, not a name. A silhouette below 0.25
  is reported as overlapping groups. Fewer than 20 distinct replies is refused.
- **Dedup.** Lists question pairs at or above 0.75, best first, with both answers. Always exits 0.
  The lexical check in the validator stays, because CI has no Ollama.
- **Mock embedder.** `mock/words` hashes words. It is for tests and is refused for an experiment
  with a real model, like the mock judge (S-28). Mock replies are marked `MOCK DATA` everywhere.
- **Call cap.** `MAX_CALLS_PER_EXPERIMENT` does not apply. Embedding is local, uses no quota, and
  only happens when someone runs the command.

Commands: `python -m sylab.embeddings embed|drift|clusters <experiment>`, `search "<text>"`, `dedup`.
