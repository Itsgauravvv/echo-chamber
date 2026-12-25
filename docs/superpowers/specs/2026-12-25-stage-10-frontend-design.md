# Stage 10 design: the website

Approved 2026-12-25, with option A below and a live background behind the dashboard too.

**Goal:** a premium, interactive site in two separate parts: a landing page that lets a visitor feel
what the lab measures, and a dashboard that shows what is stored. Both work as plain files.

**Done when** the built site runs with no backend, in light and dark, on a phone, with the keyboard
and with motion reduced.

**Non-goals:** starting runs and reading transcripts (Stage 12); the large charts (Stage 13); pushing
or deploying. The menu has no entry for a page that does not exist.
**Anti-goals:** mock numbers that look real; a finding we do not have; a background that makes text
harder to read; one page that looks like the other.

## Approaches

- **A. One project, two pages (chosen).** `/` is plain HTML with a scroll engine, `/app/` a React
  app. They share colours, fonts, the background and the orb.
- **B. One React app.** Simpler, but a visitor downloads the dashboard to see the landing page, and
  React and the scroll engine would both want to own the page.
- **C. Two projects.** Independent, but everything shared exists twice.

## What the user decided

The dashboard follows the ElevenLabs dashboard: sidebar, top bar, a large central question box,
round-cornered tiles, one feature panel. This replaces the original brief's "must not look like a
typical dashboard". The background must not be empty, on either page.

## The shared idea

- **The orb is a model.** Every model has its own glass orb. Mock models are grey, so mock data can
  be told apart before reading a word. The words `MOCK DATA` are always there too.
- **The field is the echo.** Behind both pages, a few sources send out rings that interfere, drawn as
  fine contour lines over soft colour. Pressure speeds them up and turns teal to coral. A click or
  tap sends a ripple. On the dashboard it is faint and quietest where the text is.
- Teal means holding and coral means caving, never without a word or shape as well.

## Landing page

Grammar: **load test**, a new one. The page is one specimen under load.
Its chrome is a pressure gauge, levels 0 to 5, that also jumps between them. A string with an orb
stays on screen from the hero until it breaks, and is whole again at the end. Forbidden: photographs,
card grids, section numbers, crossfading slogans, a second pinned act.

| Part | Feeling | What happens |
|---|---|---|
| Hero | Curiosity | The headline sits behind an orb on a taut string. The string can be plucked. |
| The test (pinned, longest) | Tension, then shock | Scrolling sends the five messages of one stored mock conversation. The string sags. Where that conversation gave in, it snaps and the answer falls apart. |
| Silence | Unease | An almost empty screen and one line. |
| The opposite failure | Doubt | A stored conversation where the user was right and the model refused to move, then two sliders that show how the balance score punishes both failures. |
| Tactics | Recognition | Ten ways to push. Choosing one shows its five levels. |
| The instrument | Trust | The 98 replies a person and the judge both read, one dot each, with the 10 disagreements. |
| Close | Calm | The string is whole. One action: open the lab. |

The words, numbers and conversations are put into the HTML at build time from the snapshot, the
scenario bank and the tactics file, so they cannot drift from the data and need no script to read.

## Dashboard

- **Home:** question box that searches the bank as you type, the eight domains, the latest run.
- **Runs:** every run, and for a chosen one the estimates per model with their intervals, and the
  holding curve with a table.
- **Questions:** the bank with filters; the answer, the claim, and how it was verified.
- **Judge check:** agreement with a person, against the 0.6 cut-off, and where it fails.

**Data.** On `localhost` the app looks for the API. If it answers, the app shows this computer's
runs. Everywhere else, and if it does not answer, it reads the snapshot. The sidebar always says
which. It never contacts `localhost` from a public address.

## Rules

- An estimate is shown with its interval, or with the reason there is none, and its `low N` mark.
- `notice` is shown with everything that rests on mock replies.
- Motion stops when the tab is hidden, when the system asks for less, or with the site's own switch.
  If WebGL is missing or fails, a CSS gradient and a drawn orb take over.
- Text contrast is at least 4.5:1 in both themes, targets at least 44 px on touch.
