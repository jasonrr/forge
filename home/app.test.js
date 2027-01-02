import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { ICONS, REPO_ICONS, addArt, isRepoIcon } from "./app/icons.js";
import { EMPTY } from "./model.js";
import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, covered, startDrafts, startFill, startChoose, startBody, startKey, doing, unanswered, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, streamOf, pairsOf, onlyEdit, placeOf, placeHref, toView, toNeeds, clearFilters, rowsOf, tabEmpty, toPeek, toClosed, chatShown, trackScreen, actsHere, OPEN_AGENT, NOT_IN_HERDR, footOf, removables, removeWords, removeAsk, openOf, statusWords, buttonOf } from "./app/logic.js";
import { confirmPage, CSS } from "./page.js";
import { tapsOf, held, typedOf, nameOf, sentOf, savedMap } from "./app/taps.js";
import { Lists, Ask, Toasts, Confirm, Markdown, Icon, Start, Track, Doc, UpdateBox, Shortcuts } from "./app/views.js";
import { Chat, pastedFrom, uploadPicture } from "./app/chat.js";
import { CHAT_CSS } from "./chat-page.js";
import { MAX_PICTURE as KEPT } from "./pictures.js";
import { OPEN_AGENT as KEPT_LABEL } from "./model.js";
import { html } from "./vendor/htm-preact.mjs";

