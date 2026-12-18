import { test } from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import http from "node:http";
import { readFileSync } from "node:fs";
import { createApp, gate, serve, muxes, linksOf, agentOf, otherOrigin, CSP, RELEASE_CSP } from "./server.js";
import { esc, link, post, matchQ, requestBlock, confirmPage, homePage, homeTitle, trackPage, backlogPage } from "./page.js";
import { fakeCore, seed, fakeStream } from "./fake.js";
import { tracks, homeRow, EMPTY } from "./model.js";
import { emptyData } from "./load.js";

const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const mk = (f) => createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });

// #363: a sandbox may forbid a local port. Only EPERM and EACCES mean "cannot"; any other error fails loudly.
const noPort = await new Promise((resolve, reject) => {
  const s = net.createServer();
  s.once("error", (e) => (e.code === "EPERM" || e.code === "EACCES" ? resolve(true) : reject(e)));
  s.listen(0, "127.0.0.1", () => s.close(() => resolve(false)));
});
const portless = { skip: noPort && "no local port can be opened here (a sandbox); CI runs this test" };

test("esc escapes the five characters", () => {
  assert.equal(esc('<a href="x">&\''), "&lt;a href=&quot;x&quot;&gt;&amp;&#39;");
});

test("link and post escape every value", () => {
  const l = link('/a?b="c"&d', "<x>");
  assert.ok(l.includes('href="/a?b=&quot;c&quot;&amp;d"'));
  assert.ok(l.includes("&lt;x&gt;"));
  const p = post("/p", { k: '"><i>' }, "<go>");
  assert.ok(p.includes('value="&quot;&gt;&lt;i&gt;"'));
  assert.ok(p.includes("&lt;go&gt;"));
  assert.ok(!p.includes("<i>"));
});

test("matchQ", () => {
  const i = { number: 12, title: "Alpha" };
  assert.equal(matchQ(i, ""), true);
  assert.equal(matchQ(i, "alp"), true);
  assert.equal(matchQ(i, "#12"), true);
  assert.equal(matchQ(i, "beta"), false);
});

test("gate on the local port", () => {
  const o = { tailnet: false, allow: [], names: ["127.0.0.1:8801", "localhost:8801"], origins: ["http://127.0.0.1:8801", "http://localhost:8801"] };
  const good = "127.0.0.1:8801";
  assert.equal(gate({ method: "GET", headers: { host: good } }, o), null);
  assert.equal(gate({ method: "GET", headers: { host: "evil.example:8801" } }, o).status, 403);
  assert.equal(gate({ method: "POST", headers: { host: good } }, o).status, 403);
  assert.equal(gate({ method: "POST", headers: { host: good, origin: "https://evil.example" } }, o).status, 403);
  assert.equal(gate({ method: "POST", headers: { host: good, origin: "http://127.0.0.1:8801" } }, o), null);
  assert.equal(gate({ method: "PUT", headers: { host: good } }, o).status, 405);
  assert.equal(gate({ method: "HEAD", headers: { host: good } }, o).status, 405);
});

test("gate on the tailnet port", () => {
  const o = { tailnet: true, allow: ["me@example.com"], names: [], origins: ["https://m.example.ts.net:8802"] };
  const origin = "https://m.example.ts.net:8802";
  assert.equal(gate({ method: "GET", headers: {} }, o).status, 403);
  assert.equal(gate({ method: "GET", headers: { "tailscale-user-login": "other@example.com" } }, o).status, 403);
  assert.equal(gate({ method: "GET", headers: { "tailscale-user-login": "Me@Example.com" } }, o), null);
  assert.equal(gate({ method: "POST", headers: { "tailscale-user-login": "me@example.com", origin } }, o), null);
  assert.equal(gate({ method: "POST", headers: { origin } }, o).status, 403);
  assert.equal(gate({ method: "POST", headers: { "tailscale-user-login": "me@example.com", origin: "http://127.0.0.1:8802" } }, o).status, 403);
});

test("the page draws the lanes and escapes their text", async () => {
  const f = fakeCore(); seed(f);
  f.core.found = { assigned: [{ repository: { name: "forge", nameWithOwner: "o/forge" }, number: 8, title: "<script>alert(1)</script>", url: "https://github.com/o/forge/issues/8", labels: [], createdAt: "2026-12-01T00:00:00Z" }], paused: [], merged: [] };
  const r = await mk(f)(rq());
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));
  assert.ok(!/<script(?![^>]*src=)/.test(r.body));
  assert.ok(r.body.includes('<script type="module" src="/home.js"></script>'));
  assert.ok(!(await mk(f)(rq({ query: new URLSearchParams("frame=1") }))).body.includes("<script"));
  for (const s of ["Backlog shows every label", "Stuck run", "Web home", "Seven", 'action="/refresh"']) assert.ok(r.body.includes(s), s);
});

test("a Home row renders the real external-link SVG", async () => {
  const f = fakeCore(); seed(f);
  const { body } = await mk(f)(rq({ query: new URLSearchParams("repo=/r/forge") }));
  const row = body.match(/<div class="row dense"[^>]*data-row="backlog:#7".*?<\/div>/)?.[0];
  assert.ok(row, "the seeded issue row is present");
  assert.match(row, /aria-label="Open on GitHub"><svg class="i" aria-hidden="true"[^>]*><path d="M15 3h6v6"\/><path d="M10 14 21 3"\/>/);
});

test("an empty loaded Home is all clear", async () => {
  const f = fakeCore(); f.core.loaded = true;
  const r = await mk(f)(rq());
  assert.ok(r.body.includes(EMPTY.needs));
});

test("an empty In progress lane says what to do and links to Start; an empty Done lane says so", async () => {
  const f = fakeCore(); seed(f);
  Object.assign(f.store.get("forge.muster.").files, { runs: [], requests: [] });
  Object.assign(f.core.repos[0].data, { drafts: [], worktrees: [{ path: "/r/forge", branch: "main", main: true }], docs: {}, ages: {}, ahead: {} });
  const q = () => mk(f)(rq({ query: new URLSearchParams("repo=/r/forge") }));
  const b = (await q()).body;
  assert.ok(b.includes(EMPTY.needs) && b.includes(EMPTY.flightTitle) && b.includes(EMPTY.flightText) && b.includes(EMPTY.done));
  assert.equal(b.split(EMPTY.flightTitle).length, 2, "the empty text shows once: Up next stays bare");
  assert.ok(b.includes('<a href="/start?repo=%2Fr%2Fforge" class="btn primary">+ Start work</a>'));
  f.A.up = () => false;
  assert.ok(!(await q()).body.includes("+ Start work"));
});

test("a row in Needs you and In progress is a card with its tone, title, reason and facts; backlog and done rows stay dense", async () => {
  const f = fakeCore(); seed(f);
  const b = (await mk(f)(rq({ query: new URLSearchParams("repo=/r/forge") }))).body;
  assert.ok(b.includes('<article class="wcard'));
  assert.equal(b.split('<article class="wcard').length - 1, 4); // two run rows, the draft and the track
  assert.ok(b.includes("Backlog shows every label") && b.includes("Stuck run") && b.includes("Your move"));
  assert.ok(b.includes('<a href="/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x" class="t">'));
  assert.ok(/<div class="row dense"[^>]*>.*?Seven/.test(b));
  assert.ok(!/<article[^>]*>(?:(?!<\/article>).)*Seven/s.test(b));
  const fact = homePage({ lanes: [{ key: "flight", title: "In progress", count: 1, rows: [{ key: "k", lane: "flight", dense: false, tone: "idle", title: "T", meta: "m",
    item: { group: "flight", repo: "forge", reason: "Building", progress: { done: 2, total: 5 }, pr: { number: 3, checks: { failed: 1 } } } }] }], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null });
  assert.ok(fact.includes('<span class="fact t-stop">1 checks failed</span>') && fact.includes("2 of 5 tasks") && /<i class="d"><\/i><i class="d"><\/i><i class="n"><\/i>/.test(fact));
});

