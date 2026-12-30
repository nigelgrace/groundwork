"""The facts both code readers produce: every place that changes a value."""

import re
from dataclasses import dataclass, field

# A value we can read from the code. None stands for "empty" in every language.
Value = str | bool | None

# Text this short and simple is likely to name a state, such as "loading".
STATE_NAME = re.compile(r"[\w.-]{1,40}")

BOTH_FLAGS: tuple[Value, ...] = (True, False)


@dataclass(frozen=True)
class Write:
    """One place where the code sets a value."""

    line: int
    name: str
    # What holds the value: an object such as "state", or None for a plain variable.
    owner: str | None
    # Where the variable lives: a class, object or function name, or "file".
    scope: str
    # "start" sets the first value, "set" changes it, "field" builds an object
    # whose owner is unknown, and "dynamic" is a change we cannot fully read.
    kind: str
    # The possible values, or None if we cannot tell.
    values: tuple[Value, ...] | None
    # The function it is in, and how many waits come before it there.
    part: str
    waits: int = 0
    # True if it runs later, such as after a wait or in a timer.
    late: bool = False


@dataclass
class FileFacts:
    """Everything learned about one file."""

    path: str
    family: str
    writes: list[Write] = field(default_factory=list)
    # Text each variable is compared with, by scope and name.
    compared: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    # Why the file could not be fully read, if so.
    problem: str | None = None

    def compare(self, scope: str, name: str, value: str) -> None:
        """Record that the code compares a variable with some text."""
        self.compared.setdefault((scope, name), set()).add(value)
