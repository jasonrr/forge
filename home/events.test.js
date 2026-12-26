import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { GH_TTL } from "./load.js";
import { fakeCore, seed } from "./fake.js";
import { CODE_CHANGED } from "./app/logic.js";

const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const Q = (extra = "at=track") => rq({ path: "/events", query: new URLSearchParams(`repo=/r/forge&path=/w/feat-x&tab=design&${extra}`) });
const HOME = () => rq({ path: "/events", query: new URLSearchParams("repo=/r/forge&at=home") });

// A track with a design file that a test changes through files.design. git answers the HEAD log path; a test gives another run to change it.
const setup = ({ changedCode = () => false, watch = true, links = [], readHome, run = () => ({}), git = { code: 0, stdout: "/r/forge/.git/worktrees/feat-x/logs/HEAD\n" } } = {}) => {
  const files = { design: "# One" }, follows = [], timers = [];
  const f = fakeCore({ readText: async (p) => { if (p === "/w/feat-x/docs/decisions/x.md") return files.design; throw new Error("no file " + p); } },
    (cmd, args) => (cmd === "git" && args.includes("--git-path") ? git : run(cmd, args)));
  seed(f);
  f.core.repos[0].data.docs["/w/feat-x"] = { design: "docs/decisions/x.md", plan: null, designText: "" };
  const fw = (o) => { const w = { ...o, synced: 0, stopped: false, sync() { w.synced++; }, stop() { w.stopped = true; } }; follows.push(w); return w; };
  const every = (fn, ms) => { timers.push({ fn, ms, cleared: false }); return timers.length - 1; };
  const never = (id) => { timers[id].cleared = true; };
  const loads = []; const load = f.core.loadMuster; f.core.loadMuster = async (...a) => { loads.push(a); return load(...a); };
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x", watch: watch ? fw : null, every, never, changedCode, links, readHome });
  return { f, app, files, follows, timers, loads };
};
const open = async (app, req = Q()) => {
  const r = await app(req), out = [], closers = [];
  if (r.stream) r.stream((t) => out.push(t), (fn) => closers.push(fn));
  await wait(20);
  return { r, out, texts: () => out.join(""), close: () => closers.forEach((fn) => fn()) };
};
const changes = (c) => c.out.filter((t) => t.startsWith("event: changed")).length;

test("GET /events refuses what it should", async () => {
  const s = setup();
  assert.equal((await s.app({ ...Q(), headers: { "sec-fetch-site": "cross-site" } })).status, 403);
  assert.equal((await s.app({ ...Q(), headers: { "sec-fetch-site": "cross-site" } })).body, "Wrong site.");
  assert.equal((await s.app(rq({ path: "/events", query: new URLSearchParams("repo=/r/forge&path=/w/nope&at=track") }))).status, 404);
  assert.equal((await s.app(Q("at=x"))).status, 404);
  assert.equal((await setup({ watch: false }).app(Q())).status, 404);
  for (let i = 0; i < 8; i++) assert.ok((await open(s.app)).r.stream, "stream " + i);
  const r = await s.app(Q());
  assert.equal(r.status, 429);
  assert.equal(r.body, "Too many open pages.");
});

test("the first write is a comment line", async () => {
  const c = await open(setup().app);
  assert.equal(c.out[0], ": ok\n\n");
  c.close();
});

test("a Home stream says changed once it has its first digest: what changed since the page's own read is in no later one", async () => {
  const s = setup(), c = await open(s.app, HOME());
  assert.deepEqual(c.out, [": ok\n\n", "event: changed\ndata: {}\n\n"]);
  c.close();
});

test("a track stream says changed at its first digest, as Home's does", async () => {
  const s = setup(), app = await open(s.app);
  assert.deepEqual(app.out, [": ok\n\n", "event: changed\ndata: {}\n\n"]);
  await s.follows[0].onChange();
  assert.equal(changes(app), 1);
  app.close();
});

