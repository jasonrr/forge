"""adhoc: the ad-hoc route. An ad-hoc herdr coding run gets a subscribed run card before it launches. Its waits, its
session end and a turn end with a finished pull request become verified kanban events that ping the
human and wake the agent.

  launch --cwd <clone> --branch <type>/<name> --title <t> --brief <file> [--base <branch>] [--model m] [--role coder|debugger] [--verify <command>] [--agent claude|codex|pi|omp]
      [--plan <file> | --design <file> | --bug <file>]   a pipeline run instead of a brief (muster.pipeline)
      [--issue <n>]   the run's pull request closes the issue; --branch may then be left out
      (--base defaults to the repos entry's @base, else origin's default branch, else main)
      the run card (key run:<repo>:<branch>), then <data dir>/runs/<card>/run.json, then the
      notify+wake subscription, then launcher.ensure: a trusted herdr worktree, an agent pane (its own
      --settings carry the hooks) started with no task, then its brief as the first prompt (brief.md
      keeps a copy for audit; run.json's "launch" is the resumable record)
  recover <card> [--resend] [--adopt]   resume a failed launch where its record stops
  hook --card <card> <event>            the pane's hooks: save the event to the run's outbox, then deliver it
  flush                                 cron, every minute: deliver or ack every saved event; find missed hooks

A turn end is not success. `stop` completes the run card only when exactly one open or merged, non-draft pull request
from the run's branch (in the run's own repository: never a fork's, muster.pulls) into its base has the worktree's
HEAD as its head and no tracked file is changed; otherwise it pages no one, because a turn also ends while background
work runs. The human is paged when the agent asks (a permission prompt or AskUserQuestion, as in
events), when its session ends unfinished, and when herdr shows it idle for IDLE_AFTER with no
finished pull request (the flush). Unknown (a failed gh, git or hermes call) moves nothing: the event
stays in outbox/ and the next hook or flush tries it again. A delivered event is kept in sent/ until
every notify+wake subscription of the card it moved has pinged the human and claimed the wake past
that card's newest blocked or completed event. The claim is the gateway's, before the wake runs: it
proves the human was told, not that the agent's turn ran.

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
    roles,
    runs,
    sandbox,
    sendback,
    states,
    track,
)

IDLE_AFTER = 10 * 60
BRANCH = re.compile(r"(feat|fix|chore|deps)/[a-z0-9][a-z0-9._-]*")
ORIGIN = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
STALLED = "The revision is not finished and its agent has stopped: "  # opens its wait card's text (close_note_wait)
IDLE = "The agent has been idle for "  # opens the idle page's text (end_wait)
DESIGN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.md")


def verify(run):
    """(pull request, None) when the run's pull request is its finished result, else (None, why).

    Raises CommandError when git or gh cannot answer: unknown is never success.
    """
    tree = run["worktree"]
    # A role worktree is asked through the git directory recorded at launch, never through its own .git file.
    git = publish.git_of(run) if run.get("role") else ["git", "-C", tree]
    head = core.run([*git, "rev-parse", "HEAD"]).strip()
    dirty = core.run([*git, "status", "--porcelain", "--untracked-files=no"]).strip()
    prs = [pr for pr in pulls.of_branch(run["repo"], run["branch"]) if pr["state"] in ("OPEN", "MERGED")]
    if len(prs) != 1:
        return None, ("there is no open pull request yet" if not prs
                      else f"{len(prs)} pull requests are open from this branch")
    pr = prs[0]
    if pr["baseRefName"] != run["base"]:
        return None, f"{pr['url']} targets {pr['baseRefName']}, not {run['base']}"
    if pr["isDraft"]:
        return None, f"{pr['url']} is still a draft"
    if pr["headRefOid"] != head:
        return None, f"the newest commits are not pushed to {pr['url']}"
    if dirty:
        return None, "some changes are not committed"
    return pr, None


def ended(run):
    """When the run's last pull request was merged or closed (epoch seconds), or None: one is open, or it has none."""
    prs = pulls.of_branch(run["repo"], run["branch"])
    if not prs or any(pr["state"] == "OPEN" for pr in prs):
        return None
    return max(datetime.fromisoformat(pr["closedAt"].replace("Z", "+00:00")).timestamp() for pr in prs)


def end_wait(run):
    """Queue the close of a wait card whose pull request was merged or closed after it opened (issue 170): no event of
    the pane says so. A question asked after that still stands. An unfinished run keeps its wait, as its agent may
    still need the answer, except an ad-hoc run's idle page: that closes, and a stop then checks whether the merge
    finished the run. A failure never holds up the run's other events.
    ponytail: one GitHub read a minute per open wait card."""
    card, marker = run["card"], runs.run_dir(run["card"]) / core.WAIT_KIND
    try:
        if not marker.exists() or runs.pending(card):
            return
        at = ended(run)
        if at is None or at < marker.stat().st_mtime:
            return
        over = events.status(card) in ("done", "archived")
        if not over and (run.get("role") or run.get("pipeline") or not wait_says(marker.parent, IDLE)):
            return
        runs.enqueue(card, "ended", "the pull request was merged or closed")
        if not over:
            runs.enqueue(card, "stop", "the pull request was merged or closed")
    except runs.ERRORS as error:
        runs.log(f"{card} wait card: {error}")


def as_link(run):
    """The run as events and bridge read it: there an "issue" key marks the old builder's links file."""
    return {k: v for k, v in run.items() if k != "issue"}


def completion(pr):
    """The args and effects (muster/effects.py) that complete a run card with its pull request: the pipeline's move to
    finished runs them, and complete() runs them for any other run."""
    merged = pr["state"] == "MERGED"
    # One line (the board keeps a completion's first summary line only), stating only what gh said.
    # Provenance stays on the card's links comment and in run.json.
    # No ping for an open one: the status message says the review started (as events.move done).
    args = {"status": "done", "text": f"Merged: {pr['url']} (not checked live)" if merged else progress.opened(pr["url"]),
            "wake": not merged, "event": "complete"}
    if merged:  # merged is no longer waiting for a review
        return args, ["set_card", "close_wait"]
    return {**args, "name": "review", "url": pr["url"], "at": time.time()}, ["set_card", "close_wait", "touch"]


