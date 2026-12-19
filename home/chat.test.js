import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";
import { settle, unanswered } from "./app/logic.js";
import { Chat } from "./app/chat.js";
import { html, render } from "./vendor/htm-preact.mjs";

// The script runs in node:vm, so each page has its own globals and its own module state. Its imports are put in by hand.
const SRC = readFileSync(new URL("./app/chat.js", import.meta.url), "utf8").replace(/^import .*$/gm, "").replace(/^export /gm, "");
const tick = () => new Promise((r) => setTimeout(r, 0));

// A small page: elements by id; innerHTML on a created div makes firstElementChild from the id in the html; append adds 100 to the log's height.
// again(): what a new mount of the same track finds (the app puts the same markup in a new element). hidden: the log has no height.
const page = ({ top = 0, height = 1000, client = 500, extra = {}, stored = null } = {}) => {
  const clock = { t: 0, timers: [] }, advance = (ms) => { clock.t += ms; for (const t of clock.timers.filter((x) => x.at <= clock.t)) { clock.timers = clock.timers.filter((x) => x !== t); t.fn(); } }; // the page's own clock and timers
  const sources = [], posts = [], toasts = [], changes = { n: 0 }, ls = new Map(stored ? [["forge.send", stored]] : []);
  class EventSource { constructor(url) { this.url = url; this.on = {}; this.readyState = 0; sources.push(this); } addEventListener(t, fn) { this.on[t] = fn; } close() { this.readyState = 2; } }
  const fetch = async (url, init) => { posts.push([url, init]); const a = await fetch.answer; if (a instanceof Error) throw a; return typeof a === "number" ? { status: a, json: async () => JSON.parse("Wrong site.") } : { status: 200, json: async () => a }; }; // a number: that status, with plain text
  fetch.answer = { ok: true };
  let byId, sc;
  const so = (h) => (/data-send-off="([^"]*)"/.test(h) ? { sendOff: /data-send-off="([^"]*)"/.exec(h)[1] } : {});
  const el = (id, h = "") => ({ id, dataset: so(h), _h: h, get outerHTML() { return this._h; }, set outerHTML(x) { this._h = x; this.dataset = so(x); }, hidden: false, textContent: "", className: "", children: [], up: null,
    get lastElementChild() { return this.children.at(-1) ?? null; },
    set innerHTML(x) { this.firstElementChild = el(/id="([^"]*)"/.exec(x)[1], x); },
    append(...cs) { for (const c of cs) { if (c.up) c.up.children = c.up.children.filter((x) => x !== c); else if (sc) sc.scrollHeight += 100; c.up = this; this.children.push(c); if (c.id) byId.set(c.id, c); } },
    replaceChildren() { for (const c of this.children) { byId.delete(c.id); c.up = null; } this.children = []; },
    remove() { byId.delete(this.id); if (this.up) this.up.children = this.up.children.filter((x) => x !== this); this.up = null; } });
  const context = vm.createContext({ settle, unanswered, html: () => null, useEffect() {}, useRef() {}, document: { createElement: () => el("") }, EventSource, fetch, setTimeout: (fn, ms) => { const t = { fn, at: clock.t + ms }; clock.timers.push(t); return t; }, clearTimeout: (t) => { clock.timers = clock.timers.filter((x) => x !== t); }, Date: { now: () => clock.t }, FormData: function (f) { return f.fields; }, URLSearchParams, AbortController,
    localStorage: { getItem: (k) => ls.get(k) ?? null, setItem: (k, v) => ls.set(k, v) }, matchMedia: () => ({ matches: false }), ...extra });
  vm.runInContext(SRC, context);
  const mount = ({ chat = "ab12cd34", track = "/w" } = {}) => {
    byId = new Map(); sc = undefined;
    for (const id of ["chat", "queued", "latest", "reconnecting", "said", "log"]) byId.set(id, el(id));
    const ids = byId, log = sc = Object.assign(byId.get("log"), { scrollTop: top, scrollHeight: height, clientHeight: client });
    byId.get("chat").dataset = { chat };
    const keys = [], listeners = {}, box = { tagName: "TEXTAREA", dataset: {}, placeholder: "Message claude…", disabled: false, value: "" }, btn = { disabled: false }, place = { repo: "/r", track };
    const form = { action: "http://h/chat/send", box, btn, get fields() { return [["text", box.value]]; }, querySelector: (s) => (s === "textarea" ? box : s === "button.round" ? btn : { value: place[/name=(\w+)/.exec(s)[1]] }), requestSubmit() { form.asked = (form.asked ?? 0) + 1; } };
    box.form = form;
    const root = { querySelector: (s) => (s[0] === "#" ? ids.get(s.slice(1)) ?? null : form), querySelectorAll: () => keys, addEventListener: (t, fn) => { listeners[t] = fn; } };
    context.root = root; context.on = { onToast: (t) => { toasts.push(t); return () => { t.closed = true; }; }, onChanged: async () => { changes.n++; } };
    const unmount = vm.runInContext("mountChat(root, on)", context), es = sources.at(-1);
    const submit = (f = form) => listeners.submit({ target: f, preventDefault() { f.prevented = (f.prevented ?? 0) + 1; } });
    return { form, box, btn, keys, byId: ids, log, es, listeners, unmount, submit, send: (p) => sources.at(-1).on.piece({ data: JSON.stringify(p) }), open: () => sources.at(-1).on.open(),
      type: (text) => { box.value = text; return submit(); }, bubble: () => { const b = ids.get("chat").children.find((c) => /^user /.test(c.className)); return b ? [b.className, ...b.children.map((c) => c.textContent)] : null; } };
  };
  const other = (action) => ({ action: "http://h" + action, fields: [["x", "1"]] });
  return { ...mount(), mount, other, sources, posts, fetch, toasts, changes, ls, advance, clock };
};
// A post that answers when the test says so.
const later = (p) => { let done; p.fetch.answer = new Promise((r) => { done = r; }); return done; };
const said = (id, text) => ({ id, said: text, html: `<div class="user" id="${id}"><div>${text}</div></div>` });

