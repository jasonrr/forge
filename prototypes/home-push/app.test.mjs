import assert from "node:assert/strict";
import { createECDH, randomBytes } from "node:crypto";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { serve } from "../../home/server.js";
import { makeApp } from "./app.mjs";

const ORIGIN = "https://mac.example.ts.net:8843", LOGIN = "me@example.com";
const b64 = (b) => Buffer.from(b).toString("base64url");
const sub = { endpoint: "https://web.push.apple.com/a", p256dh: b64(createECDH("prime256v1").generateKeys()), auth: b64(randomBytes(16)) };
async function start(t, run = (fn) => fn()) {
  const dir = mkdtempSync(join(tmpdir(), "home-push-")), posts = [], waits = [];
  const { app, push } = makeApp({ dir, origin: ORIGIN, post: async (url) => { posts.push(url); return new Response("", { status: 201 }); }, wait: (fn, ms) => waits.push({ ms, done: run(fn) }) });
  const s = await serve({ port: 0, allow: [LOGIN], origin: ORIGIN, app });
  t.after(() => s.close());
  const base = `http://127.0.0.1:${s.servers[1].address().port}`; // the port that tailscale serve points at
  const call = (path, { form, login = LOGIN, origin = ORIGIN } = {}) => fetch(base + path, { redirect: "manual", headers: { ...(login ? { "tailscale-user-login": login } : {}), ...(form ? { origin } : {}), "user-agent": "iPhone", accept: "application/json" }, ...(form ? { method: "POST", body: new URLSearchParams(form) } : {}) });
  const make = async (kind) => { await call("/push/test", { form: { kind } }); await waits.at(-1).done; return /id ([0-9a-f]{16})/.exec(await (await call("/push")).text())[1]; };
  return { dir, posts, waits, push, call, make };
}
const events = (dir) => readFileSync(join(dir, "events.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l));

test("the lock holds: another login, no login and another site's post are refused", async (t) => {
  const { call, push } = await start(t);
  assert.equal((await call("/push", { login: "other@example.com" })).status, 403);
  assert.equal((await call("/request?id=1", { login: null })).status, 403);
  assert.equal((await call("/push/on", { form: sub, origin: "https://evil.example" })).status, 403);
  assert.equal(push.list().length, 0);
  assert.equal((await call("/push/on", { form: { ...sub, endpoint: "https://127.0.0.1/a" } })).status, 400);
});

test("a device turns notifications on and off", async (t) => {
  const { call, push, make, posts } = await start(t);
  await make("question");
  assert.equal(posts.length, 0, "nothing is sent before a device opts in");
  assert.equal((await call("/push/on", { form: sub })).status, 200);
  assert.deepEqual(push.list().map((d) => d.name), ["iPhone"]);
  assert.equal((await call("/push/off", { form: { endpoint: sub.endpoint } })).status, 200);
  assert.equal(push.list().length, 0);
});

for (const [kind, path, answer] of [["question", "/w/feat-x", { pick: "Yes" }], ["permission", "/w/feat-y", { act: "allow" }]])
  test(`a tap on a ${kind} opens the track that shows that request, and says so once it is answered`, async (t) => {
    const { call, make, posts, waits, dir } = await start(t);
    await call("/push/on", { form: sub });
    const other = await make(kind === "question" ? "permission" : "question"), id = await make(kind);
    assert.equal(posts.length, 2); assert.equal(waits.at(-1).ms, 15000);
    const tap = await call("/request?id=" + id);
    assert.equal(tap.status, 303);
    const at = new URL(tap.headers.get("location"), ORIGIN);
    assert.equal(at.pathname, "/track"); assert.equal(at.searchParams.get("path"), path);
    await call("/refresh", { form: { repo: "/r/forge" } }); // the person may press Refresh
    const track = await (await call(`/api/track?${at.searchParams}`)).json();
    assert.deepEqual(track.rail.ask.requests.map((r) => r.id), [id]);
    const done = await call("/answer", { form: { id, repo: "/r/forge", track: path, ...answer } });
    assert.equal(done.status, 200);
    const late = await call("/request?id=" + id);
    assert.equal(late.status, 200); assert.match(await late.text(), /answered or ended/);
    assert.equal((await call("/request?id=" + other)).status, 303, "the other request is still open");
    assert.deepEqual(events(dir).filter((e) => e.fact === "opened").map((e) => [e.id, e.open]), [[id, true], [id, false], [other, true]]);
  });

test("the same request is not sent twice from the page, and an unknown one is not found", async (t) => {
  const { call, make, posts, waits } = await start(t);
  await call("/push/on", { form: sub });
  const id = await make("question");
  await call("/push/test", { form: { id } }); await waits.at(-1).done;
  assert.equal(posts.length, 1);
  await call("/push/test", { form: { id, again: "1" } }); await waits.at(-1).done;
  assert.equal(posts.length, 2);
  assert.equal((await call("/request?id=ffffffffffffffff")).status, 404);
  assert.equal((await call("/push/test", { form: { kind: "constructor" } })).status, 400);
});

test("a copy cannot go before the first send", async (t) => {
  const { call, posts, waits } = await start(t, (fn) => fn); // the 15 seconds have not passed
  await call("/push/on", { form: sub });
  await call("/push/test", { form: { kind: "question" } });
  const text = await (await call("/push")).text(), id = /id ([0-9a-f]{16})/.exec(text)[1];
  assert.doesNotMatch(text, /Send a copy/);
  assert.equal((await call("/push/test", { form: { id, again: "1" } })).status, 400);
  await waits[0].done();
  assert.match(await (await call("/push")).text(), /Send a copy/);
  await call("/push/test", { form: { id, again: "1" } }); await waits[1].done();
  assert.equal(posts.length, 2);
});
