import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { CSS } from "./page.js";
import { EMPTY, MOCK_LIST } from "./model.js";
import { TONE_LABEL } from "./design.js";
import { tabEmpty } from "./app/logic.js";

const PLAN = "# Plan\n\n## Task 1\n**First <b>thing</b>**\n\n## Task 2\n**Second thing**\n";
const FILES = { "/w/feat-x/docs/decisions/x.md": "# The design\n\n<script>alert(1)</script>", "/w/feat-x/docs/plans/x.md": PLAN };
// The seeded track /w/feat-x with a design, a plan, a draft pull request #12 that closes #7, and an agent. run: an engine run on its branch.
const setup = ({ run = null, request = null, agents = [], up = true, over = {}, git = {}, loop = null } = {}) => {
  const f = fakeCore({ readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); }, agents: () => agents, up: () => up, ...over }, (cmd, args) =>
    cmd === "sh" && args[1] === MOCK_LIST ? { code: 0, stdout: "" } : loop && cmd === "cat" ? { code: 0, stdout: "echo" } : loop && cmd === "bash" ? { code: 0, stdout: loop } : cmd === "git" ? args.includes("--show-current") ? git : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd <i>it</i>\n" } : cmd === "muster" ? { code: 0, stdout: "Merged." }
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
const home = async (app, q = { repo: "/r/forge" }) => JSON.parse((await app(GET("/api/home", q))).body);
const rowsOf = (d) => d.lanes.flatMap((l) => l.rows);
const at = { repo: "/r/forge", path: "/w/feat-x" }, from = { repo: "/r/forge", track: "/w/feat-x", tab: "plan", branch: "feat/x" };
const tk = async (app, q = { ...at, tab: "design" }, status = 200) => { const r = await app(GET("/api/track", q)); assert.equal(r.status, status); return JSON.parse(r.body); }; // GET /api/track as data
const flat = (v) => (typeof v === "string" ? v : v && typeof v === "object" ? Object.values(v).map(flat).join("\n") : ""); // every string of it, to look for a text
const acted = (d, post) => (d.rail?.acts ?? []).some((a) => a.post === post);
const stepOf = (d) => d.rail.acts.find((a) => a.post === "/next").fields.step;
const back = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan";

test("a track row links to its page; a draft row and a run with no worktree do not", async () => {
  const rows = rowsOf(await home(setup().app));
  assert.equal(rows.find((r) => r.title === "Feature x").href, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x");
  assert.equal(rows.filter((r) => r.href).length, 1);
});

test("a track of another repository than the address names, or than the first one, has its own repository in every form", async () => {
  const { f, app } = setup();
  f.core.repos.unshift({ root: "/r/first", on: null, error: null, data: { ...f.core.repos[0].data, nwo: "o/first", worktrees: [], docs: {}, prs: [], drafts: [] } });
  for (const q of [{ path: at.path }, { path: at.path, repo: "/r/first" }]) { const d = await tk(app, q); assert.deepEqual([d.place.repo, d.rail.acts.find((a) => a.post === "/next").fields.repo], ["/r/forge", "/r/forge"], JSON.stringify(q)); }
});

test("the page shows the design, the agents and the commits", async () => {
  const { app } = setup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] }), d = await tk(app), b = flat(d);
  for (const s of ["Pause → issue", "<h1>The design</h1>", "&lt;script&gt;alert(1)&lt;/script&gt;", "feat/x", "t3", "a1b2c3d", "Add <i>it</i>"]) assert.ok(b.includes(s), s);
  assert.ok(acted(d, "/pause") && acted(d, "/next"));
});


test("each tab shows its own part, and an unknown tab is the overview", async () => {
  const { app } = setup(), tab = (t) => tk(app, { ...at, tab: t });
  const plan = await tab("plan");
  assert.deepEqual(plan.pane.tasks.map((k) => [k.done, k.title]), [[true, "First <b>thing</b>"], [false, "Second thing"]]);
  assert.ok(plan.pane.html.includes("<h1>Plan</h1>"));
  assert.ok((await tab("pr")).pane.html.includes("About <strong>it</strong>"));
  assert.equal((await tab("overview")).pane.issues[0].url, "https://github.com/o/forge/issues/7");
  for (const t of ["nope", "overview", "issues"]) assert.deepEqual([(await tab(t)).place.tab, (await tab(t)).pane.tasks], ["overview", plan.pane.tasks], t);
});