test("it opens the stream on the form's own place and the relay the chat was drawn for", () => {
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
  assert.equal(p.byId.get("chat").children.length, 0);
});

test("a reader at the bottom stays there; one who scrolled up does not move and gets the jump button", () => {
  const down = page({ top: 500, height: 1000, client: 500 });
  down.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.equal(down.log.scrollTop, down.log.scrollHeight);
  assert.equal(down.byId.get("latest").hidden, true);
  const up = page({ top: 100, height: 1000, client: 500 });
  up.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.equal(up.log.scrollTop, 100);
  assert.equal(up.byId.get("latest").hidden, false);
  up.byId.get("latest").onclick();
  assert.equal(up.log.scrollTop, up.log.scrollHeight);
  assert.equal(up.byId.get("latest").hidden, true);
});

test("a log with no height (its tab is hidden) is not at its bottom: a piece offers the jump, and Chat puts the place back", () => {
  const p = page({ top: 0, height: 0, client: 0 });
  p.byId.get("latest").hidden = true;
  p.send({ id: "m-1", html: '<div id="m-1">x</div>' });
  assert.deepEqual([p.log.scrollTop, p.byId.get("latest").hidden], [0, false]);
});

test("each connection draws the chat from nothing: a reconnect's pieces never land in the boxes of the stream before (#742)", () => {
  const p = page();
  p.open();
  p.send({ id: "u-1", html: '<div id="u-1">msg13</div>' });
  p.send({ id: "g-1", html: '<div id="g-1">cmd14</div>' });
  p.send({ id: "q-2", html: '<div id="q-2">later</div>' });
  p.open(); // the stream connected again: the server numbers its pieces from the start, over a later window of events
  assert.deepEqual([p.byId.get("chat").children.length, p.byId.get("queued").children.length, p.byId.get("u-1")], [0, 0, undefined]);
  p.send({ id: "g-1", html: '<div id="g-1">cmd16</div>' });
  p.send({ id: "u-1", html: '<div id="u-1">msg15</div>' });
  assert.deepEqual(p.byId.get("chat").children.map((c) => c.outerHTML), ['<div id="g-1">cmd16</div>', '<div id="u-1">msg15</div>']);
});

