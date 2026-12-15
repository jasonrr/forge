# Web Home updates live, edits a design or a plan, and opens an agent's tab

Goal: web Home (`home/`) shows a local change in about 2 seconds with no reload, lets the person edit a track's design or plan in place, and has a button to an agent's Herdr tab.

**Design:** `docs/decisions/2026-12-15-web-home-live-and-edit.md`

Branch: `feat/web-home-live-and-edit`

Verify the whole feature: `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh && bash hooks/standards.test.sh`

Rules for every task (each task repeats what it needs):

- Read `home/AGENTS.md` and `herdr/mods/forge/AGENTS.md` before a change. No package, no build step, no inline script. Every value in HTML passes through `esc` (`home/page.js`). A POST never trusts a path from a form: it sends `repo`, `track` and `tab`, and the server finds the object again in its own rows (`trackOf` in `home/server.js`).
- Use the words of `GLOSSARY.md`. Run `bash hooks/glossary.test.sh <each file you changed>`.
- Records followed: `docs/learnings.md` line 81 (a stated property needs a test that names it), 133 (a fake for a `herdr-app` refusal must exit 1), 360 (see each new test fail before the code exists), 1035 (a stream that ends on purpose says what the reader does), 1062 (the reload tag is in `<noscript>`; `home.js` runs the timer), 1063 (run `node --test herdr/mods/forge/*.test.js home/*.test.js` after a change to `main.js`).
- Tests use `node:test` and `node:assert/strict`, as every `*.test.js` beside them.

## Task 1
**The loader core saves a design or a plan (`saveDoc`)**

**Exists because:** the save rule (write, else merge, else conflict and an agent) is inside native Home's `save` in `herdr/mods/forge/main.js` lines 814 to 838; web Home cannot call it, and a second copy would drift.

**Model:** sonnet

**Files:** `herdr/mods/forge/load.js`, new `herdr/mods/forge/save-doc.test.js`.