const VENDOR = new URL("./vendor/htm-preact.mjs", import.meta.url);
const rq = (path) => ({ method: "GET", path, query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {} });
const app = () => { const f = fakeCore(); seed(f); return createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" }); };

test("an open track preserves a missing tab until the server resolves it", () => {
  for (const path of ["/track?path=/w/x", "/?peek=/w/x"]) assert.equal(openOf(routeOf(path)).tab, undefined);
  assert.equal(openOf(routeOf("/track?path=/w/x&tab=overview")).tab, "overview");
});

test("the vendor file is the one a person reviewed", () => {
  const b = readFileSync(VENDOR);
  assert.ok(
    createHash("sha256").update(b).digest("hex") === "72284e8e9079c87817145df1110f74e8a2aa040b2fc384922e18dfcb46fc1fd7" && b.length === 13194,
    "home/vendor/htm-preact.mjs changed: a vendor update is a pull request of its own that a person reviews",
  );
});

test("the Lucide file is the one a person reviewed, and holds only drawings", async () => {
  const b = readFileSync(new URL("./vendor/lucide.json", import.meta.url));
  assert.equal(createHash("sha256").update(b).digest("hex"), "f65b5942b4fe1e50660d45a330dc2aa647fa36933bd895e70a3676b6973377ea", "home/vendor/lucide.json changed: a vendor update is a pull request of its own that a person reviews");
  const lucide = JSON.parse(b), DRAWING = /^(<(path|rect|circle|line|ellipse|polyline)( (d|x|y|width|height|rx|ry|cx|cy|r|x1|x2|y1|y2|fill|points)="[^"<>&]*")+\/>)+$/;
  for (const [name, [markup]] of Object.entries(lucide)) { assert.match(name, /^[a-z0-9-]+$/); assert.match(markup, DRAWING, name); }
  for (const n of REPO_ICONS) assert.ok(Object.hasOwn(lucide, n), n);
  const r = await app()(rq("/vendor/lucide.json"));
  assert.equal(r.status, 200); assert.equal(r.headers["content-type"], "application/json; charset=utf-8");
});

test("addArt adds a name that Home does not draw, and only that", () => {
  const own = ICONS.search;
  addArt(undefined);
  addArt({ "test-art": "<path/>", search: "<path/>" });
  assert.equal(ICONS["test-art"], "<path/>"); assert.equal(ICONS.search, own);
  for (const n of [...REPO_ICONS, "test-art"]) assert.ok(isRepoIcon(n), n);
  assert.ok(!isRepoIcon("logo"));
  delete ICONS["test-art"];
});

test("the vendor file exports Preact, its hooks and htm, and does no I/O", async () => {
  const m = await import("./vendor/htm-preact.mjs");
  assert.deepEqual(Object.keys(m).sort(), "h html render Component createContext useState useReducer useEffect useLayoutEffect useRef useImperativeHandle useMemo useCallback useContext useDebugValue useErrorBoundary".split(" ").sort());
  const text = readFileSync(VENDOR, "utf8");
  for (const bad of ["fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "eval(", "new Function", "import(", "document.cookie", "localStorage"]) assert.ok(!text.includes(bad), bad);
});

test("the vendor file and the app's files are served; nothing else is", async () => {
  const a = app();
  for (const p of ["/vendor/htm-preact.mjs", "/app/icons.js"]) {
    const r = await a(rq(p));
    assert.equal(r.status, 200, p);
    assert.equal(r.headers["content-type"], "text/javascript; charset=utf-8");
  }
  for (const p of ["/app/nope.js", "/app/../server.js", "/app/%2e%2e/server.js", "/vendor/markdown-it.cjs", "/home.js", "/live.js", "/chat.js"]) assert.equal((await a(rq(p))).status, 404, p);
});

test("every icon views.js names is in ICONS", () => {
  const src = readFileSync(new URL("./app/views.js", import.meta.url), "utf8");
  const names = new Set([...src.matchAll(/<\$\{Icon\} name="([a-z-]+)"/g)].map((m) => m[1]));
  assert.ok(names.has("plus") && names.has("triangle-alert"));
  for (const n of names) assert.ok(n in ICONS, n);
});

test("the lanes and the cards of the first Home are gone, from the code and from the stylesheet", () => {
  const src = readdirSync(new URL("./app/", import.meta.url)).filter((n) => n.endsWith(".js")).map((n) => readFileSync(new URL("./app/" + n, import.meta.url), "utf8")).join("\n");
  for (const name of ["Row", "Lane", "Bar", "Home", "RepoMenu", "Backlog", "Fact"]) assert.doesNotMatch(src, new RegExp("const " + name + " = |<\\$\\{" + name + "\\}"), name);
  for (const c of ["wcard", "wtop", "wempty", "facts", "bsearch", "c-labels", "chips", "sec .menu", "lb"]) assert.ok(!CSS.includes("." + c) && !src.includes('"' + c), c);
});

test("the shell: the page's head, and an empty app", async () => {
  for (const p of ["/", "/backlog", "/start", TRACK_PATH]) {
    const r = await app()(rq(p));
    assert.equal(r.status, 200, p);
    assert.match(r.body, /^<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">/);
    assert.ok(r.body.includes('<link rel="stylesheet" href="/home.css">') && r.body.includes('<link rel="stylesheet" href="/chat.css">') && r.body.includes('<script type="module" src="/app/main.js"></script>'));
    assert.ok(r.body.endsWith('<body><div id="app"></div></body></html>'));
    assert.ok(!r.body.includes("home.js"));
  }
  for (const p of ["/app/logic.js", "/app/taps.js", "/app/chat.js", "/app/views.js", "/app/motion.js", "/app/main.js"]) assert.equal((await app()(rq(p))).headers["content-type"], "text/javascript; charset=utf-8", p);
});

test("the theme is set before the first paint: a plain script of Home's own, before the styles, and nothing inline", async () => {
  const { body } = await app()(rq("/")), at = body.indexOf('<script src="/app/theme.js"></script>');
  assert.ok(at > 0 && at < body.indexOf("<link") && at < body.indexOf("<body>")); // no async, defer or module: the browser waits for it
  assert.doesNotMatch(body, /<script(?![^>]* src="\/)|<style| style=/);
  const r = await app()(rq("/app/theme.js"));
  assert.deepEqual([r.status, r.headers["content-type"]], [200, "text/javascript; charset=utf-8"]);
  const theme = (getItem) => { const el = { dataset: {} }; new Function("localStorage", "document", r.body)({ getItem }, { documentElement: el }); return el.dataset.theme; };
  assert.deepEqual([theme((k) => (k === "forge.theme" ? "dark" : null)), theme(() => "light"), theme(() => null), theme(() => "x"), theme(() => { throw new Error("refused"); })], ["dark", "light", undefined, undefined, undefined]);
});

test("routeOf and hrefOf: the app's addresses, there and back", () => {
  const repo = "/r/forge";
  for (const [url, page, params] of [["/", "home", {}], ["/?repo=/r/forge", "home", { repo }], ["/?repo=/r/forge&gone=1", "home", { repo, gone: "1" }],
    ["/backlog?repo=/r/forge&by=agent&label=bug&label=ui&q=x", "backlog", { repo, by: "agent", label: ["bug", "ui"], q: "x" }], ["/backlog?label=a%20%26%20b", "backlog", { label: ["a & b"] }], ["/start?repo=/r/forge&issue=7", "start", { repo, issue: "7" }],
    ...["chat", "terminal", "design", "plan", "pr"].map((tab) => [TRACK_PATH + "?repo=/r/forge&path=/w/a b&tab=" + tab, "track", { repo, path: "/w/a b", tab }]), [TRACK_PATH + "?repo=/r/forge&path=/w/x&tab=plan&edit=1", "track", { repo, path: "/w/x", tab: "plan", edit: "1" }]]) {
    const route = routeOf(url);
    assert.deepEqual(route, { page, params }, url);
    assert.equal(decodeURIComponent(hrefOf(route)), decodeURIComponent(url));
    assert.deepEqual(routeOf(hrefOf(route)), route);
  }
  assert.equal(hrefOf({ page: "start", params: { repo: undefined } }), "/start");
});

test("routeOf leaves any other address to the browser", () => {
  for (const u of ["/release", "/api/home", "/app", "/toString", "https://evil.example/", "//evil.example/", "/\\evil.example/", "http://"]) assert.equal(routeOf(u), null, u);
});

test("homeKey: direct shortcuts respect typing and held keys", () => {
  for (const [key, act] of [["/", "search"], ["?", "help"], ["1", "home"], ["2", "backlog"], ["3", "done"], ["[", "previousTab"], ["]", "nextTab"], ["x", "full"], ["g", "group"], ["t", "theme"], ["\\", "rail"]]) {
    assert.deepEqual(homeKey(key, [], null), { act }, key);
    assert.deepEqual(homeKey(key, [], null, { held: true }), {}, key);
    assert.equal(homeKey(key, [], null, { typing: true }), null, key);
  }
});

test("Assistant keeps navigation shortcuts and leaves list keys to the chat", () => {
  const rows = [{ key: "row", lane: "flight" }];
  for (const key of ["/", "f", "g", "j", "k", "Enter", " ", "Home"]) assert.equal(homeKey(key, rows, "row", { chat: true }), null, key);
  assert.deepEqual(homeKey("1", rows, "row", { chat: true }), { act: "home" });
  assert.deepEqual(homeKey("r", rows, "row", { chat: true }), { act: "refresh" });
  assert.equal(streamOf({ assistant: true }), "/events?at=assistant");
});

test("homeKey: moves, acts, and keys that are not Home's", () => {
  const rows = [{ key: "a", lane: "needs" }, { key: "b", lane: "flight" }, { key: "c", lane: "done" }];
  const k = (key, cur, o) => homeKey(key, rows, cur, o);
  for (const [key, cur, to] of [["j", "a", "b"], ["ArrowDown", "a", "b"], ["k", "b", "a"], ["ArrowUp", "b", "a"], ["k", "a", "a"], ["j", "c", "c"], ["Home", "c", "a"], ["End", "a", "c"], ["j", "zz", "a"]]) assert.deepEqual(k(key, cur), { cur: to }, key + " from " + cur);
  assert.deepEqual(k("Enter", "a"), { act: "run" });
  assert.deepEqual(k("Enter", "c"), {});
  assert.deepEqual(k("o", "a"), { act: "open" });
  assert.deepEqual(k("r", "a"), { act: "refresh" });
  // Inside the open part of a row Enter is its own controls': the list does nothing, whichever row is selected. The other keys work there.
  assert.deepEqual([k("Enter", "a", { inside: true }), k("Enter", "a")], [null, { act: "run" }]);
  assert.ok(k("j", "a", { inside: true }).cur);
  assert.deepEqual([k("n", "a"), homeKey("n", [], null), k("n", "a", { held: true })], [{ act: "start" }, { act: "start" }, {}]);
  assert.deepEqual(k("Escape", "a", { toast: true }), { act: "toast" });
  assert.equal(k("Escape", "a", { toast: false }), null);
  assert.deepEqual(k("j", "a", { held: true }), { cur: "b" });
  for (const key of ["Enter", "o", "r", "Home"]) assert.deepEqual(k(key, "a", { held: true }), {}, key);
  for (const key of ["j", "k", "Enter", "o", "Home", "End", "ArrowDown"]) assert.equal(homeKey(key, [], null), null, key);
  assert.deepEqual(homeKey("r", [], null), { act: "refresh" });
  assert.deepEqual(homeKey("Escape", [], null, { toast: true }), { act: "toast" });
  assert.deepEqual([homeKey("Escape", rows, "a", { track: true }), homeKey("Escape", rows, "a", { track: true, toast: true }), homeKey("Escape", rows, "a")], [{ act: "close" }, { act: "toast" }, null]);
  assert.deepEqual([homeKey(" ", rows, "a"), homeKey(" ", rows, "a", { held: true }), homeKey(" ", [], null)], [{ act: "peek" }, {}, null]); // a held Space opens it once
  for (const key of [" ", "Enter", "j", "o", "r", "n"]) assert.equal(homeKey(key, rows, "a", { typing: true, track: true }), null, key); // a text field has every key
  assert.deepEqual(homeKey("Escape", rows, "a", { typing: true, track: true }), { act: "leave" }); // and Escape leaves it first
  for (const key of ["j", "k", "ArrowDown"]) assert.deepEqual(homeKey(key, rows, ""), { cur: "a" }, key); // the open track has no row here: no row is passed over
  // f is List or Floor. On the Floor h and l go to the nearest row to that side, first in the same line; in the list they are not Home's.
  assert.deepEqual([homeKey("f", [], null), homeKey("f", rows, "a", { held: true }), homeKey("h", rows, "a"), homeKey("ArrowRight", rows, "a")], [{ act: "view" }, {}, null, null]);
  const floor = [["a", 0, 0], ["b", 0, 4], ["c", 1, 2], ["d", 1, 2], ["e", 2, 1]].map(([key, line, column]) => ({ key, lane: "flight", line, column })), side = (key, cur, o) => homeKey(key, floor, cur, o)?.cur ?? null;
  assert.deepEqual([side("l", "a"), side("ArrowRight", "a"), side("h", "b"), side("h", "d"), side("l", "d"), side("l", "e"), side("l", "b"), side("h", "a"), side("j", "b"), side("k", "e"), side("h", "")], ["b", "b", "a", "e", "b", "c", null, null, "c", "d", "a"]);
  assert.deepEqual([homeKey("l", floor, "b"), homeKey("ArrowLeft", floor, "b", { reading: true }), homeKey("h", floor, "b", { reading: true, held: true })], [{}, null, { cur: "a" }]);
  for (const key of ["Enter", "o"]) for (const cur of [null, "missing"]) assert.equal(homeKey(key, [{ key: "a", lane: "needs" }], cur), null);
  // Inside an open track the keys that scroll are the browser's; j and k still move the selection.
  for (const key of ["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "]) assert.equal(k(key, "a", { inside: true, reading: true, track: true }), null, key);
  assert.deepEqual([k("j", "a", { reading: true }), k("k", "b", { reading: true })], [{ cur: "b" }, { cur: "a" }]);
  // Escape closes the innermost open thing: the row's open part, then the track.
  assert.deepEqual([k("Escape", "a", { open: true, track: true }), k("Escape", "a", { track: true })], [{ act: "fold" }, { act: "close" }]);
});

test("streamOf: while a track loads the page keeps the stream it has, so a walk over the list opens none", () => {
  const track = { place: { repo: "/r", track: "/w", tab: "chat" } }, home = { here: null };
  assert.equal(streamOf({ home, loading: true, was: null }), null);
  assert.equal(streamOf({ home, loading: true, was: "/events?at=home" }), "/events?at=home");
  assert.equal(streamOf({ home, track, was: "/events?at=home" }), "/events?repo=%2Fr&path=%2Fw&tab=chat&at=track");
  assert.equal(streamOf({ home, was: "/events?at=track" }), "/events?at=home");
});

test("onlyEdit: the editor of a tab opens and closes in the same place, every other step is a new one", () => {
  const is = (a, b) => onlyEdit(routeOf(a), routeOf(b));
  assert.deepEqual([is("/?peek=/w&tab=plan", "/?peek=/w&tab=plan&edit=1"), is("/track?path=/w&tab=plan&edit=1", "/track?path=/w&tab=plan")], [true, true]);
  assert.deepEqual([is("/?peek=/w&tab=plan", "/?peek=/w&tab=plan"), is("/?peek=/w&tab=plan", "/?peek=/w&tab=design&edit=1"), is("/?peek=/w&tab=plan&edit=1", "/?repo=/r&peek=/w&tab=plan"), is("/?peek=/w&tab=plan&edit=1", "/track?path=/w&tab=plan&edit=1")], [false, false, false, false]);
});

test("doing: a pressed button's own label in its doing form, and never an outcome", () => {
  for (const [label, text] of [["Merge", "Merging…"], ["Start", "Starting…"], ["Start work", "Starting…"], ["Start it with Full access", "Starting…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"],
    ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"], ["Answer", "Answering…"], ["Send note", "Sending…"], ["Pause", "Pausing…"], ["Done", "Recording…"], ["Remove worktree", "Removing worktree…"], ["Remove 29 worktrees", "Removing 29 worktrees…"], ["Remove 1 worktree", "Removing 1 worktree…"], ["Send back", "Send back…"], ["Start over", "Start over…"], ["constructor", "constructor…"]]) assert.equal(doing(label), text, label);
});

// A page of plain objects: what taps.js reads of a form and its buttons.
const button = (label, { name = "", value = "", icon = false } = {}) => ({ name, value, disabled: false, isConnected: true, firstChild: icon ? { nodeType: 1 } : { nodeType: 3, data: label }, classes: new Set(), attrs: {},
  classList: { add(c) { this.of.classes.add(c); }, remove(c) { this.of.classes.delete(c); } }, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] ?? null; }, removeAttribute(k) { delete this.attrs[k]; } });
const formOf = (row, action, hidden, buttons) => {
  for (const b of buttons) b.classList.of = b;
  return { closest: () => (row === null ? null : { dataset: { row } }), getAttribute: () => action,
    querySelectorAll: (sel) => (sel.startsWith("input") ? Object.entries(hidden).map(([name, value]) => ({ name, value })) : buttons) };
};
const page = (...forms) => { const p = { forms, querySelectorAll: () => p.forms }; return p; };
const look = (b) => [b.firstChild.data, b.disabled || held(b), b.classes.has("going"), b.attrs["aria-busy"] ?? null];

test("taps: a button that names its form from outside it is held with the form's own, and let go at the end", () => {
  const out = { ...button("Open agent"), tagName: "BUTTON" }, form = formOf(null, "/focus", { key: "k" }, []), taps = tapsOf(page(form));
  out.classList = { add() {}, remove() {} };
  form.elements = [{ tagName: "INPUT" }, out];
  taps.begin("t1", form, out);
  assert.deepEqual([held(out), out.firstChild.data], [true, "Open agent…"]);
  taps.end("t1");
  assert.deepEqual([held(out), out.firstChild.data], [false, "Open agent"]);
});

test("a pending question freezes both answer forms across redraws and releases them for retry", () => {
  const answer = () => formOf(null, "/reply", { card: "c", expectAsk: "q" }, [button("Send")]);
  const choices = answer(), text = answer(), other = formOf(null, "/reply", { card: "d", expectAsk: "" }, [button("Send")]);
  const root = page(choices, text, other), taps = tapsOf(root);
  taps.begin("t", choices, null);
  assert.ok(choices.inert && text.inert && !other.inert);
  const copy = answer();
  root.forms.push(copy);
  taps.draw();
  assert.ok(copy.inert);
  taps.end("t");
  assert.ok(!choices.inert && !text.inert && !copy.inert);
});

test("a delivered question stays off while the page still draws it, and a new question of the same run is on", () => {
  const ask = (expectAsk) => formOf(null, "/reply", { card: "c", expectAsk }, [button("Send")]);
  const old = ask("q1"), root = page(old), taps = tapsOf(root);
  taps.begin("t1", old, null);
  taps.end("t1"); // refused: it can be sent again
  assert.ok(!old.inert);
  taps.begin("t2", old, null);
  const beside = ask("q1"), next = ask("q2"), plain = ask("");
  root.forms.push(beside);
  taps.end("t2", true); // delivered, and the data on the page is still the old one
  assert.ok(old.inert && beside.inert);
  root.forms = [];
  taps.draw(); // the row closed
  const again = ask("q1");
  root.forms = [again, next, plain];
  taps.draw(); // it is opened again on the old data, or the new data came
  assert.ok(again.inert && !next.inert && !plain.inert);
  assert.deepEqual([again, next].map((f) => held(f.querySelectorAll("button")[0])), [false, false]); // no look of a tap is left
  taps.begin("t3", plain, null);
  taps.end("t3", true); // a message that answers no question is never the last one
  taps.draw();
  assert.ok(!plain.inert);
});

test("taps: the pressed button says what it does at once, then the step, and has its label back at the end", () => {
  const send = button("Send back", { name: "pick", value: "Send back" }), merge = button("Merge", { name: "pick", value: "Merge" }), off = button("Later");
  off.disabled = true;
  const form = formOf("r1", "/answer", { id: "q1" }, [merge, send, off]), taps = tapsOf(page(form));
  taps.begin("t1", form, merge);
  assert.deepEqual(look(merge), ["Merging…", true, true, "true"]);
  assert.deepEqual(look(send), ["Send back", true, false, null]);
  assert.equal(taps.step("t1", "Merging on GitHub…"), form);
  assert.equal(taps.step("other", "Creating worktree…"), null); // another page's tap
  assert.equal(merge.firstChild.data, "Merging on GitHub…");
  taps.end("t1");
  assert.deepEqual([look(merge), look(send), off.disabled], [["Merge", false, false, null], ["Send back", false, false, null], true]);
  assert.equal(taps.step("t1", "late"), null);
  assert.equal(merge.firstChild.data, "Merge");
});

test("taps: a draw that writes the label again keeps the look, and the newest label comes back", () => {
  const start = button("Start work"), form = formOf(null, "/start", { repo: "/r" }, [start]), taps = tapsOf(page(form));
  taps.begin("t1", form, start);
  start.firstChild.data = "Start"; start.classes.clear();
  taps.draw();
  assert.deepEqual(look(start), ["Starting…", true, true, "true"]);
  taps.draw();
  taps.end("t1");
  assert.equal(start.firstChild.data, "Start");
});

test("taps: a row that is drawn anew has the look on its new button, found by the row, the action, the hidden fields and the button's own value", () => {
  const old = button("Send back", { name: "pick", value: "Send back" }), form = formOf("r1", "/answer", { id: "q1" }, [old]), root = page(form), taps = tapsOf(root);
  taps.begin("t1", form, old);
  taps.step("t1", "Step");
  old.isConnected = false;
  const note = button("Send note"), anew = button("Send back", { name: "pick", value: "Send back" }), merge = button("Merge", { name: "pick", value: "Merge" }), other = button("Send back", { name: "pick", value: "Send back" });
  root.forms = [formOf("r2", "/answer", { id: "q2" }, [other]), formOf("r1", "/answer", { id: "q1" }, [note]), formOf("r1", "/answer", { id: "q1" }, [merge, anew])];
  taps.draw();
  assert.deepEqual([look(anew), look(merge), look(note), look(other)], [["Step", true, true, "true"], ["Merge", true, false, null], ["Send note", true, false, null], ["Send back", false, false, null]]);
  taps.end("t1");
  assert.deepEqual([look(anew), look(merge)], [["Send back", false, false, null], ["Merge", false, false, null]]);
  taps.begin("t2", root.forms[0], other);
  other.isConnected = false; root.forms = [];
  taps.draw(); taps.end("t2"); // its row is gone: nothing to draw, nothing thrown
});

test("taps: two at once keep to themselves; an icon keeps its picture, and a form with no named button is only off", () => {
  const a = button("Allow"), b = button("", { icon: true }), c = button("Go"), fa = formOf("r1", "/approve", { card: "a" }, [a]), fb = formOf(null, "/refresh", {}, [b]), fc = formOf("r3", "/next", {}, [c]), taps = tapsOf(page(fa, fb, fc));
  taps.begin("t1", fa, a); taps.begin("t2", fb, b); taps.begin("t3", fc, null);
  assert.deepEqual([look(a), b.classes.has("going"), look(c)], [["Allowing…", true, true, "true"], true, ["Go", true, false, null]]);
  taps.end("t2"); taps.end("t3");
  assert.deepEqual([look(a), b.classes.has("going"), look(c)], [["Allowing…", true, true, "true"], false, ["Go", false, false, null]]);
});

test("taps: of two forms of one row with the same fields, the look goes back to the form that was pressed", () => {
  const two = () => [button("Send answers"), button("Send")], forms = (bs) => bs.map((b) => formOf("r1", "/reply", { card: "a" }, [b])), old = two(), anew = two(), root = page(...forms(old)), taps = tapsOf(root);
  taps.begin("t1", root.forms[1], old[1]);
  for (const b of old) b.isConnected = false;
  root.forms = forms(anew);
  taps.draw();
  assert.deepEqual(anew.map(look), [["Send answers", true, false, null], ["Sending…", true, true, "true"]]); // the other one answers the same run, so it is off
  taps.end("t1");
  assert.deepEqual(anew.map(look), [["Send answers", false, false, null], ["Send", false, false, null]]);
});

test("taps: a tap turns off every form that answers the same thing, wherever it is drawn, and the same button there says its step", () => {
  const merge = () => button("Merge", { name: "pick", value: "Merge" }), back = () => button("Send back", { name: "pick", value: "Send back" }), row = merge(), card = [merge(), back()], note = button("Send note"), other = merge(), cmd = button("Merge");
  const inRow = formOf("r1", "/answer", { id: "q1", repo: "/r" }, [row]), inCard = formOf(null, "/answer", { id: "q1", repo: "/r", track: "/w", tab: "overview" }, card), root = page(inRow, inCard, formOf(null, "/answer", { id: "q1", track: "/w" }, [note]), formOf("r2", "/answer", { id: "q2" }, [other]), formOf("r1", "/archive", { id: "q1" }, [cmd])), taps = tapsOf(root);
  const free = [["Merge", false, false, null], ["Merge", false, false, null], ["Send back", false, false, null], ["Send note", false, false, null], ["Merge", false, false, null], ["Merge", false, false, null]], now = () => [row, ...card, note, other, cmd].map(look);
  for (const [form, by] of [[inCard, card[0]], [inRow, row]]) { // from the card, and the reverse
    taps.begin("t1", form, by);
    taps.step("t1", "Merging on GitHub…");
    assert.deepEqual(now(), [["Merging on GitHub…", true, true, "true"], ["Merging on GitHub…", true, true, "true"], ["Send back", true, false, null], ["Send note", true, false, null], ...free.slice(4)]);
    taps.end("t1");
    assert.deepEqual(now(), free);
  }
  taps.begin("t2", inCard, card[1]); // Send back, which the row does not offer: the row's Merge is off and says nothing new
  assert.deepEqual(look(row), ["Merge", true, false, null]);
  const late = merge(); root.forms.push(formOf("r1", "/answer", { id: "q1" }, [late])); // the row is opened, or the peek, while it runs
  taps.draw();
  assert.equal(held(late), true);
  taps.end("t2");
  assert.deepEqual([...now(), look(late)], [...free, free[0]]);
});

test("taps: a model of the agent menu says that an agent starts, not the model's name", () => {
  const b = button("opus", { name: "pick", value: "claude:opus:opus" }), form = formOf("r1", "/next", { key: "a" }, [b]), taps = tapsOf(page(form));
  taps.begin("t1", form, b);
  assert.deepEqual(look(b), ["Starting…", true, true, "true"]);
  taps.end("t1");
  assert.deepEqual(look(b), ["opus", false, false, null]);
});

test("taps: a pending Start is not painted onto another Start form with the same fields", () => {
  const old = button("Start"), form = formOf(null, "/start", { repo: "/r" }, [old]), root = page(form), taps = tapsOf(root);
  taps.begin("t1", form, old);
  old.isConnected = false;
  const anew = button("Start");
  root.forms = [formOf(null, "/start", { repo: "/r" }, [anew])];
  taps.draw();
  assert.deepEqual(look(anew), ["Start", false, false, null]);
  taps.end("t1");
});

test("main.js gives each POST a tap id, begins and ends its look, follows its steps, and draws it again after each draw", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  const at = ["taps.begin(tap, form, by);", "await send(action, body, tap);", "taps.end(tap, result.ok);", "if (result.ok) {"].map((s) => src.indexOf(s));
  assert.ok(at.every((n, i) => n > 0 && (!i || n > at[i - 1])), at.join());
  assert.ok(src.includes("\n  const result = await send(action, body, tap);\n  taps.end(tap, result.ok);")); // directly after the answer, whatever it is: a refused tap ends too
  assert.doesNotMatch(src.slice(src.indexOf("e.preventDefault();\n  if (start && !body.size)"), at[0]), /await/); // the look comes before the first wait
  assert.match(src, /const onSubmit = async \(e\) => \{\n  if \(e\.target\.inert \|\| held\(e\.submitter\)\) return e\.preventDefault\(\);/); // the browser submits by a button that a tap holds: this is what refuses it
  assert.match(src, /addEventListener\("progress"/);
  assert.ok(src.includes("  useEffect(() => taps.draw());"));
});

test("the look of a tap on its way: a CSS spinner that reduced motion stops, with the spinners there were", () => {
  assert.match(CSS, /\.going:not\(\.icon\)::before\{content:"";[^}]*animation:spin /);
  const still = /@media\(prefers-reduced-motion:reduce\)\{([^{}]*)\{animation:none\}\}/.exec(CSS);
  assert.ok(still);
  for (const sel of [".spin", "body:has(#loading) .rf svg", ".icon.going svg", ".going:not(.icon)::before"]) { assert.ok(still[1].split(",").includes(sel), sel); assert.ok(CSS.lastIndexOf("animation:spin") < still.index, "after every spin rule: the later one wins"); }
});

test("busy: typed text, the focus or an open menu holds new data back", () => {
  const f = (over) => ({ type: "text", value: "", hidden: false, focused: false, ...over });
  for (const s of [{ fields: [f({ value: "hi" })] }, { fields: [f({ focused: true })] }, { fields: [f({ type: "radio", focused: true })] }, { fields: [f(), f({ type: "textarea", value: "x" })] }, { fields: [f({ value: "note more", left: "note" })] }, { openMenus: 1 }]) assert.equal(busy(s), true, JSON.stringify(s));
  for (const s of [{}, { fields: [], openMenus: 0 }, { fields: [f(), f({ type: "hidden", value: "id" }), f({ type: "radio", value: "a" }), f({ type: "checkbox", value: "a" }), f({ value: "base", hidden: true })] }, { fields: [f({ value: "note", left: "note" }), f({ left: "", focused: true })] }]) assert.equal(busy(s), false, JSON.stringify(s));
});

test("afterPost: what the app does with a POST's answer", () => {
  const at = { page: "home", params: { repo: "/q" } }, toast = { tone: "done", title: "Done." }, home = { page: "done", params: { repo: "/z" } };
  assert.deepEqual(afterPost({ ok: true, toast, location: "/?repo=/r" }, at), { toast, reload: true }); // a list stays as it is: the form's repository is no filter
  assert.deepEqual(afterPost({ ok: true, toast: null, location: "/" }, { page: "backlog", params: {} }), { reload: true });
  assert.deepEqual(afterPost({ ok: true, toast: null, location: "/?repo=/r" }, { page: "track", params: { repo: "/r", path: "/w" } }, false, false, home), { go: home, reload: true }); // any other page goes back to the last list
  assert.deepEqual(afterPost({ ok: true, toast: null, location: "/track?repo=%2Fr&path=%2Fw" }, at), { go: { page: "track", params: { repo: "/r", path: "/w" } }, reload: true });
  const confirm = { text: "Sure?", action: "/answer", fields: {}, label: "Merge" };
  assert.deepEqual(afterPost({ ok: false, confirm }, at), { confirm, reload: false });
  assert.deepEqual(afterPost({ ok: false, toast, location: "/?repo=/r" }, at), { toast, reload: false });
  for (const location of ["https://evil.example/track?x", "//evil.example/", "/trackers", "/release", "javascript:alert(1)"]) assert.deepEqual(afterPost({ ok: true, toast, location }, at), { toast, reload: true }, location);
});

test("confirmWaits: a confirm that comes while another tap's confirm is open does not take its place", () => {
  const open = { text: "Merge A?" }, asks = { ok: false, confirm: { text: "Stop B?" } };
  assert.equal(confirmWaits(asks, null, null), false);
  assert.equal(confirmWaits(asks, open, null), true);
  assert.equal(confirmWaits(asks, open, open), false); // the same tap asks again: its request changed
  assert.equal(confirmWaits({ ok: true }, open, null), false);
  assert.deepEqual(afterPost(asks, { page: "home", params: {} }, true, true).toast, { tone: "stop", title: "Another question is open.", text: "Answer or close it, then tap again.", sticky: true });
});

test("answered: what main.js does with a POST's answer, and what it leaves alone", () => {
  const home = { page: "home", repo: undefined, path: undefined }, track = { page: "track", repo: "/r", path: "/w" }, route = { page: "home", params: { repo: "/z" } }, onTrack = { page: "track", params: { repo: "/r", path: "/w" } }, under = { page: "home", params: { group: "status" } };
  const toast = { tone: "done", title: "Merged PR #7" }, ran = { ok: true, toast, location: "/" }, no = { ok: false, toast }, asks = { ok: false, confirm: { text: "Sure?" } }, own = { text: "Merge A?" }, other = { text: "Stop B?" };
  const does = (result, more = {}) => answered(result, { at: home, now: home, openConfirm: null, own: null, route, under, ...more });
  const none = { away: false, closes: false, stays: false, load: false };
  assert.deepEqual(does(ran), { ...none, toast, load: true }); // the place on screen: new data and no new address
  assert.deepEqual(does(no), { ...none, toast });
  assert.deepEqual(does({ ...ran, location: "/track?repo=/r&path=/w" }), { ...none, toast, go: { page: "track", params: { repo: "/r", path: "/w" } }, load: true });
  // Another page or track alone is a new address. The repository of a form is no filter for a list.
  for (const [now, on, location, go] of [[track, onTrack, "/?repo=/r", under], [home, route, "/?repo=/q", undefined], [track, onTrack, "/track?repo=/r&path=/v", { page: "track", params: { repo: "/r", path: "/v" } }]])
    assert.deepEqual(does({ ...ran, location }, { at: now, now, route: on }).go, go, location);
  // The confirm: an answer opens one, its own answer closes it, and no other tap's answer touches it.
  assert.deepEqual(does(asks), { ...none, confirm: asks.confirm });
  assert.deepEqual(does(asks, { openConfirm: own, own }), { ...none, confirm: asks.confirm }); // its request changed: the new question takes the old one's place
  for (const result of [ran, no]) {
    assert.equal(does(result, { openConfirm: own, own }).closes, true);
    assert.equal(does(result, { openConfirm: other }).closes, false);
    assert.equal(does(result, { openConfirm: other, own }).closes, false);
    assert.equal(does(result, { own }).closes, false);
  }
  const waits = does(asks, { openConfirm: other });
  assert.deepEqual(waits, { ...none, away: true, toast: waits.toast });
  assert.equal(waits.toast.title, "Another question is open.");
  // The person left: a toast, no way back and no confirm. Home's data is read again only for the same repository.
  assert.deepEqual(does(ran, { now: track }), { ...none, away: true, toast, load: true });
  assert.deepEqual(does(ran, { at: track, now: home }), { ...none, away: true, toast, load: true });
  assert.deepEqual(does(ran, { at: track, now: { ...track, repo: "/q" } }), { ...none, away: true, toast });
  assert.deepEqual(does(no, { now: track }), { ...none, away: true, toast });
  assert.equal(does(asks, { now: track, openConfirm: other }).toast.title, "Not done: it asks first.");
  assert.equal(does(ran, { now: track, openConfirm: own, own }).closes, true);
  // Start: a refusal stays in the form; when the form is gone it is a toast, and startDrafts has the text.
  assert.deepEqual(does({ ...ran, location: "/track?repo=/r&path=/w" }, { start: true }), { ...none, toast, go: { page: "track", params: { repo: "/r", path: "/w" } }, load: true }); // it ran: the form does not stay
  assert.deepEqual(does(no, { start: true }), { ...none, toast, stays: true });
  assert.deepEqual(does(no, { start: true, offScreen: true }), { ...none, away: true, toast });
  assert.deepEqual(does(no, { start: true, now: track }), { ...none, away: true, toast });
  assert.deepEqual(does(ran, { start: true, offScreen: true }), { ...none, away: true, toast, load: true });
});

test("main.js does what answered says, and decides nothing itself", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), call = "  const base = baseOf(state.route), next = answered(action === \"/refresh\" ? { ...result, location: null } : result, { at, now: placeNow(track), openConfirm: state.confirm, own: confirm, route: track ? { page: \"track\", params: { repo: at.repo } } : state.route, under: track ? toClosed(base, state.under) : listRoute(state.under), start, offScreen: start && !form.isConnected });\n", from = src.indexOf(call);
  assert.ok(from > src.indexOf("taps.end(tap, result.ok);"));
  const rest = src.slice(from + call.length, src.indexOf("\n};\n", from));
  assert.deepEqual([...rest.matchAll(/\bif \((.*?)\) /g)].map((m) => m[1]), ["next.confirm", "next.closes", "next.stays", "document.activeElement === document.body", "!result.lost", "next.toast", "next.go", "!moves", "next.load"]);
  assert.match(rest, /if \(next\.confirm\) update\(\{ confirm: \{ \.\.\.next\.confirm, request, track \}, shortcuts: null \}\);\n  else if \(next\.closes\) update\(\{ confirm: null \}\);\n/);
  assert.equal(rest.split("confirm: null").length, 2);
});

test("typedOf: what a person typed or picked in an open row is there again when the row is drawn anew, until its form's POST ran", () => {
  const field = (name, type = "text", value = "") => ({ name, type, value, checked: false }), hidden = (fields) => Object.entries(fields).map(([name, value]) => ({ name, value }));
  const form = (row, fields, inputs) => { const f = { closest: (s) => (s === "[data-row]" ? { dataset: { row } } : f), getAttribute: () => "/reply", querySelectorAll: (s) => (s === "input[type=hidden]" ? hidden(fields) : inputs) }; for (const i of inputs) i.closest = () => f; return f; };
  const make = (row = "r1", repo = "/r", ask = "a1") => { const i = { a: field("q0", "radio", "0"), b: field("q0", "radio", "1"), text: field("text") }; return { ...i, form: form(row, { card: "c", repo, expectAsk: ask }, [i.a, i.b, i.text]) }; };
  const root = { forms: [], querySelectorAll: () => root.forms }, typed = typedOf(root), one = make();
  root.forms = [one.form];
  one.text.value = "not on live data"; typed.note(one.text); one.b.checked = true; typed.note(one.b);
  const again = make("r1", "/another"), other = make("r2"), next = make("r1", "/r", "a2"); // the repository a tap comes back to is not the form's name
  root.forms = [again.form, other.form, next.form];
  typed.draw();
  assert.deepEqual([again, other, next].map((x) => [x.text.value, x.a.checked, x.b.checked]), [["not on live data", false, true], ["", false, false], ["", false, false]]); // another row and another question never inherit it
  again.text.value = ""; typed.note(again.text); // emptied by the person: it stays empty
  const third = make(); root.forms = [third.form]; typed.draw();
  assert.deepEqual([third.text.value, third.b.checked], ["", true]);
  third.text.value = "sent"; typed.note(third.text);
  const name = nameOf(third.form), sent = [third.a, third.b, third.text].map((f) => [f, f.value, f.checked]);
  third.form.closest = () => null; root.forms = []; // the row is closed while the POST runs: the form has no row any more
  assert.equal(typed.find(name, sent), null);
  const newer = make(); root.forms = [other.form, newer.form]; typed.draw(); // opened again, and typed on
  assert.equal(typed.find(name, sent), newer.form);
  newer.text.value = "sent, and more"; typed.note(newer.text);
  typed.forget(name, sent);
  const last = make(); root.forms = [last.form]; typed.draw();
  assert.deepEqual([last.text.value, last.b.checked], ["sent, and more", false]);
  typed.forget(name, [[last.text, "sent, and more", false]]);
  const end = make(); root.forms = [end.form]; typed.draw();
  assert.equal(end.text.value, "");
  typed.note({ closest: () => null }); // a field of no open row
});

// A form with its fields, as taps.js reads one. closest: the parts of the page that it is in.
const keptForm = (action, hiddens, inputs, row) => { const f = { closest: (s) => (s === "[data-row]" ? (row ? { dataset: { row } } : null) : f), getAttribute: () => action, querySelectorAll: (s) => (s === "input[type=hidden]" ? hiddens : inputs) }; for (const i of inputs) i.closest = () => f; return f; };
const store = (map = new Map()) => ({ getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, v) });

test("typedOf: what was typed on a track is there again on another tab of it and after a reload, and on no other track", () => {
  const disk = store(), load = () => { const root = { forms: [], querySelectorAll: () => root.forms }; return { root, typed: typedOf(root, savedMap("k", () => disk)) }; };
  const make = (track, tab) => { const text = { name: "text", type: "text", value: "" }; return { text, form: keptForm("/reply", [{ name: "card", value: "c1" }, { name: "repo", value: "/r" }, { name: "track", value: track }, { name: "tab", value: tab }], [text]) }; };
  const a = load(), one = make("/w/a", "overview");
  one.text.value = "use the old name"; a.typed.note(one.text);
  const b = load(), again = make("/w/a", "pr"), other = make("/w/b", "pr");
  b.root.forms = [again.form, other.form]; b.typed.draw();
  assert.deepEqual([again.text.value, other.text.value], ["use the old name", ""]);
  b.typed.forget(nameOf(again.form), sentOf(again.form));
  const c = load(), last = make("/w/a", "overview"); c.root.forms = [last.form]; c.typed.draw();
  assert.equal(last.text.value, "");
});

test("typedOf: an answer in the chat composer survives a redraw", () => {
  const root = { forms: [], querySelectorAll: (selector) => selector.includes("#answer form") ? root.forms : [] }, typed = typedOf(root, savedMap("k", () => store()));
  const text = { name: "text", type: "text", value: "My answer" }, form = keptForm("/reply", [{ name: "track", value: "/w/a" }, { name: "expectAsk", value: "q1" }], [text]);
  text.closest = (selector) => selector.includes("#answer form") ? form : null;
  typed.note(text); text.value = ""; root.forms = [form]; typed.draw();
  assert.equal(text.value, "My answer");
});

test("an open track: another one never opens with the editor, a closed one leaves nothing in the address, and a chat stays mounted on the other tabs", () => {
  const list = { page: "home", params: { repo: "/r", peek: "/w/a", tab: "design", edit: "1" } };
  assert.equal(hrefOf(toPeek(list, "/w/b")), hrefOf({ page: "home", params: { repo: "/r", peek: "/w/b", tab: "design" } }));
  assert.equal(hrefOf(toClosed(list)), hrefOf({ page: "home", params: { repo: "/r" } }));
  const d = (kind, track = "/w/a", id = "s1") => ({ place: { track }, chat: { id }, pane: { kind } }), on = chatShown(null, d("chat"));
  assert.ok(on);
  assert.deepEqual([chatShown(null, d("doc")), chatShown(on, d("doc")), chatShown(on, d("doc", "/w/b")), chatShown(on, d("doc", "/w/a", "s2")), chatShown(on, null)], [null, on, null, null, null]);
});

test("typedOf: an edit of a document keeps the base, the branch and the file it began from, and says that it is there until it is forgotten", () => {
  const disk = store(), root = { forms: [], querySelectorAll: () => root.forms }, load = () => typedOf(root, savedMap("k", () => disk));
  const make = (base, branch = "feat/x") => { const text = { name: "text", type: "textarea", value: base }, h = { base: { name: "base", value: base }, branch: { name: "branch", value: branch }, file: { name: "file", value: "docs/d.md" } }; return { text, ...h, form: keptForm("/doc", [{ name: "repo", value: "/r" }, { name: "track", value: "/w/a" }, { name: "tab", value: "design" }, h.file, h.branch, h.base], [text]) }; };
  const one = make("# One\n"), typed = load();
  assert.equal(typed.edits("/w/a", "design"), false);
  one.text.value = "# One, better\n"; typed.note(one.text);
  const later = load(), now = make("# Two\n", "feat/y"); // the file and the branch changed since
  root.forms = [now.form]; later.draw();
  assert.deepEqual([now.text.value, now.base.value, now.branch.value], ["# One, better\n", "# One\n", "feat/x"]); // the server merges against the old base, and refuses the old branch
  assert.deepEqual([later.edits("/w/a", "design"), later.edits("/w/a", "plan"), later.edits("/w/b", "design")], [true, false, false]);
  const name = nameOf(now.form), sent = sentOf(now.form); // Save is pressed, and the person goes on typing in the editor that was opened again
  const more = make("# Two\n"); root.forms = [more.form]; later.draw();
  assert.equal(later.find(name, sent), more.form);
  more.text.value = "# One, better still\n"; later.note(more.text);
  later.forget(name, sent);
  const next = make("# Agent's\n"); root.forms = [next.form]; load().draw();
  assert.deepEqual([next.text.value, next.base.value], ["# One, better still\n", "# One, better\n"]); // the newer text stays, and is merged against the text that was saved
  later.forget(nameOf(next.form), sentOf(next.form));
  assert.equal(load().edits("/w/a", "design"), false);
});

test("savedMap: with no storage, or a full one, the texts last until the next load", () => {
  for (const s of [() => { throw new Error("denied"); }, () => ({ getItem: () => "not json", setItem() { throw new Error("full"); } })]) { const m = savedMap("k", s); m.set("a", "x"); assert.deepEqual([m.get("a"), m.has("b"), m.keys()], ["x", false, ["a"]]); m.delete("a"); assert.equal(m.has("a"), false); }
});

test("answered: a tap in the open track stays on that track, beside the list too; when its answer leads to the list, the track closes", () => {
  const at = { page: "track", repo: "/r", path: "/w/a" }, base = routeOf("/?group=status&peek=/w/a&tab=pr"), says = (location, now = at) => answered({ ok: true, location }, { at, now, openConfirm: null, own: null, route: { page: "track", params: { repo: "/r" } }, under: toClosed(base) });
  assert.deepEqual([says("/track?repo=/r&path=/w/a&tab=pr").go, says("/track?repo=/r&path=/w/a&tab=pr").load], [undefined, true]);
  assert.equal(hrefOf(says("/?repo=/r").go), "/?group=status");
  assert.deepEqual([says("/?repo=/r", { ...at, path: "/w/b" }).away, says("/?repo=/r", { ...at, path: "/w/b" }).go], [true, undefined]); // the person looks at another track by now
});

test("typedOf: the texts of a track that is gone are there to read, and only what a person typed", () => {
  const typed = typedOf({ querySelectorAll: () => [] }, savedMap("k", () => store())), type = (action, hiddens, name, value) => { const f = { name, type: "text", value }; keptForm(action, hiddens, [f]); typed.note(f); };
  const track = { name: "track", value: "/w/a" };
  type("/reply", [{ name: "card", value: "c" }, track], "text", "use the old name");
  type("/doc", [track, { name: "tab", value: "plan" }, { name: "base", value: "# Old" }, { name: "branch", value: "b" }], "text", "# New");
  type("/reply", [{ name: "track", value: "/w/b" }], "text", "another one");
  assert.deepEqual([typed.of("/w/a"), typed.of("/w/c")], [["use the old name", "# New"], []]);
});

test("main.js: an edit that was not saved opens its editor again; a save that worked and Cancel end it", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  for (const line of ["const route = reopened(named(to, shapeNow()));", "if (result?.ok) typed.forget(sentAs, sent);", 'if (cancelled) typed.forget(nameOf(cancelled), sentOf(cancelled));']) assert.ok(src.includes(line), line);
  assert.ok(src.indexOf("if (result?.ok) typed.forget(sentAs, sent);") < src.indexOf("if (!drawn.isConnected || leftPlace(at, placeNow(true))) return;")); // also when the person left while it ran
});

test("main.js: a click that opens a row selects it, and the opened part takes the focus, never its text box", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  for (const line of ["select(b.dataset.open);", 'inside: !!at(".hopen, .track")', 'root.querySelector(".hopen")?.focus({ preventScroll: true })', 'row?.querySelector(".htt, .hin").scrollIntoView({ block: "nearest" })', "useEffect(() => typed.draw());", "typed.forget(sentAs, sent);", 'if (e.key !== "Escape" && at("summary")) return;']) assert.ok(src.includes(line), line);
});

test("main.js: Enter and o press what the row marks and n opens Start work", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  for (const line of ['if (r.act === "run") cur?.querySelector("[data-do]")?.click();', 'if (r.act === "open") cur?.querySelector("[data-out]")?.click();', 'if (r.act === "start") root.querySelector("a[data-start]")?.click();']) assert.ok(src.includes(line), line);
  assert.match(src, /under: underOf\(here\(\), hrefOf\(named\(listRoute\(read\(LIST\)\), shapeNow\(\)\)\)\)/); // the way back from a track, also after a reload
});

test("main.js: a title, Space, and j and k open and move the peek through logic.js; a tab's arrows replace the address", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  for (const line of ['if (!a.matches(".htt, .hti")) return go(route, onlyEdit(state.route, route));', "go(toPeek(state.route, route.params.path));", "go(toPeek(state.route, rowsNow().find((r) => r.key === key)?.path), true, true);", "mark(selected());", 'go(routeOf(next.getAttribute("href")), true);', 'typing = !!at("input, textarea, select, [contenteditable]")']) assert.ok(src.includes(line), line);
  assert.equal(src.split("new EventSource(").length, 2); // one stream of the page; the chat's is chat.js's
  assert.ok(src.indexOf("e.button !== 0 || e.metaKey || e.ctrlKey") > 0 && src.indexOf("e.button !== 0 || e.metaKey || e.ctrlKey") < src.indexOf('a.matches(".htt, .hti")')); // with a modifier key the browser opens the track's own page
});

test("leftPlace: another page or another repository is a move; the same place is not", () => {
  const at = { page: "home", repo: "/r/a" };
  assert.equal(leftPlace(at, { page: "home", repo: "/r/a" }), false);
  assert.equal(leftPlace(at, { page: "backlog", repo: "/r/a" }), true);
  assert.equal(leftPlace(at, { page: "home", repo: "/r/b" }), true);
});

test("leftPlace: another track is a move; another tab of the same track is not", () => {
  const place = (url) => { const { page, params } = routeOf(TRACK_PATH + url); return { page, repo: params.repo, path: params.path }; }, at = place("?repo=/r&path=/w/a&tab=design");
  assert.equal(leftPlace(at, place("?repo=/r&path=/w/a&tab=plan")), false);
  assert.equal(leftPlace(at, place("?repo=/r&path=/w/b&tab=design")), true);
});

test("elsewhere: an address that names no repository is the one the server shows first; a tab, a dialog and every list are the same place", () => {
  const r = (url) => routeOf(url.replace("/track", TRACK_PATH)), is = (a, b, first) => elsewhere(r(a), r(b), first);
  for (const [a, b] of [["/track?path=/w/a&tab=design", "/track?repo=/r&path=/w/a&tab=plan"], ["/", "/?repo=/r"], ["/?repo=/r", "/backlog?repo=/r"], ["/", "/?repo=/q"], ["/done?repo=/r", "/start?repo=/q"]]) { assert.equal(is(a, b, "/r"), false, a); assert.equal(is(b, a, "/r"), false, b); }
  for (const [a, b] of [["/track?path=/w/a", "/track?repo=/q&path=/w/a"], ["/track?repo=/r&path=/w/a", "/track?repo=/r&path=/w/b"], ["/?repo=/r", "/track?repo=/r&path=/w/a"], ["/track?repo=/r", "/?repo=/r"]]) assert.equal(is(a, b, "/r"), true, a + " " + b);
  assert.equal(is("/track?path=/w/a", "/track?repo=/r&path=/w/a", undefined), true); // not known yet
  // Beside the list: the worktree alone says which track it is, so its full page and another filter of the list are the same place, and no answer is dropped.
  for (const b of ["/?repo=/q&peek=/w/a&tab=plan", "/?group=status&peek=/w/a", "/track?repo=/r&path=/w/a"]) assert.equal(is("/?peek=/w/a", b, "/r"), false, b);
  for (const b of ["/", "/?peek=/w/b", "/?peek="]) assert.equal(is("/?peek=/w/a", b, "/r"), true, b);
});

test("afterPost: a person who moved to another repository stays there, and a confirm for the old one says nothing ran", () => {
  const at = { page: "home", params: { repo: "/q" } }, toast = { tone: "done", title: "Done." };
  for (const location of ["/?repo=/r", "/track?repo=/r&path=/w"]) assert.deepEqual(afterPost({ ok: true, toast, location }, at, true), { toast, reload: false });
  assert.deepEqual(afterPost({ ok: false, toast }, at, true), { toast, reload: false });
  assert.deepEqual(afterPost({ ok: false, confirm: { text: "Sure?" } }, at, true), { toast: { tone: "stop", title: "Not done: it asks first.", text: "Go back to where you tapped and tap again.", sticky: true }, reload: false });
});

// The components use no hook (but Chat, which stays closed here: chat.test.js draws it), so a vnode tree opens with plain calls. Each node: { tag, props, kids }, or a text.
const nodes = (v) => {
  if (v == null || typeof v === "boolean") return [];
  if (Array.isArray(v)) return v.flatMap(nodes);
  if (typeof v !== "object") return [String(v)];
  if (v.type === Chat) return [{ tag: "chat", key: v.key, props: v.props, kids: [] }];
  if (typeof v.type === "function") { const out = nodes(v.type(v.props)); if (v.type === Icon || v.type === Markdown) for (const n of out) n.html = true; return out; }
  return [{ tag: v.type, key: v.key, props: v.props, kids: nodes(v.props.children) }];
};
const walk = (list) => list.flatMap((n) => (typeof n === "string" ? [] : [n, ...walk(n.kids)]));
const all = (v) => walk(nodes(v));
const FULL = { card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", title: "Full access run", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main" };
const REQUESTS = [
  { id: "p1", kind: "permission", backend: "files", run_card: "c1", tool: "Bash", note: "once", card: { command: "rm x", why: "old" }, questions: [], choices: [] },
  { id: "k1", kind: "cleanup", backend: "files", worktree: "/w/kept", workspace: "w1", questions: [{ text: "Kept." }], choices: [["Try again", "Leave it"]] },
  { id: "m1", kind: "question", backend: "files", run_card: "c1", questions: [{ text: "Which *ones*?", multi: true, hints: ["the first", ""] }, { text: "And?" }], choices: [["A", "B"], ["C", "D"]] },
  { id: "q1", kind: "question", backend: "files", run_card: "c1", questions: [{ text: "One `of`?", hints: ["hint <a>", ""] }], choices: [["A", "B"]], unready: { label: "B", why: "no", stuck: false } },
];
const ASKS = [{}, { ask: { id: "a1", questions: [{ text: "Which?", options: ["A", "B"] }] } }, { ask: { id: "a2", questions: [{ text: "Which?", options: [] }] } }, { ask: { id: "a3", questions: [{ text: "Which?", options: ["A", "B"] }, { text: "Why?", options: [] }] } }, { reply: false, runState: "asking", approve: { text: "Bash: touch <x>", id: "s1" } }];
// Home's data (GET /api/home) from a seed.
const homeData = async ({ full = {}, requests = [], over = {}, change = () => {}, changed = false, links = [] } = {}) => {
  const f = fakeCore(over); seed(f, { release: true });
  const files = f.store.get("forge.muster.").files;
  files.runs.push({ ...FULL, ...full }); files.requests.push(...structuredClone(requests)); change(f, files);
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links, changedCode: () => changed });
  return JSON.parse((await app({ ...rq("/api/home"), query: new URLSearchParams("repo=/r/forge"), other: "http://127.0.0.1:8803" })).body);
};
const CASES = [...ASKS.map((full) => ({ full })), { requests: REQUESTS }, { links: [{ name: "mini", url: "https://mini.example" }], changed: true, over: { up: () => false } },
  { change: (f) => { f.core.repos[0].data.worktrees.length = 1; f.core.repos[0].data.drafts = []; f.core.repos[0].error = "gh failed"; } },
  { change: (f) => { f.core.repos.push({ ...f.core.repos[0], root: "/q/forge", data: { ...f.core.repos[0].data, worktrees: [], drafts: [] } }); } },
  { change: (f) => { f.core.repos[0].data.prs = [{ id: "P1", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }]; }, over: { agents: () => [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }] } },
  { change: (f) => { f.store.delete(f.core.issuesKey(null, "/r/forge")); } }];

