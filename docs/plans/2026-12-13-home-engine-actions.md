# Home engine actions, pull request 1 of 3: answer, Reply and archive through the loader core

**Goal:** one module in `herdr/mods/forge/load.js` runs an answer to a request, a Reply and an archive from start to end, for both Homes. Web Home acts as it does today. Native Home gets web Home's two checks: a pick must be one of the request's choices, and a yes counts only for the request as it was shown.

**Design:** `docs/decisions/2026-12-13-home-engine-actions.md`

**Branch:** `feat/home-engine-actions`

**Verify the whole feature:** `node --test herdr/mods/forge/*.test.js home/*.test.js && bash hooks/glossary.test.sh`

**Before the merge:** the human looks at native Home in Herdr once (design item 8: no test opens Herdr): tap Merge on a request and see the confirm with its checks and no "Sending…" before it; Cancel; send a Reply; archive a blocked run with two taps. The build marks the pull request ready and stops. It does not merge, at any mode.

Followed: `draftRun` in `herdr/mods/forge/load.js` :303-317 (a loader method that checks, runs a command through `A.exec`, reads the engine again with `loadMuster` and gives back a result object) and its test in `load.test.js` :365-383; the guard tests of `load.test.js` :275-312; `home/fake.js` (a real loader core over a fake adapter); `fake-herdr.js` (the real `main.js` on stand-ins). Learnings: `docs/learnings.md` line 41 (grep every model name against the import line) and line 690 (a text-match test does not prove the shape of what `main.js` gives the loader: tasks 2 and 3 each also have tests that run the real code).

Rules for every task: paths are from the repository root. Use the words of `GLOSSARY.md` in comments and never a word on an `_Avoid_` line (say "request", never "card", in new text). Change no file that a task does not name. When an existing assertion that the task does not name fails, stop and report it: do not edit it.

## Task 1
**The engine actions in the loader core, with their tests**

**Exists because:** each Home has its own copy of the steps of an answer, a Reply and an archive, and only web Home has the pick check and the changed-request check. Without one module the two copies stay.

**Model:** sonnet

**Files:** `herdr/mods/forge/load.js`, `herdr/mods/forge/model.js`, `herdr/mods/forge/load.test.js`, `herdr/mods/forge/model.test.js`.

**Interfaces it gives** (tasks 2 and 3 call them; `call` is the call object every loader method takes, `on` is the machine or null):

- `core.answer(id, input, { on, call, confirmed })`. `input` is `{ allow } | { deny, message? } | { text } | { picks: [label | [labels]] }`, or a function that takes the request as the engine has it now and gives that object. `confirmed` is the token of the confirm the person said yes to, or null.
- `core.reply(card, text, { on, call })`.
- `core.archive(card, { on, call })`.
- Each resolves to exactly one of: `{ done: { text, bad } }` (the command ran; `text` is the line to show, null for an archive that worked), `{ confirm: { text, token, label, again } }` (only `answer`: ask first; `again` is true when a yes was given for a request that changed), `{ refused: text }` (nothing ran).
- The adapter may have `digest(text)`, which gives a short string for a text. Without it the token is the text.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js` add these tests (the place is named after the code). `fake`, `ok`, `bad`, `createLoader` and `model` are already in the file.

```js
// --- engine actions (docs/decisions/2026-12-13-home-engine-actions.md) ---
// A loader core whose engine says these requests and runs. The status script fails, so a read of the engine changes nothing; the engine command prints "done".
const engineOf = (requests, runs = [], run = (cmd) => (cmd === "muster" ? ok("done") : bad), over = {}) => {
  const f = fake(run, over);
  f.store.set("forge.muster.", { at: Date.now(), files: { ok: true, has: [], runs, requests } });
  return { f, L: createLoader(f.A), o: { on: null, call: f.call }, sent: () => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), reads: () => f.calls.filter((c) => c.cmd === "sh" && c.args[1] === model.MUSTER_SCRIPT).length };
};
const perm = { id: "p1", kind: "permission", run_card: "c1", questions: [], choices: [] };
const qn = (n) => ({ id: "q1", kind: "question", run_card: "c1", questions: Array.from({ length: n }, () => ({ text: "?", multi: false })), choices: Array.from({ length: n }, () => ["A", "B", "C", "Retry"]) });
const build = (over = {}) => ({ id: "b1", kind: "build", run_card: "c1", questions: [{ text: "Merge?" }], actions: ["merge", "send-back", "nothing"], choices: [["Merge PR #7", "Send back", "Leave PR open"]], release: null, ...over });
const c1 = { card: "c1", base: "main" };

