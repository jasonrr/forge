"""docs/surfaces.md names only commands and flags the CLI has (muster/cli.py setup).

Runs from a full checkout only: it reads docs/ at the repository root, which a Hermes install of engine/ alone lacks."""

import argparse
import re
from pathlib import Path

from muster import cli

DOC = Path(__file__).resolve().parents[2] / "docs" / "surfaces.md"
NEEDED = {"launch", "status", "decisions", "recommend", "recommend-design", "plan", "tick", "flush", "cleanup", "recover"}
CHECKLIST = ("Start", "Watch", "List", "Answer", "Review", "Merge", "Clean up")


def flags(parser):
    """Every option of a subcommand, its nested subcommands included (decisions list|show|answer)."""
    out = set()
    for action in parser._actions:
        out.update(action.option_strings)
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                out |= flags(child)
    return out


def subcommands():
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices


def test_every_command_and_flag_in_the_contract_exists():
    subs = subcommands()
    seen = set()
    for command in re.findall(r"`muster ([^`]+)`", DOC.read_text()):
        name = command.split()[0]
        assert name in subs, f"docs/surfaces.md names `muster {name}`, which the CLI lacks"
        seen.add(name)
        for flag in re.findall(r"--[a-z][a-z-]*", command):
            assert flag in flags(subs[name]), f"`muster {name}` has no {flag}"
    assert NEEDED <= seen, f"the contract leaves out {sorted(NEEDED - seen)}"


def test_the_contract_has_the_version_the_shapes_and_the_checklist():
    text = DOC.read_text()
    assert '"api": 1' in text and "`hermes muster status --json`" in text
    for shape in ("Skill pack", "Panel", "Channel"):
        assert f"### {shape}" in text
    checklist = text.split("## Checklist for a new surface")[1].split("\n## ")[0]
    for row in CHECKLIST:
        assert re.search(rf"^\| {row} \|", checklist, re.M), f"no checklist row for {row}"


def test_a_brief_is_never_handed_off_without_a_role():
    for command in re.findall(r"`muster (launch [^`]+)`", DOC.read_text()):
        assert "--brief" not in command or "--role" in command, f"`muster {command}` starts a run that is not locked in"


def test_the_page_uses_the_words_a_person_reads():
    text = DOC.read_text()
    for words in ("Where does it work?", "**Full access.**", "**Sandboxed.**", '"locked_in"', "not locked in"):
        assert words in text, f"docs/surfaces.md lacks {words!r}"
    for words in ("How do you want to hand this over?", "Work on it together", "**Hand it off.**"):
        assert words not in text, f"docs/surfaces.md still says {words!r}"
    old = re.findall(r"\b(supervised|walled|grade|ad[ -]hoc|muster tier)\b", text, re.I)
    assert not old, f"docs/surfaces.md still says {sorted(set(old))}"


def test_phase_7_flags_are_documented_once_the_cli_has_them():
    """--bug and --issue are phase 7's. The page names each one exactly when the CLI has it (the first test refuses
    a flag the CLI lacks), so the phase that merges second must add the rows."""
    text, launch = DOC.read_text(), flags(subcommands()["launch"])
    for flag in ("--bug", "--issue"):
        if flag in launch:
            assert re.search(rf"`muster launch [^`]*{flag}\b", text), f"the CLI has {flag}; docs/surfaces.md does not"


def test_a_draft_git_ignores_is_kept():
    """An ignored file is never committed (muster/publish.py stage_paths), so deleting it would lose the only copy."""
    text = DOC.read_text()
    start = re.search(r"^\| Start \|.*$", text, re.M).group()
    assert "only when git neither tracks nor ignores it" in text and "`git check-ignore -q PATH`" in text
    assert "only when git neither tracks nor ignores it" in start


def test_a_configured_backend_that_fails_is_reported():
    """Design point 7, as Home does it (herdr/mods/forge/model.js musterEntry)."""
    text = DOC.read_text()
    watch = re.search(r"^\| Watch \| `muster status --json` \| It .*$", text, re.M).group()
    assert "keeps that backend's last runs and shows the error" in text
    assert "keeps its last runs and shows the error" in watch
    assert "A command that is missing or fails means" not in text


def test_the_setup_manual_installs_from_the_one_repository():
    text = (Path(__file__).resolve().parents[2] / "docs" / "muster" / "setup.md").read_text()
    for words in ("hermes plugins install jasonrr/forge#engine", "uv tool install --editable <checkout>/engine",
                  "cp engine/scripts/*.sh", "The plugin gives your Hermes agent",
                  "scripts/install-openmausbot-skill.sh --pack"):
        assert words in text, f"docs/muster/setup.md lacks {words!r}"
    for old in ("prompts/escalation.md", "prompts/dispatch.md", "prompts/review-standard.md", "<path-or-git-url>"):
        assert old not in text, f"docs/muster/setup.md still says {old!r}"
