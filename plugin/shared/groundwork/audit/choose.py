"""Understand short replies, such as "all except 4" or "design and High"."""

import re

from groundwork.audit.scan import AuditError
from groundwork.rules import TOPICS

FILLER = {"and", "only", "the", "please", "ones", "fix", "findings", "numbers", "number", "just"}
EXCEPT = re.compile(r"\b(?:except|but not|apart from|without|not)\b")


def pick(words: str, topics: list[str], priorities: list[str]) -> set[int]:
    """Return the numbers that one part of a reply asks for."""
    count = len(topics)
    chosen: set[int] = set()
    wanted_topics: set[str] = set()
    wanted_priorities: set[str] = set()
    # Join ranges first, so "2 - 4" reads as "2-4".
    joined = re.sub(r"(\d)\s*(?:-|\u2013|to)\s*(\d)", r"\1-\2", words)
    has_all = False
    for word in re.findall(r"[\w-]+", joined):
        if word in FILLER:
            continue
        if word in {"all", "everything"}:
            has_all = True
        elif numbers := re.fullmatch(r"(\d+)(?:-(\d+))?", word):
            first, last = int(numbers[1]), int(numbers[2] or numbers[1])
            if not 1 <= first <= last <= count:
                raise AuditError(f'There is no finding "{word}". Choose from 1 to {count}')
            chosen |= set(range(first, last + 1))
        elif word in {"high", "medium", "low"}:
            wanted_priorities.add(word)
        elif word in TOPICS:
            wanted_topics.add(word)
        else:
            raise AuditError(f'"{word}" is not clear. Try "1, 3", "all except 4" or "all High"')
    if wanted_topics or wanted_priorities:
        for number in range(1, count + 1):
            in_topic = topics[number - 1] in wanted_topics
            in_priority = priorities[number - 1].lower() in wanted_priorities
            # "High design" means both. "High" or "design" alone means either.
            if (in_topic or not wanted_topics) and (in_priority or not wanted_priorities):
                chosen.add(number)
    elif has_all:
        chosen |= set(range(1, count + 1))
    return chosen


def choose(reply: str, topics: list[str], priorities: list[str]) -> list[int]:
    """Return the chosen finding numbers, in order. The lists describe each finding."""
    text = " ".join(reply.lower().split())
    if text in {"none", "no", "nothing"}:
        return []
    if not text:
        raise AuditError('The reply is empty. Try "1, 3", "all except 4" or "all High"')
    parts = EXCEPT.split(text)
    if len(parts) > 2:
        raise AuditError("Use one exception at a time")
    chosen = pick(parts[0], topics, priorities)
    if len(parts) == 2:
        left_out = pick(parts[1], topics, priorities)
        if not left_out or not parts[0].strip():
            raise AuditError("Say what to keep and what to leave out, such as all except 4")
        chosen -= left_out
    return sorted(chosen)
