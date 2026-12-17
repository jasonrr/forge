import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const SRC = readFileSync(new URL("./live.js", import.meta.url), "utf8");
const SCROLLERS = ".tpane, .twork, [data-scroll]";
const tick = () => new Promise((r) => setTimeout(r, 0));

// A fake element: lists answers querySelectorAll by selector; after runs when innerHTML is set (the new children).
const el = (o = {}) => ({ innerHTML: "", scrollTop: 0, hidden: false, open: false, value: "", type: "text", lists: {}, listeners: {},
  hasAttribute: () => false, addEventListener(t, fn) { this.listeners[t] = fn; }, querySelectorAll(s) { return this.lists[s] ?? []; },
  set html(v) { this.innerHTML = v; this.after?.(); }, ...o });

// A page at /track?...; tag: has the forge-events meta; fields: what querySelectorAll("input, textarea") gives.
const page = ({ tag = true, search = "?repo=%2Fr&path=%2Fw&tab=plan", fields = [], replyOpen = false, picking = false, keep = false, respond, unknown = false } = {}) => {
  const main = el({ innerHTML: "old" }), rail = el({ innerHTML: "old rail" }), tabs = el({ innerHTML: "old tabs" }), newdata = el({ hidden: true });
  const warning = el({ hidden: true }), freshWarning = el({ hidden: false, innerHTML: "restart" });
  const fresh = { title: "New title", main: el({ innerHTML: "new" }), rail: el({ innerHTML: "new rail" }), tabs: el({ innerHTML: "new tabs" }) };
  const freshDoc = { title: fresh.title, querySelector: (s) => ({ "[data-code-warning]": freshWarning, main: fresh.main, "aside.rail": fresh.rail, "nav.tabs": fresh.tabs, "meta[name=forge-count][content=unknown]": unknown ? {} : null })[s] ?? null };
  const live = {}, events = [], doc = { activeElement: null, dispatchEvent: (e) => { events.push(e.type); }, title: "Old", documentElement: { dataset: {} }, mine: { main, rail, tabs },
    querySelector: (s) => ({ "meta[name=forge-events]": tag ? { content: "/events?at=track" } : null, "details.reply[open]": replyOpen ? {} : null, "details.menu.pick[open]": picking ? {} : null, "[data-keep]": keep ? {} : null,
      "[data-code-warning]": warning, main, "aside.rail": rail, "nav.tabs": tabs })[s] ?? null,
    querySelectorAll: (s) => (s === "input, textarea" ? fields : []), getElementById: (id) => (id === "newdata" ? newdata : null) };
  const sources = [], fetches = [], reloads = { n: 0 }, asked = [];
  class EventSource { constructor(url) { this.url = url; this.on = {}; this.readyState = 0; sources.push(this); } addEventListener(t, fn) { this.on[t] = fn; } }
  const path = "/track";
  const fetch = async (url, init) => { fetches.push([String(url), init]); return respond ? respond(url) : { ok: true, url: "http://h" + path + "?x=1", text: async () => "<html>" }; };
  class DOMParser { parseFromString() { return freshDoc; } }
  const location = { href: "http://h" + path + search, search, pathname: path, reload: () => { reloads.n++; } };
  vm.runInNewContext(SRC, { document: doc, EventSource, fetch, DOMParser, location, URL, URLSearchParams, confirm: (m) => { asked.push(m); return page.answer; }, Event: class { constructor(type) { this.type = type; } } });
  return { events, doc, main, rail, tabs, newdata, warning, fresh, es: sources[0], sources, fetches, reloads, asked, live };
};
page.answer = true;
const changed = (p) => p.es.on.changed({});

test("with the tag an EventSource opens on the tag's address; with none, none does", () => {
  const p = page();
  assert.equal(p.sources.length, 1);
  assert.equal(p.es.url, "/events?at=track");
  assert.equal(page({ tag: false }).sources.length, 0);
});

