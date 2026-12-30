"""Find which programming languages a project uses, from its file names."""

from pathlib import Path

from groundwork.files import project_files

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


def find_languages(project: Path) -> set[str]:
    """Return the languages found. Very large projects are only partly searched."""
    found: set[str] = set()
    for path in project_files(project):
        language = ENDINGS.get(path.suffix.lower())
        if language:
            found.add(language)
        if found == set(ENDINGS.values()):
            break
    return found
