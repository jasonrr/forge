# Web Home redesign, stage 2: feedback on a tap

**Goal:** a tap in web Home shows at once what it does, then the step its work is at, and a slow start no longer refuses an answer on another row.

**Design:** `docs/decisions/2026-12-22-home-redesign.md`

**Branch:** `feat/home-redesign-2`

**Verify the whole feature:** `node --test home/*.test.js && node home/layout-check.mjs && bash hooks/glossary.test.sh`

This plan is stage 2 of the design (its item 6, Feedback). It changes only files under `home/`. Every code block below was run once in a scratch copy of this branch, in task order: each task's Verify fails with only its tests in place and passes after its code, and all of `node --test home/*.test.js` and `node home/layout-check.mjs --require` pass at the end.

Followed, by heading in `docs/learnings.md`:

- "home-engine-actions": a busy mark with one value was taken from another request that still ran. So this plan lists each single-value state that two taps can now touch, and tests two at once. On the server: `said` (Task 1), `busy` (Task 2, now only for `act`), `releasing` (still behind `act`), `core.force` (set only by `/refresh` and `/doc`, both still behind `act`), and the engine's cached status (two reads at once: the last one to end wins, as with the 5 s read today). In the app: `state.confirm` (Task 2), `running` and `starting` (each compares before it clears), and the pressed button (Task 5, one record for each tap id).
- "home-engine-actions-3": a read in front of a start invites a second tap, so the plan names what holds it: `act` for whatever opens an agent, `guard` for one request, run or row, and on the page the form's own buttons, off until the answer.
- "web-home-client-app-3": on a page that shows its result itself, the same form sent twice gets the first one's result. That is the release page, and its `releasing` slot stays as it is. In the app a tap's result goes to the page that sent it, so a second page's tap on the same request is told that the first still runs.
- "web-home-client-app-6": a POST has three outcomes (it ran, it was refused, nobody knows). `unanswered` and `afterPost` stay as they are, and the pressed button is restored before them for all three. A closed `EventSource` already has its own retry in `main.js`; the `progress` listener is added in `follow`, so each new stream has it.
- "web-home-busy-redirect": a refused Start keeps every value the form sent. The tap id is added to the body only when it is sent, so it is never one of those values.

Also followed: `docs/decisions/2026-12-06-web-home.md` (the lock), and the rules in `home/AGENTS.md`.

## Task 1
**The message of a tap belongs to that tap**

**Exists because:** the routes put their message in one variable, `said`, and `asJson` takes whatever is in it. With two POSTs on their way at once, one answer carries the other's toast, or a failure is answered as `ok: true`.

**Model:** sonnet

**Files:** `home/server.js`, `home/server.test.js`, `home/AGENTS.md`.

**Interfaces:** takes nothing. Gives, inside `createApp` in `home/server.js`: `tap`, an `AsyncLocalStorage` whose store is `{ said }` while a POST with `accept: application/json` runs (no store for any other request, nor on the release origin); `tell(value)`, which sets the message; `told()`, which reads it. No code outside those two functions and the declaration touches `said`. Gives the tests, at the top of `home/server.test.js`: `POSTJ(path, form)` (a JSON POST), `toastText(answer)` and `until(fn)` (waits at most about 2 s).

**Steps, test first:**

The `diff` blocks of this task are exact and complete: a `-` line is the existing line, a `+` line its replacement. Their line numbers fit the file as it is when this task starts. Save a block to a file outside the repository and run `git apply --unidiff-zero <file>`, or make the same edits by hand. A block that does not apply means the file is not what this plan was written for: stop and report it.

1. Add the helpers and the three tests to `home/server.test.js`:

```diff
--- a/home/server.test.js
+++ b/home/server.test.js
@@ -18,0 +19,4 @@
+const JSON_HEAD = { headers: { accept: "application/json" } };
+const until = async (what) => { for (let i = 0; i < 2000 && !what(); i++) await new Promise((r) => setTimeout(r, 1)); assert.ok(what(), "it did not begin: " + what); }; // bounded: a tap that is refused must fail the test, not hang it
+const POSTJ = (path, form) => rq({ method: "POST", path, form: new URLSearchParams(form), ...JSON_HEAD });
+const toastText = (r) => { const { toast } = JSON.parse(r.body); return toast ? toast.title + " " + toast.text : null; };
@@ -283,0 +288,33 @@
+// A POST with the JSON header keeps its message to itself: two on their way at once never take each other's toast.
+test("two JSON POSTs at once each get their own toast, and leave no line for the next page", async () => {
+  const f = fakeCore(); seed(f);
+  const app = mk(f);
+  const [reply, retry] = await Promise.all([app(POSTJ("/reply", "card=c1&text=hi")), app(POSTJ("/retry", "card=no"))]);
+  assert.match(toastText(reply), /The Reply form changed/);
+  assert.match(toastText(retry), /That launch cannot be tried again now/);
+  assert.deepEqual((await homeOf(app)).toasts, []);
+});
+
+test("a JSON POST that failed early keeps its message while another POST answers", async () => {
+  let go; const held = new Promise((r) => { go = r; });
+  const f = fakeCore({ folders: async () => { throw new Error("boom"); } }); seed(f);
+  let waits = false;
+  f.core.trackDetail = async () => { waits = true; await held; };
+  const app = mk(f);
+  const slow = app(POSTJ("/refresh", "repo=/r/forge&track=/w/feat-x&tab=design")); // its read fails at once, then it waits for the open tab's own read
+  await until(() => waits);
+  assert.match(toastText(await app(POSTJ("/retry", "card=no"))), /That launch cannot be tried again now/);
+  go();
+  const r = await slow;
+  assert.equal(JSON.parse(r.body).ok, false);
+  assert.match(toastText(r), /Refresh failed: boom/);
+});
+
+test("a POST without the JSON header leaves its line for the next page, also while a JSON POST answers", async () => {
+  const f = fakeCore(); seed(f);
+  const app = mk(f);
+  assert.equal((await app(rq({ method: "POST", path: "/retry", form: new URLSearchParams("card=no&repo=/r/forge") }))).status, 303);
+  assert.match(toastText(await app(POSTJ("/reply", "card=c1&text=hi"))), /The Reply form changed/);
+  assert.match((await homeOf(app)).toasts.map((t) => t.text).join(), /That launch cannot be tried again now/);
+});
+
```

2. Run `node --test home/server.test.js`: the three new tests fail (the first with a toast that is null).

