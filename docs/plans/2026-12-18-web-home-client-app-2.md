# Web Home client app, stage 2: the CSS routes, the CSP and the phone layout

**Goal:** Web Home sends no inline style, every answer carries the strict CSP of the design, and at 390 px wide every page has one 16 px side margin, no empty gap in a card, full-screen dialogs and room for the phone's notch and home bar. A script proves the layout in headless Chrome at 390 px and 1280 px. This is stage 2 of six in the design.

**Design:** `docs/decisions/2026-12-18-web-home-client-app.md`

**Branch:** `feat/web-home-client-app-2`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs`

Followed: `home/AGENTS.md` (the lock list; "No script is inline"), `docs/decisions/2026-12-15-home-clarity-redesign.md`, `docs/learnings.md` line 709 (headless Chrome's smallest window is 500 px wide, so a 390 px check must set device metrics, not a window size), line 1064 (a screenshot from a seeded server: `createApp` + `fakeCore`) and line 1316 (a popup needs a picture check). Static routes follow `GET /home.js` in `home/server.js`. This branch changes nothing under `engine/`, so the engine suite is not part of its verify.

Two corrections to the design that this plan carries (Task 1 writes them into the design file):
- The design's CSP has no `frame-src`. Every dialog still draws Home behind it in `<iframe class="back">` (`dialog` in `home/page.js`) until stage 4 removes that frame, so in this stage the CSP also has `frame-src 'self'`.
- The design's Problem says content runs off the right side at 390 px. A check with real device metrics shows it does not. The true faults are: the Home card's empty gap, chat text 4 px from the edge, the Backlog dialog not filling the screen, the Track tabs cut at the right, the toast 8 px too wide, and side paddings of 4, 12, 16, 18 and 20 px.

Rules for every task: use the words of `GLOSSARY.md` (`bash hooks/glossary.test.sh <path>` checks a file). No commit trailer and no AI attribution. Before any change under `home/`, read `home/AGENTS.md`.

## Task 1
**No inline style, two CSS routes, and the strict CSP**

**Exists because:** `style-src 'self'` and `default-src 'none'` are the layer that stops a bad script from loading or sending anything elsewhere; they cannot be turned on while pages carry `<style>` blocks and `style=""` attributes, which that policy blocks.

**Model:** sonnet

**Files:** `home/page.js`, `home/chat-page.js`, `home/server.js`, `home/server.test.js`, `home/backlog.test.js`, `home/start.test.js`, `home/track.test.js`, `home/chat-page.test.js` (only if a test there pins changed markup), `home/AGENTS.md`, `docs/decisions/2026-12-18-web-home-client-app.md`.

**Interfaces it gives:** `GET /home.css` answers the string `CSS` of `home/page.js` (now exported) and `GET /chat.css` answers `CHAT_CSS` of `home/chat-page.js`, both `content-type: text/css; charset=utf-8`. `CSP` in `home/server.js` is exactly:
`default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-src 'self'; frame-ancestors 'self'`

**Steps, test first:**
1. `home/server.test.js`: the constant `CSP` (near line 268) and the literal (near line 622) hold the old policy `"frame-ancestors 'self'; script-src 'self'"`: change both to the new string above. Add tests there, calling the app as the neighbouring tests do: `GET /home.css` is 200, `text/css; charset=utf-8`, and its body starts with `:root{` and contains `--s-4:16px`; `GET /chat.css` is 200, `text/css; charset=utf-8`, and contains `@scope (.chatbox)`; `GET /` contains `<link rel="stylesheet" href="/home.css">`, no `<style`, no ` style="` and no `/chat.css`. In `home/backlog.test.js` (its `setup()` and `GET("repo=/r/forge")`), `home/start.test.js` (its own setup for a Start page with at least two agent kinds, one with models and one with none) and `home/track.test.js` (its setup for a Track page, on the Design tab and on the Chat tab), add to one existing page test each, or add one test each: the body contains no `<style` and no ` style="`. The Chat tab's body also contains `<link rel="stylesheet" href="/chat.css">`.
2. Run `node --test home/server.test.js home/backlog.test.js home/start.test.js home/track.test.js` and see them fail.
3. `home/page.js`:
   - Export `CSS` (`export const CSS = ...`).
   - In `layout`, replace `<style>${CSS}</style>` with `<link rel="stylesheet" href="/home.css">`, and change the viewport meta to `content="width=device-width,initial-scale=1,viewport-fit=cover"`.
   - Where the Track page adds `<style>${CHAT_CSS}</style>` for the Chat tab (`tab === "chat" ? ... : ""`), add `<link rel="stylesheet" href="/chat.css">` instead. Keep the `CHAT_CSS` export in `chat-page.js`.
   - The four `style=""` attributes become classes with a rule each in `CSS`: `style="border:0"` (two places, on `.sect`) → class `nob` with `.sect.nob{border:0}`; `style="padding:0"` (on the `.said` span in the Start form) → class `nop` with `.said.nop{padding:0}`; `style="padding-top:8px"` (on `main#bl`) → rule `#bl{padding-top:8px}`.
4. The two `<style>` blocks with a rule for each key become fixed rules by position, so they stay CSS (they follow the checked radios with no script, also after a reload that restores radio state), and move into `CSS`:
   - `segs()` emits `<div class="seg">` with one `<label>` for each choice, then one `<p class="seg-hint">` for each choice in the same order, then a `<style>` with `.seg:has(input[value="K"]:checked) ~ .seg-hint[data-for="K"]{display:block}` for each key. Remove that `<style>`. A `.seg` is the only `.seg` among its siblings everywhere `segs()` is used (check the callers in `startPage`: `way`, `mode`, `agent`, `custom`, and each `model.<key>` inside its own `.mk` div), so the Nth label's hint is the Nth `.seg-hint` sibling.
   - The Start form emits `<style>${mrules}</style>`, with three rules for each agent kind K: show `.mk[data-k=K]` when agent K and Custom are checked; show `.mnone[data-k=K]` when agent K is checked; and, for a kind with no models, dim `.mcol>.seg` when agent K is checked. Remove `mrules` and that `<style>`. `mcol` is built by `kinds.map`, so it has exactly one `.mk` or `.mnone` for each kind, in the order of the agent radios: the Nth agent label goes with the Nth element of `.mk,.mnone` in `.mcol`. Give the agent question's `.seg` a second class so a rule can name it: add an optional fourth parameter `cls = ""` to `segs` that is added to the div's class, and pass `"agents"` for the `agent` call.
   - In `page.js`, above `const CSS`, add:

```js
// The Start form's rules by position, so no page needs a <style> of its own (style-src 'self'): the Nth choice of a .seg shows the Nth hint,
// and the Nth agent kind shows the Nth model block. ponytail: 8 positions; a ninth choice or agent kind shows no hint and no model block, raise SLOTS then.
const SLOTS = [1, 2, 3, 4, 5, 6, 7, 8];
const NTH = (n) => `:nth-child(${n} of :is(.mk,.mnone))`, AG = (n) => `form.start:has(.seg.agents label:nth-child(${n}) input:checked)`;
const BY_SLOT = SLOTS.map((n) => `.seg:has(label:nth-child(${n}) input:checked) ~ .seg-hint:nth-child(${n} of .seg-hint){display:block}`
  + `${AG(n)}:has(input[name=custom][value="1"]:checked) .mcol>.mk${NTH(n)}{display:block}`
  + `${AG(n)} .mcol>.mnone${NTH(n)}{display:block}`
  + `${AG(n)} .mcol:has(>.mnone${NTH(n)})>.seg{opacity:.45;pointer-events:none}`).join("");
```
     and put `${BY_SLOT}` into the `CSS` template right after the line that holds `.mk,.mnone,.mdraft,.msand{display:none}` (those base rules and `.seg-hint{display:none}` stay: the new rules turn the right ones on, as the old ones did). The `data-for` and `data-k` attributes may stay.
   - `home/start.test.js`: update any test that pinned the old `<style>` text. Add a test that the Start page of two kinds (the first with models, the second with none) has, in `.mcol`, a `.mk` then a `.mnone` in that order after the `custom` hints, and that the `agent` seg has class `seg agents`; and a test on the exported `CSS` that it contains `.seg:has(label:nth-child(2) input:checked) ~ .seg-hint:nth-child(2 of .seg-hint){display:block}` and `form.start:has(.seg.agents label:nth-child(2) input:checked) .mcol>.mnone:nth-child(2 of :is(.mk,.mnone)){display:block}`.
5. `home/chat-page.js`: the plan progress bar `<div class="bar3"><i style="width:N%"></i></div>` becomes `<progress class="bar3" value="N" max="100"></progress>`; change the `.bar3` rules in `CHAT_CSS` to style the `progress` element to look the same (keep the old `.bar3` box: `display:block;width:100%` and its height and radius; `appearance:none;border:0`, the track colour on `.bar3`, the fill colour on `.bar3::-webkit-progress-value` and `.bar3::-moz-progress-bar`, `::-webkit-progress-bar{background:transparent}`). Update the test in `home/chat-page.test.js` that pins the old markup or rule, if one does.
6. `home/server.js`: set `CSP` to the new string and rewrite the comment above it to say what each part stops (no other site frames Home; only Home's own scripts, styles and pictures load; a script can fetch and post only to Home). Add the two routes right after the `/chat.js` route, in the same form, importing `CSS` from `./page.js` and `CHAT_CSS` from `./chat-page.js`:
   `if (method === "GET" && path === "/home.css") return { status: 200, headers: { "content-type": "text/css; charset=utf-8" }, body: CSS };` and the same for `/chat.css` with `CHAT_CSS`.
7. `home/AGENTS.md`: in the lock list, the bullet that starts "Every answer carries `content-security-policy: frame-ancestors 'self'; script-src 'self'`" — replace the policy with the new string and add after its last sentence: " `default-src 'none'` with `connect-src 'self'`, `img-src 'self' blob:`, `style-src 'self'`, `form-action 'self'` and `base-uri 'none'` lets a script in the page load and send nothing outside Home (threat: a vendor script that turns bad sends chat text or the release code elsewhere); so no page has a `<style>` block or a `style` attribute, and the CSS comes from `GET /home.css` and `GET /chat.css`. `frame-src 'self'` stays only while a dialog draws Home behind it in a frame." In the first paragraph, where it says every page loads `/home.js`, add that every page links `/home.css`. Then run `node --test home/load.test.js` (it checks some sentences of this file).
8. `docs/decisions/2026-12-18-web-home-client-app.md`: write in the two corrections from the top of this plan: add `frame-src 'self'` to the policy in layer 2 with the words "(until the frame behind a dialog goes in stage 4)", and replace the Problem bullet about 390 px with the true fault list.
9. Run `node --test home/*.test.js` and fix every test that pinned the old markup.

**Verify:** `node --test home/server.test.js home/chat-page.test.js home/start.test.js home/track.test.js home/backlog.test.js home/load.test.js`

## Task 2
**The phone layout, proved by a headless Chrome check**

**Exists because:** the faults are only visible in a browser at phone width; no test in `home/` sees them, which is how they shipped, so the fix needs a check that fails on them.

**Model:** sonnet

**Files:** `home/layout-check.mjs` (new), `home/page.js` (the `CSS` string), `home/chat-page.js` (`CHAT_CSS`), `home/design.js` only if a token is missing, `.github/workflows/ci.yml`, `home/AGENTS.md`.

**Interface it gives:** `node home/layout-check.mjs` exits 0 when every rule holds, 1 with one line for each broken rule (`<width> <page>: <rule>: <element>`), and 0 with the line `layout-check: no Chrome found, skipped` when no Chrome is installed, unless `--require` is given (then 1). `--shots <dir>` also writes a PNG of each page at each width.

**Steps, test first:**
1. Write `home/layout-check.mjs` with only `node:` modules and Node 22's global `WebSocket` and `fetch`:
   - Start a seeded server in the same process: `createApp` from `./server.js` with `fakeCore` from `./fake.js`, as `home/server.test.js` and `home/track.test.js` build theirs, served by the exported `serve({ port: 0, app })` of `home/server.js` (it returns `{ servers, close }`; the port is `servers[0].address().port`; request it as `http://127.0.0.1:<port>` so the Host check passes). Seed: one repository; one Needs-you request with two choices; one In progress Full access track with a pull request, "0 of 3 tasks", a Reply and an Open agent action, and a relay chat with a user message, an agent message with a paragraph, a list and a code block, and a folded tool group; twelve backlog issues, two with titles over 120 characters and three labels. `home/fake.js` exports `fakeCore`, `fakeStream` and `seed`. Copy the seeds of existing tests: a request with choices from `home/answer.test.js`; a Full access track with a pull request, tasks and a chat from `home/track.test.js` and `home/chat-page.test.js` (`fakeStream` feeds chat events); backlog issues from `home/backlog.test.js` (`ISSUES` and the `issuesKey` cache it primes). Where a seed has no recipe in those tests, use the nearest one they have and say in your report what the check does not draw; Home, Backlog, Start and a Track page with its Chat tab are required.
   - Find Chrome: `$CHROME`, then `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`, then `google-chrome`, `chromium`, `chromium-browser` on PATH.
   - Start it with `--headless=new --remote-debugging-port=0 --user-data-dir=<a fresh temp dir>` and read the port from the `DevToolsActivePort` file in that dir; get the page target from `http://127.0.0.1:<port>/json`; talk the DevTools protocol over its `webSocketDebuggerUrl`. For each width in `[390, 1280]`: `Emulation.setDeviceMetricsOverride { width, height: 844, deviceScaleFactor: 1, mobile: width < 600 }`; for each page (Home `/`, `/backlog`, `/start`, the Track page's Design tab and its Chat tab): `Page.navigate`, wait for `Page.loadEventFired`, evaluate `document.documentElement.classList.add("still")`, wait until `document.getAnimations().length === 0` (poll, at most 3 s), then `Runtime.evaluate` one function that returns the list of broken rules. In a `finally`: kill Chrome first, then call `closeAllConnections()` on each server and `close()` (open event streams would keep the script alive).
   - The rules, at both widths unless said. "Visible" means `el.checkVisibility()` is true and the element has a non-zero box. "Clipped" means an ancestor other than `html` and `body` has computed `overflow-x` of `auto`, `scroll` or `hidden` **and** `scrollWidth > clientWidth` (it really scrolls or cuts sideways; `overflow-y:auto` alone makes `overflow-x` compute to `auto`, so the style alone would exempt nearly every element).
     a. `document.documentElement.scrollWidth <= clientWidth`.
     b. No visible, not clipped, not `position:fixed` element has `getBoundingClientRect().right > clientWidth + 0.5`.
     c. At 390 only: every visible, not clipped element that has a direct text node with non-space text has `left >= 15.5` and `right <= clientWidth - 15.5`. This is the one 16 px side margin. (Text inside an `input` or `textarea` has no text node and is not checked.)
     d. At both widths: for each `.wcard .wbody` whose `.wtop` is a column (`getComputedStyle(wtop).flexDirection === "column"`), the distance from the bottom of its last visible child to its own bottom is at most 2 px (no empty gap).
     e. At 390 only: each `.dlg` has `left === 0`, `right === clientWidth`, `top === 0`.
     f. Each visible `position:fixed` element lies inside the viewport: `left >= 0` and `right <= clientWidth`. To have one to measure, before evaluating the rules on Home the script adds a toast of its own through `Runtime.evaluate`: `document.body.insertAdjacentHTML("beforeend", '<div class="toasts"><output class="toast"><b>Saved</b><p>The design was saved to docs/decisions.</p></output></div>')`.
2. Run `node home/layout-check.mjs` before any CSS change. It must print, at 390: rule c for the Chat tab (message text is 4 px from the edge) and for Home (text at 12 px), rule d for the Home card, rule e for `/backlog`, and rule f for the toast. If one of these four is missing, the seed or the rule is wrong: fix the check, not the CSS. Paste this first output into your report.
3. Fix the CSS, in `CSS` (`home/page.js`) and `CHAT_CSS` (`home/chat-page.js`), with the spacing tokens (`var(--s-2)` 8 px, `var(--s-3)` 12 px, `var(--s-4)` 16 px from `home/design.js`), changing only rules inside `@media(max-width:520px)`, the `wcard`/`track` container queries, or new safe-area rules, so the 1280 px layout does not move:
   - Side margin: under 520 px, `.bar`, `.dlg .bar`, `.chips`, `.tabs`, `.sect`, `.pad`, `.pad2`, `.rail` get `padding-inline:var(--s-4)`; `main` and `.list` get `padding-inline:var(--s-2)` (a row's own 8 px padding makes its text 16 px in; its hover background may reach 8 px); `.wcard` gets `margin-inline:var(--s-2)` only if rule c needs it; `.track .acts` keeps its text 16 px in. In `CHAT_CSS`, the under-520 rule `.chat{padding:12px 4px 8px}.compose{padding:8px 4px 12px}` becomes 16 px at the sides (`padding-inline:var(--s-4)`), and a folded tool group line gets the same left edge as message text.
   - Card gap: inside `@container wcard (max-width:520px)`, add `.wbody{flex:none}` (in a column, `flex:1 1 280px` made the body 280 px tall). This container query also holds for a card under 520 px wide on a desktop, where it removes the same gap: that is intended, and rule d checks it at both widths.
   - Dialogs: in `@media(max-width:520px)`, the rule `.dlg{inset:0;transform:none;width:auto;height:auto;...}` loses to `.dlg.wide` and `.dlg.small` (higher specificity), so the Backlog dialog does not fill the screen: write the selector as `.dlg,.dlg.wide,.dlg.small`.
   - Toasts: `.toasts` under 520 px: `left:var(--s-4);right:var(--s-4);width:auto`.
   - Track tabs keep their sideways scroll (`overflow-x:auto`), which rule b allows.
   - Safe area (with `viewport-fit=cover` from Task 1). Headless Chrome reports every inset as 0, so the check cannot see these: write them with care. Put them as the last rules inside `@media(max-width:520px)`, after its `.bar{...}` padding shorthand, so no later shorthand resets them: `.bar{padding-top:max(10px,env(safe-area-inset-top))}`, `.dlg{padding-top:env(safe-area-inset-top);padding-bottom:env(safe-area-inset-bottom)}` (the dialog fills the screen there, and `.dlg .bar` keeps its own padding), `body{padding-left:env(safe-area-inset-left);padding-right:env(safe-area-inset-right)}`, `.toasts{bottom:calc(20px + env(safe-area-inset-bottom))}`, `#newdata{bottom:calc(16px + env(safe-area-inset-bottom))}`. In `CHAT_CSS`, inside its own under-520 rule, the `.compose` bottom padding becomes `calc(12px + env(safe-area-inset-bottom))`. Also add, outside any query, `.still *{transition:none!important;animation:none!important}` (the check sets class `still` on `html` so it never measures a dialog in mid-move).
4. Run `node home/layout-check.mjs --shots <a temp dir>` until it exits 0, and look at the 390 px PNGs of Home, Backlog and Chat yourself: a rule can pass on an ugly page. Then `node --test home/*.test.js`: `home/chat-page.test.js` pins some `CHAT_CSS` rules (each selector declared once, no dead selector, `.clog{grid-area:1/1;`, `.compose{grid-row:2;`); keep those properties first in their rules and declare no selector twice.
5. `.github/workflows/ci.yml`: in the job that runs `node --test home/*.test.js`, add a step after it: `node home/layout-check.mjs --require` (GitHub's Ubuntu runners have `google-chrome`). Read the file first and follow its step form.
6. `home/AGENTS.md`: after the sentence "Test: `node --test home/*.test.js`." in the first paragraph, add: " Layout: `node home/layout-check.mjs` draws the pages from a seeded server in headless Chrome at 390 px and 1280 px and fails on sideways overflow, text nearer than 16 px to a phone's edge, an empty gap in a card, a dialog that does not fill a phone screen, or a fixed element outside the screen; run it after any change to the CSS (`--shots <dir>` keeps the pictures)." Root `AGENTS.md`, the `Test:` bullet: after "`node --test home/*.test.js`." add " Its layout check: `node home/layout-check.mjs`."

**Verify:** `node home/layout-check.mjs --require && node --test home/chat-page.test.js home/server.test.js home/load.test.js`

## Not in this plan

- Stages 3 to 6 of the design.
- The desktop layout: it must not change; rules a, b and f at 1280 px guard it.
