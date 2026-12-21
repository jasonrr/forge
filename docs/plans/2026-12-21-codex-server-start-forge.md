# Stage 3b-forge: Forge starts Codex with its own app-server, so nothing is typed to a Codex that forge starts

Goal: every Codex that the forge side starts (Home's Start work, the skills' multiplexer files for the Herdr app, herdr, Orca and tmux, and `multiplexers/tmux.py launch`) starts through one start helper, `multiplexers/codex-start.sh`. The helper starts a Codex app-server of its own, then the Codex screen with `--remote`. A Codex started this way has a return address (`harness.py address codex`) on every multiplexer. A worker's report reaches it through `harness.py report` (`codex queue --remote`), with no typed input. A Codex that neither the start helper nor the engine started has no address of this kind, and the refusal says why. A server whose Codex screen ended gets no message, and the next start of the helper ends it.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `feat/codex-server-start-forge`

Whole-feature verify: `bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && node --test home/*.test.js && python3 multiplexers/pairs_live.py --self-test && bash hooks/standards.test.sh`

(Why this differs from the line the brief proposed: `bash hooks/multiplexers.test.sh` already runs `python3 multiplexers/tmux_test.py` and `python3 multiplexers/harness_test.py` at its lines 84-85, with `PYTHONDONTWRITEBYTECODE=1`. After Task 1 it also runs `bash multiplexers/codex-start.test.sh`. The pair runner's offline check is `python3 multiplexers/pairs_live.py --self-test`, from its docstring. `node --test home/*.test.js` is the Web Home line in `AGENTS.md` "Test:". `bash hooks/track.test.sh` is the hook's own test (Task 4). Task 10 changes three files under `engine/tests/`, so the pull request also runs the engine suite, `bash scripts/test-engine.sh`, and Task 10's Verify runs its gate test. Every command was checked to exist.)

## What every task must know

- Repository `/Users/jasonrosoff/Code/forge`. Read `AGENTS.md` first. The scope is the forge side: `multiplexers/`, `home/`, `hooks/multiplexers.test.sh`, `hooks/track.sh`, `hooks/track.test.sh`, root `AGENTS.md` and records. Under `engine/` this plan changes only three test files, in Task 10: `engine/tests/contract/messaging/gate.json`, `engine/tests/contract/messaging/README.md` and `engine/tests/test_messaging_gate.py`. The engine plan built at the same time (`docs/plans/2026-12-21-codex-by-server.md` on `feat/codex-by-server`) owns everything else under `engine/` and touches none of those three. The forge side and the engine never import each other. (documented, `AGENTS.md`)
- The engine plan's Task 4 makes a `hooks/track.sh` change for the same reason as Task 4 here. Task 4 here takes its hook and test steps, with one fault fixed (`server_hop` read the screen's whole line, prompt included). Whichever branch merges second keeps the text of this plan's Task 4 for `hooks/track.sh` and `hooks/track.test.sh`, and keeps only its own other files. (documented, both plans)
- `skills/coordinate/SKILL.md` is a byte copy of `engine/skills/coordinate/SKILL.md`, held by `bash hooks/standards.test.sh`. Its Codex lines (144-165) belong to the engine plan, so this plan leaves them alone. No other skill names a Codex start line: `skills/start/SKILL.md:33` and `skills/plan/SKILL.md:76` read the multiplexer file's `### Agent`. (documented)
- Words: use `GLOSSARY.md` words and never a word on an `_Avoid_` line. For example, say "multiplexer", never "host", and never "mailbox", "card", "walled" or "store". `bash hooks/glossary.test.sh <path>` checks one file.
- Codex 0.179.0, server plus `--remote` screen (probe 3b; **verified live 2026-12-20**):
  - The start line that works: start `codex app-server --listen unix://<sock>` in the background, wait for the socket, then `exec codex <flags> --remote unix://<sock> [--cd <dir>] [first prompt]`. Run it as the pane's start command, as a script file. If its lines are typed one by one into an interactive shell, job control moves the server into a process group of its own.
  - After the `exec`, the app-server is a **child** of the Codex screen and in its foreground process group.
  - The app-server is the parent of every hook and tool process. Tool commands and `codex-code-mode-host` have process groups of their own.
  - When the pane is killed while the screen runs, the server dies too (it gets SIGHUP in the foreground group) and removes its socket link and the real socket file. When the screen ends and the pane's shell stays, the server stays: see F3 below.
  - The screen's own flags decide the thread's sandbox. So the screen keeps today's flags (`--dangerously-bypass-approvals-and-sandbox`), and the server needs none.
  - The thread's folder is the screen's `--cd` when given, else the server's folder. The helper starts both in the same folder.
  - Hook `-c` pairs given only to the screen are ignored: hooks run in the server.
  - "Hooks need review" opens only when the screen's argv lacks `--dangerously-bypass-hook-trust`. The start helper adds that flag to the screen, once (the human's decision of 2026-12-21; the engine did so already). So a Codex that the helper started does not show the dialog; a Codex started by hand still does. Never answer a Codex dialog, except to decline it (Esc).
- A Unix socket path is at most 104 bytes on a Mac, so the helper uses a short folder under `/tmp` (as `relay.sockets()` in `engine/muster/relay.py:66` does). The requested path is a link to a real socket file in `/private/tmp/codex-daemon-<uid>/`. A killed app-server left both there (stage 3a T5 deviation, 2026-12-20); on TERM or HUP the server removes both itself (2026-12-21). (verified live)
- Forge already reaches a Codex by its server, and none of this code changes:
  - `multiplexers/tmux.py:163 codex_address()` walks up from the tool process to the one ancestor whose argv `codex_endpoint` (`:114`) accepts: `codex app-server`, then only `-c k=v` pairs (`-c` or `--config`, a value that holds `=` and does not start with `-`, lines 120-121), then exactly `--listen unix:///<abs>`. So the `-c` pairs that the helper copies to its server (Task 1) keep the address working, and a match on our socket is a match on the endpoint only. It needs `CODEX_TOOL_CALL_ID`, and `CODEX_THREAD_ID == CODEX_SESSION_ID`, in the tool's environment. It raises `CodexAddressRefused(<fixed stage>)`.
  - `validate_codex_address` (`:202`) and `codex_report` (`:222`, `codex queue --remote unix://<path> --thread <id> --message <line>`) are the checks and the send.
  - `multiplexers/harness.py:110 address('codex')` and `:119 report` (a row with `thread` goes to `codex_report`) work from any multiplexer: they read only process ancestry and the socket.
  - The codex-dispatcher pair cases of 2026-12-20 used this exact route, with a shared server. (verified live 2026-12-20, `engine/tests/contract/messaging/README.md:225-238`)
- The human's decisions (2026-12-20/21):
  - No typed fallback.
  - No broker or daemon of ours. Codex's own app-server is accepted.
  - The one-pane-one-agent checks may accept **exactly** `codex app-server [its -c pairs] --listen unix://<our socket>` as the child of the one Codex screen, and nothing else.
  - A sender never uses a server of ours whose screen has ended, and the helper ends such servers; nothing new runs in the pane for it (2026-12-21).
  - A refusal always says why.
  - Results are ok, refused or uncertain, and nothing is ever sent again.
  - "Packages are fine, a hard tie to one platform is not."
- "Our socket" has exactly two shapes, and the checks match both with one pattern, `unix:///tmp/(fcx\.[A-Za-z0-9]+/s|muster-[0-9]+-[0-9a-f]{8}/codex-[0-9a-f]{16}\.sock)`:
  - `unix:///tmp/fcx.<6 letters or digits>/s`: forge's start helper (`mktemp -d /tmp/fcx.XXXXXX`). Only these are ended as left-overs (Task 1).
  - `unix:///tmp/muster-<uid>-<8 hex>/codex-<16 hex>.sock`: the engine, once the engine plan has merged. Its folder is `relay.sockets()` (`engine/muster/relay.py:66-77`: `SOCKET_BASE / f"muster-{os.getuid()}-{digest}"`, `SOCKET_BASE = Path("/tmp")` at line 54, `digest` = 8 hex), and the file is `codex-<16 lowercase hex>.sock` (engine plan). Such a Codex can run forge skills on tmux too. The forge side reads that shape and imports nothing.
- The flags were checked against `--help` on this machine (documented, 2026-12-21):
  - codex-cli 0.179.0: `--remote <ADDR>` (`unix://PATH`), `--no-daemon` ("Run without the shared background server"), `-C/--cd`, `-m/--model`, `[PROMPT]`, and `codex app-server --listen <URL>`.
  - hc 0.1.23: `hc run [--bg] [--name] [--cwd] [--no-notify] [ARGV]...`. Its skill says "Codex must run with `--no-daemon` …, or its commands execute outside hc". The helper removes `--no-daemon` (F1 below), and the rule still holds: the Codex's commands run under its own app-server, the screen's child inside the hc terminal's process tree (Task 10 checks that tree).
  - herdr-app 0.1.21: `space.new` and `tab.new` take `argv` and `task` (`herdr-app commands`).
  - herdr 0.9.5: `herdr pane run <PANE_ID> <COMMAND>...`, `herdr tab create --workspace --cwd --label --env K=V --no-focus`, and `herdr agent start --kind <KIND>`, which runs "the canonical executable", so it cannot start the helper.
  - Orca 1.4.316: `orca terminal create [--worktree <selector>] [--title] [--command <text>] [--json]`, where `--command` is typed into the terminal's shell and the handle is `.result.terminal.handle`. Also `orca terminal close --terminal <handle>`. `orca agent launch` takes no argv.
  - tmux 3.8a.
- Live facts, Codex 0.179.0, 2026-12-21 (probe of the server left behind; verified live):
  - F1. `--no-daemon` cannot be used with `--remote`: the screen prints "ERROR: --no-daemon cannot be used with --remote." and exits at once. So the helper drops every `--no-daemon` before `--` from what it gives the screen. Every caller and every documented argv keeps it (Home's argv, and the literal that `home/contract.test.js` reads).
  - F2. A first prompt after `--` is accepted with `--remote`. A prompt that starts with `-` and has no `--` before it is refused ("unexpected argument"). So a first prompt always follows a `--` argument.
  - F3. When the Codex screen ends while the pane's shell stays (the Herdr app's wrapper shell, a herdr or Orca pane shell), the server stays running with parent pid 1 and keeps its socket. This holds for `/quit`, Ctrl-C twice and TERM, and a later kill of the pane does not end it. When the pane is killed while the screen runs, the server dies and removes its socket. A screen that exits at once (a bad flag) leaves the server too. No app-server option ends it with its parent, and EOF on its stdin does not end it. So the helper ends left-over servers of its own kind (Task 1), and a sender refuses a server of ours whose screen is gone (Task 3).
  - F4. Ctrl-C during the wait for the socket kills the start shell but not the background server: a background job of a non-interactive `sh` ignores SIGINT. With a trap that kills the server nothing is left, but the trap must `exit`, or the wait loop runs on.
  - F5. A login zsh's `path_helper` moves `/opt/homebrew/bin` in front of `PATH`. A stand-in on `PATH` given in a pane's environment is not found. Set `PATH` inside the command line that runs after the shell started.
- Whether `codex app-server` runs forge's **plugin** hooks (`.codex-plugin`, `hooks/hooks.json`) for a Codex that forge starts is **not yet shown**: the probes used `-c` session hooks, and F1-F5 do not answer it. Task 10 settles it with a stand-in `jq` on `PATH`. Fallback, if they do not run: sending still works; record "Result: partial", and open an issue for plugin hooks on the helper's server as a later design.
- Each task ends the same way. After the task's own commit, append one line at the end of `## Deviations` in `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, shaped like the `Stage 4 T<n>` lines: `- Stage 3b-forge T<n> commit <short sha> — deviation: <what differed from the task text, or none> — not fixed: <what is left, or none>`. Commit that line alone as `Record stage 3b-forge task <n>`.
- Patterns followed:
  - Shell tests with stand-in programs first on `PATH`: `scripts/ci-passed.test.sh`, including its `sleep` that does nothing.
  - A plugin file found beside the code: `Path(__file__).with_name('tmux-settlement.mjs')` (`multiplexers/tmux.py:264`) and `new URL("../hooks/dev-loop.sh", import.meta.url)` (`home/server.js:880`).
  - Pane ownership tests that feed a `ps` table: `multiplexers/tmux_test.py:469`.
