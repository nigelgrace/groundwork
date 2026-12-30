"""Checks the search for flags that a failure can leave switched on."""

import pytest
from groundwork.states.stuck import find_stuck_flags

STUCK_SCRIPTS = {
    "no protection": "async function save() { busy = true; await send(); busy = false; }",
    "a field": "async function save() { this.busy = true; await send(); this.busy = false; }",
    "a button": "b.onclick = async () => { b.disabled = true; await send(); b.disabled = false; };",
    "react": "const go = async () => { setBusy(true); await send(); setBusy(false); };",
    "reset only on success": (
        "async function f() { busy = true; try { await send(); busy = false; } catch { x(); } }"
    ),
    "failure returns first": (
        "async function f() { on = true; try { await a(); } catch (e) { return; } on = false; }"
    ),
    "try with finally elsewhere": (
        "async function f() { on = true; await a(); try { await b(); } finally { on = false; } }"
    ),
    "a then chain": "function f() { busy = true; send().then(() => { busy = false; }); }",
    "a catch that forgets": (
        "function f() { busy = true; send().then(() => { busy = false; }).catch(show); }"
    ),
}

SAFE_SCRIPTS = {
    "finally": "async function f() { busy = true; try { await a(); } finally { busy = false; } }",
    "catch resets": (
        "async function f() { busy = true; try { await a(); busy = false; }"
        " catch { busy = false; } }"
    ),
    "reset after the try": (
        "async function f() { on = true; try { await a(); } catch (e) { show(e); } on = false; }"
    ),
    "outer finally": (
        "async function f() { busy = true; try { try { await a(); } catch (e) { throw e; } }"
        " finally { busy = false; } }"
    ),
    "failure handled in place": (
        "async function f() { busy = true; await a().catch(show); busy = false; }"
    ),
    "no wait": "function f() { busy = true; draw(); busy = false; }",
    "wait in another function": (
        "function f() { busy = true; on(async () => { await a(); }); busy = false; }"
    ),
    "only a pause": "async function f() { shown = true; await sleep(5); shown = false; }",
    "starts off": "async function f() { ready = false; await load(); ready = true; }",
    "a local variable": "async function f() { let ok = true; ok = true; await a(); ok = false; }",
    "then with finally": (
        "function f() { busy = true; send().then(show).finally(() => { busy = false; }); }"
    ),
    "then with both": (
        "function f() { busy = true;"
        " send().then(() => { busy = false; }).catch(() => { busy = false; }); }"
    ),
    "then with two parts": (
        "function f() { on = true; send().then(() => { on = false; }, () => { on = false; }); }"
    ),
    "catch before then": (
        "function f() { busy = true; send().catch(show).then(() => { busy = false; }); }"
    ),
    "a comment": "// busy = true; await send(); busy = false;",
}

STUCK_PYTHON = {
    "a wait": "async def f(self):\n self.busy = True\n await go()\n self.busy = False",
    "a request": "def f(self):\n self.busy = True\n urlopen(x, timeout=5)\n self.busy = False",
    "a shared name": ("async def f():\n global busy\n busy = True\n await go()\n busy = False"),
    "reset only on success": (
        "async def f(self):\n self.busy = True\n try:\n  await go()\n  self.busy = False\n"
        " except OSError:\n  show()"
    ),
}

SAFE_PYTHON = {
    "finally": (
        "async def f(self):\n self.busy = True\n try:\n  await go()\n finally:\n  self.busy = False"
    ),
    "reset after the try": (
        "async def f(self):\n self.busy = True\n try:\n  await go()\n except OSError:\n  show()\n"
        " self.busy = False"
    ),
    "both paths reset": (
        "async def f(self):\n self.busy = True\n try:\n  await go()\n  self.busy = False\n"
        " except OSError:\n  self.busy = False"
    ),
    "nothing likely to fail": "def f(self):\n self.busy = True\n draw()\n self.busy = False",
    "a local variable": "async def f():\n busy = True\n await go()\n busy = False",
    "wait in another function": (
        "def f(self):\n self.busy = True\n async def g():\n  await go()\n self.busy = False"
    ),
    "only a pause": (
        "async def f(self):\n self.on = True\n await asyncio.sleep(1)\n self.on = False"
    ),
}


@pytest.mark.parametrize("code", STUCK_SCRIPTS.values(), ids=STUCK_SCRIPTS)
def test_stuck_script_flags_are_found(code: str) -> None:
    """If the wait fails, the flag stays on."""
    assert len(list(find_stuck_flags("a.js", code))) == 1


@pytest.mark.parametrize("code", SAFE_SCRIPTS.values(), ids=SAFE_SCRIPTS)
def test_safe_script_flags_are_left_alone(code: str) -> None:
    """A High lead must be answered, so a false one wastes time."""
    assert list(find_stuck_flags("a.js", code)) == []


@pytest.mark.parametrize("code", STUCK_PYTHON.values(), ids=STUCK_PYTHON)
def test_stuck_python_flags_are_found(code: str) -> None:
    """If the wait fails, the flag stays on."""
    assert len(list(find_stuck_flags("a.py", code))) == 1


@pytest.mark.parametrize("code", SAFE_PYTHON.values(), ids=SAFE_PYTHON)
def test_safe_python_flags_are_left_alone(code: str) -> None:
    """A High lead must be answered, so a false one wastes time."""
    assert list(find_stuck_flags("a.py", code)) == []


def test_the_lead_names_the_flag_and_both_lines() -> None:
    """The model needs to see the route without searching for it."""
    page = "<script>\nasync () => {\n  busy = true;\n  await a();\n  busy = false;\n}\n</script>"
    [lead] = find_stuck_flags("a.html", page)
    assert (lead.rule, lead.line) == ("COD-01", 3)
    assert lead.note == "if the wait on line 4 fails, busy stays true"


@pytest.mark.parametrize(
    "text", ["try {", "busy = true", "}", "x.then(", "async () => {", "= true"]
)
def test_broken_code_does_not_stop_the_scan(text: str) -> None:
    """Half-written files are common."""
    assert list(find_stuck_flags("a.js", text)) == []
    assert list(find_stuck_flags("a.py", text)) == []
