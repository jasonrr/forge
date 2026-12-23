# Plan: pictures in Start work

Goal: a person can add up to 4 pictures to a new work request in web Home's Start work dialog, the started agent gets their paths, and the dialog's agent and model menus draw correctly in the terminal browser.

**Design:** `docs/decisions/2026-12-23-start-work-pictures.md`

Branch: `feat/make-it-possible-to-attach-one-or-more-i`. Issue: #892.

Whole-feature verify: `node --test home/*.test.js && node home/layout-check.mjs --require && for t in glossary back-out multiplexers pr-tasks standards; do bash hooks/$t.test.sh || exit 1; done`

Rules for every task: read `home/AGENTS.md` before a change under `home/`. `home/` has no package and no build step. Match the style of the file (long one-line rules, comments that give the reason). Say "picture" in text and names. Run only the tests the task names; run one heavy command at a time. Do not commit files of another task. No AI attribution in a commit.

Followed: decision `2026-12-22-home-redesign.md` (the UI state map), `docs/learnings.md` sections home-state-map, home-start, web-home-client-app-3, -4 and -6, and #807 (the 7 MiB limit). No outside search was needed beyond what the design holds: each part follows the chat's pictures.

## Task 1

**The menus of the Start dialog keep their arrow on the line in the terminal browser**

- **Exists because:** terminal-browser puts `select, ::picker(select){appearance:base-select !important}` in each page. Such a select lays out its words and its arrow as a flex row, and `display:block` in `START_CSS` breaks that, so the arrow drops to a second line.
- **Model:** sonnet
- **Files:** `home/page.js` (`START_CSS`), `home/layout-check.mjs`.
- **Interfaces:** gives Task 4 the page label `"terminal start"` as the pattern for one more page whose label ends with `start`.
- **Steps:**
  1. In `home/layout-check.mjs` add to `PAGES`, directly after the `"start"` entry: `["terminal start", "/start?repo=/r/forge", [".dlg", "form.start", ".wtwo select"]]`. A label that ends with `start` gets the rules g, h and m by itself.
  2. In the page loop, beside `if (label === "track chat")` and before `inPage` runs, add for `label === "terminal start"` a `run(...)` that does in the page what terminal-browser does: `const s = new CSSStyleSheet(); s.replaceSync("select, ::picker(select) { appearance: base-select !important }"); document.adoptedStyleSheets = [s];`. A constructed sheet is used because the CSP refuses an inline `<style>`; check that no `csp:` or `script:` line appears. Comment: why the variant exists, with `SELECT_PICKER_PRELOAD` of terminal-browser 0.19.0 as the source.
  3. In `inPage`, for `label === "terminal start"`, add rule `l`: when `CSS.supports("appearance", "base-select")` is false push `"l: this Chrome has no base-select, so the menus of the terminal browser are not checked"`. Else, for each `.wk select`: `getComputedStyle(select).appearance` must be `base-select`, its `display` must be `flex`, and its height must be within 1 px of the `min-height` it computes to (the fault made it higher: two lines). Push `"l: the arrow of a menu is not on the line of its words (" + height + " px high): " + name(e)`. Letters a-k, m-q and s-v are taken; `l` is free. `layout-check` prints the letters nowhere else.
  4. Run the check and see `l` fail on the old CSS at 390 px and at 1280 px. Report the lines it printed.
  5. In `START_CSS`, directly after the line that starts `.wk :is(textarea,select,.wq){display:block`, add `.wk.dlg select{display:flex;align-items:center}`. `.wk select` would lose: `:is()` counts as its strongest part, `.wq`. No arrow of our own is drawn (`docs/learnings.md`, web-home-look: some browsers then show two). Put a short comment above `START_CSS`'s template or beside the rule the way the file does it, with the reason.
  6. Run the check again: no line.

**Verify:** `node --test home/design.test.js && node home/layout-check.mjs --require`

## Task 2

**The server saves a picture for a start and names it to the agent**

