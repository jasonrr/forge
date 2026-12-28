"""adhoc: the ad-hoc route. An ad-hoc herdr coding run gets its id before it launches. Its waits, its
session end and a turn end with a finished pull request are written to the run's records.

  launch --cwd <clone> --branch <type>/<name> --title <t> --brief <file> --role coder|debugger [--verify <command>] [--base <branch>] [--model m] [--agent claude|codex|pi|omp]
      [--plan <file> | --design <file> | --bug <file>]   a pipeline run instead of a brief (muster.pipeline)
      [--issue <n>]   the run's pull request closes the issue; --branch may then be left out
      (--base defaults to the repos entry's @base, else origin's default branch, else main)
      the run's id (runs.new_id), then <data dir>/runs/<card>/run.json, then
      launcher.ensure: a trusted herdr worktree, an agent pane (its own
      --settings carry the hooks) started with no task, then its brief as the first prompt (brief.md
      keeps a copy for audit; run.json's "launch" is the resumable record)
  recover <card> [--resend] [--adopt]   resume a failed launch where its record stops
  hook --card <card> <event>            the pane's hooks: save the event to the run's outbox, then deliver it
  flush                                 cron, every minute: deliver every saved event; find missed hooks

A turn end is not success. `stop` finishes the run only when exactly one open or merged, non-draft pull request
from the run's branch (in the run's own repository: never a fork's, muster.pulls) into its base has the worktree's
HEAD as its head and no tracked file is changed; otherwise it pages no one, because a turn also ends while background
work runs. The human is paged when the agent asks (a permission prompt or AskUserQuestion, as in
events), when its session ends unfinished, and when herdr shows it idle for IDLE_AFTER with no
finished pull request (the flush). Unknown (a failed gh or git call) moves nothing: the event
stays in outbox/ and the next hook or flush tries it again.

A role run (--role) is walled by its contract (muster.roles). Its hooks only save events; the flush runs
finish(): a coder's verify command inside the wall, then muster's own commit, push and pull request
(muster.publish); a debugger's two report files. The role itself never holds a login.

Its saved events are delivered by muster.runs, which calls deliver() and reconcile() here.
"""

import contextlib
import fcntl
import hashlib
import json
import re
import shlex
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import (
    agent_inbox,
    bridge,
    claude,
    config,
    core,
    decisions,
    effects,
    events,
    launcher,
    multiplexers,
    orchestrator,
    pi,
    progress,
    publish,
    pulls,
    redact,
    roles,
    runs,
    sandbox,
    sendback,
    states,
    stopping,
    track,
)

IDLE_AFTER = 10 * 60
BRANCH = re.compile(r"(feat|fix|chore|deps)/[a-z0-9][a-z0-9._-]*")
ORIGIN = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
STALLED = "The revision is not finished and its agent has stopped: "  # the text of a wait that a stopped revision opened
IDLE = "The agent has been idle for "  # opens the idle page's text (reconcile)
DESIGN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.md")
MOCKUP_NAME = re.compile(r"[a-z0-9-]+\.(?:html|md)")
# A mockup path as a design names it, whole (a name the run cannot carry too); the text around it ends it.
MOCKUP_PATH = re.compile(r"""(?<![\w/.-])docs/decisions/[A-Za-z0-9][A-Za-z0-9._-]*-mockup/[^\s`"')\]><,#?:;!…—–”’»]+""")


WAITS = ("draft", "behind")  # GitHub can be late to show a push or a ready mark


def verified(run, prs=None):
    """(pull request, None, None) when the run's pull request is its finished result, else (None, code, why): code is
    "no-pr", "many-prs", "wrong-base", "draft", "behind" (the newest commits are not pushed) or "dirty".

    Raises CommandError when git or gh cannot answer: unknown is never success.
    """
    # A role worktree is asked through the git directory recorded at launch, never through its own .git file.
    git = publish.git_of(run)
    head = core.run([*git, "rev-parse", "HEAD"]).strip()
    dirty = core.run([*git, "status", "--porcelain", "--untracked-files=no"]).strip()
    if prs is None:
        prs = pulls.of_branch(run["repo"], run["branch"])
    prs = [pr for pr in prs if pr["state"] in ("OPEN", "MERGED")]
    if len(prs) != 1:
        return (None, "no-pr", "there is no open pull request yet") if not prs else (
            None, "many-prs", f"{len(prs)} pull requests are open from this branch")
    pr = prs[0]
    if pr["baseRefName"] != run["base"]:
        return None, "wrong-base", f"{pr['url']} targets {pr['baseRefName']}, not {run['base']}"
    if pr["isDraft"]:
        return None, "draft", f"{pr['url']} is still a draft"
    if pr["headRefOid"] != head:
        return None, "behind", f"the newest commits are not pushed to {pr['url']}"
    if dirty:
        return None, "dirty", "some changes are not committed"
    return pr, None, None


def verify(run, prs=None):
    """(pull request, None) when the run's pull request is its finished result, else (None, why).

    Raises CommandError when git or gh cannot answer: unknown is never success.
    """
    pr, _, why = verified(run, prs) if prs is not None else verified(run)
    return pr, why


def ended(run):
    """When the run's last pull request was merged or closed (epoch seconds), or None: one is open, or it has none."""
    prs = pulls.of_branch(run["repo"], run["branch"])
    if not prs or any(pr["state"] == "OPEN" for pr in prs):
        return None
    return max(datetime.fromisoformat(pr["closedAt"].replace("Z", "+00:00")).timestamp() for pr in prs)


def end_wait(run, requests=None):
    """Queue the close of a wait whose pull request was merged or closed after it opened (issue 170): no event of
    the pane says so. A question asked after that still stands. An unfinished run keeps its wait, as its agent may
    still need the answer. A failure never holds up the run's other events.
    ponytail: one GitHub read a minute per open wait."""
    card = run["card"]
    try:
        wait = decisions.wait(card) if requests is None else next(
            (r for r in requests if r.get("kind") == decisions.WAIT and r.get("status") == "open"), None)
        if wait is None or runs.pending(card):
            return
        at = ended(run)
        if at is None or at < wait["created_at"]:
            return
        if states.standing(card) not in ("ended", "gone"):
            return
        runs.enqueue(card, "ended", "the pull request was merged or closed")
    except runs.ERRORS as error:
        runs.log(f"{card} wait: {error}")


def as_link(run):
    """The run as events and bridge read it: there an "issue" key marks the old builder's links file."""
    return {k: v for k, v in run.items() if k != "issue"}


def completion(pr):
    """The args and effects (muster/effects.py) that finish a run with its pull request: its block is cleared, its wait
    closed, and an open pull request is due for review. The pipeline's move to finished runs them, and complete() runs
    them for any other run."""
    args = {"status": "done", "event": "complete"}
    if pr["state"] == "MERGED":  # merged is no longer waiting for a review
        return args, ["set_blocked", "close_wait"]
    return {**args, "name": "review", "url": pr["url"], "at": time.time()}, ["set_blocked", "close_wait", "touch"]


def complete(run, pr):
    events.moved(run["card"], ("working",), "finished", *completion(pr))
    return run["card"]


def apply(card, args, names):
    """The effects named, in order, recorded in no move: for a run whose step makes no move."""
    for name in names:
        effects.EFFECTS[name][1](card, args, 0)


def note_text(role):
    return f"The {role} is blocked: "


def opened(card, *words):
    """Whether one of these opened the run's open wait (decisions.OPENED): the wait itself says what opened it."""
    wait = decisions.wait(card)
    return wait is not None and wait.get("opened") in words


def close_note_wait(run, event, always=False):
    """Closes the open wait when a blocked note (issue 161) or a stalled revision (issue 167) opened it, or always.

    Cut test: a prompt closes any wait, but a finished pipeline's prompt closes none unless its coder's Blocked request is
    open (deliver), and a block cleared by a later turn sends no prompt it would be closed by. That wait would stay
    open, and swallow the next block.
    The wait says what opened it (its "opened"), so a retry decides the same way. A
    question's wait is not the note's, so a turn end does not close it."""
    if always or opened(run["card"], "stalled", "note"):
        standing = states.standing(run["card"])
        if standing == "ended":  # a role that asked during a revision goes on with it
            events.moved(run["card"], ("asking",), "revising", {"event": event}, ["close_wait"])
        elif run.get("pipeline") or standing != "active" or not decisions.wait(run["card"]):
            # A pipeline's answer moves in its own steps (pipeline.answered). A blocked run (session-end) still
            # asks after this close, and with no wait open there is nothing the answer ends: no move.
            events.close_wait(run["card"], event)
        else:  # the human's own words reached the agent, and the run is active: the records read working
            events.moved(run["card"], ("asking",), "working", {"event": event}, ["close_wait"])


def stalled(run, directory, entry, why):
    """A revision whose agent stays stopped (issue 167): its agent is told why once, then the human is."""
    # The agent cannot read muster's data dir (roles.hidden), so its nudge names no verify.log.
    told = why.replace(whole_output(run), "(run the verify command yourself to see the whole output)")
    why, told = (core.display(decisions.redact(text)) for text in (why, told))  # each can hold a command's last line
    if entry.get("nudge"):
        text = config.prompt("revision-nudge", request=entry["nudge"], why=json.dumps(told, ensure_ascii=True))
        failed = decisions.give_prompt(entry["nudge"], decisions.run_of(run["card"]), text, origin="coordinator")
        if failed:  # the idle clock runs on: with no nudge delivered, the human is told next (issue #398)
            runs.log(f"{run['card']} stalled: {failed}")
        else:  # only a delivered nudge lets the next stop end the revision at the head sent back (stall)
            path = directory / "idle.json"
            idle = read_idle(path)
            if idle.get("request") == entry["nudge"]:
                core.save_json(path, {**idle, "delivered": True})
        return None
    events.moved(run["card"], ("revising",), "asking", {"detail": f"{STALLED}{why.rstrip('.')}.", "key": entry["key"],
                                                        "opened": "stalled"}, ["open_wait"])
    return None