def complete(run, pr):
    events.moved(run["card"], ("working",), "finished", *completion(pr))
    return run["card"]


def apply(card, args, names):
    """The effects named, in order, recorded in no move: for a run whose step makes no move."""
    for name in names:
        effects.EFFECTS[name][1](card, args, 0)


def clear_dead_claim(directory):
    """An empty wait marker is a claim whose creator died before recording its card. Under the run
    lock no other hook can be mid-create, so clear it; the entry's fixed key finds that card."""
    path = directory / core.WAIT_KIND
    if path.is_file() and not path.read_text().strip():
        path.unlink()


def note_text(role):
    return f"The {role} is blocked: "


def wait_says(directory, *phrases):
    """Whether the open wait card's own block text holds one of these phrases: it says what opened the card."""
    wait = runs.wait_card(directory)
    return bool(wait) and any(phrase in c["body"] for phrase in phrases
                              for c in json.loads(core.kanban("show", wait, "--json"))["comments"])


def close_note_wait(run, directory, event, always=False):
    """Closes the open wait card when a blocked note (issue 161) or a stalled revision (issue 167) opened it, or always.

    Cut test: a prompt closes any wait, but a finished pipeline's prompt closes none unless its coder's Blocked request is
    open (deliver), and a block cleared by a later turn sends no prompt it would be closed by. That wait would stay
    open, and its marker swallows the next block.
    The card's own block text says whose it is, so nothing is kept here and a retry decides the same way. A
    question's wait is not the note's, so a turn end does not close it."""
    notes = (STALLED, note_text(run["role"])) if run.get("role") else (STALLED,)
    if always or wait_says(directory, *notes):
        status = events.status(run["card"])
        if status == "done":  # a role that asked during a revision goes on with it
            events.moved(run["card"], ("asking",), "revising", {"event": event}, ["close_wait"])
        elif run.get("pipeline") or status != "ready" or not runs.wait_card(directory):
            # A pipeline's answer moves in its own steps (pipeline.answered). A blocked run card (session-end) still
            # asks after this close, and with no wait card open there is nothing the answer ends: no move.
            events.close_wait(directory, event)
        else:  # the human's own words reached the agent, and the run card is ready: the records read working
            events.moved(run["card"], ("asking",), "working", {"event": event}, ["close_wait"])


def stalled(run, directory, entry, why):
    """A revision whose agent stays stopped (issue 167): its agent is told why once, then the human is."""
    # The agent cannot read muster's data dir (roles.hidden), so its nudge names no verify.log.
    told = why.replace(whole_output(run), "(run the verify command yourself to see the whole output)")
    why, told = (core.display(decisions.redact(text)) for text in (why, told))  # each can hold a command's last line
    if entry.get("nudge"):
        text = config.prompt("revision-nudge", request=entry["nudge"], why=json.dumps(told, ensure_ascii=True))
        failed = decisions.type_prompt(entry["nudge"], decisions.run_of(run["card"]), text)
        if failed:  # the idle clock runs on: with no nudge delivered, the human is told next (issue #398)
            runs.log(f"{run['card']} stalled: {failed}")
        else:  # only a delivered nudge lets the next stop end the revision at the head sent back (stall)
            path = directory / "idle.json"
            idle = read_idle(path)
            if idle.get("request") == entry["nudge"]:
                core.save_json(path, {**idle, "delivered": True})
        return None
    events.moved(run["card"], ("revising",), "asking", {"detail": f"{STALLED}{why.rstrip('.')}.", "key": entry["key"]},
                 ["open_wait"])
    return runs.wait_card(directory)


