"""The "gw plan" commands."""

import argparse
import sys
from pathlib import Path

from groundwork.audit.findings import LONGEST_TEXT
from groundwork.audit.scan import find_leads
from groundwork.files import show
from groundwork.plan.document import Plan, PlanError, check_plan, plan_path, read_plan
from groundwork.plan.progress import Record, approve, finish_step, need_approval, save_record
from groundwork.rules import load_rules

GUIDE = Path(__file__).resolve().parents[2] / "plan.md"
PROBLEMS_SHOWN = 20
LEADS_SHOWN = 15
NEEDS_WORK = 1
FEWEST_WORDS = 3


def show_problems(problems: list[str]) -> None:
    """Print what to fix."""
    print(f"The plan is not ready. Fix these {len(problems)} points:")
    for problem in problems[:PROBLEMS_SHOWN]:
        # A bad state's route can be long, and the reader needs all of it.
        print("- " + "".join(c if c.isprintable() else "?" for c in problem))
    if len(problems) > PROBLEMS_SHOWN:
        print(f"- and {len(problems) - PROBLEMS_SHOWN} more")


def show_progress(plan: Plan, record: Record) -> None:
    """Print each step, and which one is next."""
    print(f'Approved on {show(record.date)}, with the reply "{show(record.reply)}".')
    left = [step for step in plan.steps if step.name not in record.done]
    print(f"Steps finished: {len(plan.steps) - len(left)} of {len(plan.steps)}.")
    if left:
        number = plan.steps.index(left[0]) + 1
        print(f"Next, step {number}: {show(left[0].name)}")
        print(f"- What we build: {show(left[0].builds, LONGEST_TEXT)}")
        print(f"- Done when: {show(left[0].done_when, LONGEST_TEXT)}")
    else:
        print("Every step is finished.")


def high_leads(project: Path) -> list[str]:
    """Return each serious lead in the code so far."""
    high = {rule.id for rule in load_rules() if rule.priority == "High"}
    return [
        f"{lead.rule} {show(lead.path)}:{lead.line}, {show(lead.note)}"
        for lead in sorted(find_leads(project))
        if lead.rule in high
    ]


def finish(options: argparse.Namespace, project: Path) -> int:
    """Close one step, unless its code has serious leads that nobody has answered."""
    record = need_approval(project)
    plan = read_plan(project / record.plan)
    if len(options.shown.split()) < FEWEST_WORDS:
        raise PlanError('Say what the tests printed, such as --shown "12 tests passed"')
    leads = high_leads(project)
    if leads and len(options.dismiss.split()) < FEWEST_WORDS:
        print("The step is not finished. Check these serious leads in the code:")
        for lead in leads[:LEADS_SHOWN]:
            print(f"- {lead}")
        if len(leads) > LEADS_SHOWN:
            print(f"- and {len(leads) - LEADS_SHOWN} more")
        print('Fix each real fault. If the rest are harmless, add --dismiss "the reason".')
        return NEEDS_WORK
    finish_step(plan, record, options.number, options.shown, options.dismiss if leads else "")
    save_record(record, project)
    show_progress(plan, record)
    return 0


def add_plan_commands(parser: argparse.ArgumentParser) -> None:
    """Add "guide", "check", "approve", "status" and "done"."""
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("guide", help="show how to write the plan. Read this first.")
    check = actions.add_parser("check", help="list what is missing from the plan")
    yes = actions.add_parser("approve", help="record the user's approval")
    yes.add_argument("--reply", required=True, help="the user's own words, exactly")
    for action in (check, yes):
        action.add_argument("plan", type=plan_path, nargs="?", default=Path("PLAN.md"))
    actions.add_parser("status", help="show if the plan is approved, and the next step")
    done = actions.add_parser("done", help="finish a build step")
    done.add_argument("number", type=int)
    done.add_argument("--shown", required=True, help="what the tests or checks printed")
    done.add_argument("--dismiss", default="", help="why the serious leads are harmless")


def run_plan(options: argparse.Namespace) -> int:
    """Run one of the commands."""
    project = Path.cwd()
    if options.action == "guide":
        print(GUIDE.read_text(encoding="utf-8"))
        return 0
    try:
        if options.action == "done":
            return finish(options, project)
        if options.action == "status":
            record = need_approval(project)
            show_progress(read_plan(project / record.plan), record)
            return 0
        plan, problems = check_plan(project / options.plan, project)
        if problems:
            show_problems(problems)
            return NEEDS_WORK
        if options.action == "check":
            print("The plan is complete. It is not approved yet, so ask the user to read it.")
            return 0
        show_progress(plan, approve(options.plan, options.reply, project))
    except PlanError as error:
        print(f"{show(str(error))}.", file=sys.stderr)
        return NEEDS_WORK
    return 0
