"""roles: what each kind of agent may touch. A contract is data; sandbox.py and claude.py turn it into the walls.

Places a contract may name: {worktree} the run's checkout, {orchestrator} the run's orchestrator folder, in the run's own directory, {git} the clone's git directory (read-only: muster makes
the commits), {scratch} and {cache} under the run's own directory. Home and muster's own folders are unreadable to
every role (hidden); `reads` re-opens exactly what is listed, plus the sandbox_reads setting. `locked` is denied for
writing even inside `writes`. `network` is a list of domains; empty is none. `loopback` allows this machine's own
ports.
"""

from pathlib import Path

from . import config, core, runs

ROLES = {
    "coder": {
        "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
        "reads": ["{worktree}", "{git}", "{cache}"],
        "writes": ["{worktree}", "{cache}"],
        # The worktree's .git file says where its git directory is. A coder that could replace it would aim
        # muster's own git at a directory with its own hooks and config (measured 2026-11-28).
        "locked": ["{worktree}/.git"],
        "network": [],
        "loopback": False,
        "outputs": [],
        "blocked": "{worktree}/BLOCKED.md",
        "done": "verify",  # the run's --verify command passes inside this same wall
        "prompt": "role-coder",
    },
    "debugger": {
        # Write, for its report: path rules let it reach only {scratch} and {cache} (claude.role_settings).
        "tools": ["Bash", "Read", "Write", "Glob", "Grep"],
        "reads": ["{worktree}", "{git}", "{cache}", "{scratch}"],
        "writes": ["{scratch}", "{cache}"],
        "locked": ["{worktree}"],  # denied even to a process whose working directory it is
        "network": [],
        "loopback": False,
        "outputs": ["{scratch}/root-cause.md", "{scratch}/repro.sh"],
        "blocked": "{scratch}/BLOCKED.md",
        "done": "report",  # every output exists and is not empty
        "prompt": "role-debugger",
    },
    "reviewer": {
        # The debugger's wall, plus loopback (docs/decisions/2026-11-28-role-pipeline.md): it reads the tree and
        # git, writes only its findings under {scratch}. Its output file is named in its brief (pipeline.py).
        "tools": ["Bash", "Read", "Write", "Glob", "Grep"],
        "reads": ["{worktree}", "{git}", "{cache}", "{scratch}"],
        "writes": ["{scratch}", "{cache}"],
        "locked": ["{worktree}"],
        "network": [],
        "loopback": True,  # every loopback port, also a server outside the wall (measured 2026-11-28)
        "outputs": [],
        "blocked": "{scratch}/BLOCKED.md",
        "done": "findings",  # checked by pipeline.py, never by adhoc.finish
        "prompt": "role-reviewer",
    },
    "planner": {
        # Reads the tree, writes the plan and nothing else (docs/decisions/2026-11-28-role-pipeline.md, point 7).
        "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
        "reads": ["{worktree}", "{git}", "{cache}", "{scratch}"],
        "writes": ["{worktree}/docs/plans", "{scratch}", "{cache}"],
        "locked": ["{worktree}/.git"],
        "network": [],
        "loopback": False,
        "outputs": [],
        "blocked": "{scratch}/BLOCKED.md",
        "done": "plan",  # checked by pipeline.py (the plan parses), never by adhoc.finish
        "prompt": "role-planner",
    },
    "orchestrator": {
        # Answers the run's questions within the mode the human chose (docs/decisions/2026-12-01-orchestrator.md).
        # Shut in like a reviewer, minus loopback; writes its own folder and {cache}, which is every kind's TMPDIR
        # ({cache}/tmp: role_prepare's env.sh, role_env) and where a pi or omp role reports its turns ({cache}/events).
        # No other contract names {orchestrator}, and roles.hidden() hides muster's data folder, which holds it, from
        # every role: no coder or reviewer can write the answer that skips its own failing task.
        "tools": ["Bash", "Read", "Write", "Glob", "Grep"],
        "reads": ["{worktree}", "{git}", "{cache}", "{scratch}", "{orchestrator}"],
        "writes": ["{orchestrator}", "{cache}"],
        "locked": ["{worktree}"],
        "network": [],
        "loopback": False,
        "outputs": [],
        "blocked": "{orchestrator}/BLOCKED.md",  # unused: it hands a question up with "ask" instead
        "done": "answer",  # checked by pipeline.py (the answer file), never by adhoc.finish
        "prompt": "role-orchestrator",
    },
}
ROLE_KINDS = ("claude", "codex", "pi", "omp")  # the agent kinds that have roles; pi and omp only where multiplexer_refusal allows