test("one Send makes one post; a second one while it is on its way sends nothing and keeps its text (#743)", async () => {
  const p = page(), done = later(p), first = p.type("hello");
  await p.type("typed since"); // Enter twice while the first post is on its way
  assert.deepEqual([p.posts.length, p.box.value], [1, "typed since"]);
  done({ ok: true }); await first;
  assert.equal(p.box.value, "typed since");
  await p.submit();
  assert.deepEqual(p.posts.map(([, init]) => String(init.body)), ["text=hello", "text=typed+since"]);
  await p.type(" \n");
  assert.equal(p.posts.length, 2); // an empty box sends nothing
});

test("an error on the stream shows Reconnecting, and the next connection or piece hides it", () => {
  const p = page(), r = p.byId.get("reconnecting");
  for (const heals of [() => p.send({ id: "m-1", html: '<div id="m-1">x</div>' }), p.open]) {
    p.es.on.error();
    assert.equal(r.hidden, false);
    heals();
    assert.equal(r.hidden, true);
  }
});

test("a chat form is sent with fetch; a refusal shows its words; End session is left to the app", async () => {
  const p = page();
  await p.type("hello");
  assert.equal(p.form.prevented, 1);
  const [url, init] = p.posts[0];
  assert.equal(url, "http://h/chat/send");
  assert.equal(init.method, "POST");
  assert.equal(init.headers.accept, "application/json");
  assert.equal(String(init.body), "text=hello");
  assert.equal(p.box.value, "");
  p.fetch.answer = { ok: false, said: "Not sent." };
  await p.type("again");
  assert.deepEqual([p.box.value, p.byId.get("said").textContent, p.byId.get("said").hidden], ["again", "Not sent.", false]);
  const end = p.other("/chat/end");
  await p.submit(end);
  assert.deepEqual([end.prevented, p.posts.length], [undefined, 2]);
  const allow = p.other("/chat/answer");
  await p.submit(allow); // another form of the chat: no bubble, and the box is not touched
  assert.deepEqual([allow.prevented, p.posts.length, p.box.value, p.bubble()], [1, 3, "again", ["user failed", "again", "Not sent."]]);
});

test("a refused send says so in a toast", async () => {
  const p = page();
  p.fetch.answer = { ok: false, said: "No pane." };
  await p.type("x");
  assert.equal(JSON.stringify(p.toasts), JSON.stringify([{ tone: "stop", title: "That did not run", text: "No pane.", sticky: true }]));
});

test("a post with no answer says that it may have been sent; when the chat already shows the message it was sent", async () => {
  const p = page();
  p.fetch.answer = new Error("offline");
  await p.type("x");
  assert.match(p.toasts[0].text, /may have been sent/);
  assert.equal(p.box.value, "x");
  const q = page(), done = later(q), sent = q.type("x");
  q.send(said("u-1", "x"));
  done(new Error("offline")); await sent;
  assert.deepEqual([q.toasts.length, q.box.value, q.bubble()], [0, "", null]);
});

test("the answer was lost and the stream's copy comes after it: the message and its text go, so it is not sent twice; newer typing stays", async () => {
  for (const [since, left] of [["", ""], ["more", "more"]]) {
    const p = page(), done = later(p), sent = p.type("x y");
    p.box.value = since;
    done(new Error("offline")); await sent;
    p.send(said("u-1", "another"));
    assert.equal(p.bubble()[0], "user failed");
    p.send(said("u-2", "x  y"));
    assert.deepEqual([p.bubble(), p.box.value, p.byId.get("said").hidden], [null, left, true]);
  }
  const q = page();
  q.fetch.answer = { ok: false, said: "No pane." };
  await q.type("x");
  q.send(said("u-1", "x")); // a refusal: it was not sent, so this is another message
  assert.deepEqual([q.bubble()[0], q.box.value], ["user failed", "x"]);
  const r = page();
  r.fetch.answer = new Error("offline");
  await r.type("x");
  r.open();
  r.send(said("u-1", "x")); // a replay: it can be an older message
  assert.deepEqual([r.bubble()[0], r.box.value], ["user failed", "x"]);
});

test("a 4xx with no JSON is a refusal; a 5xx may have been sent", async () => {
  for (const [status, words] of [[403, /^Nothing ran: the server refused it \(403\)/], [404, /^Nothing ran/], [413, /^The text is too long\. Nothing ran\.$/], [502, /may have been sent/], [200, /may have been sent/]]) {
    const p = page();
    p.fetch.answer = status;
    await p.type("x");
    assert.match(p.toasts[0].text, words, String(status));
    assert.deepEqual([p.bubble()[0], p.box.value], ["user failed", "x"]);
    p.send(said("u-1", "x"));
    assert.equal(p.bubble() === null, status === 502 || status === 200, String(status));
  }
});

