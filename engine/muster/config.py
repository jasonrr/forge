import os
import re
import shutil
import string
import subprocess
import sys
from pathlib import Path

DEFAULTS = {
    "label": "agent-ready",  # the approving label
    "bug_label": "bug",  # issues with it are briefed as bugs
    "approver_login": "",  # REQUIRED: GitHub login whose label event authorizes work (compared case-insensitively)
    "approver_id": 0,  # REQUIRED: that account's numeric id (login can be renamed; id cannot)
    "auto_approvers": [],  # [{login, id, label?, repos}]: bots whose own label starts work (intake.automatic)
    "repos": [],  # REQUIRED: ["owner/name", "owner/name=/abs/clone/path", ...]
    "clone_root": "~/Code",  # clone = clone_root/<name> when no =path given
    "agent_kind": "claude",  # claude, codex, pi or omp (KINDS); a run keeps the kind it was planned with
    "multiplexer": "herdr",  # terminal multiplexer for new runs: herdr, orca, herdr-core, relay, tmux or rex (muster.multiplexers)
    "assistant_enabled": False,
    "assistant_model": "",
    "assistant_access": [],
    "agent_model": "",  # passed to the agent CLI; "" → its own default (Claude Code: opus)
    "branch_prefix": "muster/",  # issue branch = f"{branch_prefix}{number}"
    "coordinator_name": "Coordinator",  # who reviews in the human's messages: "Ella is reviewing"
    "gh_config_dir": "",  # "" → your own gh login; else GH_CONFIG_DIR for gh/git in the pane, GH_TOKEN/GITHUB_TOKEN blanked
    "notes_dir": "",  # "" → data_dir()/"repos"
    "worktrees": "~/.forge/worktrees",
    "srt_bin": "srt",  # Anthropic's sandbox-runtime CLI; role runs only (muster.sandbox)
    "sandbox_reads": [],  # extra paths every role may read (a toolchain under your home); home is unreadable otherwise
    "role_prepare": [],  # ["owner/name=command"]: run once per worktree, inside the wall, before a role starts
    "role_prepare_domains": ["pypi.org", "files.pythonhosted.org", "registry.npmjs.org"],  # all role_prepare may reach
    "role_agent_domains": [],  # ["api.openai.com"]: the model API hosts a pi or omp role reaches; empty refuses those roles
    "reviewer_model": [],  # ["owner/name=model"]: the reviewer role's model for that repo; default sonnet
    "merge_rule": [],  # ["owner/name=by-itself"]: merge with no tap when the rule holds (release.merge_rule); else ask-me
    "merge_paths": [],  # ["owner/name=src/,docs/,README.md"]: the folders and files a by-itself merge must stay inside
    "deploy_branch": [],  # ["owner/name=production"]: the branch that deploys; unset: nothing after a merge changes
    "release_rule": [],  # ["owner/name=ask-me|by-itself|never"]: how merged work reaches deploy_branch; default ask-me
    "live_check": [],  # ["owner/name=command"]: exits 0 when the release is live; run outside every checkout
    "rollback_rule": [],  # ["owner/name=by-itself"]: revert a release that is not live without asking; default ask-me
    "review_rule": [],  # ["owner/name=on-tap"]: the Merge tap first approves the pull request with the login that did not write it; else never
    "model_names": [],  # ["sonnet=gpt-6.2-sol"]: what haiku, sonnet, opus mean for a role or pipeline on another kind
}
settings = dict(DEFAULTS)  # a module global; cli.main fills it; tests assign into it
ASSISTANT_ACCESS = ("runs", "project", "github", "tests", "browser", "web")
ASSISTANT_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._:-]*)+")
AUTO_LABEL = "automatic-approval"  # an auto_approvers entry's label when it names none
AUTO_KEYS = {"login", "id", "label", "repos"}
SLUG = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
KINDS = ("claude", "codex", "pi", "omp")  # one adapter module each, muster/<kind>.py (core.adapter)
MODEL_NAMES = ("haiku", "sonnet", "opus")  # the model names plans and the pipeline write: Claude Code's own (roles.mapped_model)


class ConfigError(Exception):
    pass


def home() -> Path:
    """muster's home: $MUSTER_HOME, else ~/.muster."""
    return Path(os.environ.get("MUSTER_HOME") or "~/.muster").expanduser().absolute()


