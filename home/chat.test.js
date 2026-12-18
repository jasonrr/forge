import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const SRC = readFileSync(new URL("./chat.js", import.meta.url), "utf8");

// A small page: elements by id; innerHTML on a created div makes firstElementChild from the id in the html; append adds 100 to the page's height.
const page = ({ top = 0, height = 1000, client = 500, toasts = false, extra = {}, log = false } = {}) => {
  const byId = new Map(), listeners = {}, sc = { scrollTop: top, scrollHeight: height, clientHeight: client };
  const keys = [];
  const so = (h) => (/data-send-off="([^"]*)"/.test(h) ? { sendOff: /data-send-off="([^"]*)"/.exec(h)[1] } : {});
  const el = (id, html = "") => ({ id, dataset: so(html), _h: html, get outerHTML() { return this._h; }, set outerHTML(h) { this._h = h; this.dataset = so(h); }, hidden: false, textContent: "", value: "", children: [],
    append(c) { this.children.push(c); byId.set(c.id, c); sc.scrollHeight += 100; },
    replaceChildren() { for (const c of this.children) byId.delete(c.id); this.children = []; },
    remove() { byId.delete(this.id); } });
  for (const id of ["chat", "queued", "latest", "reconnecting", "said", "posting"]) byId.set(id, el(id));
  byId.get("chat").dataset = { chat: "ab12cd34" };
  if (log) byId.set("log", Object.assign(el("log"), sc, { scrollTop: top }));
  const form = { box: { dataset: {}, placeholder: "Message claude…", disabled: false }, btn: { disabled: false } };
  form.querySelector = (s) => (s === "textarea" ? form.box : form.btn);
  const document = { scrollingElement: sc, querySelector: () => form, querySelectorAll: () => keys, getElementById: (id) => byId.get(id) ?? null,
    createElement: () => ({ set innerHTML(h) { this.firstElementChild = el(/id="([^"]*)"/.exec(h)[1], h); } }),
    addEventListener: (t, fn) => { listeners[t] = fn; } };
  const events = [];
  if (toasts) { document.dispatchEvent = (e) => events.push(e); document.documentElement = { dataset: { toasts: "1" } }; }
  const sources = [], posts = [], reloads = { n: 0 };
  class EventSource { constructor(url) { this.url = url; this.on = {}; this.readyState = 0; sources.push(this); } addEventListener(t, fn) { this.on[t] = fn; } close() { this.readyState = 2; } }
  const fetch = async (url, init) => { posts.push([url, init]); return { json: async () => fetch.answer }; };
  fetch.answer = { ok: true };
  function FormData(f) { return f.fields; }
  vm.runInNewContext(SRC, { document, ...extra, EventSource, location: { search: "?repo=%2Fr&path=%2Fw&tab=chat", reload: () => { reloads.n++; } }, fetch, FormData, URLSearchParams, ...(toasts ? { CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init.detail; } } } : {}) });
  const es = sources[0], send = (p) => es.on.piece({ data: JSON.stringify(p) });
  return { form, keys, byId, sc, es, send, listeners, posts, fetch, reloads, events };
};

