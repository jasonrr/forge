# muster configure — plan

**Goal:** a `muster configure` command that asks for standalone muster's main settings and writes `config.toml`, keeping its comments.

**Design:** `docs/decisions/2026-12-02-muster-configure.md`

**Branch:** `feat/muster-configure`

**Verify the whole feature:** `bash -c 'cd engine && uv run pytest -q tests/test_configure.py tests/test_cli.py tests/test_config.py' && bash scripts/publish.test.sh`

Hermes already asks for consent before it installs muster's packages (the pyproject has a build system and a dev group, `pm/plugin_declarations.py`), so the two new packages change no install step: they join Hermes's environment on the next install or update the person says yes to.

Build with **Full access**: task 1 adds two packages, and `uv run` installs them from PyPI. A Sandboxed run has no network after its setup step.

Followed: `cli.standalone` and `cli.setup` (`engine/muster/cli.py`); `config.load_file`, `config.home` and `config.require` (`engine/muster/config.py`); the per-agent `model_tiers` form from `docs/decisions/2026-12-02-agent-models.md` (`roles.tier`). `scripts/test-engine.sh` picks Hermes's Python first, which has neither package, so the new test file skips itself there with a reason, and the Verify lines run it with `uv run` in `engine/` (its own `.venv`). `engine/uv.lock` is not tracked: leave it untracked.

## Task 1
**The packages and the pure functions of muster/configure.py**

- **Exists because:** the command needs a TOML writer that keeps comments, and a way to change one agent's `model_tiers` entries without touching the others.
- **Model:** sonnet
- **Files:** `engine/pyproject.toml`, new `engine/muster/configure.py`, new `engine/tests/test_configure.py`.
- **Interfaces:** `configure.tiers_of(entries, agent) -> dict`, `configure.with_tiers(entries, agent, models) -> list`, `configure.apply(text, values) -> str`, `configure.problem(values, current) -> str | None`. Task 2 uses all four.

Steps, test first:

1. Create `engine/tests/test_configure.py` with exactly:

```python
import tomllib

import pytest

pytest.importorskip("tomlkit", reason="muster configure needs engine/.venv (uv sync); Hermes's Python lacks tomlkit")

from muster import config, configure


def test_with_tiers_replaces_one_agents_entries_and_keeps_the_rest():
    entries = ["sonnet=x", "codex:sonnet=a", "omp:opus=b"]
    assert configure.tiers_of(entries, "omp") == {"opus": "b"}
    assert configure.with_tiers(entries, "codex", {"haiku": "h", "sonnet": "", "opus": "o"}) == [
        "sonnet=x", "omp:opus=b", "codex:haiku=h", "codex:opus=o"]


def test_apply_sets_keys_and_keeps_comments():
    text = '# mine\nrepos = ["a/b"]  # keep\nhost = "herdr"\n'
    out = configure.apply(text, {"host": "orca", "model_tiers": ["codex:sonnet=gpt-6.1-terra"]})
    assert "# mine" in out and "# keep" in out
    data = tomllib.loads(out)
    assert data["host"] == "orca" and data["repos"] == ["a/b"] and data["model_tiers"] == ["codex:sonnet=gpt-6.1-terra"]
    assert tomllib.loads(configure.apply("", {"repos": ["o/a"]})) == {"repos": ["o/a"]}


def test_problem_names_what_require_refuses_and_restores_settings():
    before = dict(config.settings)
    assert configure.problem({"approver_login": "me", "approver_id": 7, "repos": ["o/a"]}, {}) is None
    assert "approver_id" in configure.problem({"approver_login": "me", "approver_id": 0, "repos": ["o/a"]}, {})
    assert config.settings == before
```

   Do step 2 first if you like: until the packages are added, `uv run` skips the file instead of failing. After step 2, `bash -c 'cd engine && uv run pytest -q tests/test_configure.py'` fails with no module `muster.configure`.

2. In `engine/pyproject.toml`, under `[project]`, after the `requires-python` line, add:

```toml
dependencies = ["questionary>=2", "tomlkit>=0.13"]
```

3. Create `engine/muster/configure.py` with exactly:

