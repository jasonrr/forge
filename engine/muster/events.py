"""events: agent hooks in a muster pane turn waits and endings into kanban events.

Registered only for the run's own pane: Claude Code's --settings file (muster/claude.py write), Codex's -c hook flags
(muster/codex.py) or the extension pi and omp load with -e (muster/pi_events.ts); a no-op in any checkout
without <git dir>/muster-card.json. The gateway notifier turns each block or completion into a
Telegram ping for the human and a queued agent turn.

  notification   open a WAIT card (subscribed notify+wake, or none when muster pages it itself; blocked "<message>")
                 for a permission prompt or an AskUserQuestion (hook matchers in claude.hook_settings)
                 unless one is open or the run card is archived (after done the pull request is in
                 review, so questions still page); its id is kept in <git dir>/muster-wait
  prompt         archive the open wait card (silent): the human answered, or (via PostToolUse,
                 registered on the same event) the agent resumed on its own
  session-end    block the run card, if it is still ready (not on /clear)
  done <PR url>  complete the run card (from ready or blocked), archive any open wait card;
                 refused unless gh names the run's branch as the pull request's head
  propose <file> save the agent's design as the next version, Proposal v<n> <sha256[:12]>,
                 in <data dir>/runs/<card>/proposals/ and as one run card comment; once it reads back
                 there it is armed for the next approval request (an AskUserQuestion headed
                 `Approval`), whose wait card carries that version, its full text and every option.
                 The approval request is denied before its dialog shows (PreToolUse) while nothing
                 is armed or another wait card is open; the armed version is consumed only once a
                 wait card carries it
                 Each version also queues a `design` event: a design review card, subscribed `wake` in the run's
                 topic and completed, so the coordinator reviews that version (review; muster:coordinate)

Every block reason and completion summary is written for the human to read whole: the board's
"human_notices" setting makes the gateway's Telegram ping lead with the card's title and show the
full text. Provenance (pane, branch, worktree, issue) stays on the card: its body and its links comment.

A card per wait because hermes routes a second same-kind block of one card to triage, where
unblock, block and complete all fail (tests/test_kanban_contract.py). The run card is blocked
at most once and completed once. Each event is saved to <data dir>/runs/<card>/outbox/ before any
kanban call and delivered from there in order (runs.drain, then replay here); one that does not land
in two tries stays queued, and the flush (runs.flush, every minute) delivers it. A hook never fails
the agent: the error goes to <data dir>/logs/events.log and it exits 0. Only `done` and `propose`
(run by the agent, not by a hook) print or exit non-zero, because a UserPromptSubmit hook's stdout
reaches the agent's context; the one other print is a denied approval request's PreToolUse decision.
"""

import contextlib
import fcntl
import hashlib
import io
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

from . import bridge, cards, claude, config, core, decisions, launcher, progress, states, track
from .cards import expect, status  # this module's callers read them here

STALE_CLAIM = 120  # s: an empty wait marker this old is from a hook killed at its 30 s timeout
PR_URL = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/\d+")
# Bytes. Each text rides in one argv (the run card comment, the wait card body), and Linux caps one argument at
# 128 KB: a body over it would fail every retry and hold the run's queue. 48 + 16 previews x 2 KB stays under.
PROPOSAL_MAX = 48 * 1024
PREVIEW_MAX = 2 * 1024


def log_path():
    return core.log_path("events")


def context(cwd):
    """(git dir, links) inside a muster worktree, else None."""
    try:
        git_dir = Path(core.run(["git", "-C", cwd, "rev-parse", "--absolute-git-dir"]).strip())
    except core.CommandError:
        return None
    path = git_dir / core.CARD_FILE
    return (git_dir, json.loads(path.read_text())) if path.is_file() else None


class Unfinished(core.CommandError):
    """A revised build that is not a finished pull request yet: told to the agent once, never retried."""


def where(link):
    """(title prefix, body reference) of a wait card: a muster pane's issue, an ad-hoc run's branch."""
    if "issue" in link:
        return (f"{link['repo']}#{link['issue']}",
                f"issue https://github.com/{link['repo']}/issues/{link['issue']}")
    return f"{link['repo']} {link['branch']}", f"branch {link['branch']}"




def is_bridged(event, payload):
    """True when this hook event is a dialog the bridge can answer from the channel: an AskUserQuestion, or a
    permission prompt. Saved on the outbox entry so a redelivery decides the same way."""
    return event == "notification" and (payload.get("tool_name") == "AskUserQuestion"
                                        or payload.get("notification_type") == "permission_prompt")


