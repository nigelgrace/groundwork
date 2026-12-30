"""Split JavaScript and TypeScript into words and symbols.

Python has no built-in way to read JavaScript. This is not a full parser. It
finds the pieces we need, and prefers an extra false match to a missed change.
"""

import re
from dataclasses import dataclass

KEYWORDS = frozenset(
    "await break case catch class const continue delete do else export extends finally for "  # noqa: SIM905
    "function if import in instanceof let new of return static switch throw try typeof var "
    "void while with yield".split()
)

# Longest first, so that "===" is not read as "==" and "=".
SYMBOLS = (
    *(">>>=", "...", "===", "!==", "**=", "<<=", ">>=", ">>>", "&&=", "||=", "??="),
    *("=>", "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++", "--", "**", "<<", ">>"),
    *("+=", "-=", "*=", "/=", "%=", "&=", "|=", "^="),
)

SPACE = re.compile(r"\s+")
NAME = re.compile(r"#?[^\W\d][\w$]*|[$][\w$]*")
NUMBER = re.compile(r"\d[\w.]*|\.\d[\w]*")
SYMBOL = re.compile("|".join(re.escape(s) for s in SYMBOLS) + r"|[^\s\w]")
STRING = {
    "'": re.compile(r"'(?:[^'\\\n]|\\(?:\r\n|.))*'", re.DOTALL),
    '"': re.compile(r'"(?:[^"\\\n]|\\(?:\r\n|.))*"', re.DOTALL),
}
PATTERN = re.compile(r"/(?![/*])(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/\w*")


@dataclass(frozen=True)
class Token:
    """One word or symbol. The kinds are name, number, text, pattern and symbol."""

    kind: str
    text: str
    line: int
    start: int
    end: int

    @property
    def ends_a_value(self) -> bool:
        """Return True if a value can end here, so a "/" after it means divide."""
        if self.kind == "name":
            return self.text not in KEYWORDS
        return self.kind in {"number", "text", "pattern"} or self.text in {")", "]", "}"}


class Splitter:
    """Split one file, keeping line numbers."""

    def __init__(self, text: str) -> None:
        """Start at the first character."""
        self.text = text
        self.at = 0
        self.line = 1
        self.tokens: list[Token] = []

    def move(self, end: int) -> None:
        """Go to a later position, counting the lines passed."""
        self.line += self.text.count("\n", self.at, end)
        self.at = end

    def add(self, kind: str, text: str, end: int) -> None:
        """Record a token and move past it."""
        self.tokens.append(Token(kind, text, self.line, self.at, end))
        self.move(end)

    def add_symbol(self, text: str) -> None:
        """Record a symbol that is not in the code itself, such as around a template."""
        self.tokens.append(Token("symbol", text, self.line, self.at, self.at))

    def run(self, inside_template: bool = False) -> None:
        """Read to the end, or to the "}" that closes a template's inner code."""
        depth = 0
        while self.at < len(self.text):
            char = self.text[self.at]
            if inside_template and char == "}" and depth == 0:
                return
            if inside_template and char in "{}":
                depth += 1 if char == "{" else -1
            self.step(char)

    def step(self, char: str) -> None:
        """Read one token, comment or gap."""
        text, at = self.text, self.at
        before = text[at - 1] if at else ""
        previous = self.tokens[-1] if self.tokens else None
        if space := SPACE.match(text, at):
            self.move(space.end())
        # In page text, "http://..." is not a comment.
        elif text.startswith("//", at) and before != ":":
            end = text.find("\n", at)
            self.move(len(text) if end < 0 else end)
        elif text.startswith("/*", at):
            end = text.find("*/", at + 2)
            self.move(len(text) if end < 0 else end + 2)
        elif char in STRING:
            # In page text, the quote in "Don't" does not start a string.
            after_word = previous and previous.kind == "name" and previous.end == at
            is_word = after_word and previous and previous.text not in KEYWORDS
            found = None if is_word else STRING[char].match(text, at)
            if found:
                self.add("text", found.group()[1:-1], found.end())
            else:
                self.move(at + 1)
        elif char == "`":
            self.template()
        elif name := NAME.match(text, at):
            self.add("name", name.group(), name.end())
        elif number := NUMBER.match(text, at):
            self.add("number", number.group(), number.end())
        elif char == "/" and before != "<" and not (previous and previous.ends_a_value):
            pattern = PATTERN.match(text, at)
            if pattern:
                self.add("pattern", pattern.group(), pattern.end())
            else:
                self.add("symbol", char, at + 1)
        else:
            symbol = SYMBOL.match(text, at)
            found_text = symbol.group() if symbol else char
            self.add("symbol", found_text, at + len(found_text))

    def template(self) -> None:
        """Read a `template`. Code inside ${...} is read as normal code."""
        first = self.at
        self.move(self.at + 1)
        plain = True
        while self.at < len(self.text) and self.text[self.at] != "`":
            if self.text[self.at] == "\\":
                self.move(min(self.at + 2, len(self.text)))
            elif self.text.startswith("${", self.at):
                plain = False
                self.move(self.at + 2)
                self.add_symbol("(")
                self.run(inside_template=True)
                self.add_symbol(")")
                self.move(min(self.at + 1, len(self.text)))
            else:
                self.move(self.at + 1)
        self.move(min(self.at + 1, len(self.text)))
        # A template with inner code has no single value, so it is not plain text.
        inner = self.text[first + 1 : self.at - 1] if plain else ""
        kind = "text" if plain else "number"
        self.tokens.append(Token(kind, inner, self.line, first, self.at))


def split(text: str) -> list[Token]:
    """Return the words and symbols in some JavaScript or TypeScript."""
    splitter = Splitter(text)
    splitter.run()
    return splitter.tokens
