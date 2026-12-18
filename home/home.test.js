import { test } from "node:test";
import assert from "node:assert/strict";
import { keep, holdReload, refreshPlan, TOAST_KEY } from "./home.js";

const t = (title, sticky = true, text = "") => ({ tone: "stop", title, text, sticky, key: title + text });

test("keep: a sticky toast is kept, a non-sticky one is not", () => {
  assert.deepEqual(keep([], [t("a"), t("b", false)], null).map((x) => x.key), ["a"]);
});
test("keep: the same key is kept once", () => {
  assert.equal(keep([t("a")], [t("a"), t("a")], null).length, 1);
});
test("keep: a closed key is gone", () => {
  assert.deepEqual(keep([t("a"), t("b")], [t("c")], "a").map((x) => x.key), ["b", "c"]);
});
test("keep: stored that is not an array counts as empty", () => {
  for (const s of [null, undefined, "x", {}]) assert.deepEqual(keep(s, [t("a")], null).map((x) => x.key), ["a"]);
});
test("holdReload: a reply that is open or holds text stops the reload", () => {
  assert.equal(holdReload(false, false), false);
  assert.equal(holdReload(true, false), true);
  assert.equal(holdReload(false, true), true);
  assert.equal(holdReload(false, false, true), true); // a live stream does the swapping: no reload
});
test("refreshPlan: seconds and the address to load, or the same address", () => {
  assert.deepEqual(refreshPlan("60;url=/?repo=%2Fr&auto=1"), { ms: 60000, url: "/?repo=%2Fr&auto=1" });
  assert.deepEqual(refreshPlan("60"), { ms: 60000, url: null });
  assert.equal(refreshPlan("x"), null);
  assert.equal(refreshPlan(null), null);
});
test("the key of the store", () => assert.equal(TOAST_KEY, "forge.toasts"));
test("document submit retains edits on failures, duplicate submits, and newer typing", async () => {
  const { readFileSync } = await import("node:fs");
  const vm = await import("node:vm");
  const src = readFileSync(new URL("./home.js", import.meta.url), "utf8").replaceAll("export ", "");
  const listeners = {}, events = [], navigated = [], fields = { text: { value: "mine" }, base: { value: "base" }, file: { value: "d.md" }, repo: { value: "a b&é" }, track: { value: "/w a&é" }, tab: { value: "design" } }, button = { disabled: false };
  const form = { matches: (s) => s === ".docedit", querySelector: (s) => s === "button.primary" ? button : fields[/name=([^\]]+)/.exec(s)?.[1]], action: "/doc" };
  const document = { documentElement: { dataset: {} }, querySelectorAll: () => [], querySelector: () => null, addEventListener: (t, f) => { listeners[t] = f; }, dispatchEvent: (e) => events.push(e) };
  let resolve, calls = 0, answer = () => new Promise((r) => { resolve = r; });
  const fetch = () => { calls++; return answer(); };
  class FormData { constructor() { return Object.entries(fields).map(([k, v]) => [k, v.value.replaceAll("\n", "\r\n")]); } }
  class CustomEvent { constructor(type, init) { this.type = type; this.detail = init.detail; } }
  vm.runInNewContext(src, { document, sessionStorage: { getItem: () => null, setItem() {} }, location: { assign: (s) => navigated.push(s) }, fetch, FormData, URLSearchParams, CustomEvent, TextEncoder, setTimeout() {} });
  const submit = () => listeners.submit({ target: form, preventDefault() {} });
  let p = submit(); await submit(); assert.equal(calls, 1); assert.equal(button.disabled, true);
  resolve({ ok: false, status: 413 }); await p; assert.equal(button.disabled, false); assert.equal(fields.text.value, "mine");
  answer = async () => { throw Error("offline"); }; await submit(); assert.equal(fields.text.value, "mine");
  answer = async () => ({ ok: true, json: async () => ({ ok: false, said: "refused" }) }); await submit(); assert.equal(fields.text.value, "mine");
  answer = () => new Promise((r) => { resolve = r; }); p = submit(); fields.text.value = "newer\nline"; resolve({ ok: true, json: async () => ({ ok: true, said: "Saved. Recovery: /tmp/previous.md", location: "/track?repo=a%20b%26%C3%A9&path=%2Fw%20a%26%C3%A9&tab=design" }) }); await p;
  assert.equal(navigated.length, 0); assert.equal(fields.base.value, "mine"); assert.equal(fields.file.value, "d.md"); assert.match(events.at(-1).detail.text, /Recovery: \/tmp\/previous.md/);
  answer = async () => ({ ok: true, json: async () => ({ ok: true, said: "Saved. Recovery: /tmp/previous.md", location: "/track?repo=a%20b%26%C3%A9&path=%2Fw%20a%26%C3%A9&tab=design" }) }); await submit(); assert.deepEqual(navigated, ["/track?repo=a+b%26%C3%A9&path=%2Fw+a%26%C3%A9&tab=design"]);
  answer = async () => ({ ok: true, json: async () => ({ ok: true, said: "Saved. Recovery: /tmp/previous.md", location: "https://evil.example/" }) }); await submit();
  assert.equal(navigated.length, 1);
  assert.match(events.at(-1).detail.text, /Recovery: \/tmp\/previous.md/);
  assert.ok(events.length >= 4);
});
