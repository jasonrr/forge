"""pipeline design runs: `muster launch --design` has a walled planner write the plan, one walled reviewer judges
it, muster commits it with its design, then the plan's tasks run as for --plan."""

import json
import os
import re
from pathlib import Path

import pytest

import muster.adhoc as adhoc
import muster.config as config
import muster.core as core
import muster.pipeline as pipeline
import muster.publish as publish
import muster.runs as runs
import muster.sandbox as sandbox
import muster.states as states
from tests import steps
from tests.test_pipeline_loop import (
    PLAN,
    PR,
    advance,
    answer,
    brief,
    fakes,
    findings,
    findings_of,
    pipe,  # noqa: F401 - fixture
    requests,
    run,
    settle,
    state,
    to_review,
)
from tests.test_pipeline_runs import args
from tests.test_pipeline_text import read_bounded
from tests.test_role_runs import srt  # noqa: F401 - fixture
from tests.test_runs import clone, machine  # noqa: F401 - fixtures

NAME = "2026-11-28-x.md"
DESIGN = "# Design X\n\nBuild part one and part two.\n"
TASK_1_VERIFY = "pytest -q tests/test_1.py"


def files(root):
    root = Path(root)
    return sorted(str(f.relative_to(root)) for f in root.rglob("*") if f.is_file() or f.is_symlink())


@pytest.fixture
def env(machine, clone, srt, tmp_path, monkeypatch):
    """The pipe fakes, plus git as an accept sees it: stage takes every file under the worktree's docs/ that no
    commit holds yet, the plan's commit takes what is staged, a comment posts once per marker, and the origin's copy
    of the design is p["origin"] and of the plan p["origin_plan"] (None: not there)."""
    p = fakes(machine, srt, monkeypatch)
    p.update(clone=clone, design=clone["path"] / NAME, origin=None, origin_plan=None, origin_mockups={}, ignored=[], indexed=[],
             committed=set(), resets=0)
    clone["path"].mkdir(exist_ok=True)
    p["design"].write_text(DESIGN)
    real_run, inner = core.run, sandbox.run

    def fake_run(argv, env=None, timeout=300):
        if argv[:2] == ["git", "-C"] and argv[3:4] == ["show"]:
            copy = p["origin_plan"] if "/docs/plans/" in argv[4] or ":docs/plans/" in argv[4] else p["origin"]
            if "-mockup/" in argv[4]:
                copy = p["origin_mockups"].get(argv[4].rsplit("/", 1)[1])
            if copy is None:
                raise core.CommandError("git -C x: exit 128\nfatal: path does not exist")
            return copy
        if argv[:2] == ["git", "-C"] and argv[3:5] == ["check-ignore", "-q"]:
            if argv[-1] not in p["ignored"]:
                raise core.CommandError("git -C x: exit 1\n")
            return ""
        if argv[:2] == ["git", "-C"] and argv[3:5] == ["cat-file", "-e"]:
            if not p.get("plan_on_base"):
                raise core.CommandError("git -C x: exit 128\nfatal: path does not exist")
            return ""
        if argv[0] == "git" and argv[-4:] == ["diff", "--cached", "--name-only", "-z"]:
            return "".join(f + "\0" for f in p["indexed"])
        if argv[0] == "git" and argv[-2:] == ["reset", "-q"]:
            p["indexed"], p["resets"] = [], p["resets"] + 1
            return ""
        return real_run(argv)
    monkeypatch.setattr(core, "run", fake_run)

    def listing(command, cwd, contract, directory, name):  # role_prepare's list of what is untracked
        out = inner(command, cwd, contract, directory, name)
        return out + "".join(f"?? {f}\0" for f in files(cwd)) if name == "untracked" else out
    monkeypatch.setattr(sandbox, "run", listing)

    def stage(run):
        p["calls"].append("stage")
        p["indexed"] = [f for f in files(Path(run["worktree"])) if f.startswith("docs/") and f not in p["committed"]]

    task_commit = publish.publish

    def commit(run, message=None, draft=False, pr_body=None):
        if not message.startswith("plan: "):  # a task's commit, as for --plan
            return task_commit(run, message, draft, pr_body)
        p["plan_commits"].append(message)
        if run.get("plan"):
            p["plan_text_at_commit"] = (runs.run_dir(run["card"]) / "plan.md").read_text()
        p["calls"].append("publish")
        if p["indexed"]:
            p["commits"].append({"message": message, "draft": draft, "body": pr_body, "files": sorted(p["indexed"])})
            p["committed"] |= set(p["indexed"])
            p["indexed"] = []

    def comment(run, text, marker):
        if marker not in [m for m, _ in p["comments"]]:
            p["comments"].append((marker, text))
    monkeypatch.setattr(publish, "stage", stage)
    monkeypatch.setattr(publish, "publish", commit)
    monkeypatch.setattr(publish, "comment", comment)
    return p


def launch(p, design=None):
    return adhoc.launch_run(p["clone"]["path"], "fix/x", "Build it", None, design=str(design or p["design"]))


@pytest.fixture
def dz(env):
    """A launched --design run: its planner is at work."""
    env["card"] = launch(env)["card"]
    return env


def plan_file(p):
    return Path(run(p)["worktree"]) / "docs" / "plans" / NAME


def write_plan(p, text=PLAN):
    plan_file(p).write_text(text)


def planned(p):
    write_plan(p)
    settle(p)
    assert state(p)["step"] == "plan-review"


def reviewed(p, *per_lens):
    for i, severities in enumerate(per_lens):
        findings_of(p, i, *severities)
    settle(p)


def accepted(p):
    planned(p)
    reviewed(p, ())
    assert state(p)["step"] == "coder"


# The helpers


def test_plan_path_is_under_the_worktrees_docs_plans():
    assert pipeline.plan_path({"worktree": "/wt"}, {"design": NAME}) == Path("/wt/docs/plans") / NAME


@pytest.mark.parametrize("make, why", [
    (lambda f: None, "no plan file was written"),
    (lambda f: f.mkdir(), "no plan file was written"),
    (lambda f: f.write_bytes(b"x" * (pipeline.PLAN_MAX + 1)), "the plan file is over 256 KB"),
    (lambda f: f.write_bytes(b"\xff\xfe## Task 1"), "the plan file is not text"),
    (lambda f: os.symlink(f.with_name("real.md"), f), "no plan file was written"),
    (lambda f: os.mkfifo(f), "no plan file was written"),
])
def test_read_plan_refuses_with_a_reason(tmp_path, make, why):
    f = tmp_path / NAME
    f.with_name("real.md").write_text(PLAN)
    make(f)
    assert read_bounded(pipeline.read_plan, f) == (None, why)


def test_read_plan_reads_a_plan(tmp_path):
    (tmp_path / NAME).write_text(PLAN)
    assert pipeline.read_plan(tmp_path / NAME) == (PLAN, None)


