#!/usr/bin/env bash
# Runs install-home.sh with fake launchctl and tailscale in a temp HOME: the plist it writes, the flags it refuses.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; checkout="$here/.."
t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; trap 'rm -rf "$t"' EXIT
t="$(cd "$t" && pwd)"
fail() { echo "install-home.test.sh: $*" >&2; exit 1; }
mkdir -p "$t/bin" "$t/a&b" "$t/empty"; export TS_FAIL=
printf '#!/bin/sh\necho "$*" >> "%s/launchctl.log"\n[ "$1" != print ]\n' "$t" > "$t/bin/launchctl"
printf '#!/bin/sh\n[ -z "$TS_FAIL" ] || exit 1\necho "{\\"Self\\":{\\"DNSName\\":\\"m.example.ts.net.\\"}}"\n' > "$t/bin/tailscale"
chmod +x "$t/bin/"*
plist="$t/home/Library/LaunchAgents/com.forge.home.plist"

run() { HOME="$t/home" PATH="$t/bin:$PATH" FORGE_HOME_ROOT="${ROOT:-$(cd "$checkout" && pwd)}" bash "$here/install-home.sh" "$@" >"$t/out" 2>"$t/err"; }
has() { grep -qF -- "$2" "$1" || fail "$1 lacks: $2"; }

run || fail "no flags: exit $?"
[ -f "$plist" ] || fail "no plist"
has "$plist" home/server.js; has "$plist" '<string>--port</string>'; has "$plist" '<string>8801</string>'
! grep -q -- --allow "$plist" || fail "plist has --allow"
if command -v plutil >/dev/null; then plutil -lint "$plist" >/dev/null || fail "plutil"; fi
has "$t/launchctl.log" bootstrap; has "$t/out" http://127.0.0.1:8801
! grep -q 'tailscale serve' "$t/out" || fail "no-flag run printed tailscale serve"

! grep -q -- --multiplexer "$plist" || fail "plist has --multiplexer"
run --multiplexer relay || fail "multiplexer: exit $?"
has "$plist" '<string>--multiplexer</string>'; has "$plist" '<string>relay</string>'
run || fail "rerun: exit $?"
! grep -q -- --multiplexer "$plist" || fail "plist kept --multiplexer"

run --link mini=https://mini.ts.net:8802 --link vps=http://10.0.0.2:8801 || fail "link: exit $?"
[ "$(grep -cF '<string>--link</string>' "$plist")" = 2 ] || fail "plist lacks two --link"
has "$plist" '<string>mini=https://mini.ts.net:8802</string>'; has "$plist" '<string>vps=http://10.0.0.2:8801</string>'
run || fail "rerun: exit $?"
! grep -q -- --link "$plist" || fail "plist kept --link"

run --name local.ts.net || fail "local name: exit $?"
has "$plist" '<string>--name</string>'; has "$plist" '<string>local.ts.net</string>'
! grep -q -- --allow "$plist" || fail "name alone enabled access"

run --allow me@example.com --port 9000 || fail "allow: exit $?"
has "$plist" '<string>9000</string>'; has "$plist" '<string>me@example.com</string>'; has "$plist" '<string>https://m.example.ts.net:9001</string>'
has "$t/out" 'tailscale serve --bg --https=9001 http://127.0.0.1:9001'
has "$t/out" 'tailscale serve --bg --https=9003 http://127.0.0.1:9003'

run --allow a@example.com,b@example.com --name other.ts.net || fail "name: exit $?"
has "$plist" '<string>a@example.com,b@example.com</string>'; has "$plist" https://other.ts.net:8802

rm -f "$plist"
if TS_FAIL=1 run --allow me@example.com; then fail "bad tailscale should fail"; fi
[ ! -e "$plist" ] || fail "plist written on failure"
has "$t/err" 'give --name'

ROOT="$t/empty" run && fail "empty root should fail"
has "$t/err" 'is not there yet'

for bad in "--port 65533" "--port abc" "--bogus" "--multiplexer orca" "--link mini" "--link mini=ftp://x"; do
  set +e; run $bad; rc=$?; set -e
  [ "$rc" = 2 ] || fail "$bad: exit $rc, want 2"
done

for bad in "--link a=http://x:99999" "--link a=http://:" "--link a=http:///" "--link a=https://u:p@x"; do
  rm -f "$plist"; set +e; run $bad; rc=$?; set -e
  [ "$rc" = 2 ] || fail "$bad: exit $rc, want 2"
  [ ! -e "$plist" ] || fail "$bad: plist written"
done

set +e; run --link 'my mini=https://x'; rc=$?; set -e
[ "$rc" = 2 ] || fail "--link with a space: exit $rc, want 2"

PATH="$t/a&b:$PATH" run || fail "amp path: exit $?"
has "$plist" 'a&amp;b'

run --port 65532 || fail "port 65532: exit $?"
run --remove || fail "remove: exit $?"
has "$t/out" 'To stop sharing it: tailscale serve --https=<port + 1> off, then tailscale serve --https=<port + 3> off'
[ ! -e "$plist" ] || fail "plist left after --remove"
has "$t/launchctl.log" bootout

package="$t/home/.local/share/forge/app"
mkdir -p "$package/scripts" "$package/home"
cp "$here/install-home.sh" "$package/scripts/"
touch "$package/home/server.js"
printf '%040d\n' 1 >"$package/.forge-revision"
git init -q "$t/caller"
ln -s "$t/home" "$t/home-link"
(cd "$t/caller" && HOME="$t/home-link" PATH="$t/bin:$PATH" FORGE_HOME_ROOT= bash "$package/scripts/install-home.sh" >"$t/out")
has "$plist" "$package/home/server.js"

echo "install-home.test.sh: OK"
