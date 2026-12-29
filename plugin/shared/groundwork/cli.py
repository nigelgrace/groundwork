"""Read the user's command and print the result."""

import argparse
import json
import platform
from pathlib import Path

from groundwork.tools import TOOLS, survey

PLUGIN_FOLDER = Path(__file__).resolve().parents[2]


def plugin_version() -> str:
    """Return the version from the manifest, which is the only place it is set."""
    manifest = json.loads((PLUGIN_FOLDER / "plugin.json").read_text(encoding="utf-8"))
    return str(manifest["version"])


def show_setup() -> int:
    """Print what is installed and which checks cannot run."""
    found, missing = survey(Path.cwd())
    print(f"Groundwork {plugin_version()}")
    print(f"Python: ready (version {platform.python_version()})")
    print(f"Tools found: {', '.join(found) or 'none'}")
    if missing:
        print("Tools missing, so these checks are NOT CHECKED:")
        for name in missing:
            print(f"- {name}: {TOOLS[name]}")
    return 0


def run(arguments: list[str]) -> int:
    """Run one command and return its exit code. Zero means success."""
    parser = argparse.ArgumentParser(prog="gw", description="Groundwork's code checks.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="show which checking tools are installed")
    parser.parse_args(arguments)
    return show_setup()