3. Change `home/server.js`. A POST with the JSON header runs inside `tap.run`; every place that set or read `said` now goes through `tell` and `told`. A POST without that header has no store and keeps the one-time line and its 303. In `refresh`, a read that fails tells the request that started it; one that joined it reads again itself.

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -1,0 +2 @@
+import { AsyncLocalStorage } from "node:async_hooks";
@@ -118,0 +120,4 @@
+  // The message of a tap belongs to that tap. A POST that asked for JSON runs with a store of its own, so two at once never take each other's message; any other request uses `said`, the one-time line that the next page shows.
+  const tap = new AsyncLocalStorage(); // { said }
+  const told = () => (tap.getStore() ?? { said }).said;
+  const tell = (v) => { const own = tap.getStore(); if (own) own.said = v; else said = v; };
@@ -135 +140 @@
-    pending = core.refreshHome(call, () => here).catch((e) => { said = { text: `Refresh failed: ${e?.message ?? e}`, bad: true }; });
+    pending = core.refreshHome(call, () => here).catch((e) => tell({ text: `Refresh failed: ${e?.message ?? e}`, bad: true }));
@@ -204,2 +209,2 @@
-    const toasts = [toastOf(quiet ? null : said)].filter(Boolean);
-    if (!quiet) said = null;
+    const toasts = [toastOf(quiet ? null : told())].filter(Boolean);
+    if (!quiet) tell(null);
@@ -229,2 +234,2 @@
-    const view = { ...core.homeLanes(here), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), said: (quiet ? null : said) ?? lost, links, codeChanged: changedCode() }; // a line that waits says more: what the tap that ended the track did
-    if (!quiet) said = null;
+    const view = { ...core.homeLanes(here), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), said: (quiet ? null : told()) ?? lost, links, codeChanged: changedCode() }; // a line that waits says more: what the tap that ended the track did
+    if (!quiet) tell(null);
@@ -374,3 +379,3 @@
-  // was: the message that waited before this tap. A tap that said nothing of its own worked, and that older message stays for the next page.
-  const asJson = (req, r, was) => {
-    if (req.release || req.method !== "POST" || !wantsJson(req) || r.headers?.["content-type"] === JSON_HEAD["content-type"]) return r;
+  // It runs inside the tap's own store: a tap that said nothing of its own worked, and an older message that waits in `said` stays for the next page.
+  const asJson = (r) => {
+    if (r.headers?.["content-type"] === JSON_HEAD["content-type"]) return r;
@@ -379,2 +384 @@
-    const own = said !== was, toast = own ? toastOf(said) : null, ok = !own || !said?.bad;
-    if (own) said = null;
+    const toast = toastOf(told()), ok = !told()?.bad;
@@ -383 +387 @@
-  return async (req) => { const was = said; return asJson(req, await route(req), was); };
+  return (req) => (req.method === "POST" && !req.release && wantsJson(req) ? tap.run({ said: null }, async () => asJson(await route(req))) : route(req));
@@ -392 +396 @@
-    const gone = (text) => { said = { text, bad: true }; return home; };
+    const gone = (text) => { tell({ text, bad: true }); return home; };
@@ -568 +572 @@
-        : text ? (said = { text, bad: true }, status === 200 ? back : { status, headers: { "content-type": "text/plain; charset=utf-8" }, body: text }) : back);
+        : text ? (tell({ text, bad: true }), status === 200 ? back : { status, headers: { "content-type": "text/plain; charset=utf-8" }, body: text }) : back);
@@ -618,2 +622,2 @@
-      if (r.done.bad) said = { text: r.done.text, bad: true };
-      else { tapped(tapKey(row), "pause", r.done.opened); said = startedText(r.done.folder); } // the key of the row's next step: for a minute, Pause and the step stop each other
+      if (r.done.bad) tell({ text: r.done.text, bad: true });
+      else { tapped(tapKey(row), "pause", r.done.opened); tell(startedText(r.done.folder)); } // the key of the row's next step: for a minute, Pause and the step stop each other
@@ -635 +639 @@
-      said = { text: r.done.text, bad: r.done.bad };
+      tell({ text: r.done.text, bad: r.done.bad });
@@ -661 +665 @@
-      said = r.done;
+      tell(r.done);
@@ -670 +674 @@
-      said = r.done;
+      tell(r.done);
@@ -678 +682 @@
-      said = r.done;
+      tell(r.done);
@@ -687 +691 @@
-      if (r.done.bad) said = r.done;
+      if (r.done.bad) tell(r.done);
@@ -696 +700 @@
-      said = r.done;
+      tell(r.done);
@@ -706 +710 @@
-      if (r.done.bad) said = r.done;
+      if (r.done.bad) tell(r.done);
@@ -717 +721 @@
-      try { const r = await core.retry(row.run.card, { on: null, call }); if (r.refused) return gone(r.refused); said = r.done; return home; }
+      try { const r = await core.retry(row.run.card, { on: null, call }); if (r.refused) return gone(r.refused); tell(r.done); return home; }
@@ -742 +746 @@
-      if (r.done.bad) { said = { text: r.done.text, bad: true }; return home; }
+      if (r.done.bad) { tell({ text: r.done.text, bad: true }); return home; }
@@ -745 +749 @@
-      said = startedText(r.done.folder); // after the read: a read that failed says so in `said`, and the agent did start
+      tell(startedText(r.done.folder)); // after the read: a read that failed says so in the same place, and the agent did start
@@ -750 +754 @@
-      said = { text, bad: true };
+      tell({ text, bad: true });
@@ -777 +781 @@
-          said = { text, bad: false }; // after the read: a read that failed says so in `said`, and the agent did start
+          tell({ text, bad: false }); // after the read: a read that failed says so in the same place, and the agent did start
```

4. Run `grep -n "said = " home/server.js`: only the declaration line and the line of `tell` are left.

5. In `home/AGENTS.md`:

Replace this text (it occurs once):

```text
The server keeps no page state between taps. So each form sends
```

with:

```text
The message of a tap belongs to that tap. A POST with `accept: application/json` runs inside a store of its own (`AsyncLocalStorage`, `tap` in `server.js`), and its toast goes out with its own answer, so two on their way at once never take each other's. Every place that sets or reads a message goes through `tell` and `told`, never the variable `said`: they use the store when there is one, and `said`, the one-time line that the next page shows, for a POST without that header.

