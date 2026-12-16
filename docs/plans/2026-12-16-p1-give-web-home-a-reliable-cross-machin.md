# Web Home: "Open agent" works across machines with no Forge tab shown

**Goal:** a new Herdr mod `forge-open`, which Herdr starts with its window, reads the `forge.open` label and shows the agent. Native Home's listener stays; web Home does not change. Issue #700.

**Design:** `docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md`

**Branch:** `feat/p1-give-web-home-a-reliable-cross-machin`

**Whole-feature verify:** `node --test herdr/mods/forge-open/*.test.js herdr/mods/forge/*.test.js home/*.test.js && bash scripts/install-herdr-mod.test.sh && python3 scripts/install.test.py && bash scripts/publish.test.sh && bash hooks/glossary.test.sh`

Followed: `docs/decisions/2026-12-16-web-home-agent-link.md` (the label and its rules); `herdr/mods/forge-show/main.js` (the smallest mod: a default-export class that extends `View`, `init(_p, cx)`, `render()` that returns `div()`, nothing done under `checking()`); `herdr/mods/forge/main.js` lines 49, 100-101 and 234-245 (`OPEN_LOOK`, the timer, `followOpen`); `herdr/mods/forge/fake-herdr.js` lines 35-38 (the `registerHooks` stand-in for Herdr's modules). `docs/learnings.md`: line 15 (do not build on a live user folder), 27 (a docked copy and a changed link), 41 (`herdr-app check` passes a render that throws, so look at a shot), 76 (`check` runs `init()` for real), 131 (`h_flex` is in `gpui-base`), 481 (no clicks or keys on the person's display), 1196 (try/catch in a timer callback).

All paths are from the repository root. No AI attribution in any commit message.

## Task 1
**The forge-open mod and its test**

**Exists because:** without a mod that Herdr starts with its window, "Open agent" from another machine needs the Forge tab shown one time after each Herdr restart, and it breaks when native Home is removed.

**Model:** haiku

**Files:** new `herdr/mods/forge-open/mod.json`, `herdr/mods/forge-open/marks.js`, `herdr/mods/forge-open/main.js`, `herdr/mods/forge-open/open-mark.test.js`. Change nothing under `herdr/mods/forge/`.

**Interfaces:** gives the default-export class `ForgeOpen` (methods `init(_p, cx)`, `look()`, `render()`) and `openMarks(seen, terminals)` from `marks.js`. Takes from Herdr: `View` and `div` from `"gpui-kit"`; `checking`, `terminals`, `run`, `exec` from `"herdr"`; `cx.timer.every(ms, fn)`.

**Steps, test first.** This code was run on 2026-12-16 (8 tests pass on Node 26; `herdr-app check` passes). Write each file exactly.

1. `herdr/mods/forge-open/open-mark.test.js`:

