# The Floor: Home as a map of the repositories and the phases, and the small motions of Home

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Goal:** On a wide window Home has a switch "View: List | Floor". The Floor shows the tracks of the list as a map: a line for each repository, a column for each phase, a compact token for each track: its status, its title and one quiet line. The token that is selected, or under the pointer, shows the row's own button. The address holds the choice, the browser remembers it, and a window with no room shows the list until there is room again. Then the small motions: a track that changes its group or its phase goes to its new place, the lamp of a working track glows, and what opens eases in. With reduced motion nothing moves.

**Branch:** `feat/home-floor`, cut from `main` after the new Home lists (`feat/home-screen`), Start work (`feat/home-start`) and the open track (`feat/home-track`) are merged (#866, #872, #875).

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

## How to use the code in this plan

Each task holds its complete code: a patch (a fence named `diff …`), a list of exact replacements where that is shorter, as in files with very long lines (a fence named `js …`), or both. Each task gives the commands that put them in, from the worktree root, and expects this file at `docs/plans/2026-12-22-home-floor.md`.

They were applied in this order to `main` at 6494a49f (the new Home lists #866, Start work #872 and the open track #875 are in it). After each task all of `node --test home/*.test.js` passes (one test is a known `todo`) and `node home/layout-check.mjs --require` exits 0. If one does not apply because `main` moved, make the same change by hand and keep the tests as they are.

## Decisions and learnings followed

- `docs/decisions/2026-12-22-home-redesign.md`, item 3 (Floor) and item 7 (look and motion). The look is the approved mockup's Floor; its measures are in `FLOOR_CSS` (Task 2). Item 3 says that a phone shows a note; the approved mockup dropped the note, and so does this plan: there is no switch and Home is the list. Item 7 names view transitions for a row that changes its group. This plan uses `Element.animate` and measured places instead: a view transition holds the page's drawing and its taps while it runs, and a motion must never delay an action.
- `docs/decisions/2026-12-18-web-home-client-app.md`: Preact with no build step, no library, the server keeps every rule.
- `home/AGENTS.md`: no inline style or script, a typed text is never replaced, only `Icon` and `Markdown` set HTML (so an old icon is a cloned node), one listener for the keys, `#page` stays the same element.
- `home/AGENTS.md`, the rows of `main` today: a merge is the one answer that acts at once, a link to a review stays while its row is open (`button.keep`), a disabled button shows its reason under the pointer. A token has all three from the parts it shares with a row; only a greyed button of a token at rest takes no tap (Task 2).
- `docs/learnings.md`. web-home-client-app-2: draw each new state in the layout check. web-home-client-app-3: ask the page what is there, not the code. web-home-client-app-4: a field keeps its text only when its name stays the same, so the open part of a token has the row's `data-row`. home-state-map: what the code can remember belongs in the state of the walk. home-activity: the buckets of the strip shift with the clock, so a lower newest bar is a new bucket.

## What the Floor draws

| Thing | On the Floor |
|---|---|
| A track that works, wraps up, needs the person or is stuck | A token of three lines in the column of its phase: the row's icon and words with the plan count, the title in two lines at most, and one quiet line: what the agent does, or "Merge #848" and "Review #212" for what is asked. No strip, no time. Yellow or red valve behind it when nothing goes on until the person acts; green dashes beside it while an agent works |
| The button and the chevron of a token | In its first line, in place of the plan count, on the token that is selected, open, under the pointer or has the keyboard's focus. So Enter, a pointer and Tab find them, and no token is higher for it. At rest they take no tap, and hover shows them only on a machine with no touch: a finger on a token opens the track, whose peek has the same button, and never presses one that nobody saw |
| A track that waits for Release now | The one token with its button drawn, below its text, as in the mockup |
| An idle track | A token in its phase too, with no valve and no dashes: the list has it, so the Floor has it |
| A track whose phase is not known | In Design, with the words "no phase" |
| A track that is done this week | No token, as in Home's list. The Live heading has the count, "4 this week" |
| A repository where nobody works | A thin line with "Nobody is working", and the words "Start work" on it |
| A column with no track | A thin line with a ring; its heading is muted when no repository has a track there |
| No track at all | The empty state of the list, word for word, with the switch beside the title |
| "Needs you" | No strip above the map: the rail and each line have the counts. An address with `needs=1` draws only what needs the person, and the top says so with "Show all tracks" |
| The repository | At the head of its line: icon, name as a heading (it breaks at a hyphen or ends in an ellipsis, with the whole name as its tooltip), the + that starts work there, always drawn, and the counts |

**The width.** The Floor has room when `window - 56 (narrow rail) - 410 (open peek) >= 1280`: from 1336 px, and from 1746 px with the peek. A column is then (1280 - 172) / 6 = 184.7 px. The rail shows its words from 1512 px, and from 1922 px with the peek.

## The rules of the layout check

| Rule | |
|---|---|
| a to s and the walks of the list, of Start work and of the peek | Kept. a, b, d, i and n run on the Floor too |
| d: the open part ends at the foot of its row | Changed: at the foot of the nearest `[data-row]`, as the open part of a token is a panel under its line |
| i: the links to the other machines are drawn | Kept. The Floor's narrow rail has no room for them, so they stand under the map, as between 640 and 899 px |
| New, t | A token is in the column of its heading, over no other token, and its valve is free |
| New, u | A tap on the middle of each control of each row, token and repository head hits that control |
| New, v | Each repository has its Start work at its name, or the reason why it is off |
| New, the height | The mockup's own eleven tracks in five repositories take at most 851 px (the mockup's 740 px and 15%), and a window of 1650 x 900 shows them with no scroll |
| New, walk "floor" | The switch, the Floor and the Group switch at 12 pairs of width and peek; each column at least 184 px, where a scroll bar that takes room counts for all six; the same tracks in both views; the empty states; the keys; Enter, a pointer and a finger on a token; one Back after the first switch; the selected row through the switch when nobody selected one; a typed text, its focus and its caret through the switch and a resize |
| New, walk "motion" | A transform ran with motion allowed, none with reduced motion, the same end in both and after a reload; nothing on the first draw; only transform and opacity, under 250 ms; nothing left over |
| Dropped | None |

## Task 1
**The rules of the Floor: the address, the width, the columns, the keys, and their walk**

**Exists because:** the address, the window and the browser together decide what is drawn. One pure rule that the app and the walk both call is what keeps a choice from being lost.

**Model:** opus. The state walk has to stay small enough to finish and still see each defect

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/logic.js`, `home/states.js`, `home/states.test.js`

**Interfaces:** Takes nothing. Gives, all in `home/app/logic.js`:
- `placeOf(route)` has `shape: "list" | "floor"` only when the address has `view=list` or `view=floor`. (`view` in a place is already home, backlog or done.) `placeHref`, `toView` and the other steps carry it.
- `toShape(at)`: the place with the other one of the two.
- `named(route, saved)`: a route of Home whose address names no view gets `saved`; any other route comes back as the same object.
- `FLOOR = 1280` and `drawnOf(at, width)` → `{ offered, floor, fixed, group }`: the switch is there; the Floor is drawn; there is no Group switch; the grouping to draw.
- `WIDTHS`, `widthAt(fits)` and `shownAt(route, under, fits)` → `{ at, width, ...drawnOf }`: what is drawn for an address in a window; `fits(px)` says whether the window is that wide. `main.js` and the walk both call it.
- `swapped(floor, next)`: this draw puts List and Floor in each other's place. `leftAs(route, to)`: the address that a switch leaves, with the view that it drew.
- `columnOf(row)` → 0..5 and `floorOf(groups)` → the groups of `screenOf` by repository, each with `columns`: six lists of rows.
- `homeKey(key, rows, cur, opts)`: a row can have `line` and `column`; then h, l, ArrowLeft and ArrowRight pick a row, and with no selected row the first one. f gives `{ act: "view" }`.
- `home/states.js`: `WHERE` and `WHERE_STEPS` with the new values and steps.

**Steps, test first:**

1. Notes. Pattern: table 3 of `home/states.js` with its walk in `home/states.test.js`, and `toPeek` and `frameOf` in `logic.js`. The two walks of the table are there because one with every value would pass 30000 states: the first has the views, the theme and the narrow windows, the second has the Floor, the peek, the selection and a text. The second starts with no row selected, as a new browser does. Nothing on the screen changes yet: main.js gives no width.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-1-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
```

```diff task-1-tests
diff --git a/home/app.test.js b/home/app.test.js
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -123,2 +123,7 @@ test("homeKey: moves, acts, and keys that are not Home's", () => {
   for (const key of ["j", "k", "ArrowDown"]) assert.deepEqual(homeKey(key, rows, ""), { cur: "a" }, key); // the open track has no row here: no row is passed over
+  // f is List or Floor. On the Floor h and l go to the nearest row to that side, first in the same line; in the list they are not Home's.
+  assert.deepEqual([homeKey("f", [], null), homeKey("f", rows, "a", { held: true }), homeKey("h", rows, "a"), homeKey("ArrowRight", rows, "a")], [{ act: "view" }, {}, null, null]);
+  const floor = [["a", 0, 0], ["b", 0, 4], ["c", 1, 2], ["d", 1, 2], ["e", 2, 1]].map(([key, line, column]) => ({ key, lane: "flight", line, column })), side = (key, cur, o) => homeKey(key, floor, cur, o)?.cur ?? null;
+  assert.deepEqual([side("l", "a"), side("ArrowRight", "a"), side("h", "b"), side("h", "d"), side("l", "d"), side("l", "e"), side("l", "b"), side("h", "a"), side("j", "b"), side("k", "e"), side("h", "")], ["b", "b", "a", "e", "b", "c", null, null, "c", "d", "a"]);
+  assert.deepEqual([homeKey("l", floor, "b"), homeKey("ArrowLeft", floor, "b", { reading: true }), homeKey("h", floor, "b", { reading: true, held: true })], [{}, null, { cur: "a" }]);
   for (const key of ["Enter", "o"]) for (const cur of [null, "missing"]) assert.equal(homeKey(key, [{ key: "a", lane: "needs" }], cur), null);
diff --git a/home/states.js b/home/states.js
--- a/home/states.js
+++ b/home/states.js
@@ -151,10 +151,17 @@ export const TAP_STEPS = [
 // page: a list, or what covers it (Start work is a dialog over it, a track is a page of its own). view, repo (null: all repositories), group and needs are the address's. width and theme are the window's: they change no list.
-export const WHERE = { page: ["list", "start", "track"], view: ["home", "backlog", "done"], repo: [null, "/r/a", "/r/b"], group: ["repo", "status"], needs: [false, true], width: ["full", "icons", "phone"], theme: ["light", "dark"] };
-// [step, what it can change, the rule]. Whatever else changes is a fault.
+// shape: List or Floor as the address says it (null: it names none). offered: the Floor has room, so its switch is there. drawn: what Home draws. peek: a track is open beside it. width: the window in px: the Floor has room also with a peek, only without one, never; the narrow rail; a phone.
+export const WHERE = { page: ["list", "start", "track"], view: ["home", "backlog", "done"], repo: [null, "/r/a", "/r/b"], group: ["repo", "status"], needs: [false, true], shape: [null, "list", "floor"], drawn: ["list", "floor"], offered: [true, false], peek: [false, true], width: [2200, 1650, 1280, 820, 390], theme: ["light", "dark"] };
+// [step, what it can change, the rule]. Whatever else changes is a fault. sel stands beside the table: the selected row, the first one drawn while the person selected none. An address that names no view can take the chosen one (shape) at any step that goes somewhere.
 export const WHERE_STEPS = [
-  ["pick a view", ["view", "needs"], "The filter and the grouping stay. Only Home has \"only what needs me\", so it goes off."],
-  ["pick a repository", ["repo"], "On each view, and it stays when the view changes."],
+  ["pick a view", ["view", "needs", "offered", "drawn", "peek", "sel"], "The filter, the grouping and List or Floor stay. Only Home has \"only what needs me\", so it goes off."],
+  ["pick a repository", ["repo", "sel"], "On each view, and it stays when the view changes."],
   ["switch the grouping", ["group"], "Repo or Status."],
-  ["switch what needs me", ["view", "needs"], "From Backlog or Done it goes to Home with it on."],
-  ["resize", ["width"], "The same list in another layout."],
+  ["switch what needs me", ["view", "needs", "offered", "drawn", "sel"], "From Backlog or Done it goes to Home with it on."],
+  ["switch List or Floor", ["shape", "drawn"], "Only where the switch is drawn. The same tracks, the same selected row, the same typed text. This browser remembers it."],
+  ["switch List or Floor and go Back", ["shape"], "One Back leads to the view that was drawn before, also from an address that named none."],
+  ["another tab switches", [], "This page's address names its own view."],
+  ["select a row", ["sel"], "The keys or a click."],
+  ["open or close the peek", ["peek", "offered", "drawn"], "The Floor gives way to the list while the peek takes its room, and is there again after it."],
+  ["type in an open row", ["typed"], "The text is the row's, in the list and on the Floor."],
+  ["resize", ["width", "offered", "drawn"], "The same list in another layout. A Floor that has no room is the list; its choice stays in the address."],
   ["flip the theme", ["theme"], "Kept for the browser, not in the address."],
diff --git a/home/states.test.js b/home/states.test.js
--- a/home/states.test.js
+++ b/home/states.test.js
@@ -7,3 +7,3 @@ import { TONES } from "./design.js";
 import { tapsOf, typedOf, nameOf as formName, sentOf, savedMap } from "./app/taps.js";
-import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay, startKey, startDrafts, startFill, startChoose, startSays, startBody, startSaid, homeKey, tabEmpty, PEEK_MIN, openOf, frameOf, toPeek, toTab, toFull, toClosed, toggled, selectedOf, trackScreen, chatShown, streamOf } from "./app/logic.js";
+import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, listRoute, underOf, themeOf, screenOf, countOf, titleOf, headOf, needsMe, needsSay, startKey, startDrafts, startFill, startChoose, startSays, startBody, startSaid, homeKey, tabEmpty, toShape, named, leftAs, drawnOf, shownAt, swapped, widthAt, floorOf, PEEK_MIN, openOf, frameOf, toPeek, toTab, toFull, toClosed, toggled, selectedOf, trackScreen, chatShown, streamOf } from "./app/logic.js";
 import { createApp } from "./server.js";
@@ -86,3 +86,3 @@ test("what a row says is true: over with an open pull request, idle for a day, w
 // post gives what is wrong, or null. liveness: { name, by, from, to }: from each state with from, the actions named in by must be able to reach one with to.
-function walk({ init, view, actions, invariants, liveness }) {
+function walk({ init, view, actions, invariants, liveness, until = null }) { // until: the fault that is looked for: the search ends when it is found
   const first = view(init()), nodes = new Map([[JSON.stringify(first), { view: first, steps: [], next: [] }]]), edges = [], fails = [];
@@ -90,2 +90,3 @@ function walk({ init, view, actions, invariants, liveness }) {
   for (const node of nodes.values()) { // the Map grows while it is read
+    if (until && fails.some((f) => f.name === until)) return { nodes, edges, fails };
     for (const i of invariants) if (!i.holds(node.view)) fail(i.name, node.steps, "does not hold");
@@ -266,9 +267,24 @@ test("a tap: the walk sees a defect: a tap that turns off only its own form, so
 // --- Table 3: where the person is ---
-// The world is what main.js keeps: the address, the last list (sessionStorage), the saved theme (localStorage) and the window. Each step calls the functions that main.js and the components call; a reload makes the world again from what a browser keeps.
-const place3 = () => ({ href: "/", under: "/", saved: null, width: "full" });
-const visit = (w, href) => { w.href = href; w.under = underOf(routeOf(href), w.under); };
+// The world is what main.js keeps: the address, the last list and the selected row (sessionStorage), the saved theme and the last chosen view (localStorage), the texts (disk) and the window. Each step calls the functions that main.js and the components call; a reload makes the world again from what a browser keeps.
+// cur: null until the person selects a row: then the first one that is drawn is the selected one, and that is another one on the Floor than in the list.
+const place3 = (width = 1280, logic = {}, cur = "a1") => ({ shownAt, swapped, named, leftAs, ...logic, href: "/", under: "/", saved: null, shape: null, cur, disk: new Map(), width });
+const visit = (w, href) => draws3(w, () => { w.href = hrefOf(w.named(routeOf(href), w.shape)); w.under = underOf(routeOf(w.href), w.under); });
 const at3 = (w) => placeOf(listRoute(w.under));
-const view3 = (w) => ({ page: { start: "start", track: "track" }[routeOf(w.href).page] ?? "list", ...at3(w), width: w.width, theme: themeOf(w.saved, false) });
+// Three tracks: two of /r/a, one with no phase yet, and an idle one of /r/b.
+const row3 = (key, root, group, at) => ({ key, href: hrefOf({ page: "track", params: { repo: root, path: "/w/" + key } }), t: { repo: { root, label: root.at(-1) }, status: { group, sub: group === "needs" ? "answer" : null }, phase: at === null ? null : { at, word: "x" } } });
+const HOME3 = { loaded: true, countKnown: true, repos: ["/r/a", "/r/b"].map((root) => ({ root, label: root.at(-1), icon: "box" })), warns: [], lanes: [{ key: "needs", rows: [row3("a1", "/r/a", "needs", 2)] }, { key: "flight", rows: [row3("a2", "/r/a", "work", null), row3("b1", "/r/b", "idle", 5)] }, { key: "done", rows: [] }] };
+// The rows that Home draws at a place, top to bottom, as the list and as the Floor (Lists in views.js makes the same calls).
+const keys3 = (at, floor) => { const s = screenOf(at, { home: HOME3 }), all = !s.groups ? [] : floor ? floorOf(s.groups).flatMap((g) => g.columns.flat()) : s.groups.flatMap((g) => g.rows); return all.map((r) => r.key); };
+const shown3 = (w, href = w.href) => w.shownAt(routeOf(href), w.under, (px) => w.width >= px); // main.js asks the same function at each draw, with the browser's media queries
+const list3 = (w) => { const d = shown3(w), { at } = d; return { at, d, keys: at.view === "home" ? keys3({ ...at, group: d.group }, d.floor) : [] }; };
+const sel3 = (w) => { const { keys } = list3(w), key = selectedOf(keys.map((k) => ({ key: k, path: "/w/" + k })), listRoute(w.under), w.cur); return key === null ? keys[0] ?? null : keys.includes(key) ? key : null; };
+// A draw, as update in main.js makes it: when List and Floor take each other's place, the row that was drawn as selected is stored first.
+const draws3 = (w, change) => { const { floor } = shown3(w), sel = sel3(w); change(); if (w.swapped(floor, shown3(w))) w.cur = sel ?? w.cur; };
+const form3 = () => { const text = { name: "text", type: "text", value: "" }, form = { closest: (s) => (s === "[data-row]" ? { dataset: { row: "a1" } } : form), getAttribute: () => "/reply", querySelectorAll: (s) => (s === "input[type=hidden]" ? [{ name: "card", value: "c" }] : [text]) }; text.closest = () => form; return { text, form }; };
+const typed3 = (w, f) => typedOf({ querySelectorAll: () => [f.form] }, savedMap("k", () => ({ getItem: (k) => w.disk.get(k) ?? null, setItem: (k, v) => w.disk.set(k, v) })));
+const view3 = (w) => { const { at, d, keys } = list3(w), { view, repo, group, needs, shape = null, peek } = at, f = form3(); typed3(w, f).draw();
+  return { page: { start: "start", track: "track" }[routeOf(w.href).page] ?? "list", view, repo, group, needs, shape, peek: peek !== undefined, width: w.width, theme: themeOf(w.saved, false), offered: d.offered, drawn: d.floor ? "floor" : "list",
+    chosen: w.shape, sel: sel3(w), typed: f.text.value, cur: w.cur, open: peek ?? null, same: view !== "home" || same(keys3(at, true).sort(), [...keys].sort()), needsAll: view !== "home" || !needs || keys.every((k) => k === "a1") }; };
 const onList = (v) => v.page === "list", moves = (f) => (w, p) => visit(w, placeHref(f(at3(w), p)));
-const only = (name) => (a, b) => { const can = WHERE_STEPS.find(([n]) => n === name)[1], bad = Object.keys(a).filter((k) => a[k] !== b[k] && !can.includes(k)); return bad.length ? "it changed " + bad : null; };
+const only = (name, also = []) => (a, b) => { const can = WHERE_STEPS.find(([n]) => n === name)[1], free = ["chosen", "cur", "open", ...also, ...(a.shape === null ? ["shape", "drawn"] : [])], bad = Object.keys(a).filter((k) => a[k] !== b[k] && !can.includes(k) && !free.includes(k)); return bad.length ? "it changed " + bad : null; };
 const STEPS3 = [
@@ -278,3 +294,9 @@ const STEPS3 = [
   { name: "switch what needs me", params: [0], can: onList, apply: moves(toNeeds), wants: (a, b) => b.view === "home" && b.needs !== a.needs },
-  { name: "resize", params: WHERE.width, apply: (w, p) => { w.width = p; }, wants: (a, b, p) => b.width === p },
+  { name: "switch List or Floor", params: [0], can: (v) => onList(v) && v.offered, apply: (w) => { visit(w, placeHref(toShape(at3(w)))); w.shape = at3(w).shape; }, wants: (a, b) => b.drawn !== a.drawn },
+  { name: "switch List or Floor and go Back", params: [0], can: (v) => onList(v) && v.offered, apply: (w) => { const to = routeOf(placeHref(toShape(at3(w)))), left = hrefOf(w.leftAs(routeOf(w.href), to)); visit(w, hrefOf(to)); w.shape = at3(w).shape; visit(w, left); }, wants: (a, b) => b.drawn === a.drawn },
+  { name: "another tab switches", params: ["list", "floor"], apply: (w, p) => { w.shape = p; }, wants: (a, b, p) => b.chosen === p },
+  { name: "select a row", params: ["a1", "b1"], can: (v) => onList(v) && v.view === "home" && !v.needs && v.repo === null && !v.peek, apply: (w, p) => { w.cur = p; }, wants: (a, b, p) => b.sel === p },
+  { name: "open or close the peek", params: [0], can: (v) => onList(v) && v.view === "home" && (v.peek || v.sel !== null), apply: (w) => { const shut = at3(w).peek?.slice(3); visit(w, hrefOf(toggled(routeOf(w.href), "/w/" + sel3(w)))); if (list3(w).keys.includes(shut)) w.cur = shut; }, wants: (a, b) => b.peek !== a.peek && (a.sel === null || b.sel === a.sel), free: ["sel"] }, // the row of a track that was closed is the selected one (main.js)
+  { name: "type in an open row", params: [0], can: (v) => onList(v) && v.sel === "a1", apply: (w) => { const f = form3(); f.text.value = "text"; typed3(w, f).note(f.text); }, wants: (a, b) => b.typed === "text" },
+  { name: "resize", params: WHERE.width, apply: (w, p) => draws3(w, () => { w.width = p; }), wants: (a, b, p) => b.width === p },
   { name: "flip the theme", params: [0], apply: (w) => { w.saved = themeOf(w.saved, false) === "dark" ? "light" : "dark"; }, wants: (a, b) => b.theme !== a.theme },
@@ -283,4 +305,4 @@ const STEPS3 = [
   { name: "come back", params: [0], can: (v) => !onList(v), apply: (w) => visit(w, hrefOf(listRoute(w.under))), wants: (a, b) => b.page === "list" },
-  { name: "reload", params: [0], apply: (w) => { const { href, under, saved, width } = JSON.parse(JSON.stringify(w)); Object.assign(w, { href, saved, width, under: underOf(routeOf(href), under) }); }, wants: () => true },
-].map((s) => ({ ...s, post: (a, b, p) => only(s.name)(a, b) ?? (s.wants(a, b, p) ? null : "it did not do it") }));
+  { name: "reload", params: [0], apply: (w) => { const under = hrefOf(w.named(listRoute(w.under), w.shape)); w.under = under; w.href = hrefOf(w.named(routeOf(w.href), w.shape)); w.under = underOf(routeOf(w.href), w.under); }, wants: (a, b) => a.cur === null || b.sel === a.sel, free: ["sel"] }, // a new page: with no row selected it selects the first one it draws,
+].map((s) => ({ ...s, post: (a, b, p) => only(s.name, s.free)(a, b) ?? (s.wants(a, b, p) ? null : "it did not do it") }));
 const INVARIANTS3 = [
@@ -288,13 +310,22 @@ const INVARIANTS3 = [
   { name: "only Home shows only what needs me", holds: (v) => !v.needs || v.view === "home" },
-  { name: "the address of a list gives the same place", holds: ({ view, repo, group, needs }) => same(placeOf(routeOf(placeHref({ view, repo, group, needs }))), { view, repo, group, needs }) },
+  { name: "the address of a list gives the same place", holds: ({ view, repo, group, needs, shape }) => { const at = { view, repo, group, needs, ...(shape ? { shape } : {}) }; return same(placeOf(routeOf(placeHref(at))), at); } },
+  { name: "the list and the Floor show the same tracks", holds: (v) => v.same },
+  { name: "with only what needs me on, no other track is drawn", holds: (v) => v.needsAll },
+  { name: "a Floor that is not offered is not drawn, and one that is offered and chosen is", holds: (v) => (v.drawn === "floor") === (v.offered && v.shape === "floor") },
+  { name: "each column of a drawn Floor has room", holds: (v) => v.drawn === "list" || v.width - 56 - (v.peek ? 410 : 0) >= 1280 },
 ];
 const LIVE3 = WHERE.view.map((v) => ({ name: `${v} can be reached with every repository`, by: STEPS3.map((s) => s.name), from: () => true, to: (x) => x.page === "list" && x.view === v && x.repo === null }));
-const seen3 = walk({ init: place3, view: view3, actions: STEPS3, invariants: INVARIANTS3, liveness: LIVE3 });
+// Two walks, as each value beside each other one would be too many states: every view with the theme and the narrow windows; and Home with List or Floor, the peek, the selection and a typed text.
+const steps3 = (part, steps = STEPS3) => steps.filter((s) => part[s.name]?.length !== 0).map((s) => ({ ...s, params: part[s.name] ?? s.params }));
+const VIEWS3 = { "switch List or Floor": [], "switch List or Floor and go Back": [], "another tab switches": [], "select a row": [], "open or close the peek": [], "type in an open row": [], resize: [1280, 820, 390] }, FLOOR3 = { "pick a view": ["home", "backlog"], "flip the theme": [], "open a track": [], "pick a repository": [null, "/r/b"], resize: [2200, 1650, 1280, 390] };
+const walkF = (logic, live = [{ name: "a Floor that was chosen can always be drawn again", by: ["pick a view", "come back", "resize", "open or close the peek"], from: (v) => v.shape === "floor", to: (v) => v.drawn === "floor" }], steps, until) => walk({ init: () => place3(1650, logic, null), view: view3, actions: steps3(FLOOR3, steps), invariants: INVARIANTS3, liveness: live, until });
+const seen3 = walk({ init: () => place3(), view: view3, actions: steps3(VIEWS3), invariants: INVARIANTS3, liveness: LIVE3 }), seenF = walkF();
 
-test("where: no step breaks its rule, and the filter and the grouping survive each other step", () => assert.deepEqual(seen3.fails, []));
+test("where: no step breaks its rule, and the filter, the grouping and List or Floor survive each other step", () => assert.deepEqual([...seen3.fails, ...seenF.fails].slice(0, 5), []));
 
 test("where: the walk makes each step of the table and no other, and reaches each value", (t) => {
-  t.diagnostic(`${seen3.nodes.size} states, ${seen3.edges.length} steps`);
-  assert.deepEqual([...new Set(seen3.edges.map((e) => e.action))].sort(), WHERE_STEPS.map(([n]) => n).sort());
-  for (const [k, list] of Object.entries(WHERE)) assert.deepEqual(list.filter((x) => ![...seen3.nodes.values()].some((n) => n.view[k] === x)), [], k);
+  const all = [seen3, seenF];
+  t.diagnostic(all.map((s) => `${s.nodes.size} states, ${s.edges.length} steps`).join("; "));
+  assert.deepEqual([...new Set(all.flatMap((s) => s.edges.map((e) => e.action)))].sort(), WHERE_STEPS.map(([n]) => n).sort());
+  for (const [k, list] of Object.entries(WHERE)) assert.deepEqual(list.filter((x) => !all.some((s) => [...s.nodes.values()].some((n) => n.view[k] === x))), [], k);
   assert.equal(seen3.nodes.size, 3 * (2 + 1 + 1) * 3 * 2 * 3 * 2); // page, view with needs, repo, group, width, theme: every combination
@@ -304,3 +335,38 @@ test("where: the walk sees a defect: a view that forgets the filter", () => {
   const broken = STEPS3.map((s) => (s.name === "pick a view" ? { ...s, apply: moves((at, v) => ({ ...toView(at, v), repo: null })) } : s));
-  assert.ok(walk({ init: place3, view: view3, actions: broken, invariants: INVARIANTS3, liveness: [] }).fails.some((f) => f.name === "postcondition: pick a view" && f.why === "it changed repo"));
+  assert.ok(walk({ init: () => place3(), view: view3, actions: steps3(VIEWS3, broken), invariants: INVARIANTS3, liveness: [] }).fails.some((f) => f.name === "postcondition: pick a view" && f.why === "it changed repo"));
+});
+
+test("where: the walk sees a defect: a Floor with no room beside the peek, one that is dropped with its room, a choice that a resize forgets, an address that names no view, a Back that leads to the new view, and a view that goes with the filter", () => {
+  const fails = (name, logic, steps) => assert.ok(walkF(logic, [], steps, name).fails.some((f) => f.name === name), name);
+  const drawn = (f) => ({ shownAt(...asked) { const s = shownAt(...asked); return { ...s, ...f.call(this, s) }; } });
+  fails("each column of a drawn Floor has room", drawn((s) => drawnOf({ ...s.at, peek: undefined }, s.width)));
+  fails("a Floor that is not offered is not drawn, and one that is offered and chosen is", drawn((s) => ({ floor: s.at.shape === "floor" })));
+  fails("a Floor that is not offered is not drawn, and one that is offered and chosen is", drawn(function (s) { this.gone ||= !s.offered; return { floor: s.floor && !this.gone }; })); // the choice is forgotten where there was no room
+  fails("postcondition: another tab switches", drawn(function (s) { return drawnOf({ ...s.at, shape: this.shape ?? s.at.shape }, s.width); }));
+  fails("postcondition: switch List or Floor and go Back", { leftAs: (route) => route });
+  for (const name of ["switch List or Floor", "resize"]) fails("postcondition: " + name, { swapped: () => false }); // the drawn default is not stored, so another row is the selected one
+  fails("postcondition: pick a repository", {}, STEPS3.map((s) => (s.name === "pick a repository" ? { ...s, apply: moves(({ shape, ...at }, p) => toRepo({ ...at, shape: "list" }, p)) } : s)));
+});
+
+test("drawnOf: the Floor has room from 1336 px of window, and from 1746 px beside the peek; a list that stands in its place is by repository", () => {
+  const at = { view: "home", repo: null, group: "status", needs: false, shape: "floor" }, of = (width, over) => { const d = drawnOf({ ...at, ...over }, width); return [d.offered, d.floor, d.fixed, d.group]; }, peek = { peek: "/w/a" };
+  assert.deepEqual([of(1335), of(1336), of(1745, peek), of(1746, peek), of(1099, peek)], [[false, false, false, "status"], [true, true, true, "repo"], [false, false, true, "repo"], [true, true, true, "repo"], [false, false, false, "status"]]);
+  assert.deepEqual([of(2200, { shape: "list" }), of(2200, { view: "backlog" })], [[true, false, false, "status"], [false, false, false, "status"]]);
+});
+
+test("shownAt: a resize changes only what is drawn: a Floor that lost its room is there again with it, and the address keeps the choice", () => {
+  const route = routeOf("/?view=floor"), of = (px, r = route, under = "/") => { const s = shownAt(r, under, (min) => px >= min); return [s.width, s.floor, s.at.shape]; };
+  assert.deepEqual([1650, 1336, 1335, 1280, 390, 1650, 2200].map((px) => of(px)), [[1336, true, "floor"], [1336, true, "floor"], [1100, false, "floor"], [1100, false, "floor"], [0, false, "floor"], [1336, true, "floor"], [1746, true, "floor"]]);
+  assert.deepEqual([of(1650, routeOf("/start?repo=/r/a"), "/?view=floor"), of(1650, routeOf("/?view=floor&peek=/w/a"))], [[1336, true, "floor"], [1336, false, "floor"]]); // a dialog lies over the list it was opened from
+  assert.deepEqual([99, 1100, 1745, 1746].map((px) => widthAt((min) => px >= min)), [0, 1100, 1336, 1746]);
+});
+
+test("leftAs: the address that a switch leaves names the view that it drew, so Back leads to it whatever this browser chose last", () => {
+  assert.deepEqual([["/", "/?view=floor"], ["/?repo=/r/a&view=floor", "/?repo=/r/a&view=list"]].map(([a, b]) => hrefOf(leftAs(routeOf(a), routeOf(b)))), ["/?view=list", "/?repo=%2Fr%2Fa&view=floor"]);
+});
+
+test("named: an address that names no view takes the one chosen last, and one that names it is left alone", () => {
+  const of = (href, saved) => hrefOf(named(routeOf(href), saved));
+  assert.deepEqual([of("/", null), of("/?needs=1", "floor"), of("/?view=list", "floor"), of("/?view=x", "list"), of("/backlog", "floor"), of("/", "x")], ["/", "/?needs=1&view=floor", "/?view=list", "/?view=list", "/backlog", "/"]);
+  assert.equal(named(null, "floor"), null);
 });
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```js task-1-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```js task-1-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","text field. A text f","text field. On the Floor they go line by line, column by column, and h, l and the arrows to the sides go to the nearest row on that side, first in the same line; f is the switch List or Floor where it is drawn. A text f"],
  ["home/AGENTS.md","up=status` and `needs=1`; the the","up=status`, `needs=1` and `view=list|floor`; the the"],
  ["home/AGENTS.md",".theme\"]`). A row's ",".theme\"]`). An address that names no `view` takes the one this browser chose last (`named` in `logic.js`), so an address of Home always says what is drawn. `drawnOf` in `logic.js` is the one rule of what Home draws at a width (`shownAt` asks it for an address and a window: `main.js` at each draw, and the walk of `states.test.js`): the Floor has room when 1280 px are free beside the narrow rail (56 px) and an open peek (410 px), so from a window of 1336 px, and of 1746 px with a peek; its six columns then have about 185 px each. Without that room Home is the list and the address keeps the choice. The Floor has the list's own groups by repository (`screenOf`), each split into six columns by `columnOf` (`floorOf`): the same tracks, the same counts. A track whose phase is not known stands in the first column. When List and Floor take each other's place (`swapped`), the row that was drawn as selected is stored first, so it stays the selected one. The address that the switch leaves names the view that it drew (`leftAs`), so one Back leads to it. A row's "],
  ["home/AGENTS.md","t needs me, the widt","t needs me, List or Floor, whether the Floor has room, the widt"],
  ["home/app/logic.js","t\", \"toast\", \"peek\",","t\", \"toast\", \"view\", \"peek\","],
  ["home/app/logic.js","t Home's.\n// reading","t Home's.\n// A row of the Floor has its line and its column too: h, l and the arrows to the sides go to the nearest row in that direction, first in the same line.\n// reading"],
  ["home/app/logic.js","start\" };\n  if (key ","start\" };\n  if (key === \"f\") return held ? {} : { act: \"view\" }; // List or Floor, where the switch is drawn\n  if (key "],
  ["home/app/logic.js"," + step);\n  if (![\"H"," + step);\n  const side = { h: -1, ArrowLeft: -1, l: 1, ArrowRight: 1 }[key];\n  if (side) {\n    if (rows[0].column === undefined || (reading && key.length > 1)) return null; // the list has no columns\n    if (i < 0) return to(0);\n    const far = (r) => [Math.abs(r.line - rows[i].line), Math.abs(r.column - rows[i].column)], [near] = rows.filter((r) => (r.column - rows[i].column) * side > 0).sort((a, b) => far(a)[0] - far(b)[0] || far(a)[1] - far(b)[1]);\n    return near ? { cur: near.key } : {};\n  }\n  if (![\"H"],
  ["home/app/logic.js","a grouping and \"only what needs me\". The address holds all four; main.js,","a grouping, \"only what needs me\" and List or Floor. The address holds all five; main.js,"],
  ["home/app/logic.js","me's only.\n// peek a","me's only. shape: \"list\" or \"floor\", the address's `view`; not there when the address names none (named).\n// peek a"],
  ["home/app/logic.js"," of the view.\nexport const p"," of the view.\nconst SHAPES = [\"list\", \"floor\"];\nexport const p"],
  ["home/app/logic.js"," \"1\", ...(params.pee"," \"1\", ...(SHAPES.includes(params.view) ? { shape: params.view } : {}), ...(params.pee"],
  ["home/app/logic.js","oup, needs, peek, ta","oup, needs, shape, peek, ta"],
  ["home/app/logic.js","\" : null, ...find, p","\" : null, view: shape, ...find, p"],
  ["home/app/logic.js","epo, group }, view) ","epo, group, shape }, view) "],
  ["home/app/logic.js","eds: false });\nexpor","eds: false, ...(shape ? { shape } : {}) });\nexpor"],
  ["home/app/logic.js","ith it on\n// The lis","ith it on\nexport const toShape = (at) => ({ ...at, shape: at.shape === \"floor\" ? \"list\" : \"floor\" });\n// The route of Home with its view named: an address that names none takes the one this browser chose last (saved). So the address alone always gives the view again.\nexport const named = (route, saved) => (route?.page === \"home\" && !SHAPES.includes(route.params.view) && SHAPES.includes(saved) ? { ...route, params: { ...route.params, view: saved } } : route);\n// The address that a switch of the view leaves, with the view that it drew in its name: a bare one would take the new choice, and Back would change nothing. to: where the switch goes.\nexport const leftAs = (route, to) => ({ ...route, params: { ...route.params, view: to.params.view === \"floor\" ? \"list\" : \"floor\" } });\n// List and Floor take each other's place with this draw. floor: the Floor is drawn now. next: shownAt's.\nexport const swapped = (floor, next) => next.at.view === \"home\" && next.floor !== floor;\n// What Home draws. width: the window's, in px. offered: the Floor has room, so the switch is there: 1280 px beside the narrow rail (56 px) and an open peek (410 px), which gives its six columns about 185 px each.\n// floor: it is drawn. A Floor that was chosen and has no room is the list, and the address keeps the choice. fixed: no Group switch: the Floor is always by repository, and so is the list that stands in its place while the peek is open.\nexport const FLOOR = 1280;\nexport function drawnOf(at, width) {\n  const peek = at.peek !== undefined && width >= PEEK_MIN, offered = at.view === \"home\" && width - 56 - (peek ? 410 : 0) >= FLOOR, floor = offered && at.shape === \"floor\", fixed = floor || (peek && at.shape === \"floor\");\n  return { offered, floor, fixed, group: fixed ? \"repo\" : at.group };\n}\n// The lis"],
  ["home/app/logic.js","why) };\n}\n// Why Sta","why) };\n}\n// The Floor: the list's own groups by repository, each with its rows in six columns by phase. A row whose phase is not known stands in the first one, and says so.\nexport const columnOf = (row) => row.t.phase?.at ?? 0;\nexport const floorOf = (groups) => groups.map((g) => ({ ...g, columns: PHASES.map((_, i) => g.rows.filter((r) => columnOf(r) === i)) }));\n// Why Sta"],
  ["home/app/logic.js"," the peek\nexport con"," the peek\nexport const WIDTHS = [PEEK_MIN, FLOOR + 56, FLOOR + 56 + 410]; // the widths of a window at which another thing is drawn (frameOf, drawnOf)\nexport const widthAt = (fits) => WIDTHS.findLast(fits) ?? 0; // the highest of them that fits. fits(px): the window is at least so wide\n// The list that an address stands for (under: the one under a dialog or a track) and what of it is drawn in this window. main.js asks it at each draw, so a resize changes no address and no choice.\nexport const shownAt = (route, under, fits) => { const at = placeOf(isList(route.page) ? route : listRoute(under)), width = widthAt(fits); return { at, width, ...drawnOf(at, width) }; };\nexport con"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/states.test.js home/app.test.js`

## Task 2
**The Floor is drawn from the parts of the row**

**Exists because:** a second copy of a row would drift from the first: each fact, form and button is one function that the row and the token both use.

**Model:** sonnet

**Files:** `home/app/views.js`, `home/design.js`, `home/list.test.js`, `home/page.js`

**Interfaces:** Takes from `logic.js` (Task 1): `toShape`, `drawnOf(at, width)` → `{ offered, floor, fixed, group }`, `floorOf(groups)` → groups with `columns`. Gives in `home/app/views.js`:
- `Title`, `Quiet`, `Act`, `Open`: the parts of `ListRow`, whose output does not change. `Counts` and `RepoStart`: what a repository's heading has, used by `Groups` and by the Floor.
- `Token` and `Floor`. A token is `.ftok[data-row][data-lane][data-line][data-column]`. Its first line `.fst` holds `Act`, so Enter finds `[data-do]` in the selected token; a release has its button in `.fgo` instead. The open part of a token is `.fopen[data-row]` under its line, with the same key.
- `Lists` takes `width` (px, 0 when it is not given: then no Floor). `Flip` has `data-flip` with its label.
- `FLOOR_CSS` and `ALSO` in `home/page.js`, the colour `pipe` in `home/design.js`.

**Steps, test first:**

1. Notes. Pattern: `ListRow`, `Groups` and `Flip` in `views.js`; tests that call a component as a function, as in `home/list.test.js`. The lines are CSS backgrounds and pseudo elements: no measured picture, so nothing to redraw at a resize. `.hact` keeps its `position` and its `z-index`: with `display:contents` it would lose them, and the title's covering link would take each tap. `Act` keeps a button that has `keep` while the row is open, as `ListRow` does now. `.hm button:disabled[title]` takes the pointer for its reason, so FLOOR_CSS gives that back to a token at rest. The page does not show the Floor before Task 3.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-2-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
```

```diff task-2-tests
diff --git a/home/list.test.js b/home/list.test.js
--- a/home/list.test.js
+++ b/home/list.test.js
@@ -3,3 +3,3 @@ import { test } from "node:test";
 import assert from "node:assert/strict";
-import { doing, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, startOff, NOWHERE, screenOf, talliesOf, rowsOf } from "./app/logic.js";
+import { doing, buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, startOff, NOWHERE, screenOf, talliesOf, rowsOf, floorOf, PHASES } from "./app/logic.js";
 import { ICONS } from "./app/icons.js";
@@ -314,2 +314,89 @@ test("Home by status: the groups with their pictures; Needs you and Working say
 
+// --- The Floor ---
+const FLOOR = [ROW(T("needs", "merge", { phase: { at: 4, word: "Merging" }, plan: { done: 3, total: 3 }, pr: { number: 848, draft: false, checks: "passed" }, last: 1e12 - 8 * 60000 }), { url: "https://github.com/o/a/pull/848", ask: { requests: [Q()] } }), ROW(T("work", null, { line: "Writing the guard\nmore" }), { key: "w", title: "W" }),
+  ROW(T("needs", "answer", { phase: { at: 2, word: "Building" } }), { key: "ask", title: "Ask", ask: { requests: [Q({ id: "q2", kind: "question", typed: "or type" })] } }), ROW(T("stuck", null, { phase: { at: 2, word: "Building" } }), { key: "s", title: "S" }), ROW(T("idle", null, { phase: { at: 5, word: "Live" } }), { key: "i", title: "I" })];
+const floor = (over = {}, props = {}) => page({ shape: "floor", ...over }, { home: HOME(FLOOR, props.repos ?? {}), width: 1650, ...props }), tokens = (list) => list.filter((n) => has(n, "ftok"));
+
+test("floorOf: each track stands once, in the column of its phase, in the order of the list; one with no phase stands first", () => {
+  const groups = screenOf(AT, { home: HOME(FLOOR) }).groups, [a, b] = floorOf(groups);
+  assert.deepEqual([a.columns.map((c) => c.map((r) => r.key).join(" ")), b.columns.map((c) => c.length)], [["w", "", "ask s", "", "run::x", "i"], [0, 0, 0, 0, 0, 0]]);
+  assert.deepEqual([a.needs, a.working], [groups[0].needs, groups[0].working]);
+});
+
+test("the switch List or Floor: links on Home, only where the Floor has room; the address keeps the choice in each other link", () => {
+  const flips = (list) => list.filter((n) => has(n, "hflip") && n.props["data-flip"] !== "Theme").map((n) => n.props["data-flip"]), view = (list) => walk(list.find((n) => n.props["data-flip"] === "View").kids).filter((n) => n.tag === "a").map((n) => n.props.href);
+  assert.deepEqual([floor(), floor({}, { width: 1335 }), floor({ view: "backlog" }), page({ shape: "list" }, { width: 1336 }), floor({ peek: "/w/x" }), page({}, {})].map(flips), [["View"], ["Group"], [], ["View", "Group"], [], ["Group"]]);
+  assert.deepEqual([view(floor({ repo: "/r/a", needs: true })), view(page({}, { width: 1650 }))], [[ "/?repo=%2Fr%2Fa&needs=1&view=list", "/?repo=%2Fr%2Fa&needs=1&view=list", null], [null, "/?view=floor", "/?view=floor"]]);
+  assert.ok(floor().filter((n) => has(n, "hnav")).every((n) => /[?&]view=floor$/.test(n.props.href)));
+  assert.deepEqual([floor(), floor({}, { width: 1335 }), floor({ group: "status" }, { width: 1335 })].map((l) => [l.some((n) => has(n, "floor")), l.some((n) => has(n, "hst"))]), [[true, false], [false, false], [false, true]]);
+  assert.ok(floor({ view: "backlog", repo: "/r/a" }).some((n) => n.tag === "input" && n.props.name === "view" && n.props.value === "floor")); // the search form of the Backlog
+});
+
+test("the Floor: a heading for each phase, a line for each repository with the list's counts, and an idle one with its Start work", () => {
+  const list = floor();
+  assert.deepEqual(one(list, "fcols").kids.slice(1).map((n) => [txt(n).split(" ")[0], n.props.class]), PHASES.map((p) => [p, ["Plan", "Review"].includes(p) ? "off" : null]));
+  const lines = list.filter((n) => has(n, "fline")), heads = lines.map((n) => txt(one(walk(n.kids), "fhd")));
+  assert.deepEqual([heads, lines.map((n) => has(n, "fidle"))], [["a3 need you1 working", "bNobody is working"], [false, true]]);
+  assert.deepEqual(heads, page({}, { home: HOME(FLOOR) }).filter((n) => has(n, "hgh")).map((n) => txt(n).replace("Start work", ""))); // one function counts for both
+  assert.deepEqual(walk(lines[1].kids).filter((n) => has(n, "hb")).map((n) => [txt(n), n.props.href]), [["Start work", "/start?repo=%2Fr%2Fb"]]);
+  const plus = (line) => one(walk(one(walk(line.kids), "fhd").kids), "hplus").props; // each line has its Start work in its head, also one with tracks in each column
+  assert.deepEqual(lines.map((n) => [plus(n).href, plus(n)["aria-label"]]), [["/start?repo=%2Fr%2Fa", "Start work in a"], ["/start?repo=%2Fr%2Fb", "Start work in b"]]);
+  assert.deepEqual(lines.map((n) => walk(n.kids).filter((x) => has(x, "hplus")).length), [1, 1]); // and nowhere else
+  assert.deepEqual([lines.map((n) => txt(walk(n.kids).find((x) => x.tag === "h2"))), list.filter((n) => n.tag === "h2").length], [["a", "b"], 2]); // the repositories are the headings, as in the list
+  assert.deepEqual(walk(lines[0].kids).filter((n) => n.tag === "ul").map((n) => n.props["aria-label"]), ["Design", "Build", "Merge", "Live"]);
+  assert.deepEqual([one(walk(lines[0].kids), "fnm").props.href, one(walk(floor({ repo: "/r/a" }).find((n) => has(n, "fline")).kids), "fnm").props.href], ["/?repo=%2Fr%2Fa&view=floor", "/?view=floor"]);
+  assert.deepEqual([floor({ needs: true }).filter((n) => has(n, "fline")).length, tokens(floor({ needs: true })).length], [1, 3]);
+  const off = floor({}, { repos: { up: false } }).find((n) => has(n, "fidle"));
+  assert.deepEqual(walk(off.kids).filter((n) => has(n, "hb")).map((n) => [n.props.disabled, n.props.title]), [[true, NOWHERE]]);
+  assert.deepEqual([one(walk(off.kids), "hplus").props.disabled, one(walk(off.kids), "hplus").props.title], [true, NOWHERE]);
+});
+
+test("the Floor has no Needs you strip above it; one that shows only that says so beside the title, with the way out; its keys are in the foot", () => {
+  const keys = (list) => txt(list.find((n) => has(n, "hkeys"))), all = floor({ needs: true }).find((n) => n.tag === "a" && txt(n) === "Show all tracks");
+  assert.deepEqual([floor(), floor({ needs: true }), page({ shape: "list" }, { width: 1650, home: HOME(FLOOR) })].map((l) => l.filter((n) => has(n, "hstrip")).length), [0, 0, 1]);
+  assert.equal(all.props.href, "/?view=floor");
+  assert.deepEqual([floor(), page({ shape: "list" }, { width: 1650, home: HOME(FLOOR) })].map((l) => /h l left\/right/.test(keys(l))), [true, false]);
+});
+
+test("the Floor with nothing on it is the list's own empty state, with the switch beside it", () => {
+  const list = floor({}, { home: HOME([]) });
+  assert.deepEqual([one(list, "hnil").props["data-empty"], list.some((n) => has(n, "floor")), list.some((n) => n.props["data-flip"] === "View")], ["first", false, true]);
+  assert.equal(one(floor({ repo: "/r/b" }), "hnil").props["data-empty"], "idle");
+});
+
+const token = (list, key) => { const n = tokens(list).find((x) => x.props["data-row"] === key); return [n, ...walk(n.kids)]; }, dos = (l) => l.filter((n) => "data-do" in n.props), formsOf = (l) => l.filter((n) => n.tag === "form").map((f) => [f.props.action, fields(f)]);
+test("a token has three lines: the status and the plan, the title, what goes on or what is asked; no strip and no time", () => {
+  const list = floor(), says = (key) => ["hpn", "htt", "hnt"].map((c) => txt(one(token(list, key), c))), word = (key) => txt(one(token(list, key), "fst").kids.find((n) => n.tag === "b"));
+  assert.deepEqual(tokens(list).map((n) => [n.props["data-row"], n.props["data-lane"], n.props["data-line"], n.props["data-column"]]), [["w", "needs", 0, 0], ["ask", "needs", 0, 2], ["s", "needs", 0, 2], ["run::x", "needs", 0, 4], ["i", "needs", 0, 5]]);
+  assert.deepEqual([says("run::x"), says("w")], [["3/3", "X", "Merge #848"], ["no phase", "W", "Writing the guard"]]);
+  assert.deepEqual([word("run::x"), word("w"), word("i"), one(token(list, "run::x"), "hgl").tag], ["Needs you", "Working", "Idle", "svg"]);
+  assert.ok(!tokens(list).flatMap((n) => walk(n.kids)).some((n) => has(n, "hac") || has(n, "k-la")));
+  assert.ok("data-out" in one(token(list, "run::x"), "hpl").props); // what the key o opens; the token does not draw it (FLOOR_CSS)
+  assert.deepEqual(list.filter((n) => has(n, "fvl")).map((n) => n.kids[0].props.class), ["p-y", "p-r", "p-y"]); // a valve is shut behind what waits for the person, and behind nothing else
+  assert.ok(!list.some((n) => "style" in n.props)); // the CSP
+});
+
+test("a token has the row's own button and form in its first line, where Enter finds it; its open part is the row's, under its line, with the row's key", () => {
+  const merge = token(floor(), "run::x"), row = draw(FLOOR[0]), by = (l) => dos(l).map((n) => [n.props.class, n.props.value]);
+  assert.deepEqual([formsOf(merge), by(merge)], [formsOf(row), by(row)]);
+  assert.ok(dos(walk(one(merge, "fst").kids)).length === 1 && !merge.some((n) => has(n, "fgo")));
+  const open = floor({}, { open: "ask" }), part = one(open, "fopen"), ask = token(open, "ask");
+  assert.deepEqual([part.props["data-row"], one(walk(part.kids), "hopen").props["aria-label"], formsOf(walk(part.kids))], ["ask", "More for Ask", formsOf(draw(FLOOR[2], { open: true }))]);
+  assert.ok(!dos(ask).length && ask.some((n) => n.props["aria-expanded"] === "true"));
+});
+
+test("only a release has its button on the token itself: once, and not while its open part has it", () => {
+  const release = ROW(T("needs", "release", { phase: { at: 5, word: "Live" }, pr: { number: 847, draft: false, checks: "passed" }, line: "" }), { key: "rel", ask: { requests: [Q({ questions: [{ html: "<p>Release?</p>", multi: false, choices: [{ label: "Release now", href: "/release?id=q", hint: "", rec: true, disabled: false }] }] })] } });
+  const of = (open) => token(floor({}, { home: HOME([release]), open }), "rel");
+  assert.deepEqual([txt(one(of(null), "fgo")), dos(of(null)).length, txt(one(of(null), "hnt"))], ["Release now", 1, "#847"]);
+  assert.ok(!of("rel").some((n) => has(n, "fgo")) && !dos(of("rel")).length);
+});
+
+test("a token's link to a review stays while its open part is drawn, as in the row; a greyed button at rest takes no tap from the token", () => {
+  const review = ROW(T("needs", "review", { phase: { at: 3, word: "Review" }, pr: { number: 846, draft: true, checks: "failed" } }), { key: "rev" });
+  const of = (open) => dos(token(floor({}, { home: HOME([review]), open }), "rev")).map((n) => [n.tag, txt(n)]);
+  assert.deepEqual([of(null), of("rev")], [[["a", "Review"]], [["a", "Review"]]]);
+  assert.match(CSS, /\.fst \.hact button:disabled\[title\]\{pointer-events:inherit\}/);
+});
+
 test("Backlog: a row, its Start link, and for one repository the chips; the search box is defaultValue and its form keeps the filters", () => {
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-2-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
awk '/^```js task-2-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```diff task-2-code
diff --git a/home/page.js b/home/page.js
--- a/home/page.js
+++ b/home/page.js
@@ -18,2 +18,3 @@ export const post = (action, fields, label, cls = "", html = null, extra = "") =
 // SLIM: the rail with icons only, in a narrow window, and in a wider one while a track is open beside the list.
+const ALSO = `.hlist>.hfoot:has(.halso){display:grid;padding:22px 10px 0}.hlist>.hfoot>:not(.halso){display:none}`; // the links to the other machines, under the list where the rail has no room for them
 const SLIM = `.hrail .tx:not(.num),.hrl,.hrail .hkeys,.hrail .hfw,.hrail .halso{display:none}.hlogo{justify-content:center;padding:0}.hlogo+*{margin-top:0}.hnav{width:56px;min-height:36px;margin:0 -8px;padding:0;justify-content:center;border-radius:0}.hnav:is(.on,:hover){background:none}.hnav .i{border-radius:4px}.hnav:hover .i{background:var(--f-plate);box-shadow:0 0 0 3px var(--f-plate)}.hnav.on .i{background:var(--f-hi);box-shadow:0 0 0 3px var(--f-hi)}.hnav.pick::before{left:1px}.hrl+.hnav{margin-top:22px}
@@ -74,3 +75,3 @@ const LIST_CSS = `
 .hm.pk{grid-template-columns:232px minmax(0,1fr) 410px}@media(max-width:1279px){.hm.pk{grid-template-columns:56px minmax(0,1fr) 410px}.pk{${SLIM}}}
-@media(min-width:640px) and (max-width:899px){.hlist>.hfoot:has(.halso){display:grid;padding:22px 10px 0}.hlist>.hfoot>:not(.halso){display:none}}
+@media(min-width:640px) and (max-width:899px){${ALSO}}
 @media(max-width:639px){.hm{--bars:calc(120px + max(12px,env(safe-area-inset-bottom)));display:flex;flex-direction:column}.hrail,.htop .hb,.hstrip{display:none}.hmain{flex:1}.htop{height:50px;gap:8px;padding:0 14px 0 16px}.hlogo2{display:grid;place-items:center;flex:none;width:40px;height:44px;margin-left:-5px}.htop h1{font-size:19px}.htop .hflip{margin-left:auto;gap:6px}.htop :is(.hleg,.grow){display:none}.hfw{min-height:44px;padding:0 3px}.hsw{width:50px;height:26px}.hsw::after{content:"";position:absolute;inset:-9px 0}.hsw i{width:24px;height:22px}.hsw.r i{margin-left:22px}
@@ -90,2 +91,20 @@ body:has(.hbar) :is(.toasts,#newdata){bottom:calc(142px + env(safe-area-inset-bo
 
+// The Floor: a grid of 172 px and six columns for the headings and each line, so they stand under each other. Each slot draws the piece of the line that its token stands on, and with others in its column the two pieces that join them. A thin line and a ring: nothing there.
+// A token at rest has no control to see or to tap: a finger that lands there opens the track. They stay in the page for Enter and Tab. Hover shows them only where no finger can be: a tap makes its place hover first, and would press a button that nobody saw.
+const FLOOR_CSS = `
+.fhint{flex:0 1 auto;color:var(--f-mute)}.hlist:has(.floor){display:flex;flex-direction:column;padding:0;scroll-padding-top:34px}.hlist:has(.floor)>:is(.hwarn,.note,.hfoot){padding-inline:22px}
+.floor{display:flex;flex-direction:column;flex:1 0 auto}.fcols,.fline{display:grid;grid-template-columns:172px repeat(6,minmax(0,1fr))}.fcols{position:sticky;top:0;z-index:2;align-items:center;min-height:30px;background:var(--f-plate)}.fcols b{padding-left:8px;font:700 14px/1.2 var(--f-body);white-space:nowrap}.fcols .off{color:var(--f-mute)}.fcols small{margin-left:3px;font-size:12px;font-weight:400;color:var(--f-mute)}
+.fline{flex:1 0 auto;min-height:104px}.fline+.fline{border-top:1px solid var(--f-line)}.fidle{flex:none;min-height:100px}
+.fhd{display:grid;grid-template-columns:20px minmax(0,1fr);align-content:center;gap:4px 8px;min-width:0;padding:0 10px 0 22px}.fhd h2{grid-column:1/-1;min-width:0;margin:0}.fnm{display:flex;align-items:flex-start;gap:8px;font:700 14px/1.2 var(--f-body);letter-spacing:-.01em;text-decoration:none}.fnm .i{flex:none;width:20px;height:20px;margin-top:-2px}.fnm b{min-width:0;overflow:hidden;text-overflow:ellipsis}a.fnm[href]:hover{color:var(--f-mid)}.fhd .hcnt{display:grid;gap:0;align-self:start;margin:0;font-size:12px}.fhd:not(:has(.hplus)) .hcnt{grid-column:1/-1}.fhd .hplus{align-self:start;width:24px;height:24px;margin:-2px}
+.fcell{display:flex;flex-direction:column;justify-content:center;min-width:0;margin:0;padding:5px 0;list-style:none}.fnil{align-items:flex-start;padding-left:8px;background:radial-gradient(circle,var(--f-plate) 0 2.5px,var(--f-off) 3px 4px,transparent 4.5px) center/10px 10px no-repeat,linear-gradient(var(--f-off) 0 0) center/100% 1.5px no-repeat}.fnil .hb{min-height:26px;padding:0 10px;font-size:12.5px}
+.fslot{--line:linear-gradient(var(--f-pipe) 0 0);--dash:repeating-linear-gradient(90deg,var(--f-run) 0 6px,transparent 6px 9px);position:relative;padding:6px 18px 6px 8px;background:var(--line) center/100% 3px no-repeat}.fslot.g-work{background:var(--dash) left/8px 5px no-repeat,var(--dash) right/18px 5px no-repeat,var(--line) center/100% 3px no-repeat}.fslot:not(:only-child)::before,.fslot:not(:only-child)::after{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--f-pipe)}.fslot:not(:only-child)::after{left:auto;right:0}.fslot:first-child::before,.fslot:first-child::after{top:calc(50% - 1.5px)!important}.fslot:last-child::before,.fslot:last-child::after{bottom:calc(50% - 1.5px)!important}
+.fcell:nth-child(7) .fslot{background:var(--line) left/20px 3px no-repeat}.fcell:nth-child(7) .fslot::after{display:none}.fvl{position:absolute;right:2px;top:calc(50% - 8px);width:16px;height:16px}
+.ftok{position:relative;min-width:0;padding:7px 9px 9px;border-radius:5px;background:var(--f-hi);box-shadow:0 2px 0 var(--f-line)}.ftok:hover{background:var(--f-caph)}:root[data-theme=dark] .ftok:hover{background:var(--f-tone)}.ftok:is(.cur,:focus){outline:2px solid var(--f-ink);outline-offset:2px}.ftok:focus:not(.cur){outline:0}
+.fst{display:flex;align-items:center;gap:5px;height:16px;margin:0 0 4px;font:500 12px/16px var(--f-body);white-space:nowrap;color:var(--f-mute)}.fst>b{min-width:0;overflow:hidden;text-overflow:ellipsis;font-weight:500}.fst .hgl{flex:none;width:13px;height:13px}.fst .hpn{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}:is(.g-needs,.g-stuck)>.fst>b{font-weight:700}.g-needs>.fst>b{color:var(--f-yout)}.g-stuck>.fst>b{color:var(--f-red)}:is(.g-work,.g-wrap)>.fst>b{color:var(--f-runt)}
+.fst .hact{position:absolute;right:9px;gap:2px;opacity:0;pointer-events:none}.ftok:is(.cur,.fon,:has(:focus-visible))>.fst>.hact{position:relative;right:auto;flex:none;margin:0 -5px 0 auto;opacity:1;pointer-events:auto}.ftok:is(.cur,.fon,:has(:focus-visible))>.fst>.hpn:has(+.hact>*){display:none}@media(hover:hover) and (not (any-pointer:coarse)){.ftok:hover>.fst>.hact{position:relative;right:auto;flex:none;margin:0 -5px 0 auto;opacity:1;pointer-events:auto}.ftok:hover>.fst>.hpn:has(+.hact>*){display:none}}.fst :is(.hact,.hact form){flex:none}.fst .hact .hb{flex:none;max-width:104px;min-height:20px;padding:0 8px;font-size:12px;line-height:20px;transform:none;box-shadow:none}.fst .hmore{width:20px;height:20px}.fst .hact button:disabled[title]{pointer-events:inherit}
+.ftok .htt{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;font-weight:700;line-height:1.2;letter-spacing:-.012em;white-space:normal;overflow-wrap:anywhere}.ftok .hsb{margin:2px 0 0;color:var(--f-mid)}.fgo{position:relative;z-index:1;margin:10px 0 2px}.fgo .hb{width:100%}
+.fopen{grid-column:2/-1;max-width:820px;margin:2px 18px 12px 8px;padding:8px 12px 0;border-radius:5px;background:var(--f-hi)}
+@media(max-width:1511px){.hm.flr{grid-template-columns:56px minmax(0,1fr)}.flr{${SLIM}${ALSO}}}@media(max-width:1921px){.hm.flr.pk{grid-template-columns:56px minmax(0,1fr) 410px}.flr.pk{${SLIM}${ALSO}}}
+`;
+
 // The Start work dialog, over the list. Its middle scrolls and its foot stays, so the button is always on the screen; on a phone it is the whole screen.
@@ -194,3 +213,3 @@ button.you,.btn.you{background:var(--you);color:#161618}button.you:hover,.btn.yo
 .still *{transition:none!important;animation:none!important}
-@media(min-width:521px){.track .pop.grid{position:fixed;left:auto;right:max(12px,env(safe-area-inset-right));top:auto;bottom:12px;max-width:calc(100vw - 24px)}}@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],input[type=password],textarea{height:36px;font-size:16px}textarea{height:auto}.chip{padding:6px 10px;font-size:13px}.pop.grid button{height:36px;font-size:14px}}${LIST_CSS}${START_CSS}${TRACK_CSS}`;
+@media(min-width:521px){.track .pop.grid{position:fixed;left:auto;right:max(12px,env(safe-area-inset-right));top:auto;bottom:12px;max-width:calc(100vw - 24px)}}@media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],input[type=password],textarea{height:36px;font-size:16px}textarea{height:auto}.chip{padding:6px 10px;font-size:13px}.pop.grid button{height:36px;font-size:14px}}${LIST_CSS}${FLOOR_CSS}${START_CSS}${TRACK_CSS}`;
 
```

