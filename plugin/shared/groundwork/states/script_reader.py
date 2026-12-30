"""Read JavaScript and TypeScript, including inside web pages. The code is never run.

This reader looks for patterns in the order of words and symbols. When it is not
sure, it records a change that may not be real rather than miss one that is.
"""

import re
from dataclasses import dataclass, field

from groundwork.states.facts import BOTH_FLAGS, FileFacts, Value, Write
from groundwork.states.tokens import KEYWORDS, Token, split

SET_SYMBOLS = {"=", "+=", "-=", "*=", "/=", "%=", "**=", "&=", "|=", "^=", "&&=", "||=", "??="}
SET_SYMBOLS |= {"<<=", ">>=", ">>>="}
OPENERS = {"(": ")", "[": "]", "{": "}"}
CLOSERS = {")", "]", "}"}
# Words followed by "(...) {" that do not start a function.
CONTROL = {"if", "for", "while", "switch", "catch", "with"}
LATER_CALLS = {"then", "catch", "finally", "setTimeout", "setInterval", "requestAnimationFrame"}
LATER_CALLS |= {"addEventListener", "queueMicrotask", "requestIdleCallback"}
# What can come just before an object, rather than a block of code.
BEFORE_OBJECT = {
    "(",
    ",",
    "=",
    ":",
    "[",
    "?",
    "&&",
    "||",
    "??",
    "...",
    "return",
    "yield",
    "??=",
    "||=",
}
EMPTY = {"null", "undefined"}
COMPARISONS = {"===", "!==", "==", "!=", "<", ">", "<=", ">=", "instanceof", "in"}
MODIFIERS = {"public", "private", "protected", "readonly", "static", "declare", "override"}
# Calls that merge an object into some state.
MERGE_CALLS = {"setState", "set", "patch", "update", "$patch"}
# Words that always start a new statement, even without a ";" before them.
STARTERS = {"const", "let", "var", "function", "class", "export", "import", "return", "if", "for"}
STARTERS |= {"while", "switch", "try", "throw", "break", "continue"}
# Holders used by Vue and React, where "loading.value = true" changes "loading".
BOX_NAMES = {"value", "current"}

PAGE_CODE = re.compile(
    r"<script\b[^>]*>(.*?)</script\s*>|\son\w+\s*=\s*(?:\"([^\"]*)\"|'([^']*)')",
    re.DOTALL | re.IGNORECASE,
)


@dataclass
class Function:
    """One function, or the whole file."""

    name: str
    first: int
    last: int
    parent: "Function | None" = None
    late: bool = False
    waits: int = 0
    own_names: set[str] = field(default_factory=set)


