# Plan: one reader for the dev-loop file

**Goal:** The hooks, the skills and Home all read the dev-loop file through one script, and the human can override any setting at launch. Closes #237, #192, #224.

**Design:** `docs/decisions/2026-12-03-one-dev-loop-reader.md`

**Branch:** `feat/one-dev-loop-reader`

**Whole-feature verify:** `bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh && node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`

The dev-loop file is `.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md` when only that exists. It holds lines `<name>: <value>` and a `## Lenses` section.

Followed: `docs/learnings.md` (read a permission from main; retarget `contract.test.js` pins in the task that moves skill text; a rejected remote `exec` means "could not run"), `docs/decisions/2026-12-01-decide-together.md`. Nothing under `engine/` changes, nor do the files copied from it (`skills/*/standard.md`, `skills/*/review-standard.md`, `skills/coordinate/*`).

## Task 1
**One script, run by the session hook and the pi extension**

**Exists because:** each reader searches for the file itself, so they disagree about which copy counts.

**Model:** sonnet

**Files:** `hooks/level.sh` → `hooks/dev-loop.sh` (`git mv`), `hooks/session-start.sh`, `pi/extensions/routing.ts`, `hooks/session-start.test.sh`.

**Interfaces:** gives `bash hooks/dev-loop.sh`: run in a folder, it prints the whole text of the dev-loop file that counts there, without carriage returns, or nothing, and exits 0. It must work when its text is run as `bash -c "$text"` (task 3 sends it to other machines). The skills still name `level.sh` until task 2.

**Steps:**

1. In `hooks/session-start.test.sh`, change `lv` to `lv() { (cd "$1" && bash "$here/dev-loop.sh" | sed -n 's/^decide: //p'); }` and change its comment's `level.sh` if it names one. After the `.Claude` case (the line that ends `# macOS opens .Claude as .claude`), add:

```bash
# A link on main that stays inside the repository is followed (issue 224); CRLF reads as LF everywhere (issue 192).
k="$t/link"; git init -q -b main "$k"; mkdir "$k/.claude" "$k/shared"; printf 'routing: on\r\ndecide: auto\r\n' > "$k/shared/d.md"
ln -s ../shared/d.md "$k/.claude/dev-loop.md"; $g -C "$k" add -f .; $g -C "$k" commit -qm a
[ "$(lv "$k")" = auto ]
run "$k" | jq -e '.hookSpecificOutput.additionalContext | test("level is auto[.]")' >/dev/null
# Every setting is main's: a branch can switch routing neither on nor off, and a linked worktree gets the main checkout's untracked file.
w="$t/wt"; git init -q -b main "$w"; $g -C "$w" commit -q --allow-empty -m a; mkdir "$w/.claude"; printf 'routing: on\n' > "$w/.claude/dev-loop.md"
git -C "$w" worktree add -q -b side "$t/side"
run "$t/side" | jq -e '.hookSpecificOutput.additionalContext | test("<dev-loop>")' >/dev/null
# Home sends the script's text to another machine.
[ "$(cd "$k" && bash -c "$(cat "$here/dev-loop.sh")" | sed -n 's/^decide: //p')" = auto ]
# A remote nothing was fetched from yet: the local main still decides.
git -C "$k" remote add origin /nowhere; [ "$(lv "$k")" = auto ]
# A submodule's git folder is elsewhere: its own untracked file still counts.
sm="$t/super"; git init -q -b main "$sm"; $g -C "$sm" -c protocol.file.allow=always submodule --quiet add "$w" sub; mkdir -p "$sm/sub/.claude"; printf 'decide: auto\n' > "$sm/sub/.claude/dev-loop.md"
[ "$(lv "$sm/sub")" = auto ]
```

2. Replace the `node --experimental-strip-types` block's body so it uses the new exports (the shell arguments after it stay):

```js
const { devLoop, routingOn, levelLine } = await import(process.argv[1]);
const at = (d) => devLoop(`${process.argv[2]}/${d}`);
if (levelLine(at("own")) !== "") throw new Error("routing.ts takes the branch level");
const lv = ["auto", "yolo", "bad", "new"].map((d) => levelLine(at(d)));
if (lv.join("|") !== "This repository\x27s level is auto.|This repository\x27s level is yolo.||") throw new Error(`routing.ts level line disagrees with hook: ${lv}`);
const got = ["new", "old", "off", "none", "locked", "gitrepo/a/b", "nested/sub", "nested", "blocked", "blk2/s", "sp /a"].map((d) => routingOn(at(d)));
if (got.join() !== "true,true,false,false,false,true,true,false,false,true,true") throw new Error(`routing.ts disagrees with hook: ${got}`);
```

