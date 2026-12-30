"""Run a test that follows a route to a bad state in the real code.

The test runs in a temporary copy of the project. It still runs the project's
own code on this computer, so the user must agree first. The copy protects the
project's files. It is not a sandbox.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from groundwork.tools import find_tool, trusted_folders

LONGEST_RUN_SECONDS = 60
MOST_COPIED_BYTES = 300_000_000

# The only settings passed on. Others can hold passwords and keys.
SAFE_SETTINGS = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL"}


class ProofError(ValueError):
    """The test could not be run. The message says why."""


def left_out(folder: str, names: list[str]) -> set[str]:
    """Return what not to copy: Git history, secret settings and links."""
    hidden = {n for n in names if n == ".git" or n.lower().startswith(".env")}
    return hidden | {n for n in names if (Path(folder) / n).is_symlink()}


def copied_size(project: Path) -> int:
    """Return the size of the files that would be copied, stopping once over the limit."""
    total = 0
    for folder, folders, files in os.walk(project):
        skipped = left_out(folder, folders + files)
        folders[:] = [f for f in folders if f not in skipped]
        total += sum((Path(folder) / f).stat().st_size for f in files if f not in skipped)
        if total > MOST_COPIED_BYTES:
            break
    return total


def program_path(name: str, project: Path) -> str:
    """Return the full path of the program that runs the test."""
    if name in {"python", "python3"}:
        return sys.executable
    found = find_tool(name, trusted_folders(project)) if Path(name).name == name else None
    if not found:
        raise ProofError(f'"{name}" is not installed, or is inside the project')
    if os.name == "nt" and found.suffix.lower() not in {".exe", ".com"}:
        # Windows can misread special characters passed to .cmd and .bat files.
        raise ProofError(f'"{name}" is a script. Use the program that runs it, such as node')
    return str(found)


def run_proof(project: Path, bad_state: str, test: Path, command: list[str]) -> tuple[bool, str]:
    """Return whether the test reached the bad state, and the end of its output."""
    if not test.is_file():
        raise ProofError("the test file does not exist")
    if not command:
        raise ProofError('no command was given after "--"')
    program = program_path(command[0], project)
    if copied_size(project) > MOST_COPIED_BYTES:
        raise ProofError("the project is too large to copy")
    with tempfile.TemporaryDirectory(prefix="groundwork-", ignore_cleanup_errors=True) as temp:
        copy, home = Path(temp) / "project", Path(temp) / "home"
        shutil.copytree(project, copy, ignore=left_out)
        home.mkdir()
        shutil.copy(test, copy / test.name)
        settings = {k: v for k, v in os.environ.items() if k.upper() in SAFE_SETTINGS}
        settings |= {"HOME": str(home), "USERPROFILE": str(home)}
        settings |= {"TEMP": temp, "TMP": temp, "TMPDIR": temp, "PYTHONIOENCODING": "utf-8"}
        try:
            result = subprocess.run(  # noqa: S603 - a fixed program and a list, never a shell
                [program, *command[1:]],
                cwd=copy,
                env=settings,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=LONGEST_RUN_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ProofError(f"the test took over {LONGEST_RUN_SECONDS} seconds") from None
        except OSError:
            raise ProofError("the test could not be started") from None
    output = (result.stdout + b"\n" + result.stderr).decode("utf-8", "replace")
    reached = f"REACHED: {bad_state}" in (line.strip() for line in output.splitlines())
    return reached and result.returncode == 0, output[-1500:]
