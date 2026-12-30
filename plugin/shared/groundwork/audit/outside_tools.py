"""Run other people's checking tools, if the user has them.

Only tools that read code without running it are used here. Settings inside the
project are ignored, because a hostile project could use them to hide faults.
"""

import json
from pathlib import Path
from typing import Any

from groundwork.audit.leads import Lead
from groundwork.programs import ProgramError, program_path, run_program

LONGEST_RUN_SECONDS = 120

# Ruff's codes, and the rule each one belongs to. The longest match wins.
RUFF_RULES = {
    "F": "COD-04",
    "B": "COD-05",
    "C901": "COD-03",
}


def rule_for(code: str) -> str | None:
    """Return the Groundwork rule for one of Ruff's codes."""
    matches = [start for start in RUFF_RULES if code.startswith(start)]
    return RUFF_RULES[max(matches, key=len)] if matches else None


def inside(name: str, project: Path) -> str | None:
    """Return a path from the project folder, or None if it is outside."""
    path = Path(name)
    path = path if path.is_absolute() else project / path
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def read_ruff(output: str, project: Path) -> list[Lead]:
    """Return Ruff's results as leads."""
    leads = []
    for item in json.loads(output):
        path, rule = inside(item["filename"], project), rule_for(item["code"] or "")
        if path and rule:
            line = item["location"]["row"]
            leads.append(Lead(rule, path, line, item["message"], f"ruff {item['code']}"))
    return leads


def run_ruff(project: Path, folder: Path) -> list[Lead]:
    """Run Ruff's checks for mistakes, unused code and long functions."""
    program = program_path("ruff", project)
    options = ["check", "--isolated", "--no-cache", "--exit-zero", "--output-format", "json"]
    options += ["--select", "F,B,C901", str(project)]
    result = run_program([program, *options], folder, folder, LONGEST_RUN_SECONDS)
    return read_ruff(result.stdout.decode("utf-8", "replace"), project)


def run_tools(project: Path, folder: Path, found: list[str]) -> tuple[list[Lead], dict[str, str]]:
    """Return all leads, and what happened with each tool."""
    leads: list[Lead] = []
    results: dict[str, str] = {}
    for name in ("mypy", "eslint", "tsc"):
        if name in found:
            results[name] = "not run, because project settings can run code. Ask first"
    if "ruff" in found:
        try:
            leads = run_ruff(project, folder)
        except (ProgramError, ValueError, KeyError, TypeError, OSError) as error:
            reason = str(error) if isinstance(error, ProgramError) else "its results were not clear"
            results["ruff"] = f"failed, because {reason}"
        else:
            results["ruff"] = f"ran, {len(leads)} leads"
    return leads, results


def as_dict(lead: Lead) -> dict[str, Any]:
    """Return a lead in a form that can be saved."""
    return {
        "rule": lead.rule,
        "path": lead.path,
        "line": lead.line,
        "note": lead.note,
        "source": lead.source,
    }
