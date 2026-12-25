"""progress: what muster says about a run in one line (issue #46). Evidence only; nothing here acts on the run.

Writers touch one file per kind in <data dir>/runs/<run_card>/activity/; its mtime is when it was observed:
  launched  launcher.ensure, once the brief is sent (JSON: the launch dir and the brief's sha256)
  prompt    UserPromptSubmit: the brief, a send-back, a typed reply. Never shown as tool activity
  tool      PostToolUse / PostToolUseFailure, the main agent's or a subagent's
  beat      a pi or omp session's heartbeat (pi_events.ts): its model is streaming, or a tool of its is running
  stop      Stop: the agent ended its turn
  end       SessionEnd (not /clear)
  review    a verified pull request (text: its url): events.move done, adhoc.complete, decisions.rereview
  recommended  the coordinator's recommendation was recorded: decisions.recommend
  revision  the human's feedback reached the agent (delivery evidence): decisions
  blocked   the role ended a revision's turn with a blocked note (BLOCKED.md): adhoc.deliver
  resolved  cleanup.resolve: the work of the run resolved (text: the time)
Only `launched` and `resolved` make the directory, so a run from before this feature, or one cleanup removed, gets nothing.
"Needs your decision" is the open requests the human must answer (muster.decisions), which only their own paths end.
A run with a stored state gets its words from the state table (told); the times of these files only feed those words.
herdr's screen state is never read.
"""

import collections
import contextlib
import json
import math
import os
import re
import time

from . import config, core

QUIET = 15 * 60  # s without a tool before the message says no new activity was observed
SHORT = 48  # characters of a title in a run's name
WORKING = "Working · "  # the working state's line opens with this
STEP, BUCKETS = 300, 24  # recent(): 24 buckets of 5 minutes, the last 2 hours
# ponytail: history() reads at most this much of the end of prompt-seen.jsonl. A run that logs more than 256 KiB in 2 hours
# (about 2,500 events) shows only the newest part; read further back when a real run does.
TAIL = 256 * 1024


def activity(run_card):
    return config.data_dir() / "runs" / run_card / "activity"


def short(title, repo=""):
    """A run's title as people name it: a leading repo or product tag ("muster: …", "[app] …") dropped, cut at a word
    near SHORT. The full title stays in the linked issue."""
    text = " ".join(str(title or "").split())
    tag = re.match(r"\[([^\]]+)\]\s*|([\w.-]+):\s+", text)
    if tag and (tag.group(1) or tag.group(2)).lower() in {repo.split("/")[-1].lower(), "muster"}:
        text = text[tag.end():]
    if len(text) <= SHORT:
        return text
    return (text[:SHORT].rsplit(" ", 1)[0] or text[:SHORT]).rstrip(" ,;:-") + "…"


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
          ("prompt", "PostToolUseFailure"): "tool", ("prompt", "SubagentActivity"): "tool", ("prompt", "Heartbeat"): "beat",
          ("permission", "PermissionRequest"): "ask"}  # the person's request is open (bridge.wait)


def receipt(kind, payload):
    """The line of prompt-seen.jsonl for one observed event. Only Claude Code sends PostToolUseFailure."""
    return {"event": kind, **({"failed": True} if payload.get("hook_event_name") == "PostToolUseFailure" else {})}


def hooked(run_card, event, payload):
    """A pane hook's observation (claude.hook_settings names the events)."""
    try:
        name = payload.get("hook_event_name") if isinstance(payload, dict) else None
        kind = {"stop": "stop", "session-end": "end"}.get(event) or HOOKED.get((event, name))
        if kind and isinstance(run_card, str) and run_card:
            if kind != "ask":  # a question is only a line of the log: no activity file, no word of the status reads one
                touch(run_card, kind)
            if kind in ("prompt", "tool", "beat", "stop", "ask") and not payload.get("agent_id"):
                from . import launcher, runs
                if launcher.valid_session(payload.get("session_id")):
                    launcher.append_receipt(runs.run_dir(run_card), receipt(kind, payload), payload, payload.get("at"))
    except Exception as caught:  # noqa: BLE001 - a hook never fails the agent
        with contextlib.suppress(Exception):
            core.log("progress", f"{run_card}: {event}: {caught}")


