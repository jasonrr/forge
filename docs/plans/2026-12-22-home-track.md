# An open track: the peek beside the list and the Track page, one component in the new look

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Goal:** Space, or a click on a row's title, opens the track beside the list. The same component is the full Track page. Both have one header (title, status, phases) and six tabs: Overview, Chat, Plan, Design, PR, Issues. The address says which track and which tab is open, so a reload and a shared link show the same. A typed text is never lost. A tab with nothing says so, and a track that is gone says so.

**Branch:** `feat/home-track`, cut from `main` at f14a573d, which has the new Home lists (#866) and Start work (#872).

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## How to use the code in this plan

Each task holds its complete code: a patch (a fence named `diff …`), a list of exact replacements where that is shorter, as in files with very long lines (a fence named `js …`), or both. Each task gives the commands that put them in, from the worktree root, and expects this file at `docs/plans/2026-12-22-home-track.md`.

They were applied in this order to `main` at f14a573d. After each task all of `node --test home/*.test.js` passes (one test is a known `todo`) and `node home/layout-check.mjs --require` exits 0. If one does not apply because `main` moved, make the same change by hand and keep the tests as they are.

`main` has some of it already, and the plan builds on that: `typedOf` keeps the texts of open rows by the name that the form had when it was sent (`nameOf`, `forget`, `find` in `home/app/taps.js`), and a text typed after the send stays. Task 2 takes the same rule to a track. The layout check walks opening rows on a phone (its rules q, r and s) and keys in the Backlog's search box: they stay as they are.

## Decisions and learnings followed

- `docs/decisions/2026-12-22-home-redesign.md`, item 2 and "Decided after approval". The look is the approved mockup's peek and Track views; the measures are in `TRACK_CSS` (Task 4).
- `docs/decisions/2026-12-12-web-home-track-page.md` and `docs/decisions/2026-12-18-web-home-client-app.md`: Preact with no build step, one app, the server keeps every rule and finds every file from its own row.
- `home/AGENTS.md`: no inline style or script, `#page` stays the same element, a typed text is never replaced, each form sends `repo`, `track` and `tab`, a chat box or an open editor never holds new data back.
- `docs/learnings.md`. web-home-client-app-6: count the open streams before a view keeps one open, and run pairs of events that cross in a browser. web-home-client-app-4: `defaultValue` does not change a field the person touched, so say for each move whether the form is a new one; for each old test say where its fact goes. web-home-client-app-3: ask `elementFromPoint` what a tap hits. web-home-client-app-2: draw each tab in the layout check. home-state-map: what the code can remember belongs in the state of the walk.

## Today's Track page and where each part goes

| Today | New place |
|---|---|
| ← Home | The way back in the header, with the name of the list the person came from |
| Repository and branch | Header, first line |
| Rail: status word, phase | Header: the list's own icon and words, and the six phases |
| Rail: headline, text, deliveries, questions, Allow and Deny, all buttons, their agent menus | The card: on the Overview always, on each other tab while the track waits for the person |
| Rail: Reply | The box in the foot, on each tab but an open Chat; while something is asked, the card has it |
| Rail: how long it is like this | The facts: "Last change" |
| Rail: plan bar, count, current task | Overview, Plan; the count is also on the Plan tab |
| Rail: pull request, checks, review, commits ahead | The facts, Linked; and the PR tab |
| Rail: agents | The facts, Runs in |
| Rail: latest commit; Overview: all commits | Overview, Recent work |
| Overview: the plan's tasks | Overview, Plan; and the Plan tab above the text |
| Chat, with End session, pictures, tool groups | Chat |
| Plan, Design, Edit, the editor, its refusals | Plan, Design |
| Pull request row, its text | PR |
| Issue rows | Issues |
| Refresh, New data | Header |
| Lines of an error, "code changed", toasts | The same lines above the page; beside the list the list has them |
| "That track is gone" after a jump to Home | The track's own place says it, with the way back and the texts that were typed there |

New: the activity strip with its 24 parts (the time, tool calls, failed, commits, waited), a designed text in each empty tab, `Open full page` and Close. Nothing of today's page is without a place.

## What proves that today's behaviour stays

| Behaviour | Test |
|---|---|
| Every form of a track posts its place, and is there once | `app.test.js` "Track: every form of a track posts its place …" |
| The row's questions and buttons are the list's own | `app.test.js` "Track: the Overview and the facts …" (the same `Ask` and `Acts`) |
| The chat is mounted when its tab is first shown and stays the same element | `app.test.js` "Track: the Chat tab is an app link …"; the walk of `layout-check.mjs` |
| A document's text, base, branch and file stay together; Cancel and a save that ran end them, but not a text typed after the save was sent | `app.test.js` tests of `typedOf`; the walk of `layout-check.mjs` |
| The text of the chat box outlives a tab, a track and a reload | `chat.test.js` |
| New data never closes an editor or empties a field | `app.test.js` "docKeep …"; `states.test.js` table 5, "new data arrives" |
| `#page` is the same element; the chat is not mounted again by a resize | `app.test.js`; the walk of `layout-check.mjs` |
| The server opens only files of its own rows | `track.test.js`, not changed |

## What crosses, and what holds it

| Sequence | Rule | Held by |
|---|---|---|
| One request is drawn in the row, its open part and the card of the open track, and a second button is pressed while the first tap runs | A tap turns off every form with the same action and the same `id`, `card` or `key`, until its answer | Task 2: `app.test.js` "taps: a tap turns off every form …", table 2 of `states.js` ("press the same answer elsewhere"); Task 5: the Chrome walk |
| The second POST comes all the same (another browser) | The server refuses it already, and runs nothing: `guard` in `home/server.js` holds `/answer:<id>` while the first runs, whichever choice it names. No new server code | `server.test.js` "while a start runs, an answer runs at once …" (Task 2 adds another choice of the same request), `api.test.js` "a second start while one runs, and a second answer to one request …" |
| ArrowDown, Space or End after a click in the track | They scroll the track. j and k move the selection | Task 3: `homeKey`, table 5 ("click in the track", "an arrow key"); Task 5: the walk |
| A text is typed and the window crosses the width of the peek | The text stays: reply and chat, peek and page | Task 5: the walk |
| j is held with the Chat tab open | 1 or 2 streams open, when the steps rest | Task 3: `streamOf`; Task 5: the walk counts `EventSource` |
| Back in an editor | One press leaves the tab. Edit, Save and Cancel are no places of their own | Task 3: `onlyEdit`; Task 5: the walk |
| The person leaves an editor while its save runs, opens it again and types on | The newer text stays, and is merged against the text that was saved. A reply does the same, by the rule of the open rows | Task 2: `forget` and `find`, `app.test.js` "typedOf: an edit of a document …"; Task 5: the walk |
| A reload while a message is on its way | Its text is in the box again. It may have been sent, and the chat above shows that | Task 2: `chat.test.js` |
| Escape with a menu, a row and the peek open | They close in that order, and the row has the focus (a toast goes before the row) | Task 3: `homeKey`; Task 5: the walk |
| A question over a chat in a low window | The card is one line, "Answer the request: Merge / Send back", and a tap opens it. A card capped at 30% of the height was tried on paper: at 844 x 390 it leaves no room for the log | Task 4: rule j at 390 x 500 and 844 x 390; Task 5: with a phone's keyboard |

## Task 1
**The server says what each tab has, and one function says why a tab is empty**

**Exists because:** today a track with no design has no Design tab, the Chat tab comes and goes, and a tab can be blank; a peek that keeps its tab from row to row needs each tab always there.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/api.test.js`, `home/app.test.js`, `home/app/logic.js`, `home/app/views.js`, `home/events.test.js`, `home/load.js`, `home/model.js`, `home/model.test.js`, `home/page.js`, `home/server.js`, `home/server.test.js`, `home/track.test.js`

**Interfaces:** Takes nothing. Gives:
- `GET /api/track`: `tabs` is `[{ key, label, count, on, empty }]`, always the six of `TABS` in `home/page.js`: `overview`, `chat`, `plan`, `design`, `pr`, `issues`. `count` is a text ("1/2", "#12", "1" or ""). `empty` is true when the tab has nothing. No `tab`, or an unknown one, is `overview`. `pane.kind` of the Overview is `overview`, with `tasks`. `pane.step` is the row's next step for an empty tab, or null.
- `tabEmpty(data)` in `home/app/logic.js`: null when the open tab has something, else `{ key, title, text, act, step }`. `act` is `{ label, tab }` or `{ label, href }`, the one way on.
- The digest of `/events?at=track` holds Home's data too, so one stream is enough for a page that shows a track beside the list.
- Pass-throughs, all in `trackParts`: `tabs[].count`, `tabs[].empty`, `pane.step`, `pane.tasks` on the Overview. The engine does not change.

**Steps, test first:**

1. Notes. Pattern: `EMPTY` in `home/model.js` and `needsSay` in `home/app/logic.js` (one function has the words, the view only draws them). The words are the mockup's. A Sandboxed run has a Chat tab that says "A Sandboxed run has no chat. Its questions show here."
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-1-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
awk '/^```js task-1-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```diff task-1-tests
diff --git a/home/events.test.js b/home/events.test.js
--- a/home/events.test.js
+++ b/home/events.test.js
@@ -111,2 +111,10 @@ test("a change of what the page shows gives exactly one changed", async () => {
 
+test("a change of another row reaches the stream of a page that shows a track: Home's list or its rail is beside it", async () => {
+  const s = setup(), t = await open(s.app), before = changes(t);
+  s.f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "working", title: "Another track", repo: "o/forge", clone: "/r/forge", branch: "feat/y", base: "main" });
+  await s.follows[0].onChange();
+  assert.equal(changes(t), before + 1);
+  t.close();
+});
+
 test("a change only the track shows goes to the track's stream only", async () => {
diff --git a/home/track.test.js b/home/track.test.js
--- a/home/track.test.js
+++ b/home/track.test.js
@@ -7,2 +7,3 @@ import { EMPTY } from "./model.js";
 import { TONE_LABEL } from "./design.js";
+import { tabEmpty } from "./app/logic.js";
 
@@ -30,3 +31,3 @@ const rowsOf = (d) => d.lanes.flatMap((l) => l.rows);
 const at = { repo: "/r/forge", path: "/w/feat-x" }, from = { repo: "/r/forge", track: "/w/feat-x", tab: "plan", branch: "feat/x" };
-const tk = async (app, q = at, status = 200) => { const r = await app(GET("/api/track", q)); assert.equal(r.status, status); return JSON.parse(r.body); }; // GET /api/track as data
+const tk = async (app, q = { ...at, tab: "design" }, status = 200) => { const r = await app(GET("/api/track", q)); assert.equal(r.status, status); return JSON.parse(r.body); }; // GET /api/track as data
 const flat = (v) => (typeof v === "string" ? v : v && typeof v === "object" ? Object.values(v).map(flat).join("\n") : ""); // every string of it, to look for a text
@@ -49,3 +50,3 @@ test("the page shows the design, the agents and the commits", async () => {
 
-test("each tab shows its own part, and an unknown tab is the design", async () => {
+test("each tab shows its own part, and an unknown tab is the overview", async () => {
   const { app } = setup(), tab = (t) => tk(app, { ...at, tab: t });
@@ -56,3 +57,3 @@ test("each tab shows its own part, and an unknown tab is the design", async () =
   assert.equal((await tab("issues")).pane.rows[0].url, "https://github.com/o/forge/issues/7");
-  assert.ok((await tab("nope")).pane.html.includes("<h1>The design</h1>"));
+  for (const t of ["nope", "overview"]) assert.deepEqual([(await tab(t)).place.tab, (await tab(t)).pane.tasks], ["overview", plan.pane.tasks], t);
 });
@@ -70,3 +71,3 @@ test("a missing file says so", async () => {
   f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: "docs/plans/gone.md", designText: "" };
-  assert.equal((await tk(app)).pane.invite.title, EMPTY.tab.design[0]);
+  assert.equal(tabEmpty(await tk(app)).title, "No design.");
   assert.match((await tk(app, { ...at, tab: "plan" })).error, /^can't read docs\/plans\/gone\.md/);
@@ -249,6 +250,6 @@ test("Pause comes back after the minute while the step's agent works in a place
 
-test("the Chat tab shows only with a relay, and tab=chat without one is the design", async () => {
+test("the Chat tab is always there; with no chat it is empty and says why", async () => {
   const chat = { id: "s1", agent: "claude", lines: true, interrupt: true };
   const on = await tk(setup({ run: { chat } }).app, { ...at, tab: "chat" });
-  assert.deepEqual([on.place.tab, on.tabs.some((t) => t.key === "chat")], ["chat", true]);
+  assert.deepEqual([on.place.tab, on.tabs.find((t) => t.key === "chat").empty], ["chat", false]);
   assert.ok(on.chat.html.includes('action="/chat/send"') && !on.chat.html.includes("<script") && !on.chat.html.includes("<noscript>"));
@@ -256,6 +257,4 @@ test("the Chat tab shows only with a relay, and tab=chat without one is the desi
   assert.deepEqual([other.place.tab, other.chat.id], ["design", "s1"]); // the chat is in the data on every tab
-  for (const tab of ["design", "chat"]) {
-    const off = await tk(setup().app, { ...at, tab });
-    assert.ok(!off.tabs.some((t) => t.key === "chat") && !off.chat && off.pane.html.includes("<h1>The design</h1>"), tab);
-  }
+  const off = await tk(setup().app, { ...at, tab: "chat" });
+  assert.deepEqual([off.place.tab, off.chat, tabEmpty(off).title], ["chat", null, "No chat."]);
 });
@@ -288,6 +287,6 @@ test("an empty design tab offers the step again, an empty pr or issues tab does
   const { f, app } = setup(); noDesign(f);
-  assert.equal((await tk(app)).pane.invite?.step, true);
-  for (const tab of ["pr", "issues"]) assert.equal((await tk(app, { ...at, tab })).pane.invite?.step ?? false, false, tab);
+  assert.equal((await tk(app)).pane.step, true);
+  for (const tab of ["pr", "issues"]) assert.equal((await tk(app, { ...at, tab })).pane.step ?? false, false, tab);
   const w = setup({ agents: [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }] }); noDesign(w.f);
-  assert.equal((await tk(w.app)).pane.invite?.step ?? false, false);
+  assert.equal((await tk(w.app)).pane.step, false);
 });
@@ -312,3 +311,3 @@ test("Pause starts the agent the person picked, and the default for none or an u
 
-test("a terminal chat with an open request: the Answer block is in the rail and Chat is the first tab", async () => {
+test("a terminal chat with an open request: the Answer block is in the data of the Chat tab too", async () => {
   const { app } = setup({ run: { chat: { id: "s1", agent: "claude", lines: true, interrupt: true } }, request: true });
@@ -317,3 +316,3 @@ test("a terminal chat with an open request: the Answer block is in the rail and
   assert.ok(d.chat.html.includes("claude · terminal") && d.chat.html.includes(">Stop</button>"));
-  assert.equal(d.tabs[0].key, "chat");
+  assert.equal(tabEmpty(d), null);
 });
@@ -329 +328,27 @@ test("Home and Track display the loop phase next to activity", async () => {
 });
+
+// What tabEmpty reads of GET /api/track. has: the tabs that have something.
+const EMPTY_OF = (on, { has = [], at: phase = null, where = "terminal", group = "work", requests = [], step = false, edit = null } = {}) => tabEmpty({ tabs: ["overview", "chat", "plan", "design", "pr", "issues"].map((key) => ({ key, on: key === on, empty: key !== "overview" && !has.includes(key) })),
+  t: { phase: phase === null ? null : { at: phase }, runs: { where }, status: { group }, repo: { root: "/r/forge", label: "forge" } }, pane: { step, edit }, rail: { ask: { requests } } });
+test("an empty tab says what is missing, why, and one way on", () => {
+  const says = (...a) => { const e = EMPTY_OF(...a); return [e.title, e.text, e.act.label, e.act.tab ?? e.act.href]; };
+  assert.deepEqual(says("plan", { has: ["design"] }), ["No plan.", "The design comes first.", "Read the design", "design"]);
+  assert.deepEqual(says("plan", { has: ["chat"], at: 1 }), ["No plan.", "The agent is writing it now.", "Open the chat", "chat"]);
+  assert.deepEqual(says("plan", { at: 1, group: "idle" }), ["No plan.", "No agent is writing it now.", "See the overview", "overview"]);
+  assert.deepEqual(says("plan", { at: 2, where: "sandbox" }), ["No plan.", "This work went straight to the build.", "See its steps", "chat"]);
+  assert.deepEqual(says("design", { has: ["plan"], at: 2 }), ["No design.", "This work was small enough to start with a plan.", "Read the plan", "plan"]);
+  assert.deepEqual(says("design", { at: 2 }), ["No design.", "This work went straight to the build.", "See the overview", "overview"]);
+  assert.deepEqual(says("design", { has: ["chat"], at: 0 }), ["No design.", "The agent is still working on it.", "Open the chat", "chat"]);
+  assert.deepEqual(says("pr", { has: ["plan"], at: 1 }), ["No pull request.", "The agent opens a draft when it starts to build.", "Read the plan", "plan"]);
+  assert.deepEqual(says("issues"), ["No linked issue.", "This track started from a brief.", "See the backlog of forge", "/backlog?repo=%2Fr%2Fforge"]);
+  const boxed = "A Sandboxed run has no chat. Its questions show here.";
+  assert.deepEqual(says("chat", { where: "sandbox" }), [boxed, "What it did last is below.", "See the overview", "overview"]);
+  assert.deepEqual(says("chat", { where: "sandbox", requests: [{ typed: "note" }] }).slice(0, 2), [boxed, "You can leave a note for the next step below."]);
+  assert.deepEqual(says("chat").slice(0, 2), ["No chat.", "No agent on this track can chat now."]);
+  assert.deepEqual([EMPTY_OF("design", { step: true }).step, EMPTY_OF("design").step], [true, false]); // the row's step fills it
+});
+test("a tab with something to show has no empty state; an open editor is never replaced by one", () => {
+  for (const tab of ["chat", "plan", "design", "pr", "issues"]) assert.equal(EMPTY_OF(tab, { has: [tab] }), null, tab);
+  assert.equal(EMPTY_OF("overview"), null);
+  assert.equal(EMPTY_OF("plan", { edit: { text: "typed" } }), null); // the file went while a person edits it
+});
```

```js task-1-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/api.test.js","/feat-x\", ...q }) })","/feat-x\", tab: \"design\", ...q }) })"],
  ["home/api.test.js","ual(d.tabs, [{ key: \"design\", label","ual(d.tabs.map((t) => [t.key, t.label, t.count, t.on, t.empty]), [[\"overview\", \"Overview\", \"\", false, false], [\"chat\", \"Chat\", \"\", false, true], [\"plan\", \"Plan\", \"1/2\", false, false], [\"design\", \"Design\", \"\", true, false], [\"pr\", \"PR\", \"#12\", false, false], [\"issues\", \"Issues\", \"1\", false, false]","]);\n  assert.d"],
  ["home/api.test.js","asks: [], invite: null });\n  ass","asks: [], step: false });\n  ass"],
  ["home/api.test.js","dex\"]);\n  assert.equal((await track(app, { tab: \"nope\" })).place.tab, \"design\");\n});\n\nte","dex\"]);\n  const over = await track(app, { tab: \"nope\" });\n  assert.deepEqual([over.place.tab, over.tabs.find((t) => t.on).key, over.pane, over.rail.state.plan.current], [\"overview\", \"overview\", { kind: \"overview\", tasks: [{ n: 1, title: \"First thing\", done: true }, { n: 2, title: \"Second thing\", done: false }] }, \"Second thing\"]);\n});\n\nte"],
  ["home/api.test.js",".pane.html, invite: null });\n  ass",".pane.html });\n  ass"],
  ["home/api.test.js","sues/7\" }], invite: null });\n});\n\n","sues/7\" }] });\n});\n\n"],
  ["home/api.test.js","empty tab says what it waits for, and only","empty tab is marked as empty, and only"],
  ["home/api.test.js","s = [];\n  const invite = async (tab) => (await track(app, { tab })).pane.invite, [title, text] = EMPTY.tab.design;\n  assert.dee","s = [];\n  assert.dee"],
  ["home/api.test.js","asks: [], invite: { title, text, st","asks: [], step: true });\n  for (const tab of [\"chat\", \"plan\", \"pr\", \"issues\"]) { const t = await track(app, { tab }); assert.deepEqual([t.tabs.find((x) => x.on).empty, !!t.pane.step], [true, false], tab); }","\n  assert.equa"],
  ["home/api.test.js","dit, gone.pane.invite], [null, null, null]);\n});\n\nt","dit, gone.tabs.find((t) => t.on).empty], [null, null, false]);\n});\n\nt"],
  ["home/api.test.js","ith none, tab=chat is the design\", async (","ith none, the Chat tab is there and empty\", async ("],
  ["home/api.test.js","([on.tabs[0], on.pane","([on.tabs[1], on.pane"],
  ["home/api.test.js",": \"Chat\", on: true }, { kind",": \"Chat\", count: \"\", on: true, empty: false }, { kind"],
  ["home/api.test.js"," off.tabs[0].on], [on"," off.tabs[1].on], [on"],
  ["home/api.test.js","tab, none.tabs.map((t) => t.key)], ","tab, none.pane, none.tabs[1].empty, none.rail.acts[0].fields.tab], [null, \"chat\", { kind: \"chat\" }, true, \"chat\"]",");\n});\n\ntest(\""],
  ["home/api.test.js","t tab of [\"chat\", \"d","t tab of [\"overview\", \"chat\", \"d"],
  ["home/app.test.js","Of, rowsOf } from \".","Of, rowsOf, tabEmpty } from \"."],
  ["home/app.test.js","/feat-x\", ...q }) })","/feat-x\", tab: \"design\", ...q }) })"],
  ["home/app.test.js",", [[\"a\", \"Design\", at(\"design\"), \"on\"], [\"a\", \"",", [[\"a\", \"Overview\", at(\"overview\"), null], [\"a\", \"Chat\", at(\"chat\"), null], [\"a\", \""],
  ["home/app.test.js","], [\"a\", \"PR #12 (draft)\", at(\"pr\"), null], [\"a\", \"Issues (1)\", at(\"iss","], [\"a\", \"Design\", at(\"design\"), \"on\"], [\"a\", \"PR #12\", at(\"pr\"), null], [\"a\", \"Issues 1\", at(\"iss"],
  ["home/app.test.js","(data.pane.invite.step, tru","(data.pane.step, tru"],
  ["home/app.test.js",", \"div\", \"invite\"), posts ",", \"div\", \"hnil\"), posts "],
  ["home/app.test.js","ds[1])], [data.pane.invite.title, data.pane.invite.text]);\n ","ds[1])], [tabEmpty(data).title, tabEmpty(data).text]);\n "],
  ["home/app.test.js","ata.pane, invite: { ...data.pane.invite, step: false } } })), []","ata.pane, step: false } })), []"],
  ["home/app.test.js","bs\").kids[0], off = t","bs\").kids[1], off = t"],
  ["home/model.test.js","th bug');\n  assert.deepEqual(EMPTY.tab.pr, [\"No pull request yet\", \"The build step opens a draft when it starts.\"]);\n});\ntest(\"","th bug');\n});\ntest(\""],
  ["home/server.test.js",".ok(b.tabs[0].key === \"",".ok(b.tabs.find((t) => t.on).key === \""],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-1-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
awk '/^```js task-1-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```diff task-1-code
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -337,2 +337,22 @@ export const covered = (high, v) => (v.scale > 1 ? 0 : Math.max(0, high - v.heig
 
+// --- An open track ---
+// What the open tab of a track says when it has nothing to show, or null when it has something. The one place that decides it, so a tab is never blank. d: GET /api/track's data.
+// Gives { key, title, text, act, step }: act is { label, tab } or { label, href }; step: the row's own step fills the tab, so its button stands there too.
+export function tabEmpty({ tabs, t, pane, rail }) {
+  const tab = tabs.find((x) => x.on), has = (key) => !tabs.find((x) => x.key === key).empty;
+  if (!tab.empty || pane.edit) return null;
+  const at = t.phase?.at ?? 0, boxed = t.runs.where === "sandbox", busy = ["work", "wrap", "needs"].includes(t.status.group), over = { label: "See the overview", tab: "overview" };
+  const look = has("chat") ? { label: "Open the chat", tab: "chat" } : boxed && tab.key !== "chat" ? { label: "See its steps", tab: "chat" } : over, plan = has("plan") ? { label: "Read the plan", tab: "plan" } : look;
+  const writes = busy ? "The agent is" : "No agent is", small = "This work went straight to the build.";
+  const says = {
+    chat: boxed ? ["A Sandboxed run has no chat. Its questions show here.", (rail.ask?.requests ?? []).some((q) => q.typed) ? "You can leave a note for the next step below." : "What it did last is below.", over] : ["No chat.", "No agent on this track can chat now.", over],
+    plan: ["No plan.", at === 0 ? "The design comes first." : at === 1 ? writes + " writing it now." : small, at === 0 && has("design") ? { label: "Read the design", tab: "design" } : look],
+    design: ["No design.", at === 0 ? (busy ? "The agent is still working on it." : writes + " writing it now.") : has("plan") ? "This work was small enough to start with a plan." : small, plan],
+    pr: ["No pull request.", "The agent opens a draft when it starts to build.", plan],
+    issues: ["No linked issue.", "This track started from a brief.", t.repo ? { label: "See the backlog of " + t.repo.label, href: hrefOf({ page: "backlog", params: { repo: t.repo.root } }) } : over],
+  };
+  const [title, text, act] = says[tab.key];
+  return { key: tab.key, title, text, act, step: !!pane.step };
+}
+
 // The heading of the page and the title of its tab. n: how many tracks need the person, when known.
```

```js task-1-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md"," `at=home`, or of the Track page's JSON without `toasts`, `refreshing`, `since` and `when`; both wit"," `at=home`; for `at=track` of Home's JSON and the track's, without `toasts`, `refreshing` and the texts that count time, because a page that shows a track has Home's list or its rail beside it, and one stream is for both; both wit"],
  ["home/AGENTS.md","inks to it. The serv","inks to it. `tab` is one of `TABS` in `page.js`; none or an unknown one is the Overview (the plan's tasks). Every tab is always there: `tabs` in the JSON gives each its name, its count and `empty`, and `tabEmpty` in `app/logic.js` is the one place that says what an empty tab says and its one way on, so a tab is never blank (a Sandboxed run has a Chat tab that says it has none). The serv"],
  ["home/app/views.js"," startSays } from \"."," startSays, tabEmpty } from \"."],
  ["home/app/views.js","key, label, on }) =>","key, label, count, on }) =>"],
  ["home/app/views.js","}>${label}</a>`)}</n","}>${label}${count ? html`<small> ${count}</small>` : null}</a>`)}</n"],
  ["home/app/views.js","eps, picks }) => {\n  if (pane.invite) return html`<div class=\"invite\"><h3>${pane.invite.title}</h3><p>${pane.invite.text}</p>${pane.invite.step ? ht","eps, picks, empty = null }) => {\n  if (empty) return html`<div class=\"hnil\" data-empty=${empty.key}><b>${empty.title}</b><p>${empty.text}</p><div class=\"do\">${empty.step ? ht"],
  ["home/app/views.js","` : null}</div>`;\n  ","` : null}<a class=\"hlink\" href=${empty.act.href ?? trackHref(place, { tab: empty.act.tab })}>${empty.act.label}</a></div></div>`;\n  "],
  ["home/app/views.js","l} />`;\n  if (pane.kind === \"doc\") return html`${pane.tasks.map((k) =","l} />`;\n  const tasks = pane.tasks?.map((k) ="],
  ["home/app/views.js","\"\" }} />`)}${pane.ed","\"\" }} />`);\n  if (pane.kind === \"overview\") return tasks;\n  if (pane.kind === \"doc\") return html`${tasks}${pane.ed"],
  ["home/app/views.js","Pause's\n  return htm","Pause's\n  const empty = tabEmpty(d);\n  return htm"],
  ["home/app/views.js","=== \"chat\" ? null : ","=== \"chat\" && !empty ? null : "],
  ["home/app/views.js","=${d.picks} /></div>","=${d.picks} empty=${empty} /></div>"],
  ["home/load.js","e(t.run);\n      if (","e(t.run);\n      if (tab === \"overview\") tab = \"plan\"; // the Overview lists the plan's tasks\n      if ("],
  ["home/model.js","ch yet.\",\n  tab: { design: [\"No des","ch yet.\",\n","  backlog: (q,"],
  ["home/page.js","e, tabStep, EMPTY, planTask","e, tabStep, planTask"],
  ["home/page.js"," TABS = [\"chat\", \"design\", \"plan\", \"pr\", \""," TABS = [\"overview\", \"chat\", \"plan\", \"design\", \"pr\", \""],
  ["home/page.js","{\n  const tab = place.tab === \"chat","{\n  const { tab } = place, it = row.item;\n  const linked = ","tab === \"issue"],
  ["home/page.js","ues.length})` }; // a num","ues.length; // a num"],
  ["home/page.js","oaded them\n  const e","oaded them\n  // Each tab: its name, the small count beside it, and whether it has nothing to show (tabEmpty in app/logic.js then says why).\n  const about = { overview: [\"Overview\", \"\", false], chat: [\"Chat\", \"\", !relay], plan: [\"Plan\", it.progress?.total ? `${it.progress.done}/${it.progress.total}` : \"\", !it.plan], design: [\"Design\", \"\", !it.design], pr: [\"PR\", it.pr ? \"#\" + it.pr.number : \"\", !it.pr], issues: [\"Issues\", linked ? String(linked) : \"\", !linked] };\n  const e"],
  ["home/page.js"," === \"plan\" ? planTa"," === \"plan\" || tab === \"overview\" ? planTa"],
  ["home/page.js","ail.text);\n  // An empty tab: what ","ail.text);","\n  const doc ="],
  ["home/page.js","ks ?? [], invite: invite(it[tab] || edit) };\n  };\n  co","ks ?? [], step: !!tabStep(it, tab, step) }; // step: the row's step fills this empty tab, so its button stands there\n  };\n  co"],
  ["home/page.js","e = {\n    design: do","e = {\n    overview: () => ({ kind: \"overview\", tasks: tasks ?? [] }), design: do"],
  ["home/page.js","null, html, invite: invite(it.pr) }),\n    i","null, html }),\n    i"],
  ["home/page.js","i.url) })), invite: invite(detail.issues.length) }),\n  }[t","i.url) })) }),\n  }[t"],
  ["home/page.js","abs: TABS.filter((k) => k !== \"chat\" || relay).map((key) => ({ key, label: label[key], on: key === tab })), erro","abs: TABS.map((key) => ({ key, label: about[key][0], count: about[key][1], on: key === tab, empty: about[key][2] })), erro"],
  ["home/server.js","tOf(row);\n    if (tab === \"chat\" && !relay) tab = \"design\";\n    const ","tOf(row);\n    const "],
  ["home/server.js","(\"tab\") : \"design\");\n  // Wh","(\"tab\") : TABS[0]);\n  // Wh"],
  ["home/server.js","ery);\n    if (s.at === \"home\") return JSON.stri","ery);\n    const home = async (keep) => JSON.stri"],
  ["home/server.js","false }), steady);\n ","false }), keep);\n    if (s.at === \"home\") return home(steady);\n "],
  ["home/server.js"," age)\n    return found ? JSON.stri"," age)\n    const still = (k, v) => ([\"toasts\", \"refreshing\", \"since\", \"when\", \"meta\", \"facts\"].includes(k) ? undefined : steady(k, v)); // the last two are texts of Home's rows that count time and that no page draws\n    return found ? await home(still) + JSON.stri"],
  ["home/server.js"," true }), (k, v) => ([\"toasts\", \"refreshing\", \"since\", \"when\"].includes(k) ? undefined : steady(k, v))) : \"gone\";\n  };\n  co"," true }), still) : \"gone\"; // a page that shows a track shows Home's list or its rail beside it: one stream is for both\n  };\n  co"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/track.test.js home/api.test.js home/app.test.js home/events.test.js home/model.test.js home/server.test.js`

## Task 2
**A text typed on a track is kept, and one tap holds every form that answers the same thing**

**Exists because:** today a reply or an edit that is typed on the Track page is gone after a move to another tab, another track or a reload; with j and k the track changes at each key. And a request that is drawn in two places can be answered twice: a tap turns off only its own form.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/chat.js`, `home/app/main.js`, `home/app/taps.js`, `home/chat.test.js`, `home/server.test.js`, `home/states.js`, `home/states.test.js`

**Interfaces:** Takes nothing. Gives:
- `savedMap(key, store)` in `home/app/taps.js`: a Map of texts in `sessionStorage[key]`; with no storage it lasts until the next load. `get`, `has`, `keys`, `set`, `delete`.
- `typedOf(root, kept)`: the map that keeps the texts of open rows now also keeps those of a track. A form is known by its row, its action and its hidden fields, without `repo` and `tab`. So the same reply is found again after j and k, a reload, a close, and in the full page. A document is known by its track and its tab, and its text, base, branch and file are kept together: the server still sees when the file changed meanwhile. `edits(track, tab)` is true when an unsaved edit is kept.
- `home/app/chat.js`: the text of the chat box is kept by the chat's name in `savedMap("forge.chat")`.
- `sentOf(form)`: what a form holds when it is sent, as `[field, value, checked]`; for a document also its base, branch and file. `forget(name, sent)` and `find(name, sent)`, which `main` has for open rows, take it and now work on a track too. A document whose text changed after it was sent stays, with the sent text as its base. `saveDoc` uses both, as `onSubmit` does already.
- `reopened(route)` in `home/app/main.js`: a document with a kept edit opens with its editor.
- A text ends when its POST ran, or with Cancel for a document. A text typed after the send stays.
- `savedMap("forge.flying")` in `home/app/chat.js`: the text of a message until its POST has an answer. A page that loads again puts it back in the box.
- `tapsOf(root)` keeps its functions. A tap now holds each form that answers the same thing: `thingOf(form)` is its action and its `id`, `card` or `key`. The peek (Task 5) draws a request beside its row, so this comes first.
- Table 2 of `home/states.js`: "press the same answer elsewhere".

**Steps, test first:**

1. Notes. Pattern: `typedOf` as the open rows use it: a delegated `input` listener notes, `draw()` puts back after each render, and `onSubmit` takes the form's name and values before it awaits the POST. The chat box is not a form of `typedOf`: `chat.js` holds it, with its pictures. Do not keep pictures. The server is not changed: its test gets one more line, which passes at once.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-2-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
awk '/^```js task-2-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```diff task-2-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -9,3 +9,3 @@ import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWa
 import { confirmPage, CSS } from "./page.js";
-import { tapsOf, typedOf, nameOf } from "./app/taps.js";
+import { tapsOf, typedOf, nameOf, sentOf, savedMap } from "./app/taps.js";
 import { Lists, Ask, Toasts, Confirm, Markdown, Icon, Start, Track, Doc } from "./app/views.js";
@@ -171,3 +171,3 @@ test("taps: a row that is drawn anew has the look on its new button, found by th
   taps.draw();
-  assert.deepEqual([look(anew), look(merge), look(note), look(other)], [["Step", true, true, "true"], ["Merge", true, false, null], ["Send note", false, false, null], ["Send back", false, false, null]]);
+  assert.deepEqual([look(anew), look(merge), look(note), look(other)], [["Step", true, true, "true"], ["Merge", true, false, null], ["Send note", true, false, null], ["Send back", false, false, null]]);
   taps.end("t1");
@@ -193,3 +193,3 @@ test("taps: of two forms of one row with the same fields, the look goes back to
   taps.draw();
-  assert.deepEqual(anew.map(look), [["Send answers", false, false, null], ["Sending…", true, true, "true"]]);
+  assert.deepEqual(anew.map(look), [["Send answers", true, false, null], ["Sending…", true, true, "true"]]); // the other one answers the same run, so it is off
   taps.end("t1");
@@ -198,2 +198,22 @@ test("taps: of two forms of one row with the same fields, the look goes back to
 
+test("taps: a tap turns off every form that answers the same thing, wherever it is drawn, and the same button there says its step", () => {
+  const merge = () => button("Merge", { name: "pick", value: "Merge" }), back = () => button("Send back", { name: "pick", value: "Send back" }), row = merge(), card = [merge(), back()], note = button("Send note"), other = merge(), cmd = button("Merge");
+  const inRow = formOf("r1", "/answer", { id: "q1", repo: "/r" }, [row]), inCard = formOf(null, "/answer", { id: "q1", repo: "/r", track: "/w", tab: "overview" }, card), root = page(inRow, inCard, formOf(null, "/answer", { id: "q1", track: "/w" }, [note]), formOf("r2", "/answer", { id: "q2" }, [other]), formOf("r1", "/archive", { id: "q1" }, [cmd])), taps = tapsOf(root);
+  const free = [["Merge", false, false, null], ["Merge", false, false, null], ["Send back", false, false, null], ["Send note", false, false, null], ["Merge", false, false, null], ["Merge", false, false, null]], now = () => [row, ...card, note, other, cmd].map(look);
+  for (const [form, by] of [[inCard, card[0]], [inRow, row]]) { // from the card, and the reverse
+    taps.begin("t1", form, by);
+    taps.step("t1", "Merging on GitHub…");
+    assert.deepEqual(now(), [["Merging on GitHub…", true, true, "true"], ["Merging on GitHub…", true, true, "true"], ["Send back", true, false, null], ["Send note", true, false, null], ...free.slice(4)]);
+    taps.end("t1");
+    assert.deepEqual(now(), free);
+  }
+  taps.begin("t2", inCard, card[1]); // Send back, which the row does not offer: the row's Merge is off and says nothing new
+  assert.deepEqual(look(row), ["Merge", true, false, null]);
+  const late = merge(); root.forms.push(formOf("r1", "/answer", { id: "q1" }, [late])); // the row is opened, or the peek, while it runs
+  taps.draw();
+  assert.equal(late.disabled, true);
+  taps.end("t2");
+  assert.deepEqual([...now(), look(late)], [...free, free[0]]);
+});
+
 test("taps: a model of the agent menu says that an agent starts, not the model's name", () => {
@@ -338,2 +358,50 @@ test("typedOf: what a person typed or picked in an open row is there again when
 
+// A form with its fields, as taps.js reads one. closest: the parts of the page that it is in.
+const keptForm = (action, hiddens, inputs, row) => { const f = { closest: (s) => (s === "[data-row]" ? (row ? { dataset: { row } } : null) : f), getAttribute: () => action, querySelectorAll: (s) => (s === "input[type=hidden]" ? hiddens : inputs) }; for (const i of inputs) i.closest = () => f; return f; };
+const store = (map = new Map()) => ({ getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, v) });
+
+test("typedOf: what was typed on a track is there again on another tab of it and after a reload, and on no other track", () => {
+  const disk = store(), load = () => { const root = { forms: [], querySelectorAll: () => root.forms }; return { root, typed: typedOf(root, savedMap("k", () => disk)) }; };
+  const make = (track, tab) => { const text = { name: "text", type: "text", value: "" }; return { text, form: keptForm("/reply", [{ name: "card", value: "c1" }, { name: "repo", value: "/r" }, { name: "track", value: track }, { name: "tab", value: tab }], [text]) }; };
+  const a = load(), one = make("/w/a", "overview");
+  one.text.value = "use the old name"; a.typed.note(one.text);
+  const b = load(), again = make("/w/a", "pr"), other = make("/w/b", "pr");
+  b.root.forms = [again.form, other.form]; b.typed.draw();
+  assert.deepEqual([again.text.value, other.text.value], ["use the old name", ""]);
+  b.typed.forget(nameOf(again.form), sentOf(again.form));
+  const c = load(), last = make("/w/a", "overview"); c.root.forms = [last.form]; c.typed.draw();
+  assert.equal(last.text.value, "");
+});
+
+test("typedOf: an edit of a document keeps the base, the branch and the file it began from, and says that it is there until it is forgotten", () => {
+  const disk = store(), root = { forms: [], querySelectorAll: () => root.forms }, load = () => typedOf(root, savedMap("k", () => disk));
+  const make = (base, branch = "feat/x") => { const text = { name: "text", type: "textarea", value: base }, h = { base: { name: "base", value: base }, branch: { name: "branch", value: branch }, file: { name: "file", value: "docs/d.md" } }; return { text, ...h, form: keptForm("/doc", [{ name: "repo", value: "/r" }, { name: "track", value: "/w/a" }, { name: "tab", value: "design" }, h.file, h.branch, h.base], [text]) }; };
+  const one = make("# One\n"), typed = load();
+  assert.equal(typed.edits("/w/a", "design"), false);
+  one.text.value = "# One, better\n"; typed.note(one.text);
+  const later = load(), now = make("# Two\n", "feat/y"); // the file and the branch changed since
+  root.forms = [now.form]; later.draw();
+  assert.deepEqual([now.text.value, now.base.value, now.branch.value], ["# One, better\n", "# One\n", "feat/x"]); // the server merges against the old base, and refuses the old branch
+  assert.deepEqual([later.edits("/w/a", "design"), later.edits("/w/a", "plan"), later.edits("/w/b", "design")], [true, false, false]);
+  const name = nameOf(now.form), sent = sentOf(now.form); // Save is pressed, and the person goes on typing in the editor that was opened again
+  const more = make("# Two\n"); root.forms = [more.form]; later.draw();
+  assert.equal(later.find(name, sent), more.form);
+  more.text.value = "# One, better still\n"; later.note(more.text);
+  later.forget(name, sent);
+  const next = make("# Agent's\n"); root.forms = [next.form]; load().draw();
+  assert.deepEqual([next.text.value, next.base.value], ["# One, better still\n", "# One, better\n"]); // the newer text stays, and is merged against the text that was saved
+  later.forget(nameOf(next.form), sentOf(next.form));
+  assert.equal(load().edits("/w/a", "design"), false);
+});
+
+test("savedMap: with no storage, or a full one, the texts last until the next load", () => {
+  for (const s of [() => { throw new Error("denied"); }, () => ({ getItem: () => "not json", setItem() { throw new Error("full"); } })]) { const m = savedMap("k", s); m.set("a", "x"); assert.deepEqual([m.get("a"), m.has("b"), m.keys()], ["x", false, ["a"]]); m.delete("a"); assert.equal(m.has("a"), false); }
+});
+
+test("main.js: an edit that was not saved opens its editor again; a save that worked and Cancel end it", () => {
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
+  for (const line of ["const route = reopened(to);", "if (out.go) typed.forget(sentAs, sent);", 'if (cancelled) typed.forget(nameOf(cancelled), sentOf(cancelled));']) assert.ok(src.includes(line), line);
+  assert.ok(src.indexOf("if (out.go) typed.forget(sentAs, sent);") < src.indexOf("if (!drawn.isConnected || leftPlace(at, placeNow())) return;")); // also when the person left while it ran
+});
+
 test("main.js: a click that opens a row selects it, and the opened part takes the focus, never its text box", () => {
```

```js task-2-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/chat.test.js","chat.js\";\nimport { h","chat.js\";\nimport { savedMap } from \"./app/taps.js\";\nimport { h"],
  ["home/chat.test.js","red = null } = {}) =","red = null, kept = new Map() } = {}) ="],
  ["home/chat.test.js","eContext({ settle, u","eContext({ savedMap: (key) => savedMap(key, () => ({ getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) })), settle, u"],
  ["home/chat.test.js","\"error\", \"keydown\", ","\"error\", \"input\", \"keydown\", "],
  ["home/chat.test.js","hello\"]);\n  }\n});\n\n/","hello\"]);\n  }\n});\n\ntest(\"text in the box outlives a reload of the page, and a message that was sent does not come back\", async () => {\n  const kept = new Map(), typing = (p, text) => { p.box.value = text; p.listeners.input({ target: p.box }); }; // kept: sessionStorage\n  const p = page({ kept });\n  typing(p, \"half a thought\");\n  assert.deepEqual([page({ kept }).box.value, page({ kept }).mount({ track: \"/other\" }).box.value], [\"half a thought\", \"\"]); // no unmount: a reload runs none\n  await p.submit();\n  assert.equal(page({ kept }).box.value, \"\");\n  typing(p, \"no\"); typing(p, \"\");\n  assert.equal(page({ kept }).box.value, \"\");\n});\n\ntest(\"a reload while a message is on its way brings its text back; after the answer it ran, nothing, and after a refusal the text once\", async () => {\n  const kept = new Map(), reload = () => page({ kept: new Map(kept) }).box.value; // each reload has the storage of that moment\n  for (const [answer, after] of [[{ ok: true }, \"\"], [{ ok: false, said: \"Refused.\" }, \"hello\"]]) {\n    const p = page({ kept }), done = later(p), sent = p.type(\"hello\");\n    assert.deepEqual([p.box.value, reload()], [\"\", \"hello\"]);\n    done(answer); await sent;\n    assert.equal(reload(), after);\n  }\n});\n\n/"],
  ["home/server.test.js","gain\\./);\n  assert.m","gain\\./);\n  assert.match(toastText(await app(POSTJ(\"/answer\", \"id=rq1&pick=Merge\"))), /This answer is still running\\./); // another choice of the same request too: the guard knows the request, not the choice\n  assert.m"],
  ["home/states.test.js"," hidden: { id: \"q1\", yes: \"1\" "," hidden: { yes: \"1\" "],
  ["home/states.test.js","\", {}]] },\n};\nconst ","\", {}]] }, // its id is that of the form it asks for\n};\nconst "],
  ["home/states.test.js","ks for\n};\nconst WORD","ks for\n};\nconst TWIN = { row: null, action: \"/answer\", hidden: { id: \"q1\", track: \"/w\", tab: \"overview\" }, buttons: CHOICES.slice(0, 1) }; // form A's request once more, with one button: the row's own beside the card of the open track\nconst WORD"],
  ["home/states.test.js","or (const b of w.on[f]?.buttons","or (const n of f === \"A\" ? [\"A\", \"twin\"] : [f]) { for (const b of w.on[n]?.buttons"],
  ["home/states.test.js","lete w.on[f]; };\nconst draw = (w, f) => { gone(w, f); w.on[f] = formOf(FORMS[f], FORMS[f].buttons.m","lete w.on[n]; } };\nconst make = (w, f, form) => formOf(form, form.buttons.m"],
  ["home/states.test.js",", more))); w.taps.dr",", more)));\nconst draw = (w, f) => { gone(w, f); w.on[f] = make(w, f, f === \"confirm\" ? { ...FORMS.confirm, hidden: { ...FORMS.confirm.hidden, id: FORMS[w.confirm.of].hidden.id } } : FORMS[f]); if (f === \"A\") w.on.twin = make(w, f, TWIN); w.taps.dr"],
  ["home/states.test.js"," (w, [f, i]) => {\n  const form = w.on[f], by = fo"," (w, [f, i, where = f]) => { // where: \"twin\", the other place where form A's request stands\n  const form = w.on[where], by = fo"],
  ["home/states.test.js"," buttons: w.on[f]?.buttons.map((b) => ({ text: b.firstChild.data, off: b.disabled, going: b.classes.has(\"going\"), busy: b.attrs[\"aria-busy\"] ?? null })) ?? null }];\n"," buttons: seenOf(w.on[f]), twin: f === \"A\" ? seenOf(w.on.twin) : null }];\n"],
  ["home/states.test.js",";\n})) });\nconst pend",";\n})) });\nconst seenOf = (form) => form?.buttons.map((b) => ({ text: b.firstChild.data, off: b.disabled, going: b.classes.has(\"going\"), busy: b.attrs[\"aria-busy\"] ?? null })) ?? null;\nconst pend"],
  ["home/states.test.js","ngify(b);\nconst othe","ngify(b);\n// The forms that answer the same request as f: the confirm and the form it asks for.\nconst kin = (v, f) => (f === \"confirm\" ? v.confirm : v.confirm === f ? \"confirm\" : null), held = (v, f) => { const k = kin(v, f); return !!k && pending(v, k); };\nconst wants = (v, f, twin = false) => { const [t] = v.forms[f].taps, off = !!t || held(v, f); return drawn(v, f).slice(0, twin ? 1 : undefined).map((b, i) => (t?.by === i ? { text: t.step ?? t.word, off, going: true, busy: \"true\" } : { ...b, off: b.off || off })); };\nconst othe"],
  ["home/states.test.js",") => same(a.forms[x], b.forms[x])); // the other forms are as they were\nconst to ",") => same({ ...a.forms[x], buttons: 0, twin: 0 }, { ...b.forms[x], buttons: 0, twin: 0 })); // the other forms are as they were: what their buttons look like is an invariant\nconst to "],
  ["home/states.test.js","ess\", params: [[\"A\", 0], [\"A\", 1], [\"A\", 2],","ess\", params: [[\"A\", 0], [\"A\", 0, \"twin\"], [\"A\", 1], [\"A\", 2],"],
  ["home/states.test.js"," press },\n  { name: "," press },\n  { name: \"press the same answer elsewhere\", params: [[\"A\", 0, \"twin\"]], can: (v, [f]) => shown(v, f) && pending(v, f) && free(v, f), pre: () => false, apply: press },\n  { name: "],
  ["home/states.test.js"," \"Merge\"; w.on[f].buttons["," \"Merge\"; for (const n of [\"A\", \"twin\"]) w.on[n].buttons["],
  ["home/states.test.js","nvariant: a form with a tap on its way has every button off\", holds: each((x) => !x.taps.length || (x.buttons ?? []).every((b)","nvariant: while a tap is on its way every button that answers the same request is off, in the other place too\", holds: each((x, v, f) => !(x.taps.length || held(v, f)) || [...(x.buttons ?? []), ...(x.twin ?? [])].every((b)"],
  ["home/states.test.js"," own tap, and no oth"," own tap, in each place, and no oth"],
  ["home/states.test.js","uttons || x.buttons.every((b, i) =>","uttons || (same(x.buttons, wants(v, f)) && (!x.twin || same(x.twin, wants(v, f, true)))",")) },\n  { name"],
  ["home/states.test.js","length || !x.buttons || same(x.buttons, drawn(v, f))) }, // ","length || held(v, f) || !x.buttons || (same(x.buttons, drawn(v, f)) && (!x.twin || same(x.twin, wants(v, f, true))))) }, // "],
  ["home/states.test.js","ss: \")));\n});\n\n{\n  c","ss: \")));\n});\n\ntest(\"a tap: the walk sees a defect: a tap that turns off only its own form, so the same request is answered twice\", () => {\n  const alone = (root) => tapsOf({ querySelectorAll: (s) => root.querySelectorAll(s).filter((f) => f.closest(\"[data-row]\")) }); // it sees the rows only, not the open track\n  const { fails } = walk({ init: () => page(alone), view, actions: ACTIONS, invariants: INVARIANTS, liveness: [] });\n  assert.ok(fails.some((x) => x.name === \"precondition: press the same answer elsewhere\"));\n});\n\n{\n  c"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-2-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
awk '/^```js task-2-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```diff task-2-code
diff --git a/home/app/taps.js b/home/app/taps.js
--- a/home/app/taps.js
+++ b/home/app/taps.js
@@ -4,4 +4,6 @@ import { doing } from "./logic.js";
 
-// A form's own name, to find it again when its row was drawn anew (another lane, another grouping): the row, the action and the hidden fields. Text a person typed is not in it, nor `repo`: that is where the tap comes back to, and the filter changes it.
-export const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...[...form.querySelectorAll("input[type=hidden]")].filter((f) => f.name !== "repo").map((f) => [f.name, f.value])]);
+// A form's own name, to find it again when it was drawn anew (another lane, another grouping, another tab of its track): the row, the action and the hidden fields. Text a person typed is not in it, nor `repo` and `tab`: they say where the tap comes back to.
+// A document's form is its track and its tab: its text, its base, its branch and its file belong together and are kept together, so the server still sees when one of them is not the file's any more.
+const DOC = "/doc", hiddenOf = (form) => [...form.querySelectorAll("input[type=hidden]")], isDoc = (form) => form.getAttribute("action") === DOC;
+export const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...hiddenOf(form).filter((f) => (isDoc(form) ? ["track", "tab"].includes(f.name) : f.name !== "repo" && f.name !== "tab")).map((f) => [f.name, f.value])]);
 const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChild : null); // the text node is Preact's own: it stays. An icon has none
@@ -9,14 +11,32 @@ const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChi
 export const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")];
+const partsOf = (form) => [...fieldsOf(form), ...(isDoc(form) ? hiddenOf(form).filter((f) => ["base", "branch", "file"].includes(f.name)) : [])];
+// What a form holds at the moment it is sent, as [field, value, checked] of each field: typedOf's forget and find take it.
+export const sentOf = (form) => partsOf(form).map((f) => [f, f.value, f.checked]);
 
-// What a person typed or picked in the open part of a row. The part goes when the row closes, moves to another group or is filtered away, so each value is kept here by its form's name and its own, and put back after each draw.
-// It lasts until its form's POST ran, or the page is loaded again.
-export function typedOf(root) {
-  const kept = new Map(), box = (f) => f.type === "radio" || f.type === "checkbox", keyIn = (name, f) => JSON.stringify([name, f.name, box(f) ? f.value : null]), keyOf = (form, f) => keyIn(nameOf(form), f);
+// A Map of texts that a reload of the page keeps (sessionStorage: this tab's). With no storage, or no room in it, it lasts until the next load.
+export function savedMap(key, store = () => sessionStorage) {
+  let map;
+  try { map = new Map(JSON.parse(store().getItem(key))); } catch { map = new Map(); }
+  const save = () => { try { store().setItem(key, JSON.stringify([...map])); } catch { /* storage refused */ } };
+  return { get: (k) => map.get(k), has: (k) => map.has(k), keys: () => [...map.keys()], set(k, v) { map.set(k, v); save(); }, delete(k) { if (map.delete(k)) save(); } };
+}
+
+// What a person typed or picked in the open part of a row and on a track. The form goes when the row closes, moves to another group or is filtered away, and when another tab or another track is shown. So each value is kept here by its form's name and its own, and put back after each draw.
+// It lasts until its form's POST ran, or Cancel for a document. kept: savedMap's, so a reload keeps it too. The chat's box has its own (chat.js), and the Start dialog too (startDrafts).
+const HOLDS = ".hopen form, main.track form:not(.chatbox form)";
+export function typedOf(root, kept = savedMap("forge.typed")) {
+  const box = (f) => f.type === "radio" || f.type === "checkbox", keyIn = (name, f) => JSON.stringify([name, f.name, box(f) ? f.value : null]), keyOf = (form, f) => keyIn(nameOf(form), f);
   return {
-    note(field) { const form = field.closest(".hopen form"); if (form) for (const f of fieldsOf(form)) kept.set(keyOf(form, f), box(f) ? f.checked : f.value); }, // all of them: a radio that is picked takes the pick from another
-    draw() { if (kept.size) for (const form of root.querySelectorAll(".hopen form")) for (const f of fieldsOf(form)) { const v = kept.get(keyOf(form, f)), at = box(f) ? "checked" : "value"; if (v !== undefined && f[at] !== v) f[at] = v; } },
-    // name: the form's name when it was sent; closed since, it has no row to be named by. sent: [field, value, checked] of that moment. What the person typed after it, in the row drawn anew, stays.
-    forget(name, sent) { for (const [f, value, checked] of sent) if (kept.get(keyIn(name, f)) === (box(f) ? checked : value)) kept.delete(keyIn(name, f)); },
+    note(field) { const form = field.closest(HOLDS); if (form) for (const f of partsOf(form)) kept.set(keyOf(form, f), box(f) ? f.checked : f.value); }, // all of them: a radio that is picked takes the pick from another
+    draw() { for (const form of root.querySelectorAll(HOLDS)) for (const f of partsOf(form)) { const v = kept.get(keyOf(form, f)), at = box(f) ? "checked" : "value"; if (v !== undefined && f[at] !== v) f[at] = v; } },
+    // name: the form's name when it was sent; closed since, it has no row to be named by. sent: sentOf's of that moment. What the person typed after it, in the form drawn anew, stays; in a document it stays with its branch and its file, and the text that was saved is its base.
+    forget(name, sent) {
+      const [text, base] = ["text", "base"].map((n) => sent.find(([f]) => f.name === n));
+      if (base && kept.has(keyIn(name, text[0])) && kept.get(keyIn(name, text[0])) !== text[1]) return kept.set(keyIn(name, base[0]), text[1]);
+      for (const [f, value, checked] of sent) if (kept.get(keyIn(name, f)) === (box(f) ? checked : value)) kept.delete(keyIn(name, f));
+    },
     // The form of that name on the screen now: the one that was sent, or the one that took its place. Null when there is none.
-    find(name, sent) { const keys = (fields) => fields.map((f) => keyIn(name, f)).join(); return [...root.querySelectorAll(".hopen form")].find((f) => nameOf(f) === name && keys(fieldsOf(f)) === keys(sent.map(([f]) => f))) ?? null; },
+    find(name, sent) { const keys = (fields) => fields.map((f) => keyIn(name, f)).join(); return [...root.querySelectorAll(HOLDS)].find((f) => nameOf(f) === name && keys(partsOf(f)) === keys(sent.map(([f]) => f))) ?? null; },
+    // True when an edit of this document that was not saved is kept: its editor then opens again by itself (main.js).
+    edits: (track, tab) => kept.has(JSON.stringify([JSON.stringify([null, DOC, ["track", track], ["tab", tab]]), "text", null])),
   };
@@ -24,27 +44,35 @@ export function typedOf(root) {
 
+// What a form answers: its action and the id, the card or the key that it names, or null for a form with none of them. One thing can be drawn in two places (a row, its open part, the track beside it), and the server runs one answer to it at a time (guard in server.js).
+const thingOf = (form) => { const f = ["id", "card", "key"].map((n) => hiddenOf(form).find((h) => h.name === n)).find(Boolean); return f ? JSON.stringify([form.getAttribute("action"), f.name, f.value]) : null; };
+
 export function tapsOf(root) {
-  const taps = new Map(); // tap id -> { form, by, buttons, name, label, shown, text }: label is what the button says without the tap, shown what the tap wrote last, text what it says now
-  const hold = (t) => { t.buttons = [...t.form.querySelectorAll("button:not(:disabled)")]; for (const b of t.buttons) b.disabled = true; };
+  const taps = new Map(); // tap id -> { form, by, name, thing, label, text, held, looks }: label is what the pressed button says without the tap, text what it says now, held each button that the tap turned off, looks each button that has its look -> { label, wrote }
+  const buttons = (form) => [...form.querySelectorAll("button")];
+  const look = (t, b) => {
+    const words = wordsOf(b), was = t.looks.get(b), label = words && (words.data === was?.wrote ? was.label : words.data); // else new, or a draw wrote the label since
+    if (words) {
+      if (b === t.by) t.label = label;
+      t.text ??= b.name === "pick" && t.form.getAttribute("action") !== "/answer" ? "Starting…" : doing(label); // a pick is a model of the agent menu, which starts an agent; in an answer it is the choice
+      words.data = t.text;
+    }
+    t.looks.set(b, { label, wrote: words && t.text });
+    b.classList.add("going");
+    b.setAttribute("aria-busy", "true");
+  };
+  // Every form that answers the same thing is off, and the same button in each of them has the tap's look: also one that was drawn since.
   const paint = (t) => {
-    if (!t.by) return;
-    if (!t.by.isConnected) {
-      if (t.form.getAttribute("action") === "/start") return; // a Start form drawn anew is a new one, maybe for other work: it takes no tap's look
-      const { name, value } = t.by, same = (b) => b.name === name && b.value === value && (name || (wordsOf(b)?.data ?? null) === t.label); // a button with no name is known by its label: one row can have two forms with the same fields
-      const form = [...root.querySelectorAll("form")].find((f) => nameOf(f) === t.name && [...f.querySelectorAll("button")].some(same));
-      if (!form) return; // the row is gone, or the button is not offered now
-      t.form = form; t.by = [...form.querySelectorAll("button")].find(same); t.shown = null;
-      hold(t);
+    const all = [...root.querySelectorAll("form")], same = (b) => !!t.by && b.name === t.by.name && b.value === t.by.value && (!!b.name || (t.looks.get(b)?.label ?? wordsOf(b)?.data ?? null) === t.label); // a button with no name is known by its label: one row can have two forms with the same fields
+    if (t.by && !t.by.isConnected && t.form.getAttribute("action") !== "/start") { // a Start form drawn anew is a new one, maybe for other work: it takes no tap's look
+      const form = all.find((f) => nameOf(f) === t.name && buttons(f).some(same)); // none: the row is gone, or the button is not offered now
+      if (form) { t.form = form; t.by = buttons(form).find(same); }
     }
-    const words = wordsOf(t.by);
-    if (words) {
-      if (words.data !== t.shown) t.label = words.data; // new, or a draw wrote the label since
-      t.text ??= t.by.name === "pick" && t.form.getAttribute("action") !== "/answer" ? "Starting…" : doing(t.label); // a pick is a model of the agent menu, which starts an agent; in an answer it is the choice
-      words.data = t.shown = t.text;
+    for (const form of new Set([t.form, ...(t.thing ? all.filter((f) => thingOf(f) === t.thing) : [])])) {
+      for (const b of form.querySelectorAll("button:not(:disabled)")) { b.disabled = true; t.held.add(b); }
+      const b = form === t.form ? t.by : buttons(form).find(same);
+      if (b) look(t, b);
     }
-    t.by.classList.add("going");
-    t.by.setAttribute("aria-busy", "true");
   };
   return {
-    // by: the button that was pressed, or null when the browser names none. Every button of the form is off until end.
-    begin(id, form, by) { const t = { form, by: by ?? null, name: nameOf(form), label: null, shown: null, text: null }; taps.set(id, t); hold(t); paint(t); },
+    // by: the button that was pressed, or null when the browser names none.
+    begin(id, form, by) { const t = { form, by: by ?? null, name: nameOf(form), thing: thingOf(form), label: null, text: null, held: new Set(), looks: new Map() }; taps.set(id, t); paint(t); },
     // The step of a tap. Gives its form, or null for a tap that is not this page's or has its answer.
@@ -56,8 +84,9 @@ export function tapsOf(root) {
       taps.delete(id);
-      for (const b of t.buttons) b.disabled = false;
-      if (!t.by) return;
-      const words = wordsOf(t.by);
-      if (words && words.data === t.shown) words.data = t.label;
-      t.by.classList.remove("going");
-      t.by.removeAttribute("aria-busy");
+      for (const b of t.held) b.disabled = false;
+      for (const [b, { label, wrote }] of t.looks) {
+        const words = wordsOf(b);
+        if (words && words.data === wrote) words.data = label;
+        b.classList.remove("going");
+        b.removeAttribute("aria-busy");
+      }
     },
```

```js task-2-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","n open row), `chat.j","n open row or on a track), `chat.j"],
  ["home/AGENTS.md","unmounts. Restart ke","unmounts. The text of a message whose POST has no answer yet is kept too (`forge.flying` in `sessionStorage`): after a reload in between it is in the box again. Restart ke"],
  ["home/AGENTS.md"," question.\n- A POST "," question. What a person typed or picked in an open row or on a track is also kept by the form's name (`typedOf` in `taps.js`: the row, the action and the hidden fields without `repo` and `tab`) and put back after each draw, so closing the row, another tab, another track and a reload of the page (`savedMap`, `sessionStorage`) lose nothing. It ends when the form's POST ran: `forget` takes what the form held when it was sent (`sentOf`), so text typed after the send stays, and in a document it is then merged against the text that was saved. An edit of a design or a plan is kept with the base, the branch and the file it began from, and opens its editor again until it is saved or cancelled. The chat keeps its own box the same way (`drafts` in `chat.js`).\n- A POST "],
  ["home/AGENTS.md","orm is off. `taps.js","orm is off. So is every other form on the page that sends the same action for the same `id`, `card` or `key` (`thingOf`), and the same button there has the same look: the row, its open part and the card of the open track can draw one request, and one tap answers it. The server refuses a second answer to a request while the first one runs (`guard`). `taps.js"],
  ["home/app/chat.js","ogic.js\";\n\nconst WAI","ogic.js\";\nimport { savedMap } from \"./taps.js\";\n\nconst WAI"],
  ["home/app/chat.js","s its chat: what is in the box when the chat goes (another ","s its chat (another "],
  ["home/app/chat.js","son left) waits here for the t","son left) and a reload of the page: what is in the box is always here too, for the t"],
  ["home/app/chat.js"," drafts = new Map(), boxes ="," drafts = savedMap(\"forge.chat\"), boxes ="],
  ["home/app/chat.js"," \"\")); };\n\n// root h"," \"\")); };\n\n// The text of a message whose POST has no answer yet. A page that is loaded again gets no answer any more, so the text is a draft again: it may have been sent, and the chat above the box shows that.\nconst flying = savedMap(\"forge.flying\");\nfor (const track of flying.keys()) { giveBack(track, flying.get(track)); flying.delete(track); }\n\n// root h"],
  ["home/app/chat.js","llTop; };\n\n  // The ","llTop; };\n\n  const keep = () => { if (box.value.trim()) drafts.set(track, box.value); else drafts.delete(track); }; // after each change of the box\n  root.addEventListener(\"input\", (e) => { if (e.target === box) keep(); }, listen);\n\n  // The "],
  ["home/app/chat.js","ont of it\n        se","ont of it\n        keep();\n        se"],
  ["home/app/chat.js","d = true;\n      box.","d = true;\n      if (text) flying.set(track, text);\n      box."],
  ["home/app/chat.js","t message\n      move","t message\n      keep();\n      move"],
  ["home/app/chat.js","elete(f);\n    const ","elete(f);\n    if (send && flying.get(track) === text) flying.delete(track); // the answer came: it ran, or the text goes back into the box below\n    const "],
  ["home/app/chat.js","ue : \"\"); };\n  boxes","ue : \"\"); keep(); };\n  boxes"],
  ["home/app/chat.js","s(track)) { put(drafts.get(track)); drafts.delete(track); }\n  showMod","s(track)) put(drafts.get(track));\n  showMod"],
  ["home/app/chat.js"," === put) boxes.delete(track);\n    if (box.value.trim()) giveBack(track, box.value);\n  };\n}\n\n/"," === put) { boxes.delete(track); keep(); } else giveBack(track, box.value.trim() && box.value); // the track's next chat can be there already\n  };\n}\n\n/"],
  ["home/app/main.js","Of, nameOf } from \".","Of, nameOf, sentOf } from \"."],
  ["home/app/main.js"," null;\n};\nconst show = (route) => {\n  const pr"," null;\n};\n// An edit that was not saved opens its editor again, whatever way the person comes back to its tab.\nconst reopened = (route) => { const { path, tab, edit } = route.params; return route.page === \"track\" && !edit && typed.edits(path, tab) ? { ...route, params: { ...route.params, edit: \"1\" } } : route; };\nconst show = (to) => {\n  const route = reopened(to);\n  if (route !== to) history.replaceState(null, \"\", hrefOf(route));\n  const pr"],
  ["home/app/main.js","[name=text]\"), base = form.querySelector(\"[name=base]\"), butto","[name=text]\"), butto"],
  ["home/app/main.js","xt.value, at = place","xt.value, sent = sentOf(form), sentAs = nameOf(form), at = place"],
  ["home/app/main.js"," false;\n  const out = afterSave(result, before, text.value);\n "," false;\n  const drawn = form.isConnected ? form : typed.find(sentAs, sent) ?? form, now = drawn.querySelector(\"[name=text]\"), base = drawn.querySelector(\"[name=base]\"); // the tab can be left and opened again while the save runs\n  const out = afterSave(result, before, now.value);\n "],
  ["home/app/main.js","t);\n  if (!form.isConnect","t);\n  if (out.go) typed.forget(sentAs, sent); // also when the person left: it is saved\n  if (!drawn.isConnect"],
  ["home/app/main.js","out.base; text.defaultValue = out.base; } // the","out.base; now.defaultValue = out.base; typed.note(now); } // the"],
  ["home/app/main.js","n open row\nconst onS","n open row or on a track\nconst onS"],
  ["home/app/main.js","st sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), sentAs ","st sent = sentOf(form), sentAs "],
  ["home/app/main.js","efault();\n  const me","efault();\n  const cancelled = a.closest(\"form.docedit\");\n  if (cancelled) typed.forget(nameOf(cancelled), sentOf(cancelled));\n  const me"],
  ["home/states.js","thing.\"],\n  [\"a step","thing.\"],\n  [\"press the same answer elsewhere\", PENDING, null, \"Refused: a form that sends the same action for the same id, card or key is off too, and its same button says the same.\"],\n  [\"a step"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/app.test.js home/chat.test.js home/states.test.js home/server.test.js`

## Task 3
**The rules of an open track as pure functions, their table in the state map, and the walk**

**Exists because:** the place, the width, the keys, the kept texts, the stream and a track that goes can cross in any order; a rule that only `main.js` knows is tested by nobody.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/logic.js`, `home/states.js`, `home/states.test.js`

**Interfaces:** Takes `tabEmpty` (Task 1) and `savedMap`, `typedOf` (Task 2). Gives, all in `home/app/logic.js`, with no DOM. A `route` is `{ page, params }` as `routeOf` gives it.
- Two addresses show a track. `/track?repo=&path=&tab=` is the full page. A list's own address with `peek=<worktree>&tab=<tab>` is the peek; an empty `peek` means that the selected row has no track.
- `openOf(route)`: `{ repo, path, tab, edit }` or null. `PEEK_MIN` = 1100. `frameOf(route, width)`: "list", "peek" or "page"; under 1100 px a peek address is drawn as the page and the address stays.
- The steps, each gives a route: `toPeek(route, path)`, `toTab(route, tab, edit)`, `toFull(route)`, `toClosed(route, under)`, `toggled(route, path)` (Space; null: nothing to open).
- `selectedOf(rows, route, saved)`: the key of the open track's row, "" when that row is not there, and `saved` with no track open.
- `trackScreen({ path, data, gone, failed })`: `{ kind }` is "track", "loading", "failed", "gone" or "none", with its words.
- `chatShown(was, data)`: the name of the chat that is mounted, or null. `streamOf({ home, track, loading, was })`: the address of the page's one stream; while a track loads it is the one that is open (`was`).
- `onlyEdit(a, b)`: true when the step only opens or closes the editor of the same tab. `SCROLLS`: the keys that scroll.
- `homeKey(key, rows, cur, { held, toast, inside, reading, typing, open, track })` gives new acts, `peek` (Space), `close` (Escape) and `fold` (Escape while a row is open), null for the keys of `SCROLLS` in a track (`reading`), and `leave` (Escape in a text field). `placeOf` and `placeHref` carry `peek` and `tab`; `toView` drops them.
- `home/states.js`: `TRACK` and `TRACK_STEPS` (`[step, what it can change, rule]`), table 5.

**Steps, test first:**

1. Notes. Pattern: tables 1 to 4 and `walk({ init, view, actions, invariants, liveness })` in `home/states.test.js`. The walk calls these functions and the real `typedOf`. Its state has the kept texts and the mounted chat, which a person does not see. What must hold: a reload gives the same place, tab, track and text; one chat at most, none before its tab was shown and none when the track is closed; a resize changes only the drawing; a track that is gone says so and never draws another one; Enter in a text field acts on no row; j and k change nothing but the row and its track. One test breaks a rule three times and sees that the walk finds each. After this task and until Task 5, Space on the list does nothing.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-3-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
```

```diff task-3-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -7,3 +7,3 @@ import { fakeCore, seed } from "./fake.js";
 import { ICONS } from "./app/icons.js";
-import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, covered, startDrafts, startFill, startChoose, startBody, startKey, doing, unanswered, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, placeOf, rowsOf, tabEmpty } from "./app/logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, covered, startDrafts, startFill, startChoose, startBody, startKey, doing, unanswered, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, streamOf, onlyEdit, placeOf, rowsOf, tabEmpty } from "./app/logic.js";
 import { confirmPage, CSS } from "./page.js";
@@ -117,3 +117,26 @@ test("homeKey: moves, acts, and keys that are not Home's", () => {
   assert.deepEqual(homeKey("Escape", [], null, { toast: true }), { act: "toast" });
+  assert.deepEqual([homeKey("Escape", rows, "a", { track: true }), homeKey("Escape", rows, "a", { track: true, toast: true }), homeKey("Escape", rows, "a")], [{ act: "close" }, { act: "toast" }, null]);
+  assert.deepEqual([homeKey(" ", rows, "a"), homeKey(" ", rows, "a", { held: true }), homeKey(" ", [], null)], [{ act: "peek" }, {}, null]); // a held Space opens it once
+  for (const key of [" ", "Enter", "j", "o", "r", "n"]) assert.equal(homeKey(key, rows, "a", { typing: true, track: true }), null, key); // a text field has every key
+  assert.deepEqual(homeKey("Escape", rows, "a", { typing: true, track: true }), { act: "leave" }); // and Escape leaves it first
   for (const key of ["Enter", "o"]) for (const cur of [null, "missing"]) assert.equal(homeKey(key, [{ key: "a", lane: "needs" }], cur), null);
+  // Inside an open track the keys that scroll are the browser's; j and k still move the selection.
+  for (const key of ["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "]) assert.equal(k(key, "a", { inside: true, reading: true, track: true }), null, key);
+  assert.deepEqual([k("j", "a", { reading: true }), k("k", "b", { reading: true })], [{ cur: "b" }, { cur: "a" }]);
+  // Escape closes the innermost open thing: the row's open part, then the track.
+  assert.deepEqual([k("Escape", "a", { open: true, track: true }), k("Escape", "a", { track: true })], [{ act: "fold" }, { act: "close" }]);
+});
+
+test("streamOf: while a track loads the page keeps the stream it has, so a walk over the list opens none", () => {
+  const track = { place: { repo: "/r", track: "/w", tab: "chat" } }, home = { here: null };
+  assert.equal(streamOf({ home, loading: true, was: null }), null);
+  assert.equal(streamOf({ home, loading: true, was: "/events?at=home" }), "/events?at=home");
+  assert.equal(streamOf({ home, track, was: "/events?at=home" }), "/events?repo=%2Fr&path=%2Fw&tab=chat&at=track");
+  assert.equal(streamOf({ home, was: "/events?at=track" }), "/events?at=home");
+});
+
+test("onlyEdit: the editor of a tab opens and closes in the same place, every other step is a new one", () => {
+  const is = (a, b) => onlyEdit(routeOf(a), routeOf(b));
+  assert.deepEqual([is("/?peek=/w&tab=plan", "/?peek=/w&tab=plan&edit=1"), is("/track?path=/w&tab=plan&edit=1", "/track?path=/w&tab=plan")], [true, true]);
+  assert.deepEqual([is("/?peek=/w&tab=plan", "/?peek=/w&tab=plan"), is("/?peek=/w&tab=plan", "/?peek=/w&tab=design&edit=1"), is("/?peek=/w&tab=plan&edit=1", "/?repo=/r&peek=/w&tab=plan"), is("/?peek=/w&tab=plan&edit=1", "/track?path=/w&tab=plan&edit=1")], [false, false, false, false]);
 });
diff --git a/home/states.test.js b/home/states.test.js
--- a/home/states.test.js
+++ b/home/states.test.js
@@ -6,4 +6,4 @@ import { runs, tracks, homeRow, statusOf, toneOf, toastOf, trackState } from "./
 import { TONES } from "./design.js";
-import { tapsOf } from "./app/taps.js";
-import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay, startKey, startDrafts, startFill, startChoose, startSays, startBody, startSaid } from "./app/logic.js";
+import { tapsOf, typedOf, nameOf as formName, sentOf, savedMap } from "./app/taps.js";
+import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay, startKey, startDrafts, startFill, startChoose, startSays, startBody, startSaid, homeKey, tabEmpty, PEEK_MIN, openOf, frameOf, toPeek, toTab, toFull, toClosed, toggled, selectedOf, trackScreen, chatShown, streamOf } from "./app/logic.js";
 import { createApp } from "./server.js";
@@ -11,3 +11,3 @@ import { fakeCore, seed } from "./fake.js";
 import { emptyData } from "./load.js";
-import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS, WHERE, WHERE_STEPS, WHERE_DATA, START_STATES, START_STEPS } from "./states.js";
+import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS, WHERE, WHERE_STEPS, WHERE_DATA, START_STATES, START_STEPS, TRACK, TRACK_STEPS } from "./states.js";
 
@@ -537 +537,91 @@ test("start work: the walk sees a defect: a dialog that opens with a last choice
 });
+
+// --- Table 5: an open track ---
+// The world is what main.js keeps: the address, the last list, the window, the selected row and what the browser stores (disk). Each step calls the functions that main.js calls, in its order. "a" has a chat, "b" is Sandboxed and has none, "none" is a row with no track.
+const PATHS5 = { a: "/w/a", b: "/w/b" }, name5 = (path) => Object.keys(PATHS5).find((k) => PATHS5[k] === path) ?? "none", text5 = (path) => "for " + path;
+const world5 = (logic = {}) => ({ toPeek, chatShown, keep: true, ...logic, disk: new Map(), href: "/", under: "/", width: 1650, alive: { a: true, b: true }, saved: "a", focus: "list", acted: null, chat: null, asked: null, data: null, gone: false, form: null });
+const typed5 = (w) => typedOf({ querySelectorAll: () => (w.form ? [w.form.form] : []) }, savedMap("k", () => ({ getItem: (k) => (w.keep ? w.disk.get(k) ?? null : null), setItem: (k, v) => w.disk.set(k, v) })));
+const form5 = (path) => { const text = { name: "text", type: "text", value: "" }, form = { closest: (s) => (s === "[data-row]" ? null : form), getAttribute: () => "/reply", querySelectorAll: (s) => (s === "input[type=hidden]" ? [{ name: "card", value: "c" }, { name: "track", value: path }, { name: "tab", value: "x" }] : [text]) }; text.closest = () => form; return { text, form }; };
+const route5 = (w) => routeOf(w.href), rows5 = (w) => [["a", w.alive.a], ["none", true], ["b", w.alive.b]].filter(([, on]) => on).map(([key]) => ({ key, path: PATHS5[key] ?? null, lane: "flight" }));
+// GET /api/track's answer, and the draw after it.
+const read5 = (w) => {
+  const o = openOf(route5(w)), there = !!o?.path && w.alive[name5(o.path)];
+  w.gone = !!o?.path && !there;
+  w.data = there ? { place: { repo: "/r", track: o.path, tab: o.tab }, chat: name5(o.path) === "a" ? { id: "s1" } : null, pane: { kind: o.tab === "chat" ? "chat" : "doc" } } : null;
+  w.chat = w.chatShown(w.chat, w.data);
+  w.asked = there && (o.tab === "chat" || w.asked === o.path) ? o.path : null; // the track whose chat tab was shown since it opened, worked out here and not by chatShown
+  w.form = there && o.tab !== "chat" ? form5(o.path) : null; // the chat's own box is chat.js's
+  typed5(w).draw();
+  if (!w.form) w.focus = "list";
+};
+const go5 = (w, route) => { if (!route) return; w.href = hrefOf(route); w.under = underOf(route5(w), w.under); read5(w); };
+const sel5 = (w) => { const rows = rows5(w), key = selectedOf(rows, route5(w), w.saved); return rows.some((r) => r.key === key) ? key : null; };
+const key5 = (key) => (w) => {
+  const was = w.acted; w.acted = null;
+  const rows = rows5(w), r = homeKey(key, rows, sel5(w), { typing: w.focus === "field", inside: w.focus === "pane", reading: w.focus === "pane", track: !!openOf(route5(w)) });
+  if (r?.act === "leave") w.focus = "list";
+  if (r?.act === "close") go5(w, toClosed(route5(w), w.under));
+  if (r?.act === "peek") { const to = toggled(route5(w), rows.find((x) => x.key === sel5(w))?.path); if (to) go5(w, to); else w.acted = was; }
+  if (r?.act === "run") w.acted = sel5(w);
+  if (r?.cur) { w.saved = r.cur; w.focus = "list"; if (openOf(route5(w))) go5(w, w.toPeek(route5(w), rows.find((x) => x.key === r.cur).path)); }
+};
+const place5 = (w) => { const route = route5(w), o = openOf(route); return { where: frameOf(route, w.width), track: o && name5(o.path), tab: o && o.tab, screen: o && trackScreen({ path: o.path, data: w.data, gone: w.gone }).kind, repo: placeOf(listRoute(w.under)).repo }; };
+const load5 = (w) => { const n = { ...w, chat: null, asked: null, focus: "list", acted: null, form: null, data: null, gone: false }; n.under = underOf(route5(n), n.under); read5(n); return n; }; // what a reload makes of the address and of what the browser stores
+const kept5 = (w) => Object.values(PATHS5).filter((path) => { const at = { ...w, form: form5(path) }; typed5(at).draw(); return at.form.text.value; }).map(name5).join("");
+const view5 = (w) => { const p = place5(w), o = openOf(route5(w)), n = load5(w); return { ...p, wide: w.width >= PEEK_MIN, focus: w.focus, typed: kept5(w), sel: sel5(w), acted: w.acted, asked: w.asked, stream: [streamOf({ home: {}, track: w.data }) && "page", w.chat && "chat"].filter(Boolean).join("+"),
+  alive: Object.keys(w.alive).filter((k) => w.alive[k]).join(""), again: same(place5(n), p) && kept5(n) === kept5(w) && sel5(n) === sel5(w), field: w.form ? w.form.text.value === (kept5(w).includes(name5(o.path)) ? text5(o.path) : "") : null }; };
+const listed = (v) => v.where !== "page", shown5 = (v) => v.screen === "track", nav = (f) => (w, p) => { w.acted = null; go5(w, f(route5(w), p, w)); };
+const STEPS5 = [
+  { name: "Space", params: [0], can: listed, pre: (v) => v.focus === "list" && (v.track !== null || !["none", null].includes(v.sel)), apply: key5(" "), wants: (a, b) => (a.track ? b.track === null : b.track === a.sel && b.tab === "overview") },
+  { name: "click a title", params: ["a", "b"], can: (v, p) => listed(v) && v.alive.includes(p), apply: (w, p) => { w.acted = null; w.saved = p; w.focus = "list"; go5(w, w.toPeek(route5(w), PATHS5[p])); }, wants: (a, b, p) => b.track === p && b.sel === p && (!a.tab || b.tab === a.tab) },
+  { name: "j or k", params: ["j", "k"], can: listed, pre: (v) => v.focus !== "field", apply: (w, p) => key5(p)(w), wants: (a, b) => !!a.track === !!b.track && (!b.track || b.track === b.sel) },
+  { name: "an arrow key", params: ["ArrowDown", "End"], can: listed, pre: (v) => v.focus === "list", apply: (w, p) => key5(p)(w), wants: (a, b) => !!a.track === !!b.track && (!b.track || b.track === b.sel) },
+  { name: "click in the track", params: [0], can: (v) => shown5(v) && v.tab !== "chat", apply: (w) => { w.acted = null; w.focus = "pane"; }, wants: (a, b) => b.focus === "pane" },
+  { name: "Enter", params: [0], can: listed, apply: key5("Enter"), wants: (a, b) => b.acted === (a.focus === "list" ? a.sel : null) },
+  { name: "Escape", params: [0], apply: key5("Escape"), wants: (a, b) => (a.focus === "field" ? b.focus === "list" && b.track === a.track : b.track === null) },
+  { name: "open the full page", params: [0], can: (v) => v.where === "peek" && v.track !== "none", apply: nav(toFull), wants: (a, b) => b.where === "page" },
+  { name: "the way back", params: [0], can: (v) => v.where === "page", apply: nav((r, _, w) => toClosed(r, w.under)), wants: (a, b) => b.where === "list" },
+  { name: "pick a tab", params: TRACK.tab.filter(Boolean), can: shown5, apply: nav(toTab), wants: (a, b, p) => b.tab === p },
+  { name: "pick a repository", params: [null, "/r"], can: listed, apply: nav((r, p) => routeOf(placeHref(toRepo(placeOf(r), p)))), wants: (a, b, p) => b.repo === p },
+  { name: "resize", params: [1650, PEEK_MIN, PEEK_MIN - 1, 390], apply: (w, p) => { w.acted = null; w.width = p; }, wants: (a, b, p) => b.wide === p >= PEEK_MIN },
+  { name: "reload", params: [0], apply: (w) => Object.assign(w, load5(w)), wants: () => true },
+  { name: "the track goes", params: ["a", "b"], can: (v, p) => v.alive.includes(p), apply: (w, p) => { w.acted = null; w.alive = { ...w.alive, [p]: false }; read5(w); }, wants: (a, b, p) => a.track !== p || b.screen === "gone" },
+  { name: "the track comes back", params: ["a", "b"], can: (v, p) => !v.alive.includes(p), apply: (w, p) => { w.acted = null; w.alive = { ...w.alive, [p]: true }; read5(w); }, wants: (a, b, p) => a.track !== p || b.screen === "track" },
+  { name: "new data arrives", params: [0], apply: (w) => { w.acted = null; read5(w); }, wants: () => true },
+  { name: "type", params: [0], can: (v) => shown5(v) && v.tab !== "chat", apply: (w) => { w.acted = null; w.focus = "field"; w.form.text.value = text5(openOf(route5(w)).path); typed5(w).note(w.form.text); }, wants: (a, b) => b.typed.includes(a.track) && b.focus === "field" },
+  { name: "send", params: [0], can: (v) => v.focus === "field" && v.typed.includes(v.track), apply: (w) => { w.acted = null; typed5(w).forget(formName(w.form.form), sentOf(w.form.form)); w.form.text.value = ""; w.focus = "list"; }, wants: (a, b) => !b.typed.includes(a.track) },
+].map((s) => ({ ...s, post: (a, b, p) => { const can = [...TRACK_STEPS.find(([n]) => n === s.name)[1], "alive", "again", "field", "asked", ...(b.acted === null ? ["acted"] : [])], bad = Object.keys(a).filter((k) => !same(a[k], b[k]) && !can.includes(k)); return bad.length ? "it changed " + bad : s.wants(a, b, p) ? null : "it did not do it"; } }));
+const INVARIANTS5 = [
+  { name: "a value is one of the table's", holds: (v) => Object.entries(TRACK).every(([k, list]) => list.includes(v[k])) },
+  { name: "the address alone gives the same place again, and the kept texts are there", holds: (v) => v.again },
+  { name: "a chat stream only for the open track, and only when that track has a chat", holds: (v) => v.stream === "page" || (v.track === "a" && v.screen === "track") },
+  { name: "no chat stream before the chat tab was shown", holds: (v) => v.stream === "page" || !!v.asked },
+  { name: "the open chat tab has its stream", holds: (v) => !(v.track === "a" && v.screen === "track" && v.tab === "chat") || v.stream === "page+chat" },
+  { name: "something stands where the track is drawn, and never a track that is gone", holds: (v) => (v.where === "list") === (v.screen === null) && (v.screen !== "track" || v.alive.includes(v.track)) },
+  { name: "the text field has its own track's text", holds: (v) => v.field !== false },
+  { name: "the row of the open track is the selected one", holds: (v) => !["a", "b"].includes(v.track) || !v.alive.includes(v.track) || v.sel === v.track },
+  { name: "beside the list only where the list keeps its width", holds: (v) => v.where !== "peek" || v.wide },
+];
+const LIVE5 = [{ name: "the list can always be reached with Escape alone", by: ["Escape"], from: () => true, to: (v) => v.where === "list" }, { name: "and with the way back from every page", by: ["the way back"], from: (v) => v.where === "page", to: (v) => v.where === "list" }];
+const walk5 = (logic, live = LIVE5, steps = STEPS5) => walk({ init: () => world5(logic), view: view5, actions: steps, invariants: INVARIANTS5, liveness: live });
+const seen5 = walk5();
+
+test("an open track: no step breaks its rule, and there is always a way back", () => assert.deepEqual(seen5.fails.slice(0, 5), []));
+
+test("an open track: the walk makes each step of the table and no other, and reaches each value", (t) => {
+  t.diagnostic(`${seen5.nodes.size} states, ${seen5.edges.length} steps`);
+  assert.deepEqual([...new Set(seen5.edges.map((e) => e.action))].sort(), TRACK_STEPS.map(([n]) => n).sort());
+  for (const [k, list] of Object.entries(TRACK)) assert.deepEqual(list.filter((x) => ![...seen5.nodes.values()].some((n) => n.view[k] === x)), [], k);
+});
+
+test("an open track: the walk sees a defect: a peek that forgets its tab, a text that only the page's memory has, and a chat that is mounted before its tab was shown", () => {
+  const fails = (logic, name, why) => assert.ok(walk5(logic, []).fails.some((f) => f.name === name && (!why || f.why === why)), name);
+  fails({ toPeek: (r, path) => toPeek(toTab(r, undefined), path) }, "postcondition: j or k", "it changed tab");
+  fails({ keep: false }, "the text field has its own track's text");
+  fails({ chatShown: (_, d) => (d?.chat ? "s1" : null) }, "no chat stream before the chat tab was shown");
+});
+
+test("table 5: the selected row is the open track's; with that row gone, or filtered away, none is", () => {
+  const rows = [{ key: "a", path: "/w/a" }, { key: "b", path: null }], on = (href) => selectedOf(rows, routeOf(href), "b");
+  assert.deepEqual([on("/"), on("/?peek=%2Fw%2Fa"), on("/?peek=%2Fw%2Fgone"), on("/?peek=")], ["b", "a", "", "b"]);
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
awk '/^```js task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```diff task-3-code
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -37,9 +37,14 @@ export const doing = (label) => DOING.get(label) ?? (/^Start( work| it with Full
 
+export const SCROLLS = ["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "];
 // Home's keys. rows: the rows drawn, top to bottom, as { key, lane }; cur: the selected row's key.
-// Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "start", "toast"), {} for a key that is taken and does nothing, null for a key that is not Home's.
-// inside: the key was pressed in the open part of a row, whose own controls take Enter: the selected row may be another one.
-export function homeKey(key, rows, cur, { held = false, toast = false, inside = false } = {}) {
-  if (key === "Escape") return toast ? { act: "toast" } : null;
+// Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "start", "toast", "peek", "close", "fold", "leave"), {} for a key that is taken and does nothing, null for a key that is not Home's.
+// reading: it was pressed in a track, where the keys that scroll are the browser's: the person is in the track's text, not in the list. open: a row's open part is drawn.
+// inside: the key was pressed in the open part of a row or in a track, whose own controls take Enter: the selected row may be another one. typing: it was pressed in a text field, which has every key but Escape. track: one is open, beside the list or alone.
+export function homeKey(key, rows, cur, { held = false, toast = false, inside = false, reading = false, typing = false, open = false, track = false } = {}) {
+  if (typing) return key === "Escape" ? { act: "leave" } : null;
+  if (reading && SCROLLS.includes(key)) return null;
+  if (key === "Escape") return toast ? { act: "toast" } : open ? { act: "fold" } : track ? { act: "close" } : null;
   if (key === "r") return held ? {} : { act: "refresh" };
   if (key === "n") return held ? {} : { act: "start" };
+  if (key === " ") return held ? {} : rows.length ? { act: "peek" } : null;
   if (!rows.length || (inside && key === "Enter")) return null;
@@ -167,7 +172,8 @@ export const isList = (page) => VIEWS.some(([v]) => v === page);
 // repo: a repository's root, or null for all. needs is Home's only.
-export const placeOf = ({ page, params = {} }) => ({ view: page, repo: params.repo ?? null, group: params.group === "status" ? "status" : "repo", needs: page === "home" && params.needs === "1" });
+// peek and tab are there only while a track is open beside the list: they stay when the list is filtered or grouped, and go with a change of the view.
+export const placeOf = ({ page, params = {} }) => ({ view: page, repo: params.repo ?? null, group: params.group === "status" ? "status" : "repo", needs: page === "home" && params.needs === "1", ...(params.peek === undefined ? {} : { peek: params.peek, tab: params.tab }) });
 // find: the Backlog's search, { q, by, label }: it stays while the view and the repository stay.
-export const placeHref = ({ view, repo, group, needs }, find = {}) => hrefOf({ page: view, params: { repo, group: group === "status" ? "status" : null, needs: needs && view === "home" ? "1" : null, ...find } });
+export const placeHref = ({ view, repo, group, needs, peek, tab }, find = {}) => hrefOf({ page: view, params: { repo, group: group === "status" ? "status" : null, needs: needs && view === "home" ? "1" : null, ...find, peek, tab } });
 // The steps. The filter and the grouping survive a change of the view.
-export const toView = (at, view) => ({ ...at, view, needs: false });
+export const toView = ({ repo, group }, view) => ({ view, repo, group, needs: false });
 export const toRepo = (at, repo) => ({ ...at, repo });
@@ -337,3 +343,34 @@ export const covered = (high, v) => (v.scale > 1 ? 0 : Math.max(0, high - v.heig
 
-// --- An open track ---
+// --- An open track: beside the list (the peek) or alone (the page). main.js, the components and the walk of states.test.js (table 5) use these functions and no others. ---
+// Two addresses show one: /track, and a list's own address with `peek` (the track's worktree; empty: the selected row has none) and `tab`. The width decides only how the second is drawn, so a resize loses nothing.
+export const PEEK_MIN = 1100; // px of window: the narrow rail, the list's least width and the peek
+export const openOf = ({ page, params }) => (page === "track" ? { repo: params.repo, path: params.path, tab: params.tab ?? "overview", edit: params.edit } : isList(page) && params.peek !== undefined ? { repo: params.repo, path: params.peek || null, tab: params.tab ?? "overview", edit: params.edit } : null);
+export const frameOf = (route, width) => (!openOf(route) ? "list" : route.page === "track" || width < PEEK_MIN ? "page" : "peek");
+// The steps. The tab stays from track to track; an open editor does not.
+export const toPeek = ({ page, params }, path) => ({ page, params: { ...params, peek: path ?? "", edit: undefined } });
+export const toTab = ({ page, params }, tab, edit) => ({ page, params: { ...params, tab, edit } });
+// True when the step from a to b only opens or closes the editor of the same tab. That is no new place: it takes the place of a in the history, so one Back leaves the tab, whatever was typed.
+export const onlyEdit = (a, b) => { const bare = ({ page, params }) => hrefOf({ page, params: { ...params, edit: null } }); return a.params.edit !== b.params.edit && bare(a) === bare(b); };
+export const toFull = (route) => { const { repo, path, tab, edit } = openOf(route); return { page: "track", params: { repo, path, tab, edit } }; };
+export const toClosed = (route, under = "/") => { const { page, params: { peek, tab, edit, ...params } } = isList(route.page) ? route : listRoute(under); return { page, params }; };
+export const toggled = (route, path) => (openOf(route) ? toClosed(route) : path ? toPeek(route, path) : null); // Space on the selected row; path: its track's, or null
+// The selected row: with a track open the row of that track, so Enter never acts on another one than the person looks at. rows: { key, path }. saved: the last one that the person selected.
+export const selectedOf = (rows, route, saved) => { const { path } = openOf(route) ?? {}; return path ? rows.find((r) => r.path === path)?.key ?? "" : saved; }; // "": the open track has no row here, so no row is selected and Enter does nothing
+// What stands where the track is drawn: the track itself or one screen that says why not, so it is never blank and never another track. data: GET /api/track's last answer for this track. gone: the server said that it is not there. failed: the last read got no answer.
+export function trackScreen({ path, data = null, gone = false, failed = false }) {
+  if (!path) return { kind: "none", title: "Nothing to show here.", text: "This row has no track page. What you can do with it is in the row." };
+  if (gone) return { kind: "gone", title: "This track is gone.", text: "It was paused, merged or removed." };
+  if (data) return { kind: "track" };
+  return failed ? { kind: "failed", title: "Could not load the track.", text: "Web Home did not answer." } : { kind: "loading", title: "Loading" };
+}
+// Which chat is mounted, as its name, or null. It mounts when its tab is first shown, not before: each mounted chat holds a stream open, and a browser gives one address 6. It then stays while the same track is open, hidden on the other tabs. was: the one that is mounted now.
+export const chatShown = (was, d) => { const key = d?.chat ? d.place.track + "|" + d.chat.id : null; return key && (d.pane.kind === "chat" || was === key) ? key : null; };
+// The address of the page's own stream, or null before its data came. There is one, also with a track open: the server's digest of a track holds Home's too.
+// loading: the open track's data is on its way. Then the page keeps the stream it has (was): j and k pass many tracks, and each stream costs the server a read.
+export const streamOf = ({ home = null, track = null, loading = false, was = null }) => {
+  if (loading) return was;
+  if (track) { const { repo, track: path, tab } = track.place; return "/events?" + new URLSearchParams({ repo, path, tab, at: "track" }); }
+  return home && "/events?" + (home.here ? "repo=" + encodeURIComponent(home.here.root) + "&" : "") + "at=home";
+};
+
 // What the open tab of a track says when it has nothing to show, or null when it has something. The one place that decides it, so a tab is never blank. d: GET /api/track's data.
diff --git a/home/states.js b/home/states.js
--- a/home/states.js
+++ b/home/states.js
@@ -213 +213,28 @@ export const START_STEPS = [
 ];
+
+// --- Table 5: an open track ---
+// where: only the list; the list with the track beside it (peek); the track alone (page). track: "a" and "b" are two rows with a track, "none" is a row that has none. tab: three of the six (each other one is as "plan"). wide: the window has room for a peek (PEEK_MIN).
+// focus: in the list or in the text field of the open track. typed: the tracks whose text is kept. sel, acted and repo stand beside the table: the selected row, the row that the last key acted on, and the filter. stream: what holds a connection open. screen: what stands where the track is drawn (trackScreen).
+export const TRACK = { where: ["list", "peek", "page"], track: [null, "none", "a", "b"], tab: [null, "overview", "chat", "plan"], wide: [true, false], focus: ["list", "field", "pane"], typed: ["", "a", "b", "ab"], stream: ["page", "page+chat"], screen: [null, "track", "none", "gone"] };
+// [step, what it can change, the rule]. Whatever else changes is a fault.
+const OPENS = ["where", "track", "tab", "stream", "screen"];
+export const TRACK_STEPS = [
+  ["Space", OPENS, "Opens the selected row's track, and closes it again. In a narrow window the same address is drawn as the page. A row with no track opens nothing."],
+  ["click a title", [...OPENS, "sel", "focus"], "That row is the selected one, and its track opens; another one that was open goes."],
+  ["j or k", ["sel", "track", "stream", "screen", "focus"], "From anywhere but a text field. The selection moves and the open peek goes with it, on the same tab."],
+  ["Enter", ["acted"], "Acts on the selected row. In a text field it is the field's own key and acts on no row."],
+  ["an arrow key", ["sel", "track", "stream", "screen"], "The arrows, Home, End and Page keys. In the list as j and k. After a click in the track they scroll it, and the selection stays."],
+  ["click in the track", ["focus"], "The part that was clicked takes the focus: the keys that scroll are its own."],
+  ["Escape", [...OPENS, "focus"], "Leaves the text field first. Then it closes the track."],
+  ["open the full page", ["where"], "The same track on the same tab."],
+  ["the way back", [...OPENS, "focus"], "From the page to the list it came from, with its filter and its grouping."],
+  ["pick a tab", ["tab", "stream", "focus"], "The chat's stream opens with its tab, and stays while the track is open."],
+  ["pick a repository", ["repo"], "The filter of the list. An open peek stays."],
+  ["resize", ["wide", "where"], "The peek and the page are two drawings of one address."],
+  ["reload", ["focus", "stream", "where", "acted"], "The address is the source. A chat whose tab is not the open one is not mounted again."],
+  ["the track goes", ["screen", "stream", "focus", "sel"], "It was paused, merged or removed. The page says so, with a way back; it draws nothing old."],
+  ["the track comes back", ["screen", "stream", "sel"], "The next data draws it again."],
+  ["new data arrives", [], "Nothing that a person sees of the place or of what was typed changes."],
+  ["type", ["typed", "focus"], "In the open track. The text is that track's."],
+  ["send", ["typed", "focus"], "The POST ran: its text is done with."],
+];
```

```js task-3-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md"," of data) and the Start "," of data) the Start "],
  ["home/AGENTS.md","ART_STEPS`). The pag","ART_STEPS`) and the open track (`TRACK`, `TRACK_STEPS`: beside the list or alone, its tab, the width, the kept text and the streams). The pag"],
  ["home/AGENTS.md","sal says. Its walk uses","sal says. The open track is there too (`openOf` to `streamOf`). Start work's walk uses"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/states.test.js home/app.test.js`

## Task 4
**One component for the peek and the page, in the new look, and the Track page drawn with it**

**Exists because:** the Track page still has the first look, a rail of its own and no way to stand beside the list.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/chat.js`, `home/app/icons.js`, `home/app/logic.js`, `home/app/main.js`, `home/app/taps.js`, `home/app/views.js`, `home/chat-page.js`, `home/layout-check.mjs`, `home/page.js`, `home/track.test.js`

**Interfaces:** Takes the functions of Task 3, `tabEmpty` (Task 1), `typedOf` (Task 2). Gives:
- `Track` in `home/app/views.js`: `route`, `frame` ("page" or "peek"), `under` (the list to go back to), `screen` (of `trackScreen`), `data` (`GET /api/track`), `row` (the row of Home, for the header while the data loads), `icon`, `kept` (texts for a gone track), `opened` (the chat is mounted), `low` (less than 640 px of height is seen), `fold` (the card over a chat is one line), `onToast`, `onChanged`. It is one `section.track.<frame>`: `.thd` (header, `.tst` status, `.tph` phases), `.tabs` (role tablist), `.tbd` (tabpanel) with `.tcd` (the card), `.tpane` and `.tfx` (facts), `.tft` (Reply). No hooks.
- `Lists` has a new property `track`: `{ frame, …the properties of Track }` or null. `.hm.pg`: only the rail and the track. `.hm.pk`: also the list.
- `home/app/logic.js`: `PHASES`, `statusWords(row)` (the list's own words), `bucketsOf(activity)` (24 texts), `rowAt(home, path)`, and `toFull(route, own)`, where `own` is the track's repository (a list's is only its filter).
- `main.js`: the list and the track load, wait and fail each alone (`loadHome`, `loadTrack`, `pending`, `pendingTrack`, `isBusy(part)`). A minute timer reads both again after a failed read, and while no place can open an agent. An answer for another track than the open one is dropped. A 404 is `gone`; the next data can end it.
- `typed.of(track)`: the texts typed on a track that is gone.
- The count on the Plan tab is the one of the list's Plan column, also when only the run knows it.

**Steps, test first:**

1. Notes. Pattern: `Lists`, `Ask`, `Acts`, `Trace`, `Icon` of `views.js`: the card uses them, it has no copy. `#page` and the chat's element stay the same when the frame changes, so the two frames are one element with another class. Inside `.track` the older colour names are set to the list's colours once.

   What happens to each Track rule of `home/layout-check.mjs`:

   | Rule | Now |
   |---|---|
   | The pages design, plan, pr, issues and chat, each with a part that must be drawn | kept; changed selectors; new: overview |
   | j: the page ends inside the window | kept, for `.track` |
   | j: at 1280 the pane scrolls | changed: at every size exactly one part scrolls, the tab when the facts have a column, else the body |
   | k: a tap on each control of the chat box and the editor hits it | kept |
   | The walk: row, Plan, Chat, Plan, Chat, back to the filtered list, no page load | kept; changed selectors |
   | (new) | an empty page for each tab, and a track that is gone |
   | (new) | no list and no floating bar with a track that is alone; the reply box is hit by a tap |
   | (new) | the facts are beside the tab, not over it; every target of a track on a phone is 44 px high, but a link in a sentence |
   | (new) | the chat with and without a question, also at 390 x 500: the log is at least 120 px high, the reply box is on the screen and the question can be reached |
   | k: the key row of the chat box is one line of 34 px | 46 px, because its buttons are 44 px |

   No rule is dropped, and the rules of the lists and of Start work do not change.
2. Put in the tests, from the worktree root:

```sh
awk '/^```js task-4-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```js task-4-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/app.test.js","cons.js\";\nimport { r","cons.js\";\nimport { EMPTY } from \"./model.js\";\nimport { r"],
  ["home/app.test.js",", tabEmpty } from \".",", tabEmpty, trackScreen, toClosed } from \"."],
  ["home/app.test.js"," \"  const next = ans"," \"  const base = baseOf(state.route), next = ans"],
  ["home/app.test.js"," placeNow(), openCon"," placeNow(track), openCon"],
  ["home/app.test.js","m, route: state.route, under: listRout","m, route: track ? { page: \\\"track\\\", params: { repo: at.repo } } : state.route, under: track ? toClosed(base, state.under) : listRout"],
  ["home/app.test.js","m, request \\} \\}\\);\\","m, request, track \\} \\}\\);\\"],
  ["home/app.test.js","); }\n});\n\ntest(\"main","); }\n});\n\ntest(\"answered: a tap in the open track stays on that track, beside the list too; when its answer leads to the list, the track closes\", () => {\n  const at = { page: \"track\", repo: \"/r\", path: \"/w/a\" }, base = routeOf(\"/?group=status&peek=/w/a&tab=pr\"), says = (location, now = at) => answered({ ok: true, location }, { at, now, openConfirm: null, own: null, route: { page: \"track\", params: { repo: \"/r\" } }, under: toClosed(base) });\n  assert.deepEqual([says(\"/track?repo=/r&path=/w/a&tab=pr\").go, says(\"/track?repo=/r&path=/w/a&tab=pr\").load], [undefined, true]);\n  assert.equal(hrefOf(says(\"/?repo=/r\").go), \"/?group=status\");\n  assert.deepEqual([says(\"/?repo=/r\", { ...at, path: \"/w/b\" }).away, says(\"/?repo=/r\", { ...at, path: \"/w/b\" }).go], [true, undefined]); // the person looks at another track by now\n});\n\ntest(\"typedOf: the texts of a track that is gone are there to read, and only what a person typed\", () => {\n  const typed = typedOf({ querySelectorAll: () => [] }, savedMap(\"k\", () => store())), type = (action, hiddens, name, value) => { const f = { name, type: \"text\", value }; keptForm(action, hiddens, [f]); typed.note(f); };\n  const track = { name: \"track\", value: \"/w/a\" };\n  type(\"/reply\", [{ name: \"card\", value: \"c\" }, track], \"text\", \"use the old name\");\n  type(\"/doc\", [track, { name: \"tab\", value: \"plan\" }, { name: \"base\", value: \"# Old\" }, { name: \"branch\", value: \"b\" }], \"text\", \"# New\");\n  type(\"/reply\", [{ name: \"track\", value: \"/w/b\" }], \"text\", \"another one\");\n  assert.deepEqual([typed.of(\"/w/a\"), typed.of(\"/w/c\")], [[\"use the old name\", \"# New\"], []]);\n});\n\ntest(\"main"],
  ["home/app.test.js"," placeNow())) return"," placeNow(true))) return"],
  ["home/app.test.js","known yet\n});\n\ntest(","known yet\n  // Beside the list: the worktree alone says which track it is, so its full page and another filter of the list are the same place, and no answer is dropped.\n  for (const b of [\"/?repo=/q&peek=/w/a&tab=plan\", \"/?group=status&peek=/w/a\", \"/track?repo=/r&path=/w/a\"]) assert.equal(is(\"/?peek=/w/a\", b, \"/r\"), false, b);\n  for (const b of [\"/\", \"/?peek=/w/b\", \"/?peek=\"]) assert.equal(is(\"/?peek=/w/a\", b, \"/r\"), true, b);\n});\n\ntest("],
  ["home/app.test.js","<${Track} data=${data} back=\"/done?group=status\" retry=\"/again\" ...${prop","<${Track} route=${routeOf(at(data?.place.tab ?? \"design\"))} under=\"/done?group=status\" data=${data} screen=${{ kind: \"track\" }} ...${prop"],
  ["home/app.test.js","${tab}`;\n\ntest(\"Track: the bar, the","${tab}`;\n\nconst isClass = (list, c) => list.filter((n) => String(n.props.class ?? \"\").split(\" \").includes(c)), pane = (list) => under(isClass(list, \"tpane\")[0]);\n\ntest(\"Track: the header has the way back, the repository, the branch, the title, the status and the phases; the tabs are a tablist of links\", async () => {\n  const data = await trackData({}, { run: { card: \"f1\", kind: \"full-access\", state: \"running\", runState: \"working\", actor: \"session\", phase: \"plan\", why: \"Writes the plan\", worktree: \"/w/feat-x\" } }), list = trackTree(data), head = under(one(list, \"header\", \"thd\")), box = isClass(list, \"track\")[0];\n  assert.deepEqual([box.tag, box.props.role, box.props.class], [\"section\", \"main\", \"track page t-design\"]); // one element for both frames: a resize never mounts the chat again\n  assert.deepEqual(head",".filter((n) =>"],
  ["home/app.test.js","ref]), [[\"← Home\", \"/done?","ref]), [[\"Done this week\", \"/done?"],
  ["home/app.test.js","eepEqual([under(bar).find((n) => n.tag === \"h1\"), one(under(bar), \"span\", \"sub\")].map(txt), [\"Feature x\", \"forge · feat/x\"]);\n  assert.deepEqual(hidden(under(bar).find((n) ","eepEqual([head.find((n) => n.tag === \"h1\"), head.find((n) => n.tag === \"b\"), byClass(head, \"hbr ell\")[0]].map(txt), [\"Feature x\", \"forge\", \"feat/x\"]);\n  assert.deepEqual(hidden(head.find((n) "],
  ["home/app.test.js","deepEqual(main.kids[0].kids.map((n)","deepEqual(under(isClass(head, \"tst\")[0]).filter((n) => [\"b\", \"span\"].includes(n.tag)).map(txt), [\"Working\", \"Writes the plan\"]);\n  assert.deepEqual(one(head, \"ol\", \"tph\").kids.map((n) => [txt(n), n.props.class, n.props[\"aria-current\"]]), [[\"Design\", \"dn\", null], [\"Plan\", \"now g-work\", \"step\"], [\"Build\", null, null], [\"Review\", null, null], [\"Merge\", null, null], [\"Live\", null, null]]);\n  const tabs = one(list, \"div\", \"tabs\");\n  assert.equal(tabs.props.role, \"tablist\");\n  assert.deepEqual(tabs",".kids.map((n) => [n.tag, txt("],
  ["home/app.test.js",", n.props.class]), [[\"a\", \"Overview",", n.props.role, n.props[\"aria-selected\"], n.props.tabindex]), [[\"Overview\", \"overview\"], [\"Chat\", \"chat\"], [\"Plan 1/2\", \"plan\"], [\"Design\", \"design\"], [\"PR #12\", \"pr\"], [\"Issues 1\", \"issues\"]].map(([t, key]) => [\"a\", t, at(key), \"tab\", key === \"design\" ? \"true\" : \"false\", key === \"design\" ? \"0\" : \"-1\"]));\n  assert.equal(list.find((n) => n.props.role === \"tabpanel\").props[\"aria-label\"], \"Design\");\n  assert.match(one(pane(list","), \"div\", \"doc"],
  ["home/app.test.js","deepEqual(under(work.kids[1]).filter((","deepEqual(pane(trackTree(await trackData())).filter(("],
  ["home/app.test.js","it=1\"]]);\n});\n\ntest(","it=1\"]]);\n});\n\ntest(\"Track: one component in two frames: beside the list it is no main, its links keep the list's address, and it can be closed or opened full\", async () => {\n  const data = await trackData(), route = routeOf(\"/?group=status&peek=%2Fw%2Ffeat-x&tab=design\"), list = trackTree(data, { route, frame: \"peek\" }), box = isClass(list, \"track\")[0], links = Object.fromEntries(under(one(list, \"header\", \"thd\")).filter((n) => n.tag === \"a\").map((n) => [n.props[\"aria-label\"], n.props.href]));\n  assert.deepEqual([box.tag, box.props.role, one(list, \"h2\", \"ttt\") && 1], [\"section\", \"complementary\", 1]);\n  assert.deepEqual(links, { \"Open full page\": at(\"design\"), Close: \"/?group=status\" });\n  assert.deepEqual(one(list, \"div\", \"tabs\").kids.map((n) => routeOf(n.props.href).params), [\"overview\", \"chat\", \"plan\", \"design\", \"pr\", \"issues\"].map((tab) => ({ group: \"status\", peek: \"/w/feat-x\", tab })));\n});\n\ntest("],
  ["home/app.test.js","{\n  const pane = async (tab) => under(one(trackTree(await trackData({ tab })), \"div\", \"tpane\")), rows =","{\n  const draw = async (tab) => pane(trackTree(await trackData({ tab }))), rows ="],
  ["home/app.test.js"," = [await pane(\"plan\"), await pane(\"pr\"), await pane(\"issues\")];\n  assert.deepEqual(rows(plan), [[\"✓ T1\", \"First thing\", \"\", null], [\"○ T2\", \"Second thing\", \"\", null]]);\n  ass"," = [await draw(\"plan\"), await draw(\"pr\"), await draw(\"issues\")];\n  assert.deepEqual(one(plan, \"ol\", \"ttk\").kids.map((n) => [txt(n), n.props.class, n.props[\"aria-current\"]]), [[\"Done: First thing\", \"dn\", null], [\"Second thing\", \"now\", \"step\"]]);\n  ass"],
  ["home/app.test.js","rack: the rail has the state, the plan, the pull request, the agents and the commit log\", async () => {\n  const d","rack: the Overview and the facts have the state, the plan, the activity, the commits, the pull request and the agents\", async () => {\n  const activity = { step: 300, end: 1_000_000, tools: Array(24).fill(0).with(3, 2), failed: Array(24).fill(0).with(3, 1), waiting: Array(24).fill(0).with(4, 300), commits: Array(24).fill(0).with(5, 1) };\n  const d"],
  ["home/app.test.js","a({ tab: \"plan\" }), rail = one(trac","a({ tab: \"overview\" }), s = data.rail.state, blocks = (l) => Object.fromEntries(isClass(l, \"tbl\").map((n) => [txt(n.kids[0]), n]));\n  const list = trackTree({ ...data, t: { ...data.t, activity } }), b = blocks(list);\n  assert.deepEqual(Object.keys(b), [\"Plan1 of 2\", \"Last 2 hours\", \"Recent work\", \"Linked\", \"Runs in\"]);\n  const card = txt(isClass(list, \"tcd\")[0]), head = txt(one(list, \"header\", \"thd\"));\n  assert.deepEqual([card.startsWith(s.headline), head.includes(data.t.line), (card + head).includes(s.text), txt(isClass(list, \"tfx\")[0]).endsWith(s.since)], [true, true, true, true]); // each is said, and once\n  assert.deepEqual(under(b[\"Plan1 of 2\"]).filter((n) => n.tag === \"li\").map(txt), [\"Done: First thing\", \"Second thing\"]);\n  assert.deepEqual(under(b[\"Plan1 of 2\"]).filter((n) => n.tag === \"a\").map((n) => [txt(n), n.props.href]), [[\"Read the plan\", at(\"plan\")]]);\n  const pieces = under(one(list, \"div\", \"tsp\")).filter((n) => n.tag === \"i\").map(txt);\n  assert.equal(pieces.length, 24);\n  assert.deepEqual([3, 4, 5, 6].map((i) => pieces[i].replace(/^.+?: /, \"\")), [\"2 tools, 1 failed\", \"waited 5 min for you\", \"1 commit\", \"quiet\"]);\n  assert.deepEqual(under(b[\"Recent work\"]).filter((n) => n.tag === \"li\").map(txt), [\"Add it2 hours ago, a1b2c3d\", \"First3 hours ago, b2\"]);\n  assert.match(txt(b[\"Runs in\"]), /t3 idle$/);\n  const linked = (pr) => { const l = blocks","(trackTree({ ."],
  ["home/app.test.js"," ...s.pr, ahead: 3, review: \"Approv"," ...s.pr, ...pr } } } })).Linked; return [under(l).filter((n) => n.tag === \"dd\").map(txt), under(l).filter((n) => n.tag === \"a\").map((n) => n.props.href)]; };\n  assert.deepEqual(linked({ ahead: 3, review: \"Approved\", checks: { passed: 2, failed: 1, running: 0 } }), [[\"#7\", \"#12 draft, approved 2 passed, 1 failed\", \"feat/x 3 commits ahead of main\"], [at(\"issues\"), at(\"pr\")]]);\n  assert.deepEqual(linked({ ahead: null, checks: { passed: 0, failed: 0, running: 0 } })[0], [\"#7\", \"#12 draft \", \"feat/x\"]);\n  const none = blocks(trackTree(await trackData({ tab: \"overview\" ","}, { log: \"\", "],
  ["home/app.test.js","\" }; } }));\n  assert.equal(byClass(none, \"rnone\").length, 3); // no plan, no pull request, no commit\n});\n\ntest","\" }; } })));\n  assert.deepEqual([none.Plan, none[\"Last 2 hours\"], none[\"Recent work\"]].map((n) => txt(n.kids[1])), [EMPTY.plan, \"No activity in the last 2 hours.\", EMPTY.commit]);\n  assert.deepEqual(under(none.Linked).filter((n) => n.tag === \"dd\").map(txt).slice(0, 2), [\"none\", \"none\"]);\n});\n\ntest"],
  ["home/app.test.js","\"]);\n});\n\ntest(\"Track: every form of the rail posts its place, each part of it once\", async (","\"]);\n});\n\ntest(\"Track: the plan's count is the one of the list, also when only the run knows it; a pull request with no checks says nothing of them\", async () => {\n  const count = { run: { card: \"f1\", kind: \"full-access\", state: \"running\", runState: \"working\", actor: \"session\", worktree: \"/w/feat-x\", tasks: { done: 1, total: 4 } }, change: (d) => { d.prs[0].body = \"\"; d.prs[0].checks = { passed: 0, failed: 0, running: 0 }; } };\n  const over = trackTree(await trackData({ tab: \"overview\" }, count)), pr = pane(trackTree(await trackData({ tab: \"pr\" }, count)));\n  assert.equal(txt(one(over, \"div\", \"tabs\").kids[2]), \"Plan 1/4\");\n  assert.ok(txt(isClass(over, \"tov\")[0]).startsWith(\"Plan1 of 4\"));\n  assert.doesNotMatch(txt(one(pr, \"p\", \"tpr\")), /·\\s*(·|$)/);\n});\n\ntest(\"Track: every form of a track posts its place, each part of it once; what waits for the person is on every tab\", async ("],
  ["home/app.test.js","t-x\" };\n  for (const [opts, actions] of [[{ r","t-x\" };\n  for (const tab of [\"overview\", \"plan\"]) for (const [opts, card, foot] of [[{ r"],
  ["home/app.test.js","\"/answer\"]], [{ run: RUN }, [\"/reply","\"/answer\"], []], [{ run: RUN }, [], [\"/reply"],
  ["home/app.test.js","/approve\"]], [{}, []]]) {\n","/approve\"], []], [{}, tab === \"plan\" ? null : [], []]]) {\n"],
  ["home/app.test.js","Data({ tab: \"plan\" }, opts), forms ","Data({ tab }, opts), list = trackTree(data), formsIn = (c) => isClass(list, c).flatMap((n) => under(n)).filter((n) => n.tag === \"form\"), forms = [...formsIn(\"tcd\"), ...formsIn(\"tft\")];\n    assert.deepEqual(formsIn(\"tcd\").map((n) => n.props.action), card && [...card",", ...data.rail"],
  ["home/app.test.js","\"/focus\")]);\n    assert.ok(forms.length);\n    for","\"/focus\")] || []);\n    assert.deepEqual(formsIn(\"tft\").map((n) => n.props.action), foot);\n    for"],
  ["home/app.test.js","PLACE, tab: \"plan\" })) asser","PLACE, tab })) asser"],
  ["home/app.test.js","r) => one(under(one(trackTree({ ...data, ...over }), \"div\", \"tpane\")), \"div\",","r) => one(pane(trackTree({ ...data, ...over })), \"div\","],
  ["home/app.test.js","ne(chat, \"nav\", \"tabs\")","ne(chat, \"div\", \"tabs\")"],
  ["home/app.test.js","ery tab\n  assert.deepEqual([byClass(chat, \"tpane\").length, byClass(off, \"tpane\").length], [0, 1]); // the chat is its own pane\n  const d","ery tab\n  const gone = trackTree(await trackData({ tab: \"chat\" }));\n  assert.deepEqual([gone.filter((n) => n.tag === \"chat\").length, one(gone, \"div\", \"hnil\").props[\"data-empty\"]], [0, \"chat\"]);\n  const d"],
  ["home/app.test.js","it: \"1\" });\n  assert","it: \"1\" }), edit = trackTree(data);\n  assert"],
  ["home/app.test.js","\n  assert.equal(byClass(trackTree(data), \"doc\").length, 0);\n  for (co","\n  assert.deepEqual([byClass(edit, \"doc\").length, under(one(edit, \"form\", \"docedit\")).filter((n) => n.tag === \"a\").map((n) => n.props.href)], [0, [at(\"design\")]]); // Cancel closes the editor\n  for (co"],
  ["home/app.test.js","e it loads and when it failed there","e it loads, when it failed, when it is gone and for a row with no track there is one screen with a way back, never an old track\", async () => {\n  const row = { title: \"Feature x\", t: (await trackData()).t }, draw = (over, more) => trackTree(null, { screen: trackScreen({ path: \"/w/feat-x\", ...over }), row, ...more }), back = (l) => ","l.some((n) => "],
  ["home/app.test.js","p=status\")); }\n  assert.ok(loading.some((n) => n.kids.includes(\"Loading…\")));\n  asse","p=status\"), empty = (l) => isClass(l, \"hnil\").map((n) => n.props[\"data-empty\"]);\n  const loading = draw({}), failed = draw({ failed: true }), gone = draw({ gone: true }, { kept: [\"my text\"] }), none = trackTree(null, { screen: trackScreen({ path: null }) });\n  for (const l of [loading, failed, gone, none]) assert.ok(back(l));\n  assert.deepEqual([loading, failed, gone, none].map(empty), [[], [\"failed\"], [\"gone\"], [\"none\"]]);\n  assert.deepEqual([loading, gone].map((l) => txt(one(l, \"h1\", \"ttt\"))), [\"Feature x\", \"Track\"]); // the row's own title until the data is here\n  assert.ok(loading.some((n) => n.props[\"aria-busy\"] === \"true\"));\n  asse"],
  ["home/app.test.js","s.href), [\"/again\"]);\n});\n\ntest","s.href), [at(\"design\")]);\n  assert.deepEqual(gone.filter((n) => n.tag === \"textarea\").map((n) => [txt(n), n.props.readonly]), [[\"my text\", true]]); // what was typed is still there to copy\n});\n\ntest"],
  ["home/app.test.js","copy\n});\n\ntest(\"the app's root takes no box, so a Track page's bar and main are the two rows of the body's grid\", () => a","copy\n});\n\ntest(\"Lists: the open track stands beside the list, or in its place with the rail on its repository\", async () => {\n  const data = await trackData(), home = JSON.parse(JSON.stringify({ lanes: [], repos: [{ root: \"/r/forge\", label: \"forge\", icon: \"hammer\" }, { root: \"/r/b\", label: \"b\", icon: \"box\" }], loaded: true, countKnown: true, warns: [], links: [], picks: {}, up: true, here: { root: \"/r/b\" } }));\n  const draw = (frame, route) => all(html`<${Lists} at=${placeOf(routeOf(\"/?repo=/r/b\"))} home=${home} track=${{ frame, route: routeOf(route), under: \"/?repo=/r/b\", screen: { kind: \"track\" }, data }} />`), picked = (l) => under(one(l, \"nav\", \"hrail\")).filter((n) => /pick/.test(n.props.class ?? \"\")).map((n) => n.props.title);\n  const peek = draw(\"peek\", \"/?repo=/r/b&peek=/w/feat-x\"), page = draw(\"page\", at(\"design\"));\n  assert.deepEqual([peek, page].map((l) => [isClass(l, \"hmain\").length, isClass(l, \"hbar\").length, isClass(l, \"track\").length, l.filter((n) => n.tag === \"h1\").length, picked(l)]), [[1, 1, 1, 1, [\"b\"]], [0, 0, 1, 1, [\"forge\"]]]); // alone: no list, and no bars of a phone over it\n  assert.ok(under(one(page, \"header\", \"thd\")).some((n) => n.props.href === \"/?repo=%2Fr%2Fb\")); // back to the filter it came from\n});\n\ntest(\"the app's root takes no box: the shell is a child of the body\", () => a"],
  ["home/app.test.js","${DPLACE} />`), form","${DPLACE} back=${at(\"design\")} />`), form"],
  ["home/layout-check.mjs",", h: 500 }]; // a ph",", h: 500 }, { w: 390, h: 500, only: \"chat\" }]; // a ph"],
  ["home/layout-check.mjs","top window\n\nconst fi","top window, a phone with its keyboard up (only: the pages whose name ends so)\n\nconst fi"],
  ["home/layout-check.mjs","\" });\n  }\n  d.worktr","\" });\n  }\n  d.worktrees.push({ path: \"/w/bare\", branch: \"feat/bare\", main: false }); d.docs[\"/w/bare\"] = { design: null, plan: null, designText: null };\n  d.worktr"],
  ["home/layout-check.mjs","if (label.includes(\"track\")) { // a","if (label.startsWith(\"track\")) { // the open track alone: at every size it fits the window under its own header, one part of it scrolls, and no bar of a phone lies over it\n    const track = document.querySelector(\".track.page\"), pane = [...document.querySelectorAll(\".track .tpane\")].find(visible), body = document.querySelector(\".tbd\"), scrolls = (e) => !!e && /^(auto|scroll)$/.test(getComputedStyle(e).overflowY);\n    if (!track || box(track).bottom > innerHeight + 0.5 || de.scrollHeight > innerHeight + 0.5) out.push(\"j: the open track ends at \" + (track ? Math.round(box(track).bottom",") : \"none\") + "],
  ["home/layout-check.mjs","ght + \"): main.track\");\n    if (wid","ght + \"): .track\");\n    if (document.querySelector(\"#hbar\") || document.querySelector(\".hmain\")) out.push(\"j: the list or its bars are drawn with a track that is alone\");\n    if (!label.endsWith(\"chat\") && !(track && track.clientWidth >= 900 ? scrolls(pane) : scrolls(body))) out.push(\"j: the part that holds the tab does not scroll: \" + (track?.clientWidth >= 900 ? \".tpane\" : \".tbd\"));\n    const facts = document.querySelector(\".tfx\"), over = label === \"track overview\";\n    if (facts && visible(facts) !== (track.clientWidth >= 900 || over)) out.push(\"j: the facts are \" + (visible(facts) ? \"\" : \"not \") + \"drawn: .tfx\");\n    if (facts && track.clientWidth >= 900 && visible(pane) && box(facts).left < box(pane).right - 0.5) out.push(\"j: the facts lie over the tab: .tfx\");\n    if (width < 600) for (const e of document.querySelectorAll(\".track :is(a,button,summary,select,textarea,.attach,input[type=text])\")) if (visible(e) && !e.closest(\".doc, .asst p, .asst li\") /* a link in a sentence */ && box(e).height < 43.5) out.push(\"m: a target of \" + Math.round(box(e).height) + \" px, under 44: \" + name(e) + \" '\" + e.textContent.trim().slice(0, 20) + \"'\");\n    for (const e of document.querySelectorAll(\".tft input[type=text], .compose textarea\")) if (visible(e)) { const b = box(e), hit = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2); if (hit !== e || b.bottom > innerHeight) out.push(\"j: the reply box is covered or below the window: \" + name(e)); }\n    const log = document.querySelector(\".clog\"), fold = document.querySelector(\".tfo > summary\");\n    if (label.endsWith(\"chat\") && log && box(log).height < 120) out.push(\"j: the chat log is \" + Math.round(box(log).height) + \" px high, under 120: .clog\"); // with the question, a phone's keyboard or both\n    if (label === \"track asks chat\" && !(visible(fold) ? /Merge \\/ Send back$/.test(fold.textContent) : visible(document.querySelector(\".tcd button\")))) out.push(\"j: the question of the track cannot be reached over its chat: .tcd","\");\n  }\n  if ("],
  ["home/layout-check.mjs",".height > 34) out.push",".height > 46) out.push"],
  ["home/layout-check.mjs","\"],\n  ...[[\"design\", \".doc\"], [\"plan\", \".tpane .row .ref\"], [\"pr\",","\"],\n  ...[[\"overview\", \".tsp\"], [\"design\", \".doc\"], [\"plan\", \".ttk li\"], [\"pr\","],
  ["home/layout-check.mjs","ic img\"]],\n  // The ","ic img\"]],\n  [\"track asks chat\", \"/track?repo=/r/forge&path=/w/feat-x&tab=chat\", [\".chat .user\", \".tcd form[action='/answer']\"]],\n  // A track that has nothing yet: each tab says so. And one that is not there any more.\n  ...[\"chat\", \"plan\", \"design\", \"pr\", \"issues\"].map((tab) => [\"track no \" + tab, \"/track?repo=/r/forge&path=/w/bare&tab=\" + tab, [\"[data-empty=\" + tab + \"]\"]]), [\"track gone\", \"/track?repo=/r/forge&path=/w/nowhere\", [\"[data-empty=gone]\", \".tbk\"]],\n  // The "],
  ["home/layout-check.mjs","e });\n    for (const { w: width, h: height } of SIZE","e });\n    // The track waits for an answer to a request of its own (rq9), or not.\n    const asks = (on) => { const l = seeded.files.requests, i = l.findIndex((r) => r.id === \"rq9\"); if (i >= 0) l.splice(i, 1); if (on) l.push({ ...l.find((r) => r.id === \"rq1\"), id: \"rq9\", run_card: \"c9\", questions: [{ text: \"PR #12 is ready. Merge it?\" }] }); Object.assign(seeded.run, { runState: on ? \"ready\" : undefined, actor: on ? \"human\" : undefined }); };\n    for (const { w: width, h: height, only = \"\" } of SIZE"],
  ["home/layout-check.mjs","] of PAGES) {\n      ","] of PAGES.filter(([l]) => l.endsWith(only))) {\n      "],
  ["home/layout-check.mjs"," = state;\n        ev"," = state;\n        asks(label === \"track asks chat\");\n        ev"],
  ["home/layout-check.mjs","ectorAll('nav.tabs a')]","ectorAll('.tabs a')]"],
  ["home/layout-check.mjs","icon.ico\")) lines.pu","icon.ico\") && !p.entry.url?.includes(\"nowhere\")) lines.pu"],
  ["home/layout-check.mjs","a.htt[href^='/track']\"], \"!!document.querySelector('main.track')\");\n    await step(\"Plan\", [\"nav.tabs a\", ","a.htt[href*='feat-x']\"], \"!!document.querySelector('.track.page .tabs')\");\n    await step(\"Plan\", [\".tabs a\", "],
  ["home/layout-check.mjs","elector('.tpane .row .ref')\");\n    await step(\"Chat\", [\"nav.tabs a\", ","elector('.ttk li')\");\n    await step(\"Chat\", [\".tabs a\", "],
  ["home/layout-check.mjs","lan again\", [\"nav.tabs a\", \"Pla","lan again\", [\".tabs a\", \"Pla"],
  ["home/layout-check.mjs","elector('.tpane .row .ref')\");\n    await step(\"Chat again\", [\"nav.tabs a\", ","elector('.ttk li')\");\n    await step(\"Chat again\", [\".tabs a\", "],
  ["home/layout-check.mjs","ait step(\"← Home\", [\"header a.btn\", \"Home\"]","ait step(\"the way back\", [\"a.tbk\", \"Home\"]"],
  ["home/track.test.js",");\n\ntest(\"the narrow rail puts the ",");\n\ntest(\"in a narrow frame the facts are the end of the Overview, and the questions stay on every tab\", () => {\n  assert.ok(CSS.includes(\".track:not(.t-overview) .tfx{display:none}\"));\n  assert.ok(!/\\.tcd[^{}]*\\{[^}]*display:none/.test(CSS.replaceAll(\".tcd .acts:not(:has(*)){display:none}\", \"\").replaceAll(/\\.talks[^{]*:not\\(:has\\([^{]*\\{display:none\\}/g, \"\")));","\n});\n\ntest(\"Ho"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
awk '/^```js task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```diff task-4-code
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -71,3 +71,4 @@ export const leftPlace = (at, now) => at.page !== now.page || at.repo !== now.re
 // first: the repository the server shows for an address that names none.
-export const elsewhere = (a, b, first) => { const place = ({ page, params }) => (page === "track" ? { page: true, repo: params.repo ?? first, path: params.path } : { page: false }); return leftPlace(place(a), place(b)); };
+// A track beside the list is the same place as that track alone: only its worktree says which one it is.
+export const elsewhere = (a, b, first) => { const [x, y] = [a, b].map(openOf); return !!x !== !!y || (!!x && (x.path !== y.path || (a.page === "track" && b.page === "track" && (x.repo ?? first) !== (y.repo ?? first)))); };
 
@@ -353,4 +354,5 @@ export const toTab = ({ page, params }, tab, edit) => ({ page, params: { ...para
 export const onlyEdit = (a, b) => { const bare = ({ page, params }) => hrefOf({ page, params: { ...params, edit: null } }); return a.params.edit !== b.params.edit && bare(a) === bare(b); };
-export const toFull = (route) => { const { repo, path, tab, edit } = openOf(route); return { page: "track", params: { repo, path, tab, edit } }; };
+export const toFull = (route, own) => { const { repo, path, tab, edit } = openOf(route); return { page: "track", params: { repo: own ?? repo, path, tab, edit } }; }; // own: the track's repository; a list's is only its filter
 export const toClosed = (route, under = "/") => { const { page, params: { peek, tab, edit, ...params } } = isList(route.page) ? route : listRoute(under); return { page, params }; };
+export const rowAt = (home, path) => (path && home?.lanes.flatMap((l) => l.rows).find((r) => r.href && routeOf(r.href).params.path === path)) || null; // the track's row of Home
 export const toggled = (route, path) => (openOf(route) ? toClosed(route) : path ? toPeek(route, path) : null); // Space on the selected row; path: its track's, or null
@@ -375,2 +377,9 @@ export const streamOf = ({ home = null, track = null, loading = false, was = nul
 
+// The six phases of a track, as its header names them, and its status in words: the list's own group, and what is asked of the person.
+export const PHASES = ["Design", "Plan", "Build", "Review", "Merge", "Live"];
+export const statusWords = (row) => { const { group } = row.t.status, [, label] = GROUPS.find(([k]) => k === groupKey(row)); return group === "needs" ? ["Needs you", label === "Other" ? null : label] : [group === "done" ? "Done" : label, null]; };
+// The 24 pieces of an activity as texts: the time, then what happened in it. a: { step, end (seconds), tools, failed, waiting, commits }.
+export const bucketsOf = (a) => a.tools.map((n, i) => { const at = (k) => new Date((a.end - (24 - k) * a.step) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), some = (k, one) => (k ? `${k} ${one}${k === 1 ? "" : "s"}` : null), waited = Math.round(a.waiting[i] / 60);
+  return at(i) + " to " + at(i + 1) + ": " + ([some(n, "tool"), a.failed[i] ? a.failed[i] + " failed" : null, some(a.commits[i], "commit"), waited ? `waited ${waited} min for you` : null].filter(Boolean).join(", ") || "quiet"); });
+
 // What the open tab of a track says when it has nothing to show, or null when it has something. The one place that decides it, so a tab is never blank. d: GET /api/track's data.
```

```js task-4-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","east 32 px) is drawn","east 32 px, and 44 px on a phone) is drawn"],
  ["home/AGENTS.md","er 32 px, or a key row ","er 32 px, a key row "],
  ["home/AGENTS.md","m or wraps (it draws","m or wraps, a chat log under 120 px high or a reply box that is not on the screen (also at 390 x 500 px, a phone with its keyboard up), and on a phone any target of a track under 44 px (it draws"],
  ["home/AGENTS.md","for good. The Track page follows `GET /events?at=track` the same way and gets `/api/tra","for good. A page with an open track follows `GET /events?at=track` in its place (`streamOf` in `logic.js`; one stream, whose digest has Home's data too) and gets `/api/home` and `/api/tra"],
  ["home/AGENTS.md"," is open, Home swaps nothing (an op"," is open, that part of the page swaps nothing and shows the `New data` pill (an open Reply box alone holds nothing back). The list and the open track are two parts and wait each alone (`isBusy(part)`, `pending` and `pendingTrack` in `main.js`): of a track only its questions and buttons wait (`rail` in its data), its tab and its header still change, and"," a chat box or"],
  ["home/AGENTS.md"," data back, and the rail alone waits for New data while a field in it is in use (the pane's data and the tabs still change). The Back"," data back. The Back"],
  ["home/AGENTS.md","ute timer on every page but a track (the rail shows the count). A repos","ute timer (the rail shows the count, beside a track too). A repos"],
  ["home/AGENTS.md","ed works. The page is two columns: the tab's content, and a rail drawn from `trackState`; when the track container is under 820 px it is one column with a strip. The chat","ed works. `Track` in `views.js` draws an open track inside the shell of the lists, with the rail beside it: the header (repository, branch, title, the status with the list's own words and icon, the six phases), the tabs (a tablist of links; the open one is in the address), the tab's content, the facts (what is linked, where it runs, the last change) and a foot with the Reply box. It has two frames and is one component: `page`, alone in the place of the list (no list and no floating bars; the way back leads to the list the person came from, with its filter and grouping), and `peek`, beside the list. The card (`Card`) has the state, what is asked and the row's buttons, by the list's own `Ask` and `Acts`: it is on the Overview, and on every other tab while the track waits for the person. When the frame is 900 px or wider the facts are a column of their own, else they are the end of the Overview (`TRACK_CSS`, container `track`). Inside `.track` the older colour names (`--bg`, `--fg`, …) are set to the list's colours once, so the chat, the editor and the markdown need no colours of their own there. What stands in place of the track while it loads, when its load failed, when it is gone and for a row with no track is `trackScreen` in `logic.js`: never blank, never another track's data; a track that is gone shows the texts that were typed on it (`typed.of`). While the person sees less than 640 px of height (`low`, from `visualViewport`: a phone held sideways, or its keyboard is up) the card over an open chat is one line, what is asked and its choices, that a tap opens (`foldSays`), the phases go and the chat's box is one line; a card that has the focus stays open. The page ends above a phone's keyboard (`--kb`). The chat"],
  ["home/AGENTS.md","s and the Track rail draw loop","s and the header of an open track draw loop"],
  ["home/app/chat.js","next one.\nconst draf","next one.\nexport const draf"],
  ["home/app/chat.js","crollTop;\n  log.onsc","crollTop;\n  log.tabIndex = -1; // a click in the log gives it the keys that scroll\n  log.onsc"],
  ["home/app/chat.js","ass=\"tpane\" hidden=$","ass=\"tpane\" tabindex=\"-1\" hidden=$"],
  ["home/app/icons.js","6-6\\\"/>\",\n  \"circle-","6-6\\\"/>\",\n  \"chevron-left\": \"<path d=\\\"m15 18-6-6 6-6\\\"/>\",\n  \"expand\": \"<path d=\\\"M15 3h6v6\\\"/><path d=\\\"m21 3-7 7\\\"/><path d=\\\"M9 21H3v-6\\\"/><path d=\\\"m3 21 7-7\\\"/>\",\n  \"circle-"],
  ["home/app/main.js"," listTitle } from \"."," listTitle, PEEK_MIN, openOf, frameOf, toClosed, rowAt, trackScreen, chatShown, streamOf } from \"."],
  ["home/app/main.js","irm, Start, Track } from \"./views.js\";\nimport { t","irm, Start } from \"./views.js\";\nimport { drafts as chatDrafts } from \"./chat.js\";\nimport { t"],
  ["home/app/main.js","l: loading). pending: newer data of the page on screen (Home or the track), held while a person types. start: t","l: loading, or it is gone). gone: the server said that it is not there. lostTrack: its last read failed. pending, pendingTrack: newer data of Home and of the track, each held while a person types in its own part. start: t"],
  ["home/app/main.js","last fetch, or the track's, failed.\n/","last fetch failed.\n/"],
  ["home/app/main.js","ck: null, pending: null, st","ck: null, gone: false, lostTrack: false, pending: null, pendingTrack: null, st"],
  ["home/app/main.js","() => {};\n// The tab","() => {};\nconst wide = matchMedia(`(min-width:${PEEK_MIN}px)`), widthNow = () => (wide.matches ? PEEK_MIN : 0); // frameOf's width\nconst baseOf = (route) => (route.page === \"start\" ? listRoute(state.under) : route), openNow = () => openOf(baseOf(state.route)); // a dialog lies over the last list, and over the track that is open beside it\n// The tab"],
  ["home/app/main.js","> {\n  if (route.page === \"track\") return ","> {\n  if (frameOf(route, widthNow()) === \"page\") return "],
  ["home/app/main.js"," true\n};\n\nconst onTrack = () => state.route.page === \"track\";\n\n// A field"," true\n};\n\n// A field"],
  ["home/app/main.js","kMap();\n// menus: which open menus ","kMap();\n// part: the list (.hmain) or the open track (.track); new data waits for each alone. menus: which open menus in it count.\n// Only a field that can lose something counts: the Backlog's search box never did, and new data never draws the chat's"," box or the ed"],
  ["home/app/main.js","isBusy = (menus) => ","isBusy = (part, menus) => "],
  ["home/app/main.js","lectorAll(onTrack() ? \"aside.rail :is(input, textarea)\" : \"input, textarea\")].filter((f) => !f.closest(\".dlg, .hsearch\")).map((f","lectorAll(part + \" :is(input, textarea)\")].filter((f) => !f.closest(\".hsearch, .chatbox, .docedit\")).map((f"],
  ["home/app/main.js","lectorAll(menus).len","lectorAll(part + \" \" + menus).len"],
  ["home/app/main.js","ames none\nconst repoNow = () => state.route.params.repo ?? first;\nconst isEl","ames none\nconst isEl"],
  ["home/app/main.js","elsewhere(route, state.route, first","elsewhere(baseOf(route), baseOf(state.route), first);\n// Where a form was sent from (leftPlace). track: it stands in the open track, whose place is its worktree. A"," list's filter"],
  ["home/app/main.js","s the same\nconst load = (auto = false) => (onTrack() ? loadTrack(auto) : loadHome(auto));\nconst loa","s the same.\nconst placeNow = (track = false) => (track ? { page: \"track\", repo: state.track?.place.repo, path: openNow()?.path } : { page: state.route.page, repo: undefined, path: undefined });\nconst load = (auto = false) => Promise.all([loadHome(auto), loadTrack(auto)]); // a page that shows a track has the list or the rail beside it\nconst loa"],
  ["home/app/main.js"," > applied && !isElsewhere(at)) { failed"," > applied) { failed"],
  ["home/app/main.js"," < applied || isElsewhere(at)) return;\n"," < applied) return;\n"],
  ["home/app/main.js","& isBusy(\"details.me","& isBusy(\".hmain\", \"details.me"],
  ["home/app/main.js",") && !auto) { // its",") && !auto && state.route === at) { // its"],
  ["home/app/main.js","});\n};\n\n// An answer for a tab the ","});\n};\n\n// The open track has its own numbers. An answer for a track or a tab that the person has left is dropped too.\nlet askedT = 0, appliedT = 0;\nconst loadTrack = async (auto = false) => {\n  const which = () => { const o = openNow(); return o?.path ? JSON.stringify([o.path, o.tab, o.edit]) : null; }, at = which();\n  if (!at) return;\n  const n = ++askedT, { repo, path, tab, edit } = openNow(), root = state.route.page === \"track\" ? repo : null",";\n  const q = "],
  ["home/app/main.js",".entries({ repo, pat",".entries({ repo: root ?? rowAt(state.home, path)?.root ?? repo, pat"],
  ["home/app/main.js","[, v]) => v !== undefined));\n  let r, d","[, v]) => v != null));\n  let r, d"],
  ["home/app/main.js","  if (n > applied && state.route === route) { failed = true; update({ dlgFailed: true });","  if (n > appliedT && which() === at) { update({ lostTrack: true });"],
  ["home/app/main.js","  if (n < applied || state.route !=","  if (n < appliedT || which() !== at) return;\n  appliedT = n;\n  if (r.status === 404) return update({ gone: true, track: null, pendingTrack: null, lostTrack: false }); // its page says so; what was typed on it is kept, and shown there\n  if (!root) first ??","= data.place.r"],
  ["home/app/main.js","& isBusy(\"details.reply[open], details.menu.pick[open]\"); // only the rail waits: its form","& isBusy(\".track\", \"details.menu.pick[open]\"); // only its questions and buttons wait: its form"],
  ["home/app/main.js","} : data, pending: held ? data : null, dlgFailed: false })","} : data, pendingTrack: held ? data : null, gone: false, lostTrack: false })"],
  ["home/app/main.js","lViewport, keyboard = ({ type }) => {\n  documen","lViewport, LOW = 640; // px of what the person sees: under it an open chat has no room for an open card and the phases (Track's low)\nconst lowNow = () => (seen ? seen.height * seen.scale : innerHeight) < LOW; // a page that is zoomed in shows less of it and is not low\nlet low = lowNow();\nconst keyboard = ({ type }) => {\n  if (low !== lowNow()) { low = !low; update({}); }\n  documen"],
  ["home/app/main.js","> { const { path, tab, edit } = route.params; return route.page === \"track\" && !edit && typed.edits(path, tab) ? { .","> { const o = openOf(route); return o?.path && !o.edit && typed.edits(o.path, o.tab) ? { ."],
  ["home/app/main.js"," = route;\n  if (moved) { closeGone?.(); closeGone = null; }\n  const di"," = route;\n  const di"],
  ["home/app/main.js","rm: null, pending: null, track: null, dlgFailed: false }); else { update({ route, ...(page === \"track\" ? { pending: null } : {}) }); closeConfirm(); } // a track's h","rm: null, track: null, gone: false, lostTrack: false, pendingTrack: null }); else { update({ route, pendingTrack: null }); closeConfirm(); } // the track's h"],
  ["home/app/main.js","this tab's, and the rail's\n  if (moved || failed || page === \"track\") load(); // failed: the same repository again is a retry. track: another tab, or the same one again\n  else if","this tab's\n  loadTrack(); // another track, another tab, or the same one again\n  if (failed || !state.home || (moved && !openNow())) loadHome(); // failed: the same address again is a retry\n  else if"],
  ["home/app/main.js"," placeNow();\n  if (d"," placeNow(true);\n  if (d"],
  ["home/app/main.js"," placeNow())) return"," placeNow(true))) return"],
  ["home/app/main.js",");\n  const at = placeNow(), from = at.repo ?? state.home?.here?.root, confirm =",");\n  const confirm ="],
  ["home/app/main.js","irm : null, request ","irm : null, track = confirm ? confirm.track : !!form.closest(\".track\"), at = placeNow(track), from = at.repo ?? state.home?.here?.root, request "],
  ["home/app/main.js"," }\n  const next = an"," }\n  const base = baseOf(state.route), next = an"],
  ["home/app/main.js"," placeNow(), openCon"," placeNow(track), openCon"],
  ["home/app/main.js","m, route: state.route, under: listRout","m, route: track ? { page: \"track\", params: { repo: at.repo } } : state.route, under: track ? toClosed(base, state.under) : listRout"],
  ["home/app/main.js","m, request } });\n  e","m, request, track } });\n  e"],
  ["home/app/main.js","f (isBusy(\"details.m","f (isBusy(\".hmain\", \"details.m"],
  ["home/app/main.js","ast);\n};\n\n// The address of the str","ast);\n};\n\n","let live = nul"],
  ["home/app/main.js"," null; // \"<track>|<chat id>\" of the chat whose tab was shown\nfunction "," null; // chatShown's: the chat that is mounted\nfunction "],
  ["home/app/main.js","n, track, pending, start, p","n, track, gone, lostTrack, pending, pendingTrack, start, p"],
  ["home/app/main.js","treamOf({ route, home, track });\n  ","treamOf({ home, track }), base = route.page === \"start\" ? listRoute(under) : route, at = openOf(base);\n  chatOpen = chatShown(chatOpen, track)",";\n  useEffect("],
  ["home/app/main.js","ar();\n    systemDark.addEventL","ar();\n    for (const m of [systemDark, wide]) m.addEventL"],
  ["home/app/main.js","if (failed || live?.","if (failed || state.lostTrack || live?."],
  ["home/app/main.js","e.OPEN || (!onTrack() && state.home?.up === false)) load(tru","e.OPEN || state.home?.up === false) load(tru"],
  ["home/app/main.js","ood\n      if (!onTrack()) loadBacklo","ood\n      loadBacklo"],
  ["home/app/main.js","ctorAll(\".twork, .tpane\")) e.scrollTop = 0; }, [track?.pla","ctorAll(\".tbd, .tpane\")) e.scrollTop = 0; }, [track?.place.track, track?.pla"],
  ["home/app/main.js","t, list = listRoute(","t, list = isList(base.page) ? base : listRoute("],
  ["home/app/main.js"," focus.\n  return html`<div id=\"page"," focus.\n  const open1 = at && { route: base, frame: frameOf(base, widthNow()), under, screen: trackScreen({ path: at.path, data: track, gone, failed: lostTrack }), data: track, opened: !!chatOpen, low, fold: low && !document.activeElement?.closest(\".tcd\"), kept: gone ? [...typed.of(at.path), chatDrafts.get(at.path)].filter(Boolean) : [], onToast: say, onChanged: () => load(true) };\n  return html`<div id=\"page\">","<${Lists} at=$"],
  ["home/app/main.js","emeNow()} />`}</div>\n   ","emeNow()} track=${open1} /></div>\n   "],
  ["home/app/main.js","asts} />${pending && !dialo","asts} />${(pending || pendingTrack) && !dialo"],
  ["home/app/main.js"," update({ [onTrack() ? \"track\" : \"home\"]: state.pending, pending: null })}>New d"," update({ ...(pending ? { home: pending, pending: null } : {}), ...(pendingTrack ? { track: pendingTrack, pendingTrack: null } : {}) })}>New d"],
  ["home/app/taps.js","pen form, main.track for","pen form, .track for"],
  ["home/app/taps.js"," null; },\n    // Tru"," null; },\n    // The texts that a person typed on a track, for the page that says it is gone: not the fields that only go with them.\n    of: (track) => kept.keys().filter((k) => { const [form, name, picked] = JSON.parse(k); return picked === null && ![\"base\", \"branch\", \"file\"].includes(name) && JSON.parse(form).some((p) => p?.[0] === \"track\" && p[1] === track); }).map((k) => kept.get(k)).filter((v) => v.trim()),\n    // Tru"],
  ["home/app/views.js","screenOf, startOff, ","screenOf, rowAt, startOff, "],
  ["home/app/views.js"," startSays, tabEmpty"," startSays, listRoute, openOf, frameOf, toTab, toFull, toClosed, statusWords, bucketsOf, PHASES, tabEmpty"],
  ["home/app/views.js","t is drawn.\nexport c","t is drawn. track: what Track takes, when one is open: beside the list, or in its place (frame \"page\"). The rail then filters by the track's repository.\nexport c"],
  ["home/app/views.js"," \"light\", now = Date"," \"light\", track = null, now = Date"],
  ["home/app/views.js","id once\n  return html`<div class=\"hm\"><${ViewRail} at=${at} repo=${repo} home=${home} backlogs=${backlogs} theme=${theme} /><div class","id once\n  const page = track?.frame === \"page\", row = track && rowAt(home, openOf(track.route)?.path), root = track?.data?.t.repo?.root ?? row?.t.repo?.root ?? null, own = page ? { view: at.view, repo: root, group: at.group, needs: false } : at;\n  const list = page ? null : html`<div class"],
  ["home/app/views.js","ain></div><${ViewBar","ain></div>`;\n  return html`<div class=${\"hm\" + (track ? page ? \" pg\" : \" pk\" : \"\")}><${ViewRail} at=${own} repo=${page ? root : repo} home=${home} backlogs=${backlogs} theme=${theme} />${list}${track ? html`<${Track} key=\"track\" ...${track} row=${row} icon=${home?.repos.find((r) => r.root === root)?.icon ?? null} />` : null}${page ? null : html`<${ViewBar"],
  ["home/app/views.js","=${off} /></div>`;\n}","=${off} />`}</div>`;\n}"],
  ["home/app/views.js","iv>`;\n\n// The Track page (GET /api/","iv>`;\n\n// --- An open track (GET /api/track): beside the list (frame \"peek\") or alone (frame \"page\"). One component for both. Its CSS is TRACK_CSS in page.js; class names that are its own start with t. ---\n// route: the address, from which every link here is made (toTab, toFull, toClosed in logic.js). place: { repo, track, tab }, where a tap comes back to.\nexport const Tabs = ({ tabs, route }) => html`<div class=\"tabs\" role=\"tablist\" aria-label=\"Track","\">${tabs.map(("],
  ["home/app/views.js","ey=${key} href=${trackHref(place, { tab: key })} class=${on ? \"on\" : null}>${label}","ey=${key} role=\"tab\" href=${hrefOf(toTab(route, key))} class=${on ? \"on\" : null} aria-selected=${on ? \"true\" : \"false\"} tabindex=${on ? \"0\" : \"-1\"}>${label}"],
  ["home/app/views.js","}</a>`)}</nav>`;\n\nconst Lin","}</a>`)}</div>`;\nconst Line = ({ line: l }) => html`<div class=\"row dense\"><span class=\"ref\">${l.ref}</span><span class=\"t\">${l.title}</span><span class=\"meta\">${l.meta}</span><${Out} url=${l.url} label=\"Open on GitHub\" /></div>`;\n// The document editor. text and base are defaultValue: main.js keeps what is typed, and moves the base only with the sent text (a save with newer typing). back: the address with the editor closed.\nexport const Doc = ({ edit, place, back }) => html`<form key=${edit.file} method=\"post\" action=\"/doc\" class=\"docedit\"><${Hidden} fields=${{ repo: place.repo, track: place.track, tab: place.tab, file: edit.file, branch: edit.branch }} /><input type=\"hidden\" name=\"base\" defaultValue=${edit.base} /><div class=\"line dbar\"><span class=\"grow\"></span><a href=${back} class=\"btn secondary\">Cancel</a><button class=\"primary\">Save</button></div><p class=\"meta\">The document and its original version are each limited to 1 MiB UTF-8.</p><textarea name=\"text\" aria-label=${\"Text of \" + edit.file} rows=\"30\" spellcheck=\"false\" defaultValue=${edit.text}></textarea></form>`;\nconst Nil = ({ name, title, text, children }) => html`<div class=\"hnil\" data-empty=${name}><b>${title}</b>${text ? html`<p>${text}</p>` : null}<div class=\"do\">${children}</div></div>`;\n// A plan's tasks: done, the one it is at, and to come.\nconst Tasks = ({ list }) => { const at = list.findIndex((k) => !k.done);\n  return html`<ol class=\"ttk\">${list.map((k, i) => html`<li key=${k.n} class=${k.done ? \"dn\" : i === at ? \"now\" : null} aria-current=${i === at ? \"step\" : null}>${k.done ? html`<${Icon} name=\"check\" />` : html`<i></i>`}<span>${k.done ? html`<span class=\"sr\">Done: </span>` : null}${k.title}</span></li>`)}</ol>`; };\nconst CHECKS = [[\"passed\", \"c-passed\"], [\"failed\", \"c-failed\"], [\"running\", \"\"]];\nconst Checks = ({ checks }) => { const list = CHECKS.filter(([k]) => checks?.[k] > 0); return list.length ? html`<span class=\"tck\">${list.map(([k, cls], i) => html`${i ? \", \" : \"\"}<span class=${cls}>${checks[k]} ${k}</span>`)}</span>` : null; };\nconst Block = ({ title, more = null, children }) => html`<section class=\"tbl\"><h3>${title}${more ? html`<small>${more}</small>` : null}</h3>${children}</section>`;\n// The last commits. The first one is the track's latest change.\nconst Recent = ({ log, none }) => html`<${Block} title=\"Recent work\">${log.length ? html`<ul class=\"trc\">${log.map((c) => html`<li key=${c.hash}><span>${c.subject}</span><small>${c.when}, <code>${c.hash}</code></small></li>`)}</ul>` : html`<p class=\"tno\">${none}</p>`}</${Block}>`;\n// The activity strip, large: the list's own drawing, and over it one field for each 5 minutes that says what happened in it, under a pointer or after a tap.\nconst KEY = [[\"work\", \"worked\"], [\"quiet\", \"quiet\"], [\"wait\", \"waited for you\"], [\"commit\", \"commit\"], [\"failed\", \"failed\"]];\nconst Strip = ({ activity: a }) => html`<${Block} title=\"Last 2 hours\">${a ? html`<div class=\"tsp\" role=\"group\" aria-label=${activitySays(a)}><${Trace} activity=${a} bars=${4} />${bucketsOf(a).map((text, i) => html`<i key=${i} tabindex=\"-1\"><span>${text}</span></i>`)}</div><p class=\"tax\" aria-hidden=\"true\"><span>2 hours ago</span><span>1 hour ago</span><span>now</span></p><p class=\"tky\" aria-hidden=\"true\">${KEY.map(([k, word]) => html`<span><svg viewBox=\"0 0 8 8\" width=\"8\" height=\"8\"><path class=${\"x-\" + k} d=${k === \"failed\" ? \"M1 1l6 6M7 1l-6 6\" : k === \"commit\" ? \"M3 1h2v6h-2z\" : \"M0 0h8v8h-8z\"} /></svg>${word}</span>`)}</p>` : html`<p class=\"tno\">No activity in the last 2 hours.</p>`}</${Block}>`;\n\nconst Lin"],
  ["home/app/views.js","lock}>`;\n\nconst Line = ({ line: l }","lock}>`;\n\n// What the open tab shows. empty: tabEmpty's words, when there is nothing."," steps: the ro"],
  ["home/app/views.js","Pane = ({ pane, place, steps, picks","Pane = ({ data: d, route, steps, empty = null }) => {\n  const { pane, place, picks } = d, tab = (key, edit) => hrefOf(toTab(route, key, edit)), { state: s, log } = d.rail;\n  if (empty) return html`<${Nil} name=${empty.key} title=${empty.title} text=${empty.text}",">${empty.step "],
  ["home/app/views.js","t.href ?? trackHref(place, { tab: empty.act.tab })}>${empty.act.label}</a></div></div>`;\n  const","t.href ?? tab(empty.act.tab)}>${empty.act.label}</a></${Nil}>${empty.key === \"chat\" ? html`<${Recent} log=${log} none=${s.commit.empty} />` : null}`;\n  const"],
  ["home/app/views.js",".html} />`;\n  const tasks = pane.tasks?.map((k) => html`<${Line} key=${k.n} line=${{ ref: `${k.done ? \"✓\" : \"○\"} T${k.n}`, title: k.title, meta: \"\" }} />`);\n  if (pa",".html} />`, tasks = pane.tasks?.length ? html`<${Tasks} list=${pane.tasks} />` : null;\n  if (pa"],
  ["home/app/views.js","\") return tasks;\n  if (pa","\") return html`<div class=\"tov\"><${Block} title=\"Plan\" more=${d.t.plan ? d.t.plan.done + \" of \" + d.t.plan.total : null}>${tasks ?? html`<p class=\"tno\">${s.plan.empty ?? (d.tabs.find((x) => x.key === \"plan\").empty ? \"The text of the plan is not in this worktree.\" : \"The plan lists no tasks.\")}</p>`}${d.tabs.find((x) => x.key === \"plan\").empty ? null : html`<a class=\"hlink\" href=${tab(\"plan\")}>Read the plan</a>`}</${Block}><${Strip} activity=${d.t.activity} /><${Recent} log=${log} none=${s.commit.empty} /></div>`;\n  if (pa"],
  ["home/app/views.js","=${place} />` : pane.editable ? html`<div class=\"row\"><a href=${trackHref(place, { edit: \"1\" })} class=\"btn secondary\">Edit</a></div>` : null}","=${place} back=${tab(place.tab)} />` : pane.editable ? html`<p class=\"ted\"><a href=${tab(place.tab, \"1\")} class=\"btn secondary\">Edit</a></p>` : null}"],
  ["home/app/views.js","ne.row} />${text}`;\n","ne.row} /><p class=\"tpr\">${s.pr.state}${s.pr.review ? \", \" + s.pr.review.toLowerCase() : \"\"}${Object.values(s.pr.checks ?? {}).some(Boolean) ? html` · <${Checks} checks=${s.pr.checks} />` : null}${typeof s.pr.ahead === \"number\" ? ` · ${plural(s.pr.ahead, \"commit\", \"commits\")} ahead of main` : \"\"}</p>${text}`;\n"],
  ["home/app/views.js","null;\n};\n\nconst Section = ({ title,","null;\n};\n\n// What is linked, where it runs and when it last changed: a column of its own when the page has room for it, else the end of the Overview (CSS).\nconst Facts = ({ data: { t, rail: { state: s } }, route }) => { const tab = (key) => hrefOf(toTab(route, key)), { place, model } = whereOf(t), { pr } = s;\n  return html`<aside class=\"tfx\" tabindex=\"-1\" aria-label=\"Facts\"><${Block} title=\"Linked\"><dl><dt>Issue</dt><dd>${t.issue ? html`<a href=${tab(\"issues\")}>#${t.issue}</a>` : \"none\"}</dd><dt>PR</dt><dd>${pr.empty ? \"none\" : html`<a href=${tab(\"pr\")}>#${pr.number}</a> ${pr.state.toLowerCase()}${pr.review ? \", \" + pr.review.toLowerCase() : \"\"} <small><${Checks} checks=${pr.checks} /></small>`}</dd><dt>Branch</dt><dd>${t.branch}${typeof pr.ahead === \"number\" ? html` <small>${plural(pr.ahead, \"commit\", \"commits\")} ahead of main</small>` : null}</dd></dl></${Block}>\n<${Block} title=\"Runs in\"><p>${[place, model].filter(Boolean).join(\", \") || s.emptyAgents}${place ? html` <small>${t.runs.where === \"sandbox\" ? \"Sandboxed\" : \"Full access\"}</small>` : null}</p",">${s.agents.ma"],
  ["home/app/views.js","address}><span class=${\"rtone t-\" + a.tone}></span> <b>${a.addr","address}><b>${a.addr"],
  ["home/app/views.js","/p>`)}</${Section}>\n<${Section} tit","/p>`)}</${Block}>${s.since ? html`<p class=\"tno\">${s.since}</p>` : null}</aside>`; ","};\n\n// data: n"],
  ["home/app/views.js","`; };\n\n// data: null while it loads. back: the address of the list the person came from. retry: the address of this view, for a failed load.\n// The c","`; };\n\n// What the track needs from the person, or what it does now: the words, what is asked (the list's own Ask) and the row's buttons (its own Acts).\n// What the header says already is not said again; with nothing else to say there is no card.\n// fold: over a chat in a low window the card is one line, what is asked and its choices, and a tap opens it. Everywhere else it is open and has no such line (CSS).\nconst foldSays = (ask, title) => { const q = ask?.requests?.[0], picks = q?.permission || ask?.approve ? [\"Allow\", \"Deny\"] : q?.questions?.[0]?.choices.map((c) => c.label) ?? ask?.reply?.questions[0]?.options ?? []; return (title ?? \"What it needs\") + (picks.length ? \": \" + picks.join(\" / \") : \"\"); };\nconst Card = ({ data: d, ask, mine, fold = false }) => { const { state: s, acts, deliveries } = d.rail, title = s.headline === statusWords(d)[0] ? null : s.headline, why = s.text && s.text !== title && !(d.t.line && s.text.endsWith(d.t.line)) ? s.text : null;\n  return title || why || ask || acts.length || deliveries.length ? html`<details class=\"tfo\" open=${!fold}><summary><span class=\"ell\">${foldSays(ask, title ?? why)}</span><${Icon} name=\"chevron-down\" /></summary><section class=\"tcd\">${title ? html`<h3>${title}</h3>` : null}${why ? html`<p class=\"why\">${why}</p>` : null}${deliveries.map((text) => html`<${Note} text=${text} />`)}${ask ? html`<${Ask} ask=${ask} place=${d.place} />` : null}${acts.length ? html`<${Acts} row=${{ acts }} picks=${d.picks} repo=${d.place.repo} you=${mine && !ask} />` : null}</section></details>` : null; };\nconst Phases = ({ t: { phase, status } }) => (phase ? html`<ol class=\"tph\" aria-label=\"Phases\">${PHASES.map((name, i) => html`<li key=${name} class=${i < phase.at ? \"dn\" : i === phase.at ? \"now g-\" + status.group : null} aria-current=${i === phase.at ? \"step\" : null}>${i === phase.at ? phaseWord(phase) : name}</li>`)}</ol>` : null);\n\n// screen: trackScreen's. data: GET /api/track's, null while it loads. row: the track's row of Home, whose title and status stand here until then. icon: its repository's. under: the address of the list that a page goes back to. kept: the texts that a person typed on a track that is gone.\n// low: the window is low (a phone held sideways, or its keyboard is up), so a chat gets the room of the phases and of its second line. tabindex -1: what is clicked takes the focus, and the keys that scroll are then its own (onKey in main.js).\n// The c"],
  ["home/app/views.js"," (opened: main.js remembers that for this track and chat), not before:\n// each mounted chat holds a stream open, and a browser gives one address 6. onToast,"," (opened: chatShown in logic.js), not before. onToast,"],
  ["home/app/views.js","rack = ({ data: d, back = \"/\", failed = false, retry, opened = false, ","rack = ({ route, frame = \"page\", under = \"/\", screen, data: d = null, row = null, icon = null, kept = [], opened = false, low = false, fold = false, "],
  ["home/app/views.js","{\n  const bar = html`<header class=\"bar\"><a href=${back} class=\"btn secondary\">← Home</a><h1 tabindex=\"-1\">${d?.title ?? \"Track\"}</h1>${d ? html`<span class=\"sub\">${d.sub}</span>` ","{\n  const page = frame === \"page\", back = toClosed(route, under), close = hrefOf(back), known = screen.kind === \"track\" || screen.kind === \"loading\", t = known ? d?.t ?? row?.t ?? null : null, title = known ? d?.title ?? row?.title ?? \"Track\" : \"Track\";\n  const name = VIEWS.find(([v]) => v === back.page)[1], words = t && statusWords({ t }), mark = t && iconOf({ t });\n  const head = html`<header class=\"thd\"><div class=\"tl\">${page ? html`<a class=\"tbk\" href=${close} aria-label=${\"Back to \" + name}><${Icon} name=\"chevron-left\" />${name}</a>` : null}${t?.repo ? html`${icon ? html`<${Icon} name=${icon} />` : null}<b>${t.repo.label}</b>` : null}${t ? html`<span class=\"hbr ell\">${t.branch}</span>` "],
  ["home/app/views.js",">` : null}</header>`;\n  if (!d) ret",">` : null}${page ? null : html`${screen.kind === \"track\" ? html`<a class=\"btn icon\" href=${hrefOf(toFull(route, d.place.repo))} title=\"Open full page\" aria-label=\"Open full page\"><${Icon} name=\"expand\" /></a>` : null}<a class=\"btn icon\" href=${close} title=\"Close\" aria-label=\"Close\"><${Icon} name=\"x\" /></a>`}</div>\n<${page ? \"h1\" : \"h2\"} class=\"ttt\" tabindex=\"-1\">${title}</${page ? \"h1\" : \"h2\"}>${words ? html`<p class=${\"tst g-\" + t.status.group}>${mark ? html`<${Icon} name=${mark} />` : null}<b>${words[0]}</b>${words[1] ? html`<span>${words[1]}</span>` : null}<span class=\"tln\">${t.line}</span></p><${Phases} t=${t} />` : null}</header>`;\n  const box = (more, rest) => html`<section class=${\"track \" + frame + more + (low ? \" low\" : \"\")} tabindex=\"-1\" role=${page ? \"main\" : \"complementary\"} aria-label=\"Track\">${head}${rest}</section>`;\n  if (screen.kind === \"loading\") return box(\"\", html`<div class=\"tbd\"><div class=\"tpane\" aria-busy=\"true\"><span class=\"sr\">Loading</span><div class=\"wbones\" aria-hidden=\"true\"><i></i><i></i><i></i></div></div></div>`);\n  if (screen.kind !== \"track\") return box(\"\", html`<div class=\"tbd\"><div class=\"tpane\" tabindex=\"-1\"><${Nil} name=${screen.kind} title=${screen.title} text=${screen.text}>${screen.kind === \"failed\" ? html`<a class=\"hb key\" href=${hrefOf(route)}>Try again</a>` : null}<a class=\"hlink\" href=${close}>${page ? \"Back to \" + name : \"Close\"}</a></${Nil}>${screen.kind === \"gone\" && kept.length ? html`<${Block} title=\"What you typed here\">${kept.map((text, i) => html`<textarea key=${i} readonly rows=\"4\" aria-label=\"What you typed here\">${text}</textarea>`)}</${Block}>` : null}</div></div>`);\n  const { ask } = d.rail, asks = ask && (ask.requests || ask.approve || ask.reply?.questions.length) ? ask : null, mine = needsMe({ t }) || !!asks || d.rail.deliveries.length > 0, chat = d.pane.kind === \"chat\", empty = tabEmpty(d)",";\n  const step"],
  ["home/app/views.js","s\n  const empty = tabEmpty(d);\n  re","s\n  const talks = chat && !empty, card = d.place.tab === \"overview\" || (mine && !d.pane.edit) ? html`<${Card} data=${d} ask=${asks} mine=${mine} fold=${talks && fold} />` : null;\n  return box(\" t-\" + d.place.tab + (talks ? \" talks\" : \"\"), html`<${Tabs} tabs=${d.tabs} route=${route} /><div class=\"tbd\" role=\"tabpanel\" aria-label=${d.tabs.find((x) => x.on).label}>${page ? html`${d.refreshing ? html`<i id=\"loading\" hidden></i>` : null}` : null}<div class=\"tpane\" tabindex=\"-1\">${page ? html`<${CodeWarning} changed=${d.codeChanged} />` : null}","${d.error ? ht"],
  ["home/app/views.js",">` : null}<${Pane} pane=${d.pane} place=${d.place} steps=${steps} picks=${d.picks} empty=${empty} /></div>`}${d.chat && (opened || d.pane.kind === \"chat\") ? html`<",">` : null}${card}${talks ? null : html`<${Pane} data=${d} route=${route} steps=${steps} empty=${empty} />`}</div>${d.chat && (opened || chat) ? html`<"],
  ["home/app/views.js"," hidden=${d.pane.kind !== \"chat\"} onToast="," hidden=${!chat} onToast="],
  ["home/app/views.js","` : null}</div><${Rail} data=${d} /></div></main>`;\n};\n\n// -","` : null}<${Facts} data=${d} route=${route} /></div>${ask && !asks && !talks && !d.pane.edit ? html`<div class=\"tft\"><${Ask} ask=${ask} place=${d.place} unfold=${true} /></div>` : null}`);\n};\n\n// -"],
  ["home/chat-page.js","21)}\") + \"\\n.chatbox","21)}\") + \"\\n.track{--ok:var(--f-runt);--oktx:var(--f-runt);--fail:var(--f-red);--failtx:var(--f-red);--live:var(--f-runt);--paper:var(--f-tone)}\\n.chatbox"],
  ["home/page.js","mns:232px minmax(0,1","mns:232px minmax(0,1fr);grid-template-rows:minmax(0,1"],
  ["home/page.js","ay:block}.htr.b2{displa","ay:block}.hrow .b2{displa"],
  ["home/page.js","n-width:0}.hopen .reply[open]{order:0}.hopen .reply[open]>summary{display:none}.hopen :is(butto","n-width:0}:is(.hopen,.tft) .reply[open]{order:0}:is(.hopen,.tft) .reply[open]>summary{display:none}:is(.hopen,.tcd,.tft,.tpane) :is(butto"],
  ["home/page.js","(--f-ink)}.hopen :is(butto","(--f-ink)}:is(.hopen,.tcd,.tft,.tpane) :is(butto"],
  ["home/page.js","-f-tone2)}.hopen :is(.you,","-f-tone2)}:is(.hopen,.tcd,.tft,.tpane) :is(.you,"],
  ["home/page.js","r(--f-pt)}.hopen :is(.you,","r(--f-pt)}:is(.hopen,.tcd,.tft,.tpane) :is(.you,"],
  ["home/page.js","-f-pcaph)}.hopen :is(input","-f-pcaph)}:is(.hopen,.tcd,.tft,.tpane) :is(input"],
  ["home/page.js","2px}}\n`;\n\n// The kit","2px}}\n`;\n\n// The open track, in the frames \"peek\" and \"page\" (Track in app/views.js). The chat, the editor and the markdown inside take the list's colours: the older names are set to them here, once.\n// In a page with room (900 px) the facts are a column of their own; else they are the end of the Overview.\nconst TRACK_CSS = `\n.track{--bg:var(--f-hi);--fg:var(--f-ink);--muted:var(--f-mid);--dim:var(--f-mute);--border:var(--f-line);--input:var(--f-edge);--raised:var(--f-tone);--hover:var(--f-hov);--surface:var(--f-plate);--link:var(--f-ink);--primary:var(--f-cap);--primary-fg:var(--f-capt);--blocked:var(--f-red);--done:var(--f-runt);display:flex;flex-direction:column;min-width:0;min-height:0;padding-bottom:0;background:var(--f-hi);container:track/inline-size}.track.page{--bg:var(--f-plate);background:var(--f-plate)}\n.thd{flex:none;padding:11px 20px 0}.tl{display:flex;align-items:center;gap:8px;min-height:28px}.tl b{flex:none;font-weight:700}.tl .i{width:20px;height:20px}.tl :is(.icon,.tbk) .i{width:16px;height:16px}.tl .icon{width:28px;height:28px;margin-right:-4px;padding:0;border:0;border-radius:4px;color:var(--f-mid)}.tl .icon:hover{background:var(--f-tone);color:var(--f-ink)}.tl .hbr{color:var(--f-mute)}.tbk{display:inline-flex;align-items:center;gap:3px;flex:none;min-height:28px;margin:0 10px 0 -4px;color:var(--f-mid);font-weight:500;text-decoration:none}.tbk:hover{color:var(--f-ink)}\n.ttt{margin:4px 0 6px;font:700 22px/1.14 var(--f-body);letter-spacing:-.028em;overflow-wrap:anywhere}.ttt:focus{outline:0}.tst{display:flex;align-items:flex-start;gap:7px;margin:0;color:var(--f-mute)}.tst .i{width:16px;height:16px;flex:none}.tst>:not(.tln,.i){flex:none}.tln{min-width:0;white-space:pre-line;overflow-wrap:anywhere}.tst b{font-weight:700;color:var(--f-ink)}.tst.g-needs b{color:var(--f-yout)}.tst.g-work b,.tst.g-wrap b{color:var(--f-runt)}.tst.g-stuck b{color:var(--f-red)}.tst b+span:not(.tln){color:var(--f-mid);font-weight:500}\n.tph{display:grid;grid-template-columns:repeat(6,1fr);gap:3px;margin:13px 0 0;padding:0;list-style:none}.tph li{display:grid;grid-template-rows:auto 13px;align-items:end;min-width:0;overflow:hidden;font-size:12px;font-weight:500;line-height:17px;white-space:nowrap;color:var(--f-mute)}.tph li::after{content:\"\";height:4px;border-radius:1px;background:var(--f-off)}.tph .dn{color:var(--f-mid)}.tph .dn::after{background:var(--f-edge)}.tph .now{color:var(--f-ink);font-weight:700}.tph .now::after{height:9px;border-radius:2px;background:var(--f-edge)}.tph .g-needs::after{background:var(--f-you);box-shadow:inset 0 0 0 1px var(--f-youl)}.tph .g-work::after{background:var(--f-run)}.tph .g-stuck::after{background:var(--f-red)}.tph .g-wrap::after{background:none;box-shadow:inset 0 0 0 1.5px var(--f-run)}\n.tabs{display:flex;flex:none;gap:17px;padding:10px 20px 0;overflow-x:auto;scrollbar-width:none}.tabs a{display:flex;align-items:center;gap:4px;flex:none;min-height:32px;color:var(--f-mute);font-weight:500;text-decoration:none;white-space:nowrap;box-shadow:inset 0 -2px transparent}.tabs a:hover{color:var(--f-ink)}.tabs .on{color:var(--f-ink);font-weight:700;box-shadow:inset 0 -2px var(--f-ink)}.tabs a:focus-visible{outline-offset:-2px}.tabs small{font-size:12px;font-weight:400;color:var(--f-mute)}\n.tbd{position:relative;flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;border-top:1px solid var(--f-line);scrollbar-color:var(--f-off) transparent;scrollbar-width:thin}.track .tpane{padding:15px 20px 14px}.track:not(.t-overview) .tfx{display:none}.tfx{padding:0 20px 14px}\n.talks .tbd{display:flex;flex-direction:column;overflow:hidden}.talks .tpane:has(.chatbox){flex:1;min-height:0;padding:0}.talks .tpane:not(:has(.chatbox)){flex:0 1 auto;max-height:45%;overflow:auto;padding-bottom:0}.talks .tpane:not(:has(.chatbox,.tcd,.note,[data-code-warning]:not([hidden]))){display:none}\n.track:focus,.track :is(.tpane,.tfx,.clog):focus{outline:0}.hm:is(.pg,.pk){height:calc(100dvh - var(--kb,0px))}.tfo>summary{display:none}\n.low.talks .tfo>summary{display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:44px;padding:0 12px;border-radius:5px;background:var(--f-plate);font-weight:700;list-style:none;cursor:pointer}.low.talks.page .tfo>summary{background:var(--f-hi)}.tfo[open]>summary .i{rotate:180deg}.low.talks .tcd{margin:0;border-radius:0 0 5px 5px}.low.talks .tfo h3{display:none}.low.talks .tpane:not(:has(.chatbox)){padding-top:8px}.low.talks .tpane:has(.tfo[open]){max-height:max(45%,170px)}\n.low.talks .ttt{margin:2px 0;font-size:17px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.low.talks .tabs{padding-top:0}\n.low .compose{flex-flow:row wrap;align-items:center;gap:6px 8px;padding-block:4px 8px}.low .compose>*{flex:1 0 100%}.low .compose>.shell{order:1;flex:1 1 300px;padding:0 4px}.low .compose>.stop{order:2;flex:1 0 auto}.low .compose>.endrow{order:3;flex:none;margin-left:auto}\n.low .shell form{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:0 4px}.low .thumbs{grid-column:1/-1}.low .keyrow{display:contents}.low .keyrow>:is(.keys,.hint,.sp,.mono){display:none}.low .attach{grid-area:2/1}.low .shell textarea{grid-area:2/2;min-height:44px;max-height:92px;padding-block:10px;background:none}.low .shell .round{grid-area:2/3}\n.tcd{display:flex;flex-direction:column;gap:10px;margin:0 -6px 18px;padding:13px 14px 15px;border-radius:5px;background:var(--f-plate)}.page .tcd{background:var(--f-hi)}.tcd h3{margin:0;font:700 14.5px/1.32 var(--f-body)}.tcd .why{margin:0;color:var(--f-mid);white-space:pre-line;overflow-wrap:anywhere}.tcd :is(.ask,.acts,.note),.tft .ask{padding:0}.tcd .acts{flex-wrap:wrap}.tcd .acts:not(:has(*)){display:none}.tcd .hints{margin:0}\n.tbl{margin:0 0 19px;min-width:0}.tbl h3{display:flex;align-items:baseline;gap:8px;margin:0 0 5px;font:700 13.5px/18px var(--f-body)}.tbl h3 small{font-size:12px;font-weight:400;color:var(--f-mute)}.tbl p{margin:0;overflow-wrap:anywhere}.tbl .hlink{margin-top:4px}.tbl textarea{margin-top:6px}.tno{color:var(--f-mute)}\n.ttk,.trc{display:grid;gap:4px;margin:0;padding:0;list-style:none;line-height:18px}.ttk li{display:grid;grid-template-columns:16px minmax(0,1fr);gap:7px;color:var(--f-mid);overflow-wrap:anywhere}.ttk .i{width:15px;height:15px;margin-top:1px;color:var(--f-runt)}.ttk i{width:5px;height:5px;margin:7px 5px;border-radius:50%;background:var(--f-off)}.ttk .dn{color:var(--f-mute)}.ttk .now{color:var(--f-ink);font-weight:700}.ttk .now i{width:10px;height:10px;margin:4px 3px;border-radius:2px;background:var(--f-edge)}.track:has(.tst.g-work) .now i{background:var(--f-run)}.track:has(.tst.g-needs) .now i{background:var(--f-you);box-shadow:inset 0 0 0 1px var(--f-youl)}.track:has(.tst.g-stuck) .now i{background:var(--f-red)}\n.trc{color:var(--f-mid)}.trc li{display:flex;gap:10px;justify-content:space-between}.trc span{min-width:0;overflow-wrap:anywhere}.trc small{flex:none;font-size:12px;color:var(--f-mute)}.trc li:first-child span{color:var(--f-ink)}\n.tsp{position:relative;display:grid;grid-template-columns:repeat(24,1fr);aspect-ratio:288/20;max-width:760px;margin-bottom:19px}.tsp .htr{display:block;position:absolute;inset:0;width:100%;height:100%}.tsp i{position:relative;z-index:1;outline:0;border-radius:2px}.tsp i:is(:hover,:focus){background:color-mix(in srgb,var(--f-ink) 12%,transparent)}.tsp i span{display:none;position:absolute;top:calc(100% + 2px);left:0;font-style:normal;font-size:12px;line-height:16px;white-space:nowrap;color:var(--f-ink)}.tsp i:nth-of-type(n+9) span{left:50%;translate:-50%}.tsp i:nth-of-type(n+17) span{left:auto;right:0;translate:none}.tsp i:hover span,.tsp:not(:has(i:hover)) i:focus span{display:block}.tsp:has(i:is(:hover,:focus))+.tax{visibility:hidden}\n.tax{display:flex;justify-content:space-between;max-width:760px;margin-top:-17px!important;font-size:12px;line-height:16px;color:var(--f-mute)}.tky{display:flex;flex-wrap:wrap;gap:2px 13px;margin-top:5px!important;font-size:12px;color:var(--f-mute)}.tky span{display:inline-flex;align-items:center;gap:5px}\n.tfx dl{display:grid;grid-template-columns:58px minmax(0,1fr);gap:4px 10px;margin:0;line-height:18px}.tfx dt{color:var(--f-mute)}.tfx dd{margin:0;min-width:0;overflow-wrap:anywhere}.tfx small{font-size:12px;color:var(--f-mute)}.tfx a{font-weight:500;text-decoration-color:var(--f-off);text-underline-offset:3px}.tck .c-passed{color:var(--f-runt)}.tck .c-failed{color:var(--f-red)}\n.track .doc{max-width:70ch;padding:0;line-height:1.5}.track .doc h1{font-size:18px}.ttk+.doc,.ttk+.ted{margin-top:16px}.ted{margin:0 0 10px}.tpr{margin:4px 0 14px;color:var(--f-mid)}.track .row.dense{padding:0}.track .row:hover{background:none}.track .hnil{padding:0}.hnil+.tbl{margin-top:22px}.track .docedit{padding:0}.track .dbar{top:-15px;padding:8px 0;background:var(--bg)}.track .dbar .primary{background:var(--f-cap);color:var(--f-capt)}.track .note{padding:0;color:var(--f-mid)}.track .note:not(:empty)+*{margin-top:8px}\n.tft{flex:none;padding:11px 20px 13px;border-top:1px solid var(--f-line)}.tft .reply form{margin:0}.tft input[type=text]{max-width:780px;height:32px}.tft button{height:32px}.tft .hints{margin:0;color:var(--f-mute)}.track.page{padding-bottom:env(safe-area-inset-bottom)}\n@container track (min-width:900px){.thd{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,500px);column-gap:40px;padding:13px 32px 0}.tl{grid-column:1/-1}.ttt,.tst{grid-column:1}.ttt{font-size:30px}.tph{grid-row:2/4;grid-column:2;align-self:end;margin:0}.tph li{font-size:13px;line-height:20px}.tabs{padding:14px 32px 0;gap:22px}.tbd{display:grid;grid-template-columns:minmax(0,1fr) 340px;overflow:hidden}.track .tpane{overflow:auto;overscroll-behavior:contain;min-height:0;padding:20px 32px}.track:not(.t-overview) .tfx{display:block}.tfx{overflow:auto;padding:20px 32px 20px 8px}.tcd{margin-inline:0}\n.tov{display:grid;grid-template-columns:1fr 1fr;gap:4px 40px}.tov>.tbl:nth-child(2){order:-1;grid-column:1/-1}.tft{padding:12px 32px 14px}.talks .tbd{display:grid;grid-template-rows:auto minmax(0,1fr)}.talks .tpane:not(:has(.chatbox)){grid-area:1/1;max-height:45vh}.talks .tpane:has(.chatbox){grid-area:2/1;padding:0}.talks .tfx{grid-area:1/2/3/3}}\n@container track (max-width:899px){.track .tpane[hidden]+.tfx{padding-top:0}.low.talks .tph{display:none}}\n@media(max-width:639px){.thd{padding:2px 16px 0}.tl{min-height:44px}.tl .icon{width:44px;height:44px}.tbk{min-height:44px;padding-right:6px}.ttt{font-size:25px}.tst{font-size:14px}.tabs{gap:0;justify-content:space-between;padding:8px 16px 0}.tabs a{min-height:44px;padding:0 3px;font-size:13.5px}.track .tpane{padding:14px 16px}.tfx{padding:0 16px 14px}.tcd{margin-inline:0}.tft{padding:9px 16px max(13px,env(safe-area-inset-bottom))}:is(.tft,.tcd) :is(input[type=text],button,.btn){height:44px;font-size:15px}.tft input[type=text]{font-size:16px}.tbl{font-size:14px}.track .hlink{min-height:44px}.track .row.dense{padding:0}.tl .hbr{font-size:12px}.tfx dl{align-items:baseline}.tfx dd a{display:inline-flex;align-items:center;min-width:44px;min-height:44px}}\n@media(max-width:639px),(pointer:coarse){.track .keys{display:none}.track :is(.attach,.compose .round){width:44px;height:44px}.track .compose .round{border:4px solid transparent;background-clip:padding-box}.track .compose .pill{height:44px}.track :is(button,.btn,summary,textarea){min-height:44px}.track .btn.icon{min-width:44px}.track .thumbs{padding:14px 14px 0 0}.track .thumb button{top:-14px;left:34px;width:44px;height:44px;border:6px solid transparent;background-clip:padding-box;box-shadow:inset 0 0 0 1px var(--border)}}\n`;\n\n// The kit"],
  ["home/page.js","--muted)}\n.tabs a{padding:8px 12px;","--muted)}\n",".pill{border:1"],
  ["home/page.js","ar(--bg)}\n.tabs{display:flex;flex:none;padding:0 16px;border-bottom:1px solid var(--border)}\n.opt{displ","ar(--bg)}\n.opt{displ"],
  ["home/page.js","contents}\nbody:has(.track){display:","contents}\n",".rail{display:"],
  ["home/page.js","ion:auto}\n@container track (max-wid","ion:auto}\n","@media(max-wid"],
  ["home/page.js","\n.dlg .bar,.tabs,.track .tabs,.pad,.doc,.rail{padding-inline:var(--s-4)}.tabs{scroll-padding-in","\n.dlg .bar,.pad,.doc,.rail{padding-in"],
  ["home/page.js","h:521px){.rail .pop.grid","h:521px){.track .pop.grid"],
  ["home/page.js","START_CSS}`;\n\nexport","START_CSS}${TRACK_CSS}`;\n\nexport"],
  ["home/page.js","s why).\n  const abou","s why).\n  const count = it.progress?.total ? it.progress : it.run?.tasks; // as the Plan column of the list\n  const abou"],
  ["home/page.js"," [\"Plan\", it.progress?.total ? `${it.progress.done}/${it.progress.total}` :"," [\"Plan\", count?.total ? `${count.done}/${count.total}` :"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/app.test.js home/track.test.js`

## Task 5
**The peek: a title, Space, j and k, Escape, and the keys of the tabs**

**Exists because:** to read a plan or answer a question the person leaves the list and finds the row again after it.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/main.js`, `home/app/views.js`, `home/layout-check.mjs`, `home/page.js`

**Interfaces:** Takes `toPeek`, `toggled`, `toClosed`, `selectedOf`, `homeKey` (Task 3) and `Track`, `Lists` with `.hm.pk` (Task 4). Gives, in `home/app/main.js`:
- `go(route, replace, rest)`: `replace` for j, k, the arrows of the tabs and the editor (`onlyEdit`), so Back does not walk them again. `rest` for j and k: the track is read, and streams open, 150 ms after the last step (`REST`).
- `paneOf(el)`: what the keys that scroll move. The focus goes there when it is elsewhere in the track.
- When a track closes, its row has the focus.
- `select(key)`: marks the row and takes an open peek along. `selected()`: the row of the open track.
- A click on `.htt` or `.hti` opens the peek; with Cmd or Ctrl the browser opens the link's own address, the full page. After a click with a mouse the link loses the focus, so Enter then acts on the row.
- `onTabKey(e, tab)`: left, right, Home, End and Space on the tablist.
- `keepScroll()`: the list is where it was after a track that was alone.
- CSS: `.hm.pk` has the columns rail, list, 410 px. Under 1280 px the rail beside a peek has icons only: `SLIM` in `home/page.js`, the same rules as in a narrow window.

**Steps, test first:**

1. Notes. Pattern: `onKey` and `mark` in `main.js`: `homeKey` decides, `onKey` only does. A key in a text field is the field's, and Escape leaves the field. In the Backlog's search box Escape clears the text and the box keeps the focus, as on `main`. Every deciding step is a function of Task 3, so the walk covers it; do not write a second rule in `main.js`.

   New rules of `home/layout-check.mjs`, none dropped: at 1650, 1280 and 1100 px the rail, the list and the peek are side by side, with no overlap and no sideways scroll, and the list is 600 px or wider; at 1099 and 390 px the same address is the page; the tabs fit. Walked with real keys: Space opens and closes; a reply stays after j, k and a reload; Enter in the reply box posts only `/reply`; the arrows and End of the tabs; a track that goes and comes back; Escape; each sequence of "What crosses, and what holds it" above; the scroll place of a narrow list.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-5-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
```

```diff task-5-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -448,3 +448,3 @@ test("main.js: a click that opens a row selects it, and the opened part takes th
   const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
-  for (const line of ["mark(b.dataset.open, true);", 'inside: !!e.target.closest?.(".hopen")', 'root.querySelector(".hopen")?.focus({ preventScroll: true })', 'row?.querySelector(".htt, .hin").scrollIntoView({ block: "nearest" })', "useEffect(() => typed.draw());", "typed.forget(sentAs, sent);", '"input, textarea, summary, select, [contenteditable]"']) assert.ok(src.includes(line), line);
+  for (const line of ["select(b.dataset.open);", 'inside: !!at(".hopen, .track")', 'root.querySelector(".hopen")?.focus({ preventScroll: true })', 'row?.querySelector(".htt, .hin").scrollIntoView({ block: "nearest" })', "useEffect(() => typed.draw());", "typed.forget(sentAs, sent);", 'if (e.key !== "Escape" && at("summary")) return;']) assert.ok(src.includes(line), line);
 });
@@ -459,2 +459,9 @@ test("main.js: Enter and o press what the row marks, n opens Start work, and the
 
+test("main.js: a title, Space, and j and k open and move the peek through logic.js; a tab's arrows replace the address", () => {
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
+  for (const line of ['if (!a.matches(".htt, .hti")) return go(route, onlyEdit(state.route, route));', "go(toPeek(state.route, route.params.path));", "go(toPeek(state.route, rowsNow().find((r) => r.key === key)?.path), true, true);", "mark(selected());", 'go(routeOf(next.getAttribute("href")), true);', 'typing = !!at("input, textarea, select, [contenteditable]")']) assert.ok(src.includes(line), line);
+  assert.equal(src.split("new EventSource(").length, 2); // one stream of the page; the chat's is chat.js's
+  assert.ok(src.indexOf("e.button !== 0 || e.metaKey || e.ctrlKey") > 0 && src.indexOf("e.button !== 0 || e.metaKey || e.ctrlKey") < src.indexOf('a.matches(".htt, .hti")')); // with a modifier key the browser opens the track's own page
+});
+
 test("leftPlace: another page or another repository is a move; the same place is not", () => {
diff --git a/home/layout-check.mjs b/home/layout-check.mjs
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -262,3 +262,3 @@ async function main() {
     await send("Page.enable"); await send("Log.enable"); await send("Runtime.enable");
-    await send("Page.addScriptToEvaluateOnNewDocument", { source: "window.__csp=[];addEventListener('securitypolicyviolation',e=>__csp.push(e.violatedDirective+' blocked '+(e.blockedURI||'inline')))" });
+    await send("Page.addScriptToEvaluateOnNewDocument", { source: "window.__es=0;window.EventSource=class extends EventSource{constructor(u){super(u);window.__es++}};window.__csp=[];addEventListener('securitypolicyviolation',e=>__csp.push(e.violatedDirective+' blocked '+(e.blockedURI||'inline')))" });
     if (shots) mkdirSync(shots, { recursive: true });
@@ -374,3 +374,4 @@ async function main() {
     await run("localStorage.removeItem('forge.theme')");
-    await step("the row", ["a.htt[href*='feat-x']"], "!!document.querySelector('.track.page .tabs')");
+    await step("the row", ["a.htt[href*='feat-x']"], "!!document.querySelector('.track.peek .tabs')");
+    await step("the full page", [".track a[aria-label='Open full page']"], "!!document.querySelector('.track.page .tabs') && !document.querySelector('.hmain')");
     await step("Plan", [".tabs a", "Plan"], "!!document.querySelector('.ttk li')");
@@ -382,2 +383,137 @@ async function main() {
     await step("the way back", ["a.tbk", "Home"], at("/?repo=%2Fr%2Fforge&group=status", "!!document.querySelector('.hrow.hst')"));
+    if ((await run("window.__same")) !== 1) lines.push("walk: the page loaded again");
+    // The peek at each kind of width: beside the list with nothing over it, or, where the list has no room, alone at the same address.
+    for (const width of [1650, 1280, 1100, 1099, 390]) {
+      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 900 });
+      await send("Page.navigate", { url: base + "/?peek=/w/feat-x&tab=plan" });
+      await until("!!document.querySelector('.ttk li')");
+      for (const l of await run("(" + ((width) => {
+        const out = [], b = (sel) => document.querySelector(sel)?.getBoundingClientRect(), track = b(".track"), list = b(".hmain"), rail = b(".hrail"), beside = width >= 1100;
+        if (document.documentElement.scrollWidth > innerWidth) out.push("the page scrolls sideways");
+        if (!!list !== beside || !document.querySelector(beside ? ".track.peek" : ".track.page")) out.push("the track is " + document.querySelector(".track")?.className);
+        if (beside && (list.right > track.left + 0.5 || rail.right > list.left + 0.5 || Math.round(track.right) !== innerWidth || Math.round(track.width) !== 410 || track.bottom > innerHeight + 0.5 || list.width < 600)) out.push("the rail, the list and the track are not side by side: " + [rail.right, list.left, list.right, track.left, track.right].map(Math.round));
+        if (beside && !document.querySelector(".cur")?.dataset.row.includes("c9")) out.push("the row of the open track is not the selected one: " + document.querySelector(".cur")?.dataset.row);
+        const tabs = document.querySelector(".tabs"); if (tabs.scrollWidth > tabs.clientWidth) out.push("the tabs do not fit: " + tabs.scrollWidth + " > " + tabs.clientWidth);
+        return out;
+      }) + ")(" + width + ")")) lines.push(width + " peek: " + l);
+      if (width >= 1100) for (const l of await run("(" + overlaps + ")()")) lines.push(width + " peek: " + l);
+      if (shots) writeFileSync(join(shots, "peek-" + width + "x844.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
+    }
+    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
+    await send("Page.navigate", { url: base + "/" });
+    await until("!!document.querySelector('.hrow')");
+    seeded.run.reply = true;
+    // The peek with keys: Space, j and k, a text that waits, Enter in its box, the arrows of the tabs, Escape.
+    const KEYS = { Enter: 13, " ": 32, Escape: 27, End: 35, Home: 36, ArrowLeft: 37, ArrowRight: 39, ArrowDown: 40 }, tap = async (key, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key, code: key === " " ? "Space" : key, windowsVirtualKeyCode: KEYS[key] ?? key.toUpperCase().charCodeAt(0), ...(type === "keyDown" && text ? { text } : {}) }); };
+    const sure = async (what, ready) => { await until(ready); if (!(await run(ready))) lines.push("peek: " + what + ": " + (await run("location.search + ' ' + document.querySelector('.cur')?.dataset.row + ' ' + document.querySelector('.ttt')?.textContent"))); };
+    const shows = (path, more = "true") => "new URLSearchParams(location.search).get('peek') === " + JSON.stringify(path) + " && " + more, reply = "document.querySelector('.track .tft input[type=text]')", words = "keep these words j";
+    const toRow = async (id) => { await tap("Home"); for (let i = 0; i < 20 && !(await run("(document.querySelector('.cur')?.dataset.row ?? '').includes('" + id + "')")); i++) { await tap("j", "j"); await new Promise((r) => setTimeout(r, 30)); } };
+    await toRow("c9");
+    await tap(" "); await sure("Space opens the selected row", shows("/w/feat-x", "document.querySelector('.track.peek .ttt')?.textContent === 'Feature x' && !!document.querySelector('.track .tabs')"));
+    await tap(" "); await sure("a second Space closes", "!location.search && !document.querySelector('.track')");
+    await tap(" "); await sure("the tabs", "!!document.querySelector('.track .tabs')");
+    const alt = await run("!!" + reply); if (!alt) lines.push("peek: no Reply box in the foot of the peek");
+    await run(reply + "?.focus()"); await send("Input.insertText", { text: words.slice(0, -1) });
+    await tap("j", "j"); await sure("a letter typed in the box is a letter", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words)));
+    await tap("Escape"); await sure("Escape leaves the box first", shows("/w/feat-x", "document.activeElement === document.body"));
+    await tap("j", "j"); await sure("j takes the peek along", "new URLSearchParams(location.search).get('peek') !== '/w/feat-x' && !!document.querySelector('.track')");
+    await tap("k", "k"); await sure("k brings it back with its text", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words)));
+    await send("Page.reload"); await sure("a reload keeps the peek, its row and the text", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words) + " && document.querySelector('.cur')?.dataset.row.includes('c9')"));
+    await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; } " + reply + ".focus()");
+    await tap("Enter", "\r"); await new Promise((r) => setTimeout(r, 200));
+    if ((await run("__posts.join() + !!document.querySelector('.hopen, .dlg')")) !== "/replyfalse") lines.push("peek: Enter in the Reply box did more than send it: " + (await run("__posts.join()")));
+    await send("Page.reload"); await sure("the text of an answer that never came is there again", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words)));
+    await run("{ const f = " + reply + "; f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('.tabs a').focus(); }");
+    await tap("ArrowRight"); await sure("the right arrow opens the next tab", shows("/w/feat-x", "document.activeElement.textContent === 'Chat' && document.querySelector('.tabs [aria-selected=true]').textContent === 'Chat'"));
+    await tap("End"); await sure("End opens the last tab", "document.querySelector('.tabs [aria-selected=true]').textContent.startsWith('Issues')");
+    await tap("ArrowRight"); await sure("the right arrow goes round", "document.querySelector('.tabs [aria-selected=true]').textContent === 'Overview' && [...document.querySelectorAll('.tabs a')].filter((a) => a.tabIndex === 0).length === 1");
+    // The track goes while it is open: its place says so, and leads back.
+    const all = seeded.repos[0].data.worktrees, kept9 = [...all];
+    all.splice(all.findIndex((w) => w.path === "/w/feat-x"), 1);
+    await seeded.hooks.onChange();
+    await sure("a track that is gone says so", shows("/w/feat-x", "!!document.querySelector('.track [data-empty=gone]') && !document.querySelector('.track .tabs')"));
+    all.splice(0, all.length, ...kept9);
+    await seeded.hooks.onChange(); await send("Page.reload");
+    await sure("and it is drawn again when it is back", "!!document.querySelector('.track .tabs')");
+    await tap("Escape"); await sure("Escape closes the peek", "!location.search && !document.querySelector('.track') && !!document.querySelector('.hrow')");
+    // The person reads in the peek: after a click there the keys that scroll are its own, and the selection stays. j still moves it.
+    const go = async (path, ready = "!!document.querySelector('.track .tabs')") => { await send("Page.navigate", { url: base + path }); await sure("open " + path, ready); }, size = (width, height) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
+    const press1 = async (sel) => { const p = await run("(() => { const b = document.querySelector(" + JSON.stringify(sel) + ").getBoundingClientRect(); return { x: b.left + 4, y: b.top + 4 }; })()"); for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, ...p, button: "left", clickCount: 1 }); };
+    await size(1280, 420); await go("/?peek=/w/feat-x");
+    const top9 = "document.querySelector('.track .tbd').scrollTop", same9 = shows("/w/feat-x", "document.querySelector('.cur').dataset.row.includes('c9')");
+    for (const [what, sel] of [["the text", ".track .tpane h3"], ["the header", ".track .ttt"], ["a tab", ".track .tabs .on"]]) {
+      await press1(sel); await tap("ArrowDown"); await sure("ArrowDown after a click on " + what + " scrolls the peek", same9 + " && " + top9 + " > 0");
+      await tap("Home"); if (what !== "a tab") await sure("Home scrolls it back", same9 + " && " + top9 + " === 0"); else await run("document.querySelector('.track .tbd').scrollTop = 0");
+    }
+    await press1(".track .tpane h3"); await tap(" "); await sure("Space scrolls it and does not close it", same9 + " && " + top9 + " > 0");
+    await tap("j", "j"); await sure("j leaves the peek's text and moves the selection", "!(" + same9 + ") && document.activeElement === document.body");
+    // A text that is typed stays when the window crosses the width of the peek, and back: the reply and the chat's box, in the peek and on the page.
+    for (const [path, sel] of [["/?peek=/w/feat-x", ".tft input[type=text]"], ["/?peek=/w/feat-x&tab=chat", ".compose textarea"], ["/track?path=/w/feat-x", ".tft input[type=text]"], ["/track?path=/w/feat-x&tab=chat", ".compose textarea"]]) {
+      const box = "document.querySelector('.track " + sel + "')";
+      await size(1280, 800); await go(path, "!!" + box);
+      await run(box + ".focus()"); await send("Input.insertText", { text: "typed before" });
+      for (const width of [900, 1280, 390, 1280]) { await size(width, 800); await sure("typed text after a resize to " + width + ", " + path, "!!document.querySelector('.track." + (width < 1100 || path[1] === "t" ? "page" : "peek") + "') && " + box + "?.value === 'typed before'"); }
+      await run("{ const f = " + box + "; f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); }");
+    }
+    // One request, drawn in the row and in the card of its open track: one tap turns both off, and sends one POST.
+    asks(true); await seeded.hooks.onChange();
+    const both = "[...document.querySelectorAll('.cur [data-do], .track .tcd button')]", tapped = both + ".length >= 3 && " + both + ".every((b) => b.disabled) && ";
+    for (const [what, first, second] of [["the card, then Enter", ".track .tcd button[value='Merge']", null], ["the row, then the card", ".cur [data-do]", ".track .tcd button[value='Send back']"], ["Send back in the card, then the row", ".track .tcd button[value='Send back']", ".cur [data-do]"]]) {
+      await go("/?peek=/w/feat-x", "!!document.querySelector('.track .tcd button') && document.querySelector('.cur [data-do]')?.textContent === 'Merge'");
+      await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; } document.querySelector(" + JSON.stringify(first) + ").click()");
+      await sure("one request is off in both places: " + what, tapped + (what.startsWith("Send") ? "document.querySelector('.cur [data-do]').textContent === 'Merge'" : both + ".filter((b) => b.textContent === 'Merging…').length === 2"));
+      if (second) await run("document.querySelector(" + JSON.stringify(second) + ").click()"); else await tap("Enter", "\r");
+      await new Promise((r) => setTimeout(r, 100));
+      if ((await run("__posts.join()")) !== "/answer") lines.push("peek: one request was answered twice: " + what + ": " + (await run("__posts.join()")));
+    }
+    // A phone whose keyboard is up: the page ends above it, the log has room, and the question is one line that opens.
+    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
+    await go("/track?path=/w/feat-x&tab=chat", "!!document.querySelector('.chat .user') && !!document.querySelector('.tcd')");
+    await run("Object.defineProperty(visualViewport, 'height', { configurable: true, get: () => innerHeight - 344 }); visualViewport.dispatchEvent(new Event('resize'))");
+    const over = "document.querySelector('.compose textarea').getBoundingClientRect().bottom <= 500";
+    await sure("the chat over a phone's keyboard", over + " && document.querySelector('.clog').clientHeight >= 120 && !document.querySelector('.tfo').open");
+    await run("document.querySelector('.tfo > summary').click()"); await sure("the question opens over it", over + " && document.querySelector('.tfo').open && document.querySelector('.tcd').checkVisibility()");
+    asks(false); await seeded.hooks.onChange();
+    // j and k pass many tracks with the Chat tab open: the streams open when the steps rest.
+    await size(1280, 800); await go("/?peek=/w/feat-x&tab=chat", "!!document.querySelector('.chat .user')");
+    await run("document.activeElement.blur(); window.__es = 0");
+    for (let i = 0; i < 8; i++) { await tap(i < 6 ? "j" : "k", i < 6 ? "j" : "k"); await new Promise((r) => setTimeout(r, 60)); }
+    await new Promise((r) => setTimeout(r, 600));
+    const opened8 = await run("__es"); if (!(opened8 >= 1 && opened8 <= 2)) lines.push("peek: 8 steps of j and k opened " + opened8 + " streams, not 1 or 2");
+    // The editor is no place of its own: one Back leaves its tab, also with a text that is not saved, and the text is there when the tab opens again.
+    seeded.run.state = "reviewed"; await go("/?peek=/w/feat-x");
+    const editor = "document.querySelector('.docedit textarea')", onTab = (tab) => "new URLSearchParams(location.search).get('tab') === " + JSON.stringify(tab);
+    await step("Design in the peek", [".tabs a", "Design"], "!!document.querySelector('.ted a')"); await step("Edit", [".ted a"], "!!" + editor);
+    await run(editor + ".focus()"); await send("Input.insertText", { text: "EDITED " });
+    await run("history.back()"); await sure("one Back leaves the editor", onTab(null) + " && !document.querySelector('.docedit') && !!document.querySelector('.track.peek')");
+    await step("Design again", [".tabs a", "Design"], editor + "?.value.includes('EDITED ')"); await step("Cancel", [".docedit a", "Cancel"], "!document.querySelector('.docedit') && !!document.querySelector('.ted a')");
+    await run("history.back()"); await sure("one Back after Cancel leaves the tab", onTab(null));
+    // The person leaves the tab while its save runs, comes back and types on: the newer text stays, on the text that was saved.
+    await step("Design once more", [".tabs a", "Design"], "!!document.querySelector('.ted a')"); await step("Edit once more", [".ted a"], "!!" + editor);
+    await run(editor + ".focus()"); await send("Input.insertText", { text: "SENT " });
+    await run("{ const f = window.fetch; window.fetch = (u, o) => (u === '/doc' ? new Promise((done) => { window.__saved = () => done(new Response(JSON.stringify({ ok: true, said: 'Saved.' }))); }) : f(u, o)); }");
+    await step("Save", [".docedit button", "Save"], "!!window.__saved"); await step("Plan while it saves", [".tabs a", "Plan"], "!document.querySelector('.docedit')"); await step("Design while it saves", [".tabs a", "Design"], editor + "?.value.includes('SENT ')");
+    await run(editor + ".focus()"); await send("Input.insertText", { text: "NEWER " }); await run("__saved()");
+    await sure("a save that ends keeps the newer text", "document.querySelector('.docedit [name=base]')?.value.includes('SENT ') && !document.querySelector('.docedit [name=base]').value.includes('NEWER ') && " + editor + ".value.includes('NEWER ')");
+    await step("Plan after the save", [".tabs a", "Plan"], "!document.querySelector('.docedit')"); await step("Design after the save", [".tabs a", "Design"], editor + "?.value.includes('NEWER ')"); await step("Cancel at the end", [".docedit a", "Cancel"], "!document.querySelector('.docedit')");
+    await tap("Escape"); await sure("Escape closes the toast of that save first", "!document.querySelector('.toast') && !!document.querySelector('.track.peek')");
+    seeded.run.state = "working";
+    // Escape closes the innermost open thing: a menu, the open part of a row, the peek. The focus goes back to the row.
+    await go("/?peek=/w/bare", "!!document.querySelector('.track details.menu') && !!document.querySelector('.cur .hmore')");
+    await run("document.querySelector('.cur .hmore').click()"); await sure("the open part of the row", "!!document.querySelector('.hopen')");
+    await run("document.querySelector('.track details.menu summary').click()");
+    const things = "[document.querySelector('details.menu[open]'), document.querySelector('.hopen'), document.querySelector('.track')].map((x) => +!!x).join('')";
+    await sure("a menu, a row and the peek are open", things + " === '111'");
+    for (const left of ["011", "001", "000"]) { await tap("Escape"); await sure("Escape leaves " + left, things + " === '" + left + "'"); }
+    await sure("the focus is on the row the peek came from", "document.activeElement.matches('[data-row].cur') && document.activeElement.dataset.row.includes('/w/bare')");
+    await size(1280, 800); await send("Page.navigate", { url: base + "/" }); await until("!!document.querySelector('.hrow')");
+    // Where the list has no room for it the same step opens the track alone, and the way back finds the list where it was.
+    await send("Emulation.setDeviceMetricsOverride", { width: 900, height: 420, deviceScaleFactor: 1, mobile: false });
+    await run("document.querySelector('.hlist').scrollTop = 60"); await new Promise((r) => setTimeout(r, 100));
+    const top = await run("document.querySelector('.hlist').scrollTop");
+    await run("document.querySelector(\"a.htt[href*='feat-x']\").click()"); await sure("a title in a narrow window", shows("/w/feat-x", "!!document.querySelector('.track.page .tabs') && !document.querySelector('.hmain')"));
+    await run("document.querySelector('.tbk').click()"); await sure("the way back in a narrow window", "!location.search && !!document.querySelector('.hrow')");
+    const back = await run("document.querySelector('.hlist').scrollTop"); if (!(top > 0) || Math.abs(back - top) > 45) lines.push("peek: the list came back at " + back + ", not at " + top);
+    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
+    await run("window.__same = 1");
     // What a person types and picks in an open row outlives everything that draws the row anew, and Enter acts only on the row they opened.
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```js task-5-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```js task-5-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","s data too) and gets","s data too; while a track loads the page keeps the stream it has, and a track that j or k reach is read when the steps have rested for 150 ms, `REST`) and gets"],
  ["home/AGENTS.md","ancelled. The chat k","ancelled. Edit, Save and Cancel take the place of the address they leave (`onlyEdit` in `logic.js`), so one Back leaves the tab. The chat k"],
  ["home/AGENTS.md","r a dialog or on the Track page; each row of `v","r a dialog; with a track that is alone only Escape and r do something. Space opens the selected row's track beside the list and closes it again; j and k take an open peek along; Escape closes a toast first, then the innermost open thing: an agent menu, the open part of a row, the track. When a track closes, its row has the focus and is the selected one. After a click or a focus in a track the keys that scroll (`SCROLLS`) scroll it and do not move the selection (`reading`): its `.tpane`, `.tfx` and `.clog` have `tabindex=-1` for that. j and k move the selection from anywhere but a text field. A text field has every key but Escape, which leaves it (`typing`; the Backlog's search box keeps the focus, and Escape clears its text); a text that waits in a field without the focus blocks no key, because it is kept. The tabs of a track are a tablist (`onTabKey` in `main.js`: the arrows, Home and End open the tab they reach). Each row of `v"],
  ["home/AGENTS.md","w (`mark`). If the r","w (`mark`). With a track open beside the list the selected row is that track's (`selectedOf`), so Enter never acts on another one than the person looks at. If the r"],
  ["home/AGENTS.md","ge.theme\"]`). Under ","ge.theme\"]`). A row's title, and Space, open its track beside the list: the list's own address with `peek` (the worktree; empty for a row that has no track) and `tab` (`toPeek`, `toTab`, `toClosed` and `frameOf` in `logic.js`). Under `PEEK_MIN` (1100 px of window) the same address is drawn as the track alone, so a resize, a reload and a shared link keep the track and the tab; `Open full page` leads to `/track`, which a title's link has too for another tab of the browser. The peek is 410 px wide, and under 1280 px the rail beside it has icons only (`SLIM` in `page.js`). A step of j, k or a tab's arrows replaces the address, a tap adds one. The way back brings the list's scroll place again (`keepScroll`). Under "],
  ["home/app/main.js","toClosed, rowAt, tra","toClosed, toPeek, toggled, SCROLLS, onlyEdit, selectedOf, rowAt, tra"],
  ["home/app/main.js","route; };\nconst show = (to) => {\n  c","route; };\nconst REST = 150; // ms: j and k pass many tracks. One is read, and its streams open, when the steps rest\nlet resting = null;\nconst show = (to, rest = false) => {\n  c"],
  ["home/app/main.js","s tab's\n  loadTrack(","s tab's\n  clearTimeout(resting);\n  if (rest) resting = setTimeout(loadTrack, REST); else loadTrack("],
  ["home/app/main.js","art();\n};\nconst go = (route) => {\n  c","art();\n};\n// replace: a step of the arrow keys or of j and k: Back does not walk them again. rest: one of j and k.\nconst go = (route, replace = false, rest = false) => {\n  c"],
  ["home/app/main.js",")) history.pushState(null, \"\", href);\n  show(route);\n};\n\n// ",")) history[replace ? \"replaceState\" : \"pushState\"](null, \"\", href);\n  show(route, rest);\n};\n\n// "],
  ["home/app/main.js","t.open) { mark(b.dataset.open, true); return ","t.open) { select(b.dataset.open); return "],
  ["home/app/main.js","er = a;\n  go(route);\n};\n\n// Ho","er = a;\n  if (!a.matches(\".htt, .hti\")) return go(route, onlyEdit(state.route, route)); // Edit and Cancel: the same place\n  if (e.detail) a.blur(); // a click, no key: the keys stay the list's, so a second Space closes and Enter acts on the row\n  mark(a.closest(\"[data-row]\").dataset.row, true);\n  go(toPeek(state.route, route.params.path)); // its href is the track's own page, for another tab of the browser\n};\n\n// Ho"],
  ["home/app/main.js","t\" });\n};\nconst onKe","t\" });\n};\n// The rows that are drawn, as homeKey and selectedOf read them. path: the row's worktree, from its title's link, or null.\nconst rowsNow = () => rowEls().map((e) => { const href = e.querySelector(\"a.htt, a.hti\")?.getAttribute(\"href\"); return { key: e.dataset.row, lane: e.dataset.lane, path: (href && routeOf(href).params.path) || null }; });\nconst selected = () => selectedOf(rowsNow(), baseOf(state.route), read(CUR));\n// The person moved the selection: an open peek goes with it, so the row that Enter acts on is the one that is shown.\nconst select = (key) => { mark(key, true); if (isList(state.route.page) && openNow()) go(toPeek(state.route, rowsNow().find((r) => r.key === key)?.path), true, true); };\n// What the keys that scroll move in an open track: the part the person is in, else the log of its chat or the open tab.\nconst paneOf = (el) => { const own = el.closest(\".clog, .tfx, .tpane\"); return own && !own.querySelector(\".clog\") ? own : root.querySelector(\".track .tpane:not([hidden]) .clog\") ?? root.querySelector(\".track .tpane:not([hidden])\"); };\n// The tabs of a track are a tablist: the arrows, Home and End move and open, Space opens.\nconst onTabKey = (e, tab) => {\n  const all = [...tab.parentElement.children], i = all.indexOf(tab), to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: -1, \" \": i }[e.key];\n  if (to === undefined) return false;\n  e.preventDefault();\n  const next = all.at(to % all.length);\n  next.focus();\n  go(routeOf(next.getAttribute(\"href\")), true);\n  return true;\n};\nconst onKe"],
  ["home/app/main.js","s Start\n  if (!isList(state.route.p","s Start\n  const at = (sel) => e.target.closest?.(sel) ?? null, tab = at(\"[role=tab]\"), search = at(\".hsearch input\");\n  if (tab && onTabKey(e, tab)) return;\n  const menu = root.querySelector(\"details.menu[open]\");\n  if (menu && e.key === \"Escape\") { e.preventDefault(); menu.open = false; menu.querySelector(\"summary\").focus(); } // the innermost open thing closes first\n  if (menu || (search?.value && e.key === \"Escape\")) return; // the browser's Escape clears a search box\n  if (e.key !== \"Escape\" && at(\"summary\")) return; //"," a control tha"],
  ["home/app/main.js","s own keys, also the Backlog's search box, which isBusy leaves out\n  if ([\"Enter\", \" \"].includes(e.key) && e.target.closest?.(\"a, button\")) return;","s own keys\n  if ((e.key === \"Enter\" && at(\"a, button\")) || (e.key === \" \" && at(\"button\"))) return;"],
  ["home/app/main.js","on its own Enter\n  const c","on its own\n  const c"],
  ["home/app/main.js","sts.at(-1);\n  const r = homeKey(e.key, rowEls().map((x) => ({ key: x.dataset.row, lane: x.dataset.lane })), cur?.dat","sts.at(-1), rows = rowsNow(), reading = !!at(\".track\") || (!rows.length && !!openNow()), typing = !!at(\"input, textarea, select, [contenteditable]\") && !(search && e.key === \"Escape\"); // a track that is alone has the keys wherever the focus is. A field keeps its keys, and Escape leaves it, but not the search box\n  const r = homeKey(e.key, rows, cur?.dat"],
  ["home/app/main.js","inside: !!e.target.closest?.(\".hopen\") });\n  if (!r)","inside: !!at(\".hopen, .track\"), reading, typing, open: !!root.querySelector(\".hopen\"), track: !!openNow() });\n  if (!r && reading && !typing && SCROLLS.includes(e.key)) { const pane = paneOf(e.target); if (!pane?.contains(e.target)) pane?.focus({ preventScroll: true }); } // the browser scrolls what has the focus\n  if (!r)"],
  ["home/app/main.js",".closest(\".hopen\")) document.activeElement.blur(); mark(r.cur, true); } // the keys leave the open part\n  if (r.a",".closest(\"[data-row], .track\")) document.activeElement.blur(); select(r.cur); } // the keys leave the open part, and a row that had the focus\n  if (r.act === \"fold\") { const row = root.querySelector(\".hopen\").closest(\"[data-row]\"); update({ open: null }); row.focus({ preventScroll: true }); }\n  if (r.act === \"leave\") e.target.blur();\n  if (r.act === \"peek\" || r.act === \"close\") { const to = r.act === \"close\" ? toClosed(state.route, state.under) : toggled(state.route, rows.find((x) => x.key === cur?.dataset.row)?.path); if (to) go(to); }\n  if (r.a"],
  ["home/app/main.js","\"refresh\") root.quer","\"refresh\") (root.querySelector(\".track form[action='/refresh'] button\") ?? root.quer"],
  ["home/app/main.js","] button\")?.click();","] button\"))?.click();"],
  ["home/app/main.js","ive = null;\n// The se","ive = null, followed = null; // followed: the address of the stream\n// The se"],
  ["home/app/main.js",".close();\n  live = u",".close();\n  followed = url;\n  live = u"],
  ["home/app/main.js","; });\n};\n\nlet chatOp","; });\n};\n\n// Where the list was scrolled to, by its address: the track that is alone takes the place of the list, and the way back brings the same place.\nlet listed = null, scrolled = { at: null, top: 0 };\nconst listAt = () => hrefOf(toClosed(listRoute(state.under)));\nconst keepScroll = () => { const el = root.querySelector(\".hlist\"); if (el && el !== listed && scrolled.at === listAt()) el.scrollTop = scrolled.top; listed = el; };\n\nlet closing = null; // the open track, until it is closed\nlet chatOp"],
  ["home/app/main.js",");\n  const stream = streamOf({ home, track }), base = ro",");\n  const base = ro"],
  ["home/app/main.js","enOf(base);\n  chatOp","enOf(base), screen = at && trackScreen({ path: at.path, data: track, gone, failed: lostTrack }), stream = streamOf({ home, track, loading: screen?.kind === \"loading\", was: followed });\n  chatOp"],
  ["home/app/main.js","tchBar();\n    for (c","tchBar();\n    root.addEventListener(\"scroll\", (e) => { if (e.target.matches?.(\".hlist\")) scrolled = { at: listAt(), top: e.target.scrollTop }; }, true);\n    for (c"],
  ["home/app/main.js","D) follow(streamOf(state)); // one ","D) follow(followed); // one "],
  ["home/app/main.js"," useEffect(() => follow(stream), [stream]);\n  useEffe"," useEffect(() => { if (stream === followed) return; const t = setTimeout(() => follow(stream), live ? REST : 0); return () => clearTimeout(t); }, [stream]); // the rows with no track are passed too\n  useEffe"],
  ["home/app/main.js","ome) mark(read(CUR)); }); //","ome) mark(selected()); }); //"],
  ["home/app/main.js"," edges(); });\n  useEffe"," edges(); keepScroll(); });\n  useEffect(() => { root.querySelector(\".cur\")?.scrollIntoView({ block: \"nearest\" }); }, [at?.path]); // the list got narrower, or its row was picked by the address\n  useEffect(() => { // the track closed and took the focus with it: its row has it now, and is the selected one, however the track was opened\n    if (at) { closing = at.path; return; }\n    const row = rowsNow().find((r) => r.path && r.path === closing), el = row && rowEls().find((e) => e.dataset.row === row.key);\n    closing = null;\n    if (!el || document.activeElement !== document.body) return;\n    store(CUR, row.key); mark(row.key);\n    el.focus({ preventScroll: true });\n  }, [at?.path, !at, !!home]);\n  useEffe"],
  ["home/app/main.js","er, screen: trackScreen({ path: at.path, data: track, gone, failed: lostTrack }), data: tr","er, screen, data: tr"],
  ["home/app/views.js","{row.lane}>${icon &&","{row.lane} tabindex=\"-1\">${icon &&"],
  ["home/app/views.js","{row.lane}><${Icon} ","{row.lane} tabindex=\"-1\"><${Icon} "],
  ["home/app/views.js","d> up/down</span><sp","d> up/down</span><span><kbd>Space</kbd> peek</span><sp"],
  ["home/app/views.js","\n  return title || why ||","\n  return (title && mine) || why ||"],
  ["home/page.js","trip, PR.\nconst LIST","trip, PR.\n// SLIM: the rail with icons only, in a narrow window, and in a wider one while a track is open beside the list.\nconst SLIM = `.hrail .tx:not(.num),.hrl,.hrail .hkeys,.hrail .hfw,.hrail .halso{display:none}.hlogo{justify-content:center;padding:0}.hlogo+*{margin-top:0}.hnav{width:56px;min-height:36px;margin:0 -8px;padding:0;justify-content:center;border-radius:0}.hnav:is(.on,:hover){background:none}.hnav .i{border-radius:4px}.hnav:hover .i{background:var(--f-plate);box-shadow:0 0 0 3px var(--f-plate)}.hnav.on .i{background:var(--f-hi);box-shadow:0 0 0 3px var(--f-hi)}.hnav.pick::before{left:1px}.hrl+.hnav{margin-top:22px}\n.hrail .num{position:absolute;left:calc(50% + 6px);top:0;min-width:12px;padding:0 2px;border-radius:6px;background:var(--f-tone);color:var(--f-ink);font-size:9.5px;line-height:12px;text-align:center}.hrail .hrd{position:absolute;left:calc(50% + 13px);grid-template-columns:13px;font-size:11px;line-height:13px;text-align:center}.hrd .ye{order:-1}.hrail .hfoot{padding:14px 0 0}.hrail .hfl{flex-direction:column;gap:11px}`;\nconst LIST"],
  ["home/page.js","ax(0,1fr)}.hrail .tx:not(.num),.hrl","ax(0,1fr)}${SLIM}}\n.hm.pk{grid-template-columns:232px minmax(0,1fr) 410px}@media(max-width:1279px){.hm.pk{grid-template-columns:56px minmax(0,1fr) 410px}.pk{${SLIM}","}}\n@media(min-"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/app.test.js && node home/layout-check.mjs --require`

## Task 6
**The CSS of the first Track page goes, and a test keeps it so**

**Exists because:** the rail of the first Track page, its bars and its tones style nothing now, and the next change would keep them right for nobody.

**Model:** sonnet

**Files:** `home/design.js`, `home/design.test.js`, `home/page.js`

**Interfaces:** Takes the page as Task 5 leaves it. Gives:
- `home/design.test.js` "the CSS has no class that nothing draws": each class of `CSS` and `CHAT_CSS` is in the code of `home/`, or starts with letters that the code puts together (a tone, a cell, a word of highlighted code, a group, a width, a part of the strip).
- Gone from `home/page.js`: the rules of `.rail`, `.rstate`, `.rtone`, `.rsegs`, `.rnone` and the tone classes (`.chips`, `.sec` and the rows of `.pop` are gone from `main` already). Gone from `home/design.js`: `--rail`. The old components went in Task 4.

**Steps, test first:**

1. Notes. Pattern: the other tests of `home/design.test.js`, which read the CSS as text. `.rkv`, `.invite`, `.bar` and `.sub` stay: the handoff, the chat and the confirm and release pages draw them.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-6-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | git apply
```

```diff task-6-tests
diff --git a/home/design.test.js b/home/design.test.js
--- a/home/design.test.js
+++ b/home/design.test.js
@@ -9,3 +9,3 @@ test("cssVars writes the sizes web Home reads", () => {
   const v = cssVars();
-  for (const s of ["--r-md:6px", "--t-base:13px", "--t-xxl:20px", "--s-4:16px", "--rail:340px"]) assert.ok(v.includes(s), s);
+  for (const s of ["--r-md:6px", "--t-base:13px", "--t-xxl:20px", "--s-4:16px"]) assert.ok(v.includes(s), s);
 });
@@ -44 +44,10 @@ test("the text colours can be read on each surface, in light and in dark (4.5 to
 });
+
+test("the CSS has no class that nothing draws", () => {
+  const code = ["app/views.js", "app/chat.js", "app/main.js", "app/taps.js", "app/logic.js", "markdown.js", "page.js", "chat-page.js"]
+    .map((f) => readFileSync(new URL("./" + f, import.meta.url), "utf8").replace(/^(export )?const [A-Z_]*(CSS|SLIM) = `[^]*?`;$/gm, "")).join("\n");
+  const classes = new Set([...(CSS + CHAT_CSS).replace(/url\([^)]*\)/g, "").matchAll(/\.([a-z][\w-]*)/gi)].map((m) => m[1]));
+  // The first letters of a class that the code puts together: a tone or an open tab, a table cell, a word of highlighted code, a status group, a width, a part of the strip.
+  const made = /^(t|al|g|x|p)-|^[wb]\d$/;
+  assert.deepEqual([...classes].filter((c) => !made.test(c) && !new RegExp("(?<![\\w-])" + c + "(?![\\w-])").test(code)), []);
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```js task-6-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-track.md | node --input-type=module
```

```js task-6-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/design.js"," 6: 24 };\nconst RAIL = 340;\n// The col"," 6: 24 };\n// The col"],
  ["home/design.js","s-1..--s-6, --rail, and --f-","s-1..--s-6, and --f-"],
  ["home/design.js","${v}px`), `--rail:${RAIL}px`, '--f-body:","${v}px`), '--f-body:"],
  ["home/page.js","contents}\n.rail{display:flex;flex-d","contents}\n",".reply:not([op"],
  ["home/page.js","acity:.9}\n.t-you{--c:var(--you)}.t-","acity:.9}\n",".rkv{display:g"],
  ["home/page.js","ar(--dim)}.rnone{color:var(--muted)}\n.invite{d","ar(--dim)}\n.invite{d"],
  ["home/page.js",",.pad,.doc,.rail{padding-i",",.pad,.doc{padding-i"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/design.test.js`

## Not in this plan

- The Floor view and its switch.
- Any change of the engine. So the strip is the 2 hours that the engine sends, not 8, and the work that is listed is commits, not each tool step.
- New chat features. The chat keeps its own stream, its pictures and its keys.
- What the document editor does: only its frame and its colours change.
- The list of changed files and the name of each check on the PR tab: Home does not read them today.
