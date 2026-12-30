"""A lead: a place worth checking. It is not yet a finding."""

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Lead:
    """One place where a rule may be broken, and what noticed it."""

    rule: str
    path: str
    line: int
    note: str
    source: str = "groundwork"
