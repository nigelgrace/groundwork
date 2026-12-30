"""Load a model of some states, then try every path through it.

A model is a small JSON file, usually written by the AI tool. It holds data only.
Nothing in it is ever run as code.
"""

import itertools
import json
import re
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from groundwork.files import MOST_BYTES
from groundwork.states.facts import Value

# Enough for any model a person could check. Past this we answer "unknown".
MOST_STATES = 200_000

LOCATION = re.compile(r"[^:\n]+:\d+")
LONGEST_NAME = 120
FIELDS = {"variables", "start", "start_at", "changes", "never", "ignored"}
CHANGE_FIELDS = {"name", "when", "when_at", "set", "at"}

# The values that each named variable may have.
Choice = dict[str, tuple[Value, ...]]
State = tuple[Value, ...]


class ModelError(ValueError):
    """The model file is wrong. The message says what to fix."""


@dataclass(frozen=True)
class Variable:
    """One value in the model, and where it is in the code."""

    name: str
    values: tuple[Value, ...]
    # "file#name@scope", or None for something outside the code, such as a waiting reply.
    code: str | None


@dataclass(frozen=True)
class Change:
    """One step between states."""

    name: str
    when: Choice
    when_at: tuple[str, ...]
    set: Choice
    at: tuple[str, ...]


@dataclass(frozen=True)
class BadState:
    """Something that must never happen."""

    name: str
    when: Choice


@dataclass(frozen=True)
class Model:
    """The whole model."""

    variables: dict[str, Variable]
    start: Choice
    start_at: tuple[str, ...]
    changes: tuple[Change, ...]
    never: tuple[BadState, ...]
    # Places that do not matter, with the reason why.
    ignored: dict[str, str]


@dataclass(frozen=True)
class Step:
    """One step on the way to a bad state."""

    change: str
    state: dict[str, Value]


def need(condition: bool, message: str) -> None:
    """Stop with a clear message if something in the model is wrong."""
    if not condition:
        raise ModelError(message)


def read_locations(raw: object, where: str) -> tuple[str, ...]:
    """Return a list of "file:line" places."""
    need(isinstance(raw, list), f'{where} must be a list of places, such as "src/app.js:12"')
    places = tuple(str(p).replace("\\", "/") for p in raw) if isinstance(raw, list) else ()
    need(all(LOCATION.fullmatch(p) for p in places), f'{where} has a place without "file:line"')
    return places


def read_choice(raw: object, variables: dict[str, Variable], where: str) -> Choice:
    """Return the values each variable may have, checking every one is allowed."""
    if not isinstance(raw, dict):
        raise ModelError(f"{where} must name variables and list their values")
    choice: Choice = {}
    for name, values in raw.items():
        need(name in variables, f'{where} uses "{name}", which is not in "variables"')
        need(isinstance(values, list) and bool(values), f'{where}: "{name}" needs a list of values')
        for value in values:
            need(
                any(same(value, allowed) for allowed in variables[name].values),
                f'{where}: "{name}" cannot be {json.dumps(value)}',
            )
        choice[name] = tuple(values)
    return choice


def same(first: object, second: object) -> bool:
    """Compare two values. Python treats 1 and True as equal, but a model must not."""
    return type(first) is type(second) and first == second


def read_name(raw: object, where: str) -> str:
    """Return a short name on one line, so that it cannot imitate other output."""
    if not isinstance(raw, str) or not raw.isprintable() or not 0 < len(raw) <= LONGEST_NAME:
        raise ModelError(f"{where} needs a name of 1 to {LONGEST_NAME} characters, on one line")
    return raw


def read_items(data: dict[str, Any], field: str) -> list[dict[str, Any]]:
    """Return a list of objects from the model."""
    items = data.get(field, [])
    is_list = isinstance(items, list) and all(isinstance(item, dict) for item in items)
    need(is_list, f'"{field}" must be a list of objects')
    return list(items)


def read_variables(raw: object) -> dict[str, Variable]:
    """Return the variables in the model."""
    if not isinstance(raw, dict) or not raw:
        raise ModelError('"variables" must list at least one variable')
    variables = {}
    for name, fields in raw.items():
        read_name(name, "Each variable")
        need(isinstance(fields, dict), f'"{name}" must have "values" and "code"')
        values = fields.get("values")
        simple = isinstance(values, list) and all(
            value is None or isinstance(value, bool | str) for value in values
        )
        need(simple and len(values) > 1, f'"{name}" needs two or more text, true, false or null')
        code = fields.get("code")
        is_place = code is None or (isinstance(code, str) and "#" in code)
        need(is_place, f'"{name}" needs "code" as "file#name", or null')
        variables[name] = Variable(name, tuple(values), code.replace("\\", "/") if code else None)
    return variables