test("answer: the exact decisions answer arguments per kind, the printed line, and one read of the engine after", async () => {
  const send = async (q, input) => { const e = engineOf([q]); return { r: await e.L.answer(q.id, input, e.o), sent: e.sent(), e }; };
  const base = (q) => ["decisions", "answer", q.id];
  const first = await send(perm, { allow: true });
  assert.deepEqual(first.sent, [[...base(perm), "--allow"]]); assert.deepEqual(first.r, { done: { text: "done", bad: false } }); assert.equal(first.e.reads(), 1);
  assert.deepEqual(first.e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 120000 });
  assert.deepEqual((await send(perm, { deny: true, message: " no " })).sent, [[...base(perm), "--deny", "--message=no"]]);
  assert.deepEqual((await send(perm, { deny: true })).sent, [[...base(perm), "--deny"]]);
  assert.deepEqual((await send(qn(1), { picks: ["Retry"] })).sent, [[...base(qn(1)), "--choice=Retry"]]);
  assert.deepEqual((await send(qn(2), { picks: ["A", ["B", "C"]] })).sent, [[...base(qn(2)), "--choice=A", '--choice=["B","C"]']]);
  assert.deepEqual((await send(qn(1), { text: " -v first " })).sent, [[...base(qn(1)), "--text=-v first"]]);
  assert.deepEqual((await send(qn(1), (q) => ({ picks: [q.choices[0][3]] }))).sent, [[...base(qn(1)), "--choice=Retry"]]); // input as a function of the request
  const sparse = []; sparse[1] = "B";
  for (const [q, input, re] of [[qn(2), { text: "x" }, /one question/], [qn(2), { picks: ["A"] }, /each of the 2/], [qn(2), { picks: sparse }, /each of the 2/], [qn(1), { picks: [[]] }, /Pick/], [qn(1), { text: "  " }, /Type/], [perm, {}, /Allow or deny/]]) {
    const x = await send(q, input); assert.match(x.r.refused, re); assert.deepEqual(x.sent, []);
  }
  let e = engineOf([qn(1)], [], (cmd) => (cmd === "muster" ? { code: 1, stdout: " a ", stderr: " b\n" } : bad));
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { done: { text: "a · b", bad: true } });
  e = engineOf([qn(1)], [], (cmd) => (cmd === "muster" ? { code: 0, stdout: "", stderr: "" } : bad));
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { done: { text: "the answer command exited 0", bad: false } });
  e = engineOf([qn(1)], [], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { done: { text: "The answer could not be sent: no", bad: true } }); assert.equal(e.reads(), 1);
});

test("answer: a request that is gone and a pick that is not a choice run nothing", async () => {
  let e = engineOf([qn(1)]);
  assert.deepEqual(await e.L.answer("nope", { picks: ["A"] }, e.o), { refused: "That request is gone: it was answered or it ended." });
  assert.deepEqual(await e.L.answer("q1", { picks: ["Zed"] }, e.o), { refused: "That choice is not one of this request's." });
  assert.deepEqual(await e.L.answer("q1", { picks: [["A", "Zed"]] }, e.o), { refused: "That choice is not one of this request's." });
  assert.deepEqual(e.sent(), []);
  e = engineOf([]); e.f.store.delete("forge.muster."); // no engine on this machine
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { refused: "That request is gone: it was answered or it ended." });
});

test("answer: Merge, Release now, Roll back and Back up and remove ask first, with the words Home shows", async () => {
  const ask = async (q, pick) => { const e = engineOf([q], [c1]); return { ...(await e.L.answer(q.id, { picks: [pick] }, e.o)), sent: e.sent() }; };
  const asks = async (q, pick, text) => { const r = await ask(q, pick); assert.equal(r.confirm.text, text); assert.equal(r.confirm.label, pick); assert.equal(r.confirm.again, false); assert.deepEqual(r.sent, []); };
  const runs = async (q, pick) => { const r = await ask(q, pick); assert.ok(r.done, pick); assert.equal(r.sent.length, 1); };
  await asks(build(), "Merge PR #7", "Merge now, as it stands? Nothing is deployed.");
  await runs(build(), "Send back");
  await runs(build({ actions: ["send-back", "merge", "nothing"] }), "Merge PR #7"); // the action decides, not the label
  await asks(build({ release: { ask: "merge", branch: "main" } }), "Merge PR #7", "Merge now, as it stands? main deploys: the deploy starts.");
  await asks(build({ release: { ask: "merge", branch: "production" } }), "Merge PR #7", "Merge now, as it stands? Nothing is deployed until it is released to production.");
  await asks(build({ checks: "passed" }), "Merge PR #7", "Merge now, as it stands? Nothing is deployed. Checks: passed.");
  const rel = { id: "r1", kind: "question", actions: null, questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "release", branch: "production", changes: [{}, {}, {}] }, checks: "passed" };
  await asks(rel, "Release now", "Release now? This moves production and starts the deploy. It releases 3 changes."); // checks are named for a Merge only
  await runs(rel, "Don't release");
  await asks({ id: "r2", kind: "question", actions: null, questions: [{ text: "Not live." }], choices: [["Roll back", "Fix it", "Leave it"]], release: { ask: "not-live", branch: "production" } }, "Roll back", "Roll back now? What that release carried is reverted, and production moves again.");
  await asks({ id: "k1", kind: "cleanup", run_card: "c1", questions: [{ text: "2 files" }], choices: [["Back up and remove", "Keep it"]] }, "Back up and remove", "Back up and remove? The run is archived, and its workspace is removed after a backup.");
  await runs({ id: "q9", kind: "question", actions: null, questions: [{ text: "?" }], choices: [["Retry", "Skip"]], release: null }, "Retry");
});