test("gone closes the stream and hides Reconnecting, so the browser stops asking", () => {
  const p = page();
  p.es.on.error();
  p.es.on.gone({ data: "{}" });
  assert.equal(p.es.readyState, 2);
  assert.equal(p.byId.get("reconnecting").hidden, true);
  assert.deepEqual([p.changes.n, p.sources.length], [0, 1]);
});

test("gone with changed asks the app for the track again; still the same chat, it opens a new stream", async () => {
  const p = page();
  p.es.on.gone({ data: '{"changed":true}' });
  assert.deepEqual([p.es.readyState, p.changes.n, p.byId.get("reconnecting").hidden], [2, 1, false]);
  await tick();
  assert.equal(p.sources.length, 2);
  const q = page();
  q.es.on.gone({ data: '{"changed":true}' });
  q.unmount(); // the app's answer brought another chat
  await tick();
  assert.equal(q.sources.length, 1);
});

test("an error that leaves the stream closed says so in true words; one that is still connecting says Reconnecting", () => {
  const p = page(), r = p.byId.get("reconnecting");
  p.es.readyState = 0;
  p.es.on.error();
  assert.match(r.textContent, /Reconnecting/);
  p.es.readyState = 2; // a 403, 404 or 429 answer closes the source for good
  p.es.on.error();
  assert.equal(r.hidden, false);
  assert.match(r.textContent, /^Reconnecting/); // and it is true: the chat tries again by itself
});

test("a source the browser closed for good (a 404 while Home restarts) is tried again after 5 s: the track is read, the stream opened", async () => {
  const p = page();
  p.es.readyState = 2;
  p.es.on.error();
  p.es.on.error(); // never two timers
  assert.deepEqual([p.clock.timers.length, p.changes.n], [1, 0]);
  p.advance(4999);
  assert.equal(p.changes.n, 0);
  p.advance(1); await tick();
  assert.deepEqual([p.changes.n, p.sources.length], [1, 2]);
  const q = page();
  q.es.readyState = 2;
  q.es.on.error();
  q.unmount(); // leaving clears the timer
  assert.equal(q.clock.timers.length, 0);
});

test("gone with changed reopens at once the first time, and no sooner than 5 s after the last time; Restart is a person's tap and reopens at once", async () => {
  const p = page();
  p.es.on.gone({ data: '{"changed":true}' });
  await tick();
  assert.deepEqual([p.changes.n, p.sources.length], [1, 2]);
  p.advance(1000);
  p.sources.at(-1).on.gone({ data: '{"changed":true}' }); // /api/track still names this chat
  p.sources.at(-1).on.gone({ data: '{"changed":true}' });
  await tick();
  assert.deepEqual([p.changes.n, p.sources.length, p.clock.timers.length], [1, 2, 1]);
  p.advance(3999); await tick();
  assert.equal(p.changes.n, 1);
  p.advance(1); await tick();
  assert.deepEqual([p.changes.n, p.sources.length, p.clock.timers.length], [2, 3, 0]);
  p.sources.at(-1).on.gone({ data: '{"changed":true}' });
  p.unmount();
  assert.equal(p.clock.timers.length, 0);
  const q = page(), done = later(q);
  q.es.on.gone({ data: '{"changed":true}' }); await tick();
  q.advance(10);
  q.sources.at(-1).on.gone({ data: '{"changed":true}' });
  const sent = q.submit({ action: "http://h/chat/restart", fields: [["x", "1"]] });
  done({ ok: true }); await sent; await tick();
  assert.equal(q.changes.n, 2); // the tap did not wait for the timer
});

test("a Restart that worked asks the app for the track again and opens the stream again (the relay keeps its id); one that failed, or another form, does not", async () => {
  const p = page();
  await p.type("x");
  p.es.on.gone({ data: "{}" });
  p.fetch.answer = { ok: false, said: "No." };
  await p.submit(p.other("/chat/restart"));
  assert.deepEqual([p.changes.n, p.sources.length], [0, 1]);
  p.fetch.answer = { ok: true };
  await p.submit(p.other("/chat/restart"));
  assert.deepEqual([p.changes.n, p.sources.length, p.sources[0].readyState], [1, 2, 2]);
});

