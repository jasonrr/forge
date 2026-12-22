# Start work: one dialog that asks where the agent works, and says why a choice is off

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Goal:** Start work is one dialog in the new look, in both themes and on a phone: the repository, what to do, where it works (Terminal, In Forge, Sandboxed), how much it may decide, and the agent. A choice that cannot be made is there with its reason, and no other place is ever picked instead of it. The button says what is missing. What is sent is what is shown. No typed text is lost.

**Branch:** `feat/home-start`, cut from `main` at `1b21f5ff`, which has the new Home lists (#866) and #860, #863, #868 and #870.

**Pull request:** its text says "Closes #861, closes #862".

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## How to use the code in this plan

Each task holds its complete code: a patch (a fence named `diff …`), a list of exact replacements for files with very long lines (a fence named `js …`), or both. Each task gives the commands that put them in, from the worktree root, and expects this file at `docs/plans/2026-12-22-home-start.md`.

They were applied in this order to `main` at `1b21f5ff`. After each task all of `node --test home/*.test.js` passes (one test is a known `todo`) and `node home/layout-check.mjs --require` exits 0. If one does not apply because `main` moved, make the same change by hand and keep the tests as they are.

## Decisions and learnings followed

- `docs/decisions/2026-12-22-home-redesign.md`, with "Decided after approval": the words Terminal, In Forge and Sandboxed, and no "relay" for a person. The look is the approved mockup's Start work dialog; its measures are in `START_CSS` below.
- `docs/decisions/2026-12-18-web-home-client-app.md`: Preact with no build step, one app, the server keeps every rule.
- `home/AGENTS.md`: a typed text is never replaced, no inline style or script, `#page` stays the same element, a dialog makes the list inert, every button of a POST shows its tap.
- `docs/learnings.md`. home-harness-model-pickers: a popup in a part that clips is cut off, so the agent and the model are native selects. home-model-pick-follow-ups: send the model that was shown beside its name. web-home-client-app-3: ask `elementFromPoint` what a tap hits. web-home-client-app-6: a POST has three outcomes (it ran, it was refused, nobody knows). home-state-map: what the code can remember belongs in the state of the walk. home-data: ask of each place whether it is up and whether it can start this agent.

## What proves that today's behaviour stays

| Behaviour | Test |
|---|---|
| A refused start keeps the text and every choice | `states.test.js` "start work: …"; `start.test.js` "a failed start keeps …"; the walk of `layout-check.mjs` |
| Each repository has its own typed text; only a start that ran ends it | `start.test.js` "the text of a repo is there again …"; `states.test.js` "close, then open again"; the walk of `layout-check.mjs` |
| The issue that is sent is the one that is drawn | `states.test.js` "the issue sent equals the issue plate shown, or none"; `app.test.js` "Start: the picked issue has its plate …" |
| A place that is off is never replaced by another one | `start.test.js` "when the wanted place is off …"; `states.test.js` "start work: the walk sees a defect …" |
| A lost answer says it may have run | `start.test.js` "startSaid: …"; `app.test.js` "unanswered: …" |
| The look of a tap and its steps | `app.test.js` "taps: …"; the draft walk of `layout-check.mjs` |
| A picked issue past the first 50 is in the list | `start.test.js` "the issues of the dialog: …" |
| The model that is sent is the one that was shown | `start.test.js` "what the dialog sends: …" |
| A Sandboxed run of a draft takes no model, and says so | `app.test.js` "Start: a draft is shown …"; `start.test.js` "a draft shows why …" |

## Task 1
**The server says of every agent kind in every place whether it can start, and why not**

**Exists because:** today a kind that a place cannot start is refused only after the tap on Start (#861), and Sandboxed offers only the kinds of the default place, so with Forge as the default it has no Codex although a terminal is open (#862).

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/api.test.js`, `home/load.js`, `home/load.test.js`, `home/model.js`, `home/server.js`, `home/start.test.js`

**Interfaces:** Takes nothing. Gives:
- `GET /api/start`: `places[]` is `{ key, label, text, off, kinds }`. `kinds` is now every agent kind that is installed for some place, in each place. A kind that this place cannot start has `off`, its reason; else `off` is null. `repos[]` is `{ root, label, icon }`. `place` is the wanted place (the one the address names, else the repository's build-with or the server's default), also when it is off: the server never answers with another one instead.
- `home/model.js`: `notHere(how, name)` gives "Forge cannot start Codex. Pick another agent or another place." (or "A terminal cannot start …").
- `sandOf({ draft, muster })` in `home/server.js`: the one function that knows which open place opens the agent of a Sandboxed start (`howOf`), its `kinds`, and why one is off (`why`, `off`). GET and POST both use it.
- `POST /start` with `accept: application/json`: a refusal has `field`, the question it is about: `repo`, `what`, `place`, `kind` or `model`. No field: it is about none of them.

**Steps, test first:**

1. Notes. Pattern: `placesOf` and `noPlace`, which already give the reason of a place that is off. The learning of #859 holds here: ask of each place both questions, is it up and can it start this agent. A draft is started by Home itself (`muster launch`), so no opener holds it.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-1-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-1-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-1-tests
diff --git a/home/start.test.js b/home/start.test.js
--- a/home/start.test.js
+++ b/home/start.test.js
@@ -4,3 +4,3 @@ import { createApp, actOf } from "./server.js";
 import { fakeCore, seed } from "./fake.js";
-import { REFUSED, PLACES, NO_KIND, NO_OPENER, noPlace } from "./model.js";
+import { repoIcon, REFUSED, PLACES, NO_KIND, NO_OPENER, noPlace, notHere } from "./model.js";
 import { CSS } from "./page.js";
@@ -128,3 +128,5 @@ test("GET /api/start gives each place with its words, its agent kinds, and the r
     ["sandboxed", "Sandboxed", "Works on a copy of the code with no internet and no logins. Each step is checked. Keeps going when you leave.", null]]);
-  assert.deepEqual(j.places.map((p) => p.kinds.map((k) => k.key)), [["claude", "codex"], ["claude"], ["claude", "codex"]]);
+  assert.deepEqual(j.places.map((p) => p.kinds.map((k) => k.key)), Array(3).fill(["claude", "codex"])); // every kind in every place: one it cannot start has its reason
+  assert.deepEqual(j.places.map((p) => p.kinds.map((k) => k.off)), [[null, null], [null, "Forge cannot start Codex. Pick another agent or another place."], [null, null]]);
+  assert.deepEqual(j.repos, [{ root: "/r/forge", label: "forge", icon: repoIcon("/r/forge") }]);
   assert.deepEqual(placeOf(j, "terminal").kinds, j.kinds);
@@ -140,3 +142,3 @@ test("GET /api/start: a place that cannot start is there with its reason", async
   const none = "No agent that can start there is installed on this machine.", window = "No Herdr window is open on this machine.", silent = "muster does not answer on this machine.";
-  assert.deepEqual(await off({ up: (how) => how === "forge" }), ["forge", window, null, null]);
+  assert.deepEqual(await off({ up: (how) => how === "forge" }), ["terminal", window, null, null]); // the wanted place, also when it is off: no other one is chosen for the person
   assert.deepEqual(await off({ up: (how) => how !== "forge" }), ["terminal", null, silent, null]);
@@ -147,3 +149,3 @@ test("GET /api/start: a place that cannot start is there with its reason", async
   assert.deepEqual(await off({ up: () => false }, false, { draft: "web-home" }), ["terminal", window, silent, null]); // a draft's run is started by Home itself
-  assert.deepEqual(await off({ first: "forge", up: (how) => how === "terminal" }), ["terminal", null, silent, null]);
+  assert.deepEqual(await off({ first: "forge", up: (how) => how === "terminal" }), ["forge", null, silent, null]);
 });
@@ -162,3 +164,3 @@ test("POST /start opens the agent in the place that was picked, and in the serve
   for (const [over, body, why] of [[{}, { how: "moon" }, "That place is not known. Nothing started."], [{ up: (how) => how !== "forge" }, { how: "forge" }, "muster does not answer on this machine."],
-    [{}, { how: "forge", agent: "codex" }, "In Forge cannot start that agent now. Pick another."]]) {
+    [{}, { how: "forge", agent: "codex" }, notHere("forge", "Codex")]]) {
     const { f, r } = await start(over, body);
@@ -213,2 +215,29 @@ test("a Sandboxed start with no draft opens its agent only in a place that can s
 
+test("Sandboxed offers every agent kind that an open place can start, whichever place is the server's own (#862)", async () => {
+  const claude = { key: "claude", name: "Claude Code", run: ["claude"], installed: true }, codex = { key: "codex", name: "Codex", run: ["codex", "--no-daemon"], installed: true };
+  const forgeFirst = (up = () => true) => { const s = setup({ first: "forge", up, kindsOf: async () => [claude, codex] }, gitOk); s.f.store.set("forge.agents", { "": [claude] }); return s; }; // Forge has no Codex, the terminal has
+  const boxed = async (s) => (await json(s.app, "/api/start", { repo: "/r/forge" })).places.map((p) => [p.key, p.kinds.map((k) => [k.key, k.off])]);
+  assert.deepEqual(await boxed(forgeFirst()), [["terminal", [["claude", null], ["codex", null]]], ["forge", [["claude", null], ["codex", notHere("forge", "Codex")]]], ["sandboxed", [["claude", null], ["codex", null]]]]);
+  const s = forgeFirst();
+  await s.app(POST("/start", { ...scratch, way: "sandboxed" }));
+  assert.deepEqual([s.f.opened.length, s.f.opened[0].how, s.f.opened[0].argv[0]], [1, "terminal", "codex"]);
+  const shut = forgeFirst((how) => how === "forge"); // the terminal is closed: Codex is shown, off
+  assert.deepEqual((await boxed(shut))[2], ["sandboxed", [["claude", null], ["codex", noPlace("Codex")]]]);
+  const draft = forgeFirst((how) => how === "forge"); // a draft's run opens no agent
+  assert.deepEqual((await json(draft.app, "/api/start", { repo: "/r/forge", draft: "web-home" })).places[2].kinds.map((k) => [k.key, k.off]), [["claude", null], ["codex", null]]);
+});
+
+// What the dialog shows and what a tap does are one rule: each kind in each place, with each set of open places.
+test("POST /start refuses exactly the kinds and places that GET /api/start gives as off, with the same reason and what it is about", async () => {
+  for (const [name, up] of [["both open", () => true], ["only Forge", (how) => how === "forge"], ["only the terminal", (how) => how === "terminal"], ["none", () => false]]) {
+    const places = (await json(setup({ up }).app, "/api/start", { repo: "/r/forge" })).places;
+    for (const p of places) for (const k of p.kinds) {
+      const { f, app } = setup({ up }, gitOk), way = p.key === "sandboxed" ? { way: "sandboxed" } : { way: "full-access", how: p.key };
+      const r = JSON.parse((await app({ ...POST("/start", { ...scratch, ...way, agent: k.key }), ...JSONS })).body), off = p.off ?? k.off;
+      assert.deepEqual([r.ok, r.field ?? null, f.opened.length], [!off, p.off ? "place" : k.off ? "kind" : null, off ? 0 : 1], [name, p.key, k.key].join());
+      if (off) assert.equal(r.toast.text, off);
+    }
+  }
+});
+
 test("the words of a place never say relay", () => assert.ok(!/relay/i.test(JSON.stringify(PLACES))));
@@ -243,3 +272,3 @@ test("POST /start refuses Sandboxed for a kind that cannot start a run while mus
 test("the default place with no agent kind installed is off before a start makes anything; a list not read yet still offers Claude", async () => {
-  const { f, app } = setup({}, gitOk);
+  const { f, app } = setup({ kindsOf: async () => [] }, gitOk);
   f.store.set("forge.agents", { "": [{ key: "pi", name: "Pi", run: ["pi"], installed: false }] });
```

```js task-1-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/api.test.js","_ELSEWHERE } from \".","_ELSEWHERE, repoIcon } from \"."],
  ["home/api.test.js","   assert.deepEqual(r, { ok: false, toast: { tone: \"stop\", title: \"T","   assert.deepEqual(r, { ok: false, field: \"what\", toast: { tone: \"stop\", title: \"T"],
  ["home/api.test.js","l: \"forge\" }], null,","l: \"forge\", icon: repoIcon(\"/r/forge\") }], null,"],
  ["home/api.test.js"," \"r/forge\" }, { root"," \"r/forge\", icon: repoIcon(\"/r/forge\") }, { root"],
  ["home/api.test.js"," \"q/forge\" }] });\n  "," \"q/forge\", icon: repoIcon(\"/q/forge\") }] });\n  "],
  ["home/api.test.js","ATCH), { ok: false, toast: { tone: \"","ATCH), { ok: false, field: \"what\", toast: { tone: \""],
  ["home/api.test.js","[over, why] of [[{ a","[over, why, field] of [[{ a"],
  ["home/api.test.js","ck again.\"], [{ titl","ck again.\", \"kind\"], [{ titl"],
  ["home/api.test.js","e a title.\"], [{ rep","e a title.\", \"what\"], [{ rep"],
  ["home/api.test.js","g started.\"],\n    [{","g started.\", \"repo\"],\n    [{"],
  ["home/api.test.js","ck again.\"]]) {\n    ","ck again.\", \"model\"]]) {\n    "],
  ["home/api.test.js"," }), { ok: false, toast: { tone: \"st"," }), { ok: false, ...(field ? { field } : {}), toast: { tone: \"st"],
  ["home/load.test.js","), { ok: false, message: \"Th","), { ok: false, field: \"place\", message: \"Th"],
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
awk '/^```js task-1-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```js task-1-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","e reason. A Sandboxe","e reason. The kinds of Sandboxed are those that are installed for some place, not only for the server's default one (#862). A Sandboxe"],
  ["home/AGENTS.md","ds hold it: its kinds are the installed ones that can work Sandboxed. `GET /ap","ds hold it. `GET /ap"],
  ["home/AGENTS.md","ts words, the agent kinds it can start and `off`, the reason it can start none now, or null: a place that is o","ts words, `off` (the reason it can start nothing now, or null) and `kinds`: every agent kind that is installed for some place, where one that this place cannot start has `off`, its reason (`notHere`, `noPlace` in `model.js`; #861). A place or a kind that is o"],
  ["home/AGENTS.md","ame reason and keeps the form. `POST /s","ame reason. A refusal of `POST /start` names in `field` what it is about (`repo`, `what`, `place`, `kind`, `model`), when it is about one of them. `POST /s"],
  ["home/load.js","rn { ok: false, message: \"Th","rn { ok: false, field: \"place\", message: \"Th"],
  ["home/model.js","{name}.`;\nexport con","{name}.`;\nexport const notHere = (how, name) => `${how === \"forge\" ? \"Forge\" : \"A terminal\"} cannot start ${name}. Pick another agent or another place.`;\nexport con"],
  ["home/server.js","R, noPlace, REFUSED,","R, noPlace, notHere, REFUSED,"],
  ["home/server.js","oxed start of the kinds in list. With no d","oxed start. kinds: every agent kind that is installed for some place, once, as the first open place knows it (#862: the server's own place alone can miss one).\n  // With no d"],
  ["home/server.js","rver's own\n  // first) th","rver's own first) th"],
  ["home/server.js","that kind, and why(k","that kind,\n  // and why(k"],
  ["home/server.js"," = async (list, { draft, m"," = async ({ draft, m"],
  ["home/server.js"," openers = draft ? [] : await Pro"," openers = await Pro"],
  ["home/server.js","openerOf));\n    const howOf = (a) => openers.find((o) => !o.off && o.kinds.s","openerOf)), open = openers.filter((o) => !o.off);\n    const kinds = [...open, ...openers.filter((o) => o.off)].flatMap((o) => o.kinds).filter((a, i, all) => all.findIndex((b) => b.key === a.key) === i);\n    const howOf = (a) => (draft ? null : open.find((o) => o.kinds.s"],
  ["home/server.js","ow ?? null, why = (a","ow ?? null), why = (a"],
  ["home/server.js"," return { kinds: list, howOf, w"," return { openers, kinds, howOf, w"],
  ["home/server.js","ed.off : !list.length ? NO_KIND : list.every(why","ed.off : !kinds.length ? NO_KIND : kinds.every(why"],
  ["home/server.js","ds, off }.\n  const p","ds, off }. Each has every kind that is installed for some place: one it cannot start is sent off with its reason, never left out (#861).\n  const p"],
  ["home/server.js","\n    const openers = await Promise.all(HOWS.map(openerOf)), sand = await sandOf(ownKinds().filter((a","\n    const sand = await sandOf({ draft, muster });\n    return [...HOWS.map((how) => sand.openers.find((o) => o.how === how)).map(({ how, kinds, off }) => ({ key: how, off, kinds: sand.kinds.map((a) => kinds.find((k) => k.key === a.key) ?? { ...a, off: notHere(how, a.name) }) })),\n      { key: \"sandboxed\", off: sand.off, kinds: sand.kinds.filter((a"],
  ["home/server.js","a.key) })), { draft, muster });\n    return [...openers.map(({ how, kinds, off }) => ({ key: how, kinds, off })),\n      { key: \"sandboxed\", kinds: sand.kinds.map((a) =","a.key) })).map((a) ="],
  ["home/server.js","why(a) })), off: sand.off }]; // a kind that no open place can start is sent off with its reason, never left out\n  };\n  //","why(a) })) }];\n  };\n  //"],
  ["home/server.js","t repos = v.repos.map((r) => ({ root: r.root, label: repoLabel(r, v.repos) })), now = ","t repos = reposOf(new Map()), now = "],
  ["home/server.js"," on)); };\n    const can = v.places.filter((p) => !p.off && p.key !== \"sandboxed\").map((p) => p.key);\n    return"," on)); };\n    return"],
  ["home/server.js","ped.how : can.includes(A.first) ? A.first : can[0] ?? A.first,\n      age","ped.how : A.first, // the wanted one, also when it is off: no other place is chosen for the person\n      age"],
  ["home/server.js","old()?.bad;\n    retur","old()?.bad, field = told()?.field; // field: what a refused Start is about (\"repo\", \"what\", \"place\", \"kind\" or \"model\"), for the app to say the reason there\n    retur"],
  ["home/server.js"," ok: false, toast: t"," ok: false, ...(field ? { field } : {}), toast: t"],
  ["home/server.js","ck = (text) => {\n      tell({ text, bad: true });\n     ","ck = (text, field) => {\n      tell({ text, bad: true, field });\n     "],
  ["home/server.js"," started.\") : go(\"/s"," started.\", \"repo\") : go(\"/s"],
  ["home/server.js"," already.\");\n       "," already.\", \"what\");\n       "],
  ["home/server.js"," started.\");\n       "," started.\", \"place\");\n       "],
  ["home/server.js","it sandOf(ownKinds(), { draft: s","it sandOf({ draft: s"],
  ["home/server.js","n back(off);\n       ","n back(off, \"place\");\n       "],
  ["home/server.js","why(agent));\n       ","why(agent), \"kind\");\n       "],
  ["home/server.js",";\n        if (!agent) return back(sandboxed || how === A.first ? \"That age",";\n        const name = agent || sandboxed ? null : (await sandOf({ muster: true })).kinds.find((a) => a.key === form.get(\"agent\"))?.name; // the name of a kind that is installed for the other place\n        if (!agent) return back(name ? notHere(how, name) : \"That age"],
  ["home/server.js","ck again.\" : `${PLACES[how].label} cannot start that agent now. Pick another.`); // neve","ck again.\", \"kind\"); // neve"],
  ["home/server.js","pm.refused);\n       ","pm.refused, \"model\");\n       "],
  ["home/server.js","ck(REFUSED);\n       ","ck(REFUSED, \"kind\");\n       "],
  ["home/server.js","ry again.\");\n       ","ry again.\", \"what\");\n       "],
  ["home/server.js"," a title.\");\n       "," a title.\", \"what\");\n       "],
  ["home/server.js","(p.message);\n       ","(p.message, p.field);\n       "],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/start.test.js home/api.test.js home/load.test.js`

## Task 2
**A button that needs the default place stays, off, with its reason; Start work is on when any place is**

**Exists because:** while the Herdr window is closed, a row loses its next step, Pause and Open agent with no word why, and the page can say only that rows have no button. `GET /api/start` is read again and again only to learn whether Forge can open an agent.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/api.test.js`, `home/app/logic.js`, `home/app/main.js`, `home/app/views.js`, `home/layout-check.mjs`, `home/list.test.js`, `home/page.js`, `home/row-action.test.js`, `home/server.js`, `home/start.test.js`

**Interfaces:** Takes nothing of Task 1 but its reasons (`PLACES[key].off` in `home/model.js`). Gives:
- An act of a row can be `{ label, off }` (and `nokey`): `off` is the reason, and there is no `post` and no `href`. `offAct(act, why)` in `home/server.js` makes it. It covers the next step, Open agent, Remove worktree and `Pause → issue`. The `Start`, `Resume` and `Plan` links of an issue or a draft stay on: the dialog says which place is off.
- Every Start button that is off has `aria-describedby="nowhere"`, the line on the page (`#nowhere`, "Start work is off: …") that says why: a finger and a screen reader get no tooltip.
- `up` of `GET /api/home` and `GET /api/backlog` is true when any place (terminal or Forge) is up. `canPause` is gone: the act carries it.
- `home/app/logic.js`: `NOWHERE` (the words when no place is up), `startOff(home)` (no second argument), and `buttonOf` gives `{ kind: "off", label, why }` for such an act.
- `home/app/main.js` no longer reads `/api/start` for the list (`loadPlaces`, `state.places`, `askedP` and `placed` are gone), and the line `NO_ROW_STEPS` of `views.js` is gone: each button says its own reason. The minute timer still reads Home again while no place is up.
- The walk of `home/layout-check.mjs` for a late answer about the places goes with that read. In its place: with only Forge open, Start work is on and a row's button is there, off, with its reason.

**Steps, test first:**

1. Notes. Pattern: an answer button that is off already draws disabled with its words (`Acts`, `buttonOf` in the list views). The rule is the owner's: an action that cannot be done is shown, disabled, with its reason, never hidden. `main` already keeps the word (Start or Resume) of a Backlog issue while no place is up, with its test in `home/backlog.test.js`: nothing to do there.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-2-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-2-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-2-tests
diff --git a/home/api.test.js b/home/api.test.js
--- a/home/api.test.js
+++ b/home/api.test.js
@@ -76,7 +76,10 @@ test("GET /api/home: a dev-loop read that never ends holds up no draw for a repo
 
-test("up of GET /api/home and /api/backlog is the default place's, whatever the other one can do", async () => {
-  for (const [up, want] of [[(how) => how === "forge", false], [(how) => how !== "forge", true], [() => false, false]]) {
+test("up of GET /api/home and /api/backlog is true when any place can open an agent; a button that needs the default place is there, off with its reason, while that one is down", async () => {
+  for (const [up, want, first] of [[(how) => how === "forge", true, "off"], [(how) => how !== "forge", true, "post"], [() => false, false, "off"]]) {
     const { app } = setup({ over: { up } });
-    assert.equal((await home(app)).up, want);
+    const h = await home(app), step = h.lanes.flatMap((l) => l.rows).find((r) => r.key === "t::/w/feat-x").acts[0];
+    assert.deepEqual([h.up, step.label, first in step], [want, "Start", true]);
+    if (step.off) assert.deepEqual(step, { label: "Start", off: "No Herdr window is open on this machine." }); // nothing to send
     assert.equal(JSON.parse((await app(rq({ path: "/api/backlog", query: new URLSearchParams("repo=/r/forge") }))).body).up, want);
+    for (const path of ["/next", "/pause"]) assert.equal((await send(app, path, { repo: "/r/forge", key: "t::/w/feat-x", track: "/w/feat-x", branch: "feat/x", step: "Start" })).ok, path === "/next" && !step.off, path); // the step's tap goes first, so Pause is refused also where it could run
   }
@@ -603,3 +606,3 @@ test("GET /api/track: the buttons are the rows' own list and Pause, each with th
   assert.deepEqual((await track(app)).rail.acts, [{ label: "Started", done: true }]);
-  assert.deepEqual((await track(trackSetup({ up: false }).app)).rail.acts, []);
+  assert.deepEqual((await track(trackSetup({ up: false }).app)).rail.acts, ["Resume", "Pause → issue"].map((label) => ({ label, off: "No Herdr window is open on this machine." })));
 });
diff --git a/home/start.test.js b/home/start.test.js
--- a/home/start.test.js
+++ b/home/start.test.js
@@ -32,3 +32,4 @@ test("actOf gives each row its step", () => {
   assert.deepEqual(act(f, "backlog:#7"), { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" });
-  assert.equal(act(f, "backlog:#7", { up: false }), null);
+  assert.deepEqual(act(f, "backlog:#7", { up: false }), { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" }); // the dialog says which place is off
+  assert.deepEqual(act(f, "t::/w/feat-x", { up: false, why: "No window." }), { label: "Start", off: "No window." });
   assert.equal(act(f, "run::c1:/r/forge"), null);
```

```js task-2-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/list.test.js","startOff, screenOf, ","startOff, NOWHERE, screenOf, "],
  ["home/list.test.js","ull, false]);\n  assert.deepE","ull, false]);\n  assert.deepEqual(of(\"idle\", { acts: [{ label: \"Start\", off: \"No window.\" }] }), [\"off\", \"Start\", true]); // the open part says why\n  assert.deepE"],
  ["home/list.test.js",", () => {\n  const off = [{ key: \"terminal\", off: \"No window.\" }, { key: \"forge\", off: \"Relay is off.\" }];\n  assert.e",", () => {\n  assert.e"],
  ["home/list.test.js","alse })), null); // the places are ","alse })), NOWHERE); // up: any place can open an agent","\n});\n\n// A vno"],
  ["home/list.test.js","e\");\n});\n\ntest(\"List","e\");\n});\n\ntest(\"a button whose place is down is drawn disabled with its reason: in the row, and as words in the open part\", () => {\n  const why = \"No Herdr window is open on this machine.\", row = ROW(T(\"idle\"), { acts: [{ label: \"Start\", off: why }, { label: \"Pause → issue\", off: why }] });\n  assert.deepEqual(draw(row).filter((n) => n.tag === \"button\" && n.props.disabled).map((n) => [txt(n), n.props.title, \"data-do\" in n.props]), [[\"Start\", why, false]]);\n  const open = draw(row, { open: true });\n  assert.deepEqual(open.filter((n) => n.tag === \"button\" && n.props.disabled).map((n) => [txt(n), n.props.title]), [[\"Start\", why], [\"Pause → issue\", why]]);\n  assert.ok(!open.some((n) => n.tag === \"form\"));\n  assert.deepEqual(open.filter((n) => has(n, \"hints\")).map(txt), [why]); // said once\n});\n\ntest(\"List"],
  ["home/list.test.js",": false }), places: [{ key: \"terminal\", off: \"No window.\" }] });\n  ass",": false }) });\n  ass"],
  ["home/list.test.js","title === \"No window.\"));\n  cons","title === NOWHERE));\n  cons"],
  ["home/list.test.js","k is off: No window.\"]); // said in","k is off: \" + NOWHERE]); // said in words, on the page","\n  assert.deepEqual(notes(page()),"],
  ["home/list.test.js","()), []);\n  assert.m","()), []);\n  assert.ok(off.some((n) => n.props.id === \"nowhere\" && has(n, \"note\")) && !page().some((n) => n.props.id === \"nowhere\"));\n  // The reason of each Start button that is off is that line, not only a tooltip: a finger and a screen reader have no tooltip.\n  for (const view of [\"home\", \"backlog\"]) {\n    const buttons = page({ view }, { home: HOME(TWO, { up: false }) }).filter((n) => n.tag === \"button\" && n.props.title === NOWHERE);\n    assert.ok(buttons.length > 2 && buttons.every((n) => n.props[\"aria-describedby\"] === \"nowhere\"), view);\n  }\n  assert.ok(off.some((n) => has(n, \"hplus\") && n.props.disabled && n.props[\"aria-describedby\"] === \"nowhere\"));\n  assert.m"],
  ["home/row-action.test.js","ame);\n    assert.equal(actOf(c.la","ame);\n    const why = \"No window.\", down = actOf(c.la"],
  ["home/row-action.test.js","p: false, agents }), null, c.name + \", with no multiplexer\");\n  }\n  ","p: false, why, agents }); // the default place is down: a link still leads, any other button is there with the reason and nothing to send\n    assert.deepEqual(down, c.web?.post ? { label: c.web.label, off: why } : c.web, c.name + \", with the default place down\");\n  }\n  "],
  ["home/row-action.test.js","p: false, agents }), rest, c.name + \", with no multiplexer\");\n  }\n  ","p: false, why: \"No window.\", agents }), [...(w?.post ? [{ label: w.label, off: \"No window.\", ...(c.kind === \"remove\" ? { nokey: true } : {}) }] : step), ...rest], c.name + \", with the default place down\");\n  }\n  "],
  ["home/row-action.test.js","plan\" });\n  assert.d","plan\" });\n  assert.deepEqual(actsOf(lane, row(track({ ahead: 0 })), { here, up: false, why: \"No window.\" }), [{ label: \"Start\", off: \"No window.\" }, { label: \"Remove worktree\", off: \"No window.\", nokey: true }]);\n  assert.d"],
  ["home/row-action.test.js"," up: false }), [{ label: \""," up: false, why: \"No window.\" }), [{ label: \"Start\", off: \"No window.\" }, { label: \""],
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
awk '/^```js task-2-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```js task-2-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","sitory or no place to open an agent, never because of the engine. The pict","sitory or while no place can open an agent (`startOff`; `up` in `/api/home` and `/api/backlog` is true when any place, a terminal or Forge, can), never because of the engine. A button that needs the server's default place (a row's next step, Open agent, Remove worktree, Pause) stays where it is while that place is down: the server sends it as `{ label, off }`, its reason and nothing to post (`offAct` in `server.js`), the page draws it disabled, and the open part of the row says the reason in words. It is never left out. The pict"],
  ["home/app/logic.js"," or null. places: GET /api/start's, read only while the server's default place is down. An engin"," or null. home.up: some place, a terminal or Forge, can open an agent. An engin"],
  ["home/app/logic.js","ng off: a Full access start needs none.\nexport const startOff = (home, places = null) => (!hom","ng off: a start in a terminal needs none.\nexport const NOWHERE = \"No agent can open on this machine now: no Herdr window is open and muster does not answer.\";\nexport const startOff = (home) => (!hom"],
  ["home/app/logic.js","t work in\"\n  : home.up || !places || places.some((p) => !p.off) ? null : places.map((p) => p.off).join(\" \"));\n\n// The","t work in\" : home.up ? null : NOWHERE);\n\n// The"],
  ["home/app/logic.js","ep?.pick;\n  if (step","ep?.pick;\n  if (step?.off) return { button: { kind: \"off\", label: step.label, why: step.off }, more: true }; // the open part says why\n  if (step"],
  ["home/app/main.js","is drawn. places: GET /api/start's, read only while the default place is down. track: the","is drawn. track: the"],
  ["home/app/main.js",": {}, open: null, places: null, tr",": {}, open: null, tr"],
  ["home/app/main.js","cklogs();\n  if (home.up) { placed = ++askedP; if (state.places) update({ places: null }); } else if (home.repos.length) loadPlaces(home.repos[0].root);\n  if ((gon","cklogs();\n  if ((gon"],
  ["home/app/main.js","(got) });\n};\n// Each ask takes the ","(got) });\n","};\n\n// An answ"],
  ["home/app/main.js","lost, open, places, track, p","lost, open, track, p"],
  ["home/app/main.js","true); // default place down: another one can c","true); // no place is up: one can c"],
  ["home/app/main.js","emeNow()} places=${places} />`}</div>","emeNow()} />`}</div>"],
  ["home/app/views.js",", needsSay } from \".",", needsSay, NOWHERE } from \"."],
  ["home/app/views.js","chat.js\";\n\n// Said while the server","chat.js\";\n","\n// Icon and M"],
  ["home/app/views.js","& !a.nokey) : null;\n","& !a.nokey && !a.off) : null;\n"],
  ["home/app/views.js"," ? a.label : a.href "," ? a.label : a.off ? html`<button type=\"button\" key=${a.label} class=${cls} disabled title=${a.off}>${a.label}</button>` : a.href "],
  ["home/app/views.js"," /></span>`;\n};\n\n// "," /></span>${[...new Set(row.acts.map((a) => a.off).filter(Boolean))].map((why) => html`<p class=\"hints\" key=${why}>${why}</p>`)}`;\n};\n\n// "],
  ["home/app/views.js","tle=${off}>${label}<","tle=${off} aria-describedby=${whyId(off)}>${label}<"],
  ["home/app/views.js","vg>`; };\n\nconst plur","vg>`; };\n\nconst whyId = (off) => (off === NOWHERE ? \"nowhere\" : null); // the line on the page that says why a Start button is off: a finger and a screen reader have no tooltip\nconst plur"],
  ["home/app/views.js","ed title=${off} aria-label=\"","ed title=${off} aria-describedby=${whyId(off)} aria-label=\""],
  ["home/app/views.js","itle=${off} aria-lab","itle=${off} aria-describedby=${whyId(off)} aria-lab"],
  ["home/app/views.js","t is drawn. places: GET /api/start's, or null.\nexport c","t is drawn.\nexport c"],
  ["home/app/views.js"," = \"light\", places = null, now = Da"," = \"light\", now = Da"],
  ["home/app/views.js","rtOff(home, places), head = ","rtOff(home), head = "],
  ["home/app/views.js","h ? html`<${Note} text=${\"Start work is off: \" + off} />` : home && !home.up ? html`<${Note} text=${NO_ROW_STEPS} />` : null}","h ? html`<p class=\"note\" id=\"nowhere\">Start work is off: ${off}</p>` : null}"],
  ["home/app/views.js","(a, i) => a.post !== \"/pause\" && !(a.do","(a, i) => !a.label.startsWith(\"Pause\") && !(a.do"],
  ["home/layout-check.mjs",");\n    // The default place is down: its places are read again with each read of Home (the minute timer is one), and a late answer of an older read is not put back.\n    awai",");\n    // No place is up: Home is read again each minute, also with no \"changed\", so a place that comes up turns Start work on. While the default place is down, a row's button is there, off, with its reason.\n    awai"],
  ["home/layout-check.mjs","ch;window.__held=[];window.fetch=asyn","ch;window.fetch=asyn"],
  ["home/layout-check.mjs","r('down');const r=await sf(u,o);if(window.__hold&&String(u).startsWith('/api/start'))await new Promise((x)=>__held.push(x));return r}\" });\n   ","r('down');return sf(u,o)}\" });\n   "],
  ["home/layout-check.mjs","ff\");\n    seeded.A.up = down;\n    a","ff\");\n    const stepOff = \"!!document.querySelector('[data-row] button[disabled][title=\\\"No Herdr window is open on this machine.\\\"]')\";\n    if (!(await run(stepOff))) lines.push(\"walk: with the default place down, no row's button is off with its reason","\");\n    seeded.A.up = allUp;\n    /"],
  ["home/page.js","flex:none}\n.tabs a{p","flex:none}.acts~.hints{margin:6px 0 0;font-size:12px;line-height:1.4;color:var(--muted)}\n.tabs a{p"],
  ["home/page.js","play:none}\n.tabs{ove","play:none}.rstate>.hints{display:block;grid-column:1/-1;grid-row:3}\n.tabs{ove"],
  ["home/server.js",": null;\n}\n// The sec",": null;\n}\n// A button that opens or shows an agent, while the place it needs is down: its label and the reason (why), and nothing to send. The page draws it disabled, so it is never a button that went away.\nconst offAct = (a, why) => (why && (a?.post || a?.focus) ? { label: a.label, off: why, ...(a.nokey ? { nokey: true } : {}) } : a);\n// The sec"],
  ["home/server.js","to /next, or \"Started\". What the ","to /next, \"Started\", or { label, off: why } while the server's default place can open no agent (up is false; why: its reason).\n// What the "],
  ["home/server.js","y maps it.\n// No multiplexer (up is false): no step. A row wi","y maps it. A link to Start work or to a chat needs no default place. A row wi"],
  ["home/server.js","p.\nexport function actOf(lane, row, { here, up, started ","p.\nexport const actOf = (lane, row, { up, why = NO_OPENER, ...at }) => offAct(stepOf(lane, row, at), up ? null : why);\nfunction stepOf(lane, row, { here, started "],
  ["home/server.js","ep;\n  if (!up || a.ask === ","ep;\n  if (a.ask === "],
  ["home/server.js","(a form), or focus (the fields of a POST /focus).\n// nokey","(a form), focus (the fields of a POST /focus), or off (why it cannot run now: it is drawn disabled, with nothing to send).\n// nokey"],
  ["home/server.js","e, row, { here, up, started, agents,","e, row, { here, up, why = NO_OPENER, started, agents,"],
  ["home/server.js","const a = actOf(lane, row, { here, up, started,","const a = stepOf(lane, row, { here, started,"],
  ["home/server.js","};\n  const step = !a","};\n  const off = up ? null : why, step = !a"],
  ["home/server.js","  return [step,\n    r && { lab","  return [offAct(step, off),\n    offAct(r && { lab"],
  ["home/server.js","k: true },\n    o.sto","k: true }, off),\n    o.sto"],
  ["home/server.js","Of(lane, row, { here, up: A.up(), started, agents: A.agents(null), e","Of(lane, row, { here, up: A.up(), why: PLACES[A.first].off, started, agents: A.agents(null), e"],
  ["home/server.js"," pause = !canPause(it) || (p"," pause = !pausable(it) || (p"],
  ["home/server.js","done: true } : { lab","done: true } : !A.up() ? { label: \"Pause → issue\", off: PLACES[A.first].off } : { lab"],
  ["home/server.js","ce (#743)\n  const canPause = (it) => A.up() && pausable(it); // the Pause button is drawn only when the multiplexer answers; the rule is model.js pausable\n  // What ","ce (#743)\n  // What "],
  ["home/server.js","hing, up: A.up(), said: (","hing, up: HOWS.some((how) => A.up(how)), said: ("],
  ["home/server.js","w(), up = A.up();\n      c","w(), up = HOWS.some((how) => A.up(how));\n      c"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/start.test.js home/api.test.js home/list.test.js home/row-action.test.js`

## Task 3
**The dialog's rules as pure functions, its table in the state map, and the walk**

**Exists because:** the dialog has what the person picked, what the server offers now and what the last start said; without one set of rules and a walk over their orders, a choice that went off can be sent or a typed text can go.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app/logic.js`, `home/model.js`, `home/server.js`, `home/start.test.js`, `home/states.js`, `home/states.test.js`

**Interfaces:** Takes `places[].kinds[].off` and `field` (Task 1). Gives, all in `home/app/logic.js`, with no DOM and no storage. A `pick` is `{ repo, first, text, also, issue, q, filled, place, mode, kind, model }`.
- `startKey(params, at)`: whose typed text it is: a draft's, an issue's, or that of the repository `at` that is picked in the dialog.
- `startDrafts()` gives `{ open(params), keep(params, pick, was), gone(params, pick), ran(params, pick) }`. `open`: the pick of a dialog that opens, with the kept text of its repository. `keep` keeps it and gives the pick to draw: for another repository than in `was` the text goes along, unless that repository has its own text. `gone`: the picked repository is not there any more, so none is picked and the text stays. `ran` ends a text when a start ran with exactly that text.
- `startFill(data, pick, saved)`: the first answer of `GET /api/start` for a repository fills place, mode, kind and model, from `saved` (the text of localStorage) where they can still be made, else the server's own. The place is the exception: when the wanted one is off, `place` is null, and no other place is chosen for the person, because it can have more reach (tools and logins). A later answer changes nothing.
- `startChoose({ pick, said, saved }, name, value)` gives the next `{ pick, said, saved }`. `name`: repo, text, also, issue, q, place, mode, kind, model.
- `startSays(data, pick)` gives `{ need, label, place, kinds, kind, model, plain, issue, issues, none }`. `need` null means that Start is on. The view, the send and the walk all ask it. `issue` is the picked one and always among `issues`, also while the list is not read (then only `{ number, title: "" }`). `issue.closed`: the list was read and does not have it; then `need` is "issue" and the label "Pick an open issue, or remove #5".
- `startBody(data, pick)`: the fields of `POST /start`, or null while something is missing. `startSaid(result)`: `{ text, bad, lost, field }`.
- `home/states.js`: `START_STATES` and `START_STEPS` (`[step, from, to, rule]`). `POST /start` with an issue takes `brief` too: what the person typed beside the issue goes to the agent.

**Steps, test first:**

1. Notes. Pattern: tables 1 to 3 of `home/states.js` and `walk({ init, view, actions, invariants, liveness })` in `home/states.test.js`. The walk makes its offers with the real server (`createApp` over `fakeCore`), once with every place open and once for each place closed, and calls the real functions above: no hand model. It runs as six walks (one repository with every choice; two repositories with their own texts and last choices; and the picked issue with the list as it was read, with that issue closed, empty, and not read, where each answer takes its time, so "loading" is walked too) so that each stays far under the limit of 30,000 states. Its properties can each be false: a test breaks one thing at a time (a `startFill` that swaps a place that is off, a `startChoose` that loses the text, a refusal that forgets the kept text, a read that drops a closed issue) and expects the walk to fail. "A choice that is off is never sent" is also held against the server: `start.test.js` (Task 1) posts each place and kind and expects a refusal for exactly those that GET gives as off.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-3-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
```

```diff task-3-tests
diff --git a/home/start.test.js b/home/start.test.js
--- a/home/start.test.js
+++ b/home/start.test.js
@@ -6,2 +6,3 @@ import { repoIcon, REFUSED, PLACES, NO_KIND, NO_OPENER, noPlace, notHere } from
 import { CSS } from "./page.js";
+import { startDrafts, startFill, startChoose, startSays, startBody, startSaid, unanswered } from "./app/logic.js";
 
@@ -311,2 +312,5 @@ test("an issue: POST /start reads it from GitHub", async () => {
   assert.equal(f.opened[0].task, "/forge:start #7 --mode ask --sandboxed --agent claude");
+  const h = setup({}, (cmd) => (cmd === "gh" ? { code: 0, stdout: JSON.stringify(issues) } : {})); // what the person typed beside the issue goes along
+  await h.app(POST("/start", { ...form, brief: " Keep the old route. " }));
+  assert.equal(h.f.opened[0].task, "/forge:start #7\n\nKeep the old route.\n\n--mode ask --sandboxed --agent claude");
   const g = setup();
@@ -564 +568,112 @@ test("the Start data lists the agent kinds and, for each, its models, in one ord
 });
+
+// The dialog's own rules (app/logic.js) on the server's real answer. states.test.js walks them; here are the values.
+const offer = async (q = {}, over, run = withLoop(LOOP)) => json(setup(over, run).app, "/api/start", { repo: "/r/forge", ...q });
+const opened = (data, params = { repo: "/r/forge" }, saved = null) => startFill(data, startDrafts().open(params), saved);
+const chosen = (pick, ...steps) => steps.reduce((at, [name, value]) => startChoose(at, name, value), { pick });
+
+test("the dialog opens with the server's choices, or the person's last ones in that repository where they can still be made", async () => {
+  const data = await offer(), made = (p) => [p.place, p.mode, p.kind, p.model];
+  assert.deepEqual(made(opened(data)), ["terminal", "ask", "claude", ""]);
+  const { saved } = chosen(opened(data), ["place", "sandboxed"], ["mode", "yolo"], ["kind", "codex"], ["model", "haiku"]);
+  assert.deepEqual(JSON.parse(saved), { "/r/forge": { place: "sandboxed", mode: "yolo", kind: "codex", model: "haiku" } });
+  assert.deepEqual(made(opened(data, undefined, saved)), ["sandboxed", "yolo", "codex", "haiku"]);
+  assert.deepEqual(made(opened(await offer({}, {}, withLoop("build-model: opus\ncodex-models: opus=gpt-6.2-sol\n")), undefined, saved)), ["sandboxed", "yolo", "codex", ""]); // that model is gone
+  assert.deepEqual(made(opened(await offer({}, { up: (how) => how === "forge" }), undefined, saved)), ["sandboxed", "yolo", "claude", ""]); // no open place can start Codex
+  const other = JSON.stringify({ "/r/forge": { place: "terminal", mode: "moon", kind: "codex", model: "" }, "/r/other": { place: "sandboxed" } });
+  assert.deepEqual(made(opened(await offer({}, { up: (how) => how === "forge" }), undefined, other)), [null, "ask", "codex", ""]); // the terminal is closed: no other place is chosen for the person
+  for (const bad of [null, "", "{", "null", "[]", '{"/r/forge":null}']) assert.deepEqual(made(opened(data, undefined, bad)), ["terminal", "ask", "claude", ""], String(bad));
+  assert.equal(opened(await offer({}, { up: () => false })).place, null); // no place is on: none is picked
+});
+
+test("when the wanted place is off the dialog picks none, whichever place it is, and says so; the last choice is kept", async () => {
+  const last = (place) => JSON.stringify({ "/r/forge": { place, mode: "ask", kind: "claude", model: "" } }), s = setup({}, withLoop(LOOP)); s.f.store.delete("forge.muster.");
+  const noMuster = await json(s.app, "/api/start", { repo: "/r/forge" });
+  for (const [name, data, wanted, saved] of [["Sandboxed", noMuster, "sandboxed", last("sandboxed")], ["Terminal", await offer({}, { up: (how) => how === "forge" }), "terminal", last("terminal")],
+    ["In Forge", await offer({}, { up: (how) => how === "terminal" }), "forge", last("forge")], ["the server's own", await offer({}, { up: (how) => how === "forge" }), "terminal", null]]) {
+    const pick = chosen(opened(data, undefined, saved), ["text", "Fix it"]).pick, says = startSays(data, pick);
+    assert.ok(data.places.some((p) => !p.off), name); // another place could be picked
+    assert.deepEqual([pick.place, says.need, says.label, startBody(data, pick), pick.kind], [null, "place", "Pick where it works", null, "claude"], name);
+    const mode = startChoose({ pick, saved }, "mode", "yolo"); // another choice does not forget the wanted place
+    assert.equal(JSON.parse(mode.saved)["/r/forge"].place ?? "terminal", wanted, name);
+  }
+});
+
+test("a later answer of the server moves no choice, also when it is off now; the button says what is missing", async () => {
+  const pick = chosen(opened(await offer()), ["text", "Fix it"], ["kind", "codex"]).pick, shut = await offer({}, { up: (how) => how === "forge" });
+  assert.equal(startFill(shut, pick), pick);
+  const says = (data, p) => { const s = startSays(data, p); return [s.label, s.need, startBody(data, p) === null]; };
+  assert.deepEqual(says(await offer(), pick), ["Start", null, false]);
+  assert.deepEqual(says(shut, pick), ["Pick where it works", "place", true]);
+  assert.deepEqual(says(shut, chosen(pick, ["place", "forge"]).pick), ["Pick another agent", "kind", true]);
+  assert.deepEqual(says(await offer(), chosen(pick, ["text", "  "]).pick), ["Say what to do first", "what", true]);
+  assert.deepEqual(says(null, startDrafts().open({})), ["Start", "load", true]);
+  assert.deepEqual(says({ repo: null, repos: [] }, startDrafts().open({})), ["Pick a repo first", "repo", true]);
+  assert.deepEqual(says(await offer(), chosen(pick, ["repo", "/r/other"]).pick), ["Start", "load", true]); // the other repository is still read
+  assert.deepEqual(says(await offer({}, {}, withLoop("codex-models: opus=gpt-6.2-sol\n")), chosen(pick, ["model", "haiku"]).pick), ["Pick another model", "model", true]);
+});
+
+test("the issues of the dialog: every word counts, at most 50 are drawn, and the picked one stays in sight", async () => {
+  const data = await offer(), issues = Array.from({ length: 60 }, (_, i) => ({ number: i + 1, title: i % 2 ? "Fix the build" : "Seven", meta: "" })), many = { ...data, issues }, at = (p, q, d = many) => startSays(d, { ...p, q });
+  const pick = opened(data), picked = chosen(pick, ["issue", 60]).pick;
+  assert.deepEqual([at(pick, "").issues.length, at(pick, "BUILD fix").issues.length, at(pick, "#12").issues.map((i) => i.number)], [50, 30, [12]]);
+  assert.deepEqual([at(picked, "").issues[0].number, at(picked, "").issues.length, at(picked, "zzz").issues.map((i) => i.number), at(picked, "zzz").none, at(pick, "zzz").none], [60, 51, [60], true, true]);
+  const shown = (d) => { const s = startSays(d, { ...picked, text: "Fix it" }), b = d && startBody(d, { ...picked, text: "Fix it" }); return [s.issue.number, s.issues.includes(s.issue), !!s.issue.closed, s.label, b?.issue ?? null, !!b]; };
+  for (const [name, d, want] of [["listed", many, [false, "Start", 60, true]], ["not read", { ...data, issues: null }, [false, "Start", 60, true]], ["none open", { ...data, issues: [] }, [true, "Pick an open issue, or remove #60", null, false]],
+    ["closed", { ...data, issues: issues.slice(0, 9) }, [true, "Pick an open issue, or remove #60", null, false]], ["loading", null, [false, "Start", null, false]]]) assert.deepEqual(shown(d), [60, true, ...want], name); // what is sent is what is drawn, or nothing
+  const closed = { ...data, issues: [] }, off = chosen(picked, ["text", "Fix it"], ["issue", 60]).pick;
+  assert.deepEqual([startSays(closed, off).label, startBody(closed, off).title], ["Start", "Fix it"]); // the person removed it: now it is new work
+  assert.equal(chosen(picked, ["issue", 60]).pick.issue, null); // the picked one again lets it go
+});
+
+test("what the dialog sends: the text's first line is the title and the rest the brief, an issue takes the text along, and Sandboxed names no place", async () => {
+  const data = await offer(), body = (...steps) => startBody(data, chosen(opened(data), ...steps).pick), base = { repo: "/r/forge", way: "full-access", how: "terminal", mode: "ask", agent: "claude" };
+  assert.deepEqual(body(["text", " Fix it "]), { ...base, from: "scratch", title: "Fix it", brief: "" });
+  assert.deepEqual(body(["text", "Fix it\n\nOnly on a phone.\n"], ["also", true], ["place", "forge"]), { ...base, how: "forge", from: "scratch", title: "Fix it", brief: "Only on a phone.", also: "on" });
+  assert.deepEqual(body(["issue", 7]), { ...base, from: "issue", issue: 7 });
+  const { how: _, ...boxed } = { ...base, way: "sandboxed", mode: "auto", agent: "codex", custom: "1", "model.codex": "haiku:gpt-6-luna" };
+  assert.deepEqual(body(["text", "Keep the old route"], ["issue", 7], ["place", "sandboxed"], ["mode", "auto"], ["kind", "codex"], ["model", "haiku"]), { ...boxed, from: "issue", issue: 7, brief: "Keep the old route" });
+  const draft = await offer({ draft: "web-home" }), planned = chosen(opened(draft), ["model", "opus"], ["place", "sandboxed"]).pick;
+  assert.deepEqual(startBody(draft, planned), { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "ask", agent: "claude" }); // that run uses the engine's model
+});
+
+test("the text of a repo is there again when its dialog opens again and never in another repo's, each issue has its own, and a start that ran ends it", () => {
+  const drafts = startDrafts(), top = { repo: "/r/a" }, row = { repo: "/r/a", issue: "7" }, typed = { ...drafts.open(top), text: "Fix it", issue: 9 };
+  drafts.keep(top, typed);
+  assert.deepEqual([drafts.open(top).text, drafts.open(top).first, drafts.open(top).issue, drafts.open({}).repo, drafts.open({}).text], ["Fix it", "Fix it", 9, "/r/a", "Fix it"]);
+  assert.deepEqual([drafts.open({ repo: "/r/b" }).text, drafts.open({ repo: "/r/b" }).issue], ["", null]);
+  drafts.keep({ repo: "/r/b" }, { ...drafts.open({ repo: "/r/b" }), text: "For b" });
+  assert.deepEqual([drafts.open(top).text, drafts.open({ repo: "/r/b" }).text], ["Fix it", "For b"]);
+  drafts.ran({ repo: "/r/b" }, drafts.open({ repo: "/r/b" })); // only its own
+  assert.deepEqual([drafts.open(top).text, drafts.open({ repo: "/r/b" }).text, drafts.open({}).repo], ["Fix it", "", null]);
+  assert.deepEqual([drafts.open(row).text, drafts.open(row).issue], ["", 7]);
+  drafts.keep(row, { ...drafts.open(row), issue: null, text: "And that" });
+  assert.deepEqual([drafts.open(row).text, drafts.open(row).issue, drafts.open(top).text], ["And that", 7, "Fix it"]); // the row that was tapped names the issue
+  drafts.ran(top, { ...typed, text: "Older text" }); assert.equal(drafts.open(top).text, "Fix it"); // typed since
+  drafts.ran(top, typed); assert.equal(drafts.open(top).text, "");
+  assert.deepEqual([drafts.open({ repo: "/r/a", title: "T", brief: "B\nC", also: "on" }).text, drafts.open({ also: "on" }).also], ["T\nB\nC", true]); // an address of a form that was posted with no app
+});
+
+test("another repo in the dialog: the text goes along, unless that repo has its own; no text is lost", () => {
+  const drafts = startDrafts(), a = { repo: "/r/a" }, b = { repo: "/r/b" }, type = (params, text) => drafts.keep(params, { ...drafts.open(params), text }), to = (params, pick, repo) => drafts.keep(params, startChoose({ pick }, "repo", repo).pick, pick);
+  const moved = to(a, type(a, "Fix it"), "/r/b");
+  assert.deepEqual([moved.text, moved.repo, drafts.open(b).text, drafts.open(a).text], ["Fix it", "/r/b", "Fix it", ""]); // typed first, then the repo
+  type(a, "For a");
+  const back = to(b, drafts.open(b), "/r/a");
+  assert.deepEqual([back.text, back.first, drafts.open(a).text, drafts.open(b).text], ["For a", "For a", "For a", "Fix it"]);
+});
+
+test("a repo that is not there any more is forgotten: none is picked, the text stays, and the next dialog does not ask for it", () => {
+  const drafts = startDrafts(), a = { repo: "/r/a" }, pick = drafts.keep(a, { ...drafts.open(a), text: "Fix it", issue: 9 }), left = drafts.gone(a, pick);
+  assert.deepEqual([left.repo, left.issue, left.text], [null, null, "Fix it"]);
+  assert.deepEqual([drafts.open({}).repo, drafts.open({}).text, drafts.open(a).text], [null, "Fix it", ""]);
+});
+
+test("startSaid: a refusal is its reason and its question; a lost answer says that it may have run", () => {
+  const toast = { title: "That failed", text: "That draft is gone." };
+  assert.deepEqual(startSaid({ ok: false, field: "place", toast }), { text: "That draft is gone.", bad: true, lost: false, field: "place" });
+  const lost = startSaid(unanswered(undefined));
+  assert.deepEqual([lost.lost, lost.field, lost.text], [true, null, "Could not reach web Home. It may have run: look at Home before you try again."]);
+  const pick = startDrafts().open({});
+  assert.deepEqual([startChoose({ pick, said: lost }, "text", "x").said, startChoose({ pick, said: { ...lost, lost: false } }, "text", "x").said], [lost, null]);
+});
diff --git a/home/states.test.js b/home/states.test.js
--- a/home/states.test.js
+++ b/home/states.test.js
@@ -7,3 +7,3 @@ import { TONES } from "./design.js";
 import { tapsOf } from "./app/taps.js";
-import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay } from "./app/logic.js";
+import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay, startKey, startDrafts, startFill, startChoose, startSays, startBody, startSaid } from "./app/logic.js";
 import { createApp } from "./server.js";
@@ -11,3 +11,3 @@ import { fakeCore, seed } from "./fake.js";
 import { emptyData } from "./load.js";
-import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS, WHERE, WHERE_STEPS, WHERE_DATA } from "./states.js";
+import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS, WHERE, WHERE_STEPS, WHERE_DATA, START_STATES, START_STEPS } from "./states.js";
 
@@ -404 +404,122 @@ test("where: the count beside a view is the number of rows that its list shows f
 });
+
+// --- Table 4: the Start work dialog ---
+// GET /api/start's own answers, from the real server: two repositories, with the Herdr window open and closed (Forge is open in both, and has no Codex). /r/a has two issues, #7 and #9; its list is also there with #7 closed, with none, and not read (GitHub did not answer).
+const SHAPES = { listed: [ISSUE, { ...ISSUE, number: 9, title: "Nine" }], closed: [{ ...ISSUE, number: 9, title: "Nine" }], empty: [], unread: null };
+const offers = {};
+for (const [machine, up] of [["open", () => true], ["closed", (how) => how === "forge"]]) for (const [issues, list] of Object.entries(SHAPES)) {
+  const f = fakeCore({ up }); seed(f);
+  f.core.repos = ["/r/a", "/r/b"].map((root) => ({ ...f.core.repos[0], root }));
+  for (const [root, data] of [["/r/a", list], ["/r/b", []]]) f.store.set(f.core.issuesKey(null, root), { at: Date.now(), data });
+  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
+  for (const repo of ["/r/a", "/r/b", ""]) offers[machine + issues + repo] = JSON.parse((await app({ method: "GET", path: "/api/start", query: new URLSearchParams(repo ? { repo } : {}), form: new URLSearchParams(""), headers: {} })).body);
+}
+const DOORS = [{}, { repo: "/r/a" }, { repo: "/r/b" }, { repo: "/r/a", issue: "7" }], TEXT = "Fix it";
+const SAYS = { place: "off", kind: "off", what: "That was started already." };
+// The world as main.js keeps it: the address (params, null: closed), the pick, the last read of what is offered, the kept texts, localStorage's text, what the last start said, and the one start on its way.
+// issues: which of SHAPES the list is now. slow: an answer of the server is a step of its own ("the choices come"), else it is there at once. refused: what a refusal does to the kept texts, nothing.
+const world4 = (logic = {}) => ({ fill: startFill, choose: startChoose, refused: () => {}, slow: false, issues: "listed", ...logic, machine: "open", params: null, pick: null, data: null, drafts: startDrafts(), saved: null, said: null, tap: null });
+const read4 = (w) => { w.data = offers[w.machine + w.issues + (w.pick.repo ?? "")]; w.pick = w.fill(w.data, w.pick, w.saved); };
+const choose4 = (name) => (w, value) => {
+  const list = { place: w.data?.places, kind: startSays(w.data, w.pick).kinds }[name];
+  if (list?.find((x) => x.key === value).off) return; // the browser's own rule: a choice that is off takes no tap
+  const was = w.pick; Object.assign(w, w.choose(w, name, value)); w.pick = w.drafts.keep(w.params, w.pick, was);
+  if (name === "repo") read4(w);
+};
+const RESULT4 = {
+  ran: () => ({ ok: true, toast: toastOf({ done: { text: "Agent started in /w" } }), location: "/" }),
+  refused: (field) => ({ ok: false, field, toast: toastOf({ done: { text: SAYS[field], bad: true } }) }),
+  lost: () => unanswered(undefined),
+};
+const HOME4 = { page: "home", repo: undefined, path: undefined }, DIALOG = { page: "start", repo: undefined, path: undefined };
+const answer4 = (how) => (w, field) => {
+  const { tap } = w, there = w.params !== null && tap.there, now = there ? DIALOG : HOME4, result = RESULT4[how](field); w.tap = null;
+  if (result.ok) w.drafts.ran(tap.params, tap.pick); else w.refused(w.drafts, tap);
+  const next = answered(result, { at: DIALOG, now, openConfirm: null, own: null, route: { page: there ? "start" : "home", params: w.params ?? {} }, under: { page: "home", params: {} }, start: true, offScreen: !there });
+  if (next.stays) { w.said = startSaid(result); if (!result.lost) read4(w); }
+  if (next.go) close4(w);
+};
+const view4 = (w) => {
+  const s = w.pick && startSays(w.data, w.pick), at = s && w.data?.places?.find((p) => p.key === w.pick.place), list = w.data?.issues;
+  const state = !w.params ? "closed" : w.tap ? "starting" : w.said ? (w.said.lost ? "lost" : "refused") : { load: "loading", issue: "issue-closed", what: "open-empty", place: "place-off", kind: "kind-off" }[s.need] ?? (s.need ? "need: " + s.need : "open-ready");
+  return { state, machine: w.machine, issues: w.issues, loading: !!w.pick && !w.data, door: w.params && startKey(w.params), asks: !!w.pick && w.pick.repo === null, pick: w.pick && { repo: w.pick.repo, text: w.pick.text, issue: w.pick.issue, place: w.pick.place, kind: w.pick.kind },
+    // what the data itself says, worked out here and not by startSays
+    given: !!w.pick && (w.pick.issue === null ? !!w.pick.text : !list || list.some((i) => i.number === w.pick.issue)), placeOff: at?.off ?? (at ? null : "none"), kindOff: at?.kinds.find((k) => k.key === w.pick.kind)?.off ?? null,
+    plates: s?.issues.map((i) => i.number) ?? [], plate: (s?.issues.includes(s.issue) && s.issue?.number) || null, // the issues that are drawn, and the one that is drawn as picked
+    on: !!s && !s.need, label: s?.label ?? null, body: s && startBody(w.data, w.pick), sent: w.tap?.body ?? null, said: w.said?.field ?? null,
+    texts: DOORS.map((d) => w.drafts.open(d).text), saved: w.saved };
+};
+const on4 = (v) => v.state !== "closed" && v.state !== "starting", read = (v) => on4(v) && !v.asks && !v.loading, place4 = (body) => (body.way === "sandboxed" ? "sandboxed" : body.how), blank = (v) => ({ ...v, said: null, saved: null });
+const offIn = (machine, body) => { const p = offers[machine + "listed" + body.repo].places.find((x) => x.key === place4(body)); return p.off ? "place" : p.kinds.find((k) => k.key === body.agent).off ? "kind" : null; };
+const same4 = (keys) => (a, b) => keys.filter((k) => !same(a.pick[k], b.pick[k])).map((k) => k + " changed").join() || null;
+// The place a dialog has to open with: the person's last one in that repository, else the server's (the terminal); when it is off, none.
+const place4of = (v) => { const want = JSON.parse(v.saved ?? "{}")[v.pick.repo]?.place ?? "terminal"; return offers[v.machine + v.issues + v.pick.repo].places.find((p) => p.key === want).off ? null : want; };
+const open4 = (w, p) => { w.params = p; w.pick = w.drafts.open(p); if (!w.slow) read4(w); }, close4 = (w) => Object.assign(w, { params: null, pick: null, data: null, said: null });
+const opened4 = (b) => (b.asks || b.loading ? null : b.pick.place !== place4of(b) ? "a place was chosen for the person" : b.pick.place && b.kindOff ? "it opened with a choice that is off" : null);
+const STEPS4 = [
+  { name: "open", params: DOORS, can: (v) => v.state === "closed" && !v.sent, apply: open4,
+    post: (a, b, p) => (b.pick.text !== a.texts[DOORS.indexOf(p)] ? "the typed text is not there again" : !b.asks && ((p.repo && b.pick.repo !== p.repo) || (p.issue && b.pick.issue !== 7)) ? "it is not what was tapped" : opened4(b)) },
+  { name: "the choices come", params: [0], can: (v) => v.loading, apply: read4, post: (a, b) => (b.loading ? "it still loads" : same4(["repo", "text", "issue"])(a, b) ?? opened4(b)) },
+  { name: "type", params: [TEXT, ""], can: on4, apply: choose4("text"), post: (a, b, p) => (b.pick.text !== p ? "not typed" : same4(["repo", "issue", "place", "kind"])(a, b)) },
+  { name: "pick an issue", params: [7], can: (v, p) => on4(v) && v.plates.includes(p), apply: choose4("issue"), post: (a, b, p) => (b.pick.issue !== (a.pick.issue === p ? null : p) ? "not picked" : same4(["repo", "text", "place", "kind"])(a, b)) },
+  { name: "pick a repo", params: ["/r/a", "/r/b"], can: on4, apply: choose4("repo"), post: (a, b, p) => {
+    if (b.pick.repo !== p) return "not picked";
+    if (a.pick.repo === p) return a.pick.text !== b.pick.text ? "the text changed" : null;
+    const own = a.texts[DOORS.findIndex((d) => d.repo === p)], was = DOORS.findIndex((d) => d.repo === a.pick.repo); // the text goes along, or that repository's own comes and this one stays with its repository
+    return b.pick.text !== (own || a.pick.text) ? "a text is gone" : own && was >= 0 && b.texts[was] !== a.pick.text ? "the other repo's text is gone" : b.pick.issue ? "the issue stayed" : opened4(b);
+  } },
+  { name: "pick a place", params: ["terminal", "forge", "sandboxed"], can: read, apply: choose4("place"), post: (a, b, p) => (b.pick.place !== p && b.pick.place !== a.pick.place ? "another one is picked" : same4(["repo", "text", "issue", "kind"])(a, b)) },
+  { name: "pick an agent", params: ["claude", "codex"], can: read, apply: choose4("kind"), post: same4(["repo", "text", "issue", "place"]) },
+  { name: "a place opens or closes", params: [0], apply: (w) => { w.machine = w.machine === "open" ? "closed" : "open"; }, post: (a, b) => (same({ ...a, machine: 0 }, { ...b, machine: 0 }) ? null : "it changed the dialog") },
+  { name: "the picked issue closes", params: [0], can: (v) => ["listed", "unread"].includes(v.issues) && (v.pick?.issue === 7 || v.sent?.issue === 7), apply: (w) => { w.issues = "closed"; }, post: (a, b) => (same({ ...a, issues: 0 }, { ...b, issues: 0 }) ? null : "it changed the dialog") },
+  { name: "press Start", params: [0], can: on4, pre: (v) => v.on, apply: (w) => { const body = startBody(w.data, w.pick); if (body) { w.said = null; w.tap = { body, params: w.params, pick: w.pick, there: true }; } },
+    post: (a, b) => (b.state !== "starting" ? "it did not start" : !same(b.sent, a.body) || (b.sent.issue ?? null) !== a.plate ? "it sent something else than it showed" : null) },
+  { name: "the answer: ran", params: [0], can: (v) => v.sent && !offIn(v.machine, v.sent), apply: answer4("ran"), post: (a, b) => (b.state !== "closed" ? "it is still open" : b.texts.includes(TEXT) && (a.sent.title === TEXT || a.sent.brief === TEXT) && b.texts.filter(Boolean).length >= a.texts.filter(Boolean).length ? "its text is still kept" : null) },
+  { name: "the answer: refused", params: ["place", "kind", "what"], can: (v, p) => v.sent && (offIn(v.machine, v.sent) ?? "what") === p, apply: answer4("refused"), // the server refuses what is off on the machine now (start.test.js asks the real one)
+    post: (a, b, p) => (!same(a.texts, b.texts) ? "a text is gone" : a.state === "closed" ? null : !same(a.pick, b.pick) ? "a value changed" : b.said !== p ? "it does not say what it is about" : null) },
+  { name: "close, then open again", params: [0], can: (v) => v.state === "refused", apply: (w) => { const p = w.params.repo && w.params.repo !== w.pick.repo ? { repo: w.pick.repo } : w.params; close4(w); open4(w, p); }, post: (a, b) => (b.pick.text !== a.pick.text || !same(a.texts, b.texts) ? "the typed text is gone" : b.said ? "the old reason is still there" : opened4(b)) },
+  { name: "the answer: lost", params: [0], can: (v) => !!v.sent, apply: answer4("lost"), post: (a, b) => (!same(a.texts, b.texts) || (a.state !== "closed" && !same(a.pick, b.pick)) ? "a value changed" : null) },
+  { name: "close", params: [0], can: (v) => v.state !== "closed", pre: (v) => v.state !== "starting", apply: (w) => { if (!w.tap) close4(w); }, post: (a, b) => (same(a.texts, b.texts) ? null : "a text is gone") },
+  { name: "go back", params: [0], can: (v) => v.state === "starting", apply: (w) => { w.tap.there = false; close4(w); }, post: (a, b) => (same(a.texts, b.texts) ? null : "a text is gone") },
+];
+const INVARIANTS4 = [
+  { name: "the button is on only when there is something to do, and the place and the agent that are picked are on", holds: (v) => v.state === "closed" || v.asks || v.on === (!v.loading && v.given && !v.placeOff && !v.kindOff) },
+  { name: "with the button off nothing can be sent", holds: (v) => v.state === "closed" || v.on === (v.body !== null) },
+  { name: "the button says Start or what is missing", holds: (v) => v.state === "closed" || (v.label === "Start") === (v.on || v.loading) },
+  { name: "the picked issue is always drawn as picked", holds: (v) => v.state === "closed" || v.pick.issue === v.plate },
+  { name: "the issue sent equals the issue plate shown, or none", holds: (v) => !v.body || (v.body.issue ?? null) === v.plate },
+  { name: "what goes out is the place and the agent that are drawn as picked", holds: (v) => !v.body || (place4(v.body) === v.pick.place && v.body.agent === v.pick.kind && v.body.repo === v.pick.repo) },
+  { name: "a place or an agent that the dialog knows is off is never sent", holds: (v) => !v.body || (!v.placeOff && !v.kindOff) },
+  { name: "the dialog without a repo asks for one", holds: (v) => !v.asks || v.label === "Pick a repo first" },
+];
+const LIVE4 = [
+  { name: "a start on its way always ends", by: STEPS4.map((s) => s.name).filter((n) => n.startsWith("the answer")), from: (v) => !!v.sent, to: (v) => !v.sent },
+  { name: "every open dialog can come to a start", by: ["the choices come", "type", "pick an issue", "pick a repo", "pick a place", "pick an agent", "press Start"], from: on4, to: (v) => v.state === "starting" },
+  { name: "the dialog can always be closed", by: ["close", ...STEPS4.map((s) => s.name).filter((n) => n.startsWith("the answer"))], from: () => true, to: (v) => v.state === "closed" },
+];
+// More than one walk, so that none has too many states: one repository with every place, agent and machine; two repositories with their own last choices; and the picked issue with each shape of the list, while each answer takes its time.
+const ONE = { open: [DOORS[1], DOORS[3]], "pick a repo": [], "the picked issue closes": [] }, TWO = { open: [DOORS[0], DOORS[2]], "pick a place": ["terminal", "sandboxed"], "the picked issue closes": [], "a place opens or closes": [] };
+const LIST = { open: [DOORS[1], DOORS[3]], "pick a repo": [], "pick an issue": [7, 9], "pick a place": [], "pick an agent": [], "a place opens or closes": [] };
+const walk4 = (part, logic, live = LIVE4) => walk({ init: () => world4(logic), view: view4, actions: STEPS4.map((s) => ({ ...s, params: part[s.name] ?? s.params })), invariants: INVARIANTS4, liveness: live });
+const seen4 = [walk4(ONE), walk4(TWO), ...Object.keys(SHAPES).map((issues) => walk4(LIST, { issues, slow: true }))], nodes4 = seen4.flatMap((s) => [...s.nodes.values()]), edges4 = seen4.flatMap((s) => s.edges);
+
+test("start work: no step breaks its rule, and every start that is on its way ends", () => assert.deepEqual(seen4.flatMap((s) => s.fails).slice(0, 5), []));
+
+test("start work: the walk makes each step of the table and no other, from and to each state it lists", (t) => {
+  t.diagnostic(`${nodes4.length} states, ${edges4.length} steps`);
+  assert.deepEqual([...new Set(nodes4.map((n) => (n.view.asks && n.view.state.startsWith("need") ? "closed" : n.view.state)))].sort(), Object.keys(START_STATES).sort());
+  const edges = edges4.filter((e) => !e.from.asks && !e.to.asks && !same(e.from, e.to)); // a step that is refused changes nothing: it is no step
+  assert.deepEqual([...new Set(edges.map((e) => e.action))].sort(), START_STEPS.map(([n]) => n).sort());
+  for (const [name, from, to] of START_STEPS) for (const [side, list] of [["from", from], ["to", to]])
+    assert.deepEqual([...new Set(edges.filter((e) => e.action === name).map((e) => e[side].state))].sort(), [...list].sort(), name + ", " + side);
+});
+
+test("start work: the walk sees a defect: a dialog that opens with a last choice that is off, a choice that takes the text, a refusal that forgets it, and an issue that closed and is dropped", () => {
+  const swaps = (data, pick, saved) => { const next = startFill(data, pick, saved); return next === pick || next.place ? next : { ...next, place: data.places.find((p) => !p.off).key }; };
+  assert.ok(walk4(ONE, { fill: swaps }, []).fails.some((f) => f.name === "postcondition: open" && f.why === "a place was chosen for the person"));
+  const forgets = (at, name, value) => { const next = startChoose(at, name, value); return name === "place" ? { ...next, pick: { ...next.pick, text: "" } } : next; };
+  assert.ok(walk4(ONE, { choose: forgets }, []).fails.some((f) => f.name === "postcondition: pick a place" && f.why === "text changed"));
+  assert.ok(walk4(ONE, { refused: (drafts, tap) => drafts.ran(tap.params, tap.pick) }, []).fails.some((f) => f.name === "postcondition: close, then open again" && f.why === "the typed text is gone"));
+  const drops = (data, pick, saved) => { const next = startFill(data, pick, saved); return data.issues && !data.issues.some((i) => i.number === next.issue) ? { ...next, issue: null } : next; };
+  assert.ok(walk4(LIST, { fill: drops }, []).fails.some((f) => f.name === "postcondition: the answer: refused" && f.why === "a value changed"));
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-3-code
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -271,2 +271,76 @@ export const startOff = (home) => (!home ? "Home has not loaded yet" : !home.rep
 
+// --- Start work: what the person has chosen in the dialog (a pick), and what follows from it. main.js keeps the pick, the dialog draws startSays, and the walk of states.test.js (table 4) calls these and no others. ---
+// pick: { repo, first, text, also, issue, q, filled, place, mode, kind, model }. first: the text box's first state, which only an opened dialog gives: Preact must never write over typing. q: the words that search the issues.
+// filled: the repository whose own choices place, mode, kind and model are. model: a model's name, or "" for the agent's own default. data: GET /api/start's.
+const modelName = (m) => m.value.split(":")[0];
+// Whose typed text a dialog has. at: the repository that is picked in it. Work on an issue or a draft has its own; every other text is its repository's ("": none is picked yet).
+export const startKey = ({ repo = null, draft, issue }, at = repo) => (draft || (issue && at === repo) ? JSON.stringify([repo, draft, issue]) : at ?? "");
+// The typed texts, kept while the page is open: closing the dialog loses nothing, and only a start that ran with that same text ends it. title and brief in an address are a start that was refused with no app.
+export function startDrafts() {
+  const kept = new Map();
+  let last = null; // the repository whose text was kept last: the dialog that names none opens with it
+  return {
+    open(params) { // the issue of the address was tapped now, so it is the picked one, whatever was picked there before
+      const repo = params.repo ?? last, was = kept.get(startKey(params, repo)), text = was ? was.text : [params.title, params.brief].filter(Boolean).join("\n");
+      return { repo, first: text, text, also: was ? was.also : !!params.also, issue: Number(params.issue) || was?.issue || null, q: "", filled: null, place: null, mode: null, kind: null, model: "" };
+    },
+    // was: the pick before this choice. For another repository the text goes along, unless that one has a text of its own: then that one comes, and this one stays where it was typed.
+    keep(params, pick, was = pick) {
+      const key = startKey(params, pick.repo), from = startKey(params, was.repo), own = key === from ? null : kept.get(key);
+      if (own?.text) { kept.set(from, was); pick = { ...pick, first: own.text, text: own.text, also: own.also, issue: own.issue }; } else if (key !== from) kept.delete(from);
+      kept.set(key, pick);
+      if (key === (pick.repo ?? "")) last = pick.repo;
+      return pick;
+    },
+    // The picked repository is not there any more: none is picked, and what was typed stays on the screen.
+    gone(params, pick) { return this.keep(params, { ...pick, repo: null, issue: null, q: "" }, pick); },
+    ran(params, pick) {
+      const key = startKey(params, pick.repo);
+      if (kept.get(key)?.text !== pick.text) return; // typed since
+      kept.delete(key);
+      if (last === pick.repo) last = null;
+    },
+  };
+}
+// What the person chose last in each repository: saved is localStorage's text (null: nothing, or storage is refused).
+const LAST = ["place", "mode", "kind", "model"];
+const lasts = (saved) => { try { return JSON.parse(saved) ?? {}; } catch { return {}; } };
+// The server's answer came. The first one for a repository fills the choices: the last ones where they can still be made, else the server's own. A later one never moves a choice, also when it is off now.
+// The place is never swapped: when the wanted one (the last, else the server's) is off, none is picked, because another place can have more reach (tools and logins) than the person asked for. The agent is then the wanted place's.
+export function startFill(data, pick, saved = null) {
+  const root = data.repo?.root ?? null;
+  if (!root || pick.filled === root) return pick;
+  const last = lasts(saved)[root] ?? {}, find = (list, key) => list.find((x) => x.key === key), wanted = find(data.places, last.place) ?? find(data.places, data.place), place = wanted.off ? null : wanted.key, { kinds } = wanted;
+  const kind = [find(kinds, last.kind), kinds.find((k) => k.on), kinds[0]].find((k) => k && (!place || !k.off))?.key ?? null;
+  const model = kind === last.kind && kinds.find((k) => k.key === kind)?.models.some((m) => modelName(m) === last.model) ? last.model : "";
+  return { ...pick, repo: root, filled: root, place, kind, model, mode: data.modes.some(([k]) => k === last.mode) ? last.mode : data.mode };
+}
+// One choice, typed text and the search words among them: the next pick, what stands beside the button or a field (a refusal goes, it was about the old choice; a lost answer stays), and what is remembered.
+export function startChoose({ pick, said = null, saved = null }, name, value) {
+  const next = { ...pick, [name]: name === "issue" && pick.issue === value ? null : value, ...(name === "repo" && value !== pick.repo ? { issue: null, q: "" } : {}), ...(name === "kind" && value !== pick.kind ? { model: "" } : {}) };
+  return { pick: next, said: said?.lost ? said : null, saved: LAST.includes(name) ? JSON.stringify({ ...lasts(saved), [next.repo]: { ...lasts(saved)[next.repo], ...Object.fromEntries(LAST.filter((k) => next[k] !== null).map((k) => [k, next[k]])) } }) : saved }; // a place that is not picked now is still the last one
+}
+// What the dialog says: the choice of each question as the server's own entry, the issues to draw (none: no one matches the words), and the button. need: what is missing before it can start, or null. A choice that is off now counts as missing, and is not made for the person.
+// issue: the picked one, always among the issues to draw, also while the list is not read, so what is sent is what is shown. closed: a list that was read does not have it. Only the person's tap lets it go.
+const NEED = { load: "Start", repo: "Pick a repo first", what: "Say what to do first", place: "Pick where it works", kind: "Pick another agent", model: "Pick another model" }, SHOWN = 50;
+export function startSays(data, pick) {
+  const own = !!data?.repo && data.repo.root === pick.repo && pick.filled === pick.repo, find = (list, key) => list.find((x) => x.key === key) ?? null;
+  const at = data?.places ? find(data.places, pick.place) : null, place = at?.off ? null : at, kinds = (at ?? data?.places?.[0])?.kinds ?? [], kind = find(kinds, pick.kind);
+  const plain = !!data?.draft && place?.key === "sandboxed", model = plain ? null : kind?.models.find((m) => modelName(m) === pick.model) ?? null; // plain: that run takes no model
+  const all = own ? data.issues ?? [] : [], issue = pick.issue === null || data?.draft ? null : all.find((i) => i.number === pick.issue) ?? { number: pick.issue, title: "", meta: "", closed: own && !!data.issues };
+  const hits = all.filter((i) => matches((i.number + " " + i.title).toLowerCase(), pick.q)), shown = hits.slice(0, SHOWN);
+  const need = !data || (pick.repo && !own) ? "load" : !own ? "repo" : issue?.closed ? "issue" : !data.draft && !issue && !pick.text.trim() ? "what" : !place ? "place" : !kind || kind.off ? "kind" : pick.model && !model && !plain ? "model" : null;
+  return { need, label: need === "issue" ? `Pick an open issue, or remove #${issue.number}` : NEED[need] ?? "Start", place, kinds, kind, model, plain, issue, issues: issue && !shown.includes(issue) ? [issue, ...shown] : shown, none: all.length > 0 && !hits.length };
+}
+// The fields of POST /start, or null while something is missing. The first line of the text is the title (it names the branch), the rest the brief; with an issue the whole text goes along with it.
+export function startBody(data, pick) {
+  const { need, place, kind, model, issue } = startSays(data, pick);
+  if (need) return null;
+  const text = pick.text.trim(), [title, ...rest] = text.split("\n");
+  return { repo: pick.repo, ...(data.draft ? { draft: data.draft.slug } : issue ? { from: "issue", issue: issue.number, ...(text ? { brief: text } : {}) } : { from: "scratch", title: title.trim(), brief: rest.join("\n").trim(), ...(pick.also ? { also: "on" } : {}) }),
+    ...(place.key === "sandboxed" ? { way: "sandboxed" } : { way: "full-access", how: place.key }), mode: pick.mode, agent: kind.key, ...(model ? { custom: "1", ["model." + kind.key]: model.value } : {}) };
+}
+// What a refused or lost start says. field: the question it is about, whose row says it; null: beside the button.
+export const startSaid = ({ lost = false, field = null, toast: { title, text } }) => ({ text: lost ? title + " " + text : text || title, bad: true, lost, field });
+
 // The heading of the page and the title of its tab. n: how many tracks need the person, when known.
diff --git a/home/states.js b/home/states.js
--- a/home/states.js
+++ b/home/states.js
@@ -177 +177,36 @@ export const WHERE_DATA = {
 };
+
+// --- Table 4: the Start work dialog ---
+// What the dialog is, in this order: closed, a start on its way, what the last start said, else what is missing before it can start (need, from startSays in app/logic.js).
+export const START_STATES = {
+  closed: "The dialog is not on the screen.",
+  loading: "What can be chosen in the picked repo is still on its way (need: load). The text can be typed, and the picked issue is drawn.",
+  "open-empty": "Nothing says what to do (need: what). The button says so.",
+  "open-ready": "Nothing is missing. The button says Start.",
+  "issue-closed": "The picked issue is not in the list that was read (need: issue). Its plate says that it is not open now, and a tap on it lets it go.",
+  "place-off": "The place that was picked is off now, or the wanted one was off and none was picked (need: place). It is drawn with its reason.",
+  "kind-off": "The picked agent cannot start in the picked place (need: kind). It is drawn with its reason.",
+  starting: "The start is on its way.",
+  refused: "Nothing ran. The reason stands beside the question it is about.",
+  lost: "No answer came. It may have run.",
+};
+const OPEN = ["open-empty", "open-ready", "issue-closed", "place-off", "kind-off"], SAID = ["refused", "lost"];
+// [step, from, to, the rule]. Each line lists every state the step can start in and every state it can end in. A step that is refused changes nothing.
+export const START_STEPS = [
+  ["open", ["closed"], ["loading", "open-empty", "open-ready", "place-off"], "From the top button, a repo's + or a Backlog row. That repo's (or issue's) typed text is there again, and never another's. The place is the person's last one, else the repo's; when it is off none is picked, and no other one is chosen for the person."],
+  ["the choices come", ["loading"], ["open-empty", "open-ready", "issue-closed"], "The repo, the text and the issue stay."],
+  ["type", ["loading", ...OPEN, ...SAID], ["loading", ...OPEN, "lost"], "Only the text changes. A refusal goes, a lost answer stays."],
+  ["pick an issue", ["loading", ...OPEN, ...SAID], ["loading", "open-empty", "open-ready", "place-off", "kind-off", "lost"], "The picked one again lets it go, also one that is closed. The text stays."],
+  ["the picked issue closes", ["closed", "loading", "open-ready", "starting", ...SAID], ["closed", "loading", "open-ready", "starting", ...SAID], "GitHub changes. The next read marks the plate, and the issue is still the picked one: it never turns into other work without a tap of the person."],
+  ["pick a repo", ["open-empty", "open-ready", ...SAID], ["open-empty", "open-ready", "lost"], "The text goes along, unless that repo has its own kept text: then that one comes, and this one stays with its repo. The issue goes, and the other choices are the ones the person made last in that repo."],
+  ["pick a place", ["open-empty", "open-ready", "place-off", "kind-off", ...SAID], ["open-empty", "open-ready", "kind-off", "lost"], "Refused for a place that is off. The agent stays as it was picked, also when it is off there."],
+  ["pick an agent", ["open-empty", "open-ready", "place-off", "kind-off", ...SAID], ["open-empty", "open-ready", "place-off", "lost"], "Refused for an agent that is off there. Its model is its own default."],
+  ["a place opens or closes", ["closed", "open-empty", "open-ready", "place-off", "kind-off", "starting", ...SAID], ["closed", "open-empty", "open-ready", "place-off", "kind-off", "starting", ...SAID], "The machine changes. The dialog knows it from its next read."],
+  ["press Start", ["open-ready", ...SAID], ["starting"], "Refused while something is missing: then nothing is sent. Else it sends what is drawn as chosen."],
+  ["the answer: ran", ["starting", "closed"], ["closed"], "The dialog closes, and the kept text of its repo (or issue) is done with."],
+  ["the answer: refused", ["starting", "closed"], ["refused", "closed"], "Every typed and picked value is as before. What is offered is read again."],
+  ["close, then open again", ["refused"], ["loading", "open-ready", "place-off"], "Directly after a refusal: the typed text is there."],
+  ["the answer: lost", ["starting", "closed"], ["lost", "closed"], "Every typed and picked value is as before."],
+  ["close", ["loading", ...OPEN, ...SAID], ["closed"], "Refused while a start is on its way: it would look like a cancel."],
+  ["go back", ["starting"], ["closed"], "The browser's Back. The start goes on, and its answer is only a toast."],
+];
```

```js task-3-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","d of data). The page","d of data) and the Start work dialog (`START_STATES`, `START_STEPS`). The page"],
  ["home/AGENTS.md","s each row and each step of a tap with Home","s each row, each step of a tap and each step of the dialog with Home"],
  ["home/AGENTS.md","ttonOf`). A change t","ttonOf`). The Start work dialog is there too (`startDrafts` to `startSaid`): its open with the kept text, the choices it opens with, one choice, what is missing, what the button says, what the tap sends and what a refusal says. Its walk uses `GET /api/start`'s own answers, and `start.test.js` holds that `POST /start` refuses exactly what those answers give as off. A change t"],
  ["home/model.js","ccess\"}`;\n  if (issue) return `#${issue.number} ${flags}`;\n  const ex","ccess\"}`;\n  const ex"],
  ["home/model.js","f.trim();\n  return `","f.trim();\n  if (issue) return extra ? `#${issue.number}\\n\\n${extra}\\n\\n${flags}` : `#${issue.number} ${flags}`; // extra: what the person typed beside the issue they picked\n  return `"],
  ["home/server.js","     brief: issue ? \"\" : (form.ge","     brief: (form.ge"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/states.test.js home/start.test.js`

## Task 4
**The Start work dialog in the new look**

**Exists because:** the dialog still has the tabs, the segments and the colours of the first Home; it cannot start In Forge, and it says what is wrong only after the tap.

**Model:** sonnet

**Files:** `docs/surfaces.md`, `home/AGENTS.md`, `home/README.md`, `home/api.test.js`, `home/app.test.js`, `home/app/icons.js`, `home/app/logic.js`, `home/app/main.js`, `home/app/views.js`, `home/contract.test.js`, `home/layout-check.mjs`, `home/load.js`, `home/load.test.js`, `home/model.js`, `home/model.test.js`, `home/page.js`, `home/server.js`, `home/server.test.js`, `home/start.test.js`

**Interfaces:** Takes the functions of Task 3 (`startKey`, `startDrafts`, `startFill`, `startChoose`, `startSays`, `startBody`, `startSaid`; a `pick` is `{ repo, first, text, also, issue, q, filled, place, mode, kind, model }`) and the data of Task 1. Gives:
- `Start` in `home/app/views.js`: props `data`, `pick`, `failed`, `retry`, `said` (`{ text, bad, field }`), `form`, `draft`. No hooks. A control has `data-pick="<name>"` and its `value`; one listener in `main.js` calls `startChoose`.
- `main.js`: `state.pick`, `choose(name, value)`, `loadStart()`. The last choices of each repository are the text of `localStorage["forge.start"]`.
- `GET /api/start` is now `{ repo, repos, draft, issues, places, place, modes, mode, sandNote }`, with every open issue; `place` is the wanted one, also when it is off. Gone: `where`, `modeQ`, `ways`, `way`, `kinds`, `agent`, `q`, `picked`, `fromIssue`, `offer`. The fields of `POST /start` do not change.
- `Plates` in `views.js` draws the issues of `startSays`, in each state of the list (loading, not read, empty, no match), so the picked issue always has its plate. A closed one reads "#5 is not open now"; a tap removes it.
- `loadStart` in `main.js`: a 404 for the picked repository forgets it (`drafts.gone`), says so at Repo, and reads the choices again with none picked. The dialog does not close.
- `focusBack` in `main.js`: when Start closes, the focus goes to the link that opened it, else to the page's `h1` (`tabindex="-1"`).
- A place that is off is dimmed: its name has 62% of the contrast colour, its reason keeps `--f-mute` (over 4.5:1 in both themes), no hover, the pointer `not-allowed`.
- Gone from `logic.js`: `startLabel`, `dropped`, and `unsent` of `answered`. CSS: `START_CSS` in `home/page.js`; class names start with `w`.

**Steps, test first:**

1. Notes. Pattern: the list views (`LIST_CSS`, `.hb.key`, `.hnil`, `.hlink`, the tokens `--f-*`). Text fields stay uncontrolled (`defaultValue`), and `pick.first` is the text the field was drawn with. A plate and a select are drawn from the pick. The kind and the model are native selects, because a popup is cut off by the dialog. A native option can show no second line, so the reason of a kind that is off is a line under the selects, there before any tap. The taps look (`taps.js`) is not touched.

   What happens to each Start rule of `home/layout-check.mjs`:

   | Rule | Now |
   |---|---|
   | The page `start`: `.dlg`, `form.start` and `.hrow` are drawn | kept |
   | c: text 16 px from a phone's edge; e: the dialog is a phone's whole screen | kept |
   | g: the issue list is on the screen and 88 px high | changed: `.wis`, and 88 px or all its issues when there are fewer |
   | h: a tap on each control hits it | changed: selects and links too; a button that is off takes no tap, so Task 5 asks it when it is on |
   | Scroll back to the top for the picture | changed: `.wb`, `.wis` |
   | The walk of a draft: "Starting…" at once, the step on the button and beside it, the dialog closes | changed: only the selector of the button |
   | "Enter after a row opened" opens no dialog | kept |

   No rule is dropped.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-4-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-4-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-4-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -7,3 +7,3 @@ import { fakeCore, seed } from "./fake.js";
 import { ICONS } from "./app/icons.js";
-import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, startLabel, doing, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, placeOf, rowsOf } from "./app/logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, startDrafts, startFill, startChoose, startBody, startKey, doing, unanswered, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, placeOf, rowsOf } from "./app/logic.js";
 import { confirmPage, CSS } from "./page.js";
@@ -121,3 +121,3 @@ test("homeKey: moves, acts, and keys that are not Home's", () => {
 test("doing: a pressed button's own label in its doing form, and never an outcome", () => {
-  for (const [label, text] of [["Merge", "Merging…"], ["Start", "Starting…"], ["Start on #7", "Starting…"], ["Start work", "Starting…"], ["Start it with Full access", "Starting…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"],
+  for (const [label, text] of [["Merge", "Merging…"], ["Start", "Starting…"], ["Start work", "Starting…"], ["Start it with Full access", "Starting…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"],
     ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"], ["Answer", "Answering…"], ["Send note", "Sending…"], ["Pause", "Pausing…"], ["Done", "Recording…"], ["Remove worktree", "Removing worktree…"], ["Send back", "Send back…"], ["Start over", "Start over…"], ["constructor", "constructor…"]]) assert.equal(doing(label), text, label);
@@ -153,5 +153,5 @@ test("taps: the pressed button says what it does at once, then the step, and has
 test("taps: a draw that writes the label again keeps the look, and the newest label comes back", () => {
-  const start = button("Start on #7"), form = formOf(null, "/start", { repo: "/r" }, [start]), taps = tapsOf(page(form));
+  const start = button("Start work"), form = formOf(null, "/start", { repo: "/r" }, [start]), taps = tapsOf(page(form));
   taps.begin("t1", form, start);
-  start.firstChild.data = "Start on #8"; start.classes.clear();
+  start.firstChild.data = "Start"; start.classes.clear();
   taps.draw();
@@ -160,3 +160,3 @@ test("taps: a draw that writes the label again keeps the look, and the newest la
   taps.end("t1");
-  assert.equal(start.firstChild.data, "Start on #8");
+  assert.equal(start.firstChild.data, "Start");
 });
@@ -217,3 +217,3 @@ test("taps: a pending Start is not painted onto another Start form with the same
 
-test("main.js gives each POST a tap id, begins and ends its look, follows its steps, and draws it again after syncStart", () => {
+test("main.js gives each POST a tap id, begins and ends its look, follows its steps, and draws it again after each draw", () => {
   const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
@@ -222,5 +222,5 @@ test("main.js gives each POST a tap id, begins and ends its look, follows its st
   assert.ok(src.includes("\n  const result = await send(action, body, tap);\n  taps.end(tap);\n")); // directly after the answer, whatever it is: a refused tap ends too
-  assert.doesNotMatch(src.slice(src.indexOf("e.preventDefault();\n  if (by?.name)"), at[0]), /await/); // the look comes before the first wait
+  assert.doesNotMatch(src.slice(src.indexOf("e.preventDefault();\n  if (start && !body.size)"), at[0]), /await/); // the look comes before the first wait
   assert.match(src, /addEventListener\("progress"/);
-  assert.ok(src.indexOf("useEffect(() => taps.draw())") > src.indexOf('if (route.page === "start") syncStart(); });'));
+  assert.ok(src.includes("  useEffect(() => taps.draw());"));
 });
@@ -265,3 +265,3 @@ test("answered: what main.js does with a POST's answer, and what it leaves alone
   const does = (result, more = {}) => answered(result, { at: home, now: home, openConfirm: null, own: null, route, under, ...more });
-  const none = { away: false, closes: false, unsent: false, stays: false, load: false };
+  const none = { away: false, closes: false, stays: false, load: false };
   assert.deepEqual(does(ran), { ...none, toast, load: true }); // the place on screen: new data and no new address
@@ -291,7 +291,7 @@ test("answered: what main.js does with a POST's answer, and what it leaves alone
   assert.equal(does(ran, { now: track, openConfirm: own, own }).closes, true);
-  // Start: a refusal stays in the form, or its text is kept when the form is gone.
+  // Start: a refusal stays in the form; when the form is gone it is a toast, and startDrafts has the text.
   assert.deepEqual(does({ ...ran, location: "/track?repo=/r&path=/w" }, { start: true }), { ...none, toast, go: { page: "track", params: { repo: "/r", path: "/w" } }, load: true }); // it ran: the form does not stay
   assert.deepEqual(does(no, { start: true }), { ...none, toast, stays: true });
-  assert.deepEqual(does(no, { start: true, offScreen: true }), { ...none, away: true, toast, unsent: true });
-  assert.deepEqual(does(no, { start: true, now: track }), { ...none, away: true, toast, unsent: true });
+  assert.deepEqual(does(no, { start: true, offScreen: true }), { ...none, away: true, toast });
+  assert.deepEqual(does(no, { start: true, now: track }), { ...none, away: true, toast });
   assert.deepEqual(does(ran, { start: true, offScreen: true }), { ...none, away: true, toast, load: true });
@@ -303,3 +303,3 @@ test("main.js does what answered says, and decides nothing itself", () => {
   const rest = src.slice(from + call.length, src.indexOf("\n};\n", from));
-  assert.deepEqual([...rest.matchAll(/\bif \((.*?)\) /g)].map((m) => m[1]), ["next.unsent", "next.confirm", "next.closes", "next.stays", "document.activeElement === document.body", "!result.lost", "next.toast", "next.go", "!moves", "next.load"]);
+  assert.deepEqual([...rest.matchAll(/\bif \((.*?)\) /g)].map((m) => m[1]), ["next.confirm", "next.closes", "next.stays", "document.activeElement === document.body", "!result.lost", "next.toast", "next.go", "!moves", "next.load"]);
   assert.match(rest, /if \(next\.confirm\) update\(\{ confirm: \{ \.\.\.next\.confirm, request \} \}\);\n  else if \(next\.closes\) update\(\{ confirm: null \}\);\n/);
@@ -463,25 +463,25 @@ test("matches: every word must be in the text; an empty search matches all", ()
 
-test("startLabel: the Start button names the issue that is picked", () => {
-  assert.equal(startLabel("614"), "Start on #614");
-  for (const none of [null, undefined, ""]) assert.equal(startLabel(none), "Start");
-});
-
 // The Start form's data (GET /api/start) from a seed.
 const START_RUN = (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\n" } : {});
-const startData = async (q, run = START_RUN) => {
-  const f = fakeCore({}, run); seed(f);
+const startData = async (q, run = START_RUN, over = {}) => {
+  const f = fakeCore(over, run); seed(f);
   return JSON.parse((await createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" })({ ...rq("/api/start"), query: new URLSearchParams(q) })).body);
 };
-const startTree = (data, props = {}) => all(html`<${Start} data=${data} retry="/start" ...${props} />`);
-
-test("Start: one model block for each agent kind in order, defaults by defaultChecked, and no field's state is written", async () => {
-  const data = await startData("repo=/r/forge&issue=7", (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\n" } : {})), list = startTree(data);
-  const fields = list.filter((n) => ["input", "textarea"].includes(n.tag) && n.props.type !== "hidden");
-  assert.deepEqual([...new Set(fields.map((n) => n.props.name))], ["from", "issue", "q", "title", "brief", "also", "way", "mode", "agent", "custom", "model.claude"].sort((x, y) => fields.findIndex((n) => n.props.name === x) - fields.findIndex((n) => n.props.name === y)));
-  assert.deepEqual(fields.filter((n) => n.props.defaultChecked).map((n) => n.props.name + "=" + n.props.value), ["from=issue", "issue=7", "way=full-access", "mode=ask", "agent=claude", "custom=", "model.claude=opus:opus"]);
-  for (const n of fields) { assert.ok(!("checked" in n.props), n.props.name); if (n.tag === "textarea" || ["text", "checkbox"].includes(n.props.type)) assert.ok(!("value" in n.props), n.props.name); }
-  assert.ok(list.some((n) => n.props.class === "seg agents"));
-  const mcol = list.find((n) => n.props.class === "mcol");
-  assert.deepEqual(walk(mcol.kids).filter((n) => ["mk", "mnone"].includes(n.props.class)).map((n) => [n.props.class, n.props["data-k"]]), [["mk", "claude"], ["mnone", "codex"]]);
-  assert.equal(list.find((n) => n.props.id === "sf").props.action, "/start");
+// The dialog as main.js draws it: opened with params, then steps, each [name, value] a choice (startChoose).
+const startTree = (data, { params = { repo: "/r/forge" }, steps = [], ...props } = {}) => {
+  const { pick, said } = steps.reduce((at, [name, value]) => startChoose(at, name, value), { pick: data?.places ? startFill(data, startDrafts().open(params)) : startDrafts().open(params), said: props.said ?? null });
+  return all(html`<${Start} data=${data} pick=${pick} retry="/start" form=${startKey(params)} draft=${!!params.draft} ...${props} said=${said} />`);
+};
+const picks = (list, name) => list.filter((n) => n.tag === "button" && n.props["data-pick"] === name), pressed = (list, name) => picks(list, name).filter((n) => n.props["aria-pressed"] === "true").map((n) => n.props.value);
+const options = (list, name) => walk(list.find((n) => n.tag === "select" && n.props["data-pick"] === name).kids).filter((n) => n.tag === "option");
+const startButton = (list) => { const b = list.find((n) => n.tag === "button" && n.props.class === "hb key"); return [txt(b), !!b.props.disabled]; };
+
+test("Start: each question with its choices, the picked ones pressed, and no field's text is written", async () => {
+  const data = await startData("repo=/r/forge"), list = startTree(data, { params: { repo: "/r/forge", issue: "7" } });
+  assert.deepEqual(list.filter((n) => n.props.role === "group").map((n) => n.props["aria-label"]), ["Repo", "What to do", "Where it works", "It may decide", "Agent"]);
+  assert.deepEqual(["repo", "issue", "place", "mode"].map((k) => [picks(list, k).length, pressed(list, k)]), [[1, ["/r/forge"]], [1, [7]], [3, ["terminal"]], [3, ["ask"]]]);
+  assert.deepEqual(picks(list, "place").map(txt), data.places.map((p) => p.label + p.text));
+  assert.deepEqual(picks(list, "mode").map((n) => [txt(n), n.props.title]), data.modes.map(([, label, text]) => [label, text]));
+  assert.deepEqual([options(list, "kind"), options(list, "model")].map((os) => os.map((o) => [txt(o), !!o.props.selected])), [[["Claude Code", true], ["Codex", false]], [["Default model", true], ["haiku", false], ["sonnet", false], ["opus", false], ["fable", false]]]);
+  for (const n of list.filter((n) => n.tag === "textarea" || (n.tag === "input" && n.props.type !== "hidden"))) assert.ok(!("value" in n.props) && !("checked" in n.props), n.props["data-pick"]);
   assert.ok(!list.some((n) => n.tag === "iframe" || n.tag === "dialog"));
@@ -489,11 +489,50 @@ test("Start: one model block for each agent kind in order, defaults by defaultCh
 
-test("Start: the repositories to pick from, loading, a failed load, a failed search over the form, and what the server said", async () => {
-  const pick = startTree({ repo: null, repos: [{ root: "/r/a", label: "a" }, { root: "/r/b", label: "b" }] });
-  assert.deepEqual(pick.filter((n) => n.props.class === "opt").map((n) => n.props.href), ["/start?repo=%2Fr%2Fa", "/start?repo=%2Fr%2Fb"]);
-  assert.ok(startTree(null).some((n) => n.kids.includes("Loading…")));
-  assert.deepEqual(startTree(null, { failed: true, retry: "/start?repo=x" }).filter((n) => n.props.class === "btn").map((n) => n.props.href), ["/start?repo=x"]);
-  const data = await startData("repo=/r/forge"), list = startTree(data, { failed: true, said: { text: "No.", bad: true } });
-  assert.ok(list.some((n) => n.props.name === "issue") && list.some((n) => n.kids.includes("Try again")));
-  assert.deepEqual(list.filter((n) => /\bsaid\b/.test(n.props.class ?? "")).map((n) => [n.props.class, n.kids]), [["grow said nop bad", ["No."]]]);
-  assert.deepEqual([...new Set(list.filter((n) => "data-close" in n.props).map((n) => n.props.href))], ["/?repo=%2Fr%2Fforge"]);
+test("Start: a place or an agent that is off is there, disabled, with its reason; the button says what is missing", async () => {
+  const data = await startData("repo=/r/forge", START_RUN, { up: (how) => how === "forge" }), none1 = startTree(data, { steps: [["text", "Fix it"]] }), terminal = picks(none1, "place")[0], forge = ["place", "forge"], list = startTree(data, { steps: [forge] });
+  assert.deepEqual([txt(terminal), terminal.props.disabled, pressed(none1, "place"), startButton(none1)], ["Terminal" + data.places[0].off, true, [], ["Pick where it works", true]]); // the server's own place is off: no other one is picked
+  const codex = options(list, "kind")[1], note = (l) => l.filter((n) => n.props.class === "wnote").map(txt);
+  assert.deepEqual([txt(codex), codex.props.disabled, note(list)], ["Codex", true, ["Forge cannot start Codex. Pick another agent or another place."]]); // before any tap (#861)
+  assert.deepEqual([startButton(list), startButton(startTree(data, { steps: [forge, ["text", "Fix it"]] })), startButton(startTree(null)), startButton(startTree(data, { steps: [forge, ["issue", 7]] }))], [["Say what to do first", true], ["Start", false], ["Start", true], ["Start", false]]);
+  const open = await startData("repo=/r/forge"), moved = startTree(open, { steps: [["text", "Fix it"], ["kind", "codex"], ["place", "forge"]] });
+  assert.deepEqual([startButton(moved), note(moved), options(moved, "kind").filter((o) => o.props.selected).map(txt)], [["Pick another agent", true], ["Forge cannot start Codex. Pick another agent or another place."], ["Codex"]]);
+  const none = startTree(await startData("repo=/r/forge", START_RUN, { up: () => false }), { steps: [["text", "Fix it"]] });
+  assert.deepEqual([pressed(none, "place"), picks(none, "place").every((n) => n.props.disabled), startButton(none)], [[], true, ["Pick where it works", true]]);
+});
+
+test("Start: the repositories to pick from, loading, a failed load, a failed read over the form, and what the server said", async () => {
+  const first = startTree({ repo: null, repos: [{ root: "/r/a", label: "a", icon: "box" }, { root: "/r/b", label: "b", icon: "leaf" }] }, { params: {} });
+  assert.deepEqual([picks(first, "repo").map((n) => n.props.value), pressed(first, "repo"), startButton(first)], [["/r/a", "/r/b"], [], ["Pick a repo first", true]]);
+  assert.ok(first.some((n) => n.tag === "textarea")); // the person can type before that
+  const busy = startTree(null);
+  assert.ok(busy.some((n) => n.kids.includes("Loading the issues")) && busy.some((n) => n.props.class === "wbones") && busy.some((n) => n.tag === "textarea"));
+  const again = (l) => l.filter((n) => n.props.class === "hlink").map((n) => [txt(n), n.props.href]);
+  assert.deepEqual(again(startTree(null, { failed: true, retry: "/start?repo=x" })), [["Try again", "/start?repo=x"]]);
+  const data = await startData("repo=/r/forge"), says = (said) => { const l = startTree(data, { said, steps: [] }); return [l.filter((n) => /\bsaid\b/.test(n.props.class ?? "")).map((n) => [n.props.class, txt(n)]), l.filter((n) => n.props.class === "wbad").map(txt)]; };
+  assert.deepEqual(again(startTree(data, { failed: true })), [["Try again", "/start"]]);
+  assert.deepEqual(says({ text: "No.", bad: true, field: null }), [[["said bad", "No."]], []]);
+  assert.deepEqual(says({ text: "Opening the agent…" }), [[["said", "Opening the agent…"]], []]);
+  for (const field of ["repo", "what", "place", "kind", "model"]) assert.deepEqual(says({ text: "No.", bad: true, field }), [[["said bad", ""]], ["No."]], field); // beside its question, once
+});
+
+test("Start: the picked issue has its plate in every state of the list, and what is sent is what is drawn, or nothing", async () => {
+  const data = await startData("repo=/r/forge"), other = data.issues.map((i) => ({ ...i, number: 9 })), params = { repo: "/r/forge", issue: "7" }, off = "Pick an open issue, or remove #7";
+  for (const [name, d, plate, button] of [["listed", data, "#7 Seven", ["Start", false]], ["not read", { ...data, issues: null }, "#7 ", ["Start", false]], ["loading", null, "#7 ", ["Start", true]],
+    ["none open", { ...data, issues: [] }, "#7 is not open now", [off, true]], ["closed", { ...data, issues: other }, "#7 is not open now", [off, true]]]) for (const steps of [[], [["text", "Fix it"]], [["q", "zzz"]]]) {
+    const at = [name, ...steps].join(), list = startTree(d, { params, steps }), drawn = picks(list, "issue").filter((n) => n.props["aria-pressed"] === "true"), { pick } = steps.reduce((x, [k, v]) => startChoose(x, k, v), { pick: d ? startFill(d, startDrafts().open(params)) : startDrafts().open(params) });
+    assert.deepEqual([drawn.map(txt), startButton(list)], [[plate], button], at);
+    assert.deepEqual(startBody(d, pick)?.issue ?? null, button[1] ? null : drawn[0].props.value, at);
+  }
+  assert.deepEqual(pressed(startTree(null, { params, failed: true }), "issue"), [7]);
+  const removed = startTree({ ...data, issues: other }, { params, steps: [["text", "Fix it"], ["issue", 7]] }); // a tap on the plate: now the text alone is the work
+  assert.deepEqual([pressed(removed, "issue"), startButton(removed)], [[], ["Start", false]]);
+});
+
+test("Start: the issue search: its words, no match, no issues, and a list that did not load", async () => {
+  const data = await startData("repo=/r/forge"), at = (d, ...steps) => startTree(d, { steps }), says = (l) => l.filter((n) => n.props.class === "wnote" || n.props["data-empty"]).map(txt);
+  assert.equal(at(data).find((n) => n.props["data-pick"] === "q").props.placeholder, "Or find an issue in forge");
+  assert.deepEqual(says(at(data, ["q", "zzz"])), ["No open issue in forge matches “zzz”.You can describe the work above instead.Clear the search"]);
+  const picked = at(data, ["issue", 7], ["q", "zzz"]);
+  assert.deepEqual([pressed(picked, "issue"), startButton(picked)], [[7], ["Start", false]]); // what is chosen is always in sight
+  assert.deepEqual(says(at({ ...data, issues: [] })).slice(0, 1), ["No open issues in forge. Describe the work above."]);
+  assert.match(says(at({ ...data, issues: null }))[0], /^GitHub did not answer, so the open issues of forge are not listed\. Try again$/);
 });
@@ -506,16 +545,2 @@ test("unanswered: a POST with no JSON answer may have run; one that was too long
 
-test("dropped: says which picked choice is not offered any more, and what is picked now", async () => {
-  const was = await startData("repo=/r/forge"), on = { way: "sandboxed", agent: "codex", custom: "1", "model.codex": "haiku:gpt-6-luna" };
-  assert.equal(dropped(on, was, was), "");
-  const ways = was.ways.slice(0, 1), [claude, codex] = was.kinds, kinds = (models) => [claude, { ...codex, models }];
-  assert.equal(dropped(on, was, { ...was, ways }), "Sandboxed is not offered now: Full access is picked.");
-  assert.equal(dropped({ ...on, way: "full-access" }, was, { ...was, ways }), "");
-  assert.equal(dropped(on, was, { ...was, kinds: [claude] }), "Codex is not offered now: Claude Code is picked.");
-  const opus = codex.models[1];
-  assert.equal(dropped(on, was, { ...was, kinds: kinds([opus]) }), `${codex.models[0].label} is not offered now: ${opus.label} is picked.`);
-  assert.equal(dropped(on, was, { ...was, kinds: kinds([{ ...codex.models[0], value: "haiku:gpt-7" }, opus]) }), ""); // the same name, its new model in the label
-  assert.equal(dropped(on, was, { ...was, kinds: kinds([]) }), `${codex.models[0].label} is not offered now: Codex starts with its own model.`);
-  assert.equal(dropped({ ...on, custom: "" }, was, { ...was, kinds: kinds([opus]) }), "");
-});
-
 // What each view draws, asserted on the views themselves.
@@ -555,9 +580,10 @@ test("Ask: an approval and every Reply form carry what they answer; a multi-ques
 
-test("Start: a draft carries its slug; the title, brief, also and Custom of the address are the fields' first state", async () => {
-  const draft = await startData("repo=/r/forge&draft=web-home");
-  assert.deepEqual(startTree(draft).filter((n) => n.props.type === "hidden" && n.props.name === "draft").map((n) => n.props.value), [draft.draft.slug]);
-  const data = await startData("repo=/r/forge");
-  const state = (params) => { const l = startTree(data, { params }); return [l.find((n) => n.props.name === "title").props.defaultValue, l.find((n) => n.props.name === "brief").props.defaultValue, l.find((n) => n.props.name === "also").props.defaultChecked, l.filter((n) => n.props.name === "custom" && n.props.defaultChecked).map((n) => n.props.value)]; };
-  assert.deepEqual(state({}), ["", "", false, [""]]);
-  assert.deepEqual(state({ title: "T", brief: "B\nC", also: "on", custom: "1" }), ["T", "B\nC", true, ["1"]]);
+test("Start: a draft is shown and not asked about; the address of a form posted with no app fills the text", async () => {
+  const draft = await startData("repo=/r/forge&draft=web-home"), list = startTree(draft, { params: { repo: "/r/forge", draft: "web-home" }, steps: [["place", "sandboxed"]] });
+  assert.equal(txt(list.find((n) => n.props.class === "wdraft")), draft.draft.title + draft.draft.line);
+  assert.ok(!list.some((n) => n.tag === "textarea" || n.props["data-pick"] === "q"));
+  assert.deepEqual([startButton(list), list.find((n) => n.tag === "select" && n.props["data-pick"] === "model").props.disabled], [["Start", false], true]); // that run uses the engine's model
+  const data = await startData("repo=/r/forge"), state = (params) => { const l = startTree(data, { params: { repo: "/r/forge", ...params } }); return [l.find((n) => n.tag === "textarea").props.defaultValue, l.find((n) => n.props["data-pick"] === "also")?.props.defaultChecked]; };
+  assert.deepEqual(state({}), ["", undefined]); // an issue is offered only beside text
+  assert.deepEqual(state({ title: "T", brief: "B\nC", also: "on" }), ["T\nB\nC", true]);
 });
@@ -582,8 +608,15 @@ test("Ask: the caption line, the hints of a choice, and the answers of one Reply
 
-test("Start: both questions with a hint for each choice, the sentence for a Sandboxed run, and a list that is empty or did not load", async () => {
-  const data = await startData("repo=/r/forge"), list = startTree(data), has = (l, text) => l.some((n) => n.props.class === "note" && txt(n) === text);
-  assert.deepEqual(list.filter((n) => n.tag === "h2").map(txt), [data.where, data.modeQ, "Run with", "Model"]);
-  assert.deepEqual(list.filter((n) => n.props.class === "seg-hint" && txt(n)).map((n) => [n.props["data-for"], txt(n)]), [...data.ways, ...data.modes].map(([k, , text]) => [k, text]));
-  assert.deepEqual([list.filter((n) => n.props.class === "msand").map(txt), startTree(await startData("repo=/r/forge&draft=web-home")).filter((n) => n.props.class === "mdraft").map(txt)], [[data.sandNote], ["A Sandboxed run from a draft uses the engine's model."]]);
-  assert.ok(has(startTree({ ...data, issues: [] }), "no open issues") && has(startTree({ ...data, issues: null }), "gh unavailable — the backlog may be stale"));
+test("Start: a Sandboxed start says whose model it is, and an agent with no models why", async () => {
+  const data = await startData("repo=/r/forge", (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\n" } : {})), notes = (...steps) => startTree(data, { steps }).filter((n) => n.props.class === "wnote").map(txt);
+  assert.deepEqual([notes(), notes(["place", "sandboxed"])], [[], [data.sandNote]]);
+  assert.deepEqual(notes(["kind", "codex"]), ["Codex has no codex-models line in .claude/dev-loop.md. It starts with its own model."]);
+});
+
+test("main.js: the text of a Start dialog is kept at each change, Enter in its search presses nothing, and a refusal reads the choices again", () => {
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), choose = src.slice(src.indexOf("const choose = "), src.indexOf("const pickBy = "));
+  assert.ok(choose.indexOf("drafts.keep(") > 0 && choose.indexOf("drafts.keep(") < choose.indexOf("update(")); // before the draw
+  assert.match(src, /e\.key === "Enter" && e\.target\.matches\?\.\("\.wq"\)\) e\.preventDefault\(\)/);
+  assert.match(src, /if \(result\.ok\) drafts\.ran\(typing\.params, typing\.pick\)/); // a refusal and a lost answer keep the text
+  assert.match(src, /new URLSearchParams\(start \? startBody\(state\.start, state\.pick\)/); // what is sent is what the rules say, not what the form's fields hold
+  assert.match(src, /update\(\{ said: startSaid\(result\) \}\);[\s\S]{0,200}if \(!result\.lost\) loadStart\(\);/);
 });
diff --git a/home/start.test.js b/home/start.test.js
--- a/home/start.test.js
+++ b/home/start.test.js
@@ -85,4 +85,4 @@ test("POST /next says why an agent did not start", async () => {
 
-test("GET /api/start asks both questions", async () => {
-  const { f, app } = setup();
+test("GET /api/start gives the modes and the issues; with no engine Sandboxed is there, off", async () => {
+  const { f, app } = setup(), sand = (j) => placeOf(j, "sandboxed").off;
   const r = await app(GET("/api/start", { repo: "/r/forge" }));
@@ -90,9 +90,7 @@ test("GET /api/start asks both questions", async () => {
   const j = JSON.parse(r.body);
-  assert.equal(j.where, "Where does it work?");
-  assert.equal(j.modeQ, "How much may it decide without you?");
-  assert.ok(j.ways.some(([k]) => k === "sandboxed"));
+  assert.deepEqual(j.modes.map(([k, label]) => [k, label]), [["ask", "Ask me"], ["auto", "Auto: small choices"], ["yolo", "Yolo: everything"]]);
   assert.deepEqual(j.issues.map((i) => i.title), ["Seven"]);
-  assert.ok(j.kinds.some((k) => k.key === "codex"));
+  assert.equal(sand(j), null);
   f.store.delete("forge.muster.");
-  assert.ok(!(await json(app, "/api/start", { repo: "/r/forge" })).ways.some(([k]) => k === "sandboxed"));
+  assert.equal(sand(await json(app, "/api/start", { repo: "/r/forge" })), "muster does not answer on this machine.");
 });
@@ -133,4 +131,3 @@ test("GET /api/start gives each place with its words, its agent kinds, and the r
   assert.deepEqual(j.repos, [{ root: "/r/forge", label: "forge", icon: repoIcon("/r/forge") }]);
-  assert.deepEqual(placeOf(j, "terminal").kinds, j.kinds);
-  assert.deepEqual(placeOf(j, "forge").kinds[0], j.kinds.find((k) => k.key === "claude"));
+  assert.deepEqual(placeOf(j, "forge").kinds[0], placeOf(j, "terminal").kinds[0]);
   assert.equal(j.place, "terminal");
@@ -152,2 +149,5 @@ test("GET /api/start: a place that cannot start is there with its reason", async
   assert.deepEqual(await off({ first: "forge", up: (how) => how === "terminal" }), ["forge", null, silent, null]);
+  const wants = setup({}, withLoop("build-with: sandboxed\n")); wants.f.store.delete("forge.muster."); // the repo's build-with is the wanted place, also with no engine: no other one is chosen for the person
+  const built = await json(wants.app, "/api/start", { repo: "/r/forge" });
+  assert.deepEqual([built.place, built.places[2].off], ["sandboxed", silent]);
 });
@@ -396,7 +396,3 @@ test("a failed start keeps the tab, the text and every choice", async () => {
   for (const k of ["from", "title", "brief", "also", "way", "mode", "agent", "custom", "model.codex"]) assert.equal(q.get(k), typed[k], k);
-  assert.equal(j.fromIssue, false);
-  assert.equal(j.way, "sandboxed");
-  assert.equal(j.mode, "yolo");
-  assert.equal(j.agent, "codex");
-  assert.equal(j.kinds.find((k) => k.key === "codex").models.find((m) => m.on).value, "haiku:gpt-6-luna");
+  assert.deepEqual([j.place, j.mode, placeOf(j, "sandboxed").kinds.find((k) => k.on).key], ["sandboxed", "yolo", "codex"]);
 });
@@ -404,10 +400,7 @@ test("a failed start keeps the tab, the text and every choice", async () => {
 test("GET /api/start: a value that is no choice gives the default", async () => {
-  const { app } = setup();
-  const j = await json(app, "/api/start", { repo: "/r/forge", way: "x", mode: "x", agent: "x" });
-  assert.deepEqual([j.way, j.mode, j.agent], ["full-access", "ask", "claude"]);
-  const m = await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge", "model.codex": "x" });
-  assert.equal(m.kinds.find((k) => k.key === "codex").models.find((x) => x.on).value, "opus:gpt-6.2-sol");
+  const j = await json(setup().app, "/api/start", { repo: "/r/forge", way: "x", how: "x", mode: "x", agent: "x" });
+  assert.deepEqual([j.place, j.mode, placeOf(j, "terminal").kinds.find((k) => k.on).key], ["terminal", "ask", "claude"]);
 });
 
-test("GET /api/start has the picked issue when it is past the first 50", async () => {
+test("GET /api/start has every open issue: the app searches them as the person types", async () => {
   const { f, app } = setup();
@@ -415,21 +408,10 @@ test("GET /api/start has the picked issue when it is past the first 50", async (
   f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 60 }, (_, i) => ({ ...one, number: i + 1 })) });
-  const j = await json(app, "/api/start", { repo: "/r/forge", from: "issue", issue: "60" });
-  assert.equal(j.picked, 60);
-  assert.equal(j.fromIssue, true);
-  assert.ok(j.issues.some((i) => i.number === 60));
-  assert.equal(j.issues.length, 51);
+  assert.equal((await json(app, "/api/start", { repo: "/r/forge" })).issues.length, 60);
 });
 
-test("Where and How much are choices, each with one hint, and the defaults are picked", async () => {
-  const { app } = setup();
-  const b = await json(app, "/api/start", { repo: "/r/forge", from: "scratch" });
-  assert.deepEqual([b.way, b.mode], ["full-access", "ask"]);
-  assert.deepEqual(b.ways.map(([k, label]) => [k, label]), [["full-access", "Full access"], ["sandboxed", "Sandboxed"]]);
-  assert.deepEqual(b.modes.find(([k]) => k === "yolo"), ["yolo", "Yolo", "It also merges when the tests and the review pass."]);
-  const d = await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge", from: "scratch" });
-  assert.equal(d.agent, "claude");
-  assert.equal(d.kinds.find((k) => k.key === "claude").models.find((m) => m.on).value, "opus:opus");
-  const codex = d.kinds.find((k) => k.key === "codex");
-  assert.equal(codex.models.find((m) => m.on).value, "opus:gpt-6.2-sol");
-  assert.ok(codex.models.some((m) => m.label === "gpt-6.2-sol"));
+test("GET /api/start: each mode says what happens, and each agent kind has its models", async () => {
+  const d = await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge" }), [claude, codex] = placeOf(d, "terminal").kinds;
+  assert.deepEqual(d.modes.find(([k]) => k === "yolo"), ["yolo", "Yolo: everything", "It also merges when the tests and the review pass."]);
+  assert.deepEqual(claude.models.map((m) => m.value), ["haiku:haiku", "sonnet:sonnet", "opus:opus", "fable:fable"]);
+  assert.deepEqual(codex.models, [{ value: "haiku:gpt-6-luna", label: "gpt-6-luna" }, { value: "opus:gpt-6.2-sol", label: "gpt-6.2-sol" }]);
 });
@@ -438,3 +420,3 @@ test("an agent kind with no models line shows the reason", async () => {
   const { app } = setup({}, withLoop("build-model: opus\n"));
-  const codex = (await json(app, "/api/start", { repo: "/r/forge", from: "scratch" })).kinds.find((k) => k.key === "codex");
+  const codex = placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "terminal").kinds.find((k) => k.key === "codex");
   assert.deepEqual(codex.models, []);
@@ -450,3 +432,2 @@ test("a draft shows why a Sandboxed run takes no model", async () => {
   assert.equal(plain, "This model is for the agent that opens. The Sandboxed run it starts uses the engine's model.");
-  assert.ok(CSS.includes("form.start:has(input[name=way][value=sandboxed]:checked) :is(.mdraft,.msand){display:block}"));
 });
@@ -561,8 +542,5 @@ test("POST /start refuses an agent kind that is not installed now, and starts no
 test("the Start data lists the agent kinds and, for each, its models, in one order", async () => {
-  const j = await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge", from: "scratch" });
-  assert.ok(j.kinds.length >= 2);
-  assert.deepEqual(j.kinds.map((k) => k.key), ["claude", "codex"]);
-  assert.ok(j.kinds.every((k) => k.models.length === 0 ? typeof k.none === "string" : k.none === null));
-  assert.ok(CSS.includes(".seg:has(label:nth-child(2) input:checked) ~ .seg-hint:nth-child(2 of .seg-hint){display:block}"));
-  assert.ok(CSS.includes("form.start:has(.seg.agents label:nth-child(2) input:checked) .mcol>.mnone:nth-child(2 of :is(.mk,.mnone)){display:block}"));
+  const { kinds } = placeOf(await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge" }), "terminal");
+  assert.deepEqual(kinds.map((k) => k.key), ["claude", "codex"]);
+  assert.ok(kinds.every((k) => k.models.length === 0 ? typeof k.none === "string" : k.none === null));
 });
```

```js task-4-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/api.test.js","e issues, both questions, the agent kinds and their models\", ","e issues, the modes, the places, and their agent kinds and models\", "],
  ["home/api.test.js","P) }).app);\n  assert","P) }).app), kinds = d.places[0].kinds;\n  assert.deepEqual(Object.keys(d).sort(), [\"draft\", \"issues\", \"mode\", \"modes\", \"place\", \"places\", \"repo\", \"repos\", \"sandNote\"]);\n  assert"],
  ["home/api.test.js",".draft, d.q, d.picked, d.fromIssue, d.way, d.mode, d.agent], [{ root",".draft, d.place, d.mode], [{ root"],
  ["home/api.test.js","], null, \"\", null, true, \"full-access\", \"ask\", \"claude\"]);\n  asse","], null, \"terminal\", \"ask\"]);\n  asse"],
  ["home/api.test.js","pEqual([d.where, d.modeQ], [\"Where does it work?\", \"How much may it decide without you?\"]);\n  assert.deepEqual([d.ways.map((w) => w[0]), d.modes.map((m) => m[0])], [[\"full-access\", \"sandbo","pEqual([d.places.map((p) => p.key), d.modes.map((m) => m[0])], [[\"terminal\", \"forge\", \"sandbo"],
  ["home/api.test.js","assert.ok([...d.ways, ...d.modes].every((x)","assert.ok(d.places.every((p) => p.label && p.text) && d.modes.every((x)"],
  ["home/api.test.js","deepEqual(d.kinds.map(","deepEqual(kinds.map("],
  ["home/api.test.js","deepEqual(d.kinds[1].models, [{ val","deepEqual([kinds[1].models.map((m) => m.value), kinds[1].none], [[\"haiku:gpt-6-luna\", \"opus:gpt-6.2-sol\"], null]);","\n});\n\ntest(\"GE"],
  ["home/api.test.js","tart(app)).kinds.fin","tart(app)).places[0].kinds.fin"],
  ["home/api.test.js","=/r/forge&from=scratch&way=sandboxe","=/r/forge&way=sandboxed&mode=yolo&agent=codex\");\n  assert.deepEqual([d.place, d.mode, d.places[2].kinds.map((k) => k.on)], [\"sandboxed\", \"yolo\", [false, true","]]);\n});\n\ntest"],
  ["home/api.test.js","api/start: a picked issue, a search with no match, a draft, ","api/start: a draft, "],
  ["home/api.test.js"," setup();\n  assert.deepEqual([(awai"," setup();\n","  const d = aw"],
  ["home/api.test.js","art(app)).ways.map((w) => w[0]), [\"full-access\"]);\n});\n\nt","art(app)).places.map((p) => !p.off), [true, true, false]);\n});\n\nt"],
  ["home/contract.test.js","e/SKILL.md\", \"home/model.js\", \"home/s","e/SKILL.md\", \"home/s"],
  ["home/load.test.js","s branch. Choose Full access to resume","s branch. Pick Terminal or In Forge to resume"],
  ["home/model.test.js","StartRun, MODE_Q, MODES, WHERE, WAYS, buildWit","StartRun, MODES, buildWit"],
  ["home/model.test.js","tart: the two questions, the answ","tart: the modes, the answ"],
  ["home/model.test.js","\n  assert.equal(MODE_Q, \"How much may it decide without you?\");\n  assert.deepEqual(MODES, [[\"ask\", \"Ask\", \"It ask","\n  assert.deepEqual(MODES, [[\"ask\", \"Ask me\", \"It ask"],
  ["home/model.test.js","to\", \"Auto\", \"It tak","to\", \"Auto: small choices\", \"It tak"],
  ["home/model.test.js","lo\", \"Yolo\", \"It als","lo\", \"Yolo: everything\", \"It als"],
  ["home/model.test.js","pass.\"]]);\n  assert.equal(WHERE, \"W","pass.\"]]);","\n  assert.equa"],
  ["home/model.test.js","ck another, or choose Full access\\.$/);\n});","ck another agent, or another place\\.$/);\n});"],
  ["home/model.test.js","ickedModel, buildModel } from \".","ickedModel } from \"."],
  ["home/model.test.js","(\"modelsOf, buildModel: Claude i","(\"modelsOf: Claude i"],
  ["home/model.test.js","s no file\n  assert.equal(buildModel(\"build-model: opus\\n\"), \"opus\");\n  assert.equal(buildModel(\"build-model: gpt-9\\n\"), null);\n  assert.equal(buildModel(null), null);\n});\ntest(\"","s no file\n});\ntest(\""],
  ["home/server.test.js","\n  assert.equal(d.kinds.filter((k) => k.on).length, 1);\n});\n\nte","\n  assert.deepEqual(d.places.map((p) => p.kinds.filter((k) => k.on).length), [1, 1, 1]);\n});\n\nte"],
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
awk '/^```diff task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-4-code
diff --git a/home/app/main.js b/home/app/main.js
--- a/home/app/main.js
+++ b/home/app/main.js
@@ -2,3 +2,3 @@
 import { html, render, useState, useEffect } from "../vendor/htm-preact.mjs";
-import { routeOf, hrefOf, homeAsk, homeKey, busy, answered, docTooBig, afterSave, docKeep, matches, leftPlace, startLabel, dropped, elsewhere, unanswered, UNREACHED, isList, placeOf, listRoute, underOf, filterOf, talliesOf, themeOf, titleOf as listTitle } from "./logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, answered, docTooBig, afterSave, docKeep, matches, leftPlace, startKey, startDrafts, startFill, startChoose, startBody, startSaid, elsewhere, unanswered, UNREACHED, isList, placeOf, listRoute, underOf, filterOf, talliesOf, themeOf, titleOf as listTitle } from "./logic.js";
 import { Lists, Toasts, Confirm, Start, Track } from "./views.js";
@@ -12,2 +12,4 @@ const themeNow = () => { try { return themeOf(localStorage.getItem(THEME), syste
 const setTheme = (theme) => { document.documentElement.dataset.theme = theme; try { localStorage.setItem(THEME, theme); } catch { /* storage refused: it lasts until the next load */ } update({}); };
+const LAST = "forge.start"; // localStorage: what the person chose last in each repository's Start work (startFill)
+const lastStart = () => { try { return localStorage.getItem(LAST); } catch { return null; } };
 const JSON_HEAD = { accept: "application/json" };
@@ -18,9 +20,7 @@ const here = () => routeOf(location.pathname + location.search);
 
-// Which Start form an address is: the same one keeps every field (a search changes only its issue list), another one is drawn new.
-const formOf = ({ params: { repo, draft, issue } }) => JSON.stringify([repo, draft, issue]);
-// home: the last data drawn. counted: the last one whose Needs-you count was known, for the title. lost: the last read of Home failed. under: the address of the last list, which a dialog lies over and a track goes back to. backlogs: root -> GET /api/backlog's data or "failed". open: the key of the row whose open part is drawn. track: the open track's data (null: loading). pending: newer data of the page on screen (Home or the track), held while a person types. start: the dialog's data (null: loading); dlgFailed: its last fetch, or the track's, failed.
-// unsent: { form, params }: a Start the server refused after the person had left it; the same form opens with it once.
-// said: the line beside the Start button. The listeners read state; draw is App's setter.
-let state = { route: here(), home: null, counted: null, lost: false, under: underOf(here(), hrefOf(listRoute(read(LIST)))), backlogs: {}, open: null, track: null, pending: null, start: null, dlgFailed: false, said: null, unsent: null, confirm: null, toasts: storedToasts() }, draw = () => {};
-const unsentOf = (route) => (state.unsent?.form === formOf(route) ? state.unsent.params : {});
+const drafts = startDrafts(); // the typed text of each Start dialog, also of one that was closed
+const pickOf = ({ page, params }) => (page === "start" ? drafts.open(params) : null);
+// home: the last data drawn. counted: the last one whose Needs-you count was known, for the title. lost: the last read of Home failed. under: the address of the last list, which a dialog lies over and a track goes back to. backlogs: root -> GET /api/backlog's data or "failed". open: the key of the row whose open part is drawn. track: the open track's data (null: loading). pending: newer data of the page on screen (Home or the track), held while a person types. start: the dialog's data (null: loading); pick: what is chosen in it; dlgFailed: its last fetch, or the track's, failed.
+// said: what a start says, beside its button or at the question it is about ({ text, bad, field }). The listeners read state; draw is App's setter.
+let state = { route: here(), home: null, counted: null, lost: false, under: underOf(here(), hrefOf(listRoute(read(LIST)))), backlogs: {}, open: null, track: null, pending: null, start: null, pick: pickOf(here() ?? {}), dlgFailed: false, said: null, confirm: null, toasts: storedToasts() }, draw = () => {};
 // The tab's title is the title of the page on screen.
@@ -154,12 +154,10 @@ const notThere = (data) => {
 };
-const startForm = () => root.querySelector("form.start"), picksNow = (form) => Object.fromEntries([...form.querySelectorAll("input[type=radio]:checked")].map((f) => [f.name, f.value]));
-// The Start dialog's fetch. With its form on screen this is a search or a retry: the picks go along and come back as the defaults, so new data never moves a pick.
-// after: what the line beside the button says already (a refusal); it stays, and a choice that is gone is added to it.
-const loadStart = async (after = "") => {
-  const n = ++askedD, form = startForm(), drawn = form && state.start;
-  const { title: _, brief: __, ...picks } = unsentOf(state.route); // the text stays here: a long brief does not fit in an address
-  const params = new URLSearchParams(Object.entries({ ...state.route.params, ...picks, ...(drawn ? { repo: drawn.repo.root, ...picksNow(form) } : {}) }));
+const startForm = () => root.querySelector("form.start");
+// The Start dialog's fetch: when it opens, for another repository, and again after a refusal, which can be about something that changed. It never moves a choice that was made.
+// left: the picked repository was not there. Then none is picked for the person, also when only one is left.
+const loadStart = async (left = false) => {
+  const n = ++askedD, drawn = !!state.start, { title: _, brief: __, repo: ___, ...params } = state.route.params, { repo } = state.pick; // the text stays here: a long one does not fit in an address
   let r, data;
   try {
-    r = await fetch("/api/start?" + params, { headers: JSON_HEAD });
+    r = await fetch("/api/start?" + new URLSearchParams({ ...params, ...(repo ? { repo } : {}) }), { headers: JSON_HEAD });
     data = await r.json();
@@ -171,19 +169,20 @@ const loadStart = async (after = "") => {
   if (n !== askedD) return;
-  if (r.status !== 200) return drawn ? update({ said: { text: after || data.error, bad: true }, dlgFailed: false }) : notThere(data); // a form on screen is never taken away with its text
-  const on = drawn ? picksNow(form) : {}, picked = on.issue, row = state.start?.issues?.find((i) => String(i.number) === picked);
-  if (row && data.issues && !data.issues.some((i) => i.number === row.number)) data.issues.unshift(row); // picked while the search ran
-  const gone = drawn ? dropped(on, state.start, data) : "";
-  update({ start: data, dlgFailed: false, ...(gone ? { said: { text: [after, gone].filter(Boolean).join(" "), bad: true } } : {}) });
-};
-// After each draw and each change: a group whose picked choice is gone falls back to its default, and the button names the picked issue.
-const syncStart = () => {
-  const form = startForm();
-  if (!form) return;
-  for (const seg of form.querySelectorAll(".seg")) {
-    const radios = [...seg.querySelectorAll("input")];
-    if (!radios.some((f) => f.checked)) (radios.find((f) => f.defaultChecked) ?? radios[0]).checked = true;
+  if (r.status === 404 && repo && !params.draft) { // forgotten at once, so the dialog never opens with it again; what was typed stays
+    update({ start: null, dlgFailed: false, pick: drafts.gone(state.route.params, state.pick), said: { text: repo.split("/").pop() + " is not here any more. Pick another repo.", bad: true, field: "repo" } });
+    return loadStart(true);
   }
-  const on = picksNow(form);
-  form.querySelector("button.primary").firstChild.data = startLabel(on.from === "issue" ? on.issue : null); // the text node is Preact's own: it stays
+  if (r.status !== 200) return drawn ? update({ said: { text: data.error, bad: true, field: r.status === 404 ? "repo" : null }, dlgFailed: false }) : notThere(data); // a dialog on screen is never taken away with its text
+  if (left) return update({ start: { repo: null, repos: data.repos }, dlgFailed: false });
+  const pick = startFill(data, state.pick, lastStart());
+  update({ start: data, pick: pick.repo === repo ? pick : drafts.keep(state.route.params, pick, state.pick), dlgFailed: false }); // the one repository there is was not named
+};
+// One choice in the dialog, typed text too (startChoose).
+const choose = (name, value) => {
+  const saved = lastStart(), next = startChoose({ pick: state.pick, said: state.said, saved }, name, value);
+  if (next.saved !== saved) try { localStorage.setItem(LAST, next.saved); } catch { /* storage refused: it is not remembered */ }
+  const pick = drafts.keep(state.route.params, next.pick, state.pick); // another repository can have its own text
+  update({ pick, said: next.said });
+  if (name === "repo") loadStart();
 };
+const pickBy = (el) => choose(el.dataset.pick, el.type === "checkbox" ? el.checked : el.dataset.pick === "issue" ? Number(el.value) : el.value);
 
@@ -201,3 +200,3 @@ const closeConfirm = () => { if (state.confirm !== running) update({ confirm: nu
 const dialogOn = ({ confirm, route }) => !!confirm || route.page === "start";
-// ✕, the shade and Escape: a confirm closes, else Start goes back to the list under it.
+// ✕, the shade and Escape: a confirm closes, else Start goes back to the list under it. What was typed in Start is there when it opens again.
 const closeDialog = () => {
@@ -209,4 +208,9 @@ const closeDialog = () => {
 };
-// Escape and the shade are easy to hit by accident: they never throw away a typed title or brief. ✕ and Cancel do.
-const dismiss = () => { if (state.confirm || ![...(startForm()?.querySelectorAll("[name=title], [name=brief]") ?? [])].some((f) => f.value)) closeDialog(); };
+let opener = null, startOpen = false; // the link that opened Start work, and whether it is drawn
+// Start work closed, whatever closed it: the focus goes back to what opened it, else (that is gone, hidden, or it was opened by an address) to the page's heading.
+const focusBack = () => {
+  if (opener?.isConnected) opener.focus();
+  if (!opener || document.activeElement !== opener) root.querySelector("#page h1")?.focus();
+  opener = null;
+};
 const show = (route) => {
@@ -214,5 +218,5 @@ const show = (route) => {
   if (moved) { closeGone?.(); closeGone = null; }
-  const dialogStays = page === prev.page && (page !== "start" || formOf(route) === formOf(prev));
-  if (dialogStays && (route.params.q ?? "") !== (prev.params.q ?? "")) { const box = root.querySelector(page === "start" ? ".dlg [name=q]" : ".hsearch [name=q]"); if (box) box.value = route.params.q ?? ""; } // another search: the box says it; typing after this stays
-  if (!dialogStays) { askedD++; update({ route, start: null, dlgFailed: false, said: null, ...(prev.page === "start" && state.unsent?.form === formOf(prev) ? { unsent: null } : {}) }); } // the dialog, or the other form, is closed: no answer for it is drawn
+  const dialogStays = page === prev.page && (page !== "start" || hrefOf(route) === hrefOf(prev));
+  if (dialogStays && (route.params.q ?? "") !== (prev.params.q ?? "")) { const box = root.querySelector(".hsearch [name=q]"); if (box) box.value = route.params.q ?? ""; } // another search: the box says it; typing after this stays
+  if (!dialogStays) { askedD++; update({ route, start: null, pick: pickOf(route), dlgFailed: false, said: null }); } // the dialog, or the other one, is closed: no answer for it is drawn
   if (moved) update({ route, confirm: null, pending: null, track: null, dlgFailed: false }); else { update({ route, ...(page === "track" ? { pending: null } : {}) }); closeConfirm(); } // a track's held data is the tab's it was read for: the load below brings this tab's, and the rail's
@@ -272,10 +276,5 @@ const onSubmit = async (e) => {
   if (e.target.matches(".hsearch")) { e.preventDefault(); return go(routeOf("/backlog?" + new URLSearchParams([...new FormData(e.target)].filter(([, v]) => v)))); } // Enter in the search box: a new route
-  if (e.target.id === "sf") { // Start's search: the same form, so the address changes in place and Back does not walk through searches
-    e.preventDefault();
-    const { q: _, ...params } = state.route.params, q = new FormData(e.target).get("q"), route = { page: "start", params: q ? { ...params, q } : params };
-    history.replaceState(null, "", hrefOf(route));
-    return show(route);
-  }
-  const form = e.target, start = form === startForm(), startOf = start && formOf(state.route), focused = document.activeElement, by = e.submitter, body = new URLSearchParams(new FormData(form)), action = form.getAttribute("action"); // getAttribute: a field named "action" would hide form.action
+  const form = e.target, start = form === startForm(), typing = start && { params: state.route.params, pick: state.pick }, focused = document.activeElement, by = e.submitter, body = new URLSearchParams(start ? startBody(state.start, state.pick) ?? {} : new FormData(form)), action = form.getAttribute("action"); // getAttribute: a field named "action" would hide form.action
   e.preventDefault();
+  if (start && !body.size) return; // something is missing: the button says what
   if (by?.name) body.append(by.name, by.value);
@@ -290,3 +289,3 @@ const onSubmit = async (e) => {
   if (confirm && running === confirm) running = null;
-  if (start) { form.inert = false; if (starting === form) starting = null; }
+  if (start) { form.inert = false; if (starting === form) starting = null; if (result.ok) drafts.ran(typing.params, typing.pick); }
   for (const d of form.querySelectorAll("details[open]")) d.open = false; // the agent menu it was picked from
@@ -307,3 +306,2 @@ const onSubmit = async (e) => {
   const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, under: listRoute(state.under), start, offScreen: start && !form.isConnected });
-  if (next.unsent) update({ unsent: { form: startOf, params: Object.fromEntries(body) } });
   if (next.confirm) update({ confirm: { ...next.confirm, request } });
@@ -311,6 +309,5 @@ const onSubmit = async (e) => {
   if (next.stays) { // the form stays as it is and says why; its choices are read again, because the refusal can be about one that changed
-    const { title, text } = result.toast;
-    update({ said: { text: result.lost ? title + " " + text : text || title, bad: true } });
+    update({ said: startSaid(result) });
     if (document.activeElement === document.body) focused.focus();
-    if (!result.lost) loadStart(state.said.text);
+    if (!result.lost) loadStart();
     return;
@@ -332,2 +329,4 @@ const onClick = (e) => {
   if (b?.dataset.open) { mark(b.dataset.open, true); return update({ open: state.open === b.dataset.open ? null : b.dataset.open }); } // the row a person opens is the selected one: Enter never acts on another
+  const made = e.target.closest("button[data-pick]");
+  if (made) { pickBy(made); const box = made.dataset.pick === "q" && root.querySelector(".wq"); if (box) { box.value = ""; box.focus(); } return; }
   const a = e.target.closest("a");
@@ -335,3 +334,3 @@ const onClick = (e) => {
   if (a.matches(".toast .x")) { e.preventDefault(); return closeToast(state.toasts.find((t) => t.key === a.closest(".toast").dataset.key)); }
-  if (a.hasAttribute("data-close")) { e.preventDefault(); return a.matches(".shade") ? dismiss() : closeDialog(); }
+  if (a.hasAttribute("data-close")) { e.preventDefault(); return closeDialog(); }
   const route = routeOf(a.pathname + a.search);
@@ -341,2 +340,3 @@ const onClick = (e) => {
   if (menu) menu.open = false;
+  if (route.page === "start" && state.route.page !== "start") opener = a;
   go(route);
@@ -357,3 +357,3 @@ const onKey = (e) => {
   if (e.metaKey || e.ctrlKey || e.altKey) return;
-  if (dialogOn(state)) { if (e.key === "Escape") { e.preventDefault(); dismiss(); } return; }
+  if (dialogOn(state)) { if (e.key === "Escape") { e.preventDefault(); closeDialog(); } if (e.key === "Enter" && e.target.matches?.(".wq")) e.preventDefault(); return; } // Enter in the issue search would press Start
   if (!isList(state.route.page)) return;
@@ -420,3 +420,3 @@ let chatOpen = null; // "<track>|<chat id>" of the chat whose tab was shown
 function App() {
-  const [{ route, home, under, backlogs, lost, open, track, pending, start, dlgFailed, said, confirm, toasts }, set] = useState(state);
+  const [{ route, home, under, backlogs, lost, open, track, pending, start, pick, dlgFailed, said, confirm, toasts }, set] = useState(state);
   const stream = streamOf({ route, home, track });
@@ -432,6 +432,6 @@ function App() {
     addEventListener("popstate", () => { const to = here(); if (to) show(to); else location.reload(); });
-    root.addEventListener("input", (e) => { typed.note(e.target); if (e.target.matches(".hsearch [name=q]")) filterBacklog(); });
+    root.addEventListener("input", (e) => { typed.note(e.target); if (e.target.matches(".hsearch [name=q]")) filterBacklog(); if (e.target.matches("textarea[data-pick], .wq")) pickBy(e.target); });
     watchBar();
     systemDark.addEventListener("change", () => update({}));
-    root.addEventListener("change", (e) => { typed.note(e.target); syncStart(); });
+    root.addEventListener("change", (e) => { typed.note(e.target); if (e.target.matches("select[data-pick], [type=checkbox][data-pick]")) pickBy(e.target); });
     setInterval(() => {
@@ -448,3 +448,3 @@ function App() {
   useEffect(() => { if (home) mark(read(CUR)); }); // each draw can bring, drop or repaint the row
-  useEffect(() => { filterBacklog(); edges(); if (route.page === "start") syncStart(); });
+  useEffect(() => { filterBacklog(); edges(); });
   useEffect(() => { // the part of an opened row takes the focus, never its text box: a phone would raise its keyboard, new data would wait while the person only reads, and a second Enter would press an answer
@@ -457,3 +457,3 @@ function App() {
   useEffect(() => typed.draw());
-  useEffect(() => taps.draw()); // after syncStart, which writes the Start button's label: a draw can also repaint a pressed button, or draw its row anew
+  useEffect(() => taps.draw()); // a draw can repaint a pressed button, or draw its row anew
   const dialog = dialogOn({ confirm, route }), filled = !!start, list = listRoute(under);
@@ -461,5 +461,9 @@ function App() {
     root.querySelector("#page").inert = dialog;
+    if (startOpen && route.page !== "start") focusBack();
+    startOpen = route.page === "start";
     if (confirm) root.querySelector(".dlg .line [data-close]").focus();
-    else if (dialog && !root.querySelector(".dlg").contains(document.activeElement)) root.querySelector(".dlg [data-close]").focus();
+    else if (dialog && !root.querySelector(".dlg").contains(document.activeElement)) (root.querySelector(".dlg [data-first]") ?? root.querySelector(".dlg [data-close]")).focus(); // Start's text box, else what closes the dialog
+    if (dialog && filled) root.querySelector(".wis [aria-pressed=true]")?.scrollIntoView({ block: "nearest" }); // the issue it was opened for
   }, [confirm, dialog, route.page, filled, dlgFailed]); // a link that was tapped in a dialog can go with its part
+  useEffect(() => { root.querySelector(".wbad")?.scrollIntoView({ block: "nearest" }); }, [said]); // a refusal can be about a question that is not on a phone's screen
   // #page stays the same element when Home's first data replaces Loading: else Preact moves the dialog after it, and a field that is moved loses the focus.
@@ -467,3 +471,3 @@ function App() {
     <${Toasts} list=${toasts} />${pending && !dialog ? html`<button type="button" id="newdata" class="pill" onClick=${() => update({ [onTrack() ? "track" : "home"]: state.pending, pending: null })}>New data</button>` : null}
-    ${route.page === "start" ? html`<${Start} data=${start} failed=${dlgFailed} retry=${hrefOf(route)} said=${said} form=${formOf(route)} params=${{ ...route.params, ...unsentOf(route) }} />` : null}${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route)} />` : null}`;
+    ${route.page === "start" ? html`<${Start} data=${start} pick=${pick} failed=${dlgFailed} retry=${hrefOf(route)} said=${said} form=${startKey(route.params)} draft=${!!route.params.draft} />` : null}${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route)} />` : null}`;
 }
diff --git a/home/app/views.js b/home/app/views.js
--- a/home/app/views.js
+++ b/home/app/views.js
@@ -1,6 +1,6 @@
 // Home's components: props in, htm vnodes out, no hook. CSS (page.js), the keys and layout-check.mjs read the classes and names.
-// A field a person can change gets its first state by defaultChecked or defaultValue, never checked or value: Preact would write those over what the person picked or typed.
+// A field a person can change gets its first state by defaultChecked or defaultValue, never checked or value: Preact would write those over what the person picked or typed. The Start dialog's plates and selects are drawn from the pick main.js keeps; its text is not.
 import { html } from "../vendor/htm-preact.mjs";
 import { ICONS, SVG_ATTRS } from "./icons.js";
-import { hrefOf, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe, VIEWS, placeHref, toView, toRepo, toGroup, toNeeds, filterOf, talliesOf, countOf, screenOf, startOff, headOf, needsSay, NOWHERE } from "./logic.js";
+import { hrefOf, CODE_CHANGED, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, needsMe, VIEWS, placeHref, toView, toRepo, toGroup, toNeeds, filterOf, talliesOf, countOf, screenOf, startOff, headOf, needsSay, NOWHERE, startSays } from "./logic.js";
 import { Chat } from "./chat.js";
@@ -162,3 +162,3 @@ export const Lists = ({ at, find = {}, home = null, backlogs = {}, failed = fals
   const all = home?.warns ?? [], warns = screen.kind === "engine" ? [] : screen.text && screen.text === all[0] ? all.slice(1) : onHome && why ? [why, ...all.slice(1)] : all; // the reason is said once
-  return html`<div class="hm"><${ViewRail} at=${at} repo=${repo} home=${home} backlogs=${backlogs} theme=${theme} /><div class="hmain"><header class="htop"><a class="hlogo2" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /></a><h1>${head.view}${head.repo ? html`<span> · ${head.repo}</span>` : null}</h1>${onHome ? html`<${Flip} label="Group" a="Repo" b="Status" on=${at.group === "status"} href=${placeHref(toGroup(at))} />` : null}<span class="grow"></span><${StartLink} off=${off} repo=${repo}><${Icon} name="plus" />Start work <kbd>N</kbd></${StartLink}></header>
+  return html`<div class="hm"><${ViewRail} at=${at} repo=${repo} home=${home} backlogs=${backlogs} theme=${theme} /><div class="hmain"><header class="htop"><a class="hlogo2" href="/" aria-label="Forge, go to Home"><${Icon} name="logo" /></a><h1 tabindex="-1">${head.view}${head.repo ? html`<span> · ${head.repo}</span>` : null}</h1>${onHome ? html`<${Flip} label="Group" a="Repo" b="Status" on=${at.group === "status"} href=${placeHref(toGroup(at))} />` : null}<span class="grow"></span><${StartLink} off=${off} repo=${repo}><${Icon} name="plus" />Start work <kbd>N</kbd></${StartLink}></header>
 <main class="hlist" data-home>${home?.refreshing ? html`<i id="loading" hidden></i>` : null}<${CodeWarning} changed=${!!home?.codeChanged} />${off && home?.repos.length ? html`<p class="note" id="nowhere">Start work is off: ${off}</p>` : null}${warns.length ? html`<p class="hwarn"><${Icon} name="triangle-alert" /><span>${warns.join(" · ")}</span></p>` : null}${at.view === "backlog" && ["rows", "nomatch", "unread"].includes(screen.kind) ? html`<${Find} at=${at} find=${find} data=${repo && backlogs[repo] !== "failed" ? backlogs[repo] : null} />` : null}${onHome && needs ? html`<p class="hstrip"><a href=${placeHref(toNeeds(at))} aria-current=${at.needs ? "true" : null}><${Icon} name="s-you" />Needs you <${Lcd} n=${needs} /></a>${at.needs ? html`<a class="hlink" href=${placeHref(toNeeds(at))}>Show all tracks</a>` : null}</p>` : onHome && at.group === "repo" && !why ? html`<p class="hstrip hquiet">Nothing needs you.</p>` : null}${rows ? html`<${Groups} at=${at} screen=${screen} home=${home} repo=${repo} open=${open} off=${off} now=${now} />` : html`<${Empty} screen=${screen} off=${off} repo=${repo} />`}<${Foot} home=${home} theme=${theme} /></main></div><${ViewBar} at=${at} repo=${repo} home=${home} backlogs=${backlogs} off=${off} /></div>`;
@@ -203,3 +203,3 @@ export const Rail = ({ data: { rail, place, picks, refreshing, codeChanged } })
 export const Track = ({ data: d, back = "/", failed = false, retry, opened = false, onToast, onChanged }) => {
-  const bar = html`<header class="bar"><a href=${back} class="btn secondary">← Home</a><h1>${d?.title ?? "Track"}</h1>${d ? html`<span class="sub">${d.sub}</span>` : null}<span class="grow"></span>${d ? html`<${Refresh} fields=${d.place} />` : null}</header>`;
+  const bar = html`<header class="bar"><a href=${back} class="btn secondary">← Home</a><h1 tabindex="-1">${d?.title ?? "Track"}</h1>${d ? html`<span class="sub">${d.sub}</span>` : null}<span class="grow"></span>${d ? html`<${Refresh} fields=${d.place} />` : null}</header>`;
   if (!d) return html`${bar}<main class="track">${failed ? html`<p class="note">Could not load the track. <a href=${retry} class="btn">Try again</a></p>` : html`<${Note} text="Loading…" />`}</main>`;
@@ -209,23 +209,33 @@ export const Track = ({ data: d, back = "/", failed = false, retry, opened = fal
 
-// One question as segments. A choice's key is its value up to the ":": a model keeps its place (and the person's pick) when its name starts another model.
-const Seg = ({ list, name, on, cls = "" }) => html`<div class=${"seg" + (cls ? " " + cls : "")}>${list.map(([k, label]) => html`<label key=${k.split(":")[0]}><input type="radio" name=${name} value=${k} defaultChecked=${k === on} /><span>${label}</span></label>`)}</div>${list.map(([k, , text]) => html`<p class="seg-hint" data-for=${k}>${text}</p>`)}`;
-
-// The Start dialog over Home. data: GET /api/start's, null while it loads. said: { text, bad } beside the button. form: the form's name; another one is drawn new.
-// params: the route's. A failed start that came back by an address brings what the person typed (title, brief, also, custom) as the fields' first state.
-export const Start = ({ data: d, failed = false, retry, said = null, form = "", params = {} }) => {
-  const repo = d?.repo, home = hrefOf({ page: "home", params: { repo: repo?.root } });
-  const again = failed ? html`<p class="note">${repo ? "Could not load this again." : "Could not load the form."} <a href=${retry} class="btn">Try again</a></p>` : null;
-  const tab = (v, on) => html`<input class="tabr" type="radio" name="from" id=${"from-" + v} value=${v} defaultChecked=${on} />`;
-  const what = () => (d.draft ? html`<div class="sect fill nob"><h2>${d.draft.title}</h2><span class="hint">${d.draft.line}</span><${Hidden} fields=${{ draft: d.draft.slug }} />${again}</div>`
-    : html`${tab("issue", d.fromIssue)}${tab("scratch", !d.fromIssue)}<div class="tabs"><label for="from-issue">From an issue</label><label for="from-scratch">From scratch</label></div>
-<div class="p-issue fill"><div class="line pad2"><input type="text" name="q" form="sf" defaultValue=${d.q} placeholder="search issues" /><button class="secondary" form="sf">Search</button></div><div class="list fill">${again}${d.issues === null ? html`<${Note} text="gh unavailable — the backlog may be stale" />` : !d.issues.length ? html`<${Note} text="no open issues" />`
-    : d.issues.map((i) => html`<label class="opt" key=${i.number}><input type="radio" name="issue" value=${i.number} defaultChecked=${i.number === d.picked} /> <span class="ref">#${i.number}</span><span class="t"><b>${i.title}</b></span><span class="meta">${i.meta}</span></label>`)}</div></div>
-<div class="p-scratch fill sect nob"><span class="hint">What is it? One line — this becomes the slug</span><div class="line"><input type="text" name="title" defaultValue=${params.title ?? ""} /></div><span class="hint">Anything the agent should know (optional)</span><textarea name="brief" rows="5" defaultValue=${params.brief ?? ""}></textarea><label class="opt"><input type="checkbox" name="also" defaultChecked=${!!params.also} /> Also open an issue so it shows in the backlog if this stalls</label></div>`);
-  const models = () => d.kinds.map((a) => (a.models.length
-    ? html`<div class="mk" key=${a.key} data-k=${a.key}><${Seg} list=${a.models.map((m) => [m.value, m.label, ""])} name=${"model." + a.key} on=${a.models.find((m) => m.on)?.value} /></div>`
-    : html`<p class="mnone" key=${a.key} data-k=${a.key}>${a.none + " It starts with its own model."}</p>`));
-  const body = !d ? html`<div class="list fill">${again ?? html`<${Note} text="Loading…" />`}</div>`
-    : !repo ? html`<div class="list fill"><${Note} text="Start work in…" />${d.repos.map((r) => html`<a class="opt" href=${hrefOf({ page: "start", params: { repo: r.root } })}><b>${r.label}</b><span class="meta">${r.root}</span></a>`)}</div>`
-    : html`${d.draft ? null : html`<form id="sf" method="get" action="/start"><${Hidden} fields=${{ repo: repo.root }} /></form>`}<form key=${form} method="post" action="/start" class="start"><${Hidden} fields=${{ repo: repo.root }} />${what()}<div class="sect"><h2>${d.where}</h2><${Seg} list=${d.ways} name="way" on=${d.way} /></div><div class="sect"><h2>${d.modeQ}</h2><${Seg} list=${d.modes} name="mode" on=${d.mode} /></div><div class="sect two"><div><h2>Run with</h2><${Seg} list=${d.kinds.map((a) => [a.key, a.name, ""])} name="agent" on=${d.agent} cls="agents" /></div><div class="mcol"><h2>Model</h2><${Seg} list=${[["", "Default", ""], ["1", "Custom", ""]]} name="custom" on=${params.custom === "1" ? "1" : ""} />${models()}<p class=${d.draft ? "mdraft" : "msand"}>${d.sandNote}</p></div></div><div class="sect line"><span class=${"grow said nop" + (said?.bad ? " bad" : "")} aria-live="polite">${said?.text ?? ""}</span><a href=${home} class="btn secondary" data-close>Cancel</a><button class="primary">Start</button></div></form>`;
-  return html`<a class="shade" href=${home} aria-label="Cancel" data-close></a><div class="dlg" role="dialog" aria-modal="true" aria-label="Start work"><header class="bar"><h1>Start work</h1>${d ? html`<span class="sub">${repo ? repo.name : "pick a repo"}</span>` : null}<span class="grow"></span><a href=${home} class="btn secondary" data-close>✕</a></header>${body}</div>`;
+// --- The Start work dialog, over Home. Class names start with w; their CSS is START_CSS in page.js. startSays in logic.js says what is chosen and what is missing. main.js reads data-pick: the choice a control makes. ---
+// One question: its label, its controls and, when a start was refused about it (said.field), the reason.
+const Asks = ({ label, name, said, children }) => html`<div class="wf" role="group" aria-label=${label}><span>${label}</span><div>${children}${said?.field === name ? html`<p class="wbad" role="alert">${said.text}</p>` : null}</div></div>`;
+const Plate = ({ name, value, on, off = null, title = null, children }) => html`<button type="button" data-pick=${name} value=${value} aria-pressed=${on ? "true" : "false"} disabled=${!!off} title=${title}>${children}</button>`;
+const Bones = ({ n = 1 }) => html`<div class="wbones" aria-hidden="true">${Array.from({ length: n }, () => html`<i></i>`)}</div>`;
+// A select's options are written by selected, from the pick that main.js keeps: each change comes back to it, so the two never differ. empty: the words when nothing in the list is picked, null when something is.
+const Picks = ({ name, label, empty, list, off = false }) => html`<select data-pick=${name} aria-label=${label} disabled=${off}>${empty ? html`<option key="" value="" disabled selected>${empty}</option>` : null}${list.map((o) => html`<option key=${"o" + o.value} value=${o.value} selected=${!empty && o.on} disabled=${!!o.off}>${o.label}</option>`)}</select>`;
+// The issues to pick from, the picked one always among them, whatever else this part of the dialog says: what is sent is what is drawn. One that is closed says so, and a tap lets it go.
+const Plates = ({ s }) => (s.issues.length ? html`<div class="wis">${s.issues.map((i) => html`<${Plate} key=${i.number} name="issue" value=${i.number} on=${i === s.issue} title=${i.closed ? "Remove #" + i.number : null}><span class="c">#${i.number}</span> <span>${i.closed ? "is not open now" : i.title}</span>${i.closed ? html`<${Icon} name="x" />` : null}</${Plate}>`)}</div>` : null);
+const Issues = ({ d, s, pick, name, again }) => (d.issues === null ? html`<p class="wnote">GitHub did not answer, so the open issues of ${name} are not listed. ${again}</p><${Plates} s=${s} />`
+  : !d.issues.length ? html`<p class="wnote">No open issues in ${name}. Describe the work above.</p><${Plates} s=${s} />`
+  : html`<input type="search" class="wq" data-pick="q" defaultValue=${pick.q} placeholder=${"Or find an issue in " + name} aria-label="Find an issue" autocomplete="off" enterkeyhint="search" />
+<${Plates} s=${s} />${s.none ? html`<div class="hnil" data-empty="nomatch"><b>No open issue in ${name} matches “${pick.q}”.</b><p>You can describe the work above instead.</p><div class="do"><button type="button" class="hlink" data-pick="q" value="">Clear the search</button></div></div>` : null}`);
+
+// data: GET /api/start's, null while it loads. pick: what is chosen (startDrafts and startFill in logic.js). said: { text, bad, field } of the last start, or the step it is at. form: the dialog's name (startKey); another one is drawn new. draft: the address names one.
+export const Start = ({ data: d, pick, failed = false, retry, said = null, form = "", draft = false }) => {
+  const s = startSays(d, pick), loading = s.need === "load", repo = d?.repos.find((r) => r.root === pick.repo) ?? null, back = hrefOf({ page: "home" }), own = !!d?.repo && !!repo && !loading;
+  const again = html`<a href=${retry} class="hlink">Try again</a>`, lost = failed ? html`<p class="wnote" role="alert">Could not reach web Home. ${again}</p>` : null, boxed = s.place?.key === "sandboxed";
+  const what = draft ? d ? html`<p class="wdraft"><b>${d.draft?.title}</b><small>${d.draft?.line}</small></p>` : lost ?? html`<${Bones} n=${2} />`
+    : html`<textarea key=${pick.first} data-pick="text" data-first=${pick.issue === null ? "" : null} rows="2" defaultValue=${pick.first} placeholder=${s.issue ? "Anything the agent should know about it (optional)" : "Describe the work in a sentence or two"} aria-label="What to do"></textarea>${pick.text.trim() && !s.issue ? html`<label class="walso"><input type="checkbox" data-pick="also" defaultChecked=${pick.also} /> Also open an issue, so it shows in the backlog if this stalls</label>` : null}
+${!lost && own ? html`<${Issues} d=${d} s=${s} pick=${pick} name=${repo.label} again=${again} />` : html`<${Plates} s=${s} />${lost ?? (loading ? html`<div aria-busy="true"><span class="sr">Loading the issues</span><${Bones} n=${4} /></div>` : null)}`}`;
+  const offs = s.place ? s.kinds.filter((k) => k.off) : [];
+  return html`<a class="shade" href=${back} aria-label="Close" data-close></a><div class="dlg wk" role="dialog" aria-modal="true" aria-label="Start work"><form key=${form} method="post" action="/start" class="start"><header class="whead"><h1>Start work</h1><a href=${back} class="wx" aria-label="Close" data-close><${Icon} name="x" /></a></header>
+<div class="wb"><${Asks} label="Repo" name="repo" said=${said}>${d ? html`<div class="wpl">${(d.draft ? [repo] : d.repos).map((r) => html`<${Plate} key=${r.root} name="repo" value=${r.root} on=${r === repo}><${Icon} name=${r.icon} />${r.label}</${Plate}>`)}</div>` : html`<${Bones} />`}</${Asks}>
+<${Asks} label="What to do" name="what" said=${said}>${what}</${Asks}>${d && !d.places ? null : html`
+<${Asks} label="Where it works" name="place" said=${said}>${d ? html`<div class="wwh">${d.places.map((p) => html`<${Plate} key=${p.key} name="place" value=${p.key} on=${p === s.place} off=${p.off}><b>${p.label}</b><small>${p.off ?? p.text}</small></${Plate}>`)}</div>` : html`<${Bones} n=${3} />`}</${Asks}>
+<${Asks} label="It may decide" name="mode" said=${said}>${d ? html`<div class="wpl">${d.modes.map(([key, label, text]) => html`<${Plate} key=${key} name="mode" value=${key} on=${key === pick.mode} title=${text}>${label}</${Plate}>`)}</div>` : html`<${Bones} />`}</${Asks}>
+<${Asks} label="Agent" name=${said?.field === "model" ? "model" : "kind"} said=${said}>${d ? html`<div class="wtwo"><${Picks} name="kind" label="Agent" empty=${s.kind ? null : "Pick an agent"} list=${s.kinds.map((k) => ({ value: k.key, label: k.name, on: k === s.kind, off: k.off }))} />
+<${Picks} key=${s.kind?.key} name="model" label="Model" empty=${pick.model && !s.model && !s.plain ? "Pick a model" : null} off=${s.plain || !s.kind?.models.length} list=${[{ value: "", label: "Default model", on: !s.model }, ...(s.kind?.models ?? []).map((m) => ({ value: m.value.split(":")[0], label: m.label, on: m === s.model }))]} /></div>
+${offs.map((k) => html`<p class="wnote" key=${k.key}>${k.off}</p>`)}${s.kind?.none && !s.kind.off ? html`<p class="wnote">${s.kind.none} It starts with its own model.</p>` : null}${boxed ? html`<p class="wnote">${d.sandNote}</p>` : null}` : html`<${Bones} />`}</${Asks}>`}</div>
+<footer class="wfoot"><p class=${"said" + (said?.bad ? " bad" : "")} aria-live="polite">${said?.field ? "" : said?.text ?? ""}</p><button class="hb key" disabled=${!!s.need}>${s.label}</button></footer></form></div>`;
 };
diff --git a/home/page.js b/home/page.js
--- a/home/page.js
+++ b/home/page.js
@@ -87,11 +87,20 @@ body:has(.hbar) :is(.toasts,#newdata){bottom:calc(142px + env(safe-area-inset-bo
 
+// The Start work dialog, over the list. Its middle scrolls and its foot stays, so the button is always on the screen; on a phone it is the whole screen.
+const START_CSS = `
+.wk{width:min(620px,calc(100vw - 24px));height:auto;max-height:calc(100dvh - 24px);border:0;border-radius:7px;background:var(--f-hi);color:var(--f-ink);font:400 13px/1.4 var(--f-body);box-shadow:none}.shade:has(+.wk){background:#0c0d0cad}.wk :focus-visible{outline:2px solid var(--f-focus);outline-offset:2px}.wk .i{stroke-width:2}
+.wk form{display:flex;flex-direction:column;align-items:stretch;gap:0;flex:1;min-height:0}.whead{display:flex;align-items:center;justify-content:space-between;flex:none;padding:14px 16px 0 22px}.whead h1{margin:0;font:700 21px/1 var(--f-body);letter-spacing:-.025em}.wx{display:grid;place-items:center;width:28px;height:28px;border-radius:4px;color:var(--f-mid)}.wx:hover{background:var(--f-tone)}.wx .i{width:18px;height:18px}
+.wb{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:0 22px 14px}.wf{display:grid;grid-template-columns:96px minmax(0,1fr);gap:10px;margin-top:14px;align-items:start}.wf>span{padding-top:7px;color:var(--f-mute)}
+.wk :is(textarea,select,.wq){display:block;width:100%;min-width:0;height:auto;min-height:32px;padding:0 10px;border:1px solid var(--f-edge);border-radius:4px;background:var(--f-hi);color:var(--f-ink);font:400 13px/1.4 var(--f-body)}.wk.dlg textarea{padding:8px 10px;resize:none;field-sizing:content;min-height:55px;max-height:180px}.wk ::placeholder{color:var(--f-mute);opacity:1}.wq{margin-top:7px}.wk select:disabled{border-color:var(--f-line);color:var(--f-mute);opacity:1}
+.wk [aria-pressed]{justify-content:flex-start;height:auto;border:0;border-radius:4px;background:none;color:var(--f-mid);font:400 13px/1.4 var(--f-body);text-align:left;white-space:normal;cursor:pointer}.wk [aria-pressed]:hover{background:var(--f-plate)}.wk [aria-pressed=true]{background:var(--f-tone);color:var(--f-ink);box-shadow:inset 0 0 0 1.5px var(--f-ink)}.wk [aria-pressed]:disabled{background:none;color:var(--f-mute);color:color-mix(in srgb,var(--f-mute) 62%,var(--f-hi));opacity:1;cursor:not-allowed}
+.wpl{display:flex;flex-wrap:wrap;gap:3px}.wk .wpl button{display:flex;align-items:center;gap:6px;min-height:31px;padding:0 10px;font-weight:500}.wpl .i{width:16px;height:16px}
+.wwh,.wis{display:grid;gap:2px}.wk .wwh button{display:block;padding:6px 10px 7px}.wwh :is(b,small){display:block}.wwh small{color:var(--f-mute);font-size:12.5px;line-height:1.35}.wwh [aria-pressed=true] small{color:var(--f-mid)}.wwh :disabled b{font-weight:500}
+.wis{margin-top:5px;max-height:158px;overflow-y:auto;overscroll-behavior:contain}.wis:empty{display:none}.wk .wis button{display:flex;align-items:center;gap:9px;min-height:30px;padding:4px 10px}.wis .c{flex:none;min-width:34px;color:var(--f-mute);font-variant-numeric:tabular-nums}.wis span{min-width:0;overflow-wrap:anywhere}.wis .i{flex:none;width:16px;height:16px;margin-left:auto}.wk .hnil{padding:8px 0 0}.wk .hnil .do{margin-top:4px}.wk button.hlink{height:auto;padding:0;border:0;background:none;font:500 13px/1.4 var(--f-body)}
+.wtwo{display:grid;grid-template-columns:1fr 1fr;gap:10px}.wnote{margin:6px 0 0;color:var(--f-mute);font-size:12.5px;line-height:1.4}.wbad{margin:6px 0 0;color:var(--f-red);font-weight:500}.walso{display:flex;align-items:center;gap:7px;min-height:26px;margin-top:4px;color:var(--f-mid);cursor:pointer}.wdraft{margin:0;padding-top:6px}.wdraft :is(b,small){display:block}.wdraft small{color:var(--f-mute);font-size:12.5px}
+.wbones{display:grid;gap:2px}.wbones i{height:31px;border-radius:4px;background:var(--f-tone);animation:horb 2.4s ease-in-out infinite}.wbones i:nth-child(n+2){opacity:.7}[aria-busy]>.wbones{margin-top:7px}
+.wfoot{display:flex;align-items:center;justify-content:flex-end;gap:14px;flex:none;padding:12px 22px 18px;border-top:1px solid var(--f-line)}.wfoot .said{flex:1;min-width:0;padding:0;color:var(--f-mid);font-size:13px}.wfoot .bad{color:var(--f-red)}.wfoot .hb{flex:0 1 210px;min-height:40px}
+@media(max-width:639px){.dlg.wk{inset:0;transform:none;width:auto;max-width:none;height:auto;max-height:none;border-radius:0;overflow:hidden}.whead{padding:8px 6px 0 16px}.wx{width:44px;height:44px}.wb{padding:0 16px 14px}.wf{grid-template-columns:1fr;gap:4px}.wf>span{padding:0}.wk [aria-pressed],.wk .wpl button,.wk .wis button{min-height:44px;font-size:14px}.wis{max-height:206px}.wk :is(textarea,select,.wq){min-height:44px;font-size:16px}.wk.dlg textarea{min-height:66px}.walso{min-height:44px}.wfoot{padding:10px 16px 14px;flex-wrap:wrap}.wfoot .said:empty{display:none}.wfoot .said{flex:1 0 100%}.wfoot .hb{flex:1;min-height:48px;font-size:15px}}
+@media(max-height:520px){.wb{padding-bottom:8px}.wfoot{padding-block:6px 12px}}
+`;
+
 // The kit's rhythm (ui.js): 13px body, 12px secondary, 11px captions, radius 6, 28px controls, color only for state. A touch screen gets bigger controls.
-// The Start form's rules by position, so no page needs a <style> of its own (style-src 'self'): the Nth choice of a .seg shows the Nth hint,
-// and the Nth agent kind shows the Nth model block. ponytail: 8 positions; a ninth choice or agent kind shows no hint and no model block, raise SLOTS then.
-const SLOTS = [1, 2, 3, 4, 5, 6, 7, 8];
-const NTH = (n) => `:nth-child(${n} of :is(.mk,.mnone))`, AG = (n) => `form.start:has(.seg.agents label:nth-child(${n}) input:checked)`;
-const BY_SLOT = SLOTS.map((n) => `.seg:has(label:nth-child(${n}) input:checked) ~ .seg-hint:nth-child(${n} of .seg-hint){display:block}`
-  + `${AG(n)}:has(input[name=custom][value="1"]:checked) .mcol>.mk${NTH(n)}{display:block}`
-  + `${AG(n)} .mcol>.mnone${NTH(n)}{display:block}`
-  + `${AG(n)} .mcol:has(>.mnone${NTH(n)})>.seg{opacity:.45;pointer-events:none}`).join("");
 export const CSS = `${themed(`:root{${cssVars()};color-scheme:light dark;--bg:light-dark(#fff,#161618);--fg:light-dark(#18181b,#e4e4e7);--muted:light-dark(#71717a,#a1a1aa);--dim:light-dark(#a1a1aa,#71717a);--border:light-dark(#e4e4e7,#2a2a2e);--input:light-dark(#d4d4d8,#3f3f46);--raised:light-dark(#f4f4f5,#27272a);--hover:light-dark(#f4f4f5,#222226);--sel:light-dark(#e4e4e7,#303036);--primary:light-dark(#18181b,#fafafa);--primary-fg:light-dark(#fafafa,#18181b);--you:light-dark(#a16207,#f5c542);--blocked:light-dark(#dc2626,#f87171);--working:light-dark(#b45309,#e5c07b);--done:light-dark(#16a34a,#86d38a);--link:light-dark(#2563eb,#7ab7ff);--surface:light-dark(#fafafa,#1e1e21)}:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}`)}
@@ -130,22 +139,11 @@ input[type=text],input[type=search]{flex:1}textarea{display:block;width:100%;hei
 .chip{padding:3px 8px;border:1px solid transparent;border-radius:6px;background:var(--raised);font-size:11.5px;text-decoration:none}.chip.on{background:var(--sel);border-color:var(--fg)}
-.seg{display:flex;border:1px solid var(--input);border-radius:6px;background:var(--bg);overflow:hidden}.seg label{flex:1;position:relative;text-align:center;padding:6px 10px;cursor:pointer;color:var(--muted);border-bottom:2px solid transparent}.seg input{position:absolute;opacity:0;pointer-events:none}.seg label:has(:checked){background:var(--raised);color:var(--fg);font-weight:600;border-bottom-color:var(--link)}.seg label:has(:focus-visible){outline:1px solid var(--link);outline-offset:-2px}
-.seg-hint{display:none;margin:0;font-size:12px;color:var(--muted)}
-.sect.two{display:grid;grid-template-columns:1fr 1fr;gap:6px 16px}.sect.two>div{display:flex;flex-direction:column;gap:6px;min-width:0}
-.mk,.mnone,.mdraft,.msand{display:none}.mnone,.mdraft,.msand{margin:0;font-size:12px;color:var(--muted)}
-${BY_SLOT}
-.sect.nob{border:0}.said.nop{padding:0}#bl{padding-top:8px}
-form.start:has(input[name=way][value=sandboxed]:checked) :is(.mdraft,.msand){display:block}
-form.start:has(input[name=way][value=sandboxed]:checked):has(.mdraft) .mcol .seg{opacity:.45;pointer-events:none}
-.sect{display:flex;flex-direction:column;gap:6px;flex:none;padding:10px 16px;border-top:1px solid var(--border)}.sect h2{margin:0;font-size:13px;font-weight:500}.sect.line{flex-direction:row;padding:12px 16px}.hint{font-size:12px;color:var(--muted)}
+#bl{padding-top:8px}
+.hint{font-size:12px;color:var(--muted)}
 .shade{position:fixed;inset:0;background:#0008}.shade,.dlg{z-index:4}
 .dlg{position:fixed;left:calc(50% + (env(safe-area-inset-left) - env(safe-area-inset-right)) / 2);top:50%;transform:translate(-50%,-50%);display:flex;flex-direction:column;width:min(720px,calc(100vw - 24px));height:min(680px,calc(100dvh - 24px));max-width:calc(100vw - 24px - env(safe-area-inset-left) - env(safe-area-inset-right));overflow:hidden;border:1px solid var(--border);border-radius:10px;background:var(--surface);box-shadow:0 20px 60px #0008;transition:opacity .15s,translate .15s}
-@starting-style{.dlg{opacity:0;translate:0 8px}}.dlg .list,.dlg .doc{overscroll-behavior:contain}
-.dlg.small{width:min(440px,calc(100vw - 24px));height:auto;max-height:calc(100dvh - 24px);overflow-y:auto}.dlg .bar{position:static;flex:none;padding:8px 12px;background:none}.dlg .bar h1{font-size:14px}.dlg input[type=text],.dlg input[type=search],.dlg textarea{background:var(--bg)}
-.fill{display:flex;flex-direction:column;flex:1;min-height:0}.list{gap:2px;padding:0 8px 8px;overflow-y:auto}.pad2{flex:none;padding:10px 16px}
-.tabr{position:absolute;opacity:0;pointer-events:none}.tabs{display:flex;flex:none;padding:0 16px;border-bottom:1px solid var(--border)}.tabs label{padding:8px 12px;border-bottom:2px solid transparent;color:var(--muted);cursor:pointer}
-#from-issue:checked~.tabs label[for=from-issue],#from-scratch:checked~.tabs label[for=from-scratch]{border-bottom-color:var(--link);color:var(--fg);font-weight:600}.tabr:focus-visible~.tabs{outline:1px solid var(--link)}
-#from-issue:checked~.p-scratch,#from-scratch:checked~.p-issue{display:none}
+@starting-style{.dlg{opacity:0;translate:0 8px}}
+.dlg.small{width:min(440px,calc(100vw - 24px));height:auto;max-height:calc(100dvh - 24px);overflow-y:auto}.dlg .bar{position:static;flex:none;padding:8px 12px;background:none}.dlg .bar h1{font-size:14px}.dlg input[type=text]{background:var(--bg)}
+.tabs{display:flex;flex:none;padding:0 16px;border-bottom:1px solid var(--border)}
 .opt{display:flex;align-items:baseline;gap:8px;min-width:0;cursor:pointer}.opt .hint{flex:1;min-width:0;font-size:12px;color:var(--muted)}.opt b{font-weight:500}
-.list .opt{align-items:center;flex:none;padding:7px 10px;border-radius:6px;text-decoration:none}.list .opt .meta{flex:none}.list .opt:hover{background:var(--hover)}.list .opt:has(:checked){background:var(--sel)}.list .ref{width:auto}
-form.start{display:flex;flex-direction:column;align-items:stretch;gap:0;flex:1;min-height:0}.line{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pad{padding:12px 20px}.pad p{margin:0 0 10px}
+.line{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pad{padding:12px 20px}.pad p{margin:0 0 10px}
 .dlg.small>form{display:block}.confirm{display:flex;flex-direction:column;gap:10px}.confirm p{margin:0}.confirm .hint{flex:none}.confirm .field{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}.confirm .line{margin-top:6px}
@@ -173,8 +171,8 @@ button.you,.btn.you{background:var(--you);color:#161618}button.you:hover,.btn.yo
 @supports (container-type:scroll-state){@container track (max-width:820px){.twork{container-type:scroll-state;overflow:auto}.tpane{overflow:visible}.tabs{position:sticky;top:0;z-index:1;background:var(--bg);transition:translate .2s}@container scroll-state(scrolled:bottom){.tabs{translate:0 -100%}}}}
-@media(max-width:520px){.sect.two{grid-template-columns:1fr}.dlg,.dlg.small{inset:0;transform:none;width:auto;max-width:none;height:auto;max-height:none;border:0;border-radius:0;overflow-y:auto}form.start .fill{flex:none}form.start .list{max-height:45dvh}.list .opt .meta{display:none}.dense>.meta{display:none}.track .dense>.meta{display:block}.row.dense{padding:6px 8px}.t{white-space:normal}.bar{padding:10px var(--s-4)}.opt{flex-wrap:wrap}.opt .hint{flex-basis:100%;padding-left:21px}.pop.grid,.pop.grid.down.r{position:fixed;left:12px;right:12px;top:auto;bottom:12px;width:auto;max-width:none}
-.dlg .bar,.tabs,.track .tabs,.sect,.pad,.pad2,.doc,.rail{padding-inline:var(--s-4)}.tabs{scroll-padding-inline:var(--s-4)}main,.list{padding-inline:var(--s-2)}.tpane>.row{margin-inline:var(--s-2)}.docedit{padding-inline:var(--s-4)}.docedit .dbar{padding-inline:0}.docedit .meta{white-space:normal}.toasts{left:max(var(--s-4),env(safe-area-inset-left));right:max(var(--s-4),env(safe-area-inset-right));width:auto}
+@media(max-width:520px){.dlg,.dlg.small{inset:0;transform:none;width:auto;max-width:none;height:auto;max-height:none;border:0;border-radius:0;overflow-y:auto}.dense>.meta{display:none}.track .dense>.meta{display:block}.row.dense{padding:6px 8px}.t{white-space:normal}.bar{padding:10px var(--s-4)}.opt{flex-wrap:wrap}.opt .hint{flex-basis:100%;padding-left:21px}.pop.grid,.pop.grid.down.r{position:fixed;left:12px;right:12px;top:auto;bottom:12px;width:auto;max-width:none}
+.dlg .bar,.tabs,.track .tabs,.pad,.doc,.rail{padding-inline:var(--s-4)}.tabs{scroll-padding-inline:var(--s-4)}main{padding-inline:var(--s-2)}.tpane>.row{margin-inline:var(--s-2)}.docedit{padding-inline:var(--s-4)}.docedit .dbar{padding-inline:0}.docedit .meta{white-space:normal}.toasts{left:max(var(--s-4),env(safe-area-inset-left));right:max(var(--s-4),env(safe-area-inset-right));width:auto}
 .bar{padding-top:max(10px,env(safe-area-inset-top))}.dlg{padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}.pop.grid,.pop.grid.down.r{left:max(12px,env(safe-area-inset-left));right:max(12px,env(safe-area-inset-right))}}
-@media(max-height:520px){.dlg,.dlg.small{overflow-y:auto}form.start .fill{flex:none}.dlg .list{min-height:88px}form.start .list{max-height:45dvh}form.start{flex:none;min-height:auto}}
+@media(max-height:520px){.dlg.small{overflow-y:auto}}
 .still *{transition:none!important;animation:none!important}
-@media(min-width:521px){.rail .pop.grid{position:fixed;left:auto;right:max(12px,env(safe-area-inset-right));top:auto;bottom:12px;max-width:calc(100vw - 24px)}}@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],input[type=password],textarea{height:36px;font-size:16px}textarea{height:auto}.chip{padding:6px 10px;font-size:13px}.pop.grid button{height:36px;font-size:14px}}${LIST_CSS}`;
+@media(min-width:521px){.rail .pop.grid{position:fixed;left:auto;right:max(12px,env(safe-area-inset-right));top:auto;bottom:12px;max-width:calc(100vw - 24px)}}@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],input[type=password],textarea{height:36px;font-size:16px}textarea{height:auto}.chip{padding:6px 10px;font-size:13px}.pop.grid button{height:36px;font-size:14px}}${LIST_CSS}${START_CSS}`;
 
```

```js task-4-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["docs/surfaces.md","wo answers. Home's window gives each answer a shorter sentence of its own, and then asks \"How much may it decide without you?\".\n\n**Full ","wo answers: Full access and Sandboxed. Home's window splits Full access in two, \"Terminal\" and \"In Forge\" (no terminal window), gives each place a sentence of its own, and then asks how much it may decide.\n\n**Full "],
  ["home/AGENTS.md","on its way; with a title or brief t","on its way. What was typed in Start is kept at each change (`startDrafts` in `logic.js`, one text for each repository and one for each issue and draft; a text never shows in another repository's dialog), so it is there when the dialog opens again, also after a refusal that came when the person had left. A start that ran ends it. When Start closes, the focus goes back to the link that opened it, else to the page's heading (`focusBack` in `main.js`).\n- The Start dialog is drawn from `state.pick` in `main.js`: a control with `data-pick` makes one choice (`startChoose`), and the POST sends `startBody`, never the fields of the form. The server's data never moves a choice that was made: one that is off now stays, shown with its reason, and the button says what to pick. No place is ever chosen instead of one that is off: when the wanted one (the person's last, else `place` of `GET /api/start`, the repository's build-with or the server's default) is off, none is picked. A picked issue always has its plate, also while the list is not read, and one that closed stays picked, marked, until the person taps it: what is sent is what is shown. A picked repository that is gone (404) is forgotten at once, and the dialog asks for another. In the dialog another repository takes the text along, unless it has its own. The repository that is picked in the dialog changes no address. The last place, mode, agent kind and model of each repository are in `localStorage` (`forge.start`), and `startFill` picks them only when they can still be made. A refusal names the question it is about (`field` in the JSON of `POST /start`), and the dialog says it there.\n","- Enter in a t"],
  ["home/AGENTS.md","its agent kinds and models are `Seg` rows (`agent`, `custom`, `model.<kind>`), because ","its agent kind and its model are two native selects, because "],
  ["home/AGENTS.md","ow:hidden`. Under th","ow:hidden`. A kind that is off is a disabled option, and its reason is a line under the selects, because an option can show none. Under th"],
  ["home/AGENTS.md","ent's only (`.msand`). `POST /s","ent's only. `POST /s"],
  ["home/README.md","tart work offers only Full access.\n\n## What","tart work shows Sandboxed as off, with the reason.\n\n## What"],
  ["home/README.md"," a brief. |\n| Track "," a brief. It asks the repository, what to do, where it works (Terminal, In Forge or Sandboxed), how much it may decide, and the agent. |\n| Track "],
  ["home/app/icons.js",".01\\\"/>\",\n  // Forge",".01\\\"/>\",\n  \"x\": \"<path d=\\\"M18 6 6 18\\\"/><path d=\\\"m6 6 12 12\\\"/>\",\n  // Forge"],
  ["home/app/logic.js","ined });\n\n// The Start button's words: it names the issue picked on the issue tab.\nexport const startLabel = (issue) => (issue ? \"Start on #\" + issue : \"Start\");\n\n// What a ","ined });\n\n// What a "],
  ["home/app/logic.js","tart( work| on #\\d+| it with ","tart( work| it with "],
  ["home/app/logic.js","rue } });\n\n// The Start form's pick","rue } });\n","\n// The docume"],
  ["home/app/logic.js","data, and what becomes of a Start form. The walk","data, and whether a Start form stays. The walk"],
  ["home/app/logic.js","ay, closes, unsent, stays }:","ay, closes, stays }:"],
  ["home/app/logic.js"," goes;\n// unsent, the text of a Start is kept for the next time it opens; stays, the"," goes;\n// stays, the"],
  ["home/app/logic.js"," === own, unsent: start && away && !result.ok, stays: sta"," === own, stays: sta"],
  ["home/layout-check.mjs","elector(\".p-issue .list\");\n    if (!list || !visib","elector(\".wis\");\n    if (!list?.children.length || !visib"],
  ["home/layout-check.mjs",".height < 88) out.push",".height < Math.min(88, list.scrollHeight)) out.push"],
  ["home/layout-check.mjs","\") + \"): .p-issue .list\");\n    //","\") + \"): .wis\");\n    //"],
  ["home/layout-check.mjs","ectorAll(\"form.start :is(input,button,textarea)\")) if (visible(e)) {\n      ","ectorAll(\".wk :is(input,button,textarea,select,a)\")) if (visible(e) && !e.disabled) {\n      "],
  ["home/layout-check.mjs","ame(e) + \"[name=\" + e.name + \"] hits \" + ","ame(e) + \" '\" + (e.dataset.pick ?? e.textContent.trim()) + \"' hits \" + "],
  ["home/layout-check.mjs","ctorAll(\".dlg, .dlg .list\")) e.scro","ctorAll(\".wb, .wis\")) e.scro"],
  ["home/layout-check.mjs","w the step (syncStart writes that button's label on each draw). Last: th","w the step. Last: th"],
  ["home/layout-check.mjs","orm.start button.primary'); return","orm.start .wfoot button'); return"],
  ["home/layout-check.mjs","orm.start button.primary')\");\n    ","orm.start .wfoot button')\");\n    "],
  ["home/layout-check.mjs","orm.start button.primary'); b.clic","orm.start .wfoot button'); b.clic"],
  ["home/load.js","s branch. Choose Full access to resume","s branch. Pick Terminal or In Forge to resume"],
  ["home/load.js"," run now. Choose Full access.\" };\n    "," run now. Pick Terminal or In Forge.\" };\n    "],
  ["home/model.js","kind);\n// Start's two questions (do","kind);\n// Where it works, the Start work dialog's three places. The skills ask the same with two answers: Full access (a terminal or Forge) and Sandboxed"," (docs/decisio"],
  ["home/model.js","dboxed.md); build-with: keeps its v","dboxed.md)",". off: why tha"],
  ["home/model.js"," Forge.\";\nexport const MODE_Q = \"How much may it decide without you?\";\nexport const MODES = [[\"ask\", \"Ask\", \"It ask"," Forge.\";\n// It may decide: [mode, label, what happens], in the order drawn (docs/decisions/2026-12-01-decide-together.md).\nexport const MODES = [[\"ask\", \"Ask me\", \"It ask"],
  ["home/model.js","to\", \"Auto\", \"It tak","to\", \"Auto: small choices\", \"It tak"],
  ["home/model.js","lo\", \"Yolo\", \"It als","lo\", \"Yolo: everything\", \"It als"],
  ["home/model.js","\"yolo\"]);\n// The dev-loop file's build-model, when it is a model name; else null.\nexport const buildModel = (text) => setting(text, \"build-model\", MODEL_NAMES);\n// A repos","\"yolo\"]);\n// A repos"],
  ["home/model.js","ck another, or choose Full access.\";\n// The","ck another agent, or another place.\";\n// The"],
  ["home/server.js","r,\n  MODES, WAYS, PLACES, ","r,\n  MODES, PLACES, "],
  ["home/server.js","ickedModel, buildModel, lead, wi","ickedModel, lead, wi"],
  ["home/server.js","oxedLine, WHERE, MODE_Q, pausedBran","oxedLine, pausedBran"],
  ["home/server.js"," v : null);\n    const kinds = kindsNow(), def = kinds.find((a) => a.key === sent.agent) ?? pickAgent(kinds) ?? CLAUDE;\n    const dl = awai"," v : null), dl = awai"],
  ["home/server.js",", script);\n    const muster = !!core.musterOf(null)?.starts, offer = kinds.some((a) => canStartRun({ muster, kind: kindFor(a.key) }));\n    let d",", script);\n    let d"],
  ["home/server.js","s = null;\n    const q = query.get(\"q\") ?? \"\";\n    if (qu","s = null;\n    if (qu"],
  ["home/server.js","es = all ? all.filter((i) => matchQ","es = all ?? null; // all of them: the app searches as the person types","\n    }\n    con"],
  ["home/server.js","    }\n    const text = dl?.text ?? ","    }\n    return { repo, draft, issues, text: dl?.text ?? null, places: await placesOf({ draft, muster: !!core.musterOf(null)?.starts }),\n      agent: sent.agent ?? pickAgent(kindsNow())?.key, how: sent.how, way: wayOf([\"full-access\", \"sandboxed\"].includes(sent.way) ? sent.way : null, dl?.buildWith ?? null)",", mode: modeFo"],
  ["home/server.js","e ?? null), text, places: await placesOf({ draft, muster }) };\n  };\n ","e ?? null) };\n  };\n "],
  ["home/server.js","defaults: which tab, and which model of each kind.\n  const ","defaults: the place, the mode, and the agent kind of each place (on). The place is the wanted one, also when it is off: no other place is chosen for the person.\n  const "],
  ["home/server.js","os };\n    // One agent kind as the ","os };\n    const kindData = (a, on) => { const list = modelsOf(a, v.text); ","return { key: "],
  ["home/server.js","l: m.label, on: m === model })) };\n    };\n    con","l: m.label })) }; };\n    con"],
  ["home/server.js","key === v.def.key) ?? can[0","key === v.agent) ?? can[0"],
  ["home/server.js","= on)); };\n    retur","= on)); }; // a place that cannot start that kind has its own first one\n    retur"],
  ["home/server.js",".meta })), q: v.q, picked: v.picked,\n      fromIssue: v.typed.from ? v.typed.from === \"issue\" : !!v.picked || !!v.issues?.length || !!v.q,\n      kinds: kindsData(v.kinds), places: v.",".meta })),\n      places: v."],
  ["home/server.js","ncludes(v.typed.how) ? v.typed.how ","ncludes(v.how) ? v.how : A.first, modes: MODES, mode: v.mode,","\n      sandNot"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/app.test.js home/start.test.js home/api.test.js home/model.test.js home/load.test.js home/server.test.js home/contract.test.js`

## Task 5
**The button above a phone's keyboard, and the dialog walked in a browser**

**Exists because:** an iPhone's keyboard covers the page and does not make it smaller, so the foot of a full-screen dialog, with Start in it, is under the keyboard while the person types.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/logic.js`, `home/app/main.js`, `home/layout-check.mjs`, `home/page.js`

**Interfaces:** Takes the dialog of Task 4: `.wk` (the dialog), `.wb` (its middle, which scrolls), `.wfoot button` (Start), `.wx` (close), `[data-pick=<name>][value=<value>]`, `.wnote` (a reason), `.wbad` (a refusal at its question). Gives:
- `covered(high, v)` in `home/app/logic.js`: the pixels of the page's foot that a keyboard hides, from `innerHeight` and `window.visualViewport`; 0 while the page is zoomed in.
- `--kb` on `<html>`, set by `main.js` with `style.setProperty` (the CSP forbids a style attribute in HTML, not this); `START_CSS` ends the dialog above it.
- `home/layout-check.mjs`: `seeded.down`, a Set of the places that are off, `seeded.repos`, `seeded.issues(data)`, and a walk of the dialog at 1280 px and at 390 px with a faked keyboard of 336 px. It stands after the walks of the Backlog that `main` has. Those set `seeded.A.up` and put it back.

**Steps, test first:**

1. Notes. Pattern: the walks at the end of `main()` in `home/layout-check.mjs` (`until`, `run`, `press`). New rules there: In Forge while it is off is disabled and shows its reason; that place looks off in both themes (less than half the contrast of one that is on, its reason at least 4.5:1, no change under the pointer); the button reads "Say what to do first", then "Start", then "Pick where it works"; the text box has the focus; with a keyboard the dialog ends above it, and a tap on Start hits it; a refusal stands under its question; the kind that Forge cannot start shows its reason; the typed text is there when the dialog is closed directly after a refusal and opened again, and no place is picked instead of the one that is off; the picked issue has its plate while GitHub does not answer, and one that closes stays, marked, until a tap; closing gives the focus back to the top button, a repo's +, a Backlog row and the phone's round +, or to the heading when that node is gone; a repo's text does not show in another repo's dialog; a repo that is gone is said, and the dialog stays; each control is 44 px high on a phone. Without Chrome the check is skipped and exits 0; `--require` makes that a failure.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-5-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-5-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-5-tests
diff --git a/home/layout-check.mjs b/home/layout-check.mjs
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -36,4 +36,4 @@ const issue = (number, title, labels) => ({ number, title, url: "https://github.
 function build(png, dir) {
-  const st = fakeStream(chatOf(png)), slow = { open: null }, hooks = {}; // slow.open: ends the engine command that a tap walk holds; hooks.onChange: what a watched file's change does
-  const f = fakeCore({ checkCode: async () => "ok", openAgent: (o) => new Promise((r) => { slow.open = () => r({ folder: o.folder }); }), relays: () => [RELAY], stream: st.make, up: () => true, agents: () => [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }],
+  const st = fakeStream(chatOf(png)), slow = { open: null }, hooks = {}, down = new Set(); // down: the places that are off (terminal, forge); slow.open: ends the engine command that a tap walk holds; hooks.onChange: what a watched file's change does
+  const f = fakeCore({ checkCode: async () => "ok", openAgent: (o) => new Promise((r) => { slow.open = () => r({ folder: o.folder }); }), relays: () => [RELAY], stream: st.make, up: (how) => !down.has(how), agents: () => [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }],
     readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); } },
@@ -69,3 +69,3 @@ function build(png, dir) {
   f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 12 }, (_, i) => issue(i + 1, i === 3 || i === 8 ? LONG : "Issue number " + (i + 1), labels[i % 3])) });
-  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mini", url: "https://mini.example" }], watch: ({ onChange }) => { hooks.onChange = onChange; return { sync() {}, stop() {} }; }, every: () => 0, never() {}, pictures: async () => ({ dir }) }), run, slow, hooks, files, A: f.A }; // GET /events opens, and nothing changes while a page is drawn
+  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mini", url: "https://mini.example" }], watch: ({ onChange }) => { hooks.onChange = onChange; return { sync() {}, stop() {} }; }, every: () => 0, never() {}, pictures: async () => ({ dir }) }), run, slow, hooks, files, A: f.A, down, repos: f.core.repos, issues: (data) => { const k = f.core.issuesKey(null, "/r/forge"), was = f.store.get(k); f.store.set(k, { at: Date.now(), data: typeof data === "function" ? data(was.data) : data }); return was.data; } }; // GET /events opens, and nothing changes while a page is drawn
 }
@@ -154,2 +154,3 @@ function inPage(width, label) {
     }
+    if (width < 600) for (const e of document.querySelectorAll(".wk :is(button,a,select,textarea,label,input[type=search])")) if (visible(e) && box(e).height < 43.5) out.push("m: a target of " + Math.round(box(e).height) + " px, under 44: " + name(e) + " '" + (e.dataset.pick ?? e.textContent.trim()) + "'");
     for (const e of document.querySelectorAll(".wb, .wis")) e.scrollTop = 0; // the picture shows the top
@@ -517,2 +518,101 @@ async function main() {
     if (await run("location.pathname !== '/backlog' || !!document.querySelector('.dlg')")) lines.push("walk: Enter pressed the button of a hidden row");
+    // The Start work dialog on a wide screen and on a phone with its keyboard up: what is off says why, the button says what is missing, and it is always on the screen.
+    const say = "document.querySelector('.wfoot button').textContent + (document.querySelector('.wfoot button').disabled ? ' (off)' : '')", field = "document.querySelector('.wk textarea')";
+    const is = async (what, expr, want) => { await until("(" + expr + ") === " + JSON.stringify(want), 3000); const got = await run(expr); if (got !== want) lines.push("start: " + what + ": " + JSON.stringify(got) + ", not " + JSON.stringify(want)); };
+    const place = (key) => "document.querySelector('.wk [data-pick=place][value=" + key + "]')", typeIn = (text) => run("(() => { const t = " + field + "; t.value = " + JSON.stringify(text) + "; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
+    const notes = "[...document.querySelectorAll('.wk .wbad')].map((n) => n.textContent).join()", plate = "[...document.querySelectorAll('.wis [aria-pressed=true]')].map((n) => n.textContent).join()", closed = "!document.querySelector('.wk')";
+    // A place that is off looks off, in the theme that is drawn: its name has less contrast than that of a place that is on, its reason has at least 4.5:1, and the pointer changes nothing.
+    const looks = "(() => { const px = (c) => { const x = new OffscreenCanvas(1, 1).getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3); }, lum = (c) => px(c).map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0), css = (e) => getComputedStyle(e), back = lum(css(document.querySelector('.wk')).backgroundColor), ratio = (e) => { const l = lum(css(e).color); return (Math.max(l, back) + 0.05) / (Math.min(l, back) + 0.05); }; const off = document.querySelector('.wwh :disabled'), on = document.querySelector('.wwh button:not(:disabled):not([aria-pressed=true])'); return [ratio(off.querySelector('b')) < ratio(on.querySelector('b')) / 2, ratio(off.querySelector('small')) >= 4.5, css(off).cursor, css(off).backgroundColor].join(' '); })()";
+    for (const [width, height, keyboard] of [[1280, 800, 0], [390, 844, 336]]) {
+      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 900 });
+      seeded.down.add("forge");
+      await run("localStorage.removeItem('forge.start')"); // the last choices of the walk before
+      await send("Page.navigate", { url: base + "/start?repo=/r/forge" });
+      await is("In Forge when it is off, " + width, place("forge") + "?.disabled + ' ' + " + place("forge") + "?.querySelector('small').textContent", "true muster does not answer on this machine.");
+      const spot = await run("(() => { const b = " + place("forge") + ".getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()");
+      await send("Input.dispatchMouseEvent", { type: "mouseMoved", ...spot });
+      for (const theme of ["light", "dark"]) { await run("document.documentElement.dataset.theme = " + JSON.stringify(theme)); await is("a place that is off looks off, its reason can be read and the pointer changes nothing, " + theme + " " + width, looks, "true true not-allowed rgba(0, 0, 0, 0)"); }
+      await run("delete document.documentElement.dataset.theme");
+      await is("the button of an empty dialog, " + width, say, "Say what to do first (off)");
+      await is("the text box has the focus, " + width, "document.activeElement === " + field, true);
+      await typeIn("Fix the margin");
+      await is("the button with text, " + width, say, "Start");
+      if (keyboard) {
+        const covered = (px) => run("Object.defineProperty(visualViewport, 'height', { configurable: true, get: () => innerHeight - " + px + " }); visualViewport.dispatchEvent(new Event('resize'))"), foot = "Math.round(document.querySelector('.wk').getBoundingClientRect().bottom)";
+        await covered(keyboard);
+        await is("the end of the dialog above a keyboard", foot, height - keyboard);
+        await is("the button above a keyboard", "(() => { const b = document.querySelector('.wfoot button'), r = b.getBoundingClientRect(), x = document.querySelector('.wx').getBoundingClientRect(), t = " + field + ".getBoundingClientRect(); return b.contains(document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2)) && r.bottom <= " + (height - keyboard) + " && x.top >= 0 && t.top >= x.bottom && t.bottom <= r.top; })()", true);
+        await covered(0);
+        await is("the end of the dialog with no keyboard", foot, height);
+      }
+      // The terminal closes after the dialog was read: the refusal is under its question, and nothing that was typed goes, not even when the dialog closes.
+      seeded.down.delete("forge"); seeded.down.add("terminal");
+      await run("document.querySelector('.wfoot button').click()");
+      await is("a refusal at its question, " + width, "document.querySelector('.wk [aria-label=\"Where it works\"] .wbad')?.textContent", "No Herdr window is open on this machine.");
+      await is("the button after it, " + width, say, "Pick where it works (off)");
+      await run("document.querySelector('.wx').click()"); // directly after the refusal, before any other choice
+      await until(closed);
+      await is("the focus when a dialog that no control opened closes, " + width, "document.activeElement.tagName", "H1");
+      await press("n", "n");
+      await is("the text when it opens again directly after a refusal, " + width, field + "?.value", "Fix the margin");
+      await is("no other place is picked for the person, " + width, say, "Pick where it works (off)");
+      await run(place("forge") + ".click()");
+      await is("another place, " + width, say, "Start");
+      await is("the reason of an agent that Forge has not, " + width, "[...document.querySelectorAll('.wk .wnote')].map((n) => n.textContent).join()", "Forge cannot start Codex. Pick another agent or another place.");
+      // The picked issue has its plate while the list is not read, and one that closes stays picked, marked, until the person taps it.
+      const issues = seeded.issues(null);
+      await send("Page.navigate", { url: base + "/start?repo=/r/forge&issue=5" });
+      await is("the plate of an issue while GitHub does not answer, " + width, plate, "#5 ");
+      seeded.issues(issues);
+      seeded.down.clear();
+      await send("Page.navigate", { url: base + "/start?repo=/r/forge&issue=5" });
+      await is("the plate of the picked issue, " + width, plate, "#5 Issue number 5");
+      await run(place("terminal") + ".click()");
+      await is("the button with an issue, " + width, say, "Start");
+      await typeIn("Keep the old route");
+      seeded.issues((list) => list.filter((i) => i.number !== 5)); seeded.down.add("terminal");
+      await run("document.querySelector('.wfoot button').click()");
+      await is("the plate of an issue that closed, " + width, plate, "#5 is not open now");
+      await is("the button then, " + width, say, "Pick an open issue, or remove #5 (off)");
+      await run("document.querySelector('.wis [aria-pressed=true]').click()");
+      await is("the plate after a tap, " + width, plate, "");
+      await run(place("forge") + ".click()");
+      await is("the text alone, " + width, say, "Start");
+      await is("the text after all that, " + width, field + ".value", "Keep the old route");
+      seeded.issues(issues); seeded.down.clear();
+      // Closing gives the focus back to what opened the dialog. A text stays with its own repository.
+      const opens = async (what, path, sel) => {
+        await send("Page.navigate", { url: base + path });
+        await until("!!document.querySelector(" + JSON.stringify(sel) + ")");
+        await run("(window.__from = document.querySelector(" + JSON.stringify(sel) + ")).click()");
+        await is(what + " opens the dialog", "!!" + field, true);
+        await until("!document.querySelector('.wbones')");
+        await press("Escape");
+        await until(closed);
+        await is("the focus after " + what + ", " + width, "document.activeElement === window.__from", true);
+      };
+      const second = "[aria-label='Start work in second-repository']";
+      if (keyboard) await opens("the round +", "/", ".hbar a.round");
+      else for (const [what, path, sel] of [["the top button", "/", ".htop a[data-start]"], ["a Backlog row", "/backlog", ".his a[data-do]"], ["a repo's +", "/", "a.hplus"]]) await opens(what, path, sel);
+      await opens("an idle repo's button", "/", second);
+      await run("window.__from.click()"); await until("!!" + field); await typeIn("For the second");
+      await press("Escape"); await until(closed);
+      await run("document.querySelector(\"[aria-label='Start work in forge']\").click()");
+      await is("another repo's text, " + width, field + "?.value", "");
+      await press("Escape"); await until(closed);
+      await run("window.__from.click()");
+      await is("a repo's own text, " + width, field + "?.value", "For the second");
+      // The repository goes away while its dialog is open, and its button with it: the focus goes to the heading. The next dialog forgets that repository, says so, and stays open.
+      const gone = seeded.repos.splice(1, 1);
+      await seeded.hooks.onChange();
+      await until("!document.querySelector(" + JSON.stringify(second) + ")");
+      await press("Escape"); await until(closed);
+      await is("the focus when what opened the dialog is gone, " + width, "document.activeElement.tagName", "H1");
+      await press("n", "n");
+      await is("a repo that is gone, " + width, notes, "second-repository is not here any more. Pick another repo.");
+      await until("!document.querySelector('.wbones')");
+      await is("no repo is picked, and the dialog stays, " + width, say + " + document.querySelectorAll('.wk [data-pick=repo][aria-pressed=true]').length + " + field + ".value", "Pick a repo first (off)0For the second");
+      seeded.repos.splice(1, 0, ...gone);
+    }
+    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
     // Start work: the button and the line beside it both follow the step. Last: the refresh after it empties the seed.
```

```js task-5-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/app.test.js"," leftPlace, startDra"," leftPlace, covered, startDra"],
  ["home/app.test.js","\"]);\n});\n\ntest(\"main","\"]);\n});\n\ntest(\"covered: how much of the page a keyboard hides; a page that is zoomed in is not covered\", () => {\n  assert.equal(covered(844, { height: 844, offsetTop: 0, scale: 1 }), 0);\n  assert.equal(covered(844, { height: 508, offsetTop: 0, scale: 1 }), 336);\n  assert.equal(covered(844, { height: 508, offsetTop: 100, scale: 1 }), 236); // the browser moved the page up under it\n  assert.equal(covered(844, { height: 422, offsetTop: 0, scale: 2 }), 0);\n  assert.equal(covered(800, { height: 844, offsetTop: 0, scale: 1 }), 0);\n});\n\ntest(\"main"],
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
awk '/^```diff task-5-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | git apply
awk '/^```js task-5-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-start.md | node --input-type=module
```

```diff task-5-code
diff --git a/home/app/logic.js b/home/app/logic.js
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -332,2 +332,5 @@ export const startSaid = ({ lost = false, field = null, toast: { title, text } }
 
+// The height of the page's foot that a phone's keyboard hides. high: innerHeight, which the keyboard does not change. v: window.visualViewport; a page that is zoomed in shows less of it too, and has no keyboard to clear.
+export const covered = (high, v) => (v.scale > 1 ? 0 : Math.max(0, high - v.height - v.offsetTop));
+
 // The heading of the page and the title of its tab. n: how many tracks need the person, when known.
```

```js task-5-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","art work, or a fixed","art work, a control of Start work under 44 px on a phone, or a fixed"],
  ["home/AGENTS.md","ry folder); run it a","ry folder); its walk of Start work, on a wide screen and on a phone with a faked keyboard, fails when a place or an agent that is off does not say why, or a place that is off does not look off, when the picked issue has no plate, when closing does not give the focus back, when the button does not say what is missing or is not above the keyboard, and when a refusal or a close loses the text; run it a"],
  ["home/AGENTS.md"," address. The last p"," address. Its middle scrolls and its foot stays; on a phone it is the whole screen above the keyboard (`covered` in `logic.js`, `--kb`). The last p"],
  ["home/app/main.js"," leftPlace, startKey"," leftPlace, covered, startKey"],
  ["home/app/main.js","art();\n};\nconst pick","art();\n};\n// A phone's keyboard hides the foot of the page: --kb is its height, so the Start dialog ends above it (START_CSS). The CSP forbids a style attribute, not this.\nconst seen = window.visualViewport, keyboard = () => {\n  document.documentElement.style.setProperty(\"--kb\", covered(innerHeight, seen) + \"px\");\n  if (startForm()?.contains(document.activeElement)) document.activeElement.scrollIntoView({ block: \"nearest\" });\n};\nfor (const name of [\"resize\", \"scroll\"]) seen?.addEventListener(name, keyboard);\nconst pick"],
  ["home/page.js","S = `\n.wk{width:min(","S = `\n.wk{top:calc(50% - var(--kb,0px)/2);width:min("],
  ["home/page.js","dvh - 24px);border:0","dvh - 24px - var(--kb,0px));border:0"],
  ["home/page.js","wk{inset:0;transform","wk{inset:0 0 var(--kb,0px);transform"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/app.test.js && node home/layout-check.mjs`

## Not in this plan

- The Track page and the peek panel, in their new look.
- The Floor view and its switch.
- Any change of the engine, and new agent kinds for Forge: Forge starts what `muster relay` can hold today.
- Finding an issue that is not open, or in another repository than the picked one.
