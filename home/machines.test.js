import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer, request } from "node:http";
import { makeMachines, fetchHome, linkedRow, whyOf, LINK_TTL, GROUPS, SUBS } from "./machines.js";
import { ROW_STATUS, STATUSES } from "./states.js";
import { createApp, serve } from "./server.js";
import { fakeCore, seed } from "./fake.js";

const AT = { name: "studio", origin: "http://studio.ts.net:4400" };
const URL1 = "https://github.com/o/r/pull/7";
const tOf = (more = {}) => ({ repo: { root: "/r", label: "forge", icon: "leaf" }, branch: "feat/x", status: { group: "work", sub: null }, title: "x", line: "Building", phase: { at: 2, word: "Building" },
  plan: { done: 1, total: 3 }, issue: 636, runs: { where: "forge", model: "opus" }, pr: { number: 7, draft: true, checks: "passed" }, last: 5, activity: null, ...more });
const rowOf = (more = {}, t = {}) => ({ key: "k1", lane: "flight", title: "A change", href: "/track?repo=%2Fr&path=%2Fw", url: URL1, t: tOf(t), ...more });
const homeOf = (lanes, more = {}) => ({ loaded: true, countKnown: true, warns: [], repos: [{ root: "/r", label: "forge", url: "https://github.com/o/r" }],
  lanes: Object.entries(lanes).map(([key, rows]) => ({ key, rows: rows.map((r) => ({ ...r, lane: key })) })), ...more });

test("a row of another Home keeps its facts and nothing that acts", () => {
  const got = linkedRow(rowOf({ acts: [{ label: "Stop" }], ask: { form: 1 }, card: { parts: [{ html: "<script>" }] }, root: "/r", urlLabel: "<b>", deliveries: ["sent", { a: 1 }] }), AT);
  assert.deepEqual([got.acts, got.ask, got.card, got.root, got.urlLabel, got.machine], [[], null, null, null, "<b>", "studio"]);
  assert.equal(got.key, "@http://studio.ts.net:4400 k1");
  assert.deepEqual([got.title, got.url, got.deliveries], ["A change", URL1, ["sent"]]);
  assert.deepEqual(got.t, tOf({ title: "A change", repo: { root: null, label: "forge", icon: "box" } }));
  assert.equal(linkedRow(rowOf({ url: "javascript:alert(1)" }), AT).url, null);
});

test("an address leads only to the link's own track page or list", () => {
  assert.equal(linkedRow(rowOf(), AT).href, AT.origin + "/track?repo=%2Fr&path=%2Fw");
  for (const href of ["https://evil.example/track", "//evil.example/track", "javascript:alert(1)", "/release?id=1", null])
    for (const [lane, list] of [["needs", "/?needs=1"], ["flight", "/"], ["done", "/done"]])
      assert.equal(linkedRow(rowOf({ href, lane }), AT).href, AT.origin + list, `${href} ${lane}`);
});

test("bad data never throws", () => {
  for (const row of [null, 3, "x", {}, rowOf({ t: null }), rowOf({ lane: "other" }), rowOf({ key: 5 }), rowOf({}, { status: { group: "new" } })])
    assert.equal(linkedRow(row, AT), null, JSON.stringify(row));
  const got = linkedRow(rowOf({ title: { a: 1 }, deliveries: "no" }, { phase: "Building", plan: 4, issue: "1", runs: null, pr: "x", last: "now", repo: 9, branch: {}, line: [], status: { group: "needs", sub: {} },
    activity: { step: 1, end: 2, tools: [1, 2, 3], failed: [1, 2, 3], waiting: [1, 2, 3], commits: [1, 2, 3] } }), AT);
  assert.equal(got.title, "Untitled");
  assert.deepEqual(got.deliveries, []);
  assert.deepEqual(got.t, { repo: null, branch: null, status: { group: "needs", sub: null }, title: "Untitled", line: "", phase: null, plan: null, issue: null, runs: { where: null, model: null }, pr: null, last: null, activity: null });
  const full = { step: 1, end: 2, tools: Array(24).fill(1), failed: Array(24).fill(0), waiting: Array(24).fill(0), commits: Array(24).fill(0) };
  assert.deepEqual(linkedRow(rowOf({}, { activity: { ...full, html: "x" } }), AT).t.activity, full);
});

