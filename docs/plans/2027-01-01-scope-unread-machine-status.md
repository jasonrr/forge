# Scope Home's status when a linked machine is not read

**Goal:** when this machine is read well and a linked machine is not, Home shows what it knows, says "on this machine" where it has nothing, and marks each count that can be higher with a plus. A failed read of this machine keeps every "Can't tell".

**Design:** `docs/decisions/2027-01-01-scope-unread-machine-status.md`

**Branch:** `feat/keep-home-s-local-status-clear-when-a-li`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs --require`

Followed: `home/docs/lists.md` ("What is missing or off", "Rows of other machines"), `docs/decisions/2026-12-25-web-home-rex-adapter.md` PR 3, and the lesson in `docs/learnings/home.md` that a new way to be unknown must reach every text that says "nothing".

## Task 1

**Separate an unread linked machine from a failed local read**

**Exists because:** `unsure` mixes the two, so a laptop that sleeps makes the whole Home say "Can't tell".

**Model:** sonnet

**Files:** `home/app/logic.js`, `home/app/views.js`, `home/states.js`, `home/states.test.js`, `home/list.test.js`, `home/layout-check.mjs`, `home/page.js` (only if a text is cut), `home/docs/lists.md`, `docs/decisions/2026-12-25-web-home-rex-adapter.md`.

**Interfaces** (`logic.js`, pure, no DOM): `unsure(home)` is now about this machine only. `partial(home)` returns null or the words "Counts may leave out work of mini"; it is null while `unsure` is not. `atLeast(n, home)` returns `n`, or `n + "+"` while `partial` holds. `countSay(view, repo, home, backlogs)` is `countOf` as the page draws it. `countOf` still returns a number or null.

**Steps:**

1. Tests first. In `home/states.test.js`, "where: Home never says that nothing is there when it cannot know": keep each local "gh failed" expectation as it is, and replace the two `far` assertions with the scoped texts: Home by repository has headings with `idle` "Idle on this machine"; by status the `none` texts are "Nothing on this machine needs you." and "No agent is working on this machine."; `needs: true` is `quiet` with "Nothing on this machine needs you."; Done is `nodone` with "Nothing from this machine was merged this week." and, for `/r/b`, "Nothing from this machine was merged in b this week."; `needsSay(0, far.home)` is `["0+", "Counts may leave out work of mini"]`; `countOf` is 0 and `countSay` is "0+" for home and done; `countSay("backlog", …)` has no plus. Add: the same home with `countKnown: false, warns: ["gh failed"]` gives exactly the local "Can't tell" texts, `partial` null and no plus.
   In `home/states.js`, `WHERE_DATA["another machine cannot be read"]` becomes `{ home: null, backlog: "noissues", done: "nodone" }` with the comment `// this machine is read: the texts name it (partial)`.
   In `home/list.test.js`, in "a machine that is not read in full": "Its work is not shown." becomes "Its activity is not available."; `needsSay(0, home)` is `["0+", "Counts may leave out work of mini"]`; `countOf("done", null, home)` is 0; keep the loop that refuses the unscoped texts, with the pattern `/Nothing needs you|No agent is working\.|Idle(?! on this machine)/`. Assert there too that the local row "wrap" is drawn for the plain list.
   Add one test, "a machine that answers again: the line, the plus and the scope go", with the real `makeMachines` from `./machines.js` (`links: [{ name: "mini", url: "https://mini.example" }]`, a `read` that throws `Object.assign(new Error(), { name: "TimeoutError" })` while a flag is set and else returns `{ loaded: true, countKnown: true, repos: [], lanes: [] }`, and a `now` in the test's hands). Walk: fail → `await refresh(() => {}, true)` → draw: one `hwarn` that names mini, no `hnil` of kind `unknown`, "Needs you 0+", rail and heading texts scoped; then recover → draw: no `hwarn`, "Needs you 0", heading "Idle"; then an old row: a good read with one work row, then a failure → the row is still drawn with "· mini, old", and the line says "Its rows are old".
   Add one test for searches and filters with the unread machine: no match by text gives `nomatch`, title `No tracks on this machine match “zzz”`, act "Clear the search"; by a filter, `No track on this machine matches.` and "Clear filters"; a text that matches a local row gives the row; the result line reads "1 of 2+ tracks".
   Add to the repository picker: with the unread machine each choice's `aria-label` is like "a, 1+ working, 0+ need you".
   Change the test near line 106 that expects no result line on Done with an unread machine (`total(...)` 0): it now has one, "1+ tracks"; give it a second case, `countKnown: false`, that still has none. Assert the hover text: with the unread machine, the rail number, the phone bar number, the result line, the Needs you link and the Floor's "this week" each have `title` "Counts may leave out work of mini", and none has it after the recovery. Assert that a heading with no root (an idle row of a second, well read machine in a repository that is not here) says "Can't tell" while mini is unread and "Idle" when it is read. Assert that a kept needs row counts as "1+".
2. `home/app/logic.js`:

   ```js
   // Why Home cannot know what is on this machine (a gh that failed, a run list that is not complete), or null. Then no text says that nothing is.
   export const unsure = (home) => (home && !home.countKnown ? home.warns[0] ?? (home.loaded ? "a read failed" : "Home is still loading") : null);
   // This machine is read and a linked one is not, or not in full: what the counts leave out, or null. Then a text that says nothing is there names this machine, and a count has a plus.
   export const partial = (home) => {
     const names = unsure(home) === null ? (home?.machines ?? []).filter((m) => m.why || m.note || m.reading || m.old).map((m) => m.name) : []; // old with no why: nobody had a page open, and the next read is on its way
     return names.length ? `Counts may leave out work of ${names.join(", ")}` : null;
   };
   export const atLeast = (n, home) => (partial(home) === null ? n : n + "+");
   ```

   `needsSay`: when `unsure` is null, return `[String(atLeast(n, home)), partial(home)]`; the rest is unchanged. After `countOf`:

   ```js
   // countOf as it is drawn. The Backlog is of this machine only, so it never has a plus.
   export const countSay = (view, repo, home, backlogs) => { const n = countOf(view, repo, home, backlogs); return n === null || view === "backlog" ? n : atLeast(n, home); };
   ```

   `machineSays`: " Its work is not shown." becomes " Its activity is not available.".
   `screenOf`: `const here = partial(home) !== null;`. Titles when `here`: `No tracks on this machine match “${at.q}”`, `No track on this machine matches.`, `Nothing from this machine was merged${where} this week.`, `Nothing on this machine needs you.`. Pass `here` to `byStatus` and `byRepo` after `why`. `byStatus` `none`: "Nothing on this machine needs you." and "No agent is working on this machine.". `byRepo` `idle`: `why !== null` gives "Can't tell"; `here` gives "Idle on this machine" for a group with a `root` and "Can't tell" for one without (that repository is not on this machine); else "Idle".
3. `home/app/views.js`: use `countSay` for the numbers in `ViewRail`, `ViewBar`, the Floor's "this week" and `total` in `Lists`. In `Repos`, the working number is `atLeast(working, home) || (why ? "?" : "0")` in the label and the same with `""` in the column. Each of those numbers (`.num` in both bars, `.hresult`, the Floor's `small`) gets `title=${partial(home)}`, except on the Backlog, whose number has no plus. Drop imports that are no longer used.
4. `home/docs/lists.md`: in "What is missing or off" say that it holds for a failed read of this machine; in "Rows of other machines" replace "Until it is read in full Home does not know what needs the person: …(`unsure`)." with the new rule (`partial`, `atLeast`, `countSay`): known counts have a plus, empty texts name this machine, and a failed local read wins. Under the title of `docs/decisions/2026-12-25-web-home-rex-adapter.md` add `> Superseded in part (2027-01-01): a linked machine that is not read no longer makes the counts and empty states say "Can't tell"; see 2027-01-01-scope-unread-machine-status.md.`
5. `home/layout-check.mjs`, `machinesWalk`: after its loop, set `seeded.hooks.machine` to `{ loaded: true, countKnown: false, warns: ["a read failed"], repos: [], lanes: [] }` and open `/` at 390 and 1280 px and `/?view=floor` at 1280 px. At each, `.hwarn[data-machine]` is there, a `.hcnt` with the text "Idle on this machine" is there, each such `.hcnt` and its `.hb`/`.hplus` lie inside their line (`.hgh`, `.fhd`) and its text is not cut (`scrollWidth <= clientWidth`), and `overlaps` finds nothing. Save a picture as the loop does.
6. Run `node --test home/*.test.js` and `node home/layout-check.mjs --require`, and look at the Floor and the phone list with "Idle on this machine" in a heading: it must not be cut or push the button out. Fix a cut text in `home/page.js` with CSS only.

**Verify:** `node --test home/states.test.js home/list.test.js home/app.test.js`
