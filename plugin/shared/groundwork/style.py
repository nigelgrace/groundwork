"""Load style preferences: the project's, the user's or the default.

A project's style file is outside text. A hostile project could use it to send
instructions to the AI tool. So we accept only short, single-line preferences in
a fixed format, and use the default if anything is wrong.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from groundwork.rules import RULES_FOLDER, TYPES

PROJECT_FILE = "groundwork-style.toml"
USER_FILE = ".groundwork/style.toml"
DEFAULT_SOURCE = "the Groundwork style"

MOST_BYTES = 20_000
MOST_PREFERENCES = 30
MOST_CHARACTERS = 300


@dataclass(frozen=True)
class Preference:
    """One choice about looks or wording."""

    id: str
    types: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class Style:
    """The preferences in use, where they came from, and any file we had to ignore."""

    source: str
    preferences: tuple[Preference, ...]
    problem: str | None = None


def read_preferences(path: Path) -> tuple[Preference, ...]:
    """Return the preferences in a style file. Raise ValueError if any part is wrong."""
    with path.open("rb") as file:
        raw = file.read(MOST_BYTES + 1)
    if len(raw) > MOST_BYTES:
        raise ValueError("it is too large")
    # Both decoding errors are kinds of ValueError.
    data = tomllib.loads(raw.decode("utf-8"))
    if not 0 < len(data) <= MOST_PREFERENCES:
        raise ValueError("it has no preferences, or too many")
    return tuple(read_preference(key, fields) for key, fields in data.items())


def read_preference(key: str, fields: object) -> Preference:
    """Return one preference. Raise ValueError if its format is wrong."""
    if not re.fullmatch(r"STY-\d\d", key) or not isinstance(fields, dict):
        raise ValueError("an ID is wrong")
    types, text = fields.get("types"), fields.get("text")
    if not isinstance(types, list) or not types or any(t not in ("all", *TYPES) for t in types):
        raise ValueError("a project type is wrong")
    # isprintable refuses line breaks, which could make text look like a separate rule.
    if not isinstance(text, str) or not text.isprintable() or not 0 < len(text) <= MOST_CHARACTERS:
        raise ValueError("a preference is empty, too long or not plain text")
    return Preference(key, tuple(types), text)


def default_style() -> Style:
    """Return the style that ships with Groundwork."""
    return Style(DEFAULT_SOURCE, read_preferences(RULES_FOLDER / "house-style.toml"))


def load_style(project: Path, home: Path) -> Style:
    """Return the project's style, or the user's, or the default."""
    for folder, name in ((project, PROJECT_FILE), (home, USER_FILE)):
        path = folder / name
        if not path.is_file():
            continue
        try:
            return Style(name, read_preferences(path))
        except (OSError, ValueError):
            # Do not show the error's own text, because it can quote the file.
            problem = f"{name} was ignored because its format is wrong."
            return Style(DEFAULT_SOURCE, default_style().preferences, problem)
    return default_style()