```js task-2-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/app/views.js",", tabEmpty } from \".",", tabEmpty, toShape, drawnOf, floorOf } from \"."],
  ["home/app/views.js","ning\" };\n\n// A track","ning\" };\n\n// The parts of a track that the list and the Floor both draw: a change of one is a change of both.\nconst Title = ({ row }) => (row.href ? html`<a class=\"htt\" href=${row.href}>${row.title}</a>` : html`<span class=\"htt\">${row.title}</span>`);\nconst prOf = ({ pr }) => (pr ? html`#${pr.number} <i class=${\"c-\" + pr.checks} title=${pr.draft && CHECKED[pr.checks] ? \"draft, checks \" + CHECKED[pr.checks] : null}>${pr.draft ? \"draft\" : CHECKED[pr.checks] ?? \"\"}</i>` : null);\nconst Quiet = ({ row, out = null }) => (row.url ? html`<a class=\"hpl\" href=${row.url} target=\"_blank\" rel=\"noreferrer\" title=${row.urlLabel} data-out=${out}>${prOf(row.t) ?? \"Link ↗\"}</a>` : null);\n// The one button (not while the row is open, whose open part has its form; a link that the open part has not stays: button.keep) and what opens the rest.\nconst Act = ({ row, button, more, open }) => html`<span class=\"hact\">${button && (!open || button.keep) ? html`<${RowButton} button=${button} row=${row} />` : null}${more || open ? html`<button type=\"button\" class=\"hmore\" data-open=${row.key} aria-expanded=${open ? \"true\" : \"false\"} aria-label=${(open ? \"Close \" : \"More for \") + row.title}><${Icon} name=\"chevron-down\" /></button>` : null}</span>`;\n// The open part of a row: its line, what it asks and its buttons (Ask and Acts).\nconst Open = ({ row, picks, repo }) => html`<div class=\"hopen\" tabindex=\"-1\" role=\"group\" aria-label=${\"More for \" + row.title}>${row.t.line && !row.card?.parts ? html`<p class=\"why\">${row.t.line}</p>` : null}${row.card?.parts ? html`<${Parts} parts=${row.card.parts} />` : null}${row.deliveries.map((text) => html`<${Note} text=${text} />`)}${row.ask ? html`<${Ask} ask=${row.ask} repo=${repo} unfold=${true} />` : null}<${Acts} row=${row} picks=${picks} repo=${repo} you=${needsMe(row) && !row.ask} /></div>`;\n\n// A track"],
  ["home/app/views.js","us.group, say = open && t.line && !","us.group, ","quiet = !row.d"],
  ["home/app/views.js","ass=\"htc\">${title}<div class","ass=\"htc\"><${Title} row=${row} /><div class"],
  ["home/app/views.js",">` : null}${row.url ? html`<a class=\"hpl\" href=${row.url} target=\"_blank\" rel=\"noreferrer\" title=${row.urlLabel}>${pr() ?? \"Link ↗\"}</a>` : null}<${Undeliv",">` : null}<${Quiet} row=${row} /><${Undeliv"],
  ["home/app/views.js","ata-out>${pr() ?? \"Link","ata-out>${prOf(t) ?? \"Link"],
  ["home/app/views.js","c k-pr\">${pr()}</span>`","c k-pr\">${prOf(t)}</span>`"],
  ["home/app/views.js","></span>\n<span class=\"hact\">${butto","></span>\n<${Act} row=${row} button=${button} more=${more} open=${open} />${open ? html`<${Open","} row=${row} p"],
  ["home/app/views.js","o=${repo} you=${needsMe(row) && !row.ask} /></div>` : null}","o=${repo} />` : null}"],
  ["home/app/views.js","up\" aria-label=${label}>${hr","up\" aria-label=${label} data-flip=${label}>${hr"],
  ["home/app/views.js"," nothing.\nconst Foot"," nothing.\n// shape: what f switches to, or null where the switch is not drawn.\nconst Foot"],
  ["home/app/views.js","ne = false }) => htm","ne = false, shape = null }) => htm"],
  ["home/app/views.js","it</span>`}<span><kb","it</span>`}${shape === \"list\" ? html`<span><kbd>h</kbd> <kbd>l</kbd> left/right</span>` : null}${shape ? html`<span><kbd>f</kbd> ${shape}</span>` : null}<span><kb"],
  ["home/app/views.js","eme, alone }) => htm","eme, alone, shape }) => htm"],
  ["home/app/views.js","=${alone} /></nav>`;","=${alone} shape=${shape} /></nav>`;"],
  ["home/app/views.js",": \"status\" } : {}), ",": \"status\" } : {}), ...(at.shape ? { view: at.shape } : {}), "],
  ["home/app/views.js","}</div>`;\nconst Grou","}</div>`;\n// What a repository's heading counts, and its own Start work: a + beside tracks, words where nobody works. The Floor has the + at the head of each line.\nconst Counts = ({ g }) => (g.needs || g.working ? html`${g.needs ? html`<b>${plural(g.needs, \"needs you\", \"need you\")}</b>` : null}${g.working ? html`<span>${g.working} working</span>` : null}` : g.idle);\nconst RepoStart = ({ g, off, plus = g.rows.length > 0 }) => (!g.root ? null : off ? html`<button type=\"button\" class=${plus ? \"hplus\" : \"hb flat\"} disabled title=${off} aria-describedby=${whyId(off)} aria-label=${\"Start work in \" + g.label}>${plus ? html`<${Icon} name=\"plus\" />` : \"Start work\"}</button>` : html`<a class=${plus ? \"hplus\" : \"hb flat\"} href=${hrefOf({ page: \"start\", params: { repo: g.root } })} aria-label=${\"Start work in \" + g.label} title=${\"Start work in \" + g.label}>${plus ? html`<${Icon} name=\"plus\" />` : \"Start work\"}</a>`);\nconst Grou"],
  ["home/app/views.js","on>`;\n    const start = !g.root ? n","on>`;\n    ","return html`<s"],
  ["home/app/views.js","} count=${g.needs || g.working ? ht","} count=${html`<${Counts} g=${g} />`} plus=${html`<${RepoStart} g=${g} off=${off} />`","} />${g.rows.l"],
  ["home/app/views.js","; })}`; };\n\n// The th","; })}`; };\n\n// --- The Floor: one line for each repository, a column for each phase, a token for each track (floorOf in logic.js). Class names start with f; their CSS is FLOOR_CSS in page.js. ---\n// line, column: where it stands, for the keys (homeKey). A yellow or a red valve behind a token: nothing goes on until the person acts.\n// Three lines, as many as the map has room for: the status with the plan, the title, and what the agent does or what is asked. The rest is in the open part and the peek. The first line has the row's one button and the chevron where the plan stands: FLOOR_CSS shows them on the token that is selected, open, under the pointer or has the focus. Only a release has its button on the token.\nconst Token = ({ row, line, column, repo, open }) => {\n  const { t } = row, { button, more } = buttonOf(row, repo), icon = iconOf(row), [word, ask] = statusWords(row), group = t.status.group, note = t.plan ? t.plan.done + \"/\" + t.plan.total : t.phase ? \"\" : \"no phase\", release = ask === \"Release\";\n  const quiet = t.pr && [\"Merge\", \"Review\"].includes(ask) ? ask + \" #\" + t.pr.number : t.line.split(\"\\n\")[0] || (t.pr ? \"#\" + t.pr.number : \"\");\n  return html`<li class=${\"fslot g-\" + group}><article class=${\"ftok g-\" + group + (open ? \" fon\" : \"\")} data-row=${row.key} data-lane=${row.lane} data-line=${line} data-column=${column} tabindex=\"-1\"><div class=\"fst\">${icon ? html`<${Icon} name=${icon} cls=\"hgl\" />` : null}<b>${word}</b>${ask ? html`<span class=\"sr\">${ask}</span>` : null}<span class=\"hpn\">${note}</span><${Act} row=${row} button=${release ? null : button} more=${more} open=${open} /></div><${Title} row=${row} />\n<p class=\"hsb\"><${Quiet} row=${row} out=${true} />${row.deliveries.length ? html`<${Undelivered} texts=${row.deliveries} />` : html`<span class=\"hnt\">${quiet}</span>`}</p>${release && button && !open ? html`<div class=\"fgo\"><${RowButton} button=${button} row=${row} /></div>` : null}</article>${needsMe(row) && column < 5 ? html`<svg class=\"fvl\" viewBox=\"0 0 16 16\" aria-hidden=\"true\"><path class=${group === \"stuck\" ? \"p-r\" : \"p-y\"} d=\"M1 1v14l14-14v14z\" /></svg>` : null}</li>`;\n};\n// The open part of a token is as wide as its line, under it: a column is too narrow for a question. It has the row's key, so what is typed in it is the row's, as in the list.\nconst Floor = ({ at, screen, home, repo, open, off }) => { const at0 = home.here?.root ?? \"\", done = countOf(\"done\", repo, home), lines = floorOf(screen.groups);\n  return html`<div class=\"floor\"><div class=\"fcols\"><span></span>${PHASES.map((name, i) => html`<b key=${name} class=${lines.some((g) => g.columns[i].length) ? null : \"off\"}>${name}${i === 5 && done !== null ? html` <small>${done} this week</small>` : null}</b>`)}</div>${lines.map((g, line) => { const on = g.rows.find((r) => r.key === open), start = g.rows.length ? null : html`<${RepoStart} g=${g} off=${off} />`;\n    return html`<section class=${\"fline\" + (g.rows.length ? \"\" : \" fidle\")} key=${g.key} aria-label=${g.label}><div class=\"fhd\"><h2><a class=\"fnm\" href=${g.root ? placeHref(toRepo(at, repo ? null : g.root)) : null} title=${g.label + (repo ? \": show all repos\" : \": show only this repo\")}>${g.icon ? html`<${Icon} name=${g.icon} />` : null}<b>${g.label}</b></a></h2><${RepoStart} g=${g} off=${off} plus=${true} /><span class=\"hcnt\"><${Counts} g=${g} /></span></div>${g.columns.map((rows, column) => (rows.length\n      ? html`<ul class=\"fcell\" role=\"list\" key=${column} aria-label=${PHASES[column]}>${rows.map((row) => html`<${Token} key=${row.key} row=${row} line=${line} column=${column} repo=${at0} open=${row === on} />`)}</ul>`\n      : html`<div class=\"fcell fnil\" key=${column}>${column ? null : start}</div>`))}${on ? html`<div class=\"fopen\" key=${\"open:\" + on.key} data-row=${on.key}><${Open} row=${on} picks=${home.picks[on.root]} repo=${at0} /></div>` : null}</section>`; })}</div>`; };\n\n// The th"],
  ["home/app/views.js","t is drawn. track: w","t is drawn. width: the window's, in px: it says whether the Floor has room (drawnOf). track: w"],
  ["home/app/views.js"," \"light\", track = nu"," \"light\", width = 0, track = nu"],
  ["home/app/views.js","{\n  const screen = screenOf(at, { home, ","{\n  const drawn = drawnOf(at, width), offered = drawn.offered && !!home?.repos.length, screen = screenOf({ ...at, group: drawn.group }, { home, "],
  ["home/app/views.js"," page ? { view: at.view, repo: root, group: at.group, needs: false } : at;\n  const "," page ? { ...toView(at, at.view), repo: root } : at, floor = drawn.floor && rows;\n  const "],
  ["home/app/views.js","ll}</h1>${onHome ? html`<$","ll}</h1>${offered ? html`<${Flip} label=\"View\" a=\"List\" b=\"Floor\" on=${drawn.floor} href=${placeHref(toShape(at))} />` : null}${floor && at.needs ? html`<span class=\"fhint\">Only what needs you.</span><a class=\"hlink\" href=${placeHref(toNeeds(at))}>Show all tracks</a>` : floor ? html`<span class=\"fhint ell\">Each repo is a line. A yellow valve is shut until you act.</span>` : null}${onHome && !drawn.fixed ? html`<$"],
  ["home/app/views.js"," />` : null}${onHome && need"," />` : null}${floor ? null : onHome && need"],
  ["home/app/views.js","onHome && at.group ===","onHome && drawn.group ==="],
  ["home/app/views.js"," : null}${rows ? html`<${Groups} at=${at} screen=$"," : null}${floor ? html`<${Floor} at=${at} screen=${screen} home=${home} repo=${repo} open=${open} off=${off} />` : rows ? html`<${Groups} at=${{ ...at, group: drawn.group }} screen=$"],
  ["home/app/views.js"," pk\" : \"\")}><${ViewR"," pk\" : \"\") + (floor && !page ? \" flr\" : \"\")}><${ViewR"],
  ["home/app/views.js","one=${page} />${list","one=${page} shape=${offered && !page ? (drawn.floor ? \"list\" : \"floor\") : null} />${list"],
  ["home/design.js","#565c57\"],\n  ink: [\"","#565c57\"], pipe: [\"#69706b\", \"#959c96\"],\n  ink: [\""],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/list.test.js home/design.test.js`

## Task 3
**The switch, the keys and the remembered choice**

**Exists because:** the Floor has to be reachable, and the choice, the selection and a typed text have to outlive a switch, a resize and a reload in a real browser.

**Model:** sonnet

**Files:** `GLOSSARY.md`, `home/AGENTS.md`, `home/app.test.js`, `home/app/main.js`, `home/layout-check.mjs`

**Interfaces:** Takes `named`, `leftAs`, `shownAt`, `swapped`, `widthAt` and `homeKey` with `line`, `column` and `{ act: "view" }` (Task 1), `Lists` with `width`, `[data-flip=View]`, `.ftok` and `.fopen` (Task 2). Gives:
- `keepPlace()` in `main.js`: called by `update` when `swapped` says so. It stores the row that is drawn as selected, and the field that has the focus with its caret, which an effect of `App` gives back after the draw.
- `localStorage["forge.view"]`: the last choice, written only by a tap on the switch. `here()` puts it in an address of Home that names no view.
- `rowEls()` leaves `.fopen` out, so a track is one row for the keys.
- `home/layout-check.mjs`: rules t, u and v, the height, and the walk "floor". `Floor` in `GLOSSARY.md`.

**Steps, test first:**

1. Notes. Pattern: `forge.theme` for what a browser remembers, and `wide` (the peek's width) for a `matchMedia` listener. An address that a person never switched stays bare until the switch leaves it: then it names the view that it drew, so one Back leads to it. The open part of a token stands beside it, not in it, so the effect that brings an opened row into sight looks for the title in the token.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-3-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
awk '/^```js task-3-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```diff task-3-tests
diff --git a/home/layout-check.mjs b/home/layout-check.mjs
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -105,4 +105,4 @@ function inPage(width, label) {
   }
-  for (const part of document.querySelectorAll(".hopen")) { // the open part of a row reaches the foot of its row, and nothing in it is empty space
-    const kids = [...part.children].filter(visible), gap = box(part.closest("li")).bottom - Math.max(box(part).top, ...kids.map((k) => box(k).bottom));
+  for (const part of document.querySelectorAll(".hopen")) { // the open part of a row reaches the foot of its row (on the Floor, of its own panel), and nothing in it is empty space
+    const kids = [...part.children].filter(visible), gap = box(part.closest("[data-row]")).bottom - Math.max(box(part).top, ...kids.map((k) => box(k).bottom));
     if (!kids.length || gap > 30) out.push("d: empty gap of " + Math.round(gap) + " px in the open row: " + name(part));
@@ -139,2 +139,14 @@ function inPage(width, label) {
     }
+    for (const row of document.querySelectorAll(".hrow, .hrow2, .ftok, .fhd")) { // u: each control of a row can be seen, and a tap on its middle hits it and nothing that lies over it. A token shows its own while it is the selected one
+      const other = !row.classList.contains("cur"); if (other) row.classList.add("cur");
+      for (const e of row.querySelectorAll("a[href], button")) if (e.checkVisibility() && !e.disabled && !e.closest(".hopen :is(p, dd, li)")) {
+        e.scrollIntoView({ block: "center" });
+        const b = box(e), hit = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2);
+        if (!visible(e) || !(hit === e || e.contains(hit))) out.push("u: a tap on " + name(e) + " '" + (e.textContent.trim() || e.ariaLabel) + "' of " + (row.dataset.row ?? "a repository") + " hits " + (hit ? name(hit) : "nothing"));
+      }
+      if (other) row.classList.remove("cur");
+    }
+    if (document.querySelector(".floor") || label === "home") for (const h of document.querySelectorAll(".fhd:has(h2 .i), .hgh:has(> .i)")) { // v: each repository has its Start work at its name, or the reason why it is off
+      const s = h.querySelector("[aria-label^='Start work in ']"); if (!s || !visible(s) || !(s.href || (s.disabled && s.title))) out.push("v: no Start work at " + h.querySelector("h2").textContent);
+    }
     list.scrollTop = 0; document.querySelector(".hscroll")?.scrollTo(0, 0);
@@ -190,3 +202,7 @@ function overlaps() {
   for (const r of document.querySelectorAll(".hrow")) if (r.querySelector(".k-pr[href]") && ![...r.querySelectorAll(".k-pr[href], .hpl")].some((a) => a.checkVisibility())) out.push("p: no link to the pull request is drawn: " + r.dataset.row);
-  for (const line of document.querySelectorAll(".hrow, .hrow2, .hgh, .hcols, .htop, .hstrip, .hnav, .hfilter > a, .hscroll > a")) {
+  for (const t of document.querySelectorAll(".ftok")) { // t: a token stands in its own column, over no other, and its valve is free
+    const b = t.getBoundingClientRect(), c = t.closest(".fcell").getBoundingClientRect(), head = document.querySelectorAll(".fcols b")[+t.dataset.column].getBoundingClientRect(), under = t.parentElement.nextElementSibling?.getBoundingClientRect(), valve = t.parentElement.querySelector(".fvl")?.getBoundingClientRect();
+    if (Math.abs(c.left - head.left) > 1 || b.left < c.left || b.right > c.right || (under && b.bottom > under.top + 0.5) || (valve && (valve.left < b.right - 2 || valve.right > c.right + 0.5))) out.push("t: a token is not in its column: " + t.dataset.row);
+  }
+  for (const line of document.querySelectorAll(".ftok, .fcols, .fhd, .hrow, .hrow2, .hgh, .hcols, .htop, .hstrip, .hnav, .hfilter > a, .hscroll > a")) {
     if (!line.checkVisibility()) continue;
@@ -196,3 +212,3 @@ function overlaps() {
       const r = document.createRange(); r.selectNodeContents(n); for (const q of r.getClientRects()) { const h = Math.max(0, (q.bottom - q.top - parseFloat(getComputedStyle(e).fontSize)) / 2); boxes.push({ ...cut({ left: q.left, right: q.right, top: q.top + h, bottom: q.bottom - h }, e), text: n.textContent.trim().slice(0, 30), n }); } }
-    for (const e of line.querySelectorAll(".hb, .hmore, .hph, .htr, .hgl, .i, .hsw, .hplus")) if (e.checkVisibility() && !line.matches(".hnav") && /* the narrow rail: a count sits on its icon's corner */ !e.parentElement.closest(".hb, .hmore, .hplus")) { const q = e.matches(".hmore") ? e.querySelector("svg").getBoundingClientRect() : e.getBoundingClientRect(); if (q.width) boxes.push({ ...cut(q, e), text: "." + [...e.classList].join("."), n: e }); }
+    for (const e of line.querySelectorAll(".hb, .hmore, .hph, .htr, .hgl, .i, .hsw, .hplus")) if (e.checkVisibility({ opacityProperty: true }) /* a token that is not selected keeps its controls unseen */ && !line.matches(".hnav") && /* the narrow rail: a count sits on its icon's corner */ !e.parentElement.closest(".hb, .hmore, .hplus")) { const q = e.matches(".hmore") ? e.querySelector("svg").getBoundingClientRect() : e.getBoundingClientRect(); if (q.width) boxes.push({ ...cut(q, e), text: "." + [...e.classList].join("."), n: e }); }
     for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i], b = boxes[j], w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
@@ -461,2 +477,88 @@ async function main() {
     }
+    // The Floor. Its switch is there only where each of the six columns has 184 px, also beside the peek; the choice stays in the address and in the browser.
+    const floorNow = "[+!!document.querySelector('.floor'), +!!document.querySelector('[data-flip=View]'), +!!document.querySelector('[data-flip=Group]'), +!!document.querySelector('.track')].join('')", keysNow = "[...document.querySelectorAll('[data-row]:not(.fopen)')].map((e) => e.dataset.row).sort().join()";
+    for (const [width, path, want] of [[390, "/?view=floor", "0000"], [1100, "/?view=floor", "0010"], [1280, "/?view=floor", "0010"], [1335, "/?view=floor", "0010"], [1336, "/?view=floor", "1100"], [1650, "/?view=floor", "1100"], [2200, "/?view=floor", "1100"], [1650, "/?view=floor&peek=/w/feat-x", "0001"], [1745, "/?view=floor&peek=/w/feat-x", "0001"], [1746, "/?view=floor&peek=/w/feat-x", "1101"], [2200, "/?view=floor&peek=/w/feat-x", "1101"], [1650, "/?view=list", "0110"]]) {
+      await size(width, 900); await go(path, "!!document.querySelector('.ftok, .hrow, .track')");
+      if (width === 390) { if (await run("!!document.querySelector('.floor, [data-flip=View]')")) lines.push("floor: a phone offers the Floor"); continue; }
+      await sure("the Floor, its switch, the Group switch and the peek at " + width + " " + path, floorNow + " === '" + want + "'");
+      if (want[0] === "0") continue;
+      const narrow = await run("Math.min(...[...document.querySelectorAll('.fcols b')].map((e) => e.getBoundingClientRect().width)) + ((l) => l.offsetWidth - l.clientWidth)(document.querySelector('.hlist')) / 6"); /* a scroll bar that takes room is shared by the six */ if (!(narrow >= 184)) lines.push(width + " floor: a column is " + narrow + " px wide, under 184");
+      for (const l of [...await run("(" + overlaps + ")()"), ...await run("(" + inPage + ")(" + width + ",'floor')")]) lines.push(width + " floor: " + l);
+      if (shots) writeFileSync(join(shots, "floor-" + width + (path.includes("peek") ? "-peek" : "") + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
+    }
+    await go("/?view=floor", "!!document.querySelector('.ftok')");
+    for (let width = 1336; width <= 2300; width += 60) { await size(width, 900); for (const l of await run("(" + overlaps + ")()")) lines.push(width + " floor: " + l); }
+    // Every token as the selected one, with its controls: no text over another. And each Start work off, with its reason, while no place can open an agent.
+    for (const width of [1336, 1650]) { await size(width, 900); await run("for (const t of document.querySelectorAll('.ftok')) t.classList.add('cur')"); for (const l of await run("(" + overlaps + ")()")) lines.push(width + " floor, selected: " + l); }
+    for (const how of ["terminal", "forge"]) seeded.down.add(how);
+    await go("/?view=floor", "!!document.querySelector('.fhd .hplus:disabled')"); for (const l of await run("(" + inPage + ")(1650,'floor')")) lines.push("floor, no place: " + l);
+    seeded.down.clear();
+    // The approved mockup's own tracks: its map is 740 px high at 1650 px when no window stretches it. Ours is at most 15% higher, and the five repositories stand in a window of 900 px with no scroll.
+    const mine = [seeded.repos, seeded.files.runs, seeded.files.requests, seeded.files.problems].map((l) => [l, [...l]]), rel1 = seeded.files.requests.find((r) => r.id === "rel1");
+    for (const [l] of mine) l.length = 0;
+    for (const n of ["forge", "RC-Data-Tools", "radicalcandorai", "radicalcandorwebsite", "hermes-rc-engineering-intake"]) seeded.repos.push({ root: "/r/" + n, on: null, error: null, data: { ...emptyData(), nwo: "o/" + n, repoUrl: "https://github.com/o/" + n, worktrees: [{ path: "/r/" + n, branch: "main", main: true }] } });
+    const ASK = { runState: "asking", actor: "human", phase: "build", ask: { id: "a1", questions: [{ text: "Which one?", options: ["One", "Two"] }] } }, SHUT = { kind: "sandboxed", lockedIn: true, actor: "engine" };
+    for (const [i, [n, title, why, over, done, total]] of [["forge", "Home redesign", "Drawing three directions", { phase: "brainstorm" }], ["forge", "tmux pairs", "Writing the close guard", { ...SHUT, step: "coder" }, 4, 7], ["forge", "Agent restart when idle", "3 reviewers still running", { phase: "review", runState: "wrapping", actor: "nobody" }, 5, 5], ["forge", "Stop button says why it is off", "Checks passed, reviewed", { phase: "review", runState: "ready", actor: "human" }, 3, 3], ["forge", "Release 2 changes to production", "", { state: "waiting", runState: "merged", actor: "human" }],
+      ["RC-Data-Tools", "Weekly notes race", "Asks how to handle two saves at once", ASK, 2, 4], ["RC-Data-Tools", "Inbound never engaged", "bq query --dry_run", ASK, 1, 2], ["RC-Data-Tools", "Apollo newest first", "Sorting the import by date", { phase: "build" }, 1, 3], ["radicalcandorai", "December dependency updates", "Sorting 14 updates by risk", { ...SHUT, step: "planner" }], ["radicalcandorai", "Coach memory", "Tests failed 3 times on task 2", { ...SHUT, state: "blocked", blocked: true, actor: "human", step: "coder" }, 2, 6], ["radicalcandorwebsite", "Pricing call to action", "Ready for your review", { phase: "review", runState: "waiting", actor: "human" }, 2, 2]].entries())
+      seeded.files.runs.push({ card: "m" + i, backend: "files", kind: "full-access", state: "working", runState: "working", actor: "session", title, why, repo: "o/" + n, clone: "/r/" + n, branch: "feat/m" + i, base: "main", ...(total ? { tasks: { done, total } } : {}), ...over });
+    seeded.files.requests.push({ ...rel1, run_card: "m4" }, { ...mine[2][1].find((r) => r.id === "rq1"), id: "m3", run_card: "m3" });
+    await size(1650, 300); await go("/?view=floor", "document.querySelectorAll('.ftok').length === 11 && document.querySelectorAll('.fline').length === 5");
+    const high = await run("Math.round(document.querySelector('.floor').getBoundingClientRect().height)"); if (!(high <= 740 * 1.15)) lines.push("floor: the mockup's tracks take " + high + " px, over " + Math.round(740 * 1.15));
+    await size(1650, 900); if (await run("(({ scrollHeight: a, clientHeight: b }) => a > b)(document.querySelector('.hlist'))")) lines.push("floor: five repositories do not fit in 1650 x 900");
+    if (shots) writeFileSync(join(shots, "floor-mockup-1650.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
+    // The first switch of the view, from an address that names none and with no row selected: the same row is the selected one, and one Back leads to the list again.
+    await size(1650, 900); await run("sessionStorage.removeItem('forge.cur')"); await go("/", "!!document.querySelector('.hrow.cur')");
+    const first = await run("document.querySelector('.cur').dataset.row"), firstIs = "document.querySelector('.cur')?.dataset.row === " + JSON.stringify(first);
+    await run("document.querySelector('[data-flip=View] a.hfw[href]').click()"); await sure("the first switch keeps the selected row", "!!document.querySelector('.floor') && " + firstIs);
+    if (await run("document.querySelector('.ftok').dataset.row === " + JSON.stringify(first))) lines.push("floor: the first token is the list's first row, so the walk of the selected row proves nothing");
+    await run("history.back()"); await sure("one Back after the first switch leads to the list", "location.search === '?view=list' && !!document.querySelector('.hrow') && !document.querySelector('.floor') && " + firstIs);
+    await run("history.forward()"); await sure("and Forward to the Floor", "location.search === '?view=floor' && !!document.querySelector('.floor') && " + firstIs);
+    for (const [l, was] of mine) l.splice(0, l.length, ...was);
+    await run("localStorage.removeItem('forge.view')"); await go("/", "!!document.querySelector('.hrow')");
+    const listed = await run(keysNow), drawnAs = (view, more = "true") => "new URLSearchParams(location.search).get('view') === '" + view + "' && !!document.querySelector('.floor') === " + (view === "floor") + " && " + more;
+    await step("Floor", ["[data-flip=View] a.hfw", "Floor"], drawnAs("floor", keysNow + " === " + JSON.stringify(listed))); // the same tracks in both
+    await go("/?view=floor&needs=1", "!!document.querySelector('.ftok')"); await sure("only what needs me, on the Floor", drawnAs("floor", "document.querySelectorAll('.ftok').length > 0 && [...document.querySelectorAll('.ftok')].every((t) => t.matches('.g-needs, .g-stuck'))"));
+    await step("all again", [".htop a.hlink"], keysNow + " === " + JSON.stringify(listed));
+    await size(1280, 900); await sure("the Floor with no room is the list", "!!document.querySelector('.hrow') && !document.querySelector('.floor, [data-flip=View]') && location.search === '?view=floor'");
+    await size(1650, 900); await sure("and comes back with its room", drawnAs("floor"));
+    await go("/", drawnAs("floor")); await sure("an address that names no view takes the last choice and says so", drawnAs("floor"));
+    await step("a repo on the Floor", [".floor a.fnm", "forge"], drawnAs("floor", "document.querySelectorAll('.fline').length === 1 && location.search.includes('repo=')"));
+    await step("a repo where nobody works", [".hrail a.hnav", "second-repository"], "!!document.querySelector('[data-empty=idle]') && !!document.querySelector('[data-flip=View]') && !document.querySelector('.floor')");
+    await step("All repos", [".hrail a.hnav", "All repos"], drawnAs("floor", "document.querySelectorAll('.fline').length >= 2 && !!document.querySelector('.fidle .hb')"));
+    // Its keys are the list's, with h and l between the columns; Space opens the peek, and the Floor is there again after it.
+    const curAt = "(({ line, column, row }) => ({ line: +line, column: +column, row }))(document.querySelector('.cur').dataset)";
+    await tap("Home"); const from = await run(curAt); await tap("l", "l"); const right = await run(curAt); await tap("h", "h"); const again = await run(curAt);
+    if (!(right.column > from.column && again.column < right.column)) lines.push("floor: l and h go " + [from, right, again].map((x) => x.line + "/" + x.column).join(" -> "));
+    await tap("End"); const end = await run(curAt); await tap("k", "k"); const before = await run(curAt); if (before.row === end.row || before.line * 6 + before.column > end.line * 6 + end.column) lines.push("floor: k does not go back in reading order");
+    await toRow("c9"); await tap(" "); await sure("Space on the Floor", floorNow + " === '0001' && new URLSearchParams(location.search).get('peek') === '/w/feat-x' && location.search.includes('view=floor')");
+    await tap(" "); await sure("the Floor after the peek, with its row", drawnAs("floor", "document.querySelector('.ftok.cur')?.dataset.row.includes('c9')"));
+    // A text in the open part of a token is the row's: it is there in the list, on the Floor and after each width.
+    // A finger on a token at rest, where its button would be: it opens the track, and presses nothing that nobody saw.
+    asks(true); await seeded.hooks.onChange(); await send("Emulation.setTouchEmulationEnabled", { enabled: true });
+    for (const dx of [60, 40, 14]) { // from the edge: the button, its end and the chevron
+      await go("/?view=floor", "document.querySelector(\".ftok[data-row*='c9'] [data-do]\")?.textContent === 'Merge'"); await toRow("c6");
+      await run("window.__sent = 0; addEventListener('submit', (e) => { __sent++; e.preventDefault(); e.stopImmediatePropagation(); }, true)");
+      const p = await run("(() => { const b = document.querySelector(\".ftok[data-row*='c9']\").getBoundingClientRect(); return { x: b.right - " + dx + ", y: b.top + 15 }; })()");
+      await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [p] }); await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
+      await sure("a finger on a token at rest, " + dx + " px from its edge", "!!document.querySelector('.track') && !document.querySelector('.hopen') && !__sent");
+    }
+    asks(false); await seeded.hooks.onChange(); await send("Emulation.setTouchEmulationEnabled", { enabled: false }); await go("/?view=floor", "!!document.querySelector('.ftok')");
+    // The selected token shows its button, and Enter presses it. A pointer over another one shows its own, and a click there opens it.
+    await toRow("c1"); await sure("the selected token shows its button", "document.querySelector('.ftok.cur [data-do]')?.textContent === 'Merge' && document.querySelector('.ftok.cur [data-do]').checkVisibility({ opacityProperty: true })");
+    await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; }");
+    await tap("Enter", "\r"); await sure("Enter on the selected token", "__posts.join() === '/answer'"); await go("/?view=floor", "!!document.querySelector('.ftok')");
+    const spot6 = (sel) => run("(() => { const e = document.querySelector(\".ftok[data-row*='c6']" + sel + "\"); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: (b.left + b.right) / 2, y: (b.top + b.bottom) / 2 }; })()"), point = async (type, p) => send("Input.dispatchMouseEvent", { type, ...p, ...(type === "mouseMoved" ? {} : { button: "left", clickCount: 1 }) });
+    if (await run("matchMedia('(hover:hover) and (not (any-pointer:coarse))').matches")) { await point("mouseMoved", await spot6("")); const opener6 = await spot6(" [data-open]"); for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await point(type, opener6); }
+    else await run("document.querySelector(\".ftok[data-row*='c6'] [data-open]\").click()"); // a machine with no mouse
+    await sure("the open part of a token", "!!document.querySelector('.fopen .hopen') && document.querySelector('.ftok.cur')?.dataset.row.includes('c6')");
+    await run("document.querySelector('.hopen [name=q1]').focus()"); await send("Input.insertText", { text: "typed on the floor" }); await tap("Escape");
+    const kept6 = "document.querySelector('.hopen [name=q1]')?.value === 'typed on the floor' && document.querySelector('.cur')?.dataset.row.includes('c6')";
+    await tap("f", "f"); await sure("f is the switch, and the text is in the list's row", drawnAs("list", "!!document.querySelector('.hrow .hopen') && " + kept6));
+    await tap("f", "f"); await sure("and on the Floor again", drawnAs("floor", kept6));
+    // While the person types, the swap at a resize gives the field the focus again, at the same place in the text.
+    await run("{ const f = document.querySelector('.hopen [name=q1]'); f.focus(); f.setSelectionRange(3, 8); }");
+    for (const width of [1280, 1650]) { await size(width, 900); await sure("and at " + width + ", with the focus and the caret", (width === 1650 ? "" : "!") + "document.querySelector('.floor') && " + kept6 + " && ((f) => f.name === 'q1' && f.selectionStart === 3 && f.selectionEnd === 8)(document.activeElement)"); }
+    await run("{ const f = document.querySelector('.hopen [name=q1]'); f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); f.focus(); }");
+    await tap("Escape"); await tap("Escape"); await sure("Escape closes the open part, and the focus is on its token", "!document.querySelector('.hopen') && !!document.activeElement.closest('.ftok')?.dataset.row.includes('c6')");
+    await run("localStorage.removeItem('forge.view')"); await size(1280, 800);
     // One request, drawn in the row and in the card of its open track: one tap turns both off, and sends one POST.
```

