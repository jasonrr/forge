import { test } from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import http from "node:http";
import { createECDH } from "node:crypto";
import { readFileSync } from "node:fs";
import { mkdir, mkdtemp, readFile, readdir, realpath, rm, stat, symlink, writeFile } from "node:fs/promises";
import { hostname, tmpdir } from "node:os";
import { join } from "node:path";
import { createApp, gate, serve, muxes, pickTerminal, linksOf, agentOf, otherOrigin, CSP, RELEASE_CSP } from "./server.js";
import { esc, link, post, reqOf, confirmPage } from "./page.js";
import { fakeCore, seed, fakeStream } from "./fake.js";
import { matchQ } from "./model.js";
import { MOCK_MAX } from "./load.js";
import { ID, MAX_PICTURE } from "./pictures.js";

const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const mk = (f, over = {}) => createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", ...over });
const homeOf = async (app, q = "repo=/r/forge") => JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams(q) }))).body);
const rowsOf = (d) => d.lanes.flatMap((l) => l.rows);
const JSON_HEAD = { headers: { accept: "application/json" } };
const until = async (what) => { for (let i = 0; i < 2000 && !what(); i++) await new Promise((r) => setTimeout(r, 1)); assert.ok(what(), "it did not begin: " + what); }; // bounded: a tap that is refused must fail the test, not hang it
const POSTJ = (path, form) => rq({ method: "POST", path, form: new URLSearchParams(form), ...JSON_HEAD });
const toastText = (r) => { const { toast } = JSON.parse(r.body); return toast ? toast.title + " " + toast.text : null; };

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

test("the data draws the lanes and gives a title's markup as plain text", async () => {
  const f = fakeCore(); seed(f);
  f.core.found = { assigned: [{ repository: { name: "forge", nameWithOwner: "o/forge" }, number: 8, title: "<script>alert(1)</script>", url: "https://github.com/o/forge/issues/8", labels: [], createdAt: "2026-12-01T00:00:00Z" }], paused: [], merged: [] };
  const titles = rowsOf(await homeOf(mk(f))).map((r) => r.title);
  for (const s of ["<script>alert(1)</script>", "Backlog shows every label", "Stuck run", "Web home", "Seven"]) assert.ok(titles.includes(s), s);
});

test("a Home row carries its link out and its label", async () => {
  const f = fakeCore(); seed(f);
  const row = rowsOf(await homeOf(mk(f))).find((r) => r.key === "backlog:#7");
  assert.deepEqual([row.url, row.urlLabel], ["https://github.com/o/forge/issues/7", "Open on GitHub"]);
});

test("a Home with no work has its lanes, empty, and says whether an agent can start", async () => {
  const f = fakeCore(); seed(f);
  Object.assign(f.store.get("forge.muster.").files, { runs: [], requests: [] });
  Object.assign(f.core.repos[0].data, { drafts: [], worktrees: [{ path: "/r/forge", branch: "main", main: true }], docs: {}, ages: {}, ahead: {} });
  const d = await homeOf(mk(f));
  assert.deepEqual(d.lanes.filter((l) => l.key !== "backlog").map((l) => [l.key, l.rows.length]), [["needs", 0], ["flight", 0], ["planned", 0], ["done", 0]]);
  assert.deepEqual([d.up, d.here.root], [true, "/r/forge"]); // the app draws "+ Start work" to /start?repo=… from these
  f.A.up = () => false;
  assert.equal((await homeOf(mk(f))).up, false);
});

test("a row that is work has its facts; an issue has none, and only a problem has a card", async () => {
  const f = fakeCore(); seed(f);
  const d = await homeOf(mk(f)), all = rowsOf(d), by = (key) => all.find((r) => r.key === key);
  assert.deepEqual(all.filter((r) => r.t).map((r) => r.title), ["Backlog shows every label", "Stuck run", "Web home", "X"]); // two run rows, the draft and the track
  assert.ok(all.every((r) => r.card === null));
  assert.equal(by("run::c1:/r/forge").t.status.group, "needs");
  assert.equal(by("t::/w/feat-x").href, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x");
  assert.deepEqual([by("backlog:#7").title, by("backlog:#7").t], ["Seven", null]);
});



test("Home's data gives a Full access row its Reply", async () => {
  const f = fakeCore(); seed(f);
  f.store.get("forge.muster.").files.requests = [];
  f.store.get("forge.muster.").files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", title: "Full", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main" });
  const row = rowsOf(await homeOf(mk(f))).find((r) => r.key.startsWith("run::f1"));
  assert.deepEqual(row.ask, { reply: { card: "f1", expectAsk: "", questions: [] } });
});

test("a failed refresh is said once", async () => {
  const f = fakeCore({ folders: async () => { throw new Error("<b>boom</b>"); } });
  const app = mk(f);
  await app(rq({ method: "POST", path: "/refresh" }));
  assert.ok((await homeOf(app, "")).toasts.some((t) => (t.title + t.text).includes("Refresh failed: <b>boom</b>")));
  assert.deepEqual((await homeOf(app, "")).toasts, []);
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

test("no multiplexer: Home's data says it is not up", async () => {
  const f = fakeCore({ up: () => false });
  assert.equal((await homeOf(mk(f), "")).up, false);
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
    const CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; manifest-src 'self'; connect-src 'self'; frame-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'"; // no other site frames Home, and only Home's own scripts and styles load
    assert.equal(nope.headers.get("content-security-policy"), CSP);
    assert.equal((await fetch(`http://127.0.0.1:${p}/`)).headers.get("content-security-policy"), CSP);
  } finally { await s.close(); }
});

// A Start work whose agent takes its time to open: it holds the act until go().
const slowStart = async (run = () => ({}), over = {}) => {
  let go, opening = false; const held = new Promise((r) => { go = r; });
  const f = fakeCore({ openAgent: async (o) => { opening = true; await held; return { folder: o.folder }; }, ...over },
    async (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : run(cmd, args))); seed(f);
  const app = mk(f), first = app(POSTJ("/start", "repo=/r/forge&from=scratch&title=Fix the thing&way=full-access&mode=auto&agent=claude"));
  await until(() => opening);
  return { f, app, first, go };
};

// #351: /refresh runs inside act, as the other POSTs that work on a checkout do: a tap during a start refreshes nothing and leaves core.force alone.
test("POST /refresh waits its turn behind a start", async () => {
  const { f, app, first, go } = await slowStart();
  const before = f.calls.length;
  await app(rq({ method: "POST", path: "/refresh", form: new URLSearchParams("repo=/r/forge") }));
  assert.equal(f.calls.length, before);
  assert.ok(!f.core.force);
  assert.ok((await homeOf(app, "")).toasts.some((t) => (t.title + t.text).includes("Another action is running.")));
  go(); await first;
});

// #368: a refused tap goes back to the page it came from, repo filter and all. #423: for Start that is its form, with what it sent.
test("a tap refused as busy keeps its repository", async () => {
  const { app, first, go } = await slowStart();
  const form = new URLSearchParams("repo=/r/forge&issue=8");
  for (const path of ["/refresh", "/next", "/answer", "/reply", "/approve", "/archive", "/activated", "/stop", "/focus", "/pause", "/remove-worktrees"]) assert.equal((await app(rq({ method: "POST", path, form }))).headers.location, "/?repo=%2Fr%2Fforge", path);
  assert.equal((await app(rq({ method: "POST", path: "/start", form }))).headers.location, "/start?repo=%2Fr%2Fforge&issue=8");
  go(); await first;
});

test("while a start runs, an answer runs at once with its own toast; a second answer to the same request is refused, and one to another request runs", async () => {
  let answered; const gate = new Promise((r) => { answered = r; });
  const { f, app, first, go } = await slowStart(async (cmd, args) => { if (cmd !== "muster") return {}; if (args[2] === "rq1") await gate; return { code: 0, stdout: "ok " + args[2] }; });
  const files = f.store.get("forge.muster.").files;
  files.requests.push({ ...files.requests[0], id: "rq2" });
  const answers = () => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args[2]);
  const one = app(POSTJ("/answer", "id=rq1&pick=Send back"));
  await until(() => answers().length);
  assert.match(toastText(await app(POSTJ("/answer", "id=rq1&pick=Send back"))), /This answer is still running\. Wait, then look again\./);
  assert.match(toastText(await app(POSTJ("/answer", "id=rq1&pick=Merge"))), /This answer is still running\./); // another choice of the same request too: the guard knows the request, not the choice
  assert.match(toastText(await app(POSTJ("/answer", "id=rq2&pick=Send back"))), /^Answered: Send back · ok rq2/);
  assert.deepEqual(answers(), ["rq1", "rq2"]);
  answered();
  assert.match(toastText(await one), /^Answered: Send back · ok rq1/);
  assert.match(toastText(await app(POSTJ("/answer", "id=rq1&pick=Send back"))), /^Answered/); // its place is free again
  go();
  assert.match(toastText(await first), /^Agent started in /);
});

