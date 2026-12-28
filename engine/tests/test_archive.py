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
def loaded_config(standalone_home):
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


def role_run(name="working", **record):
    run = runs.new_id()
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
    run = runs.new_id()
    runs.run_dir(run).mkdir(parents=True)
    (runs.run_dir(run) / "run.json").write_text(json.dumps({"card": run, "role": "coder", "pane": PANE}))
    states.problem(run, "unread", "no stored state")
    assert archive(run) == 0
    record = runs.load(run)
    assert record["retired"]["archived"] is True and "state" not in record
    assert states.standing(run) == "gone"
    assert not [p for p in states.record(run).get("problems", []) if p["kind"] == "unread"]


def test_a_second_archive_touches_nothing(mux, capsys):
    run = role_run()
    archive(run)
    capsys.readouterr()
    mux.closed.clear()
    mux.calls = 0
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
    assert states.stored(run)["name"] == "working" and mux.closed == []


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
    quiet = ask("question", ask="quiet", held=True, status="answered")
    assert archive(run) == 0
    assert [decisions.load(r)["status"] for r in (question, release, quiet)] == ["stale", "open", "stale"]
    late = ask("question")  # a kill between the move and the end of the requests: the next try ends them
    assert archive(run) == 0 and decisions.load(late)["status"] == "stale"


def test_archive_reports_retained_unpublished_drafts(mux, capsys, tmp_path):
    from muster import status

    clone = tmp_path / "clone"
    clone.mkdir()
    card = role_run("blocked", repo="o/r", clone=str(clone), plan="docs/plans/p.md", design="docs/decisions/d.md",
                    pipeline=True, pipeline_state={"sessions": []})
    directory = runs.run_dir(card)
    for name in ("plan", "design"):
        (directory / f"{name}.md").write_text(name)
    assert archive(card) == 0
    out = capsys.readouterr().out
    assert str(directory / "plan.md") in out and str(directory / "design.md") in out
    assert len([p for p in status.run_problems() if p["kind"] == "drafts" and str(directory / "plan.md") in p["text"]]) == 1
    assert archive(card) == 0
    assert len([p for p in status.run_problems() if p["kind"] == "drafts"]) == 1
    record = runs.load(card)
    record["pipeline_state"]["plan_committed"] = True
    core.save_json(directory / "run.json", record)
    assert not [p for p in status.run_problems() if p["kind"] == "drafts"]
    record["pipeline_state"]["plan_committed"] = False
    core.save_json(directory / "run.json", record)
    record["clone"] = {"bad": "value"}
    core.save_json(directory / "run.json", record)
    assert not [p for p in status.run_problems() if p["kind"] == "drafts"]
    record["clone"] = str(clone)
    core.save_json(directory / "run.json", record)
    (clone / "docs/plans").mkdir(parents=True)
    (clone / "docs/plans/p.md").write_text("restored")
    [notice] = [p for p in status.run_problems() if p["kind"] == "drafts"]
    assert str(directory / "plan.md") not in notice["text"]
    (directory / "plan.md").unlink()
    (directory / "design.md").unlink()
    assert not [p for p in status.run_problems() if p["kind"] == "drafts"]


def test_retained_drafts_name_the_mockups_folder(mux, tmp_path):
    from muster import status

    clone = tmp_path / "clone"
    clone.mkdir()
    card = role_run("gone", repo="o/r", clone=str(clone), design="docs/decisions/d.md", pipeline_state={})
    folder = runs.run_dir(card) / "mockups"
    folder.mkdir()
    assert not status.retained_drafts(card, runs.load(card))
    (folder / "a.html").write_text("a")
    assert status.retained_drafts(card, runs.load(card)) == f"Retained launch documents: mockups at {folder}"


def test_old_design_publication_evidence_and_uncertain_copy(mux, tmp_path):
    from muster import status

    clone = tmp_path / "clone"
    clone.mkdir()
    card = role_run("gone", repo="o/r", clone=str(clone), design="docs/decisions/d.md",
                    pipeline_state={"design": "d.md", "plan_link": "https://example.com/plan"})
    (runs.run_dir(card) / "design.md").write_text("design")
    record = runs.load(card)
    assert not status.retained_drafts(card, record)
    record["pipeline_state"]["plan_link"] = None
    notice = status.retained_drafts(card, record)
    assert "Retained launch documents:" in notice and "unpublished" not in notice


@pytest.mark.parametrize("state", ["working", "asking", "stopped"])
def test_archive_refuses_any_open_session_without_changing_the_run(state, capsys):
    full = full_access_run()
    directory = runs.run_dir(full)
    core.save_json(directory / "sessions/a.json", {"state": state, "at": 1, "unknown": True})
    core.save_json(directory / "sessions/b.json", {"state": "stopped", "at": 2, "ended": True})
    before = runs.load(full)
    assert archive(full) == 1
    assert "open-agent" in capsys.readouterr().err
    assert runs.load(full) == before and not (directory / "journal.jsonl").exists()


def test_only_explicit_archive_can_finish_three_unconfirmed_stops(monkeypatch):
    from muster import inbox, stopping

    identity = {"pane": PANE}
    run = role_run(worktree=None, launch={"pane": PANE, "identity": identity})
    closed = []
    live = False
    fake = types.SimpleNamespace(session=lambda *a, **kw: (True, identity) if live else (None, None),
                                 close_tab=closed.append)
    monkeypatch.setattr(multiplexers, "of", lambda rec: fake)
    for attempt in range(3):
        assert cli.standalone(["stop", run]) == 1
        assert "identity" in stopping.public(run)["error"]
        if attempt < 2:
            assert archive(run) == 1
    assert inbox.end_run(run) and stopping.pending(run)
    live = True
    assert archive(run) == 1 and not closed
    live = False
    for attempt in range(3):
        assert cli.standalone(["stop", run]) == 1
        if attempt < 2:
            assert archive(run) == 1
    assert archive(run) == 0
    assert not stopping.pending(run) and stopping.load(run)["status"] == "done"
    assert states.name_of(run) == "gone" and states.stored(run)["next"] is None
    count = states.stored(run)["count"]
    assert archive(run) == 0 and states.stored(run)["count"] == count
    assert not closed


@pytest.mark.parametrize("cut", ["stop_pr", "done"])
def test_archive_resumes_interrupted_stop_without_repeating_session_check(monkeypatch, cut):
    from muster import decisions, effects, stopping

    run = role_run(worktree=None)
    checks = []

    def unknown(*args):
        checks.append(run)
        return None

    monkeypatch.setattr(stopping, "same_session", unknown)
    stopping.request(run)
    for _ in range(3):
        assert stopping.advance(run, retry=True)["shutdown"]["phase"] == "failed"

    def interrupt(*args):
        raise SystemExit

    with monkeypatch.context() as patch:
        if cut == "stop_pr":
            patch.setitem(effects.EFFECTS, "stop_pr", ("checked", interrupt))
        else:
            transition = decisions.transition

            def before_done(rid, statuses, to, **fields):
                if rid == stopping.rid_of(run) and to == "done":
                    raise SystemExit
                return transition(rid, statuses, to, **fields)

            patch.setattr(decisions, "transition", before_done)
        with pytest.raises(SystemExit):
            archive(run)
    assert archive(run) == 0
    assert len(checks) == 4 and stopping.load(run)["status"] == "done"
