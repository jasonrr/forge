#!/usr/bin/env bash
# Point Herdr at forge-open in this checkout and retire this checkout's old native Home link.
# Add the Forge keys (web Home in terminal-browser, through scripts/web-home.sh) and print how to hide the old docked block. Idempotent.
# The show tool and its `--watch` option moved to https://github.com/jasonrr/show.
set -euo pipefail
usage() { echo "usage: install-herdr-mod.sh [--home-url <web Home address>]" >&2; exit 2; }
home_url= # none given: the address the keys hold now, else web Home on this machine (http://127.0.0.1:8801)
while [ $# -gt 0 ]; do
  case "$1" in
    --watch) echo "install-herdr-mod: --watch moved to https://github.com/jasonrr/show; run its install.sh --watch" >&2; exit 2 ;;
    --home-url) [ $# -ge 2 ] || usage; home_url="$2"; shift 2 ;;
    *) usage ;;
  esac
done
[ -z "$home_url" ] || [[ "$home_url" =~ ^https?://[^[:space:]?#]+$ ]] || usage # the origin and an optional path: web-home.sh appends its own
root="$(cd "$(dirname "$0")/.." && pwd)"
stable="$root"
if [ -e "$root/.git" ] && common="$(for name in ${!GIT_@}; do unset "$name"; done; git -C "$root" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then
  stable="${common%/.git}"
fi
app="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"
for mod in forge-open; do
  src="$root/herdr/mods/$mod"
  [ ! -f "$stable/herdr/mods/$mod/main.js" ] || src="$stable/herdr/mods/$mod"
  dst="$app/mods/$mod"
  [ -f "$src/main.js" ] || { echo "install-herdr-mod: $src/main.js missing" >&2; exit 1; }
  mkdir -p "$app/mods"
  linked=
  if [ -L "$dst" ]; then
    if [ "$(readlink "$dst")" = "$src" ]; then linked=1; echo "install-herdr-mod: $mod already linked"; else rm "$dst"; fi
  elif [ -e "$dst" ]; then
    mv "$dst" "$app/$mod-mod.bak-$(date +%Y%m%d%H%M%S)" # out of mods/, or Herdr loads the backup as a second mod
  fi
  [ -n "$linked" ] || { ln -s "$src" "$dst"; echo "install-herdr-mod: $dst -> $src"; }
done

# The show tool moved to https://github.com/jasonrr/show. Retire this checkout's old forge-show link, and only that link:
# a symlink whose text is this checkout's herdr/mods/forge-show. Its target is gone, so the text is compared, as for the
# legacy forge link below. Any other forge-show entry is the person's.
old_show="$app/mods/forge-show"
if [ -L "$old_show" ]; then
  old_target="$(readlink "$old_show")"; old_target="${old_target%/}"
  if [ "$old_target" = "$root/herdr/mods/forge-show" ] || [ "$old_target" = "$stable/herdr/mods/forge-show" ]; then
    rm "$old_show"
    echo "install-herdr-mod: removed the old forge-show link; the show tool is now https://github.com/jasonrr/show (run its install.sh)"
  fi
fi

# Compare physical parents and the literal leaf: it can be missing or itself a symlink.
# The suffix keeps command substitution from stripping newlines in path names.
physical_dir() ( CDPATH= cd -P -- "$1" && printf '%s.' "$PWD" ) 2>/dev/null
mods="$(physical_dir "$app/mods")"
mods="${mods%.}"
legacy="$mods/forge"
if [ -L "$legacy" ] && saved_target="$(readlink -n "$legacy" && printf '.')" && {
  target="${saved_target%.}"
  while [[ "$target" = */ ]]; do target="${target%/}"; done
  [[ "$target" = /* ]] || target="$mods/$target"
  [[ "$target" = */forge ]] && actual="$(physical_dir "${target%/*}/")" &&
    { expected="$(physical_dir "$root/herdr/mods")" && [ "$actual" = "$expected" ] || expected="$(physical_dir "$stable/herdr/mods")" && [ "$actual" = "$expected" ]; }
}; then
  # Isolate the directory entry before deleting anything: rollback can replace the live path.
  backup="$(mktemp -d "$mods/.forge-retirement.XXXXXX")"
  isolated="$backup/forge"
  if ! mv "$legacy" "$isolated"; then
    rmdir "$backup" || echo "install-herdr-mod: could not remove retirement directory $backup; check it before retrying" >&2
    echo "install-herdr-mod: could not move $legacy to $isolated; retirement stopped" >&2
    exit 1
  fi
  if [ ! -L "$isolated" ] || ! moved_target="$(readlink -n "$isolated" && printf '.')" || [ "$moved_target" != "$saved_target" ]; then
    echo "install-herdr-mod: unexpected entry moved to $isolated from $legacy; left it there." >&2
    echo "Restore it only if the original path is empty. A relative link target is relative to the original parent ($mods)." >&2
    exit 1
  fi
  rm "$isolated"
  rmdir "$backup"
  echo "install-herdr-mod: retired the old native Home link at $legacy"
elif [ -L "$legacy" ] || [ -e "$legacy" ]; then
  echo "install-herdr-mod: $legacy is not this checkout's old native Home link; left alone"
fi

command -v node >/dev/null || { echo "install-herdr-mod: node not found; keys and the hide hint skipped" >&2; exit 0; }
web_script="$root/scripts/web-home.sh"
[ ! -f "$stable/scripts/web-home.sh" ] || web_script="$stable/scripts/web-home.sh"
node - "$app" "$web_script" "$home_url" <<'EOF'
const fs = require("fs"), path = require("path"), { isDeepStrictEqual: same } = require("util"), [app, script, given] = process.argv.slice(2), f = path.join(app, "keys.json");
const web = (url, page) => ({ command: "pane.split", args: { direction: "right", argv: ["/bin/bash", script, url, page] } });
const page = { "cmd-shift-h": "home", "cmd-shift-n": "start", "cmd-shift-j": "track" };
// What earlier versions of this script bound: ours, so it is replaced. Any other binding is the person's.
const native = (view) => ({ command: "pane.split", args: { direction: "right", mod: "forge", props: { view } } });
const old = {
  "cmd-shift-h": [native("home"), { command: "tab.new", args: { name: "Forge", mod: "forge", props: { view: "home" } } }],
  "cmd-shift-n": ["mod.open:forge"],
  "cmd-shift-j": [native("track")],
};
// A web-home.sh key is ours when only its checkout or address differ from what we write, so a rerun with another
// --home-url replaces it; one the person changed (direction, page, their own script) is theirs.
const ourWeb = (key, v) => { const a = v?.args?.argv; return Array.isArray(a) && typeof a[1] === "string" && a[1].endsWith("/scripts/web-home.sh") && typeof a[2] === "string" && same(v, { command: "pane.split", args: { direction: "right", argv: ["/bin/bash", a[1], a[2], page[key]] } }); };
const ours = (key, v) => old[key].some((o) => same(v, o)) || ourWeb(key, v);
let k = null, parsed = false;
try { k = JSON.parse(fs.readFileSync(f, "utf8")); parsed = true; } catch (e) { console.log(e.code === "ENOENT" ? `install-herdr-mod: no ${f} yet (Herdr writes it on first run); keys not added; open Herdr once, then rerun.` : `install-herdr-mod: ${f} is not valid JSON; keys not added.`); }
const plain = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
if (parsed && (!plain(k) || ("global" in k && !plain(k.global)))) { console.log(`install-herdr-mod: ${f} is not a keys object; keys not added.`); k = null; }
if (k) {
  const g = (k.global ??= {}); let changed = false;
  // A rerun with no --home-url keeps the address the keys hold (scripts/install.py runs this script with no flag).
  const url = given || Object.keys(page).map((key) => ourWeb(key, g[key]) && g[key].args.argv[2]).find(Boolean) || "http://127.0.0.1:8801";
  for (const [key, act] of Object.entries(page).map(([key, p]) => [key, web(url, p)])) {
    if (same(g[key], act)) continue; // same: whatever order the names are in
    if (key in g && !ours(key, g[key])) { console.log(`install-herdr-mod: ${key} is already bound to ${JSON.stringify(g[key])}; left it. Bind Forge yourself if you want it.`); continue; } // never replace a key they use
    g[key] = act; changed = true;
  }
  if (changed) { const real = fs.realpathSync(f), tmp = real + ".tmp"; fs.writeFileSync(tmp, JSON.stringify(k, null, 2) + "\n"); fs.renameSync(tmp, real); console.log(`install-herdr-mod: added Forge keys (cmd-shift-h web Home, cmd-shift-n Start, cmd-shift-j track page, at ${url}). keys.json is now yours: new Herdr default shortcuts won't arrive automatically.`); }
}
// The old docked block: print how to hide it; never hide it ourselves (the person decides; layout.show undoes it).
const dir = path.join(app, "layouts");
for (const name of (fs.existsSync(dir) ? fs.readdirSync(dir) : []).filter((n) => n.endsWith(".json"))) {
  let tree; try { tree = JSON.parse(fs.readFileSync(path.join(dir, name), "utf8")); } catch { continue; }
  const found = [], walk = (n) => { if (!n || typeof n !== "object") return; if (n.type === "block" && n.content?.mod === "forge" && n.id && n.hidden !== true) found.push(n.id); for (const v of Object.values(n)) walk(v); };
  walk(tree);
  for (const id of found) console.log(`install-herdr-mod: layout ${name} still has the old docked Forge block. Hide it: herdr-app do layout.hide '{"id":"${id}"}'   (undo: layout.show)`);
}
EOF
