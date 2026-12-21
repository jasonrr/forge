# Stage 4b: herdr TUI starts an agent directly (no typed start line)

Goal: on the herdr TUI multiplexer (adapter `NAME = "herdr"`, `engine/muster/multiplexers/herdr.py`), the engine makes each agent's pane with the agent already running in it. The engine sends one `layout.apply` request on herdr's socket. The program is the shared wrapper argv `start_line`, which stage 4 (PR #828, commit 80743b62) gave the Herdr app. Nothing is typed: no `herdr tab create` shell, no `herdr agent start`, no `herdr pane run` start line, for plain runs and for every role.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `feat/direct-start-herdr`

Whole-feature verify: `bash hooks/multiplexers.test.sh && bash scripts/test-engine.sh`

## What every task must know

- Repository: `/Users/jasonrosoff/Code/forge`. The engine is Python in `engine/`, with its rules in `engine/AGENTS.md` and root rules in `AGENTS.md`. Run engine tests from the repo root: `bash scripts/test-engine.sh tests/<file>.py ...`. When you name files, it runs in one process. The lint is `cd engine && .venv/bin/ruff check muster tests`, which selects E4, E7, E9, F and I. Imports go at the top of a file in isort order, and none may be unused.
- Words: use the words in `GLOSSARY.md`. Say "run", never "card", in new prose. Say "multiplexer", never "host". Say "Sandboxed" or "role", never "walled". `bash hooks/glossary.test.sh` fails on a retired word.
- herdr TUI today (`engine/muster/multiplexers/herdr.py`, checked at 80743b62):
  - `open_tab` (lines 75-81) runs `herdr tab create --workspace … --cwd … --label … --env K=V … --no-focus` and returns the new tab's shell pane.
  - `start_agent` (213-236) runs `herdr agent start <name> --kind <kind> --pane <pane> --timeout 120000 -- <argv[1:]>`. herdr types the kind's own name. For a role (`clean=True`), the engine first types `exec <clean_env(env)> /bin/zsh -f` with `herdr pane run`.
  - For a pi or omp role (an `srt --settings X -- …` argv), `start_wrapped` (151-181) proves the tab's empty shell (`empty_shell`, 140-148) and saves it (`save_shell`). It then types `exec <clean_env(env)> <srt line>` with `herdr pane run`, waits for `wrapped_pid` (117-137), and names the agent with `herdr agent rename <pane> <name>`.
  - No code calls `herdr pane report-agent`; the name comes from `herdr agent rename`.
- Callers in `engine/muster/launcher.py`:
  - `take_pane` (504-551) calls `open_tab` and saves `rec["pane"]`.
  - `take_agent` (675-752) calls `start_agent(rec["name"], kind, rec["pane"], argv, env, clean=rec.get("tools") is not None, **options)`. Lines 707-708 add `workspace`/`path` for herdr-core. Lines 709-713 add `checkout`, `shell` and `save_shell` for a herdr pi/omp role.
  - `is_ours` (656-661) needs the agent's `name` to equal `rec["name"]`.
- Facts checked live on 2026-12-20 (herdr 0.9.5, protocol 22, isolated named session, with the human's yes):
  - The socket method `layout.apply` takes one JSON line: `{"id":"x","method":"layout.apply","params":{"workspace_id":"w1","tab_label":"probe","focus":false,"root":{"type":"pane","command":[argv…],"cwd":"/abs","env":{…},"label":"probe-a"}}}`.
  - It answers one line: `{"id":"x","result":{"type":"layout_apply","layout":{…,"root":{"type":"pane","pane_id":"w1:p2","label":"probe-a",…}}}}`. It made a new tab with one pane running the command.
  - The argv arrives byte-exact. The program is a direct child of `herdr server`, with the server's environment plus the given pairs plus the `HERDR_*` per-pane names.
  - When the command exits, its pane and tab are gone. A `claude` started this way was found by herdr with no help (`herdr agent list`, about 9 s), and `herdr pane list` showed the pane's `label`.
  - No herdr CLI command sends `layout.apply` (`herdr api --help` lists only `snapshot` and `schema`), so the engine sends it itself.
  - The schema (`herdr api schema --json`) says `LayoutApplyParams` takes `root` (required), `workspace_id`, `tab_id`, `tab_label` and `focus`. A pane node takes `command`, `cwd`, `env`, `label` and `pane_id`. An error answer is `{"id","error":{"code","message"}}`.
- How the engine finds the socket: it runs `herdr status server --json` through `core.run` (`herdr status server --help` lists `--json`) and reads the key `socket`. Run once on 2026-12-20 (herdr 0.9.5, read-only, with the default session's server not running), it printed one JSON object: `{"status":"not_running","running":false,"version":null,"protocol":null,"capabilities":null,"compatible":null,"endpoint_compatible":null,"socket":"<home>/.config/herdr/herdr.sock","session":null,"restart_needed":false,"server_binary_stale":false}`. So `socket` is set even with no server; nothing answers on it then, and `api` fails at its connect. The text form (`herdr status server`) prints `status: …` and `socket: …` lines, and `tests/test_herdr_live.py` asserts `/sessions/<name>/herdr.sock` in it for a named session.
  - Because the call goes through `core.run`, it reaches the same session as every other herdr command the engine runs.
  - A live test that prefixes `--session <name>` in `core.run` reaches its own session here too.
  - `herdr session list --json` was not picked: its shape is not documented in the help.
- Decision, the same as stage 4: herdr keeps today's behaviour that a login shell stays after the agent exits. It uses the Herdr app's wrapper `/bin/zsh -lic '"$@"; exec "$0" -li' /bin/zsh …`.
  - There is one `start_line` for both adapters. It moves from `herdr_core.py` to `engine/muster/multiplexers/__init__.py`, beside `clean_env`. `herdr.py` cannot import `herdr_core.py`, which imports `herdr` and reads `herdr.worktree_path` while it loads.
  - The env pairs are in that argv while the agent runs, so they are visible in `ps`. A pair must never hold a secret.
- Ownership rule, written once in `herdr.py` (`ours`, `labelled`, `wrapper_runs`) and used by `keep`, `ready`, `start_wrapped`, `start_agent` and the launcher's `started`:
  - (1) A pane is this launch's only when its label is the run's name (`make` labels it so), and (2) its cwd (the field `cwd` of `herdr pane list` and `herdr pane get`) is the launch's path. A pane with that label in another path is another launch's (an older run of the same name): it is left alone and a new pane is made.
  - (3) An agent in this launch's pane is adopted and renamed only while the pane's own process (`shell_pid`) is still the start wrapper: its line in `multiplexers.processes()` holds the wrapper's script `AFTER`. When the agent exits, the wrapper execs `zsh -li`, so an agent a person starts later in that shell is never adopted: `keep` raises "already runs …", and an empty shell there is "remake".
  - With (1)-(3) true, the agent is renamed to the run's name whatever name herdr gave it first (None, "", or an automatic name). So the launcher starts (or recovers) on herdr whenever the agent's name is not the run's name, and `start_agent` guards that with (1)-(3).
- Recovery rules, as in `herdr_core.start_agent` (80743b62):
  - A pane of the launch that runs the agent under the start wrapper, has no foreground yet, or runs the starting wrapper is waited on.
  - A pane at its own shell is closed and made again when no process runs under that shell, and raises "has a shell with work in it" when one does. "At its own shell" (`own_shell`) is `herdr_core.own_shell`'s rule, copied: its one foreground process is a shell whose pid is the pane's own (`shell_pid`), and not the wrapper still starting. It reads the foreground only. The child check is `herdr_core.start_agent`'s (`under(shell_pid, processes())`), made only before a remake. The stage 4 live record found no child process under the person's login shell on this machine.
  - Anything else raises.
  - With no pane, a new one is made. When `layout.apply`'s answer is lost, `make` looks for the launch's pane for up to `MADE_WAIT` (5 s) before the error stands, so a retry never makes a second agent.
  - A crash between `layout.apply` and the save finds the pane again by the ownership rule (`labelled`). A Stop in that window finds it the same way (`stopping.close_session`, Task 4).
- In tests, `herdr.api` is replaced for every test by `tests/fake_herdr.install` (from `tests/conftest.py`, Task 1). It becomes `core.run(["herdr", "api", <method>, <params JSON>])`, so the test's fake world answers. herdr's `clock`/`sleep` become a clock that moves only when the code sleeps. A live test puts the real `api`, `time.time` and `time.sleep` back. The `clone` fixture of `tests/test_runs.py` sends `ps -ww -A -o …` to the world too (Task 1), so `processes()` there reads the world's panes, never this machine's.
- Every task ends with its own record line. After the task's commit, append one line at the end of `## Deviations` in `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, shaped like the `Stage 4 T<n>` lines: `- Stage 4b T<N> commit <short sha> — deviation: <what differed from this task's text, or none> — not fixed: <what is left, or none>`. Commit it alone as `Record stage 4b task <N>`. Stage 4 did the same (its T6 line).
- Learnings followed (`docs/learnings.md`):
  - "direct-start-herdr-app (PR #828)": wait through a missing foreground; treat the starting wrapper as a start; walk each recovery path; compare environments by key names only, with dumps at 0600 removed before anything can fail; never accept Claude's trust dialog.
  - "agent-inbox-claude (PR #826)": the fake-world change is its own task before the flip.
  - "muster: agent-inbox": search docs and skills for typed starts too.
- Decisions followed: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (stage 4, Open question 3) and `docs/decisions/2026-12-07-engine-ruff-in-ci.md` (ruff).
- Live isolation, for every live run in this plan:
  - Start the session with exactly `tmux -L <unique> -f /dev/null new-session -d -x 200 -y 50 -c <scratch> 'env -u HERDR_ENV herdr --session <unique-name>'`.
  - Before that, `herdr --session <name> status` must show a socket under `~/.config/herdr/sessions/<name>/`.
  - After it, `herdr session list` must show the default session's line unchanged, and `herdr --session <name> workspace list` must show exactly one workspace. Otherwise stop at once. No count of `claude` processes is compared: another session on this machine may start one.
  - End with `herdr session stop <name>`, `herdr session delete <name>`, `tmux -L <unique> kill-server`.
  - Never run bare `herdr`. Never start, stop or touch the default session.

## Task 1

**The socket call and a fake world that answers `layout.apply`**

- **Exists because:** the flip (Task 4) sends `layout.apply` on a Unix socket. Without a stand-in, every launch test in about 1,650 cases would try a real socket, and the herdr fake world (`tests/fake_herdr.py`) has no pane made with a program, no label, no cwd, no `shell_pid`, no `ps` table, no wrapped role tree and no `agent rename`. Lesson of PR #826: the fake world changes in its own task first.
- **Model:** sonnet
- **Files:** `engine/muster/multiplexers/herdr.py`, `engine/tests/fake_herdr.py`, `engine/tests/conftest.py`, `engine/tests/test_runs.py` (its `clone` fixture), `engine/tests/test_herdr_live.py`, new `engine/tests/test_herdr_api.py`.
- **Interfaces taken/given:**
  - Gives `herdr.socket_path() -> str` and `herdr.api(method, params) -> result dict` (raises `core.CommandError`).
  - Gives `fake_herdr.install(monkeypatch)`, `World.apply(params)`, `World.exit_agent(pane)`, `World.applied`, `World.labels`, `World.cwds`, `World.programs`, `World.shells`, `World.walls`, `World.exited`, the start modes `"never"` and (any value that shows no agent) "exited at start", and the module helpers `fake_herdr.starts(calls)` and `fake_herdr.split_start(command)`.
  - Nothing in `muster/` calls `api` yet.
  - Pattern: `tests/fake_inbox.install` from conftest's `inbox_stand_in`, and stage 4 T1 (`tests/fake_herdr_core.py` `hc run` with a program).

**Steps, test first:**

1. Write `engine/tests/test_herdr_api.py`:

```python
"""herdr's socket call (multiplexers.herdr.api), for the one method no herdr command sends, and the fake world's answer."""
import json
import socket
import threading

import pytest

from muster import core, multiplexers
from muster.multiplexers import herdr
from muster.multiplexers.herdr import api as real_api  # conftest replaces herdr.api in every test
from tests.fake_herdr import World, split_start

WRAPPED = ["/bin/zsh", "-lic", '"$@"; exec "$0" -li', "/bin/zsh", "env", "A=1", "claude", "--settings", "s.json"]


def serve(path, answer):
    """A one-request herdr server on a real Unix socket: it keeps the request it got and answers answer(request)."""
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(str(path))
    except PermissionError:
        server.close()
        pytest.skip("this sandbox refuses a Unix socket bind")
    server.listen(1)
    got = []

    def one():
        conn, _ = server.accept()
        with conn, server:
            got.append(json.loads(conn.makefile("rb").readline()))
            conn.sendall(json.dumps(answer(got[0])).encode() + b"\n")

    threading.Thread(target=one, daemon=True).start()
    return got


def test_api_sends_one_json_line_on_the_socket_herdr_names_and_returns_the_result(socket_base, monkeypatch):
    path = socket_base / "h.sock"
    got = serve(path, lambda r: {"id": r["id"], "result": {"type": "layout_apply", "layout": {"root": {"pane_id": "w1:p2"}}}})
    monkeypatch.setattr(herdr, "socket_path", lambda: str(path))
    params = {"workspace_id": "w1", "root": {"type": "pane", "command": ["a b", "$x\n`y`;|&"]}}
    assert real_api("layout.apply", params) == {"type": "layout_apply", "layout": {"root": {"pane_id": "w1:p2"}}}
    assert got[0]["method"] == "layout.apply" and got[0]["params"] == params and got[0]["id"]


def test_an_api_error_names_herdrs_code_and_never_its_message(socket_base, monkeypatch):
    path = socket_base / "h.sock"
    serve(path, lambda r: {"id": r["id"], "error": {"code": "invalid_params", "message": "GH_TOKEN=secret-canary"}})
    monkeypatch.setattr(herdr, "socket_path", lambda: str(path))
    with pytest.raises(core.CommandError) as caught:
        real_api("layout.apply", {"root": {"type": "pane"}})
    assert "invalid_params" in str(caught.value) and "secret-canary" not in str(caught.value)


def test_socket_path_is_the_one_herdr_status_server_names(monkeypatch):
    ran = []
    shown = {"status": "running", "running": True, "socket": "/x/sessions/t/herdr.sock", "session": "t"}
    monkeypatch.setattr(core, "run", lambda argv: ran.append(argv) or json.dumps(shown))
    assert herdr.socket_path() == "/x/sessions/t/herdr.sock" and ran == [["herdr", "status", "server", "--json"]]
    for out in ('{"status": "not_running", "socket": null}', "status: running\nsocket: /x/herdr.sock\n", "[]"):
        monkeypatch.setattr(core, "run", lambda argv, out=out: out)
        with pytest.raises(core.CommandError, match="names no socket"):
            herdr.socket_path()


def test_the_fake_world_makes_a_labelled_pane_whose_agent_has_no_name_until_renamed(tmp_path, monkeypatch):
    world = World(tmp_path)
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    path, _ = world.worktree(tmp_path / "clone", "fix/x")
    workspace = world.worktrees[path]["workspace"]
    made = herdr.api("layout.apply", {"workspace_id": workspace, "tab_label": "run", "focus": False,
                                      "root": {"type": "pane", "command": WRAPPED, "cwd": path, "label": "run-x"}})
    pane = made["layout"]["root"]["pane_id"]
    assert world.applied[0]["root"]["command"] == WRAPPED and split_start(WRAPPED) == (["A=1"], WRAPPED[6:])
    assert [(p.get("label"), p.get("cwd")) for p in herdr.panes(workspace)] == [("run-x", path)]
    assert herdr.pane(pane)["label"] == "run-x" and herdr.pane(pane)["cwd"] == path
    assert herdr.agent(pane)["name"] is None and herdr.agent("run-x") is None
    core.run(["herdr", "agent", "rename", pane, "run-x"])
    assert herdr.agent("run-x")["pane_id"] == pane
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    table = multiplexers.processes()
    assert table[info["foreground_processes"][0]["pid"]][0] == info["shell_pid"]
    assert table[info["shell_pid"]][1] == " ".join(WRAPPED)  # the pane's own process is the start wrapper
    world.exit_agent(pane)
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    assert info["foreground_processes"] == [{"argv": ["/bin/zsh", "-li"], "pid": info["shell_pid"], "cwd": path}]
    assert multiplexers.processes()[info["shell_pid"]][1] == "/bin/zsh -li"  # the wrapper exec'd its login shell


def test_the_fake_world_puts_a_wrapped_roles_srt_line_under_the_wrapper_and_its_agent_under_srt(tmp_path, monkeypatch):
    world = World(tmp_path)
    world.kind = "pi"
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    path, _ = world.worktree(tmp_path / "clone", "fix/x")
    srt = ["srt", "--settings", "r.srt.json", "--", "pi", "-e", "/m/pi_events.ts"]
    start = ["/bin/zsh", "-lic", 'env -i PATH="$PATH" "$@"; exec "$0" -li', "/bin/zsh", "A=1", *srt]
    made = herdr.api("layout.apply", {"workspace_id": world.worktrees[path]["workspace"], "tab_label": "run",
                                      "focus": False, "root": {"type": "pane", "command": start, "cwd": path,
                                                               "label": "run-x"}})
    pane = made["layout"]["root"]["pane_id"]
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    wall, agent = (p["pid"] for p in info["foreground_processes"])
    table = multiplexers.processes()
    assert table[wall] == (info["shell_pid"], " ".join(srt)) and table[agent][0] == wall
    assert table[info["shell_pid"]][1] == " ".join(start)


@pytest.mark.parametrize("start, shown", [("none", ["/bin/zsh", "-li"]), ("timeout", ["/bin/zsh", "-li"]),
                                          ("never", WRAPPED)])
def test_a_start_that_shows_no_agent_is_an_exited_program_unless_it_never_ends(tmp_path, monkeypatch, start, shown):
    world = World(tmp_path)
    world.start = start
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    path, _ = world.worktree(tmp_path / "clone", "fix/x")
    made = herdr.api("layout.apply", {"workspace_id": world.worktrees[path]["workspace"], "tab_label": "run",
                                      "focus": False, "root": {"type": "pane", "command": WRAPPED, "cwd": path,
                                                               "label": "run-x"}})
    pane = made["layout"]["root"]["pane_id"]
    assert herdr.agent(pane) is None
    assert herdr.result("pane", "process-info", "--pane", pane)["process_info"]["foreground_processes"][0]["argv"] == shown
```

2. In `engine/muster/multiplexers/herdr.py`:
   - Add `import secrets` and `import socket` in isort order (`hashlib, json, secrets, shlex, socket, time`).
   - After `SHELL_WAIT` (line 33), add `API_WAIT = 10  # s herdr's socket may take to answer one request`.
   - After `result()` (line 37-38), add:

```python
def socket_path():
    """The socket of the server every herdr command here reaches: the key `socket` of `herdr status server --json`
    (under ~/.config/herdr/sessions/<name>/ for a named session). It goes through core.run, so a live test that adds
    `--session` there reaches its own session here too. herdr names the socket even with no server running."""
    try:
        path = json.loads(core.run(["herdr", "status", "server", "--json"])).get("socket")
    except (ValueError, AttributeError):  # not JSON, or not one object
        path = None
    if not isinstance(path, str) or not path.startswith("/"):
        raise core.CommandError("herdr: `herdr status server --json` names no socket")
    return path


def api(method, params):
    """One request on herdr's socket, for a method no herdr command sends (layout.apply): one JSON line out, one JSON
    line back (`herdr api schema --json`). An error names herdr's code only: its message may quote params, and a start's
    params hold the env pairs."""
    request = {"id": secrets.token_hex(4), "method": method, "params": params}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(API_WAIT)
            s.connect(socket_path())
            s.sendall(json.dumps(request).encode() + b"\n")
            got = json.loads(s.makefile("rb").readline())
    except (OSError, ValueError) as error:
        raise core.CommandError(f"herdr {method}: no answer ({type(error).__name__})") from None
    if got.get("id") != request["id"] or "result" not in got:
        raise core.CommandError(f"herdr {method}: {(got.get('error') or {}).get('code') or 'no result'}")
    return got["result"]
```

3. In `engine/tests/fake_herdr.py`:
   - Add `import re` and `import muster.multiplexers.herdr as herdr`, in isort order. The `muster.multiplexers.herdr` import goes after `import muster.launcher as launcher`.
   - In `World.__init__`, add:

```python
        self.applied = []    # each layout.apply's params (multiplexers.herdr.api)
        self.labels = {}     # pane -> its label (layout.apply's root label)
        self.cwds = {}       # pane -> its cwd (layout.apply's root cwd), as pane list and pane get show it
        self.programs = {}   # pane -> the argv layout.apply gave it: the pane's own process, the start wrapper
        self.shells = {}     # pane -> the pid of its own process (herdr's shell_pid)
        self.walls = {}      # pane -> the pid of a pi or omp role's srt line: the wrapper's child, its agent's parent
        self.exited = set()  # panes whose agent exited: the wrapper exec'd its login shell, /bin/zsh -li
        self.pid = 20_000
```

   - Add these methods:

```python
    def shell_pid(self, pane):
        if pane not in self.shells:
            self.pid += 1
            self.shells[pane] = self.pid
        return self.shells[pane]

    def apply(self, params):
        """layout.apply as herdr 0.9.5 answered it live (2026-12-20): a new tab in the workspace whose one pane runs root's
        command as its own process. self.start picks what follows. "ready", "timeout-idle", "blocked" and "working" show
        the agent, with no name yet. "never" leaves the start wrapper the foreground with no agent: a start that never
        ends. Any other value ("none", "timeout") is a program that exited at start: the pane is at the wrapper's login
        shell, as exit_agent leaves it, so a retry closes it and makes it again. A pi or omp role (an srt line after the
        pairs) gets the srt line as the wrapper's child and the agent as the srt line's child."""
        root = params["root"]
        assert params.get("tab_label") and params.get("focus") is False and root["type"] == "pane", params
        assert root.get("command") and root.get("cwd") and root.get("label"), params
        self.applied.append(params)
        workspace, command = params["workspace_id"], root["command"]
        pane = f"{workspace}:{self.next_id('p')}"
        self.panes[pane], self.labels[pane], self.cwds[pane] = workspace, root["label"], root["cwd"]
        self.programs[pane] = command
        self.shell_pid(pane)
        fake_inbox.started(self, pane, command)
        status = {"ready": "idle", "timeout-idle": "idle", "blocked": "blocked", "working": "working"}.get(self.start)
        if status:
            if command[:2] == ["/bin/zsh", "-lic"]:  # a start line (multiplexers.start_line), not some other program
                assert AGENTS[self.kind][2] in command, command
            if (split_start(command)[1][:1] or [""])[0].rsplit("/", 1)[-1] == "srt":
                self.pid += 1
                self.walls[pane] = self.pid
            self.agent_pids[pane] = 10_000 + self.seq
            self.seq += 1
            self.agents[pane] = {"agent": self.kind, "name": None, "agent_status": status, "pane_id": pane,
                                 "workspace_id": workspace, "state_change_seq": self.seq, "cwd": root["cwd"]}
        elif self.start != "never":
            self.exited.add(pane)
        return json.dumps({"result": {"type": "layout_apply", "layout": {
            "workspace_id": workspace, "tab_id": f"{workspace}:t{len(self.applied)}", "zoomed": False,
            "focused_pane_id": pane, "root": {"type": "pane", "pane_id": pane, "label": root["label"],
                                              "cwd": root["cwd"], "command": command}}}})

    def exit_agent(self, pane):
        """The agent in pane exited: the start wrapper execs a login shell, the pane's own process; herdr shows no agent."""
        self.agents.pop(pane, None)
        self.walls.pop(pane, None)
        self.exited.add(pane)
```

   - In `dispatch`, replace the `ps -o lstart=` line (97) so that the panes' own processes and srt lines have a start time too, and add the process table, before `if argv[0] != "herdr":`:

```python
        if argv[:4] == ["ps", "-o", "lstart=", "-p"] and int(argv[4]) in {
                *self.agent_pids.values(), *self.shells.values(), *self.walls.values()}:
            return f"start-{argv[4]}"
```

```python
        if argv[:4] == ["ps", "-ww", "-A", "-o"]:  # multiplexers.processes: each pane's own process and what runs under it
            rows = [f"{pid} 1 {' '.join(['/bin/zsh', '-li'] if p in self.exited else self.programs.get(p) or ['-zsh'])}"
                    for p, pid in self.shells.items()]
            rows += [f"{pid} {self.shells[p]} {' '.join(split_start(self.programs[p])[1])}" for p, pid in self.walls.items()]
            rows += [f"{pid} {self.walls.get(p) or self.shells.get(p, 1)} {' '.join(AGENTS[self.agents[p]['agent']][1])}"
                     for p, pid in self.agent_pids.items() if p in self.agents]
            return "".join(f"{row}\n" for row in rows)
```

   - After `verb = argv[1:3]`, add:

```python
        if verb == ["api", "layout.apply"]:  # the stand-in of multiplexers.herdr.api (install)
            return self.apply(json.loads(argv[3]))
        if verb == ["agent", "rename"]:
            agent = self.agents.get(argv[3])
            if agent is None:
                fail(argv, "agent_not_found")
            agent["name"] = argv[4]
            return json.dumps({"result": {"agent": agent}})
```

   - In `pane get` and `pane list`, add each pane's label and cwd: `**({"label": self.labels[p]} if p in self.labels else {}), **({"cwd": self.cwds[p]} if p in self.cwds else {})` (with `p = argv[3]` in `pane get`).
   - In `pane close`, also pop the pane from `labels`, `cwds`, `programs`, `shells` and `walls`, and discard it from `exited`.
   - Replace the `pane process-info` branch with:

```python
        if verb == ["pane", "process-info"]:
            pane = argv[argv.index("--pane") + 1]
            shell = self.shell_pid(pane)
            where = {"cwd": self.cwds[pane]} if pane in self.cwds else {}
            if pane in self.agents:
                group = [{"argv": AGENTS[self.agents[pane]["agent"]][1], "pid": self.agent_pids[pane], **where}]
                if pane in self.walls:  # a pi or omp role: srt and its agent are the foreground group
                    group.insert(0, {"argv": split_start(self.programs[pane])[1], "pid": self.walls[pane], **where})
            elif pane in self.exited:
                group = [{"argv": ["/bin/zsh", "-li"], "pid": shell, **where}]
            elif pane in self.programs:
                group = [{"argv": self.programs[pane], "pid": shell, **where}]  # the start wrapper, before an agent shows
            else:
                group = [{"argv": ["/bin/zsh", "-f"] if pane in self.clean_shells else ["-zsh"], "pid": shell}]
            return json.dumps({"result": {"process_info": {"shell_pid": shell, "foreground_processes": group}}})
```

   - Add at module level, after `fail`:

```python
PAIR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def starts(calls):
    """The argv each layout.apply gave its pane (multiplexers.start_line's shape), in order."""
    return [json.loads(c[3])["root"]["command"] for c in calls
            if isinstance(c, list) and c[:3] == ["herdr", "api", "layout.apply"]]


def split_start(command):
    """(env pairs, agent argv) of a start_line argv: [zsh, -lic, script, zsh, (env,) pairs…, argv…]."""
    rest = list(command[4:])
    if rest[:1] == ["env"]:
        rest = rest[1:]
    pairs = []
    while rest and PAIR.match(rest[0]):
        pairs.append(rest.pop(0))
    return pairs, rest


def install(monkeypatch):
    """herdr's socket call goes to core.run in a test (["herdr", "api", <method>, <params JSON>]), so the test's fake world
    answers it, and herdr's waits take no time: its clock moves only when it sleeps (conftest, before every test; a
    live test puts the real ones back)."""
    now = [0.0]
    monkeypatch.setattr(herdr, "api", lambda method, params: json.loads(
        core.run(["herdr", "api", method, json.dumps(params)]))["result"])
    monkeypatch.setattr(herdr, "clock", lambda: now[0])
    monkeypatch.setattr(herdr, "sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))
```

4. In `engine/tests/conftest.py`, after `inbox_stand_in`, add:

```python
@pytest.fixture(autouse=True)
def herdr_stand_in(monkeypatch):
    """herdr's socket call (multiplexers.herdr.api) goes to the test's core.run, where a fake world answers it, and
    herdr's waits take no time (tests/fake_herdr.py)."""
    from tests import fake_herdr

    fake_herdr.install(monkeypatch)
```

5. In `engine/tests/test_runs.py`'s `clone` fixture (line 399), add as the first lines of `fake_run`:

```python
        if argv[:4] == ["ps", "-ww", "-A", "-o"]:  # multiplexers.processes: the world's panes, never this machine's
            return world.dispatch(argv)
```

   Today it falls through to the `machine` fixture, which runs the real `ps`. From Task 4 the ownership rule reads the pane's own process in that table.
6. In `engine/tests/test_herdr_live.py` (a live file):
   - Add `from muster.multiplexers import herdr` and `from muster.multiplexers.herdr import api as REAL_API` to the top imports, in that order, after `import pytest` and before `from tests.live_helpers import …`.
   - In `test_interactive_launch`, right after `observe(f"Inspect Herdr session {session}, pane {pane}; press Enter to start the agent: ")` (line 184) and before `if mode == "role":` (line 185), so both branches have them, add `monkeypatch.setattr(herdr, "api", REAL_API)`, `monkeypatch.setattr(herdr, "clock", time.time)` and `monkeypatch.setattr(herdr, "sleep", time.sleep)`. The conftest clock would otherwise end a real 120 s wait at once.
   - Line 187 becomes `from muster import launcher, stopping` (its `from muster.multiplexers import herdr` is now at the top).
7. Run the verify, then `bash scripts/test-engine.sh` once (the whole suite must stay green), then ruff. process-info now names `shell_pid` and a pid for every pane, and `ps` in `tests/test_runs.py` reads the world. A test whose outcome changes for that reason is a fake-world fault: fix the test's world, never `muster/`, and write it in the record line. Commit, then append and commit the record line (`Stage 4b T1`).

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_api.py tests/test_launch.py`

## Task 2

**One shared start line for both Herdr adapters, held equal to herdr TUI's typed lines**

- **Exists because:** herdr TUI must start an agent with the same wrapper argv the Herdr app uses. A second copy of `start_line` would drift. Also, without a check, the direct start could give an agent a different argv or environment than herdr's typed `tab create --env` + `agent start` (or `pane run`) gave.
- **Model:** sonnet
- **Files:** `engine/muster/multiplexers/__init__.py`, `engine/muster/multiplexers/herdr_core.py`, `engine/tests/test_herdr_core_start.py`.
- **Interfaces taken/given:** gives `multiplexers.ZSH`, `multiplexers.AFTER`, `multiplexers.start_line(argv, env, clean=False)` and `multiplexers.starting(argv)`. `herdr_core.start_line` and `herdr_core.starting` stay importable names, re-exported by `herdr_core`'s import. `tests/test_herdr_core.py`, `tests/test_launch_herdr_core.py` and `tests/test_herdr_core_live.py` use `herdr_core.start_line`. Pattern: `clean_env` already lives in `__init__.py` for every adapter.

**Steps, test first:**

1. In `engine/tests/test_herdr_core_start.py`:
   - Make the direct side call `multiplexers.start_line` (this fails before the move).
   - Add herdr's typed lines, parametrise the test over both multiplexers, and compare by key names. Keep `typed_line` unchanged: `tests/test_herdr_core_live.py` imports it.
   - Update the module docstring to say it holds both the Herdr app's and herdr TUI's direct start equal to their typed lines.
   - Add these functions and replace the test:

```python
# Set by the shells of the typed lines (herdr's tab login shell, a role's middle `zsh -f`) and by the wrapper's own shell,
# so they differ by shell, not by start: ignored on both sides. Any other differing name is a finding to report.
IGNORED = {"PWD", "OLDPWD", "SHLVL", "_"}


def herdr_core_typed(kind, argv, env, clean):
    """What herdr-core ran before stage 4 (ac9b7e33): the typed line in a login shell."""
    return ["/bin/zsh", "-lic", typed_line(argv, env, clean)], {}


def herdr_typed(kind, argv, env, clean):
    """What herdr TUI ran before stage 4b (80743b62), as one /bin/zsh -lic and the env its tab added: `herdr tab create
    --env` gave the tab's login shell env's pairs; a pi or omp role typed `exec <clean_env> <srt line>` (`herdr pane run`);
    another role first typed `exec <clean_env> /bin/zsh -f`; then `herdr agent start` typed the kind's name and argv[1:]."""
    tab = dict(pair.split("=", 1) for pair in env)
    if clean and argv[0] == "srt":
        return ["/bin/zsh", "-lic", f"exec {clean_env(env)} {shlex.join(argv)}"], tab
    line = shlex.join([kind, *argv[1:]])
    if clean:
        return ["/bin/zsh", "-lic", f"exec {clean_env(env)} /bin/zsh -f -c {shlex.quote(line)}"], tab
    return ["/bin/zsh", "-lic", line], tab


@pytest.mark.parametrize("typed", [herdr_core_typed, herdr_typed], ids=["herdr-core", "herdr"])
@pytest.mark.parametrize("mode", ["plain", "role"])
@pytest.mark.parametrize("kind", KINDS)
def test_the_direct_start_gives_what_the_typed_line_gave(world, kind, mode, typed):
    tmp, env, out = world
    argv, clean = command(kind, mode, tmp / "settings.json"), mode == "role"
    line, tab = typed(kind, argv, PAIRS, clean)
    before = seen(line, {**env, **tab}, tmp, out)
    after = seen(multiplexers.start_line(argv, PAIRS, clean), env, tmp, out)
    assert after["argv"] == before["argv"] == argv[1:]
    names = {*before["env"], *after["env"]} - IGNORED
    differ = sorted(k for k in names if before["env"].get(k) != after["env"].get(k))  # names only
    assert not differ, f"environments differ in {differ}"
    assert ("FROM_THE_TERMINAL" in after["env"]) is not clean
    if clean:
        assert set(after["env"]) - IGNORED <= {*multiplexers.BASICS, "__CF_USER_TEXT_ENCODING", *(p.split("=", 1)[0] for p in PAIRS)}
        assert after["env"]["PATH"]  # expanded by the wrapper's login shell, not passed as the text $PATH
```

   - Put `IGNORED` (above) after `PAIRS` (line 18), before `typed_line`. It holds exactly `PWD`, `OLDPWD`, `SHLVL` and `_`. `seen` already drops `_` and `SHLVL`; the set says it for both sides. Never add a name to it to make the test pass: any other differing name is a finding. Stop, and report it in your record line.
   - Imports: line 13 `from muster.multiplexers import clean_env, herdr_core` becomes `from muster.multiplexers import clean_env`. After this step `herdr_core` is not used in the file (line 80 was its only use), and `clean_env` is (`typed_line`, `herdr_typed`). `shlex` stays (`typed_line`, `herdr_typed`).

2. In `engine/muster/multiplexers/__init__.py`, right after `clean_env` (lines 93-96), add the block cut from `herdr_core.py` lines 46-64: the comment, `ZSH`, `AFTER`, `start_line` and `starting`. Generalise the comment and docstring so they name both adapters:

```python
# The Herdr app's own wrapper for a program (live 2026-12-20), which herdr TUI's start uses too (stage 4b): zsh runs the
# program, then becomes a login shell when it exits, so the terminal stays live with a shell, as the typed line's shell
# did. Its pid is the terminal's own; the program is its depth-1 child and the foreground while it runs.
ZSH = "/bin/zsh"
AFTER = '"$@"; exec "$0" -li'


def start_line(argv, env, clean=False):
    """The argv a Herdr terminal or herdr pane starts with: the agent under the wrapper with env's pairs (`env K=V …`, as
    typed before), or when clean `env -i` with clean_env's names, which the wrapper's own login shell expands as the typed
    line's shell did, then env's pairs. Nothing is typed. The pairs are in this argv, so an error must never quote it."""
    if clean:
        return [ZSH, "-lic", f"{clean_env(())} {AFTER}", ZSH, *env, *argv]
    return [ZSH, "-lic", AFTER, ZSH, *(["env", *env] if env else []), *argv]


def starting(argv):
    """The wrapper zsh before it has started the program (it reads its rc files): a start in progress."""
    return any(a.endswith(AFTER) for a in argv)
```

3. In `engine/muster/multiplexers/herdr_core.py`:
   - Delete lines 46-64 (the comment, `ZSH`, `AFTER`, `start_line`, `starting`).
   - Add `start_line` and `starting` to its `from . import (...)` list in isort order (`… runs, start_line, starting, under`).
   - Remove `clean_env` from that list: line 58 was its only use.
4. Run the verify, ruff and the whole suite once. Commit, then append and commit the record line (`Stage 4b T2`).

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_core_start.py tests/test_herdr_core.py tests/test_launch_herdr_core.py`

## Task 3

**herdr adapter parts for the direct start: make, find, own, keep, wait (not called yet)**

- **Exists because:** the flip needs a pane made by `layout.apply`, found again after a crash or a lost answer, judged by one ownership rule and the recovery rules, and waited on until herdr finds the agent and it is named. Today's readers also misread the starting wrapper as an empty shell: `session` would answer "absent" and `quiet` "quiet". `wrapped_pid` only knows a shell that exec'd the srt line, not an srt line that is the wrapper's child. And `quiet` exempts only depth-1 foreground processes, so a pi or omp role (wrapper zsh = `shell_pid`, srt at depth 1, the agent at depth 2) would be busy forever and cleanup would never pass it.
- **Model:** sonnet
- **Files:** `engine/muster/multiplexers/herdr.py`, new `engine/tests/test_herdr_start.py`.
- **Interfaces taken/given:**
  - Takes `herdr.api` (Task 1), and `multiplexers.AFTER`, `multiplexers.starting` and `multiplexers.start_line` (Task 2).
  - Gives `herdr.MADE_WAIT`, `herdr.START_WAIT`, `herdr.words(process)`, `herdr.ours(pane, name, path) -> bool`, `herdr.labelled(workspace, name, path)`, `herdr.wrapper_runs(pane) -> bool`, `herdr.make(workspace, path, tab, name, argv) -> pane`, `herdr.own_shell(pane) -> bool`, `herdr.keep(pane, kind) -> "wait" | "remake"` (raises otherwise) and `herdr.ready(name, kind, pane, path)`.
  - `herdr.agent(None)` and `herdr.pane(None)` return None with no herdr call.
  - `session` answers `(None, None)` and `quiet` raises NotReady while the wrapper starts.
  - `quiet` takes a pi or omp role's tree under the wrapper: the rule of `herdr_core.quiet`'s rule for a Sandboxed pi or omp role (80743b62, lines 455-461, its variable `walled`), not a looser one.
  - `wrapped_pid` also takes the srt line as the shell's child.
  - Every reader of a foreground process's argv (`own_shell`, `keep`, `session`, `quiet`) reads `words(process)`: herdr's `PaneProcessInfoProcess` (`herdr api schema --json`) has `argv` (array or null), `argv0`, `cmdline`, `cwd`, `name` and `pid`.
  - Pattern: `herdr_core.start_agent`/`own_shell`/`starting`/`quiet` after 80743b62.

**Steps, test first:**

1. Write `engine/tests/test_herdr_start.py`:

```python
"""herdr TUI's direct start parts (stage 4b): a pane made by layout.apply, the ownership and recovery rules, and the
wait. Nothing types."""
import pytest

import muster.core as core
from muster import multiplexers, track
from muster.multiplexers import NotReady, herdr
from tests.fake_herdr import World

START = multiplexers.start_line(["claude", "--settings", "s.json"], [])
PI_ROLE = ["srt", "--settings", "r.srt.json", "--", "pi", "-e", "/m/pi_events.ts"]
TYPED = (["herdr", "pane", "run"], ["herdr", "agent", "start"], ["herdr", "tab", "create"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path)
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: w.handle(argv))
    w.path, _ = w.worktree(tmp_path / "clone", "fix/x")
    w.workspace = w.worktrees[w.path]["workspace"]
    return w


def made(w, start="ready", name="run-x"):
    w.start = start
    return herdr.make(w.workspace, w.path, "run", name, START)


def renames(w):
    return [c for c in w.calls if isinstance(c, list) and c[:3] == ["herdr", "agent", "rename"]]


def test_make_opens_a_tab_whose_one_pane_runs_the_argv_and_carries_the_name(world, tmp_path):
    pane = made(world)
    assert world.applied == [{"workspace_id": world.workspace, "tab_label": "run", "focus": False,
                              "root": {"type": "pane", "command": START, "cwd": world.path, "label": "run-x"}}]
    assert herdr.labelled(world.workspace, "run-x", world.path) == pane and herdr.ours(pane, "run-x", world.path)
    assert herdr.labelled(world.workspace, "run-y", world.path) is None
    elsewhere = str(tmp_path)  # the same label in another path is another launch's pane
    assert herdr.labelled(world.workspace, "run-x", elsewhere) is None and not herdr.ours(pane, "run-x", elsewhere)
    assert not [c for c in world.calls if isinstance(c, list) and c[:3] in TYPED]


def test_a_lost_answer_finds_the_pane_herdr_made_and_makes_no_second(world, monkeypatch):
    def lost(method, params):
        world.apply(params)  # herdr made the pane, but its answer did not come within API_WAIT
        raise core.CommandError("herdr layout.apply: no answer (TimeoutError)")

    def nothing(method, params):
        raise core.CommandError("herdr layout.apply: no answer (ConnectionRefusedError)")

    monkeypatch.setattr(herdr, "api", lost)
    pane = made(world)
    assert herdr.labelled(world.workspace, "run-x", world.path) == pane and len(world.applied) == 1
    monkeypatch.setattr(herdr, "api", nothing)
    with pytest.raises(core.CommandError, match="ConnectionRefusedError"):
        made(world, name="run-y")


def test_keep_waits_on_the_agent_or_its_wrapper_remakes_an_empty_shell_and_refuses_anything_else(world):
    pane, booting = made(world), made(world, start="never", name="run-y")
    assert herdr.keep(pane, "claude") == "wait" and herdr.keep(booting, "claude") == "wait"
    world.exit_agent(pane)
    assert herdr.own_shell(pane) and herdr.keep(pane, "claude") == "remake"
    assert not herdr.own_shell(booting)  # the wrapper still starting is not the pane's own shell
    world.programs[booting] = ["vim", "notes"]
    with pytest.raises(core.CommandError, match="already runs vim"):
        herdr.keep(booting, "claude")


def test_an_own_shell_with_work_under_it_raises_and_is_not_remade(world, monkeypatch):
    pane = made(world)
    world.exit_agent(pane)
    shell = world.shells[pane]
    monkeypatch.setattr(herdr, "processes", lambda: {shell: (1, "/bin/zsh -li"), 99: (shell, "sleep 100")})
    assert herdr.own_shell(pane)  # herdr_core.own_shell's rule: the foreground only
    with pytest.raises(core.CommandError, match="has a shell with work in it"):
        herdr.keep(pane, "claude")


def test_an_agent_a_person_started_in_the_left_login_shell_is_never_adopted(world):
    pane = made(world)
    world.exit_agent(pane)
    world.live_agent(pane, world.workspace, None, world.path)  # their own claude, in the shell the wrapper left
    assert herdr.ours(pane, "run-x", world.path) and not herdr.wrapper_runs(pane)
    with pytest.raises(core.CommandError, match="already runs claude"):
        herdr.keep(pane, "claude")
    with pytest.raises(core.CommandError, match="not this launch's"):
        herdr.ready("run-x", "claude", pane, world.path)
    assert renames(world) == [] and herdr.agent(pane)["name"] is None


def test_ready_names_the_agent_whatever_name_herdr_gave_it_and_returns_at_a_dialog(world):
    pane = made(world)
    herdr.ready("run-x", "claude", pane, world.path)
    assert herdr.agent("run-x")["pane_id"] == pane and renames(world) == [["herdr", "agent", "rename", pane, "run-x"]]
    automatic = made(world, name="run-y")
    world.agents[automatic]["name"] = "claude"  # an automatic name herdr may give
    herdr.ready("run-y", "claude", automatic, world.path)
    assert herdr.agent(automatic)["name"] == "run-y"
    blocked = made(world, start="blocked", name="run-z")
    herdr.ready("run-z", "claude", blocked, world.path)
    assert herdr.agent(blocked)["name"] == "run-z"


def test_ready_raises_with_the_screens_last_lines_when_the_agent_exited_at_start(world):
    pane = made(world, start="none")
    world.screens = {pane: "zsh: command not found: claude\n"}
    with pytest.raises(core.CommandError, match="exited at start.*command not found"):
        herdr.ready("run-x", "claude", pane, world.path)


def test_ready_gives_up_after_start_wait_when_no_agent_shows(world):
    pane = made(world, start="never")
    with pytest.raises(core.CommandError, match=f"was not ready in {pane} within {herdr.START_WAIT} s"):
        herdr.ready("run-x", "claude", pane, world.path)


def test_a_starting_wrapper_is_unknown_to_session_and_busy_to_quiet(world):
    pane = made(world, start="never")
    assert herdr.session({"pane": pane, "kind": "claude", "name": "run-x", "path": world.path}) == (None, None)
    with pytest.raises(NotReady, match="starting"):
        herdr.quiet(world.workspace)


def test_quiet_takes_a_wrapped_roles_tree_and_still_sees_other_work(world, monkeypatch):
    world.kind = "pi"
    pane = herdr.make(world.workspace, world.path, "run", "run-x", multiplexers.start_line(PI_ROLE, ["A=1"], True))
    assert len(herdr.quiet(world.workspace)) == 1  # wrapper -> srt -> pi, the agent idle: quiet
    table = multiplexers.processes()
    monkeypatch.setattr(herdr, "processes", lambda: {**table, 99: (world.walls[pane], "sleep 100")})
    with pytest.raises(NotReady, match="runs in the background: sleep 100"):
        herdr.quiet(world.workspace)


def test_wrapped_pid_takes_the_srt_line_as_the_wrappers_child(monkeypatch, tmp_path):
    argv = ["srt", "--settings", "/tmp/role.srt.json", "--", "pi", "--model", "provider/model"]
    group = [{"pid": 12, "argv0": "pi", "cwd": str(tmp_path)}, {"pid": 11, "argv0": "node", "cwd": str(tmp_path)}]
    monkeypatch.setattr(herdr, "result", lambda *_: {"process_info": {"shell_pid": 10, "foreground_processes": group}})
    monkeypatch.setattr(herdr, "processes", lambda: {10: (1, "/bin/zsh -lic x /bin/zsh"), 11: (10, "node " + " ".join(argv)),
                                                     12: (11, "pi --model provider/model")})
    monkeypatch.setattr(track, "start_time", lambda pid: f"start-{pid}")
    shell = {"multiplexer": "herdr", "pane": "p1", "pid": 10, "started": "start-10"}
    assert herdr.wrapped_pid("p1", argv, "pi", str(tmp_path), shell) == 12
    assert herdr.wrapped_pid("p1", argv, "pi", str(tmp_path), {**shell, "started": "other"}) is None


def test_words_reads_argv_then_cmdline_then_argv0():
    assert herdr.words({"argv": ["a", "b c"], "cmdline": "x y"}) == ["a", "b c"]
    assert herdr.words({"argv": None, "cmdline": "x y", "argv0": "z"}) == ["x", "y"]
    assert herdr.words({"argv": None, "argv0": "z"}) == ["z"] and herdr.words({"pid": 1}) == []


def test_no_pane_yet_asks_herdr_nothing(world):
    world.calls.clear()
    assert herdr.agent(None) is None and herdr.pane(None) is None and world.calls == []
```

2. In `engine/muster/multiplexers/herdr.py`:
   - Change `from .. import core` to `from .. import core, redact`, and add `AFTER` and `starting` to the `from . import (...)` list in isort order: `AFTER, QUIET, READY, SHELLS, Blocked, NotReady, clean_env, codex_idle_child, helper, process_identity, processes, program, runs, starting, under, wrapped`.
   - After `API_WAIT`, add:

```python
MADE_WAIT = 5  # s a pane layout.apply made may take to show when its answer was lost
START_WAIT = 120  # s an agent may take to be ready (herdr agent start --timeout 120000 before stage 4b)
```

   - At the top of `pane()` (line 66), add `if not pane_id: return None  # a launch whose pane is not made yet (start_agent makes it)` on two lines. Add the same guard on `target` at the top of `agent()` (line 90).
   - After `foreground_processes` (lines 109-110), add:

```python
def words(process):
    """A foreground process's words. herdr's PaneProcessInfoProcess may give argv as null: then its cmdline split on
    spaces, then its argv0."""
    return (process.get("argv") or (process.get("cmdline") or "").split()
            or ([process["argv0"]] if process.get("argv0") else []))


def same_path(a, b):
    return bool(a and b) and Path(a).resolve() == Path(b).resolve()


def ours(pane_id, name, path):
    """The ownership rule, (1) and (2): a pane is this launch's only when its label is the run's name (make labels it
    so) and its cwd is the launch's path. A finished older run of the same name in another path is not."""
    found = pane(pane_id)
    return bool(found) and found.get("label") == name and same_path(found.get("cwd"), path)


def labelled(workspace, name, path):
    """This launch's pane in workspace by the ownership rule (ours), found again after a crash between layout.apply and
    the save, or a lost answer. None when there is none; a pane of that label in another path is left alone."""
    return next((p["pane_id"] for p in panes(workspace)
                 if p.get("label") == name and same_path(p.get("cwd"), path)), None)


def wrapper_runs(pane_id):
    """The ownership rule, (3): the pane's own process (shell_pid) is still the start wrapper, so the agent in it is the
    one this launch started. When the agent exits, the wrapper execs a login shell, and an agent a person starts there
    later is never adopted. ps joins the argv with spaces, so the wrapper's script is matched as text in its line."""
    shell = result("pane", "process-info", "--pane", pane_id)["process_info"].get("shell_pid")
    return AFTER in processes().get(shell, (None, ""))[1]


def make(workspace, path, tab, name, argv):
    """A new tab labelled tab in workspace whose one pane, labelled name, runs argv in path as its own program: herdr's
    layout.apply (live 2026-12-20, herdr 0.9.5), so nothing is typed. Returns the pane. herdr may make the pane after
    API_WAIT ran out: then the launch's pane is looked for up to MADE_WAIT s before the error stands, so a retry never
    makes a second agent."""
    try:
        made = api("layout.apply", {"workspace_id": workspace, "tab_label": tab, "focus": False,
                                    "root": {"type": "pane", "command": argv, "cwd": path, "label": name}})
    except core.CommandError:
        deadline = clock() + MADE_WAIT
        while True:
            found = labelled(workspace, name, path)
            if found:
                return found
            if clock() >= deadline:
                raise
            sleep(0.5)
    return made["layout"]["root"]["pane_id"]


def own_shell(pane_id):
    """The pane's one foreground process is its own shell (shell_pid), not the start wrapper still starting: no program
    runs in it. herdr_core.own_shell's rule (80743b62), which reads the foreground only; a process under that shell is
    keep's to judge, as in herdr_core.start_agent."""
    info = result("pane", "process-info", "--pane", pane_id)["process_info"]
    group = info["foreground_processes"]
    argv = words(group[0]) if len(group) == 1 else []
    return (bool(argv) and program(argv[0]) in SHELLS and group[0].get("pid") == info.get("shell_pid")
            and not starting(argv))


def keep(pane_id, kind):
    """What a start does with a live pane of its launch (ours holds): "wait" when it runs kind under the start wrapper,
    shows no foreground yet, or runs the wrapper still starting; "remake" when it is at its own shell with no process
    under it (the agent exited, or a tab from before stage 4b), as herdr_core.start_agent judges it. Raises for an
    agent the wrapper no longer runs (a person's own, started in the login shell left after the run's agent exited), a
    shell with work in it, or anything else. A message names the program only: an argv may hold env pairs."""
    current = agent(pane_id)
    group = foreground_processes(pane_id)
    if not group or any(starting(words(p)) for p in group):
        return "wait"
    if (current and current.get("agent") == kind) or any(runs(words(p), kind) for p in group):
        if wrapper_runs(pane_id):
            return "wait"
        raise core.CommandError(f"herdr: {pane_id} already runs {kind}, not one this launch started; nothing started")
    if own_shell(pane_id):
        work = under(result("pane", "process-info", "--pane", pane_id)["process_info"]["shell_pid"], processes())
        if work:
            raise core.CommandError(f"herdr: {pane_id} has a shell with work in it ({program(work[0][2])}); "
                                    "nothing started")
        return "remake"
    raise core.CommandError(f"herdr: {pane_id} already runs {program(' '.join(words(group[0]))) or '?'}; "
                            "nothing started")


def ready(name, kind, pane_id, path):
    """Wait until herdr finds kind in the pane ready or at a dialog, then name it name (herdr's own start named it before
    stage 4b; `herdr agent rename`), whatever name herdr gave it first, but only by the ownership rule (ours and
    wrapper_runs). Raises when the agent exits at start (two readings of the pane's own shell), with the screen's last
    lines redacted, or after START_WAIT."""
    deadline, shells = clock() + START_WAIT, 0
    while clock() < deadline:
        now = agent(pane_id)
        if now and now.get("agent") == kind and now.get("agent_status") in (*READY, "blocked"):
            if now.get("name") != name:
                if not (ours(pane_id, name, path) and wrapper_runs(pane_id)):
                    raise core.CommandError(f"herdr: the {kind} in {pane_id} is not this launch's; not named")
                core.run(["herdr", "agent", "rename", pane_id, name])
            return
        shells = shells + 1 if own_shell(pane_id) else 0
        if shells == 2:
            lines = [redact.secrets(line.strip()) for line in screen(pane_id).splitlines() if line.strip()]
            raise core.CommandError(f"herdr: {kind} exited at start in {pane_id}: {' / '.join(lines[-3:])[:200]}")
        sleep(1)
    raise core.CommandError(f"herdr: {kind} was not ready in {pane_id} within {START_WAIT} s")
```

   - In `wrapped_pid` (117-137), accept both trees. Replace the `if root.get("pid") != info.get("shell_pid"): continue` / identity lines (126-129) with:

```python
        # typed before stage 4b: the pane's shell exec'd into the srt line; direct start: the srt line is the wrapper's child
        if root.get("pid") != info.get("shell_pid") and table.get(root.get("pid"), (None, ""))[0] != info.get("shell_pid"):
            continue
        if shell and process_identity(NAME, pane_id, info.get("shell_pid")) != shell:
            return None
```

   - In `session` (184-210), line 203 `argv = process.get("argv") or []` becomes `argv = words(process)`, and right after it add `if starting(argv): return None, None  # the start wrapper reads its rc files: a start in progress, unknown` on two lines.
   - In `quiet` (276-323), replace lines 286-297 (from `procs = info["foreground_processes"]` through the `busy = [...]` expression) with the block below. It keeps the comment and checks of today and adds the starting check and the rule of `herdr_core.quiet`'s rule for a Sandboxed pi or omp role (80743b62, lines 455-461, its variable `walled`): there the srt wrapper is the foreground, and its harness child that runs the kind is the agent too. Here srt is one of the foreground processes (the wrapper's depth-1 child), so a process is exempt when its parent is that srt process and it runs the pane's agent kind (`herdr pane list`'s `agent`). Any other process under srt or under the agent stays busy.

```python
        procs = info["foreground_processes"]
        if any(starting(words(p)) for p in procs):
            raise NotReady(f"pane {pid}: its agent is starting")
        # A job started with & or an agent's background command: anything under the shell that is
        # neither the pane's foreground program nor a helper. A job detached with nohup or setsid
        # leaves this tree, and closing the pane does not stop it either.
        if info.get("shell_pid") not in table:
            raise NotReady(f"pane {pid}: its shell {info.get('shell_pid')} is not running")
        tree = under(info["shell_pid"], table)
        known.add(info["shell_pid"])
        known.update(p for p, _, _ in tree)
        foreground = {p.get("pid") for p in procs}
        # A shut-in pi or omp role (muster/pi.py) under the start wrapper: srt is a foreground process and stays the
        # harness's parent (every wrapper between them execs), so its harness child that runs the pane's agent is the
        # agent too, judged by its state below (herdr_core.quiet's rule).
        walls = {p.get("pid") for p in procs if entry.get("agent") and "srt" in map(program, words(p)[:2])}
        busy = [c for p, depth, c in tree
                if not (depth == 1 and p in foreground)
                and not (table[p][0] in walls and runs(c.split(), entry["agent"]))
                and not helper(c) and not codex_idle_child(p, table)]
```

3. Run the verify, ruff and the whole suite once. Commit, then append and commit the record line (`Stage 4b T3`).

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_start.py tests/test_launch.py`

## Task 4

**The flip: herdr makes every agent's pane with the agent in it, plain and role**

- **Exists because:** until this task, herdr TUI still types its start (`herdr agent start`, and `herdr pane run` for every role), which the design's stage 4 forbids. Claude, codex, pi and omp roles share the same `start_line(argv, env, True)`. Splitting plain from role would make `open_tab`'s shell tab half-used and rewrite the tests' pane ids twice.
- **Model:** sonnet
- **Files:** `engine/muster/multiplexers/herdr.py`, `engine/muster/launcher.py`, `engine/muster/stopping.py`, `engine/muster/multiplexers/__init__.py` (docstring only), `engine/tests/test_herdr_start.py`, `engine/tests/test_launch.py`, `engine/tests/test_role_runs.py`, `engine/tests/test_runs.py`, `engine/tests/test_pipeline_runs.py`, `engine/tests/test_core.py`, `engine/tests/test_herdr_live.py`, and any other test the whole suite shows failing on a typed herdr call.
- **Interfaces taken/given:**
  - Takes `ours`, `labelled`, `wrapper_runs`, `make`, `keep`, `ready`, `START_WAIT` (Task 3), `start_line` (Task 2), and the fake world's `applied`, `starts`, `split_start`, `exit_agent`, `shells`, `walls` and its start modes (Task 1).
  - Gives `herdr.start_agent(name, kind, pane_id, argv, env, clean=False, *, workspace, path, tab, save_pane, shell=None, save_shell=None)`. `pane_id` may be None.
  - Gives `herdr.open_tab(...) -> None`.
  - `take_agent` passes `workspace`, `path`, `tab` and `save_pane` for herdr, and starts on herdr whenever the agent's name is not the run's name.
  - `stopping.close_session` finds a herdr launch's pane by the ownership rule when the record has none yet.
  - Pattern: stage 4 T2 (commit a1258f2b) for herdr-core.

**Steps, test first:**

1. Add to `engine/tests/test_herdr_start.py` (its import line becomes `from muster import multiplexers, stopping, track`):

```python
def start(w, pane=None, path=None):
    """herdr.start_agent for a plain claude in w's checkout; save_pane leaves a mark in w.calls."""
    return herdr.start_agent("run-x", "claude", pane, ["claude", "--settings", "s.json"], ["A=1"],
                             workspace=w.workspace, path=path or w.path, tab="run",
                             save_pane=lambda p: w.calls.append({"saved": p}))


def saved(w):
    return [c["saved"] for c in w.calls if isinstance(c, dict)]


def test_start_makes_one_pane_saves_it_before_any_wait_and_names_the_agent(world):
    start(world)
    [pane] = saved(world)
    [apply] = [c for c in world.calls if isinstance(c, list) and c[:3] == ["herdr", "api", "layout.apply"]]
    mark = world.calls.index({"saved": pane})
    assert world.calls.index(apply) < mark < world.calls.index(renames(world)[0])
    assert herdr.agent("run-x")["pane_id"] == pane and len(world.applied) == 1


def test_a_finished_older_run_of_the_name_in_another_path_is_left_alone(world, tmp_path):
    world.start = "none"
    older = herdr.make(world.workspace, str(tmp_path), "run", "run-x", START)  # its agent exited; its shell stays
    world.start = "ready"
    start(world, pane=older)  # even when a record names it
    assert herdr.pane(older) is not None and older not in saved(world) and len(world.applied) == 2
    assert not [c for c in world.calls if isinstance(c, list) and c[:3] == ["herdr", "pane", "close"]]
    assert herdr.agent("run-x")["pane_id"] == saved(world)[-1]


def test_an_agent_a_person_started_in_the_left_login_shell_makes_the_start_raise(world):
    start(world)
    [pane] = saved(world)
    world.exit_agent(pane)
    world.live_agent(pane, world.workspace, None, world.path)
    with pytest.raises(core.CommandError, match="already runs claude"):
        start(world, pane=pane)
    assert len(world.applied) == 1 and len(renames(world)) == 1 and herdr.agent(pane)["name"] is None


def test_an_agent_that_exited_at_start_is_closed_and_made_again(world):
    world.start = "none"
    with pytest.raises(core.CommandError, match="exited at start"):
        start(world)
    [old] = saved(world)
    world.start = "ready"
    start(world, pane=old)
    assert herdr.pane(old) is None and len(world.applied) == 2 and herdr.agent("run-x")["pane_id"] == saved(world)[-1]


def test_a_recovery_renames_an_agent_herdr_named_itself(world):
    pane = made(world)  # a crash after layout.apply, before the rename
    world.agents[pane]["name"] = "claude"
    start(world, pane=pane)
    assert herdr.agent("run-x")["pane_id"] == pane and len(world.applied) == 1


def test_a_stop_before_the_pane_was_saved_finds_the_launchs_pane(world):
    pane = made(world)  # layout.apply ran; the record holds no pane yet
    rec = {"multiplexer": "herdr", "kind": "claude", "name": "run-x", "path": world.path,
           "workspace": world.workspace, "pane": None}
    with pytest.raises(RuntimeError, match="cannot be confirmed"):  # before: it returned and the agent ran on
        stopping.close_session(rec)
    assert herdr.pane(pane) is not None
```

   The last test traces: `labelled` finds the pane, `same_session` has no saved identity, so `close_session` raises "original session identity cannot be confirmed; inspect and close the original session, then Retry stop" instead of returning with the agent still running.

2. Rewrite the tests that assert today's typed start (every line `grep -n "agent\", \"start\|tab\", \"create\|pane\", \"run\|--kind" engine/tests/*.py` finds in these files). The replacements, by kind of assertion:
   - A `["herdr", "tab", "create"]` or `["herdr", "agent", "start"]` call count becomes the count of `["herdr", "api", "layout.apply"]` calls: `herdr_calls(world, "api", "layout.apply")` in `tests/test_launch.py`.
   - A start's argv is `starts(calls)` (the argv each `layout.apply` gave its pane), and `split_start(start)` is its `(pairs, agent argv)`. `start.index("--settings")` and the like work on it unchanged. The old tail `c[c.index("--") + 1:]` was the agent's argv without its program word: it becomes `split_start(c)[1][1:]`.
   - A `start.index("--kind")` assert is dropped: the kind is no longer an argument. Where the kind matters, assert the program word: `split_start(start)[1][0].rsplit("/", 1)[-1] == kind`.
   - `starts` and `split_start` come from `tests.fake_herdr`. A local name `starts` is renamed `made`.
   - **`tests/test_launch.py`** (import line 22 becomes `from tests.fake_herdr import World, split_start, starts`):
     - 101-103: the allowed herdr verbs are `("worktree", "list"), ("worktree", "create"), ("worktree", "open"), ("api", "layout.apply"), ("pane", "get"), ("pane", "list"), ("pane", "process-info"), ("agent", "get"), ("agent", "rename")`. 105: `[start], [submit] = herdr_calls(world, "api", "layout.apply"), inbox_calls(world)`.
     - 125-126: `[start] = starts(world.calls)` and `tail = split_start(start)[1][1:]`; 127-129 stay. 133 becomes `[apply] = herdr_calls(world, "api", "layout.apply")` then `assert world.calls.index(apply) < world.calls.index(prompt)`.
     - 143 is deleted (no tab). 144: `assert saved_before(world, herdr_calls(world, "api", "layout.apply")[0])["step"] == "agent"`. Add `assert saved_before(world, herdr_calls(world, "agent", "rename")[0])["pane"] == last(world)["pane"]`: the pane is saved before the wait.
     - Delete `test_a_start_that_times_out_with_claude_idle_still_proceeds_once` (163-167): no herdr start timeout exists any more.
     - 187: `len(herdr_calls(world, "api", "layout.apply")) == 1`.
     - 250: `BOUNDARIES = [("herdr", "worktree", "create"), ("herdr", "api", "layout.apply"), ("herdr", "agent", "rename"), ("inbox", "start")]`. 276: `assert len(world.agents) == 1 and len(herdr_calls(world, "api", "layout.apply")) == 1`. Delete 278-279 (the empty tab corner is gone): a crash after `layout.apply` and before the save finds the pane by the ownership rule.
     - 358, 463, 470: `herdr_calls(world, "api", "layout.apply") == []`. 372, 403, 574, 649: `herdr_calls(world, "agent", "start")` becomes `herdr_calls(world, "api", "layout.apply")`. 393: `assert herdr_calls(world, "api", "layout.apply") == []` (one check for both).
     - 406-418: rename the test `test_each_kind_starts_its_own_command_line_with_its_env_pairs`. Its body after `adapter = core.adapter(kind)`: `[start] = starts(world.calls)`, then `assert split_start(start) == (["GH_TOKEN=", *kind_env(rec)], adapter.command("opus", HOOK, rec["settings"], cwd=rec["path"]))`, then `assert last(world)["kind"] == kind`. Lines 414, 416 and 417 are dropped.
     - 428-429: `[start] = starts(world.calls)` and `assert split_start(start)[1][0].rsplit("/", 1)[-1] == "claude"`.
     - 481: `assert json.loads(herdr_calls(world, "api", "layout.apply")[0][3])["root"]["cwd"] == elsewhere`.
     - 493: `len(herdr_calls(world, "api", "layout.apply")) == 2`.
     - 585-592 (`test_close_tab_…`): line 587 makes the pane with `herdr.make(world.worktrees[path]["workspace"], path, "l", "run-x", ["/bin/zsh", "-l"])`. The rest stays. That argv is no start line, so the fake world asserts no kind's word in it.
   - **`tests/test_role_runs.py`** (line 29 `from tests import stored` becomes `from tests import fake_herdr, stored`; delete `import shlex`, whose only use was line 870):
     - 105: `[start] = fake_herdr.starts(machine["calls"])`. 106-114 stay. 115-119 become:

```python
    # The role's claude starts under the wrapper with env -i and clean_env's names, then the pairs: nothing is typed.
    assert start[2] == f"{multiplexers.clean_env(())} {multiplexers.AFTER}"
    assert fake_herdr.split_start(start)[0] == env
```

     - 554-555: `[start] = fake_herdr.starts(machine["calls"])`; the `--kind` line 555 is dropped. 566-567 become `assert start[2] == f"{multiplexers.clean_env(())} {multiplexers.AFTER}"` and `assert fake_herdr.split_start(start)[0] == run["launch"]["env"]  # the pairs reach the clean pane`.
     - 610: `assert not fake_herdr.starts(machine["calls"])`.
     - Delete `test_a_clean_shell_that_never_starts_fails_the_start` (504-513), `herdr_with` (516-521), `test_a_clean_start_types_nothing_into_a_pane_whose_claude_is_already_booting` (524-527), `test_herdr_starts_the_kind_itself_and_refuses_a_wrapper` (530-534) and `test_a_clean_start_refuses_a_pane_herdr_cannot_describe` (537-542). Put this in their place:

```python
def herdr_world(tmp_path, monkeypatch, kind="claude"):
    """A fake herdr world with one checkout and its workspace, for one adapter call (tests/fake_herdr.py)."""
    world = fake_herdr.World(tmp_path)
    world.kind = kind
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300: world.handle(argv))
    world.path, _ = world.worktree(tmp_path / "clone", "fix/x")
    world.workspace = world.worktrees[world.path]["workspace"]
    return world


def herdr_start(world, argv, pane=None, **options):
    """herdr.start_agent for a role (clean) in world's checkout; save_pane and save_shell leave a mark in world.calls."""
    return herdr.start_agent("run-x", world.kind, pane, argv, ["A=1"], clean=True, workspace=world.workspace,
                             path=world.path, tab="run", save_pane=lambda p: world.calls.append({"pane": p}),
                             **{"save_shell": lambda proof: world.calls.append({"shell": proof}), **options})


def test_a_recorded_role_pane_whose_claude_is_already_booting_gets_no_new_pane_and_is_named(tmp_path, monkeypatch):
    world = herdr_world(tmp_path, monkeypatch)
    argv = ["claude", "--settings", "s.json"]
    pane = herdr.make(world.workspace, world.path, "run", "run-x", multiplexers.start_line(argv, ["A=1"], True))
    world.calls.clear()  # a crash after layout.apply: herdr shows the agent, not named yet
    herdr_start(world, argv, pane)
    assert not fake_herdr.starts(world.calls) and {"pane": pane} in world.calls
    assert herdr.agent("run-x")["pane_id"] == pane


def test_a_recorded_role_pane_that_runs_another_program_raises_and_makes_no_pane(tmp_path, monkeypatch):
    world = herdr_world(tmp_path, monkeypatch)
    world.start = "none"
    pane = herdr.make(world.workspace, world.path, "run", "run-x", ["/bin/zsh", "-l"])
    world.exited.discard(pane)
    world.programs[pane] = ["vim", "notes"]  # a person's program in the launch's pane
    world.calls.clear()
    with pytest.raises(core.CommandError, match="already runs vim"):
        herdr_start(world, ["claude", "--settings", "s.json"], pane)
    assert not fake_herdr.starts(world.calls) and not [c for c in world.calls if isinstance(c, dict)]
```

     - Replace the three wrapped tests (813-912: `test_herdr_starts_proved_wrapped_role_only_from_its_shell`, `test_herdr_wrapped_start_rechecks_shell_after_saving_proof`, `test_herdr_wrapped_start_does_not_retry_ambiguous_saved_shell`) with the code below. They use the fake world's wrapped tree (Task 1), not stubs of `result`, `processes` and `pane run`; `track.start_time` comes from the world's `ps -o lstart=`.

```python
def wrapped_argv(tmp_path, kind):
    """A pi or omp role's srt line (muster/pi.py, muster/omp.py): omp runs under srt's sh wrapper."""
    child = [kind] if kind == "pi" else ["/bin/sh", "-c", multiplexers.SH_WRAPPER, kind]
    return ["srt", "--settings", str(tmp_path / "settings.srt.json"), "--", *child, "-e", "/m/pi_events.ts",
            "--model", "provider/model"]


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_herdr_starts_a_wrapped_role_in_one_made_pane_and_saves_its_wrapper_before_any_wait(tmp_path, monkeypatch,
                                                                                         kind):
    world = herdr_world(tmp_path, monkeypatch, kind)
    argv = wrapped_argv(tmp_path, kind)
    identity = herdr_start(world, argv)
    assert fake_herdr.starts(world.calls) == [multiplexers.start_line(argv, ["A=1"], True)]
    [pane] = [c["pane"] for c in world.calls if isinstance(c, dict) and "pane" in c]
    [proof] = [c["shell"] for c in world.calls if isinstance(c, dict) and "shell" in c]
    shell = world.shells[pane]
    assert proof == {"multiplexer": "herdr", "pane": pane, "pid": shell, "started": f"start-{shell}"}
    first_get = next(i for i, c in enumerate(world.calls) if isinstance(c, list) and c[:3] == ["herdr", "agent", "get"])
    assert world.calls.index({"shell": proof}) < first_get  # saved before any wait on the agent
    assert identity["pid"] == world.agent_pids[pane] and herdr.agent("run-x")["pane_id"] == pane


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_herdr_keeps_a_wrapped_role_pane_only_with_its_saved_wrapper(tmp_path, monkeypatch, kind):
    world = herdr_world(tmp_path, monkeypatch, kind)
    argv = wrapped_argv(tmp_path, kind)
    world.crash_after = lambda a: a[:3] == ["herdr", "api", "layout.apply"]
    with pytest.raises(KeyboardInterrupt):  # killed after layout.apply, before the pane and its wrapper were saved
        herdr_start(world, argv)
    pane = herdr.labelled(world.workspace, "run-x", world.path)
    with pytest.raises(core.CommandError, match="cannot prove the role's wrapper"):
        herdr_start(world, argv)  # found again, but with no saved wrapper it is never proved
    proof = multiplexers.process_identity("herdr", pane, world.shells[pane])
    with pytest.raises(core.CommandError, match="cannot prove the role's wrapper"):
        herdr_start(world, argv, pane, shell={**proof, "started": "replacement"})
    herdr_start(world, argv, pane, shell=proof)
    assert len(fake_herdr.starts(world.calls)) == 1 and herdr.agent("run-x")["pane_id"] == pane


def test_herdr_wrapped_start_gives_up_when_no_agent_shows_and_makes_one_pane(tmp_path, monkeypatch):
    world = herdr_world(tmp_path, monkeypatch, "pi")
    world.start = "never"
    with pytest.raises(core.CommandError, match="did not become ready"):
        herdr_start(world, wrapped_argv(tmp_path, "pi"))
    assert len(fake_herdr.starts(world.calls)) == 1
```

   - **`tests/test_runs.py`** (import line 36 becomes `from tests.fake_herdr import World, split_start, starts`):
     - 484 and 499: `start = starts(machine["calls"])[0]`.
     - 511-512: `made = starts(machine["calls"])` and `assert [split_start(c)[1][0].rsplit("/", 1)[-1] for c in made] == ["codex", "claude"]`.
     - 521: `first, second = [split_start(c)[1][1:] for c in starts(machine["calls"])]`.
     - 571: `[start] = starts(calls)`. 578 becomes `[apply] = [c for c in calls if c[:3] == ["herdr", "api", "layout.apply"]]` then `assert calls.index(apply) < calls.index(submit)`.
     - 735: the crash happens at `["herdr", "api", "layout.apply"]`.
     - 780: `assert len(starts(machine["calls"])) == 1`.
     - Pane ids such as `w1:p2` stay the same: `layout.apply` takes the id `tab create` took.
   - **`tests/test_pipeline_runs.py`** (add `from tests.fake_herdr import starts` after `from tests import steps, stored`):
     - 40-41: `tabs` returns `[c for c in machine["calls"] if c[:3] == ["herdr", "api", "layout.apply"]]`.
     - 163: `len(tabs(machine)) == 2`: the pane whose agent exited at start is closed and made again.
     - 430-431: `made = starts(machine["calls"])` and `assert [c[c.index("-m") + 1] for c in made] == ["gpt-small", "gpt-mid"]`.
   - **`tests/test_core.py`** (import line 20 becomes `from tests.fake_herdr import World, starts`): 433 and 453 become `assert not starts(calls)`.
   - **Re-traced with the fake world's start modes (Task 1), none of these needs a change:** `tests/test_launch.py:170-175` (`"none"`: the agent exits at start, `ready` raises "exited at start", and `take_agent` finds no agent: "Claude did not start", kind `start`); `tests/test_runs.py:675-685` (`"none"`, then `recover`: the recorded pane is ours, `keep` says "remake", it is closed and made again with the refreshed env pairs, and its agent is named); `tests/test_pipeline_runs.py:222-234` and `500-520` and `tests/test_role_launch_state.py:47-51` (`"timeout"` is an exited start: the launch fails at the agent step, and what follows needs no second start or runs on tmux). `tests/test_pipeline_runs.py:152-164` changes only on line 163 (above).

3. Run the verify and see these tests fail.

4. In `engine/muster/multiplexers/herdr.py`:
   - Delete `CLEAN_SHELL`, `SHELL_WAIT`, `foreground()` and `empty_shell()`.
   - In the same step as the `start_wrapped` and `start_agent` replacement below, which removes their last uses (lines 163 and 230), delete `import shlex` and remove `clean_env` from the `from . import (...)` list, and add `start_line` to it. The list becomes `AFTER, QUIET, READY, SHELLS, Blocked, NotReady, codex_idle_child, helper, process_identity, processes, program, runs, start_line, starting, under, wrapped`. Ruff must be green when the step ends.
   - The module docstring's first line becomes `"""herdr: muster's runs in herdr (>= 0.9.5): a trusted worktree, a tab made with the agent in it (nothing typed), then the brief.`
   - Replace `open_tab` (75-81) with:

```python
def open_tab(workspace, path, label, env, title):
    """No pane is made here (stage 4b): start_agent makes the agent's pane with the agent as its own program, so no line is
    typed, and the launch records the pane it made. Returns None. workspace, path, label, env, title: unused."""
    return None
```

   - Replace `start_wrapped` (151-181) and `start_agent` (213-236) with:

```python
def start_wrapped(name, kind, pane_id, argv, path, shell, save_shell, made):
    """A pi or omp role's pane: its own process is the start wrapper (herdr's shell_pid). A pane made now saves the
    wrapper's identity at once, before any wait. A kept one must still have the saved one, so a pane kept with none
    saved (a crash between layout.apply and that save) raises: close it, then recover. Then wait for the srt line, the
    wrapper's child, and its agent child (wrapped_pid), prove them with the ownership rule (ours, wrapper_runs) and
    name the agent. Returns the agent child's identity."""
    now = None
    for _ in range(20):  # herdr may need a moment to show a new pane's process
        info = result("pane", "process-info", "--pane", pane_id)["process_info"]
        now = process_identity(NAME, pane_id, info.get("shell_pid"))
        if now:
            break
        sleep(0.5)
    if made and now and save_shell:
        shell = now
        save_shell(shell)
    elif not shell or now != shell:
        raise core.CommandError(f"herdr: cannot prove the role's wrapper in {pane_id} is the one this launch made; "
                                "close it, then recover")
    deadline = clock() + START_WAIT
    while clock() < deadline:
        current = agent(pane_id)
        pid = wrapped_pid(pane_id, argv, kind, path, shell)
        if current and pid:
            identity = process_identity(NAME, pane_id, pid)
            elsewhere = agent(name)
            if (not identity or current.get("agent") != kind or not ours(pane_id, name, path)
                    or not wrapper_runs(pane_id) or elsewhere and elsewhere.get("pane_id") != pane_id):
                raise core.CommandError("herdr: cannot prove wrapped role ownership")
            if current.get("agent_status") in READY or current.get("agent_status") == "blocked":
                if current.get("name") != name:
                    core.run(["herdr", "agent", "rename", pane_id, name])
                if process_identity(NAME, pane_id, wrapped_pid(pane_id, argv, kind, path, shell)) != identity:
                    raise core.CommandError("herdr: wrapped role changed during startup")
                return identity
        sleep(0.5)
    raise core.CommandError("herdr: wrapped role did not become ready")


def start_agent(name, kind, pane_id, argv, env, clean=False, *, workspace, path, tab, save_pane, shell=None,
                save_shell=None):
    """Make the agent's pane with the agent as its own program: one layout.apply of start_line(argv, env, clean), a new
    tab labelled tab whose one pane is labelled name (make). Nothing is typed. save_pane(pane) runs before any wait.
    A pane of this launch by the ownership rule (pane_id, or the one labelled name in path after a crash before that
    save) is kept and waited on, or closed and made again, by keep's rules; a pane that is not this launch's is left
    alone. Then wait until herdr finds the agent ready or at a dialog and name it (ready). A pi or omp role (its srt
    line) also proves its wrapper and agent child (start_wrapped)."""
    if pane_id and not ours(pane_id, name, path):
        pane_id = None  # another launch's pane (another path, another label): left alone, a new one is made
    pane_id = pane_id or labelled(workspace, name, path)
    if pane_id and keep(pane_id, kind) == "remake":
        close_tab(pane_id)
        pane_id = None
    made = not pane_id
    if made:
        pane_id = make(workspace, path, tab, name, start_line(argv, env, clean))
    save_pane(pane_id)
    if (clean and kind in ("pi", "omp") and program(argv[0]) == "srt" and argv[1:2] == ["--settings"]
            and argv[3:4] == ["--"] and argv[4:] and wrapped(argv[4:], kind)):
        return start_wrapped(name, kind, pane_id, argv, path, shell, save_shell, made)
    ready(name, kind, pane_id, path)
```

5. In `engine/muster/launcher.py`:
   - Lines 48-53 (the comment that begins `# Herdr 0.9.3 (docs agent-automation.mdx) launches an agent in two phases.` and ends `# without a person's --resend.`) become:

```python
# A launch starts its agent with no task, confirms it ready or at a dialog, then sends the first prompt (by its inbox
# for claude, pi and omp; `agent prompt --wait` for codex on herdr; tmux passes it as the start argument). herdr and
# herdr-core make the agent's pane with the agent as its program and wait there (start_agent): nothing is typed. A
# timeout or agent_prompt_stalled does not prove nothing arrived (herdr's agent-automation.mdx): the evidence is read
# before anything is sent again, and an unknown is never resent without a person's --resend.
```

   - In `take_agent`, line 687 becomes `started = agent is None or agent.get("startup_dialog", False) or (multiplexer.NAME == "herdr" and agent.get("name") != rec["name"])  # herdr names its agent in start_agent's wait, whatever name it had; start_agent keeps or refuses the pane by the ownership rule`.
   - After the herdr-core `options.update` (707-708), add:

```python
        if multiplexer.NAME == "herdr":  # its start makes the pane with the agent and records it before any wait
            def save_pane(pane):
                rec["pane"] = pane
                save(rec)
            options.update(workspace=rec["workspace"], path=rec["path"], tab=rec["tab"], save_pane=save_pane)
```

   - The wrapped `options.update` (713) becomes `options.update(shell=rec.get("role_shell"), save_shell=save_shell)`.
   - In `take_pane`, the comment at 537-538 becomes `# ponytail: a crash between this create and the save below leaves one empty shell tab behind (none on herdr-core and herdr: open_tab makes no pane there, start_agent does).`

6. In `engine/muster/stopping.py`, `close_session` (194-198): replace its early return `if not rec.get("pane"): return` (lines 197-198) with:

```python
    if not rec.get("pane") and multiplexers.of(rec).NAME == "herdr" and rec.get("workspace") and rec.get("name") \
            and rec.get("path"):
        # herdr makes the pane with the agent and saves it just after: a Stop in between finds it by the ownership rule
        rec = {**rec, "pane": multiplexers.of(rec).labelled(rec["workspace"], rec["name"], rec["path"])}
    if not rec.get("pane"):
        return
```

7. In `engine/muster/multiplexers/__init__.py`'s docstring:
   - Line 17's open_tab entry ends: `herdr-core and herdr make none: their start_agent makes the terminal with the agent.`
   - Line 28's start_agent entry ends: `herdr-core takes workspace and path too, and herdr workspace, path, tab and save_pane, and each makes the terminal with the agent as its program, typing nothing.`

8. In `engine/tests/test_herdr_live.py` (`test_interactive_launch`, role branch), so the flipped `start_agent` never closes the workspace's only pane (its root shell, which is no pane of this launch):
   - Line 208: `pane=pane` in `record.update(...)` becomes `pane=None`.
   - After line 217 (`launcher.take_agent(record, save, hook, role_pairs)`), add `pane = record["pane"]  # the pane start_agent made with the agent`; lines 231-289 then read the agent's pane.
   - Line 225: `"--pane", pane` becomes `"--pane", record.get("pane") or pane`.

9. Run the verify, ruff, `bash scripts/test-engine.sh` (the whole suite, once) and `bash hooks/glossary.test.sh`. Commit, then append and commit the record line (`Stage 4b T4`).

**Verify:** `bash scripts/test-engine.sh tests/test_launch.py tests/test_role_runs.py tests/test_runs.py tests/test_pipeline_runs.py tests/test_core.py tests/test_herdr_start.py`

## Task 5

**The coordinate skill starts an agent in the analysis terminal without typing**

- **Exists because:** stage 4's record says the coordinate skill still types an agent into the plain analysis shell of `muster open` with `hc send`. In `engine/skills/coordinate/SKILL.md` (section `## Analysis workspace (no pull request)`, lines 125-131), the Herdr app branch says: type the agent's command line into it with `hc send --json -- <pane> "claude"`. The design forbids a typed start. The same step says "On herdr, start it the way you always have": herdr TUI's native command for that is `herdr agent start <name> --kind claude --pane <pane>` (`multiplexers/herdr.md`), and no herdr command starts a program directly in a pane (`layout.apply` has no CLI command). That sentence is left as it is. Orca and tmux already use `muster analysis-start`; Orca cannot start directly and is left as it is.
- **Model:** sonnet
- **Files:** `engine/skills/coordinate/SKILL.md` (the source), `skills/coordinate/SKILL.md` (its copy; `bash hooks/standards.test.sh` holds them equal).
- **Interfaces taken/given:** takes `herdr_core.open_workspace`'s record (`workspace` = the folder, `pane` = `terminal` = the hc terminal's name, label `muster.path=<workspace>`) and the wrapper argv of `multiplexers.start_line` (Task 2). Flags checked against help text on 2026-12-20: `hc run [--name N] [--cwd DIR] [--label K=V]... [--bg] [--no-parent] [--outlive-parent] [--keep] [--json] [ARGV]...`, `hc kill [--json] <terminal>`, `hc rm [--json] <terminal>`, `hc get [--json] <terminal>`, `hc label <terminal> <K=V>...`. Pattern: `herdr_core.create` (`hc run --bg --no-parent --outlive-parent --keep --name … --cwd … --label muster.path=… --json -- <argv>`, then `hc label <name> herdr.space=<id>`) and `end_step` (`hc kill`, then `hc rm`).

**Steps, test first:**

1. Run the verify and see it fail (the typed line is there).
2. In `engine/skills/coordinate/SKILL.md`, replace lines 129-131 (from the words "On herdr-core the record has" through the words "The record" at the end of line 131, after the typed `hc send` line) with the text below. Its last words, "The record", run on into line 132 ("lets cleanup close the workspace after 30 minutes …") as before:

````markdown
On herdr-core the record has `"multiplexer": "herdr-core"`. Its `pane` is the hc terminal's name and its `workspace` the
folder. Never type into it. Replace its shell with a terminal of the same name, label and space whose own program is the
agent, under the Herdr app's wrapper, which leaves a login shell when the agent exits:

```bash
space=$(hc get <pane> --json | python3 -c 'import json,sys; print((json.load(sys.stdin).get("labels") or {}).get("herdr.space", ""))')
hc kill <pane> --json && hc rm <pane> --json
hc run --bg --no-parent --outlive-parent --keep --name <pane> --cwd <workspace> --label muster.path=<workspace> --json -- /bin/zsh -lic '"$@"; exec "$0" -li' /bin/zsh claude
[ -z "$space" ] || hc label <pane> "herdr.space=$space" --json
```

If a command fails, tell the human what it said; never run the start again on a guess. The record
````

3. Copy the source again: `cp engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`.
4. Run the verify. Commit, then append and commit the record line (`Stage 4b T5`).

**Verify:** `bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh && ! grep -qF 'hc send --json -- <pane> "claude"' engine/skills/coordinate/SKILL.md skills/coordinate/SKILL.md`

## Task 6

**Manuals: herdr TUI types no start line either**

- **Exists because:** `engine/AGENTS.md` still says "herdr TUI keeps `herdr agent start`", and `docs/muster/architecture.md` says only herdr-core types nothing. An agent reading them would rebuild or defend the typed start.
- **Model:** sonnet
- **Files:** `engine/AGENTS.md`, `docs/muster/architecture.md`.
- **Interfaces taken/given:** describes Tasks 1-5. Its live proof command is the file Task 7 writes. Pattern: stage 4 T4 (commit a125376a).

**Steps, test first:**

1. Run the verify and see it fail (`layout.apply` is not in `engine/AGENTS.md`).
2. In `engine/AGENTS.md`:
   - Rename the heading `## Herdr app start` to `## Herdr start (the Herdr app and herdr TUI)`.
   - In its paragraph, change `(`start_line` in `muster/multiplexers/herdr_core.py`)` to `(`start_line` in `muster/multiplexers/__init__.py`, shared by both adapters)`.
   - Replace this whole sentence, exactly as it stands:

     > Orca keeps its typed `exec env …` start line and herdr TUI keeps `herdr agent start` (design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, Open question 3).

     with:

     > Orca keeps its typed `exec env …` start line (design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, Open question 3).

   - The paragraph ends with the next sentence, `Live proof: `HC_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_core_live.py -n 0`.` After that paragraph (a blank line, then this one), add:

```markdown
herdr TUI types no start line either (stage 4b). `start_agent` in `muster/multiplexers/herdr.py` sends one `layout.apply` request on herdr's socket (`api`: no herdr command sends it; the socket is the key `socket` of `herdr status server --json`, read through `core.run`, so it is the session every other herdr command reaches): a new tab labelled with the record's tab, whose one pane, labelled with the run's name, runs `start_line(argv, env, clean)`. The pane is saved before any wait; when `layout.apply`'s answer is lost, `make` looks for the pane for 5 s before the error stands. One ownership rule decides what is this launch's: a pane is ours only when its label is the run's name and its cwd is the launch's path, and an agent in it is adopted only while the pane's own process is still the start wrapper. herdr finds the agent by itself; `herdr agent rename <pane> <name>` names it once it is ready or at a dialog, whatever name herdr gave it first, and a recovery starts again whenever the agent's name is not the run's name. `open_tab` makes no pane on herdr. A pane of the launch (its record's, or the one the ownership rule finds after a crash before the save) that runs the agent under the wrapper or the starting wrapper is waited on; one at its own shell with nothing under it is closed and made again; a shell with work in it, an agent the wrapper no longer runs (a person's own, in the login shell left after the run's agent exited) or anything else raises. A pane of that label in another path (an older run of the same name) is left alone. A Stop before the save finds the pane by the same rule (`stopping.close_session`). A pi or omp role saves its wrapper's identity (`role_shell`) as soon as its pane is made, and its srt line is the wrapper's child (`wrapped_pid` takes that and the older exec'd shell; `quiet` takes the agent under srt, as `herdr_core.quiet` does); a pane kept with no saved identity raises: close it, then recover. The env pairs are in the pane's argv (visible in `ps`) and do not stay in the shell left after the agent exits. `multiplexers/herdr.md` keeps `herdr agent start`: it is the skills' own start in the person's pane, not an engine start. Live proof: `HERDR_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_direct_live.py -n 0`.
```

3. In `docs/muster/architecture.md` line 12, change `(on herdr-core the terminal is made with the agent as its program, so nothing is typed)` to `(on herdr-core and herdr TUI the terminal is made with the agent as its program, so nothing is typed)`.
4. Commit, then append and commit the record line (`Stage 4b T6`).

**Verify:** `bash hooks/glossary.test.sh engine/AGENTS.md docs/muster/architecture.md && grep -q "layout.apply" engine/AGENTS.md && grep -q "herdr-core and herdr TUI" docs/muster/architecture.md && ! grep -q "herdr TUI keeps" engine/AGENTS.md`

## Task 7

**Live proof in a real, isolated herdr session**

- **Exists because:** each answer the code relies on was never tried live:
  - herdr finds an agent that runs under the zsh wrapper, and what name it gives it before the rename;
  - `herdr agent rename` names it at Claude's trust dialog;
  - `shell_pid` is the wrapper, the agent is its child, and `pane list`'s `cwd` is the launch's path (the ownership rule reads it);
  - a login shell stays after the agent exits, and a second start makes a new pane;
  - a 60 KB argument passes;
  - the environment equals herdr's typed lines;
  - pi and omp roles start through `launcher.take_agent`;
  - whether herdr keeps a `layout.apply` pane's env pairs or argv on disk, and whether a stop and start of the session runs the pane's command again.
  The design's Open question 3 needs that record before herdr TUI's answer can change.
- **Model:** sonnet
- **Files:** `engine/tests/live_helpers.py` (new `herdr_session`), new `engine/tests/test_herdr_direct_live.py`, new `engine/tests/contract/launch/herdr-direct.md`. `tests/test_herdr_live.py` is not changed here: the pi/omp role case builds its own role launch, copied from it.
- **Interfaces taken/given:**
  - Takes `herdr.start_agent`, `make`, `labelled`, `own_shell`, `agent`, `pane`, `socket_path`, `open_workspace` and `REAL_API` (Tasks 1-4), `STAND_IN`, `LIVE_PAIRS`, `payload`, `saved` and `until` from `tests/test_herdr_core_live.py`, and `role_process_proof` from `tests/test_herdr_live.py`.
  - Gives the result file that Task 8 greps.
  - Pattern: `tests/test_herdr_core_live.py` (stage 4 T5) and `tests/test_herdr_live.py` (`named_run`, the role branch).
- **Isolation (exact; the human said yes to this shape only):** see "What every task must know". Never run bare `herdr`, never start, stop or touch the default session, and never accept a Claude trust dialog. The scratch checkout is untrusted, so Claude stays `blocked` at its dialog, and the assertions hold there. If an isolation check fails, the helper ends the session at once and fails the test. The one stop and start of a session in this task is of the test's own named session, with the helper's own start line.

**Steps, test first:**

1. In `engine/tests/live_helpers.py`, add `import secrets`, `import subprocess` and `from pathlib import Path` in isort order, and this helper:

```python
@contextmanager
def herdr_session(scratch):
    """An isolated named herdr session, started the one way the human approved (2026-12-20): the TUI client in a private
    tmux server. Every herdr command carries `--session <name>`, with no HERDR_ name in its environment, so it never
    reaches the session the test runs in or the default one. Yields (name, run, restart): run(*args) runs
    `herdr --session <name> <args>`; restart() stops this session and starts it again with the same line, to see what
    herdr restores. Ends the session and fails at once when the default session's line changed or the new session has
    other than one workspace. No count of claude processes is compared: another session on this machine may start one."""
    name, tmux = f"muster-live-{secrets.token_hex(4)}", f"muster-live-{secrets.token_hex(4)}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_")}
    folder = f"{Path.home() / '.config' / 'herdr' / 'sessions' / name}/"

    def run(*args, check=True, timeout=150):
        return subprocess.run(["herdr", "--session", name, *args], env=env, capture_output=True, text=True,
                              timeout=timeout, check=check)

    def default():
        listed = subprocess.run(["herdr", "session", "list"], env=env, capture_output=True, text=True, timeout=15).stdout
        return [line for line in listed.splitlines() if "default" in line]

    def running():
        return "status: running" in run("status", "server", check=False, timeout=5).stdout

    def start():
        subprocess.run(["tmux", "-L", tmux, "-f", "/dev/null", "new-session", "-d", "-x", "200", "-y", "50", "-c",
                        str(scratch), f"env -u HERDR_ENV herdr --session {name}"], env=env, check=True, timeout=15)
        for _ in range(100):
            if running():
                return
            time.sleep(0.1)
        pytest.fail("the named herdr session did not start")

    def restart():
        subprocess.run(["herdr", "session", "stop", name], env=env, capture_output=True, timeout=30)
        for _ in range(100):
            if not running():
                break
            time.sleep(0.1)
        subprocess.run(["tmux", "-L", tmux, "kill-server"], env=env, capture_output=True, timeout=30)
        start()

    if folder not in run("status", check=False, timeout=15).stdout:
        pytest.fail(f"herdr --session {name} status names no socket under {folder}")
    before = default()
    try:
        start()
        spaces = json.loads(run("workspace", "list").stdout)["result"]["workspaces"]
        if default() != before or len(spaces) != 1:
            pytest.fail("the herdr session is not isolated; it was ended at once")
        yield name, run, restart
    finally:
        for argv in (["herdr", "session", "stop", name], ["herdr", "session", "delete", name],
                     ["tmux", "-L", tmux, "kill-server"]):
            subprocess.run(argv, env=env, capture_output=True, timeout=30)
```

2. Write `engine/tests/test_herdr_direct_live.py`, gated by `HERDR_LIVE=1` (the existing herdr live gate). Its head, its fixture and its pi/omp role case are below, in full. The import list covers the cases described after it; drop any one a case does not use (ruff).

```python
"""herdr TUI's direct start (stage 4b), live in an isolated named session: the agent's pane is made with the agent in
it, and nothing is typed (HERDR_LIVE=1)."""
import hashlib
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from muster import core, launcher, multiplexers, stopping
from muster.multiplexers import clean_env, herdr
from muster.multiplexers.herdr import api as REAL_API
from tests.live_helpers import herdr_session, stage_credentials
from tests.test_herdr_core_live import LIVE_PAIRS, STAND_IN, payload, saved, until
from tests.test_herdr_live import role_process_proof

pytestmark = pytest.mark.skipif(os.environ.get("HERDR_LIVE") != "1", reason="set HERDR_LIVE=1")
TYPED = (["herdr", "pane", "run"], ["herdr", "agent", "start"], ["herdr", "pane", "send-text"],
         ["herdr", "agent", "prompt"])
REAL_RUN = core.run  # kept before the fixture points core.run at the session


@pytest.fixture
def session(tmp_path, monkeypatch):
    """A clone with a linked checkout, an isolated herdr session, and core.run, api, clock and sleep pointed at that
    session. Yields (clone, checkout, workspace, name, run, restart)."""
    clone, checkout = tmp_path / "clone", tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "commit", "-q", "--allow-empty", "-m", "first"], check=True)
    subprocess.run(["git", "-C", str(clone), "worktree", "add", "-q", "-b", "fix/live", str(checkout)], check=True)
    with herdr_session(tmp_path) as (name, run, restart):
        def routed(argv, env=None, timeout=300):
            """A herdr argv goes to this session and returns herdr's stdout; any other argv (ps, git) to the real core.run."""
            if argv[0] != "herdr":
                return REAL_RUN(argv, env=env, timeout=timeout)
            if any(argv[:len(typed)] == typed for typed in TYPED):
                pytest.fail(f"typed into a pane: {' '.join(argv[:3])}")
            done = run(*argv[1:], check=False, timeout=timeout)
            if done.returncode:
                raise core.CommandError(f"{' '.join(argv[:3])}: exit {done.returncode}\n{done.stderr}")
            return done.stdout

        monkeypatch.setattr(core, "run", routed)
        monkeypatch.setattr(herdr, "api", REAL_API)
        monkeypatch.setattr(herdr, "clock", time.time)
        monkeypatch.setattr(herdr, "sleep", time.sleep)
        assert herdr.socket_path().startswith(f"{Path.home() / '.config' / 'herdr' / 'sessions' / name}/")
        workspace = herdr.open_workspace(str(checkout), "live")["workspace"]
        yield clone, checkout, workspace, name, run, restart


@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_a_pi_or_omp_role_starts_directly_through_the_launcher(session, tmp_path, monkeypatch, request, kind):
    """The role setup of tests/test_herdr_live.py::test_interactive_launch, copied (its lines 98-113 for the model,
    home, card, hook and homes, 138-155 for the role, 205-214 for the record and save, 216-222 for the two starts), with
    no pane in the record: start_agent makes it."""
    from muster import adhoc, config, pi, roles, runs
    from tests.test_kinds_live import PROVIDER_HOSTS

    model = os.environ.get(f"KINDS_LIVE_MODEL_{kind.upper()}")
    if not model or "/" not in model or not shutil.which("srt"):
        pytest.skip(f"set KINDS_LIVE_MODEL_{kind.upper()} to provider/model, with srt on PATH")
    clone, checkout, workspace, _, _, _ = session
    home = tmp_path / "home"
    home.mkdir()
    card = f"t_live_{kind}"
    (home / "data" / "runs" / card / "activity").mkdir(parents=True)
    (home / "config.toml").write_text("")
    muster = str(Path(__file__).resolve().parent.parent / ".venv/bin/muster")
    hook = [muster, "hook", "--card", card]
    adapter = core.adapter(kind)
    provider = model.split("/", 1)[0]
    operator_home = Path.home()
    session_home = tempfile.mkdtemp(prefix="ml-", dir="/tmp")
    request.addfinalizer(lambda: shutil.rmtree(session_home, ignore_errors=True))
    monkeypatch.setenv("MUSTER_HOME", str(home))
    domains = os.environ.get("KINDS_LIVE_DOMAINS", PROVIDER_HOSTS.get(provider, ""))
    assert domains, "No role domains for selected provider"
    monkeypatch.setitem(config.settings, "role_agent_domains", domains.split(","))
    run_dir = runs.run_dir(card)
    cache = run_dir / "cache"
    (cache / "tmp").mkdir(parents=True)
    contract = {"prompt": "role-coder", "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"], "model": model,
                "hidden": [*roles.hidden(), session_home], "reads": [str(checkout), str(clone / ".git"), str(cache)],
                "writes": [str(checkout), str(cache)], "locked": [str(checkout / ".git")], "network": [],
                "loopback": False}
    settings = run_dir / "settings.json"
    request.addfinalizer(lambda: pi.forget(run_dir))
    stage_credentials(lambda: adapter.write(hook, settings, contract, cwd=str(checkout)))
    role_pairs = [*adhoc.role_env(card, kind, None, settings), *adapter.env(hook), f"HOME={operator_home}"]
    monkeypatch.setitem(config.settings, "multiplexer", "herdr")
    record = launcher.plan(card, "scratch/live", clone, "fix/live", "main", "proof", f"proof-{kind}", model, settings,
                           "proof", kind=kind)
    record.update(path=str(checkout), pane=None, workspace=workspace, tools=contract["tools"])

    def save(rec):
        core.save_json(run_dir / "run.json", {"card": card, "repo": "scratch/live", "branch": "fix/live",
                                             "role": "coder", "launch": rec})

    save(record)
    launcher.take_agent(record, save, hook, role_pairs)
    pane, identity = record["pane"], record["identity"]
    info = herdr.result("pane", "process-info", "--pane", pane)["process_info"]
    assert identity and record["role_shell"]["pid"] == info["shell_pid"]
    assert herdr.agent(pane)["name"] == f"proof-{kind}"
    argv = adapter.command(model, hook, settings, contract["tools"], cwd=str(checkout))
    assert role_process_proof(info["foreground_processes"], multiplexers.processes(), argv, kind, checkout)
    recovered = json.loads((run_dir / "run.json").read_text())["launch"]
    launcher.take_agent(recovered, save, hook, role_pairs)
    assert recovered["identity"] == identity and stopping.same_session(recovered, identity) is True
```

   The other cases (each takes `session`; `settings` is a `{}` file in `tmp_path`; the claude argv is `core.adapter("claude").command("haiku", [], settings, None if plain else ["Read"], cwd=str(checkout))`):
   - **`test_claude_starts_directly_is_named_and_a_finished_pane_is_made_again[plain|role]`:**
     - Call `herdr.start_agent("live-claude", "claude", None, argv, ["FORGE_LIVE=1"], clean=role, workspace=workspace, path=str(checkout), tab="live", save_pane=panes.append)`.
     - Assert: `herdr.agent("live-claude")` is claude, `blocked`, in `panes[-1]`; `herdr.labelled(workspace, "live-claude", str(checkout)) == panes[-1]`; the one foreground process `runs` claude, and its parent pid (`ps -o ppid=`) is process-info's `shell_pid`. Print the `shell_pid` command's first 60 characters, and `herdr.pane(panes[-1])`'s `cwd` beside the checkout's path.
     - Send SIGTERM to that foreground pid, then `until(lambda: herdr.own_shell(pane), 15)` (the login shell stays).
     - Call `start_agent` again with that pane. Assert a new pane, `herdr.pane(old) is None`, and the named agent in the new pane.
   - **`test_a_60_kb_argument_passes_byte_exact`:**
     - `herdr.make(workspace, str(checkout), "live", "live-bytes", multiplexers.start_line([sys.executable, "-c", code, str(out), payload()], [], False))`, with the sha256 code of `tests/test_herdr_core_live.py:test_a_60_kb_argument_passes_byte_exact`.
     - Assert the sha256 is equal.
   - **`test_the_environment_equals_herdrs_typed_lines_in_a_real_pane[plain|role]`:**
     - Control, typed the old way through `run` (not `core.run`, whose guard fails a typed call): `run("tab", "create", "--workspace", workspace, "--cwd", str(checkout), "--label", "typed", *(a for p in LIVE_PAIRS for a in ("--env", p)), "--no-focus")`, then wait for `own_shell`.
     - For role, `run("pane", "run", tab, f"exec {clean_env(LIVE_PAIRS)} /bin/zsh -f")` and wait until the foreground argv is `["/bin/zsh", "-f"]`.
     - Then `run("pane", "run", tab, shlex.join([sys.executable, "-c", STAND_IN, typed_file]))`.
     - Direct: `herdr.make(workspace, str(checkout), "live", "direct", multiplexers.start_line([sys.executable, "-c", STAND_IN, direct_file], LIVE_PAIRS, role))`.
     - Read both with `saved()` inside `try`. In `finally`, remove both dumps and their `.tmp` files first.
     - Compare key names outside `PER_PANE = {"_", "SHLVL", "OLDPWD", "HERDR_PANE_ID", "HERDR_TAB_ID", "P9K_TTY", "_P9K_TTY", "_P9K_SSH_TTY"}`, and print names only (`differ = sorted(...)`).
     - A name added to `PER_PANE` after a live failure gets a line in the result file saying why.
   - **`test_what_herdr_keeps_on_disk_and_after_a_restart`** (it records; it asserts only that the start worked):
     - `canary = f"FORGE_CANARY={secrets.token_hex(8)}"`. Start `"live-disk"` as in the first case (plain) with `[canary]` as its env, and wait until it is named.
     - Grep the named session's own files: `subprocess.run(["grep", "-rlF", "--", text, str(Path.home() / ".config" / "herdr" / "sessions" / name)], capture_output=True, text=True)`, once with `text` the canary's value (after `=`) and once with `str(settings)` (a word of the argv). Print the file names that hold each, names only (never a line of them).
     - Call `restart()`. Then print, for each workspace of `run("workspace", "list")`, its panes' labels (`run("pane", "list", "--workspace", <id>)`), and the number of claude agents in `run("agent", "list")`, and whether a process whose command holds `FORGE_CANARY` runs (`multiplexers.processes()`).
3. Run `HERDR_LIVE=1 bash scripts/test-engine.sh tests/test_herdr_direct_live.py -n 0 -s` with `KINDS_LIVE_MODEL_PI` and `KINDS_LIVE_MODEL_OMP` set if the person gives models. Fix only test code for test faults. A fault in `muster/` is a finding: record it, and fix it only if the fix is inside one function that Task 3 or Task 4 wrote, with a unit test in `tests/test_herdr_start.py` first.
4. Write `engine/tests/contract/launch/herdr-direct.md` in the shape of `herdr-core-direct.md`:
   - date, versions (`herdr --version`, `claude --version`, pi and omp versions if run);
   - the run command and its pass count;
   - one line per case: pass, fail or skipped, with why;
   - "Things only a live run shows": at least what `shell_pid` was, whether the agent had a name before the rename (and which), whether `pane list`'s `cwd` equals the launch's path, what the pane showed after the agent exited, and the shape of the real `herdr status server --json` output (its keys, with the socket path's folder only);
   - the two records of the last case: which session files hold the canary or the argv, and what a stop and start of the session showed (the pane's command run again as a second agent, a shell, or nothing);
   - the deviations;
   - a last line, exactly `Result: pass` or `Result: partial — <cases not shown>`. Name any skipped pi or omp role.
   - If herdr ran the pane's command again after the restart, or a session file holds the canary or the argv, write each in a line that begins `Finding: `, end the file with `Result: partial — <the finding>`, and name it under "needs human" in your report.
5. Commit, then append and commit the record line (`Stage 4b T7`).

The Verify below proves only the offline part: without `HERDR_LIVE=1` every case skips, and the result file exists with its last line. The live proof is step 3.

**Verify:** `bash scripts/test-engine.sh tests/test_herdr_direct_live.py && grep -qE "^Result: (pass|partial — .+)$" engine/tests/contract/launch/herdr-direct.md`

## Task 8

**Records: learnings, the deviation lines and the design's Open question 3**

- **Exists because:** the next stage needs the plan gaps this stage found, and the design must say that herdr TUI now starts directly. Its Open question 3 still says herdr TUI "keeps `herdr agent start` and `herdr pane run`".
- **Model:** sonnet
- **Files:** `docs/learnings.md`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.
- **Interfaces taken/given:** takes the seven `Stage 4b T1` … `T7` lines that Tasks 1-7 appended, `engine/tests/contract/launch/herdr-direct.md`'s Result line, and the branch's pull request (`gh pr view --json number -q .number`). Pattern: stage 4 T6 (commit 82f33cac) and the section `## direct-start-herdr-app (PR #828, 2026-12-20)`.

**Steps, test first:**

1. Run the verify and see it fail: seven `Stage 4b T` lines, no answer and no section yet.
2. In the design, under `## Open questions`, item 3: replace the sentence that begins `herdr TUI is not shown:` and ends `` `herdr pane run`. `` with:
   > herdr TUI can (stage 4b): the engine sends `layout.apply` on herdr's socket (no herdr command sends it) with the same wrapper argv as the Herdr app (`start_line` in `engine/muster/multiplexers/__init__.py`): a new tab whose one pane runs the agent; live record `engine/tests/contract/launch/herdr-direct.md` (<its Result line, copied exactly>).

   Leave the Herdr app and Orca sentences as they are.
3. Check that `## Deviations` holds exactly one `- Stage 4b T<N>` line for N = 1 to 7, in order. Add any that is missing, from `git log --oneline main..HEAD` (the task commit before each `Record stage 4b task N`).
4. Append to `docs/learnings.md` a section `## direct-start-herdr (PR #<number>, <today's date>)`. It holds one bullet per gap a task, a live run or a review found, each in the file's shape `<what happened> → <what to do>`. Take them from the `Stage 4b` deviation lines, the result file's "Things only a live run shows" and its `Finding:` lines. Add none that is already in `## direct-start-herdr-app`.
5. Commit. Append `- Stage 4b T8 commit <short sha> — deviation: <…> — not fixed: <…>` and commit it alone as `Record stage 4b task 8`.

**Verify:** `grep -qE "^Result: (pass|partial — .+)$" engine/tests/contract/launch/herdr-direct.md && test "$(grep -c '^- Stage 4b T' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)" = 8 && grep -q "herdr TUI can (stage 4b)" docs/decisions/2026-12-20-agent-inbox-no-typed-input.md && grep -q "^## direct-start-herdr (PR #" docs/learnings.md`

## Not in this plan

- **The first prompt:** claude, pi and omp take it by their inbox already. Codex keeps its typed prompt until stage 3 of the design.
- **Orca:** it cannot start a program directly (Open question 3). It keeps `exec env …`.
- **herdr-core:** done in stage 4 (PR #828). This plan only moves its `start_line` and `starting` into `multiplexers/__init__.py`.
- **`multiplexers/herdr.md`:** it uses `herdr agent start`, a native command of the multiplexer that the skills run in the person's own pane. It is not an engine start, and it does not change.
- **`engine/tests/contract/launch/gate.json`:** the herdr rows (pi and omp, native/plain/role) stay as they are. They record PR #805's typed-start evidence.
  - `tests/test_launch_gate.py` holds only their shape, and that `roles.multiplexer_refusal` matches each role row. The start method enters neither, so no test forces a change.
  - The new evidence is `herdr-direct.md`. Flipping a role row to fail would change role policy, which is the human's decision.
- **`tests/test_herdr_live.py` server start:** its cases still start a server with `herdr --session X server`, which the human named as the unsafe way. This plan does not run those cases and does not move them onto `herdr_session`. It changes only that file's imports and patches (Task 1) and its role branch's pane (Task 4); Task 7's pi/omp role case copies the role setup and moves nothing out.
- **`tests/test_startup_prompt.py`'s opt-in probe:** it checks herdr's own argument rule for `herdr agent start`, not the engine's start.
- **Env pairs in `layout.apply`'s own `env` field:** that would keep them out of `ps`. It is not used: there is one `start_line` for both Herdr adapters, by the stage 4 decision.
- **Codex plain and role on herdr TUI:** shown offline only (Task 4 and the Task 2 environment test), not live.
- **The zsh wrapper:** a program found only through another shell's rc files (fish, bash) is not found. A typed line also went through the person's zsh aliases and precmd hooks, and the direct start does not (same as herdr-core).
