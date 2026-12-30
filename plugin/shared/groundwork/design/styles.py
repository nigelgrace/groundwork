"""Look for contrast faults and stock looks in style files and pages."""

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field

from groundwork.audit.leads import Lead
from groundwork.design.colour import HEX, TEXT, contrast, read_colour, shown

# Violets that many AI-made pages use when nobody chose a colour.
STOCK_VIOLET = r"#(?:6366f1|8b5cf6|7c3aed|a855f7|667eea|764ba2|4f46e5|818cf8)"
EMOJI = "[\u2302\U0001f300-\U0001faff\u2600-\u26ff\u2728\u2705\u274c\u2b50]"

# Rule, note, and what to look for. Each match is a lead.
PATTERNS = [
    ("DES-01", "gradient text is a stock AI look", r"background-clip:\s*text|\bbg-clip-text\b"),
    ("DES-01", "glass panels are a stock AI look", r"backdrop-filter:\s*blur|\bbackdrop-blur\b"),
    (
        "DES-01",
        "a purple gradient is a stock AI look",
        rf"gradient\([^;]*(?:purple|violet|indigo|{STOCK_VIOLET})"
        r"|\b(?:from|via)-(?:purple|violet|indigo|fuchsia)-\d+",
    ),
    ("DES-05", "keyboard users cannot see where they are", r"outline:\s*(?:none|0)\b"),
    (
        "DES-01",
        "a coloured bar down one side is a stock AI look",
        r"border-(?:left|right|inline-start)(?:-width)?:\s*(?:[3-9]|1\d)px"
        r"|\bborder-l-(?:[348]|\[\dpx\])",
    ),
    (
        "DES-01",
        "an emoji stands in for an icon",
        rf"<(?:button|h[1-6]|span|div|i|li)\b[^>]*>\s*{EMOJI}",
    ),
]
CHECKS = [(rule, note, re.compile(p, re.IGNORECASE)) for rule, note, p in PATTERNS]

# These are fine once or twice. Used all over, they are a habit and not a choice.
HABITS = [
    (
        "DES-01",
        "pill shapes everywhere are a stock look",
        r"border-radius:\s*(?:\d{3,}px|50r?em)",
        4,
    ),
    ("DES-01", "centring everything is a stock look", r"text-align:\s*center", 5),
    ("DES-01", "this violet is a common default, so check it was chosen", STOCK_VIOLET, 1),
]
MOST_LOOSE_COLOURS = 6
MOVES = re.compile(r"@keyframes|\banimation:|scroll-behavior:\s*smooth", re.IGNORECASE)
CALMS = re.compile(r"prefers-reduced-motion", re.IGNORECASE)
STYLE_TAG = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.DOTALL | re.IGNORECASE)
VARIABLE = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\))?)\s*)?\)")


@dataclass
class Block:
    """One set of styles, and where each value is."""

    selector: str
    values: dict[str, tuple[str, int]] = field(default_factory=dict)


def only_styles(text: str) -> str:
    """Blank out everything in a page except its styles, keeping the line numbers."""
    parts, last = [], 0
    for match in STYLE_TAG.finditer(text):
        parts += [re.sub(r"[^\n]", " ", text[last : match.start(1)]), match[1]]
        last = match.end(1)
    return "".join([*parts, re.sub(r"[^\n]", " ", text[last:])])


def read_blocks(text: str) -> list[Block]:
    """Split styles into blocks. Blocks inside others keep both names."""
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=re.DOTALL)
    blocks: list[Block] = []
    open_blocks: list[Block] = []
    start, line = 0, 1
    for match in re.finditer(r"[{};]", text):
        piece = text[start : match.start()]
        first = line + piece[: len(piece) - len(piece.lstrip())].count("\n")
        line += piece.count("\n")
        start = match.end()
        if match[0] == "{":
            outer = open_blocks[-1].selector + " " if open_blocks else ""
            block = Block(outer + " ".join(piece.split()))
            blocks.append(block)
            open_blocks.append(block)
            continue
        name, colon, value = piece.partition(":")
        if colon and open_blocks:
            clean = value.replace("!important", "").strip()
            open_blocks[-1].values[name.strip().lower()] = (clean, first)
        if match[0] == "}" and open_blocks:
            open_blocks.pop()
    return blocks


def resolve(value: str, variables: dict[str, str]) -> str:
    """Replace var(--name) with its value. Stop after a few steps, in case of a loop."""
    for _ in range(5):
        match = VARIABLE.search(value)
        if not match:
            break
        found = variables.get(match[1], match[2] or "")
        value = value[: match.start()] + found + value[match.end() :]
    return value.strip()


