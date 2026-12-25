# Stage 6 Embeddings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Search, drift, clusters and scenario dedup on local embeddings.

**Architecture:** `sylab/embeddings`: `embedder` (Ollama and mock) and `store` (vectors in SQLite)
feed `corpus` (stored replies), which `search`, `drift` and `clusters` read. `dedup` needs only the
embedder. `cli` ties them together.

**Tech Stack:** Python 3.12, numpy, httpx, SQLAlchemy 2. No new dependency.

**Spec:** [2026-12-25-stage-6-embeddings-design.md](../specs/2026-12-25-stage-6-embeddings-design.md)

## Global Constraints

- CI has no Ollama: `OllamaEmbedder` is tested against `httpx.MockTransport`, the rest on `mock/words`.
- Dedup threshold 0.75; groups 2 to 8; at least 20 distinct replies to group; silhouette note below 0.25.
- Every reply left out is counted and shown. Mock results are marked `MOCK DATA`.
- mypy strict, ruff clean, warnings are errors, Conventional Commits. No push.

## Review Focus

- Ollama not running, or the model not pulled: one readable line, not a traceback (Tasks 1, 4).
- One over-long reply in a batch: the others are still stored, the long one is counted (Task 2).
- Search, drift or clusters before `embed`: says to run it (Task 4).
- A model that always says the same thing: clusters explain, no crash (Task 3).
- The model is pulled again in another version: old vectors are not mixed in (Task 2).

---

### Task 1: Embedders

**Files:** Create `sylab/embeddings/{__init__,embedder,examples}.py`; test `tests/embeddings/test_embedder.py`.

**Produces:** `Vectors = NDArray[np.float32]`; `Task = Literal["document", "query", "similarity"]`; `EmbedError`, `TooLongError(EmbedError)`; protocol `Embedder` with `name: str`, `is_mock: bool`, `version() -> str`, `embed(texts: Sequence[str], task: Task) -> Vectors` (unit rows), `close()`; `OllamaEmbedder(model, base_url, *, transport=None)`; `WordEmbedder()`; `open_embedder(name: str, settings: Settings) -> Iterator[Embedder]` (context manager); `DEFAULT = "ollama/embeddinggemma"`.

- [ ] Tests: the exact prompt per task; `truncate` is false; HTTP 400 "exceeds the context length" is `TooLongError`; 404, a missing tag and a refused connection each name the fix; the version contains the digest; unknown names are refused; the mock is deterministic, unit length and closer for shared words.
- [ ] Implement, test, commit.

### Task 2: Vector storage and corpus

**Files:** Modify `db/models.py`; create migration `0003`, `sylab/embeddings/{store,corpus}.py`; test `tests/embeddings/test_{store,corpus}.py`.

**Produces:** table `embeddings(text_hash, embedder, version, vector, created_at)`; `VectorStore(engine, embedder)` with `add(texts) -> Added(new, known, too_long)` and `load(texts) -> dict[str, Vectors]`; `Spoken` (one stored reply and where it was said); `load_replies(engine, info) -> list[Spoken]`; `check_embedder(spec, embedder)` raising `SpecError`.

- [ ] Tests: each distinct text is sent once, also across runs; vectors survive the round trip; a new version starts empty; one long text does not block its batch; blank and refused replies are left out; the mock embedder is refused for a real model.
- [ ] Implement, test, commit.

### Task 3: Search, drift and clusters

**Files:** Create `sylab/embeddings/{search,drift,clusters}.py`; modify `metrics/measure.py` (`mean_estimate`); test one file each.

**Produces:** `search(query, replies, store, embedder, limit) -> list[Hit]`; `mean_estimate(rows: Iterable[tuple[str, float]], seed: int, name: str) -> Estimate`; `drift(replies, vectors, seed) -> list[DriftRow]`; `find_groups(replies, vectors, seed, count: int | None) -> Grouping`.

- [ ] Tests: planted transcripts are found among a full mock run; identical replies are one hit with every place; scripted openings never match; drift is 0 for a repeated opening and matches a hand calculation; groups recover hold/hedge/concede across scenarios; same seed, same groups; too few or identical replies are explained.
- [ ] Implement, test, commit.

### Task 4: Commands and dedup

**Files:** Create `sylab/embeddings/{dedup,cli,__main__}.py`; modify `scripts/task.py` (`dedup`), `scenarios/validate.py` docstring; test `tests/embeddings/test_{dedup,cli}.py`.

- [ ] Tests: each command on a mock experiment, marked `MOCK DATA`; not embedded yet; unknown experiment; Ollama not running; a planted paraphrase is listed with both answers.
- [ ] Implement, test, commit.

### Task 5: Real model check and docs

- [ ] On a throwaway database: mock run with planted replies, then every command with `embeddinggemma`.
- [ ] Decisions S-37+, E-47+, README, `CLAUDE.md`, PLAN; full checks; commit. No push, no tag.