```js
// The forge.open mark, read by the forge-open mod (docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md): web Home's tap changes a label on the agent's terminal, and this mod's look in each Herdr window shows that agent.
import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

// A stand-in for Herdr's modules, as herdr/mods/forge/fake-herdr.js does it: main.js imports "gpui-kit" and "herdr", which only exist inside Herdr.
const herdr = globalThis.FAKE_HERDR = {};
const STUB = `
export class View {}
export const div = () => ({ div: true });
const H = () => globalThis.FAKE_HERDR;
export const checking = () => H().checking;
export const terminals = () => H().terminals;
export const run = (...a) => H().run(...a);
export const exec = (...a) => H().exec(...a);
`;
registerHooks({
  resolve: (s, c, n) => (["gpui-kit", "herdr"].includes(s) ? { url: "stub:herdr", format: "module", shortCircuit: true } : n(s, c)),
  load: (u, c, n) => (u === "stub:herdr" ? { format: "module", source: STUB, shortCircuit: true } : n(u, c)),
});
const { default: ForgeOpen } = await import("./main.js"); // after the hooks: a static import would load first
const { openMarks } = await import("./marks.js");

const T = (address, v) => ({ address, labels: v === undefined ? {} : { "forge.open": v } });
function looker({ checking = false } = {}) {
  const ran = [], execs = [], timers = [];
  Object.assign(herdr, { checking, terminals: [], run: (...a) => ran.push(a), exec: async (...a) => { execs.push(a); return { code: 0, stdout: "", stderr: "" }; } });
  const v = new ForgeOpen();
  v.init({}, { timer: { every: (ms, f) => timers.push([ms, f]) } });
  return { v, ran, execs, timers, look: (terminals) => { herdr.terminals = terminals; v.look(); } };
}

test("openMarks: a first sight only remembers, a changed value goes, lowest value first", () => {
  const a = openMarks(new Map(), [T("t1", "5"), T("t2")]);
  assert.deepEqual(a.go, []);
  const b = openMarks(a.seen, [T("t1", "7"), T("t2", "6"), T("t3", "9")]);
  assert.deepEqual(b.go, ["t2", "t1"]); // t3 is a first sight
  assert.deepEqual(openMarks(b.seen, null), { seen: new Map(), go: [] });
});
test("init starts one look each second, and its callback looks", () => {
  const l = looker();
  assert.equal(l.timers.length, 1); assert.equal(l.timers[0][0], 1000);
  herdr.terminals = [T("t1")]; l.timers[0][1]();
  herdr.terminals = [T("t1", "1")]; l.timers[0][1]();
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "t1" }]]);
});
test("under herdr-app check, init starts no timer", () => {
  assert.deepEqual(looker({ checking: true }).timers, []);
});
test("render draws an empty block", () => {
  assert.deepEqual(looker().v.render(), { div: true });
});
test("a new mark shows the agent and brings the Herdr window to the front", () => {
  const l = looker();
  l.look([T("t1", "5"), T("mini/t2")]);
  assert.deepEqual(l.ran, []); assert.deepEqual(l.execs, []); // the first look only remembers
  l.look([T("t1", "5"), T("mini/t2", "6")]);
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "mini/t2" }]]);
  assert.deepEqual(l.execs, [["open", ["-b", "dev.herdr.app"]]]);
  l.look([T("t1", "5"), T("mini/t2", "6")]);
  assert.equal(l.ran.length, 1); // the same value is no second tap
});
test("two new marks in one look: only the newest is shown", () => {
  const l = looker();
  l.look([T("t1"), T("t2")]);
  l.look([T("t1", "9"), T("t2", "8")]);
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "t1" }]]);
});
test("a machine with no open program still shows the agent", async () => {
  const l = looker();
  herdr.exec = async () => { throw new Error("spawn open ENOENT"); };
  l.look([T("t1")]); l.look([T("t1", "1")]);
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "t1" }]]);
  await new Promise((r) => setTimeout(r, 0)); // the rejected exec is caught: an unhandled rejection would fail this test file
});
test("a look where Herdr throws loses only that look", () => {
  const l = looker();
  l.look([T("t1")]);
  herdr.run = () => { throw new Error("no such terminal"); };
  l.look([T("t1", "1")]); // the terminal closed before the look: no throw out of the timer
  const ran = []; herdr.run = (...a) => ran.push(a);
  l.look([T("t1", "2")]);
  assert.deepEqual(ran, [["agent.focus", { terminal: "t1" }]]);
});
```

2. Run `node --test herdr/mods/forge-open/open-mark.test.js`: it fails (no `main.js`).

3. `herdr/mods/forge-open/mod.json`:

```json
{ "place": "bottom", "size": 1 }
```

4. `herdr/mods/forge-open/marks.js`:

```js
// The forge.open mark (docs/decisions/2026-12-16-web-home-agent-link.md): web Home's tap on "Open agent" writes a new value of this label on the agent's terminal, and this mod
// in each Herdr window shows the agent of a value it has not seen. seen: terminal address -> the last value (null: no label), from the look before. A terminal's first sight only
// remembers, so an old mark never moves a window that just opened (and a tap in the second before a first sight is lost: the person taps again). go: the addresses with a new value, lowest value first (the value is the tap's time), so the last is the newest tap.
// A copy of openMarks in herdr/mods/forge/model.js, which goes with native Home (docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md).
export function openMarks(seen, terminals) {
  const next = new Map(), go = [];
  for (const t of terminals ?? []) {
    const v = t.labels?.["forge.open"] ?? null;
    next.set(t.address, v);
    if (v !== null && seen.has(t.address) && seen.get(t.address) !== v) go.push([Number(v) || 0, t.address]);
  }
  return { seen: next, go: go.sort((a, b) => a[0] - b[0]).map((x) => x[1]) };
}
```

