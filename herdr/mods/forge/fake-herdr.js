// Runs the real main.js in a test with no Herdr: only Herdr's own modules (gpui-kit, gpui-base, herdr) are stand-ins.
// It shows what Home draws, in order, as strings. It does not show real drawing or real keyboard focus.
// A render may not make, change or release a field (it is not known if Herdr allows that): the stand-in field throws while drawing() runs.
// From the script in docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import { registerHooks } from "node:module";

// What the stand-ins answer. shared: what every view shares (shared(), setShared()); a test empties it to forget earlier taps. exec: each command Home runs. run: each Herdr action. spaces: Herdr's spaces. terminals: what terminals() gives. terminal: the terminal that has the keyboard, or null. drawing: a render runs now.
export const herdr = globalThis.FAKE_HERDR = { exec: async () => ({ code: 0, stdout: "", stderr: "" }), terminal: null, drawing: false, shared: {}, run: () => {}, spaces: [], terminals: [] };
const STUB = `
export const mk = (extra = {}) => { const o = { kids: [], ...extra }; const p = new Proxy(o, { get(t, k) {
  if (k in t || typeof k === "symbol" || k === "then") return t[k];
  if (k === "child") return (c) => { t.kids.push(c); return p; };
  if (k === "children") return (c) => { t.kids.push(...c); return p; };
  if (k === "when") return (c, f) => { if (c) f(p); return p; };
  if (k === "on_click") return (f) => { t.click = f; return p; };
  if (k === "id") return (v) => { t.name = v; return p; };
  return () => p; } }); return p; };
export class View {}
export const div = () => mk(), svg = () => mk(), v_flex = () => mk(), h_flex = () => mk();
export const ScrollHandle = { new: () => ({ scroll_to_item() {} }) };
export const TextView = { markdown: (id, text) => mk({ kids: [text] }) };
const still = () => { if (globalThis.FAKE_HERDR.drawing) throw new Error("a render made, changed or released a field"); };
export const InputState = { new: (o) => { still(); const s = { ...o, v: "", ons: {}, released: false, on(e, f) { still(); s.ons[e] = f; }, value: () => s.v, set_value(v) { still(); s.v = v; }, release() { still(); s.released = true; }, focus() {} }; return s; } };
export const Input = { new: (state) => mk({ state }) };
export const TextareaState = InputState, EditorState = InputState, Textarea = Input, Editor = Input, Popover = { new: () => mk() };
const list = () => [];
export const terminals = () => globalThis.FAKE_HERDR.terminals;
export const spaces = () => globalThis.FAKE_HERDR.spaces, panes = list, agents = list, knownAgents = list;
export const focused = () => ({ terminal: globalThis.FAKE_HERDR.terminal }), theme = () => ({}), settings = () => ({ font_family: "m" }), props = () => ({ view: "home" });
export const exec = (...a) => globalThis.FAKE_HERDR.exec(...a);
export const run = (...a) => globalThis.FAKE_HERDR.run(...a), home = () => "/h", appHome = () => "/h", openOverlay = () => {}, closeOverlay = openOverlay, setBadge = openOverlay;
export const shared = (key) => globalThis.FAKE_HERDR.shared[key], setShared = (key, value) => { globalThis.FAKE_HERDR.shared[key] = value; };
export const readTextFile = async () => "", writeTextFile = openOverlay, watchFolder = openOverlay;
`;
registerHooks({
  resolve: (s, c, n) => (["gpui-kit", "gpui-base", "herdr"].includes(s) ? { url: "stub:herdr", format: "module", shortCircuit: true } : n(s, c)),
  load: (u, c, n) => (u === "stub:herdr" ? { format: "module", source: STUB, shortCircuit: true } : n(u, c)),
});
const { default: Forge } = await import("./main.js"), M = await import("./model.js"); // after the hooks: a static import would load first
const { createLoader } = await import("./load.js");

