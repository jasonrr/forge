# Plan: web Home keeps its place

**Goal:** Web Home keeps the repository, the typed text and the choices of a person from one page to the next. A yes counts only for what the person saw. Open pages stay current.

**Design:** `docs/decisions/2026-12-11-web-home-keeps-its-place.md`

**Branch:** `fix/web-home-keeps-its-place`

**Verify the whole feature:** `node --test home/*.test.js herdr/mods/forge/model.test.js`

**The design's script:** the script is the `~~~~sh` block in the design. To run it from the repository root:

```sh
awk '/^~~~~sh$/{p=1;next} /^~~~~$/{p=0} p' docs/decisions/2026-12-11-web-home-keeps-its-place.md > "$TMPDIR/repro.sh"; bash "$TMPDIR/repro.sh"
```

After task 4 it prints one `FAIL` and exits 1: `#433 Home refreshes`. That is correct. Its Home shows a request with a text box, and the human said that Home must not refresh then. Its other 23 checks pass.

**Own code or a package:** own code, in three files that exist (`home/server.js`, `home/page.js`, and one line in `herdr/mods/forge/model.js`). The server has no package and no build step. The parts are there already: `go()`, `post()`, `wayOf()`, `modeFor()`, `confirmOf()`, the browser's own `refresh` tag, and `createHash` from Node (used in `show/show.mjs`). A session package or a web framework would add stored state, a lockfile and updates to look after, to carry a few hidden fields. A script in the page could refresh and keep typed text, but web Home has no script by design. There was no network for this plan, so no package was compared online.

**Followed:**

- `docs/decisions/2026-12-06-web-home.md`: no script, no framework, the lock.
- `docs/learnings.md`, sections web-home (a tap sends what it showed), web-home-look (a frame must not use up the result line) and web-home-busy-redirect (a form that comes back must not have other choices). Task 2 updates the last one.
- `home/AGENTS.md`: a POST never trusts a form, and every value passes through `esc`.

**Order:** 1, 2, 3, 4. Each task changes lines that the task before it wrote. All code below ran in a scratch copy, task by task: the new tests failed before each change and passed after it.

## Task 1
**Every form and every way back keeps the repository (#422)**

**Exists because:** without it, a person who looks at repository B and taps Merge, Archive, Reply or Cancel lands on the first repository.

**Model:** sonnet

**Files:** `home/server.js`, `home/page.js`, `home/AGENTS.md`, `home/answer.test.js`, `home/reply.test.js`, `home/server.test.js`.

**Interfaces:** Gives the next tasks three things. `home` is the redirect to Home with the repository of this request; `home.headers.location` is its address. `gone(text)` sets the red line and returns `home`. `act(fn, refuse)` calls `refuse(text)` when another action runs. `askUnder(lane, row, repo)` and `requestBlock(q, repo)` in `home/page.js` take the repository. `home/answer.test.js` gets the test helpers `hidden(html, action)` and `plus(fields, more)`.

**What to know first:** Web Home is Home in a browser: `home/server.js` (the server, `createApp`) and `home/page.js` (the HTML). The page has no script, and every button is a form. Read `home/AGENTS.md` before you start. `home/fake.js` gives the tests a fake core and one repository, `/r/forge`. Follow the pattern of `/refresh` and `/next` in `home/server.js`: they send `repo` in the form and redirect with it. A POST must not trust a form: `repo` only goes into an address through `go()`, which encodes it, and into HTML through `esc()`. `hereOf()` finds the repository again in the server's own list.

To apply a diff below, save it to a file in your temp folder and run `git apply <file>` from the repository root, or make the same edits by hand. Lines that start with `-` go out, and lines that start with `+` come in. The line numbers can be a little off; the text decides.

**Step 1. Write the failing tests.**

```diff
--- a/home/answer.test.js
+++ b/home/answer.test.js
@@ -148,3 +148,33 @@
   await app(POST("/answer", "id=rq3&q0=Release now&confirmed=1"));
   assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq3", "--choice=Release now"]]);
 });
+
+// #422: an answer, Archive and Cancel go back to the repository Home showed.
+const HOME = "/?repo=%2Fr%2Fforge";
+// The hidden fields of the first form that posts to `action`, as a browser sends them.
+const hidden = (html, action) => {
+  const form = html.split(`<form method="post" action="${action}">`)[1].split("</form>")[0], un = (s) => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
+  return new URLSearchParams([...form.matchAll(/<input type="hidden" name="([^"]*)" value="([^"]*)">/g)].map((m) => [un(m[1]), un(m[2])]));
+};
+const plus = (fields, more) => { const p = new URLSearchParams(fields); for (const [k, v] of Object.entries(more)) p.set(k, v); return p; };
+
+test("an answer keeps its repository: sent, refused, cancelled and confirmed", async () => {
+  const { f, app } = setup();
+  const fields = hidden((await app(rq())).body, "/answer");
+  assert.equal(fields.get("repo"), "/r/forge");
+  assert.equal((await app(POST("/answer", plus(fields, { pick: "Send back" })))).headers.location, HOME);
+  assert.equal((await app(POST("/answer", plus(fields, { pick: "Nope" })))).headers.location, HOME);
+  const ask = (await app(POST("/answer", plus(fields, { pick: "Merge" })))).body;
+  assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
+  assert.equal((await app(POST("/answer", hidden(ask, "/answer")))).headers.location, HOME);
+  assert.equal(musters(f).length, 2);
+});
+
+test("Archive keeps its repository: refused, cancelled and confirmed", async () => {
+  const { app } = setup();
+  const fields = hidden((await app(rq())).body, "/archive");
+  assert.equal((await app(POST("/archive", plus(fields, { card: "nope" })))).headers.location, HOME);
+  const ask = (await app(POST("/archive", fields))).body;
+  assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
+  assert.equal((await app(POST("/archive", hidden(ask, "/archive")))).headers.location, HOME);
+});
--- a/home/reply.test.js
+++ b/home/reply.test.js
@@ -67,3 +67,11 @@
   assert.ok(!b.includes("<b>\"x\"</b>"));
   assert.ok(b.includes("&lt;b&gt;&quot;x&quot;&lt;/b&gt;"));
 });
+
+// #422: a reply goes back to the repository Home showed.
+test("a reply keeps its repository, sent or refused", async () => {
+  const { app } = setup();
+  assert.ok((await app(rq())).body.includes('<input type="hidden" name="card" value="f1"><input type="hidden" name="repo" value="/r/forge">'));
+  assert.equal((await app(POST("/reply", "card=f1&text=go on&repo=/r/forge"))).headers.location, "/?repo=%2Fr%2Fforge");
+  assert.equal((await app(POST("/reply", "card=nope&text=hi&repo=/r/forge"))).headers.location, "/?repo=%2Fr%2Fforge");
+});
--- a/home/server.test.js
+++ b/home/server.test.js
@@ -185,8 +185,7 @@
   const first = app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Send back") }));
   while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
   const form = new URLSearchParams("repo=/r/forge&issue=8");
-  assert.equal((await app(rq({ method: "POST", path: "/refresh", form }))).headers.location, "/?repo=%2Fr%2Fforge");
-  assert.equal((await app(rq({ method: "POST", path: "/next", form }))).headers.location, "/?repo=%2Fr%2Fforge");
+  for (const path of ["/refresh", "/next", "/answer", "/reply", "/archive"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
   assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/?repo=%2Fr%2Fforge");
   release(); await first;
 });
```

Run the Verify command. Four tests fail: the two that keep a repository in `home/answer.test.js`, the one in `home/reply.test.js`, and "a tap refused as busy keeps its repository" in `home/server.test.js`.

**Step 2. Make the change.**

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -57,24 +57,27 @@
   };
   const fresh = async (here) => { if (core.refreshing) await pending; await refresh(here); };
   // One action at a time (native Home's busy and launching flags): a double tap must not answer twice or start two agents.