- **Exists because:** `POST /chat/upload` needs an open chat, and `POST /start` has no field for a picture, so the agent cannot get one.
- **Model:** sonnet
- **Files:** `home/server.js`, `home/load.js`, `home/model.js`, `home/AGENTS.md`, `home/server.test.js`, `home/start.test.js`, `home/model.test.js`, `home/load.test.js`.
- **Interfaces:** gives Task 4 `POST /start/upload` (raw bytes in; JSON `{ ok: true, id }` or `{ ok: false, said }`) and the repeated form field `image` (an id) of `POST /start`.
- **Steps, test first:**
  1. `model.test.js`, beside the tests of `startArgs`: `startArgs({ title: "Fix it", brief: "Now", alsoIssue: true, mode: "auto", pictures: ["/t/a.png", "/t/b.jpg"] })` is `Fix it\n\nNow\n\nPicture: /t/a.png\nPicture: /t/b.jpg\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls.\n\n--mode auto --build-with full-access`; with `issue: { number: 7 }`, no brief and one picture it is `#7\n\nPicture: /t/a.png\n\n--mode ask --build-with full-access`; with no pictures the texts are as before.
  2. `model.js`: `startArgs` takes `pictures = []` and its `extra` becomes `[brief.trim(), pictures.map((p) => `Picture: ${p}`).join("\n")].filter(Boolean).join("\n\n")`. Nothing else in it changes. Its comment says that the line is the one the chat uses (`named` in `engine/muster/pictures.py`).
  3. `load.js`: `prepareStart` takes `pictures = []` and passes it to both `startArgs(` calls (Full access and Sandboxed). `model.test.js` holds that there are exactly two calls; keep two. Test both ways in `load.test.js` with its helper `ps`.
  4. `server.js`: make one helper inside `createApp` for the upload and use it in both routes: `const saved = async (body) => { const { dir, off } = await pictures(); if (off) return { ok: false, said: off }; const r = await save(dir, body).catch((e) => ({ refused: `The picture was not saved: ${e.message}` })); return r.refused ? { ok: false, said: r.refused } : { ok: true, id: r.id }; };`. `/chat/upload` keeps its own look for the chat first. `POST /start/upload` only calls it. It is not through `act` or `guard`: four pictures upload at once.
  5. Make one helper for the ids and use it in `/chat/send` and `/start`: `const pathsOf = async (ids, one) => { if (ids.length > 4) return { no: `At most 4 pictures in one ${one}.` }; if (!ids.length) return { paths: [] }; const { dir, off } = await pictures(); if (off) return { no: off }; const paths = await Promise.all(ids.map((id) => pathOf(dir, id))); return paths.includes(null) ? { no: "A picture is missing. Add it again." } : { paths }; };`. The chat's words stay as they are (`one` is `"message"`); the start's is `"request"`.
  6. In `POST /start`, after the check `if (!title) return back(…)` and before `core.prepareStart`: `const kept = await pathsOf(form.getAll("image"), "request"); if (kept.no) return back(kept.no, "what");`, and pass `pictures: kept.paths` to `prepareStart`. A start from a draft returned before this and takes no picture. In `back`, leave `image` out of the address: a repeated field would keep only its last value.
  7. `maxBody` and the raw-body branch in `handler` name `/chat/upload` twice. Put both paths in one constant, `const UPLOADS = ["/chat/upload", "/start/upload"]`, and use it in both places.
  8. Tests in `server.test.js`, copied from the ones for `/chat/upload` with helpers `picturesIn`, `PNG`, `rq`: a PNG is saved with mode 0600 and answered with an id that matches `ID`; text bytes are refused with the reason; a folder that is `off` says so. Over HTTP with `serve`: a wrong origin is 403 and writes nothing, one byte over `MAX_PICTURE` is 413, a file of exactly `MAX_PICTURE` arrives byte for byte.
  9. Tests in `start.test.js`: `setup` gets a way to pass `pictures` to `createApp` without a change for its other callers; `POST` must send a repeated field (build the `URLSearchParams` and append). Two saved pictures: `f.opened[0].task` has both `Picture: <absolute path>` lines before the flags line. With an issue: the same. Sandboxed: the same. Five ids, an id with no file, `../x` and an id of a wrong shape: refused at the field `what`, no `git worktree add` in `f.calls`, and `f.opened` is empty.
  10. `home/AGENTS.md`: at the threat bullet of `POST /chat/upload` say that `POST /start/upload` is the same with no chat to name, held by the same controls, and that `POST /start` takes only ids and turns them into paths itself.

**Verify:** `node --test home/server.test.js home/start.test.js home/model.test.js home/load.test.js home/pictures.test.js home/api.test.js home/chat.test.js`

## Task 3

**The rules of the dialog know its pictures, and the state map walks them**

