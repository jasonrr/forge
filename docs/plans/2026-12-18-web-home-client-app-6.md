# Web Home client app, stage 5: Track and Chat in the app

**Goal:** Opening a track from Home, changing its tabs, answering, replying, pausing, taking a step, saving a design or plan and chatting all happen with no page load. A chat message shows at once, marked "Sending…"; it is matched to the stream's copy when that arrives; a refusal marks it failed with the reason and puts the text back in the box. The chat log keeps its place and its pieces across live updates and tab changes. This is stage 5 of six in the design. Pictures are not in this stage.

**Design:** `docs/decisions/2026-12-18-web-home-client-app.md`

**Branch:** `feat/web-home-client-app-6`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs && bash scripts/install-home.test.sh`

Followed: `home/AGENTS.md` (the Chat tab's rules: "A piece's id counts from the start of its own stream connection, so `chat.js` empties `#chat` and `#queued` when a connection opens: never keep a piece across connections"; "One `POST /chat/send` runs for a chat at a time"; stream identity and `gone`; the lock list), `docs/decisions/2026-12-12-web-home-track-page.md`, `docs/decisions/2026-12-15-web-home-live-and-edit.md` (the document editor's save rules), `docs/decisions/2026-12-17-terminal-chat.md`, and stage 4's app (`home/app/main.js` with the hooks `useState` and `useEffect` from `home/vendor/htm-preact.mjs`, `views.js`, `logic.js`; in `home/server.js`: `homeData`, `actsOf(lane, row, { here, up, started, agents, extra })`, `asJson`, `asks(...)` (it returns a confirm page with a `confirm` field that `asJson` turns into `{ ok: false, confirm }`), `SHELL` (address → title of the app's shell) and `APP_FILES`; in `home/page.js`: `reqOf(q, repo, releaseBase)`, `askFor(lane, row, repo, releaseBase)`, `toastOf`; `home/api.test.js`, `home/app.test.js`). Read those stage 4 files before any task: this plan names their functions as that stage's plan defined them, and where the merged code differs, the code wins. The chat stream keeps sending `{ id, html }` pieces made by `pieces()` in `home/chat-page.js`: they are not turned into components (about 100 lines of templates with 70 uses in `chat-page.test.js`).

Rules for every task: plain ES modules, no JSX, no build step, no new package. A dialog is `.shade` + `div.dlg`. An input a person can change uses `defaultValue`/`defaultChecked`. Use the words of `GLOSSARY.md`. No commit trailer and no AI attribution. Read `home/AGENTS.md` first. Every task leaves `GET /` and `GET /track` working.

## Task 1
**`GET /api/track`, and the chat posts speak the app's JSON**

**Exists because:** the app draws from data; the Track page's rail, tabs and panes exist today only as HTML made by `trackPage`.

**Model:** opus

**Files:** `home/server.js`, `home/chat-page.js`, `home/page.js` (only to share small text helpers), `home/api.test.js`, `home/chat-page.test.js`, `home/server.test.js`.

**Interface it gives.** `GET /api/track?repo=&path=&tab=&edit=&auto=` →