-  const act = async (fn, back = go("/")) => {
-    if (busy) { said = { text: "Another action is running. Wait, then try again.", bad: true }; return back; }
+  // refuse(text): the answer to a tap that comes while another action runs.
+  const act = async (fn, refuse) => {
+    if (busy) return refuse("Another action is running. Wait, then try again.");
     busy = true; try { return await fn(); } finally { busy = false; }
   };
   const actions = (here) => (lane, row) => {
     const a = actOf(lane, row, { here, up: A.up(), started });
     const step = !a ? "" : a.done ? "Started" : a.href ? link(a.href, a.label, "btn") : post(a.post, a.fields, a.label);
-    return step + (row.run && archivable(row.item?.run, row.item?.requests ?? []) ? post("/archive", { card: row.run.card }, "Archive") : "");
+    return step + (row.run && archivable(row.item?.run, row.item?.requests ?? []) ? post("/archive", { card: row.run.card, repo: here?.root ?? "" }, "Archive") : "");
   };
   const startedText = (folder) => ({ text: `Agent started in ${folder}. It runs in the multiplexer on this machine. Talk to it from your chat channel, or at the multiplexer.`, bad: false });
   const kindsNow = () => { const k = (core.agentList(null) ?? []).filter((a) => a.installed); if (!k.length) k.push(CLAUDE); return k; };
   const repoOf = (params) => core.repos.find((r) => r.root === params.get("repo")) ?? (core.repos.length === 1 ? core.repos[0] : null);
   const draftOf = (repo, slug) => repo.data.drafts.find((d) => d.slug === slug) ?? null;
-  const gone = (text) => { said = { text, bad: true }; return go("/"); };
   const reload = () => core.loadMuster(null, call, true);
   // ponytail: one `said` line for every browser; with two devices open, the device that loads first shows it. Per-device lines when that hurts.
   return async function app(req) {
     const { method, path, query, form } = req;
+    // The server keeps no page state: each form sends the repository it was drawn for, and each way back to Home (a redirect, Cancel) names it again.
+    const home = go("/", { repo: form.get("repo") ?? query.get("repo") });
+    const gone = (text) => { said = { text, bad: true }; return home; };
     if (method === "GET" && path === "/") {
       await A.look();
       let here = hereOf(query);
@@ -82,7 +85,7 @@
       if (auto && Date.now() - last > GH_TTL) refresh(here);
       if (auto && !core.loaded) { await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]); here = hereOf(query); }
       core.homeIssues(call, () => here);
-      const body = homePage({ ...core.homeLanes(here), actions: actions(here), under: askUnder, here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), said: framed ? null : said });
+      const body = homePage({ ...core.homeLanes(here), actions: actions(here), under: (lane, row) => askUnder(lane, row, here?.root ?? ""), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), said: framed ? null : said });
       if (!framed) said = null;
       return { status: 200, body };
     }
@@ -91,8 +94,8 @@
       core.force = true;
       await refresh(here);
       if (core.force) await refresh(here);
-      return go("/", { repo: form.get("repo") });
-    }, go("/", { repo: form.get("repo") }));
+      return home;
+    }, gone);
     if (method === "POST" && path === "/answer") return act(async () => {
       const q = (core.musterOf(null)?.requests ?? []).find((x) => x.id === form.get("id"));
       if (!q) return gone("That request is gone: it was answered or it ended.");
@@ -109,8 +112,8 @@
         const run = rows.find((r) => (r.requests ?? []).some((x) => x.id === q.id))?.run ?? null;
         const label = [input.picks[0] ?? []].flat().find((v) => confirmOf(q, q.choices[0].indexOf(v), run));
         if (label != null && form.get("confirmed") !== "1") {
-          const fields = { id: q.id, ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: "1" };
-          return { status: 200, body: confirmPage({ text: confirmOf(q, q.choices[0].indexOf(label), run), action: "/answer", fields, label, back: "/" }) };
+          const fields = { id: q.id, repo: form.get("repo") ?? "", ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: "1" };
+          return { status: 200, body: confirmPage({ text: confirmOf(q, q.choices[0].indexOf(label), run), action: "/answer", fields, label, back: home.headers.location }) };
         }
       }
       const a = answerArgv(q, input);
@@ -120,8 +123,8 @@
         const r = await A.exec(cmd, args, { on: null, timeout: 120000 });
         said = { text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the answer command exited ${r.code}`, bad: r.code !== 0 };
       } catch (e) { said = { text: `The answer could not be sent: ${e?.message ?? e}`, bad: true }; } finally { await reload(); }
-      return go("/");
-    });
+      return home;
+    }, gone);
     if (method === "POST" && path === "/reply") return act(async () => {
       const run = (core.musterOf(null)?.runs ?? []).find((r) => r.card === form.get("card"));
       if (!run || !run.reply || run.backend !== "files") return gone("A reply cannot be sent to that run now.");
@@ -132,20 +135,20 @@
         const r = await A.exec(cmd, args, { on: null, timeout: 60000 });
         said = { text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || `the reply command exited ${r.code}`, bad: r.code !== 0 };
       } catch (e) { said = { text: `The reply could not be sent: ${e?.message ?? e}`, bad: true }; } finally { await reload(); }
-      return go("/");
-    });
+      return home;
+    }, gone);
     if (method === "POST" && path === "/archive") return act(async () => {
       const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && archivable(r.item.run, r.item.requests ?? []));
       if (!row) return gone("That run cannot be archived now.");
-      if (form.get("confirmed") !== "1") return { status: 200, body: confirmPage({ text: "Archive this run? It leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first).", action: "/archive", fields: { card: row.run.card, confirmed: "1" }, label: "Archive", back: "/" }) };
+      if (form.get("confirmed") !== "1") return { status: 200, body: confirmPage({ text: "Archive this run? It leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first).", action: "/archive", fields: { card: row.run.card, repo: form.get("repo") ?? "", confirmed: "1" }, label: "Archive", back: home.headers.location }) };
       const [cmd, args] = musterCmd("files", archiveArgv(row.item.run));
       try {
         const r = await A.exec(cmd, args, { on: null, timeout: 30000 });
         if (r.code !== 0) said = { text: `Archive failed: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true };
       } catch (e) { said = { text: `Archive failed: ${e?.message ?? e}`, bad: true }; }
       await reload();
-      return go("/");
-    });
+      return home;
+    }, gone);
     if (method === "POST" && path === "/next") return act(async () => {
       await A.look();
       const here = hereOf(form), lanes = core.homeLanes(here).lanes;
@@ -167,8 +170,8 @@
         recent.set(row.key, Date.now());
         await fresh(here);
       } catch (e) { said = { text: `The agent did not start: ${e?.message ?? e}`, bad: true }; }
-      return go("/", { repo: form.get("repo") });
-    }, go("/", { repo: form.get("repo") }));
+      return home;
+    }, gone);
     if (method === "GET" && path === "/backlog") {
       await A.look();
       const here = hereOf(query);
@@ -240,7 +243,7 @@
         await core.openAgent(p.path, p.task, { agent, on: null });
         return done(startedText(p.path).text);
       } catch (e) { return back(String(e?.message ?? e)); }
-    }, go("/", { repo: form.get("repo") })); // not back to /start: that form would come back with its default choices, and a second tap would start with them
+    }, gone); // not back to /start: that form would come back with its default choices, and a second tap would start with them
     return { status: 404, body: link("/", "Home") };
   };
 }
--- a/home/page.js
+++ b/home/page.js
@@ -74,13 +74,15 @@
 
 const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" };
 const hid = (id) => `<input type="hidden" name="id" value="${esc(id)}">`;
+const repoField = (repo) => `<input type="hidden" name="repo" value="${esc(repo)}">`;
 
 // One request under its row: the same things native Home shows (main.js requestBlock), as forms. Every answer is POST /answer with the request's id.
