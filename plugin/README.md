# Groundwork

Groundwork helps AI coding tools plan new projects and audit existing ones. Both skills use the same rules for clean code, plain language, speed and design.

**Groundwork does not check security.** Use a separate security review before you publish an app.

| Skill | Use it to |
|---|---|
| `code-plan` | Plan a new project, then build it in small steps once you approve |
| `code-audit` | Check an existing project, then fix only what you pick |

## Try it

In Claude Code, start a skill with its full name:

```
/groundwork:code-plan Plan a web page that tracks my seed packets
```

```
/groundwork:code-audit Audit this project
```

In Antigravity, ask in your own words, such as "Use code-audit to check this project".

`code-plan` asks a few questions, then shows you a plan. It writes no code until you approve. `code-audit` changes nothing until you choose what to fix.

Both load two smaller skills when they need them: `code-quality` and `code-ux`. To save time and tokens, ask for only the part you want, such as "audit the design".

## What it saves

`code-plan` saves the plan as `PLAN.md` in your project. A `.groundwork` folder beside it holds the design's state models, your approval and the finished steps. Keep both with your project. If the look matters, it can show you three designs in your browser before you choose. An audit saves its results in a temporary folder outside your project.

## What you need

- Claude Code or Google Antigravity.
- Python 3.11 or later is recommended. Without it, Groundwork tells you which checks it could not run.
- Groundwork can use other free checking tools if you have them, such as Ruff. They are optional, have their own terms, and are not included.

## What to expect

- **It is thorough, not quick.** In our tests with Claude Sonnet 5, an audit of a small project took 2 to 6 minutes, and a plan took 2 to 6 minutes.
- **It misses things.** In our tests, an audit found 30 of 33 planted faults. Test your app yourself too.
- **Some checks need your eyes.** If your AI tool cannot open a browser, it asks you to look at the screens.
- **It knows some languages better.** The search for hidden states covers Python, JavaScript and TypeScript. Projects in other languages are still read and reviewed, with fewer automatic checks.

## Use your own style

Groundwork has a default style for looks and wording. To use your own, copy `shared/rules/house-style.toml` and change it. Save it in one of these places:

- `groundwork-style.toml` in a project folder, for that project only
- `.groundwork/style.toml` in your user folder, for all your projects

Your style replaces the default. It cannot change the rules.

## Privacy

Groundwork's scripts run on your computer. They send nothing online and collect nothing. Your AI tool still sends what it reads to its own provider.

## Credits

Created by Nige Grace. Shared under the MIT licence.
