"""progress: what a run's one status message says (issue #46). Evidence only; nothing here acts on the run.

Writers touch one file per kind in <data dir>/runs/<run_card>/activity/; its mtime is when it was observed:
  launched  launcher.ensure, once the brief is sent (JSON: the launch dir and the brief's sha256)
  prompt    UserPromptSubmit: the brief, a send-back, a typed reply. Never shown as tool activity
  tool      PostToolUse / PostToolUseFailure, the main agent's or a subagent's
  beat      a pi or omp session's heartbeat (pi_events.ts): its model is streaming, or a tool of its is running
  stop      Stop: the agent ended its turn
  end       SessionEnd (not /clear)
  review    a verified pull request (text: its url): events.move done, adhoc.complete, decisions.rereview
  proposal  a saved design version (text: "v2"): events.propose
  recommended  the coordinator's recommendation was recorded: decisions.recommend, recommend_design
  revision  the human's feedback or plan revisions reached the agent (delivery evidence): decisions
  blocked   the role ended a revision's turn with a blocked note (BLOCKED.md): adhoc.deliver
  resolved  cleanup.resolve: the work of a run with no conversation reference resolved (text: the time)
Only `launched` and `resolved` make the directory, so a run from before this feature, or one cleanup removed, gets nothing.
Brief receipt is the prompt hook's own evidence (launcher.seen_at), and "needs your decision" is the open requests the
human must answer (muster.decisions), which only their own paths end. herdr's screen state is never read.

<data dir>/runs/<run_card>/progress.json is the message record the gateway keeps: {mid, thread, key, text, edited_at,
final, posting, lost, retry_at}. Only hooks and completions write activity, so a message edit never moves a time.
"""

import collections
import contextlib
import json
import os
import re
import time

from . import config, conversation, core, launcher, sendback

QUIET = 15 * 60  # s without a tool before the message says no new activity was observed
REFRESH = 5 * 60  # s between edits that only age the same state's times
RETRY = 60  # s before a send or edit the platform refused is tried again
WORKING = "Working · "  # the working state's line opens with this; a channel may mark it (Slack: a spinning emoji)


def activity(run_card):
    return config.data_dir() / "runs" / run_card / "activity"


def path(run_card):
    return config.data_dir() / "runs" / run_card / "progress.json"


def load(run_card):
    try:
        return json.loads(path(run_card).read_text())
    except (OSError, ValueError):
        return {}


def save(run_card, **fields):
    core.save_json(path(run_card), {**load(run_card), **fields})


def touch(run_card, kind, text=None):
    """Record one observation now. Never raises: evidence is best effort and a hook never fails the agent."""
    try:
        directory = activity(run_card)
        if kind == "launched":
            directory.mkdir(parents=True, exist_ok=True)
        elif not directory.is_dir():
            return
        file = directory / kind
        if text is None:
            file.touch()
        else:
            file.write_text(text)
        now = time.time_ns()
        os.utime(file, ns=(now, now))
    except OSError as caught:
        with contextlib.suppress(OSError):  # an unwritable log must not fail a launch or a completion either
            core.log("progress", f"{run_card}: {kind}: {caught}")


def launched(run_card, directory, sha, again=False):
    """`again`: a launch already delivered before (a recover); only a run tracked from its first send is kept up."""
    if not (again and not activity(run_card).is_dir()):
        touch(run_card, "launched", json.dumps({"dir": str(directory), "sha256": sha}))


HOOKED = {("prompt", "UserPromptSubmit"): "prompt", ("prompt", "PostToolUse"): "tool",
          ("prompt", "PostToolUseFailure"): "tool", ("prompt", "Heartbeat"): "beat"}


def hooked(run_card, event, payload):
    """A pane hook's observation (claude.hook_settings names the events)."""
    try:
        name = payload.get("hook_event_name") if isinstance(payload, dict) else None
        kind = {"stop": "stop", "session-end": "end"}.get(event) or HOOKED.get((event, name))
        if kind and isinstance(run_card, str) and run_card:
            touch(run_card, kind)
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
        with contextlib.suppress(Exception):
            core.log("progress", f"{run_card}: {event}: {caught}")


def tracked(skip=()):
    """Run cards with a launched run whose message is not final yet; `skip`: run cards already known final."""
    names = (file.parent.parent.name for file in sorted((config.data_dir() / "runs").glob("*/activity/launched")))
    return [n for n in names if n not in skip and not load(n).get("final")]


