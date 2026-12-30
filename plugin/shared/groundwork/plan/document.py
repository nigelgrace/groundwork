"""Read a plan and list what is missing or wrong."""

import argparse
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from groundwork.design.colour import HEX, faulty_pairs
from groundwork.files import read_text
from groundwork.rules import TYPES, choose, load_rules
from groundwork.states.model import ModelError, explore, load_model

# Groundwork's own files for a project. The state models are part of the plan.
OWN_FOLDER = ".groundwork"
STATES_FOLDER = f"{OWN_FOLDER}/states"

SECTIONS: tuple[str, ...] = (
    *("Purpose", "Users", "Scope", "Language", "Data", "Structure", "States"),
    *("Main decisions", "Security", "Tests", "Build steps", "Open questions"),
)
SCREEN_SECTION = "Screens"
TYPES_WITH_SCREENS = {"web", "desktop", "export"}
NEEDED_COLOURS = ("background", "text", "accent", "accent text")

FEWEST_WORDS = 4
# The user has to read the plan. A bigger project has more steps, so it may say more.
MOST_WORDS = 700
MOST_WORDS_PER_STEP = 150
RULE_CODE = re.compile(r"\b[A-Z]{3}-\d\d\b")
OPEN_WORDS = re.compile(
    r"\b(?:TBD|TBC|FIXME|XXX|TODO(?!\s+(?:list|app|item)))\b|\?\?\?"
    r"|(?i:\b(?:to be (?:decided|confirmed|agreed)|not (?:yet )?decided|undecided)\b)"
    r"|<(?!https?:)[^<>\n]{3,}>"
)
MODEL_NAME = re.compile(r"[\w-]+\.json")


class PlanError(ValueError):
    """The plan cannot be used. The message says why."""


@dataclass(frozen=True)
class Step:
    """One build step, and how we will know it is finished."""

    name: str
    builds: str
    done_when: str


@dataclass(frozen=True)
class Plan:
    """The parts of a plan that we check."""

    types: str
    sections: dict[str, str]
    steps: tuple[Step, ...]


def without_code(text: str) -> str:
    """Leave out code, which can hold words and symbols that look like gaps in the plan."""
    text = re.sub(r"^```.*?^```\s*$", "", text, flags=re.DOTALL | re.MULTILINE)
    return re.sub(r"`[^`\n]*`", "code", text)


def count_words(text: str) -> int:
    """Count words, leaving out marks such as the "|" in a table."""
    return sum(any(c.isalnum() for c in word) for word in without_code(text).split())


def table_rows(text: str) -> Iterator[list[str]]:
    """Yield the cells of each table row, leaving out the headings."""
    in_body = False
    for line in map(str.strip, text.splitlines()):
        if not line.startswith("|"):
            in_body = False
            continue
        cells = [
            c.replace("**", "").replace("`", "").strip() for c in re.split(r"(?<!\\)\|", line)[1:]
        ]
        if cells and not cells[-1]:
            cells.pop()
        if cells and all(re.fullmatch(r":?-+:?", c) for c in cells):
            in_body = True
        elif in_body:
            yield cells


def read_plan(path: Path) -> Plan:
    """Split a plan into its sections and steps."""
    text = read_text(path)
    if text is None:
        raise PlanError(f"There is no plan to read at {path.name}")
    parts: dict[str, list[str]] = {"": []}
    current, in_code = "", False
    for line in text.splitlines():
        in_code ^= line.startswith("```")
        heading = None if in_code else re.fullmatch(r"##\s+(?:\d+[.)]\s*)?(.+?)\s*", line)
        if heading:
            current = heading[1].lower()
            parts.setdefault(current, [])
        else:
            parts[current].append(line)
    sections = {name: "\n".join(lines).strip() for name, lines in parts.items()}
    types = re.search(r"(?im)^\W*project types?\W*:\W*(.+)$", sections[""])
    rows = table_rows(sections.get("build steps", ""))
    steps = tuple(Step(*([*row, "", "", ""][:3])) for row in rows)
    return Plan(types[1].strip(" .*") if types else "", sections, steps)


def check_sections(plan: Plan, needed: tuple[str, ...]) -> Iterator[str]:
    """Yield each missing, empty or undecided part."""
    for name in needed:
        body = without_code(plan.sections.get(name.lower(), ""))
        if name.lower() not in plan.sections:
            yield f'Add a section called "## {name}"'
        elif name != "Open questions" and len(body.split()) < FEWEST_WORDS:
            yield f'"{name}" says too little'
    for name, body in plan.sections.items():
        gap = OPEN_WORDS.search(without_code(body))
        if gap:
            yield f'"{name.capitalize() or "The introduction"}" still has a gap: {gap[0]}'
    questions = plan.sections.get("open questions")
    if questions is not None and not re.match(r"(?i)\W*none\b", questions):
        yield 'Settle every open question with the user, then write "None" in "Open questions"'


def check_decisions(plan: Plan, types: set[str]) -> Iterator[str]:
    """Yield each High rule that the plan does not answer."""
    rows = list(table_rows(plan.sections.get("main decisions", "")))
    for rule in choose(load_rules(), types):
        if rule.priority != "High":
            continue
        answers = [row[-1] for row in rows if len(row) > 1 and row[0].startswith(rule.id)]
        if not any(len(answer.split()) >= FEWEST_WORDS for answer in answers):
            yield f'"Main decisions" does not answer {rule.id}: {rule.plan}'


