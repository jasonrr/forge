"""bridge: the pane side of a decision made outside the pane.

Claude Code runs a PermissionRequest hook in parallel with the pane's own dialog, and takes whichever
answers first. `wait` records the dialog as a request (muster.decisions), polls until a person has
answered it, prints that answer as the hook's decision and closes the request. Printing nothing leaves the
dialog to decide, so every failure path prints nothing: muster never allows on error. A permission prompt
nobody answers in PERMISSION_DEADLINE gets an explicit deny.

How a request ends without an answer from outside the pane, all from Claude itself:
- the pane denies a permission prompt (Esc or No), or Claude stops: Claude sends the hook SIGTERM within 0.1 s (seen
  live, 2.1.341). An allow in the pane sends nothing: the dialog's own PostToolUse ends it (settle); so does an answer
  to an AskUserQuestion (2.1.302, #42);
- the hook dies outright: it stops writing `alive`, and the flush stales the request after ALIVE_MAX.

A subagent's prompt (the payload names `agent_id`) differs: Claude shows its dialog only after this hook
returns (seen live), so the pane cannot answer it while we wait.

`muster-pin` under the run's directory may hold an AskUserQuestion proposal. The original producer was removed.
Only a hook with the pin's session and tool hash may claim it.

A Full access run (`run.kind == "full-access"`) is held the same way with three differences: no deny at
PERMISSION_DEADLINE, a subagent's prompt is not held (events.hook), and a prompt event ends only its own
session's requests.
"""

import contextlib
import hashlib
import json
import os
import re
import signal
import time
from pathlib import Path

from . import claude, core, decisions, launcher, states, stopping

POLL = 1  # s between looks at the request
ALIVE_EVERY = 5  # s between `alive` writes
DEADLINE = 86340  # s a question waits: just inside the hook's 86400 s timeout
PERMISSION_DEADLINE = 600  # s a permission prompt waits for an answer; then muster denies it
ASKED = "AskUserQuestion"


def log(line):
    core.log("bridge", line)


def pane_of(link):
    """An ad-hoc run.json keeps its pane under launch; an issue run's links file has it at the top."""
    return (link.get("launch") or {}).get("pane") or link.get("pane")


def write_pin(directory, pin):
    """Leave the proposal an AskUserQuestion approval was allowed with for `wait` (or remove a stale one)."""
    path = directory / core.PIN_FILE
    if pin:
        core.save_json(path, pin)
    else:
        path.unlink(missing_ok=True)


def labels(options):
    """Option labels as sent to a chooser: a repeat gets " (2)", so an answer maps back by index."""
    seen, out = {}, []
    for option in options:
        seen[option["label"]] = n = seen.get(option["label"], 0) + 1
        out.append(option["label"] if n == 1 else f"{option['label']} ({n})")
    return out


def normalize(question):
    options = []
    for option in question.get("options") or []:
        if isinstance(option, dict):
            options.append({"label": str(option.get("label", "")), "description": str(option.get("description", "")),
                            **({"preview": option["preview"]} if option.get("preview") else {})})
    return {"text": str(question.get("question", "")), "header": str(question.get("header", "")),
            "options": options, "multi": bool(question.get("multiSelect"))}


def approval_card(name, tool_input, sub=None, agent="Claude"):
    """What an approval request shows: the command (a Bash command as is, any other tool's input as JSON) and
    why, both through core.display. The card offers Allow once and Deny only: a session rule
    did not stop the next prompt for the same command (seen live, 2.1.295; Claude's own "don't ask again" did not
    either)."""
    bash = name == "Bash" and isinstance(tool_input, dict) and isinstance(tool_input.get("command"), str)
    command = tool_input["command"] if bash else json.dumps(tool_input, indent=2, sort_keys=True)
    why = (tool_input.get("description") if bash else None) or f"{agent} wants to use {name}"
    who = f" (the {sub} subagent)" if sub else ""
    return {"command": core.display(command), "why": core.display(f"{why}{who}")}


def tool_sha(name, tool_input):
    """A request's tool and input as one hash: settle matches a PostToolUse to it, and no input (it may hold a
    secret) is kept in the request file."""
    return hashlib.sha256(json.dumps([name, tool_input], sort_keys=True).encode()).hexdigest()


TERMINATED = []  # set by SIGTERM: Claude's pane denied the dialog or Claude is stopping (an allow sends none); pi, omp: any answer there


