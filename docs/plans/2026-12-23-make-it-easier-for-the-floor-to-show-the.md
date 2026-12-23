# Make it easier for the Floor to show

Goal: in web Home the Floor is offered from a window of 1100 px, stays drawn while a peek is open, and the left rail has a button that makes it icons only or full. Issue #933.

**Design:** `docs/decisions/2026-12-23-make-it-easier-for-the-floor-to-show-the.md`

Branch: `feat/make-it-easier-for-the-floor-to-show-the`

Verify the whole feature (from the repository root, never from inside `home/`): `node --test home/*.test.js && node home/layout-check.mjs --require`

The engine is not touched (`git diff --name-only origin/main...HEAD -- engine` stays empty), so the engine suite is skipped.

Facts every task needs (read `home/AGENTS.md` before any change under `home/`):

- Lines in `home/app/*.js`, `home/page.js` and `home/layout-check.mjs` are very long. Find a place with `grep -n -o '.\{200\}<words>.\{300\}' <file>`, not by reading whole files.
- "The rail" in this plan is the left column of Home's lists: `ViewRail` in `home/app/views.js`, class `.hrail`. "The peek" is a track open beside the list: `section.track.peek`, 410 px, the third column of the grid `.hm.pk`. "The Floor" is `div.floor` inside `main.hlist`; `.hm` has the class `flr` while it is drawn.
- `width` in `drawnOf`, `shownAt` and `Lists` is not the window's px. It is the highest entry of `WIDTHS` (`home/app/logic.js`) that the window reaches, or 0 (`widthAt`). `fits(px)` in `home/app/main.js` throws for a px that is not in `WIDTHS`.
- How "the peek lies over the Floor" is built: the grid keeps its three columns (rail, list, peek 410 px) exactly as today. The Floor keeps the width it has without a peek (`width:calc(100% + 410px)` of its scrolling parent `.hlist`), so its right 410 px are out of sight behind the peek's column, and `.hlist` scrolls sideways to them. Nothing is positioned over anything, so a control of the Floor is in sight or scrolled away, never under the peek, and the slide of the peek (`.ghost.track`) stays as it is. The person sees the Floor at its full size with the peek over its right end.
- Lessons followed (`docs/learnings/home.md`): "A walk asks for the thing itself (the row, by its key), not for a mark on it"; "Wait for the state that the next step needs"; "After a key that scrolls, wait for `scrollend`, not for the number"; "A control that is drawn on one more page needs its answer walked from that page" (the rail also stands beside a lone track); "a control added … is checked in the peek and at 360 px too"; "A tap that draws the page anew at once puts another button under a pointer that has not moved … the second one (`detail` over 1) may press only what the first one hit"; "run each new check once against the old code". Decision followed: `docs/decisions/2026-12-22-home-redesign.md` (the Floor is a switch on Home; a state table ships with its walk).

## Task 1
**The Floor's room no longer depends on the peek, and the rail's rule is a function**

**Exists because:** `drawnOf` takes 410 px from the Floor for an open peek and asks for 1280 px, so the Floor is the list in a usual window; and no code can say whether the rail is forced to icons, which the button of Task 3 must show.

**Model:** sonnet

**Files:** `home/app/logic.js`, `home/app/views.js` (one expression), `home/states.js`, `home/states.test.js`, `home/list.test.js`. Gives Task 2 the new `drawnOf`, and Task 3 `railOf`, `RAIL_PEEK`, `RAIL_FLOOR`.

**Steps, test first:**