The server keeps no page state between taps. So each form sends
```

**Verify:** `node --test home/server.test.js home/api.test.js home/answer.test.js`

## Task 2
**A slow start no longer refuses an answer**

**Exists because:** one `busy` flag refuses every tap while any action runs, so a Start work that takes a minute blocks a permission answer on another row. Taking the flag away with nothing in its place would let a double tap answer twice.

**Model:** sonnet

**Files:** `home/server.js`, `home/app/logic.js`, `home/app/main.js`, `home/server.test.js`, `home/api.test.js`, `home/answer.test.js`, `home/app.test.js`, `home/AGENTS.md`.

**Interfaces:** takes from the code as it is: `tell`/`told` in `createApp` (each JSON POST has its own message, so two can run at once), and in `home/server.test.js` the helpers `POSTJ(path, form)`, `toastText(answer)` and `until(fn)`. Gives: `guard(path, id, fn, refuse)` in `createApp`, beside `act(fn, refuse)`, and the table `STILL` (route to the words of a refused second tap). `act` still holds `/start`, `/next`, `/pause`, `/doc`, `/refresh` and the release origin's `/answer`, which takes the `guard` key of `/answer` and its id inside `act`. `guard` holds `/answer` (by `id`), `/reply`, `/approve`, `/archive`, `/stop`, `/activated` (by `card`) and `/focus` (by `key`). Gives the app `confirmWaits(result, open, own)` in `logic.js`. The pattern followed is the `retrying` set of `/retry` and the `sending` set of `/chat/send`, which stay as they are.

**Steps, test first:**

The `diff` blocks of this task are exact and complete: a `-` line is the existing line, a `+` line its replacement. Their line numbers fit the file as it is when this task starts. Save a block to a file outside the repository and run `git apply --unidiff-zero <file>`, or make the same edits by hand. A block that does not apply means the file is not what this plan was written for: stop and report it.

1. In `home/server.test.js`, two tests held the lock with an answer. They now hold it with a start (`slowStart`), and two new tests follow them:

```diff
--- a/home/server.test.js
+++ b/home/server.test.js
@@ -260,7 +260,13 @@
-// #351: /refresh runs inside act, as the other POSTs do: a tap during another action refreshes nothing and leaves core.force alone.
-test("POST /refresh waits its turn behind another action", async () => {
-  let release; const held = new Promise((r) => { release = r; });
-  const f = fakeCore({}, async (cmd) => { if (cmd === "muster") { await held; return { code: 0 }; } return {}; }); seed(f);
-  const app = mk(f);
-  const first = app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Send back") }));
-  while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
+// A Start work whose agent takes its time to open: it holds the act until go().
+const slowStart = async (run = () => ({}), over = {}) => {
+  let go, opening = false; const held = new Promise((r) => { go = r; });
+  const f = fakeCore({ openAgent: async (o) => { opening = true; await held; return { folder: o.folder }; }, ...over },
+    async (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : run(cmd, args))); seed(f);
+  const app = mk(f), first = app(POSTJ("/start", "repo=/r/forge&from=scratch&title=Fix the thing&way=full-access&mode=auto&agent=claude"));
+  await until(() => opening);
+  return { f, app, first, go };
+};
+
+// #351: /refresh runs inside act, as the other POSTs that work on a checkout do: a tap during a start refreshes nothing and leaves core.force alone.
+test("POST /refresh waits its turn behind a start", async () => {
+  const { f, app, first, go } = await slowStart();
@@ -272 +278 @@
-  release(); await first;
+  go(); await first;
@@ -275 +281 @@
-// #368: a tap refused as busy goes back to the page it came from, repo filter and all. #423: for Start that is its form, with what it sent.
+// #368: a refused tap goes back to the page it came from, repo filter and all. #423: for Start that is its form, with what it sent.
@@ -277,5 +283 @@
-  let release; const held = new Promise((r) => { release = r; });
-  const f = fakeCore({}, async (cmd) => { if (cmd === "muster") { await held; return { code: 0 }; } return {}; }); seed(f);
-  const app = mk(f);
-  const first = app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Send back") }));
-  while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
+  const { app, first, go } = await slowStart();
@@ -283 +285 @@
-  for (const path of ["/refresh", "/next", "/answer", "/reply", "/approve", "/archive", "/activated", "/stop", "/pause"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
+  for (const path of ["/refresh", "/next", "/answer", "/reply", "/approve", "/archive", "/activated", "/stop", "/focus", "/pause"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
@@ -285 +287,19 @@
-  release(); await first;
+  go(); await first;
+});
+
+test("while a start runs, an answer runs at once with its own toast; a second answer to the same request is refused, and one to another request runs", async () => {
+  let answered; const gate = new Promise((r) => { answered = r; });
+  const { f, app, first, go } = await slowStart(async (cmd, args) => { if (cmd !== "muster") return {}; if (args[2] === "rq1") await gate; return { code: 0, stdout: "ok " + args[2] }; });
+  const files = f.store.get("forge.muster.").files;
+  files.requests.push({ ...files.requests[0], id: "rq2" });
+  const answers = () => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args[2]);
+  const one = app(POSTJ("/answer", "id=rq1&pick=Send back"));
+  await until(() => answers().length);
+  assert.match(toastText(await app(POSTJ("/answer", "id=rq1&pick=Send back"))), /This answer is still running\. Wait, then look again\./);
+  assert.match(toastText(await app(POSTJ("/answer", "id=rq2&pick=Send back"))), /^Answered: Send back · ok rq2/);
+  assert.deepEqual(answers(), ["rq1", "rq2"]);
+  answered();
+  assert.match(toastText(await one), /^Answered: Send back · ok rq1/);
+  assert.match(toastText(await app(POSTJ("/answer", "id=rq1&pick=Send back"))), /^Answered/); // its place is free again
+  go();
+  assert.match(toastText(await first), /^Agent started in /);
@@ -287,0 +308,19 @@
+test("each route that tells the engine something has its own words for a second tap, held by the id its form posts", async () => {
+  const f = fakeCore(); seed(f);
+  let go; const held = new Promise((r) => { go = r; });
+  for (const name of ["reply", "approve", "archive", "stop", "activated"]) f.core[name] = async () => { await held; return { refused: "first" }; };
+  f.A.look = () => held;
+  const files = f.store.get("forge.muster.").files;
+  Object.assign(files.runs[1], { kind: "sandboxed", canStop: true });
+  files.problems = [{ backend: "files", card: "t_m:activation", kind: "needs_input", text: "Merged.", title: "Make it live", at: 0, run: "t_m" }];
+  const app = mk(f), taps = [["/reply", "card=c1&expectAsk="], ["/approve", "card=c1"], ["/archive", "card=c2"], ["/stop", "card=c2"], ["/activated", "card=t_m:activation"], ["/focus", "key=t::/w/feat-x"]];
+  const firsts = taps.map(([path, form]) => app(POSTJ(path, form))), seen = new Set();
+  for (const [path, form] of taps) {
+    const text = toastText(await app(POSTJ(path, form)));
+    assert.match(text, /still being .* Wait, then look again\./, path);
+    seen.add(text);
+  }
+  assert.equal(seen.size, taps.length);
+  go();
+  for (const r of await Promise.all(firsts)) assert.doesNotMatch(toastText(r), /still being/);
+});
@@ -288,0 +328 @@
+
```

2. In `home/api.test.js` and `home/answer.test.js`, one test each held the lock with an answer. They hold it with a row's step now, and `home/answer.test.js` gets one test for the request that both origins can answer:

```diff
--- a/home/api.test.js
+++ b/home/api.test.js
@@ -211,5 +211,5 @@
-test("a second action while one runs is refused as JSON", async () => {
-  let release; const gate = new Promise((r) => { release = r; });
-  const { f, app } = setup({ run: async (cmd) => { if (cmd !== "muster") return {}; await gate; return { code: 0, stdout: "ok" }; } });
-  const first = send(app, "/answer", "id=rq1&pick=Send+back");
-  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
+test("a second start while one runs, and a second answer to one request, are refused as JSON", async () => {
+  let release, opening = false; const gate = new Promise((r) => { release = r; });
+  const { f, app } = setup({ over: { openAgent: async (o) => { opening = true; await gate; return { folder: o.folder }; } }, run: async (cmd) => { if (cmd !== "muster") return {}; await gate; return { code: 0, stdout: "ok" }; } });
+  const start = send(app, "/next", "key=t::/w/feat-x&repo=/r/forge&branch=feat/x&step=Start"), first = send(app, "/answer", "id=rq1&pick=Send+back");
+  for (let i = 0; i < 2000 && (!musters(f).length || !opening); i++) await new Promise((r) => setTimeout(r, 1));
@@ -217 +217,3 @@
-  assert.equal(no.ok, false); assert.match(no.toast.text, /Another action is running/);
+  assert.equal(no.ok, false); assert.match(no.toast.text, /This answer is still running/);
+  const busy = await send(app, "/refresh", "repo=/r/forge");
+  assert.equal(busy.ok, false); assert.match(busy.toast.text, /Another action is running/);
@@ -220,0 +223 @@
+  assert.equal((await start).ok, true);
```

```diff
--- a/home/answer.test.js
+++ b/home/answer.test.js
@@ -278,2 +278,2 @@
-test("a release answer that comes while another action runs is refused on the release page", async () => {
-  let open;
+test("a release answer that comes while a start runs is refused on the release page", async () => {
+  let open, opening = false;
@@ -281 +281 @@
-  const f = fakeCore({ checkCode: async () => "ok" }, async (cmd, args) => { if (cmd === "muster" && args[2] === "rq1") { await gate; return { code: 0, stdout: "ok" }; } return cmd === "muster" ? { code: 0, stdout: "Released." } : {}; });
+  const f = fakeCore({ checkCode: async () => "ok", openAgent: async (o) => { opening = true; await gate; return { folder: o.folder }; } }, (cmd) => (cmd === "muster" ? { code: 0, stdout: "Released." } : {}));
@@ -284,2 +284,2 @@
-  const p1 = app(POST("/answer", "id=rq1&pick=Send back"));
-  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
+  const p1 = app(POST("/next", "key=t::/w/feat-x&repo=/r/forge&branch=feat/x&step=Start"));
+  for (let i = 0; i < 2000 && (!opening); i++) await new Promise((r) => setTimeout(r, 1));
@@ -292 +292 @@
-  assert.equal(musters(f).length, 1);
+  assert.equal(musters(f).length, 0);
@@ -294,0 +295,16 @@
+test("an answer on the release origin holds its request against Home: the same id is refused, another runs", async () => {
+  let open;
+  const gate = new Promise((r) => { open = r; });
+  const f = fakeCore({ checkCode: async () => "ok" }, async (cmd, args) => { if (cmd !== "muster") return {}; if (args[2] === "rel1") await gate; return { code: 0, stdout: "ok" }; });
+  seed(f, { release: true });
+  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
+  const b = (await app(relGet("rel1", "Release now"))).body;
+  const p1 = app(R(POST("/answer", plus(hidden(b, "/answer"), { code: "orchid-7" }))));
+  for (let i = 0; i < 2000 && !musters(f).length; i++) await new Promise((r) => setTimeout(r, 1));
+  await app(POST("/answer", "id=rel1&pick=Send back"));
+  assert.ok((await said(app)).includes("This answer is still running. Wait, then look again."));
+  await app(POST("/answer", "id=rq1&pick=Send back"));
+  assert.deepEqual(musters(f).map((c) => c.args[2]), ["rel1", "rq1"]);
+  open();
+  await p1;
+});
```

3. In `home/app.test.js`:

```diff
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -8 +8 @@
-import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, matches, leftPlace, startLabel, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE } from "./app/logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, matches, leftPlace, startLabel, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE } from "./app/logic.js";
@@ -116,0 +117,10 @@
+test("confirmWaits: a confirm that comes while another tap's confirm is open does not take its place", () => {
+  const open = { text: "Merge A?" }, asks = { ok: false, confirm: { text: "Stop B?" } };
+  assert.equal(confirmWaits(asks, null, null), false);
+  assert.equal(confirmWaits(asks, open, null), true);
+  assert.equal(confirmWaits(asks, open, open), false); // the same tap asks again: its request changed
+  assert.equal(confirmWaits({ ok: true }, open, null), false);
+  assert.deepEqual(afterPost(asks, { page: "home", params: {} }, true, true).toast, { tone: "stop", title: "Another question is open.", text: "Answer or close it, then tap again.", sticky: true });
+  assert.match(readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), /confirmWaits\(result, state\.confirm, confirm\)/);
+});
+
```

4. Run the Verify command: the new and changed tests fail (`home/app.test.js` as a whole, because `confirmWaits` is not exported yet).

5. Change `home/server.js`:

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -95,0 +96,11 @@
+// What a second tap on the same request, run or row is told while the first one still runs (guard).
+const STILL = {
+  "/answer": "This answer is still running. Wait, then look again.",
+  "/reply": "A reply to this run is still being sent. Wait, then look again.",
+  "/approve": "An answer to this command is still being sent. Wait, then look again.",
+  "/archive": "This run is still being archived. Wait, then look again.",
+  "/stop": "This run is still being stopped. Wait, then look again.",
+  "/activated": "Done is still being recorded for this change. Wait, then look again.",
+  "/focus": "The tab of this agent is still being opened. Wait, then look again.",
+};
+
@@ -144 +155 @@
-  // One action at a time: a double tap must not answer twice or start two agents.
+  // One at a time, for what makes or changes a checkout, opens an agent or reads everything again (/start, /next, /pause, /doc, /refresh), and for the release origin's answer.
@@ -149,0 +161,7 @@
+  // What only tells the engine something about one run or one request (STILL's routes) is held by its own id: a second tap on the same one is refused, and any other tap runs at once, also beside an act.
+  const inFlight = new Set(); // "<route>:<id>"
+  const guard = async (path, id, fn, refuse) => {
+    const key = path + ":" + (id ?? "");
+    if (inFlight.has(key)) return refuse(STILL[path]);
+    inFlight.add(key); try { return await fn(); } finally { inFlight.delete(key); }
+  };
@@ -371 +389 @@
-      return await act(async () => {
+      return await act(() => guard("/answer", id, async () => {
@@ -374 +392 @@
-      }, (text) => refuse(text));
+      }, refuse), (text) => refuse(text));
@@ -566 +584 @@
-    // The chat's buttons. Not through act: its one busy flag would refuse an Allow tap while a slow Start work runs, and a second tap is safe (the relay refuses a token that has ended).
+    // The chat's buttons. Not through act (a slow Start work would refuse an Allow tap) and not through guard: a second tap is safe (the relay refuses a token that has ended).
@@ -651 +669 @@
-    if (method === "POST" && path === "/answer") return act(async () => {
+    if (method === "POST" && path === "/answer") return guard(path, form.get("id"), async () => {
@@ -668 +686 @@
-    if (method === "POST" && path === "/reply") return act(async () => {
+    if (method === "POST" && path === "/reply") return guard(path, form.get("card"), async () => {
@@ -677 +695 @@
-    if (method === "POST" && path === "/approve") return act(async () => {
+    if (method === "POST" && path === "/approve") return guard(path, form.get("card"), async () => {
@@ -685 +703 @@
-    if (method === "POST" && path === "/archive") return act(async () => {
+    if (method === "POST" && path === "/archive") return guard(path, form.get("card"), async () => {
@@ -694 +712 @@
-    if (method === "POST" && path === "/stop") return act(async () => {
+    if (method === "POST" && path === "/stop") return guard(path, form.get("card"), async () => {
@@ -704 +722 @@
-    if (method === "POST" && path === "/activated") return act(async () => {
+    if (method === "POST" && path === "/activated") return guard(path, form.get("card"), async () => {
@@ -714 +732 @@
-    // Not through act: a launch can take minutes, and its busy flag would refuse every other tap (an answer to a permission request too) for that time.
+    // Not through act: a launch can take minutes, and its busy flag would refuse another start for that time.
@@ -724 +742 @@
-    if (method === "POST" && path === "/focus") return act(async () => {
+    if (method === "POST" && path === "/focus") return guard(path, form.get("key"), async () => {
```

6. In the app, a confirm that arrives while the confirm of another tap is open must not take its place: a tap meant for "Merge A?" would hit "Stop B?". The global lock hid this. `afterPost` already has the right answer for a tap whose place is gone ("Not done: it asks first."), so `main.js` counts this case as gone too, with its own words while the person has not left the place ("Another question is open. Answer or close it, then tap again."). In `home/app/logic.js` and `home/app/main.js`:

```diff
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -140,0 +141,3 @@
+// True when a POST's answer asks first while the confirm of another tap is open: the open one stays, or a tap meant for it would hit the new one. own: the confirm this POST was sent from, or null.
+export const confirmWaits = (result, open, own) => !!result.confirm && !!open && open !== own;
+
@@ -143 +146 @@
-export function afterPost({ ok, toast, confirm, location }, route, moved = false) {
+export function afterPost({ ok, toast, confirm, location }, route, moved = false, waits = false) {
@@ -145 +148 @@
-  if (moved) return confirm ? { ...out, toast: { tone: "stop", title: "Not done: it asks first.", text: "Go back to where you tapped and tap again.", sticky: true } } : out;
+  if (moved) return confirm ? { ...out, toast: { tone: "stop", title: waits ? "Another question is open." : "Not done: it asks first.", text: waits ? "Answer or close it, then tap again." : "Go back to where you tapped and tap again.", sticky: true } } : out;
```

```diff
--- a/home/app/main.js
+++ b/home/app/main.js
@@ -3 +3 @@
-import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, docTooBig, afterSave, docKeep, matches, leftPlace, startLabel, dropped, elsewhere, unanswered, UNREACHED } from "./logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, docTooBig, afterSave, docKeep, matches, leftPlace, startLabel, dropped, elsewhere, unanswered, UNREACHED } from "./logic.js";
@@ -297 +297 @@
-  const away = (start && !form.isConnected) || leftPlace(at, placeNow()), next = afterPost(result, state.route, away);
+  const gone = (start && !form.isConnected) || leftPlace(at, placeNow()), waits = !gone && confirmWaits(result, state.confirm, confirm), away = gone || waits, next = afterPost(result, state.route, away, waits);
```

7. In `home/AGENTS.md`, three edits:

Replace this text (it occurs once):

```text
The message of a tap belongs to that tap.
```

with:

```text
What holds a second tap. `act` in `server.js` runs one action at a time and refuses the second ("Another action is running"): it holds what makes or changes a checkout, opens an agent or reads everything again (`/start`, `/next`, `/pause`, `/doc`, `/refresh`), and the release origin's `/answer`, which also takes the `guard` key of its request: an answer on Home and one on the release page for one request do not both run. `guard` holds what only tells the engine something about one run or one request (`/answer` on the app origin, `/reply`, `/approve`, `/archive`, `/stop`, `/activated`, `/focus`): by the route and the id its form posts, so a second tap on the same one is refused with that route's own words (`STILL`) and any other tap runs at once, also beside an `act`. `/retry` and `/chat/send` have a set of their own (`retrying`, `sending`). A new route that opens an agent or touches a checkout goes through `act`; one that only tells the engine something goes through `guard`.

The message of a tap belongs to that tap.
```

Replace this text (it occurs once):

```text
- A confirm can open after a tap on another row,
```

with:

```text
- A confirm that comes while the confirm of another tap is open does not take its place (`confirmWaits`): its tap says that it asks first, and nothing ran.
- A confirm can open after a tap on another row,
```

Replace this text (it occurs once):

```text
It does not hold the one-action-at-a-time flag (`act`): a launch can take minutes, the page waits only for the worker acknowledgement (up to 30 s), and other taps go on.
```

with:

```text
It does not hold the one-action-at-a-time flag (`act`): a launch can take minutes, and the page waits only for the worker acknowledgement (up to 30 s).
```

**Verify:** `node --test home/server.test.js home/api.test.js home/answer.test.js home/app.test.js`

## Task 3
**The server says the steps of a tap**

**Exists because:** the loader names its steps ("Creating worktree…") and `server.js` throws them away with `say() {}`, so a page cannot tell a start that works from one that hangs.

**Model:** sonnet

**Files:** `home/server.js`, `home/actions.js`, `home/events.test.js`, `home/AGENTS.md`.

**Interfaces:** takes from `createApp` in `home/server.js`: `tap`, the `AsyncLocalStorage` whose store is `{ said }` while a JSON POST runs, and `pageStreams`, the set of open `GET /events` streams, each with `write(text)`. Gives: a form field `tap` (a UUID, on any JSON POST) names the tap, and each step goes to every open `/events` stream as `event: progress` with `data: {"tap":"<id>","text":"<step>"}`. The steps are "Creating worktree…", "Opening the agent…", "Reading the draft…", "Starting the run…" and "Merging on GitHub…". `call.say(text)` is new on the `call` object that `pause`, `step` and `answer` of the loader core already take; a caller whose `call` has no `say` works as before.

**Steps, test first:**

The `diff` blocks of this task are exact and complete: a `-` line is the existing line, a `+` line its replacement. Their line numbers fit the file as it is when this task starts. Save a block to a file outside the repository and run `git apply --unidiff-zero <file>`, or make the same edits by hand. A block that does not apply means the file is not what this plan was written for: stop and report it.

1. In `home/events.test.js`, `setup` takes a `run` for the other commands, and five tests are added:

```diff
--- a/home/events.test.js
+++ b/home/events.test.js
@@ -14 +14 @@
-const setup = ({ changedCode = () => false, watch = true, git = { code: 0, stdout: "/r/forge/.git/worktrees/feat-x/logs/HEAD\n" } } = {}) => {
+const setup = ({ changedCode = () => false, watch = true, run = () => ({}), git = { code: 0, stdout: "/r/forge/.git/worktrees/feat-x/logs/HEAD\n" } } = {}) => {
@@ -17 +17 @@
-    (cmd, args) => (cmd === "git" && args.includes("--git-path") ? git : {}));
+    (cmd, args) => (cmd === "git" && args.includes("--git-path") ? git : run(cmd, args)));
@@ -217,0 +218,70 @@
+
+// --- the steps of a tap: event progress, on every open page ---
+const TAP = "0f8fad5b-d9cb-469f-a165-70867728950e";
+const tapOf = (path, form, tap = TAP) => rq({ method: "POST", path, form: new URLSearchParams({ ...form, ...(tap === null ? {} : { tap }) }), headers: { accept: "application/json" } });
+const steps = (c) => c.out.filter((t) => t.startsWith("event: progress")).map((t) => { const m = /^event: progress\ndata: (.*)\n\n$/.exec(t); assert.ok(m, t); return JSON.parse(m[1]); });
+const SCRATCH = { repo: "/r/forge", from: "scratch", title: "Fix the thing", way: "full-access", mode: "auto", agent: "claude" };
+const gitOk = (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : {});
+
+test("a start tells its steps to every open page, with the tap's id", async () => {
+  const s = setup({ run: gitOk }), h = await open(s.app, HOME()), t = await open(s.app);
+  const r = await s.app(tapOf("/start", SCRATCH));
+  assert.equal(JSON.parse(r.body).ok, true);
+  const want = [{ tap: TAP, text: "Creating worktree…" }, { tap: TAP, text: "Opening the agent…" }];
+  assert.deepEqual(steps(h), want);
+  assert.deepEqual(steps(t), want);
+  h.close(); t.close();
+});
+
+test("a Sandboxed start from an issue or a brief says that it opens the agent once", async () => {
+  const s = setup({ run: gitOk }), h = await open(s.app, HOME());
+  const r = JSON.parse((await s.app(tapOf("/start", { ...SCRATCH, way: "sandboxed" }))).body);
+  assert.equal(r.ok, true, JSON.stringify(r));
+  assert.deepEqual(steps(h).map((x) => x.text), ["Opening the agent…"]);
+  h.close();
+});
+
+test("a row's step, a Pause and a draft's Full access start say that the agent opens; a refused one says nothing", async () => {
+  for (const [path, form] of [["/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Plan" }], ["/pause", { repo: "/r/forge", track: "/w/feat-x", tab: "design", branch: "feat/x" }],
+    ["/start", { repo: "/r/forge", draft: "web-home", way: "full-access", mode: "auto", agent: "claude" }]]) {
+    const s = setup(), h = await open(s.app, HOME());
+    const r = JSON.parse((await s.app(tapOf(path, form))).body);
+    assert.equal(r.ok, true, path + JSON.stringify(r));
+    assert.deepEqual(steps(h), [{ tap: TAP, text: "Opening the agent…" }], path);
+    h.close();
+  }
+  const s = setup(), h = await open(s.app, HOME());
+  assert.equal(JSON.parse((await s.app(tapOf("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/other", step: "Plan" }))).body).ok, false);
+  assert.deepEqual(steps(h), []);
+  h.close();
+});
+
+test("a confirmed Merge says that it merges on GitHub, before the engine runs; the question before it and Send back say nothing", async () => {
+  let before = null, h = null;
+  const s = setup({ run: (cmd) => { if (cmd !== "muster") return {}; before ??= steps(h).map((x) => x.text); return { code: 0, stdout: "Merged." }; } });
+  h = await open(s.app, HOME());
+  const { confirm } = JSON.parse((await s.app(tapOf("/answer", { id: "rq1", pick: "Merge" }))).body);
+  assert.equal(confirm.label, "Merge");
+  assert.deepEqual(steps(h), []);
+  assert.equal(JSON.parse((await s.app(tapOf("/answer", confirm.fields))).body).ok, true);
+  assert.deepEqual(before, ["Merging on GitHub…"]);
+  assert.deepEqual(steps(h), [{ tap: TAP, text: "Merging on GitHub…" }]);
+  h.close();
+  const b = setup({ run: (cmd) => (cmd === "muster" ? { code: 0, stdout: "ok" } : {}) }), c = await open(b.app, HOME());
+  await b.app(tapOf("/answer", { id: "rq1", pick: "Send back" }));
+  assert.deepEqual(steps(c), []);
+  c.close();
+});
+
+test("a tap id that is not a UUID, no tap id, and a POST without the JSON header send no step", async () => {
+  for (const tap of ["x", "", TAP + "\n\nevent: changed", TAP.replaceAll("-", ""), null]) {
+    const s = setup({ run: gitOk }), h = await open(s.app, HOME());
+    assert.equal(JSON.parse((await s.app(tapOf("/start", SCRATCH, tap))).body).ok, true, String(tap));
+    assert.deepEqual(steps(h), [], String(tap));
+    h.close();
+  }
+  const s = setup({ run: gitOk }), h = await open(s.app, HOME());
+  assert.equal((await s.app({ ...tapOf("/start", SCRATCH), headers: {} })).status, 303);
+  assert.deepEqual(steps(h), []);
+  h.close();
+});
```

2. Run the Verify command: four of the five new tests fail (the one that expects no step already passes).

3. Change `home/server.js`. `say` reads the tap id from the request's own store, so no route has to pass it on. A `tap` that is no UUID counts as none. It is a label only: nothing is looked up by it.

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -106,0 +107,4 @@
+// The id the app gave a tap (the form field `tap`), or null for anything that is not a UUID. It is only a label in the progress events: nothing is looked up by it.
+// Threat: a value from a form that is written into an event stream could end the event and start one of its own.
+const tapId = (v) => (/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(v ?? "") ? v : null);
+
@@ -132 +136 @@
-  const tap = new AsyncLocalStorage(); // { said }
+  const tap = new AsyncLocalStorage(); // { said, id }: id is the tap id the app sent, or null
@@ -143 +147,3 @@
-  const call = { changed() {}, spawn(fn) { Promise.resolve().then(() => fn(call)).catch(() => {}); } }; // a page is drawn once: nothing to redraw
+  // The step a tap's work is at now, told to every open page: the app that sent the tap knows it by its id, and any other one ignores it. A tap with no id says nothing.
+  const say = (text) => { const id = tap.getStore()?.id; if (id) for (const s of pageStreams) s.write(`event: progress\ndata: ${JSON.stringify({ tap: id, text })}\n\n`); };
+  const call = { changed() {}, say, spawn(fn) { Promise.resolve().then(() => fn(call)).catch(() => {}); } }; // a page is drawn once: nothing to redraw
@@ -405 +411 @@
-  return (req) => (req.method === "POST" && !req.release && wantsJson(req) ? tap.run({ said: null }, async () => asJson(await route(req))) : route(req));
+  return (req) => (req.method === "POST" && !req.release && wantsJson(req) ? tap.run({ said: null, id: tapId(req.form.get("tap")) }, async () => asJson(await route(req))) : route(req));
@@ -807,2 +813,2 @@
-          if (!sandboxed) { const opened = await core.openAgent(repo.root, draftStep(draft, mode).task, { agent, on: null, model, script, loop }); return done(startedText(repo.root).text, opened); }
-          const r = await core.draftRun({ root: repo.root, on: null, draft, agent, mode, say() {}, call });
+          if (!sandboxed) { say("Opening the agent…"); const opened = await core.openAgent(repo.root, draftStep(draft, mode).task, { agent, on: null, model, script, loop }); return done(startedText(repo.root).text, opened); }
+          const r = await core.draftRun({ root: repo.root, on: null, draft, agent, mode, say, call });
@@ -821 +827 @@
-          brief: issue ? "" : (form.get("brief") ?? "").trim(), alsoIssue: !issue && form.get("also") === "on", mode, agent, way: sandboxed ? "sandboxed" : "full-access", say() {}, call });
+          brief: issue ? "" : (form.get("brief") ?? "").trim(), alsoIssue: !issue && form.get("also") === "on", mode, agent, way: sandboxed ? "sandboxed" : "full-access", say, call });
@@ -822,0 +829 @@
+        if (!sandboxed) say("Opening the agent…"); // a Sandboxed start said it in prepareStart
```

4. Change `home/actions.js`. `startAgent` says that the agent opens after its checks, so a refused step says nothing. `answer` says that it merges only when the picked choice is the request's merge action (`isMerge`, which `server.js` must not use itself: a test in `server.test.js` holds that).

```diff
--- a/home/actions.js
+++ b/home/actions.js
@@ -20,2 +20,2 @@
-// read: what the read of the engine gave. it: the track or the row's item. start(): starts the agent, or does the step in the surface's own way.
-async function startAgent(core, read, on, it, branch, folder, start) {
+// call.say(text), when the surface gives one: the step the work is at now. read: what the read of the engine gave. it: the track or the row's item. start(): starts the agent, or does the step in the surface's own way.
+async function startAgent(core, read, on, it, branch, folder, call, start) {
@@ -25,0 +26 @@
+  call?.say?.("Opening the agent…");
@@ -80,0 +82 @@
+      if ([input.picks?.[0] ?? []].flat().some((v) => isMerge(q, q.choices[0].indexOf(v)))) call?.say?.("Merging on GitHub…");
@@ -229 +231 @@
-      return startAgent(this, read, on, it, branch, it.path, () => this.openAgent(it.path, { skill: "pause" }, { agent, on, track: it, model, script, loop }));
+      return startAgent(this, read, on, it, branch, it.path, call, () => this.openAgent(it.path, { skill: "pause" }, { agent, on, track: it, model, script, loop }));
@@ -241 +243 @@
-      return startAgent(this, read, on, it, branch, folder, async () => (instead && await instead(s, it) ? null : this.openAgent(folder, s.task, { agent, on, model: agent ? model : s.model, script, loop, ...(s.kind === "design" ? {} : { track: it }) })));
+      return startAgent(this, read, on, it, branch, folder, call, async () => (instead && await instead(s, it) ? null : this.openAgent(folder, s.task, { agent, on, model: agent ? model : s.model, script, loop, ...(s.kind === "design" ? {} : { track: it }) })));
```

5. In `home/AGENTS.md`:

Replace this text (it occurs once):

```text
404 for a track that is not the server's own row, at most 8 open streams.
```

with:

```text
404 for a track that is not the server's own row, at most 8 open streams. It also sends `progress` with `{"tap","text"}`, the step the work of a tap is at now ("Creating worktree…", "Opening the agent…", "Merging on GitHub…"), to every open page: the app adds a `tap` id (a UUID) to each form it posts and ignores the steps of any other one. `tapId` in `server.js` drops a `tap` that is no UUID (threat: a form value written into an event stream could start an event of its own), and nothing is looked up by it. The loader core says a step through `say` in the options of a start or `call.say`; a POST without the JSON header, or without a tap id, says none, and a quick engine action has none.
```

**Verify:** `node --test home/events.test.js home/server.test.js home/start.test.js home/load.test.js home/answer.test.js`

## Task 4
**What a pressed button shows**

**Exists because:** a pressed button only goes dim. The words, the spinner and the way back to the label need rules that hold when Preact draws the row again, and those rules can be tested only outside `main.js`, which needs a browser.

**Model:** sonnet

**Files:** `home/app/logic.js`, `home/app/taps.js` (new), `home/page.js`, `home/server.js` (`APP_FILES`), `home/app.test.js`, `home/AGENTS.md`.

**Interfaces:** takes nothing from another task. Gives `doing(label)` in `logic.js` (the button's label to its doing form) and `tapsOf(root)` in `taps.js`, which returns `begin(id, form, button)` (turns off every enabled button of the form and gives the pressed one its look; `button` can be null), `step(id, text)` (writes the step; returns the tap's form, or null when the id is not one of this page's taps), `draw()` (gives every pending button its look again after a draw) and `end(id)` (gives everything back). The look is the class `going`, `aria-busy="true"` and the words. Nothing uses it yet: no page changes in this task.

**Steps, test first:**

The `diff` blocks of this task are exact and complete: a `-` line is the existing line, a `+` line its replacement. Their line numbers fit the file as it is when this task starts. Save a block to a file outside the repository and run `git apply --unidiff-zero <file>`, or make the same edits by hand. A block that does not apply means the file is not what this plan was written for: stop and report it.

1. In `home/app.test.js`:

```diff
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -8 +8 @@
-import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, matches, leftPlace, startLabel, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE } from "./app/logic.js";
+import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, matches, leftPlace, startLabel, doing, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE } from "./app/logic.js";
@@ -9,0 +10 @@
+import { tapsOf } from "./app/taps.js";
@@ -61 +62 @@
-  for (const p of ["/app/logic.js", "/app/chat.js", "/app/views.js", "/app/main.js"]) assert.equal((await app()(rq(p))).headers["content-type"], "text/javascript; charset=utf-8", p);
+  for (const p of ["/app/logic.js", "/app/taps.js", "/app/chat.js", "/app/views.js", "/app/main.js"]) assert.equal((await app()(rq(p))).headers["content-type"], "text/javascript; charset=utf-8", p);
@@ -99,0 +101,85 @@
+test("doing: a pressed button's own label in its doing form, and never an outcome", () => {
+  for (const [label, text] of [["Merge", "Merging…"], ["Start", "Starting…"], ["Start on #7", "Starting…"], ["Start work", "Starting…"], ["Start it with Full access", "Starting…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"],
+    ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"], ["Send back", "Send back…"], ["Start over", "Start over…"], ["constructor", "constructor…"]]) assert.equal(doing(label), text, label);
+});
+
+// A page of plain objects: what taps.js reads of a form and its buttons.
+const button = (label, { name = "", value = "", icon = false } = {}) => ({ name, value, disabled: false, isConnected: true, firstChild: icon ? { nodeType: 1 } : { nodeType: 3, data: label }, classes: new Set(), attrs: {},
+  classList: { add(c) { this.of.classes.add(c); }, remove(c) { this.of.classes.delete(c); } }, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } });
+const formOf = (row, action, hidden, buttons) => {
+  for (const b of buttons) b.classList.of = b;
+  return { closest: () => (row === null ? null : { dataset: { row } }), getAttribute: () => action,
+    querySelectorAll: (sel) => (sel.startsWith("input") ? Object.entries(hidden).map(([name, value]) => ({ name, value })) : sel.includes(":not(:disabled)") ? buttons.filter((b) => !b.disabled) : buttons) };
+};
+const page = (...forms) => { const p = { forms, querySelectorAll: () => p.forms }; return p; };
+const look = (b) => [b.firstChild.data, b.disabled, b.classes.has("going"), b.attrs["aria-busy"] ?? null];
+
+test("taps: the pressed button says what it does at once, then the step, and has its label back at the end", () => {
+  const send = button("Send back", { name: "pick", value: "Send back" }), merge = button("Merge", { name: "pick", value: "Merge" }), off = button("Later");
+  off.disabled = true;
+  const form = formOf("r1", "/answer", { id: "q1" }, [merge, send, off]), taps = tapsOf(page(form));
+  taps.begin("t1", form, merge);
+  assert.deepEqual(look(merge), ["Merging…", true, true, "true"]);
+  assert.deepEqual(look(send), ["Send back", true, false, null]);
+  assert.equal(taps.step("t1", "Merging on GitHub…"), form);
+  assert.equal(taps.step("other", "Creating worktree…"), null); // another page's tap
+  assert.equal(merge.firstChild.data, "Merging on GitHub…");
+  taps.end("t1");
+  assert.deepEqual([look(merge), look(send), off.disabled], [["Merge", false, false, null], ["Send back", false, false, null], true]);
+  assert.equal(taps.step("t1", "late"), null);
+  assert.equal(merge.firstChild.data, "Merge");
+});
+
+test("taps: a draw that writes the label again keeps the look, and the newest label comes back", () => {
+  const start = button("Start on #7"), form = formOf(null, "/start", { repo: "/r" }, [start]), taps = tapsOf(page(form));
+  taps.begin("t1", form, start);
+  start.firstChild.data = "Start on #8"; start.classes.clear();
+  taps.draw();
+  assert.deepEqual(look(start), ["Starting…", true, true, "true"]);
+  taps.draw();
+  taps.end("t1");
+  assert.equal(start.firstChild.data, "Start on #8");
+});
+
+test("taps: a row that is drawn anew has the look on its new button, found by the row, the action, the hidden fields and the button's own value", () => {
+  const old = button("Send back", { name: "pick", value: "Send back" }), form = formOf("r1", "/answer", { id: "q1" }, [old]), root = page(form), taps = tapsOf(root);
+  taps.begin("t1", form, old);
+  taps.step("t1", "Step");
+  old.isConnected = false;
+  const note = button("Send note"), anew = button("Send back", { name: "pick", value: "Send back" }), merge = button("Merge", { name: "pick", value: "Merge" }), other = button("Send back", { name: "pick", value: "Send back" });
+  root.forms = [formOf("r2", "/answer", { id: "q2" }, [other]), formOf("r1", "/answer", { id: "q1" }, [note]), formOf("r1", "/answer", { id: "q1" }, [merge, anew])];
+  taps.draw();
+  assert.deepEqual([look(anew), look(merge), look(note), look(other)], [["Step", true, true, "true"], ["Merge", true, false, null], ["Send note", false, false, null], ["Send back", false, false, null]]);
+  taps.end("t1");
+  assert.deepEqual([look(anew), look(merge)], [["Send back", false, false, null], ["Merge", false, false, null]]);
+  taps.begin("t2", root.forms[0], other);
+  other.isConnected = false; root.forms = [];
+  taps.draw(); taps.end("t2"); // its row is gone: nothing to draw, nothing thrown
+});
+
+test("taps: two at once keep to themselves; an icon keeps its picture, and a form with no named button is only off", () => {
+  const a = button("Allow"), b = button("", { icon: true }), c = button("Go"), fa = formOf("r1", "/approve", { card: "a" }, [a]), fb = formOf(null, "/refresh", {}, [b]), fc = formOf("r3", "/next", {}, [c]), taps = tapsOf(page(fa, fb, fc));
+  taps.begin("t1", fa, a); taps.begin("t2", fb, b); taps.begin("t3", fc, null);
+  assert.deepEqual([look(a), b.classes.has("going"), look(c)], [["Allowing…", true, true, "true"], true, ["Go", true, false, null]]);
+  taps.end("t2"); taps.end("t3");
+  assert.deepEqual([look(a), b.classes.has("going"), look(c)], [["Allowing…", true, true, "true"], false, ["Go", false, false, null]]);
+});
+
+test("taps: a pending Start is not painted onto another Start form with the same fields", () => {
+  const old = button("Start"), form = formOf(null, "/start", { repo: "/r" }, [old]), root = page(form), taps = tapsOf(root);
+  taps.begin("t1", form, old);
+  old.isConnected = false;
+  const anew = button("Start");
+  root.forms = [formOf(null, "/start", { repo: "/r" }, [anew])];
+  taps.draw();
+  assert.deepEqual(look(anew), ["Start", false, false, null]);
+  taps.end("t1");
+});
+
+test("the look of a tap on its way: a CSS spinner that reduced motion stops, with the spinners there were", () => {
+  assert.match(CSS, /\.going:not\(\.icon\)::before\{content:"";[^}]*animation:spin /);
+  const still = /@media\(prefers-reduced-motion:reduce\)\{([^{}]*)\{animation:none\}\}/.exec(CSS);
+  assert.ok(still);
+  for (const sel of [".spin", "body:has(#loading) .rf svg", ".icon.going svg", ".going:not(.icon)::before"]) { assert.ok(still[1].split(",").includes(sel), sel); assert.ok(CSS.lastIndexOf("animation:spin") < still.index, "after every spin rule: the later one wins"); }
+});
+
```

2. Run the Verify command: the file fails, because `app/taps.js` does not exist.

3. In `home/app/logic.js`:

```diff
--- a/home/app/logic.js
+++ b/home/app/logic.js
@@ -36,0 +37,4 @@
+// What a pressed button says from the tap until the first step or the answer: the doing form of its own label. A label that is not Home's own (a request's choice) keeps its words. It names no outcome.
+const DOING = new Map([["Merge", "Merging…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"], ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"]]);
+export const doing = (label) => DOING.get(label) ?? (/^Start( work| on #\d+| it with Full access)?$/.test(label) ? "Starting…" : label + "…");
+
```

4. Write `home/app/taps.js`. It writes into the button's own text node, as `syncStart` in `main.js` does, because that node is Preact's: a draw that did not change the label leaves it alone, and one that did is seen by comparing with what the tap wrote last.

```js
// The taps on their way: what a pressed button shows from the tap until its answer. main.js begins, steps and ends them, and draws them again after each draw. No fetch and no state of the page: a test gives it plain objects.
import { doing } from "./logic.js";

// A form's own name, to find it again when its row was drawn anew (another lane): the row, the action and the hidden fields. Text a person typed is not in it.
const nameOf = (form) => JSON.stringify([form.closest("[data-row]")?.dataset.row ?? null, form.getAttribute("action"), ...[...form.querySelectorAll("input[type=hidden]")].map((f) => [f.name, f.value])]);
const wordsOf = (button) => (button.firstChild?.nodeType === 3 ? button.firstChild : null); // the text node is Preact's own: it stays. An icon has none

export function tapsOf(root) {
  const taps = new Map(); // tap id -> { form, by, buttons, name, label, shown, text }: label is what the button says without the tap, shown what the tap wrote last, text what it says now
  const hold = (t) => { t.buttons = [...t.form.querySelectorAll("button:not(:disabled)")]; for (const b of t.buttons) b.disabled = true; };
  const paint = (t) => {
    if (!t.by) return;
    if (!t.by.isConnected) {
      if (t.form.getAttribute("action") === "/start") return; // a Start form drawn anew is a new one, maybe for other work: it takes no tap's look
      const { name, value } = t.by, same = (b) => b.name === name && b.value === value;
      const form = [...root.querySelectorAll("form")].find((f) => nameOf(f) === t.name && [...f.querySelectorAll("button")].some(same));
      if (!form) return; // the row is gone, or the button is not offered now
      t.form = form; t.by = [...form.querySelectorAll("button")].find(same); t.shown = null;
      hold(t);
    }
    const words = wordsOf(t.by);
    if (words) {
      if (words.data !== t.shown) t.label = words.data; // new, or a draw wrote the label since
      t.text ??= doing(t.label);
      words.data = t.shown = t.text;
    }
    t.by.classList.add("going");
    t.by.setAttribute("aria-busy", "true");
  };
  return {
    // by: the button that was pressed, or null when the browser names none. Every button of the form is off until end.
    begin(id, form, by) { const t = { form, by: by ?? null, name: nameOf(form), label: null, shown: null, text: null }; taps.set(id, t); hold(t); paint(t); },
    // The step of a tap. Gives its form, or null for a tap that is not this page's or has its answer.
    step(id, text) { const t = taps.get(id); if (!t) return null; t.text = text; paint(t); return t.form; },
    draw() { for (const t of taps.values()) paint(t); },
    end(id) {
      const t = taps.get(id);
      if (!t) return;
      taps.delete(id);
      for (const b of t.buttons) b.disabled = false;
      if (!t.by) return;
      const words = wordsOf(t.by);
      if (words && words.data === t.shown) words.data = t.label;
      t.by.classList.remove("going");
      t.by.removeAttribute("aria-busy");
    },
  };
}
```

5. In `home/server.js`, serve the file:

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -132 +132 @@
-const APP_FILES = ["icons.js", "logic.js", "chat.js", "views.js", "main.js"];
+const APP_FILES = ["icons.js", "logic.js", "taps.js", "chat.js", "views.js", "main.js"];
```

6. In `home/page.js`, the CSS. The spinner is a pseudo-element with the `spin` keyframes that are there already, and no page has an inline style. The reduced-motion rule stands after every `spin` rule, so it wins:

```diff
--- a/home/page.js
+++ b/home/page.js
@@ -28 +28 @@
-body:has(#loading) .rf svg{animation:spin .9s linear infinite}
+body:has(#loading) .rf svg,.icon.going svg{animation:spin .9s linear infinite}
@@ -35 +35,3 @@
-button:hover,.btn:hover{background:var(--hover)}button:disabled{opacity:.5;pointer-events:none}.icon{width:28px;padding:0}
+button:hover,.btn:hover{background:var(--hover)}button:disabled{opacity:.5;pointer-events:none}button.going:disabled{opacity:.85}.icon{width:28px;padding:0}
+.going:not(.icon)::before{content:"";width:10px;height:10px;flex:none;border:2px solid;border-right-color:transparent;border-radius:50%;animation:spin .9s linear infinite}
+@media(prefers-reduced-motion:reduce){.spin,body:has(#loading) .rf svg,.icon.going svg,.going:not(.icon)::before{animation:none}}
```

7. In `home/AGENTS.md`:

Replace this text (it occurs once):

```text
`logic.js` (the rules with no DOM, which the tests import), `chat.js`
```

with:

```text
`logic.js` (the rules with no DOM, which the tests import), `taps.js` (what a pressed button shows until its answer), `chat.js`
```

**Verify:** `node --test home/app.test.js home/server.test.js home/design.test.js`

## Task 5
**The app shows a tap at once and follows its steps**

**Exists because:** without it the person sees no answer to a tap for up to a minute, and taps again.

**Model:** sonnet

**Files:** `home/app/main.js`, `home/app.test.js`, `home/layout-check.mjs`, `home/AGENTS.md`.

**Interfaces:** takes `tapsOf(root)` from `home/app/taps.js`: `begin(id, form, button)`, `step(id, text)` (returns the tap's form, or null for another page's tap), `draw()`, `end(id)`. Takes from the server: a form field `tap` with a UUID names the tap, and the page's `/events` stream then gets `event: progress` with `data: {"tap":"<id>","text":"<step>"}` for each step of its work; every page gets every tap's steps. Gives the person the look; no other task uses it.

**Steps, test first:**

The `diff` blocks of this task are exact and complete: a `-` line is the existing line, a `+` line its replacement. Their line numbers fit the file as it is when this task starts. Save a block to a file outside the repository and run `git apply --unidiff-zero <file>`, or make the same edits by hand. A block that does not apply means the file is not what this plan was written for: stop and report it.

1. `main.js` runs only in a browser, so its order is held by a source test in `home/app.test.js`, and its behaviour by a walk in `home/layout-check.mjs` (CI runs that with Chrome):

```diff
--- a/home/app.test.js
+++ b/home/app.test.js
@@ -186,0 +187,9 @@
+test("main.js gives each POST a tap id, begins and ends its look, follows its steps, and draws it again after syncStart", () => {
+  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
+  const at = ["taps.begin(tap, form, by);", "await send(action, body, tap);", "taps.end(tap);", "if (result.ok) {"].map((s) => src.indexOf(s));
+  assert.ok(at.every((n, i) => n > 0 && (!i || n > at[i - 1])), at.join());
+  assert.doesNotMatch(src.slice(src.indexOf("e.preventDefault();\n  if (by?.name)"), at[0]), /await/); // the look comes before the first wait
+  assert.match(src, /addEventListener\("progress"/);
+  assert.ok(src.indexOf("useEffect(() => taps.draw())") > src.indexOf('if (route.page === "start") syncStart(); });'));
+});
+
```

```diff
--- a/home/layout-check.mjs
+++ b/home/layout-check.mjs
@@ -35,2 +35,2 @@
-  const st = fakeStream(chatOf(png));
-  const f = fakeCore({ checkCode: async () => "ok", relays: () => [RELAY], stream: st.make, up: () => true, agents: () => [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }],
+  const st = fakeStream(chatOf(png)), slow = { open: null }, hooks = {}; // slow.open: ends the engine command that a tap walk holds; hooks.onChange: what a watched file's change does
+  const f = fakeCore({ checkCode: async () => "ok", openAgent: (o) => new Promise((r) => { slow.open = () => r({ folder: o.folder }); }), relays: () => [RELAY], stream: st.make, up: () => true, agents: () => [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }],
@@ -38 +38 @@
-  (cmd, args) => cmd === "git" ? args.includes("--show-current") ? {} : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd the margin\n" } : cmd === "muster" ? { code: 0, stdout: "ok" } : args[0] === "pr" ? { code: 0, stdout: '{"body":"- [ ] T1"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
+  (cmd, args) => cmd === "git" ? args.includes("--show-current") ? {} : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd the margin\n" } : cmd === "muster" ? (args[2] === "rq1" ? new Promise((r) => { slow.open = () => r({ code: 0, stdout: "ok" }); }) : { code: 0, stdout: "ok" }) : args[0] === "pr" ? { code: 0, stdout: '{"body":"- [ ] T1"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
@@ -51 +51 @@
-  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", watch: () => ({ sync() {}, stop() {} }), every: () => 0, never() {}, pictures: async () => ({ dir }) }), run }; // GET /events opens, and nothing changes while a page is drawn
+  return { app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", watch: ({ onChange }) => { hooks.onChange = onChange; return { sync() {}, stop() {} }; }, every: () => 0, never() {}, pictures: async () => ({ dir }) }), run, slow, hooks, files }; // GET /events opens, and nothing changes while a page is drawn
@@ -234,0 +235,29 @@
+    // A tap on its way: Merge, its confirm, and Merge again. The button says so at once, follows the step, and keeps the look when the row under it is drawn again.
+    const said = (text) => "(() => { const b = document.querySelector('.dlg.small button.danger'); return b?.textContent === " + JSON.stringify(text) + " && b.disabled && b.classList.contains('going') && b.getAttribute('aria-busy') === 'true'; })()";
+    await step("Merge", [".rq form[action='/answer'] button", "Merge"], "!!document.querySelector('.dlg.small button.danger')");
+    const now = await run("(() => { document.querySelector('.dlg.small button.danger').click(); return " + said("Merging…") + "; })()");
+    if (!now) lines.push("walk: a pressed Merge does not say Merging… at once");
+    await until(said("Merging on GitHub…"));
+    if (!(await run(said("Merging on GitHub…")))) lines.push("walk: a pressed Merge does not show the step of its tap");
+    seeded.files.runs.find((r) => r.card === "c1").title = "Drawn again";
+    await seeded.hooks.onChange();
+    await until("document.querySelector('main').textContent.includes('Drawn again')");
+    if (!(await run(said("Merging on GitHub…")))) lines.push("walk: a draw of the page took the look of a tap away");
+    seeded.slow.open?.();
+    await until("!document.querySelector('.dlg.small') && !document.querySelector('.going')");
+    if (await run("!!document.querySelector('.dlg.small, .going, [aria-busy]')")) lines.push("walk: an answered tap still looks as if it runs");
+    // The same on a button in a row, with no confirm.
+    await step("Send back", [".rq form[action='/answer'] button", "Send back"], "[...document.querySelectorAll('[data-row] .going')].some((b) => b.textContent === 'Send back…')");
+    seeded.slow.open?.();
+    await until("!document.querySelector('.going')");
+    if (await run("[...document.querySelectorAll('.rq button')].some((b) => b.textContent.endsWith('…'))")) lines.push("walk: an answered Send back kept its doing word");
+    // Start work: the button and the line beside it both follow the step (syncStart writes that button's label on each draw). Last: the refresh after it empties the seed.
+    const starts = "(() => { const b = document.querySelector('form.start button.primary'); return b?.textContent === 'Opening the agent…' && b.classList.contains('going') && document.querySelector('form.start .said').textContent === 'Opening the agent…'; })()";
+    await send("Page.navigate", { url: base + "/start?repo=/r/forge&draft=web-home" });
+    await until("!!document.querySelector('form.start button.primary')");
+    if (!(await run("(() => { const b = document.querySelector('form.start button.primary'); b.click(); return b.textContent === 'Starting…' && b.disabled; })()"))) lines.push("walk: a pressed Start does not say Starting… at once");
+    await until(starts);
+    if (!(await run(starts))) lines.push("walk: Start work does not show the step of its tap");
+    seeded.slow.open?.();
+    await until("!document.querySelector('form.start')");
+    if (await run("!!document.querySelector('form.start')")) lines.push("walk: a start that worked left its dialog open");
```

2. Run `node --test home/app.test.js`: the new test fails. Where Chrome is installed, `node home/layout-check.mjs --require` prints six lines that start with `walk:`.

3. Change `home/app/main.js`. The rest of `onSubmit` stays as it is: the three outcomes, the typed text and a late answer are decided by the code that is there, after `taps.end`. Only the forms that `onSubmit` sends with `send` get the look: the chat's forms and the document editor have marks of their own.

```diff
--- a/home/app/main.js
+++ b/home/app/main.js
@@ -4,0 +5 @@
+import { tapsOf } from "./taps.js";
@@ -225 +226,2 @@
-const send = async (action, body) => {
+// tap: the id of this tap, which the server's progress events name.
+const send = async (action, body, tap) => {
@@ -228 +230 @@
-    const r = await fetch(action, { method: "POST", headers: JSON_HEAD, body });
+    const r = await fetch(action, { method: "POST", headers: JSON_HEAD, body: new URLSearchParams([...body, ["tap", tap]]) });
@@ -261,0 +264 @@
+const taps = tapsOf(root); // the pressed buttons whose POST is on its way
@@ -278,2 +281,2 @@
-  const sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), buttons = [...form.querySelectorAll("button:not(:disabled)")];
-  for (const b of buttons) b.disabled = true;
+  const sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), tap = crypto.randomUUID();
+  taps.begin(tap, form, by); // the look of the tap, before anything is awaited; every button of the form is off
@@ -282 +285,2 @@
-  const result = await send(action, body);
+  const result = await send(action, body, tap);
+  taps.end(tap);
@@ -285 +288,0 @@
-  for (const b of buttons) b.disabled = false;
@@ -372,0 +376,4 @@
+  live?.addEventListener("progress", (e) => { // every page gets every tap's steps: taps.step knows this page's own
+    const { tap, text } = JSON.parse(e.data), form = taps.step(tap, text);
+    if (form && form === startForm()) update({ said: { text } });
+  });
@@ -402,0 +410 @@
+  useEffect(() => taps.draw()); // after syncStart, which writes the Start button's label: a draw can also repaint a pressed button, or draw its row anew
```

4. In `home/AGENTS.md`:

Replace this text (it occurs once):

```text
- `#page` (Home or a track) stays the same element
```

with:

```text
- A tap shows at once, before anything is awaited: the pressed button says what it does (`doing` in `logic.js`: "Merging…", "Starting…"), has the class `going` and `aria-busy`, and every button of its form is off. `taps.js` keeps each one by its tap id until the POST answers, writes the step of a `progress` event into it (in Start also into the line beside the button), and draws it again after each draw, on the new button when the row was drawn anew. The answer first gives the label back, then the rules above decide what is drawn. The look never says an outcome: "Merged" and "Released" come only from the server's data.
- `#page` (Home or a track) stays the same element
```

5. Run `node home/layout-check.mjs --require` where Chrome is installed and a local port can be opened: it prints nothing and exits 0. If it cannot run where you are, say so in your report.

**Verify:** `node --test home/app.test.js home/api.test.js home/events.test.js`

## Not in this plan

- Stop or Archive of a run can now be sent while its Merge still runs on GitHub (the guard keys differ). The engine's own per-request and per-run locks decide that case; this plan adds no rule for it.
- A placeholder "Starting…" row in the list. It comes with the new Home list, stage 3 of the design.
- View transitions and the new look.
- Any change to the engine.
- Progress for chat posts and `/retry`: they have marks of their own while they run.
- Progress on the release page: it runs no script by design.
- Any word that says an outcome before the server's data does. "Merged" and "Released" stay the engine's.
