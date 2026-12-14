import { test } from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { readFileSync } from "node:fs";
import { createApp, gate, serve, muxes } from "./server.js";
import { esc, link, post, matchQ, homePage } from "./page.js";
import { fakeCore, seed } from "./fake.js";
import { tracks, homeRow } from "../herdr/mods/forge/model.js";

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
  assert.ok(!r.body.includes("<script"));
  for (const s of ["Backlog shows every label", "Stuck run", "Web home", "Seven", 'action="/refresh"']) assert.ok(r.body.includes(s), s);
});

test("an empty loaded Home is all clear", async () => {
  const f = fakeCore(); f.core.loaded = true;
  const r = await mk(f)(rq());
  assert.ok(r.body.includes("All clear. Nothing is waiting on you."));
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
    assert.equal(s.servers.length, 1);
    assert.equal(s.servers[0].address().address, "127.0.0.1");
    const p = s.servers[0].address().port;
    assert.equal((await fetch(`http://127.0.0.1:${p}/nope`)).status, 404);
    assert.equal((await fetch(`http://127.0.0.1:${p}/x`, { method: "POST" })).status, 403);
    const ok = await fetch(`http://127.0.0.1:${p}/x`, { method: "POST", headers: { origin: `http://127.0.0.1:${p}` } });
    assert.equal(ok.status, 200);
    assert.equal(ok.headers.get("cache-control"), "no-store");
  } finally { await s.close(); }
});

test("serve: a tailnet port that needs a login from the allow list", portless, async () => {
  const s = await serve({ port: 0, allow: ["Me@Example.com"], origin: "https://m.example.ts.net:8802", app });
  try {
    assert.equal(s.servers.length, 2);
    for (const x of s.servers) assert.equal(x.address().address, "127.0.0.1");
    const p = s.servers[1].address().port;
    assert.equal((await fetch(`http://127.0.0.1:${p}/`)).status, 403);
    assert.equal((await fetch(`http://127.0.0.1:${p}/`, { headers: { "Tailscale-User-Login": "me@example.com" } })).status, 200);
  } finally { await s.close(); }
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
    assert.equal(nope.headers.get("content-security-policy"), "frame-ancestors 'self'"); // no other site frames Home
  } finally { await s.close(); }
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
  for (const path of ["/refresh", "/next", "/answer", "/reply", "/archive", "/pause"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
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
  assert.equal(tag(reply), undefined);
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
  assert.doesNotMatch(text, /answerArgv|replyArgv|archiveArgv|musterCmd|confirmOf|isMerge|createHash/);
  for (const re of [/core\.answer\(/, /core\.reply\(/, /core\.archive\(/]) assert.match(text, re);
});

test("web Home keeps no rule of its own for a row's step: actOf and POST /next map model.js rowAction", () => {
  const text = readFileSync(new URL("./server.js", import.meta.url), "utf8");
  assert.doesNotMatch(text, /nextStep\(|designStep\(/);
  assert.match(text, /rowAction\(/);
  assert.doesNotMatch(text, /ownsTree\(|--show-current|skill: "pause"|loadMuster\(/); // Pause and a row's step run in the loader core, with its checks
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
