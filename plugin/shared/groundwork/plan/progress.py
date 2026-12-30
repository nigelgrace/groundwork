"""Remember which plan the user approved, and which steps are finished.

This notices a change to an approved plan. It cannot stop one, and it cannot
prove that the user really gave the answer that was recorded.
"""

import datetime
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from groundwork.files import read_text
from groundwork.plan.document import OWN_FOLDER, Plan, PlanError, is_inside, model_files

RECORD = f"{OWN_FOLDER}/plan.json"
LONGEST_NOTE = 500
YES = re.compile(r"(?i)\b(?:yes|yep|yeah|approved?|go ahead|start|ok(?:ay)?|agreed?|happy|do it)\b")
# "Yes, but change step 2" is not a clear yes.
NOT_YET = re.compile(
    r"(?i)\b(?:no|not|don'?t|but|except|instead|change|unless|wait|first|if|after|until)\b|\?"
)


@dataclass
class Record:
    """What the user approved, and the steps finished since."""

    plan: str
    reply: str
    date: str
    prints: dict[str, str]
    # Step name, then what showed that it was finished.
    done: dict[str, dict[str, str]] = field(default_factory=dict)


def fingerprints(plan: Path, project: Path) -> dict[str, str]:
    """Return a short code for the plan and each state model."""
    prints = {}
    for path in (project / plan, *model_files(project)):
        text = read_text(path)
        if text is None:
            raise PlanError(f"{path.name} could not be read")
        # Git can change line endings, which does not change the plan.
        code = hashlib.sha256("\n".join(text.splitlines()).encode()).hexdigest()
        prints[path.relative_to(project).as_posix()] = code
    return prints


def load_record(project: Path) -> Record | None:
    """Return the saved record, or None if nothing was approved."""
    path = project / RECORD
    if not path.exists():
        return None
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        record = Record(**data)
        texts = [record.plan, record.reply, record.date, *record.prints.values()]
        texts += [text for note in record.done.values() for text in note.values()]
    except (OSError, ValueError, TypeError, AttributeError):
        raise PlanError(f"{RECORD} is damaged. Ask the user to approve the plan again") from None
    is_text = all(isinstance(text, str) for text in texts)
    if not is_text or not is_inside(Path(record.plan), project):
        raise PlanError(f"{RECORD} is damaged. Ask the user to approve the plan again")
    return record


def save_record(record: Record, project: Path) -> None:
    """Save the record beside the state models."""
    path = project / RECORD
    path.parent.mkdir(exist_ok=True)
    text = json.dumps(record.__dict__, indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def approve(plan: Path, reply: str, project: Path) -> Record:
    """Record the user's approval. Steps already finished stay finished."""
    reply = " ".join(reply.split())
    if not YES.search(reply) or NOT_YET.search(reply):
        raise PlanError("That reply is not a clear yes. Make any changes, then ask again")
    try:
        old = load_record(project)
    except PlanError:
        old = None
    today = datetime.datetime.now().astimezone().date().isoformat()
    record = Record(plan.as_posix(), reply[:LONGEST_NOTE], today, fingerprints(plan, project))
    record.done = old.done if old else {}
    save_record(record, project)
    return record


def need_approval(project: Path) -> Record:
    """Return the record, or explain why the plan is not approved as it stands."""
    record = load_record(project)
    if record is None:
        raise PlanError("No plan has been approved. Do not write app code yet")
    now = fingerprints(Path(record.plan), project)
    changed = sorted(
        n for n in now.keys() | record.prints.keys() if now.get(n) != record.prints.get(n)
    )
    if changed:
        raise PlanError(
            f"The plan changed after it was approved ({', '.join(changed)}). "
            "Show the user the changes and ask again"
        )
    return record


def finish_step(plan: Plan, record: Record, number: int, shown: str, why: str) -> None:
    """Record that a step is finished. Steps must be finished in order."""
    if not 1 <= number <= len(plan.steps):
        raise PlanError(f"The plan has steps 1 to {len(plan.steps)}")
    waiting = [s.name for s in plan.steps[: number - 1] if s.name not in record.done]
    if waiting:
        raise PlanError(f'Finish this step first: "{waiting[0]}"')
    today = datetime.datetime.now().astimezone().date().isoformat()
    note = {"date": today, "shown": " ".join(shown.split())[:LONGEST_NOTE]}
    if why:
        note["leads dismissed"] = " ".join(why.split())[:LONGEST_NOTE]
    record.done[plan.steps[number - 1].name] = note
