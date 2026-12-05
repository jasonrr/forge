# Backlog shows every label and filters by label

**Goal:** the Backlog tab of Home shows every label of an issue and filters the list by label (AND), and the Backlog lane on Home shows every label in its grey text.

**Design:** `docs/decisions/2026-12-05-backlog-labels.md`

**Branch:** `feat/backlog-labels`

**Verify the whole feature:** `node --test herdr/mods/forge/model.test.js && bash hooks/glossary.test.sh herdr`

Context for every task:

- All code is in `herdr/mods/forge/`. `model.js` holds pure functions and is tested by `model.test.js` (`node:test`, flat `test("…", () => { assert… })`, imports from `"./model.js"` on lines 6 and 7). `main.js` is the view; it cannot run under Node (it imports Herdr's runtime), so tests read its source text, as the tests at `model.test.js` lines 517 and 696 to 704 do (`readFileSync(new URL("./main.js", import.meta.url), "utf8")`).
- `docs/learnings.md`, forge-home (PR #29): a model function that `main.js` calls but does not import throws only at render, and no check sees it. Every function a task adds to `main.js` must be on the import line (`main.js` line 8).
- `docs/learnings.md`, herdr-work-panel (PR #11): a flex child keeps its content width unless it has `min_w(0)`; a cell made with `cell(w, el)` has a fixed width and `flex_none()`.
- `bash hooks/glossary.test.sh herdr` fails on a retired word in new text or names. Do not use these words in code, comments or UI text: level, tier, host, park, shelf, shelve, hand-off, implementer, ledger, builder.
- No AI attribution in any commit message.

## Task 1
**Label functions in the model, and every label in the Home lane**

**Exists because:** the filter and the counts must be testable, and `main.js` cannot run in a test; without this task the Home lane still shows one word from `kind()`.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/model.test.js`.

**Interfaces it gives to Task 2:** three exported functions in `model.js`: `labelNames(issue)` returns a list of strings; `withLabels(issues, picked)` returns a list of issues; `labelCounts(issues)` returns a list of `[name, count]` pairs.

**Steps, test first:**

1. In `herdr/mods/forge/model.test.js`, add `labelNames, withLabels, labelCounts` to the import from `"./model.js"` on line 7 (the line that already imports `kind`). Then add these tests at the end of the file:

```js
test("labelNames: every label of an issue, in its own order", () => {
  assert.deepEqual(labelNames({ labels: [{ name: "bug" }, { name: "ready-for-agent" }] }), ["bug", "ready-for-agent"]);
  assert.deepEqual(labelNames({ labels: ["bug", { name: "" }, null] }), ["bug"]);
  assert.deepEqual(labelNames({}), []);
  assert.deepEqual(labelNames(null), []);
});

test("withLabels: keeps the issues that have every picked label", () => {
  const a = { number: 1, labels: [{ name: "bug" }, { name: "ready-for-agent" }] }, b = { number: 2, labels: [{ name: "bug" }] }, c = { number: 3, labels: [] };
  assert.deepEqual(withLabels([a, b, c], []), [a, b, c]);
  assert.deepEqual(withLabels([a, b, c], ["bug"]), [a, b]);
  assert.deepEqual(withLabels([a, b, c], ["bug", "ready-for-agent"]), [a]);
  assert.deepEqual(withLabels([a, b, c], ["wontfix"]), []);
});

test("labelCounts: each label with its count, most used first, then by name", () => {
  const issues = [{ labels: [{ name: "bug" }, { name: "ready-for-agent" }] }, { labels: [{ name: "bug" }, { name: "bug" }] }, { labels: [{ name: "enhancement" }] }, { labels: [] }];
  assert.deepEqual(labelCounts(issues), [["bug", 2], ["enhancement", 1], ["ready-for-agent", 1]]);
  assert.deepEqual(labelCounts([]), []);
});

test("backlogRow: the meta shows every label", () => {
  const now = 1_000_000_000_000, createdAt = new Date(now - 5 * 86400000).toISOString();
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [{ name: "bug" }, { name: "ready-for-agent" }], createdAt }, now).meta, "bug · ready-for-agent · 5d");
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [{ name: "enhancement" }], createdAt }, now).meta, "enhancement · 5d");
  assert.equal(backlogRow({ number: 9, title: "[p2] t", url: "u", labels: [], createdAt }, now).meta, "agent · 5d");
  assert.equal(backlogRow({ number: 9, title: "t", url: "u", labels: [], createdAt }, now).meta, "5d");
});
```

2. Run `node --test herdr/mods/forge/model.test.js`. It must fail (the three names are not exported).

3. In `herdr/mods/forge/model.js`, directly after the function `kind` (it ends near line 51), add:

```js
// Every label name of an issue, in the issue's own order. A label arrives as {name} or as a plain string.
export function labelNames(issue) {
  return (issue?.labels ?? []).map((l) => (typeof l === "string" ? l : l?.name)).filter(Boolean);
}
// The issues that have every picked label. No picked label: all of them.
export function withLabels(issues, picked) {
  return picked.length ? issues.filter((i) => { const names = labelNames(i); return picked.every((p) => names.includes(p)); }) : issues;
}
// [name, count] for each label of these issues, most used first, then by name.
export function labelCounts(issues) {
  const counts = new Map();
  for (const i of issues) for (const n of new Set(labelNames(i))) counts.set(n, (counts.get(n) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}
```

4. In `herdr/mods/forge/model.js`, in `backlogRow` (near line 522), replace the line

```js
  const k = kind(i) ?? (isAgentIssue(i) ? "agent" : null);
```

with

```js
  const k = labelNames(i).join(" · ") || (isAgentIssue(i) ? "agent" : null);
```

Change nothing else in `backlogRow`. Do not change or remove `kind`: `branchFor`, `sandboxedLine` and `main.js` still call it. The existing test "backlogRow: an open issue as a dense row" stays as it is and still passes.

5. Run `node --test herdr/mods/forge/model.test.js`. Every test must pass.

**Verify:** `node --test herdr/mods/forge/model.test.js`

## Task 2
**The Backlog tab: a LABELS column and a row of label buttons**

**Exists because:** this is the request: the Backlog tab shows one tag per issue and cannot filter by a label.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/model.test.js`.

**Interfaces it takes from Task 1:** `labelNames(issue)`, `withLabels(issues, picked)`, `labelCounts(issues)` exported by `herdr/mods/forge/model.js` (signatures in Task 1's code; already on `main` of this branch when this task starts).

**Steps, test first:**

1. In `herdr/mods/forge/model.test.js`, add this test at the end of the file (`readFileSync` is already imported on line 3):

```js
test("the Backlog tab shows every label and filters by label", () => {
  const src = readFileSync(new URL("./main.js", import.meta.url), "utf8");
  const imports = src.split("\n").find((l) => l.includes('from "./model.js"'));
  for (const name of ["labelNames", "withLabels", "labelCounts"]) { assert.match(imports, new RegExp(`\\b${name}\\b`), `${name} is imported`); assert.ok(src.includes(`${name}(`), `${name} is called`); }
  assert.match(src, /this\.labels = \[\]/);
  assert.doesNotMatch(src, /"Bugs"|"Features"|"KIND"/);
});
```

2. Run `node --test herdr/mods/forge/model.test.js`. The new test must fail.

3. In `herdr/mods/forge/main.js` line 8 (the import from `"./model.js"`), add `labelNames, withLabels, labelCounts` to the imported names. Keep `kind` in the import: line 1057 (the Start dialog) still calls it.

4. In the constructor (line 53), directly after `this.filter = "all";` add `this.labels = [];` on the same line, so it reads `this.filter = "all"; this.labels = []; this.shown = 50; …`. `this.labels` is a new field; no other code uses that name. It is the list of picked label names of this Backlog view.

5. In `renderBacklog` (starts near line 707), replace these five lines (709 to 713: the unused `labels` helper, `paused`, `pass`, `rows`, `chips`)

```js
    const labels = (i) => (i.labels ?? []).map((l) => l.name);
    const paused = this.data.issues.filter((i) => pausedBranch(i) !== null && !taken.has(i.number)); // already resumed → it is a track, not a paused issue
    const pass = (i) => this.filter === "all" || (this.filter === "bug" && kind(i) === "bug") || (this.filter === "feature" && kind(i) === "feature") || (this.filter === "agent" && isAgentIssue(i)) || (this.filter === "yours" && i.author?.login === me);
    const rows = this.data.issues.filter((i) => pausedBranch(i) === null && pass(i) && (!q || `#${i.number} ${i.title} ${i.body ?? ""}`.toLowerCase().includes(q)));
    const chips = [["all", "All"], ["bug", "Bugs"], ["feature", "Features"], ["agent", "Created by agents"], ["yours", "Yours"]];
```

with

```js
    const paused = this.data.issues.filter((i) => pausedBranch(i) !== null && !taken.has(i.number)); // already resumed → it is a track, not a paused issue
    const listed = this.data.issues.filter((i) => pausedBranch(i) === null);
    if (listed.length) { const known = new Set(listed.flatMap(labelNames)); this.labels = this.labels.filter((p) => known.has(p)); } // a picked label that no listed issue has any more is dropped; an empty list (still loading) drops nothing
    const pass = (i) => this.filter === "all" || (this.filter === "agent" && isAgentIssue(i)) || (this.filter === "yours" && i.author?.login === me);
    const rows = withLabels(listed.filter((i) => pass(i) && (!q || `#${i.number} ${i.title} ${i.body ?? ""}`.toLowerCase().includes(q))), this.labels);
    const tags = labelCounts(listed).map(([n]) => [n, rows.filter((i) => labelNames(i).includes(n)).length]); // every label of the listed issues, in an order the filter does not change; the count is the rows that stay when that label is picked too
    const chips = [["all", "All"], ["agent", "Created by agents"], ["yours", "Yours"]];
    const toggle = (n) => (cx) => { const at = this.labels.indexOf(n); if (at < 0) this.labels.push(n); else this.labels.splice(at, 1); this.shown = 50; cx.notify(); };
    const tone = (n) => (n === "bug" ? t.blocked : n === "enhancement" || n === "feature" ? t.ansi5 : t.muted);
    const tag = (n) => div().flex_none().px(6).rounded(9).text_size(10.5).bg(tone(n) === t.muted ? t.border : alpha(tone(n), "22")).text_color(tone(n)).child(n); // the neutral pair is the BY cell's: t.border under t.muted
```

6. Two lines below, replace

```js
    const wide = !this.narrow(640); // below this the KIND, FROM and BY columns go, header and rows together
```

with

```js
    const wide = !this.narrow(640), roomy = !this.narrow(900); // below 640 the LABELS and BY columns go, below 900 the FROM column, header and rows together
```

7. In the `row` function: on its first line, remove `k = kind(i), ` so the line reads `const tk = taken.get(i.number), byAgent = isAgentIssue(i);`. Replace the KIND cell line

```js
        .when(wide, (e) => e.child(cell(72, k ? div().px(6).rounded(9).text_size(10.5).bg(k === "bug" ? alpha(t.blocked, "22") : alpha(t.ansi5, "22")).text_color(k === "bug" ? t.blocked : t.ansi5).child(k) : div())))
```

Delete that KIND cell line. Then insert the LABELS cell line below directly after the title cell line (the line that starts `.child(v_flex().flex_1().min_w(0).child(div().truncate().font_medium().child(i.title))`), so the order of a row is ISSUE, TITLE, LABELS, FROM, BY, AGE, Start. The line to insert:

```js
        .when(wide, (e) => e.child(cell(220, h_flex().gap(4).overflow_hidden().children(labelNames(i).map(tag)))))
```

Then, in the next `.when(wide, …)` of the row (it adds the FROM cell `cell(150, …)` and the BY cell `cell(90, …)` in one call), split it in two so FROM depends on `roomy` and BY on `wide`. The FROM cell's and BY cell's own code does not change:

```js
        .when(roomy, (e) => e.child(cell(150, div().truncate().text_size(11).text_color(t.muted).child(tk ? `in track "${tk}"` : from))))
        .when(wide, (e) => e.child(cell(90, div().px(6).rounded(9).truncate().text_size(10.5).bg(byAgent ? alpha(t.accent, "22") : t.border).text_color(byAgent ? t.ansi12 : t.muted).child(byAgent ? "agent" : i.author?.login === me ? "you" : i.author?.login ?? ""))))
```

8. In the returned element, directly after the `.child(this.header(t, "Backlog", [ … ]))` call (it ends with `]))` after the `this.button(t, "home", "Home", …)` line) and before `.when(this.error, …)`, add the row of label buttons:

```js
      .when(tags.length, (el) => el.child(h_flex().px(12).py(6).gap(6).items_center().flex_wrap().border_b(1).border_color(t.border)
        .child(div().text_size(10.5).font_semibold().text_color(t.muted).child("LABELS"))
        .children(tags.map(([n, c]) => this.button(t, `lbl:${n}`, `${n} ${c}`, toggle(n)).when(this.labels.includes(n), (e) => e.bg(t.selection))))
        .when(this.labels.length, (e) => e.child(this.button(t, "lb-clear", "Clear", (cx) => { this.labels = []; this.shown = 50; cx.notify(); }).bg(NONE).text_color(t.ansi12)))))
```

`NONE` is the constant that `link()` (line 562) already uses; `this.button` is defined at line 537. The header's own chip buttons (`...chips.map(…)`) do not change: they now draw three buttons, because `chips` has three entries.

9. In the column header row (the line that holds `cell(72, div().child("KIND"))`), make the order and the conditions match the rows. Replace

```js
          .child(cell(64, div().child("ISSUE"))).when(wide, (e) => e.child(cell(72, div().child("KIND")))).child(div().flex_1().min_w(0).child("TITLE")).when(wide, (e) => e.child(cell(150, div().child("FROM"))).child(cell(90, div().child("BY")))).child(cell(32, div().child("AGE"))).child(cell(56, div())))
```

with

```js
          .child(cell(64, div().child("ISSUE"))).child(div().flex_1().min_w(0).child("TITLE")).when(wide, (e) => e.child(cell(220, div().child("LABELS")))).when(roomy, (e) => e.child(cell(150, div().child("FROM")))).when(wide, (e) => e.child(cell(90, div().child("BY")))).child(cell(32, div().child("AGE"))).child(cell(56, div())))
