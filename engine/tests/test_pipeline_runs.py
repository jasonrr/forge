"""pipeline runs: `muster launch --plan` makes the run, its state file and its first walled coder session."""

import argparse
import json
import shlex
import subprocess

import pytest

import muster.adhoc as adhoc
import muster.config as config
import muster.core as core
import muster.launcher as launcher
import muster.multiplexers as multiplexers
import muster.pipeline as pipeline
import muster.runs as runs
import muster.states as states
from tests import steps, stored
from tests.fake_herdr import starts
from tests.test_role_runs import orca_machine, srt  # noqa: F401 - fixture
from tests.test_runs import clone, fire, machine  # noqa: F401 - fixtures


@pytest.fixture(autouse=True)
def lens(monkeypatch):
    monkeypatch.setattr(pipeline, "lens_text", lambda run: "- correctness: attack logic")


def plan_file(tmp_path, n=2, verify=True):
    tmp_path.mkdir(exist_ok=True)
    tasks = [f"## Task {i}\n**Do part {i}**\n\n- **Model:** haiku\n\nWrite part {i}.\n"
             + (f"\n**Verify:** `pytest -q tests/test_{i}.py`\n" if verify else "") for i in range(1, n + 1)]
    path = tmp_path / "the-plan.md"
    path.write_text("# A plan\n\n" + "\n".join(tasks))
    return path


def launch(clone, tmp_path, **kw):
    return adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan_file(clone["path"], **kw)))


def tabs(machine):
    return [c for c in machine["calls"] if c[:3] == ["herdr", "api", "layout.apply"]]


def args(**kw):
    base = {"cwd": ".", "branch": "fix/x", "title": "t", "brief": None, "plan": None, "base": None, "model": None,
            "role": None, "verify": None}
    return argparse.Namespace(**{**base, **kw})


def test_a_plan_with_a_task_without_verify_is_refused_before_any_card(machine, clone, srt, tmp_path):
    with pytest.raises(core.LaunchError, match="no Verify"):
        launch(clone, tmp_path, verify=False)
    assert not machine["made"]


@pytest.mark.parametrize("given, words", [
    ({"brief": "b", "plan": "p"}, "give one of --brief, --plan, --design or --bug"),
    ({"plan": "p", "role": "coder"}, "--plan takes no --role, --verify or --model: the plan names them"),
    ({"plan": "p", "verify": "x"}, "--plan takes no --role, --verify or --model: the plan names them"),
    ({}, "give one of --brief, --plan, --design or --bug"),
])
def test_launch_refuses_a_wrong_mix_of_brief_and_plan(given, words, capsys):
    assert adhoc.launch(args(**given)) == 1
    assert capsys.readouterr().err.strip() == f"muster launch: {words}"


def test_a_plan_launches_a_pipeline_run_and_its_first_coder_session(machine, clone, srt, tmp_path):
    run = launch(clone, tmp_path)
    directory = runs.run_dir(run["card"])
    saved = json.loads((directory / "run.json").read_text())
    assert {k: v for k, v in saved.items() if k != "state"} == {k: v for k, v in run.items() if k != "state"}
    assert run["state"] == "working" and saved["state"]["name"] == "working"  # the launch's outcome, the stored state
    assert run["pipeline"] is True and run["role"] == "coder"
    assert run["verify"] == "pytest -q tests/test_1.py" and run["launched"] is True
    state = pipeline.load(run["card"])
    assert [t["state"] for t in state["tasks"]] == ["pending", "pending"]
    assert state["step"] == "coder" and state["seq"] == 1
    [session] = state["sessions"]
    assert session["prompt"]["state"] in multiplexers.DELIVERED and session["role"] == "coder" and session["model"] == "haiku"
    assert run["launch"] == session and run["pane"] == session["pane"]
    [sent] = machine["world"].submitted
    assert "Write part 1." in sent and "Write part 2." not in sent and "(coder)" in sent
    assert (directory / "plan.md").read_text().startswith("# A plan")
    assert "Write part 1." in (directory / "caller-brief.md").read_text()
    for name in ("settings-1.json", "settings.json"):
        settings = json.loads((directory / name).read_text())
        assert settings["sandbox"]["filesystem"]["allowWrite"] == [run["worktree"], str(directory / "cache")]
        assert settings["sandbox"]["network"]["allowLocalBinding"] is False
    assert session["settings"] == str(directory / "settings-1.json")


