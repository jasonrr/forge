# Plan: notification spike

Goal: find out, with a disposable test Home and real devices, if Web Push can tell a person on iPhone and Mac that an agent waits, and write down the recommendation.

**Design:** `docs/decisions/2026-12-30-home-push-spike.md`

Branch: `feat/prototype-forge-notifications-on-ios-and`

Verify the whole feature: `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && test ! -e prototypes && test -s docs/decisions/2026-12-30-home-push-findings.md`

Follows: the seeded server of `home/layout-check.mjs` (`createApp` over `fakeCore` and `seed` of `home/fake.js`, given to `serve` as `app`); the lock of `home/docs/server-and-safety.md` (the gate of `home/server.js` runs before `app`); the serve commands that `scripts/install-home.sh` prints; `docs/learnings/home.md` (a fake that stands for a good answer gives a good answer). The code in tasks 1 and 2 was run by the planner: 12 tests pass.

Nothing under `home/`, `engine/` or `scripts/` changes in any task. `prototypes/` is deleted in task 4, so CI runs every suite only while it is there.

## Task 1
**The sender**

- **Exists because:** without it nothing leaves the machine, and Safari does not join two pushes for one request, so the sender must send once.
- **Model:** haiku
- **Files:** create `prototypes/home-push/push.mjs` and `prototypes/home-push/push.test.mjs`.
- **Interfaces:** gives `makePush({ dir, origin, post, now })` with `publicKey`, `log(fact, more)`, `list()`, `add(sub, name)`, `remove(endpoint)`, `send({ id, kind }, { again })`; and `subscriptionOf(form)`, `messageOf(request, origin)`, `encrypt(text, keys, fixed)`. Node's own modules only.
- **Steps:** write the test file, see it fail, write the module, see it pass. Copy both files exactly.

`prototypes/home-push/push.test.mjs`:

