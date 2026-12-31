"""`muster decisions` and `muster archive`: the human's side of muster's requests, from a command line.

The person (or the coordinator for them) lists the open requests and answers them here, through the request files
(decisions.shape, decisions.compose)."""

import argparse
import fcntl
import json
import os
import re
import sys
import time

from . import config, core, decisions, redact

ID = re.compile(r"[0-9a-f]{16}")
RUN_ID = re.compile(r"t_\w+", re.ASCII)  # an id names a folder: never a path
STALE = decisions.STALE


def fail(message, code=2):
    print(message, file=sys.stderr)
    return code


def slots(req):
    """The questions answered here, in order: every one not answered yet."""
    return [n for n in range(len(req.get("questions") or [])) if str(n) not in (req.get("partial") or {})]


def requests(presences=None):
    """The open requests. A request with nothing left to answer is not listed. A request the run's
    orchestrator holds is listed with `with`: it answers first unless you do."""
    from . import stopping

    out = []
    for r in decisions.open_requests(orchestrated=True):
        keep = slots(r)
        if r["status"] != "open" or r.get("questions") and not keep:
            continue
        if r["kind"] != "cleanup" and stopping.cancelled(r["run_card"]):
            continue
        presence = (presences or {}).get(r["run_card"])
        choices, shown = r.get("choices") or [], decisions.presented(r, presence=presence)
        out.append({"id": r["id"], "kind": r["kind"], "run_card": r["run_card"], "run": r.get("run"),
                    "questions": [masked(shown["questions"][n]) for n in keep],
                    "choices": [decisions.shown(choices[n]) for n in keep] if r.get("questions") else choices,
                    "actions": r.get("actions"), "recommended": shown.get("recommended"), "card": r.get("card"), "unready": shown["unready"],
                    "tool": r.get("tool"), "checks": decisions.checks_of(r), "release": r.get("release"),
                    **({"with": "the run's orchestrator"} if r.get("holder") else {})})
    return out


def deliveries(card):
    """Unresolved answers, then the latest failed answer in each revision scope. A delivered answer gives no line (it
    asks nothing of the person) but still replaces an older failure of its scope."""
    def order(req):
        return req.get("created_at", 0), req["id"]

    pending, latest = [], {}
    for req in sorted(decisions.for_run_card(card), key=order):
        delivery = req.get("delivery") or {}
        phase = delivery.get("phase")
        if phase in ("waiting", "sending", "uncertain"):
            pending.append(req)
        elif phase in ("failed", "delivered"):
            rev = delivery.get("revision") or {}
            scope = ("proposal", rev["key"]) if rev.get("kind") == "proposal" and rev.get("key") else (
                ("feedback", rev["pr"]) if rev.get("kind") == "feedback" and rev.get("pr") else ("request", req["id"])
            )
            latest[scope] = req
    return [{"id": req["id"], "phase": req["delivery"]["phase"],
             "reason": core.display(req["delivery"].get("reason") or ""),
             "action": core.display(req["delivery"].get("action") or "")}
            for req in pending + sorted((r for r in latest.values() if r["delivery"]["phase"] == "failed"), key=order)]


def masked(q):
    """A question as a person is shown it: its text and each option through core.display (secrets hidden), as the chat
    channels showed them, the labels as decisions.shown. The request keeps the raw text; decisions.shape maps a shown
    label back to its choice."""
    options = q.get("options") or []
    return {**q, "text": core.display(q["text"]),
            "options": [{**o, "label": label, **({"description": core.display(o["description"])} if o.get("description") else {})}
                        for o, label in zip(options, decisions.shown([o["label"] for o in options]))]}


def reviewed_run(card):
    """Whether this ended run built something: its record is not a debugger's, which ends in a report (listed until a
    build request or archiving covers it)."""
    try:
        record = json.loads((config.data_dir() / "runs" / card / "run.json").read_text())
    except (OSError, ValueError):
        return False  # a corrupt record is skipped, not a reason to hide every other card
    return not (isinstance(record, dict) and record.get("role") == "debugger")  # a report, not a pull request


