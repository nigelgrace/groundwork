# Groundwork

Groundwork helps AI coding tools plan new projects and audit existing ones. Both skills use the same rules for clean code, plain language, speed and design.

**Groundwork does not check security.** Use a separate security review before you publish an app.

**This is an early version.** It can audit projects, and find hidden states in code. It cannot write full plans yet.

| Skill | Use it to |
|---|---|
| `code-plan` | Plan a new project before any code is written |
| `code-audit` | Check an existing project, then fix only what you pick |

Both load two smaller skills when they need them: `code-quality` and `code-ux`. To save time and tokens, ask for only the part you want, such as "audit the design".

## What you need

- Claude Code or Google Antigravity.
- Python 3.11 or later is recommended. Without it, Groundwork tells you which checks it could not run.
- Groundwork can use other free checking tools if you have them, such as Ruff. They are optional, have their own terms, and are not included.

## Use your own style

Groundwork has a default style for looks and wording. To use your own, copy `shared/rules/house-style.toml` and change it. Save it in one of these places:

- `groundwork-style.toml` in a project folder, for that project only
- `.groundwork/style.toml` in your user folder, for all your projects

Your style replaces the default. It cannot change the rules.

## Privacy

Groundwork's scripts run on your computer. They send nothing online and collect nothing. Your AI tool still sends what it reads to its own provider.

## Credits

Created by Nige Grace. Shared under the MIT licence.
