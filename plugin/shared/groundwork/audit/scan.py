"""Scan a project without changing it, and save the results outside it."""

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from groundwork.audit.leads import Lead
from groundwork.audit.outside_tools import as_dict, run_tools
from groundwork.audit.project_checks import check_project
from groundwork.audit.python_checks import find_python_faults
from groundwork.audit.script_checks import find_script_faults
from groundwork.design.hidden import find_cancelled_hiding
from groundwork.design.styles import find_emoji_icons, find_style_faults
from groundwork.files import project_files, read_text
from groundwork.languages import find_languages
from groundwork.states.finder import PYTHON_ENDINGS, SCRIPT_ENDINGS, find_all
from groundwork.states.stuck import find_stuck_flags
from groundwork.tools import survey

STYLE_ENDINGS = {".css", ".scss", ".less", ".html", ".htm", ".vue", ".svelte", ".jsx", ".tsx"}
CODE_ENDINGS = PYTHON_ENDINGS | SCRIPT_ENDINGS
FILES_TO_READ = 15

# What makes a file more likely to go wrong, and how we describe it.
RISKS = {
    "outside input": r"request\.|req\.(?:body|query|params)|FormData|JSON\.parse|json\.loads|argv"
    r"|\binput\(|location\.(?:hash|search)",
    "network calls": r"\bfetch\(|XMLHttpRequest|requests\.|httpx|urlopen|axios",
    "files": r"\bopen\(|readFile|writeFile|FileReader|upload|unlink|rmtree|shutil",
    "stored data": r"(?i)\bselect\b.{1,80}\bfrom\b|insert into|\.execute\(|localStorage|indexedDB",
    "AI requests": r"(?i)anthropic|openai|generativeai|\bllm\b|system_?prompt",
}
RISK_PATTERNS = {name: re.compile(pattern) for name, pattern in RISKS.items()}

# Signs of each project type, found in file names or in code.
TYPE_SIGNS = {
    "web": r"<html|document\.|\breact\b|\bvue\b",
    "server": r"\bflask\b|fastapi|django|\bexpress\(|http\.server|createServer|aiohttp\.web",
    "desktop": r"tkinter|PyQt|PySide|electron|customtkinter",
    "cli": r"argparse|\bclick\b|sys\.argv|process\.argv|__main__",
    "export": r"(?i)reportlab|jspdf|python-docx|from docx|window\.print|@media print|openpyxl",
    "ai": r"(?i)anthropic|openai|generativeai|ollama|\bprompt[\"']?\s*:|\bai_",
}
TYPE_PATTERNS = {name: re.compile(pattern) for name, pattern in TYPE_SIGNS.items()}


@dataclass
class Scan:
    """Everything a scan learned."""

    folder: Path
    languages: list[str]
    types: list[str]
    leads: list[Lead]
    tools: dict[str, str]
    missing: list[str]
    reading: list[tuple[str, list[str]]]
    unread: list[tuple[str, str]]
    states: int
    files: int


def fingerprint(project: Path) -> dict[str, str]:
    """Return a short code for each file, which changes if the file does."""
    prints = {}
    for path in project_files(project):
        try:
            with path.open("rb") as file:
                code = hashlib.file_digest(file, "sha256").hexdigest()
        except OSError:
            code = "unreadable"
        prints[path.relative_to(project).as_posix()] = code
    return prints


def check_file(name: str, ending: str, text: str) -> list[Lead]:
    """Return every lead in one file."""
    leads: list[Lead] = []
    if ending in PYTHON_ENDINGS:
        leads += find_python_faults(name, text)
    if ending in SCRIPT_ENDINGS:
        leads += find_script_faults(name, text)
    if ending in CODE_ENDINGS:
        leads += find_stuck_flags(name, text)
    if ending in STYLE_ENDINGS:
        leads += find_style_faults(name, text)
    elif ending in SCRIPT_ENDINGS:
        leads += find_emoji_icons(name, text)
    return leads


def find_leads(project: Path) -> list[Lead]:
    """Return every lead in the code, without saving an audit or running other tools."""
    leads: list[Lead] = []
    looks: dict[str, str] = {}
    for path in project_files(project):
        ending = path.suffix.lower()
        text = read_text(path) if ending in CODE_ENDINGS | STYLE_ENDINGS else None
        if text is not None:
            name = path.relative_to(project).as_posix()
            leads += check_file(name, ending, text)
            if ending in STYLE_ENDINGS:
                looks[name] = text
    return leads + list(find_cancelled_hiding(looks))


def scan_project(project: Path) -> Scan:
    """Scan a project. Results go to a new temporary folder that only this user can open."""
    folder = Path(tempfile.mkdtemp(prefix="groundwork-audit-"))
    prints = fingerprint(project)
    names = set(prints)
    leads = list(check_project(names))
    reading: list[tuple[str, list[str]]] = []
    looks: dict[str, str] = {}
    types: set[str] = {"skill"} if any(n.endswith("SKILL.md") for n in names) else set()
    groups, unread_facts = find_all(project)
    unread = {facts.path: facts.problem or "" for facts in unread_facts}
    for name in sorted(names):
        path = project / name
        ending = path.suffix.lower()
        text = None if name in unread and ending in CODE_ENDINGS else read_text(path)
        if text is None:
            continue
        leads += check_file(name, ending, text)
        if ending in STYLE_ENDINGS:
            looks[name] = text
        if ending in CODE_ENDINGS:
            reasons = [label for label, p in RISK_PATTERNS.items() if p.search(text)]
            if reasons:
                reading.append((name, reasons))
            types |= {label for label, p in TYPE_PATTERNS.items() if p.search(text)}
    leads += find_cancelled_hiding(looks)
    languages = find_languages(project)
    found, missing = survey(project, languages)
    more, tools = run_tools(project, folder, found)
    # Another tool may report the same line under the same rule. Keep the first.
    unique: dict[tuple[str, str, int], Lead] = {}
    for lead in leads + more:
        unique.setdefault((lead.rule, lead.path, lead.line), lead)
    reading.sort(key=lambda item: (-len(item[1]), item[0]))
    scan = Scan(
        folder=folder,
        languages=sorted(languages),
        types=sorted(types),
        leads=sorted(unique.values()),
        tools=tools,
        missing=missing,
        reading=reading,
        unread=sorted(unread.items()),
        states=len(groups),
        files=len(names),
    )
    save(scan, project, prints)
    return scan


def save(scan: Scan, project: Path, prints: dict[str, str]) -> None:
    """Save what later steps need."""
    data = {
        "project": str(project.resolve()),
        "types": scan.types,
        "leads": [as_dict(lead) for lead in scan.leads],
        "tools": scan.tools,
        "missing": scan.missing,
        "unread": scan.unread,
        "files": prints,
    }
    write_json(scan.folder / "scan.json", data)


def write_json(path: Path, data: object) -> None:
    """Write a JSON file."""
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


class AuditError(ValueError):
    """The audit cannot go on. The message says what to fix."""


def load_scan(folder: Path, project: Path) -> dict[str, Any]:
    """Return a saved scan, checking that it belongs to this project."""
    try:
        data = json.loads((folder / "scan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise AuditError("That folder does not hold a scan. Run gw scan first") from None
    if not isinstance(data, dict) or data.get("project") != str(project.resolve()):
        raise AuditError("That scan is for another folder. Run this from the project's folder")
    return data
