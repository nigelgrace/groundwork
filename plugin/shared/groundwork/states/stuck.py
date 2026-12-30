"""Find flags that stay switched on when something fails.

One example is "saving = true", then a wait, then "saving = false". If the wait
fails, the last line never runs, and the app looks busy for ever. We look only
for flags that go on and then off. The other way round, such as "ready", is
usually right after a failure.
"""

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field

from groundwork.audit.leads import Lead
from groundwork.states.facts import FileFacts
from groundwork.states.script_reader import Function, Reader, make_reader

# Waits that do not fail.
PAUSES = {"sleep", "delay", "wait", "pause", "nextTick", "tick"}
# Python calls that often fail: files, programs, databases and the web.
OFTEN_FAILS = {"open", "read_text", "write_text", "read_bytes", "write_bytes", "urlopen"}
OFTEN_FAILS |= {"check_output", "check_call", "execute", "executemany", "commit", "connect"}
WEB_CALLS = {"get", "post", "put", "patch", "delete", "request"}
WEB_MODULES = {"requests", "httpx"}


@dataclass
class Guard:
    """One "try", as ranges of positions. A range that is not there is empty."""

    body: range
    # Each "catch" or "except", and whether it leaves by a return or a new error.
    catches: list[tuple[range, bool]] = field(default_factory=list)
    last: range = range(0)

    @property
    def end(self) -> int:
        """Return the last position in any part."""
        return max(r.stop for r in (self.body, self.last, *(c for c, _ in self.catches)))


def is_protected(wait: int, resets: list[int], guards: list[Guard]) -> bool:
    """Return True if the flag still goes off when this wait fails."""
    around = sorted((g for g in guards if wait in g.body), key=lambda g: len(g.body))
    for guard in around:
        if any(r in guard.last for r in resets):
            return True
        if any(r in part for part, _ in guard.catches for r in resets):
            return True
        if any(not leaves for _, leaves in guard.catches):
            # The failure stops here, so the code after this "try" runs.
            return any(r > guard.end for r in resets)
    return False


def first_exposed(
    start: int, waits: list[int], resets: list[int], guards: list[Guard]
) -> int | None:
    """Return the first wait that can leave the flag on."""
    resets = [r for r in resets if r > start]
    if not resets:
        return None
    on_failure = [part for g in guards for part in (g.last, *(c for c, _ in g.catches))]
    usual = [r for r in resets if not any(r in part for part in on_failure)]
    limit = min(usual or resets)
    exposed = (w for w in waits if start < w < limit and not is_protected(w, resets, guards))
    return next(exposed, None)


# JavaScript -------------------------------------------------------------------


@dataclass(frozen=True)
class Switch:
    """One place that turns a flag on or off."""

    at: int
    name: str
    value: bool