def get(name):
    if name not in ROLES:
        raise core.LaunchError(f"role {name!r} is not one of {sorted(ROLES)}")
    return ROLES[name]


def multiplexer_refusal(kind):
    """Why a role of kind cannot start on the configured multiplexer, or None. A pi or omp role runs inside srt, which only
    herdr-core types as given: the herdr TUI starts the kind's own executable (https://github.com/jasonrr/forge/issues/105), and Orca's view of an
    agent under srt is not measured (https://github.com/jasonrr/forge/issues/104). adhoc.launch_run refuses with this; intake.unwalled_reason reads it."""
    multiplexer = config.settings["multiplexer"]
    if multiplexer == "relay":
        return ("a Sandboxed run needs a terminal for its sandbox, and the relay multiplexer has none: "
                "set multiplexer to herdr, orca or herdr-core")
    allowed = core.adapter(kind).ROLE_MULTIPLEXERS
    if allowed is None or multiplexer in allowed:
        return None
    if multiplexer == "herdr":
        return (f"a {kind} role runs inside srt, and the herdr multiplexer starts {kind} itself (herdr agent start --kind), so "
                f"it cannot wrap it: use multiplexer herdr-core for --role, --plan, --design and --bug on {kind}, or --agent "
                f"claude (https://github.com/jasonrr/forge/issues/105)")
    return (f"a {kind} role runs inside srt, and Orca's view of an agent under srt is not measured yet: use multiplexer "
            f"herdr-core for --role, --plan, --design and --bug on {kind}, or --agent claude "
            f"(https://github.com/jasonrr/forge/issues/104)")


def common_git_dir(git_dir):
    """The clone's git directory, given a checkout's own (a linked worktree's is <common>/worktrees/<name>)."""
    git_dir = Path(git_dir)
    return git_dir.parent.parent if git_dir.parent.name == "worktrees" and git_dir.name != ".git" else git_dir


def hidden():
    """What no role may read: the operator's home, muster's data (other runs, the outbox), its settings and the
    bot's gh login, wherever they live. A run's own cache and scratch are re-opened by its reads."""
    paths = [Path.home(), config.data_dir(), config.home()]
    if config.settings["gh_config_dir"]:
        paths.append(core.gh_config_dir())
    return list(dict.fromkeys(str(p) for p in paths))


def resolve(run):
    """The run's contract with every place filled in, plus `hidden` and, for a Codex run, its `codex_home`: new lists,
    absolute paths as strings."""
    role, directory = get(run["role"]), runs.run_dir(run["card"])
    places = {"worktree": run["worktree"], "git": run["git_dir"],
              "scratch": str(directory / "scratch"), "cache": str(directory / "cache"),
              "orchestrator": str(directory / "orchestrator")}

    def fill(items):
        return [item.format(**places) for item in items]

    extra = [str(Path(p).expanduser()) for p in config.settings["sandbox_reads"]]
    return {**role, "tools": list(role["tools"]), "reads": fill(role["reads"]) + extra, "writes": fill(role["writes"]),
            "locked": fill(role["locked"]), "network": list(role["network"]), "outputs": fill(role["outputs"]),
            "blocked": role["blocked"].format(**places), "hidden": hidden(),
            **({"codex_home": run["codex_home"]} if run.get("codex_home") else {})}  # fixed at launch (codex.write)


def reviewer_model(repo):
    """The repo's reviewer_model entry, else sonnet."""
    for item in config.settings["reviewer_model"]:
        slug, _, model = item.partition("=")
        if slug.lower() == repo.lower():
            return model.strip()
    return "sonnet"


def mapped_model(kind, model):
    """The model a role or pipeline session of kind gets for model: haiku, sonnet and opus are Claude Code's own
    names, so for another kind its own `<kind>:<name>` entry in model_names, else the entry with no kind; any other
    name (or "", the harness's default) as given."""
    if core.adapter(kind).OWN_MODEL_NAMES or model not in config.MODEL_NAMES:
        return model
    found = {}
    for item in config.settings["model_names"]:
        name, _, value = item.partition("=")
        owner, _, word = name.rpartition(":")
        if word.strip() == model and owner.strip() in ("", kind):
            found[owner.strip()] = value.strip()
    if kind in found:
        return found[kind]
    if "" in found:
        return found[""]
    raise core.LaunchError(f"model_names has no {model} entry for {kind}: a {kind} role or pipeline needs one "
                           f"(model_names: [\"{kind}:{model}=<a {kind} model>\"])")


def prepare_command(repo):
    """The repo's role_prepare command, or None."""
    for item in config.settings["role_prepare"]:
        slug, _, command = item.partition("=")
        if slug.lower() == repo.lower():
            return command.strip()
    return None