const sleep = (ms) => new Promise((r) => (globalThis.FAKE_HERDR.sleeps ??= []).push({ ms, go: r })); // a test decides when a wait ends
export const cx = { notify() {}, stop_propagation() {}, sleep, spawn: (f) => f(cx) };
// One tap as Herdr makes it: the cx of a handler works only until the handler returns, and only spawn gives one that lives across an await. The plain cx above
// never ends, so a handler that uses its own cx after an await fails only through this.
export const tap = (handler) => {
  let live = true; const here = () => { if (!live) throw new Error("stale cx: used after its handler returned"); };
  try { return handler({ notify: here, stop_propagation: here, sleep, spawn: (f) => { here(); return f(cx); } }); } finally { live = false; }
};
export const FIELD = "[field or type an answer]", REPLY = "[field message to the agent]";
export const runRow = (card, over = {}) => ({ card, branch: `fix/${card}`, repo: "o/forge", worktree: null, state: "waiting", text: "waits", title: `Run ${card}`, updated_at: 1, ...over });
export const question = (id, card, n = 1) => ({ id, kind: "question", run_card: card, questions: Array.from({ length: n }, (_, i) => ({ text: `${id} text ${i}` })), choices: Array.from({ length: n }, () => ["A", "B"]) });
// A command that ends when the test says so: `const end = slowExec(); const p = v.h.sendAnswer(…); end("printed"); await p;`
export const slowExec = () => { let done; herdr.exec = () => new Promise((r) => { done = r; }); return (stdout, code = 0) => done({ code, stdout, stderr: "" }); };
// The text of the newest toast on a view, or null.
export const lastToast = (h) => h.toasts?.at(-1)?.text ?? null;
// Runs one render of a view: every test that calls a render method calls it through this.
export const drawing = (render) => { herdr.drawing = true; try { return render(); } finally { herdr.drawing = false; } };
// Every string and field in an element, top to bottom.
export const walk = (e, out = []) => { if (e == null) return out; if (typeof e === "string") out.push(e); else if (Object.hasOwn(e, "state")) out.push(`[field ${e.state.placeholder}]`); else if (e.kids) e.kids.forEach((k) => walk(k, out)); return out; };
// The element whose id is `name`.
export const find = (e, name) => (e?.name === name ? e : (e?.kids ?? []).reduce((a, k) => a ?? (typeof k === "object" ? find(k, name) : undefined), undefined));
// The loader core's real engine actions (answer, reply, archive) over herdr.exec. status(): what the engine says now, as muster status --json gives it.
export function actions(status) {
  const L = createLoader({ exec: (...a) => herdr.exec(...a), cache: { get: () => undefined, set() {} } });
  return Object.assign(L, { loadMuster: async () => true, musterOf: () => { const st = M.runs({ api: 3, blocked: [], ...status() }, "files"); if (!st.ok) throw new Error(st.error); return st; } });
}
// A view with the block state and a keyboard handle that counts (h.focused: how often the view took the keyboard).
export function view(over = {}) {
  const h = Object.create(Forge.prototype);
  h.initAsk(); Object.assign(h, { cur: null, order: [], doneOpen: false, scroll: { scroll_to_item() {} }, w: 0, root: null, on: null, focused: 0, keys: { focus() { h.focused++; } }, ...over });
  return h;
}
// A Home view over one machine's engine status, through the real runs, homeGroups and homeRow. Set v.box.status to change what the engine says.
export function home(status) {
  const box = { status }, h = view();
  h.core = Object.assign(actions(() => box.status), { loaded: true, repos: [], force: false, knownRepos: () => [], homeLanes: () => {
    const st = M.runs({ api: 3, blocked: [], ...box.status }, "files"); if (!st.ok) throw new Error(st.error);
    const g = M.homeGroups({ repos: [], now: 1e12, muster: { "": st }, merged: [], assigned: [], paused: [] });
    return { errs: [], musterErrs: [], lanes: g.map((l) => ({ key: l.key, title: l.title, count: l.items.length, rows: l.items.map((it) => ({ ...M.homeRow(l.key, it, 1e12), on: null, run: it.run ?? null, item: it })) })) }; } });
  h.hereRepo = () => null; h.syncBadge = () => {};
  const draw = () => walk(drawing(() => h.renderHome(cx))), row = (card) => h.order.find((r) => r.run?.card === card);
  return { h, box, draw, row, open: (card) => row(card).act.go(cx), q: (id) => h.order.flatMap((r) => r.requests ?? []).find((q) => q.id === id) };
}
