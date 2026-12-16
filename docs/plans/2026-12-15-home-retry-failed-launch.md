# Home offers Try again on a run whose launch failed

**Goal:** a run in the engine state `launch-failed` gets a "Try again" button beside Archive in web Home and in native Home. One tap runs `muster recover <card>`. Before that, the engine actions move out of `herdr/mods/forge/load.js` into `herdr/mods/forge/actions.js`, because `load.js` itself says to move them when a sixth action comes, and the human said on 2026-12-15 to move them now.

**Design:** `docs/decisions/2026-12-15-home-retry-failed-launch.md`

**Branch:** `feat/home-retry-failed-launch`

**Verify the whole feature:** `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

Paths are from the repository root. Read `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` before any change. Followed: `docs/decisions/2026-12-13-home-engine-actions.md` (an action does its checks, runs the command, makes the line, reads the engine again, and gives back done or refused), the Archive action in every layer as the pattern, and `docs/learnings.md` line 504 (Home offers an action on a run only from what the engine itself marked) and line 541 (`role_prepare` runs again on recover).

Rules for every task:

- Lines in these files are long. Edit them in place. Do not wrap or reformat a line you do not change.
- No AI attribution in a commit message.
- A word the person sees comes from `model.js`, never from `main.js`, `home/server.js` or `home/page.js`.
- A run in the loader core's data is slim, with camelCase fields: `{ card, state, runState, blocked, ... }` (`runs` in `model.js` maps the engine's `run_state` to `runState`).

## Task 1
**Move the engine actions from load.js to actions.js, with no change in behavior**

**Exists because:** `load.js` line 365 says "Move them out when one of these comes: a sixth engine action". Task 3 adds the sixth. Without the move the file breaks its own rule.

**Model:** sonnet

**Files:** new `herdr/mods/forge/actions.js`; `herdr/mods/forge/load.js`; `herdr/mods/forge/load.test.js`; `herdr/mods/forge/AGENTS.md`; `home/AGENTS.md`.

**Interfaces:** `actions.js` exports `engineActions(A)`. It gives an object of methods (`answer`, `reply`, `archive`, `pause`, `step`) that use `this` as the loader core. `createLoader(A)` in `load.js` spreads it into the object it returns, so every caller still calls `core.answer(...)`, `core.archive(...)` and so on. No caller changes.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js`:
   - Replace the test "the engine actions say in load.js when they move to a file of their own" (near line 656) with this test:
     ```js
     test("the engine actions are in actions.js, and load.js keeps none", () => {
       const a = src("./actions.js"), l = src("./load.js");
       assert.match(a, /The engine actions of both Homes \(docs\/decisions\/2026-12-13-home-engine-actions\.md\)/);
       for (const name of ["answer", "reply", "archive", "pause", "step"]) { assert.match(a, new RegExp(`^ +async ${name}\\(`, "m"), name); assert.doesNotMatch(l, new RegExp(`^ +async ${name}\\(`, "m"), name); }
       assert.match(l, /\.\.\.engineActions\(A\)/);
       assert.doesNotMatch(a, /from "(herdr|gpui-kit|gpui-base|fs|fs\/promises|node:[^"]*)"/); // as load.js: no module of Herdr or Node
       assert.deepEqual([...a.matchAll(/from "([^"]+)"/g)].map((m) => m[1]), ["./model.js"]); // it imports nothing but model.js
     });
     ```
     `src` is the helper that file already has (it reads a file beside the test). Move the methods with the indentation they have now (4 spaces): do not indent them again, so the diff shows a pure move.
   - Import guard for the new file: the test "load.js imports every model.js name it uses, and only names model.js exports" (near line 322) uses the helpers `unimported(file, module, from)` and `imported(text, from)`. Read `unimported` and the constant `LOCAL` it uses, give `LOCAL` an entry for `"./actions.js"` as `"./load.js"` has one, and add a test: `test("actions.js imports every model.js name it uses, and only names model.js exports", () => { assert.deepEqual(unimported("./actions.js", model, "./model.js"), []); for (const n of imported(src("./actions.js"), "./model.js")) assert.ok(n in model, n); });`. A name missing from the import (for example `RELEASE_CODE` or `pausable`) fails only when its path runs (`docs/learnings.md` line 41), so this guard is needed.
   - In the test "the agent files and the glossary say how Home is built" (near line 661): change `assert.match(mod, /The engine actions are .answer., .reply., .archive., .pause. and .step./);` only if step 4 below changes that sentence (it does not), and change `assert.match(rd("../../../home/AGENTS.md"), /run in the loader core \(.pause. and .step. in .load\.js.\)/);` to match `actions.js` (step 5).
   - Any other test in `herdr/mods/forge/*.test.js` or `home/*.test.js` that reads the text of `load.js` for an engine action (search each test file for `load.js`) now reads `actions.js` for that text. A test that says "`load.js` imports nothing but `model.js`" changes to allow exactly `./model.js` and `./actions.js`.
   - Run `node --test herdr/mods/forge/load.test.js` and see the new test fail.
2. Make `herdr/mods/forge/actions.js`:
   - First line: `// The engine actions of both Homes (docs/decisions/2026-12-13-home-engine-actions.md). They were in load.js until a sixth action came (docs/decisions/2026-12-15-home-retry-failed-launch.md).`
   - Then the comment block that is in `load.js` now from "Each action does the whole thing" to "It runs none of these commands by itself." (the three lines after the ponytail comment), unchanged.
   - One import line from `./model.js` with exactly the names the moved code uses (among them `musterCmd`, `answerArgv`, `answeredLine`, `replyArgv`, `archiveArgv`, `archivable`, `asks`, `confirmOf`, `isMerge`, `RELEASE_CODE`, `rowAction`, `pausable`; check each against the code).
   - Move, unchanged, with their comments: `printed`, `engine`, `AGENT_STEPS` and `startAgent` (now near lines 33 to 52 of `load.js`; they are used only by the actions).
   - `export const engineActions = (A) => ({ ... });` holding, unchanged and with their comments, the methods `answer`, `reply`, `archive`, `pause` and `step`. Keep them as methods (`async answer(...) { ... }`), never arrow functions: they use `this`.
3. In `herdr/mods/forge/load.js`:
   - Delete what moved, and the line `// --- engine actions (...) ---` with the four-line ponytail comment under it.
   - `unread` and `moved` stay in `load.js` (they read the loader's own cache and git; `unread` uses the constant `MUSTER` of `load.js`). Keep their comments.
   - Add `import { engineActions } from "./actions.js";` under the import from `./model.js`.
   - Where the block was, put: `    // --- engine actions: actions.js (answer, reply, archive, pause, step). unread and moved are their checks. ---` and under it `    ...engineActions(A),`.
   - Remove from the `./model.js` import every name `load.js` no longer uses. Check each name with a search before you remove it: `musterCmd` stays (`draftRun` uses it), and `startArgs(` must still be in `load.js` exactly 2 times (`model.test.js` near line 836 counts it).
4. `herdr/mods/forge/AGENTS.md`: keep the sentence "The engine actions are `answer`, `reply`, `archive`, `pause` and `step`". Change the text that says `load.js` "imports nothing but `model.js`" to say it imports `model.js` and `actions.js`, and that `actions.js` holds the engine actions, imports nothing but `model.js`, and reaches the machine only through the adapter and the loader core it is spread into. Change "A comment at their head in `load.js` says when they move to a file of their own." to "They are in `actions.js`."
5. `home/AGENTS.md`: each place that puts an engine action in `load.js` now names `actions.js`: "(`answer`, `reply` and `archive` in `load.js`)", "(`pause` and `step` in `load.js`)", "`load.js` `answer` calls the adapter's `checkCode`". Leave "`saveDoc`" and every other mention of `load.js` as it is. Also change "After a change under `home/` or to `load.js` or `model.js`" to name `actions.js` too.
6. Search the repository for other text that puts these five methods in `load.js` (`rg -n "load\\.js" AGENTS.md GLOSSARY.md docs/muster herdr/mods/forge/*.js home/*.js`) and fix a comment that is now wrong. Do not change files under `docs/decisions/` or `docs/plans/`.

**Verify:** `node --test herdr/mods/forge/*.test.js home/*.test.js`

## Task 2
**model.js says which run can be tried again**

**Exists because:** both Homes draw a button only from what `rowAction` in `model.js` gives. Without this, each Home would hold its own rule for "the launch failed".

**Model:** sonnet

**Files:** `herdr/mods/forge/model.js`; `herdr/mods/forge/model.test.js`; `herdr/mods/forge/row-action.test.js`; `herdr/mods/forge/AGENTS.md`.

**Interfaces it gives:** `retryable(r, requests = [])`, `retryArgv(r)`, `RETRY` (the words), and the field `retry` of `rowAction`.

**Steps, test first:**

1. `herdr/mods/forge/model.test.js`: add `retryable`, `retryArgv` and `RETRY` to the import from `./model.js`, and add after the test "archivable: only a blocked run ...":
   ```js
   test("retryable: only a run whose launch failed, with nothing asked; the argv names its id", () => {
     const r = (runState, extra = {}) => ({ card: "t_1", state: "ended", runState, blocked: "the launch failed", ...extra });
     assert.equal(retryable(r("launch-failed")), true);
     for (const s of ["working", "stopped", "finished-skipped", "asking", "launching", "", null]) assert.equal(retryable(r(s)), false, String(s));
     assert.equal(retryable(r("launch-failed"), [{ id: "r1" }]), false); // an open request keeps its run: it has Answer
     assert.equal(retryable({ card: "t_1", state: "launch-failed", blocked: "x" }), false); // a record with no run_state: the engine's state table does not cover it
     assert.equal(retryable(null), false);
     assert.deepEqual(retryArgv({ card: "t_1" }), ["recover", "t_1"]);
     assert.deepEqual(RETRY, { label: "Try again", tip: "Start this run's launch again", done: "The run started again.", refused: "That launch cannot be tried again now.", running: "That launch is being tried again now. Wait for it.", failed: "Try again failed" });
   });
   ```
2. `herdr/mods/forge/row-action.test.js`:
   - In the fixture `C` (line 19) add `retry: false` after `archive: false`.
   - After the case "a blocked run with nothing asked" (line 46) add: `  C("a run whose launch failed", "needs", "run::t_fail:/r/forge", bare({ run: { card: "t_fail", state: "ended", runState: "launch-failed", actor: "human", blocked: "The coding agent did not start" }, requests: [] }), { kind: "tab", label: "Open tab", archive: true, retry: true }),`. Then run the file. If the walk says this row has another `kind`, `label`, `web` or `native` value than the case names, read `rowStep` in `model.js` and write into the case what the code gives for such a run today (this task must not change `rowStep`); `archive: true` and `retry: true` must hold.
   - In "the walk, model.js" (line 52) add `retry` to both objects of the `deepEqual`: `retry: a.retry` and `retry: c.retry`.
   - Run `node --test herdr/mods/forge/model.test.js herdr/mods/forge/row-action.test.js` and see both new parts fail.
3. `herdr/mods/forge/model.js`, under `archiveArgv` (line 255):
   ```js
   // A run Home may try again: one whose launch failed (the engine's state launch-failed, whose own words are "recover it or archive it"), with no open request.
   // No other blocked state: muster recover means other things there (docs/decisions/2026-12-15-home-retry-failed-launch.md).
   export const retryable = (r, requests = []) => covered(r) && r.runState === "launch-failed" && requests.length === 0;
   export const retryArgv = (r) => ["recover", r.card];
   // The words of Try again, for both Homes.
   export const RETRY = { label: "Try again", tip: "Start this run's launch again", done: "The run started again.", refused: "That launch cannot be tried again now.", running: "That launch is being tried again now. Wait for it.", failed: "Try again failed" };
   ```
   `covered` is defined at line 84, above.
4. `rowAction` (line 409): the backlog return gets `retry: false` after `archive: false`; the other return gets `retry: retryable(it.run, it.requests ?? [])` after the `archive` field. In the comment above it change "Gives { ask, step, archive }" to "Gives { ask, step, archive, retry }" and add after "archive: whether Archive is offered (archivable)." the words " retry: whether Try again is offered (retryable)."
5. `herdr/mods/forge/AGENTS.md`: change "(`rowAction`: Answer or Reply, the row's step, and whether Archive is offered)" to "(`rowAction`: Answer or Reply, the row's step, and whether Archive and Try again are offered)". The test in `load.test.js` matches only the start `each row's action (\`rowAction\`:`, so it still passes.
6. Run the two test files. Then run `node --test herdr/mods/forge/*.test.js home/*.test.js`: a test elsewhere that compares the whole result of `rowAction` with `deepEqual` needs the new field.

**Verify:** `node --test herdr/mods/forge/model.test.js herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js`

## Task 3
**The engine action retry in actions.js**

**Exists because:** a Home runs no `muster` command by itself (`herdr/mods/forge/AGENTS.md`). Without this action neither Home can run `muster recover`.

**Model:** sonnet

**Files:** `herdr/mods/forge/actions.js`; `herdr/mods/forge/load.js` (one comment); `herdr/mods/forge/load.test.js`; `herdr/mods/forge/AGENTS.md`.

**Interfaces:** takes `retryable`, `retryArgv`, `RETRY` from Task 2. Gives `core.retry(card, { on = null, call } = {})`, which resolves to `{ refused: text }` or `{ done: { text, bad } }`.

**Steps, test first:**

1. `herdr/mods/forge/load.test.js`, after the test "archive: a read of the engine, only a run that archivable allows, then the command and one more read" (it uses the helper `engineOf(requests, runs, run, over, readOk)`, the constants `ok` and `bad`, and `e.sent()`, `e.reads()`):
   ```js
   test("retry: a read of the engine, only a run whose launch failed, then muster recover and one more read", async () => {
     const failed = { card: "t_1", state: "ended", runState: "launch-failed", blocked: "The coding agent did not start" };
     let e = engineOf([], [failed]);
     assert.deepEqual(await e.L.retry("t_1", e.o), { done: { text: "The run started again.", bad: false } });
     assert.deepEqual(e.sent(), [["recover", "t_1"]]); assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 600000 }); assert.equal(e.reads(), 2);
     assert.deepEqual(await e.L.retry("t_9", e.o), { refused: "That launch cannot be tried again now." });
     e = engineOf([{ id: "q1", kind: "question", run_card: "t_1", questions: [], choices: [] }], [failed]);
     assert.deepEqual(await e.L.retry("t_1", e.o), { refused: "That launch cannot be tried again now." }); assert.deepEqual(e.sent(), []); // an open request keeps its run
     e = engineOf([], [{ ...failed, runState: "stopped" }]);
     assert.deepEqual(await e.L.retry("t_1", e.o), { refused: "That launch cannot be tried again now." }); assert.deepEqual(e.sent(), []);
     e = engineOf([], [failed], (cmd) => (cmd === "muster" ? { code: 1, stdout: "", stderr: "recover t_1: failed at tab: no window\n" } : bad));
     assert.deepEqual(await e.L.retry("t_1", e.o), { done: { text: "Try again failed: recover t_1: failed at tab: no window", bad: true } }); assert.equal(e.reads(), 2);
     e = engineOf([], [failed], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
     assert.deepEqual(await e.L.retry("t_1", e.o), { done: { text: "Try again failed: no", bad: true } });
     e = engineOf([], [failed], undefined, {}, false); // the read of the engine failed
     assert.deepEqual(await e.L.retry("t_1", e.o), { refused: "The runs on this machine could not be read. Nothing ran. Try again." }); assert.deepEqual(e.sent(), []);
   });
   ```
   If `engineOf`'s third argument does not take `undefined` for its default the way this call needs, pass the default function the helper names (`(cmd) => (cmd === "muster" ? ok("done") : bad)`). Read the test "#571, #572: a failed read of the engine stops a confirmed answer and an archive" for how a failed read is made, and make the last case the same way.
   - In the Task 1 test "the engine actions are in actions.js, and load.js keeps none", add `"retry"` to the list of names.
   - Change `assert.match(mod, /The engine actions are .answer., .reply., .archive., .pause. and .step./);` to `assert.match(mod, /The engine actions are .answer., .reply., .archive., .retry., .pause. and .step./);`.
   - Run the file and see the failures.
2. `herdr/mods/forge/actions.js`: add `retryable`, `retryArgv` and `RETRY` to the import, and add this method after `archive`:
   ```js
       // Tries the launch of one run again (muster recover), after a read of the engine: only a run whose launch failed (retryable). No confirm: a retry removes
       // nothing. The time limit is a launch's: the command returns once the agent has its brief, and the repository's prepare command can take minutes. When the
       // launch fails again the engine keeps the run in launch-failed with the new reason, so the row and its button stay.
       // ponytail: one time limit of 600 s; a launch that takes longer is cut off and shows as failed. muster recover can be run again. A longer limit when a real prepare needs it.
       async retry(card, { on = null, call } = {}) {
         const no = this.unread(on, await this.loadMuster(on, call, true));
         if (no) return { refused: no };
         const m = this.musterOf(on), of = (m?.runs ?? []).find((r) => r.card === card);
         if (!of || !retryable(of, asks(m.requests, of))) return { refused: RETRY.refused };
         const [cmd, args] = musterCmd(retryArgv(of));
         let done = { text: RETRY.done, bad: false };
         try { const r = await A.exec(cmd, args, { on, timeout: 600000 }); if (r.code !== 0) done = { text: `${RETRY.failed}: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true }; }
         catch (e) { done = { text: `${RETRY.failed}: ${e?.message ?? e}`, bad: true }; }
         await this.loadMuster(on, call, true);
         return { done };
       },
   ```
3. `herdr/mods/forge/load.js`: the comment line that Task 1 wrote becomes `    // --- engine actions: actions.js (answer, reply, archive, retry, pause, step). unread and moved are their checks. ---`.
4. `herdr/mods/forge/AGENTS.md`: "The engine actions are `answer`, `reply`, `archive`, `pause` and `step`" becomes "The engine actions are `answer`, `reply`, `archive`, `retry`, `pause` and `step`"; after the sentence that ends "`answer` can also give back confirm (ask the person first)." add: "`retry` (Try again) runs `muster recover <card>` for a run whose launch failed (`retryable` in `model.js`; design `docs/decisions/2026-12-15-home-retry-failed-launch.md`): it reads the engine first, asks nothing, and waits as long as a launch." In the sentence "A confirmed answer and an archive read the engine first and run nothing when that read failed (`unread`)." change "and an archive" to ", an archive and a retry".

