"""Load the rules and choose the ones that suit a project."""

import argparse
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

RULES_FOLDER = Path(__file__).resolve().parents[1] / "rules"

TOPICS = {
    "code": "clean, reliable code",
    "text": "plain language in code and on screen",
    "speed": "efficient code and AI use",
    "design": "looks and accessibility",
}

# A project can have more than one type.
TYPES = {
    "web": "pages in a browser",
    "server": "answers requests over a network",
    "desktop": "an app with windows",
    "cli": "a command or script",
    "export": "makes documents or print",
    "ai": "sends requests to an AI model",
    "skill": "instructions for an AI tool",
}


@dataclass(frozen=True)
class Rule:
    """One rule. The rule files hold the same fields."""

    id: str
    topic: str
    priority: str
    types: tuple[str, ...]
    title: str
    plan: str
    audit: str
    checked_by: tuple[str, ...]


def topic_names(text: str) -> list[str]:
    """Return the topics in a list such as "code,design", each one once."""
    names = list(dict.fromkeys(part.strip() for part in text.split(",") if part.strip()))
    known = [*TOPICS, "style"]
    if not names or not set(names) <= set(known):
        raise argparse.ArgumentTypeError(f"choose from: {', '.join(known)}")
    return names


def load_rules() -> list[Rule]:
    """Return every rule, in topic order. A faulty rule file raises an error."""
    loaded = []
    for topic in TOPICS:
        text = (RULES_FOLDER / f"{topic}.toml").read_text(encoding="utf-8")
        for rule_id, fields in tomllib.loads(text).items():
            loaded.append(
                Rule(
                    id=rule_id,
                    topic=topic,
                    priority=fields["priority"],
                    types=tuple(fields["types"]),
                    title=fields["title"],
                    plan=fields["plan"],
                    audit=fields["audit"],
                    checked_by=tuple(fields["checked_by"]),
                )
            )
    return loaded


def choose(rules: Iterable[Rule], types: set[str]) -> list[Rule]:
    """Return the rules for these project types, including rules for all projects."""
    return [rule for rule in rules if set(rule.types) & {"all", *types}]