```

10. In the footer, replace

```js
          .child(div().child(`showing ${Math.min(this.shown, rows.length)} of ${rows.length}`))
```

with

```js
          .child(div().child(`showing ${Math.min(this.shown, rows.length)} of ${rows.length}${this.labels.length ? ` · filter: ${this.labels.join(" + ")}` : ""}`))
```

11. Check by reading: every one of `labelNames`, `withLabels`, `labelCounts`, `kind`, `isAgentIssue`, `pausedBranch` that `main.js` calls is on the line 8 import; the `row` function no longer has `k`, and `renderBacklog` has no `const labels` helper (`this.labels` is the new field); `kind(` is still called at the Start dialog (near line 1057).

12. Run `node --test herdr/mods/forge/model.test.js` (every test passes) and `bash hooks/glossary.test.sh herdr` (prints OK).

**Verify:** `node --test herdr/mods/forge/model.test.js`

## Not in this plan

- A live render of the Backlog tab in the Herdr desktop app. No test can render `main.js`, and a sandboxed run has no Herdr. The human's own session does it before the merge: install the branch's mod, open the Backlog tab, pick one label and then two, make the pane narrower than 900 px and then 640 px.
- On the Home lane, a long list of labels can push the age out of the 240 px grey text. The design accepts this.
- A label filter on the Home lane, an "any of these labels" mode, a saved filter, GitHub's label colours: cut in the design.
