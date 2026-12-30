"""Load design directions and show them on one page, so that the user can choose."""

import re
import tomllib
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from groundwork.design.colour import ROLES, faulty_pairs, read_colour
from groundwork.design.styles import CHECKS
from groundwork.files import read_text

PALETTES = Path(__file__).resolve().parents[2] / "palettes.toml"
STYLES = PALETTES.with_name("preview.css")
LAYOUTS = {
    "reading": "one narrow column, for text",
    "workspace": "a side menu beside the work",
    "dashboard": "small panels, packed close together",
    "gallery": "large tiles in a grid",
}
THEMES = ("light", "dark")
EXTRA_ROLES = {"border"}
FONT = re.compile(r"[\w\s,'-]{1,200}")
MOST_CORNERS = 40
LONGEST_STYLES = 2_000
# Styles from a direction may draw on this page only. They may not load or hide anything.
BANNED_STYLES = re.compile(r"[<\\]|url\(|@import|image-set|expression", re.IGNORECASE)
# These set the mood, so a direction that keeps them is a copy of a starting point.
MAIN_COLOURS = ("background", "structure", "accent")
MOST_ITEMS = 6

SAMPLE = {
    "name": "Your app",
    "action": "Add an item",
    "items": ["First thing | A short detail", "Second thing | A short detail"],
}


class DesignError(ValueError):
    """A design file is wrong. The message says what to fix."""


@dataclass(frozen=True)
class Direction:
    """One way the app could look."""

    name: str
    about: str
    # The part taken from the subject, in words, and the styles that draw it.
    detail: str
    styles: str
    layout: str
    font: str
    title_font: str
    corners: int
    themes: dict[str, dict[str, str]]


def get_text(data: dict[str, Any], field: str, where: str) -> str:
    """Return a short piece of text."""
    value = data.get(field)
    if not isinstance(value, str) or not value.isprintable() or not 0 < len(value) <= 200:
        raise DesignError(f'{where} needs "{field}", in up to 200 characters')
    return value


def read_theme(data: object, where: str) -> dict[str, str]:
    """Return the colours in one theme, checking that each can be read."""
    if not isinstance(data, dict):
        raise DesignError(f"{where} must list its colours")
    wanted = {*ROLES, *EXTRA_ROLES}
    missing = sorted(wanted - set(data))
    if missing or set(data) - wanted:
        names = ", ".join(sorted(wanted))
        raise DesignError(f"{where} needs these colours, and no others: {names}")
    for role, value in data.items():
        if not isinstance(value, str) or not value.startswith("#") or not read_colour(value):
            raise DesignError(f'{where}: write "{role}" as a colour such as #1B2733')
    problems = faulty_pairs(data)
    if problems:
        raise DesignError(f"{where}: {problems[0]}")
    return {str(role): str(value) for role, value in data.items()}


def check_styles(styles: str, where: str) -> None:
    """Refuse styles that could load something, or reach past their own direction."""
    depth, lowest = 0, 0
    for char in styles:
        depth += {"{": 1, "}": -1}.get(char, 0)
        lowest = min(lowest, depth)
    if len(styles) > LONGEST_STYLES or BANNED_STYLES.search(styles) or depth or lowest:
        raise DesignError(
            f"{where}: write the styles in up to {LONGEST_STYLES} characters, with matching "
            "brackets and nothing loaded from a file or website"
        )


def check_looks(styles: str, where: str) -> None:
    """Refuse stock looks here, before the user can choose one."""
    for rule, note, pattern in CHECKS:
        if rule == "DES-01" and pattern.search(styles):
            raise DesignError(f"{where}: {note}. Draw something from the subject instead")


def check_is_new(themes: dict[str, dict[str, str]], where: str) -> None:
    """Refuse the starting colours. If every app kept them, they would be a stock look too."""
    moods = tomllib.loads(PALETTES.read_text(encoding="utf-8"))
    for theme, colours in themes.items():
        for mood, start in moods.items():
            same = [
                role for role in MAIN_COLOURS if colours[role].lower() == start[theme][role].lower()
            ]
            if same:
                raise DesignError(
                    f"{where} {theme} still has the {' and '.join(same)} of the {mood} starting "
                    "point. Choose colours that come from the subject"
                )


