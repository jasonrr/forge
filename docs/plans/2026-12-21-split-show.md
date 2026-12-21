# Plan: split the show tool out of forge

**Goal:** Remove the show tool from forge now that it lives in its own repository, `jasonrr/show`. Forge keeps one optional install part (`show`) and one `forge update` step that know only the address, the folder and the `install.sh` command. Forge works with no show installed.

**Design:** `docs/decisions/2026-12-21-split-show.md`

**Branch:** chore/split-show

**Scope:** only part 2 of the design, "One forge pull request". Part 1 (the repository `jasonrr/show`) is built elsewhere.

**Merge rule:** the build agent must NOT merge this pull request. It stops with the pull request marked ready. The dispatcher merges after show is seen to work on this machine, and releases forge only after show is installed on each machine that uses it.

**PR body must say:** scripts/install-openmausbot-skill.sh with no option now exits 2; scripts/install-herdr-mod.sh --watch now exits 2 and names jasonrr/show

**Engine CI:** Task 9 changes `engine/AGENTS.md`, so the full engine suite runs in CI for this branch (the change is one sentence, and the rehearsal ran `tests/test_surfaces_doc.py`).

**Verify the whole feature** (from the worktree root; run `cd engine && uv sync` once first so `engine/.venv` exists for the surfaces test):

`node --test hooks/inbox.test.mjs && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash hooks/track.test.sh && bash hooks/session-start.test.sh && bash hooks/standards.test.sh && bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh && node --test herdr/mods/forge-open/*.test.js && node --test home/*.test.js && bash scripts/ci-passed.test.sh && bash scripts/publish.test.sh && bash scripts/install-herdr-mod.test.sh && node --test scripts/install-openmausbot-skill.test.mjs && python3 scripts/install.test.py && bash scripts/test-engine.sh tests/test_surfaces_doc.py -n 0 && test ! -e show && ! git grep -nE "forge-show|mcp__forge__show|show\.mjs|show\.js|FORGE_SHOW" -- . ':!docs/decisions' ':!docs/learnings.md' ':!docs/plans' ':!scripts/renames' ':!hooks/session-start.test.sh' ':!scripts/install.test.py' ':!scripts/install-herdr-mod.sh' ':!scripts/install-herdr-mod.test.sh'`

What the final grep leaves out, and why: `docs/decisions`, `docs/learnings.md` and `docs/plans` are records. `scripts/renames` holds the one-time "park" rename (`parked.sh`), which keeps its `FORGE_SHOW_DIR` path. `hooks/session-start.test.sh` names `FORGE_SHOW_DIR` to prove that an old watcher opt-in file starts nothing. `scripts/install.test.py` names `forge-show` to prove that an old link does not count as the mod. `scripts/install-herdr-mod.sh` and its test name `forge-show` because they retire the old link (Task 3). Three test fixtures keep the string `node --test show/*.test.mjs` as sample CI step names (`scripts/ci-passed.test.sh`, `home/model.test.js`, `engine/tests/test_contract.py`); they run no show file and the grep does not match them. Nothing else matches.

