# Home engine actions, pull request 3 of 3: Pause and a row's step through the loader core

**Goal:** Pause and a row's step run in the loader core (`herdr/mods/forge/load.js`), for both Homes. Before an agent starts, the core reads the engine (and runs nothing when that read failed), checks that the row still offers the action, and asks git for the worktree's branch. Native Home gets these checks for the first time, also in front of Herdr's Remove worktree dialog. Web Home acts as today. The same read goes in front of a confirmed answer (#571) and an archive (#572), and native Home drops a picked choice that left its request (#573).

**Design:** `docs/decisions/2026-12-13-home-engine-actions.md`

**Branch:** `feat/home-engine-actions-3`

**Verify the whole feature:** `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

**Before the merge:** the human looks at native Home in Herdr once (design item 8: no test opens Herdr). Herdr's window is on the human's main machine, which loads the mod from its own checkout: the dispatcher gives the human a picture of the rows to check and the commands for that machine. The build marks the pull request ready and stops. It does not merge, at any mode.

Followed: design items 2, 4, 5, 8, 9 and 10. The engine actions `answer`, `reply` and `archive` in `load.js` (pull request 1, #570) are the pattern for `pause` and `step`: checks, the action, one result of done or refused. `rowAction` in `model.js` (pull request 2, #574) says what a row offers. The words of each refusal are web Home's of today (`unread` and `moved` in `home/server.js`), moved as they are. Learnings: `docs/learnings.md` line 884 (a second agent in a worktree that a run owns), 479 (one helper for "does a run own this worktree"), 41 and 690 (a text-match test does not prove what `main.js` does: the new tests run the real `main.js` on `fake-herdr.js`).

What "a row's step" is here: a step that starts an agent. These are the kinds `design`, `remove` and `agent` of `rowAction` (web Home's `POST /next`). The kinds `issue` and `draft` open Start work, which is not one of the five actions. `focus` and `tab` start nothing.

Choices of this plan:

- The core does not look a row up by itself: each surface holds its rows in its own way (web Home: `homeLanes` by key or path; native Home's track pane: its own `track()`). So `pause` and `step` take a function `find`, and call it after the read of the engine. The rules (may it be paused, which step, which label) are checked in the core on what `find` gives.
- Web Home keeps its tap memory. For Pause it is now looked at first, before the core is called (the old order was: may it be paused, the read, the tap memory, the branch). So "That was started already." now comes first when a tap is remembered and another refusal also holds ("That track cannot be paused now.", the line of a failed read, or the branch line). Nothing runs in any of these cases. `POST /next` keeps its order.
- The read of the engine after the action (design item 2) is left out for these two: an agent that started one moment ago has changed nothing in the engine. Web Home still loads its data again after a step, as today.
- A refusal in native Home is drawn where a failure is drawn today (design item 5): Home's warnings for a row's step, the track pane's message line (`saveMsg`) for Pause and the pane's step.

Rules for every task: paths are from the repository root. Use the words of `GLOSSARY.md` in comments and never a word on an `_Avoid_` line (say "request", never "card", in new text). Change no file that a task does not name. When an existing assertion that the task does not name fails, stop and report it: do not edit it. Before you report a task done, commit it and run `bash hooks/glossary.test.sh`: its last line must be `glossary.test.sh: OK`.

## Task 1
**pause and step in the loader core**

**Exists because:** the checks in front of an agent start (the read of the engine, the row, the branch) are in `home/server.js` only. Native Home starts the agent from data that can be a minute old. Without the two actions in `load.js` each Home keeps its own way.

**Model:** opus

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/load.js`, `herdr/mods/forge/load.test.js`.

**Interfaces it gives** (tasks 2, 3 and 4 use them):

