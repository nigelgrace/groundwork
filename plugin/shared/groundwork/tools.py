"""Find which code-checking tools the user has installed.

This module only looks for tools. It never runs or installs them.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Tool:
    """A checking tool, what it finds, and the languages it suits. None means any project."""

    finds: str
    languages: frozenset[str] | None = None


TOOLS = {
    "gitleaks": Tool("exposed passwords and keys"),
    "semgrep": Tool("security mistakes"),
    "ruff": Tool("common Python mistakes", frozenset({"python"})),
    "mypy": Tool("Python type mistakes", frozenset({"python"})),
    "eslint": Tool("common JavaScript mistakes", frozenset({"javascript", "typescript"})),
    "tsc": Tool("TypeScript type mistakes", frozenset({"typescript"})),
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


def survey(project: Path, languages: set[str]) -> tuple[list[str], list[str]]:
    """Return the tools found, then those missing, for the project's languages."""
    folders = trusted_folders(project)
    useful = [n for n, t in TOOLS.items() if t.languages is None or t.languages & languages]
    found = [name for name in useful if find_tool(name, folders)]
    return found, [name for name in useful if name not in found]
