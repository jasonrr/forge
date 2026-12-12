import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import muster.multiplexers.orca as orca
from muster import config, core

# Hermes's own launcher puts its checkout root on sys.path; its venv's editable-install map can predate newer
# root modules (hermes_yaml). Appended, so this repo's own packages still win.
# An interpreter without Hermes (this repo's .venv) gets the checkout too, so core.display runs with Hermes's redactor
# (agent.redact) where there is one. A sandboxed run has none, and the tests must pass there too.
_hermes = importlib.util.find_spec("hermes_cli")
_hermes_root = (Path(_hermes.origin).parent.parent if _hermes and _hermes.origin
                else Path(os.environ.get("HERMES_AGENT_DIR") or Path.home() / ".hermes" / "hermes-agent"))
if (_hermes_root / "agent" / "redact.py").is_file() and str(_hermes_root) not in sys.path:
    sys.path.append(str(_hermes_root))

# A muster pane sets MUSTER_PANE, and with it `muster decisions answer` refuses: the suite hung when an agent ran
# pytest directly. scripts/test-engine.sh removes it too.
os.environ.pop("MUSTER_PANE", None)

# A stand-in hermes goes at the END of PATH, so a real hermes earlier on PATH still wins.
os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + str(Path(__file__).parent / "bin")

REPO_NAMES = ("radicalcandorai", "radicalcandorwebsite", "RC-Data-Tools", "hermes-rc-engineering-intake")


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
    """No test touches the real lock, the real hermes home, a real gh config or a real clone."""
    # The launching profile's environment (HERMES_PROFILE, HERMES_KANBAN_DB, ...) would outrank the sandbox home.
    for name in [n for n in os.environ if n.startswith("HERMES_")]:
        monkeypatch.delenv(name)
    hermes = tmp_path / "hermes"
    hermes.mkdir()
    (hermes / ".env").write_text("OTHER=1\nTELEGRAM_HOME_CHANNEL=4242\n")
    monkeypatch.setenv("HERMES_HOME", str(hermes))
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(hermes))
    # prepare_env() rewrites PATH; setenv first so pytest restores it afterwards.
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    bot = tmp_path / "gh-bot"
    bot.mkdir()
    (bot / "hosts.yml").write_text("github.com:\n  user: candor-code-factory\n")
    shutil.copytree(clone_template, tmp_path / "clones")
    repos = [f"Radical-Candor-LLC/{name}={tmp_path / 'clones' / name}" for name in REPO_NAMES]
    for key, value in {
        "approver_login": "jasonrr", "approver_id": 108170, "repos": repos,
        "gh_config_dir": str(bot), "notify_chat_id": "", "worktrees": str(tmp_path / "worktrees"),
    }.items():
        monkeypatch.setitem(config.settings, key, value)
    monkeypatch.setattr(orca, "ROOT", str(tmp_path / "orca-workspaces"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))  # never the operator's ~/.codex (codex.mcp_ids)
    return tmp_path


@pytest.fixture(autouse=True)
def asks_at_once(monkeypatch):
    """The pipeline tests read the question a stop asks. A stop in pipeline.RETRIED asks only on its second failure,
    so they run with none: test_pipeline_no_waits.py puts the real ones back."""
    from muster import pipeline

    monkeypatch.setattr(pipeline, "RETRIED", ())


@pytest.fixture(autouse=True)
def flush_once(monkeypatch):
    """`muster flush` flushes again after runs.AGAIN seconds: not in a test."""
    from muster import runs

    monkeypatch.setattr(runs, "AGAIN", 0)


NO_SWEEP = {  # test modules whose own counts a flush's sweep would change
    "tests.test_outside_push",  # asserts the board saw no core.kanban call at all in a flush; the shim's "show" for run card t_run1 is one
}


