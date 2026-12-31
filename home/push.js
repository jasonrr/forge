// Notifications: Declarative Web Push with node:crypto only. Design: docs/decisions/2026-12-31-home-notifications.md; the lock's rules for it: home/docs/server-and-safety.md.
import { createCipheriv, createECDH, createHash, createPrivateKey, generateKeyPairSync, hkdfSync, randomBytes, sign } from "node:crypto";
import { chmodSync, lstatSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const raw = (s) => Buffer.from(String(s ?? ""), "base64url"), b64 = (b) => Buffer.from(b).toString("base64url");
export const ID = /^[0-9a-f]{16}$/; // it names a file and stands in an address
const BODY = { question: "A question is waiting.", permission: "A permission request is waiting.", wait: "An agent is waiting for you.", merge: "A pull request is ready to merge." };
const EVERY = 10000, KEPT = 7 * 86400000;
// The connection was never made, so nothing can have arrived.
const UNSENT = new Set(["ENOTFOUND", "EAI_AGAIN", "ECONNREFUSED", "ENETUNREACH", "ENETDOWN", "EHOSTUNREACH", "EHOSTDOWN", "EADDRNOTAVAIL", "UND_ERR_CONNECT_TIMEOUT"]);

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

// What a browser may register: an address of Apple's push service and keys that work. Else null.
export function subscriptionOf(form) {
  const endpoint = form.get("endpoint") ?? "", p256dh = form.get("p256dh"), auth = form.get("auth");
  let url;
  try { url = new URL(endpoint); } catch { return null; }
  if (url.protocol !== "https:" || !url.hostname.endsWith(".push.apple.com") || url.port || url.username || raw(auth).length !== 16 || raw(p256dh).length !== 65) return null;
  try { encrypt("", { p256dh, auth }); } catch { return null; } // 65 bytes that are no point of the curve
  return { endpoint, p256dh, auth };
}

// All that leaves this machine: fixed words, and Home's address with the id.
const messageOf = (title, body, navigate) => JSON.stringify({ web_push: 8030, notification: { title, body, navigate } });

// What waits for the person, from the engine: [{ id, kind, run_card, request }], or null when Home cannot tell (no answer, or an older engine).
export const waitingOf = (exec) => async () => {
  const r = await exec("muster", ["decisions", "list", "--json"], { timeout: 20000 }).catch(() => null);
  if (r?.code !== 0) return null;
  try {
    const { waiting } = JSON.parse(r.stdout);
    return Array.isArray(waiting) ? waiting.filter((w) => ID.test(w?.id) && Object.hasOwn(BODY, w.kind)) : null;
  } catch { return null; }
};

// dir: Home's own folder. origin: the address that the devices open. waiting: waitingOf. A device file names the origin it was turned on at, and a Home sends only to its own.
export function makePush({ dir, origin, waiting, post = fetch, now = Date.now, log = (text) => process.stderr.write(text + "\n") }) {
  const devices = join(dir, "devices"), sent = join(dir, "sent"), keyFile = join(dir, "vapid.json");
  for (const d of [dir, devices, sent]) {
    mkdirSync(d, { recursive: true, mode: 0o700 });
    const info = lstatSync(d);
    if (!info.isDirectory() || info.uid !== process.getuid()) throw new Error(`${d} is not Home's own folder`);
    if (info.mode & 0o077) chmodSync(d, 0o700);
  }
  const readKey = () => JSON.parse(readFileSync(keyFile, "utf8"));
  let jwk;
  try { jwk = readKey(); } catch (e) {
    if (e.code !== "ENOENT" && statSync(keyFile).size) throw e; // a new key would lose every device: a damaged one is said, not replaced
    if (e.code !== "ENOENT") rmSync(keyFile); // empty: the first write was cut off, so no device has it
    try { writeFileSync(keyFile, JSON.stringify(generateKeyPairSync("ec", { namedCurve: "prime256v1" }).privateKey.export({ format: "jwk" })), { mode: 0o600, flag: "wx" }); } catch (w) { if (w.code !== "EEXIST") throw w; }
    jwk = readKey();
  }
  const privateKey = createPrivateKey({ key: jwk, format: "jwk" }), key = b64(Buffer.concat([Buffer.from([4]), raw(jwk.x), raw(jwk.y)]));
  const tokens = new Map(); // Apple: a new token at most once an hour, and one that ends within a day
  const tokenOf = (aud) => {
    const kept = tokens.get(aud), s = Math.floor(now() / 1000);
    if (kept && s - kept.at < 6 * 3600) return kept.token;
    const text = [{ typ: "JWT", alg: "ES256" }, { aud, exp: s + 12 * 3600, sub: "mailto:push@example.com" }].map((x) => b64(JSON.stringify(x))).join(".");
    const token = `${text}.${b64(sign("sha256", Buffer.from(text), { key: privateKey, dsaEncoding: "ieee-p1363" }))}`;
    tokens.set(aud, { at: s, token });
    return token;
  };
  const deviceOf = (endpoint) => createHash("sha256").update(`${origin}\n${endpoint}`).digest("hex").slice(0, 16), fileOf = (device) => join(devices, `${device}.json`);
  const deviceAt = (device) => { try { return { device, ...JSON.parse(readFileSync(fileOf(device), "utf8")) }; } catch { return null; } };
  const mine = () => readdirSync(devices).filter((f) => f.endsWith(".json")).map((f) => deviceAt(f.slice(0, -5))).filter((d) => d?.origin === origin);
  const keep = ({ device, ...d }) => writeFileSync(fileOf(device), JSON.stringify(d), { mode: 0o600 });
  const drop = (device) => rmSync(fileOf(device), { force: true });
  // One message to one device: accepted, refused, unsent (nothing can have arrived) or unknown.
  const deliver = async ({ device, ...sub }, message) => {
    try {
      const r = await post(sub.endpoint, { method: "POST", redirect: "error", signal: AbortSignal.timeout(20000), body: encrypt(message, sub),
        headers: { authorization: `vapid t=${tokenOf(new URL(sub.endpoint).origin)}, k=${key}`, "content-encoding": "aes128gcm", "content-type": "application/octet-stream", ttl: "86400", urgency: "high" } });
      if (r.ok) return "accepted";
      if (r.status === 404 || r.status === 410) { drop(device); return "gone"; }
      log(`push: Apple refused a notification: ${r.status} ${(await r.text().catch(() => "")).replace(/[^\x20-\x7e]/g, " ").slice(0, 120)}`);
      return r.status === 429 || r.status >= 500 ? "unsent" : "refused";
    } catch (e) {
      const code = e?.cause?.code ?? e?.name;
      log(`push: a notification was not sent: ${code}`);
      return UNSENT.has(code) ? "unsent" : "unknown";
    }
  };
  const mark = (id, device) => { try { writeFileSync(join(sent, `${id}-${device}`), "", { flag: "wx", mode: 0o600 }); return true; } catch (e) { if (e.code === "EEXIST") return false; throw e; } };
  const tell = async (w, d) => {
    if (!mark(w.id, d.device)) return; // before the send: a crash can lose one, and never repeats one
    if (await deliver(d, messageOf("Forge needs you", BODY[w.kind], `${origin}/request?id=${w.id}`)) === "unsent") rmSync(join(sent, `${w.id}-${d.device}`), { force: true }); // the next look tries again
  };
  let before = new Set(), looking = null, timer = null, blind = false;
  const look = async () => {
    if (!mine().length) { before = new Set(); return; } // no device: the engine is not asked
    const found = await waiting();
    if (!found && !blind) log("push: the engine does not say what waits: no notification is sent until it does");
    blind = !found;
    if (blind) return;
    const due = found.filter((w) => before.has(w.id)); // two looks in a row: an answer given at once rings nothing
    const ids = new Set(found.map((w) => w.id));
    before = ids;
    const all = mine(); // read again: one can have been turned on or off meanwhile
    for (const d of all.filter((x) => x.fresh)) { for (const id of ids) mark(id, d.device); const { fresh: _, ...rest } = d; keep(rest); } // what waited before the device was turned on
    for (const f of readdirSync(sent)) { // the 7 days begin when the engine last named it, so one look without it deletes nothing
      const file = join(sent, f), age = now() - (statSync(file, { throwIfNoEntry: false })?.mtimeMs ?? now());
      if (ids.has(f.slice(0, 16))) { if (age > KEPT / 7) try { utimesSync(file, now() / 1000, now() / 1000); } catch (e) { if (e.code !== "ENOENT") throw e; } }
      else if (age > KEPT) rmSync(file, { force: true });
    }
    await Promise.all(all.flatMap((d) => due.map((w) => tell(w, d))));
  };
  // One look at a time. A failure is said and the next look goes on.
  const run = () => (looking ??= look().catch((e) => log(`push: ${e?.message ?? e}`)).finally(() => { looking = null; }));
  return {
    key, origin, look: run,
    on(sub) { const device = deviceOf(sub.endpoint), was = deviceAt(device); keep({ device, ...sub, origin, ...(!was || was.fresh ? { fresh: true } : {}) }); },
    off(endpoint) { drop(deviceOf(endpoint)); },
    async test(endpoint) { const d = deviceAt(deviceOf(endpoint)); return d ? deliver(d, messageOf("Forge", "Notifications work on this device.", `${origin}/`)) : "gone"; },
    start(every = EVERY) { timer ??= setInterval(run, every); timer.unref(); },
    stop() { clearInterval(timer); timer = null; },
  };
}
