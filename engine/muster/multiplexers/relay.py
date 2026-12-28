"""relay: agents over ACP, held by `muster relay run` (docs/decisions/2026-12-14-acp-relay.md).

No terminal, so no role run and no analysis workspace. A relay is started by `muster relay start`, never by the
launcher. A target is a relay id; the registry files answer liveness, the server carries a send.
"""

from pathlib import Path

from .. import core
from .. import relay as process
from . import NotReady, PsFailed, herdr_core, process_identity

NAME = "relay"
worktree_path = herdr_core.worktree_path
worktrees = herdr_core.worktrees
create_worktree = herdr_core.create_worktree
open_worktree = herdr_core.open_worktree


def live(id, *, unknown_raises=False):
    """The registry of a relay that runs, or None."""
    from .. import track

    reg = process.registry(id) if isinstance(id, str) else None
    if not reg or reg.get("state") == "gone" or not isinstance(reg.get("pid"), int):
        return None
    alive = track.alive(reg["pid"], reg.get("started"))
    if alive is None and unknown_raises:
        raise PsFailed("cannot confirm relay process")
    return reg if alive else None


def pane(pane):
    reg = live(pane)
    return {"pane_id": reg["id"], "workspace_id": process.binding(reg)} if reg else None


def panes(workspace):
    return [{"pane_id": r["id"], "workspace_id": r["track"], "terminal_id": r["id"], "agent": r.get("kind")}
            for r in process.listing() if r.get("track") == workspace and live(r["id"])]


def agent(target, *, unknown_raises=False):
    reg = live(target, unknown_raises=unknown_raises)
    if not reg:
        return None
    state, binding = reg.get("state"), process.binding(reg)
    return {"agent": reg.get("kind"), "name": reg["id"], "cwd": binding, "foreground_cwd": None,
            "agent_status": "relay-starting" if state == "starting" else state, "state_change_seq": reg.get("seq"),
            "completion_seq": reg.get("turns"), "pane_id": reg["id"], "workspace_id": binding}


def session(rec, *, recheck=False):
    address = rec["pane"]
    reg = process.registry(address)
    if reg is None:
        if not process.ID.fullmatch(address):
            return None, None
        try:
            (process.folder() / f"{address}.json").stat()
        except FileNotFoundError:
            return False, None
        return None, None
    if reg.get("state") == "gone" or (rec.get("path") and process.binding(reg) != str(Path(rec["path"]).resolve())):
        return False, None
    proof = process_identity(NAME, address, reg.get("pid"))
    if proof is None:
        return None, None
    if reg.get("started") and proof["started"] != reg["started"]:
        return False, None
    if not reg.get("started"):
        return None, None
    owner = reg.get("hook_owner") or {}
    return True, {**proof, "session": owner.get("session") or reg.get("session")}


def prompt(pane, text, *, expected_track=None, images=None):
    queue(pane, text, expected_track=expected_track, images=images)
    return "working"


def queue(pane, text, *, expected_track=None, images=None):
    request = {"op": "send", "id": pane, "text": text}
    if images:
        request["images"] = images
    if expected_track:
        request["expected_track"] = str(Path(expected_track).resolve())
    answer = process.call(request)
    if not answer.get("ok"):
        raise core.CommandError(answer.get("why") or "the relay refused the message")


def quiet(workspace):
    found = [{"pane_id": p["pane_id"], "agent_status": (agent(p["pane_id"]) or {}).get("agent_status")}
             for p in panes(workspace)]
    for evidence in found:
        if evidence["agent_status"] in ("working", "blocked", "relay-starting"):
            raise NotReady(f"relay {evidence['pane_id']} is {evidence['agent_status']}")
    return found


def open_workspace(cwd, label):
    raise core.CommandError("the relay multiplexer has no terminal for an analysis workspace")