**Interfaces.**
- Takes from the adapter two new methods (Task 2 and Task 3 give them; this task's tests pass a fake):
  - `A.writeText(path, text, expected)`: writes `text` to `path` only when the file's text now equals `expected` (`null` means the file must not exist); rejects with any Error when it does not match.
  - `A.scratch()`: resolves the path of a folder that exists and that the adapter may write in.
  - Already there: `A.readText(path, on)` (rejects when the file is absent), `A.exec(cmd, args, opts)` resolving `{ code, stdout, stderr }`.
- Gives, as a method of the object `createLoader` returns, beside `pause` and `step`:

```js
// Saves the text of a track's design or plan. it: the track's item (it.path, it[tab] the file's path from the worktree root). tab: "design" | "plan".
// text: what the person wrote. base: the file's text when they started. Gives exactly one of { done: { text, bad } } or { refused: text }.
async saveDoc(it, tab, text, base, { agent = null, on = null } = {})
```

- Rule, in this order (it is native Home's rule, line for line):
  1. `tab` is not `"design"` or `"plan"`, or `it?.path` or `it?.[tab]` is empty: `{ refused: "That file is not on this track now. Nothing was saved." }`.
  2. `path = `${it.path}/${it[tab]}``. Try `await A.writeText(path, text, base)`. No throw: `{ done: { text: "Saved.", bad: false } }`.
  3. It threw: read the file now: `raw = await A.readText(path, on).catch(() => null)`, `theirs = raw ?? ""`. When `raw === text` (the file already holds what the person wrote: a Save sent twice), give `{ done: { text: "Saved.", bad: false } }` and run nothing more. Else `dir = await A.scratch()`, `tmp = `${dir}/${Date.now()}-${Math.random().toString(36).slice(2)}``. Write three files with `A.writeText(`${tmp}.base`, base, null)`, `.ours` with `text`, `.theirs` with `theirs`. Run `A.exec("git", ["merge-file", "-p", "-L", "yours", "-L", "before", "-L", "agent", `${tmp}.ours`, `${tmp}.base`, `${tmp}.theirs`], { on })`.
  4. `r.code` is not a number from 0 to 127: `{ refused: `The merge failed: ${(r.stderr || "git merge-file error").trim()}. Nothing was saved. Your text is still in the box.` }`. Never write `r.stdout` in this case.
  5. `await A.writeText(path, r.stdout, raw)`. If this throws: `{ refused: "The file changed again while it was saved. Nothing was saved. Your text is still in the box. Save again." }`.
  6. `r.code === 0`: `{ done: { text: "Merged with the agent's edit and saved.", bad: false } }`.
  7. Else (a conflict): start one agent with the core's own `this.openAgent(it.path, `Resolve the conflict markers in ${it[tab]} (yours = the person's edit, agent = your earlier write); keep both intents, then stop.`, { agent, on, track: it })` and give `{ done: { text: "Saved with conflict markers. An agent is resolving them.", bad: false } }`. When `openAgent` throws: `{ done: { text: `Saved with conflict markers, and no agent started: ${e?.message ?? e}`, bad: true } }`. This start has no `unread` and no `moved` check, on purpose: the file is already written.
  8. In a `finally`, remove the three temp files with `A.exec("rm", ["-f", ...]).catch(() => {})` when `tmp` was set.
  9. Any other throw (step 3's temp writes, the exec): `{ refused: `The save failed: ${e?.message ?? e}. Your text is still in the box.` }`.

**Steps, test first.**
1. Write `herdr/mods/forge/save-doc.test.js`. Import `{ createLoader }` from `./load.js`. Do not import `./load.test.js` (importing a test file runs its tests; `home/fake.js` line 1 says the same): copy its `fake(run, over)` function (lines 12 to 28) into this file. Build `const files = new Map()`; pass `fake(run, { writeText, scratch, readText })` where `writeText(path, text, expected)` throws `new Error("stale")` unless `(files.get(path) ?? null) === expected` and else sets it; `readText` rejects for a missing key; `scratch: async () => "/tmp/s"`; `run` answers `git merge-file` with the result the test sets and `rm` with code 0. Tests, one `test()` each: (a) clean write gives "Saved." and the file holds the text; (b) stale file and merge code 0 gives the "Merged" line, the file holds `r.stdout`, no agent opened (`f.opened.length === 0`); (c) merge code 1 writes the markers, opens one agent in `it.path` whose task includes the file's path, and gives the conflict line; (d) merge code 255 gives the refusal and leaves the file as the agent wrote it; (e) merge exec resolving `{ code: null }` the same; (f) `tab: "pr"` and an item with no `design` are refused and nothing is written or run; (g) the file removed since (`raw` null): the three temp files are written with `theirs` `""` and the final write expects `null`; (h) the three temp files are removed (an `rm -f` call with all three paths) after b, c and d; (i) `openAgent` throwing gives the bad done line; (j) the same Save sent twice: after case (c), call `saveDoc` again with the same `text` and `base`: it gives "Saved.", runs no `git`, writes nothing and opens no second agent. The item: `{ path: "/w/x", branch: "feat/x", root: "/r", design: "docs/decisions/d.md", plan: null }`.
2. Run it and see it fail (`saveDoc` is not a function).
3. Add `saveDoc` to `load.js` after `step`, with a comment of its own above it. Do not change the comment at lines 364 to 367: `load.test.js` line 658 asserts its exact words (`ponytail: the engine actions (answer, reply, archive, pause, step) live in the loader core`). `load.test.js` line 286 forbids a bare `exec(` or `readTextFile(` in `load.js`: every call goes through `A.`.
4. Run `node --test herdr/mods/forge/load.test.js` too: it must still pass.

**Verify:** `node --test herdr/mods/forge/save-doc.test.js herdr/mods/forge/load.test.js`

## Task 2
**Native Home saves through `saveDoc`**

**Exists because:** with two copies of the save rule, a fix to one Home leaves the other wrong; the design says both Homes call the core.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/fake-herdr.js` (only if a test needs a stand-in it lacks), new `herdr/mods/forge/save-native.test.js`.

**Interfaces.** Takes `core.saveDoc(it, tab, text, base, { agent, on })` from Task 1 (results `{ done: { text, bad } }` or `{ refused }`). Gives the two adapter methods to the core, in `herdrAdapter` (`main.js` lines 61 to 75):

```js
writeText: (path, text, expected) => writeTextFile(path, text, expected), // Herdr's own compare-and-write: rejects when the file is not `expected`
scratch: async () => { const dir = `${appHome()}/data/forge-merge`; await mkdir(dir, { recursive: true }); return dir; },
```

**Steps, test first.**
1. Write `herdr/mods/forge/save-native.test.js` on the pattern of `herdr/mods/forge/answer-line.test.js` (it runs the real `main.js` on `fake-herdr.js`). One test: a track pane in edit mode whose `core.saveDoc` is replaced by a stub that records its arguments and resolves `{ done: { text: "Saved.", bad: false } }`; call `save`; assert the stub got the track's item, the open tab, the editor's text and `editBase`; assert `editing` is false after. A second test: the stub resolves `{ refused: "x" }`; assert `editing` is still true, the editor is kept, and one toast with `refused: "x"` was made (`this.toast`). `fake-herdr.js` alone gives a Home view (`props = () => ({ view: "home" })`), and `save` needs `this.track()`. Build the track pane the way `herdr/mods/forge/row-action.test.js` does (its `pane()` helper and `p.tap(...)`, used near line 166: read it and copy the helper). Then set on the view: `view.tab = "design"; view.editing = true; view.editor = { value: () => "new" }; view.editBase = "old"; view.docs = { design: { rel: view.track().design, text: "old" } }`. If `view.track()` is still null in that pane, replace it for the test: `view.track = () => ({ path: "/w/x", branch: "feat/x", design: "docs/decisions/d.md", plan: null, agents: [] })`.
2. See it fail.
3. Replace the body of `save(cx)` (lines 814 to 838) with: the `saving` guard as now; `const tr = this.track(), d = this.docs[this.tab]; if (!tr || !d) return;`; `const r = await this.core.saveDoc(tr, this.tab, this.editor.value(), this.editBase, { on: this.on });`; on `r.refused`: `this.toast({ refused: r.refused }, cx)` and return with the editor kept; on `r.done`: `this.saveMsg = r.done.text`, then the line that is there now (`this.docs = {}; this.editing = false; this.editor = null; this.editBase = null; this.loadDoc(cx); cx.notify();`). Keep `finally { this.saving = false; }`. Remove imports that nothing uses any more (`writeFile` if unused; `mkdir` is used by `scratch`). `tr` here is the track item: check that `tr.design` and `tr.plan` are the files' paths from the worktree root (the old code used `d.rel`, set from `tr[key]` in `loadDoc`); they are the same value.
4. In `herdr/mods/forge/AGENTS.md` change the adapter list "(`exec`, `cache`, `home`, `readText`, `folders`, `agents`, `agentKinds`, `openAgent`, and web Home's `digest`, which native Home does not have)" to also name `writeText` and `scratch`, add a new sentence after the sentence that starts "The engine actions are" (do not change that sentence: `load.test.js` line 671 matches it with a regex): "`saveDoc` in `load.js` saves a track's design or plan for both Homes (write, else `git merge-file`, else conflict markers and one agent); it reads no engine.", and change "except the one that resolves a save conflict (`save`)" to "(`saveDoc` in `load.js`)".

**Verify:** `node --test herdr/mods/forge/save-native.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-block.test.js`

## Task 3
**The Track page edits a design or a plan**

**Exists because:** web Home shows a design read only; the person must leave Home to change one line.

**Model:** sonnet

**Files:** `home/adapter.js`, `home/fake.js`, `home/page.js`, `home/server.js`, new `home/doc.test.js`, `home/AGENTS.md`.

**Interfaces.** Takes `core.saveDoc` (Task 1). Gives:
- `nodeAdapter` in `home/adapter.js` gains `writeText(path, text, expected)` and `scratch()`. `writeText`: read the file now (`null` when absent: catch `ENOENT` only); when it does not equal `expected` throw `new Error("stale")`; else write `${path}.forge-${process.pid}-${Date.now()}` with `node:fs/promises` `writeFile` and `rename` it onto `path` (remove the temp file if the rename throws). Above it write the comment `// ponytail: compare, then rename: an agent's write in the few milliseconds between the two is replaced unseen, and a symlink becomes a plain file. Upgrade to a lock file beside the document if that is ever seen.` `scratch`: `mkdtemp`-free: `const dir = join(tmpdir(), "forge-merge"); await mkdir(dir, { recursive: true }); return dir;`. Put both through the `fs` object the adapter already takes (`defaultFs`, line 10) so a test passes its own.
- `fakeCore` in `home/fake.js` gains a Map `files` (path to text), which it also returns (`{ core, A, store, calls, opened, files }`). Its fake `A` gets `writeText(path, text, expected)` (throws `new Error("stale")` unless `(files.get(path) ?? null) === expected`, else sets it), `scratch: async () => "/tmp/s"`, and its `readText` now resolves `files.get(path)` when the Map has the path and throws as before when not. `over` can still replace each.
- `trackPage` (`home/page.js` line 295) takes two new fields: `edit` (`null`, or `{ text, base }`: what the two textareas hold) and `live` (boolean, default true; Task 7 reads it, this task only passes it on). Design and Plan tabs, when `detail.text !== null`, `it[tab]` is set and `detail.text` has no `\r` in it (a file with CRLF line ends gets no Edit link: a browser sends back `\n`, and every save would be a merge):
  - `edit` null: draw an Edit link before the text: `link(trackHref(repo, track, tab) + "&edit=1", "Edit", "btn secondary")`.
  - `edit` set: in place of the `<div class="doc">`, draw

```html
<form method="post" action="/doc" class="docedit">
  <!-- hidden repo, track, tab: `repoField(place)` (page.js line 126) makes them from the `place` that trackPage already has -->
  <textarea name="base" hidden>
ESCAPED edit.base</textarea>
  <textarea name="text" rows="30" spellcheck="false">
ESCAPED edit.text</textarea>
  <div class="row"><a class="btn secondary" href="THE TAB WITHOUT edit=1">Cancel</a><button>Save</button></div>
</form>
```

  Put one `\n` right after each `<textarea ...>` tag, as shown: the HTML parser drops the first newline after the tag, so without it a file that starts with an empty line would come back changed. The page has a `<textarea>`, so `typing(html)` is already true and the page gets no reload tag: assert it.
- In `createApp`, move the part of the `GET /track` route that comes after `found` is known (lines 144 to 152: `tab`, `relay`, `detail`, the forms, `trackPage`) into one inner function `trackView(here, found, tab, { quiet, framed, edit = null, live = true })` that resolves `{ status: 200, body }`. It never calls `open`. `GET /track` calls it; its behaviour does not change. `GET /track` passes `edit: { text: detail.text, base: detail.text }` when `query.get("edit") === "1"` and `tab` is `design` or `plan` (so `trackView` reads `detail` first, then builds `edit` when its option `edit` is `true`; a `{ text, base }` object is used as given).
- `POST /doc` in `home/server.js`, built like `POST /next` (lines 264 to 279): inside `act(..., gone)`; `await A.look()`; `here = hereOf(form)`; `found = trackOf(here, form.get("track"))`; no row: `gone("That track is gone (paused, merged or removed). Nothing was saved.")`; `tab = form.get("tab")`; `r = await core.saveDoc(found.row.item, tab, form.get("text") ?? "", form.get("base") ?? "", { on: null })`. A browser sends a textarea's line ends as `\r\n`: turn `\r\n` into `\n` in both `text` and `base` before the call. `r.refused`: set `said = { text: r.refused, bad: true }` and `return trackView(here, found, tab, { quiet: false, framed: false, edit: { text, base }, live: false })` (`act` gives back what its function returns, so this 200 is the answer), so no text is lost; do not redirect. `live: false` matters: this page's address is `/doc`, which no GET serves, so it must not follow the stream or load itself again. `r.done`: `said = { text: r.done.text, bad: r.done.bad }`, then force the tab's detail to be read again the way `POST /refresh` does (lines 223 to 231), and `return home` (the 303 back to the tab, with no `edit`).
- `MAX_BODY` (line 366) is 65536 bytes and a form now carries a file twice. Raise it to `1048576` and name the reason in its comment. A body over the limit keeps its present answer.

**Steps, test first.**
1. Write `home/doc.test.js` with the helpers `rq` and `mk` copied from `home/server.test.js` lines 11 and 12, and `fakeCore`, `seed` from `./fake.js`. Make the seeded track have a design: after `seed(f)`, set what `seed` sets for `/w/feat-x` so that the row's item has `design: "docs/decisions/d.md"`, and put `"# d\n"` in `f.files` at `/w/feat-x/docs/decisions/d.md`. Read `home/track.test.js` for how the existing tests seed a design. Tests: (a) `GET /track?...&tab=design` has the Edit link and no `<textarea name="text"`; (b) with `&edit=1` it has the form with `action="/doc"`, both textareas holding the escaped text (use a text with `<b>&"` in it and assert it is escaped), hidden `repo`, `track`, `tab`, and no `forge-refresh` tag; (c) `edit=1` on `tab=pr` draws no form; (d) `POST /doc` with a matching `base` writes the file, answers 303 to the tab, and the next GET shows "Saved."; (e) `\r\n` in the form reaches `writeText` as `\n`; (f) a `track` that is no row writes nothing; (g) a refused save (make `A.exec` answer `git merge-file` with code 255 and `writeText` throw on the first call) answers 200 with the person's text still in the textarea; (h) a form `track` of `../../etc` writes nothing (the path comes from the row); (i) a file whose text has `\r\n` draws no Edit link and, with `edit=1`, no form; (j) a file that starts with an empty line comes back from a parse of the page unchanged (assert the HTML has `>\n\n` after the `name="text"` tag for the text `"\n# d\n"`); (k) the refused page of (g) has no `forge-refresh` tag.
2. See it fail. Then implement in the order adapter, fake, page, server.
3. CSS for `.docedit` goes in `page.js`'s `CSS` with the sizes other forms use: the textarea is full width, `font: 13px ui-monospace, SFMono-Regular, Menlo, monospace`, `field-sizing: content`, `min-height: 50vh`.
4. `home/AGENTS.md`: after the sentence about `POST /pause` and `POST /next`, add: "`POST /doc` saves a design or a plan through the loader core's `saveDoc`: the form sends `track`, `tab`, the text and `base` (the text as read), the server finds the file from its own row, and a refusal draws the edit page again with the text kept." Do not change the sentence before it: `load.test.js` line 674 matches "run in the loader core (`pause` and `step` in `load.js`)". Add to the lock list one line: "`POST /doc` writes a track's design or plan with no release code. Accepted: the same person (the Origin check, the tailnet allow list) can already start an agent on that track with any text; the file is found from the server's own row."

**Verify:** `node --test home/doc.test.js home/server.test.js home/track.test.js home/adapter.test.js`

## Task 4
**A row's button goes to its agent's tab**

**Exists because:** `WEB_STEPS` maps `tab` and `focus` to `"none"`, so from web Home there is no way to an agent's Herdr tab.

**Model:** sonnet

**Files:** `home/herdr-app.js`, `home/herdr-app.test.js`, `home/relay.js`, `home/adapter.js`, `home/fake.js`, `home/server.js`, `herdr/mods/forge/row-action.test.js`, new `home/focus.test.js`, `home/AGENTS.md`.

**Interfaces.**
- `herdrApp(exec)` in `home/herdr-app.js` gains a fourth function: `async focus(address)` runs `exec("herdr-app", ["do", "agent.focus", "--terminal", address])` and throws `new Error((r.stderr || r.stdout || "the multiplexer refused").trim())` on a non-zero code, exactly as `open` does (lines 48 to 58). The command was checked against `herdr-app commands`: `{"name":"agent.focus","args":[{"name":"terminal","required":true}]}`. Change the file's first comment from "the same three functions (look, kinds, open)" to four, and the same words in `home/relay.js` and `home/AGENTS.md`. `relayMux` in `home/relay.js` gets `async focus() { throw new Error("a relay agent has no tab"); }`.
- `nodeAdapter` gains `focus: (address) => mux.focus(address)` where `mux` is the Herdr app's file, also when `--multiplexer relay` is set (read how `mux` and `also` are held in `nodeAdapter`, lines 39 to 65, and call the `herdrApp` one). `fakeCore`'s `A` gains `focus: async (address) => { focused.push(address); }` and returns `focused`.
- `WEB_STEPS` (`home/server.js` line 39) becomes `{ issue: "link", draft: "link", design: "post", remove: "post", agent: "post", tab: "focus", focus: "focus" }`.
- New exported function in `home/server.js`: `agentOf(row, step, agents)`: the agent a `tab` or `focus` step goes to, or null. `step.address` when set: the agent in `agents` with that address. Else the track's lead agent: `row.item?.agents ? lead(row.item) : null` from `model.js` (`lead` throws on an item with no `agents`; native Home's `runTab`, `main.js` lines 451 to 456, guards it the same way). An item's own agents are only `{ address, status, tone }`, so take the address and find the agent with that address in `agents` (the adapter's rows: they carry `mux: "relay"` for a relay agent, `home/relay.js` `look`). Else, for an item with a run, the agent in `agents` whose `track` or `cwd` equals `row.item.run.worktree`. `agents` is `A.agents(null)`. The result is always a row of `agents`, or null (also when `agents` is null: unread).
- `actOf(lane, row, { here, up, started, agents })` for `how === "focus"`: `const a = agentOf(row, s, agents)`; none: `null`; `a.mux === "relay"`: `{ label: s.label, href: trackHref(here.root, row.item.path, "chat") }` (import `trackHref` from `page.js`; export it there if it is not exported); else `{ label: s.label, post: "/focus", fields: { key: row.key, repo: here?.root ?? "" } }`. Every caller of `actOf` in `server.js` passes `agents: A.agents(null)`. In `POST /next`, `find` (line 270) accepts a row when `actOf(...)?.post` is truthy: change that test to `actOf(...)?.post === "/next"`, because a row can now have `post: "/focus"`.
- `POST /focus`: inside `act(..., gone)`; `await A.look()`; find the row by `form.get("key")` in `core.homeLanes(here).lanes` as `POST /next` does; compute `actOf` again; when it gives no `post: "/focus"`: `gone("That row has no agent tab now. Nothing ran.")`; else `await A.focus(agentOf(...).address)`; a throw: `gone(`The tab did not open: ${e?.message ?? e}`)`; success: `return home` with no `said` line (the tab moving is the result). The address never comes from the form.

