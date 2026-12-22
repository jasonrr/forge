import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { ICONS } from "./app/icons.js";
import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, answered, confirmWaits, matches, leftPlace, startLabel, doing, unanswered, dropped, elsewhere, docTooBig, afterSave, docKeep, norm, settle, TRACK_PATH, takeable, sendable, MAX_PICTURE, placeOf, rowsOf } from "./app/logic.js";
import { confirmPage, CSS } from "./page.js";
import { tapsOf, typedOf, nameOf } from "./app/taps.js";
import { Lists, Home, Row, Lane, Ask, RepoMenu, Toasts, Confirm, Markdown, Icon, Backlog, Start, Track, Doc } from "./app/views.js";
import { Chat } from "./app/chat.js";
import { CHAT_CSS } from "./chat-page.js";
import { MAX_PICTURE as KEPT } from "./pictures.js";
import { html } from "./vendor/htm-preact.mjs";

const VENDOR = new URL("./vendor/htm-preact.mjs", import.meta.url);
const rq = (path) => ({ method: "GET", path, query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {} });
const app = () => { const f = fakeCore(); seed(f); return createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" }); };

test("the vendor file is the one a person reviewed", () => {
  const b = readFileSync(VENDOR);
  assert.ok(
    createHash("sha256").update(b).digest("hex") === "72284e8e9079c87817145df1110f74e8a2aa040b2fc384922e18dfcb46fc1fd7" && b.length === 13194,
    "home/vendor/htm-preact.mjs changed: a vendor update is a pull request of its own that a person reviews",
  );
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
  assert.ok(names.has("plus") && names.has("loader"));
  for (const n of names) assert.ok(n in ICONS, n);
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
  for (const p of ["/app/logic.js", "/app/taps.js", "/app/chat.js", "/app/views.js", "/app/main.js"]) assert.equal((await app()(rq(p))).headers["content-type"], "text/javascript; charset=utf-8", p);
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
    ...["chat", "design", "plan", "pr", "issues"].map((tab) => [TRACK_PATH + "?repo=/r/forge&path=/w/a b&tab=" + tab, "track", { repo, path: "/w/a b", tab }]), [TRACK_PATH + "?repo=/r/forge&path=/w/x&tab=plan&edit=1", "track", { repo, path: "/w/x", tab: "plan", edit: "1" }]]) {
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

test("homeKey: moves, acts, and keys that are not Home's", () => {
  const rows = [{ key: "a", lane: "needs" }, { key: "b", lane: "flight" }, { key: "c", lane: "done" }];
  const k = (key, cur, o) => homeKey(key, rows, cur, o);
  for (const [key, cur, to] of [["j", "a", "b"], ["ArrowDown", "a", "b"], ["k", "b", "a"], ["ArrowUp", "b", "a"], ["k", "a", "a"], ["j", "c", "c"], ["Home", "c", "a"], ["End", "a", "c"], ["j", "zz", "b"]]) assert.deepEqual(k(key, cur), { cur: to }, key + " from " + cur);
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
  assert.equal(k("x", "a"), null);
  for (const key of ["j", "k", "Enter", "o", "Home", "End", "ArrowDown", "x"]) assert.equal(homeKey(key, [], null), null, key);
  assert.deepEqual(homeKey("r", [], null), { act: "refresh" });
  assert.deepEqual(homeKey("Escape", [], null, { toast: true }), { act: "toast" });
  for (const key of ["Enter", "o"]) for (const cur of [null, "missing"]) assert.equal(homeKey(key, [{ key: "a", lane: "needs" }], cur), null);
});

test("doing: a pressed button's own label in its doing form, and never an outcome", () => {
  for (const [label, text] of [["Merge", "Merging…"], ["Start", "Starting…"], ["Start on #7", "Starting…"], ["Start work", "Starting…"], ["Start it with Full access", "Starting…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"],
    ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"], ["Answer", "Answering…"], ["Send note", "Sending…"], ["Pause", "Pausing…"], ["Done", "Recording…"], ["Remove worktree", "Removing worktree…"], ["Send back", "Send back…"], ["Start over", "Start over…"], ["constructor", "constructor…"]]) assert.equal(doing(label), text, label);
});

// A page of plain objects: what taps.js reads of a form and its buttons.
const button = (label, { name = "", value = "", icon = false } = {}) => ({ name, value, disabled: false, isConnected: true, firstChild: icon ? { nodeType: 1 } : { nodeType: 3, data: label }, classes: new Set(), attrs: {},
  classList: { add(c) { this.of.classes.add(c); }, remove(c) { this.of.classes.delete(c); } }, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } });
const formOf = (row, action, hidden, buttons) => {
  for (const b of buttons) b.classList.of = b;
  return { closest: () => (row === null ? null : { dataset: { row } }), getAttribute: () => action,
    querySelectorAll: (sel) => (sel.startsWith("input") ? Object.entries(hidden).map(([name, value]) => ({ name, value })) : sel.includes(":not(:disabled)") ? buttons.filter((b) => !b.disabled) : buttons) };
};
const page = (...forms) => { const p = { forms, querySelectorAll: () => p.forms }; return p; };
const look = (b) => [b.firstChild.data, b.disabled, b.classes.has("going"), b.attrs["aria-busy"] ?? null];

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
  const start = button("Start on #7"), form = formOf(null, "/start", { repo: "/r" }, [start]), taps = tapsOf(page(form));
  taps.begin("t1", form, start);
  start.firstChild.data = "Start on #8"; start.classes.clear();
  taps.draw();
  assert.deepEqual(look(start), ["Starting…", true, true, "true"]);
  taps.draw();
  taps.end("t1");
  assert.equal(start.firstChild.data, "Start on #8");
});

test("taps: a row that is drawn anew has the look on its new button, found by the row, the action, the hidden fields and the button's own value", () => {
  const old = button("Send back", { name: "pick", value: "Send back" }), form = formOf("r1", "/answer", { id: "q1" }, [old]), root = page(form), taps = tapsOf(root);
  taps.begin("t1", form, old);
  taps.step("t1", "Step");
  old.isConnected = false;
  const note = button("Send note"), anew = button("Send back", { name: "pick", value: "Send back" }), merge = button("Merge", { name: "pick", value: "Merge" }), other = button("Send back", { name: "pick", value: "Send back" });
  root.forms = [formOf("r2", "/answer", { id: "q2" }, [other]), formOf("r1", "/answer", { id: "q1" }, [note]), formOf("r1", "/answer", { id: "q1" }, [merge, anew])];
  taps.draw();
  assert.deepEqual([look(anew), look(merge), look(note), look(other)], [["Step", true, true, "true"], ["Merge", true, false, null], ["Send note", false, false, null], ["Send back", false, false, null]]);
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
  assert.deepEqual(anew.map(look), [["Send answers", false, false, null], ["Sending…", true, true, "true"]]);
  taps.end("t1");
  assert.deepEqual(anew.map(look), [["Send answers", false, false, null], ["Send", false, false, null]]);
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

test("main.js gives each POST a tap id, begins and ends its look, follows its steps, and draws it again after syncStart", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  const at = ["taps.begin(tap, form, by);", "await send(action, body, tap);", "taps.end(tap);", "if (result.ok) {"].map((s) => src.indexOf(s));
  assert.ok(at.every((n, i) => n > 0 && (!i || n > at[i - 1])), at.join());
  assert.ok(src.includes("\n  const result = await send(action, body, tap);\n  taps.end(tap);\n")); // directly after the answer, whatever it is: a refused tap ends too
  assert.doesNotMatch(src.slice(src.indexOf("e.preventDefault();\n  if (by?.name)"), at[0]), /await/); // the look comes before the first wait
  assert.match(src, /addEventListener\("progress"/);
  assert.ok(src.indexOf("useEffect(() => taps.draw())") > src.indexOf('if (route.page === "start") syncStart(); });'));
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
  const none = { away: false, closes: false, unsent: false, stays: false, load: false };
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
  // Start: a refusal stays in the form, or its text is kept when the form is gone.
  assert.deepEqual(does({ ...ran, location: "/track?repo=/r&path=/w" }, { start: true }), { ...none, toast, go: { page: "track", params: { repo: "/r", path: "/w" } }, load: true }); // it ran: the form does not stay
  assert.deepEqual(does(no, { start: true }), { ...none, toast, stays: true });
  assert.deepEqual(does(no, { start: true, offScreen: true }), { ...none, away: true, toast, unsent: true });
  assert.deepEqual(does(no, { start: true, now: track }), { ...none, away: true, toast, unsent: true });
  assert.deepEqual(does(ran, { start: true, offScreen: true }), { ...none, away: true, toast, load: true });
});

test("main.js does what answered says, and decides nothing itself", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8"), call = "  const next = answered(result, { at, now: placeNow(), openConfirm: state.confirm, own: confirm, route: state.route, under: listRoute(state.under), start, offScreen: start && !form.isConnected });\n", from = src.indexOf(call);
  assert.ok(from > src.indexOf("taps.end(tap);"));
  const rest = src.slice(from + call.length, src.indexOf("\n};\n", from));
  assert.deepEqual([...rest.matchAll(/\bif \((.*?)\) /g)].map((m) => m[1]), ["next.unsent", "next.confirm", "next.closes", "next.stays", "document.activeElement === document.body", "!result.lost", "next.toast", "next.go", "!moves", "next.load"]);
  assert.match(rest, /if \(next\.confirm\) update\(\{ confirm: \{ \.\.\.next\.confirm, request \} \}\);\n  else if \(next\.closes\) update\(\{ confirm: null \}\);\n/);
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

test("main.js: a click that opens a row selects it, and the opened part takes the focus, never its text box", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  for (const line of ["mark(b.dataset.open, true);", 'inside: !!e.target.closest?.(".hopen")', 'root.querySelector(".hopen")?.focus({ preventScroll: true })', 'row?.querySelector(".htt, .hin").scrollIntoView({ block: "nearest" })', "useEffect(() => typed.draw());", "typed.forget(sentAs, sent);", '"input, textarea, summary, select, [contenteditable]"']) assert.ok(src.includes(line), line);
});

test("main.js: Enter and o press what the row marks, n opens Start work, and the wheel is taken only when it scrolls the repositories", () => {
  const src = readFileSync(new URL("./app/main.js", import.meta.url), "utf8");
  for (const line of ['if (r.act === "run") cur?.querySelector("[data-do]")?.click();', 'if (r.act === "open") cur?.querySelector("[data-out]")?.click();', 'if (r.act === "start") root.querySelector("a[data-start]")?.click();']) assert.ok(src.includes(line), line);
  assert.match(src, /addEventListener\("wheel", onWheel, \{ passive: false \}\)/);
  assert.ok(src.indexOf("room >= 1") < src.indexOf("e.preventDefault(); s.scrollLeft += by;"));
  assert.match(src, /under: underOf\(here\(\), hrefOf\(listRoute\(read\(LIST\)\)\)\)/); // the way back from a track, also after a reload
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

const ROW = { key: "run::x", lane: "needs", title: "X", href: null, url: null, urlLabel: "Open on GitHub", dense: false, ref: "", meta: "", icon: "circle", tone: null, root: "/r", card: { tone: "you", label: "Needs you", text: "", facts: [] }, deliveries: [], ask: null };

test("Row: a form for each post act, a link for an href act, and the first button of a card that waits for you is yellow", () => {
  const acts = [{ label: "Started", done: true }, { label: "Remove", post: "/next", fields: { key: "k" }, nokey: true }, { label: "Go", post: "/next", fields: { key: "k", step: ["a", "b"] }, pick: true }, { label: "Open agent", focus: { key: "k", repo: "/q" } }, { label: "Start", cls: "btn", href: "/start?issue=7" }];
  const picks = [{ key: "claude", name: "Claude", why: "", models: [{ value: "claude:", label: "Default" }, { value: "claude:opus", label: "opus" }] }];
  const list = all(html`<${Row} row=${{ ...ROW, acts }} picks=${picks} repo="/r" />`), forms = list.filter((n) => n.tag === "form");
  assert.deepEqual(forms.map((n) => [n.props.method, n.props.action]), [["post", "/next"], ["post", "/next"], ["post", "/focus"]]);
  assert.deepEqual(forms.map((n) => walk(n.kids).filter((x) => x.tag === "input").map((x) => [x.props.type, x.props.name, x.props.value].join(" "))),
    [["hidden key k", "hidden repo /r"], ["hidden key k", "hidden step a", "hidden step b", "hidden repo /r"], ["hidden key k", "hidden repo /q"]]);
  assert.deepEqual(forms.map((n) => walk(n.kids).find((x) => x.tag === "button").props.class ?? null), ["nokey", "you", null]);
  assert.deepEqual(walk(forms[1].kids).filter((x) => x.props.name === "pick").map((x) => x.props.value), ["claude:", "claude:opus"]);
  assert.deepEqual(list.filter((n) => n.tag === "a").map((n) => [n.props.href, n.props.class]), [["/start?issue=7", "btn"]]);
  const link = all(html`<${Row} row=${{ ...ROW, acts: acts.slice(4) }} repo="/r" />`).find((n) => n.tag === "a");
  assert.equal(link.props.class, "btn you");
  const idle = all(html`<${Row} row=${{ ...ROW, card: { ...ROW.card, tone: "idle" }, acts }} picks=${picks} repo="/r" />`);
  assert.ok(!idle.some((n) => /\byou\b/.test(n.props.class ?? "")));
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

test("the repository menu, the toasts and the confirm", () => {
  const repos = [{ root: "/r/a", label: "a" }, { root: "/r/b", label: "b" }], hrefFor = (root) => "/?repo=" + root;
  assert.deepEqual(all(html`<${RepoMenu} here=${{ root: "/r/b" }} repos=${repos} hrefFor=${hrefFor} />`).filter((n) => n.tag === "a").map((n) => [n.props.href, n.props.class]), [["/?repo=/r/a", "opt"], ["/?repo=/r/b", "opt on"]]);
  assert.deepEqual(all(html`<${RepoMenu} here=${repos[0]} repos=${repos.slice(0, 1)} hrefFor=${hrefFor} />`), []);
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

const BL = {
  here: { root: "/r/forge", name: "forge" }, repos: [{ root: "/r/forge", label: "forge" }, { root: "/c/rcai", label: "rcai" }], up: true, stale: false, by: "agent", q: "alp",
  filters: [{ key: "all", label: "All", on: false }, { key: "agent", label: "Created by agents", on: true }], labels: [{ name: "bug", count: 2, on: true }, { name: "ui", count: 1, on: false }], total: 3, invite: "No issue matches",
  rows: [{ number: 1, ref: "#1", url: "https://github.com/o/forge/issues/1", title: "Alpha", sub: "first", labels: ["bug"], from: null, by: "agent", age: "3d", start: "Start", text: "1 alpha first bug" },
    { number: 3, ref: "#3", url: null, title: "Gamma", sub: "", labels: [], from: "From PR #9", by: "", age: "1h", start: "Resume", text: "3 gamma" }],
};
const bl = (over = {}, props = {}) => all(html`<${Backlog} data=${{ ...BL, ...over }} retry="/backlog" ...${props} />`);

test("Backlog: a row, its Start link, the chips and the repository menu are links of the app", () => {
  const list = bl(), rows = list.filter((n) => n.props.class === "row");
  assert.deepEqual(rows.map((n) => [n.key, n.props["data-text"]]), [[1, "1 alpha first bug"], [3, "3 gamma"]]);
  assert.deepEqual(list.filter((n) => n.props.class === "btn" && n.tag === "a").map((n) => [n.props.href, walk(n.kids).length, n.kids]), [["/start?repo=%2Fr%2Fforge&issue=1", 0, ["Start"]], ["/start?repo=%2Fr%2Fforge&issue=3", 0, ["Resume"]]]);
  assert.deepEqual(list.filter((n) => /^chip\b/.test(n.props.class ?? "") && n.tag === "a").map((n) => [n.props.href, n.props.class, n.props["aria-current"]]), [
    ["/backlog?repo=%2Fr%2Fforge&q=alp&label=bug", "chip", null], ["/backlog?repo=%2Fr%2Fforge&q=alp&by=agent&label=bug", "chip on", "true"],
    ["/backlog?repo=%2Fr%2Fforge&q=alp&by=agent", "chip on", "true"], ["/backlog?repo=%2Fr%2Fforge&q=alp&by=agent&label=bug&label=ui", "chip", null]]);
  assert.deepEqual(list.filter((n) => /^opt/.test(n.props.class ?? "")).map((n) => n.props.href), ["/backlog?repo=%2Fr%2Fforge", "/backlog?repo=%2Fc%2Frcai"]);
});

test("Backlog: Home stays behind it (no frame), every way out leads to Home, and the search box is defaultValue", () => {
  const list = bl();
  assert.deepEqual(list.filter((n) => "data-close" in n.props).map((n) => [n.tag, n.props.href]), Array(2).fill(["a", "/?repo=%2Fr%2Fforge"]));
  assert.equal(list.find((n) => n.props.class === "dlg wide").props.role, "dialog");
  assert.ok(!list.some((n) => n.tag === "iframe" || n.tag === "dialog"));
  const box = list.find((n) => n.tag === "input" && n.props.type === "search");
  assert.deepEqual([box.props.name, box.props.defaultValue, "value" in box.props], ["q", "alp", false]);
  assert.deepEqual(list.filter((n) => n.props.type === "hidden").map((n) => [n.props.name, n.props.value]), [["repo", "/r/forge"], ["by", "agent"], ["label", "bug"]]);
  assert.ok(!list.some((n) => n.props.checked !== undefined));
});

test("Backlog: while it loads, and when it failed, the dialog still has its way out; an empty list invites", () => {
  const loading = all(html`<${Backlog} data=${null} retry="/backlog" />`);
  assert.ok(loading.some((n) => n.kids.includes("Loading…")) && loading.filter((n) => "data-close" in n.props).length === 2);
  const failed = all(html`<${Backlog} data=${null} failed=${true} retry="/backlog?repo=x" />`);
  assert.deepEqual(failed.filter((n) => n.tag === "a" && n.props.class === "btn").map((n) => n.props.href), ["/backlog?repo=x"]);
  assert.equal(bl({ rows: [] }).find((n) => n.props.class === "invite").props.hidden, false);
  assert.equal(bl().find((n) => n.props.class === "invite").props.hidden, true);
  assert.ok(bl({ invite: null, rows: [], total: 0 }).some((n) => n.kids.includes("No open issues.")));
});

test("startLabel: the Start button names the issue that is picked", () => {
  assert.equal(startLabel("614"), "Start on #614");
  for (const none of [null, undefined, ""]) assert.equal(startLabel(none), "Start");
});

// The Start form's data (GET /api/start) from a seed.
const START_RUN = (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\n" } : {});
const startData = async (q, run = START_RUN) => {
  const f = fakeCore({}, run); seed(f);
  return JSON.parse((await createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" })({ ...rq("/api/start"), query: new URLSearchParams(q) })).body);
};
const startTree = (data, props = {}) => all(html`<${Start} data=${data} retry="/start" ...${props} />`);

test("Start: one model block for each agent kind in order, defaults by defaultChecked, and no field's state is written", async () => {
  const data = await startData("repo=/r/forge&issue=7", (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: "build-model: opus\n" } : {})), list = startTree(data);
  const fields = list.filter((n) => ["input", "textarea"].includes(n.tag) && n.props.type !== "hidden");
  assert.deepEqual([...new Set(fields.map((n) => n.props.name))], ["from", "issue", "q", "title", "brief", "also", "way", "mode", "agent", "custom", "model.claude"].sort((x, y) => fields.findIndex((n) => n.props.name === x) - fields.findIndex((n) => n.props.name === y)));
  assert.deepEqual(fields.filter((n) => n.props.defaultChecked).map((n) => n.props.name + "=" + n.props.value), ["from=issue", "issue=7", "way=full-access", "mode=ask", "agent=claude", "custom=", "model.claude=opus:opus"]);
  for (const n of fields) { assert.ok(!("checked" in n.props), n.props.name); if (n.tag === "textarea" || ["text", "checkbox"].includes(n.props.type)) assert.ok(!("value" in n.props), n.props.name); }
  assert.ok(list.some((n) => n.props.class === "seg agents"));
  const mcol = list.find((n) => n.props.class === "mcol");
  assert.deepEqual(walk(mcol.kids).filter((n) => ["mk", "mnone"].includes(n.props.class)).map((n) => [n.props.class, n.props["data-k"]]), [["mk", "claude"], ["mnone", "codex"]]);
  assert.equal(list.find((n) => n.props.id === "sf").props.action, "/start");
  assert.ok(!list.some((n) => n.tag === "iframe" || n.tag === "dialog"));
});

test("Start: the repositories to pick from, loading, a failed load, a failed search over the form, and what the server said", async () => {
  const pick = startTree({ repo: null, repos: [{ root: "/r/a", label: "a" }, { root: "/r/b", label: "b" }] });
  assert.deepEqual(pick.filter((n) => n.props.class === "opt").map((n) => n.props.href), ["/start?repo=%2Fr%2Fa", "/start?repo=%2Fr%2Fb"]);
  assert.ok(startTree(null).some((n) => n.kids.includes("Loading…")));
  assert.deepEqual(startTree(null, { failed: true, retry: "/start?repo=x" }).filter((n) => n.props.class === "btn").map((n) => n.props.href), ["/start?repo=x"]);
  const data = await startData("repo=/r/forge"), list = startTree(data, { failed: true, said: { text: "No.", bad: true } });
  assert.ok(list.some((n) => n.props.name === "issue") && list.some((n) => n.kids.includes("Try again")));
  assert.deepEqual(list.filter((n) => /\bsaid\b/.test(n.props.class ?? "")).map((n) => [n.props.class, n.kids]), [["grow said nop bad", ["No."]]]);
  assert.deepEqual([...new Set(list.filter((n) => "data-close" in n.props).map((n) => n.props.href))], ["/?repo=%2Fr%2Fforge"]);
});

test("unanswered: a POST with no JSON answer may have run; one that was too long did not", () => {
  const { toast, lost } = unanswered(413);
  assert.deepEqual([toast.title, toast.text, !!lost], ["The text is too long. Nothing ran.", "", false]);
  for (const [status, title] of [[undefined, "Could not reach web Home."], [500, "That failed."]]) assert.deepEqual([unanswered(status).lost, unanswered(status).toast.title, /^It may have run/.test(unanswered(status).toast.text)], [true, title, true]);
});

test("dropped: says which picked choice is not offered any more, and what is picked now", async () => {
  const was = await startData("repo=/r/forge"), on = { way: "sandboxed", agent: "codex", custom: "1", "model.codex": "haiku:gpt-6-luna" };
  assert.equal(dropped(on, was, was), "");
  const ways = was.ways.slice(0, 1), [claude, codex] = was.kinds, kinds = (models) => [claude, { ...codex, models }];
  assert.equal(dropped(on, was, { ...was, ways }), "Sandboxed is not offered now: Full access is picked.");
  assert.equal(dropped({ ...on, way: "full-access" }, was, { ...was, ways }), "");
  assert.equal(dropped(on, was, { ...was, kinds: [claude] }), "Codex is not offered now: Claude Code is picked.");
  const opus = codex.models[1];
  assert.equal(dropped(on, was, { ...was, kinds: kinds([opus]) }), `${codex.models[0].label} is not offered now: ${opus.label} is picked.`);
  assert.equal(dropped(on, was, { ...was, kinds: kinds([{ ...codex.models[0], value: "haiku:gpt-7" }, opus]) }), ""); // the same name, its new model in the label
  assert.equal(dropped(on, was, { ...was, kinds: kinds([]) }), `${codex.models[0].label} is not offered now: Codex starts with its own model.`);
  assert.equal(dropped({ ...on, custom: "" }, was, { ...was, kinds: kinds([opus]) }), "");
});

// What each view draws, asserted on the views themselves.
const txt = (n) => (typeof n === "string" ? n : n.kids.map(txt).join(""));
const hidden = (n) => Object.fromEntries(walk(n.kids).filter((x) => x.tag === "input" && x.props.type === "hidden").map((x) => [x.props.name, x.props.value]));
const HOME = (over = {}) => ({ here: { root: "/r" }, repos: [], picks: {}, up: true, links: [], warns: [], lanes: [], refreshing: false, codeChanged: false, ...over });

test("Allow is drawn before Deny and a confirm page has no reload tag and no script", () => {
  assert.ok(CSS.includes(".rq button[value=allow]{order:-1}")); // Enter in the reason box presses the form's first button, Deny; Allow is still drawn first
  const page = confirmPage({ text: "Archive?", action: "/archive", fields: { track: "/w/x", tab: "design", repo: "/r" }, label: "Archive", back: "/track?repo=%2Fr&path=%2Fw%2Fx" });
  assert.ok(page.includes("Archive?") && !/forge-refresh|http-equiv="refresh"|<script/.test(page));
});

test("Home's bar: Refresh posts its repository, Start work needs a multiplexer, Also: lists the other Homes; with none the sentence says so", () => {
  const on = all(html`<${Home} home=${HOME({ links: [{ name: "mini", url: "https://mini.example" }] })} />`), off = all(html`<${Home} home=${HOME({ up: false })} />`);
  assert.deepEqual(hidden(on.find((n) => n.tag === "form" && n.props.action === "/refresh")), { repo: "/r" });
  assert.deepEqual(on.filter((n) => n.props.class === "btn primary").map((n) => n.props.href), ["/start?repo=%2Fr"]);
  const also = on.find((n) => n.props.class === "also");
  assert.equal(txt(also), "Also: mini ↗");
  assert.equal(walk(also.kids)[0].props.href, "https://mini.example");
  assert.ok(!on.some((n) => /^No multiplexer answers/.test(n.kids[0])));
  assert.deepEqual([off.filter((n) => n.props.class === "btn primary").length, off.some((n) => n.props.class === "also"), off.some((n) => /^No multiplexer answers/.test(n.kids[0]))], [0, false, true]);
});

test("Lane: the empty In progress lane links to Start only with a multiplexer", () => {
  const lane = { key: "flight", title: "In progress", count: 0, rows: [], notes: [], empty: { title: "Nothing", text: "Start one" } };
  const links = (up) => all(html`<${Lane} lane=${lane} home=${HOME({ up })} />`).filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]);
  assert.deepEqual(links(true), [["+ Start work", "/start?repo=%2Fr"]]);
  assert.deepEqual(links(false), []);
});

test("Row: the title link, the card's phase and reason, and every delivery line are drawn", () => {
  const card = { tone: "you", label: "Needs you", phase: "Planning", text: "Because <it> waits.", facts: [] }, deliveries = ["Delivered <x>", "Again"];
  const cls = (list, c) => list.filter((n) => n.props.class === c).map(txt);
  const a = all(html`<${Row} row=${{ ...ROW, acts: [], card, deliveries, href: "/track?repo=%2Fr&path=%2Fw", title: "T <b>" }} repo="/r" />`);
  assert.deepEqual(a.filter((n) => n.tag === "a" && n.props.class === "t").map((n) => [n.props.href, txt(n)]), [["/track?repo=%2Fr&path=%2Fw", "T <b>"]]);
  assert.deepEqual([cls(a, "meta"), cls(a, "why"), cls(a, "note")], [["Planning"], ["Because <it> waits."], deliveries]);
  assert.deepEqual(cls(all(html`<${Row} row=${{ ...ROW, acts: [], card: null, deliveries }} />`), "note"), deliveries); // a row with no card draws them too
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

test("Backlog: the stale note, the column headers, Clear the search and Start from a brief (only with a multiplexer)", () => {
  const list = bl({ stale: true }), links = (l) => l.filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]);
  assert.ok(list.some((n) => n.props.class === "note" && txt(n) === "gh unavailable — the backlog may be stale") && !bl().some((n) => n.props.class === "note"));
  assert.deepEqual(list.find((n) => n.props.class === "bh").kids.map(txt), ["Issue", "Title", "Labels", "From", "By", "Age", ""]);
  assert.deepEqual(links(list).filter(([t]) => /^(Clear|Start from)/.test(t)), [["Clear the search", "/backlog?repo=%2Fr%2Fforge&by=agent"], ["Start from a brief", "/start?repo=%2Fr%2Fforge"]]);
  assert.deepEqual(links(bl({ up: false })).filter(([t]) => /^Start from/.test(t)), []);
});

test("Start: a draft carries its slug; the title, brief, also and Custom of the address are the fields' first state", async () => {
  const draft = await startData("repo=/r/forge&draft=web-home");
  assert.deepEqual(startTree(draft).filter((n) => n.props.type === "hidden" && n.props.name === "draft").map((n) => n.props.value), [draft.draft.slug]);
  const data = await startData("repo=/r/forge");
  const state = (params) => { const l = startTree(data, { params }); return [l.find((n) => n.props.name === "title").props.defaultValue, l.find((n) => n.props.name === "brief").props.defaultValue, l.find((n) => n.props.name === "also").props.defaultChecked, l.filter((n) => n.props.name === "custom" && n.props.defaultChecked).map((n) => n.props.value)]; };
  assert.deepEqual(state({}), ["", "", false, [""]]);
  assert.deepEqual(state({ title: "T", brief: "B\nC", also: "on", custom: "1" }), ["T", "B\nC", true, ["1"]]);
});

test("Confirm shows its text; homeAsk passes the address's auto=1 on to the first Home call", () => {
  assert.equal(txt(all(html`<${Confirm} confirm=${{ text: "Merge now?", action: "/answer", fields: {}, label: "Merge" }} back="/" />`).find((n) => n.tag === "p")), "Merge now?");
  assert.deepEqual(homeAsk({ repo: "/r", gone: "1", auto: "1" }, false), { repo: "/r", gone: "1", auto: "1" });
  assert.deepEqual(homeAsk({ repo: "/r", gone: "1" }, false), { repo: "/r", gone: "1", auto: undefined });
  assert.deepEqual(homeAsk({ repo: "/r", gone: "1", auto: "1" }, true), { repo: "/r", gone: undefined, auto: "1" });
});

test("Home: the mark of a running refresh, the hidden code warning, and the sources that failed", () => {
  const draw = (over) => all(html`<${Home} home=${HOME(over)} />`), warn = (list) => list.filter((n) => n.props.class === "warn").map((n) => [n.props.title, txt(n)]);
  const idle = draw(), busy = draw({ refreshing: true, codeChanged: true });
  assert.deepEqual([idle, busy].map((l) => [l.filter((n) => n.props.id === "loading").length, l.find((n) => "data-code-warning" in n.props).props.hidden, l.filter((n) => n.tag === "main" && "data-home" in n.props).length]), [[0, true, 1], [1, false, 1]]);
  assert.deepEqual([warn(idle), warn(draw({ warns: ["gh failed"] })), warn(draw({ warns: ["a", "b"] }))], [[], [["gh failed", "gh failed"]], [["a · b", "2 sources are stale"]]]);
});

test("Lane: the Backlog line has its count, its link and, with two repositories, their menu; Done is a closed fold", () => {
  const lane = (over, home = {}) => all(html`<${Lane} lane=${{ key: "backlog", title: "Backlog · r", count: 9, rows: [], notes: [], empty: null, more: 0, ...over }} home=${HOME(home)} />`);
  const repos = [{ root: "/r", label: "r" }, { root: "/q", label: "q" }], links = (l) => l.filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]), count = (l) => l.filter((n) => n.props.class === "n").map(txt);
  const one = lane({ more: 3 }), two = lane({ loading: true, notes: ["Loading…"] }, { repos });
  assert.deepEqual([links(one), count(one), one.filter((n) => n.props.class === "note").map(txt)], [[["Open backlog", "/backlog?repo=%2Fr"]], ["9"], ["3 more in the backlog"]]);
  assert.equal(txt(one.find((n) => n.props.class === "sec")), "Backlog · r9Open backlog");
  assert.deepEqual([links(two), count(two), two.filter((n) => n.props.class === "note").map(txt)], [[["r", "/?repo=%2Fr"], ["q", "/?repo=%2Fq"], ["Open backlog", "/backlog?repo=%2Fr"]], [], ["Loading…"]]);
  const done = lane({ key: "done", title: "Done this week" });
  assert.deepEqual([done[0].tag, done[0].props.class, "open" in done[0].props, done[1].tag], ["details", "done", false, "summary"]);
});

test("Row: a card's facts with their tone and progress; a line has its ref or its picture, and the link out its label", () => {
  const facts = [{ text: "1 checks failed", tone: "stop" }, { text: "2 of 4 tasks", progress: { done: 2, total: 4 } }];
  const card = all(html`<${Row} row=${{ ...ROW, acts: [], card: { ...ROW.card, facts } }} />`);
  assert.deepEqual(card.filter((n) => /^fact\b/.test(n.props.class ?? "")).map((n) => [n.props.class, txt(n)]), [["fact t-stop", "1 checks failed"], ["fact", "2 of 4 tasks"]]);
  assert.deepEqual(card.filter((n) => n.tag === "i").map((n) => n.props.class), ["d", "d", "n", null]);
  const line = (over) => all(html`<${Row} row=${{ ...ROW, acts: [], card: null, ref: "#7", meta: "3d", ...over }} />`), svg = (l) => l.filter((n) => n.tag === "svg").map((n) => n.props.class);
  const dense = line({ dense: true, url: "https://github.com/o/r/issues/7" }), plain = ["working", "blocked", "done", null].map((tone) => line({ tone }));
  assert.deepEqual([dense[0].props.class, txt(dense[0]), dense.filter((n) => n.tag === "a").map((n) => [n.props.href, n.props["aria-label"], n.props.target, n.props.rel])], ["row dense", "#7X3d", [["https://github.com/o/r/issues/7", "Open on GitHub", "_blank", "noreferrer"]]]);
  assert.deepEqual(plain.map((l) => [l[0].props.class, txt(l[0]), svg(l)]), ["i spin tone-working", "i tone-blocked", "i tone-done", "i tone-idle"].map((c) => ["row", "X3d", [c]]));
});

test("Row: a problem card's parts are lines, then one row for each handoff label", () => {
  const card = { tone: "you", label: "Needs you", title: "Make it live · x (PR #1)", text: null, facts: [], parts: [{ label: null, html: "<p>Merged.</p>" }, { label: "Steps", html: "<p>restart</p>" }] };
  const draw = (card) => all(html`<${Row} row=${{ ...ROW, acts: [], card }} />`), byClass = (l, c) => l.filter((n) => n.props.class === c);
  const list = draw(card), hand = byClass(list, "rkv hand");
  assert.equal(hand.length, 1);
  assert.deepEqual(walk(hand[0].kids).filter((n) => n.tag === "dt").map(txt), ["Steps"]);
  assert.equal(byClass(list, "why q").length, 1);
  assert.equal(byClass(draw({ ...card, parts: undefined }), "rkv hand").length, 0);
});

test("Ask: the caption line, the hints of a choice, and the answers of one Reply question", () => {
  const choices = [{ label: "A", hint: "why <a>", rec: true, disabled: false }, { label: "B", hint: "", rec: false, disabled: false }];
  const rq = (over) => all(html`<${Ask} ask=${{ requests: [REQ({ tool: "Bash", note: "once", ...over })] }} repo="/r" />`), one = rq({ questions: [{ html: "x", multi: false, choices }] });
  assert.equal(txt(one.find((n) => n.props.class === "cap")), "Question Bash once");
  assert.deepEqual(one.filter((n) => n.tag === "button").map((n) => [n.props.value, n.props.class, n.props.title]), [["A", "rec", "why <a>"], ["B", "outline", null]]);
  assert.deepEqual(one.filter((n) => n.props.class === "hints").map(txt), ["A: why <a>"]);
  assert.deepEqual(rq({ questions: [{ html: "x", multi: true, choices }] }).filter((n) => n.tag === "small").map(txt), ["why <a>"]);
  const reply = all(html`<${Ask} ask=${{ reply: { card: "c", expectAsk: "a1", questions: [{ text: "Which?", options: ["A", "B"] }] } }} repo="/r" />`);
  assert.deepEqual(reply.filter((n) => n.tag === "button").map((n) => [n.props.name, n.props.value, txt(n)]), [["text", "Which? A", "A"], ["text", "Which? B", "B"], [undefined, undefined, "Send"]]);
});

test("Start: both questions with a hint for each choice, the sentence for a Sandboxed run, and a list that is empty or did not load", async () => {
  const data = await startData("repo=/r/forge"), list = startTree(data), has = (l, text) => l.some((n) => n.props.class === "note" && txt(n) === text);
  assert.deepEqual(list.filter((n) => n.tag === "h2").map(txt), [data.where, data.modeQ, "Run with", "Model"]);
  assert.deepEqual(list.filter((n) => n.props.class === "seg-hint" && txt(n)).map((n) => [n.props["data-for"], txt(n)]), [...data.ways, ...data.modes].map(([k, , text]) => [k, text]));
  assert.deepEqual([list.filter((n) => n.props.class === "msand").map(txt), startTree(await startData("repo=/r/forge&draft=web-home")).filter((n) => n.props.class === "mdraft").map(txt)], [[data.sandNote], ["A Sandboxed run from a draft uses the engine's model."]]);
  assert.ok(has(startTree({ ...data, issues: [] }), "no open issues") && has(startTree({ ...data, issues: null }), "gh unavailable — the backlog may be stale"));
});

// The Track page's data (GET /api/track) from a seed: /w/feat-x with a design, a plan, pull request #12 that closes #7, and what over adds.
const PLACE = { repo: "/r/forge", track: "/w/feat-x" };
const trackData = async (q = {}, { run = null, requests = [], relays = [], change = () => {}, log = "a1b2c3d\t2 hours ago\tAdd it\nb2\t3 hours ago\tFirst\n" } = {}) => {
  const texts = { "/w/feat-x/d.md": "# The design\n\n**bold**", "/w/feat-x/p.md": "# Plan\n\n## Task 1\n**First thing**\n\n## Task 2\n**Second thing**\n" };
  const f = fakeCore({ readText: async (p) => { if (p in texts) return texts[p]; throw new Error("no file " + p); }, relays: () => relays, up: () => true, agents: () => [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] }, (cmd, args) =>
    cmd === "git" ? (args.includes("--show-current") ? {} : { code: 0, stdout: log })
      : args[0] === "pr" ? { code: 0, stdout: '{"body":"About **it**"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  seed(f);
  const d = f.core.repos[0].data, files = f.store.get("forge.muster.").files;
  d.docs["/w/feat-x"] = { design: "d.md", plan: "p.md", designText: "" };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  if (run) files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", ...run });
  files.requests.push(...requests);
  change(d);
  const r = await createApp({ core: f.core, A: f.A, auto: false, script: "/x" })({ ...rq("/api/track"), query: new URLSearchParams({ repo: "/r/forge", path: "/w/feat-x", ...q }) });
  assert.equal(r.status, 200);
  return JSON.parse(r.body);
};
const trackTree = (data, props = {}) => all(html`<${Track} data=${data} back="/done?group=status" retry="/again" ...${props} />`);
const byClass = (list, c) => list.filter((n) => n.props.class === c);
const one = (list, tag, c) => { const found = list.filter((n) => n.tag === tag && n.props.class === c); assert.equal(found.length, 1, tag + "." + c); return found[0]; };
const under = (n) => walk(n.kids);
const at = (tab) => `${TRACK_PATH}?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=${tab}`;

test("Track: the bar, the tabs as links, and the design in the pane", async () => {
  const list = trackTree(await trackData()), bar = one(list, "header", "bar"), main = one(list, "main", "track");
  assert.deepEqual(under(bar).filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]), [["← Home", "/done?group=status"]]);
  assert.deepEqual([under(bar).find((n) => n.tag === "h1"), one(under(bar), "span", "sub")].map(txt), ["Feature x", "forge · feat/x"]);
  assert.deepEqual(hidden(under(bar).find((n) => n.props.action === "/refresh")), { ...PLACE, tab: "design" });
  assert.deepEqual(main.kids[0].kids.map((n) => n.props.class), ["twork", "rail"]);
  const [work, rail] = main.kids[0].kids;
  assert.equal(rail.tag, "aside");
  assert.deepEqual(work.kids.map((n) => [n.tag, n.props.class]), [["nav", "tabs"], ["div", "tpane"]]);
  assert.deepEqual(work.kids[0].kids.map((n) => [n.tag, txt(n), n.props.href, n.props.class]), [["a", "Design", at("design"), "on"], ["a", "Plan 1/2", at("plan"), null], ["a", "PR #12 (draft)", at("pr"), null], ["a", "Issues (1)", at("issues"), null]]);
  assert.match(one(under(work.kids[1]), "div", "doc").props.dangerouslySetInnerHTML.__html, /<h1>The design<\/h1>/);
  assert.deepEqual(under(work.kids[1]).filter((n) => n.tag === "a").map((n) => [txt(n), n.props.href]), [["Edit", at("design") + "&edit=1"]]);
});

test("Track: the plan's tasks, the pull request and the issues with their links out", async () => {
  const pane = async (tab) => under(one(trackTree(await trackData({ tab })), "div", "tpane")), rows = (l) => byClass(l, "row dense").map((n) => [txt(byClass(under(n), "ref")[0]), txt(byClass(under(n), "t")[0]), txt(byClass(under(n), "meta")[0]), under(n).find((x) => x.tag === "a")?.props.href ?? null]);
  const [plan, pr, issues] = [await pane("plan"), await pane("pr"), await pane("issues")];
  assert.deepEqual(rows(plan), [["✓ T1", "First thing", "", null], ["○ T2", "Second thing", "", null]]);
  assert.equal(byClass(plan, "doc").length, 1);
  assert.deepEqual(rows(pr), [["#12", "Feature x", "open", "https://github.com/o/forge/pull/12"]]);
  assert.match(byClass(pr, "doc")[0].props.dangerouslySetInnerHTML.__html, /<strong>it<\/strong>/);
  assert.deepEqual(rows(issues), [["#7", "Seven", "open", "https://github.com/o/forge/issues/7"]]);
  assert.equal(byClass(issues, "doc").length, 0);
});

test("Track: the rail has the state, the plan, the pull request, the agents and the commit log", async () => {
  const data = await trackData({ tab: "plan" }), rail = one(trackTree(data), "aside", "rail"), state = one(under(rail), "section", "rstate"), s = data.rail.state;
  assert.deepEqual([txt(byClass(under(state), "rtone t-" + s.tone)[0]), txt(under(state).find((n) => n.tag === "h2")), txt(under(state).find((n) => n.tag === "p"))], [s.label, s.headline, s.text]);
  const sections = Object.fromEntries(rail.kids.filter((n) => n.tag === "section" && n !== state).map((n) => [txt(n.kids[0]), n]));
  assert.deepEqual(Object.keys(sections), ["Plan", "Pull request", "Agents", "Latest commit"]);
  assert.deepEqual(one(under(sections.Plan), "div", "rsegs").kids.map((n) => n.props.class), ["d", "n"]);
  assert.ok(txt(sections.Plan).endsWith("2. Second thing"));
  assert.deepEqual(one(under(sections["Pull request"]), "dl", "rkv").kids.map(txt).slice(0, 1), ["#12"]);
  assert.match(txt(sections.Agents), /t3 idle$/);
  assert.match(txt(sections["Latest commit"]), /Add it2 hours ago, a1b2c3dAll 2 commitsb2First3 hours ago$/);
  const checks = (c) => { const r = one(trackTree({ ...data, rail: { ...data.rail, state: { ...s, pr: { ...s.pr, ahead: 3, review: "Approved", checks: c } } } }), "aside", "rail"); return under(r).filter((n) => ["dt", "dd"].includes(n.tag)).map(txt); };
  assert.deepEqual(checks({ passed: 2, failed: 1, running: 0 }), ["#12", "Draft, 3 commits ahead of main", "Checks", "2 passed, 1 failed", "Review", "Approved"]);
  assert.deepEqual(checks({ passed: 0, failed: 0, running: 0 }), ["#12", "Draft, 3 commits ahead of main", "Review", "Approved"]);
  const none = trackTree(await trackData({}, { log: "", change: (d) => { d.prs = []; d.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; } }));
  assert.equal(byClass(none, "rnone").length, 3); // no plan, no pull request, no commit
});

test("Track: every form of the rail posts its place, each part of it once", async () => {
  const MERGE = { id: "rq9", kind: "build", backend: "files", run_card: "c9", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" };
  const RUN = { card: "f1", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", worktree: "/w/feat-x" };
  for (const [opts, actions] of [[{ run: {}, requests: [MERGE] }, ["/answer", "/answer"]], [{ run: RUN }, ["/reply"]], [{ run: { ...RUN, reply: false, runState: "asking", approve: { text: "Bash: ls", id: "s1" } } }, ["/approve"]], [{}, []]]) {
    const data = await trackData({ tab: "plan" }, opts), forms = under(one(trackTree(data), "aside", "rail")).filter((n) => n.tag === "form");
    assert.deepEqual(forms.map((n) => n.props.action), [...actions, ...data.rail.acts.filter((a) => !a.href && !a.done).map((a) => a.post ?? "/focus")]);
    assert.ok(forms.length);
    for (const f of forms) for (const [k, v] of Object.entries({ ...PLACE, tab: "plan" })) assert.deepEqual(under(f).filter((n) => n.props.name === k).map((n) => n.props.value), [v], f.props.action + " " + k);
  }
});

test("Track: an empty tab says what it waits for, with the row's step and no Pause; a file that cannot be read says so", async () => {
  const data = await trackData({}, { change: (d) => { d.prs = []; d.docs["/w/feat-x"] = { design: null, plan: null, designText: "" }; } });
  assert.equal(data.pane.invite.step, true);
  const draw = (over) => one(under(one(trackTree({ ...data, ...over }), "div", "tpane")), "div", "invite"), posts = (n) => under(n).filter((x) => x.tag === "form").map((x) => x.props.action);
  assert.deepEqual([txt(draw().kids[0]), txt(draw().kids[1])], [data.pane.invite.title, data.pane.invite.text]);
  assert.ok(posts(draw()).length && !posts(draw()).includes("/pause") && data.rail.acts.some((a) => a.post === "/pause"));
  assert.deepEqual(posts(draw({ pane: { ...data.pane, invite: { ...data.pane.invite, step: false } } })), []);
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
  assert.deepEqual([byClass(chat, "tpane").length, byClass(off, "tpane").length], [0, 1]); // the chat is its own pane
  const data = await trackData({ edit: "1" });
  assert.ok(data.pane.edit);
  assert.equal(byClass(trackTree(data), "doc").length, 0);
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

test("Track: while it loads and when it failed there is still a way Home and a main.track", () => {
  const loading = trackTree(null), failed = trackTree(null, { failed: true });
  for (const l of [loading, failed]) { one(l, "main", "track"); assert.ok(l.some((n) => n.tag === "a" && n.props.href === "/done?group=status")); }
  assert.ok(loading.some((n) => n.kids.includes("Loading…")));
  assert.deepEqual(failed.filter((n) => n.tag === "a" && txt(n) === "Try again").map((n) => n.props.href), ["/again"]);
});

test("the app's root takes no box, so a Track page's bar and main are the two rows of the body's grid", () => assert.ok(CSS.includes("#app,#page{display:contents}")));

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
  const tree = all(html`<${Doc} edit=${DOCED} place=${DPLACE} />`), form = one(tree, "form", "docedit");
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

test("takeable: which files become pictures of a message, and why another does not", () => {
  const f = (name, type = "image/png", size = 1) => ({ name, type, size }), [a, b, c, d, e] = "abcde".split("").map((n) => f(n + ".png"));
  assert.equal(MAX_PICTURE, KEPT); // the page's copy of the server's limit
  assert.deepEqual(takeable([a, f("b.jpg", "image/jpeg"), f("c.gif", "image/gif"), f("d.webp", "image/webp", MAX_PICTURE)], 0).refused, []);
  const four = "At most 4 pictures in one message.";
  assert.deepEqual(takeable([a, b, c, d, e], 0), { take: [a, b, c, d], refused: [four] });
  assert.deepEqual(takeable([a, b], 3), { take: [a], refused: [four] });
  assert.deepEqual(takeable([a, b], 6), { take: [], refused: [four] });
  assert.deepEqual(takeable([f("x.pdf", "application/pdf"), f("y.png", "image/png", MAX_PICTURE + 1), a], 3), { take: [a], refused: ["Not a PNG, JPEG, GIF or WebP picture: x.pdf", "A picture is at most 7 MiB: y.png"] });
});

test("sendable: a text or a picture, and no picture that is on its way or failed", () => {
  const t = (state) => ({ state });
  assert.deepEqual(sendable("x", []), { ok: true });
  assert.deepEqual(sendable(" ", [t("ok")]), { ok: true });
  assert.deepEqual(sendable("x", [t("ok"), t("up")]), { ok: false, why: "A picture is still uploading." });
  assert.deepEqual(sendable("x", [t("bad")]), { ok: false, why: "Remove the picture that failed." });
  assert.deepEqual(sendable(" \n", []), { ok: false });
  assert.deepEqual(sendable("x", [1, 2, 3, 4, 5].map(() => t("ok"))), { ok: false, why: "At most 4 pictures in one message." });
  assert.deepEqual(sendable("x", [1, 2, 3, 4].map(() => t("ok"))), { ok: true });
});
