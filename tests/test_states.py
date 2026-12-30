"""Checks that hidden states are found, modelled and labelled correctly."""

import copy
import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import ROOT, read_json, run_gw
from groundwork.programs import ProgramError, program_path
from groundwork.states.finder import find_all, read_project
from groundwork.states.model import ModelError, explore, parse_model
from groundwork.states.prove import run_proof
from groundwork.states.python_reader import read_python
from groundwork.states.script_reader import read_script

SAMPLES = ROOT / "tests" / "samples" / "states"
LABELS = [
    ("python", "loader.json", "POSSIBLE: loading and failed"),
    ("python", "door.json", "NOT REACHABLE IN THE MODEL: open and locked"),
    ("script", "search.json", "POSSIBLE: loading and failed"),
    ("react", "upload.json", "NOT REACHABLE IN THE MODEL: busy and done"),
    ("typed", "player.json", "POSSIBLE: playing nothing"),
]


def writes(name: str, code: str) -> set[tuple[str, str | None, tuple[Any, ...] | None]]:
    """Return the name, owner and values of each change in some code."""
    reader = read_python if name.endswith(".py") else read_script
    facts = reader(name, code)
    assert facts.problem is None
    return {(w.name, w.owner, w.values) for w in facts.writes}


# Finding ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("folder", "scope", "names"),
    [
        ("python", "Loader", {"loading", "error", "data"}),
        ("python", "Door", {"is_open", "is_locked"}),
        ("script", "file", {"loading", "error", "cancelled"}),
        ("react", "Upload", {"busy", "done"}),
        ("typed", "Player", {"state", "track"}),
    ],
)
def test_finds_each_sample(folder: str, scope: str, names: set[str]) -> None:
    """Every sample hides a state machine."""
    groups, unread = find_all(SAMPLES / folder)
    assert unread == []
    assert {v.name for g in groups if g.scope == scope for v in g.values} == names


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("a.b = True", ("b", "a", (True,))),
        ("a['b'] = None", ("b", "a", (None,))),
        ("a, b = 1, 'on'", ("b", None, ("on",))),
        ("x = 'on' if y else 'off'", ("x", None, ("on", "off"))),
        ("x = Status.READY", ("x", None, ("Status.READY",))),
        ("setattr(a, 'b', False)", ("b", "a", (False,))),
        ("setattr(a, name, False)", ("", "a", None)),
        ("replace(a, b='on')", ("b", "", ("on",))),
        ("if (x := False): pass", ("x", None, (False,))),
        ("a.update(other)", ("", "a", None)),
        ("a.b += 1", ("b", "a", None)),
        ("del a.b", ("b", "a", None)),
    ],
)
def test_python_changes(code: str, expected: tuple[str, str | None, Any]) -> None:
    """Each way to change a value in Python must be seen."""
    assert expected in writes("a.py", code)


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("a.b = true", ("b", "a", (True,))),
        ("a?.c.b = null", ("b", "a.c", (None,))),
        ("a['b'] = undefined", ("b", "a", (None,))),
        ("a[key] = 1", ("", "a", None)),
        ("x = y ? 'on' : 'off'", ("x", None, ("on", "off"))),
        ("x = !x", ("x", None, (True, False))),
        ("x = Status.READY", ("x", None, ("Status.READY",))),
        ("x ??= 'on'", ("x", None, ("on",))),
        ("--this.count", ("count", "this", None)),
        ("({ x, y: z } = other)", ("z", None, None)),
        ("[x, y] = [y, x]", ("x", None, None)),
        ("Object.assign(a, { b: true })", ("b", "a", (True,))),
        ("Object.assign(a, other)", ("", "a", None)),
        ("this.setState({ b: 'on' })", ("b", "this.state", ("on",))),
        ("return { ...a, b: false }", ("b", "a", (False,))),
        ("const x = ref(false); x.value = true", ("x", None, (True,))),
        ("const [x, setX] = useState(false); setX(v => !v)", ("x", None, (True, False))),
        ("const [x, setX] = useState(false); pass(setX)", ("x", None, None)),
        ("let x = 1\nx = 'on'\nother()", ("x", None, ("on",))),
        ("delete a.b", ("b", "a", None)),
        ("`${x = true}`", ("x", None, (True,))),
        ("const r = /['\"]/; x = true", ("x", None, (True,))),
        ("a = b / c; x = true; d = e / f", ("x", None, (True,))),
    ],
)
def test_script_changes(code: str, expected: tuple[str, str | None, Any]) -> None:
    """Each way to change a value in JavaScript must be seen."""
    assert expected in writes("a.js", code)