-export function requestBlock(q) {
+// repo: the repository Home shows now, so that the answer comes back to it.
+export function requestBlock(q, repo = "") {
   const head = `<div class="cap"><b>${esc(CAPTION[q.kind] ?? q.kind)}</b>${q.tool ? ` <code>${esc(q.tool)}</code>` : ""}${q.note ? ` ${esc(q.note)}` : ""}</div>`;
   const box = (inner) => `<div class="rq">${head}${inner}</div>`;
   if (q.backend === "hermes") return box(`${q.questions.map((x) => `<div class="q">${esc(x.text)}</div>`).join("")}${note("Answer in your chat channel. A question or a permission prompt can also be answered in the agent's tab.")}`);
-  const form = (inner) => `<form method="post" action="/answer">${hid(q.id)}${inner}</form>`;
+  const form = (inner) => `<form method="post" action="/answer">${hid(q.id)}${repoField(repo)}${inner}</form>`;
   const one = q.questions.length === 1;
   let main;
   if (q.kind === "permission") {
@@ -106,8 +108,8 @@
   dialog("Confirm", "Confirm", "", back, `<div class="pad"><p>${esc(text)}</p><div class="line"><span class="grow"></span>${link(back, "Cancel", "btn secondary")}${post(action, fields, label, "danger")}</div></div>`, "", "small");
 
 // Native Home opens this block with the row's Answer button. A page with no script shows it open.
-export const askUnder = (lane, row) => (row.requests?.length ? `<div class="ask">${row.requests.map((q) => requestBlock(q)).join("")}</div>`
-  : row.reply ? `<div class="ask"><form method="post" action="/reply"><input type="hidden" name="card" value="${esc(row.reply)}"><input type="text" name="text" placeholder="message to the agent"><button>Reply</button></form></div>` : "");
+export const askUnder = (lane, row, repo = "") => (row.requests?.length ? `<div class="ask">${row.requests.map((q) => requestBlock(q, repo)).join("")}</div>`
+  : row.reply ? `<div class="ask"><form method="post" action="/reply"><input type="hidden" name="card" value="${esc(row.reply)}">${repoField(repo)}<input type="text" name="text" placeholder="message to the agent"><button>Reply</button></form></div>` : "");
 
 function rowHtml(view, lane, row) {
   const acts = `<span class="acts">${view.actions ? view.actions(lane, row) : ""}${out(row.url, row.urlLabel ?? "Open on GitHub")}</span>`, under = view.under ? view.under(lane, row) : "";
--- a/home/AGENTS.md
+++ b/home/AGENTS.md
@@ -13,4 +13,6 @@
 
 `POST /reply` sends a Full access run's card id and the text; the server finds the run again in its own data and runs `muster reply`. A POST never trusts a path, a command or an argument list from a form: it sends an id, and the server finds the object again in its own data. Every value in the HTML passes through `esc`. Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help`.
 
+The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same.
+
 Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>]` writes the launchd agent `com.forge.home` (macOS) and prints the `tailscale serve` command for other devices; `--remove` takes it out. After a change under `home/` or to `load.js` or `model.js`, the running server still has the old code: `launchctl kickstart -k gui/$(id -u)/com.forge.home`. Test: `bash scripts/install-home.test.sh`.
```

Both confirm pages (an answer, and Archive) need two parts: the hidden `repo` field, and `back`, which is the Cancel address. With one of them missing, the next tap loses the repository again. A form with no `repo` still goes to `/`, as the old reply test checks.

**Step 3. Run the Verify command again.** Every test passes. In a sandbox with no local port, three tests of `home/server.test.js` are skipped; that is correct. Do not commit, unless your own instructions say so.

**Verify:** `node --test home/answer.test.js home/reply.test.js home/server.test.js`

## Task 2
**A start that fails gives the filled form back (#423)**

**Exists because:** without it, one error (no window, `gh` down, no title) empties the title and the brief and sets the way, the mode and the agent back to the defaults, so the second tap starts work the person did not choose.

**Model:** sonnet

**Files:** `home/server.js`, `home/page.js`, `home/AGENTS.md`, `docs/learnings.md`, `home/start.test.js`, `home/server.test.js`.

**Interfaces:** Takes `act(fn, refuse)` and `go(path, params)` from `home/server.js` (both are there now). GET `/start` reads `from`, `issue`, `draft`, `title`, `brief`, `also`, `way`, `mode` and `agent` from the address. `startPage(view)` in `home/page.js` takes a new optional field `typed` with those raw values.

**What to know first:** Web Home is Home in a browser: `home/server.js` (the server, `createApp`) and `home/page.js` (the HTML). The page has no script, and every button is a form. Read `home/AGENTS.md` before you start. `home/fake.js` gives the tests a fake core and one repository, `/r/forge`. Follow the pattern of the old `back()` in POST `/start`: a redirect to GET `/start` with values in the address. Node refuses a request when its address and headers pass 16,384 bytes (error 431), and the form can be 65,536 bytes. So when the address is longer than 8,000 characters, the POST answers with the form itself: it calls the same GET `/start` code. Do not keep the text in the server's memory: web Home keeps no page state.

To apply a diff below, save it to a file in your temp folder and run `git apply <file>` from the repository root, or make the same edits by hand. Lines that start with `-` go out, and lines that start with `+` come in. The line numbers can be a little off; the text decides.

**Step 1. Write the failing tests.**

```diff
--- a/home/server.test.js
+++ b/home/server.test.js
@@ -177,7 +177,7 @@
   release(); await first;
 });
 
-// #368: a tap refused as busy goes back to the page it came from, repo filter and all.
+// #368: a tap refused as busy goes back to the page it came from, repo filter and all. #423: for Start that is its form, with what it sent.
 test("a tap refused as busy keeps its repository", async () => {
   let release; const held = new Promise((r) => { release = r; });
   const f = fakeCore({}, async (cmd) => { if (cmd === "muster") { await held; return { code: 0 }; } return {}; }); seed(f);
@@ -186,6 +186,6 @@
   while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
   const form = new URLSearchParams("repo=/r/forge&issue=8");
   for (const path of ["/refresh", "/next", "/answer", "/reply", "/archive"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
-  assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/?repo=%2Fr%2Fforge");
+  assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/start?repo=%2Fr%2Fforge&issue=8");
   release(); await first;
 });
--- a/home/start.test.js
+++ b/home/start.test.js
@@ -174,3 +174,45 @@
   assert.equal(f.calls.filter((c) => c.cmd === "git" && c.args.includes("worktree") && c.args.includes("add")).length, 1);
   assert.ok((await page(app)).includes("That was started a moment ago."));
 });
+
+// #423: a start that fails comes back with everything the person typed and picked.
+const noWindow = { openAgent: async () => { throw new Error("no window"); } };
+const typed = { repo: "/r/forge", from: "scratch", title: 'Fix <the> "thing"', brief: "\nLine one\nLine & </textarea>", also: "on", way: "sandboxed", mode: "yolo", agent: "codex" };
+const keepsAll = (b) => {
+  assert.ok(b.includes("no window"));
+  for (const s of ['name="from" id="from-scratch" value="scratch" checked', 'name="title" value="Fix &lt;the&gt; &quot;thing&quot;"', 'name="also" checked',
+    'name="way" value="sandboxed" checked', 'name="mode" value="yolo" checked', 'value="codex" checked']) assert.ok(b.includes(s), s);
+};
+
+test("a failed start keeps the tab, the text and every choice", async () => {
+  const { app } = setup(noWindow);
+  const r = await app(POST("/start", typed));
+  assert.equal(r.status, 303);
+  const b = (await app(rq({ path: "/start", query: new URL(r.headers.location, "http://x").searchParams }))).body;
+  keepsAll(b);
+  assert.ok(b.includes('rows="5">\n\nLine one\nLine &amp; &lt;/textarea&gt;</textarea>')); // a browser drops the first line break after the tag
+});
+
+test("a failed start with a brief too long for an address answers with the form itself", async () => {
+  const { app } = setup(noWindow);
+  const brief = "é".repeat(5000), r = await app(POST("/start", { ...typed, brief }));
+  assert.equal(r.status, 200);
+  keepsAll(r.body);
+  assert.ok(r.body.includes(brief));
+  assert.ok(!(await page(app)).includes("no window")); // the form showed the line
+});
+
+test("GET /start: a value that is no choice gives the default", async () => {
+  const { app } = setup();
+  const b = (await app(GET("/start", { repo: "/r/forge", way: "x", mode: "x", agent: "x" }))).body;
+  for (const s of ['name="way" value="full-access" checked', 'name="mode" value="ask" checked', 'value="claude" checked']) assert.ok(b.includes(s), s);
+});
+
+test("GET /start draws the picked issue when it is past the first 50", async () => {
+  const { f, app } = setup();
+  const one = f.store.get(f.core.issuesKey(null, "/r/forge")).data[0];
+  f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 60 }, (_, i) => ({ ...one, number: i + 1 })) });
+  const b = (await app(GET("/start", { repo: "/r/forge", from: "issue", issue: "60" }))).body;
+  assert.ok(b.includes('name="issue" value="60" checked'));
+  assert.equal(b.split('name="issue"').length - 1, 51);
+});
```

Run the Verify command. Four tests fail: three new ones in `home/start.test.js`, and "a tap refused as busy keeps its repository" in `home/server.test.js`. The new test about a value that is no choice passes already; it must stay green.

**Step 2. Make the change.**

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -5,7 +5,7 @@
 import { nodeAdapter } from "./adapter.js";
 import { esc, link, post, homePage, confirmPage, askUnder, startPage, backlogPage, matchQ } from "./page.js";
 import { answerArgv, replyArgv, confirmOf, musterCmd, archivable, archiveArgv, nextStep, draftStep, designStep, ownsTree, pickAgent, kindFor, canStartRun, wayOf, modeFor,
-  MODES, REFUSED, pausedBranch, withLabels, slugify } from "../herdr/mods/forge/model.js";
+  MODES, WAYS, REFUSED, pausedBranch, withLabels, slugify } from "../herdr/mods/forge/model.js";
 
 // The lock (docs/decisions/2026-12-06-web-home.md). Each control, and the threat it stops:
 // - both ports listen on 127.0.0.1 only (serve). Threat: anyone on the local network taps Release now.
@@ -185,7 +185,9 @@
     if (method === "GET" && path === "/start") {
       const repo = repoOf(query);
       if (!repo) { const body = startPage({ repos: core.repos, said }); said = null; return { status: 200, body }; }
-      const kinds = kindsNow(), def = pickAgent(kinds) ?? CLAUDE;
+      // A start that failed comes back here with what the person typed and picked (POST /start's back). A value that is not a choice gives the default.
+      const sent = Object.fromEntries(query), one = (list, v) => (list.some(([k]) => k === v) ? v : null);
+      const kinds = kindsNow(), def = kinds.find((a) => a.key === sent.agent) ?? pickAgent(kinds) ?? CLAUDE;
       const dl = await core.devLoop(repo.root, null, script);
       const muster = !!core.musterOf(null)?.starts, offer = kinds.some((a) => canStartRun({ muster, kind: kindFor(a.key) }));
       let draft = null, issues = null;
@@ -195,14 +197,21 @@
         let all = A.cache.get(core.issuesKey(null, repo.root))?.data;
         if (all === undefined) all = await core.loadIssues(repo.root, null);
         issues = all ? all.filter((i) => matchQ(i, q)).slice(0, 50) : null;
+        const mine = all?.find((i) => i.number === Number(sent.issue)); // an issue picked after a search can be past the first 50
+        if (mine && !issues.includes(mine)) issues.unshift(mine);
       }
-      const body = startPage({ repo, draft, issues, q, picked: Number(query.get("issue")) || null, kinds, def, offer,
-        way: offer ? wayOf(null, dl?.buildWith ?? null) : "full-access", mode: modeFor(null, dl?.fileMode ?? null), said });
+      const body = startPage({ repo, draft, issues, q, picked: Number(sent.issue) || null, kinds, def, offer, typed: sent,
+        way: offer ? wayOf(one(WAYS, sent.way), dl?.buildWith ?? null) : "full-access", mode: modeFor(one(MODES, sent.mode), dl?.fileMode ?? null), said });
       said = null;
       return { status: 200, body };
     }
+    // Back to the form with every value the person sent. Node refuses an address near 16 KB (431), so a long brief is answered with the form itself, not a redirect.
+    const back = (text) => {
+      said = { text, bad: true };
+      const r = go("/start", Object.fromEntries(form));
+      return r.headers.location.length > MAX_LINK ? app({ ...req, method: "GET", query: form }) : r;
+    };
     if (method === "POST" && path === "/start") return act(async () => {
-      const back = (text) => { said = { text, bad: true }; return go("/start", { repo: form.get("repo"), issue: form.get("issue"), draft: form.get("draft") }); };
       try {
         await A.look();
         const repo = repoOf(form);
@@ -243,12 +252,12 @@
         await core.openAgent(p.path, p.task, { agent, on: null });
         return done(startedText(p.path).text);
       } catch (e) { return back(String(e?.message ?? e)); }
-    }, gone); // not back to /start: that form would come back with its default choices, and a second tap would start with them
+    }, back);
     return { status: 404, body: link("/", "Home") };
   };
 }
 
