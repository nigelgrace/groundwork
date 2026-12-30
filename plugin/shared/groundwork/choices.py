"""Recommend a language for a new project, and compare it with what is installed."""

import os
import platform
import tomllib
from dataclasses import dataclass
from pathlib import Path

from groundwork.languages import find_languages
from groundwork.tools import find_tool, trusted_folders

CHOICES_FILE = Path(__file__).resolve().parents[1] / "languages.toml"
CODE_NAMES = {"python": "Python", "javascript": "JavaScript", "typescript": "TypeScript"}


@dataclass(frozen=True)
class Program:
    """Something a language needs, the commands that show it is there, and where to get it."""

    name: str
    commands: tuple[str, ...]
    site: str


PROGRAMS = {
    "python": Program("Python", (), "https://www.python.org/downloads/"),
    "node": Program("Node", ("node",), "https://nodejs.org/"),
    "powershell": Program(
        "PowerShell",
        ("pwsh", "powershell"),
        "https://learn.microsoft.com/powershell/scripting/install/installing-powershell",
    ),
    "dotnet": Program("the .NET SDK", ("dotnet",), "https://dotnet.microsoft.com/download"),
    "swift": Program("Swift", ("swift",), "https://www.swift.org/install/"),
}


@dataclass(frozen=True)
class Option:
    """One language that would work, and what it costs to choose it."""

    language: str
    needs: tuple[str, ...]
    why: str
    gives_up: str


@dataclass(frozen=True)
class Kind:
    """One kind of project, with its options in order. The best comes first."""

    about: str
    is_clear_gain: bool
    options: tuple[Option, ...]


def load_kinds() -> dict[str, Kind]:
    """Return every kind of project we have advice for."""
    data = tomllib.loads(CHOICES_FILE.read_text(encoding="utf-8"))
    return {
        name: Kind(
            fields["about"],
            fields["gain"] == "clear",
            tuple(
                Option(o["language"], tuple(o["needs"]), o["why"], o.get("gives_up", ""))
                for o in fields["options"]
            ),
        )
        for name, fields in data.items()
    }


def can_build(name: str, program: Path) -> bool:
    """Return False for .NET without its "sdk" folder, which can run apps but not make them."""
    return name != "dotnet" or (program.resolve().parent / "sdk").is_dir()


def installed(project: Path) -> set[str]:
    """Return the programs that are installed. Python must be, as it runs this."""
    folders = trusted_folders(project)
    found = {"python"}
    for name, program in PROGRAMS.items():
        paths = [path for c in program.commands if (path := find_tool(c, folders))]
        if any(can_build(name, path) for path in paths):
            found.add(name)
    return found


def advice(kind: Kind, found: set[str]) -> list[str]:
    """Return the recommendation, one line at a time."""
    best = kind.options[0]
    missing = [PROGRAMS[need] for need in best.needs if need not in found]
    lines = [f"Best choice: {best.language}. {best.why}"]
    if not missing:
        needs = " and ".join(PROGRAMS[need].name for need in best.needs)
        lines.append(f"Ready to use: {f'{needs} is installed' if needs else 'it needs nothing'}.")
        return lines
    for program in missing:
        lines.append(f"Not installed: {program.name}. Official site: {program.site}")
    ready = next((o for o in kind.options if set(o.needs) <= found), None)
    if ready is None:
        lines.append("Nothing installed suits this kind of project.")
        return lines
    lines.append(f"Best choice with what is installed: {ready.language}. {ready.why}")
    lines.append(f"What that gives up: {ready.gives_up}")
    if kind.is_clear_gain:
        lines.append("Recommend the best choice, show both, and let the user decide.")
    else:
        lines.append("Both suit this well, so recommend the installed one. Mention the other.")
    return lines


def show_languages(project: Path, name: str | None) -> None:
    """Print the advice for one kind of project, or list the kinds."""
    kinds = load_kinds()
    found = installed(project)
    existing = [CODE_NAMES[x] for x in CODE_NAMES if x in find_languages(project)]
    if existing:
        print(f"Code already here: {', '.join(existing)}. Keep to it, unless the user disagrees.")
    if name:
        print(f"Kind of project: {kinds[name].about}")
        print("\n".join(advice(kinds[name], found)))
    else:
        print("Kinds of project, for --kind:")
        for key, kind in kinds.items():
            print(f"- {key}: {kind.about}")
        print("If none fits, use your own judgement, and say so.")
    print(f"Installed: {', '.join(PROGRAMS[n].name for n in PROGRAMS if n in found)}.")
    system = {"nt": "Windows"}.get(os.name) or platform.system()
    print(f"This computer runs {system}. Groundwork never installs anything.")
