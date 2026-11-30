"""intake: the issue route. An open issue labeled with the approving label BY THE APPROVER gets one ledger card and one herdr pane.
So does a bot's own issue that an auto_approvers entry approves (automatic()).

Cron runs `hermes muster tick` every minute. GitHub is read through the operator's own `gh` login.
The card lives on the configured kanban board with NO assignee, so no dispatcher ever runs it: it
is the ledger and the event carrier. It is keyed by the label event, so one approval makes one card
and one pane. A card made this tick is subscribed notify+wake to the configured chat: on every
blocked or completed event the gateway pings the human and queues a fresh agent turn. Then a herdr
worktree of the repository's local clone gets a new tab in which an interactive coding agent runs.
The pane's own agent settings carry the hooks that move the card. The card is subscribed first, so
a later launch step that fails blocks it and pings the human; a failed subscribe or block is only in
the cron log. Nothing is retried until the approver labels again.
"""

import contextlib
import fcntl
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

from . import config, core, launcher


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


def approved_by(repo, number, auto=None):
    """Who approved, for the brief and the card. An automatic approval never says the approver labeled it."""
    s = config.settings
    if auto:
        return (f"Issue {repo}#{number} was approved automatically. {auto['login']} (id {auto['id']}) opened it "
                f"with labels `{s['label']}` and `{auto['label']}`, under {s['approver_login']}'s standing rule. "
                f"{s['approver_login']} did not label it.")
    return f"{s['approver_login']} approved issue {repo}#{number} for work by labeling it `{s['label']}`."


def brief(repo, number, bug, base="main", auto=None, kind="claude"):
    """What the pane agent reads first. Fixed text and numbers only: issue text never enters it."""
    s = config.settings
    bot = (f" `gh` and `git push` act as the login configured in `{core.gh_config_dir()}`." if s["gh_config_dir"] else "")
    return config.prompt("issue-dispatch", repo=repo, number=number, approved_by=approved_by(repo, number, auto),
                         bot=bot, branch=f"{s['branch_prefix']}{number}", base=base, kind="bug" if bug else "feature",
                         muster=config.muster_cli(), workflow=config.workflow_text(),
                         ask=core.ask_text(kind, f"{config.muster_cli()} hook"),
                         setup=config.prompt("dependency-setup"),
                         production=config.production_note(repo)) + "\n"


def card_argv(repo, issue, event, auto=None):
    number = issue["number"]
    return [
        "hermes", "kanban", "--board", config.settings["board"], "create",
        "--body", f"{repo}#{number}: https://github.com/{repo}/issues/{number}\n"
                  + (f"{approved_by(repo, number, auto)} Label event {event['id']}.\n" if auto else "")
                  + core.PROVENANCE,
        "--idempotency-key", f"{repo}#{number}@{event['id']}",
        "--created-by", core.CREATED_BY,
        "--json",
        # "--" so a title such as "-hotfix" is never read as a flag by argparse.
        "--", issue["title"],
    ]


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
HANDED = "handed.json"  # <intake dir>/<card>/handed.json: the label event a bug run was handed off under (hand_off_bug)


def issue_card(repo, number):
    """The card of this issue's open "design needed" record, or None. A done or archived card's record is not open;
    of the open ones, a card with no run yet comes first, else one whose run refuses the launch."""
    started = None
    for file in sorted(core.intake_dir().glob(f"*/{NEEDED}")):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if str(rec.get("repo", "")).lower() != repo.lower() or rec.get("issue") != number:
            continue
        card = rec.get("card")
        if launcher.card_status(card) in ("done", "archived"):
            continue
        if not (config.data_dir() / "runs" / card / "run.json").exists():
            return card
        started = started or card
    return started