def deliver(run, entry):
    """One saved event's moves. Nothing reads what it returns. Safe to repeat: every move reads state first."""
    card, event, directory = run["card"], entry["event"], runs.run_dir(run["card"])
    if event == "ended":  # before the gone check: a gone run's wait closes too
        if not states.stored(card):
            return None
        with decisions.run_lock(card, 10):
            closed = ended(run)
            wait = decisions.wait(card)
            if closed is None or (wait and wait["created_at"] > closed) or progress.mtimes(card).get("revision", 0) > closed:
                return None
            events.moved(card, ("asking", "revising"), "finished", {"event": event},
                         ["close_wait", "end_revision"])
            if states.standing(card) == "ended":
                (directory / "idle.json").unlink(missing_ok=True)
        return None
    standing = states.standing(card)
    if standing in (None, "gone"):  # a run with no stored state is not served
        return None
    if run.get("pipeline") and standing != "ended" and event in ("stop", "idle", "session-end"):
        return None  # the flush advances a pipeline run (pipeline.advance)
    if event == "prompt":
        # A pipeline owns its wait (pipeline.page, answered), but not the one a blocked note opened. With no wait open
        # there is none to own: a stop that failed to open one still left a revision asking (issue #171). When
        # the run asks with a Blocked request, the prompt answers the note, whatever wait is open, as an answer does
        # (answer_blocked). An open request is no test: the prompt's own hook ended it already (bridge.settle). The mark
        # alone is none either: a move that failed leaves it, and the stored state is then not asking. Both are read from
        # the disk, as a stop of this same drain may have changed them.
        asks = runs.load(card).get("blocked_request") and (states.stored(card) or {}).get("name") == "asking"
        close_note_wait(run, event, always=not run.get("pipeline") or not decisions.wait(card) or bool(asks))
        return None
    if event == "notification":
        opener = entry.get("opened") or "asked"  # an entry that the old code saved names none
        if run.get("pipeline"):
            # A pipeline's steps own its waits (pipeline.page).
            events.open_wait(as_link(run), entry["detail"], entry["key"], opener, entry.get("ask"))
        else:  # the stored state follows the wait: working or revising > asking
            events.moved(card, ("working", "revising"), "asking",
                         {"detail": entry["detail"], "key": entry["key"], "opened": opener, "ask": entry.get("ask")},
                         ["open_wait"])
        return None
    if standing == "ended":
        # A coder's revision after a send-back is published the same way, then re-reviewed as any run's.
        result, why = finish(run)
        if not result or "report" in result:
            if why:  # issue 149: this return said nothing, and the revision stayed unreviewed
                runs.log(f"{card} {event}: the revision is not published and verified yet: {why}")
            reason = blocked_reason(roles.resolve(run))
            if reason is None:
                if event == "stalled":
                    return stalled(run, directory, entry, why or "there is no result")
                close_note_wait(run, event)  # the note is gone: so is its wait
            elif ended(run) is None:  # else nobody waits: issue 170
                # Issue 161: the run has ended, so no idle page follows (reconcile). The role's own note is a
                # wait, as on a first build's idle page. One wait: a later event finds it open.
                progress.touch(card, "blocked")  # progress.state reads it
                events.moved(card, ("revising",), "asking", *with_blocked_request(
                    run, {"detail": f"{note_text(run['role'])}{core.display(reason).rstrip('.')}.", "key": entry["key"],
                          "opened": "note"}, ["open_wait"]))
            return card
        close_note_wait(run, event)  # a verified revision is not blocked
        # After a delivered send-back a verified revision is a review that is due.
        # nudged once, the nudge delivered, and still stopped at the head sent back: the revision ends with a review
        # due for that head. An undelivered nudge asks the human instead (issue #398)
        review, code, why = decisions.rereview(card, run, again=event == "stalled" and entry.get("again", False))
        if why:
            runs.log(f"{card} {event}: no re-review yet: {why}")  # a Stop with a dirty tree is normal mid-work
            if event == "stalled" and code != "busy":  # busy: the next flush's revised()
                return stalled(run, directory, entry, why)
        if review:
            close_note_wait(run, event)  # a revision under review is not stalled
        return review or card
    # A saved stop can replay after the move, and the drain's run predates that move.
    if event in ("stop", "idle") and decisions.wait(card) and runs.load(card).get("blocked_request"):
        return None
    pr, why = finish(run)
    if pr:
        return complete_report(run) if "report" in pr else complete(run, pr)
    if event == "stop":
        runs.log(f"{card} {event}: not finished yet: {why}")  # issue 364: as the done branch logs it
    failure = why if isinstance(why, VerifyFailure) else None
    if event == "idle" or (event == "stop" and failure):
        detail = failure or f"{entry['detail']} and is not finished: {why}."
        events.moved(card, ("working",), "asking", *with_blocked_request(
            run, {"detail": detail, "key": entry["key"], "opened": "idle"}, ["open_wait"], reason=failure))
    if event in ("stop", "idle"):
        return None
    # session-end: the agent is gone without a finished pull request.
    events.close_wait(run["card"], event)
    if standing == "active":
        events.moved(card, ("working",), "asking", {"status": "blocked",
                                                    "text": f"The agent's session ended without a finished pull request: {why}."},
                     ["set_blocked"])
    return card


def read_idle(path):
    try:
        idle = json.loads(path.read_text()) if path.is_file() else {}
    except ValueError:  # cut short by a crash: restart the clock
        idle = {}
    return idle if isinstance(idle, dict) else {}


def reconcile(run):
    """The backstop for a hook that never ran, and the page for an agent that stopped unfinished.

    Only while the run is active, nothing is queued and no wait is open but one runs.multiplexer_block opened. The
    multiplexer shows the pane's agent: gone -> session-end; blocked -> runs.multiplexer_block; newly idle -> stop (completes it
    if its pull request is finished, else silent); idle and unchanged for IDLE_AFTER -> idle (pages).
    """
    card, directory = run["card"], runs.run_dir(run["card"])
    if stopping.pending(card):
        return stopping.advance(card)
    if not run.get("launched") or runs.owned(card):
        return
    if decisions.wait(card) and not run.get("multiplexer_blocked"):  # a hook's wait: the hook closes it
        return
    if states.standing(card) != "active":
        return
    multiplexer = multiplexers.of(run.get("launch"))
    try:
        agent = multiplexer.agent(run["pane"])
        pane = (agent or multiplexer.pane(run["pane"])) if multiplexer.NAME == "orca" else None
    except multiplexers.Unknown:
        return  # expected transient uncertainty, try at the next flush
    if multiplexer.NAME == "orca":
        if pane and pane["workspace_id"] != run["workspace"]:
            owner = (run.get("launch") or {}).get("owner")
            if not owner or not multiplexer.re_registered(run["workspace"], pane["workspace_id"], clone=run["clone"],
                                                          branch=run["branch"], owner=owner, pane=run["pane"]):
                raise core.CommandError("Orca checkout identity cannot be confirmed")
    if stopping.pending(card):
        return stopping.advance(card)
    kind = core.kind_of(run.get("launch"))
    if agent is None or agent.get("agent") != kind:
        if core.adapter(kind).SESSION_CREDENTIAL:  # killed before its extension could report the end: its credential goes here
            with launcher.launch_lock(directory):  # a recover makes the next agent directory under it
                pi.forget(directory)
        runs.enqueue(card, "session-end", "the pane's agent is gone" if agent is None
                     else f"the pane runs {agent.get('agent')}, not {kind}")
        return
    state, idle_file = agent.get("agent_status"), directory / "idle.json"
    if state == "blocked" or run.get("multiplexer_blocked"):
        idle_file.unlink(missing_ok=True)

        def flag(on):
            with launcher.launch_lock(directory):  # a recover saves run.json under it
                runs.patch(card, multiplexer_blocked=on)
        runs.multiplexer_block(card, agent, run.get("multiplexer_blocked"), flag)
        return
    if state not in launcher.READY:
        idle_file.unlink(missing_ok=True)
        return
    # herdr keeps no idle-since time: the first flush that sees this state change starts the clock.
    idle = read_idle(idle_file)
    if idle.get("seq") != agent.get("state_change_seq"):
        core.save_json(idle_file, {"seq": agent.get("state_change_seq"), "since": int(time.time())})
        runs.enqueue(card, "stop", "the agent is idle")
    elif time.time() - idle["since"] >= IDLE_AFTER and not idle.get("paged"):
        runs.enqueue(card, "idle", f"{IDLE}{IDLE_AFTER // 60} minutes")
        core.save_json(idle_file, {**idle, "paged": True})  # after: a crash between the two pages twice, not never


