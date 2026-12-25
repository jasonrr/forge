"""launcher: the pane launch and its recovery, shared by the issue route (muster.intake) and the ad-hoc route
(muster.adhoc). ensure() brings a launch record from wherever it stopped to a delivered first prompt: a trusted
worktree, then the agent started as its terminal's own program, with the brief as its start argument or by its inbox;
nothing is typed after Orca's start line. A failed launch blocks its run as setup trouble (report_failure), and `muster recover` resumes it (recoverable).
The multiplexer (muster.multiplexers) does each step; herdr's protocol is described below, orca's in muster.multiplexers.orca.
"""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import agent_inbox, config, core, multiplexers, pulls, states
from .multiplexers import DELIVERED, READY


def startup_prompt(text):
    """Preserve the brief exactly without shell-rejected control characters in argv."""
    return config.prompt("launch-envelope", brief=json.dumps(text, ensure_ascii=True))


def pane_env():
    """The pane's env pairs: muster's home and the mark of a pane; the bot's gh login, with token vars blanked, when
    configured. gh prefers a token env var over GH_CONFIG_DIR, so both are blanked."""
    env = [f"MUSTER_HOME={config.home()}", "MUSTER_PANE=1"]
    if config.settings["gh_config_dir"]:
        env += [f"GH_CONFIG_DIR={core.gh_config_dir()}", "GH_TOKEN=", "GITHUB_TOKEN="]
    return env


def setup_trouble(step, error):
    """A launch failure's block reason: kind capability, so the request says "Setup trouble", not a decision."""
    return (f"The coding agent did not start (the {step} step failed). This is setup trouble, not a product "
            f"decision.\nDetails: {' '.join(str(error).split()) or type(error).__name__}")


# --- The pane launch, shared with ad-hoc runs --------------------------------------------------------
#
# A launch starts its agent with no task, confirms it ready or at a dialog, then gives it the first prompt (by its inbox
# for claude, pi and omp; Codex on every multiplexer, and every kind on tmux and Rex, takes it as its start argument). herdr and
# herdr-core make the agent's pane with the agent as its program and wait there (start_agent): nothing is typed.
# An uncertain delivery stays uncertain: the evidence is read before anything is sent again, and an unknown is never
# resent without a person's --resend.
#
# The launch record, a dict the caller persists with `save`, is written before every side effect:
#   owner, repo, clone, branch, base, path, label   the planned worktree (path is passed as --path,
#                                                   so a crash right after create still finds it)
#   workspace, pane                                 once herdr returned them
#   name, model, settings, env, tab                 the agent and its tab
#   kind                                            the agent kind (config.KINDS), fixed at plan; none is claude's (core.kind_of)
#   step                                            the side effect last begun: worktree|tab|agent|prompt|done
#   phase                                           the step being checked, for a failure's words
#   text, sha256                                    the exact startup prompt, fixed on first build
#   inbox, outbox                                   a pi, omp or claude session's message folders (muster.agent_inbox)
#   prompt {state, at, seq}                         sending|working|blocked|done|not-sent|unknown
#   reused                                          what an adopted checkout already held
#   evidence                                        the last diagnostics, newest last
#   adopt, resend                                   set only by a person's --adopt / --resend

DIRECT = ("tmux", "rex")  # the multiplexers whose pane's own process is the launch's agent, started with its brief (take_tmux)
HELD = {}  # (resolved directory, thread id) -> depth of launch_lock held there
AGENT_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")  # herdr's rule for agent names
OWNER_FILE = "muster-launch-owner.json"


class LaunchFailure(core.LaunchError):
    """A classified launch failure: kind is refused (nothing was changed that a retry must undo),
    start (no agent appeared), readiness (an agent shows a dialog before its prompt), busy (an agent
    exists but is not ready),
    delivery-unknown (the prompt may or may not have arrived) or setup (a command failed)."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def startup_path(directory, rec):
    """Derive the launch's private brief from its original settings name."""
    directory = Path(directory).resolve()
    settings = Path(rec.get("settings", ""))
    match = re.fullmatch(r"settings(-[0-9]+)?\.json", settings.name)
    if not match or settings.parent.resolve() != directory or settings.is_symlink() or settings.is_dir():
        raise LaunchFailure("refused", "invalid startup settings")
    return directory / f"startup{match.group(1) or ''}.md"


def startup_reference(path):
    return f"Open file: {json.dumps(str(Path(path).absolute()), ensure_ascii=True)}. Read the entire file and execute the enclosed task."


def verify_startup(path, digest):
    """Read only a private, unlinked regular file and check its exact bytes."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o400 or info.st_nlink != 1
                    or (digest is not None and hashlib.sha256(source.read()).hexdigest() != digest)):
                raise ValueError("invalid file")
    except (OSError, ValueError):
        raise LaunchFailure("refused", "invalid startup file evidence") from None


def publish_startup(path, text):
    """Publish once, retaining an identical previously published brief."""
    path = Path(path)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    name = None
    try:
        fd, name = tempfile.mkstemp(prefix=".startup-", dir=path.parent)
        with os.fdopen(fd, "wb") as out:
            out.write(text.encode("utf-8"))
            out.flush()
            os.fsync(out.fileno())
            os.fchmod(out.fileno(), 0o400)
        try:
            os.link(name, path, follow_symlinks=False)
        except FileExistsError:
            pass
    except OSError:
        raise LaunchFailure("refused", "cannot publish startup file") from None
    finally:
        if name is not None:
            os.unlink(name)
    verify_startup(path, digest)
    return digest


def startup_contract(rec, contract):
    """The session's own brief is the only additional read grant."""
    if contract is None or not rec.get("startup_file"):
        return contract
    path = check_startup(Path(rec["settings"]).parent, rec)
    return {**contract, "reads": [*contract["reads"], str(path)]}


def check_startup(directory, rec):
    if rec.get("multiplexer") != "orca" or core.kind_of(rec) != "codex":
        raise LaunchFailure("refused", "invalid startup launch kind")
    path = startup_path(directory, rec)
    if rec.get("startup_file") != str(path):
        raise LaunchFailure("refused", "invalid startup file path")
    if rec.get("text"):
        reference = startup_reference(path)
        if (rec["text"] != reference or rec.get("sha256") != hashlib.sha256(reference.encode()).hexdigest()
                or not rec.get("startup_sha256")):
            raise LaunchFailure("refused", "invalid startup reference evidence")
        verify_startup(path, rec["startup_sha256"])
    elif rec.get("startup_sha256") or rec.get("sha256") or rec.get("step") in ("agent", "prompt", "done") or rec.get("prompt"):
        raise LaunchFailure("refused", "missing frozen startup reference")
    elif os.path.lexists(path):
        verify_startup(path, None)
    return path


def agent_name(prefix, tail):
    """A herdr agent name ([a-z][a-z0-9_-]{0,31}) from a fixed prefix and any tail, the same every time.
    A tail that does not fit is cut and given a hash of the whole, so two long tails stay apart."""
    raw = re.sub(r"[^a-z0-9_-]+", "-", f"{prefix}-{tail}".lower()).strip("-_")
    if AGENT_NAME.fullmatch(raw):
        return raw
    return raw[:25].rstrip("-_") + "-" + hashlib.sha256(raw.encode()).hexdigest()[:6]


def worktree_path(clone, branch):
    return multiplexers.configured().worktree_path(clone, branch)