test("the status words are the ones of Home's state map", () => {
  const all = [...STATUSES, ...Object.values(ROW_STATUS).flat().map((r) => r[2])].map((s) => s.split("/")).filter(([lane]) => lane !== "hold");
  const groups = all.map(([lane, what]) => (lane === "needs" && what !== "stuck" ? "needs" : what)), subs = all.filter(([lane, what]) => lane === "needs" && what !== "stuck").map(([, what]) => what);
  assert.deepEqual([...new Set(groups)].sort(), [...GROUPS].sort());
  assert.deepEqual([...new Set(subs)].sort(), [...SUBS].sort());
});

test("fetchHome asks for the data of Home and refuses everything else", async (t) => {
  const seen = [];
  let answer;
  const server = createServer((req, res) => { seen.push(`${req.method} ${req.url}`); answer(res); });
  try { await new Promise((resolve, reject) => { server.once("error", reject); server.listen(0, "127.0.0.1", resolve); }); } catch (e) { if (e.syscall === "listen" && (e.code === "EPERM" || e.code === "EACCES")) return t.skip("no local port can be opened here (a sandbox); CI runs this test"); throw e; }
  t.after(() => { server.closeAllConnections(); server.close(); });
  const origin = `http://127.0.0.1:${server.address().port}`, say = (status, body, head = {}) => (res) => { res.writeHead(status, head); res.end(body); };
  answer = say(200, '{"lanes":[]}');
  assert.deepEqual(await fetchHome(origin), { lanes: [] });
  assert.deepEqual(seen, ["GET /api/home?auto=1"]);
  for (const [how, opts, why] of [
    [say(403, "no"), {}, /refused this machine/], [say(500, "no"), {}, /status 500/], [say(302, "", { location: "/elsewhere" }), {}, /not the data/],
    [say(200, "<html>"), {}, /not the data/], [say(200, JSON.stringify("x".repeat(200))), { max: 100 }, /not the data/], [() => {}, { wait: 100 }, /in time/],
  ]) {
    answer = how;
    const e = await fetchHome(origin, opts).then(() => assert.fail("resolved"), (x) => x);
    assert.match(whyOf(e), why);
  }
  assert.ok(seen.every((s) => s === "GET /api/home?auto=1"), "the redirect's target gets no request");
  assert.match(whyOf(Object.assign(new TypeError("fetch failed"), { cause: { code: "ECONNREFUSED" } })), /ECONNREFUSED/);
});

const rig = (links = [{ name: "studio", url: AT.origin + "/" }]) => {
  const r = { clock: 1000, reads: [], answers: new Map() };
  r.machines = makeMachines({ links, now: () => r.clock, read: async (origin) => { r.reads.push(origin); return r.answers.get(origin)(); } });
  r.set = (home, origin = AT.origin) => r.answers.set(origin, typeof home === "function" ? home : () => home);
  r.one = (repos = [], lanes = []) => r.machines.view(repos, lanes)[0];
  return r;
};

test("a machine that fails keeps its last rows and says why", async () => {
  const r = rig();
  assert.deepEqual(r.one(), { name: "studio", why: null, note: null, old: false, at: null, reading: true, rows: [] });
  r.set(homeOf({ flight: [rowOf()] }));
  await r.machines.refresh();
  assert.deepEqual([r.one().rows.length, r.one().why, r.one().old, r.one().at, r.one().reading], [1, null, false, null, false]);
  r.set(() => { throw Object.assign(new Error("x"), { status: 500 }); });
  await r.machines.refresh(undefined, true);
  assert.deepEqual([r.one().rows.length, r.one().why, r.one().old, r.one().at, r.one().rows[0].old], [1, "it answered with status 500.", true, 1000, true]);
  r.set(homeOf({}, { loaded: false }));
  await r.machines.refresh(undefined, true);
  assert.deepEqual([r.one().rows.length, r.one().why], [1, "it is still loading."]);
  r.set(homeOf({ flight: [rowOf({ key: "k2" })] }, { countKnown: false, warns: ["gh failed", "more"] }));
  await r.machines.refresh(undefined, true);
  assert.deepEqual([r.one().rows[0].key, r.one().why, r.one().note, r.one().old], [`@${AT.origin} k2`, null, "gh failed", false]);
  r.clock += 61000;
  assert.deepEqual([r.one().old, r.one().at], [true, 1000]);
});

