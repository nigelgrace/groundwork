---
name: code-audit
description: Audit an existing project against the Groundwork rules for clean code, plain language, speed and design, then fix only what the user picks. Use for "audit this project", "clean up this code" or "code-audit". Not for planning new apps or for security reviews.
metadata:
  author: Nige Grace
---

# Audit an existing project

You lead the audit. Sub-skills hold the detail. Load each one only when you reach its stage, by name. If you cannot load it by name, read its file at `${CLAUDE_SKILL_DIR}/../<name>/SKILL.md`.

Below, `gw` means this command. Run it from the user's project folder:

`python "${CLAUDE_SKILL_DIR}/../../shared/gw.py"`

If the command has a `$` followed by a name in curly brackets, replace that part with the full path of the folder that holds this file. If `python` is not found, try `python3`, then `py -3`. If none works, or the exit code is 3, read `${CLAUDE_SKILL_DIR}/../../shared/python-help.md`.

To save time and tokens, do steps that do not depend on each other in one message, such as reading several files.

## 1. Scan

Run `gw guide` and `gw scan` together. The guide applies to the whole audit. The scan prints an audit folder, the likely project types, leads and the files to read first. Leads are hints. Check each one in the code. If the user asked for only some topics, add them, such as `gw scan --topic design,style`.

Work out the project's types from the scan and the files. Read the files that the scan lists, in full, together. For a large project, read the most critical ones and say which you did not read.

## 2. Review

| Sub-skill | Topics | Leave it out if |
|---|---|---|
| `code-quality` | `code`, `text`, `speed` | The user did not ask for it |
| `code-ux` | `design`, `style` | There is no screen or printed output, or the user did not ask for it |

Load both sub-skills together, and both sets of checks together. Go through the code once, looking for all of them. Save both files together. If you leave out `code-ux` because there is no screen, put `design` in the `skipped` part of `quality.json`.

## 3. Report

Run `gw report "<audit folder>"`. If the user asked for only some topics, add the same `--topic` as before. If it lists a problem, check the code again and correct that stage's file.

Then copy the report into your reply, word for word, from the first finding to the end of "Not checked". The user cannot see the command's output. Do not shorten it, add findings to it or put it in a table.

Ask what to fix, and stop. They can reply `all`, `none`, `1, 3`, `all except 4`, `all High` or `design only`.

## 4. Fix

When the user replies, read `${CLAUDE_SKILL_DIR}/references/fix.md` and follow it.
