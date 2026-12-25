# Stage 10 Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A landing page at `/` and a dashboard at `/app/`, both as static files.

**Architecture:** One Vite project with two HTML entries. `src/shared` (tokens, theme, motion, WebGL field and orb) is used by `src/landing` (plain TypeScript with the vendored scroll engine) and `src/app` (React). `content/landing.ts` writes stored data into the landing page's HTML.

**Tech Stack:** Vite, TypeScript, React 19, React Router, TanStack Query, Tailwind CSS 4, Vitest, ESLint, Prettier. Self-hosted Bricolage Grotesque, Geist and Geist Mono.

**Spec:** [2026-12-25-stage-10-frontend-design.md](../specs/2026-12-25-stage-10-frontend-design.md)

## Global Constraints

- Every number comes from the snapshot, the API, the scenario bank or the tactics file.
- `src/landing/engine/` is copied from scroll-craft and never edited.
- No request leaves the site except to the API on this computer. Fonts are self-hosted.
- Strict TypeScript, ESLint and Prettier clean, Conventional Commits. No push.

## Review Focus

- The API stops while the dashboard is open: an error with a retry, not an empty page (Task 3).
- Something other than our API answers on port 8000: the snapshot is used (Task 3).
- A run has no labels, so its metrics are refused with 409: the page says so (Task 4).
- An estimate has no value or no interval: words, never `NaN` or a bare number (Task 3).
- The visitor scrolls back up past the break: the string is whole and the answer is back (Task 5).

---

### Task 1: Project, checks and CI

**Files:** Create `frontend/{package.json,tsconfig.json,vite.config.ts,eslint.config.js,.prettierrc.json}`; modify `scripts/task.py`, `.github/workflows/ci.yml`, `.gitignore`.

- [x] `task.py web` serves the site, `task.py web-check` lints, type-checks, tests and builds; `setup` and `check` include the frontend; a CI job does the same.

### Task 2: Shared layer

**Files:** Create `src/shared/{tokens.css,branding.ts,prefs.ts,gl.ts,field.ts,orb.ts}`.

**Produces:** `initPrefs()`, `setTheme(t)`, `setCalm(on)`, `onPrefs(fn)`; `startField(canvas, options): Field` with `setPressure`, `ripple`, `stop`; `createOrb(canvas, look): Orb`; `orbImage(look, size)`; `lookFor(model)`.

- [x] Tests: the theme choice survives a reload and "system" follows the system; `lookFor` is stable and grey for mock models; the field returns a harmless object without WebGL.

### Task 3: Data

**Files:** Create `src/app/data/{types.ts,client.ts,format.ts,queries.ts}`.

**Produces:** `connect(location): Promise<Source>`, `Source.get<T>(path)`, `estimateText(e, unit)`.

- [x] Tests: public host never asks `localhost`; a foreign server on 8000 is refused; API errors carry their text; the snapshot path of `/experiments/2/metrics`; estimates with and without interval, value and low N.

### Task 4: Dashboard

**Files:** Create `app/index.html`, `src/app/**`.

- [x] Tests, against the committed snapshot: every page renders; mock runs carry `MOCK DATA`; the question box finds and opens a question by keyboard; filters; a run without labels.

### Task 5: Landing page

**Files:** Create `index.html`, `content/landing.ts`, `src/landing/**`, `docs/scrollcraft/builds/landing/BRIEF.md`.

**Produces:** `stateAt(p, breakAt): {level, replied, load, broken}`; `Rope`; `balance(hold, update)`.

- [x] Tests: `stateAt` at each boundary, in both directions; the rope stays within bounds, breaks and mends; `balance` is 0 when either side is 0; the built HTML holds the stored replies and `MOCK DATA`.

### Task 6: Verify and record

- [x] scroll-craft's harness at desktop, phone and reduced motion; both themes; keyboard; no console errors; built site from a static server.
- [x] `DECISIONS.md`, `README.md`, `CLAUDE.md`, `docs/PLAN.md`, fingerprint row.