def test_a_run_json_that_fails_to_save_leaves_no_steps_record(machine, clone, srt, tmp_path, monkeypatch):
    real = core.save_json

    def save(path, data):
        if path.name == "run.json":
            raise OSError("disk full")
        real(path, data)
    monkeypatch.setattr(core, "save_json", save)
    with pytest.raises(OSError):
        launch(clone, tmp_path)
    [card] = machine["made"]
    assert (runs.run_dir(card) / "plan.md").is_file()  # the steps record is in run.json: no half run (#380)
    assert not (runs.run_dir(card) / "run.json").exists() and not (runs.run_dir(card) / "pipeline.json").exists()


def test_a_second_session_opens_its_own_tab_with_the_reviewers_wall_and_both_close(machine, clone, srt, tmp_path):
    card = launch(clone, tmp_path)["card"]
    run, state, directory = runs.load(card), pipeline.load(card), runs.run_dir(card)
    with launcher.launch_lock(directory):
        pipeline.start_session(run, state, "reviewer", "sonnet", "Review it.", out="/x/findings.json",
                               label="t1-reviewer")
    first, second = state["sessions"]
    assert second["workspace"] == first["workspace"] and second["path"] == first["path"] == run["worktree"]
    assert second["pane"] != first["pane"] and second["name"] != first["name"] and len(tabs(machine)) == 2
    assert second["prompt"]["state"] in multiplexers.DELIVERED and second["out"] == "/x/findings.json"
    assert pipeline.load(card)["sessions"] == state["sessions"] and runs.load(card)["launch"] == second
    settings = json.loads((directory / "settings-2.json").read_text())
    assert settings["sandbox"]["network"]["allowLocalBinding"] is True
    assert not [rule for rule in settings["permissions"]["allow"] if rule.startswith(f"Edit(/{run['worktree']}")]
    with launcher.launch_lock(directory):
        pipeline.close_sessions(run, state)
    closed = [c[3] for c in machine["calls"] if c[:3] == ["herdr", "pane", "close"]]
    assert closed == [first["pane"], second["pane"]] and pipeline.load(card)["sessions"] == []


def test_a_tab_that_will_not_close_does_not_stop_the_others(machine, clone, srt, tmp_path):
    card = launch(clone, tmp_path)["card"]
    run, state = runs.load(card), pipeline.load(card)
    state["sessions"].insert(0, {**state["sessions"][0], "pane": "w9:gone"})
    machine["world"].panes["w9:gone"] = "w9"
    real = multiplexers.get("herdr").close_tab

    def close(pane):
        if pane == "w9:gone":
            raise core.CommandError("herdr pane close: exit 1")
        real(pane)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(multiplexers.get("herdr"), "close_tab", close)
        with launcher.launch_lock(runs.run_dir(card)):
            pipeline.close_sessions(run, state)
    assert machine["world"].panes.get(run["pane"]) is None and state["sessions"] == []


def test_begin_twice_starts_one_session(machine, clone, srt, tmp_path):
    card = launch(clone, tmp_path)["card"]
    with launcher.launch_lock(runs.run_dir(card)):
        pipeline.begin(runs.load(card), pipeline.load(card))
    assert len(pipeline.load(card)["sessions"]) == 1 and len(tabs(machine)) == 1


def test_ensure_sessions_finishes_a_session_whose_agent_did_not_start(machine, clone, srt, tmp_path):
    machine["world"].start = "timeout"
    with pytest.raises(core.LaunchError, match="launch failed at agent"):
        launch(clone, tmp_path)
    [card] = machine["made"]
    assert states.blocked(card)["kind"] == "capability"
    machine["world"].start = "ready"
    run, state = runs.load(card), pipeline.load(card)
    with launcher.launch_lock(runs.run_dir(card)):
        pipeline.ensure_sessions(run, state)
    [session] = pipeline.load(card)["sessions"]
    assert session["prompt"]["state"] in multiplexers.DELIVERED and len(tabs(machine)) == 2  # the pane whose agent exited at start is closed and made again
    assert runs.load(card)["launched"] is True


