"""Find parts that stay on screen because a style cancels "hidden"."""

import re
from collections.abc import Iterator, Mapping

from groundwork.audit.leads import Lead
from groundwork.design.styles import only_styles, read_blocks

TAG = re.compile(r"""<([a-z][\w-]*)\b((?:"[^"]*"|'[^']*'|[^"'<>])*)>""", re.IGNORECASE)
NAME = re.compile(r"""\s(id|class|className)=(?:"([^"]*)"|'([^']*)')""")
QUOTED = re.compile(r""""[^"]*"|'[^']*'""")
HIDDEN = re.compile(r"(?:^|\s)hidden(?=[\s=/]|$)")
# The usual cure is one rule for everything: [hidden] { display: none !important }
CURE = re.compile(r"(?:^|[\s,}*])\[hidden\]\s*\{[^}]*display:\s*none\s*!important", re.IGNORECASE)
STYLES = (".css", ".scss", ".less")
PAGES = (".html", ".htm")


def find_hidden_names(files: Mapping[str, str]) -> set[str]:
    """Return ".name" or "#name" for each part of a page that can be hidden."""
    names: set[str] = set()
    for path, text in files.items():
        if not path.lower().endswith(PAGES):
            continue
        for _, inside in TAG.findall(text):
            if HIDDEN.search(QUOTED.sub("", inside)):
                for kind, double, single in NAME.findall(inside):
                    mark = "#" if kind == "id" else "."
                    names |= {mark + name for name in (double or single).split()}
    return names


def find_cancelled_hiding(files: Mapping[str, str]) -> Iterator[Lead]:
    """Yield each style that keeps a hidden part on screen.

    Browsers hide such parts with a weak "display: none", so any other display value wins.
    """
    names = find_hidden_names(files)
    if not names or any(CURE.search(text) for text in files.values()):
        return
    for path, text in files.items():
        is_page = path.lower().endswith(PAGES)
        if not is_page and not path.lower().endswith(STYLES):
            continue
        blocks = read_blocks(only_styles(text) if is_page else text)
        cured = {
            name
            for block in blocks
            if block.values.get("display", ("", 0))[0] == "none"
            for name in names
            if f"{name}[hidden]" in block.selector
        }
        for block in blocks:
            value, line = block.values.get("display", ("none", 0))
            last = {part.split()[-1] for part in block.selector.split(",") if part.strip()}
            stuck = sorted(name for name in names - cured if name in last)
            if value != "none" and stuck:
                note = f'"display: {value}" keeps {stuck[0]} on screen when it is marked hidden'
                yield Lead("COD-01", path, line, note)
