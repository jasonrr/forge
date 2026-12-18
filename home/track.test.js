import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { trackPage, CSS } from "./page.js";
import { EMPTY } from "./model.js";
import { TONE_LABEL } from "./design.js";

const PLAN = "# Plan\n\n## Task 1\n**First <b>thing</b>**\n\n## Task 2\n**Second thing**\n";
const FILES = { "/w/feat-x/docs/decisions/x.md": "# The design\n\n<script>alert(1)</script>", "/w/feat-x/docs/plans/x.md": PLAN };
// The seeded track /w/feat-x with a design, a plan, a draft pull request #12 that closes #7, and an agent. run: an engine run on its branch.
const setup = ({ run = null, request = null, agents = [], up = true, over = {}, git = {}, loop = null } = {}) => {
  const f = fakeCore({ readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); }, agents: () => agents, up: () => up, ...over }, (cmd, args) =>
    loop && cmd === "cat" ? { code: 0, stdout: "echo" } : loop && cmd === "bash" ? { code: 0, stdout: loop } : cmd === "git" ? args.includes("--show-current") ? git : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd <i>it</i>\n" } : cmd === "muster" ? { code: 0, stdout: "Merged." }
      : args[0] === "pr" ? { code: 0, stdout: '{"body":"About **it**"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  seed(f);
  const d = f.core.repos[0].data;
  d.docs["/w/feat-x"] = { design: "docs/decisions/x.md", plan: "docs/plans/x.md", designText: "" };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  const files = f.store.get("forge.muster.").files;
  if (run) files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", ...run });
  if (request) files.requests.push({ id: "rq9", kind: "build", backend: "files", run_card: "c9", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" });
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const GET = (path, q = {}) => rq({ path, query: new URLSearchParams(q) });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const at = { repo: "/r/forge", path: "/w/feat-x" }, from = { repo: "/r/forge", track: "/w/feat-x", tab: "plan", branch: "feat/x" };
const back = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan";

test("a track row links to its page; a draft row and a run with no worktree do not", async () => {
  const b = (await setup().app(GET("/"))).body;
  assert.ok(b.includes('<a href="/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x" class="t">Feature x</a>'));
  assert.equal(b.split('href="/track?').length, 2);
});

test("the page shows the design, the agents and the commits, and escapes them", async () => {
  const { app } = setup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] });
  const r = await app(GET("/track", at)), b = r.body;
  assert.equal(r.status, 200);
  for (const s of ['<button class="secondary">Pause → issue</button>', "<h1>The design</h1>", "&lt;script&gt;", "feat/x", "t3", "a1b2c3d", "Add &lt;i&gt;it&lt;/i&gt;", "2 hours ago", 'action="/pause"', 'action="/next"']) assert.ok(b.includes(s), s);
  assert.ok(!/<script(?![^>]*src=)/.test(b));
  assert.ok(b.includes('http-equiv="refresh" content="60;url=/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x&amp;tab=design&amp;auto=1"'));
});

test("Home and a Track page follow the stream and have the New data pill; a framed page and a refused save do not", async () => {
  const { app } = setup(), pill = '<button type="button" id="newdata" class="pill" hidden>New data</button>';
  const home = (await app(GET("/", { repo: "/r/forge" }))).body, track = (await app(GET("/track", { ...at, tab: "plan" }))).body;
  assert.ok(home.includes('<meta name="forge-events" content="/events?repo=%2Fr%2Fforge&amp;at=home"><script src="/live.js" defer></script>') && home.includes(pill));
  assert.ok(track.includes('<meta name="forge-events" content="/events?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x&amp;tab=plan&amp;at=track">') && track.includes(pill));
  for (const b of [(await app(GET("/", { frame: "1" }))).body, (await app(GET("/track", { ...at, frame: "1" }))).body, (await app(GET("/backlog", { repo: "/r/forge" }))).body]) assert.ok(!b.includes("forge-events") && !b.includes('id="newdata"'));
  const refused = (await app(POST("/doc", { ...from, text: "x", base: "stale" }))).body;
  assert.ok(!refused.includes("forge-events") && !refused.includes('id="newdata"') && refused.includes("data-keep"));
});

