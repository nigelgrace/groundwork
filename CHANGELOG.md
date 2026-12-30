# Change log

## 0.0.1 (not yet released)

- Added the first version of the `code-plan` and `code-audit` skills. They check which tools are installed.
- Added one shared script that both skills use.
- Added advice for users who do not have Python.
- Added build tests for the bundle contents, manifests, skill sizes and private details.
- Added 45 rules for clean code, plain language, efficiency and design.
- Added the Groundwork style, which users can replace with their own.
- Added `gw rules`, which shows only the rules that suit a project.
- Added `gw states`, which finds hidden states in Python, JavaScript and TypeScript. It then tests which bad states can happen.
- Added full audits to `code-audit`: scan, numbered report, choice of fixes, and a check for unplanned changes.
- Split the two skills into stages. They now load `code-quality` and `code-ux` only when needed.
- Removed the security rules and checks.
- Added a check for flags that stay on after a failure, such as a button stuck on "Saving…".
- Added full plans to `code-plan`: questions, a language recommendation, a plan you approve, and a build in small steps.
- Added `gw languages` and `gw plan`. The plan check tries every path through the design to look for bad states.
- Changed the set-up check to list only the tools that suit the project, in clearer words.
- Added design guidance, four starting palettes in light and dark, and `gw design`. It previews three looks on one page and checks contrast.
- Added checks for faint text, more stock looks, and parts that stay on screen when they should be hidden.
- The plan check now tests the contrast of the plan's colours, and no longer counts table marks as words.