test("it opens the stream on the page's own query and the relay the page was drawn for", () => {
  assert.equal(page().es.url, "/chat/events?repo=%2Fr&path=%2Fw&tab=chat&chat=ab12cd34");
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

test("each connection draws the chat from nothing: a reconnect's pieces never land in the boxes of the stream before (#742)", () => {
  const p = page();
  p.es.on.open();
  p.send({ id: "u-1", html: '<div id="u-1">msg13</div>' });
  p.send({ id: "g-1", html: '<div id="g-1">cmd14</div>' });
  p.send({ id: "q-2", html: '<div id="q-2">later</div>' });
  p.es.on.open(); // the stream connected again: the server numbers its pieces from the start, over a later window of events
  assert.deepEqual([p.byId.get("chat").children.length, p.byId.get("queued").children.length, p.byId.get("u-1")], [0, 0, undefined]);
  p.send({ id: "g-1", html: '<div id="g-1">cmd16</div>' });
  p.send({ id: "u-1", html: '<div id="u-1">msg15</div>' });
  assert.deepEqual(p.byId.get("chat").children.map((c) => c.outerHTML), ['<div id="g-1">cmd16</div>', '<div id="u-1">msg15</div>']);
});

test("a form that is still being sent is not sent again (#743)", async () => {
  const p = page(), box = { value: "hello" }, form = { action: "http://h/chat/send", fields: [["text", "hello"]], querySelector: () => box };
  const submit = () => p.listeners.submit({ target: form, preventDefault() {} });
  const first = submit(), second = submit(); // Enter twice while the first post is on its way
  await first; await second;
  assert.equal(p.posts.length, 1);
  await submit();
  assert.equal(p.posts.length, 2);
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
  const q = page();
  q.es.on.gone({ data: '{"changed":true}' });
  assert.equal(q.es.readyState, 2);
  assert.equal(q.byId.get("reconnecting").hidden, false);
  assert.equal(q.byId.get("reconnecting").textContent, "A new chat started on this track. Load the page again.");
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

test("the log box scrolls when it exists", () => {
  const p = page({ log: true, top: 500, height: 1000, client: 500 });
  const log = p.byId.get("log");
  p.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.equal(log.scrollTop, log.scrollHeight);
  assert.equal(p.sc.scrollTop, 500);
});

const key = (p, o) => {
  const sent = { n: 0 }, box = { tagName: "TEXTAREA", value: "hi", form: { requestSubmit: () => sent.n++ } };
  let prevented = 0;
  const ev = { key: "Enter", shiftKey: false, metaKey: false, ctrlKey: false, isComposing: false, target: box, preventDefault: () => prevented++, ...o };
  Object.assign(box, o.box);
  p.listeners.keydown(ev);
  return { sent: sent.n, prevented };
};
const store = (v) => { const m = new Map(v ? [["forge.send", v]] : []); return { getItem: (k) => m.get(k) ?? null, setItem: (k, x) => m.set(k, x), m }; };

test("Enter sends in enter mode, Shift Enter does not, and an empty box never sends", () => {
  const p = page({ extra: { localStorage: store(), matchMedia: () => ({ matches: false }) } });
  assert.deepEqual(key(p, {}), { sent: 1, prevented: 1 });
  assert.deepEqual(key(p, { shiftKey: true }), { sent: 0, prevented: 0 });
  assert.deepEqual(key(p, { isComposing: true }), { sent: 0, prevented: 0 });
  assert.equal(key(p, { box: { value: "  \n " } }).sent, 0);
  assert.equal(key(p, { key: "a" }).sent, 0);
});

test("in mod mode only Cmd or Ctrl Enter sends; a coarse pointer never sends", () => {
  const p = page({ extra: { localStorage: store("mod"), matchMedia: () => ({ matches: false }) } });
  assert.equal(key(p, {}).sent, 0);
  assert.equal(key(p, { metaKey: true }).sent, 1);
  assert.equal(key(p, { ctrlKey: true }).sent, 1);
  const c = page({ extra: { localStorage: store(), matchMedia: () => ({ matches: true }) } });
  assert.equal(key(c, {}).sent, 0);
  assert.equal(key(page(), {}).sent, 1);
});

test("a click on the key toggle stores the other mode and shows only that choice; the stored mode is read at start", () => {
  const ls = store("mod"), mk = (m) => ({ dataset: { k: m }, hidden: false });
  const enter = mk("enter"), mod = mk("mod"), tog = { closest: () => tog };
  const p = page({ extra: { localStorage: ls, matchMedia: () => ({ matches: false }) } });
  p.keys.push(enter, mod);
  p.listeners.click({ target: tog });
  assert.equal(ls.m.get("forge.send"), "enter");
  assert.deepEqual([enter.hidden, mod.hidden], [false, true]);
  p.listeners.click({ target: { closest: () => null } });
  assert.equal(key(p, {}).sent, 1);
  p.listeners.click({ target: tog });
  assert.equal(ls.m.get("forge.send"), "mod");
  assert.equal(key(p, {}).sent, 0);
});

test("a redrawn group stays open", () => {
  const p = page();
  const old = { id: "g-1", open: true, set outerHTML(h) { p.byId.set("g-1", { id: "g-1", open: false, outerHTML: h }); } };
  p.byId.set("g-1", old);
  p.send({ id: "g-1", html: '<details id="g-1">x</details>' });
  assert.equal(p.byId.get("g-1").open, true);
});

test("a terminal chat's status piece turns Send off with its reason, and on again; a relay's changes nothing", () => {
  const p = page(), { box, btn } = p.form;
  p.send({ id: "status", html: '<div id="status" data-send-off="A dialog is open.">x</div>' });
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [true, true, "A dialog is open."]);
  p.send({ id: "status", html: '<div id="status" data-send-off="">x</div>' });
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [false, false, "Message claude…"]);
  p.send({ id: "status", html: '<div id="status" data-send-off="y">x</div>' });
  p.send({ id: "status", html: '<div id="status">relay</div>' });
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [true, true, "y"]);
});

test("Send turning on puts back the placeholder the server drew in data-ph, not the reason it was drawn with", () => {
  const p = page(), { box } = p.form;
  box.dataset.ph = "Message claude…";
  box.placeholder = "A dialog is open.";
  p.send({ id: "status", html: '<div id="status" data-send-off="">x</div>' });
  assert.equal(box.placeholder, "Message claude…");
});

test("a send says Sending… at once and holds the box and the button until the post answers", async () => {
  const p = page(), box = { value: "hello", readOnly: false }, btn = { disabled: false }, sign = p.byId.get("posting");
  sign.hidden = true;
  const form = { action: "http://h/chat/send", fields: [["text", "hello"]], querySelector: (s) => (s === "textarea" ? box : btn) };
  const sent = p.listeners.submit({ target: form, preventDefault() {} });
  assert.deepEqual([sign.hidden, box.readOnly, btn.disabled, box.value], [false, true, true, "hello"]); // the post is on its way
  await sent;
  assert.deepEqual([sign.hidden, box.readOnly, btn.disabled, box.value], [true, false, false, ""]);
  p.fetch.answer = { ok: false, said: "Not sent." };
  box.value = "again";
  await p.listeners.submit({ target: form, preventDefault() {} });
  assert.deepEqual([sign.hidden, box.readOnly, btn.disabled, box.value], [true, false, false, "again"]); // a refusal gives the box back with its text
});

test("a status piece that comes during a send does not turn the button on again", async () => {
  const p = page();
  p.byId.set("status", { id: "status", dataset: { sendOff: "" }, outerHTML: "" });
  const sent = p.listeners.submit({ target: Object.assign(p.form, { action: "http://h/chat/send", fields: [] }), preventDefault() {} });
  p.send({ id: "status", html: '<div id="status" data-send-off=""></div>' });
  assert.equal(p.form.btn.disabled, true);
  await sent;
  assert.equal(p.form.btn.disabled, false);
});
