# Change log

## 0.1.0

The first version, for Claude Code and Google Antigravity.

**Plan a new project with `code-plan`**

- It asks about your project, then writes a plan for you to approve. It writes no code before that.
- It recommends the language that best suits the project, even if you have not installed it yet, and the best choice that you already have.
- It checks the plan for gaps, faint colours and states that must never happen.
- If the look matters, it shows you three designs on one page before you choose.
- It builds in small steps, and each step must pass its checks before the next one starts.

**Check an existing project with `code-audit`**

- It gives you a numbered report, and fixes only what you pick.
- It checks for unplanned changes after each fix.
- It finds hidden states in Python, JavaScript and TypeScript, then tests which bad ones can really happen.
- It checks for faint text, stock AI looks, missing labels and buttons that can stick.

**Shared by both**

- 45 rules for clean code, plain language, speed and design.
- A default style for looks and wording, which you can replace with your own.
- Clear advice if you do not have Python.
