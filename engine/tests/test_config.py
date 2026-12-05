import re
from pathlib import Path

import pytest

from muster import config


@pytest.fixture(autouse=True)
def fresh_settings():
    config.settings.clear()
    config.settings.update(config.DEFAULTS)
    yield
    config.settings.clear()
    config.settings.update(config.DEFAULTS)


@pytest.fixture(autouse=True)
def hermes_is_installed(monkeypatch):
    """require() looks for the hermes executable on PATH and in ~/.local/bin: not the machine's business here."""
    monkeypatch.setattr(config.shutil, "which", lambda name: f"/usr/bin/{name}")


class StubCtx:
    def get_config(self, key, default):
        return default


def test_load_with_defaults_leaves_settings_equal_defaults():
    config.settings["agent_model"] = "changed"
    config.load(StubCtx())
    assert config.settings == config.DEFAULTS


def test_repos_parses_both_forms(tmp_path):
    config.settings["clone_root"] = str(tmp_path)
    config.settings["repos"] = ["o/a", "o/b=~/clones/b"]
    out = config.repos()
    assert out["o/a"] == (tmp_path / "a", "a", None)
    assert out["o/b"][0].is_absolute()
    assert out["o/b"][0].name == "b"
    assert "~" not in str(out["o/b"][0])
    assert out["o/b"][1] == "b"


def test_repos_takes_an_optional_base_suffix(tmp_path):
    config.settings["clone_root"] = str(tmp_path)
    config.settings["repos"] = ["o/a@develop", "o/b=/c/b@release/2", "o/c=/x/node_modules/@scope/c"]
    out = config.repos()
    assert out["o/a"] == (tmp_path / "a", "a", "develop")
    assert out["o/b"] == (Path("/c/b"), "b", "release/2")
    assert out["o/c"] == (Path("/x/node_modules/@scope/c"), "c", None)  # "/@" belongs to the path


@pytest.mark.parametrize("entry", ["o/a@bad..ref", "o/a@"])
def test_require_rejects_a_base_that_is_not_a_branch_name(entry):
    config.settings.update(approver_login="me", repos=[entry], approver_id=7)
    with pytest.raises(config.ConfigError, match="base"):
        config.require()


def test_repos_rejects_malformed_slug():
    config.settings["repos"] = ["foo"]
    with pytest.raises(config.ConfigError):
        config.repos()


def test_require_names_missing_keys_for_defaults():
    with pytest.raises(config.ConfigError) as e:
        config.require()
    for key in ("approver_login", "repos", "approver_id"):
        assert key in str(e.value)


@pytest.mark.parametrize("bad", ["x", -1, "7", 7.0, True])
def test_require_rejects_bad_approver_id(bad):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=bad)
    with pytest.raises(config.ConfigError, match="approver_id"):
        config.require()


def test_require_passes_when_configured():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7)
    config.require()


def test_data_dir_honors_hermes_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    assert config.data_dir() == tmp_path / "plugin-data" / "muster"
    assert config.notes_dir() == tmp_path / "plugin-data" / "muster" / "repos"


def test_workflow_text_reads_bundled_prompt():
    lines = config.workflow_text().splitlines()
    assert lines[0].startswith("1. Bug: reproduce it first")
    assert sum(1 for line in lines if re.match(r"\d+\. ", line)) == 13


def test_workflow_prompt_file_override(tmp_path):
    f = tmp_path / "w.md"
    f.write_text("  custom  \n")
    config.settings["workflow_prompt_file"] = str(f)
    assert config.workflow_text() == "custom"


@pytest.mark.parametrize("prefix", [None, "", 7])
def test_require_rejects_a_branch_prefix_that_is_not_a_non_empty_string(prefix):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, branch_prefix=prefix)
    with pytest.raises(config.ConfigError, match="branch_prefix"):
        config.require()


def test_setting_keys_avoid_hermes_reserved_roots():
    # ctx.get_config rejects these first segments (hermes_cli/plugins_state.py)
    assert not {"model", "plugins", "security", "settings"} & set(config.DEFAULTS)


def test_require_rejects_a_missing_or_empty_workflow_prompt_file(tmp_path):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7)
    for name, text in (("missing.md", None), ("empty.md", " \n")):
        path = tmp_path / name
        if text is not None:
            path.write_text(text)
        config.settings["workflow_prompt_file"] = str(path)
        with pytest.raises(config.ConfigError, match="workflow prompt file missing or empty"):
            config.require()


