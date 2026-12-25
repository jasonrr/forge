"""muster configure: write muster's settings by asking (docs/decisions/2026-12-02-muster-configure.md).

questionary and tomlkit are imported inside the functions that use them, so nothing else in muster loads them.
"""

import fcntl
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

from . import config, release_code

NEEDS = ("muster configure needs questionary and tomlkit: reinstall muster "
         "(uv tool install --editable <checkout>/engine --reinstall)")
MULTIPLEXERS = ("herdr", "orca", "herdr-core", "relay", "tmux", "rex")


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
    kept = [item for item in entries if not (item.partition("=")[0].rpartition(":")[0].strip() == agent
            and item.partition("=")[0].rpartition(":")[2].strip() in config.MODEL_NAMES)]
    return kept + [f"{agent}:{name}={models[name]}" for name in config.MODEL_NAMES if models.get(name)]


def apply(text, values):
    """text (a config.toml, "" for none) with each key of values set, its comments and line order kept."""
    import tomlkit

    doc = tomlkit.parse(text)
    for key, value in values.items():
        if key in doc and isinstance(doc[key], tomlkit.items.Array) and isinstance(value, list):
            array = doc[key]
            for i, item in enumerate(value[:len(array)]):
                if array[i] != item:
                    array[i] = item
            groups = [group for group in array._value if group.value is not None and not isinstance(group.value, tomlkit.items.Null)]
            comments = [group.comment.trivia.comment[1:].lstrip() for group in groups[len(value):] if group.comment]
            while len(array) > len(value):
                array.pop()
            for comment in comments:
                array.add_line(comment=comment)
            for item in value[len(array):]:
                array.append(item)
        else:
            doc[key] = value
    return tomlkit.dumps(doc)


def version(text, exists):
    return hashlib.sha256(("1" if exists else "0").encode() + text.encode()).hexdigest()