test("answer: a yes counts only for the request as it was shown", async () => {
  const pick = { picks: ["Merge PR #7"] }, set = (e, q) => { e.f.store.get("forge.muster.").files.requests = [q]; };
  let e = engineOf([build({ checks: "passed" })], [c1]);
  const first = await e.L.answer("b1", pick, e.o); assert.equal(e.reads(), 0); // no read before the first ask
  assert.equal(first.confirm.token, JSON.stringify(["Merge now, as it stands? Nothing is deployed. Checks: passed.", "Merge PR #7", [{ text: "Merge?" }], [["Merge PR #7", "Send back", "Leave PR open"]], null]));
  set(e, build({ checks: "the check lint did not pass" }));
  const second = await e.L.answer("b1", pick, { ...e.o, confirmed: first.confirm.token });
  assert.equal(e.reads(), 1); // a yes reads the engine first
  assert.deepEqual({ text: second.confirm.text, again: second.confirm.again, label: second.confirm.label }, { text: "Merge now, as it stands? Nothing is deployed. Checks: the check lint did not pass.", again: true, label: "Merge PR #7" });
  assert.deepEqual(e.sent(), []);
  assert.deepEqual(await e.L.answer("b1", pick, { ...e.o, confirmed: second.confirm.token }), { done: { text: "done", bad: false } });
  assert.deepEqual(e.sent(), [["decisions", "answer", "b1", "--choice=Merge PR #7"]]);
  e = engineOf([build()], [c1]);
  const made = await e.L.answer("b1", pick, { ...e.o, confirmed: "1" }); assert.equal(made.confirm.again, true); assert.deepEqual(e.sent(), []); // a made-up token
  const shown = (await e.L.answer("b1", pick, e.o)).confirm.token;
  set(e, build({ kind: "question", actions: null })); // the same pick needs no confirm now
  assert.deepEqual(await e.L.answer("b1", pick, { ...e.o, confirmed: shown }), { refused: "That request changed. Nothing ran. Read it again, then answer." }); assert.deepEqual(e.sent(), []);
  e = engineOf([build()], [c1], undefined, { digest: (s) => "d" + s.length });
  assert.match((await e.L.answer("b1", pick, e.o)).confirm.token, /^d\d+$/); // the adapter's digest makes the token
});

test("reply: the command, its refusals and its printed line", async () => {
  const run = { card: "t_1", reply: true };
  let e = engineOf([], [run]);
  assert.deepEqual(await e.L.reply("t_1", "  go on ", e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(await e.L.reply("t_1", "-x", e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(e.sent(), [["reply", "t_1", "--text=go on"], ["reply", "t_1", "--text=-x"]]);
  assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 60000 }); assert.equal(e.reads(), 2);
  assert.deepEqual(await e.L.reply("t_1", " ", e.o), { refused: "Type a message first." });
  assert.deepEqual(await e.L.reply("t_9", "x", e.o), { refused: "A reply cannot be sent to that run now." });
  e = engineOf([], [{ card: "t_1", reply: false }]);
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { refused: "A reply cannot be sent to that run now." }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [run], (cmd) => (cmd === "muster" ? { code: 1, stdout: "", stderr: "" } : bad));
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { done: { text: "the reply command exited 1", bad: true } });
  e = engineOf([], [run], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { done: { text: "The reply could not be sent: no", bad: true } });
});

test("archive: only a run that archivable allows, then the command and one read of the engine", async () => {
  const stuck = { card: "t_1", state: "ended", blocked: "the session ended" };
  let e = engineOf([], [stuck]);
  assert.deepEqual(await e.L.archive("t_1", e.o), { done: { text: null, bad: false } });
  assert.deepEqual(e.sent(), [["archive", "t_1"]]); assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 30000 }); assert.equal(e.reads(), 1);
  assert.deepEqual(await e.L.archive("t_9", e.o), { refused: "That run cannot be archived now." });
  e = engineOf([{ id: "q1", kind: "question", run_card: "t_1", questions: [], choices: [] }], [stuck]);
  assert.deepEqual(await e.L.archive("t_1", e.o), { refused: "That run cannot be archived now." }); assert.deepEqual(e.sent(), []); // an open request keeps its run
  e = engineOf([{ id: "k1", kind: "cleanup", run_card: "t_1", questions: [], choices: [] }], [stuck]);
  assert.ok((await e.L.archive("t_1", e.o)).done); // a cleanup request is a row of its own: it does not keep the run
  e = engineOf([], [{ card: "t_1", state: "ended", blocked: null }]);
  assert.deepEqual(await e.L.archive("t_1", e.o), { refused: "That run cannot be archived now." });
  e = engineOf([], [stuck], (cmd) => (cmd === "muster" ? { code: 1, stdout: "", stderr: "x\n" } : bad));
  assert.deepEqual(await e.L.archive("t_1", e.o), { done: { text: "Archive failed: x", bad: true } });
  e = engineOf([], [stuck], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.archive("t_1", e.o), { done: { text: "Archive failed: no", bad: true } }); assert.equal(e.reads(), 1);
});

