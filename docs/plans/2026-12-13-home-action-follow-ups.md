# Plan: native Home: one agent per tap, a refusal you can read, and one next step

**Goal:** fix #575, #578 and #579 in one pull request: one tap starts one agent, a refusal in the track pane can be read, and an empty doc tab starts an agent only with the checks of the next step.

**Design:** `docs/decisions/2026-12-13-home-action-follow-ups.md`

**Branch:** `fix/home-action-follow-ups`

**Whole-feature check:** `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

Rules for every task: change nothing under `engine/`. No AI attribution in a commit message. Each edit below is an exact replacement of a text that occurs once in the file; the fences are not part of the text, and the indentation is. The code of all three tasks was run in a scratch copy in this order, and every test passed. When a text to replace is not found exactly once, stop and report it.

## Task 1

**A refusal gets a line of its own in the track pane**

**Exists because:** a refusal of Pause or of a step is drawn on the line of the tabs, where a long text pushes the tabs away or loses its end, stays after a refresh, and names a Refresh button that the pane does not have (#578).

**Model:** haiku

**Files:** `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/load.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/AGENTS.md`

**Interfaces:** `startOnce(it, on, cx, what, act)` and `agentStep(s, it, find, { root, on })` lose their `say` parameter: both write `this.stepErr`. New method `paneMsg(t)`: an array with one element (id `pane-msg`) or `[]`. Task 2 changes the body of `startOnce` and calls `paneMsg`. The test helper `pane(over)` in `row-action.test.js` is used by Tasks 2 and 3.

Follows `refreshHome` in `main.js`, which clears `this.stepErr` at its start, and the `tap()` rule of `docs/learnings.md` line 959.

**Step 1: the tests.** Make edits 1 to 10.

Edit 1, `herdr/mods/forge/row-action.test.js`. Replace

````text
import { home, herdr, cx, tap } from "./fake-herdr.js";
````

with

````text
import { home, herdr, cx, tap, walk, find, drawing } from "./fake-herdr.js";
````

Edit 2, `herdr/mods/forge/row-action.test.js`. Replace

````text
const caseOf = (name) => CASES.find((x) => x.name === name);
````

with

````text
const caseOf = (name) => CASES.find((x) => x.name === name);
// A track pane over one track, drawn by the real renderDetail. p.tr: the track as the data has it now. p.el: the last drawing.
function pane(over = {}) {
  const v = home({ runs: [], requests: [] }), p = { h: v.h, el: null, opened: [], tr: track({ slug: "x", group: "planned", reason: "waits", requests: [], ...over }) };
  Object.assign(v.h, { tab: "design", docs: {}, issueInfo: {}, log: [], seq: 0, data: { worktrees: [], drafts: [] }, base: "origin/main", track: () => p.tr });
  v.h.core.openAgent = async (folder, task) => { p.opened.push([folder, task.skill]); };
  p.draw = () => walk(p.el = drawing(() => v.h.renderDetail(cx)));
  p.tap = (id) => { p.draw(); return tap((cx) => find(p.el, id).click({}, cx)); };
  return p;
}
````

Edit 3, `herdr/mods/forge/row-action.test.js`. Replace

````text
test("native Home: Pause goes through the loader core's checks, and a refusal is the track pane's message"
````

with

````text
test("native Home: Pause goes through the loader core's checks, and a refusal is the track pane's line"
````

Edit 4, `herdr/mods/forge/row-action.test.js`. Replace

````text
[["/w/x", "pause", "codex"]]); assert.equal(v.h.saveMsg, null);
````

with

````text
[["/w/x", "pause", "codex"]]); assert.equal(v.h.stepErr, null);
````

Edit 5, `herdr/mods/forge/row-action.test.js`. Replace

````text
assert.equal(v.h.saveMsg, "That track cannot be paused now.");
````

with

````text
assert.equal(v.h.stepErr, "That track cannot be paused now.");
````

Edit 6, `herdr/mods/forge/row-action.test.js`. Replace

````text
assert.match(v.h.saveMsg, /^That worktree is now on feat\/other, not on feat\/x\./);
````

with

````text
assert.match(v.h.stepErr, /^That worktree is now on feat\/other, not on feat\/x\./);
````

Edit 7, `herdr/mods/forge/row-action.test.js`. Replace

````text
await tap((cx) => v.h.pause(it, cx)); assert.match(v.h.saveMsg, /^That
````

with

````text
v.h.stepErr = null; await tap((cx) => v.h.pause(it, cx)); assert.match(v.h.stepErr, /^That
````

Edit 8, `herdr/mods/forge/row-action.test.js`. Replace

````text
Nothing ran. Tap Refresh, then try again.");
````

with

````text
Nothing ran. Try again after the next refresh.");
````

Edit 9, `herdr/mods/forge/load.test.js`. Replace

````text
Nothing ran. Tap Refresh, then try again." });
````

with

````text
Nothing ran. Try again after the next refresh." });
````

Edit 10, `herdr/mods/forge/row-action.test.js`. Replace

````text
test("native Home: the agent that removes a worktree starts on haiku"
````

with

````text
test("the track pane: a refusal has a line of its own under the tabs, and the next refresh clears it but not a save's message", async () => {
  const p = pane(); herdr.exec = branchIs("feat/other");
  await p.tap("rnx"); p.h.saveMsg = "save failed: x"; p.draw();
  const line = () => walk(find(p.el, "pane-msg"));
  assert.deepEqual(line(), ["That worktree is now on feat/other, not on feat/x. Nothing ran. Try again after the next refresh.", "save failed: x"]);
  assert.deepEqual(p.opened, []); assert.equal(p.draw().filter((x) => x === "save failed: x").length, 1); // not on the line of the tabs too
  p.h.core.loadRepo = async () => ({ ok: false, error: "x" }); // the refresh clears the line at its start, also when it then fails
  await p.h.refresh(cx); p.draw(); assert.deepEqual(line(), ["save failed: x"]); // a save's message can say that the text is still in the editor
  p.h.saveMsg = null; p.draw(); assert.equal(find(p.el, "pane-msg"), undefined);
});

test("native Home: the agent that removes a worktree starts on haiku"
````

**Step 2: see them fail.** Run the Verify command below. It must fail, and the output must show which tests fail. Do not filter the output.

**Step 3: the code.** Make edits 11 to 25.

Edit 11, `herdr/mods/forge/load.js`. Replace

````text
Nothing ran. Tap Refresh, then try again.`;
````