5. `herdr/mods/forge-open/main.js`:

```js
// forge-open: web Home's "Open agent" reaches this Herdr window (docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md).
// mod.json docks it as a 1 px strip at the bottom of the layout, so Herdr starts it with the window: no tab to show first.
// It draws nothing, and starts no timer under `herdr-app check` (which runs init() for real).
import { View, div } from "gpui-kit";
import { checking, terminals, run, exec } from "herdr";
import { openMarks } from "./marks.js";

const OPEN_LOOK = 1000; // ms between looks for a new forge.open mark: terminals() is in memory, so a look runs no program

export default class ForgeOpen extends View {
  init(_p, cx) {
    this.seen = new Map(); // terminal address -> its last forge.open value (marks.js openMarks)
    if (checking()) return;
    cx.timer.every(OPEN_LOOK, () => this.look()); // a timer and no render: a block that is not repainted does not render, and its timer still runs
  }
  // Show the agent of the newest tap and bring Herdr in front of the browser. open -b is macOS's; where it cannot run, the agent is still shown.
  look() {
    try { // a timer's callback: a throw from Herdr (a terminal that closed, a restart) loses this look only, never the next one
      const r = openMarks(this.seen, terminals()); this.seen = r.seen;
      const address = r.go.at(-1);
      if (!address) return;
      run("agent.focus", { terminal: address });
      exec("open", ["-b", "dev.herdr.app"]).catch(() => {});
    } catch {}
  }
  render() { return div(); }
}
```

6. Run the test again: 8 pass. If `herdr-app` is on the PATH, also run `herdr-app check herdr/mods/forge-open` and see "check passed"; if it is not, say so in your report.

**Verify:** `node --test herdr/mods/forge-open/open-mark.test.js`

## Task 2
**Proof in a live Herdr window that the mod is docked and its timer runs**

**Exists because:** the design rests on one unproved fact (Herdr docks a `place: bottom` mod into the shown layout and starts it with no tab shown); if it is false, the rest of the plan installs a mod that does nothing.

**Model:** sonnet

**Files:** `docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md` (append one section `## Proof` at the end). No other file in the repository.

**Interfaces:** takes Task 1's folder `herdr/mods/forge-open/`. Gives the `## Proof` section, which Task 3 and the review read.

**Rules.** Never restart, quit or signal Herdr or herdr-core. Never click or press keys on the person's display. Change no file under `~/.config/herdr-app/` except the one symlink this task makes and removes. `APP="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"` in every command (a shell variable is gone by the next tool call, so set it again in each).

**Steps.**

