"""The "gw design" commands."""

import argparse
import sys
import tempfile
import tomllib
from pathlib import Path

from groundwork.design.colour import SHAPE, TEXT, contrast, read_colour, shown
from groundwork.design.directions import (
    LAYOUTS,
    PALETTES,
    DesignError,
    load_directions,
    make_page,
)
from groundwork.files import show

GUIDE = PALETTES.parent / "design.md"
NEEDS_WORK = 1


def show_moods(mood: str | None) -> None:
    """List the starting points, or print one to copy and change."""
    text = PALETTES.read_text(encoding="utf-8")
    moods = tomllib.loads(text)
    if mood:
        start = text.index(f"[{mood}]")
        later = [at for other in moods if (at := text.find(f"\n[{other}]")) > start]
        print(text[start : min(later, default=len(text))].strip())
        return
    print("Starting points. Add --mood to print one.")
    for name, fields in moods.items():
        print(f"- {name}: {fields['about']}")
    print("Layouts: " + "; ".join(f"{name} ({about})" for name, about in LAYOUTS.items()))


def show_contrast(first: str, second: str) -> int:
    """Print the contrast of two colours, and what it is good enough for."""
    one, two = read_colour(first), read_colour(second)
    if not one or not two:
        raise DesignError("Write both colours in full, such as #1B2733")
    ratio = contrast(one, two)
    if ratio >= TEXT:
        use = "Good for all text"
    elif ratio >= SHAPE:
        use = "Only for large text, borders and icons"
    else:
        use = "Too faint for text or controls"
    print(f"{shown(ratio)}. {use}.")
    return 0 if ratio >= TEXT else NEEDS_WORK


def add_design_commands(parser: argparse.ArgumentParser) -> None:
    """Add "guide", "moods", "contrast" and "preview"."""
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("guide", help="show how to design a look. Read this first.")
    moods = actions.add_parser("moods", help="show palettes to start from")
    moods.add_argument("--mood", choices=list(tomllib.loads(PALETTES.read_text(encoding="utf-8"))))
    pair = actions.add_parser("contrast", help="check two colours")
    pair.add_argument("first")
    pair.add_argument("second")
    preview = actions.add_parser("preview", help="show directions on one page")
    preview.add_argument("directions", type=Path, help="a TOML file in the same form as a mood")


def run_design(options: argparse.Namespace) -> int:
    """Run one of the commands."""
    try:
        if options.action == "guide":
            print(GUIDE.read_text(encoding="utf-8"))
        elif options.action == "moods":
            show_moods(options.mood)
        elif options.action == "contrast":
            return show_contrast(options.first, options.second)
        else:
            sample, directions = load_directions(options.directions)
            folder = Path(tempfile.mkdtemp(prefix="groundwork-design-"))
            page = folder / "directions.html"
            page.write_text(make_page(sample, directions), encoding="utf-8")
            print(f"Every colour is clear enough to read. Directions: {len(directions)}.")
            print(f"Page for the user to open: {page}")
    except DesignError as error:
        print(f"{show(str(error))}.", file=sys.stderr)
        return NEEDS_WORK
    return 0
