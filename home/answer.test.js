import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { requestBlock } from "./page.js";
import { fakeCore, seed } from "./fake.js";

const setup = (run) => {
  const f = fakeCore({}, run ?? ((cmd) => (cmd === "muster" ? { code: 0, stdout: "Merged." } : {})));
  const s = seed(f);
  return { f, ...s, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const musters = (f) => f.calls.filter((c) => c.cmd === "muster");
const setReq = (f, other) => { f.store.get("forge.muster.").files.requests = [other]; };

test("requestBlock draws a recommended button and a note form", () => {
  const { req } = setup();
  const h = requestBlock(req);
  assert.ok(h.includes('value="Merge"'));
  assert.ok(h.includes('class="rec"'));
  assert.ok(h.includes('name="text"'));
  assert.ok(h.includes("Send note"));
});

test("GET / draws the request escaped, with its form", async () => {
  const { app } = setup();
  const b = (await app(rq())).body;
  assert.ok(b.includes("Merge &lt;b&gt;it&lt;/b&gt;?"));
  assert.ok(b.includes('action="/answer"'));
});

test("a merge asks first, then runs once", async () => {
  const { f, app } = setup();
  const r = await app(POST("/answer", "id=rq1&pick=Merge"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Merge now, as it stands? Nothing is deployed."));
  assert.equal(musters(f).length, 0);
  const r2 = await app(POST("/answer", "id=rq1&pick=Merge&confirmed=1"));
  assert.equal(r2.status, 303);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", "--choice=Merge"]]);
  assert.ok((await app(rq())).body.includes("Merged."));
});

test("two answers at once run one", async () => {
  let release;
  const gate = new Promise((r) => { release = r; });
  const { f, app } = setup(async (cmd) => { if (cmd === "muster") { await gate; return { code: 0, stdout: "ok" }; } return {}; });
  const p1 = app(POST("/answer", "id=rq1&pick=Send back"));
  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
  const r2 = await app(POST("/answer", "id=rq1&pick=Send back"));
  assert.equal(r2.status, 303);
  release();
  await p1;
  assert.equal(musters(f).length, 1);
});

test("a choice with no confirm text runs at once", async () => {
  const { f, app } = setup();
  assert.equal((await app(POST("/answer", "id=rq1&pick=Send back"))).status, 303);
  assert.equal(musters(f).length, 1);
});

test("a pick that is not a choice runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/answer", "id=rq1&pick=Nope"));
  assert.equal(musters(f).length, 0);
  assert.ok((await app(rq())).body.includes("That choice is not one of this request&#39;s."));
});

test("an unknown id runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/answer", "id=zz"));
  assert.equal(musters(f).length, 0);
  assert.ok((await app(rq())).body.includes("That request is gone"));
});

test("a permission is allowed or denied", async () => {
  const { f, app } = setup();
  setReq(f, { id: "rq2", kind: "permission", backend: "files", questions: [{ text: "Run it?" }], choices: [[]], card: { command: "rm x", why: "cleanup" } });
  const h = requestBlock(f.core.musterOf(null).requests[0]);
  assert.ok(h.includes('<button class="primary" name="act" value="allow">Allow</button>') && h.includes("<code>rm x</code>"));
  await app(POST("/answer", "id=rq2&act=deny&message=no"));
  await app(POST("/answer", "id=rq2&act=allow"));
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq2", "--deny", "--message=no"], ["decisions", "answer", "rq2", "--allow"]]);
});

test("an empty note runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/answer", "id=rq1&text="));
  assert.equal(musters(f).length, 0);
  assert.ok((await app(rq())).body.includes("Type a note first."));
});

test("a hermes request has no form and runs nothing", async () => {
  const { f, req, app } = setup();
  const other = { ...req, backend: "hermes" };
  assert.ok(!requestBlock(other).includes("<form"));
  setReq(f, other);
  await app(POST("/answer", "id=rq1&pick=Merge&confirmed=1"));
  assert.equal(musters(f).length, 0);
});