const key = (p, o = {}) => {
  let prevented = 0;
  const was = p.form.asked ?? 0;
  if (!o.target) p.box.value = o.text ?? "hi";
  p.listeners.keydown({ key: "Enter", shiftKey: false, metaKey: false, ctrlKey: false, isComposing: false, target: p.box, preventDefault: () => prevented++, ...o });
  return { sent: (p.form.asked ?? 0) - was, prevented };
};

test("Enter sends in enter mode, Shift Enter does not, and an empty box never sends", () => {
  const p = page();
  assert.deepEqual(key(p), { sent: 1, prevented: 1 });
  assert.deepEqual(key(p, { shiftKey: true }), { sent: 0, prevented: 0 });
  assert.deepEqual(key(p, { isComposing: true }), { sent: 0, prevented: 0 });
  assert.equal(key(p, { text: "  \n " }).sent, 0);
  assert.equal(key(p, { key: "a" }).sent, 0);
});

test("Enter in another text box does nothing, and every listener is on the chat's root", () => {
  const p = page(), editor = { tagName: "TEXTAREA", value: "# design", form: { requestSubmit: () => assert.fail("the editor was sent") } };
  assert.deepEqual(key(p, { target: editor }), { sent: 0, prevented: 0 });
  assert.deepEqual(Object.keys(p.listeners).sort(), ["click", "keydown", "submit"]); // the fake document has no addEventListener: one there would have thrown
});

test("in mod mode only Cmd or Ctrl Enter sends; a coarse pointer never sends", () => {
  const p = page({ stored: "mod" });
  assert.equal(key(p).sent, 0);
  assert.equal(key(p, { metaKey: true }).sent, 1);
  assert.equal(key(p, { ctrlKey: true }).sent, 1);
  assert.equal(key(page({ extra: { matchMedia: () => ({ matches: true }) } })).sent, 0);
});

test("a click on the key toggle stores the other mode and shows only that choice; the stored mode is read at start", () => {
  const mk = (m) => ({ dataset: { k: m }, hidden: false }), enter = mk("enter"), mod = mk("mod"), tog = { closest: () => tog };
  const p = page({ stored: "mod" });
  p.keys.push(enter, mod);
  p.listeners.click({ target: tog });
  assert.equal(p.ls.get("forge.send"), "enter");
  assert.deepEqual([enter.hidden, mod.hidden], [false, true]);
  p.listeners.click({ target: { closest: () => null } });
  assert.equal(key(p).sent, 1);
  p.listeners.click({ target: tog });
  assert.equal(p.ls.get("forge.send"), "mod");
  assert.equal(key(p).sent, 0);
});

test("a redrawn group stays open", () => {
  const p = page();
  const old = { id: "g-1", open: true, set outerHTML(h) { p.byId.set("g-1", { id: "g-1", open: false, outerHTML: h }); } };
  p.byId.set("g-1", old);
  p.send({ id: "g-1", html: '<details id="g-1">x</details>' });
  assert.equal(p.byId.get("g-1").open, true);
});

test("a terminal chat's status piece turns Send off with its reason, and on again; a relay's changes nothing", () => {
  const p = page(), { box, btn } = p;
  p.send({ id: "status", html: '<div id="status" data-send-off="A dialog is open.">x</div>' });
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [true, true, "A dialog is open."]);
  p.send({ id: "status", html: '<div id="status" data-send-off="">x</div>' });
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [false, false, "Message claude…"]);
  p.send({ id: "status", html: '<div id="status" data-send-off="y">x</div>' });
  p.send({ id: "status", html: '<div id="status">relay</div>' });
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [true, true, "y"]);
});

test("Send turning on puts back the placeholder the server drew in data-ph, not the reason it was drawn with", () => {
  const p = page(), { box } = p;
  box.dataset.ph = "Message claude…";
  box.placeholder = "A dialog is open.";
  p.send({ id: "status", html: '<div id="status" data-send-off="">x</div>' });
  assert.equal(box.placeholder, "Message claude…");
});

test("a status piece that comes during a send does not turn the button on again", async () => {
  const p = page(), sent = p.type("x");
  p.send({ id: "status", html: '<div id="status" data-send-off=""></div>' });
  assert.equal(p.btn.disabled, true);
  await sent;
  assert.equal(p.btn.disabled, false);
});