def muster_pages(directory, link, bridged):
    """True when muster pages the human itself (its gateway sends the question with buttons), so the wait card takes
    no subscription: a Hermes ping, or a woken agent's own message, would be a second message for one decision
    (seen live: the human replied to the agent's message instead of the question's).

    Without a subscription nothing else pings, so every condition guards against a page nobody sends:
    - bridged: only a question or permission prompt gets a decision request (and its message);
      idle, reconcile and other waits have none, so Hermes must ping them.
    - a known channel (muster.channels): the gateway's buttons and replies exist only there.
    - the pane carries the PermissionRequest hook: an older pane never creates the request.
    - Hermes reports its gateway up with the platform connected: else nothing would deliver the request.
    """
    from . import channels

    if not bridged or config.settings["notify_platform"] not in channels.NAMES:
        return False
    settings = (core.intake_dir() / link["card"] / core.SETTINGS_FILE if "issue" in link
                else directory / "settings.json")
    try:
        return '"PermissionRequest"' in settings.read_text() and decisions.gateway_up()
    except OSError:
        return False


def open_wait(git_dir, link, detail, key, ask=None, proposal=None, bridged=False):
    run_card_status = status(link["card"])
    if run_card_status not in ("ready", "blocked", "done"):  # done: its pull request is in review, questions still page
        return f"notification: run card {link['card']} is {run_card_status}, no wait card"
    path = git_dir / core.WAIT_KIND
    try:
        # Claim the marker atomically: of two racing Notification hooks, only one opens a card.
        claim = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        try:
            card = path.read_text().strip()
            stale = not card and time.time() - path.stat().st_mtime > STALE_CLAIM
        except FileNotFoundError:  # another hook just reclaimed it
            return open_wait(git_dir, link, detail, key, ask, proposal, bridged)
        if stale:
            # The hook that claimed it was killed (hook timeout) before recording a card.
            # ponytail: two hooks reclaiming the same stale marker within milliseconds can open two wait cards;
            # rename-to-unique and re-check if that is ever seen.
            path.unlink(missing_ok=True)
            return open_wait(git_dir, link, detail, key, ask, proposal, bridged)
        # An empty marker is another hook mid-create. A recorded card still ready is one whose
        # subscribe or block failed: finish it rather than open a second.
        if not card or status(card) != "ready":
            return f"notification: wait card {card or '(being opened)'} already open"
    else:
        name, ref = where(link)
        try:
            # The ping leads with this title; a links file from before "title" was recorded falls back.
            title = link.get("title") or f"{name} waiting for you"
            card = json.loads(core.kanban(
                "create", "--body",
                f"Waiting for you. run card {link['card']} | {ref} | pane {link['pane']} | "
                f"worktree {link['worktree']}\n{link.get('provenance', core.PROVENANCE)}"
                + asked(ask) + attached(link["card"], proposal),
                "--idempotency-key", key, "--created-by", core.CREATED_BY, "--json",
                "--", title))["id"]
            # Recorded before subscribe and block, so a failure there is finished or archived later.
            os.write(claim, card.encode())
        except BaseException:
            path.unlink()
            raise
        finally:
            os.close(claim)
    if status(card) == "ready":
        if not muster_pages(git_dir, link, bridged or bool(ask)):
            core.subscribe(card, link["card"])
        # "--": the agent's question may start with "--" (e.g. "--kind=..."); argparse would read it as a flag.
        seen = (f"\n{heading(proposal)}: full text on this card and run card {link['card']}." if proposal else "")
        core.kanban("block", "--kind", "needs_input", "--", card,
                    f"{detail or 'The agent is waiting for you.'}{seen}")
    expect(card, "blocked", "notification")
    if proposal:
        disarm(link["card"], card, proposal)
    return f"notification: wait card {card} blocked"


def close_wait(git_dir, event):
    path = git_dir / core.WAIT_KIND
    if not path.is_file():
        return f"{event}: no wait card open"
    card = path.read_text().strip()
    if not card:
        # A hook killed mid-create left its claim empty; the agent resumed, so clear it.
        path.unlink()
        return f"{event}: empty wait marker cleared"
    if status(card) != "archived":
        core.kanban("archive", card)
    expect(card, "archived", event)
    path.unlink()
    return f"{event}: wait card {card} archived"


def proposals(card):
    """A run card's proposal versions, v<n>.md, and `armed`: the version the next question carries.
    In the data dir, not the git dir: a version must still resolve after cleanup removes the worktree."""
    return config.data_dir() / "runs" / card / "proposals"


