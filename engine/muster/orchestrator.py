"""orchestrator: what a run's orchestrator may answer at each level (docs/decisions/2026-12-01-orchestrator.md).

Data and pure functions only. pipeline.py writes the questions, reads the answers and applies them; this says which
answers are allowed. A question or a choice this table does not name is the human's."""

import re

LEVELS = ("ask", "auto", "yolo")
TIER = "opus"  # the orchestrator's model tier; roles.tier maps it for another agent kind
CAP = 2  # answers per step of a task; the next question there is the human's. Cut test: Retry looping for ever
PIPELINE = ("Retry", "Skip", "Stop the pipeline")
TABLE = {  # (question header, class) -> {level: the choices the orchestrator may give}
    ("Pipeline", "stuck"): {"auto": PIPELINE, "yolo": PIPELINE},
    ("Pipeline", "plan"): {"yolo": PIPELINE},
    ("Root cause", None): {"yolo": ("Fix it", "Leave it")},  # never Roll back
    ("Build", None): {"yolo": ("merge", "send-back", "nothing")},
}
# A Pipeline reason's class, from muster's own words before the first colon (what follows can quote a role's note or
# a command's output), as pipeline.RETRIED is read. The first full match wins; no match is the human's: a session or
# the network failing, a dialog, an unpublished final record, and any reason added later until it is listed here.
CLASSES = (
    (re.compile(r"the plan is still failing after \d+ fix rounds"), "plan"),
    (re.compile(r"the (?:coder|reviewer|planner|debugger) is blocked"), "stuck"),
    (re.compile(r"the coder changed nothing for this task"), "stuck"),
    (re.compile(r"task \d+ is still failing after \d+ fix rounds"), "stuck"),
    (re.compile(r"after the branch fix, the check of task \d+ failed"), "stuck"),
    (re.compile(r"the branch fix changed nothing"), "stuck"),
    (re.compile(r"the pull request is not finished"), "stuck"),
)


def level(run):
    """The run's level: run.json's decide; absent (every run from before this feature) is ask."""
    return run.get("decide") or "ask"


def classify(why, unpushed=False):
    """"stuck", "plan" or None (the human's) for a Pipeline stop's reason. A stop with the branch finished
    (pipeline.stop's unpushed: the final record is not published) is always the human's."""
    if unpushed:
        return None
    head = why.split(":", 1)[0].strip()
    return next((name for pattern, name in CLASSES if pattern.fullmatch(head)), None)


def may_ask(level_, header, klass):
    """Whether a question with this header and class goes to the orchestrator first at this level."""
    return bool(TABLE.get((header, klass), {}).get(level_))


def may(level_, header, klass, choice):
    """Whether the orchestrator's choice stands at this level: the authority check, made by muster, never by the
    orchestrator."""
    return choice in TABLE.get((header, klass), {}).get(level_, ())


def lines(why, answer=None, body=None):
    """What the human reads above a question the orchestrator did not settle. Its own words were cleaned and capped
    when muster read them (pipeline.read_answer), and are marked as its own. With body (muster's own question text) the
    whole text comes back in reading order: the reason, the one pick (the orchestrator's: muster's own "Muster would
    pick" line is dropped), then a Details section with what it looked at and body."""
    answer = answer or {}
    head = f"The run's orchestrator did not answer this: {why}"
    pick = answer.get("lean") or ("" if answer.get("choice") in (None, "", "ask") else answer["choice"])
    looked = answer.get("looked")
    if body is None:
        out = [head]
        if looked:
            out.append(f"What it looked at (its own words): {looked}")
        if pick:
            out.append(f"My pick: {pick}")
        return "\n".join(out)
    if not (pick or looked):
        return head + "\n\n" + body
    parts = [p for p in body.split("\n\n") if not (pick and p.startswith("Muster would pick"))]
    details = ([f"What it looked at (its own words): {looked}"] if looked else []) + parts
    return head + (f"\nMy pick: {pick}" if pick else "") + "\n\nDetails\n" + "\n\n".join(details)