**Verify:** `node --test herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js`

## Task 4
**Web Home: the Try again button and POST /retry**

**Exists because:** this is where the person taps. Without the route the button has nothing to post to.

**Model:** sonnet

**Files:** `home/server.js`; `home/answer.test.js`; `home/server.test.js`; `home/AGENTS.md`.

**Interfaces:** takes `rowAction(...).retry`, `retryable` and `RETRY` from `model.js` and `core.retry` from Task 3.

**Steps, test first:**

1. `home/answer.test.js` (helpers `setup`, `rq`, `POST`, `musters` at its head; `seed` in `home/fake.js` stores the runs under `f.store` key `"forge.muster."`, with a blocked run `c2` that has no `runState`). Add after the test "Archive: only the blocked run without a request, confirmed first":
   ```js
   test("Try again: only on a run whose launch failed, one tap, no confirm, and its line is a toast", async () => {
     const { f, app } = setup((cmd) => (cmd === "muster" ? { code: 0, stdout: "{}" } : {}));
     assert.equal((await app(rq())).body.split('action="/retry"').length - 1, 0); // the seeded blocked run has no run_state: no button
     const e = f.store.get("forge.muster.");
     e.files.runs = e.files.runs.map((r) => (r.card === "c2" ? { ...r, runState: "launch-failed", actor: "human", why: "the launch failed: recover it or archive it" } : r)); // the store holds slim rows (musterEntry): runState, not run_state
     const b = (await app(rq())).body;
     assert.equal(b.split('action="/retry"').length - 1, 1);
     assert.ok(b.includes(">Try again</button>"));
     assert.ok(b.indexOf('action="/retry"') < b.indexOf('action="/archive"')); // Try again stands before Archive
     const r = await app(POST("/retry", "card=c2&repo=%2Fr%2Fforge"));
     assert.equal(r.headers.location, "/?repo=%2Fr%2Fforge");
     assert.deepEqual(musters(f).map((c) => c.args), [["recover", "c2"]]);
     assert.ok((await app(rq())).body.includes("The run started again."));
     for (const card of ["c1", "nope"]) await app(POST("/retry", `card=${card}&repo=%2Fr%2Fforge`));
     assert.equal(musters(f).length, 1);
   });
   ```
   The store holds slim rows (`musterEntry` in `model.js` already mapped `run_state` to `runState`), so the test sets `runState`. A line in `said` is drawn once by the next GET (`saidToast` in `home/page.js`); if that assertion fails, assert the line the way the Reply test in `home/reply.test.js` asserts its own.
   Add a second test: `test("Try again: other taps are not refused while a launch runs, and a second tap on the same run starts nothing", ...)`. Make `setup` with a `muster` stand-in that returns a promise the test resolves later (for `args[0] === "recover"` only; every other `muster` call answers at once). Set `runState` as above, start `const first = app(POST("/retry", "card=c2&repo=%2Fr%2Fforge"))` without `await`, wait one turn (`await new Promise((r) => setTimeout(r, 5))`), then: a second `POST /retry` for `c2` gives a page whose next GET includes "That launch is being tried again now. Wait for it." and adds no second `recover` call; a `POST /refresh` at the same time is not answered with "Another action is running". Then resolve the promise and `await first`.
