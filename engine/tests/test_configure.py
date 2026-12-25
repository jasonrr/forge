import tomllib

import pytest

pytest.importorskip("tomlkit", reason="muster configure needs engine/.venv (uv sync); Hermes's Python lacks tomlkit")

from muster import config, configure


def test_with_names_replaces_one_agents_entries_and_keeps_the_rest():
    entries = ["sonnet=x", "codex:sonnet=a", "omp:opus=b"]
    assert configure.names_of(entries, "omp") == {"opus": "b"}
    assert configure.with_names(entries, "codex", {"haiku": "h", "sonnet": "", "opus": "o"}) == [
        "sonnet=x", "omp:opus=b", "codex:haiku=h", "codex:opus=o"]


def test_apply_sets_keys_and_keeps_comments():
    text = '# mine\nrepos = ["a/b"]  # keep\nmultiplexer = "herdr"\n'
    out = configure.apply(text, {"multiplexer": "orca", "model_names": ["codex:sonnet=gpt-6.1-terra"]})
    assert "# mine" in out and "# keep" in out
    data = tomllib.loads(out)
    assert data["multiplexer"] == "orca" and data["repos"] == ["a/b"] and data["model_names"] == ["codex:sonnet=gpt-6.1-terra"]
    assert tomllib.loads(configure.apply("", {"repos": ["o/a"]})) == {"repos": ["o/a"]}


def test_problem_names_what_require_refuses_and_restores_settings():
    before = dict(config.settings)
    assert configure.problem({"approver_login": "me", "approver_id": 7, "repos": ["o/a"]}, {}) is None
    assert "approver_id" in configure.problem({"approver_login": "me", "approver_id": 0, "repos": ["o/a"]}, {})
    assert config.settings == before