def test_recover_starts_the_first_session_of_a_launch_that_failed_before_it(machine, clone, srt, tmp_path,
                                                                            monkeypatch, capsys):
    begin = pipeline.begin
    monkeypatch.setattr(pipeline, "begin", lambda run, state: (_ for _ in ()).throw(core.CommandError("herdr down")))
    with pytest.raises(core.LaunchError):
        launch(clone, tmp_path)
    [card] = machine["made"]
    assert states.blocked(card)["kind"] == "capability" and pipeline.load(card)["sessions"] == []
    monkeypatch.setattr(pipeline, "begin", begin)
    capsys.readouterr()
    assert adhoc.recover(card) == 0
    assert json.loads(capsys.readouterr().out) == {"card": card, "state": "resumed; the flush advances the pipeline"}
    [session] = pipeline.load(card)["sessions"]
    assert session["prompt"]["state"] in multiplexers.DELIVERED and states.blocked(card) is None
    assert runs.load(card)["launched"] is True


def test_advance_does_nothing_before_the_launch_finished_or_while_the_lock_is_held(machine, clone, srt, tmp_path,
                                                                                 monkeypatch):
    card = launch(clone, tmp_path)["card"]
    run = runs.load(card)
    monkeypatch.setattr(pipeline, "ensure_sessions", lambda run, state: pytest.fail("advanced"))
    pipeline.advance({**run, "launched": False})
    with steps.elsewhere(runs.run_dir(card)):
        pipeline.advance(run)


def test_advance_keeps_the_sessions_of_a_ready_run_started(machine, clone, srt, tmp_path, monkeypatch):
    card = launch(clone, tmp_path)["card"]
    seen = []
    monkeypatch.setattr(pipeline, "ensure_sessions", lambda run, state: seen.append(state["step"]))
    pipeline.advance(runs.load(card))
    assert seen == ["coder"]
    stored.block(card)
    pipeline.advance(runs.load(card))
    assert seen == ["coder"]


def test_the_flush_advances_a_pipeline_run_instead_of_reconciling_it(machine, clone, srt, tmp_path, monkeypatch):
    card = launch(clone, tmp_path)["card"]
    seen = []
    monkeypatch.setattr(pipeline, "advance", lambda run: seen.append(run["card"]))
    monkeypatch.setattr(adhoc, "reconcile", lambda run: pytest.fail("reconciled"))
    runs.flush()
    assert seen == [card]


def test_a_stop_on_a_ready_pipeline_run_is_delivered_without_the_finish(machine, clone, srt, tmp_path, monkeypatch):
    card = launch(clone, tmp_path)["card"]
    monkeypatch.setattr(adhoc, "finish", lambda run: pytest.fail("finished"))
    fire(monkeypatch, "stop", card=card)
    runs.drain(card)
    assert runs.pending(card) == [] and states.stored(card)["name"] == "working" and states.blocked(card) is None


def test_recover_passes_resend_and_adopt_to_a_session_whose_prompt_is_not_delivered(machine, clone, srt, tmp_path,
                                                                                    monkeypatch):
    machine["world"].start = "timeout"
    with pytest.raises(core.LaunchError):
        launch(clone, tmp_path)
    [card] = machine["made"]
    machine["world"].start = "ready"
    seen = []
    real = pipeline.ensure_sessions
    monkeypatch.setattr(pipeline, "ensure_sessions", lambda run, state: (
        seen.append([(r.get("resend"), r.get("adopt")) for r in state["sessions"]]), real(run, state))[1])
    assert adhoc.recover(card, resend=True, adopt=True) == 0
    assert seen == [[(True, True)]]


def test_recover_marks_a_run_launched_when_no_session_needed_launching(machine, clone, srt, tmp_path):
    card = launch(clone, tmp_path)["card"]
    run = runs.load(card)
    core.save_json(runs.run_dir(card) / "run.json", {**run, "launched": False})  # a crash before launched was saved
    assert adhoc.recover(card) == 0
    assert runs.load(card)["launched"] is True