def record(run_card):
    """The run's launch record (an issue run's launch.json, else an ad-hoc run's run.json), or {}."""
    for file in (core.intake_dir() / run_card / "launch.json", config.data_dir() / "runs" / run_card / "run.json"):
        try:
            rec = json.loads(file.read_text())
            if isinstance(rec, dict) and rec.get("repo"):
                return rec
        except (OSError, ValueError):
            continue
    return {}


def name(run_card, ref):
    """The run as its message names it: its topic's name, else the same name built from its launch record."""
    if ref and ref.get("name"):
        return ref["name"]
    rec = record(run_card)
    try:
        return conversation.name(rec["repo"], rec.get("title") or "", issue=rec.get("issue"), branch=rec.get("branch"))
    except (KeyError, TypeError, AttributeError):
        return run_card


SLUG = re.compile(r"[\w.-]+/[\w.-]+")


def identity(run_card, fallback=None):
    """(short title, issue url or None, link label): what a thread parent shows. The url is built from the launch
    record's repo slug and issue number, never from text an agent wrote. `fallback`: the title without a record."""
    rec = record(run_card)
    repo, issue, branch = str(rec.get("repo") or ""), rec.get("issue"), rec.get("branch") or ""
    title = conversation.short(rec.get("title") or "", repo) or branch or fallback or run_card
    if SLUG.fullmatch(repo) and isinstance(issue, int) and not isinstance(issue, bool):
        return title, f"https://github.com/{repo}/issues/{issue}", f"Issue #{issue}"
    return title, None, branch


def mtimes(run_card):
    out = {}
    for file in activity(run_card).iterdir() if activity(run_card).is_dir() else ():
        out[file.name] = file.stat().st_mtime
    return out


def mark_resolved(run_card, at):
    """Record that the work of a run with no conversation reference resolved at `at` (cleanup.resolve, issue #501).
    A run with a topic records `resolved_at` in its conversation file instead. Makes the activity folder: a run from
    before the activity files has none. Raises OSError; the caller reports it."""
    directory = activity(run_card)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "resolved").write_text(str(at))


def resolved_at(run_card, ref=None):
    """When cleanup saw the run's work resolve: its conversation reference's `resolved_at`, else the `resolved`
    activity record (mark_resolved), else None. Never raises."""
    if (ref or {}).get("resolved_at"):
        return ref["resolved_at"]
    try:
        return float((activity(run_card) / "resolved").read_text())
    except (OSError, ValueError):
        return None


def reviewed_pr(run_card):
    """The number of the pull request the run's `review` record names (the one its run verified), or None. Never
    raises. cleanup.resolve reads it so a reused branch name does not hand a run an older run's merge (#501)."""
    try:
        found = re.search(r"/pull/(\d+)", (activity(run_card) / "review").read_text())
    except OSError:
        return None
    return int(found.group(1)) if found else None


def hm(t):
    return time.strftime("%H:%M", time.localtime(t))


HELD_BY_OTHERS = ("working", "revising", "finished")  # rows whose actor is not the human but can hold an open request


def needs(reqs):
    """run_card -> [(created_at, what)]: each open request, and each unanswered question, the human must answer now.
    A builder's Approval question is not one while its version waits for the coordinator's review (no recommendation
    since the proposal was saved), nor while an open design review for its version stands in for it: that review is
    the one decision shown."""
    from . import decisions  # decisions writes progress evidence: imported here, not at the top

    designs = {(r["run_card"], json.dumps(r.get("proposal"), sort_keys=True)) for r in reqs
               if r["kind"] == "design" and r["status"] == "open"}
    out = {}
    for r in reqs:
        if r.get("status") != "open":
            continue
        kind = r["kind"]
        if kind == "question":
            slot, partial = decisions.approval_slot(r), r.get("partial") or {}
            left = [n for n in range(len(r["questions"])) if str(n) not in partial]
            if slot in left:
                m = mtimes(r["run_card"])
                if ((r["run_card"], json.dumps(r["proposal"], sort_keys=True)) in designs
                        or m.get("proposal", 0) > m.get("recommended", 0)):
                    left.remove(slot)
            word = {"Release": "release", "Root cause": "root cause", "Not live": "not live"}.get(
                r["questions"][0].get("header"), "question") if r.get("held") else "question"
            what = [word] * len(left)
        else:
            what = [{"permission": "permission", "feedback": "feedback to send"}.get(kind) or (
                f"design v{(r.get('proposal') or {}).get('version')}" if kind == "design" else pr_name(r.get("pr")))]
        out.setdefault(r["run_card"], []).extend((r.get("created_at", 0), w) for w in what)
    return out