def with_run(entry):
    try:
        return {**entry, "run": decisions.run_of(entry["run_card"])}
    except (OSError, ValueError, KeyError, core.CommandError):
        return entry


def reviews():
    """Work the coordinator must review, worked out from the records: a finished build that no request covers yet (the
    review that is due again for a new commit is run.json "review_due"), and a labelled issue that waits for a design no
    run has taken (kind design-needed), or for a Full access agent because theirs cannot be shut in (kind start-needed)."""
    from . import intake, states

    every = decisions.read_all(False) + decisions.read_all(True)
    builds = [r for r in every if r.get("kind") == "build"]
    found = []
    for file in sorted((config.data_dir() / "runs").glob("*/run.json")):
        led = file.parent.name
        standing = states.standing(led)
        if standing == "gone" or not reviewed_run(led):
            continue
        try:
            due = json.loads(file.read_text()).get("review_due")
        except (OSError, ValueError, AttributeError):
            due = None
        mine = [r for r in builds if r.get("run_card") == led]
        if due:  # a cycle: the commit is reviewed once more, so only that cycle's request covers it
            if not any(r.get("head") == due["head"] and due.get("cycle") in (None, r.get("cycle")) for r in mine):
                found.append(with_run({"kind": "build", "run_card": led, "head": due["head"], "card": led}))
        # An ended run no build request covers yet. A revising run stands ended too: its review is due when its
        # revision ends (revising > finished).
        elif standing == "ended" and not mine and not states.revising(led):
            found.append(with_run({"kind": "build", "run_card": led, "card": led}))
    for name, kind in ((intake.NEEDED, "design-needed"), (intake.START_NEEDED, "start-needed")):
        for file in sorted(core.intake_dir().glob(f"*/{name}")):  # no card stands for these rows: the record is the row
            try:
                rec = json.loads(file.read_text())
                row = {"kind": kind, "run_card": rec["card"], "card": rec["card"], "repo": rec["repo"],
                       "issue": rec["issue"], "title": rec["title"]}
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if (config.data_dir() / "runs" / rec["card"] / "run.json").is_file():
                continue  # a run took the record
            if kind == "start-needed":
                if intake.issue_run(rec["repo"], rec["issue"]):
                    continue
                row["reason"] = rec.get("reason")
            found.append(row)
    return found


def blocked():
    """What is blocked and needs a person, from the records: a Sandboxed run (run.json "blocked"), an activation that is
    not verified (run.json "activation": a row with an id of its own and the run's id as run_card), and a start that
    failed before a run was registered (the intake record "start failed"), until a run takes its issue. A
    run's open wait (decisions.waits) is a row with the wait's id. A record that cannot be read
    hides no other row."""
    from . import intake, states  # lazy: states imports status, which imports this module

    bad = (OSError, ValueError, KeyError, TypeError, AttributeError)  # a file that is no JSON, or JSON of another shape
    found = []
    for file in sorted((config.data_dir() / "runs").glob("*/run.json")):
        card = file.parent.name
        try:
            run = json.loads(file.read_text())
            if states.standing(card) == "blocked":
                why = states.blocked(card) or {}
                found.append({"card": card, "title": run.get("title") or "", "block_kind": why.get("kind"),
                              "reason": why.get("text") or ""})
            act = run.get("activation") or {}
            if act.get("kind") in ("steps", "unknown") and "verified" not in act:
                found.append({"card": f"{card}:activation", "title": act.get("title") or "",
                              "block_kind": "needs_input", "reason": decisions.activation_reason(act), "run_card": card})
        except bad:
            continue
    for file in sorted(core.intake_dir().glob(f"*/{intake.FAILED}")):
        rec = intake.start_failure(file.parent.name)
        try:
            if (config.data_dir() / "runs" / rec["card"] / "run.json").is_file():
                continue  # a run took the record
            row = {"card": rec["card"], "title": rec.get("title") or "", "block_kind": "capability",
                   "reason": rec.get("reason") or ""}
        except bad:
            continue
        try:
            taken = intake.issue_run(rec["repo"], rec["issue"])  # started by hand: the run has another card
        except bad:  # no issue in the record, or another run's record is bad: the failure still shows
            taken = None
        if not taken:
            found.append(row)
    for wait in decisions.waits():  # each with the id of the wait: no row of a run has it
        try:
            if ((config.data_dir() / "runs" / wait["run_card"] / "run.json").is_file()
                    and states.standing(wait["run_card"]) != "gone"):  # a run that is gone waits no more
                found.append({"card": wait["id"], "title": wait.get("title") or "", "block_kind": "needs_input",
                              "reason": wait.get("detail") or "", "run_card": wait["run_card"]})
        except bad:
            continue
    return found


