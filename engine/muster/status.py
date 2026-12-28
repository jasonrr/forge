"""status: one read-only picture of every live run and of what waits on a person, for any surface (surface API v3).
Nothing here moves a card or answers a request; the one thing it writes is runs/<card>/checks.json, the reading of a
reviewed pull request's checks, when the sweep has left none or an old one."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, core, decisions, inbox, progress, runs, track

LASTING = ("failing", "orphan", "open-agent")  # kinds still shown for a run that ended for good
OWN_WAIT = 5  # seconds the git call of worktree_own may take: Home polls status, so a hung worktree must not stall it
OWN_WORKERS = 16  # worktree_own calls at once: git calls on many runs wait together, so a hung mount costs one OWN_WAIT in all


def records(omitted=None, all_runs=False):
    """(card, record, file) of every run: runs/<card>/run.json. An unreadable record is skipped: one bad file must not hide
    every other run."""
    try:
        directories = sorted(runs.runs_dir().iterdir())
    except FileNotFoundError:
        return
    except OSError as error:
        if omitted is not None:
            omitted.append(core.display(f"runs: {error}"))
        return
    for directory in directories:
        file = directory / "run.json"
        try:
            file.lstat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as error:
            if omitted is not None:
                omitted.append(core.display(f"{file.parent.name}: {error}"))
            continue
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError) as error:
            if omitted is not None:
                omitted.append(core.display(f"{file.parent.name}: {error}"))
            continue
        if not isinstance(rec, dict):
            if omitted is not None:
                omitted.append(core.display(f"{file.parent.name}: invalid run record"))
            continue
        if not isinstance(rec.get("repo"), str) or not rec["repo"].strip():
            if omitted is not None:
                omitted.append(core.display(f"{file.parent.name}: invalid run repository"))
            continue
        launch = rec.get("launch")
        if (not track.is_ours(rec) and (rec.get("role") or rec.get("pipeline"))
                and (not isinstance(launch, dict) or not isinstance(launch.get("branch"), str) or not launch["branch"].strip())):
            from . import states

            if not all_runs and states.standing(file.parent.name) != "gone" and omitted is not None:
                omitted.append(core.display(f"{file.parent.name}: invalid run launch"))
            if not all_runs:
                continue
        if all_runs or track.is_ours(rec) or isinstance(rec.get("launch"), dict):
            yield file.parent.name, rec, file


def unchecked(now):
    """Whole minutes since the last flush when that is five or more, else 0. A sandboxed run moves only when
    something runs `muster flush`. ponytail: a home that was never flushed has no file and says nothing."""
    try:
        gone = now - (runs.runs_dir() / "flush.lock").stat().st_mtime
    except OSError:
        return 0
    return int(gone // 60) if gone >= 300 else 0


def moved_at(rec):
    """The time of the run's last state move (run.json state.since), 0 with none: a hand merge touches no activity file (#500)."""
    state = rec.get("state")
    return int(state.get("since") or 0) if isinstance(state, dict) else 0


def off_branch(rec, presence):
    """Why a run takes no message, approval or Stop while its worktree is off its branch, or None."""
    return track.branch_refusal(rec) if presence == "available" else None


def chat_of(rec, now, presence, s, no_inbox=track.no_inbox):
    """The chat a Full access run has in a terminal, or None: the session's id and agent, what the multiplexer proved
    for it, its own state (working, blocked or idle: chat.state_of), and whether it takes a message now (reply_why:
    why it takes none)."""
    from . import chat  # lazy, as track.reply_to

    if s is None:
        return None
    inbox, why = track.by_inbox(s), no_inbox(s) or off_branch(rec, presence)
    return {"id": s["session"], "agent": s.get("agent"), "lines": inbox,
            "interrupt": inbox and why is None and not track.no_server(s),
            "state": chat.state_of(rec, now, presence, s["session"]),
            "reply": why is None and track.reply_to(rec, now, presence, session=s["session"]) is not None,
            **({"reply_why": why} if why else {})}