def read_direction(name: str, data: object) -> Direction:
    """Return one checked direction."""
    if not isinstance(data, dict):
        raise DesignError(f"{name} must be a section")
    where = f'"{name}"'
    layout = get_text(data, "layout", where)
    if layout not in LAYOUTS:
        raise DesignError(f"{where}: choose a layout from {', '.join(LAYOUTS)}")
    font, title_font = get_text(data, "font", where), get_text(data, "title_font", where)
    if not (FONT.fullmatch(font) and FONT.fullmatch(title_font)):
        raise DesignError(f"{where}: a font list can hold only names, commas and single quotes")
    corners = data.get("corners")
    if not isinstance(corners, int) or not 0 <= corners <= MOST_CORNERS:
        raise DesignError(f'{where} needs "corners", from 0 to {MOST_CORNERS}')
    themes = {t: read_theme(data[t], f"{where} {t}") for t in THEMES if t in data}
    if not themes:
        raise DesignError(f'{where} needs a "light" or "dark" section')
    check_is_new(themes, where)
    about, detail = get_text(data, "about", where), get_text(data, "detail", where)
    styles = data.get("styles")
    if not isinstance(styles, str) or not styles.strip():
        raise DesignError(f'{where} needs "styles", to draw the detail from the subject')
    check_styles(styles, where)
    check_looks(styles, where)
    return Direction(name, about, detail, styles, layout, font, title_font, corners, themes)


def load_directions(path: Path) -> tuple[dict[str, Any], list[Direction]]:
    """Return the sample content, then each direction."""
    text = read_text(path)
    try:
        data = tomllib.loads(text or "")
    except tomllib.TOMLDecodeError as error:
        raise DesignError(f"{path.name} is not valid TOML: {error}") from None
    if not data:
        raise DesignError(f"There are no directions to read in {path.name}")
    given = data.pop("sample", {})
    sample = SAMPLE | (given if isinstance(given, dict) else {})
    items = sample["items"]
    is_list = isinstance(items, list) and all(isinstance(item, str) for item in items)
    if not is_list or not 0 < len(items) <= MOST_ITEMS:
        raise DesignError(f'"sample" needs 1 to {MOST_ITEMS} "items", as text')
    for field in ("name", "action"):
        get_text(sample, field, '"sample"')
    return sample, [read_direction(name, part) for name, part in data.items()]


# The page ---------------------------------------------------------------------


def show_app(direction: Direction, theme: str, sample: dict[str, Any], number: int) -> str:
    """Return a small sample screen in one theme."""
    colours = direction.themes[theme]
    values = {role.replace(" ", "-"): value for role, value in colours.items()}
    values |= {"font": direction.font, "title": direction.title_font}
    values["corners"] = f"{direction.corners}px"
    style = escape(";".join(f"--{name}:{value}" for name, value in values.items()))
    pairs = [item.partition("|") for item in sample["items"]]
    items = "".join(
        f"<li><b>{escape(name.strip())}</b><small>{escape(more.strip())}</small></li>"
        for name, _, more in pairs
    )
    field = f"field-{number}-{theme}"
    names = f"app {direction.layout} look-{number}"
    return f"""<section class="{names}" style="{style}" aria-label="{theme}">
<nav><span>Home</span><span>Search</span></nav><div class="page">
<h3>{escape(sample["name"])}</h3><p>Quiet text looks like this.</p><ul>{items}</ul>
<label for="{field}">Name</label><input id="{field}">
<button type="button">{escape(sample["action"])}</button>
<div class="notes"><b class="success">Saved</b><b class="warning">Not saved yet</b>
<b class="error">Could not save. Try again</b></div></div></section>"""


def make_page(sample: dict[str, Any], directions: list[Direction]) -> str:
    """Return a page that shows every direction."""
    parts, styles = [], STYLES.read_text(encoding="utf-8")
    for number, direction in enumerate(directions, start=1):
        apps = "".join(show_app(direction, theme, sample, number) for theme in direction.themes)
        styles += f"\n.look-{number} {{ {direction.styles} }}"
        title = direction.name.replace("_", " ").capitalize()
        parts.append(
            f'<div class="pick"><h2>{number}. {escape(title)}</h2>'
            f"<p>{escape(direction.about)}</p>"
            f"<p>From the subject: {escape(direction.detail)}</p></div>"
            f"<div class=two>{apps}</div>"
        )
    title = f"{escape(sample['name'])}: design directions"
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width">'
        f"<title>{title}</title><style>{styles}</style></head><body><main><h1>{title}</h1>"
        "<p>These show colour, type and layout only. The real screens come later.</p>"
        f"{''.join(parts)}</main></body></html>"
    )