def branch_heads(run):
    """(git, head, tip): the run's git command, its worktree's commit, and its branch's newest commit on GitHub (the
    worktree's own when the branch is deleted there, or git cannot read it: logged)."""
    git = publish.git_of(run)
    head = core.run([*git, "rev-parse", "HEAD"]).strip()
    try:
        listed = core.run([*git, *publish.HELPER, "ls-remote", "origin", f"refs/heads/{run['branch']}"],
                          env=publish.bot_env()).split()
    except core.CommandError as error:
        runs.log(f"{run['card']} cannot read {run['branch']} on GitHub: {error}")
        listed = []
    return git, head, listed[0] if listed else head


def follow(run, git, tip):
    """Move the run's worktree forward to `tip`, the commit its branch has on GitHub (issue 227). False when there is
    nothing to follow: no open pull request (a merged one is not re-reviewed), or the worktree is on another branch.
    Raises when the worktree cannot move, and changes nothing. --ff-only: the branch was rewritten. --no-autostash and
    --no-overwrite-ignore: an uncommitted change or an ignored file (a .env) is in the way; git's defaults would stash
    the one and overwrite the other."""
    branch = f"refs/heads/{run['branch']}"
    if core.run([*git, "rev-parse", "--symbolic-full-name", "HEAD"]).strip() != branch or not publish.pr_url(run):
        return False
    publish.guard(run)
    core.run([*git, *publish.SAFE, *publish.HELPER, "fetch", "-q", "origin", branch], env=publish.bot_env())
    core.run([*git, *publish.SAFE, "merge", "-q", "--ff-only", "--no-autostash", "--no-overwrite-ignore", tip],
             env=publish.repo_only_env())
    if core.run([*git, "rev-parse", "HEAD"]).strip() != tip:  # git calls an older commit "already up to date"
        raise core.LaunchError(f"the worktree has commits that {run['branch']} on GitHub does not have: they are not "
                               f"pushed, or the branch was reset there")
    return True


def revised(run, requests=None, prs=None):
    """The flush's look at a closed run that was sent back, for what its own stop missed. Three things:

    - A revision with no re-review (issue 149): right after the push GitHub still shows the pull request's old head, so
      finish fails once, and an idle pane sends no later event. decisions.rereview repeats safely: the review that is
      due names the head.
    - A push from another checkout (issue 227), which has no stop at all: the worktree follows it here.
    - A revision that stopped unfinished (issue 167): reconcile pages only while the run is active. The agent is
      prompted once (stall). Still stopped at the head sent back with its pull request verified, the revision ends with
      a review due for that head (deliver); else the human is asked. So is one with unpushed commits, but not one whose branch someone
      else moved on GitHub where the worktree cannot follow: that is only logged.

    What ends it early: no worktree, no delivered send-back (both local), or a worktree at its branch's newest commit on
    GitHub (one `git ls-remote`) that a request since the send-back (open or archived) already carries, as the
    recommendation on a reviewed revision does.
    ponytail: a revision nobody recommends on, or a worktree that cannot follow, keeps its reads until cleanup removes
    the worktree."""
    card = run["card"]
    if not Path(run.get("worktree") or "/nonexistent").is_dir():
        return
    grouped = requests
    if requests is None:
        requests = decisions.for_run_card(card)
    sent = next(iter(sendback.delivered(requests)), None)
    if not sent:
        return
    git, head, tip = branch_heads(run)

    if head == tip and sendback.covered(requests, sent, head):
        return
    if (head != tip or head != sent.get("head")) and states.standing(card) != "ended":
        return
    # A run with a revision due still stands ended, so only the multiplexer says whether a turn is running.
    agent = multiplexers.of(run.get("launch")).agent(run["pane"])
    if agent is not None and agent.get("agent_status") not in launcher.READY:
        return  # mid-turn: its own stop publishes and re-reviews
    if head != tip:
        try:
            head = tip if follow(run, git, tip) else head
        except runs.ERRORS as error:
            runs.log(f"{card} flush: {error}")
            own = core.run([*git, "rev-list", "--boundary", f"{sent.get('head')}..{head}"]).replace("-", "").split()
            if tip not in own:  # someone else moved the branch: nothing here is the agent's to finish or push
                return
    if sendback.covered(requests, sent, head):
        return
    if head != sent.get("head"):
        _, code, why = decisions.rereview(card, run, prs=prs)
        if not why:
            if opened(card, "stalled"):  # it is under review now; a blocked note's wait still stands
                events.close_wait(card, "revised")
            return
        runs.log(f"{card} revised: no re-review yet: {why}")
        if code == "busy":
            return  # the next flush looks again
    stall(run, sent, agent, grouped)


def stall(run, sent, agent, requests=None):
    """The idle clock of a sent-back run, as reconcile's of a first build: a stop in the middle of work is normal.
    IDLE_AFTER without a change prompts the agent, once per send-back; another IDLE_AFTER ends the revision or asks the
    human (deliver)."""
    card, directory = run["card"], runs.run_dir(run["card"])
    waiting = decisions.wait(card) if requests is None else any(
        r.get("kind") == decisions.WAIT and r.get("status") == "open" for r in requests)
    if waiting or runs.owned(card):
        return
    path, seq = directory / "idle.json", (agent or {}).get("state_change_seq")
    idle = read_idle(path)
    if idle.get("request") != sent["id"] or idle.get("seq") != seq:
        core.save_json(path, {"request": sent["id"], "seq": seq, "since": int(time.time()),
                              "nudged": idle.get("request") == sent["id"] and idle.get("nudged", False),
                              "delivered": idle.get("request") == sent["id"] and idle.get("delivered", False)})
        return
    if idle.get("paged") or time.time() - idle["since"] < IDLE_AFTER:
        return
    if states.standing(card) != "ended" or ended(run) is not None:
        core.save_json(path, {**idle, "since": int(time.time())})  # it can be reopened: look again after IDLE_AFTER
        return
    if decisions.wait(card):
        return  # a wait may have opened since the flush took its request snapshot
    runs.enqueue(card, "stalled", "the revision's agent is idle", nudge=None if idle["nudged"] else sent["id"],
                 again=idle["nudged"] and idle.get("delivered", False))
    # After: a crash between the two queues it twice, and give_prompt sends no text that has a receipt again.
    core.save_json(path, {**idle, "since": int(time.time()), "nudged": True, "paged": idle["nudged"]})
    runs.drain(card)


def catch_up(card):
    """Before a send-back is sent: the agent starts from its branch's newest commit on GitHub, or its push is
    refused. It skips only the agents the send does not go to: gone, or not ready (multiplexers.READY), so busy or in
    a state Muster does not know. Never raises: the send goes on, and the log says why the worktree stayed."""
    try:
        run = runs.load(card)
        if not Path(run.get("worktree") or "/nonexistent").is_dir():
            return
        agent = multiplexers.of(run.get("launch")).agent(run["pane"])
        if agent is None or agent.get("agent_status") not in multiplexers.READY:
            return
        git, head, tip = branch_heads(run)
        if head != tip:
            follow(run, git, tip)
    except runs.ERRORS as error:
        runs.log(f"{card} send-back: the worktree does not follow its branch: {error}")


def role_env(card, kind="claude", codex_home=None, settings=None):
    """A role pane's env pairs: no gh login at all (muster publishes), git blind to the unreadable home (its config
    and its ignore file, $XDG_CONFIG_HOME/git/ignore), caches in the run's own folder, and env.sh (role_prepare: PATH
    and TMPDIR for a Claude role) sourced by Claude Code before each Bash command. The kind's own pairs come last,
    from its adapter's role_env; settings is the session's settings file, default the run's settings.json."""
    directory = runs.run_dir(card)
    cache = directory / "cache"
    settings = settings or directory / "settings.json"
    pairs = [p for p in launcher.pane_env() if not p.startswith(("GH_CONFIG_DIR=", "GH_TOKEN=", "GITHUB_TOKEN="))]
    own = core.adapter(kind).role_env(cache, settings, codex_home)
    return [*pairs, "GH_TOKEN=", "GITHUB_TOKEN=", "GIT_CONFIG_GLOBAL=/dev/null", "GIT_CONFIG_NOSYSTEM=1",
            f"XDG_CACHE_HOME={cache}", f"XDG_CONFIG_HOME={cache / 'config'}", f"npm_config_cache={cache / 'npm'}",
            f"CLAUDE_ENV_FILE={directory / 'env.sh'}", *own]


def role_inbox(kind, settings):
    """The launch record's keys for a role's inbox, the folders role_env names to the agent; none for a kind without."""
    if kind not in agent_inbox.KINDS:
        return {}
    inbox, outbox, _ = agent_inbox.paths(settings, kind)
    return {"inbox": str(inbox), "outbox": str(outbox)}


