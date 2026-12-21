"""role runs: a launch with --role walls its pane, and its hooks leave delivery to the flush."""

import argparse
import io
import json
import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.cli as cli
import muster.config as config
import muster.core as core
import muster.decisions as decisions
import muster.multiplexers as multiplexers
import muster.multiplexers.herdr as herdr
import muster.omp as omp
import muster.progress as progress
import muster.publish as publish
import muster.roles as roles
import muster.runs as runs
import muster.sandbox as sandbox
import muster.states as states
from tests import stored
from tests.test_runs import CARD, PR, RUN, clone, fire, machine, run1, srt  # noqa: F401 - fixtures

REAL_RUN = core.run  # the real subprocess seam, kept before the coder fixture replaces it


def launch(clone, role="coder", verify="pytest -q", branch="fix/x"):
    return adhoc.launch_run(clone["path"], branch, "Fix the thing", clone["brief"], role=role, verify=verify)


def test_an_unknown_role_fails_before_any_card(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="tester"):
        launch(clone, role="tester")
    assert not machine["made"]


def test_a_planner_runs_only_inside_a_pipeline(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="--role planner runs only inside a pipeline"):
        launch(clone, role="planner")
    assert not machine["made"]


def test_a_reviewer_runs_only_inside_a_pipeline(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="only inside a pipeline"):
        launch(clone, role="reviewer")
    assert not machine["made"]
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    with pytest.raises(SystemExit):
        parser.parse_args(["launch", "--cwd", "c", "--branch", "fix/x", "--title", "t", "--brief", "b", "--role", "reviewer"])


def test_a_coder_needs_a_verify_command_before_any_card(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="needs --verify"):
        launch(clone, verify=None)
    assert not machine["made"]


def test_a_debugger_takes_no_verify_command(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="takes no --verify"):
        launch(clone, role="debugger")
    assert not machine["made"]


def test_verify_without_a_role_is_refused(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="--brief needs --role"):
        launch(clone, role=None)
    assert not machine["made"]