**Steps, test first.**
1. `herdr/mods/forge/row-action.test.js`: line 86 allows only `["link", "post", "none"]`: add `"focus"`. The three cases with a `tab` or `focus` step (lines 30, 32, 33) get their expected `web` value: the web walk passes `agents` built from the case's own agents, and expects `{ label, post: "/focus", fields: { key, repo: "/r/forge" } }` when the case has an agent and `null` when it has none. Add one case of a relay agent (`mux: "relay"`) expecting the Chat link. Keep line 63 to 65 (every `STEP_KINDS` entry is walked).
2. `home/herdr-app.test.js`: `focus("t7")` runs `herdr-app do agent.focus --terminal t7`; a fake that exits 1 with `{"error":"no such terminal"}` on stdout makes it throw with that text (learnings line 133).
3. `home/focus.test.js`: `POST /focus` with the key of a row whose agent works calls `A.focus` with that agent's address and answers 303; a key of a row with no agent calls nothing and the next page says the refusal; a form field `address=t9` is ignored; `A.focus` throwing shows "The tab did not open".
4. See them fail, then implement.
5. `home/AGENTS.md`: in the sentence about `actOf` and `WEB_STEPS`, (`load.test.js` line 672 matches "`actOf` in `server.js` only maps its step kinds (`WEB_STEPS`)": keep those words) change "to a link, a post or nothing" to "to a link, a post, a button to the agent's tab (`POST /focus`, which runs the multiplexer file's `focus`; a relay agent's is a link to its Chat tab) or nothing".