```js task-3-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/app.test.js"," reopened(to);\", \"if ("," reopened(named(to, shapeNow()));\", \"if ("],
  ["home/app.test.js",", hrefOf\\(listRoute\\(read\\(LIST\\)\\)\\)\\)/)",", hrefOf\\(named\\(listRoute\\(read\\(LIST\\)\\), shapeNow\\(\\)\\)\\)\\)/)"],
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
awk '/^```diff task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
awk '/^```js task-3-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```diff task-3-code
diff --git a/GLOSSARY.md b/GLOSSARY.md
--- a/GLOSSARY.md
+++ b/GLOSSARY.md
@@ -188,2 +188,5 @@ The page of web Home that shows one track.
 
+**Floor**:
+The view of web Home for a wide window: a line for each repository, a column for each phase, and the tracks of the list in it.
+
 **Lane**:
```

```js task-3-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","under it, and on the","under it, a token of the Floor that is not in its column or lies over its neighbour, a control of a row that a tap on its middle does not hit, a repository with no Start work at its name, a Floor that does not hold five repositories in 1650 x 900 px, and on the"],
  ["home/AGENTS.md","t is drawn. A text f","t is drawn. A token of the Floor (`Token` in `views.js`) is made of the parts that `ListRow` has (`Title`, `Quiet`, `Act`, `Open`), so a change of a row's facts, buttons or forms is one change. Its open part (`.fopen`) stands under its line, as a column is too narrow for a question, and has the row's `data-row`, so a typed text is the same in both; `rowEls` in `main.js` leaves it out. A token has no strip, no time and no big button (only a release has its button drawn): the one button and the chevron take the place of the plan count on the token that is selected, open, under the pointer or has the focus, so Enter, a pointer and Tab all find them. A control of a row stands over the title's covering link (`.hact` has the `z-index`); rule u of the layout check taps the middle of each one. The field that a person types in keeps the focus and its place when List and Floor swap (`keepPlace` in `main.js`). A text f"],
  ["home/app/main.js","istTitle, PEEK_MIN, openOf, ","istTitle, named, leftAs, shownAt, swapped, WIDTHS, widthAt, openOf, "],
  ["home/app/main.js","e({}); };\nconst LAST","e({}); };\nconst SHAPE = \"forge.view\"; // localStorage: List or Floor, as the person chose it last\nconst shapeNow = () => { try { return localStorage.getItem(SHAPE); } catch { return null; } };\nconst LAST"],
  ["home/app/main.js","re = () => routeOf(l","re = () => { const route = routeOf(l"],
  ["home/app/main.js","on.search);\n\nconst dr","on.search), to = named(route, shapeNow()); if (to !== route) history.replaceState(history.state, \"\", hrefOf(to)); return to; }; // the address says what is drawn from the first draw on\n\nconst dr"],
  ["home/app/main.js","), hrefOf(listRoute(read(LIST)))), back","), hrefOf(named(listRoute(read(LIST)), shapeNow()))), back"],
  ["home/app/main.js","{};\nconst wide = matchMedia(`(min-width:${PEEK_MIN}px)`), widthNow = () => (wide.matches ? PEEK_MIN : 0); // frameOf's width\nconst base","{};\nconst wides = new Map(WIDTHS.map((px) => [px, matchMedia(`(min-width:${px}px)`)])), fits = (px) => wides.get(px).matches, widthNow = () => widthAt(fits); // the width that frameOf takes\n// List and Floor draw every row anew when one takes the other's place. The row that was drawn as selected stays it, also when the person selected none, and the field that a person types in has the focus again, at the same place in its text (an effect of App).\nconst FIELDS = \".hopen :is(input, select, textarea)\";\nlet field = null; // { i, from, to }: which of the FIELDS, and what is selected in it\nconst keepPlace = () => {\n  const row = root.querySelector(\".cur\")?.dataset.row, f = document.activeElement, i = [...root.querySelectorAll(FIELDS)].indexOf(f);\n  if (row) store(CUR, row);\n  if (i >= 0) field = { i, from: f.selectionStart, to: f.selectionEnd };\n};\nconst base"],
  ["home/app/main.js",".under));\n  document",".under));\n  if (swapped(!!root.querySelector(\".floor\"), shownAt(baseOf(state.route), state.under, fits))) keepPlace();\n  document"],
  ["home/app/main.js"," reopened(to);\n  if (r"," reopened(named(to, shapeNow()));\n  if (r"],
  ["home/app/main.js"," = false;\n  if (rout"," = false;\n  if (a.closest(\"[data-flip=View]\")) {\n    history.replaceState(history.state, \"\", hrefOf(leftAs(state.route, route)));\n    try { localStorage.setItem(SHAPE, route.params.view); } catch { /* storage refused: the address still says it */ }\n  }\n  if (rout"],
  ["home/app/main.js","[data-row]\")].filter","[data-row]:not(.fopen)\")].filter"],
  ["home/app/main.js","not walked\nconst mar","not walked; .fopen is the open part of a token of the Floor\nconst mar"],
  ["home/app/main.js"," read them. path: th"," read them. line and column: on the Floor. path: th"],
  ["home/app/main.js","set.lane, path: (hre","set.lane, ...(e.dataset.column ? { line: +e.dataset.line, column: +e.dataset.column } : {}), path: (hre"],
  ["home/app/main.js",") { const row = root.qu",") { const { row } = root.qu"],
  ["home/app/main.js","ata-row]\"); update({ open: null }); row.focus({ p","ata-row]\").dataset; update({ open: null }); rowEls().find((x) => x.dataset.row === row)?.focus({ p"],
  ["home/app/main.js","t.blur();\n  if (r.ac","t.blur();\n  if (r.act === \"view\") root.querySelector(\"[data-flip=View] .hsw\")?.click();\n  if (r.ac"],
  ["home/app/main.js","lowed });\n  chatOpen","lowed });\n  const { at: place, width, floor } = shownAt(base, under, fits);\n  chatOpen"],
  ["home/app/main.js","stemDark, wide]) m.addEv","stemDark, ...wides.values()]) m.addEv"],
  ["home/app/main.js"," && !!home]); // the list got narrower, or its row w"," && !!home, floor]); // the list got narrower, its row w"],
  ["home/app/main.js","come later\n  useEffe","come later, or List or Floor took the other's place\n  useEffe"],
  ["home/app/main.js","    const row = root.qu","    const part = root.qu"],
  ["home/app/main.js","ata-row]\");\n    row?.scrollIn","ata-row]\"), row = part && rowEls().find((e) => e.dataset.row === part.dataset.row); // on the Floor the open part stands beside its token, not in it\n    part?.scrollIn"],
  ["home/app/main.js",".draw());\n  useEffec",".draw());\n  useEffect(() => { // after typed.draw: the text is there again\n    const { i, from, to } = field ?? {}, f = root.querySelectorAll(FIELDS)[i];\n    field = null;\n    if (!f || document.activeElement !== document.body) return;\n    f.focus({ preventScroll: true });\n    if (from != null) f.setSelectionRange(from, to);\n  });\n  useEffec"],
  ["home/app/main.js","eOf(base, widthNow()), under, ","eOf(base, width), under, "],
  ["home/app/main.js","sts} at=${placeOf(list)} find=${f","sts} at=${place} find=${f"],
  ["home/app/main.js","emeNow()} track=${op","emeNow()} width=${width} track=${op"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/app.test.js && node home/layout-check.mjs --require`

## Task 4
**A track that changes goes to its new place**

**Exists because:** a row that jumps to another group while the person reads is lost to the eye.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app.test.js`, `home/app/logic.js`, `home/app/main.js`, `home/app/motion.js`, `home/design.test.js`, `home/layout-check.mjs`, `home/list.test.js`, `home/motion.test.js`, `home/page.js`, `home/server.js`

**Interfaces:** Gives `home/app/motion.js`, served by `server.js`:
- `movesOf(was, now)` (pure): `{ place, rows: Map(key → { group, left, top }) }` twice → `[{ key, x, y }]`, empty when no row changed its group or the place is another.
- `grownFrom(was, now)` (pure): two path texts → the part of the newest bar that was there, or null.
- `look(root, place, rows)` before a draw, `play(root, was, place)` after it. `TIME` in ms.
- `update()` in `main.js` calls the first, a layout effect the second.
- `traceOf` in `logic.js` gives the work bars of the newest bucket as the path `now` (class `x-now`).
Uses `.hrow[data-row]` and `.ftok[data-row][data-column]` with a class `g-<group>`.

**Steps, test first:**

1. Notes. Pattern: a pure rule with its own test and a thin part that touches the page, as `taps.js`. The page is always drawn in its end state first; `Element.animate` shows the way there, so no tap waits and new data is not held. `update` measures the rows only when new data of Home comes. A ghost goes by the promise `finished`, whether its motion ended or was cancelled, and the check waits for it to be gone. A token has no strip, so only a row's bar grows.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-4-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
awk '/^```js task-4-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```diff task-4-tests
diff --git a/home/layout-check.mjs b/home/layout-check.mjs
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -563,2 +563,27 @@ async function main() {
     await run("localStorage.removeItem('forge.view')"); await size(1280, 800);
+    // Motion: a track that comes to need the person goes to its new place; the end is the same with and without motion, and only transform and opacity move.
+    const seenNow = "(() => { window.__runs = []; const f = Element.prototype.animate; if (!f.__ours) { Element.prototype.animate = function (frames, o) { __runs.push({ id: o.id, ms: o.duration, row: this.dataset?.row ?? null, css: [...new Set(frames.flatMap(Object.keys))].join() }); return f.call(this, frames, o); }; Element.prototype.animate.__ours = true; } window.__first = document.getAnimations().filter((a) => a.id).length; })()";
+    const spots = "JSON.stringify([...document.querySelectorAll('.hrow, .ftok')].map((e) => { const b = e.getBoundingClientRect(); return [e.dataset.row, Math.round(b.left), Math.round(b.top)]; }))", ends = {};
+    for (const view of ["list", "floor"]) for (const reduced of [false, true]) {
+      await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }] });
+      const name = view + (reduced ? ", reduced motion" : "");
+      await size(1650, 900); await go("/?view=" + view, "!!document.querySelector('[data-row*=c9]')"); await run(seenNow);
+      if (await run("window.__first")) lines.push("motion: something moves on the first draw: " + name);
+      const spot = "getComputedStyle(document.querySelector('[data-row*=c9]')).transform";
+      await run("window.__styles = []; (function t() { window.__styles.push(" + spot + "); if (__styles.length < 60) requestAnimationFrame(t); })()");
+      seeded.run.activity.tools[23] = 0; seeded.run.activity.waiting[23] = 0; await seeded.hooks.onChange(); await new Promise((r) => setTimeout(r, 300));
+      const column = "document.querySelector('[data-row*=c9]').dataset.column", from9 = await run(column);
+      asks(true); seeded.run.activity.tools[23] = 6; await seeded.hooks.onChange();
+      await sure("the track needs the person, " + name, "document.querySelector('[data-row*=c9]').matches('.g-needs')");
+      const to9 = await run(column); if (view === "floor" && (from9 !== "1" || to9 !== "4")) lines.push("motion: the token went from column " + from9 + " to " + to9 + ", not from Plan to Merge");
+      await until("!document.querySelector('.ghost') && document.getAnimations().every((a) => !a.id)"); await until("__styles.length >= 60"); // a ghost goes when its motion is over, a moment after
+      const ran = await run("__runs"), moved = await run("__styles.some((s) => s !== 'none')"), ids = [...new Set(ran.map((r) => r.id))];
+      if (reduced ? ran.length || moved : !moved || !["move", "icon", ...(view === "list" ? ["grow"] : [])] /* a token has no strip */.every((x) => ids.includes(x))) lines.push("motion: " + name + ": " + (moved ? "the row moved" : "the row did not move") + ", ran: " + ids);
+      for (const r of ran) if (r.ms >= 250 || !/^(transform|opacity|transform,opacity)$/.test(r.css)) lines.push("motion: " + r.id + " takes " + r.ms + " ms and changes " + r.css);
+      if ((await run(spot)) !== "none" || (await run("!!document.querySelector('.ghost')"))) lines.push("motion: something is left over: " + name);
+      ends[view] ??= await run(spots); if (ends[view] !== (await run(spots))) lines.push("motion: another end with reduced motion: " + view);
+      await go("/?view=" + view, "!!document.querySelector('[data-row*=c9]')"); if (ends[view] !== (await run(spots))) lines.push("motion: the end is not what a reload draws: " + view);
+      asks(false); seeded.run.activity.waiting[23] = 300; await seeded.hooks.onChange();
+    }
+    await send("Emulation.setEmulatedMedia", { features: [] });
     // One request, drawn in the row and in the card of its open track: one tap turns both off, and sends one POST.