test("a read is shared, is not made again inside LINK_TTL, and a hung machine holds back no other", async () => {
  const b = "http://mini.ts.net:4400", r = rig([{ name: "studio", url: AT.origin }, { name: "mini", url: b }]);
  r.set(() => new Promise(() => {}));
  r.set(homeOf({}), b);
  let done = 0;
  r.machines.refresh(() => done++);
  r.machines.refresh(() => {}, true);
  await new Promise((go) => setImmediate(go));
  assert.equal(done, 1);
  assert.deepEqual(r.reads, [AT.origin, b]);
  r.clock += LINK_TTL - 1;
  await r.machines.refresh(() => done++);
  assert.equal(r.reads.length, 2);
  r.clock += 1;
  r.machines.refresh();
  assert.deepEqual(r.reads, [AT.origin, b, b], "the hung read is still the one of studio");
});

test("a row goes to the same repository here", async () => {
  const r = rig();
  r.set(homeOf({ flight: [rowOf()] }));
  await r.machines.refresh();
  const local = (label, url) => ({ root: "/here/" + label, label, icon: "leaf", url });
  const repoOf = (...repos) => r.one(repos).rows[0].t.repo;
  assert.equal(repoOf(local("other", null), local("renamed", "https://github.com/O/R/")).root, "/here/renamed");
  assert.equal(repoOf(local("forge", null)).root, "/here/forge");
  assert.deepEqual(repoOf(local("forge", "https://github.com/o/else")), { root: null, label: "forge", icon: "box" });
  r.set(homeOf({ flight: [rowOf()] }, { repos: [] }));
  await r.machines.refresh(undefined, true);
  assert.equal(repoOf(local("forge", "https://github.com/o/r")).root, "/here/forge");
});

test("only a Done change that is listed already is left out", async () => {
  const b = "http://mini.ts.net:4400", r = rig([{ name: "studio", url: AT.origin }, { name: "mini", url: b }]);
  const repos = [{ root: "/here", label: "forge", icon: "leaf", url: "https://github.com/o/r" }];
  const mine = [{ key: "done", rows: [{ lane: "done", url: URL1, t: { repo: { root: "/here" }, pr: { number: 7 } } }] }];
  const counts = () => r.machines.view(repos, mine).map((m) => m.rows.map((x) => x.lane));
  r.set(homeOf({
    needs: [rowOf({ key: "release", href: "/release?id=1" })],
    flight: [rowOf({ key: "flight" })],
    done: [rowOf({ key: "same" }), rowOf({ key: "deploy", url: "https://github.com/o/r/actions/runs/1" }), rowOf({ key: "new", url: "https://github.com/o/r/pull/8" }, { pr: { number: 8 } })],
  }));
  r.set(homeOf({ done: [rowOf({ key: "again", url: "https://github.com/o/r/pull/8" }, { pr: { number: 8 } })], needs: [rowOf()] }), b);
  await r.machines.refresh();
  assert.deepEqual(counts(), [["needs", "flight", "done"], ["needs"]]);
  assert.deepEqual(counts(), [["needs", "flight", "done"], ["needs"]], "a second draw is the same");
});

test("a machine that nobody had open answers with old data first: its rows are old until its own read has ended", async () => {
  const r = rig(), seen = () => [r.one().rows.length, r.one().rows[0].old, r.one().reading, r.one().at];
  r.set(homeOf({ flight: [rowOf()] }, { refreshing: true }));
  await r.machines.refresh();
  assert.deepEqual(seen(), [1, true, true, null]);
  await r.machines.refresh(); // the next tick, with no wait for LINK_TTL
  assert.equal(r.reads.length, 2);
  r.set(homeOf({ flight: [rowOf()] }));
  await r.machines.refresh();
  assert.deepEqual(seen(), [1, false, false, null]);
  r.clock += LINK_TTL;
  r.set(homeOf({ flight: [rowOf()] }, { refreshing: true })); // its usual read, once a minute: what it has is new enough
  await r.machines.refresh();
  assert.deepEqual(seen(), [1, false, false, null]);
});