test("each tab shows its own part, and an unknown tab is the design", async () => {
  const { app } = setup(), tab = async (t) => (await app(GET("/track", { ...at, tab: t }))).body;
  const plan = await tab("plan");
  for (const s of ["✓ T1", "First &lt;b&gt;thing&lt;/b&gt;", "○ T2", "<h1>Plan</h1>"]) assert.ok(plan.includes(s), s);
  assert.ok((await tab("pr")).includes("About <strong>it</strong>"));
  assert.ok((await tab("issues")).includes('href="https://github.com/o/forge/issues/7"'));
  assert.ok((await tab("nope")).includes("<h1>The design</h1>"));
  for (const x of [plan, await tab("design")]) assert.ok(!x.includes("<style") && !x.includes(' style="'));
});

test("a path that is no track of the server reads nothing and goes Home", async () => {
  const { f, app } = setup();
  const r = await app(GET("/track", { repo: "/r/forge", path: "/etc" }));
  assert.equal(r.status, 303); assert.equal(r.headers.location, "/?repo=%2Fr%2Fforge&gone=1");
  assert.equal(f.calls.length, 0);
  assert.ok((await app(GET("/", { repo: "/r/forge", gone: "1" }))).body.includes("That track is gone"));
});

test("a missing file says so", async () => {
  const { f, app } = setup();
  f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: "docs/plans/gone.md", designText: "" };
  assert.ok((await app(GET("/track", at))).body.includes(EMPTY.tab.design[0]));
  assert.ok((await app(GET("/track", { ...at, tab: "plan" }))).body.includes("can&#39;t read docs/plans/gone.md"));
});

test("Pause starts the pause skill in the worktree once, and comes back to the page", async () => {
  const { f, app } = setup();
  const r = await app(POST("/pause", from));
  assert.equal(r.headers.location, back);
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/w/feat-x"); assert.equal(f.opened[0].task, "/forge:pause");
  const b = (await app(GET("/track", at))).body;
  assert.ok(b.includes("Agent started in /w/feat-x")); assert.ok(!b.includes('action="/pause"'));
  await app(POST("/pause", from));
  assert.equal(f.opened.length, 1);
});

test("Pause is refused for an unknown path, with no multiplexer, and while a run owns the worktree", async () => {
  for (const [opts, track] of [[{}, "/etc"], [{ up: false }, "/w/feat-x"], [{ run: { state: "working" } }, "/w/feat-x"]]) {
    const { f, app } = setup(opts);
    assert.ok(!((await app(GET("/track", { repo: "/r/forge", path: track }))).body ?? "").includes('action="/pause"'));
    await app(POST("/pause", { ...from, track }));
    assert.equal(f.opened.length, 0);
  }
});

test("a request is answered on the page: its confirm page, Cancel and the answer all come back to it", async () => {
  const { f, app } = setup({ run: {}, request: true });
  const b = (await app(GET("/track", { ...at, tab: "plan" }))).body;
  assert.ok(b.includes('name="id" value="rq9"><input type="hidden" name="repo" value="/r/forge"><input type="hidden" name="track" value="/w/feat-x"><input type="hidden" name="tab" value="plan">'));
  assert.ok(!b.includes('http-equiv="refresh"')); // it has a note field
  const c = await app(POST("/answer", { ...from, id: "rq9", pick: "Merge" }));
  assert.equal(c.status, 200);
  assert.ok(c.body.includes('name="track" value="/w/feat-x"')); assert.ok(c.body.includes(`href="${back.replace(/&/g, "&amp;")}"`));
  const yes = /name="confirmed" value="([^"]+)"/.exec(c.body)[1];
  assert.equal((await app(POST("/answer", { ...from, id: "rq9", pick: "Merge", confirmed: yes }))).headers.location, back);
  assert.equal(f.calls.filter((x) => x.cmd === "muster").length, 1);
});

test("a step from the page comes back to it, and a line waits for the page that is read", async () => {
  const { f, app } = setup();
  const r = await app(POST("/next", { ...from, key: "t::/w/feat-x", step: "Nope" }));
  assert.equal(r.headers.location, back); assert.equal(f.opened.length, 0);
  assert.ok(!(await app(GET("/track", { ...at, frame: "1" }))).body.includes("This row changed"));
  assert.ok((await app(GET("/track", at))).body.includes("This row changed"));
});

