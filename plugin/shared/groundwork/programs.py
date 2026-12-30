"""Run other programs safely."""

import os
import subprocess
import sys
from pathlib import Path

from groundwork.tools import find_tool, trusted_folders

# The only settings passed on. Others can hold passwords and keys.
SAFE_SETTINGS = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL"}


class ProgramError(ValueError):
    """A program could not be run. The message says why."""


def program_path(name: str, project: Path) -> str:
    """Return the full path of a program. Never use one from inside the project."""
    if name in {"python", "python3"}:
        return sys.executable
    found = find_tool(name, trusted_folders(project)) if Path(name).name == name else None
    if not found:
        raise ProgramError(f'"{name}" is not installed, or is inside the project')
    if os.name == "nt" and found.suffix.lower() not in {".exe", ".com"}:
        # Windows can misread special characters passed to .cmd and .bat files.
        raise ProgramError(f'"{name}" is a script. Use the program that runs it, such as node')
    return str(found)


def run_program(
    command: list[str], folder: Path, home: Path, seconds: int
) -> subprocess.CompletedProcess[bytes]:
    """Run a program without secret settings, using an empty folder as the user's home."""
    settings = {k: v for k, v in os.environ.items() if k.upper() in SAFE_SETTINGS}
    settings |= {"HOME": str(home), "USERPROFILE": str(home), "PYTHONIOENCODING": "utf-8"}
    settings |= {"TEMP": str(home), "TMP": str(home), "TMPDIR": str(home)}
    try:
        return subprocess.run(  # noqa: S603 - a full path and a list, never a shell
            command,
            cwd=folder,
            env=settings,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ProgramError(f"it took over {seconds} seconds") from None
    except OSError:
        raise ProgramError("it could not be started") from None
