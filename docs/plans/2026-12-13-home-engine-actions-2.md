# Home engine actions, pull request 2 of 3: a row's action as data

**Goal:** one function in `herdr/mods/forge/model.js` says what a row of Home offers: Answer or Reply, its step, and whether Archive is offered. Web Home (`actOf` in `home/server.js`) and native Home (`homeView` in `herdr/mods/forge/main.js`) keep only the mapping from that data to their own tap. Both Homes show the same buttons as today. One test file, the walk, drives every kind of row through the real code of both Homes.

**Design:** `docs/decisions/2026-12-13-home-engine-actions.md`

**Branch:** `feat/home-engine-actions-2`

**Verify the whole feature:** `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

**Before the merge:** the human looks at native Home in Herdr once (design item 8: no test opens Herdr): each row shows the button it showed before (Start on a backlog row, Answer, Reply, Open tab, a track's step, Archive), and one step still starts its agent. The build marks the pull request ready and stops. It does not merge, at any mode.

Followed: design items 6, 7 (2), 8 and 9. `nextStep` in `model.js` ("a track's next step, as data: every surface draws its own button from it") is the pattern: `rowAction` is the same idea one level up. The guard tests of `herdr/mods/forge/load.test.js` (`"main.js keeps no copy of the loader's base"`) and `home/server.test.js` (`"web Home runs no engine action by itself…"`) are the pattern for the two new guards. Learnings: `docs/learnings.md` line 479 (put the "does a run own this worktree" rule in one helper and grep every caller), 41 and 690 (a text-match test does not prove what `main.js` does: the walk runs the real `homeView`).

A choice of this plan, where the design says "the row's main action": the function gives `ask` and `step` as two fields, not one action. Today web Home shows a track's step beside a Reply and native Home shows only Reply on that row. One field could not keep both Homes as they are.

Three facts about "the same buttons as today". The reviewers of this plan ran the old and the new code of both Homes over 2508 made-up rows and found no other difference.

- The design's list of kinds names "pull request". No row of Home draws that today: a row with no worktree has no step, and its title links to the pull request. So `rowAction` gives no step there and `STEP_KINDS` has no `pr`. `nextStep` still gives `pr` to the track pane.
- `rowAction` looks at design-needed, Up next and draft rows before it looks at the run. Native Home looked at the run first. No row has a run and is also one of those three, so nothing changes.
- A paused issue is drawn only by web Home's Backlog page (`GET /backlog`), with "Resume". `homeLanes` drops it from the backlog lane, so native Home never gets that row. If it did, it would now say "Resume", where it said "Start".

Not moved here, on purpose: `ownsTree` stays in `pausable` (`home/server.js`) and in the track pane (`main.js`, the line that sets `live`). Both are about Pause and the track's step, which pull request 3 moves into the loader core.

Rules for every task: paths are from the repository root. Use the words of `GLOSSARY.md` in comments and never a word on an `_Avoid_` line (say "request", never "card", in new text). Before you report a task done, commit it and run `bash hooks/glossary.test.sh`: its last line must be `glossary.test.sh: OK`. Change no file that a task does not name. When an existing assertion that the task does not name fails, stop and report it: do not edit it.

## Task 1
**rowAction in model.js, and the walk's first part**

**Exists because:** the rule "what does this row offer" is an if-chain in each Home, and "a run that owns its worktree gets no second agent" is in both. Without one function in `model.js` the two chains stay.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/row-action.test.js` (new).

**Interfaces it gives** (tasks 2 and 3 use them):