def test_problem_needs_no_command_on_the_path(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(config.shutil, "which", lambda _name: None)
    assert configure.problem({"approver_login": "me", "approver_id": 7, "repos": ["o/a"]}, {}) is None


def test_problem_refuses_unknown_keys():
    assert configure.problem({}, {"bogus": 1}) == "muster: unknown settings ['bogus']"


class Script:
    """Answers in order, whatever the method; records each question."""

    def __init__(self, *answers):
        self.answers, self.asked, self.defaults = list(answers), [], []

    def _next(self, message):
        self.asked.append(message)
        return self.answers.pop(0)

    def text(self, message, default="", validate=None, multiline=False):
        return self._next(message)

    def select(self, message, choices, default):
        return self._next(message)

    def password(self, message):
        return self._next(message)

    def confirm(self, message, default):
        self.defaults.append(default)
        return self._next(message)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSTER_HOME", str(tmp_path))
    monkeypatch.setattr(configure, "gh_user", lambda: None)
    return tmp_path


def test_main_writes_the_answers_keeps_comments_and_a_backup(home):
    (home / "config.toml").write_text('# mine\nrepos = ["o/a"]\napprover_login = "me"\napprover_id = 7\n')
    ask = Script("me", "7", "o/a\no/b", "herdr", "claude", "",
                 True, "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", False, False, "", True)
    assert configure.main(None, ask) == 0
    out = (home / "config.toml").read_text()
    assert "# mine" in out
    data = tomllib.loads(out)
    assert data["repos"] == ["o/a", "o/b"]
    assert data["model_names"] == ["codex:haiku=gpt-6-luna", "codex:sonnet=gpt-6.1-terra", "codex:opus=gpt-6.2-sol"]
    assert "multiplexer" not in data  # unchanged from the default: not written
    [backup] = home.glob("config.toml.bak-*")
    assert backup.read_text().startswith("# mine")


def test_main_refused_by_the_check_and_not_saved_leaves_the_file(home):
    (home / "config.toml").write_text('repos = ["o/a"]\n')
    ask = Script("me", "0", "o/a", "herdr", "claude", "", False, False, False, "", False)
    assert configure.main(None, ask) == 1
    assert (home / "config.toml").read_text() == 'repos = ["o/a"]\n'
    assert "Save anyway?" in ask.asked[-1]


def test_main_without_a_terminal_asks_nothing(home, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert configure.main(None) == 2
    assert not (home / "config.toml").exists()


GOOD = 'repos = ["o/a"]\napprover_login = "me"\napprover_id = 7\n'


def test_a_different_gh_login_does_not_default_to_replacing_the_approver(home, monkeypatch):
    monkeypatch.setattr(configure, "gh_user", lambda: ("bot", 999))
    ask = Script(False, "me", "7", "o/a", "herdr", "claude", "", False, False, False, "")
    configure.ask_all(ask, {"approver_login": "me", "approver_id": 7, "repos": ["o/a"]})
    assert ask.defaults[0] is False


def test_approver_login_is_stripped(home):
    ask = Script(" me ", "7", "o/a", "herdr", "claude", "", False, False, False, "")
    assert configure.ask_all(ask, {})["approver_login"] == "me"


def test_keeping_every_model_changes_nothing(home):
    (home / "config.toml").write_text(GOOD + 'model_names = ["codex:opus=o", "codex:sonnet=s"]\n')
    ask = Script("me", "7", "o/a", "herdr", "claude", "", True, "", "s", "o", False, False, "")
    assert configure.main(None, ask) == 0
    assert (home / "config.toml").read_text().endswith('"codex:sonnet=s"]\n')
    assert not list(home.glob("config.toml.bak-*"))


def test_missing_questionary_or_tomlkit_is_one_line(home, monkeypatch, capsys):
    def missing():
        raise ImportError("questionary")

    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(configure, "Questions", missing)
    assert configure.main(None) == 2
    assert "needs questionary and tomlkit" in capsys.readouterr().err


def test_an_unreadable_config_is_refused_not_a_traceback(home):
    (home / "config.toml").write_bytes(b"\xff\xfe")
    assert configure.main(None, Script()) == 2


KEEP = ("me", "7", "o/a", "herdr", "claude", "", False, False, False)


def test_a_blank_release_code_writes_no_file(home):
    (home / "config.toml").write_text(GOOD)
    assert configure.main(None, Script(*KEEP, "")) == 0
    assert not (home / "release-code").exists()


def test_a_release_code_is_stored_hashed_and_not_in_config_toml(home):
    from muster import release_code

    (home / "config.toml").write_text(GOOD)
    assert configure.main(None, Script(*KEEP, "orchid-7", True)) == 0
    assert release_code.matches("orchid-7") is True
    assert "orchid" not in (home / "config.toml").read_text()
    assert not list(home.glob("config.toml.bak-*"))  # only the code changed


def test_only_the_code_changed_the_confirm_does_not_name_config_toml(home):
    (home / "config.toml").write_text(GOOD)
    ask = Script(*KEEP, "orchid-7", True)
    assert configure.main(None, ask) == 0
    assert ask.asked[-1] == "Set the release code?"


def test_a_short_code_says_why_before_asking_again(home, capsys):
    configure.ask_all(Script(*KEEP, "abc", "orchid-7"), {"approver_login": "me", "approver_id": 7, "repos": ["o/a"]})
    assert "6 characters or more" in capsys.readouterr().out


def test_a_short_code_is_asked_again(home):
    ask = Script(*KEEP, "abc", "orchid-7")
    assert configure.ask_all(ask, {"approver_login": "me", "approver_id": 7, "repos": ["o/a"]})["release_code"] == "orchid-7"


def test_changed_array_keeps_comments():
    text = 'repos = [\n  "o/a", # first\n  "o/b", # second\n]\n'
    out = configure.apply(text, {"repos": ["o/a", "o/b", "o/c"]})
    assert '# first' in out and '# second' in out
    assert tomllib.loads(out)['repos'] == ['o/a', 'o/b', 'o/c']


def test_unknown_model_names_survive_known_name_updates():
    assert 'codex:Sonnet=x' in configure.with_names(['codex:Sonnet=x', 'codex:sonnet=y'], 'codex', {'sonnet': 'z'})


def test_changed_agent_model_default_is_blank(home):
    class Defaults(Script):
        def text(self, message, default='', validate=None, multiline=False):
            if message.startswith('agent_model:'):
                assert default == ''
            return super().text(message, default, validate, multiline)
    configure.ask_all(Defaults('me', '7', 'o/a', 'herdr', 'codex', '', False, False, False, ''),
                      {'agent_kind': 'claude', 'agent_model': 'opus'})


def test_bad_clone_root_is_controlled_refusal():
    assert 'clone_root' in configure.problem({'approver_login': 'me', 'approver_id': 7, 'repos': ['o/a']}, {'clone_root': 5})


def test_malformed_question_default_is_refused(home, capsys):
    (home / 'config.toml').write_text('repos = [5]\n')
    assert configure.main(None, Script()) == 2
    assert 'repos' in capsys.readouterr().err


def test_removed_array_entries_keep_comments():
    text = 'repos = [\n  "o/a", # first\n  "o/b", # second\n]\n'
    for values in (['o/a'], []):
        out = configure.apply(text, {'repos': values})
        assert '# first' in out and '# second' in out
        assert tomllib.loads(out)['repos'] == values


def test_array_comments_are_not_duplicated():
    text = 'repos = [\n # standalone\n "o/a", # inline\n # trailing\n]\n'
    for values in (['o/a'], [], ['o/a', 'o/b']):
        out = configure.apply(text, {'repos': values})
        for comment in ('# standalone', '# inline', '# trailing'):
            assert out.count(comment) == 1
        assert tomllib.loads(out)['repos'] == values


@pytest.mark.parametrize("multiplexer", ["tmux", "rex"])
def test_tmux_and_rex_are_configurable_multiplexers(multiplexer):
    assert multiplexer in configure.MULTIPLEXERS
