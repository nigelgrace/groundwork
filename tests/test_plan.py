"""Checks plans, their approval and their build steps."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from conftest import PLUGIN, run_gw
from groundwork.plan.document import count_words

GOOD = """# Plan: Pantry list

Project types: web

## 1. Purpose
Shows what food is in the house, for one family.

## 2. Users
Two adults who share one tablet in the kitchen.

## 3. Scope
Add, use up and search for food. Not included: shopping lists and sharing.

## 4. Language
HTML, CSS and JavaScript, because it needs nothing installed.

## 5. Data
Each item has an ID, a name and a count, kept in the browser.

## 6. Structure
One page, one style file, and one script for storage.

## 7. States
| Part | States | Never |
|---|---|---|
| Saving, in `save.json` | ready, saving, failed | saving and failed |

## 8. Screens
One list on a cream page, with dark green text.

| Colour | Light | Dark |
|---|---|---|
| Background | `#fbf7ea` | #14201a |
| Text | `#1f3d2b` | #e9efe6 |
| Accent | #a03e1c | #e58a63 |
| Accent text | #ffffff | #24100a |

## 9. Main decisions
| Rule | Decision |
|---|---|
| COD-01 Clear states | One value called "stage" holds the state |
| COD-05 Failures | A failed save keeps the text and offers another try |
| **COD-10** | Removing an item asks first, and names the item |
| DES-05 | Every task works with Tab, Enter and Escape |
| DES-06 | The green on cream has a contrast of 10 to 1 |
| DES-07 | Each button names its item, such as "Use up milk" |

## 10. Security
Nothing private is stored. The owner will run a security review before release.

## 11. Tests
Saved items are still there after a restart. Run `node --test`.

## 12. Build steps
| Step | What we build | Done when |
|---|---|---|
| 1. Storage | `save.js` and `load.js` | Items are still there after a restart |
| 2. List | The page and its search | A search for milk shows only milk |

## 13. Open questions
None
"""

MODEL: dict[str, Any] = {
    "variables": {"stage": {"code": None, "values": ["ready", "saving", "failed"]}},
    "start": {"stage": ["ready"]},
    "changes": [
        {"name": "save", "when": {"stage": ["ready", "failed"]}, "set": {"stage": ["saving"]}},
        {"name": "saved", "when": {"stage": ["saving"]}, "set": {"stage": ["ready"]}},
        {"name": "save fails", "when": {"stage": ["saving"]}, "set": {"stage": ["failed"]}},
    ],
    "never": [{"name": "stuck", "when": {"stage": ["lost"]}}],
}
MODEL["variables"]["stage"]["values"].append("lost")

BAD_MODEL: dict[str, Any] = {
    "variables": {
        "saving": {"code": None, "values": [False, True]},
        "failed": {"code": None, "values": [False, True]},
    },
    "start": {"saving": [False], "failed": [False]},
    "changes": [
        {"name": "save", "set": {"saving": [True]}},
        {"name": "save fails", "set": {"failed": [True]}},
    ],
    "never": [{"name": "saving and failed", "when": {"saving": [True], "failed": [True]}}],
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Return a project folder with a good plan."""
    (tmp_path / "PLAN.md").write_text(GOOD, encoding="utf-8")
    (tmp_path / ".groundwork/states").mkdir(parents=True)
    write_model(tmp_path, MODEL)
    return tmp_path


def write_model(project: Path, model: dict[str, Any]) -> None:
    """Save the plan's state model."""
    (project / ".groundwork/states/save.json").write_text(json.dumps(model), encoding="utf-8")


def change(project: Path, old: str, new: str) -> None:
    """Replace part of the plan."""
    path = project / "PLAN.md"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def gw(project: Path, *args: str) -> tuple[int, str]:
    """Run a plan command, and return the code and everything it printed."""
    result = run_gw("plan", *args, cwd=project)
    return result.returncode, result.stdout + result.stderr


# Checking ---------------------------------------------------------------------


def test_a_good_plan_passes_but_is_not_approved(project: Path) -> None:
    """Passing the check must never look like the user's approval."""
    code, output = gw(project, "check")
    assert (code, "It is not approved yet" in output) == (0, True), output
    assert not (project / ".groundwork/plan.json").exists()


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("Project types: web", "", "Project types"),
        ("Project types: web", "Project types: spaceship", "Project types"),
        ("## 5. Data", "## 5. Things", 'section called "## Data"'),
        ("## 8. Screens", "## 8. Pictures", 'section called "## Screens"'),
        ("Two adults who share one tablet in the kitchen.", "People.", '"Users" says too little'),
        ("Two adults who share", "TBC: adults who share", "still has a gap: TBC"),
        ("kept in the browser", "kept somewhere to be decided", "to be decided"),
        ("# Plan: Pantry list", "# Plan: <name of the app>", "<name of the app>"),
        ("None\n", "- Which colour is best?\n", "Settle every open question"),
        ("| COD-05 Failures |", "| COD-06 Failures |", "does not answer COD-05"),
        ("Every task works with Tab, Enter and Escape", "Yes", "does not answer DES-05"),
        ("| Accent text | #ffffff | #24100a |\n", "", "Add: accent text"),
        ("| Text | `#1f3d2b` |", "| Text | #a9b8ad |", "text #a9b8ad on background #fbf7ea is 1.9"),
        ("| #e9efe6 |", "| #3a4a40 |", "text #3a4a40 on background #14201a"),
        ("A search for milk shows only milk", "It works", "how you will know it is done"),
        ("The page and its search", "", "must say what it builds"),
        ("| 2. List |", "| 1. Storage |", "same name"),
        ("in `save.json`", "in `other.json`", "no state model called other.json"),
        ("in `save.json`", "in the page", "does not mention the state model save.json"),
    ],
)
def test_a_bad_plan_fails(project: Path, old: str, new: str, problem: str) -> None:
    """Each gap must be named, so that it can be fixed."""
    change(project, old, new)
    code, output = gw(project, "check")
    assert code == 1
    assert problem in output


