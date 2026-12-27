#!/usr/bin/env bash
# Web Home keys, current mods and legacy mod migration, all in scratch Herdr homes.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/forge-keys.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
tmp="$(cd -P "$tmp" && pwd)"
export HOME="$tmp/home"
common="$(git -C "$here" rev-parse --path-format=absolute --git-common-dir)"
stable="${common%/.git}"
web() { printf '{"command":"pane.split","args":{"direction":"right","argv":["/bin/bash","%s","%s","%s"]}}' "${3:-$stable/scripts}/web-home.sh" "$1" "$2"; }
fail() { echo "FAIL $*" >&2; exit 1; }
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
# A linked checkout may be deleted after installation.
repo="$tmp/repo"; wt="$tmp/worktree"; app="$tmp/stable-app"
mkdir -p "$repo/scripts" "$repo/herdr/mods/forge-open" "$app"
cp "$here/install-herdr-mod.sh" "$repo/scripts/"
touch "$repo/scripts/web-home.sh" "$repo/herdr/mods/forge-open/main.js"
git -C "$repo" init -q
git -C "$repo" add .
git -C "$repo" -c user.name=test -c user.email=test@example.com commit -qm initial
git -C "$repo" worktree add -q -b test "$wt"
printf '{}' >"$app/keys.json"
HERDR_APP_HOME="$app" bash "$wt/scripts/install-herdr-mod.sh" >/dev/null
dst="$app/mods/forge-open"
rm "$dst"
ln -s ../../repo/herdr/mods/forge-open "$dst"
for checkout in "$repo" "$wt"; do
  HERDR_APP_HOME="$app" bash "$checkout/scripts/install-herdr-mod.sh" >/dev/null
  [ "$(readlink "$dst")" = ../../repo/herdr/mods/forge-open ] || fail 'equivalent link replaced'
done
git -C "$repo" worktree remove "$wt"
for mod in forge-open; do [ -f "$app/mods/$mod/main.js" ] && [ "$app/mods/$mod" -ef "$repo/herdr/mods/$mod" ] || fail "stable $mod"; done
node -e 'const fs=require("fs"); const a=JSON.parse(fs.readFileSync(process.argv[1])).global["cmd-shift-h"].args.argv; if(a[1]!==process.argv[2] || !fs.existsSync(a[1])) process.exit(1)' "$app/keys.json" "$repo/scripts/web-home.sh" || fail 'stable key'
echo 'ok stable checkout paths'
for kind in directory dangling live; do
  app="$tmp/occupied-$kind"
  dst="$app/mods/forge-open"
  mkdir -p "$app/mods"
  printf '{}' >"$app/keys.json"
  ln -s "$stable/herdr/mods/forge-show" "$app/mods/forge-show"
  case "$kind" in
    directory) mkdir "$dst"; touch "$dst/custom" ;;
    dangling) ln -s "$tmp/missing" "$dst" ;;
    live) ln -s "$repo" "$dst" ;;
  esac
  if out="$(HERDR_APP_HOME="$app" bash "$here/install-herdr-mod.sh" 2>&1)"; then fail "accepted $kind"; fi
  [[ "$out" = *"$dst"* ]] || fail "unnamed conflict: $out"
  [ "$(cat "$app/keys.json")" = '{}' ] && [ -L "$app/mods/forge-show" ] || fail "changed keys or legacy link"
  case "$kind" in
    directory) [ -f "$dst/custom" ] && [ ! -L "$dst" ] ;;
    dangling) [ "$(readlink "$dst")" = "$tmp/missing" ] ;;
    live) [ "$(readlink "$dst")" = "$repo" ] ;;
  esac || fail "changed $kind"
done
echo 'ok occupied forge-open'
# A package under a home tracked in Git must never select that repository's scripts.
package="$HOME/.local/share/forge/app"
mkdir -p "$package" "$tmp/package-app"
cp -R "$repo/scripts" "$repo/herdr" "$package/"
printf '%040d\n' 1 >"$package/.forge-revision"
git init -q "$HOME"
cp -R "$repo/scripts" "$repo/herdr" "$HOME/"
printf '{}' >"$tmp/package-app/keys.json"
(cd "$repo" && HERDR_APP_HOME="$tmp/package-app" bash "$package/scripts/install-herdr-mod.sh" >/dev/null)
[ "$(readlink "$tmp/package-app/mods/forge-open")" = "$package/herdr/mods/forge-open" ] || fail "package mod"
grep -qF "$package/scripts/web-home.sh" "$tmp/package-app/keys.json" || fail "package key"
check new-home '{}' cmd-shift-h "$(web "$local_url" home)"
[ "$(ls -A "$tmp/new-home/mods")" = 'forge-open' ] || fail 'fresh install must link only forge-open'
for mod in forge-open; do
  [ "$(readlink "$tmp/new-home/mods/$mod")" = "$stable/herdr/mods/$mod" ] || { echo "FAIL link $mod: $(readlink "$tmp/new-home/mods/$mod" 2>&1)" >&2; exit 1; }