# tests (node id -> why) whose run has no stored state on purpose: a test of states.adopt, or of a run from before stored
# states. Task 2 of the plan removes them.
NO_STATE = {
    "tests/test_pipeline_branch.py::test_an_old_run_cut_after_the_block_is_finished_when_adopted": "a test of states.adopt",
    "tests/test_pipeline_bug.py::test_a_request_answered_after_a_crash_cut_its_save_is_adopted_not_asked_again":
        "a test of states.adopt",
    "tests/test_pipeline_loop.py::test_a_request_left_by_an_old_crash_is_adopted": "a test of states.adopt",
    "tests/test_review_end.py::test_a_run_with_no_stored_state_ends_its_review_card_when_it_is_retired":
        "asserts that its run has no stored state",
    "tests/test_review_end.py::test_a_run_with_no_stored_state_ends_its_revision_at_a_review_card_that_exists":
        "asserts that its run has no stored state",
}


NO_LOOK = {  # tests (node id) or modules whose board-call counts the look's core.kanban "show" would change
    # asserts len(board["calls"]) is unchanged by an advance; the look's "show" is one more call. Its hand-moved card
    # (ready at step stopped) is issue #381, so it is not looked at
    "tests/test_pipeline_loop.py::test_stop_the_pipeline_blocks_the_card_and_ends_the_run",
    # asserts a flush makes no hermes call when nothing was pushed; the release pass's look reads the run card (show)
    "tests/test_outside_push.py::test_no_new_push_reads_neither_the_board_nor_the_pull_request",
    # waits 2 s for the tap's execute; the look after the nested execute reads the board through the stand-in hermes, a
    # subprocess per read, and outlasts the wait
    "tests/test_gateway.py::test_build_free_text_is_sent_back_with_the_humans_words_and_no_second_confirmation",
    # makes every hermes kanban call raise on purpose (a failed handoff); the look reads the run card through it
    "tests/test_decisions.py::test_a_failed_handoff_never_fails_the_merge_that_landed",
    # write a decision request with no id, as an owner cleanup must respect; the look's read of the run's requests raises
    "tests/test_cleanup.py::test_an_untapped_design_review_or_a_retrying_wake_does_not_hold_an_archived_run",
    "tests/test_cleanup.py::test_a_vanished_run_is_kept_on_any_owner_or_unknown_evidence[decision]",
    # assert what a flush of a closed run calls; the look reads the run card (show)
    "tests/test_runs.py::test_missed_callback_an_idle_pane_with_a_finished_pr_completes_on_flush",
    "tests/test_revision_retry.py::test_no_new_commit_reads_neither_the_board_nor_the_pull_request_before_the_idle_clock_ends",
    "tests/test_revision_retry.py::test_a_run_never_sent_back_is_not_looked_at",
    "tests/test_revision_retry.py::test_once_a_request_carries_the_head_a_flush_reads_neither_the_board_nor_the_pull_request",
    # assert that the pane's hook, or a recover that is refused, makes no board call at all
    "tests/test_runs.py::test_a_prompt_with_nothing_open_writes_nothing",
    "tests/test_runs.py::test_session_end_without_a_pr_blocks_the_run_card_once_and_clear_does_nothing",
    "tests/test_runs.py::test_the_run_hook_records_the_submitted_prompt_for_the_launcher",
    "tests/test_runs.py::test_the_run_hook_settles_a_question_answered_in_the_pane",
    "tests/test_runs.py::test_recover_refuses_while_another_recover_holds_the_run",
    # makes every hermes kanban call raise on purpose; the look would read the run as gone
    "tests/test_runs.py::test_crash_restart_a_saved_event_survives_a_kanban_outage",
}


@pytest.fixture(autouse=True)
def no_checks_on_status(monkeypatch):
    """No test reads a pull request's checks from GitHub by accident: read_checks answers from the saved reading
    only. A test of the read itself sets decisions.ASK_GITHUB back to True and fakes decisions.view."""
    from muster import decisions

    monkeypatch.setattr(decisions, "ASK_GITHUB", False)


@pytest.fixture(autouse=True)
def no_board_database(monkeypatch):
    """The test world has no Hermes board database: a board with none holds no cards. tests/test_runs.py's board
    fixture gives its own cards."""
    from muster import hermes_private

    real = hermes_private.task_rows
    monkeypatch.setattr(hermes_private, "task_rows", lambda db: real(db) if Path(db).is_file() else [])


