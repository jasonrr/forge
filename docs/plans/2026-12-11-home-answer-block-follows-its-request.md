# Home's Answer block follows its request

**Goal:** In native Home, an open Answer block belongs to the request that the person opened. A later request never opens by itself. Each open request has a note field. The line that an answer printed stays with its own request or run. A draft with no usable name still gets a valid branch name.

**Design:** `docs/decisions/2026-12-11-home-answer-block-follows-its-request.md`

**Branch:** `fix/home-answer-block-follows-its-request`

**Verify the whole feature:** `node --input-type=module -e "$(sed -n '/^#--JS--$/,/^~~~~$/p' docs/decisions/2026-12-11-home-answer-block-follows-its-request.md | sed '1d;$d')" && node --test herdr/mods/forge/*.test.js home/*.test.js`

It runs the design's script and then all tests of both Homes. The script shows 8 faults at commit `2509045`. It must print `no fault`.

## Where each part of the design is

| Part of the design | Task |
|---|---|
| #448: the block opens by itself after the row left | 3 (Home), 4 (track pane) |
| #448, second way in: the row stays with no request for a while | 3, 4 |
| #130 edge 1: no note field for a request that comes later | 3, 4 |
| #130 edge 2: the line is under another row, and the slow answer takes the keyboard | 2 |
| #130 edge 3: picks by position | Not a bug. Task 3 adds a test that keeps it so. No code changes. |
| #130 edge 4: the branch name `feat/` | 1 |
| The human's note: the line is at its request, then under its run's row, until another block opens or Escape | 2, 4 |
| The script stops showing the failure | 3 runs it |
| A test that fails without the fix | 1, 2, 3, 4 |

## Choices this plan makes

- **The run has no row any more.** Then there is no row to put the line under. The line stays at the top of the list, as today. It is not drawn while another run's block is open, because it would look like that run's result.
- **Reply has the same fault in the same file.** A slow Reply also writes under another row, takes the keyboard, and empties another run's Reply field. Tasks 2 and 3 fix it too.
- **The track pane has the same fault.** Its REQUESTS list uses the same block state (`ask.open === "rail"`). Task 4 fixes it. That pane has no Escape key, so its button reads "Close" when only the line is left.
- **A new request that comes while the block is open joins the block.** The person sees it there. The block then stays open for it when the first request goes.

## Why custom code

- The behaviour must exist: the human chose to fix it.
- Most of it exists. The plan reuses `askKey` in `model.js`, the one `ask` object in `main.js`, and the `|| "work"` fallback of `branchFor` in `model.js`.
- No package helps. The fault is in how this view keeps its own state. Herdr's `InputState` holds one field's text and knows nothing of requests.
- The test stand-ins use `registerHooks` from `node:module`, which Node has built in. The design's script already uses it. A mock package would add a dependency, and this repository has none to install. CI has Node 24, which has `registerHooks`.

## Records followed

- `docs/learnings.md`, "home-answer-line-loses-row": state that must stay with a run follows the card, never the row key.
- `docs/learnings.md`, "home-core": no test runs `main.js`. So Task 2 adds a file that runs it.
- `docs/learnings.md`, the entry on a controlled gpui Popover: state for a row that left must be cleared in the render.
- `docs/decisions/2026-12-11-home-shows-the-engine-answer.md`: Home prints the engine's words. This plan changes no words of the engine.

## A render never makes a field

Today `main.js` makes a note field only at start or in a tap. Nobody knows if Herdr lets a render (the code that draws the screen) make or release one. If Herdr refuses, Home shows an error in place of its list. So this plan does not do it:

- The tap that opens the block makes the fields. It also makes one spare field of each kind: for a question, a permission and a review. `this.search` in `main.js` already works this way: it is made early and drawn later.
- A render only gives a spare to a request that comes later. It puts the field of a request that left on a list. The next tap releases it.
- Two requests of one kind can come before the next tap. Then the second shows a "Write a note" button. A tap on it makes its field. This is rare, and no typed text is lost.
- The stand-in field in `fake-herdr.js` (Task 2) throws an error if a render makes, changes or releases a field. So the Verify commands of Tasks 2, 3 and 4 fail if the code breaks this rule.

Not chosen: make the field in a timer or in a task that the render starts. `main.js` makes no field in either of these today, so that is not proved either.

## Not proved by a test

The tests use stand-ins for Herdr. They cannot prove real drawing or real keyboard focus. The plan adds no new kind of call to Herdr, so no step waits for a person to look.

## Task 1

**A draft with no usable name gets the branch `feat/work`**

**Exists because:** `draftBranch(null, "日本語")` gives `feat/`, which git refuses as a branch name, so the draft cannot start.

**Model:** haiku

**Files:**
- `herdr/mods/forge/model.js` (`draftBranch`)
- `herdr/mods/forge/model.test.js`

Web Home uses `model.js` too, so the Verify command also runs the tests in `home/` (`AGENTS.md`, Web Home).

**Interfaces:** `draftBranch(planText, slug)` keeps its arguments and still returns a string. `load.js` calls it. No other task uses it.

**Pattern to follow:** `branchFor` in `herdr/mods/forge/model.js` uses `|| "work"` when a title leaves an empty name.

**Rules:**
- Work from the repository root. Read `AGENTS.md` and `herdr/mods/forge/AGENTS.md` first.
- Node runs these files as they are. Install nothing. There is no build step.
- Put no AI attribution line in a commit message (`AGENTS.md`, Commits and PRs).

**Steps:**

1. In `herdr/mods/forge/model.test.js`, find this line:

```js
  assert.equal(draftBranch(null, "My_Feature v2"), "feat/my_feature-v2"); // the engine's branch rule takes lowercase only
```

Add these two lines directly after it:

```js
  assert.equal(draftBranch(null, "---"), "feat/work"); // nothing usable is left: the same name as branchFor
  assert.equal(draftBranch(null, "日本語"), "feat/work");
```

2. Run `node --test herdr/mods/forge/model.test.js`. It must fail with `feat/` in place of `feat/work`.

3. In `herdr/mods/forge/model.js`, in `draftBranch`, replace this text:

```js
.replace(/^[^a-z0-9]+/, "")}`;
```

with this text:

```js
.replace(/^[^a-z0-9]+/, "") || "work"}`;
```

4. Run the Verify command.

**Verify:** `node --input-type=module -e 'import { draftBranch } from "./herdr/mods/forge/model.js"; if (draftBranch(null, "---") !== "feat/work") process.exit(1)' && node --test herdr/mods/forge/model.test.js home/adapter.test.js home/answer.test.js home/backlog.test.js home/herdr-app.test.js home/reply.test.js home/server.test.js home/start.test.js`

## Task 2

**The printed line stays with its own run, and a slow command leaves the keyboard alone**

**Exists because:** a slow answer for one run prints its line under another run's row and takes the keyboard while the person types there.

**Model:** sonnet

**Files:**
- `herdr/mods/forge/fake-herdr.js` (new)
- `herdr/mods/forge/answer-line.test.js` (new)
- `herdr/mods/forge/main.js`

**Interfaces it gives to later tasks:**
- `this.ask.said` is `null` or `{ id, card, text, bad }`. `id` is the request's id, or `null` for a Reply. `card` is the run's card.
- `this.ask.typing` is `false`, or the id of the field that has the keyboard: a request's id, or the run's card for a Reply field.
- `this.ask.busy` is `null`, a request's id, or the run's card for a Reply.
- `keysBack(id)` gives the keyboard back to Home when the field of `id` is done.
- `fake-herdr.js` exports `herdr`, `cx`, `FIELD`, `REPLY`, `runRow`, `question`, `slowExec`, `drawing`, `walk`, `find`, `view` and `home`.
- `drawing(render)` runs one render. While it runs, the stand-in field throws if code makes, changes or releases a field.

