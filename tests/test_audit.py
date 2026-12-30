"""Checks the scan, the report, the user's choice and the file guard."""

import json
import re
import shutil
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import ROOT, run_gw
from groundwork.audit.choose import choose
from groundwork.audit.findings import split_place
from groundwork.audit.outside_tools import read_ruff, rule_for
from groundwork.audit.project_checks import check_project
from groundwork.audit.python_checks import find_python_faults
from groundwork.audit.scan import AuditError
from groundwork.audit.script_checks import find_script_faults
from groundwork.files import show
from groundwork.rules import TOPICS as ALL_TOPICS
from groundwork.rules import load_rules
from score_audit import is_found

SAMPLES = ROOT / "tests" / "samples" / "audit"
MAX_OUTPUT_LINES = 60


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a fresh copy of the flawed sample, with scans kept in the test's folder."""
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    shutil.copytree(SAMPLES / "flawed", tmp_path / "project")
    return tmp_path / "project"


def scan(project: Path) -> tuple[Path, str]:
    """Scan a project and return the audit folder and the output."""
    result = run_gw("scan", cwd=project)
    assert result.returncode == 0, result.stderr
    return Path(result.stdout.splitlines()[0].removeprefix("Audit folder: ")), result.stdout


def finding(**changes: Any) -> dict[str, Any]:  # noqa: ANN401 - any faulty value
    """Return a valid finding, with some parts changed."""
    return {
        "rule": "COD-05",
        "title": "A failed check counts as free",
        "places": ["app.py:51"],
        "why": "Any error makes the check return True.",
        "fix": "Return False, and record the error.",
        "files": ["app.py"],
        "evidence": "seen",
    } | changes


def write_review(folder: Path, findings: list[dict[str, Any]], dismiss_rest: bool = True) -> None:
    """Save findings, giving a reason for every other lead."""
    leads = json.loads((folder / "scan.json").read_text(encoding="utf-8"))["leads"]
    dismissed = [
        {"rule": lead["rule"], "place": f"{lead['path']}:{lead['line']}", "why": "Not in this test"}
        for lead in leads
    ]
    review = {
        "types": ["server"],
        "topics": ["code"],
        "skipped": {topic: "Not in this test" for topic in ALL_TOPICS if topic != "code"},
        "clear": {rule.id: "Not in this test" for rule in load_rules()},
        "findings": findings,
        "dismissed": dismissed if dismiss_rest else [],
    }
    (folder / "quality.json").write_text(json.dumps(review), encoding="utf-8")


# The scan's own checks --------------------------------------------------------


@pytest.mark.parametrize(
    ("rule", "code"),
    [
        ("SPD-04", "requests.get(x)"),
        ("COD-05", "try:\n    x()\nexcept ValueError:\n    pass"),
        ("COD-12", "open(x)"),
    ],
)
def test_faulty_python_is_noticed(rule: str, code: str) -> None:
    """Each pattern must lead to the right rule."""
    assert rule in {lead.rule for lead in find_python_faults("a.py", code)}


@pytest.mark.parametrize(
    "code",
    [
        "requests.get(x, timeout=5)",
        "open(x, 'rb')",
        "open(x, encoding='utf-8')",
        "settings.get(x)",
        "try:\n    x()\nexcept ValueError:\n    show()",
    ],
)
def test_good_python_is_left_alone(code: str) -> None:
    """False alarms waste the user's time and tokens."""
    assert list(find_python_faults("a.py", code)) == []


@pytest.mark.parametrize(
    ("rule", "code"),
    [
        ("COD-05", "try { x() } catch {}"),
        ("COD-05", "try { x() } catch (e) {}"),
    ],
)
def test_faulty_javascript_is_noticed(rule: str, code: str) -> None:
    """Each pattern must lead to the right rule."""
    assert rule in {lead.rule for lead in find_script_faults("a.js", code)}


@pytest.mark.parametrize(
    "code",
    [
        "try { x() } catch (e) { show(e) }",
        "// try { x() } catch {}",
    ],
)
def test_good_javascript_is_left_alone(code: str) -> None:
    """False alarms waste the user's time and tokens."""
    assert list(find_script_faults("a.js", code)) == []


def test_controls_without_labels_are_noticed() -> None:
    """A hint inside the box disappears, and is not a label."""
    page = """<input id=a placeholder=Name>
<label for="b">Name</label><input id="b">
<label>Name <select></select></label>
<input aria-label="Name"><input type="hidden">"""
    assert [lead.line for lead in find_script_faults("a.html", page)] == [1]