- **Exists because:** the dialog keeps text only. Without these rules a picture is lost when the dialog closes, goes to the wrong repository, or a start goes out while a picture is still on its way.
- **Model:** opus
- **Files:** `home/app/logic.js`, `home/states.js`, `home/start.test.js`, `home/app.test.js`, `home/states.test.js`.
- **Interfaces:** gives Task 4, from `app/logic.js`:
  - a pick has `pics`: a list of `{ key, name, url, state: "up" | "ok" | "bad", id?, why? }`; `startDrafts().open` always sets it (`[]` when nothing is kept). `startChoose(at, "pics", list)` sets it, as it does each other name.
  - `drafts.uploaded(key, patch)`: writes the end of an upload into every kept pick that has the picture with that key.
  - `withPicture(pick, key, patch)`: the pick with that one picture changed.
  - `takeable(files, have, one = "message")`: the same as now, with `At most 4 pictures in one ${one}.`
  - `startBody` gives `image: [ids]` when there are pictures and no draft.
  - `pairsOf(fields)`: `Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => [k, x]))`, because `new URLSearchParams` joins a list with commas.
- **Steps, test first:**
  1. In `startDrafts`: `const has = (p) => !!(p?.text || p?.pics.length)`. `open` uses `has` where it now asks for `.text` of the `""` and the `last` pick, and gives `pics: was?.pics ?? []`. `keep` swaps when `has(own)` and then takes `pics: own.pics` too. `ran` returns early also when the keys of the pictures differ (`pics.map((p) => p.key).join()`), because a picture was added since. `gone` keeps them through `keep`. Compare keys, never the lists: an upload that ends makes a new list.
  2. `startSays`: after every other need, when it is no draft: a picture with state `up` gives need `up`, else one with state `bad` gives need `bad`. `NEED.up` is `"A picture is still uploading"`, `NEED.bad` is `"Remove the picture that failed"`. A picture alone does not fill the need `what`; an issue does, as now.
  3. `startBody`: `...(!data.draft && pick.pics.length ? { image: pick.pics.map((p) => p.id) } : {})`.
  4. Tests in `start.test.js` beside the ones of `startDrafts`, `startSays` and `startBody`: a picture without text is there again after close and open; it goes along to a repository with nothing kept; a repository with its own text or its own pictures shows those, and the first one's stay with it; an upload that ends after the repository changed or the dialog closed is `ok` when that dialog opens again; `ran` ends the text and its pictures, and keeps them when a picture was added since; `up` and `bad` turn the button off with their words; `image` holds the ids in order; a draft's start sends none. `app.test.js`: `takeable` with `"request"`, and `pairsOf` with a list, a single value and an empty object.
  5. `states.js`: `START_STATES` gets `"picture-up"` ("A picture is still on its way to the server (need: up). Nothing else is missing.") and `"picture-bad"` ("A picture was not saved (need: bad). It shows why, and the person removes it."). `START_STEPS` gets `"add a picture"`, `"a picture is saved"`, `"a picture is not saved"` and `"remove a picture"`, each with its rule in one sentence. An upload can end while the dialog is closed.
  6. `states.test.js`, table 4: `view4` maps `up` to `picture-up` and `bad` to `picture-bad`, and shows the pictures of the pick and of each kept pick as `key:state`, so that every rule that compares sees a lost one. `same4(...)` lists that name what must not change get `pics`; "close, then open again", "the answer: refused" and "the answer: lost" keep them; "the answer: ran" ends them. `STEPS4` gets the four steps, each with `params: [0]`; one picture with a fixed key is enough. "add a picture": can run in an open dialog that is not starting and has no picture; applies `choose4("pics")` with one picture that is `up`. "a picture is saved" and "a picture is not saved": can run when some kept pick has the picture `up`, with the dialog open or closed; apply `w.drafts.uploaded`, and `withPicture` on `w.pick` when it has the key. "remove a picture": can run in an open dialog that is not starting and has a picture; applies `choose4("pics")` with `[]`. The `post` of each: the picture has the new state (or is there, or is gone) in the pick and in the kept pick, and the repository, the text, the issue, the place and the agent are as before. The invariant about the button also asks that no picture is `up` or `bad`, and a new one says that the ids in the body are those of the pictures that are drawn. "every open dialog can come to a start" may also use "remove a picture". Give the picture steps `[]` in `ONE`, `TWO` and `LIST`, and add one walk of its own, `const PICS = { open: [DOORS[1]], type: [TEXT, ""], "pick a repo": [], "pick an issue": [], "pick a place": [], "pick an agent": [], "a place opens or closes": [], "the picked issue closes": [] }`, so that the walk stays small. The lists of the four new lines are what the walk shows, and the from and to lists of old steps grow only by the states that this walk really shows; read each one that you add and check that the rule beside it is still true.
  7. Add to the test "the walk sees a defect": a `choose` that drops the pictures when the text changes is found.