def test_a_role_needs_srt_before_any_card(machine, clone, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(core.LaunchError, match="srt"):
        launch(clone)
    assert not machine["made"]


def test_a_role_launch_writes_the_wall_into_the_settings_file(machine, clone, srt):
    run = launch(clone)
    directory = runs.run_dir(run["card"])
    saved = json.loads((directory / "run.json").read_text())
    assert saved["role"] == "coder" and saved["verify"] == "pytest -q"
    assert Path(saved["tree_git_dir"]).is_absolute()
    assert saved["git_dir"] == str(roles.common_git_dir(saved["tree_git_dir"]))
    assert "git_pointer" in saved
    settings = json.loads((directory / "settings.json").read_text())
    assert settings["sandbox"]["filesystem"]["allowWrite"] == [saved["worktree"], str(directory / "cache")]
    assert settings["sandbox"]["filesystem"]["denyWrite"] == [saved["worktree"] + "/.git"]
    assert settings["sandbox"]["network"]["allowedDomains"] == []
    assert settings["sandbox"]["network"]["allowLocalBinding"] is False
    assert settings["hooks"]["Stop"][0]["hooks"][0]["command"].endswith(f"hook --card {run['card']} stop")
    assert (directory / "cache").is_dir() and (directory / "scratch").is_dir()


def test_a_role_pane_starts_with_the_roles_tools_and_no_gh_login(machine, clone, srt):
    run = launch(clone, role="debugger", verify=None)
    start = next(c for c in machine["calls"] if c[:3] == ["herdr", "agent", "start"])
    assert start[start.index("--permission-mode") + 1] == "dontAsk"
    assert start[start.index("--tools") + 1] == "Bash,Read,Write,Glob,Grep"
    assert "--strict-mcp-config" in start and start[start.index("--setting-sources") + 1] == ""
    env = run["launch"]["env"]
    assert not [pair for pair in env if pair.startswith("GH_CONFIG_DIR=")]
    assert {"GH_TOKEN=", "GITHUB_TOKEN=", "GIT_CONFIG_GLOBAL=/dev/null", "GIT_CONFIG_NOSYSTEM=1"} <= set(env)
    assert f"XDG_CACHE_HOME={runs.run_dir(run['card']) / 'cache'}" in env
    # git reads $XDG_CONFIG_HOME/git/ignore: there, not in the home folder the role cannot read.
    assert f"XDG_CONFIG_HOME={runs.run_dir(run['card']) / 'cache' / 'config'}" in env
    # Claude starts in a shell built from nothing, before herdr types it (multiplexers.herdr.start_agent).
    order = [c[:3] for c in machine["calls"] if c[:3] in (["herdr", "pane", "run"], ["herdr", "agent", "start"])]
    assert order == [["herdr", "pane", "run"], ["herdr", "agent", "start"]]
    shell = next(c for c in machine["calls"] if c[:3] == ["herdr", "pane", "run"])[-1]
    assert shell == f"exec {multiplexers.clean_env(env)} /bin/zsh -f"


def test_a_roles_shell_commands_find_the_worktrees_tools_first_as_the_verify_command_does(machine, clone, srt):
    """Claude Code sources CLAUDE_ENV_FILE before each Bash command: PATH starts as sandbox.env's does. Claude
    itself is found on the shell's PATH, so a repo's node_modules/.bin/claude cannot replace it."""
    run = launch(clone)
    env = dict(pair.split("=", 1) for pair in run["launch"]["env"])
    script = runs.run_dir(run["card"]) / "env.sh"
    assert env["CLAUDE_ENV_FILE"] == str(script)
    got = subprocess.run(["/bin/bash", "-c", '. "$0" && echo "$PATH"', str(script)],
                         env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True, check=True).stdout.strip()
    tree = run["worktree"]
    assert got == f"{tree}/.venv/bin:{tree}/node_modules/.bin:{':'.join(sandbox.SYSTEM)}:/usr/bin:/bin"
    tmp = runs.run_dir(run["card"]) / "cache" / "tmp"
    got = subprocess.run(["/bin/bash", "-c", '. "$0" && echo "$TMPDIR"', str(script)],
                         env={"PATH": "/usr/bin:/bin", "TMPDIR": "/elsewhere"}, capture_output=True, text=True,
                         check=True).stdout.strip()
    assert got == str(tmp) and tmp.is_dir()
    assert sandbox.env(runs.run_dir(run["card"]), tree)["PATH"].startswith(f"{tree}/.venv/bin:{tree}/node_modules/.bin:")


def test_a_role_brief_ends_with_the_roles_own_footer(machine, clone, srt):
    run = launch(clone)
    brief = (runs.run_dir(run["card"]) / "brief.md").read_text()
    assert brief.startswith("Fix the thing.\n")
    assert "(coder)" in brief and "    pytest -q" in brief


def test_a_launch_with_no_role_is_refused(machine, clone, srt):
    with pytest.raises(core.LaunchError, match="--brief needs --role coder or --role debugger"):
        adhoc.launch_run(clone["path"], "fix/x", "Fix the thing", clone["brief"])
    assert not machine["made"] and not runs.runs_dir().exists()


@pytest.fixture
def unprepared(machine, run1, srt, tmp_path):
    """A coder run's record and a real folder for its worktree, before role_prepare."""
    tree = tmp_path / "wt"
    tree.mkdir()
    (tree / ".git").write_text("gitdir: /clone/.git/worktrees/wt\n")
    new = {k: v for k, v in RUN.items() if k not in ("tree_git_dir", "git_dir", "git_pointer")}
    return {**new, "worktree": str(tree)}, tree


def test_role_prepare_records_git_once_and_never_rereads_it(unprepared, srt):
    run, tree = unprepared
    adhoc.role_prepare(run, str(tree), "/clone/.git/worktrees/wt")
    assert run["tree_git_dir"] == "/clone/.git/worktrees/wt" and run["git_dir"] == "/clone/.git"
    assert run["git_pointer"] == "gitdir: /clone/.git/worktrees/wt\n"
    (tree / ".git").write_text("gitdir: /evil\n")
    adhoc.role_prepare(run, str(tree), "/evil")
    assert run["tree_git_dir"] == "/clone/.git/worktrees/wt" and run["git_dir"] == "/clone/.git"
    assert run["git_pointer"] == "gitdir: /clone/.git/worktrees/wt\n"


def test_the_repos_prepare_command_runs_once_inside_a_registry_only_wall(unprepared, srt, monkeypatch):
    run, tree = unprepared
    monkeypatch.setitem(config.settings, "role_prepare", ["o/r=uv sync --frozen"])
    adhoc.role_prepare(run, str(tree), "/clone/.git/worktrees/wt")
    assert [r["name"] for r in srt] == ["prepare", "untracked"]
    prepared = srt[0]
    assert prepared["command"] == "uv sync --frozen" and prepared["cwd"] == str(tree)
    assert prepared["contract"]["network"] == config.settings["role_prepare_domains"]
    assert prepared["contract"]["locked"] == [f"{tree}/.git"] and str(tree) in prepared["contract"]["writes"]
    assert srt[1]["contract"]["network"] == []
    directory = runs.run_dir(CARD)
    assert (directory / "prepared").read_text() == "uv sync --frozen"
    assert json.loads((directory / "untracked.json").read_text()) == ["?? .venv/"]
    adhoc.role_prepare(run, str(tree), "/clone/.git/worktrees/wt")
    assert [r["name"] for r in srt] == ["prepare", "untracked"]  # the marker: nothing runs a second time


def test_with_no_prepare_command_the_marker_is_still_written(unprepared, srt, monkeypatch):
    run, tree = unprepared
    adhoc.role_prepare(run, str(tree), "/clone/.git/worktrees/wt")
    assert [r["name"] for r in srt] == ["untracked"]
    monkeypatch.setitem(config.settings, "role_prepare", ["o/r=npm ci"])  # added after the agent may have run
    adhoc.role_prepare(run, str(tree), "/clone/.git/worktrees/wt")
    assert [r["name"] for r in srt] == ["untracked"]
    assert (runs.run_dir(CARD) / "prepared").read_text() == ""


def test_the_untracked_list_never_runs_the_lfs_filter(unprepared, srt, tmp_path):
    """A Git LFS file that git must hash again made the launch fail: its clean filter writes under the clone's .git,
    which the wall refuses. Here a filter that always fails stands for it."""
    run, tree = unprepared
    adhoc.role_prepare(run, str(tree), "/clone/.git/worktrees/wt")
    repo = tmp_path / "lfs"
    repo.mkdir()
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                              capture_output=True, text=True).stdout
    git("init", "-q")
    (repo / "a.bin").write_text("data")
    git("add", "a.bin")
    git("commit", "-qm", "init")
    (repo / ".gitattributes").write_text("*.bin filter=lfs\n")
    for key, value in (("clean", "false"), ("process", "false"), ("required", "true")):
        git("config", f"filter.lfs.{key}", value)
    (repo / "a.bin").write_text("more")  # git must hash it again
    done = subprocess.run(["bash", "-c", srt[-1]["command"]], cwd=repo, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "?? .gitattributes" in publish.untracked(done.stdout)


def test_a_role_runs_stop_hook_saves_the_event_and_delivers_nothing(machine, run1, monkeypatch):
    monkeypatch.setattr(adhoc, "finish", lambda run: pytest.fail("a hook must not run the finish"))
    before = len(machine["calls"])
    assert fire(monkeypatch, "stop") == 0
    assert [p.name.split("-", 1)[1] for p in runs.pending(CARD)] == ["stop.json"]
    made = machine["calls"][before:]
    assert not [c for c in made if c[0] in ("git", "gh") or "complete" in c or "block" in c]


@pytest.fixture
def coder(machine, run1, srt, monkeypatch, tmp_path):
    """A launched coder run whose worktree is a real folder. Publish steps are recorded, not run; muster's git on
    the role worktree (publish.git_of) answers from the fake's state."""
    tree = tmp_path / "wt"
    tree.mkdir()
    run = {**RUN, "worktree": str(tree), "state": {"name": "working", "since": time.time(), "count": 0, "next": None}, "carried": True}
    core.save_json(run1 / "run.json", run)
    steps = []
    for name in ("refuse_merged", "stage", "exclude_untracked", "publish"):
        monkeypatch.setattr(publish, name, lambda r, name=name: steps.append(name))
    monkeypatch.setattr(sandbox, "run", lambda command, *rest: steps.append("verify") or "")
    inner = core.run

    def role_git(argv, env=None, timeout=300):
        if argv[:2] == ["git", "--git-dir"]:
            assert argv[:len(publish.git_of(run))] == publish.git_of(run), argv
            if argv[-2:] == ["rev-parse", "HEAD"]:
                return machine["head"] + "\n"
            if "status" in argv:
                return machine["dirty"]
            if argv[-3:-1] == ["ls-remote", "origin"]:  # no push from another checkout
                return f"{machine['head']}\t{argv[-1]}\n"
            raise AssertionError(argv)
        return inner(argv)
    monkeypatch.setattr(core, "run", role_git)
    return {"run": run, "tree": tree, "steps": steps, "dir": run1}


def flush_stop(monkeypatch):
    fire(monkeypatch, "stop")
    runs.drain(CARD)


def test_a_passing_verify_stages_first_publishes_then_completes_on_the_pull_request(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)
    assert coder["steps"] == ["refuse_merged", "stage", "verify", "exclude_untracked", "publish"]
    assert states.stored(CARD)["name"] == "finished"


def test_the_verify_command_runs_in_the_worktree_inside_the_coders_own_wall(machine, coder, monkeypatch):
    seen = []
    monkeypatch.setattr(sandbox, "run", lambda *args: seen.append(args) or "")
    adhoc.finish(coder["run"])
    [(command, cwd, contract, directory, name)] = seen
    assert (command, cwd, name) == ("pytest -q", coder["run"]["worktree"], "verify")
    assert contract["network"] == [] and contract["locked"] == [coder["run"]["worktree"] + "/.git"]
    assert directory == coder["dir"]


def test_a_failing_verify_publishes_nothing_and_stays_quiet(machine, coder, monkeypatch):
    def fail(*args):
        raise core.CommandError("srt --settings: exit 1\n1 failed,   3 passed")
    monkeypatch.setattr(sandbox, "run", fail)
    flush_stop(monkeypatch)
    assert "publish" not in coder["steps"] and states.stored(CARD)["name"] == "working"
    assert coder["steps"][-1] == "exclude_untracked"  # a failed check's output stays out of the next attempt
    assert not runs.pending(CARD)  # delivered: a turn end is not a page
    assert adhoc.finish(coder["run"]) == (None, "the verify command failed: 1 failed, 3 passed")


def test_a_stop_that_does_not_publish_logs_why(machine, coder, monkeypatch):
    def fail(*args):
        raise core.CommandError("srt --settings: exit 1\n1 failed,   3 passed")
    monkeypatch.setattr(sandbox, "run", fail)
    flush_stop(monkeypatch)
    assert not runs.pending(CARD)  # still delivered: a turn end is not a page
    assert f"{CARD} stop: not finished yet: the verify command failed: 1 failed, 3 passed" in runs.log_path().read_text()


def test_a_stop_with_no_pull_request_yet_logs_why(machine, run1, monkeypatch):
    fire(monkeypatch, "stop")
    runs.drain(CARD)
    assert not runs.pending(CARD)
    assert f"{CARD} stop: not finished yet: there is no open pull request yet" in runs.log_path().read_text()


def printing(monkeypatch, script):
    """The check is a real process that prints and fails: the real core.run on `sh -c`, with no srt."""
    monkeypatch.setattr(sandbox, "run", lambda command, cwd, contract, directory, name: REAL_RUN(["sh", "-c", script]))


def test_a_failing_verify_shows_its_real_failure_line_and_names_its_whole_output(machine, coder, monkeypatch):
    """Issue 364: pytest prints its failures on stdout, and the card said only "srt --settings ...: exit 1"."""
    printing(monkeypatch, "echo 'FAILED tests/test_x.py::test_y'; echo '1 failed, 3 passed in 0.2s'; exit 1")
    log = coder["dir"] / "verify.log"
    assert adhoc.finish(coder["run"]) == (
        None, f"the verify command failed: 1 failed, 3 passed in 0.2s (whole output: {log})")
    assert "FAILED tests/test_x.py::test_y" in log.read_text()
    assert "publish" not in coder["steps"] and coder["steps"][-1] == "exclude_untracked"


def assert_hidden(text, log):
    """The mask is whatever redacted it (Hermes writes ***), so pin what stays and what must not."""
    assert "hunter2pw" not in text
    assert text.startswith("the verify command failed: Error: connect")
    assert "db.internal/app failed" in text
    assert text.endswith(f"(whole output: {log})")


def test_a_secret_in_the_failure_line_is_hidden_before_it_reaches_a_page(machine, coder, monkeypatch):
    printing(monkeypatch, "echo 'Error: connect postgres://admin:hunter2pw@db.internal/app failed'; exit 1")
    pr, why = adhoc.finish(coder["run"])
    assert_hidden(why, coder["dir"] / "verify.log")


def test_a_verify_that_hangs_after_printing_still_says_it_hung(machine, coder, monkeypatch):
    """The check printed its progress, then hung: the page says it timed out, and shows what it printed last."""
    monkeypatch.setattr(sandbox, "run", lambda command, cwd, contract, directory, name: REAL_RUN(
        ["sh", "-c", "echo 'collected 40 items'; echo '....... [ 17%]'; sleep 30"], timeout=1))
    log = coder["dir"] / "verify.log"
    assert adhoc.finish(coder["run"]) == (
        None, f"the verify command failed: no answer in 1 s; it printed: ....... [ 17%] (whole output: {log})")
    assert "collected 40 items" in log.read_text()


def test_a_verify_error_with_no_output_keeps_its_last_line_and_names_no_file(machine, coder, monkeypatch):
    def fail(*args):
        raise core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s")
    monkeypatch.setattr(sandbox, "run", fail)
    assert adhoc.finish(coder["run"]) == (
        None, "the verify command failed: srt --settings /r/verify.srt.json: no answer in 300 s")
    assert not (coder["dir"] / "verify.log").exists()


def test_a_session_end_block_hides_a_secret_from_the_check(machine, coder, monkeypatch):
    printing(monkeypatch, "echo 'Error: connect postgres://admin:hunter2pw@db.internal/app failed'; exit 1")
    fire(monkeypatch, "session-end")
    runs.drain(CARD)
    said = "The agent's session ended without a finished pull request: "
    text = states.blocked(CARD)["text"]
    assert text.startswith(said)
    assert_hidden(text.removeprefix(said).removesuffix("."), coder["dir"] / "verify.log")
    assert "hunter2pw" not in json.dumps(machine) + (coder["dir"] / "run.json").read_text()


def stop_a_revision(machine, monkeypatch, nudge):
    """A revision whose agent stays stopped on a failing check: nudge names the send-back, None asks the human."""
    printing(monkeypatch, "echo '1 failed, 3 passed'; exit 1")
    stored.put(CARD, "revising")
    progress.touch(CARD, "launched")  # makes the activity folder
    progress.touch(CARD, "revision")  # a send-back reached the agent
    runs.enqueue(CARD, "stalled", "the revision's agent is idle", nudge=nudge, again=False)
    runs.drain(CARD)


def test_a_revision_nudge_for_a_failed_check_names_no_file_the_agent_cannot_read(machine, coder, monkeypatch):
    typed, run = [], coder["run"]
    core.save_json(coder["dir"] / "run.json", {**run, "launch": {"path": run["worktree"], "pane": run["pane"]}})
    monkeypatch.setattr(decisions, "type_prompt", lambda rid, run, text, **_: typed.append(text))
    stop_a_revision(machine, monkeypatch, "r1")
    [text] = typed
    assert "1 failed, 3 passed (run the verify command yourself to see the whole output)" in text
    assert "verify.log" not in text


def test_the_humans_stalled_wait_for_a_failed_check_names_its_whole_output(machine, coder, monkeypatch):
    stop_a_revision(machine, monkeypatch, None)
    assert f"1 failed, 3 passed (whole output: {coder['dir'] / 'verify.log'})" in decisions.wait(coder["run"]["card"])["detail"]


def test_a_blocked_note_stops_the_finish_before_anything_runs(machine, coder):
    (coder["tree"] / "BLOCKED.md").write_text("\nThe brief names\ta table that does not exist.\nMore.\n")
    assert adhoc.finish(coder["run"]) == (None, "the coder is blocked: The brief names a table that does not exist.")
    assert coder["steps"] == []


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_an_empty_blocked_note_still_stops_the_finish(machine, coder, text):
    (coder["tree"] / "BLOCKED.md").write_text(text)
    assert adhoc.finish(coder["run"]) == (None, "the coder is blocked: (no reason given)")
    assert coder["steps"] == []


def test_a_blocked_note_is_capped_before_it_reaches_a_person(machine, coder):
    (coder["tree"] / "BLOCKED.md").write_text("x" * 5000)
    result, why = adhoc.finish(coder["run"])
    assert result is None and len(why) == len("the coder is blocked: ") + 300


def test_a_changed_git_pointer_stops_the_finish_before_any_git(machine, coder):
    (coder["tree"] / ".git").write_text("gitdir: /evil\n")
    before = len(machine["calls"])
    result, why = adhoc.finish(coder["run"])
    assert result is None and ".git file was changed" in why
    assert coder["steps"] == [] and len(machine["calls"]) == before


@pytest.mark.parametrize("step", ["refuse_merged", "stage", "publish"])
def test_a_refusal_is_reported_and_nothing_later_runs(machine, coder, monkeypatch, step):
    def refuse(run):
        raise core.LaunchError(f"{step} says no")
    monkeypatch.setattr(publish, step, refuse)
    assert adhoc.finish(coder["run"]) == (None, f"{step} says no")
    assert step not in coder["steps"] and "publish" not in coder["steps"]


def test_a_push_that_fails_is_reported_not_retried_every_minute(machine, coder, monkeypatch):
    def down(run):
        raise core.CommandError("git --git-dir /g: exit 128\nremote: Permission denied")
    monkeypatch.setattr(publish, "publish", down)
    flush_stop(monkeypatch)
    assert not runs.pending(CARD) and states.stored(CARD)["name"] == "working"
    assert adhoc.finish(coder["run"]) == (None, "publishing failed: remote: Permission denied")


def test_github_not_answering_keeps_the_stop_for_the_next_flush(machine, coder, monkeypatch):
    def down(run):
        raise core.CommandError("gh pr list: exit 1\nHTTP 502")
    monkeypatch.setattr(publish, "refuse_merged", down)
    flush_stop(monkeypatch)
    assert [p.name.split("-", 1)[1] for p in runs.pending(CARD)] == ["stop.json"]  # unknown is never success
    assert "verify" not in coder["steps"]  # the cheap check comes first: the verify command is not rerun each minute


def test_a_debugger_is_done_when_both_files_exist_and_is_never_published(machine, coder, monkeypatch):
    run = {**coder["run"], "role": "debugger", "verify": None}
    core.save_json(coder["dir"] / "run.json", run)
    scratch = coder["dir"] / "scratch"
    scratch.mkdir()
    (scratch / "root-cause.md").write_text("The cache key omits the tenant.\n")
    assert adhoc.finish(run) == (None, "not written yet: repro.sh")
    (scratch / "repro.sh").write_text("  \n")
    assert adhoc.finish(run) == (None, "not written yet: repro.sh")  # empty does not count
    (scratch / "repro.sh").write_text("pytest tests/test_cache.py::test_tenant\n")
    assert adhoc.finish(run) == ({"report": str(scratch / "root-cause.md")}, None)
    flush_stop(monkeypatch)
    assert states.stored(CARD)["name"] == "finished" and states.blocked(CARD) is None
    assert coder["steps"] == []


def test_a_late_stop_after_done_republishes_a_coders_revision(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)
    flush_stop(monkeypatch)  # the run is finished now
    assert coder["steps"].count("publish") == 2
    assert states.stored(CARD)["name"] == "finished" and states.stored(CARD)["count"] == 1  # one move


def test_a_late_stop_after_the_merge_publishes_nothing(machine, coder, monkeypatch):
    machine["prs"] = [PR]
    flush_stop(monkeypatch)

    def merged(run):
        raise core.LaunchError("the pull request is merged: nothing more is published from this run")
    monkeypatch.setattr(publish, "refuse_merged", merged)
    flush_stop(monkeypatch)
    assert coder["steps"].count("publish") == 1 and coder["steps"].count("verify") == 1
    assert not runs.pending(CARD)


def test_a_symlinked_blocked_note_is_not_read(machine, coder, tmp_path):
    secret = tmp_path / "token.txt"  # a file the role cannot read; muster could
    secret.write_text("ghp_not_for_chat\n")
    (coder["tree"] / "BLOCKED.md").symlink_to(secret)
    result, why = adhoc.finish(coder["run"])
    assert "ghp_not_for_chat" not in (why or "")


def test_a_symlinked_report_does_not_count(machine, coder):
    run = {**coder["run"], "role": "debugger", "verify": None}
    scratch = coder["dir"] / "scratch"
    scratch.mkdir()
    (scratch / "real.md").write_text("x\n")
    (scratch / "root-cause.md").symlink_to(scratch / "real.md")
    (scratch / "repro.sh").write_text("true\n")
    assert adhoc.finish(run) == (None, "not written yet: root-cause.md")


def test_a_clean_shell_that_never_starts_fails_the_start(monkeypatch):
    ran = []
    monkeypatch.setattr(core, "run", lambda argv: ran.append(argv) or json.dumps(
        {"result": {"process_info": {"foreground_processes": [{"argv": ["-zsh"]}]}}}))
    now = iter(range(0, 100, 5))
    monkeypatch.setattr(herdr, "clock", lambda: next(now))
    monkeypatch.setattr(herdr, "sleep", lambda s: None)
    with pytest.raises(core.CommandError, match="clean shell did not start"):
        herdr.start_agent("run-x", "claude", "w1:p1", ["claude"], ["A=1"], clean=True)
    assert not [argv for argv in ran if argv[1:3] == ["agent", "start"]]


def herdr_with(monkeypatch, foreground):
    """herdr's process-info answers foreground (a reply dict); every call is recorded."""
    ran = []
    monkeypatch.setattr(core, "run", lambda argv: ran.append(argv) or json.dumps(
        {"result": foreground} if argv[1:3] == ["pane", "process-info"] else {"result": {}}))
    return ran


def test_a_clean_start_types_nothing_into_a_pane_whose_claude_is_already_booting(monkeypatch):
    ran = herdr_with(monkeypatch, {"process_info": {"foreground_processes": [{"argv": ["claude", "--model", "x"]}]}})
    herdr.start_agent("run-x", "claude", "w1:p1", ["claude"], ["A=1"], clean=True)
    assert [argv[1:3] for argv in ran if argv[1:3] != ["pane", "process-info"]] == [["agent", "start"]]


def test_herdr_starts_the_kind_itself_and_refuses_a_wrapper(monkeypatch):
    ran = herdr_with(monkeypatch, {})
    with pytest.raises(core.CommandError, match="herdr multiplexer starts pi itself.*wrapper"):
        herdr.start_agent("run-x", "pi", "w1:p1", ["srt", "--settings", "x.json", "--", "pi"], [])
    assert ran == []


@pytest.mark.parametrize("reply", [{}, {"process_info": {"foreground_processes": []}}])
def test_a_clean_start_refuses_a_pane_herdr_cannot_describe(monkeypatch, reply):
    ran = herdr_with(monkeypatch, reply)
    with pytest.raises(core.CommandError, match="cannot tell"):
        herdr.start_agent("run-x", "claude", "w1:p1", ["claude"], ["A=1"], clean=True)
    assert [argv for argv in ran if argv[1:3] != ["pane", "process-info"]] == []


def codex_launch(clone, machine, role="coder", verify="pytest -q", model=None):
    machine["world"].kind = "codex"
    return adhoc.launch_run(clone["path"], "fix/x", "Fix the thing", clone["brief"], role=role, verify=verify,
                            model=model, agent="codex")


def test_a_codex_role_starts_walled_with_its_own_tmp_and_codex_home(machine, clone, srt):
    run = codex_launch(clone, machine)
    directory = runs.run_dir(run["card"])
    start = next(c for c in machine["calls"] if c[:3] == ["herdr", "agent", "start"])
    assert start[start.index("--kind") + 1] == "codex"
    assert "--dangerously-bypass-approvals-and-sandbox" not in start and "--sandbox" not in start
    assert 'default_permissions="muster"' in start and 'approval_policy="never"' in start
    saved = json.loads((directory / "settings.json").read_text())["argv"]
    wall = next(v for v in saved if v.startswith("permissions.muster="))
    assert json.dumps(run["worktree"]) + '="write"' in wall and json.dumps(run["worktree"] + "/.git") + '="read"' in wall
    assert json.dumps(os.environ["CODEX_HOME"]) + '="deny"' in wall
    env = dict(pair.split("=", 1) for pair in run["launch"]["env"])
    assert env["TMPDIR"] == str(directory / "cache" / "tmp") and (directory / "cache" / "tmp").is_dir()
    assert env["CODEX_HOME"] == os.environ["CODEX_HOME"]  # conftest's, never the operator's
    assert {"GH_TOKEN", "GITHUB_TOKEN", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"} <= set(env)
    shell = next(c for c in machine["calls"] if c[:3] == ["herdr", "pane", "run"])[-1]
    assert shell == f"exec {multiplexers.clean_env(run['launch']['env'])} /bin/zsh -f"  # the pairs reach the clean pane


def test_a_codex_debugger_launches_and_a_claude_roles_pairs_are_unchanged(machine, clone, srt):
    run = codex_launch(clone, machine, role="debugger", verify=None)
    assert run["role"] == "debugger" and run["launch"]["kind"] == "codex"
    assert not [p for p in adhoc.role_env(run["card"]) if p.startswith(("TMPDIR=", "CODEX_HOME="))]


def test_a_codex_role_with_a_model_name_and_no_entry_is_refused_before_any_card(machine, clone, srt, monkeypatch):
    with pytest.raises(core.LaunchError, match=r"model_names.*opus"):
        codex_launch(clone, machine, model="opus")
    assert machine["made"] == []
    monkeypatch.setitem(config.settings, "model_names", ["opus=gpt-big"])
    run = codex_launch(clone, machine, model="opus")
    assert run["launch"]["model"] == "gpt-big"


def test_a_codex_role_is_refused_before_any_card_when_the_base_ships_codex_settings(machine, clone, srt):
    machine["world"].on_base.add(".codex")
    with pytest.raises(core.LaunchError, match=r"\.codex is on origin/main"):
        codex_launch(clone, machine)
    assert machine["made"] == [] and not machine["world"].worktrees


def test_a_codex_role_is_refused_before_any_card_when_the_codex_config_does_not_parse(machine, clone, srt):
    home = Path(os.environ["CODEX_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.toml").write_text("[mcp_servers\n")
    with pytest.raises(core.LaunchError, match="config.toml"):
        codex_launch(clone, machine)
    assert machine["made"] == []


def test_a_codex_role_whose_checkout_has_codex_settings_starts_no_agent(machine, clone, srt, monkeypatch):
    real = adhoc.role_prepare

    def prepare(run, path, git_dir):  # the checkout as a .codex the base check could not see would give it
        (Path(path) / ".codex").mkdir(exist_ok=True)
        return real(run, path, git_dir)
    monkeypatch.setattr(adhoc, "role_prepare", prepare)
    with pytest.raises(core.LaunchError, match=r"\.codex"):
        codex_launch(clone, machine)
    assert not [c for c in machine["calls"] if c[:3] == ["herdr", "agent", "start"]]


TICK = chr(96)  # a backtick: the prompts put paths and commands in code spans


@pytest.mark.parametrize("prompt", ["role-coder", "role-debugger", "role-reviewer", "role-planner"])
def test_role_prompts_fill_the_tool_paths_for_other_kinds_and_nothing_for_claude(prompt):
    run = {"card": "t_1", "repo": "o/r", "branch": "fix/x", "base": "main", "verify": "pytest -q"}
    claude_text = adhoc.role_footer({**run, "launch": {"kind": "claude"}}, {"prompt": prompt})
    codex_text = adhoc.role_footer({**run, "launch": {"kind": "codex"}}, {"prompt": prompt})
    paths = config.prompt("role-tool-paths")
    assert "command check" not in claude_text and "another spelling" not in claude_text
    assert paths not in claude_text
    assert "$" not in claude_text and "$" not in codex_text  # no unfilled placeholder: no role prompt has a literal $
    lines = codex_text.splitlines()
    assert lines[lines.index(paths) - 1].endswith("The human is told.")  # right after the "cannot ask" bullet
    assert f"{TICK}.venv/bin/" in paths and f"{TICK}node_modules/.bin/" in paths
    assert "Claude" not in codex_text and "Write tool" not in codex_text and "Edit tool" not in codex_text
    assert adhoc.role_footer({**run, "launch": {}}, {"prompt": prompt}) == claude_text  # a record from before kinds


@pytest.mark.parametrize("prompt", ["role-coder", "role-reviewer"])
def test_role_briefs_say_a_wider_run_is_the_coordinators(prompt):
    run = {"card": "t_1", "repo": "o/r", "branch": "fix/x", "base": "main", "verify": "pytest -q", "launch": {"kind": "claude"}}
    assert "run outside them by the coordinator" in adhoc.role_footer(run, {"prompt": prompt})


def test_a_coder_launch_is_refused_when_the_login_cannot_push(machine, clone, srt, monkeypatch):
    monkeypatch.setattr(publish, "can_push", lambda repo: False)
    with pytest.raises(core.LaunchError, match="cannot push to o/r"):
        launch(clone)
    assert not machine["made"]


def test_a_debugger_launch_is_not_asked_whether_it_can_push(machine, clone, srt, monkeypatch):
    monkeypatch.setattr(publish, "can_push", lambda repo: False)
    assert launch(clone, role="debugger", verify=None)["role"] == "debugger"


@pytest.fixture
def hc_clone(machine, clone, monkeypatch, tmp_path):
    """clone's world on herdr-core (hc starts the line as the terminal's program, so a role's srt wrapper works). pi's store holds two API keys
    and a login; omp's own store an API key (openrouter) and a login (anthropic); each omp session store starts empty
    and gets what an import brings it (machine["omp_sessions"], by PI_CONFIG_DIR, relative to the home folder). The srt fixture's
    /bin/omp does not exist, so its first bytes are faked as a compiled program's (pi.harness reads them)."""
    import muster.multiplexers.herdr_core as herdr_core
    import muster.pi as pi
    from tests.fake_herdr_core import HcWorld
    from tests.fake_inbox import wire

    world = machine["world"] = HcWorld(tmp_path)
    world.on_submit = lambda text: None
    wire(world)
    base_run = core.run
    sessions = machine["omp_sessions"] = {}
    own = [{"provider": "openrouter", "credential": {"type": "api_key", "key": "sk-or-test", "source": "login"}},
           {"provider": "anthropic", "credential": {"type": "oauth", "access": "at-a", "refresh": "rt-a",
                                                    "expires": 4102444800000}}]

    def fake_run(argv, env=None, timeout=300):
        on = (env or {}).get("PI_CONFIG_DIR")
        if argv[1:] == ["auth", "export"]:  # omp's own store (env None) or a session's (omp.session_env)
            machine["calls"].append(argv)
            return json.dumps({"version": 1, "credentials": sessions.get(on, []) if on else own})
        if argv[1:2] == ["token"] and on is None:
            machine["calls"].append(argv)
            return "at-a\n"
        if argv[1:3] == ["auth", "import"] and on:
            machine["calls"].append(argv)
            sessions[on] = json.loads(Path(argv[3]).read_text())["credentials"]
            return ""
        local = argv[0] == "git" and argv[3:] not in (["rev-parse", "HEAD"], ["remote", "get-url", "origin"]) \
            and "--untracked-files=no" not in argv  # as clone's fixture routes git, to this world
        if local or argv[0] in ("hc", "herdr-app", "open", "ps") or argv[:2] == ["sh", "-c"]:
            machine["calls"].append(argv)
            return world.handle(argv)
        return base_run(argv)
    monkeypatch.setattr(core, "run", fake_run)
    monkeypatch.setattr(pi, "open", lambda file, *args, **kwargs: io.BytesIO(b"\xcf\xfa") if str(file) == os.path.realpath("/bin/omp")
                        else open(file, *args, **kwargs), raising=False)
    monkeypatch.setattr(herdr_core, "sleep", lambda s: None)
    monkeypatch.setitem(config.settings, "multiplexer", "herdr-core")
    monkeypatch.setitem(config.settings, "role_agent_domains", ["api.openai.com", "openrouter.ai", "api.anthropic.com"])
    store = tmp_path / "pi-store"
    store.mkdir()
    (store / "auth.json").write_text(json.dumps({"openai": {"type": "api_key", "key": "sk-test"},
                                                 "google": {"type": "api_key", "key": "sk-google"},
                                                 "anthropic": {"type": "oauth", "access": "a", "refresh": "r"}}))
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(store))
    return clone


def walled_launch(clone, machine, kind, model, role="coder", verify="pytest -q"):
    machine["world"].kind = kind
    return adhoc.launch_run(clone["path"], "fix/x", "Fix the thing", clone["brief"], role=role, verify=verify,
                            model=model, agent=kind)


@pytest.mark.parametrize("kind, model", [("pi", "openai/gpt-5.4-mini"), ("omp", "openrouter/openai/gpt-5.4-nano")])
def test_a_pi_or_omp_role_starts_inside_srt_with_its_sessions_agent_dir_and_events_folder(machine, hc_clone, srt, kind, model):
    run = walled_launch(hc_clone, machine, kind, model)
    directory = runs.run_dir(run["card"])
    [argv] = machine["world"].hc_runs
    assert argv[:2] == ["/bin/zsh", "-lic"] and argv[2].startswith("env -i ")
    words = argv[4:]
    env = dict(pair.split("=", 1) for pair in run["launch"]["env"])
    assert words[words.index("/bin/srt") + 1:][:3] == [
        "--settings", str(directory / "settings.srt.json"), "--"]
    assert words[-2:] == ["--model", model] and "-e" in words and f"/bin/{kind}" in words
    assert env["TMPDIR"] == str(directory / "cache" / "tmp")
    assert env["MUSTER_EVENTS"] == str(directory / "cache" / "events")
    agent = directory / ("pi-agent" if kind == "pi" else "omp/agent")
    assert env["PI_CODING_AGENT_DIR"] == str(agent)
    launch = runs.load(run["card"])["launch"]
    assert launch["pane"] and (env["MUSTER_INBOX"], env["MUSTER_OUTBOX"]) == (launch["inbox"], launch["outbox"])
    wall = json.loads((directory / "settings.srt.json").read_text())
    assert wall["allowPty"] is True
    assert set(wall["network"]["allowedDomains"]) == {"api.openai.com", "openrouter.ai", "api.anthropic.com"}
    assert run["worktree"] in wall["filesystem"]["allowWrite"] and wall["filesystem"]["denyWrite"] == [run["worktree"] + "/.git"]
    if kind == "pi":
        text = (agent / "auth.json").read_text()
        assert "sk-test" in text and "sk-google" not in text and "refresh" not in text
    else:
        assert env["PI_CONFIG_DIR"] == omp.config_dir(directory / "omp")
        assert machine["omp_sessions"] == {omp.config_dir(directory / "omp"): [{"provider": "openrouter", "credential": {
            "type": "api_key", "key": "sk-or-test"}}]}
        assert not (agent / ".env").exists()


def test_a_claude_role_is_started_with_both_its_folders_in_the_run_folder_and_its_wall_allows_neither(
        machine, hc_clone, srt):
    run = walled_launch(hc_clone, machine, "claude", "opus")
    directory = runs.run_dir(run["card"])
    env = dict(pair.split("=", 1) for pair in run["launch"]["env"])
    launch = runs.load(run["card"])["launch"]
    assert (env["MUSTER_INBOX"], env["MUSTER_OUTBOX"]) == (launch["inbox"], launch["outbox"]) == (
        str(directory / "inbox-0"), str(directory / "outbox-0"))
    assert str(directory / "inbox-0") not in (directory / "settings.json").read_text()


@pytest.mark.parametrize("kind, model", [("pi", "openai/gpt-5.4-mini"), ("claude", "opus")])
def test_a_recovered_launch_from_before_the_inbox_saves_its_inbox_with_its_pane(machine, hc_clone, srt, kind, model):
    run = walled_launch(hc_clone, machine, kind, model)
    card, old = run["card"], runs.load(run["card"])["launch"]
    want = {k: old.pop(k) for k in ("inbox", "outbox")}
    core.save_json(runs.run_dir(card) / "run.json", {**runs.load(card), "launch": old})
    assert adhoc.recover(card, False, False) == 0
    launch = runs.load(card)["launch"]
    assert launch["pane"] and {k: launch[k] for k in want} == want


def test_an_omp_role_on_a_login_imports_its_access_token_into_the_sessions_own_store(machine, hc_clone, srt):
    run = walled_launch(hc_clone, machine, "omp", "anthropic/claude-haiku-4-5")
    root = runs.run_dir(run["card"]) / "omp"
    assert machine["omp_sessions"] == {omp.config_dir(root): [{"provider": "anthropic", "credential": {
        "type": "oauth", "access": "at-a", "expires": 4102444800000, "refresh": ""}}]}
    assert not (root / "agent" / ".env").exists() and not (root / "import.json").exists()
    assert [c for c in machine["calls"] if c[1:2] == ["token"]] == [["/bin/omp", "token", "anthropic"]]


def test_a_pi_or_omp_sessions_env_names_the_agent_dir_beside_its_settings_file(machine):
    directory = runs.run_dir("t_x")
    assert f"PI_CODING_AGENT_DIR={directory / 'pi-agent-4'}" in adhoc.role_env("t_x", "pi", None, directory / "settings-4.json")
    assert f"PI_CONFIG_DIR={omp.config_dir(directory / 'omp-4')}" in adhoc.role_env("t_x", "omp", None, directory / "settings-4.json")


@pytest.mark.parametrize("kind, model, match", [("pi", "mistral/large", "no login or API key for mistral"),
                                                ("omp", "mistral/large", "no login or API key for mistral")])
def test_a_pi_or_omp_role_with_no_usable_credential_for_its_provider_is_refused_before_any_card(
        machine, hc_clone, srt, kind, model, match):
    with pytest.raises(core.LaunchError, match=match):
        walled_launch(hc_clone, machine, kind, model)
    assert machine["made"] == [] and not machine["world"].worktrees


def test_a_pi_role_whose_model_names_no_provider_is_refused_before_any_card(machine, hc_clone, srt):
    with pytest.raises(core.LaunchError, match="provider/model"):
        walled_launch(hc_clone, machine, "pi", "gpt-5.4-mini")
    assert machine["made"] == []


def test_a_pi_role_with_no_agent_domains_is_refused_before_any_card_naming_the_setting(machine, hc_clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "role_agent_domains", [])
    with pytest.raises(core.LaunchError, match="role_agent_domains"):
        walled_launch(hc_clone, machine, "pi", "openai/gpt-5.4-mini")
    assert machine["made"] == []


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_a_model_the_person_typed_with_a_slash_still_launches_a_claude_or_codex_role(machine, hc_clone, srt, kind):
    arn = "arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.anthropic.claude-sonnet-4"  # has a "/"
    run = walled_launch(hc_clone, machine, kind, arn)
    assert run["launch"]["model"] == arn


def test_a_provider_model_from_model_names_on_a_codex_role_is_refused_before_any_card(machine, hc_clone, srt, monkeypatch):
    monkeypatch.setitem(config.settings, "model_names", ["sonnet=openai/gpt-5.4-mini"])
    with pytest.raises(core.LaunchError, match="provider/model"):
        walled_launch(hc_clone, machine, "codex", "sonnet")
    assert machine["made"] == []


@pytest.mark.parametrize("kind", ["pi", "omp"])
@pytest.mark.parametrize("crash", [False, True])
def test_herdr_starts_proved_wrapped_role_only_from_its_shell(monkeypatch, tmp_path, kind, crash):
    from muster import track
    from muster.multiplexers import SH_WRAPPER

    child = [kind] if kind == "pi" else ["/bin/sh", "-c", SH_WRAPPER, kind]
    argv = ["srt", "--settings", str(tmp_path / "settings.srt.json"), "--", *child, "--model", "provider/model"]
    shell = {"shell_pid": 10, "foreground_processes": [{"pid": 10, "argv": ["zsh"], "cwd": str(tmp_path)}]}
    group = {"shell_pid": 10, "foreground_processes": [{"pid": 11, "argv0": kind, "cwd": str(tmp_path)},
                                                        {"pid": 10, "argv0": "node", "cwd": str(tmp_path)}]}
    state = {"launched": False, "name": None}
    commands = []
    persisted = []

    def result(*args):
        commands.append(args)
        if args[:2] == ("pane", "process-info"):
            return {"process_info": group if state["launched"] else shell}
        raise ValueError("action has no JSON result")

    def action(argv):
        args = tuple(argv[1:])
        commands.append(args)
        if args[:2] == ("pane", "run"):
            assert persisted and persisted[-1]["pid"] == 10
            state["launched"] = True
            if crash:
                raise KeyboardInterrupt
        if args[:2] == ("agent", "rename"):
            state["name"] = args[-1]
        return "queued"

    def agent(target):
        if not state["launched"] or target not in ("pane", state["name"]):
            return None
        return {"agent": kind, "name": state["name"], "cwd": str(tmp_path), "agent_status": "idle", "pane_id": "pane"}

    monkeypatch.setattr(herdr, "result", result)
    monkeypatch.setattr(core, "run", action)
    monkeypatch.setattr(herdr, "agent", agent)
    monkeypatch.setattr(herdr, "processes", lambda: {10: (1, "node " + " ".join(argv)), 11: (10, f"{kind} --model provider/model")})
    monkeypatch.setattr(track, "start_time", lambda pid: f"start-{pid}")
    if crash:
        with pytest.raises(KeyboardInterrupt):
            herdr.start_agent("run-x", kind, "pane", argv, ["A=1"], clean=True,
                              checkout=str(tmp_path), save_shell=persisted.append)
        with pytest.raises(core.CommandError):
            herdr.start_agent("run-x", kind, "pane", argv, [], clean=True, checkout=str(tmp_path),
                              shell={**persisted[-1], "started": "replacement"}, save_shell=persisted.append)
        herdr.start_agent("run-x", kind, "pane", argv, [], clean=True, checkout=str(tmp_path),
                          shell=persisted[-1], save_shell=persisted.append)
    else:
        herdr.start_agent("run-x", kind, "pane", argv, ["A=1"], clean=True,
                          checkout=str(tmp_path), save_shell=persisted.append)
    assert state == {"launched": True, "name": "run-x"}
    [start] = [c for c in commands if c[:2] == ("pane", "run")]
    assert start[-1].startswith("exec env -i ") and start[-1].endswith(shlex.join(argv))
    with pytest.raises(core.CommandError):
        herdr.start_agent("run-x", kind, "pane", argv, [], clean=True)
    assert len([c for c in commands if c[:2] == ("pane", "run")]) == 1


def test_herdr_wrapped_start_rechecks_shell_after_saving_proof(monkeypatch, tmp_path):
    from muster import track

    foreground = {"pid": 10, "argv": ["zsh"], "cwd": str(tmp_path)}
    monkeypatch.setattr(herdr, "result", lambda *_: {"process_info": {"shell_pid": 10, "foreground_processes": [foreground]}})
    monkeypatch.setattr(herdr, "agent", lambda _: None)
    monkeypatch.setattr(track, "start_time", lambda _: "original")
    ticks = iter((0, 121))
    monkeypatch.setattr(herdr, "clock", lambda: next(ticks))
    sent = []
    monkeypatch.setattr(core, "run", lambda argv: sent.append(argv) or "queued")

    def save(_proof):
        foreground["argv"] = ["vim"]

    with pytest.raises(core.CommandError, match="shell changed"):
        herdr.start_agent("run-x", "pi", "pane", ["srt", "--settings", "role.json", "--", "pi"], [], clean=True,
                          checkout=str(tmp_path), save_shell=save)
    assert sent == []


def test_herdr_wrapped_start_does_not_retry_ambiguous_saved_shell(monkeypatch, tmp_path):
    from muster import track

    foreground = {"pid": 10, "argv": ["zsh"], "cwd": str(tmp_path)}
    monkeypatch.setattr(herdr, "result", lambda *_: {"process_info": {"shell_pid": 10, "foreground_processes": [foreground]}})
    monkeypatch.setattr(herdr, "agent", lambda _: None)
    monkeypatch.setattr(track, "start_time", lambda _: "original")
    ticks = iter((0, 121))
    monkeypatch.setattr(herdr, "clock", lambda: next(ticks))
    sent = []
    monkeypatch.setattr(core, "run", lambda argv: sent.append(argv) or "queued")
    shell = {"multiplexer": "herdr", "pane": "pane", "pid": 10, "started": "original"}
    with pytest.raises(core.CommandError, match="did not become ready"):
        herdr.start_agent("run-x", "pi", "pane", ["srt", "--settings", "role.json", "--", "pi"], [], clean=True,
                          checkout=str(tmp_path), shell=shell)
    assert sent == []


@pytest.fixture
def orca_machine(machine, clone, tmp_path, monkeypatch):
    from muster.multiplexers import orca
    from tests.fake_orca import OrcaWorld

    world = machine["world"] = OrcaWorld(tmp_path)
    world.kind = "codex"
    original = core.run

    def run(argv, env=None, timeout=300):
        if argv[0] in ("orca", "ps", "lsof") or (
                argv[0] == "git" and argv[3:] != ["remote", "get-url", "origin"]):
            result = world.handle(argv)
            if result is not None:
                return result
        return original(argv, env=env, timeout=timeout)

    monkeypatch.setattr(core, "run", run)
    monkeypatch.setattr(orca, "sleep", lambda _: None)
    monkeypatch.setitem(config.settings, "multiplexer", "orca")
    return world


def test_orca_codex_role_gets_only_its_private_startup_file(machine, clone, srt, orca_machine):
    from muster import launcher

    run = codex_launch(clone, machine)
    directory = runs.run_dir(run["card"])
    rec = run["launch"]
    path = launcher.startup_path(directory, rec)
    argv = json.loads((directory / "settings.json").read_text())["argv"]
    wall = next(v for v in argv if v.startswith("permissions.muster="))
    assert json.dumps(str(path)) + '="read"' in wall
    assert json.dumps(str(config.home().resolve())) + '="deny"' in wall
    assert str(path) not in roles.resolve(run)["reads"]
    assert path.read_text() == launcher.startup_prompt((directory / "brief.md").read_text())
    assert orca_machine.submitted == [launcher.startup_reference(path)]