def role_prepare(run, path, git_dir):
    """A role run's files before its agent starts; returns its resolved contract. Safe to repeat.

    Where git lives is recorded on the first call, before the agent has run, and never read from the worktree
    again: muster's own git commands on this worktree use the record (publish.git_of), not the worktree's .git file.
    The repo's role_prepare command and the list of what is untracked run once, marked by `prepared`: a later run
    would execute what the agent wrote, with a network.
    """
    directory = runs.run_dir(run["card"])
    pointer = Path(path) / ".git"
    run.setdefault("tree_git_dir", str(git_dir))
    run.setdefault("git_dir", str(roles.common_git_dir(run["tree_git_dir"])))
    run.setdefault("git_pointer", pointer.read_text() if pointer.is_file() else "")
    contract = roles.resolve(run)
    for name in ("cache", "scratch", "orchestrator", "cache/tmp"):
        (directory / name).mkdir(parents=True, exist_ok=True)
    # The role's shell commands find the worktree's tools first, as the verify command does (sandbox.env). Through
    # Claude Code's CLAUDE_ENV_FILE, not the pane's PATH: that would let a repo's node_modules/.bin/claude replace
    # Claude itself, outside the wall. Muster's folder: the role cannot change it.
    # Then the system folders in sandbox.env's order: with /bin first, bash is macOS's 3.2, which needs a writable /tmp
    # for each here-document, so a test that passes muster's verify failed in the role's own shell.
    tools = ":".join([*(f"{path}/{tool}" for tool in sandbox.TOOLS), *sandbox.SYSTEM])
    # TMPDIR too: Claude Code sets its own on every Bash command, outside the wall, and only this file runs after it.
    (directory / "env.sh").write_text(f'export PATH={shlex.quote(tools)}:"$PATH"\n'
                                      f'export TMPDIR={shlex.quote(str(directory / "cache" / "tmp"))}\n')
    if not (directory / "prepared").exists():
        command = roles.prepare_command(run["repo"]) or ""
        if run.get("lands"):  # its HEAD holds conflict markers and unmerged code: the command runs on the base's files
            core.run([*publish.git_of(run), "read-tree", "--reset", "-u", run["lands"]["base"]])
        if command:
            sandbox.run(command, path, {**contract, "writes": [str(path), str(directory / "cache")],
                                        "locked": [f"{path}/.git"],
                                        "network": list(config.settings["role_prepare_domains"])}, directory, "prepare")
        if run.get("lands"):
            core.run([*publish.git_of(run), "reset", "-q", "--hard", "HEAD"])
        # What is untracked before the agent starts (a .venv, node_modules) is never published (publish.stage).
        # With no Git LFS filter: for a file it must hash again, git runs the clean filter, which writes under the
        # clone's .git, outside the wall, so the launch failed. Only the "??" lines are read, so " M" there is harmless.
        listed = sandbox.run("git -c filter.lfs.process= -c filter.lfs.clean= -c filter.lfs.required=false "
                             "status --porcelain -z --untracked-files=normal", path, contract, directory, "untracked")
        core.save_json(directory / "untracked.json", publish.untracked(listed))
        (directory / "prepared").write_text(command)
    return contract


def role_footer(run, contract):
    directory = runs.run_dir(run["card"])
    # Another kind's shell puts the worktree's tools first on no PATH muster controls (measured 2026-11-29), so it is
    # told to use their paths.
    check = "" if core.adapter(core.kind_of(run.get("launch"))).ENV_FILE else "\n" + config.prompt("role-tool-paths")
    return "\n" + config.prompt(contract["prompt"], card=run["card"], repo=run["repo"], branch=run["branch"],
                                base=run["base"], cache=directory / "cache", scratch=directory / "scratch",
                                orchestrator=directory / "orchestrator", verify=run.get("verify") or "", command_check=check) + "\n"


def said(text, limit=300):
    """Agent-written text on its way to a person: one line, whitespace collapsed, capped."""
    return " ".join(redact.secrets(str(text)).split())[:limit]


def last_line(error):
    return said((redact.secrets(str(error)).strip().splitlines() or ["no output"])[-1])


def whole_output(run):
    """The words that end a failed check's text when sandbox.check kept its output."""
    return f"(whole output: {runs.run_dir(run['card']) / 'verify.log'})"


def verify_failure(run, error):
    """A failed check, as a page shows it: the line that says why (sandbox.failure_line), else the error's last line,
    then where its whole output is. The line is the check's own output, so a secret in it is hidden first
    (core.display, as stalled and conflicts do), then it is capped (said)."""
    line = said(core.display(decisions.redact(sandbox.failure_line(error) or last_line(error))))
    log = runs.run_dir(run["card"]) / "verify.log"  # sandbox.check writes it only when the check printed something
    return f"{line} {whole_output(run)}" if log.is_file() else line


def blocked_reason(contract):
    """The first line of the role's blocked note ("(no reason given)" when empty), or None without one. Never
    through a symlink: muster can read what the role cannot, and this text reaches a chat."""
    from . import pipeline  # lazy: pipeline imports this module at the top

    text = pipeline.blocked_text(contract)
    if text is None:
        return None
    lines = text[:4096].strip().splitlines()
    return said(lines[0]) if lines else "(no reason given)"



STOP = "Stop the run"
STOPPED = "⏹ Stopped\nThe run is archived; nothing was merged or sent."
SENT = "↩️ Sent\nThe agent received your answer."


def blocked_request(run, contract, reason=None):
    """The held question for a failed check or a role's blocked note, as pipeline.stop makes its own (#436). The human's
    words go to the agent by its inbox or its own app-server (answer_blocked); Stop archives the run."""
    from . import pipeline  # lazy: pipeline imports this module at the top

    note = reason if reason is not None else pipeline.blocked_note(contract)
    if note is None:
        return None
    text = (f"The {run['role']} of {said(run['title'], 120)} is blocked. Type your answer: muster sends it to the "
            f"agent as your words.\n\n{note}")
    options = [{"label": STOP, "description": "Archives the run. Nothing is merged or sent."}]
    return {"kind": "question", "held": True, "wait": None,
            "run": {"repo": run["repo"], "pane": run.get("pane"), "kind": "adhoc", "branch": run["branch"]},
            **decisions.asked("blocked", text, options),
            "choices": [[STOP]]}


def blocked_questions(card, *statuses):
    """The run's held Blocked questions in these statuses, newest first."""
    return [r for r in decisions.for_run_card(card, "question") if r.get("held") and r["status"] in statuses
            and decisions.ask_of(r) == "blocked"]


def mark_blocked(card, on):
    """run.json's `blocked_request`: the run has a Blocked request not yet ended, so the flush reads decisions for it
    (answer_blocked) and for no other run."""
    with launcher.launch_lock(runs.run_dir(card)):  # a recover saves run.json under it
        if on:
            runs.patch(card, blocked_request=True)
        else:
            runs.patch(card, drop=("blocked_request",))


def with_blocked_request(run, args, names, reason=None):
    """args and names of a move to asking, plus the held question for a failed check or role note, when none is
    open or answered. A finished pipeline run's sent-back coder gets it too: another wait can hide the note's own
    (issue #171). Checked here, not in the effect: a replayed move makes a request with a new id."""
    if blocked_questions(run["card"], *decisions.PENDING):
        return args, names
    request = blocked_request(run, roles.resolve(run), reason)
    if request is None:
        return args, names
    mark_blocked(run["card"], True)  # before the move: a crash between leaves a mark the flush clears if no request came
    return {**args, "request": request}, [*names, "make_request"]


def answer_blocked(run):
    """The flush's look at a role run's Blocked question, for a run marked blocked_request only. An answer is acted on:
    Stop the run (from asking, working or revising) archives the run, words go to the agent by its inbox or its own
    app-server while the run is still asking. Any other question or answer a run that left asking holds ends stale (a
    prompt typed in the pane closes the wait, never the request); an answer the agent already saw ends sent."""
    card = run["card"]
    asked = blocked_questions(card, *decisions.PENDING)
    stored = states.stored(card) or {}
    if not asked:
        if not runs.pending(card):  # a prompt in the pane ended the request (bridge.settle): its delivery reads the mark
            mark_blocked(card, False)
        return
    if stored.get("next"):
        return
    name = stored.get("name")
    req = next((r for r in asked if r["status"] == "answered"), None)
    value = str(next(iter(req["answer"].values()))) if req else None
    since = int(req["created_at"]) if req else 0  # only a prompt the agent saw after the request was asked is its answer
    if name == "gone":
        for r in asked:
            decisions.transition(r["id"], decisions.PENDING, "stale", outcome="The run is archived.")
        mark_blocked(card, False)
        return
    if req is not None and value == STOP and name in ("asking", "working", "revising"):
        events.moved(card, ("asking", "working", "revising"), "gone", {"status": "archived"}, ["set_blocked", "close_wait"])
        outcome = STOPPED
    elif name != "asking":
        sha = hashlib.sha256((value or "").encode()).hexdigest()
        seen = req is not None and launcher.seen(decisions.run_of(card)["evidence_dir"], sha, since)
        for r in asked:  # the agent saw the answer and a hook moved the run before the move landed: it was sent
            if r is req and seen:
                decisions.transition(r["id"], ("answered",), "done", outcome=SENT)
            else:
                decisions.transition(r["id"], decisions.PENDING, "stale",
                                     outcome="The run is no longer waiting on its note.")
        mark_blocked(card, False)
        return
    elif req is None:
        return
    else:
        why = decisions.give_prompt(req["id"], decisions.run_of(card), value, since)
        if why:  # the copy has its own id from this one's, so a kill between the two makes no second
            shown = req["questions"][0]
            copy = {k: req[k] for k in ("held", "wait", "run", "choices", "ask") if k in req}
            decisions.create("question", card, rid=hashlib.sha256(f"{req['id']}-retry".encode()).hexdigest()[:16],
                             retry_of=req["id"], **copy,
                             questions=[{**shown, "text": f"**{why}.** {shown['text']}"}])
            decisions.transition(req["id"], ("answered",), "done", outcome=why)
            return
        events.moved(card, ("asking",), "revising" if states.standing(card) == "ended" else "working",
                     {"event": "answer"}, ["close_wait"])
        outcome = SENT
    decisions.transition(req["id"], ("answered",), "done", outcome=outcome)
    mark_blocked(card, False)