def proposal_revision(pin, worktree):
    if not isinstance(pin, dict) or not worktree:
        return None
    path, digest = pin.get("path"), pin.get("digest")
    if not isinstance(path, str) or not isinstance(digest, str):
        return None
    try:
        root = Path(worktree).resolve(strict=True)
        canonical = (root / path).resolve(strict=True)
        if canonical.is_relative_to(root) and canonical.is_file() and hashlib.sha256(canonical.read_bytes()).hexdigest() == digest:
            return {"kind": "proposal", "key": str(canonical), "digest": digest, "path": str(canonical)}
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def read_pin(path, session, sha):
    """Return the proposal and whether this dialog owns the pin."""
    try:
        pin = json.loads(path.read_text())
    except FileNotFoundError:
        return None, False
    except (OSError, ValueError):
        return {}, False
    if not isinstance(pin, dict):
        return {}, False
    owner, tool = pin.get("session"), pin.get("tool_sha")
    if (not isinstance(owner, str) or not owner or owner == "unknown"
            or not isinstance(tool, str) or not re.fullmatch(r"[0-9a-f]{64}", tool)):
        return pin, False  # the historical producer is gone; no dialog may claim its unbound pin
    return (pin, True) if (owner, tool) == (session, sha) else (None, False)


def wait(directory, link, payload, session=None):
    """Hold the PermissionRequest until a person answers; print the decision. Always returns 0."""
    rid = None
    signal.signal(signal.SIGTERM, lambda *_: TERMINATED.append(True))  # checked by poll within POLL s
    try:
        core.prepare_env()
        name, tool_input = payload.get("tool_name"), payload.get("tool_input")
        sub = (payload.get("agent_type") or "worker") if payload.get("agent_id") else None
        own = link.get("kind") == "full-access"
        if name == ASKED:
            questions = [normalize(q) for q in claude.ask(payload) or []]
            if not questions:
                return 0
            fields = {"questions": questions, "choices": [labels(q["options"]) for q in questions]}
            kind = "question"
        else:
            fields, kind = {"card": approval_card(name, tool_input, sub, "The agent" if own else "Claude")}, "permission"
        run = {"repo": link["repo"], "pane": pane_of(link), "kind": "full-access" if own else "adhoc",
               "branch": link["branch"]}
        session = session or payload.get("session_id")
        sha = tool_sha(name, tool_input)
        path = directory / core.PIN_FILE
        with stopping.locked(link["card"]):
            if own:
                from . import runs

                if runs.load(link["card"]).get("retired"):
                    return 0
            pin, owned = read_pin(path, session, sha) if kind == "question" else (None, False)
            revision = {"kind": "question", "tool_sha": sha}
            if pin is not None:
                revision = proposal_revision(pin, link.get("worktree")) if owned else None
            binding = {"phase": "waiting", "target": {"session": session}, "revision": revision,
                       "prompt_sha": None, "attempt_at": None, "reason": "Answer waiting for delivery", "action": ""}
            rid = decisions.create(kind, link["card"], tool={"name": name}, tool_sha=sha, proposal=pin, wait=None, run=run,
                                   hook_binding=binding, proposal_worktree=link.get("worktree"),
                                   alive=time.time(), **fields, **({"subagent": sub} if sub else {}),
                                   **({"session": session} if session else {}))["id"]
            if owned:
                path.unlink(missing_ok=True)
        poll(rid, tool_input)
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent, and never allows on error
        log(f"permission {link.get('card')}: {' '.join(str(caught).split())}")
        if rid:
            try:
                decisions.transition(rid, ("open",), "stale", outcome="muster error; answer in the pane")
            except Exception:  # noqa: BLE001
                pass
    return 0