with

````text
Nothing ran. Try again after the next refresh.`;
````

Edit 12, `herdr/mods/forge/main.js`. Replace

````text
      this.refreshing = true;
      try {
        if (!props()?.root && this.here)
````

with

````text
      this.refreshing = true; this.stepErr = null; // a stale refusal goes away on the next refresh, as in refreshHome
      try {
        if (!props()?.root && this.here)
````

Edit 13, `herdr/mods/forge/main.js`. Replace

````text
  // Runs one agent start (act(call): a step or Pause of the loader core) and says its refusal or failure.
````

with

````text
  // Runs one agent start (act(call): a step or Pause of the loader core). Its refusal or failure is stepErr: one of Home's warnings, or the track pane's line.
````

Edit 14, `herdr/mods/forge/main.js`. Replace

````text
  startOnce(it, on, cx, what, say, act) {
````

with

````text
  startOnce(it, on, cx, what, act) {
````

Edit 15, `herdr/mods/forge/main.js`. Replace

````text
      say(r.refused ?? (r.done.bad ? r.done.text : null)); cx.notify();
````

with

````text
      this.stepErr = r.refused ?? (r.done.bad ? r.done.text : null); cx.notify();
````

Edit 16, `herdr/mods/forge/main.js`. Replace

````text
root: the main checkout a removal works from. say(text | null): where a refusal or a failed start is drawn (Home's warnings).
````

with

````text
root: the main checkout a removal works from.
````

Edit 17, `herdr/mods/forge/main.js`. Replace

````text
{ root = it.root, on = it.on ?? null, say = (text) => { this.stepErr = text; } } = {}) {
````

with

````text
{ root = it.root, on = it.on ?? null } = {}) {
````

Edit 18, `herdr/mods/forge/main.js`. Replace

````text
this.startOnce(it, on, cx, "The step", say, (call) =>
````

with

````text
this.startOnce(it, on, cx, "The step", (call) =>
````

Edit 19, `herdr/mods/forge/main.js`. Replace

````text
pause skill. A refusal or a failed start is the pane's message line.
````

with

````text
pause skill.
````

Edit 20, `herdr/mods/forge/main.js`. Replace

````text
this.startOnce(tr, this.on, cx, "Pause", (text) => { this.saveMsg = text; }, (call) =>
````

with

````text
this.startOnce(tr, this.on, cx, "Pause", (call) =>
````

Edit 21, `herdr/mods/forge/main.js`. Replace

````text
{ root: this.root, on: this.on, say: (text) => { this.saveMsg = text; } })); // a track with a worktree has the kinds focus, remove and agent; a refusal is the pane's message
````

with

````text
{ root: this.root, on: this.on })); // a track with a worktree has the kinds focus, remove and agent
````

Edit 22, `herdr/mods/forge/main.js`. Replace

````text
  // --- shared pieces ---
````

with

````text
  // --- shared pieces ---
  // The track pane's line: a refused or failed agent start (stepErr, until the next refresh) and what a save said (saveMsg). Each text can be long, so it has
  // the full width and wraps. [] when there is none.
  paneMsg(t) {
    if (!this.stepErr && !this.saveMsg) return [];
    return [v_flex().id("pane-msg").flex_none().px(12).py(6).gap(2).border_b(1).border_color(t.border).text_size(12)
      .when(this.stepErr, (e) => e.child(div().text_color(t.blocked).child(this.stepErr)))
      .when(this.saveMsg, (e) => e.child(div().text_color(t.muted).child(this.saveMsg)))];
  }
````

Edit 23, `herdr/mods/forge/main.js`. Replace

````text
              .when(this.saveMsg, (e) => e.child(div().text_size(11).text_color(t.muted).child(this.saveMsg)))
````

with nothing (delete the line).

Edit 24, `herdr/mods/forge/main.js`. Replace

````text
cx.spawn((cx) => this.save(cx)), true)))))
          .child(this.tab === "design"
````

with

````text
cx.spawn((cx) => this.save(cx)), true)))))
          .children(this.paneMsg(t))
          .child(this.tab === "design"
````

Edit 25, `herdr/mods/forge/AGENTS.md`. Replace

````text
it draws a refusal with Home's warnings (`stepErr`) or as the track pane's message (`saveMsg`).
````

with

````text
it draws a refusal (`stepErr`) with Home's warnings, or on a line of its own under the track pane's tabs (`paneMsg`), and the next refresh clears it.
````

**Step 4:** run the Verify command again: it passes. Commit the files named above.

**Verify:** `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js herdr/mods/forge/answer-rail.test.js home/track.test.js`

## Task 2

**One tap memory for all views of native Home**

**Exists because:** each view has its own mark that ends when the start command was sent, so a tap in Home and one in the track pane, or a second tap before the new agent shows, start two agents in one worktree (#579).

**Model:** haiku

**Files:** `herdr/mods/forge/fake-herdr.js`, `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/AGENTS.md`

**Interfaces:** Takes `startOnce(it, on, cx, what, act)`, `paneMsg(t)` and the test helper `pane(over)` from Task 1. `shared("forge.taps")` is an object: key of the start to the time in ms. `fake-herdr.js` gets a real `shared()` store at `herdr.shared`, which a test empties.

Follows `taps` in `home/server.js` (one minute for every button of a key) and the writes before the first await that `docs/learnings.md` asks for in `home-engine-actions-3`. `shared()` and `setShared()` work at once and every view sees them (`herdr.d.ts`).

**Step 1: the tests.** Make edits 1 to 10.

Edit 1, `herdr/mods/forge/fake-herdr.js`. Replace

````text
terminal: null, drawing: false };
````

with

````text
terminal: null, drawing: false, shared: {} };
````

Edit 2, `herdr/mods/forge/fake-herdr.js`. Replace

````text
// What the stand-ins answer. exec: each command Home runs.
````

with

````text
// What the stand-ins answer. shared: what every view shares (shared(), setShared()); a test empties it to forget earlier taps. exec: each command Home runs.
````

Edit 3, `herdr/mods/forge/fake-herdr.js`. Replace

````text
closeOverlay = run, setShared = run, setBadge = run, shared = () => ({});
````

with

````text
closeOverlay = run, setBadge = run;
export const shared = (key) => globalThis.FAKE_HERDR.shared[key], setShared = (key, value) => { globalThis.FAKE_HERDR.shared[key] = value; };
````

Edit 4, `herdr/mods/forge/row-action.test.js`. Replace

````text
const branchIs = (name) =>
````

with

````text
beforeEach(() => { herdr.shared = {}; }); // no tap of an earlier test
const forget = () => { herdr.shared = {}; }; // a minute went by: no tap is remembered
const branchIs = (name) =>
````

Edit 5, `herdr/mods/forge/row-action.test.js`. Replace

````text
import test from "node:test";
````

with

````text
import test, { beforeEach } from "node:test";
````

Edit 6, `herdr/mods/forge/row-action.test.js`. Replace

````text
  herdr.exec = branchIs("feat/other"); // the worktree left the branch that Home showed
````

with

````text
  forget(); herdr.exec = branchIs("feat/other"); // the worktree left the branch that Home showed
````

Edit 7, `herdr/mods/forge/row-action.test.js`. Replace

````text
  now = { ...shown, run: { card: "t_own", state: "working" } };
````

with

````text
  forget(); now = { ...shown, run: { card: "t_own", state: "working" } };
````

Edit 8, `herdr/mods/forge/row-action.test.js`. Replace

````text
    opened.length = 0; const a = first(), free = read,
````

with

````text
    forget(); opened.length = 0; const a = first(), free = read,
````

Edit 9, `herdr/mods/forge/row-action.test.js`. Replace

````text
  v.h.core.loadMuster = async () => { throw new Error("x"); }; await step(); assert
````

with

````text
  forget(); v.h.core.loadMuster = async () => { throw new Error("x"); }; await step(); assert
````

Edit 10, `herdr/mods/forge/row-action.test.js`. Replace

````text
test("native Home: the agent that removes a worktree starts on haiku"
````

with

````text
test("native Home: one tap starts one agent, in whichever view the second tap is, until a minute went by", async () => {
  const v = home({ runs: [], requests: [] }), c = caseOf("a track with no agent"), p = pane(), AGAIN = "An agent start was tapped there less than a minute ago. Nothing ran. Look for its tab, or try again in a minute.";
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here });
  v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
  v.h.core.openAgent = async (folder, task) => { p.opened.push([folder, task.skill]); };
  let free; v.h.core.loadMuster = () => new Promise((r) => { free = () => r(true); });
  herdr.exec = branchIs("feat/x");
  const step = () => tap((cx) => v.h.homeView().lanes[0].rows[0].act.go(cx)), one = [["/w/x", "start"]];
  const first = step(); await p.tap("pause"); // the other view, while the first tap still reads the engine
  assert.equal(p.h.stepErr, AGAIN); free(); await first; assert.deepEqual(p.opened, one); assert.equal(v.h.stepErr, null);
  await step(); await p.tap("rnx"); assert.deepEqual(p.opened, one); assert.equal(v.h.stepErr, AGAIN); // the start was sent, and the new agent does not show yet
  const key = Object.keys(herdr.shared["forge.taps"])[0]; assert.equal(key, ":/w/x");
  herdr.shared["forge.taps"] = { [key]: Date.now() - 60001, ":/w/old": Date.now() - 60001 }; // a minute went by
  await p.tap("pause"); assert.deepEqual(p.opened, [...one, ["/w/x", "pause"]]); assert.deepEqual(Object.keys(herdr.shared["forge.taps"]), [key]); // an old mark goes with the next write
});

test("native Home: a start that did not happen frees its button, and a draft's button has the same guard", async () => {
  const p = pane(); herdr.exec = branchIs("feat/other");
  await p.tap("pause"); assert.deepEqual(herdr.shared["forge.taps"], {}); // refused
  herdr.exec = branchIs("feat/x"); p.h.core.openAgent = async () => { throw new Error("no"); };
  await p.tap("rnx"); assert.equal(p.h.stepErr, "The agent did not start: no"); assert.deepEqual(herdr.shared["forge.taps"], {});
  p.tr = { ...p.tr, merged: true }; p.h.removeDialog = async () => true; // Herdr's own dialog: the person can cancel it
  await p.tap("rnx"); assert.equal(p.h.stepErr, null); assert.deepEqual(herdr.shared["forge.taps"], {});
  const opened = [], draft = (slug) => p.h.draftAct({ slug, design: `docs/decisions/${slug}.md`, plan: null }, "/r/forge", null);
  p.h.core.openAgent = async (folder, task) => { opened.push(task.args); };
  await draft("ring").go(cx); await draft("ring").go(cx); await draft("bell").go(cx);
  assert.deepEqual(opened, ["docs/decisions/ring.md", "docs/decisions/bell.md"]);
});

test("native Home: the agent that removes a worktree starts on haiku"
````

**Step 2: see them fail.** Run the Verify command below. It must fail, and the output must show which tests fail. Do not filter the output.

**Step 3: the code.** Make edits 11 to 16.

Edit 11, `herdr/mods/forge/main.js`. Replace

````text
const BACKLOG = [980, 720];
````

with

````text
const TAPS = "forge.taps", TAP_MS = 60000; // shared(): what started an agent (startOnce's key) -> when. A tap on the same thing within TAP_MS starts nothing
const BACKLOG = [980, 720];
````

Edit 12, `herdr/mods/forge/main.js`. Replace

````text
a run start whose dialog was closed (shared()); everything else is derived
````

with

````text
a run start whose dialog was closed, and the agent starts of the last minute (TAPS) (shared()); everything else is derived
````

Edit 13, `herdr/mods/forge/main.js`. Replace

````text
A second tap for the same worktree (or the same issue,
  // for a row with none) does nothing while the first one runs: the core reads the engine and git first, and the screen does not change until then.
  // This is no tap memory: it ends with the start. cx.spawn: a tap's own cx ends with the tap (gpui-kit.d.ts, Context), and act awaits.
  startOnce(it, on, cx, what, act) {
    const key = `${on ?? ""}:${it.path ?? `${it.root}#${it.needed?.issue}`}`, busy = (this.starting ??= new Set());
    if (busy.has(key)) return;
    busy.add(key);
    return cx.spawn(async (cx) => {
      let r;
      try { r = await act(callOf(cx)); }
      catch (e) { r = { refused: `${what} did not start: ${e?.message ?? e}` }; }
      finally { busy.delete(key); }
````

with

````text

  // The tap memory (TAPS) is one for every view, and it is written before the first await: a second tap for the same worktree (or the same issue or draft, for
  // a row with none), in Home or in a track pane, starts nothing for a minute. The core reads the engine and git first, and a new agent takes time to show on
  // the row. A start that did not happen frees its button: refused, failed, or a removal that Herdr's own dialog took over (opened is null then; a start gives
  // undefined here). ponytail: times only, because run() gives no id of the tab it opened; a wait of one minute even when the agent stopped at once.
  // cx.spawn: a tap's own cx ends with the tap (gpui-kit.d.ts, Context), and act awaits.
  startOnce(it, on, cx, what, act) {
    const key = `${on ?? ""}:${it.path ?? (it.needed ? `${it.root}#${it.needed.issue}` : `${it.root}:${it.slug}`)}`;
    const taps = () => Object.entries(shared(TAPS) ?? {}).filter(([, at]) => Math.abs(Date.now() - at) < TAP_MS); // abs: a clock that was set back must not hold a button
    const mark = (on) => setShared(TAPS, Object.fromEntries([...taps().filter(([k]) => k !== key), ...(on ? [[key, Date.now()]] : [])]));
    if (taps().some(([k]) => k === key)) { this.stepErr = "An agent start was tapped there less than a minute ago. Nothing ran. Look for its tab, or try again in a minute."; cx.notify(); return; }
    mark(true);
    return cx.spawn(async (cx) => {
      let r;
      try { r = await act(callOf(cx)); }
      catch (e) { r = { refused: `${what} did not start: ${e?.message ?? e}` }; }
      mark(!r.refused && !r.done.bad && r.done.opened !== null);
````

Edit 14, `herdr/mods/forge/main.js`. Replace

````text
    if (!canStartRun({ muster: !!this.core.musterOf(on)?.starts, kind: kindFor(agent.key) })) return ds;
````

with

````text
    if (!canStartRun({ muster: !!this.core.musterOf(on)?.starts, kind: kindFor(agent.key) })) return { ...ds, go: (cx, agent) => this.startOnce({ root, slug: d.slug }, on, cx, "The draft", async () => ({ done: { opened: await ds.go(cx, agent) } })) };
````

Edit 15, `herdr/mods/forge/main.js`. Replace

````text
      return pane(div().font_semibold().text_size(14).text_color(t.foreground).child(this.repoName() || "No repo"), this.data.worktrees.length ? "Not in a track." : this.error,
````

with

````text
      return pane(div().font_semibold().text_size(14).text_color(t.foreground).child(this.repoName() || "No repo"), this.data.worktrees.length ? "Not in a track." : this.error, ...this.paneMsg(t),
````

Edit 16, `herdr/mods/forge/AGENTS.md`. Replace

````text
and the next refresh clears it.
````

with

````text
and the next refresh clears it. Every agent start from a row, the track pane or a draft's button goes through `startOnce` in `main.js`, which holds native Home's tap memory: `forge.taps` in `shared()`, the times of the starts of the last minute by worktree (or issue, or draft). All views read it, so a second tap in another view starts nothing and says so. It is a guard and no record of agents: nothing else may read it. The Start dialog has its own flag (`launching`).
````

**Step 4:** run the Verify command again: it passes. Commit the files named above.

**Verify:** `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/answer-rail.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/load.test.js`

## Task 3

**An empty doc tab shows the next step of the track**

**Exists because:** the "Brainstorm" and "Plan" buttons start an agent with no read of the engine and no branch check, also beside an agent that works (#575).

**Model:** haiku

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/AGENTS.md`

