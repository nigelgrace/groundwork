"""Checks colours, stock looks and the preview page."""

import re
import tomllib
from pathlib import Path

import pytest
from conftest import SHARED, run_gw
from groundwork.audit.scan import check_file
from groundwork.design.colour import contrast, faulty_pairs, read_colour, shown
from groundwork.design.directions import MAIN_COLOURS
from groundwork.design.hidden import find_cancelled_hiding
from groundwork.design.styles import find_style_faults

PALETTES = tomllib.loads((SHARED / "palettes.toml").read_text(encoding="utf-8"))
MOODS = [(mood, theme) for mood in PALETTES for theme in ("light", "dark")]


def faults(code: str, path: str = "a.css") -> list[tuple[str, int]]:
    """Return the rule and line of each lead."""
    return [(lead.rule, lead.line) for lead in find_style_faults(path, code)]


# Colours ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("#000", "#fff", "21 to 1"),
        ("#767676", "white", "4.5 to 1"),
        ("#777777", "#ffffff", "4.4 to 1"),
        ("#2980B9", "#FFFFFF", "4.3 to 1"),
        ("rgb(26 188 156)", "hsl(0, 0%, 100%)", "2.4 to 1"),
        ("oklch(0 0 0)", "oklch(100% 0 0 / 100%)", "21 to 1"),
    ],
)
def test_contrast_is_right(first: str, second: str, expected: str) -> None:
    """These match the published method. A near miss must not round up to a pass."""
    one, two = read_colour(first), read_colour(second)
    assert one
    assert two
    assert shown(contrast(one, two)) == expected


@pytest.mark.parametrize(
    "text", ["", "#12", "#00000080", "rgb(0 0 0 / 50%)", "transparent", "rgb(a, b, c)", "hsl(1)"]
)
def test_unclear_colours_are_left_out(text: str) -> None:
    """A guess would give a wrong answer."""
    assert read_colour(text) is None


@pytest.mark.parametrize(("mood", "theme"), MOODS)
def test_every_starter_palette_is_easy_to_see(mood: str, theme: str) -> None:
    """Accents are also used for links, so they must work as text too."""
    colours = PALETTES[mood][theme]
    assert faulty_pairs(colours) == []
    assert faulty_pairs({"text": colours["accent"], "background": colours["background"]}) == []


def test_no_starter_palette_uses_pure_black_or_violet() -> None:
    """Harsh black and stock violet are what the palettes exist to avoid."""
    for mood, theme in MOODS:
        colours = PALETTES[mood][theme]
        assert "#000000" not in colours.values()
        red, green, blue = read_colour(colours["accent"]) or (0, 0, 0)
        assert not (blue > green and red > green), f"The {mood} accent is violet"


# Style files ------------------------------------------------------------------

DARK = "@media (prefers-color-scheme: dark) { :root { --ink: #333; } }"

FAULTY = {
    "faint text": ("p { color: #aaa; background: #fff }", "DES-06"),
    "faint through variables": (
        ":root { --ink: #999; --page: #fff } p { color: var(--ink); background: var(--page) }",
        "DES-06",
    ),
    "faint in the dark theme only": (
        f":root {{ --ink: #eee }} {DARK} p {{ color: var(--ink); background: #222 }}",
        "DES-06",
    ),
    "a named pair": (":root { --card: #fff; --card-foreground: #bbb }", "DES-06"),
    "no background of its own": (".hint { color: #bbb }", "DES-06"),
    "gradient text": ("h1 { background-clip: text }", "DES-01"),
    "a side bar": (".note { border-left: 4px solid #333 }", "DES-01"),
    "violet": (":root { --main: #6366f1 }", "DES-01"),
    "pills": ("a { border-radius: 999px } " * 4, "DES-01"),
    "all centred": ("a { text-align: center } " * 5, "DES-01"),
    "colours typed in": (
        "".join(f"a{n} {{ border-color: #{n}{n}{n} }} " for n in range(1, 7)),
        "DES-02",
    ),
    "movement": ("a { animation: spin 1s infinite }", "DES-08"),
}

