import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore } from "./fake.js";
import { emptyData } from "./load.js";
import { CSS } from "./page.js";

const mk = (i) => ({ url: `https://github.com/o/forge/issues/${i.number}`, createdAt: "2026-12-01T00:00:00Z", body: "", ...i });
const ISSUES = [
  mk({ number: 1, title: "Alpha", labels: [{ name: "bug" }] }),
  mk({ number: 2, title: "Beta", labels: [{ name: "bug" }, { name: "ui" }] }),
  mk({ number: 3, title: "Paused: Gamma", labels: [{ name: "paused" }], body: "Branch: `feat/gamma`" }),
];
const setup = ({ issues = ISSUES, over = {}, run } = {}) => {
  const f = fakeCore(over, run);
  f.core.repos = [{ root: "/r/forge", on: null, error: null, data: { ...emptyData(), nwo: "o/forge" } }];
  f.core.loaded = true;
  if (issues) f.A.cache.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: issues });
  return createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
};
const GET = (q) => ({ method: "GET", path: "/backlog", query: new URLSearchParams(q), form: new URLSearchParams(""), headers: {} });
const START = (n) => `href="/start?repo=%2Fr%2Fforge&amp;issue=${n}"`;

test("GET /backlog lists every issue, the chips and Start", async () => {
  const r = await setup()(GET("repo=/r/forge"));
  assert.equal(r.status, 200);
  for (const t of ["Alpha", "Beta", "Paused: Gamma", "Backlog · forge"]) assert.ok(r.body.includes(t), t);
  const at = ["bug 2", "paused 1", "ui 1"].map((c) => r.body.indexOf(">" + c + "<"));
  assert.ok(at[0] > 0 && at[0] < at[1] && at[1] < at[2], String(at));
  assert.ok(r.body.includes(`<a ${START(1)} class="btn">Start</a>`));
  assert.ok(r.body.includes(`<a ${START(3)} class="btn">Resume</a>`));
  assert.ok(!r.body.includes("<style") && !r.body.includes(' style="'));
});

const repoOf = (root, n) => ({ root, on: null, error: null, data: { ...emptyData(), nwo: "o/" + n } });

test("one repository: no repository menu on the Backlog page, the name stays", async () => {
  const r = await setup()(GET("repo=/r/forge"));
  assert.ok(!r.body.includes('<details class="menu">'));
  assert.ok(r.body.includes("Backlog · forge") && r.body.includes('<span class="sub">forge</span>'));
});

test("two repositories whose folders share a name: the menu labels them with two path segments", async () => {
  const f = fakeCore();
  f.core.repos = [repoOf("/h/Code/forge", "forge"), repoOf("/h/clones/forge", "forge"), repoOf("/c/rcai", "rcai")];
  f.core.loaded = true;
  f.A.cache.set(f.core.issuesKey(null, "/h/Code/forge"), { at: Date.now(), data: ISSUES });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  const b = (await app(GET("repo=/h/Code/forge"))).body;
  assert.ok(b.includes(">Code/forge<") && b.includes(">clones/forge<") && b.includes(">rcai<"));
  assert.ok(/<summary[^>]*>Code\/forge/.test(b));
  f.core.repos = [repoOf("/a/Code/forge", "forge"), repoOf("/b/Code/forge", "forge")];
  const same = (await app(GET("repo=/a/Code/forge"))).body;
  assert.ok(same.includes(">a/Code/forge<") && same.includes(">b/Code/forge<"));
});

test("two repositories: the Backlog page has the repository menu", async () => {
  const f = fakeCore();
  f.core.repos = [repoOf("/r/forge", "forge"), repoOf("/c/rcai", "rcai")];
  f.core.loaded = true;
  f.A.cache.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: ISSUES });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  const b = (await app(GET("repo=/r/forge"))).body;
  assert.ok(b.includes('<details class="menu">') && b.includes('title="Show another repository\'s backlog"'));
  assert.ok(b.includes('<a href="/backlog?repo=%2Fc%2Frcai" class="opt">'));
  assert.ok(b.includes('<a href="/backlog?repo=%2Fr%2Fforge" class="opt on">'));
  const o = await app(GET("repo=/c/rcai"));
  assert.equal(o.status, 200);
  assert.ok(o.body.includes("Backlog · rcai"));
});

test("labels and search narrow the list", async () => {
  const app = setup();
  const l = (await app(GET("repo=/r/forge&label=bug&label=ui"))).body;
  assert.ok(l.includes("Beta") && !l.includes("Alpha"));
  const q = (await app(GET("repo=/r/forge&q=alp"))).body;
  assert.ok(q.includes("Alpha") && !q.includes("Beta"));
  const n = (await app(GET("repo=/r/forge&q=%232"))).body;
  assert.ok(n.includes("Beta") && !n.includes("Alpha"));
  const z = (await app(GET("repo=/r/forge&q=zzz&label=bug"))).body;
  assert.ok(z.includes('<div class="invite"><h3>No issue matches &quot;zzz&quot; with bug</h3>'));
  assert.ok(z.includes('>Clear the search</a>') && z.includes('href="/backlog?repo=%2Fr%2Fforge"'));
  assert.ok(z.includes('>Start from a brief</a>') && z.includes('href="/start?repo=%2Fr%2Fforge"'));
  assert.ok(/<div class="invite" hidden>/.test((await app(GET("repo=/r/forge"))).body)); // the script shows it when a typed search leaves nothing
});