def deliver(run, entry):
    """One saved event's kanban moves, each read back. Returns the card whose notifier event must be
    acked, or None when the move raised none. Safe to repeat: every move reads state first."""
    card, event, directory = run["card"], entry["event"], runs.run_dir(run["card"])
    # run state: asking
    # (muster/states.py); after the pull request ended nothing asks the human and the run still reads asking, issue #397
    if event == "ended":  # before the archived check: an archived run card's wait card closes too
        events.close_wait(directory, event)
        run_card_status, path = events.status(card), directory / "idle.json"
        if run_card_status == "done":  # the human is asked anew about a reopened pull request's stopped revision
            path.unlink(missing_ok=True)
        elif run_card_status != "archived" and (idle := read_idle(path)):
            # An ad-hoc run's idle page (end_wait). Its "paged" mark goes with it, and "ended" holds the next page until
            # the pull request is open again (reconcile, issue #225).
            core.save_json(path, {"seq": idle.get("seq"), "since": int(time.time()), "ended": True})
        return None
    run_card_status = events.status(card)
    if run_card_status == "archived":
        return None
    if run.get("pipeline") and run_card_status != "done" and event in ("stop", "idle", "session-end"):
        return None  # the flush advances a pipeline run (pipeline.advance)
    if event == "proposal":
        events.post_proposal(card, entry["proposal"])
        return None  # a comment is no notifier event: nothing to ack
    if event == "design":
        events.review(card, entry["proposal"], run.get("title"))
        return None  # wake only: Hermes retries the wake itself, and there is no ping to ack
    if event == "prompt":
        # A pipeline owns its wait card (pipeline.page, answered), but not the one a blocked note opened. With no marker
        # there is no card to own: a stop that failed to open one still left a revision asking (issue #171). When
        # the run asks with a Blocked request, the prompt answers the note, whatever card is open, as a typed answer does
        # (answer_blocked). An open request is no test: the prompt's own hook ended it already (bridge.settle). The mark
        # alone is none either: a move that failed leaves it, and the stored state is then not asking. Both are read from
        # the disk, as a stop of this same drain may have changed them.
        asks = runs.load(card).get("blocked_request") and (states.stored(card) or {}).get("name") == "asking"
        close_note_wait(run, directory, event,
                        always=not run.get("pipeline") or not (directory / core.WAIT_KIND).exists() or bool(asks))
        return None
    clear_dead_claim(directory)
    if event == "notification":
        if run.get("pipeline") or run_card_status not in ("ready", "blocked", "done"):
            # A pipeline's steps own its waits (pipeline.page); a card in any other status gets no wait card.
            events.open_wait(directory, as_link(run), entry["detail"], entry["key"], entry.get("ask"),
                              entry.get("proposal"), entry.get("bridged", False))
        else:  # the stored state follows the wait card: working or revising > asking
            events.moved(card, ("working", "revising"), "asking",
                         {"detail": entry["detail"], "key": entry["key"], "ask": entry.get("ask"),
                          "proposal": entry.get("proposal"), "bridged": entry.get("bridged", False)}, ["open_wait"])
        card = runs.wait_card(directory)
        # A wait muster pages itself has no subscription, so no notifier event to ack.
        return card if card and json.loads(core.kanban("notify-list", card, "--json")) else None
    role = run.get("role")
    if run_card_status == "done":
        if role:
            # A coder's revision after a send-back is published the same way, then re-reviewed as any run's.
            result, why = finish(run)
            if not result or "report" in result:
                if why:  # issue 149: this return said nothing, and the revision stayed unreviewed
                    runs.log(f"{card} {event}: the revision is not published and verified yet: {why}")
                reason = blocked_reason(roles.resolve(run))
                if reason is None:
                    if event == "stalled":
                        return stalled(run, directory, entry, why or "there is no result")
                    close_note_wait(run, directory, event)  # the note is gone: so is its wait
                elif ended(run) is None:  # else nobody waits: issue 170
                    # Issue 161: the run card is done, so no idle page follows (reconcile). The role's own note is a
                    # wait, as on a first build's idle page. One card: a later event finds the marker.
                    progress.touch(card, "blocked")  # progress.state reads it
                    events.moved(card, ("revising",), "asking", *with_blocked_request(
                        run, {"detail": f"{note_text(role)}{core.display(reason).rstrip('.')}.", "key": entry["key"]},
                        ["open_wait"]))
                    return runs.wait_card(directory) or card
                return card
            close_note_wait(run, directory, event)  # a verified revision is not blocked
        # A late hook, or a redelivery after a kill: its completion still needs its ack. After a delivered
        # send-back a verified revision is a new review card, and that card is the one to ack.
        # nudged once, the nudge delivered, and still stopped at the head sent back: the revision ends with a review card
        # for that head. An undelivered nudge asks the human instead (issue #398)
        review, why = decisions.rereview(card, run, again=event == "stalled" and entry.get("again", False))
        if why:
            runs.log(f"{card} {event}: no re-review yet: {why}")  # a Stop with a dirty tree is normal mid-work
            if event == "stalled" and not why.startswith(decisions.BUSY_RUN):  # busy: the next flush's revised()
                return stalled(run, directory, entry, why)
        if review:
            close_note_wait(run, directory, event)  # a revision under review is not stalled
        return review or card
    pr, why = finish(run) if role else verify(run)
    if pr:
        return complete_report(run, pr) if "report" in pr else complete(run, pr)
    if event == "stop":  # a turn end is not success, and not a wait: the flush pages if it stays idle
        runs.log(f"{card} {event}: not finished yet: {why}")  # issue 364: as the done branch logs it
        return None
    if event == "idle":
        events.moved(card, ("working",), "asking", *with_blocked_request(
            run, {"detail": f"{entry['detail']} and is not finished: {why}.", "key": entry["key"]}, ["open_wait"]))
        return runs.wait_card(directory)
    # session-end: the agent is gone without a finished pull request.
    events.close_wait(directory, event)
    if run_card_status == "ready":
        events.moved(card, ("working",), "asking", {"status": "blocked", "ping": True, "event": event,
                                                    "text": f"The agent's session ended without a finished pull request: {why}."},
                     ["set_card"])
    return card


def read_idle(path):
    try:
        idle = json.loads(path.read_text()) if path.is_file() else {}
    except ValueError:  # cut short by a crash: restart the clock
        idle = {}
    return idle if isinstance(idle, dict) else {}


def reconcile(run):
    """The backstop for a hook that never ran, and the page for an agent that stopped unfinished.

    Only while the run card is ready, nothing is queued and no wait card is open but one runs.multiplexer_block opened. The
    multiplexer shows the pane's agent: gone -> session-end; blocked -> runs.multiplexer_block; newly idle -> stop (completes it
    if its pull request is finished, else silent); idle and unchanged for IDLE_AFTER -> idle (pages). A
    page that closed with its pull request (deliver, "ended") comes back only once a pull request is open again.
    """
    card, directory = run["card"], runs.run_dir(run["card"])
    if not run.get("launched") or runs.owned(card):
        return
    if (directory / core.WAIT_KIND).exists() and not run.get("multiplexer_blocked"):  # a hook's wait: the hook closes it
        return
    if events.status(card) != "ready":
        return
    agent = multiplexers.of(run.get("launch")).agent(run["pane"])  # a multiplexer failure raises: unknown, try at the next flush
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
        runs.multiplexer_block(card, directory, agent, run.get("multiplexer_blocked"), flag)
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
        if idle.get("ended") and ended(run) is not None:  # as stall: it can be reopened, look again after IDLE_AFTER
            core.save_json(idle_file, {**idle, "since": int(time.time())})
            return
        runs.enqueue(card, "idle", f"{IDLE}{IDLE_AFTER // 60} minutes")
        core.save_json(idle_file, {**idle, "paged": True})  # after: a crash between the two pages twice, not never


def branch_heads(run):
    """(git, head, tip): the run's git command, its worktree's commit, and its branch's newest commit on GitHub (the
    worktree's own when the branch is deleted there, or git cannot read it: logged)."""
    git = publish.git_of(run) if run.get("role") else ["git", "-C", run["worktree"]]  # as verify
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
    if run.get("role"):
        publish.guard(run)
    core.run([*git, *publish.SAFE, *publish.HELPER, "fetch", "-q", "origin", branch], env=publish.bot_env())
    core.run([*git, *publish.SAFE, "merge", "-q", "--ff-only", "--no-autostash", "--no-overwrite-ignore", tip],
             env=publish.repo_only_env() if run.get("role") else None)
    if core.run([*git, "rev-parse", "HEAD"]).strip() != tip:  # git calls an older commit "already up to date"
        raise core.LaunchError(f"the worktree has commits that {run['branch']} on GitHub does not have: they are not "
                               f"pushed, or the branch was reset there")
    return True