done
echo "ok fresh forge-open link"
# --watch moved to jasonrr/show: the installer stops at once, names that repository and makes nothing.
if out="$(HERDR_APP_HOME="$tmp/watch-app" bash "$here/install-herdr-mod.sh" --watch 2>&1)"; then fail "--watch: exit 0"; fi
[[ "$out" = *https://github.com/jasonrr/show* ]] || fail "--watch names no repository: $out"
[ ! -e "$tmp/watch-app" ] || fail "--watch made $tmp/watch-app"
echo "ok watch moved"
# The old forge-show link of this checkout is retired, and any other forge-show entry is left alone.
for case_name in own-link foreign-link directory; do
  app="$tmp/old-show-$case_name"; mkdir -p "$app/mods"
  case "$case_name" in
    own-link) ln -s "$stable/herdr/mods/forge-show" "$app/mods/forge-show" ;;
    foreign-link) ln -s "$tmp/elsewhere/forge-show" "$app/mods/forge-show" ;;
    directory) mkdir "$app/mods/forge-show"; touch "$app/mods/forge-show/custom" ;;
  esac
  out="$(HERDR_APP_HOME="$app" bash "$here/install-herdr-mod.sh" 2>&1)" || fail "$case_name: $out"
  if [ "$case_name" = own-link ]; then
    [ ! -e "$app/mods/forge-show" ] && [ ! -L "$app/mods/forge-show" ] || fail "own-link was not removed"
    [[ "$out" = *'removed the old forge-show link'*https://github.com/jasonrr/show* ]] || fail "own-link: no message naming jasonrr/show: $out"
  else
    [[ "$out" != *'removed the old forge-show link'* ]] || fail "$case_name: reported a removal: $out"
    [ -e "$app/mods/forge-show" ] || [ -L "$app/mods/forge-show" ] || fail "$case_name was removed"
    [ "$case_name" = directory ] && { [ -f "$app/mods/forge-show/custom" ] || fail "directory content lost"; }
    [ "$case_name" = foreign-link ] && { [ "$(readlink "$app/mods/forge-show")" = "$tmp/elsewhere/forge-show" ] || fail "foreign-link was changed"; }
  fi
  echo "ok old forge-show $case_name"
done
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

checkout="$tmp/checkout with spaces"
mkdir -p "$checkout/scripts" "$checkout/herdr" "$tmp/source-mods/forge-open"
ln -s "$tmp/source-mods" "$checkout/herdr/mods"
cp "$here/install-herdr-mod.sh" "$checkout/scripts/"
touch "$tmp/source-mods/forge-open/main.js"
installer="$checkout/scripts/install-herdr-mod.sh"
legacy="$checkout/herdr/mods/forge"
app="$tmp/upgrade"
mkdir -p "$app/mods" "$app/layouts"
ln -s "$legacy" "$app/mods/forge"
[ ! -e "$app/mods/forge" ] || fail 'absolute legacy target must be dangling'
remote_url=https://box.example.ts.net:8802
printf '%s' "{\"global\":{\"cmd-shift-h\":$(web "$remote_url" home "$checkout/scripts"),\"cmd-shift-n\":\"app.hide\",\"cmd-shift-j\":$(native track)}}" >"$app/keys.json"
printf '%s\n' '[{"type":"block","id":"visible-old-block","content":{"mod":"forge"}},{"type":"block","id":"hidden-old-block","hidden":true,"content":{"mod":"forge"}}]' >"$tmp/layout.json"
cp "$tmp/layout.json" "$app/layouts/saved.json"
out="$(HERDR_APP_HOME="$app" bash "$installer" 2>&1)" || fail "absolute upgrade: $out"
[ "$(ls -A "$app/mods")" = 'forge-open' ] || fail 'absolute retirement left the owned link or a backup'
[[ "$out" = *'layout saved.json still has the old docked Forge block'*'layout.hide'*'visible-old-block'* && "$out" != *hidden-old-block* ]] || fail "obsolete block hint: $out"
cmp "$tmp/layout.json" "$app/layouts/saved.json"
got="$(node -p 'JSON.stringify(Object.values(JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).global))' "$app/keys.json")"
[ "$got" = "[$(web "$remote_url" home "$checkout/scripts"),\"app.hide\",$(web "$remote_url" track "$checkout/scripts")]" ] || fail "upgrade keys: $got"
cp "$app/keys.json" "$tmp/upgraded-keys.json"
HERDR_APP_HOME="$app" bash "$installer" >/dev/null
[ "$(ls -A "$app/mods")" = 'forge-open' ] || fail 'rerun recreated legacy link'
cmp "$tmp/upgraded-keys.json" "$app/keys.json"
cmp "$tmp/layout.json" "$app/layouts/saved.json"
echo 'ok absolute dangling upgrade, keys, layout hint and rerun'

app="$tmp/relative-app"
mkdir -p "$app" "$tmp/actual/config/mods" "$tmp/no-node"
ln -s "$tmp/actual/config/mods" "$app/mods"
ln -s '../../../source-mods/forge' "$app/mods/forge"
[ ! -e "$app/mods/forge" ] || fail 'relative legacy target must be dangling'
for cmd in dirname ln mkdir mktemp mv readlink rm rmdir; do ln -s "$(command -v "$cmd")" "$tmp/no-node/$cmd"; done
out="$(PATH="$tmp/no-node" HERDR_APP_HOME="$app" /bin/bash "$installer" 2>&1)" || fail "relative upgrade without Node: $out"
[[ "$out" = *'node not found'* ]] || fail "expected no Node: $out"
[ "$(ls -A "$tmp/actual/config/mods")" = 'forge-open' ] || fail 'relative retirement left the owned link or a backup under the alias'
[ "$(readlink "$app/mods/forge-open")" = "$checkout/herdr/mods/forge-open" ] || fail 'forge-open not linked without Node'
echo 'ok relative dangling upgrade under aliased mods without Node'

mkdir -p "$tmp/foreign/forge"
ln -s "$tmp/foreign/forge" "$legacy"
for case_name in foreign-link source-target-link newline-target-link directory; do
  app="$tmp/$case_name"
  dst="$app/mods/forge"
  mkdir -p "$app/mods"
  case "$case_name" in
    foreign-link) target="$tmp/elsewhere/forge" ;;
    source-target-link) target="$tmp/foreign/forge" ;;
    newline-target-link) target="$legacy"$'\n' ;;
    directory) target= ;;
  esac
  if [ -n "$target" ]; then ln -s "$target" "$dst"; else mkdir "$dst"; touch "$dst/custom"; fi
  out="$(HERDR_APP_HOME="$app" bash "$installer")" || fail "$case_name: $out"
  [[ "$out" = *'left alone'* ]] || fail "$case_name not reported: $out"
  if [ -n "$target" ]; then
    [ -L "$dst" ] && [ "$(readlink -n "$dst" && printf '.')" = "$target." ] || fail "$case_name was changed"
  else
    [ ! -L "$dst" ] && [ -f "$dst/custom" ] || fail 'custom directory was changed'
  fi
  [ "$(ls -A "$app/mods")" = $'forge\nforge-open' ] || fail "$case_name left a backup"
  echo "ok preserved $case_name"