test("each route that tells the engine something has its own words for a second tap, held by the id its form posts", async () => {
  const f = fakeCore(); seed(f);
  let go; const held = new Promise((r) => { go = r; });
  for (const name of ["reply", "approve", "archive", "stop", "activated"]) f.core[name] = async () => { await held; return { refused: "first" }; };
  f.A.look = () => held;
  const files = f.store.get("forge.muster.").files;
  Object.assign(files.runs[1], { kind: "sandboxed", canStop: true });
  files.problems = [{ backend: "files", card: "t_m:activation", kind: "needs_input", text: "Merged.", title: "Make it live", at: 0, run: "t_m" }];
  const app = mk(f), taps = [["/reply", "card=c1&expectAsk="], ["/approve", "card=c1"], ["/archive", "card=c2"], ["/stop", "card=c2"], ["/activated", "card=t_m:activation"], ["/focus", "key=t::/w/feat-x"]];
  const firsts = taps.map(([path, form]) => app(POSTJ(path, form))), seen = new Set();
  for (const [path, form] of taps) {
    const text = toastText(await app(POSTJ(path, form)));
    assert.match(text, /still being .* Wait, then look again\./, path);
    seen.add(text);
  }
  assert.equal(seen.size, taps.length);
  go();
  for (const r of await Promise.all(firsts)) assert.doesNotMatch(toastText(r), /still being/);
});
// A POST with the JSON header keeps its message to itself: two on their way at once never take each other's toast.

test("two JSON POSTs at once each get their own toast, and leave no line for the next page", async () => {
  const f = fakeCore(); seed(f);
  const app = mk(f);
  const [reply, retry] = await Promise.all([app(POSTJ("/reply", "card=c1&text=hi")), app(POSTJ("/retry", "card=no"))]);
  assert.match(toastText(reply), /The Reply form changed/);
  assert.match(toastText(retry), /That launch cannot be tried again now/);
  assert.deepEqual((await homeOf(app)).toasts, []);
});

test("a JSON POST that failed early keeps its message while another POST answers", async () => {
  let go; const held = new Promise((r) => { go = r; });
  const f = fakeCore({ folders: async () => { throw new Error("boom"); } }); seed(f);
  let waits = false;
  f.core.trackDetail = async () => { waits = true; await held; };
  const app = mk(f);
  const slow = app(POSTJ("/refresh", "repo=/r/forge&track=/w/feat-x&tab=design")); // its read fails at once, then it waits for the open tab's own read
  await until(() => waits);
  assert.match(toastText(await app(POSTJ("/retry", "card=no"))), /That launch cannot be tried again now/);
  go();
  const r = await slow;
  assert.equal(JSON.parse(r.body).ok, false);
  assert.match(toastText(r), /Refresh failed: boom/);
});

test("a POST without the JSON header leaves its line for the next page, also while a JSON POST answers", async () => {
  const f = fakeCore(); seed(f);
  const app = mk(f);
  assert.equal((await app(rq({ method: "POST", path: "/retry", form: new URLSearchParams("card=no&repo=/r/forge") }))).status, 303);
  assert.match(toastText(await app(POSTJ("/reply", "card=c1&text=hi"))), /The Reply form changed/);
  assert.match((await homeOf(app)).toasts.map((t) => t.text).join(), /That launch cannot be tried again now/);
});

test("a page that loaded itself again does not use up the one-time line", async () => {
  const f = fakeCore(); seed(f);
  const app = mk(f);
  await app(rq({ method: "POST", path: "/answer", form: new URLSearchParams("id=zz") }));
  assert.deepEqual((await homeOf(app, "auto=1")).toasts, []);
  assert.ok((await homeOf(app, "")).toasts.some((t) => t.text.includes("That request is gone") || t.title.includes("That request is gone")));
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
    const all = muxes(v, exec, {}), [mux, also] = all;
    assert.deepEqual(all.map((m) => m.name), [...(v === "relay" ? ["relay", "herdr-app"] : ["herdr-app", "relay"]), "rex", "tmux", "orca", "herdr"]);
    assert.ok(all.slice(2).every((m) => m.place === "terminal"));
    await assert.rejects(mux.open({ folder: "/w", argv: ["claude"], task: "" }));
    assert.equal(seen[0], opener);
    seen.length = 0;
    await also.look();
    assert.equal(seen.includes("muster"), opener !== "muster");
  }
  assert.throws(() => muxes("orca", exec, {}), /--multiplexer is herdr-app or relay/);
});