def parse_model(data: object) -> Model:
    """Return a checked model. Raise ModelError if anything is wrong."""
    if not isinstance(data, dict):
        raise ModelError("The model must be one JSON object")
    unknown = sorted(set(data) - FIELDS)
    need(not unknown, f"The model has unknown parts: {', '.join(unknown)}")
    variables = read_variables(data.get("variables"))
    start = read_choice(data.get("start"), variables, '"start"')
    missing = sorted(set(variables) - set(start))
    need(not missing, f'"start" must also give: {", ".join(missing)}')

    changes = []
    for item in read_items(data, "changes"):
        name = read_name(item.get("name"), "Each change")
        extra = sorted(set(item) - CHANGE_FIELDS)
        need(not extra, f'The change "{name}" has unknown parts: {", ".join(extra)}')
        changes.append(
            Change(
                name=name,
                when=read_choice(item.get("when", {}), variables, f'"{name}" when'),
                when_at=read_locations(item.get("when_at", []), f'"{name}" when_at'),
                set=read_choice(item.get("set", {}), variables, f'"{name}" set'),
                at=read_locations(item.get("at", []), f'"{name}" at'),
            )
        )
    never = []
    for item in read_items(data, "never"):
        name = read_name(item.get("name"), "Each bad state")
        when = read_choice(item.get("when"), variables, f'"{name}" when')
        need(bool(when), f'The bad state "{name}" must say what is wrong, using "when"')
        never.append(BadState(name, when))
    need(bool(changes), '"changes" must list at least one change')
    need(bool(never), '"never" must list at least one bad state')
    names = [bad.name for bad in never]
    need(len(names) == len(set(names)), "Two bad states have the same name")

    ignored = {}
    for item in read_items(data, "ignored"):
        reason = item.get("why")
        has_reason = isinstance(reason, str) and len(reason.split()) > 1
        need(has_reason, 'Each "ignored" place needs "why", in a few words')
        place = item.get("at")
        need(isinstance(place, str) and bool(place), 'Each "ignored" item needs "at"')
        ignored[str(place).replace("\\", "/")] = str(reason)
    return Model(
        variables=variables,
        start=start,
        start_at=read_locations(data.get("start_at", []), '"start_at"'),
        changes=tuple(changes),
        never=tuple(never),
        ignored=ignored,
    )


def load_model(path: Path) -> Model:
    """Return the model in a file."""
    try:
        need(path.stat().st_size <= MOST_BYTES, "The model file is too large")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        raise ModelError("The model file could not be opened") from None
    except (ValueError, RecursionError) as error:
        if isinstance(error, ModelError):
            raise
        raise ModelError("The model file is not valid JSON") from None
    return parse_model(data)


def fits(state: State, when: Choice, order: dict[str, int]) -> bool:
    """Return True if a state matches a set of allowed values."""
    return all(
        any(same(state[order[name]], value) for value in values) for name, values in when.items()
    )


def outcomes(state: State, change: Choice, order: dict[str, int]) -> Iterator[State]:
    """Yield every state that a change can lead to."""
    names = list(change)
    for picks in itertools.product(*change.values()):
        after = list(state)
        for name, value in zip(names, picks, strict=True):
            after[order[name]] = value
        yield tuple(after)


def explore(model: Model, free: frozenset[str] = frozenset()) -> dict[str, list[Step]] | None:
    """Return the shortest route to each bad state that can happen.

    The search tries every path, nearest states first. Changes named in "free"
    ignore their conditions. Returns None if there are too many states to try.
    """
    order = {name: i for i, name in enumerate(model.variables)}
    blank: State = (None,) * len(order)
    # True and 1 cannot mix, because models hold no numbers. So plain sets are safe.
    came_from: dict[State, tuple[State | None, str]] = {}
    queue: deque[State] = deque()
    routes: dict[str, list[Step]] = {}
    for first in outcomes(blank, model.start, order):
        if first not in came_from:
            came_from[first] = (None, "start")
            queue.append(first)
    while queue:
        state = queue.popleft()
        for bad in model.never:
            if bad.name not in routes and fits(state, bad.when, order):
                routes[bad.name] = trace(state, came_from, list(order))
        if len(routes) == len(model.never):
            break
        for change in model.changes:
            if change.name not in free and not fits(state, change.when, order):
                continue
            for after in outcomes(state, change.set, order):
                if after not in came_from:
                    came_from[after] = (state, change.name)
                    queue.append(after)
        if len(came_from) > MOST_STATES:
            return None
    return routes


def trace(
    state: State, came_from: dict[State, tuple[State | None, str]], names: list[str]
) -> list[Step]:
    """Return the steps that led to a state, from the start."""
    steps = []
    here: State | None = state
    while here is not None:
        before, change = came_from[here]
        steps.append(Step(change, dict(zip(names, here, strict=True))))
        here = before
    return steps[::-1]


def conditions_relied_on(model: Model, bad: str) -> list[Change]:
    """Return the changes whose condition is all that stops a bad state.

    If one of these conditions is wrong in the model, so is the answer. They are
    the ones worth checking by eye.
    """
    relied_on = []
    for change in model.changes:
        if change.when:
            routes = explore(model, frozenset({change.name}))
            if routes is None or bad in routes:
                relied_on.append(change)
    return relied_on
