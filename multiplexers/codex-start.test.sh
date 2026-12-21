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
printf '%s\0' --remote "unix://$sock" --dangerously-bypass-hook-trust "${args[@]:1}" | cmp -s - "$t/one/tui.args" || fail "the screen got other arguments"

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

# 6. The -c pairs before "--" also go to the server, before --listen; --no-daemon before "--" is dropped for the screen,
# which gets the hook-trust flag once, also when the caller gave it (the server has no such flag);
# what follows "--" is never touched.
set +e; start six ok "" codex --no-daemon --dangerously-bypass-hook-trust -c 'a b="c d"' -m m -- --no-daemon --dangerously-bypass-hook-trust -c 'p=q'; code=$?; set -e
[ "$code" = 7 ] || fail "case six: the screen did not run (exit $code): $(cat "$t/six/out")"
sock=$(socket_of six)
printf '%s\0' app-server -c 'a b="c d"' --listen "unix://$sock" | cmp -s - "$t/six/server.args" || fail "the server did not get exactly the -c pairs"
printf '%s\0' --remote "unix://$sock" --dangerously-bypass-hook-trust -c 'a b="c d"' -m m -- --no-daemon --dangerously-bypass-hook-trust -c 'p=q' | cmp -s - "$t/six/tui.args" || fail "the screen got other arguments"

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
[ ! -d "$(dirname "$(socket_of eight)")" ] || fail "a start ended by TERM left its folder"
echo "codex-start.test.sh: OK"