test("a path that is no track of the server reads nothing and goes Home", async () => {
  const { f, app } = setup();
  assert.equal((await tk(app, { repo: "/r/forge", path: "/etc" }, 404)).location, "/?repo=%2Fr%2Fforge&gone=1");
  assert.equal(f.calls.length, 0);
  assert.equal((await tk(app, { repo: "/r/forge", path: "/etc", auto: "1" }, 404)).location, "/?repo=%2Fr%2Fforge&auto=1&gone=1"); // a page that loads itself keeps auto=1 on the way Home
  assert.match((await home(app, { repo: "/r/forge", gone: "1" })).toasts[0].title, /That track is gone/);
});

test("a missing file says so", async () => {
  const { f, app } = setup();
  f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: "docs/plans/gone.md", designText: "" };
  assert.equal(tabEmpty(await tk(app)).title, "No design.");
  assert.match((await tk(app, { ...at, tab: "plan" })).error, /^can't read docs\/plans\/gone\.md/);
});

test("Pause starts the pause skill in the worktree once, and comes back to the page", async () => {
  const { f, app } = setup();
  const r = await app(POST("/pause", from));
  assert.equal(r.headers.location, back);
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/w/feat-x"); assert.equal(f.opened[0].task, "/forge:pause");
  const d = await tk(app);
  assert.ok(flat(d.toasts).includes("Agent started in /w/feat-x")); assert.ok(!acted(d, "/pause"));
  await app(POST("/pause", from));
  assert.equal(f.opened.length, 1);
});

test("Pause is refused for an unknown path, with no multiplexer, and while a run owns the worktree", async () => {
  for (const [opts, track] of [[{}, "/etc"], [{ up: false }, "/w/feat-x"], [{ run: { state: "working" } }, "/w/feat-x"]]) {
    const { f, app } = setup(opts);
    assert.ok(!acted(await tk(app, { repo: "/r/forge", path: track }, track === "/etc" ? 404 : 200), "/pause"));
    await app(POST("/pause", { ...from, track }));
    assert.equal(f.opened.length, 0);
  }
});

test("a request is answered on the page: its confirm page, Cancel and the answer all come back to it", async () => {
  const { f, app } = setup({ run: {}, request: true });
  const d = await tk(app, { ...at, tab: "plan" });
  assert.equal(d.rail.ask.requests[0].id, "rq9");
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
  assert.ok(!flat((await tk(app, { ...at, auto: "1" })).toasts).includes("This row changed"));
  assert.ok(flat((await tk(app)).toasts).includes("This row changed"));
});

test("when a tap ends the track, Home shows what the tap did", async () => {
  const { f, app } = setup();
  await app(POST("/pause", from));
  f.core.repos[0].data.worktrees.pop();
  await tk(app, at, 404);
  const [toast, ...more] = (await home(app, { repo: "/r/forge", gone: "1" })).toasts;
  assert.match(toast.title, /Agent started in \/w\/feat-x/); assert.equal(more.length, 0); assert.ok(!toast.title.includes("That track is gone"));
});

