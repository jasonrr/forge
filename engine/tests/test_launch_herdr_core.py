import shlex

import pytest

import muster.agent_inbox as agent_inbox
import muster.config as config
import muster.core as core
import muster.launcher as launcher
import muster.multiplexers.herdr_core as herdr_core
from tests.fake_herdr_core import HcWorld
from tests.fake_inbox import wire
from tests.test_herdr_core import calls, jump
from tests.test_launch import HOOK, ensure, kind_env, last, new_rec

STEPS = {
    "worktree": lambda argv: argv[:1] == ["git"] and argv[3:5] == ["worktree", "add"],
    "tab": lambda argv: argv[:2] == ["hc", "run"],
    "typing": lambda argv: argv[:2] == ["hc", "send"] and "--wait" not in argv,
    "brief": lambda argv: argv[:2] == ["inbox", "start"],  # Claude takes its brief by its inbox (tests/fake_inbox.py)
}


@pytest.fixture
def w(tmp_path, monkeypatch):
    """test_launch's world fixture on HcWorld, with multiplexer herdr-core."""
    world = HcWorld(tmp_path)

    def run(argv, env=None, timeout=300):
        out = world.handle(argv)
        if out is None:
            raise AssertionError(argv)
        return out
    monkeypatch.setattr(core, "run", run)
    monkeypatch.setattr(herdr_core, "sleep", lambda s: None)
    monkeypatch.setitem(config.settings, "multiplexer", "herdr-core")
    world.clone = tmp_path / "clone"
    world.clone.mkdir()
    world.dir = tmp_path / "launch"
    world.on_submit = lambda text: launcher.prompt_seen(world.dir, {"prompt": text, "session_id": "s1"})
    world.saved = []
    return world


def test_a_fresh_launch_types_claude_then_delivers_the_brief(w):
    rec = new_rec(w)
    assert ensure(w, rec) == "working"
    assert rec["multiplexer"] == "herdr-core"
    assert rec["pane"] == rec["name"]
    assert rec["workspace"] == rec["path"]
    assert "--permission-mode auto --settings" in w.typed[0]
    assert w.submitted == [rec["text"]]


@pytest.mark.parametrize("kind", config.KINDS)
def test_each_kind_is_typed_with_its_env_and_found_anywhere_in_the_foreground(w, monkeypatch, kind):
    w.kind = kind
    wire(w)
    rec = new_rec(w, kind=kind)
    assert ensure(w, rec) == "working"
    adapter = core.adapter(kind)
    assert shlex.split(w.typed[0]) == ["env", "GH_TOKEN=", *kind_env(rec), *adapter.command("opus", HOOK, rec["settings"], cwd=rec["path"])]
    assert w.submitted == [rec["text"]]
    assert w.commands == ([("start", "human", rec["text"])] if kind in agent_inbox.KINDS else [])


def crash_then_recover(w, step):
    w.crash_after = step
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w))
    ensure(w, last(w))
    assert len(calls(w, "hc", "run")) == 1
    assert len(w.typed) == 1
    assert len(w.submitted) == 1


def test_a_crash_after_worktree_recovers_it(w):
    crash_then_recover(w, STEPS["worktree"])


def test_a_crash_after_tab_recovers_it(w):
    crash_then_recover(w, STEPS["tab"])


def test_a_crash_after_typing_recovers_it(w):
    w.hc_late = 3  # recovery meets a Claude still booting
    crash_then_recover(w, STEPS["typing"])


def test_a_crash_after_brief_recovers_it(w):
    crash_then_recover(w, STEPS["brief"])


def test_a_launch_with_no_window_runs_hidden(w, monkeypatch):
    w.window = w.opens = False
    jump(monkeypatch, 0, 31)
    rec = new_rec(w)
    ensure(w, rec)
    assert w.submitted == [rec["text"]]
    assert "herdr.space" not in w.find(rec["name"])["labels"]


def test_a_crash_after_hc_run_with_no_window_then_a_window_gets_a_space(w, monkeypatch):
    w.window = w.opens = False
    jump(monkeypatch, 0, 31)
    w.crash_after = STEPS["tab"]
    with pytest.raises(KeyboardInterrupt):
        ensure(w, new_rec(w))
    w.window = True
    ensure(w, last(w))
    assert len(calls(w, "hc", "run")) == 1
    assert [c for c in calls(w, "hc", "label") if any(a.startswith("herdr.space=") for a in c)]
    assert len(w.submitted) == 1


def test_an_untrusted_checkout_stops_as_readiness(w):
    w.hc_start = "blocked"
    with pytest.raises(launcher.LaunchFailure) as e:
        ensure(w, new_rec(w))
    assert e.value.kind == "readiness"
    assert w.submitted == []


def test_an_existing_branch_with_commits_launches_on_gits_checkout_with_adopt(w):
    w.branches[(str(w.clone), "fix/x")] = "sha_x"
    w.ahead["fix/x"] = 2
    rec = new_rec(w, adopt=True)
    ensure(w, rec)
    adds = [c for c in calls(w, "git") if c[3:5] == ["worktree", "add"]]
    assert len(adds) == 1 and adds[0][5:] == [rec["path"], "fix/x"]
    assert w.submitted == [rec["text"]]


def test_a_core_restart_after_delivery_reads_as_agent_gone(w):
    rec = new_rec(w)
    ensure(w, rec)
    w.hc_restart()
    assert herdr_core.agent(rec["pane"]) is None
    assert herdr_core.pane(rec["pane"]) is not None


def test_a_blocked_prompt_is_not_sent(w):
    w.hc_send = "blocked"
    rec = new_rec(w)
    with pytest.raises(launcher.LaunchFailure) as e:
        ensure(w, rec)
    assert e.value.kind == "readiness"
    assert rec["prompt"]["state"] == "not-sent"
    assert w.submitted == []


def test_an_unproven_prompt_is_resolved_by_the_hook_evidence(w):
    w.hc_send = "not_started"
    rec = new_rec(w)
    assert ensure(w, rec) in ("working", "done")
    assert w.submitted == [rec["text"]]


def test_stop_identity_uses_address_and_process_start_not_status(w, monkeypatch):
    from muster import stopping, track

    monkeypatch.setattr(track, "start_time", lambda pid: f"start-{pid}")
    rec = new_rec(w)
    assert ensure(w, rec) == "working"
    raw = herdr_core.get(rec["pane"])
    proof = rec["identity"]
    assert proof == {"multiplexer": "herdr-core", "pane": raw["address"], "pid": raw["foreground"]["pid"],
                     "started": f"start-{raw['foreground']['pid']}"}
    terminal = w.hc[raw["address"]]
    terminal["status_ms"] = 9999
    assert stopping.same_session(rec, proof) is True
    terminal["status"] = None
    assert stopping.same_session(rec, None) is None  # a live foreground before its first status
    terminal["foreground"]["pid"] += 1
    assert stopping.same_session(rec, proof) is False


@pytest.mark.parametrize("state", sorted(launcher.DELIVERED))
def test_delivered_ensure_does_not_reopen_missing_resources(w, state, monkeypatch):
    rec = new_rec(w)
    rec["prompt"] = {"state": state}
    monkeypatch.setattr(launcher, "take_worktree", lambda *a: pytest.fail("reopened worktree"))
    monkeypatch.setattr(launcher, "take_pane", lambda *a: pytest.fail("reopened pane"))
    assert ensure(w, rec) == state