- `rowAction(lane, row, here)`: `lane` is a lane of `homeLanes` (only `lane.key` is read), `row` one of its rows (`row.item`, `row.requests`, `row.reply`, `row.issue`), `here` the repository Home shows (`{ root, on }`) or null. It gives `{ ask, step, archive }`. `ask` is `"answer"` (the row has open requests), `"reply"` (no request, and the run takes a Reply) or null. `step` is null or an object with `kind` and `label`. `archive` is a boolean.
- The step kinds, `STEP_KINDS`: `issue` (`{ kind, label, issue, root, on }`: start or resume work on an issue), `design` (`{ kind, label, task }`: the design-needed or start-needed start, in the main checkout `row.item.root`), `draft` (`{ kind, label, slug, root }`), `tab` (`{ kind, label }`: the row's run owns its worktree, or has none: only its tab can be opened), and the three kinds `nextStep` gives for a track with a worktree: `focus` (`{ kind, label, address }`), `remove` (`{ kind, label, task }`) and `agent` (`{ kind, label, path, task }`).
- `CASES`, exported from `herdr/mods/forge/row-action.test.js` only for that file's own later tests.

**Steps, test first:**

1. Create `herdr/mods/forge/row-action.test.js` with exactly this:

```js
// The walk of a row's action (docs/decisions/2026-12-13-home-engine-actions.md, items 6 and 7): every kind of row goes through model.js rowAction, then through
// the real code of each Home. A kind that a Home neither does nor names as "nothing" fails here.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { rowAction, STEP_KINDS } from "./model.js";

const here = { root: "/r/forge", on: null };
const track = (over = {}) => ({ path: "/w/x", branch: "feat/x", root: "/r/forge", on: null, agents: [], issues: [], merged: false, pr: null, design: null, plan: null, ...over });
const bare = (over = {}) => ({ path: null, root: "/r/forge", on: null, agents: [], issues: [], ...over });
const post = (key, label, branch) => ({ label, post: "/next", fields: { key, repo: "/r/forge", ...(branch ? { branch } : {}), step: label } });
const Q = { id: "q1", kind: "question", run_card: "t_ask", questions: [{ text: "?" }], choices: [["A", "B"]] };
// One case for each kind of row. lane, row: what homeLanes gives. ask, kind, label, archive: what rowAction says (kind and label are the step's).
// web: what actOf gives when the multiplexer answers. native: the label of the row's button in native Home, or null.
// A row is shaped as load.js homeLanes makes it: a backlog row has an issue and no item; every other row has its item, on and run.
const C = (name, lane, key, item, says, extra = {}) => ({ name, lane: { key: lane }, row: item ? { key, item, on: item.on ?? null, run: item.run ?? null, ...extra } : { key, ...extra }, ask: null, kind: null, label: null, archive: false, web: null, native: null, ...says });
export const CASES = [
  C("an issue of the backlog", "backlog", "backlog:#7", undefined, { kind: "issue", label: "Start", web: { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" }, native: "Start" }, { issue: { number: 7, title: "Seven", labels: [], body: "" } }),
  C("a paused issue on web Home's Backlog page", "backlog", "backlog:#3", undefined, { kind: "issue", label: "Resume", web: { label: "Resume", href: "/start?repo=%2Fr%2Fforge&issue=3" }, native: "Resume" }, { issue: { number: 3, title: "Paused: three", labels: [{ name: "paused" }], body: "Branch: `feat/three`" } }), // homeLanes drops a paused issue from the backlog lane: only GET /backlog draws this row
  C("a paused issue in Up next", "planned", "planned:#8", { issue: { number: 8 }, paused: true, root: "/r/forge", on: null }, { kind: "issue", label: "Resume", web: { label: "Resume", href: "/start?repo=%2Fr%2Fforge&issue=8" }, native: "Resume" }),
  C("an issue in Up next", "planned", "planned:#9", { issue: { number: 9 }, paused: false, root: "/r/forge", on: null }, { kind: "issue", label: "Start", web: { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=9" }, native: "Start" }),
  C("an issue in Up next of a repository Home does not have", "planned", "planned:#11", { issue: { number: 11 }, paused: false, root: null, on: null }, {}),
  C("design needed", "needs", "needed::o/forge#10", bare({ needed: { kind: "design-needed", issue: 10, repo: "o/forge" }, issues: [10] }), { kind: "design", label: "Write the design", web: post("needed::o/forge#10", "Write the design"), native: "Write the design" }),
  C("start needed", "needs", "needed::o/forge#12", bare({ needed: { kind: "start-needed", issue: 12, repo: "o/forge" }, issues: [12] }), { kind: "design", label: "Start it with Full access", web: post("needed::o/forge#12", "Start it with Full access"), native: "Start it with Full access" }),
  C("design needed in a repository Home does not have", "needs", "needed::o/other#13", bare({ root: null, needed: { kind: "design-needed", issue: 13, repo: "o/other" } }), {}),
  C("a draft", "flight", "draft::/r/forge:ring", bare({ draft: true, slug: "ring", design: "docs/decisions/ring.md", plan: null }), { kind: "draft", label: "Plan", web: { label: "Plan", href: "/start?repo=%2Fr%2Fforge&draft=ring" }, native: "Plan" }),
  C("a draft with its plan", "flight", "draft::/r/forge:lamp", bare({ draft: true, slug: "lamp", design: "docs/decisions/lamp.md", plan: "docs/plans/lamp.md" }), { kind: "draft", label: "Dispatch", web: { label: "Dispatch", href: "/start?repo=%2Fr%2Fforge&draft=lamp" }, native: "Dispatch" }),
  C("a run that owns its worktree", "flight", "run::t_own:/r/forge", track({ path: "/w/own", run: { card: "t_own", state: "working" }, agents: [{ address: "t1", status: "working" }] }), { kind: "tab", label: "Open tab", native: "Open tab" }),
  C("a run with no worktree", "flight", "run::t_bare:/r/forge", bare({ run: { card: "t_bare", state: "working" } }), { kind: "tab", label: "Open tab" }), // native Home finds no tab to open: no button
  C("a track whose agent works", "flight", "t::/w/busy", track({ path: "/w/busy", agents: [{ address: "t2", status: "working" }] }), { kind: "focus", label: "Open tab", native: "Open tab" }),
  C("a track whose agent asks", "needs", "t::/w/asks", track({ path: "/w/asks", agents: [{ address: "t3", status: "blocked" }] }), { kind: "focus", label: "Answer", native: "Answer" }),
  C("a merged track", "done", "t::/w/old", track({ path: "/w/old", branch: "feat/old", merged: true }), { kind: "remove", label: "Remove worktree", web: post("t::/w/old", "Remove worktree", "feat/old"), native: "Remove worktree" }),
  C("a track with no agent", "flight", "t::/w/x", track(), { kind: "agent", label: "Start", web: post("t::/w/x", "Start", "feat/x"), native: "Start" }),
  C("a merged run that still deploys keeps its worktree", "done", "run::t_dep:/r/forge", track({ path: "/w/dep", merged: true, run: { card: "t_dep", state: "deploying" } }), { kind: "tab", label: "Open tab" }),
  C("a covered run that an agent works on", "flight", "run::t_cov:/r/forge", track({ path: "/w/cov", run: { card: "t_cov", runState: "working", actor: "agent" } }), { kind: "tab", label: "Open tab" }),
  C("a covered run that is merged and cleaned up", "done", "run::t_gone:/r/forge", track({ path: "/w/gone", branch: "feat/gone", merged: true, run: { card: "t_gone", runState: "merged", actor: "cleanup" } }), { kind: "remove", label: "Remove worktree", web: post("run::t_gone:/r/forge", "Remove worktree", "feat/gone"), native: "Remove worktree" }),
  C("a merged pull request with no worktree", "done", "pr::/r/forge#5", bare({ pr: { url: "https://github.com/o/forge/pull/5", number: 5 }, merged: true }), {}), // its title links to the pull request: no step
  C("a run problem", "needs", "problem::t_p", bare({ problem: { card: "t_p", kind: "k", at: 1, text: "x" }, run: undefined }), {}),
  C("a run with an open request", "needs", "run::t_ask:/r/forge", bare({ run: { card: "t_ask", state: "waiting" }, requests: [Q] }), { ask: "answer", kind: "tab", label: "Open tab", native: "Answer" }, { requests: [Q] }),
  C("a workspace that cleanup kept", "needs", "cleanup::k1", bare({ root: null, cleanup: { ...Q, id: "k1", kind: "cleanup" }, run: undefined }), { ask: "answer", native: "Answer" }, { requests: [{ ...Q, id: "k1", kind: "cleanup" }] }),
  C("a Full access run that takes a Reply", "flight", "run::t_rep:/r/forge", track({ path: "/w/rep", branch: "feat/rep", run: { card: "t_rep", state: "turn", reply: true } }), { ask: "reply", kind: "agent", label: "Start", web: post("run::t_rep:/r/forge", "Start", "feat/rep"), native: "Reply" }, { reply: "t_rep" }),
  C("a blocked run with nothing asked", "needs", "run::t_stuck:/r/forge", bare({ run: { card: "t_stuck", state: "ended", blocked: "the session ended" }, requests: [] }), { kind: "tab", label: "Open tab", archive: true }),
];

test("the walk, model.js: rowAction says what each kind of row offers", () => {
  for (const c of CASES) {
    const a = rowAction(c.lane, c.row, here);
    assert.deepEqual({ ask: a.ask, kind: a.step?.kind ?? null, label: a.step?.label ?? null, archive: a.archive }, { ask: c.ask, kind: c.kind, label: c.label, archive: c.archive }, c.name);
    assert.ok(!a.step || STEP_KINDS.includes(a.step.kind), c.name + ": a step kind that STEP_KINDS does not name");
  }
  const step = (name) => { const c = CASES.find((x) => x.name === name); return rowAction(c.lane, c.row, here).step; };
  assert.deepEqual(step("an issue of the backlog"), { kind: "issue", label: "Start", issue: 7, root: "/r/forge", on: null });
  assert.deepEqual(step("a paused issue in Up next"), { kind: "issue", label: "Resume", issue: 8, root: "/r/forge", on: null });
  assert.deepEqual(step("design needed").task.skill, "brainstorm"); assert.deepEqual(step("start needed").task, { skill: "start", args: "#12 --build-with full-access" });
  assert.deepEqual(step("a draft"), { kind: "draft", label: "Plan", slug: "ring", root: "/r/forge" });
  assert.deepEqual(step("a track whose agent asks"), { kind: "focus", label: "Answer", address: "t3" });
  assert.match(step("a merged track").task, /git worktree remove "\/w\/old"/);
  assert.deepEqual(step("a track with no agent"), { kind: "agent", label: "Start", path: "/w/x", task: { skill: "start" } });
});

test("the walk covers every step kind, and no other", () => {
  assert.deepEqual([...new Set(CASES.map((c) => c.kind).filter(Boolean))].sort(), [...STEP_KINDS].sort());
});

// The human's request of 2026-12-13: a part that stays in a shared file says that it can move out, and when. Do not delete the comment; move it with the code.
test("rowAction says in model.js when it moves to a file of its own", () => {
  const text = readFileSync(new URL("./model.js", import.meta.url), "utf8");
  assert.match(text, /ponytail: a row's action \(rowAction, its step kinds\) lives in model\.js/);
  assert.match(text, /candidate for a file of its own\. Move it out when/);
});
```

   Every value in `CASES` was run against the real code when this plan was written. If a case fails after step 3, a line was copied wrong: compare with this plan. Do not change `nextStep`, `ownsTree` or a case to make it pass.

2. Run `node --test herdr/mods/forge/row-action.test.js`: it fails (`model.js` exports no `rowAction`).

3. In `herdr/mods/forge/model.js`, directly after the three lines of `export const designStep = …` (the statement ends with `designArgs(it.needed.issue) } };`) and before the blank line above `const under = (cwd, path) =>`, add:

```js
// --- a row's action (docs/decisions/2026-12-13-home-engine-actions.md) ---
// ponytail: a row's action (rowAction, its step kinds) lives in model.js because it reads only what model.js already makes: the row, its lane and the repository
// that Home shows. It is a candidate for a file of its own. Move it out when a row's action needs more than those three: the state of a surface (a tap that was
// remembered, a field that is open), or anything read from the machine.
// The kinds of step a row can have. Each Home names every one: how it does it, or that it draws nothing (WEB_STEPS in home/server.js, STEP_TAPS in main.js).
// row-action.test.js walks every kind through both Homes.
export const STEP_KINDS = ["issue", "design", "draft", "tab", "focus", "remove", "agent"];
// A row's step: what its button starts or opens, apart from Answer and Reply. it: the row's item. The order is the one both Homes had.
// A run that owns its worktree, or has none, gets "tab": a second agent must never start in the engine's worktree, so only the run's own tab can be opened.
const rowStep = (lane, it) => {
  if (it.needed) return it.root ? { kind: "design", ...designStep(it) } : null;
  if (lane.key === "planned") return it.root ? { kind: "issue", label: it.paused ? "Resume" : "Start", issue: it.issue.number, root: it.root, on: it.on ?? null } : null;
  if (it.draft) return { kind: "draft", label: draftStep(it).label, slug: it.slug, root: it.root };
  if (it.run && (!it.path || ownsTree(it.run, it.merged))) return { kind: "tab", label: "Open tab" };
  return it.path ? nextStep(it) : null; // a row with a worktree: focus, remove or agent (nextStep gives "pr" only with no worktree)
};
// What a row of Home offers, as data: every surface maps it to its own tap and draws nothing for what it cannot do. lane: its lane (only its key is read).
// row: a row of homeLanes. here: the repository Home shows, or null. Gives { ask, step, archive }:
// ask: "answer" (the row has open requests), "reply" (none, and its run takes a Reply) or null. step: see rowStep and STEP_KINDS; a backlog row has an issue
// and no item. archive: whether Archive is offered (archivable). ask and step are two fields because web Home shows a track's step beside a Reply.
export function rowAction(lane, row, here = null) {
  const it = row.item ?? null;
  if (!it) return { ask: null, step: { kind: "issue", label: pausedBranch(row.issue) !== null ? "Resume" : "Start", issue: row.issue.number, root: here?.root ?? null, on: here?.on ?? null }, archive: false };
  return { ask: row.requests?.length ? "answer" : row.reply ? "reply" : null, step: rowStep(lane, it), archive: archivable(it.run, it.requests ?? []) };
}
```

   `designStep`, `draftStep`, `nextStep`, `ownsTree`, `archivable` and `pausedBranch` are all defined in `model.js` already. Change nothing else in that file.

4. Run `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/model.test.js`: all pass.

**Verify:** `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/model.test.js`

## Task 2
**Web Home maps the row's action: actOf, the Archive button and POST /next**

**Exists because:** `actOf` in `home/server.js` is a second copy of the row rule (its own comment says it copies native Home), and `POST /next` works the step out a third time. With `rowAction` in `model.js`, web Home must only map.

**Model:** sonnet

**Files:** `home/server.js`, `home/server.test.js`, `herdr/mods/forge/row-action.test.js`.

**Interfaces it takes:** `rowAction(lane, row, here)` and `STEP_KINDS` of `herdr/mods/forge/model.js`. `rowAction` gives `{ ask, step, archive }`: `ask` is `"answer"`, `"reply"` or null; `archive` is a boolean; `step` is null or one of `{ kind: "issue", label, issue, root, on }`, `{ kind: "design", label, task }`, `{ kind: "draft", label, slug, root }`, `{ kind: "tab", label }`, `{ kind: "focus", label, address }`, `{ kind: "remove", label, task }`, `{ kind: "agent", label, path, task }`. `CASES` of `herdr/mods/forge/row-action.test.js`: each case has `name`, `lane`, `row` and `web` (what `actOf` must give when the multiplexer answers).

**Interfaces it gives:** `WEB_STEPS`, exported from `home/server.js`.

Web Home must act exactly as today: every existing test in `home/*.test.js` passes with no edit (`home/start.test.js` `"actOf gives each row its step"` pins the shapes `actOf` gives).

**Steps, test first:**

1. In `herdr/mods/forge/row-action.test.js` add `import { actOf, WEB_STEPS } from "../../../home/server.js";` after the import from `"./model.js"`, and add at the end of the file:

```js
test("the walk, web Home: actOf maps each row to its link, its post or nothing", () => {
  for (const c of CASES) {
    assert.deepEqual(actOf(c.lane, c.row, { here, up: true }), c.web, c.name);
    assert.equal(actOf(c.lane, c.row, { here, up: false }), null, c.name + ", with no multiplexer");
  }
  const at = (name) => CASES.find((x) => x.name === name);
  const again = (c, key) => actOf(c.lane, c.row, { here, up: true, started: (k) => k === key });
  assert.deepEqual(again(at("a track with no agent"), "track:/w/x"), { label: "Started", done: true }); // a tap is remembered by the track's worktree
  assert.deepEqual(again(at("an issue of the backlog"), "issue:/r/forge#7"), { label: "Started", done: true });
  assert.deepEqual(again(at("a draft"), "draft:/r/forge:ring"), { label: "Started", done: true });
  assert.deepEqual(Object.keys(WEB_STEPS).sort(), [...STEP_KINDS].sort()); // web Home names every kind: a link, a post, or nothing
  assert.ok(Object.values(WEB_STEPS).every((how) => ["link", "post", "none"].includes(how)));
});
```

   In `home/server.test.js` add at the end (`readFileSync` is imported there already):

```js
test("web Home keeps no rule of its own for a row's step: actOf and POST /next map model.js rowAction", () => {
  const text = readFileSync(new URL("./server.js", import.meta.url), "utf8");
  assert.doesNotMatch(text, /nextStep\(|designStep\(/);
  assert.match(text, /rowAction\(/);
  assert.equal((text.match(/ownsTree\(/g) ?? []).length, 1); // only pausable, until Pause moves to the loader core (pull request 3 of the design)
});
```

2. Run `node --test herdr/mods/forge/row-action.test.js home/server.test.js`: the two new tests fail.

3. `home/server.js`:
   - In the import from `"../herdr/mods/forge/model.js"` add `rowAction` and take out `nextStep` and `designStep`. Keep `draftStep` (the Start form uses it), `ownsTree` (`pausable`) and `archivable` (the `POST /archive` handler). After the edits of this step, run `rg -n -w pausedBranch home/server.js`: when the import line is its only hit, take `pausedBranch` out of the import too.
   - Replace the two comment lines above `export function actOf` and the whole function `actOf` with:

```js
// How web Home does each step kind of a row (model.js rowAction, STEP_KINDS): a link to the Start form, a post to /next, or nothing for what only shows a
// Herdr window. herdr/mods/forge/row-action.test.js fails when a kind has no entry here.
export const WEB_STEPS = { issue: "link", draft: "link", design: "post", remove: "post", agent: "post", tab: "none", focus: "none" };
// A row's step on the page: null, a link, a post to /next, or "Started". What the row offers is model.js rowAction; this only maps it.
// No multiplexer (up is false): no step. A row with open requests shows its Answer form, and no step.
export function actOf(lane, row, { here, up, started = () => false }) {
  const a = rowAction(lane, row, here), s = a.step;
  if (!up || a.ask === "answer" || !s) return null;
  const once = (key, v, what) => (started(key, what) ? { label: "Started", done: true } : v);
  const how = WEB_STEPS[s.kind];
  if (how === "link") return s.kind === "issue" ? once(`issue:${s.root}#${s.issue}`, { label: s.label, href: `/start?repo=${encodeURIComponent(s.root)}&issue=${s.issue}` })
    : once(`draft:${s.root}:${s.slug}`, { label: s.label, href: `/start?repo=${encodeURIComponent(s.root)}&draft=${encodeURIComponent(s.slug)}` });
  if (how !== "post") return null;
  // label: the one shown; branch: the one the row's worktree is on. Both are sent back only as a check (POST /next acts when they still hold), never as what runs.
  const it = row.item;
  return once(tapKey(row), { label: s.label, post: "/next", fields: { key: row.key, repo: here?.root ?? "", ...(it.path ? { branch: it.branch } : {}), step: s.label } }, s.label);
}
```

     Keep `tapKey` and its comment, above, as they are.
   - In `actions` replace the whole line that starts `return step + (row.run && archivable(` with this line (`archive` is true only for a row whose item has a run, so the run is read from the item):

```js
    return step + (rowAction(lane, row, here).archive ? post("/archive", { card: row.item.run.card, repo: here?.root ?? "", ...extra }, "Archive") : "");
```
   - In the `POST /next` handler replace these seven lines:

```js
      let folder, p;
      if (it.needed) { folder = it.root; p = core.openAgent(it.root, designStep(it).task, { on: null }); }
      else {
        const s = nextStep(it);
        if (s.kind === "remove") { folder = it.root; p = core.openAgent(it.root, s.task, { on: null, track: it }); }
        else { folder = s.path; p = core.openAgent(s.path, s.task, { on: null, track: it }); }
      }
```

     with:

```js
      const s = rowAction(lane, row, here).step; // the step actOf drew a post for: design, remove or agent
      const folder = s.kind === "agent" ? s.path : it.root; // an agent step works in the track's worktree; the design start and the removal work from the main checkout
      const p = core.openAgent(folder, s.task, { on: null, ...(s.kind === "design" ? {} : { track: it }) });
```

4. Run `node --test herdr/mods/forge/row-action.test.js home/start.test.js home/track.test.js home/server.test.js home/answer.test.js home/backlog.test.js home/reply.test.js`: all pass, the old ones with no edit.

**Verify:** `node --test herdr/mods/forge/row-action.test.js home/start.test.js home/track.test.js home/server.test.js home/answer.test.js home/backlog.test.js home/reply.test.js`

## Task 3
**Native Home maps the row's action: homeView and its step taps**

**Exists because:** `homeView` in `herdr/mods/forge/main.js` holds the first copy of the row rule and of the worktree-owner rule. With `rowAction` in `model.js`, native Home must only map each step kind to its tap.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/row-action.test.js`, `herdr/mods/forge/load.test.js`.

**Interfaces it takes:** `rowAction(lane, row, here)` and `STEP_KINDS` of `herdr/mods/forge/model.js`. `rowAction` gives `{ ask, step, archive }`: `ask` is `"answer"`, `"reply"` or null; `archive` is a boolean; `step` is null or one of `{ kind: "issue", label, issue, root, on }`, `{ kind: "design", label, task }`, `{ kind: "draft", label, slug, root }`, `{ kind: "tab", label }`, `{ kind: "focus", label, address }`, `{ kind: "remove", label, task }`, `{ kind: "agent", label, path, task }`. A backlog row has `row.issue` and no `row.item`. `CASES` of `herdr/mods/forge/row-action.test.js`: each case has `name`, `lane`, `row`, `archive` and `native` (the label of the row's button in native Home, or null). `home(status)` and `cx` of `herdr/mods/forge/fake-herdr.js` run the real `main.js` on stand-ins.

**Steps, test first:**

1. In `herdr/mods/forge/row-action.test.js` add `import { home } from "./fake-herdr.js";` after the other imports, and add at the end of the file:

```js
test("the walk, native Home: homeView gives each row its button, and Archive where it is offered", () => {
  const v = home({ runs: [], requests: [] });
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here }); // data: spaceAt (runTab, the Remove dialog) reads data.worktrees
  for (const c of CASES) {
    v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
    const r = v.h.homeView().lanes[0].rows[0];
    assert.equal(r.act?.label ?? null, c.native, c.name);
    assert.equal(r.drop?.label ?? null, c.archive ? "Archive" : null, c.name + ": Archive");
  }
  assert.deepEqual(Object.keys(v.h.stepTaps()).sort(), [...STEP_KINDS].sort()); // native Home has a tap for every kind
});
```

   In `herdr/mods/forge/load.test.js`, in the test `"main.js keeps no copy of the loader's base"`, add directly after the line that holds `/this\.core\.answer\(/`:

```js
  assert.match(text, /rowAction\(/); // what a row offers is model.js rowAction: homeView only maps it
  assert.equal((text.match(/ownsTree\(/g) ?? []).length, 1); // only the track pane, until Pause and the step move to the loader core (pull request 3 of that design)
```

2. Run `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js`: the new test and that guard fail.

3. `herdr/mods/forge/main.js`:
   - In the import from `"./model.js"` add `rowAction` and take out `archivable` (after this task `homeView` was its only use: check with `rg -n -w archivable herdr/mods/forge/main.js` and keep it if another use is left). `ownsTree`, `nextStep`, `draftStep` and `designStep` stay imported.
   - Directly above the comment line `// The Herdr adapter: everything load.js needs from the multiplexer. view: the mod copy (for spaceAt).` add:

```js
// Each step kind of a row (model.js rowAction, STEP_KINDS) as native Home's tap. What only shows a Herdr window is here: a focus, the run's tab, the Start
// dialog, the agent picker, Herdr's own Remove dialog. v: the view. s: the step. it: the row's item. tab: the run's tab (runTab), or null.
// row-action.test.js fails when a kind has no entry.
const STEP_TAPS = {
  issue: (v, s) => ({ label: s.label, go: () => v.openStart(s.issue, s.root, s.on) }),
  design: (v, s, it) => v.designStart(it),
  draft: (v, s, it) => v.draftAct(it, it.root, it.on),
  tab: (v, s, it, tab) => tab, // a run row never runs next(): that would start a second agent in the engine's worktree
  focus: (v, s, it) => v.next(it, { root: it.root, on: it.on }, s),
  remove: (v, s, it) => v.next(it, { root: it.root, on: it.on }, s),
  agent: (v, s, it) => v.next(it, { root: it.root, on: it.on }, s),
};
```

   - In the method `next` change the signature `next(t, ctx = { root: this.root, on: this.on }) {` to `next(t, ctx = { root: this.root, on: this.on }, s = nextStep(t)) {` and delete its first body line `const s = nextStep(t);`. The track pane still calls `this.next(tr)` with one argument.
   - Directly above the comment `// Home as lanes of rows (model.js homeRow / backlogRow), each with its one action. order: the rows top to bottom, as j/k walk them.` add:

```js
  stepTaps() { return STEP_TAPS; }
  // A row's step as this surface's button ({ label, go }), or null.
  stepAct(s, it, tab) { return s ? STEP_TAPS[s.kind]?.(this, s, it, tab) ?? null : null; }
```

   - In `homeView`: delete the inner function `act` (the six lines from `const act = (g, it) => {` to its closing `};`). Keep the `jump` line. Replace the statement that starts `const lanes = v.lanes.map((lane) => ({ ...lane, rows: lane.rows.map((row) => {` and ends `}) }));` with:

```js
    const lanes = v.lanes.map((lane) => ({ ...lane, rows: lane.rows.map((row) => {
      const a = rowAction(lane, row, here), it = row.item ?? null; // what the row offers is model.js rowAction; this only maps it
      if (!it) return { ...row, act: this.stepAct(a.step, null, null), jump: null }; // a backlog row has an issue and no item
      const tab = it.run ? this.runTab(it) : null;
      const ask = a.ask === "answer" ? { label: "Answer", go: (cx) => this.toggleAsk(row.key, row.requests, it.on ?? null, cx) }
        : a.ask === "reply" ? { label: "Reply", go: (cx) => this.toggleReply(row.key, it.run, it.on ?? null, cx) } : null;
      const drop = a.archive ? { label: this.armed?.card === it.run.card && Date.now() - this.armed.at < 10000 ? "Archive?" : "Archive", go: (cx) => this.archive(it.run, it.on ?? null, cx) } : null; // a stale run: one tap arms, the second archives
      return { ...row, act: ask ?? this.stepAct(a.step, it, tab), tab: ask ? tab : null, drop, jump: it.path ? jump(it) : null };
    }) }));
```

     The first line of `homeView` (`const here = this.hereRepo(), v = this.core.homeLanes(here), now = Date.now();`) and its `return` line stay as they are.

4. Run `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-rail.test.js herdr/mods/forge/engine-answer.test.js`: all pass, the old ones with no edit.

**Verify:** `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-rail.test.js herdr/mods/forge/engine-answer.test.js`

## Task 4
**The agent files say where a row's action lives**

**Exists because:** `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` do not name `rowAction`, so the next agent would add a rule for a row's button to a surface again.

**Model:** sonnet

**Files:** `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`, `herdr/mods/forge/load.test.js`.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js`, in the test `"the agent files and the glossary say how Home is built"`, add directly before its closing `});`:

```js
  assert.match(mod, /each row's action \(.rowAction.:/);
  assert.match(rd("../../../home/AGENTS.md"), /.actOf. in .server\.js. only maps its step kinds \(.WEB_STEPS.\)/);
```

   Run `node --test herdr/mods/forge/load.test.js`: that test fails.

2. `herdr/mods/forge/AGENTS.md`. Replace the text

   > `model.js` is pure logic: lanes, rows, command lines, each row's next step.

   with

   > `model.js` is pure logic: lanes, rows, command lines, each row's next step, and each row's action (`rowAction`: Answer or Reply, the row's step, and whether Archive is offered). Both Homes only map its step kinds (`STEP_KINDS`) to their own taps: `STEP_TAPS` in `main.js` and `WEB_STEPS` in `home/server.js`. `row-action.test.js` walks every kind of row through both. A new kind of step is added in `model.js` first, then in both maps and in that walk. A comment at the head of `rowAction` says when it moves to a file of its own.

3. `home/AGENTS.md`. Replace the text

   > A rule about loading or starting goes in `load.js`, logic about rows and command lines in `model.js`; `home/` only draws and routes.

   with

   > A rule about loading or starting goes in `load.js`, logic about rows and command lines in `model.js`; `home/` only draws and routes. What a row offers is `rowAction` in `model.js`: `actOf` in `server.js` only maps its step kinds (`WEB_STEPS`) to a link, a post or nothing, and `herdr/mods/forge/row-action.test.js` walks every kind of row through it.

   Each old text of steps 2 and 3 is in its file exactly once, on one line, without the `>` mark. If one is not there word for word, stop and report.

4. Run `bash hooks/glossary.test.sh`: its last line is `glossary.test.sh: OK`.

**Verify:** `node --test herdr/mods/forge/load.test.js`

## Not in this plan

- Pull request 3 of the design: Pause and a row's step run through the loader core, with the read of the engine and the branch check for both Homes. It also takes `ownsTree` out of `pausable` and the track pane, and it is the place for the issues #571 and #572 (a failed read of the engine must stop a confirmed answer and an archive).
- A rename of the old names with "step" (design, Cut and why).