def opened(url):
    """A completed run's one-line summary, the human's ping: the pull request is open and under review, nothing
    merged or deployed. The coordinator reviews a completed run card by its kind (skill muster:coordinate)."""
    who = config.settings.get("coordinator_name") or "Coordinator"
    return f"🔍 {pr_name(url)} opened · {who} is reviewing it. Nothing to decide yet; nothing is merged or deployed. {url}"


def pr_name(url):
    """"PR #47" from a pull request url (the verified one the `review` evidence holds), else "the pull request"."""
    found = re.search(r"/pull/(\d+)", url or "")
    return f"PR #{found.group(1)}" if found else "the pull request"


def ago(t, now):
    return f"{int((now - t) // 60)} min ago ({hm(t)})"


def state(run_card, now, waits, ref, archived, got=None):
    """(key, text, final) for the run's message, in human terms: what is happening and whether it needs the human.
    `waits`: (created_at, what) of each open request the human must answer (gateway.needs: an Approval question
    still under the coordinator's review is not one). `ref`: its conversation reference or None. `archived`: the
    run card reads archived (True), or not. The first match wins: a decision the human owes outranks everything but
    the run's end."""
    ref, who = ref or {}, config.settings.get("coordinator_name") or "Coordinator"
    m = mtimes(run_card)

    def read(kind):
        return (activity(run_card) / kind).read_text().strip() if kind in m else ""

    if archived is True or ref.get("state") in ("retiring", "deleted"):
        return "archived", "Archived", True
    from . import release  # lazy: release imports decisions, which imports progress

    rel = release.of(run_card)  # None unless this run's pull request merged in a repo that names a deploy branch
    said = release.words(rel) if rel else None
    covered = got is not None and got[0] is not None  # the state table places this run: it picks the words
    if said and not waits and not covered:  # an open request (release now, root cause) still outranks it, below
        return said
    resolved = resolved_at(run_card, ref) and not (rel and waits)  # cleanup saw the merge; a human's close of the topic is not this
    if resolved and not (covered and said):  # a covered run with release words keeps them: told(), below
        # Final, so never read again: it states the merge and what was known then; the Activate card is current.
        pr, kind = pr_name(read("review")), read("activation").split(" ")[0]
        if kind in ("steps", "unknown"):
            known = "activation not verified at merge" if kind == "steps" else "activation unknown"
            # run state: merged or live (muster/states.py); this key "finished" is not the state finished, issue #376
            return "finished", f"✅ {pr} merged · {known}; current state on its Activate card", True
        return "finished", f"✅ Finished · {pr} merged" + (" · nothing to activate" if kind == "none" else ""), True
    if covered:
        key, text, final = told(got, run_card, now, waits, m, read, rel, who)
        # cleanup's record ends the message, as it does above, unless the release moves again
        return key, text, final or bool(resolved and not release.owns(run_card))
    try:
        launch = json.loads((activity(run_card) / "launched").read_text())
        seen = launcher.seen_at(launch["dir"], launch["sha256"])
    except (OSError, ValueError, KeyError, TypeError):
        seen = None
    tool, prompt, stop = m.get("tool"), m.get("prompt", 0), m.get("stop", 0)
    latest = max(tool or 0, prompt)
    if waits:  # before the session's end: a merge or plan decision outlives the agent's session
        first, counts = min(t for t, _ in waits), collections.Counter(w for _, w in waits)
        what = ", ".join(w if n == 1 else f"{n} {w}s" for w, n in counts.items())
        return f"waiting:{len(waits)}:{first}", f"🟡 Your decision: {what} · since {hm(first)}", False
    if m.get("end", 0) > max(latest, stop):
        return "ended", f"Session ended {hm(m['end'])} · the agent is not running", False
    recommended, review = m.get("recommended", 0), m.get("review", 0)
    if m.get("proposal", 0) > recommended:
        plan = f"design {read('proposal')}" if read("proposal") else "the design"
        return f"reviewing:{m['proposal']}", f"🔍 {who} is reviewing {plan} · nothing to decide yet", False
    revision = sendback.state(m)
    if revision == "blocked":  # this turn's end left a note; its wait card is no open request
        return f"waiting:blocked:{stop}", f"🟡 Your decision: the agent is blocked · since {hm(stop)}", False
    if revision:
        return (f"revision:{m['revision']}",
                f"↩️ Feedback delivered {hm(m['revision'])} · revisions pending" + (
                    f" · last activity {ago(tool, now)}" if revision == "working" else ""), False)
    if review > prompt:
        pr = pr_name(read("review"))
        if review > recommended:
            return f"review:{review}", f"🔍 {who} is reviewing {pr} · nothing to decide yet", False
        return f"reviewed:{recommended}", f"{pr} open · {who} reviewed it", False
    if stop > latest:
        return "turn", f"Turn ended {hm(stop)} · the agent is waiting at its prompt, no question open", False
    if seen is None:  # prompt evidence is best effort: a verified review or a turn end above outranks its absence
        return "launched", f"Dispatched {hm(m.get('launched', now))} · waiting for the agent to start", False
    last = tool if tool is not None else seen
    if now - last >= QUIET:
        return "quiet", (f"Quiet {int((now - last) // 60)} min · " + (
            f"last tool {hm(tool)}" if tool is not None else f"started {hm(seen)}, no tool activity yet") +
            " · long tools can be quiet"), False
    if tool is None:
        return "received", f"Started {hm(seen)} · no tool activity yet", False
    return "working", f"{WORKING}last activity {ago(tool, now)}", False