1. In `home/states.test.js` change the tests that pin the old numbers (find them with `grep -n -o '.\{80\}\(1336\|1746\|1335\|1745\|410\).\{200\}' home/states.test.js`), so that they state the new rule and fail:
   - The test titled `drawnOf: the Floor has room from 1336 px of window, and from 1746 px beside the peek; …`: new title `drawnOf: the Floor has room from 1100 px of window, with a peek or without; it is always by repository`. `drawnOf` now returns `{ offered, floor, group }` (no `fixed`); adapt the test's own projection. Expect: width 1099 with shape floor → offered false, floor false, group as the address says ("status" in that test's case); width 1100 → offered true, floor true, group "repo"; width 1100 with `peek` set → the same as without; width 2200 with `shape: "list"` → offered true, floor false, the address's group; `view: "backlog"` → offered false.
   - The `shownAt` test: widths are now 0, 1100, 1280, 1512. A window of 1650 → 1512, of 1336 → 1280, of 1280 → 1280, of 1100 → 1100, of 1099 → 0 (no Floor), of 390 → 0. The Floor is drawn at every width from 1100 when the address says `view=floor`, also for `/?view=floor&peek=/w/a`.
   - The `widthAt` expectation: `[99, 1100, 1279, 1280, 1511, 1512]` → `[0, 1100, 1100, 1280, 1280, 1512]`.
   - The invariant `each column of a drawn Floor has room`: `holds: (v) => v.drawn === "list" || v.width - 56 >= FLOOR` (import `FLOOR` from `./app/logic.js` if it is not imported). Replace the line `fails("each column of a drawn Floor has room", drawn((s) => drawnOf({ ...s.at, peek: undefined }, s.width)));` with `fails("each column of a drawn Floor has room", drawn((s) => drawnOf(s.at, s.width + 1044)));` (a Floor drawn in a window with no room): the old fault is none any more, and the rule still needs a proof that it can fail; if the title of the test that holds it names that fault ("a Floor with no room beside the peek"), drop those words from the title. Keep every other `fails(...)` check; if one no longer fails because no resize of the walk crosses a threshold, fix the walk's widths (below), not the check.
   - The walks `VIEWS3` and `FLOOR3`: `resize` in `FLOOR3` must hold a width with the Floor and one without: use `[2200, 1650, 1280, 820, 390]`. `WHERE.width` in `states.js` stays `[2200, 1650, 1280, 820, 390]`. If `seen3.nodes.size` changes, set the asserted product from the new counts and keep the comment's factors true.
   - Add a test `railOf: the rail is icons when the person chose it or the width forces it` with exactly these cases: `railOf({ chosen: "full", width: 1512, floor: true, peek: true })` → `{ slim: false, forced: false }`; `{ chosen: "full", width: 1280, floor: true, peek: false }` → `{ slim: true, forced: true }`; `{ chosen: "full", width: 1100, floor: false, peek: true }` → `{ slim: true, forced: true }`; `{ chosen: "full", width: 1280, floor: false, peek: true }` → `{ slim: false, forced: false }`; `{ chosen: "slim", width: 1512, floor: false, peek: false }` → `{ slim: true, forced: false }`; `{ chosen: "full", width: 0, floor: false, peek: false }` → `{ slim: false, forced: false }`.
2. In `home/list.test.js` (`grep -n '1335\|1336' home/list.test.js`): each `width: 1335` that means "no room for the Floor" becomes `width: 0`; the case `floor({ peek: "/w/x" })` in the `flips` test now expects `["View"]` (the Floor is drawn, so no Group switch). `width: 1336` may stay.
3. In `home/states.js`, table 3: the step `open or close the peek` becomes `["open or close the peek", ["peek"], "The Floor stays under the peek; the list keeps it beside."]`. The step `resize` keeps its fields. Rewrite the comment above `WHERE` where it says "the Floor has room also with a peek, only without one, never" to: "width: the window in px: the full rail beside the Floor, the Floor with the narrow rail, the list alone, a phone."
4. In `home/app/logic.js` replace `FLOOR` and `drawnOf` with:

```js
// What Home draws. width: the highest of WIDTHS that the window reaches. offered: the Floor has room, so the switch is there: FLOOR px beside the narrow rail (56 px), which gives its six columns about 145 px each. An open peek takes no room from it: the Floor stays at its width and the peek hides its right end.
// floor: it is drawn. A Floor that was chosen and has no room is the list, and the address keeps the choice. The Floor is always by repository, so it has no Group switch.
export const FLOOR = 1044;
export function drawnOf(at, width) {
  const offered = at.view === "home" && width - 56 >= FLOOR, floor = offered && at.shape === "floor";
  return { offered, floor, group: floor ? "repo" : at.group };
}
// The rail. chosen: "full" or "slim", the person's choice in this browser. floor: the Floor is drawn. peek: a track is open beside the list. forced: the width leaves no room for the full rail, so the button is off.
export const RAIL_PEEK = 1280, RAIL_FLOOR = 1512; // px of window from which the full rail has room beside a peek, and beside the Floor
export const railOf = ({ chosen, width, floor, peek }) => { const forced = floor ? width < RAIL_FLOOR : !!peek && width < RAIL_PEEK; return { slim: forced || chosen === "slim", forced }; };
```

   and `WIDTHS` with `export const WIDTHS = [...new Set([PEEK_MIN, FLOOR + 56, RAIL_PEEK, RAIL_FLOOR])].sort((a, b) => a - b); // the widths of a window at which another thing is drawn (frameOf, drawnOf, railOf)`. `PEEK_MIN` is declared below `drawnOf` in the file and `WIDTHS` after it: keep `WIDTHS` after both `PEEK_MIN` and the new constants. Change nothing else in `widthAt`, `shownAt`, `frameOf`, `swapped`.