GOOD = {
    "clear text": "p { color: #333; background: #fff }",
    "pale text on a dark page": "body { background: #111 } .hint { color: #bbb }",
    "pale text, dark footer": "footer { background: #222 } footer a { color: #bbb }",
    "a thin line": "td { border-left: 1px solid #333 }",
    "one pill": "a { border-radius: 999px }",
    "a round photo": "img { border-radius: 50% }",
    "colours in one list": (":root {" + "".join(f"--c{n}: #{n}{n}{n};" for n in range(1, 9)) + "}"),
    "calm movement": "a { animation: x 1s } @media (prefers-reduced-motion: reduce) { a {} }",
    "a comment": "/* p { color: #aaa; background: #fff } */",
    "a loop": ":root { --a: var(--b); --b: var(--a) } p { color: var(--a); background: #fff }",
    "broken": "p { color: #333; } } } { background",
}


@pytest.mark.parametrize(("code", "rule"), FAULTY.values(), ids=FAULTY)
def test_faulty_styles_are_noticed(code: str, rule: str) -> None:
    """Each fault must lead to the right rule."""
    assert {found for found, _ in faults(code)} == {rule}


@pytest.mark.parametrize("code", GOOD.values(), ids=GOOD)
def test_good_styles_are_left_alone(code: str) -> None:
    """Contrast is a High rule, so each false alarm must be answered."""
    assert faults(code) == []


def test_styles_in_a_page_keep_their_line_numbers() -> None:
    """Only the style part of a page is read as styles."""
    page = "<p>a { color: red }</p>\n<style>\n\n.a { color: #ccc }\n</style>"
    assert faults(page, "a.html") == [("DES-06", 4)]


BAR = '<div id="bar" class="note wide" hidden>'
FLEX = "p { margin: 0 }\n.note { display: flex }"


@pytest.mark.parametrize(
    ("page", "styles", "lines"),
    [
        (BAR, FLEX, [2]),
        (BAR, "@media print { #bar { display: grid } }", [1]),
        (BAR, FLEX + " [hidden] { display: none !important }", []),
        (BAR, FLEX + " .note[hidden] { display: none }", []),
        (BAR, ".note { display: none } .note b { display: block }", []),
        (BAR.replace(" hidden", ""), FLEX, []),
        (BAR.replace(" hidden", ' aria-hidden="true" title="now hidden here"'), FLEX, []),
        ('<input type="hidden" class="note">', FLEX, []),
    ],
)
def test_hidden_parts_must_really_hide(page: str, styles: str, lines: list[int]) -> None:
    """The first sample app showed an empty warning bar for this reason."""
    leads = list(find_cancelled_hiding({"a.html": page, "a.css": styles}))
    assert [(lead.rule, lead.path, lead.line) for lead in leads] == [
        ("COD-01", "a.css", line) for line in lines
    ]


def test_emoji_icons_written_by_a_script_are_noticed() -> None:
    """Many pages are written by a script, so the style files never show these."""
    code = "// A note\nli.innerHTML = '<span class=\"badge\">\u2600 Outdoors</span>';\n"
    assert [(lead.rule, lead.line) for lead in check_file("a.js", ".js", code)] == [("DES-01", 2)]
    assert check_file("a.js", ".js", "const sun = '\u2600';\n") == []


def test_stock_looks_in_react_are_noticed() -> None:
    """Tailwind puts the look in the class names."""
    code = '<h1 className="bg-gradient-to-r from-purple-500 to-pink-500 bg-clip-text">Hi</h1>'
    assert faults(code, "a.jsx") == [("DES-01", 1), ("DES-01", 1)]
    assert faults("<button>\U0001f680 Start</button>", "a.jsx") == [("DES-01", 1)]


# Commands ---------------------------------------------------------------------


def gw(folder: Path, *args: str) -> tuple[int, str]:
    """Run a design command, and return the code and everything it printed."""
    result = run_gw("design", *args, cwd=folder)
    return result.returncode, result.stdout + result.stderr


