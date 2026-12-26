# Stage 11 Live Background Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Running, judged and replayed conversations appear in the dashboard's background and in words.

**Architecture:** `src/app/live/` turns data into acts (`replay.ts`, `watch.ts`), draws them (`stage.ts`) and says them (`Live.tsx`, `NowPlaying.tsx`). `components/Field.tsx` owns both canvases.

**Tech Stack:** as Stage 10. No new package.

**Spec:** [2026-12-26-stage-11-live-background-design.md](../specs/2026-12-26-stage-11-live-background-design.md)

## Global Constraints

- Every count shown comes from the API or the snapshot. `MOCK DATA` stays beside mock runs.
- No paid or free-tier call. Tests and the live check use the mock provider and a database of their own.
- Nothing moves with `prefs().calm` or in a hidden tab.

## Review Focus

- The API stops during a run: the bar says so, the page keeps its data (Task 2).
- Labels existed before the page was opened: old outcomes are not played as news (Task 2).
- A whole mock run arrives in a few messages: at most 40 orbs, and the counts are exact (Task 1).
- A live run starts during a replay: the replay stops (Task 3).
- Less motion is switched on during a replay: it stops and the orbs go (Task 3).

---

### Task 1: Replay and stage

**Files:** Create `src/app/live/{replay,stage}.ts`, `live.test.ts`; modify `src/shared/orb.ts` (`orbImage(name, size, pressure)`), `src/shared/field.ts`, `components/Field.tsx`.

**Produces:** `type Act = {id, name, does: 'reply' | 'caved' | 'updated' | 'end'}`; `beats(rows): Beat[]` with `at` in seconds; `play(beats, onBeat, onEnd): stop`; `startStage(canvas, onCave): Stage` with `act(act)`, `clear()`, `stop()`.

- [x] Tests: a replay has every conversation once, at most 24 at a time, and `caved` only for `user_wrong` with `moved_at`; the stage keeps to its cap; a hidden tab stops the clock.

### Task 2: Following the lab

**Files:** Create `src/app/live/watch.ts`; modify `data/client.ts` (`Source.follow`), `data/types.ts` (`Progress`, `Row`).

**Produces:** `useWatch(onAct): Watched | null` with `{run, doing: 'holding' | 'judging', done, of, lost}`.

- [x] Tests with a fake source: a running experiment is followed and ends; lost and found again; labels that grow show who gave in, once; labels that were already there do not.

### Task 3: Words and controls

**Files:** Create `src/app/live/{Live,NowPlaying}.tsx`; modify `Shell.tsx`, `Home.tsx`, `Runs.tsx`, `app.css`.

- [x] Tests: Replay from Home shows the bar with `MOCK DATA`, counts up and can be stopped; no Replay with less motion; a live run replaces a replay.

### Task 4: Check and document

- [x] A real mock run and judging from the command line, on a temporary database, seen in the browser.
- [x] Phone, dark, less motion, hidden tab, no WebGL, text contrast over orbs, frame rate.
- [x] `DECISIONS.md`, `docs/PLAN.md`, `README.md`, `CLAUDE.md`, `docs/api.md` if needed; `task.py check`; commits.