def poll(rid, tool_input):
    parent, start, last_alive = os.getppid(), time.monotonic(), None
    while True:
        if os.getppid() != parent:
            decisions.transition(rid, ("answered",), "stale", outcome="The original hook's parent exited.")
            return
        if TERMINATED:
            # From answered too: a Home tap not yet printed loses to the pane (nothing is printed after SIGTERM).
            req, ended = decisions.transition(rid, decisions.PENDING, "stale",
                                              outcome="Ended in the pane: answered there, or the session stopped. Nothing "
                                                      "was sent from here.")
            if ended and (req.get("run") or {}).get("kind") == "full-access" and req.get("session"):
                from . import track  # lazy: track is the Full access record; bridge serves every run kind

                track.closed(req["run_card"], req["session"])  # a denial interrupts the turn: no event follows (#474)
            return
        try:
            req = decisions.load(rid)
        except FileNotFoundError:
            return
        permission = req["kind"] == "permission" and (req.get("run") or {}).get("kind") != "full-access"
        if req["status"] == "open" and time.monotonic() - start >= (PERMISSION_DEADLINE if permission else DEADLINE):
            outcome = ("Expired: denied after 10 min. The builder may ask again." if permission
                       else "Expired after 24 h without an answer. Nothing was sent; answer in the pane.")
            req, ok = decisions.transition(rid, ("open",), "stale", outcome=outcome)
            if ok:
                if permission:
                    with stopping.locked(req["run_card"]):
                        if not stopping.cancelled(req["run_card"]):
                            emit({"behavior": "deny", "message": "No answer from the human within 10 minutes, so muster denied "
                                  "this. Ask again, or wait for the human, if you still need it."})
                return
        if req["status"] == "answered":
            if deliver(req, tool_input) != "deferred":
                return
        elif req["status"] != "open":
            return
        if last_alive is None or time.monotonic() - last_alive >= ALIVE_EVERY:
            if why := held_refusal(req):
                if decisions.end_delivery(req, "failed", why):
                    return
                continue
            decisions.update(rid, alive=time.time())
            last_alive = time.monotonic()
        time.sleep(POLL)


def decision(req, tool_input):
    """The PermissionRequest decision for an answered request, or None when the answer is not usable."""
    answer = req.get("answer")
    if not isinstance(answer, dict):
        return None
    if req["kind"] == "question":
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in answer.items()):
            return None
        return {"behavior": "allow", "updatedInput": {**tool_input, "answers": answer}}
    if answer.get("decision") == "allow":
        return {"behavior": "allow"}
    if answer.get("decision") == "deny":
        message = answer.get("message")
        return {"behavior": "deny", **({"message": message} if message else {})}
    return None


def held_refusal(req):
    if (req.get("run") or {}).get("kind") != "full-access":
        return None
    from . import runs, track

    card = req["run_card"]
    name = track.session_name({"session_id": req.get("session")})
    try:
        session = json.loads((track.session_dir(card) / f"{name}.json").read_text())
    except (OSError, ValueError):
        session = None
    if session and isinstance(session.get("address"), dict) and not track.session_owns_track(card, session):
        return "The agent changed tracks. Nothing was sent through the original hook."
    run = runs.load(card)
    if Path(run["worktree"]).is_dir() and (why := track.branch_refusal(run)) and track.record_presence(card) == "available":
        return why
    return None


def invalid_hook(req, tool_input, *, check_proposal=True):
    if TERMINATED:
        return "The original hook was interrupted before output."
    if tool_sha(req["tool"]["name"], tool_input) != req["tool_sha"]:
        return "The original tool input could not be verified."
    if req["kind"] == "question" and req.get("session") in (None, "", "unknown"):
        return "The original question session could not be verified."
    if why := held_refusal(req):
        return why
    if not decisions.design_bound(req):
        return None
    revision = req["delivery"]["revision"]
    if not revision:
        return "The original proposal revision could not be verified."
    if check_proposal and proposal_revision(revision, req.get("proposal_worktree")) != revision:
        return "The proposal changed or could not be read."
    for later in decisions.for_run_card(req["run_card"]):
        candidate = (later.get("hook_binding") or {}).get("revision") or {}
        if (later["created_at"] > req["created_at"] and candidate.get("key") == revision["key"]
                and candidate.get("digest") != revision["digest"]):
            return "A later request superseded this proposal revision."
    return None


