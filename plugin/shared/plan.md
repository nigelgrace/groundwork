# How to write the plan

Write `PLAN.md` in the project folder. If the user already has one, do not replace it. Agree another name, and add that name to each `gw plan check` and `gw plan approve` command.

The user will read this plan and decide from it. Keep it short, in plain words, with the main choice first in each section. The check allows 700 words, plus 150 for each build step. Aim for less. Say each thing once, in the section where the user would look for it. Avoid technical words, or explain them. Leave out detail that the code will show, such as the names of functions. Use rule codes only in "Main decisions".

Use these headings. `gw plan check` looks for each one.

```markdown
# Plan: <name of the app>

Project types: web

## Purpose
What it does, for whom, and how we will know it works.

## Users
Who they are, what they know, and which devices they use.

## Scope
What version 1 does. Then "Not included:" and what it leaves out.

## Language
The choice and the reason. If the best choice is not installed, show both.

## Data
What it stores, where, in what shape, and what happens to it when things go wrong.

## Structure
The parts, what each one does, and which files they go in.

## States
A table of each part's states, what moves it between them, and what must never happen. Name each state model, such as `save.json`. If nothing has states, write "None" and the reason.

## Screens
What each screen shows when empty, loading, failed and full. The look, with fonts and sizes. Leave this section out if there is no screen or printed page.

| Colour | Light | Dark |
|---|---|---|
| Background | #F6F8FA | #12181E |
| Text | #1B2733 | #E3E9EE |
| Accent | #0B7A63 | #4CC9AE |
| Accent text | #FFFFFF | #08211B |

## Main decisions
| Rule | Decision |
|---|---|
| COD-05 Handle every failure | A failed save keeps the text and shows "Try again" |

## Security
Groundwork does not check this. Say what is at risk, and who will plan and check it before release.

## Tests
What must never break, and the test that proves each one. Give the test command.

## Build steps
| Step | What we build | Done when |
|---|---|---|
| 1. Save notes | Storage and its tests | A saved note is still there after a restart, and the tests pass |

## Open questions
None
```

- **Main decisions** must answer every High rule for the project's types. Add other rules only where the decision guides the build.
- **Colours** are checked for contrast. Use these names: Background, Surface, Structure, Structure text, Text, Muted text, Control border, Accent, Accent text, Error, Success and Warning. Leave out the Dark column if there is one theme.
- **State models** go in `.groundwork/states/`, one JSON file each. Every path is tried, and a design that allows a bad state fails.
- **Build steps** are small. Each one leaves something that works and that the user can try. The first should prove the riskiest part.
- **Open questions** must be settled with the user before approval. Do not hide a guess. If you assumed something, say so in the section it affects.
