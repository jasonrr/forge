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