def deliver(req, tool_input):
    chosen = decision(req, tool_input)
    if chosen is None:
        log(f"request {req['id']}: answer not usable, left to the pane")
        if req.get("hook_binding"):
            decisions.end_delivery(req, "failed", "The original hook could not use the answer.")
        return
    if req["kind"] == "permission" and req["answer"].get("timeout") and (req.get("run") or {}).get("kind") == "full-access":
        # A Full access dialog never expires: a chat's timeout is no answer, and the dialog stays in the pane.
        decisions.transition(req["id"], ("answered",), "stale", outcome="Expired in the chat. Nothing was sent; answer in the pane.")
        return
    # Sent, not confirmed: Claude applies whichever answer comes first, and the pane may answer, or Claude exit,
    # around this write. "Allow" is permission given, never a command that ran.
    answer = req["answer"]
    if req["kind"] == "question":
        outcome = decisions.ANSWER_SENT
    elif answer.get("timeout"):
        outcome = "Expired: denied, no answer in time. The builder may ask again."
    elif chosen["behavior"] == "deny":
        outcome = "Denied · sent to the builder" + (f": {answer['message']}" if answer.get("message") else "")
    else:
        outcome = "Allowed once · sent to the builder. Muster can't confirm the command ran."
    card = req["run_card"]
    with contextlib.ExitStack() as stack:
        if (req.get("run") or {}).get("kind") != "full-access" and states.stored(card) is not None:
            try:
                stack.enter_context(decisions.run_lock(card))
            except launcher.LaunchFailure:
                return "deferred"
            if states.held(card):
                return "deferred"
        stack.enter_context(stopping.locked(card))
        if stopping.cancelled(card):
            decisions.transition(req["id"], ("answered",), "stale", outcome="Not sent: Stop requested")
            return
        if not req.get("hook_binding"):
            return
        req = decisions.load(req["id"])
        if req["status"] != "answered":
            return
        own = (req.get("run") or {}).get("kind") == "full-access"
        if own:
            from . import track

            if track.record_presence(card) != "available":
                if why := invalid_hook(req, tool_input, check_proposal=False):
                    decisions.end_delivery(req, "failed", why)
                    return
                return "deferred"
        why = invalid_hook(req, tool_input)
        if own and decisions.design_bound(req) and track.record_presence(card) != "available":
            if not (why := invalid_hook(req, tool_input, check_proposal=False)):
                return "deferred"
        if why:
            decisions.end_delivery(req, "failed", why)
            return
        sending = decisions.delivery_outcome(req, "sending", "Sending through the original hook.")
        sending["attempt_at"] = time.time()
        req, admitted = decisions.transition(req["id"], ("answered",), "executing", delivery=sending)
        if not admitted:
            return
        if why := invalid_hook(req, tool_input):
            decisions.end_delivery(req, "failed", why)
            return
        try:
            emit(chosen)
        except Exception:  # noqa: BLE001 - failed output could have written part or all of the decision
            decisions.end_delivery(req, "uncertain", "Output from the original hook could not be confirmed.")
            return
        decisions.transition(req["id"], ("executing",), "done", outcome=outcome, delivery=decisions.delivery_outcome(
            req, "delivered", "Sent through the hook; agent acceptance unconfirmed."))


def emit(chosen):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": chosen}}), flush=True)


ENDED = "Ended in the pane: the tool failed. Nothing was sent."
# s an identical call must start after a request was made to be the dialog's own: hooks/track.sh stamps `at` a little
# after the event. ponytail: two identical calls in parallel cannot be told apart (no hook ties a PostToolUse to its
# PermissionRequest; tool_use_id is on PreToolUse and PostToolUse only, 2.1.341).
AFTER = 1.0


def started_at(payload):
    """When the event's tool started: its time less duration_ms, which leaves out the permission dialog (Claude's hooks
    reference). None when the agent sends no duration_ms (pi, omp, Codex)."""
    took = payload.get("duration_ms")
    if isinstance(took, bool) or not isinstance(took, (int, float)):
        return None
    return float(payload.get("at") or time.time()) - took / 1000


