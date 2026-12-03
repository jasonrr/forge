"""Every prompt muster assembles is byte-identical to its output before the prompts moved to prompts/.

The golden files in tests/golden/ were rendered by the code before the move, with data full of characters a
template could misread: braces, `$`, backticks, quotes and newlines.
"""
import os
import re
import shutil
import subprocess
import types
from pathlib import Path

import pytest

from muster import adhoc, cleanup, config, conflicts, core, decisions, hold, intake, launcher, pipeline, runs

GOLDEN = Path(__file__).parent / "golden"
ROOT = Path(__file__).resolve().parent.parent
NASTY = 'a {x} ${y} $z `tick` "dq" \'sq\'\nnext line \\n {{}}'
HERMES = "/opt/he$rmes/{bin}/hermes"


@pytest.fixture
def nasty(sandbox, monkeypatch):
    monkeypatch.setattr(config, "hermes_bin", lambda: HERMES)
    monkeypatch.setitem(config.settings, "gh_config_dir", "/gh/{cfg}/$x")
    notes = sandbox / "notes"
    notes.mkdir()
    (notes / "Radical-Candor-LLC__radicalcandorai.md").write_text(f"\n  Merging deploys. {NASTY}\n\n")
    monkeypatch.setitem(config.settings, "notes_dir", str(notes))


def render(monkeypatch):
    """name → the text muster produces, for each prompt and its variants."""
    out = {}
    repo, other = "Radical-Candor-LLC/radicalcandorai", "Radical-Candor-LLC/RC-Data-Tools"
    auto = {"login": "bot{x}`$z`", "id": 7, "label": 'auto"q"'}
    out["issue-bug-human-bot"] = intake.brief(repo, 12, True, base="main")
    out["issue-feature-auto-nonote"] = intake.brief(other, 3, False, base="dev{x}", auto=auto)
    monkeypatch.setitem(config.settings, "gh_config_dir", "")
    out["issue-feature-human-nobot"] = intake.brief(repo, 4, False)
    out["launch-envelope"] = launcher.startup_prompt(NASTY + launcher.reuse_note({"commits": 2, "uncommitted": "3{x}"}))
    run = {"card": "t_{c}$d", "repo": "o/r`x`", "branch": "feat/a{b}", "base": "ma$in"}
    out["ad-hoc-footer"] = adhoc.footer(run)
    req = {"origin": None, "id": "r{1}$q", "cycle": 2, "pr": "https://github.com/o/r/pull/1?$a={b}"}
    out["revision-issue"] = decisions.wire_text(req, {"kind": "issue"}, NASTY)
    out["revision-ad-hoc"] = decisions.wire_text({**req, "origin": "o`r`"}, {"kind": "adhoc"}, NASTY)
    out["revision-role"] = decisions.wire_text(req, {"kind": "adhoc"}, config.prompt("build-conflict", base="ma$in"),
                                               conflicts.tail("ma$in", ["a{b}.py", "c d.md"]))
    replies = []
    monkeypatch.setattr(decisions, "transition", lambda rid, frm, to, **kw: replies.append(kw) or ({}, False))
    proposal = {"version": 3, "sha": "abc{d}$e"}
    decisions._design({"id": "d1", "proposal": proposal, "answer": {"action": "approve"}}, "boot")
    decisions._design({"id": "d2", "proposal": proposal, "answer": {"action": "send-back"}, "feedback": NASTY}, "boot")
    decisions._design({"id": "d3", "proposal": proposal, "answer": {"text": "more `x` {y}"}, "feedback": NASTY}, "boot")
    out["design-approve"], out["design-revise"], out["design-revise-typed"] = (r["intent"]["reply"] for r in replies)
    rec = {"repo": repo, "issue": 9, "candidates": [{"issue": 5, "card": "t_5"}], "reason": NASTY,
           "card": "t_{h}", "event": "e$1"}
    out["duplicate-handoff"] = hold.wire(rec)
    calls = []

    def complete_structured(**kw):
        calls.append(kw)
        return types.SimpleNamespace(parsed={"duplicate_of": None, "reason": "no"})

    monkeypatch.setattr(hold, "CTX", types.SimpleNamespace(llm=types.SimpleNamespace(complete_structured=complete_structured)))
    hold.judge(repo, {"number": 9, "title": NASTY, "body": NASTY}, [])
    out["duplicate-classifier"] = calls[0]["instructions"]
    out["duplicate-classifier-input"] = calls[0]["input"][0]["text"]
    out["design-review-cue"] = core.REVIEW_CUE
    out["design-needed-cue"] = config.prompt("design-needed-cue", repo="o/r{x}$y", number=7)
    out["cleanup-warning-cue"] = cleanup.ASK_LINE
    return out