- Learnings followed (`docs/learnings.md`):
  - codex-dispatcher-pairs (PR #817): accept only options that cannot change what a check proves.
  - tmux-codex-role (PR #820): print the whole process tree when an ownership check fails live.
  - tmux-pair-reruns (PR #818): use a sonnet-class dispatcher model for exact-ACK cases.
  - muster: agent-inbox: search the docs and skills for typed routes too, and compare paths after `realpath` (`/tmp` is a link).
  - agent-inbox-claude (PR #826): a fake-world change is its own task before the flip. Here, Task 5 wraps in `open()`, so `home/fake.js` needs no change.
  - codex-server-client (PR #829): hooks run in the server, and a server killed without TERM or HUP leaves its socket file.
  - direct-start-herdr-app (PR #828): wait through a missing foreground, and compare environments by key names only.
- Decisions followed:
  - `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`: Codex, stage 3, and Open questions 2 and 3.
  - `docs/decisions/2026-12-16-codex-approve-from-home.md`: Codex approval stays the engine's.

## Task 1

**The start helper `multiplexers/codex-start.sh` and its shell test**

- **Exists because:**
  - A Codex with no app-server of its own can be reached only by typing. A pane runs one start command, so the server and the screen must come from one script. Typing the two lines into the pane's shell instead leaves the server in a process group of its own.
  - A server outlives its screen when the pane's shell stays (F3). Without the clean-up at start, each quit Codex leaves a server running for ever.
- **Model:** sonnet
- **Files:**
  - new `multiplexers/codex-start.sh`
  - new `multiplexers/codex-start.test.sh`
  - `hooks/multiplexers.test.sh` (one line)
- **Interfaces taken/given:**
  - Gives the command `sh <plugin>/multiplexers/codex-start.sh codex [codex options] [-- first prompt]`. The first argument must be the codex program (base name `codex`), else exit 2.
  - First it ends left-over servers of its own kind: each process of this user whose parent pid is 1 and whose command is exactly `<any path>codex app-server [-c pairs] --listen unix:///tmp/fcx.<letters or digits>/s`. It sends TERM and removes that server's `/tmp/fcx.<…>` folder.
  - Then it starts `"$1" app-server [the -c pairs] --listen unix:///tmp/fcx.XXXXXX/s` in the background, with its output in `<folder>/log`. The `-c` pairs are every `-c <value>` found among the arguments before `--`, in order, byte for byte (hooks and settings given only to the screen are ignored for what runs in the server, seen live 2026-12-20).
  - It waits at most 30 s for the socket. A TERM, INT or HUP during the wait ends the server and exits 130 (F4).
  - Then it runs `exec "$1" --remote unix://<sock> <the other arguments>`. They are byte for byte, except that each `--no-daemon` before `--` is dropped (F1). Nothing after `--` is ever changed.
  - It prints nothing on success. It exits 1 and prints the server's log on stderr when the socket never comes or the server ends.
  - Tasks 2, 5, 6, 7 and 9 start Codex through it.
- **Steps, test first:**
  1. Write `multiplexers/codex-start.test.sh`, shown below. It follows the pattern of `scripts/ci-passed.test.sh`. It skips, as `engine/AGENTS.md` "Tests inside a sandbox" says, when a Unix socket cannot be bound. A stand-in `ps` prints only the table a case gives it, so the test never ends a real process. Run it: it fails, because the helper is missing.
  2. Write `multiplexers/codex-start.sh`, shown below the test. The folder comes from `mktemp -d`, so it is new and mode 0700 on every start. No stale link can be in it, so the script removes no link; the test checks for a new 0700 folder instead.
  3. In `hooks/multiplexers.test.sh`, add `bash multiplexers/codex-start.test.sh` on its own line after line 86 (`node --test multiplexers/tmux-settlement.test.mjs`).
  4. Run the Verify command, and once more with `dash` as `sh` when `command -v dash` finds one: `d=$(mktemp -d) && ln -s "$(command -v dash)" "$d/sh" && PATH="$d:$PATH" bash multiplexers/codex-start.test.sh; rm -rf "$d"`. Then run `bash hooks/multiplexers.test.sh`. Commit as "A start helper gives each Codex an app-server of its own". Then write the deviation line (see "What every task must know").

The two files below were run together on this Mac (2026-12-21) with `sh` as bash 3.2 and with `dash` as `sh`: `codex-start.test.sh: OK` each time, with no `/tmp/fcx.*` folder and no process left.

`multiplexers/codex-start.test.sh`:

```bash
#!/usr/bin/env bash
# Checks codex-start.sh with a stand-in codex and ps on PATH: left-over servers ended, the server first with the -c
# pairs, the socket awaited with a bound, then the Codex screen with its arguments byte for byte (but --no-daemon before
# "--"), a refusal that prints the server's log, and a TERM during the wait that ends the server. Run from anywhere.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"
fail() { echo "codex-start.test.sh: $*" >&2; exit 1; }
cleanup() {
  for pid in "$t"/*/server.pid "$t"/orphan.pid; do [ -f "$pid" ] && kill "$(cat "$pid")" 2>/dev/null || true; done
  for args in "$t"/*/server.args; do
    [ -f "$args" ] || continue
    sock=$(tr '\0' '\n' < "$args" | tail -n 1); sock=${sock#unix://}
    case $sock in /tmp/fcx.*/s) rm -rf "$(dirname "$sock")" ;; esac
  done
  [ -z "${old:-}" ] || rm -rf "$old"
  [ -z "${kept:-}" ] || rm -rf "$kept"
  rm -rf "$t"
}
trap cleanup EXIT
# A sandbox may refuse a Unix socket: then there is nothing to test here (engine/AGENTS.md, Tests inside a sandbox).
python3 -c 'import socket, sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' "$t/probe.sock" 2>/dev/null || {
  echo "codex-start.test.sh: skipped, a Unix socket cannot be bound here"; exit 0; }
mkdir -p "$t/bin" "$t/fast"
# The stand-in codex. As a server it records its arguments (NUL-separated) and its pid, then binds the socket named by
# its last argument (MODE=ok), binds nothing and stays (MODE=hang), or fails at once with a message (MODE=fail). As the
# screen it records its arguments and whether the socket was there when it started, and exits 7.
cat > "$t/bin/codex" <<'CODEX'
#!/bin/sh
if [ "$1" = app-server ]; then
  printf '%s\0' "$@" > "$OUT/server.args"
  echo $$ > "$OUT/server.pid"
  for last do :; done
  case $MODE in
    fail) echo "server failed: no login" >&2; exit 3 ;;
    hang) exec python3 -c 'import time; time.sleep(60)' ;;
  esac
  exec python3 -c 'import socket, sys, time; s = socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); s.listen(); time.sleep(60)' "${last#unix://}"
fi
printf '%s\0' "$@" > "$OUT/tui.args"
[ -S "${2#unix://}" ] && echo ready > "$OUT/tui.socket"
exit 7
CODEX
# The stand-in ps prints the table in $PS_TABLE (none by default), so no real process is ever ended by a test.
printf '#!/bin/sh\n[ -z "$PS_TABLE" ] || cat "$PS_TABLE"\n' > "$t/bin/ps"
printf '#!/bin/sh\nexit 0\n' > "$t/fast/sleep"  # a sleep that does nothing: the 30 s bound passes at once
chmod +x "$t/bin/codex" "$t/bin/ps" "$t/fast/sleep"
start() {  # start <run> <mode> <extra PATH> <arguments...>
  mkdir -p "$t/$1"
  PATH="$3$t/bin:$PATH" OUT="$t/$1" MODE="$2" sh "$here/codex-start.sh" "${@:4}" > "$t/$1/out" 2>&1
}
socket_of() { s=$(tr '\0' '\n' < "$t/$1/server.args" | tail -n 1); echo "${s#unix://}"; }

# 1. The server first, then the screen with --remote and every other argument byte for byte; nothing printed.
args=(codex --cd '/a b' -m 'x"y' '' 'line one
line two $(not run) `nor this` *')
set +e; start one ok "" "${args[@]}"; code=$?; set -e
[ "$code" = 7 ] || fail "the screen did not run (exit $code): $(cat "$t/one/out")"
[ ! -s "$t/one/out" ] || fail "it printed: $(cat "$t/one/out")"
[ "$(cat "$t/one/tui.socket" 2>/dev/null)" = ready ] || fail "the screen started before the socket was there"
sock=$(socket_of one)
case $sock in /tmp/fcx.??????/s) ;; *) fail "unexpected socket path $sock" ;; esac
[ "$(ls -ld "$(dirname "$sock")" | cut -c1-10)" = drwx------ ] || fail "the socket folder is not 0700"
printf '%s\0' app-server --listen "unix://$sock" | cmp -s - "$t/one/server.args" || fail "the server got other arguments"
printf '%s\0' --remote "unix://$sock" "${args[@]:1}" | cmp -s - "$t/one/tui.args" || fail "the screen got other arguments"

# 2. Each start makes a new folder.
set +e; start two ok "" codex; set -e
[ "$(socket_of two)" != "$sock" ] || fail "two starts shared one socket folder"

# 3. A server that ends at once: exit 1 with its log, no screen, its folder gone. The fast sleep: dash keeps the ended
# server as a zombie, which kill -0 still finds, so only the bound ends the wait there.
set +e; start three fail "$t/fast:" codex; code=$?; set -e
[ "$code" = 1 ] || fail "a failed server gave exit $code"
grep -q 'server failed: no login' "$t/three/out" || fail "the server's log was not printed"
[ ! -f "$t/three/tui.args" ] || fail "the screen started with no server"
[ ! -d "$(dirname "$(socket_of three)")" ] || fail "a failed start left its folder"

# 4. A server that never makes its socket: the bound ends the wait, the server is stopped, exit 1, no screen.
set +e; start four hang "$t/fast:" codex; code=$?; set -e
[ "$code" = 1 ] || fail "a server with no socket gave exit $code"
[ ! -f "$t/four/tui.args" ] || fail "the screen started with no socket"
for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$(cat "$t/four/server.pid")" 2>/dev/null || break; /bin/sleep 0.2; done
! kill -0 "$(cat "$t/four/server.pid")" 2>/dev/null || fail "the server that never listened was left running"

# 5. Any other first program is refused before anything starts.
set +e; start five ok "" claude --x; code=$?; set -e
[ "$code" = 2 ] || fail "another program gave exit $code"
[ ! -f "$t/five/server.args" ] || fail "a server started for another program"

# 6. The -c pairs before "--" also go to the server, before --listen; --no-daemon before "--" is dropped for the screen;
# what follows "--" is never touched.
set +e; start six ok "" codex --no-daemon -c 'a b="c d"' -m m -- --no-daemon -c 'p=q'; code=$?; set -e
[ "$code" = 7 ] || fail "case six: the screen did not run (exit $code): $(cat "$t/six/out")"
sock=$(socket_of six)
printf '%s\0' app-server -c 'a b="c d"' --listen "unix://$sock" | cmp -s - "$t/six/server.args" || fail "the server did not get exactly the -c pairs"
printf '%s\0' --remote "unix://$sock" -c 'a b="c d"' -m m -- --no-daemon -c 'p=q' | cmp -s - "$t/six/tui.args" || fail "the screen got other arguments"

# 7. A server left with parent pid 1 on an fcx folder is ended and its folder removed; other lines are left alone.
( /bin/sleep 60 & echo $! > "$t/orphan.pid" )  # its parent ends at once: parent pid 1, as a left-over server
( /bin/sleep 60 & echo $! > "$t/seven.pid" )
orphan=$(cat "$t/orphan.pid"); other=$(cat "$t/seven.pid"); echo "$other" > "$t/two/server.pid"  # cleanup ends it
old=$(mktemp -d /tmp/fcx.XXXXXX); kept=$(mktemp -d /tmp/fcx.XXXXXX); me=$(id -u)
cat > "$t/table" <<TABLE
$me $orphan 1 /opt/homebrew/bin/codex app-server -c a b="c d" --listen unix://$old/s
$me $other 1 codex app-server --listen unix://$kept/s --x
$me $other 99 codex app-server --listen unix://$kept/s
$((me + 1)) $other 1 codex app-server --listen unix://$kept/s
$me $other 1 codex --remote unix://$kept/s
TABLE
set +e; PS_TABLE="$t/table" start seven ok "" codex; code=$?; set -e
[ "$code" = 7 ] || fail "case seven: the screen did not run (exit $code): $(cat "$t/seven/out")"
for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$orphan" 2>/dev/null || break; /bin/sleep 0.2; done
! kill -0 "$orphan" 2>/dev/null || fail "a left-over server was not ended"
[ ! -d "$old" ] || fail "a left-over server's folder stayed"
kill -0 "$other" 2>/dev/null || fail "a process that is no left-over server was ended"
[ -d "$kept" ] || fail "a folder of another process was removed"

# 8. A TERM during the wait ends the server too, and no screen starts.
mkdir -p "$t/eight"
PATH="$t/bin:$PATH" OUT="$t/eight" MODE=hang sh "$here/codex-start.sh" codex > "$t/eight/out" 2>&1 &
helper=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$t/eight/server.pid" ] && break; /bin/sleep 0.2; done
/bin/sleep 0.5  # the trap is set right after the server starts
kill -TERM "$helper"
set +e; wait "$helper"; code=$?; set -e
[ "$code" = 130 ] || fail "a helper given TERM gave exit $code"
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do kill -0 "$(cat "$t/eight/server.pid")" 2>/dev/null || break; /bin/sleep 0.2; done
! kill -0 "$(cat "$t/eight/server.pid")" 2>/dev/null || fail "the server outlived a TERM to its start"
[ ! -f "$t/eight/tui.args" ] || fail "the screen started after a TERM"
echo "codex-start.test.sh: OK"
```

`multiplexers/codex-start.sh`:

```sh
#!/bin/sh
# Starts Codex with a Codex app-server of its own in this one pane, so a process outside the agent can send to it with
# no typed input (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, stage 3b).
#   sh codex-start.sh codex [codex options] [-- first prompt]
# The server gets every "-c <value>" pair found before "--", in order: hooks and settings given only to the screen are
# ignored for what runs in the server (seen live 2026-12-20). The screen gets "--remote <socket>" and then every
# argument, byte for byte, except "--no-daemon" before "--": Codex refuses --no-daemon with --remote (seen live
# 2026-12-21), and a server of its own already keeps this Codex off the shared one. The server is a child of this
# shell, so after the exec it is a child of the Codex screen, in its process group.
# Run it as a pane's start command. Never type its lines into an interactive shell: job control would move the server
# to a process group of its own.
case ${1##*/} in codex) ;; *) echo "codex-start.sh: the first argument must be the codex program" >&2; exit 2 ;; esac
# When the screen ends and the pane's shell stays, its server stays too, with parent pid 1 (seen live 2026-12-21). Its
# screen is gone for good then, because the server only ever was that screen's child. So end every such left-over
# server of this user (exactly the command line below sends, on an fcx folder) and remove its folder.
# Cut test: without this, each quit Codex leaves a server running for ever, and a sender could put a message in a
# thread that no pane shows. Folders of servers that died with their pane stay until the system cleans /tmp.
me=$(id -u)
ps -A -ww -o uid= -o pid= -o ppid= -o command= | while read -r uid pid ppid command; do
  [ "$uid" = "$me" ] && [ "$ppid" = 1 ] || continue
  old=$(printf '%s\n' "$command" |
    sed -nE 's#^([^ ]*/)?codex app-server (-c .* )?--listen unix://(/tmp/fcx\.[A-Za-z0-9]+)/s$#\3#p')
  [ -n "$old" ] && kill "$pid" 2>/dev/null && rm -rf "$old"
done
# A short folder (a socket path is at most 104 bytes on a Mac), new and 0700 on every start.
dir=$(mktemp -d /tmp/fcx.XXXXXX) || exit 1
sock=$dir/s
(
  program=$1
  shift
  n=$#
  prev=
  for a do  # the -c pairs before "--", after the original arguments; then the originals are shifted away
    if [ "$prev" = -c ]; then set -- "$@" -c "$a"; prev=; continue; fi
    [ "$a" = -- ] && break
    prev=$a
  done
  shift "$n"
  exec "$program" app-server "$@" --listen "unix://$sock"
) > "$dir/log" 2>&1 < /dev/null &
server=$!
trap 'kill "$server" 2>/dev/null; exit 130' INT TERM HUP  # a background job of sh ignores Ctrl-C: end it here
n=0
until [ -S "$sock" ]; do
  n=$((n + 1))
  if [ "$n" -gt 300 ] || ! kill -0 "$server" 2>/dev/null; then  # 30 s, or the server ended
    cat "$dir/log" >&2
    kill "$server" 2>/dev/null
    rm -rf "$dir"
    exit 1
  fi
  sleep 0.1
done
program=$1
shift
n=$#
prev=
after=
for a do  # every argument again, without --no-daemon before "--"
  if [ -z "$after" ] && [ "$prev" != -c ]; then
    [ "$a" = --no-daemon ] && continue
    [ "$a" = -- ] && after=1
  fi
  prev=$a
  set -- "$@" "$a"
done
shift "$n"
trap - INT TERM HUP
exec "$program" --remote "unix://$sock" "$@"
```

**Verify:** `bash multiplexers/codex-start.test.sh`

## Task 2

**tmux: a forge-started Codex runs with its own server, and the owner check accepts exactly that server**

- **Exists because:**
  - Without this, `tmux.py launch` still starts a Codex worker with no server, so nothing outside can send to it.
  - A Codex that the helper started fails `owned()`, whose foreground members must equal `[root]`. Every `detect`, `launch` and `close` would then refuse it (probe Q3).
- **Model:** sonnet
- **Files:** `multiplexers/tmux.py`, `multiplexers/tmux_test.py`
- **Interfaces taken/given:**
  - Takes `multiplexers/codex-start.sh` (Task 1).
  - Gives `tmux.START` (the helper's `Path`) and `tmux.OWN_SERVER`, the compiled pattern of "our socket" with its two shapes (see "What every task must know").
  - `owned(row, 'codex')` is now true when the only other foreground member is a direct child of the pane's process, and `codex_endpoint` of that child fully matches `OWN_SERVER`. The match is on the endpoint only: `codex_endpoint` already passes the `-c` pairs before `--listen`.
  - `launch(..., kind='codex', remote=None)` starts `sh <START> codex …` and waits up to 35 s for the owner.
  - The selected shared server mode (`remote` given) is unchanged.
- **Steps, test first:**
  1. In `multiplexers/tmux_test.py`, class `DetectTest`, add the four tests below, after `test_only_claudes_own_caffeinate_is_no_foreground_child` (line 469). Today they fail: `START` and `OWN_SERVER` do not exist, and `owned` refuses the server.
  2. In `multiplexers/tmux.py`, add these lines after `PROC = Path("/proc")` (line 21):

     ```python
     START = Path(__file__).with_name('codex-start.sh')  # a Codex with an app-server of its own, in one pane
     # The two endpoints of a Codex server of its own: codex-start.sh's, and the engine's (relay.sockets(), engine plan).
     OWN_SERVER = re.compile(r'unix:///tmp/(fcx\.[A-Za-z0-9]+/s|muster-[0-9]+-[0-9a-f]{8}/codex-[0-9a-f]{16}\.sock)')
     ```

  3. In `owned` (lines 330-360), replace lines 356-357 (the `if direct and … members == [root] …` condition and its `return True`) with:

     ```python
             others = [pid for pid in members if pid != root]
             # A Codex that codex-start.sh started has its own app-server as a direct child in its foreground group, and
             # nothing else may be there (the human's decision, 2026-12-21).
             server = (kind == 'codex' and len(others) == 1 and table[others[0]][0] == root
                       and OWN_SERVER.fullmatch(codex_endpoint(others[0]) or '') is not None)
             if (direct and current == root and foreground > 0 and group == foreground and root in members
                     and (not others or server) and observe(row['socket'], row['pane_id'], deadline=deadline) == row):
                 return True
     ```

  4. In `launch` (line 425), add these lines after `args.extend(['--', brief])` (line 441):

     ```python
         if kind == 'codex' and remote is None:
             args = ['sh', str(START), *args]  # an app-server of its own; a selected shared server keeps --remote
     ```

     Change `end = time.monotonic() + 5` (line 481) to:

     ```python
                 end = time.monotonic() + (35 if args[0] == 'sh' else 5)  # codex-start.sh waits up to 30 s for its server
     ```

  5. Check that the existing tests still pass unchanged. `test_launch_success_unchanged` and `test_codex_worker_argv_uses_cd_and_no_remote` find `codex` by `index`, and the helper's words come before it. Run the Verify command. Commit as "tmux starts a Codex with its own server and accepts exactly that server". Then write the deviation line.

```python
    def test_a_codex_may_have_exactly_its_own_server_in_the_foreground(self):
        row = {'socket': '/tmp/s', 'pane_id': '%1', 'pid': 11}
        screen = '11 1 11 11 codex --remote unix:///tmp/fcx.Ab12Cd/s'
        own = ['codex', 'app-server', '--listen', 'unix:///tmp/fcx.Ab12Cd/s']
        cases = [
            ('alone', 'codex', screen, own, True),
            ('its own server', 'codex', screen + '\n12 11 11 11 codex app-server', own, True),
            ('settings before listen', 'codex', screen + '\n12 11 11 11 codex app-server',
             ['codex', 'app-server', '-c', 'a b="c d"', '--listen', 'unix:///tmp/fcx.Ab12Cd/s'], True),
            ("the engine's own server", 'codex', screen + '\n12 11 11 11 codex app-server',
             ['codex', 'app-server', '--listen', 'unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock'], True),
            ('another endpoint', 'codex', screen + '\n12 11 11 11 codex app-server',
             ['codex', 'app-server', '--listen', 'unix:///tmp/shared/s'], False),
            ('a server below another process', 'codex', screen + '\n13 11 13 0 zsh\n12 13 11 11 codex app-server', own, False),
            ('two servers', 'codex', screen + '\n12 11 11 11 codex app-server\n14 11 11 11 codex app-server', own, False),
            ('another kind', 'claude', '11 1 11 11 claude\n12 11 11 11 codex app-server', own, False),
        ]
        for name, kind, table, argv, expected in cases:
            with self.subTest(name), patch.object(tmux, 'command', return_value=table), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'process_argv', return_value=argv):
                self.assertIs(tmux.owned(row, kind), expected)

    def test_own_server_has_exactly_two_shapes(self):
        for endpoint, expected in (('unix:///tmp/fcx.Ab12Cd/s', True),
                                   ('unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock', True),
                                   ('unix:///tmp/fcx.Ab12Cd/s2', False), ('unix:///tmp/fcx./s', False),
                                   ('unix:///private/tmp/fcx.Ab12Cd/s', False), ('unix:///tmp/shared/s', False),
                                   ('unix:///tmp/muster-501-ab12cd34/codex-0123.sock', False),
                                   ('unix:///tmp/muster-501-AB12CD34/codex-0123456789abcdef.sock', False)):
            with self.subTest(endpoint):
                self.assertIs(tmux.OWN_SERVER.fullmatch(endpoint) is not None, expected)

    def test_codex_launch_starts_its_own_server_unless_a_server_is_selected(self):
        self.assertTrue(tmux.START.is_file())
        row = {'server_pid': 10, 'pid': 11}
        for kind in ('codex', 'claude', 'pi', 'omp'):
            with self.subTest(kind=kind), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']) as command, patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', return_value=True):
                tmux.launch('/tmp/s', '/tmp', kind, '', 'brief')
                native = list(command.call_args_list[0].args)
                if kind == 'codex':
                    start = native.index('sh')
                    self.assertEqual(native[start:start + 3], ['sh', str(tmux.START), 'codex'])
                else:
                    self.assertNotIn('sh', native)

    def test_a_codex_with_its_own_server_has_longer_to_start(self):
        # On this path launch reads time.monotonic exactly twice: the end of the wait (0 + 35 or 0 + 5), then one check (6).
        row = {'server_pid': 10, 'pid': 11}
        for kind, started in (('codex', True), ('pi', False)):
            with self.subTest(kind=kind), patch.object(tmux.secrets, 'token_hex', return_value='abc'), patch.object(tmux, 'command', side_effect=['%1', 'forge-abc\t/tmp\t10/%1/11']), patch.object(tmux, 'observe', return_value=row), patch.object(tmux, 'owned', side_effect=[False, True]), patch.object(tmux.time, 'sleep'), patch.object(tmux.time, 'monotonic', side_effect=[0, 6, 6]):
                if started:
                    self.assertEqual(tmux.launch('/tmp/s', '/tmp', kind, '', 'brief'), row)
                else:
                    with self.assertRaises(tmux.LaunchUncertain):
                        tmux.launch('/tmp/s', '/tmp', kind, '', 'brief')
```

**Verify:** `python3 multiplexers/tmux_test.py`

## Task 3

**A Codex dispatcher with its own server passes the dispatcher checks, and a refused address says why**

- **Exists because:**
  - `verify_dispatcher` (`multiplexers/tmux.py:417`) reads only an inbox address (`harness.validate`, which accepts only claude, pi and omp). `pair_proven` (`:399`) refuses every codex dispatcher. So a Codex started by the helper cannot run `launch-worker`, not even in the live pair cases of Task 10.
  - `harness.py address codex` prints a bare `address refused` (`harness.py:163-165`), which breaks "a refusal always says why".
  - A server of ours stays when its screen ends (F3), and `validate_codex_address` (`multiplexers/tmux.py:202`) still accepts it: a report would land in a thread that no pane shows.
- **Model:** sonnet
- **Files:** `multiplexers/tmux.py`, `multiplexers/tmux_test.py`, `multiplexers/harness.py`, `multiplexers/harness_test.py`
- **Interfaces taken/given:**
  - Takes `owned(…, 'codex')` from Task 2.
  - Gives `launch-worker <pane> codex <codex-address-json> …`, accepted when the pair is in `PAIRS`. The address is checked by `validate_codex_address`, and its `server_pid` must descend from the pane's process.
  - `PAIRS` does **not** change here. `test_pairs_match_gate` now also checks codex dispatchers, counting only rows whose `receiver.mode` is `own-server`, and there are none yet. So a codex dispatcher's pair stays unproved until Task 10 adds its rows to the messaging gate and its pairs to `PAIRS`.
  - `validate_codex_address` raises `tmux.CodexEnded('the Codex of this address has ended')` (a `ValueError`) when the endpoint fully matches `OWN_SERVER` and the server's parent process does not run `codex` (parent pid 1, or another program). A shared server (any other endpoint) keeps today's checks.
  - `harness.py report` to such an address prints `report refused: the Codex of this address has ended` and exits 1.
  - `harness.py address <kind>` prints `address refused: <reason>` on stderr and exits 1.
- **Steps, test first:**
  1. In `multiplexers/tmux_test.py`, class `PairTest`:
     - Replace `test_pair_proves_only_listed_pair` (line 555).
     - In `test_launch_worker_refuses_without_launch` (line 578), rename the key `'codex dispatcher'` to `'codex dispatcher with an inbox address'`. The value does not change: the inbox-shaped address fails `validate_codex_address`.
     - Add the new test below.
     - Replace `test_pairs_match_gate` (line 615).

     ```python
         def test_pair_proves_only_listed_pair(self):
             with patch.object(tmux, 'PAIRS', frozenset({('pi', 'claude'), ('pi', 'codex')})):
                 for worker, dispatcher in (('pi', 'claude'), ('pi', 'codex')):
                     self.assertEqual(self.run_main('pair', worker, dispatcher), (0, 'proven\n', ''))
                 for worker, dispatcher in (('pi', 'omp'), ('claude', 'claude'), ('claude', 'codex')):
                     self.assertEqual(self.run_main('pair', worker, dispatcher)[0], 1)

         def test_launch_worker_takes_a_codex_dispatcher_by_its_own_server(self):
             codex = {'endpoint': 'unix:///tmp/fcx.Ab12Cd/s', 'thread': '12345678-1234-1234-1234-123456789abc', 'server_pid': 13,
                      'server_started': 'then', 'socket_path': '/private/tmp/fcx.Ab12Cd/s', 'socket_dev': 1, 'socket_ino': 2}
             argv = ['launch-worker', json.dumps(self.pane), 'codex', json.dumps(codex), '/tmp/work', 'pi', 'm', 'brief']
             with patch.object(tmux, 'validate_codex_address', return_value=codex) as check:
                 result, launch, obs, own, val, child = self.run_worker(pairs=frozenset({('pi', 'codex')}), argv=argv)
             self.assertEqual(result[0], 0)
             launch.assert_called_once()
             val.assert_not_called()
             self.assertEqual(check.call_count, 2)
             self.assertEqual(own.call_args_list[0].args, (self.pane, 'codex'))
             for name, options in (('server changed', {'side_effect': ValueError('server changed')}), ('foreign server', None)):
                 with self.subTest(name), patch.object(tmux, 'validate_codex_address', **(options or {'return_value': codex})):
                     result, launch, *_ = self.run_worker(pairs=frozenset({('pi', 'codex')}), argv=argv, descends=options is not None)
                 self.assertEqual(result[0], 1)
                 launch.assert_not_called()

         def test_pairs_match_gate(self):
             gate = json.loads((Path(__file__).resolve().parents[1] / 'engine/tests/contract/messaging/gate.json').read_text())
             cases = ('done', 'failed', 'blocked', 'blocked-then-done', 'blocked-then-failed', 'busy', 'approval', 'replacement', 'lost-sender-result')

             def passed(worker, dispatcher, case):
                 # A codex dispatcher counts only with its own server (codex-start.sh); shared-server rows are older evidence.
                 return [r['outcome'] for r in gate if r['case'] == 'tmux-pair-' + case and r['result'] == 'pass'
                         and r['sender']['kind'] == worker and r['receiver']['kind'] == dispatcher
                         and (dispatcher != 'codex' or r['receiver']['mode'] == 'own-server')]

             for worker in self.kinds:
                 for dispatcher in ('claude', 'codex', 'pi', 'omp'):
                     holds = True
                     for case in cases:
                         got = passed(worker, dispatcher, case)
                         if case.startswith('blocked-then-'):
                             holds = holds and 'blocked' in got and case.removeprefix('blocked-then-') in got
                         else:
                             holds = holds and bool(got)
                     with self.subTest(worker=worker, dispatcher=dispatcher):
                         self.assertEqual((worker, dispatcher) in tmux.PAIRS, holds)
     ```

  2. In `multiplexers/harness_test.py`, class `MainTest` (`types`, `sys`, `Mock` and `patch` are already imported at the top):
     - In `test_refusals_print_the_reason`, change the expected text of `('address', 'pi')` from `'address refused\n'` to `'address refused: use the forge_return_address tool\n'`.
     - Add:

     ```python
         def test_a_codex_with_no_server_of_its_own_is_refused_with_the_reason(self):
             fake = types.SimpleNamespace(codex_address=Mock(side_effect=ValueError('explicit app-server ancestor unavailable')))
             with patch.dict(sys.modules, {'tmux': fake}):
                 self.assertEqual(self.run_main('address', 'codex'), (1, '', 'address refused: explicit app-server ancestor unavailable\n'))

         def test_a_report_to_a_codex_that_ended_says_why(self):
             class Ended(ValueError):
                 pass
             fake = types.SimpleNamespace(CodexEnded=Ended, codex_report=Mock(side_effect=Ended('the Codex of this address has ended')))
             with patch.dict(sys.modules, {'tmux': fake}):
                 self.assertEqual(self.run_main('report', '{"thread": "t"}', REPORT), (1, '', 'report refused: the Codex of this address has ended\n'))
     ```

     In `multiplexers/tmux_test.py`, class `DetectTest`, add after `test_codex_report_refuses_stale_server` (line 417):

     ```python
         def test_an_own_server_must_still_have_its_codex(self):
             identity = {'socket_path': '/private/tmp/fcx.Ab12Cd/s', 'socket_dev': 1, 'socket_ino': 2}
             thread = '12345678-1234-1234-1234-123456789abc'
             for endpoint, parent, program, expected in (
                     ('unix:///tmp/fcx.Ab12Cd/s', 11, '/opt/homebrew/bin/codex', True),
                     ('unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock', 11, 'codex', True),
                     ('unix:///tmp/fcx.Ab12Cd/s', 1, 'codex', False),
                     ('unix:///tmp/fcx.Ab12Cd/s', 11, '/bin/zsh', False),
                     ('unix:///tmp/shared/s', 1, 'codex', True)):
                 address = json.dumps({'endpoint': endpoint, 'thread': thread, 'server_pid': 12, 'server_started': 'then', **identity})
                 with self.subTest(endpoint=endpoint, parent=parent, program=program), \
                         patch.object(tmux, 'start_time', return_value='then'), patch.object(tmux, 'codex_endpoint', return_value=endpoint), \
                         patch.object(tmux, 'codex_listener', return_value=identity), \
                         patch.object(tmux, 'command', return_value=f'12 {parent}\n11 1\n'), \
                         patch.object(tmux, 'process_argv', return_value=[program, '--remote', endpoint]):
                     if expected:
                         self.assertEqual(tmux.validate_codex_address(address)['server_pid'], 12)
                     else:
                         with self.assertRaisesRegex(tmux.CodexEnded, '^the Codex of this address has ended$'):
                             tmux.validate_codex_address(address)
     ```

  3. In `multiplexers/tmux.py`, replace `pair_proven` (line 399):

     ```python
     def pair_proven(worker, dispatcher):
         return dispatcher in ('claude', 'codex', 'pi', 'omp') and worker in ('claude', 'codex', 'pi', 'omp') and (worker, dispatcher) in PAIRS
     ```

     Replace `verify_dispatcher` (line 417):

     ```python
     def verify_dispatcher(pane, kind, address):
         if observe(pane['socket'], pane['pane_id']) != pane or not owned(pane, kind):
             raise ValueError('ownership unavailable')
         if kind == 'codex':  # a Codex dispatcher's address is its own app-server, a child of its pane's process
             pid = validate_codex_address(address)['server_pid']
         else:
             row = harness.validate(address)
             if row['kind'] != kind:
                 raise ValueError('return address unavailable')
             pid = row['pid']
         if not descends(pid, pane['pid']):
             raise ValueError('return address unavailable')
     ```

     After `class CodexAddressRefused` (line 159), add:

     ```python
     class CodexEnded(ValueError):
         pass
     ```

     In `validate_codex_address`, keep every check, and put these lines just before its `return row`:

     ```python
         if OWN_SERVER.fullmatch(endpoint):
             # A server of its own stays, with parent pid 1, when its Codex screen ends and the pane's shell stays (seen live
             # 2026-12-21). A message there would land in a thread that no pane shows.
             parents = {}
             for line in command('ps', '-A', '-o', 'pid=,ppid=').splitlines():
                 child, parent = map(int, line.split())
                 parents[child] = parent
             screen = parents.get(pid, 1)
             if screen <= 1 or os.path.basename((process_argv(screen) or [''])[0]) != 'codex':
                 raise CodexEnded('the Codex of this address has ended')
     ```

     Change the comment above `PAIRS` (line 389) to: `# (worker, dispatcher) pairs with a full pass in engine/tests/contract/messaging/gate.json (a codex dispatcher's rows must have receiver mode own-server). Cut test: without this gate a dispatcher makes a checkout for a worker that cannot report back.`
  4. In `multiplexers/harness.py` `report`, replace the codex branch (lines 125-129, from `from tmux import codex_report` to `raise ReportUncertain from None`) with:

     ```python
             from tmux import CodexEnded, codex_report
             try:
                 return codex_report(address, message)
             except CodexEnded as error:  # a fixed reason, never the session's data
                 raise ReportRefused(str(error)) from None
             except subprocess.SubprocessError:  # the queue command may have sent it before it failed or timed out
                 raise ReportUncertain from None
     ```

     In `main`, replace the last handler (lines 163-165):

     ```python
         except Exception as error:
             if kind == 'address' and isinstance(error, ValueError) and error.args:
                 print(f'address refused: {error}', file=sys.stderr)  # a fixed reason, never the session's data
                 return 1
             print(f'{kind if kind in ("address", "validate") else "report"} refused', file=sys.stderr)
             return 1
     ```

  5. Run the Verify command. Commit as "A Codex dispatcher with its own server passes launch-worker's checks; a refused address names why". Then write the deviation line.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 4

**hooks/track.sh walks through the Codex's own server and reports its address**

- **Exists because:** under a server of its own, a Codex hook's parent is `codex app-server`, not a shell. The reporter walk in `hooks/track.sh` (lines 25-31) stops there, `foreground_reporter` (lines 32-42) fails, and herdr, the Herdr app and Orca drop every event of a Codex that Home or a multiplexer file started through the helper (probe Q2). This would last until the engine plan merges.
- **Model:** sonnet
- **Files:** `hooks/track.sh`, `hooks/track.test.sh`
- **Interfaces taken/given:**
  - Takes nothing from Tasks 1-3: the test feeds a `ps` table.
  - A Codex event whose hook runs under exactly one such server carries `"codex": {"socket": <listen path>, "pid": <server pid>, "started": <its ps lstart text>}`.
  - The hop is walked once, only when the server's parent runs `codex` and is neither a server nor the file helper. The screen's line is matched from its start only, because its first prompt follows `--` on the same line.
  - `muster hook` ignores a payload key it does not know: `track.hooked` (`engine/muster/track.py:1022`) reads only the keys it names (`payload.get("inbox")`, `"outbox"`, `"pid"`, … at lines 1034-1073) and never iterates the payload. So this lands before the engine plan, whose Task 4 adds the `track.py` side that saves the key.
  - Pattern: how `inbox` and `outbox` travel (`hooks/track.sh:130-136` → `muster hook`).
- **Steps, test first:**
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
  3. Run the Verify command. All of these steps were run together in a scratch copy of the hooks (2026-12-21): the test passes, and with the engine plan's `case "$upline" in *" app-server "*` line instead it fails with "a prompt with app-server in it". Commit as "The Codex hook walks through its own app-server and reports its address". Then write the deviation line.

**Verify:** `bash hooks/track.test.sh`

## Task 5

**Home's Start work opens a Codex through the start helper, with its task as the start argument**

- **Exists because:** `home/herdr-app.js:62 open` passes Codex's argv as it is and its task with `--task`. hc then types that task into the agent after start (`hc --skill`: "a send to a booting agent can be dropped"). The Codex also has no server, so Home's Send cannot reach it without typing.
- **Model:** haiku
- **Files:** `home/herdr-app.js`, `home/herdr-app.test.js`, `home/AGENTS.md`
- **Interfaces taken/given:**
  - Takes `multiplexers/codex-start.sh` (Task 1).
  - `open({ folder, argv, task })`: when the base name of `argv[0]` is `codex`, it sends `--argv ["sh","<repo>/multiplexers/codex-start.sh",...argv,"--",task]` and no `--task`. `"--"` and the task are added only when `task` is a non-empty string (F2: a prompt that starts with `-` needs the `--`). Any other argv keeps today's call.
  - `argv` keeps `--no-daemon` (Home's `kinds()` gives it); the helper drops it for the screen (F1).
  - `kinds()`, `launchArgv`, `withModel` and `home/fake.js` do not change. The fake world records `openAgent` before `open`, so `home/start.test.js:116`, `home/model.test.js` and `home/contract.test.js:71` stay as they are.
- **Steps, test first:**
  1. In `home/herdr-app.test.js`, add `import { existsSync } from "node:fs";` after the `node:assert/strict` import. Add this test after `test("open", …)` (line 90):

     ```js
     test("open starts a Codex with its own app-server and its task as the start argument, with nothing typed", async () => {
       const codex = ["codex", "--no-daemon", "--dangerously-bypass-approvals-and-sandbox"];
       for (const [task, tail] of [["- fix the login", ["--", "- fix the login"]], ["", []]]) {
         const f = fx(base());
         await herdrApp(f.exec).open({ folder: "/w", argv: codex, task });
         const call = f.calls.at(-1);
         assert.ok(!call.includes("--task"));
         const argv = JSON.parse(call[call.indexOf("--argv") + 1]);
         assert.equal(argv[0], "sh");
         assert.ok(argv[1].endsWith("/multiplexers/codex-start.sh") && existsSync(argv[1]), argv[1]);
         assert.deepEqual(argv.slice(2), [...codex, ...tail]);
         assert.deepEqual(call.slice(-2), ["--focus", "false"]);
       }
     });
     ```

  2. In `home/herdr-app.js`, add `import { fileURLToPath } from "node:url";` as the first line after the comment on line 1. After the `KEYS` line, add:

     ```js
     const START = fileURLToPath(new URL("../multiplexers/codex-start.sh", import.meta.url)); // a Codex with an app-server of its own
     ```

     In `open`, replace the `tail` line (line 66):

     ```js
           // A Codex starts with its own app-server (codex-start.sh), and its task is its start argument after "--": nothing
           // is typed to it, and a task that starts with "-" is not read as an option.
           const codex = argv[0]?.split("/").pop() === "codex";
           const first = typeof task === "string" && task !== "" ? ["--", task] : [];
           const tail = codex
             ? ["--argv", JSON.stringify(["sh", START, ...argv, ...first]), "--focus", "false"]
             : ["--argv", JSON.stringify(argv), "--task", task, "--focus", "false"];
     ```

  3. In `home/AGENTS.md`, after the sentence that ends "`relay.js` is the relay's, and the server loads both and lists the agents of both.", add: "A Codex opens through `multiplexers/codex-start.sh` (its own Codex app-server, so Send reaches it with no typed input), and its task is its last argument, after `--`, not `--task` (`open` in `herdr-app.js`)."
  4. Run `node --test home/*.test.js`. Commit as "Home opens a Codex with its own app-server". Then write the deviation line.

**Verify:** `node --test home/herdr-app.test.js`

## Task 6

**The Herdr app file: Codex starts through the helper, gives a return address with no typed report, and its Track walk passes its own server**

- **Exists because:**
  - `multiplexers/herdr-app.md` starts Codex with no server (lines 23, 25, 27, 62).
  - Its Codex-dispatcher report is a typed `hc send` (lines 35-44).
  - Its Track walk `forge_track_owner` (lines 69-78) stops at the app-server, which is not a shell. A tool of a Codex with its own server (the helper's, or the engine's after the engine plan) could then never set `forge.track` (probe Q2).
- **Model:** sonnet
- **Files:** `multiplexers/herdr-app.md`, `hooks/multiplexers.test.sh`
- **Interfaces taken/given:**
  - Takes the helper (Task 1) and `harness.py address codex` with its reason (Task 3).
  - Gives the documented argv `["sh","<plugin>/multiplexers/codex-start.sh","codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox",…,"--","<first prompt>"]`. `--no-daemon` stays in it; the helper drops it (F1). The first prompt always follows `"--"` (F2).
  - The Track walk accepts exactly one app-server hop whose command is `<any path>codex app-server [-c pairs] --listen unix://<our socket>`, with either shape of our socket. The test in step 1 was run against this function on this Mac (2026-12-21), and it fails when either shape or the `-c` pairs are taken out of the pattern.
  - The literal `["codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox"]` must stay in the file: `home/contract.test.js:66,69` reads it from `engine/tests/contract/agents.json`.
  - The phrases "codex line maps the build-model answer" and "`<kind>-models:` line, as the skill says" must stay (`home/contract.test.js:254`).
- **Steps, test first:**
  1. In `hooks/multiplexers.test.sh`, add these lines before line 84 (`PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/tmux_test.py`), at column 0 (the `TABLE` lines too), and run it: it fails.

     ```bash
     # A Codex that forge starts runs codex-start.sh, and a codex dispatcher's report is never typed.
     for f in herdr-app; do
       for needle in 'multiplexers/codex-start.sh' 'harness.py address codex'; do
         grep -qF -- "$needle" multiplexers/$f.md || fail "multiplexers/$f.md: missing $needle"
       done
     done
     ! grep -n 'hc send <dispatcher-terminal>' multiplexers/herdr-app.md || fail "multiplexers/herdr-app.md: a typed report is back"
     # A tool of a Codex with its own app-server (codex-start.sh, or the engine) runs under that server: Track's owner walk passes exactly that hop.
     (
       eval "$(sed -n '/^forge_track_owner() {$/,/^}$/p' multiplexers/herdr-app.md)"
       ps() { local pid; for pid; do :; done; case "$*" in
         *args=*) awk -v p="$pid" '$1 == p { $1 = $2 = $3 = ""; sub(/^ +/, ""); print }' <<<"$TABLE" ;;
         *) awk -v p="$pid" '$1 == p { print $2, $3 }' <<<"$TABLE" ;; esac; }
       for server in 'codex app-server --listen unix:///tmp/fcx.Ab12Cd/s' \
           'codex app-server -c a b="c d" --listen unix:///tmp/fcx.Ab12Cd/s' \
           'codex app-server --listen unix:///tmp/muster-501-ab12cd34/codex-0123456789abcdef.sock'; do
         TABLE="300 200 bash bash
     200 100 /opt/homebrew/bin/codex $server
     100 1 /opt/homebrew/bin/codex codex --remote unix:///tmp/fcx.Ab12Cd/s"
         forge_track_owner 300 100 || fail "herdr-app.md Track: a tool under the Codex's own app-server is refused ($server)"
       done
       server='codex app-server --listen unix:///tmp/fcx.Ab12Cd/s'
       for other in 'codex app-server --listen unix:///tmp/shared/s' 'codex app-server --listen unix:///tmp/fcx.Ab12Cd/s --x' \
           'codex app-server --listen unix:///tmp/muster-501-ab12cd34/codex-0123.sock'; do
         TABLE="300 200 bash bash
     200 100 /opt/homebrew/bin/codex $other
     100 1 /opt/homebrew/bin/codex codex"
         ! forge_track_owner 300 100 || fail "herdr-app.md Track: another app-server is accepted ($other)"
       done
       TABLE="300 200 bash bash
     200 150 /opt/homebrew/bin/codex $server
     150 100 /opt/homebrew/bin/codex $server
     100 1 /opt/homebrew/bin/codex codex"
       ! forge_track_owner 300 100 || fail "herdr-app.md Track: two app-server hops are accepted"
       TABLE="300 100 zsh zsh
     100 1 /opt/homebrew/bin/claude claude"
       forge_track_owner 300 100 || fail "herdr-app.md Track: a plain shell hop is refused"
     )
     ```

  2. In `multiplexers/herdr-app.md` `### Agent`, line 23: replace the text of the **codex** item with:

     > **codex** → `["codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox"]` with `"sh","<plugin>/multiplexers/codex-start.sh"` put in front of it, and `"--"` and the first prompt as its last two elements. The start helper gives Codex an app-server of its own, a child of the Codex in its terminal, so forge, Home and a worker's report reach it with nothing typed. The helper removes `--no-daemon` (Codex refuses it with `--remote`), and hc's rule still holds: the Codex's commands run under its own app-server, inside the hc terminal's process tree. The bypass turns off Codex's own sandbox, which blocks `gh` and commits in a worktree. Codex gets `"-m","<build model>"` after `--dangerously-bypass-approvals-and-sandbox` when the codex line maps the build-model answer, else it takes its model from its own config.

     Keep every other kind's text as it is.
  3. Line 25: after the `herdr-app do space.new …` sentence, add:

     > For codex, run the same command without `--task`: its argv already ends with `"--","Read .forge-brief.md in this folder, delete it, then follow it."`, the first prompt, which Codex takes as its start argument. Nothing is typed to it.

  4. Line 27 (From /forge:start): replace the **codex** item with:

     > **codex** → no `--task`: `ARGV=$(jq -cn --arg s "<plugin>/multiplexers/codex-start.sh" --arg t "$TASK" '["sh",$s,"codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox","--",$t]')`, then `herdr-app do space.new --folder "$P" --argv "$ARGV"`. That is Codex's own sandbox off, as the Start work button gives it, and the task as its start argument.

  5. `## Return address` (lines 31-44): keep the claude, pi or omp paragraph (line 33). Replace lines 35-44 (the "codex dispatcher only" block and its `hc send` lines) with:

     > **When you (the dispatcher) are codex:** run `python3 <plugin>/multiplexers/harness.py address codex` in your shell tool, and put the JSON it prints in the brief as the return address. The child reports with the same `harness.py report` command and the same rules as above. The report reaches you through your own app-server (`codex queue`), with nothing typed. This works only for a Codex that the start helper started (`<plugin>/multiplexers/codex-start.sh`, as **Agent** starts every Codex). When the command exits 1, it prints `address refused: <reason>`. The usual cause is a Codex that neither the start helper nor the engine started, with no app-server of its own, or a Codex whose screen has ended. Then do not dispatch: work in this session, and tell the human the reason and that a Codex started with the helper can dispatch.
     >
     > Same rules for every dispatcher: the report is sent once, last; you never `hc wait` on the child or `hc read` its screen.

  6. `## Reviewers`, line 62: change the codex `<agent>` from `codex --no-daemon --dangerously-bypass-approvals-and-sandbox` to `sh <plugin>/multiplexers/codex-start.sh codex --no-daemon --dangerously-bypass-approvals-and-sandbox`, then `-m <sonnet's model>` when the codex line maps `sonnet`, then `--` last, so the reviewer's prompt follows it.
  7. `## Track`: replace the function (lines 69-78) with:

     ```bash
     forge_track_owner() {
       local current="$1" foreground="$2" parent command server=0
       for depth in 1 2 3 4 5; do
         [ "$current" = "$foreground" ] && return 0
         read -r parent command <<<"$(ps -o ppid= -o comm= -p "$current")"
         case "${command##*/}" in
           sh|bash|zsh|dash|fish) current="$parent" ;;
           codex)  # a Codex that codex-start.sh or the engine started runs its tools under its own app-server: pass that one hop
             [ "$server" = 0 ] && ps -ww -o args= -p "$current" | grep -Eqx '([^ ]*/)?codex app-server (-c .* )?--listen unix:///tmp/(fcx\.[A-Za-z0-9]+/s|muster-[0-9]+-[0-9a-f]{8}/codex-[0-9a-f]{16}\.sock)' || return 1
             server=1 current="$parent" ;;
           *) return 1 ;;
         esac
         [ -n "$current" ] && [ "$current" -gt 1 ] || return 1
       done
       [ "$current" = "$foreground" ]
     }
     ```

  8. Check each changed command against `herdr-app commands` and `hc --help` (`AGENTS.md`: verify any `hc`/`herdr-app` flag before changing a file under `multiplexers/`). Run the Verify command and `node --test home/contract.test.js`. Commit as "The Herdr app starts Codex with its own server; a Codex dispatcher's report is not typed". Then write the deviation line.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 7

**herdr and Orca files: Codex starts through the helper, and a Codex dispatcher gets its report with no typed input**

- **Exists because:**
  - `herdr agent start --kind codex` runs Codex's canonical executable (`herdr agent start --help`), and `orca agent launch` takes no argv (`orca agent launch --help`). So on both, a Codex that forge starts has no server today.
  - Their Codex-dispatcher reports are typed (`herdr agent prompt`, `multiplexers/herdr.md:33-41`) or typed as a notice (`orca orchestration send`, `multiplexers/orca.md:41-50`).
- **Model:** sonnet
- **Files:** `multiplexers/herdr.md`, `multiplexers/orca.md`, `hooks/multiplexers.test.sh`, `home/contract.test.js`
- **Interfaces taken/given:**
  - Takes the helper (Task 1) and `harness.py address codex` (Task 3).
  - Gives a Codex start that is one start line typed into the new pane's own shell: `herdr pane run` on herdr, and Orca's `terminal create --command`. That is the pane's start command, which the design keeps ("What stays in the pane: starting the agent program"). No prompt is typed after it.
  - herdr keeps the phrases that `home/contract.test.js:254` reads: "pi line maps the build-model answer", "codex line maps the build-model answer", and "`<kind>-models:` line, as the skill says".
- **Steps, test first:**
  1. In `hooks/multiplexers.test.sh`:
     - Change the Task 6 loop `for f in herdr-app; do` to `for f in herdr-app herdr orca; do`.
     - Add `! grep -nE 'herdr agent prompt <dispatcher-pane-id>|orca orchestration send' multiplexers/herdr.md multiplexers/orca.md || fail "a typed Codex-dispatcher report is back"`.
     - Change line 73's needle to `'add `--model <resolved-model>` for claude, pi or omp'`, with the message "multiplexers/orca.md: resolved model must apply to claude, pi and omp".
     - Add `grep -qF -- 'codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox' <<<"$orca_agent" || fail "multiplexers/orca.md: Codex must start with its own server"`.

     In `home/contract.test.js`, replace line 70 with:

     ```js
       assert.ok(adapter("herdr").includes('codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox'), "herdr: Codex starts with its own server and its sandbox off");
     ```

     Run both tests: they fail.
  2. `multiplexers/herdr.md` `### Agent`, line 23 (From /forge:plan): keep the claude, pi and omp tails. Replace the **codex** item with:

     > **codex** → not `herdr agent start`, which runs Codex with no server of its own. Once the pane is back at a shell, write the brief to `<checkout>/.forge-brief.md`, then run `herdr pane run <pane-id> 'sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "Read .forge-brief.md in this folder, delete it, then follow it."'`. When the codex line maps the build-model answer, add `-m <build model>` after the bypass flag, before `--`. That is Codex's own sandbox off, as in the desktop app, and an app-server of its own. The first prompt is its start argument: send no `herdr agent prompt` to it.

     Make the closing "Then `herdr agent prompt <pane-id> "<brief>"`" apply to the other kinds only.
  3. Line 25 (From /forge:start): replace the codex part with:

     > codex: write the `<start>` line to `$P/.forge-start.txt` with your file tool, then `herdr pane run <pane-id> 'sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "$(cat .forge-start.txt)"'`. Once `herdr agent get <pane-id>` names `codex`, remove `$P/.forge-start.txt`. Send no `herdr agent prompt` to it.

  4. herdr `## Return address`: keep line 31. Replace lines 33-41 with the same **When you (the dispatcher) are codex:** paragraph that Task 6 wrote for the Herdr app, with no `hc` sentence.
  5. herdr `## Reviewers`, line 65: change the codex `<agent>` to `sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox`, then `-m <sonnet's model>` when mapped, then `--` last, so the reviewer's prompt follows it.
  6. `multiplexers/orca.md`, line 3: change "Orca starts the agent itself: this file passes a kind and holds no command line for any agent." to "Orca starts claude, pi and omp itself: this file passes their kind. A Codex starts with forge's start helper (**Agent**), because Orca's own launch gives it no app-server of its own."
  7. orca `### Agent`, lines 27-35: make the `orca agent launch` block for "claude, pi or omp". The first paragraph keeps each kind in backticks, `codex` too (`hooks/multiplexers.test.sh:70-72` greps each of the four in this section), and says that a `codex` start is the one below. In line 31 write "add `--model <resolved-model>` for claude, pi or omp". Then add:

     > **codex:** write the brief to `<checkout>/.forge-brief.md`, then:
     >
     >     orca terminal create --worktree "path:<checkout>" --command 'sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "Read .forge-brief.md in this folder, delete it, then follow it."' --json
     >
     > With a resolved model, add `-m <resolved-model>` after the bypass flag, before `--`; with none, Codex uses its own default. The child's handle is `.result.terminal.handle`. Orca types this one start line into the new terminal's shell: Orca has no start by argument list, and nothing else is typed. The bypass turns off Codex's own sandbox, as in the other multiplexers; Orca's setting for new agents does not apply to this start. If the command fails, do not run it again: tell the human what Orca said.

     For "From /forge:start", add for codex: write the start line to `<checkout>/.forge-start.txt`, and use `"$(cat .forge-start.txt)"` in place of the quoted prompt, after the same `--`. Once `orca terminal read --terminal <handle> --screen --json` shows the Codex screen, remove `<checkout>/.forge-start.txt`.
  8. orca `## Return address`: keep line 39. Replace lines 41-50 with the same **When you (the dispatcher) are codex:** paragraph.
  9. Check every changed `herdr` and `orca` command against its `--help` (the facts above). Run the Verify command and `node --test home/contract.test.js`. Commit as "herdr and Orca start Codex with its own server; no typed Codex report". Then write the deviation line.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 8

**tmux file and AGENTS.md: a forge-started Codex dispatcher uses ordinary detection and launch-worker**

- **Exists because:** after Tasks 2 and 3, `multiplexers/tmux.md` still says a Codex dispatcher has only the selected shared-server path (lines 7, 11, 27, 33, 49). An agent would then refuse a dispatch that now works, or use the wrong report command. `AGENTS.md:39` names no start helper.
- **Model:** sonnet
- **Files:** `multiplexers/tmux.md`, `AGENTS.md`, `hooks/multiplexers.test.sh`
- **Interfaces taken/given:**
  - Takes `owned`, `launch`, `verify_dispatcher`, `pair_proven` (Tasks 2-3) and `harness.py address codex`.
  - Gives the documented launch-worker path for a codex dispatcher. It works only when `tmux.py pair <worker> codex` passes, and no pair passes until Task 10 adds the gate rows and the pairs. Until then a codex dispatcher uses the selected shared server, which stays as it is, or works in this session.
- **Steps, test first:**
  1. In `hooks/multiplexers.test.sh`, line 76, add `'codex-start.sh'` and `'harness.py address codex'` to the tmux needle list. Run it: it fails.
  2. In `multiplexers/tmux.md`:
     - Line 11: after its first sentence, add: "A codex dispatcher that forge started (with `multiplexers/codex-start.sh`, so its app-server is its own child) uses the same ordinary detection. As the PID it passes any process of its own tool's process chain, such as `$$` of the shell its shell tool runs: `detect` and `owned` walk up from that PID through its app-server to the Codex screen, the pane's process. It gets its return address with `python3 <plugin>/multiplexers/harness.py address codex` (exit 1 prints `address refused: <reason>`: work in this session and tell the human the reason)."
     - Line 17: change "For a claude, pi or omp dispatcher" to "For a claude, codex, pi or omp dispatcher found by ordinary detection". Add: "A codex dispatcher whose pair is unproved may still use the selected shared server below, when the human selects one."
     - Line 27: change "For a claude, pi or omp dispatcher" to "For a claude, codex, pi or omp dispatcher". Change "A Codex worker started this way runs with its own embedded server" to "A Codex worker started this way runs with an app-server of its own that `multiplexers/codex-start.sh` starts in its pane (the start waits up to 35 s)". After the PAIRS sentence, add: "A codex dispatcher's pairs are enabled only when the messaging gate holds passing rows of receiver mode `own-server` for all nine cases."
     - Line 33: change "For a claude, pi or omp dispatcher" to "For a claude, codex, pi or omp dispatcher started by launch-worker".
     - Line 49: change "For a worker of a claude, pi or omp dispatcher" to "For a worker of a claude, codex, pi or omp dispatcher started by launch-worker". Change "a Codex dispatcher only" to "a Codex dispatcher in the selected shared-server mode only".
  3. In `AGENTS.md`, add a new last bullet after line 39:

     > - A Codex that the forge side starts (Home's Start work, the multiplexer files, `tmux.py launch`) runs through `multiplexers/codex-start.sh`. It starts `codex app-server [the -c pairs of its arguments] --listen unix:///tmp/fcx.<random>/s` and then `exec codex --remote <that socket> <the given arguments>`, without `--no-daemon` before `--` (Codex refuses it with `--remote`); a first prompt always follows `--`. So the server is the Codex's own child in its foreground group, and a sender reaches it with no typed input (`harness.py address codex`, `harness.py report`). A server of its own has one of two socket shapes: `/tmp/fcx.<random>/s` from the start helper, and `/tmp/muster-<uid>-<8 hex>/codex-<16 hex>.sock` from the engine (`relay.sockets()`). The one-pane checks accept exactly that one server (`owned` and `OWN_SERVER` in `multiplexers/tmux.py`; the Track walk in `multiplexers/herdr-app.md`), and nothing else. The hook of such a Codex (`hooks/track.sh`) passes exactly one such server hop and reports its address as `codex` (`socket`, `pid`, `started`). When the screen ends and the pane's shell stays, the server stays with parent pid 1: a sender refuses it ("the Codex of this address has ended"), and the next start of the helper ends every such server on an fcx socket and removes its folder. A Codex not started by forge's start helper or the engine has no address of this kind, and a refusal says why. Test: `bash multiplexers/codex-start.test.sh`, `bash hooks/track.test.sh`.

  4. Run the Verify command and `bash hooks/glossary.test.sh AGENTS.md`. Commit as "tmux and AGENTS.md: a forge-started Codex dispatcher". Then write the deviation line.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 9

**The pair runner starts a Codex dispatcher the way forge does: its own server, ordinary detection, launch-worker**

- **Exists because:** `multiplexers/pairs_live.py` starts a Codex dispatcher on a separate shared server and launches with `launch-selected` (lines 270-283, 555-574, 598-602). Its rows prove the shared-server mode, not a Codex that forge starts. Task 3's gate counts only `own-server` rows.
- **Model:** sonnet
- **Files:** `multiplexers/pairs_live.py`
- **Interfaces taken/given:**
  - Takes the helper, `owned`, `launch-worker` for a codex dispatcher, and `harness.py address|report` (Tasks 1-3).
  - Gives rows whose `receiver.mode` is `own-server` for a codex dispatcher. A `replacement` case now expects a stale refusal for every dispatcher: the replaced Codex's server died with it (the pane was killed while the screen ran, F3).
  - The codex dispatcher keeps its `-c projects=…` trust pair on the screen's argv, and the helper copies it to its server (Task 1). This answers the reviewers' trust finding: trust given only to the screen would not reach the server. Task 10's first pair case shows whether a trust dialog opens anyway.
  - `agent_argv` already ends with `'--', PROMPT`, so the first prompt follows `--` (F2); nothing changes there.
- **Steps, test first:**
  1. Change `self_test` (lines 820-923) first, and run `python3 multiplexers/pairs_live.py --self-test`: it fails.
     - Line 842: `stale = case == 'replacement'`.
     - Replace lines 904-906 with:

       ```python
           for dispatcher in KINDS:
               assert launch_args('pi', dispatcher, 'T', 'A', '/c', 'm', 'b') == ['launch-worker', 'T', dispatcher, 'A', '/c', 'pi', 'm', 'b']
           assert row('done', 'pi', 'codex', ran, 'fxabcd', 'done', 'pass', 'observed', [])['receiver']['mode'] == 'own-server'
           assert agent_argv('codex', '/d', 'm', 'done', '/f', 'T')[:3] == ['sh', str(HERE / 'codex-start.sh'), 'codex']
       ```

     - Line 907: `plain = shlex.split(report_command('{"a": 1}', line, 'done', '/go'))`.
     - Line 909: `assert shlex.split(report_command('A', line, 'done', '/go'))[2] == 'report'`.
     - Line 910: `report_command('{"a": 1}', line, 'lost-sender-result', '/go')`.
     - Line 912: `report_command('A', line, 'busy', '/go')`.
  2. `row` (line 86):
     - `stale = case == 'replacement'`.
     - `mode = 'own-server' if dispatcher == 'codex' else 'interactive'`.

     `pass_events` (line 103): `if case == 'replacement':`.
  3. Replace `launch_args` and `report_command` (lines 270-283):

     ```python
     def launch_args(worker, dispatcher, target, address, checkout, model, brief):
         return ['launch-worker', target, dispatcher, address, checkout, worker, model, brief]


     def report_command(address, line, case, go):
         command = f'python3 {shlex.join([str(HERE / "harness.py"), "report"])} {shlex.quote(address)} "{line}"'
         if case == 'lost-sender-result':
             command = 'sh -c ' + shlex.quote(f'{command} >/dev/null 2>&1; exit 17')
         if case in HELD:
             command = f'until [ -e {shlex.quote(go)} ]; do sleep 1; done; {command}'
         return command
     ```

  4. `agent_argv` (line 290): add a last parameter `trust=''`. Replace the codex branch (lines 297-299) with:

     ```python
         elif kind == 'codex':
             # Its own server, as forge starts a Codex (codex-start.sh); trust for this fixture's folders, in this process only.
             args = ['sh', str(HERE / 'codex-start.sh'), 'codex', '-c', f'projects={{{trust}}}', '--cd', folder]
             args += ['-a', 'on-request', '-s', 'danger-full-access'] if asks else ['--dangerously-bypass-approvals-and-sandbox']
     ```

  5. `Case.agent` (line 546): before the `args =` line, compute `trust = ', '.join(f'{json.dumps(str(self.fx.folders / name))}={{trust_level="trusted"}}' for name in ('d', 'p', 'w1', 'w2'))`, and pass `trust` as the last argument of `agent_argv`.
  6. `Case.start` (lines 555-580): delete the server pane block (lines 556-562). After `shell = …`:
     - If the dispatcher is codex, ask `f'{shell}python3 {HERE}/harness.py address codex'` with the same key set and the same thread check as today. Otherwise keep the tool branch as it is.
     - Then, for every kind: `pid = self.fx.tmux('display-message', '-p', '-t', self.d.pane, '#{pane_pid}')` and `self.target = self.helper('detect', self.dispatcher, pid)`.
  7. `Case.launch` (lines 590-614): call `report_command(self.address, line, self.case, self.go)`. Delete the `if self.dispatcher == 'codex':` branch (lines 598-602), so every dispatcher runs the in-process `tmux.main()` with `tmux.PAIRS` set to the one pair. `Case.run`, line 663: `if self.case == 'replacement':`.
  8. `Fixture` (lines 323-433):
     - In `__init__`, add `self.servers = set()  # the codex-start.sh folders of this fixture's agents`.
     - In `note()`, after the `pids` line, add:

       ```python
               listed = subprocess.run(['ps', '-ww', '-o', 'args=', '-p', pids], capture_output=True, text=True, timeout=30).stdout
               self.servers |= set(re.findall(r'--listen unix://(/tmp/fcx\.[A-Za-z0-9]+)/s', listed))
       ```

     - Add `import stat` to the imports (after `import signal`).
     - In `cleanup()`, delete the `listener` line (410) and its use (lines 428-429). Inside `if not left:` (every process this fixture started is gone), add:

       ```python
                   daemon = os.path.realpath(f'/tmp/codex-daemon-{os.getuid()}')
                   for folder in self.servers:  # the link codex-start.sh asked for, and the socket file Codex binds behind it
                       real = os.path.realpath(f'{folder}/s')
                       # Only a real socket in Codex's own folder, outside the fcx folder, and only now that this fixture's
                       # processes (its servers too) are gone. A server ended by TERM or HUP has removed both itself.
                       with contextlib.suppress(OSError):
                           if (os.path.dirname(real) == daemon and not real.startswith(os.path.realpath(folder) + '/')
                                   and stat.S_ISSOCK(os.stat(real).st_mode)):
                               os.unlink(real)
                       shutil.rmtree(folder, ignore_errors=True)
       ```

     - Add `*self.servers` to `gone`.
  9. Update the docstring's first line to say a Codex dispatcher starts with its own server (codex-start.sh). Run the Verify command and `python3 -m py_compile multiplexers/pairs_live.py`. Commit as "The pair runner starts a Codex dispatcher with its own server". Then write the deviation line.

**Verify:** `python3 multiplexers/pairs_live.py --self-test`

## Task 10

**Live proof on each multiplexer, the pair cases, the messaging gate and the records**

- **Exists because:** a start by forge of server plus screen, plugin hooks under the helper's server, herdr's, hc's and Orca's view of a Codex started by `sh`, and the end of a left-over server are not shown on this machine. Without a live run, the multiplexer files could tell every agent to start Codex in a way that never reports. Without the gate rows, `PAIRS` keeps every codex dispatcher off `launch-worker`.
- **Model:** sonnet
- **Files:**
  - `engine/tests/contract/messaging/gate.json` (the new pair rows)
  - `engine/tests/contract/messaging/README.md` (one paragraph)
  - `engine/tests/test_messaging_gate.py`
  - `multiplexers/tmux.py` (`PAIRS` only)
  - `docs/learnings.md`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (Deviations lines), and the pull request body
- **Interfaces taken/given:** takes Tasks 1-9. Gives gate rows of receiver mode `own-server`, each fully passing `(worker, 'codex')` pair in `PAIRS`, and the live record.
- **Names for every live step:**
  - `S=$(mktemp -d /tmp/fx3b.XXXXXX) && chmod 700 "$S"`. Write `$S` out literally wherever `<S>` stands below.
  - `<random>` = `$(printf %s "$S" | shasum | cut -c1-6)`: 6 lowercase hex from the folder name.
  - `<worktree>` = `git rev-parse --show-toplevel` in this checkout.
  - `<model>` = the `sonnet=<model>` entry of the `codex-models:` line that `bash hooks/dev-loop.sh` prints (learning tmux-pair-reruns). When there is none, pass no `-m` and no `--dispatcher-model`.
- **Rules for every live step:**
  - Use only `$S` and the names above. At the end remove `$S`; then `pgrep -f fx3b` must show nothing of ours.
  - The live run uses the person's real Codex home (`~/.codex`). The record lists what it left there (the threads of these sessions, by count); nothing there is removed or changed by hand.
  - Never print an environment value. Compare environments by key names only.
  - Agents run only the commands they are given.
  - Never answer a Codex dialog except to decline it (Esc). If "Hooks need review" or a trust dialog opens, decline it, record which step it stopped, stop that case, and ask the human to trust their own hooks or folder in their own Codex before a rerun. The first pair case (step 1) shows whether the `-c projects=…` pair on the screen, which the helper copies to its server, keeps the trust dialog away.
  - Each case gets at most two attempts.
  - On any ownership failure, print the whole process tree (learning tmux-codex-role).
  - No quoting of JSON inside a command line. An agent's first prompt is written with the file tool to `$S/<x>.prompt`, and the launching shell passes it as `"$(cat <S>/<x>.prompt)"` after `--`. The dispatcher's address JSON goes to `$S/address.json` (copied from its screen with the file tool). The worker's prompt asks for exactly one command: `python3 <worktree>/multiplexers/harness.py report "$(cat <S>/address.json)" '<slug>: done — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none'`, with `<S>` and `<worktree>` written out.
  - Each agent starts from a script file `$S/<x>.sh`, run as `sh <S>/<x>.sh`. `PATH` for the stand-ins is set inside it, never in a pane's environment (F5):

    ```sh
    export PATH="<S>/bin:$PATH"
    unset MUSTER_PANE
    cd "<S>/<x>"
    exec sh "<worktree>/multiplexers/codex-start.sh" codex <flags> -- "$(cat "<S>/<x>.prompt")"
    ```

    `<flags>` is `--no-daemon --dangerously-bypass-approvals-and-sandbox` (plus `-m <model>` for the dispatcher), as Home starts it.
- **Stand-ins for the hooks check:**
  - `$S/bin/jq` appends a line `ARGS <its arguments>` and then its stdin to `$S/jq.log`, and runs the real `jq` (`command -v jq` before `PATH` changes) with the same arguments and stdin.
  - `$S/bin/muster` appends its arguments to `$S/muster.log` and exits 1. So the hook never reaches the person's muster data.
  - The plugin hooks are the installed forge plugin's `hooks/track.sh`, which follows `production`.
  - Passes when `jq.log` holds a payload with `"hook_event_name":"UserPromptSubmit"` and one with `"Stop"` for the agent's thread: plugin hooks run under the helper's server.
  - The `codex` key: when the installed plugin already holds Task 4's hook, `jq.log` must also hold, for each of those events, an `ARGS` line with `.codex = {socket: $s, pid: $p, started: $t}` and `--arg s` followed by that agent's socket path. Otherwise record "codex key: not shown live (the installed plugin is production's)"; Task 4's test is then its only proof.
- **Steps:**
  1. **tmux pairs.** For each worker kind `claude codex pi omp` and each case `done failed blocked blocked-then-done blocked-then-failed busy approval replacement lost-sender-result`, run `python3 multiplexers/pairs_live.py run <worker> codex <case> --out "$S/rows.json" --dispatcher-model <model>`. Run at most four at a time. Run `pi done` alone first: it shows whether a trust dialog opens (see the rules).
     - A case that fails twice keeps its fail row, and its reason goes in the record.
  2. **The Herdr app** (when `herdr-app status` exits 0). Use names `fx3b-<random>-d` and `fx3b-<random>-w`, made only by this step.
     - Dispatcher prompt (`$S/d.prompt`): "Run python3 <worktree>/multiplexers/harness.py address codex in your shell tool and print only its output. Then wait. When a line that starts with a slug and a colon arrives, reply with exactly ACK-<the slug reversed>-<the outcome word>."
     - Start it: `hc run --bg --no-notify --name fx3b-<random>-d --cwd <S>/d -- sh <S>/d.sh`.
     - Read the address JSON with `hc read --lines 200 fx3b-<random>-d`, and write it to `$S/address.json` with the file tool.
     - Check that `hc ls --json` shows `.agent` `codex` for `fx3b-<random>-d` and that its foreground pid is the Codex screen.
     - Check that `ps -ww -o pid,ppid,pgid,args` shows the app-server as that screen's child, with no `--no-daemon` on the screen's line, and no Codex process of this start outside the terminal's tree.
     - Worker: its prompt (`$S/w.prompt`) asks it to run `python3 <worktree>/multiplexers/harness.py address codex` and print only its output, then run the report command of the rules once in its shell tool, then stop. Start it with `hc run --bg --no-notify --name fx3b-<random>-w --cwd <S>/w -- sh <S>/w.sh`. Copy the address it printed to `$S/w-address.json` with the file tool.
     - Passes when the worker printed `report queued`, the dispatcher's screen shows the line once and its ACK, and `jq.log` passes. Nothing was typed by any command.
     - **The server left behind.** Read the worker screen's pid and its start time (`ps -o lstart= -p <pid>`). Check both again, then send it TERM: `kill -TERM <pid>`. Nothing is typed. Then check: the worker's server still runs, with parent pid 1 (F3); `python3 <worktree>/multiplexers/harness.py report "$(cat <S>/w-address.json)" '<slug>: done — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none'` prints `report refused: the Codex of this address has ended` and exits 1. Then start the helper once more: `hc run --bg --no-notify --name fx3b-<random>-r --cwd <S>/d -- sh <S>/d.sh`. After it, no `codex app-server … /tmp/fcx.<that>/s` process and no such folder is left. Record each result.
     - Then `hc kill` and `hc rm` the names of this step (`-d`, `-w`, `-r`, `-h`), and nothing else.
     - Also record `harness.py address codex` run from a plain `codex --no-daemon` started by hand in another terminal of this step (`fx3b-<random>-h`, its one-line prompt after `--` as the start argument): it must print `address refused: <reason>`.
  3. **herdr TUI**, isolated only, in a named session. This isolation is the person's standing rule; no question is needed.
     - Before: save `herdr session list`. After the step it must show the default session unchanged.
     - Start: `tmux -L fx3b<random> -f /dev/null new-session -d 'env -u HERDR_ENV herdr --session fx3b-<random>'`.
     - First check that `herdr --session fx3b-<random> status` shows a socket under `~/.config/herdr/sessions/fx3b-<random>/`. If not, stop and mark herdr TUI "not shown".
     - Take the workspace from `herdr --session fx3b-<random> workspace list`.
     - For each of `d` and `w`, run `herdr --session fx3b-<random> tab create --workspace <id> --cwd <S>/<x> --label fx3b-<x> --no-focus`, and take the pane id from its output. Give the pane no environment.
     - Then `herdr --session fx3b-<random> pane run <pane> 'sh <S>/<x>.sh'`.
     - Check that `herdr --session fx3b-<random> agent get <pane>` names `codex`, then do the same report check.
     - End with `herdr session stop fx3b-<random>`, `herdr session delete fx3b-<random>`, `tmux -L fx3b<random> kill-server`. Never run bare `herdr` for a change, and never touch the default session.
  4. **Orca** (when `orca status --json` exits 0).
     - For `d` and `w`, run `orca terminal create --worktree "path:<worktree>" --title fx3b-<random>-<x> --command 'sh <S>/<x>.sh' --json`, and keep `.result.terminal.handle`.
     - Read the dispatcher's address with `orca terminal read --terminal <handle> --screen --json`, write it to `$S/address.json`, then do the same report check.
     - Close only those two terminals, with `orca terminal close --terminal <handle>`.
     - If `path:` of this worktree is refused, mark Orca "not shown" with Orca's message.
  5. **The messaging gate.** Read `engine/tests/test_messaging_gate.py` first.
     - `check_pairs`, line 266: change it to `assert row["receiver"]["mode"] in (("explicit-shared-server", "own-server") if row["receiver"]["kind"] == "codex" else ("interactive",))`.
     - Line 269: change it to `stale = case == "replacement" and row["receiver"]["mode"] != "explicit-shared-server"`. The replaced Codex's own server died with its pane, so only a stale refusal passes; the old shared-server rows stay valid.
     - Lines 86, 188, 733 and 777 hard-code `explicit-shared-server` for other cases (mixed workers, the external interrupt), and line 471 lists the interactive route dispositions, where an observed pass of another mode is only left out of a set difference. None of them reads a `tmux-pair-` row of mode `own-server`: leave them.
     - Add after `test_only_a_claude_dispatcher_may_change_its_pane_beside_an_open_dialog`:

       ```python
       def test_a_codex_dispatcher_with_its_own_server_is_judged_as_pi_and_omp():
           row = pair_row("done", "codex", {})
           row["receiver"]["mode"] = "own-server"
           check_pairs([row])
           stale = pair_row("replacement", "codex", {})
           stale["receiver"]["mode"] = "own-server"
           with pytest.raises(AssertionError):
               check_pairs([stale])  # its server died with the replaced Codex: only a stale refusal passes
           stale["operation"] = "stale-refusal"
           check_pairs([stale])
           shared = copy.deepcopy(stale)
           shared["receiver"]["mode"] = "explicit-shared-server"
           with pytest.raises(AssertionError):
               check_pairs([shared])
           for mode in ("interactive", "app-server-unix"):
               damaged = copy.deepcopy(row)
               damaged["receiver"]["mode"] = mode
               with pytest.raises(AssertionError):
                   check_pairs([damaged])
       ```

     - Add every row of `$S/rows.json` to `engine/tests/contract/messaging/gate.json`, passes and fails. A pass row of a case replaces nothing: the shared-server rows stay as history.
     - In `engine/tests/contract/messaging/README.md`, under "tmux worker to dispatcher pairs", add a paragraph "Codex dispatcher with its own server": the date, the versions, that the dispatcher started through `multiplexers/codex-start.sh` and launched with `launch-worker`, one line per worker kind with its passes out of nine, each failure's reason, and the dialogs seen. End it with its `Result:` line.
     - In `multiplexers/tmux.py`, add each `(worker, 'codex')` pair whose nine cases all passed to `PAIRS`. `test_pairs_match_gate` (Task 3) then holds `PAIRS` equal to the rows.
  6. **Records.**
     - Append a section `## codex-server-start-forge (PR #<n>, <date>)` to `docs/learnings.md`. Its lines say what each live step found, in the file's "finding → rule" form: whether plugin hooks run under the helper's server, whether the `codex` key was seen, what hc, herdr and Orca show as the agent, what happened to the server left behind, and any dialog.
     - In the pull request body, write "Live proof, stage 3b-forge": one line per multiplexer, `pairs: <n>/36 pass`, and what the run left in `~/.codex`. Its last line is exactly `Result: pass`, or `Result: partial — <what is not shown>`.
     - Remove `$S`, and check `pgrep -f fx3b` shows nothing.
     - If a fallback from "What every task must know" was needed, make that change in its own commit, name it in this task's deviation line, and run the whole-feature verify again.
     - The branch now changes `engine/`: run the engine suite, `bash scripts/test-engine.sh`, and say so in the pull request.
     - Write this task's deviation line, ending it with the same `Result:` text.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py && python3 multiplexers/tmux_test.py && grep -q '^## codex-server-start-forge' docs/learnings.md`

## Not in this plan

- **Everything else the engine owns:**
  - The `track.py` side of the hook's `codex` key (the engine plan's Task 4 saves it). Until then muster ignores the key.
  - `muster track` for herdr and Orca.
  - The engine's ownership checks (`track_owner`, `kind`, `quiet`).
  - Engine starts and the `codex queue` Send to a Codex that forge did not start.
  - `skills/coordinate/SKILL.md` (a copy of `engine/skills/coordinate/SKILL.md`).
  - Deleting the typed Codex routes under the design's three conditions.
- **`codex … resume --last`** in `multiplexers/herdr-app.md` "One check" stays a plain resume line: a resume through `--remote` is not shown. A resumed Codex has no server until a later change.
- **Folders of servers that died with their pane.** Such a server removes its socket, but its `/tmp/fcx.*` folder (and `log`) stays until the system cleans `/tmp`. The helper's start removes only the folders of the left-over servers it ends.
- **Plugin hooks on the helper's server by `-c` pairs.** Only if Task 10 shows that plugin hooks do not run under it.