def phase_of(card, worktree, sessions):
    """The loop phase of the run: that of the agent that entered a skill last, or None when it is over or not known.
    A plan agent stays open beside the build agent it started, so the first agent does not say it. Once the last one
    has ended or runs another skill the phase is not known: an older agent's phase never comes back by that."""
    from . import relay

    def order(s):
        return s.get("first") or 0

    def entered(s):  # a session file from before phase_at: its phase counts from the session's start
        return s.get("phase_at") or (order(s) if s.get("phase") else 0)

    if not any(s.get("phase") for s in sessions):
        return None
    panes, found = {}, []  # found: (when a skill was last entered, the session, its phase)
    for s in sessions:
        if isinstance(s.get("address"), dict) and s.get("session"):
            panes.setdefault((s["address"].get("multiplexer"), s["address"].get("pane")), []).append(s)
    for (mux, pane), group in panes.items():
        live = [s for s in group if not s.get("ended") and not s.get("gone")]
        if mux == "relay":
            entry = relay.registry(pane) or {}
            if entry and (entry.get("id") != pane or entry.get("track_version") != 1 or relay.binding(entry) != worktree):
                continue  # it works on another track now
            if not entry or entry.get("state") == "gone" or not track.alive(entry.get("pid"), entry.get("started")):
                live = []
            proof = entry.get("hook_owner")
            owner = next((s for s in live if isinstance(proof, dict) and proof.get("started") and all(
                proof.get(key) == s.get(key) for key in ("session", "pid", "started"))), None)
        else:
            live = [s for s in live if track.alive(s.get("pid"), s.get("started"))]
            proven = [s for s in live if s.get("pid")]
            owner = min(proven, key=order, default=None)  # a later one in its pane is its child (chat.session_of)
            if not owner and len(live) == 1:
                owner = live[0]
            elif not owner:
                live = []  # Codex can report several sessions in the same pane without process identity.
        if owner:
            found.append((entered(owner), owner, owner.get("phase")))
        # an agent of this pane that is over
        found += [(entered(s), s, None) for s in group if s not in live and (not owner or order(s) <= order(owner))]
    _, last, phase = max(found, key=lambda one: one[0], default=(0, None, None))
    return phase if phase and (last["address"].get("multiplexer") == "relay" or track.session_owns_track(card, last)) else None


def ours(card, rec, file, now, presence=None):
    """A Full access run's entry: its state, actor and why come from track.answer, not from the Sandboxed table."""
    from . import chat, release  # lazy, as in entry

    presence = presence or track.worktree_presence(rec)
    launch = rec["launch"] if isinstance(rec.get("launch"), dict) else {}
    sessions, pr = track.sessions(card), track.pr_of(card)
    a, last = track.answer_with_session(rec, sessions, now, pr, presence)
    terminal = chat.session_of(card)
    phase = phase_of(card, rec.get("worktree") or launch.get("path"), sessions)
    change = track.change_of(rec, pr)
    rel = release.public(card) if change else None
    approving = track.approve_of(rec, now, presence)
    deliveries = inbox.deliveries(card)
    replying = track.reply_to(rec, now, presence)
    seen = {}

    def no_inbox(s):  # one ps per session for this row
        key = (s or {}).get("session")
        if key not in seen:
            seen[key] = track.no_inbox(s)
        return seen[key]

    why = no_inbox(replying)
    if replying is None and a["state"] in ("asking", "working", "wrapping", "quiet", "idle", "waiting"):
        why = off_branch(rec, presence)
    ask = None if why else track.reply_ask(replying)
    if a["state"] == "asking":
        asking = last
        if (not approving and asking.get("agent") == "codex"
                and (asking.get("ask") or {}).get("kind") == "approval" and not (asking.get("ask") or {}).get("held")):
            a = {**a, "text": "Answer in terminal: " + a["text"]}
        if asking.get("session") and (asking.get("ask") or {}).get("held"):
            session = track.session_name({"session_id": asking["session"]})
            native = next((r for r in decisions.for_run_card(card)
                           if r.get("hook_binding") and r.get("session") == session
                           and r["created_at"] >= asking.get("at", 0)), None)
            if native and native.get("answer") and (outcome := native.get("delivery")):
                reason = core.display(outcome.get("reason") or "") + track.pr_note(pr)
                actor = "engine" if outcome["phase"] in ("waiting", "sending") else "nobody"
                a = {**a, "text": reason, "why": reason, "actor": actor}
    if minutes := unchecked(now):
        warning = f" · nothing has run `muster flush` for {minutes} min, so muster is not checking this run"
        a["text"] += warning
        a["why"] += warning
    return {"card": card, "repo": rec["repo"], "clone": rec.get("clone") or launch.get("clone"), "branch": rec.get("branch") or launch.get("branch"),
            "base": rec.get("base") or launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"), "pane": None,
            "multiplexer": None, "agent": last.get("agent"), "locked_in": False, "role": None, "state": a["state"],
            "text": a["text"], "step": None, "tasks": {"done": pr.get("done"), "total": pr["total"]} if (pr.get("total") or 0) > 0 else None,
            "pr": (change or {}).get("pr") or pr.get("url"), "title": rec.get("title") or "",
            "updated_at": int(max(track.seen(last), file.stat().st_mtime, moved_at(rec), (rel or {}).get("live_at") or 0)),
            "activity": progress.history(card, now, full_access=True),
            "release": rel, "run_state": a["state"],
            "worktree_presence": presence, "problem": None, "actor": a["actor"], "why": a["why"], "kind": "full-access",
            "chat": chat_of(rec, now, presence, terminal, no_inbox), **({"phase": phase} if phase else {}),
            "approve": {"text": core.display(f"{approving['ask']['tool']}: {approving['ask']['command']}"), "id": approving["ask"]["sha"]} if approving else None,
            "reply": replying is not None and why is None, **({"reply_why": why} if why else {}), **({"ask": ask} if ask else {}), **({"deliveries": deliveries} if deliveries else {})}


