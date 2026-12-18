# Web Home client app, stage 4: the JSON routes and the app for Home, Backlog and Start

**Goal:** Home, Backlog and Start are one client-side app: the browser gets a small shell, draws from JSON with Preact, and never loads a whole page for a tap, a repository change, a dialog or new data. The server keeps every rule. Track and Chat stay server-drawn pages until stage 5 (a link to a Track page is a normal page load). This is stage 4 of six in the design.

**Design:** `docs/decisions/2026-12-18-web-home-client-app.md`

**Branch:** `feat/web-home-client-app-4`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs && bash scripts/install-home.test.sh`

Followed: `home/AGENTS.md` (the lock list; "A POST never trusts a path, a command or an argument list from a form"; "The server keeps no page state between taps"; "`vendor/markdown-it.cjs` is markdown-it's built file, unchanged: replace it whole, never edit it"), `docs/decisions/2026-12-15-web-home-live-and-edit.md` (a field with text or focus is never replaced), `docs/decisions/2026-12-15-forge-keys-web-home.md` (`homeKey`). The JSON answer of a POST follows the one the chat posts and `/doc` already have (`{ ok, said }` for a request with `accept: application/json`, in `home/server.js`; read by `home/chat.js` and `home/home.js`). Client scripts are tested as the existing ones are: pure functions imported in node, no DOM library. This branch changes nothing under `engine/`.

One change to the design, which Task 7 writes into the design file: the vendor code is **one** file, not three. htm's own build of Preact with htm (`htm@3.1.1`, file `preact/standalone.module.js`) has Preact, its hooks and htm in 13 KB with no import, so it needs no import map (the CSP forbids an inline one). `@preact/signals` is not used: state is hooks.

Rules for every task: plain ES modules, no JSX, no TypeScript, no build step, no new package. Use the words of `GLOSSARY.md`. No commit trailer and no AI attribution. Read `home/AGENTS.md` before a change under `home/`. Every task leaves `GET /` working. The app's components use the same class names and form field names as `home/page.js` draws today, so `CSS` and `home/layout-check.mjs` keep working. Two rules for every component the app draws: (1) a dialog is the same markup the pages use today, `<a class="shade" href=…></a><div class="dlg …">…</div>`, without the `<iframe class="back">`: no native `<dialog>` element (its browser styles fight `.dlg`, and it would cover the toasts); (2) an input a person can change (radio, checkbox, text, search, textarea) gets its first state through `defaultChecked` or `defaultValue`, never `checked` or `value`: Preact writes a `checked` or `value` prop back into the field on every re-render, which would undo what the person picked or typed. Hidden inputs and buttons use `value`.

## Task 1
**The vendor file, its hash test, the icons as a module, and the static routes**

**Exists because:** the app cannot load without Preact, and a vendor file that changes with no person seeing it is the threat the design names; the hash test is the control.

**Model:** sonnet

**Files:** `home/vendor/htm-preact.mjs` (new), `home/vendor/htm-preact.LICENSE` (new), `home/THIRD_PARTY_NOTICES.md`, `home/app/icons.js` (new), `home/page.js` (its icon reader), `home/icons/` (deleted), `home/server.js`, `home/app.test.js` (new).

**Interfaces it gives:** `GET /vendor/htm-preact.mjs` and `GET /app/<name>.js` for the names in one allow-list constant `APP_FILES` in `home/server.js` (`icons.js` now; `logic.js`, `views.js`, `main.js` later), each `content-type: text/javascript; charset=utf-8`, read from disk on each request as `GET /home.js` is. `home/app/icons.js` exports `ICONS`: an object from icon name to the inner markup of its `<svg>` (everything between the tags), and `SVG_ATTRS`, the attributes the files share.

**Steps, test first:**
1. `home/app.test.js` (node:test, as the other test files): 
   - the sha256 of `home/vendor/htm-preact.mjs` is `72284e8e9079c87817145df1110f74e8a2aa040b2fc384922e18dfcb46fc1fd7` and its size is 13194 bytes; the failure message says "home/vendor/htm-preact.mjs changed: a vendor update is a pull request of its own that a person reviews".
   - `await import("./vendor/htm-preact.mjs")` in node exports exactly: `h, html, render, Component, createContext, useState, useReducer, useEffect, useLayoutEffect, useRef, useImperativeHandle, useMemo, useCallback, useContext, useDebugValue, useErrorBoundary`.
   - the file's text contains none of: `fetch(`, `XMLHttpRequest`, `WebSocket`, `sendBeacon`, `eval(`, `new Function`, `import(`, `document.cookie`, `localStorage`.
   - through the app (build it as `home/server.test.js` does): `GET /vendor/htm-preact.mjs` and `GET /app/icons.js` are 200 with the JavaScript content type; `GET /app/nope.js`, `GET /app/../server.js`, `GET /app/%2e%2e/server.js` and `GET /vendor/markdown-it.cjs` are 404.
   - every icon name `home/page.js` uses is a key of `ICONS`.
2. Run `node --test home/app.test.js` and see it fail.
3. Get the file: in a new empty temp folder, `npm pack htm@3.1.1` and extract `package/preact/standalone.module.js` and `package/LICENSE`. Copy them unchanged to `home/vendor/htm-preact.mjs` and `home/vendor/htm-preact.LICENSE`. If the hash test fails, stop and report: do not change the test's hash. Add to `home/THIRD_PARTY_NOTICES.md`: htm 3.1.1 (Apache-2.0, Google LLC) and the Preact build inside it (MIT, Jason Miller), the file path, where it came from, and its sha256 (existing entries are a `## <file> — <licence>` heading and the licence text; add the source and the sha256 as one line under the heading). If the package has no `LICENSE` file at its root, list the tarball (`tar -tzf`), copy the licence file it has, and say so in your report.
4. `home/app/icons.js`: move the icons in. Read how `home/page.js` (its lines near the top that read `icons/*.svg`) makes `icon(name, cls)`. `page.js` has its own cache object named `ICONS` today (whole `<svg>` strings read from disk): remove it. Write the new `ICONS` and `SVG_ATTRS` from the SVG files' real contents; if a file's `<svg>` attributes differ from the others, give `ICONS[name]` the form `{ attrs, inner }` for every icon and drop `SVG_ATTRS` (say so in your report; Task 3 reads whichever form you made). Make `page.js` import them and build the same HTML as before (an existing page test must not change), and delete `home/icons/`. Update the notice entry for the icons to name the new file.
5. `home/server.js`: next to the `/home.js` route add `const APP_FILES = ["icons.js"];` and the two routes. Match the path with a strict pattern (`/^\/app\/([a-z]+\.js)$/`) and require the name to be in `APP_FILES`; never join a request path into a file path otherwise.
6. `home/AGENTS.md`: after the sentence about `vendor/markdown-it.cjs`, add: "`vendor/htm-preact.mjs` is htm 3.1.1's build of Preact with htm, unchanged, the one vendor file the browser runs: `app.test.js` holds its sha256, and an update is a pull request of its own that a person reviews (threat: a vendor release that turns bad reaches Home unseen)."

**Verify:** `node --test home/app.test.js home/server.test.js home/load.test.js`

## Task 2
**`GET /api/home`, and every POST answers JSON to the app**

**Exists because:** the app draws from data; today the server gives Home's rows, buttons and Answer blocks only as HTML strings and closures.

**Model:** opus

**Files:** `home/server.js`, `home/page.js` (only to export small helpers it already has), `home/api.test.js` (new), `home/answer.test.js`, `home/row-action.test.js`.

**Interfaces it gives.** `GET /api/home?repo=&auto=1` answers `content-type: application/json` with:

```
{ title, countKnown, here: {root, name} | null, repos: [{root, label}],
  loaded, refreshing, up, codeChanged, warns: [text], links: [{name, url}],
  toasts: [{tone, title, text, sticky}],
  picks: { [root]: [{key, name, why, models: [{value, label}]}] },
  lanes: [{key, title, count, loading, notes: [text], empty: {title, text} | null, more: number, rows: [row]}] }
row: { key, lane, title, href, url, urlLabel, dense, ref, meta, icon, tone, root,
       card: <what rowCard(lane, row) in model.js returns> | null, deliveries: [text], acts: [act], ask }
act: { label, cls?, done? } plus one of { href } | { post, fields } | { focus: fields }, and optional { nokey, pick, disabled, why }
ask: null | { requests: [req] } | { approve: {card, id, text} } | { reply: {card, expectAsk, questions: [{text, options}]} }
req: { id, kind, caption, tool, note, permission: {command, why} | null,
       questions: [{html, multi, choices: [{label, hint, rec, disabled, href?}]}],
       typed: <placeholder text> | null, cleanup: {worktree, workspace, guidance} | null }
```

A POST whose request has `accept: application/json` gets JSON for every outcome: `{ ok, toast: {tone, title, text, sticky} | null, location }` where the page flow would redirect; `{ ok: false, confirm: {text, action, fields, label} }` where it would draw a confirm page. Without that header every POST answers as today (Track and Chat pages depend on it).

**Steps, test first:**
1. Read first, in `home/server.js`: `homeView`/the `homePage({...})` call, the `actions` closure and `actOf`/`removeAct`/`WEB_STEPS`, `under` (`askUnder`), `pick`/`pickMenu`, `said` (a variable of `createApp`: the message of the last tap, shown once), `lost` (inside `homeView`: the message for `?gone=1`), `go`, `home`, `gone`, `act`, the places that return `confirmPage(...)` (five: `/chat/end`, `/answer`, `/archive`, `/stop`, `/activated`), and the two existing `application/json` branches (the chat posts and `/doc`). In `home/page.js`: `homePage`, `laneHtml`, `rowHtml`, `requestBlock`, `askUnder`, `repoMenu`, `pickMenu`, `toasts`. The JSON must carry exactly what those functions draw, as data: every text, link, button, field and condition, in the same order. Where `page.js` decides a text or an order (the empty-lane notes, "N more in the backlog", the caption of a request, the placeholder of "or type an answer", the cleanup guidance sentence, the short repository name), move that decision into one small exported function that both `page.js` and the new view code call, so the HTML pages and the JSON cannot disagree.
2. `home/api.test.js`: with the seeds the Home tests in `home/server.test.js`, `home/answer.test.js`, `home/reply.test.js`, `home/approve.test.js` and `home/row-action.test.js` use, assert on `GET /api/home`:
   - a Needs-you request: `ask.requests[0]` has the id, the question's `html`, each choice's `label`, `rec` on the recommended one and `disabled` on the unready one; a release request's `Release now` choice has `href` starting with the release base (stage 3) and no other choice has `href`.
   - a Full access row that can be replied to: `ask.reply` with `card` and `expectAsk`; with a held Codex approval: `ask.approve`.
   - for every row kind that `row-action.test.js` walks: `acts` deep-equals what `actOf` and the server's `actions` closure give today, as data (label, `post` and `fields`, or `href`, or `focus`), in the same order (step, remove, stop, retry, archive, activated).
   - `repos` lists every known repository with its short label; `lanes` are in the order Home draws them; the Backlog lane's `more` and `loading`; an empty Needs-you lane's note.
   - `toasts`: a tap's result shows once (`GET /api/home` after a POST has it, the next one does not), and `auto=1` leaves it unread, as the HTML page's `auto=1` does.
   - no string in the JSON contains `<form` or `<button` (walk the object): only `html` fields hold markup, and those come from `markdownLines`.
   - POST with `accept: application/json`: `/answer` on a choice that asks first → `confirm` with `fields.confirmed`; posting `confirm.fields` back → `{ ok: true, toast }`; a refusal → `{ ok: false, toast }` with tone "stop"; the busy refusal (a second action while one runs) → `{ ok: false, toast }`; `/archive`, `/stop`, `/activated` confirms the same way; `/focus`, `/reply`, `/approve`, `/retry`, `/refresh` → `{ ok, toast, location }`; a `POST /start` whose refusal the page flow answers with the form itself (a brief of 9000 characters and a missing title) → `{ ok: false, toast }` as JSON, never HTML.
   - the same POSTs without the header still answer 303 or the confirm page, byte for byte as before (keep the existing tests untouched to prove it).
3. Run `node --test home/api.test.js` and see it fail.
4. Implement in `home/server.js`:
   - `homeData(here, query, { quiet, issues = true, releaseBase = "" })`: the same parameters `homeView` has, minus `framed`, with the same meaning (`issues: false` starts no `gh` command; `quiet` leaves `said` unread; `lost` comes from `query.get("gone")` as in `homeView` and goes into `toasts`). It returns the object above, built from the same values the `homePage` call gets. `acts` comes from one function `actsOf(lane, row, here, texts)` that returns the list of acts as data: read the `actions` closure and the `post()` and `link()` helpers it draws with, and give every thing it draws a field (the label, the address and hidden fields of a post, a link's address, the button's class, a `data-` attribute such as the one that keeps a key from pressing it → `nokey`, a disabled button and its reason → `disabled`, `why`, the model menu beside a step → `pick: true`). Then change the `actions` closure to draw its HTML **from that same list** (one source for the order and the fields). `ask` comes from one function `askFor(lane, row, repo, releaseBase)` (not `askOf`: `home/model.js` has that name); `req` from `reqOf(q, repo, releaseBase)`, which uses the same helpers `requestBlock` uses. `releaseBase` is `req.other` (stage 3 put the other origin's base address there), passed as the `GET /` route passes it to `homeView`.
   - the route `GET /api/home`.
   - `asJson`: rename the inner `app` function to `route` and export `app = async (req) => asJson(req, await route(req))`. `asJson` changes a result only when `req.method === "POST"` and the `accept` header includes `application/json` and the result is not already JSON: it leaves alone any result whose headers already say `content-type: application/json` (the chat posts and `/doc` keep their own shape `{ ok, said }`); a 303 becomes a 200 with `content-type: application/json` and the body `{ ok: !said?.bad, toast: said ? toastOf(said) : null, location }`, and clears `said` (the toast travels in the answer, so the next page must not show it again); a result with a `confirm` field becomes `{ ok: false, confirm }`; **any other result** (an HTML page with status 200, such as the Start form that `back()` answers with when the address would be too long) becomes `{ ok: false, toast: said ? toastOf(said) : { tone: "stop", title: "Nothing ran.", text: "", sticky: false } }` and clears `said`, so the app never gets HTML where it reads JSON. Make the four confirm sites of `/answer`, `/archive`, `/stop` and `/activated` return `{ status: 200, body: confirmPage(c), confirm: { text, action, fields, label } }` through one helper; leave `/chat/end` as it is (only the Chat page posts it).
   - The release origin (`req.release`, stage 3) is not touched: `asJson` passes its results through.
5. Run `node --test home/*.test.js`.

**Verify:** `node --test home/api.test.js home/answer.test.js home/row-action.test.js home/server.test.js home/reply.test.js home/approve.test.js home/focus.test.js`

## Task 3
**The app draws Home, at the temporary address `/app`**

**Exists because:** this is the client-side app itself; it lands beside the old Home first, so a fault in it breaks nothing a person uses.

**Model:** opus

**Files:** `home/app/logic.js`, `home/app/views.js`, `home/app/main.js` (all new), `home/server.js` (the shell route and `APP_FILES`), `home/page.js` (`CSS`: only if the app needs a rule that server markup did not; none is expected), `home/app.test.js`, `home/layout-check.mjs`.

**Interfaces it takes:** `/api/home`, the JSON POST answers (Task 2), `ICONS` (Task 1), `/events`. **It gives:** `GET /app`, `GET /app/backlog` and `GET /app/start` answer the shell: `<!doctype html>`, the same `<head>` as `layout` in `page.js` without `/home.js`, `<link rel="stylesheet" href="/home.css">`, `<script type="module" src="/app/main.js"></script>`, and `<body><div id="app"></div></body>`. Exports of `home/app/logic.js` (pure, no DOM, imported by tests): `routeOf(url, base = "")` → `{ page: "home" | "backlog" | "start", params }` or `null`, `hrefOf(route, base = "")` (`base` is `"/app"` while the app lives at its temporary address: `routeOf` strips it and `hrefOf` adds it; `main.js` sets it once from `location.pathname.startsWith("/app")`; Task 6 removes it), `homeKey` (moved from `home/home.js`; `home.js` imports nothing from `app/`, so copy the function and move its tests; Task 7 removes the old one), `busy({ fields, openMenus })` (the rule of `busy` and `typing` in `home/live.js`), `afterPost(result, route)` → what the app does next: `{ toast?, confirm?, go?: route, leave?: url, reload: boolean }`.

**Steps, test first:**
1. `home/app.test.js`:
   - `routeOf`/`hrefOf` round-trip `/`, `/?repo=/r/forge`, `/?repo=/r/forge&gone=1`, `/backlog?repo=…&by=agent&label=bug&label=ui&q=x`, `/start?repo=…&issue=7`, and the same under base `/app` (`/app`, `/app/backlog?…`, `/app/start?…`); any other path (`/track`, `/release`, `/api/home`, and `/backlog` when the base is `/app`) is `null`: the app leaves it to the browser.
   - a walk over every vnode the views return for the test's props: no `input` of type radio, checkbox, text, search or password and no `textarea` has a `checked` or `value` prop (only `defaultChecked`/`defaultValue`).
   - `homeKey`: the cases `home/home.test.js` has today.
   - `busy`: a field with text, a focused field, an open menu → true; none → false.
   - `afterPost`: `{ ok: true, toast, location: "/?repo=/r" }` → toast and `go` home with a reload of data; `location: "/track?…"` → `leave`; a `confirm` → `confirm`; `{ ok: false, toast }` → toast only; an unknown `location` → no navigation.
   - views, with no DOM: `views.js` components are functions of props that return htm vnodes and use no hook. Write a small expander in the test (call a vnode's `type` when it is a function, recurse into `props.children`) and assert on the tree: `Row` for a row with acts draws one `<form method="post" action=…>` for each `post` act with a hidden input for each field plus `repo`, an `<a href>` for an `href` act, class `you` on the first button of a card whose tone is you; `Ask` for a request draws each choice as `<button name="pick" value=label>` and a release choice (`href`) as `<a class="btn …" href>`; a question's `html` goes only through the `Markdown` component (`dangerouslySetInnerHTML`), and no other component uses that prop; every row has `data-row` and `data-lane`; the list key of a request is its id.
2. Run `node --test home/app.test.js`: fails.
3. `home/app/views.js`: hook-free components that return what `homePage`, `laneHtml`, `rowHtml`, `requestBlock`, `askUnder`, `repoMenu`, `pickMenu` and `toasts` draw today, element for element and class for class (read each; the phone layout and the keys depend on the markup): `Bar`, `Lane`, `Row`, `Acts`, `PickMenu`, `Ask`, `RepoMenu`, `Toasts`, `Confirm`, `Icon`, `Markdown`. Every form is a real, uncontrolled `<form method="post" action>` with real named inputs (the app reads them with `FormData`). `Icon` and `Markdown` are the only two places that set HTML. `Confirm` is `.shade` + `<div class="dlg small">` with the form `confirmPage` draws: the text, hidden `fields`, Cancel and the `danger` button; Cancel, the shade and Escape close it and run nothing.
4. `home/app/main.js`: `App` with `useState`/`useEffect` only. State: `route`, `home` (the last `/api/home` JSON), `pending` (newer JSON held back while `busy`), `confirm`, `toasts`.
   - Data: on start and on a route change of `repo`, `fetch("/api/home?repo=…")` (pass the route's `gone=1` on too, then take `gone` out of the address with `history.replaceState`, so the "track is gone" toast shows once); set `document.title` from `title` unless `countKnown` is false. Every fetch of a view takes the next number of one counter, and an answer is applied only if no later fetch of that view has been applied (a slow old answer must not replace newer data). A fetch that fails or is not 200 keeps the data on screen and shows the "stop" toast "Could not reach web Home."; the next `changed` or the 60 s timer tries again.
   - Live: `new EventSource("/events?repo=" + encodeURIComponent(root) + "&at=home")` (with no repository: `/events?at=home`), the address the old Home's `forge-events` meta names in `homePage`; open it again when the repository changes; on `changed` or a reconnect, fetch `/api/home?…&auto=1`; if `busy(...)` keep it in `pending` and show `<button id="newdata" class="pill">New data</button>`, else apply it. With no stream, fetch each 60 s.
   - One delegated `submit` listener on the app root: `preventDefault`; build the body with `new URLSearchParams(new FormData(form))` and append the submitter's `name`/`value` by hand when it has a name (do not rely on `new FormData(form, submitter)`); add `repo` when the form has none; disable the form's buttons while it is on its way; `fetch(form.action, { method: "POST", headers: { accept: "application/json" }, body })`; then act on `afterPost`. A network failure is a "stop" toast "Could not reach web Home. Nothing ran.", and the form is usable again.
   - One delegated `click` listener: a same-origin `<a>` with no `target`, no modifier key, whose `routeOf(href)` is not null → `preventDefault`, `history.pushState`, set the route. `popstate` sets the route. In this task only the `home` page draws; `backlog` and `start` routes are left to the browser (Tasks 4 and 5 take them).
   - Keys: one `keydown` listener calling `homeKey` exactly as the listener in `home/home.js` does (selection in `sessionStorage["forge.cur"]`, class `cur`), and only while the route's page is `home` (with a dialog open, the keys must not move the selection behind it; Escape there goes to the Home route).
   - Toasts: from `home.toasts` and from POST answers; a toast leaves after 6 s unless `sticky`; its × closes it.
   - Rows are keyed by `row.key`, requests by id, so a re-render never replaces a field a person types in.
5. `home/server.js`: add `"logic.js", "views.js", "main.js"` to `APP_FILES` and the route `GET /app` (the shell). `/app` passes the same gate as every page.
6. `home/layout-check.mjs`: its `PAGES` entries are `[label, path, must, state, origin]`. Add `["app home", "/app", [".wcard", ".rq form[action='/answer']", "[data-row]"]]`, drawn at every size with the same rules as `home` (where a rule is chosen by `label === "home"`, make it hold for a label that ends with `home`). The check must fail on a script error or a CSP violation on any page: its `ws.onmessage` keeps only `d.method` of an event today; keep the whole event, send `Log.enable` and `Runtime.enable` once after connecting, and for each page print one line `<width> <label>: script: <text>` for each `Runtime.exceptionThrown` (its `params.exceptionDetails.text` and the exception's description) and each `Log.entryAdded` whose `params.entry.level` is `error` (its `text`) that arrived while that page was drawn.
7. Look at the 390 px and 1280 px pictures of `/app` beside those of `/` (`--shots`): they must look the same.

**Verify:** `node --test home/app.test.js home/server.test.js && node home/layout-check.mjs --require`

## Task 4
**`GET /api/backlog` and the Backlog dialog in the app**

**Exists because:** Backlog is a page load with a frame of Home behind it today; in the app it is a dialog over the Home that is already drawn.

**Model:** sonnet

**Files:** `home/server.js`, `home/app/views.js`, `home/app/main.js`, `home/app/logic.js`, `home/api.test.js`, `home/app.test.js`, `home/layout-check.mjs`.

**Interface it gives:** `GET /api/backlog?repo=&by=&label=&q=` →
`{ here: {root, name}, repos: [{root, label}], up, stale, by, q, filters: [{key, label, on}], labels: [{name, count, on}], total, invite: text | null, rows: [{number, ref, url, title, sub, labels: [text], from, by, age, start: "Start" | "Resume" | null, text}] }`, built with the same `backlogPass`, `withLabels`, `matchQ`, `backlogCells`, `labelCounts` and `EMPTY.backlog` the `GET /backlog` route and `backlogPage` use (read both first). `text` is what `data-text` holds today.

**Steps, test first:**
1. `home/api.test.js`, with `home/backlog.test.js`'s `setup()` and `ISSUES`: the rows for no filter, for `label=bug`, for `q=alpha`, for `by=agent`; `filters` leaves out Yours with no login; `stale` when the cache has no data; a paused issue's `start` is "Resume"; `repos` has both repositories when two are known.
2. `home/app.test.js`: `matches(text, q)` (copy the exported function `matches` of `home/home.js` into `logic.js`, with its tests from `home/home.test.js`); the `Backlog` view's tree: a row has `data-text`, the Start link `href="/start?repo=…&issue=N"`, the chips' links, the repository menu's links `href="/backlog?repo=…"`.
3. See both fail. Implement the route (an unknown `repo` answers 404 with `{ "error": "No such repository." }` as JSON; the app then shows that as a "stop" toast and goes to the Home route) and `Backlog` in `views.js`: what `backlogPage` draws, as `<a class="shade" href="/?repo=…"></a><div class="dlg wide">…</div>` over Home, which stays mounted (no frame). In `main.js`: the `backlog` route fetches `/api/backlog` with the route's params and draws it; the ✕, the shade and Escape go to the Home route; chips, the repository menu and Enter in the search box push a new route and fetch again; typing hides rows with `matches` at once (set `hidden` on the rows in the listener, as `home.js` does; the search box is `defaultValue`).
4. `CSS` needs no new rule for the dialog: it is the markup `.shade` and `.dlg` already style. Change none.
5. `home/layout-check.mjs`: add the page `["app backlog", "/app/backlog?repo=/r/forge", [".dlg.wide", "#bl .row", ".wcard"]]` (`.wcard` proves Home is drawn behind it); rule e (a dialog fills a phone screen) applies to it.

**Verify:** `node --test home/api.test.js home/app.test.js home/backlog.test.js && node home/layout-check.mjs --require`

## Task 5
**`GET /api/start` and the Start dialog in the app**

**Exists because:** Start work is the app's main action; as a page it loads twice (the form, then Home again).

**Model:** sonnet

**Files:** `home/server.js`, `home/app/views.js`, `home/app/main.js`, `home/api.test.js`, `home/app.test.js`, `home/start.test.js`, `home/layout-check.mjs`.

**Interface it gives:** `GET /api/start?repo=&issue=&draft=&q=` →
`{ repo: {root, name} | null, repos: [{root, label}], draft: {slug, title, line} | null, issues: [{number, title, meta}] | null, q, picked, fromIssue, kinds: [{key, name, on, none, models: [{value, label, on}]}], agent, ways: [[key, label, hint]], way, modes: [[key, label, hint]], mode, where, modeQ, sandNote }` — everything `startPage` gets from the `GET /start` route (read both), with the model values made by `pickValue` as today. A `POST /start` with `accept: application/json` answers `{ ok: true, toast, location }` on success and `{ ok: false, toast }` on every refusal (the form stays as the person left it, so the "send every value back" paths of the page flow are not used under JSON: return before them).

**Steps, test first:**
1. `home/api.test.js`, with `home/start.test.js`'s setups: the view for a repository with issues, with `issue=N` picked, with a `draft`, with a search `q` that matches nothing (`fromIssue` stays true), with no `repo` and two repositories (`repo: null`, `repos` listed), a kind with models and a kind with none (`none` holds the reason). An unknown `repo` answers 404 with `{ "error": "No such repository." }`. POST with the JSON header: a start that works → `ok`, `location`; an agent kind that is no longer installed, a model that now maps to another model (`pickedModel`), a missing title → `ok: false` with the same refusal text the page shows today; a brief longer than a link can hold → still `{ ok: false | true }`, never a redirect.
2. `home/app.test.js`: `startLabel(issue)` (copy it from `home/home.js` into `logic.js` with its test: "Start on #614" when an issue is picked on the "From an issue" tab, else "Start"); the `Start` view's tree: the same radios and names `startPage` draws (`from`, `issue`, `title`, `brief`, `also`, `way`, `mode`, `agent`, `custom`, `model.<key>`), the agent seg has class `seg agents`, `.mcol` has one `.mk` or `.mnone` for each kind in order (the by-position CSS rules of stage 2 depend on it), the checked defaults.
3. See both fail. Implement the route (read the `GET /start` route and the `startPage({...})` call: every value it passes becomes a field of the view, under the names above). In `POST /start`, `back(text)` and every other refusal answer, for a request with the JSON accept header, `{ ok: false, toast }` directly (do not redirect and do not draw the form). `Start` in `views.js`: what `startPage` draws, as `.shade` + `<div class="dlg">` over Home; in `main.js` the `start` route fetches `/api/start` and draws it; the search field fetches again with `q` and keeps every other input as the person left it (the form stays mounted and its inputs are `defaultChecked`/`defaultValue`; only the issue list changes); a `change` listener on the form keeps the Start button's text equal to `startLabel(...)`, as the listener in `home.js` does; a refusal's text is shown in the form's `.said` span (class `bad`), where the page shows it today, and the form stays as it is; a successful POST closes the dialog, shows the toast and, when `location` is a Track page, leaves to it, else goes Home and fetches Home again.
4. `home/layout-check.mjs`: add `["app start", "/app/start?repo=/r/forge", [".dlg", "form.start", ".wcard"]]`. The rules for the Start form (the issue list keeps a height; nothing is drawn over a control) are chosen by `label === "start"` in `inPage`: make that `label.endsWith("start")`, or they pass without running.

**Verify:** `node --test home/api.test.js home/app.test.js home/start.test.js && node home/layout-check.mjs --require`

## Task 6
**Switch over: `/`, `/backlog` and `/start` are the app**

**Exists because:** until this task the person still uses the old pages; nothing they asked for has changed for them.

**Model:** sonnet

**Files:** `home/server.js`, `home/app/logic.js`, `home/app/main.js`, `home/events.test.js`, `home/api.test.js`, `home/layout-check.mjs`, and each test file that requests `GET /`, `GET /backlog` or `GET /start` for HTML.

**Steps, test first:**
1. `home/api.test.js`: `GET /`, `GET /backlog?repo=…` and `GET /start?repo=…` answer the shell (the same body as `/app` did), with the page's title; `GET /app` is 404; `GET /?frame=1` is the shell too (no frame variant is left). `home/events.test.js`: the stream for Home sends `changed` when Home's data differs and not otherwise: keep the file's existing cases passing with the new digest, and add one that two digests one second apart with no change in between are equal, and that drawing for the stream starts no `gh` command.
2. See them fail. In `home/server.js`: the three GET routes answer the shell; remove the `/app*` shell paths and the `/app` prefix rule in `routeOf`; `/events` for Home: in `draw`, the Home branch returns `JSON.stringify(await homeData(here, s.query, { quiet: true, issues: false }))` in place of the drawn page (the same flags the HTML draw used: no `gh` command, `said` left unread). A redirect that ends on Home with a message (for example a Track page that is gone: `lost`, `?gone=1`) must still show its toast: `homeData` carries it in `toasts`.
3. Every existing test that asserted Home's, Backlog's or Start's HTML through these three routes now fails: run `node --test home/*.test.js` and work through the failures file by file. In this task move each to its JSON twin: the same seed, the same fact, asserted on `/api/home`, `/api/backlog` or `/api/start` (or on the POST's JSON answer). A test of something only a server page did (the no-script search form, the frame behind a dialog, `frame=1`) is deleted, and your report lists each deleted test with its reason. Tests that call `homePage`, `backlogPage` or `startPage` directly keep passing in this task (Task 7 deletes them with the functions).
4. `home/layout-check.mjs`: the pages are `/`, `/backlog`, `/start` again (drop the `/app` entries and keep their `must` selectors on the real addresses, including `.wcard` behind each dialog); the selectors now prove the app drew.
5. Run the whole verify. Then start the server from this worktree on another port (`node home/server.js --port 8811 --multiplexer relay`), open it in headless Chrome through the layout check's `--shots`, and look at Home, Backlog and Start at 390 px and 1280 px.

**Verify:** `node --test home/api.test.js home/events.test.js home/server.test.js home/backlog.test.js home/start.test.js home/answer.test.js && node home/layout-check.mjs --require`

## Task 7
**Delete the old Home, Backlog and Start, the frame, and `frame-src`**

**Exists because:** two renderers of one screen drift apart; and the CSP still allows frames only for a dialog that no longer has one.

**Model:** sonnet

**Files:** `home/page.js`, `home/home.js`, `home/live.js` (only if it has Home-only code), `home/server.js`, every `home/*.test.js` that the deletions touch, `home/AGENTS.md`, `AGENTS.md`, `docs/decisions/2026-12-18-web-home-client-app.md`.

**Steps:**
1. `home/page.js`: delete `homePage`, `laneHtml`, `rowHtml`, `backlogPage`, `startPage`, `segs`, `radio` and whatever else only they used. Before deleting an export, `grep -n "<name>" home/*.js`: `trackPage`, `confirmPage`, `releasePage` and the Track rail still use `requestBlock`, `toasts`, `pickMenu`, `repoMenu` or others: keep what they use. `dialog()` loses its `<iframe class="back">` (the `.shade` link stays; a confirm page opened from a Track or Chat page then shows a plain shade behind it, not Home: accepted until stage 5), and `layout`, `trackPage` and `trackView` lose their `framed` parameter; remove `frame=1` handling in `home/server.js`. The small text helpers Task 2 shared between `page.js` and the view code move to where their one remaining user is.
2. `home/home.js`: delete `homeKey` and its listener, the `[data-filter]` box code and the Start-label code (they live in `home/app/` now); keep the toasts, the refresh timer and the document save, which Track pages use. `home/home.test.js` keeps the tests of what stays.
3. `home/server.js`: `CSP` loses `frame-src 'self';`. The exact new string: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'`. Update the comment above `CSP` and the two places in `home/server.test.js` that hold the string.
4. Delete the tests of the deleted functions whose facts Task 6 already moved to JSON; your report lists each with the JSON test that covers it. A fact with no JSON twin gets one now.
5. `home/AGENTS.md`: rewrite the first paragraph's description of how pages are drawn: Home, Backlog and Start are the app (`home/app/main.js`, `views.js`, `logic.js`, `icons.js`, drawn from `GET /api/home`, `/api/backlog`, `/api/start`; a POST with `accept: application/json` answers JSON); Track, Chat, confirm pages from them and the release page are server HTML; the app needs JavaScript. Remove the sentences that are no longer true ("every form still works with no script" for these three pages; the `forge-refresh` tag for Home; "Start work shows Home in a frame behind its window"), and in the lock list's CSP bullet remove `frame-src` and its sentence. Keep every other lock bullet. Root `AGENTS.md`: the Test bullet names `home/app.test.js` through the existing `node --test home/*.test.js` (no change needed unless a sentence there is now false; `node --test home/load.test.js` checks some of its words).
6. `docs/decisions/2026-12-18-web-home-client-app.md`: in layer 1 replace the three-file sentence with the one-file fact from the top of this plan, and in **The app** replace "signals for state" with "hooks for state".
7. Run the whole verify and `bash hooks/glossary.test.sh home/AGENTS.md`.

**Verify:** `node --test home/app.test.js home/api.test.js home/server.test.js home/home.test.js home/track.test.js home/load.test.js && node home/layout-check.mjs --require`

## Not in this plan

- Track and Chat in the app, the optimistic chat message, and pictures (stages 5 and 6).
- A stream for the Backlog dialog (it has none today), sticky toasts that survive a visit to a Track page, Trusted Types, and any optimistic update of a row.
