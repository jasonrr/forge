import copy
import json
import os
import shutil
import subprocess
import tempfile
import zlib
from pathlib import Path

import pytest

import muster.multiplexers.orca as orca
from muster import config

# A muster pane sets MUSTER_PANE and a relay sets MUSTER_RELAY; with either, muster decisions answer refuses an agent:
# the suite hung (pane) or failed (relay) when an agent ran pytest directly. scripts/test-engine.sh removes both too.
os.environ.pop("MUSTER_PANE", None)
os.environ.pop("MUSTER_RELAY", None)
os.environ.pop("FORGE_NEVER_ASK", None)  # a never-ask relay's own session; scripts/test-engine.sh removes it too


REPO_NAMES = ("radicalcandorai", "radicalcandorwebsite", "RC-Data-Tools", "hermes-rc-engineering-intake")


def shard_key(item):
    """What one CI part keeps together: a module with an xdist_group mark (its end check reads what all of its tests
    saw), else the one test."""
    group = item.get_closest_marker("xdist_group")
    return group.args[0] if group else item.nodeid.split("@")[0]  # xdist adds @<group> to a node id on a worker


def pytest_addoption(parser):
    parser.addoption("--part", help="k/n: run part k of n of the suite")


def pytest_collection_modifyitems(config, items):
    """--part k/n runs part k of n of the suite. CI (.github/workflows/ci.yml) runs each part as its own job, on its
    own machine, so the suite takes the time of one part. It is an option and not an environment variable, which a
    test that starts pytest itself would pass on. tests/test_shard.py holds that the parts are the whole suite, each
    test once."""
    items.sort(key=lambda i: not i.get_closest_marker("xdist_group"))  # a grouped module runs on one worker, one test
    part = config.getoption("--part")  # after the other: started first, it does not run on alone at the end
    if not part:
        return
    try:
        k, n = (int(x) for x in part.split("/"))
    except ValueError:
        k = n = 0
    if not 1 <= k <= n:
        raise pytest.UsageError(f"--part {part}: want k/n with 1 <= k <= n")
    drop = [i for i in items if zlib.crc32(shard_key(i).encode()) % n != k - 1]
    if drop:
        config.hook.pytest_deselected(items=drop)
        gone = set(map(id, drop))
        items[:] = [i for i in items if id(i) not in gone]