1. `herdr-app status >/dev/null 2>&1`. If it fails, this machine has no Herdr window: write the `## Proof` section with the two lines `- Docked: not checked (no Herdr window on the build machine)` and `- Timer acted: not checked`, stop the build, and report `blocked` with "needs human: the proof needs a machine with a Herdr window". Do not go on to Task 3.
2. Make the scratch copy outside the repository and outside `$APP`, with another label name so native Home's own listener (which reads `forge.open`) cannot answer for it: `S="$(mktemp -d)"; P="$S/forge-open-proof"; cp -R herdr/mods/forge-open "$P"; sed -i '' 's/"forge\.open"/"forge.openproof"/' "$P/marks.js"; grep -c 'forge.openproof' "$P/marks.js"; echo "$S"`. The count must be 1. Keep the printed path as text: it is `<S>` below, and `<S>/forge-open-proof` is `<P>`. The command forms used in this task were checked on 2026-12-16 against `herdr-app --help`, `herdr-app --skill` (`herdr-app do agent.focus --terminal t7`) and `hc label --help` (`key=value`; `key=` removes).
3. Keep a record of the state before: `herdr-app status` (note `layout`, `agent`, `errors`), and copy them with `cp -R "$APP/layouts" "$APP/view.json" "<S>/"`, only so the human has them if something goes wrong. Note whether `$APP/installed.json` has a key `layout:<that layout name>` (yes: a shipped layout; no: a personal one).
4. Link it under the mod's real name, so the block Herdr makes now is the one the real install uses later and no second strip is left behind: first `ls -la "$APP/mods/forge-open"` must say there is no such file (if something is there, stop and report `blocked`); then `ln -s "<P>" "$APP/mods/forge-open"`. Wait 5 seconds (`sleep 5`).
5. **Docked?** `herdr-app status` must show `"errors": []`. Find where Herdr recorded the block: `grep -rl '"forge-open"' "$APP" --include='*.json'`, and say for each file what it is: a layout file that `$APP/installed.json` lists (a shipped layout, which Herdr can replace at a start), a personal layout file, `view.json`, `seen.json` or another. Take `herdr-app shot "<S>/proof.png"` and look at the picture: say what is at the bottom edge (a 1 px strip is expected; a thicker bar, a visible border or a moved pane is a finding to write down).
6. **Timer?** Read the shown agent: `ORIG=$(herdr-app status | node -p 'JSON.parse(require("fs").readFileSync(0,"utf8")).agent')`. Pick another agent terminal `OTHER` from `herdr-app ls` (any agent terminal whose address is not `ORIG` and not your own `$HC_TERMINAL_ID`). If there is no other agent, write `- Timer acted: not checked (one agent only)` and go to step 7. Else run `hc label "$OTHER" forge.openproof=$(date +%s)000; sleep 3; herdr-app status`: `agent` must now be `OTHER`. This moves what the person's window shows for a few seconds; the human approved this proof, so do it one time only and say in your report that you did. Then put the window back and take the label off (all in the one tool call that set `ORIG` and `OTHER`): `herdr-app do agent.focus --terminal "$ORIG"; hc label "$OTHER" forge.openproof=`.
7. **Remove it, link it again, remove it.** A machine can lose the link (this worktree is removed after the merge, before the human runs the install script), and Herdr docks a folder only the first time it sees it, so prove the block comes back. (a) `rm "$APP/mods/forge-open"` (the symlink only), `sleep 5`, `herdr-app status`, and a shot `<S>/removed.png`: write down `layout`, `errors` and what the bottom edge shows now. If the layout name changed, make the link again with the same `ln -s`, stop the build, and report `blocked` with what `errors` said. (b) `ln -s "<P>" "$APP/mods/forge-open"`, `sleep 5`, `herdr-app status`, and do step 6's label check one more time with a new value (skip it if step 6 was "not checked"): write down whether the mod acts again with no restart. (c) `rm "$APP/mods/forge-open"` again and leave it removed: the human's install after the merge makes the real link. `docs/learnings.md` line 27 says a docked copy can keep the old build when its link's target changes, until Herdr restarts; the human's look has that restart.
8. Append to `docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md`, after its last line, exactly this shape (fill the values; the two lines that start `- Docked:` and `- Timer acted:` must start so):

```markdown

## Proof

Run on <date> in Herdr <herdr-app --version>, layout `<name>` (<shipped|personal>), with a scratch copy that read the label `forge.openproof`.

- Docked: <yes|no> (<the file that names the block, or "no file names it">; <what the shot shows at the bottom edge>)
- Timer acted: <yes|no|not checked (why)> (<the agent before, the terminal labelled, the agent after>)
- Recorded in: <each file from step 5 and what it is>
- After the link was removed: layout `<name>`, errors <the list>, bottom edge <what the shot shows>
- Linked again: <the mod acted again with no restart | it did not act (what status and the shot showed) | not checked (why)>
- Not checked: a Herdr restart (the agent never restarts the person's Herdr), so it is not proved that the block is still there after a start, above all when it is recorded in a shipped layout's file. The human's look after the merge covers it.
```

9. If `Docked` is `no`, or `Timer acted` is `no`: stop the build and report `blocked` with the proof lines. If only `Linked again` says it did not act, go on, and put that line in the build's report under "needs human". Build no other way to mount the mod; the design says so.

**Verify:** `grep -q '^- Docked: yes' docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md && grep -Eq '^- Timer acted: (yes|not checked \(one agent only\))' docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md`