-const MAX_BODY = 65536;
+const MAX_BODY = 65536, MAX_LINK = 8000;
 
 function handler(app, opts) {
   return async (request, response) => {
--- a/home/page.js
+++ b/home/page.js
@@ -146,7 +146,7 @@
 
 // Start work as a page: the questions of native Home's Start dialog, one POST form. No repo: the list of repositories to pick from.
 export function startPage(view) {
-  const { repo, draft, issues, q = "", picked, kinds, def, offer, way, mode, said, repos = [] } = view;
+  const { repo, draft, issues, q = "", picked, kinds, def, offer, way, mode, said, repos = [], typed = {} } = view; // typed: what a start that failed sent
   if (!repo) return dialog("Start work", "Start work", "pick a repo", "/", `${saidLine(said)}<div class="list fill"><p class="note">Start work in…</p>${repos.map((r) => `<a class="opt" href="${esc("/start?repo=" + encodeURIComponent(r.root))}"><b>${esc(r.root.split("/").pop())}</b><span class="meta">${esc(r.root)}</span></a>`).join("")}</div>`);
   const name = repo.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`, back = "/?repo=" + encodeURIComponent(repo.root);
   let what, search = "";
@@ -154,13 +154,13 @@
   else {
     // The search is its own GET form: its field and button sit inside the POST form and name it with form="sf".
     search = `<form id="sf" method="get" action="/start">${hid("repo", repo.root)}</form>`;
-    const fromIssue = !!picked || !!issues?.length || !!q, now = Date.now(); // a search with no match stays on its tab
+    const fromIssue = typed.from ? typed.from === "issue" : !!picked || !!issues?.length || !!q, now = Date.now(); // a search with no match stays on its tab
     const tab = (v, on) => `<input class="tabr" type="radio" name="from" id="from-${v}" value="${v}"${on ? " checked" : ""}>`;
     const list = issues === null ? note("gh unavailable — the backlog may be stale") : !issues.length ? note("no open issues") : issues.map((i) => radio("issue", i.number, i.number === picked, `<span class="ref">#${esc(i.number)}</span><span class="t"><b>${esc(i.title)}</b></span><span class="meta">${esc(backlogRow(i, now).meta)}</span>`)).join("");
     what = `${tab("issue", fromIssue)}${tab("scratch", !fromIssue)}<div class="tabs"><label for="from-issue">From an issue</label><label for="from-scratch">From scratch</label></div>
 <div class="p-issue fill"><div class="line pad2"><input type="text" name="q" form="sf" value="${esc(q)}" placeholder="search issues"><button class="secondary" form="sf">Search</button></div><div class="list fill">${list}</div></div>
-<div class="p-scratch fill sect" style="border:0"><span class="hint">What is it? One line — this becomes the slug</span><div class="line"><input type="text" name="title"></div><span class="hint">Anything the agent should know (optional)</span><textarea name="brief" rows="5"></textarea>
-<label class="opt"><input type="checkbox" name="also"> Also open an issue so it shows in the backlog if this stalls</label></div>`;
+<div class="p-scratch fill sect" style="border:0"><span class="hint">What is it? One line — this becomes the slug</span><div class="line"><input type="text" name="title" value="${esc(typed.title)}"></div><span class="hint">Anything the agent should know (optional)</span><textarea name="brief" rows="5">\n${esc(typed.brief)}</textarea>
+<label class="opt"><input type="checkbox" name="also"${typed.also === "on" ? " checked" : ""}> Also open an issue so it shows in the backlog if this stalls</label></div>`;
   }
   const ways = WAYS.filter(([k]) => k !== "sandboxed" || offer).map((w) => pick(w, "way", way)).join("");
   const modes = MODES.map((m) => pick(m, "mode", mode)).join("");
--- a/home/AGENTS.md
+++ b/home/AGENTS.md
@@ -13,6 +13,6 @@
 
 `POST /reply` sends a Full access run's card id and the text; the server finds the run again in its own data and runs `muster reply`. A POST never trusts a path, a command or an argument list from a form: it sends an id, and the server finds the object again in its own data. Every value in the HTML passes through `esc`. Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help`.
 
-The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same.
+The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same. A start that fails goes back to its form with every value it sent: in the address, or as the answer itself when the address would be too long for Node.
 
 Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>]` writes the launchd agent `com.forge.home` (macOS) and prints the `tailscale serve` command for other devices; `--remove` takes it out. After a change under `home/` or to `load.js` or `model.js`, the running server still has the old code: `launchctl kickstart -k gui/$(id -u)/com.forge.home`. Test: `bash scripts/install-home.test.sh`.
--- a/docs/learnings.md
+++ b/docs/learnings.md
@@ -751,7 +751,7 @@
 
 ## web-home-busy-redirect (PR #420, 2026-12-08)
 
-- A web Home redirect back to `/start` → GET /start draws the form with the repo's default way, mode and agent, so a second tap starts with choices the person did not pick; send a refused tap to `/?repo=` instead (#423 tracks the other error paths).
+- A web Home redirect back to `/start` → GET /start draws the form with the repo's default way, mode and agent, so a second tap starts with choices the person did not pick; send back every value the form sent. Until #423 was fixed, a refused tap went to `/?repo=` instead; now it goes back to its filled form.
 
 ## one-answer-who-must-act (PR #440, 2026-12-08)
 
```

Why each part is there:

- `\n` right after `<textarea ...>`: a browser drops the first line break there. Without it, a brief that starts with an empty line loses that line.
- `from`: it keeps the From scratch tab open. Without it, the title is on a hidden tab.
- `mine`: an issue that the person picked after a search can be past the first 50 in the list.
- A start refused because another action runs now also comes back to its form. Commit 229111e sent it to Home only because the form came back with default choices (`docs/learnings.md`, web-home-busy-redirect). That reason is gone, so the learning changes too.

**Step 3. Run the Verify command again.** Every test passes. In a sandbox with no local port, three tests of `home/server.test.js` are skipped; that is correct. Do not commit, unless your own instructions say so.

**Verify:** `node --test home/start.test.js home/server.test.js`

## Task 3
**A yes on the confirm page counts only for what that page showed (#367)**

**Exists because:** without it, a person says yes to "It releases 2 changes", the request changes to 3 changes under the same id, and the tap releases 3 with no new question. In the same way, a Merge whose checks fail while the confirm page is open still merges.

**Model:** sonnet

**Files:** `home/server.js`, `herdr/mods/forge/model.js`, `home/AGENTS.md`, `home/answer.test.js`, `herdr/mods/forge/model.test.js`.

**Interfaces:** Takes `gone(text)`, `reload()` (reads the engine's status again), `home.headers.location`, the hidden `repo` field and the test helper `hidden(html, action)`, all there now. The hidden field `confirmed` of POST `/answer` now holds a digest (a short fingerprint of a text), not `1`. A request from `runs()` in `herdr/mods/forge/model.js` gets a new field `checks`: `passed`, `running`, the reason why not, or null. POST `/archive` keeps `confirmed=1`: its page shows no data that can change, and the server checks again that the run can be archived.

**What to know first:** Web Home is Home in a browser: `home/server.js` (the server, `createApp`) and `home/page.js` (the HTML). The page has no script, and every button is a form. Read `home/AGENTS.md` before you start. `home/fake.js` gives the tests a fake core and one repository, `/r/forge`. Follow the pattern of POST `/next` in `home/server.js`: it sends back the step it showed, and refuses when the row now shows another step. Use `createHash` from `node:crypto`, as `show/show.mjs` does. The digest is not a secret and not a lock; the lock is `gate()`. It covers the confirm text (with the checks of a Merge in it), the questions, the choices and the release. The questions are in it because the engine can change the text of an open Merge request and keep its id (`judged()` in `engine/muster/release.py`). The checks are in it because they change under the same id too: the engine keeps them in their own file (`checks_of()` in `engine/muster/decisions.py`), and `muster status` prints them on the request.

To apply a diff below, save it to a file in your temp folder and run `git apply <file>` from the repository root, or make the same edits by hand. Lines that start with `-` go out, and lines that start with `+` come in. The line numbers can be a little off; the text decides.

**Step 1. Write the failing tests.**

```diff
--- a/home/answer.test.js
+++ b/home/answer.test.js
@@ -36,7 +36,7 @@
   assert.equal(r.status, 200);
   assert.ok(r.body.includes("Merge now, as it stands? Nothing is deployed."));
   assert.equal(musters(f).length, 0);
-  const r2 = await app(POST("/answer", "id=rq1&pick=Merge&confirmed=1"));
+  const r2 = await app(POST("/answer", hidden(r.body, "/answer")));
   assert.equal(r2.status, 303);
   assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", "--choice=Merge"]]);
   assert.ok((await app(rq())).body.includes("Merged."));
@@ -134,7 +134,7 @@
   assert.ok(r.body.includes("Merge now, as it stands?"));
   assert.ok(r.body.includes('name="q0" value="Merge"') && r.body.includes('name="q0" value="Send back"'));
   assert.equal(musters(f).length, 0);
-  await app(POST("/answer", "id=rq1&q0=Merge&q0=Send back&confirmed=1"));
+  await app(POST("/answer", hidden(r.body, "/answer")));
   assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", '--choice=["Merge","Send back"]']]);
 });
 
@@ -145,7 +145,7 @@
   assert.equal(r.status, 200);
   assert.ok(r.body.includes("Release now? This moves production"));
   assert.equal(musters(f).length, 0);
-  await app(POST("/answer", "id=rq3&q0=Release now&confirmed=1"));
+  await app(POST("/answer", hidden(r.body, "/answer")));
   assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq3", "--choice=Release now"]]);
 });
 
@@ -178,3 +178,57 @@
   assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
   assert.equal((await app(POST("/archive", hidden(ask, "/archive")))).headers.location, HOME);
 });
+
+// #367: a yes counts only for the request the confirm page showed.
+const release = (n, over = {}) => ({ id: "rq3", kind: "release", backend: "files", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]],
+  release: { branch: "production", changes: Array.from({ length: n }, (_, i) => ({ number: i + 1, sha: "s" + i })) }, ...over });
+
+test("a confirmed answer to a request that changed asks again and runs nothing", async () => {
+  for (const changed of [release(3), release(2, { questions: [{ text: "Release? A check failed." }] }), release(2, { choices: [["Release now", "Later"]] })]) {
+    const { f, app } = setup();
+    setReq(f, release(2));
+    const first = hidden((await app(POST("/answer", "id=rq3&pick=Release now"))).body, "/answer");
+    setReq(f, changed);
+    const r = await app(POST("/answer", first));
+    assert.equal(r.status, 200);
+    assert.ok(r.body.includes(`This request changed. Nothing ran yet. Release now? This moves production and starts the deploy. It releases ${changed.release.changes.length} changes.`));
+    assert.equal(musters(f).length, 0);
+    await app(POST("/answer", hidden(r.body, "/answer")));
+    assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq3", "--choice=Release now"]]);
+  }
+});
+
+test("a confirmed answer runs nothing when the changed request needs no confirm", async () => {
+  const { f, app } = setup();
+  setReq(f, release(2));
+  const fields = hidden((await app(POST("/answer", "id=rq3&pick=Release now"))).body, "/answer");
+  setReq(f, release(2, { release: null }));
+  assert.equal((await app(POST("/answer", fields))).status, 303);
+  assert.equal(musters(f).length, 0);
+  assert.ok((await app(rq())).body.includes("That request changed. Nothing ran. Read it again, then answer."));
+});
+
+test("a Merge whose checks changed after the confirm page asks again, with the checks of now", async () => {
+  // The engine's newest status. The server has not read it yet when the person taps yes: nobody had Home open.
+  let checks = { head: "abc", result: "passed", at: 1 };
+  const status = () => JSON.stringify({ api: 3, runs: [{ card: "c1", repo: "o/forge", clone: "/r/forge", branch: "feat/labels", base: "main", state: "reviewed" }],
+    requests: [{ id: "rq1", kind: "build", run_card: "c1", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], checks, release: null }] });
+  const { f, app } = setup((cmd) => (cmd === "muster" ? { code: 0, stdout: "Merged." } : cmd === "sh" ? { code: 0, stdout: `@@files 0\n${status()}\n` } : {}));
+  await f.core.loadMuster(null, { changed() {} }, true);
+  const ask = (await app(POST("/answer", "id=rq1&pick=Merge"))).body;
+  assert.ok(ask.includes("Merge now, as it stands? Nothing is deployed. Checks: passed."));
+  checks = { head: "abc", result: "the check lint did not pass", at: 2 };
+  const r = await app(POST("/answer", hidden(ask, "/answer")));
+  assert.equal(r.status, 200);
+  assert.ok(r.body.includes("This request changed. Nothing ran yet. Merge now, as it stands? Nothing is deployed. Checks: the check lint did not pass."));
+  assert.equal(musters(f).length, 0);
+  checks = { ...checks, at: 3 }; // a new reading that says the same is no change
+  assert.equal((await app(POST("/answer", hidden(r.body, "/answer")))).status, 303);
+  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", "--choice=Merge"]]);
+});
+
+test("a hand-made confirmed=1 asks, it does not run", async () => {
+  const { f, app } = setup();
+  assert.equal((await app(POST("/answer", "id=rq1&pick=Merge&confirmed=1"))).status, 200);
+  assert.equal(musters(f).length, 0);
+});
--- a/herdr/mods/forge/model.test.js
+++ b/herdr/mods/forge/model.test.js
@@ -555,6 +555,10 @@
   assert.equal(runs(fx("status/hermes.json"), "hermes").runs[0].backend, "hermes");
   const bad = runs(fx("status/unknown-api.json"), "files");
   assert.equal(bad.ok, false); assert.match(bad.error, /surface API 4.*update forge/);
+});
+test("runs: a request keeps what its checks said, without the time of the reading", () => {
+  const of = (checks) => runs({ api: 3, runs: [], requests: [{ id: "r1", run_card: "t_1", checks }] }, "files").requests[0].checks;
+  assert.deepEqual([{ head: "a", result: "running", at: 5 }, null, undefined, "x"].map(of), ["running", null, null, null]);
 });
 test("runs: a raw progress key is cut to its word, an archived run is dropped, only an explicit locked_in is shut in, a blocked card gives its run the reason, garbage is refused", () => {
   const run = { card: "t_1", repo: "me/r", clone: "/r", branch: "feat/x", state: "waiting:1:1764424920", text: "Your decision: question" };
```

Run the Verify command. Five new tests fail: four in `home/answer.test.js` and one in `herdr/mods/forge/model.test.js`. The three old tests that now read the hidden fields pass before and after.

**Step 2. Make the change.**

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -1,10 +1,11 @@
 // Web Home: Home in a browser. A node:http server on 127.0.0.1 that draws the loader core's lanes as HTML. Design: docs/decisions/2026-12-06-web-home.md.
 import http from "node:http";
+import { createHash } from "node:crypto";
 import { fileURLToPath, pathToFileURL } from "node:url";
 import { createLoader, GH_TTL, CLAUDE } from "../herdr/mods/forge/load.js";
 import { nodeAdapter } from "./adapter.js";
 import { esc, link, post, homePage, confirmPage, askUnder, startPage, backlogPage, matchQ } from "./page.js";
-import { answerArgv, replyArgv, confirmOf, musterCmd, archivable, archiveArgv, nextStep, draftStep, designStep, ownsTree, pickAgent, kindFor, canStartRun, wayOf, modeFor,
+import { answerArgv, replyArgv, confirmOf, isMerge, musterCmd, archivable, archiveArgv, nextStep, draftStep, designStep, ownsTree, pickAgent, kindFor, canStartRun, wayOf, modeFor,
   MODES, WAYS, REFUSED, pausedBranch, withLabels, slugify } from "../herdr/mods/forge/model.js";
 
 // The lock (docs/decisions/2026-12-06-web-home.md). Each control, and the threat it stops:
@@ -97,6 +98,7 @@
       return home;
     }, gone);
     if (method === "POST" && path === "/answer") return act(async () => {
+      if (form.has("confirmed")) await reload(); // the confirm page can be open for long: compare its yes with the engine's words of now, not with the last read
       const q = (core.musterOf(null)?.requests ?? []).find((x) => x.id === form.get("id"));
       if (!q) return gone("That request is gone: it was answered or it ended.");
       if (q.backend !== "files") return gone("Answer in your chat channel.");
@@ -111,9 +113,14 @@
         const rows = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows);
         const run = rows.find((r) => (r.requests ?? []).some((x) => x.id === q.id))?.run ?? null;
         const label = [input.picks[0] ?? []].flat().find((v) => confirmOf(q, q.choices[0].indexOf(v), run));
-        if (label != null && form.get("confirmed") !== "1") {
-          const fields = { id: q.id, repo: form.get("repo") ?? "", ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: "1" };
-          return { status: 200, body: confirmPage({ text: confirmOf(q, q.choices[0].indexOf(label), run), action: "/answer", fields, label, back: home.headers.location }) };
+        // The confirm page sends back a digest of what it asked about: a yes counts only for that. A request that changed since is asked again, or runs nothing.
+        const j = label == null ? -1 : q.choices[0].indexOf(label), checks = isMerge(q, j) && q.checks ? ` Checks: ${q.checks}.` : "";
+        const text = label == null ? null : confirmOf(q, j, run) + checks, yes = form.get("confirmed");
+        const now = createHash("sha1").update(JSON.stringify([text, q.questions, q.choices, q.release ?? null])).digest("hex");
+        if (yes !== null && yes !== now && text === null) return gone("That request changed. Nothing ran. Read it again, then answer.");
+        if (text !== null && yes !== now) {
+          const fields = { id: q.id, repo: form.get("repo") ?? "", ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: now };
+          return { status: 200, body: confirmPage({ text: yes === null ? text : `This request changed. Nothing ran yet. ${text}`, action: "/answer", fields, label, back: home.headers.location }) };
         }
       }
       const a = answerArgv(q, input);
--- a/herdr/mods/forge/model.js
+++ b/herdr/mods/forge/model.js
@@ -198,6 +198,7 @@
     backend, id: q.id, kind: q.kind, run_card: q.run_card, // run_card: the run's card. `card` is a permission's {command, why}, not an id
     questions: list(q.questions).map((x) => ({ text: String(x?.text ?? ""), multi: !!x?.multi, hints: list(x.options).map((o) => String(o?.description ?? "")) })),
     choices: list(q.choices), actions: q.actions ?? null, recommended: q.recommended ?? null, card: q.card ?? null, tool: q.tool?.name ?? null, note: q.note ?? null,
+    checks: str(q.checks?.result), // what GitHub's checks said at the engine's last reading: "passed", "running", or why not. Its time is left out: it changes with each reading
     release: q.release && typeof q.release === "object" ? { ask: str(q.release.ask), branch: str(q.release.branch), changes: list(q.release.changes) } : null,
   }));
   const needed = list(status.reviews).filter((v) => v?.kind === "design-needed" && str(v.card) && str(v.repo) && Number.isInteger(v.issue)).map((v) => ({ backend, card: v.card, run_card: str(v.run_card), repo: v.repo, issue: v.issue, title: str(v.title) ?? "" }));
--- a/home/AGENTS.md
+++ b/home/AGENTS.md
@@ -13,6 +13,6 @@
 
 `POST /reply` sends a Full access run's card id and the text; the server finds the run again in its own data and runs `muster reply`. A POST never trusts a path, a command or an argument list from a form: it sends an id, and the server finds the object again in its own data. Every value in the HTML passes through `esc`. Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help`.
 
-The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same. A start that fails goes back to its form with every value it sent: in the address, or as the answer itself when the address would be too long for Node.
+The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same. A start that fails goes back to its form with every value it sent: in the address, or as the answer itself when the address would be too long for Node. A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs. The digest covers what the person saw; a tap with `confirmed` reads the engine again before it compares.
 
 Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>]` writes the launchd agent `com.forge.home` (macOS) and prints the `tailscale serve` command for other devices; `--remove` takes it out. After a change under `home/` or to `load.js` or `model.js`, the running server still has the old code: `launchctl kickstart -k gui/$(id -u)/com.forge.home`. Test: `bash scripts/install-home.test.sh`.
```