// The message shown at once (the rules are settle's, in app.test.js).
test("the message is in the chat before the post answers, last and at the bottom; the box is empty and usable, Send is off", async () => {
  const p = page({ top: 100 }), done = later(p), sent = p.type("hello\nthere");
  assert.deepEqual(p.bubble(), ["user pend", "hello\nthere", "Sending…"]);
  assert.equal(p.log.scrollTop, p.log.scrollHeight);
  assert.deepEqual([p.box.value, !!p.box.readOnly, p.box.disabled, p.btn.disabled], ["", false, false, true]);
  p.send({ id: "m-9", html: '<div id="m-9">working on it</div>' }); // a piece that is not the echo: the message stays the last one
  assert.match(p.byId.get("chat").lastElementChild.className, /pend/);
  done({ ok: true }); await sent;
  assert.deepEqual([p.bubble(), p.btn.disabled], [["user pend", "hello\nthere"], false]);
});

test("the stream's copy before the answer replaces the message; one that was in the chat already does not", async () => {
  const p = page();
  p.send(said("u-1", "yes"));
  const done = later(p), sent = p.type("yes");
  p.send(said("u-1", "yes")); // drawn again
  assert.ok(p.bubble());
  p.send(said("q-7-1", " yes\n")); // it waits in the queue: that is the message too
  assert.equal(p.bubble(), null);
  done({ ok: true }); await sent;
  assert.equal(p.bubble(), null);
});

test("the answer before the stream's copy: the message waits without its line, and goes with the next message of a person", async () => {
  const p = page();
  await p.type("/review");
  p.send({ id: "m-1", html: '<div id="m-1">agent</div>' });
  assert.deepEqual(p.bubble(), ["user pend", "/review"]);
  p.send(said("m-2", "review the branch")); // a terminal chat can rewrite the text
  assert.equal(p.bubble(), null);
});

test("a refusal keeps the message with its reason, puts the text back before what was typed since, and the next send takes it away", async () => {
  const p = page(), done = later(p), sent = p.type("first");
  p.box.value = "second";
  done({ ok: false, said: "The relay refused." }); await sent;
  assert.deepEqual(p.bubble(), ["user failed", "first", "The relay refused."]);
  assert.deepEqual([p.box.value, p.btn.disabled], ["first\nsecond", false]);
  assert.equal(p.log.scrollTop, p.log.scrollHeight); // a reader at the end sees the reason
  p.open();
  assert.equal(p.bubble()[0], "user failed"); // a reconnect does not take it
  p.fetch.answer = { ok: true };
  await p.submit();
  assert.deepEqual(p.byId.get("chat").children.map((c) => c.className), ["user pend"]);
  assert.equal(p.byId.get("said").hidden, true);
});

test("a reconnect: a sent message goes (the replay has it); one on its way stays last, and an old message of the same words does not take it", async () => {
  const p = page();
  await p.type("one");
  p.open();
  assert.equal(p.bubble(), null);
  const done = later(p), sent = p.type("yes");
  p.open();
  p.send(said("u-1", "yes"));
  assert.deepEqual([p.bubble(), p.byId.get("chat").children.length], [["user pend", "yes", "Sending…"], 2]);
  done({ ok: true }); await sent;
  p.send(said("u-2", "yes"));
  assert.equal(p.bubble(), null);
});

test("text left in the box when the chat goes is in the box of the track's next chat, and of no other track", () => {
  const p = page();
  p.box.value = "half a thought";
  p.unmount();
  assert.equal(p.es.readyState, 2);
  assert.equal(p.mount({ track: "/other" }).box.value, "");
  const next = p.mount({ chat: "ff00" });
  assert.equal(next.box.value, "half a thought");
  next.box.value = "";
  next.unmount();
  assert.equal(p.mount().box.value, "");
});

test("a refusal after the chat went: the toast, and the text is in the track's chat, the one drawn since or the next one", async () => {
  for (const since of [true, false]) {
    const p = page(), done = later(p), sent = p.type("hello");
    p.unmount();
    let next = since ? p.mount() : null;
    done({ ok: false, said: "Gone." }); await sent;
    next ??= p.mount();
    assert.deepEqual([p.toasts.length, next.box.value], [1, "hello"]);
  }
});

