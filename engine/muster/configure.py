"""muster configure: write standalone muster's settings by asking (docs/decisions/2026-12-02-muster-configure.md).

Standalone only. Under Hermes the Plugins hub edits the same keys from plugin.yaml's config_schema. questionary and
tomlkit are imported inside the functions that use them, so nothing else in muster loads them.
"""

import shutil
import subprocess
import sys
import time

from . import config

NEEDS = ("muster configure needs questionary and tomlkit: reinstall muster "
         "(uv tool install --editable <checkout>/engine --reinstall)")
MULTIPLEXERS = ("herdr", "orca", "herdr-core")


def names_of(entries, agent):
    """{name: model} of the model_names entries that name agent (`codex:sonnet=gpt-6.1-terra`)."""
    found = {}
    for item in entries:
        name, _, model = item.partition("=")
        owner, colon, word = name.rpartition(":")
        if colon and owner.strip() == agent:
            found[word.strip()] = model.strip()
    return found


def with_names(entries, agent, models):
    """entries without agent's own, then agent's from models ({name: model}; a blank model is left out), in MODEL_NAMES
    order. Entries with no agent and other agents' entries stay where they were."""
    kept = [item for item in entries if item.partition("=")[0].rpartition(":")[0].strip() != agent]
    return kept + [f"{agent}:{name}={models[name]}" for name in config.MODEL_NAMES if models.get(name)]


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
    saved, was = dict(config.settings), config.standalone
    unknown = sorted(set(current) - set(config.DEFAULTS))
    if unknown:
        return f"muster: unknown settings {unknown}"
    try:
        config.standalone = True  # as load_file: require() must not look for Hermes
        config.settings.clear()
        config.settings.update({**config.DEFAULTS, **current, **values, "notify_topics": False})  # as load_file: no chat standalone
        config.require()
        return None
    except config.ConfigError as error:
        return str(error)
    finally:
        config.standalone = was
        config.settings.clear()
        config.settings.update(saved)


def gh_user():
    """(login, id) of the gh login, or None when gh is missing, logged out or slow."""
    try:
        done = subprocess.run(["gh", "api", "user", "--jq", '.login + " " + (.id | tostring)'],
                              check=False, capture_output=True, text=True, timeout=20)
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
    try:
        text = path.read_text() if path.exists() else ""
        current = tomllib.loads(text)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        print(f"muster configure: {path}: {error}", file=sys.stderr)
        return 2
    try:
        ask = ask or Questions()
    except ImportError:
        print(NEEDS, file=sys.stderr)
        return 2
    try:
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
    try:
        new = apply(text, values)
    except ImportError:
        print(NEEDS, file=sys.stderr)
        return 2
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(f"config.toml.bak-{time.strftime('%Y%m%d-%H%M%S')}"))  # one per run: none overwritten
    path.write_text(new)
    print(f"muster configure: wrote {path}")
    return 0


def ask_all(ask, current):
    """The answers, in the design's order. Each question shows the file's value (else the default)."""
    from . import core

    def get(key):
        return current.get(key, config.DEFAULTS[key])

    values = {}
    found = gh_user()
    if found and found != (get("approver_login"), get("approver_id")) and ask.confirm(
            f"Approver: use your gh login {found[0]} (id {found[1]})?", not get("approver_login")):
        values["approver_login"], values["approver_id"] = found
    else:
        values["approver_login"] = ask.text("approver_login: the GitHub login whose label approves work",
                                            get("approver_login")).strip()
        values["approver_id"] = int(ask.text("approver_id: that account's numeric id", str(get("approver_id") or ""),
                                             validate=lambda s: (s.isascii() and s.isdigit()) or "a number"))
    repos = ask.text("repos: one owner/name (or owner/name=/path) per line; Esc then Enter to finish", "\n".join(get("repos")), multiline=True)
    values["repos"] = [line.strip() for line in repos.splitlines() if line.strip()]
    values["multiplexer"] = ask.select("multiplexer: where runs open", MULTIPLEXERS, get("multiplexer"))
    values["agent_kind"] = ask.select("agent_kind: the agent a run uses", config.KINDS, get("agent_kind"))
    values["agent_model"] = ask.text("agent_model: blank for the agent's own default", get("agent_model"))
    saved = list(get("model_names"))
    for agent in (k for k in config.KINDS if not core.adapter(k).OWN_MODEL_NAMES):
        have = names_of(saved, agent)
        if ask.confirm(f"Set models for {agent}?", bool(have)):
            check = provider_model if core.adapter(agent).PROVIDER_MODELS else None
            models = {name: ask.text(f"{agent} {name}: blank for none", have.get(name, ""), validate=check)
                      for name in config.MODEL_NAMES}
            if {t: m for t, m in models.items() if m} != have:
                saved = with_names(saved, agent, models)
    values["model_names"] = saved
    return values