@pytest.fixture(scope="session")
def clone_template(tmp_path_factory):
    """The empty clones, made once: a git init per name per test was about 125 s of a full run."""
    root = tmp_path_factory.mktemp("clone-template")
    for name in REPO_NAMES:
        subprocess.run(["git", "init", "-q", str(root / name)], check=True)
        # The sample hooks were 56 of a test's ~80 files; pytest deletes old runs' files at start-up. The folder stays:
        # test_roles_live plants a hook in it.
        for sample in (root / name / ".git" / "hooks").glob("*.sample"):
            sample.unlink()
    return root


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch, clone_template):
    """No test touches the real lock, the real muster home, a real gh config or a real clone."""
    home = tmp_path / "muster-home"
    home.mkdir()
    monkeypatch.setenv("MUSTER_HOME", str(home))
    monkeypatch.setattr(config, "muster_bin", lambda: "/bin/muster")  # no test names or runs the machine's own muster
    # prepare_env() rewrites PATH; setenv first so pytest restores it afterwards.
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    bot = tmp_path / "gh-bot"
    bot.mkdir()
    (bot / "hosts.yml").write_text("github.com:\n  user: candor-code-factory\n")
    shutil.copytree(clone_template, tmp_path / "clones")
    repos = [f"Radical-Candor-LLC/{name}={tmp_path / 'clones' / name}" for name in REPO_NAMES]
    # Every test starts from the default settings: a test that assigns into config.settings (deploy_branch, release_rule)
    # would otherwise leak into the next test on the same worker, and the order of tests decides what fails.
    for key, value in copy.deepcopy(config.DEFAULTS).items():
        monkeypatch.setitem(config.settings, key, value)
    for key, value in {
        "approver_login": "jasonrr", "approver_id": 108170, "repos": repos,
        "gh_config_dir": str(bot), "worktrees": str(tmp_path / "worktrees"),
    }.items():
        monkeypatch.setitem(config.settings, key, value)
    monkeypatch.setattr(orca, "ROOT", str(tmp_path / "orca-workspaces"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))  # never the operator's ~/.codex (codex.mcp_ids)
    # A mistake here would write test records into the machine's live runs, under ~/.muster/data
    assert config.home().is_relative_to(tmp_path) and config.data_dir().is_relative_to(tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def socket_base(monkeypatch):
    """A relay's sockets go to /tmp, whatever TMPDIR says; a test must leave nothing there. The folder is short: a
    socket path is at most 104 bytes on macOS."""
    from muster import relay

    try:
        base = Path(tempfile.mkdtemp(prefix="m", dir="/tmp"))  # not TMPDIR: macOS's own is too long for a Codex socket
    except PermissionError:  # a sandbox: its tests that bind a socket skip
        base = Path(tempfile.mkdtemp(prefix="m"))
    monkeypatch.setattr(relay, "SOCKET_BASE", base)
    yield base
    shutil.rmtree(base, ignore_errors=True)


@pytest.fixture(autouse=True)
def asks_at_once(monkeypatch):
    """The pipeline tests read the question a stop asks. A stop whose pipeline.STOPS row is `once` asks only on its
    second failure, so they run with no one retry: test_pipeline_no_waits.py puts it back."""
    from muster import pipeline

    monkeypatch.setattr(pipeline, "ONCE", False)


@pytest.fixture(autouse=True)
def inbox_stand_in(monkeypatch):
    """A fake world's agent reads its inbox (tests/fake_inbox.py), and a new agent that opens none is given up on at once."""
    from muster import launcher
    from tests import fake_inbox

    fake_inbox.install(monkeypatch)
    monkeypatch.setattr(launcher, "INBOX_WAIT", 1)


@pytest.fixture(autouse=True)
def herdr_stand_in(monkeypatch):
    """herdr's socket call (multiplexers.herdr.api) goes to the test's core.run, where a fake world answers it, and
    herdr's waits take no time (tests/fake_herdr.py)."""
    from tests import fake_herdr

    fake_herdr.install(monkeypatch)


@pytest.fixture(autouse=True)
def flush_once(monkeypatch):
    """`muster flush` flushes again after runs.AGAIN seconds: not in a test."""
    from muster import runs

    monkeypatch.setattr(runs, "AGAIN", 0)


NO_LOOK = {  # tests (node id) or modules whose records the look cannot read
    # write a decision request with no id, as an owner cleanup must respect; the look's read of the run's requests raises
    "tests/test_cleanup.py::test_an_untapped_design_review_or_a_retrying_wake_does_not_hold_an_archived_run",
    "tests/test_cleanup.py::test_a_vanished_run_is_kept_on_any_owner_or_unknown_evidence[decision]",
    # write a run.json that cannot be read, which a cleanup pass must report; the look's read of the run raises
    "tests/test_cleanup.py::test_an_unreadable_record_keeps_the_run_and_the_pass_goes_on[{oops]",
    "tests/test_cleanup.py::test_an_unreadable_record_keeps_the_run_and_the_pass_goes_on[[]]",
}


@pytest.fixture(autouse=True)
def no_checks_on_status(monkeypatch):
    """No test reads a pull request's checks from GitHub by accident: read_checks answers from the saved reading
    only. A test of the read itself sets decisions.ASK_GITHUB back to True and fakes decisions.view."""
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", False)


@pytest.fixture(autouse=True)
def state_problems(monkeypatch, request):
    """No test is told a problem by the state sweep: what it would tell lands in the list this yields."""
    from muster import states

    told = []
    monkeypatch.setattr(states, "SETTLE", 0)
    monkeypatch.setattr(states, "notify", lambda card, run, state, problem, facts, age: told.append(
        (card, state, problem, facts)))

    errors = []
    real = states.sweep

    def sweep(*a, **k):
        try:
            return real(*a, **k)
        except Exception as e:
            errors.append(e)
            raise

    monkeypatch.setattr(states, "sweep", sweep)
    stateless = []  # Sandboxed runs the look met with no stored state
    differs = []  # (card, stored, facts): the records do not fit the stored state, with no move
    looks = []  # (card, None, "look-error", {"error": ...}): the look itself raised

    if request.module.__name__ not in NO_LOOK and request.node.nodeid not in NO_LOOK:
        import time

        from muster import adhoc, cleanup, decisions, pipeline, release, runs

        def every_run(*a, **k):
            """A pass over every run (the release pass, cleanup): each run folder is looked at."""
            return [d.name for d in runs.runs_dir().iterdir() if d.is_dir()] if runs.runs_dir().is_dir() else []

        def request_card(rid, *a, **k):
            try:
                return [decisions.load(rid)["run_card"]]
            except (OSError, ValueError, KeyError, TypeError):
                return []

        def look(real, cards=lambda run, *a, **k: [run["card"]]):
            """real, then a look at each card cards(*args) names: records that do not fit the stored state are kept for
            the check after the test."""
            def wrapped(*a, **k):
                try:
                    found = cards(*a, **k)  # before: a request read now is still in decisions/
                except Exception as e:
                    found = []
                    looks.append((None, None, "look-error", {"error": repr(e)}))
                try:
                    return real(*a, **k)
                finally:
                    for card in found:
                        try:
                            see(card)
                        except Exception as e:
                            looks.append((card, None, "look-error", {"error": repr(e)}))
            wrapped.__wrapped__ = real
            return wrapped

        def see(card):
            try:
                record = runs.load(card)
            except (OSError, ValueError):
                record = {}
            if ((record.get("role") or record.get("pipeline")) and not (record.get("retired") or {}).get("archived")
                    and not isinstance(record.get("state"), dict)
                    and not any(p["kind"] == "unread" for p in record.get("problems") or [])):  # told: the human names it
                stateless.append(card)
            if (states.stored(card) or {}).get("next"):
                return  # a move cut off: its records are half written until the next flush finishes it
            got = states.check(card, time.time(), None, confirm=False)
            if got is None or not got[3] or got[0] is None:
                return  # not covered, an orphan, or no stored state
            if not runs.pending(card) and states.placed(got[0], got[3])[1] == "differs":
                differs.append((card, got[0], got[3]))  # placed() directly: SETTLE must not hide it
            if got[0] in states.BLOCKED and not states.blocked(card):
                differs.append((card, got[0], {"blocked": None}))  # the move to this state must block the run (set_blocked)

        monkeypatch.setattr(pipeline, "advance", look(pipeline.advance))
        monkeypatch.setattr(adhoc, "reconcile", look(adhoc.reconcile))
        monkeypatch.setattr(adhoc, "recover", look(adhoc.recover, lambda card, *a, **k: [card]))
        monkeypatch.setattr(decisions, "recommend", look(decisions.recommend, lambda args: [args.run_card]))
        monkeypatch.setattr(decisions, "execute", look(decisions.execute, request_card))
        # The release pass: each of its passes, in release.PASSES (which tick runs) and as the module's own name, the same
        # wrapped function in both, so PASSES still holds release.deploys
        passes = [look(f, every_run) for f in release.PASSES]
        for f in passes:
            monkeypatch.setattr(release, f.__wrapped__.__name__, f)
        monkeypatch.setattr(release, "PASSES", passes)
        monkeypatch.setattr(cleanup, "run_once", look(cleanup.run_once, every_run))
        # The hook path: a pane's hook (adhoc.hook) and the drain of what it saved (runs.drain, which the hook and the
        # flush call), where a revision finishes, asks, or goes on after the human's answer (adhoc.deliver)
        monkeypatch.setattr(adhoc, "hook", look(adhoc.hook, lambda args: [args.card]))
        monkeypatch.setattr(runs, "drain", look(runs.drain, lambda card, *a, **k: [card]))
    yield told
    if stateless:
        pytest.fail(f"{request.node.nodeid}: the Sandboxed run {stateless[0]} has no stored state; give its fixture one "
                    "with tests/stored.py put(card, name)")
    if looks:
        pytest.fail(f"the state look raised in this test: {looks[0][3]['error']}; add the test to NO_LOOK in "
                    "conftest.py with the reason")
    if errors:
        pytest.fail(f"the state sweep raised in this test: {errors[0]!r}; fix the test's records")
    from tests import state_known

    nodeid = request.node.nodeid
    differs += [(t[0], t[1], t[3]) for t in told if t[2] == "differs"]  # what the sweep told
    if nodeid in state_known.DIFFERS_ARTIFICIAL:
        if not differs:
            pytest.fail(f"{nodeid} no longer differs: remove it from tests/state_known.py")
    elif differs:
        c, s, f = differs[0]
        pytest.fail(f"{nodeid}: stored {s} but the records do not fit it, card {c}, facts {f}: a step changed the "
                    "records with no states.move; add the move in the step")
    orphans = [t for t in told if t[2] == "orphan"]
    if orphans and nodeid not in state_known.ARTIFICIAL:
        pytest.fail(f"{nodeid} ends with a pipeline.json and no run.json, card {orphans[0][0]}: add this test to "
                    "ARTIFICIAL with the reason (tests/state_known.py)")


@pytest.fixture
def standalone_home(sandbox, monkeypatch):
    """A MUSTER_HOME whose config.toml holds the sandbox settings, for load_file or cli.standalone() to read."""
    home = sandbox / "muster-home"
    monkeypatch.setenv("MUSTER_HOME", str(home))
    monkeypatch.setattr(config, "settings", dict(config.settings))
    monkeypatch.setattr(config, "muster_bin", lambda: "/bin/muster")  # under pytest sys.argv[0] sits in .hermes
    keys = ("repos", "worktrees", "gh_config_dir", "approver_login", "approver_id")
    (home / "config.toml").write_text("".join(f"{k} = {json.dumps(config.settings[k])}\n" for k in keys))
    return home


@pytest.fixture
def whole_module(request):
    """For a check at the end of a module that reads what the module's tests saw (SEEN): skip it unless this process
    ran the whole module. Under pytest-xdist that holds only with --dist loadgroup, as the module's xdist_group mark
    keeps it on one worker. A worker's own config carries the effective --dist — command line, PYTEST_ADDOPTS or
    ini addopts — as xdist's loadgroup flag; the main command line alone misses the last two."""
    config = request.config
    if hasattr(config, "workerinput") and not getattr(config.option, "loadgroup", False):
        pytest.skip("SEEN is per process; run with --dist loadgroup or -n 0")