5. In `home/app/views.js`, `Lists`: the one use of `drawn.fixed` (`onHome && !drawn.fixed`) becomes `onHome && !drawn.floor`. `grep -rn 'fixed' home/app home/states.js home/*.test.js` must then show no use of `drawnOf`'s `fixed`.
6. Run the Verify. `home/layout-check.mjs` fails after this task: Task 2 repairs it. Do not run or change it here.

**Verify:** `node --test home/states.test.js home/list.test.js home/app.test.js home/design.test.js`

## Task 2
**The Floor keeps its width behind the peek, and the layout check holds the new widths**

**Exists because:** after Task 1 the Floor is drawn in the 634 px that a peek leaves at 1100 px, so its columns are 77 px wide and its texts lie over each other; and `home/layout-check.mjs` still expects the list in place of the Floor.

**Model:** sonnet

**Files:** `home/page.js` (CSS), `home/layout-check.mjs`, `home/app/main.js` (step 3, and the one guard of step 7), and `home/app/logic.js`, `home/states.test.js`, `home/list.test.js` only if `FLOOR` must be raised (step 5). Takes `drawnOf` of Task 1. The check needs Chrome (`node home/layout-check.mjs --require` exits 1 without it); it takes about a minute.

**Steps, test first:**

1. In `home/layout-check.mjs`, the Floor section (find it with `grep -n 'The Floor. Its switch' home/layout-check.mjs`; it runs to the end of the walks that name `.floor` or `.ftok`). Change the expectations, then run the check and see it fail:
   - The table of `[width, path, want]`, where `want` is four digits (Floor drawn, View switch, Group switch, track): `[390, "/?view=floor", "0000"]`, `[1099, "/?view=floor", "0010"]`, `[1100, "/?view=floor", "1100"]`, `[1280, "/?view=floor", "1100"]`, `[1336, "/?view=floor", "1100"]`, `[1650, "/?view=floor", "1100"]`, `[2200, "/?view=floor", "1100"]`, `[1100, "/?view=floor&peek=/w/feat-x", "1101"]`, `[1650, "/?view=floor&peek=/w/feat-x", "1101"]`, `[2200, "/?view=floor&peek=/w/feat-x", "1101"]`, `[1650, "/?view=list", "0110"]`. Rewrite the comment above it: the switch is there from 1100 px, each column has 145 px, and a peek takes no room from the Floor.
   - The least column width: `narrow >= 145`, message `under 145`. It is measured on `.fcols b`, which keep their width behind the peek.
   - New assertions for each row of the table with a peek and a drawn Floor: (a) `document.querySelector('.floor').getBoundingClientRect().width` is within 1 px of the same number at the same window width without the peek (measure it first at `/?view=floor`); (b) `.hlist` scrolls sideways: `scrollWidth - clientWidth >= 409`; (c) `document.documentElement.scrollWidth <= innerWidth`; (d) the selected token is whole inside the list's box: `.ftok.cur` has `left >= hlist.left` and `right <= hlist.right` (wait for it; the app scrolls it there); (e) `.track.peek` is 410 px wide and ends at `innerWidth`. Run (a) to (e) before the row's `overlaps` and `inPage` calls: `inPage` scrolls each token into view, which now moves `.hlist` sideways too. After those calls, and before the row's picture is written, set `document.querySelector('.hlist').scrollLeft = 0`.
   - A new walk at 1100 px on `/?view=floor`: take `id`, the `data-row` of the `.ftok` whose box has the greatest `left` (a token of the right-most column that has one), and select it with the section's own `toRow` helper (give it a part of `id` that only that row has). Press Space, then wait with the section's `sure` helper for: `.track.peek` is there, and (d) above holds for that token, and `document.elementFromPoint` at the middle of its `.htt` title gives an element inside that token. Press Space again and `sure` that no `.track` is there, the Floor is drawn, and (d) still holds.
   - A new check at 1100 px on `/?view=floor&peek=/w/feat-x`: open the open part of a token as the section already does for its typed-text walk (the token's own control, or Enter's neighbour key that the section uses), wait for `.fopen`, and assert that its box lies inside the box of `.hlist` (`left >= hlist.left` and `right <= hlist.right`), also after `document.querySelector('.hlist').scrollLeft = 410`.
   - The loop `for (let width = 1336; width <= 2300; width += 60)` starts at 1100. The loop `for (const width of [1336, 1650])` (every token selected) becomes `[1100, 1336, 1650]`.
   - `the Floor with no room is the list`: its `size(1280, 900)` becomes `size(1099, 900)`.
   - `Space on the Floor`: it expects `floorNow === '0001'`; it becomes `'1101'`. The next check (`the Floor after the peek, with its row`) stays.
   - The double-click walk after it (`a click on a title of the Floor` expects `.track` and `.hrow`): the Floor now stays and no `.hrow` is drawn, so rewrite its three lines. Take the point `p = await mid(".ftok[data-row*='c9'] .htt")` at 1650 px, `clickAt(p, 1)`, and `sure` that `!!document.querySelector('.track.peek') && !!document.querySelector('.floor')`. The point must now be over the peek (assert `document.elementFromPoint(p.x, p.y).closest('.track')` is not null; if c9's title is not in the peek's 410 px at 1650, use the token with the greatest `left` instead, and say so in the comment). Wait until a `button` or `a` of the peek is at a point `q` inside the peek (take the first visible `.track button:not(:disabled)` and its middle as `q`), then `clickAt(q, 2)` and assert `__sent === 0`, `__posts` is unchanged and the address still has `peek`: the second click of a double click presses nothing in the peek. Then `clickAt(q, 1)` on a button that submits (a `.track form button`, if the seed's track has one; else leave this last step out and say so in the comment) and `sure` that `__sent === 1`. Delete the lines that use `other`. Rewrite the comment above the walk: the peek may stand there now, with its button under the pointer.
   - The focus and caret walk `for (const width of [1280, 1650])` that expects no `.floor` at 1280: use `[1099, 1650]`.
   - In the peek section (`The peek at each kind of width`) change nothing: it opens the peek on the list.
2. In `home/page.js` replace the last rule line of the Floor's CSS, `@media(max-width:1511px){.hm.flr{…}.flr{${SLIM}${ALSO}}}@media(max-width:1921px){.hm.flr.pk{…}.flr.pk{${SLIM}${ALSO}}}`, with:

```css
@media(max-width:1511px){.hm.flr{grid-template-columns:56px minmax(0,1fr)}.hm.flr.pk{grid-template-columns:56px minmax(0,1fr) 410px}.flr{${SLIM}${ALSO}}}
.flr.pk .floor{align-self:flex-start;width:calc(100% + 410px)}.flr.pk .fhint{display:none}.flr.pk>.track{position:relative;z-index:3;box-shadow:-10px 0 18px -14px var(--f-ink)}
.flr.pk .fopen{position:sticky;left:12px;justify-self:start;width:min(820px,calc(100cqw - 24px))}
```

   The last rule keeps the open part of a token (`.fopen`, 820 px at most) inside the part of the list that is in sight: `.hlist` is the container `hlist` already, so `100cqw` is its visible width. The track is positioned so that its shadow is painted over the Floor's tokens and the sticky column heads, and under the dialogs (z-index 4).

   `.hlist:has(.floor)` is a flex column with `overflow:auto` and no padding, so `100%` is the list's width and the extra 410 px scroll sideways. If the shadow colour reads wrong in a picture (step 4), use the colour of another shadow of `page.js`; add no new custom property.
3. The selected token must come into view sideways. `home/app/main.js` already runs `root.querySelector(".cur")?.scrollIntoView({ block: "nearest" })` when the peek opens or its track changes (the `useEffect` with `[at?.path, !!at && !!home, floor]`), and `mark` does the same on a move; `inline` defaults to `nearest`. Change `main.js` only if assertion (d) fails: then add what makes it pass in those two places and nowhere else.
4. Run `node home/layout-check.mjs --require --shots /tmp/floor-shots` and open `/tmp/floor-shots/floor-1100.png`, `floor-1100-peek.png` and `floor-1650-peek.png` with the Read tool. Check by eye: at 1100 the six column heads are whole, a token's two title lines and its status line do not touch another token, and with the peek the Floor's columns have the same width as without it. Fix what is wrong in the CSS of the Floor only.
5. If the check reports two texts of a token over each other, or a column under 145 px, at 1100 px and no CSS fix of step 4 clears it: raise `FLOOR` in `home/app/logic.js` in steps of 12 (2 px a column) to the least value that is clean, set the table's widths of step 1 and the numbers in `home/states.test.js` and `home/list.test.js` to match (`FLOOR + 56` is then a threshold of its own in `WIDTHS`), and say the number in your report.
6. Run each new assertion once against the old CSS (`git stash` is forbidden here: comment the `.flr.pk .floor…` line of step 2 out, run, restore) and see (a) fail.
7. The second click of a double click. In `home/app/main.js` the guard `if (e.detail > 1 && on !== hit && on?.closest("[data-row]"))` stops a second click from pressing a button of another row that the first click put under the pointer. A click on a title of the Floor's right columns now puts the peek there, so the guard must hold for the peek's buttons too: change `on?.closest("[data-row]")` to `on?.closest("[data-row], .track")`, and add to its comment "or a button of the peek that opened there". In the walk (step 1): first make this walk fail against the unchanged guard, then change the guard.

**Verify:** `node --test home/states.test.js home/list.test.js home/app.test.js && node home/layout-check.mjs --require`

## Task 3
**A button in the rail makes it icons only or full**

**Exists because:** the rail goes to icons only by a rule of width; the person cannot take its 176 px for the list.

**Model:** sonnet

**Files:** `home/app/main.js`, `home/app/views.js`, `home/app/icons.js` (only if an icon is added), `home/page.js`, `home/list.test.js`, `home/layout-check.mjs`. Takes `railOf` from Task 1 (`import` it in `views.js`).

**Steps, test first:**

1. Tests in `home/list.test.js`, beside the `flips` test, with the file's own helpers `floor(...)` and `page(...)`: they return the drawn vnodes, not a string, so find the root (`class` starts with `hm`) and the button (`class` is `hrb`) in them as the neighbouring tests find theirs, and assert on their `props`. `Lists` takes a new prop `rail` (`"full"` by default, or `"slim"`). For a case with a track, pass `track` as `home/app.test.js` does where it draws `Lists` with a peek (`grep -n 'frame: "peek"' home/app.test.js`): `{ frame: "peek" or "page", route: routeOf("/?peek=/w/feat-x"), under: "/", screen: { kind: "track" }, data }`, with `data` built as that test builds it; if `list.test.js` has no such fixture, write these two cases in `home/app.test.js` beside that test instead. In the list below, "no `disabled`" means `props.disabled` is `false`, and "disabled" means it is `true`.
   - `rail: "slim"` at `width: 1512` on the list: the root is `class="hm slim"`, and the rail holds `<button type="button" class="hrb" data-rail-to="full" aria-label="Show the full rail" aria-expanded="false">` with no `disabled`.
   - `rail: "full"` at `width: 1512`: no `slim` class; the button has `data-rail-to="slim"`, `aria-label="Show icons only"`, `aria-expanded="true"`.
   - `rail: "full"`, the Floor drawn at `width: 1280`: the root has `slim`; the button is `disabled` and has `title="No room for the full rail at this width"`.
   - `rail: "full"`, the list with a peek (`track` given, frame `peek`) at `width: 1100`: `slim`, button disabled with the same title; at `width: 1280`: not slim, not disabled.
   - A track alone (frame `page`) with `rail: "slim"`: the root has `slim`, and the button is there.
2. `home/app/views.js`:
   - `Lists`: add `rail = "full"` to its props. After `floor` is known: `const r = railOf({ chosen: rail, width, floor: floor && !page, peek: !!track && !page });`. The root's class gets `(r.slim ? " slim" : "")`. Pass `rail=${r}` to `ViewRail`.
   - `ViewRail`: take `rail` and draw, directly after the logo link `a.hlogo`: `<button type="button" class="hrb" data-rail-to=${rail.slim ? "full" : "slim"} aria-label=${rail.slim ? "Show the full rail" : "Show icons only"} aria-expanded=${rail.slim ? "false" : "true"} disabled=${rail.forced} title=${rail.forced ? "No room for the full rail at this width" : null}><${Icon} name="chevron-left" /></button>`. `chevron-left` is in `home/app/icons.js` already. The button must not have the class `hsw` (the layout check finds the theme switch by `.hrail button.hsw`).
3. `home/app/main.js`, after the pattern of the theme (`THEME`, `themeNow`, `setTheme`, and `button[data-theme-to]` in `onClick`):

```js
const RAIL = "forge.rail"; // localStorage: "slim" when the person made the rail icons only
let railKept = null; // the choice of this page, only while storage is refused
const railNow = () => { try { return localStorage.getItem(RAIL) === "slim" ? "slim" : "full"; } catch { return railKept ?? "full"; } };
const setRail = (to) => { try { localStorage.setItem(RAIL, to); railKept = null; } catch { railKept = to; /* storage refused: it lasts until the next load */ } update({}); };
```

   A double click on the button must press nothing else: the rail changes its width at the first click, so the View switch or the Home link comes under the pointer. The guard for it is the capture listener in `main.js` that begins `let hit = null;`. Its condition is `e.detail > 1 && on !== hit && on?.closest("[data-row], .track")` after Task 2: make it `e.detail > 1 && on !== hit && (on?.closest("[data-row], .track") || hit?.matches(".hrb"))`, and add to its comment "or the rail's button moved from under it".
   In `onClick`, the selector `button[data-open], button[data-theme-to]` gets `, button[data-rail-to]`, and beside the theme's line: `if (b?.dataset.railTo) return setRail(b.dataset.railTo);`. Where `Lists` is drawn (`theme=${themeNow()}`), add `rail=${railNow()}`. Every place that draws `Lists` gets it.
4. `home/page.js`:
   - The class `slim` now says "icons only" from 900 px up, so JS is the one source there. Add, after the rule line `.hm.pk{grid-template-columns:232px minmax(0,1fr) 410px}…`: `@media(min-width:900px){.hm.slim{grid-template-columns:56px minmax(0,1fr)}.hm.slim.pk{grid-template-columns:56px minmax(0,1fr) 410px}.slim{${SLIM}${ALSO}}}`. Then remove what it replaces: `@media(max-width:1279px){.hm.pk{grid-template-columns:56px minmax(0,1fr) 410px}.pk{${SLIM}}}` and, from the line Task 2 wrote, the whole `@media(max-width:1511px){…}` block (keep the `.flr.pk .floor…` rules after it). Keep `@media(max-width:899px){…${SLIM}}` and `@media(min-width:640px) and (max-width:899px){${ALSO}}` as they are: under 900 px the width rules.
   - The button: full rail: it stands at the right end of the logo's row (`.hrail{position:relative}` and `.hrb{position:absolute;top:10px;right:8px;width:28px;height:28px;padding:0}`, no border, no background, the look of `.hmore`; and after it `@media(pointer:coarse){.hrb{width:36px;height:36px}}`, because the page's rule for a button on a coarse pointer is weaker than a class); icons only: a row of its own under the logo, centred, 56 px wide like `.hnav` (inside the `.slim{…}` block: `position:static`), and its icon turned (`.slim .hrb .i{rotate:180deg}`). The CSP refuses `style` attributes: classes only. A disabled one: `opacity:.45;cursor:default`; `.hm button${OFF}[title]{pointer-events:auto}` already lets its title show. Under 900 px: `.hrb{display:none}` inside `@media(max-width:899px)`. A focus ring like the rail's other controls (`.hrail :focus-visible`).
   - `SLIM` holds `.hlogo+*{margin-top:0}`: it now hits the button, which is right.
