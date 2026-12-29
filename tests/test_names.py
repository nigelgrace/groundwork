"""The style name check: keeps names and private details out of the wrong files."""

import re
import shutil
import subprocess
from pathlib import Path

from conftest import PLUGIN, ROOT

# Files allowed to credit the author.
CREDIT_FILES = {"LICENSE", "README.md", "plugin.json", "marketplace.json", "CHANGELOG.md"}

EMAIL = re.compile(r"[\w.+-]+@(?!example\.)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.IGNORECASE)
HOME_FOLDER = re.compile(r"(?:[A-Z]:[\\/]+Users|/home|/Users|/c/Users)[\\/]+\w+", re.IGNORECASE)


def name_pattern(author: str) -> re.Pattern[str]:
    """Match the first name, longer forms of it, and the surname with a capital letter."""
    first, *rest = author.split()
    parts = [rf"(?i:\b{re.escape(first)}\w*)", *(rf"\b{re.escape(word)}\b" for word in rest)]
    return re.compile("|".join(parts))


def find(pattern: re.Pattern[str], text: str, label: str) -> list[str]:
    """Return "file:line" for each line that matches."""
    lines = enumerate(text.splitlines(), start=1)
    return [f"{label}:{number}" for number, line in lines if pattern.search(line)]


def without_credit(text: str) -> str:
    """Blank out the author line in a skill's settings, which is an allowed credit."""
    return re.sub(r"\A(---\n(?:(?!---\n).*\n)*?)  author: .*\n", r"\1\n", text)


def published_files() -> list[Path]:
    """Return every file Git would publish, including new ones."""
    git = shutil.which("git")
    assert git, "Git is needed to run this test"
    result = subprocess.run(
        [git, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return [ROOT / name for name in result.stdout.split("\0") if name and (ROOT / name).is_file()]


def test_style_and_guidance_name_nobody(author: str) -> None:
    """The style, rules, guidance, code and test projects must not name the author."""
    pattern = name_pattern(author)
    found: list[str] = []
    for path in published_files():
        in_scope = path.is_relative_to(PLUGIN) or path.is_relative_to(ROOT / "tests")
        if in_scope and path.name not in CREDIT_FILES:
            text = without_credit(path.read_text(encoding="utf-8"))
            found += find(pattern, text, path.relative_to(ROOT).as_posix())
    assert found == []


def test_no_private_details_are_published() -> None:
    """No published file may hold an email address or a personal folder path."""
    found: list[str] = []
    for path in published_files():
        text = path.read_text(encoding="utf-8")
        label = path.relative_to(ROOT).as_posix()
        found += find(EMAIL, text, label) + find(HOME_FOLDER, text, label)
    assert found == []


def test_the_check_itself_works() -> None:
    """Planted details must be found, and ordinary words must not be."""
    names = name_pattern("Alex Stone")
    assert find(names, "ok\nmade by alexander\nby Stone", "f") == ["f:2", "f:3"]
    assert find(names, "a stone wall", "f") == []
    # Built in pieces so that this file does not fail its own check.
    assert EMAIL.search("write to sam" + "@" + "mail.co.uk")
    assert not EMAIL.search("write to sam@example.com")
    assert HOME_FOLDER.search("C:" + r"\Users\sam")
    assert HOME_FOLDER.search("/home" + "/sam")


def test_only_the_credit_line_is_ignored() -> None:
    """A name in a skill's text must still be found."""
    skill = "---\nname: x\nmetadata:\n  author: Alex Stone\n---\nAlex likes blue.\n"
    assert find(name_pattern("Alex Stone"), without_credit(skill), "f") == ["f:6"]