test("a Done row whose answer did not arrive stays beside this Home's own row of that change", async () => {
  const r = rig(), repos = [{ root: "/here", label: "forge", icon: "leaf", url: "https://github.com/o/r" }], mine = [{ key: "done", rows: [{ lane: "done", url: URL1, t: { repo: { root: "/here" }, pr: { number: 7 } } }] }];
  r.set(homeOf({ done: [rowOf({ deliveries: ["Not delivered"] })] }));
  await r.machines.refresh();
  assert.equal(r.one(repos, mine).rows.length, 1);
});

test("two changes of one release have the same deploy address, and both stay", async () => {
  const deploy = "https://github.com/o/r/actions/runs/1", r = rig(), done = (n, url = deploy) => rowOf({ key: "k" + n, title: "change " + n, url }, { pr: { number: n } });
  const repos = [{ root: "/here", label: "forge", icon: "leaf", url: "https://github.com/o/r" }], mine = [{ key: "done", rows: [{ lane: "done", url: deploy, t: { repo: { root: "/here" }, pr: { number: 7 } } }] }];
  for (const more of [{}, { repos: [] }]) { // with no address of the repository: an older Home there
    r.set(homeOf({ done: [done(7), done(9)] }, more));
    await r.machines.refresh(undefined, true);
    assert.deepEqual(r.one(repos).rows.map((x) => x.title), ["change 7", "change 9"]);
  }
  r.set(homeOf({ done: [done(7, URL1), done(9)] }));
  await r.machines.refresh(undefined, true);
  assert.deepEqual(r.one(repos, mine).rows.map((x) => x.title), ["change 9"], "7 is a row of this Home, by its deploy there and its pull request here");
  r.set(homeOf({ done: [done(7), done(9)] }, { repos: [] }));
  await r.machines.refresh(undefined, true);
  assert.deepEqual(r.one(repos, mine).rows.map((x) => x.title), ["change 9"], "that machine does not know the address of the repository");
});

test("a row that cannot be shown is counted", async () => {
  const r = rig();
  r.set(homeOf({ flight: [rowOf(), rowOf({ key: "k2" }, { status: { group: "paused" } }), { key: "issue", t: null }], hold: [rowOf({}, { status: { group: "paused" } })] }));
  await r.machines.refresh();
  assert.deepEqual([r.one().rows.length, r.one().note], [1, "1 of its rows cannot be shown. Update Forge on both machines."]);
});

// Two Homes whose machines have the same terminal ids and paths. links: who each one reads; readHome answers with the other app's own /api/home.
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const A_AT = "https://laptop.example:8802", B_AT = "https://studio.example:8802";
const twoHomes = () => {
  const homes = {}, clock = { on: null };
  for (const [name, at, other, far] of [["a", A_AT, "studio", "b"], ["b", B_AT, "laptop", "a"]]) {
    const focused = [], f = fakeCore({ agents: () => [{ address: "t1", mux: "herdr-app", cwd: "/w/feat-x", track: "/w/feat-x", key: "claude", status: "working" }], focus: async (a) => { focused.push(a); } });
    seed(f);
    const h = { at, focused, reads: 0, streams: 0 };
    h.app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", watch: (o) => ({ ...o, sync() {}, stop() {} }), every: (fn, ms) => { if (ms === 5000) h.tick = fn; return 0; }, never() {},
      links: [{ name: other, url: name === "a" ? B_AT : A_AT }], readHome: async () => { h.reads++; return JSON.parse((await homes[far].app(rq({ path: "/api/home", query: new URLSearchParams("auto=1") }))).body); } });
    homes[name] = h;
  }
  return homes;
};
const openHome = async (app) => {
  const r = await app(rq({ path: "/events", query: new URLSearchParams("repo=/r/forge&at=home") })), closers = [];
  r.stream(() => {}, (fn) => closers.push(fn));
  await new Promise((go) => setTimeout(go, 20));
  return () => closers.forEach((fn) => fn());
};
const homeData = async (app) => JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body);
const focus = async (app, key) => app(rq({ method: "POST", path: "/focus", form: new URLSearchParams({ repo: "/r/forge", key }), headers: { accept: "application/json" } }));