## Task 3
**Install, update, release check and CI take the third mod**

**Exists because:** a mod that no script links reaches no machine, and one that CI and the release check skip can break with nobody told.

**Model:** sonnet

**Files:** `scripts/install-herdr-mod.sh`, `scripts/install-herdr-mod.test.sh`, `scripts/install.py`, `scripts/install.test.py`, `scripts/forge_update.py`, `scripts/publish.sh`, `.github/workflows/ci.yml`.

**Interfaces:** takes the folder `herdr/mods/forge-open/` with its `main.js` (Task 1). Gives: `scripts/install-herdr-mod.sh` links `$APP/mods/forge-open` to it.

**Steps, test first.**

1. `scripts/install-herdr-mod.test.sh`: the test asserts no link today. Directly after the line `check new-home '{}' cmd-shift-h "$(web "$local_url" home)"` add:

```bash
for mod in forge forge-show forge-open; do
  [ "$(readlink "$tmp/new-home/mods/$mod")" = "$(cd "$here/.." && pwd)/herdr/mods/$mod" ] || { echo "FAIL link $mod: $(readlink "$tmp/new-home/mods/$mod" 2>&1)" >&2; exit 1; }
done
echo "ok links"
```

   Run `bash scripts/install-herdr-mod.test.sh`: it fails at `FAIL link forge-open`.
2. `scripts/install-herdr-mod.sh`: line 16, `for mod in forge forge-show; do` becomes `for mod in forge forge-show forge-open; do`. Line 2's comment says "the forge and forge-show mods": make it "the forge, forge-show and forge-open mods". Change nothing else in the file. The test now passes.
3. `scripts/install.test.py`, test `herdr_mods_check_wrong_link` (near line 631): add the entry `"/h/.config/herdr-app/mods/forge-open": "/repo/herdr/mods/forge-open"` to `links`, and the expected tuple becomes `("done", "Herdr mods: forge, forge-show, forge-open")`. After that last assert (the one that expects `"done"`) add two lines: `del links["/h/.config/herdr-app/mods/forge-open"]` and `assert find("herdr-mods").check(Fake(links=links), {})[0] == "missing"`. The constant `MODS` (near line 926): its tuple becomes `("forge", "forge-show", "forge-open")`.
4. `scripts/install.py`, `mods_check` (near line 602): the docstring becomes `"""The Herdr mods linked to this checkout."""`, the tuple becomes `("forge", "forge-show", "forge-open")`, and the label becomes `"Herdr mods: forge, forge-show, forge-open"`.
5. `scripts/install.test.py`, the updater tests. In `update_checkout_integrations_links_and_home`: after the `forge-show` symlink line add `(m.mods / "forge-open").symlink_to(m.root / "herdr/mods/forge-open")`; `m.diff` becomes `"herdr/mods/forge/model.js\0show/cli.mjs\0herdr/mods/forge-open/main.js\0"`; the existing assert near line 1694 (`assert ok and "updated: Herdr mod forge (" in rows and ...`) gets one more condition in the same line, `and "updated: Herdr mod forge-open (" in rows`, and a new line after it: `assert any("Herdr mod forge-open" in row and "source changed" in row for row in rows.splitlines()), rows`. In `update_checkout_integrations_leave_absent_and_foreign_sources`: the tuple of names in the `not installed` assert (near line 1716) becomes `("Herdr mod forge", "Herdr mod forge-show", "Herdr mod forge-open", "Web Home", "muster")`; add no `forge-open` link in this test (it then reads "not installed", which no later assert of the test looks at). The fixture `checkout_install` makes no mod folder: add none. Run `python3 scripts/install.test.py`: these two tests fail.
6. `scripts/forge_update.py`, `MOD_PATHS` (near line 316): add the entry `"forge-open": ("herdr/mods/forge-open/",),` after `forge-show`'s. In `changed_paths` (near line 344) the `git diff` list `"--", *HOME_PATHS, *MOD_PATHS["forge-show"], *MUSTER_PATHS]` becomes `"--", *HOME_PATHS, *MOD_PATHS["forge-show"], *MOD_PATHS["forge-open"], *MUSTER_PATHS]`: without it a real update never says "source changed" for this mod. If a test in `scripts/install.test.py` compares that whole `git diff` list, add `"herdr/mods/forge-open/"` there in the same place. Change nothing else: `checkout_mods` walks the dict. Run `python3 scripts/install.test.py`: all pass. If another assert in that file now fails because it counts rows or mods, fix that assert to the new count and name it in your report.
7. `scripts/publish.sh` line 18: after `herdr-app check herdr/mods/forge-show;` add `herdr-app check herdr/mods/forge-open;` inside the same `then` branch. Run `bash scripts/publish.test.sh`: it passes (its `herdr-app` is a stub that exits 0).
8. `.github/workflows/ci.yml`: directly after the line `      - run: node --test herdr/mods/forge/*.test.js` add a line with the same indent: `      - run: node --test herdr/mods/forge-open/*.test.js`.