# The three sources of "the dialog ended", for a Full access approval (seen live, 2.1.341):
# 1. SIGTERM to the held hook: a denial in the terminal (Esc or No), or Claude stopping. Exact (poll, TERMINATED).
#    pi and omp (pi/extensions/track.ts) stop the hook on any answer in the terminal, an allow too.
# 2. The held hook's own exit: an answer from Home or the chat. Exact (deliver).
# 3. The dialog's own PostToolUse or PostToolUseFailure: an allow in the terminal. The one inferred case (settle, below);
#    it errs by keeping the row until the tool ends.
# Plus UserPromptSubmit and Stop, which no open dialog lets happen. Do not change these rules again unless a fault is
# seen twice in real use (#454, #466, #475).
def settle(run_card, payload, before=None, keep=None, session=None, unbound=False):
    """A `prompt` hook's evidence that the pane ended a dialog the bridge still holds: its request is ended here,
    and the waiting hook, seeing it ended, returns without output. An answer waiting on the original hook can still
    lose to the pane. Claude does not SIGTERM the hook when the pane answers an AskUserQuestion
    (seen live, 2.1.302: #42), so without this the request stays open.

    - PostToolUse of AskUserQuestion: the run's open requests with these questions are done, "Answered in the
      pane" (partial answers stay; none are invented). PostToolUseFailure: stale, "Cancelled in the
      pane". Only one main-agent dialog is up at a time, so an older copy of the same questions is dead too. A
      subagent's event is ignored: a request records the subagent's type, not which one asked, so two parallel
      workers asking the same questions are indistinguishable; their requests end by delivery or liveness.
    - Stop: the same, for the session's requests.
    - SessionEnd: retire dialogs owned by the ended provider session, including a conversation reset.
    - A Full access session's PostToolUse or PostToolUseFailure of a tool: only the same tool and input ends a
      permission request (PostToolUse: done, "Answered in the pane"; PostToolUseFailure: stale, ENDED). Its input is
      the one the PermissionRequest saw, even after another hook rewrote the command (seen live, 2.1.341). Any other
      tool is a parallel one, which can end, or start, while the dialog is open (#457, #467). A denial in the pane
      fires no hook event and interrupts the turn: its SIGTERM ends the request (poll) and the ask (track.closed). An
      identical call that started before the request (#464) ends nothing; with no duration_ms that is not checked.
    - UserPromptSubmit: no prompt is typed while a main-agent dialog is up, so the run's open main-agent questions
      and permission prompts are stale (an Esc fires neither event above). A subagent's dialog shows only after its
      hook returns, so the pane cannot have moved past it. A release request (muster.release) is no pane dialog:
      it asks about merged work, so a prompt typed in the finished builder's pane leaves it open.

    before: when the event happened, for one taken later than that (events.take). A request created after it is left.
    keep: the id of a request this event may not end, whenever it was asked.
    session: only requests that this session asked (a Full access worktree can hold more than one session).
    unbound: a filed role prompt may also end an engine question with no hook or session.
    """
    session = session or payload.get("session_id")
    event = payload.get("hook_event_name")
    if event == "SessionEnd":
        if not isinstance(session, str) or session in ("", "unknown"):
            return []

        def verdict(r):
            if r.get("kind") in ("question", "permission") and not r.get("release"):
                return "stale", "The original session ended. Nothing was sent."
            return None
    elif event in ("UserPromptSubmit", "Stop"):  # a turn that stopped has no dialog open either
        def verdict(r):
            if r.get("kind") in ("question", "permission") and not r.get("subagent") and not r.get("release"):
                return "stale", "Ended: the builder moved on in the pane. Nothing was sent."
            return None
    elif event in ("PostToolUse", "PostToolUseFailure") and session and not payload.get("agent_id") and not claude.ask(payload):
        # An allow in the pane sends no SIGTERM and no event of its own (2.1.341): only its PostToolUse shows it ended.
        same, started = tool_sha(payload.get("tool_name"), payload.get("tool_input")), started_at(payload)

        def verdict(r):
            if r.get("kind") != "permission" or r.get("subagent") or r.get("tool_sha") != same:
                return None  # a parallel tool can end, or start, while a dialog is open
            if started is not None and started <= r.get("created_at", 0) + AFTER:
                return None  # an identical call, running already when the dialog opened
            return ("done", "Answered in the pane") if event == "PostToolUse" else ("stale", ENDED)
    elif event in ("PostToolUse", "PostToolUseFailure") and not payload.get("agent_id") and claude.ask(payload):
        questions = [normalize(q) for q in claude.ask(payload)]

        def verdict(r):
            if r.get("kind") == "question" and r.get("questions") == questions and not r.get("subagent"):
                return ("done", "Answered in the pane") if event == "PostToolUse" else ("stale", "Cancelled in the pane")
            return None
    else:
        return []
    ended = []
    with stopping.locked(run_card):
        for req in decisions.open_requests():
            waiting = req.get("hook_binding") and req.get("status") == "answered"
            if (req.get("run_card") == run_card and decisions.ask_of(req) != "quiet"
                    and (req.get("status") == "open" or waiting) and req.get("id") != keep
                    and (req.get("session") == session and session is not None
                         or not req.get("hook_binding") and (session is None or unbound and not req.get("session")))
                    and (before is None or req.get("created_at", 0) <= before) and (found := verdict(req))):
                to = "stale" if waiting else found[0]
                if decisions.transition(req["id"], (req["status"],), to, outcome=found[1])[1]:
                    ended.append(req["id"])
    return ended
