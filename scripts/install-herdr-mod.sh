#!/usr/bin/env bash
# Point Herdr at the forge and forge-show mods in this checkout: ~/.config/herdr-app/mods/<mod> -> herdr/mods/<mod>.
# Also adds Forge keys to keys.json and prints how to hide the old docked block. Idempotent. A real folder already there (e.g. the old hand-made forge mod) is moved aside, never deleted.
# `--watch` also turns on the show watcher: show pages from other machines open in local windows.
set -euo pipefail
watch=
case "${1:-}" in "") ;; --watch) watch=1 ;; *) echo "usage: install-herdr-mod.sh [--watch]" >&2; exit 2 ;; esac
for mod in forge forge-show; do
  src="$(cd "$(dirname "$0")/.." && pwd)/herdr/mods/$mod"
  dst="${HERDR_APP_HOME:-$HOME/.config/herdr-app}/mods/$mod"
  [ -f "$src/main.js" ] || { echo "install-herdr-mod: $src/main.js missing" >&2; exit 1; }
  mkdir -p "$(dirname "$dst")"
  linked=
  if [ -L "$dst" ]; then
    if [ "$(readlink "$dst")" = "$src" ]; then linked=1; echo "install-herdr-mod: $mod already linked"; else rm "$dst"; fi
  elif [ -e "$dst" ]; then
    mv "$dst" "$(dirname "$(dirname "$dst")")/$mod-mod.bak-$(date +%Y%m%d%H%M%S)" # out of mods/, or Herdr loads the backup as a second mod
  fi
  [ -n "$linked" ] || { ln -s "$src" "$dst"; echo "install-herdr-mod: $dst -> $src"; }
done

app="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"
# --watch: this machine shows other machines' show pages in local floating windows (show/show.mjs watch). Use it on
# the machine you sit at, not on a box you reach over Herdr. To turn it off: rm ~/.cache/forge/show/watch-on; hc kill forge-show-watch
if [ -n "$watch" ]; then
  show_dir="${FORGE_SHOW_DIR:-$HOME/.cache/forge/show}"
  mkdir -p "$show_dir" && touch "$show_dir/watch-on"
  if command -v node >/dev/null; then
    echo "install-herdr-mod: show watcher $(node "$(cd "$(dirname "$0")/.." && pwd)/show/show.mjs" watch --ensure || echo 'not started; the next session start tries again')"
  else
    echo 'install-herdr-mod: show watcher on; node not found, so it starts at the next session start'
  fi
fi
command -v node >/dev/null || { echo "install-herdr-mod: node not found; keys and the hide hint skipped" >&2; exit 0; }
node - "$app" <<'EOF'
const fs = require("fs"), path = require("path"), { isDeepStrictEqual: same } = require("util"), app = process.argv[2], f = path.join(app, "keys.json");
const want = {
  "cmd-shift-h": { command: "pane.split", args: { direction: "right", mod: "forge", props: { view: "home" } } },
  "cmd-shift-n": "mod.open:forge",
  "cmd-shift-j": { command: "pane.split", args: { direction: "right", mod: "forge", props: { view: "track" } } },
};
// What an earlier version of this script bound: ours, so it is replaced. Any other binding is the person's.
const old = { "cmd-shift-h": { command: "tab.new", args: { name: "Forge", mod: "forge", props: { view: "home" } } } };
let k = null, parsed = false;
try { k = JSON.parse(fs.readFileSync(f, "utf8")); parsed = true; } catch (e) { console.log(e.code === "ENOENT" ? `install-herdr-mod: no ${f} yet (Herdr writes it on first run); keys not added; open Herdr once, then rerun.` : `install-herdr-mod: ${f} is not valid JSON; keys not added.`); }
const plain = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
if (parsed && (!plain(k) || ("global" in k && !plain(k.global)))) { console.log(`install-herdr-mod: ${f} is not a keys object; keys not added.`); k = null; }
if (k) {
  const g = (k.global ??= {}); let changed = false;
  for (const [key, act] of Object.entries(want)) {
    if (same(g[key], act)) continue; // same: whatever order the names are in
    if (key in g && !same(g[key], old[key])) { console.log(`install-herdr-mod: ${key} is already bound to ${JSON.stringify(g[key])}; left it. Bind Forge yourself if you want it.`); continue; } // never replace a key they use
    g[key] = act; changed = true;
  }
  if (changed) { const real = fs.realpathSync(f), tmp = real + ".tmp"; fs.writeFileSync(tmp, JSON.stringify(k, null, 2) + "\n"); fs.renameSync(tmp, real); console.log("install-herdr-mod: added Forge keys (cmd-shift-h Home, cmd-shift-n Start, cmd-shift-j track pane). keys.json is now yours: new Herdr default shortcuts won't arrive automatically."); }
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