**Pattern to follow:** `home/fake.js` is the fake for web Home's tests. The stand-ins come from the script in `docs/decisions/2026-12-11-home-answer-block-follows-its-request.md`.

**Rules:**
- Work from the repository root. Read `AGENTS.md` and `herdr/mods/forge/AGENTS.md` first.
- Node runs these files as they are. Install nothing. There is no build step.
- Put no AI attribution line in a commit message (`AGENTS.md`, Commits and PRs).
- In `main.js`, change only what the diff shows. The block still remembers its row after this task. That is the next change, not this one.

**What must be true after this task:**
- While the request is drawn in the open block, the line is directly after that request.
- When it is not drawn, the line is directly under the row of the same run.
- When the run has no row, the line is at the top of the list, but not while another row's block is open.
- The line goes away when the person opens or closes a block, or presses Escape. Escape works for the line with no block open.
- The end of a command takes the keyboard only when no other field and no terminal has it.

**Steps:**

1. Make `herdr/mods/forge/fake-herdr.js` with exactly this text:

```js
// Runs the real main.js in a test with no Herdr: only Herdr's own modules (gpui-kit, gpui-base, herdr) are stand-ins.
// It shows what Home draws, in order, as strings. It does not show real drawing or real keyboard focus.
// A render may not make, change or release a field (it is not known if Herdr allows that): the stand-in field throws while drawing() runs.
// From the script in docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import { registerHooks } from "node:module";

// What the stand-ins answer. exec: each command Home runs. terminal: the terminal that has the keyboard, or null. drawing: a render runs now.
export const herdr = globalThis.FAKE_HERDR = { exec: async () => ({ code: 0, stdout: "", stderr: "" }), terminal: null, drawing: false };
const STUB = `
export const mk = (extra = {}) => { const o = { kids: [], ...extra }; const p = new Proxy(o, { get(t, k) {
  if (k in t || typeof k === "symbol" || k === "then") return t[k];
  if (k === "child") return (c) => { t.kids.push(c); return p; };
  if (k === "children") return (c) => { t.kids.push(...c); return p; };
  if (k === "when") return (c, f) => { if (c) f(p); return p; };
  if (k === "on_click") return (f) => { t.click = f; return p; };
  if (k === "id") return (v) => { t.name = v; return p; };
  return () => p; } }); return p; };
export class View {}
export const div = () => mk(), svg = () => mk(), v_flex = () => mk(), h_flex = () => mk();
export const ScrollHandle = { new: () => ({ scroll_to_item() {} }) };
export const TextView = { markdown: (id, text) => mk({ kids: [text] }) };
const still = () => { if (globalThis.FAKE_HERDR.drawing) throw new Error("a render made, changed or released a field"); };
export const InputState = { new: (o) => { still(); const s = { ...o, v: "", ons: {}, released: false, on(e, f) { still(); s.ons[e] = f; }, value: () => s.v, set_value(v) { still(); s.v = v; }, release() { still(); s.released = true; }, focus() {} }; return s; } };
export const Input = { new: (state) => mk({ state }) };
export const TextareaState = InputState, EditorState = InputState, Textarea = Input, Editor = Input, Popover = { new: () => mk() };
const list = () => [];
export const spaces = list, panes = list, agents = list, knownAgents = list;
export const focused = () => ({ terminal: globalThis.FAKE_HERDR.terminal }), theme = () => ({}), settings = () => ({ font_family: "m" }), props = () => ({ view: "home" });
export const exec = (...a) => globalThis.FAKE_HERDR.exec(...a);
export const run = () => {}, home = () => "/h", appHome = () => "/h", openOverlay = run, closeOverlay = run, setShared = run, setBadge = run, shared = () => ({});
export const readTextFile = async () => "", writeTextFile = run, watchFolder = run;
`;
registerHooks({
  resolve: (s, c, n) => (["gpui-kit", "gpui-base", "herdr"].includes(s) ? { url: "stub:herdr", format: "module", shortCircuit: true } : n(s, c)),
  load: (u, c, n) => (u === "stub:herdr" ? { format: "module", source: STUB, shortCircuit: true } : n(u, c)),
});
const { default: Forge } = await import("./main.js"), M = await import("./model.js"); // after the hooks: a static import would load first

export const cx = { notify() {}, stop_propagation() {}, spawn: (f) => f(cx) };
export const FIELD = "[field or type an answer]", REPLY = "[field message to the agent]";
export const runRow = (card, over = {}) => ({ card, branch: `fix/${card}`, repo: "o/forge", worktree: null, state: "waiting", text: "waits", title: `Run ${card}`, updated_at: 1, ...over });
export const question = (id, card, n = 1) => ({ id, kind: "question", run_card: card, questions: Array.from({ length: n }, (_, i) => ({ text: `${id} text ${i}` })), choices: Array.from({ length: n }, () => ["A", "B"]) });
// A command that ends when the test says so: `const end = slowExec(); const p = v.h.sendAnswer(…); end("printed"); await p;`
export const slowExec = () => { let done; herdr.exec = () => new Promise((r) => { done = r; }); return (stdout, code = 0) => done({ code, stdout, stderr: "" }); };
// Runs one render of a view: every test that calls a render method calls it through this.
export const drawing = (render) => { herdr.drawing = true; try { return render(); } finally { herdr.drawing = false; } };
// Every string and field in an element, top to bottom.
export const walk = (e, out = []) => { if (e == null) return out; if (typeof e === "string") out.push(e); else if (Object.hasOwn(e, "state")) out.push(`[field ${e.state.placeholder}]`); else if (e.kids) e.kids.forEach((k) => walk(k, out)); return out; };
// The element whose id is `name`.
export const find = (e, name) => (e?.name === name ? e : (e?.kids ?? []).reduce((a, k) => a ?? (typeof k === "object" ? find(k, name) : undefined), undefined));
// A view with the block state and a keyboard handle that counts (h.focused: how often the view took the keyboard).
export function view(over = {}) {
  const h = Object.create(Forge.prototype);
  h.initAsk(); Object.assign(h, { cur: null, order: [], doneOpen: false, scroll: { scroll_to_item() {} }, w: 0, root: null, on: null, focused: 0, keys: { focus() { h.focused++; } }, ...over });
  return h;
}
// A Home view over one machine's engine status, through the real runs, homeGroups and homeRow. Set v.box.status to change what the engine says.
export function home(status) {
  const box = { status }, h = view();
  h.core = { loaded: true, repos: [], force: false, loadMuster: async () => {}, knownRepos: () => [], homeLanes: () => {
    const st = M.runs({ api: 3, blocked: [], ...box.status }, "files"); if (!st.ok) throw new Error(st.error);
    const g = M.homeGroups({ repos: [], now: 1e12, muster: { "": st }, merged: [], assigned: [], paused: [] });
    return { errs: [], musterErrs: [], lanes: g.map((l) => ({ key: l.key, title: l.title, count: l.items.length, rows: l.items.map((it) => ({ ...M.homeRow(l.key, it, 1e12), on: null, run: it.run ?? null, item: it })) })) }; } };
  h.hereRepo = () => null; h.syncBadge = () => {};
  const draw = () => walk(drawing(() => h.renderHome(cx))), row = (card) => h.order.find((r) => r.run?.card === card);
  return { h, box, draw, row, open: (card) => row(card).act.go(cx), q: (id) => h.order.flatMap((r) => r.requests ?? []).find((q) => q.id === id) };
}
```

2. Make `herdr/mods/forge/answer-line.test.js` with exactly this text:

```js
// Where Home draws the line that an answer or a Reply printed, and who has the keyboard when a slow command ends.
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, question, slowExec, home, REPLY } from "./fake-herdr.js";

const LINE = "PRINTED LINE";
const prints = (code = 0) => { herdr.exec = async () => ({ code, stdout: LINE, stderr: "" }); };
const two = () => home({ runs: [runRow("t_1"), runRow("t_2")], requests: [question("q1", "t_1"), question("q2", "t_2")] });
const pick = (v, id) => v.h.sendAnswer(v.q(id), null, { picks: ["A"] }, cx);
const between = (d, line, a, b) => { const i = d.indexOf(line); assert.ok(i > d.indexOf(a), `${line} is after ${a}: ${d}`); assert.ok(i < d.indexOf(b), `${line} is before ${b}: ${d}`); assert.equal(d.filter((x) => x === line).length, 1); };

test("the line is at its request while that request is open", async () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1"), question("q2", "t_1")] });
  v.draw(); v.open("t_1"); v.draw(); prints(1); await pick(v, "q1");
  between(v.draw(), LINE, "q1 text 0", "q2 text 0");
});
test("the request is gone: the line is under the row of the same run", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_1"), runRow("t_2")], requests: [question("q2", "t_2")] };
  between(v.draw(), LINE, "Run t_1", "Run t_2");
});
test("the request is gone, another of the same run is open: the line is under the row, not at the other request", async () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1"), question("q2", "t_1")] });
  v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_1")], requests: [question("q2", "t_1")] };
  between(v.draw(), LINE, "Run t_1", "q2 text 0");
});
test("the run left the lists: the line still shows, and Escape takes it away", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_2")], requests: [question("q2", "t_2")] };
  assert.ok(v.draw().includes(LINE));
  assert.equal(v.h.homeKey({ keystroke: "escape" }, cx), true);
  assert.ok(!v.draw().includes(LINE));
  assert.equal(v.h.homeKey({ keystroke: "escape" }, cx), false); // nothing left to close: Escape is not Home's
});
test("opening another block takes the line away", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_1"), runRow("t_2")], requests: [question("q2", "t_2")] };
  v.draw(); v.open("t_2");
  assert.ok(!v.draw().includes(LINE));
});
test("a slow answer that ends under another open block: its line is with its own run only, and Escape takes it away with no block open", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); const end = slowExec(), slow = pick(v, "q1");
  v.open("t_2"); v.draw(); end(LINE, 1); await slow;
  between(v.draw(), LINE, "Run t_1", "Run t_2"); // t_1 is still in the lists
  v.box.status = { runs: [runRow("t_2")], requests: [question("q2", "t_2")] };
  const d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.ok(!d.includes(LINE)); // t_1 left: never beside q2
  v.open("t_2"); assert.ok(!v.draw().includes(LINE)); // closing a block takes the line away too
  Object.assign(v.h.ask, { open: null, said: { id: "q1", card: "t_1", text: LINE, bad: true } });
  assert.ok(v.draw().includes(LINE)); v.h.homeKey({ keystroke: "escape" }, cx); assert.ok(!v.draw().includes(LINE));
});
test("the end of a slow answer leaves the keyboard with the field or the terminal the person uses", async () => {
  let v = two(); v.draw(); v.open("t_1"); v.draw(); let end = slowExec(), slow = pick(v, "q1");
  v.open("t_2"); v.draw(); v.h.ask.notes.q2.ons.focus(); end(LINE); await slow;
  assert.equal(v.h.ask.typing, "q2"); assert.equal(v.h.focused, 0);
  v = two(); v.draw(); v.open("t_1"); v.draw(); end = slowExec(); slow = pick(v, "q1");
  herdr.terminal = "x"; end(LINE); await slow; herdr.terminal = null;
  assert.equal(v.h.focused, 0);
});
test("an answer typed in its own field gives the keyboard back to Home", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); const s = v.h.ask.notes.q1; s.ons.focus(); s.v = "yes"; prints();
  await v.h.sendAnswer(v.q("q1"), null, { text: s.value() }, cx);
  assert.equal(v.h.ask.typing, false); assert.equal(v.h.focused, 1);
});
test("the blur of one field does not clear the focus of the next", () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1"), question("q2", "t_1")] }); v.draw(); v.open("t_1");
  const { q1, q2 } = v.h.ask.notes; q1.ons.focus(); q2.ons.focus(); q1.ons.blur();
  assert.equal(v.h.ask.typing, "q2");
});
test("the end of one answer does not stop the spinner of another", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); const end1 = slowExec(), first = pick(v, "q1");
  v.open("t_2"); v.draw(); const end2 = slowExec(), second = pick(v, "q2");
  end1(LINE); await first; assert.equal(v.h.ask.busy, "q2");
  end2(LINE); await second; assert.equal(v.h.ask.busy, null);
});
test("Reply: the line is at its field, and a slow Reply leaves another run's Reply field alone", async () => {
  const runs = [runRow("t_1", { reply: true }), runRow("t_2", { reply: true })], v = home({ runs, requests: [] });
  v.draw(); v.open("t_1"); prints(); await v.h.sendReply(v.row("t_1").run, null, "go on", cx);
  let d = v.draw(); between(d, LINE, REPLY, "Run t_2");
  const end = slowExec(), slow = v.h.sendReply(v.row("t_1").run, null, "go on", cx);
  v.open("t_2"); v.draw(); const field = v.h.ask.notes.reply; field.ons.focus(); field.v = "half a mess";
  assert.ok(v.draw().includes(REPLY)); // t_1 sends: t_2's field is not a spinner
  end(LINE); await slow;
  assert.equal(field.v, "half a mess"); assert.equal(v.h.ask.typing, "t_2"); assert.equal(v.h.focused, 1); // 1: the first Reply, which ended in its own block
  d = v.draw(); between(d, LINE, "Run t_1", "Run t_2");
});
```

3. Run `node --test herdr/mods/forge/answer-line.test.js`. Seven tests must fail. These four pass already, because they hold behaviour that must stay: "the request is gone: the line is under the row of the same run", "the run left the lists", "opening another block takes the line away" and "an answer typed in its own field". If no test runs, the new file has a load error: fix that first.

4. Change `herdr/mods/forge/main.js` as this diff shows. A line that starts with `-` goes away. A line that starts with `+` is new. Find each place by its text: the line numbers can be a little off.