3. Run the test and see it fail. Then `git mv hooks/level.sh hooks/dev-loop.sh` and give it this content:

```bash
#!/usr/bin/env bash
# Prints the dev-loop file (.claude/dev-loop.md, else the older .claude/tally-dev-loop.md) as this repository's main branch
# has it, or nothing. Never the branch's own copy: a branch under review must not raise its own level (issue 191). It is the
# one tracked on main, else the main checkout's untracked one; this folder's, then the repository's. The session hook,
# routing.ts, the skills and Home all run this and take the lines they need. Home sends this text to other machines, so it
# must not use $0 or any file beside it.
set -uo pipefail
names=".claude/dev-loop.md .claude/tally-dev-loop.md"
text() { tr -d '\r'; } # a CRLF file reads the same for every caller
if ! common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then # no repository, so no branch
  for f in $names; do [ -f "$f" ] && { text 2>/dev/null < "$f"; exit 0; }; done
  exit 0
fi
root="$(dirname "$common")"
# Not a linked worktree: git knows the folder itself (a submodule's git folder is elsewhere).
[ "$(git rev-parse --path-format=absolute --git-dir)" = "$common" ] && root="$(git rev-parse --show-toplevel 2>/dev/null || echo "$root")"
refs="remotes/origin/main remotes/origin/HEAD remotes/origin/master"
[ -n "$(git for-each-ref --count=1 refs/remotes)" ] || refs="$refs heads/main heads/master" # once anything is fetched, a local main can be any branch
for ref in $refs; do
  base="$(git rev-parse -q --verify "refs/$ref" 2>/dev/null)" && break
done
tracked() { git -C "$root" ls-files --error-unmatch -- ":(icase)$1" >/dev/null 2>&1; } # macOS opens .Claude as .claude
for dir in "$(git rev-parse --show-prefix)" ""; do
  for n in $names; do
    f="$dir$n"
    if [ -n "$base" ]; then
      blob="$(git cat-file --follow-symlinks --batch-check='%(objecttype) %(objectname)' <<< "$base:$f" 2>/dev/null)"
      case "$blob" in "blob "*) git cat-file blob "${blob#blob }" | text; exit 0 ;; esac
    fi
    tracked "$f" && continue                                              # tracked, but not on main
    [ -L "$root/$dir.claude" ] && tracked "$dir.claude" && continue       # the same, through a tracked link
    [ -f "$root/$f" ] && { text 2>/dev/null < "$root/$f"; exit 0; }
  done
done
exit 0
```

4. Give `hooks/session-start.sh` this content. It finds no file itself:

```bash
#!/usr/bin/env bash
# SessionStart hook for the forge plugin (Claude Code and Codex). Emits the dev-loop
# routing block ONLY when this repo opted in via .claude/dev-loop.md (or the older
# .claude/tally-dev-loop.md) containing `routing: on` — the file /forge:setup
# writes. Silent everywhere else (it may start the show watcher where that was opted in; see below): consent lives in the repo, not the install.
set -euo pipefail

here="$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")"
# Claude Code sets CLAUDE_PROJECT_DIR; Codex runs plugin hooks in the session's cwd, which may be a subdirectory.
start="${CLAUDE_PROJECT_DIR:-$PWD}"
# The one reader of the dev-loop file (docs/decisions/2026-12-03-one-dev-loop-reader.md).
settings="$(cd "$start" 2>/dev/null && bash "$here/dev-loop.sh" || true)"
# The show watcher (show/show.mjs watch) shows other machines' show pages in local windows. Only on the machine that
# opted in (scripts/install-herdr-mod.sh --watch); detached with every fd closed, so it never holds up or adds output.
show_mjs="$here/../show/show.mjs"
# node from the PATH show.js uses (Homebrew, ~/.local/bin), appended so an inherited PATH still wins.
p="$PATH:${HOME:-}/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if [ -f "${FORGE_SHOW_DIR:-${HOME:-}/.cache/forge/show}/watch-on" ] && PATH="$p" command -v node >/dev/null 2>&1; then
  ( PATH="$p" node "$show_mjs" watch --ensure </dev/null >/dev/null 2>&1 & )
fi
grep -q '^routing: on$' <<< "$settings" || exit 0

# routing.md is the single copy of the block; JSON-escape it for additionalContext.
ctx="$(awk '{ gsub(/\r/, ""); gsub(/\\/, "\\\\"); gsub(/"/, "\\\""); gsub(/\t/, "\\t"); printf "%s\\n", $0 }' "$here/routing.md")"
# The repo's level (docs/decisions/2026-12-01-decide-together.md): one line after the block, only for auto or yolo.
level="$(grep -m1 '^decide: ' <<< "$settings" || true)"
case "$level" in "decide: auto"|"decide: yolo") ctx="${ctx}This repository's level is ${level#decide: }.\\n" ;; esac
printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$ctx"
```