def entry(card, rec, file, now, waits, requests, presence=None):
    from . import pipeline, release, stopping  # lazy: pipeline imports adhoc

    if track.is_ours(rec):
        return ours(card, rec, file, now, presence)
    launch, step, tasks, pr = rec["launch"], None, None, None
    if rec.get("pipeline"):
        state = pipeline.load(card)
        step, pr = state["step"], state.get("pr")
        tasks = {"done": sum(t["state"] == "done" for t in state["tasks"]), "total": len(state["tasks"])}
    times = progress.mtimes(card)
    if pr is None and "review" in times:
        pr = (progress.activity(card) / "review").read_text().strip() or None
    got = run_state = problem = actor = why = None
    try:
        from . import states  # lazy: states imports status

        got = states.check(card, now, requests, confirm=False)
        if got:
            run_state = got[0]
            if got[0] is not None:
                actor = progress.who_acts(got, waits.get(card, []), card)
                why = progress.why_line(got[0], actor, card, now, activity=got[5] if len(got) > 5 else None)
            # what the sweep told: a difference, or a stuck state whose actor is not a session
            shown = got and (got[2] == "differs" or got[2] == "stuck" and got[1] != "session")
            if shown and states.key(card, got[0], got[2]) in states.told(card):  # a session's agent is not asked here
                problem = states.said(got[0], got[2], got[3], got[4])
    except runs.ERRORS as error:
        runs.log(f"{card} status state: {error}")
    key, text, _ = progress.state(card, now, waits.get(card, []), False, got=got)
    updated = int(max(max(times.values(), default=file.stat().st_mtime), moved_at(rec)))
    # Only a sandboxed run that waits on muster, and not one that moved since the last flush.
    if (rec.get("pipeline") and key.split(":", 1)[0] in ("unread", "launching", "merging", "releasing", "working", "revising")
            and now - updated >= 300 and (minutes := unchecked(now))):
        text += f" · nothing has run `muster flush` for {minutes} min, so muster is not checking this run"
    if step in pipeline.PLAN_STEPS and (n := state.get("plan_rounds", 0)):  # 0: the first plan, no fix round yet
        allowed = state.get("plan_rounds_allowed", pipeline.MAX_ROUNDS)  # a Retry at the limit allows one more
        text += f" · plan fix round {min(n, allowed)} of {allowed}"  # min: an older muster counted a round that never ran
    if problem:
        text += f" · {problem}"
    stop = stopping.public(card)
    can_stop = not stop and sandboxed(rec) and stopping.eligible(card, rec, run_state)
    stop_fields = {"can_stop": True} if can_stop else {}
    if stop:
        req = stopping.load(card)
        phase = stop["phase"]
        actor = "human" if phase == "failed" else "engine" if phase in ("requested", "stopping") else None
        if phase == "failed":
            why = "Stopping failed" + (f" — {stop['error']}" if stop.get("error") else "")
        elif phase == "stopped":
            pr_note = {"OPEN": " · PR is draft", "CLOSED": " · PR is closed"}.get(req.get("pr_state"), "")
            why = f"Stopped — Sessions closed · Questions ended{pr_note} · Worktree retained"
        elif phase == "merged":
            why = "Merge already completed; sessions closed; worktree retained"
        else:
            why = "Stop requested — Waiting for the current operation to settle"
        text = why
        pr = req.get("merged_pr") or req.get("pr_url") or pr
        stop_fields = {"stop": stop, **({"stop_pr": req["pr_state"]} if req.get("pr_state") else {})}
    deliveries = inbox.deliveries(card)
    return {"card": card, "repo": rec["repo"], "clone": launch.get("clone"), "branch": launch.get("branch"),
            "base": launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"), "pane": rec.get("pane"),
            "multiplexer": launch.get("multiplexer") or "herdr", "agent": core.kind_of(launch),
            "locked_in": bool(rec.get("pipeline") or rec.get("role")),  # false only for the old builder
            "role": None if rec.get("pipeline") else rec.get("role"), "state": key.split(":", 1)[0], "text": text,
            "step": step, "tasks": tasks, "pr": pr, "title": rec.get("title") or "",
            "updated_at": updated, "activity": progress.history(card, now), "release": release.public(card), **stop_fields, "run_state": run_state, "problem": problem,
            "actor": actor, "why": why, "kind": "sandboxed", "chat": None, "approve": None, "reply": False,
            **({"deliveries": deliveries} if deliveries else {})}