test("no multiplexer: no Start link", async () => {
  const r = await setup({ over: { up: () => false } })(GET("repo=/r/forge"));
  assert.ok(!r.body.includes("/start?"));
});

test("an issue title is escaped", async () => {
  const r = await setup({ issues: [mk({ number: 5, title: "<i>x</i>", labels: [] })] })(GET("repo=/r/forge"));
  assert.ok(r.body.includes("&lt;i&gt;x&lt;/i&gt;") && !r.body.includes("<i>x</i>"));
});

test("no cache and gh failing says so", async () => {
  const r = await setup({ issues: null })(GET("repo=/r/forge"));
  assert.ok(r.body.includes("gh unavailable — the backlog may be stale"));
});

test("no repository goes home", async () => {
  const f = fakeCore();
  const r = await createApp({ core: f.core, A: f.A, auto: false })(GET(""));
  assert.equal(r.status, 303);
});

// The search box is always in the page, so Backlog never loads itself again: a reload would empty what is typed.
test("Backlog has the search box and no reload tag, with or without a search", async () => {
  const app = setup();
  for (const q of ["repo=/r/forge", "repo=/r/forge&label=bug&q=alp"]) {
    const b = (await app(GET(q))).body;
    assert.ok(!b.includes("refresh"), q);
    assert.ok(/<form method="get" action="\/backlog"[^>]*>/.test(b));
  }
});

test("the search form carries the repository, the labels and the filter, and has no script need", async () => {
  const b = (await setup()(GET("repo=/r/forge&label=bug&q=alp&by=agent"))).body;
  assert.ok(b.includes('<input type="search" name="q" value="alp" placeholder="Search issues" data-filter="#bl">'));
  for (const s of ['<input type="hidden" name="repo" value="/r/forge">', '<input type="hidden" name="label" value="bug">', '<input type="hidden" name="by" value="agent">']) assert.ok(b.includes(s), s);
  assert.ok(!b.includes("find=1") && !b.includes("autofocus"));
  assert.ok(b.includes('id="bl"'));
});

test("a label chip toggles that label and the picked one says so", async () => {
  const b = (await setup()(GET("repo=/r/forge&label=bug"))).body;
  assert.ok(b.includes('<a href="/backlog?repo=%2Fr%2Fforge" class="chip on" aria-current="true">bug 2</a>'));
  assert.ok(b.includes('<a href="/backlog?repo=%2Fr%2Fforge&amp;label=bug&amp;label=ui" class="chip">ui 1</a>'));
});

const AGENT = mk({ number: 11, title: "[p2] Agent made", labels: [{ name: "bug" }], body: "Found in review.\nFrom PR #9", author: { login: "bot" } });
const MINE = mk({ number: 12, title: "Mine", labels: [], body: "", author: { login: "jason" } });
const OTHER = mk({ number: 13, title: "Theirs", labels: [], body: "", author: { login: "sam" } });
test("the three filters narrow by who made the issue", async () => {
  const f = fakeCore();
  f.core.repos = [{ root: "/r/forge", on: null, error: null, data: { ...emptyData() } }];
  f.core.loaded = true;
  f.A.cache.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: [AGENT, MINE, OTHER] });
  f.A.cache.set("forge.repo.:/r/forge", { worktrees: [] });
  f.A.cache.set("forge.gh.me:", { data: "jason" });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  const all = (await app(GET("repo=/r/forge"))).body;
  for (const t of ["Agent made", "Mine", "Theirs"]) assert.ok(all.includes(t), t);
  assert.ok(all.includes('class="chip on" aria-current="true">All</a>'));
  for (const t of ["Created by agents", "Yours"]) assert.ok(all.includes(">" + t + "</a>"), t);
  const agent = (await app(GET("repo=/r/forge&by=agent"))).body;
  assert.ok(agent.includes("Agent made") && !agent.includes("Theirs") && !agent.includes(">Mine<"));
  assert.ok(agent.includes('aria-current="true">Created by agents</a>'));
  const yours = (await app(GET("repo=/r/forge&by=yours"))).body;
  assert.ok(yours.includes(">Mine<") && !yours.includes("Theirs") && !yours.includes("Agent made"));
  assert.ok((await app(GET("repo=/r/forge&by=agent&label=bug"))).body.includes('name="by" value="agent"'));
  assert.ok(agent.includes('href="/backlog?repo=%2Fr%2Fforge&amp;by=agent&amp;label=bug"'));
});

test("with no GitHub login there is no Yours link, and by=yours shows everything", async () => {
  const b = (await setup()(GET("repo=/r/forge&by=yours"))).body;
  assert.ok(!b.includes(">Yours</a>") && b.includes("Alpha") && b.includes("Beta"));
});

test("a row shows its sub, From and By, and the header names the columns", async () => {
  const b = (await setup({ issues: [AGENT, MINE] })(GET("repo=/r/forge"))).body;
  assert.ok(b.includes('<span class="meta">Found in review.</span>'));
  assert.ok(b.includes('<span class="c-from">From PR #9</span>'));
  assert.ok(b.includes('<span class="c-by"><span class="by agent">agent</span></span>'));
  assert.ok(b.includes('<span class="tag">bug</span>'));
  assert.ok(b.includes('data-text="11 [p2] agent made found in review. bug"'));
  for (const c of ["Issue", "Title", "Labels", "From", "By", "Age"]) assert.ok(b.includes(`>${c}</span>`), c);
  assert.ok(CSS.includes("container:bl/inline-size") && CSS.includes("@container bl (max-width:900px)") && CSS.includes("@container bl (max-width:640px)"));
});
