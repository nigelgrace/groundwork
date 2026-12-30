"""Check the findings, put them in order and number them."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from groundwork.audit.scan import AuditError
from groundwork.files import read_text
from groundwork.rules import TOPICS, TYPES, Rule, load_rules
from groundwork.rules import choose as rules_for
from groundwork.style import load_style

PRIORITIES = ("High", "Medium", "Low")
EVIDENCE = {
    "confirmed": "a test or run showed it",
    "seen": "the code shows it",
    "possible": "it needs checking",
}
FIELDS = {"rule", "title", "places", "why", "fix", "files", "evidence", "priority"}
LONGEST_TITLE = 140
LONGEST_TEXT = 1_000
# A lead and a finding this close together are about the same thing.
NEARBY_LINES = 5
# Each stage of the review saves one file.
STAGE_FILES = ("quality.json", "ux.json")


@dataclass(frozen=True)
class Finding:
    """One fault, ready to show."""

    rule: Rule
    title: str
    priority: str
    evidence: str
    places: tuple[str, ...]
    why: str
    fix: str
    files: tuple[str, ...]


@dataclass(frozen=True)
class Review:
    """Everything the model decided."""

    findings: tuple[Finding, ...]
    types: tuple[str, ...]
    topics: tuple[str, ...]
    # Topics that do not apply, each with a reason.
    skipped: dict[str, str]
    # High rules with no fault, each with what was checked.
    clear: dict[str, str]
    # Other rules with no fault.
    checked: tuple[str, ...]
    # Leads that turned out not to matter, as (rule, place, reason).
    dismissed: tuple[tuple[str, str, str], ...]


def get_text(item: dict[str, Any], field: str, limit: int, where: str) -> str:
    """Return a piece of text on one line."""
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise AuditError(f'{where} needs "{field}"')
    value = " ".join(value.split())
    if len(value) > limit:
        raise AuditError(f'{where}: "{field}" is over {limit} characters. Shorten it')
    return value


def split_place(place: str) -> tuple[str, int, int]:
    """Split "file:12" or "file:12-15". Both lines are 0 if there are none."""
    match = re.fullmatch(r"(.+):(\d+)(?:-(\d+))?", place)
    if not match:
        return place, 0, 0
    return match[1], int(match[2]), int(match[3] or match[2])


def check_place(raw: object, project: Path, files: dict[str, str], where: str) -> str:
    """Return a place, checking that the file and line exist."""
    place = str(raw).replace("\\", "/").removeprefix("./")
    path, first, line = split_place(place)
    if first > line:
        raise AuditError(f'{where}: the lines in "{place}" are the wrong way round')
    if path == ".":
        return "."
    if path not in files:
        raise AuditError(f'{where}: "{path}" is not a file in this project')
    if line:
        text = read_text(project / path)
        if text is not None and line > len(text.splitlines()):
            raise AuditError(f'{where}: "{path}" has no line {line}')
    return place


def read_finding(
    item: object, number: int, project: Path, files: dict[str, str], rules: dict[str, Rule]
) -> Finding:
    """Return one checked finding."""
    where = f"Finding {number}"
    if not isinstance(item, dict):
        raise AuditError(f"{where} must be an object")
    extra = sorted(set(item) - FIELDS)
    if extra:
        raise AuditError(f"{where} has unknown parts: {', '.join(extra)}")
    rule = rules.get(str(item.get("rule")))
    if rule is None:
        raise AuditError(f'{where} needs a "rule" from gw rules, such as COD-05')
    priority = item.get("priority", rule.priority)
    if priority not in PRIORITIES:
        raise AuditError(f'{where}: "priority" must be High, Medium or Low')
    evidence = item.get("evidence")
    if evidence not in EVIDENCE:
        raise AuditError(f'{where}: "evidence" must be {", ".join(EVIDENCE)}')
    places, changed = item.get("places"), item.get("files")
    if not isinstance(places, list) or not places:
        raise AuditError(f'{where} needs "places", such as ["app.py:12"]')
    if not isinstance(changed, list) or not changed or not all(isinstance(f, str) for f in changed):
        raise AuditError(f'{where} needs "files": every file the fix would change or add')
    return Finding(
        rule=rule,
        title=get_text(item, "title", LONGEST_TITLE, where),
        priority=str(priority),
        evidence=str(evidence),
        places=tuple(check_place(p, project, files, where) for p in split_places(places)),
        why=get_text(item, "why", LONGEST_TEXT, where),
        fix=get_text(item, "fix", LONGEST_TEXT, where),
        files=tuple(f.replace("\\", "/").removeprefix("./") for f in changed),
    )


def style_rules(project: Path) -> list[Rule]:
    """Return the style preferences as Low design rules, so that findings can name them."""
    return [
        Rule(p.id, "design", "Low", p.types, p.text, plan="", audit="", checked_by=("model",))
        for p in load_style(project, Path.home()).preferences
    ]


def split_places(places: list[Any]) -> list[str]:
    """Split "a.py:4,9-11" into one place for each group of lines."""
    result = []
    for place in map(str, places):
        path, _, lines = place.rpartition(":")
        has_groups = path and re.fullmatch(r"\d+(?:-\d+)?(?:, ?\d+(?:-\d+)?)+", lines)
        groups = [f"{path}:{part.strip()}" for part in lines.split(",")]
        result += groups if has_groups else [place]
    return result


def load_review(folder: Path, project: Path, files: dict[str, str]) -> Review:
    """Return the findings from every stage, in the order to show them."""
    stages, problems = [], []
    for name in STAGE_FILES:
        path = folder / name
        if not path.is_file():
            continue
        try:
            stages.append(read_stage(path, project, files))
        except AuditError as error:
            problems.append(f"{name}: {error}")
    if problems:
        # Show every problem at once, so that one correction is enough.
        raise AuditError(". ".join(problems))
    if not stages:
        raise AuditError(f"Save the findings first, in {', '.join(STAGE_FILES)}")
    order = list(TOPICS)
    findings = [finding for stage in stages for finding in stage.findings]
    findings.sort(
        key=lambda f: (order.index(f.rule.topic), PRIORITIES.index(f.priority), f.rule.id)
    )
    return Review(
        findings=tuple(findings),
        types=tuple(dict.fromkeys(name for stage in stages for name in stage.types)),
        topics=tuple(dict.fromkeys(name for stage in stages for name in stage.topics)),
        skipped={name: why for stage in stages for name, why in stage.skipped.items()},
        clear={name: why for stage in stages for name, why in stage.clear.items()},
        checked=tuple(name for stage in stages for name in stage.checked),
        dismissed=tuple(item for stage in stages for item in stage.dismissed),
    )


def read_stage(path: Path, project: Path, files: dict[str, str]) -> Review:
    """Return what one stage found."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        raise AuditError("This is not valid JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise AuditError('The file must be an object with a "findings" list')
    rules = {rule.id: rule for rule in [*load_rules(), *style_rules(project)]}
    items = data["findings"]
    findings, problems = [], []
    for number, item in enumerate(items, 1):
        try:
            findings.append(read_finding(item, number, project, files, rules))
        except AuditError as error:
            problems.append(str(error))
    if problems:
        raise AuditError(". ".join(problems))
    types, topics = data.get("types"), data.get("topics")
    if not isinstance(types, list) or not types or not set(map(str, types)) <= set(TYPES):
        raise AuditError(f'"types" lists the project types: {", ".join(TYPES)}')
    if not isinstance(topics, list) or not set(map(str, topics)) <= {*TOPICS, "style"}:
        raise AuditError(f'"topics" lists the topics you reviewed: {", ".join(TOPICS)} or style')
    checked = data.get("checked", [])
    if not isinstance(checked, list):
        raise AuditError('"checked" must be a list of rules')
    dismissed = []
    for item in data.get("dismissed", []):
        if not isinstance(item, dict):
            raise AuditError('"dismissed" must be a list of objects')
        where = "Each dismissed lead"
        rule, place = get_text(item, "rule", 10, where), get_text(item, "place", 300, where)
        dismissed.append(
            (rule, place.replace("\\", "/"), get_text(item, "why", LONGEST_TEXT, where))
        )
    return Review(
        findings=tuple(findings),
        types=tuple(types),
        topics=tuple(topics),
        skipped=read_reasons(data, "skipped"),
        clear=read_reasons(data, "clear"),
        checked=tuple(map(str, checked)),
        dismissed=tuple(dismissed),
    )