def test_take_drafts_removes_only_an_unchanged_file_git_neither_tracks_nor_ignores(tmp_path):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    run = {"card": "t_1", "clone": str(repo), "plan": "docs/plans/x.md", "design": "docs/decisions/x.md"}
    directory = runs.run_dir("t_1")
    directory.mkdir(parents=True)
    plan, design = repo / run["plan"], repo / run["design"]
    for path, name in ((plan, "plan.md"), (design, "design.md")):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"one\r\ntwo\r\n")  # both sides are read as text
        (directory / name).write_text("one\ntwo\n")

    design.write_text("edited\n")
    adhoc.take_drafts(run)
    assert not plan.exists() and design.exists()

    design.write_text("one\ntwo\n")
    (repo / ".gitignore").write_text("docs/decisions/\n")
    adhoc.take_drafts(run)  # its plan is gone already
    assert design.exists()

    (repo / ".gitignore").unlink()
    subprocess.run(["git", "-C", str(repo), "add", run["design"]], check=True)
    adhoc.take_drafts(run)
    assert design.exists()

    subprocess.run(["git", "-C", str(repo), "rm", "-q", "--cached", run["design"]], check=True)
    (directory / "design.md").rename(directory / "kept.md")  # no copy: logged, never raised
    adhoc.take_drafts(run)
    assert design.exists()

    (directory / "kept.md").rename(directory / "design.md")
    adhoc.take_drafts(run)
    assert not design.exists()


def test_take_drafts_removes_an_unchanged_mockup_and_its_empty_folder(tmp_path):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    paths = ["docs/decisions/x-mockup/a.html"]
    run = {"card": "t_1", "clone": str(repo), "mockups": paths}
    copy, draft = runs.run_dir("t_1") / "mockups" / "a.html", repo / paths[0]
    for path in (copy, draft):
        path.parent.mkdir(parents=True)
    copy.write_text("one\n")

    draft.write_text("edited\n")
    adhoc.take_drafts(run)
    assert draft.exists()

    draft.write_text("one\n")
    adhoc.take_drafts(run)
    assert not draft.parent.exists()


def test_the_drafts_are_taken_when_the_launch_or_its_recover_has_worked(machine, clone, srt, tmp_path, monkeypatch):
    taken, begin = [], pipeline.begin
    monkeypatch.setattr(adhoc, "take_drafts", lambda run: taken.append(run["plan"]))
    monkeypatch.setattr(pipeline, "begin", lambda run, state: (_ for _ in ()).throw(core.CommandError("herdr down")))
    with pytest.raises(core.LaunchError):
        launch(clone, tmp_path)
    [card] = machine["made"]
    assert adhoc.recover(card) == 1 and taken == []
    monkeypatch.setattr(pipeline, "begin", begin)
    assert adhoc.recover(card) == 0 and taken == ["docs/plans/the-plan.md"]
    adhoc.launch_run(clone["path"], "fix/y", "Build it", None, plan=str(plan_file(clone["path"])))
    assert taken == ["docs/plans/the-plan.md"] * 2