Why each part is there:

- **Ask again, or stop.** A changed request that still needs a yes is asked again, with the new text. A changed request that no longer needs a yes runs nothing, and Home says so.
- **The checks are in the confirm text.** The person sees them before the yes, and sees what changed when the page asks again. The digest covers the confirm text, so it covers the checks too. Only a Merge shows them: they are the checks of its pull request.
- **The time of the reading is left out.** The engine writes a new time about each minute. With the time in the digest, each slow tap would be asked again for nothing.
- **`reload()` before the compare.** While only the confirm page is open, nothing makes the server read the engine. Without this line, the server would compare the yes with its own old data and miss the failed check. If the read fails, the server compares with the last data it has, as it did before.
- **The request's `run` field is not in the digest.** The engine writes it once, when it makes the request, and never changes it under the same id. The part that the person sees, what the base branch deploys, is in the confirm text.
- **Native Home does not change.** `confirmOf()` is shared with it, so the checks are added in `home/server.js` and not in `confirmOf()`.

**Step 3. Run the Verify command again.** Every test passes. In a sandbox with no local port, three tests of `home/server.test.js` are skipped; that is correct. Do not commit, unless your own instructions say so.

**Verify:** `node --test home/answer.test.js herdr/mods/forge/model.test.js`

## Task 4
**Backlog refreshes each minute, and so does Home when it has no field to fill in (#433)**

**Exists because:** without it, an open page shows old work until somebody reloads it. The simple way, one tag on every page, would empty a half-typed note or search.

**Model:** sonnet

**Files:** `home/server.js`, `home/page.js`, `home/AGENTS.md`, `home/server.test.js`, `home/backlog.test.js`.

**Interfaces:** `layout(title, body, head)` and `dialog(..., cls, meta)` in `home/page.js` take an optional HTML part for the page head. `homePage(view)` takes a new optional field `framed`. GET `/` takes `auto=1`: the page loaded itself again. `backlogPage(view)` takes a new optional field `find`, and GET `/backlog` takes `find=1`: the page with the search box, which does not refresh.

**What to know first:** Web Home is Home in a browser: `home/server.js` (the server, `createApp`) and `home/page.js` (the HTML). The page has no script, and every button is a form. Read `home/AGENTS.md` before you start. `home/fake.js` gives the tests a fake core and one repository, `/r/forge`. The human decided: "Refresh Backlog. Refresh Home only when it shows no text box." Follow the pattern of `frame=1` in GET `/`: a page that maybe nobody reads does not show or use up `said`, the one-time result line. Start and the confirm page use `dialog` too, so the tag must not be in `layout` or `dialog` by default. Backlog has a search box today, and a reload would empty a half-typed search. So the plain Backlog page gets a Search link in place of the box, and the link opens the box on `/backlog?...&find=1`, which has no tag.

To apply a diff below, save it to a file in your temp folder and run `git apply <file>` from the repository root, or make the same edits by hand. Lines that start with `-` go out, and lines that start with `+` come in. The line numbers can be a little off; the text decides.

**Step 1. Write the failing tests.**

```diff
--- a/home/server.test.js
+++ b/home/server.test.js
@@ -189,3 +189,47 @@
   assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/start?repo=%2Fr%2Fforge&issue=8");
   release(); await first;
 });
+
+// #433: Home loads itself again each minute, but not while it shows a field the person can type or tick in: the new page would be empty.
+const tag = (b) => /<meta http-equiv="refresh" content="([^"]*)">/.exec(b)?.[1];
+test("Home refreshes only when it shows no field to fill in", async () => {
+  const f = fakeCore(); seed(f);
+  const app = mk(f), files = f.store.get("forge.muster.").files, req = files.requests[0];
+  const home = async (q = "repo=/r/forge") => (await app(rq({ query: new URLSearchParams(q) }))).body;
+  assert.equal(tag(await home()), undefined); // the note field of a request
+  files.requests = [{ ...req, questions: [{ text: "A?" }, { text: "B?" }], choices: [["x"], ["y"]], actions: null }];
+  const ticks = await home();
+  assert.ok(ticks.includes('type="radio"') && !ticks.includes('type="text"'));
+  assert.equal(tag(ticks), undefined);
+  files.requests = [];
+  assert.equal(tag(await home()), "60;url=/?repo=%2Fr%2Fforge&amp;auto=1");
+  assert.equal(tag(await home("repo=/r/forge&frame=1")), undefined); // behind a window
+  files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", title: "Full", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main" });
+  const reply = await home();
+  assert.ok(reply.includes('action="/reply"'));
+  assert.equal(tag(reply), undefined);
+});
+
+test("Home with no repository refreshes too", async () => {
+  const f = fakeCore(); f.core.loaded = true;
+  assert.equal(tag((await mk(f)(rq())).body), "60;url=/?auto=1");
+});
+
+test("a page that loaded itself again does not use up the one-time line", async () => {
+  const f = fakeCore(); seed(f);
+  const app = mk(f);
+  await app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=zz") }));
+  assert.ok(!(await app(rq({ query: new URLSearchParams("auto=1") }))).body.includes("That request is gone"));
+  assert.ok((await app(rq())).body.includes("That request is gone"));
+});
+
+test("Start and the confirm page do not refresh", async () => {
+  const f = fakeCore(); seed(f);
+  const app = mk(f);
+  for (const q of ["repo=/r/forge", "repo=/r/forge&draft=web-home"]) assert.equal(tag((await app(rq({ path: "/start", query: new URLSearchParams(q) }))).body), undefined);
+  const ask = await app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Merge") }));
+  assert.ok(ask.body.includes("Merge now, as it stands?"));
+  assert.equal(tag(ask.body), undefined);
+  f.core.repos.push({ ...f.core.repos[0], root: "/r/other" });
+  assert.equal(tag((await app(rq({ path: "/start" }))).body), undefined); // the list of repositories
+});
--- a/home/backlog.test.js
+++ b/home/backlog.test.js
@@ -61,3 +61,26 @@
   const r = await createApp({ core: f.core, A: f.A, auto: false })(GET(""));
   assert.equal(r.status, 303);
 });
+
+// #433: with no address in the tag, the browser loads the same address again: the labels and the search stay.
+const tag = '<meta http-equiv="refresh" content="60">';
+test("Backlog refreshes each minute, and has no field that a reload can empty", async () => {
+  const app = setup();
+  for (const q of ["repo=/r/forge", "repo=/r/forge&label=bug&q=alp"]) {
+    const b = (await app(GET(q))).body;
+    assert.ok(b.includes(tag), q);
+    assert.ok(!/<textarea|<input type="(?:text|radio|checkbox)"/.test(b), q);
+  }
+});
+
+test("Search on Backlog opens the box on a page that does not refresh, and keeps the labels and the search", async () => {
+  const app = setup(), b = (await app(GET("repo=/r/forge&label=bug&q=alp"))).body;
+  const to = /<a href="([^"]*)" class="btn secondary">Search: alp<\/a>/.exec(b)[1].replace(/&amp;/g, "&");
+  const box = (await app(GET(to.split("?")[1]))).body;
+  assert.ok(!box.includes('http-equiv="refresh"'));
+  assert.ok(box.includes('<input type="text" name="q" value="alp" placeholder="search issues" autofocus>'));
+  assert.ok(box.includes('<input type="hidden" name="label" value="bug">'));
+  assert.ok(!box.includes('name="find"')); // the search goes back to the page that refreshes
+  assert.ok(box.includes("Alpha") && !box.includes("Beta"));
+  assert.ok((await app(GET("repo=/r/forge"))).body.includes('class="btn secondary">Search</a>'));
+});
```

Run the Verify command. Five tests fail: three in `home/server.test.js` and the two new ones in `home/backlog.test.js`. "Start and the confirm page do not refresh" passes already; it guards against the tag in the wrong place.

**Step 2. Make the change.**

```diff
--- a/home/server.js
+++ b/home/server.js
@@ -82,12 +82,13 @@
     if (method === "GET" && path === "/") {
       await A.look();
       let here = hereOf(query);
-      const framed = query.get("frame") === "1"; // Home behind a window (page.js dialog): nobody reads it, so it must not use up the one-time line
+      // Home behind a window (page.js dialog), or a page that loaded itself again (its refresh tag): maybe nobody reads it, so it must not use up the one-time line.
+      const framed = query.get("frame") === "1", quiet = framed || query.get("auto") === "1";
       if (auto && Date.now() - last > GH_TTL) refresh(here);
       if (auto && !core.loaded) { await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]); here = hereOf(query); }
       core.homeIssues(call, () => here);
-      const body = homePage({ ...core.homeLanes(here), actions: actions(here), under: (lane, row) => askUnder(lane, row, here?.root ?? ""), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), said: framed ? null : said });
-      if (!framed) said = null;
+      const body = homePage({ ...core.homeLanes(here), actions: actions(here), under: (lane, row) => askUnder(lane, row, here?.root ?? ""), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), framed, said: quiet ? null : said });
+      if (!quiet) said = null;
       return { status: 200, body };
     }
     if (method === "POST" && path === "/refresh") return act(async () => {
@@ -186,7 +187,7 @@
       let all = A.cache.get(core.issuesKey(null, here.root))?.data;
       if (all === undefined) { await core.loadIssues(here.root, null); all = A.cache.get(core.issuesKey(null, here.root))?.data; }
       const issues = all ?? [], picked = query.getAll("label"), q = query.get("q") ?? "";
-      const body = backlogPage({ here, issues, shown: withLabels(issues, picked).filter((i) => matchQ(i, q)), picked, q, up: A.up(), now: Date.now(), stale: !all });
+      const body = backlogPage({ here, issues, shown: withLabels(issues, picked).filter((i) => matchQ(i, q)), picked, q, up: A.up(), now: Date.now(), stale: !all, find: query.get("find") === "1" });
       return { status: 200, body };
     }
     if (method === "GET" && path === "/start") {
--- a/home/page.js
+++ b/home/page.js
@@ -65,8 +65,10 @@
 @media(max-width:520px){.dlg{inset:0;transform:none;width:auto;height:auto;border:0;border-radius:0;overflow-y:auto}.dlg .fill{flex:none}.dlg .list{max-height:45dvh}.list .opt .meta{display:none}.dense>.meta{display:none}.row.dense{padding:6px 8px}.t{white-space:normal}.bar{padding:10px 12px}.opt{flex-wrap:wrap}.opt .hint{flex-basis:100%;padding-left:21px}}
 @media(pointer:coarse){body{font-size:15px}button,.btn{height:36px;padding:0 12px;font-size:14px}.icon{width:36px;padding:0}.row.dense{min-height:44px}.meta,.sub,.ref,.cap,code{font-size:12px}.sec,.note,.said,.foot,.opt .hint{font-size:13px}input[type=text],textarea{height:36px;font-size:16px}textarea{height:auto}.pop .opt{padding:9px 10px;font-size:14px}.chip{padding:6px 10px;font-size:13px}}`;
 
-export const layout = (title, body) =>
-  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;
+// The tag that loads a page again after a minute (no script). A page where the person types or ticks must not have it: the new page is empty.
+const again = (url = "") => `<meta http-equiv="refresh" content="60${url ? `;url=${esc(url)}` : ""}">`;
+export const layout = (title, body, head = "") =>
+  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">${head}<title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;
 // The bar at the top of every page: the title, a small line beside it, and its buttons at the right (right is HTML).
 const bar = (title, sub, right = "") => `<header class="bar"><h1>${esc(title)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}</header>`;
 const note = (text) => `<p class="note">${esc(text)}</p>`;
@@ -101,7 +103,7 @@
 }
 
 // A window over Home, as native Home's Start dialog is: Home sits behind it in a frame that takes no clicks, and a click beside the window goes back.