def test_contrast_says_what_a_pair_is_good_for(tmp_path: Path) -> None:
    """The model must not have to remember the limits."""
    assert gw(tmp_path, "contrast", "#1B2733", "#fff")[0] == 0
    assert "large text" in gw(tmp_path, "contrast", "#2980B9", "#fff")[1]
    assert "Too faint" in gw(tmp_path, "contrast", "#1ABC9C", "#fff")[1]
    assert gw(tmp_path, "contrast", "sky", "#fff")[0] == 1


SEEDS = {
    "calm": ("#F2F7F0", "#2F5D3A", "#8A3B12", "#101A13", "#27472F", "#F0A070"),
    "editorial": ("#F7F1E1", "#DCC9A0", "#7A2E2E", "#14120E", "#33291A", "#E8A0A0"),
}


def write_directions(folder: Path, sample: str = "") -> Path:
    """Save two directions, starting from moods and changing the main colours."""
    parts = [sample]
    for mood, new in SEEDS.items():
        halves = gw(folder, "moods", "--mood", mood)[1].partition(f"[{mood}.dark]")
        light, dark = halves[0], halves[2]
        for role, day, night in zip(MAIN_COLOURS, new[:3], new[3:], strict=True):
            light = re.sub(rf'(?m)^{role} = ".*"', f'{role} = "{day}"', light)
            dark = re.sub(rf'(?m)^{role} = ".*"', f'{role} = "{night}"', dark)
        text = light + halves[1] + dark
        extra = 'detail = "A row of drills in the soil"\nstyles = "li::before { content: none; }"\n'
        parts.append(text.replace("corners", extra + "corners", 1))
    path = folder / "directions.toml"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def test_the_preview_shows_every_direction(tmp_path: Path) -> None:
    """The page needs nothing online, and shows the user's own content safely."""
    sample = '[sample]\nname = "Seed <box>"\naction = "Add"\n'
    sample += 'items = ["<script>x</script> | Sow in May"]\n'
    code, output = gw(tmp_path, "preview", str(write_directions(tmp_path, sample)))
    assert code == 0, output
    page = Path(output.split("open: ")[1].strip()).read_text(encoding="utf-8")
    assert page.count('<section class="app') == 2 * len(SEEDS)
    assert "<small>Sow in May</small>" in page
    assert "From the subject: A row of drills" in page
    assert ".look-2 { li::before" in page
    assert "Seed &lt;box&gt;" in page
    assert "<script" not in page
    assert not re.search(r"https?://|@import|url\(", page)
    ids = re.findall(r'id="([^"]+)"', page)
    assert len(ids) == len(set(ids)) == 2 * len(SEEDS)


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ('text = "#1B2733"', 'text = "#C0C8D0"', "text #C0C8D0 on background"),
        ('layout = "workspace"', 'layout = "spiral"', "choose a layout"),
        ("corners = 10", "corners = 900", "corners"),
        ('font = "system-ui, sans-serif"', 'font = "x;} body{"', "font list"),
        ('error = "#B3261E"', 'error = "red;}"', "as a colour"),
        ('error = "#B3261E"\n', "", "needs these colours"),
        ("[calm]", "[calm", "not valid TOML"),
        ('"#2F5D3A"', '"#21618C"', "still has the structure of the calm"),
        ('"#7A2E2E"', '"#0b7a63"', "still has the accent of the calm"),
        ('detail = "A row of drills in the soil"\n', "", 'needs "detail"'),
        ('styles = "li::before { content: none; }"\n', "", 'needs "styles"'),
        ("{ content: none; }", "{ background: url(//x.example) }", "nothing loaded"),
        ("{ content: none; }", "} body { color: red", "matching brackets"),
        ("{ content: none; }", "</style>", "nothing loaded"),
        ("{ content: none; }", "{ border-left: 4px solid red }", "bar down one side"),
    ],
)
def test_a_faulty_direction_is_refused(tmp_path: Path, old: str, new: str, problem: str) -> None:
    """The user must never choose colours that cannot be read."""
    path = write_directions(tmp_path)
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    code, output = gw(tmp_path, "preview", str(path))
    assert (code, problem in output) == (1, True), output