def fill_checks(now):
    """Read from GitHub the checks of each reviewed pull request that has no reading or an old one (the sweep reads
    them each minute, so with the sweep running this asks nothing). At most CHECKS_MOST reads, CHECKS_WAIT s each."""
    asked = 0
    for req in decisions.open_requests():
        if asked >= decisions.CHECKS_MOST:
            break
        if req.get("kind") == "build" and req.get("status") in decisions.PENDING:
            try:
                asked += decisions.read_checks(req, now)[1]
            except runs.ERRORS as error:
                runs.log(f"{req.get('id')} status checks: {error}")
    return asked


def worktree_own(card, path):
    """True when the run's recorded worktree exists and its git dir's card mark names this card: the launch's owner
    mark (launcher.OWNER_FILE, the check launcher.take_worktree makes) or a Full access run's link (core.CARD_FILE,
    the check track.make makes). `git worktree remove` deletes the git dir, so a new worktree on a reused branch name,
    even at the same path, has neither mark for the old card (#504). Its one git call takes at most OWN_WAIT s."""
    from . import launcher  # lazy: launcher imports states, and states imports status

    if not path or not Path(path).is_dir():
        return False
    try:
        with core.limited(OWN_WAIT):
            git_dir, owner = launcher.owner_of(path)
    except (core.CommandError, OSError, ValueError):
        return False
    if isinstance(owner, dict) and owner.get("owner") == card:
        return True
    try:
        link = json.loads((git_dir / core.CARD_FILE).read_text())
    except (OSError, ValueError):
        return False
    return isinstance(link, dict) and link.get("card") == card


def commit_times(run):
    """Commit times (epoch seconds) of the run's branch in the 2 hours its `activity` covers, without the commits of its
    base that origin has (with no such ref on origin, all of the branch's). A failed git gives none; at most OWN_WAIT s.
    It reads the clone, which holds the branch too: a Sandboxed run's own .git file is not trusted (publish.git_of), and
    no signature is checked, as that starts the program the git config names."""
    if not run["clone"]:
        return []
    since = run["activity"]["end"] - progress.STEP * progress.BUCKETS
    try:
        with core.limited(OWN_WAIT):
            out = core.run(["git", "-C", run["clone"], "log", "--no-show-signature", "--ignore-missing", f"--since=@{since}", "--format=%ct",
                            f"refs/heads/{run['branch']}", f"^refs/remotes/origin/{run['base']}"])
    except (core.CommandError, OSError, ValueError):
        return []
    return [int(line) for line in out.split() if line.isdigit()]


def on_disk(run):
    """(worktree_own, commit times) of one row: all the git a row needs, for the pool in snapshot."""
    own = run["worktree_presence"] == "available" if track.is_ours(run) else worktree_own(run["card"], run["worktree"])
    return own, commit_times(run) if own else []


def sandboxed(rec):
    return bool(rec.get("role") or rec.get("pipeline")) and not track.is_ours(rec)


def over(card, rec):
    """Whether the run ended for good: a Sandboxed run is gone; any other run (Full access, or a record of the old
    builder) has a finished retirement (run.json "retired" "archived": track.end, track.carry, cleanup)."""
    from . import states  # lazy: states imports status

    if sandboxed(rec):
        return states.standing(card) == "gone"
    return bool((rec.get("retired") or {}).get("archived"))