class ScriptSearch:
    """Look for stuck flags in one script."""

    def __init__(self, reader: Reader) -> None:
        """Find the flags, waits and "try" blocks."""
        self.reader = reader
        everything = range(len(reader.tokens))
        self.switches = [s for i in everything if (s := self.switch_at(i))]
        self.waits = [i for i in everything if reader.text(i) == "await" and self.can_fail(i)]
        self.guards = [g for i in everything if (g := self.guard_at(i))]

    def switch_at(self, i: int) -> Switch | None:
        """Read "busy = true", "this.busy = true" or "setBusy(true)"."""
        reader, text = self.reader, self.reader.text(i)
        is_setter = text[:3] == "set" and text[3:4].isupper() and reader.text(i + 1) == "("
        if text != "=" and not is_setter:
            return None
        values = reader.values_at(i + 2 if is_setter else i + 1)
        if values not in {(True,), (False,)}:
            return None
        if is_setter:
            return Switch(i, text[3].lower() + text[4:], values == (True,))
        parts: list[str] = []
        k = i - 1
        while reader.is_name(k):
            parts.insert(0, reader.text(k))
            if reader.text(k - 1) not in {".", "?."}:
                break
            k -= 2
        if not parts or reader.text(k - 1) in {"const", "let", "var", ",", ":"}:
            return None
        return Switch(i, ".".join(parts), values == (True,)) if reader.is_name(k) else None

    def can_fail(self, i: int) -> bool:
        """Return False for a pause, and for a wait that handles its own failure."""
        reader = self.reader
        end = reader.end_of_value(i + 1)
        level = [k for k in range(i + 1, end) if reader.inside[k] == reader.inside[i]]
        calls = [reader.text(k) for k in level if reader.text(k + 1) == "("]
        is_timer = calls[:1] == ["Promise"] and any(
            reader.text(k) == "setTimeout" for k in range(i, end)
        )
        return not (is_timer or (calls[-1:] and calls[-1] in PAUSES) or "catch" in calls)

    def block(self, i: int) -> range:
        """Return the positions inside the "{" at this position."""
        return range(i, self.reader.pair.get(i, i) + 1)

    def guard_at(self, i: int) -> Guard | None:
        """Read "try {...} catch {...} finally {...}"."""
        reader = self.reader
        if reader.text(i) != "try" or reader.text(i + 1) != "{":
            return None
        guard = Guard(self.block(i + 1))
        at = guard.body.stop
        if reader.text(at) == "catch":
            opener = at + 1
            if reader.text(opener) == "(":
                opener = reader.pair.get(opener, opener) + 1
            part = self.block(opener)
            guard.catches.append((part, any(reader.text(k) in {"return", "throw"} for k in part)))
            at = part.stop
        if reader.text(at) == "finally":
            guard.last = self.block(at + 1)
        return guard

    def function_at(self, i: int) -> Function | None:
        """Return the smallest function around a position."""
        around = [f for f in self.reader.functions.values() if f.first <= i <= f.last]
        return min(around, key=lambda f: f.last - f.first, default=None)

    def chain_leaves_on(self, call: int, resets: list[int]) -> bool:
        """Return True if only success turns the flag off, in "a().then(...).catch(...)"."""
        reader = self.reader
        start = call
        while reader.text(start - 1) in {".", "?."} and reader.text(start - 2) == ")":
            start = reader.pair.get(start - 2, start - 1) - 1
        caught, at = False, start
        while reader.text(at + 1) == "(" and at + 1 in reader.pair:
            part = self.block(at + 1)
            inside = [r for r in resets if r in part]
            commas = [k for k in part if reader.text(k) == "," and reader.inside[k] == at + 1]
            runs_on_failure = caught or reader.text(at) in {"catch", "finally"}
            handles_both = reader.text(at) == "then" and any(r > c for r in inside for c in commas)
            if inside and (runs_on_failure or handles_both):
                return False
            caught = caught or reader.text(at) == "catch"
            at = part.stop + 1
        return True

    def find(self) -> Iterator[tuple[int, int, str]]:
        """Yield where a flag goes on, the wait that can fail, and the flag's name."""
        for switch in self.switches:
            function = self.function_at(switch.at)
            if not switch.value or not function or switch.name in function.own_names:
                continue
            body = range(switch.at + 1, function.last + 1)
            others = [s for s in self.switches if s.name == switch.name and s.at in body]
            resets = [s.at for s in others if not s.value]
            direct = [r for r in resets if self.function_at(r) is function]
            chains = [
                k
                for k in body
                if self.reader.text(k) == "then"
                and self.reader.text(k + 1) == "("
                and self.function_at(k) is function
                and any(r in self.block(k + 1) for r in resets)
            ]
            if chains and not direct:
                stuck = next((k for k in chains if self.chain_leaves_on(k, resets)), None)
            else:
                waits = [w for w in self.waits if w in body and self.function_at(w) is function]
                stuck = first_exposed(switch.at, waits, resets, self.guards)
            if stuck is not None:
                yield switch.at, stuck, switch.name


