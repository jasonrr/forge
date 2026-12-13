"""muster archive: a Sandboxed run moves to gone by a command, and the flush reads no card to find a hand archive."""
import fcntl
import json
import types

import pytest

import muster.cli as cli
import muster.config as config
import muster.core as core
import muster.multiplexers as multiplexers
import muster.runs as runs
import muster.states as states
from tests import stored

PANE = "w_1:p2"


@pytest.fixture(autouse=True)
def files_backend(standalone_home):
    config.load_file()


@pytest.fixture
def mux(monkeypatch):
    """A multiplexer that records close_tab; its pane runs the agent in mux.agent."""
    m = types.SimpleNamespace(closed=[], agent={"agent": "claude", "name": "coder", "cwd": "/wt"}, calls=0)

    def agent(pane):
        m.calls += 1
        return m.agent

    fake = types.SimpleNamespace(agent=agent, close_tab=m.closed.append)
    monkeypatch.setattr(multiplexers, "of", lambda rec: fake)
    return m


def card():
    return json.loads(core.kanban("create", "--json", "--", "run"))["id"]


def status(card_):
    return json.loads(core.kanban("show", card_))["task"]["status"]


def role_run(name="working", **record):
    run = card()
    stored.make(run, {"card": run, "pane": PANE, "worktree": "/wt", "launch": {"name": "coder", "path": "/wt"},
                      **record}, name)
    return run


def archive(*argv):
    return cli.standalone(["archive", *argv])


def test_archive_ends_a_role_run(mux, capsys):
    run = role_run()
    stored.wait(run)
    assert archive(run) == 0
    assert json.loads(capsys.readouterr().out) == {"card": run, "state": "gone"}
    assert states.stored(run)["name"] == "gone" and states.standing(run) == "gone"
    assert stored.waits(run) == ["done"]
    assert mux.closed == [PANE]


def test_archive_ends_a_pipeline_run(mux, capsys):
    run = role_run(pipeline=True, pipeline_state={"sessions": [{"pane": "p1"}, {"pane": "p2"}]})
    assert archive(run) == 0
    assert mux.closed == ["p1", "p2"]
    assert runs.load(run)["pipeline_state"]["sessions"] == []
    assert states.stored(run)["name"] == "gone"


def test_archive_closes_the_orchestrators_pane(mux):
    run = role_run(pipeline=True, pipeline_state={"sessions": [], "orchestrator": {"pane": "po", "kind": "claude"}})
    assert archive(run) == 0
    assert mux.closed == ["po"]
    assert runs.load(run)["pipeline_state"]["orchestrator"] is None
    states.sweep()
    assert states.standing(run) == "gone"
    assert not [p for p in states.record(run).get("problems", []) if p["kind"] == "open-agent"]


def test_card_archive_does_the_same(mux, capsys):
    run = role_run()
    assert cli.standalone(["card", "archive", run]) == 0
    assert json.loads(capsys.readouterr().out) == {"card": run, "state": "gone"}
    assert states.stored(run)["name"] == "gone" and mux.closed == [PANE]


def test_a_cut_off_move_is_dropped(mux):
    run = role_run()
    states.write_state(run, next={"n": 1, "to": "finished", "error": "boom"})
    assert archive(run) == 0
    assert states.stored(run)["name"] == "gone" and states.stored(run)["next"] is None
    assert [p["kind"] for p in states.record(run)["problems"]] == ["dropped"]


def test_a_run_with_no_stored_state_is_retired(mux):
    run = card()
    runs.run_dir(run).mkdir(parents=True)
    (runs.run_dir(run) / "run.json").write_text(json.dumps({"card": run, "role": "coder", "pane": PANE}))
    states.problem(run, "unread", "no stored state")
    assert archive(run) == 0
    record = runs.load(run)
    assert record["retired"]["archived"] is True and "state" not in record
    assert states.standing(run) == "gone"
    assert not [p for p in states.record(run).get("problems", []) if p["kind"] == "unread"]


def test_a_second_archive_touches_nothing(mux, capsys, monkeypatch):
    run = role_run()
    archive(run)
    capsys.readouterr()
    mux.closed.clear()
    mux.calls = 0
    monkeypatch.setattr(core, "kanban", lambda *a, **k: pytest.fail("the board was called"))
    assert archive(run) == 0
    assert json.loads(capsys.readouterr().out) == {"card": run, "state": "gone"}
    assert mux.calls == 0 and mux.closed == []