def test_require_rejects_an_unknown_agent_kind():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, agent_kind="gemini")
    with pytest.raises(config.ConfigError, match="agent_kind 'gemini'"):
        config.require()


@pytest.mark.parametrize("kind", config.KINDS)
def test_require_accepts_every_agent_kind(kind):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, agent_kind=kind, multiplexer="tmux")
    with pytest.raises(config.ConfigError, match="multiplexer 'tmux'"):  # the next check fails: the kind passed
        config.require()


def test_require_rejects_an_unknown_multiplexer():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, multiplexer="tmux")
    with pytest.raises(config.ConfigError, match="multiplexer 'tmux'"):
        config.require()


@pytest.mark.parametrize("prefix", ["bad prefix/", "a..b/", "x~"])
def test_require_rejects_a_branch_prefix_that_is_not_a_valid_ref(prefix):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, branch_prefix=prefix)
    with pytest.raises(config.ConfigError, match="branch_prefix"):
        config.require()


@pytest.mark.parametrize("key, bad", [("label", ""), ("label", "  "), ("label", None), ("board", 5), ("board", "")])
def test_require_rejects_a_label_or_board_that_is_not_a_non_empty_string(key, bad):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, **{key: bad})
    with pytest.raises(config.ConfigError, match=key):
        config.require()


@pytest.mark.parametrize("second", ["b/tools", "b/Tools=/elsewhere/Tools"])
def test_require_rejects_two_repos_whose_clone_directories_share_a_name(tmp_path, second):
    """herdr's worktree layout is <worktrees>/<clone name>/<branch>: the two would share every worktree."""
    config.settings.update(approver_login="me", repos=["a/tools", second], approver_id=7, clone_root=str(tmp_path))
    name = second.split("=")[-1].rsplit("/", 1)[-1]
    with pytest.raises(config.ConfigError) as e:
        config.require()
    assert str(e.value) == (f"repos a/tools and {second.split('=')[0]} share the clone directory name {name}; "
                            f"give one a path with repos: owner/name=/other/dir")


def test_require_accepts_same_named_repos_cloned_under_different_names(tmp_path):
    config.settings.update(approver_login="me", repos=["a/tools", "b/tools=/x/b-tools"], approver_id=7,
                           clone_root=str(tmp_path))
    config.require()


SENTRY = {"login": "sentry[bot]", "id": 39604003, "repos": ["o/a"]}


@pytest.mark.parametrize("auto", [[], [SENTRY], [{**SENTRY, "label": "auto-ok", "repos": ["O/A"]}]])
def test_require_accepts_auto_approvers(auto):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, auto_approvers=auto)
    config.require()


@pytest.mark.parametrize("auto", [
    None, SENTRY, ["sentry[bot]"],
    [{k: v for k, v in SENTRY.items() if k != "login"}], [{**SENTRY, "login": ""}],
    [{k: v for k, v in SENTRY.items() if k != "id"}], [{**SENTRY, "id": "39604003"}], [{**SENTRY, "id": True}],
    [{**SENTRY, "id": 0}],
    [{k: v for k, v in SENTRY.items() if k != "repos"}], [{**SENTRY, "repos": []}], [{**SENTRY, "repos": "o/a"}],
    [{**SENTRY, "repos": ["o/b"]}], [{**SENTRY, "label": ""}], [{**SENTRY, "label": 5}],
    [{**SENTRY, "label": "Agent-Ready"}], [{**SENTRY, "lable": "x"}],
])
def test_require_rejects_a_malformed_auto_approver(auto):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, auto_approvers=auto)
    with pytest.raises(config.ConfigError, match="auto_approvers"):
        config.require()


@pytest.mark.parametrize("change,key", [
    ({"project_owner": "o", "project_number": 0}, "project_number"),
    ({"project_owner": "o", "project_number": "5"}, "project_number"),
    ({"project_owner": "o", "project_number": True}, "project_number"),
    ({"project_owner": "", "project_number": 5}, "project_owner"),
    ({"project_owner": " ", "project_number": 5}, "project_owner"),
    ({"project_owner": "o", "project_number": 5, "project_status_field": ""}, "project_status_field"),
    ({"project_owner": "o", "project_number": 5, "project_status_value": None}, "project_status_value"),
])
def test_require_rejects_a_half_set_project(change, key):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, **change)
    with pytest.raises(config.ConfigError, match=key):
        config.require()


@pytest.mark.parametrize("owner,number", [("", 0), ("o", 5)])
def test_require_passes_with_no_project_or_a_whole_one(owner, number):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, project_owner=owner, project_number=number)
    config.require()