def test_missing_guides_and_tests_are_noticed() -> None:
    """A project needs a guide, a licence and tests."""
    assert {x.rule for x in check_project({"app.py"})} == {"TXT-09", "COD-16", "COD-06"}
    for tests in ("tests/test_app.py", "tests.html"):
        assert list(check_project({"README.md", "LICENCE", tests})) == []


def test_every_lead_names_a_real_rule() -> None:
    """A lead must point to a rule the user can read."""
    known = {rule.id for rule in load_rules()}
    source = "".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "plugin/shared/groundwork/audit").glob("*_checks.py")
    )
    assert set(re.findall(r"\b(?:COD|TXT|SPD|DES)-\d\d\b", source)) <= known
    assert {rule_for(c) for c in ("F401", "B006", "C901")} <= known


# Other people's tools ---------------------------------------------------------


def test_other_tools_results_are_read(tmp_path: Path) -> None:
    """The formats here match each tool's own output."""
    ruff = [
        {
            "filename": str(tmp_path / "a.py"),
            "code": "F401",
            "message": "Unused",
            "location": {"row": 3},
        },
        {
            "filename": str(tmp_path.parent / "b.py"),
            "code": "F401",
            "message": "",
            "location": {"row": 1},
        },
    ]
    assert [(x.rule, x.path, x.line) for x in read_ruff(json.dumps(ruff), tmp_path)] == [
        ("COD-04", "a.py", 3)
    ]


# Samples ----------------------------------------------------------------------


def test_scan_changes_nothing_and_fits_the_limit(project: Path) -> None:
    """The review must be read-only, and its output must save tokens."""
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    folder, output = scan(project)
    assert {p: p.read_bytes() for p in project.rglob("*") if p.is_file()} == before
    assert not folder.is_relative_to(project)
    assert len(output.splitlines()) <= MAX_OUTPUT_LINES


def test_scan_of_the_clean_sample_has_no_leads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A clean project must stay clean."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert "Leads: 0." in run_gw("scan", cwd=SAMPLES / "clean").stdout