def test_prompts_match_pre_refactor_output(nasty, monkeypatch):
    """Edited a prompt on purpose? Regenerate with MUSTER_REGOLD=1, then read the golden diff."""
    out = render(monkeypatch)
    if os.environ.get("MUSTER_REGOLD"):
        for name, text in out.items():
            (GOLDEN / f"{name}.txt").write_text(text)
    assert sorted(out) == sorted(p.stem for p in GOLDEN.glob("*.txt"))
    for name, text in out.items():
        assert text == (GOLDEN / f"{name}.txt").read_text(), name


def test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned():
    """Installs are git checkouts: a prompt file that is not tracked is missing from every install."""
    def ls(*flags):
        return set(subprocess.run(["git", "ls-files", *flags, "prompts"], cwd=ROOT, capture_output=True, text=True,
                                  check=True).stdout.split())

    tracked = (ls() | ls("--others", "--exclude-standard")) - ls("--deleted")  # a new prompt not yet staged is in no index
    source = "".join(p.read_text() for p in [ROOT / "__init__.py", *(ROOT / "muster").glob("*.py")])
    named = set(re.findall(r'\b(?:config\.)?prompt\("([\w-]+)"', source)) | {"builder-workflow",
                                                                                "role-coder", "role-debugger", "role-reviewer", "role-planner", "role-orchestrator", "plain-words"}
    named |= {f"standards/{n}" for n in ("design", "review", "plan-format", "implement", "debug")}
    assert {f"prompts/{n}.md" for n in named} | {"prompts/README.md"} == tracked


def role_prompt(role):
    run = {"card": "t_1", "repo": "o/r", "branch": "feat/a", "base": "main", "verify": "true"}
    return adhoc.role_footer(run, {"prompt": role})


def test_the_orchestrator_prompt_names_its_folder_and_answer_file():
    text = role_prompt("role-orchestrator")
    assert str(runs.run_dir("t_1") / "orchestrator") in text and "answer-<n>.json" in text
    assert "A role's own request to skip or stop its" in text


def prompts_copy(tmp_path, monkeypatch):
    copy = tmp_path / "prompts"
    shutil.copytree(config.PROMPTS, copy)
    monkeypatch.setattr(config, "PROMPTS", copy)
    return copy


@pytest.mark.parametrize("role, name", [("role-reviewer", "review"), ("role-planner", "plan-format"),
                                        ("role-coder", "implement"), ("role-debugger", "debug")])
def test_a_role_prompt_carries_its_standard_once(sandbox, role, name):
    assert role_prompt(role).count(config.standard(name)) == 1


def test_standard_text_is_data_never_a_template(sandbox, tmp_path, monkeypatch):
    text = "cost $5 ${x} $card {y}"
    (prompts_copy(tmp_path, monkeypatch) / "standards" / "review.md").write_text(text)
    assert text in role_prompt("role-reviewer")


def test_a_missing_standard_raises(sandbox, tmp_path, monkeypatch):
    (prompts_copy(tmp_path, monkeypatch) / "standards" / "debug.md").unlink()
    with pytest.raises(FileNotFoundError):
        role_prompt("role-debugger")


def test_the_review_standard_holds_the_engines_default_lenses():
    for name, charter in pipeline.DEFAULT_LENSES:
        assert f"- **{name}**: {charter}" in config.standard("review")


def test_the_design_standard_names_the_four_sections():
    text = config.standard("design")
    at = [text.index(f"**{s}**") for s in ("Problem", "Chosen approach", "Cut and why", "Open questions")]
    assert at == sorted(at)


def test_no_standard_or_role_prompt_uses_a_word_the_design_bans():
    for path in [*config.PROMPTS.glob("standards/*.md"), *config.PROMPTS.glob("role-*.md")]:
        found = re.search(r"\b(supervised|walled|grade|sandboxed|ad[ -]hoc)\b", path.read_text(), re.I)
        assert found is None, (path.name, found)