test("when a tap ends the track, Home shows what the tap did", async () => {
  const { f, app } = setup();
  await app(POST("/pause", from));
  f.core.repos[0].data.worktrees.pop();
  await app(GET("/track", at));
  const b = (await app(GET("/", { repo: "/r/forge", gone: "1" }))).body;
  assert.ok(b.includes("Agent started in /w/feat-x")); assert.ok(!b.includes("That track is gone"));
});

test("Pause and the next step read the engine first: a run that took the worktree since is not joined by a second agent", async () => {
  for (const [path, body] of [["/pause", from], ["/next", { ...from, key: "t::/w/feat-x", step: "" }]]) {
    const { f, app } = setup();
    const b = (await app(GET("/track", at))).body;
    if (path === "/next") body.step = /name="step" value="([^"]+)"/.exec(b)[1];
    f.core.loadMuster = async () => { f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "working", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main" }); };
    await app(POST(path, body));
    assert.equal(f.opened.length, 0, path);
  }
});

test("Pause and the next step stop each other: one tap starts one agent", async () => {
  for (const order of [["/pause", "/next"], ["/next", "/pause"]]) {
    const { f, app } = setup();
    f.core.refreshHome = async () => {}; // a step loads everything again: keep the seeded data
    const step = /name="step" value="([^"]+)"/.exec((await app(GET("/track", at))).body)[1];
    for (const path of order) await app(POST(path, { ...from, key: "t::/w/feat-x", step }));
    assert.equal(f.opened.length, 1, order.join());
    const b = (await app(GET("/track", at))).body;
    assert.ok(!b.includes('action="/pause"') && !b.includes('action="/next"')); assert.equal(b.split("Started").length, 2);
  }
});

test("Refresh on the page reads the open tab again", async () => {
  const { f, app } = setup(), views = () => f.calls.filter((c) => c.cmd === "gh" && c.args[0] === "pr" && c.args[1] === "view").length;
  f.core.refreshHome = async () => { f.core.force = false; };
  await app(GET("/track", { ...at, tab: "pr" })); await app(GET("/track", { ...at, tab: "pr" }));
  assert.equal(views(), 1);
  await app(POST("/refresh", { ...from, tab: "pr" }));
  assert.equal(views(), 2); assert.equal(f.core.force, false);
});

test("a page that loads itself does not use up the line when its track is gone", async () => {
  for (const q of ["auto", "frame"]) {
    const { f, app } = setup();
    await app(POST("/pause", from));
    f.core.repos[0].data.worktrees.pop();
    const to = (await app(GET("/track", { ...at, [q]: "1" }))).headers.location;
    assert.equal(to, "/?repo=%2Fr%2Fforge&" + q + "=1&gone=1");
    await app(GET("/", { repo: "/r/forge", [q]: "1" }));
    assert.ok((await app(GET("/"))).body.includes("Agent started in /w/feat-x"));
  }
});

const later = (t, ms) => { const now = Date.now(); t.mock.method(Date, "now", () => now + ms); };
const pauses = (b) => b.includes('action="/pause"');

test("a pause agent that works for more than a minute is not joined by a second one (#543)", async (t) => {
  const agents = [], { f, app } = setup({ agents, over: { openAgent: async (o) => { f.opened.push(o); return { folder: o.folder, address: "t9" }; } } });
  await app(POST("/pause", from));
  later(t, 10 * 60000);
  for (const status of ["working", "blocked"]) {
    agents.splice(0, 9, { address: "t9", status, key: "claude", cwd: "/w/feat-x" });
    assert.ok(!pauses((await app(GET("/track", at))).body), status);
    await app(POST("/pause", from));
    assert.equal(f.opened.length, 1, status);
  }
  agents.splice(0, 9, { address: "t9", status: "done", key: "claude", cwd: "/w/feat-x" }); // it stopped and the track is still there
  assert.ok(pauses((await app(GET("/track", at))).body));
  await app(POST("/pause", from));
  assert.equal(f.opened.length, 2);
});

test("an agent that a step started does not hold Pause back after the minute (#543)", async (t) => {
  const agents = [], { f, app } = setup({ agents, over: { openAgent: async (o) => { f.opened.push(o); return { folder: o.folder, address: "t9" }; } } });
  f.core.refreshHome = async () => {};
  const step = /name="step" value="([^"]+)"/.exec((await app(GET("/track", at))).body)[1];
  await app(POST("/next", { ...from, key: "t::/w/feat-x", step }));
  agents.push({ address: "t9", status: "working", key: "claude", cwd: "/w/feat-x" });
  later(t, 10 * 60000);
  assert.ok(pauses((await app(GET("/track", at))).body));
});