class Reader:
    """Find changes in one file."""

    def __init__(self, facts: FileFacts, tokens: list[Token], typed: bool) -> None:
        """Match the brackets and find the functions first."""
        self.facts = facts
        self.tokens = tokens
        self.typed = typed
        self.pair: dict[int, int] = {}
        self.inside: list[int] = []
        self.match_brackets()
        self.classes = self.find_classes()
        self.skipped = self.find_types() | self.find_page_attributes()
        self.file = Function("file", 0, len(tokens))
        self.functions = self.find_functions()
        # React's setLoading(...) changes "loading".
        self.setters: dict[str, str] = {}
        self.setter_places: set[int] = set()

    def text(self, i: int) -> str:
        """Return the word or symbol at a position, or "" outside the file."""
        if not 0 <= i < len(self.tokens) or self.tokens[i].kind == "text":
            return ""
        return self.tokens[i].text

    def is_name(self, i: int) -> bool:
        """Return True for a name that is not a language keyword."""
        in_file = 0 <= i < len(self.tokens)
        return in_file and self.tokens[i].kind == "name" and self.tokens[i].text not in KEYWORDS

    def ends_value(self, i: int) -> bool:
        """Return True if a value ends here."""
        return 0 <= i < len(self.tokens) and self.tokens[i].ends_a_value

    # Structure -----------------------------------------------------------------

    def match_brackets(self) -> None:
        """Pair up brackets, and record which bracket each token is inside."""
        stack: list[int] = []
        for i, token in enumerate(self.tokens):
            closes = token.kind == "symbol" and token.text in CLOSERS
            if closes and stack and OPENERS[self.tokens[stack[-1]].text] == token.text:
                opener = stack.pop()
                self.pair[opener], self.pair[i] = i, opener
            elif closes:
                self.facts.problem = f"the brackets do not match near line {token.line}"
            self.inside.append(stack[-1] if stack else -1)
            if token.kind == "symbol" and token.text in OPENERS:
                stack.append(i)
        if stack:
            line = self.tokens[stack[-1]].line
            self.facts.problem = f"the brackets do not match near line {line}"

    def find_classes(self) -> dict[int, str]:
        """Return the "{" of each class body, with the class name."""
        found = {}
        for i in range(len(self.tokens)):
            if self.text(i) != "class" or self.text(i - 1) in {".", "?."}:
                continue
            name = self.text(i + 1) if self.is_name(i + 1) else "class"
            j, types_open = i + 1, 0
            while j < len(self.tokens) and self.text(j) != ";":
                # "class A<T = {}> {" has a "{" inside its type settings.
                if self.text(j) == "{" and types_open <= 0:
                    found[j] = name
                    break
                types_open += self.text(j).count("<")
                types_open -= 0 if self.text(j) == "=>" else self.text(j).count(">")
                j = self.pair.get(j, j) + 1 if self.text(j) in OPENERS else j + 1
        return found

    def find_types(self) -> set[int]:
        """Return positions inside TypeScript type descriptions, which never run."""
        skipped: set[int] = set()
        if not self.typed:
            return skipped
        for i in range(len(self.tokens)):
            if not self.is_name(i + 1) or self.text(i - 1) in {".", "?."}:
                continue
            if self.text(i) == "interface":
                j = i + 2
                while j < len(self.tokens) and self.text(j) != "{":
                    j += 1
                skipped.update(range(i, self.pair.get(j, j) + 1))
            elif self.text(i) == "type" and self.text(i + 2) in {"=", "<"}:
                j = i + 2
                while j < len(self.tokens) and self.text(j) != "=":
                    j += 1
                skipped.update(range(i, self.end_of_value(j + 1)))
        return skipped

    def find_page_attributes(self) -> set[int]:
        """Return "name =" pairs in page tags, such as <Box open={true}>."""
        found: set[int] = set()
        for i, token in enumerate(self.tokens[:-1]):
            follows = self.tokens[i + 1]
            touching = follows.start == token.end and follows.kind == "name"
            if token.text != "<" or token.kind != "symbol" or not touching:
                continue
            if i and self.tokens[i - 1].end == token.start and self.ends_value(i - 1):
                # "useState<string>" is a type, not a tag.
                continue
            j = i + 1
            while j < len(self.tokens) and self.text(j) not in {">", ";", ")"}:
                if self.text(j) == "=":
                    found.add(j)
                j = self.pair.get(j, j) + 1 if self.text(j) in OPENERS else j + 1
        return found

    def find_functions(self) -> dict[int, Function]:
        """Return each function by the position where its body starts."""
        found: list[Function] = []
        for i in range(len(self.tokens)):
            if self.text(i) == "=>":
                found.append(self.read_arrow(i))
            elif self.text(i) == "(" and i in self.pair:
                name = self.text(i - 1)
                method = self.text(i - 2) in {".", "?."}
                if (name in CONTROL and not method) or self.text(i - 2) == "extends":
                    continue
                body = self.body_after(self.pair[i] + 1)
                is_known = self.is_name(i - 1) or name in {"function", "]", "*", ">"} | KEYWORDS
                if body is not None and is_known and not method:
                    label = name if self.is_name(i - 1) else self.label_before(i - 1)
                    function = Function(label, body, self.pair.get(body, body))
                    function.own_names = self.names_in(i)
                    function.late = self.is_later(i - 1)
                    found.append(function)
        return {f.first: f for f in found}

    def body_after(self, i: int) -> int | None:
        """Return the "{" of a function body, skipping a TypeScript return type."""
        if self.text(i) == "{":
            return i
        if self.typed and self.text(i) == ":":
            j = i + 1
            # A return type can itself be an object, such as ": { ok: boolean } {".
            while j < len(self.tokens) and self.text(j) not in {";", ",", ")", "=>", "=", "}"}:
                if self.text(j) == "{" and j > i + 1 and self.text(j - 1) not in {"|", "&", "<"}:
                    return j
                j = self.pair.get(j, j) + 1 if self.text(j) in OPENERS else j + 1
        return None

    def read_arrow(self, i: int) -> Function:
        """Read "(a, b) => ..."."""
        start = i - 1
        if self.typed and self.text(start) != ")":
            # Skip back over a return type, such as "(a): string =>".
            back = start
            while back > 0 and self.text(back) not in {"(", ",", ";", "{", "=", ""}:
                if self.text(back) == ":" and self.text(back - 1) == ")":
                    start = back - 1
                    break
                back = self.pair.get(back, back) - 1 if self.text(back) in CLOSERS else back - 1
        opener = self.pair.get(start, start)
        names = self.names_in(opener) if self.text(start) == ")" else {self.text(start)}
        first = i + 1
        last = self.pair.get(first, first) if self.text(first) == "{" else self.end_of_value(first)
        function = Function(self.label_before(opener), first, last)
        function.own_names = names
        function.late = self.is_later(opener)
        return function

    def label_before(self, i: int) -> str:
        """Return the name in "name = function" or "name: () =>", or a plain label."""
        j = i
        while self.text(j) in {"async", "function", "(", "*"} or self.is_name(j):
            if self.text(j - 1) in {"=", ":"} and self.is_name(j - 2):
                return self.text(j - 2)
            j -= 1
        line = self.tokens[i].line if 0 <= i < len(self.tokens) else 0
        return f"function at line {line}"

    def is_later(self, i: int) -> bool:
        """Return True if a function is passed to a call that runs it later."""
        opener = self.inside[i] if 0 <= i < len(self.inside) else -1
        return self.text(opener) == "(" and self.text(opener - 1) in LATER_CALLS

    def places_in(self, opener: int) -> dict[str, int]:
        """Return the names a pattern or parameter list creates, and where each one is."""
        places = {}
        for i in range(opener + 1, self.pair.get(opener, opener)):
            before, after = self.text(i - 1), self.text(i + 1)
            starts = before in {"{", "[", ",", ":", "...", "("}
            if self.is_name(i) and starts and after in {",", "}", "]", "=", ")", ":", "?"}:
                is_key = after == ":" and self.text(self.inside[i]) == "{"
                if not is_key:
                    places[self.text(i)] = i
        return places

    def names_in(self, opener: int) -> set[str]:
        """Return only the names from a pattern or parameter list."""
        return set(self.places_in(opener))

    def end_of_value(self, i: int) -> int:
        """Return the position just after a value, using line ends where needed."""
        first = i
        while i < len(self.tokens):
            if self.text(i) in {",", ";", *CLOSERS}:
                return i
            if i > first and self.tokens[i].line > self.tokens[i - 1].line:
                if self.text(i) in STARTERS:
                    return i
                starts_value = self.tokens[i].kind != "symbol" or self.text(i) in {"{", "@"}
                if self.ends_value(i - 1) and starts_value and self.text(i) not in COMPARISONS:
                    return i
            i = self.pair.get(i, i) + 1 if self.text(i) in OPENERS else i + 1
        return i

    # Values --------------------------------------------------------------------

    def values_at(self, i: int) -> tuple[Value, ...] | None:
        """Return the possible values that start here, or None if we cannot tell."""
        return self.values_between(i, self.end_of_value(i))

    def values_between(self, first: int, last: int) -> tuple[Value, ...] | None:
        """Return the possible values of the code between two positions."""
        top = []
        i = first
        while i < last:
            top.append(i)
            i = self.pair.get(i, i) + 1 if self.text(i) in OPENERS else i + 1
        question = next((k for k in top if self.text(k) == "?"), None)
        if question is not None:
            colon = next((k for k in reversed(top) if self.text(k) == ":"), None)
            if colon is None or colon < question:
                return None
            yes = self.values_between(question + 1, colon)
            no = self.values_between(colon + 1, last)
            return yes + no if yes and no else None
        if self.typed and (cast := next((k for k in top if self.text(k) == "as"), None)):
            last, top = cast, [k for k in top if k < cast]
        if len(top) == 1:
            return self.single_value(first)
        joined = any(self.text(k) in {"&&", "||", "??"} for k in top)
        if not joined and (
            self.text(first) == "!" or any(self.text(k) in COMPARISONS for k in top)
        ):
            return BOTH_FLAGS
        is_path = all(self.is_name(k) or self.text(k) == "." for k in top)
        if top and is_path and len(self.text(last - 1)) > 1 and self.text(last - 1).isupper():
            return ("".join(self.text(k) for k in top),)
        return None

    def single_value(self, i: int) -> tuple[Value, ...] | None:
        """Return the value of one word."""
        token = self.tokens[i]
        if token.kind == "text":
            return (token.text,)
        if token.text in EMPTY:
            return (None,)
        if token.text in {"true", "false"}:
            return (token.text == "true",)
        is_constant = token.kind == "name" and len(token.text) > 1 and token.text.isupper()
        return (token.text,) if is_constant else None

    def path_ending(self, i: int) -> tuple[str, int]:
        """Return a dotted name that ends here, such as "app.state", and its start."""
        parts: list[str] = []
        while True:
            if self.is_name(i):
                parts.append(self.text(i))
            elif self.text(i) in {")", "]"} and i in self.pair:
                parts.append("()" if self.text(i) == ")" else "[]")
                i = self.pair[i]
                if self.ends_value(i - 1) and self.text(i - 1) not in {".", "?."}:
                    i -= 1
                    continue
            else:
                break
            if self.text(i - 1) not in {".", "?."}:
                break
            parts.append(".")
            i -= 2
        return "".join(reversed(parts)), i

    # Changes -------------------------------------------------------------------

    def class_around(self, i: int) -> str | None:
        """Return the class this position is in, if any."""
        while i >= 0:
            i = self.inside[i]
            if i in self.classes:
                return self.classes[i]
        return None

    def home_of(self, name: str, function: Function) -> Function:
        """Return the function that owns a plain variable."""
        here: Function | None = function
        while here:
            if name in here.own_names:
                return here
            here = here.parent
        return self.file

    def add(
        self,
        i: int,
        name: str,
        owner: str | None,
        kind: str,
        values: tuple[Value, ...] | None,
        function: Function,
    ) -> None:
        """Record one change."""
        if owner is None:
            scope = self.home_of(name, function).name
        elif owner == "this":
            scope = self.class_around(i) or "this"
        else:
            scope = owner
        waits = function.waits
        line, late = self.tokens[i].line, function.late or waits > 0
        part = f"{function.name}@{function.first}"
        self.facts.writes.append(
            Write(line, name, owner, scope, kind, values, part, waits=waits, late=late)
        )

    def read(self) -> None:
        """Go through the file in order and record every change."""
        here = self.file
        for i in range(len(self.tokens)):
            while here.parent and i > here.last:
                here = here.parent
            if i in self.functions:
                function = self.functions[i]
                function.parent, here = here, function
            if i in self.skipped:
                continue
            self.read_at(i, here)

    def read_at(self, i: int, here: Function) -> None:
        """Record any change that starts at this position."""
        text = self.text(i)
        if text in {"await", "yield"}:
            here.waits += 1
        elif text in {"let", "const", "var"} and self.text(i - 1) not in {".", "?."}:
            self.read_declaration(i + 1, here)
        elif text in SET_SYMBOLS:
            self.read_assignment(i, here)
        elif text in {"++", "--"}:
            self.read_target(self.counted_at(i), None, here)
        elif text == ":" or (self.is_name(i) and text not in self.setters):
            self.read_field(i, here)
        elif text in self.setters:
            self.read_setter(i, here)
        if text in {"===", "!==", "==", "!="}:
            self.read_comparison(i, here)
        if text == "assign" and self.text(i - 2) == "Object" and self.text(i + 1) == "(":
            owner, _ = self.path_ending(self.end_of_value(i + 2) - 1)
            second = self.end_of_value(i + 2) + 1
            if self.text(second) != "{" and owner:
                self.add(i, "", owner, "dynamic", None, here)
        if text == "delete":
            self.read_target(self.end_of_value(i + 1) - 1, None, here)

    def counted_at(self, i: int) -> int:
        """Return the end of the name that "++" or "--" changes."""
        same_line = self.tokens[i - 1].line == self.tokens[i].line if i else False
        if same_line and self.ends_value(i - 1):
            return i - 1
        j = i + 1
        while self.text(j + 1) in {".", "?.", "["}:
            j = self.pair.get(j + 1, j + 1) if self.text(j + 1) == "[" else j + 2
        return j

    def waits_in(self, first: int, last: int) -> int:
        """Count waits in a value, because they happen before the change."""
        return sum(self.text(k) in {"await", "yield"} for k in range(first, last))

    def add_after(
        self, i: int, name: str, owner: str | None, kind: str, value_at: int, here: Function
    ) -> None:
        """Record a change whose value is worked out first, including any wait."""
        extra = self.waits_in(value_at, self.end_of_value(value_at))
        here.waits += extra
        self.add(i, name, owner, kind, self.values_at(value_at), here)
        here.waits -= extra

    def read_declaration(self, i: int, here: Function) -> None:
        """Record "let a = 1, b" and "const [a, setA] = useState(false)"."""
        while i < len(self.tokens):
            if self.text(i) in {"[", "{"}:
                close = self.pair.get(i, i)
                names = self.names_in(i)
                here.own_names |= names
                call = close + 2
                while self.is_name(call) and self.text(call + 1) == ".":
                    call += 2
                is_state = self.text(call) in {"useState", "useReducer", "createSignal"}
                first, setter = self.text(i + 1), self.text(i + 3)
                has_name = self.is_name(i + 1)
                if self.text(i) == "[" and is_state and has_name:
                    if setter:
                        self.setters[setter] = first
                        self.setter_places.add(i + 3)
                    opener = call + 1
                    while self.text(opener) not in {"(", ";", ""}:
                        opener += 1
                    at = opener + 1 if self.text(call) != "useReducer" else len(self.tokens)
                    empty = self.text(at) == ")"
                    self.add(
                        i, first, None, "start", (None,) if empty else self.values_at(at), here
                    )
                else:
                    for name, at in self.places_in(i).items():
                        self.add(at, name, None, "start", None, here)
                i = close + 1
            elif self.is_name(i):
                name = self.text(i)
                here.own_names.add(name)
                equals = i + 1
                if self.typed and self.text(equals) in {":", "!"}:
                    while self.text(equals) not in {"=", ",", ";", ")", ""} | {"of", "in"}:
                        is_open = self.text(equals) in OPENERS
                        equals = self.pair.get(equals, equals) + 1 if is_open else equals + 1
                if self.text(equals) == "=":
                    self.add_after(i, name, None, "start", equals + 1, here)
                elif self.text(equals) not in {"of", "in"}:
                    self.add(i, name, None, "start", (None,), here)
                    i = equals
                else:
                    return
            else:
                return
            if self.text(i) != ",":
                i = self.end_of_value(i)
            if self.text(i) != ",":
                return
            i += 1

    def is_declared_here(self, i: int) -> bool:
        """Return True if this name is part of a let, const or var."""
        j = i
        while j > 0 and self.tokens[j].line >= self.tokens[i].line - 200:
            j -= 1
            if self.text(j) in CLOSERS:
                j = self.pair.get(j, j)
            elif self.text(j) in {"let", "const", "var"}:
                return self.end_of_declaration(j) > i
            elif self.text(j) in {";", "{", "}", "=>"} or self.text(j) in OPENERS:
                return False
        return False

    def end_of_declaration(self, i: int) -> int:
        """Return the position just after a whole let, const or var."""
        i = self.end_of_value(i + 1)
        while self.text(i) == ",":
            i = self.end_of_value(i + 1)
        return i

    def read_assignment(self, i: int, here: Function) -> None:
        """Record "a = b"."""
        if self.inside[i] in self.classes:
            self.read_class_field(i)
            return
        if self.is_name(i - 1) and self.text(i - 2) not in {".", "?."}:
            around = self.inside[i]
            is_default = self.text(around) in {"(", "{", "["} and self.is_pattern(around)
            if is_default or self.is_declared_here(i - 1):
                return
        elif self.text(i - 1) in {"]", "}"} and self.is_declared_here(self.pair.get(i - 1, i)):
            return
        self.read_target(i - 1, i + 1, here)

    def is_pattern(self, opener: int) -> bool:
        """Return True for parameters and patterns, where "a = 1" is a default."""
        close = self.pair.get(opener, opener)
        after = self.text(close + 1)
        if self.text(opener) == "(":
            is_control = self.text(opener - 1) in CONTROL
            return after == "=>" or (self.body_after(close + 1) is not None and not is_control)
        if self.text(opener) == "{" and self.text(opener - 1) not in BEFORE_OBJECT | {
            "let",
            "const",
            "var",
        }:
            return False
        return after == "=" or (self.inside[opener] >= 0 and self.is_pattern(self.inside[opener]))

    def read_class_field(self, i: int) -> None:
        """Record "loading = false" in a class body, skipping back over any type."""
        around = self.inside[i]
        j = self.pair.get(i - 1, i - 1)
        types_open = 0
        while j - 1 > around and self.text(j - 1) != ";":
            # Reading backwards, ">" opens a type such as Record<string, number>.
            types_open += 0 if self.text(j) == "=>" else self.text(j).count(">")
            types_open -= self.text(j).count("<")
            new_line = self.tokens[j - 1].line < self.tokens[j].line
            if new_line and types_open <= 0 and self.text(j) not in {":", "|", "&", *CLOSERS}:
                break
            j = self.pair.get(j - 1, j - 1) if self.text(j - 1) in CLOSERS else j - 1
        while self.text(j) in MODIFIERS and self.tokens[j + 1].kind == "name":
            j += 1
        self.add(j, self.text(j), "this", "start", self.values_at(i + 1), self.file)

    def read_target(self, i: int, value_at: int | None, here: Function) -> None:
        """Record a change to whatever ends at this position."""
        if self.text(i) in {"]", "}"} and i in self.pair:
            opener = self.pair[i]
            if self.text(i) == "}" or not self.ends_value(opener - 1):
                for name, at in self.places_in(opener).items():
                    self.add(at, name, None, "set", None, here)
                return
            owner, _ = self.path_ending(opener - 1)
            inner = self.tokens[opener + 1]
            if inner.kind == "text" and i == opener + 2:
                self.add_change(i, inner.text, owner, value_at, here)
            else:
                self.add(i, "", owner, "dynamic", None, here)
        elif self.is_name(i):
            if self.text(i - 1) in {".", "?."}:
                owner, _ = self.path_ending(i - 2)
                name = self.text(i)
                if name in BOX_NAMES and self.is_name(i - 2) and self.text(i - 2) != "this":
                    box = self.text(i - 2)
                    outer = self.path_ending(i - 4)[0] if self.text(i - 3) == "." else None
                    self.add_change(i, box, outer, value_at, here)
                self.add_change(i, name, owner or "?", value_at, here)
            else:
                self.add_change(i, self.text(i), None, value_at, here)

    def add_change(
        self, i: int, name: str, owner: str | None, value_at: int | None, here: Function
    ) -> None:
        """Record a change with or without a known value."""
        if value_at is None:
            self.add(i, name, owner, "set", None, here)
        else:
            self.add_after(i, name, owner, "set", value_at, here)

    def read_setter(self, i: int, here: Function) -> None:
        """Record "setLoading(true)", or the setter being handed to other code."""
        name = self.setters[self.text(i)]
        if i in self.setter_places:
            return
        if self.text(i + 1) != "(":
            self.add(i, name, None, "dynamic", None, here)
            return
        at = i + 2
        # setOpen(old => !old) gives the new value after the arrow.
        arrow = self.pair.get(at, at) + 1
        if self.text(arrow) == "=>" and self.text(arrow + 1) != "{":
            at = arrow + 1
        self.add(i, name, None, "set", self.values_at(at), here)

    def read_comparison(self, i: int, here: Function) -> None:
        """Remember text that a variable is compared with, as it may name a state."""
        value = self.tokens[i + 1] if i + 1 < len(self.tokens) else None
        if not value or value.kind != "text" or not self.is_name(i - 1):
            return
        name = self.text(i - 1)
        if self.text(i - 2) in {".", "?."}:
            owner, _ = self.path_ending(i - 3)
            scope = (self.class_around(i) or "this") if owner == "this" else owner
        else:
            scope = self.home_of(name, here).name
        self.facts.compare(scope, name, value.text)

    # Objects -------------------------------------------------------------------

    def read_field(self, i: int, here: Function) -> None:
        """Record "{ loading: true }" and "{ loading }"."""
        opener = self.inside[i]
        if self.text(opener) != "{" or opener in self.classes or opener in self.functions:
            return
        if self.text(i) == ":":
            key = self.tokens[i - 1]
            if key.kind not in {"name", "text"} or self.text(i - 2) not in {"{", ","}:
                return
            at, name, value_at = i - 1, key.text, i + 1
        elif self.text(i - 1) in {"{", ","} and self.text(i + 1) in {",", "}"}:
            at, name, value_at = i, self.text(i), None
        else:
            return
        before = self.text(opener - 1)
        # Page tags use two brackets, such as style={{ color: "red" }}.
        in_tag = before == "{" and self.text(opener - 2) == "="
        is_object = before in BEFORE_OBJECT or in_tag
        # In a page tag, open={open} passes a value and changes nothing.
        if not is_object or opener - 1 in self.skipped or self.is_pattern(opener):
            return
        if before in {"import", "export"} or self.text(self.pair.get(opener, 0) + 1) == "from":
            return
        owner, kind = self.owner_of(opener)
        values = self.values_at(value_at) if value_at is not None else None
        self.add(at, name, owner, kind, values, here)

    def owner_of(self, opener: int) -> tuple[str, str]:
        """Return what an object becomes part of, and the kind of change."""
        before = opener - 1
        if self.text(before) == "=":
            target = before - 1
            if self.typed and not self.is_declared_here(target):
                pass
            elif self.typed:
                # Skip back over a type, such as "const state: State = {".
                j = target
                while j > 0 and self.text(j) not in {"const", "let", "var", ";"}:
                    if self.text(j) == ":":
                        target = j - 1
                    j -= 1
            return self.path_ending(target)[0] or "?", "start"
        call = opener - 1
        if self.text(call) == ",":
            call = self.inside[opener]
            is_assign = self.text(call - 1) == "assign" and self.text(call - 3) == "Object"
            if is_assign:
                return self.path_ending(self.end_of_value(call + 1) - 1)[0] or "?", "set"
        elif self.text(call) == "(" and self.text(call - 1) in self.setters:
            return self.setters[self.text(call - 1)], "set"
        elif self.text(call) == "(" and self.text(call - 1) == "useState":
            pattern = self.pair.get(self.tokens_before_equals(call), -1)
            return self.text(pattern + 1) or "?", "start"
        elif self.text(call) == "(" and self.text(call - 1) in MERGE_CALLS:
            in_class = self.text(call - 1) == "setState" and self.text(call - 3) == "this"
            return "this.state" if in_class else "store", "set"
        if self.text(opener + 1) == "...":
            j = opener + 2
            while self.text(j + 1) == ".":
                j += 2
            if self.is_name(j):
                return self.path_ending(j)[0], "set"
        return "", "field"

    def tokens_before_equals(self, call: int) -> int:
        """Return the position before the "=" that a call belongs to."""
        while call > 0 and self.text(call) not in {"=", ";"}:
            call -= 1
        return call - 1


