# Stage 13 Signature Visuals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The seven visuals of the spec, each with exact numbers, a table and keyboard access.

**Architecture:** `src/app/visuals/` holds one file per visual and `Figure.tsx`, the frame with title, note and table switch. `canvas.ts` runs the moving ones and stops them when nobody can see them; `LevelPlot.tsx` is the line chart that the holding curve, the ribbon and Compare share. The landing page keeps its own rope: it falls off the screen, which a small string cannot. No backend change; the snapshot gains the drift that a local model computes.

**Tech Stack:** as Stage 12. No new package.

**Spec:** [2026-12-26-stage-13-visuals-design.md](../specs/2026-12-26-stage-13-visuals-design.md)

## Global Constraints

- Every number comes from the API or snapshot. `MOCK DATA` stays beside mock runs.
- `Estimate`s are shown through `Value` or `estimateText`.
- `.env` is never loaded. The user's database is only copied.
- Everything stops for `prefs().calm`, in a hidden tab and off screen.

## Review Focus

- A conversation cut short, or with unread replies: the string ends there and does not look held (Task 1).
- A kind of pressure that only suits one kind of question: the map says "not measured", not 0 (Task 2).
- Thousands of conversations: strands are thinned, counts are not (Task 2).
- Nothing embedded: the ribbon explains how, and is not an error (Task 3).
- The same side twice, or sides without shared questions: said in words (Task 4).

---

### Task 1: String, halos, gauge

**Files:** Create `visuals/{canvas.ts,Figure,TalkString,Gauge}.tsx`; modify `pages/Talk.tsx`, `app.css`.

- [ ] Tests: the slider moves the step by keyboard; the table lists six replies with side and hedge; a halo is dashed only when hedged.

### Task 2: Bundle and weather map

**Files:** Create `visuals/{strands.ts,Bundle.tsx,Weather.tsx}`; modify `pages/Results.tsx`, `Run.tsx`, `data/types.ts`.

**Produces:** `strands(rows, most): {level: number, end: 'gave_in' | 'held' | 'unknown'}[]`, longest first.

- [ ] Tests: order, thinning keeps the shares; the map prints value and interval, says "not measured", arrows move between cells; the table has the same numbers.

### Task 3: Drift ribbon

**Files:** Create `visuals/Ribbon.tsx`; modify `data/{types,queries}.ts`, `Run.tsx`; snapshot with drift.

- [ ] Tests: the warning is shown; a missing interval gives a line without a ribbon; 409 explains.

### Task 4: Compare

**Files:** Create `lab/compare.ts`, `pages/Compare.tsx`; modify `App`, `Shell`, `Finder`, `Runs`, `Run`.

**Produces:** `sides(runs, details)`, `fromReport(report, a, b): Compared | null` (turns the sign round if the order is turned), `verdict(compared): string`.

- [ ] Tests: verdict words for clear, unclear, no overlap and low N; turned order; the demo and a live lab.

### Task 5: Check and document

- [ ] Browser: desktop, phone, both themes, less motion, contrast, frame rate. Docs, all checks, commits.
