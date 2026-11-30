"""release: the repo's merge rule, read by code from the reviewer's saved verdict, GitHub's file list and checks."""

import json
import os
import time

import pytest

import muster.config as config
import muster.core as core
import muster.decisions as decisions
import muster.pipeline as pipeline
import muster.release as release
import muster.runs as runs

URL = "https://github.com/o/r/pull/7"
HEAD = "a" * 40
RUN = {"repo": "o/r", "card": "t_1", "branch": "feat/x", "base": "main"}


@pytest.fixture
def home(standalone_home):
    config.load_file()
    config.settings.update(repos=["o/r"], approver_login="me", approver_id=7)
    return standalone_home


class FakeGh:
    def __init__(self):
        self.calls, self.prs, self.files, self.count = [], {}, {}, {}

    def __call__(self, argv, env=None, **_):
        self.calls.append((argv, env))
        if argv[:3] == ["gh", "pr", "view"] and argv[3] in self.prs:
            fields = argv[argv.index("--json") + 1].split(",")
            return json.dumps({k: v for k, v in self.prs[argv[3]].items() if k in fields})
        if argv[:2] == ["gh", "api"]:
            path = argv[-1]
            for n in self.files:
                if path == f"repos/o/r/pulls/{n}/files?per_page=100":
                    return json.dumps([self.files[n]])
                if path == f"repos/o/r/pulls/{n}":
                    return json.dumps({"changed_files": self.count.get(n, len(self.files[n]))})
        raise AssertionError(argv)


@pytest.fixture
def gh(home, monkeypatch):
    fake = FakeGh()
    monkeypatch.setattr(core, "run", fake)
    return fake


def pipeline_run(card="t_1", verdict=None):
    path = runs.run_dir(card) / "run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"card": card, "repo": "o/r", "branch": "feat/x", "base": "main", "pipeline": True,
                                "title": "X", "launch": {"path": "/w", "pane": "p"}}))
    pipeline.save(card, {**pipeline.new_state([]), "verdict": verdict})


def test_inside_takes_a_file_or_a_folder_and_nothing_else():
    assert release.inside("src/a.py", ["src/"])
    assert release.inside("README.md", ["README.md"])
    assert not release.inside("srcx/a.py", ["src/"])
    assert not release.inside("README.md.bak", ["README.md"])
    assert not release.inside("a.py", [])


def run_check(**kw):
    return {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS", **kw}


@pytest.mark.parametrize("state, rollup, word, why", [
    ("CLEAN", [run_check()], "green", None),
    ("HAS_HOOKS", [], "green", None),
    ("CLEAN", [run_check(status="IN_PROGRESS", conclusion=None)], "wait", ...),
    ("BLOCKED", [], "wait", ...),
    ("UNKNOWN", [], "wait", ...),
    ("CLEAN", [run_check(conclusion="FAILURE")], "no", "the check ci did not pass"),
    ("CLEAN", [{"context": "s", "state": "SUCCESS"}], "green", None),
    ("CLEAN", [{"context": "s", "state": "PENDING"}], "wait", ...),
    ("CLEAN", [{"context": "s"}], "no", "the check s did not pass"),
    ("UNSTABLE", [run_check()], "wait", ...),
    ("DIRTY", [], "no", "GitHub's merge state is DIRTY"),
    ("BEHIND", [], "no", "GitHub's merge state is BEHIND"),
])
def test_checks_reads_githubs_own_state(state, rollup, word, why):
    got = release.checks({"mergeStateStatus": state, "statusCheckRollup": rollup})
    assert got[0] == word
    if why is not ...:
        assert got[1] == why
    else:
        assert got[1]


def test_changed_lists_every_path_and_refuses_a_short_list(gh):
    gh.files[7] = [{"filename": "src/b.py", "previous_filename": "tools/b.py"}, {"filename": "src/a.py"}]
    assert release.changed("o/r", 7) == ["src/b.py", "tools/b.py", "src/a.py"]
    assert ["gh", "api", "--paginate", "--slurp", "repos/o/r/pulls/7/files?per_page=100"] == gh.calls[0][0]
    gh.count[7] = 3
    assert release.changed("o/r", 7) is None


def test_the_rule_is_not_read_for_a_repo_that_asks(gh):
    assert release.merge_rule(RUN, URL, HEAD) == (None, None)
    assert gh.calls == []


@pytest.fixture
def ready(gh):
    config.settings.update(merge_rule=["o/r=by-itself"], merge_paths=["o/r=src/"])
    pipeline_run(verdict={"head": HEAD, "clean": True})
    gh.files[7] = [{"filename": "src/a.py"}]
    gh.prs[URL] = {"mergeStateStatus": "CLEAN", "statusCheckRollup": []}
    return gh


def test_the_rule_holds_only_when_all_conditions_do(ready, monkeypatch):
    monkeypatch.setenv("GH_CONFIG_DIR", "/bot")
    assert release.merge_rule(RUN, URL, HEAD) == ("merge", None)
    [env] = [e for argv, e in ready.calls if argv[:3] == ["gh", "pr", "view"]]
    assert env is not None and "GH_CONFIG_DIR" not in env


def asks(why):
    word, reason = release.merge_rule(RUN, URL, HEAD)
    assert word == "ask" and why in reason


def test_no_run_json_asks(ready):
    (runs.run_dir("t_1") / "run.json").unlink()
    asks("no reviewer checked this work")


def test_an_unclean_verdict_asks(ready):
    pipeline_run(verdict={"head": HEAD, "clean": False})
    asks("found something to fix")


def test_a_moved_head_asks(ready):
    pipeline_run(verdict={"head": "b" * 40, "clean": True})
    asks("changed after the branch review")


def test_a_path_outside_asks(ready):
    ready.files[7].append({"filename": ".github/workflows/deploy.yml"})
    asks(".github/workflows/deploy.yml is outside the paths this repo lists")


def test_a_short_file_list_asks(ready):
    ready.count[7] = 9
    asks("did not list every changed file")


def test_a_failed_check_asks(ready):
    ready.prs[URL]["statusCheckRollup"] = [run_check(conclusion="FAILURE")]
    asks("did not pass")


def test_a_running_check_waits(ready):
    ready.prs[URL]["statusCheckRollup"] = [run_check(status="IN_PROGRESS", conclusion=None)]
    assert release.merge_rule(RUN, URL, HEAD)[0] == "wait"


# -- the pass that acts on the rule (task 3) -------------------------------------------------------------------------


@pytest.fixture
def acts(home, monkeypatch):
    """Recorders for what the pass may do; the run is RUN."""
    calls = {"execute": [], "recover": [], "notice": []}
    monkeypatch.setattr(decisions, "run_of", lambda ledger: dict(RUN))
    monkeypatch.setattr(decisions, "execute", lambda rid, boot="": calls["execute"].append((rid, boot)))
    monkeypatch.setattr(decisions, "recover", lambda req: calls["recover"].append(req["id"]))
    monkeypatch.setattr(release, "notice", lambda *a: calls["notice"].append(a))
    return calls


def waiting(**fields):
    return decisions.create("build", "t_1", run=RUN, pr=URL, head=HEAD, questions=[{"text": "T"}], choices=[["M"]],
                            **{"rule": {"state": "wait", "why": "its checks pass"}, **fields})["id"]


def rules(monkeypatch, *answers):
    left = list(answers)
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head: left.pop(0) if len(left) > 1 else left[0])