test("Pause and the next step read the engine first: a run that took the worktree since is not joined by a second agent", async () => {
  for (const [path, body] of [["/pause", from], ["/next", { ...from, key: "t::/w/feat-x", step: "" }]]) {
    const { f, app } = setup();
    if (path === "/next") body.step = stepOf(await tk(app));
    f.core.loadMuster = async () => { f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "working", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main" }); };
    await app(POST(path, body));
    assert.equal(f.opened.length, 0, path);
  }
});

test("Pause and the next step stop each other: one tap starts one agent", async () => {
  for (const order of [["/pause", "/next"], ["/next", "/pause"]]) {
    const { f, app } = setup();
    f.core.refreshHome = async () => {}; // a step loads everything again: keep the seeded data
    const step = stepOf(await tk(app));
    for (const path of order) await app(POST(path, { ...from, key: "t::/w/feat-x", step }));
    assert.equal(f.opened.length, 1, order.join());
    const d = await tk(app);
    assert.ok(!acted(d, "/pause") && !acted(d, "/next")); assert.equal(flat(d.rail.acts).split("Started").length, 2);
  }
});

test("Refresh on the page reads the open tab again", async () => {
  const { f, app } = setup(), views = () => f.calls.filter((c) => c.cmd === "gh" && c.args[0] === "pr" && c.args[1] === "view").length;
  f.core.refreshHome = async () => { f.core.force = false; };
  await tk(app, { ...at, tab: "pr" }); await tk(app, { ...at, tab: "pr" });
  assert.equal(views(), 1);
  await app(POST("/refresh", { ...from, tab: "pr" }));
  assert.equal(views(), 2); assert.equal(f.core.force, false);
});

test("a page that loads itself does not use up the line when its track is gone", async () => {
  const { f, app } = setup();
  await app(POST("/pause", from));
  f.core.repos[0].data.worktrees.pop();
  assert.equal((await tk(app, { ...at, auto: "1" }, 404)).location, "/?repo=%2Fr%2Fforge&auto=1&gone=1");
  await home(app, { repo: "/r/forge", auto: "1" });
  assert.match((await home(app, { repo: "/r/forge" })).toasts[0].title, /Agent started in \/w\/feat-x/);
});

const later = (t, ms) => { const now = Date.now(); t.mock.method(Date, "now", () => now + ms); };
const pauses = (d) => acted(d, "/pause");

test("a pause agent that works for more than a minute is not joined by a second one (#543)", async (t) => {
  const agents = [], { f, app } = setup({ agents, over: { openAgent: async (o) => { f.opened.push(o); return { folder: o.folder, address: "t9" }; } } });
  await app(POST("/pause", from));
  later(t, 10 * 60000);
  for (const status of ["working", "blocked"]) {
    agents.splice(0, 9, { address: "t9", status, key: "claude", cwd: "/w/feat-x" });
    assert.ok(!pauses(await tk(app)), status);
    await app(POST("/pause", from));
    assert.equal(f.opened.length, 1, status);
  }
  agents.splice(0, 9, { address: "t9", status: "done", key: "claude", cwd: "/w/feat-x" }); // it stopped and the track is still there
  assert.ok(pauses(await tk(app)));
  await app(POST("/pause", from));
  assert.equal(f.opened.length, 2);
});

test("an agent that a step started does not hold Pause back after the minute (#543)", async (t) => {
  const agents = [], { f, app } = setup({ agents, over: { openAgent: async (o) => { f.opened.push(o); return { folder: o.folder, address: "t9" }; } } });
  f.core.refreshHome = async () => {};
  const step = stepOf(await tk(app));
  await app(POST("/next", { ...from, key: "t::/w/feat-x", step }));
  agents.push({ address: "t9", status: "working", key: "claude", cwd: "/w/feat-x" });
  later(t, 10 * 60000);
  assert.ok(pauses(await tk(app)));
});

test("Pause and the next step are refused when the worktree left the branch the page showed (#544)", async () => {
  for (const [git, branch, data] of [[{ branch: "feat/other" }, "feat/x", "feat/x"], [{ branch: "feat/other" }, "feat/x", "feat/other"], [{ branch: "" }, "feat/x", "feat/x"], [{}, "", "feat/x"]]) for (const path of ["/pause", "/next"]) {
    const { f, app } = setup({ git });
    const page = await tk(app), step = stepOf(page);
    assert.deepEqual(page.rail.acts.map((a) => a.fields.branch), ["feat/x", "feat/x"]); // in both forms
    f.core.repos[0].data.worktrees[1].branch = data; // the server's own data can be as old as the page, or newer
    await app(POST(path, { ...from, branch, key: "t::/w/feat-x", step }));
    assert.equal(f.opened.length, 0, path);
    assert.ok(flat((await tk(app)).toasts).includes("Nothing ran"), path);
  }
});

test("a line that a track is gone never shows on another track (#545)", async () => {
  const { app } = setup();
  const r = await tk(app, { repo: "/r/forge", path: "/w/gone", auto: "1" }, 404);
  assert.match((await home(app, Object.fromEntries(new URLSearchParams(r.location.slice(2))))).toasts[0].title, /That track is gone/);
  assert.ok(!flat((await tk(app)).toasts).includes("That track is gone"));
});

test("Pause and the next step run nothing when the engine's runs cannot be read (#545)", async () => {
  for (const path of ["/pause", "/next"]) for (const load of [(f) => async () => false, (f) => async () => { f.store.get("forge.muster.").files.error = "status exited 1"; },
    (f) => async () => { f.store.set("forge.muster.", { files: { ok: false, error: "database is locked" } }); }]) { // the last one: the first read after the server started
    const { f, app } = setup();
    const step = stepOf(await tk(app));
    f.core.loadMuster = load(f);
    await app(POST(path, { ...from, key: "t::/w/feat-x", step }));
    assert.equal(f.opened.length, 0, path);
    assert.ok(flat((await tk(app)).toasts).includes("Nothing ran"), path);
  }
});

test("a run that appears within the minute does not give Pause or the step back (#545)", async () => {
  for (const path of ["/pause", "/next"]) {
    const { f, app } = setup();
    f.core.refreshHome = async () => {};
    const step = stepOf(await tk(app));
    await app(POST(path, { ...from, key: "t::/w/feat-x", step }));
    f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12" });
    const d = await tk(app);
    assert.ok(flat(d.rail.acts).includes("Started") && !pauses(d) && !acted(d, "/next"), path);
    await app(POST("/pause", from));
    assert.equal(f.opened.length, 1, path);
  }
});

test("Pause comes back after the minute while the step's agent works in a place the track does not show", async (t) => {
  const agents = [], { f, app } = setup({ agents, over: { openAgent: async (o) => { f.opened.push(o); return { folder: o.folder, address: "t9" }; } } });
  f.core.refreshHome = async () => {};
  const step = stepOf(await tk(app));
  await app(POST("/next", { ...from, key: "t::/w/feat-x", step }));
  agents.push({ address: "t9", status: "working", key: "claude", cwd: "/elsewhere" });
  later(t, 10 * 60000);
  const d = await tk(app);
  assert.ok(flat(d.rail.acts).includes("Started") && pauses(d));
});

test("the Chat tab is always there; with no chat it is empty and says why", async () => {
  const chat = { id: "s1", agent: "claude", lines: true, interrupt: true };
  const on = await tk(setup({ run: { chat } }).app, { ...at, tab: "chat" });
  assert.deepEqual([on.place.tab, on.tabs.find((t) => t.key === "chat").empty], ["chat", false]);
  assert.ok(on.chat.html.includes('action="/chat/send"') && !on.chat.html.includes("<script") && !on.chat.html.includes("<noscript>"));
  const other = await tk(setup({ run: { chat } }).app, { ...at, tab: "design" });
  assert.deepEqual([other.place.tab, other.chat.id], ["design", "s1"]); // the chat is in the data on every tab
  const off = await tk(setup().app, { ...at, tab: "chat" });
  assert.deepEqual([off.place.tab, off.chat, tabEmpty(off).title], ["chat", null, "No chat."]);
});


test("GET /api/track: tab=mockups is no address: it answers as the overview", async () => {
  const d = await tk(setup().app, { ...at, tab: "mockups" });
  assert.deepEqual([d.place.tab, d.tabs.find((t) => t.on).key, d.pane.kind], ["overview", "overview", "overview"]);
});

const noDesign = (f) => { f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; };

test("the rail holds the state of the track, in order", async () => {
  const { app } = setup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] }), d = await tk(app, { ...at, tab: "chat" });
  assert.ok(Object.values(TONE_LABEL).includes(d.rail.state.label));
  assert.deepEqual(d.rail.acts.map((a) => a.post), ["/next", "/pause"]);
  assert.deepEqual(Object.keys(d.rail.state).filter((k) => ["plan", "pr", "agents", "commit"].includes(k)), ["plan", "pr", "agents", "commit"]);
});