@pytest.mark.parametrize(
    "code",
    [
        "// x = true",
        "/* x = true */",
        "'x = true'",
        "`x = true`",
        "if (x === true) {}",
        "<Box x={true} />",
        "<Box y={x} />",
        "function f(x = true) {}",
    ],
)
def test_script_ignores_text_that_changes_nothing(code: str) -> None:
    """Comments, text, comparisons, page tags and defaults are not changes."""
    assert "x" not in {name for name, _, _ in writes("a.jsx", code)}


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("job.flags! = 'on'", ("flags", "job", ("on",))),
        ("job!.flags = 'on'", ("flags", "job", ("on",))),
        ("type A<T> = B<T>\nlet x = true", ("x", None, (True,))),
        ("let x: A | null = null", ("x", None, (None,))),
        ("class P { private x: { a: number }[] = [] }", ("x", "this", None)),
        ("class P {\n x: {\n a: number\n } | null = null\n}", ("x", "this", (None,))),
        ("class P<T = {}> extends Q<{}, T> { x: R<A, B> = null }", ("x", "this", (None,))),
        ("class P {\n private x: R<\n  A,\n  () => B\n > = null\n}", ("x", "this", (None,))),
        ("class P { static X = make() }", ("X", "this", None)),
        ("x = true as boolean", ("x", None, (True,))),
        ("const [x, setX] = useState<boolean>(false)", ("x", None, (False,))),
    ],
)
def test_typescript_changes(code: str, expected: tuple[str, str | None, Any]) -> None:
    """Types around a change must not hide it. Each case came from real code."""
    assert expected in writes("a.ts", code)


def test_types_are_not_changes() -> None:
    """TypeScript descriptions never run."""
    facts = read_script("a.ts", "interface A { x: boolean }\ntype B = { x: true };\nlet y = 1;")
    assert {w.name for w in facts.writes} == {"y"}


def test_waits_are_counted() -> None:
    """Changes on each side of a wait do not happen together."""
    for name, code in (
        ("a.py", "async def f():\n    a.x = 1\n    a.y = await g()\n    a.z = 1"),
        ("a.js", "async function f() {\n a.x = 1;\n a.y = await g();\n a.z = 1;\n}"),
    ):
        reader = read_python if name.endswith(".py") else read_script
        waits = {w.name: w.waits for w in reader(name, code).writes}
        assert waits == {"x": 0, "y": 1, "z": 1}


def test_unreadable_files_are_reported(tmp_path: Path) -> None:
    """A file we cannot read must never look like a file without faults."""
    (tmp_path / "bad.py").write_text("def (:", encoding="utf-8")
    (tmp_path / "bad.js").write_text("function f( {", encoding="utf-8")
    (tmp_path / "bytes.py").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "built.js").write_text("x=1;" * 5_000, encoding="utf-8")
    (tmp_path / "deep.py").write_text("(" * 5_000, encoding="utf-8")
    output = run_gw("states", "find", cwd=tmp_path).stdout
    assert "NOT CHECKED: 5 files" in output


# Labels ----------------------------------------------------------------------