```python
"""muster configure: write standalone muster's settings by asking (docs/decisions/2026-12-02-muster-configure.md).

Standalone only. Under Hermes the Plugins hub edits the same keys from plugin.yaml's config_schema. questionary and
tomlkit are imported inside the functions that use them, so nothing else in muster loads them.
"""

import shutil
import subprocess
import sys
import time

from . import config

AGENTS = ("codex", "pi", "omp")  # the kinds model_tiers maps (claude uses the tier names as they are)
HOSTS = ("herdr", "orca", "herdr-core")


def tiers_of(entries, agent):
    """{tier: model} of the model_tiers entries that name agent (`codex:sonnet=gpt-6.1-terra`)."""
    found = {}
    for item in entries:
        name, _, model = item.partition("=")
        owner, colon, word = name.rpartition(":")
        if colon and owner.strip() == agent:
            found[word.strip()] = model.strip()
    return found


def with_tiers(entries, agent, models):
    """entries without agent's own, then agent's from models ({tier: model}; a blank model is left out), in TIERS
    order. Entries with no agent and other agents' entries stay where they were."""
    kept = [item for item in entries if item.partition("=")[0].rpartition(":")[0].strip() != agent]
    return kept + [f"{agent}:{tier}={models[tier]}" for tier in config.TIERS if models.get(tier)]


def apply(text, values):
    """text (a config.toml, "" for none) with each key of values set, its comments and line order kept."""
    import tomlkit

    doc = tomlkit.parse(text)
    for key, value in values.items():
        doc[key] = value
    return tomlkit.dumps(doc)


def problem(values, current):
    """config.require()'s refusal of the settings current (the file's) plus values would make, or None.
    config.settings is restored afterwards."""
    saved = dict(config.settings)
    try:
        config.settings.clear()
        config.settings.update({**config.DEFAULTS, **current, **values, "notify_topics": False})  # as load_file: no chat standalone
        config.require()
        return None
    except config.ConfigError as error:
        return str(error)
    finally:
        config.settings.clear()
        config.settings.update(saved)
```

**Verify:** `bash -c 'cd engine && uv run pytest -q tests/test_configure.py'`

## Task 2
**The questions, the command and the docs**

- **Exists because:** without it a person still writes `config.toml` by hand, as on 2026-12-02 when a hand-off stopped on "model_tiers has no haiku entry".
- **Model:** sonnet
- **Files:** `engine/muster/configure.py`, `engine/muster/cli.py`, `engine/tests/test_configure.py`, `engine/tests/test_cli.py`, `docs/muster/setup.md`.
- **Interfaces:** `configure.main(args, ask=None) -> int`; `ask` is any object with `text(message, default="", validate=None, multiline=False)`, `select(message, choices, default)` and `confirm(message, default)`. `cli.setup(parser)` now returns its subparsers object.

Steps, test first:

1. Append to `engine/tests/test_configure.py`:

```python


class Script:
    """Answers in order, whatever the method; records each question."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def _next(self, message):
        self.asked.append(message)
        return self.answers.pop(0)

    def text(self, message, default="", validate=None, multiline=False):
        return self._next(message)

    def select(self, message, choices, default):
        return self._next(message)

    def confirm(self, message, default):
        return self._next(message)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSTER_HOME", str(tmp_path))
    monkeypatch.setattr(configure, "gh_user", lambda: None)
    return tmp_path


def test_main_writes_the_answers_keeps_comments_and_a_backup(home):
    (home / "config.toml").write_text('# mine\nrepos = ["o/a"]\napprover_login = "me"\napprover_id = 7\n')
    ask = Script("me", "7", "o/a\no/b", "herdr", "claude", "",
                 True, "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", False, False, True)
    assert configure.main(None, ask) == 0
    out = (home / "config.toml").read_text()
    assert "# mine" in out
    data = tomllib.loads(out)
    assert data["repos"] == ["o/a", "o/b"]
    assert data["model_tiers"] == ["codex:haiku=gpt-6-luna", "codex:sonnet=gpt-6.1-terra", "codex:opus=gpt-6.2-sol"]
    assert "host" not in data  # unchanged from the default: not written
    [backup] = home.glob("config.toml.bak-*")
    assert backup.read_text().startswith("# mine")


def test_main_refused_by_the_check_and_not_saved_leaves_the_file(home):
    (home / "config.toml").write_text('repos = ["o/a"]\n')
    ask = Script("me", "0", "o/a", "herdr", "claude", "", False, False, False, False)
    assert configure.main(None, ask) == 1
    assert (home / "config.toml").read_text() == 'repos = ["o/a"]\n'
    assert "Save anyway?" in ask.asked[-1]


def test_main_without_a_terminal_asks_nothing(home, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert configure.main(None) == 2
    assert not (home / "config.toml").exists()
```

   In `engine/tests/test_cli.py`, after `test_every_subcommand_is_wired_to_its_own_function`, add:

