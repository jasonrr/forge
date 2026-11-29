"""status: one read-only picture of every live run and of what waits on a person, for any surface (surface API v1).
Nothing here moves a card, answers a request or starts a process that writes."""

import contextlib
import json
import sqlite3
import time

from . import config, conversation, core, decisions, inbox, progress, runs


def cards():
    """Every card that is not archived, as inbox.reviews and inbox.blocked read one: id, title, status, key,
    block_kind, comments. Under Hermes the key and the block kind are read from the board db, read-only, as
    launcher.block_kind does: `kanban list --json` carries neither, and it writes to the board."""
    if config.standalone:
        from . import ledger

        return [c for c in ledger.cards(config.settings["board"]) if c["status"] != "archived"]
    with contextlib.closing(sqlite3.connect(f"file:{core.board_db()}?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT id, title, status, idempotency_key, block_kind FROM tasks "
                          "WHERE status != 'archived' ORDER BY created_at").fetchall()
    found = []
    for card, title, status, key, kind in rows:
        comments = []
        if status == "blocked":  # Hermes writes a block's reason as "BLOCKED: <reason>"; the files ledger writes it bare
            shown = json.loads(core.kanban("show", card, "--json"))["comments"]
            comments = [{**c, "body": c["body"].removeprefix("BLOCKED: ")} for c in shown]
        found.append({"id": card, "title": title, "status": status, "key": key, "block_kind": kind, "comments": comments})
    return found


def records():
    """(card, record, file) of every run: runs/<card>/run.json (old builder, role, pipeline), then intake/<card>/launch.json
    (issue runs). An unreadable record is skipped: one bad file must not hide every other run."""
    for file in [*sorted(runs.runs_dir().glob("*/run.json")), *sorted(core.intake_dir().glob("*/launch.json"))]:
        try:
            rec = json.loads(file.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("repo") and isinstance(rec.get("launch"), dict):
            yield file.parent.name, rec, file


def entry(card, rec, file, now, waits):
    from . import pipeline  # lazy, as runs.flush imports it: pipeline imports adhoc at module level

    launch, step, tasks, pr = rec["launch"], None, None, None
    if rec.get("pipeline"):
        state = pipeline.load(card)
        step, pr = state["step"], state.get("pr")
        tasks = {"done": sum(t["state"] == "done" for t in state["tasks"]), "total": len(state["tasks"])}
    times = progress.mtimes(card)
    if pr is None and "review" in times:
        pr = (progress.activity(card) / "review").read_text().strip() or None
    key, text, _ = progress.state(card, now, waits.get(card, []), conversation.load(card), False)
    state = key.split(":", 1)[0]
    if state == "launched" and "launched" not in times:  # a failed or unfinished launch: progress would date it `now`
        state, text = "unsent", "No record that the brief was sent"
    return {"card": card, "repo": rec["repo"], "clone": launch.get("clone"), "branch": launch.get("branch"),
            "base": launch.get("base"), "worktree": rec.get("worktree") or launch.get("path"),
            "host": launch.get("host") or "herdr", "agent": core.kind_of(launch),
            "locked_in": bool(rec.get("pipeline") or rec.get("role")),  # false only for the old builder
            "role": None if rec.get("pipeline") else rec.get("role"), "state": state, "text": text,
            "step": step, "tasks": tasks, "pr": pr, "title": rec.get("title") or "",
            "updated_at": int(max(times.values(), default=file.stat().st_mtime))}


def snapshot(now=None):
    now = time.time() if now is None else now
    live = cards()
    known, waits, found = {c["id"] for c in live}, progress.needs(decisions.open_requests()), []
    for card, rec, file in records():
        if card not in known:
            continue
        try:
            found.append(entry(card, rec, file, now, waits))
        except runs.ERRORS as error:
            runs.log(f"{card} status: {error}")
    return {"api": core.API, "backend": "files" if config.standalone else "hermes", "runs": found,
            "requests": inbox.requests(), "reviews": inbox.reviews(live), "blocked": inbox.blocked(live)}


def main(args):
    core.prepare_env()
    print(json.dumps(snapshot()))
    return 0
