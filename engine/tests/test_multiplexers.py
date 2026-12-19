import os
import shutil
import subprocess

import pytest

import muster.config as config
import muster.multiplexers as multiplexers


def test_a_record_without_a_multiplexer_is_herdrs():
    assert multiplexers.of({}).NAME == "herdr"
    assert multiplexers.of(None).NAME == "herdr"


def test_a_record_names_its_multiplexer_itself_or_through_its_launch():
    assert multiplexers.of({"multiplexer": "orca"}).NAME == "orca"
    assert multiplexers.of({"launch": {"multiplexer": "orca"}}).NAME == "orca"


def test_an_unknown_multiplexer_is_a_config_error():
    with pytest.raises(config.ConfigError, match="multiplexer 'unknown' is not one of herdr, orca, herdr-core, relay, tmux"):
        multiplexers.get("unknown")


def test_herdr_core_is_a_multiplexer():
    assert multiplexers.get("herdr-core").NAME == "herdr-core"
    assert multiplexers.of({"multiplexer": "herdr-core"}).NAME == "herdr-core"


def test_configured_follows_the_setting(monkeypatch):
    monkeypatch.setitem(config.settings, "multiplexer", "orca")
    assert multiplexers.configured().NAME == "orca"


def test_herdr_queue_sends_one_prompt_with_no_wait_and_a_blocked_agent_is_refused(monkeypatch):
    import muster.core as core
    import muster.multiplexers.herdr as herdr
    seen = []
    monkeypatch.setattr(herdr, "result", lambda *argv: seen.append(argv) or {})
    assert herdr.queue("p_1", "later") is None
    assert seen == [("agent", "prompt", "p_1", "later")]

    def refuse(*argv):
        raise core.CommandError("agent_blocked: a dialog is open")
    monkeypatch.setattr(herdr, "result", refuse)
    with pytest.raises(multiplexers.Blocked):
        herdr.queue("p_1", "later")


def test_herdr_press_is_send_keys(monkeypatch):
    import muster.core as core
    import muster.multiplexers.herdr as herdr
    seen = []
    monkeypatch.setattr(core, "run", lambda argv, **kw: seen.append(argv) or "")
    assert herdr.press("p_1", "y") is None
    assert seen == [["herdr", "agent", "send-keys", "p_1", "y"]]


def test_only_the_two_herdr_modules_press(monkeypatch):
    from muster.multiplexers import herdr, herdr_core, orca, relay
    assert callable(herdr.press) and callable(herdr_core.press)
    assert not hasattr(orca, "press") and not hasattr(relay, "press")


def test_herdr_interrupt_is_escape_for_a_working_agent_only(monkeypatch):
    import muster.multiplexers.herdr as herdr
    seen = []
    monkeypatch.setattr(herdr, "result", lambda *argv: seen.append(argv) or {})
    for status, expect in (("working", [("agent", "send-keys", "p1", "esc")]), ("blocked", []), ("idle", [])):
        seen.clear()
        monkeypatch.setattr(herdr, "agent", lambda pane, s=status: {"agent_status": s})
        if expect:
            herdr.interrupt("p1")
        else:
            with pytest.raises(multiplexers.Blocked):
                herdr.interrupt("p1")
        assert seen == expect


def test_orca_interrupt_sends_the_interrupt_flag_to_a_working_agent_only(monkeypatch):
    import muster.multiplexers.orca as orca
    seen = []
    monkeypatch.setattr(orca, "result", lambda *argv: seen.append(argv) or {})
    monkeypatch.setattr(orca, "live", lambda pane: {"handle": "h1"})
    monkeypatch.setattr(orca, "agent", lambda pane: {"agent_status": "working"})
    orca.interrupt("orca:x")
    assert seen == [("terminal", "send", "--terminal", "h1", "--interrupt")]
    monkeypatch.setattr(orca, "agent", lambda pane: {"agent_status": "blocked"})
    with pytest.raises(multiplexers.Blocked):
        orca.interrupt("orca:x")
    assert len(seen) == 1


def test_only_herdr_herdr_core_and_orca_interrupt(monkeypatch):
    from muster.multiplexers import herdr, herdr_core, relay
    assert callable(herdr.interrupt) and callable(herdr_core.interrupt)
    assert not hasattr(relay, "interrupt")