def build_request(run_card):
    """The run's open or answered build request (its reviewed pull request's), or None."""
    from . import decisions  # lazy: decisions imports progress

    return next((r for r in decisions.for_run_card(run_card)
                 if r.get("kind") == "build" and r.get("status") in ("open", "answered")), None)


def checks_tail(req, now):
    """(reading, tail) for a build request or None. reading is decisions.checks_of(req) or {}. tail is "" for no
    reading or a passed one, else " · checks running" or " · <result>", plus " (read HH:MM)" when the reading is
    10 min old or more. told() adds the tail to the run's text and why_line() to its why, so the two agree (#442)."""
    from . import decisions  # lazy: decisions imports progress

    c = (decisions.checks_of(req) if req else None) or {}
    if c.get("result") in (None, "passed"):
        return c, ""
    tail = " · checks running" if c["result"] == "running" else f" · {c['result']}"
    if now - c.get("at", now) >= 600:
        tail += f" (read {hm(c['at'])})"
    return c, tail


def why_line(state, actor, run_card, now):
    """status's why for a covered run: the table's line (states.why), and at recommended the check words of the run's
    build request, the same words told() puts in the text. None for a pair the table lacks."""
    from . import states  # lazy: states imports this module's neighbours

    line = states.why(state, actor)
    if line is None or state != "recommended":
        return line
    return line + checks_tail(build_request(run_card), now)[1]