def versions(card):
    """The run card's saved proposal version numbers, oldest first."""
    return sorted(int(p.stem[1:]) for p in proposals(card).glob("v*.md") if p.stem[1:].isdigit())


def heading(proposal):
    return f"Proposal v{proposal['version']} {proposal['sha']}"


def asked(questions):
    """Every question and option exactly as the agent wrote them, for the wait card body."""
    lines = []
    for q in questions or []:
        lines.append(f"\n\n## {q.get('question', '')}" + (" (any number of options)" if q.get("multiSelect") else ""))
        for option in q.get("options") or []:
            if isinstance(option, dict):
                lines.append(f"\n- {option.get('label', '')}: {option.get('description', '')}")
                if option.get("preview"):
                    preview = str(option["preview"])
                    cut = "\n[preview cut at 2 KB; the whole of it is in the pane]" if len(preview) > PREVIEW_MAX else ""
                    lines.append("\n" + "\n".join("    " + line for line in (preview[:PREVIEW_MAX] + cut).splitlines()))
    return "".join(lines)


def attached(run_card, proposal):
    """The pinned version's full text for the wait card body; nothing when the question carries none."""
    if not proposal:
        return ""
    text = (proposals(run_card) / f"v{proposal['version']}.md").read_text()
    return f"\n\n# {heading(proposal)} (also on run card {run_card}, the comment headed so)\n\n{text}"


def post_proposal(run_card, proposal):
    """One run card comment per version, read back. A redelivery finds its header and posts nothing."""
    head = heading(proposal)

    def posted():
        shown = json.loads(core.kanban("show", run_card, "--json"))
        return any(str(c.get("body") or "").startswith(head + "\n") for c in shown.get("comments") or [])
    if not posted():
        text = (proposals(run_card) / f"v{proposal['version']}.md").read_text()
        core.kanban("comment", "--", run_card, f"{head}\n\n{text}")
        if not posted():
            raise core.CommandError(f"proposal: {head} did not read back on run card {run_card}")
    return f"proposal: {head} on run card {run_card}"


def review(run_card, proposal, title=None):
    """Wake the coordinator to review this version (muster:coordinate): one card per version, as decisions.rereview.

    Keyed by version and hash, so a replay or the same text proposed again finds the card done and wakes no one.
    Delivery mode `wake`: the run's status message says the review started (progress.state), and a ping would stay
    in the thread after the decision card. The version's pin (heading) is in the body.
    """
    head, n = heading(proposal), proposal["version"]
    who = config.settings.get("coordinator_name") or "Coordinator"
    card, _ = cards.post(
        cards.WAKE, run_card, f"design:{run_card}:v{n}:{proposal['sha']}", f"{title or run_card}: design v{n} review",
        f"Design review; {core.REVIEW_CUE}. run card {run_card} | {head}\n{core.PROVENANCE}" + attached(run_card, proposal),
        f"🔍 {who} is reviewing design v{n}. Nothing to decide yet.")
    return f"design: {head} review card {card}"


def enqueue(card, event, detail, payload, pin=None, **issue):
    """Save one hook event. An AskUserQuestion also saves its questions, and an allowed approval
    request its pin (gate), so a revision made later never changes what this question was asked about."""
    from . import runs  # lazy: runs imports events at the top of the module
    questions = claude.ask(payload) if event == "notification" else None
    return runs.enqueue(card, event, detail, ask=questions, proposal=pin, bridged=is_bridged(event, payload), **issue)


def gate(card, directory, event, payload, command):
    """(pin, None) to let an approval request ask, (None, why) to deny it; (None, None) for any other event.

    An approval request needs an armed proposal (propose read it back on the run card) and no other open
    wait card, which would otherwise swallow it. Queued events are delivered first, so a close already
    on its way lands before the check. A denial leaves the proposal armed for the next request.
    """
    from . import runs  # lazy: runs imports events at the top of the module
    # Only the ask itself (PreToolUse, saved as `notification`): its PostToolUse carries the same payload
    # as a `prompt`, and must still close the wait the human just answered.
    if event != "notification" or not claude.approval(payload):
        return None, None
    if runs.pending(card):
        runs.drain(card, wait=True)
    if any(p.name.endswith("-notification.json") for p in runs.pending(card)):
        # Not on the board yet (hermes down?): this request would land behind it and be swallowed.
        return None, ("An earlier question is not on the board yet, so this approval request would not reach "
                      "the human. Tell the human in plain text and ask again in a minute.")
    try:
        pin = json.loads((proposals(card) / "armed").read_text())
    except (OSError, ValueError):
        return None, (f"No proposal is saved on the run card for this approval request. Write the whole "
                      f"design to a file, run `{command}`, and ask again once it says the proposal is "
                      f"on the run card.")
    marker = directory / core.WAIT_KIND
    try:
        open_card = marker.read_text().strip()
        dead = not open_card and time.time() - marker.stat().st_mtime > STALE_CLAIM  # open_wait reclaims it
    except FileNotFoundError:
        open_card, dead = None, True
    if not dead:
        open_card = open_card or "(being opened)"
        return None, (f"Wait card {open_card} for an earlier question is still open, so this approval request "
                      f"would not reach the human. {heading(pin)} stays saved; tell the human in plain text "
                      f"and ask again once that wait is answered.")
    return pin, None