```
{ title, sub, place: {repo, track, tab}, tabs: [{key, label, on}], error, toasts, refreshing, codeChanged,
  pane: {kind: "doc", html | null, editable, edit: {text, base, file, branch} | null, tasks: [{n, title, done}], invite: {title, text, step: bool} | null}
      | {kind: "pr", row: {ref, title, meta, url} | null, html, invite}
      | {kind: "issues", rows: [{ref, title, meta, url}], invite}
      | {kind: "chat"},
  chat: null | {id, html},
  rail: { state: <what trackState() in model.js returns>, deliveries: [text], log: [{hash, subject, when}], ask: <askFor's result>, acts: [<act>] } }
```
Sources: `title`, `sub`, `error` are what `trackPage` puts in the bar and the error line; `toasts` is built as `homeData` builds it (`said` through `toastOf`, read only when `quiet` is false, then cleared); `refreshing` is `core.refreshing`; `codeChanged` is `changedCode()`; `place.repo` is `here.root`; `rail.state` is the object `trackState()` returns, unchanged; `pane.tasks` is what `planTasks()` returns, unchanged (use its own field names if they differ from the ones above). `pane.html` (design, plan and pull request text through `markdown()`), a question's `html` inside `ask`, and `chat.html` (the output of `chatTab()`, present on every tab when the track has a chat) are the only HTML strings. A track that is not one of the server's own rows answers 404 with `{ error, location: "/?repo=…&gone=1" }`. Each piece of `GET /chat/events` that shows a person's message gains a field `said` with the message's text (`{ id, html, said }`): the `u-` bubble of a `said` event, the `q-` piece of a queued one, the bubble a `sent` event makes, and the bubble of a `user_message_chunk` (a terminal chat's and a replay's copy). `POST /chat/end` with the JSON accept header answers `{ ok: false, confirm }` where it draws the confirm page today (it builds `confirmPage` in its own branch, with `confirmed: "1"` in the fields: give that result a `confirm: { text, action, fields, label }` field in the same form `asks` makes; the chat branch answers its own JSON, so return it as JSON there, not through `asJson`). The chat posts' JSON answer keeps `{ ok, said }` and gains `toast` (the same message as a toast object, tone "stop" for a refusal).

**Steps, test first:**
1. Read `trackView`, `trackOf`, `chatOf`, `termOf`, the `GET /track` route and `GET /chat/events` in `home/server.js`; `trackPage`, `docForm`, `tabStep` use, the rail in `home/page.js`; `trackState`, `planTasks`, `deliveryLines`, `termControls` in `home/model.js`; `core.trackDetail` in `home/load.js`; `chatTab` and `pieces` in `home/chat-page.js`. `trackData` must carry everything `trackPage` draws, as data, in the same order.
2. `home/api.test.js`, with `home/track.test.js`'s seeds: the view for each tab (design with text; design with none → `invite` with `step`; plan with tasks; pr; issues; chat), with `edit=1` (`pane.edit` has `text`, `base`, `file`, `branch`; a CRLF file has `edit: null`), for a track with no chat (no Chat tab in `tabs`, `chat: null`), with a terminal chat, with a relay chat (`chat.id` is the relay's id); `rail.acts` deep-equal what the HTML rail offers (assert against the same `actsOf` list the HTML is drawn from), including Pause; `rail.ask` for a request, a reply and an approval; every POST `fields` in `acts` and `ask` carries the place (`repo`, `track`, `tab`) so its JSON answer's `location` is the Track address; the 404; and no string outside `chat.html` and the `html` fields contains `<form` or `<button`. `home/chat-page.test.js`: the `said` and `sent` pieces carry `said` with the text. `home/server.test.js`: `POST /chat/end` with the JSON header → `confirm`; `POST /chat/send` refused → `{ ok: false, said, toast }`.
3. See them fail; implement `trackData(here, found, tab, { quiet, edit, releaseBase })` (the same inputs as `trackView`) and the route; the place: `trackView` already gives the Track page's forms their place (read what it passes as `extra` to `actsOf`, and the `place` object it gives `askUnder`, which hands it to `askFor` and `reqOf` in the `repo` position; `requestBlock(q, place)` shows the form). `trackData` passes exactly the same values, so the data's `fields` carry `repo`, `track` and `tab`. If `reqOf` or `askFor` cannot take a place object as they are, give them one parameter that is either a repository root (a string, as Home passes) or a place object, and keep Home's calls unchanged. `trackView` (`{ quiet, edit, live, releaseBase }`; `trackData` has no `live`) keeps drawing its HTML from the same lists until Task 6.

**Verify:** `node --test home/api.test.js home/chat-page.test.js home/server.test.js home/track.test.js`

## Task 2
**The app draws a Track page (all tabs but Chat), at a temporary address**

**Exists because:** this is the Track page as a client view; it lands beside the old one first.

**Model:** opus

**Files:** `home/app/views.js`, `home/app/logic.js`, `home/app/main.js`, `home/server.js`, `home/app.test.js`, `home/layout-check.mjs`.