-const dialog = (title, head, sub, back, inner, right = "", cls = "") => layout(title, `<iframe class="back" src="${esc(back + (back.includes("?") ? "&" : "?") + "frame=1")}" tabindex="-1" aria-hidden="true"></iframe><a class="shade" href="${esc(back)}" aria-label="Cancel"></a><div class="dlg${cls ? " " + cls : ""}"><header class="bar"><h1>${esc(head)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}${link(back, "✕", "btn secondary")}</header>${inner}</div>`);
+const dialog = (title, head, sub, back, inner, right = "", cls = "", meta = "") => layout(title, `<iframe class="back" src="${esc(back + (back.includes("?") ? "&" : "?") + "frame=1")}" tabindex="-1" aria-hidden="true"></iframe><a class="shade" href="${esc(back)}" aria-label="Cancel"></a><div class="dlg${cls ? " " + cls : ""}"><header class="bar"><h1>${esc(head)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}${link(back, "✕", "btn secondary")}</header>${inner}</div>`, meta);
 
 // The page that asks before an answer that cannot be taken back. Nothing has run when it is drawn.
 export const confirmPage = ({ text, action, fields, label, back }) =>
@@ -170,7 +172,8 @@
 }
 
 // The Backlog view: every open issue of one repository, with search, label chips and Start.
