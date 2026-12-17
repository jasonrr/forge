"""roles: a role's contract, and the paths one run fills it with."""

from pathlib import Path

import pytest

from muster import config, core, roles, runs

RUN = {"card": "t_r1", "role": "coder", "worktree": "/wt", "git_dir": "/clone/.git", "repo": "o/r"}


def test_an_unknown_role_is_refused_by_name():
    with pytest.raises(core.LaunchError, match="tester.*coder.*debugger.*planner"):
        roles.get("tester")


def test_every_contract_has_the_same_keys():
    keys = {"tools", "reads", "writes", "locked", "network", "loopback", "outputs", "blocked", "done", "prompt"}
    assert all(set(role) == keys for role in roles.ROLES.values())
    assert {role["done"] for role in roles.ROLES.values()} <= {"verify", "report", "findings", "plan", "answer"}


def test_no_role_has_a_network_or_a_web_tool():
    for role in roles.ROLES.values():
        assert role["network"] == []
        assert not {"WebFetch", "WebSearch", "Agent", "NotebookEdit", "AskUserQuestion"} & set(role["tools"])


def test_a_coder_writes_the_worktree_and_its_cache_only():
    got = roles.resolve(RUN)
    cache = str(runs.run_dir("t_r1") / "cache")
    assert got["writes"] == ["/wt", cache]
    assert got["reads"] == ["/wt", "/clone/.git", cache]
    assert got["locked"] == ["/wt/.git"]  # the pointer to its git directory: muster's git must not be redirected
    assert got["blocked"] == "/wt/BLOCKED.md"


ORCH = {"card": "t_1", "role": "orchestrator", "worktree": "/wt", "git_dir": "/g"}


def test_the_orchestrator_reads_the_tree_and_writes_only_its_own_folder_and_cache():
    got, orch = roles.resolve(ORCH), str(runs.run_dir("t_1") / "orchestrator")
    cache, scratch = (str(runs.run_dir("t_1") / n) for n in ("cache", "scratch"))
    extra = [str(Path(p).expanduser()) for p in config.settings["sandbox_reads"]]
    assert got["reads"] == ["/wt", "/g", cache, scratch, orch, *extra]
    assert got["writes"] == [orch, cache] and got["locked"] == ["/wt"]
    assert got["network"] == [] and got["loopback"] is False and "Edit" not in got["tools"]


def test_no_other_role_can_reach_the_orchestrator_folder():
    orch = runs.run_dir("t_1") / "orchestrator"
    for name in roles.ROLES:
        if name == "orchestrator":
            continue
        got = roles.resolve({**ORCH, "role": name})
        for entry in got["reads"] + got["writes"] + got["locked"]:
            assert not orch.is_relative_to(entry), (name, entry)
        assert any(orch.is_relative_to(h) for h in got["hidden"]), name


def test_home_and_musters_own_folders_are_hidden_from_every_role(monkeypatch):
    monkeypatch.setitem(config.settings, "gh_config_dir", "/bot/gh")
    hidden = roles.resolve(RUN)["hidden"]
    assert hidden[0] == str(Path.home())
    assert {str(config.data_dir()), str(config.home()), "/bot/gh"} <= set(hidden)
    assert len(hidden) == len(set(hidden))


def test_with_no_bot_login_configured_nothing_extra_is_hidden(monkeypatch):
    monkeypatch.setitem(config.settings, "gh_config_dir", "")
    assert roles.hidden() == [str(Path.home()), str(config.data_dir()), str(config.home())]


def test_a_debugger_cannot_write_the_worktree_and_has_no_edit_tool():
    got = roles.resolve({**RUN, "role": "debugger"})
    scratch = str(runs.run_dir("t_r1") / "scratch")
    assert got["locked"] == ["/wt"]
    assert "/wt" not in got["writes"] and scratch in got["writes"]
    assert "Edit" not in got["tools"] and "Write" in got["tools"]  # Write reaches scratch only (claude.role_settings)
    assert got["outputs"] == [f"{scratch}/root-cause.md", f"{scratch}/repro.sh"]
    assert got["blocked"] == f"{scratch}/BLOCKED.md"


def test_sandbox_reads_are_added_to_every_roles_reads(monkeypatch):
    monkeypatch.setitem(config.settings, "sandbox_reads", ["~/.local/share/uv"])
    assert roles.resolve(RUN)["reads"][-1] == str(Path("~/.local/share/uv").expanduser())


def test_resolve_does_not_change_the_contract_in_code():
    before = repr(roles.ROLES)
    roles.resolve(RUN)["writes"].append("/elsewhere")
    assert repr(roles.ROLES) == before


