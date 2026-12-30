import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";
import { settle, unanswered, sendable, takeable } from "./app/logic.js";
import { chatState, pieces } from "./chat-page.js";
import { Chat } from "./app/chat.js";
import { savedMap, savedChats } from "./app/taps.js";
import { html, render } from "./vendor/htm-preact.mjs";

// The script runs in node:vm, so each page has its own globals and its own module state. Its imports are put in by hand.
const SRC = readFileSync(new URL("./app/chat.js", import.meta.url), "utf8").replace(/^import .*$/gm, "").replace(/^export /gm, "");
const tick = () => new Promise((r) => setTimeout(r, 0));

// A small page: elements by id; innerHTML on a created div makes firstElementChild from the id in the html; append adds 100 to the log's height.
// again(): what a new mount of the same track finds (the app puts the same markup in a new element). hidden: the log has no height.
const page = ({ top = 0, height = 1000, client = 500, extra = {}, stored = null, kept = new Map(), chats = new Map() } = {}) => {
  const clock = { t: 0, timers: [] }, advance = (ms) => { clock.t += ms; for (const t of clock.timers.filter((x) => x.at <= clock.t)) { clock.timers = clock.timers.filter((x) => x !== t); t.fn(); } }; // the page's own clock and timers
  const sources = [], posts = [], toasts = [], changes = { n: 0 }, ls = new Map(stored ? [["forge.send", stored]] : []);
  class EventSource { constructor(url) { this.url = url; this.on = {}; this.readyState = 0; sources.push(this); } addEventListener(t, fn) { this.on[t] = fn; } close() { this.readyState = 2; } }
  const ups = [], blobs = { made: [], gone: [] };
  const fetch = async (url, init) => { const up = url.startsWith("/chat/upload?"); (up ? ups : posts).push([url, init]); const a = await (up ? fetch.upload ?? { ok: true, id: "id" + ups.length + ".png" } : fetch.answer); if (a instanceof Error) throw a; return typeof a === "number" ? { status: a, json: async () => JSON.parse("Wrong site.") } : { status: 200, json: async () => a }; }; // a number: that status, with plain text
  fetch.answer = { ok: true };
  let byId, sc;
  const so = (h) => ({ working: h.includes("data-working") ? "" : undefined, stopOff: /data-stop-off="([^"]*)"/.exec(h)?.[1], ...(/data-send-off="([^"]*)"/.test(h) ? { sendOff: /data-send-off="([^"]*)"/.exec(h)[1] } : {}) });
  const el = (id, h = "") => ({ id, matches: () => false, dataset: so(h), _h: h, get outerHTML() { return this._h; }, set outerHTML(x) { this._h = x; this.dataset = so(x); }, hidden: false, textContent: "", className: "", children: [], up: null,
    get lastElementChild() { return this.children.at(-1) ?? null; },
    set innerHTML(x) { this.markup = x; this.firstElementChild = el(/id="([^"]*)"/.exec(x)?.[1] ?? "", x); if (x.startsWith("<form")) this.firstElementChild.tag = "form"; },
    querySelectorAll(s) { return this.children.filter((c) => s !== "form" || c.tag === "form"); },
    removeAttribute(k) { if (k === "id") { byId.delete(this.id); this.id = ""; } },
    append(...cs) { for (const c of cs) { if (c.up) c.up.children = c.up.children.filter((x) => x !== c); else if (sc) sc.scrollHeight += 100; c.up = this; this.children.push(c); if (c.id) byId.set(c.id, c); } },
    replaceChildren(...cs) { for (const c of this.children) { byId.delete(c.id); c.up = null; } this.children = []; this.append(...cs); },
    setAttribute(k, v) { this[k] = v; },
    remove() { byId.delete(this.id); if (this.up) this.up.children = this.up.children.filter((x) => x !== this); this.up = null; } });
  const context = vm.createContext({ savedChats: () => ({ get: async (k) => chats.get(k) ?? null, set: async (k, v) => { chats.set(k, v); } }), savedMap: (key) => savedMap(key, () => ({ getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) })), settle, unanswered, sendable, takeable, html: () => null, useEffect() {}, useRef() {}, document: { createElement: (tag) => Object.assign(el(""), { tag }), createTextNode: (text) => ({ text }) }, URL: { createObjectURL: (f) => { blobs.made.push("blob:" + f.name); return "blob:" + f.name; }, revokeObjectURL: (u) => { blobs.gone.push(u); } }, EventSource, fetch, setTimeout: (fn, ms) => { const t = { fn, at: clock.t + ms }; clock.timers.push(t); return t; }, clearTimeout: (t) => { clock.timers = clock.timers.filter((x) => x !== t); }, Date: { now: () => clock.t }, FormData: function (f) { return f.fields; }, URLSearchParams, AbortController,
    localStorage: { getItem: (k) => ls.get(k) ?? null, setItem: (k, v) => ls.set(k, v) }, matchMedia: () => ({ matches: false }), ...extra });
  vm.runInContext(SRC, context);
  const mount = ({ chat = "ab12cd34", track = "/w", assistant = false } = {}) => {
    byId = new Map(); sc = undefined;
    for (const id of ["choose", "files", "stop", "stopDraft", "more", "options", "images", "chat", "live", "queued", "latest", "reconnecting", "said", "log", "thumbs"]) byId.set(id, el(id));
    const ids = byId, log = sc = Object.assign(byId.get("log"), { style: {}, scrollTop: top, scrollHeight: height, clientHeight: client, querySelector: () => null, getBoundingClientRect: () => ({ top: 0, bottom: client }) });
    byId.get("chat").dataset = { chat };
    byId.get("chat").querySelector = () => answers.active ? {} : null;
    byId.get("queued").querySelectorAll = () => [force];
    let copy = null; byId.get("chat").before = (n) => { copy = n; const go = n.remove; n.remove = function () { go.call(this); copy = null; log.scrollTop = 0; }; }; // a browser moves the place when the copy goes
    const keys = [], force = { disabled: true }, answers = { active: false }, listeners = {}, captured = [], box = { tagName: "TEXTAREA", dataset: {}, placeholder: "Message claude…", disabled: false, value: "" }, btn = { disabled: false }, place = { repo: "/r", track, chat }, classes = new Set(), attach = { hidden: false, focus() {}, querySelector: () => ({ focus() {} }) };
    const form = { action: "http://h/chat/send", box, btn, get fields() { return [["text", box.value]]; }, querySelector: (s) => (s === "textarea" ? box : s === "button.round" ? btn : { value: place[/name=(\w+)/.exec(s)[1]] }), requestSubmit() { form.asked = (form.asked ?? 0) + 1; } };
    box.form = form;
    const root = { querySelector: (s) => (s[0] === "#" ? ids.get(s.slice(1)) ?? null : s === ".chatbox" ? { classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) }, contains: (x) => x === box } : s === ".attach" ? attach : s === 'form[action="/chat/answer"]' ? (answers.active ? {} : null) : form), querySelectorAll: (s) => s === 'form[action="/chat/force"] button' ? [force] : keys, addEventListener: (t, fn, o) => { listeners[t] = fn; if (o?.capture) captured.push(t); } };
    context.root = root; context.on = { view: {}, onToast: (t) => { toasts.push(t); return () => { t.closed = true; }; }, onChanged: async () => { changes.n++; }, assistant };
    const unmount = vm.runInContext("mountChat(root, on)", context), es = sources.at(-1);
    const submit = (f = form) => listeners.submit({ target: f, preventDefault() { f.prevented = (f.prevented ?? 0) + 1; } });
    const thumbs = () => ids.get("thumbs").children, pasteText = (text, ...files) => { const e = { target: box, clipboardData: { files, getData: (k) => (k === "text/plain" ? text : "") }, preventDefault() { e.prevented = true; } }; listeners.paste(e); return tick().then(() => !!e.prevented); }, paste = (...files) => pasteText("", ...files);
    return { view: context.on.view, force, answers, copy: () => copy, ready: () => sources.at(-1).on.ready(), classes, attach, captured, thumbs, paste, pasteText, form, box, btn, keys, byId: ids, log, es, listeners, unmount, submit, send: (p) => sources.at(-1).on.piece({ data: JSON.stringify(p) }), open: () => sources.at(-1).on.open(),
      type: (text) => { box.value = text; return submit(); }, bubble: () => { const b = [...(copy?.children ?? []), ...ids.get("chat").children].find((c) => /^user /.test(c.className)); return b ? [b.className, ...b.children.map((c) => c.textContent)] : null; } };
  };
  const other = (action) => ({ action: "http://h" + action, fields: [["x", "1"]] });
  return { ...mount(), mount, other, sources, posts, ups, blobs, fetch, toasts, changes, ls, advance, clock };
};
// A post that answers when the test says so.
const later = (p) => { let done; p.fetch.answer = new Promise((r) => { done = r; }); return done; };
const said = (id, text) => ({ id, said: text, html: `<div class="user" id="${id}"><div>${text}</div></div>` });

