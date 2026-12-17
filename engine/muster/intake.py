"""intake: the issue route. An open issue labeled with the approving label BY THE APPROVER gets one id, which the engine
draws (runs.new_id) and the intake records of that label event keep (event_record). So does a bot's own issue that an
auto_approvers entry approves (automatic()).

Cron runs `muster tick` every minute. GitHub is read through the operator's own `gh` login. A bug starts a Sandboxed run
with that id, anything else gets a "design needed" record, and an agent kind that cannot be shut in gets a "start needed"
record. No pane is started here. Nothing is retried until the approver labels again.
"""

import contextlib
import fcntl
import json
import os
import re
import sys
import traceback
import urllib.parse

from . import config, core, launcher, states


def approval(events):
    """The newest approving label event, if the approver applied it; otherwise None.

    Newest wins: a label removed and re-applied by anyone else after the
    approver's label refuses the issue, and a label the approver never applied
    never passes. Login (any case) and id must both match.
    """
    s = config.settings
    labeled = [event for event in events
               if event.get("event") == "labeled" and ((event.get("label") or {}).get("name") or "").lower() == s["label"].lower()]
    if not labeled:
        return None
    newest = labeled[-1]
    actor = newest.get("actor") or {}
    if actor.get("id") != int(s["approver_id"]) or str(actor.get("login", "")).lower() != s["approver_login"].lower():
        return None
    return newest


def same_account(user, entry):
    return (user or {}).get("id") == entry["id"] and str((user or {}).get("login", "")).lower() == entry["login"].lower()


def automatic(repo, issue, events):
    """(the newest approving label event, who) if an auto_approvers entry approves the issue; otherwise None.

    First entry wins; all must hold: the repo is the entry's, the entry's account opened the issue, the
    issue still carries the entry's label, and that account made the newest event of both labels.
    """
    for entry in config.settings["auto_approvers"]:
        who = {"login": entry["login"], "id": entry["id"], "label": entry.get("label", config.AUTO_LABEL)}
        names = {config.settings["label"].lower(), who["label"].lower()}
        if (repo.lower() not in {str(r).lower() for r in entry["repos"]}
                or not same_account(issue.get("user"), who)
                or not any((label.get("name") or "").lower() == who["label"].lower() for label in issue.get("labels", []))):
            continue
        newest = {}
        for event in events:
            name = ((event.get("label") or {}).get("name") or "").lower()
            if event.get("event") == "labeled" and name in names:
                newest[name] = event
        if len(newest) == len(names) and all(same_account(e.get("actor"), who) for e in newest.values()):
            return newest[config.settings["label"].lower()], who
    return None


def approve(repo, issue, events):
    """(approving event, who) — who is None for the human approver; (None, None) when nothing approves."""
    event = approval(events)
    if event is not None:
        return event, None
    return automatic(repo, issue, events) or (None, None)


def is_bug(issue):
    return any(label.get("name") == config.settings["bug_label"] for label in issue.get("labels", []))


def timeline(repo, number):
    out = core.run(["gh", "api", "--paginate", "--jq", ".[]",
               f"repos/{repo}/issues/{number}/timeline?per_page=100"])
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def issue_data(repo, number):
    """(issue, comments) as GitHub has them now, read with muster's own gh login: the issue and its first 100
    comments, oldest first. LaunchError for a pull request or an issue that is not open. What this returns goes only
    into a role's brief, quoted (pipeline.quoted_issue): never into brief()."""
    issue = json.loads(core.run(["gh", "api", f"repos/{repo}/issues/{number}"]))
    if "pull_request" in issue or issue.get("state") != "open":
        raise core.LaunchError(f"{repo}#{number} is not an open issue")
    return issue, json.loads(core.run(["gh", "api", f"repos/{repo}/issues/{number}/comments?per_page=100"]))


NEEDED = "needed.json"  # <intake dir>/<card>/needed.json: a labelled issue that waits for a design (need_design)
STARTED = "started.json"  # <intake dir>/<card>/started.json: the label event a bug run was started under (start_bug_run)