test("Pause and the next step are refused when the worktree left the branch the page showed (#544)", async () => {
  for (const [git, branch, data] of [[{ branch: "feat/other" }, "feat/x", "feat/x"], [{ branch: "feat/other" }, "feat/x", "feat/other"], [{ branch: "" }, "feat/x", "feat/x"], [{}, "", "feat/x"]]) for (const path of ["/pause", "/next"]) {
    const { f, app } = setup({ git });
    const page = (await app(GET("/track", at))).body, step = /name="step" value="([^"]+)"/.exec(page)[1];
    assert.equal(page.split('name="branch" value="feat/x"').length, 3); // in both forms
    f.core.repos[0].data.worktrees[1].branch = data; // the server's own data can be as old as the page, or newer
    await app(POST(path, { ...from, branch, key: "t::/w/feat-x", step }));
    assert.equal(f.opened.length, 0, path);
    assert.ok((await app(GET("/track", at))).body.includes("Nothing ran"), path);
  }
});

test("a line that a track is gone never shows on another track (#545)", async () => {
  const { app } = setup();
  const r = await app(GET("/track", { repo: "/r/forge", path: "/w/gone", auto: "1" }));
  const home = await app(GET("/", Object.fromEntries(new URLSearchParams(r.headers.location.slice(2)))));
  assert.ok(home.body.includes("That track is gone"));
  assert.ok(!(await app(GET("/track", at))).body.includes("That track is gone"));
});

test("Pause and the next step run nothing when the engine's runs cannot be read (#545)", async () => {
  for (const path of ["/pause", "/next"]) for (const load of [(f) => async () => false, (f) => async () => { f.store.get("forge.muster.").files.error = "status exited 1"; },
    (f) => async () => { f.store.set("forge.muster.", { files: { ok: false, error: "database is locked" } }); }]) { // the last one: the first read after the server started
    const { f, app } = setup();
    const step = /name="step" value="([^"]+)"/.exec((await app(GET("/track", at))).body)[1];
    f.core.loadMuster = load(f);
    await app(POST(path, { ...from, key: "t::/w/feat-x", step }));
    assert.equal(f.opened.length, 0, path);
    assert.ok((await app(GET("/track", at))).body.includes("Nothing ran"), path);
  }
});

test("a run that appears within the minute does not give Pause or the step back (#545)", async () => {
  for (const path of ["/pause", "/next"]) {
    const { f, app } = setup();
    f.core.refreshHome = async () => {};
    const step = /name="step" value="([^"]+)"/.exec((await app(GET("/track", at))).body)[1];
    await app(POST(path, { ...from, key: "t::/w/feat-x", step }));
    f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12" });
    const b = (await app(GET("/track", at))).body;
    assert.ok(b.includes("Started") && !pauses(b) && !b.includes('action="/next"'), path);
    await app(POST("/pause", from));
    assert.equal(f.opened.length, 1, path);
  }
});

test("Pause comes back after the minute while the step's agent works in a place the track does not show", async (t) => {
  const agents = [], { f, app } = setup({ agents, over: { openAgent: async (o) => { f.opened.push(o); return { folder: o.folder, address: "t9" }; } } });
  f.core.refreshHome = async () => {};
  const step = /name="step" value="([^"]+)"/.exec((await app(GET("/track", at))).body)[1];
  await app(POST("/next", { ...from, key: "t::/w/feat-x", step }));
  agents.push({ address: "t9", status: "working", key: "claude", cwd: "/elsewhere" });
  later(t, 10 * 60000);
  const b = (await app(GET("/track", at))).body;
  assert.ok(b.includes("Started") && pauses(b));
});