done

# Swap at the first destructive operation on the checked path. The shim delegates
# the original operation to the real command, after changing the directory entry.
mkdir "$tmp/race-bin"
cat >"$tmp/race-bin/mv" <<'EOF'
#!/bin/bash
set -euo pipefail
cmd="${0##*/}"
if [ "$1" = "$RACE_LIVE" ]; then
  /bin/mv "$RACE_LIVE" "$HERDR_APP_HOME/owned"
  /bin/ln -s "$RACE_TARGET" "$RACE_LIVE"
  printf '%s\n' swapped >"$HERDR_APP_HOME/swapped"
  if [ "$cmd" = mv ]; then
    /bin/mv "$@"
    if [ -n "$RACE_NEWER" ]; then /bin/ln -s "$RACE_NEWER" "$RACE_LIVE"; fi
    exit 0
  fi
fi
exec "/bin/$cmd" "$@"
EOF
chmod +x "$tmp/race-bin/mv"
ln -s mv "$tmp/race-bin/rm"
for case_name in rollback-replacement newer-live-entry; do
  app="$tmp/$case_name"
  dst="$app/mods/forge"
  mkdir -p "$app/mods"
  ln -s '../../source-mods/forge' "$dst"
  replacement='../../foreign/forge' newer=
  if [ "$case_name" = newer-live-entry ]; then
    # Same normalized target as the checked link, but not the same raw target.
    replacement='../../source-mods/forge/' newer='../../newer/forge'
  fi
  status=0
  out="$(PATH="$tmp/race-bin:$PATH" HERDR_APP_HOME="$app" RACE_LIVE="$dst" \
    RACE_TARGET="$replacement" RACE_NEWER="$newer" bash "$installer" 2>&1)" || status=$?
  [ -f "$app/swapped" ] || fail "$case_name: did not swap at the retirement operation: $out"
  if [ -z "$newer" ]; then
    [ ! -L "$dst" ] && [ ! -e "$dst" ] || fail "$case_name: replacement was not isolated"
  else
    [ -L "$dst" ] && [ "$(readlink "$dst")" = "$newer" ] || fail "$case_name: newer live entry was changed"
  fi
  saved=("$app/mods"/.[!.]*/*)
  [ "${#saved[@]}" = 1 ] && [ -L "${saved[0]}" ] && [ "$(readlink "${saved[0]}")" = "$replacement" ] ||
    fail "$case_name: replacement installed at the retirement operation was lost, not preserved in a private directory"
  [ "$status" -ne 0 ] || fail "$case_name: unexpected entry did not stop the installer"
  [[ "$out" = *"${saved[0]}"*"$dst"*'only if'*'relative to'* ]] || fail "$case_name: no safe recovery guidance: $out"
  echo "ok preserved $case_name"
done