def issue_card(repo, number):
    """The card of this issue's open "design needed" or "start needed" record, or None. A record is open until its run
    ended or is gone; a record that no run took is open while its file exists. Of the open ones, a record with no run yet
    comes first, else one whose run refuses the launch."""
    started = None
    for file in sorted([*core.intake_dir().glob(f"*/{NEEDED}"), *core.intake_dir().glob(f"*/{START_NEEDED}")]):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if str(rec.get("repo", "")).lower() != repo.lower() or rec.get("issue") != number:
            continue
        card = rec.get("card")
        if states.standing(card) in ("ended", "gone"):  # a run took this record and is over
            continue
        if not (config.data_dir() / "runs" / card / "run.json").exists():
            return card
        started = started or card
    return started


START_NEEDED = "start-needed.json"  # <intake dir>/<card>/start-needed.json: a labelled issue no Sandboxed run can take (need_start)
FAILED = "start-failed.json"  # <intake dir>/<card>/start-failed.json: a start that failed before a run was registered (start_failed)


def start_failure(card):
    """The card's "start failed" record, or None."""
    try:
        return json.loads((core.intake_dir() / card / FAILED).read_text())
    except (OSError, ValueError):
        return None


def unwalled_reason():
    """Why a labelled issue cannot start a Sandboxed run with the configured agent kind, or None when it can."""
    from . import roles

    kind = config.settings["agent_kind"]
    if kind not in roles.ROLE_KINDS:
        return f"{kind} cannot be shut in: only {', '.join(roles.ROLE_KINDS)} can"
    refusal = roles.multiplexer_refusal(kind)
    return " ".join(str(refusal).split()) if refusal else None


def start_needed(card):
    """The card's "start needed" record, or None."""
    try:
        return json.loads((core.intake_dir() / card / START_NEEDED).read_text())
    except (OSError, ValueError):
        return None


def need_start(repo, issue, card, event, reason):
    """A labelled issue whose agent kind cannot be shut in starts nothing, and the engine opens no Full access agent. Record
    it: inbox.reviews lists the record as a row of kind start-needed, and Home shows it with the button "Start it with Full
    access". Safe to repeat: the same record is saved and said once."""
    number, path = issue["number"], core.intake_dir() / card / START_NEEDED
    record = {"card": card, "repo": repo, "issue": number, "title": issue["title"], "event": event["id"], "reason": reason}
    if start_needed(card) != record:
        path.parent.mkdir(parents=True, exist_ok=True)
        core.save_json(path, record)
        print(f"{repo}#{number} task {card}: start needed: {reason}")
    return True


def needed(card):
    """The card's "design needed" record, or None."""
    try:
        return json.loads((core.intake_dir() / card / NEEDED).read_text())
    except (OSError, ValueError):
        return None


def issue_run(repo, number):
    """The card of a live run (active or blocked) that already names this issue (launch --issue), or None."""
    from . import runs

    for file in sorted(runs.runs_dir().glob("*/run.json")):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if (str(rec.get("repo", "")).lower() == repo.lower() and rec.get("issue") == number
                and states.standing(file.parent.name) in ("active", "blocked")):  # done: a relabel starts anew
            return file.parent.name
    return None


def started_run(repo, number, event_id):
    """The card of a registered run that this approval event was already started for, or None: a bug run
    (started.json), or a run that took the event's "design needed" or "start needed" record (launch --issue). Whatever
    became of that run since (done, retired, archived), the same event never starts another: a relabel does."""
    for file in sorted(f for name in (STARTED, NEEDED, START_NEEDED) for f in core.intake_dir().glob(f"*/{name}")):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        card = file.parent.name
        if ((str(rec.get("repo", "")).lower(), rec.get("issue"), rec.get("event")) == (repo.lower(), number, event_id)
                and (config.data_dir() / "runs" / card / "run.json").is_file()):  # else a killed tick: try again
            return card
    return None


EVENT_RECORDS = (FAILED, "launch.json", NEEDED, START_NEEDED, STARTED, "held.json")  # each names repo, issue and event


def event_record(repo, number, event_id):
    """The id of an intake record that names this approval event, or None. intake() takes that id again, so one label
    event has one id: before the engine made the ids, a key {repo}#{number}@{event} did this."""
    for file in (f for name in EVENT_RECORDS for f in sorted(core.intake_dir().glob(f"*/{name}"))):  # a failed start first
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and (str(rec.get("repo", "")).lower(), rec.get("issue"), rec.get("event")) == (
                repo.lower(), number, event_id):
            return file.parent.name
    return None


def waiting(card):
    """True when the card's "design needed" record is settled: need_design saves "cued" with the record. A record a
    killed tick left half done is not: need_design runs again (it is idempotent)."""
    return bool((needed(card) or {}).get("cued"))


