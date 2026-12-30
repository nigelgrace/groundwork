"""Check that a model covers every place the code changes its values."""

from pathlib import Path

from groundwork.files import read_text
from groundwork.states.facts import FileFacts, Write
from groundwork.states.model import Change, Model, Variable, same


def split_code(code: str) -> tuple[str, str, str | None]:
    """Split "file#name@scope" into its parts. The scope is optional."""
    path, _, rest = code.partition("#")
    name, _, scope = rest.partition("@")
    return path, name, scope or None


def writes_to(variable: Variable, files: list[FileFacts]) -> list[tuple[str, Write]]:
    """Return every change that could affect a variable, as (file, change).

    A name can belong to several objects, and we cannot always tell which. So we
    include every match. The model must then cover or ignore each one.
    """
    path, name, scope = split_code(variable.code or "")
    home = next((f for f in files if f.path == path), None)
    if home is None:
        return []
    named = [w for w in home.writes if w.name == name]
    owners = {w.owner for w in named if w.owner} - {"self", "this"}
    found = []
    for facts in files:
        if facts.family != home.family:
            continue
        for write in facts.writes:
            is_match = False
            if write.kind == "dynamic":
                holds_it = write.owner in owners or (write.owner in {"self", "this"})
                is_match = facts is home and (write.name == name or (not write.name and holds_it))
            elif write.name == name and facts is home:
                # Another function's own variable with the same name is separate.
                other = write.owner is None and scope is not None and write.scope != scope
                is_match = not other
            elif write.name == name:
                is_match = write.kind != "field" and write.owner is not None
            if is_match:
                found.append((facts.path, write))
    return found


def suggest(variable: Variable, files: list[FileFacts]) -> str:
    """Return the exact code names that the model may have meant."""
    path, name, _ = split_code(variable.code or "")
    writes = [w for f in files if f.path == path for w in f.writes if w.name == name and w.scope]
    names = list(dict.fromkeys(f"{path}#{name}@{w.scope}" for w in writes))
    return f" Use: {' or '.join(names[:3])}" if names else " Check the name with gw states find."


def is_ignored(model: Model, path: str, line: int) -> bool:
    """Return True if the model gives a reason to ignore this line or file."""
    return f"{path}:{line}" in model.ignored or path in model.ignored


def value_is_missing(write: Write, variable: Variable, allowed: tuple[object, ...]) -> bool:
    """Return True if the code sets a value that the model's change leaves out.

    Only known states count. Other text, such as an error message, is data.
    """
    for value in write.values or ():
        in_model = any(same(value, v) for v in variable.values)
        is_state = in_model or value is None or isinstance(value, bool)
        if is_state and not any(same(value, v) for v in allowed):
            return True
    return False


def check_writes(model: Model, files: list[FileFacts]) -> list[str]:
    """Return a problem for each change in the code that the model leaves out."""
    problems = []
    for variable in model.variables.values():
        if variable.code is None:
            continue
        found = writes_to(variable, files)
        if not found:
            problems.append(
                f'Nothing in the code sets "{variable.code}".{suggest(variable, files)}'
            )
        for path, write in found:
            place = f"{path}:{write.line}"
            if is_ignored(model, path, write.line):
                continue
            covering = [c for c in model.changes if place in c.at and variable.name in c.set]
            allowed = tuple(v for change in covering for v in change.set[variable.name])
            if place in model.start_at:
                allowed += model.start[variable.name]
            if write.kind == "dynamic":
                problems.append(f'{place} may change "{variable.name}" in a way we cannot read.')
            elif not covering and place not in model.start_at:
                problems.append(f'{place} sets "{variable.name}", but no change includes it.')
            elif value_is_missing(write, variable, allowed):
                shown = ", ".join(str(v).lower() for v in write.values or ())
                problems.append(f'{place} sets "{variable.name}" to {shown}, unlike the model.')
    return problems


def check_waits(change: Change, model: Model, files: list[FileFacts]) -> list[str]:
    """Return a problem if a change includes a wait, when other code can run."""
    seen: dict[str, int] = {}
    for facts in files:
        for write in facts.writes:
            if f"{facts.path}:{write.line}" not in change.at:
                continue
            used = [v for v in change.set if model.variables[v].code]
            names = {split_code(model.variables[v].code or "")[1] for v in used}
            if write.name not in names:
                continue
            key = f"{facts.path}#{write.part}"
            if seen.setdefault(key, write.waits) != write.waits:
                return [f'"{change.name}" has a wait in the middle. Split it into two changes.']
    return []


def check_conditions(change: Change, model: Model, lines: dict[str, list[str]]) -> list[str]:
    """Return a problem for each condition that the code does not show."""
    problems = []
    quoted = []
    for place in change.when_at:
        path, _, number = place.rpartition(":")
        text = lines.get(path, [])
        if int(number) > len(text) or int(number) < 1:
            problems.append(f'"{change.name}" points to {place}, which does not exist.')
        else:
            quoted.append(text[int(number) - 1])
    for name in change.when:
        code = model.variables[name].code
        if code and not any(split_code(code)[1] in line for line in quoted):
            problems.append(
                f'"{change.name}" depends on "{name}", but no "when_at" line checks it.'
            )
    return problems


def cross_check(model: Model, project: Path, files: list[FileFacts]) -> list[str]:
    """Return every reason the model may not match the code. Empty means it matches."""
    problems = check_writes(model, files)
    known = {facts.path for facts in files}
    lines = {}
    for path in known:
        if any(place.rpartition(":")[0] == path for c in model.changes for place in c.when_at):
            lines[path] = (read_text(project / path) or "").splitlines()
    for change in model.changes:
        problems += check_waits(change, model, files)
        problems += check_conditions(change, model, lines)
    # A file we could not read might hold changes that we missed. A variable inside a
    # function is safe, because no other file can reach it.
    homes = set()
    for variable in model.variables.values():
        path, _, _ = split_code(variable.code or "")
        found = [w for where, w in writes_to(variable, files) if where == path]
        if any(w.owner is not None or w.scope == "file" for w in found):
            homes.add(path)
    families = {facts.family for facts in files if facts.path in homes}
    for facts in files:
        if facts.problem and facts.family in families and facts.path not in model.ignored:
            problems.append(
                f"{facts.path} was not read, because {facts.problem}. Look at it. "
                "If it cannot change these values, ignore it and say why."
            )
    # Keep the order, but say each thing once.
    return list(dict.fromkeys(problems))