def unsaved(pin, caught):
    """Why an allowed approval request is denied after all: its outbox entry could not be saved, so no
    wait card would ever show it. Nothing consumed the proposal: it stays armed for the retry."""
    return (f"muster could not save this approval request ({' '.join(str(caught).split())}), so it would not "
            f"reach the human. {heading(pin)} stays saved; ask again in a minute, or tell the human in plain text.")


def deny(why):
    """A PreToolUse decision: Claude Code cancels the tool call and shows the agent the reason."""
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": why}}))
    return 0


def disarm(run_card, wait, proposal):
    """Consume the armed version once a wait card carries it, read back; a newer one armed since stays."""
    shown = json.loads(core.kanban("show", wait, "--json"))
    if heading(proposal) not in str(shown["task"].get("body") or ""):
        return  # a card this request did not open (finished after a failed subscribe): keep it armed
    path = proposals(run_card) / "armed"
    with contextlib.suppress(OSError, ValueError):
        if json.loads(path.read_text()) == proposal:
            path.unlink()


def propose(card, file, **issue):
    """`hook propose <file>`: the agent's design as the next version, posted on the run card.

    Run by the agent: prints its outcome, 0 once the comment is on the run card, else 1. Only a text
    unlike the latest version makes a new one (a revert is a new revision). Every call queues a post,
    so running it again heals a kill between the save and the queue; the post skips a header it finds.
    """
    from . import runs  # lazy: runs imports events at the top of the module
    try:
        if not file:
            raise ValueError(f"usage: {config.muster_name()} hook propose <file>")
        raw = Path(file).read_bytes()
        if len(raw) > PROPOSAL_MAX:
            raise ValueError(f"{file} is {len(raw)} bytes, over {PROPOSAL_MAX}: shorten it")
        text = core.SECRET.sub("[redacted]", raw.decode())
        if not text.strip():
            raise ValueError(f"{file} is empty")
        sha = hashlib.sha256(text.encode()).hexdigest()[:12]
        directory = proposals(card)
        directory.mkdir(parents=True, exist_ok=True)
        with open(runs.run_dir(card) / "lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # released before the drain, which takes it again
            saved = versions(card)
            version, new = saved[-1] if saved else 0, False
            if not version or (directory / f"v{version}.md").read_text() != text:
                version, new = version + 1, True
                (directory / f"v{version}.md").write_text(text)
            proposal = {"version": version, "sha": sha}
            path = runs.enqueue(card, "proposal", heading(proposal), proposal=proposal, **issue)
            # Its own event: a wake that fails must not keep the version from arming (propose waits on `path` only).
            runs.enqueue(card, "design", heading(proposal), proposal=proposal, **issue)
        runs.drain(card, wait=True)
        if path.exists():
            error = json.loads(path.read_text()).get("error") or "not delivered"
            raise core.CommandError(f"{error} (queued for the flush)")
        if status(card) == "archived":
            raise core.CommandError(f"run card {card} is archived: not posted")
        core.save_json(directory / "armed", proposal)  # only now: an approval request needs it on the run card
        if new:  # a repeat of the same version keeps its review's state
            progress.touch(card, "proposal", f"v{version}")
    except Exception as caught:  # noqa: BLE001 - the agent reads the reason; nothing may crash it
        line = f"propose card {card}: {' '.join(str(caught).split())}"
        log(line)
        print(line, file=sys.stderr)
        return 1
    print(f"proposal: {heading(proposal)} on run card {card}")
    return 0


def moved(card, froms, to, args, names):
    """states.move of the run (waiting up to 10 s for its lock) when its stored state is one of froms; else, or for a run
    with no stored state, the effects alone, as before stored states. A busy lock raises launcher.LaunchFailure and a move
    not finished raises CommandError: runs.drain keeps the saved event and the next flush tries again."""
    from . import runs  # lazy: runs imports this module

    with decisions.run_lock(card, 10):  # the read of the stored state and the move are one step: a flush between them refuses it
        if (states.stored(card) or {}).get("name") in froms:
            if states.move(card, to, args, names, wait=10) is False:
                raise core.CommandError(f"run {card}: the move to {to} is not finished; the next flush tries again")
        else:
            for name in names:
                states.EFFECTS[name][1](card, args, 0)
        if "open_wait" in names and not runs.wait_card(runs.run_dir(card)):  # the effect logs a failed open: the entry stays
            raise core.CommandError(f"run {card}: no wait card opened; the next flush tries again")


def move(event, git_dir, link, detail, key, ask=None, proposal=None, bridged=False):
    """This event's moves, each read back. Returns a report line; raises when a move did not land."""
    if event == "proposal":
        return post_proposal(link["card"], proposal)
    if event == "design":
        return review(link["card"], proposal, link.get("title"))
    if event == "notification":
        return open_wait(git_dir, link, detail, key, ask, proposal, bridged)
    if event == "prompt":
        return close_wait(git_dir, event)
    card = link["card"]
    now = status(card)
    if event == "session-end" and now == "ready":
        moved(card, ("working",), "asking", {"status": "blocked", "ping": True, "event": event,
                                             "text": "The agent's session ended before it opened a pull request."},
              ["set_card"])
        return f"{event}: card {card} ready -> blocked"
    if event == "done":
        if now in ("ready", "blocked"):
            # One line: the board keeps a completion's first summary line only. The agent reports done
            # right after opening its pull request; nothing here has merged or deployed it. No ping: the status
            # message says the review started, and a ping would stay in the thread after the decision card.
            moved(card, ("working",), "finished",
                  {"status": "done", "wake": True, "text": progress.opened(detail), "name": "review", "url": detail,
                   "at": time.time()}, ["set_card", "touch"])
        elif now != "done":
            raise core.CommandError(f"done: card {card} is {now}; complete it by hand")
        else:  # already done: a revision after a send-back goes back to review
            why = decisions.rereview(card)[1]
            if why:
                raise Unfinished(f"done: {why}")
        close_wait(git_dir, event)
        return f"{event}: card {card} {now} -> done"
    return f"{event}: card {card} is {now}, nothing to do"


def replay(entry):
    """One saved event's moves (runs.drain), tried twice. Safe to repeat: every move reads state first."""
    git_dir, link, event = Path(entry["git_dir"]), entry["link"], entry["event"]
    if status(link["card"]) == "archived":
        close_wait(git_dir, event)  # nothing to move, but a wait card it opened still closes
        return
    if event == "notification" and not git_dir.is_dir():
        return  # the worktree is gone: no agent is left waiting
    for attempt in range(2):
        try:
            move(event, git_dir, link, entry["detail"], entry["key"], entry.get("ask"), entry.get("proposal"),
                 entry.get("bridged", False))
            return
        except Unfinished:
            raise
        except (core.CommandError, core.LaunchError, OSError, ValueError, KeyError):
            if attempt:
                raise


def log(line):
    core.log("events", line)


AGENT_RUN = ("done", "propose", "duplicate")  # run by the pane agent from its shell, never by Claude's hooks


def duplicate(link, number, verdict):
    """`hook duplicate <n> same|different`: this run's agent evaluated a held report muster sent it (muster.hold)."""
    from . import hold  # hold imports events

    if not (number or "").isdigit() or verdict not in ("same", "different") or link.get("issue") is None:
        print(f"usage: {config.muster_name()} hook duplicate <issue number> same|different (from an issue run's worktree)",
              file=sys.stderr)
        return 2
    try:
        print(hold.record_verdict(link, int(number), verdict))
        return 0
    except (core.LaunchError, core.CommandError, OSError, ValueError, KeyError, TypeError) as caught:
        line = f"duplicate {number} {verdict}: {' '.join(str(caught).split())}"
        log(line)
        print(line, file=sys.stderr)
        return 1


def hook(args):
    if args.card:
        if args.event == "duplicate":
            print("hook duplicate: run it from the issue run's worktree, without --card", file=sys.stderr)
            return 1
        from . import adhoc  # lazy: adhoc imports events at the top of the module
        return adhoc.hook(args)
    event = args.event
    payload = {}
    if event not in AGENT_RUN:  # run by the agent from its shell: stdin is no hook payload
        payload = claude.payload(event, sys.stdin.read())
    if claude.ignore(event, payload):
        return 0  # /clear ends a session, but the agent keeps working in the same pane
    core.prepare_env()
    try:
        found = context(payload.get("cwd") or os.getcwd())
    except (OSError, ValueError) as caught:
        # An unreadable links file or a missing git binary: no card to retry against, but the
        # hook still must not crash the agent, and `done` still must not report false success.
        line = f"{event}: {' '.join(str(caught).split())}"
        log(line)
        if event in AGENT_RUN:
            print(line, file=sys.stderr)
            return 1
        return 0
    if found is None:
        if event in AGENT_RUN:
            cwd = payload.get("cwd") or os.getcwd()
            line = f"{event}: not inside a muster worktree (cwd {cwd})"
            log(line)
            print(line, file=sys.stderr)
            return 1
        return 0
    git_dir, link = found
    if link.get("kind") == track.KIND:  # a Full access run: every event is reported; its own agent's dialog is also held
        session = track.session_name(payload)
        held = event == "permission" and not payload.get("agent_id")  # a subagent's dialog shows only after the hook returns
        ended, still = [], False
        try:
            if event in ("prompt", "stop"):  # the terminal may have ended a dialog a held hook still has open
                ended = bridge.settle(link["card"], payload, session=session)
                still = any(r.get("run_card") == link["card"] and r.get("session") == session
                            and r.get("kind") in ("question", "permission") for r in decisions.open_requests())
        except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
            log(f"settle {event}: {' '.join(str(caught).split())}")
        try:
            track.hooked(link, "ask" if event == "permission" else event, payload, closed=bool(ended), held=still, bridged=held)
        except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
            log(f"track {event}: {' '.join(str(caught).split())}")
        return bridge.wait(git_dir, link, payload, session=session) if held else 0
    if event == "ask":
        return 0
    if claude.asked_by_shell(event, payload) and not core.adapter(link.get("agent_kind") or "claude").DIALOG:
        return 0  # the agent's own ask command finished: no answer, its wait card stays open
    progress.hooked(link.get("card"), event, payload)  # the status message's evidence; never raises
    if payload.get("hook_event_name") == "Heartbeat":
        return 0  # evidence only (progress.hooked)
    if event == "stop":
        return 0  # fires at every turn end; an issue run has nothing else to do with it
    if event == "duplicate":
        return duplicate(link, args.url, getattr(args, "verdict", None))
    if event == "propose":
        return propose(link["card"], args.url, git_dir=str(git_dir), link=link)
    if event == "permission":  # before the gate and the outbox: it waits, and prints only a decision
        return bridge.wait(git_dir, link, payload)
    if event == "prompt":
        try:  # before the early returns: the pane may have ended a dialog muster still holds open
            bridge.settle(link["card"], payload)
        except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
            log(f"settle card {link['card']}: {' '.join(str(caught).split())}")
    if event == "prompt" and link.get("launch_dir"):
        with contextlib.suppress(OSError, ValueError):  # the launch's evidence that its brief arrived
            launcher.prompt_seen(link["launch_dir"], payload)
    if event == "done":
        match = PR_URL.fullmatch(args.url or "")
        if not match or match.group(1).lower() != link["repo"].lower():
            print(f"usage: {config.muster_name()} hook done https://github.com/{link['repo']}/pull/<n>", file=sys.stderr)
            return 2
        # A links file from before "branch" was recorded: the branch every intake launch uses.
        branch = link.get("branch") or f"{config.settings['branch_prefix']}{link['issue']}"
        try:
            head = json.loads(core.run(["gh", "pr", "view", args.url, "--json", "headRefName"]))["headRefName"]
            line = None if head == branch else f"done: {args.url} is from {head}, not {branch}"
        except (core.CommandError, ValueError, KeyError, TypeError) as caught:
            line = f"done: cannot read the head branch of {args.url}: {' '.join(str(caught).split())}"
        if line:
            log(line)
            print(line, file=sys.stderr)
            return 1
        detail = args.url
    else:
        detail = claude.detail(payload)
    from . import runs  # lazy: runs imports events at the top of the module
    card = link["card"]
    try:
        pin, why = gate(card, git_dir, event, payload, f"{config.muster_cli()} hook propose <file>")
    except Exception as caught:  # noqa: BLE001 - fail closed, and say why
        pin, why = None, f"muster could not check this approval request: {' '.join(str(caught).split())}"
    if why:
        log(f"{event} card {card}: approval request denied: {why}")
        return deny(why)
    if event == "notification" and claude.ask(payload) is not None:
        with contextlib.suppress(OSError):
            bridge.write_pin(git_dir, pin)  # the bridge's request for this question carries it
    queued = runs.pending(card)
    if event == "prompt" and (queued[-1].name.endswith("-prompt.json") if queued
                              else not (git_dir / core.WAIT_KIND).exists()):
        return 0  # every PostToolUse lands here: nothing open, or one queued prompt is enough
    try:
        # Saved before any move, so a hook killed mid-move leaves its event for the flush.
        try:
            path = enqueue(card, event, detail, payload, pin, git_dir=str(git_dir), link=link)
        except Exception as caught:
            if not pin:
                raise
            why = unsaved(pin, caught)  # an unsaved approval dialog would be one no card tracks
            log(f"{event} card {card}: approval request denied: {why}")
            return deny(why)
        drained = runs.drain(card, wait=event == "done")  # only done waits: the agent reads its answer
        if not path.exists():
            if event != "done":
                return 0
            now = status(card)  # an archived run card's entry is dropped, not completed
            if now != "done":
                raise core.CommandError(f"done: card {card} is {now}; complete it by hand")
            print(f"done: card {card} -> done")
            return 0
        if not drained:
            return 0  # another hook or the flush holds the queue and delivers it
        # The queue stops at its oldest failure, which may be an earlier event's.
        first = json.loads(runs.pending(card)[0].read_text())
        error = first.get("error") or "not delivered"
        raise core.CommandError(error if first.get("unfinished") else f"{error} (queued for the flush)")
    except Exception as caught:  # a hook must never crash the agent
        line = f"{event} card {card}: {' '.join(str(caught).split())}"
        log(line)
        if event == "done":
            print(line, file=sys.stderr)
            return 1
        return 0


# A shut-in pi or omp role's events (pi_events.ts, MUSTER_EVENTS): the hook names each file may carry, per event.
WALLED = {"prompt": ("UserPromptSubmit", "PostToolUse", "Heartbeat"), "stop": ("Stop",), "session-end": ("SessionEnd",)}
EVENT_FILE = re.compile(r"[0-9]{21}-(prompt|stop|session-end)")
MAX_EVENT_BYTES = 256 * 1024
MAX_EVENTS = 200  # per pass: a flood waits for the next flush, it never holds this one
MAX_LISTED = 1000  # names one pass reads from the folder; more blocks the run instead of sorting an unbounded list


def blocked(card, kind, why):
    """A shut-in role's event folder muster will not read: logged, and the run blocked with the reason, once."""
    log(f"{card}: {why}")
    with contextlib.suppress(Exception):
        if status(card) == "ready":
            core.kanban("block", "--kind", "needs_input", card, why)


def walled(run):
    """True for a run whose pi or omp role is shut in: its hook events arrive as files (drain), never from its pane."""
    return bool(run.get("role") or run.get("pipeline")) and core.adapter(core.kind_of(run.get("launch"))).EVENT_FILES


def drain(directory):
    """Feeds a shut-in pi or omp role's event files through `muster hook`'s own code (adhoc.handle), oldest first,
    each deleted as it is taken. Called at the start of every flush pass (runs.flush) and inside every wait for prompt
    evidence (launcher.seen, other_prompt_since).

    Cut test: without it such a role has no prompt evidence, no stop and no session end (`muster hook` cannot run
    inside srt). The folder is the agent's to write, so every file is hostile: the folder is opened without following
    a link (a link blocks the run, with the reason), at most MAX_LISTED names are read from it (more blocks the run),
    only regular files with one link, at most MAX_EVENT_BYTES, named for a whitelisted event, are read, without
    following a link or waiting on a FIFO; the payload is rebuilt from a whitelist (take); malformed ones are dropped
    and logged; an OSError costs only that file.

    A launch's wait, a recover and the flush can each call this at once, so one at a time holds a non-blocking flock
    on <run>/events.lock (the run folder, which no role writes); a second caller returns at once, and the events reach
    the outbox in the order they were written. An event taken and then lost to a crash before it reached the outbox
    is accepted, as for a hook killed mid-run."""
    from . import pi  # lazy, as adhoc's is in take

    directory = Path(directory)
    card = directory.name
    try:
        run = json.loads((directory / "run.json").read_text())
        kind = core.kind_of(run.get("launch"))
        filed = walled(run)
    except (OSError, ValueError, AttributeError):
        return
    if not filed:
        return
    with open(directory / "events.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # another process is taking this run's events, in order
        try:
            cache = os.open(directory / "cache", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                folder = os.open("events", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=cache)
            finally:
                os.close(cache)
        except FileNotFoundError:
            return  # no event yet
        except OSError as error:  # a link (ELOOP), not a folder (ENOTDIR), unreadable: never followed
            blocked(card, kind, f"a {kind} role that is shut in reports its turns only through "
                                f"{directory / 'cache' / 'events'}, which is not a plain folder muster can read "
                                f"({error.strerror}), so none of its events are taken. Look at that path")
            return
        try:
            names, seen = [], 0
            with os.scandir(folder) as entries:
                for entry in entries:
                    seen += 1
                    if seen > MAX_LISTED:
                        break
                    if not entry.name.startswith("."):
                        names.append(entry.name)
            if seen > MAX_LISTED:
                blocked(card, kind, f"a {kind} role that is shut in has written more than {MAX_LISTED} files into "
                                    f"{directory / 'cache' / 'events'}, more than its turns could make, so none of its "
                                    f"events are taken. Look at that folder, then empty it")
                return
            for name in sorted(names)[:MAX_EVENTS]:
                try:
                    fed = take(card, folder, name)
                except OSError as error:
                    log(f"{card}: event {name!r}: {error}")
                    continue
                if fed == ("session-end", "quit") and not run.get("pipeline"):
                    pi.forget(directory)  # its one session is over: its credential goes (pipeline.close_tabs does a session's)
        finally:
            os.close(folder)


def take(card, folder, name):
    """One event file, claimed by unlinking it (a second drain finds it gone), fed to adhoc.handle with its payload
    rebuilt from WALLED: hook_event_name, a UserPromptSubmit's prompt, a session end's reason as quit or clear.
    A UserPromptSubmit ends the requests asked before the time in its name (bridge.settle), not one asked since.
    It never ends the question the pipeline holds (run.json's pipeline_state request), because the file is the role's word, so on
    pi and omp a person who types into the pane does not end a pipeline stop question; they tap a button.
    Returns (event, reason) when fed, else None. Every descriptor it opens is closed, whatever the entry is; a folder
    is removed when it is empty and left otherwise."""
    from . import adhoc, pipeline  # lazy: both import events at the top of the module

    match = EVENT_FILE.fullmatch(name)
    raw, why = None, None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except OSError as error:  # a link (ELOOP), gone, unreadable
        why = error.strerror
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name, dir_fd=folder)
    else:
        try:
            info = os.fstat(fd)
            if stat.S_ISDIR(info.st_mode):
                why = "a folder"
                with contextlib.suppress(OSError):
                    os.rmdir(name, dir_fd=folder)
            else:
                why = ("not an event name" if not match else "not a regular file" if not stat.S_ISREG(info.st_mode)
                       else "more than one link" if info.st_nlink != 1
                       else f"over {MAX_EVENT_BYTES} bytes" if info.st_size > MAX_EVENT_BYTES else None)
                try:
                    os.unlink(name, dir_fd=folder)
                except FileNotFoundError:
                    return None  # another drain took it first
                if not why:
                    raw = os.read(fd, MAX_EVENT_BYTES + 1)  # one read, as pipeline._read_file does
        finally:
            os.close(fd)
    try:
        if why:
            raise ValueError(why)
        if len(raw) > MAX_EVENT_BYTES:
            raise ValueError(f"over {MAX_EVENT_BYTES} bytes")  # it grew after fstat
        payload = json.loads(raw)
        if not isinstance(payload, dict) or payload.get("hook_event_name") not in WALLED[match.group(1)]:
            raise ValueError("not this event's payload")
    except (ValueError, RecursionError) as error:
        log(f"{card}: event {name!r} dropped: {error}")
        return None
    event, clean = match.group(1), {"hook_event_name": payload["hook_event_name"]}
    if event == "session-end" and payload.get("orchestrator") is True:
        return None  # issue 174: the orchestrator's end is not the coder's; a finish would publish a standby coder's half-done work
    if clean["hook_event_name"] == "UserPromptSubmit" and isinstance(payload.get("prompt"), str):
        clean["prompt"] = payload["prompt"]
    if event == "session-end":
        clean["reason"] = "quit" if payload.get("reason") == "quit" else "clear"
    if clean["hook_event_name"] == "UserPromptSubmit":
        try:  # the name starts with the milliseconds it was written at (pi_events.ts)
            held = None
            with contextlib.suppress(FileNotFoundError):  # an ad-hoc run has no pipeline state
                held = pipeline.load(card).get("request")
            bridge.settle(card, clean, before=int(name[:15]) / 1000, keep=held)
        except Exception as error:  # noqa: BLE001 - the prompt is still fed
            log(f"{card}: event {name!r} settle: {error}")
    adhoc.handle(card, event, io.StringIO(json.dumps(clean)))
    return event, clean.get("reason")
