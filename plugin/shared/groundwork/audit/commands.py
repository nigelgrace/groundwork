"""The scan, report, select and guard commands."""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from groundwork.audit.choose import choose
from groundwork.audit.findings import (
    EVIDENCE,
    LONGEST_TEXT,
    Finding,
    Review,
    find_gaps,
    load_review,
    unsettled,
)
from groundwork.audit.guard import compare
from groundwork.audit.leads import Lead
from groundwork.audit.scan import (
    FILES_TO_READ,
    AuditError,
    Scan,
    fingerprint,
    load_scan,
    scan_project,
    write_json,
)
from groundwork.files import show
from groundwork.rules import TOPICS, load_rules, topic_names
from groundwork.tools import TOOLS

PLACES_SHOWN = 12
UNREAD_SHOWN = 10
LONGEST_LINE = 600
# A list of files that may change must be complete, or the wrong one could be edited.
LONGEST_LIST = 20_000
RULES_SHOWN = 30
NEEDS_WORK = 1
WRONG_USE = 2


def show_leads(leads: list[Lead]) -> None:
    """Print leads by rule, most important first."""
    priority = {rule.id: rule.priority for rule in load_rules()}
    order = {"High": 0, "Medium": 1, "Low": 2}
    grouped: dict[str, list[Lead]] = defaultdict(list)
    for lead in leads:
        grouped[lead.rule].append(lead)
    ids = sorted(grouped, key=lambda r: (order[priority.get(r, "High")], r))
    is_cut = len(ids) > RULES_SHOWN
    for rule in ids[:RULES_SHOWN]:
        notes: dict[str, list[str]] = defaultdict(list)
        for lead in grouped[rule]:
            notes[lead.note].append(f"{lead.path}:{lead.line}" if lead.line else lead.path)
        shown = []
        for note, places in list(notes.items())[:3]:
            more = f" +{len(places) - PLACES_SHOWN}" if len(places) > PLACES_SHOWN else ""
            is_cut = is_cut or bool(more) or len(notes) > 3
            shown.append(f"{note} ({', '.join(places[:PLACES_SHOWN])}{more})")
        hidden = f"; and {len(notes) - 3} other kinds" if len(notes) > 3 else ""
        print(
            show(f"- {rule} {priority.get(rule, 'High')}: {'; '.join(shown)}{hidden}", LONGEST_LINE)
        )
    if is_cut:
        print("The full list is in scan.json in the audit folder.")


def show_words(text: str) -> str:
    """Return a reviewer's words, with page tags marked as code. Chat windows hide bare tags."""
    parts = re.split(r"(`[^`]*`)", show(text, LONGEST_TEXT))
    parts[::2] = [re.sub(r"</?[A-Za-z][^<>]*>", r"`\g<0>`", part) for part in parts[::2]]
    return "".join(parts)


def in_topics(lead: Lead, topics: list[str]) -> bool:
    """Return True if a lead belongs to one of these topics."""
    starts = {rule.topic: rule.id[:4] for rule in load_rules()}
    return lead.rule[:4] in {starts[topic] for topic in topics if topic in starts}


def show_scan(scan: Scan, topics: list[str]) -> None:
    """Print a short summary of these topics. The full list is in the audit folder."""
    leads = [lead for lead in scan.leads if in_topics(lead, topics)]
    print(f"Audit folder: {scan.folder}")
    print(f"Files: {scan.files}. Languages: {', '.join(scan.languages) or 'none found'}.")
    print(f"Likely types: {', '.join(scan.types) or 'not clear'}. Check these yourself.")
    print(f"Leads: {len(leads)}. Each one needs checking.")
    show_leads(leads)
    if len(leads) < len(scan.leads):
        print(f"There are {len(scan.leads) - len(leads)} more leads in other topics.")
    if scan.states and "code" in topics:
        print(f"- COD-01 High: {scan.states} likely hidden states. Run: states find")
    if scan.reading:
        print("Read these files first, as faults there matter most:")
        for name, reasons in scan.reading[:FILES_TO_READ]:
            print(f"- {show(name)} ({', '.join(reasons)})")
        if len(scan.reading) > FILES_TO_READ:
            print(f"- and {len(scan.reading) - FILES_TO_READ} more")
    for name, result in scan.tools.items():
        print(f"Tool {name}: {result}.")
    if scan.missing:
        gaps = ", ".join(f"{name} ({TOOLS[name].finds})" for name in scan.missing)
        print(f"Not installed: {gaps}.")
    for name, reason in scan.unread[:5]:
        print(f"NOT READ: {show(name)}, because {reason}.")


def show_finding(number: int, finding: Finding) -> None:
    """Print one finding."""
    print(f"\n**{number}. {show_words(finding.title)}** ({finding.priority}, {finding.rule.id})")
    print(f"- Where: {', '.join(show(p) for p in finding.places)} ({EVIDENCE[finding.evidence]})")
    print(f"- Why: {show_words(finding.why)}")
    print(f"- Fix: {show_words(finding.fix)}")