def check_steps(plan: Plan) -> Iterator[str]:
    """Yield each build step without a clear end."""
    if "build steps" in plan.sections and not plan.steps:
        yield '"Build steps" needs a table with three columns: Step, What we build, Done when'
    for step in plan.steps:
        if not step.name or not step.builds:
            yield f'The step "{step.name or "with no name"}" must say what it builds'
        if len(step.done_when.split()) < FEWEST_WORDS:
            yield f'The step "{step.name}" must say how you will know it is done'
    names = [step.name for step in plan.steps]
    if len(names) != len(set(names)):
        yield "Two build steps have the same name"


def check_colours(plan: Plan) -> Iterator[str]:
    """Yield each pair of planned colours that is too hard to see, in every theme."""
    themes: list[dict[str, str]] = []
    for row in table_rows(plan.sections.get("screens", "")):
        values = [found[0] for cell in row[1:] if (found := HEX.search(cell))]
        for number, value in enumerate(values):
            if number == len(themes):
                themes.append({})
            themes[number][row[0].lower()] = value
    missing = [name for name in NEEDED_COLOURS if not themes or name not in themes[0]]
    if missing:
        yield f'"Screens" needs a table of colours, one for each row. Add: {", ".join(missing)}'
    for theme in themes:
        yield from faulty_pairs(theme)


def check_reading(plan: Plan) -> Iterator[str]:
    """Yield what makes the plan hard work to read."""
    lengths = {name: count_words(body) for name, body in plan.sections.items()}
    words = sum(lengths.values())
    most = MOST_WORDS + MOST_WORDS_PER_STEP * len(plan.steps)
    if words > most:
        # A clear target stops the AI tool trimming a few words at a time.
        target = most * 9 // 10
        longest = sorted(lengths, key=lambda name: lengths[name], reverse=True)[:3]
        shown = ", ".join(f"{name.capitalize()} ({lengths[name]})" for name in longest)
        yield (
            f"The plan has {words} words, and the user has to read it. The most is {most}. "
            f"Rewrite the longest sections in one go, to reach about {target}: {shown}"
        )
    codes = {
        code
        for name, body in plan.sections.items()
        if name != "main decisions"
        for code in RULE_CODE.findall(without_code(body))
        if code in {rule.id for rule in load_rules()} or code.startswith("STY-")
    }
    if codes:
        yield f'Use rule codes only in "Main decisions". Remove: {", ".join(sorted(codes))}'


def model_files(project: Path) -> list[Path]:
    """Return the state models that belong to the plan."""
    files = (project / STATES_FOLDER).glob("*.json")
    return sorted(path for path in files if not path.is_symlink())


def check_states(plan: Plan, project: Path) -> Iterator[str]:
    """Yield each bad state that the design allows, trying every path."""
    text = plan.sections.get("states")
    if text is None:
        return
    files = {path.name: path for path in model_files(project)}
    named = set(MODEL_NAME.findall(text))
    for name in sorted(named - set(files)):
        yield f"There is no state model called {name} in {STATES_FOLDER}"
    for name in sorted(set(files) - named):
        yield f'"States" does not mention the state model {name}'
    if not files and not named and not re.match(r"(?i)\W*none\b", text):
        yield f'Save a state model in {STATES_FOLDER}, or start "States" with "None" and the reason'
    for name, path in files.items():
        try:
            model = load_model(path)
        except ModelError as error:
            yield f"{name}: {error}"
            continue
        routes = explore(model)
        if routes is None:
            yield f"{name} has too many states to try them all. Split it"
        for bad, route in (routes or {}).items():
            steps = ", then ".join(step.change for step in route)
            yield f"{name} allows a bad state, {bad}. Route: {steps}"


def check_plan(path: Path, project: Path) -> tuple[Plan, list[str]]:
    """Return the plan and everything wrong with it."""
    plan = read_plan(path)
    types = {part.strip(" `*.").lower() for part in plan.types.split(",")} - {""}
    problems = []
    if not types or not types <= set(TYPES):
        problems.append(f'Start with "Project types: ", then any of: {", ".join(TYPES)}')
    needed = SECTIONS
    if types & TYPES_WITH_SCREENS:
        needed = (*SECTIONS, SCREEN_SECTION)
    problems += check_sections(plan, needed)
    if types & {"web", "desktop"} and "screens" in plan.sections:
        problems += check_colours(plan)
    problems += check_decisions(plan, types & set(TYPES))
    problems += check_steps(plan)
    problems += check_reading(plan)
    problems += check_states(plan, project)
    return plan, problems


def is_inside(path: Path, project: Path) -> bool:
    """Return True if a path stays inside the project."""
    return (project / path).resolve().is_relative_to(project.resolve())


def plan_path(text: str) -> Path:
    """Return the path of a plan, which must be a Markdown file in the project."""
    path = Path(text)
    if not is_inside(path, Path.cwd()):
        raise argparse.ArgumentTypeError("the plan must be inside the project folder")
    if path.suffix.lower() != ".md":
        raise argparse.ArgumentTypeError("the plan must be a .md file")
    return path