2. `home/server.test.js`: leave the test "a tap refused as busy keeps its repository" as it is (`/retry` does not go through `act`); in "web Home runs no engine action by itself" (lines 306 to 307) add `retryArgv` to the first pattern (`/answerArgv|replyArgv|archiveArgv|retryArgv|musterCmd|confirmOf|isMerge|createHash/`) and `/core\.retry\(/` to the list on the next line.
3. Run `node --test home/answer.test.js home/server.test.js` and see the failures.
4. `home/server.js`:
   - Add `retryable` and `RETRY` to the import from `../herdr/mods/forge/model.js` (line 12).
   - In `actions` (line 110 to 114), replace the `return step + (...)` line with:
     ```js
         const o = rowAction(lane, row, here), f = { card: row.item?.run?.card, repo: here?.root ?? "", ...extra };
         return step + (o.retry ? post("/retry", f, RETRY.label) : "") + (o.archive ? post("/archive", f, "Archive") : "");
     ```
   - After the `POST /archive` route (line 360 to 368) add:
     ```js
         // Try again on a run whose launch failed: no confirm (a retry removes nothing) and no release code (it moves no deploy branch). The card is found again in the server's own rows.
         // Not through act: a launch can take minutes, and its busy flag would refuse every other tap (an answer to a permission request too) for that time.
         // retrying holds the cards whose launch runs now, so a second tap on the same run starts nothing; the engine's launch lock is behind it.
         if (method === "POST" && path === "/retry") {
           const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && retryable(r.item.run, r.item.requests ?? []));
           if (!row) return gone(RETRY.refused);
           if (retrying.has(row.run.card)) return gone(RETRY.running);
           retrying.add(row.run.card);
           try { const r = await core.retry(row.run.card, { on: null, call }); if (r.refused) return gone(r.refused); said = r.done; return home; }
           finally { retrying.delete(row.run.card); }
         }
     ```
     `gone`, `home`, `said`, `hereOf`, `form` and `call` are the names the `/archive` route beside it uses. Declare `const retrying = new Set(); // cards whose Try again runs now` beside `let last = 0, pending = Promise.resolve(), said = null, busy = false;` (line 85). The request handler is `async function app(req)` (line 195), so `await` is legal here.
   - The Track page draws a row's buttons through the same `actions` function with its place in `extra`, so it needs no other change. Check that with a search for `actions(` in `home/server.js`. If the Track page draws Archive by another path, add Try again there the same way and say so in the commit message.