**Verify:** `node --test home/start.test.js home/app.test.js home/states.test.js home/chat.test.js`

## Task 4

**The dialog takes pictures by its button, by paste and by drop**

- **Exists because:** without the control the person still cannot give a picture.
- **Model:** sonnet
- **Files:** `home/app/views.js`, `home/app/main.js`, `home/app/chat.js`, `home/app/icons.js`, `home/page.js` (`START_CSS`), `home/app.test.js`, `home/chat.test.js` when a moved function needs it, `home/layout-check.mjs`, `home/README.md`, `home/AGENTS.md`.
- **Interfaces:** takes from Task 2 `POST /start/upload` and the field `image`; from Task 3 `pics`, `drafts.uploaded`, `withPicture`, `takeable(files, have, "request")`, `pairsOf`.
- **Steps, test first:**
  1. Share two parts of `chat.js`, with no change in what the chat does. `export const uploadPicture = async (address, file) => …` holds the `fetch` and its three answers (the JSON, 413 and other codes, no answer) and gives `{ ok, id, said }`. `export const pastedFrom = (data) => …` gives null when no file of the paste is takeable, else `{ files, only }`; `only` is true when the text of the paste is nothing but the names of the files. The chat uses both.
  2. `icons.js`: add `"image"` with the markup of `I.image` in `home/chat-page.js` (`<rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>`), quotes escaped as the file does it.
  3. `views.js`, in `Start`, for a start that is no draft, directly after the text box and before the tick line:
     ```
     <div class="wpics"><label class="wadd"><input type="file" class="sr" data-pics accept="image/png,image/jpeg,image/gif,image/webp" multiple aria-label="Add pictures" /><${Icon} name="image" />Add pictures</label><span>or paste or drop them here</span></div>
     ${pick.pics.length ? html`<div class="wths" role="list">${pick.pics.map((p) => html`<div key=${p.key} class=${"wth " + p.state} role="listitem"><img src=${p.url} alt=${p.name} /><button type="button" data-unpic=${p.key} aria-label=${"Remove picture " + p.name}><${Icon} name="x" /></button>${p.why ? html`<small>${p.why}</small>` : null}</div>`)}</div>` : null}
     ```
     The tick line reads "Also open an issue with the pictures, so it shows in the backlog if this stalls" when there are pictures, else as now. The words "or paste or drop them here" are hidden at `pointer:coarse`.
  4. `main.js`: one function `addPictures(files)`: it does nothing when there is no `state.pick`, the route is a draft's (`state.route.params.draft`), or the form is `inert`. It calls `takeable(files, state.pick.pics.length, "request")`, says each refusal with `say({ tone: "stop", title, sticky: false })`, makes `{ key: crypto.randomUUID(), name, url: URL.createObjectURL(file), state: "up" }` for each file, calls `choose("pics", [...state.pick.pics, ...more])` once, then uploads each one. When an upload ends: `patch = r.ok ? { state: "ok", id: r.id } : { state: "bad", why: r.said }`, `drafts.uploaded(key, patch)`, and when `state.pick` still has that key `update({ pick: withPicture(state.pick, key, patch) })`. Never use the pick from before the `await`.
  5. `main.js`, events on `root` beside the ones there: `change` on `input[data-pics]` adds the files and clears the input's value, so the same file can be picked again; `click` on `button[data-unpic]` calls `choose("pics", …)` without it, revokes its address, and gives the focus to the `data-pics` input. `paste`, listened for on `document` because its target is `body` when nothing has the focus, uses `pastedFrom(e.clipboardData)` while `startForm()` is there and no confirm is open: null leaves the paste alone; `only`, or a target that is no text field, prevents the default. `dragover` and `drop` while a start form is on the screen: when `e.dataTransfer.types` has `Files`, prevent the default wherever it is on the page (else the browser leaves Home for the file), and `drop` adds the files when its target is inside `.dlg.wk`. Check that the handlers of an open chat on the same page do not take the same event twice: they listen on the chat's own element.
  6. `main.js`, `onSubmit`: `new URLSearchParams(start ? pairsOf(startBody(state.start, state.pick) ?? {}) : new FormData(form))`. Update the regex of the test "main.js: the text of a Start dialog is kept…" in `app.test.js` to this form, and keep the literal `if (result.ok) drafts.ran(typing.params, typing.pick)`. The blob addresses of a start that ran are not revoked: the same dialog can hold them again when something was added since. Say so in a `ponytail:` comment (ceiling: they go with the page).
  7. `START_CSS`, with `--f-*` colours only and no `style` attribute: `.wpics` a row with a gap of 10 px and muted text; `.wadd` looks like a repository's plate that is not pressed (`.wk .wpl button`: no border, `--f-mid` text of weight 500, a gap of 6 px, `--f-plate` under the pointer), has `position:relative` for its hidden input, 28 px high (44 px in the block for `max-width:639px`), and shows the focus of its input with `:has(:focus-visible)`; `.wths` a wrapping flex row; `.wth` the picture, 64 by 64 px, `object-fit:cover`, 4 px corners, with its × button beside it (28 px, 44 px on a phone), the reason below in `--f-red`; `.wth.up img` at half opacity. `design.test.js` fails on a class that nothing draws: `up`, `ok` and `bad` must be words in the code of `app/`.
  8. `app.test.js`, with `startTree`: the control and one list item with its remove button for each picture; no picture control in a draft's dialog; the tick line with and without pictures; the reason of a failed picture is on the screen as text.
  9. `layout-check.mjs`: a page `["pictures start", "/start?repo=/r/forge", [".dlg", "form.start", ".wadd", ".wis button", ".wtwo select"]]` (the last two are there only when the choices came, which rule g needs). Before `inPage`, a `run` in the page makes four PNG files with a canvas and `toBlob`, puts them in the `data-pics` input through a `DataTransfer`, sends a bubbling `change`, and waits until four `.wth.ok` are there and each `img` has a `naturalWidth`. This is the real upload, into the folder that `build` already gives `createApp`. In `inPage`, for this label: four pictures, each inside the dialog's width, and the button of the foot on the screen. In the interactive walk of the Start dialog add, at both widths: a picture added by a paste event with a `DataTransfer` file, "Start" after it is saved with a text typed, `image` in what is sent (`window.__sent`) equal to one id, the picture there again after Escape and open, and gone after its × is pressed. The faked `window.fetch` there answers each POST: let `/start/upload` through to the real one.
  10. `home/README.md`: the Start work row says that pictures can be added. `home/AGENTS.md`: at the rule of the Start dialog say that `pics` is part of the pick, that an upload's end goes to every kept pick by its key, and that Start waits for it.