test("an empty rail says what is missing", async () => {
  const { f, app } = setup(); noDesign(f);
  f.core.repos[0].data.prs = [];
  const s = (await tk(app)).rail.state;
  assert.deepEqual([s.plan.empty, s.pr.empty, s.emptyAgents], [EMPTY.plan, EMPTY.pr, "No agent is on this track."]);
});

test("the pull request shows its checks", async () => {
  const { f, app } = setup();
  f.core.repos[0].data.prs[0].checks = { passed: 14, failed: 0, running: 1 };
  assert.deepEqual((await tk(app)).rail.state.pr.checks, { passed: 14, failed: 0, running: 1 });
});

test("an empty design tab offers the step again, an empty pr or terminal tab does not, and a working agent takes it away", async () => {
  const { f, app } = setup(); noDesign(f);
  assert.equal((await tk(app)).pane.step, true);
  for (const tab of ["pr", "terminal"]) assert.equal((await tk(app, { ...at, tab })).pane.step ?? false, false, tab);
  const w = setup({ agents: [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }] }); noDesign(w.f);
  assert.equal((await tk(w.app)).pane.step, false);
});

test("every button still sends repo, track and tab in that order", async () => {
  const { app } = setup({ run: {}, request: true }), d = await tk(app, { ...at, tab: "plan" });
  assert.ok(d.rail.acts.length > 0);
  for (const a of d.rail.acts) assert.deepEqual(Object.keys(a.fields).slice(0, 3), ["repo", "track", "tab"]);
});

