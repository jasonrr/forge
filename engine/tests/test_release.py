"""release: the repo's merge rule, read by code from the reviewer's saved verdict, GitHub's file list and checks."""

import json

import pytest

import muster.config as config
import muster.core as core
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