-export function backlogPage({ here, issues, shown, picked, q, up, now, stale = false }) {
+// find: the page with the search box, which must not load itself again. The plain page has a link to it in place of the box.
+export function backlogPage({ here, issues, shown, picked, q, up, now, stale = false, find = false }) {
   const name = here.root.split("/").pop(), hid = (k, v) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`;
   const href = (labels) => "/backlog?" + [["repo", here.root], ...(q ? [["q", q]] : []), ...labels.map((l) => ["label", l])].map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
   const chips = labelCounts(issues).map(([n, c]) => link(href(picked.includes(n) ? picked.filter((p) => p !== n) : [...picked, n]), `${n} ${c}`, picked.includes(n) ? "chip on" : "chip")).join(" ");
@@ -181,9 +184,9 @@
     return `<div class="row">${ref}<span class="two"><span class="t">${esc(r.title)}</span><span class="meta">${esc(r.meta)}</span></span><span class="acts">${start}</span></div>`;
   }).join("");
   const empty = !issues.length ? note("No open issues.") : !shown.length ? note("No issue matches.") : "";
-  const search = `<form method="get" action="/backlog" style="flex:0 1 300px;min-width:140px">${hid("repo", here.root)}${picked.map((l) => hid("label", l)).join("")}<input type="text" name="q" value="${esc(q)}" placeholder="search issues"><button class="secondary">Search</button></form>`;
+  const search = !find ? link(href(picked) + "&find=1", q ? `Search: ${q}` : "Search", "btn secondary") : `<form method="get" action="/backlog" style="flex:0 1 300px;min-width:140px">${hid("repo", here.root)}${picked.map((l) => hid("label", l)).join("")}<input type="text" name="q" value="${esc(q)}" placeholder="search issues" autofocus><button class="secondary">Search</button></form>`;
   return dialog(`Backlog · ${name}`, "Backlog", name, "/?repo=" + encodeURIComponent(here.root), `
-${chips ? `<div class="chips"><span class="caps">LABELS</span>${chips}</div>` : ""}<main class="bl list fill" style="padding-top:8px">${stale ? note("gh unavailable — the backlog may be stale") : ""}${rows}${empty}</main>`, search, "wide");
+${chips ? `<div class="chips"><span class="caps">LABELS</span>${chips}</div>` : ""}<main class="bl list fill" style="padding-top:8px">${stale ? note("gh unavailable — the backlog may be stale") : ""}${rows}${empty}</main>`, search, "wide", find ? "" : again());
 }
 
 export function homePage(view) {
@@ -199,5 +202,6 @@
     ...view.lanes.map((lane) => laneHtml(view, lane)),
     "</main>",
   ];
