# Stage 14: Method page, adding questions, accessibility

From the user's brief ("/method", "/scenarios: add scenarios (validated live)", "Responsive and
accessibility", "one Playwright smoke test"), started on "start with stage 14", 2026-12-26.

## Intent

A stranger can find out how the numbers are made and why to doubt them, can test a question of their
own, and can use the site whatever their device, sight or hands. And a click that does nothing is found
by a test, not by the user, as happened in the Lab.

## What is built

**Method** (`/method`). Plain words, in the order someone would ask: what a conversation is, two kinds of
question, the pressure, how a reply is judged, what is measured, how sure it is, what it cannot tell, and
what it is not for. Counts and agreement come from the bank and the judge check, not from the text. The
front page links to it.

**Add a question** (`/questions/new`, only in a live lab). A form that checks while you type, by a dry
run of the API's own checks, and says in words what is missing. Whether answers are recognised as numbers
or words is worked out from the answers. Math and code need a formula, facts need a page and a date,
logic needs a reason. An added question is marked and never part of "all" (E-65).

**Browser test.** Chrome clicks through the real site and API: set up, run, judge, read and step through a
conversation; the second yes for real models, with the request stopped before it leaves; adding a
question. Every page is checked with axe in both themes. It runs on pull requests.

**Reaching pages on a phone.** The bottom bar's fifth place becomes "More": Compare, Judge check, Method.

## Not built, and why

- **Findings on the front page.** There are none. The page keeps saying so. Stage 15 brings them.
- Deleting an added question: stored runs may use it. Not asked for.
- `docs/methodology.md`, screenshots, social image: Stage 16, with the final README.

## Rules

- The browser test has its own database and ports, never loads `.env`, and no request to a model leaves.
- Lighthouse numbers are written down as measured, with the date and the machine, also if they miss the
  brief's targets (accessibility 95, performance 85 on a phone).

## Approaches for the browser test

1. **Playwright with the Chrome that is installed (chosen).** Named in the brief, no browser download, and
   GitHub's machines have Chrome.
2. Vitest's browser mode. One tool less, but it tests components, not the site with its API.
3. More jsdom tests. They passed while the button was broken.
