"""Look for likely faults in JavaScript, TypeScript and web pages."""

import re
from collections.abc import Iterator

from groundwork.audit.leads import Lead
from groundwork.states.script_reader import page_code
from groundwork.states.tokens import Token, split

# Page patterns: rule, note, and what to look for in the page itself.
PAGE_PATTERNS = [
    ("DES-05", "only a mouse can use this", r"<(?:div|span|li|p)\b(?![^>]*\brole=)[^>]*\bonclick="),
    ("DES-07", "this picture has no text", r"<img\b(?![^>]*\balt=)[^>]*>"),
    ("DES-07", "the page does not name its language", r"<html\b(?![^>]*\blang=)[^>]*>"),
]
PAGE_CHECKS = [(rule, note, re.compile(p, re.I | re.S)) for rule, note, p in PAGE_PATTERNS]


def check_token(tokens: list[Token], i: int) -> Iterator[tuple[str, str]]:
    """Yield the rule and note for each likely fault that starts at one word."""

    def text(k: int) -> str:
        return tokens[k].text if 0 <= k < len(tokens) else ""

    word, after = text(i), text(i + 1)
    if word == "catch":
        opener = i + 1 if after == "{" else i + 4 if after == "(" else -1
        if opener > 0 and text(opener) == "{" and text(opener + 1) == "}":
            yield "COD-05", "this failure is hidden"


CONTROL = re.compile(r"<(?:input|select|textarea)\b[^>]*>", re.I)
NEEDS_NO_LABEL = re.compile(
    r"(?i)aria-label|\btitle=|type=[\"']?(?:hidden|submit|button|reset|image)"
)


def find_unnamed_controls(path: str, text: str) -> Iterator[Lead]:
    """Yield form controls that a screen reader cannot name."""
    for match in CONTROL.finditer(text):
        before = text[: match.start()].lower()
        is_wrapped = before.rfind("<label") > before.rfind("</label")
        name = re.search(r"\bid=[\"']?([\w-]+)", match[0])
        has_label = name and re.search(rf"(?i)\bfor=[\"']?{re.escape(name[1])}\b", text)
        if not (is_wrapped or has_label or NEEDS_NO_LABEL.search(match[0])):
            line = before.count("\n") + 1
            yield Lead("DES-07", path, line, "this control has no label")


def find_script_faults(path: str, text: str) -> Iterator[Lead]:
    """Yield each likely fault in one script or page."""
    ending = path.rpartition(".")[2].lower()
    is_page = ending in {"html", "htm", "vue", "svelte"}
    if is_page or ending in {"jsx", "tsx"}:
        for rule, note, pattern in PAGE_CHECKS:
            for match in pattern.finditer(text):
                yield Lead(rule, path, text.count("\n", 0, match.start()) + 1, note)
    if ending in {"html", "htm"}:
        yield from find_unnamed_controls(path, text)
    tokens = split(page_code(text) if is_page else text)
    for i, token in enumerate(tokens):
        if token.kind in {"name", "text"}:
            for rule, note in check_token(tokens, i):
                yield Lead(rule, path, token.line, note)


STYLE_PATTERNS = [
    ("DES-01", "gradient text is a stock AI look", r"background-clip:\s*text"),
    ("DES-01", "glass panels are a stock AI look", r"backdrop-filter:\s*blur"),
    (
        "DES-01",
        "a purple gradient is a stock AI look",
        r"gradient\([^;]*(?:purple|violet|indigo|#(?:6366f1|8b5cf6|7c3aed|a855f7|667eea|764ba2))",
    ),
    ("DES-05", "keyboard users cannot see where they are", r"outline:\s*(?:none|0)\b"),
]
STYLE_CHECKS = [(rule, note, re.compile(p, re.I)) for rule, note, p in STYLE_PATTERNS]


def find_style_faults(path: str, text: str) -> Iterator[Lead]:
    """Yield design leads from styles."""
    for rule, note, pattern in STYLE_CHECKS:
        for match in pattern.finditer(text):
            yield Lead(rule, path, text.count("\n", 0, match.start()) + 1, note)
