# Web Home: "Open agent" reaches the Herdr window the person looks at

**Goal:** A tap on a row's agent button in web Home shows that agent in every Herdr window that has forge's Home tab open, also on another machine, and every button that goes to an agent says "Open agent".

**Design:** `docs/decisions/2026-12-16-web-home-agent-link.md`

**Branch:** `feat/web-home-agent-link`

**Verify the whole feature:** `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

Read before any task: `home/AGENTS.md`, `herdr/mods/forge/AGENTS.md`, the design. Followed: `docs/decisions/2026-12-06-web-home.md` (a row's step is data from `model.js`; each Home maps it), `docs/decisions/2026-12-06-worktree-from-the-start.md` (the `forge.track` label: a label on a terminal that both Homes read; this plan adds a second label, `forge.open`, the same way). Commit messages and the pull request carry no AI attribution.

## Task 1
**One word, "Open agent", on every button that goes to an agent**

**Exists because:** the human asked for one name; today the same button says "Open tab" or "Answer" by the agent's status, and neither says that it goes to the agent.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/main.js`, `home/server.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/row-tap.test.js`, `home/focus.test.js`, `herdr/mods/forge/AGENTS.md`.

**Gives:** `export const OPEN_AGENT = "Open agent";` from `herdr/mods/forge/model.js` (the rule in `herdr/mods/forge/AGENTS.md`: a word on a screen comes from `model.js`).

**Steps, test first:**