def waiting():
    """Everything that waits for the person now, one entry each: {"id", "kind", "run_card", "request"}. Home sends one
    notification for each id, so an id is of one occurrence: a second ask with the same words has another one.
    kind: question, permission, wait or merge. request: the id of the open request, else None. Not what the run's
    orchestrator holds, a Release request, or a Full access agent that only stopped."""
    from . import status, stopping, track  # lazy: status imports this module

    def add(rid, kind, card, request=None):
        found.append({"id": rid, "kind": kind, "run_card": card, "request": request})

    found, asked, merging, held = [], set(), set(), set()
    for req in decisions.open_requests(orchestrated=True):
        card, kind = req["run_card"], req["kind"]
        dialog = kind in ("question", "permission") and not req.get("release")
        if dialog:
            asked.add(card)  # also one that is held, or answered and not delivered yet: its session still says asking
        if req["status"] != "open" or req.get("questions") and not slots(req) or stopping.cancelled(card):
            continue
        if dialog and not req.get("holder"):
            add(req["id"], kind, card, req["id"])
        elif kind == "build" and "merge" in (req.get("actions") or []):
            stop = decisions.unready(req)
            if req.get("holder") or (req.get("rule") or {}).get("state") == "wait":
                held.add(card)  # somebody else merges it
            elif stop is None or not stop["stuck"]:
                merging.add(card)  # it tells the person, now or when its checks end; a stuck one does not
                if stop is None and not unread(req):
                    add(track.fingerprint("merge", [req.get("pr"), sent_back(card)])[:16], "merge", card, req["id"])
    now = time.time()
    for card, rec, _ in status.records():
        if not track.is_ours(rec) or stopping.cancelled(card):
            continue
        for session in track.sessions(card):  # the files first: track.answer asks git, and most runs ask nothing
            ask = session.get("ask") or {}
            asks = [(a, a.get("at")) for a in (session.get("helper_asks") or {}).values()]  # each helper's own dialog
            if session.get("state") == "asking" and not (ask.get("helper") or ask.get("held") or card in asked):
                asks.append((ask, session.get("ask_opened")))  # held: it has, or had, a request of its own
            if not asks or session.get("gone") or track.answer(rec, now, only=session.get("session"))["state"] != "asking":
                continue
            for one, stamp in asks:
                add(track.fingerprint("waiting", [card, session.get("session"), stamp])[:16],
                    "permission" if one.get("kind") == "approval" else "question", card)
    waits = {w["id"]: w for w in decisions.waits()}
    for row in blocked():
        wait = waits.get(row["card"])
        if not wait or not ID.fullmatch(wait["id"]):
            continue
        card = wait["run_card"]
        if (card in asked | merging or stopping.cancelled(card) or told(wait)
                or card in held and wait.get("opened") in ("idle", "step", "build")):  # the agent only finished its turn
            continue
        add(wait["id"], "wait", card)
    return found


def told(wait):
    """Whether the wait began while a question or a permission request of the run was open: that request told the person.
    The wait outlives it, until the agent's next event. Its key names when the hook fired (runs.enqueue): the wait is
    written later, at a flush."""
    fired = re.search(r":wait:(\d{16,})$", wait.get("key") or "")
    at = int(fired[1]) / 1e9 if fired else wait.get("created_at", 0)
    return any(r["created_at"] <= at <= r["audit"][-1]["at"]
               for kind in ("question", "permission") for r in decisions.for_run_card(wait["run_card"], kind)
               if not r.get("release"))


