"""Durable Stop intent lives in the existing decisions store."""
import contextlib
import hashlib
import json
import os
import re
import signal
from pathlib import Path

from . import core


class Cancelled(core.LaunchError):
    """Stop won admission of the next action."""


def rid_of(card):
    return hashlib.sha256(f"{card}-stop".encode()).hexdigest()[:16]


def load(card):
    from . import decisions

    try:
        return decisions.load(rid_of(card))
    except FileNotFoundError:
        return None


def pending(card):
    req = load(card)
    return req is not None and req["status"] in ("answered", "executing") and not archived(card)


def archived(card):
    from . import runs

    try:
        run = runs.load(card)
    except FileNotFoundError:
        return True
    state = run.get("state")
    return (isinstance(state, dict) and state.get("name") == "gone") or bool((run.get("retired") or {}).get("archived"))


def cancelled(card):
    req = load(card)
    if req is None or archived(card):
        return False
    return req["status"] in ("answered", "executing") or (
        req["status"] == "done" and req["shutdown"]["phase"] in ("stopped", "merged")
    )


def locked(card):
    from . import decisions

    return decisions.locked(rid_of(card))


def check(card):
    if cancelled(card):
        raise Cancelled(f"{card}: Stop requested")


ELIGIBLE = ("launching", "working", "asking", "deciding-merge")


def recorded_session(card, run):
    from . import pipeline

    state = pipeline.load(card) if run.get("pipeline") else {}
    sessions = [run.get("launch"), *state.get("sessions", ()), state.get("orchestrator")]
    return bool(run.get("pane") or any(rec and rec.get("pane") for rec in sessions))


def eligible(card, run, name):
    return name in ELIGIBLE or name == "launch-failed" and recorded_session(card, run)


def request(card, source=None):
    from . import decisions, inbox, runs, states, status

    if os.environ.get("MUSTER_PANE"):
        raise ValueError("an agent pane cannot stop a run")
    if not inbox.RUN_ID.fullmatch(card):
        raise ValueError(f"{card}: not a run id")
    with locked(card):
        run = runs.load(card)  # no run lock until intent has been saved
        if not isinstance(run, dict) or not status.sandboxed(run):
            raise ValueError(f"{card}: Stop requires a Sandboxed run")
        name = states.name_of(card)
        if name == "gone" or (run.get("retired") or {}).get("archived"):
            raise ValueError(f"{card}: the run is archived")
        if (req := load(card)) is not None:
            return req
        if name == "stopped":
            if recorded_session(card, run):
                raise ValueError(f"{card}: its historical Stop did not verify the recorded sessions; inspect their panes")
            return None
        if not eligible(card, run, name):
            if name == "launch-failed":
                raise ValueError(f"{card}: the failed launch owns no session")
            raise ValueError(f"{card}: cannot stop a run in state {name or 'unknown'}")
        return decisions.create("stop", card, rid_of(card), status="answered",
                                shutdown={"phase": "requested", "error": None}, source=source)


def public(card):
    req = load(card)
    if req is None:
        return None
    shutdown = req["shutdown"]
    return {**shutdown, "error": core.display(shutdown["error"]) if shutdown.get("error") else None}


def phase(rid, name, error=None):
    from . import decisions

    return decisions.update(rid, shutdown={"phase": name, "error": error})


def advance(card, retry=False, *, archive=False):
    """Settle the persisted Stop under the run lock, or acknowledge it if the launcher is busy."""
    from . import decisions, launcher, states

    try:
        with decisions.run_lock(card):
            req = load(card)
            if not pending(card):
                return req
            rid = req["id"]
            state = states.stored(card)
            move = state.get("next")
            ours = move and (move.get("args") or {}).get("stop_rid") == rid
            failed = req["shutdown"]["phase"] == "failed"
            settled = not ours and (state["name"] == "stopped" or state["name"] == "merged" and req.get("merged_pr"))
            if archive:
                completing = (settled and not move and req["status"] == "executing"
                              and req["shutdown"]["phase"] == "stopping")
                unconfirmed = (ours and move.get("unconfirmed", 0) >= 3
                               and (failed or move["args"].get("archive")))
                if not (completing or unconfirmed):
                    return req
            if failed:
                if not (retry or archive):
                    return req
                if ours:
                    move["args"]["archive"] = archive
                    states.write_state(card, next={**move, "tries": 0, "error": None})
            decisions.transition(rid, ("answered",), "executing")
            phase(rid, "stopping")
            if settled:
                done = True
            elif ours:
                done = states.finish(card)
            else:
                done = states.move(card, "stopped", {"stop_rid": rid}, (
                    "stop_sessions", "stop_pr", "stop_requests", "end_reviews", "stop_step",
                ))
            if done:
                outcome = "merged" if states.name_of(card) == "merged" else "stopped"
                if req.get("source"):
                    with contextlib.suppress(FileNotFoundError):
                        source = decisions.load(req["source"])
                        if source["run_card"] == card:
                            decisions.transition(source["id"], ("answered",), "done",
                                                 outcome="Stopped" if outcome == "stopped" else "Merge already completed; sessions closed; worktree retained")
                return decisions.transition(rid, ("executing",), "done",
                                            shutdown={"phase": outcome, "error": None})[0]
            move = (states.stored(card) or {}).get("next") or {}
            return phase(rid, "failed", move.get("error") or "shutdown move refused")
    except launcher.LaunchFailure:
        return load(card)


