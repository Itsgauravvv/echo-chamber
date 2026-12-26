# Stage 14 Method Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Method page, adding a question, a browser test and an accessibility pass.

**Architecture:** Two new pages in `src/app/pages/`, `lab/question.ts` for the form's logic, and `frontend/e2e/` with its own API starter. `LOCAL_API` can be set at build time (`VITE_API`), so that the test never meets the user's server.

**Tech Stack:** adds `@playwright/test` and `@axe-core/playwright`, both only for tests.

**Spec:** [2026-12-26-stage-14-method-design.md](../specs/2026-12-26-stage-14-method-design.md)

## Global Constraints

- `.env` is never loaded. No call to a model leaves the machine.
- Numbers on the Method page come from the API or snapshot.
- WCAG 2.2 AA in both themes.

## Review Focus

- The user's own API runs on port 8000 while the test runs: it is never touched (Task 3).
- Answers such as "1,024", "-3" or "12 km": numbers only if both are plain numbers (Task 2).
- The check is slower than the typing: Add uses what was checked, or is off (Task 2).
- An API refusal in several parts: each part is its own line (Task 2).
- A phone at 360 px: no sideways scrolling on any page (Task 4).

---

### Task 1: Method page and "More"

**Files:** Create `pages/Method.tsx`; modify `App`, `Shell`, `Finder`, `index.html`.

- [x] Tests: counts match the bank, kappa matches the judge check, "More" leads to three pages.

### Task 2: Add a question

**Files:** Create `lab/question.ts`, `pages/AddQuestion.tsx`; modify `Questions.tsx`, `data/{queries,types}.ts`.

**Produces:** `toQuestion(form): object`, `gaps(form): string[]`, `isNumber(text): boolean`.

- [x] Tests: numbers and words; what each subject needs; the API's refusal in lines; adding opens the question; not offered in the demo.

### Task 3: Browser test

**Files:** Create `frontend/playwright.config.ts`, `frontend/e2e/{api.py,site.spec.ts}`; modify `client.ts`, `package.json`, `scripts/task.py` (`e2e`), `.github/workflows/ci.yml`.

- [x] A mock run from the Lab to its string; the second yes; adding a question; axe on every page in both themes; no sideways scrolling at 360 px. Shown to fail with the Lab bug put back.

### Task 4: Accessibility, Lighthouse, documents

- [x] Fix what axe and Lighthouse find. Write the numbers down. Docs, all checks, commits.
