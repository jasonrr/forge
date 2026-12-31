import assert from "node:assert/strict";
import { createECDH, createPublicKey, randomBytes, verify } from "node:crypto";
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { encrypt, makePush, subscriptionOf, waitingOf } from "./push.js";

const b64 = (b) => Buffer.from(b).toString("base64url"), ORIGIN = "https://mac.example.ts.net:8802", A = "00112233445566aa", B = "00112233445566bb";
const sub = (path = "a") => ({ endpoint: `https://web.push.apple.com/${path}`, p256dh: b64(createECDH("prime256v1").generateKeys()), auth: b64(randomBytes(16)) });
const ask = (id, kind = "question") => ({ id, kind, run_card: "t_1", request: id });
// s.list: what the engine says. s.answer: what Apple does.
const make = (over = {}) => {
  const s = { dir: mkdtempSync(join(tmpdir(), "home-push-")), list: [], reads: 0, posts: [], said: [], at: Date.now(), answer: () => new Response("", { status: 201 }), ...over };
  s.open = (origin = ORIGIN) => makePush({ dir: s.dir, origin, waiting: async () => { s.reads++; return s.list; }, post: async (url, o) => { s.posts.push({ url, ...o }); return s.answer(url); }, now: () => s.at, log: (t) => s.said.push(t) });
  s.push = s.open();
  s.looks = async (n = 2, p = s.push) => { for (let i = 0; i < n; i++) await p.look(); return s.posts.length; };
  return s;
};
const on = async (s, one = sub(), p = s.push) => { p.on(one); await p.look(); return one; }; // the look that the server starts after Turn on

test("the encryption gives the example of RFC 8291", () => {
  const keys = { p256dh: "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", auth: "BTBZMqHH6r4Tts7J_aSIgg" };
  const out = encrypt("When I grow up, I want to be a watermelon", keys, { salt: Buffer.from("DGv6ra1nlYgDCS1FRnbzlw", "base64url"), priv: Buffer.from("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw", "base64url") });
  assert.equal(b64(out), "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN");
});

test("only an address of Apple's push service with keys that work is taken", () => {
  const ok = sub(), form = (o) => new URLSearchParams({ ...ok, ...o });
  assert.deepEqual(subscriptionOf(form()), ok);
  for (const endpoint of ["http://web.push.apple.com/a", "https://127.0.0.1/a", "https://push.apple.com.evil.example/a", "https://evilpush.apple.com.example/", "https://web.push.apple.com:8443/a", "https://u@web.push.apple.com/a", "x"]) assert.equal(subscriptionOf(form({ endpoint })), null, endpoint);
  assert.equal(subscriptionOf(form({ auth: "AA" })), null);
  assert.equal(subscriptionOf(form({ p256dh: "AA" })), null);
  assert.equal(subscriptionOf(form({ p256dh: b64(Buffer.alloc(65, 1)) })), null, "65 bytes that are no key");
});

test("the engine's list: no answer, an older engine and bad text are null; a wrong id or kind is left out", async () => {
  const of = (r) => waitingOf(async () => r)();
  assert.equal(await of({ code: 1, stdout: "" }), null);
  assert.equal(await of({ code: 0, stdout: '{"open":[]}' }), null);
  assert.equal(await of({ code: 0, stdout: "x" }), null);
  assert.equal(await waitingOf(async () => { throw new Error("gone"); })(), null);
  assert.deepEqual(await of({ code: 0, stdout: JSON.stringify({ waiting: [ask(A), ask("../../x"), ask(B, "toString"), null] }) }), [ask(A)]);
});

test("with no device on, the engine is not asked; a device of another address is not this Home's", async () => {
  const s = make({ list: [ask(A)] });
  await s.looks();
  assert.equal(s.reads, 0);
  s.open("https://old.example.ts.net:8802").on(sub());
  await s.looks();
  assert.deepEqual([s.reads, s.posts.length], [0, 0]);
});

test("what waited before Turn on does not ring; a new one rings each device once, after two looks", async () => {
  const s = make({ list: [ask(A)] });
  await on(s, sub("a")); await on(s, sub("b"));
  assert.equal(await s.looks(3), 0);
  s.list = [ask(A), ask(B)];
  assert.equal(await s.looks(1), 0, "one look is not enough: an answer given at once rings nothing");
  assert.equal(await s.looks(1), 2);
  assert.equal(await s.looks(3), 2);
  assert.equal(await s.looks(3, s.open()), 2, "a restart sends no more");
});

test("a question that comes while Home restarts rings after it", async () => {
  const s = make();
  await on(s);
  s.list = [ask(A)];
  assert.equal(await s.looks(2, s.open()), 1);
});

