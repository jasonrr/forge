# Web Home: a page for one track

**Goal:** a click on a track row in web Home opens a page that shows the track: what it waits on, its requests, its next step and Pause, its design, plan, pull request and issues, its agents and its last commits.

**Design:** `docs/decisions/2026-12-12-web-home-track-page.md`

**Branch:** `feat/web-home-track-page`

**Verify the whole feature:** `node --test home/*.test.js && node --test herdr/mods/forge/load.test.js herdr/mods/forge/model.test.js && bash hooks/glossary.test.sh`

Followed: `docs/decisions/2026-12-06-web-home.md` (the lock; no script in a page; `load.js` loads, `home/` draws), `docs/decisions/2026-12-11-web-home-keeps-its-place.md` (each form says where to go back), `docs/learnings.md` lines 479 (no second agent in a worktree a run owns), 526 and 552 (failing output first; each task stands alone). Patterns: `loadDoc`, `fetchIssues`, `fetchPrBody` in `herdr/mods/forge/main.js` for what is read; `POST /next` in `home/server.js` for Pause; `show/THIRD_PARTY_NOTICES.md` for copied code.

## Task 1
**Markdown as safe HTML**

**Exists because:** without it the design, the plan and the pull request text show as raw Markdown, and the human chose formatted text. A renderer that lets HTML or a `javascript:` link through could tap Release now from text that an agent wrote.

**Model:** sonnet

**Files:** new `home/vendor/markdown-it.cjs`, `home/vendor/markdown-it.LICENSE`, `home/markdown.js`, `home/markdown.test.js`; `hooks/glossary.test.sh`. **Gives:** `markdown(text)`, a string of safe HTML; null gives `""`.

The code below ran in a scratch copy of `origin/main` at 62f6d70 and its tests passed. Save each diff to a file in a new empty folder outside the worktree and apply it with `git apply <file>`. If a hunk does not apply, because `main` moved, make the same change by hand and keep its meaning. Read `AGENTS.md` and `home/AGENTS.md` first. Paste the failing test output in your report before you write the code that makes it pass.

1. Get the package, in a new empty folder outside the worktree: `npm pack markdown-it@14.3.3 --ignore-scripts`, then `tar xzf markdown-it-14.3.3.tgz`. The human approved this copy. If the package cannot be fetched, stop and report it; do not write the file by hand. Copy `package/dist/markdown-it.min.js` to `home/vendor/markdown-it.cjs` and `package/LICENSE` to `home/vendor/markdown-it.LICENSE`, both unchanged. `shasum -a 256 home/vendor/markdown-it.cjs` must print `494ba53db1aac9f676317dda7062bd9545b5f0bbe3f12b0ab1ab4f813825cfb0`. Another value: stop and report it. Forge has no install step, so the file is in the repository and no `package.json` changes.
2. In `hooks/glossary.test.sh`, add `':!home/vendor'` to the `SKIP` list, after `':!scripts/renames'`. The check reads every file, and the copied file holds a retired word that is not ours to rename. Print no line of that file: each is very long.
3. Write the test and see it fail:

~~~~diff
diff --git a/home/markdown.test.js b/home/markdown.test.js
new file mode 100644
index 0000000..27bcb58
--- /dev/null
+++ b/home/markdown.test.js
@@ -0,0 +1,25 @@
+import { test } from "node:test";
+import assert from "node:assert/strict";
+import { markdown } from "./markdown.js";
+
+test("headings, lists and tables become HTML", () => {
+  const h = markdown("# Title\n\n- one\n\n| a | b |\n|---|---|\n| 1 | 2 |\n");
+  for (const s of ["<h1>Title</h1>", "<li>one</li>", "<table>", "<td>1</td>"]) assert.ok(h.includes(s), s);
+});
+
+test("HTML in the text stays text", () => {
+  const h = markdown('<script>alert(1)</script>\n\n<form action="/answer"><button>Go</button></form>\n\nx <img src=x onerror=alert(1)>');
+  for (const s of ["<script", "<form", "<button", "<img"]) assert.ok(!h.includes(s), s);
+  assert.ok(h.includes("&lt;script&gt;"));
+});
+
+test("only an http link is a link, and it opens a new tab", () => {
+  const h = markdown("[a](javascript:alert(1)) [b](JaVaScRiPt:alert(1)) [c](data:text/html,x) [d](/archive) <javascript:alert(1)>");
+  assert.ok(!h.includes("<a "), h);
+  assert.ok(markdown("[ok](https://example.com/x)").includes('<a href="https://example.com/x" target="_blank" rel="noreferrer">ok</a>'));
+});
+
+test("a picture is not loaded, and no text is an empty page", () => {
+  assert.ok(!markdown("![p](https://example.com/x.png)").includes("<img"));
+  assert.equal(markdown(null), "");
+});
~~~~

4. Write the code:

~~~~diff
diff --git a/home/markdown.js b/home/markdown.js
new file mode 100644
index 0000000..849e661
--- /dev/null
+++ b/home/markdown.js
@@ -0,0 +1,13 @@
+// Markdown as HTML for the Track page. The one text in home/ that does not pass through esc (page.js): an agent or a pull request wrote it, and a link or a
+// button that works in Home's own page could tap Release now. So: no HTML from the text (html: false), no pictures, and only http(s) links, in a new tab.
+import { createRequire } from "node:module";
+const MarkdownIt = createRequire(import.meta.url)("./vendor/markdown-it.cjs"); // markdown-it 14.3.3, dist/markdown-it.min.js, unchanged (MIT: vendor/markdown-it.LICENSE)
+
+const md = new MarkdownIt({ html: false }).disable("image");
+md.validateLink = (url) => /^https?:\/\//i.test(url);
+md.renderer.rules.link_open = (tokens, i, options, _env, self) => {
+  tokens[i].attrSet("target", "_blank"); tokens[i].attrSet("rel", "noreferrer");
+  return self.renderToken(tokens, i, options);
+};
+
+export const markdown = (text) => md.render(String(text ?? ""));
~~~~

