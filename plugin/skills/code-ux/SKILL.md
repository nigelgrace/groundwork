---
name: code-ux
description: Part of Groundwork. Plans or checks screens, looks, house style and accessibility when code-plan or code-audit asks for it.
user-invocable: false
disable-slash-command: true
metadata:
  author: Nige Grace
---

# Screens, looks and accessibility

`gw` means `python "${CLAUDE_SKILL_DIR}/../../shared/gw.py"`, as set up by the skill that sent you here. Put the project's own types in place of `web,server`.

Style preferences are about looks and wording only. They never outrank a rule.

## In an audit

1. Load the checks: `gw rules --stage audit --type web,server --topic design,style`
2. Read each page, style file and printed layout that you have not read yet. Check each screen when it is empty, loading, full and showing a failure.
3. Work out contrast from the real colours. If a check needs the running app, say so and use the evidence `possible`.
4. Save `ux.json` in the audit folder, in the format from `gw guide`. Then go back to `code-audit`.

## In a plan

1. Load the questions: `gw rules --stage plan --type web,server --topic design,style`
2. Answer each one for this project. Write the decisions in "Screens", with real colours, sizes and fonts. Take the look from the subject and its users. Ask the user to choose if there are two good directions.