def session_identity(rec):
    """Capture the adapter's current positive evidence of the session incarnation."""
    from . import multiplexers

    try:
        return multiplexers.of(rec).session(rec)[1]
    except (core.CommandError, OSError, ValueError, KeyError, TypeError):
        return None


def same_session(rec, identity):
    """True for the saved incarnation, False for known absence/replacement, None for uncertainty."""
    from . import multiplexers

    try:
        address = identity["pane"] if identity else rec["pane"]
        present, current = multiplexers.of(rec).session({**rec, "pane": address}, recheck=True)
    except (core.CommandError, OSError, ValueError, KeyError, TypeError):
        return None
    if present is False:
        return False
    if not current or not identity:
        return None
    if identity != current:
        return False
    return True if present is True else None


CODEX_SOCKET = re.compile(r"codex-[0-9a-f]{16}\.sock")  # launcher.agent_argv's name for a launch's Codex socket


def end_codex_server(rec):
    """End a Codex launch's server that its screen left behind, then remove its listen link. A server outlives a screen
    that ended while the pane's shell stayed, with parent 1 and its socket (live 2026-12-21). The server is the saved pid
    while its start time matches, else the process listening at the socket when its command is that socket's server. A
    server that is still the child of a live Codex screen is left alone. Only a link in relay.sockets() with our name.
    Returns the pid it ended, or None."""
    from . import multiplexers, relay, track

    server = rec.get("codex") or {}
    socket = server.get("socket")
    if not isinstance(socket, str) or Path(socket).parent != relay.sockets() or not CODEX_SOCKET.fullmatch(Path(socket).name):
        return
    table = multiplexers.processes()
    pid = server.get("pid")
    if not (type(pid) is int and pid in table and track.start_time(pid) == server.get("started")):
        try:
            pid = relay.server_pid(socket)
        except OSError:
            pid = None
        if (pid not in table or not multiplexers.codex_server(table[pid][1])
                or table[pid][1].split()[-1] != f"unix://{socket}"):
            pid = None
    if pid is not None:
        if multiplexers.codex_server_child(pid, table):
            return  # its screen runs: this session is not over
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)  # on TERM the server removes its link and socket file itself
    if os.path.islink(socket):
        Path(socket).unlink(missing_ok=True)  # the ended server may remove it first
    return pid


class Unconfirmed(RuntimeError):
    """The adapter could not identify the session before any close attempt."""


def close_session(rec, *, archive=False):
    from . import multiplexers

    if not rec.get("pane") and multiplexers.of(rec).NAME == "herdr" and rec.get("workspace") and rec.get("name") \
            and rec.get("path"):
        # herdr makes the pane with the agent and saves it just after: a Stop in between finds it by the ownership rule
        rec = {**rec, "pane": multiplexers.of(rec).labelled(rec["workspace"], rec["name"], rec["path"])}
    if not rec.get("pane"):
        if rec.get("rex_intent"):  # Rex starts the agent with its brief before the pane is saved
            try:
                multiplexers.of(rec).end_launch(rec)
            except core.CommandError as error:
                raise RuntimeError("original session identity cannot be confirmed; inspect and close the original "
                                   "session, then Retry stop") from error
        end_codex_server(rec)
        return
    identity = rec.get("identity")
    same = same_session(rec, identity)
    if archive:
        if same is True:
            raise RuntimeError(f"pane {rec['pane']}: session is still running")
        if same is None:
            return  # Archive leaves an unverified pane and its server alone
    elif same is None:
        raise Unconfirmed("original session identity cannot be confirmed; inspect and close the original session, "
                          "then Retry stop")
    if same is True:
        multiplexer = multiplexers.of(rec)
        error = None
        try:
            multiplexer.close_tab(identity["pane"])
        except (core.CommandError, OSError) as caught:
            error = caught
        same = same_session(rec, identity)
        if same is not False and error:
            raise error
        if same is True:
            raise RuntimeError(f"pane {rec['pane']}: session is still running")
    if same is None:
        raise RuntimeError("original session identity cannot be confirmed; inspect and close the original session, "
                           "then Retry stop")
    end_codex_server(rec)


