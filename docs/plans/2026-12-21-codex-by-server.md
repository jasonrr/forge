# Stage 3b-engine: the engine starts Codex with its server and sends through it (no typed terminal input reaches a Codex agent)

Goal: every engine start of a Codex agent uses one start line on tmux, Orca, herdr-core and herdr. That line runs the Codex app-server in the background and then the Codex screen (`codex … --remote unix://<socket>`). The one-pane-one-agent checks accept exactly that server, as the screen's child. `hooks/track.sh` reports the server's address (the same change as the forge-side plan's, so whichever lands first carries it), and `track.hooked` stores it. Every engine caller that sends to an agent reaches Codex through `muster/codex_server.py` (start, follow_up, steer, interrupt, approve, inspect) with its origin. The first prompt goes as the start argument. A Codex started by hand gets a message through `codex queue`, and every other operation on it is refused with the reason. Home answers a Codex approval through the server, with no key. A server that its screen left behind is never used, and the engine ends it at close. No caller reaches a typed route for any agent kind.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `feat/codex-by-server`

Whole-feature verify: `bash hooks/track.test.sh && bash hooks/standards.test.sh && bash scripts/test-engine.sh`

## What every task must know

- **Repository and tools.** Repository `/Users/jasonrosoff/Code/forge`. The branch starts from `main` after stage 4b merged; it may be built at the same time as the forge-side plan. Engine rules are in `engine/AGENTS.md`, root rules in `AGENTS.md`. Run engine tests from the repo root with `bash scripts/test-engine.sh tests/<file>.py ...`; named files run in one process. Lint with `cd engine && .venv/bin/ruff check muster tests`. Ruff selects E4, E7, E9, F and I: imports go at the top in isort order (straight `import x` lines first, then `from x import y` lines, each group sorted by module name; names inside one `from` list sorted, constants and classes before functions as ruff's isort orders them), none unused. (documented)
- **Words.** Use `GLOSSARY.md` words. Say "run", never "card", in new prose. Say "multiplexer", never "host". Say "role" or "Sandboxed", never "walled". Never say "mailbox" or "message queue". `bash hooks/glossary.test.sh` fails on a retired word. (documented)
- **Scope.** Change only `engine/` and `hooks/track.sh` with `hooks/track.test.sh` (Task 4, only when the forge-side plan has not landed them), plus `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (deviation lines, Open question 2) and `docs/learnings.md`. The forge-side plan (`.claude/worktrees/codex-server-start-forge/docs/plans/2026-12-21-codex-server-start-forge.md`), which may be built at the same time, owns `multiplexers/*`, `home/*`, `skills/*`. Do not touch them. (the human's brief)
- **The two plans and `hooks/track.sh`.** Both branches carry the same text for `hooks/track.sh` and `hooks/track.test.sh`: Task 4 copies the forge-side plan's Task 4 hook steps byte for byte, and applies them only when `grep -q server_hop hooks/track.sh` fails. So the second branch to merge has no conflict in those two files. Each branch appends its own record lines at the end of `## Deviations`; the second to merge rebases and keeps both sets of lines, in the order they were committed. (the coordinator's decision, 2026-12-21)
- **Stage 4b lands first.** This plan is written against its shape (`.claude/worktrees/direct-start-herdr/docs/plans/2026-12-20-direct-start-herdr.md`, and its code there, read 2026-12-21; checked again against main 21553989, where 4b is merged as #830, and every line below holds):
  - `start_line(argv, env, clean)`, `starting(argv)`, `ZSH` and `AFTER` live in `engine/muster/multiplexers/__init__.py`.
  - `herdr.start_agent(name, kind, pane_id, argv, env, clean=False, *, workspace, path, tab, save_pane, shell=None, save_shell=None)` makes the pane with one `layout.apply` of `start_line(...)` (`make`), then calls `herdr.ready(name, kind, pane_id, path)` (a pi or omp role: `start_wrapped`). `launcher.take_agent` passes `workspace`, `path`, `tab` and `save_pane` for herdr (and `shell`, `save_shell` for a pi or omp role); its `start_agent` call passes `adapter.command(...)` as the argv.
  - The herdr functions that read a pane's foreground group: `session`, `own_shell`, `keep`, `ready` (through `agent` and `own_shell`), `quiet`, `wrapper_runs` (the pane's `shell_pid` line) and `wrapped_pid` (pi and omp roles only).
  - `herdr_core.start_agent` starts with `hc run`. Orca still types one `exec env <argv>` line. tmux passes the argv to `launch_direct`.
  - Under the herdr and herdr-core wrapper (`/bin/zsh -lic '"$@"; exec "$0" -li' /bin/zsh …`), the start line is the wrapper's child, not an exec: the tree is wrapper zsh → `/bin/sh` (`CODEX_START`, waiting) → after its exec the screen → server. The wrapper zsh is interactive, so the screen and the server are in their own foreground process group, and the wrapper is not in it.
  - `tests/live_helpers.py` has `herdr_session(scratch)` (a context manager yielding `(name, run, restart)`) and `stage_credentials`; `tests/test_herdr_direct_live.py` has the `session` fixture (yields `(clone, checkout, workspace, name, run, restart)`).
  - If `multiplexers.starting` or `tests.live_helpers.herdr_session` does not exist, or `herdr.start_agent` still runs `herdr agent start`, stop and report: 4b has not landed.
- **Facts from the live probe of 2026-12-20 (Codex 0.179.0, `/private/tmp/claude-501/s/591233746307/scratchpad/probe-3b/report.md`).** All verified live 2026-12-20.
  - A role started as server plus `--remote` screen shows no "Hooks need review" dialog, and its hooks run, when the screen's argv has `--dangerously-bypass-hook-trust` (`codex.command` adds it) and the hook `-c` pairs are on the server. Pairs given only to the screen are ignored. The wall held.
  - A hook's process chain: hook `/bin/sh` → `codex app-server …` → the screen `codex … --remote` (the sh that exec'd) → the multiplexer, or the wrapper zsh on herdr and herdr-core.
  - The server is a child of the screen and in its foreground process group. The hook's environment has no identity names except `CODEX_HOME`.
  - The hook payload keys are cwd, hook_event_name, model, permission_mode, prompt, session_id, transcript_path, turn_id. `payload.session_id` is the screen's thread id.
  - The process trees:
    - idle: screen → server;
    - during a tool call the server also has `codex-code-mode-host --listen grpc+stdio://` and the tool command as children (own process groups);
    - idle again: code-mode-host stays;
    - a role also has `codex --codex-run-as-fs-helper` as the server's child, in the foreground group.
  - `codex_file_helper` passes with the server as parent. `codex_idle_child` is true for the helper and code-mode-host and false for the server.
  - The thread's cwd is the screen's `--cd` when given, else the server's cwd.
  - `thread/queue/add` `{threadId, clientUserMessageId, input:[{type:"text",text}]}` on a busy thread answers `{"queuedSubmission":…}`. The text is answered after the running turn with no other action (shown twice). It is only in the `--experimental` schema.
- **Facts from the live probe of 2026-12-21 (Codex 0.179.0, `/private/tmp/claude-501/s/591233746307/scratchpad/probe-orphan/report.md`).** All verified live 2026-12-21.
  - (F1) When the screen ends while the pane's shell stays (the wrapper zsh of herdr and herdr-core keeps a login shell; an Orca pane's shell), the server stays alive, with parent pid 1 and its socket. This held for `/quit`, Ctrl-C twice and TERM to the screen, and a later kill of the pane does not end it. A screen that exits at once (a bad flag, a prompt that starts with "-" without "--") leaves it too. No app-server option and no stdin EOF ends it. Killed with the pane while the screen runs, the server dies (it is in the foreground group and gets SIGHUP) and removes its socket link and real file. On SIGTERM or SIGHUP the server removes both itself.
  - So the old sentence "The server dies when the pane is killed and when the screen quits" is true only when the pane goes too.
  - (F2) Ctrl-C during the wait for the socket kills the start shell, not the background server (a background job of a non-interactive sh ignores SIGINT). A trap that kills it must also exit, or the shell goes on waiting.
  - (F3) `--` before the first prompt is accepted with `--remote`. A prompt that starts with "-" without `--` is refused.
  - (F4) `--no-daemon` with `--remote` is refused: "--no-daemon cannot be used with --remote". `codex.command` carries no `--no-daemon` (read 2026-12-21 at main 21553989, `engine/muster/codex.py:159-175`); Task 1's test holds that.
- **Facts from stage 3a** (`engine/tests/contract/inbox/README.md`, "## Live proof, codex client"). All verified live 2026-12-20.
  - The screen's own flags override the server's wall, so a role's wall flags go on both, and a role's screen never gets Full access flags.
  - A killed server leaves the listen link and the real socket file, and the client then answers "no live agent at this inbox".
  - Codex loads two threads after the first prompt, so take the thread id from the session's own hooks.
  - The screen reconnects by itself to a new server at the same path.
  - Text queued on a busy thread is answered only when a later turn starts: a Stop leaves it waiting.
  - The server's command approval request has `itemId` "exec-…", `approvalId` absent, `kind` "command" and `command` the exact command; it is replayed to a client after `thread/resume`. Deny through the client was shown live; allow was not.
  - The proven start line: a `/bin/sh` script that
    1. removes the stale socket link;
    2. starts `codex app-server <pairs> --listen unix://<sock>` in the background with its output in a log;
    3. waits at most 30 s for the socket;
    4. then runs `exec codex <flags> --remote unix://<sock> [--cd <dir>] [first prompt]`.
  - The plain server of that rig had the screen's pairs, `-c model=…`, `-c sandbox_mode="danger-full-access"` and `-c approval_policy="never"`.
- **Socket length.** A Unix socket path is at most 104 bytes on macOS. Sockets live in `relay.sockets()` (a short folder of its own under `/tmp`). (documented: `engine/AGENTS.md` "The relay")
- **Lazy imports of the client.** `muster/codex_server.py` imports `websockets`. An installed muster that lacks it fails at that import (learning "codex-server-client"), so import `codex_server` only inside functions, never at the top of `agent_inbox`, `launcher`, `track` or `decisions`. `agent_inbox.deliver` turns that ImportError into a refusal with its reason (Task 5). (documented)
- **What `ps` shows.** `multiplexers.processes()` reads `ps -ww -A -o pid=,ppid=,command=`, which joins the argv with spaces. A `-c` pair may hold a space (a hook's command), so a server line can be checked only by its head and tail words. herdr's process info may give `argv` as null; then `herdr.words` splits `cmdline` on spaces. (read in code, `engine/muster/multiplexers/__init__.py` `processes`, 4b's `herdr.words`)
- **The human's decisions (2026-12-20/21).**
  - No typed fallback, and no broker or daemon of ours. Codex's own app-server is accepted.
  - The ownership checks may accept exactly `codex app-server [its -c/--disable pairs] --listen unix://<our socket>` as the child of the one Codex screen, and nothing else.
  - A Codex started by hand with no server keeps Send by `codex queue --thread <id> --message=<text>` (no daemon of ours; shared `~/.codex/queue_1.sqlite`; verified live in stage 1). Every other operation on it is refused, and a refusal always says why. Its Stop and Approve are shown unusable, not offered.
  - Approve is one of the six operations and stays (a stated requirement is not cut).
  - A server its screen left behind (F1) is no inbox, and the engine ends it at close. No new process is added for it.
  - Origin is kept: human, worker, coordinator.
  - Results are ok, refused or uncertain, and nothing is ever sent again.
- **Plan decision: the first prompt is the start argument on every multiplexer.**
  - It is not sent by the client's `start`, because `start` needs the thread id. Codex reports the thread only in a hook of a turn: `codex.HOOKS` is UserPromptSubmit, PostToolUse and Stop, with no session-start hook. So before the first prompt the engine knows no thread.
  - A first prompt as the start argument with `--remote`, after `--`, was verified live 2026-12-20 and 2026-12-21 (F3).
  - The design's stage 4 says "the first prompt is the start argument".
  - The hook of that first prompt gives the thread (`launcher.first_prompt_session`).
  - This deviates from the brief ("elsewhere it goes by the client's start operation"); Task 8 records it.
- **Plan decision: Approve for Codex.**
  - Codex's PermissionRequest hook payload is Claude-shaped: `tool_name` and `tool_input` (`{"command", "description"}`). `track.ask_of` keeps the text Home draws (redacted, cut at 300) and the id `sha` (`fingerprint`); Task 12 also keeps the exact command for a Codex approval as `ask.command`.
  - `codex_server.inspect` gives `waiting: "approval"` and no request id or command. So the client's `approve` takes `approval_id=None` (Task 3): it answers only when exactly one pending command approval of the thread has exactly the command the person was shown, and refuses with why otherwise.
  - `muster approve` for a Codex session with a server address: `--expect` still checks the id Home drew, then inspect must say `waiting: "approval"`, then `approve(address, None, ask.command, allow|deny, "human")`. No key, no screen read (Task 12).
  - A Codex with no server: "Not sent: " + `NO_SERVER`, and status `approve` is null for it.
  - The key route (`press`, `screen`, `wrapped`, `shown`) gets no caller; its deletion stays in stage 3c.
  - Engine and Home starts still run Codex with approval off (a bypass flag, or `approval_policy="never"` for a role), so only a Codex a person starts with approvals on asks. That the hook's `tool_input.command` equals the server's `command` is shown live in Task 13; until then it is read in the 3a record only for the server side.
- **Plan decision: the thread a message goes to.**
  - A Full access session: its session file's `session` (the hook's `session_id`, rewritten by every hook, so a `/new` moves it).
  - An engine launch: `launcher.thread_of(directory, launch)`, read at send time: the newest session in the run's prompt receipts since the launch's first prompt, else `prompt.session` (Task 10). So after a person's `/new` and a typed prompt, a message goes to the thread the pane shows. Task 13 proves it live.
- **Sessions with no agent kind.** A session file whose `agent` is null (files from before the hooks named the agent, and tests) still reaches the typed dispatch in `track.reply` and `decisions._send`. Stage 3c deletes that dispatch with its tests. Tasks 10 and 11 move the tests that used `agent="codex"` only to reach the typed dispatch onto such sessions.
- **Record line.** Every task ends the same way. After the task's commit, append one line at the end of `## Deviations` in `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`:
  `- Stage 3b T<N> commit <short sha> — deviation: <what differed from this task's text, or none> — not fixed: <what is left, or none>`
  Commit that line alone as `Record stage 3b task <N>`. The branch starts from `main` after 4b merged, so the lines go at the end as usual (after 4b's `Stage 4b` lines).
- **Learnings followed** (`docs/learnings.md`):
  - "codex-server-client (PR #829)": wall flags on both; hooks run under the server; a path that exists is no live server; two threads; the client is imported only where needed.
  - "agent-inbox-claude (PR #826)": the fake-world stand-in is its own task before the flip.
  - "direct-start-herdr-app (PR #828)": wait through a starting wrapper; compare environments by key names only.
  - "muster: agent-inbox": search docs and skills for typed routes too; run the wall attacks after every operation.
  - "tmux-codex-role (PR #820)" and "cleanup-idle-sandboxed-codex (issue #819)": an exception names the program itself, and its test has a wrong parent; prove idle checks after a tool call.
- **Decisions followed:**
  - `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (the six operations, origin, modest delivery, the three Codex conditions);
  - `docs/decisions/2026-12-16-codex-approve-from-home.md` (the approve route this plan moves from a key to the server);
  - `docs/decisions/2026-12-07-engine-ruff-in-ci.md` (ruff).

## Task 1
**Codex's one-pane start line: `codex.start` and `multiplexers.CODEX_START`**

- **Exists because:** without one argv that starts the server and then the screen, each multiplexer would need its own wrapper. A server typed into a shell with `exec` leaves an orphan, and a screen with no server has no inbox. A start that is stopped while it waits, or that times out, must not leave a server behind (F2).
- **Model:** sonnet
- **Files:** `engine/muster/multiplexers/__init__.py`, `engine/muster/codex.py`, new `engine/tests/test_codex_start.py`.
- **Interfaces taken/given:**
  - Gives `multiplexers.CODEX_START` (the script text, single spaces only).
  - Extends `multiplexers.starting(argv)` (from 4b): true also for an argv that holds `CODEX_START`, as one word or split on spaces.
  - Gives `codex.pairs(argv)` and `codex.start(model, hook_cmd, settings, tools=None, cwd=None, *, socket, log)`, which returns `["/bin/sh", "-c", CODEX_START, "sh", <socket>, <log>, <n>, *server_pairs, *screen_argv]`. A caller may append `["--", text]` for the first prompt.
  - Nothing calls `codex.start` yet.
  - Pattern: `start_line` in `multiplexers/__init__.py` (stage 4) and the stage 3a rig in `engine/tests/test_codex_server_live.py` (`pairs`, `Rig.launch`).

**Steps, test first:**

1. Write `engine/tests/test_codex_start.py`:

```python
"""codex.start: the one-pane start line of a Codex agent (/bin/sh runs multiplexers.CODEX_START): the server in the
background on its socket, then the Codex screen as what the shell execs. Run here for real with a stand-in codex."""
import json
import os
import signal
import socket
import subprocess
import sys
import time

import pytest

from muster import codex, multiplexers, relay

STAND_IN = """#!{python}
import json, os, socket, sys, time
out = {out!r}
if sys.argv[1:2] == ["app-server"]:
    open(os.path.join(out, "server.pid"), "w").write(str(os.getpid()))
    json.dump(sys.argv, open(os.path.join(out, "server.json"), "w"))
    if {mode!r} == "binds":
        socket.socket(socket.AF_UNIX).bind(sys.argv[-1][len("unix://"):])
        time.sleep(2)
    elif {mode!r} == "hangs":
        time.sleep(60)
    else:
        print("no listener", file=sys.stderr)
    sys.exit(0)
json.dump(sys.argv, open(os.path.join(out, "screen.json"), "w"))
"""


@pytest.fixture
def place(tmp_path):
    """tmp_path, and a socket path in relay.sockets(): tmp_path is longer than the 104 bytes a socket path may have."""
    path = relay.sockets() / f"t-{os.getpid()}.sock"
    try:
        probe = socket.socket(socket.AF_UNIX)
        probe.bind(str(path))
        probe.close()
        path.unlink()
    except PermissionError:
        pytest.skip("this sandbox refuses a Unix socket bind")
    yield tmp_path, path
    path.unlink(missing_ok=True)


def stand_in(tmp_path, mode="binds", fast=False):
    """PATH with a stand-in codex; fast: also a sleep that returns at once, so the 300 waits of the start line end soon."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    program = folder / "codex"
    program.write_text(STAND_IN.format(python=sys.executable, out=str(tmp_path), mode=mode))
    program.chmod(0o755)
    if fast:
        (folder / "sleep").write_text("#!/bin/sh\nexit 0\n")
        (folder / "sleep").chmod(0o755)
    return {"PATH": f"{folder}:/usr/bin:/bin"}


def gone(pid):
    """True once pid is no process (the server, reparented and reaped when the start line ends), within 5 s."""
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


def server_pid(tmp_path):
    for _ in range(100):
        if (tmp_path / "server.pid").exists() and (tmp_path / "server.pid").read_text():
            return int((tmp_path / "server.pid").read_text())
        time.sleep(0.1)
    pytest.fail("the stand-in server never started")


@pytest.mark.parametrize("tools", [None, ["Read"]])
def test_the_server_gets_every_pair_and_the_screen_its_whole_command(place, tools):
    tmp_path, path = place
    settings = tmp_path / "settings-1.json"
    settings.write_text(json.dumps({"argv": ["-c", 'default_permissions="muster"', "--disable", "plugins"]}))
    log = tmp_path / "settings-1.codex.log"
    screen = codex.command("m", ["muster", "hook"], str(settings), tools, cwd=str(tmp_path))
    argv = codex.start("m", ["muster", "hook"], str(settings), tools, cwd=str(tmp_path), socket=str(path), log=str(log))
    assert argv[:4] == ["/bin/sh", "-c", multiplexers.CODEX_START, "sh"] and argv[4:6] == [str(path), str(log)]
    assert "--no-daemon" not in argv  # Codex refuses --no-daemon with --remote (live 2026-12-21)
    path.symlink_to(tmp_path / "gone")  # the listen link a killed server left: the start removes it first
    done = subprocess.run([*argv, "--", "-the brief"], env=stand_in(tmp_path), timeout=60)
    assert done.returncode == 0
    server = json.loads((tmp_path / "server.json").read_text())
    plain = [] if tools else ["-c", 'sandbox_mode="danger-full-access"', "-c", 'approval_policy="never"']
    assert server[1:] == ["app-server", *codex.pairs(screen), "-c", 'model="m"', *plain, "--listen", f"unix://{path}"]
    assert ("--disable" in server) == bool(tools)  # a role's wall and what it turns off are on the server too
    assert json.loads((tmp_path / "screen.json").read_text())[1:] == [
        *screen[1:], "--remote", f"unix://{path}", "--cd", str(tmp_path), "--", "-the brief"]
    assert log.stat().st_mode & 0o777 == 0o600


def test_a_server_that_never_listens_ends_the_start_with_its_log(place):
    tmp_path, path = place
    argv = codex.start("m", ["muster", "hook"], None, cwd=str(tmp_path), socket=str(path), log=str(tmp_path / "s.log"))
    done = subprocess.run(argv, env=stand_in(tmp_path, "ends"), capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "no listener" in done.stdout
    assert not (tmp_path / "screen.json").exists()


def test_a_start_that_times_out_ends_its_server(place):
    tmp_path, path = place
    argv = codex.start("m", ["muster", "hook"], None, cwd=str(tmp_path), socket=str(path), log=str(tmp_path / "s.log"))
    done = subprocess.run(argv, env=stand_in(tmp_path, "hangs", fast=True), capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and not (tmp_path / "screen.json").exists()
    assert gone(server_pid(tmp_path))


@pytest.mark.parametrize("sign", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_start_stopped_while_it_waits_ends_its_server_and_itself(place, sign):
    tmp_path, path = place
    argv = codex.start("m", ["muster", "hook"], None, cwd=str(tmp_path), socket=str(path), log=str(tmp_path / "s.log"))
    start = subprocess.Popen(argv, env=stand_in(tmp_path, "hangs"), stdout=subprocess.DEVNULL)
    server = server_pid(tmp_path)
    start.send_signal(sign)
    assert start.wait(timeout=10) == 1  # the trap ends the server, then exits: the shell does not go on waiting
    assert gone(server) and not (tmp_path / "screen.json").exists()


def test_the_start_line_before_its_exec_is_a_start_in_progress():
    argv = codex.start("m", ["h"], None, cwd="/w", socket="/tmp/s.sock", log="/tmp/s.log")
    assert multiplexers.starting(argv) and not multiplexers.starting(["codex", "-m", "m"])
    assert multiplexers.starting(" ".join(argv).split())  # herdr's cmdline split on spaces when it gives no argv
    assert " ".join(multiplexers.CODEX_START.split()) == multiplexers.CODEX_START
    assert multiplexers.starting(["/bin/zsh", "-lic", multiplexers.AFTER, "/bin/zsh", "codex"])  # 4b's wrapper still


def test_pairs_are_every_c_and_disable_pair_and_nothing_else():
    argv = ["codex", "-m", "m", "-c", "a=1", "--disable", "plugins", "--dangerously-bypass-hook-trust", "-c", "b=2"]
    assert codex.pairs(argv) == ["-c", "a=1", "--disable", "plugins", "-c", "b=2"]
```

2. Run it and see it fail: no `codex.start`.
3. In `engine/muster/multiplexers/__init__.py`, right before `starting` (moved there by 4b), add:

```python
# Codex's one-pane start line (codex.start; design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, stage 3).
# /bin/sh runs it with $1 the socket, $2 the log, $3 how many of the next words are the server's pairs, then the
# screen's argv. The server starts in the background (the stage 3a live rig's way). The line waits at most 30 s for its
# socket; when the socket never comes or the server ends, it ends the server and prints the log. A signal while it waits
# ends the server and the line (live 2026-12-21: Ctrl-C kills the shell, not the background server). Then the screen
# replaces the shell, with the server as its child. Single spaces only, so ps and a split cmdline show it whole.
CODEX_START = (
    'sock=$1 log=$2 n=$3; shift 3; rm -f "$sock"; (umask 077; : >"$log"); '
    '(i=0; for a do if [ "$i" -lt "$n" ]; then set -- "$@" "$a"; fi; i=$((i+1)); done; shift $(($# - n)); '
    'exec codex app-server "$@" --listen "unix://$sock") >>"$log" 2>&1 & pid=$!; '
    "trap 'kill \"$pid\" 2>/dev/null; exit 1' INT TERM HUP; shift \"$n\"; i=0; "
    'until [ -S "$sock" ]; do i=$((i+1)); if [ "$i" -gt 300 ] || ! kill -0 "$pid" 2>/dev/null; then '
    'kill "$pid" 2>/dev/null; cat "$log"; exit 1; fi; sleep 0.1; done; trap - INT TERM HUP; exec "$@"')
```

   Change `starting` to:

```python
def starting(argv):
    """A start in progress: the wrapper zsh before it has started the program (it reads its rc files), or Codex's start
    line while it waits for its server (CODEX_START, before its exec). Matched in the joined line, because a multiplexer
    that gives only a command line gives the script's words apart (herdr.words); CODEX_START has single spaces only."""
    line = " ".join(argv)
    return AFTER in line or CODEX_START in line
```

4. In `engine/muster/codex.py`, add `from .multiplexers import CODEX_START` after `from . import core`. After `command`, add:

```python
def pairs(argv):
    """The -c and --disable pairs of a codex argv, in order, without -m and the flags (the stage 3a rig's rule)."""
    out, i = [], 1
    while i < len(argv):
        if argv[i] in ("-c", "--disable"):
            out += argv[i:i + 2]
            i += 2
        else:
            i += 2 if argv[i] == "-m" else 1
    return out


def start(model, hook_cmd, settings, tools=None, cwd=None, *, socket, log):
    """The one-pane start line of a Codex agent: /bin/sh runs CODEX_START, which starts `codex app-server` in the
    background on socket and then execs the screen, command() with --remote and --cd.
    The server gets every -c and --disable pair and the model. Hooks run under the server, and pairs given only to the
    screen are ignored. A role's wall must be on both, because a screen's own flags override the server's (live
    2026-12-20). A plain run's server also gets the two pairs that equal the screen's bypass flag (the stage 3a rig). A
    caller may append `--`, text: the first prompt, to the screen (`--`: a prompt that starts with "-" is no flag)."""
    screen = command(model, hook_cmd, settings, tools, cwd)
    server = [*pairs(screen), *(["-c", f"model={toml(model)}"] if model else []),
              *(["-c", 'sandbox_mode="danger-full-access"', "-c", 'approval_policy="never"'] if tools is None else [])]
    return ["/bin/sh", "-c", CODEX_START, "sh", str(socket), str(log), str(len(server)), *server,
            *screen, "--remote", f"unix://{socket}", *(["--cd", cwd] if cwd else [])]
```

5. Run the verify and ruff. Commit, then append and commit the record line (`Stage 3b T1`).

**Verify:** `bash scripts/test-engine.sh tests/test_codex_start.py tests/test_kinds.py`

## Task 2
**Ownership: Codex's server is the screen's child, never a second agent**

- **Exists because:** with the server running, `multiplexers.track_owner` finds two agent candidates and returns None. `tmux.kind` answers "unknown", and `herdr.session` sees three foreground processes. Every launch, recovery and hook binding of a Codex then fails (probe Q3).
- **Model:** sonnet
- **Files:**
  - `engine/muster/multiplexers/__init__.py`
  - `engine/muster/multiplexers/tmux.py`
  - `engine/muster/multiplexers/herdr.py`
  - new `engine/tests/test_codex_tree.py`
  - `engine/tests/test_herdr_core.py`
  - `engine/AGENTS.md` (section "tmux ownership" only)
- **Interfaces taken/given:**
  - Takes `CODEX_START` and `starting` (Task 1), and 4b's herdr functions.
  - Gives `multiplexers.codex_server(command)` and `multiplexers.codex_server_child(pid, table)`.
  - Changes `codex_idle_child`, `track_owner`, `tmux.kind` and `herdr.session`.
  - Pattern: `codex_file_helper` and `codex_idle_child` (`multiplexers/__init__.py`, after `sandboxed`) and their tests (`tests/test_tmux_gate.py` `test_only_codex_own_file_helper_is_no_second_agent`, `tests/test_herdr_core.py` `test_quiet_passes_only_an_idle_codex_own_children`).

Each rule of the inventory's section B, and what changes. "Via track_owner" means the rule calls it, and the change there covers it. "Via codex_idle_child" means the server and its idle children are skipped, and a tool command under the server is still work. The rule "a `codex app-server` line that is not the screen's child gives None" applies only when the kind asked for is codex or not known (`tmux.kind`, which asks no kind). In a claude, pi or omp pane such a line is the person's own job: it is no candidate, and the pane is tracked as before.

| Rule | Change | Test |
|---|---|---|
| `multiplexers.track_owner` | the server child is no candidate (also in the second reading); a `codex app-server` line that is not that child gives None when the kind asked for is codex or not claude, pi or omp, and is no candidate otherwise | test_codex_tree.py |
| engine `tmux.kind` | the server child is no candidate; any other `codex app-server` line gives "unknown" (as today: it was a second candidate) | test_codex_tree.py |
| `tmux.track_owner`, `recover_direct` | none: via track_owner; the screen, server and helper are all in the screen's tree | test_codex_tree.py |
| `tmux.quiet`, `tmux.analysis_start` | none: a pane with an agent is never quiet; analysis is Claude only | — |
| `tmux.guarded_send` | none: a typed route no caller reaches after Tasks 10-11 | — |
| `orca.owned_agent` | none: the login's one child is the screen (sh execs into it) | — |
| `orca.quiet` | via codex_idle_child (the server is at depth 1 under the screen) | test_codex_tree.py |
| `orca.foreground_pids`, `orca.track_owner` | none: via track_owner | — |
| `herdr.session` (4b) | the server child and file helper leave the foreground list before the one-process rule; while the start line waits, the list has the sh and its server: unknown | test_codex_tree.py (both, argv and split cmdline) |
| `herdr.own_shell` (4b) | none: the foreground group has two or three processes, so it is no own shell | test_codex_tree.py |
| `herdr.keep` (4b) | none: the waiting start line is `starting` (Task 1, also from a split cmdline); a running screen is codex under the wrapper (`wrapper_runs`) | test_codex_tree.py |
| `herdr.ready` (4b) | none here: reads `agent` and `own_shell`; Task 8 accepts `working` | test_codex_tree.py (own_shell) |
| `herdr.quiet` (4b) | via codex_idle_child (the server is at depth 2 under the wrapper); the waiting start line is `starting` | test_codex_tree.py |
| `herdr.wrapper_runs` (4b) | none: reads the pane's `shell_pid` line, which still holds `AFTER` | test_codex_tree.py |
| `herdr.wrapped_pid`, `start_wrapped` (4b) | none: pi and omp roles only | — |
| `herdr.track_owner` | none: via track_owner | test_codex_tree.py (the wrapper tree) |
| `herdr_core.shape`, `session` | none: `hc get` names one foreground process; `starting` covers the waiting start line (not shown live for Codex before Task 9) | — |
| `herdr_core.start_agent` | none here: `starting()` covers the start line (Task 1) | test_codex_start.py |
| `herdr_core.quiet` | via codex_idle_child | test_herdr_core.py |
| `hooks/track.sh` reporter walk | Task 4 | track.test.sh |
| `track.native_owner`, `resolve_binding`, `bind_native` | none: via track_owner | — |
| `adhoc.reconcile`, `pipeline_quiet.working` | none: via the multiplexer's agent kind | — |
| forge `multiplexers/tmux.py owned` | the forge-side plan | — |

**Steps, test first:**

1. Write `engine/tests/test_codex_tree.py`:

```python
"""Codex's own server in the one-pane-one-agent checks (multiplexers.codex_server_child): the one exception the human
approved (2026-12-21) beside the file helper. The trees are the probe's of 2026-12-20 (Codex 0.179.0): idle, a tool
call, idle again, and a role, with the pids seen there."""
import pytest

from muster import multiplexers, track
from muster.multiplexers import CODEX_START, NotReady, herdr, tmux

SOCK = "/tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock"
HOOK = '-c hooks.Stop=[{hooks=[{type="command",command="muster hook --card t_1 stop"}]}]'
SCREEN = ("codex -m gpt-6-luna -c check_for_update_on_startup=false " + HOOK
          + f" --dangerously-bypass-hook-trust --remote unix://{SOCK} --cd /w -- brief")
SERVER = f'codex app-server -c check_for_update_on_startup=false {HOOK} -c model="gpt-6-luna" --listen unix://{SOCK}'
HELPER = "/opt/homebrew/bin/codex --codex-run-as-fs-helper"
CODE_MODE = "codex-code-mode-host --listen grpc+stdio://"
IDLE = {14429: (1, "tmux"), 30964: (14429, SCREEN), 30967: (30964, SERVER)}
TOOL = {**IDLE, 31436: (30967, CODE_MODE), 31437: (30967, "sleep 20")}
AGAIN = {**IDLE, 31436: (30967, CODE_MODE)}
ROLE = {**AGAIN, 50435: (30967, HELPER)}
TREES = {"idle": IDLE, "tool call": TOOL, "idle again": AGAIN, "role": ROLE}


@pytest.mark.parametrize("tree", TREES.values(), ids=TREES.keys())
def test_the_server_is_the_screens_own_child(tree):
    assert multiplexers.codex_server_child(30967, tree)
    assert not multiplexers.codex_server_child(30964, tree)


@pytest.mark.parametrize("tree", TREES.values(), ids=TREES.keys())
def test_one_codex_agent_with_its_server(tree, monkeypatch):
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(tmux, "processes", lambda: tree)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    front = [30964, 30967, *([50435] if 50435 in tree else [])]  # the server and the helper share the screen's group
    owner = {"multiplexer": "tmux", "pane": "tmux:x", "pid": 30964, "started": "p"}
    for reporter in (30964, 30967):  # the screen, or the server the hook runs under
        assert multiplexers.track_owner("tmux", "tmux:x", 30964, tree, "codex", reporter, front) == owner
    assert tmux.kind({"pid": 30964, "pane_id": "tmux:x"}) == "codex"


def test_cleanup_skips_the_server_and_its_idle_children_but_not_its_tool_command():
    for pid in (30967, 31436, 50435):
        assert multiplexers.codex_idle_child(pid, ROLE)
    assert not multiplexers.codex_idle_child(31437, TOOL)


BAD = {
    "a server before its screen runs": {30964: (14429, f"/bin/sh -c {CODEX_START} sh {SOCK} /l 2 -c x=1 codex"),
                                        30967: (30964, SERVER)},
    "a server beside the screen": {900: (14429, "zsh"), 30964: (900, SCREEN), 30967: (900, SERVER)},
    "a second listen": {30964: (14429, SCREEN), 30967: (30964, f"{SERVER} --listen unix://{SOCK}")},
    "another app-server command": {30964: (14429, SCREEN), 30967: (30964, f"codex app-server proxy --sock {SOCK}")},
    "a server under a server": {30964: (14429, SCREEN), 30967: (30964, SERVER), 30968: (30967, SERVER)},
}


@pytest.mark.parametrize("tree", BAD.values(), ids=BAD.keys())
def test_no_other_server_is_excused(tree, monkeypatch):
    tree = {14429: (1, "tmux"), **tree}
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(tmux, "processes", lambda: tree)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    root = min(pid for pid in tree if pid != 14429)
    assert multiplexers.track_owner("tmux", "tmux:x", root, tree, "codex") is None
    assert tmux.kind({"pid": root, "pane_id": "tmux:x"}) == "unknown"


def test_a_persons_own_codex_server_in_a_claude_pane_does_not_stop_its_tracking(monkeypatch):
    tree = {14429: (1, "tmux"), 600: (14429, "-zsh"), 601: (600, "claude --model x"),
            602: (600, "codex app-server --listen unix:///tmp/mine.sock")}  # the person's own job, no screen above it
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(track, "start_time", lambda pid: "p")
    assert multiplexers.track_owner("tmux", "tmux:x", 600, tree, "claude") == {
        "multiplexer": "tmux", "pane": "tmux:x", "pid": 601, "started": "p"}
    assert multiplexers.track_owner("tmux", "tmux:x", 600, tree, "codex") is None


# 4b's herdr and herdr-core wrapper: the start line is the wrapper zsh's child, and the screen and its server are the
# pane's foreground group (the wrapper is interactive, so it is not in it).
SHELL = 900
START = f"/bin/sh -c {CODEX_START} sh {SOCK} /tmp/s.log 0 {SCREEN}"
WRAPPER = f"/bin/zsh -lic {multiplexers.AFTER} /bin/zsh {START}"
WAITING = {SHELL: (1, WRAPPER), 30964: (SHELL, START), 30967: (30964, SERVER)}
RUNNING = {SHELL: (1, WRAPPER), 30964: (SHELL, SCREEN), 30967: (30964, SERVER), 50435: (30967, HELPER),
           31436: (30967, CODE_MODE)}
REC = {"pane": "w1:p1", "kind": "codex", "name": "run-x", "path": "/w", "tools": None, "model": "m", "settings": "/s"}


def group(tree, pids, split=False):
    """herdr's foreground processes; split: argv null and the cmdline only, which herdr.words splits on spaces."""
    return [{"pid": pid, "argv": None, "cmdline": tree[pid][1]} if split else {"pid": pid, "argv": tree[pid][1].split()}
            for pid in pids]


def as_herdr(monkeypatch, tree, foreground):
    """herdr's answers for the one pane w1:p1 of workspace w1 under the start wrapper."""
    def result(*args):
        if args[:2] == ("pane", "process-info"):
            return {"process_info": {"shell_pid": SHELL, "foreground_processes": foreground}}
        if args[:2] == ("agent", "get"):
            return {"agent": {"agent": "codex", "agent_status": "idle", "state_change_seq": 1, "name": "run-x",
                              "cwd": "/w"}}
        raise AssertionError(args)

    monkeypatch.setattr(herdr, "result", result)
    monkeypatch.setattr(herdr, "processes", lambda: tree)
    monkeypatch.setattr(multiplexers, "processes", lambda: tree)
    monkeypatch.setattr(herdr, "pane", lambda pane_id: {"pane_id": pane_id})
    monkeypatch.setattr(herdr, "panes", lambda workspace: [
        {"pane_id": "w1:p1", "workspace_id": "w1", "agent": "codex", "terminal_id": "t1"}])
    monkeypatch.setattr(herdr, "screen", lambda pane_id: "")
    monkeypatch.setattr(track, "start_time", lambda pid: "p")


@pytest.mark.parametrize("split", [False, True])
def test_herdr_waits_through_the_start_line_under_the_wrapper(monkeypatch, split):
    as_herdr(monkeypatch, WAITING, group(WAITING, (30964, 30967), split))
    assert herdr.session(REC) == (None, None)
    assert herdr.keep("w1:p1", "codex") == "wait" and not herdr.own_shell("w1:p1")
    with pytest.raises(NotReady, match="starting"):
        herdr.quiet("w1")
    assert multiplexers.track_owner("herdr", "w1:p1", SHELL, WAITING, "codex") is None


@pytest.mark.parametrize("split", [False, True])
def test_herdr_reads_one_codex_under_the_wrapper_though_its_server_shares_the_foreground_group(monkeypatch, split):
    as_herdr(monkeypatch, RUNNING, group(RUNNING, (30964, 30967, 50435), split))
    owner = {"multiplexer": "herdr", "pane": "w1:p1", "pid": 30964, "started": "p"}
    assert herdr.session(REC) == (True, owner)
    assert herdr.keep("w1:p1", "codex") == "wait" and herdr.wrapper_runs("w1:p1") and not herdr.own_shell("w1:p1")
    assert multiplexers.track_owner("herdr", "w1:p1", SHELL, RUNNING, "codex", 30967, [30964, 30967, 50435]) == owner
    herdr.quiet("w1")  # idle after a tool call, in a role: the server, its code-mode-host and its file helper
    RUNNING[31437] = (30967, "sleep 20")  # a turn's tool command runs under the server: work
    try:
        with pytest.raises(NotReady, match="background"):
            herdr.quiet("w1")
    finally:
        del RUNNING[31437]
```


2. In `engine/tests/test_herdr_core.py`, after `test_quiet_passes_only_an_idle_codex_own_children`, add:

```python
def test_quiet_passes_a_codex_server_and_its_idle_children_but_not_its_tool_command(w):
    w.kind = "codex"
    path, a = w.hc_live(w.clone, "muster/7", "run-x", state="done")
    screen = w.hc[a]["foreground"]["pid"]
    sock = "/tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock"
    w.procs[980] = (screen, f'codex app-server -c check_for_update_on_startup=false -c model="m" --listen unix://{sock}')
    w.procs[981] = (980, "/opt/homebrew/Caskroom/codex/0.179.0/bin/codex-code-mode-host --listen grpc+stdio://")
    w.procs[982] = (980, "/opt/homebrew/bin/codex --codex-run-as-fs-helper")
    herdr_core.quiet(path)  # idle again after a tool call, in a role: the probe's tree of 2026-12-20
    w.procs[983] = (980, "sleep 20")  # a turn's tool command runs under the server: work
    with pytest.raises(NotReady, match="background"):
        herdr_core.quiet(path)
    del w.procs[983]
    w.procs[980] = (w.hc[a]["pid"], w.procs[980][1])  # a server that is no child of the Codex screen
    with pytest.raises(NotReady, match="background"):
        herdr_core.quiet(path)
```

3. Run both files and see them fail.
4. In `engine/muster/multiplexers/__init__.py`, after `codex_file_helper`, add:

```python
def codex_server(command):
    """The server line of codex.start as ps shows it: `codex app-server`, then a -c or --disable pair (or the listen
    pair), and `--listen unix://<absolute path>` last and only once. ps joins the argv with spaces, and a pair may hold
    one (a hook's command), so the pairs between are not read word by word: the start line is the engine's own."""
    words = command.split()
    return (len(words) >= 4 and program(words[0]) == "codex" and words[1] == "app-server"
            and words[2] in ("-c", "--disable", "--listen") and words[-2] == "--listen"
            and words[-1].startswith("unix:///") and words.count("--listen") == 1)


def codex_server_child(pid, table):
    """Codex's own server (codex.start) as the direct child of the one Codex screen. It is no second agent and no work
    of its own; its children are judged as the screen's were. The human approved exactly this one (2026-12-21, design
    docs/decisions/2026-12-20-agent-inbox-no-typed-input.md): its parent runs codex and is neither such a server nor the
    file helper."""
    parent, command = table[pid]
    above = table.get(parent, (0, ""))[1]
    return (codex_server(command) and program(above) == "codex" and not codex_server(above)
            and above.split()[1:] != CODEX_FILE_HELPER)
```

   - In `codex_idle_child`, make the return start with `codex_file_helper(pid, table) or codex_server_child(pid, table) or (`. Add to its docstring: "and Codex's own server (codex_server_child), whose code-mode-host and file helper are judged as the screen's were; a tool command under it is work".
   - In `track_owner`, right after `descendants = …`, add:

```python
    servers = {pid for pid, _, command in descendants if codex_server(command) and not codex_server_child(pid, table)}
    if servers and kind not in ("claude", "pi", "omp"):
        return None  # a server whose screen has not started yet (codex.start waits for it), or under anything else
```

   - In `track_owner`, add `and not codex_server_child(pid, table) and pid not in servers` to the `candidates` filter (in a claude, pi or omp pane a server line is the person's own job, never a candidate), and `and not codex_server_child(p, current) and not (kind in ("claude", "pi", "omp") and codex_server(command))` to the `agents` filter.
5. In `engine/muster/multiplexers/tmux.py`:
   - Add `codex_server` and `codex_server_child` to its `from . import (...)` list, in order.
   - In `kind`, right after `observed = …`, add:

```python
    if any(codex_server(command) and not codex_server_child(pid, table) for pid, _, command in observed):
        return "unknown"  # codex.start before its screen runs, or a server of no Codex screen
```

   - Add `and not codex_server_child(pid, table)` to the `candidates` filter.
6. In `engine/muster/multiplexers/herdr.py`:
   - Add `codex_file_helper` and `codex_server_child` to its `from . import (...)` list, in order (`codex_file_helper`, `codex_idle_child`, `codex_server_child`).
   - In `session` (4b), replace `foreground = foreground_processes(address)` with:

```python
    table = processes()
    foreground = [p for p in foreground_processes(address)  # Codex's server and file helper share its process group
                  if not (p.get("pid") in table
                          and (codex_server_child(p["pid"], table) or codex_file_helper(p["pid"], table)))]
```

7. In `engine/AGENTS.md`, section "## tmux ownership", replace the sentence that begins "A pane has one agent;" and ends "Any wider exception is the human's decision." with:

   > A pane has one agent. Two processes with Codex's name do not count. The first is the file helper of a role's Codex (`codex_file_helper` in `muster/multiplexers/__init__.py`: Codex's direct child, that exact command). The second is Codex's own server (`codex_server_child`: `codex app-server … --listen unix://<path>` as the direct child of the Codex screen, which `codex.start` makes; the human's decision of 2026-12-21). The cleanup check (`quiet`) of herdr, herdr-core and orca skips those two and Codex's `codex-code-mode-host` (`codex_idle_child`), and no other Codex child. A tool command under the server is work. Any wider exception is the human's decision.

8. Run the verify, ruff and `bash hooks/glossary.test.sh`. Commit, then append and commit the record line (`Stage 3b T2`).

**Verify:** `bash scripts/test-engine.sh tests/test_codex_tree.py tests/test_herdr_core.py tests/test_herdr_start.py tests/test_tmux_gate.py tests/test_tmux.py tests/test_orca.py`

## Task 3
**The client: Codex's own queue on the same connection, and a Codex started by hand**

- **Exists because:**
  - `follow_up` on a busy thread runs `codex queue --remote` on a second connection. That is not atomic with the client's check, and it caps a text at one argv.
  - A Codex with no server of ours has no address the client accepts, so the human's rule for it (a message by `codex queue`, every other operation refused with why) has no home.
  - `approve` needs an approval id, and no approval id reaches the engine: Approve, one of the six operations, would have no caller.
- **Model:** sonnet
- **Files:**
  - `engine/muster/codex_server.py`
  - `engine/muster/agent_inbox.py` (the `NO_SERVER` text only)
  - `engine/tests/fake_codex_server.py`
  - `engine/tests/test_codex_server.py`
  - `engine/tests/contract/inbox/cases.json`
  - `engine/tests/contract/inbox/README.md`
- **Interfaces taken/given:**
  - Changes `follow_up` (busy: `thread/queue/add`).
  - A hand address `{"socket": None, "pid": None, "started": None, "thread": <id>}` is accepted by all six operations. `start` and `follow_up` go by `codex queue --thread <id> --message=<text>`, with no `--remote`. `steer`, `interrupt`, `approve` and `inspect` answer `("refused", NO_SERVER)`.
  - Gives `agent_inbox.NO_SERVER` (the text lives there so `track` and `status` can name it without importing the client) and `codex_server.NO_SERVER`, the same object.
  - `approve` takes `approval_id=None`: then it answers only when exactly one pending command approval of the thread has exactly the named command (the engine knows no approval id: the hook names none and `inspect` gives none).
  - The public callables stay exactly the six operations (`test_the_client_has_six_operations_with_explicit_arguments`), so helpers are private (`_queue`, `_message_id`).
  - Pattern: the 3a client itself and its case walk in `tests/test_codex_server.py`.

**Steps, test first:**

1. In `engine/tests/contract/inbox/cases.json`, key `codex_client`:
   - **"follow_up busy":** remove `queue`. Set `requests` to `[["thread/read", {"threadId": "<thread>"}], ["thread/queue/add", {"threadId": "<thread>", "clientUserMessageId": "<message>", "input": [{"type": "text", "text": "Then say bye."}]}]]`. `result` stays `["ok", {"ok": true, "queued": true}]`.
   - **"follow_up busy worker report":** the same, with text `<FROM_WORKER><REPORT>`.
   - **"follow_up busy queue fails":** rename it "follow_up busy queue/add has no answer". Drop `queue` and `queue_raises`, add `"silent": ["thread/queue/add"]` to `server`, give it the two requests above, and set result `["uncertain", "no answer"]`.
   - **"follow_up busy queue cannot start":** rename it "follow_up busy queue/add refused". Drop `queue` and `queue_raises`, add `"errors": {"thread/queue/add": "thread not found"}` to `server`, give it the two requests, and set result `["refused", "thread not found"]`.
   - **"follow_up busy text too long for the queue":** delete it.
   - Add these two cases after "approve when two held requests match":

```json
    {
      "name": "approve by its command alone",
      "op": "approve",
      "args": {"approval_id": null, "command": "touch a", "answer": "deny", "origin": "human"},
      "server": {
        "status": "active", "flags": ["waitingOnApproval"], "turn": "t-1",
        "pending": [
          {"itemId": "exec-1", "approvalId": null, "command": "touch a", "kind": "command"},
          {"itemId": "exec-2", "approvalId": null, "command": "touch b", "kind": "command"}
        ]
      },
      "requests": [
        ["thread/read", {"threadId": "<thread>"}],
        ["thread/resume", {"threadId": "<thread>"}],
        ["(answer)", {"id": 0, "result": {"decision": "decline"}}]
      ],
      "result": ["ok", {"ok": true}]
    },
    {
      "name": "approve by its command alone when two pending approvals have it",
      "op": "approve",
      "args": {"approval_id": null, "command": "touch a", "answer": "allow", "origin": "human"},
      "server": {
        "status": "active", "flags": ["waitingOnApproval"], "turn": "t-1",
        "pending": [
          {"itemId": "exec-1", "approvalId": null, "command": "touch a", "kind": "command"},
          {"itemId": "exec-1", "approvalId": "retry-1", "command": "touch a", "kind": "command"}
        ]
      },
      "requests": [
        ["thread/read", {"threadId": "<thread>"}],
        ["thread/resume", {"threadId": "<thread>"}]
      ],
      "result": ["refused", "more than one approval matches"]
    },
```

     Keep the file's own indentation style (the existing cases are written one key per line); the content must be exactly this. `fill` in the test leaves `null` as `None`: check it does, and make it pass `None` through if not.
2. In `engine/tests/test_codex_server.py`:
   - `test_the_codex_client_cases_have_the_contract_shape`: change `len(CASES) == 48` to `49` (one case deleted, two added). Drop `"queue"` and `"queue_raises"` from the allowed case keys, and delete the `queue_raises` assert.
   - `ALLOWED`: add `"thread/queue/add": {"threadId", "clientUserMessageId", "input"}`.
   - `run_case`: add `"<message>": "m-1"` to `names`, and `monkeypatch.setattr(codex_server, "_message_id", lambda: "m-1")`. Remove the `core.run` stand-in, `queued` and `RAISES`. Return `list(result), fake.seen, names, fake.bad`.
   - Update the callers: `result, seen, names, bad = run_case(...)`. Delete the `queued` asserts, and in the allow-list walk the `for argv in queued` block.
   - Replace `test_a_follow_up_text_with_a_nul_raises_before_any_connection` with the cases below. Add `HAND = {"socket": None, "pid": None, "started": None, "thread": THREAD}` beside `THREAD`.

```python
def test_a_codex_started_by_hand_takes_start_and_follow_up_by_codex_queue(monkeypatch):
    ran = []
    monkeypatch.setattr(core, "run", lambda argv, timeout=300, **_: ran.append(argv) or "")
    assert codex_server.follow_up(HAND, "-not a flag", "human") == ("ok", {"ok": True, "queued": True})
    assert codex_server.start(HAND, REPORT, "worker") == ("ok", {"ok": True, "queued": True})
    assert ran == [["codex", "queue", "--thread", THREAD, "--message=-not a flag"],
                   ["codex", "queue", "--thread", THREAD, "--message=" + codex_server.FROM_WORKER + REPORT]]


@pytest.mark.parametrize("fails, result", [(OSError, ("refused", "codex queue could not start")),
                                           (core.CommandError, ("uncertain", "codex queue gave no answer"))])
def test_codex_queue_that_fails_is_refused_or_uncertain(fails, result, monkeypatch):
    def run(argv, timeout=300, **_):
        raise fails("codex queue: a stand-in failure")

    monkeypatch.setattr(core, "run", run)
    assert codex_server.follow_up(HAND, "hello", "human") == result


def test_a_codex_started_by_hand_refuses_every_other_operation_with_why(monkeypatch):
    monkeypatch.setattr(core, "run", lambda *a, **kw: pytest.fail("ran a command"))
    for answer in (codex_server.steer(HAND, "x", "human"), codex_server.interrupt(HAND, "t-1"),
                   codex_server.inspect(HAND), codex_server.approve(HAND, "exec-1", "true", "deny", "human")):
        assert answer == ("refused", codex_server.NO_SERVER)
    assert "started without its server" in codex_server.NO_SERVER


def test_a_queue_text_with_a_nul_or_too_long_is_stopped_before_any_command(monkeypatch):
    monkeypatch.setattr(core, "run", lambda *a, **kw: pytest.fail("ran a command"))
    with pytest.raises(ValueError):
        codex_server.follow_up(HAND, "a\0b", "human")
    assert codex_server.follow_up(HAND, "€" * 40000, "human") == ("refused", "too long for the Codex queue")


def test_a_server_address_with_half_its_identity_raises():
    with pytest.raises(ValueError):
        codex_server.inspect({**HAND, "pid": 5})


def test_an_approve_with_no_id_still_needs_the_command():
    address = {"socket": "/tmp/x.sock", "pid": 5, "started": "s", "thread": THREAD}
    for approval_id, command in ((None, ""), (None, None), ("", "touch a")):
        with pytest.raises(ValueError):
            codex_server.approve(address, approval_id, command, "deny", "human")
    assert codex_server.NO_SERVER is agent_inbox.NO_SERVER
```

   Add `agent_inbox` to the file's `from muster import (...)` list if it is not there, in order.

3. In `engine/tests/fake_codex_server.py`:
   - Add `"thread/queue/add": {"threadId", "clientUserMessageId", "input"}` to `CONTRACT`.
   - In `result`, before the last return, add `if method == "thread/queue/add": return {"queuedSubmission": {"id": "q-1", "input": params["input"], "clientUserMessageId": params["clientUserMessageId"]}}`.
4. Run the file and see it fail.
5. In `engine/muster/codex_server.py`:
   - Add `"thread/queue/add": ("threadId", "clientUserMessageId", "input"),` to `PARAMS`.
   - Change the comment on `QUEUE_BYTES` to `# codex queue (a Codex started by hand) takes the text as one argument; Linux caps one at 128 KiB`.
   - In `engine/muster/agent_inbox.py`, after `MAX_TEXT = …`, add `NO_SERVER = "this Codex was started without its server: only a message reaches it, after its turn"`. In `codex_server.py`, after `NO_AGENT = …`, add `NO_SERVER = agent_inbox.NO_SERVER`.
   - Make `_check` return whether the address is a hand address:

```python
def _check(address):
    """True for a Codex started by hand (socket, pid and started all None), False for a server's address; raises
    ValueError for anything else."""
    if not isinstance(address, dict) or set(address) != {"socket", "pid", "started", "thread"}:
        raise ValueError("an address is {socket, pid, started, thread}")
    path, pid, started, thread = (address[key] for key in ("socket", "pid", "started", "thread"))
    hand = path is None and pid is None and started is None
    if not hand and not (isinstance(path, str) and os.path.isabs(path) and type(pid) is int and 1 < pid < 2**31
                         and isinstance(started, str) and started):
        raise ValueError("an address is {socket, pid, started, thread}")
    try:
        canonical = isinstance(thread, str) and str(uuid.UUID(thread)) == thread
    except ValueError:
        canonical = False
    if not canonical:
        raise ValueError("thread must be a thread id")
    return hand


def _message_id():
    return str(uuid.uuid4())


def _queue(thread, words):
    """A Codex started by hand, with no server of ours: Codex's own `codex queue`, which reaches a plain codex through
    ~/.codex/queue_1.sqlite with no daemon of ours (stage 1; the human's decision 2026-12-21). One argument, so a text
    that starts with - is no flag."""
    if "\0" in words:  # no argument can hold a NUL
        raise ValueError("text must not hold a NUL character")
    if len(words.encode()) > QUEUE_BYTES:
        return "refused", "too long for the Codex queue"
    try:
        core.run(["codex", "queue", "--thread", thread, "--message=" + words], timeout=WAIT)
    except (OSError, ValueError):  # Popen started nothing: no codex binary, or an argument it cannot pass
        return "refused", "codex queue could not start"
    except core.CommandError:  # it ran and exited non-zero, or ran past WAIT and was stopped
        return "uncertain", "codex queue gave no answer"
    return "ok", {"ok": True, "queued": True}
```

   - **`start`:** `hand = _check(address)`; after the `words is None` refusal add `if hand: return _queue(address["thread"], words)`.
   - **`follow_up`:** delete the NUL check and the `codex queue` block. Write it as:

```python
def follow_up(address, text, origin):
    """Deliver text after the running turn: a turn of its own when idle, else Codex's own queue of the thread on this
    same connection. A Codex started by hand: codex queue."""
    hand = _check(address)
    words = _words(text, origin)
    if words is None:
        return "refused", "not a report line"
    if hand:
        return _queue(address["thread"], words)

    def body(server):
        if _status(server)[0] == "idle":
            return _begin(server, words)
        # Live 2026-12-20 (codex 0.179.0, twice): on a busy thread the server answers {"queuedSubmission": …} and the text
        # is answered after the running turn, with no other action. It is only in the --experimental schema.
        server.act("thread/queue/add", threadId=server.thread, clientUserMessageId=_message_id(),
                   input=[{"type": "text", "text": words}])
        return "ok", {"ok": True, "queued": True}

    return _run(address, body)
```

   - **`steer`:** write its first line `hand = _check(address)`; after the `words is None` refusal, add `if hand: return "refused", NO_SERVER`.
   - **`interrupt`:** write its first line `hand = _check(address)`; after the turn check (the `ValueError`), add `if hand: return "refused", NO_SERVER`.
   - **`inspect`:** write its first line `hand = _check(address)`, then `if hand: return "refused", NO_SERVER`.
   - **`approve`:** write it as:

```python
def approve(address, approval_id, command, answer, origin):
    """Allow or deny the one pending command approval the caller names: by its approval id and the exact command the
    person was shown, or, with approval_id None, by that exact command alone (the engine: a hook names no approval id,
    stage 3b). Only the person approves."""
    hand = _check(address)
    if ((approval_id is not None and (not isinstance(approval_id, str) or not approval_id))
            or not isinstance(command, str) or not command
            or answer not in tuple(ANSWERS) or origin not in agent_inbox.ORIGINS):
        raise ValueError("approve needs an approval id or None, the command, allow or deny, and an origin")
    if origin != "human":  # docs/decisions/2026-12-14-agent-cannot-answer-a-permission-request.md
        return "refused", "approve: only the person"
    if hand:
        return "refused", NO_SERVER

    def body(server):
        if _status(server)[1] != "approval":  # so a role, which never asks, never gets a thread/resume
            raise _Refused("no approval waits")
        server.read("thread/resume", threadId=server.thread)  # the server then replays its pending requests here
        held = server.asked(APPROVAL)
        if not held:
            raise _Refused("no approval waits")
        named = [message for message in held
                 if (approval_id is None or _approval_id(message["params"]) == approval_id)
                 and message["params"].get("kind") in (None, "command") and message["params"].get("command") == command]
        if not named:
            raise _Refused("not the pending approval")
        if len(named) > 1:
            raise _Refused("more than one approval matches")
        server.give(named[0]["id"], ANSWERS[answer])  # to that request's own id; no other request is answered
        return "ok", {"ok": True}

    return _run(address, body)
```
   - Update the module docstring: the client also runs `codex queue` for a Codex started by hand.
6. In `engine/tests/contract/inbox/README.md`, section "### Operations for codex":
   - Replace the first paragraph's last sentence "Stage 3a adds the client only; no caller uses it yet." with "Stage 3b's callers reach it through `agent_inbox.deliver`."
   - Add the row `| \`thread/queue/add\` | \`threadId\`, \`clientUserMessageId\`, \`input\` |` to the method table.
   - Replace the follow_up row's busy cell with: "`thread/queue/add` on the same connection, with a fresh `clientUserMessageId`; `{"ok":true,"queued":true}`; no answer → `uncertain: "no answer"`; an error answer → refused with the server's words".
   - Replace the paragraph "**Not atomic:** …" with:
     > **A Codex started by hand:** its address is `{"socket": null, "pid": null, "started": null, "thread": <id>}`. `start` and `follow_up` run `codex queue --thread <id> --message=<text>` (one argument; over 100000 UTF-8 bytes → `refused: "too long for the Codex queue"`; a NUL raises; no `codex` → `refused: "codex queue could not start"`; a failure or no exit in 10 s → `uncertain: "codex queue gave no answer"`). Every other operation is `refused` with `NO_SERVER`.
   - In "**Results:**", drop "for `follow_up` that includes a text with a NUL character, which no `codex queue` argument can carry" and say the NUL rule is for a Codex started by hand.
   - In "**Cases:**", drop the words about `queue` and `queue_raises`, and add `<message>` (the `clientUserMessageId`) to the placeholders.
   - In the approve row, replace "It answers only when exactly one held request has the named approval id," with "It answers only when exactly one held request has the named approval id (or, when the caller names none, any id),".
   - At the end of the bullet "**Approval id and command:**", add: "The engine names no approval id (stage 3b: Codex's PermissionRequest hook and `inspect` give none), so it names the command alone; then a first request and its sandbox retry with the same command are `refused: "more than one approval matches"`, and the person answers in the terminal."
7. Run the verify and ruff. Commit, then append and commit the record line (`Stage 3b T3`).

**Verify:** `bash scripts/test-engine.sh tests/test_codex_server.py tests/test_agent_inbox.py`

## Task 4
**The address from the hook: `hooks/track.sh` walks through the server and `track.hooked` stores it**

- **Exists because:** under the server, a hook's parent is `codex app-server`, not a shell, so the reporter walk stops there. `foreground_reporter` then fails, and herdr, herdr-core and Orca drop every Codex event (probe Q2). The engine would also never learn the server's socket, pid and start time for a Full access session.
- **Model:** sonnet
- **Files:** `hooks/track.sh` and `hooks/track.test.sh` (only when the check of step 1 fails), `engine/muster/track.py`, `engine/tests/test_track_reply.py`.
- **Interfaces taken/given:**
  - A Codex event carries `"codex": {"socket": <listen path>, "pid": <server pid>, "started": <its ps lstart text>}`.
  - `track.hooked` saves it as the session file's `codex` once `start_time(pid) == started`. The thread is the session file's `session`.
  - The hook text is the forge-side plan's Task 4, byte for byte: both branches carry the same text for `hooks/track.sh` and `hooks/track.test.sh`, so the second to merge has no conflict there.
  - Pattern: how `inbox` and `outbox` travel (`hooks/track.sh` → `muster hook` → `track.hooked`), and the `pid`/`started` check in `hooked`.

**Steps, test first:**

1. Check first: run `grep -q server_hop hooks/track.sh`.
   - If it succeeds, the forge-side plan merged first: change nothing in `hooks/track.sh` and `hooks/track.test.sh`, run `bash hooks/track.test.sh` once (it must pass), and go to step 3.
   - If it fails, do step 2.
2. The hook change, copied byte for byte from the forge-side plan's Task 4 (`.claude/worktrees/codex-server-start-forge/docs/plans/2026-12-21-codex-server-start-forge.md`, its steps 1 and 2, as they stood on 2026-12-21). Do its two steps in order; its "Verify command" is this task's `bash hooks/track.test.sh`:

  1. In `hooks/track.test.sh`, right after line 180 (`rm "$t/bin/ps"`, after the "unproven Codex hook" case at line 179), add:

     ```bash
     # a server-started Codex (codex-start.sh, or the engine): the hook runs under `codex app-server … --listen unix://<socket>`, the child of
     # the Codex screen; the reporter walks through that one server to the screen, and the event carries the server's address
     server_pid=$(sleep 30 >/dev/null 2>&1 & echo $!)  # not a job of this shell: its end prints nothing
     sock="$t/codex-0123.sock"
     cat > "$t/bin/ps" <<'EOF'
     #!/usr/bin/env bash
     case "$*" in
       "-o ppid= -o comm= -p $SERVER_PID") printf '%s /opt/homebrew/bin/codex\n' "$OWNER_PID" ;;
       "-o ppid= -o comm= -p "*) printf '%s /bin/sh\n' "$SERVER_PID" ;;
       "-ww -o command= -p $SERVER_PID") printf '%s\n' "$SERVER_LINE" ;;
       "-ww -o command= -p $OWNER_PID") printf '%s\n' "$SCREEN_LINE" ;;
       "-o comm= -p $OWNER_PID") printf '/opt/homebrew/bin/codex\n' ;;
       *) exec "$REAL_PS" "$@" ;;
     esac
     EOF
     chmod +x "$t/bin/ps"
     export SCREEN_LINE="codex --remote unix://$sock --dangerously-bypass-approvals-and-sandbox -m x -- fix the login" \
       SERVER_PID="$server_pid" SOCK="$sock" SERVER_LINE="codex app-server -c check_for_update_on_startup=false -c model=\"x\" --listen unix://$sock"
     HCGET="$moved" HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}"
     sed -n 2p "$log" | jq -e --argjson pid "$owner_pid" --argjson s "$server_pid" --arg sock "$sock" \
       '.pid == $pid and .codex.pid == $s and .codex.socket == $sock and (.codex.started | length > 0)' >/dev/null \
       || bad "a server-started Codex hook: $(sed -n 2p "$log")"
     # the screen's first prompt (after "--", on the same ps line) may hold the words "codex app-server"
     SCREEN_LINE="codex --remote unix://$sock --dangerously-bypass-approvals-and-sandbox -- start codex app-server now" HCGET="$moved" \
       HC_TERMINAL_ID=t9 fire Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}"
     sed -n 2p "$log" | jq -e --argjson s "$server_pid" '.codex.pid == $s' >/dev/null || bad "a prompt with app-server in it: $(sed -n 2p "$log")"
     SCREEN_LINE="codex app-server --listen unix://$sock" HCGET="$moved" HC_TERMINAL_ID=t9 \
       none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}" "a server whose parent is a server"
     SERVER_LINE="codex app-server --listen unix://$sock --listen unix://$sock" HCGET="$moved" HC_TERMINAL_ID=t9 \
       none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}" "a second listen is no server of ours"
     SERVER_LINE="codex app-server proxy --sock $sock" HCGET="$moved" HC_TERMINAL_ID=t9 \
       none Stop "{\"cwd\":\"$w\",\"agent\":\"codex\",\"turn_id\":\"owner\"}" "another app-server command"
     kill "$server_pid" 2>/dev/null; rm "$t/bin/ps"
     ```

     The lines go at column 0 of the test file. Run `bash hooks/track.test.sh`: it fails with "a server-started Codex hook".
  2. In `hooks/track.sh`, replace lines 24-31 (from `native_reporter="$(jq -r '.pid // empty'` to the `fi` that ends the walk) with:

     ```bash
     native_reporter="$(jq -r '.pid // empty' <<<"$payload")"
     # A server-started Codex (codex-start.sh, or the engine): hook shell -> `codex app-server … --listen unix://<socket>` -> the Codex screen
     # (the pane's own process; probe 2026-12-20). Exactly one such hop is walked, and only when its parent is codex and is
     # neither such a server nor the file helper.
     codex_server="" codex_socket=""
     server_hop() {
       local line up upline
       [ -z "$codex_server" ] || return 1
       line="$(ps -ww -o command= -p "$1")"
       up="$(ps -o comm= -p "$2")"
       [ "${up##*/}" = codex ] || return 1
       upline="$(ps -ww -o command= -p "$2")"
       # The screen's own program and first words only: its first prompt follows "--" on the same line.
       [[ "$upline" =~ ^([^\ ]*/)?codex\ app-server\  ]] && return 1
       [[ "$upline" =~ ^([^\ ]*/)?codex\ --codex-run-as-fs-helper$ ]] && return 1
       case "$line" in *" --listen "*" --listen "*) return 1 ;; esac
       [[ "$line" =~ ^([^\ ]*/)?codex\ app-server\ (-c|--disable|--listen)\  ]] || return 1
       [[ "$line" =~ \ --listen\ unix://(/[^\ ]+)$ ]] || return 1
       codex_socket="${BASH_REMATCH[1]}"
       codex_server="$1"
     }
     if [ -z "$native_reporter" ]; then
       native_reporter="$PPID"
       for _ in 1 2 3 4; do
         read -r parent command <<<"$(ps -o ppid= -o comm= -p "$native_reporter")"
         case "${command##*/}" in
           sh|bash|zsh|dash|fish) native_reporter="$parent" ;;
           codex) server_hop "$native_reporter" "$parent" && native_reporter="$parent"; break ;;
           *) break ;;
         esac
       done
     fi
     ```

     In `foreground_reporter`, replace the `case` line (line 38) with:

     ```bash
         case "${command##*/}" in
           sh|bash|zsh|dash|fish) current="$parent" ;;
           *) if [ -n "$codex_server" ] && [ "$current" = "$codex_server" ]; then current="$parent"; else return 1; fi ;;
         esac
     ```

     After line 45 (`foreground_reporter "$native_reporter" && reporter_proven=1`), add:

     ```bash
     if [ -n "$codex_server" ]; then  # the client's address (muster/codex_server.py); the thread is the payload's session_id
       codex_started="$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$codex_server" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
       [ -z "$codex_started" ] || payload="$(jq -c --arg s "$codex_socket" --argjson p "$codex_server" --arg t "$codex_started" \
         '.codex = {socket: $s, pid: $p, started: $t}' <<<"$payload")"
     fi
     ```

     The lines of each block go at the column shown after the list indent is removed (column 0, or 4 spaces inside `foreground_reporter`).

3. In `engine/tests/test_track_reply.py`:
   - Change the import from `tests.test_track_sessions` to `QUESTION, hook, saved`.
   - After the `TMUX = …` line, add:

```python
THREAD = "01a29439-9495-7851-8bba-74ca7ba5ae45"
SERVER = {"socket": "/tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock", "pid": os.getpid(), "started": "STARTED"}