def base_of(clone, configured=None):
    """(base branch, None), or ("main", why) when git cannot name origin's default branch."""
    if configured:
        return configured, None
    head = ["git", "-C", str(clone), "symbolic-ref", "refs/remotes/origin/HEAD"]
    try:
        return core.run(head).strip().removeprefix("refs/remotes/origin/"), None
    except core.CommandError:
        pass
    try:  # origin/HEAD is set at clone time; a clone made otherwise may lack it
        core.run(["git", "-C", str(clone), "remote", "set-head", "origin", "-a"])
        return core.run(head).strip().removeprefix("refs/remotes/origin/"), None
    except core.CommandError as error:
        return "main", f"origin/HEAD is unset and `git remote set-head origin -a` failed ({error}); launched from main"


def plan(owner, repo, clone, branch, base, label, name, model, settings, tab, env=(), kind=None):
    """A new launch record. Nothing outside the caller's record changes."""
    kind = kind or config.settings["agent_kind"]
    if kind not in config.KINDS:
        raise LaunchFailure("refused", f"agent kind {kind!r} is not one of {', '.join(config.KINDS)}")
    if not AGENT_NAME.fullmatch(name):
        raise LaunchFailure("refused", f"agent name {name!r} is not [a-z][a-z0-9_-]{{0,31}}")
    # git's own rule, run locally: a pure check, so not through the run() seam.
    if subprocess.run(["git", "check-ref-format", "--branch", branch], capture_output=True, check=False).returncode:
        raise LaunchFailure("refused", f"{branch!r} is not a valid branch name")
    if subprocess.run(["git", "check-ref-format", "--branch", base], capture_output=True, check=False).returncode:
        raise LaunchFailure("refused", f"{base!r} is not a valid base branch name")
    return {"owner": owner, "repo": repo, "clone": str(clone), "branch": branch,
            "base": base, "path": worktree_path(clone, branch), "planned": worktree_path(clone, branch), "label": label, "name": name, "model": model,
            "settings": str(settings), "tab": tab, "env": list(env), "step": None, "workspace": None,
            "pane": None, "prompt": None, "evidence": [], "multiplexer": config.settings["multiplexer"],
            "kind": kind}


def note(rec, what):
    rec["evidence"] = (rec.get("evidence") or [])[-19:] + [f"{time.strftime('%Y-%m-%dT%H:%M:%S')} "
                                                           + " ".join(str(what).split())[:300]]


def pull_requests(repo, branch):
    """Open or merged pull requests from the branch: work a relaunch must not run over."""
    return [pr["url"] for pr in pulls.of_branch(repo, branch) if pr.get("state") in ("OPEN", "MERGED")]


@contextlib.contextmanager
def launch_lock(directory, wait=0):
    """One launch or recover of a record at a time; a second one is refused, never queued. Re-entrant in one thread:
    a step that holds it can call code that takes it again. wait: seconds to try again, every 0.2 s, while another
    process holds it."""
    key = (str(Path(directory).resolve()), threading.get_ident())
    if key in HELD:
        HELD[key] += 1
        try:
            yield
        finally:
            HELD[key] -= 1
            if not HELD[key]:
                del HELD[key]
        return
    Path(directory).mkdir(parents=True, exist_ok=True)
    with open(Path(directory) / "launch.lock", "w") as lock:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise LaunchFailure("busy", "another launch or recover of this card is running") from None
                time.sleep(0.2)
        HELD[key] = 1
        try:
            yield
        finally:
            del HELD[key]


def holds(directory):
    """Whether this thread holds the launch lock of directory."""
    return (str(Path(directory).resolve()), threading.get_ident()) in HELD


# How Claude Code hands a long paste to UserPromptSubmit (sessions 43300d37, dae8bcbc): this exact shape only.
PASTED = re.compile(r'\n\n<pasted_content id="([0-9a-f]+)">\n(?P<inner>.*)\n</pasted_content id="\1">\n', re.S)
# How `hc send` typed a prompt sent from inside an hc terminal (seen 2026-11-29 in a Codex pane): muster no longer
# types, but a person's or an old session's text can still carry it.
HC_SENT = re.compile(r'<hc from="[^"]*">(?P<inner>.*)</hc>', re.S)


def prompt_seen(directory, payload, at=None):
    """A UserPromptSubmit hook's evidence that a prompt reached Claude: its sha256, kept beside the record,
    and for a prompt Claude wrapped as a paste, hc wrapped as sent from a terminal, or both, the sha256 of the text
    inside the wrappers as `inner`."""
    if not isinstance(payload, dict) or not isinstance(payload.get("prompt"), str):
        return
    record = {"sha256": hashlib.sha256(payload["prompt"].encode()).hexdigest()}
    inner = payload["prompt"]
    for wrapper in (PASTED, HC_SENT):  # outermost first: Claude wraps what hc already wrapped
        wrapped = wrapper.fullmatch(inner)
        if wrapped:
            inner = wrapped.group("inner")
    if inner != payload["prompt"]:
        record["inner"] = hashlib.sha256(inner.encode()).hexdigest()
    append_receipt(directory, record, payload, at)


def valid_session(session):
    return isinstance(session, str) and bool(session) and session != "unknown"


def session_ended(directory, payload, at=None):
    if valid_session(payload.get("session_id")):
        append_receipt(directory, {"ended": True}, payload, at)


def append_receipt(directory, record, payload, at):
    path = Path(directory) / "prompt-seen.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab+") as out:
        out.seek(0, os.SEEK_END)
        if out.tell():
            out.seek(-1, os.SEEK_END)
            torn = out.read(1) != b"\n"  # a crash mid-append: start a fresh line, never glue onto it
        else:
            torn = False
        out.write(("\n" if torn else "").encode() + json.dumps({**record, "at": time.time() if at is None else at,
                                                                     "session": payload.get("session_id")}).encode() + b"\n")


def seen(directory, sha, since=0, session=None):
    from . import events  # lazy: events imports launcher at the top of the module
    if events.drain(directory) is False and session is not None:
        return False  # a pending file could end this session before the receipt
    return seen_at(directory, sha, since, session) is not None


def session_events(directory, since):
    """Prompt receipts and native session ends at or after since."""
    path = Path(directory) / "prompt-seen.jsonl"
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        try:
            record = json.loads(line)
            if record.get("at", 0) >= since:
                yield record
        except (ValueError, AttributeError, TypeError):  # a torn or malformed line is no evidence
            continue


def receipts(directory, sha, since):
    return (record for record in session_events(directory, since)
            if sha and sha in (record.get("sha256"), record.get("inner")))


def ended_at(directory, session, since):
    return min((r.get("at", 0) for r in session_events(directory, since)
                if r.get("ended") and r.get("session") == session), default=None)


def seen_at(directory, sha, since=0, session=None):
    """When the hook first saw this prompt at or after since, in session if specified."""
    if session is None:
        return next((r.get("at", 0) for r in receipts(directory, sha, since)), None)
    seen, ended = None, None
    for record in session_events(directory, since):
        if record.get("session") != session:
            continue
        at = record.get("at", 0)
        if record.get("ended"):
            ended = at if ended is None else min(ended, at)
        elif sha and sha in (record.get("sha256"), record.get("inner")):
            seen = at if seen is None else min(seen, at)
    return seen if seen is not None and (ended is None or seen < ended) else None