**Verify:** `node --test home/markdown.test.js && bash hooks/glossary.test.sh home`

## Task 2
**The loader reads one track**

**Exists because:** the page needs the file, the pull request text, the issues and the commits, and `home/AGENTS.md` says a rule about loading goes in `load.js`, not in `home/`. Native Home's own copies sit in `main.js`, tied to its editor, and stay there.

**Model:** haiku

**Files:** `herdr/mods/forge/load.js`, `herdr/mods/forge/load.test.js`. **Gives:** `core.trackDetail(t, tab)`, a Promise of `{ text, issues, log, error }`. `t` is a track row's `item` (it has `path`, `root`, `on`, `design`, `plan`, `pr`, `issues`); `tab` is `design`, `plan`, `pr` or `issues`. `text` is the file or the description, or null. `issues` is a list of `{ number, title, url, state }` or `{ number, failed: true, url }`; a number that is a pull request is left out. `log` is a list of `{ hash, when, subject }`, or null when git failed. `error` is a sentence or null.

The code below ran in a scratch copy of `origin/main` at 62f6d70 and its tests passed. Save each diff to a file in a new empty folder outside the worktree and apply it with `git apply <file>`. If a hunk does not apply, because `main` moved, make the same change by hand and keep its meaning. Read `AGENTS.md` and `home/AGENTS.md` first. Paste the failing test output in your report before you write the code that makes it pass.

1. Add the tests at the end of `load.test.js` and see them fail:

~~~~diff
diff --git a/herdr/mods/forge/load.test.js b/herdr/mods/forge/load.test.js
index e6fee23..6ccd365 100644
--- a/herdr/mods/forge/load.test.js
+++ b/herdr/mods/forge/load.test.js
@@ -395,3 +395,27 @@ test("openAgent gives back the adapter's result, and its failure", async () => {
   const bad = fake(undefined, { openAgent: async () => { throw new Error("no window"); } });
   await assert.rejects(createLoader(bad.A).openAgent("/w", "hello", { agent }), /no window/);
 });
+
+// The Track page of web Home (docs/decisions/2026-12-12-web-home-track-page.md).
+test("trackDetail: reads only the open tab, and the last commits", async () => {
+  const log = "a1b2c3d\t2 hours ago\tAdd a\ttab\nb2c3d4e\t3 days ago\tStart\n";
+  const f = fake((cmd, args) => (cmd === "git" ? ok(log) : args[0] === "pr" ? ok({ body: "Full text" }) : args[2] === "8" ? bad : args[2] === "6" ? ok({ number: 6, title: "A PR", url: "https://github.com/o/r/pull/6", state: "OPEN" }) : ok({ number: 5, title: "Five", url: "https://github.com/o/r/issues/5", state: "OPEN" })), { readText: async (p) => "text of " + p });
+  const L = createLoader(f.A), t = { path: "/w/x", root: "/r", on: null, design: "docs/decisions/x.md", plan: null, pr: { number: 9, body: "#5" }, issues: [5, 6, 8] };
+  L.repos = [{ root: "/r", on: null, data: { nwo: "o/r" } }];
+  const d = await L.trackDetail(t, "design");
+  assert.equal(d.text, "text of /w/x/docs/decisions/x.md");
+  assert.deepEqual(d.log, [{ hash: "a1b2c3d", when: "2 hours ago", subject: "Add a\ttab" }, { hash: "b2c3d4e", when: "3 days ago", subject: "Start" }]);
+  assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 0);
+  const p = await L.trackDetail(t, "plan");
+  assert.equal(p.text, null); assert.equal(p.error, null);
+  assert.equal((await L.trackDetail(t, "pr")).text, "Full text");
+  assert.ok(f.store.has("forge.gh.prbody::/r:9"));
+  assert.deepEqual((await L.trackDetail(t, "issues")).issues.map((i) => [i.number, !!i.failed, i.url]), [[5, false, "https://github.com/o/r/issues/5"], [8, true, "https://github.com/o/r/issues/8"]]); // #6 is a pull request
+});
+
+test("trackDetail: says what it could not read", async () => {
+  const L = createLoader(fake(() => bad).A), t = { path: "/w/x", root: "/r", on: null, design: "d.md", plan: null, pr: { number: 9 }, issues: [] };
+  const d = await L.trackDetail(t, "design");
+  assert.equal(d.text, null); assert.match(d.error, /^can't read d\.md: no file/); assert.equal(d.log, null);
+  assert.equal((await L.trackDetail(t, "pr")).error, "couldn't load the description");
+});
~~~~

2. Write the method:

~~~~diff
diff --git a/herdr/mods/forge/load.js b/herdr/mods/forge/load.js
index 9f4cf8c..2095685 100644
--- a/herdr/mods/forge/load.js
+++ b/herdr/mods/forge/load.js
@@ -315,6 +315,24 @@ export function createLoader(A) {
       await this.loadMuster(on, call, true);
       return { ok: true, started: true, worktree: launched.worktree ?? launched.launch?.path ?? null, branch };
     },
+    // What web Home's Track page shows of one track beside its row. t: a track row's item (with root and on). tab: design, plan, pr or issues; only that one is read.
+    // error: what could not be read. log: the last commits, or null when git failed. Native Home's track pane reads its own (loadDoc in main.js), for its editor.
+    async trackDetail(t, tab) {
+      const on = t.on ?? null, out = { text: null, issues: [], log: null, error: null };
+      if (tab === "design" || tab === "plan") {
+        if (t[tab]) try { out.text = await A.readText(`${t.path}/${t[tab]}`, on); } catch (e) { out.error = `can't read ${t[tab]}: ${e?.message ?? e}`; }
+      } else if (tab === "pr" && t.pr) {
+        const r = await this.cachedGh(`prbody:${on ?? ""}:${t.root}:${t.pr.number}`, ["pr", "view", String(t.pr.number), "--json", "body"], t.root, on);
+        out.text = r ? r.body ?? "" : null; if (!r) out.error = "couldn't load the description";
+      } else if (tab === "issues") {
+        const nwo = this.repos.find((r) => r.root === t.root && (r.on ?? null) === on)?.data.nwo;
+        const got = await oneByOne(t.issues.map((n) => async () => (await this.cachedGh(`issue:${on ?? ""}:${t.root}:${n}`, ["issue", "view", String(n), "--json", "number,title,url,state"], t.root, on)) ?? { number: n, failed: true, url: nwo ? `https://github.com/${nwo}/issues/${n}` : null }));
+        out.issues = got.filter((i) => i.failed || i.url?.includes("/issues/")); // gh issue view resolves PR numbers too
+      }
+      const lg = await this.git(["log", "-6", "--format=%h%x09%cr%x09%s"], t.path, on);
+      if (lg.ok) out.log = lg.out.split("\n").filter(Boolean).map((l) => { const [hash, when, ...s] = l.split("\t"); return { hash, when, subject: s.join("\t") }; });
+      return out;
+    },
     musterOf(on) { return musterView(A.cache.get(MUSTER + (on ?? ""))); },
     agentList(on) { return A.cache.get(AGENTS)?.[on ?? ""] ?? null; }
   };