def records():
    """card -> {repo, issue, event, resolution, retired} from every launch and hold record."""
    found = {}
    for name in ("launch.json", "held.json"):
        for file in core.intake_dir().glob(f"*/{name}"):
            try:
                rec = json.loads(file.read_text())
            except (OSError, ValueError):
                continue
            if isinstance(rec, dict):
                merged = found.setdefault(file.parent.name, {})
                merged.update({k: rec[k] for k in ("repo", "issue", "event", "resolution", "retired") if rec.get(k)})
    return found


def resolved(repo, number, event_id):
    """True when this approval event was already ended in an old record: a hold closed (held.json), or a run retired by
    cleanup (launch.json). intake() then starts nothing for it: only a new label event does."""
    return any((rec.get("repo"), rec.get("issue"), rec.get("event")) == (repo, number, event_id)
               and ((rec.get("resolution") or {}).get("state") == "closed" or rec.get("retired"))
               for rec in records().values())


def close_needed(file):
    """Remove a "design needed", "start needed" or "start failed" record: its row ends."""
    file.unlink()


def start_issue(repo, issue, card, event, auto=None):
    """Start what a newly approved issue gets: True from the route that took it, None after a failed start."""
    reason = unwalled_reason()
    if reason:
        started = need_start(repo, issue, card, event, reason)
    else:
        (core.intake_dir() / card / START_NEEDED).unlink(missing_ok=True)  # the agent kind changed since: a run takes it now
        started = (start_bug_run(repo, issue, card, event) if auto or is_bug(issue)
                   else need_design(repo, issue, card, event))
    if started:
        replace_needed(repo, issue["number"], card)
    return started


def replace_needed(repo, number, card):
    """A label removed and applied again within one tick: an older "design needed" record of this issue that no run
    took is replaced by what this card started, a bug run or a newer record (the closing rule in intake() only sees
    issues that left the list)."""
    from . import runs

    for name, what in ((NEEDED, "design-needed record"), (START_NEEDED, "start-needed record"),
                      (FAILED, "start-failed record")):
        for file in sorted(core.intake_dir().glob(f"*/{name}")):
            try:
                rec = json.loads(file.read_text())
                if (rec.get("card") == card or str(rec.get("repo", "")).lower() != repo.lower()
                        or rec.get("issue") != number or (config.data_dir() / "runs" / rec["card"] / "run.json").is_file()):
                    continue
                close_needed(file)
                print(f"{repo}#{number}: {what} {rec['card']} closed, replaced by {card}")
            except runs.ERRORS as error:
                print(f"{repo}#{number}: {file}: {' '.join(str(error).split())}")


def start_failed(repo, number, card, what, error, title="", event=None):
    """Name the failure and record it once, with the retry. The record "start failed" is the whole report: it is a row of
    blocked (inbox.blocked) and keeps the next tick from starting the same event again. A run that is registered tells its own failure
    (launch_run blocks it). Not called `failed`: intake() has a local of that name."""
    said = " ".join(str(error).split())
    registered = (config.data_dir() / "runs" / card / "run.json").is_file()
    retry = (f"muster recover {card}" if registered
             else f"remove the {config.settings['label']} label, wait one tick, and apply it again")
    print(f"{repo}#{number}: {what} failed: {said}. To retry: {retry}")
    if registered or start_failure(card):
        return None
    with contextlib.suppress(OSError):
        (core.intake_dir() / card).mkdir(parents=True, exist_ok=True)
        core.save_json(core.intake_dir() / card / FAILED, {"card": card, "repo": repo, "issue": number, "title": title,
                                                          "event": event, "what": what,
                                                          "reason": f"{said}. To retry: {retry}"})
    return None