```js
import assert from "node:assert/strict";
import { createECDH, createPublicKey, randomBytes, verify } from "node:crypto";
import { mkdtempSync, readFileSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { encrypt, makePush, messageOf, subscriptionOf } from "./push.mjs";

const b64 = (b) => Buffer.from(b).toString("base64url"), ORIGIN = "https://mac.example.ts.net:8843";
const sub = (path = "a") => ({ endpoint: `https://web.push.apple.com/${path}`, p256dh: b64(createECDH("prime256v1").generateKeys()), auth: b64(randomBytes(16)) });
const make = (answer = () => new Response("", { status: 201 }), dir = mkdtempSync(join(tmpdir(), "home-push-"))) => {
  const posts = [];
  return { dir, posts, push: makePush({ dir, origin: ORIGIN, post: async (url, o) => { posts.push({ url, ...o }); return answer(); } }) };
};
const facts = (dir) => readFileSync(join(dir, "events.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l));

test("the encryption gives the example of RFC 8291", () => {
  const keys = { p256dh: "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", auth: "BTBZMqHH6r4Tts7J_aSIgg" };
  const out = encrypt("When I grow up, I want to be a watermelon", keys, { salt: Buffer.from("DGv6ra1nlYgDCS1FRnbzlw", "base64url"), priv: Buffer.from("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw", "base64url") });
  assert.equal(b64(out), "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN");
});

test("the message says the kind and the request's id, and nothing else of the request", () => {
  const text = messageOf({ id: "00112233445566aa", kind: "permission", command: "rm secret", repo: "o/forge" }, ORIGIN);
  assert.deepEqual(JSON.parse(text), { web_push: 8030, notification: { title: "Forge needs you", body: "A permission request is waiting.", navigate: ORIGIN + "/request?id=00112233445566aa" } });
});

test("only an address of Apple's push service with whole keys is taken", () => {
  const ok = sub(), form = (o) => new URLSearchParams({ ...ok, ...o });
  assert.deepEqual(subscriptionOf(form()), ok);
  for (const endpoint of ["http://web.push.apple.com/a", "https://127.0.0.1/a", "https://push.apple.com.evil.example/a", "https://evilpush.apple.com.example/", "https://web.push.apple.com:8443/a", "https://u@web.push.apple.com/a", "x"]) assert.equal(subscriptionOf(form({ endpoint })), null, endpoint);
  assert.equal(subscriptionOf(form({ auth: "AA" })), null);
  assert.equal(subscriptionOf(form({ p256dh: "AA" })), null);
});

test("one request goes to one device once: two at once, a later call and a restart send no more", async () => {
  const { dir, posts, push } = make(), request = { id: "00112233445566aa", kind: "question" };
  push.add(sub("a"), "iPhone"); push.add(sub("b"), "Mac");
  await Promise.all([push.send(request), push.send(request)]);
  await push.send(request);
  const next = make(undefined, dir);
  assert.deepEqual((await next.push.send(request)).map((r) => r.fact), ["duplicate", "duplicate"]);
  assert.equal(posts.length, 2); assert.equal(next.posts.length, 0);
  assert.equal(next.push.publicKey, push.publicKey, "a restart keeps the key, or every device is lost");
  await push.send({ ...request, id: "00112233445566bb" });
  assert.equal(posts.length, 4, "another request is sent");
  await push.send(request, { again: true });
  assert.equal(posts.length, 6, "again goes past the check");
});

test("a send is signed for Apple's origin, and its topic is the request's id", async () => {
  const { posts, push } = make();
  push.add(sub(), "Mac");
  await push.send({ id: "00112233445566aa", kind: "question" });
  const { headers, url } = posts[0], [, token, k] = /^vapid t=(\S+), k=(\S+)$/.exec(headers.authorization), [head, claims, mark] = token.split(".");
  const point = Buffer.from(k, "base64url"), key = createPublicKey({ format: "jwk", key: { kty: "EC", crv: "P-256", x: b64(point.subarray(1, 33)), y: b64(point.subarray(33)) } });
  assert.ok(verify("sha256", Buffer.from(`${head}.${claims}`), { key, dsaEncoding: "ieee-p1363" }, Buffer.from(mark, "base64url")));
  const c = JSON.parse(Buffer.from(claims, "base64url"));
  assert.equal(c.aud, new URL(url).origin); assert.ok(c.exp * 1000 - Date.now() < 86400000);
  assert.equal(headers.topic, "00112233445566aa");
});

test("a dead device is dropped, a failed send is logged apart, and no log line holds an address or a key", async () => {
  const gone = make(() => new Response('{"reason":"Unregistered"}', { status: 410 })), one = sub("dead-device");
  gone.push.add(one, "iPhone");
  await gone.push.send({ id: "00112233445566aa", kind: "question" });
  assert.equal(gone.push.list().length, 0);
  assert.deepEqual(facts(gone.dir).map((f) => [f.fact, f.status]), [["refused", 410]]);
  assert.doesNotMatch(readFileSync(join(gone.dir, "events.jsonl"), "utf8"), new RegExp(`dead-device|${one.auth}`));
  const off = make(() => { throw new TypeError("offline"); });
  off.push.add(sub(), "iPhone");
  await off.push.send({ id: "00112233445566aa", kind: "question" });
  assert.deepEqual(facts(off.dir).map((f) => f.fact), ["failed"]);
  assert.equal(off.push.list().length, 1);
  assert.equal(statSync(join(off.dir, "vapid.json")).mode & 0o777, 0o600);
});
```

`prototypes/home-push/push.mjs`:

```js
// The sender of the spike: Web Push with node:crypto only. Once for each request and device.
import { createCipheriv, createECDH, createHash, createPrivateKey, generateKeyPairSync, hkdfSync, randomBytes, sign } from "node:crypto";
import { appendFileSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const raw = (s) => Buffer.from(String(s ?? ""), "base64url"), b64 = (b) => Buffer.from(b).toString("base64url");
const read = (file) => { try { return JSON.parse(readFileSync(file, "utf8")); } catch (e) { if (e.code === "ENOENT") return null; throw e; } };

// RFC 8291 (aes128gcm). salt and priv are given only by the test, which holds the RFC's own example.
export function encrypt(text, { p256dh, auth }, { salt = randomBytes(16), priv } = {}) {
  const ecdh = createECDH("prime256v1");
  if (priv) ecdh.setPrivateKey(priv); else ecdh.generateKeys();
  const mine = ecdh.getPublicKey(), theirs = raw(p256dh);
  const key = (from, salted, info, size) => Buffer.from(hkdfSync("sha256", from, salted, info, size));
  const ikm = key(ecdh.computeSecret(theirs), raw(auth), Buffer.concat([Buffer.from("WebPush: info\0"), theirs, mine]), 32);
  const cipher = createCipheriv("aes-128-gcm", key(ikm, salt, "Content-Encoding: aes128gcm\0", 16), key(ikm, salt, "Content-Encoding: nonce\0", 12));
  const head = Buffer.alloc(21);
  salt.copy(head); head.writeUInt32BE(4096, 16); head[20] = mine.length;
  return Buffer.concat([head, mine, cipher.update(text, "utf8"), cipher.update(Buffer.from([2])), cipher.final(), cipher.getAuthTag()]);
}

// What a browser may register: an address of Apple's push service and keys of the right size. Else null.
export function subscriptionOf(form) {
  const endpoint = form.get("endpoint") ?? "", p256dh = form.get("p256dh"), auth = form.get("auth");
  let url;
  try { url = new URL(endpoint); } catch { return null; }
  if (url.protocol !== "https:" || !url.hostname.endsWith(".push.apple.com") || url.port || url.username) return null;
  return raw(p256dh).length === 65 && raw(auth).length === 16 ? { endpoint, p256dh, auth } : null;
}

const BODY = { question: "A question is waiting.", permission: "A permission request is waiting." };
// All that leaves this machine: no command, question, repository, branch or person.
export const messageOf = ({ id, kind }, origin) => JSON.stringify({ web_push: 8030, notification: { title: "Forge needs you", body: BODY[kind], navigate: `${origin}/request?id=${id}` } });

export function makePush({ dir, origin, post = fetch, now = Date.now }) {
  const devices = join(dir, "devices"), sent = join(dir, "sent"), keyFile = join(dir, "vapid.json");
  for (const d of [dir, devices, sent]) mkdirSync(d, { recursive: true, mode: 0o700 });
  let jwk = read(keyFile);
  if (!jwk) { jwk = generateKeyPairSync("ec", { namedCurve: "prime256v1" }).privateKey.export({ format: "jwk" }); writeFileSync(keyFile, JSON.stringify(jwk), { mode: 0o600 }); }
  const privateKey = createPrivateKey({ key: jwk, format: "jwk" }), publicKey = b64(Buffer.concat([Buffer.from([4]), raw(jwk.x), raw(jwk.y)]));
  const deviceOf = (endpoint) => createHash("sha256").update(endpoint).digest("hex").slice(0, 16);
  const log = (fact, more) => appendFileSync(join(dir, "events.jsonl"), JSON.stringify({ at: new Date(now()).toISOString(), fact, ...more }) + "\n", { mode: 0o600 });
  const tokens = new Map(); // Apple: a new token at most once an hour, and one that ends within a day
  const tokenOf = (aud) => {
    const kept = tokens.get(aud), s = Math.floor(now() / 1000);
    if (kept && s - kept.at < 6 * 3600) return kept.token;
    const text = [{ typ: "JWT", alg: "ES256" }, { aud, exp: s + 12 * 3600, sub: "mailto:push@example.com" }].map((x) => b64(JSON.stringify(x))).join(".");
    const token = `${text}.${b64(sign("sha256", Buffer.from(text), { key: privateKey, dsaEncoding: "ieee-p1363" }))}`;
    tokens.set(aud, { at: s, token });
    return token;
  };
  const list = () => readdirSync(devices).map((f) => ({ device: f.slice(0, -5), ...read(join(devices, f)) }));
  const drop = (device) => rmSync(join(devices, `${device}.json`), { force: true });
  const sendOne = async (request, { device, name, ...sub }, again) => {
    try { writeFileSync(join(sent, `${request.id}-${device}`), "", { flag: "wx" }); } // before the send: a crash can lose one, and never repeats one
    catch (e) { if (e.code !== "EEXIST") throw e; if (!again) { log("duplicate", { id: request.id, device, name }); return { device, fact: "duplicate" }; } }
    let fact, status = null, reason;
    try {
      const r = await post(sub.endpoint, { method: "POST", redirect: "error", signal: AbortSignal.timeout(10000), body: encrypt(messageOf(request, origin), sub),
        headers: { authorization: `vapid t=${tokenOf(new URL(sub.endpoint).origin)}, k=${publicKey}`, "content-encoding": "aes128gcm", "content-type": "application/octet-stream", ttl: "86400", urgency: "high", topic: request.id } });
      status = r.status; fact = r.ok ? "accepted" : "refused";
      if (!r.ok) reason = (await r.text()).slice(0, 200);
      if (status === 404 || status === 410) drop(device);
    } catch (e) { fact = "failed"; reason = e.name; }
    log(fact, { id: request.id, device, name, status, ...(reason ? { reason } : {}) });
    return { device, fact, status };
  };
  return {
    publicKey, log, list,
    add: (sub, name) => { const device = deviceOf(sub.endpoint); writeFileSync(join(devices, `${device}.json`), JSON.stringify({ ...sub, name }), { mode: 0o600 }); return device; },
    remove: (endpoint) => drop(deviceOf(endpoint)),
    // again: past the duplicate check on purpose, to see what Apple's Topic does.
    send: (request, { again = false } = {}) => Promise.all(list().map((d) => sendOne(request, d, again))),
  };
}
```

**Verify:** `node --test prototypes/home-push/push.test.mjs`

## Task 2
**The test Home**

- **Exists because:** a tap must reach the exact request through Home's real lock and real Track page, and the installed Home must not be touched.
- **Model:** haiku
- **Files:** create `prototypes/home-push/app.mjs`, `prototypes/home-push/client.js`, `prototypes/home-push/serve.mjs` and `prototypes/home-push/app.test.mjs`.
- **Interfaces:** takes `makePush` and `subscriptionOf` from `prototypes/home-push/push.mjs` (task 1), `fakeCore` and `seed` from `home/fake.js`, `createApp` and `serve` from `home/server.js`, `esc` and `trackHref` from `home/page.js`. Gives `makeApp({ dir, origin, post, wait })`, which returns `{ app, push }`, and the command `node prototypes/home-push/serve.mjs`.
- **Steps:** write the test file, see it fail, write the other three, see it pass. Copy all four files exactly.

`prototypes/home-push/app.test.mjs`:

```js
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
```

`prototypes/home-push/app.mjs`:

```js
// The disposable Home of the spike: the real Home app over fake data, with the notification routes around it.
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { fakeCore, seed } from "../../home/fake.js";
import { esc, trackHref } from "../../home/page.js";
import { createApp } from "../../home/server.js";
import { makePush, subscriptionOf } from "./push.mjs";

const ROOT = "/r/forge", TRACKS = { question: { card: "c9", branch: "feat/x", path: "/w/feat-x" }, permission: { card: "c10", branch: "feat/y", path: "/w/feat-y" } };
const JS = { "content-type": "text/javascript; charset=utf-8" };

export function makeApp({ dir, origin, post, wait = (fn, ms) => setTimeout(fn, ms) }) {
  const f = fakeCore({}, (cmd, args) => { // the engine's answer to a tap: the request leaves the list
    if (cmd !== "muster" || args[0] !== "decisions" || args[1] !== "answer") return {};
    const files = store();
    files.requests = files.requests.filter((r) => r.id !== args[2]);
    return { code: 0, stdout: "Answered.\n" };
  });
  const store = () => f.store.get("forge.muster.").files;
  seed(f);
  f.core.homeIssues = () => {};
  const files = store(), data = f.core.repos[0].data;
  files.runs = []; files.requests = [];
  data.worktrees.push({ path: "/w/feat-y", branch: "feat/y", main: false });
  data.docs["/w/feat-y"] = data.docs["/w/feat-x"]; data.ages["/w/feat-y"] = data.ages["/w/feat-x"]; data.ahead["/w/feat-y"] = 1;
  for (const [kind, t] of Object.entries(TRACKS)) files.runs.push({ card: t.card, backend: "files", state: "waiting", title: `Test track for a ${kind}`, repo: "o/forge", clone: ROOT, branch: t.branch, base: "main" });

  const inner = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", service: { name: "push-test" }, pictures: async () => ({ dir }), changedCode: () => false });
  const push = makePush({ dir, origin, ...(post ? { post } : {}) });
  const made = new Map(); // id -> { kind, n, sent }: each request this server made, also after its answer
  const isOpen = (id) => store().requests.some((r) => r.id === id);
  const create = (kind) => {
    const id = randomBytes(8).toString("hex"), n = made.size + 1, { card } = TRACKS[kind], now = store();
    const request = kind === "question" ? { id, kind, backend: "files", run_card: card, questions: [{ text: `Test question ${n}. Pick an answer.` }], choices: [["Yes", "No"]] }
      : { id, kind, backend: "files", run_card: card, tool: "Bash", card: { command: `echo private-test-command-${n}`, why: `Test permission ${n}` }, questions: [], choices: [] };
    now.requests = [...now.requests.filter((r) => r.run_card !== card), request]; // one open request on each track, so the page shows exactly one
    made.set(id, { kind, n, sent: false });
    return id;
  };
  const page = (title, body, status = 200) => ({ status, body: `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/app/icon-full.png"></head><body><h1>${esc(title)}</h1>${body}<p><a href="/push">Test page</a></p></body></html>` });
  const send = (kind, name) => `<form method="post" action="/push/test"><input type="hidden" name="kind" value="${kind}"><button>${name}</button></form>`;
  const testPage = () => {
    const rows = [...made].reverse().map(([id, { kind, n, sent }]) => `<li>Test ${kind} ${n}: ${isOpen(id) ? "open" : "ended"}, id ${id}${["", "Send it again (must send nothing)", "Send a copy past the check (Apple may join it)"].map((label, i) => (i && sent ? `<form method="post" action="/push/test"><input type="hidden" name="id" value="${id}">${i === 2 ? '<input type="hidden" name="again" value="1">' : ""}<button>${label}</button></form>` : "")).join("")}</li>`).join("");
    return page("Notification test", `<p>This is a test Home with made-up data. Devices that get notifications: ${push.list().map((d) => esc(d.name)).join(", ") || "none"}.</p>
<p><button id="on" data-key="${push.publicKey}">Turn on notifications</button> <button id="off">Turn off notifications</button></p><p id="said" role="status"></p>
<p>Each test waits 15 seconds, so you can close the app first.</p>${send("question", "Send a test question")}${send("permission", "Send a test permission request")}<ol reversed>${rows}</ol><script src="/push.js"></script>`);
  };
  const back = { status: 303, headers: { location: "/push" }, body: "" }, bad = (text) => ({ status: 400, headers: { "content-type": "text/plain; charset=utf-8" }, body: text });

  const app = async (req) => {
    if (req.release) return inner(req);
    const { method, path, query, form, headers } = req, at = `${method} ${path}`;
    if (at === "GET /push") return testPage();
    if (at === "GET /push.js") return { status: 200, headers: JS, body: readFileSync(new URL("./client.js", import.meta.url), "utf8") };
    if (at === "GET /manifest.webmanifest") return { status: 200, headers: { "content-type": "application/manifest+json" }, body: JSON.stringify({ id: "/push", name: "Forge push test", short_name: "Push test", start_url: "/push", scope: "/", display: "standalone", icons: [{ src: "/app/icon.png", sizes: "512x512", type: "image/png" }] }) };
    if (at === "GET /request") {
      const id = query.get("id") ?? "", was = made.get(id);
      if (!was) return page("Request not found", "<p>This Home does not have that request.</p>", 404);
      const open = isOpen(id);
      push.log("opened", { id, open, name: nameOf(headers) });
      return open ? { status: 303, headers: { location: trackHref(ROOT, TRACKS[was.kind].path) }, body: "" } : page("Request ended", `<p>Test ${was.kind} ${was.n} was answered or ended. There is nothing to do.</p>`);
    }
    if (at === "POST /push/on") {
      const sub = subscriptionOf(form);
      if (!sub) return bad("This is not an Apple push subscription.");
      push.add(sub, nameOf(headers));
      return { status: 200, body: "" };
    }
    if (at === "POST /push/off") { push.remove(form.get("endpoint") ?? ""); return { status: 200, body: "" }; }
    if (at === "POST /push/test") {
      const old = form.get("id"), kind = old ? made.get(old)?.kind : form.get("kind");
      if (!Object.hasOwn(TRACKS, kind ?? "")) return bad("No such test.");
      if (old && !made.get(old).sent) return bad("The first send has not run yet."); // else the copy goes first and the first send becomes the duplicate
      const id = old ?? create(kind);
      wait(() => push.send({ id, kind }, { again: form.get("again") === "1" }).then(() => { made.get(id).sent = true; }).catch((e) => push.log("failed", { id, reason: e.name })), old ? 0 : 15000);
      return back;
    }
    return inner(req);
  };
  return { app, push };
}
const nameOf = (headers) => (/iPhone|iPad/.test(headers["user-agent"] ?? "") ? "iPhone" : "Mac");
```

`prototypes/home-push/client.js`:

```js
const said = document.getElementById("said"), on = document.getElementById("on"), off = document.getElementById("off");
const tell = (path, sub) => { const { endpoint, keys } = sub.toJSON(); return fetch(path, { method: "POST", body: new URLSearchParams({ endpoint, ...keys }) }); };
on.onclick = async () => {
  if (!window.pushManager) { said.textContent = "Not available here. On iPhone: Share, Add to Home Screen, then open it from the Home Screen."; return; }
  try {
    const sub = await window.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: on.dataset.key }); // the first thing in the tap: Safari asks for permission here
    const r = await tell("/push/on", sub);
    said.textContent = r.ok ? "Notifications are on for this device." : "Home refused: " + await r.text();
  } catch (e) { said.textContent = `Not turned on: ${e.name}`; }
};
off.onclick = async () => {
  try {
    const sub = await window.pushManager?.getSubscription();
    if (sub) { await tell("/push/off", sub); await sub.unsubscribe(); }
    said.textContent = "Notifications are off for this device.";
  } catch (e) { said.textContent = `Not turned off: ${e.name}`; }
};
```

`prototypes/home-push/serve.mjs`:

```js
// node prototypes/home-push/serve.mjs --port <n> --allow <tailscale login> --origin https://<this machine>.ts.net:<public port> [--dir <folder>]
import { mkdtempSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { serve } from "../../home/server.js";
import { makeApp } from "./app.mjs";

const argv = process.argv.slice(2), arg = (name) => { const i = argv.indexOf(name); return i < 0 ? undefined : argv[i + 1]; };
const port = Number(arg("--port")), allow = arg("--allow"), origin = arg("--origin");
if (!Number.isInteger(port) || port < 1024 || port > 65532 || !allow || !/^https:\/\/[^/]+:\d+$/.test(origin ?? "")) { console.error("usage: serve.mjs --port <n> --allow <login> --origin https://<name>:<port> [--dir <folder>]"); process.exit(2); }
const dir = arg("--dir") ?? mkdtempSync(join(realpathSync(tmpdir()), "home-push-"));
await serve({ port, allow: [allow], origin, app: makeApp({ dir, origin }).app });
console.log(`Test Home: ${origin}/push\nPoint tailscale serve at http://127.0.0.1:${port + 1}\nRecords: ${dir}`);
```

**Verify:** `node --test prototypes/home-push/app.test.mjs`

## Task 3
**The device checks and the findings**

- **Exists because:** only a real iPhone and a real Mac can answer the spike's questions, and "Apple accepted it" is not "the person saw it".
- **Model:** sonnet
- **Who:** the session that talks with the person does this task itself. A subagent cannot ask the person to use a phone. The person said yes to both devices on 2026-12-30.
- **Files:** create `docs/decisions/2026-12-30-home-push-findings.md`.
- **Interfaces:** takes the command of task 2 and its `events.jsonl` (facts `accepted`, `refused`, `failed`, `duplicate`, `opened`).
- **Steps:**
  1. Run `tailscale serve status` and save its output in a private temporary folder that is not the server's `--dir`. Pick a public port and three local ports that nothing uses (planned: public 8843, local 8820 to 8823). Never replace a port that is listed.
  2. Start `node prototypes/home-push/serve.mjs --port 8820 --allow <the person's Tailscale login> --origin https://<this machine's tailnet name>:8843 --dir <a new private temporary folder>` (use the same folder again after a restart: it holds the key), then `tailscale serve --bg --https=8843 http://127.0.0.1:8821`. Write no login, tailnet name, push address or key in any file of the repository.
  3. Check `https://<name>:8843/push` answers 200 from this Mac, and that `tailscale serve status` lists every earlier port as before.
  4. Ask the person to do the design's six checks, a few at a time, in small steps. Ask for the iOS version. Before each check they clear the old test notifications, because all of them read the same and a new test ends the older one on its track. For each check write down at once what they saw (*shown*) and what `events.jsonl` says (*accepted*, *opened*). A check that was not done is "not run". A `refused` line is a fault of the sender: fix it and test again.
     - Check 5: the phone goes into flight mode, the test is sent, and after its `accepted` line the person presses "Send a copy past the check". It counts only with two `accepted` lines for that id and device before the phone is online again. (The page's other button proves that the sender itself sends once.)
     - Check 6: one test goes to both devices. The person taps it on the Mac, answers it there, and then taps it on the iPhone. The log shows `opened` with `open: false`.
  5. Write the findings, before anything is removed: the source of requests and the gap with every page closed; the result of each check with *accepted*, *shown* and *opened* apart; the table of notification buttons (Safari iOS, Safari macOS, native) with links; Web Push or native; the smallest plan; and `Prototype: commit <hash>`, the commit of task 2. The smallest plan must say how Home sees a new request with no page open. It must also say how a tap marks the one request: the prototype opens a track that holds one request, and a real run can hold more. Say for each fact if it is documented, a third party's result, or verified here. The file holds no login, tailnet name, push address or key.
  6. Remove it all: the person turns notifications off on both devices and deletes the Home Screen app; run `tailscale serve --https=8843 off`; stop the server by its own process id; compare `tailscale serve status` with the saved output of step 1; delete both temporary folders.

**Verify:** `test -s docs/decisions/2026-12-30-home-push-findings.md && grep -qE '^Prototype: commit [0-9a-f]{7,40}' docs/decisions/2026-12-30-home-push-findings.md && ! grep -qE '\.ts\.net|push\.apple\.com/|[a-z0-9.]+@[a-z0-9]' docs/decisions/2026-12-30-home-push-findings.md && bash hooks/glossary.test.sh`

## Task 4
**Delete the prototype**

- **Exists because:** the design keeps the findings and not the test code; left in, it makes CI run every suite for a folder that nobody uses.
- **Model:** haiku
- **Files:** delete `prototypes/home-push/` (the whole of `prototypes/`).
- **Interfaces:** the commit that `docs/decisions/2026-12-30-home-push-findings.md` names must hold the folder: `git cat-file -e <hash>:prototypes/home-push/push.mjs` and, after a push, `git merge-base --is-ancestor <hash> origin/feat/prototype-forge-notifications-on-ios-and`. The branch is squash-merged, so that commit stays reachable only through the pull request: the findings also name the pull request's number.
- **Steps:** check that commit, then `git rm -r prototypes/home-push`.

**Verify:** `test ! -e prototypes && bash hooks/standards.test.sh && bash hooks/glossary.test.sh`