**Verify:** `node --test home/focus.test.js home/herdr-app.test.js herdr/mods/forge/row-action.test.js home/server.test.js`

## Task 5
**The server knows when an agent or a file changed (`home/watch.js`)**

**Exists because:** the server reads its data only when a page asks; nothing tells it that an agent changed state or that a file of a track changed.

**Model:** sonnet

**Files:** new `home/watch.js`, new `home/watch.test.js`.

**Interfaces.** Gives two exports, with every outside thing passed in so the test uses none:

```js
// Calls onChange() once, `wait` ms after the first change of: the multiplexer's agents (hc events) and each folder in paths(). Changes during that wait add nothing.
// stream: (cmd, args) => { onLine(fn), onEnd(fn), stop() }   (home/adapter.js stream)
// watchDir: (path, onEvent) => { close() }; it throws when the path is absent
// paths: () => string[]   the folders to follow now; asked again by sync()
// Gives { sync(), stop() }. sync(): open a watch for each new path and close each one that left. stop(): end everything; no onChange after it.
export function follow({ stream, watchDir = nodeWatch, paths, onChange, wait = 500, retry = 5000, setTimeout: st = setTimeout, clearTimeout: ct = clearTimeout })
export const nodeWatch = (path, onEvent) => { const w = fsWatch(path, { recursive: true }, () => onEvent()); w.on("error", () => {}); return { close: () => w.close() }; }; // fsWatch: watch from node:fs
```