test("Pause and the step on the Track page carry the agent menu with nothing picked", async () => {
  const d = await tk(setup().app);
  assert.deepEqual(d.rail.acts.map((a) => [a.post, a.pick]), [["/next", true], ["/pause", true]]);
  assert.ok(d.picks.some((r) => flat(r).includes("claude")) && d.picks.some((r) => flat(r).includes("codex")));
});

test("Pause starts the agent the person picked, and the default for none or an unknown one", async () => {
  const argvOf = async (extra) => { const { f, app } = setup({ loop: "codex-models: haiku=gpt-6-luna\n" }); await app(POST("/pause", { ...from, ...extra })); assert.equal(f.opened.length, 1); return f.opened[0].argv; };
  const picked = await argvOf({ pick: "codex:haiku:gpt-6-luna" });
  assert.equal(picked[0], "codex"); assert.deepEqual(picked.slice(-2), ["--model", "gpt-6-luna"]);
});

test("a terminal chat with an open request: the Answer block is in the data of the Chat tab too", async () => {
  const { app } = setup({ run: { chat: { id: "s1", agent: "claude", lines: true, interrupt: true } }, request: true });
  const d = await tk(app, { ...at, tab: "chat" });
  assert.equal(d.rail.ask.requests[0].id, "rq9", "the request is answered in the rail");
  assert.ok(d.chat.html.includes("claude · terminal") && d.chat.html.includes(">Stop</button>"));
  assert.equal(tabEmpty(d), null);
});

test("a low Track keeps its foot when it contains Stop", () => {
  assert.ok(CSS.includes('@media(max-height:400px){.track:has(.tbd .ask) .tft:not(:has(form[action="/stop"])){display:none}}'));
});