def without_marks(tokens: list[Token]) -> list[Token]:
    """Leave out TypeScript's "!", as in "job.flags! = 1", which changes nothing."""
    kept: list[Token] = []
    for token in tokens:
        touches = bool(kept) and kept[-1].end == token.start and kept[-1].ends_a_value
        if not (token.kind == "symbol" and token.text == "!" and touches):
            kept.append(token)
    return kept


def page_code(text: str) -> str:
    """Return only the code in a web page. Blank out the rest to keep line numbers."""
    parts, last = [], 0
    for match in PAGE_CODE.finditer(text):
        group = match.lastindex or 0
        if not group:
            continue
        start, end = match.span(group)
        parts.append(re.sub(r"[^\n]", " ", text[last:start]))
        # A line end or ";" stops one piece of code from joining the next.
        parts.append(text[start:end])
        last = end
        if last < len(text) and text[last] != "\n":
            parts.append(";")
            last += 1
    parts.append(re.sub(r"[^\n]", " ", text[last:]))
    return "".join(parts)


def make_reader(facts: FileFacts, text: str) -> Reader:
    """Return a reader for one JavaScript, TypeScript or web page file."""
    ending = facts.path.rpartition(".")[2].lower()
    if ending in {"html", "htm", "vue", "svelte"}:
        text = page_code(text)
    typed = ending in {"ts", "tsx", "mts", "cts", "vue", "svelte"}
    # Flow adds types to ordinary JavaScript files, and says so near the top.
    typed = typed or "@flow" in text[:1_000]
    tokens = split(text)
    return Reader(facts, without_marks(tokens) if typed else tokens, typed)


def read_script(path: str, text: str) -> FileFacts:
    """Return the facts about one JavaScript, TypeScript or web page file."""
    facts = FileFacts(path, "script")
    try:
        make_reader(facts, text).read()
    except (IndexError, RecursionError):
        facts.problem = "Groundwork could not read it"
    return facts