@pytest.mark.parametrize("change, missing", [
    ({"notify_chat_id": ""}, "notify_chat_id"),
    ({"notify_user_id": ""}, "notify_user_id"),
    ({"notify_user_id": []}, "notify_user_id"),
    ({"notify_user_id": "42, "}, "notify_user_id"),
    ({"notify_topics": "yes"}, "notify_topics"),
])
def test_require_rejects_topics_without_a_group(change, missing):
    config.settings.update({"approver_login": "me", "repos": ["o/a"], "approver_id": 7, "notify_topics": True,
                            "notify_chat_id": "-100123", "notify_user_id": "42", **change})
    with pytest.raises(config.ConfigError, match=missing):
        config.require()


BASE = {"approver_login": "me", "repos": ["o/a"], "approver_id": 7}


def test_require_rejects_an_unknown_platform():
    config.settings.update(BASE, notify_platform="discord")
    with pytest.raises(config.ConfigError, match="telegram, slack"):
        config.require()


@pytest.mark.parametrize("change, missing", [
    ({"notify_chat_id": ""}, "notify_chat_id"),
    ({"notify_user_id": ""}, "notify_user_id"),
    ({"notify_chat_type": "dm"}, "notify_chat_type"),
])
def test_require_rejects_slack_without_a_channel_and_approvers(change, missing):
    config.settings.update({**BASE, "notify_platform": "slack", "notify_chat_id": "C1", "notify_user_id": "U1", **change})
    with pytest.raises(config.ConfigError, match=missing):
        config.require()


@pytest.mark.parametrize("users", ["U1", "U1,U2", ["U1", "U2"]])
def test_require_passes_slack_with_a_channel_and_approvers(users):
    config.settings.update(BASE, notify_platform="slack", notify_chat_id="C1", notify_user_id=users,
                           notify_chat_type="group", notify_topics=True)
    config.require()


@pytest.mark.parametrize("users", ["42,43", ["42", "43"]])
def test_require_passes_telegram_topics_with_several_approvers(users):
    config.settings.update(BASE, notify_topics=True, notify_chat_id="-100123", notify_user_id=users)
    config.require()


def test_topics_are_off_by_default():
    assert config.DEFAULTS["notify_topics"] is False


@pytest.mark.parametrize("key, value, match", [
    ("srt_bin", "", "srt_bin"),
    ("sandbox_reads", "~/x", "sandbox_reads"),
    ("sandbox_reads", [7], "sandbox_reads"),
    ("sandbox_reads", ["uv-cache"], "sandbox_reads"),
    ("role_prepare", ["no-equals-sign"], "role_prepare"),
    ("role_prepare", ["not a slug=cmd"], "role_prepare"),
    ("role_prepare", ["o/a="], "role_prepare"),
    ("role_prepare_domains", ["https://pypi.org"], "role_prepare_domains"),
    ("role_agent_domains", ["https://api.openai.com"], "role_agent_domains"),
    ("role_agent_domains", [7], "role_agent_domains"),
    ("role_agent_domains", ["*"], "role_agent_domains"),
    ("role_agent_domains", ["*.openai.com"], "role_agent_domains"),
    ("reviewer_model", ["o/r"], "reviewer_model"),
    ("reviewer_model", ["not a slug=opus"], "reviewer_model"),
    ("reviewer_model", ["o/r="], "reviewer_model"),
    ("reviewer_model", ["o/r=two words"], "reviewer_model"),
    ("reviewer_model", [7], "reviewer_model"),
    ("model_names", ["sonnet"], "model_names"),
    ("model_names", ["gpt=gpt-6"], "model_names"),
    ("model_names", ["sonnet="], "model_names"),
    ("model_names", ["sonnet=two words"], "model_names"),
    ("model_names", [7], "model_names"),
    ("model_names", ["sonnet=a", "sonnet=b"], "model_names"),
    ("model_names", ["claude:sonnet=x"], "model_names"),
    ("model_names", ["gemini:sonnet=x"], "model_names"),
    ("model_names", ["codex:sonnet=a", "codex:sonnet=b"], "model_names"),
])
def test_require_rejects_bad_role_settings(key, value, match):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7)
    config.settings[key] = value
    with pytest.raises(config.ConfigError, match=match):
        config.require()


def test_agent_domains_and_a_provider_model_for_a_reviewer_are_accepted():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7, role_agent_domains=["api.openai.com"],
                           reviewer_model=["o/a=openai/gpt-5.4-mini"])
    config.require()
    assert config.DEFAULTS["role_agent_domains"] == []