**Interfaces:** Takes `act`, `nx` and `live` of `renderDetail` as they are, and the test helper `pane(over)` from Task 1. New local `nextButton(id)` in `renderDetail`: the step's button and its agent picker.

Follows the NEXT button of the same function, whose step runs through `agentStep` and the loader core.

**Step 1: the tests.** Make edits 1 to 1.

Edit 1, `herdr/mods/forge/row-action.test.js`. Replace

````text
test("native Home: the agent that removes a worktree starts on haiku"
````

with

````text
test("the track pane: an empty doc tab shows the track's next step, with its checks", async () => {
  const p = pane(), label = () => { p.draw(); return walk(find(p.el, `mk-${p.h.tab}`)); };
  herdr.exec = branchIs("feat/other"); assert.deepEqual(label(), ["Start"]);
  await p.tap("mk-design"); assert.deepEqual(p.opened, []); assert.match(p.h.stepErr, /^That worktree is now on feat\/other/);
  herdr.exec = branchIs("feat/x"); await p.tap("mk-design"); assert.deepEqual(p.opened, [["/w/x", "start"]]);
  p.tr = { ...p.tr, design: "docs/decisions/x.md" }; p.h.tab = "plan"; assert.deepEqual(label(), ["Plan"]);
  p.tr = { ...p.tr, agents: [{ address: "t2", status: "working" }] }; assert.deepEqual(label(), ["Open tab"]); // no second agent beside one that works
  p.tr = { ...p.tr, agents: [], merged: true }; assert.deepEqual(label(), []); assert.deepEqual(walk(find(p.el, "rnx")), ["Remove worktree"]);
  p.tr = { ...p.tr, merged: false, run: { card: "t_own", state: "working" } }; assert.deepEqual(label(), []); // a run owns the worktree
});

test("native Home: the agent that removes a worktree starts on haiku"
````

**Step 2: see them fail.** Run the Verify command below. It must fail, and the output must show which tests fail. Do not filter the output.

**Step 3: the code.** Make edits 2 to 7.

Edit 2, `herdr/mods/forge/main.js`. Replace

````text
      const begin = (_cx, agent) => this.openAgent(tr.path, { skill: "start" }, { agent, track: tr });
````

with nothing (delete the line).

Edit 3, `herdr/mods/forge/main.js`. Replace

````text
.when(!live, (e) => e.child(h_flex().gap(4).items_center().child(this.button(t, `mk-${key}`, key === "design" ? "Brainstorm" : "Plan", begin, true)).children(this.agentMenu(`m-mk-${key}`, { on: this.on, track: tr }, begin))));
````

with

````text
.when(!live && act.step.kind !== "remove", (e) => e.child(nextButton(`mk-${key}`))); // the track's next step, as under NEXT STEP; a removal does not belong in an empty doc
````

Edit 4, `herdr/mods/forge/main.js`. Replace

````text
gh = this.repoUrl();
````

with

````text
gh = this.repoUrl();
    const nextButton = (id) => h_flex().gap(4).items_center().child(this.button(t, id, nx.label, nx.go, true)).children(this.agentMenu(`m-${id}`, nx.pick, nx.go)); // the track's next step with its agent picker; only where nx is set
````

Edit 5, `herdr/mods/forge/main.js`. Replace

````text
.child("NEXT")).child(h_flex().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go)))))
````

with

````text
.child("NEXT STEP")).child(nextButton("rnx"))))
````

Edit 6, `herdr/mods/forge/main.js`. Replace

````text
.when(nx, (e) => e.child(h_flex().flex_none().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go))))))
````

with

````text
.when(nx, (e) => e.child(nextButton("rnx").flex_none()))))
````

Edit 7, `herdr/mods/forge/AGENTS.md`. Replace

````text
The Start dialog has its own flag (`launching`).
````

with

````text
The Start dialog has its own flag (`launching`). An empty doc tab of the track pane draws the same button as NEXT STEP (`nextButton`); no button starts an agent in a worktree without the core's checks, except the one that resolves a save conflict (`save`).
````

**Step 4:** run the Verify command again: it passes. Commit the files named above.

**Verify:** `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/answer-rail.test.js herdr/mods/forge/load.test.js`

## Not in this plan

- The human's look at native Home in Herdr before the merge: the pull request body says what to look for.
- A tap memory that web Home and native Home share, a "Started" button and a Refresh button in the track pane: the design cuts them.