def start_bug_run(repo, issue, card, event=None):
    """A labelled bug: a --bug run on the issue's own id, with the issue as quoted data (adhoc.launch_run). The
    approval event is recorded first, so a run it started is never started again under it (started_run)."""
    from . import adhoc, pipeline, runs

    number = issue["number"]
    try:
        # A relabel after a run that is done (issue_run let it through) still finds the issue's own branch held by
        # that run until it is gone: the new run gets a branch of its own.
        if event is not None:
            core.save_json(core.intake_dir() / card / STARTED, {"card": card, "repo": repo, "issue": number,
                                                              "event": event["id"]})
        own = f"{config.settings['branch_prefix']}{number}"
        clone = config.repos()[repo][0]
        exists = core.run(["git", "-C", str(clone), "branch", "--list", own]).strip()
        branch = (f"fix/issue-{number}-{re.sub(r'[^a-z0-9._-]', '', card.lower().removeprefix('t_'))}"
                  if adhoc.branch_holder(repo, own) or exists else None)
        run = adhoc.launch_run(config.repos()[repo][0], branch, issue["title"], None, bug=pipeline.BUG_FROM_ISSUE,
                               issue=number, card=card)
    except runs.ERRORS as error:
        return start_failed(repo, number, card, "run start", error, issue["title"], event["id"] if event else None)
    print(f"{repo}#{number} task {card} started as a bug run (first prompt: {run.get('state')})")
    return True


def need_design(repo, issue, card, event):
    """A labelled issue that is not a bug needs a design, and a design is a conversation. Record it: inbox.reviews lists
    the record as a row of kind design-needed. "cued" says the record is whole (waiting). Safe to repeat."""
    from . import runs

    number, directory = issue["number"], core.intake_dir() / card
    try:
        with launcher.launch_lock(directory):
            core.save_json(directory / NEEDED, {"card": card, "repo": repo, "issue": number, "title": issue["title"],
                                                "event": event["id"], "cued": True})
    except runs.ERRORS as error:
        return start_failed(repo, number, card, "design-needed record", error, issue["title"], event["id"])
    print(f"{repo}#{number} task {card}: design needed")
    return True


def start():
    """What tick and recover do first: the env, the config, and the lock file's directory."""
    core.prepare_env()
    config.require()
    core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True)