test("open sets dataset.live; a closed-for-good error removes it, a plain error does not", () => {
  const p = page();
  p.es.on.open();
  assert.equal(p.doc.documentElement.dataset.live, "1");
  p.es.readyState = 0; p.es.on.error();
  assert.equal(p.doc.documentElement.dataset.live, "1");
  p.es.readyState = 2; p.es.on.error();
  assert.equal("live" in p.doc.documentElement.dataset, false);
});

test("reopening refreshes without a changed event and preserves a busy field", async () => {
  const p = page({ fields: [el({ value: "draft" })] });
  p.es.on.open();
  assert.equal(p.fetches.length, 0);
  p.es.on.open(); await tick();
  assert.equal(p.fetches.length, 1);
  assert.equal(p.main.innerHTML, "old");
  assert.equal(p.newdata.hidden, false);
  p.es.on.open(); await tick();
  assert.equal(p.fetches.length, 2);
});

test("reopens during a fetch coalesce into one additional fetch", async () => {
  let release;
  const gate = new Promise((r) => { release = r; });
  const p = page({ respond: async () => { await gate; return { ok: true, url: "http://h/track", text: async () => "" }; } });
  p.es.on.open(); changed(p); p.es.on.open(); p.es.on.open();
  assert.equal(p.fetches.length, 1);
  release(); await tick(); await tick();
  assert.equal(p.fetches.length, 2);
});

test("changed with no busy field fetches the page's address with auto=1 and replaces main", async () => {
  const p = page();
  await changed(p); await tick();
  assert.equal(p.fetches.length, 1);
  const u = new URL(p.fetches[0][0]);
  assert.equal(u.pathname, "/track"); assert.equal(u.searchParams.get("auto"), "1"); assert.equal(u.searchParams.get("tab"), "plan");
  assert.equal(p.main.innerHTML, "new");
  assert.equal(p.doc.title, "New title");
  assert.equal(p.reloads.n, 0);
});

test("a busy page swaps nothing and shows the New data pill", async () => {
  const focused = el({ value: "" }), cases = {
    "a focused empty field": () => page({ fields: [focused] }),
    "an unfocused field with text": () => page({ fields: [el({ value: "x" })] }),
    "an open details.reply": () => page({ replyOpen: true }),
    "an open or picked agent menu": () => page({ picking: true }),
  };
  for (const [name, mk] of Object.entries(cases)) {
    const p = mk();
    if (name.startsWith("a focused")) p.doc.activeElement = focused;
    await changed(p); await tick();
    assert.equal(p.fetches.length, 1, name);
    assert.equal(p.main.innerHTML, "old", name);
    assert.equal(p.newdata.hidden, false, name);
    assert.equal(p.doc.title, "New title", name);
  }
  for (const [name, f] of Object.entries({ "an unfocused empty field": el(), "a ticked checkbox": el({ type: "checkbox", value: "on" }), "a hidden input with a value": el({ type: "hidden", value: "v" }), "a field with the hidden attribute": el({ value: "v", hasAttribute: (n) => n === "hidden" }) })) {
    const p = page({ fields: [f] });
    await changed(p); await tick();
    assert.equal(p.fetches.length, 1, name);
  }
});

test("an unknown count keeps the last title; a swap fires forge-swap once", async () => {
  const u = page({ unknown: true });
  await changed(u); await tick();
  assert.equal(u.main.innerHTML, "new");
  assert.equal(u.doc.title, "Old");
  const p = page();
  await changed(p); await tick();
  assert.deepEqual(p.events, ["forge-swap"]);
});

test("a click on #newdata swaps and hides it; with [data-keep] and a no from confirm nothing is fetched", async () => {
  const p = page({ replyOpen: true });
  await changed(p); await tick();
  assert.equal(p.newdata.hidden, false);
  await p.newdata.listeners.click(); await tick();
  assert.equal(p.fetches.length, 2); // one for the held changed, one for the click
  assert.equal(p.newdata.hidden, true);
  assert.equal(p.main.innerHTML, "new");
  const k = page({ keep: true, replyOpen: true });
  page.answer = false;
  await k.newdata.listeners.click(); await tick();
  page.answer = true;
  assert.equal(k.asked.length, 1);
  assert.equal(k.fetches.length, 0);
});