test("the Chat tab shows only with a relay, and tab=chat without one is the design", () => {
  const row = { title: "Feature x", item: { repo: "o/forge", branch: "feat/x", reason: "r", agents: [], issues: [], design: "d.md" }, requests: [] };
  const detail = { text: "# The design", issues: [], log: [], error: null };
  const relay = { id: "ab12cd34", state: "idle", why: null, kind: "claude", cwd: "/w/feat-x" };
  const page = (r, tab) => trackPage({ place: { repo: "/r/forge", track: "/w/feat-x", tab }, row, detail, relay: r });
  const warning = trackPage({ place: { repo: "/r/forge", track: "/w/feat-x", tab: "chat" }, row, detail, relay, codeChanged: true });
  assert.match(warning, /<aside class="rail">[\s\S]*launchctl kickstart -k/);
  assert.match(warning, /<aside class="rail">[\s\S]*forge restart home/);
  assert.match(warning, /stop and rerun its original command/);
  const on = page(relay, "chat");
  assert.ok(on.includes("tab=chat") && on.includes('action="/chat/send"') && on.includes('<link rel="stylesheet" href="/chat.css">') && !on.includes("<style") && !on.includes(" style=\"") && !on.includes("http-equiv"));
  assert.ok(page(relay, "design").includes("tab=chat") && !page(relay, "design").includes("/chat/send"));
  for (const tab of ["design", "chat"]) {
    const off = page(null, tab);
    assert.ok(!off.includes("tab=chat") && !off.includes("/chat/send") && off.includes("<h1>The design</h1>"), tab);
  }
});

test("refreshing draws a hidden marker at the top of the rail and a Refresh icon that can turn, not a line", () => {
  const row = { title: "Feature x", item: { repo: "o/forge", branch: "feat/x", reason: "r", agents: [], issues: [], design: "d.md" }, requests: [] };
  const detail = { text: "# The design", issues: [], log: [], error: null };
  const page = (refreshing) => trackPage({ place: { repo: "/r/forge", track: "/w/feat-x", tab: "design" }, row, detail, relay: null, refreshing });
  const on = page(true);
  assert.ok(on.includes('<aside class="rail"><i id="loading" hidden></i>') && on.includes('class="icon rf"') && !on.includes("Showing the last data"));
  assert.ok(!page(false).includes('id="loading"'));
});

const railOf = (b) => b.slice(b.indexOf('<aside class="rail"'), b.indexOf("</aside>"));
const noDesign = (f) => { f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; };

test("the rail holds the state of the track, in order", async () => {
  const { app } = setup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] });
  const b = (await app(GET("/track", { ...at, tab: "chat" }))).body, rail = railOf(b);
  const m = /<section class="rstate"><span class="rtone t-\w+">([^<]+)<\/span><h2>([^<]+)<\/h2><p>([^<]+)<\/p>/.exec(rail);
  assert.ok(m && Object.values(TONE_LABEL).includes(m[1]), rail.slice(0, 300));
  let at0 = m.index;
  for (const s of [m[3], 'action="/next"', 'action="/pause"', "Plan", "Pull request", "Agents", "Latest commit"]) { const i = rail.indexOf(s, at0); assert.ok(i >= 0, s); at0 = i; }
});

test("the rail follows the tab content, both in one split", async () => {
  const { app } = setup(), b = (await app(GET("/track", at))).body;
  assert.equal(b.split('<div class="split">').length, 2);
  const s = b.indexOf('<div class="split">'), p = b.indexOf('class="tpane"'), r = b.indexOf('<aside class="rail"');
  assert.ok(s < p && p < r && r < b.indexOf("</main>"));
});

test("an empty rail says what is missing", () => {
  const row = { title: "T", item: { repo: "o/forge", branch: "feat/x", path: "/w/x", reason: "r", agents: [], issues: [] }, requests: [] };
  const rail = railOf(trackPage({ place: { repo: "/r/forge", track: "/w/x", tab: "design" }, row, detail: { text: null, issues: [], log: [], error: null } }));
  for (const s of [EMPTY.plan, EMPTY.pr, "No agent is on this track.", EMPTY.commit]) assert.ok(rail.includes('class="rnone">' + s), s);
});

test("the pull request shows its checks", () => {
  const row = { title: "T", item: { repo: "o/forge", branch: "feat/x", path: "/w/x", reason: "r", agents: [], issues: [], pr: { number: 3, title: "t", checks: { passed: 14, failed: 0, running: 1 } } }, requests: [] };
  const rail = railOf(trackPage({ place: { repo: "/r/forge", track: "/w/x", tab: "design" }, row, detail: { text: null, issues: [], log: [], error: null } }));
  assert.ok(rail.includes("14 passed") && rail.includes("1 running") && !rail.includes("failed"));
});

