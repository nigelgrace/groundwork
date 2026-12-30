# Groundwork

Groundwork helps AI coding tools plan new projects and audit existing ones. Both skills use the same rules for security, clean code, plain language and design.

**This is an early version.** So far, it checks which tools you have installed and shows the rules that suit your project. It can also find hidden states in code, and test which bad ones can happen. It cannot write full plans or do full audits yet.

| Skill | Use it to |
|---|---|
| `code-plan` | Plan a new project before any code is written |
| `code-audit` | Check an existing project, then fix only what you pick |

## What you need

- Claude Code or Google Antigravity.
- Python 3.11 or later is recommended. Without it, Groundwork tells you which checks it could not run.
- Groundwork can use other free checking tools if you have them, such as Gitleaks and Semgrep. They are optional, have their own terms, and are not included.

## Use your own style

Groundwork has a default style for looks and wording. To use your own, copy `shared/rules/house-style.toml` and change it. Save it in one of these places:

- `groundwork-style.toml` in a project folder, for that project only
- `.groundwork/style.toml` in your user folder, for all your projects

Your style replaces the default. It cannot change the security or quality rules.

## Privacy

Groundwork's scripts run on your computer. They send nothing online and collect nothing. Your AI tool still sends what it reads to its own provider.

## Credits

Created by Nige Grace. Shared under the MIT licence.