5. In `pi/extensions/routing.ts`, remove (with their comments) `devLoopText`, `routingEnabled`, `levelLine`, `isFile`, `gitToplevel` and the imports nothing uses any more (`statSync`, `join`). Rename the `LEVEL` constant to `SCRIPT` and point it at `../../hooks/dev-loop.sh`. Add:

```ts
// The dev-loop file's text as hooks/dev-loop.sh prints it, the one reader the hook and the skills use too; "" when there is none.
// ponytail: one script run per turn (~50 ms); cache per cwd if it ever shows up in profiles.
export function devLoop(cwd: string): string {
  try {
    return execFileSync("bash", [SCRIPT], { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 5000 });
  } catch {
    return "";
  }
}

export const routingOn = (text: string): boolean => text.split("\n").includes("routing: on");

// The line the hook adds after the block, only for auto or yolo; "" otherwise.
export function levelLine(text: string): string {
  const level = text.split("\n").find((l) => l.startsWith("decide: "))?.slice("decide: ".length);
  return level === "auto" || level === "yolo" ? `This repository's level is ${level}.` : "";
}
```

   In the `before_agent_start` handler, replace the `routingEnabled` line with `const text = devLoop(ctx.cwd);` and `if (!routingOn(text)) return;`, and call `levelLine(text)`.

6. Run the Verify command until it passes.

**Verify:** `bash hooks/session-start.test.sh`

## Task 2
**The skills read every setting through the script, and launch settings win**

**Exists because:** the skills search for the file in three more ways, two of them copy it, and only `decide:` can be overridden at launch.

**Model:** sonnet

**Files:** `skills/{start,brainstorm,plan,debug,build,review-branch,setup}/SKILL.md`, `hooks/routing.md`, `herdr/mods/forge/contract.test.js`, `AGENTS.md`, `README.md`, `docs/review-lenses.md`, `docs/learnings.md`.

**Interfaces:** takes `hooks/dev-loop.sh` from task 1 (run in a folder, it prints the dev-loop file's whole text as main has it, or nothing). Gives task 3 the flag `--build-with together`, which the skills read as the answer Full access.

**Steps.** Change the pins in `contract.test.js` first, see them fail, then change the text. "The order" is this exact text:

> The level is the `decide` setting. A setting (`decide`, `build-with`, `builder-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the first line `<name>: <value>` that `bash ../../hooks/dev-loop.sh` prints (the path is relative to the directory this SKILL.md is in; run it from inside the repository), which is the dev-loop file on main, never this branch's own. A level that is anything else, or nothing, is `ask`.

1. **contract.test.js.** In the Handing off test, replace the pins `"grep '^build-with:'"`, `"../../hooks/level.sh"` and `"a line \`decide: <level>\` in your brief"` with `"the answer the \`build-with\` setting names"`, `"../../hooks/dev-loop.sh"` and `"a line \`<name>: <value>\` in your brief"`. In the decide-together test, set `order` to the order; the `routing` assertion becomes `routing.includes(order.slice(order.indexOf("A setting ("), order.indexOf("the first line")) + "the line `<name>: <value>` of the dev-loop file on main (`.claude/dev-loop.md`), never this branch's own, whose level the line after this block names. A level that is anything else, or nothing, is `ask`.")`. Set `MODELS` to the new model sentence in step 5. The pin at the Dispatch brief (the `.split(…).length, 2` assertion) takes the new `decide: <level>` phrase of step 5, up to `you were given)`. Replace the whole test "agent-models: plan reads builder settings from one worktree-first file" with one that keeps its `prompt`, `dispatch` and `adapter` assertions and checks that plan holds the command in step 5, before `MODELS`, and no `find_model_config`. Then remove the imports only that test used (check each of `mkdtempSync`, `mkdirSync`, `readdirSync`, `rmSync`, `writeFileSync`, `spawnSync`, `tmpdir`, `join`). Add:

