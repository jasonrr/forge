#!/usr/bin/env bash
# The keys install-herdr-mod.sh writes, in a scratch Herdr home: new ones, its own older bindings, and a binding of the person's.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/forge-keys.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
web() { printf '{"command":"pane.split","args":{"direction":"right","argv":["/bin/bash","%s","%s","%s"]}}' "$here/web-home.sh" "$1" "$2"; }
native() { printf '{"command":"pane.split","args":{"direction":"right","mod":"forge","props":{"view":"%s"}}}' "$1"; }
tab='{"command":"tab.new","args":{"name":"Forge","mod":"forge","props":{"view":"home"}}}'
local_url=http://127.0.0.1:8801
check() { # name, keys.json before, key, that key after, then install-herdr-mod.sh arguments
  local name="$1" before="$2" key="$3" want="$4" app="$tmp/$1" got; shift 4
  mkdir -p "$app"; printf '%s' "$before" >"$app/keys.json"
  HERDR_APP_HOME="$app" bash "$here/install-herdr-mod.sh" "$@" >/dev/null
  got="$(node -p 'JSON.stringify(JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).global[process.argv[2]])' "$app/keys.json" "$key")"
  [ "$got" = "$want" ] || { echo "FAIL $name: $got" >&2; exit 1; }
  echo "ok $name"
}
check new-home '{}' cmd-shift-h "$(web "$local_url" home)"
for mod in forge forge-show forge-open; do
  [ "$(readlink "$tmp/new-home/mods/$mod")" = "$(cd "$here/.." && pwd)/herdr/mods/$mod" ] || { echo "FAIL link $mod: $(readlink "$tmp/new-home/mods/$mod" 2>&1)" >&2; exit 1; }
done
echo "ok links"
check new-start '{}' cmd-shift-n "$(web "$local_url" start)"
check new-track '{}' cmd-shift-j "$(web "$local_url" track)"
check native-home "{\"global\":{\"cmd-shift-h\":$(native home)}}" cmd-shift-h "$(web "$local_url" home)"
check native-start '{"global":{"cmd-shift-n":"mod.open:forge"}}' cmd-shift-n "$(web "$local_url" start)"
check native-track "{\"global\":{\"cmd-shift-j\":$(native track)}}" cmd-shift-j "$(web "$local_url" track)"
check old-forge-tab "{\"global\":{\"cmd-shift-h\":$tab}}" cmd-shift-h "$(web "$local_url" home)"
# Herdr can write keys.json back with its names sorted.
check old-forge-tab-sorted '{"global":{"cmd-shift-h":{"args":{"mod":"forge","name":"Forge","props":{"view":"home"}},"command":"tab.new"}}}' cmd-shift-h "$(web "$local_url" home)"
check already-web "{\"global\":{\"cmd-shift-h\":$(web "$local_url" home)}}" cmd-shift-h "$(web "$local_url" home)"
check other-url "{\"global\":{\"cmd-shift-h\":$(web http://old:1 home)}}" cmd-shift-h "$(web https://box.example.ts.net:8802 home)" --home-url https://box.example.ts.net:8802
check moved-checkout '{"global":{"cmd-shift-j":{"command":"pane.split","args":{"direction":"right","argv":["/bin/bash","/old/checkout/scripts/web-home.sh","http://127.0.0.1:8801","track"]}}}}' cmd-shift-j "$(web "$local_url" track)"
# A web-home.sh key the person changed is theirs: another direction, or another page on that key.
changed='{"command":"pane.split","args":{"direction":"down","argv":["/bin/bash","/x/scripts/web-home.sh","http://127.0.0.1:8801","home"]}}'
check own-web-direction "{\"global\":{\"cmd-shift-h\":$changed}}" cmd-shift-h "$changed"
check own-web-page "{\"global\":{\"cmd-shift-n\":$(web "$local_url" home)}}" cmd-shift-n "$(web "$local_url" home)"
# A rerun with no --home-url keeps the address the keys hold.
check rerun-keeps-url "{\"global\":{\"cmd-shift-h\":$(web https://box.example.ts.net:8802 home)}}" cmd-shift-n "$(web https://box.example.ts.net:8802 start)"
check own-binding '{"global":{"cmd-shift-h":"app.hide"}}' cmd-shift-h '"app.hide"'
check own-split '{"global":{"cmd-shift-j":{"command":"pane.split","args":{"direction":"down"}}}}' cmd-shift-j '{"command":"pane.split","args":{"direction":"down"}}'
if HERDR_APP_HOME="$tmp/bad-url" bash "$here/install-herdr-mod.sh" --home-url 'http://h:1/?a=b' >/dev/null 2>&1; then echo "FAIL query-url: exit 0" >&2; exit 1; fi
echo "ok query-url"
if HERDR_APP_HOME="$tmp/bad-url" bash "$here/install-herdr-mod.sh" --home-url not-a-url >/dev/null 2>&1; then echo "FAIL bad-url: exit 0" >&2; exit 1; fi
[ ! -e "$tmp/bad-url" ] || { echo "FAIL bad-url: it made $tmp/bad-url" >&2; exit 1; }
echo "ok bad-url"