@pytest.fixture(autouse=True)
def state_problems(monkeypatch, request):
    """No test gets a notice card from the state sweep: what it would tell lands in the list this yields."""
    from muster import states

    told = []
    monkeypatch.setattr(states, "SETTLE", 0)
    monkeypatch.setattr(states, "notify", lambda card, run, state, problem, facts, age: told.append(
        (card, state, problem, facts)))

    class FakeBoard:
        """What states.board() reads from Hermes's database, read through the fake core.kanban the tests use."""

        def get(self, card_id):
            from muster import cards, launcher

            try:
                status = cards.status(card_id)
                if status == "archived":
                    return None
                kind = launcher.block_kind(card_id) if status == "blocked" else None
            except sqlite3.OperationalError:  # block_kind reads the board database, which the test world lacks
                kind = None
            except core.CommandError:
                return None
            return {"id": card_id, "status": status, "block_kind": kind}

    real_board = states.board
    # The test world has no Hermes board database: standalone is read at call time (load_file turns it on later).
    monkeypatch.setattr(states, "board", lambda: real_board() if config.standalone else FakeBoard())
    errors = []
    if request.module.__name__ in NO_SWEEP:
        monkeypatch.setattr(states, "sweep", lambda now=None: None)
    else:
        real = states.sweep

        def sweep(*a, **k):
            try:
                return real(*a, **k)
            except Exception as e:
                errors.append(e)
                raise

        monkeypatch.setattr(states, "sweep", sweep)
    last = {}  # card -> the state of its last look in this test
    bad_moves = []  # (card, from, to): a move states.MOVES does not list
    stateless = []  # Sandboxed runs the look met with no stored state
    differs = []  # (card, stored, read): the records read another state than the stored one, with no move
    looks = []  # (card, None, "look-error", {"error": ...}): the look itself raised

    if request.module.__name__ not in NO_LOOK and request.node.nodeid not in NO_LOOK:
        import time

        from muster import adhoc, cleanup, decisions, pipeline, release, runs
        from tests import state_known

        def every_run(*a, **k):
            """A pass over every run (the release pass, cleanup): each run folder is looked at."""
            return [d.name for d in runs.runs_dir().iterdir() if d.is_dir()] if runs.runs_dir().is_dir() else []

        def request_card(rid, *a, **k):
            try:
                return [decisions.load(rid)["run_card"]]
            except (OSError, ValueError, KeyError, TypeError):
                return []

        def look(real, cards=lambda run, *a, **k: [run["card"]]):
            """real, then a look at the state of each card cards(*args) names: an illegal mix is told, and a move
            the table does not list is kept for the check after the test."""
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

        class Unknown(Exception):
            """The test's own board cannot read the card: a world that has no board card for this run."""

        class Known:
            def __init__(self, board):
                self.board = board

            def get(self, card):
                try:
                    return self.board.get(card)
                except (KeyError, core.CommandError) as e:  # what a fake board raises for a card it lacks
                    raise Unknown(card) from e

        def see(card):
            try:
                record = runs.load(card)
            except (OSError, ValueError):
                record = {}
            if ((record.get("role") or record.get("pipeline")) and not (record.get("retired") or {}).get("archived")
                    and not isinstance(record.get("state"), dict)):
                stateless.append(card)
            if (states.stored(card) or {}).get("next"):
                return  # a move cut off: its records are half written until the next flush finishes it
            try:
                got = states.check(card, Known(states.board()), time.time(), None, confirm=False)
            except Unknown:
                return  # a half-built world (a request whose run card the test's board lacks): no state to look at
            before = last.get(card)
            # name() directly: SETTLE and check's suppression must not hide a mix; C and D are issue #387
            if got is None or not got[3]:
                if got is None and before is None:
                    return  # a run this check never covered (full access, or an issue run's folder)
                now = "gone" if got is None else None
            elif got[3].get("kind") in ("C", "D"):
                return
            elif states.name(got[3], 0)[2] == "illegal":
                told.append((card, None, "illegal", got[3]))
                return  # the last legal state stays: the next legal look is compared with it
            else:
                now = states.name(got[3], 0)[0]
            if now is None:
                return
            if before and before != now and not state_known.legal_move(before, now, states.MOVES):
                bad_moves.append((card, before, now))
            if not runs.pending(card):  # a hook's event that waits leaves the records ahead, as states.settle skips it
                st = states.stored(card)
                if isinstance(st, dict) and st.get("name") is not None and st["name"] != now:
                    differs.append((card, st["name"], now))
            last[card] = now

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
    if stateless and request.node.nodeid not in NO_STATE:
        pytest.fail(f"{request.node.nodeid}: the Sandboxed run {stateless[0]} has no stored state; give its fixture one "
                    "with tests/stored.py put(card, name)")
    if looks:
        pytest.fail(f"the state look raised in this test: {looks[0][3]['error']}; add the test to NO_LOOK in "
                    "conftest.py with the count it protects")
    if errors:
        pytest.fail(f"the state sweep raised in this test: {errors[0]!r}; fix the test's board setup or add the module "
                    "to NO_SWEEP in conftest.py with the reason")
    from tests import state_known

    # MOVES_KNOWN (a move the engine makes, with its issue) is let through as MOVES_ARTIFICIAL is: that pair, that test
    artificial = state_known.MOVES_ARTIFICIAL.get(request.node.nodeid) or state_known.MOVES_KNOWN.get(request.node.nodeid)
    if artificial and artificial[0] not in {(a, b) for _, a, b in bad_moves}:
        pytest.fail(f"{request.node.nodeid} no longer makes {artificial[0]}: remove it from state_known.MOVES_ARTIFICIAL "
                    "or MOVES_KNOWN")
    other = [m for m in bad_moves if not artificial or (m[1], m[2]) != artificial[0]]
    if other:
        card, a, b = other[0]
        pytest.fail(f"{request.node.nodeid} makes a move the table does not list: {a} -> {b}, card {card}. add the move "
                    "to MOVES only with the human's yes; if the test wrote the records by hand, list it in "
                    "state_known.MOVES_ARTIFICIAL; if the engine made it, stop and report")
    nodeid = request.node.nodeid
    if nodeid in state_known.DIFFERS_ARTIFICIAL:
        if not differs:
            pytest.fail(f"{nodeid} no longer differs: remove it from tests/state_known.py")
    elif differs:
        c, s, r = differs[0]
        pytest.fail(f"{nodeid}: stored {s} but the records read {r}, card {c}: a step changed the records with no "
                    "states.move; add the move in the step")
    illegal = [t for t in told if t[2] in ("illegal", "orphan")]
    listed = nodeid in state_known.KNOWN or nodeid in state_known.ARTIFICIAL
    if nodeid in state_known.KNOWN:  # only the mix it is listed for: another illegal mix in the same test still fails
        want = state_known.KNOWN[nodeid][1]
        other = [t for t in illegal if any(t[3].get(k) != v for k, v in want.items())]
        if other:
            pytest.fail(f"{nodeid} is listed for {want} and also ends in another illegal mix: {other[0][3]}")
    if illegal and not listed:
        pytest.fail(f"{nodeid} ends in an illegal mix: card {illegal[0][0]}, facts {illegal[0][3]}. add this test to "
                    "KNOWN with its issue, or to ARTIFICIAL with the reason (tests/state_known.py); if the mix is "
                    "legal and a real run reaches it, the table is wrong: stop and report")
    if listed and not illegal:
        pytest.fail("no longer illegal: remove it from tests/state_known.py")


@pytest.fixture
def standalone_home(sandbox, monkeypatch):
    """A MUSTER_HOME whose config.toml holds the sandbox settings; the flag is off until load_file or standalone()
    turns it on, and is restored afterwards."""
    home = sandbox / "muster-home"
    home.mkdir()
    monkeypatch.setenv("MUSTER_HOME", str(home))
    monkeypatch.setattr(config, "settings", dict(config.settings))
    monkeypatch.setattr(config, "standalone", False)
    monkeypatch.setattr(config, "muster_bin", lambda: "/bin/muster")  # under pytest sys.argv[0] sits in .hermes
    keys = ("repos", "worktrees", "gh_config_dir", "approver_login", "approver_id")
    (home / "config.toml").write_text("".join(f"{k} = {json.dumps(config.settings[k])}\n" for k in keys))
    return home