@pytest.mark.parametrize("agent", [
    {"agent": "codex", "name": "coder", "cwd": "/wt"}, None,
    {"agent": "claude", "name": "other", "cwd": "/wt"}, {"agent": "claude", "name": "coder", "cwd": "/elsewhere"}])
def test_another_agent_in_the_pane_is_not_closed(mux, agent):
    mux.agent = agent
    run = role_run()
    assert archive(run) == 0
    assert mux.closed == [] and states.stored(run)["name"] == "gone"


FULL = "t_0000fa11"


def full_access_run():
    core.save_json(runs.run_dir(FULL) / "run.json",
                   {"card": FULL, "kind": "full-access", "repo": "o/r", "branch": "feat/x"})
    return FULL


def test_a_full_access_run_ends_as_when_its_worktree_is_gone(mux, capsys):
    full = full_access_run()
    assert archive(full) == 0
    retired = runs.load(full)["retired"]
    assert retired["reason"] == "archived by hand" and retired["archived"] is True and mux.closed == []
    assert json.loads(capsys.readouterr().out) == {"card": full, "state": "gone"}


def test_a_busy_full_access_run_says_try_again(mux, capsys):
    full = full_access_run()
    with open(runs.run_dir(full) / "launch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert archive(full) == 1
    assert "try again" in capsys.readouterr().err and "retired" not in runs.load(full)


def test_a_record_of_the_old_builder_is_retired(mux):
    core.save_json(runs.run_dir("t_0000b011") / "run.json", {"card": "t_0000b011", "repo": "o/r", "branch": "feat/old"})
    assert archive("t_0000b011") == 0
    retired = runs.load("t_0000b011")["retired"]
    assert retired["reason"] == "archived by hand" and retired["archived"] is True


def test_an_id_that_is_no_run_ends_its_intake_records(mux, capsys):
    files = [core.intake_dir() / "t_0000beef" / name for name in ("start-failed.json", "needed.json", "start-needed.json")]
    for file in files:
        core.save_json(file, {"card": "t_0000beef", "repo": "o/r", "issue": 1})
    assert archive("t_0000beef") == 0
    assert not any(file.exists() for file in files)
    assert json.loads(capsys.readouterr().out) == {"card": "t_0000beef", "state": "gone"}


@pytest.mark.parametrize("started", [False, True])
def test_an_id_that_is_no_run_and_has_no_record_fails(mux, capsys, started):
    if started:
        core.save_json(core.intake_dir() / "t_0000dead" / "started.json", {"card": "t_0000dead"})
    assert archive("t_0000dead") == 1
    out, err = capsys.readouterr()
    assert "no run and no record has the id t_0000dead" in err and out == ""


def test_an_id_that_names_a_path_is_refused(mux):
    file = config.data_dir() / "x" / "start-failed.json"
    core.save_json(file, {})
    assert archive("../x") == 2
    assert file.is_file()


def test_an_agent_pane_cannot_archive(mux, monkeypatch, capsys):
    run = role_run()
    monkeypatch.setenv("MUSTER_PANE", "1")
    assert archive(run) == 2
    assert states.stored(run)["name"] == "working" and status(run) == "ready" and mux.closed == []


def test_a_flush_does_not_read_the_run_card(mux):
    run = role_run()
    core.kanban("archive", run)
    runs.flush()
    assert states.stored(run)["name"] == "working"


def test_a_launch_with_no_name_or_path_closes_nothing(mux):
    run = role_run(launch={})
    assert archive(run) == 0
    assert mux.closed == [] and states.stored(run)["name"] == "gone"


def test_archive_ends_the_open_requests_of_the_run_but_no_release_request(mux, capsys):
    import muster.decisions as decisions

    def ask(kind, **fields):
        return decisions.create(kind, run, questions=[{"text": "?", "header": "h", "multi": False, "options": []}],
                                choices=[["Retry"]], **fields)["id"]

    run = role_run("finished")
    question, release = ask("question"), ask("question", release={"ask": "release", "repo": "o/r"})
    assert archive(run) == 0
    assert [decisions.load(r)["status"] for r in (question, release)] == ["stale", "open"]
    late = ask("question")  # a kill between the move and the end of the requests: the next try ends them
    assert archive(run) == 0 and decisions.load(late)["status"] == "stale"