def stop(args):
    from . import inbox

    card = args.card
    try:
        req = request(card)
        if req is not None:
            req = advance(card, retry=True)
    except FileNotFoundError:
        return inbox.fail(f"{card}: no run record", 1)
    except (OSError, ValueError) as error:
        return inbox.fail(str(error), 1)
    shutdown = req["shutdown"] if req else {"phase": "stopped", "error": None}
    phase = shutdown["phase"]
    outcome = phase if phase in ("failed", "stopped", "merged") else "requested"
    text = {
        "requested": "Stop requested",
        "failed": "Stopping failed",
        "stopped": "Stopped",
        "merged": "Merge already completed; sessions closed; worktree retained",
    }[outcome]
    if shutdown.get("error"):
        text += f" — {core.display(shutdown['error'])}"
    print(json.dumps({"card": card, "stop": outcome, "text": text}))
    return int(outcome == "failed")


def disarm_pr(card, run):
    """Read the owned PR and remove every way GitHub could still merge it automatically."""
    from . import decisions, pulls, release

    launch = run.get("launch") or {}
    branch, base = run.get("branch") or launch.get("branch"), run.get("base") or launch.get("base")
    url = release.pr_of(card, run)
    known_merged = run.get("state", {}).get("name") == "merged"
    builds = {r["pr"] for r in decisions.for_run_card(card, "build")
              if r.get("pr") and (r["status"] == "executing" or decisions.result_of(r) in ("queued", "merged"))}
    if builds and (len(builds) != 1 or url and url not in builds):
        raise RuntimeError("the saved pull requests disagree")
    url = url or next(iter(builds), None)
    if not branch:
        if url or known_merged or run.get("worktree") and not run.get("deploy"):
            raise RuntimeError("the run's pull request ownership cannot be confirmed without a branch")
        decisions.update(rid_of(card), pr_state="none")
        return None
    env = decisions.human_gh_env()
    found = pulls.of_branch(run["repo"], branch, env=env)
    if url:
        found = [pr for pr in found if pr["url"] == url]
        if not found:
            raise RuntimeError("the saved pull request was not found on the run's branch")
    if not found:
        if known_merged:
            raise RuntimeError("the recorded merge could not be found on the run's branch")
        decisions.update(rid_of(card), pr_state="none")
        return None
    if len(found) != 1:
        raise RuntimeError("multiple pull requests were found on the run's branch")
    pr = found[0]
    owner, repo = run["repo"].split("/")
    number = pr["number"]
    url = f"https://github.com/{owner}/{repo}/pull/{number}"
    if (pr["url"].lower() != url.lower() or pr["baseRefName"] != base or pr["headRefName"] != branch):
        raise RuntimeError("the pull request's repository, branch or base does not match the run")

    def graphql(query, *fields):
        result = json.loads(core.run(["gh", "api", "graphql", "-f", f"query={query}", *fields], env=env))
        if result.get("errors") or not isinstance(result.get("data"), dict):
            raise RuntimeError("GitHub returned an incomplete pull request read")
        return result["data"]

    def read():
        data = graphql("query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo)"
                       "{pullRequest(number:$number){id state isDraft autoMergeRequest{enabledAt} mergeQueueEntry{id state}"
                       " headRefName baseRefName headRefOid isCrossRepository}}}",
                       "-f", f"owner={owner}", "-f", f"repo={repo}", "-F", f"number={number}")["repository"]["pullRequest"]
        if (not data["id"] or data["headRefName"] != branch or data["baseRefName"] != base
                or data["isCrossRepository"] or type(data["isDraft"]) is not bool):
            raise RuntimeError("GitHub could not confirm ownership of the pull request")
        return data

    current = read()
    if known_merged and current["state"] != "MERGED":
        raise RuntimeError("GitHub did not confirm the previously recorded merge")
    for field, action in (
        ("mergeQueueEntry", lambda: graphql(
            "mutation($id:ID!){dequeuePullRequest(input:{id:$id}){mergeQueueEntry{id}}}", "-f", f"id={current['id']}")),
        ("autoMergeRequest", lambda: core.run(["gh", "pr", "merge", url, "--disable-auto"], env=env)),
        ("isDraft", lambda: core.run(["gh", "pr", "ready", url, "--undo"], env=env)),
    ):
        if current["state"] != "OPEN" or bool(current[field]) == (field == "isDraft"):
            continue
        error = None
        try:
            action()
        except (core.CommandError, RuntimeError) as caught:
            error = caught
        current = read()
        if error and current["state"] == "OPEN" and bool(current[field]) != (field == "isDraft"):
            raise error
    if current["state"] == "MERGED":
        return {**pr, "headRefOid": current["headRefOid"]}
    if current["state"] == "CLOSED" or (current["state"] == "OPEN" and current["isDraft"]
                                       and current["autoMergeRequest"] is None and current["mergeQueueEntry"] is None):
        decisions.update(rid_of(card), pr_state=current["state"], pr_url=url)
        return None
    raise RuntimeError("GitHub did not confirm a draft pull request with auto merge off and no merge queue entry")