Rules:
- Agents: `stream("hc", ["events", "--json"])`. Its first line is a full list (`{"seq":…,"terminals":[…]}`), and each later line is one change; `show/show.mjs` lines 418 to 440 read it the same way. The first line after each start is not a change; every later line is. When the stream ends (`onEnd`), start it again after `retry` ms, unless stopped (`docs/decisions/2026-11-29-show-local-window.md` line 29: it only ends when the core does).
- Each path: `watchDir(path, bump)` in a `try`; a throw (the folder is absent) is ignored and tried again at the next `sync()`.
- `bump`: when no timer is pending, start one of `wait` ms; when one is pending, do nothing. When it fires, `onChange()` runs once. So a folder that changes without stop still gives one call each `wait` ms, never zero (a timer that starts again on each change would never fire).
- `stop()` clears the timers, stops the stream and closes every watch.
- This file follows nothing of the engine. Task 6 reads the engine on a timer.

**Steps, test first.**
1. `home/watch.test.js` with timer stand-ins passed in (the test fires them by hand), a fake `stream` whose lines the test pushes, and a fake `watchDir` that records paths and lets the test fire an event. Tests: the first `hc events` line gives no change and the second gives one; three events inside `wait` give one `onChange`, and the timer was started once, not three times; an event after the timer fired starts a new timer; `sync()` after `paths()` changed opens the new path and closes the one that left, and does not open a path twice; a `watchDir` that throws is tried again at the next `sync()`; a stream that ends is started again after `retry`, and its new first line is again no change; after `stop()` nothing calls `onChange`, and the stream's `stop` and each watch's `close` ran.
2. See it fail, then write `home/watch.js`.