def load_file():
    """The settings: <home>/config.toml; the keys are those of DEFAULTS."""
    import tomllib

    path = home() / "config.toml"
    try:
        data = tomllib.loads(path.read_text())
    except FileNotFoundError:
        raise ConfigError(f"muster: no settings file at {path}; see https://github.com/jasonrr/forge/blob/main/docs/muster/setup.md#standalone") from None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"muster: {path}: {error}") from None
    data.pop("board", None)  # an older config.toml still sets the retired setting "board": it is read past, never refused
    unknown = sorted(set(data) - set(DEFAULTS))
    if unknown:
        raise ConfigError(f"muster: {path}: unknown settings {unknown}")
    for key, default in DEFAULTS.items():
        settings[key] = data.get(key, default)


def validate_assistant(values):
    enabled = values.get("assistant_enabled", False)
    model = values.get("assistant_model", "")
    access = values.get("assistant_access", [])
    if type(enabled) is not bool:
        raise ConfigError("muster: assistant_enabled must be a boolean")
    if not isinstance(model, str) or ((enabled or model) and not ASSISTANT_MODEL.fullmatch(model)):
        raise ConfigError("muster: assistant_model needs an exact provider/model")
    if (not isinstance(access, list) or any(item not in ASSISTANT_ACCESS for item in access)
            or len(access) != len(set(access))):
        raise ConfigError("muster: assistant_access must list distinct choices from runs, project, github, tests, browser, web")


def muster_bin() -> str:
    """The command a prompt or a hook names. A text for a person says `muster`."""
    entry = Path(sys.argv[0])
    return str(entry.resolve()) if entry.name == "muster" else shutil.which("muster") or str(entry.resolve())