def save(path, text, exists, new):
    """Publish only if the file still matches the read; configure and settings share this lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / ".config.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now_exists = path.exists()
        now = path.read_text() if now_exists else ""
        if version(now, now_exists) != version(text, exists):
            raise ValueError("settings changed since they were read")
        if now_exists:
            fd, backup = tempfile.mkstemp(prefix="config.toml.bak-", dir=path.parent)
            os.close(fd)
            shutil.copy2(path, backup)
        target = path.resolve()
        fd, temporary = tempfile.mkstemp(prefix=".config-", dir=target.parent)
        try:
            with os.fdopen(fd, "w") as out:
                out.write(new)
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


def problem(values, current):
    """config.require()'s refusal of the settings current (the file's) plus values would make, or None.
    config.settings is restored afterwards."""
    saved = dict(config.settings)
    unknown = sorted(set(current) - set(config.DEFAULTS) - {"board"})
    if unknown:
        return f"muster: unknown settings {unknown}"
    try:
        config.settings.clear()
        config.settings.update({**config.DEFAULTS, **current, **values})
        config.require()
        return None
    except config.ConfigError as error:
        return str(error)
    finally:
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

    def password(self, message):
        return self._answer(self.q.password(message))

    def confirm(self, message, default):
        return self._answer(self.q.confirm(message, default=default))


def provider_model(answer):
    return not answer or "/" in answer or "pi and omp need provider/model (openai-codex/gpt-6.1-terra)"


def verify_assistant(model):
    """Ask the private provider for a tool-free reply. Provider output never reaches Settings."""
    overlay = config.home() / "assistant"
    binary, agent = overlay / "bin/pi", overlay / "agent"
    recovery = "Run Forge setup on this machine to install the assistant and verify its provider login."
    try:
        if (sys.platform != "darwin" or not os.access(binary, os.X_OK) or agent.is_symlink()
                or not agent.is_dir() or agent.stat().st_uid != os.getuid() or agent.stat().st_mode & 0o077):
            raise ValueError(recovery)
        with tempfile.TemporaryDirectory(prefix="forge-assistant-") as cwd:
            argv = [str(binary), "--offline", "--no-approve", "--no-tools", "--no-extensions", "--no-mcp",
                    "--no-skills", "--no-prompt-templates", "--no-themes", "--no-context-files", "--no-session"]
            env = {"PATH": os.defpath, "HOME": str(agent), "PI_CODING_AGENT_DIR": str(agent)}
            models = subprocess.run(argv + ["--list-models", model], cwd=cwd, env=env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True, errors="replace", timeout=8)
            # Pi-Bolt's --model fallback can successfully answer with a different model.
            exact = model.split("/", 1)
            if models.returncode or not any(line.split()[:2] == exact for line in models.stdout.splitlines()[1:]):
                raise ValueError("The assistant model is unavailable for this provider. " + recovery)
            done = subprocess.run(argv + ["--model", model, "--print", "Reply with exactly FORGE_OK and no other text."],
                                  cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, errors="replace", timeout=40)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError(recovery) from None
    if done.returncode or done.stdout.strip() != "FORGE_OK":
        raise ValueError("The assistant provider could not verify this model. " + recovery)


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
        exists = path.exists()
        text = path.read_text() if exists else ""
        current = tomllib.loads(text)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        print(f"muster configure: {path}: {error}", file=sys.stderr)
        return 2
    for key, value in current.items():
        if key in config.DEFAULTS and (type(value) is not type(config.DEFAULTS[key])
                or (key in ("repos", "model_names") and not all(isinstance(v, str) for v in value))):
            print(f"muster configure: {key} has the wrong type", file=sys.stderr)
            return 2
    try:
        ask = ask or Questions()
    except ImportError:
        print(NEEDS, file=sys.stderr)
        return 2
    try:
        values = ask_all(ask, current)
        code = values.pop("release_code", "")
        values = {key: value for key, value in values.items() if value != current.get(key, config.DEFAULTS[key])}
        if not values and not code:
            print("muster configure: nothing changed")
            return 0
        why = problem(values, current) if values else None
        if why and not ask.confirm(f"{why}. Save anyway?", False):
            print("muster configure: nothing written")
            return 1
        if not ask.confirm((f"Write {path}?" if values else "Set the release code?") + ("\nrelease code: (changed)" if code and values else ""), True):
            print("muster configure: nothing written")
            return 0
    except KeyboardInterrupt:
        print("muster configure: stopped, nothing written", file=sys.stderr)
        return 130
    if values:
        try:
            new = apply(text, values)
        except ImportError:
            print(NEEDS, file=sys.stderr)
            return 2
        try:
            save(path, text, exists, new)
        except (OSError, ValueError) as error:
            print(f"muster configure: {error}", file=sys.stderr)
            return 2
        print(f"muster configure: wrote {path}")
    if code:
        release_code.set_code(code)
        print("muster configure: release code set")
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
    values["agent_model"] = ask.text("agent_model: blank for the agent's own default", get("agent_model") if values["agent_kind"] == get("agent_kind") else "")
    saved = list(get("model_names"))
    for agent in (k for k in config.KINDS if not core.adapter(k).OWN_MODEL_NAMES):
        have = names_of(saved, agent)
        if ask.confirm(f"Set models for {agent}?", bool(have)):
            check = provider_model if core.adapter(agent).PROVIDER_MODELS else None
            models = {name: ask.text(f"{agent} {name}: blank for none", have.get(name, ""), validate=check)
                      for name in config.MODEL_NAMES}
            if {t: m for t, m in models.items() if m} != {t: m for t, m in have.items() if t in config.MODEL_NAMES}:
                saved = with_names(saved, agent, models)
    values["model_names"] = saved
    while True:
        code = ask.password("release code for web Home's Release (6 characters or more): blank keeps the one there is")
        if not code or len(code) >= 6:
            break
        print("muster configure: the release code needs 6 characters or more")
    if code:
        values["release_code"] = code
    return values