~~~~

**Verify:** `node --test herdr/mods/forge/load.test.js`

## Task 3
**The Track page, its link and Pause**

**Exists because:** this is the request: today a click on a track row does nothing. The way back (`track` and `tab` in each form) is in the same task, because a page whose taps end on Home is the fault of `docs/decisions/2026-12-11-web-home-keeps-its-place.md` again.

**Model:** sonnet

**Files:** `home/page.js`, `home/server.js`, `home/server.test.js`, new `home/track.test.js`. **Takes:** `markdown(text)` from `home/markdown.js` (task 1) and `core.trackDetail(item, tab)` from `herdr/mods/forge/load.js` (task 2: `{ text, issues, log, error }`). When `home/markdown.js` or `trackDetail` is missing, stop and report it. **Gives:** `GET /track?repo=&path=&tab=`, `POST /pause` (`repo`, `track`, `tab`), `trackPage` and `TABS` in `page.js`.

The code below ran in a scratch copy of `origin/main` at 62f6d70 and its tests passed. Save each diff to a file in a new empty folder outside the worktree and apply it with `git apply <file>`. If a hunk does not apply, because `main` moved, make the same change by hand and keep its meaning. Read `AGENTS.md` and `home/AGENTS.md` first. Paste the failing test output in your report before you write the code that makes it pass.

Rules the code keeps: a path from an address or a form is only compared with the server's own rows, never opened; every value passes through `esc`, except the output of `markdown`; a page with a field to type in has no `refresh` tag; Pause is never offered, and is refused, where the engine's run owns the worktree (`ownsTree`), after the merge, and when no multiplexer answers. The whole row is the link (`a.t::after` covers it); the buttons sit above it.

1. Write the tests and see them fail:

~~~~diff
diff --git a/home/server.test.js b/home/server.test.js
index c762f47..37bd548 100644
--- a/home/server.test.js
+++ b/home/server.test.js
@@ -185,7 +185,7 @@ test("a tap refused as busy keeps its repository", async () => {
   const first = app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Send back") }));
   while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
   const form = new URLSearchParams("repo=/r/forge&issue=8");
-  for (const path of ["/refresh", "/next", "/answer", "/reply", "/archive"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
+  for (const path of ["/refresh", "/next", "/answer", "/reply", "/archive", "/pause"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
   assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/start?repo=%2Fr%2Fforge&issue=8");
   release(); await first;
 });
diff --git a/home/track.test.js b/home/track.test.js
new file mode 100644
index 0000000..c54d02f
--- /dev/null
+++ b/home/track.test.js
@@ -0,0 +1,116 @@
+import { test } from "node:test";
+import assert from "node:assert/strict";
+import { createApp } from "./server.js";
+import { fakeCore, seed } from "./fake.js";
+
+const PLAN = "# Plan\n\n## Task 1\n**First <b>thing</b>**\n\n## Task 2\n**Second thing**\n";
+const FILES = { "/w/feat-x/docs/decisions/x.md": "# The design\n\n<script>alert(1)</script>", "/w/feat-x/docs/plans/x.md": PLAN };
+// The seeded track /w/feat-x with a design, a plan, a draft pull request #12 that closes #7, and an agent. run: an engine run on its branch.
+const setup = ({ run = null, request = null, agents = [], up = true } = {}) => {
+  const f = fakeCore({ readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); }, agents: () => agents, up: () => up }, (cmd, args) =>
+    cmd === "git" ? { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd <i>it</i>\n" } : cmd === "muster" ? { code: 0, stdout: "Merged." }
+      : args[0] === "pr" ? { code: 0, stdout: '{"body":"About **it**"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
+  seed(f);
+  const d = f.core.repos[0].data;
+  d.docs["/w/feat-x"] = { design: "docs/decisions/x.md", plan: "docs/plans/x.md", designText: "" };
+  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
+  const files = f.store.get("forge.muster.").files;
+  if (run) files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", ...run });
+  if (request) files.requests.push({ id: "rq9", kind: "build", backend: "files", run_card: "c9", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" });
+  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
+};
+const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
+const GET = (path, q = {}) => rq({ path, query: new URLSearchParams(q) });
+const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
+const at = { repo: "/r/forge", path: "/w/feat-x" }, from = { repo: "/r/forge", track: "/w/feat-x", tab: "plan" };
+const back = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan";
+
+test("a track row links to its page; a draft row and a run with no worktree do not", async () => {
+  const b = (await setup().app(GET("/"))).body;
+  assert.ok(b.includes('<a href="/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x" class="t">Feature x</a>'));
+  assert.equal(b.split('href="/track?').length, 2);
+});
+
+test("the page shows the design, the agents and the commits, and escapes them", async () => {
+  const { app } = setup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] });
+  const r = await app(GET("/track", at)), b = r.body;
+  assert.equal(r.status, 200);
+  for (const s of ["<h1>The design</h1>", "&lt;script&gt;", "forge · feat/x", "t3", "a1b2c3d", "Add &lt;i&gt;it&lt;/i&gt;", "2 hours ago", "Plan 1/2", "PR #12 (draft)", "Issues (1)", 'action="/pause"', 'action="/next"']) assert.ok(b.includes(s), s);
+  assert.ok(!b.includes("<script"));
+  assert.ok(b.includes('http-equiv="refresh" content="60;url=/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x&amp;tab=design&amp;auto=1"'));
+});
+
+test("each tab shows its own part, and an unknown tab is the design", async () => {
+  const { app } = setup(), tab = async (t) => (await app(GET("/track", { ...at, tab: t }))).body;
+  const plan = await tab("plan");
+  for (const s of ["✓ T1", "First &lt;b&gt;thing&lt;/b&gt;", "○ T2", "<h1>Plan</h1>"]) assert.ok(plan.includes(s), s);
+  assert.ok((await tab("pr")).includes("About <strong>it</strong>"));
+  assert.ok((await tab("issues")).includes('href="https://github.com/o/forge/issues/7"'));
+  assert.ok((await tab("nope")).includes("<h1>The design</h1>"));
+});
+
+test("a path that is no track of the server reads nothing and goes Home", async () => {
+  const { f, app } = setup();
+  const r = await app(GET("/track", { repo: "/r/forge", path: "/etc" }));
+  assert.equal(r.status, 303); assert.equal(r.headers.location, "/?repo=%2Fr%2Fforge");
+  assert.equal(f.calls.length, 0);
+  assert.ok((await app(GET("/"))).body.includes("That track is gone"));
+});
+
+test("a missing file says so", async () => {
+  const { f, app } = setup();
+  f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: "docs/plans/gone.md", designText: "" };
+  assert.ok((await app(GET("/track", at))).body.includes("no design on this branch yet"));
+  assert.ok((await app(GET("/track", { ...at, tab: "plan" }))).body.includes("can&#39;t read docs/plans/gone.md"));
+});
+
+test("Pause starts the pause skill in the worktree once, and comes back to the page", async () => {
+  const { f, app } = setup();
+  const r = await app(POST("/pause", from));
+  assert.equal(r.headers.location, back);
+  assert.equal(f.opened.length, 1);
+  assert.equal(f.opened[0].folder, "/w/feat-x"); assert.equal(f.opened[0].task, "/forge:pause");
+  const b = (await app(GET("/track", at))).body;
+  assert.ok(b.includes("Agent started in /w/feat-x")); assert.ok(!b.includes('action="/pause"'));
+  await app(POST("/pause", from));
+  assert.equal(f.opened.length, 1);
+});
+
+test("Pause is refused for an unknown path, with no multiplexer, and while a run owns the worktree", async () => {
+  for (const [opts, track] of [[{}, "/etc"], [{ up: false }, "/w/feat-x"], [{ run: { state: "working" } }, "/w/feat-x"]]) {
+    const { f, app } = setup(opts);
+    assert.ok(!((await app(GET("/track", { repo: "/r/forge", path: track }))).body ?? "").includes('action="/pause"'));
+    await app(POST("/pause", { ...from, track }));
+    assert.equal(f.opened.length, 0);
+  }
+});
+
+test("a request is answered on the page: its confirm page, Cancel and the answer all come back to it", async () => {
+  const { f, app } = setup({ run: {}, request: true });
+  const b = (await app(GET("/track", { ...at, tab: "plan" }))).body;
+  assert.ok(b.includes('name="id" value="rq9"><input type="hidden" name="repo" value="/r/forge"><input type="hidden" name="track" value="/w/feat-x"><input type="hidden" name="tab" value="plan">'));
+  assert.ok(!b.includes('http-equiv="refresh"')); // it has a note field
+  const c = await app(POST("/answer", { ...from, id: "rq9", pick: "Merge" }));
+  assert.equal(c.status, 200);
+  assert.ok(c.body.includes('name="track" value="/w/feat-x"')); assert.ok(c.body.includes(`href="${back.replace(/&/g, "&amp;")}"`));
+  const yes = /name="confirmed" value="([^"]+)"/.exec(c.body)[1];
+  assert.equal((await app(POST("/answer", { ...from, id: "rq9", pick: "Merge", confirmed: yes }))).headers.location, back);
+  assert.equal(f.calls.filter((x) => x.cmd === "muster").length, 1);
+});
+
+test("a step from the page comes back to it, and a line waits for the page that is read", async () => {
+  const { f, app } = setup();
+  const r = await app(POST("/next", { ...from, key: "t::/w/feat-x", step: "Nope" }));
+  assert.equal(r.headers.location, back); assert.equal(f.opened.length, 0);
+  assert.ok(!(await app(GET("/track", { ...at, frame: "1" }))).body.includes("This row changed"));
+  assert.ok((await app(GET("/track", at))).body.includes("This row changed"));
+});
+
+test("when a tap ends the track, Home shows what the tap did", async () => {
+  const { f, app } = setup();
+  await app(POST("/pause", from));
+  f.core.repos[0].data.worktrees.pop();
+  await app(GET("/track", at));
+  const b = (await app(GET("/"))).body;
+  assert.ok(b.includes("Agent started in /w/feat-x")); assert.ok(!b.includes("That track is gone"));
+});
~~~~

2. Write the code:

~~~~diff
diff --git a/home/page.js b/home/page.js
index fcc81f4..a6cf379 100644
--- a/home/page.js
+++ b/home/page.js
@@ -1,7 +1,8 @@
 // Web Home's HTML: the loader core's lanes as one server-made page that fits a phone. No script: every button is a form.
 // The look is native Home's (herdr/mods/forge/main.js, and the kit in ui.js): the same sizes, rows, buttons and icons.
 import { readFileSync } from "node:fs";
-import { WHERE, WAYS, MODE_Q, MODES, sandboxedLine, humanize, backlogRow, labelCounts, pausedBranch } from "../herdr/mods/forge/model.js";
+import { WHERE, WAYS, MODE_Q, MODES, sandboxedLine, humanize, backlogRow, labelCounts, pausedBranch, planTasks } from "../herdr/mods/forge/model.js";
+import { markdown } from "./markdown.js";
 const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
 export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
 
@@ -46,6 +47,9 @@ input[type=text]{flex:1}textarea{display:block;width:100%;height:auto;padding:8p
 .meta{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;color:var(--muted)}.dense>.meta{flex:none;max-width:240px}
 .ref{width:48px;flex:none;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}a.ref{width:64px;color:var(--link);text-decoration:none}
 .acts{display:flex;align-items:center;gap:4px;flex:none}.tone-blocked{color:var(--blocked)}.tone-working{color:var(--working)}.tone-done{color:var(--done)}.tone-idle{color:var(--dim)}
+.row{position:relative;z-index:0}a.t{text-decoration:none}a.t::after{content:"";position:absolute;inset:0}.row .acts,.row a.ref{position:relative;z-index:1}
+.tabs a{padding:8px 12px;border-bottom:2px solid transparent;color:var(--muted);text-decoration:none}.tabs a.on{border-bottom-color:var(--link);color:var(--fg);font-weight:600}.track .tabs{margin-top:10px;padding:0;overflow-x:auto;white-space:nowrap}.track .acts{flex-wrap:wrap;padding:0 8px}
+.doc{padding:4px 8px;line-height:1.55;overflow-wrap:anywhere}.doc h1{font-size:18px}.doc h2{font-size:15px}.doc h3{font-size:13px}.doc a{color:var(--link)}.doc pre{padding:8px;overflow-x:auto;border-radius:6px;background:var(--raised);overflow-wrap:normal}.doc table{display:block;overflow-x:auto;border-collapse:collapse;overflow-wrap:normal}.doc th,.doc td{padding:4px 8px;border:1px solid var(--border);text-align:left}
 .note{margin:0;padding:4px 8px;font-size:12px;color:var(--dim)}.said{margin:0;padding:6px 8px;font-size:12px;color:var(--muted)}.bad{color:var(--blocked)}
 .ask,.rq{display:flex;flex-direction:column;gap:6px;min-width:0}.ask{padding:6px 8px 6px 32px}.rq form{flex-wrap:wrap}.rq .note{padding:0;color:var(--muted)}
 .cap{display:flex;gap:6px;align-items:center;font-size:11px;color:var(--muted)}.cap b{font-weight:500}code{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}.q{white-space:pre-wrap}
@@ -70,16 +74,20 @@ const again = (url = "") => `<meta http-equiv="refresh" content="60${url ? `;url
 export const layout = (title, body, head = "") =>
   `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">${head}<title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;
 // The bar at the top of every page: the title, a small line beside it, and its buttons at the right (right is HTML).
-const bar = (title, sub, right = "") => `<header class="bar"><h1>${esc(title)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}</header>`;
+const bar = (title, sub, right = "", left = "") => `<header class="bar">${left}<h1>${esc(title)}</h1>${sub ? `<span class="sub">${esc(sub)}</span>` : ""}<span class="grow"></span>${right}</header>`;
 const note = (text) => `<p class="note">${esc(text)}</p>`;
 const out = (url, label) => (typeof url === "string" && url.startsWith("https://") ? `<a class="btn icon" href="${esc(url)}" target="_blank" rel="noreferrer" title="${esc(label)}" aria-label="${esc(label)}">${icon("external")}</a>` : "");
 
 const CAPTION = { question: "Question", permission: "Permission", build: "Review", design: "Design review", feedback: "Send-back" };
 const hid = (id) => `<input type="hidden" name="id" value="${esc(id)}">`;
-const repoField = (repo) => `<input type="hidden" name="repo" value="${esc(repo)}">`;
+// Where a tap goes back to: the repository Home shows, or on the Track page { repo, track, tab }.
+const repoField = (place) => Object.entries(typeof place === "string" ? { repo: place } : place).map(([k, v]) => `<input type="hidden" name="${esc(k)}" value="${esc(v)}">`).join("");
+const trackHref = (repo, path, tab = "") => `/track?repo=${encodeURIComponent(repo)}&path=${encodeURIComponent(path)}${tab ? `&tab=${tab}` : ""}`;
+// A page with a field to type or tick in must not load itself again (again).
+const typing = (html) => /<textarea|<input type="(?:text|radio|checkbox)"/.test(html);
 
 // One request under its row: the same things native Home shows (main.js requestBlock), as forms. Every answer is POST /answer with the request's id.
-// repo: the repository Home shows now, so that the answer comes back to it.
+// repo: the repository Home shows now, so that the answer comes back to it; on the Track page, its place (repoField).
 export function requestBlock(q, repo = "") {
   const head = `<div class="cap"><b>${esc(CAPTION[q.kind] ?? q.kind)}</b>${q.tool ? ` <code>${esc(q.tool)}</code>` : ""}${q.note ? ` ${esc(q.note)}` : ""}</div>`;
   const box = (inner) => `<div class="rq">${head}${inner}</div>`;
@@ -116,9 +124,10 @@ export const askUnder = (lane, row, repo = "") => (row.requests?.length ? `<div
 function rowHtml(view, lane, row) {
   const acts = `<span class="acts">${view.actions ? view.actions(lane, row) : ""}${out(row.url, row.urlLabel ?? "Open on GitHub")}</span>`, under = view.under ? view.under(lane, row) : "";
   const glyph = row.tone === "working" ? icon("loader", "spin tone-working") : icon(row.icon ?? "circle", { blocked: "tone-blocked", done: "tone-done" }[row.tone] ?? "tone-idle");
+  const title = row.item?.path && view.here ? link(trackHref(view.here.root, row.item.path), row.title, "t") : `<span class="t">${esc(row.title)}</span>`; // a row with a worktree is a track: it opens the Track page
   return row.dense
-    ? `<div class="row dense"><span class="ref">${esc(row.ref ?? "")}</span><span class="t">${esc(row.title)}</span><span class="meta">${esc(row.meta)}</span>${acts}</div>${under}`
-    : `<div class="row">${glyph}<span class="two"><span class="t">${esc(row.title)}</span><span class="meta">${esc(row.meta)}</span></span>${acts}</div>${under}`;
+    ? `<div class="row dense"><span class="ref">${esc(row.ref ?? "")}</span>${title}<span class="meta">${esc(row.meta)}</span>${acts}</div>${under}`
+    : `<div class="row">${glyph}<span class="two">${title}<span class="meta">${esc(row.meta)}</span></span>${acts}</div>${under}`;
 }
 
 function laneHtml(view, lane) {
@@ -202,6 +211,35 @@ export function homePage(view) {
     ...view.lanes.map((lane) => laneHtml(view, lane)),
     "</main>",
   ];
-  const html = body.join(""), fields = /<textarea|<input type="(?:text|radio|checkbox)"/.test(html);
-  return layout("Forge", html, view.framed || fields ? "" : again("/?" + (here ? `repo=${encodeURIComponent(here.root)}&` : "") + "auto=1"));
+  const html = body.join("");
+  return layout("Forge", html, view.framed || typing(html) ? "" : again("/?" + (here ? `repo=${encodeURIComponent(here.root)}&` : "") + "auto=1"));
+}
+
+// One track as a page: what native Home's track pane shows, without what needs a Herdr window. place: { repo, track, tab }. acts, under: HTML, as on its Home row.
+export const TABS = ["design", "plan", "pr", "issues"];
+export function trackPage({ place, row, detail, acts, under, framed, refreshing, said }) {
+  const { repo, track, tab } = place, it = row.item, done = it.progress?.total ? ` ${it.progress.done}/${it.progress.total}` : "";
+  const label = { design: "Design", plan: "Plan" + done, pr: it.pr ? `PR #${it.pr.number}${it.pr.isDraft ? " (draft)" : ""}` : "PR", issues: `Issues (${tab === "issues" ? detail.issues.length : it.issues.length})` }; // a number can be a pull request: known only when the tab has loaded them
+  const part = (title, html) => `<div class="sec">${esc(title)}</div>${html}`, text = detail.text === null ? "" : `<div class="doc">${markdown(detail.text)}</div>`;
+  const line = (ref, title, meta, right = "") => `<div class="row dense"><span class="ref">${esc(ref)}</span><span class="t">${esc(title)}</span><span class="meta">${esc(meta)}</span>${right}</div>`;
+  const shown = {
+    design: () => (it.design ? text : note("no design on this branch yet")),
+    plan: () => (it.plan ? planTasks(detail.text, it.pr?.body).map((k) => line(`${k.done ? "✓" : "○"} T${k.n}`, k.title, "")).join("") + text : note("no plan on this branch yet")),
+    pr: () => (it.pr ? line(`#${it.pr.number}`, it.pr.title, it.merged ? "merged" : String(it.pr.state ?? "").toLowerCase(), out(it.pr.url, "Open on GitHub")) + text : note("no PR yet")),
+    issues: () => detail.issues.map((i) => line(`#${i.number}`, i.failed ? "couldn't load" : i.title, String(i.state ?? "").toLowerCase(), out(i.url, "Open on GitHub"))).join("") || note("no linked issues"),
+  }[tab]();
+  const html = [
+    bar(row.title, `${it.repo} · ${it.branch}`, post("/refresh", place, "Refresh", "icon", icon("refresh-cw")), link("/?repo=" + encodeURIComponent(repo), "← Home", "btn secondary")),
+    '<main class="track">', saidLine(said),
+    refreshing ? `<p class="note">Showing the last data. New data is loading. ${link(trackHref(repo, track, tab), "Reload")}</p>` : "",
+    part("Waiting on", `<p class="said">${esc(it.reason)}</p>`),
+    under ? part(row.requests?.length ? "Requests" : "Reply", under) : "",
+    acts ? part("Next", `<div class="acts">${acts}</div>`) : "",
+    `<nav class="tabs">${TABS.map((k) => link(trackHref(repo, track, k), label[k], k === tab ? "on" : "")).join("")}</nav>`,
+    detail.error ? note(detail.error) : "", shown,
+    part("Agents on this track", it.agents.map((a) => line(a.address, a.status, "")).join("") || note("none")),
+    part("Activity", detail.log === null ? note("couldn't read the commits") : detail.log.map((c) => line(c.hash, c.subject, c.when)).join("") || note("no commits yet")),
+    "</main>",
+  ].join("");
+  return layout(row.title, html, framed || typing(html) ? "" : again(trackHref(repo, track, tab) + "&auto=1"));
 }
diff --git a/home/server.js b/home/server.js
index a3ccd57..587f617 100644
--- a/home/server.js
+++ b/home/server.js
@@ -4,7 +4,7 @@ import { createHash } from "node:crypto";
 import { fileURLToPath, pathToFileURL } from "node:url";
 import { createLoader, GH_TTL, CLAUDE } from "../herdr/mods/forge/load.js";
 import { nodeAdapter } from "./adapter.js";
-import { esc, link, post, homePage, confirmPage, askUnder, startPage, backlogPage, matchQ } from "./page.js";
+import { esc, link, post, homePage, confirmPage, askUnder, startPage, backlogPage, matchQ, trackPage, TABS } from "./page.js";
 import { answerArgv, replyArgv, confirmOf, isMerge, musterCmd, archivable, archiveArgv, nextStep, draftStep, designStep, ownsTree, pickAgent, kindFor, canStartRun, wayOf, modeFor,
   MODES, WAYS, REFUSED, pausedBranch, withLabels, slugify } from "../herdr/mods/forge/model.js";
 
@@ -63,10 +63,27 @@ export function createApp({ core, A, auto = true, script }) {
     if (busy) return refuse("Another action is running. Wait, then try again.");
     busy = true; try { return await fn(); } finally { busy = false; }
   };
-  const actions = (here) => (lane, row) => {
+  // extra: the Track page's place, so that a tap there comes back there.
+  const actions = (here, extra = {}) => (lane, row) => {
     const a = actOf(lane, row, { here, up: A.up(), started });
-    const step = !a ? "" : a.done ? "Started" : a.href ? link(a.href, a.label, "btn") : post(a.post, a.fields, a.label);
-    return step + (row.run && archivable(row.item?.run, row.item?.requests ?? []) ? post("/archive", { card: row.run.card, repo: here?.root ?? "" }, "Archive") : "");
+    const step = !a ? "" : a.done ? "Started" : a.href ? link(a.href, a.label, "btn") : post(a.post, { ...a.fields, ...extra }, a.label);
+    return step + (row.run && archivable(row.item?.run, row.item?.requests ?? []) ? post("/archive", { card: row.run.card, repo: here?.root ?? "", ...extra }, "Archive") : "");
+  };
+  // The row of the track in this worktree, or null. path comes from an address or a form: it is only compared with the server's own rows, never opened.
+  const trackOf = (here, path) => {
+    for (const lane of core.homeLanes(here).lanes) for (const row of lane.rows) if (path && row.item?.path === path) return { lane, row };
+    return null;
+  };
+  const pausable = (it) => A.up() && !it.merged && !ownsTree(it.run, it.merged); // never a second agent in a worktree the engine's run owns
+  const pauseKey = (it) => `pause:${it.path}`;
+  // What each page that shows the rows does first: look at the multiplexer, and load when the data is old. Gives the shown repository.
+  const open = async (query) => {
+    await A.look();
+    const here = hereOf(query);
+    if (auto && Date.now() - last > GH_TTL) refresh(here);
+    if (!auto || core.loaded) return here;
+    await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]);
+    return hereOf(query);
   };
   const startedText = (folder) => ({ text: `Agent started in ${folder}. It runs in the multiplexer on this machine. Talk to it from your chat channel, or at the multiplexer.`, bad: false });
   const kindsNow = () => { const k = (core.agentList(null) ?? []).filter((a) => a.installed); if (!k.length) k.push(CLAUDE); return k; };
@@ -77,20 +94,42 @@ export function createApp({ core, A, auto = true, script }) {
   return async function app(req) {
     const { method, path, query, form } = req;
     // The server keeps no page state: each form sends the repository it was drawn for, and each way back to Home (a redirect, Cancel) names it again.
-    const home = go("/", { repo: form.get("repo") ?? query.get("repo") });
+    // A form on the Track page also sends its worktree (track) and tab: the way back is that page.
+    const place = Object.fromEntries(["track", "tab"].filter((k) => form.get(k)).map((k) => [k, form.get(k)]));
+    const home = place.track ? go("/track", { repo: form.get("repo"), path: place.track, tab: place.tab }) : go("/", { repo: form.get("repo") ?? query.get("repo") });
     const gone = (text) => { said = { text, bad: true }; return home; };
     if (method === "GET" && path === "/") {
-      await A.look();
-      let here = hereOf(query);
+      const here = await open(query);
       // Home behind a window (page.js dialog), or a page that loaded itself again (its refresh tag): maybe nobody reads it, so it must not use up the one-time line.
       const framed = query.get("frame") === "1", quiet = framed || query.get("auto") === "1";
-      if (auto && Date.now() - last > GH_TTL) refresh(here);
-      if (auto && !core.loaded) { await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]); here = hereOf(query); }
       core.homeIssues(call, () => here);
       const body = homePage({ ...core.homeLanes(here), actions: actions(here), under: (lane, row) => askUnder(lane, row, here?.root ?? ""), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: A.up(), framed, said: quiet ? null : said });
       if (!quiet) said = null;
       return { status: 200, body };
     }
+    if (method === "GET" && path === "/track") {
+      const here = await open(query), found = trackOf(here, query.get("path"));
+      if (!found) { said ??= { text: core.loaded ? "That track is gone (paused, merged or removed)." : "Still loading. Open the track again in a moment.", bad: false }; return home; } // a line that waits says more: what the tap that ended the track did
+      const { lane, row } = found, it = row.item, tab = TABS.includes(query.get("tab")) ? query.get("tab") : "design", extra = { track: it.path, tab }, at = { repo: here.root, ...extra };
+      const framed = query.get("frame") === "1", quiet = framed || query.get("auto") === "1";
+      const detail = await core.trackDetail(it, tab);
+      const pause = !pausable(it) ? "" : started(pauseKey(it)) ? "Started" : post("/pause", at, "Pause → issue");
+      const body = trackPage({ place: at, row, detail, acts: actions(here, extra)(lane, row) + pause, under: askUnder(lane, row, at), framed, refreshing: core.refreshing, said: quiet ? null : said });
+      if (!quiet) said = null;
+      return { status: 200, body };
+    }
+    if (method === "POST" && path === "/pause") return act(async () => {
+      await A.look();
+      const it = trackOf(hereOf(form), form.get("track"))?.row.item;
+      if (!it || !pausable(it)) return gone("That track cannot be paused now.");
+      if (started(pauseKey(it))) return gone("That was started a moment ago.");
+      try {
+        await core.openAgent(it.path, { skill: "pause" }, { on: null, track: it });
+        said = startedText(it.path);
+        recent.set(pauseKey(it), Date.now());
+      } catch (e) { said = { text: `The agent did not start: ${e?.message ?? e}`, bad: true }; }
+      return home;
+    }, gone);
     if (method === "POST" && path === "/refresh") return act(async () => {
       const here = hereOf(form);
       core.force = true;
@@ -120,7 +159,7 @@ export function createApp({ core, A, auto = true, script }) {
         const now = createHash("sha1").update(JSON.stringify([text, q.questions, q.choices, q.release ?? null])).digest("hex");
         if (yes !== null && yes !== now && text === null) return gone("That request changed. Nothing ran. Read it again, then answer.");
         if (text !== null && yes !== now) {
-          const fields = { id: q.id, repo: form.get("repo") ?? "", ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: now };
+          const fields = { id: q.id, repo: form.get("repo") ?? "", ...place, ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: now };
           return { status: 200, body: confirmPage({ text: yes === null ? text : `This request changed. Nothing ran yet. ${text}`, action: "/answer", fields, label, back: home.headers.location }) };
         }
       }
@@ -148,7 +187,7 @@ export function createApp({ core, A, auto = true, script }) {
     if (method === "POST" && path === "/archive") return act(async () => {
       const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && archivable(r.item.run, r.item.requests ?? []));
       if (!row) return gone("That run cannot be archived now.");
-      if (form.get("confirmed") !== "1") return { status: 200, body: confirmPage({ text: "Archive this run? It leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first).", action: "/archive", fields: { card: row.run.card, repo: form.get("repo") ?? "", confirmed: "1" }, label: "Archive", back: home.headers.location }) };
+      if (form.get("confirmed") !== "1") return { status: 200, body: confirmPage({ text: "Archive this run? It leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first).", action: "/archive", fields: { card: row.run.card, repo: form.get("repo") ?? "", ...place, confirmed: "1" }, label: "Archive", back: home.headers.location }) };
       const [cmd, args] = musterCmd("files", archiveArgv(row.item.run));
       try {
         const r = await A.exec(cmd, args, { on: null, timeout: 30000 });
~~~~

3. Look at it once: `node home/server.js --port 8931`, open `http://127.0.0.1:8931`, click a track row and each tab, at a wide and a phone width. With no track row on this machine, say so in the report: the tests are then the proof. Tap no button that starts an agent or answers a request: the data is real. Stop the server you started.

**Verify:** `node --test home/track.test.js home/server.test.js home/start.test.js home/answer.test.js home/reply.test.js home/backlog.test.js`

## Task 4
**The records say what the page is**

**Exists because:** `home/AGENTS.md` says that every value in the HTML passes through `esc`, which is no longer true, and the next agent would either break the exception or copy it. The glossary needs the page's name.

**Model:** haiku

**Files:** `home/AGENTS.md`, `GLOSSARY.md`.

1. In `home/AGENTS.md`, replace the sentence `Every value in the HTML passes through \`esc\`.` with: `Every value in the HTML passes through \`esc\`, with one exception: the output of \`markdown\` (\`markdown.js\`), which shows a design, a plan or a pull request's text. That text is written by an agent or on GitHub, and a working button or link of its own in Home's page could tap Release now. So \`markdown\` lets no HTML, no picture and no link but http(s) through, and \`markdown.test.js\` holds that. \`vendor/markdown-it.cjs\` is markdown-it's built file, unchanged: replace it whole, never edit it.`
2. In `home/AGENTS.md`, add this paragraph after the paragraph that starts "The server keeps no page state between taps.": `The Track page (\`GET /track?repo=&path=&tab=\`) shows one track: a row whose item has a worktree links to it. The server compares \`path\` with its own rows and never opens it. Each form there also sends \`track\` (the worktree) and \`tab\`, so every way back leads to that page; a new form does the same. \`POST /pause\` starts the pause skill in the worktree, and is refused where the engine's run owns it (\`ownsTree\`). Design: \`docs/decisions/2026-12-12-web-home-track-page.md\`.`
3. In `GLOSSARY.md`, after the **Web Home** entry and its blank line, insert these two lines and then one blank line:

~~~~markdown
**Track page**:
The page of web Home that shows one track.
~~~~

**Verify:** `grep -q '^\*\*Track page\*\*:' GLOSSARY.md && grep -q 'GET /track' home/AGENTS.md && grep -q 'markdown.test.js' home/AGENTS.md && bash hooks/glossary.test.sh && node --test herdr/mods/forge/load.test.js`

## Not in this plan

- Editing a file on the page, a menu to pick the agent, pages for drafts or for runs with no worktree: cut in the design.
- A restart of the running web Home (`launchctl kickstart -k gui/$(id -u)/com.forge.home`): after the merge and a pull of the main checkout, it is needed once, because the server keeps its old code (#429).