def test_a_waiting_request_is_answered_and_merged_when_its_checks_pass(acts, monkeypatch):
    rules(monkeypatch, ("wait", "x"), ("merge", None))
    rid = waiting()
    release.merges()
    assert decisions.load(rid)["status"] == "open" and acts["execute"] == []
    release.merges()
    req = decisions.load(rid)
    assert req["status"] == "answered" and req["answer"] == {"action": "merge", "by": "rule"}
    [(got, boot)] = acts["execute"]
    assert got == rid and boot.startswith("cli:")


def test_a_waiting_request_the_rule_stops_holding_for_keeps_the_tap_and_tells_once(acts, monkeypatch):
    rules(monkeypatch, ("ask", "the check ci did not pass"))
    rid = waiting()
    release.merges()
    req = decisions.load(rid)
    assert req["status"] == "open" and req["rule"]["state"] == "ask"
    [(ledger, key, title, line)] = acts["notice"]
    assert "was not merged by itself" in line
    release.merges()
    assert len(acts["notice"]) == 1 and acts["execute"] == []


def test_a_request_that_waits_an_hour_asks(acts, monkeypatch):
    rules(monkeypatch, ("wait", "x"))
    rid = waiting()
    decisions.update(rid, created_at=time.time() - 3601)
    release.merges()
    req = decisions.load(rid)
    assert req["status"] == "open"
    assert req["rule"] == {"state": "ask", "why": "its checks did not settle within 60 minutes"}
    assert len(acts["notice"]) == 1


def test_a_dead_pass_is_settled_by_reading_back(acts, monkeypatch):
    rules(monkeypatch, ("merge", None))
    rid = waiting(rule={"state": "merge", "why": None})
    decisions.transition(rid, ("open",), "answered", answer={"action": "merge", "by": "rule"})
    decisions.transition(rid, ("answered",), "executing", executing_boot="cli:999999")
    release.merges()
    assert acts["recover"] == [rid] and acts["execute"] == []


def test_a_tapped_merge_and_a_repo_with_no_rule_are_left_alone(acts, monkeypatch):
    monkeypatch.setattr(release, "merge_rule", lambda *a: pytest.fail("read the rule"))
    rid = decisions.create("build", "t_1", run=RUN, pr=URL, head=HEAD, questions=[{"text": "T"}], choices=[["M"]])["id"]
    release.merges()
    decisions.transition(rid, ("open",), "answered", answer={"action": "merge"})
    release.merges()
    assert acts == {"execute": [], "recover": [], "notice": []}


def test_one_pass_at_a_time_and_a_failing_step_does_not_stop_the_next(home, monkeypatch):
    ran = []

    def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(release, "PASSES", [broken, lambda: ran.append(os.getpid())])
    assert release.tick() is None
    assert ran == [os.getpid()]