def sent_back(card):
    """How many times the person sent the run's finished work back: a send-back, or a message to a Full access agent whose
    Merge request is open (track.noted). After it, the same pull request is ready anew."""
    return sum((r.get("noted") or 0) + (not (r.get("answer") or {}).get("by") and (
        (r.get("answer") or {}).get("action") == "send-back" or "text" in (r.get("answer") or {})))
        for r in decisions.for_run_card(card, "build"))


def unread(req):
    """Whether the person's last message about this Merge request has had no event of the agent after it: the work was
    sent back a moment ago and is not ready anew."""
    from . import track

    return bool(req.get("noted_at")) and not any(track.seen(s) > req["noted_at"] for s in track.sessions(req["run_card"]))


def list_(args):
    from . import status  # lazy: status imports this module

    out = {"api": core.API, "requests": requests()}
    out.update(reviews=reviews(), blocked=blocked(), problems=status.run_problems())
    if args.json:
        print(json.dumps({**out, "waiting": waiting()}))
        return
    for r in out["requests"]:
        asked = " | ".join(q["text"] for q in r["questions"]) or (r["tool"] or {}).get("name", "")
        first = " (the run's orchestrator answers it first unless you do)" if r.get("with") else ""
        print(f"{r['id']} {r['kind']} {r['run_card']} {json.dumps(asked)}{first}")
    for r in out.get("reviews", []):
        print(f"review {r['kind']} {r['run_card']} {r.get('head') or '-'} card {r['card']}")
    for b in out.get("blocked", []):
        print(f"blocked {b['card']} {json.dumps(b['title'])} {b['block_kind']} {json.dumps(b['reason'])}")
    if any(r["kind"] == "build" for r in out.get("reviews", [])):
        print("Next: muster recommend <run> --pr URL --head SHA --choice merge|send-back|nothing --review FILE "
              "--activation FILE")
    if any(r["kind"] == "design-needed" for r in out.get("reviews", [])):
        print("Next: write the design with the human, then muster launch --cwd CLONE --title TITLE --design FILE --issue N")


def show(args):
    try:
        print(redact.secrets(json.dumps(decisions.load(args.id), indent=2)))  # the record, with its secrets hidden
    except FileNotFoundError:
        return fail(f"no request {args.id}")
    except ValueError as error:
        return fail(f"request {args.id} is unreadable: {error}")


def stale(req):
    """Why an open request must not be shown, else None; the request is ended first."""

    if req["kind"] in ("question", "permission") and not req.get("held") and time.time() - req.get("alive", req.get("created_at", 0)) > decisions.ALIVE_MAX:
        decisions.transition(req["id"], decisions.PENDING, "stale", outcome=STALE)
        return STALE
    if req["kind"] in ("build", "feedback") and (why := decisions.obsolete(req)):
        decisions.transition(req["id"], ("open",), "stale", outcome=f"Not shown: {why}")
        return f"Not shown: {why}"


def running(boot):
    """Whether the `cli:<pid>` that took a request is still alive; any other boot value counts as alive."""
    if not str(boot).startswith("cli:"):
        return True
    try:
        os.kill(int(boot[4:]), 0)
    except ProcessLookupError:
        return False
    except (ValueError, PermissionError):
        pass
    return True