**Verify:** `node --test home/watch.test.js`

## Task 6
**`GET /events` tells an open page that it changed**

**Exists because:** without it the page cannot know when to get itself again; a timer is all it has.

**Model:** sonnet

**Files:** `home/server.js`, new `home/events.test.js`, `home/AGENTS.md`.

**Interfaces.**
- Takes `follow` from `home/watch.js` (Task 5), `A.stream`, `A.digest`, `A.exec` (all exist), and `trackView(here, found, tab, opts)` (Task 3 made it in `createApp`; it never calls `open`).
- `createApp({ core, A, auto, script, watch = null, every = setInterval, never = clearInterval })`: `watch` is `(opts) => follow(opts)`-shaped. `serve` (line 413) passes `(o) => follow({ ...o, stream: A.stream })`. A test passes a fake `watch` that keeps `o.onChange` and `o.paths`, and fake `every` and `never` that it fires by hand. With `watch` null, `/events` answers 404.
- In `createApp`, move the part of the `GET /` route after `const here = await open(query)` (lines 132 to 141) into an inner function `homeView(here, query, { quiet, framed })` resolving `{ status: 200, body }`. It never calls `open`. The route calls it. The two routes' behaviour does not change: `home/server.test.js` and `home/track.test.js` pass unchanged.
- `GET /events?<query>` where `<query>` is the page's own query plus `at=home` or `at=track`:
  - `sec-fetch-site` present and not `same-origin`: 403 `"Wrong site."` (the rule of `/chat/events`, near line 156).
  - `await A.look()`; `here = hereOf(query)`. `at=track` and `trackOf(here, query.get("path"))` finds no row: 404. Any other `at` than `home` or `track`: 404.
  - 8 streams already open on the server: 429 `"Too many open pages."`.
  - Else `{ stream: (write, onClose, closed) => … }` in the shape `/chat/events` gives. Register `onClose` first (`server.test.js` line 547 holds this for the chat; write the same test here). Then write `: ok\n\n` (a comment line) and set the stream's `last = A.digest(await draw())`.
- A stream's `draw()`: `here = hereOf(query)`; for `at=home`, `(await homeView(here, query, { quiet: true, framed: false })).body`; for `at=track`, find the row again with `trackOf`; no row: the text `"gone"`; else `(await trackView(here, found, tab, { quiet: true, framed: false })).body`, with `tab` checked against `TABS` as the route does. A `quiet` draw uses up no one-time line. A draw never calls `open`, so it starts no `gh` command.
- `check()`: for each open stream, `draw()` in a `try` (a throw: skip this stream this time); when `A.digest(body) !== last`, set `last` and write `event: changed\ndata: {}\n\n`. Runs of `check` never overlap: a call during a run sets a flag, and one more run follows it.
- One follower for the whole server, started when the first stream opens and stopped when the last closes: `watch({ paths, onChange })`. `onChange`: `await A.look()`, then `check()`, then the follower's `sync()`. `sync()` also runs when a stream opens or closes.
- `paths()`: for each open `at=track` stream, two folders: `${row.item.path}/docs`, and the folder of the worktree's own `HEAD` log (a commit or a branch change in that worktree appends to it). Find that folder once when the stream opens: `A.exec("git", ["-C", row.item.path, "rev-parse", "--path-format=absolute", "--git-path", "logs/HEAD"])`, and take the folder that holds the printed file (cut the trailing `/HEAD`). Ask for `logs/HEAD`, not `logs`: in a linked worktree `--git-path logs` prints the main checkout's shared folder, which every branch writes. On a non-zero code or a throw, leave that folder out. A Home stream (`at=home`) adds no folder.
- The engine, on a timer and with no path of its own: while at least one stream is open, `every(5000)` runs `await core.loadMuster(null, call, true)` (the forced engine read, `load.js` line 130; one `muster status --json`, 0.2 s here) and then `check()`. Above it write the comment `// ponytail: the engine is read each 5 s while a page is open. A watch on its data dir was tried in the plan and cut: the dir holds every run's sandbox, changes without stop, and its layout is the engine's own. Upgrade when muster can say "changed" itself.`
- GitHub data, as slow as now: while at least one stream is open, `every(GH_TTL)` does for each distinct `here` what `open` does for a page (`refresh(here)` when `Date.now() - last > GH_TTL`, line 114), awaits `pending`, then `check()`.
- `every(25000)` writes `: keep\n\n` to each stream, so nothing between closes an idle one.
- All three timers start with the first stream and stop (`never`) with the last.
- The stream never ends on purpose. The page's rule for an error is in Task 7.