@pytest.mark.parametrize("git_dir, want", [("/clone/.git/worktrees/fix-x", "/clone/.git"), ("/clone/.git", "/clone/.git"),
                                           ("/x/worktrees/.git", "/x/worktrees/.git")])
def test_common_git_dir(git_dir, want):
    assert roles.common_git_dir(git_dir) == Path(want)


def test_the_reviewer_is_the_debuggers_wall_plus_loopback():
    got = roles.ROLES["reviewer"]
    assert got == {**roles.ROLES["debugger"], "loopback": True, "outputs": [], "done": "findings",
                   "prompt": "role-reviewer"}
    assert roles.resolve({**RUN, "role": "reviewer"})["loopback"] is True
    assert roles.resolve(RUN)["loopback"] is False


def test_the_planner_writes_the_plans_folder_and_nothing_else_in_the_tree():
    assert roles.ROLES["planner"] == {
        "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
        "reads": ["{worktree}", "{git}", "{cache}", "{scratch}"],
        "writes": ["{worktree}/docs/plans", "{scratch}", "{cache}"],
        "locked": ["{worktree}/.git"], "network": [], "loopback": False, "outputs": [],
        "blocked": "{scratch}/BLOCKED.md", "done": "plan", "prompt": "role-planner"}
    got = roles.resolve({**RUN, "role": "planner"})
    assert got["writes"][0] == "/wt/docs/plans" and len(got["writes"]) == 3
    assert got["loopback"] is False


def test_reviewer_model_is_per_repo_and_defaults_to_sonnet(monkeypatch):
    assert roles.reviewer_model("o/r") == "sonnet"
    monkeypatch.setitem(config.settings, "reviewer_model", ["O/R=opus"])
    assert roles.reviewer_model("o/r") == "opus"
    assert roles.reviewer_model("o/other") == "sonnet"


def test_prepare_command_is_per_repo_and_case_insensitive(monkeypatch):
    monkeypatch.setitem(config.settings, "role_prepare", ["O/R=uv sync --frozen", "o/other=npm ci"])
    assert roles.prepare_command("o/r") == "uv sync --frozen"
    assert roles.prepare_command("o/none") is None


def test_repo_settings_keep_their_results_for_every_kind_of_entry(monkeypatch):
    monkeypatch.setitem(config.settings, "reviewer_model", ["o/r=", "o/eq=a=b"])
    monkeypatch.setitem(config.settings, "role_prepare", ["o/r=", "o/eq=make A=1", "O/Up=npm ci"])
    assert roles.reviewer_model("O/R") == "" and roles.reviewer_model("o/eq") == "a=b"
    assert roles.prepare_command("o/r") == "" and roles.prepare_command("o/eq") == "make A=1"
    assert roles.prepare_command("o/up") == "npm ci" and roles.prepare_command("o/none") is None
    assert roles.reviewer_model("o/none") == "sonnet"


def test_a_model_name_is_claudes_own_name_and_another_kinds_model_names_entry(monkeypatch):
    monkeypatch.setitem(config.settings, "model_names", ["sonnet=gpt-6.2-sol", " opus = gpt-6.2 "])
    assert roles.mapped_model("claude", "sonnet") == "sonnet"  # identity: model_names is ignored for claude
    assert roles.mapped_model("claude", "haiku") == "haiku"
    assert roles.mapped_model("codex", "sonnet") == "gpt-6.2-sol"
    assert roles.mapped_model("codex", "opus") == "gpt-6.2"
    assert roles.mapped_model("codex", "gpt-x") == "gpt-x"  # not a model name: as given
    assert roles.mapped_model("codex", "") == ""  # the harness's own default
    with pytest.raises(core.LaunchError, match=r"model_names.*haiku"):
        roles.mapped_model("codex", "haiku")


def test_a_model_names_entry_for_the_kind_wins_over_one_for_every_kind(monkeypatch):
    monkeypatch.setitem(config.settings, "model_names",
                        ["sonnet=gpt-6.2-sol", "omp:sonnet=openai/gpt-5.4", " codex : opus = gpt-6.2 "])
    assert roles.mapped_model("omp", "sonnet") == "openai/gpt-5.4"
    assert roles.mapped_model("codex", "sonnet") == "gpt-6.2-sol"  # no codex entry: the one for every kind
    assert roles.mapped_model("codex", "opus") == "gpt-6.2"
    assert roles.mapped_model("claude", "sonnet") == "sonnet"
    with pytest.raises(core.LaunchError, match=r"model_names.*opus.*pi"):
        roles.mapped_model("pi", "opus")  # codex's entry is not pi's