def test_program_names_the_program():
    assert multiplexers.program("-/bin/zsh -l") == "zsh"
    assert multiplexers.program("/usr/local/bin/claude --model x") == "claude"
    assert multiplexers.program("") == ""
    assert multiplexers.program("-zsh") == "zsh"  # a login shell's argv0, with no path


def test_git_worktrees_reads_the_porcelain_main_first_unlinked_with_short_branches(monkeypatch):
    porcelain = ("worktree /c\nHEAD a\nbranch refs/heads/main\n\nworktree /w/x\nHEAD b\nbranch refs/heads/fix/x\n\n"
                 "worktree /w/d\nHEAD c\ndetached\n")
    monkeypatch.setattr(multiplexers.core, "run", lambda argv: porcelain)
    assert multiplexers.git_worktrees("/c") == [
        {"path": "/c", "branch": "main", "locked": None, "prunable": None, "is_linked_worktree": False},
        {"path": "/w/x", "branch": "fix/x", "locked": None, "prunable": None, "is_linked_worktree": True},
        {"path": "/w/d", "branch": None, "locked": None, "prunable": None, "is_linked_worktree": True}]


def test_git_worktrees_keeps_gits_locked_and_prunable_lines(monkeypatch):
    """Real git 2.54's lines: `locked`, `locked <reason>`, and `prunable <reason>` for a folder deleted by hand."""
    porcelain = ("worktree /c\nHEAD a\nbranch refs/heads/main\n\n"
                 "worktree /w/a\nHEAD a\nbranch refs/heads/a\nlocked\n\n"
                 "worktree /w/b\nHEAD a\nbranch refs/heads/b\nlocked held by me\n\n"
                 "worktree /w/d\nHEAD a\nbranch refs/heads/d\nprunable gitdir file points to non-existent location\n")
    monkeypatch.setattr(multiplexers.core, "run", lambda argv: porcelain)
    found = {w["path"]: (w["locked"], w["prunable"]) for w in multiplexers.git_worktrees("/c")}
    assert found == {"/c": (None, None), "/w/a": ("", None), "/w/b": ("held by me", None),
                     "/w/d": (None, "gitdir file points to non-existent location")}


@pytest.mark.parametrize("command, expect", [
    ("tally mcp", True), ("node /x/langserver.index.js", True), ("/usr/bin/pyright-langserver --stdio", True),
    ("foo-mcp --x", True), ("rust-analyzer-lsp", True), ("sleep mcp", True), ("sleep 100", False),
    ("npm run dev", False), ("python -m mcp", False)])
def test_a_helper_is_named_by_its_program_or_first_argument_only(command, expect):
    assert multiplexers.helper(command) is expect


def test_a_delivered_prompt_is_working_blocked_or_done_and_ready_is_idle_or_done():
    assert set(multiplexers.DELIVERED) == {"working", "blocked", "done"} and set(multiplexers.READY) == {"idle", "done"}


def test_clean_env_takes_the_basics_from_the_shell_and_quotes_the_pairs():
    assert multiplexers.clean_env(["A=1", "B=two words"]) == \
        """env -i PATH="$PATH" HOME="$HOME" TERM="$TERM" LANG="$LANG" A=1 'B=two words'"""


@pytest.mark.parametrize("shell", [["/bin/zsh", "-fc"], ["/bin/bash", "-c"]])
def test_a_clean_line_hides_what_the_shell_exports_and_the_plain_line_does_not(shell):
    """The role pane's line, run for real: a marker the launching shell exports never reaches the command."""
    if not shutil.which(shell[0]):
        pytest.skip(f"{shell[0]} is not installed")
    probe = "/bin/sh -c 'echo ${MUSTER_MARKER-absent} $A $HOME'"
    env = {**os.environ, "MUSTER_MARKER": "leak"}

    def typed(line):
        return subprocess.run([*shell, line], env=env, capture_output=True, text=True, check=True).stdout.split()
    assert typed(f"{multiplexers.clean_env(['A=1'])} {probe}") == ["absent", "1", os.environ["HOME"]]
    assert typed(f"env A=1 {probe}") == ["leak", "1", os.environ["HOME"]]  # a launch with no role, as before


def test_tmux_is_a_multiplexer():
    assert multiplexers.get("tmux").NAME == "tmux"