**Verify:** `node --test home/app.test.js home/chat.test.js home/chat-page.test.js home/design.test.js home/start.test.js && node home/layout-check.mjs --require`

## Task 5

**The start skill reads the pictures and hands them on**

- **Exists because:** the picture lies in a folder of this machine for 7 days. If the agent does not put in words what it shows, the issue, the design and each later agent lose it.
- **Model:** haiku
- **Files:** `skills/start/SKILL.md`.
- **Interfaces:** the line `Picture: <absolute path>` of Task 2.
- **Steps:**
  1. In `## Read, then route`, as a paragraph of its own between the heading and step 1 (step 1 runs only for a number or a URL, and a picture mostly comes with a brief), add: `A line `Picture: <path>` in what you were given names a picture that the person added: open and look at each one before you route. In an issue, a design, a plan or a brief for another agent, say in words what the picture shows and leave the path out: the file is on this machine only and is deleted after 7 days. (The first prompt of an agent that takes this same work over, under **Where you are**, keeps the lines as they are.)`
  2. In step 3, directly after the sentence that ends with ``on branch <branch>.` ``, add: ` Leave the `Picture:` lines out of the body and, when `gh issue create --help` names `--attach`, add `--attach '<path>#<what it shows, in a few words with no quote characters>'` for each one. When `gh` exits non-zero and printed the issue's address, the issue is there: do not make it again, say that a picture is missing. When it printed no address, run it once more without `--attach`. With no `--attach` in the help, say in the body what each picture shows.`
  3. Change nothing else in the file. `skills/start/` has no copy elsewhere (check with `bash hooks/standards.test.sh`).

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/back-out.test.sh && bash hooks/glossary.test.sh && bash hooks/standards.test.sh && node --test home/contract.test.js home/model.test.js && grep -q -- "--attach '<path>#" skills/start/SKILL.md`

## Not in this plan

- The tick "Also open an issue" is drawn for a Sandboxed start too, but `prepareStart` does not pass it on there. That was so before this work.