def require():
    for key, default in DEFAULTS.items():
        if type(settings[key]) is not type(default):
            raise ConfigError(f"muster: {key} has the wrong type")
    validate_assistant(settings)
    missing = [k for k in ("approver_login", "repos") if not settings[k]]
    if not is_id(settings["approver_id"]):
        missing.append("approver_id")
    missing += [k for k in ("label", "branch_prefix")
                if not isinstance(settings[k], str) or not settings[k].strip()]
    if missing:
        raise ConfigError(f"muster: set {', '.join(missing)} in {home() / 'config.toml'}")
    if settings["agent_kind"] not in KINDS:  # before any worktree or card exists
        raise ConfigError(f"muster: agent_kind {settings['agent_kind']!r} is not one of {', '.join(KINDS)}")
    from . import multiplexers

    multiplexers.get(settings["multiplexer"])  # raises ConfigError: fail before any worktree or card exists
    try:
        valid = subprocess.run(["git", "check-ref-format", "--branch", f"{settings['branch_prefix']}1"],
                               capture_output=True).returncode == 0
    except OSError:
        raise ConfigError("muster: cannot run git to check branch_prefix") from None
    if not valid:
        raise ConfigError(f"muster: branch_prefix {settings['branch_prefix']!r} does not make a valid branch name")
    names = {}
    for slug, (clone, _, base) in repos().items():  # repos() raises on a malformed slug
        if base and subprocess.run(["git", "check-ref-format", "--branch", base], capture_output=True).returncode:
            raise ConfigError(f"muster: repos entry {slug}: @{base} is not a valid base branch name")
        # every multiplexer lays worktrees out by the clone's directory name (multiplexers.*.worktree_path); lower: APFS ignores case.
        other = names.setdefault(clone.name.lower(), slug)
        if other != slug:
            raise ConfigError(f"repos {other} and {slug} share the clone directory name {clone.name}; "
                              f"give one a path with repos: owner/name=/other/dir")
    # This is the only check of the entries' shape.
    auto = settings["auto_approvers"]
    if not isinstance(auto, list):
        raise ConfigError("muster: auto_approvers must be a list of {login, id, label, repos}")
    known = {slug.lower() for slug in repos()}
    for i, entry in enumerate(auto):
        what = (
            "is not a mapping" if not isinstance(entry, dict)
            else f"has unknown keys {sorted(map(str, set(entry) - AUTO_KEYS))}" if set(entry) - AUTO_KEYS
            else "needs a login" if not isinstance(entry.get("login"), str) or not entry["login"].strip()
            else "needs an integer id" if not is_id(entry.get("id"))
            else "needs a non-empty list of repos" if not isinstance(entry.get("repos"), list) or not entry["repos"]
            else "names a repo not in repos" if not {str(r).lower() for r in entry["repos"]} <= known
            else "has an empty label" if "label" in entry and (not isinstance(entry["label"], str)
                                                               or not entry["label"].strip())
            else "reuses label: it needs a label of its own" if str(entry.get("label", AUTO_LABEL)).lower()
            == settings["label"].lower()
            else None)
        if what:
            raise ConfigError(f"muster: auto_approvers[{i}] {what}")
    if not isinstance(settings["srt_bin"], str) or not settings["srt_bin"].strip():
        raise ConfigError("muster: srt_bin must be a command name or path")
    for key in ("sandbox_reads", "role_prepare", "role_prepare_domains", "role_agent_domains", "reviewer_model",
                "model_names"):
        if not isinstance(settings[key], list) or not all(isinstance(v, str) and v.strip() for v in settings[key]):
            raise ConfigError(f"muster: {key} must be a list of non-empty strings")
    if not all(Path(p).expanduser().is_absolute() for p in settings["sandbox_reads"]):
        raise ConfigError("muster: sandbox_reads entries must be absolute or start with ~")
    for item in settings["role_prepare"]:
        slug, eq, command = item.partition("=")
        if not eq or not SLUG.match(slug) or not command.strip():
            raise ConfigError(f"muster: role_prepare entry {item!r} is not owner/name=command")
    for item in settings["reviewer_model"]:
        slug, eq, model = item.partition("=")
        # "/": a pi or omp role's provider/model; adhoc.launch_run refuses it for claude and codex
        if not eq or not SLUG.match(slug) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", model.strip()):
            raise ConfigError(f"muster: reviewer_model entry {item!r} is not owner/name=model")
    name_owners = tuple(k for k in KINDS if k != "claude")
    seen = []
    for item in settings["model_names"]:
        name, eq, model = item.partition("=")
        owner, colon, word = name.rpartition(":")
        owner, word = owner.strip(), word.strip()
        if (not eq or word not in MODEL_NAMES or (colon and owner not in name_owners)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", model.strip())):
            raise ConfigError(f"muster: model_names entry {item!r} is not [agent:]name=model "
                              f"(agent: {', '.join(name_owners)}; name: {', '.join(MODEL_NAMES)})")
        seen.append((owner, word))
    if len(set(seen)) < len(seen):
        raise ConfigError("muster: model_names has the same name twice for one agent")
    for key in ("role_prepare_domains", "role_agent_domains"):
        for domain in settings[key]:
            if not re.fullmatch(r"[A-Za-z0-9*][A-Za-z0-9.*-]*", domain):
                raise ConfigError(f"muster: {key} entry {domain!r} is not a bare domain")
    for domain in settings["role_agent_domains"]:  # cut test: "*" would leave a pi or omp role with no network wall
        if "*" in domain:
            raise ConfigError(f"muster: role_agent_domains entry {domain!r} has a wildcard: name each API host")
    require_rules()


def is_id(value):
    """A GitHub account id: an int. A quoted YAML id or a float is a typo, not an id."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


REPO_RULES = {"merge_rule": ("ask-me", "by-itself"), "release_rule": ("ask-me", "by-itself", "never"),
              "rollback_rule": ("ask-me", "by-itself"), "review_rule": ("never", "on-tap")}
REPO_KEYS = ("merge_rule", "merge_paths", "deploy_branch", "release_rule", "live_check", "rollback_rule",
             "review_rule")


def repo_value(key, repo):
    """The repo's value in a ["owner/name=value"] setting, or None. Only the first "=" splits: a command may hold one."""
    for item in settings[key]:
        slug, _, value = str(item).partition("=")
        if slug.lower() == repo.lower():
            return value.strip()
    return None


def merge_paths(repo):
    """The folders (ending "/") and files a by-itself merge must stay inside. [] when the repo lists none."""
    return [p.strip() for p in (repo_value("merge_paths", repo) or "").split(",") if p.strip()]


def review_on_tap(repo):
    """True when the repo's review_rule lets a human's Merge tap approve the pull request first."""
    return repo_value("review_rule", repo) == "on-tap"


def require_rules():
    """The merge, release and live settings (design point 11). This is the only check of their
    shape. Every refusal names the setting."""
    known = {slug.lower() for slug in repos()}
    for key in REPO_KEYS:
        value, seen = settings[key], set()
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise ConfigError(f"muster: {key} must be a list of owner/name=value strings")
        for item in value:
            slug, eq, said = item.partition("=")
            if not eq or not SLUG.match(slug) or not said.strip():
                raise ConfigError(f"muster: {key} entry {item!r} is not owner/name=value")
            if slug.lower() not in known:
                raise ConfigError(f"muster: {key} entry {item!r} names a repo not in repos")
            if slug.lower() in seen:
                raise ConfigError(f"muster: {key} names {slug} twice")
            seen.add(slug.lower())
            if key in REPO_RULES and said.strip() not in REPO_RULES[key]:
                raise ConfigError(f"muster: {key} entry {item!r}: the value is one of {', '.join(REPO_RULES[key])}")
    for slug in repos():
        for path in merge_paths(slug):
            if path.startswith("/") or "\\" in path or "*" in path or ".." in path.split("/"):
                raise ConfigError(f"muster: merge_paths entry {path!r} of {slug} is not a folder (src/) or a file "
                                  f"(README.md) inside the repo")
        if repo_value("merge_rule", slug) == "by-itself" and not merge_paths(slug):
            raise ConfigError(f"muster: merge_rule {slug}=by-itself needs a merge_paths entry for {slug}")
        if repo_value("review_rule", slug) == "on-tap" and not settings["gh_config_dir"]:
            raise ConfigError(f"muster: review_rule {slug}=on-tap needs gh_config_dir: with one login nothing can approve")
        branch = repo_value("deploy_branch", slug)
        if branch and subprocess.run(["git", "check-ref-format", "--branch", branch], capture_output=True).returncode:
            raise ConfigError(f"muster: deploy_branch entry {slug}={branch} is not a valid branch name")
        for key in ("release_rule", "live_check"):
            if repo_value(key, slug) and not branch:
                raise ConfigError(f"muster: {key} is set for {slug}, which has no deploy_branch")
        if repo_value("rollback_rule", slug) == "by-itself" and not repo_value("live_check", slug):
            raise ConfigError(f"muster: rollback_rule {slug}=by-itself needs a live_check for {slug}")


def data_dir() -> Path:
    p = home() / "data"
    p.mkdir(parents=True, exist_ok=True)
    return p


def repos(values=None) -> dict[str, tuple[Path, str, str | None]]:
    """slug -> (clone, name, base branch or None when origin's default decides)."""
    values = settings if values is None else {**DEFAULTS, **values}
    out = {}
    for item in values["repos"]:
        entry, at, base = str(item).rpartition("@")
        if not at or entry.endswith("/"):  # no suffix; "/@" starts a path segment (node_modules/@scope)
            entry, base = str(item), None
        elif not base:
            raise ConfigError(f"muster: repos entry {item!r} has an empty @base")
        slug, _, path = entry.partition("=")
        if not SLUG.match(slug):
            raise ConfigError(f"muster: repos entry {item!r} is not owner/name[=path][@base]")
        name = slug.split("/", 1)[1]
        out[slug] = (Path(path).expanduser() if path else Path(values["clone_root"]).expanduser() / name, name, base)
    return out


def model_for(kind, given=None):
    """The model a run of kind gets: the one given (--model); else agent_model, which names a model of the agent_kind
    setting's kind, when kind is that kind; else "" (the harness's own default)."""
    if given:
        return given
    return settings["agent_model"] if kind == settings["agent_kind"] else ""


def notes_dir() -> Path:
    return Path(settings["notes_dir"]).expanduser() if settings["notes_dir"] else data_dir() / "repos"


PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


def standard(name) -> str:
    """prompts/standards/<name>.md: the one copy of a loop rule that forge's skills and the role prompts both read."""
    return (PROMPTS / "standards" / f"{name}.md").read_text().strip("\n")


PARTIALS = {"plain_words": "plain-words", "blocked_note": "blocked-note"}  # text several prompts share


def prompt(name, **values) -> str:
    """prompts/<name>.md, outer blank lines trimmed, with its $placeholders filled once with data (never re-read
    as template). A placeholder $standard_<x> is filled with standards/<x, _ as ->.md, as data like any other.
    A missing file or placeholder raises, so nothing is sent with part of its instructions."""
    template = string.Template((PROMPTS / f"{name}.md").read_text().strip("\n"))
    for key in template.get_identifiers():
        if key.startswith("standard_"):
            values.setdefault(key, standard(key[len("standard_"):].replace("_", "-")))
        elif key in PARTIALS:
            values.setdefault(key, (PROMPTS / f"{PARTIALS[key]}.md").read_text().strip("\n"))
    return template.substitute(values)