def test_model_names_take_one_model_per_model_name():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7,
                           model_names=["sonnet=gpt-6.2-sol", "opus=gpt-6.2", "haiku=provider/small-1"])
    config.require()


def test_model_names_may_name_the_agent_once_per_model_name():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7,
                           model_names=["sonnet=gpt-6.2-sol", "codex:sonnet=gpt-6.2", "omp:sonnet=openai/gpt-5.4"])
    config.require()


def test_role_settings_are_in_the_plugin_schema():
    text = (Path(__file__).resolve().parent.parent / "plugin.yaml").read_text()
    for key in ("srt_bin", "sandbox_reads", "role_prepare", "role_prepare_domains", "role_agent_domains",
                "reviewer_model", "model_names"):
        assert f"\n  {key}: " in text


def test_no_rule_is_set_by_default():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7)
    for key in config.REPO_KEYS:
        assert config.DEFAULTS[key] == []
        assert config.repo_value(key, "o/a") is None
    assert config.merge_paths("o/a") == []
    config.require()


def test_a_whole_set_of_rules_passes():
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7)
    config.settings.update(merge_rule=["o/a=by-itself"], merge_paths=["o/a=src/, docs/decisions/,README.md"],
                           deploy_branch=["O/A=production"], release_rule=["o/a=ask-me"],
                           live_check=["o/a=curl -fsS https://x.test/health?v=1"], rollback_rule=["o/a=by-itself"])
    config.require()
    assert config.merge_paths("o/a") == ["src/", "docs/decisions/", "README.md"]
    assert config.repo_value("deploy_branch", "o/a") == "production"
    assert config.repo_value("live_check", "o/a").endswith("health?v=1")


@pytest.mark.parametrize("changes, match", [
    ({"merge_rule": "by-itself"}, "merge_rule"),
    ({"merge_rule": ["o/a"]}, "owner/name=value"),
    ({"merge_rule": ["o/a=auto"]}, "ask-me, by-itself"),
    ({"merge_rule": ["o/b=ask-me"]}, "not in repos"),
    ({"release_rule": ["o/a=never", "O/A=ask-me"], "deploy_branch": ["o/a=production"]}, "twice"),
    ({"merge_rule": ["o/a=by-itself"]}, "needs a merge_paths entry"),
    ({"merge_paths": ["o/a=/src/"]}, "merge_paths"),
    ({"merge_paths": ["o/a=../x/"]}, "merge_paths"),
    ({"merge_paths": ["o/a=src/*.py"]}, "merge_paths"),
    ({"merge_paths": ["o/a=a\\b"]}, "merge_paths"),
    ({"deploy_branch": ["o/a=bad..ref"]}, "deploy_branch"),
    ({"release_rule": ["o/a=by-itself"]}, "has no deploy_branch"),
    ({"live_check": ["o/a=true"]}, "has no deploy_branch"),
    ({"rollback_rule": ["o/a=by-itself"], "deploy_branch": ["o/a=production"]}, "needs a live_check"),
])
def test_require_rejects_bad_rule_settings(changes, match):
    config.settings.update(approver_login="me", repos=["o/a"], approver_id=7)
    config.settings.update(changes)
    with pytest.raises(config.ConfigError, match=match):
        config.require()


def test_rule_settings_are_in_the_plugin_schema():
    text = (Path(__file__).resolve().parent.parent / "plugin.yaml").read_text()
    for key in config.REPO_KEYS:
        assert f"\n  {key}: " in text


def test_agent_model_belongs_to_the_configured_kind(monkeypatch):
    monkeypatch.setitem(config.settings, "agent_kind", "claude")
    monkeypatch.setitem(config.settings, "agent_model", "sonnet")
    assert config.model_for("claude") == "sonnet"
    assert config.model_for("codex") == ""
    assert config.model_for("codex", "gpt-x") == "gpt-x"
    assert config.model_for("claude", "opus") == "opus"


def test_every_rule_setting_is_in_the_manual():
    page = (Path(__file__).resolve().parents[2] / "docs" / "muster" / "setup.md").read_text()
    heading = "\n## Merge, release and the live check\n"
    assert heading in page
    section = page.split(heading, 1)[1].split("\n## ", 1)[0]
    for key in config.REPO_KEYS:
        assert f"\x60{key}\x60" in section
    for words in ("LIVE_SHA", "Release now", "Hold for later"):
        assert words in section
    assert not re.search(r"supervised|walled|sandboxed|ad[ -]hoc", section, re.IGNORECASE)