def lens_repo(tmp_path, lenses=None):
    """A repo whose origin/main ref holds one commit, with docs/review-lenses.md in it when `lenses` is given."""
    repo = tmp_path / "lens-repo"
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    if lenses is not None:
        (repo / "docs").mkdir()
        (repo / "docs" / "review-lenses.md").write_text(lenses)
        subprocess.run([*git, "add", "docs/review-lenses.md"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "base"], check=True)
    subprocess.run([*git, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    return repo, {"card": "t_lens01", "base": "main", "tree_git_dir": str(repo / ".git"), "worktree": str(repo)}


@pytest.fixture
def logged(monkeypatch):
    lines = []
    monkeypatch.setattr(runs, "log", lines.append)
    return lines


def test_review_lenses_reads_the_file_at_the_base(tmp_path, logged):
    _, run = lens_repo(tmp_path, lenses="- care: be kind\n")
    assert pipeline.review_lenses(run) == "- care: be kind\n" and logged == []


def test_a_lenses_file_missing_at_the_base_is_silent(tmp_path, logged):
    _, run = lens_repo(tmp_path)
    assert pipeline.review_lenses(run) is None and logged == []


def test_a_lenses_file_only_on_disk_is_silent(tmp_path, logged):
    repo, run = lens_repo(tmp_path)
    (repo / "docs").mkdir()
    (repo / "docs" / "review-lenses.md").write_text("- edited by the coder\n")
    assert pipeline.review_lenses(run) is None and logged == []


def test_a_broken_repo_reading_the_lenses_is_logged(tmp_path, logged):
    _, run = lens_repo(tmp_path)
    run["tree_git_dir"] = str(tmp_path / "no-such-git-dir")
    assert pipeline.review_lenses(run) is None
    assert len(logged) == 1 and "t_lens01" in logged[0] and "exit" in logged[0]


def test_a_failed_git_call_reading_the_lenses_is_logged(monkeypatch, logged):
    def fail(argv, env=None, timeout=300):
        raise core.CommandError("git --git-dir /x: exit 128\nfatal: unable to read tree 0123abc")
    monkeypatch.setattr(core, "run", fail)
    run = {"card": "t_lens02", "base": "main", "tree_git_dir": "/x/.git", "worktree": "/x"}
    assert pipeline.review_lenses(run) is None
    assert len(logged) == 1 and "t_lens02" in logged[0] and "unable to read tree 0123abc" in logged[0]


@pytest.mark.parametrize("stderr", [
    "fatal: path 'docs/review-lenses.md' does not exist in 'origin/main'",
    "fatal: path 'docs/review-lenses.md' exists on disk, but not in 'origin/main'"])
def test_both_git_wordings_for_a_missing_lenses_file_are_silent(monkeypatch, logged, stderr):
    def fail(argv, env=None, timeout=300):
        raise core.CommandError(f"git --git-dir /x: exit 128\n{stderr}")
    monkeypatch.setattr(core, "run", fail)
    run = {"card": "t_lens03", "base": "main", "tree_git_dir": "/x/.git", "worktree": "/x"}
    assert pipeline.review_lenses(run) is None and logged == []


def test_git_reads_the_lenses_in_the_c_locale(monkeypatch, logged):
    """git's missing-file wording is matched in English: a translated git must not print it in another language."""
    seen = []
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setenv("LC_MESSAGES", "de_DE.UTF-8")
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: seen.append(env) or "- care: be kind\n")
    run = {"card": "t_lens04", "base": "main", "tree_git_dir": "/x/.git", "worktree": "/x"}
    assert pipeline.review_lenses(run) == "- care: be kind\n"
    [env] = seen
    assert env["LC_ALL"] == "C" and env["GIT_CONFIG_GLOBAL"] == "/dev/null" and env["GIT_CONFIG_NOSYSTEM"] == "1"


def test_a_claude_pipeline_ignores_model_names(machine, clone, srt, tmp_path, monkeypatch):
    monkeypatch.setitem(config.settings, "model_names", ["haiku=gpt-small"])
    run = launch(clone, tmp_path)
    assert pipeline.load(run["card"])["sessions"][0]["model"] == "haiku"
    assert run["launch"]["model"] == "haiku"


def test_a_missing_model_name_leaves_the_session_counter_alone(machine, clone, srt, tmp_path, monkeypatch):
    run = launch(clone, tmp_path)
    run, state = runs.load(run["card"]), pipeline.load(run["card"])
    run["launch"] = {**run["launch"], "kind": "codex"}  # as a codex run's record reads; model_names is empty
    seq = state["seq"]
    with launcher.launch_lock(runs.run_dir(run["card"])):
        with pytest.raises(core.LaunchError, match=r"model_names.*sonnet"):
            pipeline.start_session(run, state, "reviewer", "sonnet", "Review it.", out="/x/f.json")
    assert state["seq"] == seq and len(state["sessions"]) == 1


def test_a_codex_pipeline_with_a_model_name_missing_is_refused_before_any_card(machine, clone, srt, tmp_path, monkeypatch):
    machine["world"].kind = "codex"
    monkeypatch.setitem(config.settings, "model_names", ["haiku=gpt-small"])  # sonnet: branch fix, reviewer default
    with pytest.raises(core.LaunchError, match=r"model_names.*sonnet"):
        adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan_file(clone["path"])), agent="codex")
    assert not machine["made"]
    assert not machine["world"].worktrees