def project_status(repo, number):
    """Set the issue's Status in the configured GitHub Project; one line saying what happened, or None when unset.
    Ids are resolved every launch, never hard-coded."""
    s = config.settings
    if not (s["project_owner"] and s["project_number"]):
        return None
    where = [str(s["project_number"]), "--owner", s["project_owner"]]
    project = json.loads(core.run(["gh", "project", "view", *where, "--format", "json"]))
    fields = json.loads(core.run(["gh", "project", "field-list", *where, "-L", "100", "--format", "json"]))["fields"]
    field = next((f for f in fields if f.get("name") == s["project_status_field"]), None)
    option = next((o for o in (field or {}).get("options") or [] if o.get("name") == s["project_status_value"]), None)
    if option is None:
        return "field/option not found"
    # ponytail: the first 300 items only, as rc_intake did; page with --limit if a Project outgrows it.
    items = json.loads(core.run(["gh", "project", "item-list", *where, "-L", "300", "--format", "json"]))["items"]
    url = f"https://github.com/{repo}/issues/{number}".lower()  # a draft item has no url
    item = next((i for i in items if str((i.get("content") or {}).get("url", "")).lower() == url), None)
    if item is None:
        return f"not in {'the first 300 items of ' if len(items) >= 300 else ''}Project #{s['project_number']}"
    core.run(["gh", "project", "item-edit", "--project-id", project["id"], "--id", item["id"],
         "--field-id", field["id"], "--single-select-option-id", option["id"]])
    return s["project_status_value"]