**Interfaces it gives:** `#app{display:contents}` in `CSS` (`home/page.js`; add the file to this task): the rule `body:has(.track){display:grid;grid-template-rows:auto minmax(0,1fr);height:100dvh;overflow:hidden}` needs `header.bar` and `main.track` as the grid's two rows, and in the app they sit inside `<div id="app">`; without this the pane cannot scroll and the chat has no height. Check that Home, Backlog and Start draw the same with it (`node home/layout-check.mjs`). `routeOf`/`hrefOf` know the page `track` (params `repo`, `path`, `tab`, `edit`) under one constant `TRACK_PATH = "/app/track"` in `logic.js` (Task 5 sets it to `/track`); the shell also answers `GET /app/track` (add it to `SHELL` with the title "Track"; the app sets `document.title` from the data's `title`). Components `Track`, `Tabs`, `Rail`, `Pane` in `views.js`, hook-free, with the markup and classes `trackPage` draws (the phone layout of the rail as a strip under 820 px depends on them). `busy` keeps its inputs (`{ fields, openMenus }`); the scope is in `main.js`'s `isBusy`, which collects the fields: on a Track page it collects only fields inside `aside.rail` (a draft in the chat box or the editor must not hold a live update back; neither is redrawn by one). `Acts` and `Ask` take a `repo` prop today: read what they do with it; when they add it to a form's fields, make them add nothing the data's `fields` already hold, so a Track form posts its place once. `leftPlace(at, now)` compares `page` and `repo`: make it also compare the track's `path` (another tab of the same track is the same place; another track is not).

**Steps, test first:**
1. `home/app.test.js`: `routeOf`/`hrefOf` for a Track address with each tab and with `edit=1`; the vnode tree of `Track` for a design tab, a plan tab with tasks, a pr tab, an issues tab: the bar with "← Home" (a link to `/?repo=…`), the tabs as links with `on`, the rail's state, facts, Answer block and acts drawn by stage 4's `Ask` and `Acts`, the commit log; the Chat tab entry of `Tabs` is, in this task only, a plain link to the old page (`/track?…&tab=chat`); `leftPlace` for two tracks of one repository and for two tabs of one track. Class names: read them from `trackPage` in `home/page.js` and the `.track`, `.rail`, `.tpane`, `.tabs` rules in `CSS`; the test asserts `main.track`, `aside.rail`, the tab links and `.tpane`.
2. Implement. In `main.js`: the `track` route fetches `/api/track` with the route's params; a 404 answer goes to its `location` (Home with the "track is gone" toast); the stream is `/events?repo=…&path=…&tab=…&at=track` (the address `trackPage` gives `live()` today), reopened when the track or tab changes; on `changed` fetch again with `auto=1`; the same counter rule as Home for late answers. A link from Home to a track stays a normal page load in this task (it points at `/track`); only `/app/track` draws the new view.
3. `home/layout-check.mjs`: add "app track design" (`[".doc"]`), "app track plan", "app track pr", "app track issues" (each `[".tpane .row .ref"]`) at `/app/track?repo=/r/forge&path=/w/feat-x&tab=…`, the selectors of their old twins in `PAGES`. Add one rule for every page whose label has "track": `main.track`'s bottom edge is not below the window's height, and at 1280 px `.tpane` has `scrollHeight >= clientHeight` with a computed `overflow-y` of `auto` or `scroll` (the pane scrolls; the page does not).
4. Compare the 390 px and 1280 px pictures of `/app/track` and `/track` (`--shots`).

**Verify:** `node --test home/app.test.js home/api.test.js && node home/layout-check.mjs --require`

## Task 3
**The document editor in the app**

**Exists because:** saving a design or plan loads the page again today, and a refused save needs a recovery page; in the app the form simply stays.

**Model:** sonnet

**Files:** `home/app/views.js`, `home/app/main.js`, `home/app/logic.js`, `home/server.js` (the `/doc` route), `home/doc.test.js`, `home/app.test.js`.