def test_every_session_of_a_codex_run_keeps_the_codex_home_it_was_launched_with(machine, clone, srt, tmp_path, monkeypatch):
    machine["world"].kind = "codex"
    monkeypatch.setitem(config.settings, "model_names", ["haiku=a", "sonnet=b", "opus=c"])
    login = tmp_path / "login"
    login.mkdir()
    (login / "config.toml").write_text('[mcp_servers.exa]\ncommand = "exa"\n')
    monkeypatch.setenv("CODEX_HOME", str(login))
    run = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan_file(clone["path"])), agent="codex")
    assert runs.load(run["card"])["codex_home"] == str(login.resolve())
    monkeypatch.delenv("CODEX_HOME")  # a later session by cron: another environment
    run, state, directory = runs.load(run["card"]), pipeline.load(run["card"]), runs.run_dir(run["card"])
    with launcher.launch_lock(directory):
        rec = pipeline.start_session(run, state, "reviewer", "sonnet", "Review it.", out="/x/findings.json",
                                     label="t1-reviewer")
    assert dict(p.split("=", 1) for p in rec["env"])["CODEX_HOME"] == str(login.resolve())
    argv = json.loads((directory / f"settings-{state['seq']}.json").read_text())["argv"]
    wall = next(v for v in argv if v.startswith("permissions.muster="))
    assert json.dumps(str(login.resolve())) + '="deny"' in wall
    assert next(v for v in argv if v.startswith("mcp_servers=")) == 'mcp_servers={"exa"={enabled=false}}'


def test_every_codex_session_gets_the_mapped_model(machine, clone, srt, tmp_path, monkeypatch):
    machine["world"].kind = "codex"
    monkeypatch.setitem(config.settings, "model_names", ["haiku=gpt-small", "sonnet=gpt-mid", "opus=gpt-big"])
    run = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan_file(clone["path"])), agent="codex")
    run, state, directory = runs.load(run["card"]), pipeline.load(run["card"]), runs.run_dir(run["card"])
    assert state["sessions"][0]["model"] == "gpt-small"  # the plan's Model: haiku
    with launcher.launch_lock(directory):
        pipeline.start_session(run, state, "reviewer", "sonnet", "Review it.", out="/x/findings.json",
                               label="t1-reviewer")
    assert state["sessions"][1]["model"] == "gpt-mid"
    made = starts(machine["calls"])
    assert [c[c.index("-m") + 1] for c in made] == ["gpt-small", "gpt-mid"]


@pytest.mark.parametrize("kind", ["plan", "design"])
@pytest.mark.parametrize("entry", ["outside", "final-link", "parent-link", "fifo", "encoding"])
def test_launch_refuses_unsafe_document_before_any_card(machine, clone, srt, tmp_path, kind, entry):
    import os

    from tests.test_pipeline_text import read_bounded

    root = clone["path"]
    root.mkdir()
    outside = plan_file(tmp_path)
    source = root / outside.name
    if entry == "outside":
        source = outside
    elif entry == "final-link":
        source.symlink_to(outside)
    elif entry == "parent-link":
        parent = root / "parent"
        parent.symlink_to(tmp_path)
        source = parent / outside.name
    elif entry == "fifo":
        os.mkfifo(source)
    else:
        source.write_bytes(b"\xff")

    def refusal(path):
        try:
            adhoc.launch_run(root, "fix/x", "Build it", None, **{kind: str(path)})
        except core.LaunchError as error:
            return str(error)
        return ""

    assert read_bounded(refusal, source)
    assert not machine["made"]


