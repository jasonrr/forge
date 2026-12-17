"""Human decisions about a working pipeline session with no recent native evidence."""

import time
from pathlib import Path

from . import adhoc, core, decisions, events, launcher, multiplexers, pi, pipeline, runs, states, stopping

AFTER = 900
CHOICES = ("Wait", "Restart")
STALE = "The original session moved on or ended. Nothing was sent."


def request(state):
    try:
        return decisions.load(state["request"])
    except FileNotFoundError:
        return {}


def handles(state):
    return state.get("quiet_restart") or decisions.ask_of(request(state)) == "quiet"


def target(run, rec):
    prompt = (rec.get("prompt") or {}).get("at")
    seen = pipeline.session_seen(run, rec)
    progress = max(prompt or 0, *(seen.get(k, 0) for k in ("prompt", "tool", "beat")))
    return {
        "launch": rec["settings"], "pane": rec["pane"], "prompt": prompt, "identity": rec.get("identity"),
        "session": launcher.first_prompt_session(runs.run_dir(run["card"]), rec),
        "progress": progress, "stop": seen.get("stop"),
        "cutoff": max(progress, seen.get("stop", 0), rec.get("quiet_wait") or 0),
    }


def working(rec):
    agent = multiplexers.of(rec).agent(rec["pane"])
    return bool(agent and agent.get("agent") == core.kind_of(rec) and agent.get("agent_status") == "working")


def replaced(rec):
    identity = rec.get("identity")
    return bool(identity and stopping.same_session(rec, identity) is False)


def maybe_ask(run, state):
    card = run["card"]
    if runs.owned(card) or stopping.cancelled(card):
        return
    overdue = []
    for rec in state["sessions"]:
        if core.kind_of(rec) not in ("claude", "codex") or not working(rec):
            continue
        bound = target(run, rec)
        if bound["prompt"] and time.time() - bound["cutoff"] >= AFTER and not replaced(rec):
            overdue.append((rec, bound))
    if not overdue:
        return
    rec, bound = min(overdue, key=lambda item: item[1]["cutoff"])
    where = pipeline.where(state)
    lens = rec["tab"].partition("-")[2] if rec["tab"].startswith(("branch-", "plan-")) else ""
    role = f"{lens} reviewer" if lens and rec["role"] == "reviewer" else rec["role"]
    text = (f"{where} · {role} · {core.kind_of(rec).capitalize()} · {rec['name']}\n\n"
            "No observable progress for 15 minutes. The session still shows as working. "
            "It may be thinking or running a long tool.")
    options = [{"label": "Wait", "description": "Give this session another 15 minutes."},
               {"label": "Restart", "description": "End this session and start its work again. "
                                                  "Other sessions and worktree changes stay."}]
    pipeline.move(run, state, "asking", {
        "save_as": "request", "detail": text,
        "request": {"kind": "question", "held": True, "wait": None,
                    "run": {"repo": run["repo"], "pane": rec["pane"], "kind": "adhoc", "branch": run["branch"]},
                    **decisions.asked("quiet", text, options), "choices": [list(CHOICES)], "quiet_target": bound},
    }, ["make_request", "open_wait"])


def end_question(run, state, req, status, outcome):
    args = {"patch": {"quiet_restart": None}}
    names = ["save_step"]
    if req.get("status") in decisions.PENDING:
        args["end"] = [[req["id"], list(decisions.PENDING), status, {"outcome": outcome}]]
        names.append("end_request")
    pipeline.answered(run, state, args=args, names=names)