test("in a narrow frame the facts are the end of the Overview, and the questions stay on every tab", () => {
  assert.ok(CSS.includes(".track:not(.t-overview) .tfx{display:none}"));
  assert.ok(!/\.tcd[^{}]*\{[^}]*display:none/.test(CSS.replaceAll(".tcd .acts:not(:has(*)){display:none}", "").replaceAll(/\.talks[^{]*:not\(:has\([^{]*\{display:none\}/g, "")));
});

test("Home and Track display the loop phase next to activity", async () => {
  const { app } = setup({ run: { kind: "full-access", state: "working", phase: "build" } });
  assert.equal(rowsOf(await home(app)).find((r) => r.title === "Feature x").t.phase.word, "Building");
  assert.equal((await tk(app)).rail.state.phase, "Building");
});

// What tabEmpty reads of GET /api/track. has: the tabs that have something.
const EMPTY_OF = (on, { has = [], at: phase = null, where = "terminal", group = "work", requests = [], step = false, edit = null } = {}) => tabEmpty({ tabs: ["overview", "chat", "terminal", "plan", "design", "pr"].map((key) => ({ key, on: key === on, empty: key !== "overview" && !has.includes(key) })),
  t: { phase: phase === null ? null : { at: phase }, runs: { where }, status: { group }, repo: { root: "/r/forge", label: "forge" } }, pane: { step, edit, why: "This worktree is unavailable." }, rail: { ask: { requests } } });
test("an empty tab says what is missing, why, and one way on", () => {
  const says = (...a) => { const e = EMPTY_OF(...a); return [e.title, e.text, e.act.label, e.act.tab ?? e.act.href]; };
  assert.deepEqual(says("plan", { has: ["design"] }), ["No plan.", "The design comes first.", "Read the design", "design"]);
  assert.deepEqual(says("plan", { has: ["chat"], at: 1 }), ["No plan.", "The agent is writing it now.", "Open the chat", "chat"]);
  assert.deepEqual(says("plan", { at: 1, group: "idle" }), ["No plan.", "No agent is writing it now.", "See the overview", "overview"]);
  assert.deepEqual(says("plan", { at: 2, where: "sandbox" }), ["No plan.", "This work went straight to the build.", "See its steps", "chat"]);
  assert.deepEqual(says("design", { has: ["plan"], at: 2 }), ["No design.", "This work was small enough to start with a plan.", "Read the plan", "plan"]);
  assert.deepEqual(says("design", { at: 2 }), ["No design.", "This work went straight to the build.", "See the overview", "overview"]);
  assert.deepEqual(says("design", { has: ["chat"], at: 0 }), ["No design.", "The agent is still working on it.", "Open the chat", "chat"]);
  assert.deepEqual(says("pr", { has: ["plan"], at: 1 }), ["No pull request.", "The agent opens a draft when it starts to build.", "Read the plan", "plan"]);
  assert.deepEqual(says("terminal"), ["No terminal.", "This worktree is unavailable.", "See the overview", "overview"]);
  assert.deepEqual(says("chat", { where: "sandbox" }), ["No chat yet.", "The assistant opens when this run has a track.", "See the overview", "overview"]);
  assert.deepEqual(says("chat").slice(0, 2), ["No chat.", "No agent on this track can chat now."]);
  assert.deepEqual([EMPTY_OF("design", { step: true }).step, EMPTY_OF("design").step], [true, false]); // the row's step fills it
});
test("a tab with something to show has no empty state; an open editor is never replaced by one", () => {
  for (const tab of ["chat", "terminal", "plan", "design", "pr"]) assert.equal(EMPTY_OF(tab, { has: [tab] }), null, tab);
  assert.equal(EMPTY_OF("overview"), null);
  assert.equal(EMPTY_OF("plan", { edit: { text: "typed" } }), null); // the file went while a person edits it
});
test("the folded header is one column: left of the tabs on the full page, right of them in the side panel", () => {
  const folded = ".track:is(.compact,.low.talks)", page = ".track.page:is(.compact,.low.talks)";
  assert.ok(CSS.includes(folded + " .thd{display:block;grid-area:1/2}"), "no empty column of the phases");
  assert.ok(CSS.includes(folded + "{display:grid;grid-template-columns:minmax(0,1fr) auto;") && CSS.includes(folded + " .tabs{grid-area:1/1;"), "the side panel: the tabs, then the header");
  assert.ok(CSS.includes(page + "{grid-template-columns:auto minmax(0,1fr)}" + page + " .thd{grid-area:1/1}" + page + " .tabs{grid-area:1/2}"), "the full page: the header, then the tabs");
  const phone = CSS.slice(CSS.indexOf("@media(max-width:639px){#decision{"));
  assert.ok(phone.startsWith("@media") && phone.slice(0, phone.indexOf("\n")).includes(page + " .thd{padding-inline:0}" + page + " .tabs{padding-inline:0 15px}" + page + " .tabs a{flex:1 0 auto;justify-content:center;padding:0 1px}"), "a phone: room for all tabs, and the last one stays 16 px from the edge");
  assert.ok(phone.slice(0, phone.indexOf("\n")).includes(page + ":has(.tjump) .tabs small{display:none}"), "a phone with the yellow dot: the tab names, without their counts");
  assert.ok(CSS.includes("@media(max-width:379px){" + page + " .tabs small{display:none}}"), "a narrow phone: no room for the counts, with or without the dot");
});