test("a run's activity moves the digest when something happened, and not when only its clock moved", async () => {
  const b = (at, n) => Array.from({ length: 24 }, (_, i) => (i === at ? n : 0)), activity = { step: 300, end: 9000, tools: b(5, 2), failed: b(5, 0), waiting: b(20, 40), commits: b(3, 1) };
  for (const req of [HOME(), Q()]) {
    const s = setup(), files = s.f.store.get("forge.muster.").files;
    const run = { card: "f1", backend: "files", kind: "full-access", runState: "working", actor: "session", why: "working", state: "running", repo: "o/forge", clone: "/r/forge", worktree: "/w/feat-x", branch: "feat/x", base: "main", at: 0, activity };
    files.runs.push(run);
    const c = await open(s.app, req), after = async (more) => { const n = changes(c); run.activity = { ...run.activity, ...more }; await s.follows[0].onChange(); return changes(c) - n; };
    assert.equal(await after({}), 0);
    assert.equal(await after({ end: 9005 }), 0);
    assert.equal(await after({ end: 9300, tools: b(4, 2), commits: b(2, 1), waiting: b(19, 45) }), 0); // the same work, one bucket older
    assert.equal(await after({ tools: b(4, 3) }), 1);
    assert.equal(await after({ commits: b(2, 2) }), 1);
    c.close();
  }
});

test("a row's last change tells Home's page once a minute, as the text it draws does, and a page that shows a track not at all", async () => {
  for (const [req, want] of [[HOME(), [0, 1, 0, 1]], [Q(), [0, 0, 0, 0]]]) {
    const s = setup(), real = Date.now, t0 = real();
    s.f.store.get("forge.muster.").files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "working", actor: "session", why: "working", state: "running", repo: "o/forge", clone: "/r/forge", worktree: "/w/feat-x", branch: "feat/x", base: "main", at: t0 / 1000 - 90 });
    let at = 0;
    Date.now = () => t0 + at;
    try {
      const c = await open(s.app, req), got = [];
      for (at of [10000, 40000, 50000, 100000]) { const n = changes(c); await s.follows[0].onChange(); got.push(changes(c) - n); } // 1m, 2m, 2m, 3m
      assert.deepEqual(got, want);
      c.close();
    } finally { Date.now = real; }
  }
});

test("an issue past the ones that Home's data holds reaches the open Backlog page when it closes or gets a label", async () => {
  const s = setup(), key = s.f.core.issuesKey(null, "/r/forge"), one = s.f.store.get(key).data[0], list = Array.from({ length: 12 }, (_, i) => ({ ...one, number: 20 + i }));
  const keep = (data) => s.f.store.set(key, { at: Date.now(), data });
  keep(list);
  const c = await open(s.app, HOME()), after = async (data) => { const n = changes(c); keep(data); await s.follows[0].onChange(); return changes(c) - n; };
  assert.equal(await after(list), 0);
  assert.equal(await after(list.map((i) => (i.number === 31 ? { ...i, labels: [{ name: "bug" }] } : i))), 1);
  assert.equal(await after(list.slice(0, 11)), 1);
  c.close();
});

test("two reads of a track with nothing changed give one digest: the clock, toasts and the refreshing flag do not move it", async () => {
  const s = setup(), c = await open(s.app), real = Date.now;
  s.f.core.refreshing = true;
  Date.now = () => real() + 3 * 3600000;
  try { await s.follows[0].onChange(); await s.timers[0].fn(); } finally { Date.now = real; }
  assert.equal(changes(c), 1);
  c.close();
});

test("writes nothing when the page did not change", async () => {
  const s = setup(), c = await open(s.app);
  await s.follows[0].onChange();
  await s.timers[0].fn(); await s.timers[1].fn();
  assert.deepEqual(c.out, [": ok\n\n", "event: changed\ndata: {}\n\n"]); // the one of the first digest
  c.close();
});