```diff
--- a/herdr/mods/forge/main.js
+++ b/herdr/mods/forge/main.js
@@ -259,5 +259,5 @@
     if (!open) for (const q of reqs) if (q.backend === "files" && (q.kind === "permission" || q.questions.length === 1)) {
       const s = this.ask.notes[q.id] = InputState.new({ placeholder: q.kind === "permission" ? "reason, if you deny" : q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back" });
-      s.on("focus", () => { this.ask.typing = true; }); s.on("blur", () => { this.ask.typing = false; });
+      s.on("focus", () => { this.ask.typing = q.id; }); s.on("blur", () => { if (this.ask.typing === q.id) this.ask.typing = false; });
       s.on("submit", (_e, cx) => { if (q.kind !== "permission") cx.spawn((cx) => this.sendAnswer(q, on, { text: s.value() }, cx)); });
     }
@@ -271,20 +271,27 @@
     if (!open) {
       const s = this.ask.notes.reply = InputState.new({ placeholder: "message to the agent" });
-      s.on("focus", () => { this.ask.typing = true; }); s.on("blur", () => { this.ask.typing = false; });
+      s.on("focus", () => { this.ask.typing = run.card; }); s.on("blur", () => { if (this.ask.typing === run.card) this.ask.typing = false; });
       s.on("submit", (_e, cx) => { cx.spawn((cx) => this.sendReply(run, on, s.value(), cx)); });
     }
     cx.notify();
   }
-  // Runs one Reply (`muster reply`); its printed line stays under the row. The field is emptied after a send that worked.
-  async sendReply(run, on, text, cx) {
-    const a = replyArgv(run, text), say = (t, bad) => { this.ask.said = { text: t, bad }; };
+  // The field of `id` (a request's id, or a run's card for its Reply field) left the screen, maybe without a blur: Home's keys work again.
+  // A slow command must not take the keyboard from another field, or from a terminal, that the person uses now.
+  keysBack(id) {
+    if (this.ask.typing && this.ask.typing !== id) return;
+    this.ask.typing = false;
+    if (!focused()?.terminal) this.keys?.focus();
+  }
+  // Runs one Reply (`muster reply`); its printed line stays with the run (askSaid). The field is emptied after a send that worked.
+  async sendReply(run, on, text, cx) {
+    const a = replyArgv(run, text), field = this.ask.notes.reply, say = (t, bad) => { this.ask.said = { id: null, card: run.card, text: t, bad }; };
     if (a.error) { say(a.error, true); cx.notify(); return; }
-    this.ask.busy = "reply"; cx.notify();
+    this.ask.busy = run.card; cx.notify();
     try {
       const [cmd, args] = musterCmd("files", a.argv), r = await exec(cmd, args, { on, timeout: 60000 });
       say([r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the reply command exited ${r.code}`, r.code !== 0);
-      if (r.code === 0) this.ask.notes.reply?.set_value("");
+      if (r.code === 0 && field && this.ask.notes.reply === field) field.set_value(""); // another run's Reply field may be open by now
     } catch (e) { say(`The reply could not be sent: ${e?.message ?? e}`, true); }
-    finally { this.ask.typing = false; this.keys?.focus(); try { await this.core.loadMuster(on, callOf(cx), true); } finally { this.ask.busy = null; cx.notify(); } } // the busy spinner replaces the focused field without a blur: give the keys back
+    finally { this.keysBack(run.card); try { await this.core.loadMuster(on, callOf(cx), true); } finally { if (this.ask.busy === run.card) this.ask.busy = null; cx.notify(); } } // the busy spinner replaces the focused field without a blur: give the keys back
   }
   // The Reply line under an open row: the field and Send, or a spinner while it sends.
@@ -292,11 +299,11 @@
     const k = tokens(), s = this.ask.notes.reply, box = v_flex().gap(6).py(6).pl(32).pr(8).min_w(0).flex_none();
     if (!s) return null;
-    if (this.ask.busy === "reply") return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
+    if (this.ask.busy === run.card) return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
     return box.child(h_flex().gap(6).items_center().child(Field(s)).child(Button("reply-send", { label: "Send", size: "sm", onClick: (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendReply(run, on, s.value(), cx)); } })));
   }