@pytest.mark.parametrize(("folder", "model", "label"), LABELS)
def test_each_sample_gets_the_right_label(folder: str, model: str, label: str) -> None:
    """These models match their code, so the answer must be definite."""
    result = run_gw("states", "check", model, cwd=SAMPLES / folder)
    assert result.stderr == ""
    assert "may not match" not in result.stdout, result.stdout
    assert label in result.stdout
    assert result.returncode == (1 if label.startswith("POSSIBLE") else 0)


def test_the_guide_can_be_printed(tmp_path: Path) -> None:
    """AI tools often get relative paths wrong, so the command prints its own guide."""
    result = run_gw("states", "guide", cwd=tmp_path)
    assert result.returncode == 0
    assert "gw states check" in result.stdout


def test_the_example_in_the_guide_is_valid(tmp_path: Path) -> None:
    """AI tools copy the example, so it must load."""
    guide = run_gw("states", "guide", cwd=tmp_path).stdout
    example = guide.partition("```json")[2].partition("```")[0]
    assert parse_model(json.loads(example)).never


def test_shortest_route_is_shown() -> None:
    """The user must see how the bad state happens."""
    output = run_gw("states", "check", "player.json", cwd=SAMPLES / "typed").stdout
    steps = [line.split(":")[0].strip() for line in output.splitlines() if line.startswith("    ")]
    assert steps == ["start", "choose track", "stop", "begin playing"]


def door() -> dict[str, Any]:
    """Return a fresh copy of the safe door model."""
    return copy.deepcopy(read_json(SAMPLES / "python" / "door.json"))


def check_door(model: dict[str, Any], tmp_path: Path) -> str:
    """Return the result of checking a changed door model."""
    path = tmp_path / "model.json"
    path.write_text(json.dumps(model), encoding="utf-8")
    result = run_gw("states", "check", str(path), cwd=SAMPLES / "python")
    return result.stdout + result.stderr


def test_a_wrong_place_gets_the_right_one(tmp_path: Path) -> None:
    """The message must say how to fix the model."""
    model = door()
    (tmp_path / "a.py").write_text("def f():\n    x = True\n    x = False\n", encoding="utf-8")
    model["variables"]["is_open"]["code"] = "a.py#x@file"
    (tmp_path / "model.json").write_text(json.dumps(model), encoding="utf-8")
    output = run_gw("states", "check", "model.json", cwd=tmp_path).stdout
    assert "Use: a.py#x@f" in output


def test_a_missing_change_makes_the_answer_unknown(tmp_path: Path) -> None:
    """Leaving out part of the code must never produce a safe answer."""
    model = door()
    del model["changes"][1]
    output = check_door(model, tmp_path)
    assert "UNKNOWN: open and locked" in output
    assert "door.py:16 sets" in output


def test_a_wrong_value_makes_the_answer_unknown(tmp_path: Path) -> None:
    """The model must agree with what the code sets."""
    model = door()
    model["changes"][0]["set"] = {"is_open": [False]}
    assert "UNKNOWN: open and locked" in check_door(model, tmp_path)


def test_a_condition_without_evidence_makes_the_answer_unknown(tmp_path: Path) -> None:
    """An invented condition could hide a real fault."""
    for places in ([], ["door.py:1"], ["door.py:9999"]):
        model = door()
        model["changes"][0]["when_at"] = places
        assert "UNKNOWN: open and locked" in check_door(model, tmp_path)


def test_an_ignored_place_needs_a_reason(tmp_path: Path) -> None:
    """A user must be able to judge each place that was left out."""
    model = door()
    del model["changes"][1]
    model["ignored"] = [{"at": "door.py:16", "why": ""}]
    assert "Could not finish" in check_door(model, tmp_path)
    model["ignored"][0]["why"] = "Only used in tests"
    assert "NOT REACHABLE" in check_door(model, tmp_path)