- `pausable(it)` in `model.js`: true when the track `it` has a worktree, is not merged, and no run of the engine owns the worktree.
- Methods of the loader core (`createLoader(A)`):
  - `unread(on, read)`: why an action must run nothing after a read of the engine, or null. `read` is what `loadMuster` gave.
  - `moved(path, branch, on)` (async): why an agent must not start in that worktree, or null.
  - `pause(find, { branch, agent, on, call })` (async). `find()` gives the track as the surface's data has it now, or null; the core calls it after the read. `branch`: the branch the surface showed. `agent`: the agent kind the person picked, or null.
  - `step(find, { label, branch, agent, on, call, root, instead })` (async). `find()` gives `{ lane, row }` as the surface's data has them now, or null. `label`: the step's label the surface showed. `root`: the main checkout that a design start and a removal work from (default: the item's `root`). `instead(s, it)` (async, optional): the surface's own way to do the step; true when it did it, false to let the agent start.
  - Each gives `{ refused: text }` (nothing ran) or `{ done: { text, bad, folder, opened } }`: `text` null and `bad` false when the agent started (`folder`: where; `opened`: what the adapter's `openAgent` gave, or null when `instead` did it); `{ text, bad: true }` when the start failed.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js` replace the statement `const engineOf = …` and the one comment line above it (`// A loader core whose engine says these requests and runs. …`) with:

```js
// A loader core whose engine says these requests and runs. The status script fails, so a read of the engine changes nothing; the engine command prints "done".
// readOk: that failed read still counts as a good one (true), so an action that reads first goes on. false gives the action a failed read.
const engineOf = (requests, runs = [], run = (cmd) => (cmd === "muster" ? ok("done") : bad), over = {}, readOk = true) => {
  const f = fake(run, over), L = createLoader(f.A), load = L.loadMuster.bind(L);
  f.store.set("forge.muster.", { at: Date.now(), files: { ok: true, has: [], runs, requests } });
  if (readOk) L.loadMuster = async (...a) => { await load(...a); return true; };
  return { f, L, o: { on: null, call: f.call }, sent: () => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), reads: () => f.calls.filter((c) => c.cmd === "sh" && c.args[1] === model.MUSTER_SCRIPT).length };
};
```

   In the test `"the engine actions say in load.js when they move to a file of their own"` replace the regular expression `/ponytail: the engine actions \(answer, reply, archive\) live in the loader core/` with `/ponytail: the engine actions \(answer, reply, archive, pause, step\) live in the loader core/`.

   Directly above the comment line `// The human's request of 2026-12-13: a part that stays in a shared file says that it can move out, and when. Do not delete the comment; move it with the code.` add:

```js
// --- Pause and a row's step (pull request 3 of that design) ---
const aTrack = (over = {}) => ({ path: "/w/x", branch: "feat/x", root: "/r", on: null, merged: false, agents: [], issues: [], pr: null, design: null, plan: null, ...over });
const onBranch = (name) => (cmd, args) => (cmd === "git" && args.includes("--show-current") ? ok(name + "\n") : bad);
const rowOf = (item, lane = "flight") => () => ({ lane: { key: lane }, row: { key: "k", item } });
const openedBy = (e) => e.f.opened.map((o) => [o.folder, o.task]);
const gitCalls = (e) => e.f.calls.filter((c) => c.cmd === "git");

test("pausable: a track with a worktree, not merged, whose worktree no run owns", () => {
  assert.equal(model.pausable(aTrack()), true);
  assert.equal(model.pausable(aTrack({ run: { card: "c9", state: "finished" } })), true);
  for (const it of [null, aTrack({ path: null }), aTrack({ merged: true }), aTrack({ run: { card: "c9", state: "working" } }), aTrack({ run: { card: "c9", runState: "working", actor: "agent" } })]) assert.equal(model.pausable(it), false);
});

test("pause: reads the engine, checks the track and its branch, then starts the pause skill", async () => {
  let e = engineOf([], [], onBranch("feat/x")), readsAtFind = -1;
  assert.deepEqual(await e.L.pause(() => { readsAtFind = e.reads(); return aTrack(); }, { ...e.o, branch: "feat/x" }), { done: { text: null, bad: false, folder: "/w/x", opened: undefined } });
  assert.equal(readsAtFind, 1); assert.equal(e.reads(), 1); // the track is looked up after the read, and nothing is read after the start
  assert.deepEqual(openedBy(e), [["/w/x", "/forge:pause"]]);
  for (const it of [null, aTrack({ merged: true }), aTrack({ path: null }), aTrack({ run: { card: "c9", state: "working" } })]) {
    e = engineOf([], [], onBranch("feat/x"));
    assert.deepEqual(await e.L.pause(() => it, { ...e.o, branch: "feat/x" }), { refused: "That track cannot be paused now." }); assert.deepEqual(openedBy(e), []);
  }
  e = engineOf([], [], onBranch("feat/other"));
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "That worktree is now on feat/other, not on feat/x. Nothing ran. Tap Refresh, then try again." });
  e = engineOf([], [], onBranch(""));
  assert.match((await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" })).refused, /^That worktree is now on \(detached\), not on feat\/x\./);
  e = engineOf([], [], onBranch("feat/x"));
  assert.match((await e.L.pause(() => aTrack(), e.o)).refused, /not on the branch the page showed\. Nothing ran\./); // no branch given
  e = engineOf([], []); // git fails
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "The branch of that worktree could not be read. Nothing ran." }); assert.deepEqual(openedBy(e), []);
  e = engineOf([], [], onBranch("feat/x"), {}, false); // the read of the engine failed
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "The runs on this machine could not be read. Nothing ran. Try again." });
  assert.deepEqual(gitCalls(e), []); assert.deepEqual(openedBy(e), []); // nothing more is asked after a failed read
  e = engineOf([], [], onBranch("feat/x")); e.f.store.get("forge.muster.").files.error = "status exited 1";
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "The runs on this machine could not be read (run start: status exited 1). Nothing ran. Try again." });
  e = engineOf([], [], onBranch("feat/x"), { openAgent: () => { throw new Error("no window"); } });
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { done: { text: "The agent did not start: no window", bad: true } });
  e = engineOf([], [], onBranch("feat/x"), { openAgent: (o) => ({ address: "t9", task: o.task }) });
  const picked = await e.L.pause(() => aTrack(), { ...e.o, on: "mini", branch: "feat/x", agent: { key: "codex", name: "Codex", run: ["codex"], installed: true } });
  assert.deepEqual(picked.done.opened, { address: "t9", task: "$forge:pause" }); // the picked agent kind, and what the adapter gave back
  assert.equal(gitCalls(e)[0].opts.on, "mini"); assert.equal(gitCalls(e)[0].opts.cwd, "/w/x");
});

test("step: reads the engine, checks the row, its label and its branch, then starts the step's agent", async () => {
  let e = engineOf([], [], onBranch("feat/x"));
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" }), { done: { text: null, bad: false, folder: "/w/x", opened: undefined } });
  assert.equal(e.reads(), 1); assert.deepEqual(openedBy(e), [["/w/x", "/forge:start"]]);
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Build", branch: "feat/x" }), { refused: "This row changed. It now shows “Start”. Nothing ran." });
  for (const find of [() => null, rowOf(aTrack({ run: { card: "c9", state: "working" } })), rowOf(aTrack({ agents: [{ address: "t1", status: "working" }] })), rowOf(aTrack({ path: null, pr: { url: "u" } }))]) {
    e = engineOf([], [], onBranch("feat/x"));
    assert.deepEqual(await e.L.step(find, { ...e.o, label: "Start", branch: "feat/x" }), { refused: "That row has no step to start now." }); assert.deepEqual(openedBy(e), []);
  }
  e = engineOf([], [], onBranch("feat/other"));
  assert.match((await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" })).refused, /^That worktree is now on feat\/other, not on feat\/x\. Nothing ran\./);
  e = engineOf([], [], onBranch("feat/x"), {}, false);
  assert.match((await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" })).refused, /could not be read\. Nothing ran\. Try again\.$/); assert.deepEqual(gitCalls(e), []);
  // the design-needed start: in the main checkout, with no worktree to ask git about
  e = engineOf([], []);
  const needed = { needed: { kind: "design-needed", issue: 10, repo: "o/f" }, root: "/r", on: null, path: null, agents: [], issues: [10] };
  assert.equal((await e.L.step(rowOf(needed, "needs"), { ...e.o, label: "Write the design" })).done.folder, "/r");
  assert.equal(openedBy(e)[0][0], "/r"); assert.match(openedBy(e)[0][1], /^\/forge:brainstorm issue #10/); assert.deepEqual(gitCalls(e), []);
  // the removal of a merged worktree: an agent in the main checkout, or the surface's own way
  const merged = aTrack({ merged: true });
  e = engineOf([], [], onBranch("feat/x"));
  assert.equal((await e.L.step(rowOf(merged, "done"), { ...e.o, label: "Remove worktree", branch: "feat/x" })).done.folder, "/r");
  assert.equal(openedBy(e)[0][0], "/r"); assert.match(openedBy(e)[0][1], /git worktree remove "\/w\/x"/);
  e = engineOf([], [], onBranch("feat/x"));
  assert.equal((await e.L.step(rowOf(merged, "done"), { ...e.o, label: "Remove worktree", branch: "feat/x", root: "/main" })).done.folder, "/main"); // the track pane gives its own root
  e = engineOf([], [], onBranch("feat/x")); const seen = [];
  assert.deepEqual(await e.L.step(rowOf(merged, "done"), { ...e.o, label: "Remove worktree", branch: "feat/x", instead: async (s, it) => { seen.push([s.kind, it.path]); return true; } }), { done: { text: null, bad: false, folder: "/r", opened: null } });
  assert.deepEqual(seen, [["remove", "/w/x"]]); assert.deepEqual(openedBy(e), []); // the surface did it: no agent
  e = engineOf([], [], onBranch("feat/other")); // the checks come before the surface's own way too
  assert.ok((await e.L.step(rowOf(merged, "done"), { ...e.o, label: "Remove worktree", branch: "feat/x", instead: async () => { seen.push("late"); return true; } })).refused); assert.equal(seen.length, 1);
  e = engineOf([], [], onBranch("feat/x"));
  await e.L.step(rowOf(merged, "done"), { ...e.o, label: "Remove worktree", branch: "feat/x", instead: async () => false }); assert.equal(openedBy(e).length, 1); // false: the agent does it
  e = engineOf([], [], onBranch("feat/x"), { openAgent: () => { throw new Error("no window"); } });
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" }), { done: { text: "The agent did not start: no window", bad: true } });
});
```

2. Run `node --test herdr/mods/forge/load.test.js`: the three new tests and the comment test fail; every other test passes.

3. `herdr/mods/forge/model.js`: directly after the closing `}` of `export function rowAction(lane, row, here = null) {` add:

```js
// A track can be paused: it has a worktree, it is not merged, and no run of the engine owns that worktree (a second agent must never start there).
export const pausable = (it) => !!it?.path && !it.merged && !ownsTree(it.run, it.merged);
```

4. `herdr/mods/forge/load.js`:
   - In the import from `"./model.js"` add `rowAction` and `pausable`.
   - Directly above `export function createLoader(A) {` add:

```js
// The step kinds of a row that start an agent (model.js rowAction): the design-needed start, the removal of a merged worktree, the track's next skill.
const AGENT_STEPS = ["design", "remove", "agent"];
// The end of Pause and of a row's step: the two checks that stand in front of every agent start in a track's worktree, then the start.
// read: what the read of the engine gave. it: the track or the row's item. start(): starts the agent, or does the step in the surface's own way.
async function startAgent(core, read, on, it, branch, folder, start) {
  const no = core.unread(on, read) ?? (it.path ? await core.moved(it.path, branch, on) : null);
  if (no) return { refused: no };
  try { return { done: { text: null, bad: false, folder, opened: await start() } }; }
  catch (e) { return { done: { text: `The agent did not start: ${e?.message ?? e}`, bad: true } }; }
}
```

   - Replace these three comment lines (they are directly under the line `    // --- engine actions (docs/decisions/2026-12-13-home-engine-actions.md) ---`):

```js
    // ponytail: the engine actions (answer, reply, archive) live in the loader core because it has the runner (A.exec), the read of the engine (loadMuster) and
    // both adapters. They are a candidate for a file of their own. Move them out when one of these comes: an engine action beyond the five of that design
    // (answer, reply, archive, and with its pull request 3 Pause and a row's step), a second kind of token, or state that an action keeps between two calls.
```

     with:

```js
    // ponytail: the engine actions (answer, reply, archive, pause, step) live in the loader core because it has the runner (A.exec), the read of the engine
    // (loadMuster), the agent start (openAgent) and both adapters. They are a candidate for a file of their own. Move them out when one of these comes: a sixth
    // engine action, a second kind of token, or state that an action keeps between two calls.
```

   - Directly above the line `    musterOf(on) { return musterView(A.cache.get(MUSTER + (on ?? ""))); },` add:

```js
    // Why an action must run nothing after that read of the engine, or null. read: what loadMuster gave. A run can own a worktree since the last read, so a
    // failed read stops the action: the last good data may not show that run. No engine on the machine is no failure.
    unread(on, read) {
      const e = A.cache.get(MUSTER + (on ?? "")), lost = !!e?.files?.error;
      return read !== false && !lost ? null : `The runs on this machine could not be read${lost ? ` (${musterErrors(e).join(" · ")})` : ""}. Nothing ran. Try again.`;
    },
    // Why an agent must not start in that worktree, or null. A skill works on the branch the folder is on now. Git says which: the loaded data can be as old
    // as what the surface shows. branch: the one the surface showed.
    async moved(path, branch, on) {
      const r = await this.git(["branch", "--show-current"], path, on);
      if (!r.ok) return "The branch of that worktree could not be read. Nothing ran.";
      const now = r.out || "(detached)"; // as tracks() names it
      return now === branch ? null : `That worktree is now on ${now}, not on ${branch || "the branch the page showed"}. Nothing ran. Tap Refresh, then try again.`;
    },
    // Pause: the pause skill in a track's worktree. find(): the track as the surface's data has it now, or null; it is called after the read of the engine,
    // because a run can own the worktree since the last read. branch: the branch the surface showed. agent: the agent kind the person picked, or null.
    // done: { text: null, bad: false, folder, opened } (opened: what the adapter's openAgent gave), or { text, bad: true } when the agent did not start.
    // Nothing is read after the start: an agent that started a moment ago has changed nothing in the engine.
    async pause(find, { branch = "", agent = null, on = null, call } = {}) {
      const read = await this.loadMuster(on, call, true), it = find();
      if (!pausable(it)) return { refused: "That track cannot be paused now." };
      return startAgent(this, read, on, it, branch, it.path, () => this.openAgent(it.path, { skill: "pause" }, { agent, on, track: it }));
    },
    // A row's step that starts an agent (AGENT_STEPS). find(): { lane, row } as the surface's data has them now, or null; called after the read of the engine.
    // label: the step's label the surface showed (a row that now offers another step runs nothing). branch: the branch it showed, for a row with a worktree.
    // root: the main checkout that a design start and a removal work from (default: the item's). instead(s, it): the surface's own way to do the step, after
    // the checks: true when it did it (native Home: Herdr's Remove worktree dialog), false to let the agent start. done: as for pause; opened is null when
    // instead did it.
    async step(find, { label, branch = "", agent = null, on = null, call, root = null, instead = null } = {}) {
      const read = await this.loadMuster(on, call, true), at = find(), s = at ? rowAction(at.lane, at.row).step : null;
      if (!s || !AGENT_STEPS.includes(s.kind)) return { refused: "That row has no step to start now." };
      if (s.label !== label) return { refused: `This row changed. It now shows “${s.label}”. Nothing ran.` };
      const it = at.row.item, folder = s.kind === "agent" ? s.path : root ?? it.root; // an agent step works in the track's worktree; the design start and the removal work from the main checkout
      return startAgent(this, read, on, it, branch, folder, async () => (instead && await instead(s, it) ? null : this.openAgent(folder, s.task, { agent, on, ...(s.kind === "design" ? {} : { track: it }) })));
    },
```

5. In `herdr/mods/forge/load.test.js` replace `const LOCAL = { "./main.js": ["linked"], "./load.js": [] };` with `const LOCAL = { "./main.js": ["linked"], "./load.js": ["runs"] };`. The refusal of `unread` has the word "runs" in its text ("The runs on this machine could not be read"), and `runs` is also a name that `model.js` exports: the guard would read the word as a use of that name. The text must stay word for word (web Home's tests match it).

6. Run `node --test herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js herdr/mods/forge/row-action.test.js`: all pass. The test `"load.js holds no Herdr name"` allows no bare call of `exec(`, `home(`, `agents(` or `run(` and no word `cx` in `load.js`: the code above has none. The test `"load.js imports every model.js name it uses, and only names model.js exports"` fails when a name of `model.js` is used as a bare word and not imported: do not rename a variable of the code above, and add no other name to `LOCAL`.

**Verify:** `node --test herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js herdr/mods/forge/row-action.test.js`

## Task 2
**Web Home: Pause and the step run in the loader core**

**Exists because:** `home/server.js` holds its own copy of the checks (`unread`, `moved`, `pausable` with `ownsTree`) and calls `core.openAgent` for Pause and for a step by itself. With `pause` and `step` in the core, it must only give the row and draw the result.

**Model:** sonnet

**Files:** `home/server.js`, `home/server.test.js`.

**Interfaces it takes:** from Task 1. `pausable(it)` of `herdr/mods/forge/model.js`. `core.pause(find, { branch, on, call })` where `find()` gives the track or null. `core.step(find, { label, branch, on, call })` where `find()` gives `{ lane, row }` or null. Each gives `{ refused: text }` or `{ done: { text, bad, folder, opened } }` (`bad` true: the agent did not start, `text` says why; else `folder` is where it started and `opened` what the adapter gave).

Web Home must act as today: every existing test in `home/*.test.js` passes with no edit, but for the one guard assertion that step 1 names.

**Steps, test first:**

1. In `home/server.test.js`, in the test `"web Home keeps no rule of its own for a row's step: actOf and POST /next map model.js rowAction"`, replace the line

```js
  assert.equal((text.match(/ownsTree\(/g) ?? []).length, 1); // only pausable, until Pause moves to the loader core (pull request 3 of the design)
```

   with

```js
  assert.doesNotMatch(text, /ownsTree\(|--show-current|skill: "pause"|loadMuster\(/); // Pause and a row's step run in the loader core, with its checks
  for (const re of [/core\.pause\(/, /core\.step\(/]) assert.match(text, re);
```

   Run `node --test home/server.test.js`: that test fails.

2. `home/server.js`:
   - In the import from `"../herdr/mods/forge/load.js"` take out `MUSTER`. In the import from `"../herdr/mods/forge/model.js"` take out `ownsTree` and `musterErrors`, and add `pausable`.
   - Replace the line `  const pausable = (it) => A.up() && !it.merged && !ownsTree(it.run, it.merged); // never a second agent in a worktree the engine's run owns` with:

```js
  const canPause = (it) => A.up() && pausable(it); // the Pause button is drawn only when the multiplexer answers; the rule is model.js pausable
```

   - Delete the fifteen lines from `  const reload = () => core.loadMuster(null, call, true);` to the closing `  };` of `const moved = async (it, branch) => {` (the helpers `reload`, `unread` and `moved` with their comments). The line after them is `  // ponytail: one `said` line for every browser; …` and stays.
   - In the `GET /track` handler replace `pause = !pausable(it) ? ""` with `pause = !canPause(it) ? ""`.
   - Replace the whole `POST /pause` handler (from `    if (method === "POST" && path === "/pause") return act(async () => {` to its closing `    }, gone);`) with:

```js
    if (method === "POST" && path === "/pause") return act(async () => {
      await A.look();
      const here = hereOf(form), rowNow = () => trackOf(here, form.get("track"))?.row ?? null, was = rowNow();
      if (was && started(tapKey(was), "pause")) return gone("That was started already."); // the tap memory is web Home's own
      let row = null; // the loader core reads the engine first, then asks for the track: a run can own the worktree since the last read
      const r = await core.pause(() => { row = A.up() ? rowNow() : null; return row?.item ?? null; }, { branch: form.get("branch") ?? "", on: null, call });
      if (r.refused) return gone(r.refused);
      if (r.done.bad) said = { text: r.done.text, bad: true };
      else { tapped(tapKey(row), "pause", r.done.opened); said = startedText(r.done.folder); } // the key of the row's next step: for a minute, Pause and the step stop each other
      return home;
    }, gone);
```

   - Replace the whole `POST /next` handler (from `    if (method === "POST" && path === "/next") return act(async () => {` to its closing `    }, gone);`) with:

```js
    if (method === "POST" && path === "/next") return act(async () => {
      await A.look();
      const here = hereOf(form), key = form.get("key"), label = form.get("step") ?? "";
      let at = null; // the row with that key, when web Home still draws a post for it: the multiplexer answers, and no tap is remembered for it
      const find = () => {
        for (const lane of core.homeLanes(here).lanes) { const row = lane.rows.find((x) => x.key === key); if (row) { at = actOf(lane, row, { here, up: A.up(), started })?.post ? { lane, row } : null; return at; } }
        return null;
      };
      const r = await core.step(find, { label, branch: form.get("branch") ?? "", on: null, call });
      if (r.refused) return gone(r.refused);
      if (r.done.bad) { said = { text: r.done.text, bad: true }; return home; }
      tapped(tapKey(at.row), label, r.done.opened);
      said = startedText(r.done.folder);
      await fresh(here); // it says its own failure (refresh catches it): nothing to catch here
      return home;
    }, gone);
```

3. Run `rg -n 'reload\(|unread\(|moved\(|\bMUSTER\b|musterErrors|ownsTree' home/server.js`: it prints nothing. If it prints a line, a use is left: stop and report it.

4. Run `node --test home/*.test.js herdr/mods/forge/row-action.test.js`: all pass, the old ones with no edit.

**Verify:** `node --test home/*.test.js herdr/mods/forge/row-action.test.js`

## Task 3
**Native Home: Pause and the step run in the loader core, and a refusal is drawn**

**Exists because:** native Home starts the pause agent and a step's agent from data that can be a minute old, and opens Herdr's Remove worktree dialog with no check. It also holds the last copy of the worktree-owner rule (`ownsTree` in the track pane).

**Model:** opus

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/load.test.js`.

**Interfaces it takes:** from Task 1. `pausable(it)` and `rowAction(lane, row)` of `herdr/mods/forge/model.js` (`rowAction` gives `{ ask, step, archive }`; `step` is null or `{ kind, label, … }`; kind `tab` means a run of the engine owns the worktree). `this.core.pause(find, { branch, agent, on, call })` and `this.core.step(find, { label, branch, agent, on, call, root, instead })`: `find()` gives the track (pause) or `{ lane, row }` (step) as the data has it now, or null; each gives `{ refused: text }` or `{ done: { text, bad } }` (`bad` true: the agent did not start). `instead(s, it)`: async, true when the surface did the step by itself. `callOf(cx)` in `main.js` makes the `call` object. `home`, `herdr` and `cx` of `herdr/mods/forge/fake-herdr.js`; `CASES` of `herdr/mods/forge/row-action.test.js` (each case has `name`, `lane`, `row`).

**Steps, test first:**

1. In `herdr/mods/forge/row-action.test.js` replace `import { home } from "./fake-herdr.js";` with `import { home, herdr, cx } from "./fake-herdr.js";` and add at the end of the file:

```js
// Pull request 3 of the design: a step that starts an agent, and Pause, run in the loader core. These run the real main.js on fake-herdr.js.
const branchIs = (name) => async (_cmd, args) => ({ code: 0, stdout: args.includes("--show-current") ? name + "\n" : "", stderr: "" });
const caseOf = (name) => CASES.find((x) => x.name === name);

test("native Home: a step that starts an agent goes through the loader core's checks, and a refusal is one of Home's warnings", async () => {
  const v = home({ runs: [], requests: [] }), opened = [], empty = v.h.core.homeLanes;
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here });
  v.h.core.openAgent = async (folder, task, o) => { opened.push([folder, typeof task === "string" ? "text" : task.skill, o.agent?.key ?? null, !!o.track]); };
  const show = (c) => { v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] }); return v.h.homeView().lanes[0].rows[0]; };
  herdr.exec = branchIs("feat/x");
  await show(caseOf("a track with no agent")).act.go(cx, { key: "codex" });
  assert.deepEqual(opened, [["/w/x", "start", "codex", true]]); assert.equal(v.h.stepErr ?? null, null);
  herdr.exec = branchIs("feat/other"); // the worktree left the branch that Home showed
  const button = show(caseOf("a track with no agent")).act; await button.go(cx);
  assert.equal(opened.length, 1); assert.equal(v.h.stepErr, "That worktree is now on feat/other, not on feat/x. Nothing ran. Tap Refresh, then try again.");
  herdr.exec = branchIs("feat/x"); show(caseOf("a track whose agent works")); // the row that the button was drawn for is gone
  await button.go(cx);
  assert.equal(opened.length, 1); assert.equal(v.h.stepErr, "That row has no step to start now.");
  await show(caseOf("design needed")).act.go(cx);
  assert.deepEqual(opened[1], ["/r/forge", "brainstorm", null, false]); assert.equal(v.h.stepErr, null); // a good start clears the line
  herdr.exec = branchIs("feat/old"); // a merged track with no space of its own: an agent removes the worktree, from the main checkout
  const remove = show(caseOf("a merged track")).act; assert.equal(remove.pick, undefined); await remove.go(cx);
  assert.deepEqual(opened[2], ["/r/forge", "text", null, true]);
  v.h.core.homeLanes = empty; v.h.stepErr = "A LINE FOR HOME";
  assert.ok(v.draw().some((x) => x.includes("A LINE FOR HOME"))); // drawn with Home's warnings
});