def read_reasons(data: dict[str, Any], field: str) -> dict[str, str]:
    """Return an object that gives a reason for each name."""
    reasons = data.get(field, {})
    if not isinstance(reasons, dict):
        raise AuditError(f'"{field}" must be an object with a reason for each name')
    return {str(name): get_text(reasons, name, LONGEST_TEXT, f'"{field}"') for name in reasons}


def find_gaps(review: Review, wanted: list[str]) -> list[str]:
    """Return each part of the review that is missing, among the topics asked for."""
    gaps = [
        f'the {topic} topic. Review it, or add it to "skipped" with a reason'
        for topic in wanted
        if topic not in review.topics and topic not in review.skipped
    ]
    answered = {finding.rule.id for finding in review.findings} | review.clear.keys()
    others = []
    for rule in rules_for(load_rules(), set(review.types)):
        if rule.topic not in review.topics or rule.id in answered:
            continue
        if rule.priority == "High":
            gaps.append(
                f'{rule.id}, {rule.title}. Add a finding, or say in "clear" what you checked'
            )
        elif rule.id not in review.checked:
            others.append(rule.id)
    if others:
        names = ", ".join(others)
        gaps.append(f'{names}. Look for each one, then add a finding or list it in "checked"')
    return gaps


def unsettled(review: Review, leads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the High leads in the reviewed topics that no finding or reason covers."""
    rules = [rule for rule in load_rules() if rule.topic in review.topics]
    high = {rule.id for rule in rules if rule.priority == "High"}
    places = [(f.rule.id, *split_place(p)) for f in review.findings for p in f.places]
    places += [(rule, *split_place(place)) for rule, place, _ in review.dismissed]
    left = []
    for lead in leads:
        if lead["rule"] not in high:
            continue
        is_settled = any(
            lead["path"] == path
            and (rule == lead["rule"] or first > 0)
            and (not first or first - NEARBY_LINES <= lead["line"] <= last + NEARBY_LINES)
            for rule, path, first, last in places
        )
        if not is_settled:
            left.append(lead)
    return left