class VerifyFailure(str):
    """A failed sandbox check, distinct from an unfinished turn or a refused publication."""


def finish(run):
    """A role run's end check: (result, None) once its contract's `done` holds, else (None, why).

    report: every output exists and is not empty; result is {"report": <the first output>}.
    verify: stage what the role changed, run the run's verify command inside the role's own wall, then publish
    (commit, push, pull request) and check the pull request as any run's (verify).

    What will not fix itself is a why (the event is delivered, the idle page tells the human). Only git or gh not
    answering before the verify command raises, as verify does: unknown is never success, and the flush retries.
    """
    contract = roles.resolve(run)
    reason = blocked_reason(contract)
    if reason is not None:
        return None, f"the {run['role']} is blocked: {reason}"
    if contract["done"] == "report":
        missing = []
        for path in map(Path, contract["outputs"]):
            if path.is_symlink() or not path.is_file() or not path.open(errors="replace").read(4096).strip():
                missing.append(path.name)
        if missing:
            return None, f"not written yet: {', '.join(missing)}"
        return {"report": contract["outputs"][0]}, None
    try:
        publish.guard(run)  # before any git command of muster's own runs on this worktree
        publish.refuse_merged(run)
        publish.stage(run)  # before the verify command: what the check writes is not published
    except core.LaunchError as error:
        return None, said(error)  # it can name a path the role made
    try:
        sandbox.check(run["verify"], run["worktree"], contract, runs.run_dir(run["card"]))
    except (core.CommandError, OSError) as error:
        publish.exclude_untracked(run)
        return None, VerifyFailure(f"the verify command failed: {verify_failure(run, error)}")
    publish.exclude_untracked(run)  # what the check wrote stays out of this commit and any later one
    try:
        publish.publish(run)
    except core.LaunchError as error:  # nothing to publish
        return None, str(error)
    except core.CommandError as error:  # a refused push will be refused again in a minute: tell the human instead
        return None, f"publishing failed: {last_line(error)}"
    return verify(run)


def report_completion():
    """The args and effects of a run that ends in a report, not a pull request: its block is cleared and its wait closed.
    The report's path is the first output of its role (roles.get("debugger"))."""
    return {"status": "done", "event": "complete"}, ["set_blocked", "close_wait"]


def complete_report(run):
    events.moved(run["card"], ("working",), "finished", *report_completion())
    return run["card"]


# The keys of run.json a launch step changes (relaunch, pipeline.ensure_sessions); role_prepare sets the git ones. The
# launch's outcome ("state") is only in the returned run: run.json's "state" is the run state, which muster.states writes.
LAUNCH_KEYS = ("launch", "workspace", "worktree", "pane", "launched", "tree_git_dir", "git_dir", "git_pointer")


def relaunch(run, prepare_text):
    """Every launch step after the card, safe to repeat: the run with its pane."""
    card, directory = run["card"], runs.run_dir(run["card"])
    hook = [*core.hook_cmd(), "--card", card]

    def save(rec):
        run["launch"] = rec
        run.update(workspace=rec["workspace"], worktree=rec["path"], pane=rec["pane"])
        runs.patch(card, **{k: run[k] for k in LAUNCH_KEYS if k in run})

    def prepare(rec, git_dir):
        run.update(workspace=rec["workspace"], worktree=rec["path"], pane=rec["pane"])
        contract = role_prepare(run, rec["path"], git_dir)
        prompt = prepare_text.rstrip() + "\n" + role_footer(run, contract)
        (directory / "brief.md").write_text(prompt)  # the audit copy of what the agent was told
        core.adapter(core.kind_of(rec)).write(hook, rec["settings"], launcher.startup_contract(
            rec, {**contract, "model": rec["model"]}), cwd=rec["path"])
        return prompt

    def known(git_dir):
        """A run record from before launch records names its own worktree: that checkout is this run's."""
        old = run.get("worktree")
        if old and Path(old).is_dir() and launcher.owner_of(old)[0] == Path(git_dir):
            return f"run {card}"
        return None

    run["state"] = launcher.ensure(run["launch"], save, directory, prepare, known, hook=hook)
    run["launched"] = True
    save(run["launch"])
    return run