// The human's request of 2026-12-13: a part that stays in a shared file says that it can move out, and when. Do not delete the comment; move it with the code.
test("the engine actions say in load.js when they move to a file of their own", () => {
  assert.match(src("./load.js"), /ponytail: the engine actions \(answer, reply, archive\) live in the loader core/);
  assert.match(src("./load.js"), /candidate for a file of their own\. Move them out when/);
});
```

   Put all seven tests directly above the test `"the agent files and the glossary say how Home is built"` (that is directly after the test `"draftRun"`). `src` is the helper `const src = (f) => readFileSync(new URL(f, import.meta.url), "utf8");` that the file already defines further up, above the test `"load.js holds no Herdr name"`.

2. Run `node --test herdr/mods/forge/load.test.js`: the seven new tests fail (`e.L.answer is not a function`, and the same for `reply` and `archive`).

3. In `herdr/mods/forge/model.js` change `const asks = (requests, run) =>` (line 98) to `export const asks = (requests, run) =>`. Change nothing else in that file.

4. In `herdr/mods/forge/load.js`: add `answerArgv, replyArgv, archiveArgv, archivable, asks, confirmOf, isMerge` to the import from `"./model.js"` on line 3 (`musterCmd` is there already). Above `export function createLoader(A) {` add:

```js
// The line an engine command printed, as Home shows it. what: "answer" or "reply".
const printed = (r, what) => ({ text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the ${what} command exited ${r.code}`, bad: r.code !== 0 });
// Runs one engine command of an answer or a Reply, then reads the engine again: the request or the run it was for may be gone from the next status.
async function engine(core, A, argv, what, timeout, on, call) {
  const [cmd, args] = musterCmd(argv);
  try { return printed(await A.exec(cmd, args, { on, timeout }), what); }
  catch (e) { return { text: `The ${what} could not be sent: ${e?.message ?? e}`, bad: true }; }
  finally { await core.loadMuster(on, call, true); }
}
```

   Inside the object that `createLoader` returns, directly above the line `musterOf(on) { return musterView(A.cache.get(MUSTER + (on ?? ""))); },`, add:

```js
    // --- engine actions (docs/decisions/2026-12-13-home-engine-actions.md) ---
    // ponytail: the engine actions (answer, reply, archive) live in the loader core because it has the runner (A.exec), the read of the engine (loadMuster) and
    // both adapters. They are a candidate for a file of their own. Move them out when one of these comes: an engine action beyond the five of that design
    // (answer, reply, archive, and with its pull request 3 Pause and a row's step), a second kind of token, or state that an action keeps between two calls.
    // Each action does the whole thing: its checks, the command, the printed line, the read of the engine after. Each gives exactly one of
    // { done: { text, bad } } (it ran: the line to show), { confirm: { text, token, label, again } } (ask first, then send token back as confirmed) and
    // { refused: text } (nothing ran). A Home gives the input and draws the result. It runs none of these commands by itself.
    // One answer to a request. input: { allow } | { deny, message? } | { text } | { picks: [label | [labels]] }, or a function that gives it for the request as
    // the engine has it now (web Home reads its form by that request's questions). confirmed: the token of the confirm the person said yes to, or null.
    // A pick must be one of its question's choices. A pick that confirmOf asks about gives confirm first; a yes counts only when the token is that of the
    // request as it is now (the engine is read first: a confirm can be open for long). The token covers the words shown, the pick, the questions, the choices and the release.
    async answer(id, input, { on = null, call, confirmed = null } = {}) {
      if (confirmed !== null) await this.loadMuster(on, call, true);
      const m = this.musterOf(on), q = (m?.requests ?? []).find((x) => x.id === id);
      if (!q) return { refused: "That request is gone: it was answered or it ended." };
      if (typeof input === "function") input = input(q);
      if (input.picks) {
        if (input.picks.some((p, i) => [p ?? []].flat().some((v) => !(q.choices[i] ?? []).includes(v)))) return { refused: "That choice is not one of this request's." };
        const of = (m.runs ?? []).find((r) => r.card === q.run_card) ?? null; // the request's run, for its base branch
        const label = [input.picks[0] ?? []].flat().find((v) => confirmOf(q, q.choices[0].indexOf(v), of)); // confirmOf reads question 0's choices and actions, so only its picks can ask
        const j = label == null ? -1 : q.choices[0].indexOf(label), checks = isMerge(q, j) && q.checks ? ` Checks: ${q.checks}.` : "";
        const text = label == null ? null : confirmOf(q, j, of) + checks;
        const token = (A.digest ?? ((s) => s))(JSON.stringify([text, label ?? null, q.questions, q.choices, q.release ?? null])); // the pick too: a yes for one choice is never a yes for another
        if (confirmed !== null && confirmed !== token && text === null) return { refused: "That request changed. Nothing ran. Read it again, then answer." };
        if (text !== null && confirmed !== token) return { confirm: { text, token, label, again: confirmed !== null } };
      }
      const a = answerArgv(q, input);
      if (a.error) return { refused: a.error };
      return { done: await engine(this, A, a.argv, "answer", 120000, on, call) }; // a Merge runs gh pr merge inside this call
    },
    // One Reply to the agent of a Full access run. The engine's reply key says when a Reply is safe; Home never decides that by itself.
    async reply(card, text, { on = null, call } = {}) {
      const of = (this.musterOf(on)?.runs ?? []).find((r) => r.card === card);
      if (!of || !of.reply) return { refused: "A reply cannot be sent to that run now." };
      const a = replyArgv(of, text);
      if (a.error) return { refused: a.error };
      return { done: await engine(this, A, a.argv, "reply", 60000, on, call) };
    },
    // Archives one run. The surface asks first in its own way (web Home: a confirm page; native Home: a second tap). done.text is null when it worked.
    async archive(card, { on = null, call } = {}) {
      const m = this.musterOf(on), of = (m?.runs ?? []).find((r) => r.card === card);
      if (!of || !archivable(of, asks(m.requests, of))) return { refused: "That run cannot be archived now." };
      const [cmd, args] = musterCmd(archiveArgv(of));
      let done = { text: null, bad: false };
      try { const r = await A.exec(cmd, args, { on, timeout: 30000 }); if (r.code !== 0) done = { text: `Archive failed: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true }; }
      catch (e) { done = { text: `Archive failed: ${e?.message ?? e}`, bad: true }; }
      await this.loadMuster(on, call, true);
      return { done };
    },
