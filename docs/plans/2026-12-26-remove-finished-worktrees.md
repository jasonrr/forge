# Remove finished worktrees together

Goal: on Done this week, one button opens a list of every finished track that still has a worktree, and one tap removes the ticked ones and stops their Forge agents.

**Design:** `docs/decisions/2026-12-26-remove-finished-worktrees.md`

**Branch:** `feat/identify-stale-claude-and-codex-processe` (the branch of open pull request #1003, which this work joins)

Whole feature: `bash -c 'node --test home/*.test.js && node home/layout-check.mjs --require'`

Followed: `docs/learnings/home.md` (a dialog over a live page needs a real browser walk; a POST sends what it showed and is refused when that changed; a check in front of an action names what holds the second tap; "a run exists" is not "a run is at work"), #915 (a removal opens no agent), #663 (never with force), `home/docs/server-and-safety.md` (a route that touches a checkout goes through `act`; a POST never trusts a path from a form), `home/AGENTS.md`. The confirm dialog of `home/app/views.js` (`Confirm`) and `answered` in `home/app/logic.js` are reused, so closing, Escape, focus and the held second tap need no new code.

Measured on the person's machine: `muster status --json` takes 3.5 s and `muster relay list` 0.3 s. A batch of 29 therefore reads the engine once, and the agents before each removal.

Choices made here, inside the approved design: progress shows on the pressed red button ("Removing worktree 12 of 29…"), because a toast cannot change while a tap runs; the dialog stays open until the answer. The engine is read once for a batch, and the agents and git are read again for each worktree.

## Task 1
**A finished track offers Remove worktree while its agent holds an old question, and a removal stops the agent**

- **Exists because:** 10 of 29 finished tracks offer only Open agent, and a removed worktree leaves its agent running.
- **Model:** sonnet
- **Files:** `home/model.js` (`nextStep`), `home/actions.js` (`removeWorktree`), `home/server.js` (`stepOf`, `actsOf`), `home/model.test.js`, `home/load.test.js`, `home/start.test.js`, `home/docs/lists.md`
- **Interfaces:** the remove step may carry `waiting: true` (its agent holds a question), and the row's act in `GET /api/home` then carries `waiting: true`. `removeWorktree` gives `done.agent` (a sentence) only when an agent did not stop, and `done.branch` (a sentence) only when git kept the branch. Tasks 2 and 3 read both.

Steps, test first:

1. `home/model.test.js`, in the test `nextStep: pr, focus, remove, agent`, add (use the test's own `t` helper):
   ```js
   const live = { kind: "full-access", backend: "files", runState: "live", actor: "cleanup" }, relay = (status) => ({ status, address: "r1", mux: "relay" });
   assert.deepEqual(nextStep(t({ merged: true, run: live, agents: [relay("blocked")] })), { kind: "remove", label: "Remove worktree", waiting: true });
   for (const o of [{ agents: [relay("blocked"), relay("working")] }, { agents: [relay("blocked"), { status: "unknown", address: "t9", mux: "tmux" }] }, { agents: [{ status: "blocked", address: "t1", mux: "herdr-app" }] }, { agents: [relay("blocked")], run: null }, { agents: [relay("blocked")], merged: false }])
     assert.equal(nextStep(t({ merged: true, run: live, ...o })).kind, "focus", JSON.stringify(o));
   ```
   Add also: a blocked relay beside a terminal agent with status `done` gives `remove`.
   `covered(run)` in `home/model.js` decides which runs count: read it, and give `live` the fields it needs.
2. `home/model.js`, `nextStep`: before the line that returns the focus step, add
   ```js
   // A merged track of the engine: a question its relay agent still holds counts no more (needsWhat, relayWaiting). An agent that works, or that nobody can read, keeps Open agent.
   const asksOld = t.merged && covered(t.run) && t.agents.some((x) => x.status === "blocked") && t.agents.every((x) => x.status === "blocked" ? x.mux === "relay" : !["working", "unknown"].includes(x.status));
   if (asksOld) return { ...REMOVE_STEP, waiting: true };
   ```
3. `home/server.js`: in `stepOf`, the last `once(...)` adds `...(s.waiting ? { waiting: true } : {})` beside `nokey`; in `actsOf`, the object built from `a.post` keeps it the same way. In `home/start.test.js`, next to "Remove worktree is a nokey button; Start is not", add a test: a merged track of a covered live run whose relay agent is `blocked` gives the act `Remove worktree` with `waiting: true`, and `POST /next` with its fields runs `git worktree remove`.
4. `home/load.test.js`, in "step, Remove worktree: Home runs git itself and starts no agent (#915)" add cases. An item with `agents: [{ address: "ab12", status: "idle", mux: "relay", track: "/w/x" }, { address: "t1", status: "idle", mux: "herdr-app" }, { address: "cd34", status: "idle", mux: "relay", track: "/elsewhere" }]`:
   - after a removal that worked, the only `muster relay end` call is `["relay", "end", "ab12", "--track", "/w/x"]`, and it comes after `git worktree remove`;
   - after a refused removal (changes not committed) there is no such call;
   - when that command exits 1 with stdout `the relay did not end`, `done` is `{ text: "Worktree removed. Branch feat/x deleted. Its agent did not stop: the relay did not end (muster relay end ab12)", bad: false, agent: "Its agent did not stop: the relay did not end (muster relay end ab12)" }`.
   The test's `git` helper answers every command that is not git with exit 1: give it an answer for `muster relay end`.
5. `home/actions.js`: add above `removeWorktree`
   ```js
   // Stops the relay agents of a worktree that is gone: nothing on Home leads to them any more. --track: one that moved to another worktree is refused. An agent in a terminal stays: the terminal is the person's.
   async function endAgents(A, it, on) {
     const left = [];
     // The command stands in the line: the row is gone, so no button on Home can try again.
     const no = (a, why) => left.push(`${why} (muster relay end ${a.address})`);
     for (const a of (it.agents ?? []).filter((x) => x.mux === "relay" && (x.track ?? it.path) === it.path)) {
       try { const r = await A.exec("muster", ["relay", "end", a.address, "--track", it.path], { on, timeout: 30000 }); if (r.code !== 0) no(a, (r.stdout || r.stderr || "").trim().split("\n")[0] || `muster exited ${r.code}`); }
       catch (e) { no(a, String(e?.message ?? e)); }
     }
     return left.length ? `Its agent did not stop: ${left.join(" · ")}` : null;
   }
   ```
   In `removeWorktree`, call it once directly after the `if (kept) return …` line, and end each of the three later returns through one helper: `const gone = (text, branch = null) => ({ done: { text: agent ? `${text} ${agent}` : text, bad: false, ...(agent ? { agent } : {}), ...(branch ? { branch } : {}) } });`. The return for a branch that git did not delete passes its "Branch … stays: …" sentence as `branch`. When the text before it has no full stop at its end (a branch that stays, with git's reason), put one between them.
6. `home/docs/lists.md`, section "A row's action": say that a merged track of the engine whose relay agent only holds a question offers Remove worktree, and that a removal ends the track's relay agents after git removed the folder, and leaves a terminal's agent.

**Verify:** `node --test home/model.test.js home/load.test.js home/start.test.js home/row-action.test.js home/states.test.js`

## Task 2
**POST /remove-worktrees removes the picked worktrees one after another**

- **Exists because:** the page can only remove one row for each tap, and 29 single taps each read the engine for 3.5 s.
- **Model:** sonnet
- **Files:** `home/actions.js` (new `removeMany`), `home/server.js` (new route), `home/model.js` (`toastOf`), `home/load.test.js`, `home/start.test.js`, `home/model.test.js`, `home/server.test.js`, `home/docs/server-and-safety.md`
- **Interfaces:** takes from task 1 the remove step and `done.agent`. The form: `repo`, and one `track` for each ticked row, whose value is `JSON.stringify([key, branch, waiting])` with the `key` and `branch` fields of that row's Remove worktree act, and true when the act has `waiting`. Answer: the usual JSON answer with one toast.

Steps, test first:

1. `home/model.test.js`: `toastOf({ title: "2 worktrees removed. 1 was kept.", text: "X: why", part: true })` is `{ tone: "stop", title: "2 worktrees removed. 1 was kept.", text: "X: why", sticky: true }`; without `part` and `bad` it is tone `done`, `sticky: false`; with `bad: true` it is tone `stop`, sticky. In `toastOf`, before the last return: `if (d.title) return { tone: d.bad || d.part ? "stop" : "done", title: d.title, text: d.text, sticky: !!(d.bad || d.part) };`.
2. `home/load.test.js`, a new test "removeMany: one read of the engine, every check for each worktree, and one that is kept stops nothing", with the helpers of the test above it (`engineOf`, `aTrack`, `rowOf`, `gitCalls`). Three tracks `/w/a`, `/w/b`, `/w/c` on `feat/a`, `feat/b`, `feat/c`:
   - git refuses `/w/b` with "contains modified or untracked files": the result is `{ removed: 2, kept: ["<title of b>: it has changes that are not committed."], left: [] }`, `e.reads()` is 1, and `look` ran 3 times;
   - `say` got "Removing worktree 1 of 3…", "… 2 of 3…", "… 3 of 3…" and nothing else;
   - a key that `find` no longer gives, a row whose agent works now, and a worktree that is on another branch now are each kept with a reason, and no git removal ran for them;
   - a relay agent that is `blocked` now, picked with `waiting: false`: kept with "its agent has a new question.", no `git worktree remove`, no `relay end`; with `waiting: true` it goes;
   - `git` that throws for one item keeps that one and goes on;
   - an engine that cannot be read gives `{ refused }` and runs nothing;
   - a removal whose agent did not stop counts as removed and puts `"<title>: Its agent did not stop: …"` in `left`; the same for a branch that `git branch -d` refused.
3. `home/actions.js`, after `step`:
   ```js
   // Many worktrees, one after another: the check and the removal of `step` for each. picked: [{ key, branch, waiting }] as the page showed them. find(key): { lane, row } as the data has it now, or null.
   // look(): reads the agents again, before each one. The engine is read once: a read takes seconds, and an agent that began since then shows in look().
   // Gives { refused } (nothing ran) or { removed, kept, left }: kept, a line for each worktree that is still there; left, one for each agent that did not stop and each branch that stays.
   async removeMany(find, picked, { on = null, call, root = null, look = async () => {} } = {}) {
     const read = await this.loadMuster(on, call, true), no = this.unread(on, read);
     if (no) return { refused: no };
     const kept = [], left = []; let removed = 0;
     for (const [i, { key, branch, waiting }] of picked.entries()) {
       call?.say?.(`Removing worktree ${i + 1} of ${picked.length}…`);
       let name = branch || "A track";
       try {
         await look();
         const at = find(key), it = at?.row.item, s = at ? rowAction(at.lane, at.row).step : null;
         name = at?.row.title ?? name;
         if (s?.kind !== "remove") { kept.push(`${name}: its row changed, so nothing ran for it.`); continue; }
         if (s.waiting && !waiting) { kept.push(`${name}: its agent has a new question.`); continue; } // the list did not show it
         const why = await refusal(this, read, on, it, branch);
         const r = why ? { refused: why } : await removeWorktree(this, A, it, root ?? it.root, on, null);
         if (r.refused || r.done.bad) { kept.push(`${name}: ${(r.refused ?? r.done.text).replace("The worktree was not removed: ", "")}`); continue; }
         removed++;
         for (const why of [r.done.branch, r.done.agent]) if (why) left.push(`${name}: ${why}`);
       } catch (e) { kept.push(`${name}: ${e?.message ?? e}`); }
     }
     return { removed, kept, left };
   },
   ```
   Add `removeMany` to the name list of the test "the engine actions are in actions.js, and load.js keeps none".
4. `home/start.test.js`, a new test for the route, with `setup`, `POST`, `home`, `rowOf` of that file and a JSON POST as other tests make it:
   - two merged tracks: both go, git ran for both, the toast is `2 worktrees removed.`, no agent opened;
   - one refused by git: toast title `1 worktree removed. 1 was kept.`, its text names the track and the reason, tone `stop`, `ok` is true;
   - none removed: title `No worktree was removed.`, `ok` is false;
   - no `track`, a `track` that is not JSON of two texts and a true or false, and more than 200 of them: refused, and nothing ran;
   - a `track` whose key is a row that is not in the Done lane, or is no merged track (an empty track offers Remove worktree too): kept, and no git removal;
   - a covered live run with a `blocked` relay, posted with `waiting` true: `git worktree remove`, then `["relay", "end", <id>, "--track", <path>]`;
   - the same track twice in one form is removed once.
   In `home/server.test.js`, add `/remove-worktrees` to the routes of "a tap refused as busy keeps its repository".
5. `home/server.js`, after the `/next` block:
   ```js
   // Many finished worktrees at once, from the list on Done this week. Each track is the key and the branch that the page showed: a check, never a path that runs.
   if (method === "POST" && path === "/remove-worktrees") return act(async () => {
     const here = hereOf(form), picked = new Map();
     for (const text of form.getAll("track")) {
       let one = null; try { one = JSON.parse(text); } catch { /* not ours */ }
       if (!Array.isArray(one) || one.length !== 3 || typeof one[0] !== "string" || typeof one[1] !== "string" || typeof one[2] !== "boolean") return gone("That list could not be read. Nothing ran.");
       picked.set(one[0], { key: one[0], branch: one[1], waiting: one[2] });
     }
     if (!picked.size) return gone("No worktree is ticked. Nothing ran.");
     if (picked.size > 200) return gone("That is more than 200 worktrees. Nothing ran.");
     const find = (key) => { for (const lane of core.homeLanes(here).lanes) { const row = lane.key === "done" ? lane.rows.find((x) => x.key === key) : null; if (row) return { lane, row }; } return null; };
     const r = await core.removeMany(find, [...picked.values()], { on: null, call, look: () => A.look() });
     if (r.refused) return gone(r.refused);
     await fresh(here);
     const n = r.removed, k = r.kept.length;
     tell({ title: (n ? `${n} worktree${n === 1 ? "" : "s"} removed.` : "No worktree was removed.") + (n && k ? ` ${k} ${k === 1 ? "was" : "were"} kept.` : ""), text: [...r.kept, ...r.left].join("\n"), bad: !n, part: k + r.left.length > 0 });
     return home;
   }, gone);
   ```
   Check how a toast draws `text` with line breaks (`Toasts` in `home/app/views.js`, `.toast` in `home/page.js`): when it folds them, add `white-space:pre-line` to its text and a height limit with scrolling, so 29 lines stay on a phone's screen.
6. `home/docs/server-and-safety.md`: add `/remove-worktrees` to the `act` routes in "What holds a second tap", and one "Accepted:" line: it deletes folders after one confirm in the page and with no release code, because git refuses unsaved files, commits on no branch stop it, and the branch on GitHub stays. It holds `act` while it runs, so another tap that touches a checkout, Release now also, is refused until it ends.

**Verify:** `node --test home/model.test.js home/load.test.js home/start.test.js home/server.test.js`

## Task 3
**The button and the list on Done this week**

- **Exists because:** without it nothing on the page says which done tracks still have a worktree, or sends the new POST.
- **Model:** sonnet
- **Files:** `home/app/logic.js`, `home/app/views.js` (`Groups`, `Confirm`), `home/app/main.js`, `home/page.js` (CSS), `home/app.test.js`, `home/layout-check.mjs`, `home/docs/lists.md`
- **Interfaces:** reads `row.acts` of `GET /api/home` (the act `Remove worktree` with `fields.key`, `fields.branch` and maybe `waiting: true`); posts `/remove-worktrees` as task 2 says.
- **Mockup:** `docs/decisions/2026-12-26-remove-finished-worktrees-mockup/done.html` (parts 1 and 2; the progress is on the pressed button).

Steps, test first:

1. `home/app/logic.js`:
   ```js
   // The done tracks whose worktree can go, as the list's lines. A track of another machine has no acts here. value: what the page showed, for POST /remove-worktrees to check.
   export const removables = (rows) => rows.flatMap((row) => { const a = row.machine ? null : row.acts.find((x) => x.label === "Remove worktree" && x.post === "/next" && !x.off);
     return a ? [{ value: JSON.stringify([a.fields.key, a.fields.branch ?? "", !!a.waiting]), title: row.title, repo: row.t.repo?.label ?? "", ref: row.t.pr?.number ? `#${row.t.pr.number}` : "", last: row.t.last, waiting: !!a.waiting }] : []; });
   export const removeWords = (n) => `Remove ${n} worktree${n === 1 ? "" : "s"}`;
   // The confirm that main.js opens for them: it is made here and not by the server, and it stays as it was when it opened, whatever the page reads meanwhile.
   export const removeAsk = (rows, repo) => { const list = removables(rows); return list.length ? { action: "/remove-worktrees", fields: { repo }, label: removeWords(list.length), title: removeWords(list.length) + "?",
     text: "This deletes each folder, and its branch when git says it is merged, and stops its agent in Forge. A folder with changes that are not committed is kept. Files that git ignores, such as .env, go with their folder.", list } : null; };
   ```
   Tests in `home/app.test.js`: a row of another machine, a row with no act, a row with `off` and an `Open agent` row are left out; `waiting` is carried; one and many in the words; none gives null. In `home/start.test.js`, run `removables` on the Done rows of a real `GET /api/home` answer: the reference is `#<number>` of the pull request.
2. `home/app/views.js`, `Groups`, the `done` view: with `n = removables(rows).length` the line is, for `n > 0`, `<div class="hsay hrm"><p>123 tracks are done. 29 still have a worktree on this machine.</p><button type="button" class="hb flat" data-remove-worktrees>Remove worktrees…</button></div>` (singular forms: "1 track is done.", "1 still has a worktree on this machine."), and for `n === 0` the sentence of today, unchanged. The rows are those on screen, so the filter and the search narrow them.
3. `home/app/views.js`, `Confirm`: when `confirm.list` is there, the heading is `confirm.title`, the dialog has the class `many`, and between the text and the buttons stand a label with a checkbox `data-all` (no `name`, `defaultChecked`) and the words `All <n>`, then `<ul>` with one `<li key=${value}><label>` for each line: `<input type="checkbox" name="track" value=… defaultChecked />`, the title, `Its agent has an unanswered question` in a `<small>` when `waiting`, the repository, the reference and `ago(last)`. A confirm with no list draws as today. Test both in `home/app.test.js` with `all(html\`<${Confirm} …>\`)`.
4. `home/app/main.js`:
   - in `onClick`, beside `button[data-shortcuts]`: `if (e.target.closest("button[data-remove-worktrees]")) return openRemovals(…)`. `openRemovals(from)` returns when `dialogOn(state)`; it takes the rows on screen from the same call that the view uses (`screenOf` with the place of the route), sets `opener = from`, and `update({ confirm: removeAsk(rows, state.home?.here?.root ?? "") })`. When a Confirm that was opened this way closes, the focus goes back to `opener`, as the shortcuts do; when the button is gone, to the list.
   - a `change` listener for `.dlg.many input[type=checkbox]`: `data-all` sets every `track` box; any change sets `data-all` to checked, unchecked or `indeterminate`, writes `removeWords(n)` in the red button and the heading (with `?`), and disables the red button at 0. It writes to the page only, never to `state.confirm`: `answered` compares that object, and the focus effect runs when it changes. It does nothing while that confirm's POST is on its way (`running`).
   - Enter on a checkbox of that dialog does nothing (a browser would send the form).
   Read `onSubmit` and `taps.begin` first: the progress text takes the place of the red button's words by itself.
   Test in `home/app.test.js` what its fake page can hold; the browser walk below holds the rest.
5. `home/page.js` CSS: `.hrm` is a line with the button at its end that wraps on a phone; `.dlg.many` is up to 620 px wide, its list scrolls and its text and buttons stay in sight, also when the dialog fills a phone; a line's grid as in the mockup, and below 520 px the repository and the age go. Use only the colour names that exist, no `style` attribute, and no class that nothing draws (`home/design.test.js`).
6. `home/layout-check.mjs`: the seed has one merged track (`/w/done`). Add a second one (`/w/done-2`, branch `feat/done-2`, pull request 14, with a long title) and keep the checks that count rows right. After the Update box's walk add one at 1280 and 390 px on `/done`: click the button; the dialog shows 2 ticked lines; run `inPage`; untick one, and the red button says "Remove 1 worktree"; `All` unticked disables it; Escape closes it and the focus is on the button again; open it again (both are ticked again), unticked one, press the red button with a delayed answer, and read that the POST's body holds exactly the one ticked track, that Escape does not close the dialog while it runs, and that it is closed after the answer. Take a screenshot of the open dialog at both widths when `shots` is set.
7. `home/docs/lists.md`: describe the button, what it lists, that the list stays as it was at the tap, and that the server checks each again.

**Verify:** `bash -c 'node --test home/app.test.js home/design.test.js home/states.test.js && node home/layout-check.mjs --require'`

## Not in this plan

- An automatic removal, tick boxes on the rows, folder sizes, a keyboard key (the design's cuts).
- Stopping an agent in a terminal.
- A merged track that no engine run covers and whose relay agent holds a question: it stays in Needs you with Open agent, as `needsWhat` says today. None of the 10 on the machine is like that.
