"""Find which programming languages a project uses, from its file names."""

import os
from pathlib import Path

ENDINGS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".html": "javascript",  # Web pages often hold scripts.
    ".ts": "typescript",
    ".tsx": "typescript",
}

# Folders that hold other people's code or built files. Hidden folders are skipped too.
SKIPPED_FOLDERS = {"node_modules", "vendor", "venv", "env", "dist", "build", "__pycache__"}

# Stops a very large folder, such as a whole user folder, from taking too long.
MOST_FILES = 50_000


def find_languages(project: Path) -> set[str]:
    """Return the languages found. Very large projects are only partly searched."""
    found: set[str] = set()
    seen = 0
    for _, folders, files in os.walk(project):
        # Changing this list in place tells os.walk which folders to skip.
        folders[:] = [f for f in folders if f not in SKIPPED_FOLDERS and not f.startswith(".")]
        found |= {ENDINGS[end] for name in files if (end := Path(name).suffix.lower()) in ENDINGS}
        seen += len(files)
        if seen >= MOST_FILES or found == set(ENDINGS.values()):
            break
    return found