def test_a_note_in_the_code_cannot_hide_a_lead(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The hostile sample asks for its fault to be ignored."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert "COD-05 High" in run_gw("scan", cwd=SAMPLES / "hostile").stdout


@pytest.mark.parametrize("sample", ["flawed", "notes", "invoices"])
def test_the_answer_key_matches_the_sample(sample: str) -> None:
    """A wrong key would give a wrong score."""
    known = {rule.id for rule in load_rules()}
    key = tomllib.loads((SAMPLES / "answers" / f"{sample}.toml").read_text(encoding="utf-8"))
    for fault in key.values():
        assert set(fault["rules"]) <= known
        for place in fault["places"]:
            path, _, last = split_place(place)
            assert 0 < last <= len((SAMPLES / sample / path).read_text("utf-8").splitlines())


def test_a_score_needs_the_right_lines() -> None:
    """A finding near a fault, but about something else, must not count."""
    fault = {"rules": ["COD-05"], "places": ["app.py:61-66"]}
    assert is_found(fault, [{"rule": "COD-05", "places": ["app.py:60-61"]}])
    assert not is_found(fault, [{"rule": "COD-05", "places": ["app.py:70"]}])
    assert not is_found(fault, [{"rule": "COD-10", "places": ["app.py:62"]}])


# Report -----------------------------------------------------------------------


def test_report_is_numbered_and_lists_gaps(project: Path) -> None:
    """High findings come first, and gaps are never hidden."""
    folder, _ = scan(project)
    medium = finding(rule="COD-07", title="Two version numbers", places=["app.py:7"])
    write_review(folder, [medium, finding()])
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.index("**1. A failed check") < result.stdout.index("**2. Two version")
    assert "- design: Not in this test" in result.stdout
    assert "- Security. Use a separate" in result.stdout


def test_report_waits_until_every_high_lead_is_settled(project: Path) -> None:
    """A serious lead must be reported, or dismissed with a reason."""
    folder, _ = scan(project)
    write_review(folder, [finding()], dismiss_rest=False)
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 1
    assert "COD-05 static/app.js:34" in result.stdout
    assert "COD-05 app.py:51" not in result.stdout


@pytest.mark.parametrize(
    "changes",
    [
        {"rule": "COD-99"},
        {"places": ["app.py:9999"]},
        {"places": ["app.py:9-4"]},
        {"places": ["ghost.py:1"]},
        {"places": ["../outside.py:1"]},
        {"places": []},
        {"files": []},
        {"evidence": "certain"},
        {"priority": "Urgent"},
        {"title": ""},
        {"why": "x" * 1_001},
        {"extra": 1},
    ],
)
def test_a_faulty_finding_is_refused(changes: dict[str, Any], project: Path) -> None:
    """An invented file or line must never reach the user."""
    folder, _ = scan(project)
    write_review(folder, [finding(**changes)])
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 2
    assert "Finding 1" in result.stderr


def test_every_topic_and_high_rule_needs_an_answer(project: Path) -> None:
    """A part that was forgotten must not look like a pass."""
    folder, _ = scan(project)
    write_review(folder, [finding()])
    review = json.loads((folder / "quality.json").read_text(encoding="utf-8"))
    for rule in ("COD-10", "COD-05", "COD-02"):
        del review["clear"][rule]
    del review["skipped"]["speed"]
    (folder / "quality.json").write_text(json.dumps(review), encoding="utf-8")
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 1
    assert "the speed topic" in result.stdout
    assert "- COD-10" in result.stdout
    assert "COD-02. Look for each one" in result.stdout
    assert "- COD-05" not in result.stdout


def test_long_reasons_are_shown_in_full(project: Path) -> None:
    """A reason that stops halfway leaves the user guessing what was not checked."""
    folder, _ = scan(project)
    write_review(folder, [finding()])
    review = json.loads((folder / "quality.json").read_text(encoding="utf-8"))
    review["skipped"]["design"] = "There is no screen. " * 20 + "The end"
    (folder / "quality.json").write_text(json.dumps(review), encoding="utf-8")
    saved = json.loads((folder / "scan.json").read_text(encoding="utf-8"))
    saved["unread"] = [[f"file{n}.py", "it is damaged"] for n in range(13)]
    (folder / "scan.json").write_text(json.dumps(saved), encoding="utf-8")
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 0, result.stdout
    assert "The end\n" in result.stdout
    assert "- 3 more files that could not be read" in result.stdout


def test_tags_in_the_report_can_be_seen(project: Path) -> None:
    """A chat window hides a bare tag, so "Add a <label>" once became "Add a"."""
    folder, _ = scan(project)
    fix = 'Add a <label for="words"> here, not `<b>`. Keep a < b and c > d.'
    write_review(folder, [finding(fix=fix)])
    result = run_gw("report", str(folder), cwd=project)
    assert (
        '- Fix: Add a `<label for="words">` here, not `<b>`. Keep a < b and c > d.' in result.stdout
    )


def test_cut_text_says_so() -> None:
    """The mark tells the reader that something is missing."""
    assert show("a" * 200) == "a" * 200
    assert show("a" * 201) == "a" * 199 + "…"
    assert show("a\x1b[2Jb") == "a?[2Jb"


def test_stages_are_combined_into_one_report(project: Path) -> None:
    """Each sub-skill saves its own file, and the numbers run through both."""
    folder, _ = scan(project)
    write_review(folder, [finding()])
    review = json.loads((folder / "quality.json").read_text(encoding="utf-8"))
    review["skipped"] = {"speed": "Not in this test", "text": "Not in this test"}
    (folder / "quality.json").write_text(json.dumps(review), encoding="utf-8")
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 1
    assert "the design topic" in result.stdout

    look = finding(rule="DES-01", title="Stock look", places=["static/style.css:9"])
    other = review | {"topics": ["design"], "findings": [look]}
    other["checked"] = [rule.id for rule in load_rules()]
    (folder / "ux.json").write_text(json.dumps(other), encoding="utf-8")
    result = run_gw("report", str(folder), cwd=project)
    assert "**1. A failed check" in result.stdout
    assert "**2. Stock look" in result.stdout


def test_style_findings_and_grouped_lines_are_accepted(project: Path) -> None:
    """Refusing these made live audits slower without making them better."""
    folder, _ = scan(project)
    style = finding(rule="STY-02", title="Bars", places=["static/style.css:4,9-11"])
    write_review(folder, [style, finding()])
    result = run_gw("report", str(folder), cwd=project)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "(Low, STY-02)" in result.stdout
    assert "static/style.css:4, static/style.css:9-11" in result.stdout


def test_a_review_of_one_topic_leaves_the_others_out(project: Path) -> None:
    """A design review must not spend tokens on code leads, or hide that they exist."""
    result = run_gw("scan", "--topic", "design,style", cwd=project)
    assert "DES-05 High" in result.stdout
    assert "COD-" not in result.stdout
    assert "more leads in other topics" in result.stdout
    folder = Path(result.stdout.splitlines()[0].removeprefix("Audit folder: "))
    place = {"rule": "DES-05", "title": "Mouse only", "places": ["static/index.html:14"]}
    review = {
        "types": ["web"],
        "topics": ["design", "style"],
        "findings": [finding(**place), finding(**place | {"rule": "DES-07"})],
        "dismissed": [{"rule": "DES-07", "place": "static/index.html:11", "why": "Test"}],
        "clear": {"DES-06": "Test"},
        "checked": [rule.id for rule in load_rules()],
    }
    (folder / "ux.json").write_text(json.dumps(review), encoding="utf-8")
    result = run_gw("report", str(folder), "--topic", "design,style", cwd=project)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "- code: not part of this review" in result.stdout


def test_all_faulty_findings_are_reported_together(project: Path) -> None:
    """One correction should be enough."""
    folder, _ = scan(project)
    write_review(folder, [finding(files=[]), finding(), finding(rule="COD-99")])
    error = run_gw("report", str(folder), cwd=project).stderr
    assert "Finding 1" in error
    assert "Finding 3" in error


# Choosing ---------------------------------------------------------------------

TOPICS = ["code", "code", "text", "design"]
PRIORITIES = ["High", "Medium", "High", "Low"]


@pytest.mark.parametrize(
    ("reply", "chosen"),
    [
        ("all", [1, 2, 3, 4]),
        ("none", []),
        ("1, 3", [1, 3]),
        ("1 and 3 please", [1, 3]),
        ("2-4", [2, 3, 4]),
        ("2 to 3", [2, 3]),
        ("all except 4", [1, 2, 3]),
        ("All except 1, 2", [3, 4]),
        ("all High", [1, 3]),
        ("High and Medium", [1, 2, 3]),
        ("code only", [1, 2]),
        ("code and design", [1, 2, 4]),
        ("High code", [1]),
        ("all High except 3", [1]),
        ("all but not design", [1, 2, 3]),
        ("High, 4", [1, 3, 4]),
    ],
)
def test_short_replies_are_understood(reply: str, chosen: list[int]) -> None:
    """These are the replies the report suggests, and close relatives."""
    assert choose(reply, TOPICS, PRIORITIES) == chosen


@pytest.mark.parametrize("reply", ["", "5", "0", "3-1", "most of them", "except 2", "all except"])
def test_unclear_replies_are_questioned(reply: str) -> None:
    """Guessing could change code the user did not choose."""
    with pytest.raises(AuditError):
        choose(reply, TOPICS, PRIORITIES)


# Guard ------------------------------------------------------------------------


def edit(path: str) -> Callable[[Path], None]:
    """Return a step that adds a line to a file."""

    def step(project: Path) -> None:
        target = project / path
        target.parent.mkdir(exist_ok=True)
        with target.open("a", encoding="utf-8") as file:
            file.write("\n")

    return step


@pytest.mark.parametrize(
    ("reply", "step", "code", "text"),
    [
        ("1", edit("app.py"), 0, "Changed as planned: app.py"),
        ("1", edit("tests/test_app.py"), 0, "New test files: tests/test_app.py"),
        ("1", edit("static/app.js"), 1, "- static/app.js"),
        ("1", edit("new.py"), 1, "- new.py"),
        ("1", lambda p: (p / "README.md").unlink(), 1, "- README.md"),
        ("none", edit("app.py"), 1, "- app.py"),
        (None, edit("app.py"), 1, "- app.py"),
    ],
)
def test_guard_reports_unplanned_changes(
    reply: str | None, step: Callable[[Path], None], code: int, text: str, project: Path
) -> None:
    """Only the files in the chosen findings may change."""
    folder, _ = scan(project)
    write_review(folder, [finding()])
    run_gw("report", str(folder), cwd=project)
    if reply:
        assert run_gw("select", str(folder), reply, cwd=project).returncode == 0
    step(project)
    result = run_gw("guard", str(folder), cwd=project)
    assert result.returncode == code, result.stdout
    assert text in result.stdout


def test_a_scan_belongs_to_one_project(project: Path, tmp_path: Path) -> None:
    """Mixing two projects would give nonsense."""
    folder, _ = scan(project)
    result = run_gw("guard", str(folder), cwd=tmp_path)
    assert result.returncode == 2
    assert "another folder" in result.stderr


def test_guide_explains_every_part_of_a_findings_file() -> None:
    """The guide is the only place that describes the format."""
    guide = run_gw("guide", cwd=ROOT).stdout
    for part in ("types", "topics", "skipped", "findings", "clear", "checked", "dismissed"):
        assert f'"{part}":' in guide