**Steps, test first.**
1. `home/events.test.js`, with `chatSetup` and `open` of `server.test.js` lines 328 to 341 as the pattern (copy the helpers; do not import a test file). Tests: (a) 403 for `sec-fetch-site: cross-site`, 404 for `at=track` with an unknown path, 404 for `at=x`, 404 with `watch` null, 429 on the ninth stream; (b) the first write is `: ok`; (c) name it "writes nothing when the page did not change" (learnings line 81): fire the fake's `onChange` and the 5 s timer with the same data and assert nothing but `: ok` was written; (d) change what a page shows (put a design text in `f.files` for a track stream on `tab=design`, then fire `onChange`) and assert exactly one `event: changed`; firing again writes nothing more; (e) two streams, Home and a track, and a change only the track shows: only the track's stream gets the event; (f) the follower and the three timers start with the first stream, and the follower's `stop` and `never` for each timer run when the last closes; (g) `paths()` holds `/w/feat-x/docs` and the folder of the path the fake `git rev-parse` printed (answer `/r/forge/.git/worktrees/feat-x/logs/HEAD`, expect `/r/forge/.git/worktrees/feat-x/logs`) while a track stream is open, and only `/w/feat-x/docs` when that git call exits 1; (h) the 5 s timer calls `core.loadMuster` with `true` as its third argument (wrap `f.core.loadMuster` in the test and record the arguments), and neither it nor `onChange` runs a command `gh` (none in `f.calls`); (i) the close handler is registered before anything else (as line 547); (j) a draw that throws writes nothing and does not end the stream; (k) a track stream whose row left gets one `changed`.
2. See it fail, then implement.
3. `home/AGENTS.md`, after the `GET /chat/events` sentence: "`GET /events` is the pages' own stream: it sends `changed` (no content) when the page it was opened for would now draw differently (a digest of the drawn page), 403 when `sec-fetch-site` is present and not `same-origin`, 404 for a track that is not the server's own row, at most 8 open streams. `watch.js` follows `hc events` and each open track's `docs/` and `HEAD` log; the engine is read each 5 s while a page is open; GitHub data keeps its 60 s cache." Also add to the lock list the Host check the code already has (learnings line 702): "On the local port the `Host` must be that port's own name. Threat: a page points its own name at 127.0.0.1 (DNS rebinding) and reads Home."

**Verify:** `node --test home/events.test.js home/server.test.js home/track.test.js`

## Task 7
**The page swaps its content in place, and holds while you type**

**Exists because:** the stream of Task 6 only says "changed"; without this the page still waits for its 60 s reload, and a reload loses scroll and flashes.

**Model:** sonnet

**Files:** new `home/live.js`, new `home/live.test.js`, `home/home.js`, `home/home.test.js`, `home/page.js`, `home/server.js`, `home/AGENTS.md`.