test("native Home: Pause goes through the loader core's checks, and a refusal is the track pane's message", async () => {
  const v = home({ runs: [], requests: [] }), opened = [], shown = caseOf("a track with no agent").row.item; let now = shown;
  v.h.track = () => now;
  v.h.core.openAgent = async (folder, task, o) => { opened.push([folder, task.skill, o.agent?.key ?? null]); };
  herdr.exec = branchIs("feat/x");
  await v.h.pause(shown, cx, { key: "codex" });
  assert.deepEqual(opened, [["/w/x", "pause", "codex"]]); assert.equal(v.h.saveMsg, null);
  now = { ...shown, run: { card: "t_own", state: "working" } }; // a run took the worktree since the pane was drawn
  await v.h.pause(shown, cx);
  assert.equal(opened.length, 1); assert.equal(v.h.saveMsg, "That track cannot be paused now.");
  now = shown; herdr.exec = branchIs("feat/other");
  await v.h.pause(shown, cx);
  assert.equal(opened.length, 1); assert.match(v.h.saveMsg, /^That worktree is now on feat\/other, not on feat\/x\./);
});
```

   What these tests stand on: `home()` of `fake-herdr.js` gives the view a real loader core (`actions()` there calls `createLoader`), whose `loadMuster` always gives true and whose cache is empty, so the core's `unread` gives null. `herdr.exec` answers the core's git call. The tests replace `v.h.core.openAgent`, which the core's `pause` and `step` call as `this.openAgent`.

   In `herdr/mods/forge/load.test.js`, in the test `"main.js keeps no copy of the loader's base"`:
   - in the line that starts `  for (const re of [/this\.core\.refreshHome\(/` take `/nextStep\(/, ` and `, /designStep\(/` out of the list (the list then ends `/this\.core\.devLoop\(/, /draftStep\(/]) assert.match(text, re);`);
   - replace the line `  assert.equal((text.match(/ownsTree\(/g) ?? []).length, 1); // only the track pane, until Pause and the step move to the loader core (pull request 3 of that design)` with:

```js
  assert.doesNotMatch(text, /ownsTree\(|designStep\(|nextStep\(|skill: "pause"/); // Pause and a row's step run in the loader core; the step and the worktree-owner rule are model.js rowAction's and pausable's
  for (const re of [/this\.core\.pause\(/, /this\.core\.step\(/, /pausable\(/]) assert.match(text, re);
```

2. Run `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js`: the two new tests and that guard fail.

3. `herdr/mods/forge/main.js`:
   - In the import from `"./model.js"` add `pausable` and take out `ownsTree`, `designStep` and `nextStep` (after this task `main.js` uses none of the three).
   - Replace the three comment lines above `const STEP_TAPS = {` and the whole statement (to its closing `};`) with:

```js
// Each step kind of a row (model.js rowAction, STEP_KINDS) as native Home's tap. What only shows a Herdr window is here: a focus, the run's tab, the Start
// dialog, the agent picker, Herdr's own Remove dialog. v: the view. s: the step. it: the row's item. tab: the run's tab (runTab), or null.
// find: gives the row as Home's data has it now, for a step that starts an agent (the loader core's checks). row-action.test.js fails when a kind has no entry.
const STEP_TAPS = {
  issue: (v, s) => ({ label: s.label, go: () => v.openStart(s.issue, s.root, s.on) }),
  design: (v, s, it, tab, find) => v.agentStep(s, it, find),
  draft: (v, s, it) => v.draftAct(it, it.root, it.on),
  tab: (v, s, it, tab) => tab, // a run row starts no step: that would be a second agent in the engine's worktree
  focus: (v, s) => ({ label: s.label, go: () => run("agent.focus", { terminal: s.address }) }),
  remove: (v, s, it, tab, find) => v.agentStep(s, it, find),
  agent: (v, s, it, tab, find) => v.agentStep(s, it, find),
};
```

   - Replace the method `next` and the comment line above it (from `  // The next verb for a track, run by an agent in that worktree.` to the closing `  }` of `next`, the line before `  draftStart(d, root, on, mode = null) {`) with:

```js
  // A step that starts an agent (model.js rowAction: design, remove, agent), as this surface's button. The loader core does it (step in load.js): it reads
  // the engine, checks that the row still offers this step and that the worktree is on the branch shown here, then starts the agent. find(): { lane, row }
  // as the data has them now. root: the main checkout a removal works from. say(text | null): where a refusal or a failed start is drawn (Home's warnings).
  agentStep(s, it, find, { root = it.root, on = it.on ?? null, say = (text) => { this.stepErr = text; } } = {}) {
    const go = async (cx, agent = null) => {
      let r;
      try { r = await this.core.step(find, { label: s.label, branch: it.branch ?? "", agent, on, root, call: callOf(cx), instead: (now, t) => this.removeDialog(now, t, on) }); }
      catch (e) { r = { refused: `The step did not start: ${e?.message ?? e}` }; }
      say(r.refused ?? (r.done.bad ? r.done.text : null)); cx.notify();
    };
    return s.kind === "remove" ? { label: s.label, go } : { label: s.label, pick: { on, track: s.kind === "agent" ? it : null }, go }; // a removal has no agent picker
  }
  // Herdr's own Remove worktree dialog closes the space it is given (mods/worktree/main.js:2 documents {space, folder?, action}), so it is used only when this
  // track has a space; that dialog can --force, so only for a clean worktree. true: the dialog opened. false: an agent removes the worktree, and never forces.
  // The loader core calls this after its checks.
  async removeDialog(s, t, on) {
    if (s.kind !== "remove") return false;
    const sp = this.spaceAt(t.path, on), st = sp ? await this.git(["status", "--porcelain"], t.path, on) : null;
    if (!(st?.ok && !st.out)) return false;
    openOverlay({ mod: "worktree", props: { action: "remove", space: sp.id, folder: t.path }, kind: "dialog" });
    return true;
  }
  // The row with that key as Home's data has it now, with its lane, or null.
  rowNow(key) { for (const lane of this.core.homeLanes(this.hereRepo()).lanes) { const row = lane.rows.find((r) => r.key === key); if (row) return { lane, row }; } return null; }
```

   - Delete the whole line that starts `  designStart(it) { const s = designStep(it);`.
   - Replace the line `  pause(t, agent = null) { this.openAgent(t.path, { skill: "pause" }, { agent, track: t }); }` with:

```js
  // Pause → issue, through the loader core (pause in load.js): it reads the engine, checks the track as the data has it then and its branch, then starts the
  // pause skill. A refusal or a failed start is the pane's message line.
  async pause(tr, cx, agent = null) {
    let r;
    try { r = await this.core.pause(() => this.track(), { branch: tr.branch, agent, on: this.on, call: callOf(cx) }); }
    catch (e) { r = { refused: `Pause did not start: ${e?.message ?? e}` }; }
    this.saveMsg = r.refused ?? (r.done.bad ? r.done.text : null); cx.notify();
  }
```

   - Replace the line `  stepAct(s, it, tab) { return s ? STEP_TAPS[s.kind]?.(this, s, it, tab) ?? null : null; }` with `  stepAct(s, it, tab, find = () => null) { return s ? STEP_TAPS[s.kind]?.(this, s, it, tab, find) ?? null : null; }`.
   - In `homeView` replace `act: ask ?? this.stepAct(a.step, it, tab),` with `act: ask ?? this.stepAct(a.step, it, tab, () => this.rowNow(row.key)),`.
   - In `renderHome` replace `warns = [...errs, ...musterErrs, ...(this.archiveErr ? [this.archiveErr] : [])];` with `warns = [...errs, ...musterErrs, ...(this.archiveErr ? [this.archiveErr] : []), ...(this.stepErr ? [this.stepErr] : [])];`.
   - In `refreshHome` replace `if (!running) this.archiveErr = null;` with `if (!running) { this.archiveErr = null; this.stepErr = null; }` (the comment after it stays).
   - In the track pane replace the text `const color = this.groupColor(t, tr.group), live = ownsTree(tr.run, tr.merged), nx = live ? this.runTab(tr, this.on) : this.next(tr), gh = this.repoUrl();` (the comment that follows on that line goes too) with these four lines:

```js
    const act = rowAction({ key: "track" }, { item: tr }), live = act.step?.kind === "tab"; // a run of the engine owns the worktree (model.js rowAction): no next step, no pause, no second agent. A pane has no lane: any key but "planned"
    const paneRow = () => { const now = this.track(); return now ? { lane: { key: "track" }, row: { item: now } } : null; }; // the track as the data has it after the loader core's read
    const paneStep = (s) => (s.kind === "focus" ? STEP_TAPS.focus(this, s) : this.agentStep(s, tr, paneRow, { root: this.root, on: this.on, say: (text) => { this.saveMsg = text; } })); // a track with a worktree has the kinds focus, remove and agent; a refusal is the pane's message
    const color = this.groupColor(t, tr.group), nx = live ? this.runTab(tr, this.on) : paneStep(act.step), gh = this.repoUrl();
```

     The pane gives its own `root` and `on` (this view's), as `this.next(tr)` did before; `removeDialog` gets that `on` through `agentStep`. A pane's track always has a worktree (`track()` finds it by its path), so `act.step` is never null there and never the kind `pr`: it is `tab` (then `live` is true), `focus`, `remove` or `agent`.
   - In the track pane replace `.when(!tr.merged && !live, (e) => e.child(this.button(t, "pause", "Pause → issue", () => this.pause(tr))).children(this.agentMenu("m-pause", { on: this.on, track: tr }, (_cx, a) => this.pause(tr, a))))` with `.when(pausable(tr), (e) => e.child(this.button(t, "pause", "Pause → issue", (cx) => this.pause(tr, cx))).children(this.agentMenu("m-pause", { on: this.on, track: tr }, (cx, a) => this.pause(tr, cx, a))))`.

4. Run `rg -n 'this\.next\(|designStart|ownsTree|nextStep|designStep' herdr/mods/forge/main.js`: it prints nothing. If it prints a line, a use is left: stop and report it.

5. Run `node --test herdr/mods/forge/*.test.js`: all pass.

**Verify:** `node --test herdr/mods/forge/*.test.js`

## Task 4
**A failed read of the engine stops a confirmed answer and an archive (#571, #572)**

**Exists because:** `answer` reads the engine before it counts a yes but does not look at the result, and `archive` reads nothing first. So a Merge can run for a request that may have changed, and an archive can run for a run that works again.

**Model:** sonnet

**Files:** `herdr/mods/forge/load.js`, `herdr/mods/forge/load.test.js`.

**Interfaces it takes:** from Task 1. The core's `unread(on, read)`: why an action must run nothing after a read of the engine (`read`: what `loadMuster` gave), or null. `engineOf(requests, runs, run, over, readOk)` of `herdr/mods/forge/load.test.js`: with `readOk` false the action gets a failed read; `e.reads()` counts the reads, `e.sent()` the engine commands.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js`:
   - In the test `"archive: only a run that archivable allows, then the command and one read of the engine"` change the title to `"archive: a read of the engine, only a run that archivable allows, then the command and one more read"`, and replace both `assert.equal(e.reads(), 1);` of that test with `assert.equal(e.reads(), 2);` (one read before the command, one after).
   - Directly above the comment line `// --- Pause and a row's step (pull request 3 of that design) ---` add:

```js
test("#571, #572: a failed read of the engine stops a confirmed answer and an archive", async () => {
  const pick = { picks: ["Merge PR #7"] };
  let e = engineOf([build()], [c1], undefined, {}, false);
  const first = await e.L.answer("b1", pick, e.o); assert.ok(first.confirm); assert.equal(e.reads(), 0); // the first ask reads nothing
  assert.deepEqual(await e.L.answer("b1", pick, { ...e.o, confirmed: first.confirm.token }), { refused: "The runs on this machine could not be read. Nothing ran. Try again." });
  assert.deepEqual(e.sent(), []); assert.equal(e.reads(), 1);
  e = engineOf([qn(1)], [], undefined, {}, false);
  assert.ok((await e.L.answer("q1", { picks: ["A"] }, e.o)).done); // an answer that asks nothing first reads nothing first, as before
  const stuck = { card: "t_1", state: "ended", blocked: "the session ended" };
  e = engineOf([], [stuck], undefined, {}, false);
  assert.deepEqual(await e.L.archive("t_1", e.o), { refused: "The runs on this machine could not be read. Nothing ran. Try again." }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [stuck]); // the run works again when the engine is read
  e.L.loadMuster = async () => { e.f.store.get("forge.muster.").files.runs = [{ card: "t_1", state: "working", blocked: null }]; return true; };
  assert.deepEqual(await e.L.archive("t_1", e.o), { refused: "That run cannot be archived now." }); assert.deepEqual(e.sent(), []);
});
```

   Run `node --test herdr/mods/forge/load.test.js`: the new test and the archive test fail.

2. `herdr/mods/forge/load.js`:
   - In `answer` replace the line `      if (confirmed !== null) await this.loadMuster(on, call, true);` with:

```js
      if (confirmed !== null) { const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no }; } // #571: a yes over a failed read could count for a request that changed
```

   - In `archive`, directly after the line `    async archive(card, { on = null, call } = {}) {` add:

```js
      const no = this.unread(on, await this.loadMuster(on, call, true)); // #572: the run can work again since the last read
      if (no) return { refused: no };
```

   - Replace the comment line above `archive` (`    // Archives one run. The surface asks first in its own way (web Home: a confirm page; native Home: a second tap). done.text is null when it worked.`) with:

```js
    // Archives one run, after a read of the engine: the run can work again since the surface drew it. The surface asks first in its own way (web Home: a
    // confirm page; native Home: a second tap). done.text is null when it worked.
```

3. Run `node --test herdr/mods/forge/*.test.js home/*.test.js`: all pass. If a test in `home/` or a native test fails because its stand-in gives a failed read where the test wants the answer or the archive to run, stop and report the test's name: do not edit it.

4. Close the two issues from the pull request: the build adds the lines `Closes #571` and `Closes #572` to the pull request's text.

**Verify:** `node --test herdr/mods/forge/*.test.js home/*.test.js`

## Task 5
**Native Home drops a picked choice that left its request (#573)**

**Exists because:** `ask.picks` in `herdr/mods/forge/main.js` keeps the labels a person picked. When a choice leaves a multi-pick request, no button is drawn for it, so it cannot be unpicked, and each Answer is refused until the block is closed.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/answer-block.test.js`.

**Steps, test first:**

1. At the end of `herdr/mods/forge/answer-block.test.js` add (`find`, `home`, `runRow`, `herdr`, `cx`, `LINE` and `tick` are defined or imported in that file already; `v.q`, `v.box`, `v.open` and `v.draw` come from `home()`; `requestBlock(q, on)` in `main.js` gives the button of choice j of question i the id `rq-<request id>-<i>-<j>` and the Answer button the id `rq-<request id>-answer`):

```js
test("#573: a picked choice that left a multi-pick request is dropped when the answer is sent", async () => {
  const multi = (choices) => ({ id: "m1", kind: "question", run_card: "t_1", questions: [{ text: "Which?", multi: true }, { text: "And?" }], choices: [choices, ["X", "Y"]] });
  const v = home({ runs: [runRow("t_1")], requests: [multi(["A", "B"])] }); v.draw(); v.open("t_1"); v.draw();
  const tap = (name) => find(v.h.requestBlock(v.q("m1"), null), `rq-m1-${name}`).click({}, cx);
  tap("0-0"); tap("0-1"); tap("1-0"); // A and B, then X
  v.box.status = { runs: [runRow("t_1")], requests: [multi(["A", "C"])] }; v.draw(); // B is gone from the request
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  tap("answer"); await tick();
  assert.deepEqual(seen, [["decisions", "answer", "m1", '--choice=["A"]', "--choice=X"]]);
});
```

   Run `node --test herdr/mods/forge/answer-block.test.js`: the new test fails (nothing is sent: "That choice is not one of this request's.").

2. `herdr/mods/forge/main.js`:
   - Directly above the line `const callOf = (cx) => ({` add:

```js
// The picks that are still choices of the request (#573): a choice that left the request has no button, so the person could not unpick it.
const keptPicks = (picks = [], choices = []) => picks.map((p, i) => (Array.isArray(p) ? p.filter((v) => (choices[i] ?? []).includes(v)) : (choices[i] ?? []).includes(p) ? p : undefined));
```

   - In `requestBlock` replace `onClick: send(() => ({ picks: this.ask.picks[q.id] })) }));` with `onClick: send(() => ({ picks: (this.ask.picks[q.id] = keptPicks(this.ask.picks[q.id], q.choices)) })) }));`.

3. Run `node --test herdr/mods/forge/*.test.js`: all pass. The build adds the line `Closes #573` to the pull request's text.

**Verify:** `node --test herdr/mods/forge/*.test.js`

## Task 6
**The agent files say where Pause and a row's step run**

**Exists because:** `herdr/mods/forge/AGENTS.md` names three engine actions, and `home/AGENTS.md` says that the checks of Pause and a step are in the server. The next agent would put a check back into a surface.

**Model:** sonnet

**Files:** `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`, `herdr/mods/forge/load.test.js`.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js`, in the test `"the agent files and the glossary say how Home is built"`, add directly before its closing `});`:

```js
  assert.match(mod, /The engine actions are .answer., .reply., .archive., .pause. and .step./);
  assert.match(rd("../../../home/AGENTS.md"), /run in the loader core \(.pause. and .step. in .load\.js.\)/);
```

   Run `node --test herdr/mods/forge/load.test.js`: that test fails.

2. `herdr/mods/forge/AGENTS.md`. Replace the text

   > The engine actions are `answer`, `reply` and `archive` (design `docs/decisions/2026-12-13-home-engine-actions.md`): each does its checks, runs the `muster` command, makes the printed line and reads the engine again, and gives back done or refused; `answer` can also give back confirm (ask the person first). Neither Home runs those commands by itself or decides when an answer asks first: `main.js` and `home/server.js` give the input and draw the result.

   with

   > The engine actions are `answer`, `reply`, `archive`, `pause` and `step` (design `docs/decisions/2026-12-13-home-engine-actions.md`). `answer`, `reply` and `archive` each do their checks, run the `muster` command, make the printed line and read the engine again, and give back done or refused; `answer` can also give back confirm (ask the person first). A confirmed answer and an archive read the engine first and run nothing when that read failed (`unread`). `pause` (Pause → issue) and `step` (a row's step that starts an agent: the design-needed start, the removal of a merged worktree, the track's next skill) read the engine first and run nothing when that read failed, check the track or the row as the surface's data has it after that read (`pausable` and `rowAction` in `model.js`), ask git for the worktree's branch and run nothing when it is not the branch the surface showed (`moved`), and then start the agent. Neither Home runs those commands, starts those agents or decides when an answer asks first by itself: `main.js` and `home/server.js` give the input and draw the result. Native Home gives `step` its own way for a removal (Herdr's Remove worktree dialog, `removeDialog`), which the core calls after its checks; it draws a refusal with Home's warnings (`stepErr`) or as the track pane's message (`saveMsg`).

3. `home/AGENTS.md`. Replace the text

   > `POST /pause` starts the pause skill in the worktree, and is refused where the engine's run owns it (`ownsTree`). `POST /pause` and `POST /next` read the engine first and run nothing when that read fails (`unread`); each also sends the `branch` the page showed, and runs nothing when git says the worktree is on another (`moved`).

   with

   > `POST /pause` and `POST /next` run in the loader core (`pause` and `step` in `load.js`): it reads the engine first and runs nothing when that read fails (`unread`), refuses a Pause where the engine's run owns the worktree (`pausable` in `model.js`), and runs nothing when git says the worktree is on another branch than the `branch` the page showed (`moved`). The server gives the row and draws the result.

   Each old text of steps 2 and 3 is in its file exactly once, on one line, without the `>` mark. If one is not there word for word, stop and report.

4. Run `bash hooks/glossary.test.sh`: its last line is `glossary.test.sh: OK`.

**Verify:** `node --test herdr/mods/forge/load.test.js`

## Not in this plan

- The buttons "Brainstorm" and "Plan" of an empty doc tab in native Home's track pane (`begin` in `main.js`) still call `openAgent` by themselves: issue #575. To move them changes what the button does, so it needs a decision.
- A draft's start and Start work in native Home (`draftStart`, `start`): they are not one of the five actions of the design.
- A tap memory in native Home, an agent kind picker in web Home, a rename of the old names with "step" (design, Cut and why).