def show_report(folder: Path, project: Path, wanted: list[str]) -> int:
    """Check the findings for these topics, number them and print the report."""
    scan = load_scan(folder, project)
    review = load_review(folder, project, scan["files"])
    gaps, left = find_gaps(review, wanted), unsettled(review, scan["leads"])
    if gaps:
        print("Not ready. These parts of the review are missing:")
        for gap in gaps:
            print(f"- {gap}.")
    if left:
        print(f"Not ready: {len(left)} High leads have no finding and no reason to dismiss them.")
        for lead in left[:20]:
            print(show(f"- {lead['rule']} {lead['path']}:{lead['line']} {lead['note']}"))
        print('Add each one to "findings", or to "dismissed" with a true reason.')
    if gaps or left:
        return NEEDS_WORK
    changed = compare(scan["files"], fingerprint(project), set())
    if changed.unexpected or changed.tests:
        print(f"WARNING: files changed during the review: {', '.join(changed.unexpected[:5])}")
    counts = {p: sum(f.priority == p for f in review.findings) for p in ("High", "Medium", "Low")}
    print(f"Findings: {len(review.findings)}. " + ", ".join(f"{n} {p}" for p, n in counts.items()))
    for topic, about in TOPICS.items():
        items = [(n, f) for n, f in enumerate(review.findings, 1) if f.rule.topic == topic]
        if items:
            print(f"\n### {topic.capitalize()}: {about}")
        for number, finding in items:
            show_finding(number, finding)
    show_gaps(scan, review)
    numbered = [
        {"topic": f.rule.topic, "priority": f.priority, "title": f.title, "files": list(f.files)}
        for f in review.findings
    ]
    write_json(folder / "report.json", numbered)
    return 0


def show_gaps(scan: dict[str, Any], review: Review) -> None:
    """Print what was checked and what was not, so that a gap never looks like a pass."""
    print("\n### What was checked")
    print(f"- Topics reviewed: {', '.join(review.topics) or 'none'}")
    print(f"- Project types: {', '.join(review.types)}")
    ran = [f"{name} ({result})" for name, result in scan["tools"].items()]
    print(f"- Tools: Groundwork's own checks{''.join(', ' + r for r in ran)}")
    print(f"- Leads dismissed with a reason: {len(review.dismissed)}")
    print("\n### Not checked")
    for topic in TOPICS:
        if topic not in review.topics:
            reason = review.skipped.get(topic, "not part of this review")
            print(f"- {topic}: {show_words(reason)}")
    for name in scan["missing"]:
        if name in TOOLS:
            print(f"- {name} is not installed, so it did not look for {TOOLS[name].finds}")
    for name, reason in scan["unread"][:UNREAD_SHOWN]:
        print(show(f"- {name}: {reason}"))
    if len(scan["unread"]) > UNREAD_SHOWN:
        print(f"- {len(scan['unread']) - UNREAD_SHOWN} more files that could not be read")
    print("- Security. Use a separate security review before you publish")


def load_report(folder: Path) -> list[dict[str, Any]]:
    """Return the numbered findings."""
    try:
        data = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise AuditError("There is no report yet. Run gw report first") from None
    return list(data)


def select(folder: Path, project: Path, reply: str) -> int:
    """Work out which findings the user chose, and save the files each may change."""
    load_scan(folder, project)
    report = load_report(folder)
    numbers = choose(reply, [f["topic"] for f in report], [f["priority"] for f in report])
    files = sorted({name for n in numbers for name in report[n - 1]["files"]})
    write_json(folder / "selection.json", {"numbers": numbers, "files": files})
    print(f"Selected: {len(numbers)} of {len(report)}.")
    for number in numbers:
        print(show(f"{number}. {report[number - 1]['title']}"))
    if files:
        print(
            show(
                f"Only these files may change, but you can add new test files: {', '.join(files)}",
                LONGEST_LIST,
            )
        )
    return 0


def guard(folder: Path, project: Path) -> int:
    """Compare the project with the scan."""
    scan = load_scan(folder, project)
    try:
        selection = json.loads((folder / "selection.json").read_text(encoding="utf-8"))
        allowed = set(selection["files"])
    except (OSError, ValueError, KeyError):
        allowed = set()
        print("Nothing is selected yet, so no file should have changed.")
    changes = compare(scan["files"], fingerprint(project), allowed)
    print(show(f"Changed as planned: {', '.join(changes.expected) or 'none'}", LONGEST_LIST))
    if changes.tests:
        print(show(f"New test files: {', '.join(changes.tests)}", LONGEST_LIST))
    if changes.unexpected:
        print("NOT PLANNED. Undo these, or ask the user:")
        for name in changes.unexpected[:20]:
            print(f"- {show(name)}")
        return NEEDS_WORK
    print("No unplanned changes. Hidden folders and built files are not compared.")
    return 0


def add_commands(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add the audit commands."""
    scan = commands.add_parser("scan", help="look for likely faults without changing anything")
    report = commands.add_parser("report", help="check the findings and print the report")
    choice = commands.add_parser("select", help='record the user\'s choice, such as "all except 4"')
    check = commands.add_parser("guard", help="list files that changed without being selected")
    for parser in (report, choice, check):
        parser.add_argument("folder", type=Path, help="the audit folder that gw scan printed")
    choice.add_argument("reply")
    for parser in (scan, report):
        parser.add_argument(
            "--topic", type=topic_names, default=list(TOPICS), help="such as code,design"
        )


def run_audit(options: argparse.Namespace) -> int:
    """Run one of the audit commands."""
    project = Path.cwd()
    try:
        if options.command == "scan":
            show_scan(scan_project(project), options.topic)
            return 0
        if options.command == "report":
            return show_report(options.folder, project, [t for t in options.topic if t in TOPICS])
        if options.command == "select":
            return select(options.folder, project, options.reply)
        return guard(options.folder, project)
    except AuditError as error:
        print(f"Could not finish. {show(str(error), 3000)}.", file=sys.stderr)
        return WRONG_USE
