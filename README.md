# Groundwork

A plugin for AI coding tools that plans new projects and audits existing ones. For what it does and what you need, see the [plugin guide](plugin/README.md).

**This is an early version.** The [change log](CHANGELOG.md) lists what it can do.

## Folders

- `plugin/` is all that users install.
- `tests/` holds the build tests, and `scripts/` builds the .zip. They are never part of the plugin.

## Install in Claude

Choose one way. Both need [Python 3.11 or later](https://www.python.org/downloads/) for the checks.

### Add this project as a marketplace

This is the easiest way to get updates. In Claude Code, run each command in turn:

```
/plugin marketplace add nigelgrace/groundwork
```

```
/plugin install groundwork@groundwork
```

To update later, run `/plugin`, open **Marketplaces**, choose `groundwork`, then **Update marketplace**.

### Download the .zip

Get the newest .zip from the [releases page](https://github.com/nigelgrace/groundwork/releases). Then do one of these:

- **Upload it to your Claude account.** Open [the plugins page](https://claude.ai/customize/plugins), select **Add**, then **Upload plugin**, and choose the .zip.
- **Add it to Claude Code by hand.** Unzip it into `.claude/skills` in your user folder, so that you have `.claude/skills/groundwork`. Then start a new session.

To update a .zip install, download the new version and replace the old one.

## Install in Antigravity

Download the .zip, as above. Unzip it into `.gemini/config/plugins` in your user folder, so that you have `.gemini/config/plugins/groundwork`. Then start a new conversation.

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

## Build the .zip

```
python scripts/build_zip.py
```

It saves the .zip in `dist/`.

## Credits

Created by Nige Grace. Shared under the MIT licence.
