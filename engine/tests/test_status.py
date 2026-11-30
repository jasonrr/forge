"""status: the one read-only picture of every live run and of what waits on a person (surface API v1)."""
import contextlib
import json
import sqlite3
import time

import pytest

from muster import adhoc, cli, config, core, decisions, launcher, ledger, pipeline, progress, runs, status

PIPE, OLD, BLOCKED = "t_ad4cb79d", "t_c0b1c2d3", "t_5e6f7a8b"


@pytest.fixture
def home(standalone_home):
    config.load_file()
    return standalone_home


def card(cid, state="ready", title="T", **fields):
    ledger.save(config.settings["board"], {
        "id": cid, "title": title, "body": "", "status": state, "assignee": None, "created_at": int(time.time()),
        "created_by": "", "key": None, "block_kind": None, "kinds_blocked": [], "events": 0, "comments": [], "subs": [],
        **fields})


def adhoc_run(cid, branch="feat/status-json", **fields):
    launch = {"clone": "/c/forge", "branch": branch, "base": "main", "path": "/w/launch", "host": "herdr-core",
              "kind": "claude"}
    core.save_json(runs.run_dir(cid) / "run.json",
                   {"card": cid, "repo": "jasonrr/forge", "title": "Status JSON", "launch": launch, **fields})


def pipeline_run(cid, tasks=("done", "done", "pending", "pending", "pending")):
    card(cid)
    adhoc_run(cid, pipeline=True, role="coder", worktree="/w/tree")
    pipeline.save(cid, {"step": "review", "pr": "u", "tasks": [{"state": s} for s in tasks]})


def issue_run(cid):
    launch = {"clone": "/c/forge", "branch": "muster/12", "base": "main", "path": "/w/muster-12", "host": "herdr",
              "kind": "claude"}
    core.save_json(core.intake_dir() / cid / "launch.json",
                   {"card": cid, "repo": "jasonrr/forge", "title": "Lens cap", "launch": launch})


def ask(cid):
    return decisions.create(
        "question", cid, held=True, wait=None,
        run={"repo": "jasonrr/forge", "pane": "p1", "kind": "adhoc", "branch": "feat/status-json"},
        questions=[{"text": "Retry?", "header": "Pipeline", "multi": False,
                    "options": [{"label": "Retry", "description": ""}]}],
        choices=[["Retry", "Skip", "Stop the pipeline"]])


def one(cid):
    return next(r for r in status.snapshot()["runs"] if r["card"] == cid)


def files_world(monkeypatch):
    """Exactly what contract/status/files.json shows."""
    config.load_file()
    pipeline_run(PIPE)
    ask(PIPE)
    card(OLD)
    adhoc_run(OLD, branch="fix/lens-cap")
    progress.launched(OLD, runs.run_dir(OLD), "x")
    card(BLOCKED, "blocked", "Lens cap", block_kind="capability",
         comments=[{"body": "launch failed at pane: no window", "created_at": 1}])
    return status.snapshot(time.time())


def hermes_world(monkeypatch):
    """Exactly what contract/status/hermes.json shows; the cards are stubbed, since no Hermes runs here."""
    monkeypatch.setattr(config, "standalone", False)
    monkeypatch.setattr(status, "cards", lambda: [{"id": "t_220", "title": "T", "status": "ready", "key": None,
                                                   "block_kind": None, "comments": []}])
    issue_run("t_220")
    progress.touch("t_220", "launched", json.dumps({"dir": str(core.intake_dir() / "t_220"), "sha256": "x"}))
    progress.touch("t_220", "tool")
    now = time.time()
    monkeypatch.setattr(launcher, "seen_at", lambda directory, sha: now)
    return status.snapshot(now)


def test_hermes_cards_come_from_the_board_db_with_bare_block_reasons(tmp_path, monkeypatch):
    """muster's half of the private reads, with no Hermes; test_kanban_contract.py checks Hermes's half."""
    file = tmp_path / "kanban.db"
    with contextlib.closing(sqlite3.connect(file)) as db, db:
        db.execute("CREATE TABLE tasks (id, title, status, idempotency_key, block_kind, created_at)")
        db.executemany("INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?)",
                       [("t_2", "b", "blocked", "k", "capability", 2), ("t_1", "a", "ready", None, None, 1),
                        ("t_3", "c", "archived", None, None, 3)])
    monkeypatch.setattr(config, "standalone", False)
    monkeypatch.setattr(core, "board_db", lambda: file)
    monkeypatch.setattr(core, "kanban", lambda *args: json.dumps({"comments": [{"body": "BLOCKED: why"}]}))
    assert status.cards() == [
        {"id": "t_1", "title": "a", "status": "ready", "key": None, "block_kind": None, "comments": []},
        {"id": "t_2", "title": "b", "status": "blocked", "key": "k", "block_kind": "capability",
         "comments": [{"body": "why"}]}]


def test_a_pipeline_run_is_locked_in_with_step_and_tasks(home):
    pipeline_run(PIPE, tasks=("done", "pending", "pending"))
    run = one(PIPE)
    assert run["locked_in"] is True and run["role"] is None and run["step"] == "review"
    assert run["tasks"] == {"done": 1, "total": 3} and run["pr"] == "u"


def test_an_open_question_makes_the_state_waiting_without_a_suffix(home):
    pipeline_run(PIPE)
    ask(PIPE)
    run = one(PIPE)
    assert run["state"] == "waiting" and run["text"].startswith("🟡 Your decision: question")


def test_a_role_run_is_locked_in_and_the_old_builder_is_not(home):
    card(PIPE)
    adhoc_run(PIPE, role="debugger")
    card(OLD)
    adhoc_run(OLD)
    assert (one(PIPE)["locked_in"], one(PIPE)["role"]) == (True, "debugger")
    assert (one(OLD)["locked_in"], one(OLD)["role"]) == (False, None)


def test_an_issue_run_is_read_from_intake(home):
    card("t_220")
    issue_run("t_220")
    run = one("t_220")
    assert run["branch"] == "muster/12" and run["locked_in"] is False and run["worktree"] == "/w/muster-12"


def test_an_archived_or_unreadable_run_is_left_out(home, capsys):
    card(PIPE, "archived")
    adhoc_run(PIPE)
    card(OLD)
    runs.run_dir(OLD).mkdir(parents=True)
    (runs.run_dir(OLD) / "run.json").write_text("{not json")
    assert cli.standalone(["status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["runs"] == []


def test_status_prints_one_object_with_the_api(home, capsys):
    assert cli.standalone(["status", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert list(out) == ["api", "backend", "runs", "requests", "reviews", "blocked"]
    assert out["api"] == 1 and out["backend"] == "files"


def test_decisions_list_and_launch_carry_the_api(home, capsys, monkeypatch):
    assert cli.standalone(["decisions", "list", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert list(out)[0] == "api" and out["api"] == 1
    monkeypatch.setattr(adhoc, "launch_run", lambda *args, **kwargs: {"card": "t_1"})
    assert cli.standalone(["launch", "--cwd", ".", "--branch", "feat/x", "--title", "t", "--brief", "b.md"]) == 0
    assert json.loads(capsys.readouterr().out) == {"api": 1, "card": "t_1"}
