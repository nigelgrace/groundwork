# Groundwork

A plugin for AI coding tools that plans new projects and audits existing ones. For what it does and what you need, see the [plugin guide](plugin/README.md).

**This is an early version.** So far, it checks which tools you have installed and shows the rules that suit your project. It can also find hidden states in code, and test which bad ones can happen. It cannot write full plans or do full audits yet.

## Folders

- `plugin/` is all that users install.
- `tests/` holds the build tests. They are never part of the plugin.

## Install in Claude Code

From this folder, run each command in turn:

```
claude plugin marketplace add ./
```

```
claude plugin install groundwork@groundwork
```

## Install in Antigravity

Copy the `plugin` folder to `.gemini/config/plugins/groundwork` in your user folder, then start a new conversation.

## Run the build tests

You need Python 3.11 or later, Git, and `uv`.

```
uvx --with pytest mypy
```

```
uvx ruff check .
```

```
uvx pytest
```

## Credits

Created by Nige Grace. Shared under the MIT licence.