test("two Homes with equal terminal ids and equal paths stay apart", async () => {
  const { a, b } = twoHomes(), close = await openHome(a.app);
  const d = await homeData(a.app), rows = d.machines[0].rows, own = d.lanes.flatMap((l) => l.rows), key = "t::/w/feat-x";
  assert.ok(rows.some((r) => r.key === `@${B_AT} ${key}`), "B's track is there");
  assert.ok(own.some((r) => r.key === key));
  for (const r of rows) {
    assert.ok(!own.some((o) => o.key === r.key), r.key);
    assert.deepEqual([r.acts, r.ask], [[], null]);
    assert.ok(r.href.startsWith(B_AT + "/"), r.href);
  }
  const no = JSON.parse((await focus(a.app, `@${B_AT} ${key}`)).body);
  assert.equal(no.ok, false);
  assert.match(no.toast.text, /no agent tab now/); // the answer for a key that no row here has
  assert.deepEqual([a.focused, b.focused], [[], []]);
  await focus(a.app, key);
  assert.deepEqual([a.focused, b.focused], [["t1"], []]);
  close();
});

test("two Homes that link to each other: only an open page reads, and a machine's rows are never passed on", async () => {
  const { a, b } = twoHomes();
  await homeData(a.app);
  assert.deepEqual([a.reads, b.reads], [0, 0]);
  const closeA = await openHome(a.app);
  assert.deepEqual([a.reads, b.reads], [1, 0]);
  const closeB = await openHome(b.app);
  assert.ok((await homeData(b.app)).machines[0].rows.length, "B holds A's rows");
  await a.app(rq({ method: "POST", path: "/refresh" })); // reads B again, now that B has rows of A
  await new Promise((go) => setTimeout(go, 20));
  assert.equal(a.reads, 2);
  const rows = (await homeData(a.app)).machines[0].rows;
  assert.ok(rows.length);
  for (const r of rows) assert.ok(r.key.startsWith(`@${B_AT} `) && !r.key.includes(A_AT), r.key);
  closeA(); closeB();
});

test("fetchHome passes the lock as Tailscale Serve sets it, and is refused without a login", async (t) => {
  const f = fakeCore();
  seed(f);
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  let s;
  try { s = await serve({ port: 0, allow: ["a@b.co"], origin: "https://x.example:8802", app }); } catch (e) { if (e.code === "EPERM" || e.code === "EACCES") return t.skip("no local port can be opened here (a sandbox); CI runs this test"); throw e; }
  const port = s.servers[1].address().port;
  const proxy = createServer((req, res) => request({ port, host: "127.0.0.1", method: req.method, path: req.url, headers: { ...req.headers, "tailscale-user-login": "a@b.co" } }, (up) => { res.writeHead(up.statusCode, up.headers); up.pipe(res); }).end());
  await new Promise((r) => proxy.listen(0, "127.0.0.1", r));
  t.after(async () => { proxy.closeAllConnections(); proxy.close(); await s.close(); });
  assert.ok((await fetchHome(`http://127.0.0.1:${proxy.address().port}`)).lanes.length);
  await assert.rejects(fetchHome(`http://127.0.0.1:${port}`), { status: 403 });
});

test("linked issue facts validate numbers and repository", () => {
  const facts = (more) => linkedRow(rowOf({}, more), AT).t;
  assert.deepEqual(facts({ issues: [1, 2, 2, 0, -1, 1.5, Number.MAX_SAFE_INTEGER + 1, "3"], issueRepo: "owner/repo" }).issues, [1, 2]);
  assert.equal(facts({ issues: [1], issueRepo: "evil/x?y" }).issueRepo, null);
  assert.equal(facts({ issue: 636 }).issue, 636);
});