```python
def test_configure_is_standalone_only_and_runs_before_any_settings_load(monkeypatch):
    hermes = argparse.ArgumentParser()
    cli.setup(hermes)
    with pytest.raises(SystemExit):
        hermes.parse_args(["configure"])
    from muster import configure

    monkeypatch.setattr(configure, "main", lambda args: 5)
    monkeypatch.setattr(config, "load_file", lambda: (_ for _ in ()).throw(AssertionError("loaded settings")))
    assert cli.standalone(["configure"]) == 5
```

   Run `bash -c 'cd engine && uv run pytest -q tests/test_configure.py tests/test_cli.py'`: the new tests fail.

2. Append to `engine/muster/configure.py` exactly:

```python


def gh_user():
    """(login, id) of the gh login, or None when gh is missing, logged out or slow."""
    try:
        done = subprocess.run(["gh", "api", "user", "--jq", '.login + " " + (.id | tostring)'],
                              capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    login, _, number = done.stdout.strip().partition(" ")
    return (login, int(number)) if done.returncode == 0 and login and number.isdigit() else None


class Questions:
    """The questions, through questionary. Tests pass an object with the same three methods instead."""

    def __init__(self):
        import questionary

        self.q = questionary

    @staticmethod
    def _answer(question):
        answer = question.ask()
        if answer is None:  # questionary's answer to Ctrl-C
            raise KeyboardInterrupt
        return answer

    def text(self, message, default="", validate=None, multiline=False):
        return self._answer(self.q.text(message, default=default, validate=validate or (lambda _: True),
                                        multiline=multiline))

    def select(self, message, choices, default):
        return self._answer(self.q.select(message, choices=list(choices),
                                          default=default if default in choices else None))

    def confirm(self, message, default):
        return self._answer(self.q.confirm(message, default=default))


def provider_model(answer):
    return not answer or "/" in answer or "pi and omp need provider/model (openai-codex/gpt-6.1-terra)"


def main(args, ask=None):
    """Ask, check, write. 0 written or nothing changed, 1 refused by the check and not saved, 2 no terminal or an
    unreadable file, 130 stopped."""
    import tomllib

    if ask is None and not sys.stdin.isatty():
        print("muster configure: needs a terminal to ask its questions; edit config.toml by hand instead",
              file=sys.stderr)
        return 2
    path = config.home() / "config.toml"
    text = path.read_text() if path.exists() else ""
    try:
        current = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        print(f"muster configure: {path}: {error}", file=sys.stderr)
        return 2
    try:
        ask = ask or Questions()
        values = ask_all(ask, current)
        values = {key: value for key, value in values.items() if value != current.get(key, config.DEFAULTS[key])}
        if not values:
            print("muster configure: nothing changed")
            return 0
        why = problem(values, current)
        if why and not ask.confirm(f"{why}. Save anyway?", False):
            print("muster configure: nothing written")
            return 1
        if not ask.confirm(f"Write {path}?", True):
            print("muster configure: nothing written")
            return 0
    except KeyboardInterrupt:
        print("muster configure: stopped, nothing written", file=sys.stderr)
        return 130
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(f"config.toml.bak-{time.strftime('%Y%m%d-%H%M%S')}"))  # one per run: none overwritten
    path.write_text(apply(text, values))
    print(f"muster configure: wrote {path}")
    return 0


def ask_all(ask, current):
    """The answers, in the design's order. Each question shows the file's value (else the default)."""
    def get(key):
        return current.get(key, config.DEFAULTS[key])

    values = {}
    found = gh_user()
    if found and found != (get("approver_login"), get("approver_id")) and ask.confirm(
            f"Approver: use your gh login {found[0]} (id {found[1]})?", True):
        values["approver_login"], values["approver_id"] = found
    else:
        values["approver_login"] = ask.text("approver_login: the GitHub login whose label approves work",
                                            get("approver_login"))
        values["approver_id"] = int(ask.text("approver_id: that account's numeric id", str(get("approver_id") or ""),
                                             validate=lambda s: (s.isascii() and s.isdigit()) or "a number"))
    repos = ask.text("repos: one owner/name (or owner/name=/path) per line; Esc then Enter to finish", "\n".join(get("repos")), multiline=True)
    values["repos"] = [line.strip() for line in repos.splitlines() if line.strip()]
    values["host"] = ask.select("host: where runs open", HOSTS, get("host"))
    values["agent_kind"] = ask.select("agent_kind: the agent a run uses", config.KINDS, get("agent_kind"))
    values["agent_model"] = ask.text("agent_model: blank for the agent's own default", get("agent_model"))
    tiers = list(get("model_tiers"))
    for agent in AGENTS:
        have = tiers_of(tiers, agent)
        if ask.confirm(f"Set models for {agent}?", bool(have)):
            check = provider_model if agent in ("pi", "omp") else None
            models = {tier: ask.text(f"{agent} {tier}: blank for none", have.get(tier, ""), validate=check)
                      for tier in config.TIERS}
            tiers = with_tiers(tiers, agent, models)
    values["model_tiers"] = tiers
    return values
```

