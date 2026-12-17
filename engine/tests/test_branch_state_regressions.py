from concurrent.futures import ThreadPoolExecutor

import pytest

from muster import bridge, cleanup, cli, config, core, decisions, pipeline, progress, release, runs, states, status
from tests.test_bridge import ASK, LINK
from tests.test_cleanup import cleanup_state, resolvable, world  # noqa: F401 - fixtures
from tests.test_conflicts import CARD, ready_to_land, tip, w  # noqa: F401 - fixture
from tests.test_release import (  # noqa: F401 - fixtures
    answer,
    deploy,
    deploy_run,
    deploying,
    finished,
    gh,
    home,
    merged_and_asked,
    patches,
    released,
    shipped,
)
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import board, clone  # noqa: F401 - fixtures


def test_conflict_landing_leaves_held_parent_alone(w):
    child = ready_to_land(w)
    before = tip(w)
    states.problem(CARD, "differs", "Confirmed mismatch")
    pipeline.advance(runs.load(child["card"]))
    assert states.held(CARD)
    assert tip(w) == before
    assert not runs.load(CARD).get("review_due")


def test_hold_after_release_journal_save_prevents_branch_move(shipped, monkeypatch):
    rid = merged_and_asked(shipped, "t_1", 7)
    answer(rid, release.NOW)
    save = release.save

    def persist(rec):
        save(rec)
        if rec.get("moving") and not states.held("t_1"):
            states.problem("t_1", "differs", "Confirmed while persisting release intent")

    monkeypatch.setattr(release, "save", persist)
    release.releases()
    assert states.held("t_1")
    assert not patches(shipped)
    assert release.load("o/r")["moving"]["sha"] == "c7"
    assert shipped.branches["production"][-1] != "c7"


def test_native_hook_delivers_a_human_answer_during_hold(tmp_path, monkeypatch, capsys):
    card = LINK["card"]
    core.save_json(runs.run_dir(card) / "run.json", {
        "role": "coder", "state": {"name": "working"}, "problems": []})
    states.problem(card, "differs", "Confirmed mismatch")
    assert states.held(card)
    monkeypatch.setattr(bridge.signal, "signal", lambda *_: None)
    monkeypatch.setattr(bridge, "poll", lambda *_: None)
    bridge.wait(tmp_path, LINK, ASK)
    [req] = decisions.open_requests()
    (config.home() / "config.toml").touch()
    assert cli.standalone(["decisions", "answer", req["id"], "--choice", "pg"]) == 0
    capsys.readouterr()
    req = decisions.load(req["id"])
    bridge.deliver(req, ASK["tool_input"])
    assert '"behavior": "allow"' in capsys.readouterr().out
    assert decisions.load(req["id"])["status"] == "done"
    assert states.held(card)


def test_hold_during_deploy_read_defers_failure(deploying, released, monkeypatch):
    released()
    deploying.runs["c7"] = [deploy_run(conclusion="failure")]
    real = core.run

    def run(argv, **kwargs):
        answer = real(argv, **kwargs)
        if argv[:3] == ["gh", "run", "list"]:
            states.problem("t_7", "differs", "Confirmed while the deploy read was in flight")
        return answer

    monkeypatch.setattr(core, "run", run)
    release.deploys()
    assert states.held("t_7")
    assert deploy()["state"] != "failed"
    assert release.of("t_7")["state"] != "not-live"
    assert states.name_of("t_7") == "releasing"


def test_hold_during_cleanup_read_defers_resolution(world, monkeypatch):
    resolvable(world)
    rid = decisions.create("build", "t_1")["id"]
    real = cleanup.pull_requests

    def prs(*args, **kwargs):
        result = real(*args, **kwargs)
        states.problem("t_1", "differs", "Confirmed while cleanup read the pull request")
        return result

    monkeypatch.setattr(cleanup, "pull_requests", prs)
    cleanup.resolve(False)
    assert states.held("t_1")
    assert progress.resolved_at("t_1") is None
    assert decisions.load(rid)["status"] == "open"