**Steps, test first:**
1. Read the document save in `home/home.js` (the submit listener for the editor: the 1 MiB check, the double-save guard, the rule that typing during a save keeps the form and moves `base`) and its tests in `home/home.test.js`; read `POST /doc` in `home/server.js`.
2. `home/app.test.js`: two pure functions in `logic.js`: `docTooBig(text, base)` (the same rule as the listener in `home.js`, with line ends made `\n` first as it does) and `afterSave(result, before, now)` → `{ toast, base?, go? }` (`result` is the JSON answer of `POST /doc`, `{ ok, said, location }`, or `null` when the request failed; `before` is the text that was sent; `now` is the textarea's text when the answer came), with the cases the `home.test.js` document-save test has (saved and nothing typed since → go to the tab without `edit`; saved but text changed since → stay, the submitted text becomes the next `base`; refused → stay with the toast; a network failure → stay). The `Doc` view's tree: `form.docedit` with a `textarea` (`defaultValue`), hidden `base`, `file`, `branch`, `track`, `tab`, `repo`, keyed on `file`.
3. `home/doc.test.js`: `POST /doc` with the JSON header answers JSON for every outcome: check each `return` of the route (a gone track, a refusal, a save, the catch). It keeps its HTML answers for a request without the header until Task 6.
4. Implement: `/app/track?…&edit=1` fetches `/api/track?edit=1` and draws `Doc`; the submit branch in `main.js` uses the two functions; success is `history.replaceState` to the tab without `edit` and a new fetch. `main.js`'s `onSubmit` handles every form and, after a success, sets fields back to `defaultValue`: it must return at once for `form.docedit` (the document's own branch owns that form), and when a save worked but the text changed since, that branch sets the hidden `base` and the textarea's `defaultValue` to the sent text and leaves the textarea's value alone.

**Verify:** `node --test home/doc.test.js home/app.test.js home/save-doc.test.js`

## Task 4
**Chat in the app, with the message shown at once**

**Exists because:** this is the smooth chat the person asked for: today the message appears about 2 s after Send, when the stream sends it back.

**Model:** opus