test("pickTerminal: muster's multiplexer setting names the terminal (herdr-core and relay: the Herdr app; no settings file: the Herdr app), and a read that gives none changes nothing", async () => {
  const named = async (exec) => { let got; await pickTerminal({ exec, setTerminal: (n) => { got = n; } }); return got; };
  const says = (v, exists = true) => async (cmd, args, { input }) => { assert.deepEqual([cmd, args, input], ["muster", ["settings"], "{}"]); return { code: 0, stdout: JSON.stringify({ values: { multiplexer: v }, exists }) }; };
  for (const v of ["rex", "tmux", "orca", "herdr"]) assert.equal(await named(says(v)), v, v);
  for (const v of ["herdr-core", "relay"]) assert.equal(await named(says(v)), "herdr-app", v);
  assert.equal(await named(says(undefined)), undefined);
  assert.equal(await named(says("herdr", false)), undefined); // no settings file: "herdr" is the engine's default, nobody chose it
  assert.equal(await named(async () => ({ code: 1, stdout: "" })), undefined); // a failed read
  assert.equal(await named(async () => { throw new Error("ENOENT"); }), undefined); // no muster: the Herdr app stays, the start value
  // serve() builds the real adapter, so its own call is held by its text: it comes before the app that answers the first request
  assert.match(readFileSync(new URL("./server.js", import.meta.url), "utf8"), /await pickTerminal\(A\);.*\n\s*app = createApp\(/);
});

test("linksOf: --link <name>=<http or https address>, any number of times", () => {
  assert.deepEqual(linksOf(["--port", "1", "--link", "mini=https://mini.ts.net:8802", "--link", "vps=http://10.0.0.2:8801/"]), [{ name: "mini", url: "https://mini.ts.net:8802" }, { name: "vps", url: "http://10.0.0.2:8801/" }]);
  assert.deepEqual(linksOf([]), []);
  for (const bad of [["--link"], ["--link", "my mini=https://x"], ["--link", "mini=https://x y"], ["--link", "mini"], ["--link", "=https://x"], ["--link", "mini=javascript:alert(1)"], ["--link", "mini=ftp://x"], ["--link", "mini=notaurl"], ["--link", "a=http://:"], ["--link", "a=http:///"], ["--link", "a=http://x:99999"], ["--link", "mini=https://u:p@x"], ["--link", "mini=https://u@x"]]) assert.throws(() => linksOf(bad), /--link is <name>=<http or https address>/);
});

test("Home's data links to the other Homes, as plain text, and has none with none", async () => {
  const f = fakeCore(); seed(f);
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mi<ni", url: "https://mini.ts.net:8802" }] });
  assert.deepEqual((await homeOf(app, "")).links, [{ name: "mi<ni", url: "https://mini.ts.net:8802" }]);
  assert.deepEqual((await homeOf(mk(f), "")).links, []);
});

// --- the Chat tab: the event stream and the forms' routes ---
const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
const chatSetup = ({ relays = [RELAY], lines = [], end = false, run = () => ({ code: 0, stdout: "", stderr: "" }), over = {} } = {}) => {
  const st = fakeStream(lines, { end });
  const f = fakeCore({ relays: () => relays, stream: st.make }, (cmd, args) => (cmd === "muster" ? run(cmd, args) : {})); seed(f);
  return { f, st, app: mk(f, over) };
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

test("the shell links a manifest and icons, and each file they name is served with its type", async () => {
  const app = mk(fakeCore()), get = (path) => app(rq({ path }));
  const shell = (await get("/")).body, manifest = await get("/manifest.webmanifest");
  assert.match(shell, /<link rel="manifest" href="\/manifest.webmanifest">/);
  assert.equal(manifest.headers["content-type"], "application/manifest+json");
  const linked = [...shell.matchAll(/<link rel="(?:icon|apple-touch-icon)"[^>]* href="([^"]+)"/g)].map((m) => ({ src: m[1] }));
  assert.equal(linked.length, 3);
  for (const { src, sizes } of [...linked, ...JSON.parse(manifest.body).icons]) {
    const r = await get(src);
    assert.equal(r.status, 200, src);
    assert.equal(r.headers["content-type"], src.endsWith(".svg") ? "image/svg+xml" : "image/png");
    if (sizes) assert.equal(`${r.body.readUInt32BE(16)}x${r.body.readUInt32BE(20)}`, sizes); // the PNG's own size
  }
});

test("installed Homes use their own service hostname, falling back to the local hostname", async () => {
  for (const name of ["studio.example.ts.net", "laptop.example.ts.net", ""]) {
    const app = mk(fakeCore(), { service: { name } });
    const { body } = await app(rq({ path: "/manifest.webmanifest" }));
    const machine = name || hostname();
    const manifest = JSON.parse(body);
    assert.equal(manifest.name, `${machine} · Forge`);
    assert.equal(manifest.short_name, machine.split(".")[0]);
  }
});

test("GET /favicon.ico answers 204, so a page load leaves no 404 in the browser's log", async () => {
  assert.equal((await mk(fakeCore())(rq({ path: "/favicon.ico" }))).status, 204);
});

test("GET /home.css and /chat.css answer the styles, and the app links both", async () => {
  const app = mk(fakeCore());
  const h = await app(rq({ path: "/home.css" })), c = await app(rq({ path: "/chat.css" }));
  for (const r of [h, c]) { assert.equal(r.status, 200); assert.equal(r.headers["content-type"], "text/css; charset=utf-8"); }
  assert.ok(h.body.startsWith(":root{") && h.body.includes("--s-4:16px"));
  assert.ok(c.body.includes("@scope (.chatbox, form:has(>.replybox))"));
  const b = (await app(rq())).body;
  for (const css of ["/home.css", "/chat.css"]) assert.ok(b.includes(`<link rel="stylesheet" href="${css}">`), css);
  for (const s of ["<style", ' style="']) assert.ok(!b.includes(s), s);
});

test("GET /chat/events streams one piece event for each piece, and starts the watch of the track's relay", async () => {
  const { st, app } = chatSetup({ lines: [said(1, "hi <b>"), ev({ kind: "state", state: "working", why: null })] });
  const c = await open(app);
  await wait(30);
  assert.deepEqual([st.made[0].cmd, st.made[0].args], ["muster", ["relay", "watch", "ab12cd34", "--track", "/w/feat-x"]]);
  const got = dataOf(c.texts());
  assert.deepEqual(got.map((p) => p.id), ["u-1", "status", "live"]);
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

const readyAt = (c) => { const t = c.texts(); return [t.split("event: ready\n").length - 1, dataOf(t.split("event: ready\n")[0]).map((p) => p.id)]; };

test("ready comes once, after the replay and before the pieces of the first new event of a relay", async () => {
  const { app } = chatSetup({ lines: [said(1, "old"), ev({ kind: "said", q: 2, text: "new", queued: false, at: Date.now() / 1000 + 60 }), ev({ kind: "said", q: 3, text: "newer", queued: false, at: Date.now() / 1000 + 61 })] });
  const c = await open(app);
  await wait(30);
  assert.deepEqual(readyAt(c), [1, ["u-1"]]);
  assert.equal(dataOf(c.texts()).filter((p) => p.said !== undefined).length, 3);
  c.close();
});

test("a relay with no new event is ready 1 s after its last line; a watch that printed nothing never is", async () => {
  const quiet = await open(chatSetup({ lines: [said(1, "old")] }).app), empty = await open(chatSetup().app);
  await wait(300);
  assert.equal(readyAt(quiet)[0], 0);
  await wait(1000);
  assert.deepEqual([readyAt(quiet), readyAt(empty)[0]], [[1, ["u-1"]], 0]);
  quiet.close(); empty.close();
});

test("a watch that ends says ready only when its agent is gone: else the browser connects again", async () => {
  const gone = await open(chatSetup({ relays: [{ ...RELAY, state: "gone" }], lines: [said(1, "x")], end: true }).app);
  const lost = await open(chatSetup({ lines: [said(1, "x")], end: true }).app);
  await wait(30);
  assert.deepEqual([readyAt(gone)[0], gone.out.at(-1)[0], readyAt(lost)[0]], [1, "event: gone\ndata: {}\n\n", 0]);
  const none = await open(chatSetup({ relays: [{ ...RELAY, state: "gone" }], lines: ["refused: plain text"], end: true }).app);
  await wait(30);
  assert.deepEqual([readyAt(none)[0], none.out.at(-1)[0]], [0, "event: gone\ndata: {}\n\n"]);
  gone.close(); lost.close(); none.close();
});

test("a replay that stalls before the relay's own count is not ready after 1 s", async () => {
  const c = await open(chatSetup({ relays: [{ ...RELAY, seq: 9 }], lines: [said(1, "old")] }).app);
  await wait(1300);
  assert.equal(readyAt(c)[0], 0);
  c.close();
});

const manual = async (a) => { // a watch that the test feeds line by line
  const feed = {};
  a.f.A.stream = () => ({ onLine: (fn) => { feed.line = fn; }, onEnd: (fn) => { feed.end = fn; }, stop() {} });
  return { feed, c: await open(a.app) };
};
const later = (e) => ev({ at: Date.now() / 1000 + 60, ...e });
const state = (s) => later({ kind: "state", state: s, why: null });

test("a restarted relay's history, sent as new events while it is starting, comes before ready", async () => {
  const { feed, c } = await manual(chatSetup());
  // an earlier starting…idle pair of an old replay, then the restart
  for (const s of ["starting", "idle"]) feed.line(ev({ kind: "state", state: s, why: null }));
  feed.line(state("starting"));
  feed.line(later({ kind: "said", q: 1, text: "old", queued: false }));
  await wait(1300);
  assert.equal(readyAt(c)[0], 0);
  feed.line(later({ kind: "said", q: 2, text: "old too", queued: false }));
  feed.line(state("idle"));
  await wait(150);
  const [n, before] = readyAt(c);
  assert.equal(n, 1);
  assert.ok(before.includes("u-1") && before.includes("u-2"), before.join());
  c.close();
});

test("a restart that fails while the relay is starting is never ready", async () => {
  const c = await open(chatSetup({ relays: [{ ...RELAY, state: "gone" }], lines: [state("starting"), later({ kind: "said", q: 1, text: "x", queued: false }), state("gone")], end: true }).app);
  await wait(30);
  assert.deepEqual([readyAt(c)[0], c.out.at(-1)[0]], [0, "event: gone\ndata: {}\n\n"]);
  c.close();
});

test("the quiet timer does not fire while the end of a watch is looked at", async () => {
  const a = chatSetup(), { feed, c } = await manual(a);
  feed.line(said(1, "x"));
  a.f.A.look = () => wait(1300);
  feed.end();
  await wait(1400);
  assert.equal(readyAt(c)[0], 0);
  c.close();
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

const refused = (text) => ({ ok: false, said: text, toast: { tone: "stop", title: "That did not run", text, sticky: true } }); // a chat post's JSON refusal
const CHAT = (path, body, over = {}) => rq({ method: "POST", path, form: new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "chat", chat: "ab12cd34", ...body }), ...over });
const LOCATION = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=chat";

test("the chat routes run the relay command for the relay the server finds, and go back to the Chat tab", async () => {
  const cases = [
    ["/chat/send", { text: "hello there" }, ["relay", "send", "ab12cd34", "--text=hello there", "--track", "/w/feat-x"]],
    ["/chat/stop", {}, ["relay", "cancel", "ab12cd34", "--track", "/w/feat-x"]],
    ["/chat/force", { q: "741-3" }, ["relay", "force", "ab12cd34", "--q", "741-3", "--track", "/w/feat-x"]],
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
  const bad = [["/chat/force", { q: "1" }], ["/chat/unqueue", { q: "1" }], ["/chat/unqueue", { q: "x" }], ["/chat/unqueue", { q: "-1" }], ["/chat/answer", { request: "1;rm", answer: "allow" }], ["/chat/answer", { request: "1-2", answer: "maybe" }], ["/chat/answer", { request: "1-2", answer: "choice" }], ["/chat/answer", { request: "1-2", answer: "choice", choice: "-1" }], ["/chat/answer", { request: "1-2", answer: "choice", choice: "1;x" }]];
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
  for (const [path, body] of [["/chat/send", { text: "hi" }], ["/chat/stop", {}], ["/chat/force", { q: "1-1" }], ["/chat/unqueue", { q: "1" }], ["/chat/answer", { request: "1-1", answer: "allow" }], ["/chat/restart", {}], ["/chat/end", {}], ["/chat/end", { confirmed: "1" }]]) {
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

const GET_TRACK = () => rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&tab=chat") });

test("a command that fails puts its first line in the one-time line; a track with no relay runs nothing", async () => {
  const { app } = chatSetup({ run: () => ({ code: 1, stdout: "That request has ended.\nSecond line of the error", stderr: "" }) });
  assert.equal((await app(CHAT("/chat/answer", { request: "1-1", answer: "allow" }))).status, 303);
  const page = (await app(GET_TRACK())).body;
  assert.ok(page.includes("That request has ended.") && !page.includes("Second line of the error"));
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
  const data = await app(CHAT("/chat/end", {}, json));
  assert.deepEqual([data.status, data.headers["content-type"], JSON.parse(data.body)], [200, "application/json", { ok: false, confirm: { text: "End this session? The agent stops and its chat is closed.", action: "/chat/end",
    fields: { repo: "/r/forge", track: "/w/feat-x", tab: "chat", chat: "ab12cd34", confirmed: "1" }, label: "End session" } }]);
  assert.equal(f.calls.filter((c) => c.cmd === "muster").length, 0);
  const ended = chatSetup();
  assert.deepEqual(JSON.parse((await ended.app(CHAT("/chat/end", JSON.parse(data.body).confirm.fields, json))).body), { ok: true });
  assert.deepEqual(ended.f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), [["relay", "end", "ab12cd34", "--track", "/w/feat-x"]]);
  const ok = await app(CHAT("/chat/send", { text: "hi" }, json));
  assert.equal(ok.status, 200);
  assert.deepEqual(JSON.parse(ok.body), { ok: true });
  const empty = await app(CHAT("/chat/send", { text: "" }, json));
  assert.deepEqual(JSON.parse(empty.body), refused("Not sent: the message is empty"));
  const failing = chatSetup({ run: () => ({ code: 1, stdout: "No.", stderr: "" }) });
  assert.deepEqual(JSON.parse((await failing.app(CHAT("/chat/stop", {}, json))).body), refused("No."));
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
    assert.equal(r.headers.get("content-security-policy"), "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; manifest-src 'self'; connect-src 'self'; frame-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'");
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

test("GET /api/start has one agent kind picked", async () => {
  const f = fakeCore(); seed(f);
  const d = JSON.parse((await mk(f)(rq({ path: "/api/start", query: new URLSearchParams("repo=/r/forge") }))).body);
  assert.deepEqual(d.places.map((p) => p.kinds.filter((k) => k.on).length), [1, 1, 1]);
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


test("a cleanup request carries its locations and explains the next step", () => {
  const q = { kind: "cleanup", id: "k", questions: [{ text: "cannot preserve: bad", hints: [] }], choices: [["Keep it"]], worktree: "/<folder>", workspace: "<space>" };
  const k = reqOf(q).cleanup;
  assert.deepEqual([k.worktree, k.workspace], ["/<folder>", "<space>"]);
  assert.match(k.guidance, /Resolve the preservation problem above in this folder, then retry cleanup\./);
  assert.match(reqOf({ ...q, questions: [{ text: "dirty" }], worktree: null, workspace: null }).cleanup.guidance, /Commit and push work you want to keep, then retry cleanup\./);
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
  const stop = JSON.parse((await app(rq({ path: "/api/track", query }))).body).rail.acts.find((a) => a.post === "/stop");
  assert.ok(stop?.nokey);
  const fields = { repo: "/r/forge", track: "/w/feat-x", tab: "plan", card: run.card, label: "Stop" };
  const send = (fields) => app(rq({ method: "POST", path: "/stop", form: new URLSearchParams(fields) }));
  const confirm = await send(fields);
  assert.match(confirm.body, /&lt;Stop me&gt;/);
  assert.match(confirm.body, /name="track" value="\/w\/feat-x"/);
  assert.match(confirm.body, /name="tab" value="plan"/);
  assert.doesNotMatch(confirm.body, /name="code"/);
  const writes = () => f.calls.filter((c) => c.cmd === "muster" && c.args.slice(0, 2).join(" ") !== "assistant info").map((c) => c.args);
  assert.deepEqual(writes(), []);
  const token = confirm.body.match(/name="confirmed" value="([^"]+)"/)[1];
  assert.equal((await send({ ...fields, confirmed: token })).headers.location, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan");
  assert.deepEqual(writes(), [["stop", run.card]]);
});

test("Home displays a failed Stop as escaped text and a confirmed Stop without a worktree", async () => {
  const f = fakeCore(); seed(f);
  const { runs } = f.store.get("forge.muster.").files;
  const run = { card: "c_stop", kind: "sandboxed", repo: "o/forge", clone: "/r/forge", branch: "feat/stop",
    runState: "working", actor: "human", stop: { phase: "failed", error: "<pane>" },
    why: "Stopping failed — <pane>", text: "Stopping failed — <pane>", title: "The Stop run" };
  runs.push(run);
  const app = mk(f);
  const stop = async () => rowsOf(await homeOf(app, "")).find((r) => r.key.includes("c_stop"));
  let row = await stop();
  assert.equal(row.t.line, "Stopping failed — <pane>");
  assert.deepEqual(row.acts.map((a) => a.label), ["Retry stop"]);
  for (const phase of ["requested", "stopping"]) {
    Object.assign(run, { actor: "engine", stop: { phase }, text: "Stop requested — Waiting for the current operation to settle" });
    row = await stop();
    assert.equal(row.t.line, "Stop requested — Waiting for the current operation to settle");
    assert.ok(!row.acts.some((a) => a.post === "/stop"));
  }
  Object.assign(run, { runState: "stopped", actor: null, stop: { phase: "stopped" }, why: "Stopped — Sessions closed · Questions ended · Worktree retained", text: "Stopped — Sessions closed · Questions ended · Worktree retained" });
  row = await stop();
  assert.match(row.t.line, /Stopped — Sessions closed/);
  assert.ok(!row.acts.some((a) => a.label === "Retry stop"));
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
  const homeD = await homeOf(app, ""), unavailable = rowsOf(homeD).find((r) => r.key === "run::c1:/r/forge");
  assert.equal(rowsOf(homeD).filter((r) => r.t?.line.includes("Worktree unavailable")).length, 1);
  assert.ok(unavailable.t.line.includes("mount <here>."));
  assert.equal(unavailable.ask, null); // no reply form, no approve button and no request to merge
  assert.ok(!rowsOf(homeD).some((r) => r.ask));
  const track = JSON.parse((await get("/api/track", "repo=/r/forge&path=/w/feat-x")).body);
  assert.match(JSON.stringify(track), /Worktree unavailable/);
  assert.deepEqual(track.rail.acts.map((a) => a.post).filter((p) => ["/pause", "/next", "/reply", "/approve"].includes(p)), []);
  await submit("/reply", { card: run.card, text: "go" });
  await submit("/approve", { card: run.card, expect: "token", act: "allow" });
  await submit("/answer", { id: "rq1", pick: "Merge" });
  await submit("/pause", { repo: "/r/forge", track: "/w/feat-x", branch: "feat/x" });
  assert.deepEqual(f.calls.filter((c) => c.cmd === "muster"), []);
  assert.deepEqual(f.opened, []);
  assert.ok(!unavailable.acts.some((a) => a.post === "/archive"));
  f.store.get("forge.muster.").files.requests = [];
  const confirmation = await submit("/archive", { card: run.card });
  assert.match(confirmation.body, /folder stays/);
  const token = confirmation.body.match(/name="confirmed" value="([^"]+)"/)?.[1];
  assert.ok(token);
  const result = await app(rq({ method: "POST", path: "/archive", headers: { accept: "application/json" }, form: new URLSearchParams({ card: run.card, confirmed: token }) }));
  assert.match(JSON.parse(result.body).toast.title, /Run archived.*folder/);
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
const termSetup = ({ chat = TCHAT, relays = [], state = "waiting", lines = [], over = {} } = {}) => {
  const a = chatSetup({ relays, lines, over });
  a.f.store.get("forge.muster.").files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: state, actor: "human", why: "w", reply: true,
    state: "running", title: "Full access run", repo: "o/forge", clone: "/r/forge", worktree: "/w/feat-x", branch: "feat/x", base: "main", chat });
  return a;
};
const TEQ = (chat = "s1") => rq({ path: "/chat/events", query: new URLSearchParams(`repo=/r/forge&path=/w/feat-x&tab=chat&chat=${chat}`) });
const TPOST = (path, extra = {}) => rq({ method: "POST", path, form: new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "chat", chat: "s1", ...extra }), headers: { accept: "application/json" } });
const TRACK = (app) => app(rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&tab=chat") }));
const mus = (f) => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args);

test("a terminal chat: the Chat tab, the stream of muster chat watch, and a wrong chat id", async () => {
  const a = termSetup({ lines: [said(1, "hi")] });
  await a.f.core.loadMuster(null, { changed() {} }, true);
  const b = JSON.parse((await TRACK(a.app)).body);
  assert.ok(b.tabs.find((t) => t.on).key === "chat" && b.chat.id === "s1" && b.chat.html.includes('name="chat" value="s1"'));
  assert.equal((await a.app(TEQ("zz"))).status, 404);
  const c = await open(a.app, TEQ());
  await wait(30);
  assert.deepEqual([a.st.made[0].cmd, a.st.made[0].args], ["muster", ["chat", "watch", "f1", "--session=s1"]]);
  assert.deepEqual(dataOf(c.texts()).map((p) => p.id), ["u-1"]);
  c.close();
});

test("a terminal chat is ready once, after the pieces of its first state", async () => {
  const a = termSetup({ lines: [ev({ kind: "said", q: 1, text: "a", queued: false, at: Date.now() / 1000 + 60 }), ev({ kind: "state", state: "idle", why: null })] });
  await a.f.core.loadMuster(null, { changed() {} }, true);
  const c = await open(a.app, TEQ());
  await wait(30);
  const [n, before] = readyAt(c);
  assert.equal(n, 1);
  assert.ok(before.includes("u-1") && before.includes("status"), before.join());
  c.close();
});

test("a terminal watch that only says gone is never ready; one that printed real lines first is", async () => {
  const gone = ev({ kind: "state", state: "gone", why: null });
  const stream = async (lines) => {
    const a = termSetup({ lines, over: {} });
    await a.f.core.loadMuster(null, { changed() {} }, true);
    const c = await open(a.app, TEQ());
    await wait(1300);
    c.close();
    return readyAt(c)[0];
  };
  assert.deepEqual([await stream([gone]), await stream([said(1, "a"), gone])], [0, 1]);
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
  assert.deepEqual(JSON.parse((await a.app(TPOST("/chat/send", { text: " " }))).body), refused("Not sent: the message is empty"));
  await a.app(TPOST("/chat/stop"));
  assert.deepEqual(mus(a.f), [["reply", "f1", "--text=one\ntwo", "--session=s1"], ["interrupt", "f1", "--session=s1"]]);
  const force = await a.app(TPOST("/chat/force", { q: "1-1" }));
  assert.equal(force.status, 400);
  assert.ok(JSON.parse(force.body).said.includes("This agent runs in a terminal."));
  const e = await a.app(TPOST("/chat/end"));
  assert.equal(e.status, 400);
  assert.ok(JSON.parse(e.body).said.includes("This agent runs in a terminal."));
  assert.equal(mus(a.f).length, 2);
  assert.ok(JSON.parse((await a.app(TPOST("/chat/send", { text: "x", chat: "old" }))).body).said.includes("changed"));
});

test("a terminal chat: the engine's chat state decides Send, so a nowait ask leaves it on (#740)", async () => {
  const body = async (state) => { const a = termSetup({ state: "asking", chat: { ...TCHAT, state } }); await a.f.core.loadMuster(null, { changed() {} }, true); return JSON.parse((await TRACK(a.app)).body).chat.html; };
  assert.ok((await body("blocked")).includes('data-send-off="A dialog is open in the terminal. Answer it first."'));
  assert.ok((await body("idle")).includes('data-send-off=""')); // asking, but nothing waits in the terminal
  const a = termSetup({ chat: { ...TCHAT, reply: false } }); // the run takes a Reply (another session), this chat's session does not
  await a.f.core.loadMuster(null, { changed() {} }, true);
  assert.ok(JSON.parse((await TRACK(a.app)).body).chat.html.includes("A message cannot be sent to this agent now."));
  assert.deepEqual(JSON.parse((await a.app(TPOST("/chat/send", { text: "go" }))).body), refused("A reply cannot be sent to that run now."));
  const b = termSetup({ chat: { ...TCHAT, reply: true } }); // and the other way: another session's dialog does not stop this chat's Send
  b.f.store.get("forge.muster.").files.runs.at(-1).reply = false;
  await b.f.core.loadMuster(null, { changed() {} }, true);
  assert.deepEqual(JSON.parse((await b.app(TPOST("/chat/send", { text: "go" }))).body), { ok: true });
});

test("a terminal chat: a send that is still on its way is not sent again (#743)", async () => {
  const a = termSetup();
  await a.f.core.loadMuster(null, { changed() {} }, true);
  const [one, two] = (await Promise.all([a.app(TPOST("/chat/send", { text: "go" })), a.app(TPOST("/chat/send", { text: "go" }))])).map((r) => JSON.parse(r.body));
  assert.deepEqual([one, two], [{ ok: true }, refused("Not sent: the message before it is still being sent.")]);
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

// Each poll awaits the relay and engine reads before scheduling the next one.
const poll = async (t, seconds) => {
  for (let i = 0; i < seconds; i++) {
    t.mock.timers.tick(1000);
    await new Promise(setImmediate);
  }
};

test("an idle relay stream closes when its owner moves", async (t) => {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"], now: Date.now() });
  const relays = [{ ...RELAY }];
  const s = chatSetup({ relays });
  const e = await open(s.app);
  relays[0].track = "/w/else";
  await poll(t, 1);
  assert.deepEqual(e.out.at(-1), ['event: gone\ndata: {"changed":true}\n\n', true]);
  assert.equal(s.st.made[0].stopped, true);
  e.close();
});

test("an idle terminal stream closes when replaced by a relay", async (t) => {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"], now: Date.now() });
  const relays = [];
  const s = termSetup({ relays });
  await s.f.core.loadMuster(null, { changed() {} }, true);
  const e = await open(s.app, TEQ());
  relays.push({ ...RELAY, id: "s1" });
  await poll(t, 1);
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

test("an idle terminal stream discovers a replacement session without a page stream", async (t) => {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"], now: Date.now() });
  const s = termSetup();
  await s.f.core.loadMuster(null, { changed() {} }, true);
  const data = structuredClone(s.f.store.get("forge.muster."));
  s.f.core.loadMuster = async () => { s.f.store.set("forge.muster.", structuredClone(data)); };
  const e = await open(s.app, TEQ());
  data.files.runs.find((r) => r.card === "f1").chat.id = "s2";
  await poll(t, 6);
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

const PNG = Buffer.from("\x89PNG\r\n\x1a\nrest", "latin1");
const picturesIn = async (t) => {
  const dir = await realpath(await mkdtemp(join(tmpdir(), "forge-upload-")));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return { dir, pictures: async () => ({ dir }) };
};
const UPLOAD = (body, over = {}) => rq({ method: "POST", path: "/chat/upload", query: new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", chat: "ab12cd34", ...over }), body });
const jsonOf = async (answer) => { const r = await answer; assert.deepEqual([r.status, r.headers["content-type"]], [200, "application/json"]); return JSON.parse(r.body); };
const upload = async (app, body = PNG, over) => jsonOf(app(UPLOAD(body, over)));
const imagesOf = (text, ids) => { const form = new URLSearchParams({ repo: "/r/forge", track: "/w/feat-x", tab: "chat", chat: "ab12cd34", text }); ids.forEach((id) => form.append("image", id)); return form; };
const sendWith = (app, text, ids, chat = "ab12cd34") => { const form = imagesOf(text, ids); form.set("chat", chat); return jsonOf(app(rq({ method: "POST", path: "/chat/send", form, headers: { accept: "application/json" } }))); };

test("upload: a picture becomes a private file and its id comes back; another kind of file is refused", async (t) => {
  const { dir, pictures } = await picturesIn(t), { app } = chatSetup({ over: { pictures } });
  const r = await upload(app);
  assert.equal(r.ok, true);
  assert.match(r.id, ID);
  assert.deepEqual(await readFile(join(dir, r.id)), PNG);
  assert.equal((await stat(join(dir, r.id))).mode & 0o777, 0o600);
  for (const no of ["<svg xmlns='http://www.w3.org/2000/svg'/>", "just text", ""]) {
    assert.deepEqual(await upload(app, Buffer.from(no)), { ok: false, said: "Not a PNG, JPEG, GIF or WebP picture (SVG is not accepted)." });
  }
  assert.deepEqual(await readdir(dir), [r.id]);
});

test("upload: with no such chat nothing is written; a folder Home cannot use says why", async (t) => {
  const { dir, pictures } = await picturesIn(t), { app } = chatSetup({ over: { pictures } });
  for (const over of [{ chat: "old00000" }, { chat: "" }, { track: "/w/else" }]) assert.deepEqual(await upload(app, PNG, over), { ok: false, said: "That chat is gone." });
  assert.deepEqual(await upload(chatSetup({ relays: [], over: { pictures } }).app), { ok: false, said: "That chat is gone." });
  assert.deepEqual(await readdir(dir), []);
  const off = chatSetup({ over: { pictures: async () => ({ off: "Pictures are off: test" }) } });
  assert.deepEqual(await upload(off.app), { ok: false, said: "Pictures are off: test" });
  assert.equal((await sendWith(off.app, "hi", ["x"])).said, "Pictures are off: test");
  assert.deepEqual(mus(off.f), []);
  const lost = chatSetup({ over: { pictures: async () => ({ dir: join(dir, "no-such-folder") }) } });
  const r = await upload(lost.app);
  assert.equal(r.ok, false);
  assert.match(r.said, /^The picture was not saved: /);
});

test("upload over HTTP: the bytes arrive as they are, over the limit is 413, a wrong origin writes nothing", portless, async (t) => {
  const { dir, pictures } = await picturesIn(t), { app } = chatSetup({ over: { pictures } });
  const s = await serve({ port: 0, allow: [], origin: "", app });
  try {
    const at = `http://127.0.0.1:${s.servers[0].address().port}`;
    const send = (body, origin = at) => fetch(`${at}/chat/upload?${UPLOAD().query}`, { method: "POST", headers: { origin, "content-type": "application/octet-stream" }, body });
    const sized = (n) => { const b = Buffer.alloc(n, 0xff); PNG.copy(b); return b; };
    assert.equal((await send(PNG, "http://evil.example")).status, 403);
    assert.equal((await send(sized(MAX_PICTURE + 1))).status, 413);
    assert.deepEqual(await readdir(dir), []);
    const full = sized(MAX_PICTURE), r = await (await send(full)).json();
    assert.equal(r.ok, true);
    assert.ok(full.equals(await readFile(join(dir, r.id))));
  } finally { await s.close(); }
});

test("send with pictures: the engine gets their paths, with or without a text", async (t) => {
  const { dir, pictures } = await picturesIn(t), { f, app } = chatSetup({ over: { pictures } });
  const [a, b] = [(await upload(app)).id, (await upload(app)).id], flags = [a, b].map((id) => `--image=${join(dir, id)}`);
  assert.deepEqual(await sendWith(app, "look", [a, b]), { ok: true });
  assert.deepEqual(await sendWith(app, "", [a, b]), { ok: true });
  assert.deepEqual(mus(f), [["relay", "send", "ab12cd34", "--text=look", ...flags, "--track", "/w/feat-x"], ["relay", "send", "ab12cd34", "--text=", ...flags, "--track", "/w/feat-x"]]);
  const term = termSetup({ over: { pictures } });
  await term.f.core.loadMuster(null, { changed() {} }, true);
  const other = (await upload(term.app, PNG, { chat: "s1" })).id, flag = "--image=" + join(dir, other);
  assert.deepEqual(await sendWith(term.app, "look", [other], "s1"), { ok: true });
  assert.deepEqual(await sendWith(term.app, "", [other], "s1"), { ok: true });
  assert.deepEqual(mus(term.f), [["reply", "f1", "--text=look", "--session=s1", flag], ["reply", "f1", "--text=", "--session=s1", flag]]);
});

test("send with pictures: a bad id, a picture that is gone and a fifth one send nothing", async (t) => {
  const { pictures } = await picturesIn(t), relay = chatSetup({ over: { pictures } }), term = termSetup({ over: { pictures } });
  await term.f.core.loadMuster(null, { changed() {} }, true);
  const missing = "00000000-0000-0000-0000-000000000000.png";
  for (const [{ f, app }, chat] of [[relay, "ab12cd34"], [term, "s1"]]) {
    const good = (await upload(app, PNG, { chat })).id;
    for (const id of ["../x.png", missing, ""]) assert.deepEqual(await sendWith(app, "hi", [good, id], chat), refused("File 2 is missing. Remove it and add it again."));
    assert.deepEqual(await sendWith(app, "hi", Array(5).fill(good), chat), refused("At most 4 files in one message."));
    assert.deepEqual(mus(f), []);
  }
});

// A chat whose worktree, upload folder and relay pictures folder are real folders; each holds one picture. `outside.png` lies beside them.
const imageSetup = async (t, { record = (kept) => ({ pictures: kept }), relay = true, term = false } = {}) => {
  const { dir: top } = await picturesIn(t), tree = join(top, "a", "tree"), uploads = join(top, "uploads"), kept = join(top, "pictures-ab12cd34");
  for (const d of [join(tree, "shots"), uploads, kept]) await mkdir(d, { recursive: true });
  for (const p of [join(tree, "shots", "in.png"), join(uploads, "up.png"), join(kept, "kept.png"), join(top, "outside.png")]) await writeFile(p, PNG);
  let looks = 0;
  const setup = term ? termSetup : chatSetup;
  const { f, app } = setup({ relays: relay ? [{ ...RELAY, cwd: tree, ...record(kept) }] : [], over: { pictures: async () => ({ dir: uploads }) } });
  f.A.look = async () => { looks++; };
  const d = f.core.repos[0].data;
  d.worktrees[1].path = tree;
  for (const k of ["docs", "ages", "ahead"]) d[k] = { [tree]: d[k]["/w/feat-x"] };
  if (term) f.store.get("forge.muster.").files.runs.at(-1).worktree = tree;
  const query = (file, over = {}) => new URLSearchParams({ repo: "/r/forge", path: tree, chat: "ab12cd34", ...(file === undefined ? {} : { f: file }), ...over });
  const get = (file, over, headers = {}) => app(rq({ path: "/chat/image", query: query(file, over), headers }));
  return { top, tree, uploads, kept, f, app, query, get, looks: () => looks };
};
const IMAGE_HEAD = { "content-type": "image/png", "x-content-type-options": "nosniff", "content-disposition": "inline", "cross-origin-resource-policy": "same-origin" };
const isPicture = (r, why) => { assert.equal(r.status, 200, why); assert.deepEqual(r.headers, IMAGE_HEAD); assert.ok(PNG.equals(r.body)); };
const notHere = (r, why) => assert.deepEqual(r, { status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Not here." }, why);

test("GET /chat/image: a picture of the worktree, of Home's upload folder and of the relay's own folder, with no command", async (t) => {
  const s = await imageSetup(t);
  for (const file of ["shots/in.png", join(s.tree, "shots", "in.png"), join(s.uploads, "up.png"), join(s.kept, "kept.png")]) isPicture(await s.get(file), file);
  isPicture(await s.get("shots/in.png", {}, { "sec-fetch-site": "same-origin" }));
  assert.equal(s.looks(), 0);
  assert.deepEqual(s.f.calls, []);
});

test("GET /chat/image: anything that is not a picture of this chat is the same 404", async (t) => {
  const s = await imageSetup(t);
  await symlink(join(s.top, "outside.png"), join(s.tree, "link.png"));
  await writeFile(join(s.tree, "x.svg"), "<svg xmlns='http://www.w3.org/2000/svg'/>");
  await writeFile(join(s.tree, "text.png"), "just text");
  for (const file of ["/etc/hosts", "../../outside.png", join(s.top, "outside.png"), "link.png", "x.svg", "text.png", "gone.png", "", undefined]) notHere(await s.get(file), String(file));
  for (const over of [{ chat: "old00000" }, { chat: "" }, { path: "/w/else" }, { path: s.top }]) notHere(await s.get(join(s.tree, "shots", "in.png"), over), JSON.stringify(over));
  for (const site of ["cross-site", "same-site", "none"]) notHere(await s.get("shots/in.png", {}, { "sec-fetch-site": site }), site);
});

test("GET /chat/image: the relay's folder counts only under the name the engine gives it", async (t) => {
  for (const record of [() => ({}), (kept) => ({ pictures: join(kept, "..") }), (kept) => ({ id: "other000", pictures: kept }), () => ({ pictures: 7 })]) {
    const s = await imageSetup(t, { record }), chat = record(s.kept).id ?? "ab12cd34";
    notHere(await s.get(join(s.kept, "kept.png"), { chat }));
    isPicture(await s.get("shots/in.png", { chat }));
  }
});

test("GET /chat/image: a terminal chat has the worktree and the upload folder; a track with no chat has nothing", async (t) => {
  const s = await imageSetup(t, { term: true, relay: false });
  for (const file of ["shots/in.png", join(s.uploads, "up.png")]) isPicture(await s.get(file, { chat: "s1" }), file);
  notHere(await s.get(join(s.kept, "kept.png"), { chat: "s1" }));
  const none = await imageSetup(t, { relay: false });
  for (const chat of ["ab12cd34", "", "undefined"]) notHere(await none.get("shots/in.png", { chat }));
});

test("GET /chat/image: with the upload folder off, the worktree's pictures still show", async (t) => {
  const s = await imageSetup(t), app = mk(s.f, { pictures: async () => ({ off: "Pictures are off: test" }) });
  isPicture(await app(rq({ path: "/chat/image", query: s.query("shots/in.png") })));
});

test("GET /chat/image over HTTP: the bytes as they are, with the page's policy and no-store", portless, async (t) => {
  const s = await imageSetup(t), up = await serve({ port: 0, allow: [], origin: "", app: s.app });
  try {
    const r = await fetch(`http://127.0.0.1:${up.servers[0].address().port}/chat/image?${s.query("shots/in.png")}`, { headers: { "sec-fetch-site": "same-origin" } });
    assert.equal(r.status, 200);
    for (const [k, v] of Object.entries({ ...IMAGE_HEAD, "cache-control": "no-store", "content-security-policy": CSP })) assert.equal(r.headers.get(k), v, k);
    assert.ok(PNG.equals(Buffer.from(await r.arrayBuffer())));
  } finally { await up.close(); }
});

// GET /mockup: the HTML mockup of the track /w/feat-x. listed: what a fresh list of its worktree gives; the row's own `mockups` stays empty (it can be 60 s old).
const MOCK = "x-mockup/a.html", PAGE = "<!doctype html><style>b{color:red}</style><b>hi</b>";
const mockSetup = ({ listed = [MOCK, "x-mockup/notes.md"], texts = { [MOCK]: PAGE, "x-mockup/notes.md": "# n" } } = {}) => {
  const f = fakeCore({ readText: async (p) => { const t = texts[p.slice("/w/feat-x/docs/decisions/".length)]; if (t === undefined) throw new Error("no file " + p); return t; } },
    (cmd) => (cmd === "sh" ? { code: 0, stdout: listed.join("\n") + "\n" } : {}));
  seed(f);
  const app = mk(f), query = (over = {}) => new URLSearchParams(Object.entries({ repo: "/r/forge", path: "/w/feat-x", f: MOCK, ...over }).filter(([, v]) => v !== undefined));
  return { f, app, query, get: (over, headers = {}) => app(rq({ path: "/mockup", query: query(over), headers })) };
};
const MOCK_HEAD = { "content-type": "text/html; charset=utf-8", "x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin" };
const MOCK_POLICY = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'";

test("GET /mockup: an HTML mockup of the track's fresh list, with a policy that takes scripts and the origin away", async () => {
  const s = mockSetup();
  for (const [over, headers] of [[{}, {}], [{ v: "abc" }, { "sec-fetch-site": "same-origin" }], [{ v: "" }, {}]]) {
    assert.deepEqual(await s.get(over, headers), { status: 200, headers: MOCK_HEAD, body: PAGE, csp: MOCK_POLICY });
  }
});

test("GET /mockup: anything else is the same 404", async () => {
  const s = mockSetup();
  for (const id of ["../x.html", "x-mockup/../a.html", "/etc/hosts", "x-mockup/other.html", "a.html", "", undefined, "x-mockup/notes.md"]) notHere(await s.get({ f: id }), String(id));
  for (const over of [{ path: "/w/else" }, { path: undefined }]) notHere(await s.get(over), JSON.stringify(over));
  for (const site of ["cross-site", "same-site", "none"]) notHere(await s.get({}, { "sec-fetch-site": site }), site);
  // a repository the server does not have falls back to its first one (as for /chat/image): only the path decides
  notHere(await s.get({ repo: "/r/nope", path: "/w/else" }), "unknown repo and path");
  assert.equal((await s.get({ repo: "/r/nope" })).csp, MOCK_POLICY, "unknown repo, the track's own path");
  notHere(await mockSetup({ texts: { [MOCK]: "é".repeat(MOCK_MAX / 2 + 1) } }).get(), "over 256 KiB");
  assert.equal((await mockSetup({ texts: { [MOCK]: "x".repeat(MOCK_MAX) } }).get()).status, 200);
  notHere(await mockSetup({ texts: {} }).get(), "the reader throws");
  const limited = mockSetup(), limits = [];
  const read = limited.f.A.readText;
  limited.f.A.readText = (p, on, limit) => { limits.push(limit); return read(p, on); };
  await limited.get();
  assert.deepEqual(limits, [MOCK_MAX], "the reader is told the limit");
  assert.equal((await s.app({ ...rq({ path: "/mockup", query: s.query() }), release: true })).status, 404);
});

test("GET /mockup over HTTP: the locked policy and no-store; a release port has no such path", portless, async () => {
  const up = await serve({ port: 0, allow: [], origin: "", app: mockSetup().app });
  try {
    const at = (server, path) => fetch(`http://127.0.0.1:${server.address().port}${path}`);
    const r = await at(up.servers[0], `/mockup?${mockSetup().query()}`);
    assert.equal(r.status, 200);
    for (const [k, v] of Object.entries({ ...MOCK_HEAD, "cache-control": "no-store", "content-security-policy": MOCK_POLICY })) assert.equal(r.headers.get(k), v, k);
    assert.equal(await r.text(), PAGE);
    const locked = await at(up.release[0], `/mockup?${mockSetup().query()}`), nope = await at(up.release[0], "/nope");
    assert.deepEqual([locked.status, await locked.text()], [404, await nope.text()]);
  } finally { await up.close(); }
});

const START_UPLOAD = (body) => rq({ method: "POST", path: "/start/upload", body });

test("upload for a start: saved with no chat to name; text is refused; a folder Home cannot use says why", async (t) => {
  const { dir, pictures } = await picturesIn(t), { app } = chatSetup({ over: { pictures } });
  const r = await jsonOf(app(START_UPLOAD(PNG)));
  assert.equal(r.ok, true);
  assert.match(r.id, ID);
  assert.equal((await stat(join(dir, r.id))).mode & 0o777, 0o600);
  assert.deepEqual(await jsonOf(app(START_UPLOAD(Buffer.from("just text")))), { ok: false, said: "Not a PNG, JPEG, GIF or WebP picture (SVG is not accepted)." });
  assert.deepEqual(await readdir(dir), [r.id]);
  const off = chatSetup({ over: { pictures: async () => ({ off: "Pictures are off: test" }) } });
  assert.deepEqual(await jsonOf(off.app(START_UPLOAD(PNG))), { ok: false, said: "Pictures are off: test" });
});

test("upload for a start over HTTP: the bytes arrive as they are, over the limit is 413, a wrong origin writes nothing", portless, async (t) => {
  const { dir, pictures } = await picturesIn(t), { app } = chatSetup({ over: { pictures } });
  const s = await serve({ port: 0, allow: [], origin: "", app });
  try {
    const at = `http://127.0.0.1:${s.servers[0].address().port}`;
    const send = (body, origin = at) => fetch(`${at}/start/upload`, { method: "POST", headers: { origin, "content-type": "application/octet-stream" }, body });
    const sized = (n) => { const b = Buffer.alloc(n, 0xff); PNG.copy(b); return b; };
    assert.equal((await send(PNG, "http://evil.example")).status, 403);
    assert.equal((await send(sized(MAX_PICTURE + 1))).status, 413);
    assert.deepEqual(await readdir(dir), []);
    const full = sized(MAX_PICTURE), r = await (await send(full)).json();
    assert.equal(r.ok, true);
    assert.ok(full.equals(await readFile(join(dir, r.id))));
  } finally { await s.close(); }
});

test("chat links use the track repository and branch", async () => {
  const { app, f } = chatSetup({ lines: [ev({ kind:"update", update:{ sessionUpdate:"agent_message_chunk", content:{text:"[doc](docs/a.md)"} } })] });
  f.core.repos[0].data.repoUrl = "https://git.example/o/r";
  const c = await open(app);
  await wait(30);
  assert.match(dataOf(c.texts())[0].html, /https:\/\/git.example\/o\/r\/blob\/feat\/x\/docs\/a.md/);
  c.close();
});

// Update and restart: a stand-in for makeUpdate, which notes each start and keeps its gate.
const updater = (over = {}) => {
  const starts = [];
  const u = { starts, gate: null, on: false, state: () => ({ boot: "b1", off: null, run: null }), check: async () => ({ update: true }), running: () => u.on, start(what, gate) { starts.push(what); u.gate = gate; u.on = true; }, ...over };
  return u;
};
const BUSY = "Another action is running. Wait, then try again.";
const updates = async (app, form) => JSON.parse((await app(POSTJ("/update", form))).body);

test("GET /api/update gives the state, and says so when this Home has no updater", async () => {
  const get = async (over) => JSON.parse((await mk(fakeCore(), over)(rq({ path: "/api/update" }))).body);
  assert.deepEqual(await get({ update: updater() }), { boot: "b1", off: null, run: null });
  const none = await get({});
  assert.deepEqual([none.boot, typeof none.off, none.run], [null, "string", null]);
  assert.equal((await updates(mk(fakeCore()), "act=check")).said, none.off);
});

test("POST /update: check, update and restart; anything else starts nothing", async () => {
  assert.deepEqual(await updates(mk(fakeCore(), { update: updater() }), "act=check"), { ok: true, check: { update: true } });
  const failed = updater({ check: async () => { throw new Error("The check did not end. Try again."); } });
  assert.deepEqual(await updates(mk(fakeCore(), { update: failed }), "act=check"), { ok: false, said: "The check did not end. Try again." });
  for (const [act, what] of [["update", true], ["restart", false]]) {
    const u = updater();
    assert.deepEqual(await updates(mk(fakeCore(), { update: u }), "act=" + act), { ok: true, boot: "b1" });
    assert.deepEqual(u.starts, [what]);
  }
  const u = updater(), app = mk(fakeCore(), { update: u });
  assert.equal((await updates(app, "act=rm")).ok, false);
  assert.deepEqual(u.starts, []);
  const off = updater({ state: () => ({ boot: "b1", off: "Not from launchd.", run: null }) });
  assert.deepEqual(await updates(mk(fakeCore(), { update: off }), "act=update"), { ok: false, said: "Not from launchd." });
  assert.deepEqual(off.starts, []);
});

test("an update holds act from its start until the gate opens, and a second tap follows the same work", async () => {
  const f = fakeCore(); seed(f);
  const u = updater(), app = mk(f, { update: u });
  await updates(app, "act=update");
  assert.deepEqual(await updates(app, "act=update"), { ok: true, boot: "b1" });
  assert.ok(toastText(await app(POSTJ("/refresh", "repo=/r/forge"))).includes(BUSY));
  await u.gate.shut();
  assert.deepEqual(await updates(app, "act=restart"), { ok: true, boot: "b1" });
  assert.equal((await updates(app, "act=check")).said, "Home is restarting. Nothing ran."); // its command would be cut off
  assert.deepEqual(u.starts, [true]);
  u.on = false; u.gate.open();
  assert.ok(!String(toastText(await app(POSTJ("/refresh", "repo=/r/forge")))).includes(BUSY));
});

test("an update is refused while another action runs", async () => {
  const u = updater();
  const f = fakeCore(); seed(f);
  let release, waits = false; const held = new Promise((r) => { release = r; });
  f.core.refreshHome = async () => { waits = true; await held; };
  const other = mk(f, { update: u }), slow = other(POSTJ("/refresh", "repo=/r/forge"));
  await until(() => waits);
  assert.deepEqual(await updates(other, "act=update"), { ok: false, said: BUSY });
  assert.deepEqual(u.starts, []);
  release(); await slow;
});

test("a shut gate waits for the POSTs on their way and lets no new one in", async () => {
  const f = fakeCore(); seed(f);
  let release; const held = new Promise((r) => { release = r; });
  f.core.reply = async () => { await held; return { refused: "no" }; };
  const u = updater(), app = mk(f, { update: u });
  const reply = app(POSTJ("/reply", "card=c1&expectAsk="));
  await updates(app, "act=restart");
  let through = false; const shut = u.gate.shut().then(() => { through = true; });
  await new Promise((r) => setTimeout(r, 80));
  assert.ok(!through, "the gate did not wait for the reply");
  const late = await app(POSTJ("/refresh", "repo=/r/forge")), body = JSON.parse(late.body);
  assert.equal(late.status, 200);
  assert.deepEqual([body.ok, typeof body.said, body.toast.title], [false, "string", "Home is restarting. Nothing ran."]);
  assert.equal((await app(rq({ method: "POST", path: "/refresh" }))).status, 503);
  assert.equal((await app({ ...POSTJ("/answer", "id=rq1"), release: true })).status, 503);
  assert.equal((await app(rq({ path: "/api/update" }))).status, 200);
  release(); await reply; await shut;
  assert.ok(through);
  u.gate.open();
  assert.notEqual(JSON.parse((await app(POSTJ("/refresh", "repo=/r/forge"))).body).toast?.title, "Home is restarting. Nothing ran.");
});

test("the release origin has no update routes", async () => {
  const u = updater(), app = mk(fakeCore(), { update: u });
  assert.equal((await app(rq({ path: "/api/update", release: true }))).status, 404);
  assert.equal((await app({ ...POSTJ("/update", "act=update"), release: true })).status, 404);
  assert.deepEqual(u.starts, []);
});

test("only configured terminal origins extend the app shell’s frame policy, even after startup", portless, async () => {
  let config = "";
  const s = await serve({ port: 0, allow: [], origin: "", app: mk(fakeCore(), { readTerminal: () => config }) });
  const policy = async (i = 0) => (await fetch(`http://127.0.0.1:${s.servers[i].address().port}/track`)).headers.get("content-security-policy");
  try {
    assert.equal(await policy(), CSP);
    for (const bad of ["http://remote.example", "https://u:p@host", "https://host/path", "https://host/..", "https://host?", "https://host#", "https://*.example", "https://host;script-src", "https://host extra", "file:///tmp"]) {
      config = "herdr-app " + bad;
      assert.equal(await policy(), CSP, bad);
    }
    config = "herdr-app https://mac.example:7681\ntmux http://127.0.0.1:7682\nother https://not.example";
    assert.equal(await policy(), CSP.replace("frame-src 'self'", "frame-src 'self' https://mac.example:7681 http://127.0.0.1:7682"));
    assert.equal(await policy(1), RELEASE_CSP);
  } finally { await s.close(); }
});

test("a chat can send named UTF-8 documents with pictures but never reuse another chat’s upload", async (t) => {
  const { pictures } = await picturesIn(t), { app, f } = chatSetup({ over: { pictures } });
  const log = await upload(app, Buffer.from("first\nsecond"), { name: "trace.log" });
  assert.equal(log.ok, true, log.said);
  assert.equal(log.kind, "text");
  const pic = await upload(app, PNG, { name: "check.png" });
  assert.equal((await sendWith(app, "", [log.id, pic.id])).ok, true);
  const args = mus(f).at(-1);
  assert.match(args[3], /trace.log[\s\S]*first\nsecond/);
  assert.ok(args[4].endsWith(pic.id));
  const other = termSetup({ over: { pictures } });
  await other.f.core.loadMuster(null, { changed() {} }, true);
  for (const id of [log.id, pic.id]) assert.equal((await sendWith(other.app, "look", [id], "s1")).ok, false);
  for (const bytes of [Buffer.from([0, 3, 4]), Buffer.from([255]), Buffer.alloc(66000, 65), Buffer.from("%PDF-broken")])
    assert.equal((await upload(app, bytes, { name: "oops.log" })).ok, false);
  assert.equal((await sendWith(app, "a".repeat(65536), [log.id])).ok, false);
});

test("Reply keeps its question binding with an image-only or mixed attachment answer", async (t) => {
  const { pictures } = await picturesIn(t), { app, f } = termSetup({ over: { pictures } });
  const calls = [];
  f.core.reply = async (card, text, opts) => { calls.push({ card, text, opts }); return { done: { text: "ok" } }; };
  const add = (name, body) => upload(app, body, { card: "f1", name, chat: "" });
  const pic = await add("screen.png", PNG), log = await add("trace.log", Buffer.from("first\nsecond"));
  assert.ok(pic.ok && log.ok);
  for (const ids of [[pic.id], [pic.id, log.id]]) {
    const form = new URLSearchParams({ card: "f1", text: "", expectAsk: "current" });
    for (const id of ids) form.append("image", id);
    await app(rq({ method: "POST", path: "/reply", form, ...JSON_HEAD }));
    assert.equal(calls.at(-1).opts.expectAsk, "current");
    assert.ok(calls.at(-1).opts.images[0].endsWith(pic.id));
  }
  assert.match(calls.at(-1).text, /trace.log[\s\S]*first\nsecond/);
});

test("a PDF reaches chat as extracted text, never the file bytes", async (t) => {
  const { pictures } = await picturesIn(t), { app, f } = chatSetup({ over: { pictures } });
  const stream = "BT /F1 12 Tf 12 30 Td (Read this report) Tj ET\n";
  const pdf = "%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n" +
    "2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n" +
    "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 100] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n" +
    "4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n" +
    "5 0 obj << /Length " + stream.length + " >> stream\n" + stream + "endstream\nendobj\ntrailer << /Root 1 0 R /Size 6 >>\n%%EOF\n";
  const doc = await upload(app, Buffer.from(pdf), { name: "case.pdf" });
  if (doc.said?.includes("Install pdftotext")) return t.skip(doc.said);
  assert.equal(doc.kind, "pdf", doc.said);
  assert.equal((await sendWith(app, "", [doc.id])).ok, true);
  const text = mus(f).at(-1)[3];
  assert.match(text, /case.pdf\nRead this report/);
  assert.doesNotMatch(text, /%PDF/);
});

// Notifications (push.js). The engine's list is a stand-in here; engine/tests/test_waiting.py holds the real one.
const ASK = "00112233445566aa";
const toRequest = async (over = {}, list = [{ id: ASK, kind: "merge", run_card: "c1", request: "rq1" }], id = ASK) => {
  const f = fakeCore(); seed(f); over.seed?.(f);
  return mk(f, { waiting: async () => list, ...over.app })(rq({ path: "/request", query: new URLSearchParams({ id }) }));
};

test("a notification opens its request: on the track, in a Sandboxed run's chat, or on its Home row", async () => {
  const work = (more) => (f) => Object.assign(f.store.get("forge.muster.").files.runs[0], more);
  const at = async (over, list) => { const r = await toRequest(over, list); assert.equal(r.status, 303); return r.headers.location; };
  assert.equal(await at({ seed: work({ branch: "feat/x", worktree: "/w/feat-x" }) }), "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x#q-rq1");
  assert.match(await at({}), /^\/#r-/);
  assert.match(await at({ seed: work({ branch: "feat/x", worktree: "/w/feat-x" }) }, [{ id: ASK, kind: "question", run_card: "c1", request: null }]), /^\/track\?.*#q-$/, "an ask in the session's own window has no request");
});

test("a notification whose question is over says so on Home; with no answer from the engine nothing is said to be over", async () => {
  const over = await toRequest({}, []);
  assert.deepEqual([over.status, over.headers.location], [303, "/?gone=wait"]);
  const f = fakeCore(); seed(f);
  assert.match(JSON.stringify((await homeOf(mk(f), "gone=wait")).toasts), /does not wait for you now/);
  for (const id of [ASK, '"><b>']) {
    const none = await toRequest({}, null, id);
    assert.equal(none.status, 503);
    assert.equal(none.body.includes(`href="/request?id=${ASK}"`), id === ASK);
    assert.ok(!none.body.includes("<b>"));
  }
  assert.equal((await toRequest({}, [{ id: ASK, kind: "question", run_card: "nowhere", request: null }])).status, 503, "it waits, and Home has no row for it");
});

test("a device is turned on, tested and off only at the address that its notifications open", async () => {
  const f = fakeCore(); seed(f);
  const did = [], origin = "https://m.example.ts.net:8802"; let list = [];
  const push = { key: "K", origin, on: (s) => did.push(["on", s.endpoint]), off: (e) => did.push(["off", e]), test: async (e) => { did.push(["test", e]); return "accepted"; }, look: () => did.push(["look"]) };
  const keys = createECDH("prime256v1").generateKeys().toString("base64url"), endpoint = "https://web.push.apple.com/a";
  const tap = async (what, { app = mk(f, { push, waiting: async () => list }), from = origin, form = {} } = {}) => JSON.parse((await app({ ...POSTJ("/push/" + what, { endpoint, p256dh: keys, auth: "A".repeat(22), ...form }), headers: { origin: from } })).body);
  assert.deepEqual(await tap("on"), { ok: true });
  assert.deepEqual(await tap("test"), { ok: true, sent: "accepted" });
  assert.deepEqual(await tap("off"), { ok: true });
  list = null; assert.equal((await tap("test")).sent, "blind", "it arrives, and nothing real would"); did.pop();
  const right = [["on", endpoint], ["look"], ["test", endpoint], ["off", endpoint]];
  assert.deepEqual(did, right);
  for (const o of [{ from: "http://127.0.0.1:8801" }, { app: mk(f) }, { form: { endpoint: "https://evil.example/a" } }]) assert.equal((await tap("on", o)).ok, false);
  assert.deepEqual(did, right);
  const settings = async (over) => JSON.parse((await mk(f, over)(rq({ path: "/api/settings" }))).body);
  const shown = await settings({ push });
  if (!shown.error) assert.deepEqual([shown.push, (await settings({})).push], [{ key: "K", origin }, null]);
});