diff --git a/home/motion.test.js b/home/motion.test.js
new file mode 100644
--- /dev/null
+++ b/home/motion.test.js
@@ -0,0 +1,36 @@
+import { test } from "node:test";
+import assert from "node:assert/strict";
+import { readFileSync } from "node:fs";
+import { movesOf, grownFrom, TIME } from "./app/motion.js";
+import { traceOf } from "./app/logic.js";
+
+const at = (place, rows) => ({ place, rows: new Map(Object.entries(rows).map(([key, [group, left, top]]) => [key, { group, left, top }])) });
+
+test("movesOf: when a row changed its group, every row that stands elsewhere goes there from its old place", () => {
+  const was = at("/ 1650", { a: ["g-work", 10, 100], b: ["g-work", 10, 50], c: ["g-idle", 10, 150] });
+  assert.deepEqual(movesOf(was, at("/ 1650", { a: ["g-needs", 10, 50], b: ["g-work", 10, 100], c: ["g-idle", 10, 150] })), [{ key: "a", x: 0, y: 50 }, { key: "b", x: 0, y: -50 }]); // c did not move
+  assert.deepEqual(movesOf(was, at("/ 1650", { a: ["g-work4", 300, 80], n: ["g-work", 10, 50] })), [{ key: "a", x: -290, y: 20 }]); // another column of the Floor; a new row just stands there
+});
+
+test("movesOf: a sort, a new row, a filter and another width draw with no motion", () => {
+  const was = at("/ 1650", { a: ["g-work", 10, 100], b: ["g-work", 10, 50] });
+  assert.deepEqual(movesOf(was, at("/ 1650", { a: ["g-work", 10, 50], b: ["g-work", 10, 100] })), []);
+  assert.deepEqual(movesOf(was, at("/ 1650", { n: ["g-needs", 10, 50], a: ["g-work", 10, 150], b: ["g-work", 10, 100] })), []);
+  for (const place of ["/?needs=1 1650", "/ 1280"]) assert.deepEqual(movesOf(was, at(place, { a: ["g-needs", 10, 50] })), [], place);
+});
+
+test("grownFrom: the newest bar grows from the height it had, a new bucket from nothing, and one that is the same not at all", () => {
+  const bar = (n) => { const tools = Array(24).fill(0); tools[3] = 9; tools[23] = n; return Object.fromEntries(traceOf({ step: 300, end: 0, tools, failed: Array(24).fill(0), waiting: Array(24).fill(0), commits: Array(24).fill(0) }).paths).now; };
+  assert.equal(bar(0), undefined);
+  assert.match(bar(9), /^M69 6h2v14h-2z$/);
+  assert.deepEqual([grownFrom(undefined, bar(9)), grownFrom(bar(1), bar(9)), grownFrom(bar(9), bar(1)), grownFrom(bar(9), bar(9)), grownFrom(bar(9), undefined)], [0, 5 / 14, 0, null, null]);
+});
+
+test("each motion is under 250 ms and changes only transform and opacity; with reduced motion none runs", () => {
+  const src = readFileSync(new URL("./app/motion.js", import.meta.url), "utf8");
+  for (const [name, ms] of Object.entries(TIME)) assert.ok(ms < 250, name);
+  assert.equal(src.split(".animate(").length, 2); // run() is the one place
+  assert.ok(src.includes(".finished.then(gone, gone)")); // a ghost goes also when its motion was cancelled
+  for (const [, frame] of src.matchAll(/\{ ((?:transform|opacity)[^}]*(?:\}[^}]*)?) \}/g)) assert.doesNotMatch(frame, /width|height|margin|\btop:|\bleft:/);
+  assert.ok(src.indexOf("prefers-reduced-motion:reduce") > 0 && src.indexOf("prefers-reduced-motion:reduce") < src.indexOf("movesOf(was, now))"));
+});
```

```js task-4-tests
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/app.test.js","/app/views.js\", \"/ap","/app/views.js\", \"/app/motion.js\", \"/ap"],
  ["home/design.test.js"," \"app/main.js\", \"app"," \"app/main.js\", \"app/motion.js\", \"app"],
  ["home/list.test.js","eOf(null);\n  assert.","eOf(null); // the newest bucket's bars are a path of their own, \"now\": they grow in (motion.js)\n  assert."],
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
awk '/^```diff task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
awk '/^```js task-4-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```diff task-4-code
diff --git a/home/app/motion.js b/home/app/motion.js
new file mode 100644
--- /dev/null
+++ b/home/app/motion.js
@@ -0,0 +1,44 @@
+// The small motions of Home. Each explains one thing: what went where, what changed, what opened. They run on elements that are already drawn in their end state (Element.animate, only transform and opacity), so nothing waits for one, and a browser that asks for no motion shows the same without them.
+// look: what is on the screen before a draw. play: after it, the motions from there to what is on the screen now. main.js calls the one in update() and the other in a layout effect; the first draw has nothing before it, so nothing moves then.
+const EASE = "cubic-bezier(.2,0,0,1)";
+export const TIME = { move: 220, change: 160 }; // ms, both under 250
+
+// was, now: { place, rows: Map of a row's key -> { group, left, top } }. The rows that go to a new place, each with the way back to its old one. Only when a row changed its group or its column at the same address and width: a sort, a filter or a resize just draws.
+export function movesOf(was, now) {
+  if (was.place !== now.place || ![...now.rows].some(([key, r]) => was.rows.has(key) && was.rows.get(key).group !== r.group)) return [];
+  return [...now.rows].flatMap(([key, r]) => { const w = was.rows.get(key), x = w ? w.left - r.left : 0, y = w ? w.top - r.top : 0; return Math.abs(x) > 0.5 || Math.abs(y) > 0.5 ? [{ key, x, y }] : []; });
+}
+// The newest bar of an activity strip, as the path data that traceOf gives: the part of its height that was there before, or null when it did not change. A lower bar is a new bucket: the clock went on, and it starts from nothing.
+export function grownFrom(was, now) {
+  const high = (d) => +(/v(\d+)/.exec(d ?? "")?.[1] ?? 0), a = high(was), b = high(now);
+  return a === b || !b ? null : a < b ? a / b : 0;
+}
+
+const rowsIn = (root) => new Map([...root.querySelectorAll(".hrow[data-row], .ftok")].map((el) => {
+  const { left, top } = el.getBoundingClientRect(), icon = el.querySelector(".hgl");
+  return [el.dataset.row, { el, group: /\bg-\w+/.exec(el.className)?.[0] + (el.dataset.column ?? ""), left, top, icon, was: icon?.cloneNode(true), at: icon?.getBoundingClientRect(), bar: el.querySelector(".x-now")?.getAttribute("d") }];
+}));
+export const look = (root, place, rows) => ({ place, rows: rows ? rowsIn(root) : null });
+
+const run = (el, frames, duration, id) => el.animate(frames, { duration, easing: EASE, id });
+// What is gone from the page is drawn once more, over it, for the time of its motion. It takes no tap and no focus.
+const ghost = (el, frames) => {
+  el.classList.add("ghost"); el.inert = true; el.setAttribute("aria-hidden", "true"); document.body.append(el);
+  const gone = () => el.remove();
+  run(el, frames, TIME.change, "ghost").finished.then(gone, gone); // it ended, or was cancelled
+};
+export function play(root, was, place) {
+  if (matchMedia("(prefers-reduced-motion:reduce)").matches) return;
+  if (!was.rows) return;
+  for (const a of document.getAnimations()) if (a.id === "move") a.cancel(); // else the end of a row would be measured on its way
+  const now = look(root, place, true);
+  for (const { key, x, y } of movesOf(was, now)) run(now.rows.get(key).el, [{ transform: `translate(${x}px,${y}px)` }, { transform: "none" }], TIME.move, "move");
+  for (const [key, r] of now.rows) {
+    const w = was.rows.get(key), from = w ? grownFrom(w.bar, r.bar) : null;
+    if (from !== null) for (const bar of r.el.querySelectorAll(".x-now")) run(bar, [{ transform: `scaleY(${from})` }, { transform: "none" }], TIME.change, "grow");
+    if (!w?.was || !r.icon || w.was.isEqualNode(r.icon) || was.place !== place) continue;
+    run(r.icon, [{ opacity: 0 }, { opacity: 1 }], TIME.change, "icon");
+    const at = ({ left, top }) => `translate(${left}px,${top}px)`;
+    if (w.at.width && w.was.matches("svg")) ghost(w.was, [{ transform: at(w.at), opacity: 1 }, { transform: at(r.at), opacity: 0 }]);
+  }
+}
```

```js task-4-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","th Preact: `main.js`","th Preact: `motion.js` (the small motions, below), `main.js`"],
  ["home/AGENTS.md"," branch.\n\nKeys: `hom"," branch.\n\nMotion: `home/app/motion.js` is the one place that moves an element. `update` in `main.js` keeps what is on the screen (`look`) before a draw, and a layout effect runs `play` after it. The new state is always drawn at once; a motion only shows the way there, with `Element.animate`, only `transform` and `opacity`, under 250 ms (`TIME`), never on the first draw and never with `prefers-reduced-motion`. A row or a token moves (`movesOf`) only when new data changed a group or a column at the same address and width; then its icon changes over, and the newest bar of a strip grows (`grownFrom`). What has gone is drawn once more as `.ghost`, outside `#app`, with no tap and no focus.\n\nKeys: `hom"],
  ["home/app/logic.js","he bucket.\nexport fu","he bucket. now: the work bars of the newest bucket, which grow in when they change (motion.js).\nexport fu"],
  ["home/app/logic.js",": \"\", work: \"\", wait",": \"\", work: \"\", now: \"\", wait"],
  ["home/app/logic.js"," \"base\" : a.tools[i] ? \"work\" : \"quiet\"] += `M${"," \"base\" : !a.tools[i] ? \"quiet\" : i === n - 1 ? \"now\" : \"work\"] += `M${"],
  ["home/app/main.js"," useEffect } from \"."," useEffect, useLayoutEffect } from \"."],
  ["home/app/main.js","taps.js\";\n\nconst roo","taps.js\";\nimport { look, play } from \"./motion.js\";\n\nconst roo"],
  ["home/app/main.js"," : 0);\n};\nconst upda"," : 0);\n};\nlet shot = null; // what is on the screen, as motion.js reads it, before the draws that are on their way; its rows only when new data of Home comes\nconst placeKey = () => hrefOf(state.route) + \" \" + widthNow() + \" \" + innerWidth;\nconst upda"],
  ["home/app/main.js","tch) => {\n  state = ","tch) => {\n  if (state.home && (!shot || (patch.home && !shot.rows))) shot = look(root, placeKey(), !!patch.home);\n  state = "],
  ["home/app/main.js","lls (CSS)\n  useEffec","lls (CSS)\n  useLayoutEffect(() => { const was = shot; shot = null; if (was) play(root, was, placeKey()); });\n  useEffec"],
  ["home/page.js","e)}.x-work{fill:var(--f-run)}.x-wait{f","e)}.x-work,.x-now{fill:var(--f-run)}.x-now{transform-box:fill-box;transform-origin:bottom}.x-wait{f"],
  ["home/page.js","ze:16px}}\n@media(pre","ze:16px}}\n.ghost{position:fixed;z-index:3;top:0;left:0;pointer-events:none}\n@media(pre"],
  ["home/server.js","ews.js\", \"main.js\"];","ews.js\", \"motion.js\", \"main.js\"];"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/motion.test.js home/list.test.js && node home/layout-check.mjs --require`

## Task 5
**The lamp glows, and what opens eases in**

**Exists because:** a peek, a dialog or an open row that is suddenly there gives no hint of where it came from, and the lamp says which tracks work now.

**Model:** sonnet

**Files:** `home/AGENTS.md`, `home/app/main.js`, `home/app/motion.js`, `home/layout-check.mjs`, `home/motion.test.js`, `home/page.js`

**Interfaces:** Takes `look(root, place, rows)`, `play(root, was, place)`, `run`, `ghost` and `TIME` of `home/app/motion.js` (Task 4). Gives:
- `look(root, place, rows, leaves)`: `leaves` is true for a draw that closes the open track; then it keeps a copy of the peek, because Preact takes the parts out of an element that it removes.
- Motions with the ids `peek`, `ghost`, `dialog` and `open`.
- The keyframes `horb` and `hglow` in `home/page.js`: the lamp of a track that works or wraps up. The colour animation `hcyc` and the start style of `.dlg`, which also ran on the first paint, are gone.

**Steps, test first:**

1. Notes. Pattern: Task 4. The dialog's place is itself a transform, so its motion starts from the computed one. The copy of a peek stands outside `#app`, is inert and is removed at the end.
2. Put in the tests, from the worktree root:

```sh
awk '/^```diff task-5-tests$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
```

```diff task-5-tests
diff --git a/home/layout-check.mjs b/home/layout-check.mjs
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -564,3 +564,3 @@ async function main() {
     // Motion: a track that comes to need the person goes to its new place; the end is the same with and without motion, and only transform and opacity move.
-    const seenNow = "(() => { window.__runs = []; const f = Element.prototype.animate; if (!f.__ours) { Element.prototype.animate = function (frames, o) { __runs.push({ id: o.id, ms: o.duration, row: this.dataset?.row ?? null, css: [...new Set(frames.flatMap(Object.keys))].join() }); return f.call(this, frames, o); }; Element.prototype.animate.__ours = true; } window.__first = document.getAnimations().filter((a) => a.id).length; })()";
+    const seenNow = "(() => { window.__runs = []; const f = Element.prototype.animate; if (!f.__ours) { Element.prototype.animate = function (frames, o) { __runs.push({ id: o.id, ms: o.duration, row: this.dataset?.row ?? null, empty: this.matches('.ghost.track:not(:has(.tabs))'), css: [...new Set(frames.flatMap(Object.keys))].join() }); return f.call(this, frames, o); }; Element.prototype.animate.__ours = true; } window.__first = document.getAnimations().filter((a) => a.id).length; })()";
     const spots = "JSON.stringify([...document.querySelectorAll('.hrow, .ftok')].map((e) => { const b = e.getBoundingClientRect(); return [e.dataset.row, Math.round(b.left), Math.round(b.top)]; }))", ends = {};
@@ -587,2 +587,16 @@ async function main() {
     }
+    // What opens eases in, what closes slides out, the working lamp glows; and not one of them with reduced motion.
+    for (const reduced of [false, true]) {
+      await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }] });
+      const runs = async (what, id) => { await new Promise((r) => setTimeout(r, 60)); const ids = await run("__runs.splice(0).map((r) => r.id + (r.ms < 250 ? '' : ' too long')).join()"); if (ids !== (reduced ? "" : id)) lines.push("motion: " + what + (reduced ? ", reduced motion" : "") + " ran '" + ids + "'"); await until("!document.querySelector('.ghost') && document.getAnimations().every((a) => !a.id)"); if (await run("!!document.querySelector('.ghost') || document.documentElement.scrollWidth > innerWidth")) lines.push("motion: something is left over after " + what); };
+      await go("/start?repo=/r/forge", "!!document.querySelector('.dlg form.start')"); await run(seenNow); if (await run("__first")) lines.push("motion: a dialog that the address opens moves on the first draw");
+      await go("/?peek=/w/feat-x", "!!document.querySelector('.track.peek .tabs')"); await run(seenNow); if (await run("__first")) lines.push("motion: a peek that the address opens moves on the first draw");
+      await tap("Escape"); await sure("Escape closes the peek at once", "!document.querySelector('#app .track')"); if (await run("__runs.some((r) => r.empty)")) lines.push("motion: the peek that slides out is empty"); await runs("the peek that closes", "ghost");
+      await tap(" "); await sure("the peek", "!!document.querySelector('#app .track.peek')"); await runs("the peek that opens", "peek"); await tap("Escape"); await runs("the peek that closes again", "ghost");
+      await run("document.querySelector(\"[data-row*='c6'] [data-open]\").click()"); await sure("the open part", "!!document.querySelector('.hopen')"); await runs("the open part", "open");
+      await run("document.querySelector('.htop a[data-start]').click()"); await sure("the dialog", "!!document.querySelector('.dlg')"); await runs("the dialog", "dialog");
+      const mid = await run("(() => { const b = document.querySelector('.dlg').getBoundingClientRect(); return Math.abs(b.left + b.right - innerWidth) < 2 && Math.abs(b.top + b.bottom - innerHeight) < 2; })()"); if (!mid) lines.push("motion: the dialog does not end in the middle");
+      await tap("Escape"); await sure("the dialog closes", "!document.querySelector('.dlg')");
+      const lamp = await run("getComputedStyle(document.querySelector('.hph .now.g-work')).animationName + ' ' + getComputedStyle(document.querySelector('.hph .now.g-needs')).animationName"); if (lamp !== (reduced ? "none none" : "horb none")) lines.push("motion: the lamps have " + lamp);
+    }
     await send("Emulation.setEmulatedMedia", { features: [] });