**Interfaces.**
- `home/live.js` is a plain script with no `import` and no `export`, like `home/chat.js` (a file with `export` cannot run in `vm.runInNewContext`, which is how `home/chat.test.js` tests a page script). `home/server.js` serves it at `GET /live.js` exactly as it serves `/chat.js` (find that route and copy it). `script-src 'self'` is unchanged.
- `home/page.js`: `layout(title, body, head, framed)` keeps its signature. A new helper `live(url)` gives `{ head, foot }`: `head` is `<meta name="forge-events" content="ESCAPED url"><script src="/live.js" defer></script>`, and `foot` is `<button type="button" id="newdata" class="pill" hidden>New data</button>`. `homePage` (not `framed`) uses `live("/events?" + its own query + "&at=home")`; `trackPage` (not `framed`, and its field `live` not false: Task 3 passes `live: false` for the page a refused save draws) uses `live("/events?repo=…&path=…&tab=…&at=track")`. Each adds `head` to the head string it passes to `layout` and `foot` at the end of its body. No other page calls `live`: the Backlog and Start windows and the confirm pages get no tag. CSS for `#newdata`: `position: fixed; bottom: 16px; left: 50%; translate: -50% 0`, a z-index above `.toasts`. The `again(...)` tag stays as it is. In `trackPage`, `form.docedit` (Task 3) gets the attribute `data-keep`.
- `home/home.js`: the reload timer (lines 57 to 61) also returns early when `document.documentElement.dataset.live === "1"`. Put that into the pure function it already uses: `holdReload(anyOpen, hasText, live = false)` gives true when `live` is true too; test it in `home/home.test.js`.
- `home/live.js`, all inside `const tag = document.querySelector("meta[name=forge-events]"); if (tag && typeof EventSource !== "undefined") { … }`:
  - `const es = new EventSource(tag.content)`. On `open`: `document.documentElement.dataset.live = "1"` (the 60 s reload stops). On `error`: when `es.readyState === 2` (closed for good: a 403, 404 or 429) `delete document.documentElement.dataset.live` (the 60 s reload runs again); else nothing (the browser connects again by itself; learnings line 1035).
  - `busy()`: true when a `details.reply[open]` exists, or any `input, textarea` in the page is the `document.activeElement`, or has a non-empty `value` and a `type` that is not `hidden`, `radio`, `checkbox` or `submit` and no `hidden` attribute. An empty field with no focus is not busy (the design's choice).
  - On `changed`: `busy()` true: `#newdata.hidden = false`. Else `swap()`.
  - `swap()`: one at a time (a flag; a `changed` during a swap runs exactly one more after it). `const url = new URL(location.href); url.searchParams.set("auto", "1");` then `fetch(url, { headers: { accept: "text/html" } })`. Not ok, a throw, or `new URL(response.url).pathname !== location.pathname` (a redirect: the track is gone): `location.reload()`. Else `const fresh = new DOMParser().parseFromString(await response.text(), "text/html")`. Selectors: `["aside.rail", "nav.tabs"]` when `new URLSearchParams(location.search).get("tab") === "chat"` (the chat log has its own stream and is never swapped), else `["main"]`. For each selector: when either document lacks the element, `location.reload()` and stop. Else remember `scrollTop` of the element and of each `.tpane, .twork, [data-scroll]` inside it (by index), and the indexes of open `details` among its `details`; set `old.innerHTML = fresh.querySelector(sel).innerHTML`; open the same indexes again; set each `scrollTop` back. Then `document.title = fresh.title` and `#newdata.hidden = true`. The window's own scroll is not touched. The one-time line (`saidToast`) is drawn after `</main>`, outside the swapped part, so a swap never removes it; `auto=1` makes the fetched page quiet.
  - A click on `#newdata`: when the page has a `[data-keep]` element, first `if (!confirm("Your text is not saved. Load the new data and lose it?")) return;`. Then `swap()`, whatever `busy()` says.

**Steps, test first.**
1. `home/home.test.js`: `holdReload(false, false, true)` is true; the old two-argument cases still hold.
2. `home/live.test.js`, on the pattern of `home/chat.test.js` (read its top: it runs the script in `vm.runInNewContext` with a fake `document`, a fake `EventSource` class that keeps `url` and its listeners, `fetch`, `location`). The fake `document` here needs `querySelector`, `querySelectorAll`, `getElementById`, `activeElement`, `documentElement: { dataset: {} }`, `title`, and elements with `innerHTML`, `scrollTop`, `hidden`, `open`, `value`, `type`, `hasAttribute`, `addEventListener`, `querySelectorAll`; the fake `DOMParser` gives back a fake document the test made; also pass `URL`, `URLSearchParams` and a `confirm` stand-in. Tests: (a) with the tag, an `EventSource` opens on the tag's address, and with no tag none does; (b) `open` sets `dataset.live` to `"1"`; `error` with `readyState` 2 removes it and a plain `error` does not; (c) `changed` with no busy field fetches the page's address with `auto=1` and replaces `main`'s `innerHTML`; (d) with a focused empty field nothing is fetched and `#newdata` is shown; the same for an unfocused field with text and for an open `details.reply`; an unfocused empty field, a ticked checkbox and a hidden input with a value do not hold it; (e) a click on `#newdata` swaps and hides it; with a `[data-keep]` element and `confirm` answering false nothing is fetched; (f) the second and third `details` that were open are open after a swap; (g) a `.tpane` with `scrollTop` 120 has 120 after; (h) on a `tab=chat` page `main` is not replaced and `aside.rail` is; (i) a fetch that fails, a response that is not ok, and a response whose address has another path each reload the page; (j) two `changed` events during one slow fetch give two fetches, never three.
3. `home/server.test.js` has a test for `GET /chat.js`: add the same for `GET /live.js`. `home/track.test.js` or `home/server.test.js`: the Home page and a Track page have the `forge-events` tag with `at=home` and `at=track`, and `#newdata`; a framed page, the Backlog page and the page of a refused `POST /doc` have neither.
4. See them fail, then implement.
5. `home/AGENTS.md`: replace "Home loads itself again each minute (a `refresh` tag), but never while the page shows a field to type or tick in: a reload would empty it." with: "A page follows `GET /events` (`live.js`, `GET /live.js`) and, on `changed`, gets itself again and swaps `<main>` in place (on the Chat tab only the rail and the tab bar). While a field has text or focus it swaps nothing and shows the `New data` pill. With no stream it loads itself again each minute (the `forge-refresh` tag), but never while the page shows a field to type or tick in." In the same file, "Every page loads `/home.js` … and the Chat tab also loads `/chat.js`" gains "; Home and the Track page also load `/live.js`", and the lock list's "`script-src 'self'` lets only `/home.js` and `/chat.js` run" becomes "`/home.js`, `/chat.js` and `/live.js`". Keep the Backlog sentences true: the Backlog window has no stream, so they stay as they are.

**Verify:** `node --test home/live.test.js home/home.test.js home/chat.test.js home/server.test.js home/track.test.js`

## Not in this plan

- The look by eye (the design's open question). After the last task, the build agent tells the human, in its report line's "needs human", to run on the machine with the Herdr window, in a terminal that is local to that machine: `terminal-browser open <the server's tailnet address> --split right`, then to edit a track's design file from another terminal and watch the Design tab change within about 2 seconds with no blank frame, and to type in a Reply field and see the `New data` pill instead of a change. After a change under `home/` the running server needs `launchctl kickstart -k gui/$(id -u)/com.forge.home`.
- Deleting native Home (#633), keys (#634), the badge (#635), other machines (#636).
