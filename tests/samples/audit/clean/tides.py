"""Show today's high and low tides from a file of tide times."""

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

# A year of tides for one port is about 60 KB, so anything larger is a mistake.
MOST_BYTES = 1_000_000


class TideFileError(ValueError):
    """The tide file cannot be used. The message says what to fix."""


@dataclass(frozen=True)
class Tide:
    """One high or low tide."""

    time: datetime
    height_metres: float


def read_tides(path: Path) -> list[Tide]:
    """Return the tides in a file, earliest first.

    Each row holds a local time, such as 2026-12-18T06:40, and a height in metres.
    Raises TideFileError if the file is missing, too large or wrongly formatted.
    """
    try:
        if path.stat().st_size > MOST_BYTES:
            raise TideFileError("The tide file is too large. Check that it is the right file.")
        with path.open(encoding="utf-8", newline="") as file:
            tides = [read_row(row, number) for number, row in enumerate(csv.reader(file), 1)]
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise TideFileError("We could not read the tide file. Check its name and contents.") from error
    return sorted(tides, key=lambda tide: tide.time)


def read_row(row: list[str], number: int) -> Tide:
    """Return the tide in one row. The row number is used in error messages."""
    try:
        time_text, height_text = row
        time, height = datetime.fromisoformat(time_text), float(height_text)
        # Python reads "nan" as a number, and cannot sort local times with other time zones.
        if time.tzinfo or not math.isfinite(height):
            raise ValueError
        return Tide(time, height)
    except ValueError as error:
        raise TideFileError(f"Row {number} needs a local time and a height in metres.") from error


def describe(tides: list[Tide], day: date) -> str:
    """Return a short description of one day's tides."""
    today = [tide for tide in tides if tide.time.date() == day]
    if not today:
        return f"The file has no tides for {day.day} {day:%B %Y}."
    return "\n".join(f"{tide.time:%H:%M}  {tide.height_metres:.1f} metres" for tide in today)


def main() -> int:
    """Run the command. Return 0 if it worked, or 1 if the file cannot be used."""
    parser = argparse.ArgumentParser(description="Show today's tides.")
    parser.add_argument("file", type=Path, help="a file with a time and a height on each row")
    options = parser.parse_args()
    try:
        print(describe(read_tides(options.file), date.today()))
    except TideFileError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