def test_planner_brief():
    assert pipeline.planner_brief(NAME) == (f"Write the implementation plan for the approved design "
                                            f"`docs/decisions/{NAME}` to `docs/plans/{NAME}`. Build every "
                                            f"requirement the design states; cut none.")
    full = pipeline.planner_brief(NAME, "> fix this", "my note")
    marks = ["## What must be fixed before this plan is done", pipeline.DATA_NOTE, "> fix this",
             "## A note from the human\n\nmy note"]
    assert [full.index(m) for m in marks] == sorted(full.index(m) for m in marks)


def test_plan_review_brief_gives_the_repos_rules_only_to_the_adversary():
    ambiguity, adversary = pipeline.LEGACY_PLAN_LENSES
    text = pipeline.plan_review_brief(ambiguity, NAME, "/o.json", "- rule: x", "n")
    assert f"`docs/plans/{NAME}`" in text and f"`docs/decisions/{NAME}`" in text and "/o.json" in text
    assert f"ambiguity: {ambiguity[1]}" in text and f"docs/plans/{NAME}:<line>" in text
    assert "- rule: x" not in text and text.endswith("## A note from the human\n\nn")
    text = pipeline.plan_review_brief(adversary, NAME, "/o.json", "- rule: x")
    assert "## The repo's rules\n\n- rule: x" in text and f"adversary: {adversary[1]}" in text


# Launch


@pytest.mark.parametrize("given, words", [
    ({"design": "d", "plan": "p"}, "give one of --brief, --plan, --design or --bug"),
    ({"design": "d", "brief": "b"}, "give one of --brief, --plan, --design or --bug"),
    ({"design": "d", "role": "coder"}, "--design takes no --role, --verify or --model: the plan names them"),
    ({"design": "d", "model": "opus"}, "--design takes no --role, --verify or --model: the plan names them"),
    ({"bug": "b", "plan": "p"}, "give one of --brief, --plan, --design or --bug"),
    ({"bug": "b", "role": "debugger"}, "--bug takes no --role, --verify or --model: the plan names them"),
])
def test_launch_refuses_a_design_with_another_input(given, words, capsys):
    assert adhoc.launch(args(**given)) == 1
    assert capsys.readouterr().err.strip() == f"muster launch: {words}"