**Verify:** `bash scripts/install-herdr-mod.test.sh && python3 scripts/install.test.py && bash scripts/publish.test.sh && grep -q 'node --test herdr/mods/forge-open/\*.test.js' .github/workflows/ci.yml`

## Task 4
**The agent rules name the new listener**

**Exists because:** the three `AGENTS.md` files say that only native Home's view acts on the label and that the Forge tab must be shown once; an agent that reads them would keep or copy the old listener.

**Model:** sonnet

**Files:** `AGENTS.md`, `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`.

**Interfaces:** none.

**Steps.** Use the words of `GLOSSARY.md`; add no new term. Each edit is a change of the named sentence only.

1. `AGENTS.md`, the paragraph that starts "Forge is skills, one hook": "a Herdr mod" becomes "three Herdr mods (`forge`, `forge-show` and `forge-open`)".
2. `AGENTS.md`, the `- Test:` bullet: directly after "Loader core: `node --test herdr/mods/forge/load.test.js`." add "The `forge-open` mod: `node --test herdr/mods/forge-open/*.test.js`."
3. `herdr/mods/forge/AGENTS.md`, the paragraph that starts "The `forge.open` label:" (line 13). Add at the very end of the paragraph, after the final full stop of its last sentence ("`open-mark.test.js` holds it; design `docs/decisions/2026-12-16-web-home-agent-link.md`."), one space and then: "The mod `herdr/mods/forge-open/` does the same with no tab: its `mod.json` (`place: bottom`, `size: 1`) has Herdr dock it in the layout, so it starts with the window; `look` in its `main.js` and its own copy of `openMarks` in `marks.js` do it, and it starts no timer under `herdr-app check`. Both listeners may run in one window: the second `agent.focus` on the same terminal changes nothing. Native Home's one goes with native Home (#633). Design `docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md`."
4. `home/AGENTS.md`, in the first long paragraph, the clause "the forge mod's Home in each Herdr window acts on a new value, which is how a Herdr window on another machine gets the tap;" becomes "the `forge-open` mod in each Herdr window (`herdr/mods/forge-open/`, docked in the layout, so it runs with no Forge tab shown) and the forge mod's Home both act on a new value, which is how a Herdr window on another machine gets the tap;". In the same sentence, after "(design `docs/decisions/2026-12-16-web-home-agent-link.md`" add ", `docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md`" before the closing bracket.
5. Run `bash hooks/glossary.test.sh` and `bash hooks/standards.test.sh`: both pass.

**Verify:** `bash hooks/glossary.test.sh && grep -q 'forge-open' AGENTS.md && grep -q 'forge-open' herdr/mods/forge/AGENTS.md && grep -q 'forge-open' home/AGENTS.md`

## Not in this plan

- Removing `followOpen` and `openMarks` from `herdr/mods/forge/`: PR #693 does it with native Home, after the human's look.
- Any change under `home/` code: web Home still writes the label and runs the local `agent.focus`.
- The human's look after the merge (design, point 6): on the viewing Mac, pull, run `bash scripts/install-herdr-mod.sh`, quit and open Herdr, show no Forge tab, tap "Open agent" in web Home on the other machine. Do it one time in a shipped layout (`main`) and one time in a personal layout, when both are in use: the proof in Task 2 cannot show that the docked block is still there after a restart.
- A second request to Herdr's maker: the human sent it after #689.