def sweep():
    """The requests' housekeeping, for `muster flush`: settle and execute the answered requests,
    recover what a dead `answer` command left executing, then stale the dead ones. One sweep at a time; busy: the next
    flush."""
    path = decisions.root() / "sweep.lock"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = open(path, "w")
    except OSError as caught:
        core.log("decisions", f"sweep: {caught!r}")
        return
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        for req in decisions.open_requests():
            rid, kind = req["id"], req["kind"]
            try:
                if req["status"] == "executing":  # the snapshot may predate an `answer` command that has since finished
                    req = decisions.load(rid)
                if req.get("hook_binding") and req["status"] in ("answered", "executing"):
                    from . import stopping

                    with stopping.locked(req["run_card"]):
                        current = decisions.load(rid)
                        if current["status"] == "executing":
                            decisions.end_delivery(current, "uncertain", "Output from the original hook could not be confirmed.")
                        elif current["status"] == "answered" and stopping.cancelled(req["run_card"]):
                            decisions.end_delivery(current, "failed", "Stop requested before delivery.")
                elif decisions.design_bound(req) and req["status"] in ("answered", "executing"):
                    decisions.end_delivery(req, "failed", decisions.LEGACY_DESIGN)
                elif kind in ("build", "feedback") and req["status"] == "answered":
                    decisions.execute(rid, f"cli:{os.getpid()}")
                elif kind in ("build", "feedback") and req["status"] == "executing" and (
                    kind == "feedback" or not running(req.get("executing_boot", "")) or kind == "build" and any(
                        fb.get("source") == rid and fb["status"] in decisions.TERMINAL
                        for fb in decisions.for_run_card(req["run_card"], "feedback")
                    )
                ):
                    # ponytail: a cli:<pid> whose pid was reused after a reboot stays executing; add a start-time check if seen
                    decisions.recover(req)
            except Exception as caught:  # noqa: BLE001 - one poisoned request must not stop the others
                core.log("decisions", f"sweep {rid}: {caught!r}")
        for req in decisions.read_all(True):
            try:
                decisions.reconcile(req)
            except Exception as caught:  # noqa: BLE001 - unreadable evidence can be read again next time
                core.log("decisions", f"reconcile {req['id']}: {caught!r}")
        for req in decisions.open_requests():
            try:
                # ponytail: one gh call per open build per flush; throttle it if rate limits bite
                if req["kind"] in ("question", "permission") or req["status"] == "open":
                    stale(req)
                elif req["kind"] == "build" and req["status"] == "answered":
                    decisions.read_checks(req)
            except Exception as caught:  # noqa: BLE001
                core.log("decisions", f"sweep {req['id']}: {caught!r}")


def values(req, args, keep):
    """The answer for each question in `keep`, or an error string."""
    count = len(keep)
    if not count:
        return []  # nothing left to answer: answered or ended (answer says which)
    if args.text is not None:
        if req["kind"] == "cleanup":
            return "a cleanup request takes --choice"
        return [args.text] if count == 1 else "--text answers one question; this request has several"
    if len(args.choice or []) != count:
        return f"give --choice once per question ({count})"
    for n, value in zip(keep, args.choice):
        if decisions.shape(req, n, value)[1] in (None, []):  # free text, or an empty multi-select
            return f"{value!r} is not a non-empty selection from {req['choices'][n]}"
    return args.choice