**Records followed** (`docs/learnings.md`): "install-script" (a done check over a set tests every member; a plan that lists per-agent commands checks each agent's refresh path), the learning that `/forge:update` only reports a mod with no link (new mods reach a machine through the installer), the learning that an install flag whose value is written into a config is lost on a rerun without the flag (the `--watch` option is removed, not kept as a no-op), and the `modules` key learning (`hooks/claude-hooks.json` keeps naming `./forge.js`). Decisions: `2026-12-14-install-script.md` (parts, one yes, `class Machine` is the one seam), `2026-12-16-forge-update.md` (update only what is installed), `2026-12-20-agent-inbox-no-typed-input.md`.

Rules for every task: no AI attribution in a commit message or the pull request body. Never run pytest from the repository root; engine tests go through `bash scripts/test-engine.sh`. The diffs below are the exact result of a rehearsal of this plan in a scratch copy of the repository: each task's diff applies with `git apply` in task order, and each task's Verify passed there.

## Task 1
**Remove the show tool from the hooks module, the pi package and the tree**

**Exists because:** `hooks/forge.js` imports `./show.js`; deleting the tool without changing it breaks the one Claude hooks module and `hooks/inbox.test.mjs`, and nothing else checks that every extension in `package.json` exists.
**Model:** sonnet
**Files:** delete `show/`, `hooks/show.js`, `pi/extensions/show.ts`, `pi/extensions/show.test.mjs`, `herdr/mods/forge-show/`, `openmausbot/forge-show/`; edit `hooks/forge.js`, `package.json`, `hooks/inbox.test.mjs`, `hooks/track.test.sh`, `pi/extensions/track.test.mjs`.

Interfaces: `hooks/forge.js` still exports `register(on)` and still registers `session.start` and `prompt.compose` once (Claude Code loads one hooks module per plugin; `hooks/claude-hooks.json` keeps `"modules": ["./forge.js"]`, which `hooks/track.test.sh` holds). It calls the inbox only. The tool the inbox registers (`forge_return_address`) needs `HC_TERMINAL_ID` in the stand-in environment, so the test keeps that variable.

Steps (test first): apply the diff below to `hooks/inbox.test.mjs` and `pi/extensions/track.test.mjs` and run `node --test hooks/inbox.test.mjs`: it fails while `forge.js` still registers `show`. Then delete the paths and apply the rest. Delete with `git rm -r show hooks/show.js pi/extensions/show.ts pi/extensions/show.test.mjs herdr/mods/forge-show openmausbot/forge-show`, then `rm -rf herdr/mods/forge-show show`: ignored generated files (`jsconfig.json`, `*.d.ts`) can keep a folder alive after `git rm`. The deleted `pi/extensions/show.test.mjs` held the only check that the extensions in `package.json` exist; the new last test in `pi/extensions/track.test.mjs` replaces it. The deleted `show/skill.test.mjs` is rebuilt in Task 4.

```diff
diff --git a/hooks/forge.js b/hooks/forge.js
index 39597cf..47acd4d 100644
--- a/hooks/forge.js
+++ b/hooks/forge.js
@@ -1,13 +1,11 @@
 // forge's one hooks module for Claude Code, which loads one per plugin and one hook per event without a matcher:
-// the show tool (show.js) and the inbox reader (inbox.js, a copy of engine/muster/claude_inbox/hooks/inbox.js).
-// The events both hook are registered here once and call show first, then the inbox.
-import { registerShow, showStart, showCompose } from './show.js'
+// the inbox reader (inbox.js, a copy of engine/muster/claude_inbox/hooks/inbox.js).
+// The events it hooks are registered here once.
 import { registerInbox, inboxState, inboxStart, inboxCompose } from './inbox.js'
 
 export function register(on) {
   const st = inboxState()
-  registerShow(on)
   registerInbox(on, st)
-  on('session.start', ($, e, next) => showStart($, e, (e2) => inboxStart($, st, e2, next)))
-  on('prompt.compose', ($, e, next) => inboxCompose($, st, e, (e2) => showCompose($, e2, next)))
+  on('session.start', ($, e, next) => inboxStart($, st, e, next))
+  on('prompt.compose', ($, e, next) => inboxCompose($, st, e, next))
 }
diff --git a/hooks/inbox.test.mjs b/hooks/inbox.test.mjs
index 1703d50..1a72f64 100644
--- a/hooks/inbox.test.mjs
+++ b/hooks/inbox.test.mjs
@@ -313,5 +313,5 @@
 }
 
-test('the forge module calls show and the inbox on the events both hook', async () => {
+test('the forge module calls the inbox on the events it hooks', async () => {
   const s = stand({ env: { HC_TERMINAL_ID: 't1' } })
   const { h } = registered(forge)
@@ -319,10 +319,10 @@
   await h['session.start'](s.$, {}, async (e) => { passed++; return e })
   assert.equal(passed, 1)
-  assert.deepEqual(s.tools.map((t) => t.name), ['show', 'forge_return_address'])
+  assert.deepEqual(s.tools.map((t) => t.name), ['forge_return_address'])
   fs.mkdirSync(s.data + '/inbox/4242/in', { recursive: true })
   fs.mkdirSync(s.data + '/inbox/4242/out')
   await s.every[0][1]()
   const composed = await h['prompt.compose'](s.$, {}, async () => ({ sections: [] }))
-  assert.deepEqual(composed.sections.map((x) => x.id), ['forge:drawing', 'forge:inbox-origin'])
+  assert.deepEqual(composed.sections.map((x) => x.id), ['forge:inbox-origin'])
 })
 
diff --git a/hooks/track.test.sh b/hooks/track.test.sh
index 3b5d5f0..ce1f2cd 100755
--- a/hooks/track.test.sh
+++ b/hooks/track.test.sh
@@ -282,5 +282,5 @@
 # Codex (0.175 and 0.177) knows only these two keys in a hooks file: with any other it refuses the whole file and runs none of its hooks
 jq -e 'keys - ["description","hooks"] == []' "$here/hooks.json" >/dev/null || bad "hooks.json holds a key Codex refuses"
-# so forge's one hooks module (show and the inbox reader), which only Claude Code loads, is named in claude-hooks.json
+# so forge's one hooks module (the inbox reader), which only Claude Code loads, is named in claude-hooks.json
 jq -e '.modules == ["./forge.js"]' "$here/claude-hooks.json" >/dev/null || bad "claude-hooks.json modules"
 jq -e 'has("hooks") | not' "$here/../.codex-plugin/plugin.json" >/dev/null || bad "codex manifest hooks"
diff --git a/package.json b/package.json
index c2f321d..06e920e 100644
--- a/package.json
+++ b/package.json
@@ -2,5 +2,5 @@
   "name": "forge",
   "version": "0.21.3",
-  "description": "Forge — a code factory for agents, as a pi package: /forge:* skills plus the routing and show extensions.",
+  "description": "Forge — a code factory for agents, as a pi package: /forge:* skills plus the routing and track extensions.",
   "keywords": ["pi-package"],
   "license": "MIT",
@@ -8,5 +8,5 @@
   "pi": {
     "skills": ["skills"],
-    "extensions": ["pi/extensions/routing.ts", "pi/extensions/show.ts", "pi/extensions/track.ts"]
+    "extensions": ["pi/extensions/routing.ts", "pi/extensions/track.ts"]
   }
 }
diff --git a/pi/extensions/track.test.mjs b/pi/extensions/track.test.mjs
index 7e2d081..8e39d3d 100644
--- a/pi/extensions/track.test.mjs
+++ b/pi/extensions/track.test.mjs
@@ -987,2 +987,9 @@
   })
 }
+
+test('every path in package.json pi.extensions exists', () => {
+  const root = new URL('../../', import.meta.url)
+  const pkg = JSON.parse(readFileSync(new URL('package.json', root), 'utf8'))
+  assert.ok(pkg.pi.extensions.length > 0)
+  for (const path of pkg.pi.extensions) assert.ok(existsSync(new URL(path, root)), path + ' is listed in package.json and missing')
+})
```

**Verify:** `node --test hooks/inbox.test.mjs && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash hooks/track.test.sh && jq -e '.pi.extensions == ["pi/extensions/routing.ts","pi/extensions/track.ts"]' package.json && test ! -e show && test ! -e hooks/show.js && test ! -e pi/extensions/show.ts && test ! -e herdr/mods/forge-show && test ! -e openmausbot/forge-show`

## Task 2
**Remove the show watcher from the session-start hook**

**Exists because:** `hooks/session-start.sh` starts `show/show.mjs watch --ensure`, a file Task 1 deletes; the watcher start now lives in show's own `session.start` handler (design part 1).
**Model:** sonnet
**Files:** `hooks/session-start.sh`, `hooks/session-start.test.sh`.

Test first: replace the watcher test with one that proves a leftover opt-in file starts nothing (it fails against the old hook, which starts the fake `node`). Then delete the watcher block from the hook. The hook's other behaviour is unchanged. The Verify also greps the hook for the word `show`: after the change none is left in it.

```diff
diff --git a/hooks/session-start.sh b/hooks/session-start.sh
index cc4828d..09ea4d8 100755
--- a/hooks/session-start.sh
+++ b/hooks/session-start.sh
@@ -3,5 +3,5 @@
 # routing block ONLY when this repo opted in via .claude/dev-loop.md (or the older
 # .claude/tally-dev-loop.md) containing `routing: on` — the file /forge:setup
-# writes. Silent everywhere else (it may start the show watcher where that was opted in; see below): consent lives in the repo, not the install.
+# writes. Silent everywhere else: consent lives in the repo, not the install.
 set -euo pipefail
 
@@ -11,12 +11,4 @@
 # The one reader of the dev-loop file (docs/decisions/2026-12-03-one-dev-loop-reader.md).
 settings="$(cd "$start" 2>/dev/null && bash "$here/dev-loop.sh" || true)"
-# The show watcher (show/show.mjs watch) shows other machines' show pages in local windows. Only on the machine that
-# opted in (scripts/install-herdr-mod.sh --watch); detached with every fd closed, so it never holds up or adds output.
-show_mjs="$here/../show/show.mjs"
-# node from the PATH show.js uses (Homebrew, ~/.local/bin), appended so an inherited PATH still wins.
-p="$PATH:${HOME:-}/.local/bin:/opt/homebrew/bin:/usr/local/bin"
-if [ -f "${FORGE_SHOW_DIR:-${HOME:-}/.cache/forge/show}/watch-on" ] && PATH="$p" command -v node >/dev/null 2>&1; then
-  ( PATH="$p" node "$show_mjs" watch --ensure </dev/null >/dev/null 2>&1 & )
-fi
 grep -q '^routing: on$' <<< "$settings" || exit 0
 
diff --git a/hooks/session-start.test.sh b/hooks/session-start.test.sh
index 170258c..7c06356 100755
--- a/hooks/session-start.test.sh
+++ b/hooks/session-start.test.sh
@@ -7,5 +7,4 @@
 run() { CLAUDE_PROJECT_DIR="$1" bash "$here/session-start.sh"; }
 t="$(mktemp -d "${TMPDIR:-/tmp}/forge.XXXXXX")"; export GIT_CEILING_DIRECTORIES="$t"; trap 'chmod -R u+rwx "$t"; rm -rf "$t"' EXIT
-export FORGE_SHOW_DIR="$t/show"; mkdir -p "$FORGE_SHOW_DIR"
 mkdir -p "$t/new/.claude" "$t/old/.claude" "$t/off/.claude" "$t/none" "$t/locked/.claude"
 printf '# dev loop\nrouting: on\n' > "$t/new/.claude/dev-loop.md"
@@ -119,13 +118,12 @@
 if (got.join() !== "true,true,false,false,false,true,true,false,false,true,true") throw new Error(`routing.ts disagrees with hook: ${got}`);
 ' "file://$here/../pi/extensions/routing.ts" "$t"
-# No HOME (and no FORGE_SHOW_DIR): the watcher check must not trip `set -u`; routing still prints.
-env -u HOME -u FORGE_SHOW_DIR CLAUDE_PROJECT_DIR="$t/new" bash "$here/session-start.sh" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
-# A machine that opted in to the show watcher: the hook starts `show.mjs watch --ensure` detached and prints nothing extra.
-fake="$t/fakebin"; mkdir -p "$fake"; touch "$FORGE_SHOW_DIR/watch-on"
+# No HOME: routing still prints.
+env -u HOME CLAUDE_PROJECT_DIR="$t/new" bash "$here/session-start.sh" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
+# The show watcher moved to jasonrr/show (its session.start handler starts it): a leftover watch-on file starts no node here.
+fake="$t/fakebin"; mkdir -p "$fake" "$t/show"; touch "$t/show/watch-on"
 printf '#!/bin/sh\necho "$@" >> "%s/node.log"\n' "$fake" > "$fake/node"; chmod +x "$fake/node"
 plain="$t/plain"; mkdir -p "$plain"
-[ -z "$(PATH="$fake:$PATH" CLAUDE_PROJECT_DIR="$plain" bash "$here/session-start.sh")" ]
-for _ in 1 2 3 4 5 6 7 8 9 10; do [ -f "$fake/node.log" ] && break; sleep 0.2; done
-grep -q 'show/show.mjs watch --ensure$' "$fake/node.log"
-rm "$FORGE_SHOW_DIR/watch-on"
+[ -z "$(FORGE_SHOW_DIR="$t/show" PATH="$fake:$PATH" CLAUDE_PROJECT_DIR="$plain" bash "$here/session-start.sh")" ]
+sleep 1
+[ ! -e "$fake/node.log" ]
 echo "session-start.test.sh: OK"
```

**Verify:** `bash hooks/session-start.test.sh && ! grep -q "show" hooks/session-start.sh`

## Task 3
**Link only forge-open in install-herdr-mod.sh, retire the old forge-show link, refuse --watch**

**Exists because:** `scripts/install-herdr-mod.sh` fails with "main.js missing" for `forge-show` once the mod folder is gone, `--watch` runs `show/show.mjs` (gone), and an existing machine keeps a dangling `forge-show` link in Herdr's mods folder.
**Model:** sonnet
**Files:** `scripts/install-herdr-mod.sh`, `scripts/install-herdr-mod.test.sh`.

Decisions not in the design: `--watch` exits 2 with one line naming https://github.com/jasonrr/show, before anything is made (a person who passes it expects a watcher, so a silent ignore would mislead). The script removes `<mods dir>/forge-show` only when it is a symlink whose text is this checkout's `herdr/mods/forge-show` (the script's `$root` or its main checkout `$stable`; the target no longer exists, so the text is compared, as the legacy `forge` link retirement does), and prints one line that names https://github.com/jasonrr/show. Any other `forge-show` entry (a link elsewhere, a real folder) is left alone. Test first: the `--watch` case, one test for each of the three `forge-show` cases (own link, foreign link, real folder), and the changed `ls -A` expectations (only `forge-open`).

```diff
diff --git a/scripts/install-herdr-mod.sh b/scripts/install-herdr-mod.sh
index 5183bb0..859cfc3 100755
--- a/scripts/install-herdr-mod.sh
+++ b/scripts/install-herdr-mod.sh
@@ -1,12 +1,12 @@
 #!/usr/bin/env bash
-# Point Herdr at forge-show and forge-open in this checkout and retire this checkout's old native Home link.
+# Point Herdr at forge-open in this checkout and retire this checkout's old native Home link.
 # Add the Forge keys (web Home in terminal-browser, through scripts/web-home.sh) and print how to hide the old docked block. Idempotent.
-# `--watch` also turns on the show watcher: show pages from other machines open in local windows.
+# The show tool and its `--watch` option moved to https://github.com/jasonrr/show.
 set -euo pipefail
-usage() { echo "usage: install-herdr-mod.sh [--watch] [--home-url <web Home address>]" >&2; exit 2; }
-watch= home_url= # none given: the address the keys hold now, else web Home on this machine (http://127.0.0.1:8801)
+usage() { echo "usage: install-herdr-mod.sh [--home-url <web Home address>]" >&2; exit 2; }
+home_url= # none given: the address the keys hold now, else web Home on this machine (http://127.0.0.1:8801)
 while [ $# -gt 0 ]; do
   case "$1" in
-    --watch) watch=1; shift ;;
+    --watch) echo "install-herdr-mod: --watch moved to https://github.com/jasonrr/show; run its install.sh --watch" >&2; exit 2 ;;
     --home-url) [ $# -ge 2 ] || usage; home_url="$2"; shift 2 ;;
     *) usage ;;
@@ -20,5 +20,5 @@
 fi
 app="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"
-for mod in forge-show forge-open; do
+for mod in forge-open; do
   src="$root/herdr/mods/$mod"
   [ ! -f "$stable/herdr/mods/$mod/main.js" ] || src="$stable/herdr/mods/$mod"
@@ -35,4 +35,16 @@
 done
 
+# The show tool moved to https://github.com/jasonrr/show. Retire this checkout's old forge-show link, and only that link:
+# a symlink whose text is this checkout's herdr/mods/forge-show. Its target is gone, so the text is compared, as for the
+# legacy forge link below. Any other forge-show entry is the person's.
+old_show="$app/mods/forge-show"
+if [ -L "$old_show" ]; then
+  old_target="$(readlink "$old_show")"; old_target="${old_target%/}"
+  if [ "$old_target" = "$root/herdr/mods/forge-show" ] || [ "$old_target" = "$stable/herdr/mods/forge-show" ]; then
+    rm "$old_show"
+    echo "install-herdr-mod: removed the old forge-show link; the show tool is now https://github.com/jasonrr/show (run its install.sh)"
+  fi
+fi
+
 # Compare physical parents and the literal leaf: it can be missing or itself a symlink.
 # The suffix keeps command substitution from stripping newlines in path names.
@@ -68,17 +80,4 @@
 fi
 
-# --watch: this machine shows other machines' show pages in local floating windows (show/show.mjs watch). Use it on
-# the machine you sit at, not on a box you reach over Herdr. To turn it off: rm ~/.cache/forge/show/watch-on; hc kill forge-show-watch
-if [ -n "$watch" ]; then
-  show_dir="${FORGE_SHOW_DIR:-$HOME/.cache/forge/show}"
-  mkdir -p "$show_dir" && touch "$show_dir/watch-on"
-  show_root="$root"
-  [ ! -f "$stable/show/show.mjs" ] || show_root="$stable"
-  if command -v node >/dev/null; then
-    echo "install-herdr-mod: show watcher $(node "$show_root/show/show.mjs" watch --ensure || echo 'not started; the next session start tries again')"
-  else
-    echo 'install-herdr-mod: show watcher on; node not found, so it starts at the next session start'
-  fi
-fi
 command -v node >/dev/null || { echo "install-herdr-mod: node not found; keys and the hide hint skipped" >&2; exit 0; }
 web_script="$root/scripts/web-home.sh"
diff --git a/scripts/install-herdr-mod.test.sh b/scripts/install-herdr-mod.test.sh
index e7230c8..aad9bcd 100644
--- a/scripts/install-herdr-mod.test.sh
+++ b/scripts/install-herdr-mod.test.sh
@@ -23,7 +23,7 @@
 # A linked checkout may be deleted after installation.
 repo="$tmp/repo"; wt="$tmp/worktree"; app="$tmp/stable-app"
-mkdir -p "$repo/scripts" "$repo/herdr/mods/forge-show" "$repo/herdr/mods/forge-open" "$app"
+mkdir -p "$repo/scripts" "$repo/herdr/mods/forge-open" "$app"
 cp "$here/install-herdr-mod.sh" "$repo/scripts/"
-touch "$repo/scripts/web-home.sh" "$repo/herdr/mods/forge-show/main.js" "$repo/herdr/mods/forge-open/main.js"
+touch "$repo/scripts/web-home.sh" "$repo/herdr/mods/forge-open/main.js"
 git -C "$repo" init -q
 git -C "$repo" add .
@@ -33,13 +33,38 @@
 HERDR_APP_HOME="$app" bash "$wt/scripts/install-herdr-mod.sh" >/dev/null
 git -C "$repo" worktree remove "$wt"
-for mod in forge-show forge-open; do [ -f "$app/mods/$mod/main.js" ] && [ "$(readlink "$app/mods/$mod")" = "$repo/herdr/mods/$mod" ] || fail "stable $mod"; done
+for mod in forge-open; do [ -f "$app/mods/$mod/main.js" ] && [ "$(readlink "$app/mods/$mod")" = "$repo/herdr/mods/$mod" ] || fail "stable $mod"; done
 node -e 'const fs=require("fs"); const a=JSON.parse(fs.readFileSync(process.argv[1])).global["cmd-shift-h"].args.argv; if(a[1]!==process.argv[2] || !fs.existsSync(a[1])) process.exit(1)' "$app/keys.json" "$repo/scripts/web-home.sh" || fail 'stable key'
 echo 'ok stable checkout paths'
 check new-home '{}' cmd-shift-h "$(web "$local_url" home)"
-[ "$(ls -A "$tmp/new-home/mods")" = $'forge-open\nforge-show' ] || fail 'fresh install must link only forge-show and forge-open'
-for mod in forge-show forge-open; do
+[ "$(ls -A "$tmp/new-home/mods")" = 'forge-open' ] || fail 'fresh install must link only forge-open'
+for mod in forge-open; do
   [ "$(readlink "$tmp/new-home/mods/$mod")" = "$stable/herdr/mods/$mod" ] || { echo "FAIL link $mod: $(readlink "$tmp/new-home/mods/$mod" 2>&1)" >&2; exit 1; }
 done
-echo "ok fresh forge-show and forge-open links"
+echo "ok fresh forge-open link"
+# --watch moved to jasonrr/show: the installer stops at once, names that repository and makes nothing.
+if out="$(HERDR_APP_HOME="$tmp/watch-app" bash "$here/install-herdr-mod.sh" --watch 2>&1)"; then fail "--watch: exit 0"; fi
+[[ "$out" = *https://github.com/jasonrr/show* ]] || fail "--watch names no repository: $out"
+[ ! -e "$tmp/watch-app" ] || fail "--watch made $tmp/watch-app"
+echo "ok watch moved"
+# The old forge-show link of this checkout is retired, and any other forge-show entry is left alone.
+for case_name in own-link foreign-link directory; do
+  app="$tmp/old-show-$case_name"; mkdir -p "$app/mods"
+  case "$case_name" in
+    own-link) ln -s "$stable/herdr/mods/forge-show" "$app/mods/forge-show" ;;
+    foreign-link) ln -s "$tmp/elsewhere/forge-show" "$app/mods/forge-show" ;;
+    directory) mkdir "$app/mods/forge-show"; touch "$app/mods/forge-show/custom" ;;
+  esac
+  out="$(HERDR_APP_HOME="$app" bash "$here/install-herdr-mod.sh" 2>&1)" || fail "$case_name: $out"
+  if [ "$case_name" = own-link ]; then
+    [ ! -e "$app/mods/forge-show" ] && [ ! -L "$app/mods/forge-show" ] || fail "own-link was not removed"
+    [[ "$out" = *'removed the old forge-show link'*https://github.com/jasonrr/show* ]] || fail "own-link: no message naming jasonrr/show: $out"
+  else
+    [[ "$out" != *'removed the old forge-show link'* ]] || fail "$case_name: reported a removal: $out"
+    [ -e "$app/mods/forge-show" ] || [ -L "$app/mods/forge-show" ] || fail "$case_name was removed"
+    [ "$case_name" = directory ] && { [ -f "$app/mods/forge-show/custom" ] || fail "directory content lost"; }
+    [ "$case_name" = foreign-link ] && { [ "$(readlink "$app/mods/forge-show")" = "$tmp/elsewhere/forge-show" ] || fail "foreign-link was changed"; }
+  fi
+  echo "ok old forge-show $case_name"
+done
 check new-start '{}' cmd-shift-n "$(web "$local_url" start)"
 check new-track '{}' cmd-shift-j "$(web "$local_url" track)"
@@ -68,8 +93,8 @@
 
 checkout="$tmp/checkout with spaces"
-mkdir -p "$checkout/scripts" "$checkout/herdr" "$tmp/source-mods/forge-show" "$tmp/source-mods/forge-open"
+mkdir -p "$checkout/scripts" "$checkout/herdr" "$tmp/source-mods/forge-open"
 ln -s "$tmp/source-mods" "$checkout/herdr/mods"
 cp "$here/install-herdr-mod.sh" "$checkout/scripts/"
-touch "$tmp/source-mods/forge-show/main.js" "$tmp/source-mods/forge-open/main.js"
+touch "$tmp/source-mods/forge-open/main.js"
 installer="$checkout/scripts/install-herdr-mod.sh"
 legacy="$checkout/herdr/mods/forge"
@@ -83,5 +108,5 @@
 cp "$tmp/layout.json" "$app/layouts/saved.json"
 out="$(HERDR_APP_HOME="$app" bash "$installer" 2>&1)" || fail "absolute upgrade: $out"
-[ "$(ls -A "$app/mods")" = $'forge-open\nforge-show' ] || fail 'absolute retirement left the owned link or a backup'
+[ "$(ls -A "$app/mods")" = 'forge-open' ] || fail 'absolute retirement left the owned link or a backup'
 [[ "$out" = *'layout saved.json still has the old docked Forge block'*'layout.hide'*'visible-old-block'* && "$out" != *hidden-old-block* ]] || fail "obsolete block hint: $out"
 cmp "$tmp/layout.json" "$app/layouts/saved.json"
@@ -90,5 +115,5 @@
 cp "$app/keys.json" "$tmp/upgraded-keys.json"
 HERDR_APP_HOME="$app" bash "$installer" >/dev/null
-[ "$(ls -A "$app/mods")" = $'forge-open\nforge-show' ] || fail 'rerun recreated legacy link'
+[ "$(ls -A "$app/mods")" = 'forge-open' ] || fail 'rerun recreated legacy link'
 cmp "$tmp/upgraded-keys.json" "$app/keys.json"
 cmp "$tmp/layout.json" "$app/layouts/saved.json"
@@ -103,6 +128,6 @@
 out="$(PATH="$tmp/no-node" HERDR_APP_HOME="$app" /bin/bash "$installer" 2>&1)" || fail "relative upgrade without Node: $out"
 [[ "$out" = *'node not found'* ]] || fail "expected no Node: $out"
-[ "$(ls -A "$tmp/actual/config/mods")" = $'forge-open\nforge-show' ] || fail 'relative retirement left the owned link or a backup under the alias'
-[ "$(readlink "$app/mods/forge-show")" = "$checkout/herdr/mods/forge-show" ] || fail 'forge-show not linked without Node'
+[ "$(ls -A "$tmp/actual/config/mods")" = 'forge-open' ] || fail 'relative retirement left the owned link or a backup under the alias'
+[ "$(readlink "$app/mods/forge-open")" = "$checkout/herdr/mods/forge-open" ] || fail 'forge-open not linked without Node'
 echo 'ok relative dangling upgrade under aliased mods without Node'
 
@@ -127,5 +152,5 @@
     [ ! -L "$dst" ] && [ -f "$dst/custom" ] || fail 'custom directory was changed'
   fi
-  [ "$(ls -A "$app/mods")" = $'forge\nforge-open\nforge-show' ] || fail "$case_name left a backup"
+  [ "$(ls -A "$app/mods")" = $'forge\nforge-open' ] || fail "$case_name left a backup"
   echo "ok preserved $case_name"
 done
```

**Verify:** `bash scripts/install-herdr-mod.test.sh`

## Task 4
**Keep the OpenMausBot pack: require --pack, and move its tests out of show/**

**Exists because:** `show/skill.test.mjs` is deleted with `show/`, and it is the only test of `scripts/install-openmausbot-skill.sh --pack` and of the `forge-muster` skill text; the script also links `openmausbot/forge-show`, which is gone.
**Model:** sonnet
**Files:** `scripts/install-openmausbot-skill.sh`, new `scripts/install-openmausbot-skill.test.mjs`.

Decisions not in the design: the script links nothing without `--pack` (exit 2 with a usage line) because `forge-show` was all that the no-flag call linked; the test file is `.test.mjs` (a straight move of the node tests that stay, named after its script as the other script tests are) and the CI "forge" job runs it (Task 8). The tests removed are the four that need the show skill (`forge-show` text, link, command run, `--into` drawing command). One test is new: no flag, no links. The file is complete as written below. Steps: create the test file first and run it (it fails on the no-flag test), then edit the script.

Script diff:

```diff
diff --git a/scripts/install-openmausbot-skill.sh b/scripts/install-openmausbot-skill.sh
index 2c79767..005d953 100755
--- a/scripts/install-openmausbot-skill.sh
+++ b/scripts/install-openmausbot-skill.sh
@@ -1,6 +1,6 @@
 #!/usr/bin/env bash
 # Link forge's OpenMausBot skills where a bot loads skills. Idempotent.
-#   (no flag)   forge-show only, into ~/.claude/skills, as before.
-#   --pack      also the coordinator pack: forge-muster and forge-coordinate.
+#   --pack      required: the coordinator pack, forge-muster and forge-coordinate, into ~/.claude/skills.
+#               (the drawing skill moved to https://github.com/jasonrr/show; its install.sh removes the old link.)
 #   --into DIR  link into DIR instead: a bot's working folder (.claude/skills, or .agents/skills for a Codex bot).
 #   Without --into the pack reaches every bot on this machine that reads ~/.claude/skills, and every Claude Code
@@ -19,4 +19,5 @@
   esac
 done
+[ "$pack" = 1 ] || { echo "usage: install-openmausbot-skill.sh --pack [--into <folder>]" >&2; exit 2; }
 [ -f "$root/.git" ] && echo "install-openmausbot-skill: warning: linking into a worktree; the link breaks when it is removed. Run it from the main checkout." >&2
 mkdir -p "$into"
@@ -35,8 +36,5 @@
 }
 
-link forge-show openmausbot/forge-show
-if [ "$pack" = 1 ]; then
-  link forge-muster openmausbot/forge-muster
-  link forge-coordinate engine/skills/coordinate
-  command -v muster >/dev/null 2>&1 || echo "install-openmausbot-skill: warning: muster is not on PATH; the pack's skills call it." >&2
-fi
+link forge-muster openmausbot/forge-muster
+link forge-coordinate engine/skills/coordinate
+command -v muster >/dev/null 2>&1 || echo "install-openmausbot-skill: warning: muster is not on PATH; the pack's skills call it." >&2
```

`scripts/install-openmausbot-skill.test.mjs` (whole file):

```js
import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, readlinkSync, readdirSync, lstatSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

// The tests of forge's OpenMausBot skill pack (scripts/install-openmausbot-skill.sh and openmausbot/forge-muster).
// They lived in show/skill.test.mjs until the show tool moved to jasonrr/show.
const ROOT = fileURLToPath(new URL('..', import.meta.url)).replace(/\/$/, '')
const INSTALL = join(ROOT, 'scripts/install-openmausbot-skill.sh')
// A home with a space in it: the commands a skill ships must survive one.
const made = []
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }) })
const scratch = () => { const d = mkdtempSync(join(tmpdir(), 'forge-skill-')); made.push(d); return d }
const home = () => { const h = join(scratch(), 'my home'); mkdirSync(h); return h }

test('without --pack the installer links nothing and says how to call it', () => {
  const HOME = home()
  const r = spawnSync('bash', [INSTALL], { encoding: 'utf8', env: { ...process.env, HOME } })
  assert.equal(r.status, 2)
  assert.match(r.stderr, /usage: install-openmausbot-skill\.sh --pack/)
  assert.ok(!existsSync(join(HOME, '.claude/skills')))
})

const pack = (HOME, ...args) => spawnSync('bash', [INSTALL, '--pack', ...args], { encoding: 'utf8', env: { ...process.env, HOME } })
const LINKS = { 'forge-coordinate': 'engine/skills/coordinate', 'forge-muster': 'openmausbot/forge-muster' }
const assertPack = (skills) => {
  assert.deepEqual(readdirSync(skills).sort(), Object.keys(LINKS))
  for (const [name, src] of Object.entries(LINKS)) {
    assert.equal(readlinkSync(join(skills, name)), join(ROOT, src))
    assert.ok(lstatSync(join(skills, name, 'SKILL.md')).isFile(), `${name}/SKILL.md must be a regular file`)
  }
}

test('--pack links the bot skill and coordinate under forge- names and stays idempotent', () => {
  const HOME = home()
  const first = pack(HOME)
  assert.equal(first.status, 0, first.stderr)
  assertPack(join(HOME, '.claude/skills'))
  const second = pack(HOME)
  assert.equal(second.status, 0, second.stderr)
})

test('--pack never replaces a skill it did not link', () => {
  const HOME = home()
  const skills = join(HOME, '.claude/skills')
  for (const name of ['coordinate', 'forge-coordinate']) {
    mkdirSync(join(skills, name), { recursive: true })
    writeFileSync(join(skills, name, 'keep.txt'), 'mine')
  }
  const r = pack(HOME)
  assert.equal(r.status, 0, r.stderr)
  assert.equal(readFileSync(join(skills, 'coordinate/keep.txt'), 'utf8'), 'mine')
  assert.equal(readlinkSync(join(skills, 'forge-coordinate')), join(ROOT, 'engine/skills/coordinate'))
  const backups = readdirSync(join(HOME, '.claude')).filter((n) => n.startsWith('forge-coordinate-skill.bak-'))
  assert.equal(backups.length, 1)
  assert.equal(readFileSync(join(HOME, '.claude', backups[0], 'keep.txt'), 'utf8'), 'mine')
})

test('--into links into the folder named', () => {
  const HOME = home()
  const into = join(HOME, 'bot one/.claude/skills')
  const r = pack(HOME, '--into', into)
  assert.equal(r.status, 0, r.stderr)
  assertPack(into)
  assert.ok(!existsSync(join(HOME, '.claude/skills')))
  assert.notEqual(pack(HOME, '--into').status, 0)
})

test('the bot skill states the answer rule, the wake and the run start', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /^---\nname: forge-muster\ndescription: .+\n---\n/)
  for (const words of ['their own request', 'muster status --json', 'muster decisions answer', 'forge-coordinate', '--role', 'every 5 minutes', '"Sandboxed", "sandboxed run"']) {
    assert.ok(skill.includes(words), `the bot skill lacks ${words}`)
  }
  for (const words of ['gh pr merge', 'forge-start', 'forge-plan', 'forge-debug', 'prompts/standards', 'muster wait']) {
    assert.ok(!skill.includes(words), `the bot skill must not say ${words}`)
  }
  assert.doesNotMatch(skill, /^WAKE$/m)
  assert.doesNotMatch(skill, /\b(supervised|walled|grade|ad[ -]hoc)\b/i)
  // The skill sends the bot to these two files beside it.
  for (const name of ['design.md', 'standard.md']) assert.ok(readFileSync(join(ROOT, 'engine/skills/coordinate', name), 'utf8'))
})

test('the bot skill keeps watching when a status command fails', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.ok(!skill.includes('missing or fails is a backend this machine does not use'))
  assert.match(skill, /failing, not unused/)
  assert.match(skill, /keep the schedule/)
  assert.match(skill, /Delete it only when `muster` has answered/)
})

test("the bot skill's watching rules win over coordinate's", () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /Where `forge-coordinate` and this skill differ, this skill wins/)
  assert.match(skill, /## Watching\n\n[^\n]*not its `Watch` section[^\n]*skipping a failing command[^\n]*not set up/)
})

test('the bot skill and the page keep the bot rules off other sessions', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /\ndescription: Only for an OpenMausBot bot\b/)
  assert.match(skill, /If you are not an OpenMausBot bot, ignore this skill/)
  const page = readFileSync(join(ROOT, 'docs/surfaces.md'), 'utf8')
  assert.match(page, /Without `--into`[^\n]*every Claude Code session[^\n]*`forge-muster`/)
})

test('the bot skill calls a run that is not locked in by that name', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  assert.match(skill, /## Watching\n[\s\S]*"locked_in": false[^\n]*"not locked in"[\s\S]*## Who may answer/)
})

test('the bot skill ties an answer to the request id the operator was shown', () => {
  const skill = readFileSync(join(ROOT, 'openmausbot/forge-muster/SKILL.md'), 'utf8')
  const rule = skill.split('## Who may answer')[1]
  assert.doesNotMatch(rule, /exactly one open request/)
  assert.match(rule, /\n- The line names the request's id, or it answers your own question card that names that id\./)
  assert.match(rule, /A line that names only a choice answers nothing/)
  assert.match(rule, /Never move an answer to another id/)
  assert.match(rule, /question card[^\n]*write the request's id and question in it/)
  assert.match(rule, /`already answered or ended` or `Not shown:`[^\n]*ask again/)
})
```

**Verify:** `node --test scripts/install-openmausbot-skill.test.mjs`

## Task 5
**Stop treating forge-show as a mod in install.py and forge update**

**Exists because:** `scripts/install.py` marks "Herdr mods" done only when `forge-show` is linked, and `scripts/forge_update.py` lists its paths and compares a `show` tree in the Codex payload; both fail or report wrongly once the folders are gone.
**Model:** sonnet
**Files:** `scripts/install.py` (`mods_check`), `scripts/forge_update.py` (`MOD_PATHS`, `changed_paths`, `CODEX_TREES`), `scripts/install.test.py`.

Test first: change the tests, then the code. The update tests used `forge-show` as "another mod linked here" to prove that this checkout owns the mods. The `checkout_mods` rule and the mod list (`MOD_PATHS`) stay as they are: the mod list is the existing structure, and removing the rule for a second mod is its own change, not part of this split. So `load_updater()` adds a stand-in second mod (`forge-other`) to `MOD_PATHS` and those tests use it; the rule stays tested. `changed_paths` reads every path of `MOD_PATHS` instead of two named entries. The check name is "Herdr mod: forge-open". A link to the old `forge-show` does not count. `scripts/install-herdr-mod.sh` retires the old link (Task 3).

```diff
diff --git a/scripts/forge_update.py b/scripts/forge_update.py
index 661fc0a..45fe679 100644
--- a/scripts/forge_update.py
+++ b/scripts/forge_update.py
@@ -318,5 +318,4 @@
 
 MOD_PATHS = {
-    "forge-show": ("herdr/mods/forge-show/", "show/"),
     "forge-open": ("herdr/mods/forge-open/",),
 }
@@ -353,5 +352,5 @@
     status, text = m.run(["git", "diff", "--name-only", "-z", "--no-ext-diff", "--no-textconv", "--no-renames",
                           before, after,
-                          "--", *HOME_PATHS, *MOD_PATHS["forge-show"], *MOD_PATHS["forge-open"], *MUSTER_PATHS], cwd=m.root)
+                          "--", *HOME_PATHS, *(path for paths in MOD_PATHS.values() for path in paths), *MUSTER_PATHS], cwd=m.root)
     return None if status else text.split("\0")
 
@@ -733,5 +732,5 @@
 REVISION_PREFIX = re.compile(r"[0-9a-fA-F]{7,40}")
 CACHE_SEGMENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,127}")
-CODEX_TREES = (".codex-plugin", "skills", "hooks", "multiplexers", "show")
+CODEX_TREES = (".codex-plugin", "skills", "hooks", "multiplexers")
 CODEX_SNAPSHOT_METADATA = ".codex-marketplace-install.json"
 OMP_CACHE_PREFIX = "forge___forge___"
diff --git a/scripts/install.py b/scripts/install.py
index 78a1a09..7596dd5 100755
--- a/scripts/install.py
+++ b/scripts/install.py
@@ -609,9 +609,9 @@
 
 def mods_check(m, a):
-    """Keep both current mods linked and retire only this checkout's legacy Home link."""
+    """Keep the current mod linked and retire only this checkout's legacy Home link."""
     mods = Path(m.env("HERDR_APP_HOME") or m.home / ".config/herdr-app") / "mods"
     src = m.root / "herdr/mods"
-    name = "Herdr mods: forge-show, forge-open"
-    there = all(m.readlink(mods / mod) == str(src / mod) for mod in ("forge-show", "forge-open"))
+    name = "Herdr mod: forge-open"
+    there = m.readlink(mods / "forge-open") == str(src / "forge-open")
     legacy = m.readlink(mods / "forge") if there else None
     if legacy:
diff --git a/scripts/install.test.py b/scripts/install.test.py
index 63d4ce9..3f5f2af 100644
--- a/scripts/install.test.py
+++ b/scripts/install.test.py
@@ -638,10 +638,12 @@
 
 @test
-def herdr_mods_check_requires_both_current_links():
+def herdr_mods_check_requires_the_current_link():
     check = find("herdr-mods").check
-    assert check(Fake(links=MODS), {}) == ("done", "Herdr mods: forge-show, forge-open")
+    assert check(Fake(links=MODS), {}) == ("done", "Herdr mod: forge-open")
     for link in MODS:
         assert check(Fake(links={**MODS, link: "/elsewhere/" + Path(link).name}), {})[0] == "missing"
         assert check(Fake(links={key: value for key, value in MODS.items() if key != link}), {})[0] == "missing"
+    # A link to the old forge-show mod does not count: that mod moved to jasonrr/show.
+    assert check(Fake(links={"/h/.config/herdr-app/mods/forge-show": "/repo/herdr/mods/forge-show"}), {})[0] == "missing"
 
 
@@ -654,5 +656,5 @@
         src, app = m.root / "herdr/mods", base / "app"
         (app / "mods").mkdir(parents=True)
-        for mod in ("forge-show", "forge-open"):
+        for mod in ("forge-open",):
             (src / mod).mkdir(parents=True)
             (app / "mods" / mod).symlink_to(src / mod)
@@ -694,9 +696,9 @@
 def herdr_mods_check_does_not_schedule_retirement_through_a_regular_file():
     with herdr_mods_scratch() as (_, m, src, mods):
-        main = src / "forge-show/main.js"
+        main = src / "forge-open/main.js"
         main.touch()
         (mods / "forge").symlink_to(main / "../../forge")
         state = find("herdr-mods").check(m, {})
-        assert state == ("done", "Herdr mods: forge-show, forge-open"), state
+        assert state == ("done", "Herdr mod: forge-open"), state
 
 
@@ -1038,5 +1040,5 @@
 PI_AUTH, PI_SETTINGS = "/h/.pi/agent/auth.json", "/h/.pi/agent/settings.json"
 PI_PLUGIN = '{"packages": ["git:github.com/jasonrr/forge"]}'
-MODS = {"/h/.config/herdr-app/mods/" + mod: "/repo/herdr/mods/" + mod for mod in ("forge-show", "forge-open")}
+MODS = {"/h/.config/herdr-app/mods/" + mod: "/repo/herdr/mods/" + mod for mod in ("forge-open",)}
 NO_SETTINGS = "muster: no settings file"
 ORCA_SERVICE = "/h/Library/LaunchAgents/com.stablyai.orca.serve.plist"
@@ -1286,4 +1288,6 @@
     updater = importlib.util.module_from_spec(spec)
     spec.loader.exec_module(updater)
+    # Forge ships one mod now. The rule for a second mod stays and is tested with this stand-in.
+    updater.MOD_PATHS["forge-other"] = ("herdr/mods/forge-other/",)
     return updater
 
@@ -1957,16 +1961,16 @@
     with checkout_install(u) as m:
         m.mods.mkdir(parents=True)
-        (m.mods / "forge-show").symlink_to(m.root / "herdr/mods/forge-show")
+        (m.mods / "forge-other").symlink_to(m.root / "herdr/mods/forge-other")
         (m.mods / "forge-open").symlink_to(m.root / "herdr/mods/forge-open")
         m.add_home()
         settings = m.plist.read_bytes()
-        m.diff = "home/model.js\0show/cli.mjs\0herdr/mods/forge-open/main.js\0"
+        m.diff = "home/model.js\0herdr/mods/forge-other/main.js\0herdr/mods/forge-open/main.js\0"
         ok, rows = integration_rows(u, m, state="updated")
-        assert ok and "updated: Herdr mod forge-show (linked to this checkout; source changed); reopen" in rows, rows
+        assert ok and "updated: Herdr mod forge-other (linked to this checkout; source changed); reopen" in rows, rows
         assert "updated: Herdr mod forge-open (linked to this checkout; source changed); reopen" in rows, rows
         assert "updated: Web Home (loaded; source changed)" in rows, rows
         assert "forge restart home" in rows, rows
         diff = next(call for call in m.calls if call[:2] == ("git", "diff"))
-        assert diff[diff.index("--") + 1:] == ("home/", "herdr/mods/forge-show/", "show/", "herdr/mods/forge-open/", "engine/"), diff
+        assert diff[diff.index("--") + 1:] == ("home/", "herdr/mods/forge-open/", "herdr/mods/forge-other/", "engine/"), diff
         assert "private-login" not in rows and m.plist.read_bytes() == settings and not m.share.exists()
         assert not any(call[:2] == ("launchctl", "kickstart") for call in m.calls)
@@ -1988,13 +1992,13 @@
         ok, rows = integration_rows(u, m)
         assert ok and all(f"not installed: {name}" in rows for name in
-                          ("Herdr mod forge-show", "Herdr mod forge-open", "Web Home", "muster")), rows
+                          ("Herdr mod forge-other", "Herdr mod forge-open", "Web Home", "muster")), rows
         assert "Herdr mod forge\n" not in rows, rows
         assert rows.count("run scripts/install-herdr-mod.sh from this checkout to link it") == 2, rows
         m.mods.mkdir(parents=True)
-        (m.mods / "forge-show").symlink_to(m.root / "herdr/mods/forge-show")
+        (m.mods / "forge-other").symlink_to(m.root / "herdr/mods/forge-other")
         m.add_home(Path("home/server.js"))  # A relative script is never ownership proof.
         for state in ("pending", "blocked"):
             _, rows = integration_rows(u, m, check=state == "pending", state=state)
-            assert f"{state}: Herdr mod forge-show (" in rows, rows
+            assert f"{state}: Herdr mod forge-other (" in rows, rows
             # A preview that cannot read the target revision does not guess from the old tree.
             assert ("pending: Herdr mod forge-open (not installed; a forge update links it if the new revision ships it)"
@@ -2010,10 +2014,10 @@
     u = load_updater()
     with checkout_install(u) as m:
-        for mod in ("forge-show", "forge-open"):
+        for mod in ("forge-other", "forge-open"):
             source = m.root / "herdr/mods" / mod
             source.mkdir(parents=True)
             (source / "main.js").write_text("// the mod\n")
         m.mods.mkdir(parents=True)
-        (m.mods / "forge-show").symlink_to(m.root / "herdr/mods/forge-show")
+        (m.mods / "forge-other").symlink_to(m.root / "herdr/mods/forge-other")
         m.add_home()
         for check in (False, True):
@@ -2053,10 +2057,10 @@
         # A mod linked elsewhere is not proof this checkout owns the mods: a missing one stays unlinked.
         (m.mods / "forge-open").unlink()
-        foreign = m.home / "elsewhere/herdr/mods/forge-show"
+        foreign = m.home / "elsewhere/herdr/mods/forge-other"
         foreign.mkdir(parents=True)
-        (m.mods / "forge-show").unlink()
-        (m.mods / "forge-show").symlink_to(foreign)
+        (m.mods / "forge-other").unlink()
+        (m.mods / "forge-other").symlink_to(foreign)
         _, rows = integration_rows(u, m, state="updated")
-        assert "manual: Herdr mod forge-show (" in rows, rows
+        assert "manual: Herdr mod forge-other (" in rows, rows
         assert "not installed: Herdr mod forge-open (run scripts/install-herdr-mod.sh" in rows, rows
 
@@ -2066,19 +2070,19 @@
     u = load_updater()
     with checkout_install(u) as m:
-        source = m.root / "herdr/mods/forge-show"
+        source = m.root / "herdr/mods/forge-other"
         source.mkdir(parents=True)
         m.mods.mkdir(parents=True)
-        link = m.mods / "forge-show"
+        link = m.mods / "forge-other"
         link.symlink_to(source)
-        assert u.mod_linked_here(m, m.mods, "forge-show")
+        assert u.mod_linked_here(m, m.mods, "forge-other")
         link.unlink()
         foreign = m.home / "foreign"
         foreign.mkdir()
         link.symlink_to(foreign)
-        assert not u.mod_linked_here(m, m.mods, "forge-show")
+        assert not u.mod_linked_here(m, m.mods, "forge-other")
         link.unlink()
-        assert not u.mod_linked_here(m, m.mods, "forge-show")
+        assert not u.mod_linked_here(m, m.mods, "forge-other")
         link.symlink_to(m.home / "missing")
-        assert not u.mod_linked_here(m, m.mods, "forge-show")
+        assert not u.mod_linked_here(m, m.mods, "forge-other")
 
 
@@ -2087,11 +2091,11 @@
     u = load_updater()
     with checkout_install(u) as m:
-        for name in ("forge-show", "forge-open"):
+        for name in ("forge-other", "forge-open"):
             source = m.root / "herdr/mods" / name
             source.mkdir(parents=True)
             (source / "main.js").touch()
         m.mods.mkdir(parents=True)
-        link = m.mods / "forge-show"
-        link.symlink_to(m.root / "herdr/mods/forge-show")
+        link = m.mods / "forge-other"
+        link.symlink_to(m.root / "herdr/mods/forge-other")
         original = u.mod_linked_here
         calls = []
@@ -2099,5 +2103,5 @@
         def repoint(machine, mods, name):
             calls.append(name)
-            if calls.count("forge-show") == 2:
+            if calls.count("forge-other") == 2:
                 link.unlink()
                 link.symlink_to(m.home / "elsewhere")
@@ -2116,5 +2120,5 @@
         physical_mods = m.home / "physical/config/mods"
         physical_source = m.root / "physical-source"
-        (physical_source / "forge-show").mkdir(parents=True)
+        (physical_source / "forge-other").mkdir(parents=True)
         physical_mods.mkdir(parents=True)
         m.mods.parent.mkdir()
@@ -2123,6 +2127,6 @@
         source.parent.mkdir()
         source.symlink_to(physical_source)
-        show = m.mods / "forge-show"
-        show.symlink_to(source / "forge-show")
+        show = m.mods / "forge-other"
+        show.symlink_to(source / "forge-other")
         show_target = os.readlink(show)
         legacy = m.mods / "forge"
@@ -2136,5 +2140,5 @@
                 new_calls = m.calls[call_count:]
                 assert new_calls == [("/test/uv", "tool", "dir")], (args, new_calls)
-                assert any(row.startswith("current: Herdr mod forge-show (") for row in rows), rows
+                assert any(row.startswith("current: Herdr mod forge-other (") for row in rows), rows
                 assert not any(row.startswith("current: Herdr mod forge (") for row in rows), rows
                 if advice is None:
@@ -2474,5 +2478,5 @@
 PI_SOURCE = "git:github.com/jasonrr/forge"
 PLUGIN_VERSION = "0.21.3"
-CODEX_PAYLOAD = (".codex-plugin", "skills", "hooks", "multiplexers", "show")
+CODEX_PAYLOAD = (".codex-plugin", "skills", "hooks", "multiplexers")
 
 
```

**Verify:** `python3 scripts/install.test.py`

## Task 6
**Offer "Install show" in install.py**

**Exists because:** The design asks the installer to offer show with the Herdr desktop app; without this part a person has to know the repository and its install step.
**Model:** sonnet
**Files:** `scripts/install.py`, `scripts/install.test.py`. Task 5 edits the same two files first.

Decisions not in the design. (a) install.py had no yes/no part inside a multiplexer pick (`optional=True` only lets a part end as "cannot"; tailnet is gated by the home question), so this adds ONE question, asked only when `herdr-core` is picked and placed last so existing answer orders are unchanged. `survey` defaults it to yes when `~/.local/share/show/install.sh` exists. (b) The part is `Part("show", "Install show", ...)`, in `PARTS` after `herdr-mods`, `needs=("herdr-core",)`, `optional=True`; its `when` uses `a.get("show")` so answer dicts built by hand in the tests need no change. (c) States, from how `work()` treats them: no folder is `missing`; a folder with no `.git` is `cannot` with the detail "manual: show (not a git clone; left alone)", and no pull and no `install.sh` run; a git clone is `old` with the detail "show, update" every time. There is no done state and no file that records a good end (that would be a second copy of state). So each installer run pulls and runs `install.sh` again, which is safe to repeat and is what `forge update` does; a failed or interrupted `install.sh` is run again by the next run. `work()` makes one change for this: an optional part whose check says `old` after its act is not a failure when the act returned true (`not (part.optional and state == "old")`); without it show would be listed as failed on every run. (d) The act clones `https://github.com/jasonrr/show` to `~/.local/share/show` or pulls it with `--ff-only`, then runs `bash <it>/install.sh` with the terminal handed over (`m.hand`) and the show folder as its working directory. The path is `m.home / ".local/share/show"`, so `class Machine` stays the one seam. The two tests whose answers include the multiplexer `herdr-core` get one more answer. Test first: add the six new tests (the failure-then-retry test runs `work()` twice: the first run fails and leaves `show`, the second ends well and leaves nothing), see them fail, then write the code.

```diff
diff --git a/scripts/install.py b/scripts/install.py
index 7596dd5..d0561be 100755
--- a/scripts/install.py
+++ b/scripts/install.py
@@ -24,4 +24,5 @@
 HERDR_MIN = (0, 9, 3)
 HC_MIN = (0, 1, 20)
+SHOW_URL = "https://github.com/jasonrr/show"
 
 
@@ -224,4 +225,5 @@
         "home": m.exists(m.home / "Library/LaunchAgents/com.forge.home.plist"),
         "sandboxed": bool(m.which("srt")),
+        "show": m.exists(show_dir(m) / "install.sh"),
     }
 
@@ -251,5 +253,5 @@
 
 def ask_answers(m, ask, found):
-    """The five questions, each starting from what is on the machine."""
+    """The questions, each starting from what is on the machine. The show question comes only with the Herdr desktop app."""
     agents = pick(ask, "Which agents will you use?", agent_labels(m), found["agents"])
     multiplexers = pick(ask, "Which multiplexers will you use?", labelled(MULTIPLEXERS, found["multiplexers"]),
@@ -263,5 +265,8 @@
     home = ask.confirm("Web Home, to see and drive work from a browser or phone?", found["home"])
     sandboxed = ask.confirm("Sandboxed runs (agents shut in, with no network)?", found["sandboxed"])
-    return {"agents": agents, "multiplexers": multiplexers, "starts": starts, "home": home, "sandboxed": sandboxed}
+    show = "herdr-core" in multiplexers and ask.confirm(
+        "Show, to draw charts and pages beside an agent in the Herdr desktop app?", found["show"])
+    return {"agents": agents, "multiplexers": multiplexers, "starts": starts, "home": home, "sandboxed": sandboxed,
+            "show": show}
 
 
@@ -301,5 +306,6 @@
         worked = part.act(m, a, ask)
         state, detail = part.check(m, a)
-        if not worked or state != "done":
+        # An optional part that is always "old" (show) ends well when its act did.
+        if not worked or (state != "done" and not (part.optional and state == "old")):
             out(part.title + " ... failed: " + detail)
             left.add(part.key)
@@ -624,4 +630,34 @@
 
 
+def show_dir(m):
+    """Where show is cloned. Show is its own repository (SHOW_URL); forge knows only this address and this folder."""
+    return m.home / ".local/share/show"
+
+
+def show_wanted(a):
+    """The show question was answered yes, and the Herdr desktop app is picked."""
+    return bool(a.get("show")) and "herdr-core" in a["multiplexers"]
+
+
+def show_check(m, a):
+    """No folder: missing. A folder that is not a git clone: cannot, and it is left alone. A clone: always "old", so each
+    run pulls and runs install.sh again (safe to repeat, and what forge update does): there is no done state."""
+    dest = show_dir(m)
+    if not m.exists(dest):
+        return "missing", "show"
+    if not m.exists(dest / ".git"):
+        return "cannot", "manual: show (not a git clone; left alone)"
+    return "old", "show, update"
+
+
+def show_act(m, a, ask):
+    """Clone show, or pull it when it is there, then run its install.sh in its folder."""
+    dest = show_dir(m)
+    if m.exists(dest) and not m.exists(dest / ".git"):
+        return False
+    step = ["git", "-C", str(dest), "pull", "--ff-only"] if m.exists(dest) else ["git", "clone", SHOW_URL, str(dest)]
+    return m.run(step, timeout=300)[0] == 0 and m.hand(["bash", str(dest / "install.sh")], cwd=str(dest)) == 0
+
+
 def present(name, there):
     """done or missing, with name as the detail."""
@@ -652,4 +688,5 @@
          lambda m, a, ask: m.run(["bash", str(m.root / "scripts/install-herdr-mod.sh")])[0] == 0,
          needs=("herdr-core",)),
+    Part("show", "Install show", show_wanted, show_check, show_act, needs=("herdr-core",), optional=True),
 ]
 
diff --git a/scripts/install.test.py b/scripts/install.test.py
index 3f5f2af..ca4297f 100644
--- a/scripts/install.test.py
+++ b/scripts/install.test.py
@@ -637,4 +637,94 @@
 
 
+SHOW_DIR, SHOW_GIT, SHOW_INSTALL = "/h/.local/share/show", "/h/.local/share/show/.git", "/h/.local/share/show/install.sh"
+SHOW_CLONE = {SHOW_DIR: "", SHOW_GIT: "", SHOW_INSTALL: ""}
+SHOW_ANSWERS = {"agents": ["claude"], "multiplexers": ["herdr-core"], "starts": "herdr-core", "home": False,
+                "sandboxed": False, "show": True}
+SHOW_MANUAL = "manual: show (not a git clone; left alone)"
+
+
+@test
+def show_question_comes_only_with_the_herdr_app():
+    found = install.survey(Fake())
+    ask = Script(["claude"], ["herdr-core"], False, False, True)
+    a = install.ask_answers(Fake(), ask, found)
+    assert a["show"] is True and ask.asked[-1].startswith("Show, to draw"), (a, ask.asked)
+    ask = Script(["claude"], ["tmux"], False, False)
+    a = install.ask_answers(Fake(), ask, found)
+    assert a["show"] is False and not any(q.startswith("Show") for q in ask.asked), (a, ask.asked)
+    assert install.survey(Fake(files={SHOW_INSTALL: ""}))["show"] is True
+    assert install.survey(Fake())["show"] is False
+
+
+@test
+def show_part_is_listed_only_when_asked_for_with_the_app():
+    core = dict(SHOW_ANSWERS, show=False)
+
+    def keys(a):
+        return [part.key for part, _, _ in install.listing(Fake(), a)]
+
+    assert "show" not in keys(core) and "show" not in keys({k: v for k, v in core.items() if k != "show"})
+    assert "show" in keys(SHOW_ANSWERS)
+    assert "show" not in keys(dict(SHOW_ANSWERS, multiplexers=["tmux"], starts="tmux"))
+
+
+@test
+def show_act_clones_then_runs_its_installer():
+    part = find("show")
+    m = Fake()
+    assert part.check(m, {}) == ("missing", "show")
+    m.ok(("git", "clone"))
+    m.effects[("git", "clone")] = lambda machine, argv: machine.files.update(SHOW_CLONE)
+    assert part.act(m, {}, Script()) is True
+    assert ("run", ("git", "clone", "https://github.com/jasonrr/show", SHOW_DIR)) in m.calls, m.calls
+    assert ("hand", ("bash", SHOW_INSTALL)) in m.calls, m.calls
+    assert part.check(m, {}) == ("old", "show, update")  # a clone is always run again: no done state
+    broken = Fake()  # git fails: its installer does not run
+    assert part.act(broken, {}, Script()) is False
+    assert not [call for call in broken.calls if call[0] == "hand"], broken.calls
+
+
+@test
+def show_act_pulls_a_clone_that_is_there():
+    part = find("show")
+    m = Fake(files=dict(SHOW_CLONE))
+    m.ok(("git", "-C"))
+    assert part.check(m, {}) == ("old", "show, update")
+    assert part.act(m, {}, Script()) is True
+    assert ("run", ("git", "-C", SHOW_DIR, "pull", "--ff-only")) in m.calls, m.calls
+    assert not [call for call in m.calls if call[:2] == ("run", ("git", "clone"))], m.calls
+    assert ("hand", ("bash", SHOW_INSTALL)) in m.calls, m.calls
+    assert part.check(m, {}) == ("old", "show, update")
+
+
+@test
+def show_runs_again_after_an_install_that_failed():
+    part = find("show")
+    m = Fake(files=dict(SHOW_CLONE))
+    m.ok(("git", "-C"))
+    m.effects[("bash", SHOW_INSTALL)] = lambda machine, argv: 1  # install.sh fails, or is interrupted
+    with parts(part):
+        left, out = printed(lambda: install.work(m, SHOW_ANSWERS, Script(), print))
+    assert left == {"show"} and "Install show ... failed" in out, (left, out)
+    m.effects[("bash", SHOW_INSTALL)] = lambda machine, argv: 0  # the next run runs it again, and it ends well
+    with parts(part):
+        left, out = printed(lambda: install.work(m, SHOW_ANSWERS, Script(), print))
+    assert left == set() and "Install show ... done" in out, (left, out)
+    assert [call for call in m.calls if call == ("hand", ("bash", SHOW_INSTALL))] == [("hand", ("bash", SHOW_INSTALL))] * 2
+
+
+@test
+def show_folder_that_is_not_a_clone_is_left_alone():
+    part = find("show")
+    m = Fake(files={SHOW_DIR: "", SHOW_INSTALL: ""})
+    assert part.check(m, {}) == ("cannot", SHOW_MANUAL)
+    with parts(part):
+        left, out = printed(lambda: install.work(m, SHOW_ANSWERS, Script(), print))
+    assert left == set() and SHOW_MANUAL in out, (left, out)  # optional: it does not fail the install
+    assert part.act(m, {}, Script()) is False
+    assert not [call for call in m.calls if call[0] in ("run", "hand")], m.calls
+    assert all(install.settled(row) for row in install.listing(m, SHOW_ANSWERS) if row[0].key == "show")
+
+
 @test
 def herdr_mods_check_requires_the_current_link():
@@ -1149,5 +1239,5 @@
 
 
-BARE_ANSWERS = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, True)
+BARE_ANSWERS = (["claude", "omp"], ["herdr-core", "orca"], "herdr-core", True, True, False)  # the last: no show
 
 
@@ -1219,5 +1309,5 @@
     home = [detail for part, state, detail in rows if part.key == "home" and state == "done"]
     assert home and home[0].endswith("opens agents on the relay)"), rows
-    ask = Script(["claude", "codex"], ["herdr-core"], True, False, True)
+    ask = Script(["claude", "codex"], ["herdr-core"], True, False, False, True)  # home, no Sandboxed, no show, go
     code, out = whole(m, ask)
     assert code == 0, out
```

**Verify:** `python3 scripts/install.test.py`

## Task 7
**Make forge update pull show and run its installer when it is a clone**

**Exists because:** Design: `forge update` pulls and installs show when that folder exists; without it a machine keeps old show code after every forge update.
**Model:** sonnet
**Files:** `scripts/forge_update.py`, `scripts/install.test.py`. Tasks 5 and 6 edit the same files first.

Decisions not in the design: it imports `show_dir` from `install` (the existing `from install import …` line), so the folder has one copy; `SHOW_URL` is not needed because an update never clones. It is silent when the folder is absent (no row, so the rows of every existing test are unchanged). A folder with no `.git` prints `manual: show (not a git clone; left alone)`, runs nothing and does not fail the update. `--check` prints `installed: show (forge update pulls it)` and runs nothing. Both steps run with the show folder as `cwd`. A failed step prints `failed: show (git pull exited N)` or `failed: show (install.sh exited N)` and makes the command exit 1; a failed pull skips the installer. `bash install.sh` runs through `m.run`, which has no terminal (stdin is closed, output is dropped), so show's `install.sh` must not ask a question when run with no terminal; this is a requirement on part 1. Test first.

```diff
diff --git a/scripts/forge_update.py b/scripts/forge_update.py
index 45fe679..99df036 100644
--- a/scripts/forge_update.py
+++ b/scripts/forge_update.py
@@ -19,5 +19,5 @@
 from install import AGENTS, CLAUDE_UPDATE, HC_MIN, HERDR_MIN, RELEASE_VERSION, SERVICE
 from install import Machine as InstallMachine
-from install import adapter_pins, herdr_app_installed, orca_bin, version
+from install import adapter_pins, herdr_app_installed, orca_bin, show_dir, version
 
 OFFICIAL_URL = "https://github.com/jasonrr/forge.git"
@@ -1810,4 +1810,24 @@
 
 
+def show_update(m, check, out):
+    """Update show when its folder exists: pull the clone and run its install.sh there. Show is its own repository (jasonrr/show)."""
+    path = show_dir(m)
+    if not m.exists(path):
+        return True
+    if not m.exists(path / ".git"):
+        out("manual: show (not a git clone; left alone)")
+        return True
+    if check:
+        out("installed: show (forge update pulls it)")
+        return True
+    for step, argv in (("git pull", ["git", "-C", str(path), "pull", "--ff-only"]), ("install.sh", ["bash", str(path / "install.sh")])):
+        status, _ = m.run(argv, timeout=300, cwd=path)
+        if status:
+            out(f"failed: show ({step} exited {status})")
+            return False
+    out("updated: show (pulled; its install.sh ran)")
+    return True
+
+
 def last_line(text):
     lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
@@ -1917,6 +1937,7 @@
         compatibility_ok = compatibility(m, check, out)
         relay_ok = relay_packages(m, check, result, out)
+        show_ok = show_update(m, check, out)
         return 0 if result[0] in ("current", "updated") and all((
-            integrations_ok, plugins_ok, compatibility_ok, relay_ok)) else 1
+            integrations_ok, plugins_ok, compatibility_ok, relay_ok, show_ok)) else 1
 
 
diff --git a/scripts/install.test.py b/scripts/install.test.py
index ca4297f..b3a8c2f 100644
--- a/scripts/install.test.py
+++ b/scripts/install.test.py
@@ -2156,4 +2156,37 @@
 
 
+@test
+def update_pulls_show_and_runs_its_installer_when_it_is_a_clone():
+    u = load_updater()
+    with checkout_install(u) as m:
+        rows = []
+        assert u.show_update(m, False, rows.append) is True and rows == [], rows  # no show folder: nothing said
+        folder = u.show_dir(m)  # the folder install.py names: there is one copy of it
+        folder.mkdir(parents=True)
+        ran, status = [], [0]
+
+        def run(argv, timeout=120, cwd=None):
+            ran.append((tuple(argv), cwd))
+            return (status.pop(0) if status else 0), ""
+
+        m.run = run
+        assert u.show_update(m, False, rows.append) is True and ran == [], (ran, rows)  # not a clone: left alone
+        assert rows == ["manual: show (not a git clone; left alone)"], rows
+        (folder / ".git").mkdir()
+        rows.clear()
+        assert u.show_update(m, True, rows.append) is True
+        assert ran == [] and rows == ["installed: show (forge update pulls it)"], (ran, rows)
+        rows.clear()
+        assert u.show_update(m, False, rows.append) is True
+        assert ran == [(("git", "-C", str(folder), "pull", "--ff-only"), folder),
+                       (("bash", str(folder / "install.sh")), folder)], ran
+        assert rows == ["updated: show (pulled; its install.sh ran)"], rows
+        ran.clear()
+        rows.clear()
+        status[:] = [1]  # a failed pull stops before the installer
+        assert u.show_update(m, False, rows.append) is False
+        assert ran == [(("git", "-C", str(folder), "pull", "--ff-only"), folder)] and rows == ["failed: show (git pull exited 1)"], (ran, rows)
+
+
 @test
 def update_mod_linked_here_reads_current_link():
```

**Verify:** `python3 scripts/install.test.py`

## Task 8
**Remove show from CI, the release checks and the ignore list**

**Exists because:** CI still runs `node --test show/*.test.mjs` (a job that would fail), and `scripts/publish.sh` runs `herdr-app check herdr/mods/forge-show`, a folder that is gone, so a release stops.
**Model:** sonnet
**Files:** `.github/workflows/ci.yml`, `scripts/publish.sh`, `scripts/publish.test.sh`, `.gitignore`, `hooks/glossary.test.sh`.

`hooks/glossary.test.sh` passes its `SCOPED` paths to `git grep`; a missing path is not an error (the rehearsal passed before and after), but the dead `show` entry is removed anyway. The `show` CI job goes; `hooks/inbox.test.mjs` moves to the `forge` job, and so does the new OpenMausBot test of Task 4. The `forge` job already runs `pi/extensions/*.test.mjs`, which keeps `track.test.mjs`. Test first: change `publish.test.sh` and see it fail.

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index a737cc7..2be1667 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -28,4 +28,5 @@
       - run: bash hooks/glossary.test.sh
       - run: node --test herdr/mods/forge-open/*.test.js
+      - run: node --test hooks/inbox.test.mjs
       - run: node --test home/*.test.js
       - run: node home/layout-check.mjs --require
@@ -38,20 +39,7 @@
       - run: bash scripts/install-home.test.sh
       - run: bash scripts/install-herdr-mod.test.sh
+      - run: node --test scripts/install-openmausbot-skill.test.mjs
       - run: bash scripts/web-home.test.sh
       - run: python3 scripts/install.test.py
-  show: # the slowest part of forge (about 45 s), so it has its own machine
-    runs-on: ubuntu-latest
-    timeout-minutes: 15
-    steps:
-      - uses: actions/checkout@v5
-      - uses: actions/setup-node@v5
-        with:
-          node-version: 24
-      - run: |
-          git config --global user.name ci
-          git config --global user.email ci@example.invalid
-          git config --global init.defaultBranch main
-      - run: node --test show/*.test.mjs
-      - run: node --test hooks/inbox.test.mjs
   engine:
     runs-on: ubuntu-latest
diff --git a/.gitignore b/.gitignore
index 701b89c..4b85725 100644
--- a/.gitignore
+++ b/.gitignore
@@ -3,7 +3,4 @@
 .claude/worktrees/
 .claude/dispatch-log.md
-herdr/mods/forge-show/jsconfig.json
-herdr/mods/forge-show/gpui-kit.d.ts
-herdr/mods/forge-show/herdr.d.ts
 herdr/mods/forge-open/jsconfig.json
 herdr/mods/forge-open/gpui-kit.d.ts
diff --git a/hooks/glossary.test.sh b/hooks/glossary.test.sh
index 47b36e6..a3fe532 100755
--- a/hooks/glossary.test.sh
+++ b/hooks/glossary.test.sh
@@ -34,5 +34,5 @@
 done
 # Words that are retired only under some paths: "<paths, separated by spaces>::<expression>".
-SCOPED=('engine docs/muster docs/surfaces.md docs/review-lenses.md herdr openmausbot scripts hooks pi show multiplexers skills/coordinate AGENTS.md::ledger'
+SCOPED=('engine docs/muster docs/surfaces.md docs/review-lenses.md herdr openmausbot scripts hooks pi multiplexers skills/coordinate AGENTS.md::ledger'
   'docs/muster skills/coordinate engine/skills engine/prompts engine/README.md engine/AGENTS.md AGENTS.md::^([^`]*`[^`]*`)*[^`]*(^|[^a-z_$"/.`-])cards?([^a-z_"/. -]|$| ([^f]|f[^i]|fi[^l]|fil[^e]))'
   'docs/muster skills/coordinate engine/skills engine/prompts engine/README.md engine/AGENTS.md AGENTS.md::^([^`]*`[^`]*`)*[^`]*(^|[^a-z_$"/.`-])backends?([^a-z_"/.-]|$)'
diff --git a/scripts/publish.sh b/scripts/publish.sh
index cbfa471..4b3c6a0 100755
--- a/scripts/publish.sh
+++ b/scripts/publish.sh
@@ -1,5 +1,5 @@
 #!/usr/bin/env bash
 # Release forge: move the production branch to main's newest commit, then refresh the local Claude Code, Codex and omp installs.
-# CI tested that commit (.github/workflows/ci.yml). The local Herdr checks cover forge-show and forge-open.
+# CI tested that commit (.github/workflows/ci.yml). The local Herdr check covers forge-open.
 # Usage: scripts/publish.sh
 set -euo pipefail
@@ -16,5 +16,5 @@
 
 bash scripts/ci-passed.sh "$sha"
-if command -v herdr-app >/dev/null; then herdr-app check herdr/mods/forge-show; herdr-app check herdr/mods/forge-open; else echo "publish: no herdr-app here; skipping the mod checks"; fi
+if command -v herdr-app >/dev/null; then herdr-app check herdr/mods/forge-open; else echo "publish: no herdr-app here; skipping the mod check"; fi
 
 git push -q origin "$sha:refs/heads/production" # never forced: GitHub refuses a move that is not a fast-forward
diff --git a/scripts/publish.test.sh b/scripts/publish.test.sh
index 8139d8c..fee9cca 100755
--- a/scripts/publish.test.sh
+++ b/scripts/publish.test.sh
@@ -24,5 +24,5 @@
 commit README; git push -q origin main
 publish; [ "$(prod)" = "$(git rev-parse HEAD)" ]
-diff -u <(printf '%s\n' 'check herdr/mods/forge-show' 'check herdr/mods/forge-open') "$t/herdr-app"
+diff -u <(printf '%s\n' 'check herdr/mods/forge-open') "$t/herdr-app"
 grep -qx 'plugin list -m forge' "$t/codex" # without -m, codex also reads its remote marketplaces over the network: minutes (2026-12-08)
 
```

**Verify:** `bash scripts/publish.test.sh && bash hooks/glossary.test.sh && ! grep -n "forge-show" scripts/publish.sh .gitignore && ! grep -nE "^  show:|show/" .github/workflows/ci.yml && grep -q "hooks/inbox.test.mjs" .github/workflows/ci.yml && grep -q "install-openmausbot-skill.test.mjs" .github/workflows/ci.yml`

## Task 9
**Update the documents**

**Exists because:** `AGENTS.md`, `engine/AGENTS.md`, `hooks/README.md`, `GLOSSARY.md`, `docs/surfaces.md`, `docs/review-lenses.md` and `docs/install.md` still describe files that are gone, and a reader (or `docs/surfaces.md`'s test) is sent to them.
**Model:** sonnet
**Files:** `AGENTS.md`, `engine/AGENTS.md`, `GLOSSARY.md`, `hooks/README.md`, `docs/review-lenses.md`, `docs/surfaces.md`, `docs/install.md`, and the eight decision files named below.

Writing rule: plain technical words, short sentences. `engine/AGENTS.md` line 51 gets the same wording as the new `AGENTS.md` (forge.js imports `inbox.js` only); that is the one change under `engine/`. `README.md` and `docs/muster/setup.md` name no show file (they name only `install-openmausbot-skill.sh --pack`, which still exists), so they do not change. `docs/learnings.md` is left whole: its show sections (forge-show, show-in-openmausbot, omp-show, show-pane-remote, show-local-window, show-render-test, show-pane-graphics-race, show-tool-edges) are rules for code that moved, and the new repository's author may want them; `AGENTS.md` allows deleting them later, and nothing here requires it. `scripts/renames/parked.sh` stays: it is a one-time rename of the retired word "park" that also rewrites muster task keys, and the show-record part only reads a folder that may not exist, so it is harmless and the `SKIP` list of the glossary test already excludes it. In `docs/review-lenses.md` the invariants line loses its two show clauses.

Document diff:

```diff
diff --git a/AGENTS.md b/AGENTS.md
index b179eda..a20667d 100644
--- a/AGENTS.md
+++ b/AGENTS.md
@@ -4,3 +4,3 @@
 
-Forge is skills, one hook, three pi extensions (routing, show and track), Web Home, a show tool and two Herdr mods (`forge-show` and `forge-open`), packaged for Claude Code (`.claude-plugin/`), Codex (`.codex-plugin/`, `.agents/plugins/`) and pi (`package.json`). No binary, no build step, no store.
+Forge is skills, one hook, two pi extensions (routing and track), Web Home and a Herdr mod (`forge-open`), packaged for Claude Code (`.claude-plugin/`), Codex (`.codex-plugin/`, `.agents/plugins/`) and pi (`package.json`). No binary, no build step, no store.
 
@@ -14,4 +14,4 @@
 - `hooks/routing.md` is the single copy of the routing block. `hooks/session-start.sh` (Claude) and `pi/extensions/routing.ts` (pi) both read it. `hooks/dev-loop.sh` is the one reader of the dev-loop file (`.claude/dev-loop.md`, falling back to `.claude/tally-dev-loop.md`) for the hook, `routing.ts`, the skills and Home: it prints main's copy, never the branch's own. A setting the human gives at launch wins (`--<name> <value>` after the forge command, or in words). The hook and `routing.ts` match the exact line `routing: on`, and after the block add one line naming the repository's mode when the file's `mode:` line is `auto` or `yolo` (`modeLine` in `pi/extensions/routing.ts`).
-- Test: `bash hooks/session-start.test.sh`; `bash hooks/track.test.sh`; `bash hooks/multiplexers.test.sh`; `bash hooks/glossary.test.sh`; `bash hooks/back-out.test.sh` (the skills' worktree back-out, proved in a scratch repo); `node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'`. Web Home, including the model, design kit, loader core and contract fixtures (`engine/tests/contract/`): `node --test home/*.test.js`. Its layout check: `node home/layout-check.mjs`. Forge Open: `node --test herdr/mods/forge-open/*.test.js`. Show tool: `node --test show/*.test.mjs`. Claude inbox reader: `node --test hooks/inbox.test.mjs`. pi/omp show extension: `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`. Shared files: `bash hooks/standards.test.sh`. Each `skills/*/standard.md` and `skills/*/review-standard.md`, and the three files of `skills/coordinate/`, is a copy of a file under `engine/` (`docs/decisions/2026-11-29-symlink-proof.md` says `copy`). Edit the source under `engine/`, then copy it again; this test fails until it is.
-- Engine rules are `engine/AGENTS.md` and apply to every change under `engine/`. Engine suite: `bash scripts/test-engine.sh [pytest arguments]` (a run that names no test file runs in parallel with `-n 6 --dist loadgroup`, so several agents can test at once; CI uses `-n auto` and runs the suite as six jobs, a sixth each (`--part <k>/6`, an option of `engine/tests/conftest.py`); a named file, and `-n 0`, run in one process: use that for `-s` or a debugger). Engine lint: `cd engine && uv run ruff check muster tests` (rules in `engine/pyproject.toml`; CI runs it). Lint-only commits are listed in `.git-blame-ignore-revs`; GitHub's blame skips them, and `git config blame.ignoreRevsFile .git-blame-ignore-revs` (once per clone) makes `git blame` skip them too. The suite runs pytest inside `engine/` (two tests read paths relative to that folder), with `engine/.venv` (made by `cd engine && uv sync`; the one a shut-in muster role has), and exits 1 when that has no pytest. Never run pytest from the repository root. The engine reads nothing outside `engine/`, so a branch whose `git diff --name-only origin/main...HEAD -- engine` is empty skips the engine suite in its full run (say so in the review); CI runs it on every pull request and push to `main` (`.github/workflows/ci.yml`; CI has no Hermes). Script tests: `bash scripts/test-engine.test.sh`, `bash scripts/publish.test.sh`, `bash scripts/install-herdr-mod.test.sh`, `bash scripts/web-home.test.sh`, `python3 scripts/install.test.py`. Install proof in scratch homes: `bash scripts/check-engine-install.sh`.
+- Test: `bash hooks/session-start.test.sh`; `bash hooks/track.test.sh`; `bash hooks/multiplexers.test.sh`; `bash hooks/glossary.test.sh`; `bash hooks/back-out.test.sh` (the skills' worktree back-out, proved in a scratch repo); `node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'`. Web Home, including the model, design kit, loader core and contract fixtures (`engine/tests/contract/`): `node --test home/*.test.js`. Its layout check: `node home/layout-check.mjs`. Forge Open: `node --test herdr/mods/forge-open/*.test.js`. OpenMausBot skill pack: `node --test scripts/install-openmausbot-skill.test.mjs`. Claude inbox reader: `node --test hooks/inbox.test.mjs`. pi/omp extensions: `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`. Shared files: `bash hooks/standards.test.sh`. Each `skills/*/standard.md` and `skills/*/review-standard.md`, and the three files of `skills/coordinate/`, is a copy of a file under `engine/` (`docs/decisions/2026-11-29-symlink-proof.md` says `copy`). Edit the source under `engine/`, then copy it again; this test fails until it is.
+- Engine rules are `engine/AGENTS.md` and apply to every change under `engine/`. Engine suite: `bash scripts/test-engine.sh [pytest arguments]` (a run that names no test file runs in parallel with `-n 6 --dist loadgroup`, so several agents can test at once; CI uses `-n auto` and runs the suite as six jobs, a sixth each (`--part <k>/6`, an option of `engine/tests/conftest.py`); a named file, and `-n 0`, run in one process: use that for `-s` or a debugger). Engine lint: `cd engine && uv run ruff check muster tests` (rules in `engine/pyproject.toml`; CI runs it). Lint-only commits are listed in `.git-blame-ignore-revs`; GitHub's blame skips them, and `git config blame.ignoreRevsFile .git-blame-ignore-revs` (once per clone) makes `git blame` skip them too. The suite runs pytest inside `engine/` (two tests read paths relative to that folder), with `engine/.venv` (made by `cd engine && uv sync`; the one a shut-in muster role has), and exits 1 when that has no pytest. Never run pytest from the repository root. The engine reads nothing outside `engine/`, so a branch whose `git diff --name-only origin/main...HEAD -- engine` is empty skips the engine suite in its full run (say so in the review); CI runs it on every pull request and push to `main` (`.github/workflows/ci.yml`; CI has no Hermes). Script tests: `bash scripts/test-engine.test.sh`, `bash scripts/publish.test.sh`, `bash scripts/install-herdr-mod.test.sh`, `node --test scripts/install-openmausbot-skill.test.mjs`, `bash scripts/web-home.test.sh`, `python3 scripts/install.test.py`. Install proof in scratch homes: `bash scripts/check-engine-install.sh`.
 - Sandboxed run states and moves have one table in `engine/muster/states.py`; names and ended-step semantics are in `GLOSSARY.md`. Conflict and deploy-debugger runs use the same check and real answer/crash walks (`bash scripts/test-engine.sh tests/test_state_walk.py`). The state check reports a persistent mismatch through `told` and the `differs` problem; it stops no work. Record it publishes only selected engine check facts through the existing issue helpers and journals; diagnosis, commands and scripts stay local. Dismiss it posts nothing. A Not live fallback saves the selected publication facts on its request before any post. A stored owner records its completed disposition in the state journal before acknowledging the release; a Full access or gone owner completes the request directly. #389 waits for its required two weeks of use without a false alarm. Full access stays outside the stored-state kernel, as chosen in `docs/decisions/2026-12-10-one-stored-run-state.md`; do not add its retry/recovery lifecycle by analogy.
@@ -20,3 +20,3 @@
 - `engine/` is edited here like any other folder. Its history came in through `git subtree`, and the old repository `jasonrr/hermes-muster` is archived.
-- Show tool: before a change under `show/`, to `hooks/show.js`, `hooks/forge.js`, `pi/extensions/show.ts`, `herdr/mods/forge-show`, `openmausbot/`, `scripts/install-openmausbot-skill.sh` or the `--watch` part of `scripts/install-herdr-mod.sh`, read `show/AGENTS.md`. Test: `node --test show/*.test.mjs` (not `show/`: Node 22 reads that as a file).
+- Show: the show tool (charts and pages beside an agent in the Herdr desktop app) is its own repository, `jasonrr/show` (design `docs/decisions/2026-12-21-split-show.md`), and no forge file holds its code. Forge knows only its address and its folder, `~/.local/share/show`: `scripts/install.py` has the optional part `show` (offered with the Herdr desktop app) that clones or pulls it and runs its `install.sh`, and `forge update` (`show_update` in `scripts/forge_update.py`) does the same when the folder exists. Forge does not detect show at run time; without it an agent has no show tool and answers in text.
 - Web Home: before a change under `home/` or to `scripts/install-home.sh`, read `home/AGENTS.md` (its loader, model, actions, design tokens, server and adapter; the lock, release code and always-on service).
@@ -26,3 +26,3 @@
 
-- Agent inbox: no running agent takes typed terminal input from forge or muster (Codex takes messages through its own app-server, below). A message, a send-back, a Stop and, on every multiplexer but tmux, the first prompt of a session the engine starts (tmux passes it as the start argument) go as one command file into the session's inbox folder (`IN`), and the answer comes back as a file in its outbox (`OUT`). The wire, the operations and the live proof are `engine/tests/contract/inbox/README.md` and `engine/tests/contract/messaging/README.md` (headings "pi and omp inbox" and, for the removed socket, "Claude inbox on macOS"). Claude's reader is the hooks module `engine/muster/claude_inbox/hooks/inbox.js` and its byte-equal copy `hooks/inbox.js` (`bash hooks/standards.test.sh`; forge's copy opens only when `hooks/track.sh` or the tool `forge_return_address` asks). Claude Code loads one hooks module per plugin, so `hooks/claude-hooks.json` names only `./forge.js` (`hooks/forge.js`), which imports `show.js` and `inbox.js` and registers `session.start` and `prompt.compose` once, calling both. Two readers for pi and omp, one behaviour each, held equal by `pi/extensions/track.test.mjs`: `pi/extensions/track.ts` (a Full access session started by forge) and `engine/muster/pi_events.ts` (a session the engine starts, plain or in a role). Two senders: `engine/muster/agent_inbox.py` and `multiplexers/harness.py` (neither imports the other). A claude, pi or omp session with no terminal UI that was started outside the engine has no inbox. A role's `IN` is read-only to the agent and outside its writes; its `OUT` is in the role's cache and carries no authority. In Full access the origin is a label and no wall: a process of the same user can write any inbox, as it can type into any pane. `INBOX_LIVE=1 bash scripts/test-engine.sh tests/test_agent_inbox_live.py -n 0` runs the live proof, wall attacks included. No code of forge or muster types into an agent's terminal except Orca's start lines, which the design's "What still types" lists; `bash hooks/multiplexers.test.sh` fails on a typed command in a multiplexer file or the coordinate skill, and on herdr every forge start is `multiplexers/harness.py herdr-start`.
+- Agent inbox: no running agent takes typed terminal input from forge or muster (Codex takes messages through its own app-server, below). A message, a send-back, a Stop and, on every multiplexer but tmux, the first prompt of a session the engine starts (tmux passes it as the start argument) go as one command file into the session's inbox folder (`IN`), and the answer comes back as a file in its outbox (`OUT`). The wire, the operations and the live proof are `engine/tests/contract/inbox/README.md` and `engine/tests/contract/messaging/README.md` (headings "pi and omp inbox" and, for the removed socket, "Claude inbox on macOS"). Claude's reader is the hooks module `engine/muster/claude_inbox/hooks/inbox.js` and its byte-equal copy `hooks/inbox.js` (`bash hooks/standards.test.sh`; forge's copy opens only when `hooks/track.sh` or the tool `forge_return_address` asks). Claude Code loads one hooks module per plugin, so `hooks/claude-hooks.json` names only `./forge.js` (`hooks/forge.js`), which imports `inbox.js` and registers `session.start` and `prompt.compose` once. Two readers for pi and omp, one behaviour each, held equal by `pi/extensions/track.test.mjs`: `pi/extensions/track.ts` (a Full access session started by forge) and `engine/muster/pi_events.ts` (a session the engine starts, plain or in a role). Two senders: `engine/muster/agent_inbox.py` and `multiplexers/harness.py` (neither imports the other). A claude, pi or omp session with no terminal UI that was started outside the engine has no inbox. A role's `IN` is read-only to the agent and outside its writes; its `OUT` is in the role's cache and carries no authority. In Full access the origin is a label and no wall: a process of the same user can write any inbox, as it can type into any pane. `INBOX_LIVE=1 bash scripts/test-engine.sh tests/test_agent_inbox_live.py -n 0` runs the live proof, wall attacks included. No code of forge or muster types into an agent's terminal except Orca's start lines, which the design's "What still types" lists; `bash hooks/multiplexers.test.sh` fails on a typed command in a multiplexer file or the coordinate skill, and on herdr every forge start is `multiplexers/harness.py herdr-start`.
 
@@ -34,3 +34,3 @@
 
-`scripts/publish.sh` (no argument) does the whole release from a clean `main` that matches `origin/main`: its checks (CI passed on that commit and the `forge-show` and `forge-open` mod checks), then the push of that commit to `production`, then the plugin updates for Claude Code, Codex and omp. The push is never forced, so `production` only moves forward to a commit of `main`, and only this script and Home's Release now move it. Afterwards run `/reload-plugins`, or restart. On each push to `production`, `.github/workflows/release.yml` checks that CI passed on that commit: that is the deploy run muster follows after Release now. Release now looks at CI before it moves `production`: a tap on a commit whose CI run failed, was cancelled or still runs moves nothing, and the next Release request says why, with a link to a failed run. Run a failed or cancelled run again on GitHub, and tap again when it passed. In `scripts/publish.sh` and in that deploy run, when GitHub cancelled the CI run (a job ran past its `timeout-minutes`), `scripts/ci-passed.sh` prints the job and step that were cut off and runs CI on the commit once more; a second cancel, or a run with a failed job, still stops the release.
+`scripts/publish.sh` (no argument) does the whole release from a clean `main` that matches `origin/main`: its checks (CI passed on that commit and the `forge-open` mod check), then the push of that commit to `production`, then the plugin updates for Claude Code, Codex and omp. The push is never forced, so `production` only moves forward to a commit of `main`, and only this script and Home's Release now move it. Afterwards run `/reload-plugins`, or restart. On each push to `production`, `.github/workflows/release.yml` checks that CI passed on that commit: that is the deploy run muster follows after Release now. Release now looks at CI before it moves `production`: a tap on a commit whose CI run failed, was cancelled or still runs moves nothing, and the next Release request says why, with a link to a failed run. Run a failed or cancelled run again on GitHub, and tap again when it passed. In `scripts/publish.sh` and in that deploy run, when GitHub cancelled the CI run (a job ran past its `timeout-minutes`), `scripts/ci-passed.sh` prints the job and step that were cut off and runs CI on the commit once more; a second cancel, or a run with a failed job, still stops the release.
 
diff --git a/GLOSSARY.md b/GLOSSARY.md
index 95153a6..1a8b49b 100644
--- a/GLOSSARY.md
+++ b/GLOSSARY.md
@@ -252,10 +252 @@
 The state of a release that reached the installs.
-
-### Show
-
-**Page**:
-A drawing that the show tool puts beside a session.
-
-**Hidden page**:
-A page that is not shown where it was made, because a window on another machine shows it.
-_Avoid_: parked page
diff --git a/docs/install.md b/docs/install.md
index 05af9b7..65c2775 100644
--- a/docs/install.md
+++ b/docs/install.md
@@ -15,3 +15,4 @@
 - whether you want web Home;
-- whether you want Sandboxed runs.
+- whether you want Sandboxed runs;
+- when you pick the Herdr desktop app, whether you want [show](#show-optional).
 
@@ -128,3 +129,3 @@
 
-It links forge's Herdr mods and adds three keys, which open web Home in `terminal-browser`:
+It links forge's Herdr mod and adds three keys, which open web Home in `terminal-browser`:
 
@@ -140,3 +141,3 @@
 
-Install the mods on the machine where you use Herdr. `forge-open` is a 1 px strip at the bottom of the window. It lets **Open agent** in web Home show that agent in this window, also when web Home runs on another machine.
+Install the mod on the machine where you use Herdr. `forge-open` is a 1 px strip at the bottom of the window. It lets **Open agent** in web Home show that agent in this window, also when web Home runs on another machine.
 
@@ -146,5 +147,5 @@
 
-    bash scripts/install-openmausbot-skill.sh
+    bash scripts/install-openmausbot-skill.sh --pack
 
-It links skills for a bot into `~/.claude/skills`. Use `--pack` to give the bot the skills that start and watch runs.
+It links the skills that start and watch runs into `~/.claude/skills`.
 
@@ -152,3 +153,3 @@
 |---|---|
-| `--pack` | Links `forge-muster` and `forge-coordinate`, the skills to start and watch runs. |
+| `--pack` | Required. Links `forge-muster` and `forge-coordinate`, the skills to start and watch runs. |
 | `--into <folder>` | Links into this folder instead, for one bot. |
@@ -157,2 +158,6 @@
 
+## Show (optional)
+
+Show draws charts, tables and pages beside an agent in the Herdr desktop app. It is a separate repository, [jasonrr/show](https://github.com/jasonrr/show), and forge works without it. `bash scripts/install.sh` offers it when you pick the Herdr desktop app. It clones the repository to `~/.local/share/show` and runs its `install.sh`. `forge update` pulls that folder and runs `install.sh` again. The repository's README says how to use it.
+
 ## Engine
diff --git a/docs/review-lenses.md b/docs/review-lenses.md
index a027668..37be0e5 100644
--- a/docs/review-lenses.md
+++ b/docs/review-lenses.md
@@ -2,3 +2,3 @@
 
-One file for the whole repository. "Forge side" is `skills/`, `hooks/`, `pi/`, `herdr/`, `show/` and `scripts/`. "Engine" is `engine/` (muster), whose rules are `engine/AGENTS.md`. A branch review runs the first three lenses in this order and names the rest as not run.
+One file for the whole repository. "Forge side" is `skills/`, `hooks/`, `pi/`, `herdr/` and `scripts/`. "Engine" is `engine/` (muster), whose rules are `engine/AGENTS.md`. A branch review runs the first three lenses in this order and names the rest as not run.
 
@@ -6,3 +6,3 @@
 - correctness: Forge side: every skill step runs as written in macOS bash/zsh, and every hc/herdr/herdr-app/orca/gh flag matches its --help. Engine: attack logic, edge cases, restart/replay and race paths. p1 = a dispatch, build, review, cleanup or publish step that fails or does the wrong thing, or wrong engine behavior a real run hits.
-- invariants: Forge side: hooks/routing.md is the only copy of the block; session-start.sh, routing.ts, the skills (not coordinate, a copy of the engine's) and Home read the dev-loop file only through hooks/dev-loop.sh (main's copy; exact `routing: on`); the hook does nothing without opt-in (the routing hook; the show module is separate, owner-approved on 2026-11-21, and acts only when `HC_TERMINAL_ID` is set); skills name no multiplexer command; `multiplexers/README.md` Detect checks $HC_TERMINAL_ID, then HERDR_ENV, then $ORCA_TERMINAL_HANDLE, then none; never clean up on blocked/failed, never --force or -D; a release only fast-forwards `production` to a commit of `main`, and .claude-plugin/plugin.json has no version; `hooks/show.js` imports nothing and asks before a view that carries a `command` runs; `herdr-app mod.open forge-show` is called under an owner-held lock, with at most one retry only after an ack timeout. Engine: the engine/AGENTS.md contract: Claude Code hooks and settings, the multiplexer's own commands (herdr, orca, hc), gh and the stdlib before own code; no stated requirement cut; muster keeps its records in files, and `muster/redact.py` is its own secret redaction. p1 = breaking any of these.
+- invariants: Forge side: hooks/routing.md is the only copy of the block; session-start.sh, routing.ts, the skills (not coordinate, a copy of the engine's) and Home read the dev-loop file only through hooks/dev-loop.sh (main's copy; exact `routing: on`); the hook does nothing without opt-in; skills name no multiplexer command; `multiplexers/README.md` Detect checks $HC_TERMINAL_ID, then HERDR_ENV, then $ORCA_TERMINAL_HANDLE, then none; never clean up on blocked/failed, never --force or -D; a release only fast-forwards `production` to a commit of `main`, and .claude-plugin/plugin.json has no version. Engine: the engine/AGENTS.md contract: Claude Code hooks and settings, the multiplexer's own commands (herdr, orca, hc), gh and the stdlib before own code; no stated requirement cut; muster keeps its records in files, and `muster/redact.py` is its own secret redaction. p1 = breaking any of these.
 - channel-safety: decisions (Home, web Home, `muster decisions`) and cleanup: only the person answers a request, never an agent pane, agent/human text escaped where it is shown, a tap never acts on another version, a restart or a replay makes no new request, merge re-checks PR ownership, cleanup preserves work in a verified bundle before removal. p1 = something other than the person can answer, lost work, or a duplicate request.
diff --git a/docs/surfaces.md b/docs/surfaces.md
index ebb72ad..b93c6f9 100644
--- a/docs/surfaces.md
+++ b/docs/surfaces.md
@@ -221,3 +221,3 @@
 
-A bot gets the skill pack: `forge-muster` (its rules for starting runs, watching and answering), `forge-coordinate` (`engine/skills/coordinate`) and `forge-show`. Bots call `muster` and never build, so they get none of forge's loop skills. Every link name starts with `forge-`, so a person's own `coordinate` skill is never replaced.
+A bot gets the skill pack: `forge-muster` (its rules for starting runs, watching and answering), `forge-coordinate` (`engine/skills/coordinate`). Bots call `muster` and never build, so they get none of forge's loop skills. Every link name starts with `forge-`, so a person's own `coordinate` skill is never replaced.
 
@@ -230,2 +230,2 @@
 
-Without `--into`, the pack reaches every bot on this machine that reads `~/.claude/skills`, and every Claude Code session there, which gets `forge-show` and `forge-muster` (its description and first line tell a session that is not a bot to ignore it) and `forge-coordinate` (beside `forge:coordinate` where Claude Code has the forge plugin). `--into` installs it for one bot. On a machine with a bot that anyone but the operator can write to, use `--into` for the operator-only bots only.
+Without `--into`, the pack reaches every bot on this machine that reads `~/.claude/skills`, and every Claude Code session there, which gets `forge-muster` (its description and first line tell a session that is not a bot to ignore it) and `forge-coordinate` (beside `forge:coordinate` where Claude Code has the forge plugin). `--into` installs it for one bot. On a machine with a bot that anyone but the operator can write to, use `--into` for the operator-only bots only.
diff --git a/engine/AGENTS.md b/engine/AGENTS.md
index f9c5192..718678a 100644
--- a/engine/AGENTS.md
+++ b/engine/AGENTS.md
@@ -50,3 +50,3 @@
 - **Scope.** claude, pi and omp by a file inbox; codex by its own app-server, which `codex.start` starts in the pane's one start line, through `muster/codex_server.py`. A server whose screen ended is no inbox (`agent_inbox.served`), and `stopping.close_session` ends it. A Codex started by hand gets a message by `codex queue` and nothing else, refused with why. Home's Approve of a Codex goes to its server by the exact command; engine and Home starts still run Codex with approval off. Every caller sends through `agent_inbox.deliver`.
-- **Claude's reader is one hooks module with a copy.** The source is `muster/claude_inbox/hooks/inbox.js`; `hooks/inbox.js` is a byte-equal copy for the forge plugin, held by `bash hooks/standards.test.sh` (edit the source, then copy). Claude Code loads one hooks module per plugin, so `hooks/claude-hooks.json` names only `./forge.js` (`hooks/forge.js`), which imports `show.js` and `inbox.js` and registers `session.start` and `prompt.compose` once, calling both.
+- **Claude's reader is one hooks module with a copy.** The source is `muster/claude_inbox/hooks/inbox.js`; `hooks/inbox.js` is a byte-equal copy for the forge plugin, held by `bash hooks/standards.test.sh` (edit the source, then copy). Claude Code loads one hooks module per plugin, so `hooks/claude-hooks.json` names only `./forge.js` (`hooks/forge.js`), which imports `inbox.js` and registers `session.start` and `prompt.compose` once.
 - **Engine mode and forge mode.** The file is in engine mode when `$.plugin.root` ends with `/claude_inbox`: its folders are `MUSTER_INBOX` and `MUSTER_OUTBOX`, it opens at `session.start` (with either unset it opens nothing) and registers no tool. In forge mode the inbox is `<CLAUDE_PLUGIN_DATA>/inbox/<pid>` with the folders `in` and `out`, whatever `MUSTER_INBOX` holds, so a Claude that has both copies has two readers on two inboxes.
diff --git a/hooks/README.md b/hooks/README.md
index 003647a..ea7e2dc 100644
--- a/hooks/README.md
+++ b/hooks/README.md
@@ -23,3 +23,3 @@
 | `hooks/claude-hooks.json` | Read by Claude Code only (`.claude-plugin/plugin.json` names it). | Loads `forge.js` as the plugin's hooks module and runs `track.sh` on PostToolUseFailure. It is separate because Codex refuses a hooks file with keys other than `description` and `hooks`. |
-| `hooks/session-start.sh` | SessionStart of Claude Code and Codex. | Prints the routing block as session context when the dev-loop file says `routing: on`, with one line naming the mode when it is `auto` or `yolo`. Starts the show watcher on a machine that opted in. |
+| `hooks/session-start.sh` | SessionStart of Claude Code and Codex. | Prints the routing block as session context when the dev-loop file says `routing: on`, with one line naming the mode when it is `auto` or `yolo`. |
 | `hooks/dev-loop.sh` | Called by `session-start.sh`, `track.sh`, `pi/extensions/routing.ts`, the skills and web Home. | Prints the dev-loop file as the main branch has it, or nothing. |
@@ -27,10 +27,8 @@
 | `hooks/track.sh` | Each event in `hooks.json`, and PostToolUseFailure. `track.ts` calls it for pi and omp. | Reports the event to `muster track` and `muster hook`. See below. |
-| `hooks/forge.js` | Claude Code loads it from `claude-hooks.json`. | The one hooks module of the plugin. Registers `session.start` and `prompt.compose` once and calls `show.js` and `inbox.js`. |
-| `hooks/show.js` | Called by `forge.js`. | Part of the show tool: see [show/README.md](../show/README.md). |
+| `hooks/forge.js` | Claude Code loads it from `claude-hooks.json`. | The one hooks module of the plugin. Registers `session.start` and `prompt.compose` once and calls `inbox.js`. |
 | `hooks/inbox.js` | Called by `forge.js`. | Reads command files from the session's inbox folder and writes answers to its outbox folder. It opens when `<CLAUDE_PLUGIN_DATA>/inbox/<pid>/in` exists, which `track.sh` or the tool `forge_return_address` makes. A copy of `engine/muster/claude_inbox/hooks/inbox.js`. |
 | `pi/extensions/routing.ts` | pi and omp, before each agent turn. | Adds the routing block to the system prompt when the dev-loop file says `routing: on`, with the same mode line. |
-| `pi/extensions/show.ts` | pi and omp, at load. | Part of the show tool: see [show/README.md](../show/README.md). |
 | `pi/extensions/track.ts` | pi and omp, at their events. | Reports them through `track.sh`, holds permission requests for web Home's answer, and reads the inbox. Registers the tool `forge_return_address`, and in pi `forge_ask`. In pi it refuses an `ask_user` call with one question and choices, and names `forge_ask` in its reason. |
 
-`package.json` lists the three extensions, and pi and omp load them from that list.
+`package.json` lists the two extensions, and pi and omp load them from that list.
 
@@ -51,3 +49,2 @@
 node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs
-node --test show/*.test.mjs
 node --experimental-strip-types --input-type=module -e 'await import(new URL("pi/extensions/routing.ts", "file://" + process.cwd() + "/"))'
```

Decision files: for each of the eight files below, insert the line and one blank line after line 2 (line 2 is blank in all eight files). The inserted line for the first seven is `> Moved (2026-12-21): the show tool is now jasonrr/show.` The files are `docs/decisions/2026-11-21-forge-show.md`, `2026-11-23-show-in-openmausbot.md`, `2026-11-28-omp-show.md`, `2026-11-28-show-host-signal.md`, `2026-11-29-show-local-window.md`, `2026-12-11-show-choice-test-fails-on-a-slow-machine.md` and `2026-12-17-show-tool-edges.md` (each one's subject is the show tool; read the title to confirm). For `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` the inserted line is `> Superseded in part (2026-12-21): the show tool is no longer forge code (jasonrr/show); its typed pick, issue #839, moved with it.` The result for the first file begins:

```text
# Forge show: charts beside the session without cockpit

> Moved (2026-12-21): the show tool is now jasonrr/show.

Issue: #51. Date: 2026-11-21. Approved by the owner on 2026-11-21.
```

**Verify:** `! grep -nE "forge-show|show/|show\.js|show\.ts" AGENTS.md engine/AGENTS.md hooks/README.md docs/surfaces.md docs/review-lenses.md docs/install.md GLOSSARY.md && grep -q "## Show (optional)" docs/install.md && grep -q "Moved (2026-12-21)" docs/decisions/2026-12-17-show-tool-edges.md && grep -q "Superseded in part (2026-12-21)" docs/decisions/2026-12-20-agent-inbox-no-typed-input.md && node --test scripts/install-openmausbot-skill.test.mjs && bash hooks/glossary.test.sh`

## Not in this plan

- The new repository `jasonrr/show` (part 1 of the design), its `install.sh`, its CI and its README. This plan needs that `install.sh` to take no input when it has no terminal (Task 7) and to remove the old `forge-show` skill link and watcher (Task 3 removes only the Herdr mod link).
- The transfer of issue #839 to `jasonrr/show`.
- The live install of show on this machine, and the live check that a second plugin's hooks module can register a tool and `session.start` beside forge's (the design's open question).
- The forge release (`production`). It waits until show is installed on each machine that uses it.
- Merging this pull request. The build agent stops with it marked ready.