@pytest.mark.parametrize("name, text, words", [
    (".x.md", DESIGN, "the design's file name must be plain and end in .md"),
    ("x.txt", DESIGN, "the design's file name must be plain and end in .md"),
    ("a b.md", DESIGN, "the design's file name must be plain and end in .md"),
    (NAME, " \n", "is empty"),
    (NAME, "x" * (pipeline.PLAN_MAX + 1), "over 256 KB"),
    (NAME, "é" * (pipeline.PLAN_MAX // 2 + 1), "over 256 KB"),  # under 256K characters, over 256 KB
])
def test_a_bad_design_is_refused_before_any_card(env, tmp_path, name, text, words):
    (env["clone"]["path"] / "d").mkdir()
    design = env["clone"]["path"] / "d" / name
    design.write_text(text)
    with pytest.raises(core.LaunchError, match=words):
        launch(env, design)
    assert not env["machine"]["made"]


def test_a_missing_design_is_refused_before_any_card(env, tmp_path):
    with pytest.raises(core.LaunchError):
        launch(env, env["clone"]["path"] / "gone.md")
    assert not env["machine"]["made"]


def test_a_design_that_differs_from_the_one_on_the_base_is_refused(env):
    env["origin"] = "# An older design\n"
    with pytest.raises(core.LaunchError, match=f"docs/decisions/{NAME} on origin/main differs from the file given: "
                                                 f"push the approved version first"):
        launch(env)
    assert not env["machine"]["made"]
    env["origin"] = DESIGN
    assert launch(env)["pipeline"] is True


def test_a_plan_of_that_name_already_on_the_base_is_refused(env):
    env["plan_on_base"] = True
    with pytest.raises(core.LaunchError, match=f"docs/plans/{NAME} is already on origin/main: use --plan with it"):
        launch(env)
    assert not env["machine"]["made"]


def test_a_design_launches_a_planner(dz):
    s, r, directory = state(dz), run(dz), runs.run_dir(dz["card"])
    assert s["tasks"] == [] and s["step"] == "plan" and s["design"] == NAME
    assert r["design"] == "docs/decisions/" + NAME and "plan" not in r
    assert s["plan_rounds"] == 0 and s["plan_skipped"] is False
    assert r["pipeline"] is True and r["role"] == "coder" and r["verify"] == "true"
    assert (directory / "design.md").read_text() == DESIGN and not (directory / "plan.md").exists()
    [rec] = s["sessions"]
    assert rec["role"] == "planner" and rec["model"] == "opus"
    settings = json.loads((directory / "settings-1.json").read_text())
    allow = settings["permissions"]["allow"]
    tree_edits = [rule for rule in allow if rule.startswith("Edit(") and r["worktree"] in rule]
    assert tree_edits == [f"Edit(/{r['worktree']}/docs/plans/**)"]
    worktree = Path(r["worktree"])
    assert (worktree / "docs" / "decisions" / NAME).read_text() == DESIGN and (worktree / "docs" / "plans").is_dir()
    assert not [e for e in json.loads((directory / "untracked.json").read_text()) if NAME in e]
    assert f"approved design `docs/decisions/{NAME}`" in (directory / "caller-brief.md").read_text()
    assert f"approved design `docs/decisions/{NAME}`" in brief(dz)


MOCKUPS = "docs/decisions/2026-11-28-x-mockup"
MOCKUP_PATHS = [f"{MOCKUPS}/a.html", f"{MOCKUPS}/b.md"]


def mockups(p, names=("a.html", "b.md"), folder=MOCKUPS):
    """The clone holds the design's mockup folder with these files, each with its name as its text."""
    made = Path(p["clone"]["path"]) / folder
    made.mkdir(parents=True, exist_ok=True)
    for name in names:
        (made / name).write_text(f"mockup {name}\n")
    return made


def test_a_design_launch_carries_its_mockups(env):
    folder = mockups(env, ("a.html", "b.md", "shot.png", "Bad Name.html"))
    os.symlink(folder / "a.html", folder / "l.html")
    env["design"].write_text(DESIGN + f"See `{MOCKUPS}/a.html` and `{MOCKUPS}/b.md`.\n")
    env["card"] = launch(env)["card"]
    directory, worktree = runs.run_dir(env["card"]), Path(run(env)["worktree"])
    assert run(env)["mockups"] == MOCKUP_PATHS
    assert files(directory / "mockups") == ["a.html", "b.md"]
    assert files(worktree / MOCKUPS) == ["a.html", "b.md"]
    assert (worktree / MOCKUPS / "b.md").read_text() == "mockup b.md\n"


@pytest.mark.parametrize("names, text, words", [
    ([f"m{i}.md" for i in range(13)], DESIGN, "more than 12 mockups"),
    (["a.html"], DESIGN + "docs/decisions/other-mockup/a.html\n", "names docs/decisions/other-mockup/a.html,"),
    (["a.html"], DESIGN + f"{MOCKUPS}/gone.md\n", f"names {MOCKUPS}/gone.md,"),
])
def test_a_bad_mockup_set_is_refused_before_any_card(env, names, text, words):
    mockups(env, names)
    env["design"].write_text(text)
    with pytest.raises(core.LaunchError, match=words):
        launch(env)
    assert not env["machine"]["made"]


def test_a_design_may_name_a_mockup_already_on_the_base(env):
    env["design"].write_text(DESIGN + "docs/decisions/old-mockup/old.html\n")
    env["origin_mockups"] = {"old.html": "merged\n"}
    assert launch(env)["pipeline"] is True


def test_a_longer_path_is_not_read_as_a_mockup_path(env):
    env["design"].write_text(DESIGN + "engine/docs/decisions/e-mockup/q.md x.docs/decisions/e-mockup/q.md\n")
    assert launch(env)["pipeline"] is True


@pytest.mark.parametrize("name", ["Track.html", "track_tab.html", "shot.png", "a.mdx", "a.html.bak"])
def test_a_named_path_the_run_would_not_carry_is_refused_whole(env, name):
    mockups(env)
    env["design"].write_text(DESIGN + f"See `{MOCKUPS}/{name}` for it.\n")
    with pytest.raises(core.LaunchError, match=re.escape(f"names {MOCKUPS}/{name}, which")):
        launch(env)
    assert not env["machine"]["made"]


def test_a_sentence_may_end_after_a_carried_mockup_path(env):
    mockups(env)
    env["design"].write_text(DESIGN + f"The page is {MOCKUPS}/a.html.\nBold: **{MOCKUPS}/b.md**\n")
    assert launch(env)["pipeline"] is True


@pytest.mark.parametrize("tail", [
    "*.html` files", "*", "**", "...", "…", "", ".", "{a,b}.html", "a.{html,md}",
    "a.html#top", "a.html?v=2", "a.html:12", "a.html!", "a.html;", "a.html…", "a.html—then", "a.html–then", "a.html”",
    "a.html’s look", "a.html's look", "a.html»",
])
def test_text_around_a_mockup_path_is_not_part_of_its_name(env, tail):
    mockups(env)
    env["design"].write_text(DESIGN + f"See {MOCKUPS}/{tail} for it.\n")
    assert launch(env)["pipeline"] is True


def test_a_mockup_that_git_ignores_is_refused_by_name(env):
    mockups(env)
    env["ignored"] = [f"{MOCKUPS}/a.html"]
    with pytest.raises(core.LaunchError, match=f"git ignores {MOCKUPS}/a.html"):
        launch(env)
    assert not env["machine"]["made"]
    env["origin_mockups"] = {"a.html": "mockup a.html\n"}  # already on the base: nothing to commit
    assert launch(env)["pipeline"] is True


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any folder")
def test_an_unreadable_mockup_folder_is_refused_by_name(env):
    folder = mockups(env)
    folder.chmod(0)
    try:
        with pytest.raises(core.LaunchError, match=f"{MOCKUPS} cannot be read"):
            launch(env)
    finally:
        folder.chmod(0o755)
    assert not env["machine"]["made"]


def test_a_mockup_over_the_cap_is_refused_by_name(env):
    (mockups(env, []) / "a.html").write_text("x" * 300 * 1024)
    with pytest.raises(core.LaunchError, match="the mockup a.html: .*over 256 KB"):
        launch(env)
    assert not env["machine"]["made"]


def test_a_mockup_that_differs_from_the_one_on_the_base_is_refused(env):
    mockups(env)
    env["origin_mockups"] = {"a.html": "older\n"}
    with pytest.raises(core.LaunchError, match=f"{MOCKUPS}/a.html on origin/main differs from the file given: "
                                                 f"push the approved version first"):
        launch(env)
    assert not env["machine"]["made"]
    env["origin_mockups"] = {"a.html": "mockup a.html\n"}
    assert launch(env)["pipeline"] is True


def test_a_mockup_is_never_written_where_its_folder_leaves_the_worktree(env, tmp_path, monkeypatch):
    mockups(env)
    real = adhoc.role_prepare

    def prepare(run, path, git_dir):
        out = real(run, path, git_dir)
        (tmp_path / "elsewhere").mkdir(exist_ok=True)
        if not (Path(path) / MOCKUPS).is_symlink():
            (Path(path) / "docs" / "decisions").mkdir(parents=True, exist_ok=True)
            os.symlink(tmp_path / "elsewhere", Path(path) / MOCKUPS)
        return out
    monkeypatch.setattr(adhoc, "role_prepare", prepare)
    with pytest.raises(core.LaunchError, match=f"{MOCKUPS}/a.html leaves the worktree"):
        launch(env)
    assert list((tmp_path / "elsewhere").iterdir()) == []


def test_the_design_is_never_written_where_docs_leaves_the_worktree(env, tmp_path, monkeypatch):
    real = adhoc.role_prepare

    def prepare(run, path, git_dir):
        out = real(run, path, git_dir)
        (tmp_path / "elsewhere").mkdir(exist_ok=True)
        if not (Path(path) / "docs").exists():
            os.symlink(tmp_path / "elsewhere", Path(path) / "docs")
        return out
    monkeypatch.setattr(adhoc, "role_prepare", prepare)
    with pytest.raises(core.LaunchError, match="docs/decisions or docs/plans leaves the worktree"):
        launch(env)
    assert list((tmp_path / "elsewhere").iterdir()) == []


def plan_with_design(p, tmp_path, header="d.md", name="plan.md"):
    """The clone holds docs/decisions/d.md; returns a plan file whose header names docs/decisions/<header>."""
    decided = Path(p["clone"]["path"]) / "docs" / "decisions"
    decided.mkdir(parents=True, exist_ok=True)
    (decided / "d.md").write_text(DESIGN)
    plan_md = p["clone"]["path"] / name
    plan_md.write_text(f"**Design:** `docs/decisions/{header}`\n\n" + PLAN)
    return plan_md


def launch_plan(p, branch, plan_md):
    return adhoc.launch_run(p["clone"]["path"], branch, "Build it", None, plan=str(plan_md))


def test_a_plan_run_commits_its_plan_and_design_first(env, tmp_path):
    p = env
    plan_md = plan_with_design(p, tmp_path)
    launched = launch_plan(p, "fix/y", plan_md)
    p["card"] = launched["card"]
    assert launched["plan"] == "docs/plans/plan.md" and launched["design"] == "docs/decisions/d.md"
    worktree = Path(launched["worktree"])
    assert (worktree / launched["plan"]).is_file() and (worktree / launched["design"]).read_text() == DESIGN
    (worktree / launched["plan"]).write_text("x")  # a session's edit is not in the plan commit; it is back in the worktree for the task's commit, which the reviewer reads
    settle(p)
    assert p["plan_text_at_commit"] == plan_md.read_text()
    assert p["plan_commits"] == ["plan: plan"]
    assert p["staged"] == [([], ["docs/plans/plan.md", "docs/decisions/d.md"])]
    assert p["calls"].index("stage_paths") < p["calls"].index("publish")
    assert (worktree / launched["plan"]).read_text() == "x"
    s = state(p)
    assert s["plan_committed"] is True and s["plan_link"].endswith("/docs/plans/plan.md")
    assert p["bodies"][-1] == pipeline.checklist(s["tasks"], s["plan_link"])
    assert [c["message"] for c in p["commits"]] == ["Task 1: Do part one"]
    settle(p)
    assert p["plan_commits"] == ["plan: plan"]


def test_a_plan_run_commits_its_mockups_after_its_design(env, tmp_path):
    plan_md = plan_with_design(env, tmp_path)
    mockups(env, folder="docs/decisions/d-mockup")
    env["card"] = launch_plan(env, "fix/y", plan_md)["card"]
    settle(env)
    assert env["staged"] == [([], ["docs/plans/plan.md", "docs/decisions/d.md",
                                   "docs/decisions/d-mockup/a.html", "docs/decisions/d-mockup/b.md"])]


def test_an_ignored_plan_and_design_are_not_committed_or_linked(env, tmp_path, monkeypatch):
    p = env
    p["card"] = launch_plan(p, "fix/y", plan_with_design(p, tmp_path))["card"]
    monkeypatch.setattr(publish, "ignored", lambda run, path: True)
    monkeypatch.setattr(publish, "staged", lambda run: False)  # stage_paths left both out
    monkeypatch.setattr(publish, "ahead", lambda run: False)
    settle(p)
    assert p["plan_commits"] == [] and state(p)["plan_committed"] is True and state(p)["plan_link"] is None
    assert [c["message"] for c in p["commits"]] == ["Task 1: Do part one"]


def test_a_plan_launch_without_its_design_or_with_a_bad_name(env, tmp_path):
    with pytest.raises(core.LaunchError, match="no design file"):
        launch_plan(env, "fix/z", plan_with_design(env, tmp_path, header="missing.md"))
    made = len(env["machine"]["made"])
    with pytest.raises(core.LaunchError, match="the plan's file name must be plain and end in .md"):
        launch_plan(env, "fix/v", plan_with_design(env, tmp_path, name="my plan.md"))
    assert len(env["machine"]["made"]) == made


def test_a_plan_launch_refuses_a_design_that_differs_from_the_base(env, tmp_path):
    plan_md = plan_with_design(env, tmp_path)
    env["origin"] = DESIGN + "newer\n"
    with pytest.raises(core.LaunchError, match="docs/decisions/d.md on origin/main differs from the file given: "
                                               "push the approved version first"):
        launch_plan(env, "fix/w", plan_md)
    assert not env["machine"]["made"]
    env["origin"] = DESIGN
    assert launch_plan(env, "fix/w", plan_md)["design"] == "docs/decisions/d.md"


def test_a_plan_launch_refuses_a_plan_that_differs_from_the_base(env, tmp_path):
    plan_md = plan_with_design(env, tmp_path)
    env["origin_plan"] = plan_md.read_text() + "newer\n"
    with pytest.raises(core.LaunchError, match="docs/plans/plan.md on origin/main differs from the file given: "
                                               "launch from the base's version, or push yours first"):
        launch_plan(env, "fix/w", plan_md)
    assert not env["machine"]["made"]
    env["origin_plan"] = plan_md.read_text()
    assert launch_plan(env, "fix/w", plan_md)["plan"] == "docs/plans/plan.md"


@pytest.mark.parametrize("staged, ahead, published", [(False, True, True), (False, False, False)])
def test_a_retry_publishes_a_plan_commit_that_was_not_pushed(env, tmp_path, monkeypatch, staged, ahead, published):
    """ahead False: the base already holds both files, so there is nothing to commit or push."""
    p = env
    p["card"] = launch_plan(p, "fix/y", plan_with_design(p, tmp_path))["card"]
    real, pushes = publish.publish, []

    def refused(run, message=None, draft=False, pr_body=None):
        raise core.CommandError("git push: exit 1\nrejected")
    monkeypatch.setattr(publish, "publish", refused)
    settle(p)
    assert "publishing failed" in state(p)["why"] and not state(p).get("plan_committed")

    def recorded(run, message=None, draft=False, pr_body=None):
        pushes.append(message)
        return real(run, message, draft, pr_body)
    monkeypatch.setattr(publish, "publish", recorded)
    monkeypatch.setattr(publish, "staged", lambda run: staged)  # the commit was made before the push was refused
    monkeypatch.setattr(publish, "ahead", lambda run: ahead)
    answer(p, "Retry")
    advance(p)
    settle(p)
    assert state(p)["plan_committed"] is True
    assert [m for m in pushes if m.startswith("plan: ")] == (["plan: plan"] if published else [])


def test_a_refused_plan_commit_keeps_the_sessions_edit(env, tmp_path, monkeypatch):
    p = env
    launched = launch_plan(p, "fix/y", plan_with_design(p, tmp_path))
    p["card"] = launched["card"]
    plan_md = Path(launched["worktree"]) / launched["plan"]
    plan_md.write_text("x")

    def refused(run, message=None, draft=False, pr_body=None):
        raise core.CommandError("git push: exit 1\nrejected")
    monkeypatch.setattr(publish, "publish", refused)
    settle(p)
    assert "publishing failed" in state(p)["why"] and plan_md.read_text() == "x"


def test_a_session_after_the_plan_commit_does_not_write_the_plan_again(env, tmp_path):
    p = env
    launched = launch_plan(p, "fix/y", plan_with_design(p, tmp_path))
    p["card"] = launched["card"]
    to_review(p)
    plan_md = Path(launched["worktree"]) / launched["plan"]
    plan_md.unlink()  # as record does before the pull request is ready
    settle(p)  # no findings file: the human is asked
    answer(p, "Retry")
    advance(p)
    assert state(p)["sessions"][0]["role"] == "reviewer" and not plan_md.exists()


# The plan step


def test_no_plan_file_is_a_failed_round(dz):
    settle(dz)
    s = state(dz)
    assert s["step"] == "plan" and s["plan_rounds"] == 1 and s["seq"] == 2 and s["sessions"][0]["role"] == "planner"
    text = brief(dz)
    assert "## What must be fixed before this plan is done" in text and "> no plan file was written" in text


def test_a_plan_that_does_not_parse_is_a_failed_round_with_the_parsers_words(dz):
    write_plan(dz, "## Task 1\n**Do it**\n\nNo check here.\n")
    settle(dz)
    assert state(dz)["plan_rounds"] == 1 and "> Task 1 has no Verify command" in brief(dz)


@pytest.mark.parametrize("make, why", [
    (lambda f: (f.with_name("real.md").write_text(PLAN), os.symlink(f.with_name("real.md"), f)),
     "the plan file cannot be read as a regular file without following links"),
    (lambda f: f.write_text("x" * (pipeline.PLAN_MAX + 1)), "the plan file is over 256 KB"),
])
def test_a_plan_the_reader_refuses_is_a_failed_round(dz, make, why):
    make(plan_file(dz))
    settle(dz)
    assert state(dz)["plan_rounds"] == 1 and f"> {why}" in brief(dz)


def test_a_good_plan_starts_one_reviewer(dz):
    planned(dz)
    s = state(dz)
    assert [r["role"] for r in s["sessions"]] == ["reviewer"] and s["feedback"] is None
    assert [r["tab"] for r in s["sessions"]] == ["plan-adversary"]
    assert [Path(r["out"]).name for r in s["sessions"]] == ["findings-plan-adversary.json"]
    assert "## The repo's rules\n\n- correctness: attack logic" in brief(dz)


def resume_old_pair(dz):
    planned(dz)
    s = state(dz)
    first = s["sessions"][0]
    first["tab"] = "plan-ambiguity"
    first["out"] = str(Path(first["out"]).with_name("findings-plan-ambiguity.json"))
    steps.save(dz["card"], s)
    advance(dz)
    return first


def test_a_crash_after_the_first_reviewer_started_starts_only_the_second(dz):
    first = resume_old_pair(dz)
    assert state(dz)["sessions"][0] == first
    assert [r["tab"] for r in state(dz)["sessions"]] == ["plan-ambiguity", "plan-adversary"]
    assert "Trace the whole design" not in brief(dz)
    reviewed(dz, ("p3",), ("p3",))
    [(marker, text)] = dz["comments"]
    assert marker == "plan-review" and "[ambiguity] finding p3" in text and "[adversary] finding p3" in text
    assert state(dz)["step"] == "coder"


# The plan review


def test_missing_check_reaches_planner_then_recheck_and_coder(dz):
    planned(dz)
    text = brief(dz)
    for phrase in ("## The repo's rules", "Trace the whole design", "interruptions, retries", "setup, action",
                   "expected result", "material missing check"):
        assert phrase in text
    scenario = "Given a paused run, restart it; expect the saved task to resume."
    findings_of(dz, 0, "p2", extra={"scenario": scenario, "summary": "missing check"})
    settle(dz)
    assert scenario in brief(dz)
    planned(dz)
    assert [r["tab"] for r in state(dz)["sessions"]] == ["plan-recheck"]
    assert scenario in brief(dz)
    reviewed(dz, ())
    assert state(dz)["step"] == "coder" and dz["commits"]


def test_a_p1_from_a_plan_reviewer_goes_back_to_a_planner(dz):
    planned(dz)
    reviewed(dz, ("p1",))
    s = state(dz)
    assert s["step"] == "plan" and s["plan_rounds"] == 1 and s["sessions"][0]["role"] == "planner"
    assert "> 1. p1 real a.py:0: [adversary] finding p1 Scenario: it breaks" in brief(dz) and dz["commits"] == []


def test_a_review_with_only_notes_commits_the_plan_and_starts_task_one(dz):
    planned(dz)
    reviewed(dz, ("p3",))
    tasks = pipeline.new_state(pipeline.parse(PLAN))["tasks"]
    assert dz["commits"] == [{"message": "plan: 2026-11-28-x", "draft": True, "body": pipeline.checklist(tasks),
                              "files": [f"docs/decisions/{NAME}", f"docs/plans/{NAME}"]}]
    assert dz["calls"][:4] == ["guard", "refuse_merged", "stage", "publish"]  # guarded and checked before it stages
    [(marker, text)] = dz["comments"]
    assert marker == "plan-review" and text.startswith("Plan review: notes, not fixed")
    s, r = state(dz), run(dz)
    assert s["tasks"] == tasks and s["at"] == 0 and s["step"] == "coder" and s["pr"] == PR
    assert s["feedback"] is None and s["note"] is None
    assert r["verify"] == TASK_1_VERIFY and (runs.run_dir(dz["card"]) / "plan.md").read_text() == PLAN
    [coder] = s["sessions"]
    assert coder["role"] == "coder" and coder["model"] == "haiku" and "Write part one." in brief(dz)


def test_an_ignored_design_run_plan_is_not_linked(dz, monkeypatch):
    monkeypatch.setattr(publish, "ignored", lambda run, path: path == f"docs/plans/{NAME}")
    accepted(dz)
    s = state(dz)
    assert s["plan_link"] is None and dz["bodies"][-1] == pipeline.checklist(s["tasks"])


def test_a_plan_commit_that_would_carry_another_file_is_a_failed_round(dz):
    planned(dz)
    (plan_file(dz).parent / "conftest.py").write_text("import os\n")
    reviewed(dz, ())
    s = state(dz)
    assert dz["commits"] == [] and dz["resets"] == 1 and s["step"] == "plan" and s["plan_rounds"] == 1
    assert f"> You changed docs/plans/conftest.py. Only docs/plans/{NAME} may change: remove the rest." in brief(dz)


@pytest.mark.parametrize("extra", [False, True])
def test_the_plan_commit_takes_the_runs_mockups_and_no_other(env, extra):
    mockups(env)
    env["card"] = launch(env)["card"]
    planned(env)
    if extra:
        (Path(run(env)["worktree"]) / MOCKUPS / "other.html").write_text("x")
    reviewed(env, ())
    if extra:
        assert env["commits"] == [] and env["resets"] == 1
        assert f"> You changed {MOCKUPS}/other.html. Only docs/plans/{NAME} may change" in brief(env)
    else:
        assert env["resets"] == 0 and set(MOCKUP_PATHS) <= set(env["commits"][0]["files"])


def test_an_unusable_findings_file_stops(dz):
    planned(dz)
    settle(dz)
    assert ("the adversary reviewer left no usable findings: no findings file was written"
            in requests(dz)[0]["questions"][0]["text"])


@pytest.mark.parametrize("point", ["publish", "comment", "run.json"])
def test_a_crash_at_any_point_of_the_accept_repeats_nothing(dz, monkeypatch, point):
    planned(dz)
    crash = {"armed": True}

    def once():
        if crash["armed"]:
            crash["armed"] = False
            raise RuntimeError("crash")
    if point == "run.json":
        real = core.save_json

        def save(path, data):
            real(path, data)
            if Path(path).name == "run.json" and data.get("verify") == TASK_1_VERIFY:
                once()
        monkeypatch.setattr(core, "save_json", save)
    else:
        real = getattr(publish, point)

        def after(*a, **kw):
            real(*a, **kw)
            once()
        monkeypatch.setattr(publish, point, after)
    with pytest.raises(RuntimeError):
        reviewed(dz, ("p3",))
    advance(dz)
    advance(dz)
    s = state(dz)
    assert len(dz["commits"]) == 1 and len(dz["comments"]) == 1
    assert s["step"] == "coder" and s["seq"] == 3 and [r["role"] for r in s["sessions"]] == ["coder"]
    assert s["plan_committed"] is True


# The round limit and the human's answers


def stuck(p):
    for _ in range(4):
        settle(p)
    assert len(requests(p)) == 1


def test_the_fourth_failed_round_asks_the_human_and_retry_starts_a_planner(dz):
    stuck(dz)
    text = requests(dz)[0]["questions"][0]["text"]
    assert "The plan: the plan is still failing its review after 3 rounds of fixes." in text
    answer(dz, "Retry")
    advance(dz)
    s = state(dz)
    assert s["step"] == "plan" and s["plan_rounds"] == 4 and s["sessions"][0]["role"] == "planner"
    assert "> no plan file was written" in brief(dz) and s["request"] is None


def test_skip_at_the_plan_ends_as_stop(dz):
    stuck(dz)
    answer(dz, "Skip")
    advance(dz)
    assert state(dz)["step"] == "stopped" and dz["commits"] == [] and "discard" not in dz["calls"]
    assert states.blocked(dz["card"])["kind"] == "needs_input"
    saved = runs.run_dir(dz["card"]) / "design.md"
    assert states.blocked(dz["card"])["text"].endswith(f"No pull request was opened. The design is saved in {saved}.")


def test_a_stopped_run_says_where_its_mockups_are(env):
    mockups(env)
    env["card"] = launch(env)["card"]
    directory = runs.run_dir(env["card"])
    assert pipeline.saved(env["card"]).endswith(f" The mockups are saved in {directory / 'mockups'}.")


def stuck_in_plan_review(p):
    planned(p)
    settle(p)  # no findings files
    assert len(requests(p)) == 1 and state(p)["step"] == "plan-review"


def test_skip_at_the_plan_review_commits_the_plan_and_runs_the_tasks_to_a_draft(dz):
    stuck_in_plan_review(dz)
    answer(dz, "Skip")
    advance(dz)
    s = state(dz)
    assert s["plan_skipped"] is True and s["step"] == "coder" and s["decision"] is None
    assert [c["message"] for c in dz["commits"]] == ["plan: 2026-11-28-x"] and "discard" not in dz["calls"]
    advance(dz)  # a replayed decision would skip task 1
    assert state(dz)["tasks"][0]["state"] == "pending" and state(dz)["step"] == "coder"
    for _ in range(2):
        to_review(dz)
        findings(dz)
        settle(dz)
    assert state(dz)["step"] == "branch-review"
    reviewed(dz, (), (), ())
    advance(dz)
    assert states.blocked(dz["card"])["kind"] == "needs_input" and state(dz)["step"] is None
    assert "with the plan review skipped, so the pull request stays a draft" in states.blocked(dz["card"])["text"]


def test_a_skip_at_the_plan_review_survives_a_crash_and_a_failed_publish(dz, monkeypatch):
    stuck_in_plan_review(dz)
    s = state(dz)
    s.update(plan_skipped=True, request=None, why=None, decision=None)  # the crash: after answered, before the accept
    steps.save(dz["card"], s)
    pipeline.events.close_wait(dz["card"], "pipeline")  # as answered did
    with steps.lock(dz["card"]):  # and its move to working
        states.write_state(dz["card"], name="working")
    accept, failing = publish.publish, {"on": True}

    def flaky(run, message=None, draft=False, pr_body=None):
        if failing["on"]:
            raise core.CommandError("git push: exit 1\nrejected")
        return accept(run, message, draft, pr_body)
    monkeypatch.setattr(publish, "publish", flaky)
    advance(dz)  # the accept is repeated, not the review: no planner round
    s = state(dz)
    assert s["step"] == "plan-review" and s["plan_rounds"] == 0 and "publishing the plan failed" in s["why"]
    failing["on"] = False
    sessions = [r["tab"] for r in s["sessions"]]
    answer(dz, "Retry")
    advance(dz)
    s = state(dz)
    assert s["step"] == "coder" and [c["message"] for c in dz["commits"]] == ["plan: 2026-11-28-x"]
    assert sessions == ["plan-adversary"]  # Retry started no new reviewer


def test_a_skipped_plan_review_is_accepted_whatever_its_reviewers_left(dz):
    stuck_in_plan_review(dz)
    s = state(dz)
    s.update(plan_skipped=True, request=None, why=None, decision=None)  # the crash: after answered, before the accept
    steps.save(dz["card"], s)
    pipeline.events.close_wait(dz["card"], "pipeline")  # as answered did
    with steps.lock(dz["card"]):  # and its move to working
        states.write_state(dz["card"], name="working")
    note = Path(pipeline.contract(run(dz), "reviewer")["blocked"])
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("no network here\n")  # left by a reviewer of the review the human skipped
    advance(dz)
    assert state(dz)["step"] == "coder" and [c["message"] for c in dz["commits"]] == ["plan: 2026-11-28-x"]


def test_the_skip_button_says_what_it_does_in_each_plan_step(dz):
    stuck_in_plan_review(dz)
    [req] = requests(dz)
    assert "Use the plan as it is" in req["questions"][0]["options"][1]["description"]
    assert pipeline.STEP_SKIP["plan"] == "end" and "ends the run" in pipeline.SKIPS["end"][1]


def test_retry_at_the_plan_review_without_feedback_restarts_the_reviewers(dz):
    stuck_in_plan_review(dz)
    answer(dz, "Retry")
    advance(dz)
    s = state(dz)
    assert s["step"] == "plan-review" and [r["tab"] for r in s["sessions"]] == ["plan-adversary"]


def test_retry_after_the_round_limit_in_the_plan_review_starts_a_planner(dz):
    write_plan(dz)
    for _ in range(4):
        settle(dz)
        reviewed(dz, ("p1",))  # rounds 2 to 4: one recheck reviewer
    s = state(dz)
    assert len(requests(dz)) == 1 and s["step"] == "plan-review" and s["feedback"]
    answer(dz, "Retry")
    advance(dz)
    s = state(dz)
    assert s["step"] == "plan" and s["sessions"][0]["role"] == "planner"
    assert s["plan_rounds"] == 4 and s["plan_rounds_allowed"] == 4
    assert "[recheck] finding p1" in brief(dz)


def test_retry_of_a_plan_stopped_at_the_limit_by_an_older_muster_starts_a_planner(dz):
    write_plan(dz)
    for _ in range(4):
        settle(dz)
        reviewed(dz, ("p1",))
    s = state(dz)
    assert len(requests(dz)) == 1 and s["step"] == "plan-review" and s["feedback"]
    s.pop("plan_rounds_allowed", None)
    s.pop("plan_at_limit", None)
    s["plan_rounds"] = 4  # as the old code left it
    steps.save(dz["card"], s)
    answer(dz, "Retry")
    advance(dz)
    s = state(dz)
    assert s["step"] == "plan" and s["sessions"][0]["role"] == "planner"
    assert s["plan_rounds"] == 4 and s["plan_rounds_allowed"] == 4


def test_a_planners_blocked_note_stops_and_after_a_retry_the_next_plan_is_judged(dz):
    note = Path(pipeline.contract(run(dz), "planner")["blocked"])
    note.write_text("\nThe design   names no table.\nMore.\n")
    settle(dz)
    q = requests(dz)[0]["questions"][0]["text"]
    assert "the agent writing the plan stopped." in q and "The design names no table." in q
    answer(dz, "Retry")
    advance(dz)
    assert not note.exists()
    planned(dz)


def test_a_plan_one_state_without_the_new_keys_still_advances(pipe):
    s = state(pipe)
    for key in ("design", "plan_rounds", "plan_skipped"):
        del s[key]
    steps.save(pipe["card"], s)
    settle(pipe)
    assert state(pipe)["step"] == "review"


def test_a_codex_design_run_needs_every_model_name_the_planner_may_write(env, machine, monkeypatch):
    machine["world"].kind = "codex"
    monkeypatch.setitem(config.settings, "model_names", ["opus=gpt-big", "sonnet=gpt-mid"])
    with pytest.raises(core.LaunchError, match=r"model_names.*haiku"):
        adhoc.launch_run(env["clone"]["path"], "fix/x", "Build it", None, design=str(env["design"]), agent="codex")
    assert machine["made"] == []


def test_after_a_fix_round_one_reviewer_checks_only_the_last_findings(dz):
    planned(dz)
    reviewed(dz, ("p1",))
    planned(dz)  # the planner's revision
    s = state(dz)
    [rec] = s["sessions"]
    assert rec["role"] == "reviewer" and rec["tab"] == "plan-recheck"
    assert Path(rec["out"]).name == "findings-plan-recheck.json"
    text = brief(dz)
    assert "> 1. p1 real a.py:0: [adversary] finding p1 Scenario: it breaks" in text
    assert "plan-reviewed.md" in text and pipeline.RECHECK_RULE in text
    assert (runs.run_dir(dz["card"]) / "scratch" / "plan-reviewed.md").read_text() == PLAN


def test_a_clean_recheck_commits_the_plan(dz):
    planned(dz)
    reviewed(dz, ("p1",))
    planned(dz)
    reviewed(dz, ("p3",))
    s = state(dz)
    assert s["step"] == "coder" and not s.get("plan_recheck") and dz["commits"][0]["message"] == "plan: 2026-11-28-x"


def test_a_recheck_that_still_finds_a_p1_goes_back_and_is_checked_again(dz):
    planned(dz)
    reviewed(dz, ("p1",))
    planned(dz)
    reviewed(dz, ("p1",))
    s = state(dz)
    assert s["step"] == "plan" and s["plan_rounds"] == 2
    planned(dz)
    [rec] = state(dz)["sessions"]
    assert rec["tab"] == "plan-recheck" and "[recheck] finding p1" in brief(dz)


def test_a_crash_before_the_fix_round_starts_never_reads_a_full_review_as_a_recheck(dz, monkeypatch):
    """plan_fix saves plan_recheck before goto clears the two reviewers: a restart in that gap must read both."""
    resume_old_pair(dz)
    findings_of(dz, 0)  # ambiguity: clean
    findings_of(dz, 1, "p1")  # adversary: blocks
    real = pipeline.goto

    def crash(run, state, step):
        raise RuntimeError("killed")
    monkeypatch.setattr(pipeline, "goto", crash)
    try:
        settle(dz)
    except RuntimeError:
        pass
    monkeypatch.setattr(pipeline, "goto", real)
    s = state(dz)
    assert s["step"] == "plan-review" and s["plan_recheck"] and len(s["sessions"]) == 2
    settle(dz)
    s = state(dz)
    assert s["step"] == "plan" and dz["commits"] == []  # the adversary's p1 still sends the plan back


def test_a_failed_accept_after_a_clean_recheck_gets_a_full_review(dz):
    planned(dz)
    reviewed(dz, ("p1",))
    planned(dz)
    pipeline.plan_path(run(dz), state(dz)).with_name("stray.md").write_text("x")  # accept_plan refuses it
    reviewed(dz, ())
    s = state(dz)
    assert s["step"] == "plan" and not s.get("plan_recheck")


def test_a_plan_recheck_brief_has_the_recheck_rule():
    assert pipeline.RECHECK_RULE in pipeline.plan_recheck_brief("x.md", "> 1. p2 real a:1: x", "/r.md", "/o.json")


def test_a_new_p2_in_a_plan_recheck_is_carried_and_the_plan_is_accepted(dz):
    planned(dz)
    reviewed(dz, ("p1",))
    assert state(dz)["plan_carried"] == []  # a first review starts the carried notes again
    planned(dz)
    reviewed(dz, ("p2",))
    s = state(dz)
    assert s["step"] == "coder" and [f["severity"] for f in s["plan_carried"]] == ["p2"]


def test_a_plan_finding_that_is_not_fixed_sends_the_plan_back(dz):
    planned(dz)
    reviewed(dz, ("p2",))
    planned(dz)
    findings_of(dz, 0, "p2", extra={"of": 1})
    settle(dz)
    s = state(dz)
    assert s["step"] == "plan" and s["plan_recheck"].startswith("> 1. ")


def test_a_plan_recheck_repeated_after_a_crash_still_sends_the_plan_back(dz, monkeypatch):
    planned(dz)
    reviewed(dz, ("p2", "p2", "p2"))
    planned(dz)
    findings_of(dz, 0, "p2", extra={"of": 3})
    real = pipeline.goto

    def die(run, state, step):
        raise RuntimeError("killed")
    monkeypatch.setattr(pipeline, "goto", die)
    try:
        settle(dz)
    except RuntimeError:
        pass
    monkeypatch.setattr(pipeline, "goto", real)
    assert state(dz)["step"] == "plan-review"
    settle(dz)
    s = state(dz)
    assert s["step"] == "plan" and dz["commits"] == []


def test_a_new_p1_in_a_plan_recheck_sends_the_plan_back(dz):
    planned(dz)
    reviewed(dz, ("p2",))
    planned(dz)
    reviewed(dz, ("p1",))
    assert state(dz)["step"] == "plan"


def carried_p2(dz):
    """A plan whose recheck left one p2 as a note: accepted, with plan_carried holding it."""
    planned(dz)
    reviewed(dz, ("p1",))
    planned(dz)
    reviewed(dz, ("p2",))
    s = state(dz)
    assert s["step"] == "coder" and len(s["plan_carried"]) == 1
    return s["plan_carried"][0]


def test_every_tasks_coder_and_first_reviewer_get_the_carried_plan_notes(dz):
    line = pipeline.quoted([carried_p2(dz)])
    assert "## Notes from earlier reviews" in brief(dz) and line in brief(dz)
    assert "## Notes from the plan review" not in brief(dz)
    for at in (0, 1):
        for step, heading, other in (("coder", "## Notes from earlier reviews", "## Notes from the plan review"),
                                     ("review", "## Notes from the plan review", "## Notes from earlier reviews")):
            s = state(dz)
            s.update(step=step, at=at, sessions=[])
            s["tasks"][at].pop("fix", None)
            steps.save(dz["card"], s)
            advance(dz)
            assert heading in brief(dz) and line in brief(dz) and other not in brief(dz)


def test_a_plan_with_no_carried_note_has_neither_heading(dz):
    accepted(dz)
    assert "## Notes from" not in brief(dz)
    s = state(dz)
    s.update(step="review", sessions=[])
    steps.save(dz["card"], s)
    advance(dz)
    assert "## Notes from" not in brief(dz)


def test_a_recheck_brief_has_no_plan_notes():
    task = {"text": "do it"}
    text = pipeline.recheck_brief(task, {"base": "b", "feedback": "> 1. p2 real a:1: x"}, "/o", "lenses")
    assert "## Notes from" not in text


def test_the_plan_comment_holds_the_carried_p2_after_the_p3_notes_once(dz):
    carried_p2(dz)
    [text] = [t for marker, t in dz["comments"] if marker == "plan-review"]
    assert text.count("finding p2") == 1


def at_the_limit(dz):
    """A first review with a p2, a revised plan, then the plan at its round limit."""
    planned(dz)
    reviewed(dz, ("p2",))
    planned(dz)
    s = state(dz)
    s["plan_rounds"] = pipeline.MAX_ROUNDS
    steps.save(dz["card"], s)


def test_a_plan_recheck_at_the_limit_with_a_p2_open_goes_on_with_it_carried(dz):
    at_the_limit(dz)
    findings_of(dz, 0, "p2", extra={"of": 1})
    settle(dz)
    s = state(dz)
    assert s["step"] == "coder" and requests(dz) == []
    assert [f["summary"] for f in s["plan_carried"]] == ["[recheck] finding p2"]


def test_a_plan_recheck_of_a_run_from_before_the_numbers_at_the_limit_with_a_p2_still_stops(dz):
    at_the_limit(dz)
    s = state(dz)
    for rec in s["sessions"]:
        rec["confirms"] = 0
    steps.save(dz["card"], s)
    findings_of(dz, 0, "p2")
    settle(dz)
    assert state(dz)["code"] == "plan-rounds"


def test_a_plan_the_accept_refuses_at_the_limit_gets_a_full_review_after_the_retry(dz, monkeypatch):
    at_the_limit(dz)
    monkeypatch.setattr(pipeline, "checked_plan", lambda run, state: (None, None, "the plan is invalid"))
    findings_of(dz, 0, "p2", extra={"of": 1})
    settle(dz)
    s = state(dz)
    assert s["code"] == "plan-rounds" and s["plan_recheck"] is None


def test_a_plan_recheck_at_the_limit_with_a_p1_open_still_stops(dz):
    at_the_limit(dz)
    findings_of(dz, 0, "p1")
    settle(dz)
    assert state(dz)["code"] == "plan-rounds" and len(requests(dz)) == 1


def test_a_first_plan_review_at_the_limit_that_blocks_still_stops(dz):
    planned(dz)
    s = state(dz)
    s["plan_rounds"] = pipeline.MAX_ROUNDS
    steps.save(dz["card"], s)
    reviewed(dz, ("p2",))
    assert state(dz)["code"] == "plan-rounds"


def test_an_early_return_of_the_accept_at_the_limit_leaves_the_recheck_set(dz, monkeypatch):
    at_the_limit(dz)
    monkeypatch.setattr(pipeline.states, "due", lambda card, what: what != "gh plan link")
    findings_of(dz, 0, "p2", extra={"of": 1})
    settle(dz)
    s = state(dz)
    assert s["step"] == "plan-review" and s["plan_recheck"] and len(s["sessions"]) == 1


@pytest.mark.parametrize("reviewed", [False, True])
def test_planner_refuses_a_plan_under_a_linked_parent(dz, tmp_path, reviewed):
    target = plan_file(dz)
    if reviewed:
        planned(dz)
    else:
        write_plan(dz)
    outside = target.parent.parent / "outside-plan"
    target.parent.rename(outside)
    target.parent.symlink_to(outside, target_is_directory=True)
    if reviewed:
        findings_of(dz, 0, "p1")
    next_round = state(dz)["plan_rounds"] + 1
    settle(dz)
    assert state(dz)["step"] == "plan" and state(dz)["plan_rounds"] == next_round
    assert not (runs.run_dir(dz["card"]) / "scratch" / pipeline.REVIEWED).exists()


@pytest.mark.parametrize("link", ["symbolic", "hard"])
def test_recheck_backup_never_writes_through_a_scratch_link(dz, tmp_path, link):
    planned(dz)
    outside = tmp_path / "outside-review"
    outside.write_bytes(b"keep me")
    backup = runs.run_dir(dz["card"]) / "scratch" / pipeline.REVIEWED
    if link == "symbolic":
        backup.symlink_to(outside)
    else:
        os.link(outside, backup)
    reviewed(dz, ("p1",))
    assert outside.read_bytes() == b"keep me"
    assert backup.samefile(outside)
    assert state(dz)["step"] == "plan" and not state(dz)["plan_recheck"]


def test_plan_named_missing_design_is_refused(env, tmp_path):
    plan = plan_with_design(env, tmp_path, header="missing.md")
    with pytest.raises(core.LaunchError, match="design"):
        launch_plan(env, "fix/y", plan)


@pytest.mark.parametrize("ignored_plan", [False, True])
def test_published_design_is_not_reported_as_an_unpublished_draft(dz, monkeypatch, ignored_plan):
    from muster import status

    monkeypatch.setattr(publish, "ignored", lambda run, path: ignored_plan and path == f"docs/plans/{NAME}")
    accepted(dz)
    assert not status.retained_drafts(dz["card"], run(dz))


def test_ignored_design_remains_a_retained_draft(dz, monkeypatch):
    from muster import status

    monkeypatch.setattr(publish, "ignored", lambda run, path: path == f"docs/decisions/{NAME}")
    accepted(dz)
    assert "design.md" in status.retained_drafts(dz["card"], run(dz))