def told(got, run_card, now, waits, m, read, rel, who):
    """(key, text, final) for a run the state table places (states.check's tuple `got`): its words follow the table's
    state and who acts, not file times. A pair the table lacks gets the state's name and its one-line reason."""
    from . import (
        decisions,  # lazy: decisions imports progress
        release,  # lazy: release imports decisions, which imports progress
        states,  # lazy: states imports this module's neighbours
    )

    state = got[0]
    actor = who_acts(got, waits, run_card)
    pr = pr_name(read("review")) if "review" in m else "the pull request"
    rel_words = release.words(rel) if rel else None
    tool, stop = m.get("tool"), m.get("stop", 0)
    first = what = decision = None
    if waits:
        first, counts = min(t for t, _ in waits), collections.Counter(w for _, w in waits)
        what = ", ".join(w if n == 1 else f"{n} {w}s" for w, n in counts.items())
        decision = f"🟡 Your decision: {what} · since {hm(first)}"
    req = build_request(run_card)
    rec = (req or {}).get("recommended")
    c, tail = checks_tail(req, now)
    if req and decisions.held_off(req):
        rec = decisions.NOT_YET  # shown only: the saved advice stays (decisions.advised)
    reviewed = (f" · reviewed: {rec}" if rec else "") + tail
    if actor == "human" and decision and state in HELD_BY_OTHERS:
        return f"{state}:{len(waits)}:{first}", decision, False
    if state == "asking" and actor == "coordinator":
        plan = f"design {read('proposal')}" if read("proposal") else "the design"
        return f"asking:reviewing:{m.get('proposal', 0)}", f"🔍 {who} is reviewing {plan} · nothing to decide yet", False
    if state == "gone":
        return "gone", "Archived", True
    if state == "launching":
        return "launching", f"Dispatched {hm(m.get('launched', now))} · waiting for the agent to start", False
    if state == "launch-failed":
        return "launch-failed", "🟡 Your decision: the launch failed · recover it or archive it", False
    if state == "working":
        if tool is None:
            return "working", f"{WORKING}no tool activity yet", False
        if now - tool >= QUIET:
            return "working:quiet", (f"Quiet {int((now - tool) // 60)} min · last tool {hm(tool)}"
                                     " · long tools can be quiet"), False
        return "working", f"{WORKING}last activity {ago(tool, now)}", False
    if state == "asking" and actor == "human":
        if waits:
            return f"asking:{len(waits)}:{first}", decision, False
        return f"asking:blocked:{stop}", (f"🟡 Your decision: the agent is blocked · since {hm(stop)}" if stop > 0
                                          else "🟡 Your decision: a question waits for you"), False
    if state == "asking" and actor == "agent":
        return "asking:agent", "The run's own agent is answering a question", False
    fixed = {("stopped", None): "Stopped · nobody acts", ("recorded", None): "Root cause recorded · no change made",
             ("dismissed", None): "Dismissed · no change made",
             ("deciding-merge", "agent"): f"The run's own agent decides the merge of {pr}",
             ("finished-skipped", "human"): "🟡 Your decision: finished with skipped work",
             ("merging", "engine"): f"Merging {pr}", ("merged", "cleanup"): f"✅ {pr} merged"}
    if (state, actor) in fixed:
        return {("merged", "cleanup"): "merged:done"}.get((state, actor), state), fixed[(state, actor)], False
    if (state, actor) == ("finished", "coordinator"):
        return f"finished:review:{m.get('review', 0)}", f"🔍 {who} is reviewing {pr} · nothing to decide yet", False
    if (state, actor) == ("finished", None):
        return "finished:open", (f"{pr} open · nothing to decide" if "review" in m else "Finished · nothing to decide"), False
    if (state, actor) == ("recommended", "human"):
        return f"recommended:{m.get('recommended', 0)}:{c.get('result')}", f"🟡 Your decision: {pr} · {who} reviewed it{reviewed}", False
    if (state, actor) == ("recommended", "engine"):
        return f"recommended:waiting:{c.get('result')}", f"{pr} merges by itself once its checks pass{reviewed}", False
    if (state, actor) == ("revising", "session"):
        return f"revising:{m.get('revision', 0)}", (
            f"↩️ Feedback delivered {hm(m.get('revision', now))} · revisions pending"
            + (f" · last activity {ago(tool, now)}" if tool is not None else "")), False
    if (state, actor) == ("merged", "human"):
        if waits:
            return f"merged:{len(waits)}:{first}", decision, False
        if rel_words:
            return "merged:" + rel_words[0], rel_words[1], False
        return "merged", f"{pr} merged · the release is your decision", False
    if state in ("not-released", "releasing", "live") and rel_words:
        return f"{state}:" + rel_words[0], rel_words[1], rel_words[2]
    if (state, actor) == ("not-live", "human") and rel_words:
        if waits:
            return f"not-live:{len(waits)}:{first}", decision, False
        return "not-live:" + rel_words[0], rel_words[1], rel_words[2]
    line = states.why(state, actor) or state
    return state, line[:1].upper() + line[1:], False


def who_acts(got, waits, run_card):
    """The one answer to who must act for a covered run (states.check's tuple `got`): states.acts(), then the two
    things only the open requests show. status.entry() (actor, why) and told() (words) both call this, so they agree."""
    from . import (
        decisions,  # lazy: decisions imports progress
        states,  # lazy: states imports this module's neighbours
    )

    state, actor = got[0], states.acts(got[0], got[1], got[3])
    if state == "asking" and actor == "human" and not waits:
        m = mtimes(run_card)
        if m.get("proposal", 0) > m.get("recommended", 0):
            return "coordinator"  # an Approval question for a design the coordinator has not reviewed: needs() leaves it out
    if waits and state in HELD_BY_OTHERS and actor in ("session", "coordinator", None):
        return "human"  # a permission, a role's question, a send-back retry: open requests the table does not read
    if state == "merged" and actor == "human" and not any(
            r.get("status") == "open" and (r.get("release") or {}).get("ask") not in (None, "merge")
            for r in decisions.for_run_card(run_card)):
        # Release asks once, on the newest run's card, and releasing it releases every held change: an older run
        # with no request of its own has nothing for the human, so cleanup is who acts (Home: Done).
        return "cleanup"
    return actor


def due(saved, key, text, now):
    """A new state edits at once; the same state's aging times at most every REFRESH."""
    return saved.get("key") != key or (text != saved.get("text") and now - saved.get("edited_at", 0) >= REFRESH)