test("Archive: only the blocked run without a request, confirmed first", async () => {
  const { f, app } = setup();
  const b = (await app(rq())).body;
  assert.equal(b.split('action="/archive"').length - 1, 1);
  const r = await app(POST("/archive", "card=c2"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Archive this run?"));
  assert.equal(musters(f).length, 0);
  await app(POST("/archive", "card=c2&confirmed=1"));
  assert.deepEqual(musters(f).map((c) => c.args), [["card", "archive", "c2"]]);
  for (const card of ["c1", "nope"]) await app(POST("/archive", `card=${card}&confirmed=1`));
  assert.equal(musters(f).length, 1);
});

// #350: the q0… path (several questions, or one multi-select question) checks its choices and asks before a Merge or a Release now, as pick does.
const multi = (f) => { const q = f.core.musterOf(null).requests[0]; q.questions = [{ text: "Which?", multi: true }]; return q; };

test("a q0 answer that is not a choice runs nothing", async () => {
  const { f, app } = setup();
  multi(f);
  await app(POST("/answer", "id=rq1&q0=Nope"));
  assert.equal(musters(f).length, 0);
  assert.ok((await app(rq())).body.includes("That choice is not one of this request&#39;s."));
});

test("a q0 Merge asks first, then runs with every choice", async () => {
  const { f, app } = setup();
  multi(f);
  const r = await app(POST("/answer", "id=rq1&q0=Merge&q0=Send back"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Merge now, as it stands?"));
  assert.ok(r.body.includes('name="q0" value="Merge"') && r.body.includes('name="q0" value="Send back"'));
  assert.equal(musters(f).length, 0);
  await app(POST("/answer", "id=rq1&q0=Merge&q0=Send back&confirmed=1"));
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", '--choice=["Merge","Send back"]']]);
});

test("a hand-made q0 Release now asks first", async () => {
  const { f, app } = setup();
  setReq(f, { id: "rq3", kind: "release", backend: "files", questions: [{ text: "Release?" }], choices: [["Release now", "Later"]], release: { branch: "production", changes: [] } });
  const r = await app(POST("/answer", "id=rq3&q0=Release now"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Release now? This moves production"));
  assert.equal(musters(f).length, 0);
  await app(POST("/answer", "id=rq3&q0=Release now&confirmed=1"));
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq3", "--choice=Release now"]]);
});

// #422: an answer, Archive and Cancel go back to the repository Home showed.
const HOME = "/?repo=%2Fr%2Fforge";
// The hidden fields of the first form that posts to `action`, as a browser sends them.
const hidden = (html, action) => {
  const form = html.split(`<form method="post" action="${action}">`)[1].split("</form>")[0], un = (s) => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  return new URLSearchParams([...form.matchAll(/<input type="hidden" name="([^"]*)" value="([^"]*)">/g)].map((m) => [un(m[1]), un(m[2])]));
};
const plus = (fields, more) => { const p = new URLSearchParams(fields); for (const [k, v] of Object.entries(more)) p.set(k, v); return p; };

test("an answer keeps its repository: sent, refused, cancelled and confirmed", async () => {
  const { f, app } = setup();
  const fields = hidden((await app(rq())).body, "/answer");
  assert.equal(fields.get("repo"), "/r/forge");
  assert.equal((await app(POST("/answer", plus(fields, { pick: "Send back" })))).headers.location, HOME);
  assert.equal((await app(POST("/answer", plus(fields, { pick: "Nope" })))).headers.location, HOME);
  const ask = (await app(POST("/answer", plus(fields, { pick: "Merge" })))).body;
  assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
  assert.equal((await app(POST("/answer", hidden(ask, "/answer")))).headers.location, HOME);
  assert.equal(musters(f).length, 2);
});

test("Archive keeps its repository: refused, cancelled and confirmed", async () => {
  const { app } = setup();
  const fields = hidden((await app(rq())).body, "/archive");
  assert.equal((await app(POST("/archive", plus(fields, { card: "nope" })))).headers.location, HOME);
  const ask = (await app(POST("/archive", fields))).body;
  assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
  assert.equal((await app(POST("/archive", hidden(ask, "/archive")))).headers.location, HOME);
});
