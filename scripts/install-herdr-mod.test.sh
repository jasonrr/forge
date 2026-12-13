#!/usr/bin/env bash
# The keys install-herdr-mod.sh writes, in a scratch Herdr home: a new one, its own old binding, and a binding of the person's.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
pane='{"command":"pane.split","args":{"direction":"right","mod":"forge","props":{"view":"home"}}}'
tab='{"command":"tab.new","args":{"name":"Forge","mod":"forge","props":{"view":"home"}}}'
check() { # name, keys.json before, cmd-shift-h after
  local app="$tmp/$1" got
  mkdir -p "$app"; printf '%s' "$2" >"$app/keys.json"
  HERDR_APP_HOME="$app" bash "$here/install-herdr-mod.sh" >/dev/null
  got="$(node -p 'JSON.stringify(JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).global["cmd-shift-h"])' "$app/keys.json")"
  [ "$got" = "$3" ] || { echo "FAIL $1: $got" >&2; exit 1; }
  echo "ok $1"
}
check new '{}' "$pane"
check old-forge-tab "{\"global\":{\"cmd-shift-h\":$tab}}" "$pane"
# Herdr can write keys.json back with its names sorted.
check old-forge-tab-sorted '{"global":{"cmd-shift-h":{"args":{"mod":"forge","name":"Forge","props":{"view":"home"}},"command":"tab.new"}}}' "$pane"
check already-pane "{\"global\":{\"cmd-shift-h\":$pane}}" "$pane"
check own-binding '{"global":{"cmd-shift-h":"app.hide"}}' '"app.hide"'