**Files:** `home/app/chat.js` (new; add to `APP_FILES`), `home/app/logic.js`, `home/app/views.js`, `home/app/main.js`, `home/chat-page.js` (two CSS rules), `home/server.js` (the shell's head), `home/chat.test.js`, `home/app.test.js`, `home/layout-check.mjs`.

**Interfaces it gives:** `home/app/chat.js` exports `mountChat(root, { onToast, onChanged })` → a function that unmounts (closes the stream, removes listeners), and a hook component `Chat({ chat, hidden })`. `logic.js` exports `norm(text)` (runs of white space to one space, trimmed) and `settle(pending, event)` → the next `pending` or `null`, where `pending` is `{ text, state: "sending" | "sent" | "failed", why }` and `event` is `{ piece: {id, said} }`, `{ open: true }`, `{ ok: true }` or `{ refused: why }`.

**The rules of the shown-at-once message** (there is at most one: the server refuses a second send while one is on its way):
1. On Send: append `<div class="user pend"><div>the text</div><span class="mono">Sending…</span></div>` (the stream's own bubble is `<div class="user"><div>text</div></div>`, and `.user>div` carries its look; build it with `createElement` and `textContent`, never `innerHTML`), keep it the last child of `#chat`, scroll the log to the bottom, empty the box (it stays usable), keep Send off until the post answers.
2. A piece with `said` whose `norm` equals the pending text's `norm` → remove the bubble (the stream's copy replaces it, also when it is a queued `q-` piece). This can come before the post answers. Only a piece whose id was not drawn before counts (a piece that updates a bubble already in the log is not the echo).
3. The post answers `ok` first → "Sending…" goes; the bubble waits. Then any piece with `said` removes it (a terminal chat may rewrite the text, so equality is not required once the send is known to have worked).
4. The stream opens again (a replay: every id starts over, and `#chat` is emptied as today) → a "sent" bubble is dropped (the replay has the message); a "sending" one is put back as the last child and, from then until the post answers, no piece removes it (the replay repeats old messages, and one of them may have the same words); when the post then answers `ok`, rule 3 applies. Accepted: in that rare case the bubble can go a moment before the replay reaches the message.
5. Refused, or the network failed → class `failed`, the reason in a line under the text, the text put back at the start of the box (before anything typed since), and the toast. The failed bubble goes on the next send.
6. Nothing ever echoes (a terminal chat with no session file) → the bubble stays until a reconnect or leaving.

**Steps, test first:**
1. `home/app.test.js`: `norm` and `settle` for each rule above (rule 2 with an id seen before; rule 4 with an old piece of the same words). A walk of the app's source files: the words `innerHTML`, `outerHTML` and `dangerouslySetInnerHTML` appear only in the `Markdown` and `Icon` components and in `app/chat.js`.
2. `home/chat.test.js` (it loads the chat script in `node:vm` with a hand-made document): point it at `mountChat`, keep its cases, change the Restart case to assert `onChanged` was called (no `location.reload()`) and the toast case to assert `onToast`, and add: the bubble is in `#chat` before the post's promise resolves; echo before `ok`; `ok` before echo; a refusal (bubble `failed`, text back in the box before newer typing); a reconnect with a "sending" and with a "sent" bubble; one Send makes exactly one `fetch`; Enter in a textarea outside the chat's root does nothing.
3. Implement `mountChat`. Two rules first. (a) Every listener is on `root` or on an element inside it, never on `document`: `home/chat.js` listens on `document` for `submit`, `click` and `keydown`, and its Enter rule submits the form of any textarea; in the app a mounted chat would save the document editor on Enter. The Enter rule acts only on the chat's own box. (b) `main.js`'s `onSubmit` handles every form under the app's root: make it return at once for a form whose `action` path starts with `/chat/`, so `mountChat` alone posts the chat's forms. Then move the code of `home/chat.js` into it nearly as it is (draw by id keeping an open `<details>`, `q-` pieces to `#queued`, both boxes emptied on `open`, `gone`, `sendOff` from `data-send-off`, the send key in `localStorage["forge.send"]`, Stop, unqueue, Answer), replace `#posting`'s "Sending…" line with the bubble, replace `location.reload()` after Restart, and what the script does on `gone` with `{ changed: true }`, by `onChanged()` (the app fetches `/api/track` again; its answer's `chat.id` is the new chat's id, and a new id mounts a new chat), replace the `forge-toast` event by `onToast(toast)` and keep the `#said` line as it is, and post End session with the JSON header so its `confirm` reaches the app's `Confirm` dialog.
4. `Chat` component: it puts `chat.html` into its root once for each `chat.id` (the element is keyed by the id; a later render with other `html` and the same id must not touch the node: test this with two renders), runs `mountChat` in an effect, stays mounted but `hidden` while another tab of the same track shows, and saves `#log`'s `scrollTop` in a variable when it becomes hidden and sets it again when shown. `Chat` is the one component outside `main.js` that uses hooks (`useEffect`, `useRef` from the vendor file). It unmounts when the person leaves the track. `Track` draws it for `pane.kind === "chat"` and keeps it for the other tabs; the Chat entry of `Tabs` becomes an app link.
5. The shell links `/chat.css` always. `CHAT_CSS` gains two rules inside its `@scope (.chatbox)` block: `.user>.mono{grid-column:2;justify-self:end;color:var(--muted);font-size:12px}` (the "Sending…" line and the reason) and `.user.failed>div{border:1px solid var(--fail)}`, each selector declared once (`chat-page.test.js` checks that). `CHAT_CSS` starts with a `:root{…}` block of its own colours, now loaded on every page: add a test that no custom property it sets is also set in `CSS` of `home/page.js`.
6. `home/layout-check.mjs`: add "app track chat" with the old chat page's selectors (`[".chat .user", ".chat .asst p", ".chat .tools .t1"]`) plus `.compose form[action='/chat/send']`; on that page, before the rules run, add a pending and a failed bubble with the markup of rule 1 (as the check adds a toast on Home), so the rules see them; and on "app track design" assert that the hidden chat's root has a height of 0.

**Verify:** `node --test home/chat.test.js home/app.test.js home/chat-page.test.js && node home/layout-check.mjs --require`

## Task 5
**Switch over: `/track` is the app**

**Exists because:** until this task the person still gets the old Track page.

**Model:** sonnet

**Files:** `home/server.js`, `home/app/logic.js`, `home/events.test.js`, `home/track.test.js`, `home/server.test.js`, `home/api.test.js`, `home/layout-check.mjs`.

**Steps:** `TRACK_PATH = "/track"`; `GET /track` answers the shell and `/app/track` is gone; `afterPost` (`logic.js`) has a branch that answers `leave` for a `location` that matches `/^\/track(\?|$)/`: remove it, because `routeOf` now knows the address and the `go` branch takes it (test: an answer with `location: "/track?repo=…&path=…"` gives `go` with page `track` and no `leave`); a row's link on Home (`Row` in `views.js`) is an app link, handled by `main.js`'s `onClick` like the other routes; `/events` for a track digests `JSON.stringify(await trackData(…, { quiet: true }))` in place of the drawn page (keep `home/events.test.js`'s cases passing). Run `node --test home/*.test.js` and move each failing test of the old page's HTML to its JSON twin on `/api/track` (or delete it with its reason in your report, when it tests something only a server page did). `home/layout-check.mjs`: the track pages are at `/track` again. Then prove "no page load" in `home/layout-check.mjs` itself, which already has the seeded server, Chrome and the CDP `send`/`run` helpers: after the pages, one more step at 1280 px: load `/`, set `window.__same = 1`, click the seeded track's row link, wait for `main.track`, click the Plan tab and wait for `.tpane .row .ref`, click the Chat tab and wait for `.chat .user`, click "← Home" and wait for `.wcard`; fail with a line `walk: the page loaded again` unless `window.__same === 1` at the end.

**Verify:** `node --test home/api.test.js home/events.test.js home/track.test.js home/server.test.js && node home/layout-check.mjs --require`

## Task 6
**Delete the old Track and Chat pages and their scripts**

**Exists because:** two renderers of one screen drift apart.

**Model:** sonnet

**Files:** `home/home.js`, `home/live.js`, `home/chat.js` (all deleted, with their routes), `home/page.js`, `home/chat-page.js`, `home/server.js`, the test files of what is deleted, `home/AGENTS.md`, `AGENTS.md`.

**Steps:** delete the three scripts and `GET /home.js`, `/live.js`, `/chat.js`; in `home/page.js` delete `trackPage`, `docForm`, `docRecoveryPage`, `requestBlock`, `askUnder`, the reply forms, `toasts`, `pickMenu`, and every other function, constant or CSS-free helper that only they used (`live`, `again`, `typing`, `saidToast`, `HOME_JS` and the like, where they exist: `grep` each name across `home/` first, tests included; `home/app.test.js` imports `toasts`, `askUnder` and `requestBlock` to compare the app's trees with the HTML: delete those comparisons, the trees keep their own assertions; `releasePage`, `confirmPage`, `layout`, `esc`, `post`, `CSS`, `TABS`, `trackHref` stay; `chat-page.js` imports from `page.js`); `trackView` and the HTML half of the `actions` closure in `server.js`; the `<noscript>` and `<script src="/chat.js">` tail at the end of `chatTab`'s template in `home/chat-page.js`. Keep `confirmPage` and the 303 answers for a POST without the JSON header: `home/answer.test.js` pins them and they are the server's plain fallback. Delete `home/live.test.js` and `home/home.test.js` (their rules live in `app.test.js`; before deleting, check each of their test names against `app.test.js` and port any rule with no twin), the HTML answers of `POST /doc`, the recovery-page tests, and the tests of deleted functions whose facts have a JSON twin; your report lists each with its twin. `home/AGENTS.md`: rewrite the description of the Track page and the Chat tab for the app (which module does what; the shown-at-once message and its six rules in two sentences; `busy` on a Track page looks only at the rail), remove sentences that are no longer true (the `forge-refresh` tag, "every form still works with no script", `live.js` swapping the rail), keep every lock bullet and every rule about ids, streams and `gone`. Root `AGENTS.md`: fix any sentence that names a deleted file.

**Verify:** `node --test home/app.test.js home/api.test.js home/chat.test.js home/chat-page.test.js home/server.test.js home/load.test.js && node home/layout-check.mjs --require`

## Not in this plan

- Pictures in chat (the last stage).
- A token from the engine to match a sent message (the echo reaches the stream before the post answers, so it would not help), chat events as components, a prompt on leaving the editor with unsaved text (none exists today), more than one shown-at-once message.