test("homeTitle puts the Needs-you count first, and none when it is zero or not known", () => {
  const v = (o) => ({ lanes: [{ key: "needs", rows: [{}, {}] }], errs: [], musterErrs: [], loaded: true, here: { root: "/r/forge" }, ...o });
  assert.equal(homeTitle(v()), "(2) Home · forge");
  assert.equal(homeTitle(v({ lanes: [{ key: "needs", rows: [] }] })), "Home · forge");
  assert.equal(homeTitle(v({ here: null })), "(2) Home");
  for (const o of [{ errs: ["gh failed"] }, { musterErrs: ["status exited 1"] }, { loaded: false }]) assert.equal(homeTitle(v(o)), "Home · forge");
  const page = (o) => homePage({ lanes: [], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null, ...o });
  const ok = page({});
  assert.ok(ok.includes("<title>Home</title>") && !ok.includes("forge-count"));
  for (const o of [{ errs: ["x"] }, { musterErrs: ["x"] }, { loaded: false }]) assert.ok(page(o).includes('<meta name="forge-count" content="unknown">'));
});

test("Home's page carries data-home, with no rows too; the Backlog and Track pages do not", () => {
  const home = homePage({ lanes: [], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null });
  assert.ok(home.includes("<main data-home>"));
  const row = { title: "T", item: { repo: "o/forge", branch: "feat/x", reason: "r", agents: [], issues: [], design: "d.md" }, requests: [] };
  const track = trackPage({ place: { repo: "/r", track: "/w/x", tab: "design" }, row, detail: { text: null, issues: [], log: [], error: null } });
  const back = backlogPage({ here: { root: "/r/forge" }, issues: [], shown: [], picked: [], q: "", up: true, now: 0 });
  assert.ok(!track.includes("data-home") && !back.includes("data-home"));
});

test("refreshing draws a hidden marker inside main and a Refresh icon that can turn, not a line", () => {
  const v = (refreshing) => homePage({ lanes: [], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing, up: true, said: null });
  const on = v(true);
  assert.ok(on.includes('<main data-home><i id="loading" hidden></i>') && on.includes('class="icon rf"') && !on.includes("Showing the last data"));
  assert.ok(!v(false).includes('id="loading"'));
});

test("the first button of a card whose tone is you is yellow, and no other card's", () => {
  const lane = (key) => ({ key, title: "L", count: 1, rows: [{ key: "k", lane: key, dense: false, tone: "blocked", title: "T", meta: "m", item: { group: key, reason: "r" } }] });
  const html = (key) => homePage({ lanes: [lane(key)], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null, actions: () => '<form method="post"><button>Merge</button></form><button>Other</button>' });
  assert.ok(html("needs").includes('<button class="you">Merge</button></form><button>Other</button>'));
  assert.ok(!html("flight").includes('class="you"'));
});

test("Home's Backlog line has the repository menu only with more than one repository", () => {
  const home = (repos) => homePage({ lanes: [{ key: "backlog", title: "Backlog · forge", count: 0, rows: [] }], errs: [], musterErrs: [], repos, here: { root: "/r/forge", on: null }, loaded: true, refreshing: false, up: true, said: null, actions: () => "" });
  const two = home([{ root: "/r/forge", on: null }, { root: "/c/rcai", on: null }]);
  assert.ok(two.includes('title="Show another repository\'s backlog"') && two.includes('href="/?repo=%2Fc%2Frcai"'));
  const one = home([{ root: "/r/forge", on: null }]);
  assert.ok(!one.includes('title="Show another repository\'s backlog"') && one.includes("Backlog · forge"));
});

test("Home with only Reply cards still reloads; an open request stops the reload", async () => {
  const f = fakeCore(); seed(f);
  f.store.get("forge.muster.").files.requests = [];
  f.store.get("forge.muster.").files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", title: "Full", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main" });
  const b = (await mk(f)(rq({ query: new URLSearchParams("repo=/r/forge") }))).body;
  assert.ok(b.includes('<details class="reply"><summary class="btn">Reply</summary><form method="post" action="/reply">'));
  assert.ok(b.includes('<noscript><meta http-equiv="refresh"') && b.includes('<meta name="forge-refresh" content="60'));
  seed(f);
  const busy = (await mk(f)(rq({ query: new URLSearchParams("repo=/r/forge") }))).body;
  assert.ok(!busy.includes('http-equiv="refresh"') && !busy.includes("forge-refresh"));
});