def test_launch_path_bases_are_explicit(machine, clone, srt, tmp_path, monkeypatch, capsys):
    from muster import cli

    parser = argparse.ArgumentParser()
    cli.setup(parser)
    with pytest.raises(SystemExit) as result:
        parser.parse_args(["launch", "--help"])
    assert result.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    assert help_text.count("relative to --cwd") == 2
    assert "relative to the shell's folder" in help_text

    monkeypatch.chdir(tmp_path)
    root = clone["path"]
    plan_file(root)
    (tmp_path / "the-plan.md").write_text("Bug report in the shell folder.")
    assert adhoc.launch(args(cwd=str(root), plan="the-plan.md")) == 0
    capsys.readouterr()
    assert adhoc.launch(args(cwd=str(root), branch="fix/y", bug="the-plan.md")) == 0
    card = json.loads(capsys.readouterr().out)["card"]
    assert "Bug report in the shell folder." in (runs.run_dir(card) / "caller-brief.md").read_text()


def test_absolute_plan_reached_through_the_supplied_clone_alias(machine, clone, srt, tmp_path):
    plan_file(clone["path"])
    alias = tmp_path / "clone-alias"
    alias.symlink_to(clone["path"], target_is_directory=True)
    result = adhoc.launch_run(alias, "fix/x", "Build it", None, plan=str(alias / "the-plan.md"))
    assert result["clone"] == str(clone["path"])


def test_recovery_launch_links_and_session_saved_together(machine, clone, srt, tmp_path, monkeypatch):
    machine["world"].start = "timeout"
    with pytest.raises(core.LaunchError):
        launch(clone, tmp_path)
    [card] = machine["made"]
    run, state = runs.load(card), pipeline.load(card)
    rec = state["sessions"][0]
    rec["multiplexer"] = "tmux"

    def ensure(rec, save, *args, **kwargs):
        rec["tmux_intent"] = {"session": "muster-abcd"}
        save(rec)
        raise RuntimeError("interrupted")

    monkeypatch.setattr(launcher, "ensure", ensure)
    save_steps = runs.save_steps
    monkeypatch.setattr(runs, "save_steps", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("before write")))
    with launcher.launch_lock(runs.run_dir(card)), pytest.raises(RuntimeError, match="before write"):
        pipeline.ensure_sessions(run, state)
    persisted = runs.load(card)
    assert persisted["launch"] == persisted["pipeline_state"]["sessions"][0]
    assert "tmux_intent" not in persisted["launch"]
    monkeypatch.setattr(runs, "save_steps", save_steps)
    with launcher.launch_lock(runs.run_dir(card)), pytest.raises(RuntimeError, match="interrupted"):
        pipeline.ensure_sessions(run, state)
    persisted = runs.load(card)
    assert persisted["launch"] == persisted["pipeline_state"]["sessions"][0]
    assert persisted["launch"]["tmux_intent"] == {"session": "muster-abcd"}


def test_orca_codex_pipeline_gives_each_session_its_own_startup_read(machine, clone, srt, orca_machine, monkeypatch):
    monkeypatch.setitem(config.settings, "model_names", ["haiku=a", "sonnet=b", "opus=c"])
    run = adhoc.launch_run(clone["path"], "fix/x", "Build it", None, plan=str(plan_file(clone["path"])), agent="codex")
    card = run["card"]
    directory = runs.run_dir(card)
    state = pipeline.load(card)
    with launcher.launch_lock(directory):
        for role in ("reviewer", "reviewer", "orchestrator"):
            pipeline.start_session(run, state, role, "sonnet", "Separate task.")
    records = [*state["sessions"], state["orchestrator"]]
    paths = [launcher.startup_path(directory, rec) for rec in records]
    assert len(set(paths)) == 4
    for rec, path in zip(records, paths, strict=True):
        argv = json.loads((directory / rec["settings"]).read_text())["argv"]
        wall = next(v for v in argv if v.startswith("permissions.muster="))
        assert json.dumps(str(path)) + '="read"' in wall
        assert all(str(other) not in wall for other in paths if other != path)
    mirror = json.loads((directory / "settings.json").read_text())
    assert mirror == json.loads((directory / records[-2]["settings"]).read_text())
    assert orca_machine.submitted == []  # each reference is a start argument, never typed after it
    for path in paths:
        ref = launcher.startup_reference(path)
        assert [shlex.split(t)[-2:] for t in orca_machine.typed if t.endswith(shlex.quote(ref))] == [["--", ref]]
