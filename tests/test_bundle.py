"""Checks that users receive only the files they need."""

from conftest import PLUGIN, ROOT

# Every file users receive. Add a file here only if users need it.
EXPECTED = {
    ".claude-plugin/plugin.json",
    "LICENSE",
    "README.md",
    "plugin.json",
    "shared/design.md",
    "shared/groundwork/__init__.py",
    "shared/groundwork/audit/__init__.py",
    "shared/groundwork/audit/choose.py",
    "shared/groundwork/audit/commands.py",
    "shared/groundwork/audit/findings.py",
    "shared/groundwork/audit/guard.py",
    "shared/groundwork/audit/leads.py",
    "shared/groundwork/audit/outside_tools.py",
    "shared/groundwork/audit/project_checks.py",
    "shared/groundwork/audit/python_checks.py",
    "shared/groundwork/audit/scan.py",
    "shared/groundwork/audit/script_checks.py",
    "shared/groundwork/choices.py",
    "shared/groundwork/cli.py",
    "shared/groundwork/design/__init__.py",
    "shared/groundwork/design/colour.py",
    "shared/groundwork/design/commands.py",
    "shared/groundwork/design/directions.py",
    "shared/groundwork/design/hidden.py",
    "shared/groundwork/design/styles.py",
    "shared/groundwork/files.py",
    "shared/groundwork/languages.py",
    "shared/groundwork/plan/__init__.py",
    "shared/groundwork/plan/commands.py",
    "shared/groundwork/plan/document.py",
    "shared/groundwork/plan/progress.py",
    "shared/groundwork/programs.py",
    "shared/groundwork/rules.py",
    "shared/groundwork/states/__init__.py",
    "shared/groundwork/states/commands.py",
    "shared/groundwork/states/crosscheck.py",
    "shared/groundwork/states/facts.py",
    "shared/groundwork/states/finder.py",
    "shared/groundwork/states/model.py",
    "shared/groundwork/states/prove.py",
    "shared/groundwork/states/python_reader.py",
    "shared/groundwork/states/script_reader.py",
    "shared/groundwork/states/stuck.py",
    "shared/groundwork/states/tokens.py",
    "shared/groundwork/style.py",
    "shared/groundwork/tools.py",
    "shared/gw.py",
    "shared/languages.toml",
    "shared/palettes.toml",
    "shared/plan.md",
    "shared/preview.css",
    "shared/python-help.md",
    "shared/rules/code.toml",
    "shared/rules/design.toml",
    "shared/rules/house-style.toml",
    "shared/rules/speed.toml",
    "shared/rules/text.toml",
    "shared/review.md",
    "shared/states.md",
    "skills/code-audit/SKILL.md",
    "skills/code-audit/references/fix.md",
    "skills/code-plan/SKILL.md",
    "skills/code-plan/references/build.md",
    "skills/code-quality/SKILL.md",
    "skills/code-ux/SKILL.md",
}


def test_bundle_holds_only_expected_files() -> None:
    """Build tests, cached files and working notes must never ship."""
    actual = {p.relative_to(PLUGIN).as_posix() for p in PLUGIN.rglob("*") if p.is_file()}
    assert actual == EXPECTED


def test_bundle_has_no_links_to_other_folders() -> None:
    """A link could break, or expose files outside the bundle, once installed."""
    assert [p for p in PLUGIN.rglob("*") if p.is_symlink()] == []


def test_both_licence_copies_match() -> None:
    """The project and the bundle each need a licence, and they must agree."""
    assert (ROOT / "LICENSE").read_bytes() == (PLUGIN / "LICENSE").read_bytes()