```js
test("one reader: no skill searches for the dev-loop file itself, and none copies it", () => {
  for (const name of ["start", "brainstorm", "plan", "debug", "build", "review-branch"]) {
    assert.doesNotMatch(skill(name), /level\.sh|for f in dev-loop\.md|for name in dev-loop\.md|grep '\^build-with:'` in/, name);
    assert.doesNotMatch(skill(name), /\$[0-9]/, `${name}: Claude Code replaces $1 in skill text with an argument`);
  }
});
```

2. **The order.** In the six skills, replace the text from `The level is the first of these:` to `Anything else, or nothing, is \`ask\`.` with the order. In the Handing off section, which must stay identical in start, brainstorm, plan and debug:
   - Replace the paragraph that starts `List first, with` with: "List first, with `(default)` after its name, the answer the `build-with` setting names: `handed-off` names **Sandboxed**. Anything else, or nothing, names **Full access**."
   - After the sentence "Ask nothing when you were started with `--hand-off`: the human already chose **Sandboxed**." add: "Ask nothing when the human gave `build-with` for this work, in words, as a flag or in the brief: that is their answer, `together` for **Full access** and `handed-off` for **Sandboxed**."
3. **hooks/routing.md.** Replace the text from `The dev-loop file (` to the first `Anything else, or nothing, is \`ask\`.` with this (the rest of the line stays):

> It is the `decide` setting. A setting (`decide`, `build-with`, `builder-model`, a `<kind>-models` or `routing`) is the first of these: what the human said in this conversation; `--<name> <value>` after the arguments of the forge skill you were started with for this work (/forge:start, or /forge:plan from Home's draft row); a line `<name>: <value>` in your brief, which counts as the human's words; the line `<name>: <value>` of the dev-loop file on main (`.claude/dev-loop.md`), never this branch's own, whose level the line after this block names. A level that is anything else, or nothing, is `ask`. When the human says `routing: off`, ignore this block for this session.

4. **start.** The first sentence of `## Flags` becomes: "What you were given may end with flags: `--decide ask|auto|yolo`, `--hand-off` and `--agent <kind>`, and `--<name> <value>` for any other setting of the dev-loop file, such as `--build-with together` or `--builder-model sonnet`." In the `--decide` bullet, after "the brief always carries the line `decide: <level>`, `ask` too", add "and a line `<name>: <value>` for each other setting the human gave".
5. **plan.** Replace the whole ```bash block under **Read builder settings.** with `bash ../../hooks/dev-loop.sh | grep -E '^(builder-model|codex-models|pi-models|omp-models): '` in a ```bash block, and add after it: "The path is relative to the directory this SKILL.md is in; run it from inside the repository. No `builder-model:` line means `opus`. A value the human gave for this work replaces the printed one." In the Dispatch bullet the brief's line becomes: "the line `decide: <level>` (always, `decide: ask` too: main's dev-loop file must not win over the level you were given), a line `<name>: <value>` for each other setting the human gave". In plan, build and review-branch, the sentence that starts `In Codex, pi or omp, a model word` becomes exactly:

> In Codex, pi or omp, a model word (`haiku`, `sonnet`, `opus` or `fable`) means the model that the dev-loop file's `<kind>-models:` line gives that word, with `<kind>` = `codex`, `pi` or `omp`: `bash ../../hooks/dev-loop.sh | grep -m1 '^<kind>-models:'` (the path is relative to the directory this SKILL.md is in) prints that line, and after the colon it holds words `<word>=<model>` separated by spaces. When the line or the word is missing, pass no model, as before.