def answer(args):
    from . import stopping

    if os.environ.get("MUSTER_PANE"):
        return fail("an agent pane cannot answer its own request")
    try:
        req = decisions.load(args.id)
    except FileNotFoundError:
        return fail(f"no request {args.id}")
    rid, kind = args.id, req["kind"]
    card = req["run_card"]
    if kind == "stop" or stopping.cancelled(card):
        return fail("Stop requested: the run is no longer accepting answers", 1)
    if kind == "permission" and core.agent_calling():
        return fail("an agent cannot answer a permission request; the person answers it in Home or in the agent's terminal", 1)
    if decisions.ask_of(req) == "quiet":
        if core.agent_calling():
            return fail("A person must answer the quiet question.", 1)
        if args.text is not None or args.choice not in (["Wait"], ["Restart"]):
            return fail("Choose Wait or Restart with --choice.", 1)
    if kind == decisions.WAIT:
        return fail(f"{rid} is a wait, not a question: answer in the run's pane, or end the run with "
                    f"`muster archive {req['run_card']}`")
    if args.message and not args.deny:
        return fail("--message goes with --deny")
    if kind == "permission":
        if not (args.allow or args.deny):
            return fail("a permission request takes --allow or --deny")
        got = {"decision": "allow"} if args.allow else {"decision": "deny", **({"message": args.message} if args.message else {})}
    elif args.allow or args.deny:
        return fail("--allow and --deny answer a permission request only")
    else:
        keep = slots(req)
        got = values(req, args, keep)
        if isinstance(got, str):
            return fail(got)
        stop = decisions.unready(req) if req["status"] == "open" else None
        if stop and any(decisions.shape(req, n, value)[0] == stop["label"] for n, value in zip(keep, got)):
            print(f"Not now: {stop['why']}")  # the same words the request shows; nothing ran and it stays open
            return 1
        if kind != "feedback" and req["status"] == "open" and (why := stale(req)):
            print(why)
            return 1
        named = any(decisions.shape(req, n, value)[1] is not None for n, value in zip(keep, got))  # a label is that choice, as in Home
        if kind == "build" and args.text is not None and req["status"] == "open" and not named \
                and (req.get("run") or {}).get("kind") == "full-access":
            from . import track  # lazy: track imports decisions lazily too

            # A Full access run has no pane of the engine's and takes no send-back: a note on an open request that names
            # no choice is a Reply, sent to the agent (track.reply), and the Merge request stays as it is.
            return track.reply(argparse.Namespace(card=req["run_card"], text=args.text))
    if kind != "feedback" and req["status"] == "open" and (why := stale(req)):
        print(why)
        return 1
    with stopping.locked(card):
        if stopping.cancelled(card):
            return fail("Stop requested: the run is no longer accepting answers", 1)
        if kind == "permission":
            result = "completed" if decisions.transition(rid, ("open",), "answered", answer=got)[1] else "closed"
        else:
            total, results, lost = len(req["questions"]), [], []
            for n, value in zip(keep, got):
                _, result = decisions.answer_part(rid, n, decisions.shape(req, n, value), total,
                                                  lambda parts: decisions.compose(req, parts))
                if result == "closed":
                    break
                if result == "duplicate":  # answered meanwhile: the first answer stands, the rest still count
                    lost.append(req["questions"][n]["text"])
                results.append(result)
            result = "completed" if "completed" in results else "accepted" if "accepted" in results else "closed"
            if lost and result != "closed":
                fail(f"already answered, your choice not sent: {' | '.join(lost)}")
    if result == "closed":
        print("already answered or ended")
        return 1
    if result == "completed" and kind in ("build", "feedback"):
        decisions.execute(rid, f"cli:{os.getpid()}")
    if result == "completed" and kind == "cleanup":
        from . import cleanup  # lazy: cleanup imports states, which imports status, which imports this module

        cleanup.answered(rid)
    final = decisions.load(rid)
    print(f"{final['status']}: {final.get('outcome') or ''}".rstrip(": "))
    return 1 if final["status"] == "failed" or kind != "permission" and lost else 0


def main(args):
    if getattr(args, "id", None) is not None and not ID.fullmatch(args.id):
        return fail("a request id is 16 lowercase hex characters")
    return {"list": list_, "show": show, "answer": answer}[args.decisions_command](args)


def end_asks(card):
    """End the open requests of a run that is gone: nothing waits for an answer, and an open one holds its workspace
    (cleanup.owner_free). Not cleanup's own request, and not a release request: that is about more than this run."""
    for req in decisions.for_run_card(card):
        ask = (req.get("release") or {}).get("ask")
        if decisions.ask_of(req) in ("pipeline", "quiet") and not req.get("release"):
            decisions.transition(req["id"], decisions.OPEN, "stale", outcome="The run is archived.")
        elif req["status"] == "open" and req["kind"] != "cleanup" and ask in (None, "merge"):
            decisions.transition(req["id"], ("open",), "stale", outcome="The run is archived.")