def test_a_design_that_allows_a_bad_state_fails(project: Path) -> None:
    """The route shows why the design is wrong."""
    write_model(project, BAD_MODEL)
    code, output = gw(project, "check")
    assert code == 1
    assert "allows a bad state, saving and failed" in output
    assert "save, then save fails" in output


def test_a_plan_without_states_must_say_why(project: Path) -> None:
    """A small script may have no states, but that must be a decision."""
    (project / ".groundwork/states/save.json").unlink()
    change(project, "| Saving, in `save.json` |", "| Saving |")
    assert gw(project, "check")[0] == 1
    text = (project / "PLAN.md").read_text(encoding="utf-8")
    text = re.sub(r"(## 7. States\n).*?\n\n", r"\1None, as it runs once.\n\n", text, flags=re.S)
    (project / "PLAN.md").write_text(text, encoding="utf-8")
    assert gw(project, "check")[0] == 0, gw(project, "check")[1]


def test_a_project_without_screens_needs_no_design(project: Path) -> None:
    """Questions about looks would waste a command's plan."""
    text = GOOD.replace("Project types: web", "**Project types:** `cli`")
    text = re.sub(r"## 8. Screens.*?(?=## 9)", "", text, flags=re.DOTALL)
    text = "\n".join(line for line in text.splitlines() if not line.startswith("| DES"))
    (project / "PLAN.md").write_text(text, encoding="utf-8")
    assert gw(project, "check")[0] == 0, gw(project, "check")[1]


@pytest.mark.parametrize(
    "words",
    ["Keep a TODO list for each day", "Show `<b>` as text", "Read more at <https://example.com/a>"],
)
def test_ordinary_words_are_not_gaps(project: Path, words: str) -> None:
    """A plan for a to-do app must be able to say so."""
    change(project, "Two adults who share one tablet in the kitchen.", words)
    assert gw(project, "check")[0] == 0, gw(project, "check")[1]


def test_a_plan_must_be_short_enough_to_read(project: Path) -> None:
    """The first live plan had 2,000 words for a page with three boxes."""
    change(project, "Two adults who", "Two adults who " + "really " * 1_000)
    output = gw(project, "check")[1]
    assert "The most is 1000" in output
    assert "to reach about 900: Users (" in output


def test_table_marks_are_not_words() -> None:
    """The check once counted them, and asked for cuts that were not needed."""
    assert count_words("| Step | Done when |\n|---|---|\n| Save | - It works |") == 6


def test_rule_codes_stay_in_one_section(project: Path) -> None:
    """They mean nothing to the user anywhere else."""
    change(project, "One page, one style file", "One page (COD-03, STY-04), one style file")
    output = gw(project, "check")[1]
    assert "Remove: COD-03, STY-04" in output
    change(project, " (COD-03, STY-04)", ", stock code ABC-12")
    assert gw(project, "check")[0] == 0


def test_the_guide_matches_the_check(project: Path) -> None:
    """A plan made from the guide's own headings must have every section."""
    guide = (PLUGIN / "shared/plan.md").read_text(encoding="utf-8")
    template = guide.split("```markdown\n")[1].split("```")[0]
    (project / "PLAN.md").write_text(template, encoding="utf-8")
    output = gw(project, "check")[1]
    assert "Add a section" not in output
    assert "says too little" not in output


@pytest.mark.parametrize("path", ["../PLAN.md", "app.py"])
def test_a_plan_must_be_a_document_in_the_project(project: Path, path: str) -> None:
    """The command must not read other folders."""
    assert gw(project, "check", path)[0] == 2


def test_no_plan_gives_a_clear_message(tmp_path: Path) -> None:
    """A missing file must not cause a crash."""
    assert gw(tmp_path, "check") == (1, "There is no plan to read at PLAN.md.\n")
    code, output = gw(tmp_path, "status")
    assert (code, "Do not write app code yet" in output) == (1, True)


