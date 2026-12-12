import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore } from "./fake.js";
import { emptyData } from "../herdr/mods/forge/load.js";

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
});

test("labels and search narrow the list", async () => {
  const app = setup();
  const l = (await app(GET("repo=/r/forge&label=bug&label=ui"))).body;
  assert.ok(l.includes("Beta") && !l.includes("Alpha"));
  const q = (await app(GET("repo=/r/forge&q=alp"))).body;
  assert.ok(q.includes("Alpha") && !q.includes("Beta"));
  const n = (await app(GET("repo=/r/forge&q=%232"))).body;
  assert.ok(n.includes("Beta") && !n.includes("Alpha"));
  assert.ok((await app(GET("repo=/r/forge&q=zzz"))).body.includes("No issue matches."));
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

// #433: with no address in the tag, the browser loads the same address again: the labels and the search stay.
const tag = '<meta http-equiv="refresh" content="60">';
test("Backlog refreshes each minute, and has no field that a reload can empty", async () => {
  const app = setup();
  for (const q of ["repo=/r/forge", "repo=/r/forge&label=bug&q=alp"]) {
    const b = (await app(GET(q))).body;
    assert.ok(b.includes(tag), q);
    assert.ok(!/<textarea|<input type="(?:text|radio|checkbox)"/.test(b), q);
  }
});

test("Search on Backlog opens the box on a page that does not refresh, and keeps the labels and the search", async () => {
  const app = setup(), b = (await app(GET("repo=/r/forge&label=bug&q=alp"))).body;
  const to = /<a href="([^"]*)" class="btn secondary">Search: alp<\/a>/.exec(b)[1].replace(/&amp;/g, "&");
  const box = (await app(GET(to.split("?")[1]))).body;
  assert.ok(!box.includes('http-equiv="refresh"'));
  assert.ok(box.includes('<input type="text" name="q" value="alp" placeholder="search issues" autofocus>'));
  assert.ok(box.includes('<input type="hidden" name="label" value="bug">'));
  assert.ok(!box.includes('name="find"')); // the search goes back to the page that refreshes
  assert.ok(box.includes("Alpha") && !box.includes("Beta"));
  assert.ok((await app(GET("repo=/r/forge"))).body.includes('class="btn secondary">Search</a>'));
});