-  // Runs one answer on the files backend (no button is drawn for a hermes request). What the engine printed stays under the row while its
-  // block is open: after a success, a failed merge or "already answered or ended" the request itself is gone from the next status.
+  // Runs one answer on the files backend (no button is drawn for a hermes request). What the engine printed is kept with the request's id and its
+  // run's card (askSaid): after a success, a failed merge or "already answered or ended" the request itself is gone from the next status.
   async sendAnswer(q, on, input, cx) {
-    const a = answerArgv(q, input), say = (text, bad) => { this.ask.said = { text, bad }; };
+    const a = answerArgv(q, input), say = (text, bad) => { this.ask.said = { id: q.id, card: q.run_card, text, bad }; };
     if (a.error) { say(a.error, true); cx.notify(); return; }
     this.ask.busy = q.id; this.ask.confirm = null; this.ask.confirmJ = null; cx.notify();
@@ -305,5 +312,5 @@
       say([r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the answer command exited ${r.code}`, r.code !== 0);
     } catch (e) { say(`The answer could not be sent: ${e?.message ?? e}`, true); }
-    finally { this.ask.typing = false; this.keys?.focus(); try { await this.core.loadMuster(on, callOf(cx), true); } finally { this.ask.busy = null; cx.notify(); } } // the focused note field may vanish with the answered request without a blur: give the keys back
+    finally { this.keysBack(q.id); try { await this.core.loadMuster(on, callOf(cx), true); } finally { if (this.ask.busy === q.id) this.ask.busy = null; cx.notify(); } } // the focused note field may vanish with the answered request without a blur: give the keys back
   }
   // Archive button: the first tap arms that run (10 s), the second runs `muster card archive <card>` and rereads status. A failure shows in Home's warnings.
@@ -317,5 +324,6 @@
     await this.core.loadMuster(on, callOf(cx), true); cx.notify();
   }
-  // The last answer's line, drawn under the open blocks: in tokens().blocked when `bad`, else muted. null: nothing was sent yet.
+  // The last answer's or Reply's line: in tokens().blocked when `bad`, else muted. null: nothing was sent yet. renderHome draws it at its request
+  // (said.id), else under the row of the same run (said.card), until the person opens another block or presses Escape.
   askSaid() { const s = this.ask.said, k = tokens(); return s ? div().pl(32).py(2).text_size(TEXT.sm).text_color(s.bad ? k.blocked : k.mutedFg).child(s.text) : null; }
   // One request as a block under its row: the question or review card, one button per choice, and (files backend) a note field.
@@ -452,5 +460,5 @@
     if (this.menu) return false; // an open launch menu has the keyboard: Enter must not run the selected row's action behind it
     if (this.ask.typing) return false; // a note field has the keyboard
-    if (this.ask.open && e.keystroke === "escape") { this.toggleAsk(this.ask.open, [], this.ask.on, cx); this.keys.focus(); return true; }
+    if ((this.ask.open || this.ask.said) && e.keystroke === "escape") { this.toggleAsk(this.ask.open, [], this.ask.on, cx); this.keys.focus(); return true; }
     const order = this.order ?? [], i = Math.max(0, order.findIndex((r) => r.key === this.cur)), r = order[i];
     const move = (n) => { const to = order[Math.max(0, Math.min(order.length - 1, n))]; if (to) { this.cur = to.key; this.reveal = true; } };
@@ -535,6 +543,6 @@
     const openBacklog = (r) => openOverlay({ mod: "forge", props: { view: "backlog", root: r.root, on: r.on }, kind: "dialog", width: BACKLOG[0], height: BACKLOG[1] }); // a window over Home, as Start work is
     const kids = [], at = {}; // the scroll area's direct children, and each row's index among them (scroll_to_item counts direct children)
-    const drawn = new Set(lanes.flatMap((l) => (l.key === "done" && !this.doneOpen ? [] : l.rows.map((r) => r.key))));
-    if (this.ask.open && this.ask.open !== "rail" && !drawn.has(this.ask.open)) { const said = this.askSaid(); if (said) kids.push(said); } // the answered row left the lists: its result line still shows (Escape closes it)
+    const said = this.ask.said, saidRow = said && order.find((r) => r.run?.card === said.card); // order holds exactly the rows drawn below
+    if (said && !saidRow && !order.some((r) => r.key === this.ask.open)) kids.push(this.askSaid()); // the run left the lists: its line still shows, but never beside another run's open block (Escape closes it)
     for (const l of lanes) {
       const folded = l.key === "done" && !this.doneOpen;
@@ -547,5 +555,9 @@
       if (l.key === "backlog" && !l.loading && !l.rows.length) kids.push(note("No open issues."));
       if (!folded) for (const r of l.rows) { at[r.key] = kids.length; kids.push(rowEl(r));
-        if (this.ask.open === r.key) { if (this.ask.reply && !r.requests?.length) kids.push(this.replyBlock(this.ask.reply, r.on) ?? div()); else for (const q of r.requests ?? []) kids.push(this.requestBlock(q, r.on, r.run)); const said = this.askSaid(); if (said) kids.push(said); } }
+        const open = this.ask.open === r.key, reply = open && this.ask.reply && !r.requests?.length ? this.ask.reply : null, reqs = open && !reply ? r.requests ?? [] : [];
+        const inBlock = said && (reply ? !said.id && said.card === reply.card : reqs.some((q) => q.id === said.id)); // the line's own request (or Reply field) is drawn: the line goes there
+        if (r === saidRow && !inBlock) kids.push(this.askSaid());
+        if (reply) { kids.push(this.replyBlock(reply, r.on) ?? div()); if (inBlock) kids.push(this.askSaid()); }
+        for (const q of reqs) { kids.push(this.requestBlock(q, r.on, r.run)); if (q.id === said?.id) kids.push(this.askSaid()); } }
       if (l.key === "backlog" && l.count > l.rows.length) kids.push(note(`${l.count - l.rows.length} more in the backlog`));
     }
```

5. Run the Verify command.

**Verify:** `test -f herdr/mods/forge/answer-line.test.js && node --test herdr/mods/forge/answer-line.test.js herdr/mods/forge/contract.test.js herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js`

## Task 3

**The block closes when its requests are gone, and each open request has a note field**

**Exists because:** the open block remembers a row, so a later request of the same run opens by itself with an old line and no note field (#448, #130 edge 1).

**Model:** sonnet

**Files:**
- `herdr/mods/forge/answer-block.test.js` (new)
- `herdr/mods/forge/main.js`
- `herdr/mods/forge/AGENTS.md`

**Interfaces it takes (already in the code):**
- `herdr/mods/forge/fake-herdr.js` runs the real `main.js` in a test. This task uses its `herdr`, `cx`, `runRow`, `question`, `find`, `home`, `FIELD` and `REPLY`. Its stand-in field throws if a render makes, changes or releases a field.
- `this.ask.said` is `null` or `{ id, card, text, bad }`. It is drawn by its own id and card, so it does not need an open block.
- `this.ask.typing` is `false` or the id of the field that has the keyboard.

**Interfaces it gives to the next task:**
- `this.ask.ids`: the ids of the requests that the open block draws.
- `closeAsk()` closes the block and keeps `said` and `busy`. It may run in a render.
- `makeFields(reqs)` makes the missing note fields and one spare of each kind. `freeFields()` releases the fields of requests that left. Both run only in a tap or key handler.
- `holdRequests(reqs)` may run in a render. It gives a spare field to a request that has none.
- `syncAsk(row)` runs in a render, before the block is drawn. `row` is any object with `requests`, or nothing when the row left.

**Pattern to follow:** `renderHome` already repairs state that the new data made old: see `this.cur` and `askKey` there. `askKey` in `model.js` stays as it is. It still returns the old key when the run's row is gone, and `syncAsk` then closes the block, so its test in `model.test.js` does not change.

**Rules:**
- Work from the repository root. Read `AGENTS.md` and `herdr/mods/forge/AGENTS.md` first.
- Node runs these files as they are. Install nothing. There is no build step.
- Put no AI attribution line in a commit message (`AGENTS.md`, Commits and PRs).
- `syncAsk` runs inside a render. Do not call `cx.notify()` in it.
- A render must not call `InputState.new`, and must not call `on`, `set_value` or `release` on a field. It is not known if Herdr allows that. If a test says "a render made, changed or released a field", fix `main.js`, not the stand-in.
- Keep the text that the person typed: never make a second field for a request that has one.

**Steps:**

1. Make `herdr/mods/forge/answer-block.test.js` with exactly this text:

```js
// The open Answer block belongs to the requests the person opened, not to the row it is drawn under.
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, question, find, home, FIELD, REPLY } from "./fake-herdr.js";

const LINE = "PRINTED LINE";
const one = (...ids) => ({ runs: [runRow("t_1")], requests: ids.map((id) => question(id, "t_1")) });
const opened = (...ids) => { const v = home(one(...ids)); v.draw(); v.open("t_1"); v.draw(); return v; };
const answer = async (v, id) => { herdr.exec = async () => ({ code: 0, stdout: LINE, stderr: "" }); await v.h.sendAnswer(v.q(id), null, { picks: ["A"] }, cx); };
const fields = (d) => d.filter((x) => x === FIELD).length;

test("#448: the row left the lists: the block is closed, its line stays, and a later request of the run does not open by itself", async () => {
  const v = opened("q1"), field = v.h.ask.notes.q1; await answer(v, "q1");
  v.box.status = { runs: [], requests: [] };
  assert.ok(v.draw().includes(LINE)); assert.equal(v.h.ask.open, null); assert.equal(v.h.ask.card, null); assert.equal(field.released, false); // a render releases nothing
  v.box.status = one("q2"); const d = v.draw();
  assert.ok(!d.includes("q2 text 0")); assert.ok(d.indexOf(LINE) > d.indexOf("Run t_1")); // the old line, under its run's row
  v.open("t_1"); const e = v.draw(); assert.ok(e.includes("q2 text 0")); assert.equal(fields(e), 1); assert.ok(!e.includes(LINE));
  assert.equal(field.released, true); // the next tap does
});
test("#448: the same when the row stays with no request for a while", async () => {
  const v = opened("q1"); await answer(v, "q1");
  v.box.status = { runs: [runRow("t_1", { state: "working" })], requests: [] };
  assert.ok(v.draw().includes(LINE)); assert.ok(v.row("t_1")); assert.equal(v.h.ask.open, null);
  v.box.status = one("q2"); assert.ok(!v.draw().includes("q2 text 0"));
});
test("#448: the same when the next status has a new request in place of the old one", () => {
  const v = opened("q1"); v.box.status = one("q2");
  assert.ok(!v.draw().includes("q2 text 0")); assert.equal(v.h.ask.open, null);
});
test("#130: a request that comes while the block is open gets its own field, and typed text stays", () => {
  const v = opened("q1"), field = v.h.ask.notes.q1; field.v = "half an ans";
  v.box.status = one("q1", "q2"); const d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.equal(fields(d), 2);
  v.draw(); assert.equal(v.h.ask.notes.q1, field); assert.equal(field.v, "half an ans"); assert.equal(field.released, false);
  v.box.status = one("q2"); assert.ok(v.draw().includes("q2 text 0")); // the person saw q2 in the open block: it stays open
  assert.deepEqual(Object.keys(v.h.ask.notes), ["q2"]); assert.equal(field.released, false);
  v.open("t_1"); assert.equal(v.h.ask.open, null); assert.equal(field.released, true); assert.deepEqual(v.h.ask.dropped, []); // closing releases all of them
});
test("#130: a new field sends the answer of its own request", async () => {
  const v = opened("q1"); v.box.status = one("q1", "q2"); v.draw();
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args.join(" ")); return { code: 0, stdout: LINE, stderr: "" }; };
  const s = v.h.ask.notes.q2; s.v = "yes"; await s.ons.submit({}, cx);
  assert.equal(seen.length, 1); assert.match(seen[0], /q2/);
});
test("two requests that come before the next tap: the first takes the spare field, the second gets its field from a button", async () => {
  const v = opened("q1"); v.box.status = one("q1", "q2", "q3"); let d = v.draw();
  assert.ok(d.includes("q3 text 0")); assert.equal(fields(d), 2); assert.equal(v.h.ask.notes.q3, undefined);
  const kept = v.h.ask.notes.q2; kept.v = "half an ans";
  find(v.h.requestBlock(v.q("q3"), null), "rq-q3-write").click({}, cx);
  d = v.draw(); assert.equal(fields(d), 3); assert.equal(v.h.ask.notes.q2, kept); assert.equal(kept.v, "half an ans");
  assert.equal(find(v.h.requestBlock(v.q("q3"), null), "rq-q3-write"), undefined); // the button is gone
  v.box.status = one("q1", "q2", "q3", "q4"); assert.equal(fields(v.draw()), 4); // that tap made a new spare too
});
test("a later request gets the field of its own kind", () => {
  const v = opened("q1"), late = (id, over) => ({ ...question(id, "t_1"), ...over });
  v.box.status = { runs: [runRow("t_1")], requests: [question("q1", "t_1"), late("p1", { kind: "permission", questions: [], choices: [] }), late("b1", { kind: "build" })] };
  const d = v.draw(); assert.ok(d.includes("[field reason, if you deny]")); assert.ok(d.includes("[field or type what to change: it is sent back]")); assert.equal(fields(d), 1);
});
test("a request with many questions has no note field and no button for one", () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1", 2)] }); v.draw(); v.open("t_1");
  assert.equal(fields(v.draw()), 0); assert.equal(find(v.h.requestBlock(v.q("q1"), null), "rq-q1-write"), undefined);
});
test("a focused field whose request left gives Home's keys back, and only that field", () => {
  const v = opened("q1", "q2"); v.h.ask.notes.q1.ons.focus(); v.box.status = one("q2"); v.draw(); assert.equal(v.h.ask.typing, false);
  const w = opened("q1", "q2"); w.h.ask.notes.q2.ons.focus(); w.box.status = one("q2"); w.draw(); assert.equal(w.h.ask.typing, "q2");
});
test("#130: a pick is kept by request id, then question", () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1", 2), question("q2", "t_1", 2)] }); v.draw(); v.open("t_1");
  find(v.h.requestBlock(v.q("q1"), null), "rq-q1-1-1").click({ }, cx);
  const p = v.h.ask.picks; assert.equal(p.q1[1], "B"); assert.equal(p.q1[0], undefined); assert.equal(p.q2, undefined);
});
test("a request that comes while a Reply field is open does not open by itself", () => {
  const v = home({ runs: [runRow("t_1", { reply: true })], requests: [] }); v.draw(); v.open("t_1"); assert.ok(v.draw().includes(REPLY));
  v.box.status = one("q1"); const d = v.draw();
  assert.ok(!d.includes("q1 text 0")); assert.ok(!d.includes(REPLY)); assert.equal(v.h.ask.open, null);
});
test("the block follows its run to the row's new key", () => {
  const v = opened("q1"), key = v.h.ask.open; v.h.ask.open = "t::/wt/gone";
  assert.ok(v.draw().includes("q1 text 0")); assert.equal(v.h.ask.open, key);
});
```

2. Run `node --test herdr/mods/forge/answer-block.test.js`. Nine tests must fail. These three pass already, because they hold behaviour that must stay: "a pick is kept by request id", "a request with many questions has no note field" and "the block follows its run to the row's new key".

3. Change `herdr/mods/forge/main.js` as this diff shows. A line that starts with `-` goes away. A line that starts with `+` is new. Find each place by its text: the line numbers can be a little off.

```diff
--- a/herdr/mods/forge/main.js
+++ b/herdr/mods/forge/main.js
@@ -18,4 +18,7 @@
 const NONE = "#00000000"; // gpui takes only #rgb/#rrggbb/#rrggbbaa literals — never "transparent"
 const alpha = (c, aa) => (/^#[0-9a-f]{6}$/i.test(c) ? c + aa : c);
+// A request's note field: the placeholder of each kind, and the kind a request takes (null: no field, its answer is in its buttons or its chat channel).
+const NOTES = { permission: "reason, if you deny", question: "or type an answer", change: "or type what to change: it is sent back" };
+const noteKind = (q) => (q.backend !== "files" || (q.kind !== "permission" && q.questions.length !== 1) ? null : NOTES[q.kind] ? q.kind : "change");
 
 // Where the person is: the space, the focused pane, or a terminal pane in the same tab. Read once at init by the views opened without a root (init: this.here), and on clicks.
@@ -251,23 +254,57 @@
 
   // --- actions: every write is an agent's or the person's, never the panel's bookkeeping ---
-  initAsk() { this.ask = { open: null, card: null, on: null, notes: {}, reply: null, picks: {}, busy: null, said: null, confirm: null, confirmJ: null, typing: false }; }
+  // open: the key under which a block is open. ids: the requests that block draws. said: the last printed line (askSaid). typing: whose field has the keyboard (keysBack), or false.
+  // spare, dropped: see makeFields.
+  initAsk() { this.ask = { open: null, card: null, on: null, ids: [], notes: {}, spare: {}, dropped: [], reply: null, picks: {}, busy: null, said: null, confirm: null, confirmJ: null, typing: false }; }
+  // Closes the open block. The printed line (said) and a running command (busy) stay: neither belongs to the block.
+  closeAsk() {
+    this.ask.dropped.push(...Object.values(this.ask.notes), ...Object.values(this.ask.spare).map((f) => f.s));
+    Object.assign(this.ask, { open: null, card: null, ids: [], notes: {}, spare: {}, reply: null, picks: {}, confirm: null, confirmJ: null, typing: false });
+  }
   // Opens or closes the request blocks under `key` (a Home row's key, or "rail" in a track pane).
   toggleAsk(key, reqs, on, cx) {
     const open = this.ask.open === key;
-    for (const s of Object.values(this.ask.notes)) s.release();
-    Object.assign(this.ask, { open: open ? null : key, card: open ? null : reqs[0]?.run_card ?? null, on, notes: {}, reply: null, picks: {}, said: null, confirm: null, confirmJ: null, typing: false });
-    if (!open) for (const q of reqs) if (q.backend === "files" && (q.kind === "permission" || q.questions.length === 1)) {
-      const s = this.ask.notes[q.id] = InputState.new({ placeholder: q.kind === "permission" ? "reason, if you deny" : q.kind === "question" ? "or type an answer" : "or type what to change: it is sent back" });
-      s.on("focus", () => { this.ask.typing = q.id; }); s.on("blur", () => { if (this.ask.typing === q.id) this.ask.typing = false; });
-      s.on("submit", (_e, cx) => { if (q.kind !== "permission") cx.spawn((cx) => this.sendAnswer(q, on, { text: s.value() }, cx)); });
-    }
+    this.closeAsk(); this.freeFields(); Object.assign(this.ask, { on, said: null });
+    if (!open) { Object.assign(this.ask, { open: key, card: reqs[0]?.run_card ?? null }); this.makeFields(reqs); this.holdRequests(reqs); }
     cx.notify();
   }
+  // It is not known if Herdr lets a render make or release a field, so only a tap or a key does: makeFields and freeFields run in a handler, never in a render.
+  // makeFields gives each of `reqs` its note field and keeps one spare of each kind. A render hands a spare to a request that comes later (holdRequests)
+  // and puts the field of a request that left in `dropped`, which the next tap releases.
+  makeFields(reqs) {
+    const { notes, spare } = this.ask;
+    const make = (kind, q = null) => {
+      const f = { q, s: InputState.new({ placeholder: NOTES[kind] }) }, { s } = f; // f.q: the request this field answers, null while it is a spare
+      s.on("focus", () => { this.ask.typing = f.q.id; }); s.on("blur", () => { if (f.q && this.ask.typing === f.q.id) this.ask.typing = false; });
+      s.on("submit", (_e, cx) => { if (f.q.kind !== "permission") cx.spawn((cx) => this.sendAnswer(f.q, this.ask.on, { text: s.value() }, cx)); });
+      return f;
+    };
+    for (const q of reqs) if (noteKind(q) && !notes[q.id]) notes[q.id] = make(noteKind(q), q).s;
+    for (const kind of Object.keys(NOTES)) spare[kind] ??= make(kind);
+  }
+  freeFields() { for (const s of this.ask.dropped.splice(0)) s.release(); }
+  // The open block draws `reqs`. Runs in a render too: a request without a note field takes the spare of its kind. With no spare left (two of one kind came since
+  // the last tap) its block shows a "Write a note" button, which makes the field (requestBlock).
+  holdRequests(reqs) {
+    const { notes, spare, dropped } = this.ask, ids = this.ask.ids = reqs.map((q) => q.id);
+    for (const id of Object.keys(notes)) if (!ids.includes(id)) { dropped.push(notes[id]); delete notes[id]; if (this.ask.typing === id) this.ask.typing = false; } // it left without a blur (answered elsewhere): give Home's keys back
+    for (const q of reqs) { const f = notes[q.id] ? null : spare[noteKind(q)]; if (f) { f.q = q; notes[q.id] = f.s; delete spare[noteKind(q)]; } }
+  }
+  // Each render, before the block is drawn: the block belongs to the requests the person opened, not to the row. row: the row (or track) it is open
+  // under, null when that left. It closes when none of its requests is left, so a later request never opens by itself. A request that comes while
+  // one of them is still open joins the block.
+  syncAsk(row) {
+    if (!this.ask.open) return;
+    const reqs = row?.requests ?? [];
+    if (!row || (this.ask.reply ? reqs.length : !reqs.some((q) => this.ask.ids.includes(q.id)))) this.closeAsk();
+    else if (!this.ask.reply) this.holdRequests(reqs);
+    else if (!row.reply) this.ask.typing = false; // the Reply button left the row: give Home's keys back
+  }
   // Opens or closes the Reply field under `key`: one line typed into the terminal of a Full access run's agent. It shares the block state of toggleAsk.
   toggleReply(key, run, on, cx) {
     const open = this.ask.open === key;
-    for (const s of Object.values(this.ask.notes)) s.release();
-    Object.assign(this.ask, { open: open ? null : key, card: open ? null : run.card, on, notes: {}, reply: open ? null : run, picks: {}, said: null, confirm: null, confirmJ: null, typing: false });
+    this.closeAsk(); this.freeFields(); Object.assign(this.ask, { on, said: null });
     if (!open) {
+      Object.assign(this.ask, { open: key, card: run.card, reply: run });
       const s = this.ask.notes.reply = InputState.new({ placeholder: "message to the agent" });
       s.on("focus", () => { this.ask.typing = run.card; }); s.on("blur", () => { if (this.ask.typing === run.card) this.ask.typing = false; });
@@ -338,4 +375,5 @@
     const send = (input) => (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendAnswer(q, on, input(), cx)); };
     const note = this.ask.notes[q.id], id = (s) => `rq-${q.id}-${s}`;
+    const write = () => Button(id("write"), { label: "Write a note", size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); this.makeFields([q]); cx.notify(); } }); // no spare field was left for it (holdRequests)
     if (this.ask.busy === q.id) return box.child(h_flex().gap(6).items_center().text_size(TEXT.sm).text_color(k.mutedFg).child(Spinner({ size: 14, color: k.working })).child("Sending…"));
     if (q.kind === "permission") {
@@ -345,5 +383,5 @@
         .child(Button(id("allow"), { label: "Allow", size: "sm", onClick: send(() => ({ allow: true })) }))
         .child(Button(id("deny"), { label: "Deny", size: "sm", variant: "outline", onClick: send(() => ({ deny: true, message: note?.value() })) }))
-        .when(note, (e) => e.child(Field(note))));
+        .when(note, (e) => e.child(Field(note))).when(!note, (e) => e.child(write())));
     }
     const single = q.questions.length === 1 && !q.questions[0].multi;
@@ -372,4 +410,5 @@
         .child(Button(id("cancel"), { label: "Cancel", size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); this.ask.confirm = null; this.ask.confirmJ = null; cx.notify(); } })));
     } else if (!single) box.child(Button(id("answer"), { label: "Answer", size: "sm", onClick: send(() => ({ picks: this.ask.picks[q.id] })) }));
+    if (!note && noteKind(q)) box.child(h_flex().child(write()));
     if (note) box.child(h_flex().gap(6).items_center().child(Field(note)).child(Button(id("note"), { label: "Send note", size: "sm", variant: "ghost", onClick: send(() => ({ text: note.value() })) })));
     return box;
@@ -511,6 +550,6 @@
     const k = tokens(), { lanes, order, errs, musterErrs } = this.homeView(), warns = [...errs, ...musterErrs, ...(this.archiveErr ? [this.archiveErr] : [])];
     this.order = order;
-    this.ask.open = askKey(this.ask.open, this.ask.card, order); // the answered run's row has a new key (its worktree went): the block and its result line stay under it
-    if (this.ask.typing) { const open = order.find((r) => r.key === this.ask.open); if (this.ask.reply ? !open?.reply || open.requests?.length : !(open?.requests ?? []).some((q) => this.ask.notes[q.id])) this.ask.typing = false; } // the focused note field left without a blur (answered elsewhere): give Home's keys back
+    this.ask.open = askKey(this.ask.open, this.ask.card, order); // the run's row has a new key (its worktree went): the block stays under it
+    this.syncAsk(order.find((r) => r.key === this.ask.open));
     if (!errs.length) this.syncBadge(lanes.find((l) => l.key === "needs")?.rows.length ?? 0); // live: a newly blocked agent re-renders Home by itself
     if (!order.some((r) => r.key === this.cur)) this.cur = order[0]?.key ?? null; // the selection follows the data: a row that left hands over to the first
@@ -555,5 +594,5 @@
       if (l.key === "backlog" && !l.loading && !l.rows.length) kids.push(note("No open issues."));
       if (!folded) for (const r of l.rows) { at[r.key] = kids.length; kids.push(rowEl(r));
-        const open = this.ask.open === r.key, reply = open && this.ask.reply && !r.requests?.length ? this.ask.reply : null, reqs = open && !reply ? r.requests ?? [] : [];
+        const open = this.ask.open === r.key, reply = open ? this.ask.reply : null, reqs = open && !reply ? r.requests ?? [] : [];
         const inBlock = said && (reply ? !said.id && said.card === reply.card : reqs.some((q) => q.id === said.id)); // the line's own request (or Reply field) is drawn: the line goes there
         if (r === saidRow && !inBlock) kids.push(this.askSaid());
```

4. In `herdr/mods/forge/AGENTS.md`, add this paragraph at the end of the file, after one empty line:

```md
The open Answer block belongs to the requests the person opened (`ask.ids` in `main.js`), not to its row: `syncAsk` runs in each render and closes the block when none of those requests is left, so a later request never opens by itself. The line that an answer or a Reply printed (`ask.said`) belongs to its request id and its run's card, not to the block: it is drawn at its request, else under the row of the same run, until the person opens another block or presses Escape. A render never makes or releases a note field, because it is not known if Herdr allows that: `makeFields` and `freeFields` run in a tap or key handler, and a render takes a spare (`holdRequests`). `fake-herdr.js` fails a test that breaks this. It runs the real `main.js` in a test on stand-ins for Herdr's modules (`answer-line.test.js`, `answer-block.test.js`); it does not prove real drawing or real keyboard focus.
```

5. Run the Verify command. Its first part is the design's own script. The script must print `no fault`.

**Verify:** `node --input-type=module -e "$(sed -n '/^#--JS--$/,/^~~~~$/p' docs/decisions/2026-12-11-home-answer-block-follows-its-request.md | sed '1d;$d')" && node --test herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/contract.test.js herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js`

## Task 4

**The track pane's request list keeps the same rules**

**Exists because:** the track pane uses the same block state, so there a later request still opens by itself, with no note field and with an old line.

**Model:** sonnet

**Files:**
- `herdr/mods/forge/answer-rail.test.js` (new)
- `herdr/mods/forge/main.js` (`renderDetail`)

**Interfaces it takes (already in the code):**
- `syncAsk(row)` in `main.js` closes the open block when none of its requests is left, and gives a new request a spare note field that the last tap made. It may run in a render. It takes any object with `requests`. The track `tr` has them.
- `this.ask.said` is `null` or `{ id, card, text, bad }`. `askSaid()` draws it.
- `herdr/mods/forge/fake-herdr.js` runs the real `main.js` in a test. This task uses its `herdr`, `cx`, `runRow`, `question`, `find`, `view`, `walk`, `drawing` and `FIELD`. `drawing` runs one render: in it, the stand-in field throws if code makes, changes or releases a field.

**Pattern to follow:** `renderHome` in `main.js` calls `syncAsk` before it draws, and draws the line at its own request.

**Rules:**
- Work from the repository root. Read `AGENTS.md` and `herdr/mods/forge/AGENTS.md` first.
- Node runs these files as they are. Install nothing. There is no build step.
- Put no AI attribution line in a commit message (`AGENTS.md`, Commits and PRs).
- This pane has no Escape key. When no request is left, the button reads "Close", and a tap takes the line away.

**Steps:**

1. Make `herdr/mods/forge/answer-rail.test.js` with exactly this text:

```js
// The track pane's REQUESTS rail keeps the same rules as Home's Answer block (answer-block.test.js, answer-line.test.js).
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, question, find, view, walk, drawing, FIELD } from "./fake-herdr.js";

const LINE = "PRINTED LINE";
const ask = (id) => ({ ...question(id, "t_1"), backend: "files" });
function rail(...ids) {
  const tr = { slug: "x", branch: "fix/x", path: "/w/x", group: "needs", reason: "waits", design: null, plan: null, pr: null, merged: false, issues: [], agents: [], requests: ids.map(ask), run: { ...runRow("t_1"), backend: "files" } };
  const h = view({ core: { loadMuster: async () => {} }, tab: "design", docs: {}, issueInfo: {}, log: [], data: { worktrees: [], drafts: [] }, base: "origin/main", track: () => tr, runTab: () => null, next: () => null, button: () => null, link: () => null, agentMenu: () => [] });
  let el; const draw = () => walk(el = drawing(() => h.renderDetail(cx)));
  return { h, tr, draw, tap: () => find(el, "rail-ask").click({}, cx), set: (...next) => { tr.requests = next.map(ask); } };
}
const answer = async (v, i, code = 0) => { herdr.exec = async () => ({ code, stdout: LINE, stderr: "" }); await v.h.sendAnswer(v.tr.requests[i], null, { picks: ["A"] }, cx); };

test("the rail: a later request does not open by itself, and the line stays until the button is tapped", async () => {
  const v = rail("q1"); v.draw(); v.tap(); assert.ok(v.draw().includes("q1 text 0"));
  await answer(v, 0); v.set(); let d = v.draw();
  assert.ok(d.includes(LINE)); assert.ok(d.includes("Close")); assert.equal(v.h.ask.open, null);
  v.set("q2"); d = v.draw(); assert.ok(!d.includes("q2 text 0")); assert.ok(d.includes(LINE)); assert.ok(d.includes("Answer"));
  v.tap(); d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.ok(!d.includes(LINE));
});
test("the rail: with no request left, Close takes the line away", async () => {
  const v = rail("q1"); v.draw(); v.tap(); v.draw(); await answer(v, 0); v.set(); v.draw();
  v.tap(); const d = v.draw();
  assert.ok(!d.includes(LINE)); assert.ok(!d.includes("REQUESTS")); assert.equal(v.h.ask.open, null);
});
test("the rail: each open request has a field, and the line is at its own request", async () => {
  const v = rail("q1"); v.draw(); v.tap(); v.draw(); v.set("q1", "q2");
  assert.equal(v.draw().filter((x) => x === FIELD).length, 2);
  await answer(v, 0, 1); const d = v.draw();
  assert.ok(d.indexOf("q1 text 0") < d.indexOf(LINE) && d.indexOf(LINE) < d.indexOf("q2 text 0")); assert.equal(d.filter((x) => x === LINE).length, 1);
});
```

2. Run `node --test herdr/mods/forge/answer-rail.test.js`. Two tests must fail. The test "with no request left, Close takes the line away" passes already: it holds behaviour that must stay.

3. Change `herdr/mods/forge/main.js` as this diff shows. A line that starts with `-` goes away. A line that starts with `+` is new. Find each place by its text: the line numbers can be a little off.

```diff
--- a/herdr/mods/forge/main.js
+++ b/herdr/mods/forge/main.js
@@ -777,11 +777,14 @@
         .child(this.link(t, `ligh-${n}`, "Open on GitHub", i?.url ?? `${gh}/issues/${n}`));
     }) : [this.empty(t, "no linked issues")]);
+    if (this.ask.open === "rail") this.syncAsk(tr);
+    const said = this.ask.said, railReqs = this.ask.open === "rail" ? tr.requests : [];
     const slim = this.narrow(720); // below this the rail goes: reason + Next move under the header
     const rail = v_flex().id("rail").w(220).flex_none().overflow_y_scroll().p(12).gap(14).border_l(1).border_color(t.border).text_size(12)
       .child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("WAITING ON")).child(div().text_color(tr.group === "needs" ? t.blocked : t.foreground).child(tr.reason)))
-      .when(tr.requests.length || this.ask.open === "rail", (el) => el.child(v_flex().gap(4)
+      .when(tr.requests.length || said, (el) => el.child(v_flex().gap(4)
         .child(div().text_size(10.5).font_semibold().text_color(t.muted).child("REQUESTS"))
-        .child(h_flex().child(Button("rail-ask", { label: "Answer", size: "sm", onClick: (_e, cx) => this.toggleAsk("rail", tr.requests, this.on, cx) })))
-        .children(this.ask.open === "rail" ? [...tr.requests.map((q) => this.requestBlock(q, this.on, tr.run)), this.askSaid()].filter(Boolean) : [])))
+        .child(h_flex().child(Button("rail-ask", { label: tr.requests.length ? "Answer" : "Close", size: "sm", onClick: (_e, cx) => this.toggleAsk("rail", tr.requests, this.on, cx) })))
+        .children(said && !railReqs.some((q) => q.id === said.id) ? [this.askSaid()] : []) // its request is gone or not drawn: the line stays under the button
+        .children(railReqs.flatMap((q) => [this.requestBlock(q, this.on, tr.run), ...(q.id === said?.id ? [this.askSaid()] : [])]))))
       .when(nx, (el) => el.child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("NEXT")).child(h_flex().gap(4).items_center().child(this.button(t, "rnx", nx.label, nx.go, true)).children(this.agentMenu("m-rnx", nx.pick, nx.go)))))
       .child(v_flex().gap(4).child(div().text_size(10.5).font_semibold().text_color(t.muted).child("AGENTS ON THIS TRACK"))
```

4. Run the Verify command.

**Verify:** `test -f herdr/mods/forge/answer-rail.test.js && node --test herdr/mods/forge/answer-rail.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/contract.test.js herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js`
