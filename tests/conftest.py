"""Shared paths and helpers for the build tests."""

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

# Stops the tests leaving cached files inside the plugin folder.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
SHARED = PLUGIN / "shared"
SKILLS = sorted((PLUGIN / "skills").iterdir())

sys.path.insert(0, str(SHARED))


def read_json(path: Path) -> dict[str, Any]:
    """Return the contents of a JSON file that holds one object."""
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path} must hold one JSON object"
    return data


def run_gw(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a gw command from another folder, without the wait to start a new program."""
    from groundwork.cli import run

    out, errors = io.StringIO(), io.StringIO()
    with contextlib.chdir(cwd), contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
        try:
            code = run(list(args))
        except SystemExit as stop:
            code = int(stop.code or 0)
    return subprocess.CompletedProcess(args, code, out.getvalue(), errors.getvalue())


def start_gw(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Start gw.py as a separate program, exactly as a user would."""
    return subprocess.run(
        [sys.executable, str(SHARED / "gw.py"), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )


@pytest.fixture
def author() -> str:
    """Return the author's name, as given in the plugin manifest."""
    name = read_json(PLUGIN / "plugin.json")["author"]["name"]
    assert isinstance(name, str)
    return name