```

   The names `of` and `engine` are on purpose: the guard test `"load.js holds no Herdr name"` fails on a bare call of `run(`, `exec(` or `home(` in `load.js`.

5. Run `node --test herdr/mods/forge/load.test.js`: every test passes, the guards `"load.js holds no Herdr name"` and `"load.js imports every model.js name it uses, and only names model.js exports"` too.

6. The new tests cover what four tests of `herdr/mods/forge/model.test.js` call the helpers for directly (design item 8). In that file:
   - delete the whole test whose name starts `answerArgv: the exact`;
   - delete the whole test whose name starts `confirmOf: Merge, Release now and Roll back ask first`;
   - in the test whose name starts `reply: runs reads it, replyArgv builds the command` delete only the three lines that start `assert.deepEqual(replyArgv(`;
   - in the test whose name starts `archivable: only a blocked run with nothing asked` delete only the line `assert.deepEqual(musterCmd(archiveArgv(r("ended"))), ["muster", ["archive", "t_1"]]);`.

   Then, for each of `answerArgv`, `replyArgv`, `archiveArgv`, `confirmOf`, `isMerge` and `musterCmd`, run `rg -n -w <name> herdr/mods/forge/model.test.js` and take the name out of that file's import from `"./model.js"` when the import line is its last use in code. A hit inside the title string of a test is not a use (the title `reply: runs reads it, replyArgv builds the command…` stays as it is). Keep every `export` in `model.js`: `load.js` imports them.

**Verify:** `node --test herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js`

## Task 2
**Web Home sends an answer, a Reply and an archive through the loader core**

**Exists because:** `home/server.js` runs these three commands itself and holds the pick check and the digest. While it does, the rule has two copies, and "`home/` only draws and routes" in `home/AGENTS.md` is not true.

**Model:** sonnet

**Files:** `home/server.js`, `home/adapter.js`, `home/fake.js`, `home/server.test.js`, `home/adapter.test.js`.

**Interfaces it takes:** `core.answer(id, input, { on, call, confirmed })`, `core.reply(card, text, { on, call })` and `core.archive(card, { on, call })` of `herdr/mods/forge/load.js`. Each resolves to exactly one of `{ done: { text, bad } }`, `{ confirm: { text, token, label, again } }` (only `answer`) and `{ refused: text }`. `input` may be a function that takes the request as the engine has it now. It gives the adapter member `digest(text)`, which `core.answer` uses to make the token.

Web Home must act exactly as today: every existing test in `home/*.test.js` passes with no edit (`home/answer.test.js` :177-226 hold the digest and the pick check through the real loader core that `home/fake.js` makes).

**Steps, test first:**

1. In `home/server.test.js` add `import { readFileSync } from "node:fs";` beside the other imports (skip it if the file has it) and this test at the end:

```js
test("web Home runs no engine action by itself: an answer, a Reply and an archive go through the loader core", () => {
  const text = readFileSync(new URL("./server.js", import.meta.url), "utf8");
  assert.doesNotMatch(text, /answerArgv|replyArgv|archiveArgv|musterCmd|confirmOf|isMerge|createHash/);
  for (const re of [/core\.answer\(/, /core\.reply\(/, /core\.archive\(/]) assert.match(text, re);
});
```

   In `home/adapter.test.js` add at the end (`nodeAdapter` must be in its import from `"./adapter.js"`: add it if it is not):

```js
test("digest: sha1 in hex, the token of a confirm page", () => {
  assert.equal(nodeAdapter({ exec: async () => ({ code: 0, stdout: "", stderr: "" }) }).digest("a"), "86f7e437faa5a7fce15d1ddcb9eaeaea377667b8");
});
```

2. Run `node --test home/server.test.js home/adapter.test.js`: the two new tests fail.

3. `home/adapter.js`: add `import { createHash } from "node:crypto";` beside its imports. Above `export function nodeAdapter(` add:

```js
// The token of a confirm page (load.js answer): short enough for a hidden field. It tells a changed request from the one shown; the lock is what stops another sender.
export const digest = (text) => createHash("sha1").update(text).digest("hex");
```

   and add the line `digest,` to the object `nodeAdapter` returns, directly after its `exec,` line.

4. `home/fake.js`: add `import { digest } from "./adapter.js";` and the line `digest,` in the object `A`, directly after `look: async () => {},` and before `...over,`.

5. `home/server.js`: delete the line `import { createHash } from "node:crypto";`. In the import from `"../herdr/mods/forge/model.js"` take out `answerArgv`, `replyArgv`, `confirmOf`, `isMerge`, `musterCmd` and `archiveArgv`; keep `archivable` and every other name. Replace the whole `POST /answer` handler (from `if (method === "POST" && path === "/answer") return act(async () => {` to its closing `}, gone);`) with:

```js
    if (method === "POST" && path === "/answer") return act(async () => {
      const what = form.get("act");
      let input; // the answer as the form gives it for the request of now: the loader core reads the engine first when the tap is a confirmed yes
      const shape = (q) => (input = what === "allow" ? { allow: true } : what === "deny" ? { deny: true, message: form.get("message") ?? "" }
        : form.has("text") ? { text: form.get("text") } : form.has("pick") ? { picks: [form.get("pick")] }
        : { picks: q.questions.map((x, i) => (x.multi ? form.getAll("q" + i) : form.get("q" + i))) });
      const r = await core.answer(form.get("id"), shape, { on: null, call, confirmed: form.get("confirmed") });
      if (r.refused) return gone(r.refused);
      if (r.confirm) {
        // The confirm page sends back the token of what it asked about: a yes counts only for that. A request that changed since is asked again, or runs nothing.
        const named = form.has("pick") ? [["pick", input.picks[0]]] : input.picks.map((p, i) => ["q" + i, p]);
        const fields = { id: form.get("id"), repo: form.get("repo") ?? "", ...place, ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: r.confirm.token };
        return { status: 200, body: confirmPage({ text: r.confirm.again ? `This request changed. Nothing ran yet. ${r.confirm.text}` : r.confirm.text, action: "/answer", fields, label: r.confirm.label, back: home.headers.location }) };
      }
      said = r.done;
      return home;
    }, gone);
```

   Replace the whole `POST /reply` handler with:

```js
    if (method === "POST" && path === "/reply") return act(async () => {
      const r = await core.reply(form.get("card"), form.get("text") ?? "", { on: null, call });
      if (r.refused) return gone(r.refused);
      said = r.done;
      return home;
    }, gone);
```

   In the `POST /archive` handler keep the first three statements as they are (the row lookup with `archivable`, the refusal `if (!row) return gone("That run cannot be archived now.");`, and the confirm page for `form.get("confirmed") !== "1"`) and replace everything after them, down to and including `return home;`, with:

```js
      const r = await core.archive(row.run.card, { on: null, call });
      if (r.refused) return gone(r.refused);
      if (r.done.bad) said = r.done;
      return home;
```

   `call` is the object `createApp` already defines (`const call = { changed() {}, spawn(fn) { … } };`). Keep `reload`: `POST /next` and `POST /pause` use it. If a comment elsewhere in `server.js` still holds one of the names the new test forbids, reword the comment.

6. Run `node --test home/answer.test.js home/reply.test.js home/server.test.js home/track.test.js home/adapter.test.js`: all pass, the old ones with no edit.

**Verify:** `node --test home/answer.test.js home/reply.test.js home/server.test.js home/track.test.js home/adapter.test.js home/start.test.js home/backlog.test.js`

## Task 3
**Native Home sends an answer, a Reply and an archive through the loader core**

**Exists because:** native Home has no pick check and no changed-request check: a Merge tapped after its checks changed runs on words the person did not see. The loader core has both checks; `main.js` must call it and stop running the commands itself.

**Model:** sonnet

**Files:** `herdr/mods/forge/main.js`, `herdr/mods/forge/fake-herdr.js`, `herdr/mods/forge/answer-block.test.js`, `herdr/mods/forge/answer-rail.test.js`, `herdr/mods/forge/answer-line.test.js` (only for the one-tick edit that step 5 allows), `herdr/mods/forge/load.test.js`. `herdr/mods/forge/engine-answer.test.js` is in the Verify command and gets no edit.

**Known and accepted:** `sendAnswer` sets the spinner (`ask.busy`) before it knows whether the loader core asks first. A first tap that only asks does no command and no read, so the spinner is set and cleared within one tick. The human's look at native Home before the merge checks that no "Sending…" shows on that tap; if it shows, that is a fault to report, not to hide.

**Interfaces it takes:** `core.answer(id, input, { on, call, confirmed })`, `core.reply(card, text, { on, call })` and `core.archive(card, { on, call })` of `herdr/mods/forge/load.js` (`this.core` in `main.js` is the loader core; `callOf(cx)`, defined near the top of `main.js`, makes the call object). Each resolves to exactly one of `{ done: { text, bad } }` (`text` is null for an archive that worked), `{ confirm: { text, token, label, again } }` (only `answer`) and `{ refused: text }`. `herdrAdapter` gets no `digest`: the token is a text, kept in the view.

**Steps, test first:**

1. `herdr/mods/forge/fake-herdr.js`: the tests must run the real engine actions. After the line that imports `./main.js` and `./model.js` add `const { createLoader } = await import("./load.js");`. Above `export function view(` add:

```js
// The loader core's real engine actions (answer, reply, archive) over herdr.exec. status(): what the engine says now, as muster status --json gives it.
export function actions(status) {
  const L = createLoader({ exec: (...a) => herdr.exec(...a), cache: { get: () => undefined, set() {} } });
  return Object.assign(L, { loadMuster: async () => true, musterOf: () => { const st = M.runs({ api: 3, blocked: [], ...status() }, "files"); if (!st.ok) throw new Error(st.error); return st; } });
}
```

   In `home(status)` replace `h.core = { loaded: true, repos: [], force: false, loadMuster: async () => {}, knownRepos: () => [], homeLanes: () => {` with `h.core = Object.assign(actions(() => box.status), { loaded: true, repos: [], force: false, knownRepos: () => [], homeLanes: () => {`, and close that call with `} });` where the object literal closed with `} };`. In `herdr/mods/forge/answer-rail.test.js` add `actions` to the import from `"./fake-herdr.js"` and, in `rail`, replace `core: { loadMuster: async () => {} }` with `core: actions(() => ({ runs: [runRow("t_1")], requests: tr.requests }))`.

2. `herdr/mods/forge/answer-block.test.js`: in the test whose name starts `a cleanup request is a row of its own` the choice tap now asks through the loader core, which answers one tick later. Directly after the line `find(v.h.requestBlock(v.q("k1"), null), "rq-k1-0-0").click({}, cx);` add the line `await new Promise((r) => setTimeout(r, 0));`. Then add these tests at the end of the file:

```js
const tick = () => new Promise((r) => setTimeout(r, 0));
const mergeReq = (result) => ({ id: "b1", kind: "build", run_card: "t_1", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], checks: { head: "abc", result, at: 1 }, release: null });

test("a Merge on a request that changed runs nothing and asks again, with the checks of now (design 2026-12-13)", async () => {
  const v = home({ runs: [runRow("t_1", { base: "main" })], requests: [mergeReq("passed")] }); v.draw(); v.open("t_1"); v.draw();
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-0-0").click({}, cx); await tick();
  assert.equal(v.h.ask.confirm, "b1"); assert.ok(v.draw().includes("Merge now, as it stands? Nothing is deployed. Checks: passed.")); assert.deepEqual(seen, []);
  v.box.status = { runs: [runRow("t_1", { base: "main" })], requests: [mergeReq("the check lint did not pass")] }; v.draw();
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-merge").click({}, cx); await tick();
  const d = v.draw();
  assert.deepEqual(seen, []); assert.ok(d.includes("Merge now, as it stands? Nothing is deployed. Checks: the check lint did not pass.")); assert.ok(d.includes("This request changed. Nothing ran yet."));
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-merge").click({}, cx); await tick();
  assert.deepEqual(seen, [["decisions", "answer", "b1", "--choice=Merge"]]); assert.equal(v.h.ask.confirm, null);
});

test("a pick that is not one of the request's choices runs nothing and says so", async () => {
  const v = opened("q1"), seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  await v.h.sendAnswer(v.q("q1"), null, { picks: ["Zed"] }, cx);
  assert.deepEqual(seen, []); assert.deepEqual(v.h.ask.said, { id: "q1", card: "t_1", text: "That choice is not one of this request's.", bad: true });
});

test("Archive: the second tap runs it through the loader core, and a refusal shows in Home's warnings", async () => {
  const v = home({ runs: [runRow("t_1", { state: "ended" })], blocked: [{ card: "t_1", reason: "the session ended" }], requests: [] }); v.draw(); // model.js runs() reads a run's blocked reason from the status's blocked list
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: "", stderr: "" }; };
  await v.h.archive({ card: "t_1" }, null, cx); assert.deepEqual(seen, []); // the first tap arms
  await v.h.archive({ card: "t_1" }, null, cx); assert.deepEqual(seen, [["archive", "t_1"]]); assert.equal(v.h.archiveErr, null);
  v.box.status = { runs: [runRow("t_1", { state: "working" })], requests: [] };
  await v.h.archive({ card: "t_1" }, null, cx); await v.h.archive({ card: "t_1" }, null, cx);
  assert.equal(v.h.archiveErr, "That run cannot be archived now."); assert.equal(seen.length, 1);
});
```

   In `herdr/mods/forge/load.test.js`, in the test `"main.js keeps no copy of the loader's base"`, add directly after its last `for (const re of [` line:

```js
  for (const re of [/answerArgv\(/, /replyArgv\(/, /archiveArgv\(/, /musterCmd\(/, /confirmOf\(/]) assert.doesNotMatch(text, re); // the engine actions are the loader core's
  for (const re of [/this\.core\.answer\(/, /this\.core\.reply\(/, /this\.core\.archive\(/]) assert.match(text, re);
```

3. Run `node --test herdr/mods/forge/answer-block.test.js herdr/mods/forge/load.test.js`: the three new tests and that guard fail.

4. `herdr/mods/forge/main.js`:
   - In `initAsk()` and in the `Object.assign` of `closeAsk()` replace `confirmJ: null` with `asked: null`. `ask.confirm` stays the id of the request whose confirm is drawn; `ask.asked` is what the loader core asked: `{ text, token, label, again }`.
   - Replace the whole method `sendReply` (keep the comment above it) with:

```js
  async sendReply(run, on, text, cx) {
    const field = this.ask.notes.reply, say = (t, bad) => { this.ask.said = { id: null, card: run.card, text: t, bad }; };
    this.ask.busy = run.card; cx.notify();
    try {
      const r = await this.core.reply(run.card, text, { on, call: callOf(cx) });
      if (r.refused) say(r.refused, true);
      else { say(r.done.text, r.done.bad); if (!r.done.bad && field && this.ask.notes.reply === field) field.set_value(""); } // another run's Reply field may be open by now
    } catch (e) { say(`The reply could not be sent: ${e?.message ?? e}`, true); }
    finally { this.keysBack(run.card); if (this.ask.busy === run.card) this.ask.busy = null; cx.notify(); } // the busy spinner replaces the focused field without a blur: give the keys back
  }
```

   - Replace the whole method `sendAnswer` (keep the comment above it) with:

```js
  // confirmed: the token of the confirm the person said yes to (ask.asked.token), or null for a first tap.
  async sendAnswer(q, on, input, cx, confirmed = null) {
    const say = (text, bad) => { this.ask.said = { id: q.id, card: q.run_card, text, bad }; };
    this.ask.busy = q.id; cx.notify();
    try {
      const r = await this.core.answer(q.id, input, { on, call: callOf(cx), confirmed });
      if (r.confirm) { this.ask.confirm = q.id; this.ask.asked = r.confirm; return; } // ask first, or ask again: the request changed since the confirm was drawn
      this.ask.confirm = null; this.ask.asked = null;
      if (r.refused) say(r.refused, true); else say(r.done.text, r.done.bad);
    } catch (e) { this.ask.confirm = null; this.ask.asked = null; say(`The answer could not be sent: ${e?.message ?? e}`, true); } // never draw an old token again
    finally { this.keysBack(q.id); if (this.ask.busy === q.id) this.ask.busy = null; cx.notify(); } // the focused note field may vanish with the answered request without a blur: give the keys back
  }
```

   - In `archive(run, on, cx)` keep the first two statements (the arm check that returns, and `this.armed = null; this.archiveErr = null; cx.notify();`) and replace the rest of the body with:

```js
    try { const r = await this.core.archive(run.card, { on, call: callOf(cx) }); this.archiveErr = r.refused ?? (r.done.bad ? r.done.text : null); }
    catch (e) { this.archiveErr = `Archive failed: ${e?.message ?? e}`; }
    cx.notify();
```

   - In `requestBlock`: change the signature `requestBlock(q, on, run = null) {` to `requestBlock(q, on) {` and take the third argument out of its two callers (`this.requestBlock(q, r.on, r.run)` becomes `this.requestBlock(q, r.on)`; `this.requestBlock(q, this.on, tr.run)` becomes `this.requestBlock(q, this.on)`): the loader core finds the request's run. Replace the line that starts `if (single) { if (confirmOf(q, j, run)) {` with `if (single) { cx.spawn((cx) => this.sendAnswer(q, on, { picks: [label] }, cx)); return; } // the loader core says when to ask first`. Replace the block that starts `if (single && this.ask.confirm === q.id) {` and ends directly before `} else if (!single)` with:

```js
    if (single && this.ask.confirm === q.id) {
      const a = this.ask.asked;
      box.child(h_flex().gap(6).items_center().flex_wrap().text_size(TEXT.sm)
        .child(div().child(a.text))
        .when(a.again, (e) => e.child(div().child("This request changed. Nothing ran yet.")))
        .child(Button(id("merge"), { label: a.label, size: "sm", variant: "destructive", onClick: (_e, cx) => { cx.stop_propagation(); cx.spawn((cx) => this.sendAnswer(q, on, { picks: [a.label] }, cx, a.token)); } }))
        .child(Button(id("cancel"), { label: "Cancel", size: "sm", variant: "ghost", onClick: (_e, cx) => { cx.stop_propagation(); this.ask.confirm = null; this.ask.asked = null; cx.notify(); } })));
```

     The `} else if (!single) …` line that follows stays as it is and closes this block.
   - Run `rg -n -w -e confirmJ -e answerArgv -e replyArgv -e archiveArgv -e musterCmd -e confirmOf herdr/mods/forge/main.js`: the only hits left must be names on the import line from `"./model.js"`. Take those names out of that import. `archivable` stays imported (`homeView` uses it).

5. Run `node --test herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-rail.test.js herdr/mods/forge/load.test.js`: all pass. An existing test in these files that fails only because a line now shows one tick later may get one `await new Promise((r) => setTimeout(r, 0));` before the failing assertion; name each such test in your report. Any other failure of an existing assertion: stop and report.

**Verify:** `node --test herdr/mods/forge/answer-block.test.js herdr/mods/forge/answer-line.test.js herdr/mods/forge/answer-rail.test.js herdr/mods/forge/engine-answer.test.js herdr/mods/forge/load.test.js`

## Task 4
**The word Action, and the agent files say where the three actions live**

**Exists because:** `herdr/mods/forge/AGENTS.md` and `home/AGENTS.md` still say that each Home runs `muster reply` and makes the digest itself, so the next agent would put a fourth action back in a surface. The design's word for a row's tap is not in `GLOSSARY.md`.

**Model:** sonnet

**Files:** `GLOSSARY.md`, `herdr/mods/forge/AGENTS.md`, `home/AGENTS.md`, `herdr/mods/forge/load.test.js`.

**Steps, test first:**

1. In `herdr/mods/forge/load.test.js`, in the test `"the agent files and the glossary say how Home is built"`, add directly before its closing `});`:

```js
  assert.match(rd("../../../GLOSSARY.md"), /^\*\*Action\*\*:$/m);
  assert.match(mod, /prepares a start and runs the engine actions/);
  assert.match(rd("../../../home/AGENTS.md"), /The loader core's .answer. makes that digest/);
```

   Run `node --test herdr/mods/forge/load.test.js`: that test fails.

2. `GLOSSARY.md`: under `### What a person sees`, after the entry **Wait** (its last line is `_Avoid_: wait card`) and one blank line, add these two lines, then one blank line:

```
**Action**:
What a tap on a row of Home does: an answer, a Reply, an archive, a Pause or the start of an agent.
```

3. `herdr/mods/forge/AGENTS.md`. Replace the text

   > `load.js` is the loader core: it finds repositories, runs the refresh, holds every loading rule and prepares a start, and it imports nothing but `model.js`.

   with

   > `load.js` is the loader core: it finds repositories, runs the refresh, holds every loading rule, prepares a start and runs the engine actions, and it imports nothing but `model.js`. The engine actions are `answer`, `reply` and `archive` (design `docs/decisions/2026-12-13-home-engine-actions.md`): each does its checks, runs the `muster` command, makes the printed line and reads the engine again, and gives back done, confirm or refused. Neither Home runs those commands by itself or decides when an answer asks first: `main.js` and `home/server.js` give the input and draw the result. A comment at their head in `load.js` says when they move to a file of their own.

   Replace the text

   > which runs `muster reply <card> --text=<text>` (`replyArgv` in `model.js`)

   with

   > which the loader core's `reply` runs as `muster reply <card> --text=<text>` (`replyArgv` in `model.js`)

4. `home/AGENTS.md`. Replace the text

   > the server finds the run again in its own data and runs `muster reply`

   with

   > the loader core's `reply` finds the run again in its own data and runs `muster reply`

   Replace the text

   > A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs.

   with

   > A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs. The loader core's `answer` makes that digest with the adapter's `digest` (sha1, `adapter.js`) and compares it; the server only draws the confirm page. An answer, a Reply and an archive all run in the loader core (`answer`, `reply` and `archive` in `load.js`).

   Each old text of steps 3 and 4 is in its file exactly once, on one line, without the `>` mark. If one is not there word for word, stop and report.

5. Run `bash hooks/glossary.test.sh`: its last line is `glossary.test.sh: OK`.

**Verify:** `node --test herdr/mods/forge/load.test.js`

## Not in this plan

- Pull request 2 (`model.js` names each row's action, with its walk) and pull request 3 (Pause and a row's step through the loader core) of the design. Each gets its own plan.
- The `ponytail:` comment for the row's action in `model.js` (design item 9): pull request 2 adds it with the function. This plan adds the one in `load.js` (task 1, step 4).
