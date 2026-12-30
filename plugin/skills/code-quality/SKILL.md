---
name: code-quality
description: Part of Groundwork. Checks clean code, hidden states, plain language and speed when code-plan or code-audit asks for it.
user-invocable: false
disable-slash-command: true
metadata:
  author: Nige Grace
---

# Code quality

`gw` means `python "${CLAUDE_SKILL_DIR}/../../shared/gw.py"`, as set up by the skill that sent you here. Put the project's own types in place of `web,server`.

## In an audit

1. Load the checks: `gw rules --stage audit --type web,server --topic code,text,speed`
2. Look for each fault in the files. Follow each save, delete and send to the message the user sees, both when it works and when it fails.
3. If the scan found hidden states, run `gw states find`. Check each group for bad states by reading the code. For a group that matters, offer the full test in `gw states guide`.
4. Save `quality.json` in the audit folder, in the format from `gw guide`. Then go back to `code-audit`.

## In a plan

1. Load the questions: `gw rules --stage plan --type web,server --topic code,text,speed`
2. Answer each one for this project. Add a decision to the plan only where it guides the build. Ask the user only when the answer would change the plan.
3. For each part with more than two states, or that waits for something, run `gw states guide` once and follow "For a new design". Save the model in `.groundwork/states/`.