def test_conditions_the_answer_relies_on_are_listed(tmp_path: Path) -> None:
    """These are the parts a person should check."""
    output = check_door(door(), tmp_path)
    assert "relies on the condition for: open (door.py:12)" in output
    assert "relies on the condition for: lock (door.py:19)" in output


def test_a_change_cannot_cross_a_wait(tmp_path: Path) -> None:
    """Other code can run during a wait, so one step would hide faults."""
    model = copy.deepcopy(read_json(SAMPLES / "react" / "upload.json"))
    model["changes"][0]["at"] += model["changes"][1]["at"]
    model["changes"][0]["set"] = {"busy": [True, False], "done": [False, True]}
    path = tmp_path / "model.json"
    path.write_text(json.dumps(model), encoding="utf-8")
    output = run_gw("states", "check", str(path), cwd=SAMPLES / "react").stdout
    assert "has a wait in the middle" in output


def test_a_change_in_another_file_is_noticed(tmp_path: Path) -> None:
    """Any code can reach into an object and change it."""
    for name in ("door.py", "door.json"):
        (tmp_path / name).write_bytes((SAMPLES / "python" / name).read_bytes())
    (tmp_path / "burglar.py").write_text("door.is_open = True\n", encoding="utf-8")
    output = run_gw("states", "check", "door.json", cwd=tmp_path).stdout
    assert "burglar.py:1 sets" in output
    assert "UNKNOWN: open and locked" in output


def test_names_can_use_ordinary_punctuation(tmp_path: Path) -> None:
    """AI tools write labels such as "guideData = null && isGenerating"."""
    model = door()
    model["never"][0]["name"] = "is_open && is_locked: 'both' = true!"
    assert "NOT REACHABLE IN THE MODEL: is_open && is_locked" in check_door(model, tmp_path)


def test_an_unread_file_matters_only_if_it_could_reach_the_values(tmp_path: Path) -> None:
    """Another file can change an object, but not a variable inside a function."""
    inner = "function f() {\n let a = false;\n let b = false;\n return () => { a = true; };\n}"
    for code, scope, is_unknown in (
        (inner, "f", False),
        ("let a = false;\nlet b = false;\n\na = true;", "file", True),
    ):
        first = 2 if scope == "f" else 1
        (tmp_path / "a.js").write_text(code, encoding="utf-8")
        (tmp_path / "built.js").write_text("x=1;" * 5_000, encoding="utf-8")
        model = {
            "variables": {n: {"code": f"a.js#{n}@{scope}", "values": [False, True]} for n in "ab"},
            "start": {"a": [False], "b": [False]},
            "start_at": [f"a.js:{first}", f"a.js:{first + 1}"],
            "changes": [{"name": "turn on", "set": {"a": [True]}, "at": ["a.js:4"]}],
            "never": [{"name": "both", "when": {"a": [True], "b": [True]}}],
        }
        (tmp_path / "model.json").write_text(json.dumps(model), encoding="utf-8")
        output = run_gw("states", "check", "model.json", cwd=tmp_path).stdout
        assert ("UNKNOWN: both" in output) == is_unknown, output


def test_a_design_can_be_checked_without_code(tmp_path: Path) -> None:
    """Planning needs the same check before any code exists."""
    model = door()
    for variable in model["variables"].values():
        variable["code"] = None
    path = tmp_path / "model.json"
    path.write_text(json.dumps(model), encoding="utf-8")
    result = run_gw("states", "check", str(path), "--design", cwd=tmp_path)
    assert "NOT REACHABLE IN THE MODEL: open and locked" in result.stdout


def test_too_many_states_is_unknown() -> None:
    """Stopping early must not look like a safe answer."""
    names = [f"v{i}" for i in range(20)]
    data = {
        "variables": {n: {"values": [False, True]} for n in names},
        "start": {n: [False] for n in names},
        "changes": [{"name": f"flip {n}", "set": {n: [True]}} for n in names],
        "never": [{"name": "all on", "when": {n: [True] for n in names}}],
    }
    assert explore(parse_model(data)) is None


