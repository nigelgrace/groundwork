"""List and read a project's own files safely."""

import os
from collections.abc import Iterator
from pathlib import Path

# Folders that hold other people's code or built files. Hidden folders are skipped too.
SKIPPED_FOLDERS = {"node_modules", "vendor", "venv", "env", "dist", "build", "__pycache__"}

# Stops a very large folder, such as a whole user folder, from taking too long.
MOST_FILES = 50_000

# Files larger than this are usually data or built code.
MOST_BYTES = 1_000_000


def project_files(project: Path) -> Iterator[Path]:
    """Yield the project's files in name order. Links are skipped, as they can lead outside."""
    seen = 0
    for folder, folders, files in os.walk(project):
        # Changing this list in place tells os.walk which folders to skip.
        folders[:] = sorted(
            f for f in folders if f not in SKIPPED_FOLDERS and not f.startswith(".")
        )
        for name in sorted(files):
            path = Path(folder) / name
            if not path.is_symlink():
                yield path
        seen += len(files)
        if seen >= MOST_FILES:
            return


def read_text(path: Path) -> str | None:
    """Return a file's text, or None if it is too large, missing or not text."""
    try:
        if path.stat().st_size > MOST_BYTES:
            return None
        return path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return None


def show(text: str, limit: int = 200) -> str:
    """Return text that is safe to print on one line, as project files can hold anything."""
    safe = "".join(c if c.isprintable() else "?" for c in text)
    return safe if len(safe) <= limit else safe[: limit - 1] + "…"