3. In `engine/muster/cli.py`: add `return sub` as the last line of `setup(parser)`, at the function's own indent, after its last `add_parser(...)` call (Hermes calls `setup_fn(plugin_parser)` and ignores the result, `hermes_cli/main.py:3062`). In `standalone`, keep the docstring and replace every line after it with:

```python
    parser = argparse.ArgumentParser(prog="muster", description="Human-directed coding agents in terminal panes")
    sub = setup(parser)
    sub.add_parser("configure", help="ask for the main settings and write config.toml (standalone only)")
    args = parser.parse_args(argv)
    if args.muster_command == "configure":  # before load_file: it works with no config.toml yet
        from . import configure

        return configure.main(args)
    return main(args, None)
```

   Do not add `configure` to `SUBCOMMANDS`: `test_every_subcommand_is_wired_to_its_own_function` pins that table, and `main` loads the settings first.

4. In `docs/muster/setup.md`, section `## Standalone`, step 2: replace "2. Write `~/.muster/config.toml`. It takes the same keys as the plugin settings above:" with "2. Run `muster configure`, or write `~/.muster/config.toml` by hand. The command asks for the approver, the repositories, the host, the agent, its model and the models of Codex, pi and omp (`model_tiers`). Each question shows the current value; Enter keeps it (the repositories question takes several lines: Esc then Enter finishes it). It checks the answers as muster would, writes only what changed, keeps the file's comments and saves the old file as `config.toml.bak-<date>-<time>`. Every other key is edited by hand. Under Hermes, edit the same settings in Hermes's Plugins hub. The file takes the same keys as the plugin settings above:".

**Verify:** `bash -c 'cd engine && uv run pytest -q tests/test_configure.py tests/test_cli.py'`

## Task 3
**A release runs the configure tests**

- **Exists because:** `scripts/test-engine.sh` picks Hermes's Python, which lacks the packages, so `tests/test_configure.py` skips there and a release would never run it.
- **Model:** haiku
- **Files:** `scripts/publish.sh`.
- **Interfaces:** none.

Steps:

1. In `scripts/publish.sh`, directly after the line `KANBAN_LIVE=1 bash scripts/test-engine.sh --skip-ok`, add:

```bash
if command -v uv >/dev/null; then (cd engine && uv run --quiet pytest -q tests/test_configure.py); else echo "publish: no uv here; skipping the muster configure tests"; fi
```

2. Run `bash scripts/publish.test.sh`. If it fails because it checks the script's commands, make it pass with the smallest change and say what you changed.

**Verify:** `bash scripts/publish.test.sh`

## Not in this plan

- Questions for every other key; `hermes muster configure`; muster reading the dev-loop file (the design's cut list).
- A Hermes install with these packages: changing the Hermes install needs Jason's yes. The command is standalone only, and nothing under Hermes imports the packages.