test("no view writes a field's state, every row is named, and only Icon and Markdown set HTML", async () => {
  let fields = 0;
  for (const c of CASES) {
    const home = await homeData(c), draw = (open = null) => all(html`<${Lists} at=${placeOf(routeOf("/"))} home=${home} open=${open} />`), shown = rowsOf(home, "home"), list = [...draw(), ...shown.flatMap((r) => draw(r.key)), ...all(html`<${Lists} at=${placeOf(routeOf("/done"))} home=${home} /><${Lists} at=${placeOf(routeOf("/backlog?repo=/r/forge"))} home=${home} />`), ...all(html`<${Toasts} list=${[]} /><${Confirm} confirm=${{ text: "", action: "/a", fields: {}, label: "" }} back="/" />`)];
    for (const n of list) {
      if (n.tag === "textarea" || (n.tag === "input" && ["checkbox", "text", "search", "password"].includes(n.props.type))) { fields++; assert.ok(!("value" in n.props) || n.props.type === "checkbox", n.props.name); }
      if (n.tag === "input" || n.tag === "textarea") assert.ok(!("checked" in n.props), n.props.name);
      if ("dangerouslySetInnerHTML" in n.props) assert.ok(n.html, n.tag);
    }
    const rows = (l) => l.map((r) => [r.key, r.lane].join(" ")).sort();
    assert.deepEqual(draw().filter((n) => "data-row" in n.props).map((n) => [n.props["data-row"], n.props["data-lane"]].join(" ")).sort(), rows(shown));
    assert.deepEqual(shown.length, home.lanes.filter((l) => ["needs", "flight"].includes(l.key)).flatMap((l) => l.rows).length); // no row of the server is lost
  }
  assert.ok(fields > 10);
});

test("release choices carry the current browser address", () => {
  globalThis.location = { pathname: "/track", search: "?path=%2Fw%2Fx&tab=pr", hash: "#here" };
  try {
    for (const label of ["Release now", "Roll back"]) {
      const q = { id: "r1", questions: [{ html: "Go?", multi: false, choices: [{ label, href: "http://127.0.0.1:8803/release?id=r1&repo=%2Fr%2Fforge&pick=" + encodeURIComponent(label) }] }] };
      const href = all(html`<${Ask} ask=${{ requests: [q] }} />`).find((n) => n.tag === "a").props.href;
      assert.equal(new URL(href).searchParams.get("back"), "/track?path=%2Fw%2Fx&tab=pr#here");
    }
  } finally { delete globalThis.location; }
});

test("Ask: a choice is a button, a release choice is a link, and a request is keyed by its id", () => {
  const q = { id: "r1", kind: "build", caption: "Review", tool: null, note: null, permission: null, typed: null, cleanup: null, questions: [{ html: "<p>Go?</p>", multi: false, choices: [{ label: "Release now", hint: "", rec: true, disabled: false, href: "http://127.0.0.1:8803/release?id=r1" }, { label: "Wait", hint: "", rec: false, disabled: true }] }] };
  const v = html`<${Ask} ask=${{ requests: [q, { ...q, id: "r2" }] }} repo="/r" />`, list = all(v);
  assert.deepEqual(list.filter((n) => n.tag === "button" && n.props.name === "pick").map((n) => [n.props.value, n.props.class, n.props.disabled]).slice(0, 1), [["Wait", "outline", true]]);
  assert.deepEqual(list.filter((n) => n.tag === "a").map((n) => [n.props.class, n.props.href]).slice(0, 1), [["btn rec", "http://127.0.0.1:8803/release?id=r1"]]);
  assert.deepEqual(list.filter((n) => n.props.dangerouslySetInnerHTML).map((n) => [n.html, n.props.dangerouslySetInnerHTML.__html]).slice(0, 1), [[true, "<p>Go?</p>"]]);
  assert.deepEqual(v.type(v.props).props.children.map((c) => c.key), ["r1", "r2"]);
});

test("a Reply is keyed by its run and the question it answers, so typed text or a picked answer never moves to another question or run", () => {
  const key = (card, expectAsk, questions) => { const v = html`<${Ask} ask=${{ reply: { card, expectAsk, questions } }} repo="/r" />`; return v.type(v.props).key; };
  for (const questions of [[], [{ text: "A?", options: ["x"] }], [{ text: "A?", options: ["x"] }, { text: "B?", options: [] }]]) {
    assert.equal(key("c", "a1", questions), "c:a1");
    assert.notEqual(key("c", "", questions), key("d", "", questions)); // a Reply with no question: the run tells them apart
  }
  const approve = (card) => { const v = html`<${Ask} ask=${{ approve: { card, id: "s1", text: "ls" } }} repo="/r" />`; return v.type(v.props).key; };
  assert.notEqual(approve("c"), approve("d"));
});

test("the toasts and the confirm", () => {
  const toast = all(html`<${Toasts} list=${[{ tone: "stop", title: "No", text: "why", sticky: true, key: "Nowhy" }]} />`).find((n) => n.tag === "output");
  assert.deepEqual([toast.key, toast.props.class, toast.props["data-sticky"], toast.props["data-key"]], ["Nowhy", "toast t-stop", 1, "Nowhy"]);
  const list = all(html`<${Confirm} confirm=${{ text: "Merge now?", action: "/answer", fields: { id: "r1", q0: ["A", "B"], confirmed: "t" }, label: "Merge" }} back="/?repo=%2Fr" />`);
  assert.deepEqual(list.filter((n) => n.tag === "input").map((n) => [n.props.type, n.props.name, n.props.value]), [["hidden", "id", "r1"], ["hidden", "q0", "A"], ["hidden", "q0", "B"], ["hidden", "confirmed", "t"]]);
  assert.deepEqual(list.filter((n) => n.tag === "a").map((n) => [n.props.href, "data-close" in n.props]), Array(3).fill(["/?repo=%2Fr", true]));
  assert.equal(list.find((n) => n.tag === "button").props.class, "danger");
  assert.ok(!list.some((n) => n.tag === "iframe" || n.tag === "dialog"));
});