def find_themes(blocks: list[Block]) -> list[dict[str, str]]:
    """Return the variables in each theme. The first is the usual one."""
    usual: dict[str, str] = {}
    others: list[dict[str, str]] = []
    for block in blocks:
        own = {name: value for name, (value, _) in block.values.items() if name[:2] == "--"}
        if re.fullmatch(r":root|html|body|:host|:root,\s*:host", block.selector):
            usual |= own
        elif own:
            others.append(own)
    return [usual, *(usual | other for other in others)]


def pair_problem(front: str, back: str, themes: list[dict[str, str]]) -> str | None:
    """Return the worst contrast if any theme makes this text hard to read."""
    ratios = []
    for theme in themes:
        first, second = read_colour(resolve(front, theme)), read_colour(resolve(back, theme))
        if first and second:
            ratios.append(contrast(first, second))
    if ratios and min(ratios) < TEXT:
        return f"this text has a contrast of {shown(min(ratios))}, and small text needs 4.5"
    return None


def find_faint_text(path: str, blocks: list[Block], theme: dict[str, str]) -> Iterator[Lead]:
    """Yield text with no background of its own, if it is faint on every one in the file."""
    has_own, backs = set(), []
    for block in blocks:
        back = block.values.get("background-color") or block.values.get("background")
        if back:
            has_own.add(block.selector)
            backs.append(read_colour(resolve(back[0], theme)))
    if not any(re.search(r"\b(?:body|html)\b|:root", selector) for selector in has_own):
        backs.append((1.0, 1.0, 1.0))
    for block in blocks:
        value, line = block.values.get("color", ("", 0))
        front = read_colour(resolve(value, theme))
        if not front or block.selector in has_own:
            continue
        ratios = [contrast(front, back) for back in backs if back]
        if ratios and max(ratios) < TEXT:
            note = f"at best, this text has a contrast of {shown(max(ratios))}. It needs 4.5"
            yield Lead("DES-06", path, line, note)


def find_contrast(path: str, blocks: list[Block]) -> Iterator[Lead]:
    """Yield text that is hard to read against the background set with it."""
    themes = find_themes(blocks)
    for block in blocks:
        colour, line = block.values.get("color", ("", 0))
        back = block.values.get("background-color") or block.values.get("background")
        if colour and back and (problem := pair_problem(colour, back[0], themes)):
            yield Lead("DES-06", path, line, problem)
    yield from find_faint_text(path, blocks, themes[0])
    # shadcn/ui and others name pairs "--card" and "--card-foreground".
    for block in blocks:
        for name, (_, line) in block.values.items():
            base = name.removesuffix("-foreground")
            if name == base or name[:2] != "--":
                continue
            base = "--background" if base == "-" else base
            theme = [t for t in themes if all(t.get(n) == v for n, (v, _) in block.values.items())]
            problem = pair_problem(f"var({name})", f"var({base})", theme)
            if problem:
                yield Lead("DES-06", path, line, problem)


def find_loose_colours(path: str, blocks: list[Block]) -> Iterator[Lead]:
    """Yield one lead if many colours are typed in where they are used."""
    loose = Counter[str]()
    lines = []
    for block in blocks:
        for name, (value, line) in block.values.items():
            colours = HEX.findall(value) if name[:2] != "--" else []
            loose.update(colour.lower() for colour in colours)
            lines += [line] * len(colours)
    if len(loose) >= MOST_LOOSE_COLOURS:
        note = f"{len(loose)} colours are typed in directly, not taken from one shared list"
        yield Lead("DES-02", path, lines[0], note)


def find_emoji_icons(path: str, text: str) -> Iterator[Lead]:
    """Yield emoji used as icons in a page that a script writes."""
    for rule, note, pattern in CHECKS:
        if "emoji" in note:
            for match in pattern.finditer(text):
                yield Lead(rule, path, text.count("\n", 0, match.start()) + 1, note)


def find_style_faults(path: str, text: str) -> Iterator[Lead]:
    """Yield design leads from a style file or page."""
    for rule, note, pattern in CHECKS:
        for match in pattern.finditer(text):
            yield Lead(rule, path, text.count("\n", 0, match.start()) + 1, note)
    for rule, note, habit, most in HABITS:
        found = list(re.finditer(habit, text, re.IGNORECASE))
        if len(found) >= most:
            yield Lead(rule, path, text.count("\n", 0, found[0].start()) + 1, note)
    moves = MOVES.search(text)
    if moves and not CALMS.search(text):
        line = text.count("\n", 0, moves.start()) + 1
        yield Lead("DES-08", path, line, "this moves even for people who ask for less movement")
    is_page = path.lower().endswith((".html", ".htm", ".vue", ".svelte"))
    if is_page or path.lower().endswith((".css", ".scss", ".less")):
        blocks = read_blocks(only_styles(text) if is_page else text)
        yield from find_contrast(path, blocks)
        yield from find_loose_colours(path, blocks)