test("Settings gives a device again: it stays on, and what waits is not hidden", async () => {
  const s = make(), one = await on(s);
  s.list = [ask(A)];
  await s.looks(1); s.push.on(one);
  assert.equal(await s.looks(1), 1);
});

test("a read that fails is not an empty list", async () => {
  const s = make();
  await on(s);
  s.list = [ask(A)]; await s.looks(1);
  s.list = null; await s.looks(2);
  assert.equal(s.said.length, 1, "said once");
  s.list = [ask(A)];
  assert.equal(await s.looks(1), 1);
});

test("a question answered between two looks rings nothing", async () => {
  const s = make();
  await on(s);
  s.list = [ask(A)]; await s.looks(1);
  s.list = [];
  assert.equal(await s.looks(2), 0);
});

test("a send that cannot have arrived is tried again; one that may have arrived is not", async () => {
  const fail = (code) => () => { throw Object.assign(new TypeError("fetch failed"), { cause: { code } }); };
  for (const [answer, again] of [[() => new Response("", { status: 503 }), true], [() => new Response("", { status: 429 }), true], [fail("ENOTFOUND"), true], [() => new Response("", { status: 400 }), false], [fail("ECONNRESET"), false]]) {
    const s = make({ answer });
    await on(s);
    s.list = [ask(A)];
    assert.equal(await s.looks(3), again ? 2 : 1, String(answer));
  }
});

test("Apple's 410 takes the device away, and nothing said holds its address", async () => {
  const s = make({ answer: () => new Response('{"reason":"Unregistered"}', { status: 410 }) }), one = await on(s, sub("dead-device"));
  s.list = [ask(A)];
  assert.equal(await s.looks(4), 1);
  assert.equal(await s.push.test(one.endpoint), "gone");
  assert.deepEqual(readdirSync(join(s.dir, "devices")), []);
  s.answer = () => new Response("no\nsuch", { status: 400 });
  await on(s, sub("bad-device")); s.list = [ask(B)]; await s.looks(2);
  assert.deepEqual(s.said, ["push: Apple refused a notification: 400 no such"]);
});

test("Turn off stops the sends", async () => {
  const s = make(), one = await on(s);
  s.push.off(one.endpoint);
  s.list = [ask(A)];
  assert.equal(await s.looks(3), 0);
});

test("a send is signed for Apple's origin, and has no topic", async () => {
  const s = make(), one = await on(s);
  assert.equal(await s.push.test(one.endpoint), "accepted");
  const { headers, url } = s.posts[0], [, token, k] = /^vapid t=(\S+), k=(\S+)$/.exec(headers.authorization), [head, claims, mark] = token.split(".");
  assert.equal(k, s.push.key);
  const point = Buffer.from(k, "base64url"), key = createPublicKey({ format: "jwk", key: { kty: "EC", crv: "P-256", x: b64(point.subarray(1, 33)), y: b64(point.subarray(33)) } });
  assert.ok(verify("sha256", Buffer.from(`${head}.${claims}`), { key, dsaEncoding: "ieee-p1363" }, Buffer.from(mark, "base64url")));
  const c = JSON.parse(Buffer.from(claims, "base64url"));
  assert.equal(c.aud, new URL(url).origin); assert.ok(c.exp * 1000 - Date.now() < 86400000);
  assert.equal(headers.topic, undefined);
});

test("the files are private, the key is kept, and a damaged key is not replaced", async () => {
  const s = make();
  await on(s);
  for (const d of ["", "devices", "sent"]) assert.equal(statSync(join(s.dir, d)).mode & 0o777, 0o700);
  for (const f of ["vapid.json", ...readdirSync(join(s.dir, "devices")).map((x) => "devices/" + x)]) assert.equal(statSync(join(s.dir, f)).mode & 0o777, 0o600);
  assert.equal(s.open().key, s.push.key);
  writeFileSync(join(s.dir, "vapid.json"), "");
  assert.ok(s.open().key, "a first write that was cut off");
  writeFileSync(join(s.dir, "vapid.json"), "{");
  assert.throws(() => s.open());
});

test("a mark is deleted after 7 days, and not while its question still waits", async () => {
  const s = make({ list: [ask(A), ask(B)] });
  await on(s);
  for (const f of readdirSync(join(s.dir, "sent"))) utimesSync(join(s.dir, "sent", f), 1, 1);
  s.list = [ask(A)];
  assert.equal(await s.looks(2), 0);
  assert.deepEqual(readdirSync(join(s.dir, "sent")).map((f) => f.slice(0, 16)), [A]);
  s.list = []; await s.looks(1); s.list = [ask(A)];
  assert.equal(await s.looks(2), 0, "one look without it, after more than 7 days, and it rings no second time");
  rmSync(s.dir, { recursive: true });
});