def recover(args):
    """Resume the run of one card (adhoc.recover). 1 for a card with no run record."""
    start()
    if getattr(args, "background", False):
        return background_recover(args)
    with open(core.lock_path("tick"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # never beside a cron tick: both may touch the issue branch
        if (config.data_dir() / "runs" / args.card / "run.json").is_file():  # an intake record's id may have an outbox there
            from . import adhoc
            return adhoc.recover(args.card, args.resend, args.adopt, state=getattr(args, "state", None))
        if getattr(args, "state", None):
            print(f"muster recover: {args.card}: --state needs a run with a stored state", file=sys.stderr)
            return 1
        print(f"muster recover: {args.card}: no run record (runs/{args.card}/run.json); an issue run from before is not "
              f"resumed: put the label on the issue again", file=sys.stderr)
        return 1


def background_recover(args):
    """Return after forking; the child keeps both locks, so another tap never queues a recovery."""
    from . import adhoc, runs

    if args.resend or args.adopt or getattr(args, "state", None) is not None:
        print("muster recover: --background cannot be combined with --resend, --adopt or --state", file=sys.stderr)
        return 1
    try:
        runs.load(args.card)  # A missing run must not create a directory just to lock it.
        with launcher.launch_lock(runs.run_dir(args.card)), open(core.lock_path("tick"), "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("muster recover: intake is busy; try again when it finishes", file=sys.stderr)
                return 1
            run = runs.load(args.card)
            if states.name_of(args.card) != "launch-failed" or not (run.get("role") or run.get("pipeline")):
                print("muster recover: --background needs a launch-failed run", file=sys.stderr)
                return 1
            path = core.log_path("recover")
            with open(path, "a") as log:
                sys.stdout.flush()
                sys.stderr.flush()
                pid = os.fork()
                if pid:
                    print(f"Recovery {pid} started; Home shows its outcome. Log: {path}")
                    return 0
                code = 1
                try:
                    os.setsid()
                    with open(os.devnull) as empty:
                        os.dup2(empty.fileno(), 0)
                    os.dup2(log.fileno(), 1)
                    os.dup2(log.fileno(), 2)
                    sys.stdin = open(0, closefd=False)
                    sys.stdout = open(1, "w", closefd=False)
                    sys.stderr = open(2, "w", closefd=False)
                    # The inherited tick lock must not be acquired again through intake.recover.
                    code = adhoc.recover(args.card)
                except Exception as error:  # noqa: BLE001 — detached failures must reach the run and the log
                    traceback.print_exc(file=log)
                    launcher.report_failure(args.card, "recovery", error)
                finally:
                    try:
                        sys.stdout.flush()
                        sys.stderr.flush()
                        log.flush()
                    finally:
                        os._exit(code)
    except (OSError, ValueError, launcher.LaunchFailure) as error:
        print(f"muster recover: {error}", file=sys.stderr)
        return 1


def intake(repo, dry=False):
    """One id per newly approved open issue in one repository. True if anything failed."""
    from . import runs

    clone = config.repos()[repo][0]
    if not (clone / ".git").exists():
        print(f"{repo}: skipped, clone {clone} has no .git")
        return False
    failed = False
    label = config.settings["label"]
    # REST, not `gh issue list`: that one is GraphQL, whose quota is far smaller.
    # The REST issues endpoint also returns pull requests; those carry `pull_request`.
    out = core.run(["gh", "api", "--paginate", "--jq", ".[]",
               f"repos/{repo}/issues?labels={urllib.parse.quote(label)}&state=open&per_page=100"])
    issues = [i for i in (json.loads(line) for line in out.splitlines() if line.strip())
              if "pull_request" not in i]
    # A "design needed" or "start needed" record whose issue left the open labelled list, and that no run took, is closed.
    listed = {i["number"] for i in issues}
    for name, what in ((NEEDED, "design-needed record"), (START_NEEDED, "start-needed record"),
                      (FAILED, "start-failed record")):
        for file in [] if dry else sorted(core.intake_dir().glob(f"*/{name}")):
            try:
                rec = json.loads(file.read_text())
                if (str(rec.get("repo", "")).lower() != repo.lower() or rec.get("issue") in listed
                        or (config.data_dir() / "runs" / rec["card"] / "run.json").is_file()):
                    continue
                close_needed(file)
                print(f"{repo}#{rec['issue']}: {what} closed, the issue left the list")
            except (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, AttributeError, TypeError) as error:
                print(f"{repo}: {file}: {error}")
                failed = True
    # Oldest first: an issue is judged against the runs launched before it.
    for issue in sorted(issues, key=lambda item: (item.get("created_at") or "", item["number"])):
        number = issue["number"]
        try:
            event, auto = approve(repo, issue, timeline(repo, number))
            if event is None:
                print(f"{repo}#{number} skipped: newest {label} label is not {config.settings['approver_login']}'s "
                      f"and no auto_approvers entry approves it")
                continue
            if resolved(repo, number, event["id"]):
                print(f"{repo}#{number} skipped: approval event {event['id']} already resolved; a new label event "
                      f"is needed")
                continue
            if (took := started_run(repo, number, event["id"])):
                print(f"{repo}#{number} skipped: approval event {event['id']} already started run {took}; a new "
                      f"label event is needed")
                continue
            if (busy := issue_run(repo, number)):
                print(f"{repo}#{number} skipped: run {busy} already works on it")
                continue
            if dry:
                reason = unwalled_reason()
                what = (f"ask you to start it with Full access ({reason})" if reason
                        else "start a bug run" if auto or is_bug(issue) else "ask for a design")
                print(f"{repo}#{number} would {what}{' (automatic)' if auto else ''}: {repo}#{number}@{event['id']}")
                continue
            # A tick killed after this id and before the first record leaves nothing that names it: the next tick
            # draws a new id and starts the event as if for the first time.
            card = event_record(repo, number, event["id"]) or runs.new_id()
            if (start_failure(card) or (core.intake_dir() / card / "launch.json").is_file() or waiting(card)
                    or (config.data_dir() / "runs" / card / "run.json").is_file()):
                print(f"{repo}#{number} task {card} record exists")
                continue
            launched = start_issue(repo, issue, card, event, auto)
            if launched is None:
                failed = True
        except (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, AttributeError, TypeError) as error:
            # One bad issue is named and the rest of the repository still runs.
            print(f"{repo}#{number}: {error}")
            failed = True
    return failed


def tick(args):
    start()
    with open(core.lock_path("tick"), "w") as lock:
        # One tick at a time: a tick draws the id of a label event before its first record, and a launch can outlast a
        # minute.
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if args.dry_run:
                print("tick is busy; settings were not checked", file=sys.stderr)
                return 2
            return 0
        failed = False
        for repo in config.repos():
            try:
                failed = intake(repo, dry=args.dry_run) or failed
            except (core.CommandError, OSError, ValueError, KeyError) as error:
                print(f"{repo}: {error}")
                failed = True
    return 1 if failed else 0
