"""orchestrator: what a run's orchestrator may answer at each mode (docs/decisions/2026-12-01-orchestrator.md).

Data and pure functions only. pipeline.py writes the questions, reads the answers and applies them; this says which
answers are allowed. A question or a choice this table does not name is the human's."""

MODES = ("ask", "auto", "yolo")
MODEL = "opus"  # the orchestrator's model name; roles.mapped_model maps it for another agent kind
CAP = 2  # answers per step of a task; the next question there is the human's. Cut test: Retry looping for ever
PIPELINE = ("Retry", "Skip", "Stop the pipeline")
TABLE = {  # (the question's ask, decisions.HEADERS, and its class) -> {mode: the choices the orchestrator may give}
    ("pipeline", "stuck"): {"auto": PIPELINE, "yolo": PIPELINE},
    ("pipeline", "plan"): {"yolo": PIPELINE},
    ("root-cause", None): {"yolo": ("Fix it", "Leave it")},  # never Roll back
    ("build", None): {"yolo": ("merge", "send-back", "nothing")},
}
# A Pipeline stop's class, by the reason code pipeline.stop was given. A code that is not here, or none, is the human's:
# a session or the network failing, a dialog, and any code added later until it is listed here.
CLASSES = {"plan-rounds": "plan", **dict.fromkeys(
    ("coder-blocked", "reviewer-blocked", "planner-blocked", "debugger-blocked", "unchanged", "task-rounds",
     "branch-check", "branch-unchanged", "unfinished"), "stuck")}


def mode(run):
    """The run's mode: run.json's mode; absent (every run from before this feature) is ask."""
    return run.get("mode") or "ask"


def classify(code, unpushed=False):
    """"stuck", "plan" or None (the human's) for a Pipeline stop's code. A stop with the branch finished
    (pipeline.stop's unpushed: the final record is not published) is always the human's."""
    return None if unpushed else CLASSES.get(code)


def may_ask(mode_, ask, klass):
    """Whether a question that asks this (its ask) and of this class goes to the orchestrator first at this mode."""
    return bool(TABLE.get((ask, klass), {}).get(mode_))


def may(mode_, ask, klass, choice):
    """Whether the orchestrator's choice stands at this mode: the authority check, made by muster, never by the
    orchestrator."""
    return choice in TABLE.get((ask, klass), {}).get(mode_, ())


AGAIN = "it already failed again after one fresh try, so look at the agent's tab first."


HANDED_UP = "The run's orchestrator did not answer this: "


def why_of(text):
    """The why that lines() put at the top of a question's text, or None when it has none."""
    first = text.split("\n", 1)[0]
    return first[len(HANDED_UP):] if first.startswith(HANDED_UP) else None


def lines(why, answer=None, body=None, own=None):
    """What the human reads above a question the orchestrator did not settle. Its own words were cleaned and capped
    when muster read them (pipeline.read_answer), and are marked as its own. The order is the reason,
    the one pick, then a Details section with what it looked at and, with body (muster's own question text), body. own
    is muster's pick paragraph, body's last: the orchestrator's pick takes its place. Only that exact paragraph is
    removed, since body also holds agents' text, shown whole."""
    answer = answer or {}
    head = f"{HANDED_UP}{why}"
    pick = answer.get("lean") or ("" if answer.get("choice") in (None, "", "ask") else answer["choice"])
    looked = answer.get("looked")
    details = [f"What it looked at (its own words): {looked}"] if looked else []
    if body is not None:
        if not (pick or looked):
            return head + "\n\n" + body
        if pick and own and body.endswith("\n\n" + own):
            body = body[:-len("\n\n" + own)]
            if AGAIN in own:  # advice, not only a pick: kept
                details.insert(0, AGAIN[0].upper() + AGAIN[1:])
        details.append(body)
    out = head + (f"\nMy pick: {pick}" if pick else "")
    return out + ("\n\nDetails\n" + "\n\n".join(details) if details else "")
