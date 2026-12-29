"""Checks the gw command."""

import ast
import os
import stat
from pathlib import Path

import gw
import pytest
from conftest import PLUGIN, SHARED, read_json, run_gw
from groundwork import tools

MAX_OUTPUT_LINES = 60


def make_program(folder: Path, name: str) -> None:
    """Create an empty file that the system treats as a program."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (f"{name}.exe" if os.name == "nt" else name)
    path.touch()
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def test_setup_works_from_any_folder(tmp_path: Path) -> None:
    """Users run the command from their own project, not from the plugin."""
    result = run_gw("setup", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert f"Groundwork {read_json(PLUGIN / 'plugin.json')['version']}" in result.stdout
    assert "Python: ready" in result.stdout
    assert len(result.stdout.splitlines()) <= MAX_OUTPUT_LINES


def test_setup_changes_no_files(tmp_path: Path) -> None:
    """The plugin folder can be read-only, and the project must stay untouched."""
    before = sorted(PLUGIN.rglob("*"))
    run_gw("setup", cwd=tmp_path)
    assert sorted(PLUGIN.rglob("*")) == before
    assert list(tmp_path.iterdir()) == []


def test_unknown_command_fails(tmp_path: Path) -> None:
    """A mistyped command must never look like a passed check."""
    result = run_gw("no-such-command", cwd=tmp_path)
    assert result.returncode == 2
    assert "no-such-command" in result.stderr


def test_a_project_cannot_replace_groundwork_code(tmp_path: Path) -> None:
    """Python files in the project must not load in place of the real ones."""
    for name in ("groundwork", "argparse", "json"):
        (tmp_path / f"{name}.py").write_text("raise SystemExit('hijacked')", encoding="utf-8")
    result = run_gw("setup", cwd=tmp_path)
    assert result.returncode == 0
    assert "hijacked" not in result.stdout + result.stderr


def test_finds_tools_but_ignores_ones_inside_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project could plant a fake tool, so only trust tools outside it."""
    project, installed = tmp_path / "project", tmp_path / "installed"
    make_program(project, "semgrep")
    make_program(project / "bin", "ruff")
    make_program(installed, "gitleaks")
    monkeypatch.setenv("PATH", os.pathsep.join([".", "", str(project / "bin"), str(installed)]))
    monkeypatch.chdir(project)
    found, missing = tools.survey(project)
    assert found == ["gitleaks"]
    assert {"semgrep", "ruff"} <= set(missing)


@pytest.mark.parametrize(
    ("version", "supported"), [((2, 7), False), ((3, 10), False), ((3, 11), True), ((4, 0), True)]
)
def test_old_python_gets_clear_advice(version: tuple[int, int], supported: bool) -> None:
    """Old versions need a helpful message, not a crash."""
    problem = gw.python_problem(version)
    assert (problem is None) == supported
    if problem:
        assert "3.11" in problem


def test_start_file_can_be_read_by_old_python() -> None:
    """The version message only appears if old Python can read the file."""
    ast.parse((SHARED / "gw.py").read_text(encoding="utf-8"), feature_version=(3, 7))