test("a change of what the page shows gives exactly one changed", async () => {
  const s = setup(), c = await open(s.app);
  s.files.design = "# Two";
  await s.follows[0].onChange();
  assert.equal(changes(c), 2); // the first digest's and this one
  assert.equal(c.out.at(-1), "event: changed\ndata: {}\n\n");
  await s.follows[0].onChange();
  assert.equal(changes(c), 2);
  c.close();
});

test("a change of another row reaches the stream of a page that shows a track: Home's list or its rail is beside it", async () => {
  const s = setup(), t = await open(s.app), before = changes(t);
  s.f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "working", title: "Another track", repo: "o/forge", clone: "/r/forge", branch: "feat/y", base: "main" });
  await s.follows[0].onChange();
  assert.equal(changes(t), before + 1);
  t.close();
});

test("an issue that closes reaches the stream of the track's Overview", async () => {
  const s = setup(), issue = { number: 7, title: "A thing", state: "OPEN", url: "https://github.com/o/forge/issues/7" }, detail = s.f.core.trackDetail.bind(s.f.core);
  s.f.core.trackDetail = async (...a) => ({ ...(await detail(...a)), issues: [{ ...issue }] });
  const t = await open(s.app, rq({ path: "/events", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&tab=overview&at=track") })), before = changes(t);
  await s.follows[0].onChange();
  assert.equal(changes(t), before);
  issue.state = "CLOSED";
  await s.follows[0].onChange();
  assert.equal(changes(t), before + 1);
  t.close();
});

test("a change only the track shows goes to the track's stream only", async () => {
  const s = setup(), h = await open(s.app, HOME()), t = await open(s.app);
  await s.follows[0].onChange(); // the fake gh fails once and Home shows its warning: settle that first
  const before = changes(h), beforeT = changes(t);
  s.files.design = "# Two";
  await s.follows[0].onChange();
  assert.equal(changes(t), beforeT + 1);
  assert.equal(changes(h), before);
  h.close(); t.close();
});

test("one follower and three timers start with the first stream and stop with the last", async () => {
  const s = setup();
  assert.equal(s.follows.length, 0);
  const a = await open(s.app), b = await open(s.app, HOME());
  assert.equal(s.follows.length, 1);
  assert.deepEqual(s.timers.map((t) => t.ms), [5000, GH_TTL, 25000]);
  a.close();
  assert.equal(s.follows[0].stopped, false);
  assert.ok(s.timers.every((t) => !t.cleared));
  b.close();
  assert.equal(s.follows[0].stopped, true);
  assert.ok(s.timers.every((t) => t.cleared));
});

test("paths() holds the track's docs and the folder of its HEAD log", async () => {
  const s = setup(), c = await open(s.app);
  assert.deepEqual(s.follows[0].paths(), ["/w/feat-x/docs", "/r/forge/.git/worktrees/feat-x/logs"]);
  c.close();
  const n = setup({ git: { code: 1 } }), d = await open(n.app);
  assert.deepEqual(n.follows[0].paths(), ["/w/feat-x/docs"]);
  d.close();
  const h = setup(), e = await open(h.app, HOME());
  assert.deepEqual(h.follows[0].paths(), []);
  e.close();
});

test("the 5 s timer reads the engine by force, and nothing starts a gh command", async () => {
  const s = setup(), c = await open(s.app);
  s.loads.length = 0;
  await s.timers[0].fn();
  assert.equal(s.loads[0][2], true);
  await s.follows[0].onChange();
  assert.equal(s.f.calls.filter((x) => x.cmd === "gh").length, 0);
  c.close();
});

test("the close handler is registered before anything else", async () => {
  const s = setup(), r = await s.app(Q()), order = [];
  r.stream(() => order.push("write"), () => order.push("onClose"));
  assert.equal(order[0], "onClose");
});

test("a draw that throws writes nothing and does not end the stream", async () => {
  const s = setup(), c = await open(s.app);
  s.f.A.readText = async () => { throw new Error("boom"); };
  s.f.core.trackDetail = async () => { throw new Error("boom"); };
  await s.follows[0].onChange();
  assert.deepEqual(c.out, [": ok\n\n", "event: changed\ndata: {}\n\n"]);
  assert.equal(s.follows[0].stopped, false);
  c.close();
});

test("a track stream whose row left gets one changed", async () => {
  const s = setup(), c = await open(s.app);
  s.f.core.repos[0].data.worktrees = s.f.core.repos[0].data.worktrees.filter((w) => w.main);
  await s.follows[0].onChange();
  await s.follows[0].onChange();
  assert.equal(changes(c), 2); // the first digest's and the row's leaving
  c.close();
});

test("a Home stream starts no gh command, also when gh fails each time", async () => {
  const s = setup(), c = await open(s.app, HOME());
  for (let i = 0; i < 5; i++) { await s.follows[0].onChange(); await s.timers[0].fn(); }
  assert.equal(s.f.calls.filter((x) => x.cmd === "gh").length, 0);
  c.close();
});

test("the 5 s tick syncs the follower, so a multiplexer that came up since is followed (#643)", async () => {
  const s = setup(), c = await open(s.app);
  const before = s.follows[0].synced;
  await s.timers.find((t) => t.ms === 5000).fn();
  assert.equal(s.follows[0].synced, before + 1);
  c.close();
});

test("code changes reach open Home and Track streams and render restart guidance", async () => {
  let changed = false;
  const s = setup({ changedCode: () => changed }), h = await open(s.app, HOME()), t = await open(s.app);
  await s.follows[0].onChange();
  const beforeH = changes(h), beforeT = changes(t);
  changed = true;
  await s.timers[0].fn();
  assert.equal(changes(h), beforeH + 1); assert.equal(changes(t), beforeT + 1);
  assert.equal(JSON.parse((await s.app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body).codeChanged, true);
  assert.equal(JSON.parse((await s.app(rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x") }))).body).codeChanged, true);
  assert.match(CODE_CHANGED, /launchctl kickstart -k gui\/\$\(id -u\)\/com.forge.home/);
  assert.match(CODE_CHANGED, /forge restart home/);
  assert.match(CODE_CHANGED, /stop and rerun its original command/);
  h.close(); t.close();
});

test("Home's digest does not move with the clock, and drawing for the stream starts no gh command", async () => {
  const s = setup(), c = await open(s.app, HOME());
  await s.follows[0].onChange();
  const before = changes(c), real = Date.now;
  Date.now = () => real() + 1000;
  try { await s.follows[0].onChange(); await s.timers[0].fn(); } finally { Date.now = real; }
  assert.equal(changes(c), before);
  assert.equal(s.f.calls.filter((x) => x.cmd === "gh").length, 0);
  c.close();
});

test("a Home stream draw leaves the one-time message unread", async () => {
  const s = setup(), c = await open(s.app, HOME());
  await s.app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=zz") })); // leaves a message for the next Home
  await s.follows[0].onChange(); await s.timers[0].fn();
  const toasts = JSON.parse((await s.app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body).toasts;
  assert.match(toasts[0]?.text ?? "", /That request is gone/);
  c.close();
});

// --- the steps of a tap: event progress, on every open page ---
const TAP = "0f8fad5b-d9cb-469f-a165-70867728950e";
const tapOf = (path, form, tap = TAP) => rq({ method: "POST", path, form: new URLSearchParams({ ...form, ...(tap === null ? {} : { tap }) }), headers: { accept: "application/json" } });
const steps = (c) => c.out.filter((t) => t.startsWith("event: progress")).map((t) => { const m = /^event: progress\ndata: (.*)\n\n$/.exec(t); assert.ok(m, t); return JSON.parse(m[1]); });
const SCRATCH = { repo: "/r/forge", from: "scratch", title: "Fix the thing", way: "full-access", mode: "auto", agent: "claude" };
const gitOk = (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : {});

test("a start tells its steps to every open page, with the tap's id", async () => {
  const s = setup({ run: gitOk }), h = await open(s.app, HOME()), t = await open(s.app);
  const r = await s.app(tapOf("/start", SCRATCH));
  assert.equal(JSON.parse(r.body).ok, true);
  const want = [{ tap: TAP, text: "Creating worktree…" }, { tap: TAP, text: "Opening the agent…" }];
  assert.deepEqual(steps(h), want);
  assert.deepEqual(steps(t), want);
  h.close(); t.close();
});

test("a page whose stream opens after the tap gets the step that the tap is at, and none of a tap that has its answer (#894)", async () => {
  const s = setup({ run: gitOk }), opened = [];
  let end; s.f.A.openAgent = () => new Promise((r) => { opened.push(1); end = () => r({ folder: "n" }); });
  const post = s.app(tapOf("/start", SCRATCH));
  for (let i = 0; i < 100 && !opened.length; i++) await wait(5);
  assert.equal(opened.length, 1);
  assert.equal(JSON.parse((await s.app(tapOf("/start", SCRATCH))).body).ok, false); // refused, with the same id: the first tap keeps its step
  const late = await open(s.app, HOME());
  assert.deepEqual(steps(late), [{ tap: TAP, text: "Opening the agent…" }]);
  end(); assert.equal(JSON.parse((await post).body).ok, true);
  const after = await open(s.app, HOME());
  assert.deepEqual(steps(after), []);
  late.close(); after.close();
});

test("a Sandboxed start from an issue or a brief says that it opens the agent once", async () => {
  const s = setup({ run: gitOk }), h = await open(s.app, HOME());
  const r = JSON.parse((await s.app(tapOf("/start", { ...SCRATCH, way: "sandboxed" }))).body);
  assert.equal(r.ok, true, JSON.stringify(r));
  assert.deepEqual(steps(h).map((x) => x.text), ["Opening the agent…"]);
  h.close();
});

test("a Sandboxed start of a draft says that it reads the draft, then that it starts the run", async () => {
  const s = setup({ run: (cmd, args) => (cmd === "git" ? gitOk(cmd, args) : { code: 0, stdout: '{"worktree":"/w/n"}' }) }), h = await open(s.app, HOME());
  s.f.core.musterOf = () => ({ starts: true, has: ["mode"], runs: [], requests: [] });
  await s.app(tapOf("/start", { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "auto", agent: "claude" }));
  assert.deepEqual(steps(h), [{ tap: TAP, text: "Reading the draft…" }, { tap: TAP, text: "Starting the run…" }]);
  h.close();
});

test("a row's step, a Pause and a draft's Full access start say that the agent opens; a refused one says nothing", async () => {
  for (const [path, form] of [["/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Plan" }], ["/pause", { repo: "/r/forge", track: "/w/feat-x", tab: "design", branch: "feat/x" }],
    ["/start", { repo: "/r/forge", draft: "web-home", way: "full-access", mode: "auto", agent: "claude" }]]) {
    const s = setup(), h = await open(s.app, HOME());
    const r = JSON.parse((await s.app(tapOf(path, form))).body);
    assert.equal(r.ok, true, path + JSON.stringify(r));
    assert.deepEqual(steps(h), [{ tap: TAP, text: "Opening the agent…" }], path);
    h.close();
  }
  const s = setup(), h = await open(s.app, HOME());
  assert.equal(JSON.parse((await s.app(tapOf("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/other", step: "Plan" }))).body).ok, false);
  assert.deepEqual(steps(h), []);
  h.close();
});

test("a confirmed Merge says that it merges on GitHub, before the engine runs; the question before it and Send back say nothing", async () => {
  let before = null, h = null;
  const s = setup({ run: (cmd) => { if (cmd !== "muster") return {}; before ??= steps(h).map((x) => x.text); return { code: 0, stdout: "Merged." }; } });
  h = await open(s.app, HOME());
  const { confirm } = JSON.parse((await s.app(tapOf("/answer", { id: "rq1", pick: "Merge" }))).body);
  assert.equal(confirm.label, "Merge");
  assert.deepEqual(steps(h), []);
  assert.equal(JSON.parse((await s.app(tapOf("/answer", confirm.fields))).body).ok, true);
  assert.deepEqual(before, ["Merging on GitHub…"]);
  assert.deepEqual(steps(h), [{ tap: TAP, text: "Merging on GitHub…" }]);
  h.close();
  const b = setup({ run: (cmd) => (cmd === "muster" ? { code: 0, stdout: "ok" } : {}) }), c = await open(b.app, HOME());
  await b.app(tapOf("/answer", { id: "rq1", pick: "Send back" }));
  assert.deepEqual(steps(c), []);
  c.close();
});

test("a tap id that is not a UUID, no tap id, and a POST without the JSON header send no step", async () => {
  for (const tap of ["x", "", TAP + "\n\nevent: changed", TAP.replaceAll("-", ""), null]) {
    const s = setup({ run: gitOk }), h = await open(s.app, HOME());
    assert.equal(JSON.parse((await s.app(tapOf("/start", SCRATCH, tap))).body).ok, true, String(tap));
    assert.deepEqual(steps(h), [], String(tap));
    h.close();
  }
  const s = setup({ run: gitOk }), h = await open(s.app, HOME());
  assert.equal((await s.app({ ...tapOf("/start", SCRATCH), headers: {} })).status, 303);
  assert.deepEqual(steps(h), []);
  h.close();
});

test("the 5 s timer polls the multiplexers before it draws: a Rex agent's new status says changed", async () => {
  const s = setup(), agent = { address: "b7", status: "idle", key: "claude", cwd: "/w/feat-x", mux: "rex" };
  let next = "idle";
  s.f.A.agents = () => [{ ...agent }];
  s.f.A.poll = async () => { await wait(5); agent.status = next; };
  const c = await open(s.app, HOME()), before = changes(c);
  next = "working";
  s.timers.find((t) => t.ms === 5000).fn();
  await wait(30);
  assert.equal(changes(c), before + 1);
  c.close();
});

test("the 5 s timer: a multiplexer read that hangs holds back no news of the engine", async () => {
  const s = setup(), agent = { address: "b7", status: "idle", key: "claude", cwd: "/w/feat-x", mux: "rex" };
  s.f.A.agents = () => [{ ...agent }];
  s.f.A.poll = () => new Promise(() => {});
  const c = await open(s.app, HOME()), before = changes(c);
  agent.status = "working";
  s.timers.find((t) => t.ms === 5000).fn();
  await wait(30);
  assert.equal(changes(c), before + 1);
  c.close();
});

test("a stream says changed when a machine's rows change, and not after a read that gave the same", async () => {
  let at = 0, let_, answer, fail = false;
  const held = new Promise((r) => { let_ = r; }), real = Date.now;
  const t = { status: { group: "work", sub: null }, repo: { root: "/r", label: "forge" }, line: "Building" };
  answer = () => ({ loaded: true, countKnown: true, repos: [], lanes: [{ key: "flight", rows: [{ key: "k", lane: "flight", title: "A change", t }] }] });
  Date.now = () => real() + at; // before createApp: the machines take the clock then
  try {
    const s = setup({ links: [{ name: "studio", url: "https://studio.example:8802" }], readHome: async () => { await held; if (fail) throw new Error("down"); return answer(); } });
    const c = await open(s.app, HOME()), tick = async () => { at += 20000; await s.timers[0].fn(); await wait(20); return changes(c); };
    assert.equal(changes(c), 1); // the first digest's
    let_(); await wait(20);
    assert.equal(changes(c), 2);
    assert.equal(await tick(), 2);
    t.line = "Testing";
    assert.equal(await tick(), 3);
    fail = true;
    assert.equal(await tick(), 4);
    assert.equal(await tick(), 4);
    c.close();
  } finally { Date.now = real; }
});