def revised(run):
    """The flush's look at a closed run that was sent back, for what its own stop missed. Three things:

    - A revision with no re-review (issue 149): right after the push GitHub still shows the pull request's old head, so
      finish fails once, and an idle pane sends no later event. decisions.rereview repeats its create, which its key
      makes one card.
    - A push from another checkout (issue 227), which has no stop at all: the worktree follows it here.
    - A revision that stopped unfinished (issue 167): reconcile pages only while the run card is ready. The agent is
      prompted once (stall). Still stopped at the head sent back with its pull request verified, the revision ends with
      a review card for that head (deliver); else the human is asked. So is one with unpushed commits, but not one whose branch someone
      else moved on GitHub where the worktree cannot follow: that is only logged.

    What ends it early: no worktree, no delivered send-back (both local), or a worktree at its branch's newest commit on
    GitHub (one `git ls-remote`) that a request since the send-back (open or archived) already carries, as the
    recommendation on a reviewed revision does.
    ponytail: a revision nobody recommends on, or a worktree that cannot follow, keeps its reads until cleanup removes
    the worktree."""
    card = run["card"]
    if not Path(run.get("worktree") or "/nonexistent").is_dir():
        return
    requests = decisions.for_run_card(card)
    sent = next(iter(sendback.delivered(requests)), None)
    if not sent:
        return
    git, head, tip = branch_heads(run)

    if head == tip and sendback.covered(requests, sent, head):
        return
    if (head != tip or head != sent.get("head")) and events.status(card) != "done":
        return
    # A delivered send-back moves no card (the run card stays done), so only the multiplexer says whether a turn is running.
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
        _, why = decisions.rereview(card, run)
        if not why:
            if wait_says(runs.run_dir(card), STALLED):  # it is under review now; a blocked note's wait still stands
                events.close_wait(runs.run_dir(card), "revised")
            return
        runs.log(f"{card} revised: no re-review yet: {why}")
        if why.startswith(decisions.BUSY_RUN):
            return  # the next flush looks again
    stall(run, sent, agent)


def stall(run, sent, agent):
    """The idle clock of a sent-back run, as reconcile's of a first build: a stop in the middle of work is normal.
    IDLE_AFTER without a change prompts the agent, once per send-back; another IDLE_AFTER ends the revision or asks the
    human (deliver)."""
    card, directory = run["card"], runs.run_dir(run["card"])
    if (directory / core.WAIT_KIND).exists() or runs.owned(card):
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
    if events.status(card) != "done" or ended(run) is not None:
        core.save_json(path, {**idle, "since": int(time.time())})  # it can be reopened: look again after IDLE_AFTER
        return
    runs.enqueue(card, "stalled", "the revision's agent is idle", nudge=None if idle["nudged"] else sent["id"],
                 again=idle["nudged"] and idle.get("delivered", False))
    # After: a crash between the two queues it twice, and type_prompt types no text twice.
    core.save_json(path, {**idle, "since": int(time.time()), "nudged": True, "paged": idle["nudged"]})
    runs.drain(card)


def catch_up(card):
    """Before a send-back is typed: the agent starts from its branch's newest commit on GitHub, or its push is
    refused. It skips only the agents the send does not type to: gone, or not ready (multiplexers.READY), so busy or in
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


def footer(run):
    return "\n" + config.prompt("ad-hoc-run", card=run["card"], repo=run["repo"], branch=run["branch"],
                                base=run["base"], workflow=config.workflow_text(),
                                production=config.production_note(run["repo"]),
                                setup=config.prompt("dependency-setup"),
                                ask=core.ask_text(core.kind_of(run.get("launch")),
                                                  f"{config.muster_cli()} hook --card {run['card']}")) + "\n"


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
        listed = sandbox.run("git status --porcelain -z --untracked-files=normal", path, contract, directory, "untracked")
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
    return " ".join(str(text).split())[:limit]


def last_line(error):
    return said((str(error).strip().splitlines() or ["no output"])[-1])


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
    blocked = Path(contract["blocked"])
    if not blocked.is_file() or blocked.is_symlink():
        return None
    with open(blocked, errors="replace") as note:
        lines = note.read(4096).strip().splitlines()
    return said(decisions.redact(lines[0])) if lines else "(no reason given)"  # an empty note is still a block


BLOCKED_HEADER = "Blocked"
STOP = "Stop the run"
STOPPED = "⏹ Stopped\nThe run is archived; nothing was merged or sent."
SENT = "↩️ Sent\nThe agent received your answer."


def blocked_request(run, contract):
    """The held question for a role's blocked note, as pipeline.stop makes its own (#436); None without a note. The human's
    words are typed into the pane (answer_blocked); Stop archives the run."""
    from . import pipeline  # lazy: pipeline imports this module at the top

    note = pipeline.blocked_note(contract)
    if note is None:
        return None
    text = (f"The {run['role']} of {said(run['title'], 120)} is blocked. Type your answer: muster types it into the "
            f"agent's pane as your words.\n\n{note}")
    options = [{"label": STOP, "description": "Archives the run. Nothing is merged or sent."}]
    return {"kind": "question", "held": True, "wait": None,
            "run": {"repo": run["repo"], "pane": run.get("pane"), "kind": "adhoc", "branch": run["branch"]},
            "questions": [{"text": text, "header": BLOCKED_HEADER, "multi": False, "options": options}],
            "choices": [[STOP]]}


def blocked_questions(card, *statuses):
    """The run's held Blocked questions in these statuses, newest first."""
    return [r for r in decisions.for_run_card(card, "question") if r.get("held") and r["status"] in statuses
            and r["questions"][0].get("header") == BLOCKED_HEADER]


def mark_blocked(card, on):
    """run.json's `blocked_request`: the run has a Blocked request not yet ended, so the flush reads decisions for it
    (answer_blocked) and for no other run."""
    with launcher.launch_lock(runs.run_dir(card)):  # a recover saves run.json under it
        if on:
            runs.patch(card, blocked_request=True)
        else:
            runs.patch(card, drop=("blocked_request",))


