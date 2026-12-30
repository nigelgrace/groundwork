"""Checks the language recommendation."""

from pathlib import Path

import pytest
from conftest import run_gw
from groundwork import choices

KINDS = choices.load_kinds()

# What each sample project should get: the best choice, then the best installed one.
SAMPLES = [
    ("a tip calculator", "page", set(), "HTML, CSS and JavaScript", None),
    ("a stock system", "web-app", {"python"}, "TypeScript", "HTML, CSS and JavaScript"),
    ("a stock system", "web-app", {"node"}, "TypeScript", None),
    ("a club booking site", "web-server", {"python"}, "TypeScript", "Python for the server"),
    ("a bank statement sorter", "tool", {"python"}, "Python", None),
    ("a bank statement sorter", "tool", {"node", "powershell"}, "Python", "JavaScript"),
    ("a bank statement sorter", "tool", {"powershell"}, "Python", "PowerShell"),
    ("a folder tidier for Windows", "windows-script", {"powershell"}, "PowerShell", None),
    ("a skill for an AI tool", "skill", {"python"}, "Written instructions, with Python", None),
    ("a label printer for one shop", "desktop-windows", {"python"}, "C#", "Python with Tkinter"),
    ("a photo sorter for everyone", "desktop-any", {"python"}, "TypeScript with", "Python with"),
]


@pytest.mark.parametrize(("project", "kind", "found", "best", "ready"), SAMPLES)
def test_each_sample_project_gets_the_right_language(
    project: str, kind: str, found: set[str], best: str, ready: str | None
) -> None:
    """The best choice always comes first, even when it is not installed."""
    lines = choices.advice(KINDS[kind], found)
    assert lines[0].startswith(f"Best choice: {best}"), project
    installed = [line for line in lines if line.startswith("Best choice with what is installed")]
    if ready is None:
        assert installed == []
        assert "Ready to use" in lines[1]
    else:
        assert installed[0].startswith(f"Best choice with what is installed: {ready}")
        assert any("Official site: https://" in line for line in lines)
        assert any(line.startswith("What that gives up: ") for line in lines)


def test_a_small_gain_does_not_ask_the_user_to_install_something() -> None:
    """New software is only worth it for a clear gain."""
    assert "recommend the installed one" in choices.advice(KINDS["web-server"], {"python"})[-1]
    assert "Recommend the best choice" in choices.advice(KINDS["web-app"], {"python"})[-1]


@pytest.mark.parametrize("kind", KINDS.values(), ids=KINDS)
def test_every_option_is_complete(kind: choices.Kind) -> None:
    """A second choice must say what it gives up."""
    assert all(set(option.needs) <= set(choices.PROGRAMS) for option in kind.options)
    assert all(option.gives_up for option in kind.options[1:])
    assert kind.options[0].gives_up == ""


def test_existing_code_comes_first(tmp_path: Path) -> None:
    """A new part of an old project should not add a language without a reason."""
    (tmp_path / "app.py").touch()
    output = run_gw("languages", "--kind", "web-app", cwd=tmp_path).stdout
    assert output.startswith("Code already here: Python. Keep to it")


def test_without_a_kind_it_lists_them_all(tmp_path: Path) -> None:
    """The model needs the list to choose from."""
    result = run_gw("languages", cwd=tmp_path)
    assert result.returncode == 0
    assert all(f"- {kind}: " in result.stdout for kind in KINDS)
    assert "Installed: Python" in result.stdout


def test_dotnet_without_its_build_kit_does_not_count(tmp_path: Path) -> None:
    """Many computers can run .NET apps but not make them."""
    assert not choices.can_build("dotnet", tmp_path / "dotnet.exe")
    (tmp_path / "sdk").mkdir()
    assert choices.can_build("dotnet", tmp_path / "dotnet.exe")


def test_an_unknown_kind_is_refused(tmp_path: Path) -> None:
    """A wrong word must not look like advice."""
    assert run_gw("languages", "--kind", "spaceship", cwd=tmp_path).returncode == 2