def end_run(card, *, archive=False):
    """End a Sandboxed run for good: it moves to gone from any state (states.MOVES, "any" to "gone"), its sessions
    close, and its wait and its open requests end. None once the run is gone (also when it was gone already: nothing
    runs twice), else why it is not. `muster archive` and cleanup's Back up and remove (cleanup.answered) call it."""
    from . import (  # lazy: states imports status, which imports this module
        cleanup,
        launcher,
        pipeline,
        runs,
        states,
        stopping,
    )

    if not (runs.run_dir(card) / "run.json").is_file():  # before the lock: the lock would make the folder
        return f"{card}: no run record"
    try:
        if states.standing(card) == "gone":
            end_asks(card)  # a kill came between the move and this
            return None
        with states.lock(card, 10):  # re-entrant: move takes it again
            if archive and stopping.pending(card):
                stopping.advance(card, archive=True)
            if stopping.pending(card):
                return f"{card}: finish Stop before archiving the run"
            if pipeline.exists(card):  # the orchestrator's pane is no step's session: leave and halt close it the same way
                pipeline.close_orchestrator(runs.load(card), pipeline.load(card))
            moved = states.move(card, "gone", {"status": "archived", "event": "archive"},
                                ["close_sessions", "set_blocked", "close_wait"], wait=10)
        if moved is None:  # no stored state: the effects ran, and the retire record says gone (states.standing reads it)
            with states.lock(card, 10):
                cleanup.mark_retired(card, "archived by hand", archived=True)
            states.clear(card, "unread")
    except launcher.LaunchFailure:
        return f"{card}: a launch, a recover or a flush holds the run; try again"
    except core.CommandError as error:
        return str(error)
    if moved is False:
        return f"{card}: the archive is not finished; `muster recover {card}` finishes it"
    end_asks(card)
    return None


def archive(args):
    """`muster archive <id>`: end a run for good. A Sandboxed run moves to gone (end_run). A Full access run ends as when
    its worktree is gone (track.end), and a record of the old builder gets the same "retired". An id that is no run ends
    its intake records ("start failed", "design needed", "start needed"): their rows go, and a label that is still on
    starts the issue again at the next tick. An id that is none of these fails."""
    from . import cleanup, intake, launcher, runs, status, track  # lazy: status imports this module, as end_run says

    card = args.card
    if os.environ.get("MUSTER_PANE"):
        return fail("an agent pane cannot archive a run")
    if not RUN_ID.fullmatch(card):
        return fail(f"{card}: not a run id")
    try:
        run = runs.load(card)
    except FileNotFoundError:
        run = None
    except (OSError, ValueError) as error:
        return fail(f"{card}: its run.json cannot be read ({error}); try again", 1)
    if run is None:  # an intake record's id
        files = [core.intake_dir() / card / name for name in (intake.FAILED, intake.NEEDED, intake.START_NEEDED)]
        if not any(file.is_file() for file in files):
            return fail(f"{card}: no run and no record has the id {card}", 1)
        for file in files:
            file.unlink(missing_ok=True)
    elif status.sandboxed(run):
        why = end_run(card, archive=True)
        if why:
            return fail(why, 1)
    else:  # a Full access run, or a record of the old builder: nothing of it runs here
        try:
            if track.is_ours(run):
                if why := track.end(card, "archived by hand", wait=decisions.TAP_WAIT):
                    return fail(why, 1)
            else:
                with launcher.launch_lock(runs.run_dir(card)):
                    cleanup.mark_retired(card, "archived by hand", archived=True)
        except launcher.LaunchFailure:
            return fail(f"{card}: a launch, a recover or a flush holds the run; try again", 1)
        except (OSError, ValueError, core.CommandError) as error:
            return fail(f"{card}: the end is not finished ({error}); try again", 1)
    notice = status.retained_drafts(card, runs.load(card)) if run and status.sandboxed(run) else ""
    print(json.dumps({"card": card, "state": "gone", **({"notice": notice} if notice else {})}))
    return 0


def card_cmd(args):
    """`muster card archive <id>`: another name of `muster archive <id>`, which an installed Home still sends. Nothing
    else is left of `muster card`: the cards are gone."""
    if len(args.args) == 2 and args.args[0] == "archive":
        return archive(argparse.Namespace(card=args.args[1]))
    return fail("muster card: there are no cards; end a run with `muster archive <id>`", 1)