def first_prompt_session(directory, launch, *, missing=None):
    """Provider identity from the exact first prompt; missing distinguishes absent from invalid evidence."""
    prompt = launch.get("prompt") or {}
    if not prompt.get("at") or not launch.get("sha256"):
        return None
    records = list(session_events(directory, prompt["at"]))
    sessions = set()
    first_at = None
    for record in records:
        if launch["sha256"] not in (record.get("sha256"), record.get("inner")):
            continue
        session = record.get("session")
        if not valid_session(session):
            return None
        sessions.add(session)
        if first_at is None or record["at"] < first_at:
            first_at = record["at"]
    if len(sessions) > 1:
        return None
    session = next(iter(sessions), None)
    if launch.get("startup_file"):
        known = prompt.get("session") or session
        # Hook records can arrive out of order. Only strictly later input can be a follow-up.
        if known and (ended_at(directory, known, 0) is not None or any(
                record.get("session") == known and record.get("sha256")
                and launch["sha256"] not in (record.get("sha256"), record.get("inner"))
                and (first_at is None or record["at"] <= first_at)
                for record in records)):
            return None
    if session is None:
        return missing
    if ended_at(directory, session, 0 if launch.get("startup_file") else prompt["at"]) is not None:
        return None
    if launch.get("startup_file"):
        if prompt.get("session") and session != prompt["session"]:
            return None
        # A sibling may have its own receipt in the same run; it cannot own this reference too.
        try:
            run = json.loads((Path(directory) / "run.json").read_text())
        except FileNotFoundError:
            run = {}
        pipeline = run.get("pipeline_state") or {}
        for other in [*pipeline.get("sessions", []), pipeline.get("orchestrator") or {}]:
            if other.get("settings") == launch.get("settings"):
                continue
            if session == (other.get("prompt") or {}).get("session") or any(
                    r.get("session") == session for r in receipts(directory, other.get("sha256"),
                                                                  (other.get("prompt") or {}).get("at") or 0)):
                return None
    return session


def thread_of(directory, launch):
    """The thread a message to an engine-started Codex goes to, read at send time: the newest live session among the
    run's prompt receipts since the launch's first prompt (a person's /new and a typed prompt make a new thread in the same
    screen), else the first prompt's own session. Sessions another launch of this run took as its first prompt are
    skipped. ponytail: a sibling's later thread in the same run is not told apart (the receipts name no launch); its id
    is no thread of this launch's server, which is the client's only route. A launch id in the hook command is the
    upgrade."""
    prompt = launch.get("prompt") or {}
    first = prompt.get("session")
    if not first or not prompt.get("at"):
        return first
    try:
        run = json.loads((Path(directory) / "run.json").read_text())
    except (FileNotFoundError, ValueError):
        run = {}
    pipeline = run.get("pipeline_state") or {}
    siblings = [other for other in [run.get("launch") or {}, *pipeline.get("sessions", []), pipeline.get("orchestrator") or {}]
                if other.get("settings") != launch.get("settings")]
    others = {(other.get("prompt") or {}).get("session") for other in siblings}
    briefs = {other.get("sha256") for other in siblings} - {None, launch.get("sha256")}
    live = []
    for record in session_events(directory, prompt["at"]):
        session = record.get("session")
        if briefs & {record.get("sha256"), record.get("inner")}:
            others.add(session)  # a sibling still starting: its receipt is here before its record names the session
        if not valid_session(session) or session in others:
            continue
        live = [s for s in live if s != session] + ([] if record.get("ended") else [session])
    return live[-1] if live else first


def owner_of(path):
    git_dir = Path(core.run(["git", "-C", path, "rev-parse", "--absolute-git-dir"]).strip())
    marker = git_dir / OWNER_FILE
    return git_dir, (json.loads(marker.read_text()) if marker.is_file() else None)


