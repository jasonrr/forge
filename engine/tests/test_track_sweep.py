"""track.read_pr and track.sweep: what the engine reads of a Full access run's pull request and sessions."""
import json

import pytest

from muster import cleanup, config, core, decisions, multiplexers, runs, status, track

NOW = 1_000_000.0
CARD = "t_fa1"


class Gh:
    def __init__(self, prs=None, fail=False):
        self.prs, self.fail, self.calls = prs or [], fail, 0

    def __call__(self, argv, env=None, **kw):
        if argv[:3] != ["gh", "pr", "list"]:
            raise AssertionError(argv)
        self.calls += 1
        if self.fail:
            raise core.CommandError("gh pr list: exit 1\nHTTP 502")
        assert argv[argv.index("--head") + 1] == "feat/x" and argv[argv.index("-R") + 1] == "o/r"
        return json.dumps(self.prs)


def pull(number, state="OPEN", **fields):
    return {"number": number, "url": f"https://github.com/o/r/pull/{number}", "state": state, "isDraft": False,
            "headRefOid": f"h{number}", "headRefName": "feat/x", "baseRefName": "main", "isCrossRepository": False,
            "body": "", **fields}


@pytest.fixture
def home(standalone_home, tmp_path, monkeypatch, board_wire):
    config.load_file()
    monkeypatch.setattr(core, "kanban", board_wire)  # the board on files: Gh holds none
    monkeypatch.setattr(decisions, "ASK_GITHUB", True)
    return tmp_path


def make(card, wt, branch="feat/x", **fields):
    core.save_json(runs.run_dir(card) / "run.json", {
        "card": card, "repo": "o/r", "branch": branch, "base": "main", "kind": track.KIND, "worktree": str(wt),
        "launch": {"clone": "/c", "branch": branch, "base": "main", "path": str(wt)}, **fields})
    track.session_dir(card).mkdir(parents=True, exist_ok=True)
    return runs.load(card)


def saved_pr(card=CARD):
    return json.loads((runs.run_dir(card) / "pr.json").read_text())


def session(name, state="working", age=1000, address=None, card=CARD):
    core.save_json(track.session_dir(card) / f"{name}.json", {
        "state": state, "at": NOW - age, "agent": "claude", "address": address, "ask": None, "gone": False})


def card_on_board(name="x"):
    return json.loads(core.kanban("create", "--body", "b", "--json", "--", name))["id"]


@pytest.fixture
def run(home, monkeypatch):
    return make(CARD, home)


def test_no_pull_request(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh())
    assert track.read_pr(run, NOW) == ({"at": NOW, "state": "none"}, 1)
    assert saved_pr() == {"at": NOW, "state": "none"}


def test_draft_counts_tasks(run, monkeypatch):
    gh = Gh([pull(4, isDraft=True, body="- [x] T1\n- [ ] T2\ntext")])
    monkeypatch.setattr(core, "run", gh)
    assert track.read_pr(run, NOW)[0] == {"at": NOW, "state": "draft", "number": 4, "url": "https://github.com/o/r/pull/4",
                                         "head": "h4", "done": 1, "total": 2}


@pytest.mark.parametrize("prs,state,number", [
    ([pull(3)], "ready", 3), ([pull(3, "MERGED")], "merged", 3), ([pull(3, "CLOSED")], "closed", 3),
    ([pull(5, "MERGED"), pull(3), pull(6, "CLOSED")], "ready", 3),
    ([pull(5, "MERGED"), pull(6, "CLOSED")], "merged", 5), ([pull(3, "MERGED"), pull(7, "CLOSED")], "merged", 3),
    ([pull(2, "CLOSED"), pull(6, "CLOSED")], "closed", 6),
    ([pull(3, isCrossRepository=True), pull(4, baseRefName="dev"), pull(5, headRefName="feat/y")], "none", None)])
def test_which_pull_request_counts(run, monkeypatch, prs, state, number):
    monkeypatch.setattr(core, "run", Gh(prs))
    got = track.read_pr(run, NOW)[0]
    assert (got["state"], got.get("number")) == (state, number)


def test_a_fresh_reading_asks_nothing_unless_forced(run, monkeypatch):
    gh = Gh([pull(3)])
    monkeypatch.setattr(core, "run", gh)
    track.read_pr(run, NOW)
    assert track.read_pr(run, NOW + 100)[1] == 0 and gh.calls == 1
    assert track.read_pr(run, NOW + 100, force=True)[1] == 1 and gh.calls == 2
    assert track.read_pr(run, NOW + 100 + decisions.CHECKS_OLD)[1] == 1


def test_a_young_merged_reading_is_not_read_again(run, monkeypatch):
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    track.read_pr(run, NOW)
    assert track.read_pr(run, NOW + 100) == (saved_pr(), 0) and gh.calls == 1


def test_an_old_merged_reading_is_not_read_once_the_worktree_is_gone(home, monkeypatch):
    run = make(CARD, home / "gone")
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    track.read_pr(run, NOW)
    assert track.read_pr(run, NOW + decisions.CHECKS_OLD) == (saved_pr(), 0) and gh.calls == 1


def test_an_old_merged_reading_sees_a_new_pull_request(run, monkeypatch):
    gh = Gh([pull(3, "MERGED")])
    monkeypatch.setattr(core, "run", gh)
    assert track.read_pr(run, NOW)[0]["state"] == "merged"
    gh.prs = [pull(3, "MERGED"), pull(7, isDraft=True)]
    got, asked = track.read_pr(run, NOW + decisions.CHECKS_OLD)
    assert (got["state"], got["number"], asked) == ("draft", 7, 1) and gh.calls == 2


