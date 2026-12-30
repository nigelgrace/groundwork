"""Find groups of values that act as a hidden state machine."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from groundwork.files import project_files, read_text
from groundwork.states.facts import STATE_NAME, FileFacts, Write
from groundwork.states.python_reader import read_python
from groundwork.states.script_reader import read_script

PYTHON_ENDINGS = {".py", ".pyw"}
SCRIPT_ENDINGS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
SCRIPT_ENDINGS |= {".html", ".htm", ".vue", ".svelte"}

# Built code has very long lines, and nobody edits it.
LONGEST_USUAL_LINE = 5_000


@dataclass(frozen=True)
class StateValue:
    """One value that seems to hold state."""

    name: str
    kind: str
    writes: tuple[Write, ...]


@dataclass(frozen=True)
class Group:
    """Values in one place that may form a state machine together."""

    path: str
    scope: str
    values: tuple[StateValue, ...]

    @property
    def is_shared(self) -> bool:
        """Return True if more than one function changes these values."""
        writes = [w for v in self.values for w in v.writes]
        return any(w.owner for w in writes) or len({w.part for w in writes}) > 1

    @property
    def weight(self) -> tuple[bool, int, int]:
        """Return how much attention this needs. Shared and late changes cause most faults."""
        late = sum(w.late for v in self.values for w in v.writes if w.kind != "start")
        return self.is_shared, late, len(self.values)


def read_file(project: Path, path: Path) -> FileFacts | None:
    """Return the facts about one file, or None if it is not code we can read."""
    ending = path.suffix.lower()
    if ending not in PYTHON_ENDINGS | SCRIPT_ENDINGS:
        return None
    name = path.relative_to(project).as_posix()
    family = "python" if ending in PYTHON_ENDINGS else "script"
    text = read_text(path)
    if text is None:
        return FileFacts(name, family, problem="it is too large or not plain text")
    if family == "python":
        return read_python(name, text)
    if max((len(line) for line in text.splitlines()), default=0) > LONGEST_USUAL_LINE:
        return FileFacts(name, family, problem="it looks like built code")
    return read_script(name, text)


def read_project(project: Path) -> list[FileFacts]:
    """Return the facts about every code file."""
    return [facts for path in project_files(project) if (facts := read_file(project, path))]


def kind_of(writes: list[Write], compared: set[str]) -> str | None:
    """Return what sort of state a value holds, or None if it seems to hold data."""
    known = [value for w in writes for value in w.values or ()]
    words = {v for v in known if isinstance(v, str) and STATE_NAME.fullmatch(v)}
    words |= {v for v in compared if STATE_NAME.fullmatch(v)}
    if any(isinstance(value, bool) for value in known):
        return "flag"
    if len(words) > 1:
        return "status"
    sets_more = any(w.values is None or None not in w.values for w in writes)
    return "can be empty" if None in known and sets_more else None


def find_groups(facts: FileFacts) -> list[Group]:
    """Return the likely state machines in one file."""
    places: dict[str, dict[str, list[Write]]] = defaultdict(lambda: defaultdict(list))
    for write in facts.writes:
        if write.kind != "field" and write.scope and write.name:
            places[write.scope][write.name].append(write)
    groups = []
    for scope, names in places.items():
        values = []
        for name, writes in names.items():
            changes = [w for w in writes if w.kind != "start"]
            kind = kind_of(writes, facts.compared.get((scope, name), set()))
            # A plain variable set in one place never changes. An object may be made elsewhere.
            if kind and changes and (len(writes) > 1 or changes[0].owner):
                values.append(StateValue(name, kind, tuple(writes)))
        group = Group(facts.path, scope, tuple(values))
        # One flag alone has only two states, and both are usually meant.
        is_group = len(values) > 1 or any(v.kind == "status" for v in values)
        # A function that fills in its own empty values is ordinary code.
        is_plain = not group.is_shared and all(v.kind == "can be empty" for v in values)
        if is_group and not is_plain:
            groups.append(group)
    return groups


def find_all(project: Path) -> tuple[list[Group], list[FileFacts]]:
    """Return every likely state machine, most urgent first, and files with problems."""
    files = read_project(project)
    groups = [group for facts in files for group in find_groups(facts)]
    groups.sort(key=lambda g: g.weight, reverse=True)
    return groups, [facts for facts in files if facts.problem]