def with_blocked_request(run, args, names):
    """args and names of a move to asking, plus the held question for the role's note, when it has one and none is
    open or answered. A finished pipeline run's sent-back coder gets it too: another wait card can hide the note's own
    (issue #171). Checked here, not in the effect: a replayed move makes a request with a new id."""
    if not run.get("role") or blocked_questions(run["card"], "open", "answered"):
        return args, names
    request = blocked_request(run, roles.resolve(run))
    if request is None:
        return args, names
    mark_blocked(run["card"], True)  # before the move: a crash between leaves a mark the flush clears if no request came
    return {**args, "request": request}, [*names, "make_request"]


def answer_blocked(run):
    """The flush's look at a role run's Blocked question, for a run marked blocked_request only. An answer is acted on:
    Stop the run (from asking, working or revising) archives the run, words are typed into the pane while the run is still
    asking. Any other question or answer a run that left asking holds ends stale (a prompt typed in the pane closes the
    wait, never the request); a typed answer the agent already saw ends sent."""
    card = run["card"]
    asked = blocked_questions(card, "open", "answered")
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
            decisions.transition(r["id"], ("open", "answered"), "stale", outcome="The run is archived.")
        mark_blocked(card, False)
        return
    if req is not None and value == STOP and name in ("asking", "working", "revising"):
        events.moved(card, ("asking", "working", "revising"), "gone", {"status": "archived"}, ["set_card", "close_wait"])
        outcome = STOPPED
    elif name != "asking":
        sha = hashlib.sha256((value or "").encode()).hexdigest()
        seen = req is not None and launcher.seen(decisions.run_of(card)["evidence_dir"], sha, since)
        for r in asked:  # the agent saw a typed answer and a hook moved the run before the move landed: it was sent
            if r is req and seen:
                decisions.transition(r["id"], ("answered",), "done", outcome=SENT)
            else:
                decisions.transition(r["id"], ("open", "answered"), "stale",
                                     outcome="The run is no longer waiting on its note.")
        mark_blocked(card, False)
        return
    elif req is None:
        return
    else:
        why = decisions.type_prompt(req["id"], decisions.run_of(card), value, since)
        if why:  # the copy has its own id from this one's, so a kill between the two makes no second
            shown = req["questions"][0]
            copy = {k: req[k] for k in ("held", "wait", "run", "choices")}
            decisions.create("question", card, rid=hashlib.sha256(f"{req['id']}-retry".encode()).hexdigest()[:16],
                             retry_of=req["id"], **copy,
                             questions=[{**shown, "text": f"**{why}.** {shown['text']}"}])
            decisions.transition(req["id"], ("answered",), "done", outcome=why)
            return
        events.moved(card, ("asking",), "revising" if events.status(card) == "done" else "working",
                     {"event": "answer"}, ["close_wait"])
        outcome = SENT
    decisions.transition(req["id"], ("answered",), "done", outcome=outcome)
    mark_blocked(card, False)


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
        return None, f"the verify command failed: {verify_failure(run, error)}"
    publish.exclude_untracked(run)  # what the check wrote stays out of this commit and any later one
    try:
        publish.publish(run)
    except core.LaunchError as error:  # nothing to publish
        return None, str(error)
    except core.CommandError as error:  # a refused push will be refused again in a minute: tell the human instead
        return None, f"publishing failed: {last_line(error)}"
    return verify(run)


def report_completion(result):
    """The args and effects of a run that ends in a report, not a pull request: the card completes with the report's
    path, and pings."""
    return ({"status": "done", "event": "complete", "text": f"Root cause written: {result['report']} "
                                                            f"(the agent wrote repro.sh: read it before you run it)"},
            ["set_card", "close_wait"])


def complete_report(run, result):
    events.moved(run["card"], ("working",), "finished", *report_completion(result))
    return run["card"]


# The keys of run.json a launch step changes (relaunch, pipeline.ensure_sessions); role_prepare sets the git ones. The
# launch's outcome ("state") is only in the returned run: run.json's "state" is the run state, which muster.states writes.
LAUNCH_KEYS = ("launch", "workspace", "worktree", "pane", "launched", "tree_git_dir", "git_dir", "git_pointer")


def relaunch(run, prepare_text):
    """Every launch step after the card and its subscription, safe to repeat: the run with its pane."""
    card, directory = run["card"], runs.run_dir(run["card"])
    hook = [*core.hook_cmd(), "--card", card]

    def save(rec):
        run["launch"] = rec
        run.update(workspace=rec["workspace"], worktree=rec["path"], pane=rec["pane"])
        runs.patch(card, **{k: run[k] for k in LAUNCH_KEYS if k in run})

    def prepare(rec, git_dir):
        run.update(workspace=rec["workspace"], worktree=rec["path"], pane=rec["pane"])
        contract = role_prepare(run, rec["path"], git_dir) if run.get("role") else None
        prompt = prepare_text.rstrip() + "\n" + (role_footer(run, contract) if contract else footer(run))
        (directory / "brief.md").write_text(prompt)  # the audit copy of what the agent was told
        core.adapter(core.kind_of(rec)).write(hook, rec["settings"], contract and {**contract, "model": rec["model"]},
                                              cwd=rec["path"])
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
    # The pane runs now: a failed comment must not block it. run.json holds the same links.
    try:
        core.kanban("comment", card, f"{core.LINKS_PREFIX} " + json.dumps(
            {**{k: run[k] for k in ("card", "repo", "branch", "pane", "workspace", "worktree")},
             "multiplexer": run["launch"].get("multiplexer") or "herdr"}))
    except runs.ERRORS as error:
        runs.log(f"{card} launch: links comment failed: {error}")
    return run


