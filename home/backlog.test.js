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

const GET = (q, path = "/api/backlog") => ({ method: "GET", path, query: new URLSearchParams(q), form: new URLSearchParams(""), headers: {} });
const api = async (app, q) => JSON.parse((await app(GET(q))).body);
const titles = (j) => j.rows.map((r) => r.title);

test("GET /api/backlog lists every issue, the chips and Start", async () => {
  const r = await setup()(GET("repo=/r/forge"));
  assert.equal(r.status, 200);
  const j = JSON.parse(r.body);
  assert.deepEqual(titles(j), ["Alpha", "Beta", "Paused: Gamma"]);
  assert.equal(j.here.name, "forge");
  assert.deepEqual(j.labels.map((l) => l.name + " " + l.count), ["bug 2", "paused 1", "ui 1"]);
  assert.deepEqual(j.rows.map((x) => [x.number, x.start]), [[1, "Start"], [2, "Start"], [3, "Resume"]]);
});

const repoOf = (root, n) => ({ root, on: null, error: null, data: { ...emptyData(), nwo: "o/" + n } });

test("one repository: no repository menu on the Backlog page, the name stays", async () => {
  const j = await api(setup(), "repo=/r/forge");
  assert.equal(j.repos.length, 1);
  assert.equal(j.here.name, "forge");
});

test("two repositories whose folders share a name: the menu labels them with two path segments", async () => {
  const f = fakeCore();
  f.core.repos = [repoOf("/h/Code/forge", "forge"), repoOf("/h/clones/forge", "forge"), repoOf("/c/rcai", "rcai")];
  f.core.loaded = true;
  f.A.cache.set(f.core.issuesKey(null, "/h/Code/forge"), { at: Date.now(), data: ISSUES });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  const j = await api(app, "repo=/h/Code/forge");
  assert.deepEqual(j.repos.map((r) => r.label), ["Code/forge", "clones/forge", "rcai"]);
  assert.equal(j.here.root, "/h/Code/forge");
  f.core.repos = [repoOf("/a/Code/forge", "forge"), repoOf("/b/Code/forge", "forge")];
  const same = await api(app, "repo=/a/Code/forge");
  assert.deepEqual(same.repos.map((r) => r.label), ["a/Code/forge", "b/Code/forge"]);
});

test("two repositories: the Backlog page has the repository menu", async () => {
  const f = fakeCore();
  f.core.repos = [repoOf("/r/forge", "forge"), repoOf("/c/rcai", "rcai")];
  f.core.loaded = true;
  f.A.cache.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: ISSUES });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  const j = await api(app, "repo=/r/forge");
  assert.deepEqual(j.repos, [{ root: "/r/forge", label: "forge" }, { root: "/c/rcai", label: "rcai" }]);
  assert.equal(j.here.root, "/r/forge");
  const o = await app(GET("repo=/c/rcai"));
  assert.equal(o.status, 200);
  assert.equal(JSON.parse(o.body).here.name, "rcai");
});

test("labels and search narrow the list", async () => {
  const app = setup();
  assert.deepEqual(titles(await api(app, "repo=/r/forge&label=bug&label=ui")), ["Beta"]);
  assert.deepEqual(titles(await api(app, "repo=/r/forge&q=alp")), ["Alpha"]);
  assert.deepEqual(titles(await api(app, "repo=/r/forge&q=%232")), ["Beta"]);
  const z = await api(app, "repo=/r/forge&q=zzz&label=bug");
  assert.deepEqual(z.rows, []);
  assert.equal(z.invite, 'No issue matches "zzz" with bug');
});

test("no multiplexer: a row still says Start or Resume, and Home's own rule turns the button off", async () => {
  const j = await api(setup({ over: { up: () => false } }), "repo=/r/forge");
  assert.equal(j.up, false);
  assert.deepEqual(j.rows.map((r) => [r.number, r.start]), [[1, "Start"], [2, "Start"], [3, "Resume"]]);
});

test("an issue title is plain text in the data", async () => {
  const j = await api(setup({ issues: [mk({ number: 5, title: "<i>x</i>", labels: [] })] }), "repo=/r/forge");
  assert.equal(j.rows[0].title, "<i>x</i>");
});

test("no cache and gh failing says so", async () => {
  const j = await api(setup({ issues: null }), "repo=/r/forge");
  assert.equal(j.stale, true);
});

test("no repository: the data is a 404 with a reason, not a redirect", async () => {
  const f = fakeCore();
  f.core.loaded = true;
  const r = await createApp({ core: f.core, A: f.A, auto: false })(GET(""));
  assert.equal(r.status, 404);
  assert.equal(JSON.parse(r.body).error, "No such repository.");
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
  const all = await api(app, "repo=/r/forge");
  assert.deepEqual(titles(all), ["[p2] Agent made", "Mine", "Theirs"]);
  assert.deepEqual(all.filters, [{ key: "all", label: "All", on: true }, { key: "agent", label: "Created by agents", on: false }, { key: "yours", label: "Yours", on: false }]);
  const agent = await api(app, "repo=/r/forge&by=agent");
  assert.deepEqual(titles(agent), ["[p2] Agent made"]);
  assert.deepEqual(agent.filters.filter((x) => x.on).map((x) => x.label), ["Created by agents"]);
  assert.deepEqual(titles(await api(app, "repo=/r/forge&by=yours")), ["Mine"]);
  assert.equal((await api(app, "repo=/r/forge&by=agent&label=bug")).by, "agent");
});

test("with no GitHub login there is no Yours link, and by=yours shows everything", async () => {
  const j = await api(setup(), "repo=/r/forge&by=yours");
  assert.ok(!j.filters.some((x) => x.key === "yours"));
  assert.equal(j.by, "all");
  assert.deepEqual(titles(j), ["Alpha", "Beta", "Paused: Gamma"]);
});

test("a row shows its sub, From and By", async () => {
  const j = await api(setup({ issues: [AGENT, MINE] }), "repo=/r/forge");
  assert.deepEqual(j.rows[0], { number: 11, ref: "#11", url: "https://github.com/o/forge/issues/11", title: "[p2] Agent made", sub: "Found in review.", labels: ["bug"], from: "From PR #9", by: "agent", age: j.rows[0].age, start: "Start", text: "11 [p2] agent made found in review. bug" });
  assert.equal(j.rows[1].by, "jason");
  assert.match(CSS, /@media\(max-width:639px\)\{[^@]*\.hif,\.hsb2,\.hdr\{display:none\}/); // on a phone the number, the title and the button stay
});

test("an issue's link out is https only", async () => {
  const j = await api(setup({ issues: [mk({ number: 1, title: "A" }), mk({ number: 2, title: "B", url: "http://github.com/o/forge/issues/2" }), mk({ number: 3, title: "C", url: "javascript:alert(1)" }), mk({ number: 4, title: "D", url: undefined })] }), "repo=/r/forge");
  assert.deepEqual(j.rows.map((r) => r.url), ["https://github.com/o/forge/issues/1", null, null, null]);
});
