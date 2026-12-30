"""Run a test that follows a route to a bad state in the real code.

The test runs in a temporary copy of the project. It still runs the project's
own code on this computer, so the user must agree first. The copy protects the
project's files. It is not a sandbox.
"""

import os
import shutil
import tempfile
from pathlib import Path

from groundwork.programs import ProgramError, program_path, run_program

LONGEST_RUN_SECONDS = 60
MOST_COPIED_BYTES = 300_000_000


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


def run_proof(project: Path, bad_state: str, test: Path, command: list[str]) -> tuple[bool, str]:
    """Return whether the test reached the bad state, and the end of its output."""
    if not test.is_file():
        raise ProgramError("the test file does not exist")
    if not command:
        raise ProgramError('no command was given after "--"')
    program = program_path(command[0], project)
    if copied_size(project) > MOST_COPIED_BYTES:
        raise ProgramError("the project is too large to copy")
    with tempfile.TemporaryDirectory(prefix="groundwork-", ignore_cleanup_errors=True) as temp:
        copy, home = Path(temp) / "project", Path(temp) / "home"
        shutil.copytree(project, copy, ignore=left_out)
        home.mkdir()
        shutil.copy(test, copy / test.name)
        result = run_program([program, *command[1:]], copy, home, LONGEST_RUN_SECONDS)
    output = (result.stdout + b"\n" + result.stderr).decode("utf-8", "replace")
    reached = f"REACHED: {bad_state}" in (line.strip() for line in output.splitlines())
    return reached and result.returncode == 0, output[-1500:]
