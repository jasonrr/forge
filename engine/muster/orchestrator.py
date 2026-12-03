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


AGAIN = "it already failed again after one fresh try, so look at the agent's tab first."


def lines(why, answer=None, body=None, own=None):
    """What the human reads above a question the orchestrator did not settle. Its own words were cleaned and capped
    when muster read them (pipeline.read_answer), and are marked as its own. The order is the reason,
    the one pick, then a Details section with what it looked at and, with body (muster's own question text), body. own
    is muster's pick paragraph, body's last: the orchestrator's pick takes its place. Only that exact paragraph is
    removed, since body also holds agents' text, shown whole."""
    answer = answer or {}
    head = f"The run's orchestrator did not answer this: {why}"
    pick = answer.get("lean") or ("" if answer.get("choice") in (None, "", "ask") else answer["choice"])
    looked = answer.get("looked")
    details = [f"What it looked at (its own words): {looked}"] if looked else []
    if body is not None:
        if not (pick or looked):
            return head + "\n\n" + body
        if pick and own and body.endswith("\n\n" + own):
            body = body[:-len("\n\n" + own)]
            if AGAIN in own:  # advice, not only a pick: kept
                details.insert(0, "It already failed again after one fresh try, so look at the agent's tab first.")
        details.append(body)
    out = head + (f"\nMy pick: {pick}" if pick else "")
    return out + ("\n\nDetails\n" + "\n\n".join(details) if details else "")