5. `home/AGENTS.md`, in the list of the lock, after the bullet that starts "`POST /doc` writes a track's design or plan with no release code.", add the bullet: "- `POST /retry` (Try again on a run whose launch failed) runs `muster recover <card>` with no release code and no confirm. Accepted: it moves no deploy branch and removes nothing, the card is found from the server's own rows, and the same person can already start an agent with any text. It does not hold the one-action-at-a-time flag (`act`): a launch can take minutes, the page waits for it (up to 600 s), and other taps go on; a second tap on the same run is refused while the first runs." And in the sentence "An answer, a Reply and an archive all run in the loader core" write "An answer, a Reply, an archive and a Try again all run in the loader core", with `retry` added to the names in its brackets.

**Verify:** `node --test home/answer.test.js home/server.test.js home/track.test.js`

## Task 5
**Native Home: the Try again button**

**Exists because:** the human chose both Homes. Without this the Herdr mod still shows only Archive.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`; `herdr/mods/forge/row-action.test.js`; `herdr/mods/forge/load.test.js`.

**Interfaces:** takes `rowAction(...).retry` and `RETRY` (`label`, `tip`, `running`, `failed`) from `model.js`, and `this.core.retry` from Task 3.

**Steps, test first:**

1. `herdr/mods/forge/row-action.test.js`:
   - In "the walk, native Home: homeView gives each row its button, and Archive where it is offered" (line 91) add after the `r.drop` line: `    assert.equal(r.again?.label ?? null, c.retry ? "Try again" : null, c.name + ": Try again");`
   - In "native Home: a step, Pause and Archive use no cx of the tap after an await, so a refusal is drawn" (line 156) add before the closing `});`:
     ```js
       v.h.toasts = []; v.h.core.retry = async (_card, { call }) => { await null; call.changed(); return { refused: "NO AGAIN" }; };
       await tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); assert.equal(lastToast(v.h), "NO AGAIN"); // one tap: no arming
       v.h.toasts = []; v.h.core.retry = async () => ({ done: { text: "The run started again.", bad: false } });
       await tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); assert.equal(v.h.toasts.at(-1)?.title, "The run started again."); // a done line is a toast too
       let n = 0; v.h.core.retry = async () => { n++; await new Promise((r) => setTimeout(r, 5)); return { done: { text: "x", bad: false } }; };
       const first = tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); await tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); await first;
       assert.equal(n, 1); assert.equal(lastToast(v.h), "That launch is being tried again now. Wait for it."); // a second tap while the first runs starts nothing and says so
     ```
     Read `toastOf` in `model.js` and `addToast` in `main.js` first: a done toast holds its line in `title` (`{ tone: "done", title: d.text, text: "" }`). If the stored toast has another shape, assert on the field that holds the line.
   - Add a drawing check to the same test or a new one beside "the walk, native Home": draw Home for the case "a run whose launch failed" and assert that an element with the id `g-${row.key}` exists and that one with the id `d-${row.key}` exists too (`find` gives an element, not its place, so the order is not tested). Set `v.h.core.homeLanes` as the test at line 156 does. Use the way `herdr/mods/forge/row-tap.test.js` draws (`drawing(() => h.renderHome(cx))` and `find(el, id)` from `fake-herdr.js`).
2. `herdr/mods/forge/load.test.js`, test "main.js keeps no copy of the loader's base" (lines 312 to 313): add `/retryArgv\(/` to the `doesNotMatch` list and `/this\.core\.retry\(/` to the `match` list.
3. Run `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js` and see the failures.
4. `herdr/mods/forge/main.js`:
   - Add `RETRY` to the import from `./model.js`.
   - After the method `archive(run, on, cx)` (line 375) add:
     ```js
       // Try again button: one tap runs the loader core's retry (muster recover <card>) for a run whose launch failed. No arming: a retry removes nothing.
       // A launch can take minutes, so a second tap on the same run while the first runs starts nothing. The line it gives is a toast, good or bad.
       retry(run, on, cx) {
         if (this.retrying === run.card) { this.toast({ refused: RETRY.running }, cx); return; }
         this.retrying = run.card; cx.notify();
         return cx.spawn(async (cx) => {
           try { this.toast(await this.core.retry(run.card, { on, call: callOf(cx) }), cx); }
           catch (e) { this.toast({ refused: `${RETRY.failed}: ${e?.message ?? e}` }, cx); }
           finally { this.retrying = null; }
           cx.notify();
         });
       }
     ```
     `retrying` is a field of the view like `armed`: `armed` is declared nowhere (it is read as `this.armed?.card`), so declare `retrying` nowhere either; an unset field is not equal to a card.
   - In `homeView` (line 622), after the `const drop = ...` line add: `      const again = a.retry ? { label: RETRY.label, go: (cx) => this.retry(it.run, it.on ?? null, cx) } : null; // a run whose launch failed: one tap` and add `again` to the object the row mapping returns, beside `drop`.
   - In `renderHome` (line 645), on the line before the `.when(r.drop, ...)` line add: `        .when(r.again, (e) => e.child(Button(\`g-${r.key}\`, { label: r.again.label, size: "sm", variant: "ghost", tooltip: RETRY.tip, disabled: this.retrying === r.item?.run?.card, onClick: (_e, cx) => { cx.stop_propagation(); r.again.go(cx); } })))`. `Button` in `herdr/mods/forge/ui.js` has the option `disabled` (line 107). In the plan text above, `\`` stands for a plain backtick: the line in `main.js` is a template literal like the `d-${r.key}` line under it.
5. Run every native test: `node --test herdr/mods/forge/*.test.js`. `fake-herdr.js` fails a test when a render makes a field or uses a stale `cx`; the code above uses `cx.spawn` as `archive` does.

**Verify:** `node --test herdr/mods/forge/row-action.test.js herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js herdr/mods/forge/row-tap.test.js`

## Not in this plan

- A confirm window, a spinner, `--resend` / `--adopt` / `--state`, and Try again on other blocked states: cut in the design.
- A `launch-failed` run in `engine/tests/contract/status/`: no file under `engine/` changes, so the engine suite is skipped for this branch.
- The running web Home keeps its old code until `launchctl kickstart -k gui/$(id -u)/com.forge.home`, and native Home until Herdr loads the mod again. The session that sent this plan does that after the merge.