-  return layout("Forge", body.join(""));
+  const html = body.join(""), fields = /<textarea|<input type="(?:text|radio|checkbox)"/.test(html);
+  return layout("Forge", html, view.framed || fields ? "" : again("/?" + (here ? `repo=${encodeURIComponent(here.root)}&` : "") + "auto=1"));
 }
--- a/home/AGENTS.md
+++ b/home/AGENTS.md
@@ -13,6 +13,6 @@
 
 `POST /reply` sends a Full access run's card id and the text; the server finds the run again in its own data and runs `muster reply`. A POST never trusts a path, a command or an argument list from a form: it sends an id, and the server finds the object again in its own data. Every value in the HTML passes through `esc`. Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help`.
 
-The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same. A start that fails goes back to its form with every value it sent: in the address, or as the answer itself when the address would be too long for Node. A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs. The digest covers what the person saw; a tap with `confirmed` reads the engine again before it compares.
+The server keeps no page state between taps. So each form sends `repo`, the repository it was drawn for, and each way back to Home (a redirect, a refusal, Cancel) names it again. A new form does the same. A start that fails goes back to its form with every value it sent: in the address, or as the answer itself when the address would be too long for Node. A confirm page sends back a digest of the request it asked about (`confirmed`); when the request changed since, nothing runs. The digest covers what the person saw; a tap with `confirmed` reads the engine again before it compares. Home and Backlog load themselves again each minute (a `refresh` tag), but never while the page shows a field to type or tick in: a reload would empty it. So Backlog has a Search link, and its box is on `/backlog?...&find=1`, which has no tag. Never put the tag on Start or on a confirm page.
 
 Always on: `scripts/install-home.sh [--allow <tailscale login>] [--port <n>] [--name <tailnet name>]` writes the launchd agent `com.forge.home` (macOS) and prints the `tailscale serve` command for other devices; `--remove` takes it out. After a change under `home/` or to `load.js` or `model.js`, the running server still has the old code: `launchctl kickstart -k gui/$(id -u)/com.forge.home`. Test: `bash scripts/install-home.test.sh`.
```

Why it is done this way:

- Home looks for a field in its own finished HTML, so a field that a later change adds is covered too. Text from people cannot trick it: `esc()` turns `<` into `&lt;`.
- Radio buttons and tick boxes count too. A request with several questions has no text box, and a refresh would clear a half-made answer.
- `auto=1` keeps a second open device from taking the result line of the person who tapped.
- The Backlog tag has no address, so the browser loads the same address again and keeps the labels and the search. Backlog's data comes from the cache; Home, in the frame behind Backlog, loads the new issues at the same time. So a new issue shows at the next reload after that, and Backlog can be about two minutes behind.
- **The search box is on its own page.** The human said to refresh Backlog, and typed text must not be lost. This does both. It costs little: the person taps Search in place of the box, and `autofocus` puts the cursor in it. A phone can need one more tap to open its keyboard. The search form does not send `find`, so its result is the page that refreshes. A page with a script could keep the text, but web Home has no script.

**Step 3. Run the Verify command again.** Every test passes. In a sandbox with no local port, three tests of `home/server.test.js` are skipped; that is correct. Do not commit, unless your own instructions say so.

**Verify:** `node --test home/server.test.js home/backlog.test.js`

## Not in this plan

- **The search on the Start page.** It is its own form, so a search clears what the person typed or picked before it. It is not an error path, and the design does not name it. One form for both would make the Enter key in the title field search instead of start.
- **A real browser check.** No port opens in the sandbox. The human can check once: open Home with no request on it, wait one minute, and see it load again. Then open Backlog, tap Search, and see the cursor in the box.
- **The running server keeps the old code.** After the merge, run `launchctl kickstart -k gui/$(id -u)/com.forge.home`.