5. `home/layout-check.mjs`, a new walk after the walk that clicks `.hrail button.hsw`, each step waiting for the state it needs:
   - 1650 x 900, `/`: `.hrail` is 232 px wide. Click `.hrail button.hrb`: `.hrail` is 56 px wide, `localStorage["forge.rail"] === "slim"`, `.hm.slim` is there, the links to the other machines of the seed (`.halso`) are visible under the list when the seed has links. Reload: still 56 px. Run the section's `overlaps` helper at this state.
   - At 1650 on `/backlog`, the rail full: click the button with a real double click (two `Input.dispatchMouseEvent` pairs at its middle, `clickCount` 1 then 2, as the Floor section's `clickAt` does): the rail is 56 px and the address is unchanged. The same double click on the slim button: the rail is 232 px and the address is still `/backlog`. Make this step fail against the guard without `hit?.matches(".hrb")` first. Then go back to `/` with the rail slim for the next step.
   - `/track?path=/w/feat-x` at 1650: the rail is 56 px and the button is there; click it: 232 px. Back to `/`.
   - 1280 x 900, `/?view=floor`, choice full: the rail is 56 px, the button is `disabled` and its `title` is `No room for the full rail at this width`. At 1512 the same address: 232 px, not disabled.
   - 1100 x 900, `/?peek=/w/feat-x`, choice full: 56 px, disabled. At 1280: 232 px, enabled.
   - 820 x 900 and 390 x 844: no visible `.hrb`.
   - With touch emulation at 1650, as the section does for tokens: the button's box is at least 36 px high. Then turn the emulation off.
   - End with `localStorage.removeItem("forge.rail")`, so later walks have the full rail.
   Write a picture `rail-slim-1650.png` and `rail-full-1650.png` when `shots` is set, and open both with the Read tool: the button must not lie over the word "Forge" or a count.
6. `home/design.test.js` has "the CSS has no class that nothing draws": `slim` and `hrb` are drawn by `views.js`, so it passes; if it names another class, that class is unused: remove it.

**Verify:** `node --test home/list.test.js home/states.test.js home/app.test.js home/design.test.js && node home/layout-check.mjs --require`

## Task 4
**The Home rules say the new widths, the peek on the Floor and the rail button**

**Exists because:** `home/AGENTS.md` is what the next agent follows, and it still says 1336 px, 1746 px with a peek, and that only the width makes the rail narrow.

**Model:** sonnet

**Files:** `home/AGENTS.md` only. If Task 2 raised `FLOOR`, read the number in `home/app/logic.js` and use `FLOOR + 56` where this task says 1100 for the Floor, and `(FLOOR - 172) / 6` rounded down where it says 145.

**Steps:**

1. Find the sentences with `grep -n -o '[^.]*\(1336\|1746\|icons only\|forge\.theme\|beside the list\|184 px\)[^.]*\.' home/AGENTS.md`. Change only these, in the file's own plain style (short sentences, one fact each):
   - "the Floor has room when 1280 px are free beside the narrow rail (56 px) and an open peek (410 px), so from a window of 1336 px, and of 1746 px with a peek; its six columns then have about 185 px each" → the Floor has room when `FLOOR` (1044 px) is free beside the narrow rail (56 px), so from a window of 1100 px; its six columns then have about 145 px each. An open peek takes no room from it: the Floor keeps its width, the peek's column hides its right 410 px, the list's box scrolls sideways (`.flr.pk .floor` in `page.js`), and the selected token is scrolled into view.
   - Where the address and the browser's choices are listed (`localStorage["forge.theme"]`): add that the rail's choice is the browser's too (`localStorage["forge.rail"]`, `railNow` and `setRail` in `main.js`).
   - "The peek is 410 px wide, and under 1280 px the rail beside it has icons only (`SLIM` in `page.js`)" and the sentence "Under 900 px the rail has icons only…": say the rule of `railOf` in `logic.js`: the rail is icons only when the person chose it with the button at its head (`button.hrb`), or when the width forces it (under `RAIL_PEEK`, 1280 px, beside a peek; under `RAIL_FLOOR`, 1512 px, beside the Floor), and then the button is drawn disabled with its reason as title; from 900 px up the class `slim` on `.hm` draws it; under 900 px the width alone rules and the button is not drawn; under 640 px the bars take the rail's place.
   - The keys' line "Space opens the selected row's track beside the list": add "(on the Floor, over its right end)".
   - The description of `layout-check.mjs` in the first paragraph, if it names 184 px or 1336 px: the new numbers.
2. Run `bash hooks/glossary.test.sh home/AGENTS.md` and fix any retired word it names.

**Verify:** `grep -q 'forge.rail' home/AGENTS.md && grep -q 'railOf' home/AGENTS.md && ! grep -q '1746' home/AGENTS.md && bash hooks/glossary.test.sh home/AGENTS.md`

## Not in this plan

- The repository's name (the 172 px head of a line of the Floor) does not stay in sight when the Floor is scrolled sideways. Nothing breaks: the token's own peek names its repository.
- A key for the rail button, a rail hidden fully, the peek over the list: cut in the design.