test("it opens the stream on the form's own place and the relay the chat was drawn for", () => {
  assert.equal(page().es.url, "/chat/events?repo=%2Fr&path=%2Fw&tab=chat&chat=ab12cd34");
});

test("Assistant ignores pieces from a closed source across a reconnect and a conversation switch", async () => {
  const p = page();
  p.unmount();
  const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
  const late = { data: JSON.stringify(said("u-1", "Old source")) };
  general.es.on.gone({ data: "{}" });
  general.es.on.piece(late);
  assert.equal(general.byId.get("u-1"), undefined);
  p.advance(5000);
  await tick();
  const replay = p.sources.at(-1);
  assert.notEqual(replay, general.es);
  general.es.on.piece(late);
  assert.equal(general.byId.get("u-1"), undefined);
  replay.on.piece({ data: JSON.stringify(said("u-1", "Current general turn")) });
  assert.match(general.byId.get("u-1").outerHTML, /Current general turn/);
  general.unmount();
  const run = p.mount({ chat: "assistant-c1", track: "/w", assistant: true });
  replay.on.piece(late);
  assert.equal(run.byId.get("u-1"), undefined);
  run.es.on.piece({ data: JSON.stringify(said("u-1", "Current run turn")) });
  assert.match(run.byId.get("u-1").outerHTML, /Current run turn/);
  run.unmount();
});

test("an Assistant launch shows its Home link without waiting for a relay echo", async () => {
  const p = page();
  p.unmount();
  const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
  const location = "/track?repo=%2Fr&path=%2Fw";
  p.fetch.answer = { ok: true, launch: true, said: "Agent started.", location };
  await general.type("Start Full access in o/forge: Add a search");
  const receipt = general.byId.get("said");
  assert.equal(receipt.hidden, false);
  assert.equal(receipt.textContent, "Agent started.");
  assert.equal(receipt.children[1].href, location);
  assert.equal(general.bubble(), null);
  assert.equal(general.box.value, "");
  assert.equal(p.posts.length, 1);
  assert.equal(p.sources.length, 2);
});

test("Assistant launch results reach Home after leaving chat", async () => {
  for (const r of [
    { ok: true, launch: true, said: "Agent started." },
    { ok: false, lost: true, launch: true, said: "Check Home before trying again." },
  ]) {
    const p = page();
    p.unmount();
    const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
    const done = later(p);
    const request = general.type("Start Full access in o/forge: Add a search");
    general.unmount();
    done(r);
    await request;
    assert.equal(p.posts.length, 1);
    assert.equal(p.toasts.length, 1);
    assert.equal(p.toasts[0].tone, r.ok ? "done" : "stop");
    assert.ok([p.toasts[0].title, p.toasts[0].text].includes(r.said));
  }
});

const card = { action: "http://h/chat/send", fields: [["offer", "5-1"], ["text", "Start Full access in o/forge: Add a search"]] };

test("Start on a card shows the receipt and leaves what is typed in the box", async () => {
  const p = page();
  p.unmount();
  const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
  general.box.value = "Next question";
  const location = "/track?repo=%2Fr&path=%2Fw";
  p.fetch.answer = { ok: true, launch: true, said: "Agent started.", location };
  await general.submit(card);
  const receipt = general.byId.get("said");
  assert.equal(receipt.textContent, "Agent started.");
  assert.equal(receipt.children[1].href, location);
  assert.equal(general.box.value, "Next question");
  await general.type("Next question");
  assert.equal(p.posts.length, 2);
});

test("a card's Start answer reaches Home after leaving chat", async () => {
  for (const r of [{ ok: true, launch: true, said: "Agent started." }, new Error("x")]) {
    const p = page();
    p.unmount();
    const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
    const done = later(p);
    const request = general.submit(card);
    general.unmount();
    done(r instanceof Error ? Promise.reject(r) : r);
    await request;
    assert.equal(p.toasts.length, 1);
    assert.equal(p.toasts[0].tone, r instanceof Error ? "stop" : "done");
  }
});

test("a refused card Start shows its reason and leaves the box as it was", async () => {
  const p = page();
  p.unmount();
  const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
  general.box.value = "Next question";
  p.fetch.answer = { ok: false, said: "Nothing started: that start is no longer open" };
  await general.submit(card);
  assert.equal(general.byId.get("said").textContent, "Nothing started: that start is no longer open");
  assert.equal(general.box.value, "Next question");
});

