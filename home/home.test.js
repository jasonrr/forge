import { test } from "node:test";
import assert from "node:assert/strict";
import { keep, holdReload, refreshPlan, matches, startLabel, homeKey, TOAST_KEY } from "./home.js";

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
test("matches: every word must be in the text; an empty search matches all", () => {
  assert.equal(matches("614 the engine suite fails bug", "engine  FAILS"), true);
  assert.equal(matches("614 the engine suite", "engine relay"), false);
  assert.equal(matches("614 the engine", "#614"), true);
  for (const q of ["", "  ", null]) assert.equal(matches("x", q), true);
});
test("startLabel names the issue", () => {
  assert.equal(startLabel(614), "Start on #614");
  assert.equal(startLabel("614"), "Start on #614");
  assert.equal(startLabel(null), "Start");
  assert.equal(startLabel(undefined), "Start");
});

test("homeKey: moves, acts, and keys that are not Home's", () => {
  const rows = [{ key: "a", lane: "needs" }, { key: "b", lane: "flight" }, { key: "c", lane: "done" }];
  const k = (key, cur, o) => homeKey(key, rows, cur, o);
  for (const [key, cur, to] of [["j", "a", "b"], ["ArrowDown", "a", "b"], ["k", "b", "a"], ["ArrowUp", "b", "a"], ["k", "a", "a"], ["j", "c", "c"], ["Home", "c", "a"], ["End", "a", "c"], ["j", "zz", "b"]]) assert.deepEqual(k(key, cur), { cur: to }, key + " from " + cur);
  assert.deepEqual(k("Enter", "a"), { act: "run" });
  assert.deepEqual(k("Enter", "c"), {});
  assert.deepEqual(k("o", "a"), { act: "open" });
  assert.deepEqual(k("r", "a"), { act: "refresh" });
  assert.deepEqual(k("Escape", "a", { toast: true }), { act: "toast" });
  assert.equal(k("Escape", "a", { toast: false }), null);
  assert.deepEqual(k("j", "a", { held: true }), { cur: "b" });
  for (const key of ["Enter", "o", "r", "Home"]) assert.deepEqual(k(key, "a", { held: true }), {}, key);
  assert.equal(k("x", "a"), null);
  for (const key of ["j", "k", "Enter", "o", "Home", "End", "ArrowDown", "x"]) assert.equal(homeKey(key, [], null), null, key);
  assert.deepEqual(homeKey("r", [], null), { act: "refresh" });
  assert.deepEqual(homeKey("Escape", [], null, { toast: true }), { act: "toast" });
});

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

test("homeKey refuses actions without a current row", () => {
  for (const key of ["Enter", "o"]) for (const cur of [null, "missing"]) assert.equal(homeKey(key, [{ key: "a", lane: "needs" }], cur), null);
});

test("live swaps keep a missing selection until it returns or the person moves", async () => {
  const { readFileSync } = await import("node:fs"), vm = await import("node:vm");
  const src = readFileSync(new URL("./home.js", import.meta.url), "utf8").replaceAll("export ", "");
  const listeners = {}, store = new Map(); let rows, clicks = 0;
  const row = (key) => { let marked = false; return { dataset: { row: key, lane: "needs" }, closest: () => null, classList: { add: () => { marked = true; }, remove: () => { marked = false; } }, get marked() { return marked; }, scrollIntoView() {}, querySelector: () => ({ click: () => clicks++ }) }; };
  rows = [row("a"), row("b")];
  const document = { documentElement: { dataset: {} }, querySelectorAll: (s) => s === "[data-row]" ? rows : s === ".cur" ? rows.filter((r) => r.marked) : [], querySelector: (s) => s === "[data-home]" ? {} : s === ".cur" ? rows.find((r) => r.marked) : null, addEventListener: (t, f) => { listeners[t] = f; } };
  vm.runInNewContext(src, { document, sessionStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) }, setTimeout() {} });
  const key = (key) => listeners.keydown({ key, target: {}, preventDefault() {} });
  assert.equal(rows[0].marked, true); key("End"); assert.equal(store.get("forge.cur"), "b");
  rows = [row("a")]; listeners["forge-swap"](); key("Enter"); key("o"); assert.equal(clicks, 0); assert.equal(rows[0].marked, false);
  rows = [row("a"), row("b")]; listeners["forge-swap"](); assert.equal(rows[1].marked, true);
  rows = [row("a")]; listeners["forge-swap"](); key("Home"); assert.equal(rows[0].marked, true); assert.equal(store.get("forge.cur"), "a");
});
