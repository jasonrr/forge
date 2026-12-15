import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const SRC = readFileSync(new URL("./chat.js", import.meta.url), "utf8");

// A small page: elements by id; innerHTML on a created div makes firstElementChild from the id in the html; append adds 100 to the page's height.
const page = ({ top = 0, height = 1000, client = 500, toasts = false } = {}) => {
  const byId = new Map(), listeners = {}, sc = { scrollTop: top, scrollHeight: height, clientHeight: client };
  const el = (id, html = "") => ({ id, outerHTML: html, hidden: false, textContent: "", value: "", children: [],
    append(c) { this.children.push(c); byId.set(c.id, c); sc.scrollHeight += 100; },
    remove() { byId.delete(this.id); } });
  for (const id of ["chat", "queued", "latest", "reconnecting", "said"]) byId.set(id, el(id));
  const document = { scrollingElement: sc, getElementById: (id) => byId.get(id) ?? null,
    createElement: () => ({ set innerHTML(h) { this.firstElementChild = el(/id="([^"]*)"/.exec(h)[1], h); } }),
    addEventListener: (t, fn) => { listeners[t] = fn; } };
  const events = [];
  if (toasts) { document.dispatchEvent = (e) => events.push(e); document.documentElement = { dataset: { toasts: "1" } }; }
  const sources = [], posts = [], reloads = { n: 0 };
  class EventSource { constructor(url) { this.url = url; this.on = {}; this.readyState = 0; sources.push(this); } addEventListener(t, fn) { this.on[t] = fn; } close() { this.readyState = 2; } }
  const fetch = async (url, init) => { posts.push([url, init]); return { json: async () => fetch.answer }; };
  fetch.answer = { ok: true };
  function FormData(f) { return f.fields; }
  vm.runInNewContext(SRC, { document, EventSource, location: { search: "?repo=%2Fr&path=%2Fw&tab=chat", reload: () => { reloads.n++; } }, fetch, FormData, URLSearchParams, ...(toasts ? { CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init.detail; } } } : {}) });
  const es = sources[0], send = (p) => es.on.piece({ data: JSON.stringify(p) });
  return { byId, sc, es, send, listeners, posts, fetch, reloads, events };
};

test("it opens the stream on the page's own query", () => {
  assert.equal(page().es.url, "/chat/events?repo=%2Fr&path=%2Fw&tab=chat");
});

test("a new id is appended to #chat, a known id replaces its element, empty html removes it", () => {
  const p = page();
  p.send({ id: "m-1", html: '<div id="m-1">one</div>' });
  assert.equal(p.byId.get("chat").children.length, 1);
  p.send({ id: "m-1", html: '<div id="m-1">two</div>' });
  assert.equal(p.byId.get("chat").children.length, 1);
  assert.equal(p.byId.get("m-1").outerHTML, '<div id="m-1">two</div>');
  p.send({ id: "m-1", html: "" });
  assert.equal(p.byId.get("m-1"), undefined);
  p.send({ id: "q-4", html: '<div id="q-4">later</div>' });
  assert.equal(p.byId.get("queued").children.length, 1);
  assert.equal(p.byId.get("chat").children.length, 1);
});

test("a reader at the bottom stays there; one who scrolled up does not move and gets the jump button", () => {
  const down = page({ top: 500, height: 1000, client: 500 });
  down.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.equal(down.sc.scrollTop, down.sc.scrollHeight);
  assert.equal(down.byId.get("latest").hidden, true);
  const up = page({ top: 100, height: 1000, client: 500 });
  up.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.equal(up.sc.scrollTop, 100);
  assert.equal(up.byId.get("latest").hidden, false);
  up.byId.get("latest").onclick();
  assert.equal(up.sc.scrollTop, up.sc.scrollHeight);
  assert.equal(up.byId.get("latest").hidden, true);
});

test("an error on the stream shows Reconnecting, and the next piece hides it", () => {
  const p = page();
  p.es.on.error();
  assert.equal(p.byId.get("reconnecting").hidden, false);
  p.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.equal(p.byId.get("reconnecting").hidden, true);
});

test("a chat form is sent with fetch and clears its text; a refusal shows its words; End session stays a plain form", async () => {
  const p = page(), box = { value: "hello" };
  const form = (action) => ({ action, fields: [["text", "hello"]], querySelector: () => box });
  let prevented = 0;
  const submit = (f) => p.listeners.submit({ target: f, preventDefault() { prevented++; } });
  await submit(form("http://h/chat/send"));
  assert.equal(prevented, 1);
  const [url, init] = p.posts[0];
  assert.equal(url, "http://h/chat/send");
  assert.equal(init.method, "POST");
  assert.equal(init.headers.accept, "application/json");
  assert.equal(String(init.body), "text=hello");
  assert.equal(box.value, "");
  p.fetch.answer = { ok: false, said: "Not sent." };
  box.value = "again";
  await submit(form("http://h/chat/send"));
  assert.equal(box.value, "again");
  assert.equal(p.byId.get("said").textContent, "Not sent.");
  assert.equal(p.byId.get("said").hidden, false);
  await submit(form("http://h/chat/end"));
  assert.equal(prevented, 2);
  assert.equal(p.posts.length, 2);
});

test("a refused send also dispatches forge-toast, and #said hides only when home.js has run", async () => {
  const p = page({ toasts: true });
  p.fetch.answer = { ok: false, said: "No pane." };
  await p.listeners.submit({ target: { action: "http://h/chat/send", fields: [], querySelector: () => null }, preventDefault() {} });
  assert.equal(JSON.stringify(p.events.map((e) => [e.type, e.detail])), JSON.stringify([["forge-toast", { tone: "stop", title: "That did not run", text: "No pane.", sticky: true }]]));
  assert.equal(p.byId.get("said").hidden, true);
});

test("gone closes the stream and hides Reconnecting, so the browser stops asking", () => {
  const p = page();
  p.es.on.error();
  p.es.on.gone({ data: "{}" });
  assert.equal(p.es.readyState, 2);
  assert.equal(p.byId.get("reconnecting").hidden, true);
});

test("an error that leaves the stream closed says so in true words; one that is still connecting says Reconnecting", () => {
  const p = page(), r = p.byId.get("reconnecting");
  p.es.readyState = 0;
  p.es.on.error();
  assert.match(r.textContent, /Reconnecting/);
  p.es.readyState = 2; // a 403, 404 or 429 answer closes the source for good
  p.es.on.error();
  assert.equal(r.hidden, false);
  assert.match(r.textContent, /not connected\. Load the page again/);
});

test("a Restart that worked loads the page again; one that failed, or another form, does not", async () => {
  const p = page(), box = { value: "" };
  const submit = (action) => p.listeners.submit({ target: { action, fields: [], querySelector: () => box }, preventDefault() {} });
  await submit("http://h/chat/send");
  p.fetch.answer = { ok: false, said: "No." };
  await submit("http://h/chat/restart");
  assert.equal(p.reloads.n, 0);
  p.fetch.answer = { ok: true };
  await submit("http://h/chat/restart");
  assert.equal(p.reloads.n, 1);
});