6. **Lenses.** In plan, "else the `## Lenses` section of the dev-loop file (`.claude/dev-loop.md`, or the older `.claude/tally-dev-loop.md` when only that exists)", and in build's **Review** step "else the `## Lenses` section of the dev-loop file", both become "else the `## Lenses` section that `bash ../../hooks/dev-loop.sh` (the path is relative to the directory this SKILL.md is in) prints". In build, delete the paragraph `**Then seed the dev-loop config.**`. In review-branch, replace the paragraph `**Seed the dev-loop config first.**` with: "**The repository's lenses.** `standard.md` picks lenses from `docs/review-lenses.md`, else from the dev-loop file. Read that second one as `bash ../../hooks/dev-loop.sh` (the path is relative to the directory this SKILL.md is in) prints it: a worktree may have no copy."
7. **debug.** "or the dev-loop file says `build-with: handed-off`" becomes "or the `build-with` setting is `handed-off`".
8. **setup.** "`.claude/dev-loop.md` at the repo root" in the opening paragraph becomes "`.claude/dev-loop.md` in the main checkout (`dirname "$(git rev-parse --path-format=absolute --git-common-dir)"`), never a linked worktree's, which nothing reads". In section 3b, "read it with `grep '^build-with:'`" becomes "read it through `hooks/dev-loop.sh`". At the end of the **Commit** bullet add: "A committed file counts once it is on main: until then it sets nothing."
9. **Docs.** In `AGENTS.md`, the `hooks/routing.md` bullet says: `hooks/dev-loop.sh` is the one reader of the dev-loop file for the hook, `routing.ts`, the skills and Home; it prints main's copy, never the branch's own; a setting the human gives at launch wins. Remove what that replaces. In the Home bullet, the Full access sentence ("makes a worktree and opens an agent tab there with …") now opens `/forge:start <issue or brief> --decide <level> --build-with together`. In `README.md`, after the sentence on a committed `.claude/dev-loop.md` in **New machine**, add: "Settings come from the file on main. To override one for a session, add a flag such as `--decide ask` or `--builder-model sonnet` after the forge command, or say it." In `docs/review-lenses.md`, "session-start.sh and routing.ts resolve config the same way (…)" becomes "session-start.sh, routing.ts, the skills and Home read the dev-loop file only through hooks/dev-loop.sh (main's copy; exact `routing: on`)". In `docs/learnings.md`, add at the end a section `## one-dev-loop-reader (2026-12-03)` with one bullet: Claude Code replaces `$1` in skill text with a skill argument, so plan's shell function ran `dir=--decide` → put no positional parameter in a skill's shell block.

`grep -rn 'level\.sh' skills hooks pi herdr AGENTS.md README.md docs/review-lenses.md` finds only the pattern in `contract.test.js` at the end.

**Verify:** `node --test herdr/mods/forge/contract.test.js && bash hooks/multiplexers.test.sh && bash hooks/standards.test.sh`

## Task 3
**Home reads the file through the script, and passes Full access on**

**Exists because:** Home preselects a level from the checkout it shows, which can differ from main's, and a Full access pick is lost in a repository with `build-with: handed-off`.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.

**Interfaces:** takes `hooks/dev-loop.sh` (task 1): its text runs as `bash -c "$text"` in a repository and prints the dev-loop file. Takes the flag `--build-with together` (task 2), which the skills read as Full access. Follows the `exec` pattern of `loadMuster` in `main.js`.

**Steps:**

1. In `model.test.js`, the two `startArgs` expectations without an agent gain the ending ` --build-with together` (`#184 --decide auto --build-with together`, and the brief's last line `--decide ask --build-with together`); the ones with an agent stay. In "Start dialog: no file fields…" add `assert.doesNotMatch(main, /tally-dev-loop/);` and `assert.match(main, /hooks\/dev-loop\.sh/);`. See them fail.
2. In `model.js` `startArgs`: `const flags = \`--decide ${level}${agent ? \` --hand-off --agent ${agent}\` : " --build-with together"}\`;` and correct its comment.
3. In `main.js`, the draft row's `args` (the line with `skip authoring and go straight to the hand-off`) ends `${level ? \` --decide ${level} --build-with together\` : ""}`.
4. Replace `loadBuildWith` and its comment:

```js
  // The answers a repo preselects, read once per repo through hooks/dev-loop.sh, the one reader of the dev-loop file. Its text is read here and run
  // where the repo is, so a connected machine needs no forge. It cannot run: nothing is preselected (Full access, Ask).
  async loadBuildWith(root, on, cx) {
    const key = `${on ?? ""}:${root}`; if (this.bwFor === key) return; this.bwFor = key; this.buildWith = null; this.decide = null;
    const script = await exec("cat", [`${appHome()}/mods/forge/../../../hooks/dev-loop.sh`]).catch(() => null); // mods/forge is a link into the forge checkout
    const r = script?.code === 0 ? await exec("bash", ["-c", script.stdout], { cwd: root, on, timeout: 20000 }).catch(() => null) : null;
    if (this.bwFor !== key) return; // another repo was picked meanwhile
    if (r?.code === 0) { this.buildWith = buildWith(r.stdout); this.decide = decideOf(r.stdout); }
    cx.notify();
  }
```

5. Run the Verify command. Then, in the Herdr desktop app only, check that the read works: `bash -c "$(cat ~/.config/herdr-app/mods/forge/../../../hooks/dev-loop.sh)"` prints this repository's file. The link points at the main checkout, which has the script only after the merge: until then run `bash -c "$(cat hooks/dev-loop.sh)"` from this worktree instead. When `hc ls --json` lists a connected machine, also run the text there with `hc exec --on` and say in the report what it printed. With none, say it was not checked.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/contract.test.js`
