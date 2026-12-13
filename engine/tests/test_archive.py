"""muster archive: a Sandboxed run moves to gone by a command, and the flush reads no card to find a hand archive."""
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


def with_wait(run):
    wait = card()
    (runs.run_dir(run) / core.WAIT_KIND).write_text(wait)
    return wait


def archive(*argv):
    return cli.standalone(["archive", *argv])


def test_archive_ends_a_role_run(mux, capsys):
    run = role_run()
    wait = with_wait(run)
    assert archive(run) == 0
    assert json.loads(capsys.readouterr().out) == {"card": run, "state": "gone"}
    assert states.stored(run)["name"] == "gone" and states.standing(run) == "gone"
    assert status(run) == "archived" and status(wait) == "archived"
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
    assert states.stored(run)["name"] == "gone" and status(run) == "archived" and mux.closed == [PANE]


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


def test_other_cards_are_archived_on_the_board(mux):
    full = card()  # a Full access run: run.json holds no role and no pipeline
    runs.run_dir(full).mkdir(parents=True)
    (runs.run_dir(full) / "run.json").write_text(json.dumps({"card": full}))
    before = (runs.run_dir(full) / "run.json").read_text()
    plain = card()
    assert archive(full) == 0 and archive(plain) == 0
    assert status(full) == "archived" and status(plain) == "archived"
    assert (runs.run_dir(full) / "run.json").read_text() == before and mux.closed == []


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


def test_a_run_whose_card_the_board_lost_can_still_be_archived(mux, capsys):
    run = role_run()
    next((config.data_dir() / "cards").glob(f"*/{run}.json")).unlink()
    assert archive(run) == 0
    assert states.stored(run)["name"] == "gone"


def test_archive_ends_a_start_failed_record(mux):
    plain = card()
    record = core.intake_dir() / plain / "start-failed.json"
    core.save_json(record, {"card": plain, "repo": "o/r", "issue": 1, "what": "run start", "reason": "x. To retry: y"})
    assert archive(plain) == 0
    assert not record.exists() and status(plain) == "archived"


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
