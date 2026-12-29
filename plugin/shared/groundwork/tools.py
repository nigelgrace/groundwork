"""Find which code-checking tools the user has installed.

This module only looks for tools. It never runs or installs them.
"""

import os
from pathlib import Path

# Each tool and what it checks, in the order shown to the user.
TOOLS = {
    "git": "tracks changes",
    "ruff": "Python style and common mistakes",
    "mypy": "Python types",
    "eslint": "JavaScript and TypeScript mistakes",
    "tsc": "TypeScript types",
    "semgrep": "security mistakes",
    "gitleaks": "exposed passwords and keys",
}


def trusted_folders(project: Path) -> list[Path]:
    """Return the system's program folders, leaving out any inside the project.

    A project under review could contain a fake tool. Python's own search,
    shutil.which, can look in the current folder first on Windows, so we do not
    use it here. If the project folder also contains the user's real tools, they
    are reported as missing. That is the safer mistake.
    """
    project = project.resolve()
    folders = [Path(entry) for entry in os.get_exec_path() if entry]
    return [f for f in folders if f.is_absolute() and not f.resolve().is_relative_to(project)]


def find_tool(name: str, folders: list[Path]) -> Path | None:
    """Return the first matching program, or None if there is none."""
    # Windows marks programs by file ending, such as .exe. Other systems do not.
    endings = os.environ.get("PATHEXT", ".EXE").split(os.pathsep) if os.name == "nt" else [""]
    for folder in folders:
        for ending in endings:
            path = folder / (name + ending)
            if path.is_file() and os.access(path, os.X_OK):
                return path
    return None


def survey(project: Path) -> tuple[list[str], list[str]]:
    """Return the names of the tools found, then those missing."""
    folders = trusted_folders(project)
    found = [name for name in TOOLS if find_tool(name, folders)]
    return found, [name for name in TOOLS if name not in found]