def test_unenrolled_carrier_hold_at_branch_update(shipped, monkeypatch):
    finished(shipped, "t_6", 6, "Change 6")
    shipped.merge(6, "Change 6")
    rid = merged_and_asked(shipped, "t_7", 7)
    # Delay the carrier's enrollment, as if its merge had yet to be observed by muster.
    record = release.load("o/r")
    record["changes"] = [c for c in record["changes"] if c["card"] != "t_6"]
    release.save(record)
    answer(rid, release.NOW)
    real_records = status.records

    def records(*args, **kwargs):
        for row in real_records(*args, **kwargs):
            yield row
            if row[0] == "t_6" and (release.load("o/r").get("moving") or {}).get("sha") == "c7":
                with ThreadPoolExecutor(max_workers=1) as other:
                    other.submit(states.problem, "t_6", "differs", "competing observer confirmed the mismatch").result()
    monkeypatch.setattr(status, "records", records)
    assert shipped.branches["production"][-1] != "c7"

    with pytest.raises(release.Held):
        release.advance("o/r", release.load("o/r"), "c7")
    assert states.held("t_6")
    assert shipped.branches["production"][-1] != "c7"


@pytest.mark.parametrize("held_during_read", [False, True])
@pytest.mark.parametrize("whole_pass", [False, True])
def test_unreadable_unenrolled_candidate_only_blocks_when_held(shipped, monkeypatch, held_during_read, whole_pass):
    if whole_pass:
        rid = merged_and_asked(shipped, "t_7", 7)
        answer(rid, release.NOW)
    else:
        shipped.merge(7, "Change 7")
    finished(shipped, "t_1", 91)
    rec = release.load("o/r")
    assert not states.held("t_1")
    assert not any(change["card"] == "t_1" for change in rec["changes"])
    rec.update(branch="production", base="main")
    real = core.run

    def command(argv, **kw):
        if argv[:4] == ["gh", "pr", "view", "https://github.com/o/r/pull/91"]:
            if held_during_read:
                states.problem("t_1", "differs", "mismatch confirmed during an unreadable pull request")
            raise core.CommandError("unrelated pull request unavailable")
        return real(argv, **kw)

    monkeypatch.setattr(core, "run", command)
    if whole_pass:
        release.releases()
        assert shipped.branches["production"][-1] == ("c0" if held_during_read else "c7")
    elif held_during_read:
        with pytest.raises(release.Held):
            release.advance("o/r", rec, "c7")
        assert shipped.branches["production"] == ["c0"]
    else:
        release.advance("o/r", rec, "c7")
        assert shipped.branches["production"][-1] == "c7"


@pytest.mark.parametrize("held", [False, True])
def test_unreadable_enrolled_ancestry_only_blocks_when_held(shipped, monkeypatch, held):
    finished(shipped, "t_1", 91)
    shipped.merge(7, "Change 7")
    rec = release.load("o/r")
    rec.update(branch="production", base="main")
    rec["changes"] = [{"card": "t_1", "sha": "c91", "state": "merged"}]
    if held:
        states.problem("t_1", "differs", "mismatch before unreadable ancestry")
    real = core.run
    unreadable = []

    def command(argv, **kw):
        if argv[:2] == ["gh", "api"] and argv[-1].split("?")[0] == "repos/o/r/compare/c7...c91":
            unreadable.append(argv[-1])
            raise core.CommandError("unrelated ancestry unavailable")
        return real(argv, **kw)

    monkeypatch.setattr(core, "run", command)
    if held:
        with pytest.raises(release.Held):
            release.advance("o/r", rec, "c7")
        assert shipped.branches["production"] == ["c0"]
    else:
        release.advance("o/r", rec, "c7")
        assert shipped.branches["production"][-1] == "c7"
    assert unreadable
