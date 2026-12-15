# Web Home design fixes

**Goal:** six places in web Home read well: the confirm window, the sign that data loads, tool calls in the Chat tab, the line after an answer, the Answer block with several questions, and the Save bar of the edit form.

**Design:** `docs/decisions/2026-12-15-web-home-design-fixes.md`

**Branch:** `fix/web-home-design-fixes`

**Verify the whole feature:** `node --test home/*.test.js herdr/mods/forge/*.test.js && bash hooks/glossary.test.sh`

Rules for every task (each coder sees only its own task, so each task repeats what it needs):

- Read `home/AGENTS.md` and `herdr/mods/forge/AGENTS.md` before a change. Web Home has no package and no build step. No inline script. Every value in the HTML passes through `esc` (from `home/page.js`), except `markdown` output.
- `home/page.js` holds the page CSS as one template string near the top (lines 28 to 115). Add CSS there, on a line near the rules it belongs with. `home/chat-page.js` holds the Chat tab's CSS in `CHAT_CSS` (line 8), inside `@scope (.chatbox) { … }`: add chat rules before the last `}` of that string.
- Words on a screen come from `herdr/mods/forge/model.js`, never typed new in `home/page.js`, except words that are already in `page.js` today.
- `GLOSSARY.md` holds the project's words. `bash hooks/glossary.test.sh` must pass.
- Followed: `docs/learnings.md` line 707 (`:has()` is in use for web Home's menus, so `:has()` is allowed) and `docs/decisions/2026-12-15-web-home-live-and-edit.md` (`home/live.js` swaps the inside of `<main>`).

## Task 1
**The line after an answer says what was answered**

**Exists because:** after an answer that worked, both Homes show the engine's bare status word `answered`, which tells the person nothing.

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`, `herdr/mods/forge/load.js`, `herdr/mods/forge/model.test.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/answer-block.test.js`, `herdr/mods/forge/answer-line.test.js`, `herdr/mods/forge/answer-rail.test.js`.

**Interfaces:** new export in `model.js`: `answeredLine(req, input, printed)` gives a string. `load.js` `answer()` (about line 375 to 410) uses it. Nothing else changes: `reply()` and `archive()` keep their text, and `toastOf` is not changed.

Facts:
- `engine()` in `load.js` (line 36) gives `{ text, bad }` from `printed` (line 34): stdout and stderr joined with `" · "`, or `the answer command exited N` when both are empty, or `The answer could not be sent: …` with `bad: true` when the command could not run.
- `muster decisions answer` prints `<status>: <outcome>`, or only the status word when there is no outcome (`engine/muster/inbox.py`, the `print(f"{final['status']}: …".rstrip(": "))` line). With exit 0 the status is `answered`, `executing` or `done`. A warning on stderr can follow it after `" · "`.
- `input` is what `answerArgv(req, input)` in `model.js` (line 261) takes: `{ allow }`, `{ deny, message? }`, `{ text }` or `{ picks: [label | [labels]] }`.

**Steps, test first:**

1. In `herdr/mods/forge/model.test.js`, add one test `answeredLine: Home's words first, the status word dropped, an outcome kept`. Import `answeredLine` in the file's existing import from `./model.js`. Assert exactly:
   - `answeredLine({ kind: "permission" }, { allow: true }, "answered")` is `"Answered: Allowed"`.
   - `answeredLine({ kind: "permission" }, { deny: true, message: "no" }, "answered")` is `"Answered: Denied"`.
   - `answeredLine({ kind: "question" }, { text: "do it" }, "answered")` is `"Answered: a note"`.
   - `answeredLine({ kind: "question" }, { picks: ["Yes"] }, "answered")` is `"Answered: Yes"`.
   - `answeredLine({ kind: "question" }, { picks: ["Yes", ["A", "B"]] }, "answered")` is `"Answered: Yes, A, B"`.
   - `answeredLine({ kind: "merge" }, { picks: ["Merge"] }, "done: Merged\nIt is on main.")` is `"Answered: Merge · Merged It is on main."`.
   - `answeredLine({ kind: "merge" }, { picks: ["Merge"] }, "Merged.")` is `"Answered: Merge · Merged."`.
   - `answeredLine({ kind: "merge" }, { picks: ["Merge"] }, "")` is `"Answered: Merge"`.
   - `answeredLine({ kind: "question" }, { picks: ["Yes"] }, "answered · warning: x")` is `"Answered: Yes · warning: x"`.
   - `answeredLine({ kind: "question" }, { picks: ["Yes"] }, "error: boom")` is `"Answered: Yes · error: boom"` (only the three status words are cut).
2. In `model.js`, next to `answerArgv`, add:

```js
// The line Home shows after an answer that worked: what was answered, then what the engine printed about it.
// printed: `<status>: <outcome>`, or the status word alone, which says nothing to a person and is dropped.
export function answeredLine(req, input, printed) {
  const what = req.kind === "permission" ? (input.allow ? "Allowed" : "Denied") : input.text != null ? "a note" : (input.picks ?? []).flat().join(", ");
  const rest = String(printed ?? "").replace(/^(?:answered|executing|done)(?:: | · |$)/, "").split(/\s*\n\s*/).filter(Boolean).join(" ");
  return `Answered: ${what}${rest ? ` · ${rest}` : ""}`;
}
```

3. In `load.js` `answer()`, the last line is `return { done: await engine(this, A, a.argv, "answer", 120000, on, call) };`. Replace it with:

```js
      const done = await engine(this, A, a.argv, "answer", 120000, on, call); // a Merge runs gh pr merge inside this call
      return { done: done.bad ? done : { ...done, text: answeredLine(q, input, done.text) } };
```

   Add `answeredLine` to the file's import from `./model.js`. Check the names in that function first: the request variable is `q` and the answer is `input` at that line (`const a = answerArgv(q, input);` is just above); a confirmed answer reads the request again, so use the same variables that the `answerArgv` call on the line above uses.
4. Run `node --test herdr/mods/forge/*.test.js home/*.test.js`. Assertions on the old text now fail. A reviewer ran this change and found exactly these:
   - `herdr/mods/forge/load.test.js`: the assertions with `text: "done"` and `bad: false` on an **answer** (near lines 416, 418, 469, 474, 514) and `"the answer command exited 0"` (near line 431). The fake prints `done`, a status word, so each becomes `"Answered: <what that test answered>"` (for example `"Answered: Allowed"` for the permission with `{ allow: true }`), and the exit-0 one becomes `"Answered: <label> · the answer command exited 0"`. Work each expected string out from that test's request and input with the rule of `answeredLine`.
   - `herdr/mods/forge/answer-block.test.js` (2 tests), `answer-line.test.js` (3 tests), `answer-rail.test.js` (1 test): native Home's tests. Their fake prints `LINE = "PRINTED LINE"` and they look for it exactly. Native Home now draws `Answered: <label> · PRINTED LINE`. Change what each test expects to that whole new line (keep `LINE` as what the fake prints).
   Do not change an assertion with `bad: true`, and do not change any `reply` or `archive` assertion: a failure there is a defect in your change. No test under `home/` should fail; if one does, read it before you change it.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/load.test.js herdr/mods/forge/engine-answer.test.js herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-rail.test.js home/answer.test.js home/track.test.js home/reply.test.js`

## Task 2
**The confirm window is one column**

**Exists because:** in the confirm window with a release code, the field, the hint and the button are squeezed in one uneven row and Cancel sits alone above them.

**Model:** sonnet

**Files:** `home/page.js`, `home/answer.test.js`.

**Interfaces:** `confirmPage({ text, action, fields, label, back, code = false })` in `home/page.js` (line 163) keeps its arguments. Its three callers in `home/server.js` (lines 302, 349, 363) do not change.

Facts:
- Today `confirmPage` draws `<div class="pad"><p>text</p><div class="line"><span class="grow"></span>Cancel link, then the form</div></div>`. The page CSS has `form{display:inline-flex;align-items:center;gap:6px;margin:0}` (line 36), so the form is a row inside a row.
- Tests read the confirm form with the helper `hidden(html, action)` in `home/answer.test.js` (line 186): it finds the first `<form method="post" action="${action}">` and reads each `<input type="hidden" name=".." value="..">` up to `</form>`. So the form's opening tag must stay exactly `<form method="post" action="…">` followed by the hidden inputs, with the class after `action` not allowed: put the layout class on a `<div>` inside the form, not on the form tag.
- Tests also assert `<a href="${HOME}" class="btn secondary">Cancel</a>` and `name="code"` with `autocomplete="off"`.

**Steps, test first:**

1. In `home/answer.test.js`, add a test `the confirm window is one column: text, code, hint, then Cancel and the button`. Add `confirmPage` to the file's import from `./page.js` (line 4 imports only `requestBlock` today). Call `confirmPage({ text: "Release now?", action: "/answer", fields: { id: "r1", repo: "/r" }, label: "Release now", back: "/?repo=%2Fr", code: true })` and assert on the HTML string:
   - the indexes are in this order: `<form method="post" action="/answer">`, `Release now?`, `Release code`, `name="code"`, `Only you know this code.`, `>Cancel</a>`, `<button class="danger">Release now</button>`, `</form>`;
   - `>Cancel</a>` is before `</form>` (Cancel is inside the form's last row);
   - the HTML has exactly one `<form`.
   A second call with `code: false` and `label: "Archive"`: no `name="code"`, and the order `<form method="post" action="/answer">`, `Release now?`, `>Cancel</a>`, `<button class="danger">Archive</button>`.
2. Replace the body of `confirmPage` with one form for both cases:

```js
export const confirmPage = ({ text, action, fields, label, back, code = false }) => {
  const hiddens = Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => `<input type="hidden" name="${esc(k)}" value="${esc(x)}">`)).join("");
  const ask = code // a Release or a Roll back: the release code to type
    ? `<label class="field">Release code<input type="password" name="code" autocomplete="off" required autofocus></label><p class="hint">Only you know this code. A tap without it releases nothing.</p>`
    : "";
  return dialog("Confirm", "Confirm", "", back, `<form method="post" action="${esc(action)}">${hiddens}<div class="pad confirm"><p>${esc(text)}</p>${ask}<div class="line"><span class="grow"></span>${link(back, "Cancel", "btn secondary")}<button class="danger">${esc(label)}</button></div></div></form>`, "", "small");
};
```

   Keep the comment line above the function.
3. CSS in the page CSS string of `home/page.js`, on a new line after the `.pad` rules (line 78):

```css
.dlg.small>form{display:block}.confirm{display:flex;flex-direction:column;gap:10px}.confirm p{margin:0}.confirm .hint{flex:none}.confirm .field{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}.confirm .line{margin-top:6px}
```

   And make the password field look like the text fields: in the two rules at lines 43 and 44 that start `input[type=text],input[type=search],textarea{` and `input[type=text],input[type=search]{flex:1}`, add `input[type=password]` to the first rule's selector list only (not to the `flex:1` rule). In the `@media(pointer:coarse)` line (112), the rule `input[type=text],textarea{height:36px;font-size:16px}` gets `input[type=password]` too.
   The selector is `.dlg.small>form` because the confirm window is the only `small` window: the Start work window's `form.start{display:flex;…}` (line 78) must not change.
4. Run the tests. `home/server.test.js` and `home/track.test.js` have confirm-page tests too: they must pass with no change.

**Verify:** `node --test home/answer.test.js home/server.test.js home/track.test.js home/release-code.test.js`

## Task 3
**The Refresh icon turns while data loads; the loading line goes**

**Exists because:** the line "Showing the last data. New data is loading. Reload" comes and goes on a page that now changes by itself, and it pushes the page's content down each time.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.test.js`, `home/track.test.js`.

**Interfaces:** `homePage(view)` reads `view.refreshing`; `trackPage({ …, refreshing })` takes `refreshing`. Both keep these inputs. `home/server.js` and `home/live.js` do not change.

Facts:
- `home/page.js` line 285 (in `homePage`) and line 334 (in `trackPage`) each draw `<p class="note">Showing the last data. New data is loading. <a …>Reload</a></p>` when `refreshing` is true.
- `home/live.js` (lines 20 to 25) swaps only what is inside `<main>` (`old.innerHTML = next.innerHTML`), and on the Chat tab only what is inside `aside.rail` and `nav.tabs`. It never swaps a tag's own attributes and never the header. So the sign of loading must be an element inside `<main>`, and on the Track page inside `<aside class="rail">`.
- Each page's header has a Refresh button: `post("/refresh", …, "Refresh", "icon", icon("refresh-cw"))` in `homePage` (line 283) and in `trackPage` (the `bar(…)` call near line 330). `post` (line 19) draws `<form method="post" action="/refresh">…<button class="icon" …><svg …></button></form>`; its fourth argument is the button's class.
- The page CSS already has `.spin{animation:spin .9s linear infinite}` and `@keyframes spin` (line 31), and `[hidden]` hides an element.
- `home/backlog.test.js` line 70 asserts that the Backlog page's whole HTML does not hold the string `refresh`. The page CSS is in every page, so the new CSS rule must not hold that string: select the button by a class, never by `action="/refresh"`.
- `homePage` is tested by direct calls in `home/server.test.js` (lines 107 to 142, with `refreshing: false`); `trackPage` is called directly in `home/track.test.js` (lines 265, 296, 302).

**Steps, test first:**

1. Tests.
   - In `home/server.test.js`, next to the direct `homePage` tests: copy the nearest test's view, set `refreshing: true`, and assert the HTML includes `<main><i id="loading" hidden></i>`, includes `class="icon rf"`, and does not include `Showing the last data`. With `refreshing: false`: no `id="loading"`.
   - In `home/track.test.js`, next to a direct `trackPage` call: copy its arguments, set `refreshing: true`, and assert the HTML includes `<aside class="rail"><i id="loading" hidden></i>`, includes `class="icon rf"`, and does not include `Showing the last data`. With `refreshing: false`: no `id="loading"`.
2. In `homePage`: replace the line-285 expression with `view.refreshing ? '<i id="loading" hidden></i>' : "",` (it is the entry right after `"<main>"` in the `body` array), and change the Refresh button's class argument from `"icon"` to `"icon rf"`.
3. In `trackPage`: delete the line-334 entry (`refreshing ? \`<p class="note">Showing the last data…\` : "",`). In the `rail` string, change `\`<aside class="rail"><section class="rstate">` to `\`<aside class="rail">${refreshing ? '<i id="loading" hidden></i>' : ""}<section class="rstate">`. Change the Refresh button's class argument in the `bar(…)` call from `"icon"` to `"icon rf"`.
4. CSS, on a new line after line 31 in the page CSS string:

```css
body:has(#loading) .rf svg{animation:spin .9s linear infinite}
```

5. Run `node --test home/*.test.js`. If a test asserts the exact old button HTML `<button class="icon"` for Refresh, change it to `class="icon rf"`. Do not change `home/backlog.test.js`.

**Verify:** `node --test home/server.test.js home/track.test.js home/backlog.test.js home/live.test.js home/events.test.js`

## Task 4
**A group of tool calls is one short line; a row opens to the full command**

**Exists because:** the closed line of a tool group shows every tool's full command joined together, so one group fills the Chat tab.

**Model:** sonnet

**Files:** `home/chat-page.js`, `home/chat-page.test.js`, `home/AGENTS.md`.

**Interfaces:** `groupHtml(g, tools)` in `home/chat-page.js` (lines 51 to 57) keeps its arguments and still returns one `<details class="tools…" id="g-N">`. The piece ids do not change. `home/chat.js` does not change (its `draw` keeps a group open across a redraw; a row inside is allowed to close).

Facts:
- Today: `head` is `Running ${title}` for a group with a tool that is not done, else `${n} tool call(s): ${all titles joined with ", "}`. Each row is `<div class="trow …"><span class="tg">title</span><span class="mono">status</span>icon</div>`.
- A title can hold newlines and any character. Every use goes through `esc`.
- `CHAT_CSS` already has `.trow{display:flex;align-items:center;gap:10px;padding:2px 0 2px 22px}`, `.trow .tg{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;…}`, `.tools summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:8px;padding:2px 0}` and `.cmd{padding:10px 14px;font:12px ui-monospace,…;color:var(--f70);overflow-x:auto;white-space:pre}`, and `.field{background:var(--f6);border-radius:12px}`.
- Existing tests in `home/chat-page.test.js` (line 54 and line 74) assert `<summary>Running cat x` or `<summary>Running ls`, `<summary>2 tool calls` with `ls, cat x`, two `class="trow` rows, `/^<details class="tools live" id="g-1">/`, and that no `<details` is `open`. The helper there is `tool(id, title, status = "pending", sessionUpdate = "tool_call")`.

**Steps, test first:**

1. In `home/chat-page.test.js`:
   - Change the line-54 test's summary assertions to the new shape: a live group's HTML includes `<summary><span class="t1">Running cat x</span>` or `<summary><span class="t1">Running ls</span>`; a done group of `ls` then `cat x` includes `<summary><span class="t1">2 tool calls · cat x</span>` and does not include `ls, cat x`. Keep the other assertions (two `class="trow`, the `^<details class="tools live" id="g-1">` match, no `open`).
   - Add a test `a long command is one line when closed and whole when its row is open`: feed one tool with the title `"python3 - <<'EOF'\nprint(1)\nEOF"` and status `completed`. Assert: the summary is `<summary><span class="t1">1 tool call · python3 - &lt;&lt;&#39;EOF&#39;</span>` (that is the title's first line through `esc` from `home/page.js` line 9, which turns `<` into `&lt;` and `'` into `&#39;`); the HTML has one `<details class="trow`; the row's summary holds only the first line; the full title, escaped, with its newlines, is inside `<div class="field cmd">…</div>`; no `<details` has ` open`.
   - Add a test `a tool with no title yet is the row "tool"`: feed one tool with the title `""` and status `pending`; the HTML includes `<span class="tg">tool</span>` and `<summary><span class="t1">Running tool</span>`.
2. Replace `groupHtml`:

```js
const line1 = (title) => esc(String(title ?? "").trim().split("\n")[0] || "tool"); // a tool with no title yet still gets a row label
const groupHtml = (g, tools) => {
  const ts = g.ids.map((i) => tools.get(i)), run = ts.findLast((t) => !done(t));
  const head = run ? `Running ${line1(run.title)}` : `${ts.length} tool call${ts.length === 1 ? "" : "s"} · ${line1(ts.at(-1).title)}`;
  const rows = ts.map((t) => `<details class="trow${pickClass("st", STATUS, t.status)}${pickClass("k", KINDS, t.kind)}"><summary><span class="tg">${line1(t.title)}</span><span class="mono">${esc(t.status)}</span>${t.status === "completed" ? I.ok : t.status === "failed" ? I.fail : I.spin}</summary><div class="field cmd">${esc(t.title)}</div></details>`).join("");
  return `<details class="tools${run ? " live" : ""}" id="${g.id}"><summary><span class="t1">${head}</span></summary>${rows}</details>`;
};
```

   `.t1` is already in `CHAT_CSS` (`flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap`).
3. CSS in `CHAT_CSS` (one JavaScript string with `\n` between rules; the rules are inside `@scope (.chatbox) {` and the string's last `}` closes that scope): replace the rule `.trow{display:flex;align-items:center;gap:10px;padding:2px 0 2px 22px}` with

```css
.trow{padding:2px 0 2px 22px}.tools .trow>summary{gap:10px;padding:0}.trow .cmd{margin:4px 0 6px;max-height:14lh;overflow:auto}
```

   (`.tools summary` already makes each summary a flex row with a pointer cursor and no marker.)
4. In `home/AGENTS.md`, in the Track page paragraph, change `tool calls fold into groups (\`g-N\` pieces)` to `tool calls fold into groups (\`g-N\` pieces): a closed group is one line, and each row opens to the tool's whole title`.
5. Run the tests. `home/chat.test.js` (`a redrawn group stays open`) must pass with no change.

**Verify:** `node --test home/chat-page.test.js home/chat.test.js home/server.test.js`

## Task 5
**The Answer block with several questions is a column, and each choice shows its hint**

**Exists because:** in a request with several questions, every question and choice runs together in one wrapped row with the Answer button at its end, and the text that explains each choice is not shown.

**Model:** sonnet

**Files:** `home/page.js`, `home/answer.test.js`.

**Interfaces:** `requestBlock(q, repo = "")` in `home/page.js` (lines 138 to 157) keeps its arguments. No field name or value changes: `POST /answer` in `home/server.js` reads `pick`, or `q0`, `q1`, … (`form.getAll` for a `multi` question), and `text`, `act`, `message`.

Facts:
- `q.questions[i]` is `{ text, multi, hints }`; `hints[j]` is the explanation of choice `j` and can be `""` or missing. `q.choices[i]` is the list of labels of question `i`.
- Today the last branch (`else`) draws, inside one `<form method="post" action="/answer">` (`form(inner)` adds `hid(q.id)` and `repoField(repo)`): for each question `<div class="q">text</div>` then each choice as `<label class="opt"><input type="radio|checkbox" name="q${i}" value="label"> label</label> `, then `<button class="primary">Answer</button>`. The page CSS has `form{display:inline-flex;align-items:center;gap:6px;margin:0}` and `.rq form{flex-wrap:wrap}`, so all of it is one wrapped row.
- The single-question branch draws one button per choice with `name="pick"` and the hint only as `title`.
- Existing page CSS: `.opt{display:flex;align-items:baseline;gap:8px;min-width:0;cursor:pointer}` and `.opt .hint{flex:1;min-width:0;font-size:12px;color:var(--muted)}` (line 76), with phone rules for `.opt .hint` at line 111. `.opt` is used by other windows: do not change those rules; add new ones under `.qs`.
- Tests read the request form's hidden fields from `<form method="post" action="/answer">`: keep that opening tag exactly, and put the layout class on a `<div>` inside the form.

**Steps, test first:**

1. In `home/answer.test.js`, add a test `several questions are a column: each question a block, each choice a line with its hint, Answer last`. Call `requestBlock` (already imported there, line 4) with `{ id: "a".repeat(16), kind: "question", questions: [{ text: "First?", multi: false, hints: ["why A", ""] }, { text: "Second?", multi: true, hints: [] }], choices: [["A", "B"], ["C <x>"]], actions: null, recommended: null, card: null, tool: null, note: null, release: null }` and `"/r"`. Assert:
   - the HTML has exactly two `<fieldset class="qb">`;
   - order of indexes: `First?`, `name="q0" value="A"`, `why A`, `name="q0" value="B"`, `Second?`, `type="checkbox" name="q1" value="C &lt;x&gt;"`, `<button class="primary">Answer</button>`;
   - `<small class="hint">why A</small>` is there, and the HTML has exactly one `<small class="hint">` (an empty or missing hint draws nothing);
   - `<form method="post" action="/answer">` is there once in that block's choice form.
   Add a second test `one question keeps its buttons and shows each hint under them`: one question `{ text: "Go?", multi: false, hints: ["now", ""] }`, choices `[["Yes", "No"]]`: the HTML still has `<button class="outline" name="pick" value="Yes"` and has `<p class="hints"><b>Yes</b>: now</p>`, and has no `<b>No</b>`.
2. In `requestBlock`, replace the `else` branch's `main = …` with:

```js
    main = form(`<div class="qs">${q.questions.map((x, i) => `<fieldset class="qb"><legend class="q">${esc(x.text)}</legend>${(q.choices[i] ?? []).map((label, j) => `<label class="opt"><input type="${x.multi ? "checkbox" : "radio"}" name="q${i}" value="${esc(label)}"><span>${esc(label)}${x.hints?.[j] ? `<small class="hint">${esc(x.hints[j])}</small>` : ""}</span></label>`).join("")}</fieldset>`).join("")}<div class="line"><span class="grow"></span><button class="primary">Answer</button></div></div>`);
```

   In the single-question branch, after the form of buttons, add the hints that are not empty: `${(q.choices[0] ?? []).map((label, j) => x.hints?.[j] ? `<p class="hints"><b>${esc(label)}</b>: ${esc(x.hints[j])}</p>` : "").join("")}`. Keep each button's `title`.
3. CSS in the page CSS string, on a new line after line 62:

```css
.rq form:has(>.qs){display:block}.qs{display:flex;flex-direction:column;gap:14px}.qb{display:flex;flex-direction:column;gap:6px;min-width:0;margin:0;padding:0;border:0}.qb legend{padding:0;margin-bottom:4px}.qs .opt{align-items:flex-start;padding:4px 6px;border-radius:6px}.qs .opt:hover{background:var(--hover)}.qs .opt input{margin-top:3px}.qs .opt>span{display:flex;flex-direction:column;min-width:0}.qs .opt .hint{flex:none;padding:0}.rq .hints{margin:0;font-size:12px;color:var(--muted)}.rq .hints b{font-weight:500}
```

   `.qs .opt .hint` (three classes) wins over the phone rule `.opt .hint{flex-basis:100%;padding-left:21px}` at line 111 without more rules, and it sets no `font-size`, so the touch rule at line 112 (13px) still applies.
4. Run the tests. `multi(f)` tests in `home/answer.test.js` (lines 109 to 130) post `q0` and must pass with no change.

**Verify:** `node --test home/answer.test.js home/track.test.js home/server.test.js home/reply.test.js`

## Task 6
**The edit form keeps Cancel and Save in a bar at the top**

**Exists because:** on the Design or Plan tab's edit form, Cancel and Save sit beside the text box and Save is off the screen.

**Model:** sonnet

**Files:** `home/page.js`, `home/doc.test.js`.

**Interfaces:** `trackPage` in `home/page.js` (line 299) keeps its arguments. `POST /doc` in `home/server.js` does not change: the form still sends the place fields, `base` and `text`.

Facts:
- Line 304 draws `<form method="post" action="/doc" class="docedit" data-keep>${repoField(place)}<textarea name="base" hidden>…</textarea><textarea name="text" rows="30" spellcheck="false">…</textarea><div class="row">Cancel link, <button>Save</button></div></form>`.
- The page CSS has `form{display:inline-flex;align-items:center;gap:6px;margin:0}` (line 36), so the text box and the buttons are one row and the buttons are pushed off the right side. Line 54 has `.docedit textarea{width:100%;font:13px ui-monospace,…;field-sizing:content;min-height:50vh}.docedit .row{gap:8px;padding:8px 0}`.
- The form is inside `<div class="tpane">`, which scrolls (`.tpane{overflow:auto;…}`, line 83); under 820 px its parent `.twork` scrolls (line 110). So `position:sticky;top:0` on the bar keeps it at the top of the edit area in both layouts.
- `home/doc.test.js` asserts the exact textarea tags, for example `<textarea name="text" rows="30" spellcheck="false">\n…</textarea>` and `<textarea name="base" hidden>\n…</textarea>`: do not change those tags or the `\n` after each.

**Steps, test first:**

1. In `home/doc.test.js`, add a test `the edit form has Cancel and Save in a bar above the text`: get the edit page the way the test at line 27 to 32 does, and assert the indexes are in this order: `action="/doc"`, `<div class="line dbar">`, `>Cancel</a>`, `<button class="primary">Save</button>`, `<textarea name="base" hidden>`, `<textarea name="text"`.
2. In line 304, move the buttons to the front and give the bar its classes:

```js
    `<form method="post" action="/doc" class="docedit" data-keep>${repoField(place)}<div class="line dbar"><span class="grow"></span>${link(here, "Cancel", "btn secondary")}<button class="primary">Save</button></div><textarea name="base" hidden>\n${esc(edit.base)}</textarea><textarea name="text" rows="30" spellcheck="false">\n${esc(edit.text)}</textarea></form>`
```

3. CSS, in line 54: replace `.docedit .row{gap:8px;padding:8px 0}` with

```css
.docedit{display:flex;flex-direction:column;align-items:stretch;gap:0}.dbar{position:sticky;top:0;z-index:1;padding:8px;background:var(--bg)}
```

   The Edit link of the read view (`<div class="row">…Edit…</div>` on line 305) is not changed.
4. Run the tests. If a test in `home/doc.test.js` asserts `<button>Save</button>`, change it to `<button class="primary">Save</button>`.

**Verify:** `node --test home/doc.test.js home/track.test.js home/live.test.js`

## Not in this plan

- A new line after a Reply, a tool's output in the chat, and an open tool row that stays open while its group changes: cut in the design.
- After the merge, a person runs `launchctl kickstart -k gui/$(id -u)/com.forge.home` and looks at the six places.