def test_the_workflow_override_replaces_the_bundled_workflow_in_the_brief(tmp_path, monkeypatch):
    custom = tmp_path / "w.md"
    custom.write_text("\n  My own ${rules} {here}\n")
    monkeypatch.setitem(config.settings, "workflow_prompt_file", str(custom))
    text = intake.brief("o/r", 1, False)
    assert "## How to work\n\nMy own ${rules} {here}\n\n## Production" in text
    assert (config.PROMPTS / "builder-workflow.md").read_text().splitlines()[0] not in text
    footer = adhoc.footer({"card": "t_1", "repo": "o/r", "branch": "feat/a", "base": "main"})
    assert footer.endswith("## How to work\n\nMy own ${rules} {here}\n")


def test_every_skill_a_prompt_or_the_readme_names_is_registered():
    registered = set(re.findall(r'register_skill\("([\w-]+)"', (ROOT / "__init__.py").read_text()))
    texts = [p.read_text() for p in [*config.PROMPTS.glob("*.md"), ROOT / "README.md",
                                         ROOT / "skills" / "coordinate" / "SKILL.md", *(ROOT / "muster").rglob("*.py")]]
    named = {m for t in texts for m in re.findall(r"`muster:([\w-]+)`", t)}  # a skill is named in backticks
    assert named <= registered, named - registered


def test_both_briefs_carry_the_dependency_setup_section():
    """The builder owns setup: find it, never start a second run, verify it, report a failure as setup trouble."""
    body = config.prompt("dependency-setup")
    for phrase in ("never start a second run", "setup trouble, not a finding about your task",
                   "Ask the human with your ask tool"):
        assert phrase in body
    section = "## Dependency setup\n\n" + body + "\n\n"
    issue = intake.brief("o/r", 1, True)
    assert issue.index("## Asking the human") < issue.index(section) < issue.index("## How to work")
    footer = adhoc.footer({"card": "t_1", "repo": "o/r", "branch": "feat/a", "base": "main"})
    assert footer.index("Never push to main") < footer.index(section) < footer.index("## Production and activation")


def test_a_placeholder_without_a_value_raises():
    with pytest.raises(KeyError):
        config.prompt("design-reply-approve")


def test_muster_cli_names_the_command_for_each_mode(standalone_home, monkeypatch):
    monkeypatch.setattr(config, "hermes_bin", lambda: HERMES)
    assert config.muster_cli() == f"{HERMES} muster"
    monkeypatch.setattr(config, "standalone", True)
    assert config.muster_cli() == "/bin/muster"


def test_the_standalone_briefs_tell_the_agent_to_run_muster(standalone_home, monkeypatch):
    monkeypatch.setattr(config, "standalone", True)
    texts = [intake.brief("o/r", 1, True), adhoc.footer({"card": "t_1", "repo": "o/r", "branch": "feat/a", "base": "main"}),
             hold.wire({"repo": "o/r", "issue": 9, "candidates": [{"issue": 5, "card": "t_5"}], "reason": "r",
                        "card": "t_h", "event": "e1"}),
             decisions.wire_text({"origin": None, "id": "r1", "cycle": 1, "pr": "https://github.com/o/r/pull/1"},
                                 {"kind": "issue"}, "text")]
    for text in texts:
        assert "/bin/muster hook" in text
        assert "hermes muster" not in text

@pytest.mark.parametrize("kind", ["codex", "pi", "omp"])
def test_a_kind_without_an_ask_dialog_asks_by_hook_notification(kind, tmp_path):
    issue = intake.brief("o/r", 1, False, kind=kind)
    footer = adhoc.footer({"card": "t_1", "repo": "o/r", "branch": "feat/a", "base": "main", "launch": {"kind": kind}})
    for text, hook in ((issue, f"{config.muster_cli()} hook"), (footer, f"{config.muster_cli()} hook --card t_1")):
        assert f"`{hook} notification <<'MUSTER_QUESTION'`" in text and f"`{hook} propose <file>`" in text
        assert '{"message"' not in text  # plain text in a here-document, no JSON
        assert "/tmp/" not in text.replace(str(tmp_path), "")  # no shared file; inside a role's wall tmp_path is under a tmp/
        assert "AskUserQuestion" not in text
        assert "never use a built-in question or input-request tool" in text and "not watching this pane" in text
    assert "AskUserQuestion" in intake.brief("o/r", 1, False)  # claude, the default, is unchanged