def project_moved(repo, number, card):
    """project_status for a run that is already started: what happened is one card comment and one log line."""
    try:
        moved = project_status(repo, number)
    except (core.CommandError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        moved = f"failed: {' '.join(str(error).split())}"
    if moved:
        print(f"{repo}#{number} project: {moved}", file=sys.stderr)  # stdout is `muster launch`'s JSON
        with contextlib.suppress(core.CommandError, OSError):
            core.kanban("comment", card, f"project: {moved}")


def intake_known(repo, number):
    """A checkout of the same issue from before launch records: its links file names it."""
    def known(git_dir):
        path = Path(git_dir) / core.CARD_FILE
        link = json.loads(path.read_text()) if path.is_file() else {}
        if link.get("repo") == repo and link.get("issue") == number:
            return f"muster card {link.get('card')}"
        return None
    return known


def links(record, rec):
    return {"card": record["card"], "repo": record["repo"], "issue": record["issue"], "title": record["title"],
            "pane": rec["pane"], "workspace": rec["workspace"], "worktree": rec["path"], "base": rec["base"], "branch": rec["branch"],
            "host": rec.get("host") or "herdr", "agent_kind": core.kind_of(rec), "launch_dir": str(core.intake_dir() / record["card"])}


def relaunch(record, directory, at):
    """Every step after the card is subscribed and checked, safe to repeat. Returns (prompt state, pane)."""
    repo, number, card = record["repo"], record["issue"], record["card"]

    def save(rec):
        record["launch"] = rec
        with contextlib.suppress(OSError, ValueError):  # the flush's host check (runs.host_block) owns this key
            record.update((k, v) for k, v in json.loads((directory / "launch.json").read_text()).items()
                          if k == "host_blocked")
        core.save_json(directory / "launch.json", record)

    at["step"] = "pull requests"
    prs = launcher.pull_requests(repo, record["launch"]["branch"])
    if prs:
        raise launcher.LaunchFailure("refused", f"{prs[0]} is already open or merged from {record['launch']['branch']}; "
                                       f"nothing to relaunch")

    def prepare(rec, git_dir):
        text = brief(repo, number, record["bug"], rec["base"], record.get("auto"), core.kind_of(rec))  # no "auto" before #2
        (git_dir / core.BRIEF_FILE).write_text(text)  # the audit copy of what the agent was told
        core.adapter(core.kind_of(rec)).write(core.hook_cmd(), rec["settings"])
        (git_dir / core.CARD_FILE).write_text(json.dumps(links(record, rec)))
        return text

    at["step"] = "launch"
    state = launcher.ensure(record["launch"], save, directory, prepare, intake_known(repo, number),
                            hook=core.hook_cmd())
    at["step"] = "links"
    core.kanban("comment", card, f"{core.LINKS_PREFIX} " + json.dumps(links(record, record["launch"])))
    # Never fails the launch: what happened is one card comment and one log line.
    try:
        moved = project_status(repo, number)
    except (core.CommandError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        moved = f"failed: {' '.join(str(error).split())}"
    if moved:
        print(f"{repo}#{number} project: {moved}")
        with contextlib.suppress(core.CommandError, OSError):
            core.kanban("comment", card, f"project: {moved}")
    return state, record["launch"]["pane"]


def step_of(at, record):
    return (record["launch"].get("phase") or "launch") if at["step"] == "launch" and record else at["step"]


def launch(repo, issue, card, event=None, auto=None):
    """Open the pane for a card made this tick. Returns (prompt state, pane), or None after blocking the card."""
    number = issue["number"]
    clone, short, configured = config.repos()[repo]
    directory = core.intake_dir() / card
    at, record = {"step": "record"}, None
    try:
        with launcher.launch_lock(directory):
            base, why = launcher.base_of(clone, configured)
            record = {"card": card, "repo": repo, "issue": number, "title": issue["title"],
                      "event": (event or {}).get("id"), "auto": auto, "bug": bool(auto) or is_bug(issue),
                      "created": issue.get("created_at"),
                      "launch": launcher.plan(card, repo, clone, f"{config.settings['branch_prefix']}{number}", base,
                                     f"{short}#{number}", launcher.agent_name("muster", f"{short}-{number}"),
                                     config.model_for(config.settings["agent_kind"]), directory / core.SETTINGS_FILE, "muster", launcher.pane_env())}
            if why:
                launcher.note(record["launch"], why)
            core.save_json(directory / "launch.json", record)
            # Subscribe first, so a block at any later step pings the human. The topic comes just before: the
            # subscription names it. topic() never raises.
            launcher.topic(card, repo, issue["title"], issue=number)
            at["step"] = "subscribe"
            core.subscribe(card, card)
            at["step"] = "card readback"
            task = json.loads(core.kanban("show", card, "--json"))["task"]
            if task.get("status") != "ready" or task.get("assignee"):
                raise core.LaunchError(f"card is {task.get('status')} assigned to {task.get('assignee')}")
            if config.settings["gh_config_dir"]:
                at["step"] = "bot identity"
                hosts = core.gh_config_dir() / "hosts.yml"
                if not hosts.is_file():
                    raise core.LaunchError(f"gh-bot login missing: {hosts}")
            return relaunch(record, directory, at)
    except (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        step = step_of(at, record)
        print(f"{repo}#{number}: launch failed at {step}: {' '.join(str(error).split())}")
        if record:
            with contextlib.suppress(OSError):
                core.save_json(directory / "launch.json", record)
        try:
            launcher.report_failure(card, step, error)
        except (core.CommandError, OSError, ValueError, KeyError) as block_error:
            print(f"{repo}#{number}: could not block {card}: {block_error}")
        return None


def handed_off():
    """True when the configured agent kind has roles: a labelled issue is then handed off, shut in. False: the old
    builder takes it, exactly as before (also for pi or omp on a host where their roles cannot start, roles.host_refusal)."""
    from . import roles

    kind = config.settings["agent_kind"]
    return kind in roles.ROLE_KINDS and roles.host_refusal(kind) is None


def needed(card):
    """The card's "design needed" record, or None."""
    try:
        return json.loads((core.intake_dir() / card / NEEDED).read_text())
    except (OSError, ValueError):
        return None


def issue_run(repo, number):
    """The card of a live run (card ready or blocked) that already names this issue (launch --issue), or None."""
    from . import events, runs

    for file in sorted(runs.runs_dir().glob("*/run.json")):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if (str(rec.get("repo", "")).lower() == repo.lower() and rec.get("issue") == number
                and events.status(file.parent.name) in ("ready", "blocked")):  # done: a relabel starts anew
            return file.parent.name
    return None


def handed(repo, number, event_id):
    """The card of a registered run that this approval event was already handed off to, or None: a bug run
    (handed.json), or a design run that took the event's "design needed" record (launch --design --issue). Whatever
    became of that run since (done, retired, archived), the same event never starts another: a relabel does."""
    for file in sorted([*core.intake_dir().glob(f"*/{HANDED}"), *core.intake_dir().glob(f"*/{NEEDED}")]):
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        card = file.parent.name
        if ((str(rec.get("repo", "")).lower(), rec.get("issue"), rec.get("event")) == (repo.lower(), number, event_id)
                and (config.data_dir() / "runs" / card / "run.json").is_file()):  # else a killed tick: try again
            return card
    return None


def waiting(card):
    """True when the card's "design needed" record is settled: its cue card was made and is no longer ready. A record
    a killed tick left half done is not: need_design runs again (it is idempotent)."""
    rec = needed(card)
    return bool(rec and rec.get("cue")) and launcher.card_status(rec["cue"]) != "ready"


def close_needed(file, rec):
    """Archive a "design needed" record's cue card and issue card, and remove the record."""
    from . import hold

    hold.archive(rec.get("cue"))
    hold.archive(rec["card"])
    file.unlink()


def start_issue(repo, issue, card, event, auto=None):
    """Start what a newly approved issue gets. (prompt state, pane) from the old builder's launch, True from a
    handed-off route, None after blocking the card."""
    if not handed_off():
        return launch(repo, issue, card, event, auto)
    started = (hand_off_bug(repo, issue, card, event) if auto or is_bug(issue)
               else need_design(repo, issue, card, event))
    if started:
        replace_needed(repo, issue["number"], card)
    return started


def replace_needed(repo, number, card):
    """A label removed and applied again within one tick: an older "design needed" record of this issue that no run
    took is replaced by what this card started, a bug run or a newer record (the closing rule in intake() only sees
    issues that left the list)."""
    from . import runs

    for file in sorted(core.intake_dir().glob(f"*/{NEEDED}")):
        try:
            rec = json.loads(file.read_text())
            if (rec.get("card") == card or str(rec.get("repo", "")).lower() != repo.lower()
                    or rec.get("issue") != number or (config.data_dir() / "runs" / rec["card"] / "run.json").is_file()):
                continue
            close_needed(file, rec)
            print(f"{repo}#{number}: design-needed card {rec['card']} closed, replaced by {card}")
        except runs.ERRORS as error:
            print(f"{repo}#{number}: {file}: {' '.join(str(error).split())}")


def hand_off_failed(repo, number, card, what, error):
    """Name the failure and block the card once, with the retry. Not called `failed`: intake() has a local of that name."""
    from . import runs

    said = " ".join(str(error).split())
    retry = (f"muster recover {card}" if (config.data_dir() / "runs" / card / "run.json").is_file()
             else f"remove the {config.settings['label']} label, wait one tick, and apply it again")
    print(f"{repo}#{number}: {what} failed: {said}. To retry: {retry}")
    with contextlib.suppress(*runs.ERRORS):
        if launcher.card_status(card) == "ready":  # launch_run blocks the card itself once the run is registered
            launcher.report_failure(card, what, core.LaunchError(f"{said}. To retry: {retry}"))


def hand_off_bug(repo, issue, card, event=None):
    """A labelled bug: a --bug run on the issue's own card, with the issue as quoted data (adhoc.launch_run). The
    approval event is recorded first, so a run it started is never started again under it (handed)."""
    from . import adhoc, pipeline, runs

    number = issue["number"]
    try:
        launcher.topic(card, repo, issue["title"], issue=number)
        core.subscribe(card, card)  # first, so a block at any later step pings the human; launch_run's own
        # subscribe of the same card and chat repeats it harmlessly (Hermes keeps one row per card, platform, chat)
        # A relabel after a run that is done (issue_run let it through) still finds the issue's own branch held by
        # that run until its card is archived: the new run gets a branch of its own.
        if event is not None:
            core.save_json(core.intake_dir() / card / HANDED, {"card": card, "repo": repo, "issue": number,
                                                              "event": event["id"]})
        own = f"{config.settings['branch_prefix']}{number}"
        branch = (f"fix/issue-{number}-{re.sub(r'[^a-z0-9._-]', '', card.lower().removeprefix('t_'))}"
                  if adhoc.branch_holder(repo, own) else None)
        run = adhoc.launch_run(config.repos()[repo][0], branch, issue["title"], None, bug=pipeline.BUG_FROM_ISSUE,
                               issue=number, card=card)
    except runs.ERRORS as error:
        return hand_off_failed(repo, number, card, "hand-off", error)
    print(f"{repo}#{number} task {card} handed off as a bug (first prompt: {run.get('state')})")
    return True


def need_design(repo, issue, card, event):
    """A labelled issue that is not a bug needs a design, and a design is a conversation. Record it, and wake the
    coordinator with a card of its own, as events.review does for a design version. Safe to repeat."""
    from . import events, runs

    number, short, directory = issue["number"], config.repos()[repo][1], core.intake_dir() / card
    record = {"card": card, "repo": repo, "issue": number, "title": issue["title"], "event": event["id"], "cue": None}
    cue_text = config.prompt("design-needed-cue", repo=repo, number=number)
    try:
        with launcher.launch_lock(directory):
            core.save_json(directory / NEEDED, record)
            launcher.topic(card, repo, issue["title"], issue=number)
            core.subscribe(card, card)  # first, so a failure below blocks a card that pings the human
            cue = json.loads(core.kanban(
                "create", "--body", f"{cue_text} ledger {card} | https://github.com/{repo}/issues/{number}\n"
                + core.PROVENANCE, "--idempotency-key", f"design-needed:{card}", "--created-by", core.CREATED_BY,
                "--json", "--", f"{short}#{number}: design needed"))
            core.save_json(directory / NEEDED, {**record, "cue": cue["id"]})
            if cue["status"] == "ready":
                core.subscribe(cue["id"], card, mode="wake")
                core.kanban("complete", cue["id"], "--summary", cue_text[:200])
                events.expect(cue["id"], "done", "design-needed")
    except runs.ERRORS as error:
        return hand_off_failed(repo, number, card, "design-needed card", error)
    print(f"{repo}#{number} task {card}: design needed")
    return True


def start():
    """What tick and recover do first: the env, the config, and the lock file's directory."""
    core.prepare_env()
    config.require()
    core.lock_path("tick").parent.mkdir(parents=True, exist_ok=True)


def recover(args):
    """Resume a failed intake launch of one card, under its current approval. 0 once its brief is delivered."""
    start()
    with open(core.lock_path("tick"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # never beside a cron tick: both may touch the issue branch
        core.board_exists()
        if (config.data_dir() / "runs" / args.card / "run.json").is_file():  # an issue card may have an outbox there
            from . import adhoc
            return adhoc.recover(args.card, args.resend, args.adopt)
        from . import hold
        if hold.path(args.card).is_file() and not (core.intake_dir() / args.card / "launch.json").is_file():
            try:
                return hold.release(args.card)
            except (hold.FAILURES) as error:
                print(f"recover {args.card}: {' '.join(str(error).split())}", file=sys.stderr)
                return 1
        return recover_card(args.card, args.resend, args.adopt)


def recover_card(card, resend=False, adopt=False):
    directory = core.intake_dir() / card
    if not (directory / "launch.json").is_file():
        print(f"recover {card}: no launch record {directory / 'launch.json'}. A card from before launch records "
              f"cannot be resumed: remove and re-apply {config.settings['label']}; the new card's launch reuses "
              f"the old checkout", file=sys.stderr)
        return 1
    at, record = {"step": "record"}, None
    try:
        with launcher.launch_lock(directory):
            loaded = json.loads((directory / "launch.json").read_text())
            if not isinstance(loaded.get("launch"), dict):  # bound only once valid: the handler below reads it
                print(f"recover {card}: {directory / 'launch.json'} has no launch record; remove and re-apply "
                      f"{config.settings['label']}", file=sys.stderr)
                return 1
            record = loaded
            repo, number = record["repo"], record["issue"]
            at["step"] = "card"
            status = launcher.recoverable(card)
            at["step"] = "approval"
            label = config.settings["label"]
            issue = json.loads(core.run(["gh", "api", f"repos/{repo}/issues/{number}"]))
            if issue.get("state") != "open" or not any(lb.get("name") == label for lb in issue.get("labels", [])):
                raise launcher.LaunchFailure("refused", f"{repo}#{number} is {issue.get('state')} or no longer labeled {label}")
            current, auto = approve(repo, issue, timeline(repo, number))
            if current is None or current.get("id") != record["event"]:
                raise launcher.LaunchFailure("refused", f"the approval of {repo}#{number} changed: this card's label event is "
                                               f"{record['event']}, the current approving one is "
                                               f"{(current or {}).get('id', 'none (revoked)')}")
            record["auto"] = auto
            # The recorded env pairs were fixed at launch; the hermes homes may have moved since.
            record["launch"]["env"] = launcher.pane_env()
            if resend:
                record["launch"]["resend"] = True
            if adopt:
                record["launch"]["adopt"] = True
            state, pane = relaunch(record, directory, at)
            if status == "blocked":
                core.kanban("unblock", card)  # once: recover never blocks again (report_failure)
            print(f"{repo}#{number} task {card} pane {pane} recovered (first prompt: {state})")
            return 0
    except (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        step = step_of(at, record)
        print(f"recover {card}: failed at {step}: {' '.join(str(error).split())}", file=sys.stderr)
        if record:
            record["launch"].pop("resend", None)
            with contextlib.suppress(OSError):
                core.save_json(directory / "launch.json", record)
        if getattr(error, "kind", None) != "busy" and at["step"] not in ("record", "card"):
            try:
                launcher.report_failure(card, step, error)
            except (core.CommandError, OSError, ValueError, KeyError) as report_error:
                print(f"recover {card}: could not note the failure on the card: {report_error}", file=sys.stderr)
        return 1


def intake(repo, dry=False):
    """One card and one pane per newly approved open issue in one repository; an automatic approval soon after
    another is held instead (muster.hold). True if anything failed."""
    from . import hold

    clone = config.repos()[repo][0]
    if not (clone / ".git").exists():
        print(f"{repo}: skipped, clone {clone} has no .git")
        return False
    failed = hold.sweep(repo, dry)
    label = config.settings["label"]
    # REST, not `gh issue list`: that one is GraphQL, whose quota is far smaller.
    # The REST issues endpoint also returns pull requests; those carry `pull_request`.
    out = core.run(["gh", "api", "--paginate", "--jq", ".[]",
               f"repos/{repo}/issues?labels={urllib.parse.quote(label)}&state=open&per_page=100"])
    issues = [i for i in (json.loads(line) for line in out.splitlines() if line.strip())
              if "pull_request" not in i]
    # A "design needed" record whose issue left the open labelled list, and that no run took, is closed.
    listed = {i["number"] for i in issues}
    for file in [] if dry else sorted(core.intake_dir().glob(f"*/{NEEDED}")):
        try:
            rec = json.loads(file.read_text())
            if (str(rec.get("repo", "")).lower() != repo.lower() or rec.get("issue") in listed
                    or (config.data_dir() / "runs" / rec["card"] / "run.json").is_file()):
                continue
            close_needed(file, rec)
            print(f"{repo}#{rec['issue']}: design-needed card closed, the issue left the list")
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
            if hold.resolved(repo, number, event["id"]):
                print(f"{repo}#{number} skipped: approval event {event['id']} already resolved; a new label event "
                      f"is needed")
                continue
            if (took := handed(repo, number, event["id"])):
                print(f"{repo}#{number} skipped: approval event {event['id']} already handed off to run {took}; a new "
                      f"label event is needed")
                continue
            if (busy := issue_run(repo, number)):
                print(f"{repo}#{number} skipped: run {busy} already works on it")
                continue
            if dry and auto and hold.live(repo):
                print(f"{repo}#{number} would judge against "
                      + ", ".join(f"#{c['issue']}" for c in hold.live(repo)))
                continue
            if dry and handed_off():
                print(f"{repo}#{number} would {'hand off as a bug' if auto or is_bug(issue) else 'ask for a design'}"
                      f"{' (automatic)' if auto else ''}: {repo}#{number}@{event['id']}")
                continue
            if dry:
                print(f"{repo}#{number} would launch{' automatically' if auto else ''}: {repo}#{number}@{event['id']} "
                      f"({'bug' if auto or is_bug(issue) else 'feature'})")
                continue
            before = int(time.time())
            task = json.loads(core.kanban(*card_argv(repo, issue, event, auto)[4:]))
            # The create is idempotent: an existing card comes back with its old created_at,
            # and only a card made just now gets a pane.
            # ...unless a tick was killed between that create and launch()'s first save.
            if hold.path(task["id"]).is_file():
                continue  # hold.sweep owns it
            if task["created_at"] < before and (task.get("status") != "ready"
                                                or (core.intake_dir() / task["id"] / "launch.json").is_file()
                                                or waiting(task["id"])
                                                or (config.data_dir() / "runs" / task["id"] / "run.json").is_file()):
                print(f"{repo}#{number} task {task['id']} ({task.get('status')}) card exists")
                continue
            unjudged = None
            cands = hold.live(repo, task["id"]) if auto else []
            if cands:
                try:
                    duplicate, reason = hold.judge(repo, issue, cands)
                except hold.Unjudged as why:
                    duplicate, unjudged = None, str(why)
                if duplicate is not None:
                    cand = next(c for c in cands if c["issue"] == duplicate)
                    hold.hold(repo, issue, task["id"], event, auto, cand, reason)
                    print(f"{repo}#{number} task {task['id']} held: possible duplicate of #{duplicate}")
                    continue
            launched = start_issue(repo, issue, task["id"], event, auto)
            if unjudged:  # launched as before; the card says why it was not judged
                print(f"{repo}#{number}: dedupe check failed: {unjudged}")
                with contextlib.suppress(core.CommandError, OSError):
                    core.kanban("comment", task["id"], f"dedupe check failed: {unjudged}; launched without it")
            if launched is None:
                failed = True
                continue
            if launched is True:
                continue  # the handed-off routes print their own line
            state, pane = launched
            print(f"{repo}#{number} task {task['id']} pane {pane} (first prompt: {state})")
        except (core.CommandError, core.LaunchError, OSError, ValueError, KeyError, AttributeError, TypeError) as error:
            # One bad issue is named and the rest of the repository still runs.
            print(f"{repo}#{number}: {error}")
            failed = True
    return failed


def tick(args):
    start()
    with open(core.lock_path("tick"), "w") as lock:
        # Kanban's idempotency check is not atomic, and a launch can outlast a minute:
        # a second tick must not race the first one's create.
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        core.board_exists()
        failed = False
        for repo in config.repos():
            try:
                failed = intake(repo, dry=args.dry_run) or failed
            except (core.CommandError, OSError, ValueError, KeyError) as error:
                print(f"{repo}: {error}")
                failed = True
    return 1 if failed else 0
