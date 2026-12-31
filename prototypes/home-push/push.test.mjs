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