def search_script(path: str, text: str) -> Iterator[tuple[int, int, str]]:
    """Yield the line of each stuck flag, the line that can fail, and its name."""
    reader = make_reader(FileFacts(path, "script"), text)
    reader.read()
    for flag, wait, name in ScriptSearch(reader).find():
        yield reader.tokens[flag].line, reader.tokens[wait].line, name


# Python -----------------------------------------------------------------------


class PythonSearch(ast.NodeVisitor):
    """Look at one function, giving each step a number in the order it runs."""

    def __init__(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Read the function's own code, but not the functions inside it."""
        self.step = 0
        self.lines: dict[int, int] = {}
        self.switches: list[tuple[int, str, bool]] = []
        self.waits: list[int] = []
        self.guards: list[Guard] = []
        own = [n for n in ast.walk(function) if isinstance(n, ast.Global | ast.Nonlocal)]
        self.shared = {name for node in own for name in node.names}
        self.read(function.body)

    def read(self, body: list[ast.stmt]) -> range:
        """Read some lines, and return the steps they took."""
        self.step += 1
        first = self.step
        for node in body:
            self.visit(node)
        self.step += 1
        return range(first, self.step)

    def add_step(self, node: ast.expr | ast.stmt) -> int:
        """Return the next number."""
        self.step += 1
        self.lines[self.step] = node.lineno
        return self.step

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Skip a function inside this one, as it runs at another time."""

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Skip a function inside this one."""

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """Skip a function inside this one."""

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Skip a class inside this function."""

    def visit_Assign(self, node: ast.Assign) -> None:
        """Record "self.busy = True"."""
        self.visit(node.value)
        value = node.value.value if isinstance(node.value, ast.Constant) else None
        for target in node.targets:
            name = ast.unparse(target)
            lasts = isinstance(target, ast.Attribute) or name in self.shared
            if isinstance(value, bool) and lasts:
                self.switches.append((self.add_step(node), name, value))

    def visit_Await(self, node: ast.Await) -> None:
        """Record a wait, unless it is only a pause."""
        call = node.value.func if isinstance(node.value, ast.Call) else node.value
        if ast.unparse(call).rpartition(".")[2] not in PAUSES:
            self.waits.append(self.add_step(node))

    def visit_Call(self, node: ast.Call) -> None:
        """Record a call that often fails."""
        self.generic_visit(node)
        module, _, last = ast.unparse(node.func).rpartition(".")
        is_web = module in WEB_MODULES and last in WEB_CALLS
        is_program = module == "subprocess" and last == "run"
        if last in OFTEN_FAILS or is_web or is_program:
            self.waits.append(self.add_step(node))

    def visit_Try(self, node: ast.Try) -> None:
        """Record each part of a "try"."""
        guard = Guard(self.read(node.body))
        self.read(node.orelse)
        for handler in node.handlers:
            leaves = any(isinstance(n, ast.Return | ast.Raise) for n in ast.walk(handler))
            guard.catches.append((self.read(handler.body), leaves))
        guard.last = self.read(node.finalbody)
        self.guards.append(guard)


def search_python(text: str) -> Iterator[tuple[int, int, str]]:
    """Yield the line of each stuck flag, the line that can fail, and its name."""
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        found = PythonSearch(node)
        for start, name, value in found.switches:
            resets = [at for at, other, on in found.switches if other == name and not on]
            wait = first_exposed(start, found.waits, resets, found.guards) if value else None
            if wait is not None:
                yield found.lines[start], found.lines[wait], name


def find_stuck_flags(path: str, text: str) -> Iterator[Lead]:
    """Yield each flag that a failure can leave on."""
    is_python = path.lower().endswith((".py", ".pyw"))
    try:
        found = list(search_python(text) if is_python else search_script(path, text))
    except (SyntaxError, ValueError, IndexError, RecursionError):
        # The scan already lists files it could not read.
        return
    for line, wait, name in found:
        yield Lead("COD-01", path, line, f"if the wait on line {wait} fails, {name} stays true")