diff --git a/home/motion.test.js b/home/motion.test.js
--- a/home/motion.test.js
+++ b/home/motion.test.js
@@ -5,2 +5,3 @@ import { movesOf, grownFrom, TIME } from "./app/motion.js";
 import { traceOf } from "./app/logic.js";
+import { CSS } from "./page.js";
 
@@ -36 +37,10 @@ test("each motion is under 250 ms and changes only transform and opacity; with r
 });
+
+test("the animations of the CSS change only transform and opacity too, and a lamp glows only while an agent works", () => {
+  const frames = [...CSS.matchAll(/@keyframes ([\w-]+)\{((?:[^{}]*\{[^{}]*\})+)\}/g)];
+  assert.ok(frames.length >= 4);
+  for (const [, name, body] of frames) for (const [, css] of body.matchAll(/\{([^{}]*)\}/g)) for (const part of css.split(";").filter(Boolean)) assert.match(part.trim(), /^(transform|opacity):/, name);
+  const lamps = [...CSS.matchAll(/([^{}]*\.now[^{}]*)\{([^{}]*)\}/g)].filter(([, , css]) => css.includes("animation:")).map(([, sel]) => sel.trim());
+  assert.deepEqual(lamps, [".hph .now.g-work", ".hph .now.g-wrap::before"]);
+  assert.ok(!CSS.includes("@starting-style{.dlg")); // it ran on the first paint of /start too
+});
```

3. Run the Verify command. It fails.
4. Put in the code:

```sh
awk '/^```diff task-5-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | git apply
awk '/^```js task-5-code$/{p=1;next} /^```$/{p=0} p' docs/plans/2026-12-22-home-floor.md | node --input-type=module
```

```diff task-5-code
diff --git a/home/app/main.js b/home/app/main.js
--- a/home/app/main.js
+++ b/home/app/main.js
@@ -49,3 +49,4 @@ const placeKey = () => hrefOf(state.route) + " " + widthNow() + " " + innerWidth
 const update = (patch) => {
-  if (state.home && (!shot || (patch.home && !shot.rows))) shot = look(root, placeKey(), !!patch.home);
+  const rows = !!(patch.home || shot?.rows), leaves = !!(shot?.leaves || (patch.route && !openOf(baseOf(patch.route))));
+  if (state.home && (!shot || (rows && !shot.rows) || (leaves && !shot.leaves))) shot = look(root, shot?.place ?? placeKey(), rows, leaves); // two updates can be one draw
   state = { ...state, ...patch };
diff --git a/home/app/motion.js b/home/app/motion.js
--- a/home/app/motion.js
+++ b/home/app/motion.js
@@ -20,3 +20,8 @@ const rowsIn = (root) => new Map([...root.querySelectorAll(".hrow[data-row], .ft
 }));
-export const look = (root, place, rows) => ({ place, rows: rows ? rowsIn(root) : null });
+// track: one is drawn, beside the list or alone. peek: it is the one beside the list. leaves: this draw closes it, so a copy is kept (Preact takes the parts out of what it removes), and how far its parts are scrolled. dialog: one is open. open: the row whose open part is drawn.
+const TOPS = ".tbd, .tpane, .clog";
+export const look = (root, place, rows = false, leaves = false) => {
+  const peek = root.querySelector(".track.peek");
+  return { place, rows: rows ? rowsIn(root) : null, track: !!root.querySelector(".track"), peek: !!peek, leaves, copy: leaves && peek ? peek.cloneNode(true) : null, tops: leaves && peek ? [...peek.querySelectorAll(TOPS)].map((e) => e.scrollTop) : [], dialog: !!root.querySelector(".dlg"), open: root.querySelector(".hopen")?.closest("[data-row]").dataset.row };
+};
 
@@ -31,2 +36,7 @@ export function play(root, was, place) {
   if (matchMedia("(prefers-reduced-motion:reduce)").matches) return;
+  const { peek, dialog, open } = look(root, place), aside = { transform: "translateX(100%)" }, here = { transform: "none" };
+  if (peek && !was.peek && !was.track) { document.querySelector(".ghost.track")?.remove(); run(root.querySelector(".track.peek"), [aside, here], TIME.move, "peek"); }
+  if (was.copy && !root.querySelector(".track")) { ghost(was.copy, [here, aside]); was.copy.querySelectorAll(TOPS).forEach((e, i) => { e.scrollTop = was.tops[i]; }); }
+  if (dialog && !was.dialog) { const el = root.querySelector(".dlg"), at = getComputedStyle(el).transform.replace("none", ""); run(el, [{ transform: "translateY(8px) " + at, opacity: 0 }, { transform: at || "none", opacity: 1 }], TIME.change, "dialog"); } // its place is a transform of its own
+  if (open !== undefined && open !== was.open) run(root.querySelector(".hopen"), [{ transform: "translateY(-4px)", opacity: 0 }, { transform: "none", opacity: 1 }], TIME.change, "open");
   if (!was.rows) return;
```

```js task-5-code
import { readFileSync, writeFileSync } from "node:fs";
// [file, old text, new text]: old text is in the file once. With a fourth text: all from old text up to that text goes.
const edits = [
  ["home/AGENTS.md","wnFrom`). What has g","wnFrom`). A peek slides in and out, and a dialog and the open part of a row ease in, only when they were not there before. The one endless motion is the glow of the current phase's lamp while an agent works (`horb`, `hglow` in `page.js`) with the bars of its icon. What has g"],
  ["home/page.js","keyframes hcyc{50%{background:var(--f-run)}}@keyfram","keyframes hglow{50%{opacity:1}}@keyfram"],
  ["home/page.js","r(--f-run)}.hph .now","r(--f-run);animation:horb 4.8s ease-in-out infinite}.hph .now"],
  ["home/page.js","ow.g-wrap{background","ow.g-wrap{position:relative;background"],
  ["home/page.js","r(--f-run);animation:hcyc 4.8s ease","r(--f-run)}.hph .now.g-wrap::before{content:\"\";position:absolute;inset:0;border-radius:inherit;background:var(--f-run);opacity:0;animation:hglow 4.8s ease"],
  ["home/page.js","ze:16px}}\n.ghost{pos","ze:16px}}\n.hm.pk{overflow:clip}.ghost{pos"],
  ["home/page.js","vents:none}\n@media(p","vents:none}.ghost.track{left:auto;right:0;width:410px;height:100dvh;color:var(--f-ink);font:400 13px/1.4 var(--f-body)}.ghost .i{stroke-width:2}\n@media(p"],
  ["home/page.js"," *::before{animation"," *::before,:is(.hm,.hrows) *::after{animation"],
  ["home/page.js","r(--f-run)}.tph .g-s","r(--f-run);animation:horb 4.8s ease-in-out infinite}.tph .g-s"],
  ["home/page.js","60px #0008;transition:opacity .15s,translate .15s}\n@starting-style{.dlg{opacity:0;translate:0 8px}}\n.dlg.small","60px #0008}\n.dlg.small"],
  ["home/page.js","}\n.still *{transitio","}\n.still *,.still *::before,.still *::after{transitio"],
];
for (const [file, old, next, end] of edits) {
  const text = readFileSync(file, "utf8"), at = text.indexOf(old), to = end === undefined ? at + old.length : text.indexOf(end, at + old.length);
  if (at < 0 || to < 0 || text.indexOf(old, at + 1) >= 0) throw new Error(file + ": not found once: " + old);
  writeFileSync(file, text.slice(0, at) + next + text.slice(to));
}
```

5. Run the Verify command, then `node --test home/*.test.js` (no test fails; one is a known `todo`) and `node home/layout-check.mjs --require` (exit 0).

**Verify:** `node --test home/motion.test.js && node home/layout-check.mjs --require`

## Not in this plan

- Any change of the engine or of what the server sends. No field was missing, so there is no pass-through.
- Drag and drop between the columns.
- New sounds, and a second colour theme.
- A Floor on a phone or in a narrow window.
- Moving dashes on the lines of the Floor, as the mockup has: the one endless motion is the glow of the lamp and the bars of the working icon.