1. Tests first (they must fail before the change):
   - `model.test.js`, test "nextStep: pr, focus, remove, agent" (about line 1175): the blocked agent's step label and the working agent's step label are both `"Open agent"` (today `"Answer"` and `"Open tab"`).
   - `row-action.test.js`, the `CASES` list. In each case, `label` is the step's own label from `rowAction`, `web` is what `actOf` gives, `native` is the button native Home draws. Change:
     - "a run that owns its worktree" (it has an agent): `label` stays `"Open tab"` (a `tab` step keeps its label in `model.js`); `web` becomes `focus("run::t_own:/r/forge", "Open agent")`; `native` becomes `"Open agent"`.
     - "a track whose agent works": `label: "Open agent"`, `web: focus("t::/w/busy", "Open agent")`, `native: "Open agent"`.
     - "a track whose agent is a relay": `label: "Open agent"`, `web: { label: "Open agent", href: <unchanged> }`, `native: "Open agent"`.
     - "a track whose agent asks": `label: "Open agent"`, `web: focus("t::/w/asks", "Open agent")`, `native: "Open agent"`.
     - The assert near line 62: `{ kind: "focus", label: "Open agent", address: "t3" }`.
     - Every other case keeps its values: a `tab` step with no agent keeps `label: "Open tab"`, and `native: "Answer"` on a case with `ask: "answer"` is the Answer block's button and stays.
   - `row-tap.test.js`, test "a live row whose own button does not go to its tab has an Open tab button": add `assert.equal(idle.row().tab.label, "Open agent");` after the `idle` line and `assert.equal(none.row().tab.label, "Open tab");` after the `none` line (with no agent the button goes to the worktree's space, which is no agent).
   - `home/focus.test.js`, test "the row of a track with an agent has the Open tab button": rename it to "... has the Open agent button" and add `assert.ok((await said(app)).includes("<button>Open agent</button>"));`.
2. `model.js`: add `export const OPEN_AGENT = "Open agent"; // the one word on a button that goes to an agent, in both Homes` above the comment line that starts "// A track's next step, as data" (so that comment stays on `nextStep`). The rail's line `"Next: " + nextStep(t).label` (about line 454) then reads "Next: Open agent"; that is wanted. In `nextStep`, both `kind: "focus"` steps get `label: OPEN_AGENT`. Leave `{ kind: "tab", label: "Open tab" }` in `rowStep` as it is.
3. `home/server.js`, `actOf`, the branch `if (how === "focus")`: it is reached only with an agent (`agentOf` found one), so both returned objects use `label: OPEN_AGENT` in place of `label: s.label`. Add `OPEN_AGENT` to the import statement from `"../herdr/mods/forge/model.js"` (it spans several lines and ends near line 13).
4. `main.js` (import `OPEN_AGENT` on the line that imports from `./model.js`):
   - `runTab`: the line `if (a) return { label: "Open tab", go: () => run("agent.focus", { terminal: a.address }) };` gets `label: OPEN_AGENT`. The `pane.focus` line below it keeps `"Open tab"`.
   - `homeView`, `toTab`: `label: a ? OPEN_AGENT : "Open tab"`.
   - The track pane's button `this.button(t, "ans", "Answer", () => run("agent.focus", { terminal: blocked.address }), true)`: the label becomes `OPEN_AGENT`.
   - Change no other `"Answer"`: `id("answer")`, the `ask` object in `homeView` and `"rail-ask"` open or send the Answer block.
5. `herdr/mods/forge/AGENTS.md`: in the sentence "Each such row has a button to the agent's tab, or to the worktree's space when it has no agent: its own step, or else Open tab.", say that the button to an agent says "Open agent" (`OPEN_AGENT` in `model.js`) in both Homes and "Open tab" is only the button to a pane or a space with no agent.
6. Run `rg -n '"Open tab"|Open tab' herdr/mods/forge home --glob '!*.test.js'` and check that every hit left is a button with no agent, the `tab` step's label in `model.js`, or a comment that is still true; fix a comment that is not.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/row-action.test.js herdr/mods/forge/row-tap.test.js home/focus.test.js`

## Task 2
**Web Home's tap leaves the `forge.open` mark on the agent's terminal**

**Exists because:** `herdr-app do agent.focus` reaches only the Herdr window of the machine web Home runs on; a label on the terminal is in herdr-core, which every attached Herdr window reads.

**Model:** sonnet

**Files:** `home/herdr-app.js`, `home/herdr-app.test.js`, `home/AGENTS.md`.

**Gives:** after a tap, the terminal has the label `forge.open=<milliseconds since 1970>`. Task 3 reads it. `hc label <TERMINAL> <K=V>...` is checked against `hc label --help` (2026-12-16).

**Steps, test first:**

1. In `home/herdr-app.test.js`, replace the test "focus runs agent.focus on the terminal, and a refusal throws its text" with these two (the helpers `fx` and `base` are at the top of the file; `base({...})` answers a command line by its prefix, and a value that is an `Error` is thrown):

```js
test("focus puts the forge.open mark on the terminal, then runs agent.focus", async () => {
  const f = fx(base());
  await herdrApp(f.exec).focus("t7");
  const mark = f.calls.at(-2);
  assert.deepEqual(mark.slice(0, 3), ["hc", "label", "t7"]);
  assert.match(mark[3], /^forge\.open=\d{13}$/);
  assert.equal(mark.length, 4);
  assert.deepEqual(f.calls.at(-1), ["herdr-app", "do", "agent.focus", "--terminal", "t7"]);
});
test("focus fails only when the mark and agent.focus both fail, with agent.focus's text", async () => {
  const refused = { code: 1, stdout: '{"error":"no such terminal"}' };
  await herdrApp(fx(base({ "herdr-app do agent.focus": refused })).exec).focus("t7"); // no window on this machine: the mark is enough
  await herdrApp(fx(base({ "herdr-app do agent.focus": new Error("spawn herdr-app ENOENT") })).exec).focus("t7");
  await herdrApp(fx(base({ "hc label": { code: 1, stderr: "x" } })).exec).focus("t7"); // the window here was moved
  await assert.rejects(herdrApp(fx(base({ "herdr-app do agent.focus": refused, "hc label": { code: 1, stderr: "x" } })).exec).focus("t7"), /no such terminal/);
  await assert.rejects(herdrApp(fx(base({ "herdr-app do agent.focus": refused, "hc label": new Error("spawn hc ENOENT") })).exec).focus("t7"), /no such terminal/);
});
```

2. Run the Verify command and see both fail.
3. In `home/herdr-app.js`, replace the `focus` function with:

```js
    // Two ways to the agent's tab, and one is enough. The forge.open label (docs/decisions/2026-12-16-web-home-agent-link.md): the forge mod's Home in every Herdr window
    // that shows this machine's terminals, also on another machine, sees a new value and shows the agent. agent.focus: the Herdr window of this machine, with no Home open.
    // The value only has to differ from the last one; nothing clears the label.
    async focus(address) {
      const tried = async (cmd, args) => { try { return await exec(cmd, args); } catch (e) { return { code: 1, stdout: "", stderr: String(e?.message ?? e) }; } };
      const [mark, r] = await Promise.all([tried("hc", ["label", address, `forge.open=${Date.now()}`]), tried("herdr-app", ["do", "agent.focus", "--terminal", address])]); // together: a command that hangs holds the tap for one timeout, not two
      if (r.code !== 0 && mark.code !== 0) throw new Error((r.stderr || r.stdout || "the multiplexer refused").trim());
    },
```

4. `home/AGENTS.md`: in the first paragraph, after "a button to the agent's tab (`POST /focus`, which runs the multiplexer file's `focus`; a relay agent's is a link to its Chat tab)", add one sentence: `focus` in `herdr-app.js` puts the label `forge.open=<milliseconds>` on the terminal with `hc label` and then runs `agent.focus`; one of the two is enough; the forge mod's Home in each Herdr window acts on a new value, which is how a Herdr window on another machine gets the tap; nothing clears the label (design `docs/decisions/2026-12-16-web-home-agent-link.md`).

**Verify:** `node --test home/herdr-app.test.js home/focus.test.js`

## Task 3
**The forge mod's Home shows the agent when a terminal gets a new `forge.open` mark**

**Exists because:** the mark of Task 2 does nothing by itself; the Herdr window on the person's machine needs something inside it that reads the mark, and forge's Home view already runs there.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/main.js`, `herdr/mods/forge/fake-herdr.js`, new `herdr/mods/forge/open-mark.test.js`, `herdr/mods/forge/AGENTS.md`.

**Takes:** the label `forge.open` (Task 2). The mod API (`~/.config/herdr-app/herdr.d.ts`): `terminals()` gives every core terminal as `hc ls --json` describes it, with `address` (a terminal of another machine has a `<machine>/` prefix) and `labels` (an object of strings); `run("agent.focus", { terminal })` shows an agent; `exec(command, args)` runs a program on the machine of this Herdr window and rejects when it cannot start; `cx.timer.every(ms, fn)` is the mod's timer (the mod has no `setInterval`). Checked in Herdr on 2026-12-16: a view's timer runs while its tab is not the shown one and `terminals()` gives a changed label within about a second, but `render` does not run for a hidden tab, so the look must be a timer.

**Steps, test first:**

1. `model.test.js`: add `openMarks` to the import from `./model.js` on line 7 (the one with `labelTrack`) and add at the end of the file:

```js
test("openMarks: a terminal's first sight only remembers; a changed forge.open value is new", () => {
  const T = (address, v) => ({ address, labels: v === undefined ? {} : { "forge.open": v } });
  let r = openMarks(new Map(), [T("t1", "5"), T("t2")]);
  assert.deepEqual(r.go, []); // an old mark never moves a window that just opened
  r = openMarks(r.seen, [T("t1", "5"), T("t2")]);
  assert.deepEqual(r.go, []);
  r = openMarks(r.seen, [T("t1", "5"), T("t2", "7"), T("mini/t3", "9")]);
  assert.deepEqual(r.go, ["t2"]); // t2 had no mark and has one now; mini/t3 is seen for the first time
  r = openMarks(r.seen, [T("t1", "8"), T("t2", "7"), T("mini/t3", "10")]);
  assert.deepEqual(r.go, ["t1", "mini/t3"]); // in the order of the values, so the newest tap is last
  r = openMarks(r.seen, [T("t1"), T("t2", "7")]);
  assert.deepEqual(r.go, []); // a label that went away is no tap, and a terminal that went away is forgotten
  assert.deepEqual([...r.seen], [["t1", null], ["t2", "7"]]);
  assert.deepEqual(openMarks(r.seen, undefined), { seen: new Map(), go: [] });
  assert.deepEqual(openMarks(new Map([["t1", null]]), [{ address: "t1" }]).go, []); // a terminal with no labels key
});
```

2. New file `herdr/mods/forge/open-mark.test.js` (it follows `row-tap.test.js`: `view(over)` from `fake-herdr.js` makes a Forge with no `init`, and `herdr` holds what the stand-ins answer):

```js
// The forge.open mark (docs/decisions/2026-12-16-web-home-agent-link.md): web Home's tap changes a label on the agent's terminal, and Home's look in each Herdr window shows that agent.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, view } from "./fake-herdr.js";

const T = (address, v) => ({ address, labels: v === undefined ? {} : { "forge.open": v } });
function looker(execs = []) {
  const ran = [], h = view({ openSeen: new Map() });
  Object.assign(herdr, { run: (...a) => ran.push(a), exec: async (...a) => { execs.push(a); return { code: 0, stdout: "", stderr: "" }; }, terminals: [] });
  return { ran, execs, look: (terminals) => { herdr.terminals = terminals; h.followOpen(); } };
}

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
```

3. `fake-herdr.js`: in the object `globalThis.FAKE_HERDR = { ... }` add `terminals: []`, add "terminals: what terminals() gives." to the comment above it, and in the `STUB` text add the line `export const terminals = () => globalThis.FAKE_HERDR.terminals;` after the line that exports `spaces`.
4. Run the Verify command and see the new tests fail.
5. `model.js`, after `labelTrack`:

```js
// The forge.open mark (docs/decisions/2026-12-16-web-home-agent-link.md): web Home's tap on "Open agent" writes a new value of this label on the agent's terminal, and Home in each
// Herdr window shows the agent of a value it has not seen. seen: terminal address -> the last value (null: no label), from the look before. A terminal's first sight only
// remembers, so an old mark never moves a window that just opened (and a tap in the second before a first sight is lost: the person taps again). go: the addresses with a new value, lowest value first (the value is the tap's time), so the last is the newest tap.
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

6. `main.js`:
   - Add `terminals` to the import from `"herdr"` and `openMarks` to the import from `./model.js`.
   - Just above the line `const STEP_TAPS = {` add `const OPEN_LOOK = 1000; // ms between Home's looks for a new forge.open mark: terminals() is in memory, so a look runs no program`.
   - In `init`, in the branch `if (r === "home") {`, before its `return;`, add:

```js
      this.openSeen = new Map(); // terminal address -> its last forge.open value (model.js openMarks)
      cx.timer.every(OPEN_LOOK, () => this.followOpen()); // a timer and no render: a Home tab that is not the shown one does not render, and its timer still runs (checked in Herdr 2026-12-16)
```

   - Add the method beside `loadTrackLabels`:

```js
  // Web Home's "Open agent" reaches this window through the forge.open label (home/herdr-app.js focus): show the agent of the newest tap and bring Herdr in front of the browser.
  // Only Home looks, so one tap is one agent.focus in a window. open -b is macOS's; where it cannot run, the agent is still shown.
  followOpen() {
    const r = openMarks(this.openSeen, terminals()); this.openSeen = r.seen;
    const address = r.go.at(-1);
    if (!address) return;
    run("agent.focus", { terminal: address });
    exec("open", ["-b", "dev.herdr.app"]).catch(() => {});
  }
```

7. `herdr/mods/forge/AGENTS.md`: add a paragraph at the end: the `forge.open` label; `followOpen` in `main.js` and `openMarks` in `model.js`; only the Home view looks, each second, with `cx.timer` because a hidden tab does not render; it works after the Home tab was shown once since Herdr started (a tab that was never shown has not run `init`); nothing clears the label, because two Herdr windows read it; a look by a person needs the code in the checkout that the mod's link names on the machine where they sit; a tap that web Home takes without a message and that moves no Herdr window means that window has no Home that looks (old mod code there, or the Home tab was not shown since Herdr started), because web Home cannot know who reads the label; `open-mark.test.js` holds it; design `docs/decisions/2026-12-16-web-home-agent-link.md`.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/open-mark.test.js herdr/mods/forge/row-tap.test.js herdr/mods/forge/row-action.test.js`

## Not in this plan

- The human's look in Herdr on their own Mac: after the merge, as the design's item 4 says. The pull request's text gives those commands, and says plainly: not proved until that look (no test and no agent saw a terminal of another machine in `terminals()`, whose address has a `<machine>/` prefix, or `agent.focus` on such an address); and a tap that does nothing after the merge means the mod on that Mac is old or its Home tab was not shown.
- `multiplexers/herdr-app.md`: its `## Track` is what a session does with its own terminal. `forge.open` is written by web Home and read by the mod, so it is in their two `AGENTS.md` files only.
- The request to Herdr's maker: the session that wrote this plan gives the human its text.