def retained_drafts(card, rec):
    """Copies of unpublished launch documents removed from the clone and still kept in the run."""
    state = rec.get("pipeline_state") or {}
    if not isinstance(state, dict) or state.get("plan_committed", bool(state.get("plan_link"))) or not isinstance(rec.get("clone"), str) or not rec["clone"]:
        return ""
    directory = runs.run_dir(card)
    paths = [f"{rec[key]} at {directory / f'{key}.md'}" for key in ("plan", "design")
             if isinstance(rec.get(key), str) and rec[key] and not (Path(rec["clone"]) / rec[key]).exists() and (directory / f"{key}.md").is_file()]
    mockups = directory / "mockups"
    if mockups.is_dir() and any(mockups.iterdir()):
        paths.append(f"mockups at {mockups}")
    return "Retained launch documents: " + ", ".join(paths) if paths else ""


def run_problems():
    """Every run problem a person should see, as {card, kind, text, at}. A run that ended for good (over) gives only
    the kinds that may still be going on (LASTING)."""

    def row(card, p):
        return {"card": card, **{k: p.get(k) for k in ("kind", "text", "at")}}

    problems = []
    for card, rec, _ in records(all_runs=True):
        try:
            gone = over(card, rec)
        except runs.ERRORS as error:
            runs.log(f"{card} status problems: {error}")
            continue
        try:
            if gone and (text := retained_drafts(card, rec)):
                problems.append({"card": card, "kind": "drafts", "text": text, "at": 0})
            problems += [row(card, p) for p in rec.get("problems") or [] if not gone or p.get("kind") in LASTING]
        except runs.ERRORS as error:
            runs.log(f"{card} status problems: {error}")
    for file in sorted(runs.runs_dir().glob("*/problems.json")):  # a card with no run.json (its folder with one is read above)
        try:
            got = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(got, dict) and not (file.parent / "run.json").is_file():
            problems += [row(file.parent.name, p) for p in got.get("problems") or []]
    return problems


def is_clone(path):
    try:
        return (path / ".git").exists()  # a folder, or a file in a linked worktree; a plain folder inside another checkout is not a clone
    except OSError:  # no permission, a broken mount: not listed, and the status still prints
        return False


def clones():
    """Each configured repository whose clone folder exists and is a git checkout, for a surface that lists repositories."""
    return [{"repo": slug, "path": str(clone)} for slug, (clone, _, _) in config.repos().items() if is_clone(clone)]


def snapshot(now=None):
    from . import release, states  # lazy: states imports status

    now = time.time() if now is None else now
    omitted = []
    active = []
    for card, rec, file in records(omitted):
        try:
            if not over(card, rec):
                active.append((card, rec, file))
        except runs.ERRORS as error:
            omitted.append(core.display(f"{card}: {error}"))
    full = [(card, rec) for card, rec, _ in active if track.is_ours(rec)]
    presences = {}
    if full:
        with ThreadPoolExecutor(max_workers=min(len(full), OWN_WORKERS)) as pool:
            futures = {card: pool.submit(track.worktree_presence, rec) for card, rec in full}
            for card, future in futures.items():
                try:
                    presences[card] = future.result()
                except runs.ERRORS as error:
                    omitted.append(core.display(f"{card}: {error}"))
        active = [(card, rec, file) for card, rec, file in active if not track.is_ours(rec) or card in presences]
    track.fill(now, decisions.CHECKS_MOST - fill_checks(now), presences)
    waits = progress.needs(decisions.open_requests())
    requests = states.grouped()

    found = []
    for card, rec, file in active:
        try:
            rows = [{k: v for k, v in p.items() if k != "what"} for p in rec.get("problems") or []]
            found.append({**entry(card, rec, file, now, waits, requests, presences.get(card)), "problems": rows})
        except runs.ERRORS as error:
            runs.log(f"{card} status: {error}")
            omitted.append(core.display(f"{card}: {error}"))
    if found:  # a dead mount holding many worktrees should not block each read in turn
        with ThreadPoolExecutor(max_workers=min(len(found), OWN_WORKERS)) as pool:
            for run, (own, commits) in zip(found, pool.map(on_disk, found)):
                run["activity"]["commits"] = progress.buckets(commits, run["activity"]["end"])
                run["worktree_own"] = own  # the last key, after problems
    return {"api": core.API, "backend": "files", "runs": found, "complete": not omitted, "omitted": omitted,
            "releases": release.archived({card for card, _, _ in active}),
            "requests": inbox.requests(presences), "reviews": inbox.reviews(), "blocked": inbox.blocked(), "problems": run_problems(), "repos": clones()}


def main(args):
    core.prepare_env()
    print(json.dumps(snapshot()))
    return 0