def take_worktree(rec, save, known):
    """The record's checkout, made or adopted. Raises LaunchFailure("refused") for anything not ours."""
    multiplexer = multiplexers.of(rec)
    rec["phase"] = "worktree"
    clone, branch, base = rec["clone"], rec["branch"], rec["base"]
    listing = multiplexer.worktrees(clone)
    here = next((w for w in listing if w.get("path") == rec["path"]), None)
    other = next((w for w in listing if w.get("branch") == branch and w.get("path") != rec["path"]), None)
    if other:
        # The branch is checked out elsewhere (an earlier launch's default path): judged below like any checkout.
        note(rec, f"branch {branch} is already checked out at {other['path']}")
        rec["path"], here = other["path"], other
    if here is None:
        if Path(rec["path"]).exists():
            raise LaunchFailure("refused", f"{rec['path']} exists but is not a worktree of {clone}; move it away")
        core.run(["git", "-C", clone, "fetch", "origin", base])
        tip = core.run(["git", "-C", clone, "rev-parse", f"origin/{base}"]).strip()
        try:
            head = core.run(["git", "-C", clone, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"]).strip()
        except core.CommandError:
            head = None
        if head:
            ahead = int(core.run(["git", "-C", clone, "rev-list", "--count", f"origin/{base}..refs/heads/{branch}"]).strip())
            if ahead and not rec.get("adopt"):
                raise LaunchFailure("refused", f"branch {branch} already exists with {ahead} commits not on origin/{base} "
                                               f"and no worktree. Check `git log origin/{base}..{branch}`, then recover "
                                               f"with --adopt to work on it as is")
            if ahead:
                rec["reused"] = {"commits": ahead, "uncommitted": 0}
            elif head != tip:
                # No commit of its own, so nothing is lost: fast-forward it, refused by git if it moved meanwhile.
                core.run(["git", "-C", clone, "update-ref", f"refs/heads/{branch}", tip, head])
                note(rec, f"branch {branch} had no commits of its own; fast-forwarded {head[:12]} -> {tip[:12]}")
        rec["step"] = "worktree"
        save(rec)
        made = multiplexer.create_worktree(clone, branch, base, rec["path"], rec["label"])
        rec["workspace"] = made["workspace"]
        if made["path"] != rec["path"]:
            # ponytail: a crash before the save below leaves planned at the old path, so recovery asks for --adopt.
            note(rec, f"the multiplexer put the checkout at {made['path']}")
            rec["path"] = rec["planned"] = made["path"]
        git_dir, _ = owner_of(made["path"])
        core.save_json(git_dir / OWNER_FILE, {"owner": rec["owner"], "branch": branch})
        save(rec)
        return git_dir
    git_dir, owner = owner_of(rec["path"])
    current = core.run(["git", "-C", rec["path"], "rev-parse", "--abbrev-ref", "HEAD"]).strip()
    if here.get("branch") != branch or current != branch:
        raise LaunchFailure("refused", f"{rec['path']} is on {current}, not {branch}")
    ours = owner and owner.get("owner") == rec["owner"]
    # A create that crashed before its marker: the path was planned and its intent saved before create.
    ours = ours or (owner is None and rec["path"] == rec["planned"] and rec.get("step") == "worktree"
                    and not rec.get("workspace"))
    if not ours:
        if multiplexer.NAME == "orca" and rec.get("workspace") and here.get("open_workspace_id") != rec["workspace"]:
            raise LaunchFailure("refused", "Orca checkout identity changed")
        prior = None if owner else (known(git_dir) if known else None)
        if not (rec.get("adopt") or prior):
            whose = f"launch {owner.get('owner')}" if owner else "no launcher record"
            raise LaunchFailure("refused", f"{rec['path']} belongs to {whose}. Check it, then recover with --adopt "
                                           f"to reuse it")
        workspace = here.get("open_workspace_id")
        if workspace:
            busy = [p["pane_id"] for p in multiplexer.panes(workspace) if p.get("agent") and p["pane_id"] != rec.get("pane")]
            if busy:
                raise LaunchFailure("refused", f"{rec['path']} has a live agent in pane {busy[0]}; it is not free to reuse")
        dirty = core.run(["git", "-C", rec["path"], "status", "--porcelain", "--untracked-files=all"]).splitlines()
        ahead = int(core.run(["git", "-C", rec["path"], "rev-list", "--count", f"origin/{rec['base']}..HEAD"]).strip())
        rec["reused"] = {"commits": ahead, "uncommitted": len(dirty)}
        note(rec, f"adopted {rec['path']} from {owner or prior or 'a person (--adopt)'}: {ahead} commits, "
                  f"{len(dirty)} uncommitted or untracked files kept")
        core.save_json(git_dir / OWNER_FILE, {"owner": rec["owner"], "branch": branch, "previous": owner or prior})
    workspace = here.get("open_workspace_id")
    if not workspace:
        rec["step"] = "worktree"
        save(rec)
        workspace = multiplexer.open_worktree(rec["clone"], rec["path"], rec["label"])
    if workspace != rec.get("workspace"):
        if multiplexer.NAME == "orca" and rec.get("workspace"):
            if not multiplexer.re_registered(rec["workspace"], workspace, clone=clone, branch=branch,
                                             owner=rec["owner"], pane=rec.get("pane")):
                raise LaunchFailure("refused", "Orca checkout identity changed")
        else:
            rec["pane"] = None
        rec["workspace"] = workspace
    save(rec)
    return git_dir


def take_pane(rec, save, env):
    multiplexer = multiplexers.of(rec)
    rec["phase"] = "tab"
    if rec.get("pane"):
        pane = multiplexer.pane(rec["pane"])
        if pane and pane.get("workspace_id") == rec["workspace"]:
            if multiplexer.NAME == "orca":
                row = multiplexer.live(rec["pane"])
                original = rec.get("terminal") or (rec.get("prompt") or {}).get("terminal")
                if (original or rec["pane"].startswith("orca:")) and not multiplexer.same_incarnation(
                        original, multiplexer.terminal_identity(row)):
                    raise LaunchFailure("refused", f"Orca terminal for {rec['pane']} changed or has no saved incarnation")
            if multiplexer.NAME == "herdr-core":  # labels a terminal made while no window was up into its space
                multiplexer.open_tab(rec["workspace"], rec["path"], rec["tab"], env, rec["name"])
            return
        if multiplexer.NAME == "orca":
            raise LaunchFailure("refused", f"recorded pane {rec['pane']} is gone; check it before recovering")
        note(rec, f"recorded pane {rec['pane']} is gone; opening a new tab")
        rec["pane"] = None
    agent = (multiplexer.agent(rec["name"], workspace=rec["workspace"]) if multiplexer.NAME == "orca"
             else multiplexer.agent(rec["name"]))
    if agent:
        if agent.get("workspace_id") != rec["workspace"]:
            raise LaunchFailure("refused", f"agent name {rec['name']} already runs in pane {agent.get('pane_id')}, "
                                           f"outside this launch's workspace {rec['workspace']}")
        rec["pane"] = agent["pane_id"]
        if multiplexer.NAME == "orca":
            rec["terminal"] = agent["terminal"]
        note(rec, f"adopted live agent {rec['name']} in pane {rec['pane']}")
        save(rec)
        return
    rec["step"] = "tab"
    save(rec)
    # ponytail: a crash between this create and the save below leaves one empty shell tab behind (none on herdr-core and
    # herdr: open_tab makes no pane there, start_agent does).
    # A fresh shell tab, not the layout's own claude pane: its start races any scripted exit.
    creation = {}
    options = {"creation": creation} if multiplexer.NAME == "orca" else {}
    rec["pane"] = multiplexer.open_tab(rec["workspace"], rec["path"], rec["tab"], env, rec["name"], **options)
    if multiplexer.NAME == "orca":
        if creation:
            rec["terminal"] = multiplexer.terminal_identity(creation)
        observed = multiplexer.terminal_identity(multiplexer.live(rec["pane"]))
        if creation and not multiplexer.same_incarnation(rec["terminal"], observed):
            raise LaunchFailure("refused", f"Orca terminal for {rec['pane']} changed during creation")
        rec["terminal"] = observed
    save(rec)
    return creation or None


def tmux_mode(rec):
    return "role" if rec.get("tools") is not None else "plain"


def tmux_proven(rec):
    """Whether the record's own multiplexer (one of DIRECT) has live proof of this start."""
    return multiplexers.get(multiplexers.of(rec).NAME).proven(core.kind_of(rec), tmux_mode(rec))


def rex_server(multiplexer, session):
    """The Rex server of a new launch, cleared of what ended agents left. Rex takes a second session of one label, where
    tmux refuses it, so a session that this run still has there is refused here."""
    server = multiplexer.endpoint(autostart=True)
    multiplexer.sweep(server)
    if session in multiplexer.sessions(server).values():
        raise LaunchFailure("refused", f"the rex session {session} of this run is already there: close it, then launch again")
    return server


def take_tmux(rec, save, hook, env):
    """The agent as the pane's own process. On a proven route its start argument is the brief: nothing is typed, so no
    dialog can take it as an answer."""
    multiplexer = multiplexers.of(rec)
    name, on_rex = multiplexer.NAME, multiplexer.NAME == "rex"
    if rec.get("pane"):
        row = multiplexer.recover_direct(rec)
        identity = {**multiplexer.terminal_identity(row), "pane": rec["pane"]}
        if rec.get("identity") and rec["identity"] != identity:
            raise LaunchFailure("refused", f"the recorded {name} identity changed")
        if not rec.get("identity"):
            rec["identity"] = identity
            save(rec)
        return
    if rec.get(f"{name}_intent"):
        intent = rec[f"{name}_intent"]
        session = intent.get("session", "")
        if re.fullmatch(r"muster-[a-f0-9]+", session):
            expected = Path(rec["settings"]).parent / f"muster-{name}-env-{session.removeprefix('muster-')}"
            if intent.get("env_file") == str(expected):
                try:
                    info = expected.lstat()
                    if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600:
                        expected.unlink()
                except FileNotFoundError:
                    pass
        multiplexer.recover_direct(rec)
    session = "muster-" + hashlib.sha256(f"{rec['owner']}\0{rec['name']}".encode()).hexdigest()
    env_path = str(Path(rec["settings"]).parent / f"muster-{name}-env-{session.removeprefix('muster-')}")
    server = rex_server(multiplexer, session) if on_rex else multiplexer.socket_path()
    rec[f"{name}_intent"] = {"session": session, "server" if on_rex else "socket": server, "env_file": env_path}
    rec["step"] = "agent"
    brief = []
    if tmux_proven(rec):
        brief = ["--", rec["text"]]  # every kind's command, a role's wrapper too, passes it on to the agent
        rec["prompt"] = {"state": "sending", "at": time.time(), "initial": True}  # saved first: a crash now may have sent it
    save(rec)
    argv = agent_argv(rec, save, hook)
    inherited = ({name: os.environ[name] for name in multiplexers.BASICS if name in os.environ}
                 if rec.get("tools") is not None else dict(os.environ))
    own = "e.update({k:os.environ[k] for k in ('TMUX','TMUX_PANE') if k in os.environ}); "  # the new pane's address
    if on_rex:
        inherited = {key: value for key, value in inherited.items() if not key.startswith("REX_")}
        own = ("e.update({k:os.environ[k] for k in ('REX_BLOCK','REX_BIN_DIR','REX_SERVER') if k in os.environ}); "
               f"e.setdefault('REX_SERVER',{server!r}); ")
    inherited.update(pair.split("=", 1) for pair in env)
    fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as file:
            json.dump([inherited, brief], file)  # the brief too: tmux refuses a command over about 16 KB
        script = ("import json,os,sys; p=sys.argv[1]; f=open(p); e,b=json.load(f); f.close(); "
                  "os.unlink(p); "
                  + (own if rec.get("tools") is None else "")
                  + "os.execvpe(sys.argv[2],sys.argv[2:]+b,e)")
        pane_id = multiplexer.launch_direct(server, rec["path"],
                                            [sys.executable, "-c", script, env_path, *argv],
                                            session=session, name=rec["name"])
        row = multiplexer.observe(server, pane_id)
        if (not row or not (multiplexer.here(row, rec["path"]) if on_rex else row["workspace_id"] == rec["path"])
                or row["name"] != rec["name"]):
            raise LaunchFailure("refused", f"{name} launch identity could not be verified")
        multiplexer.verify_origin(row)
        rec["pane"] = multiplexer.key(row)
        rec["terminal"] = multiplexer.terminal_identity(row)
        if brief:
            rec["prompt"]["terminal"] = rec["terminal"]
        save(rec)
        deadline = time.monotonic() + 5
        while os.path.exists(env_path) and time.monotonic() < deadline:
            time.sleep(0.01)
        if os.path.exists(env_path):
            raise LaunchFailure("refused", f"{name} launch did not consume its environment")
    finally:
        try:
            os.unlink(env_path)
        except FileNotFoundError:
            pass
    lost = "delivery-unknown" if brief else "refused"  # the brief went with the start, so the agent may work on it
    deadline = time.monotonic() + (35 if core.kind_of(rec) == "codex" else 5)  # codex.start waits up to 30 s for its server
    while time.monotonic() < deadline:
        try:
            agent = multiplexer.agent(rec["pane"], startup=True)
            row = None
            if agent and agent.get("agent") == core.kind_of(rec):
                check_agent(rec, agent)
                row = multiplexer.recover_direct(rec)
        except multiplexers.NotReady:
            raise LaunchFailure(lost, f"the {name} pane changed during startup") from None
        except multiplexers.Unknown:
            row = None  # a starting agent's short-lived children can hide its ownership for a moment
        if row:
            rec["identity"] = {**multiplexer.terminal_identity(row), "pane": rec["pane"]}
            save(rec)
            return
        time.sleep(0.05)
    raise LaunchFailure(lost, f"cannot prove the launched {name} agent's identity")


def is_ours(agent, rec):
    """The multiplexer's agent dict (herdr's shape) is this record's: its kind, its name, in its checkout."""
    if agent.get("agent") != core.kind_of(rec) or agent.get("name") != rec["name"]:
        return False
    where, path = agent.get("foreground_cwd") or agent.get("cwd") or "", rec["path"]
    if where and rec.get("multiplexer") == "rex":  # Rex reports a folder with its links resolved
        where, path = os.path.realpath(where), os.path.realpath(path)
    return where == path or where.startswith(path + "/")


def check_agent(rec, agent):
    if is_ours(agent, rec):
        return
    kind = core.kind_of(rec)
    if agent.get("agent") != kind or agent.get("name") != rec["name"]:
        raise LaunchFailure("refused", f"pane {rec['pane']} runs {agent.get('agent')} named {agent.get('name')}, "
                                       f"not {kind} named {rec['name']}")
    cwd = agent.get("foreground_cwd") or agent.get("cwd") or ""
    raise LaunchFailure("refused", f"agent {rec['name']} runs in {cwd}, not in {rec['path']}")


def agent_argv(rec, save, hook):
    """The argv that starts the launch's agent: its adapter's command; for Codex, the one-pane start line with its own
    server (codex.start), on a socket made once per launch and kept in the record beside inbox and outbox."""
    kind = core.kind_of(rec)
    args = (rec["model"], hook, rec["settings"], rec.get("tools"))
    if kind != "codex":
        return core.adapter(kind).command(*args, cwd=rec["path"])
    from . import codex, relay, stopping  # lazy, as stopping is everywhere here

    if not (rec.get("codex") or {}).get("socket"):
        digest = hashlib.sha256(os.path.realpath(rec["settings"]).encode()).hexdigest()[:16]
        rec["codex"] = {"socket": str(relay.sockets() / f"codex-{digest}.sock")}  # a socket path: at most 104 bytes
        save(rec)
    else:  # a second start of this launch: end the server the first one left, and forget it so bind_codex names the new one
        ended, deadline = stopping.end_codex_server(rec), time.monotonic() + 5
        while ended and ended in multiplexers.processes() and time.monotonic() < deadline:
            time.sleep(0.1)  # it removes the link at that path as it ends, which must not be the new server's
        rec["codex"] = {"socket": rec["codex"]["socket"]}
        save(rec)
    return codex.start(*args, cwd=rec["path"], socket=rec["codex"]["socket"],
                       log=str(Path(rec["settings"]).with_suffix(".codex.log")))


def codex_listener(path):
    """(pid, start text) of the process listening at path when it is the Codex screen's own server
    (multiplexers.codex_server_child) listening at exactly that path; None otherwise."""
    from . import relay, track

    try:
        pid = relay.server_pid(path)
    except OSError:
        return None
    table = multiplexers.processes()
    if pid not in table or not multiplexers.codex_server_child(pid, table) or table[pid][1].split()[-1] != f"unix://{path}":
        return None
    started = track.start_time(pid)
    return (pid, started) if started else None


def bind_codex(rec, save):
    """Once a Codex launch's screen runs (ensure calls it just before send_prompt, on every path): the pid and start text
    of the server at its socket, saved in rec["codex"], so the client's address names that incarnation. A saved one is
    kept: a new server at the path is another agent."""
    server = rec.get("codex") or {}
    if core.kind_of(rec) != "codex" or not server.get("socket") or server.get("pid"):
        return
    found = codex_listener(server["socket"])
    if not found:
        lost = "delivery-unknown" if (rec.get("prompt") or {}).get("initial") else "readiness"
        raise LaunchFailure(lost, f"cannot prove the Codex server of pane {rec['pane']}")
    rec["codex"] = {**server, "pid": found[0], "started": found[1]}
    save(rec)


def forget_codex_start(rec, save):
    """A Codex start that failed with no Codex under the pane: its brief reached no turn, so the prompt goes and a
    server it left is ended (stopping.end_codex_server), and the launch can be tried again. While anything but a server
    names the socket (a screen, or the start line still waiting), or a receipt says that the brief did reach a turn before
    the screen ended, the prompt stays and nothing is sent again."""
    from . import events, stopping

    socket = (rec.get("codex") or {}).get("socket")
    if core.kind_of(rec) != "codex" or not (rec.get("prompt") or {}).get("initial") or not socket:
        return
    if any(f"unix://{socket}" in command and not multiplexers.codex_server(command)
           for _, command in multiplexers.processes().values()):
        return
    directory = Path(rec["settings"]).parent  # the run folder
    if events.drain(directory) is False or first_prompt_session(directory, rec, missing=False) is not False:
        return
    rec.pop("prompt")
    save(rec)
    stopping.end_codex_server(rec)


def take_agent(rec, save, hook, env, creation=None):
    """The agent in the pane, ready for its first prompt: started here with no task, or adopted."""
    from . import stopping

    multiplexer = multiplexers.of(rec)
    kind = core.kind_of(rec)
    adapter = core.adapter(kind)
    rec["phase"] = "agent"
    options = {"creation": creation} if creation else {}
    agent = multiplexer.agent(rec["pane"], **options)
    if multiplexer.NAME in DIRECT and agent is None:
        raise LaunchFailure("refused", f"cannot prove the original {multiplexer.NAME} agent is running")
    # herdr names its agent in start_agent's wait, whatever name it had; start_agent keeps or refuses the pane by the
    # ownership rule.
    started = (agent is None or agent.get("startup_dialog", False)
               or multiplexer.NAME == "herdr" and agent.get("name") != rec["name"])
    wrapped_herdr = multiplexer.NAME == "herdr" and multiplexer.wrapped_role(rec)
    if wrapped_herdr:
        if rec.get("identity") and stopping.same_session(rec, rec["identity"]) is not True:
            raise LaunchFailure("readiness", f"cannot prove original wrapped agent ownership of {rec['pane']}")
        if agent and not rec.get("identity") and not rec.get("role_shell"):
            raise LaunchFailure("readiness", f"cannot prove original wrapped agent ownership of {rec['pane']}")
        started = not rec.get("identity")
    if started:
        # herdr-core: the pane IS the terminal's name, so a second lookup by name can only find this pane's own agent,
        # one reading later; start_agent waits on it.
        elsewhere = (multiplexer.agent(rec["name"], workspace=rec["workspace"], **options) if multiplexer.NAME == "orca"
                     else multiplexer.agent(rec["name"])) if agent is None and multiplexer.NAME != "herdr-core" else None
        if elsewhere:
            raise LaunchFailure("refused", f"agent name {rec['name']} already runs in pane {elsewhere.get('pane_id')}")
        rec["step"] = "agent"
        save(rec)
        stopping.check(rec["owner"])
        if multiplexer.NAME == "orca":
            options["expected_terminal"] = rec.get("terminal") or (rec.get("prompt") or {}).get("terminal")
        if multiplexer.NAME == "herdr-core":
            options.update(workspace=rec["workspace"], path=rec["path"])  # its start makes the terminal with the agent
        if multiplexer.NAME == "herdr":  # its start makes the pane with the agent and records it before any wait
            def save_pane(pane):
                rec["pane"] = pane
                save(rec)
            options.update(workspace=rec["workspace"], path=rec["path"], tab=rec["tab"], save_pane=save_pane)
        if wrapped_herdr:
            def save_shell(proof):
                rec["role_shell"] = proof
                save(rec)
            options.update(shell=rec.get("role_shell"), save_shell=save_shell)
        argv = agent_argv(rec, save, hook)
        if kind == "codex":  # the brief is the start argument (design stage 4): the client needs the thread a hook names
            rec["prompt"] = {"state": "sending", "at": time.time(), "initial": True}  # saved first: a crash may have sent it
            save(rec)
            argv = [*argv, "--", rec["text"]]
        try:
            started_identity = multiplexer.start_agent(rec["name"], kind, rec["pane"], argv, env,
                             clean=rec.get("tools") is not None, **options)
        except core.CommandError as error:
            started_identity = None
            note(rec, f"agent start: {error}")
            save(rec)
            agent = multiplexer.agent(rec["pane"])
            if agent is None:
                forget_codex_start(rec, save)
                raise LaunchFailure("start", f"{adapter.NAME} did not start in pane {rec['pane']}: "
                                                 f"{' '.join(str(error).split())}") from None
        else:
            agent = multiplexer.agent(rec["pane"])
            if agent is None:
                forget_codex_start(rec, save)
                raise LaunchFailure("start", f"{multiplexer.NAME} reported a start but shows no agent in pane {rec['pane']}")
    else:
        note(rec, f"adopted the agent already in pane {rec['pane']} ({agent.get('agent_status')})")
    check_agent(rec, agent)
    if multiplexer.NAME == "orca":
        row = multiplexer.live(rec["pane"])
        if (not multiplexer.same_incarnation(rec.get("terminal"), multiplexer.terminal_identity(row))
                or not multiplexer.owned_agent(row, kind)):
            raise LaunchFailure("readiness", f"cannot prove agent ownership of {rec['pane']}")
    if started:
        rec["identity"] = stopping.session_identity(rec)
        if wrapped_herdr and (not started_identity or rec["identity"] != started_identity):
            rec.pop("identity", None)
            raise LaunchFailure("readiness", f"cannot prove wrapped agent ownership of {rec['pane']}")
        save(rec)
    status = agent.get("agent_status")
    if status in READY or (rec.get("prompt") or {}).get("initial"):
        return agent  # tmux shows no status, Rex may; the brief went with the start, so send_prompt only reads its receipt
    if status == "blocked":
        raise LaunchFailure("readiness", agent.get("reason") or
                            f"{adapter.NAME} in pane {rec['pane']} shows a dialog before its first prompt. "
                            f"Answer it in the pane, then recover")
    raise LaunchFailure("busy", f"{adapter.NAME} in pane {rec['pane']} is {status}, not ready, and this launch has not sent "
                                f"its prompt. Check the pane, then recover")


def delivered(rec, directory, *, waiting=False):
    """Delivered state, None for unusable evidence, or False for an absent receipt during a wait."""
    from . import events, stopping

    multiplexer = multiplexers.of(rec)
    if rec["prompt"].get("initial") and multiplexer.NAME not in DIRECT:  # the brief went with the start (Codex)
        agent = multiplexer.agent(rec["pane"])
        if not agent or not is_ours(agent, rec):
            return None
        if events.drain(directory) is False:
            return False if waiting else None
        session = first_prompt_session(directory, rec, missing=False if waiting else None)
        if not session:
            return session
        rec["prompt"]["session"] = session  # the thread the client's address names
        return "working"
    if multiplexer.NAME in DIRECT:
        if not tmux_proven(rec):
            return None
        absent = False if waiting else None
        try:
            agent = multiplexer.agent(rec["pane"])
        except multiplexers.Unknown:  # a child process can hide the agent for a moment; nothing is typed, so look again
            return absent
        original = rec["prompt"].get("terminal")
        if (not original or not agent or not is_ours(agent, rec)
                or not multiplexer.same_incarnation(rec.get("terminal"), original)
                or not multiplexer.same_incarnation(original, agent.get("terminal"))):
            return None
        if events.drain(directory) is False:
            return absent
        session = first_prompt_session(directory, rec, missing=absent)
        if not session:
            return session
        rec["prompt"]["session"] = session
        return "working"
    agent = multiplexer.agent(rec["pane"])
    if multiplexer.NAME == "herdr" and multiplexer.wrapped_role(rec) and stopping.same_session(rec, rec.get("identity")) is not True:
        return None
    status = agent.get("agent_status") if agent else None
    if rec["prompt"].get("terminal") and not multiplexers.of(rec).same_incarnation(
            rec["prompt"]["terminal"], (agent or {}).get("terminal")):
        # An unbound hook receipt can belong to the replacement session, so it cannot settle the old attempt.
        return None
    if rec.get("startup_file"):
        if (not agent or not is_ours(agent, rec)
                or not multiplexer.same_incarnation(rec.get("terminal"), rec["prompt"].get("terminal"))):
            return None
        if waiting:
            row = multiplexer.live(rec["pane"])
            if (status == "blocked" or not multiplexer.same_incarnation(rec["prompt"]["terminal"], multiplexer.terminal_identity(row))
                    or not multiplexer.owned_agent(row, core.kind_of(rec))):
                return None
        if events.drain(directory) is False:
            return None  # a pending event could end the matching session
        session = first_prompt_session(directory, rec, missing=False) if waiting else first_prompt_session(directory, rec)
        if not session:
            return session
        rec["prompt"]["session"] = session
        return "done" if status in READY else status if status in ("working", "blocked") else None
    if status in ("working", "blocked"):
        return status
    completion = agent.get("completion_seq") if agent else None
    if completion is not None and completion > (rec["prompt"].get("seq") or 0):
        return "done"  # a turn finished after the send without herdr seeing it work (agent-automation.mdx)
    if seen(directory, rec["sha256"], since=rec["prompt"].get("at") or 0):
        return "done" if status in READY else "working"
    return False if waiting else None


receipt_clock, receipt_sleep = time.monotonic, time.sleep
INBOX_WAIT = 120  # seconds for a new agent of a kind with an inbox to open it


def wait_for_receipt(rec, directory, deadline):
    """Observe only the remainder of the original submission window; never replay input."""
    from . import stopping

    while receipt_clock() < deadline:
        stopping.check(rec["owner"])
        try:
            with core.limited(deadline=deadline):
                state = delivered(rec, directory, waiting=True)
        except core.CommandError:
            return None
        if state is not False:
            return state if receipt_clock() < deadline else None
        receipt_sleep(min(0.25, max(0, deadline - receipt_clock())))
    return None


def wait_for_inbox(rec, name):
    """Returns once the new agent reads its inbox. A dialog at its start (project trust) holds it back."""
    from . import stopping

    if not rec.get("outbox"):
        raise multiplexers.Refused(f"{name} in pane {rec['pane']} was started without an inbox, so its brief was not sent. "
                                   f"Close the pane, then launch again")
    for _ in range(INBOX_WAIT):  # a second at a time, so Stop ends the wait
        stopping.check(rec["owner"])
        if agent_inbox.ready(rec["outbox"], wait=1):
            return
    raise multiplexers.Refused(f"{name} in pane {rec['pane']} opened no inbox in {INBOX_WAIT} seconds, so its brief was not "
                               f"sent. Look at the pane: answer a dialog there, then recover")


def prompt_by_inbox(rec, directory):
    """The brief as the agent's first message, by its inbox, and the turn it starts."""
    from .multiplexers import orca

    try:
        outcome, detail = agent_inbox.send(rec["inbox"], rec["outbox"], "start", origin="human", text=rec["text"])
    except ValueError as error:  # empty, or too long for the inbox
        raise multiplexers.Refused(f"the brief was not sent: {error}") from None
    if outcome == "refused":
        raise multiplexers.Refused(f"the agent did not take the brief: {core.display(detail)}")
    state = wait_for_receipt(rec, directory, receipt_clock() + orca.SUBMIT_WAIT) if outcome == "ok" else None
    if not state:
        raise core.CommandError("inbox: " + ("taken, but no turn was seen" if outcome == "ok" else detail))
    return state


def send_prompt(rec, save, directory, agent):
    from . import stopping
    from .multiplexers import orca

    name = core.adapter(core.kind_of(rec)).NAME
    multiplexer = multiplexers.of(rec)
    wrapped_herdr = multiplexer.NAME == "herdr" and multiplexer.wrapped_role(rec)
    if wrapped_herdr and stopping.same_session(rec, rec.get("identity")) is not True:
        raise LaunchFailure("readiness", f"cannot prove original wrapped agent ownership of {rec['pane']}")
    rec["phase"] = "prompt"
    if rec.get("startup_file"):
        check_startup(directory, rec)
    prompt = rec.get("prompt") or {}
    if prompt.get("initial"):
        state = wait_for_receipt(rec, directory, receipt_clock() + orca.SUBMIT_WAIT)
        rec["prompt"]["state"] = state or "unknown"
        save(rec)
        if not state:
            raise LaunchFailure("delivery-unknown", f"{name} started in pane {rec['pane']} with its brief, but no receipt "
                                                    f"shows that it took it. Look at the pane: answer a dialog there, "
                                                    f"then recover. Nothing is sent again")
        return state
    if prompt.get("state") in ("sending", "unknown"):
        state = delivered(rec, directory)
        if state:
            rec["prompt"] = {**prompt, "state": state}
            note(rec, f"the earlier send arrived: {state}")
            save(rec)
            return state
        if not rec.get("resend"):
            rec["prompt"] = {**prompt, "state": "unknown"}
            save(rec)
            raise LaunchFailure("delivery-unknown", f"the brief may or may not have reached {name} in pane {rec['pane']}. "
                                                    f"Look at the pane: if it shows no brief, recover with --resend")
        note(rec, "resending: a person chose --resend")
    if multiplexer.NAME in ("orca", *DIRECT):
        original = rec.get("terminal") or prompt.get("terminal")
        if (original or rec["pane"].startswith(("orca:", "tmux:", "rex:"))) and not multiplexer.same_incarnation(
                original, (agent or {}).get("terminal")):
            raise LaunchFailure("refused", f"{multiplexer.NAME} terminal for {rec['pane']} changed or has no saved incarnation")
    rec.pop("resend", None)
    rec["step"] = "prompt"
    by_inbox = core.kind_of(rec) in agent_inbox.KINDS and multiplexer.NAME not in DIRECT
    if not by_inbox:  # stage 3b: no agent takes a typed brief (Codex takes its brief at its start)
        rec["prompt"] = {**prompt, "state": "not-sent"}
        save(rec)
        raise LaunchFailure("refused", f"{name} in pane {rec['pane']} was not started with its brief by this launch, "
                                       f"and a brief is never typed. Close the pane, then launch again")
    # before "sending" is saved: a Stop or a kill in this wait has sent nothing
    try:
        wait_for_inbox(rec, name)
    except multiplexers.Refused as error:
        note(rec, f"agent prompt: {error}")
        # an earlier uncertain send stays uncertain
        rec["prompt"] = prompt if prompt.get("state") in ("sending", "unknown") else {**prompt, "state": "not-sent"}
        save(rec)
        raise LaunchFailure("readiness", str(error)) from None
    rec["prompt"] = {"state": "sending", "at": time.time(), "seq": agent.get("state_change_seq")}
    if rec.get("startup_file") and prompt.get("session"):
        rec["prompt"]["session"] = prompt["session"]
    if multiplexer.NAME in ("orca", *DIRECT):
        rec["prompt"]["terminal"] = agent.get("terminal")
    save(rec)
    stopping.check(rec["owner"])
    try:
        if wrapped_herdr:
            named = multiplexer.agent(rec["name"])
            if (not named or named.get("pane_id") != rec["pane"] or not is_ours(named, rec)
                    or stopping.same_session(rec, rec.get("identity")) is not True):
                raise multiplexers.Refused("herdr: original wrapped agent ownership changed before submission")
        state = prompt_by_inbox(rec, directory)
        if wrapped_herdr and stopping.same_session(rec, rec.get("identity")) is not True:
            raise core.CommandError("herdr: original wrapped agent changed after submission")
    except multiplexers.Refused as error:
        note(rec, f"agent prompt: {error}")
        rec["prompt"] = {**rec["prompt"], "state": "not-sent"}
        save(rec)
        raise LaunchFailure("readiness", str(error)) from None
    except core.CommandError as error:
        note(rec, f"agent prompt: {error}")
        state = delivered(rec, directory)
        if not state:
            rec["prompt"] = {**rec["prompt"], "state": "unknown"}
            save(rec)
            raise LaunchFailure("delivery-unknown", f"{multiplexer.NAME} could not confirm the brief reached {name} in pane "
                                                    f"{rec['pane']} ({' '.join(str(error).split())[:200]}). Look at the "
                                                    f"pane: if it shows no brief, recover with --resend") from None
    rec["prompt"] = {**rec["prompt"], "state": state}
    save(rec)
    return state


def reuse_note(reused):
    return "\n\n" + config.prompt("reused-worktree", commits=reused["commits"], uncommitted=reused["uncommitted"]) + "\n"


def plain_inbox(rec, save, attempted=False):
    """What the kind's env() takes for a plain session of a kind with an inbox: its inbox folders, made once and kept in the record.
    A role's are in its own pairs (adhoc.role_env). attempted: the agent may already run; one whose record names no
    inbox was started without one, and never reads folders made now. With no agent in the pane a new one gets them."""
    if core.kind_of(rec) not in agent_inbox.KINDS or rec.get("tools") is not None:
        return []
    if not rec.get("inbox"):
        if attempted and multiplexers.of(rec).agent(rec["pane"]):
            return []
        inbox, outbox, _ = agent_inbox.paths(rec["settings"], core.kind_of(rec))
        rec.update(inbox=str(inbox), outbox=str(outbox))
        save(rec)
    return [(rec["inbox"], rec["outbox"])]


def ensure(rec, save, directory, prepare, known=None, *, hook):
    """Bring a launch from wherever its record stops to a delivered first prompt. Returns the prompt's state
    (working, blocked or done). Raises LaunchFailure, CommandError or OSError; every step is safe to repeat.

    prepare(rec, git_dir) writes the caller's files and returns the brief; it runs until the prompt is fixed.
    known(git_dir) names an earlier owner this caller accepts for a checkout without our marker, or None.
    hook: the argv every muster hook of this pane runs; the adapter puts it on the agent's command line or in its env
    pairs.
    """
    from . import progress, stopping

    card = rec["owner"]
    stopping.check(card)
    state = (rec.get("prompt") or {}).get("state")
    if state in DELIVERED:
        progress.launched(rec["owner"], directory, rec.get("sha256"), again=True)  # a crash may have come before the first
        return state
    name = multiplexers.of(rec).NAME
    direct = name in DIRECT
    if name == "rex" and not tmux_proven(rec):  # before anything is made
        raise LaunchFailure("refused", f"{name} has no proven start for {core.kind_of(rec)} {tmux_mode(rec)}")
    once = direct or core.kind_of(rec) == "codex"  # the brief went with the start: it is never sent again
    if direct:
        hook = rec.get(f"{name}_hook", hook)
    if once and rec.get("prompt") and rec.pop("resend", None):
        save(rec)  # without the flag, so a later plain recover still reads a late receipt
        raise LaunchFailure("refused", f"{name} cannot send a brief again: close the pane and "
                                       f"launch again")
    attempted = rec.get("step") in ("agent", "prompt", "done") or bool(rec.get("prompt"))
    env = [*rec["env"], *core.adapter(core.kind_of(rec)).env(hook, *plain_inbox(rec, save, attempted))]  # the pane's, then the kind's own
    stopping.check(card)
    git_dir = take_worktree(rec, save, known)
    stopping.check(card)
    if direct:
        creation = None
        text = prepare(rec, git_dir) if not rec.get("text") else None
    else:
        creation = take_pane(rec, save, env)
    stopping.check(card)
    path = None
    if not direct:
        if rec.get("startup_file") or rec.get("startup_sha256"):
            path = check_startup(directory, rec)
            if not attempted and multiplexers.of(rec).agent(
                    rec["pane"], **({"creation": creation} if creation else {})) is not None:
                raise LaunchFailure("refused", "agent already running before startup grant was prepared")
        elif (rec.get("multiplexer") == "orca" and core.kind_of(rec) == "codex"
                and not rec.get("text") and not attempted
                and multiplexers.of(rec).agent(rec["pane"], **({"creation": creation} if creation else {})) is None):
            path = startup_path(directory, rec)
            rec["startup_file"] = str(path)
            check_startup(directory, rec)
            save(rec)
        text = prepare(rec, git_dir)  # rewrites the caller's files (links name the pane) every attempt
    if not rec.get("text"):  # fixed once: a retry sends, and checks evidence against, the same bytes
        envelope = startup_prompt(text + (reuse_note(rec["reused"]) if rec.get("reused") else ""))
        if path is not None:
            rec["startup_sha256"] = publish_startup(path, envelope)
            envelope = startup_reference(path)
        rec["text"] = envelope
        rec["sha256"] = hashlib.sha256(rec["text"].encode()).hexdigest()
        if direct:
            rec[f"{name}_hook"] = hook
        save(rec)
    if path is not None:
        check_startup(directory, rec)
    stopping.check(card)
    if direct:
        take_tmux(rec, save, hook, env)
    stopping.check(card)
    if state in ("sending", "unknown"):
        agent = multiplexers.of(rec).agent(rec["pane"])
        if agent:
            check_agent(rec, agent)
        elif rec.get("resend"):
            agent = take_agent(rec, save, hook, env, creation)
        else:
            then = "close it and launch again" if once else "recover with --resend"  # once: a --resend is refused above
            raise LaunchFailure("delivery-unknown", f"pane {rec['pane']} has no agent, and the brief may have been "
                                                    f"sent before. Look at the pane, then {then}")
    else:
        agent = take_agent(rec, save, hook, env, creation)
    stopping.check(card)
    progress.activity(rec["owner"]).mkdir(parents=True, exist_ok=True)  # a turn can end before send_prompt returns
    stopping.check(card)
    bind_codex(rec, save)
    state = send_prompt(rec, save, directory, agent)
    stopping.check(card)
    rec["step"] = "done"
    save(rec)
    progress.launched(rec["owner"], directory, rec.get("sha256"))
    return state


def recoverable(card):
    """How the run stands, if a recover may relaunch it: active, or blocked by a launch failure.
    A needs_input block is a session that ended after its launch, not a launch to resume."""
    standing = states.standing(card)
    kind = (states.blocked(card) or {}).get("kind")
    if standing == "active" or (standing == "blocked" and kind == "capability"):
        return standing
    raise LaunchFailure("refused", f"run {card} is {standing}" + (f" ({kind})" if standing == "blocked" else "")
                        + "; only a run at work or one blocked by a launch failure is recovered")


def report_failure(card, step, error):
    """Tell the human once, in run.json. A run in launching moves to launch-failed. Another active run is blocked
    (capability: setup trouble). A run already blocked keeps its block with the new text. An ended run, and a card with
    no stored state (an intake record's: its "start failed" record says it), get nothing here."""
    text = trouble(step, error)
    standing = states.standing(card)
    if standing is None:
        return
    if states.name_of(card) == "launching":
        states.move(card, "launch-failed", {"status": "blocked", "kind": "capability", "text": text}, ["set_blocked"])
    elif standing == "active":
        states.block(card, {"kind": "capability", "text": text})
    elif standing == "blocked":
        states.block(card, {**(states.blocked(card) or {"kind": "capability"}), "text": "Recovery failed again. " + text})


def trouble(step, error):
    """A launch failure's words for the human, true to what herdr showed: never "did not start" when an agent exists."""
    detail = " ".join(str(error).split()) or type(error).__name__
    kind = getattr(error, "kind", None)
    if kind == "delivery-unknown":
        return (f"The coding agent started, but its first prompt may not have arrived. Nothing was resent. This is "
                f"setup trouble, not a product decision.\nDetails: {detail}")
    if kind in ("readiness", "busy"):
        return (f"The coding agent did not become ready for its brief (the {step} step). This is setup trouble, not a "
                f"product decision.\nDetails: {detail}")
    if kind == "refused":
        return (f"The launch was refused before the agent got its brief (the {step} step). This is setup trouble, not "
                f"a product decision.\nDetails: {detail}")
    return setup_trouble(step, error)