test("matches: every word must be in the text; an empty search matches all", () => {
  assert.equal(matches("614 the engine suite fails bug", "engine  FAILS"), true);
  assert.equal(matches("614 the engine suite", "engine relay"), false);
  assert.equal(matches("614 the engine", "#614"), true);
  for (const q of ["", "  ", null]) assert.equal(matches("x", q), true);
});

// The Start form's data (GET /api/start) from a seed.
const START_RUN = (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\n" } : {});
const startData = async (q, run = START_RUN, over = {}) => {
  const f = fakeCore(over, run); seed(f);
  return JSON.parse((await createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" })({ ...rq("/api/start"), query: new URLSearchParams(q) })).body);
};
// The dialog as main.js draws it: opened with params, then steps, each [name, value] a choice (startChoose).
const startTree = (data, { params = { repo: "/r/forge" }, steps = [], ...props } = {}) => {
  const { pick, said } = steps.reduce((at, [name, value]) => startChoose(at, name, value), { pick: data?.places ? startFill(data, startDrafts().open(params)) : startDrafts().open(params), said: props.said ?? null });
  return all(html`<${Start} data=${data} pick=${pick} retry="/start" form=${startKey(params)} draft=${!!params.draft} ...${props} said=${said} />`);
};
const picks = (list, name) => list.filter((n) => n.tag === "button" && n.props["data-pick"] === name), pressed = (list, name) => picks(list, name).filter((n) => n.props["aria-pressed"] === "true").map((n) => n.props.value);
const options = (list, name) => walk(list.find((n) => n.tag === "select" && n.props["data-pick"] === name).kids).filter((n) => n.tag === "option");
const startButton = (list) => { const b = list.find((n) => n.tag === "button" && n.props.class === "hb key"); return [txt(b), !!b.props.disabled]; };

test("Start: each question with its choices, the picked ones pressed, and no field's text is written", async () => {
  const data = await startData("repo=/r/forge"), list = startTree(data, { params: { repo: "/r/forge", issue: "7" } });
  assert.deepEqual(list.filter((n) => n.props.role === "group").map((n) => n.props["aria-label"]), ["Repo", "What to do", "Where it works", "It may decide", "Agent"]);
  assert.deepEqual(["repo", "issue", "place", "mode"].map((k) => [picks(list, k).length, pressed(list, k)]), [[1, ["/r/forge"]], [1, [7]], [3, ["terminal"]], [3, ["ask"]]]);
  assert.deepEqual(picks(list, "place").map(txt), data.places.map((p) => p.label + p.text));
  assert.deepEqual(picks(list, "mode").map((n) => [txt(n), n.props.title]), data.modes.map(([, label, text]) => [label, text]));
  assert.deepEqual([options(list, "kind"), options(list, "model")].map((os) => os.map((o) => [txt(o), !!o.props.selected])), [[["Claude Code", true], ["Codex", false]], [["Default model", true], ["haiku", false], ["sonnet", false], ["opus", false], ["fable", false]]]);
  for (const n of list.filter((n) => n.tag === "textarea" || (n.tag === "input" && n.props.type !== "hidden"))) assert.ok(!("value" in n.props) && !("checked" in n.props), n.props["data-pick"]);
  assert.ok(!list.some((n) => n.tag === "iframe" || n.tag === "dialog"));
});

test("Start: a place or an agent that is off is there, disabled, with its reason; the button says what is missing", async () => {
  const data = await startData("repo=/r/forge", START_RUN, { up: (how) => how === "forge" }), none1 = startTree(data, { steps: [["text", "Fix it"]] }), terminal = picks(none1, "place")[0], forge = ["place", "forge"], list = startTree(data, { steps: [forge] });
  assert.deepEqual([txt(terminal), terminal.props.disabled, pressed(none1, "place"), startButton(none1)], ["Terminal" + data.places[0].off, true, [], ["Pick where it works", true]]); // the server's own place is off: no other one is picked
  const codex = options(list, "kind")[1], note = (l) => l.filter((n) => n.props.class === "wnote").map(txt);
  assert.deepEqual([txt(codex), codex.props.disabled, note(list)], ["Codex", true, ["Forge cannot start Codex. Pick another agent or another place."]]); // before any tap (#861)
  assert.deepEqual([startButton(list), startButton(startTree(data, { steps: [forge, ["text", "Fix it"]] })), startButton(startTree(null)), startButton(startTree(data, { steps: [forge, ["issue", 7]] }))], [["Say what to do first", true], ["Start", false], ["Start", true], ["Start", false]]);
  const open = await startData("repo=/r/forge"), moved = startTree(open, { steps: [["text", "Fix it"], ["kind", "codex"], ["place", "forge"]] });
  const beside = (l) => txt(l.find((n) => /\bsaid\b/.test(n.props.class ?? "")));
  assert.deepEqual([beside(moved), note(moved), beside(list)], ["Forge cannot start Codex. Pick another agent or another place.", [], ""]); // the reason of the agent the button names is beside the button, once
  assert.deepEqual([startButton(moved), options(moved, "kind").filter((o) => o.props.selected).map(txt)], [["Pick another agent", true], ["Codex"]]);
  const none = startTree(await startData("repo=/r/forge", START_RUN, { up: () => false }), { steps: [["text", "Fix it"]] });
  assert.deepEqual([pressed(none, "place"), picks(none, "place").every((n) => n.props.disabled), startButton(none)], [[], true, ["Pick where it works", true]]);
});

test("Start: the repositories to pick from, loading, a failed load, a failed read over the form, and what the server said", async () => {
  const first = startTree({ repo: null, repos: [{ root: "/r/a", label: "a", icon: "box" }, { root: "/r/b", label: "b", icon: "leaf" }] }, { params: {} });
  assert.deepEqual([picks(first, "repo").map((n) => n.props.value), pressed(first, "repo"), startButton(first)], [["/r/a", "/r/b"], [], ["Pick a repo first", true]]);
  assert.ok(first.some((n) => n.tag === "textarea")); // the person can type before that
  const busy = startTree(null);
  assert.ok(busy.some((n) => n.kids.includes("Loading the issues")) && busy.some((n) => n.props.class === "wbones") && busy.some((n) => n.tag === "textarea"));
  const again = (l) => l.filter((n) => n.props.class === "hlink").map((n) => [txt(n), n.props.href]);
  assert.deepEqual(again(startTree(null, { failed: true, retry: "/start?repo=x" })), [["Try again", "/start?repo=x"]]);
  const data = await startData("repo=/r/forge"), says = (said) => { const l = startTree(data, { said, steps: [] }); return [l.filter((n) => /\bsaid\b/.test(n.props.class ?? "")).map((n) => [n.props.class, txt(n)]), l.filter((n) => n.props.class === "wbad").map(txt)]; };
  assert.deepEqual(again(startTree(data, { failed: true })), [["Try again", "/start"]]);
  assert.deepEqual(says({ text: "No.", bad: true, field: null }), [[["said bad", "No."]], []]);
  assert.deepEqual(says(null), [[["said", ""]], []]); // a start on its way: the button says the step, the line nothing
  for (const field of ["repo", "what", "place", "kind", "model"]) assert.deepEqual(says({ text: "No.", bad: true, field }), [[["said bad", ""]], ["No."]], field); // beside its question, once
});

test("Start: while another repo's choices load, or did not load, those of the one before are not there to tap", async () => {
  const data = await startData("repo=/r/forge"), two = { ...data, repos: [...data.repos, { root: "/r/b", label: "b", icon: "leaf" }] };
  for (const failed of [false, true]) {
    const list = startTree(two, { failed, steps: [["repo", "/r/b"]] });
    assert.deepEqual([pressed(list, "repo"), picks(list, "place").length, picks(list, "mode").length, list.filter((n) => n.tag === "select").length, startButton(list)], [["/r/b"], 0, 0, 0, ["Start", true]]);
  }
});

test("Start: the picked issue has its plate in every state of the list, and what is sent is what is drawn, or nothing", async () => {
  const data = await startData("repo=/r/forge"), other = data.issues.map((i) => ({ ...i, number: 9 })), params = { repo: "/r/forge", issue: "7" }, off = "Pick an open issue, or remove #7";
  for (const [name, d, plate, button] of [["listed", data, "#7 Seven", ["Start", false]], ["not read", { ...data, issues: null }, "#7 ", ["Start", false]], ["loading", null, "#7 ", ["Start", true]],
    ["none open", { ...data, issues: [] }, "#7 is not open now", [off, true]], ["closed", { ...data, issues: other }, "#7 is not open now", [off, true]]]) for (const steps of [[], [["text", "Fix it"]], [["q", "zzz"]]]) {
    const at = [name, ...steps].join(), list = startTree(d, { params, steps }), drawn = picks(list, "issue").filter((n) => n.props["aria-pressed"] === "true"), { pick } = steps.reduce((x, [k, v]) => startChoose(x, k, v), { pick: d ? startFill(d, startDrafts().open(params)) : startDrafts().open(params) });
    assert.deepEqual([drawn.map(txt), startButton(list)], [[plate], button], at);
    assert.deepEqual(startBody(d, pick)?.issue ?? null, button[1] ? null : drawn[0].props.value, at);
  }
  assert.deepEqual(pressed(startTree(null, { params, failed: true }), "issue"), [7]);
  const removed = startTree({ ...data, issues: other }, { params, steps: [["text", "Fix it"], ["issue", 7]] }); // a tap on the plate: now the text alone is the work
  assert.deepEqual([pressed(removed, "issue"), startButton(removed)], [[], ["Start", false]]);
});

test("Start: the issue search: its words, no match, no issues, and a list that did not load", async () => {
  const data = await startData("repo=/r/forge"), at = (d, ...steps) => startTree(d, { steps }), says = (l) => l.filter((n) => n.props.class === "wnote" || n.props["data-empty"]).map(txt);
  assert.equal(at(data).find((n) => n.props["data-pick"] === "q").props.placeholder, "Or find an issue in forge");
  assert.deepEqual(says(at(data, ["q", "zzz"])), ["No open issue in forge matches “zzz”.You can describe the work above instead.Clear the search"]);
  const picked = at(data, ["issue", 7], ["q", "zzz"]);
  assert.deepEqual([pressed(picked, "issue"), startButton(picked)], [[7], ["Start", false]]); // what is chosen is always in sight
  assert.deepEqual(says(at({ ...data, issues: [] })).slice(0, 1), ["No open issues in forge. Describe the work above."]);
  assert.match(says(at({ ...data, issues: null }))[0], /^GitHub did not answer, so the open issues of forge are not listed\. Try again$/);
});

test("unanswered: a POST with no JSON answer may have run; one that was too long did not", () => {
  const { toast, lost } = unanswered(413);
  assert.deepEqual([toast.title, toast.text, !!lost], ["The text is too long. Nothing ran.", "", false]);
  for (const [status, title] of [[undefined, "Could not reach web Home."], [500, "That failed."]]) assert.deepEqual([unanswered(status).lost, unanswered(status).toast.title, /^It may have run/.test(unanswered(status).toast.text)], [true, title, true]);
});

// What each view draws, asserted on the views themselves.
const txt = (n) => (typeof n === "string" ? n : n.kids.map(txt).join(""));
const hidden = (n) => Object.fromEntries(walk(n.kids).filter((x) => x.tag === "input" && x.props.type === "hidden").map((x) => [x.props.name, x.props.value]));
test("Allow is drawn before Deny and a confirm page has no reload tag and no script", () => {
  assert.ok(CSS.includes(".rq button[value=allow]{order:-1}")); // Enter in the reason box presses the form's first button, Deny; Allow is still drawn first
  const page = confirmPage({ text: "Archive?", action: "/archive", fields: { track: "/w/x", tab: "design", repo: "/r" }, label: "Archive", back: "/track?repo=%2Fr&path=%2Fw%2Fx" });
  assert.ok(page.includes("Archive?") && !/forge-refresh|http-equiv="refresh"|<script/.test(page));
});

const REQ = (over) => ({ id: "r1", kind: "question", caption: "Question", tool: null, note: null, permission: null, typed: null, cleanup: null, questions: [{ html: "<p>x</p>", multi: false, choices: [{ label: "A", hint: "", rec: false, disabled: false }] }], ...over });

test("Ask: each request's forms carry its id and repository; a permission, a typed note and a cleanup folder are drawn", () => {
  const multi = { html: "<p>m</p>", multi: true, choices: [{ label: "B", hint: "", rec: false, disabled: false }] };
  const rqs = all(html`<${Ask} ask=${{ requests: [REQ({ id: "p1", caption: "Permission", permission: { command: "rm x", why: "old" }, questions: [] }), REQ({ id: "t1", typed: "or type a note" }),
    REQ({ id: "k1", caption: "Cleanup", cleanup: { worktree: "/w/kept", workspace: "w1", guidance: "Back it up." } }), REQ({ id: "m1", questions: [multi, multi] })] }} repo="/r" />`).filter((n) => n.props.class === "rq");
  assert.deepEqual(rqs.map((rq) => walk(rq.kids).filter((n) => n.tag === "form").map(hidden)), [[{ id: "p1", repo: "/r" }], [{ id: "t1", repo: "/r" }, { id: "t1", repo: "/r" }], [{ id: "k1", repo: "/r" }], [{ id: "m1", repo: "/r" }]]);
  const of = (i, tag, c) => walk(rqs[i].kids).filter((n) => n.tag === tag && (c === undefined || n.props.class === c));
  assert.deepEqual([txt(of(0, "code")[0]), of(0, "button").map((n) => [n.props.name, n.props.value])], ["rm x", [["act", "deny"], ["act", "allow"]]]);
  const note = of(1, "input").find((n) => n.props.type === "text");
  assert.deepEqual([note.props.name, note.props.placeholder, txt(of(1, "button").at(-1))], ["text", "or type a note", "Send note"]);
  assert.deepEqual(of(2, "code").map(txt), ["/w/kept", "w1"]);
  assert.ok(of(2, "p").some((n) => txt(n) === "Back it up."));
  assert.deepEqual(of(3, "input").map((n) => [n.props.type, n.props.name]), [["hidden", "id"], ["hidden", "repo"], ["checkbox", "q0"], ["checkbox", "q1"]]);
});

test("Ask: an approval and every Reply form carry what they answer; a multi-question Reply sends option indexes and requires each answer", () => {
  const approve = all(html`<${Ask} ask=${{ approve: { card: "f1", id: "s1", text: "rm <x>" } }} repo="/r" />`);
  assert.deepEqual([hidden(approve.find((n) => n.tag === "form")), approve.find((n) => n.tag === "code").kids, approve.filter((n) => n.tag === "button").map((n) => [n.props.name, n.props.value])], [{ card: "f1", expect: "s1", repo: "/r" }, ["rm <x>"], [["act", "deny"], ["act", "allow"]]]);
  const reply = (questions) => all(html`<${Ask} ask=${{ reply: { card: "c", expectAsk: "a1", questions } }} repo="/r" />`), want = { card: "c", repo: "/r", expectAsk: "a1" };
  assert.deepEqual(reply([]).filter((n) => n.tag === "form").map(hidden), [want]);
  const multi = reply([{ text: "A?", options: ["x", "y"] }, { text: "B?", options: [] }]);
  assert.deepEqual(multi.filter((n) => n.tag === "form").map(hidden), [want, want]);
  assert.deepEqual(multi.filter((n) => n.tag === "input" && n.props.type !== "hidden" && n.props.name?.startsWith("q")).map((n) => [n.props.type, n.props.name, n.props.value ?? null, n.props.required]), [["radio", "q0", 0, true], ["radio", "q0", 1, true], ["text", "q1", null, true]]);
});

test("Start: a draft is shown and not asked about; the address of a form posted with no app fills the text", async () => {
  const draft = await startData("repo=/r/forge&draft=web-home"), list = startTree(draft, { params: { repo: "/r/forge", draft: "web-home" }, steps: [["place", "sandboxed"]] });
  assert.equal(txt(list.find((n) => n.props.class === "wdraft")), draft.draft.title + draft.draft.line);
  assert.ok(!list.some((n) => n.tag === "textarea" || n.props["data-pick"] === "q"));
  assert.deepEqual([startButton(list), list.find((n) => n.tag === "select" && n.props["data-pick"] === "model").props.disabled], [["Start", false], true]); // that run uses the engine's model
  const data = await startData("repo=/r/forge"), state = (params) => { const l = startTree(data, { params: { repo: "/r/forge", ...params } }); return [l.find((n) => n.tag === "textarea").props.defaultValue, l.find((n) => n.props["data-pick"] === "also")?.props.defaultChecked]; };
  assert.deepEqual(state({}), ["", undefined]); // an issue is offered only beside text
  assert.deepEqual(state({ title: "T", brief: "B\nC", also: "on" }), ["T\nB\nC", true]);
});

test("Start: the control for pictures, each picture with its remove button and a failed one's reason; a draft's dialog has no control", async () => {
  const data = await startData("repo=/r/forge"), pics = [{ key: "k1", name: "a.png", url: "blob:a", state: "ok", id: "i1" }, { key: "k2", name: "b.png", url: "blob:b", state: "bad", why: "A picture is at most 7 MiB: b.png" }];
  const none = startTree(data, { steps: [["text", "Fix it"]] }), two = startTree(data, { steps: [["text", "Fix it"], ["pics", pics]] }), of = (l, c) => l.filter((n) => String(n.props.class ?? "").split(" ")[0] === c);
  const input = (l) => l.filter((n) => n.tag === "input" && "data-pics" in n.props), tick = (l) => txt(of(l, "walso")[0]).trim();
  assert.deepEqual(input(none).map((n) => [n.props.type, n.props.accept, n.props.multiple]), [["file", "image/png,image/jpeg,image/gif,image/webp", true]]);
  assert.deepEqual([of(none, "wadd").length, of(none, "wths").length, tick(none)], [1, 0, "Also open an issue, so it shows in the backlog if this stalls"]);
  assert.deepEqual(of(two, "wth").map((n) => [n.props.class, n.props.role, walk(n.kids).find((k) => k.tag === "img").props.alt, walk(n.kids).find((k) => k.tag === "button").props["data-unpic"], walk(n.kids).find((k) => k.tag === "button").props["aria-label"], walk(n.kids).filter((k) => k.tag === "small").map(txt)]),
    [["wth ok", "listitem", "a.png", "k1", "Remove picture a.png", []], ["wth bad", "listitem", "b.png", "k2", "Remove picture b.png", ["A picture is at most 7 MiB: b.png"]]]);
  assert.equal(tick(two), "Also open an issue with the pictures, so it shows in the backlog if this stalls");
  const draft = startTree(await startData("repo=/r/forge&draft=web-home"), { params: { repo: "/r/forge", draft: "web-home" }, steps: [["pics", pics]] });
  assert.deepEqual([input(draft).length, of(draft, "wths").length], [0, 0]);
});

test("a paste of pictures: the files, and whether its text is only their names; an upload that fails says why", async (t) => {
  const a = { name: "a.png", type: "image/png", size: 1 }, paste = (files, text) => pastedFrom({ files, getData: () => text });
  assert.deepEqual([paste([a], "a.png\n"), paste([a], ""), paste([a], "look at this")], [{ files: [a], only: true }, { files: [a], only: true }, { files: [a], only: false }]);
  assert.deepEqual([paste([], "words"), paste([{ name: "a.txt", type: "text/plain", size: 1 }], "")], [null, null]);
  for (const f of [{ ...a, size: MAX_PICTURE + 1 }, { name: "a.svg", type: "image/svg+xml", size: 1 }]) assert.equal(takeable(paste([f], "").files, 0).refused.length, 1); // a paste that is refused says why
  const real = globalThis.fetch, up = async (answer) => { globalThis.fetch = answer; return uploadPicture("/start/upload", a); };
  t.after(() => { globalThis.fetch = real; });
  assert.deepEqual(await up(async () => new Response('{"ok":true,"id":"i1"}')), { ok: true, id: "i1" });
  assert.deepEqual(await up(async () => new Response("no", { status: 413 })), { said: "A picture is at most 7 MiB." });
  assert.deepEqual(await up(async () => new Response("no", { status: 403 })), { said: "Not added: the server refused it (403)." });
  assert.deepEqual(await up(async () => { throw new Error("off"); }), { said: "No answer came from web Home." });
});

test("startDrafts says whether a Start work text is kept", () => {
  const d = startDrafts(), params = { repo: "/r" };
  assert.equal(d.any(), false);
  const pick = d.keep(params, { ...d.open(params), text: "do it" });
  assert.equal(d.any(), true);
  d.ran(params, pick);
  assert.equal(d.any(), false);
});

test("Shortcuts: shows only available controls", () => {
  const draw = (available) => txt(all(html`<${Shortcuts} available=${available} back="/" />`).find((n) => n.props?.role === "dialog"));
  const list = draw({ list: true, search: true, peek: true, tabs: true, full: true, group: true, view: true, theme: true, rail: true });
  for (const word of ["Home", "Search", "Next / previous row", "track tab", "full page", "Group", "Light / dark", "rail"]) assert.ok(list.includes(word), word);
  const backlog = draw({ list: true, theme: true });
  assert.ok(!backlog.includes("Toggle peek"));
  const alone = draw({ tabs: true, theme: true });
  for (const word of ["Search", "Next / previous row", "full page", "Group", "rail"]) assert.ok(!alone.includes(word), word);
});

test("UpdateBox: what each phase says, and which one button it has", () => {
  const draw = (box) => all(html`<${UpdateBox} box=${box} back="/" />`);
  const main = (list) => list.filter((n) => n.tag === "button").map((n) => [txt(n), n.props["data-update"], !!n.props.disabled]);
  const says = (list) => txt(list.find((n) => n.props["aria-live"] === "polite"));
  const rows = (list) => list.filter((n) => n.tag === "dt").map(txt);
  const check = { refused: null, from: "2c6b177", to: "6fbf37b", now: null, update: true, will: ["Forge checkout", "muster"], hand: [], same: ["pi"] };
  const ready = draw({ phase: "ready", check, boot: "b1", off: null });
  const copy = draw({ phase: "ready", check: { ...check, hand: ["pi: /Users/dev/Code/muster has changes"] } }).filter((n) => n.tag === "dd").map(txt);
  assert.deepEqual(copy, ["Forge checkout, Forge tools", "pi: /Users/dev/Code/muster has changes", "pi"]);
  assert.equal(says(ready), "New code is ready: 2c6b177 → 6fbf37b");
  assert.deepEqual(rows(ready), ["Will update", "Up to date"]); // a row with nothing in it is not drawn
  assert.deepEqual(rows(draw({ phase: "ready", check: { ...check, hand: ["pi: run it"] }, boot: "b1" })), ["Will update", "By hand", "Up to date"]);
  assert.deepEqual(main(ready), [["Update and restart", "update", false]]);
  const refused = draw({ phase: "ready", check: { ...check, refused: "local changes", update: false, will: [] }, boot: "b1" });
  assert.deepEqual([says(refused), main(refused)], ["Cannot update: local changes", [["Restart", "restart", false]]]);
  const same = draw({ phase: "ready", check: { ...check, from: null, to: null, now: "6fbf37b", update: false, will: [] }, boot: "b1" });
  assert.deepEqual([says(same), main(same)], ["No new code is ready (6fbf37b).", [["Restart", "restart", false]]]);
  const off = draw({ phase: "ready", check, boot: "b1", off: "Not started by launchd." }), button = off.find((n) => n.tag === "button");
  assert.equal(button.props.disabled, true);
  assert.equal(txt(off.find((n) => n.props.id === button.props["aria-describedby"])), "Not started by launchd.");
  const running = draw({ phase: "running", step: "Updating Forge…", boot: "b1" });
  assert.deepEqual([says(running), main(running)], ["Updating Forge…", []]);
  assert.ok(running.some((n) => n.tag === "a" && txt(n) === "Close" && "data-close" in n.props));
  const failed = (more) => main(draw({ phase: "failed", said: "No.", ...more }));
  assert.deepEqual(failed({ boot: null }), []);
  assert.deepEqual(failed({ boot: "b1" }), [["Restart", "restart", false]]);
  assert.deepEqual(failed({ boot: "b1", check }), [["Update and restart", "update", false]]); // the tap was refused: a retry still updates
  assert.deepEqual(main(draw({ phase: "reload", said: "Forge is updated." })), [["Load the page again", "reload", false]]);
});

test("Confirm shows its text; homeAsk passes the address's auto=1 on to the first Home call", () => {
  assert.equal(txt(all(html`<${Confirm} confirm=${{ text: "Merge now?", action: "/answer", fields: {}, label: "Merge" }} back="/" />`).find((n) => n.tag === "p")), "Merge now?");
  assert.deepEqual(homeAsk({ repo: "/r", gone: "1", auto: "1" }, false), { repo: "/r", gone: "1", auto: "1" });
  assert.deepEqual(homeAsk({ repo: "/r", gone: "1" }, false), { repo: "/r", gone: "1", auto: undefined });
  assert.deepEqual(homeAsk({ repo: "/r", gone: "1", auto: "1" }, true), { repo: "/r", gone: undefined, auto: "1" });
});

test("Ask: the caption line, the hints of a choice, and the answers of one Reply question", () => {
  const choices = [{ label: "A", hint: "why <a>", rec: true, disabled: false }, { label: "B", hint: "", rec: false, disabled: false }];
  const rq = (over) => all(html`<${Ask} ask=${{ requests: [REQ({ tool: "Bash", note: "once", ...over })] }} repo="/r" />`), one = rq({ questions: [{ html: "x", multi: false, choices }] });
  assert.equal(txt(one.find((n) => n.props.class === "cap")), "Question Bash once");
  assert.deepEqual(one.filter((n) => n.tag === "button").map((n) => [n.props.value, n.props.class, n.props.title]), [["A", "rec", "why <a>"], ["B", "outline", null]]);
  assert.deepEqual(one.filter((n) => n.props.class === "hints").map(txt), ["A: why <a>"]);
  assert.deepEqual(rq({ questions: [{ html: "x", multi: true, choices }] }).filter((n) => n.tag === "small").map(txt), ["why <a>"]);
  const reply = all(html`<${Ask} ask=${{ reply: { card: "c", expectAsk: "a1", questions: [{ text: "Which?", options: ["A", "B"] }] } }} repo="/r" />`);
  assert.ok(reply.some((n) => n.tag === "textarea" && n.props.name === "text"));
  assert.ok(reply.some((n) => n.props.type === "file" && n.props.multiple));
  assert.deepEqual(reply.filter((n) => n.tag === "button" && n.props.type !== "button").map((n) => [n.props.name, n.props.value, txt(n)]), [["text", "Which? A", "A"], ["text", "Which? B", "B"], [undefined, undefined, "↑"]]);
});

test("Start: a Sandboxed start says whose model it is, and an agent with no models why", async () => {
  const data = await startData("repo=/r/forge", (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\n" } : {})), notes = (...steps) => startTree(data, { steps }).filter((n) => n.props.class === "wnote").map(txt);
  assert.deepEqual([notes(), notes(["place", "sandboxed"])], [[], [data.sandNote]]);
  assert.deepEqual(notes(["kind", "codex"]), ["Codex has no codex-models line in .claude/dev-loop.md. It starts with its own model."]);
});

test("covered: how much of the page a keyboard hides; a page that is zoomed in is not covered", () => {
  assert.equal(covered(844, { height: 844, offsetTop: 0, scale: 1 }), 0);
  assert.equal(covered(844, { height: 508, offsetTop: 0, scale: 1 }), 336);
  assert.equal(covered(844, { height: 508, offsetTop: 100, scale: 1 }), 236); // the browser moved the page up under it
  assert.equal(covered(844, { height: 422, offsetTop: 0, scale: 2 }), 0);
  assert.equal(covered(800, { height: 844, offsetTop: 0, scale: 1 }), 0);
});

test("main.js: the text of a Start dialog is kept at each change, Enter in its search presses nothing, and a refusal reads the choices again", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), choose = src.slice(src.indexOf("const choose = "), src.indexOf("const pickBy = "));
  assert.ok(choose.indexOf("drafts.keep(") > 0 && choose.indexOf("drafts.keep(") < choose.indexOf("update(")); // before the draw
  assert.match(src, /e\.key === "Enter" && e\.target\.matches\?\.\("\.wq"\)\) e\.preventDefault\(\)/);
  assert.match(src, /if \(result\.ok\) drafts\.ran\(typing\.params, typing\.pick\)/); // a refusal and a lost answer keep the text
  assert.match(src, /new URLSearchParams\(start \? pairsOf\(startBody\(state\.start, state\.pick\) \?\? \{\}\) : new FormData\(form\)\)/); // what is sent is what the rules say, not what the form's fields hold
  assert.match(src, /update\(\{ said: startSaid\(result\) \}\);[\s\S]{0,200}if \(!result\.lost\) loadStart\(\);/);
});

// The Track page's data (GET /api/track) from a seed: /w/feat-x with a design, a plan, pull request #12 that closes #7, and what over adds.
const PLACE = { repo: "/r/forge", track: "/w/feat-x" };
const trackData = async (q = {}, { readTerminal, run = null, requests = [], relays = [], change = () => {}, cache = [], log = "a1b2c3d\t2 hours ago\tAdd it\nb2\t3 hours ago\tFirst\n", mockups = [], sh = { code: 0, stdout: mockups.join("\n") + "\n" } } = {}) => {
  const texts = { ...Object.fromEntries(mockups.map((id) => ["/w/feat-x/docs/decisions/" + id, "# n"])), "/w/feat-x/d.md": "# The design\n\n**bold**", "/w/feat-x/p.md": "# Plan\n\n## Task 1\n**First thing**\n\n## Task 2\n**Second thing**\n" };
  const f = fakeCore({ readText: async (p) => { if (p in texts) return texts[p]; throw new Error("no file " + p); }, relays: () => relays, up: () => true, agents: () => [{ mux: "herdr-app", address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] }, (cmd, args) =>
    cmd === "sh" ? sh : cmd === "git" ? (args.includes("--show-current") ? {} : { code: 0, stdout: log })
      : args[0] === "pr" ? { code: 0, stdout: '{"body":"About **it**"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  seed(f);
  for (const [key, data] of cache) f.store.set(key, { at: Date.now(), data });
  const d = f.core.repos[0].data, files = f.store.get("forge.muster.").files;
  d.docs["/w/feat-x"] = { design: "d.md", plan: "p.md", designText: "" };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  if (run) files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", ...run });
  files.requests.push(...requests);
  change(d);
  const r = await createApp({ core: f.core, A: f.A, auto: false, script: "/x", readTerminal })({ ...rq("/api/track"), query: new URLSearchParams({ repo: "/r/forge", path: "/w/feat-x", tab: "design", ...q }) });
  assert.equal(r.status, 200);
  return JSON.parse(r.body);
};
const trackTree = (data, props = {}) => all(html`<${Track} route=${routeOf(at(data?.place.tab ?? "design"))} under="/done?group=status" data=${data} screen=${{ kind: "track" }} ...${props} />`);
const byClass = (list, c) => list.filter((n) => n.props.class === c);
const one = (list, tag, c) => { const found = list.filter((n) => n.tag === tag && n.props.class === c); assert.equal(found.length, 1, tag + "." + c); return found[0]; };
const under = (n) => walk(n.kids);
const at = (tab) => `${TRACK_PATH}?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=${tab}`;

const isClass = (list, c) => list.filter((n) => String(n.props.class ?? "").split(" ").includes(c)), pane = (list) => under(isClass(list, "tpane")[0]);

test("Track: the navigation has labeled icons and omits unavailable Chat", async () => {
  const data = await trackData(), links = under(one(trackTree(data), "nav", "tabs")).filter((n) => n.tag === "a");
  assert.deepEqual(links.map(txt), ["Design", "Plan", "PR", "Terminal"]);
  for (const link of links) assert.equal(under(link).filter((n) => n.tag === "svg").length, 1);
});

test("Track: activity replaces only a working status when data exists", async () => {
  const data = await trackData(), activity = { step: 300, end: 1700000000, tools: Array(24).fill(1), failed: Array(24).fill(0), waiting: Array(24).fill(0), commits: Array(24).fill(0) };
  const draw = (group, a) => trackTree({ ...data, t: { ...data.t, activity: a, status: { ...data.t.status, group } } });
  const work = draw("work", activity), graph = one(work, "div", "tactivity");
  assert.ok(isClass(work, "tln").length, "status details stay available");
  assert.match(under(graph).find((n) => n.props.role === "group").props["aria-label"], /^Working\. Last 2 hours:/);
  assert.equal(under(graph).filter((n) => n.tag === "i").length, 24);
  assert.equal(under(graph).find((n) => n.tag === "svg").props.preserveAspectRatio, "xMinYMax meet");
  for (const [group, a] of [["work", null], ["needs", activity], ["done", activity], ["stuck", activity]]) assert.equal(isClass(draw(group, a), "tactivity").length, 0, group);
  const idle = trackTree({ ...data, t: { ...data.t, activity, status: { ...data.t.status, group: "work", sub: "agent-idle" } } });
  assert.equal(isClass(idle, "tactivity").length, 0, "agent idle retains its label");
});

test("Track: card return keeps a keyboard entry when no tab is selected", async () => {
  const data = await trackData({ tab: "overview" }), tabs = under(one(trackTree(data), "nav", "tabs")).filter((n) => n.tag === "a");
  assert.equal(tabs.filter((n) => n.props["aria-selected"] === "true").length, 0);
  assert.deepEqual(tabs.filter((n) => n.props.tabindex === "0").map(txt), ["Design"]);
});

test("Track: document and terminal sheets can expand and return to Overview", async () => {
  for (const tab of ["plan", "design", "terminal"]) {
    const list = trackTree(await trackData({ tab }));
    assert.ok(list.some((n) => n.tag === "button" && "data-expand-sheet" in n.props), tab);
    assert.ok(list.some((n) => n.tag === "a" && n.props["aria-label"] === "Close" && n.props.href === at("overview")), tab);
  }
});

test("Track: Overview shows each action once", async () => {
  const list = trackTree(await trackData({ tab: "overview" }));
  for (const action of ["/next", "/pause"]) assert.equal(list.filter((n) => n.tag === "form" && n.props.action === action).length, 1, action);
});

test("Track: ordinary Chat does not repeat its status in a card", async () => {
  const d = await trackData({ tab: "chat" }, { relays: [{ id: "ab12cd34", cwd: "/w/feat-x", state: "working", kind: "claude" }] });
  const chat = trackTree({ ...d, rail: { ...d.rail, ask: null, acts: [], deliveries: [] } }).find((n) => n.tag === "chat");
  assert.equal(all(chat.props.card).filter((n) => n.props.class === "tcd").length, 0);
});

test("Track: chat includes the overview and links to each destination", async () => {
  const data = await trackData({ tab: "chat" }, { relays: [{ id: "ab12cd34", cwd: "/w/feat-x", state: "idle", kind: "claude" }], cache: [["forge.gh.issue::/r/forge:7", { number: 7, title: "Seven", url: "https://github.com/o/forge/issues/7", state: "OPEN" }]] });
  const list = trackTree(data), overview = one(list, "aside", "toverview"), text = txt(overview);
  for (const word of ["Last 2 hours", "First thing", "Second thing", "Design", "Terminal", "PR", "Seven"]) assert.ok(text.includes(word), word);
  for (const tab of ["plan", "design", "terminal", "pr"]) assert.ok(under(overview).some((n) => n.tag === "a" && n.props.href === at(tab)), tab);
});

test("Track: Overview errors and code warnings are in the visible Overview once", async () => {
  const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", kind: "claude" };
  for (const tab of ["chat", "design", "plan", "overview"]) {
    const data = await trackData({ tab }, { relays: [RELAY] });
    data.overview.error = "Plan could not be read.";
    data.error = ["overview", "plan"].includes(tab) ? data.overview.error : tab === "design" ? "Design could not be read." : null;
    data.codeChanged = true;
    const list = trackTree(data), aside = under(one(list, "aside", "toverview"));
    assert.equal(aside.filter((n) => n.props.class === "note" && txt(n) === data.overview.error).length, tab === "plan" ? 0 : 1, tab);
    assert.equal(list.filter((n) => n.props.class === "note" && txt(n) === data.overview.error).length, 1, tab);
    if (tab === "overview") assert.equal(aside.filter((n) => "data-code-warning" in n.props && !n.props.hidden).length, 1);
    else assert.equal(list.filter((n) => "data-code-warning" in n.props && !n.props.hidden).length, 1, tab);
    if (tab === "design") assert.equal(list.filter((n) => n.props.class === "note" && txt(n) === data.error).length, 1);
  }
});

test("Track: a free reply to a chat question uses the composer slot", async () => {
  const data = await trackData({ tab: "chat" }, { relays: [{ id: "ab12cd34", cwd: "/w/feat-x", state: "idle", kind: "claude" }] });
  data.rail.ask = { reply: { card: "f1", expectAsk: "a1", questions: [{ text: "Which?", options: ["One"] }] } };
  const chat = trackTree(data).find((n) => n.tag === "chat");
  assert.ok(chat.props.answer);
  assert.equal(all(chat.props.card).filter((n) => n.props.name === "text" && n.tag === "input").length, 0);
});

test("Track: a new question gets a new answer form", async () => {
  const data = await trackData({ tab: "chat" }, { relays: [{ id: "ab12cd34", cwd: "/w/feat-x", state: "idle", kind: "claude" }] });
  const answer = (id) => trackTree({ ...data, rail: { ...data.rail, ask: { reply: { card: "f1", expectAsk: id, questions: [{ text: "Which?", options: [] }] } } } }).find((n) => n.tag === "chat").props.answer;
  assert.notEqual(answer("a1").key, answer("a2").key);
});

test("Track: the header and labeled navigation preserve the track's places", async () => {
  const data = await trackData({}, { run: { card: "f1", kind: "full-access", state: "running", runState: "working", actor: "session", phase: "build", why: "Writes the code", worktree: "/w/feat-x" } }), list = trackTree(data), head = under(one(list, "header", "thd")), box = isClass(list, "track")[0];
  assert.deepEqual([box.tag, box.props.role, box.props.class], ["section", "main", "track page t-design"]); // one element for both frames: a resize never mounts the chat again
  assert.deepEqual(head.filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]), [["Done this week", "/done?group=status"]]);
  assert.deepEqual([head.find((n) => n.tag === "h1"), head.find((n) => n.tag === "b"), byClass(head, "hbr ell")[0]].map(txt), ["Feature x", "forge", "feat/x"]);
  assert.deepEqual(hidden(head.find((n) => n.props.action === "/refresh")), { ...PLACE, tab: "design" });
  assert.deepEqual(under(isClass(head, "tst")[0]).filter((n) => ["b", "span"].includes(n.tag)).map(txt), ["Working", "Writes the code", "Build 1/2"]);
  assert.deepEqual(one(head, "ol", "tph").kids.map((n) => [txt(n), n.props.class, n.props["aria-current"]]), [["Design", "dn", null], ["Plan", "dn", null], ["Build", "now g-work", "step"], ["Review", null, null], ["Merge", null, null], ["Live", null, null]]);
  assert.equal(txt(one(head, "span", "tcount")), "Build 1/2");
  const tabs = one(list, "nav", "tabs");
  assert.equal(tabs.props.role, "tablist");
  assert.deepEqual(tabs.kids.map((n) => [n.tag, txt(n), n.props.href, n.props.role, n.props["aria-selected"], n.props.tabindex]), [["Design", "design"], ["Plan", "plan"], ["PR", "pr"], ["Terminal", "terminal"]].map(([t, key]) => ["a", t, at(key), "tab", key === "design" ? "true" : "false", key === "design" ? "0" : "-1"]));
  assert.equal(list.find((n) => n.props.role === "tabpanel").props["aria-label"], "Design");
  assert.match(one(pane(list), "div", "doc").props.dangerouslySetInnerHTML.__html, /<h1>The design<\/h1>/);
  assert.ok(pane(trackTree(await trackData())).some((n) => n.tag === "a" && txt(n) === "Edit" && n.props.href === at("design") + "&edit=1"));
});

test("Track: a question replaces the status but keeps zero plan progress, and no plan has no count", async () => {
  const data = await trackData(), ask = { reply: { card: "f1", expectAsk: "a1", questions: [{ text: "Which?", options: [] }] } };
  const draw = (plan) => trackTree({ ...data, t: { ...data.t, status: { group: "needs", sub: "answer" }, phase: { at: 2, word: "Building" }, plan }, rail: { ...data.rail, ask } });
  const list = draw({ done: 0, total: 3 });
  assert.equal(txt(one(under(one(list, "header", "thd")), "button", "tjump")), "Needs you");
  assert.equal(txt(one(list, "span", "tcount")), "Build 0/3");
  assert.equal(isClass(draw(null), "tcount").length, 0);
});

test("Track: one question shortcut in the header with Chat and a sheet open", async () => {
  const ask = { reply: { card: "f1", expectAsk: "a1", questions: [{ text: "Which?", options: [] }] } };
  for (const tab of ["design", "overview"]) {
    const data = await trackData({ tab }, { relays: [{ id: "ab12cd34", cwd: "/w/feat-x", state: "idle", kind: "claude" }] });
    const list = trackTree({ ...data, rail: { ...data.rail, ask } });
    assert.equal(list.filter((n) => n.props["data-question"] !== undefined).length, 1);
    assert.equal(under(one(list, "header", "thd")).filter((n) => n.props["data-question"] !== undefined).length, 1);
  }
});

test("Track: a multiline request is open on Overview", async () => {
  const data = await trackData({ tab: "overview" }), ask = { reply: { card: "f1", expectAsk: "a1", questions: [{ text: "Which?", options: [] }, { text: "Second question\nMore detail", options: [] }] } };
  const card = one(trackTree({ ...data, rail: { ...data.rail, ask } }), "details", "tfo long");
  assert.equal(card.props.open, true);
  assert.equal(txt(under(card).find((n) => n.tag === "summary")), "Which?");
});

test("Track: long approvals show their command and controls in both frames", async () => {
  const data = await trackData({ tab: "overview" }), text = "Bash: first\n  last <safe>";
  for (const frame of ["page", "peek"]) {
    const list = trackTree({ ...data, rail: { ...data.rail, ask: { approve: { card: "f1", id: "s1", text } } } }, { frame });
    const card = one(list, "details", "tfo long");
    assert.equal(card.props.open, true);
    assert.match(txt(under(card).find((n) => n.tag === "summary")), /Bash: first/);
    assert.equal(txt(under(card).find((n) => n.tag === "code")), text);
    assert.equal(under(card).filter((n) => n.tag === "form" && n.props.action === "/approve").length, 1);
  }
});

test("Track: an open editor keeps the status when its question card is hidden", async () => {
  const data = await trackData(), ask = { reply: { card: "f1", expectAsk: "a1", questions: [{ text: "Which?", options: [] }] } };
  const list = trackTree({ ...data, rail: { ...data.rail, ask }, pane: { ...data.pane, edit: { text: "", base: "", file: "x.md", branch: "feat/x" } } });
  assert.equal(isClass(list, "tst").length, 1);
  assert.equal(isClass(list, "tln").length, 1);
  assert.equal(isClass(list, "tjump").length, 0);
});

test("Track: one component in two frames: beside the list it is no main, its links keep the list's address, and it can be closed or opened full", async () => {
  const data = await trackData(), route = routeOf("/?group=status&peek=%2Fw%2Ffeat-x&tab=design"), list = trackTree(data, { route, frame: "peek" }), box = isClass(list, "track")[0], links = Object.fromEntries(under(one(list, "header", "thd")).filter((n) => n.tag === "a").map((n) => [n.props["aria-label"], n.props.href]));
  assert.deepEqual([box.tag, box.props.role, one(list, "h2", "ttt") && 1], ["section", "complementary", 1]);
  assert.deepEqual(links, { "Open full page": at("design"), Close: "/?group=status" });
  assert.deepEqual(one(list, "nav", "tabs").kids.map((n) => routeOf(n.props.href).params), ["design", "plan", "pr", "terminal"].map((tab) => ({ group: "status", peek: "/w/feat-x", tab })));
});

test("Track: the Design tab draws the Edit button, then each mockup (a locked frame for HTML, the markdown, or why it cannot be read), then the design", async () => {
  const data = await trackData(), item = (id, more) => ({ id, name: id.split("/")[1], kind: id.split(".")[1], ...more });
  const items = [item("x-mockup/page.html", { src: "/mockup?f=page&v=1" }), item("y-mockup/note.md", { html: "<h1>Note</h1>" }), item("y-mockup/gone.html", { error: "can't read gone.html: no file" })];
  const draw = (mockups, more = {}) => pane(trackTree({ ...data, pane: { ...data.pane, mockups, ...more } }));
  const drawn = (list) => list.filter((n) => ["ted", "tmk", "tmf", "doc", "tno"].includes(n.props.class));
  const list = drawn(draw(items));
  assert.deepEqual(list.map((n) => [n.tag, n.props.class]), [["p", "ted"], ["h3", "tmk"], ["iframe", "tmf"], ["h3", "tmk"], ["div", "doc"], ["h3", "tmk"], ["p", "tno"], ["div", "doc"]]);
  assert.deepEqual(list.filter((n) => n.tag === "h3").map((n) => [n.props.id, n.kids.map((k) => [k.tag ?? null, txt(k)])]), items.map((m) => ["m-" + m.id, [[null, m.name], ["small", m.id.split("/")[0]]]]));
  const frame = list[2];
  assert.deepEqual([frame.props.sandbox, frame.props.loading, frame.props.title, frame.props.src, frame.key], ["", "lazy", "page.html", items[0].src, items[0].src]);
  assert.equal(list[4].props.dangerouslySetInnerHTML.__html, "<h1>Note</h1>");
  assert.equal(txt(list[6]), items[2].error);
  assert.match(list[7].props.dangerouslySetInnerHTML.__html, /<h1>The design<\/h1>/);
  assert.deepEqual(drawn(draw(items.slice(0, 1))).filter((n) => n.tag === "h3").map(txt), ["page.html"]); // one folder: no folder name
  assert.deepEqual(drawn(draw([])).map((n) => n.props.class), ["ted", "doc"]);
  const editing = draw(items, { edit: { text: "t", base: "t", file: "d.md", branch: "feat/x" }, html: null });
  assert.ok(!editing.some((n) => ["tmk", "tmf"].includes(n.props.class) || n.tag === "iframe"));
  const noDesign = (mockups, more = {}) => trackData({}, { mockups, change: (d) => { d.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; }, ...more });
  assert.equal(tabEmpty(await noDesign(["x-mockup/n.md"])), null);
  assert.equal(tabEmpty(await noDesign([])).key, "design");
});

test("Track: a mockup list that failed is said where the mockups would be, also with no design", async () => {
  const bare = await trackData({}, { sh: { code: 1 }, change: (d) => { d.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; } });
  assert.equal(tabEmpty(bare), null);
  assert.equal(txt(one(pane(trackTree(bare)), "p", "tno")), "The mockups could not be listed.");
});

test("Track: the plan's tasks, the pull request and the issues with their links out", async () => {
  const draw = async (tab) => pane(trackTree(await trackData({ tab }))), rows = (l) => byClass(l, "row dense").map((n) => [txt(byClass(under(n), "ref")[0]), txt(byClass(under(n), "t")[0]), txt(byClass(under(n), "meta")[0]), under(n).find((x) => x.tag === "a")?.props.href ?? null]);
  const [plan, pr, issues] = [await draw("plan"), await draw("pr"), under(one(trackTree(await trackData({ tab: "overview" })), "aside", "toverview"))];
  assert.deepEqual(one(plan, "ol", "ttk").kids.map((n) => [txt(n), n.props.class, n.props["aria-current"]]), [["Done: First thing", "dn", null], ["Second thing", "now", "step"]]);
  assert.equal(byClass(plan, "doc").length, 1);
  assert.deepEqual(rows(pr), [["#12", "Feature x", "open", "https://github.com/o/forge/pull/12"]]);
  assert.match(byClass(pr, "doc")[0].props.dangerouslySetInnerHTML.__html, /<strong>it<\/strong>/);
  assert.deepEqual(rows(issues), [["#7", "Seven", "open", "https://github.com/o/forge/issues/7"]]);
  assert.equal(byClass(issues, "doc").length, 0);
});

test("Track: Overview shows activity, tasks, checks, linked issues and run facts", async () => {
  const activity = { step: 300, end: 1_000_000, tools: Array(24).fill(0).with(3, 2), failed: Array(24).fill(0).with(3, 1), waiting: Array(24).fill(0).with(4, 300), commits: Array(24).fill(0).with(5, 1) };
  const data = await trackData({ tab: "overview" }), overview = (d) => under(one(trackTree(d), "aside", "toverview"));
  const list = overview({ ...data, t: { ...data.t, activity }, rail: { ...data.rail, state: { ...data.rail.state, pr: { ...data.rail.state.pr, checks: { passed: 2, failed: 1, running: 0 } } } } });
  assert.deepEqual(one(list, "ol", "ttk").kids.map(txt), ["Done: First thing", "Second thing"]);
  const pieces = under(one(list, "div", "tsp")).filter((n) => n.tag === "i").map(txt);
  assert.equal(pieces.length, 24);
  assert.deepEqual([3, 4, 5, 6].map((i) => pieces[i].replace(/^.+?: /, "")), ["2 tools, 1 failed", "waited 5 min for you", "1 commit", "quiet"]);
  assert.match(txt(isClass(list, "toitem")[0].kids[0]), /Design/);
  assert.ok(list.some((n) => n.tag === "a" && n.props.href === at("pr") && txt(n).includes("2 passed, 1 failed")));
  assert.ok(list.some((n) => n.tag === "a" && n.props.href === "https://github.com/o/forge/issues/7"));
  assert.ok(txt(one(trackTree(data), "aside", "toverview")).includes("t3 · idle"));
  const none = overview(await trackData({ tab: "overview" }, { change: (d) => { d.prs = []; d.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; } }));
  assert.ok(isClass(none, "tno").some((n) => txt(n) === "No activity in the last 2 hours."));
});

test("Track: the plan's count is the one of the list, also when only the run knows it; a pull request with no checks says nothing of them", async () => {
  const count = { run: { card: "f1", kind: "full-access", state: "running", runState: "working", actor: "session", worktree: "/w/feat-x", tasks: { done: 1, total: 4 } }, change: (d) => { d.prs[0].body = ""; d.prs[0].checks = { passed: 0, failed: 0, running: 0 }; } };
  const over = trackTree(await trackData({ tab: "overview" }, count)), pr = pane(trackTree(await trackData({ tab: "pr" }, count)));
  assert.ok(under(one(over, "aside", "toverview")).some((n) => n.tag === "a" && n.props.href === at("plan") && txt(n).includes("1/4")));
  assert.doesNotMatch(txt(one(pr, "p", "tpr")), /·\s*(·|$)/);
});

test("Track: what the foot of an open track holds", () => {
  const focus = { label: OPEN_AGENT, focus: { key: "k" } }, href = { label: OPEN_AGENT, cls: "btn", href: "/track?tab=chat" }, off = { label: OPEN_AGENT, off: NOT_IN_HERDR }, stop = { label: "Stop", post: "/stop" };
  const none = { reply: { questions: [] } }, noReply = { noReply: { card: "c", why: "w" } }, questions = { reply: { questions: [{ text: "q" }] } };
  const foot = (open, ask, chat, more = {}) => footOf({ acts: open ? [open] : [], ask, chat, edit: null, talks: false, ...more });
  assert.deepEqual(foot(focus, none, true), { reply: none, message: false, open: focus, stop: null });
  assert.deepEqual(foot(focus, null, true), { reply: null, message: true, open: focus, stop: null });
  assert.deepEqual(foot(href, null, true), { reply: null, message: true, open: null, stop: null });
  assert.deepEqual(foot(href, none, true), { reply: none, message: false, open: href, stop: null });
  assert.deepEqual(foot(focus, noReply, true), { reply: null, message: true, open: focus, stop: null });
  assert.deepEqual(foot(focus, noReply, false), { reply: noReply, message: false, open: focus, stop: null });
  for (const ask of [{ requests: [{}] }, { approve: {} }, questions]) assert.deepEqual(foot(focus, ask, true), { reply: null, message: true, open: focus, stop: null });
  assert.deepEqual(foot(off, null, false), { reply: null, message: false, open: off, stop: null });
  assert.equal(foot(null, null, false), null);
  assert.deepEqual(footOf({ acts: [stop], ask: null, chat: null, edit: null, talks: false }), { reply: null, message: false, open: null, stop });
  for (const more of [{ edit: {} }, { talks: true }]) for (const ask of [null, none]) assert.equal(foot(focus, ask, true, more), null);
});
test("Track: Stop and Retry stop appear once in the foot with their fields", async () => {
  for (const tab of ["overview", "plan"]) for (const label of ["Stop", "Retry stop"]) {
    const d = await trackData({ tab }), fields = { ...PLACE, tab, card: "c1" };
    d.rail.acts = [{ label, post: "/stop", fields }];
    const tree = trackTree(d), forms = tree.filter((n) => n.tag === "form" && n.props.action === "/stop");
    assert.equal(forms.length, 1);
    assert.ok(isClass(tree, "tft").some((n) => under(n).includes(forms[0])));
    assert.deepEqual(hidden(forms[0]), fields);
    assert.equal(txt(forms[0]), label);
  }
});

test("Track: Chat retains Stop in its question card", async () => {
  const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
  const d = await trackData({ tab: "chat" }, { relays: [RELAY] });
  const fields = { ...PLACE, tab: "chat", card: "c1" };
  d.rail.ask = { approve: { text: "Bash: ls", id: "s1" } };
  d.rail.acts = [{ label: "Stop", post: "/stop", fields }];
  const chat = trackTree(d, { opened: true }).find((n) => n.tag === "chat");
  const forms = all(chat.props.card).filter((n) => n.tag === "form" && n.props.action === "/stop");
  assert.equal(forms.length, 1);
  assert.deepEqual(hidden(forms[0]), fields);
});

test("Track: forms post their place and questions appear once in Overview without chat", async () => {
  const MERGE = { id: "rq9", kind: "build", backend: "files", run_card: "c9", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" };
  const RUN = { card: "f1", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", worktree: "/w/feat-x" };
  for (const tab of ["overview", "plan"]) for (const [opts, card, foot] of [[{ run: {}, requests: [MERGE] }, ["/answer", "/answer"], []], [{ run: RUN }, [], ["/reply"]], [{ run: { ...RUN, reply: false, runState: "asking", approve: { text: "Bash: ls", id: "s1" } } }, ["/approve"], []], [{}, tab === "plan" ? null : [], []]]) {
    const data = await trackData({ tab }, opts), list = trackTree(data), formsIn = (c) => isClass(list, c).flatMap((n) => under(n)).filter((n) => n.tag === "form"), forms = [...formsIn("tcd"), ...formsIn("tft"), ...formsIn("toverview")];
    if (tab === "overview" && card?.length) for (const action of card) assert.ok(formsIn("tcd").some((f) => f.props.action === action), action);
    if (tab === "plan" && card?.length) assert.ok(!formsIn("tcd").some((f) => card.includes(f.props.action)));
    assert.deepEqual(formsIn("tft").map((n) => n.props.action), [...foot, ...(data.rail.acts.some((a) => a.label === OPEN_AGENT && a.focus) ? ["/focus"] : []), ...data.rail.acts.filter((a) => a.post === "/stop").map((a) => a.post)]);
    for (const f of forms) for (const [k, v] of Object.entries({ ...PLACE, tab })) assert.deepEqual(under(f).filter((n) => n.props.name === k).map((n) => n.props.value), [v], f.props.action + " " + k);
  }
});

test("Track: with chat the sheet has a return link and retains Open agent", async () => {
  const foot = (d) => isClass(trackTree(d), "tft").flatMap((n) => under(n)).filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href.includes("tab=chat")]), RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 }, d = await trackData({ tab: "plan" }, { relays: [RELAY] });
  assert.deepEqual([foot(d), foot(await trackData({ tab: "chat" }, { relays: [RELAY] })), foot({ ...d, pane: { ...d.pane, edit: { text: "", base: "", file: "x.md", branch: "b" } } }), foot(await trackData({ tab: "plan" }))], [[], [], [], []]);
  assert.ok(trackTree(d).some((n) => n.tag === "a" && n.props.href === at("chat") && n.props["aria-label"] === "Close"));
  const opened = (act) => { const l = isClass(trackTree({ ...d, rail: { ...d.rail, acts: [{ label: OPEN_AGENT, ...act }] } }), "tft").flatMap((n) => under(n)); return [l.filter((n) => n.tag === "a").map(txt), l.filter((n) => n.tag === "form").map((n) => n.props.action)]; };
  assert.deepEqual([opened({ focus: { key: "k", repo: "/r/forge", track: "/w/feat-x", tab: "plan" } }), opened({ cls: "btn", href: "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=chat" })], [[[], ["/focus"]], [[], []]]);
});

test("Track: on the Chat tab the chat's Open agent has a form of its own, outside the chat, only for a terminal inside Herdr", async () => {
  const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 }, d = await trackData({ tab: "chat" }, { relays: [RELAY] }), plan = await trackData({ tab: "plan" }, { relays: [RELAY] });
  const focus = { key: "k", repo: "/r/forge", track: "/w/feat-x", tab: "chat" }, seen = (data, act) => trackTree({ ...data, rail: { ...data.rail, acts: act ? [{ label: OPEN_AGENT, ...act }] : [] } }, { opened: true });
  const forms = (list) => list.filter((n) => n.props.id === "openagent"), chat = (list) => list.find((n) => n.tag === "chat").props.agent;
  const list = seen(d, { focus }), [form] = forms(list);
  assert.deepEqual([forms(list).length, form.props.action, hidden(form), forms(pane(list)).length], [1, "/focus", focus, 0]);
  assert.deepEqual(chat(list), { label: OPEN_AGENT, focus });
  const off = seen(d, { off: "No Herdr window is open." });
  assert.deepEqual([forms(off).length, chat(off).off], [0, "No Herdr window is open."]);
  for (const [data, act] of [[d, { href: "/track?tab=chat" }], [d, null], [d, { off: NOT_IN_HERDR }], [plan, { focus }]]) assert.deepEqual([forms(seen(data, act)).length, chat(seen(data, act))], [0, null]);
});

test("Track: Open agent in the foot is the yellow button while the agent waits for the person, also beside a Reply box, and never beside a question", async () => {
  const RUN = { card: "f1", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", worktree: "/w/feat-x" }, d = await trackData({ tab: "plan" }, { run: RUN });
  const yellow = (ask) => isClass(trackTree({ ...d, rail: { ...d.rail, ask, acts: [{ label: OPEN_AGENT, focus: { key: "k", repo: "/r/forge" } }] } }), "you").map(txt);
  assert.deepEqual([yellow(d.rail.ask), yellow({ noReply: { card: "f1", why: "Not now." } }), yellow(null)], [[OPEN_AGENT], [OPEN_AGENT], [OPEN_AGENT]]);
  assert.deepEqual(yellow({ reply: { ...d.rail.ask.reply, questions: [{ text: "Which?", options: ["A", "B"] }] } }), []);
});

test("Track: where the foot leaves Open agent out, the card's first button stays the yellow one; the foot's link to the chat stays in the peek", async () => {
  const RUN = { card: "f1", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", state: "running", worktree: "/w/feat-x" }, d = await trackData({ tab: "plan" }, { run: RUN }), LINK = { label: OPEN_AGENT, cls: "btn", href: "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=chat" }, RETRY = { label: "Try again", post: "/retry", fields: { card: "f1" } };
  const draw = (over, ask, props) => trackTree({ ...d, ...over, rail: { ...d.rail, ask, acts: [LINK, RETRY] } }, props);
  assert.deepEqual(isClass(draw({ chat: { id: "ab12cd34", html: "" } }, null), "you").map(txt), ["Try again"]);
  assert.deepEqual(isClass(draw({ chat: null }, null), "you").map(txt), [OPEN_AGENT]);
  const peek = routeOf("/?repo=%2Fr%2Fforge&peek=%2Fw%2Ffeat-x&tab=plan"), foot = isClass(draw({}, { reply: { card: "f1", expectAsk: "", questions: [] } }, { route: peek, frame: "peek" }), "tft").flatMap((n) => under(n)).find((n) => n.tag === "a");
  assert.deepEqual([txt(foot), foot.props.href.startsWith("/?"), foot.props.href.includes("tab=chat")], [OPEN_AGENT, true, true]);
});

test("Track: an empty tab says what it waits for, with the row's step and no Pause; a file that cannot be read says so", async () => {
  const data = await trackData({}, { change: (d) => { d.prs = []; d.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; } });
  assert.equal(data.pane.step, true);
  const draw = (over) => one(pane(trackTree({ ...data, ...over })), "div", "hnil"), posts = (n) => under(n).filter((x) => x.tag === "form").map((x) => x.props.action);
  assert.deepEqual([txt(draw().kids[0]), txt(draw().kids[1])], [tabEmpty(data).title, tabEmpty(data).text]);
  assert.ok(posts(draw()).length && !posts(draw()).includes("/pause") && data.rail.acts.some((a) => a.post === "/pause"));
  assert.deepEqual(posts(draw({ pane: { ...data.pane, step: false } })), []);
  assert.ok(byClass(trackTree(await trackData({}, { change: (d) => { d.docs["/w/feat-x"].design = "no.md"; } })), "note").some((n) => /^can't read no\.md/.test(txt(n))));
});

test("Track: the Chat tab is an app link; the chat is drawn when its tab was shown first and then stays, hidden on the others, keyed by its id; no field's state is written", async () => {
  const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
  const chat = trackTree(await trackData({ tab: "chat" }, { relays: [RELAY] })), tab = one(chat, "nav", "tabs").kids[0], off = trackTree(await trackData({}, { relays: [RELAY] }));
  assert.deepEqual([txt(tab), tab.props.href, tab.props.class], ["Chat", at("chat"), "on"]);
  assert.equal(routeOf(tab.props.href).page, "track");
  const seen = trackTree(await trackData({}, { relays: [RELAY] }), { opened: true }); // opened: the person showed the Chat tab of this track before
  assert.deepEqual([chat, seen].map((l) => l.filter((n) => n.tag === "chat").map((n) => [n.key, n.props.chat.id, n.props.hidden])), [[["ab12cd34", "ab12cd34", false]], [["ab12cd34", "ab12cd34", true]]]);
  assert.equal(off.filter((n) => n.tag === "chat").length, 0); // a chat nobody opened is not mounted: it would hold a stream open on every tab
  const gone = trackTree(await trackData({ tab: "chat" }));
  assert.deepEqual([gone.filter((n) => n.tag === "chat").length, one(gone, "div", "hnil").props["data-empty"]], [0, "chat"]);
  const data = await trackData({ edit: "1" }), edit = trackTree(data);
  assert.ok(data.pane.edit);
  assert.deepEqual([byClass(edit, "doc").length, under(one(edit, "form", "docedit")).filter((n) => n.tag === "a").map((n) => n.props.href)], [0, [at("design")]]); // Cancel closes the editor
  for (const n of trackTree(await trackData({}, { run: { card: "f1", kind: "full-access", runState: "waiting", actor: "human", why: "", reply: true, state: "running", worktree: "/w/feat-x" } }))) {
    if (n.tag === "input" && n.props.type === "text") assert.ok(!("value" in n.props));
    if ("dangerouslySetInnerHTML" in n.props) assert.ok(n.html, n.tag);
  }
});

test("only Icon, Markdown and the chat's script set HTML", () => {
  const dir = new URL("./app/", import.meta.url), SETS = /innerHTML|outerHTML|dangerouslySetInnerHTML|insertAdjacentHTML/;
  for (const f of readdirSync(dir)) for (const line of readFileSync(new URL(f, dir), "utf8").split("\n")) if (SETS.test(line) && f !== "chat.js") assert.ok(f === "views.js" && /^export const (Icon|Markdown) = /.test(line), f + ": " + line);
});

test("the chat's colours, on every page now, set no custom property of Home's", () => {
  const names = (css) => new Set([...css.matchAll(/(--[\w-]+)\s*:/g)].map((m) => m[1]));
  const root = names([...CHAT_CSS.slice(0, CHAT_CSS.indexOf("@scope")).matchAll(/:root\{[^}]*\}/g)].join("")), home = names(CSS);
  assert.ok(root.size > 5 && home.size > 20);
  assert.deepEqual([...root].filter((n) => home.has(n)), []);
});

test("norm: runs of white space are one space", () => assert.equal(norm("  a\r\n\tb  c\n"), "a b c"));

test("settle: a message of only pictures is matched by its pictures too, and a pending without pictures only by a piece without", () => {
  const b = { text: "", pics: [{ id: "b1.png" }, { id: "b2.png" }], state: "sending", why: null }, said = (text, pics) => ({ piece: { id: "u-1", said: text, ...(pics ? { pics } : {}) } });
  assert.equal(settle(b, said("", ["a1.png"])), b); // another picture-only message: not this one
  assert.equal(settle(b, said("")), b);
  assert.equal(settle(b, said("", ["b2.png", "b1.png"])), b); // the order is the message's
  assert.equal(settle(b, said("", ["b1.png", "b2.png"])), null);
  const t = { text: "x", state: "sending", why: null };
  assert.equal(settle(t, said("x", ["a.png"])), t);
  assert.equal(settle(t, said("x")), null);
  const again = settle(b, { open: true });
  assert.equal(settle(again, said("", ["a1.png"])), again);
  assert.equal(settle(again, said("", ["b1.png", "b2.png"])).seen, true);
});

test("settle: the message shown at once, from Send to the stream's copy of it", () => {
  const p = { text: "do  it\n", state: "sending", why: null }, said = (text, more) => ({ piece: { id: "u-1", said: text, ...more } });
  assert.equal(settle(p, said("do it")), null); // 2: the stream's copy, before the answer
  assert.equal(settle(p, said("other")), p);
  assert.equal(settle(p, said("do it", { known: true })), p); // 2: a bubble that was there is drawn again
  assert.equal(settle(p, { piece: { id: "m-1" } }), p); // the agent's
  const sent = settle(p, { ok: true });
  assert.deepEqual(sent, { ...p, state: "sent" });
  assert.equal(settle(sent, said("rewritten")), null); // 3: the next message of a person, whatever its words
  assert.equal(settle(sent, said("rewritten", { known: true })), sent);
  assert.equal(settle(sent, { piece: { id: "m-1" } }), sent); // 6: it waits
  assert.equal(settle(sent, { open: true }), null); // 4: the replay has it
  const again = settle(p, { open: true });
  assert.equal(again.state, "sending");
  const seen = settle(again, said("do it")); // 4: an old message of the same words, or the message itself: the bubble stays
  assert.deepEqual(seen, { ...again, seen: true });
  assert.equal(settle(seen, said("do it")), seen);
  assert.equal(settle(seen, { ok: true }), null); // the post answered after the copy came: nothing is left to wait for
  assert.equal(settle(settle(again, { ok: true }), said("do it")), null);
  assert.equal(settle(settle(again, said("other")), { ok: true }).state, "sent"); // not seen: it waits
  assert.equal(settle(seen, { refused: "No pane." }).state, "failed");
  const failed = settle(p, { refused: "No pane." });
  assert.deepEqual(failed, { ...p, state: "failed", why: "No pane." }); // 5
  for (const e of [said("do it"), { open: true }]) assert.equal(settle(failed, e), failed);
  const lost = settle(p, { refused: "No answer.", lost: true });
  assert.equal(lost.state, "failed");
  assert.equal(settle(lost, said("do it")), null); // it was sent after all
  for (const e of [said("other"), said("do it", { known: true }), { piece: { id: "m-1" } }]) assert.equal(settle(lost, e), lost);
  for (const l of [settle(lost, { open: true }), settle(again, { refused: "No answer.", lost: true })]) assert.equal(settle(l, said("do it")), l); // a replay: it can be an older message
  for (const e of [said("x"), { open: true }, { ok: true }, { refused: "x" }]) assert.equal(settle(null, e), null);
});

test("settle: at ready the replay mark goes, and a sent message with the mark goes only for its own words and pictures", () => {
  const p = { text: "go", state: "sending", why: null }, said = (text, pics) => ({ piece: { id: "u-1", said: text, ...(pics ? { pics } : {}) } }), marked = { ...p, replay: true };
  assert.deepEqual(settle(marked, { ready: true }), p);
  assert.deepEqual(settle({ ...marked, seen: true }, { ready: true }), { ...p, seen: true });
  assert.equal(settle(p, { ready: true }), p);
  const lost = { ...marked, state: "failed", why: "No answer.", lost: true };
  assert.equal(settle(settle(lost, { ready: true }), said("go")), null);
  const refused = { ...marked, state: "failed", why: "No." };
  assert.equal(settle(refused, { ready: true }), refused);
  assert.equal(settle(null, { ready: true }), null);
  const sent = { ...marked, state: "sent" };
  assert.equal(settle(sent, said("older")), sent);
  assert.equal(settle(sent, said("go", ["a.png"])), sent);
  assert.equal(settle(sent, said("go")), null);
});

test("Track: while it loads, when it failed, when it is gone and for a row with no track there is one screen with a way back, never an old track", async () => {
  const row = { title: "Feature x", t: (await trackData()).t }, draw = (over, more) => trackTree(null, { screen: trackScreen({ path: "/w/feat-x", ...over }), row, ...more }), back = (l) => l.some((n) => n.tag === "a" && n.props.href === "/done?group=status"), empty = (l) => isClass(l, "hnil").map((n) => n.props["data-empty"]);
  const loading = draw({}), failed = draw({ failed: true }), gone = draw({ gone: true }, { kept: ["my text"] }), none = trackTree(null, { screen: trackScreen({ path: null }) });
  for (const l of [loading, failed, gone, none]) assert.ok(back(l));
  assert.deepEqual([loading, failed, gone, none].map(empty), [[], ["failed"], ["gone"], ["none"]]);
  assert.deepEqual([loading, gone].map((l) => txt(one(l, "h1", "ttt"))), ["Feature x", "Track"]); // the row's own title until the data is here
  assert.ok(loading.some((n) => n.props["aria-busy"] === "true"));
  assert.deepEqual(failed.filter((n) => n.tag === "a" && txt(n) === "Try again").map((n) => n.props.href), [at("design")]);
  assert.deepEqual(gone.filter((n) => n.tag === "textarea").map((n) => [txt(n), n.props.readonly]), [["my text", true]]); // what was typed is still there to copy
});

test("Lists: the rail keeps the list’s repo filter beside a peek and on a full track", async () => {
  const data = await trackData(), home = JSON.parse(JSON.stringify({ lanes: [], repos: [{ root: "/r/forge", label: "forge", icon: "hammer" }, { root: "/r/b", label: "b", icon: "box" }], loaded: true, countKnown: true, warns: [], links: [], picks: {}, up: true, here: { root: "/r/b" } }));
  const draw = (frame, route, from = "/?repo=/r/b") => all(html`<${Lists} at=${placeOf(routeOf(from))} home=${home} track=${{ frame, route: routeOf(route), under: from, screen: { kind: "track" }, data }} />`), picked = (l) => under(one(l, "nav", "hrail")).filter((n) => n.props["data-view"] === "home").map((n) => n.props.href);
  const peek = draw("peek", "/?repo=/r/b&peek=/w/feat-x"), page = draw("page", at("design"));
  assert.deepEqual([peek, page].map((l) => [isClass(l, "hmain").length, isClass(l, "hbar").length, isClass(l, "track").length, l.filter((n) => n.tag === "h1").length, picked(l)]), [[1, 1, 1, 1, ["/?repo=%2Fr%2Fb"]], [0, 0, 1, 1, ["/?repo=%2Fr%2Fb"]]]); // alone: no list, and no bars of a phone over it
  assert.deepEqual(picked(draw("page", at("design"), "/")), ["/"]);
  assert.ok(under(one(page, "header", "thd")).some((n) => n.props.href === "/?repo=%2Fr%2Fb")); // back to the filter it came from
  const keys = (l) => under(one(under(one(l, "nav", "hrail")), "div", "hkeys")).filter((n) => n.tag === "kbd").map(txt);
  assert.deepEqual([keys(peek), keys(page)], [["j", "k", "Space", "Enter", "r"], ["Esc", "r"]]); // alone, the rail names only the keys that act there
});

test("Lists: the rail beside a peek is icons only while there is no room, and a track alone keeps the button", async () => {
  const data = await trackData(), home = { lanes: [], repos: [], loaded: true, countKnown: true, warns: [], links: [], picks: {}, up: true, here: null };
  const of = (frame, rail, width) => { const list = all(html`<${Lists} at=${placeOf(routeOf("/"))} home=${home} rail=${rail} width=${width} track=${{ frame, route: routeOf("/?peek=/w/feat-x"), under: "/", screen: { kind: "track" }, data }} />`), { props } = one(list, "button", "hrb");
    return [isClass(list, "hm")[0].props.class.split(" ").includes("slim"), props.disabled, props.title]; };
  assert.deepEqual([of("peek", "full", 1100), of("peek", "full", 1280), of("page", "slim", 1280)], [[true, true, "No room for the full rail at this width"], [false, false, null], [true, false, null]]);
});

test("the app's root takes no box: the shell is a child of the body", () => assert.ok(CSS.includes("#app,#page{display:contents}")));

test("docTooBig: each text is at most 1 MiB UTF-8 once its line ends are \\n", () => {
  const MiB = 1048576;
  assert.equal(docTooBig("a", "b"), false);
  assert.equal(docTooBig("a".repeat(MiB), ""), false);
  assert.equal(docTooBig("a".repeat(MiB + 1), ""), true);
  assert.equal(docTooBig("", "a".repeat(MiB + 1)), true);
  assert.equal(docTooBig("a\r\n".repeat(MiB / 2), ""), false); // CRLF counts as one byte
  assert.equal(docTooBig("é".repeat(MiB / 2 + 1), ""), true); // bytes, not letters
});

test("afterSave: a save with nothing typed since goes to the tab; newer typing stays and the sent text is the next base; a refusal or a failure stays", () => {
  const ok = { ok: true, said: "Saved. Recovery: /tmp/previous.md", location: "/track?x" };
  assert.deepEqual(afterSave(ok, "mine", "mine"), { toast: { tone: "done", title: ok.said, text: "", sticky: false }, go: true });
  const typed = afterSave(ok, "mine", "newer");
  assert.equal(typed.go, undefined);
  assert.equal(typed.base, "mine");
  assert.equal(typed.toast.tone, "stop");
  assert.equal(typed.toast.sticky, true);
  assert.equal(typed.toast.text, ok.said + " Newer typing remains unsaved.");
  const refused = afterSave({ ok: false, said: "The branch changed." }, "mine", "mine");
  assert.deepEqual(refused, { toast: { tone: "stop", title: "Save needs attention", text: "The branch changed.", sticky: true } });
  const lost = afterSave(null, "mine", "newer");
  assert.deepEqual(Object.keys(lost), ["toast"]);
  assert.match(lost.toast.text, /Your edit is still here/);
});

test("docKeep: while the editor is open its pane is never replaced, so the text and its base stay together", () => {
  const edit = { text: "a", base: "a", file: "d.md", branch: "b" }, place = { track: "/w", tab: "design" };
  const old = { place, pane: { kind: "doc", edit } }, data = { place, pane: { kind: "doc", edit: null, html: "<p>x</p>" }, rail: 1 };
  assert.equal(docKeep(old, data, true).pane, old.pane);
  assert.equal(docKeep(old, data, true).rail, 1);
  assert.equal(docKeep(old, data, false), data); // the address has no edit: the editor is gone
  assert.equal(docKeep({ place, pane: { kind: "doc", edit: null } }, data, true), data); // nothing is open yet
  assert.equal(docKeep(old, { ...data, place: { ...place, tab: "plan" } }, true).pane, data.pane); // another tab
  assert.equal(docKeep(null, data, true), data);
});

const DOCED = { text: "# d\nnew\n", base: "# d\n", file: "docs/d.md", branch: "feat/x" }, DPLACE = { repo: "/r/forge", track: "/w/feat-x", tab: "design" };
test("Doc: one form to /doc with the identity as hidden fields, the text and the base as defaultValue, keyed on the file", async () => {
  const tree = all(html`<${Doc} edit=${DOCED} place=${DPLACE} back=${at("design")} />`), form = one(tree, "form", "docedit");
  assert.equal(form.props.action, "/doc");
  assert.equal(form.props.method, "post");
  assert.deepEqual({ ...hidden(form), base: undefined }, { base: undefined, repo: "/r/forge", track: "/w/feat-x", tab: "design", file: "docs/d.md", branch: "feat/x" });
  const base = walk(form.kids).find((n) => n.props.name === "base");
  assert.equal(base.props.defaultValue, "# d\n"); // never value: Preact would write it back over a base that main.js moved
  assert.ok(!("value" in base.props));
  const area = tree.find((n) => n.tag === "textarea");
  assert.equal(area.props.name, "text");
  assert.equal(area.props.defaultValue, DOCED.text);
  assert.ok(!("value" in area.props));
  assert.equal(tree.find((n) => n.tag === "button").props.class, "primary");
  assert.equal(tree.find((n) => n.tag === "a").props.href, at("design")); // Cancel: the tab without edit
  const real = await trackData({ edit: "1" }), drawn = trackTree(real);
  assert.equal(drawn.filter((n) => n.props.class === "docedit").length, 1);
  assert.equal(drawn.filter((n) => n.props.href?.includes("edit=1")).length, 0); // no Edit link while the form is open
});

test("pairsOf: a list is one field for each value, so no value is joined with commas", () => {
  assert.deepEqual(pairsOf({ repo: "/r/a", image: ["1.png", "2.png"], issue: 7 }), [["repo", "/r/a"], ["image", "1.png"], ["image", "2.png"], ["issue", 7]]);
  assert.deepEqual([pairsOf({}), pairsOf({ image: [] })], [[], []]);
});

test("takeable: which files become pictures of a message, and why another does not", () => {
  const f = (name, type = "image/png", size = 1) => ({ name, type, size }), [a, b, c, d, e] = "abcde".split("").map((n) => f(n + ".png"));
  assert.equal(MAX_PICTURE, KEPT); // the page's copy of the server's limit
  assert.deepEqual(takeable([a, f("b.jpg", "image/jpeg"), f("c.gif", "image/gif"), f("d.webp", "image/webp", MAX_PICTURE)], 0).refused, []);
  const four = "At most 4 files in one message.";
  assert.deepEqual(takeable([a, b, c, d, e], 0), { take: [a, b, c, d], refused: [four] });
  assert.deepEqual(takeable([a, b], 3), { take: [a], refused: [four] });
  assert.deepEqual(takeable([a, b], 6), { take: [], refused: [four] });
  assert.deepEqual(takeable([a, b], 3, "start"), { take: [a], refused: ["At most 4 pictures in one start."] }); // Start work's
  assert.deepEqual(takeable([f("x.pdf", "application/pdf"), f("y.png", "image/png", MAX_PICTURE + 1), a], 2), { take: [f("x.pdf", "application/pdf"), a], refused: [ "A picture is at most 7 MiB: y.png"] });
});

test("Open agent: the terminal inside Herdr, the chat elsewhere, and off with its reason when there is neither", () => {
  assert.equal(OPEN_AGENT, KEPT_LABEL); // the page's copy of model.js's word
  const focus = { label: OPEN_AGENT, focus: { key: "k", repo: "/r" } }, chat = "/track?repo=r&path=p&tab=chat", link = { label: OPEN_AGENT, cls: "btn", href: chat }, stop = { label: "Stop", post: "/stop", fields: {} };
  assert.deepEqual(actsHere([{ ...focus, chat }, stop], true), [{ ...focus, chat }, stop]);
  assert.deepEqual(actsHere([{ ...focus, chat }, stop], false), [link, stop]);
  assert.deepEqual(actsHere([link, stop], false), [link, stop]);
  assert.deepEqual(actsHere([link, stop], true), [link, stop]);
  assert.deepEqual(actsHere([{ label: OPEN_AGENT, off: "No Herdr window is open on this machine.", chat }], false), [link]);
  assert.deepEqual(actsHere([focus], false), [{ label: OPEN_AGENT, off: NOT_IN_HERDR }]);
  // raise: the terminal program comes to the front on the Mac, so the tap still posts /focus; with a chat it is the chat link
  const raise = { ...focus, raise: true };
  assert.deepEqual(actsHere([raise, stop], false), [raise, stop]);
  assert.deepEqual(actsHere([{ ...raise, chat }], false), [link]);
  assert.deepEqual(actsHere([{ label: OPEN_AGENT, off: "Rex does not answer on this machine.", raise: true }], false), [{ label: OPEN_AGENT, off: "Rex does not answer on this machine.", raise: true }]);
  assert.deepEqual(actsHere([link], false), [link]);
});

test("sendable: a text or a picture, and no picture that is on its way or failed", () => {
  const t = (state) => ({ state });
  assert.deepEqual(sendable("x", []), { ok: true });
  assert.deepEqual(sendable(" ", [t("ok")]), { ok: true });
  assert.deepEqual(sendable("x", [t("ok"), t("up")]), { ok: false, why: "A file is still uploading." });
  assert.deepEqual(sendable("x", [t("bad")]), { ok: false, why: "Remove the file that failed." });
  assert.deepEqual(sendable(" \n", []), { ok: false });
  assert.deepEqual(sendable("x", [1, 2, 3, 4, 5].map(() => t("ok"))), { ok: false, why: "At most 4 files in one message." });
  assert.deepEqual(sendable("x", [1, 2, 3, 4].map(() => t("ok"))), { ok: true });
});

// main.js run as it is, with no browser: Preact's render and hooks and the motions are stubs, and the page is the few things that main.js asks of it.
// A draw is a turn later than its state, as Preact's, and each effect whose values changed runs after it. #m-<id> is on the page when the Design tab's data draws that mockup.
const stub = (src) => "data:text/javascript," + encodeURIComponent(src);
const PREACT = stub(`export const html = (_, v) => v, render = (vnode) => globalThis.__page.mount(vnode), useState = (v) => globalThis.__page.state(v), useEffect = (fn, deps) => globalThis.__page.effect(fn, deps), useLayoutEffect = useEffect;`);
const STILL = stub("export const look = () => null, play = () => {};");
let pages = 0;
const openApp = async (t, address, home, tracks, terminal) => {
  const real = {}, set = (name, value) => { if (!(name in real)) real[name] = Object.getOwnPropertyDescriptor(globalThis, name); Object.defineProperty(globalThis, name, { value, configurable: true, writable: true }); };
  t.after(() => { for (const [name, was] of Object.entries(real)) if (was) Object.defineProperty(globalThis, name, was); else delete globalThis[name]; });
  const at = new URL(address, "http://home"), location = { origin: at.origin, reload() {}, replace() {} };
  for (const k of ["href", "pathname", "search", "hash"]) Object.defineProperty(location, k, { get: () => at[k] });
  const move = (state, _title, to) => { at.href = new URL(to, at).href; }, listeners = {}, scrolled = [];
  let changed;
  const part = { inert: false, contains: () => false, focus() {} }, root = { querySelector: (s) => (s === "#page" ? part : null), querySelectorAll: () => [], addEventListener: (type, fn) => { listeners[type] ??= fn; } };
  let view, App, effects = [], i = 0, queued = false;
  const draw = () => {
    queued = false; i = 0;
    const run = [];
    page.effect = (fn, deps) => { const n = i++, was = effects[n]; if (!was || !deps || deps.some((d, k) => d !== was.deps[k])) run.push(fn); effects[n] = { deps }; };
    App();
    for (const fn of run) fn();
  };
  const redraw = () => { if (!queued) { queued = true; queueMicrotask(draw); } };
  const page = { state: (v) => { view ??= v; return [view, (next) => { view = next; redraw(); }]; }, mount: (vnode) => { App = vnode; redraw(); } };
  set("__page", page);
  set("location", location);
  set("history", { state: null, pushState: move, replaceState: move });
  const empty = { getItem: () => null, setItem() {} };
  set("sessionStorage", empty); set("localStorage", empty);
  set("matchMedia", () => ({ matches: true, addEventListener() {} }));
  const element = (id) => view?.track?.place.tab === "design" && view.track.pane.mockups.some((m) => "m-" + m.id === id) ? { scrollIntoView: (o) => scrolled.push([id, o.block]) } : null;
  set("document", { getElementById: (id) => (id === "app" ? root : element(id)), addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } }, activeElement: null, body: {}, title: "" });
  set("window", { visualViewport: null });
  set("addEventListener", (type, fn) => { listeners["window " + type] ??= fn; });
  set("getSelection", () => ({ isCollapsed: true })); set("innerHeight", 800); set("innerWidth", 1200);
  set("setInterval", () => 0);
  set("EventSource", class { static OPEN = 1; static CLOSED = 2; readyState = 1; addEventListener(type, fn) { if (type === "changed") changed = fn; } close() {} });
  set("fetch", async (url, opts) => {
    if (url === "/terminal") return { status: 200, json: () => terminal(opts) };
    const u = new URL(url, at), body = u.pathname === "/api/home" ? home : u.pathname === "/api/track" ? tracks[u.searchParams.get("path")]?.[u.searchParams.get("tab") ?? "default"] : null;
    return { status: body ? 200 : 404, json: async () => structuredClone(body ?? {}) };
  });
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8").replace(/from "([^"]+)"/g, (_, from) => 'from "' + (from.endsWith("htm-preact.mjs") ? PREACT : from === "./motion.js" ? STILL : new URL(from, new URL("./app/main.js", import.meta.url)).href) + '"');
  await import(stub(src + "\n// page " + ++pages));
  const settle = async () => {
    await new Promise(setImmediate); // let the fetches and draws queue their timers
    t.mock.timers.tick(200); // past REST
    await new Promise(setImmediate);
  };
  await settle();
  const click = async (href) => {
    const u = new URL(href, at), a = { target: "", origin: u.origin, pathname: u.pathname, search: u.search, hash: u.hash, matches: () => false, hasAttribute: () => false, closest: (s) => (s === "a" ? a : null) };
    listeners.click({ button: 0, detail: 1, target: a, defaultPrevented: false, preventDefault() {} });
    await settle();
  };
  return { click, scrolled, shell: () => view.shell, address: () => at.pathname + at.search + at.hash, changed: async () => { changed(); await settle(); }, redraw: async () => { redraw(); await settle(); }, popstate: async () => { listeners["window popstate"](); await settle(); } };
};

test("main.js: the resolved default survives stream refresh for both frames", async (t) => {
  const home = await homeData(), chat = await trackData({ tab: "chat" }, { relays: [{ id: "ab12cd34", cwd: "/w/feat-x", state: "idle", kind: "claude" }] });
  const tracks = { "/w/feat-x": { default: chat, chat } };
  t.mock.timers.enable({ apis: ["setTimeout"] });
  for (const address of ["/track?repo=/r/forge&path=/w/feat-x", "/?peek=/w/feat-x"]) {
    const app = await openApp(t, address, home, tracks);
    assert.match(app.address(), /tab=chat/);
    tracks["/w/feat-x"].default = null;
    await app.changed();
    assert.match(app.address(), /tab=chat/);
    tracks["/w/feat-x"].default = chat;
  }
});

test("main.js: a mockup's link in the chat opens the Design tab of the same frame and scrolls there once", async (t) => {
  const ID = "2026-12-24-x-mockup/page.html", HASH = "#m-" + ID, PEEK = "/?peek=%2Fw%2Ffeat-x&tab=chat", LINK = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=design" + HASH;
  const home = await homeData(), design = await trackData(), chat = await trackData({ tab: "chat" });
  design.pane.mockups = [{ id: ID, name: "page.html", kind: "html", src: "/mockup" }];
  const tracks = { "/w/feat-x": { chat, design }, "/w/other": { design: { ...design, place: { ...design.place, track: "/w/other" } } } };
  const once = ["m-" + ID, "start"];

  t.mock.timers.enable({ apis: ["setTimeout"] });
  const app = await openApp(t, PEEK, home, tracks);
  await app.click(LINK);
  assert.equal(app.address(), "/?peek=%2Fw%2Ffeat-x&tab=design" + HASH); // the peek's tab, not the full page
  assert.deepEqual(app.scrolled, [once]);
  await app.redraw();
  assert.deepEqual(app.scrolled, [once]); // a later draw does not pull the reader back
  await app.click(PEEK);
  await app.click(LINK);
  assert.deepEqual(app.scrolled, [once, once]);
  await app.click(LINK); // on the Design tab already
  assert.deepEqual(app.scrolled, [once, once, once]);

  const full = await openApp(t, LINK, home, tracks);
  assert.deepEqual([full.scrolled, full.address()], [[once], LINK]);
  const herdr = await openApp(t, LINK.replace("&tab", "&in=herdr&tab"), home, tracks);
  assert.deepEqual([herdr.scrolled, herdr.address()], [[once], LINK]); // the address loses ?in=herdr and keeps the hash

  const none = await openApp(t, PEEK, home, tracks);
  await none.click(LINK.replace("page.html", "gone.html"));
  assert.deepEqual(none.scrolled, []);
  for (const away of [PEEK, "/?peek=%2Fw%2Fother&tab=design"]) {
    await none.click(PEEK); // the chat's data is drawn: it has no mockup
    design.pane.mockups = [];
    await none.click(LINK); // asked for, and not on the page yet
    await none.click(away);
    design.pane.mockups = [{ id: ID, name: "page.html", kind: "html", src: "/mockup" }];
    tracks["/w/other"].design.pane = design.pane;
    await none.click("/?peek=%2Fw%2Ffeat-x&tab=design");
    assert.deepEqual(none.scrolled, [], away);
  }
  await none.click(PEEK);
  design.pane.mockups = [];
  await none.click(LINK);
  await none.popstate();
  design.pane.mockups = [{ id: ID, name: "page.html", kind: "html", src: "/mockup" }];
  await none.redraw(); await none.click("/?peek=%2Fw%2Ffeat-x&tab=design");
  assert.deepEqual(none.scrolled, []);

  const late = await openApp(t, PEEK, home, tracks);
  design.pane.mockups = [];
  await late.click(LINK); // the Design tab's data is drawn without it
  design.pane.mockups = [{ id: ID, name: "page.html", kind: "html", src: "/mockup" }];
  await late.changed(); // a later read brings it: the reader is not pulled
  assert.deepEqual(late.scrolled, []);
});

test("track filters round trip with the open tab and stay out of Backlog", () => {
  const read = (url) => placeOf(routeOf(url)), round = (at) => read(placeHref(at));
  const base = { view: "home", repo: "/r/a", group: "status", needs: false, shape: "floor", peek: "/w/a", tab: "plan" };
  const at = read("/?q=fix+it&repo=/r/a&group=status&needs=1&view=floor&peek=/w/a&tab=plan&phase=build&status=work&runsIn=forge&pr=yes");
  assert.deepEqual(at, { ...base, needs: true, q: "fix it", phase: "build", status: "work", runsIn: "forge", pr: "yes" });
  assert.deepEqual(round(at), at);
  const { q, ...rest } = at;
  assert.deepEqual(round({ ...at, q: "" }), rest);
  assert.deepEqual(clearFilters(at), { ...base, repo: null });
  const done = round(toView(at, "done"));
  assert.deepEqual(done, { view: "done", repo: "/r/a", group: "status", needs: false, shape: "floor" });
  assert.deepEqual(round({ ...done, q: "foo", status: "work" }), { ...done, q: "foo" });
  assert.equal(round(toNeeds({ ...done, q: "foo" })).q, undefined);
  const backlog = read("/backlog?q=foo&by=agent&label=bug&pr=yes");
  assert.deepEqual(backlog, { view: "backlog", repo: null, group: "repo", needs: false });
  assert.deepEqual(routeOf(placeHref(backlog, { q: "foo", by: "agent", label: ["bug"] })).params, { q: "foo", by: "agent", label: ["bug"] });
});

test("Terminal in the page and Peek has an interactive frame and a matching Pop out link", async () => {
  const options = { readTerminal: () => "herdr-app https://mac.example" };
  const d = await trackData({ tab: "terminal" }, options);
  assert.ok(d.pane.key);
  d.pane.url = "https://mac.example/?arg=forge-123";
  for (const frame of ["page", "peek"]) {
    const nodes = pane(trackTree(d, { frame })), f = nodes.find((n) => n.tag === "iframe")?.props;
    const link = nodes.find((n) => n.tag === "a" && txt(n).includes("Pop out"))?.props;
    assert.ok(f?.title && f.sandbox == null);
    assert.deepEqual([f.src, link.href, link.target, link.rel], ["https://mac.example/?arg=forge-123", f.src, "_blank", "noreferrer"]);
    assert.match(txt(one(nodes, "div", "terminal")), /Shell · forge/);
  }
  assert.equal(trackTree(await trackData({ tab: "overview" }, options)).some((n) => n.tag === "iframe"), false);
});

test("Terminal posts once per visit, keeps the shell on refresh and ignores a late answer for a different track", async (t) => {
  const home = await homeData(), terminal = await trackData({ tab: "terminal" });
  const other = { ...terminal, place: { ...terminal.place, track: "/w/other" }, pane: { kind: "terminal", key: "other" } };
  const posts = [];
  let late;
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const app = await openApp(t, at("terminal"), home, { "/w/feat-x": { terminal }, "/w/other": { terminal: other } }, ({ body }) => {
    posts.push(Object.fromEntries(body));
    return posts.length === 1 ? new Promise((r) => { late = r; }) : { ok: true, url: "https://other.example" };
  });
  await app.changed();
  assert.deepEqual(posts, [{ ...PLACE, key: terminal.pane.key }]);
  await app.click("/track?repo=/r/forge&path=/w/other&tab=terminal");
  late({ ok: true, url: "https://old.example" });
  await app.changed();
  assert.equal(posts.length, 2);
  assert.equal(app.shell().url, "https://other.example");
});

test("Terminal shows the refusal and retries the same shell only on request", async (t) => {
  const home = await homeData(), terminal = await trackData({ tab: "terminal" });
  let visits = 0;
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const app = await openApp(t, at("terminal"), home, { "/w/feat-x": { terminal } }, () => ++visits === 1 ? { ok: false, why: "No server." } : { ok: true, url: "https://mac.example" });
  await app.changed();
  assert.equal(visits, 1);
  const nodes = pane(trackTree({ ...terminal, pane: app.shell() }));
  assert.equal(txt(nodes.find((n) => n.props.role === "alert")), "No server.");
  await nodes.find((n) => n.tag === "button" && txt(n) === "Try again").props.onClick();
  await app.redraw();
  assert.equal(app.shell().url, "https://mac.example");
});

for (const unavailable of [false, true]) test("An open Terminal refuses a replacement at the same path" + (unavailable ? " after an outage" : ""), async (t) => {
  const home = await homeData(), terminal = await trackData({ tab: "terminal" }), overview = await trackData({ tab: "overview" });
  const posts = [];
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const app = await openApp(t, at("terminal"), home, { [PLACE.track]: { terminal, overview } }, ({ body }) => {
    posts.push(body.get("key"));
    return { ok: true, url: "https://mac.example/?arg=" + body.get("key") };
  });
  const first = terminal.pane.key;
  assert.ok(app.shell().url);
  if (unavailable) {
    terminal.pane = { kind: "terminal", why: "This worktree is unavailable." };
    await app.changed();
  }
  terminal.pane = { kind: "terminal", key: "replacement" };
  await app.changed();
  assert.deepEqual(posts, [first]);
  const nodes = pane(trackTree({ ...terminal, pane: app.shell() }));
  assert.equal(nodes.some((n) => n.tag === "iframe"), false);
  assert.match(txt(nodes.find((n) => n.props.role === "alert")), /reopen/i);
  await app.click(at("overview"));
  await app.click(at("terminal"));
  assert.deepEqual(posts, [first, "replacement"]);
});

const REMOVE = { label: "Remove worktree", post: "/next", fields: { key: "t::/w/a", repo: "/r", branch: "feat/a", step: "Remove worktree" } };
const doneRow = (over = {}) => ({ key: "a", lane: "done", title: "A", machine: null, acts: [REMOVE], deliveries: [], t: { title: "A", repo: { label: "forge" }, pr: { number: 5 }, last: Date.now() - 3600000, status: { group: "done" } }, ...over });

test("removables: the done tracks of this machine whose worktree can go", () => {
  const rows = [doneRow(), doneRow({ machine: "mini" }), doneRow({ acts: [] }), doneRow({ acts: [{ ...REMOVE, off: "why" }] }), doneRow({ acts: [{ label: "Open agent", post: "/focus", fields: {} }] }), doneRow({ title: "B", acts: [{ ...REMOVE, waiting: true, fields: { key: "t::/w/b" } }], t: { repo: null, pr: null, last: 1 } })];
  assert.deepEqual(removables(rows), [{ value: '["t::/w/a","feat/a",false]', title: "A", repo: "forge", ref: "#5", last: rows[0].t.last, waiting: false }, { value: '["t::/w/b","",true]', title: "B", repo: "", ref: "", last: 1, waiting: true }]);
  assert.deepEqual([removeWords(1), removeWords(2), removeWords(0)], ["Remove 1 worktree", "Remove 2 worktrees", "Remove 0 worktrees"]);
  assert.equal(removeAsk([doneRow({ acts: [] })], "/r"), null);
  const ask = removeAsk([doneRow()], "/r");
  assert.deepEqual([ask.action, ask.fields, ask.label, ask.title, ask.list.length], ["/remove-worktrees", { repo: "/r" }, "Remove 1 worktree", "Remove 1 worktree?", 1]);
});

test("Done this week says how many still have a worktree, and the button is not drawn at zero", () => {
  const draw = (rows) => { const list = all(html`<${Lists} at=${placeOf(routeOf("/done"))} home=${{ loaded: true, countKnown: true, repos: [{ root: "/r", label: "forge" }], machines: [], links: [], warns: [], picks: {}, here: { root: "/r" }, lanes: [{ key: "done", rows }] }} />`), say = list.find((n) => String(n.props.class).startsWith("hsay")); return [txt([say, ...walk(say.kids)].find((n) => n.tag === "p")), list.some((n) => "data-remove-worktrees" in n.props)]; };
  assert.deepEqual(draw([doneRow()]), ["1 track · 1 local worktree", true]);
  assert.deepEqual(draw([doneRow(), doneRow({ key: "b" }), doneRow({ key: "c", acts: [] })]), ["3 tracks · 2 local worktrees", true]);
  assert.deepEqual(draw([doneRow({ acts: [] })]), ["Cooled: 1 track is done and needs nothing more.", false]);
});

test("collapsed Done rows show release progress", () => {
  for (const line of ["PR #5 · waiting for release", "PR #5 released to production · following the deploy", "PR #5 released to production · not checked live"]) {
    const row = doneRow({ t: { ...doneRow().t, line, phase: { at: 5 } } });
    const list = all(html`<${Lists} at=${placeOf(routeOf("/done"))} home=${{ loaded: true, countKnown: true, repos: [], machines: [], links: [], warns: [], picks: {}, here: {}, lanes: [{ key: "done", rows: [row] }] }} />`);
    assert.ok(list.some((n) => n.props.class === "hsb2" && txt(n) === line));
  }
});

test("Confirm with a list: every worktree ticked, one box for all, and a question said", () => {
  const list = all(html`<${Confirm} confirm=${removeAsk([doneRow(), doneRow({ title: "B", acts: [{ ...REMOVE, waiting: true, fields: { key: "t::/w/b", branch: "feat/b" } }] })], "/r")} back="/done" />`);
  assert.ok(list.some((n) => n.props.class === "dlg many"));
  assert.equal(txt(list.find((n) => n.tag === "h1")), "Remove 2 worktrees?");
  const boxes = list.filter((n) => n.tag === "input" && n.props.type === "checkbox");
  assert.deepEqual(boxes.map((n) => [n.props.name, "data-all" in n.props, n.props.defaultChecked]), [[undefined, true, true], ["track", false, true], ["track", false, true]]);
  assert.equal(boxes[2].props.value, '["t::/w/b","feat/b",true]');
  assert.deepEqual(list.filter((n) => n.tag === "li").map((n) => n.key), [boxes[1].props.value, boxes[2].props.value]);
  assert.deepEqual(list.filter((n) => n.tag === "small").map((n) => txt(n)), ["Its agent has an unanswered question"]);
  assert.ok(txt(list.find((n) => n.props.class === "mall")).includes("All 2"));
  assert.deepEqual(["mrp", "mrf", "mag"].map((c) => txt(list.find((n) => n.props.class === c))), ["forge", "#5", "1h"]);
  assert.equal(txt(list.find((n) => n.tag === "button")), "Remove 2 worktrees");
  assert.ok(all(html`<${Confirm} confirm=${{ text: "Merge now?", action: "/answer", fields: {}, label: "Merge" }} back="/" />`).some((n) => n.props.class === "dlg small"));
});

test("Track: content markers use availability, explicit phases and running checks", async () => {
  const d = await trackData({ tab: "overview" }), links = (data) => under(one(trackTree(data), "aside", "toverview")).filter(n => n.tag === "a" && n.props["data-content"]);
  const state = { ...d.rail.state, tone: "work", phase: "Designing", pr: { ...d.rail.state.pr, checks: { passed: 1, failed: 1, running: 1 } } };
  const data = { ...d, t: { ...d.t, phase: { word: "Designing" } }, rail: { ...d.rail, state }, tabs: d.tabs.map(t => t.key === "design" ? { ...t, empty: true } : t) };
  const tabs = under(one(trackTree({ ...data, chat: { id: "chat" } }), "nav", "tabs")).filter(n => n.tag === "a");
  assert.deepEqual(tabs.map(txt), ["Chat", "Design", "Plan", "PR", "Terminal"]);
  assert.deepEqual(tabs.filter(n => n.props["data-content"]).map(n => [n.props["data-content"], n.props["data-empty"], n.props["data-active"]]), [["design", "true", "true"], ["plan", "false", "false"], ["pr", "false", "true"]]);
  const rows = links(data);
  for (const link of [...rows, ...tabs.filter(n => n.props["data-content"])]) assert.equal(isClass(under(link), "content-status").length, 1);
  assert.ok(!trackTree(data).some(n => n.props.class === "tky"));
  assert.deepEqual(rows.map(n => n.props["data-content"]), ["design", "plan", "pr"]);
  assert.deepEqual(rows.map(n => [n.props["data-empty"], n.props["data-active"]]), [["true", "true"], ["false", "false"], ["false", "true"]]);
  assert.equal(links({ ...data, t: { ...data.t, phase: { word: "Building" } } })[0].props["data-active"], "false");
  assert.equal(links({ ...data, rail: { ...data.rail, state: { ...state, tone: "idle" } } })[0].props["data-active"], "false");
});

test("a document echo arriving before Send settles replaces its pending bubble", () => {
  const block = "\n\nAttachment: a.log\ncontents\nEnd of attachment";
  const p = { text: "look", state: "sending", pics: [{ block, id: "a.txt" }, { id: "a.png" }] };
  assert.equal(settle(p, { piece: { said: "look" + block, pics: ["a.png"] } }), null);
  assert.equal(settle(p, { piece: { said: "look", pics: ["a.png"] } }), p);
});

test("idle chat compact row offers reply or end", () => {
  const row = { t: { status: { group: "needs", sub: "agent-idle" } }, acts: [{ label: "Remove worktree", post: "/next", nokey: true }], ask: { reply: { questions: [] } }, deliveries: [] };
  assert.deepEqual(statusWords(row), ["Agent idle", null]);
  assert.equal(buttonOf(row).button.label, "Reply or end");
});

test("idle chat removal posts a confirmation and refuses a stale session", async () => {
  const f = fakeCore({}, (cmd, args) => cmd === "git" ? { code: 0, stdout: args.includes("--count") ? "0" : "" } : cmd === "gh" ? { code: 0, stdout: "[]" } : {});
  seed(f);
  const data = f.core.repos[0].data, cache = f.store.get("forge.muster.").files;
  data.ahead["/w/feat-x"] = 0; data.base = "origin/main";
  const run = { card: "c_idle", kind: "full-access", state: "waiting", runState: "waiting", actor: "human", title: "Idle chat", repo: "o/forge", clone: "/r/forge", branch: "feat/x", worktree: "/w/feat-x", worktreeOwn: true, worktreePresence: "available", reply: true, chat: { id: "s1", state: "idle", reply: true } };
  cache.runs.push(run);
  const a = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  const query = new URLSearchParams({ repo: "/r/forge" });
  const home = JSON.parse((await a({ ...rq("/api/home"), query })).body);
  const row = home.lanes.flatMap((l) => l.rows).find((r) => r.key.includes("c_idle"));
  const remove = row.acts.find((x) => x.label === "Remove worktree");
  const send = (fields) => a({ ...rq("/next"), method: "POST", form: new URLSearchParams(fields) });
  const confirm = await send(remove.fields);
  const token = confirm.body.match(/name="confirmed" value="([^"]+)"/)[1];
  run.chat.id = "s2";
  await send({ ...remove.fields, confirmed: token });
  assert.equal(f.calls.some((c) => c.cmd === "git" && c.args.includes("remove")), false);
});