def buckets(times, end):
    """How many of the times (epoch seconds) fall in each bucket of the 2 hours that end at `end`."""
    out, start = [0] * BUCKETS, end - STEP * BUCKETS
    for at in times:
        if start <= at <= end:
            out[min(int((at - start) // STEP), BUCKETS - 1)] += 1
    return out


def recent(lines, now, full_access=False):
    """The last 2 hours of a run from the lines of its prompt-seen.jsonl. tools: prompts and tool calls, the failed ones
    too; failed: the failed ones; waiting: 1 where the run waited for the person; commits: zeros, for status.snapshot to
    fill. A line it cannot read counts nothing.

    A session's wait opens at an ask, and in a Full access run at a stop too (after a Sandboxed run's stop the engine
    reviews). It closes at the session's next event of another kind (an answer that Home gave is one: track.answered), at
    its end, or now."""
    events = []
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if (isinstance(record, dict) and (record.get("event") in ("prompt", "tool", "ask", "answer", "stop") or record.get("ended") is True)
                and type(record.get("at")) in (int, float) and record["at"] <= now):
            events.append(record)
    events.sort(key=lambda record: record["at"])  # hooks can land out of order
    end = math.ceil(now)
    opens = ("ask", "stop") if full_access else ("ask",)
    since, waits = {}, []  # session -> when its open wait began; (from, to) of each wait
    for record in events:
        session = str(record.get("session"))
        if record.get("event") in opens:
            since.setdefault(session, record["at"])
        elif session in since:
            waits.append((since.pop(session), record["at"]))
    waits += [(began, now) for began in since.values()]
    lows = [end - STEP * (BUCKETS - n) for n in range(BUCKETS)]
    waiting = [int(any(began < low + STEP and to > low for began, to in waits)) for low in lows]
    acts = [record for record in events if record.get("event") in ("prompt", "tool")]
    return {"step": STEP, "end": end, "tools": buckets([r["at"] for r in acts], end),
            "failed": buckets([r["at"] for r in acts if r.get("failed") is True], end), "waiting": waiting, "commits": [0] * BUCKETS}


def history(run_card, now, full_access=False):
    """recent() of the run's own file, which hooked and track.hooked append to. Never raises: no file gives zeros."""
    try:
        with open(activity(run_card).parent / "prompt-seen.jsonl", "rb") as file:
            file.seek(max(0, file.seek(0, os.SEEK_END) - TAIL))
            data = file.read(TAIL)
    except OSError:
        data = b""
    return recent(data.decode(errors="replace").splitlines(), now, full_access)


def mtimes(run_card):
    out = {}
    for file in activity(run_card).iterdir() if activity(run_card).is_dir() else ():
        out[file.name] = file.stat().st_mtime
    return out


def mark_resolved(run_card, at):
    """Record that the work of a run resolved at `at` (cleanup.resolve, issue #501). Makes the activity folder: a run
    from before the activity files has none. Raises OSError; the caller reports it."""
    directory = activity(run_card)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "resolved").write_text(str(at))


def resolved_at(run_card):
    """When cleanup saw the run's work resolve: the `resolved` activity record (mark_resolved), else None. Never
    raises."""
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
    """run_card -> [(created_at, what)]: each open request, and each unanswered question, the human must answer now."""
    from . import decisions  # lazy: decisions imports progress

    out = {}
    for r in reqs:
        if r.get("status") != "open" or r.get("kind") == "cleanup":
            continue  # a cleanup request asks about a worktree, not the run: it is listed under requests only
        kind = r["kind"]
        if kind == "question":
            partial = r.get("partial") or {}
            left = [n for n in range(len(r["questions"])) if str(n) not in partial]
            word = ("root cause" if decisions.ask_of(r) == "root-cause" else
                    {"release": "release", "waiting": "release", "not-live": "not live"}.get(
                        (r.get("release") or {}).get("ask"), "question")) if r.get("held") else "question"
            what = [word] * len(left)
        else:
            what = [{"permission": "permission", "feedback": "feedback to send"}.get(kind) or pr_name(r.get("pr"))]
        out.setdefault(r["run_card"], []).extend((r.get("created_at", 0), w) for w in what)
    return out


def pr_name(url):
    """"PR #47" from a pull request url (the verified one the `review` evidence holds), else "the pull request"."""
    found = re.search(r"/pull/(\d+)", url or "")
    return f"PR #{found.group(1)}" if found else "the pull request"


def ago(t, now):
    return f"{int((now - t) // 60)} min ago ({hm(t)})"


def state(run_card, now, waits, archived, got=None):
    """(key, text, final) for the run's message, in human terms: what is happening and whether it needs the human.
    `waits`: (created_at, what) of each open request the human must answer (needs). `archived`: the run reads
    archived (True), or not. `got`: the state table's answer for the run. The
    first match wins: a decision the human owes outranks everything but the run's end. A run the table does not place
    says only an open request, else that it has no stored state."""
    who = config.settings.get("coordinator_name") or "Coordinator"
    m = mtimes(run_card)

    def read(kind):
        return (activity(run_card) / kind).read_text().strip() if kind in m else ""

    if archived is True:
        return "archived", "Archived", True
    from . import release  # lazy: release imports decisions, which imports progress

    rel = release.of(run_card)  # None unless this run's pull request merged in a repo that names a deploy branch
    said = release.words(rel) if rel else None
    covered = got is not None and got[0] is not None  # the state table places this run: it picks the words
    if said and not waits and not covered:  # an open request (release now, root cause) still outranks it, below
        return said
    resolved = resolved_at(run_card) and not (rel and waits)  # cleanup saw the merge
    if resolved and (not covered or (got[0] == "merged" and not said)):
        # Final, so never read again: it states the merge and what was known then; run.json activation is current.
        pr, kind = pr_name(read("review")), read("activation").split(" ")[0]
        if kind in ("steps", "unknown"):
            known = "not confirmed live at merge" if kind == "steps" else "not confirmed live, no reviewed steps"
            return "merged", f"✅ {pr} merged · {known}; current state in its Make it live row", True
        return "merged", f"✅ Finished · {pr} merged" + (" · nothing to activate" if kind == "none" else ""), True
    if covered:
        key, text, final = told(got, run_card, now, waits, m, read, rel, who)
        # cleanup's record ends the message, as it does above, unless the release moves again
        return key, text, final or bool(resolved and (got[0] == "merged" or said) and not release.owns(run_card))
    # No stored state: a record from before every run had one, or a run whose records cannot be read (its problem row says
    # so). Its words are not worked out from the activity files: only an open request is said.
    if waits:
        first, counts = min(t for t, _ in waits), collections.Counter(w for _, w in waits)
        what = ", ".join(w if n == 1 else f"{n} {w}s" for w, n in counts.items())
        return f"waiting:{len(waits)}:{first}", f"🟡 Your decision: {what} · since {hm(first)}", False
    return "unread", "No stored state for this run", False


def build_request(run_card):
    """The run's open or answered build request (its reviewed pull request's), or None."""
    from . import decisions  # lazy: decisions imports progress

    return next((r for r in decisions.for_run_card(run_card)
                 if r.get("kind") == "build" and r.get("status") in decisions.PENDING), None)


def checks_tail(req, now):
    """(reading, tail) for a build request or None. reading is decisions.checks_of(req) or {}. tail is "" for no
    reading or a passed one, else " · checks running" or " · <result>", plus " (read HH:MM)" when the reading is
    10 min old or more. told() adds the tail to the run's text and why_line() to its why, so the two agree (#442)."""
    from . import decisions  # lazy: decisions imports progress

    c = (decisions.checks_of(req) if req else None) or {}
    verdict = decisions.verdict_of(req)[0] if c else None
    if verdict in (None, "green"):
        return c, ""
    tail = " · checks running" if verdict == "wait" else f" · {c['result']}"
    return c, tail + checks_age(c, now)


def checks_age(reading, now):
    return f" (read {hm(reading['at'])})" if now - reading.get("at", now) >= 600 else ""


def why_line(state, actor, run_card, now, activity=None):
    """status's why for a covered run: the table's line (states.why), and at recommended the check words of the run's
    build request, the same words told() puts in the text. None for a pair the table lacks."""
    from . import states  # lazy: states imports this module's neighbours

    if activity:
        return activity
    line = states.why(state, actor)
    if line is None or state != "recommended":
        return line
    req = build_request(run_card)
    return merge_wait_line(req, actor, now) or line + checks_tail(req, now)[1]


def merge_wait_line(req, actor, now):
    """The saved reason a recommended merge cannot go ahead, in both the row and its message."""
    from . import decisions  # lazy: decisions imports progress

    if req and actor in ("human", "nobody") and (stop := decisions.unready(req, now)):
        line = f"{pr_name(req.get('pr'))} cannot merge yet: {stop['why']}"
        line += checks_age(decisions.checks_of(req) or {}, now)
        if actor == "human" and not stop["stuck"]:
            return f"a request waits for you · {line}"
        return line
    return None


def told(got, run_card, now, waits, m, read, rel, who):
    """(key, text, final) for a run the state table places (states.check's tuple `got`): its words follow the table's
    state and who acts, not file times. A pair the table lacks gets the state's name and its one-line reason."""
    from . import (
        decisions,  # lazy: decisions imports progress
        release,  # lazy: release imports decisions, which imports progress
        states,  # lazy: states imports this module's neighbours
    )

    state = got[0]
    if len(got) > 5 and (line := got[5]):
        return f"{state}:applying:{got[1]}", line[:1].upper() + line[1:], False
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
    fixed = {("stopped", None): "Stopped · nobody acts", ("recorded", None): "Engine check facts recorded · no change made",
             ("dismissed", None): "Dismissed · no change made",
             ("deciding-merge", "agent"): f"The run's own agent decides the merge of {pr}",
             ("finished-skipped", "human"): "🟡 Your decision: ended with work skipped or the last step not finished",
             ("merging", "engine"): f"Merging {pr}", ("merged", "cleanup"): f"✅ {pr} merged"}
    if (state, actor) in fixed:
        return {("merged", "cleanup"): "merged:done"}.get((state, actor), state), fixed[(state, actor)], False
    if (state, actor) == ("finished", "coordinator"):
        from . import assistant, assistant_reviews

        available = assistant.availability(run_card)
        review = assistant_reviews.status(run_card) if available["ok"] else {"state": "waiting"}
        phase = review["state"]
        words = {"waiting": "Waiting for review", "active": f"🔍 Forge Assistant is reviewing {pr}",
                 "failed": f"Review needs attention · {review.get('why', '')}"}
        return f"finished:review:{phase}:{m.get('review', 0)}", words[phase], False
    if (state, actor) == ("finished", None):
        return "finished:open", (f"{pr} open · nothing to decide" if "review" in m else "Finished · nothing to decide"), False
    if state == "recommended" and (line := merge_wait_line(req, actor, now)):
        prefix = "🟡 Your decision: " if actor == "human" else ""
        return f"recommended:{actor}:{line}", prefix + line, False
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
    """Who must act for a covered run (states.check's tuple `got`), including what its open requests say.
    status.entry() (actor, why) and told() (words) both call this, so they agree."""
    from . import (
        decisions,  # lazy: decisions imports progress
        states,  # lazy: states imports this module's neighbours
    )

    if len(got) > 5 and got[5]:
        return got[1]
    state, actor = got[0], states.acts(got[0], got[1], got[3])
    if waits and state in HELD_BY_OTHERS and actor in ("session", "coordinator", None):
        return "human"  # a permission, a role's question, a send-back retry: open requests the table does not read
    if state == "recommended" and actor == "human" and (req := build_request(run_card)):
        merge = (req.get("created_at", 0), pr_name(req.get("pr")))
        if all(wait == merge for wait in waits) and (stop := decisions.unready(req)) and not stop["stuck"]:
            return "nobody"
    if state == "merged" and actor == "human":
        asks = [r for r in decisions.for_run_card(run_card)
                if r.get("status") == "open" and (r.get("release") or {}).get("ask") not in (None, "merge")]
        if not asks:
            # Release asks once, on the newest run's card, and releasing it releases every held change: an older run
            # with no request of its own has nothing for the human, so cleanup is who acts (Home: Done).
            return "cleanup"
        if all((stop := decisions.unready(r)) and not stop["stuck"] for r in asks):
            return "nobody"  # every Release now waits for CI: nothing for the human to tap yet
    return actor