# Approval ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "reply", ["yes", "Approved", "Yes, start building", "looks OK, go ahead", "I'm happy with it"]
)
def test_a_clear_yes_is_recorded(project: Path, reply: str) -> None:
    """The user's own words are kept."""
    code, output = gw(project, "approve", "--reply", reply)
    assert code == 0, output
    assert reply in output
    assert "What we build: save.js and load.js" in output
    assert "Next, step 1: 1. Storage" in output
    assert gw(project, "status")[0] == 0


@pytest.mark.parametrize(
    "reply", ["", "hmm", "yes, but use Python", "no", "Is it OK?", "do not start", "ok after lunch"]
)
def test_anything_else_is_not_approval(project: Path, reply: str) -> None:
    """A half yes means the plan still has to change."""
    assert gw(project, "approve", "--reply", reply)[0] == 1
    assert gw(project, "status")[0] == 1


def test_a_faulty_plan_cannot_be_approved(project: Path) -> None:
    """The check always runs again, as the plan may have changed since."""
    change(project, "None\n", "- Which colour?\n")
    assert gw(project, "approve", "--reply", "yes")[0] == 1


def test_a_changed_plan_needs_approval_again(project: Path) -> None:
    """The user approved one plan, not whatever it becomes."""
    gw(project, "approve", "--reply", "yes")
    change(project, "for one family", "for the whole street")
    code, output = gw(project, "status")
    assert (code, "changed after it was approved (PLAN.md)" in output) == (1, True)
    gw(project, "approve", "--reply", "yes")
    assert gw(project, "status")[0] == 0


def test_a_changed_state_model_needs_approval_again(project: Path) -> None:
    """The models are part of the design."""
    gw(project, "approve", "--reply", "yes")
    write_model(project, BAD_MODEL)
    assert "save.json" in gw(project, "status")[1]


def test_line_endings_do_not_cancel_approval(project: Path) -> None:
    """Git can change them when it copies a project."""
    gw(project, "approve", "--reply", "yes")
    (project / "PLAN.md").write_bytes(GOOD.replace("\n", "\r\n").encode())
    assert gw(project, "status")[0] == 0


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"plan": 1}', '{"done": {"a": "b"}}'])
def test_a_damaged_record_is_not_approval(project: Path, text: str) -> None:
    """A broken file must never count as a yes."""
    (project / ".groundwork/plan.json").write_text(text, encoding="utf-8")
    code, output = gw(project, "status")
    assert (code, "damaged" in output) == (1, True)
    assert gw(project, "approve", "--reply", "yes")[0] == 0


def test_a_record_cannot_point_outside_the_project(project: Path) -> None:
    """A downloaded project could hold a made-up record."""
    gw(project, "approve", "--reply", "yes")
    path = project / ".groundwork/plan.json"
    path.write_text(path.read_text(encoding="utf-8").replace("PLAN.md", "../PLAN.md"), "utf-8")
    assert "damaged" in gw(project, "status")[1]


# Building ---------------------------------------------------------------------


def test_steps_finish_in_order(project: Path) -> None:
    """Later steps rely on earlier ones."""
    gw(project, "approve", "--reply", "yes")
    code, output = gw(project, "done", "2", "--shown", "4 tests passed")
    assert (code, 'Finish this step first: "1. Storage"' in output) == (1, True)
    assert "Next, step 2" in gw(project, "done", "1", "--shown", "4 tests passed")[1]
    assert "Every step is finished" in gw(project, "done", "2", "--shown", "9 tests passed")[1]
    assert "Steps finished: 2 of 2" in gw(project, "status")[1]


def test_a_step_needs_an_approved_plan_and_a_result(project: Path) -> None:
    """Saying "done" is not a result."""
    assert gw(project, "done", "1", "--shown", "4 tests passed")[0] == 1
    gw(project, "approve", "--reply", "yes")
    assert gw(project, "done", "1", "--shown", "done")[0] == 1
    assert gw(project, "done", "9", "--shown", "4 tests passed")[0] == 1


def test_serious_leads_stop_a_step(project: Path) -> None:
    """A fault is cheapest to fix in the step that made it."""
    gw(project, "approve", "--reply", "yes")
    code = "async function save() {\n  busy = true;\n  await send();\n  busy = false;\n}\n"
    (project / "app.js").write_text(code, encoding="utf-8")
    code_shown, output = gw(project, "done", "1", "--shown", "4 tests passed")
    assert (code_shown, "COD-01 app.js:2" in output) == (1, True)
    assert "Steps finished: 0" in gw(project, "status")[1]
    reason = ("--dismiss", "The page reloads after a failure")
    assert gw(project, "done", "1", "--shown", "4 tests passed", *reason)[0] == 0
    assert reason[1] in (project / ".groundwork/plan.json").read_text(encoding="utf-8")


def test_finished_steps_survive_a_new_approval(project: Path) -> None:
    """A small change of plan must not lose the progress so far."""
    gw(project, "approve", "--reply", "yes")
    gw(project, "done", "1", "--shown", "4 tests passed")
    change(project, "for one family", "for two families")
    assert "Next, step 2" in gw(project, "approve", "--reply", "yes")[1]