test("an uncertain Assistant launch keeps the draft and offers Home", async () => {
  const p = page();
  p.unmount();
  const general = p.mount({ chat: "assistant-general", track: "", assistant: true });
  const text = "Start Sandboxed in o/forge: #7";
  p.fetch.answer = { ok: false, launch: true, lost: true, said: "The start could not be confirmed.", location: "/?repo=%2Fr" };
  await general.type(text);
  const receipt = general.byId.get("said");
  assert.equal(receipt.hidden, false);
  assert.equal(receipt.children[1].href, "/?repo=%2Fr");
  assert.equal(general.box.value, text);
  assert.equal(p.posts.length, 1);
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

test("a tall question follows replay at its start, while a reader in history stays put", () => {
  for (const [top, follows] of [[500, true], [100, false]]) {
    const p = page({ top, height: 1600, client: 500 });
    const slot = { firstElementChild: {}, offsetHeight: 1000, getBoundingClientRect: () => ({ top: 500 - p.log.scrollTop }) };
    p.log.getBoundingClientRect = () => ({ top: 0 });
    p.log.querySelector = () => slot;
    p.send({ id: "m-1", html: '<div id="m-1">x</div>' });
    assert.equal(p.log.scrollTop, top);
    assert.equal(p.byId.get("latest").hidden, follows);
  }
});

test("a reader moving through a tall question is not pulled back by a late picture", () => {
  const p = page({ top: 500, height: 1600, client: 500 });
  const slot = { firstElementChild: {}, offsetHeight: 1000, getBoundingClientRect: () => ({ top: 500 - p.log.scrollTop, bottom: 1500 - p.log.scrollTop }) };
  p.log.getBoundingClientRect = () => ({ top: 0, bottom: 500 });
  p.log.querySelector = () => slot; p.byId.set("decision", slot);
  p.log.onscroll(); p.log.scrollTop = 750; p.log.onscroll();
  p.listeners.load();
  assert.equal(p.log.scrollTop, 750);
  assert.equal(p.byId.get("latest").hidden, true);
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
    if (heals === p.open) { // the chat has a row: it stays on screen until the fresh one has caught up
      assert.deepEqual([r.hidden, r.textContent], [false, "Catching up…"]);
      p.ready();
    }
    assert.equal(r.hidden, true);
  }
});

test("a decision form in the chat is left to the app", async () => {
  const p = page(), form = p.other("/answer");
  await p.submit(form);
  assert.equal(form.prevented, undefined);
  assert.equal(p.posts.length, 0);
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
  assert.deepEqual(Object.keys(p.listeners).sort(), ["change", "click", "dragleave", "dragover", "drop", "error", "input", "keydown", "load", "paste", "submit"]); // the fake document has no addEventListener: one there would have thrown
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
  assert.deepEqual([box.disabled, btn.disabled, box.placeholder], [false, true, "Message claude…"]);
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
  assert.equal(p.btn.disabled, true);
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
  assert.deepEqual([p.bubble(), p.btn.disabled], [["user pend", "hello\nthere"], true]);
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

test("a message of only pictures is not taken for another one of only pictures, and its refusal brings its thumbs back", async () => {
  const p = page();
  await p.paste(img("b.png")); await tick();
  const done = later(p), sent = p.type("");
  assert.equal(p.thumbs().length, 0);
  p.send({ id: "u-1-1", said: "", pics: ["a-queued.png"], html: '<div class="user" id="u-1-1"><span class="pics"></span></div>' }); // the queued A is taken now
  assert.equal(p.bubble()?.[0], "user pend");
  done({ ok: false, said: "The session in Forge refused, and gave no reason." }); await sent;
  assert.deepEqual([p.bubble()?.[0], p.thumbs().length], ["user failed", 1]);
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
  done({ ok: false, said: "The session in Forge refused, and gave no reason." }); await sent;
  assert.deepEqual(p.bubble(), ["user failed", "first", "The session in Forge refused, and gave no reason."]);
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

test("text in the box outlives a reload of the page, and a message that was sent does not come back", async () => {
  const kept = new Map(), typing = (p, text) => { p.box.value = text; p.listeners.input({ target: p.box }); }; // kept: sessionStorage
  const p = page({ kept });
  typing(p, "half a thought");
  assert.deepEqual([page({ kept }).box.value, page({ kept }).mount({ track: "/other" }).box.value], ["half a thought", ""]); // no unmount: a reload runs none
  await p.submit();
  assert.equal(page({ kept }).box.value, "");
  typing(p, "no"); typing(p, "");
  assert.equal(page({ kept }).box.value, "");
});

test("two messages on their way for one track in different chats: a refusal of the second one does not lose the first", async () => {
  const kept = new Map(), p = page({ kept }), answers = [], next = () => new Promise((r) => answers.push(r));
  p.fetch.answer = next(); p.type("one"); p.unmount(); const again = p.mount({ chat: "other" });
  p.fetch.answer = next(); again.type("two");
  assert.equal(page({ kept: new Map(kept) }).box.value, "one\ntwo");
  answers[1]({ ok: false, said: "No" }); await tick(); await tick();
  assert.equal(page({ kept: new Map(kept) }).box.value, "one\ntwo"); // the first may have been sent, the second is back
});

test("a reload while a message is on its way brings its text back; after the answer it ran, nothing, and after a refusal the text once", async () => {
  const kept = new Map(), reload = () => page({ kept: new Map(kept) }).box.value; // each reload has the storage of that moment
  for (const [answer, after] of [[{ ok: true }, ""], [{ ok: false, said: "Refused." }, "hello"]]) {
    const p = page({ kept }), done = later(p), sent = p.type("hello");
    assert.deepEqual([p.box.value, reload()], ["", "hello"]);
    done(answer); await sent;
    assert.equal(reload(), after);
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
    set innerHTML(h) { this.writes.push(h); this.parts = {}; for (const id of ["choose", "files", "stop", "stopDraft", "more", "options", "images", "chat", "log", "latest", "queued", "reconnecting", "said"]) this.parts[id] = { dataset: { chat: "a" }, style: {}, scrollTop: 0, scrollHeight: 1000, clientHeight: 100, hidden: true, querySelectorAll: () => [], querySelector: () => null }; this.parts.decision = new Node(); this.parts.decision.textContent = ""; this.parts.answer = new Node(); }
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
    log.scrollTop = 300; log.onscroll();
    log.clientHeight = 0; // the parent has already changed layout
    await draw("a", "<p>three</p>", true);
    assert.ok("inert" in node.attrs);
    log.clientHeight = 100;
    log.scrollTop = 0; // what a browser may do to a hidden box
    await draw("a", "<p>three</p>", false);
    assert.deepEqual(["inert" in node.attrs, log.scrollTop], [false, 300]);
    log.scrollTop = 900; log.onscroll(); // the bottom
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

// Pictures in the box.
const img = (name = "a.png", type = "image/png", size = 9) => ({ name, type, size });
const state = (p) => p.thumbs().map((t) => t.className);
const pics = (p) => p.byId.get("chat").children.find((c) => /^user /.test(c.className))?.children.find((c) => c.className === "pics")?.children.map((c) => [c.tag, c.src]) ?? null;

test("a pasted picture is a thumb at once and one upload of the file itself; pasted text is left to the box", async () => {
  const p = page(), f = img(), done = (() => { let d; p.fetch.upload = new Promise((r) => { d = r; }); return d; })();
  assert.equal(await p.paste(f), true);
  assert.deepEqual([state(p), p.byId.get("thumbs").hidden, p.btn.disabled], [["thumb up"], false, true]);
  const [pic, x] = p.thumbs()[0].children;
  assert.deepEqual([p.thumbs()[0].role, pic.tag, pic.src, pic.alt, x.type, x["aria-label"]], ["listitem", "img", "blob:a.png", "a.png", "button", "Remove picture a.png"]);
  assert.equal(p.ups.length, 1);
  const [url, init] = p.ups[0];
  assert.equal(url, "/chat/upload?repo=%2Fr&track=%2Fw&chat=ab12cd34&name=a.png");
  assert.equal(init.body, f);
  assert.equal(JSON.stringify([init.method, init.headers]), '["POST",{"accept":"application/json","content-type":"application/octet-stream"}]');
  done({ ok: true, id: "one.png" }); await tick();
  assert.deepEqual([state(p), p.btn.disabled], [["thumb ok"], false]);
  assert.equal(await p.paste(), false);
  const q = page();
  assert.equal(await page().pasteText("a.png\n", img()), true); // Finder puts the file's name in the text
  assert.equal(await q.pasteText("see this", img()), false); // a picture and words: the words go in the box
  assert.equal(q.thumbs().length, 1);
  assert.equal(await q.pasteText("a.png\nsee this", img()), false);
  assert.equal(await page().pasteText("  \n", img()), true);
  assert.equal(await p.paste(img("a.pdf", "application/pdf")), true);
  assert.deepEqual([p.ups.length, p.thumbs().length], [2, 2]);
  assert.equal(p.thumbs()[1].children[0].textContent, "a.pdf");
});

test("a drop and a pick add pictures too; a refused file is a toast; with Send off none is taken", async () => {
  const p = page(), ev = (files, more = {}) => ({ target: p.box, dataTransfer: { types: ["Files"], files }, prevented: false, preventDefault() { this.prevented = true; }, ...more });
  const over = ev([]);
  p.listeners.dragover(over);
  assert.deepEqual([over.prevented, p.classes.has("drag")], [true, true]);
  p.listeners.dragleave(ev([], { relatedTarget: p.box }));
  assert.equal(p.classes.has("drag"), true); // only on to a part of the chat
  p.listeners.dragleave(ev([], { relatedTarget: null }));
  assert.equal(p.classes.has("drag"), false);
  const words = ev([], { dataTransfer: { types: ["text/plain"], files: [] } });
  p.listeners.dragover(words); p.listeners.drop(words);
  assert.deepEqual([words.prevented, p.classes.has("drag")], [false, false]);
  p.listeners.dragover(over);
  const drop = ev([img("a.png"), img("b.svg", "image/svg+xml")]);
  p.listeners.drop(drop);
  assert.deepEqual([drop.prevented, p.classes.has("drag"), p.thumbs().length], [true, false, 1]);
  assert.deepEqual(p.toasts.map((t) => [t.tone, t.title]), [["stop", "Not a PNG, JPEG, GIF or WebP picture: b.svg"]]);
  const input = { type: "file", value: "C:\\x", get files() { return this.value ? [img("c.png")] : []; } };
  p.listeners.change({ target: input });
  assert.deepEqual([input.value, p.thumbs().length], ["", 2]);
  p.send({ id: "status", html: '<div id="status" data-send-off="A dialog is open.">x</div>' });
  const late = ev([img("d.png")]);
  p.listeners.drop(late);
  assert.deepEqual([p.attach.hidden, late.prevented, p.thumbs().length, p.toasts.at(-1).title], [true, true, 2, "A dialog is open."]);
  p.send({ id: "status", html: '<div id="status" data-send-off="">x</div>' });
  assert.equal(p.attach.hidden, false);
});

test("while a picture uploads, and when one failed, no way to send posts anything; without the failed one it goes", async () => {
  const p = page(); let done;
  p.form.requestSubmit = () => p.submit();
  p.fetch.upload = new Promise((r) => { done = r; });
  await p.paste(img());
  const tries = async (why) => {
    p.box.value = "look";
    assert.equal(p.btn.disabled, true);
    p.send({ id: "status", html: '<div id="status" data-send-off=""></div>' }); // the status does not turn the button on
    assert.equal(p.btn.disabled, true);
    assert.equal(key(p, { text: "look" }).prevented, 1);
    await p.submit();
    assert.deepEqual([p.posts.length, p.box.value, p.toasts.at(-1).title], [0, "look", why]);
  };
  await tries("A file is still uploading.");
  done({ ok: false, said: "That chat is gone." }); await tick();
  assert.deepEqual([state(p), p.thumbs()[0].children.at(-1).textContent], [["thumb bad"], "That chat is gone."]);
  await tries("Remove the file that failed.");
  p.thumbs()[0].children[1].onclick();
  assert.deepEqual([p.thumbs().length, p.byId.get("thumbs").hidden, p.btn.disabled, p.blobs.gone], [0, true, false, ["blob:a.png"]]);
  await p.submit();
  assert.equal(String(p.posts[0][1].body), "text=look");
});

test("an upload with no JSON answer says why in words", async () => {
  for (const [upload, words] of [[413, "A picture is at most 7 MiB."], [403, /refused it \(403\)/], [new Error("offline"), /No answer came/]]) {
    const p = page();
    p.fetch.upload = upload;
    await p.paste(img());
    assert.equal(state(p)[0], "thumb bad");
    assert.match(p.thumbs()[0].children.at(-1).textContent, words instanceof RegExp ? words : new RegExp("^" + words + "$"));
  }
});

test("a message of two pictures and no text is sent by the button and by Enter, with their ids and no file; the message shows them", async () => {
  for (const enter of [false, true]) {
    const p = page(); let sent;
    p.form.requestSubmit = () => { sent = p.submit(); };
    await p.paste(img("a.png"), img("b.png"));
    const done = later(p);
    if (enter) key(p, { text: "" }); else { p.box.value = ""; sent = p.submit(); }
    assert.equal(String(p.posts[0][1].body), "text=&image=id1.png&image=id2.png");
    assert.deepEqual([pics(p), p.thumbs().length, p.blobs.gone], [[["img", "blob:a.png"], ["img", "blob:b.png"]], 0, []]);
    assert.deepEqual(p.bubble(), ["user pend", "", "Sending…"]); // the pictures and the line: no empty box for words
    done({ ok: true }); await sent;
    assert.deepEqual([pics(p).length, p.blobs.gone], [2, []]);
    p.send(said("u-1", "")); // its echo
    assert.deepEqual([p.bubble(), p.blobs.gone], [null, ["blob:a.png", "blob:b.png"]]);
  }
});

test("a refused send brings the text and the pictures back, before what was added since, and they can be sent again", async () => {
  const p = page();
  await p.paste(img("a.png"));
  const done = later(p), sent = p.type("look");
  await p.paste(img("b.png"));
  done({ ok: false, said: "No pane." }); await sent;
  assert.deepEqual([p.box.value, p.thumbs().map((t) => t.children[0].src), pics(p), p.blobs.gone], ["look", ["blob:a.png", "blob:b.png"], [["img", "blob:a.png"]], []]);
  p.fetch.answer = { ok: true };
  await p.submit();
  assert.equal(String(p.posts[1][1].body), "text=look&image=id1.png&image=id2.png");
  p.send(said("u-1", "look"));
  assert.deepEqual([p.thumbs().length, p.blobs.gone.length], [0, 2]);
});

test("the answer was lost and the copy comes after it: its pictures go with its text, one added since stays", async () => {
  const p = page();
  await p.paste(img("a.png"));
  const done = later(p), sent = p.type("");
  await p.paste(img("b.png"));
  p.box.value = "\nmore";
  done(new Error("offline")); await sent;
  assert.equal(p.thumbs().length, 2);
  p.send({ ...said("u-1", ""), pics: ["id1.png"] }); // the first upload's id
  assert.deepEqual([p.thumbs().map((t) => t.children[0].src), p.box.value, p.blobs.gone], [["blob:b.png"], "\nmore", ["blob:a.png"]]);
});

test("leaving the chat lets go of every picture, also of a message on its way", async () => {
  const p = page();
  await p.paste(img("a.png"));
  const done = later(p), sent = p.type("");
  await p.paste(img("b.png"));
  p.unmount();
  assert.deepEqual(p.blobs.gone.sort(), p.blobs.made.sort());
  done({ ok: false, said: "Gone." }); await sent;
  assert.deepEqual([p.blobs.gone.length, p.mount().box.value], [2, ""]);
});

test("a picture that loads late keeps a reader at the end there, and leaves one who scrolled up", () => {
  for (const [top, stays] of [[500, true], [100, false]]) {
    const p = page({ top });
    p.log.scrollTop = top; p.log.onscroll();
    p.log.scrollHeight += 300;
    p.listeners.load({ target: {} });
    assert.equal(p.log.scrollTop, stays ? p.log.scrollHeight : top);
  }
  assert.deepEqual(page().captured.sort(), ["error", "load"]);
});

test("a picture of the log that failed is asked for once more after 1.5 s; none after the chat went or the piece was drawn again", () => {
  const p = page(), pic = (isConnected = true) => { const link = { replaceWith(n) { link.was = n; } }, t = { dataset: {}, isConnected, asked: 0, alt: "a logo.png", link, closest: (s) => (s === "a.pic" ? link : null), matches: (s) => s === ".pic img", get src() { return "/chat/image?f=a"; }, set src(u) { assert.equal(u, "/chat/image?f=a"); t.asked++; } }; return t; };
  const a = pic(), gone = pic(false), thumb = { ...pic(), matches: () => false };
  for (const target of [a, gone, thumb]) p.listeners.error({ target });
  p.advance(1499);
  assert.equal(a.asked, 0);
  p.advance(1);
  assert.deepEqual([a.asked, gone.asked], [1, 0]);
  assert.equal(a.link.was, undefined);
  p.listeners.error({ target: a }); // it failed twice: the words of its alt take its place
  assert.equal(p.clock.timers.length, 0);
  assert.equal(a.link.was.text, "a logo.png");
  assert.doesNotThrow(() => p.listeners.error({ target: { ...gone, dataset: { again: "1" }, closest: () => null } })); // nothing left to replace
  p.listeners.error({ target: pic() });
  p.unmount();
  assert.equal(p.clock.timers.length, 0);
});

test("reconnect clears the current activity as well as its history", () => {
  const p = page();
  p.send({ id:"live", html:'<div id="live">Reading</div>' });
  p.open();
  assert.equal(p.byId.get("live").hidden, true);
});

test("Working offers Stop only in an empty slot, Enter always targets Send and either POST holds both across status changes", async () => {
  const p = page(), stop = p.byId.get("stop"), menu = p.byId.get("stopDraft"), interrupt = p.other("/chat/stop");
  const working = (why = "") => p.send({ id:"status", html:'<div id="status" data-working data-stop-off="' + why + '"></div>' });
  const type = text => { p.box.value = text; p.listeners.input({ target:p.box }); };
  assert.deepEqual([stop.hidden,p.btn.hidden,p.btn.disabled], [true,false,true]);
  working("unavailable");
  assert.deepEqual([stop.hidden,stop.disabled,stop.title], [false,true,"unavailable"]);
  working();
  assert.deepEqual(key(p,{ text:"  " }), { sent:0, prevented:1 });
  type("draft");
  assert.deepEqual([stop.hidden,menu.hidden,p.btn.disabled], [true,false,false]);
  const done = later(p), stopping = p.submit(interrupt);
  working();
  await p.submit();
  assert.ok(menu.disabled && p.btn.disabled);
  done({ok:true}); await stopping;
  assert.equal(p.box.value,"draft");
  const answer = later(p), sending = p.submit();
  working();
  p.send(said("q-1","draft"));
  assert.ok(!stop.hidden && stop.disabled);
  await p.submit(interrupt);
  answer({ok:true}); await sending;
  await p.submit(interrupt);
  assert.deepEqual(p.posts.map(([u])=>u), ["http://h/chat/stop","http://h/chat/send"]);
  await p.advance(500);
  assert.equal(stop.disabled,false);
  p.fetch.upload = {ok:false,said:"No."};
  await p.paste(img());
  assert.ok(stop.hidden && !menu.hidden && !menu.disabled && p.btn.disabled);
  p.thumbs()[0].children[1].onclick();
  assert.equal(stop.hidden,false);
});

test("typing a longer reply follows the tail only for a reader already there", () => {
  for (const top of [100, 500]) {
    const p = page({top});
    p.log.clientHeight = 380;
    p.box.value = "lots of lines".repeat(50);
    p.listeners.input({target:p.box});
    assert.equal(p.log.scrollTop, top === 500 ? p.log.scrollHeight : top);
  }
});

test("the image button's icon opens the picker", () => {
  const p = page();
  let opened = false;
  p.byId.get("images").hidePopover = () => {};
  p.byId.get("files").click = () => { opened = true; };
  p.byId.get("choose").onclick({ target: { tagName:"path" } });
  assert.ok(opened);
});

test("leaving and reopening the same chat keeps both actions held and observes settlement and the double tap window", async () => {
  for (const send of [true, false]) {
    const p = page(), done = later(p), interrupt = p.other("/chat/stop");
    const working = { id: "status", html: '<div id="status" data-working></div>' };
    p.send(working);
    const posting = send ? p.type("hello") : p.submit(interrupt);
    p.unmount();
    const again = p.mount();
    again.send(working);
    again.submit(interrupt);
    again.type("another");
    assert.equal(p.posts.length, 1);
    done({ok:true}); await posting;
    assert.equal(again.btn.disabled, false);
    assert.equal(again.byId.get("stopDraft").disabled, send);
    p.advance(500);
    assert.equal(again.byId.get("stopDraft").disabled, false);
  }
});

// The saved copy, shown until the fresh chat has caught up.
const KEY = "/saved-chat?repo=%2Fr&path=%2Fw&chat=ab12cd34";
const row = (id, text) => ({ id, html: '<div id="' + id + '">' + text + "</div>" });
const withCopy = async (o = {}) => { const p = page({ chats: new Map([[KEY, "<div>old</div>"]]), ...o }); await tick(); return p; };

test("the saved copy shows, inert, until ready puts the fresh chat in its place", async () => {
  const p = await withCopy(), chat = p.byId.get("chat"), note = p.byId.get("reconnecting");
  assert.deepEqual([p.copy().markup, p.copy().inert, chat.hidden, note.hidden, note.textContent], ["<div>old</div>", true, true, false, "Catching up…"]);
  p.open();
  p.send(row("m-1", "new"));
  assert.deepEqual([!!p.copy(), note.hidden], [true, false]);
  p.ready();
  assert.deepEqual([p.copy(), chat.hidden, note.hidden, chat.children.map((c) => c.id)], [null, false, true, ["m-1"]]);
});

test("ready keeps the reader's place: the end stays the end, another place stays and gets the jump button", async () => {
  const p = await withCopy();
  p.send(row("m-1", "new"));
  p.ready();
  assert.equal(p.log.scrollTop, p.log.scrollHeight);
  const q = await withCopy();
  q.send(row("m-1", "new"));
  q.log.scrollTop = 100;
  q.send(row("m-2", "more"));
  assert.equal(q.byId.get("latest").hidden, true); // the copy is at its end: a piece drawn out of sight shows no button
  q.ready();
  assert.deepEqual([q.log.scrollTop, q.byId.get("latest").hidden], [100, false]);
});

test("a reader at the end stays there when a piece changes the log while the copy shows", async () => {
  const p = await withCopy();
  p.send(row("m-1", "new")); // the fake log grows by 100
  p.ready();
  assert.deepEqual([p.log.scrollTop, p.byId.get("latest").hidden], [p.log.scrollHeight, true]);
});

test("a reader who scrolled up in a chat another tab hides gets the jump button at ready", async () => {
  const p = await withCopy();
  p.log.scrollTop = 100;
  p.log.clientHeight = 0;
  p.send(row("m-1", "new"));
  p.ready();
  assert.deepEqual([p.log.scrollTop, p.byId.get("latest").hidden], [0, false]);
});

test("a saved copy read after the chat was left is not drawn", async () => {
  const p = page({ chats: new Map([[KEY, "<div>old</div>"]]) });
  p.unmount();
  await tick();
  assert.equal(p.copy(), null);
});

test("a connection lost before ready leaves the first copy and the saved chat as they were", () => {
  const chats = new Map(), p = page({ chats });
  p.open(); p.send(row("m-1", "a")); p.send(row("m-2", "b")); p.ready();
  const full = chats.get(KEY);
  p.open();
  const copy = p.copy();
  p.send(row("m-1", "a"));
  p.advance(3000);
  assert.equal(chats.get(KEY), full);
  p.open();
  assert.equal(p.copy(), copy);
  assert.deepEqual([copy.children.length, p.byId.get("chat").children.length], [2, 0]);
});

test("a copy that is read after ready is not drawn", async () => {
  const p = page({ chats: new Map([[KEY, "<div>old</div>"]]) });
  p.open(); p.send(row("m-1", "new")); p.ready();
  await tick();
  assert.equal(p.copy(), null);
});

test("a reconnect keeps the chat on screen as the copy, without its ids, until ready", () => {
  const p = page();
  p.open(); p.send(row("m-1", "a")); p.ready();
  p.open();
  const copy = p.copy();
  assert.deepEqual([copy.children.length, p.byId.get("chat").children.length, p.byId.get("m-1")], [1, 0, undefined]);
  p.open();
  assert.equal(p.copy(), copy);
  p.ready();
  assert.equal(p.copy(), null);
});

test("the chat is saved at ready, then 3 s after a change and when it is left, never with a message of ours", async () => {
  const chats = new Map(), p = page({ chats });
  p.open(); p.send(row("m-1", "a"));
  p.advance(3000);
  assert.equal(chats.size, 0);
  p.ready();
  assert.equal(chats.get(KEY), '<div id="m-1">a</div>');
  p.send(row("m-2", "b"));
  p.advance(2999);
  assert.equal(chats.get(KEY), '<div id="m-1">a</div>');
  p.advance(1);
  assert.equal(chats.get(KEY), '<div id="m-1">a</div><div id="m-2">b</div>');
  p.fetch.answer = { ok: false, said: "No pane." };
  await p.type("x");
  p.send(row("m-3", "c"));
  p.unmount();
  assert.equal(chats.get(KEY), '<div id="m-1">a</div><div id="m-2">b</div><div id="m-3">c</div>');
  const older = new Map([[KEY, "older"]]), q = page({ chats: older });
  q.open(); q.ready();
  assert.equal(older.get(KEY), "older");
});

test("a send while catching up shows in the copy and goes with it; a refused one stays after ready", async () => {
  const p = await withCopy(), sent = p.type("hello");
  assert.match(p.copy().lastElementChild.className, /^user pend/);
  p.send(said("u-9", "hello"));
  await sent;
  assert.match(p.copy().lastElementChild.className, /^user /);
  p.ready();
  assert.deepEqual([p.bubble(), p.byId.get("chat").children.map((c) => c.id)], [null, ["u-9"]]);
  const q = await withCopy();
  q.fetch.answer = { ok: false, said: "No pane." };
  await q.type("x");
  q.ready();
  assert.deepEqual([q.copy(), q.bubble()], [null, ["user failed", "x", "No pane."]]);
});

test("an older message of the same words in the replay does not take one sent while catching up", async () => {
  const p = await withCopy(), done = later(p), sent = p.type("continue");
  p.send(said("u-1", "continue"));
  done({ ok: false, said: "No pane." }); await sent;
  assert.deepEqual([p.box.value, p.bubble()[0]], ["continue", "user failed"]);
});

test("savedChats keeps the chats saved last, and does without a cache that is refused or missing", async () => {
  const map = new Map(), cache = { delete: async (k) => map.delete(k), put: async (k, v) => { map.set(k, v); }, match: async (k) => map.get(k)?.clone(), keys: async () => [...map.keys()] };
  const saved = savedChats(async () => cache);
  for (let i = 1; i <= 20; i++) await saved.set("/" + i, "chat " + i);
  await saved.set("/1", "again");
  await saved.set("/21", "chat 21");
  assert.deepEqual([map.size, await saved.get("/2"), await saved.get("/1"), await saved.get("/21")], [20, null, "again", "chat 21"]);
  const refused = savedChats(async () => { throw new Error("refused"); });
  await refused.set("/x", "y");
  assert.equal(await refused.get("/x"), null);
  assert.equal(await savedChats().get("/x"), null);
});

test("a message sent while the copy showed is matched by its live copy after ready, also when its answer was lost", async () => {
  const p = await withCopy(), done = later(p), sent = p.type("go");
  p.ready();
  p.send(said("u-1", "go"));
  assert.equal(p.bubble(), null);
  done({ ok: true }); await sent;
  const q = await withCopy();
  q.fetch.answer = new Error("offline");
  await q.type("go");
  q.ready();
  q.send(said("u-1", "go"));
  assert.deepEqual([q.bubble(), q.box.value], [null, ""]);
});

test("an agent that ended with no ready leaves a copy without forms that can be used, until a new connection", () => {
  const p = page();
  p.open();
  p.send(row("m-1", "a"));
  p.send({ id: "a-1", html: '<form id="a-1">Allow</form>' });
  p.ready();
  p.open();
  p.es.on.gone({ data: '{"changed":true}' });
  assert.deepEqual([p.copy().inert, p.copy().children.length], [true, 2]);
  p.es.on.gone({ data: "{}" });
  assert.deepEqual([p.copy().inert, p.copy().children.map((c) => c.outerHTML)], [false, ['<div id="m-1">a</div>']]);
  p.open();
  assert.deepEqual([p.copy().inert, p.byId.get("reconnecting").textContent], [true, "Catching up…"]);
});

test("a reconnect saves the change that still waited to be saved", () => {
  const chats = new Map(), p = page({ chats });
  p.open(); p.ready();
  p.send(row("m-1", "a"));
  p.advance(1000);
  p.open();
  assert.equal(chats.get(KEY), '<div id="m-1">a</div>');
});


test("Force send follows replay, requests, connection and a pending post without clearing the draft", async () => {
  const p = page(), force = p.other("/chat/force");
  p.box.value = "draft";
  p.send({ id: "status", html: '<div id="status" data-working></div>' });
  assert.equal(p.force.disabled, true);
  p.ready();
  assert.equal(p.force.disabled, false);
  p.answers.active = true;
  p.send({ id: "r-1", html: '<div id="r-1"><form action="/chat/answer"></form></div>' });
  assert.equal(p.force.disabled, false);
  p.send({ id: "status", html: '<div id="status"></div>' });
  assert.equal(p.force.disabled, true);
  await p.submit(force);
  assert.equal(p.posts.length, 0);
  p.send({ id: "status", html: '<div id="status" data-working></div>' });
  assert.equal(p.force.disabled, false);
  const done = later(p), first = p.submit(force);
  assert.equal(p.force.disabled, true);
  await p.submit(force);
  assert.equal(p.posts.length, 1);
  assert.equal(p.box.value, "draft");
  done({ ok: true }); await first;
  assert.equal(p.force.disabled, false);
  p.es.on.error();
  assert.equal(p.force.disabled, true);
  p.send({ id: "status", html: '<div id="status"></div>' });
  p.ready();
  assert.equal(p.force.disabled, true);
});

test("small moves away from the tail or into a question survive incoming activity", () => {
  for (const question of [false, true]) {
    const p = page({ top: question ? 520 : 480, height: question ? 1600 : 1000 });
    if (question) {
      const slot = { firstElementChild: {}, offsetHeight: 1000, getBoundingClientRect: () => ({ top: 500 - p.log.scrollTop, bottom: 1500 - p.log.scrollTop }) };
      p.log.querySelector = () => slot;
      p.byId.set("decision", slot);
    }
    p.log.onscroll();
    const top = p.log.scrollTop;
    for (const id of ["g-1", "g-1", "m-2", "m-3"]) {
      p.send(row(id, "update"));
      assert.equal(p.log.scrollTop, top);
      assert.equal(p.byId.get("latest").hidden, question);
    }
  }
});

test("a burst follows once before paint and yields to scrolling", () => {
  const frames = [];
  const p = page({ top: 500, extra: { requestAnimationFrame: fn => frames.push(fn) } });
  const state = chatState({ kind: "codex" }), place = { repo: "/r", track: "/w" };
  for (let i = 0; i < 25; i++) {
    const message = { sessionUpdate: "agent_message_chunk", content: { type: "text", text: "Checking messages" } };
    const tool = { sessionUpdate: "tool_call", toolCallId: String(i), title: "Read sample", kind: "execute", status: "completed" };
    for (const update of [message, tool]) {
      for (const piece of pieces(state, { kind: "update", update }, place)) p.send(piece);
    }
  }
  assert.equal(frames.length, 1);
  frames.shift()();
  assert.equal(p.log.scrollTop, p.log.scrollHeight);
  p.send(row("m-51", "more"));
  p.log.scrollTop = 150;
  p.log.onscroll();
  frames.shift()();
  assert.equal(p.log.scrollTop, 150);
});

test("a status update that clamps the tail still follows before paint", () => {
  const frames = [], p = page({ top: 500, extra: { requestAnimationFrame: (fn) => frames.push(fn) } });
  const status = { dataset: {}, set outerHTML(value) { this.dataset = {}; p.log.scrollTop = 400; } };
  p.byId.set("status", status);
  p.send({ id: "status", html: '<div id="status"></div>' });
  frames.shift()();
  assert.equal(p.log.scrollTop, p.log.scrollHeight);
  p.send(row("m-next", "more"));
  p.log.scrollTop = 100; p.log.onscroll(); frames.shift()();
  assert.equal(p.log.scrollTop, 100);
});

test("returning to a conversation restores history through cache and replay", async () => {
  const p = await withCopy();
  p.log.scrollTop = 127;
  p.log.onscroll();
  p.unmount();
  const q = p.mount();
  await tick();
  assert.equal(q.log.scrollTop, 127);
  q.send(row("m-1", "new"));
  q.ready();
  assert.equal(q.log.scrollTop, 127);
});

test("a new question follows only at the tail, then updates leave the reader inside it", () => {
  for (const top of [500, 120]) {
    const p = page({ top, extra: { render(text, slot) {
      slot.textContent = text;
      slot.firstElementChild = {};
      slot.offsetHeight = 900;
      p.log.scrollHeight = 1900;
    } } });
    const slot = { textContent: "", getBoundingClientRect: () => ({ top: 1000 - p.log.scrollTop, bottom: 1900 - p.log.scrollTop }) };
    p.byId.set("decision", slot);
    p.log.querySelector = () => slot;
    p.view.drawCard("Which version should we use?");
    assert.equal(p.log.scrollTop, top === 500 ? 1000 : top);
    if (top === 500) p.log.scrollTop += 20;
    const reading = p.log.scrollTop;
    p.view.drawCard("Which version should we use? Two options");
    assert.equal(p.log.scrollTop, reading);
    p.log.scrollTop = 1400;
    p.send(row("g-2", "tool finished"));
    assert.equal(p.log.scrollTop, p.log.scrollHeight);
  }
});

test("a stream that outruns the scroll event keeps its reader at the tail on return", () => {
  const frames = [];
  const p = page({ top: 500, extra: { requestAnimationFrame: fn => frames.push(fn) } });
  p.send(row("m-1", "one"));
  frames.shift()();
  p.log.scrollTop = p.log.scrollHeight - p.log.clientHeight; // what a browser makes of it
  p.send(row("m-2", "two")); // before the browser tells of that scroll
  p.log.onscroll();
  p.unmount();
  const q = p.mount();
  q.view.restore();
  assert.equal(q.log.scrollTop, q.log.scrollHeight);
});

test("a move down before the frame, by scroll anchoring or typing, does not end the follow", () => {
  const frames = [];
  const p = page({ top: 500, extra: { requestAnimationFrame: fn => frames.push(fn) } });
  p.send(row("m-1", "one"));
  p.log.scrollTop = 560;
  frames.shift()();
  assert.equal(p.log.scrollTop, p.log.scrollHeight);
});

test("what the reader does during a replay with no saved copy outlives ready", async () => {
  const back = () => { // a reader left in history, and came back
    const p = page({ top: 500 });
    p.log.scrollTop = 127;
    p.log.onscroll();
    p.unmount();
    const q = p.mount();
    q.view.restore();
    q.send(row("m-1", "old"));
    return q;
  };
  const still = back();
  still.log.scrollTop = 0;
  still.ready();
  assert.equal(still.log.scrollTop, 127);
  const jumped = back();
  jumped.byId.get("latest").onclick();
  jumped.ready();
  assert.equal(jumped.log.scrollTop, jumped.log.scrollHeight);
  const sent = back();
  await sent.type("hello");
  const end = sent.log.scrollTop;
  sent.ready();
  assert.equal(sent.log.scrollTop, end);
  const moved = back();
  moved.log.scrollTop = 300;
  moved.log.onscroll();
  moved.ready();
  assert.equal(moved.log.scrollTop, 300);
});

test("pictures in the saved copy and after ready leave history at the saved position", async () => {
  for (const move of [false, true]) {
    const p = await withCopy();
    p.log.scrollTop = 400;
    p.log.onscroll();
    p.unmount();
    const q = p.mount();
    let at = 0, most = 330;
    let requested = false;
    const img = { naturalWidth: 0, getClientRects: () => [{}], getBoundingClientRect: () => ({ top: -5000, bottom: -5000 }),
      set loading(value) { if (value === "eager") requested = true; } };
    q.byId.get("chat").querySelectorAll = () => [img];
    Object.defineProperty(q.log, "scrollTop", { get: () => at, set: (v) => { at = Math.min(v, most); } });
    await tick();
    assert.equal(at, 330);
    most += 200;
    if (q.log.style.overflowAnchor !== "none") at += 200;
    q.log.onscroll();
    q.listeners.load();
    assert.equal(at, 400);
    q.send(row("m-1", "new"));
    most = 300;
    q.ready();
    q.log.onscroll();
    assert.equal(at, 300);
    await tick();
    assert.ok(requested);
    if (move) { at = 120; q.log.onscroll(); }
    most = 600;
    img.naturalWidth = 200;
    q.listeners.load();
    assert.equal(at, move ? 120 : 400);
    assert.equal(q.log.style.overflowAnchor, "");
  }
});

test("a saved copy too short for the reading position keeps it for ready", async () => {
  const p = await withCopy();
  p.log.scrollTop = 400;
  p.log.onscroll();
  p.unmount();
  const q = p.mount();
  let at = 0, most = 200; // a browser holds the place inside the log
  Object.defineProperty(q.log, "scrollTop", { get: () => at, set: (v) => { at = Math.min(v, most); } });
  await tick();
  q.log.onscroll();
  assert.equal(q.log.scrollTop, 200);
  most = 2000;
  q.send(row("m-1", "new"));
  q.ready();
  assert.equal(q.log.scrollTop, 400);
});

test("a changed height follows a reader at the end of a long question, and not one whose reading grew", () => {
  for (const question of [true, false]) {
    let resized;
    const p = page({ top: 1100, height: 1600, extra: { ResizeObserver: class { constructor(fn) { resized = fn; } observe() {} disconnect() {} } } });
    if (question) p.log.querySelector = () => ({ firstElementChild: {}, offsetHeight: 1000, getBoundingClientRect: () => ({ top: 500 - p.log.scrollTop, bottom: 1500 - p.log.scrollTop }) });
    else p.log.scrollHeight = 1900; // they opened a group: no scroll event tells of it
    p.log.clientHeight = 470;
    resized();
    assert.equal(p.log.scrollTop, question ? p.log.scrollHeight : 1100);
  }
});

test("a log that changes its height keeps a reader at the tail, and only that one", () => {
  for (const top of [500, 300]) {
    let resized, off = false;
    const p = page({ top, extra: { ResizeObserver: class { constructor(fn) { resized = fn; } observe() {} disconnect() { off = true; } } } });
    p.log.clientHeight = 470; // a line under the log takes its room
    resized();
    assert.equal(p.log.scrollTop, top === 500 ? p.log.scrollHeight : top);
    p.unmount();
    assert.equal(off, true);
  }
});