def launch_run(clone, branch, title, brief, base=None, model=None, role=None, verify=None, plan=None, design=None,
               agent=None, bug=None, issue=None, card=None, deploy=None, mode=None, tasks=None, lands=None):
    """Register the run (its id, run.json), then open its pane. Returns run.json's content.

    plan: a plan file run as a pipeline (muster.pipeline) instead of a brief: a walled coder, the plan's first task.
    design: an approved design a walled planner turns into the plan first; then as plan.
    bug: a bug report's text: a walled debugger finds the root cause, and the human's "Fix it" makes it the design.
    issue: the GitHub issue number the run's pull request closes; branch may then be None.
    card: the id of an intake record that this run takes ("design needed", "start needed", or a labelled bug's); refused
    when a run has it already (default: the issue's open record, intake.issue_card).
    deploy: the failed release a --bug run looks into ({"repo", "branch", "sha"}); only release.investigate passes it.
    mode: ask, auto or yolo, kept in run.json; above ask only with plan, design or bug.
    tasks, lands: a plan's tasks with no plan file, on the pull request in lands; only conflicts.notice passes them.
    Raises LaunchError. After run.json exists, a failed step blocks the run, and it shows as blocked in Home and in `muster status --json`.
    """
    if not (role or plan or design or tasks or bug is not None):  # tasks: conflicts.notice starts its fix run with them
        raise core.LaunchError("--brief needs --role coder or --role debugger: muster starts no run without a role")
    from . import intake, pipeline  # lazy: pipeline imports adhoc at the top of the module

    source_clone = Path(clone).expanduser().absolute()
    clone = source_clone.resolve()
    start = "plan" if plan else "design" if design else "bug" if bug is not None else role
    if issue is not None and (type(issue) is not int or issue <= 0):
        raise core.LaunchError("--issue must be a positive issue number")
    if issue is not None and start not in ("plan", "design", "bug", "coder"):
        raise core.LaunchError("--issue goes with --design, --plan, --bug or --role coder: "
                               "the run whose pull request closes it")
    if deploy is not None and bug is None:
        raise core.LaunchError("deploy goes with bug")
    if mode is not None and mode not in orchestrator.MODES:
        raise core.LaunchError(f"--mode is one of {', '.join(orchestrator.MODES)}")
    if mode not in (None, "ask") and not (plan or design or bug is not None):
        raise core.LaunchError("--mode goes with --plan, --design or --bug: only those runs ask questions an "
                               "orchestrator can answer")
    own = issue is not None and not branch  # the issue's own branch: config.require checked its prefix
    branch = branch or (f"{config.settings['branch_prefix']}{issue}" if own else None)
    if not branch:
        raise core.LaunchError("give --branch")
    if not own and not BRANCH.fullmatch(branch):
        raise core.LaunchError(f"branch {branch!r} is not <feat|fix|chore|deps>/<name>")
    if not title.strip():
        raise core.LaunchError("the title is empty")
    if role == "reviewer":
        raise core.LaunchError("--role reviewer runs only inside a pipeline (--plan)")
    if role == "planner":
        raise core.LaunchError("--role planner runs only inside a pipeline (--design)")
    if role == "orchestrator":
        raise core.LaunchError("--role orchestrator runs only inside a pipeline, at --mode auto or yolo")
    kind = agent or config.settings["agent_kind"]
    codex_home = None
    refused = (roles.multiplexer_refusal(kind) if kind in roles.ROLE_KINDS else
               f"--role, --plan, --design and --bug run on {', '.join(roles.ROLE_KINDS)} only; this run's agent is "
               f"{kind} (the agent_kind setting, or --agent claude for this run)")
    if refused:
        raise core.LaunchError(refused)
    design_name = design_text = None
    mockups = {}
    if plan:
        plan_name = Path(plan).name
        if not DESIGN_NAME.fullmatch(plan_name):
            raise core.LaunchError("the plan's file name must be plain and end in .md")
        plan_text = pipeline.document_text(source_clone / Path(plan).expanduser(), "plan", source_clone)
        tasks = pipeline.parse(plan_text)  # a refused plan creates nothing
        named = pipeline.design_of(plan_text)
        if named:
            design_name, design_text = read_design(source_clone, f"docs/decisions/{named}")
            mockups = read_mockups(source_clone, design_name)
        role, verify, model = "coder", tasks[0]["verify"], tasks[0]["model"]
    elif design:
        design_name, design_text = read_design(source_clone, design)
        mockups = read_mockups(source_clone, design_name)
        tasks, role, verify, model = [], "coder", "true", pipeline.PLANNER_MODEL  # verify: unused until the plan names one
    elif bug is not None:
        if not bug.strip():
            raise core.LaunchError("the bug report is empty")
        tasks, role, verify, model = [], "debugger", None, "opus"
        bug_name = f"{time.strftime('%Y-%m-%d')}-{design_slug(branch)}.md"
    elif tasks:
        role, verify, model = "coder", tasks[0]["verify"], tasks[0]["model"]
    contract = roles.get(role)  # raises before any card, like a bad branch
    if contract["done"] == "verify" and not (verify or "").strip():
        raise core.LaunchError(f"--role {role} needs --verify: the command that must pass before muster publishes")
    if contract["done"] != "verify" and verify:
        raise core.LaunchError(f"--role {role} takes no --verify")
    if not shutil.which(config.settings["srt_bin"]):
        raise core.LaunchError(f"--role needs the sandbox runtime: {config.settings['srt_bin']} is not on PATH "
                               f"(https://github.com/jasonrr/forge/blob/main/docs/muster/setup.md#roles)")
    text = (pipeline.coder_brief(tasks[0]) if tasks else pipeline.planner_brief(design_name) if design
            else bug if bug is not None else Path(brief).read_text())
    if not text.strip():
        raise core.LaunchError(f"the brief {brief} is empty")
    origin = core.run(["git", "-C", str(clone), "remote", "get-url", "origin"]).strip()
    match = ORIGIN.search(origin)
    if not match:
        raise core.LaunchError(f"{clone}: origin {origin} is not a GitHub repository")
    repo = match.group(1)
    held = branch_holder(repo, branch) if branch else None  # a Sandboxed holder is named before the network is asked
    try:
        sandboxed = bool(held) and not track.is_ours(runs.load(held))
    except runs.ERRORS:  # a record that cannot be read: the check under the lock decides
        sandboxed = False
    if sandboxed:  # a Full access holder may be retired under the lock: that decides
        raise held_error(repo, branch, held)
    if issue is not None:  # read before any card: a closed issue, a pull request or a failed gh refuses the launch
        found, comments = intake.issue_data(repo, issue)
        if bug is not None:  # the one start that is given the issue's text, once: caller-brief.md keeps it
            text = bug + "\n\n" + pipeline.quoted_issue(repo, found, comments)
    configured = next((b for slug, (_, _, b) in config.repos().items() if slug.lower() == repo.lower()), None)
    base, why = launcher.base_of(clone, base or configured)
    if contract["done"] == "verify" or bug is not None:  # muster publishes this run itself: refuse now, not after the whole task
        try:
            pushes = publish.can_push(repo)
        except (core.CommandError, OSError) as error:  # OSError: no gh on PATH
            raise core.LaunchError(last_line(error)) from error
        if not pushes:
            raise core.LaunchError(f"the login muster publishes with cannot push to {repo}: give it write access, "
                                   f"or change gh_config_dir")
    chosen = config.model_for(kind, model)
    # every model name this run can reach, mapped now: a missing one refuses before any card or worktree
    reach = {chosen}
    if tasks is not None:  # a pipeline: branch fix and standby coder: sonnet; reviewers: reviewer_model; a planner's plan: any model name
        reach |= {pipeline.FIX_MODEL, roles.reviewer_model(repo), *(t["model"] for t in tasks),
                  *(config.MODEL_NAMES if design or bug is not None else ()),
                  *((orchestrator.MODEL,) if mode not in (None, "ask") else ())}
    for each in reach:
        roles.mapped_model(kind, each)
    adapter = core.adapter(kind)
    # only names from reviewer_model or model_names: one typed with --model passes (a Bedrock ARN has a "/")
    if not adapter.PROVIDER_MODELS:
        configured = {roles.mapped_model(kind, t) for t in reach if t in config.MODEL_NAMES}
        if tasks is not None:
            configured.add(roles.reviewer_model(repo))
        if any("/" in m for m in configured):
            raise core.LaunchError(f"a provider/model name from reviewer_model or model_names is for a pi or omp "
                                   f"role; this {kind} role reaches {sorted(m for m in configured if '/' in m)}: "
                                   f"set reviewer_model or model_names to {kind} models")
    chosen = roles.mapped_model(kind, chosen)
    # each start checks again (the adapter's write); here before any card or worktree
    codex_home = adapter.check_role({roles.mapped_model(kind, each) for each in reach}, clone, base)
    if design_name:  # the worktree is cut from the base: its copy would be read, or replaced by an older one
        try:
            published = core.run(["git", "-C", str(clone), "show", f"origin/{base}:docs/decisions/{design_name}"])
        except core.CommandError:
            published = None  # not on the base yet: muster's first commit carries it
        if published is not None and published != design_text:
            raise core.LaunchError(f"docs/decisions/{design_name} on origin/{base} differs from the file given: "
                                   f"push the approved version first")
    for name, mockup in mockups.items():
        path = f"{mockup_folder(design_name)}/{name}"
        try:
            published = core.run(["git", "-C", str(clone), "show", f"origin/{base}:{path}"])
        except core.CommandError:
            published = None
        if published is not None and published != mockup:
            raise core.LaunchError(f"{path} on origin/{base} differs from the file given: "
                                   f"push the approved version first")
        if published is None:  # muster's first commit would leave an ignored file out, with no word
            try:
                core.run(["git", "-C", str(clone), "check-ignore", "-q", "--", path])
            except core.CommandError as error:
                if not str(error).partition("\n")[0].endswith(": exit 1"):
                    raise core.LaunchError(last_line(error)) from error
            else:
                raise core.LaunchError(f"git ignores {path}, so the run would not commit it: change the ignore rule")
    if design_name:  # a mockup the design names is carried or already on the base: none signed off is left behind
        carried = {f"{mockup_folder(design_name)}/{name}" for name in mockups}
        for named in MOCKUP_PATH.findall(design_text):
            path = named.rstrip(".*")  # the end of a sentence or of bold text
            file = path.partition("-mockup/")[2]
            if path in carried or not file.strip(".") or set(file) & set("*{"):  # a folder or a glob: no single file
                continue
            try:
                core.run(["git", "-C", str(clone), "show", f"origin/{base}:{path}"])
            except core.CommandError:
                raise core.LaunchError(f"the design names {path}, which the run would not carry: "
                                       f"put it in {mockup_folder(design_name)}/ (a mockup's name is lower-case letters, "
                                       f"digits and dashes and ends .html or .md)") from None
    if plan:  # the same for the plan: a --plan launch would overwrite a newer one on the base, and merging reverts it
        try:
            published = core.run(["git", "-C", str(clone), "show", f"origin/{base}:docs/plans/{plan_name}"])
        except core.CommandError:
            published = None
        if published is not None and published != plan_text:
            raise core.LaunchError(f"docs/plans/{plan_name} on origin/{base} differs from the file given: "
                                   f"launch from the base's version, or push yours first")
    if design:
        try:  # a plan of that name already there: the planner's file would collide with it
            core.run(["git", "-C", str(clone), "cat-file", "-e", f"origin/{base}:docs/plans/{design_name}"])
        except core.CommandError:
            pass
        else:
            raise core.LaunchError(f"docs/plans/{design_name} is already on origin/{base}: use --plan with it")
    if bug is not None:  # the root cause becomes docs/decisions/<bug_name>, and its plan docs/plans/<bug_name>
        for folder in ("decisions", "plans"):
            try:
                core.run(["git", "-C", str(clone), "cat-file", "-e", f"origin/{base}:docs/{folder}/{bug_name}"])
            except core.CommandError:
                continue
            raise core.LaunchError(f"docs/{folder}/{bug_name} is already on origin/{base}: use another branch name")
    # Every input is checked before the run's id: the plan refuses a bad branch or agent name.
    name = launcher.agent_name("run", f"{repo.split('/', 1)[1]}-{branch.split('/', 1)[-1]}")  # one branch, two repos
    rec = launcher.plan(None, repo, clone, branch, base, title[:40], name,
                        chosen, "", "run", launcher.pane_env(), kind=kind)
    if why:
        launcher.note(rec, why)
    runs.runs_dir().mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as held_lock:  # the run's launch lock, from its first write to its launch
        with open(runs.runs_dir() / "launch.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # one launch at a time reads the run records and draws an id
            card = card or (intake.issue_card(repo, issue) if issue is not None else None)
            if card and (runs.run_dir(card) / "run.json").exists():
                raise core.LaunchError(f"{repo}#{issue} already has run {card}")
            held = branch_holder(repo, branch)
            # unsettled can read GitHub once (at most decisions.CHECKS_WAIT) under this lock: the sweep asks the same question,
            # and a launch that skipped the read could end a run whose merge was not read yet.
            while held and track.is_ours(run := runs.load(held)):
                if not track.retire_removed(held, run, time.time(), "a Sandboxed run took the branch"):
                    break
                held = branch_holder(repo, branch)
            if held:
                run = runs.load(held)
                if track.is_ours(run):
                    presence = track.worktree_presence(run)
                    if presence == "unavailable":
                        raise core.LaunchError(f"{repo} {branch} already has run {held} (Full access): {track.UNAVAILABLE}")
                    if presence == "removed":
                        raise core.LaunchError(f"{repo} {branch} already has run {held} (Full access): the release of its merged "
                                               f"pull request is not settled, or GitHub could not be asked; answer the Release "
                                               f"request, or use a new branch")
                raise held_error(repo, branch, held)
            # ponytail: a launch killed between here and runs.create leaves runs/<card>/ holding only its launch.lock and
            # the session's empty inbox folders.
            # Nothing reads a run folder with no run.json (runs.flush, states.sweep, status, cleanup), and the retry
            # draws a new id. Remove such a folder by hand if one ever matters.
            card = card or runs.new_id()
            directory = runs.run_dir(card)
            held_lock.enter_context(launcher.launch_lock(directory))  # it makes the folder
            rec.update(owner=card, settings=str(directory / "settings.json"))
            run = {"card": card, "repo": repo, "clone": str(clone), "branch": branch, "base": base, "title": title,
                   "launch": rec}
            if issue is not None:
                run["issue"] = issue
            if deploy is not None:
                run["deploy"] = deploy
            if mode is not None:
                run["mode"] = mode
            if lands is not None:
                run["lands"] = lands
            rec.update(tools=list(roles.get(role)["tools"]), env=role_env(card, kind, codex_home, rec["settings"]),
                       **role_inbox(kind, rec["settings"]))
            run.update(role=role, verify=verify, **({"codex_home": str(codex_home)} if codex_home else {}))
            steps = None
            if tasks is not None:  # in run.json, the commit point: never a pipeline run without its state
                run["pipeline"] = True
                steps = pipeline.new_state(tasks, design=design_name if design else None,
                                           bug=bug_name if bug is not None else None)
                if plan:
                    run["plan"] = f"docs/plans/{plan_name}"
                    (directory / "plan.md").write_text(plan_text)  # audit copy, and what pipeline.place_docs writes
                if design_name:
                    run["design"] = f"docs/decisions/{design_name}"
                    (directory / "design.md").write_text(design_text)  # what place_design or place_docs writes
                if mockups:
                    (directory / "mockups").mkdir(exist_ok=True)
                    for name, mockup in mockups.items():
                        (directory / "mockups" / name).write_text(mockup)  # what place_mockups writes
                    run["mockups"] = [f"{mockup_folder(design_name)}/{name}" for name in mockups]
            # A role run is stored from its launch, as a pipeline is
            runs.create(card, states.start(card, {**run, "pipeline_state": steps}) if steps is not None
                        else states.start(card, run))
            (directory / "caller-brief.md").write_text(text)  # what a recover rebuilds the brief from
        try:
            if tasks is not None:
                pipeline.begin(run, pipeline.load(card))  # its first session saves launched
                if runs.load(card).get("launched"):  # stored working only once the records read it
                    states.move(card, "working")
                run = {**runs.load(card), "state": run.get("state")}  # the launch's outcome, which run.json does not keep
            else:
                run = relaunch(run, text)
                if run.get("launched"):  # stored working only once the records read it, as for a pipeline
                    states.move(card, "working")
        except stopping.Cancelled:
            raise
        except BaseException as error:  # a killed launch (Ctrl-C, a caller's timeout) still blocks its run
            stopping.check(card)
            step = run["launch"].get("phase") or "launch"
            reason = f"launch failed at {step}: {' '.join(str(error).split()) or type(error).__name__}"
            try:
                launcher.report_failure(card, step, error)
            except runs.ERRORS as block_error:
                reason += f"; could not block {card}: {' '.join(str(block_error).split())}"
            if not isinstance(error, runs.ERRORS):
                raise
            raise core.LaunchError(reason) from None
        stopping.check(card)
        take_drafts(run)
        return run


def take_drafts(run):
    """Remove the plan, the design and its mockups this run was given from the clone: left there, they block the pull that brings
    the merged ones back. The run folder has the copy, so a file goes only when its text is that copy's and git neither
    tracks nor ignores it. Never raises: the launch has worked."""
    directory = runs.run_dir(run["card"])
    given = [(run[key], directory / f"{key}.md") for key in ("plan", "design") if run.get(key)]
    given += [(path, directory / "mockups" / Path(path).name) for path in run.get("mockups", [])]
    for path, copy in given:
        try:
            draft = Path(run["clone"]) / path
            if draft.is_file() and core.run(
                    ["git", "-C", run["clone"], *publish.SAFE, "ls-files", "--others", "--exclude-standard", "--",
                     path]).strip() and draft.read_text() == copy.read_text():
                draft.unlink()
        except runs.ERRORS as error:
            runs.log(f"{run['card']} launch: {path} stays in the clone: {' '.join(str(error).split())}")
    if run.get("mockups"):
        folder = (Path(run["clone"]) / run["mockups"][0]).parent
        with contextlib.suppress(OSError):  # not empty: what stays was logged, or is not this run's
            folder.rmdir()


def held_error(repo, branch, held):
    who = 'Full access' if track.is_ours(runs.load(held)) else states.standing(held) or 'no stored state'
    return core.LaunchError(f"{repo} {branch} already has run {held} ({who}); use a new branch, or `muster recover {held}`")


def branch_holder(repo, branch):
    """The id of a run that holds this branch and has not ended for good; or None. A Sandboxed run: its stored state
    is not gone. A Full access run: its retirement is not finished (run.json "retired" "archived", track.end)."""
    from . import status

    omitted = []
    for card, run, _ in status.records(omitted, all_runs=True):
        if (str(run.get("repo", "")).lower(), run.get("branch")) != (repo.lower(), branch):
            continue
        if track.is_ours(run):
            held = not (run.get("retired") or {}).get("archived")
        else:
            held = bool(run.get("role") or run.get("pipeline")) and states.standing(card) != "gone"
        if held:
            return card
    if omitted:
        raise core.LaunchError("The run list could not be read completely")
    return None


def read_design(clone, design):
    """(file name, text) of a design file, or LaunchError: checked before the run's id."""
    from . import pipeline  # lazy: pipeline imports adhoc at the top of the module

    source = clone / Path(design).expanduser()
    if not DESIGN_NAME.fullmatch(source.name):
        raise core.LaunchError("the design's file name must be plain and end in .md")
    text = pipeline.document_text(source, "design", clone)
    if not text.strip():
        raise core.LaunchError(f"the design {design} is empty")
    return source.name, text


def mockup_folder(design_name):
    return f"docs/decisions/{design_name.removesuffix('.md')}-mockup"


def read_mockups(clone, design_name):
    """{file name: text} of the design's mockup folder, or LaunchError: checked before the run's id."""
    from . import pipeline  # lazy: pipeline imports adhoc at the top of the module

    folder, found = clone / mockup_folder(design_name), {}
    try:
        sources = sorted(f for f in folder.iterdir()
                         if MOCKUP_NAME.fullmatch(f.name) and f.is_file() and not f.is_symlink()
                         ) if folder.is_dir() and not folder.is_symlink() else []
    except OSError as error:
        raise core.LaunchError(f"{mockup_folder(design_name)} cannot be read: {error.strerror}") from None
    if sources:
        if len(sources) > 12:
            raise core.LaunchError("the design has more than 12 mockups")
        for source in sources:
            try:
                found[source.name] = pipeline.document_text(source, "mockup", clone)
            except core.LaunchError as error:
                raise core.LaunchError(f"the mockup {source.name}: {error}") from None
    return found


def design_slug(branch):
    """The slug of the design a bug's root cause becomes: the branch after its first slash, issue-<n> for a number."""
    tail = re.sub(r"[^A-Za-z0-9._-]+", "-", branch.split("/", 1)[-1]).strip("-._") or "bug"
    return f"issue-{tail}" if tail.isdigit() else tail


def read_bug(path):
    """The text of a bug report file, or LaunchError: checked before any card."""
    from . import pipeline  # lazy: pipeline imports adhoc at the top of the module

    try:
        text = pipeline.document_text(Path(path).expanduser(), "bug report")
    except core.LaunchError as error:
        raise core.LaunchError(f"the bug report {path} cannot be read: {error}") from None
    if not text.strip():
        raise core.LaunchError("the bug report is empty")
    return text


def launch(args):
    plan, design, bug = getattr(args, "plan", None), getattr(args, "design", None), getattr(args, "bug", None)
    given = "--plan" if plan else "--design" if design else "--bug" if bug else None
    why = ("give one of --brief, --plan, --design or --bug"
           if len([x for x in (args.brief, plan, design, bug) if x]) != 1
           else f"{given} takes no --role, --verify or --model: the plan names them"
           if given and (getattr(args, "role", None) or getattr(args, "verify", None) or args.model) else None)
    if why:
        print(f"muster launch: {why}", file=sys.stderr)
        return 1
    core.prepare_env()
    config.require()
    try:
        run = launch_run(args.cwd, args.branch, args.title, args.brief, args.base,
                         args.model, getattr(args, "role", None), getattr(args, "verify", None), plan, design,
                         getattr(args, "agent", None), bug=read_bug(bug) if bug else None,
                         issue=getattr(args, "issue", None), mode=getattr(args, "mode", None))
    except runs.ERRORS as error:
        print(f"muster launch: {' '.join(str(error).split())}", file=sys.stderr)
        return 1
    print(json.dumps({"api": core.API, **run}))
    return 0


def caller_brief(directory):
    """The caller's own brief: saved at launch, or for an older run the audit copy without its footer."""
    if (directory / "caller-brief.md").is_file():
        return (directory / "caller-brief.md").read_text()
    return (directory / "brief.md").read_text().split("\n## This run: ", 1)[0]


def recover(card, resend=False, adopt=False, state=None):
    """Resume a failed launch of one run. 0 once its brief is delivered; the reason on stderr otherwise. state: the
    stored state the human names for a run that has none, or whose records do not fit the stored one. The block
    (run.json blocked) follows the name: a state that is always blocked gets one if it has none, a name that says the
    run goes on or has ended loses it, any other keeps it."""
    directory = runs.run_dir(card)
    if not (directory / "run.json").is_file():
        print(f"recover {card}: no run {directory}", file=sys.stderr)
        return 1
    step = "record"
    try:
        with launcher.launch_lock(directory):
            stopping.check(card)
            run = runs.load(card)
            if state is None:
                for req in decisions.for_run_card(card, "question"):
                    what = f"record_check:{req['id']}"
                    if (req["status"] == "answered" and req.get("release", {}).get("ask") == "not-live"
                            and (run.get("tries") or {}).get(what, {}).get("n", 0) >= states.TRIES):
                        from . import release  # lazy: release imports adhoc

                        with release.held():
                            states.worked(card, what)
                            release.settle_failed(req["release"]["repo"], release.load(req["release"]["repo"]))
                        return 0 if decisions.load(req["id"])["status"] == "done" else 1
            if not (run.get("role") or run.get("pipeline")):  # a record of the old builder
                print(f"recover {card}: a run with no role is not resumed: muster starts no such run now", file=sys.stderr)
                return 1
            if state is not None:  # the human names the run's stored state: one its records fit
                names = [s["name"] for s in states.STATES if s["name"] != "gone"]
                now_ = states.stored(card)
                got = states.check(card, time.time(), None, confirm=False)
                if now_ is not None and now_.get("next") is not None:
                    print(f"muster recover: {card}: a move to {now_['next']['to']} is cut off; run muster recover {card} "
                          "first, or archive the run")
                    return 1
                has_name = (now_ or {}).get("name")
                if state not in names or not got or not states.fits(state, got[3]) or (
                        has_name is not None and states.fits(has_name, got[3])):
                    print(f"muster recover: {card}: --state {state} refused: stored {has_name}; a run takes a new state "
                          "only when its records do not fit the stored one, and only a state they fit")
                    return 1
                states.write_state(card, name=state, since=time.time(), count=(now_ or {}).get("count", 0), next=None)
                if state in states.BLOCKED:
                    if not states.blocked(card):
                        states.block(card, {"kind": "capability" if state == "launch-failed" else "needs_input",
                                            "text": f"A person named this state: {state}"})
                elif state in ("launching", "working", "deciding-merge", "finished", "revising", "recorded", "dismissed"):  # it goes on, or ended
                    states.block(card, None)
                states.clear(card, "differs")
                states.clear(card, "unread")
                print(json.dumps({"card": card, "state": state}))
                return 0
            if isinstance(state := run.get("state"), dict):  # a stuck move, or a once effect the human asks for again
                lost = [p for p in run.get("problems") or [] if p["kind"] == "lost" and p.get("redo")]
                # A stored move to finish is the whole recover: no launch is resumed, so recoverable() is not asked.
                if state.get("next") or (resend and lost):
                    ok = True
                    if state.get("next"):
                        stopping.check(card)
                        states.write_state(card, next={**state["next"], "tries": 0})
                        ok = states.finish(card)
                        # finish tells of a once effect cut off before it was reported: read the problems again
                        lost = [p for p in runs.load(card).get("problems") or [] if p["kind"] == "lost" and p.get("redo")]
                    if resend and lost:
                        for p in lost:
                            stopping.check(card)
                            effects.EFFECTS[p["redo"]["effect"]][1](card, p["redo"]["args"], p["redo"]["n"])
                        states.clear(card, "lost")
                    if not ok:
                        print(f"recover {card}: {states.stored(card)['next']['error']}", file=sys.stderr)
                    return 0 if ok else 1
            step = "card"
            status = launcher.recoverable(card)
            if run.get("pipeline"):
                from . import pipeline  # lazy: pipeline imports adhoc at the top of the module

                step = "launch"  # a launch that failed before its first session: launched is false, the flush waits
                pipeline.begin(run, pipeline.load(card))
                state = pipeline.load(card)
                for rec in state["sessions"]:  # launcher.ensure reads these keys, as for any run
                    if (rec.get("prompt") or {}).get("state") not in multiplexers.DELIVERED:
                        rec["resend"] = rec.get("resend", False) or resend
                        rec["adopt"] = rec.get("adopt", False) or adopt
                pipeline.ensure_sessions(run, state)
                run["launched"] = True  # a crash between "prompt delivered" and this save left nothing to advance it
                runs.patch(card, launched=True)
                if (states.stored(card) or {}).get("name") in ("launching", "launch-failed"):
                    states.move(card, "working", {"status": "ready"}, ["set_blocked"])
                elif status == "blocked":
                    effects.EFFECTS["set_blocked"][1](card, {"status": "ready"}, 0)
                stopping.check(card)
                take_drafts(run)
                print(json.dumps({"card": card, "state": "resumed; the flush advances the pipeline"}))
                return 0
            step = "pull requests"
            prs = launcher.pull_requests(run["repo"], run["branch"])
            if prs:
                raise launcher.LaunchFailure("refused", f"{prs[0]} is already open or merged from {run['branch']}; "
                                                    f"nothing to relaunch")
            # The recorded env pairs were fixed at launch; muster's home may have moved since.
            run["launch"]["env"] = role_env(card, core.kind_of(run["launch"]), run.get("codex_home"),
                                            run["launch"].get("settings"))
            if run["launch"].get("settings"):
                run["launch"].update(role_inbox(core.kind_of(run["launch"]), run["launch"]["settings"]))
            if resend:
                run["launch"]["resend"] = True
            if adopt:
                run["launch"]["adopt"] = True
            step = "launch"
            text = caller_brief(directory)
            run = relaunch(run, text)
            if (states.stored(card) or {}).get("name") in ("launching", "launch-failed"):
                states.move(card, "working", {"status": "ready"}, ["set_blocked"])
            elif status == "blocked":
                effects.EFFECTS["set_blocked"][1](card, {"status": "ready"}, 0)  # once: recover never blocks again (report_failure)
    except stopping.Cancelled as error:
        print(f"recover {card}: {error}", file=sys.stderr)
        return 1
    except runs.ERRORS as error:
        if stopping.pending(card):
            print(f"recover {card}: Stop requested", file=sys.stderr)
            return 1
        if step == "launch":
            step = run["launch"].get("phase") or step
        print(f"recover {card}: failed at {step}: {' '.join(str(error).split())}", file=sys.stderr)
        if step not in ("record", "card") and getattr(error, "kind", None) != "busy":
            with contextlib.suppress(*runs.ERRORS):
                launcher.report_failure(card, step, error)
        return 1
    print(json.dumps({k: run.get(k) for k in ("card", "pane", "worktree", "state")}))
    return 0


def hook(args):
    """A hook of the run's pane. Never fails the agent; prints only a denied approval request's decision."""
    card, event = args.card, args.event
    if event == "session-end" and getattr(args, "orchestrator", False):
        return 0  # issue 174: its end is not the coder's, and a finish would publish a standby coder's half-done work
    return handle(card, event, sys.stdin)


def handle(card, event, stream):
    """`muster hook`'s work for one event, its payload read from stream: a pane's hook (hook, stdin) and a shut-in
    pi or omp role's event file (events.drain) both land here. Never fails the agent."""
    try:
        payload = claude.payload(event, stream.read())
        at = payload.get("at") if type(payload.get("at")) in (int, float) else None
        if event == "session-end":
            launcher.session_ended(runs.run_dir(card), payload, at=at)
            bridge.settle(card, payload, before=at)
        if claude.ignore(event, payload):
            return 0  # /clear ends a session, but the agent keeps working in the same pane
        if claude.asked_by_shell(event, payload) and not core.adapter(core.kind_of(runs.load(card).get("launch"))).DIALOG:
            return 0  # the agent's own ask command finished: no answer, its wait stays open
        progress.hooked(card, event, payload)  # the status message's evidence; never raises
        if payload.get("hook_event_name") in ("Heartbeat", "SubagentActivity"):
            return 0  # evidence only (progress.hooked)
        if event == "permission":  # before the outbox: it waits, and prints only a decision
            core.prepare_env()
            return bridge.wait(runs.run_dir(card), as_link(runs.load(card)), payload)
        if event == "prompt":
            try:  # before the early return: the pane may have ended a dialog muster still holds open
                # Not here for a shut-in pi or omp role: its prompt's file is taken later than it was written, so
                # events.take settles only what was asked before then.
                if not events.walled(runs.load(card)):
                    bridge.settle(card, payload)
            except Exception as error:  # noqa: BLE001 - a hook never fails the agent
                runs.log(f"{card} hook settle: {error}")
            launcher.prompt_seen(runs.run_dir(card), payload, at=at)  # the launch's evidence that its brief arrived
        # ponytail: one read of the open requests at each tool call; keep the wait's id in run.json if a hook gets slow
        if event == "prompt" and not decisions.wait(card) and not runs.pending(card):
            return 0  # every PostToolUse lands here: nothing open, nothing queued, nothing to do
        core.prepare_env()
        if event == "notification" and claude.approval(payload):  # denied before, too: no proposal could be saved
            runs.log(f"{card} hook {event}: approval request denied: {events.NO_APPROVAL}")
            return events.deny(events.NO_APPROVAL)
        if event == "notification" and claude.ask(payload) is not None:
            with contextlib.suppress(OSError):
                bridge.write_pin(runs.run_dir(card), None)  # always None since the design flow went
        queued = runs.pending(card)
        if not (event == "prompt" and queued and queued[-1].name.endswith("-prompt.json")):
            events.enqueue(card, event, claude.detail(payload), payload)  # one queued prompt is enough
        return 0  # saved, not delivered: the finish runs the verify command, which no 30 s hook can wait for
    except Exception as error:  # a hook must never crash the agent; the flush retries what was saved
        with contextlib.suppress(Exception):
            runs.log(f"{card} hook {event}: {error}")
    return 0