@pytest.mark.parametrize("worktree", ["", None])
def test_a_run_with_no_worktree_is_archived(home, monkeypatch, worktree):
    card = card_on_board()
    make(card, home, worktree=worktree)
    core.save_json(runs.run_dir(card) / "run.json", {**runs.load(card), "worktree": worktree})
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    assert runs.load(card)["retired"]["reason"] == "worktree gone"


def test_no_github_answers_from_the_file(run, monkeypatch):
    gh = Gh([pull(3)])
    monkeypatch.setattr(core, "run", gh)
    monkeypatch.setattr(decisions, "ASK_GITHUB", False)
    assert track.read_pr(run, NOW) == ({"state": "none"}, 0) and gh.calls == 0


def test_a_failed_read_keeps_the_old_reading(run, monkeypatch):
    monkeypatch.setattr(core, "run", Gh([pull(3)]))
    track.read_pr(run, NOW)
    gh = Gh(fail=True)
    monkeypatch.setattr(core, "run", gh)
    got, asked = track.read_pr(run, NOW + 500)
    assert asked == 1 and got["state"] == "ready" and saved_pr()["tried"] == NOW + 500
    assert track.read_pr(run, NOW + 600)[1] == 0 and gh.calls == 1


class Mux:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.calls = answer, fail, []

    def agent(self, pane):
        self.calls.append(pane)
        if self.fail:
            raise core.CommandError("orca: no")
        return self.answer


def sweep_with(monkeypatch, mux):
    monkeypatch.setattr(core, "run", Gh())
    monkeypatch.setattr(multiplexers, "get", lambda name: mux)
    monkeypatch.setattr(track.launcher, "card_status", lambda card: "ready")
    track.sweep(NOW)


ADDRESS = {"multiplexer": "herdr-core", "pane": "t1"}


@pytest.mark.parametrize("state", ["working", "asking"])
def test_a_quiet_session_whose_agent_is_gone_is_marked(run, monkeypatch, state):
    session("a", state, 900, ADDRESS)
    mux = Mux(None)
    sweep_with(monkeypatch, mux)
    assert mux.calls == ["t1"] and track.sessions(CARD)[0]["gone"] is True


def test_sessions_that_stay(run, monkeypatch):
    session("a", "working", 900, ADDRESS)
    sweep_with(monkeypatch, Mux({"agent": "claude"}))
    assert track.sessions(CARD)[0]["gone"] is False


def test_no_address_or_young_or_error_means_no_change(run, monkeypatch):
    session("a", "working", 5000, None)
    session("b", "working", 899, ADDRESS)
    mux = Mux()
    sweep_with(monkeypatch, mux)
    assert mux.calls == [] and not any(s["gone"] for s in track.sessions(CARD))
    session("c", "working", 5000, ADDRESS)
    sweep_with(monkeypatch, Mux(fail=True))
    assert not any(s["gone"] for s in track.sessions(CARD))


def test_a_run_whose_worktree_is_gone_is_archived(home, monkeypatch):
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    assert runs.load(card)["retired"] == {"reason": "worktree gone", "at": runs.load(card)["retired"]["at"], "archived": True}
    assert launcher_status(card) == "archived"
    assert status.snapshot(NOW)["runs"] == []


def test_a_failed_archive_is_tried_again(home, monkeypatch):
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    real = core.kanban

    def busy(*args, **kw):
        if args[0] == "archive":
            raise core.CommandError("board busy")
        return real(*args, **kw)

    monkeypatch.setattr(core, "kanban", busy)
    track.sweep(NOW)
    assert launcher_status(card) != "archived" and not runs.load(card)["retired"].get("archived")
    monkeypatch.setattr(core, "kanban", real)
    track.sweep(NOW)
    assert launcher_status(card) == "archived" and runs.load(card)["retired"]["archived"] is True


def launcher_status(card):
    return track.launcher.card_status(card)


def test_one_broken_run_does_not_stop_the_next(home, monkeypatch):
    (runs.run_dir("t_bad")).mkdir(parents=True)
    (runs.run_dir("t_bad") / "run.json").write_text("{")
    make("t_bad2", home / "nowhere", branch=None)
    card = card_on_board()
    make(card, home / "nowhere")
    monkeypatch.setattr(core, "run", Gh())
    track.sweep(NOW)
    assert launcher_status(card) == "archived"


def test_status_asks_github_at_most_once_for_everything(home, monkeypatch):
    for card in ("t_a", "t_b"):
        make(card, home)
    gh = Gh([pull(3)])
    monkeypatch.setattr(core, "run", gh)
    monkeypatch.setattr(multiplexers, "get", lambda name: pytest.fail("status asks no multiplexer"))
    track.fill(NOW, decisions.CHECKS_MOST)
    assert gh.calls == 1
    track.fill(NOW, 0)
    assert gh.calls == 1
    status.snapshot(NOW + 1000)
    assert gh.calls == 2


@pytest.mark.parametrize("standalone", [True, False])
def test_flush_runs_the_track_sweep(standalone_home, monkeypatch, standalone):
    config.load_file()
    monkeypatch.setattr(config, "standalone", standalone)
    seen = []
    monkeypatch.setattr(track, "sweep", lambda: seen.append(1))
    runs.flush()
    assert seen == [1]


def test_cleanup_leaves_a_full_access_run(home, monkeypatch):
    wt = home / "wt"
    wt.mkdir()
    make(CARD, wt)
    cleanup.run_once(dry=False)
    assert wt.is_dir() and (runs.run_dir(CARD) / "run.json").is_file() and "retired" not in runs.load(CARD)