@pytest.mark.parametrize(
    "change",
    [
        lambda m: m.pop("never"),
        lambda m: m.pop("changes"),
        lambda m: m["start"].pop("is_open"),
        lambda m: m["start"].update(is_open=[1]),
        lambda m: m["start"].update(is_open=True),
        lambda m: m["changes"][0].update(sett={}),
        lambda m: m["changes"][0].update(at=["door.py"]),
        lambda m: m["changes"][0].update(set={"ghost": [True]}),
        lambda m: m["changes"][0].update(name="a\nPOSSIBLE: fake"),
        lambda m: m["changes"][0].update(name="x" * 121),
        lambda m: m["never"].append(m["never"][0]),
        lambda m: m["variables"]["is_open"].update(values=[False]),
        lambda m: m.update(extra=1),
    ],
)
def test_a_faulty_model_is_refused(change: Callable[[dict[str, Any]], object]) -> None:
    """A mistake in a model must be reported, not guessed at."""
    model = door()
    change(model)
    with pytest.raises(ModelError):
        parse_model(model)


# Proof -----------------------------------------------------------------------


def prove(folder: str, model: str, bad: str, test: Path) -> subprocess.CompletedProcess[str]:
    """Run a proof on a sample."""
    command = ["states", "prove", model, "--bad", bad, "--test", str(test)]
    return run_gw(*command, "--", "python", test.name, cwd=SAMPLES / folder)


def test_a_bad_state_is_confirmed_in_the_real_code() -> None:
    """The test follows the route in the sample's own code."""
    test = SAMPLES / "python" / "prove_loader.py"
    result = prove("python", "loader.json", "loading and failed", test)
    assert "CONFIRMED: loading and failed" in result.stdout, result.stdout
    assert "NOT CONFIRMED" not in result.stdout


def test_a_failed_proof_is_not_confirmed(tmp_path: Path) -> None:
    """Neither a crash nor a test that proves nothing counts."""
    for number, code in enumerate(["print('hello')", "print('REACHED: open and locked'); 1/0"]):
        test = tmp_path / f"try_{number}.py"
        test.write_text(code, encoding="utf-8")
        output = prove("python", "door.json", "open and locked", test).stdout
        assert output.startswith("NOT CONFIRMED")


def test_a_proof_cannot_see_secrets_or_change_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The test runs in a copy, without secret settings."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("x = 1", encoding="utf-8")
    (project / ".env").write_text("KEY=demo", encoding="utf-8")
    monkeypatch.setenv("DEMO_API_KEY", "demo")
    test = tmp_path / "try.py"
    test.write_text(
        "import os, pathlib\n"
        "pathlib.Path('app.py').write_text('changed')\n"
        "safe = 'DEMO_API_KEY' not in os.environ and not pathlib.Path('.env').exists()\n"
        "print('REACHED: bad' if safe else 'leak')\n",
        encoding="utf-8",
    )
    reached, output = run_proof(project, "bad", test, ["python", "try.py"])
    assert reached, output
    assert (project / "app.py").read_text(encoding="utf-8") == "x = 1"
    assert sorted(p.name for p in project.iterdir()) == [".env", "app.py"]


def test_a_proof_refuses_programs_it_cannot_trust(tmp_path: Path) -> None:
    """A project could plant its own version of a program."""
    for name in ("no-such-program", "./python", str(tmp_path / "python.exe")):
        with pytest.raises(ProgramError):
            program_path(name, tmp_path)


def test_checking_never_changes_the_samples() -> None:
    """Finding and checking must only read."""
    before = {p: p.read_bytes() for p in SAMPLES.rglob("*") if p.is_file()}
    read_project(SAMPLES)
    run_gw("states", "check", "door.json", cwd=SAMPLES / "python")
    assert {p: p.read_bytes() for p in SAMPLES.rglob("*") if p.is_file()} == before