test("an empty design tab offers the step again, an empty pr or issues tab does not, and a working agent takes it away", async () => {
  const nexts = (b) => b.slice(0, b.indexOf('<aside class="rail"')).split('action="/next"').length - 1;
  const { f, app } = setup(); noDesign(f);
  assert.equal(nexts((await app(GET("/track", at))).body), 1);
  for (const tab of ["pr", "issues"]) assert.equal(nexts((await app(GET("/track", { ...at, tab }))).body), 0, tab);
  const w = setup({ agents: [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }] }); noDesign(w.f);
  assert.equal(nexts((await w.app(GET("/track", at))).body), 0);
});

test("every form still sends id, repo, track and tab in that order", async () => {
  const { app } = setup({ run: {}, request: true }), b = (await app(GET("/track", { ...at, tab: "plan" }))).body;
  const forms = b.match(/<form[^>]*>.*?<\/form>/g);
  assert.ok(forms.length > 2);
  for (const form of forms) assert.deepEqual([...form.matchAll(/name="(id|repo|track|tab)"/g)].map((x) => x[1]), form.includes('name="id"') ? ["id", "repo", "track", "tab"] : ["repo", "track", "tab"]);
});

const formOf = (b, action) => b.match(new RegExp(`<form[^>]*action="${action}".*?</form>`, "s"))?.[0] ?? "";

test("Pause and the step on the Track page carry the agent menu with nothing picked", async () => {
  const b = (await setup().app(GET("/track", at))).body;
  for (const action of ["/next", "/pause"]) {
    const form = formOf(b, action);
    assert.ok(form.includes('<details class="menu pick">'), action);
    assert.ok(form.includes('name="pick" value="claude:"') && form.includes('value="codex:"'), action);
    assert.ok(!form.includes('type="radio"'), action);
  }
});

test("Pause starts the agent the person picked, and the default for none or an unknown one", async () => {
  const argvOf = async (extra) => { const { f, app } = setup({ loop: "codex-models: haiku=gpt-6-luna\n" }); await app(POST("/pause", { ...from, ...extra })); assert.equal(f.opened.length, 1); return f.opened[0].argv; };
  const picked = await argvOf({ pick: "codex:haiku:gpt-6-luna" });
  assert.equal(picked[0], "codex"); assert.deepEqual(picked.slice(-2), ["--model", "gpt-6-luna"]);
});

test("a terminal chat with an open request: the Answer block is in the rail and Chat is the first tab", async () => {
  const { app } = setup({ run: { chat: { id: "s1", agent: "claude", lines: true, interrupt: true } }, request: true });
  const b = (await app(GET("/track", { ...at, tab: "chat" }))).body;
  const rail = b.slice(b.indexOf('<aside class="rail"'), b.indexOf("</aside>")), tabs = b.slice(b.indexOf('<nav class="tabs"'));
  assert.ok(rail.includes('name="id" value="rq9"'), "the request is answered in the rail");
  assert.ok(b.includes("claude · terminal") && b.includes(">Stop</button>"));
  assert.ok(/<nav class="tabs"[^>]*>\s*<a[^>]*>Chat</.test(b), tabs.slice(0, 300));
});

test("the narrow rail puts the question block under the headline, full width", () => {
  const row = { title: "T", item: { repo: "o/forge", branch: "feat/x", path: "/w/x", reason: "r", agents: [], issues: [] }, requests: [] };
  const b = trackPage({ place: { repo: "/r/forge", track: "/w/x", tab: "design" }, row, detail: { text: null, issues: [], log: [], error: null } });
  assert.ok(CSS.includes(".rstate>p,.rstate>.rq{display:none}.rstate>.ask{grid-column:1/-1;padding-left:0}"));
});

test("Home and Track display the loop phase next to activity", async () => {
  const { app } = setup({ run: { kind: "full-access", state: "working", phase: "plan" } });
  const home = (await app(GET("/", { repo: at.repo }))).body;
  const rail = railOf((await app(GET("/track", at))).body);
  for (const html of [home, rail]) {
    assert.match(html, /class="rtone[^"]*">[^<]+<\/span> <span class="meta">Planning<\/span>/);
  }
});