def evaluate(run, state):
    """Read the exact target under the existing launch lock. True permits normal step evaluation."""
    card = run["card"]
    req = request(state)
    if events.drain(runs.run_dir(card)) is False or not runs.drain(card) or runs.owned(card):
        return False
    if stopping.cancelled(card) or states.name_of(card) != "asking":
        return False
    if restart := state.get("quiet_restart"):
        if restart == "obsolete":
            end_question(run, state, req, "stale", STALE)
        else:
            try:
                pipeline.ensure_sessions(run, state)
            except stopping.Cancelled:
                raise
            except runs.ERRORS as error:
                states.problem(card, "failing", f"Restart could not launch the reserved session. {adhoc.said(error)}. "
                               f"Run muster recover {card} to resume it.", what="quiet launch")
                return False
            states.clear(card, "failing", what="quiet launch")
            end_question(run, state, req, "done", "The selected session was restarted.")
        return False
    bound = req.get("quiet_target") or {}
    index = next((i for i, rec in enumerate(state["sessions"]) if rec["settings"] == bound.get("launch")), None)
    rec = state["sessions"][index] if index is not None else None
    if (req.get("status") not in decisions.PENDING or rec is None or not working(rec)
            or replaced(rec) or target(run, rec) != bound):
        end_question(run, state, req, "stale", STALE)
        return states.name_of(card) == "working" and not (states.stored(card) or {}).get("next")
    if req["status"] == "open":
        return False
    choice = req.get("partial", {}).get("0")
    if req.get("answered_by") or req.get("holder") or choice not in ([name, [i]] for i, name in enumerate(CHOICES)):
        end_question(run, state, req, "stale", "The quiet question requires a person's Wait or Restart choice.")
        return False
    if choice[0] == "Wait":
        rec["quiet_wait"] = next(entry["at"] for entry in req["audit"] if entry["step"] == "answered")
        end_question(run, state, req, "done", "Waiting another 15 minutes.")
        return False

    seq = state["seq"] + 1
    fresh = pipeline.plan_session(run, seq, rec["role"], rec["model"], rec["brief"], rec.get("out"), rec["tab"],
                                  kind=core.kind_of(rec))
    fresh.update(multiplexer=multiplexers.of(rec).NAME)
    if "confirms" in rec:  # a recheck's reviewer: its review still confirms the same numbered findings
        fresh["confirms"] = rec["confirms"]
    # Planning is local. Evidence can arrive while it runs, so check once more before admitting closure.
    if (not working(rec) or replaced(rec) or target(run, rec) != bound
            or runs.owned(card) or stopping.cancelled(card)):
        return False
    if states.move(card, "asking", {
        "quiet_restart": {"index": index, "old": rec, "new": fresh, "seq": seq, "request": req["id"], "target": bound},
    }, ["restart_session"]):
        return evaluate(run, pipeline.load(card))
    return False


def restart_session(card, args):
    """Finish the journaled close and save exactly one replacement before launcher.ensure can run."""
    stopping.check(card)
    restart = args["quiet_restart"]
    index, old, new = restart["index"], restart["old"], restart["new"]
    state = pipeline.load(card)
    rec = state["sessions"][index]
    if rec["settings"] == new["settings"] or state.get("quiet_restart") == "obsolete":
        return
    if rec != old:
        raise RuntimeError("The saved session changed during Restart. Inspect its pane and recover the run.")
    bound = restart["target"]
    same = stopping.same_session(old, bound["identity"])
    if same is None:
        raise RuntimeError("The original session is unconfirmed. Inspect and close it manually, then recover the run.")
    if same is True:
        if not bound["session"]:
            raise RuntimeError("The original native session is unconfirmed. Close it manually, then recover the run.")
        if runs.owned(card):
            raise RuntimeError("Session events are still queued. Restart will be checked again after they drain.")
        if not working(old) or target({"card": card}, old) != bound:
            state["quiet_restart"] = "obsolete"
            pipeline.save(card, state)
            return
        stopping.close_session(old)
    present, identity = multiplexers.of(old).session(old, recheck=True)
    if present is not False:
        if not identity or identity == bound["identity"]:
            raise RuntimeError("The original session's absence is unconfirmed. Inspect its pane, then recover the run.")
        state["quiet_restart"] = "obsolete"
        pipeline.save(card, state)
        return
    directory = runs.run_dir(card)
    # Clear the old turn's output before saving the replacement that can write it again.
    if old.get("out"):
        Path(old["out"]).unlink(missing_ok=True)
    if old.get("role") == "debugger":
        for name in pipeline.DEBUG_OUTPUTS:
            (directory / "scratch" / name).unlink(missing_ok=True)
    pi.forget(directory, old["settings"])
    state["sessions"][index] = new
    state.update(seq=restart["seq"], quiet_restart=restart["request"])
    pipeline.save(card, state)


def end_questions(card):
    """The pipeline's open step questions end with the run. Release questions have their own lifecycle."""
    if not pipeline.exists(card):
        return
    step_requests = {req["id"]: req for req in decisions.for_run_card(card, "question")
                     if decisions.ask_of(req) in ("pipeline", "quiet") and not req.get("release")}
    for req in step_requests.values():
        if req["status"] in decisions.OPEN:
            decisions.transition(req["id"], decisions.OPEN, "stale", outcome="The pipeline ended.")
    if step_requests:
        state = pipeline.load(card)
        if state.get("request") in step_requests:
            state.update(request=None, quiet_restart=None)
            pipeline.save(card, state)
