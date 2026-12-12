# Root cause: jasonrr/forge#448

Status: the human read this root cause and chose to fix it. A debugger that was shut in wrote it and the script below. The fix removes the cause, makes the script stop showing the failure, and adds a test that fails without the fix.

## Root cause

The script does not show real drawing or real keyboard focus. Herdr cannot run inside the walls, so `repro.sh` runs the real `main.js` on stand-ins for Herdr's own modules.

# Root cause: native Home's Answer block

**The cause:** the open block remembers a row, not the request that the person opened. Everything in `this.ask` is set when the person taps Answer (`toggleAsk`), and nothing checks it again when the requests change.

Five of the six items are real. One (#130 edge 3) is not a bug in this code. Line numbers are for commit `2509045`. All paths are in `herdr/mods/forge/`.

| Item | Result |
|---|---|
| #448 block opens by itself | Real. It has a second way in that the issue does not name. |
| #130 edge 1, no note field | Real |
| #130 edge 2, line under another row | Real. The same slow answer also takes the keyboard. |
| #130 edge 3, picks by position | **Not a bug.** Picks are already kept by request id, then question. |
| #130 edge 4, `feat/` | Real |

## Two things to know before the fix

1. **Closing the block only when the row leaves does not fully fix #448.** In the second way in, the row stays in the lists with no request for a while. Then a new request opens by itself. Close the block also when its row has no request left.
2. **The brief's rule for `said` hides the result of most answers.** An answered request leaves the next status. If its line is drawn only at that request, the line goes too. This includes a failed merge. The comment at `main.js:297-298` sa

(Cut here: the debugger wrote more, which no one was shown.)

## How to see the failure

Run from the repository root:

~~~~sh
#!/bin/sh
# Run from the worktree root. Exits 1 while any fault is there, 0 when none is, 2 when the script itself could not run.
# It drives the real main.js, model.js and ui.js. Only Herdr's own modules (gpui-kit, gpui-base, herdr) are stand-ins.
[ -f herdr/mods/forge/main.js ] || { echo "run this from the worktree root"; exit 2; }
# The JavaScript is the rest of this file (a here-document needs a temp file, which the walls refuse).
exec node --input-type=module -e "$(sed '1,/^#--JS--$/d' "$0")"
#--JS--
import { registerHooks } from "node:module";
import { pathToFileURL } from "node:url";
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
export const InputState = { new: (o) => { const s = { ...o, v: "", ons: {}, released: false, on(e, f) { s.ons[e] = f; }, value: () => s.v, set_value(v) { s.v = v; }, release() { s.released = true; }, focus() {} }; return s; } };
export const Input = { new: (state) => mk({ state }) };
export const TextareaState = InputState, EditorState = InputState, Textarea = Input, Editor = Input, Popover = { new: () => mk() };
const list = () => [];
export const spaces = list, panes = list, agents = list, knownAgents = list;
export const focused = () => null, theme = () => ({}), settings = () => ({ font_family: "m" }), props = () => ({ view: "home" });
export const exec = (...a) => globalThis.EXEC(...a);
export const run = () => {}, home = () => "/h", appHome = () => "/h", openOverlay = run, closeOverlay = run, setShared = run, setBadge = run, shared = () => ({});
export const readTextFile = async () => "", writeTextFile = run, watchFolder = run;
`;
registerHooks({
  resolve: (s, c, n) => (["gpui-kit", "gpui-base", "herdr"].includes(s) ? { url: "stub:herdr", format: "module", shortCircuit: true } : n(s, c)),
  load: (u, c, n) => (u === "stub:herdr" ? { format: "module", source: STUB, shortCircuit: true } : n(u, c)),
});
const at = (f) => import(pathToFileURL(`${process.cwd()}/herdr/mods/forge/${f}`));
let Forge, M;
try { Forge = (await at("main.js")).default; M = await at("model.js"); } catch (e) { console.error("the script could not load main.js:", e); process.exit(2); }

const RUN = (card) => ({ card, branch: `fix/${card}`, repo: "o/forge", worktree: null, state: "waiting", text: "waits", title: `Run ${card}`, updated_at: 1 });
const ASK = (id, card, n = 1) => ({ id, kind: "question", run_card: card, questions: Array.from({ length: n }, (_, i) => ({ text: `${id} text ${i}` })), choices: Array.from({ length: n }, () => ["A", "B"]) });
const cx = { notify() {}, stop_propagation() {}, spawn: (f) => f(cx) };
function home(status) { // a Home view over one machine's engine status, through the real runs, homeGroups and homeRow
  const h = Object.create(Forge.prototype), box = { status };
  h.initAsk(); Object.assign(h, { cur: null, order: [], doneOpen: false, scroll: { scroll_to_item() {} }, w: 0, root: null, on: null, focused: 0 });
  h.keys = { focus() { h.focused++; } };
  h.core = { loaded: true, repos: [], force: false, loadMuster: async () => {}, knownRepos: () => [], homeLanes: () => {
    const st = M.runs({ api: 3, blocked: [], ...box.status }, "files"); if (!st.ok) throw new Error(st.error);
    const g = M.homeGroups({ repos: [], now: 1e12, muster: { "": st }, merged: [], assigned: [], paused: [] });
    return { errs: [], musterErrs: [], lanes: g.map((l) => ({ key: l.key, title: l.title, count: l.items.length, rows: l.items.map((it) => ({ ...M.homeRow(l.key, it, 1e12), on: null, run: it.run ?? null, item: it })) })) }; } };
  h.hereRepo = () => null; h.syncBadge = () => {};
  const walk = (e, out) => { if (e == null) return out; if (typeof e === "string") out.push(e); else if (Object.hasOwn(e, "state")) out.push(`[field ${e.state.placeholder}]`); else if (e.kids) e.kids.forEach((k) => walk(k, out)); return out; };
  const draw = () => walk(h.renderHome(cx), []);
  return { h, box, draw, open: (card) => { const r = h.order.find((r) => r.run?.card === card); r.act.go(cx); return r; }, q: (id) => h.order.flatMap((r) => r.requests ?? []).find((q) => q.id === id) };
}
let bad = 0;
const check = (name, ok, saw) => { console.log(`${ok ? "ok   " : "FAULT"}  ${name}${ok ? "" : `\n         saw: ${saw}`}`); if (!ok) bad++; };
const has = (d, s) => d.some((x) => x.includes(s));
const FIELD = "[field or type an answer]";
const SAID = "OLD ANSWER LINE";
const answered = async (v, id) => { globalThis.EXEC = async () => ({ code: 0, stdout: SAID, stderr: "" }); await v.h.sendAnswer(v.q(id), null, { picks: ["A"] }, cx); };

try {
// Control: the stand-ins draw a block, its field and its result line when the person opens it.
{ const v = home({ runs: [RUN("t_1")], requests: [ASK("q1", "t_1")] }); v.draw(); v.open("t_1"); const d = v.draw();
  if (!has(d, "q1 text") || !d.includes(FIELD)) { console.error("control failed: the block was not drawn", d); process.exit(2); } }

// #448: answer q1, the row leaves, the same run comes back with q2. Nobody opened q2.
{ const v = home({ runs: [RUN("t_1")], requests: [ASK("q1", "t_1")] }); v.draw(); v.open("t_1"); v.draw(); await answered(v, "q1");
  v.box.status = { runs: [], requests: [] }; v.draw();
  check("#448 the row left the lists: the block is closed and the card forgotten", v.h.ask.open === null && v.h.ask.card === null, `open=${v.h.ask.open} card=${v.h.ask.card}`);
  v.box.status = { runs: [RUN("t_1")], requests: [ASK("q2", "t_1")] }; const d = v.draw();
  check("#448 a later request of the same run does not open by itself", !has(d, "q2 text"), `q2 drawn; old line ${has(d, SAID)}; note field ${d.includes(FIELD)}`); }

// #448, second way in: the row never leaves, it only has no request for a while.
{ const v = home({ runs: [RUN("t_1")], requests: [ASK("q1", "t_1")] }); v.draw(); v.open("t_1"); v.draw(); await answered(v, "q1");
  v.box.status = { runs: [{ ...RUN("t_1"), state: "working" }], requests: [] }; v.draw();
  const there = v.h.order.some((r) => r.run?.card === "t_1");
  v.box.status = { runs: [RUN("t_1")], requests: [ASK("q2", "t_1")] }; const d = v.draw();
  check(`#448 the same when the row stays (row was in the lists: ${there})`, !has(d, "q2 text"), `q2 drawn; old line ${has(d, SAID)}; note field ${d.includes(FIELD)}`); }

// #130 edge 1: q2 arrives while the block is open with q1.
{ const v = home({ runs: [RUN("t_1")], requests: [ASK("q1", "t_1")] }); v.draw(); v.open("t_1"); v.draw();
  v.box.status.requests.push(ASK("q2", "t_1")); const d = v.draw(), n = d.filter((x) => x === FIELD).length;
  check("#130.1 each open request has a note field", has(d, "q2 text") && n === 2, `2 requests drawn, ${n} field(s)`); }

// #130 edge 2: a slow answer on t_1 ends after the person opened t_2.
{ const v = home({ runs: [RUN("t_1"), RUN("t_2")], requests: [ASK("q1", "t_1"), ASK("q2", "t_2")] }); v.draw(); v.open("t_1"); v.draw();
  let done; globalThis.EXEC = () => new Promise((r) => { done = r; });
  const slow = v.h.sendAnswer(v.q("q1"), null, { picks: ["A"] }, cx);
  v.open("t_2"); v.draw(); v.h.ask.typing = true; // the person types in q2's field
  v.box.status = { runs: [RUN("t_2")], requests: [ASK("q2", "t_2")] };
  done({ code: 0, stdout: SAID, stderr: "" }); await slow; const d = v.draw();
  check("#130.2 the line of q1 is not drawn under q2's row", !(has(d, "q2 text") && has(d, SAID)), "q1's line under q2");
  check("#130.2 beside it: q1's end leaves the keyboard with q2's field", v.h.ask.typing && v.h.focused === 0, `typing=${v.h.ask.typing}, Home took the focus ${v.h.focused} time(s)`); }

// #130 edge 3: picks of one request must not show in another.
{ const v = home({ runs: [RUN("t_1")], requests: [ASK("q1", "t_1", 2), ASK("q2", "t_1", 2)] }); v.draw(); v.open("t_1");
  const tree = v.h.requestBlock(v.q("q1"), null), find = (e, id) => (e?.name === id ? e : (e?.kids ?? []).reduce((a, k) => a ?? (typeof k === "object" ? find(k, id) : undefined), undefined));
  find(tree, "rq-q1-1-1").click({}, cx);
  const p = v.h.ask.picks;
  check("#130.3 a pick is kept by request id, then question", p.q1?.[1] === "B" && p.q1?.[0] === undefined && p.q2 === undefined, JSON.stringify(p)); }

// #130 edge 4
for (const slug of ["---", "日本語"]) { const b = M.draftBranch(null, slug); check(`#130.4 draftBranch(null, "${slug}") names a branch`, b === "feat/work", `"${b}"; branchFor gives "${M.branchFor(null, slug)}"`); }
} catch (e) { console.error("the script itself failed:", e); process.exit(2); }
console.log(bad ? `${bad} fault(s)` : "no fault");
process.exit(bad ? 1 : 0);
~~~~

## A note from the human

Fix it. Show the line at its request. When that request is gone, show it under the row of the same run, until you open another block or press Escape.

## Deviations

- T1 commit 4fd99a1 — deviation: none — not fixed: none
- T2 commit 69c76da — deviation: none — not fixed: p3 notes in the pull request comment "Task 2: notes from the review, not fixed"
- T3 commit 496d87d — deviation: none — not fixed: none
- T4 commit 99acb8f — deviation: 1 fix round after a failed check or a review finding — not fixed: p3 notes in the pull request comment "Task 4: notes from the review, not fixed"