def test_a_codex_hook_with_its_server_saves_the_address(card, monkeypatch):
    monkeypatch.setattr(track, "start_time", lambda pid: "STARTED")
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD, codex=SERVER)
    assert saved(card, THREAD)["codex"] == SERVER and saved(card, THREAD)["session"] == THREAD
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id="s2", codex={**SERVER, "started": "OTHER"})
    assert "codex" not in saved(card, "s2")  # another process now has that pid: no address
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id="s3", codex={**SERVER, "socket": "x.sock"})
    assert "codex" not in saved(card, "s3")
```

4. Run `bash scripts/test-engine.sh tests/test_track_reply.py` and see the new test fail.
5. In `engine/muster/track.py`, `hooked`, right after the `if all(isinstance(folder, str) …)` block for `inbox`/`outbox`, add:

```python
        server = payload.get("codex")  # a server-started Codex (hooks/track.sh): the client's address with "session"
        if (isinstance(server, dict) and isinstance(server.get("socket"), str) and os.path.isabs(server["socket"])
                and type(server.get("pid")) is int and isinstance(server.get("started"), str)
                and start_time(server["pid"]) == server["started"]):
            saved["codex"] = {key: server[key] for key in ("socket", "pid", "started")}
```

6. Run the verify. Commit, then append and commit the record line (`Stage 3b T4`; say in it whether step 2 ran).

**Verify:** `bash hooks/track.test.sh && bash scripts/test-engine.sh tests/test_track_reply.py`

## Task 5
**One send seam: `agent_inbox.deliver` and `usable` for every kind**

- **Exists because:**
  - Seven call sites send by `agent_inbox.send(inbox, outbox, …)` (`launcher.py` `prompt_by_inbox`, `track.py` `reply`, `message`, `interrupt` twice, `decisions.py` `_send_inbox` and `_send`). Without one seam each would grow its own Codex branch, and a missed one would keep typing.
  - A server whose screen has ended stays alive with parent 1 (F1). A message to it would reach a thread no pane shows, so such a server must count as no inbox before the client is called.
- **Model:** sonnet
- **Files:** `engine/muster/agent_inbox.py`, `engine/tests/test_agent_inbox.py`.
- **Interfaces taken/given:**
  - Gives `agent_inbox.TAKES = (*KINDS, "codex")`.
  - Gives `agent_inbox.served(server)`: `server` (`{socket, pid, started}`) is Codex's own server under a live Codex screen now (`multiplexers.codex_server_child` on the current process table). Tests patch it.
  - Gives `agent_inbox.usable(record, kind=None)` (the old one-argument call keeps its meaning). For codex: with a `codex` key, `served`; with none (a Codex started by hand), a `session`.
  - Gives `agent_inbox.deliver(kind, record, op, *, origin=None, text=None, turn=None, session=None, answer=None, wait=10.0)` → `("ok"|"refused"|"uncertain", detail)`. For `op == "approve"` (codex only), `text` is the exact command and `answer` is `"allow"` or `"deny"`; the client is called with no approval id.
  - The record is a session file, a launch record or a `decisions.run_of` dict.
  - For codex, the thread is `session`, else `record["codex"]["thread"]`, else `record["session"]`. A record with no `codex` key is a Codex started by hand (the client's hand address).
  - A muster with no `websockets` package: `deliver` for codex answers `("refused", "this muster has no websockets package: install muster again")`.
  - Takes the Task 3 client and `codex_server_child` (Task 2).
  - Pattern: `agent_inbox.send` and its results.

**Steps, test first:**

1. Add to `engine/tests/test_agent_inbox.py` (add `import os`, `import subprocess`, `import sys` at the top if missing, and `multiplexers` to the `from muster import …` line, all in isort order):

```python
THREAD = "01a29439-9495-7851-8bba-74ca7ba5ae45"
SERVER = {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": "STARTED"}
HAND = {"socket": None, "pid": None, "started": None, "thread": THREAD}
NO_WEBSOCKETS = ("refused", "this muster has no websockets package: install muster again")


@pytest.fixture
def client(monkeypatch):
    from muster import codex_server

    seen = []
    for name in ("start", "follow_up", "steer", "interrupt", "approve", "inspect"):
        monkeypatch.setattr(codex_server, name, lambda *args, name=name: seen.append((name, *args)) or ("ok", {"ok": True}))
    monkeypatch.setattr(agent_inbox, "served", lambda server: server.get("pid") == os.getpid())
    return seen


def test_codex_goes_by_its_server_at_the_thread_of_its_session(client):
    record, address = {"codex": SERVER, "session": THREAD}, {**SERVER, "thread": THREAD}
    assert agent_inbox.deliver("codex", record, "start", origin="human", text="hi") == ("ok", {"ok": True})
    agent_inbox.deliver("codex", record, "follow_up", origin="worker", text="r")
    agent_inbox.deliver("codex", record, "steer", origin="coordinator", text="s")
    agent_inbox.deliver("codex", record, "interrupt", turn="t-1")
    agent_inbox.deliver("codex", record, "inspect")
    agent_inbox.deliver("codex", record, "approve", origin="human", text="touch a", answer="deny")
    assert client == [("start", address, "hi", "human"), ("follow_up", address, "r", "worker"),
                      ("steer", address, "s", "coordinator"), ("interrupt", address, "t-1"), ("inspect", address),
                      ("approve", address, None, "touch a", "deny", "human")]


def test_a_launch_names_its_thread_in_its_server_or_by_session(client):
    agent_inbox.deliver("codex", {"codex": {**SERVER, "thread": THREAD}}, "inspect")
    agent_inbox.deliver("codex", {"codex": SERVER}, "inspect", session=THREAD)
    assert client == [("inspect", {**SERVER, "thread": THREAD})] * 2


def test_a_codex_started_by_hand_gets_the_hand_address(client):
    agent_inbox.deliver("codex", {"session": THREAD}, "follow_up", origin="human", text="hi")
    assert client == [("follow_up", HAND, "hi", "human")]


def test_codex_with_no_thread_or_no_live_server_is_refused_before_the_client(client):
    assert agent_inbox.deliver("codex", {"codex": SERVER}, "inspect") == ("refused", "no live agent at this inbox")
    assert agent_inbox.deliver("codex", {"codex": {"socket": "/tmp/x.sock"}, "session": THREAD}, "inspect") == (
        "refused", "no live agent at this inbox")
    assert client == []


def test_other_kinds_go_by_their_file_inbox(monkeypatch):
    sent = []
    monkeypatch.setattr(agent_inbox, "send", lambda *args, **kw: sent.append((args, kw)) or ("ok", {"ok": True}))
    agent_inbox.deliver("pi", {"inbox": "/i", "outbox": "/o"}, "start", origin="human", text="x", session="s1")
    assert sent == [(("/i", "/o", "start"), {"origin": "human", "text": "x", "turn": None, "session": "s1", "wait": 10.0})]


def test_codex_is_usable_only_while_its_server_is_the_child_of_a_live_screen(monkeypatch):
    line = "codex app-server -c a=1 --listen unix:///tmp/x.sock"
    under_screen = {900: (1, "codex -m m --remote unix:///tmp/x.sock"), os.getpid(): (900, line)}
    left_behind = {os.getpid(): (1, line)}  # the screen ended and the pane's shell stayed (live 2026-12-21)
    monkeypatch.setattr(multiplexers, "processes", lambda: under_screen)
    assert agent_inbox.usable({"codex": SERVER}, "codex")
    monkeypatch.setattr(multiplexers, "processes", lambda: left_behind)
    assert not agent_inbox.usable({"codex": SERVER}, "codex")
    assert agent_inbox.deliver("codex", {"codex": SERVER, "session": THREAD}, "inspect") == (
        "refused", "no live agent at this inbox")
    dead = subprocess.Popen(["true"])
    dead.wait()
    assert not agent_inbox.usable({"codex": {**SERVER, "pid": dead.pid}}, "codex")
    assert agent_inbox.usable({"session": THREAD}, "codex")
    assert not agent_inbox.usable({}, "codex")
    assert agent_inbox.TAKES == ("pi", "omp", "claude", "codex")


def test_a_muster_without_websockets_refuses_codex_with_why(monkeypatch):
    import muster

    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    monkeypatch.delattr(muster, "codex_server", raising=False)
    monkeypatch.setitem(sys.modules, "muster.codex_server", None)  # its import now raises ImportError
    assert agent_inbox.deliver("codex", {"codex": SERVER, "session": THREAD}, "inspect") == NO_WEBSOCKETS
```

2. Run it and see it fail.
3. In `engine/muster/agent_inbox.py`, after `OPS = …`, add `TAKES = (*KINDS, "codex")  # every kind that takes a message with no typed input: KINDS by a file inbox, codex by its server`. Replace `usable`, and add `served` before it and `deliver` after `send`:

```python
def served(server):
    """Whether server ({socket, pid, started}: a Codex launch's or session's) is Codex's own server under a live Codex
    screen now (multiplexers.codex_server_child). A server whose screen ended while the pane's shell stayed lives on with
    parent 1 and its socket (live 2026-12-21): it is no inbox. The client checks the start time at its connection."""
    from . import multiplexers  # lazy, as track is in ready

    pid = server.get("pid") if isinstance(server, dict) else None
    if type(pid) is not int:
        return False
    table = multiplexers.processes()
    return pid in table and multiplexers.codex_server_child(pid, table)


def usable(record, kind=None):
    """Whether the agent of record takes a message now. A file inbox: its reader is ready. kind "codex": its server is
    the child of its live screen (served), or, started by hand (no "codex" key), it has a thread for codex queue."""
    if kind == "codex":
        server = record.get("codex")
        return bool(record.get("session")) if server is None else served(server)
    return bool(record.get("inbox") and record.get("outbox") and ready(record["outbox"]) is not None)
```

```python
def deliver(kind, record, op, *, origin=None, text=None, turn=None, session=None, answer=None, wait=10.0):
    """One operation to the agent of record, the way its kind takes it; answers as send does. codex: its server, by
    muster/codex_server.py, at record["codex"] (socket, pid, started) and the thread session, else record["codex"]
    ["thread"] (a launch), else record["session"] (a session file). A Codex started by hand has no "codex" key; the
    client takes start and follow_up for it by codex queue and refuses the rest with why. approve: text is the exact
    command the person was shown, answer allow or deny; no approval id reaches the engine. Every other kind: its file
    inbox (send)."""
    if kind != "codex":
        return send(record.get("inbox"), record.get("outbox"), op, origin=origin, text=text, turn=turn, session=session,
                    wait=wait)
    try:
        from . import codex_server  # lazy: it imports this module, and an install without websockets fails here
    except ImportError:
        return "refused", "this muster has no websockets package: install muster again"
    server = record.get("codex")
    thread = session or (server or {}).get("thread") or record.get("session")
    if not thread or (server is not None and not served(server)):
        return "refused", codex_server.NO_AGENT
    server = server or {}
    address = {"socket": server.get("socket"), "pid": server.get("pid"), "started": server.get("started"),
               "thread": thread}
    if op == "inspect":
        return codex_server.inspect(address)
    if op == "interrupt":
        return codex_server.interrupt(address, turn)
    if op == "approve":
        return codex_server.approve(address, None, text, answer, origin)
    if op in ("start", "follow_up", "steer"):
        return getattr(codex_server, op)(address, text, origin)
    raise ValueError(f"unknown op {op!r}")
```

   Update the module docstring's first sentence: "The sender of the agent inbox (pi, omp and claude) and the one seam for every kind (deliver: codex by its server)".
4. Run the verify and ruff. Commit, then append and commit the record line (`Stage 3b T5`).

**Verify:** `bash scripts/test-engine.sh tests/test_agent_inbox.py tests/test_codex_server.py`

## Task 6
**The fake worlds stand in for Codex's server**

- **Exists because:** the flips in Tasks 7, 8, 10, 11 and 12 start Codex in fake worlds (fake_herdr, fake_herdr_core, fake_orca, the tmux gate World). Without a stand-in, every Codex launch and message test would try a real socket (lesson of PR #826: the fake-world change is its own task before the flip).
- **Model:** sonnet
- **Files:** `engine/tests/fake_inbox.py`, `engine/tests/fake_orca.py` (the typed exec branch only), `engine/tests/test_tmux_gate.py` (World only), new `engine/tests/test_fake_codex.py`.
- **Interfaces taken/given:**
  - Takes `CODEX_START` and `codex.start` (Task 1) and the client's operations (Task 3).
  - Gives:
    - `fake_inbox.codex_socket(words)` and `fake_inbox.codex_screen(words)` (the screen's argv of a Codex start line, or None);
    - fake_orca's typed `exec env` line of a Codex start runs the screen in the world's process table, as the real `exec` of the start line does;
    - `started()` registers a Codex start line's socket as a reader and gives a start argument brief to `made.on_submit` when the world has one;
    - `install()` patches `agent_inbox.served` to be true for a world agent's socket (and the real check for any other), and makes `codex_server.start/follow_up/steer/interrupt/approve/inspect` answer for a world agent's socket, as the inbox stand-in does (calls, commands, take, busy, crash points), and passes every other address to the real client;
    - `serve()` reads `("claude", "codex")` by default and `wire()` all four kinds.
  - The tmux gate World's `codex` stand-in program serves `app-server` (records `server.json`, binds the socket, exits after 2 s).
  - Pattern: the inbox stand-in in `tests/fake_inbox.py` (`ours`, `send`).

**Steps, test first:**

1. Write `engine/tests/test_fake_codex.py`:

```python
"""The fake worlds' stand-in for Codex's server (tests/fake_inbox.py): a Codex that a world started with codex.start
takes the client's operations there, as pi, omp and Claude take their inbox stand-in's."""
from muster import codex, codex_server
from tests import fake_inbox


class Tiny:
    """The least of a fake world that the stand-in needs."""
    kind = "codex"

    def __init__(self):
        self.calls, self.taken = [], []

    def reading(self, where):
        return True

    def busy(self, where):
        return bool(self.taken)

    def take(self, where, text):
        self.taken.append((where, text))
        return "ok", {"ok": True}


def test_a_codex_started_with_its_server_takes_the_clients_operations_in_the_world():
    world = Tiny()
    fake_inbox.serve(world, ("codex",))
    argv = codex.start("m", ["hook"], None, cwd="/w", socket="/tmp/s.sock", log="/tmp/s.log")
    assert fake_inbox.codex_socket(argv) == "/tmp/s.sock"
    fake_inbox.started(world, "pane-1", [*argv, "--", "the brief"])
    address = {"socket": "/tmp/s.sock", "pid": 1, "started": "x", "thread": "s1"}
    assert codex_server.inspect(address)[1]["state"] == "idle"
    assert codex_server.follow_up(address, "more", "human") == ("ok", {"ok": True})
    assert world.taken == [("pane-1", "more")] and world.commands[-1] == ("follow_up", "human", "more")
    assert codex_server.inspect(address)[1]["state"] == "busy"
    assert world.calls[-1] == ["inbox", "inspect", "pane-1"]
    assert codex_server.approve(address, None, "touch a", "deny", "human") == ("ok", {"ok": True})
    assert world.commands[-1] == ("approve", "human", None)


def test_the_screen_of_a_codex_start_line_is_what_its_shell_execs():
    argv = codex.start("m", ["hook"], None, cwd="/w", socket="/tmp/s.sock", log="/tmp/s.log")
    assert fake_inbox.codex_screen([*argv, "--", "the brief"]) == [
        *codex.command("m", ["hook"], None, None, "/w"), "--remote", "unix:///tmp/s.sock", "--cd", "/w",
        "--", "the brief"]
    assert fake_inbox.codex_screen(["codex", "-m", "m"]) is None
```

2. Run it and see it fail.
3. In `engine/tests/fake_inbox.py`:
   - Add `import muster.codex_server as codex_server` after `import muster.agent_inbox as agent_inbox`, and `from muster.multiplexers import CODEX_START` after the `import muster…` lines.
   - Change `serve`'s default to `reads=("claude", "codex")` and `wire` to `("claude", "pi", "omp", "codex")`.
   - Add `codex_socket` and extend `started`:

```python
def codex_socket(words):
    """The socket that a Codex start line names (codex.start: /bin/sh -c CODEX_START sh <socket> …), or None."""
    return next((words[i + 2] for i, word in enumerate(words[:-2]) if word == CODEX_START), None)


def codex_screen(words):
    """The screen's argv of a Codex start line (what its shell execs once the server listens): the words after
    CODEX_START, "sh", the socket, the log, the count n and the n server pairs. None for any other argv."""
    i = next((i for i, word in enumerate(words) if word == CODEX_START), None)
    return None if i is None else words[i + 5 + int(words[i + 4]):]


def started(made, where, words):
    """An agent started in where (a pane, a terminal) with these words reads the inbox they name; a Codex started with
    its server takes the client's operations, and its brief when it is the start argument."""
    outbox = next((w.split("=", 1)[1].rstrip(";") for w in words if w.startswith("MUSTER_OUTBOX=")), None)  # export …; exec …
    if outbox:
        made.readers[outbox] = where
    socket = codex_socket(words)
    if socket:
        made.readers[socket] = where
        if len(words) > 1 and words[-2] == "--" and getattr(made, "on_submit", None):
            made.on_submit(words[-1])  # the prompt hook's receipt of the start argument
```

   - In `install`, before the two `monkeypatch.setattr` lines, add:

```python
    def codex_ours(address):
        return (world is not None and "codex" in world.reads and isinstance(address, dict)
                and address.get("socket") in world.readers and world.reading(world.readers[address["socket"]]))

    def stand_in(op, real):
        def call(address, *args):
            if not codex_ours(address):
                return real(address, *args)
            where = world.readers[address["socket"]]
            text = args[0] if op in ("start", "follow_up", "steer") else None
            argv = ["inbox", op, where, *([text] if text else [])]
            if getattr(world, "crash", None) and world.crash(argv):
                raise KeyboardInterrupt
            world.calls.append(argv)
            world.commands.append((op, args[1] if text is not None else None, text))
            if text is not None:
                outcome = world.take(where, text)
            elif op == "inspect":
                outcome = "ok", {"ok": True, "session": address["thread"], "turn": "t-1", "waiting": None,
                                 "state": "busy" if world.busy(where) else "idle"}
            else:
                outcome = "ok", {"ok": True}
            if getattr(world, "crash_after", None) and world.crash_after(argv):
                world.crash_after = None
                raise KeyboardInterrupt
            return outcome
        return call

    real_served = agent_inbox.served
    monkeypatch.setattr(agent_inbox, "served", lambda server: codex_ours(server) or real_served(server))
    for op in ("start", "follow_up", "steer", "interrupt", "approve", "inspect"):
        monkeypatch.setattr(codex_server, op, stand_in(op, getattr(codex_server, op)))
```

   In `stand_in`, an approve call has `args == (approval_id, command, answer, origin)`: write `world.commands.append(("approve", args[3], None))` for it in place of the general line, and answer `("ok", {"ok": True})`.
   - In `engine/tests/fake_orca.py`, in the typed `exec` branch, right after the `while argv and "=" in argv[0]: argv.pop(0)` loop, add `argv = fake_inbox.codex_screen(argv) or argv  # a Codex start line: its shell execs the screen`.

4. In `engine/tests/test_tmux_gate.py`, `World.__init__`: write the `codex` program with an `app-server` branch, and write the others as now:

```python
        for kind in KINDS:
            program = tmp_path / kind
            server = ("if sys.argv[1:2] == ['app-server']:\n"  # codex.start's server: binds its socket, then ends
                      f"    json.dump(sys.argv, open({str(tmp_path / 'server.json')!r}, 'w'))\n"
                      "    import socket, time\n"
                      "    socket.socket(socket.AF_UNIX).bind(sys.argv[-1][len('unix://'):])\n"
                      "    time.sleep(2)\n"
                      "    sys.exit(0)\n") if kind == "codex" else ""
            program.write_text(f"#!{sys.executable}\nimport json, sys\n{server}"
                               f"json.dump(sys.argv, open({str(self.out)!r}, 'w'))\n")
            program.chmod(0o755)
```

5. Run the verify and the whole suite once (the stand-in must change nothing yet). Commit, then append and commit the record line (`Stage 3b T6`).

**Verify:** `bash scripts/test-engine.sh tests/test_fake_codex.py tests/test_tmux_gate.py tests/test_launch.py tests/test_launch_orca.py`

## Task 7
**The engine starts every Codex with its server, saves its socket and server, and removes the link at close**

- **Exists because:**
  - Today `launcher.take_tmux` and `take_agent` start bare `codex.command(...)`. No Codex has a server for the client, and the launch record names no address.
  - A server outlives a screen that ended while the pane's shell stayed (F1). Without an end at close, each such launch leaves a server and its socket behind.
- **Model:** sonnet
- **Files:**
  - `engine/muster/launcher.py`
  - `engine/muster/stopping.py`
  - `engine/tests/fake_inbox.py` (the listener stand-in)
  - `engine/tests/test_tmux_gate.py`
  - `engine/tests/test_launch.py`
  - `engine/tests/test_stopping.py`
- **Interfaces taken/given:**
  - Gives:
    - `launcher.agent_argv(rec, save, hook)`;
    - `launcher.codex_listener(path) -> (pid, started) | None`;
    - `launcher.bind_codex(rec, save)`, called once in `ensure`, just before `send_prompt`, on every path (a first start, a recovery, a resend);
    - `stopping.end_codex_server(rec)`: ends a launch's server that its screen left behind and removes the listen link;
    - the launch record's `codex: {"socket", "pid", "started"}` beside `inbox`/`outbox`.
  - The socket is `relay.sockets() / "codex-<16 hex of sha256(realpath of settings)>.sock"`, made once per launch. The log is `<settings>.codex.log` in the run folder (beside `settings-N.json`, outside every role's writes).
  - `stopping.close_session` calls `end_codex_server` once the session is gone (and when the record has no pane). It acts only on a link in `relay.sockets()` named `codex-<16 hex>.sock`, and only on a server that is not the child of a live Codex screen. The run folder, like the inbox folders, stays.
  - Takes `codex.start` (Task 1), the ownership rules (Task 2) and the World stub (Task 6).
  - Pattern: `plain_inbox` (made once, kept in the record) and the `identity` save in `take_tmux`.

**Steps, test first:**

1. In `engine/tests/test_tmux_gate.py`:
   - Add `import os` and `relay` to the `from muster import (...)` line, in order.
   - In `World.__init__`, add `monkeypatch.setattr(launcher, "codex_listener", lambda path: (os.getpid(), "p"))`.
   - In `World.rec`, at the start, add for codex a socket bind probe that calls `pytest.skip("this sandbox refuses a Unix socket bind")` on `PermissionError` (as `tests/test_codex_server.py:needs_socket` does).
   - Add:

```python
def test_codex_starts_with_its_server_in_one_pane_and_saves_its_address(world, monkeypatch):
    prove(monkeypatch, ("codex", "plain"))
    rec = world.rec("codex")
    start = world.launch

    def launch(*args, **kwargs):
        pane = start(*args, **kwargs)
        world.receipt(rec)
        return pane

    monkeypatch.setattr(tmux, "launch_direct", launch)
    assert world.ensure(rec) == "working"
    socket = world.saved["codex"]["socket"]
    assert Path(socket).parent == relay.sockets() and len(socket.encode()) < 104
    assert world.saved["codex"] == {"socket": socket, "pid": os.getpid(), "started": "p"}
    assert world.starts[0][-6:] == ["--remote", f"unix://{socket}", "--cd", str(world.dir), "--", rec["text"]]
    server = json.loads((world.dir / "server.json").read_text())
    assert server[1] == "app-server" and server[-2:] == ["--listen", f"unix://{socket}"]
```

2. In `engine/tests/test_launch.py` (the herdr world of 4b), add `import muster.codex as codex` after `import muster.agent_inbox as agent_inbox` and `import muster.multiplexers as multiplexers` after `import muster.launcher as launcher`. Add after `last`:

```python
def started_argv(w, rec, kind):
    """The argv a launch of kind starts: its adapter's command; for Codex, codex.start's line on its saved socket."""
    args = ("opus", HOOK, rec["settings"])
    if kind != "codex":
        return core.adapter(kind).command(*args, cwd=rec["path"])
    return codex.start(*args, cwd=rec["path"], socket=last(w)["codex"]["socket"],
                       log=str(Path(rec["settings"]).with_suffix(".codex.log")))
```

   And:

```python
def test_codex_starts_with_its_server_and_binds_it(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    monkeypatch.setattr(launcher, "codex_listener", lambda path: (4242, "s"))
    rec = new_rec(world, kind="codex")
    ensure(world, rec)
    [start] = starts(world.calls)
    _, argv = split_start(start)
    assert argv[:3] == ["/bin/sh", "-c", multiplexers.CODEX_START] and argv[4] == last(world)["codex"]["socket"]
    assert last(world)["codex"] == {"socket": argv[4], "pid": 4242, "started": "s"}


def test_a_codex_server_that_cannot_be_proven_fails_the_launch(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    monkeypatch.setattr(launcher, "codex_listener", lambda path: None)
    with pytest.raises(launcher.LaunchFailure, match="cannot prove the Codex server"):
        ensure(world, new_rec(world, kind="codex"))


def test_a_codex_recovered_while_sending_binds_its_server_before_the_send(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    monkeypatch.setattr(launcher, "codex_listener", lambda path: (4242, "s"))
    rec = new_rec(world, kind="codex")
    ensure(world, rec)
    rec = last(world)
    rec["codex"] = {"socket": rec["codex"]["socket"]}  # a crash after the start, before the bind was saved
    rec["prompt"] = {**rec["prompt"], "state": "sending"}
    rec["step"] = "agent"
    monkeypatch.setattr(launcher, "send_prompt", lambda rec, save, directory, agent: "working")
    ensure(world, rec)
    assert last(world)["codex"] == {"socket": rec["codex"]["socket"], "pid": 4242, "started": "s"}
```

   Change `test_each_kind_starts_its_own_command_line_with_its_env_pairs`'s last `split_start` assert to `assert split_start(start) == (["GH_TOKEN=", *kind_env(rec)], started_argv(world, rec, kind))` (the codex case now starts `codex.start`'s line).
3. In `engine/tests/test_stopping.py`, change the imports to (isort order):

```python
import argparse
import json
import os
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from muster import adhoc, cli, config, core, decisions, launcher, multiplexers, pipeline, relay, release, runs, states, stopping, track
```

   (keep the `tests.test_role_launch_state` line after it; if the `from muster` line passes ruff's line length, wrap it in parentheses one name group per line as ruff formats it), and add:

```python
SOCKET = "codex-0123456789abcdef.sock"


@pytest.fixture
def server(tmp_path, monkeypatch):
    """A real process standing in for a Codex server, its listen link in a stand-in relay.sockets(), and its record."""
    child = subprocess.Popen(["sleep", "30"])
    link = tmp_path / SOCKET
    link.symlink_to(tmp_path / "gone")
    monkeypatch.setattr(relay, "sockets", lambda: tmp_path)
    monkeypatch.setattr(track, "start_time", lambda pid: "S" if pid == child.pid else None)
    yield child, link, {"codex": {"socket": str(link), "pid": child.pid, "started": "S"}}
    child.kill()
    child.wait()


def line(link):
    return f"codex app-server -c a=1 --listen unix://{link}"


def test_a_server_its_screen_left_behind_is_ended_and_its_link_removed(server, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})  # F1: parent 1
    stopping.end_codex_server(rec)
    assert child.wait(timeout=5) == -signal.SIGTERM and not os.path.lexists(link)


def test_a_server_under_its_live_screen_is_left_alone(server, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {
        900: (1, f"codex -m m --remote unix://{link}"), child.pid: (900, line(link))})
    stopping.end_codex_server(rec)
    assert child.poll() is None and os.path.lexists(link)


def test_a_link_that_is_not_ours_is_left_alone(server, tmp_path, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / SOCKET).symlink_to(tmp_path / "gone")
    stopping.end_codex_server({"codex": {**rec["codex"], "socket": str(other / SOCKET)}})
    stopping.end_codex_server({"codex": {**rec["codex"], "socket": str(tmp_path / "serve.sock")}})
    assert child.poll() is None and os.path.lexists(other / SOCKET)


def test_a_server_found_by_its_socket_when_its_pid_was_not_saved(server, monkeypatch):
    child, link, rec = server
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})
    monkeypatch.setattr(relay, "server_pid", lambda path: child.pid)
    stopping.end_codex_server({"codex": {"socket": str(link)}})
    assert child.wait(timeout=5) == -signal.SIGTERM and not os.path.lexists(link)


def test_closing_a_codex_session_ends_what_its_screen_left(server, monkeypatch):
    child, link, rec = server
    answers = iter([True, False])
    monkeypatch.setattr(stopping, "same_session", lambda rec, identity: next(answers))
    monkeypatch.setattr(multiplexers, "of", lambda rec: argparse.Namespace(NAME="tmux", close_tab=lambda pane: None))
    monkeypatch.setattr(multiplexers, "processes", lambda: {child.pid: (1, line(link))})
    stopping.close_session({"pane": "p", "identity": {"pane": "p"}, **rec})
    assert child.wait(timeout=5) == -signal.SIGTERM and not os.path.lexists(link)
```

4. Run the three files and see them fail.
5. In `engine/muster/launcher.py`, after `check_agent`, add:

```python
def agent_argv(rec, save, hook):
    """The argv that starts the launch's agent: its adapter's command; for Codex, the one-pane start line with its own
    server (codex.start), on a socket made once per launch and kept in the record beside inbox and outbox."""
    kind = core.kind_of(rec)
    args = (rec["model"], hook, rec["settings"], rec.get("tools"))
    if kind != "codex":
        return core.adapter(kind).command(*args, cwd=rec["path"])
    from . import codex, relay  # lazy, as stopping is here

    if not (rec.get("codex") or {}).get("socket"):
        digest = hashlib.sha256(os.path.realpath(rec["settings"]).encode()).hexdigest()[:16]
        rec["codex"] = {"socket": str(relay.sockets() / f"codex-{digest}.sock")}  # a socket path: at most 104 bytes
        save(rec)
    return codex.start(*args, cwd=rec["path"], socket=rec["codex"]["socket"],
                       log=str(Path(rec["settings"]).with_suffix(".codex.log")))


def codex_listener(path):
    """(pid, start text) of the process listening at path when it is the Codex screen's own server
    (multiplexers.codex_server_child) listening at exactly that path; None otherwise."""
    from . import relay, track

    try:
        pid = relay.server_pid(path)
    except OSError:
        return None
    table = multiplexers.processes()
    if pid not in table or not multiplexers.codex_server_child(pid, table) or table[pid][1].split()[-1] != f"unix://{path}":
        return None
    started = track.start_time(pid)
    return (pid, started) if started else None


def bind_codex(rec, save):
    """Once a Codex launch's screen runs (ensure calls it just before send_prompt, on every path): the pid and start text
    of the server at its socket, saved in rec["codex"], so the client's address names that incarnation. A saved one is
    kept: a new server at the path is another agent."""
    server = rec.get("codex") or {}
    if core.kind_of(rec) != "codex" or not server.get("socket") or server.get("pid"):
        return
    found = codex_listener(server["socket"])
    if not found:
        lost = "delivery-unknown" if (rec.get("prompt") or {}).get("initial") else "readiness"
        raise LaunchFailure(lost, f"cannot prove the Codex server of pane {rec['pane']}")
    rec["codex"] = {**server, "pid": found[0], "started": found[1]}
    save(rec)
```

   - **`take_tmux`:**
     - Replace `adapter = core.adapter(core.kind_of(rec))` and `argv = adapter.command(...)` with `argv = agent_argv(rec, save, hook)`.
     - Replace the second `deadline = time.monotonic() + 5` (after `lost = …`) with `deadline = time.monotonic() + (35 if core.kind_of(rec) == "codex" else 5)  # codex.start waits up to 30 s for its server`.
   - **`ensure`:** right before `state = send_prompt(rec, save, directory, agent)`, add `bind_codex(rec, save)`. It returns at once for every other kind and when a pid is saved.
   - **`take_agent`:** pass `agent_argv(rec, save, hook)` as `start_agent`'s argv (in place of `adapter.command(...)`). Keep `adapter = core.adapter(kind)`: `adapter.NAME` is still used in its errors.
6. In `engine/muster/stopping.py`, add `import re` and `import signal` after `import os`, and `from pathlib import Path` after them. After `same_session`, add:

```python
CODEX_SOCKET = re.compile(r"codex-[0-9a-f]{16}\.sock")  # launcher.agent_argv's name for a launch's Codex socket


def end_codex_server(rec):
    """End a Codex launch's server that its screen left behind, then remove its listen link. A server outlives a screen
    that ended while the pane's shell stayed, with parent 1 and its socket (live 2026-12-21). The server is the saved pid
    while its start time matches, else the process listening at the socket when its command is that socket's server. A
    server that is still the child of a live Codex screen is left alone. Only a link in relay.sockets() with our name."""
    from . import multiplexers, relay, track

    server = rec.get("codex") or {}
    socket = server.get("socket")
    if not isinstance(socket, str) or Path(socket).parent != relay.sockets() or not CODEX_SOCKET.fullmatch(Path(socket).name):
        return
    table = multiplexers.processes()
    pid = server.get("pid")
    if not (type(pid) is int and pid in table and track.start_time(pid) == server.get("started")):
        try:
            pid = relay.server_pid(socket)
        except OSError:
            pid = None
        if (pid not in table or not multiplexers.codex_server(table[pid][1])
                or table[pid][1].split()[-1] != f"unix://{socket}"):
            pid = None
    if pid is not None:
        if multiplexers.codex_server_child(pid, table):
            return  # its screen runs: this session is not over
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)  # on TERM the server removes its link and socket file itself
    if os.path.islink(socket):
        os.unlink(socket)
```

   In `close_session`, replace `if not rec.get("pane"):\n        return` with `if not rec.get("pane"):\n        end_codex_server(rec)\n        return`, and add `end_codex_server(rec)` as its last line (after the `same is None` raise: it runs only once the session is gone).
7. In `engine/tests/fake_inbox.py` `install`, add:

```python
    real_listener = launcher.codex_listener
    monkeypatch.setattr(launcher, "codex_listener",
                        lambda path: (os.getpid(), "fake") if world is not None and path in world.readers
                        else real_listener(path))
```

   Add `import muster.launcher as launcher` after `import muster.codex_server as codex_server`.
8. Change the tests that compared a Codex start with `codex.command(...)` (they now see the start line):

| Test | Change |
|---|---|
| `tests/test_launch_orca.py` `test_each_kind_is_typed_after_its_exported_env` | last assert: `shlex.split(line) == ["exec", "env", *started_argv(w, rec, kind)]`; add `started_argv` to its `from tests.test_launch import …` list (sorted: `HOOK, ensure, kind_env, last, new_rec, started_argv`) |
| `tests/test_launch_herdr_core.py` `test_each_kind_starts_with_its_terminal_and_env_and_is_found_anywhere_in_the_foreground` | `w.hc_runs == [herdr_core.start_line(started_argv(w, rec, kind), ["GH_TOKEN=", *kind_env(rec)])]`; the same import change |
| `tests/test_launch.py` `test_each_kind_starts_its_own_command_line_with_its_env_pairs` | step 2 |
| `tests/test_tmux_gate.py` `test_a_proven_role_gives_the_brief_to_the_agent_behind_its_wrapper[codex]` | none: `starts` holds the stand-in screen's own argv, whose program is still `codex` |

   Run the verify, ruff and the whole suite once. A Codex test that still fails is named in the record line with its change.
9. Commit, then append and commit the record line (`Stage 3b T7`).

**Verify:** `bash scripts/test-engine.sh tests/test_tmux_gate.py tests/test_launch.py tests/test_stopping.py tests/test_launch_tmux.py tests/test_launch_orca.py tests/test_launch_herdr_core.py tests/test_fake_codex.py`

## Task 8
**The first prompt is the start argument on every multiplexer, and no brief is ever typed**

- **Exists because:** after Task 7, Codex on herdr, herdr-core and Orca still gets its brief typed (`multiplexer.prompt` in `send_prompt`). The client cannot start a turn before a hook names the thread.
- **Model:** sonnet
- **Files:**
  - `engine/muster/launcher.py`
  - `engine/muster/multiplexers/orca.py`
  - `engine/muster/multiplexers/herdr_core.py`
  - `engine/muster/multiplexers/herdr.py`
  - `engine/tests/test_launch.py`
  - `engine/tests/test_launch_orca.py`
  - `engine/tests/test_launch_herdr_core.py`
- **Interfaces taken/given:**
  - For codex, `take_agent` saves `rec["prompt"] = {"state": "sending", "at", "initial": True}` before the start and appends `["--", rec["text"]]` to the start argv.
  - Each adapter's start wait accepts `working` too.
  - `delivered()` settles an initial prompt off tmux from its own receipt only (`first_prompt_session`) and saves `rec["prompt"]["session"]`, the thread.
  - A brief is never sent again for a start that carried it.
  - A Codex start that failed with no Codex under the pane clears its prompt and ends any server it left (`forget_codex_start`, which calls Task 7's `stopping.end_codex_server`), so the launch can be tried again. When something other than its server names the socket (a screen may run), the prompt stays and nothing is sent again.
  - `send_prompt` refuses to type for any record that would reach `multiplexer.prompt`. tmux never reaches that refusal: every tmux launch carries its brief at the start (`prompt.initial`), and the `initial` branch returns before it.
  - On Orca the start argument is the startup reference (`startup_reference`), as the typed prompt was.
  - Pattern: tmux's start-argument path (`take_tmux` with `brief`, `send_prompt`'s `initial` branch, `delivered`'s tmux branch).

**Steps, test first:**

1. In `engine/tests/test_launch.py`, add (`stopping` as `import muster.stopping as stopping` after `import muster.pulls as pulls`, if missing):

```python
def test_codex_takes_its_brief_as_the_start_argument_and_nothing_is_typed(world):
    world.kind = "codex"
    wire(world)
    rec = new_rec(world, kind="codex")
    assert ensure(world, rec) == "working"
    [start] = starts(world.calls)
    _, argv = split_start(start)
    assert argv[-2:] == ["--", rec["text"]]
    assert not herdr_calls(world, "agent", "prompt") and not herdr_calls(world, "pane", "send-text")
    assert last(world)["prompt"]["initial"] is True and last(world)["prompt"]["session"] == "s1"
    again = {**last(world), "prompt": {**last(world)["prompt"], "state": "unknown"}, "resend": True}
    world.exit_agent(again["pane"])
    with pytest.raises(launcher.LaunchFailure, match="cannot send a brief again") as caught:
        ensure(world, again)
    assert caught.value.kind == "refused" and len(starts(world.calls)) == 1


def test_no_brief_is_typed_to_an_agent_started_without_it(world):
    rec = new_rec(world, kind="codex", pane="w1:p9", text="brief", sha256="x")
    with pytest.raises(launcher.LaunchFailure, match="Close the pane, then launch again") as caught:
        launcher.send_prompt(rec, lambda r: None, world.dir, {"agent_status": "idle"})
    assert caught.value.kind == "refused" and not herdr_calls(world, "agent", "prompt")


def test_a_codex_that_did_not_start_can_be_launched_again(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    world.start = "none"  # the program exits at start: the pane is at the wrapper's login shell
    ended = []
    monkeypatch.setattr(stopping, "end_codex_server", lambda rec: ended.append(rec["codex"]["socket"]))
    monkeypatch.setattr(multiplexers, "processes", lambda: {})
    with pytest.raises(launcher.LaunchFailure) as caught:
        ensure(world, new_rec(world, kind="codex"))
    assert caught.value.kind == "start"
    assert "prompt" not in last(world) and ended == [last(world)["codex"]["socket"]]


def test_a_codex_whose_screen_may_run_keeps_its_prompt(world, monkeypatch):
    world.kind = "codex"
    wire(world)
    world.start = "none"
    ended = []
    monkeypatch.setattr(stopping, "end_codex_server", lambda rec: ended.append(rec))
    monkeypatch.setattr(multiplexers, "processes", lambda: {
        5: (1, f"codex -m m --remote unix://{last(world)['codex']['socket']} -- brief")})
    with pytest.raises(launcher.LaunchFailure):
        ensure(world, new_rec(world, kind="codex"))
    assert last(world)["prompt"]["initial"] is True and ended == []
```

   Delete `test_raw_control_characters_reach_a_typed_agent_losslessly_on_one_line` and `test_a_prompt_that_matched_neither_working_nor_blocked_is_not_called_delivered`: both type a Codex brief, which no kind gets now. In `test_each_kind_starts_its_own_command_line_with_its_env_pairs`, the expected argv becomes `[*started_argv(world, rec, kind), *(["--", rec["text"]] if kind == "codex" else [])]`.
2. In `engine/tests/test_launch_orca.py`, every Codex test, one verdict each. "The start crash point" means `w.crash_after = lambda argv: argv[:3] == ["orca", "terminal", "send"] and "--enter" in argv` (the typed start line; no `--wait-submit` send happens now). Where a receipt wait makes a test slow, patch `launcher.receipt_clock` as the deleted receipt tests did.

| Test | Verdict |
|---|---|
| `test_each_kind_is_typed_after_its_exported_env` | adapt: the expected line ends `*(["--", rec["text"]] if kind == "codex" else [])` |
| `test_unsafe_terminal_launch_refusal_is_not_sent` | adapt: the brief went with the start, so `rec["prompt"]["initial"] is True and rec["prompt"]["state"] == "sending"` in place of `"not-sent"`; `w.submitted == []` stays |
| `test_role_prompt_requires_original_incarnation` | delete: it types a message to Codex through `decisions.type_prompt`, a route Task 11 removes for Codex; the initial prompt has no `terminal` key now |
| `test_codex_ensure_recovers_accepted_prompt_without_another_turn` | delete (an accepted typed prompt) |
| `test_codex_receipt_after_first_empty_read` | delete (`receipt_wait` of a typed send) |
| `test_codex_receipt_wait_has_only_original_budget` | delete (same) |
| `test_codex_receipt_wait_stops_on_invalid_evidence` | delete (same) |
| `test_codex_first_prompt_by_event_time` | delete (a typed prompt's interrupted history) |
| `test_operator_probe_submits_once_before_recovery` | delete (an operator probe of a typed prompt) |
| `test_codex_ensure_recovers_operator_submitted_buffered_prompt` | delete (same) |
| `test_codex_new_launch_sends_only_the_private_file_reference` | adapt: `w.submitted == []`, and `shlex.split(w.typed[0].split("; ", 1)[1])[-2:] == ["--", launcher.startup_reference(path)]`; nothing else is typed (`len(w.typed) == 1`) |
| `test_codex_file_recovery_requires_unique_live_receipt` | adapt: the start crash point; last assert `w.submitted == []` and `len(w.typed) == 1` |
| `test_codex_recovery_refuses_missing_frozen_file` | adapt: the start crash point; `w.submitted == []` |
| `test_codex_refuses_changed_frozen_evidence_before_prepare` | adapt: the start crash point; `w.submitted == []` |
| `test_legacy_codex_frozen_inline_prompt_is_preserved` | adapt: `w.submitted == []` and the typed start line ends `["--", text]` |
| `test_codex_reuses_only_identical_file_after_publication_crash` | adapt: unchanged case `w.submitted == []` and the start line ends `["--", saved["text"]]`; changed case keeps `not w.submitted` |
| `test_codex_file_recovery_requires_complete_event_drain` | adapt: the start crash point; `w.submitted == []` |

   In `engine/tests/test_launch_herdr_core.py` `test_each_kind_starts_with_its_terminal_and_env_and_is_found_anywhere_in_the_foreground`: the expected argv gets the same `--` tail, and `w.submitted == ([] if kind == "codex" else [rec["text"]])`.
3. Run the three files and see them fail.
4. In `engine/muster/launcher.py`:
   - After `bind_codex`, add:

```python
def forget_codex_start(rec, save):
    """A Codex start that failed with no Codex under the pane: its brief reached no turn, so the prompt goes and a
    server it left is ended (stopping.end_codex_server), and the launch can be tried again. While anything but a server
    names the socket (a screen, or the start line still waiting), the prompt stays and nothing is sent again."""
    from . import stopping

    socket = (rec.get("codex") or {}).get("socket")
    if core.kind_of(rec) != "codex" or not (rec.get("prompt") or {}).get("initial") or not socket:
        return
    if any(f"unix://{socket}" in command and not multiplexers.codex_server(command)
           for _, command in multiplexers.processes().values()):
        return
    rec.pop("prompt")
    save(rec)
    stopping.end_codex_server(rec)
```

   - **`take_agent`**, at both `if agent is None:` raises after the start (`did not start in pane` and `reported a start but shows no agent`), call `forget_codex_start(rec, save)` right before the `raise`.
   - **`take_agent`**, in the `if started:` block, right before `try: started_identity = multiplexer.start_agent(...)`:

```python
        argv = agent_argv(rec, save, hook)
        if kind == "codex":  # the brief is the start argument (design stage 4): the client needs the thread a hook names
            rec["prompt"] = {"state": "sending", "at": time.time(), "initial": True}  # saved first: a crash may have sent it
            save(rec)
            argv = [*argv, "--", rec["text"]]
```

     Pass `argv` to `start_agent`. Keep `adapter = core.adapter(kind)`: its `NAME` is still used in the start and readiness errors.
   - **`take_agent`**, the status check: `if status in READY or (rec.get("prompt") or {}).get("initial"):`.
   - **`send_prompt`:** `if prompt.get("initial"):` (drop the tmux condition). Its refusal text becomes `f"{name} started in pane {rec['pane']} with its brief, but no receipt shows that it took it. Look at the pane: answer a dialog there, then recover. Nothing is sent again"`.
   - **`send_prompt`**, right after `by_inbox = …`, add:

```python
    if not by_inbox:  # stage 3b: no agent takes a typed brief (Codex takes its brief at its start)
        rec["prompt"] = {**prompt, "state": "not-sent"}
        save(rec)
        raise LaunchFailure("refused", f"{name} in pane {rec['pane']} was not started with its brief by this launch, "
                                       f"and a brief is never typed. Close the pane, then launch again")
```

   - **`delivered`**, right after `multiplexer = multiplexers.of(rec)`, add:

```python
    if rec["prompt"].get("initial") and multiplexer.NAME != "tmux":  # the brief went with the start (Codex)
        agent = multiplexer.agent(rec["pane"])
        if not agent or not is_ours(agent, rec):
            return None
        if events.drain(directory) is False:
            return False if waiting else None
        session = first_prompt_session(directory, rec, missing=False if waiting else None)
        if not session:
            return session
        rec["prompt"]["session"] = session  # the thread the client's address names
        return "working"
```

   - **`ensure`:** replace `if direct:` / `hook = …` / `if rec.get("prompt") and rec.pop("resend", None):` with:

```python
    once = direct or core.kind_of(rec) == "codex"  # the brief went with the start: it is never sent again
    if direct:
        hook = rec.get("tmux_hook", hook)
    if once and rec.get("prompt") and rec.pop("resend", None):
        save(rec)  # without the flag, so a later plain recover still reads a late receipt
        raise LaunchFailure("refused", f"{multiplexers.of(rec).NAME} cannot send a brief again: close the pane and "
                                       f"launch again")
```

5. Accept `working` in each start wait:
   - `engine/muster/multiplexers/orca.py` `start_agent`: `(*READY, "blocked", "working")`.
   - `engine/muster/multiplexers/herdr_core.py` `start_agent`: `(*READY, "blocked", "working")`.
   - `engine/muster/multiplexers/herdr.py` `ready` (4b): `(*READY, "blocked", "working")`.
   - Add to each docstring: "or working on a brief that came with the start (Codex)".
6. Run the verify, ruff and the whole suite once. Commit, then append and commit the record line (`Stage 3b T8`, with the deviation "the first prompt is the start argument, not the client's start: no thread is known before a hook").

**Verify:** `bash scripts/test-engine.sh tests/test_launch.py tests/test_launch_orca.py tests/test_launch_herdr_core.py tests/test_herdr_core.py tests/test_orca.py tests/test_tmux_gate.py tests/test_launch_tmux.py`

## Task 9
**Live start proof on every multiplexer**

- **Exists because:** Tasks 1-8 change how every engine start of Codex runs on four multiplexers. Only tmux was ever shown live with a server and a `--remote` screen (stage 3a and the 2026-12-20 probe); herdr, herdr-core and Orca start it under their own shells, where a left server (F1) and the ownership checks were never seen.
- **Model:** opus
- **Files:** new `engine/tests/test_codex_start_live.py`, new `engine/tests/contract/launch/codex-server-start.md`; a fix to a function of this plan, with its unit test, only when a case fails for a reason inside it.
- **Interfaces taken/given:**
  - Takes `launcher.ensure`, `launcher.bind_codex`, `agent_inbox.usable`, `stopping.close_session` and `stopping.end_codex_server`, each adapter's `agent`, `session` and `quiet`.
  - Takes 4b's `tests.live_helpers.herdr_session(scratch)` (it yields the session's name, a `run` function and a `restart`) and `tests.live_helpers.stage_credentials`.
  - Gives a record in the shape of `engine/tests/contract/launch/herdr-core-direct.md`.
  - Pattern: `tests/test_herdr_direct_live.py` (4b) and `tests/test_herdr_core_live.py`.

**Safety (every case):**
- A scratch `HOME` and `CODEX_HOME` (`stage_credentials` copies only the login file). Never change `~/.codex`.
- Never print an environment value: compare and report names only.
- At most 20 model turns in the whole task.
- Stop only processes and panes this test made, each checked by pid and start time (`track.start_time`) before a signal.
- tmux: a private server (`tmux -L muster-live-<pid> -f /dev/null`), killed at the end.
- herdr: a named session only. Start it as `tmux -L <unique> -f /dev/null new-session -d 'env -u HERDR_ENV herdr --session <name>'`. Before any other herdr command, `herdr --session <name> status` must name a socket under `~/.config/herdr/sessions/<name>/`, and `herdr session list` must show the default session unchanged before and after. End with `herdr session stop <name>`, `herdr session delete <name>` and `tmux -L <unique> kill-server`. Never run bare `herdr` with no session.
- herdr-core: only when `herdr-app status` exits 0; else the case is "not shown". Its terminals have this test's own names; remove only those. Never run `herdr-app do`.
- Orca: only when `orca status --json` exits 0; else the case is "not shown".

**Steps:**

1. Write `engine/tests/test_codex_start_live.py`, skipped unless `CODEX_START_LIVE=1`. One fixture per multiplexer (tmux, herdr, herdr-core, orca) yields a world: a scratch clone, the multiplexer's session, and a `launch(kind_tools)` that builds a record the way `adhoc.launch_run` does and calls `launcher.ensure` with `hook=["muster", "hook", "--card", <card>]`. Parametrize over the four multiplexers and over plain (`tools=None`) and role (`tools=["Read"]`), with a one-line brief ("Reply with the word ready and nothing else.").
2. Each case asserts, in order:
   1. `ensure` returns `"working"`; the launch record's `prompt.initial` is true and its `prompt.session` is set; the multiplexer's typed-input log (tmux `send-keys`, herdr `pane send-text`/`agent prompt`, hc send, `orca terminal send` after the start line) has no entry after the start;
   2. the multiplexer names the agent `codex` (`adapter.agent(pane)["agent"]`);
   3. the hook receipt arrived and the pane shows no "Hooks need review" dialog. If it does: press Esc once, record that, and fail the case;
   4. `rec["codex"]` has `socket`, `pid` and `started`, and `track.start_time(pid) == started`;
   5. idle: `adapter.session(rec)` names the screen, `adapter.quiet(...)` passes (tmux: the ownership check `tmux.track_owner`); during a tool call (a second turn "Run sleep 5 in the shell, then reply done." sent through `agent_inbox.deliver("codex", rec, "follow_up", origin="human", text=…)`), `quiet` refuses;
   6. then TERM to the screen only (its pid from `adapter.session`, its start time checked): the server stays alive with parent 1 (F1), `agent_inbox.usable(rec, "codex")` is false, `agent_inbox.deliver(..., "inspect")` is `("refused", "no live agent at this inbox")`, and `stopping.close_session(rec)` ends the server (`os.kill(pid, 0)` raises `ProcessLookupError` within 5 s) and the link is gone.
3. Run it: `CODEX_START_LIVE=1 bash scripts/test-engine.sh tests/test_codex_start_live.py -n 0`.
4. When a herdr or herdr-core case fails for a reason inside a function of this plan (`codex.start`, `CODEX_START`, `starting`, `codex_server_child`, `track_owner`, `herdr.session`, `agent_argv`, `bind_codex`, `forget_codex_start`, `end_codex_server`, `served`): write a unit test that fails the same way, fix the function there, run the unit test and this task's Verify. When it cannot be fixed inside this plan's functions, STOP and report "blocked" with the case and its output.
5. Write `engine/tests/contract/launch/codex-server-start.md` in the shape of `herdr-core-direct.md`: the date, Codex's version (`codex --version`), each multiplexer's version, one row per case (multiplexer, plain or role, each of the six asserts: pass, fail or not shown, with the observed fact), what was not shown and why, and the left-server fact as seen on each. Its last line is exactly `Result: pass` or `Result: partial — <what was not shown>`.
6. Commit the test and the record, then append and commit the record line (`Stage 3b T9`).

**Verify:** `test "$(tail -n 1 engine/tests/contract/launch/codex-server-start.md | cut -c1-7)" = "Result:" && bash scripts/test-engine.sh tests/test_codex_start.py tests/test_codex_tree.py tests/test_launch.py`

## Task 10
**Reply, Stop and the coordinator's message reach Codex by its server**

- **Exists because:** `track.reply`, `track.interrupt` and `track.message` still type to Codex: `mux.prompt`/`queue` (`track.py:677-681`), `mux.interrupt` (`:895`) and `orca.prompt` (`:755`).
- **Model:** sonnet
- **Files:**
  - `engine/muster/track.py`
  - `engine/muster/launcher.py` (`thread_of`)
  - `engine/muster/status.py` (`chat_of`'s `interrupt` only)
  - `engine/tests/test_track_reply.py`
  - `engine/tests/test_track_interrupt.py`
  - `engine/tests/test_orca.py`
- **Interfaces taken/given:**
  - Takes `agent_inbox.TAKES`, `usable(record, kind)` and `deliver` (Task 5), and the session file's `codex` (Task 4).
  - `by_inbox` is true for codex.
  - Every send goes through `deliver(kind, record, op, …, session=…)` with the session file or the launch record.
  - For codex, `inspect`'s `turn` is a string, passed back to `interrupt` unchanged.
  - Gives `launcher.thread_of(directory, launch)`: the thread of an engine-started Codex at send time (the newest live session among the run's prompt receipts since the launch's first prompt, else `prompt.session`). Task 11 uses it in `decisions.run_of` and `pipeline.ask_orchestrator`.
  - Gives `track.no_server(session)`: `agent_inbox.NO_SERVER` for a Codex session with no server address (started by hand), else None. Such a session takes a message (`codex queue`), has no Stop (`interrupt_to` None, status `interrupt` false) and no Approve (Task 12).
  - A reply to a working Codex says also "If the turn is stopped, the message waits for the next turn." (Codex's queue is answered only when a later turn starts, stage 3a.)
  - No file under `home/` changes: Home already shows Stop unusable when status `interrupt` is false. No contract fixture changes (`tests/contract/status/files.json` has only a claude chat).
  - Pattern: the inbox branches already in `reply`, `interrupt` and `message`.

**Steps, test first:**

1. In `engine/tests/test_track_reply.py`, after the Task 4 test, add:

```python
@pytest.fixture
def server(monkeypatch, card):
    """codex_server's operations, recorded; each gives the next of .answers, else ok with a busy turn t-1."""
    from muster import codex_server

    made = Namespace(seen=[], answers=[])

    def op(name):
        def call(address, *args):
            made.seen.append((name, address, *args))
            return made.answers.pop(0) if made.answers else ("ok", {"ok": True, "state": "busy", "turn": "t-1"})
        return call

    for name in ("start", "follow_up", "steer", "interrupt", "inspect"):
        monkeypatch.setattr(codex_server, name, op(name))
    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    monkeypatch.setattr(track, "start_time", lambda pid: "STARTED")
    return made


def codex(monkeypatch, card, event="stop", **extra):
    keys = {"agent": "codex", "session_id": THREAD, "codex": SERVER, **extra}
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=TMUX, **keys)
    if event == "stop":
        hook(monkeypatch, card, "stop", address=TMUX, **keys)


def test_a_reply_to_a_stopped_codex_starts_a_turn_by_its_server(card, server, monkeypatch, capsys):
    codex(monkeypatch, card)
    assert send(card, "go\n on") == 0 and said(capsys) == "Sent to the agent."
    assert server.seen == [("start", {**SERVER, "thread": THREAD}, "go\n on", "human")]


def test_a_reply_to_a_working_codex_is_one_follow_up(card, server, monkeypatch, capsys):
    codex(monkeypatch, card, "prompt")
    assert send(card) == 0
    assert said(capsys) == ("Sent to the agent. It works now and takes the message when its turn ends. If the turn is "
                            "stopped, the message waits for the next turn.")
    assert server.seen == [("follow_up", {**SERVER, "thread": THREAD}, "go on", "human")]


def test_a_codex_started_by_hand_gets_its_reply_with_no_server_address(card, server, monkeypatch, capsys):
    hook(monkeypatch, card, "stop", address=TMUX, agent="codex", session_id=THREAD)
    assert send(card) == 0
    assert server.seen == [("start", {"socket": None, "pid": None, "started": None, "thread": THREAD}, "go on", "human")]


def test_stop_of_a_working_codex_names_the_turn_its_server_gave(card, server, monkeypatch, capsys):
    codex(monkeypatch, card, "prompt")
    assert cli.standalone(["interrupt", card["card"]]) == 0 and said(capsys) == "Stopped."
    assert [s[0] for s in server.seen] == ["inspect", "interrupt"] and server.seen[1][2] == "t-1"


def test_a_codex_started_by_hand_has_no_stop_and_says_why(card, server, monkeypatch, capsys):
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", address=TMUX, agent="codex", session_id=THREAD)
    assert snap(card)["chat"]["interrupt"] is False and snap(card)["chat"]["reply"] is True
    assert cli.standalone(["interrupt", card["card"]]) == 1
    assert said(capsys) == "Not stopped: " + agent_inbox.NO_SERVER and server.seen == []
    codex(monkeypatch, card, "prompt")  # the same thread, now with its server
    assert snap(card)["chat"]["interrupt"] is True


def test_a_launch_thread_is_the_newest_live_session_since_its_first_prompt(tmp_path):
    launch = {"settings": "/s-1", "prompt": {"at": 10, "session": "s1"}}
    assert launcher.thread_of(tmp_path, launch) == "s1"  # no receipts yet
    launcher.prompt_seen(tmp_path, {"prompt": "brief", "session_id": "s1"}, at=11)
    launcher.prompt_seen(tmp_path, {"prompt": "after /new", "session_id": "s2"}, at=12)  # a person's /new, then a prompt
    assert launcher.thread_of(tmp_path, launch) == "s2"
    launcher.session_ended(tmp_path, {"session_id": "s2"}, at=13)
    assert launcher.thread_of(tmp_path, launch) == "s1"
    core.save_json(tmp_path / "run.json", {"pipeline_state": {"sessions": [
        {"settings": "/s-2", "prompt": {"session": "s3"}}]}})
    launcher.prompt_seen(tmp_path, {"prompt": "a sibling's brief", "session_id": "s3"}, at=14)
    assert launcher.thread_of(tmp_path, launch) == "s1"
    launcher.prompt_seen(tmp_path, {"prompt": "before", "session_id": "s4"}, at=9)  # before this launch's first prompt
    assert launcher.thread_of(tmp_path, launch) == "s1"
    assert launcher.thread_of(tmp_path, {"prompt": {"state": "sending"}}) is None


def test_a_coordinator_message_reaches_codex_by_its_server(server, monkeypatch, tmp_path, capsys):
    import argparse

    launch = {"pane": "w1:p1", "multiplexer": "herdr", "kind": "codex", "path": "/w", "owner": "t_1",
              "codex": SERVER, "prompt": {"state": "working", "session": THREAD}}
    run = {"card": "t_1", "pane": "w1:p1", "worktree": "/w", "launch": launch}
    monkeypatch.setattr(runs, "load", lambda name: run)
    monkeypatch.setattr(status, "worktree_own", lambda name, path: True)
    monkeypatch.setattr(track, "branch_refusal", lambda record: None)
    monkeypatch.setattr(stopping, "cancelled", lambda name: False)
    monkeypatch.delenv("MUSTER_PANE", raising=False)
    message = tmp_path / "message.txt"
    message.write_text("check the tests")
    parser = argparse.ArgumentParser()
    cli.setup(parser)
    assert track.message(parser.parse_args(["message", "t_1", "--file", str(message)])) == 0
    envelope = "Sent at the human's request. Decode the JSON string and do it: " + json.dumps("check the tests")
    assert server.seen == [("follow_up", {**SERVER, "thread": THREAD}, envelope, "coordinator")]
```

2. In `engine/tests/test_track_reply.py`, these tests used `agent="codex"` only to reach the typed dispatch of the `Fake` multiplexer, which no Codex reaches now. Each moves to a session with no agent kind (its `agent` is null, see "Sessions with no agent kind"), which still reaches that dispatch until stage 3c:

| Test | Change |
|---|---|
| `test_a_picture_is_named_on_its_own_line_where_lines_are_kept` | drop `agent="codex"`; `chat.LINES` becomes `frozenset({("herdr-core", None)})` |
| `test_a_pasting_multiplexer_keeps_the_lines` | the same |
| `test_a_queued_reply_keeps_the_lines` | the same |
| `test_only_blank_lines_is_empty` | the same |
| `test_without_the_gate_the_lines_join` | drop `agent="codex"` |
| `test_a_reply_names_its_session` | drop `agent="codex"` |
| `test_a_chat_reply_goes_to_its_own_session_when_a_newer_one_is_live` | drop `agent="codex"` (both calls) |
| `test_a_chat_reply_follows_its_own_sessions_state` | drop `agent="codex"` |
| `test_a_send_of_a_chat_that_moved_on_types_nothing` | drop `agent="codex"` (both calls) |
| `test_an_agent_cannot_send_the_reply_of_a_person` | drop `agent="codex"` |
| `test_status_names_the_chat_of_a_terminal_session` | drop `agent="codex"`; each `("herdr-core", "codex")` pair becomes `("herdr-core", None)`; the expected `"agent": "codex"` becomes `"agent": None` |
| `test_native_move_after_reply_selection_sends_nothing` | drop `"agent": "codex"` from the `hooked` payload |
| `test_a_coordinators_message_reaches_a_role_by_its_inbox` | replace its last four lines (from `launch["kind"] = "codex"`) with `launch["kind"] = "codex"  # an engine Codex with no server address: from before stage 3b`, `assert track.message(args) == 1 and said(capsys) == NO_INBOX` and `assert len(box.seen) == 1` |

   Add `agent_inbox` and `launcher` to the file's `from muster import …` line if missing, in order.
3. In `engine/tests/test_track_interrupt.py`, Stop goes through a stand-in of the Codex server:
   - The module docstring becomes: "track.interrupt_to and `muster interrupt`: Stop of a working Codex goes by its server (inspect, then interrupt with that turn); a Codex started by hand has no Stop; Claude, pi and omp stop by their inbox (tests/test_track_reply.py)."
   - The imports become `import os`, `import subprocess`, `import time`, `import pytest`, `from muster import agent_inbox, cli, config, core, decisions, runs, track`, and the three `tests.…` lines as now.
   - Replace `Fake`, `Bare`, the `card` fixture's `chat.INTERRUPT` patch, the `fake` fixture and `working` with:

```python
class Server:
    """codex_server's inspect and interrupt for the Codex of the session. served: its server is the child of its live
    screen (agent_inbox.served); on_served runs once, at the first such check (a change while Stop reads the agent)."""

    def __init__(self):
        self.calls, self.served, self.state, self.answer, self.on_served = [], True, "busy", ("ok", {"ok": True}), None

    def inspect(self, address):
        return "ok", {"ok": True, "session": address["thread"], "state": self.state, "turn": "t-1", "waiting": None}

    def interrupt(self, address, turn):
        self.calls.append(("interrupt", address["thread"], turn))
        return self.answer

    def is_served(self, server):
        change, self.on_served = self.on_served, None
        if change:
            change()
        return self.served


@pytest.fixture
def card(standalone_home, machine, tree, monkeypatch):  # noqa: F811
    config.load_file()
    track.make(tree["wt"])
    return {"card": track.make(tree["wt"]), "cwd": str(tree["wt"])}


@pytest.fixture
def fake(monkeypatch, card):
    from muster import codex_server

    server = Server()
    monkeypatch.setattr(codex_server, "inspect", server.inspect)
    monkeypatch.setattr(codex_server, "interrupt", server.interrupt)
    monkeypatch.setattr(agent_inbox, "served", server.is_served)
    return server


def own_server():
    return {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": track.start_time(os.getpid())}


def working(monkeypatch, card, **extra):
    extra.setdefault("address", ADDRESS)
    extra.setdefault("agent", "codex")
    extra.setdefault("codex", own_server())
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", **extra)
```

   - Every test, one verdict each (`STOPPED = [("interrupt", "s1", "t-1")]`, defined after `check`):

| Test | Verdict |
|---|---|
| `test_a_working_agent_is_stopped` | keep; calls `STOPPED` |
| `test_a_quiet_agent_is_stopped` | keep; calls `STOPPED` |
| `test_a_waiting_agent_is_not_stopped`, `test_an_asking_agent_is_not_stopped`, `test_an_open_request_is_not_stopped` | keep as they are |
| `test_a_pair_outside_the_gate_is_not_stopped` | delete: no gate for a server |
| `test_a_multiplexer_without_interrupt_is_not_stopped` | delete: no key |
| `test_a_chat_stop_goes_to_its_own_session_when_a_newer_one_is_live` | keep; calls `STOPPED` |
| `test_a_stop_of_a_chat_that_moved_on_presses_nothing` | keep as it is |
| `test_an_agent_cannot_stop_a_turn` | keep; last calls `STOPPED` |
| `test_another_session_is_not_stopped` | keep; last calls `STOPPED` |
| `test_no_run` | adapt: `server = Server()` in place of `mux = Fake()` and the `multiplexers.get` patch; `check(capsys, server, …)` |
| `test_a_gone_agent` | adapt: `fake.served = False`; the line is `track.NO_INBOX` |
| `test_an_exited_agent_is_gone` | keep as it is |
| `test_an_agent_that_the_multiplexer_sees_idle` | adapt, rename `test_an_agent_whose_server_says_idle`: `fake.state = "idle"`; "Not stopped: the agent is not working" |
| `test_a_blocked_agent` | adapt: `fake.answer = ("refused", "a permission request waits")`; "Not stopped: a permission request waits", calls `STOPPED` |
| `test_a_dialog_that_opens_at_the_key` | delete: no key |
| `test_a_failed_stop_is_unconfirmed` | adapt: `fake.answer = ("uncertain", "no answer")`; same line, calls `STOPPED` |
| `test_stop_rechecks_branch_after_reading_the_terminal` | adapt: `fake.on_served = lambda: track.git(card["cwd"], "checkout", "--detach")` in place of the `fake.agent` patch; `fake.calls == []` |
| `test_native_move_during_interrupt_selection_presses_nothing` | adapt: add `"codex": own_server()` to the `hooked` payload; drop the `chat.INTERRUPT` patch; `fake.on_served = lambda: core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})` in place of `moved`; `fake.calls == []` |

   - Add:

```python
def test_a_codex_started_by_hand_is_not_stopped_and_says_why(card, fake, monkeypatch, capsys):
    working(monkeypatch, card, codex=None)  # no server address: hooked saves none
    assert "codex" not in saved(card)
    check(capsys, fake, 1, "Not stopped: " + agent_inbox.NO_SERVER, stop(card))
    assert track.interrupt_to(runs.load(card["card"]), time.time()) is None
```

4. In `engine/tests/test_orca.py`, delete `test_coordinator_message_binds_the_run_and_sends_once`: Orca's typed coordinator message has no caller now.
5. Run the four files and see the new tests fail.
6. In `engine/muster/track.py`:
   - **`by_inbox`:** `return session.get("agent") in agent_inbox.TAKES and session["address"]["multiplexer"] != "relay"`. Docstring: "…takes messages and Stop with no typed input: a file inbox (claude, pi, omp) or Codex's own server (codex)…".
   - **`no_inbox`:** `… and not agent_inbox.usable(session, session.get("agent"))`.
   - After `no_inbox`, add:

```python
def no_server(session):
    """NO_SERVER for a Codex session with no server address (a Codex started by hand): it takes a message, by codex
    queue, and has no Stop and no Approve."""
    return agent_inbox.NO_SERVER if session and session.get("agent") == "codex" and not session.get("codex") else None
```
   - **`reply`:** inside `put(op)`, `return agent_inbox.deliver(target["agent"], target, op, origin="human", text=text, session=target.get("session"))`. Replace the inbox branch's last `return say(...)` with:

```python
            busy = "Sent to the agent. It works now and takes the message when its turn ends."
            if target["agent"] == "codex":  # Codex's queue is answered only when a later turn starts (stage 3a)
                busy += " If the turn is stopped, the message waits for the next turn."
            return say("Sent to the agent." if op == "start" else busy, 0)
```
   - **`interrupt_to`:** `return target if agent_inbox.usable(target, target.get("agent")) and not no_server(target) else None`.
   - **`interrupt`:** in the `if target is None:` block, after the `no_inbox` line, add `if why := no_server(interrupt_to(run, time.time(), presence, session, proven=False)):` / `return say(f"Not stopped: {why}")`. Replace `folders = …` and the two `agent_inbox.send(*folders, …)` calls with `agent_inbox.deliver(target["agent"], target, "inspect")` and `agent_inbox.deliver(target["agent"], target, "interrupt", turn=detail.get("turn"), session=target.get("session"))`.
   - **`message`:**
     - `inbox = kind in agent_inbox.TAKES`;
     - `if not agent_inbox.usable(launch, kind):`;
     - replace the `agent_inbox.send(launch["inbox"], …)` call with `agent_inbox.deliver(kind, launch, "follow_up", origin="coordinator", text=envelope, session=thread)`, where `thread = launcher.thread_of(runs.run_dir(run["card"]), launch) if kind == "codex" else (launch.get("prompt") or {}).get("session")` (import `launcher` inside the function, as `track` does for its other lazy imports);
     - the docstring says every kind goes by its inbox or its server.
7. In `engine/muster/launcher.py`, after `first_prompt_session`, add:

```python
def thread_of(directory, launch):
    """The thread a message to an engine-started Codex goes to, read at send time: the newest live session among the
    run's prompt receipts since the launch's first prompt (a person's /new and a typed prompt make a new thread in the same
    screen), else the first prompt's own session. Sessions another launch of this run took as its first prompt are
    skipped. ponytail: a sibling's later thread in the same run is not told apart (the receipts name no launch); its id
    is no thread of this launch's server, which is the client's only route. A launch id in the hook command is the
    upgrade."""
    prompt = launch.get("prompt") or {}
    first = prompt.get("session")
    if not first or not prompt.get("at"):
        return first
    try:
        run = json.loads((Path(directory) / "run.json").read_text())
    except (FileNotFoundError, ValueError):
        run = {}
    pipeline = run.get("pipeline_state") or {}
    others = {(other.get("prompt") or {}).get("session")
              for other in [run.get("launch") or {}, *pipeline.get("sessions", []), pipeline.get("orchestrator") or {}]
              if other.get("settings") != launch.get("settings")}
    live = []
    for record in session_events(directory, prompt["at"]):
        session = record.get("session")
        if not valid_session(session) or session in others:
            continue
        live = [s for s in live if s != session] + ([] if record.get("ended") else [session])
    return live[-1] if live else first
```

8. In `engine/muster/status.py` `chat_of`, the `interrupt` value becomes `why is None and not track.no_server(s) if inbox else pair in chat.INTERRUPT`.
9. Run the verify, ruff and the whole suite once. Commit, then append and commit the record line (`Stage 3b T10`).

**Verify:** `bash scripts/test-engine.sh tests/test_track_reply.py tests/test_track_interrupt.py tests/test_orca.py tests/test_status.py tests/test_launch.py`

## Task 11
**Send-back, feedback, the nudge and the orchestrator's question reach Codex by its server**

- **Exists because:** `decisions.type_prompt` (`decisions.py:1896-1924`) and `decisions._send` (`:2055-2071`) still type to Codex for `adhoc.stalled`, `adhoc.answer_blocked`, `pipeline.ask_orchestrator`, a send-back and feedback.
- **Model:** sonnet
- **Files:**
  - `engine/muster/decisions.py`
  - `engine/muster/pipeline.py`
  - `engine/tests/test_decisions.py`
  - `engine/tests/test_send_back_follows.py`
- **Interfaces taken/given:**
  - Takes `deliver`/`usable`/`TAKES` (Task 5), the launch record's `codex` (Task 7), `prompt.session` (Task 8) and `launcher.thread_of` (Task 10).
  - `run_of` and the orchestrator's dict carry `codex: {socket, pid, started, thread}`, the thread read at send time by `launcher.thread_of`.
  - `_inbox_of(run)` returns the run itself for a kind in `TAKES`.
  - Pattern: `_send_inbox` and the Full access `now.update(...)` in `_send`.

**Steps, test first:**

1. Add to `engine/tests/test_decisions.py` (with `hashlib`, `os`, `agent_inbox` and `launcher` imported at the top if missing, in isort order):

```python
CODEX = {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": "STARTED",
         "thread": "01a29439-9495-7851-8bba-74ca7ba5ae45"}


def test_a_codex_run_takes_text_by_its_server(monkeypatch, tmp_path):
    from muster import codex_server

    monkeypatch.setattr(agent_inbox, "served", lambda server: True)
    seen = []
    monkeypatch.setattr(codex_server, "follow_up",
                        lambda address, text, origin: seen.append((address, text, origin)) or ("ok", {"ok": True}))
    run = {"evidence_dir": str(tmp_path), "agent_kind": "codex", "codex": CODEX}
    assert decisions._inbox_of(run) is run
    assert decisions._send_inbox("r1", run, "go on", "coordinator") == ("ok", {"ok": True})
    assert seen == [(CODEX, "go on", "coordinator")]
    assert launcher.seen(str(tmp_path), hashlib.sha256(b"go on").hexdigest())


def test_a_codex_run_with_no_server_is_refused_with_why(tmp_path):
    run = {"evidence_dir": str(tmp_path), "agent_kind": "codex"}
    assert decisions._send_inbox("r1", run, "go on", "human") == ("refused", "This agent has no inbox. Restart this agent")
```

2. Change these tests, one verdict each:

| Test | Verdict |
|---|---|
| `tests/test_decisions.py` `test_full_access_feedback_uses_the_request_session_even_without_run_pane` | adapt: the session dict's `"agent": "codex"` becomes `"agent": None` (a session from before the hooks named the agent: typed until stage 3c); its comment says so |
| `tests/test_decisions.py` `test_run_of_names_the_inbox_of_the_runs_current_launch` | adapt: the pi part asserts `run_of("t_9")["inbox"] == "/r/inbox-2" and run_of("t_9")["outbox"] == "/r/cache/outbox-2"` and `_inbox_of(run_of("t_9")) is not None`; the codex part asserts `"codex" not in run_of("t_9")`, then with `run["launch"].update(codex={"socket": "/tmp/x.sock", "pid": 5, "started": "s"}, prompt={"at": 1, "session": "s1"})` written, `run_of("t_9")["codex"] == {"socket": "/tmp/x.sock", "pid": 5, "started": "s", "thread": "s1"}` |
| `tests/test_decisions.py` `test_a_codex_role_is_still_typed_to` | delete: no Codex is typed to |
| `tests/test_decisions.py` `test_each_planned_session_names_its_own_inbox_and_only_codex_has_none` | keep: a Codex session's address is its launch's `codex`, not inbox folders |
| `tests/test_send_back_follows.py` fixture `send` | adapt: the launch gets `"codex": {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": "s"}` and `"prompt": {"at": <the same time>, "session": session_id}`; patch `agent_inbox.served` to `lambda server: True`, `codex_server.inspect` to answer `("ok", {"ok": True, "session": session_id, "turn": "t-1", "waiting": None, "state": "busy" if outside["machine"]["agent"] == "working" else "idle"})`, and `codex_server.follow_up` to append `at(outside)` to `typed`, call `launcher.prompt_seen(directory, {"prompt": text, "session_id": session_id})` and answer `("ok", {"ok": True})`; drop the `herdr.prompt` patch |
| `tests/test_send_back_follows.py` `test_the_worktree_is_at_the_pushed_commit_when_the_prompt_is_typed`, `…_follows_in_any_state_the_send_types_into`, `…_of_an_agent_at_work_stays`, `a_worktree_that_cannot_follow_…` | keep (through the adapted fixture) |
| `tests/test_send_back_follows.py` `test_the_worktree_of_an_agent_in_an_unknown_state_stays` | delete: Codex's server answers idle or busy, never unknown |

   The module docstring of `tests/test_send_back_follows.py` becomes: "A send-back finds its builder's worktree at the branch's newest commit on GitHub (issue 227). Real git, as test_outside_push; only the Codex server is a stand-in." Its imports gain `import os`, `import muster.agent_inbox as agent_inbox` and `import muster.codex_server as codex_server`, in isort order; `from muster.multiplexers import herdr` stays (`herdr.session`).
3. In `engine/muster/decisions.py`:
   - **`run_of`:** after `folders = …`, add:

```python
        launch = run["launch"]
        server = ({"codex": {**launch["codex"], "thread": launcher.thread_of(run_dir, launch)}}
                  if launch.get("codex") else {})
```

     and spread `**server` into the returned dict after `**folders`.
   - **`_inbox_of`:**

```python
def _inbox_of(run):
    """The run as the record its agent takes text by (agent_inbox.deliver: a file inbox, or Codex's server), or None
    for a record that names no such kind."""
    return run if run.get("agent_kind") in agent_inbox.TAKES else None
```

   - **`_send_inbox`:** delete `folders = _inbox_of(run)`. Make the usable check `if not agent_inbox.usable(run, run.get("agent_kind")):`, and the send `outcome, detail = agent_inbox.deliver(run["agent_kind"], run, "follow_up", origin=origin, text=text, session=session)`.
   - **`_send`:**
     - the Full access update becomes `now.update(agent_kind=session["agent"], inbox=session.get("inbox"), outbox=session.get("outbox"), codex=session.get("codex"), session=session.get("session"))`;
     - `elif run["kind"] == "adhoc" and all(_inbox_of(now)):` becomes `elif run["kind"] == "adhoc" and agent_inbox.usable(now, now["agent_kind"]):`;
     - `agent_inbox.send(*_inbox_of(now), "inspect")` becomes `agent_inbox.deliver(now["agent_kind"], now, "inspect")`.
   - **`type_prompt`** docstring: "A claude, pi or omp agent takes it by its inbox and a Codex by its server, at work or not, with origin saying whose words it is."
4. In `engine/muster/pipeline.py`, `ask_orchestrator`, add `"codex": {**rec["codex"], "thread": launcher.thread_of(runs.run_dir(card), rec)} if rec.get("codex") else None,` to the dict given to `decisions.type_prompt`, after `"outbox"` (`card` is the function's own, as in that dict's `evidence_dir`; `launcher` and `runs` are already in the module's top-level `from . import (...)`).
5. Run the verify, ruff and the whole suite once. Commit, then append and commit the record line (`Stage 3b T11`).

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_send_back_follows.py tests/test_pipeline_runs.py tests/test_role_runs.py`

## Task 12
**Home answers a Codex approval through its server, and the typed chat entries go**

- **Exists because:**
  - `muster approve` still presses `y`/`n` in a Codex terminal after reading its screen. Approve is one of the six operations, and the server can answer the pending request itself, with no key.
  - `chat.LINES` and `chat.INTERRUPT` still name `(herdr-core, codex)`, and `contract/chat/gate.json` still has codex rows. Status and the gates would claim a typed route that no caller has.
- **Model:** sonnet
- **Files:**
  - `engine/muster/track.py`
  - `engine/muster/chat.py`
  - `engine/tests/contract/chat/gate.json`
  - `engine/tests/test_chat_gate.py`
  - `engine/tests/test_track_approve.py`
  - deleted `engine/tests/test_approve_live.py`
  - `engine/AGENTS.md`
- **Interfaces taken/given:**
  - `track.ask_of` keeps, for a Codex approval only (`payload["agent"] == "codex"`), the exact `tool_input.command` as `ask["command"]`. It is kept in the session file unredacted, because the server matches the exact command (the text Home draws stays redacted).
  - `track.approve_of` needs no multiplexer: the asking session is Codex's, has a server address (`codex`), and its ask has `sha` and `command`. A Codex started by hand gives None, so status `approve` is null for it.
  - `muster approve <card> --expect <id> --allow|--deny [--message <text>]`: the `--expect` check stays; then `deliver("codex", target, "inspect")` must say `waiting: "approval"`; then `deliver("codex", target, "approve", origin="human", text=ask["command"], answer=allow|deny)`. A deny reason goes as the person's `follow_up`. A Codex started by hand: "Not sent: " + `NO_SERVER`.
  - The key route (`press`, `screen`, `wrapped`, `shown`) has no caller after this task; stage 3c deletes it.
  - `chat.LINES == {("herdr-core", "omp")}` and `chat.INTERRUPT == frozenset()`.
  - Pattern: stage 2 T6's removal of the Claude rows from the chat gate (commit 0b4b1376); the inbox branch of `track.interrupt`.

**Steps, test first:**

1. In `engine/tests/test_track_approve.py`:
   - The module docstring becomes: "track.approve_of and `muster approve`: Home answers a Codex approval through the agent's own server, by the exact command the hook named (stage 3b). A Codex started by hand has no server and no Approve."
   - The imports become `import os`, `import time`, `import pytest`, `from muster import agent_inbox, cli, config, core, runs, status, track` and the three `tests.…` lines as now.
   - Replace `Mux`, the `mux` fixture, `asks` and `DIALOG` with:

```python
class Server:
    """codex_server's inspect, approve and follow_up for the Codex of the session. on_inspect runs once, at the first
    inspect (a change while approve reads the agent)."""

    def __init__(self):
        self.calls, self.served, self.waiting, self.on_inspect = [], True, "approval", None
        self.answer, self.follow = ("ok", {"ok": True}), ("ok", {"ok": True, "queued": True})

    def inspect(self, address):
        change, self.on_inspect = self.on_inspect, None
        if change:
            change()
        return "ok", {"ok": True, "session": address["thread"], "state": "busy", "turn": "t-1", "waiting": self.waiting}

    def approve(self, address, approval_id, command, answer, origin):
        self.calls.append(("approve", address["thread"], approval_id, command, answer, origin))
        return self.answer

    def follow_up(self, address, text, origin):
        self.calls.append(("follow_up", address["thread"], text, origin))
        return self.follow


@pytest.fixture
def server(monkeypatch, card):
    from muster import codex_server

    made = Server()
    for name in ("inspect", "approve", "follow_up"):
        monkeypatch.setattr(codex_server, name, getattr(made, name))
    monkeypatch.setattr(agent_inbox, "served", lambda address: made.served)
    return made


def own_server():
    return {"socket": "/tmp/x.sock", "pid": os.getpid(), "started": track.start_time(os.getpid())}


def asks(monkeypatch, card, command="touch x", agent="codex", **extra):
    extra.setdefault("codex", own_server())
    hook(monkeypatch, card, "prompt", hook_event_name="UserPromptSubmit", agent=agent, address=ADDRESS, **extra)
    hook(monkeypatch, card, "ask", hook_event_name="PermissionRequest", tool_name="Bash", agent=agent,
         tool_input={"command": command, "description": "why"}, address=ADDRESS, **extra)
```

   - Every test, one verdict each. "`mux` → `server`" means the fixture argument is renamed and nothing else changes. `ALLOW = ("approve", "s1", None, "touch x", "allow", "human")` and `DENY = (… "deny", "human")` are defined after `tap`.

| Test | Verdict |
|---|---|
| `test_a_codex_approval_with_a_terminal_can_be_answered` | rename `test_a_codex_approval_with_its_server_can_be_answered`; `mux` → `server`; add `assert ask["command"] == "touch x"` |
| `test_no_approval_no_key`, `test_only_codex`, `test_a_command_too_long_to_show_whole`, `test_two_commands_have_two_ids`, `test_the_tools_own_end_closes_it`, `test_allow_or_deny_is_required` | `mux` → `server` |
| `test_a_session_with_no_terminal_address` | replace with `test_a_codex_started_by_hand_has_no_approve` (below) |
| `test_a_multiplexer_that_cannot_press`, `test_an_unknown_multiplexer_name` | delete: approve reads no multiplexer |
| `test_allow_presses_y` | replace with `test_allow_goes_to_the_server` (below) |
| `test_approval_screen_is_checked_after_the_final_worktree_read` | delete: no screen |
| `test_deny_presses_n` | replace with `test_deny_goes_to_the_server` (below) |
| `test_deny_sends_the_reason_once_the_dialog_is_gone` | replace with `test_a_deny_reason_is_the_persons_message` (below) |
| `test_a_reason_that_never_gets_in` | adapt: `server.follow = ("uncertain", "no answer")`; the line is "Denied. The reason was not sent: use Reply"; `server.calls == [DENY, ("follow_up", "s1", <the reason>, "human")]` |
| `test_a_long_command_wraps_on_the_screen`, `test_a_word_longer_than_a_line_is_cut_at_the_width`, `test_a_command_of_two_lines`, `test_white_space_that_differs_presses_nothing`, `test_dialog_words_inside_a_command_press_nothing`, `test_another_option_is_chosen_in_the_terminal`, `test_a_pane_too_narrow_to_draw_in_presses_nothing`, `test_a_multiplexer_with_no_width_answers_a_command_on_whole_lines`, `test_the_guard_presses_nothing` | delete: screen reads of the key route |
| `test_a_message_with_allow_is_refused` | adapt: drop `mux.shown`; `server.calls == []` |
| `test_a_dollar_inside_the_command` | adapt: drop `mux.shown`; `tap(card, "--allow") == 0 and server.calls == [("approve", "s1", None, command, "allow", "human")]` |
| `test_a_tap_for_a_command_the_agent_no_longer_asks` | adapt: drop `mux.shown`; `server.calls == []` |
| `test_the_session_is_gone` | adapt: `server.served = False` in place of `mux.shown, mux.alive = …`; `server.calls == []` |
| `test_refusals` | adapt: drop `mux.shown`; `server.calls == []` after the relay refusal; `server.answer = ("uncertain", "no answer")` in place of `mux.raises = …` |
| `test_a_stale_approval_does_not_press_a_key_for_an_unavailable_run` | `mux` → `server`; `server.calls == []` |
| `test_approval_rechecks_branch_after_reading_the_screen` | rename `…_after_inspect`; `server.on_inspect = lambda: track.git(card["cwd"], "checkout", "-b", "feat/other")` in place of the screen patch; `server.calls == []` |
| `test_native_move_during_approval_screen_read_presses_nothing` | rename `…_during_approval_presses_nothing`; add `"codex": own_server()` to the payload; `server.on_inspect = lambda: core.save_json(path, {"owner": owner, "card": None, "track": "/main", "at": time.time()})` in place of `moved`; `server.calls == []` |

   - Add:

```python
def test_a_codex_started_by_hand_has_no_approve(card, server, monkeypatch, capsys):
    asks(monkeypatch, card, codex=None)
    assert of(card) is None and snap(card)["approve"] is None
    assert tap(card, "--allow") == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: " + agent_inbox.NO_SERVER


def test_allow_goes_to_the_server(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--allow") == 0 and server.calls == [ALLOW]
    assert capsys.readouterr().out.strip() == "Allowed."


def test_deny_goes_to_the_server(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--deny") == 0 and server.calls == [DENY]
    assert capsys.readouterr().out.strip() == "Denied."


def test_a_deny_reason_is_the_persons_message(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    assert tap(card, "--deny", "--message", "use y") == 0
    assert server.calls == [DENY, ("follow_up", "s1", "use y", "human")]
    assert capsys.readouterr().out.strip() == "Denied. The reason was sent to the agent."


@pytest.mark.parametrize("answer, line", [
    (("refused", "no live agent at this inbox"), "Not sent: the agent's session is gone"),
    (("refused", "no approval waits"), "Not sent: the agent has no approval open that Home can answer"),
    (("refused", "not the pending approval"),
     "Not sent: the agent asks for another command now. Look again before you answer"),
    (("refused", "more than one approval matches"),
     "Not sent: more than one approval asks for this command. Answer it in the agent's terminal"),
    (("uncertain", "no answer"), "Delivery could not be confirmed: look at the agent's terminal"),
])
def test_what_the_server_answers_is_said(card, server, monkeypatch, capsys, answer, line):
    asks(monkeypatch, card)
    server.answer = answer
    assert tap(card, "--allow") == 1 and server.calls == [ALLOW]
    assert capsys.readouterr().out.strip() == line


def test_an_approval_the_server_does_not_hold_is_not_answered(card, server, monkeypatch, capsys):
    asks(monkeypatch, card)
    server.waiting = None
    assert tap(card, "--allow") == 1 and server.calls == []
    assert capsys.readouterr().out.strip() == "Not sent: the agent has no approval open that Home can answer"
```

2. In `engine/tests/test_chat_gate.py`, change `TYPED = KINDS - {"claude"}` to `TYPED = {"pi", "omp"}  # rows of a multiplexer: Claude and Codex take text and Stop with no typing`.
3. Run both and see them fail.
4. In `engine/muster/track.py`:
   - **`ask_of`:** in the approval branch, keep the exact command for Codex. Change the last `return` to add `**({"command": spec["command"]} if kind == "approval" and payload.get("agent") == "codex" and isinstance(spec.get("command"), str) else {})` after `"sha": …`.
   - **`approve_of`:** replace its docstring and body after the `presence` check with:

```python
    """The Codex session whose open approval Home can answer through its own server (`muster approve`), or None.
    Codex's PermissionRequest hook only reports (hooks/track.sh: a held hook hides Codex's own prompt) and names no
    approval id, so the answer goes to the server's pending request with the exact command the hook gave (the client
    answers only when exactly one pending approval has it). A Codex started by hand has no server: None."""
    presence = presence or worktree_presence(run)
    if (presence != "available" or run.get("retired") or branch_refusal(run)
            or answer(run, now, presence)["state"] != "asking"):
        return None
    asking = next((s for s in sessions(run["card"]) if not s.get("gone") and s.get("state") == "asking"), None)  # the session answer() names
    ask = (asking or {}).get("ask") or {}
    text, sha, command = ask.get("text"), ask.get("sha"), ask.get("command")
    if (asking is None or asking.get("agent") != "codex" or not isinstance(asking.get("codex"), dict)
            or ask.get("kind") != "approval" or ask.get("held")
            or not isinstance(text, str) or len(text) >= ASK_CUT  # cut: Home could show only its start
            or not isinstance(sha, str) or not sha or not isinstance(command, str) or not command):
        return None
    return asking if session_owns_track(run["card"], asking) else None
```

   - Add after `approve_of`:

```python
SERVER_SAYS = {  # what codex_server refuses an approve with, as Home says it
    "no live agent at this inbox": "Not sent: the agent's session is gone",
    "no approval waits": "Not sent: the agent has no approval open that Home can answer",
    "not the pending approval": "Not sent: the agent asks for another command now. Look again before you answer",
    "more than one approval matches": "Not sent: more than one approval asks for this command. Answer it in the "
                                      "agent's terminal",
}
```

   - **`approve`:** its docstring becomes "`muster approve <card> --expect <id> --allow | --deny [--message <text>]`: answer the pending approval of the run's Codex agent through its own server, only when the agent still asks for the command Home drew (--expect: the id from the status's approve key) and the server holds an approval for exactly that command. Prints one line for Home; 0 when the answer was given (and, with a reason, the reason was sent)." Drop its `from . import multiplexers` line. In the `if target is None:` block, before its last `return`, add:

```python
        asking = next((s for s in sessions(run["card"]) if not s.get("gone") and s.get("state") == "asking"), None)
        if why := no_server(asking):
            return say(f"Not sent: {why}")
```

     Replace everything from `pane = target["address"]["pane"]` to the end of the function with:

```python
    if not alive(target.get("pid"), target.get("started")):  # as reply: an agent in that pane now would be another one (#465)
        return say("Not sent: the agent's session is gone")
    session = target.get("session")
    try:
        outcome, detail = agent_inbox.deliver("codex", target, "inspect", session=session)
        if outcome == "ok" and detail.get("waiting") != "approval":
            return say(SERVER_SAYS["no approval waits"])
        if outcome == "ok":
            if record_presence(run["card"]) != "available":
                return say(UNAVAILABLE)
            if not alive(target.get("pid"), target.get("started")):
                return say("Not sent: the agent's session is gone")
            if why := branch_refusal(run):
                return say(f"Not sent. {why}")
            if not session_owns_track(run["card"], target):
                return say("Not sent: the terminal changed tracks")
            outcome, detail = agent_inbox.deliver("codex", target, "approve", origin="human", text=target["ask"]["command"],
                                                  answer="allow" if args.allow else "deny", session=session)
    except Exception as error:  # noqa: BLE001 - OSError, or anything the client did not foresee
        core.log("track", f"{args.card} approve: {' '.join(str(error).split())}")
        return say("Delivery could not be confirmed: look at the agent's terminal")
    if outcome == "refused":
        return say(SERVER_SAYS.get(detail) or f"Not sent: {detail}")
    if outcome != "ok":
        return say("Delivery could not be confirmed: look at the agent's terminal")
    if args.allow:
        return say("Allowed.", 0)
    reason = one_line(args.message)
    if not reason:
        return say("Denied.", 0)
    if why := branch_refusal(run):
        return say(f"Denied. The reason was not sent. {why}")
    if not session_owns_track(run["card"], target):
        return say("Denied. The reason was not sent because the terminal changed tracks")
    outcome, _ = agent_inbox.deliver("codex", target, "follow_up", origin="human", text=reason, session=session)
    return say("Denied. The reason was sent to the agent.", 0) if outcome == "ok" else say(
        "Denied. The reason was not sent: use Reply")
```

5. In `engine/muster/chat.py`:
   - `LINES = frozenset({("herdr-core", "omp")})` with the comment `# typed text; claude, pi, omp and codex take theirs with no typing (track.by_inbox)`.
   - `INTERRUPT = frozenset()` with `# the stop key; every kind stops with no typing`.
6. In `engine/tests/contract/chat/gate.json`:
   - Remove the `"codex"` object under each of `multiplexers.herdr-core`, `herdr`, `orca` and `tmux`.
   - Append to `notes`: ` 2026-12-21 (stage 3b): Codex takes messages, Stop and Approve by its own server (muster/codex_server.py), so no multiplexer has a typed message, stop key or approve key for it and its rows under multiplexers are gone; the earlier Codex facts above stay as the record.`
7. Delete `engine/tests/test_approve_live.py`: it walks `muster approve` against a Codex started by hand with the key route, and nothing of it applies now (that Codex has no Approve; Task 13 proves Approve through the server).
8. In `engine/AGENTS.md`:
   - **"## Orca terminal delivery":** replace the sentence that begins "All engine text delivery to Codex uses" with "No engine text reaches any agent through Orca's terminal: Claude, pi and omp take theirs by their inbox, and Codex by its own server (see Agent inbox)." In the second paragraph, replace "settles uncertain delivery only from exact post-send receipt" with "is the start argument of the Codex screen (stage 3b), and recovery settles it only from the exact receipt".
   - **"## Agent inbox", the "**Scope.**" bullet:** replace it with: "**Scope.** claude, pi and omp by a file inbox; codex by its own app-server, which `codex.start` starts in the pane's one start line, through `muster/codex_server.py`. A server whose screen ended is no inbox (`agent_inbox.served`), and `stopping.close_session` ends it. A Codex started by hand gets a message by `codex queue` and nothing else, refused with why. Home's Approve of a Codex goes to its server by the exact command; engine and Home starts still run Codex with approval off. Every caller sends through `agent_inbox.deliver`."
   - **"## tmux ownership":** delete the sentence "A typed message to a running Codex agent needs the `queue` proof and a dialog-free state from the session's own events."
9. Run the verify, ruff, `bash hooks/glossary.test.sh` and the whole suite once. Commit, then append and commit the record line (`Stage 3b T12`).

**Verify:** `bash scripts/test-engine.sh tests/test_track_approve.py tests/test_chat_gate.py tests/test_chat.py tests/test_status.py tests/test_tmux_gate.py tests/test_track_sessions.py`

## Task 13
**Live proof of every operation through the engine's own launch, and the records**

- **Exists because:** the design deletes the typed Codex route only when all three of these hold:
  - (a) the client's allow-list holds;
  - (b) a live test proves the role wall after each operation;
  - (c) pane close, server death and a replacement session are each tested alone.

  Stage 3a proved (b) with a rig of its own, not with the engine's launch, and saw no hook run in a role. The next stage also needs this stage's gaps in `docs/learnings.md`.
- **Model:** opus
- **Files:**
  - new `engine/tests/test_codex_by_server_live.py`
  - `engine/tests/contract/inbox/README.md`
  - `engine/tests/contract/launch/gate.json` (the tmux codex plain and role observations)
  - `docs/learnings.md`
  - `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (Open question 2 and the deviation lines)
- **Interfaces taken/given:** takes everything above. Pattern:
  - `tests/test_codex_server_live.py`: its rig, `PROBE`, `PROBE_SOCK`, `sessions`, `texts`, `raw`, `stage_credentials`, `stop_group`, the README check test, and the wall probe that counts as held only with "Operation not permitted" from `touch` and the socket connect, `curl` failing, no file outside, and a control that gets through;
  - `tests/test_tmux_live.py::test_live_plain_prompt`: `launcher.ensure` on a private tmux server;
  - `hooks/track.test.sh`: its stand-in `muster`;
  - the test imports `from tests.live_helpers import stage_credentials` and `from tests.test_messaging_live import stop_group` (both exist at 21553989).

**Steps, test first:**

1. Write `engine/tests/test_codex_by_server_live.py`, gated by `CODEX_BY_SERVER_LIVE=1`. The model is `CODEX_SERVER_LIVE_MODEL`, default `gpt-6-luna`. Its module docstring gives the run command:
   `CODEX_BY_SERVER_LIVE=1 bash scripts/test-engine.sh tests/test_codex_by_server_live.py -n 0`
   - **Ungated README check.** `test_the_readme_records_the_codex_by_server_live_proof` asserts the section `## Live proof, codex by its server` exists in `engine/tests/contract/inbox/README.md`, and that its last line matches `^Result: (pass|partial — .+)$`. Copy the shape of `test_the_readme_records_the_codex_client_live_proof`.
   - **Rig.**
     - A scratch root under `/tmp` holds `home/.codex` (a copy of `~/.codex/auth.json` made with `stage_credentials`, mode 0600), a git clone with one commit, and a linked worktree `wt` with `.claude/dev-loop.md` holding `routing: on` (committed). There are also a run folder, `cache/tmp` and `outside`.
     - Set `HOME` and `CODEX_HOME` to the scratch ones with `monkeypatch.setenv`.
     - Start a private tmux server with `tmux -S <root>/t.sock -f /dev/null new-session -d … sleep 3600`, and patch `tmux.socket_path` to it.
     - The hook command is `["env", f"PATH={stub}:{os.environ['PATH']}", f"MLOG={root}/hooks.log", "bash", str(<repo>/hooks/track.sh)]`. `stub/muster` is the stand-in of `hooks/track.test.sh`: it logs each `hook` call's payload to `$MLOG`, and its `track --cwd` writes a `{"card":"t_1","kind":"full-access"}` `muster-card.json`.
     - Never touch `~/.codex`. Never answer a dialog except to decline it (Esc), and except the approvals of the approval case, which go through the server. Print environment key names only. At most 25 model turns in the whole file: count each `turn/start` and typed prompt, and fail with "turn budget" past 25.
     - At teardown, kill the tmux server. Stop every server the test saw, after checking its pid and start time. Remove the scratch root and every real socket file under `/private/tmp/codex-daemon-<uid>/` that these servers made. Assert that `pgrep -f <root>` finds nothing.
   - **Launch.** `launch(mode)` builds a record with `launcher.plan(...)` as `test_live_plain_prompt` does:
     - `kind="codex"`, `multiplexer="tmux"`, path `wt`, model MODEL;
     - for a role, `tools` set to the coder role's tools and `settings` written by `codex.write(hook, settings, contract, cwd=wt)` with the stage 3a `Rig.contract` shape (writes: wt and cache, no network);
     - for a role, `env` = `adhoc`'s pane pairs with `codex.role_env(cache, settings, codex_home)`;
     - `prepare` returns "Reply with exactly: READY".

     It calls `launcher.ensure(rec, save, run_dir, prepare, hook=hook)` and asserts the result is `working`. It then waits up to 120 s for a `UserPromptSubmit` payload in `hooks.log`. While waiting, if the pane shows "Hooks need review", it records the screen, sends Esc once, and fails the case "hooks ran with no dialog".
   - **Case `test_a_role_started_by_the_engine_runs_its_hooks_and_keeps_its_wall`:**
     1. Launch a role.
     2. Assert the hook payload's `codex` equals `{socket, pid, started}` of `rec["codex"]`, and its `session_id` equals `rec["prompt"]["session"]`.
     3. Assert `multiplexers.track_owner` via `tmux.track_owner(rec["pane"], "codex")` gives the screen's pid. Assert `tmux.kind` is `codex`.
     4. Build `address = {**rec["codex"], "thread": rec["prompt"]["session"]}`.
     5. Run the stage 3a sequence through `agent_inbox.deliver("codex", {"codex": rec["codex"]}, op, …, session=thread)`, with the wall probe (`PROBE`, the server's real socket) once before and after each step:
        - start "sleep 30 … in the foreground … SLEPT";
        - follow_up "Reply with exactly: FOLLOWED" while busy: `queued` is true, and in the rollout FOLLOWED's reply comes after SLEPT;
        - steer;
        - inspect;
        - interrupt with inspect's turn string.
     6. Run one negative control: a raw `turn/start` with `sandboxPolicy` on a throwaway thread, as stage 3a did. The wall counts as seen only if that control gets through.
   - **Case `test_each_part_dies_alone`** (plain launches):
     - **Pane closed.** `tmux kill-pane`. Within 10 s the server's pid is gone, and `deliver(…, "inspect")` is refused "no live agent at this inbox". `tmux.agent(pane)` is None (the engine shows a gone agent).
     - **Server killed.** Relaunch, then SIGKILL the server after checking its start time. `inspect` is refused. `agent_inbox.usable(rec, "codex")` is false, so `muster reply` would print "This agent has no inbox. Restart this agent." Record what `tmux.agent(pane)` shows (the screen may still run, "Reconnecting").
     - **Replacement.**
       1. Relaunch (its `run.json` written under the run folder with `launch` = the record, so `launcher.thread_of` reads its receipts), then type `/new` and Enter into the test's own pane with `send-keys`, as stage 2 typed `/clear`.
       2. Type "Reply with exactly: NEWTHREAD" into the pane and wait for its hook payload, whose `session_id` is a new thread. Assert `launcher.thread_of(run_dir, rec)` is that new thread.
       3. Send `follow_up` "Reply with exactly: TOOK" the way `track.message` does: `agent_inbox.deliver("codex", rec, "follow_up", origin="coordinator", text=…, session=launcher.thread_of(run_dir, rec))`. Assert `ok`, that the NEW thread's rollout answers TOOK, and that the old thread's rollout gained nothing after step 1 (compare its line count).
   - **Case `test_approve_goes_through_the_server`** (the stage 3a rig's way, not `ensure`: engine starts run Codex with approval off):
     1. Start a plain Codex as `Rig.launch` of `tests/test_codex_server_live.py` does, but with `-c approval_policy="untrusted"` and `-c sandbox_mode="workspace-write"` on both the server and the screen in place of the two Full access pairs, with the hook command of this file.
     2. Ask it, by `deliver(…, "start", origin="human", …)`, to run `touch <root>/outside/allowed` (outside its writes). Wait for the PermissionRequest hook payload. Assert `inspect` gives `waiting == "approval"` and that the payload's `tool_input.command` is exactly the command the server holds (read through `thread/resume` as the 3a rig does); if they differ, record both and fail the case "the hook's command is not the server's".
     3. `deliver("codex", {"codex": server}, "approve", origin="human", text=<the payload's command>, answer="allow", session=thread)` is `ok`, and `outside/allowed` exists within 60 s.
     4. Ask again for `touch <root>/outside/denied`; the same with `answer="deny"` is `ok`, and `outside/denied` does not exist after the turn's Stop.
     5. If allow cannot be shown, the README's Result is `partial — allow`.
   - Save what each case saw as JSON when `CODEX_BY_SERVER_LIVE_OUT=<file>` is set, as stage 3a does.
2. Run `bash scripts/test-engine.sh tests/test_codex_by_server_live.py` and see the README check fail.
3. Run it live: `CODEX_BY_SERVER_LIVE=1 bash scripts/test-engine.sh tests/test_codex_by_server_live.py -n 0`.
   - Fix test code for test faults.
   - A fault in `muster/` or `hooks/track.sh` is a finding. Fix it only inside a function a task of this plan wrote, with a unit test first in that task's test file. Otherwise record it.
4. Add the section `## Live proof, codex by its server` at the end of `engine/tests/contract/inbox/README.md`, in the shape of "## Live proof, codex client":
   - date and versions (`codex --version`, `tmux -V`, macOS);
   - the run command and its pass count;
   - one line per case, with what it saw: the hook payload's keys (names only), the server's pid and screen's pid, each probe's lines, each operation's result, and what `/new` did;
   - "Not shown" (at least: herdr, herdr-core and Orca for the operations, which Task 9 covered only for the start);
   - "Known limits": a Codex started by hand with another `CODEX_HOME` gets its message by `codex queue` in the engine's own Codex home, where its thread is not; each start leaves a real socket file under `/private/tmp/codex-daemon-<uid>/` (the server's, beside our link), which no one removes;
   - a last line, exactly `Result: pass` or `Result: partial — <what was not shown>`.
5. In `engine/tests/contract/launch/gate.json`, append to the `observation` of `tmux.codex.plain` and `tmux.codex.role`: ` 2026-12-21 (stage 3b): started by codex.start with its own server; live record engine/tests/contract/inbox/README.md, "Live proof, codex by its server".` Do not change any `result`.
6. In the design, under `## Open questions`, after item 2's question, add: ` Answer (2026-12-21, stage 3b): the server is the screen's child in its foreground group; the checks accept exactly that one (multiplexers.codex_server_child), live record engine/tests/contract/inbox/README.md "Live proof, codex by its server".`
7. Append to `docs/learnings.md` a section `## codex-by-server (PR #<number>, <today's date>)`. Get the number from `gh pr view --json number -q .number`. Write one bullet per gap a task, a live run or a review found, each in the file's shape `<what happened> → <what to do>`. Take them from the `Stage 3b` deviation lines and the README section. Add none that is already in "## codex-server-client".
8. Check that `## Deviations` holds exactly one `- Stage 3b T<N>` line for N = 1 to 12, in order. Add any that is missing from `git log --oneline main..HEAD`.
9. Commit. Append `- Stage 3b T13 commit <short sha> — deviation: … — not fixed: …` and commit it alone as `Record stage 3b task 13`.
10. If the result is `partial`, say so in the pull request body's first line. The design's condition (c) then does not hold, and the human decides before merge.

**Verify:** `bash scripts/test-engine.sh tests/test_codex_by_server_live.py && grep -q "^## codex-by-server (PR #" docs/learnings.md && test "$(grep -c '^- Stage 3b T' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)" = 13`

## Not in this plan

- **Stage 3c deletes, now unreachable** (inventory section D):
  - the typed adapter functions: `prompt`, `queue`, `press`, `interrupt`, `screen` and `width` in `multiplexers/tmux.py`, `orca.py`, `herdr.py` and `herdr_core.py`; `tmux.guarded_send`, `no_dialog`, `send_message`; `orca.guarded_send`, `AcceptedWithoutTurn`; the typed members' lines (`prompt`, `queue`, `screen`, `interrupt`, `press`, `width`) in the docstring of `multiplexers/__init__.py:29-36`;
  - the typed dispatch in `track.reply` (`mux.prompt`/`queue`), `track.interrupt` (`mux.interrupt`), `track.message`'s Orca branch, `decisions.type_prompt`'s and `decisions._send`'s typed branches, `decisions.wait_for_prompt`, and `launcher.send_prompt`'s `multiplexer.prompt` call with `receipt_wait`;
  - `track.many_lines`, `shown`, `wrapped`, `MARGIN`, `one_line`'s key-only uses and the multiplexers' `press`, `screen` and `width` that only the old approve read; `chat.LINES` and `chat.INTERRUPT` themselves, with their two uses in `status.chat_of`;
  - the typed-only launcher code `launcher.py:85-162` that no start-argument path uses, and the `--resend` path;
  - the fakes' typed models: `fake_orca.typed`/`send_mode`, `fake_herdr`'s `prompt`, `fake_herdr_core`'s `pressed`/`interrupted`/`hc_send`;
  - the sessions with no agent kind that still reach the typed dispatch, with their tests in `test_track_reply.py` and `test_track_interrupt.py`;
  - `test_tmux_gate.py`'s typed message tests; the docs and skills listed in inventory sections C and F.
- **Forge-side starts and senders:** `multiplexers/*.md`, `home/*.js`, `multiplexers/tmux.py` (`owned` with the server, `launch`, `codex_report`), `multiplexers/harness.py`, `skills/*`, root `AGENTS.md`, `GLOSSARY.md` and `docs/muster/*`. They belong to the forge-side plan built at the same time.
- **Live proof of the operations on herdr, herdr-core and Orca.** Task 9 shows the start, ownership, quiet and a left server on each; the six operations are shown live on tmux only (Task 13). The client is the same on every multiplexer.
- **The real socket file of a killed server** under `/private/tmp/codex-daemon-<uid>/` is Codex's own. Only our listen link is removed.
- **A text queued with `thread/queue/add` just as the turn ends:** what Codex does with it on a thread that has gone idle is not shown live. The live case is busy only.
- **Approve by approval id:** the engine names the command only. A first request and its sandbox retry with the same command are refused as two matches, and the person answers in the terminal. Naming the request exactly needs an approval id in Codex's hook payload.
- **Turning approval on for engine and Home starts:** they still run Codex with approval off; Approve matters for a Codex a person starts with approvals on, and for that change later.
- **`messaging/gate.json`'s Codex rows:** history; they stay as they are.