// Chat through Preact itself, on a document that is just enough for one <div>.
test("Chat puts its markup in once for each chat, keeps it when the html changes, and keeps the log's place while its tab is hidden", async () => {
  class Node {
    childNodes = []; parentNode = null; hidden = false; writes = []; attrs = {};
    get firstChild() { return this.childNodes[0] ?? null; } get nextSibling() { const l = this.parentNode.childNodes; return l[l.indexOf(this) + 1] ?? null; }
    insertBefore(n, ref) { n.parentNode?.removeChild(n); this.childNodes.splice(ref ? this.childNodes.indexOf(ref) : this.childNodes.length, 0, n); n.parentNode = this; return n; }
    appendChild(n) { return this.insertBefore(n, null); } removeChild(n) { this.childNodes = this.childNodes.filter((x) => x !== n); n.parentNode = null; return n; } remove() { this.parentNode?.removeChild(this); }
    setAttribute(k, v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } addEventListener() {}
    set innerHTML(h) { this.writes.push(h); this.parts = {}; for (const id of ["chat", "log", "latest", "queued", "reconnecting", "said"]) this.parts[id] = { dataset: { chat: "a" }, scrollTop: 0, scrollHeight: 1000, clientHeight: 100, hidden: true }; }
    querySelectorAll() { return []; }
    querySelector(s) { return s[0] === "#" ? this.parts?.[s.slice(1)] ?? null : this.form ??= { querySelector: () => ({ value: "/w", dataset: {} }) }; }
  }
  const had = Object.getOwnPropertyDescriptor(globalThis, "EventSource"), open = [];
  globalThis.document = { createElement: () => new Node(), createElementNS: () => new Node(), createTextNode: () => new Node() };
  Object.defineProperty(globalThis, "EventSource", { configurable: true, writable: true, value: class { constructor() { open.push(this); } addEventListener() {} close() { this.closed = true; } } });
  try {
    const box = new Node(), effects = () => new Promise((r) => setTimeout(r, 200)); // Preact's own wait for a page that draws no frame is 100 ms
    const draw = async (id, text, hidden) => { render(id && html`<${Chat} key=${id} chat=${{ id, html: text }} hidden=${hidden} onToast=${() => {}} onChanged=${() => {}} />`, box); await effects(); };
    await draw("a", "<p>one</p>", false);
    const node = box.firstChild, log = node.parts.log;
    assert.deepEqual([node.writes, open.length, log.scrollTop], [["<p>one</p>"], 1, 1000]);
    await draw("a", "<p>two</p>", false);
    assert.deepEqual([box.firstChild === node, node.writes.length, open.length], [true, 1, 1]);
    log.scrollTop = 300;
    await draw("a", "<p>three</p>", true);
    assert.equal(node.hidden, true);
    log.scrollTop = 0; // what a browser may do to a hidden box
    await draw("a", "<p>three</p>", false);
    assert.deepEqual([node.hidden, log.scrollTop], [false, 300]);
    log.scrollTop = 900; // the bottom
    await draw("a", "", true);
    log.scrollHeight = 2000; node.parts.latest.hidden = false; // the agent wrote more
    await draw("a", "", false);
    assert.deepEqual([log.scrollTop, node.parts.latest.hidden, node.writes.length], [2000, true, 1]);
    await draw("b", "<p>b</p>", false);
    assert.ok(box.firstChild !== node && open[0].closed && open.length === 2);
    await draw(null);
    assert.deepEqual([open[1].closed, box.childNodes.length], [true, 0]);
  } finally {
    delete globalThis.document;
    if (had) Object.defineProperty(globalThis, "EventSource", had); else delete globalThis.EventSource;
  }
});

test("a send with no answer says in its title that it may have been sent, and the toast closes when the stream shows the message", async () => {
  const p = page();
  p.fetch.answer = new Error("offline");
  await p.type("x");
  assert.match(p.toasts[0].title, /may have been sent/);
  assert.notEqual(p.toasts[0].closed, true);
  p.send(said("u-1", "x"));
  assert.equal(p.toasts[0].closed, true);
  const q = page();
  q.fetch.answer = { ok: false, said: "No pane." };
  await q.type("x");
  assert.equal(q.toasts[0].title, "That did not run"); // a refusal ran nothing
});