def launch_run(clone, branch, title, brief, base=None, model=None, role=None, verify=None, plan=None, design=None,
               agent=None, bug=None, issue=None, card=None, deploy=None, mode=None, tasks=None, lands=None):
    """Register the run (card, run.json, subscription), then open its pane. Returns run.json's content.

    plan: a plan file run as a pipeline (muster.pipeline) instead of a brief: a walled coder, the plan's first task.
    design: an approved design a walled planner turns into the plan first; then as plan.
    bug: a bug report's text: a walled debugger finds the root cause, and the human's "Fix it" makes it the design.
    issue: the GitHub issue number the run's pull request closes; branch may then be None.
    card: an existing ready card with no run yet that this run takes (default: the issue's "design needed" card).
    deploy: the failed release a --bug run looks into ({"repo", "branch", "sha"}); only release.investigate passes it.
    mode: ask, auto or yolo, kept in run.json; above ask only with plan, design or bug.
    tasks, lands: a plan's tasks with no plan file, on the pull request in lands; only conflicts.notice passes them.
    Raises LaunchError. After the card exists, a failed step blocks it, which pings the human and wakes the agent.
    """
    from . import intake, pipeline  # lazy: pipeline imports adhoc at the top of the module

    clone = Path(clone).expanduser().resolve()
    start = "plan" if plan else "design" if design else "bug" if bug is not None else role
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
    if (role or plan or design or tasks or bug is not None) and refused:
        raise core.LaunchError(refused)
    design_name = design_text = None
    if plan:
        plan_name = Path(plan).name
        if not DESIGN_NAME.fullmatch(plan_name):
            raise core.LaunchError("the plan's file name must be plain and end in .md")
        plan_text = (clone / Path(plan).expanduser()).read_text()
        tasks = pipeline.parse(plan_text)  # a refused plan creates nothing
        named = pipeline.design_of(plan_text)
        if named and (clone / "docs" / "decisions" / named).is_file():
            design_name, design_text = read_design(clone, f"docs/decisions/{named}")
        role, verify, model = "coder", tasks[0]["verify"], tasks[0]["model"]
    elif design:
        design_name, design_text = read_design(clone, design)
        tasks, role, verify, model = [], "coder", "true", pipeline.PLANNER_MODEL  # verify: unused until the plan names one
    elif bug is not None:
        if not bug.strip():
            raise core.LaunchError("the bug report is empty")
        tasks, role, verify, model = [], "debugger", None, "opus"
        bug_name = f"{time.strftime('%Y-%m-%d')}-{design_slug(branch)}.md"
    elif tasks:
        role, verify, model = "coder", tasks[0]["verify"], tasks[0]["model"]
    if role:
        contract = roles.get(role)  # raises before any card, like a bad branch
        if contract["done"] == "verify" and not (verify or "").strip():
            raise core.LaunchError(f"--role {role} needs --verify: the command that must pass before muster publishes")
        if contract["done"] != "verify" and verify:
            raise core.LaunchError(f"--role {role} takes no --verify")
        if not shutil.which(config.settings["srt_bin"]):
            raise core.LaunchError(f"--role needs the sandbox runtime: {config.settings['srt_bin']} is not on PATH "
                                   f"(https://github.com/jasonrr/forge/blob/main/docs/muster/setup.md#roles)")
    elif verify:
        raise core.LaunchError("--verify needs --role")
    text = (pipeline.coder_brief(tasks[0]) if tasks else pipeline.planner_brief(design_name) if design
            else bug if bug is not None else Path(brief).read_text())
    if not text.strip():
        raise core.LaunchError(f"the brief {brief} is empty")
    origin = core.run(["git", "-C", str(clone), "remote", "get-url", "origin"]).strip()
    match = ORIGIN.search(origin)
    if not match:
        raise core.LaunchError(f"{clone}: origin {origin} is not a GitHub repository")
    repo = match.group(1)
    if issue is not None:  # read before any card: a closed issue, a pull request or a failed gh refuses the launch
        found, comments = intake.issue_data(repo, issue)
        if bug is not None:  # the one start that is given the issue's text, once: caller-brief.md keeps it
            text = bug + "\n\n" + pipeline.quoted_issue(repo, found, comments)
    configured = next((b for slug, (_, _, b) in config.repos().items() if slug.lower() == repo.lower()), None)
    base, why = launcher.base_of(clone, base or configured)
    if role and (contract["done"] == "verify" or bug is not None):  # muster publishes this run itself: refuse now, not after the whole task
        try:
            pushes = publish.can_push(repo)
        except (core.CommandError, OSError) as error:  # OSError: no gh on PATH
            raise core.LaunchError(last_line(error)) from error
        if not pushes:
            raise core.LaunchError(f"the login muster publishes with cannot push to {repo}: give it write access, "
                                   f"or change gh_config_dir")
    chosen = config.model_for(kind, model)
    if role:  # every model name this run can reach, mapped now: a missing one refuses before any card or worktree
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
    # Every input is checked before the card: the plan refuses a bad branch or agent name.
    name = launcher.agent_name("run", f"{repo.split('/', 1)[1]}-{branch.split('/', 1)[-1]}")  # one branch, two repos
    rec = launcher.plan(None, repo, clone, branch, base, title[:40], name,
                        chosen, "", "run", launcher.pane_env(), kind=kind)
    if why:
        launcher.note(rec, why)
    runs.runs_dir().mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as held_lock:  # the run's launch lock, from its first write to its launch
        with open(runs.runs_dir() / "launch.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # hermes' idempotency check is not atomic
            card = card or (intake.issue_card(repo, issue) if issue is not None else None)
            if card and (launcher.card_status(card) != "ready" or (runs.run_dir(card) / "run.json").exists()):
                raise core.LaunchError(f"{repo}#{issue} already has run {card}")
            # A run on a "design needed" card is keyed by no branch, so the create below would not find it.
            held = branch_holder(repo, branch)
            while held and track.is_ours(run := runs.load(held)) and track.worktree_gone(run):  # two live Full access cards on one branch are normal (an old and a re-added worktree)
                track.end(held, "a Sandboxed run took the branch")
                held = branch_holder(repo, branch)
            if held:
                raise core.LaunchError(f"{repo} {branch} already has run {held} ({launcher.card_status(held)}); "
                                       f"use a new branch, or `{config.muster_name()} recover {held}`")
            if card:  # the card that waited for this run
                directory = runs.run_dir(card)
                directory.mkdir(parents=True, exist_ok=True)
            else:
                before = int(time.time())
                task = json.loads(core.kanban(
                    "create", "--body", f"ad-hoc run {repo} {branch}\n{core.PROVENANCE}",
                    "--idempotency-key", f"run:{repo}:{branch}", "--created-by", core.CREATED_BY, "--json", "--", title))
                card, directory = task["id"], runs.run_dir(task["id"])
                # A card made before this call, or in the same second by a launch that already registered it.
                if task["created_at"] < before or (directory / "run.json").exists():
                    raise core.LaunchError(f"{repo} {branch} already has run {card} ({task.get('status')}); "
                                           f"use a new branch, or `{config.muster_name()} recover {card}`")
            held_lock.enter_context(launcher.launch_lock(directory))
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
            if role:
                rec.update(tools=list(roles.get(role)["tools"]), env=role_env(card, kind, codex_home, rec["settings"]))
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
            # A role run is stored from its launch, as a pipeline is: adopt is only for a run live at a deploy
            runs.create(card, states.start(card, {**run, "pipeline_state": steps}) if steps is not None
                        else states.start(card, run) if role else run)
            (directory / "caller-brief.md").write_text(text)  # what a recover rebuilds the brief from
        step = "subscribe"
        try:
            launcher.topic(card, repo, title, issue=issue, branch=branch)  # never raises; the subscription names the topic
            core.subscribe(card, card)
            step = "launch"
            if tasks is not None:
                pipeline.begin(run, pipeline.load(card))  # its first session saves launched
                if runs.load(card).get("launched"):  # stored working only once the records read it
                    states.move(card, "working")
                run = {**runs.load(card), "state": run.get("state")}  # the launch's outcome, which run.json does not keep
            else:
                run = relaunch(run, text)
                if run.get("launched"):  # stored working only once the records read it, as for a pipeline
                    states.move(card, "working")
        except BaseException as error:  # a killed launch (Ctrl-C, a caller's timeout) still blocks its card
            step = run["launch"].get("phase") or step if step == "launch" else step
            reason = f"launch failed at {step}: {' '.join(str(error).split()) or type(error).__name__}"
            try:
                launcher.report_failure(card, step, error)
            except runs.ERRORS as block_error:
                reason += f"; could not block {card}: {' '.join(str(block_error).split())}"
            if not isinstance(error, runs.ERRORS):
                raise
            raise core.LaunchError(reason) from None
        take_drafts(run)
        return run


def take_drafts(run):
    """Remove the plan and the design this run was given from the clone: left there, they block the pull that brings
    the merged ones back. The run folder has the copy, so a file goes only when its text is that copy's and git neither
    tracks nor ignores it. Never raises: the launch has worked."""
    for key in ("plan", "design"):
        try:
            draft = Path(run["clone"]) / run[key] if run.get(key) else None
            if draft and draft.is_file() and core.run(
                    ["git", "-C", run["clone"], *publish.SAFE, "ls-files", "--others", "--exclude-standard", "--",
                     run[key]]).strip() and draft.read_text() == (runs.run_dir(run["card"]) / f"{key}.md").read_text():
                draft.unlink()
        except runs.ERRORS as error:
            runs.log(f"{run['card']} launch: {run[key]} stays in the clone: {' '.join(str(error).split())}")


def branch_holder(repo, branch):
    """The card of a run, not archived, that holds this branch; or None."""
    for file in sorted(runs.runs_dir().glob("*/run.json")):
        try:
            run = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if (str(run.get("repo", "")).lower(), run.get("branch")) == (repo.lower(), branch) \
                and launcher.card_status(file.parent.name) != "archived":
            return file.parent.name
    return None


def read_design(clone, design):
    """(file name, text) of a design file, or LaunchError: checked before any card."""
    from . import pipeline  # lazy: pipeline imports adhoc at the top of the module

    source = clone / Path(design).expanduser()
    if not DESIGN_NAME.fullmatch(source.name):
        raise core.LaunchError("the design's file name must be plain and end in .md")
    try:
        text = source.read_text()
    except (OSError, UnicodeDecodeError) as error:
        raise core.LaunchError(f"the design {design} cannot be read: {error}") from None
    if not text.strip():
        raise core.LaunchError(f"the design {design} is empty")
    if len(text.encode()) > pipeline.PLAN_MAX:
        raise core.LaunchError(f"the design {design} is over 256 KB")
    return source.name, text


def design_slug(branch):
    """The slug of the design a bug's root cause becomes: the branch after its first slash, issue-<n> for a number."""
    tail = re.sub(r"[^A-Za-z0-9._-]+", "-", branch.split("/", 1)[-1]).strip("-._") or "bug"
    return f"issue-{tail}" if tail.isdigit() else tail


def read_bug(path):
    """The text of a bug report file, or LaunchError: checked before any card."""
    from . import pipeline  # lazy: pipeline imports adhoc at the top of the module

    try:
        text = Path(path).expanduser().read_text()
    except (OSError, UnicodeDecodeError) as error:
        raise core.LaunchError(f"the bug report {path} cannot be read: {error}") from None
    if not text.strip():
        raise core.LaunchError("the bug report is empty")
    if len(text.encode()) > pipeline.PLAN_MAX:
        raise core.LaunchError(f"the bug report {path} is over 256 KB")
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
    stored state the human names instead (an unread run, or one whose stored name differs from its records)."""
    directory = runs.run_dir(card)
    if not (directory / "run.json").is_file():
        print(f"recover {card}: no run {directory}", file=sys.stderr)
        return 1
    step = "record"
    try:
        with launcher.launch_lock(directory):
            run = runs.load(card)
            if state is not None:  # the human names the run's stored state: a legal name, the read one for a read run
                names = [s["name"] for s in states.STATES]
                now_ = states.stored(card)
                got = states.check(card, states.board(), time.time(), None, confirm=False)
                read = states.name(got[3], 0)[0] if got and got[3] else None
                if now_ is not None and now_.get("next") is not None:
                    print(f"muster recover: {card}: a move to {now_['next']['to']} is cut off; run muster recover {card} "
                          "first, or archive the run")
                    return 1
                if state not in names or now_ is None or now_.get("name") is not None and state != read:
                    print(f"muster recover: {card}: --state {state} refused: stored "
                          f"{(now_ or {}).get('name')}, records read {read}; a read run takes only the read name")
                    return 1
                states.write_state(card, name=state, since=time.time(), next=None)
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
                        states.write_state(card, next={**state["next"], "tries": 0})
                        ok = states.finish(card)
                        # finish tells of a once effect cut off before it was reported: read the problems again
                        lost = [p for p in runs.load(card).get("problems") or [] if p["kind"] == "lost" and p.get("redo")]
                    if resend and lost:
                        for p in lost:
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
                    states.move(card, "working", {"status": "ready"}, ["set_card"])
                elif status == "blocked":
                    core.kanban("unblock", card)
                take_drafts(run)
                print(json.dumps({"card": card, "state": "resumed; the flush advances the pipeline"}))
                return 0
            if "launch" not in run:
                # A run from before launch records: what it delivered is not recorded. Only a person may
                # adopt it, and a live agent in its pane then counts as an unknown delivery. Such a run was
                # named before names carried the repo.
                if not adopt:
                    raise launcher.LaunchFailure("refused", f"run {card} predates launch records. Check its "
                                                        f"worktree and pane, then recover with --adopt")
                plan = launcher.plan(card, run["repo"], run["clone"], run["branch"], run["base"], run["title"][:40],
                                 launcher.agent_name("run", run["branch"].split("/", 1)[1]), config.model_for("claude"),
                                 directory / "settings.json", "run", launcher.pane_env(), kind="claude")
                plan["multiplexer"] = "herdr"  # a run from before launch records lives in herdr, whatever the setting says now
                plan["path"] = plan["planned"] = multiplexers.get("herdr").worktree_path(run["clone"], run["branch"])
                live = multiplexers.of(plan).agent(run["pane"]) if run.get("pane") else None
                plan.update(workspace=run.get("workspace"), pane=run.get("pane") if live else None,
                            prompt={"state": "unknown", "at": None, "seq": None} if live else None)
                run["launch"] = plan
            step = "pull requests"
            prs = launcher.pull_requests(run["repo"], run["branch"])
            if prs:
                raise launcher.LaunchFailure("refused", f"{prs[0]} is already open or merged from {run['branch']}; "
                                                    f"nothing to relaunch")
            # The recorded env pairs were fixed at launch; the hermes homes may have moved since.
            run["launch"]["env"] = (role_env(card, core.kind_of(run["launch"]), run.get("codex_home"),
                                             run["launch"].get("settings")) if run.get("role") else launcher.pane_env())
            if resend:
                run["launch"]["resend"] = True
            if adopt:
                run["launch"]["adopt"] = True
            step = "launch"
            text = caller_brief(directory)
            run = relaunch(run, text)
            if (states.stored(card) or {}).get("name") in ("launching", "launch-failed"):
                states.move(card, "working", {"status": "ready"}, ["set_card"])
            elif status == "blocked":
                core.kanban("unblock", card)  # once: recover never blocks again (report_failure)
    except runs.ERRORS as error:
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
    if event == "done":  # an ad-hoc run finishes by its pull request; reading stdin here would hang
        print("done: an ad-hoc run is finished by its pull request, nothing to report", file=sys.stderr)
        return 1
    if event == "propose":  # run by the agent from its shell: no hook payload on stdin
        if not (runs.run_dir(card) / "run.json").is_file():
            print(f"propose card {card}: no run {card}", file=sys.stderr)
            return 1
        core.prepare_env()
        return events.propose(card, args.url)
    if event == "session-end" and getattr(args, "orchestrator", False):
        return 0  # issue 174: its end is not the coder's, and a finish would publish a standby coder's half-done work
    return handle(card, event, sys.stdin)


def handle(card, event, stream):
    """`muster hook`'s work for one event, its payload read from stream: a pane's hook (hook, stdin) and a shut-in
    pi or omp role's event file (events.drain) both land here. Never fails the agent."""
    try:
        payload = claude.payload(event, stream.read())
        if claude.ignore(event, payload):
            return 0  # /clear ends a session, but the agent keeps working in the same pane
        if claude.asked_by_shell(event, payload) and not core.adapter(core.kind_of(runs.load(card).get("launch"))).DIALOG:
            return 0  # the agent's own ask command finished: no answer, its wait card stays open
        progress.hooked(card, event, payload)  # the status message's evidence; never raises
        if payload.get("hook_event_name") == "Heartbeat":
            return 0  # evidence only (progress.hooked)
        if event == "permission":  # before the gate and the outbox: it waits, and prints only a decision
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
            launcher.prompt_seen(runs.run_dir(card), payload)  # the launch's evidence that its brief arrived
        if event == "prompt" and not (runs.run_dir(card) / core.WAIT_KIND).exists() and not runs.pending(card):
            return 0  # every PostToolUse lands here: nothing open, nothing queued, nothing to do
        core.prepare_env()
        try:
            pin, why = events.gate(card, runs.run_dir(card), event, payload,
                                   f"{config.muster_cli()} hook --card {card} propose <file>")
        except Exception as error:  # noqa: BLE001 - fail closed, and say why
            pin, why = None, f"muster could not check this approval request: {' '.join(str(error).split())}"
        if why:
            runs.log(f"{card} hook {event}: approval request denied: {why}")
            return events.deny(why)
        if event == "notification" and claude.ask(payload) is not None:
            with contextlib.suppress(OSError):
                bridge.write_pin(runs.run_dir(card), pin)  # the bridge's request for this question carries it
        queued = runs.pending(card)
        if not (event == "prompt" and queued and queued[-1].name.endswith("-prompt.json")):
            try:
                events.enqueue(card, event, claude.detail(payload), payload, pin)  # one queued prompt is enough
            except Exception as error:
                if not pin:
                    raise
                why = events.unsaved(pin, error)  # an unsaved approval dialog would be one no card tracks
                runs.log(f"{card} hook {event}: approval request denied: {why}")
                return events.deny(why)
        if runs.load(card).get("role"):
            return 0  # saved, not delivered: the finish runs the verify command, which no 30 s hook can wait for
        runs.drain(card)
    except Exception as error:  # a hook must never crash the agent; the flush retries what was saved
        with contextlib.suppress(Exception):
            runs.log(f"{card} hook {event}: {error}")
    return 0