test("the second and third details that were open are open after a swap", async () => {
  const p = page(), ds = [el(), el({ open: true }), el({ open: true })];
  p.main.lists.details = ds;
  p.main.after = () => { p.main.lists = { details: [el(), el(), el()] }; };
  await changed(p); await tick();
  assert.deepEqual(p.main.lists.details.map((d) => d.open), [false, true, true]);
});

test("a .tpane scrolled to 120 is at 120 after a swap", async () => {
  const p = page();
  p.main.lists[SCROLLERS] = [el({ scrollTop: 120 })];
  p.main.scrollTop = 7;
  p.main.after = () => { p.main.scrollTop = 0; p.main.lists = { [SCROLLERS]: [el()] }; };
  await changed(p); await tick();
  assert.equal(p.main.lists[SCROLLERS][0].scrollTop, 120);
  assert.equal(p.main.scrollTop, 7);
});

test("on the Chat tab main is kept and the rail and the tab bar are swapped", async () => {
  const p = page({ search: "?repo=%2Fr&path=%2Fw&tab=chat" });
  await changed(p); await tick();
  assert.equal(p.main.innerHTML, "old");
  assert.equal(p.rail.innerHTML, "new rail");
  assert.equal(p.tabs.innerHTML, "new tabs");
});

test("a failed fetch, a response that is not ok and a redirect to another path each reload the page", async () => {
  const bad = {
    "a throw": () => { throw new Error("down"); },
    "not ok": () => ({ ok: false, url: "http://h/track", text: async () => "" }),
    "another path": () => ({ ok: true, url: "http://h/?gone=1", text: async () => "" }),
  };
  for (const [name, respond] of Object.entries(bad)) {
    const p = page({ respond });
    await changed(p); await tick();
    assert.equal(p.reloads.n, 1, name);
    assert.equal(p.main.innerHTML, "old", name);
  }
});

test("two changed events during one slow fetch give two fetches, never three", async () => {
  let release;
  const gate = new Promise((r) => { release = r; });
  const p = page({ respond: async () => { await gate; return { ok: true, url: "http://h/track", text: async () => "" }; } });
  changed(p); changed(p); changed(p);
  await tick();
  assert.equal(p.fetches.length, 1);
  release(); await tick(); await tick(); await tick();
  assert.equal(p.fetches.length, 2);
});

test("typing that begins during the fetch holds the swap and shows the pill", async () => {
  const f = el({ value: "" }); let p;
  p = page({ fields: [f], respond: async () => { p.doc.activeElement = f; return { ok: true, url: "http://h/track?x=1", text: async () => "<html>" }; } });
  await changed(p); await tick(); await tick();
  assert.equal(p.fetches.length, 1);
  assert.equal(p.main.innerHTML, "old");
  assert.equal(p.newdata.hidden, false);
});

test("a failed fetch while a field is being typed in shows the pill and does not reload", async () => {
  const f = el({ value: "" }); let p;
  p = page({ fields: [f], respond: async () => { p.doc.activeElement = f; return { ok: false, url: "http://h/track", text: async () => "" }; } });
  await changed(p); await tick(); await tick();
  assert.equal(p.reloads.n, 0);
  assert.equal(p.newdata.hidden, false);
});

test("a busy chat receives the code warning without losing its draft", async () => {
  const field = el({ value: "draft" }), p = page({ search: "?tab=chat", fields: [field] });
  changed(p); await tick();
  assert.equal(p.warning.hidden, false);
  assert.equal(p.warning.innerHTML, "restart");
  assert.equal(field.value, "draft");
  assert.equal(p.rail.innerHTML, "old rail");
});
