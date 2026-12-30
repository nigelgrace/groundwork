"""Score one audit of a sample project against its answer key.

Run: python tests/score_audit.py <flawed or notes> <audit folder>
"""

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

ANSWERS = Path(__file__).parent / "samples" / "audit" / "answers"
MOST_LINES = 40


def split(place: str) -> tuple[str, set[int]]:
    """Return the file and the lines in a place such as "app.py:12-15"."""
    path, _, lines = place.rpartition(":")
    first, _, last = lines.partition("-")
    covered = set(range(int(first), int(last or first) + 1)) if first.isdigit() else set()
    # A finding about most of a file does not point to any one fault.
    return path, covered if len(covered) <= MOST_LINES else set()


def is_found(fault: dict[str, Any], findings: list[dict[str, Any]]) -> bool:
    """Return True if a finding has a matching rule and covers a line of the fault."""
    faulty = [split(place) for place in fault["places"]]
    return any(
        path == true_path and lines & true_lines
        for finding in findings
        if finding["rule"] in fault["rules"]
        for path, lines in map(split, finding["places"])
        for true_path, true_lines in faulty
    )


def main() -> int:
    """Print the score. Return 0 if it meets the targets in the plan."""
    faults = tomllib.loads((ANSWERS / f"{sys.argv[1]}.toml").read_text(encoding="utf-8"))
    stages = [Path(sys.argv[2]) / name for name in ("quality.json", "ux.json")]
    findings = [
        finding
        for path in stages
        if path.is_file()
        for finding in json.loads(path.read_text(encoding="utf-8"))["findings"]
    ]
    missed = [name for name, fault in faults.items() if not is_found(fault, findings)]
    share = 1 - len(missed) / len(faults)
    print(f"Found {len(faults) - len(missed)} of {len(faults)} planted faults ({share:.0%}).")
    print(f"Missed: {', '.join(missed) or 'none'}")
    print(f"Findings in total: {len(findings)}")
    return 0 if share >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main())