test("each Home row carries its key and lane; a button with a class nokey keeps it", () => {
  const home = (lane, rows, o = {}) => homePage({ lanes: [{ key: lane, title: "L", count: rows.length, rows }], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null, ...o });
  const row = { key: 'k"1', lane: "flight", dense: false, tone: "idle", title: "T", meta: "m" };
  const flight = home("flight", [row]);
  assert.ok(flight.includes('data-row="k&quot;1"') && flight.includes('data-lane="flight"'));
  const needs = home("needs", [{ ...row, lane: "needs", tone: "blocked", item: { group: "needs", repo: "forge", reason: "Stuck" } }]);
  assert.ok(/<article class="wcard[^>]*data-row="k&quot;1" data-lane="needs"/.test(needs));
  const backlog = home("backlog", [{ ...row, lane: "backlog", dense: true }]);
  assert.ok(/<div class="row dense" data-row=/.test(backlog));
  assert.ok(home("flight", [row], { actions: () => post("/next", {}, "Remove worktree", "nokey") }).includes('class="nokey"'));
});

test("a link that is not https is not drawn", () => {
  const html = homePage({ lanes: [{ key: "flight", title: "In progress", count: 1, rows: [{ key: "k", lane: "flight", dense: false, tone: "idle", title: "T", meta: "m", url: "javascript:alert(1)" }] }],
    errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null });
  assert.ok(!html.includes("javascript:"));
});

test("a full access run's why is escaped: no tag, no link", () => {
  const why = "the agent asks you: <b>x</b> & [a](http://b)";
  const t = tracks({ root: "/r", nwo: "me/r", now: 1e12, worktrees: [{ path: "/r", branch: "main", main: true }, { path: "/w/f", branch: "feat/f", main: false }], prs: [],
    runs: [{ card: "t_1", backend: "files", branch: "feat/f", clone: "/r", repo: "me/r", kind: "full-access", state: "asking", runState: "asking", actor: "human", why, text: "", at: 1 }], requests: [] }).find((x) => x.branch === "feat/f");
  const row = homeRow("needs", t, 1e12);
  const html = homePage({ lanes: [{ key: "needs", title: "Needs you", count: 1, rows: [row] }], errs: [], musterErrs: [], repos: [], here: null, loaded: true, refreshing: false, up: true, said: null });
  assert.ok(row.meta.includes("full access"));
  assert.ok(html.includes("&lt;b&gt;x&lt;/b&gt;") && !html.includes("<b>x</b>") && !html.includes('href="http://b'));
});

test("a failed refresh is said once", async () => {
  const f = fakeCore({ folders: async () => { throw new Error("<b>boom</b>"); } });
  const app = mk(f);
  await app(rq({ method: "POST", path: "/refresh" }));
  assert.ok(!(await app(rq({ query: new URLSearchParams("frame=1") }))).body.includes("Refresh failed")); // Home behind a window does not use the line up
  assert.ok((await app(rq())).body.includes("Refresh failed: &lt;b&gt;boom&lt;/b&gt;"));
  assert.ok(!(await app(rq())).body.includes("Refresh failed"));
});

test("an unknown path is 404", async () => {
  assert.equal((await mk(fakeCore())(rq({ path: "/nope" }))).status, 404);
});

test("POST /refresh runs a refresh and goes back to the repository", async () => {
  const f = fakeCore(); seed(f);
  const r = await mk(f)(rq({ method: "POST", path: "/refresh", form: new URLSearchParams("repo=/r/forge") }));
  assert.equal(r.status, 303);
  assert.equal(r.headers.location, "/?repo=%2Fr%2Fforge");
  assert.ok(f.calls.length > 0);
});

test("no multiplexer: the page says so", async () => {
  const f = fakeCore({ up: () => false });
  assert.ok((await mk(f)(rq())).body.includes("No multiplexer answers on this machine."));
});

const app = async (req) => (req.path === "/nope" ? { status: 404, body: "no" } : { status: 200, body: "ok" });

test("serve: one server on 127.0.0.1 behind the lock", portless, async () => {
  const s = await serve({ port: 0, allow: [], origin: "", app });
  try {
    assert.equal(s.servers.length, 2);
    assert.equal(s.release.length, 1);
    assert.equal(s.servers[0].address().address, "127.0.0.1");
    const p = s.servers[0].address().port;
    assert.equal((await fetch(`http://127.0.0.1:${p}/nope`)).status, 404);
    assert.equal((await fetch(`http://127.0.0.1:${p}/x`, { method: "POST" })).status, 403);
    assert.equal((await fetch(`http://127.0.0.1:${p}/stop`, { method: "POST", headers: { origin: "https://other.example" } })).status, 403);
    const ok = await fetch(`http://127.0.0.1:${p}/x`, { method: "POST", headers: { origin: `http://127.0.0.1:${p}` } });
    assert.equal(ok.status, 200);
    assert.equal(ok.headers.get("cache-control"), "no-store");
  } finally { await s.close(); }
});

test("serve: a tailnet port that needs a login from the allow list", portless, async () => {
  const s = await serve({ port: 0, allow: ["Me@Example.com"], origin: "https://m.example.ts.net:8802", app });
  try {
    assert.equal(s.servers.length, 4);
    assert.equal(s.release.length, 2);
    for (const x of s.servers) assert.equal(x.address().address, "127.0.0.1");
    const p = s.servers[1].address().port;
    assert.equal((await fetch(`http://127.0.0.1:${p}/`)).status, 403);
    assert.equal((await fetch(`http://127.0.0.1:${p}/`, { headers: { "Tailscale-User-Login": "me@example.com" } })).status, 200);
  } finally { await s.close(); }
});

// One request with any headers (fetch may not set Host).
const ask = (port, { method = "GET", headers = {} } = {}) => new Promise((resolve, reject) => {
  const r = http.request({ host: "127.0.0.1", port, method, path: "/", headers }, (res) => { let body = ""; res.on("data", (c) => (body += c)); res.on("end", () => resolve({ status: res.statusCode, headers: res.headers, body })); });
  r.on("error", reject); r.end();
});
const seen = async (req) => ({ status: 200, body: JSON.stringify({ release: req.release, other: req.other }) });

test("otherOrigin moves the port and needs one", () => {
  assert.equal(otherOrigin("https://m.example.ts.net:8802", 2), "https://m.example.ts.net:8804");
  assert.equal(otherOrigin("https://m.example.ts.net:8804", -2), "https://m.example.ts.net:8802");
  assert.throws(() => otherOrigin("https://m.example.ts.net", 2), /--origin needs a port/);
  assert.throws(() => otherOrigin("https://m.example.ts.net:65534", 2), /65533 or lower/); // never the same origin back
});

test("serve: the release origin on its own ports tells the app which origin a request came on", portless, async () => {
  const one = await serve({ port: 0, app: seen });
  try { assert.equal(one.servers.length, 2); assert.equal(one.release.length, 1); } finally { await one.close(); }
  const s = await serve({ port: 0, allow: ["Me@Example.com"], origin: "https://m.example.ts.net:8802", app: seen });
  try {
    const [a, , r] = s.servers.map((x) => x.address().port), login = { "tailscale-user-login": "me@example.com" };
    assert.equal(s.release[0], s.servers[2]);
    assert.equal(s.release[1], s.servers[3]);
    const get = async (port, headers) => { const x = await ask(port, { headers }); return { ...x, json: x.status === 200 ? JSON.parse(x.body) : null }; };
    let x = await get(a, { host: `127.0.0.1:${a}` });
    assert.deepEqual(x.json, { release: false, other: `http://127.0.0.1:${r}` });
    assert.equal(x.headers["content-security-policy"], CSP);
    assert.deepEqual((await get(a, { host: `localhost:${a}` })).json, { release: false, other: `http://localhost:${r}` });
    x = await get(r, { host: `127.0.0.1:${r}` });
    assert.deepEqual(x.json, { release: true, other: `http://127.0.0.1:${a}` });
    assert.equal(x.headers["content-security-policy"], RELEASE_CSP);
    assert.equal(RELEASE_CSP, "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
    assert.equal((await get(r, { host: `127.0.0.1:${a}` })).status, 403);
    assert.equal((await ask(r, { method: "POST", headers: { host: `127.0.0.1:${r}`, origin: `http://127.0.0.1:${a}` } })).status, 403);
    assert.equal((await ask(r, { method: "POST", headers: { host: `127.0.0.1:${r}`, origin: `http://127.0.0.1:${r}` } })).status, 200);
    const ta = s.servers[1].address().port, tr = s.release[1].address().port;
    assert.deepEqual((await get(ta, login)).json, { release: false, other: "https://m.example.ts.net:8804" });
    assert.equal((await get(tr, {})).status, 403);
    assert.equal((await ask(tr, { method: "POST", headers: { ...login, origin: "https://m.example.ts.net:8802" } })).status, 403);
    x = await ask(tr, { method: "POST", headers: { ...login, origin: "https://m.example.ts.net:8804" } });
    assert.equal(x.status, 200);
    assert.deepEqual(JSON.parse(x.body), { release: true, other: "https://m.example.ts.net:8802" });
  } finally { await s.close(); }
});

test("serve: a given port puts the release ports at plus 2 and plus 3", portless, async () => {
  for (let i = 0; ; i++) { // another program can hold one of the four ports: try again elsewhere
    const p = 20000 + Math.floor(Math.random() * 20000);
    let s; try { s = await serve({ port: p, allow: ["me@example.com"], origin: `https://m.example.ts.net:${p + 1}`, app: seen }); } catch (e) { if (i < 9 && e.code === "EADDRINUSE") continue; throw e; }
    try { assert.deepEqual(s.servers.map((x) => x.address().port), [p, p + 1, p + 2, p + 3]); } finally { await s.close(); }
    return;
  }
});

test("serve: a target that is not a URL answers 400 and the server stays up", portless, async () => {
  const s = await serve({ port: 0, allow: [], origin: "", app });
  try {
    const p = s.servers[0].address().port;
    const answer = await new Promise((resolve, reject) => {
      const c = net.connect(p, "127.0.0.1", () => c.end("GET //[ HTTP/1.1\r\nHost: 127.0.0.1:" + p + "\r\nConnection: close\r\n\r\n"));
      let text = ""; c.on("data", (b) => { text += b; }); c.on("end", () => resolve(text)); c.on("error", reject);
    });
    assert.match(answer, /^HTTP\/1\.1 400 /);
    const nope = await fetch(`http://127.0.0.1:${p}/nope`);
    assert.equal(nope.status, 404);
    const CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-src 'self'; frame-ancestors 'self'"; // no other site frames Home, and only Home's own scripts and styles load
    assert.equal(nope.headers.get("content-security-policy"), CSP);
    assert.equal((await fetch(`http://127.0.0.1:${p}/`)).headers.get("content-security-policy"), CSP);
  } finally { await s.close(); }
});

test("GET /home.js serves the page script", async () => {
  const f = fakeCore(); seed(f);
  const r = await mk(f)(rq({ path: "/home.js" }));
  assert.equal(r.status, 200);
  assert.equal(r.headers["content-type"], "text/javascript; charset=utf-8");
  assert.ok(r.body.includes("forge.toasts"));
});

// #351: /refresh runs inside act, as the other POSTs do: a tap during another action refreshes nothing and leaves core.force alone.
test("POST /refresh waits its turn behind another action", async () => {
  let release; const held = new Promise((r) => { release = r; });
  const f = fakeCore({}, async (cmd) => { if (cmd === "muster") { await held; return { code: 0 }; } return {}; }); seed(f);
  const app = mk(f);
  const first = app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Send back") }));
  while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
  const before = f.calls.length;
  await app(rq({ method: "POST", path: "/refresh", form: new URLSearchParams("repo=/r/forge") }));
  assert.equal(f.calls.length, before);
  assert.ok(!f.core.force);
  assert.ok((await app(rq())).body.includes("Another action is running."));
  release(); await first;
});

// #368: a tap refused as busy goes back to the page it came from, repo filter and all. #423: for Start that is its form, with what it sent.
test("a tap refused as busy keeps its repository", async () => {
  let release; const held = new Promise((r) => { release = r; });
  const f = fakeCore({}, async (cmd) => { if (cmd === "muster") { await held; return { code: 0 }; } return {}; }); seed(f);
  const app = mk(f);
  const first = app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Send back") }));
  while (!f.calls.some((c) => c.cmd === "muster")) await new Promise((r) => setTimeout(r, 1));
  const form = new URLSearchParams("repo=/r/forge&issue=8");
  for (const path of ["/refresh", "/next", "/answer", "/reply", "/approve", "/archive", "/activated", "/stop", "/pause"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
  assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/start?repo=%2Fr%2Fforge&issue=8");
  release(); await first;
});

// #433: Home loads itself again each minute, but not while it shows a field the person can type or tick in: the new page would be empty.
const tag = (b) => /<meta http-equiv="refresh" content="([^"]*)">/.exec(b)?.[1];
test("Home refreshes only when it shows no field to fill in", async () => {
  const f = fakeCore(); seed(f);
  const app = mk(f), files = f.store.get("forge.muster.").files, req = files.requests[0];
  const home = async (q = "repo=/r/forge") => (await app(rq({ query: new URLSearchParams(q) }))).body;
  assert.equal(tag(await home()), undefined); // the note field of a request
  files.requests = [{ ...req, questions: [{ text: "A?" }, { text: "B?" }], choices: [["x"], ["y"]], actions: null }];
  const ticks = await home();
  assert.ok(ticks.includes('type="radio"') && !ticks.includes('type="text"'));
  assert.equal(tag(ticks), undefined);
  files.requests = [];
  assert.equal(tag(await home()), "60;url=/?repo=%2Fr%2Fforge&amp;auto=1");
  assert.equal(tag(await home("repo=/r/forge&frame=1")), undefined); // behind a window
  files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", title: "Full", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main" });
  const reply = await home();
  assert.ok(reply.includes('action="/reply"'));
  assert.equal(tag(reply), "60;url=/?repo=%2Fr%2Fforge&amp;auto=1"); // the Reply form is in the page but closed: holdReload (home.js) keeps the tag off an open one
});

