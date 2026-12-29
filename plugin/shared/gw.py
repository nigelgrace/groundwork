"""Start Groundwork's checks.

This file uses only old Python syntax. That lets an old version of Python read
it and show the advice below, rather than stop with a confusing error. The
quotes around newer types are there for the same reason.
"""

import sys

OLDEST_PYTHON = (3, 11)
EXIT_PYTHON_TOO_OLD = 3


def python_problem(version: "tuple[int, ...]") -> "str | None":
    """Return advice if this Python version is too old, or None if it is fine."""
    if tuple(version[:2]) >= OLDEST_PYTHON:
        return None
    return "Groundwork needs Python %d.%d or later. This is Python %d.%d." % (
        OLDEST_PYTHON + tuple(version[:2])
    )


def main() -> int:
    """Check the Python version, then run the command."""
    problem = python_problem(sys.version_info[:2])
    if problem:
        sys.stderr.write(problem + "\n")
        return EXIT_PYTHON_TOO_OLD

    # The plugin folder can be read-only, so do not save cached files there.
    sys.dont_write_bytecode = True

    # Import here, because old Python versions cannot read this code.
    from groundwork.cli import run

    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
