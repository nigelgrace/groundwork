"""Report files that changed when they should not have.

This notices a change after it happens. It cannot stop one.
"""

import re
from dataclasses import dataclass

TEST_FILE = re.compile(r"(?:^|/)(?:tests?|__tests__|spec)/|(?:^|/)test_[^/]+$|[._-](?:test|spec)\.")


@dataclass(frozen=True)
class Changes:
    """The files that changed since the scan."""

    expected: list[str]
    tests: list[str]
    unexpected: list[str]


def compare(before: dict[str, str], after: dict[str, str], allowed: set[str]) -> Changes:
    """Sort each changed, new or deleted file into a group."""
    names = sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n))
    expected = [n for n in names if n in allowed]
    rest = [n for n in names if n not in allowed]
    # A fix usually adds a test. Changing an old test can hide a fault, so report that.
    tests = [n for n in rest if TEST_FILE.search(n) and n not in before]
    return Changes(expected, tests, [n for n in rest if n not in tests])