test("Home with no repository refreshes too", async () => {
  const f = fakeCore(); f.core.loaded = true;
  assert.equal(tag((await mk(f)(rq())).body), "60;url=/?auto=1");
});

test("a page that loaded itself again does not use up the one-time line", async () => {
  const f = fakeCore(); seed(f);
  const app = mk(f);
  await app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=zz") }));
  assert.ok(!(await app(rq({ query: new URLSearchParams("auto=1") }))).body.includes("That request is gone"));
  assert.ok((await app(rq())).body.includes("That request is gone"));
});

test("Start and the confirm page do not refresh", async () => {
  const f = fakeCore(); seed(f);
  const app = mk(f);
  for (const q of ["repo=/r/forge", "repo=/r/forge&draft=web-home"]) assert.equal(tag((await app(rq({ path: "/start", query: new URLSearchParams(q) }))).body), undefined);
  const ask = await app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=rq1&pick=Merge") }));
  assert.ok(ask.body.includes("Merge now, as it stands?"));
  assert.equal(tag(ask.body), undefined);
  f.core.repos.push({ ...f.core.repos[0], root: "/r/other" });
  assert.equal(tag((await app(rq({ path: "/start" }))).body), undefined); // the list of repositories
});

test("web Home runs no engine action by itself: an answer, a Reply and an archive go through the loader core", () => {
  const text = readFileSync(new URL("./server.js", import.meta.url), "utf8");
  assert.doesNotMatch(text, /answerArgv|replyArgv|approveArgv|archiveArgv|retryArgv|musterCmd|confirmOf|isMerge|createHash/);
  for (const re of [/core\.answer\(/, /core\.reply\(/, /core\.archive\(/, /core\.retry\(/]) assert.match(text, re);
});

test("web Home keeps no rule of its own for a row's step: actOf and POST /next map model.js rowAction", () => {
  const text = readFileSync(new URL("./server.js", import.meta.url), "utf8");
  assert.doesNotMatch(text, /nextStep\(|designStep\(/);
  assert.match(text, /rowAction\(/);
  assert.doesNotMatch(text.replace("core.loadMuster(null, call, true)", ""), /ownsTree\(|--show-current|skill: "pause"|loadMuster\(/); // the 5 s read of GET /events is a plain read, not a check // Pause and a row's step run in the loader core, with its checks
  for (const re of [/core\.pause\(/, /core\.step\(/]) assert.match(text, re);
});

test("muxes: the relay or the Herdr app opens agents, the other one lists", async () => {
  const seen = [];
  const exec = async (cmd, args) => { seen.push(cmd); return { code: 1, stdout: "", stderr: "" }; };
  for (const [v, opener] of [["relay", "muster"], [undefined, "herdr-app"], ["herdr-app", "herdr-app"]]) {
    seen.length = 0;
    const { mux, also } = muxes(v, exec, {});
    await assert.rejects(mux.open({ folder: "/w", argv: ["claude"], task: "" }));
    assert.equal(seen[0], opener);
    seen.length = 0;
    await also.look();
    assert.equal(seen.includes("muster"), opener !== "muster");
  }
  assert.throws(() => muxes("orca", exec, {}), /--multiplexer is herdr-app or relay/);
});

test("linksOf: --link <name>=<http or https address>, any number of times", () => {
  assert.deepEqual(linksOf(["--port", "1", "--link", "mini=https://mini.ts.net:8802", "--link", "vps=http://10.0.0.2:8801/"]), [{ name: "mini", url: "https://mini.ts.net:8802" }, { name: "vps", url: "http://10.0.0.2:8801/" }]);
  assert.deepEqual(linksOf([]), []);
  for (const bad of [["--link"], ["--link", "my mini=https://x"], ["--link", "mini=https://x y"], ["--link", "mini"], ["--link", "=https://x"], ["--link", "mini=javascript:alert(1)"], ["--link", "mini=ftp://x"], ["--link", "mini=notaurl"], ["--link", "a=http://:"], ["--link", "a=http:///"], ["--link", "a=http://x:99999"], ["--link", "mini=https://u:p@x"], ["--link", "mini=https://u@x"]]) assert.throws(() => linksOf(bad), /--link is <name>=<http or https address>/);
});

test("Home's bar links to the other Homes, escaped, and says nothing with none", async () => {
  const f = fakeCore(); seed(f);
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mi<ni", url: "https://mini.ts.net:8802" }] });
  const body = (await app(rq())).body;
  for (const s of ["Also:", 'href="https://mini.ts.net:8802"', "mi&lt;ni"]) assert.ok(body.includes(s), s);
  assert.ok(!(await mk(f)(rq())).body.includes("Also:"));
});

// --- the Chat tab: the event stream and the forms' routes ---
const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
const chatSetup = ({ relays = [RELAY], lines = [], end = false, run = () => ({ code: 0, stdout: "", stderr: "" }) } = {}) => {
  const st = fakeStream(lines, { end });
  const f = fakeCore({ relays: () => relays, stream: st.make }, (cmd, args) => (cmd === "muster" ? run(cmd, args) : {})); seed(f);
  return { f, st, app: mk(f) };
};
const ev = (e) => JSON.stringify({ n: 1, at: 1, ...e });
const said = (n, text) => ev({ kind: "said", q: n, text, queued: false });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const EQ = () => rq({ path: "/chat/events", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&tab=chat&chat=ab12cd34") });
const open = async (app, req = EQ()) => {
  const r = await app(req), out = [], closers = [];
  if (r.stream) r.stream((t, end) => out.push([t, !!end]), (fn) => closers.push(fn));
  return { r, out, texts: () => out.map((o) => o[0]).join(""), close: () => closers.forEach((fn) => fn()) };
};
const dataOf = (text) => [...text.matchAll(/^event: piece\ndata: (.*)$/gm)].map((m) => JSON.parse(m[1]));

test("GET /home.css and /chat.css answer the styles, and the page links only /home.css", async () => {
  const app = mk(fakeCore());
  const h = await app(rq({ path: "/home.css" })), c = await app(rq({ path: "/chat.css" }));
  for (const r of [h, c]) { assert.equal(r.status, 200); assert.equal(r.headers["content-type"], "text/css; charset=utf-8"); }
  assert.ok(h.body.startsWith(":root{") && h.body.includes("--s-4:16px"));
  assert.ok(c.body.includes("@scope (.chatbox)"));
  const b = (await app(rq())).body;
  assert.ok(b.includes('<link rel="stylesheet" href="/home.css">'));
  for (const s of ["<style", ' style="', "/chat.css"]) assert.ok(!b.includes(s), s);
});

test("GET /chat.js answers the script", async () => {
  const r = await mk(fakeCore())(rq({ path: "/chat.js" }));
  assert.equal(r.status, 200);
  assert.equal(r.headers["content-type"], "text/javascript; charset=utf-8");
  assert.equal(r.body, readFileSync(new URL("./chat.js", import.meta.url), "utf8"));
});

test("GET /live.js answers the script", async () => {
  const r = await mk(fakeCore())(rq({ path: "/live.js" }));
  assert.equal(r.status, 200);
  assert.equal(r.headers["content-type"], "text/javascript; charset=utf-8");
  assert.equal(r.body, readFileSync(new URL("./live.js", import.meta.url), "utf8"));
});

test("GET /chat/events streams one piece event for each piece, and starts the watch of the track's relay", async () => {
  const { st, app } = chatSetup({ lines: [said(1, "hi <b>"), ev({ kind: "state", state: "working", why: null })] });
  const c = await open(app);
  await wait(30);
  assert.deepEqual([st.made[0].cmd, st.made[0].args], ["muster", ["relay", "watch", "ab12cd34", "--track", "/w/feat-x"]]);
  const got = dataOf(c.texts());
  assert.deepEqual(got.map((p) => p.id), ["u-1", "status"]);
  assert.ok(got[0].html.includes("hi &lt;b&gt;") && !got[0].html.includes("<b>"));
  c.close();
});

test("a relay whose agent moved into another worktree is that track's chat, not its start folder's", async () => {
  const moved = chatSetup({ relays: [{ ...RELAY, cwd: "/w/else", track: "/w/feat-x" }], end: true });
  assert.notEqual((await moved.app(EQ())).status, 404); // a stream, not "no chat here"
  const left = chatSetup({ relays: [{ ...RELAY, track: "/w/else" }] });
  assert.equal((await left.app(EQ())).status, 404);
});

test("GET /chat/events: no track or no relay is 404 and starts nothing; another site is 403; a fifth stream is 429", async () => {
  const none = chatSetup({ relays: [] });
  assert.equal((await none.app(EQ())).status, 404);
  const lost = chatSetup();
  assert.equal((await lost.app(rq({ path: "/chat/events", query: new URLSearchParams("repo=/r/forge&path=/elsewhere") }))).status, 404);
  assert.equal(none.st.made.length + lost.st.made.length, 0);
  const { st, app } = chatSetup();
  for (const site of ["cross-site", "same-site", "none"]) assert.equal((await app(rq({ ...EQ(), headers: { "sec-fetch-site": site } }))).status, 403, site);
  assert.equal(st.made.length, 0);
  const cs = [];
  for (let i = 0; i < 4; i++) cs.push(await open(app, rq({ ...EQ(), headers: { "sec-fetch-site": "same-origin" } })));
  assert.equal((await app(EQ())).status, 429);
  cs[0].close();
  assert.ok((await open(app)).r.stream);
});

test("closing the reader stops the watch; a watch that ends first writes gone and ends the answer", async () => {
  const a = chatSetup();
  const c = await open(a.app);
  await wait(10);
  c.close();
  assert.equal(a.st.made[0].stopped, true);
  const b = chatSetup({ lines: [said(1, "x")], end: true });
  const d = await open(b.app);
  await wait(30);
  assert.deepEqual(d.out.at(-1), ["", true]); // the relay still runs (muster serve stopped): no gone, so the browser connects again
  d.close();
  const g = chatSetup({ relays: [{ ...RELAY, state: "gone" }], lines: [said(1, "x")], end: true });
  const e = await open(g.app);
  await wait(30);
  assert.deepEqual(e.out.at(-1), ["event: gone\ndata: {}\n\n", true]);
  e.close();
});

test("a reader that left before the stream started starts no watch and keeps no place", async () => {
  const { st, app } = chatSetup();
  for (let i = 0; i < 6; i++) {
    const r = await app(EQ()), closers = [];
    r.stream(() => {}, (fn) => closers.push(fn), () => true);
    closers.forEach((fn) => fn());
  }
  assert.equal(st.made.length, 0);
  assert.ok((await open(app)).r.stream);
});

test("a piece of an id is sent at once, a quick second one is held, only the newest is kept, and another id sends the held ones first", async () => {
  const chunk = (t) => ev({ kind: "update", update: { sessionUpdate: "agent_message_chunk", content: { type: "text", text: t } } });
  const tool = ev({ kind: "update", update: { sessionUpdate: "tool_call", toolCallId: "a", title: "ls", status: "pending" } });
  const done = ev({ kind: "update", update: { sessionUpdate: "tool_call_update", toolCallId: "a", status: "completed" } });
  const { app } = chatSetup({ lines: [chunk("A"), chunk("B"), chunk("C"), tool, done] });
  const c = await open(app);
  await wait(30);
  const got = dataOf(c.texts());
  // m-1 "A" at once; B and C held (C kept); the tool is another id: the held m-1 goes first, then the tool; its update is held until 100 ms
  assert.deepEqual(got.map((p) => p.id), ["m-1", "m-1", "g-1"]);
  assert.ok(got[1].html.includes("ABC"));
  await wait(150);
  const all = dataOf(c.texts());
  assert.equal(all.length, 4);
  assert.equal(all[3].id, "g-1");
  assert.ok(all[3].html.includes("completed"));
  c.close();
});

const CHAT = (path, body, over = {}) => rq({ method: "POST", path, form: new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "chat", chat: "ab12cd34", ...body }), ...over });
const LOCATION = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=chat";

test("the chat routes run the relay command for the relay the server finds, and go back to the Chat tab", async () => {
  const cases = [
    ["/chat/send", { text: "hello there" }, ["relay", "send", "ab12cd34", "--text=hello there", "--track", "/w/feat-x"]],
    ["/chat/stop", {}, ["relay", "cancel", "ab12cd34", "--track", "/w/feat-x"]],
    ["/chat/unqueue", { q: "741-3" }, ["relay", "unqueue", "ab12cd34", "--q", "741-3", "--track", "/w/feat-x"]],
    ["/chat/answer", { request: "1700-2", answer: "allow" }, ["relay", "answer", "ab12cd34", "--request", "1700-2", "--allow", "--track", "/w/feat-x"]],
    ["/chat/answer", { request: "1700-2", answer: "deny" }, ["relay", "answer", "ab12cd34", "--request", "1700-2", "--deny", "--track", "/w/feat-x"]],
    ["/chat/answer", { request: "1700-2", answer: "choice", choice: "2" }, ["relay", "answer", "ab12cd34", "--request", "1700-2", "--choice", "2", "--track", "/w/feat-x"]],
    ["/chat/restart", {}, ["relay", "restart", "ab12cd34", "--track", "/w/feat-x"]],
    ["/chat/end", { confirmed: "1" }, ["relay", "end", "ab12cd34", "--track", "/w/feat-x"]],
  ];
  for (const [path, body, args] of cases) {
    const { f, app } = chatSetup({ relays: [{ ...RELAY, id: "old00000", at: 1 }, RELAY, { ...RELAY, id: "other000", cwd: "/w/else", at: 9 }] });
    const r = await app(CHAT(path, { ...body, relay: "evil" }));
    assert.equal(r.status, 303, path);
    assert.equal(r.headers.location, LOCATION);
    assert.deepEqual(f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), [args], path + JSON.stringify(body));
  }
});

test("the chat routes refuse a bad value with 400 and run nothing; an empty text says so", async () => {
  const bad = [["/chat/unqueue", { q: "1" }], ["/chat/unqueue", { q: "x" }], ["/chat/unqueue", { q: "-1" }], ["/chat/answer", { request: "1;rm", answer: "allow" }], ["/chat/answer", { request: "1-2", answer: "maybe" }], ["/chat/answer", { request: "1-2", answer: "choice" }], ["/chat/answer", { request: "1-2", answer: "choice", choice: "-1" }], ["/chat/answer", { request: "1-2", answer: "choice", choice: "1;x" }]];
  for (const [path, body] of bad) {
    const { f, app } = chatSetup();
    assert.equal((await app(CHAT(path, body))).status, 400, path + JSON.stringify(body));
    assert.equal(f.calls.filter((c) => c.cmd === "muster").length, 0);
  }
  const { f, app } = chatSetup();
  const r = await app(CHAT("/chat/send", { text: "  \n" }));
  assert.equal(r.status, 303);
  assert.equal(f.calls.filter((c) => c.cmd === "muster").length, 0);
  assert.ok((await app(GET_TRACK())).body.includes("Not sent: the message is empty"));
});

test("a tap from a page drawn for another relay in the folder runs nothing and says the chat changed (#603)", async () => {
  for (const [path, body] of [["/chat/send", { text: "hi" }], ["/chat/stop", {}], ["/chat/unqueue", { q: "1" }], ["/chat/answer", { request: "1-1", answer: "allow" }], ["/chat/restart", {}], ["/chat/end", {}], ["/chat/end", { confirmed: "1" }]]) {
    for (const chat of ["old00000", null]) {
      const { f, app } = chatSetup();
      const form = new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "chat", ...body });
      if (chat) form.set("chat", chat);
      const r = await app(rq({ method: "POST", path, form }));
      assert.equal(r.status, 303, path);
      assert.equal(f.calls.filter((c) => c.cmd === "muster").length, 0, path);
      assert.ok((await app(GET_TRACK())).body.includes("This chat changed"), path);
    }
  }
  const { app } = chatSetup();
  const ask = await app(CHAT("/chat/end", {}));
  assert.ok(ask.body.includes('name="chat" value="ab12cd34"'), "the confirm page keeps the id");
});

test("the event stream of a page drawn for another relay is refused, and a watch whose relay was replaced says gone (#603)", async () => {
  const { app } = chatSetup();
  assert.equal((await app(rq({ path: "/chat/events", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&chat=old00000") }))).status, 404);
  assert.equal((await app(rq({ path: "/chat/events", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x") }))).status, 404);
  const relays = [RELAY];
  const s = chatSetup({ relays, lines: [said(1, "x")], end: true });
  const e = await open(s.app);
  relays.push({ ...RELAY, id: "new00000", at: 9 }); // the watch's relay is replaced while it runs
  await wait(20);
  assert.deepEqual(e.out.at(-1), ['event: gone\ndata: {"changed":true}\n\n', true]);
});

const GET_TRACK = () => rq({ path: "/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&tab=chat") });

test("a command that fails puts its first line in the one-time line; a track with no relay runs nothing", async () => {
  const { app } = chatSetup({ run: () => ({ code: 1, stdout: "That request has ended.\nmore", stderr: "" }) });
  assert.equal((await app(CHAT("/chat/answer", { request: "1-1", answer: "allow" }))).status, 303);
  const page = (await app(GET_TRACK())).body;
  assert.ok(page.includes("That request has ended.") && !page.includes("more"));
  const none = chatSetup({ relays: [] });
  await none.app(CHAT("/chat/stop", {}));
  assert.equal(none.f.calls.filter((c) => c.cmd === "muster").length, 0);
});

test("End session asks first; the chat routes do not use the busy flag; JSON for the script", async () => {
  const { f, app } = chatSetup();
  const ask = await app(CHAT("/chat/end", {}));
  assert.equal(ask.status, 200);
  assert.ok(ask.body.includes('action="/chat/end"') && ask.body.includes('name="confirmed"'));
  assert.equal(f.calls.filter((c) => c.cmd === "muster").length, 0);
  const json = { headers: { accept: "application/json" } };
  const ok = await app(CHAT("/chat/send", { text: "hi" }, json));
  assert.equal(ok.status, 200);
  assert.deepEqual(JSON.parse(ok.body), { ok: true });
  const empty = await app(CHAT("/chat/send", { text: "" }, json));
  assert.deepEqual(JSON.parse(empty.body), { ok: false, said: "Not sent: the message is empty" });
  const failing = chatSetup({ run: () => ({ code: 1, stdout: "No.", stderr: "" }) });
  assert.deepEqual(JSON.parse((await failing.app(CHAT("/chat/stop", {}, json))).body), { ok: false, said: "No." });
  // a slow Start work holds the busy flag; an Allow tap still runs
  let release; const held = new Promise((r) => { release = r; });
  const s = chatSetup({ run: (cmd, args) => (args[1] === "start" ? held.then(() => ({ code: 0 })) : { code: 0, stdout: "" }) });
  const slow = s.app(rq({ method: "POST", path: "/refresh", form: new URLSearchParams("repo=/r/forge") }));
  const r = await s.app(CHAT("/chat/answer", { request: "1-1", answer: "allow" }));
  assert.equal(r.status, 303);
  assert.ok(s.f.calls.some((c) => c.args?.[1] === "answer"));
  release(); await slow;
});

test("serve: the stream head, the pieces, and the end when the reader leaves", portless, async () => {
  let closed = false, push;
  const app = async (req) => (req.path === "/s" ? { stream: (write, onClose) => { push = write; onClose(() => { closed = true; }); } } : { status: 404, body: "no" });
  const s = await serve({ port: 0, allow: [], origin: "", app });
  try {
    const p = s.servers[0].address().port, ac = new AbortController();
    const r = await fetch(`http://127.0.0.1:${p}/s`, { signal: ac.signal });
    assert.equal(r.headers.get("content-type"), "text/event-stream");
    assert.equal(r.headers.get("cache-control"), "no-store");
    assert.equal(r.headers.get("content-security-policy"), "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-src 'self'; frame-ancestors 'self'");
    push("event: piece\ndata: {}\n\n");
    const reader = r.body.getReader();
    assert.match(new TextDecoder().decode((await reader.read()).value), /event: piece/);
    ac.abort();
    await wait(100);
    assert.equal(closed, true);
  } finally { await s.close(); }
});

test("a stream that fails to start still gives back its place: the close handler is registered first", async () => {
  const bad = chatSetup(); bad.f.A.stream = () => { throw new Error("no spawn"); };
  const app2 = mk(bad.f);
  for (let i = 0; i < 6; i++) {
    const r = await app2(EQ()), closers = [];
    assert.ok(r.stream, "try " + i); // a leaked count would answer 429 from the fifth try
    assert.throws(() => r.stream(() => {}, (fn) => closers.push(fn)), /no spawn/);
    closers.forEach((fn) => fn()); // the handler runs these when the answer ends
  }
});

test("serve: a stream that throws after the head ends the answer and runs the close handlers", portless, async () => {
  let closed = false;
  const app = async () => ({ stream: (write, onClose) => { onClose(() => { closed = true; }); throw new Error("boom"); } });
  const s = await serve({ port: 0, allow: [], origin: "", app });
  const seen = []; const on = (e) => seen.push(e); process.on("unhandledRejection", on);
  try {
    const r = await fetch(`http://127.0.0.1:${s.servers[0].address().port}/s`);
    assert.equal(r.headers.get("content-type"), "text/event-stream");
    assert.equal(await r.text(), "");
    await wait(50);
    assert.equal(closed, true);
    assert.equal(seen.length, 0);
  } finally { process.off("unhandledRejection", on); await s.close(); }
});

test("GET /start has one agent kind radio checked", async () => {
  const f = fakeCore(); seed(f);
  const b = (await mk(f)(rq({ path: "/start", query: new URLSearchParams("repo=/r/forge") }))).body;
  assert.ok(!b.includes('<details class="menu">'));
  assert.equal(b.match(/<input type="radio" name="agent"[^>]*checked>/g).length, 1);
});

test("document and ordinary POSTs have separate transport limits", portless, async () => {
  let calls = 0;
  const s = await serve({ port: 0, allow: [], origin: "", app: async () => { calls++; return { status: 200, body: "ok" }; } });
  try {
    const p = s.servers[0].address().port, origin = `http://127.0.0.1:${p}`;
    const post = (path, body) => fetch(origin + path, { method: "POST", headers: { origin }, body });
    const large = new URLSearchParams({ text: "界".repeat(140000), base: "界".repeat(140000) }).toString();
    assert.ok(large.length > 1048576);
    assert.equal((await post("/doc", large)).status, 200);
    assert.equal((await post("/other", "x".repeat(65537))).status, 413);
    assert.equal((await post("/doc", "x".repeat(20 * 1024 * 1024 + 1))).status, 413);
    assert.equal(calls, 1);
  } finally { await s.close(); }
});


test("cleanup request escapes locations and explains the next step", () => {
  const q = { kind: "cleanup", id: "k", questions: [{ text: "cannot preserve: bad", hints: [] }], choices: [["Keep it"]], worktree: "/<folder>", workspace: "<space>" };
  const html = requestBlock(q);
  assert.match(html, /&lt;folder&gt;/); assert.match(html, /&lt;space&gt;/);
  assert.match(html, /Resolve the preservation problem above in this folder, then retry cleanup\./);
  assert.match(requestBlock({ ...q, questions: [{ text: "dirty" }], worktree: null, workspace: null }), /Commit and push work you want to keep, then retry cleanup\./);
});


test("cleanup confirmation escapes locations", () => {
  const html = confirmPage({ text: "Folder: /<folder>. Workspace: <space>.", action: "/answer", fields: {}, label: "Confirm", back: "/" });
  assert.match(html, /&lt;folder&gt;/); assert.match(html, /&lt;space&gt;/);
});

test("Stop in the Track rail confirms the run and preserves the repo, track and tab", async () => {
  const f = fakeCore({}, (cmd) => cmd === "muster" ?
    { code: 0, stdout: JSON.stringify({ card: "c_stop", stop: "requested", text: "Stop requested" }) } : {});
  seed(f);
  const cache = f.store.get("forge.muster.").files;
  const run = { card: "c_stop", kind: "sandboxed", repo: "o/forge", clone: "/r/forge", branch: "feat/x",
    runState: "working", actor: "agent", canStop: true, title: "<Stop me>" };
  cache.runs.push(run);
  const app = mk(f), query = new URLSearchParams({ repo: "/r/forge", path: "/w/feat-x", tab: "plan" });
  const { body } = await app(rq({ path: "/track", query }));
  assert.match(body, /action="\/stop".*class="[^"]*nokey/);
  const fields = { repo: "/r/forge", track: "/w/feat-x", tab: "plan", card: run.card, label: "Stop" };
  const send = (fields) => app(rq({ method: "POST", path: "/stop", form: new URLSearchParams(fields) }));
  const confirm = await send(fields);
  assert.match(confirm.body, /&lt;Stop me&gt;/);
  assert.match(confirm.body, /name="track" value="\/w\/feat-x"/);
  assert.match(confirm.body, /name="tab" value="plan"/);
  assert.doesNotMatch(confirm.body, /name="code"/);
  assert.ok(!f.calls.some((c) => c.cmd === "muster"));
  const token = confirm.body.match(/name="confirmed" value="([^"]+)"/)[1];
  assert.equal((await send({ ...fields, confirmed: token })).headers.location, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan");
  assert.deepEqual(f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), [["stop", run.card]]);
});

test("Home displays a failed Stop as escaped text and a confirmed Stop without a worktree", async () => {
  const f = fakeCore(); seed(f);
  const { runs } = f.store.get("forge.muster.").files;
  const run = { card: "c_stop", kind: "sandboxed", repo: "o/forge", clone: "/r/forge", branch: "feat/stop",
    runState: "working", actor: "human", stop: { phase: "failed", error: "<pane>" },
    why: "Stopping failed — <pane>", text: "Stopping failed — <pane>", title: "The Stop run" };
  runs.push(run);
  const app = mk(f);
  let { body } = await app(rq());
  assert.match(body, /Stopping failed — &lt;pane&gt;/);
  assert.match(body, /Retry stop/);
  for (const phase of ["requested", "stopping"]) {
    Object.assign(run, { actor: "engine", stop: { phase }, text: "Stop requested — Waiting for the current operation to settle" });
    ({ body } = await app(rq()));
    assert.match(body, /Stop requested — Waiting for the current operation to settle/);
    assert.doesNotMatch(body, /action="\/stop"/);
  }
  Object.assign(run, { runState: "stopped", actor: null, stop: { phase: "stopped" }, why: "Stopped — Sessions closed · Questions ended · Worktree retained" });
  ({ body } = await app(rq()));
  assert.match(body, /Stopped — Sessions closed/);
  assert.doesNotMatch(body, /Retry stop/);
  const archive = await app(rq({ method: "POST", path: "/archive", form: new URLSearchParams({ card: run.card }) }));
  assert.match(archive.body, /Archive this run\?/);
});

test("unavailable Full access run stays visible and refuses stale local actions, then archives explicitly", async () => {
  const f = fakeCore({}, (cmd, args) => cmd === "muster" && args[0] === "archive" ? { code: 0 } : {});
  const { run } = seed(f);
  Object.assign(run, { kind: "full-access", runState: "unavailable", worktreePresence: "unavailable", worktreeOwn: false,
    worktree: "/w/feat-x", branch: "feat/x", text: "Worktree unavailable — run retained. Restore the folder or mount <here>.", reply: true, approve: { id: "token", text: "tool" } });
  const app = mk(f);
  const get = (path = "/", query = "") => app(rq({ path, query: new URLSearchParams(query) }));
  const submit = (path, form) => app(rq({ method: "POST", path, form: new URLSearchParams(form) }));
  const home = (await get()).body;
  assert.equal((home.match(/Worktree unavailable/g) ?? []).length, 1);
  assert.match(home, /&lt;here&gt;/);
  assert.doesNotMatch(home, /action="\/(reply|approve)"|Merge &lt;b&gt;/);
  const track = (await get("/track", "repo=/r/forge&path=/w/feat-x")).body;
  assert.match(track, /Worktree unavailable/);
  assert.doesNotMatch(track, /action="\/(pause|next|reply|approve)"/);
  await submit("/reply", { card: run.card, text: "go" });
  await submit("/approve", { card: run.card, expect: "token", act: "allow" });
  await submit("/answer", { id: "rq1", pick: "Merge" });
  await submit("/pause", { repo: "/r/forge", track: "/w/feat-x", branch: "feat/x" });
  assert.deepEqual(f.calls.filter((c) => c.cmd === "muster"), []);
  assert.deepEqual(f.opened, []);
  const confirmation = await submit("/archive", { card: run.card });
  assert.match(confirmation.body, /ends this run and its local questions permanently/);
  const token = confirmation.body.match(/name="confirmed" value="([^"]+)"/)?.[1];
  assert.ok(token);
  await submit("/archive", { card: run.card, confirmed: token });
  assert.deepEqual(f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), [["archive", run.card]]);
});

test("an engine refresh stops stale actions on a folder that now holds a replacement", async () => {
  const f = fakeCore({ relays: () => [{ id: "ab12cd34", cwd: "/w/feat-x", kind: "codex", state: "ready" }] });
  const { run } = seed(f);
  Object.assign(run, { kind: "full-access", runState: "waiting", worktreePresence: "available", worktreeOwn: true,
    worktree: "/w/feat-x", branch: "feat/x", reply: true, approve: { id: "token", text: "tool" } });
  const doc = "docs/decisions/x.md", full = `/w/feat-x/${doc}`, repo = "/r/forge", track = "/w/feat-x";
  f.core.repos[0].data.docs[track].design = doc;
  f.files.set(full, "original");
  let reads = 0;
  f.core.loadMuster = async () => {
    reads++;
    Object.assign(run, { worktreePresence: "unavailable", worktreeOwn: false, runState: "unavailable", text: "Worktree unavailable — run retained." });
    return true;
  };
  const app = mk(f);
  for (const [path, form] of [
    ["/reply", { card: run.card, text: "keep working", expectAsk: "" }],
    ["/approve", { card: run.card, expect: "token", act: "allow" }],
    ["/answer", { id: "rq1", pick: "Merge", confirmed: "old" }],
    ["/doc", { repo, track, tab: "design", branch: "feat/x", file: doc, text: "edit", base: "original" }],
    ["/chat/send", { repo, track, tab: "chat", chat: "ab12cd34", text: "keep working" }],
    ["/start", { repo, title: "X", way: "full-access" }],
  ]) {
    run.worktreePresence = "available";
    run.worktreeOwn = true;
    run.runState = "waiting";
    const before = reads;
    await app(rq({ method: "POST", path, form: new URLSearchParams(form) }));
    assert.ok(reads > before, path);
  }
  assert.equal(f.files.get(full), "original");
  assert.deepEqual(f.opened, []);
  assert.deepEqual(f.calls.filter((c) => c.cmd === "muster" || c.args.includes("worktree")), []);
});

const TCHAT = { id: "s1", agent: "claude", lines: true, interrupt: true, state: "idle" };
const termSetup = ({ chat = TCHAT, relays = [], state = "waiting", lines = [] } = {}) => {
  const a = chatSetup({ relays, lines });
  a.f.store.get("forge.muster.").files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: state, actor: "human", why: "w", reply: true,
    state: "running", title: "Full access run", repo: "o/forge", clone: "/r/forge", worktree: "/w/feat-x", branch: "feat/x", base: "main", chat });
  return a;
};
const TEQ = (chat = "s1") => rq({ path: "/chat/events", query: new URLSearchParams(`repo=/r/forge&path=/w/feat-x&tab=chat&chat=${chat}`) });
const TPOST = (path, extra = {}) => rq({ method: "POST", path, form: new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "chat", chat: "s1", ...extra }), headers: { accept: "application/json" } });
const TRACK = (app) => app(rq({ path: "/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&tab=chat") }));
const mus = (f) => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args);

test("a terminal chat: the Chat tab, the stream of muster chat watch, and a wrong chat id", async () => {
  const a = termSetup({ lines: [said(1, "hi")] });
  await a.f.core.loadMuster(null, { changed() {} }, true);
  const b = (await TRACK(a.app)).body;
  assert.ok(b.includes("tab=chat") && b.includes('name="chat" value="s1"'));
  assert.equal((await a.app(TEQ("zz"))).status, 404);
  const c = await open(a.app, TEQ());
  await wait(30);
  assert.deepEqual([a.st.made[0].cmd, a.st.made[0].args], ["muster", ["chat", "watch", "f1", "--session=s1"]]);
  assert.deepEqual(dataOf(c.texts()).map((p) => p.id), ["u-1"]);
  c.close();
});

test("a terminal chat: a status piece reads the run's reply fresh, not as it was when the stream opened", async () => {
  const a = termSetup({ state: "asking" });
  const run = a.f.store.get("forge.muster.").files.runs.at(-1);
  run.reply = false;
  await a.f.core.loadMuster(null, { changed() {} }, true);
  const lines = [];
  a.f.A.stream = () => ({ onLine: (fn) => lines.push(fn), onEnd() {}, stop() {} });
  const c = await open(a.app, TEQ());
  const status = () => dataOf(c.texts()).filter((p) => p.id === "status").at(-1).html;
  lines[0](JSON.stringify({ kind: "state", state: "working", why: null }));
  assert.match(status(), /data-send-off="A message cannot be sent to this agent now\."/); // reply false keeps Send off
  run.reply = true;
  await a.f.core.loadMuster(null, { changed() {} }, true);
  await wait(120);
  lines[0](JSON.stringify({ kind: "state", state: "working", why: "again" }));
  await wait(120);
  assert.match(status(), /data-send-off=""/);
  c.close();
});

test("a terminal chat: send keeps newlines and names the session; stop interrupts it; end is refused", async () => {
  const a = termSetup();
  await a.f.core.loadMuster(null, { changed() {} }, true);
  assert.deepEqual(await (async () => { const r = await a.app(TPOST("/chat/send", { text: "one\ntwo" })); return JSON.parse(r.body); })(), { ok: true });
  assert.deepEqual((await a.app(TPOST("/chat/send", { text: " " }))).body, JSON.stringify({ ok: false, said: "Not sent: the message is empty" }));
  await a.app(TPOST("/chat/stop"));
  assert.deepEqual(mus(a.f), [["reply", "f1", "--text=one\ntwo", "--session=s1"], ["interrupt", "f1", "--session=s1"]]);
  const e = await a.app(TPOST("/chat/end"));
  assert.equal(e.status, 400);
  assert.ok(JSON.parse(e.body).said.includes("This agent runs in a terminal."));
  assert.equal(mus(a.f).length, 2);
  assert.ok(JSON.parse((await a.app(TPOST("/chat/send", { text: "x", chat: "old" }))).body).said.includes("changed"));
});

test("a terminal chat: the engine's chat state decides Send, so a nowait ask leaves it on (#740)", async () => {
  const body = async (state) => { const a = termSetup({ state: "asking", chat: { ...TCHAT, state } }); await a.f.core.loadMuster(null, { changed() {} }, true); return (await TRACK(a.app)).body; };
  assert.ok((await body("blocked")).includes('data-send-off="A dialog is open in the terminal. Answer it first."'));
  assert.ok((await body("idle")).includes('data-send-off=""')); // asking, but nothing waits in the terminal
  const a = termSetup({ chat: { ...TCHAT, reply: false } }); // the run takes a Reply (another session), this chat's session does not
  await a.f.core.loadMuster(null, { changed() {} }, true);
  assert.ok((await TRACK(a.app)).body.includes("A message cannot be sent to this agent now."));
  assert.deepEqual(JSON.parse((await a.app(TPOST("/chat/send", { text: "go" }))).body), { ok: false, said: "A reply cannot be sent to that run now." });
  const b = termSetup({ chat: { ...TCHAT, reply: true } }); // and the other way: another session's dialog does not stop this chat's Send
  b.f.store.get("forge.muster.").files.runs.at(-1).reply = false;
  await b.f.core.loadMuster(null, { changed() {} }, true);
  assert.deepEqual(JSON.parse((await b.app(TPOST("/chat/send", { text: "go" }))).body), { ok: true });
});

test("a terminal chat: a send that is still on its way is not sent again (#743)", async () => {
  const a = termSetup();
  await a.f.core.loadMuster(null, { changed() {} }, true);
  const [one, two] = (await Promise.all([a.app(TPOST("/chat/send", { text: "go" })), a.app(TPOST("/chat/send", { text: "go" }))])).map((r) => JSON.parse(r.body));
  assert.deepEqual([one, two], [{ ok: true }, { ok: false, said: "Not sent: the message before it is still being sent." }]);
  assert.deepEqual(mus(a.f), [["reply", "f1", "--text=go", "--session=s1"]]);
  assert.deepEqual(JSON.parse((await a.app(TPOST("/chat/send", { text: "go" }))).body), { ok: true }); // the first one ended
});

test("a terminal chat: a quiet run draws as working; no chat means no Chat tab; a relay wins", async () => {
  const q = termSetup({ state: "quiet", chat: { ...TCHAT, state: "working" } });
  await q.f.core.loadMuster(null, { changed() {} }, true);
  const c = await open(q.app, TEQ());
  assert.ok(c.r.stream);
  const n = termSetup({ chat: null });
  await n.f.core.loadMuster(null, { changed() {} }, true);
  assert.ok(!(await TRACK(n.app)).body.includes("tab=chat"));
  const both = termSetup({ relays: [RELAY] });
  await both.f.core.loadMuster(null, { changed() {} }, true);
  assert.equal((await both.app(TEQ())).status, 404);
  assert.ok((await both.app(rq({ ...EQ() }))).stream);
  const old = termSetup({ relays: [{ ...RELAY, state: "gone" }] });
  await old.f.core.loadMuster(null, { changed() {} }, true);
  const o = await open(old.app, TEQ());
  assert.ok(o.r.stream, "an ended relay does not hide the terminal chat");
  o.close();
  c.close();
});


test("agentOf uses track instead of the start folder when set", () => {
  const row = { item: { run: { worktree: "/w/a" } } };
  assert.equal(agentOf(row, {}, [{ address: "x", cwd: "/w/a", track: "/w/b" }]), null);
});

test("an idle relay stream closes when its owner moves", async () => {
  const relays = [{ ...RELAY }];
  const s = chatSetup({ relays });
  const e = await open(s.app);
  relays[0].track = "/w/else";
  await wait(1200);
  assert.deepEqual(e.out.at(-1), ['event: gone\ndata: {"changed":true}\n\n', true]);
  assert.equal(s.st.made[0].stopped, true);
  e.close();
});

test("an idle terminal stream closes when replaced by a relay", async () => {
  const relays = [];
  const s = termSetup({ relays });
  await s.f.core.loadMuster(null, { changed() {} }, true);
  const e = await open(s.app, TEQ());
  relays.push({ ...RELAY, id: "s1" });
  await wait(1200);
  assert.deepEqual(e.out.at(-1), ['event: gone\ndata: {"changed":true}\n\n', true]);
  assert.equal(s.st.made[0].stopped, true);
  e.close();
});


test("a moved relay emits no queued pieces", async () => {
  const relays = [{ ...RELAY }];
  const s = chatSetup({ relays, lines: [said(1, "private")] });
  const e = await open(s.app);
  relays[0].track = "/w/else";
  await wait(30);
  assert.deepEqual(e.out, [['event: gone\ndata: {"changed":true}\n\n', true]]);
  e.close();
});

test("an idle terminal stream discovers a replacement session without a page stream", async () => {
  const s = termSetup();
  await s.f.core.loadMuster(null, { changed() {} }, true);
  const data = structuredClone(s.f.store.get("forge.muster."));
  s.f.core.loadMuster = async () => { s.f.store.set("forge.muster.", structuredClone(data)); };
  const e = await open(s.app, TEQ());
  data.files.runs.find((r) => r.card === "f1").chat.id = "s2";
  await wait(6200);
  assert.deepEqual(e.out.at(-1), ['event: gone\ndata: {"changed":true}\n\n', true]);
  assert.equal(s.st.made[0].stopped, true);
  e.close();
});


test("relay watch ignores historical moves and closes immediately on a new ownership change", async () => {
  const { st, app } = chatSetup({ lines: [
    ev({ kind: "track", track: "/w/old", replay: true }),
    said(1, "original"),
    ev({ kind: "track", track: "/w/new" }),
    said(2, "private on new track"),
  ] });
  const c = await open(app);
  await wait(30);
  assert.equal(dataOf(c.texts()).length, 1);
  assert.ok(c.texts().includes("original") && !c.texts().includes("private"));
  assert.deepEqual(c.out.at(-1), ['event: gone\ndata: {"changed":true}\n\n', true]);
  assert.equal(st.made[0].stopped, true);
  c.close();
});
