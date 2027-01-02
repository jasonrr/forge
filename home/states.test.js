// Home's UI state map (states.js), walked with Home's own code. A known difference is a `todo`: it shows in the output and fails no run.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { archivable, runs, tracks, statusOf, toneOf, toastOf, trackState } from "./model.js";
import { TONES } from "./design.js";
import { tapsOf, held as isHeld, typedOf, nameOf as formName, sentOf, savedMap } from "./app/taps.js";
import { answered, unanswered, routeOf, hrefOf, placeOf, placeHref, toView, toRepo, toGroup, toNeeds, clearFilters, listRoute, underOf, themeOf, screenOf, countOf, countSay, partial, titleOf, headOf, needsMe, needsSay, startKey, startDrafts, startFill, startChoose, startSays, startBody, startSaid, withPicture, homeKey, tabEmpty, toShape, named, leftAs, drawnOf, shownAt, swapped, widthAt, floorOf, FLOOR, railOf, RAIL_PEEK, RAIL_FLOOR, PEEK_MIN, openOf, frameOf, toPeek, toTab, toFull, toClosed, toggled, selectedOf, trackScreen, chatShown, streamOf } from "./app/logic.js";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { emptyData } from "./load.js";
import { STATUSES, OPEN_PR, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS, QUESTION_STATES, QUESTION_STEPS, WHERE, WHERE_STEPS, WHERE_DATA, START_STATES, START_STEPS, TRACK, TRACK_STEPS } from "./states.js";

// A known difference: want is what should hold and does not. The second test fails the day it holds: then take the known difference out.
const known = (name, why, want) => {
  test(name, { todo: why }, want);
  test("still so: " + name, () => assert.throws(want, assert.AssertionError, "this is fixed now: take the known difference out"));
};

// --- Table 1: a row's status ---
const ENGINE = JSON.parse(readFileSync(new URL("../engine/tests/contract/states/rows.json", import.meta.url), "utf8"));
const PATH = "/r/.claude/worktrees/ring", NOW = Date.parse("2026-11-02T12:00:00Z");
const PR = { number: 55, title: "Ring", body: "", url: "https://github.com/me/r/pull/55", isDraft: true, state: "OPEN", headRefName: "feat/ring", mergedAt: null };
// The track Home makes of one run: the engine's status goes through runs(), as Home reads it, and then through tracks(), which calls group().
// own: what the engine always prints with the row (the fourth column of ROW_STATUS).
const trackOf = (kind, [state, actor], { run = {}, blocked, agents = [], requests = [], pr } = {}, own = {}) => {
  const said = { card: "t_1", repo: "me/r", clone: "/r", branch: "feat/ring", worktree: PATH, kind, locked_in: kind === "sandboxed", state, run_state: state, actor, text: "", updated_at: 5, ...own.run, ...run };
  const read = runs({ api: 3, runs: [said], requests: [...(own.requests ?? []), ...requests], blocked: blocked ? [{ card: "t_1", reason: blocked }] : [] }, "files");
  assert.equal(read.runs.length, 1, "Home reads the run");
  const [t] = tracks({ worktrees: [{ path: PATH, branch: "feat/ring", main: false }], docs: {}, prs: [{ ...PR, ...own.pr, ...pr }], agents: agents.map((a) => ({ ...a, cwd: PATH })), requests: read.requests, ages: {}, now: NOW, root: "/r", nwo: "me/r", runs: read.runs });
  assert.equal(t.run?.card, "t_1", "the track has the run");
  return t;
};
const said = (t) => { const s = statusOf(t); return t.group + "/" + (s.sub ?? s.group); };
const rows = Object.entries(ROW_STATUS).flatMap(([kind, list]) => list.map(([state, actor, status, own = {}]) => ({ kind, row: [state, actor], status, own })));
const made = (m, r) => m.to(r.status, r.row, r.own); // the status a modifier makes of a row's own
const takes = (m) => rows.filter((r) => m.kinds.includes(r.kind) && (!m.states || m.states.includes(r.row[0]))); // the rows that can have a modifier
const nameOf = ({ kind, row }) => `${kind} ${row[0]} / ${row[1] ?? "nobody acts (null)"}`;

test("row status: each row of the engine has one entry, and no entry is without a row", () => {
  assert.deepEqual(Object.keys(ROW_STATUS).sort(), Object.keys(ENGINE).sort());
  for (const [kind, pairs] of Object.entries(ENGINE)) assert.deepEqual(ROW_STATUS[kind].map(([state, actor]) => JSON.stringify([state, actor])).sort(), pairs.map((p) => JSON.stringify(p)).sort(), kind);
});

test("a timed out worktree check offers no Archive", () => {
  const row = trackOf("full-access", ["unknown", "nobody"], { run: { worktree_presence: "unknown" } });
  assert.equal(archivable(row.run), false);
});

test("row status: an open PR without a run waits for review only after work stops", () => {
  for (const [statuses, expected] of OPEN_PR) {
    const [t] = tracks({ worktrees: [{ path: PATH, branch: PR.headRefName }], prs: [{ ...PR, isDraft: false }],
      agents: statuses.map((status) => ({ cwd: PATH, status })), now: NOW, root: "/r" });
    assert.equal(said(t), expected, statuses.join(", "));
  }
});

for (const r of rows) test(`row status: ${nameOf(r)} is ${r.status}`, () => assert.equal(said(trackOf(r.kind, r.row, {}, r.own)), r.status));

for (const m of MODIFIERS) test(`row status: ${m.name}`, () => {
  assert.ok(takes(m).length);
  for (const r of takes(m)) assert.equal(said(trackOf(r.kind, r.row, m, r.own)), made(m, r), nameOf(r));
});

test("row status: the statuses are the ones Home gives, and each has a tone of design.js", () => {
  const none = tracks({ worktrees: [{ path: PATH, branch: "feat/ring", main: false }], prs: [], agents: [], now: NOW, root: "/r", nwo: "me/r" })[0]; // a track with no run
  assert.equal(said(none), "hold/idle");
  const idle = { ...none, group: "needs", ahead: 0, run: { kind: "full-access", runState: "waiting", actor: "human", worktree: PATH, worktreeOwn: true, worktreePresence: "available", branch: "feat/ring", reply: true, chat: { id: "s1", state: "idle", reply: true } }, requests: [] };
  assert.equal(said(idle), "needs/agent-idle");
  const given = [said(idle), said(none), ...rows.map((r) => r.status), ...MODIFIERS.flatMap((m) => takes(m).map((r) => made(m, r)))];
  assert.deepEqual([...new Set(given)].sort(), [...STATUSES].sort());
  for (const r of rows) assert.ok(TONES.includes(toneOf(trackOf(r.kind, r.row, {}, r.own))), nameOf(r));
});

for (const d of DIFFERS) {
  const m = MODIFIERS.find((x) => x.name === d.modifier), entry = rows.find((r) => r.kind === d.kind && r.row[0] === d.state && r.row[1] === d.actor);
  assert.ok(entry && (!d.modifier || m), "a known difference names a row and a modifier of the tables: " + JSON.stringify(d));
  const name = `${nameOf(entry)}${m ? ", " + m.name : ""}`, t = trackOf(d.kind, entry.row, m, entry.own);
  test(`row status: the known difference of ${name} is still the table's status, ${d.today}`, () => assert.equal(m ? made(m, entry) : entry.status, d.today, "the table changed: take the known difference out"));
  known(`row status: ${name} is not ${d.today}`, d.why, () => assert.notEqual(said(t), d.today));
}

test("what a row says is true: over with an open pull request, idle for a day, waiting for CI", () => {
  const of = (kind, state, actor, more) => { const { own } = rows.find((r) => r.kind === kind && r.row[0] === state && r.row[1] === actor); return trackOf(kind, [state, actor], more, own); };
  const says = (...a) => { const s = trackState(of(...a), { now: NOW }); return [s.label, s.headline]; };
  assert.deepEqual(says("sandboxed", "finished", null), ["Done", "Ended. PR #55 is still open"]);
  assert.deepEqual(says("sandboxed", "stopped", null, { blocked: "stopped by the person" }), ["Done", "Ended. PR #55 is still open"]);
  assert.deepEqual(says("sandboxed", "recommended", "nobody"), ["Wrapping up", "Wrapping up"]);
  for (const kind of ["full-access", "sandboxed"]) {
    assert.deepEqual(says(kind, "merged", "nobody"), ["Wrapping up", "Wrapping up"]);
    assert.match(of(kind, "merged", "nobody", { run: { text: "PR #55 merged · it cannot be released yet" } }).reason, / · PR #55 merged · it cannot be released yet$/); // the line says why, in the engine's words
  }
  assert.deepEqual(says("full-access", "idle", "nobody"), ["Idle", "Idle"]);
});

// --- Table 2: a tap's life ---
// Visits every state that a model can reach, breadth first. A world holds real objects that cannot be copied, so each state is made again from its steps.
// actions: { name, params, can?, pre?, apply, post? }. can false: it cannot happen there, and is not tried. pre false: it is tried, and must change nothing.
// post gives what is wrong, or null. liveness: { name, by, from, to }: from each state with from, the actions named in by must be able to reach one with to.
const fault = (name, why) => (f) => f.name === name && (why === undefined || f.why === why);
function walk({ init, view, actions, invariants, liveness, until = null }) { // until: the fault that is looked for: the search ends when it is found
  const first = view(init()), nodes = new Map([[JSON.stringify(first), { view: first, steps: [], next: [] }]]), edges = [], fails = [];
  const fail = (name, steps, why) => fails.push({ name, why, steps: steps.map(([a, p]) => a.name + " " + JSON.stringify(p)) });
  for (const node of nodes.values()) { // the Map grows while it is read
    if (until && fails.some(until)) return { nodes, edges, fails };
    for (const i of invariants) if (!i.holds(node.view)) fail(i.name, node.steps, "does not hold");
    for (const a of actions) for (const p of a.params) {
      if (a.can && !a.can(node.view, p)) continue;
      const w = init(), steps = [...node.steps, [a, p]], allowed = a.pre?.(node.view, p) ?? true;
      let after, wrong;
      try { for (const [b, q] of steps) b.apply(w, q); after = view(w); wrong = allowed && a.post?.(node.view, after, p); } catch (e) { fail("no step throws", steps, String(e)); continue; }
      const key = JSON.stringify(after);
      if (!allowed && key !== JSON.stringify(node.view)) fail("precondition: " + a.name, steps, "it was not refused");
      if (wrong) fail("postcondition: " + a.name, steps, wrong);
      edges.push({ action: a.name, param: p, from: node.view, to: after });
      if (!nodes.has(key)) nodes.set(key, { view: after, steps, next: [] });
      node.next.push([a.name, key]);
    }
    if (nodes.size > 30000) { fail("the search ends", node.steps, "the model has too many states"); return { nodes, edges, fails }; } // liveness is not decided on a search that was cut off
  }
  for (const l of liveness) {
    const good = new Set([...nodes].filter(([, n]) => l.to(n.view)).map(([k]) => k));
    for (let size = -1; size !== good.size;) { size = good.size; for (const [k, n] of nodes) if (n.next.some(([name, to]) => l.by.includes(name) && good.has(to))) good.add(k); }
    for (const [k, n] of nodes) if (l.from(n.view) && !good.has(k)) fail(l.name, n.steps, "no way out");
  }
  return { nodes, edges, fails };
}

test("walk stops at the requested fault, passing an earlier one with the same name", () => {
  const action = { name: "advance", params: [1], apply: (w) => w.n++, post: (_, n) => n === 2 ? "wanted" : "other" };
  const { fails } = walk({ init: () => ({ n: 0 }), view: (w) => Math.min(w.n, 3), actions: [action], invariants: [], liveness: [],
    until: fault("postcondition: advance", "wanted") });
  assert.deepEqual(fails.map((f) => f.why), ["other", "wanted"]);
});

// The page of plain objects of app.test.js: what taps.js reads of a form and its buttons.
const button = (label, { name = "", value = "", off = false } = {}) => { const b = { name, value, disabled: off, isConnected: true, firstChild: { nodeType: 3, data: label }, classes: new Set(), attrs: {},
  classList: { add: (c) => b.classes.add(c), remove: (c) => b.classes.delete(c) }, setAttribute: (k, v) => { b.attrs[k] = v; }, getAttribute: (k) => b.attrs[k] ?? null, removeAttribute: (k) => { delete b.attrs[k]; } }; return b; };
const formOf = ({ row, action, hidden }, buttons) => ({ buttons, closest: () => (row === null ? null : { dataset: { row } }), getAttribute: () => action,
  querySelectorAll: (sel) => (sel.startsWith("input") ? Object.entries(hidden).map(([name, value]) => ({ name, value })) : buttons) });

// The same form of two rows, with the same buttons, and the confirm that an answer to one of them opens. The third button is off before any tap.
const CHOICES = [["Merge", { name: "pick", value: "Merge" }], ["Send back", { name: "pick", value: "Send back" }], ["Later", { name: "pick", value: "Later", off: true }]];
const FORMS = {
  A: { row: "r1", action: "/answer", hidden: { id: "q1" }, buttons: CHOICES },
  B: { row: "r2", action: "/answer", hidden: { id: "q2" }, buttons: CHOICES },
  confirm: { row: null, action: "/answer", hidden: { yes: "1" }, buttons: [["Merge", {}]] }, // its id is that of the form it asks for
};
const TWIN = { row: null, action: "/answer", hidden: { id: "q1", track: "/w", tab: "overview" }, buttons: CHOICES.slice(0, 1) }; // form A's request once more, with one button: the row's own beside the card of the open track
const WORDS = { Merge: "Merging…", "Merge PR #7": "Merge PR #7…", "Send back": "Send back…" }; // the doing-words, written out
const HERE = { page: "home", repo: "/r", path: undefined }, AWAY = { page: "track", repo: "/r", path: "/w" };
const names = Object.keys(FORMS), IDLE = { state: "idle", taps: [], toast: null, anew: false };

// The world as main.js keeps it: the taps on their way, the place, the open confirm and the toasts. Each action below calls what onSubmit and follow call, in their order.
// answered() decides for main.js and for this. main.js needs a browser, so it is not run here: tests in app.test.js hold that order and that call. Left out: the Start form, a chat's form, the moment between Preact's draw and taps.draw(), an answer that takes the person to another place, and leaving while a confirm is open (main.js closes it).
const page = (tapsFrom = tapsOf) => { // tapsFrom: a test gives a broken one
  const w = { place: HERE, confirm: null, n: 0, on: {}, labels: { A: "Merge", B: "Merge", confirm: "Merge" }, form: Object.fromEntries(names.map((f) => [f, { ...IDLE, taps: [] }])) };
  w.taps = tapsFrom({ querySelectorAll: () => Object.values(w.on) });
  draw(w, "A"); draw(w, "B");
  return w;
};
// Preact draws a form with new nodes, or takes it off the screen; then main.js calls taps.draw().
const gone = (w, f) => { for (const n of f === "A" ? ["A", "twin"] : [f]) { for (const b of w.on[n]?.buttons ?? []) b.isConnected = false; delete w.on[n]; } };
const make = (w, f, form) => formOf(form, form.buttons.map(([label, more], i) => button(i ? label : w.labels[f], more)));
const draw = (w, f) => { gone(w, f); w.on[f] = make(w, f, f === "confirm" ? { ...FORMS.confirm, hidden: { ...FORMS.confirm.hidden, id: FORMS[w.confirm.of].hidden.id } } : FORMS[f]); if (f === "A") w.on.twin = make(w, f, TWIN); w.taps.draw(); };
const press = (w, [f, i, where = f]) => { // where: "twin", the other place where form A's request stands
  const form = w.on[where], by = form.buttons[i], me = w.form[f];
  if (by.disabled || isHeld(by)) return; // the browser's own rule for a button that Home drew off, and onSubmit's for one that a tap holds
  const id = "tap" + ++w.n;
  me.taps.push({ id, at: w.place, own: f === "confirm" ? w.confirm : null, by: i, word: WORDS[by.firstChild.data], step: null, left: false });
  w.taps.begin(id, form, by);
  Object.assign(me, { state: "pressed", toast: null, anew: false, last: id });
};
const RESULT = {
  ran: () => ({ ok: true, toast: toastOf({ done: { text: "Merged PR #7" } }), location: "/" }),
  refused: () => ({ ok: false, toast: toastOf({ refused: "Not now" }) }),
  unknown: () => unanswered(undefined),
  asks: () => ({ ok: false, confirm: { text: "Merge PR #7?", action: "/answer", fields: {}, label: "Merge" } }),
};
const answer = (kind) => (w, f) => {
  const me = w.form[f], t = me.taps.shift(), result = RESULT[kind]();
  w.taps.end(t.id);
  const next = answered(result, { at: t.at, now: w.place, openConfirm: w.confirm, own: t.own, route: { page: w.place.page, params: { repo: w.place.repo, path: w.place.path } } });
  Object.assign(me, { state: next.confirm ? "asks" : kind === "asks" ? "refused" : kind, toast: next.toast?.title ?? null, anew: false });
  if (next.confirm) { w.confirm = { ...next.confirm, of: f }; Object.assign(w.form.confirm, IDLE, { taps: [] }); draw(w, "confirm"); }
  else if (next.closes) shut(w);
};
const leave = (w) => { for (const f of names) for (const t of w.form[f].taps) t.left = true; w.place = AWAY; gone(w, "A"); gone(w, "B"); w.taps.draw(); }, come = (w) => { w.place = HERE; draw(w, "A"); draw(w, "B"); };
const shut = (w) => { w.form[w.confirm.of].state = "idle"; w.confirm = null; gone(w, "confirm"); w.taps.draw(); };

// What the person can see, and what the model knows of each tap.
const view = (w) => ({ here: w.place === HERE, confirm: w.confirm?.of ?? null, forms: Object.fromEntries(names.map((f) => {
  const { state, taps, toast, anew } = w.form[f];
  return [f, { state, toast, anew, label: w.labels[f], taps: taps.map(({ by, word, step, left }) => ({ by, word, step, left })), // left: its form was off the screen, which taps.js can remember and the person cannot see
    buttons: seenOf(w.on[f]), twin: f === "A" ? seenOf(w.on.twin) : null }];
})) });
const seenOf = (form) => form?.buttons.map((b) => ({ text: b.firstChild.data, off: b.disabled || isHeld(b), going: b.classes.has("going"), busy: b.attrs["aria-busy"] ?? null })) ?? null;
const pending = (v, f) => v.forms[f].taps.length > 0, shown = (v, f) => v.forms[f].buttons !== null;
const free = (v, f) => (f === "confirm" ? v.confirm !== null : v.confirm === null); // the confirm is modal: under it nothing is pressed
const drawn = (v, f) => FORMS[f].buttons.map(([label, { off = false }], i) => ({ text: i ? label : v.forms[f].label, off, going: false, busy: null })); // the form with no tap
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// The forms that answer the same request as f: the confirm and the form it asks for.
const kin = (v, f) => (f === "confirm" ? v.confirm : v.confirm === f ? "confirm" : null), held = (v, f) => { const k = kin(v, f); return !!k && pending(v, k); };
const wants = (v, f, twin = false) => { const [t] = v.forms[f].taps, off = !!t || held(v, f); return drawn(v, f).slice(0, twin ? 1 : undefined).map((b, i) => (t?.by === i ? { text: t.step ?? t.word, off, going: true, busy: "true" } : { ...b, off: b.off || off })); };
const others = (a, b, f) => names.filter((x) => x !== f).every((x) => same({ ...a.forms[x], buttons: 0, twin: 0 }, { ...b.forms[x], buttons: 0, twin: 0 })); // the other forms are as they were: what their buttons look like is an invariant
const to = (state) => (_, b, f) => (b.forms[f].state === state ? null : "it is " + b.forms[f].state);
const all = (...checks) => (a, b, p) => checks.map((c) => c(a, b, p)).find(Boolean) ?? null;
const onlyOf = (f, a, b) => (others(a, b, f) ? null : "it changed another form");
const settled = (kind, title) => all(to(kind), (a, b, f) => (pending(b, f) ? "the tap still runs" : !same(b.forms[f].toast, title) ? "the toast says " + b.forms[f].toast
  : b.here !== a.here ? "the place changed" : f === "confirm" ? (b.confirm === null && b.forms[a.confirm].state === "idle" ? null : "the confirm stays open") : b.confirm !== a.confirm ? "the confirm changed" : onlyOf(f, a, b)));
const late = (v) => !v.here || v.confirm !== null; // an answer that asks first can open no confirm

const ACTIONS = [
  { name: "press", params: [["A", 0], ["A", 0, "twin"], ["A", 1], ["A", 2], ["B", 0], ["confirm", 0]], can: (v, [f]) => shown(v, f) && !pending(v, f) && free(v, f), pre: (v, [f, i]) => !FORMS[f].buttons[i][1].off, apply: press,
    post: (a, b, [f, i]) => { const word = WORDS[a.forms[f].buttons[i].text]; return to("pressed")(a, b, f) ?? (b.forms[f].buttons[i].text !== word ? `the button says ${b.forms[f].buttons[i].text}, not ${word}` : onlyOf(f, a, b)); } },
  { name: "press again", params: [["A", 0], ["A", 1], ["A", 2], ["B", 0], ["confirm", 0]], can: (v, [f]) => shown(v, f) && pending(v, f) && free(v, f), pre: () => false, apply: press },
  { name: "press the same answer elsewhere", params: [["A", 0, "twin"]], can: (v, [f]) => shown(v, f) && pending(v, f) && free(v, f), pre: () => false, apply: press },
  { name: "a step of this tap", params: names, can: pending, apply: (w, f) => { const t = w.form[f].taps[0]; t.step = "Step of " + f + "…"; w.form[f].state = "step"; w.taps.step(t.id, t.step); },
    post: all(to("step"), (a, b, f) => onlyOf(f, a, b)) },
  { name: "a step of another tap", params: names, pre: () => false, apply: (w) => w.taps.step("another page's", "Step of another page…") },
  { name: "a step after the answer", params: names, can: (v, f) => !pending(v, f), pre: () => false, apply: (w, f) => w.taps.step(w.form[f].last ?? "none", "Late step…") },
  { name: "the label is drawn", params: ["A"], can: shown, apply: (w, f) => { w.labels[f] = w.labels[f] === "Merge" ? "Merge PR #7" : "Merge"; for (const n of ["A", "twin"]) w.on[n].buttons[0].firstChild.data = w.labels[f]; w.taps.draw(); },
    post: (a, b, f) => to(a.forms[f].state)(a, b, f) ?? (b.forms[f].label === a.forms[f].label ? "the label is the old one" : onlyOf(f, a, b)) },
  { name: "the form is drawn anew", params: names, can: shown, apply: (w, f) => { w.form[f].anew = true; draw(w, f); }, post: (a, b, f) => (same({ ...a.forms[f], anew: true }, b.forms[f]) ? onlyOf(f, a, b) : "the form looks different") },
  { name: "the person leaves", params: ["A", "B"], can: (v) => v.here && !v.confirm, apply: leave, post: (a, b, f) => to(a.forms[f].state)(a, b, f) ?? (shown(b, f) ? "the form is there" : null) },
  { name: "the person comes back", params: ["A", "B"], can: (v) => !v.here, apply: come, post: (a, b, f) => to(a.forms[f].state)(a, b, f) ?? (shown(b, f) ? null : "the form is not there") },
  { name: "the answer: ran", params: names, can: pending, apply: answer("ran"), post: settled("ran", "Merged PR #7") },
  { name: "the answer: refused", params: names, can: pending, apply: answer("refused"), post: settled("refused", "That did not run") },
  { name: "the answer: unknown", params: names, can: pending, apply: answer("unknown"), post: settled("unknown", "Could not reach web Home.") },
  { name: "the answer: asks first", params: ["A", "B"], can: (v, f) => pending(v, f) && !late(v), apply: answer("asks"),
    post: all(to("asks"), (a, b, f) => (b.confirm !== f || !shown(b, "confirm") ? "no confirm is open" : b.forms[f].toast !== null ? "it has a toast" : null)) },
  { name: "the answer: asks first, too late", params: ["A", "B"], can: (v, f) => pending(v, f) && late(v), apply: answer("asks"),
    post: (a, b, f) => settled("refused", a.here ? "Another question is open." : "Not done: it asks first.")(a, b, f) },
  { name: "close", params: names, can: (v, f) => ["ran", "refused", "unknown"].includes(v.forms[f].state) || v.forms[f].state === "asks" && !pending(v, "confirm"),
    apply: (w, f) => { if (w.form[f].state === "asks") shut(w); else Object.assign(w.form[f], { state: "idle", toast: null, anew: false }); }, post: to("idle") },
];
const OUTCOME = /\b(Merged|Released|Started|Done)\b/;
const each = (holds) => (v) => names.every((f) => holds(v.forms[f], v, f));
const INVARIANTS = [
  { name: "invariant: a form has at most one tap on its way", holds: each((x) => x.taps.length <= 1 && (x.taps.length === 1) === ["pressed", "step"].includes(x.state)) },
  { name: "invariant: while a tap is on its way every button that answers the same request is off, in the other place too", holds: each((x, v, f) => !(x.taps.length || held(v, f)) || [...(x.buttons ?? []), ...(x.twin ?? [])].every((b) => b.off)) },
  { name: "invariant: the pressed button says its doing-word or the step of its own tap, in each place, and no other button changes", holds: each((x, v, f) => !x.taps.length || !x.buttons || (same(x.buttons, wants(v, f)) && (!x.twin || same(x.twin, wants(v, f, true))))) },
  { name: "invariant: a form with no tap on its way is as Home drew it", holds: each((x, v, f) => x.taps.length || held(v, f) || !x.buttons || (same(x.buttons, drawn(v, f)) && (!x.twin || same(x.twin, wants(v, f, true))))) }, // the postcondition of each answer: every button the tap turned off is as it was
  { name: "invariant: an outcome word is only in the toast of a tap that ran", holds: each((x) => !(x.buttons ?? []).some((b) => OUTCOME.test(b.text)) && (x.state === "ran" || !OUTCOME.test(x.toast ?? ""))) },
];
const LIVENESS = names.flatMap((f) => ["ran", "refused", "unknown"].map((kind) => ({ name: `liveness: ${f} is free again after the answer: ${kind}`, by: ["the answer: " + kind], from: (v) => pending(v, f), to: (v) => !pending(v, f) && (!shown(v, f) || same(v.forms[f].buttons, drawn(v, f))) })));

const seen = walk({ init: page, view, actions: ACTIONS, invariants: INVARIANTS, liveness: LIVENESS });
const formIn = (e) => [e.param].flat()[0];
for (const name of ["the search ends", "no step throws", ...ACTIONS.flatMap((a) => [...(a.pre ? ["precondition: " + a.name] : []), ...(a.post ? ["postcondition: " + a.name] : [])]), ...INVARIANTS.map((i) => i.name), ...LIVENESS.map((l) => l.name)]) {
  test("a tap, " + name, () => assert.deepEqual(seen.fails.find((x) => x.name === name), undefined));
}

test("a tap: the walk reaches each state of the table and no other", (t) => {
  t.diagnostic(`${seen.nodes.size} states, ${seen.edges.length} steps`);
  const reached = new Set([...seen.nodes.values()].flatMap((n) => names.map((f) => n.view.forms[f].state)));
  assert.deepEqual([...reached].sort(), [...TAP_STATES].sort());
});

test("a tap: every step of the table is walked from each of its states, and the walk makes no other step", () => {
  const listed = new Set(TAP_STEPS.flatMap(([name, from, end]) => from.map((s) => [name, s, end ?? s].join(" | "))));
  const walked = new Set(seen.edges.filter((e) => !(e.action === "press" && same(e.from, e.to))).map((e) => [e.action, e.from.forms[formIn(e)].state, e.to.forms[formIn(e)].state].join(" | "))); // a press of "Later", which is off, is no step
  assert.deepEqual([...listed].filter((s) => !walked.has(s)), [], "in the table and not walked");
  assert.deepEqual([...walked].filter((s) => !listed.has(s)), [], "walked and not in the table");
});

test("a tap: the walk sees a defect: an end() that leaves a button off", () => {
  const broken = (root) => { const taps = tapsOf(root), off = new Map(); return { ...taps, begin(id, form, by) { taps.begin(id, form, by); off.set(id, by); }, end(id) { taps.end(id); if (off.has(id)) off.get(id).disabled = true; } }; };
  const { fails } = walk({ init: () => page(broken), view, actions: ACTIONS, invariants: INVARIANTS, liveness: LIVENESS });
  assert.ok(fails.some((x) => x.name === "invariant: a form with no tap on its way is as Home drew it"));
  assert.ok(fails.some((x) => x.name.startsWith("liveness: ")));
});

test("a tap: the walk sees a defect: a tap that turns off only its own form, so the same request is answered twice", () => {
  const alone = (root) => tapsOf({ querySelectorAll: (s) => root.querySelectorAll(s).filter((f) => f.closest("[data-row]")) }); // it sees the rows only, not the open track
  const { fails } = walk({ init: () => page(alone), view, actions: ACTIONS, invariants: INVARIANTS, liveness: [], until: fault("precondition: press the same answer elsewhere") });
  assert.ok(fails.some((x) => x.name === "precondition: press the same answer elsewhere"));
});

test("a tap: what Home wrote on a button while the tap ran holds after the answer, off or on (#853)", () => {
  const w = page(), [, back, later] = w.on.A.buttons, off = () => [back, later].map((b) => b.disabled || isHeld(b));
  press(w, ["A", 0]);
  back.disabled = true; later.disabled = false; // new data: Preact turns "Send back" off and "Later" on
  assert.deepEqual(off(), [true, true]); // at once, before the next draw: the tap still holds both
  w.taps.draw();
  answer("refused")(w, "A");
  assert.deepEqual(off(), [true, false]);
});

// --- Table 2b: the life of a question ---
// One run's question, drawn in its row and in the open track. n: which question it is; the walk stops at the third.
const ask2 = (w) => { w.on = [null, "r1"].map((row) => formOf({ row, action: "/reply", hidden: { card: "c1", expectAsk: "k" + w.n } }, [button("Send")])); w.taps.draw(); };
const page2 = (tapsFrom = tapsOf) => { const w = { n: 1, state: "open", tap: 0, on: [] }; w.taps = tapsFrom({ querySelectorAll: () => w.on }); ask2(w); return w; };
const view2 = (w) => ({ n: w.n, state: w.state, forms: w.on.map((f) => ({ off: !!f.inert, held: isHeld(f.buttons[0]), text: f.buttons[0].firstChild.data })) });
const send2 = (w, i) => { const form = w.on[i], [by] = form.buttons; if (form.inert || isHeld(by)) return; w.taps.begin("t" + ++w.tap, form, by); w.state = "sending"; }; // onSubmit's own check
const answer2 = (ok) => (w) => { w.taps.end("t" + w.tap, ok); w.state = ok && w.state === "sending" ? "delivered" : "open"; }, tapped = (v) => ["sending", "waits"].includes(v.state);
const ACTIONS2 = [
  { name: "send", params: [0, 1], can: (v) => v.state === "open", apply: send2, post: (a, b) => (b.state === "sending" ? null : "it is " + b.state) },
  { name: "send again", params: [0, 1], can: (v) => v.state !== "open", pre: () => false, apply: send2 },
  { name: "the answer: ran", params: [0], can: tapped, apply: answer2(true) },
  { name: "the answer: did not run", params: [0], can: tapped, apply: answer2(false) },
  { name: "it is drawn anew", params: [0], apply: ask2 },
  { name: "the next question is drawn", params: [0], can: (v) => v.n < 3 && v.state !== "waits", apply: (w) => { w.n++; w.state = w.state === "sending" ? "waits" : "open"; ask2(w); } },
];
const INVARIANTS2 = [
  { name: "invariant: a question can be answered only while it is open, in each place", holds: (v) => v.forms.every((f) => f.off === (v.state !== "open")) },
  { name: "invariant: the look of a tap is there only while an answer is on its way", holds: (v) => v.forms.every((f) => f.held === tapped(v) && (tapped(v) || f.text === "Send")) },
];
const walk2 = (tapsFrom, until) => walk({ init: () => page2(tapsFrom), view: view2, actions: ACTIONS2, invariants: INVARIANTS2, liveness: [], until });

test("a question: the walk makes each step of its table, no other, and holds its rules", () => {
  const { nodes, edges, fails } = walk2();
  assert.deepEqual(fails, []);
  assert.deepEqual([...new Set([...nodes.values()].map((n) => n.view.state))].sort(), [...QUESTION_STATES].sort());
  const listed = new Set(QUESTION_STEPS.flatMap(([name, from, end]) => from.map((s) => [name, s, end ?? s].join(" | ")))), walked = new Set(edges.map((e) => [e.action, e.from.state, e.to.state].join(" | ")));
  assert.deepEqual([...walked].sort(), [...listed].sort());
});

test("a question: the walk sees a defect: an answer that ran lets the question go while it is still drawn (#907)", () => {
  const { fails } = walk2((root) => { const taps = tapsOf(root); return { ...taps, end: (id) => taps.end(id) }; }, fault(INVARIANTS2[0].name));
  assert.ok(fails.some((x) => x.name === INVARIANTS2[0].name));
});

// --- Table 3: where the person is ---
// The world is what main.js keeps: the address, the last list and the selected row (sessionStorage), the saved theme and the last chosen view (localStorage), the texts (disk) and the window. Each step calls the functions that main.js and the components call; a reload makes the world again from what a browser keeps.
// cur: null until the person selects a row: then the first one that is drawn is the selected one, and that is another one on the Floor than in the list.
const place3 = (width = 1280, logic = {}, cur = "a1") => ({ shownAt, swapped, named, leftAs, railOf, ...logic, href: "/", under: "/", saved: null, shape: null, rail: "full", cur, disk: new Map(), width });
const visit = (w, href) => draws3(w, () => { w.href = hrefOf(w.named(routeOf(href), w.shape)); w.under = underOf(routeOf(w.href), w.under); });
const at3 = (w) => placeOf(listRoute(w.under));
// Three tracks: two of /r/a, one with no phase yet, and an idle one of /r/b.
const row3 = (key, root, group, at) => ({ key, href: hrefOf({ page: "track", params: { repo: root, path: "/w/" + key } }), t: { repo: { root, label: root.at(-1) }, status: { group, sub: group === "needs" ? "answer" : null }, phase: at === null ? null : { at, word: "x" } } });
const HOME3 = { loaded: true, countKnown: true, repos: ["/r/a", "/r/b"].map((root) => ({ root, label: root.at(-1), icon: "box" })), warns: [], lanes: [{ key: "needs", rows: [row3("a1", "/r/a", "needs", 2)] }, { key: "flight", rows: [row3("a2", "/r/a", "work", null), row3("b1", "/r/b", "idle", 5)] }, { key: "done", rows: [] }] };
// The rows that Home draws at a place, top to bottom, as the list and as the Floor (Lists in views.js makes the same calls).
const keys3 = (at, floor) => { const s = screenOf(at, { home: HOME3 }), all = !s.groups ? [] : floor ? floorOf(s.groups).flatMap((g) => g.columns.flat()) : s.groups.flatMap((g) => g.rows); return all.map((r) => r.key); };
const shown3 = (w, href = w.href) => w.shownAt(routeOf(href), w.under, (px) => w.width >= px); // main.js asks the same function at each draw, with the browser's media queries
const list3 = (w) => { const d = shown3(w), { at } = d; return { at, d, keys: at.view === "home" ? keys3({ ...at, group: d.group }, d.floor) : ["i1"] }; }; // i1: a row of the Backlog or of Done, which main.js marks there as it does on Home
const sel3 = (w) => { const { keys } = list3(w), key = selectedOf(keys.map((k) => ({ key: k, path: "/w/" + k })), listRoute(w.under), w.cur); return key === null ? keys[0] ?? null : keys.includes(key) ? key : null; };
// A draw, as update in main.js makes it: when List and Floor take each other's place, the row that was drawn as selected is stored first.
const draws3 = (w, change) => { const { at, floor } = shown3(w), sel = sel3(w); change(); if (w.swapped({ view: at.view, floor }, shown3(w))) w.cur = sel ?? w.cur; };
const form3 = () => { const text = { name: "text", type: "text", value: "" }, form = { closest: (s) => (s === "[data-row]" ? { dataset: { row: "a1" } } : form), getAttribute: () => "/reply", querySelectorAll: (s) => (s === "input[type=hidden]" ? [{ name: "card", value: "c" }] : [text]) }; text.closest = () => form; return { text, form }; };
const typed3 = (w, f) => typedOf({ querySelectorAll: () => [f.form] }, savedMap("k", () => ({ getItem: (k) => w.disk.get(k) ?? null, setItem: (k, v) => w.disk.set(k, v) })));
const view3 = (w) => { const { at, d, keys } = list3(w), { view, repo, group, needs, shape = null, peek } = at, f = form3(); typed3(w, f).draw();
  // The drawn rail, with the arguments that Lists in views.js gives railOf: a track alone takes the place of the Floor and of the list.
  const alone = frameOf(routeOf(w.href).page === "start" ? listRoute(w.under) : routeOf(w.href), w.width) === "page", floor = d.floor && (view !== "home" || screenOf({ ...at, group: d.group }, { home: HOME3 }).kind === "rows") && !alone, beside = peek !== undefined && !alone;
  const rail = w.railOf({ chosen: w.rail, width: w.width, floor, peek: beside }).slim ? "slim" : "full", forced = floor ? w.width < RAIL_FLOOR : beside && w.width < RAIL_PEEK;
  return { rail, picked: w.rail, forced, page: { start: "start", track: "track" }[routeOf(w.href).page] ?? "list", view, repo, group, needs, shape, peek: peek !== undefined, width: w.width, theme: themeOf(w.saved, false), offered: d.offered, drawn: d.floor ? "floor" : "list",
    chosen: w.shape, sel: sel3(w), typed: f.text.value, cur: w.cur, open: peek ?? null, same: view !== "home" || same(keys3(at, true).sort(), [...keys].sort()), needsAll: view !== "home" || !needs || keys.every((k) => k === "a1") }; };
const onList = (v) => v.page === "list", moves = (f) => (w, p) => visit(w, placeHref(f(at3(w), p)));
const only = (name, also = []) => (a, b) => { const can = WHERE_STEPS.find(([n]) => n === name)[1], free = ["chosen", "cur", "open", "forced", ...also, ...(a.shape === null ? ["shape", "drawn", "rail"] : [])], bad = Object.keys(a).filter((k) => a[k] !== b[k] && !can.includes(k) && !free.includes(k)); return bad.length ? "it changed " + bad : null; };
const STEPS3 = [
  { name: "pick a view", params: WHERE.view, can: onList, apply: moves(toView), wants: (a, b, p) => b.view === p && !b.needs },
  { name: "pick a repository", params: WHERE.repo, can: onList, apply: moves(toRepo), wants: (a, b, p) => b.repo === p },
  { name: "switch the grouping", params: [0], can: onList, apply: moves(toGroup), wants: (a, b) => b.group !== a.group },
  { name: "switch what needs me", params: [0], can: onList, apply: moves(toNeeds), wants: (a, b) => b.view === "home" && b.needs !== a.needs && b.peek === (a.view === "home" && a.peek) },
  { name: "switch List or Floor", params: [0], can: (v) => onList(v) && v.offered, apply: (w) => { visit(w, placeHref(toShape(at3(w)))); w.shape = at3(w).shape; }, wants: (a, b) => b.drawn !== a.drawn },
  { name: "switch List or Floor and go Back", params: [0], can: (v) => onList(v) && v.offered, apply: (w) => { const to = routeOf(placeHref(toShape(at3(w)))), left = hrefOf(w.leftAs(routeOf(w.href), to)); visit(w, hrefOf(to)); w.shape = at3(w).shape; visit(w, left); }, wants: (a, b) => b.drawn === a.drawn },
  { name: "another tab switches", params: ["list", "floor"], apply: (w, p) => { w.shape = p; }, wants: (a, b, p) => b.chosen === p },
  { name: "select a row", params: ["a1", "b1"], can: (v) => onList(v) && v.view === "home" && !v.needs && v.repo === null && !v.peek, apply: (w, p) => { w.cur = p; }, wants: (a, b, p) => b.sel === p },
  { name: "open or close the peek", params: [0], can: (v) => onList(v) && v.view === "home" && (v.peek || v.sel !== null), apply: (w) => { const shut = at3(w).peek?.slice(3); visit(w, hrefOf(toggled(routeOf(w.href), "/w/" + sel3(w)))); if (list3(w).keys.includes(shut)) w.cur = shut; }, wants: (a, b) => b.peek !== a.peek && (a.sel === null || b.sel === a.sel), free: ["sel"] }, // the row of a track that was closed is the selected one (main.js)
  { name: "type in an open row", params: [0], can: (v) => onList(v) && v.sel === "a1", apply: (w) => { const f = form3(); f.text.value = "text"; typed3(w, f).note(f.text); }, wants: (a, b) => b.typed === "text" },
  { name: "resize", params: WHERE.width, apply: (w, p) => draws3(w, () => { w.width = p; }), wants: (a, b, p) => b.width === p },
  { name: "flip the theme", params: [0], apply: (w) => { w.saved = themeOf(w.saved, false) === "dark" ? "light" : "dark"; }, wants: (a, b) => b.theme !== a.theme },
  { name: "switch the rail", params: [0], can: (v) => v.width >= 900 && !v.forced, apply: (w) => { w.rail = w.rail === "slim" ? "full" : "slim"; }, wants: (a, b) => b.picked !== a.picked, free: ["picked"] }, // the button is drawn from 900 px up
  { name: "open Start work", params: [0], can: onList, apply: (w) => visit(w, hrefOf({ page: "start", params: { repo: "/r/b" } })), wants: (a, b) => b.page === "start" },
  { name: "open a track", params: [0], can: onList, apply: (w) => visit(w, hrefOf({ page: "track", params: { repo: "/r/b", path: "/w/b" } })), wants: (a, b) => b.page === "track" },
  { name: "come back", params: [0], can: (v) => !onList(v), apply: (w) => visit(w, hrefOf(listRoute(w.under))), wants: (a, b) => b.page === "list" },
  { name: "reload", params: [0], apply: (w) => { const under = hrefOf(w.named(listRoute(w.under), w.shape)); w.under = under; w.href = hrefOf(w.named(routeOf(w.href), w.shape)); w.under = underOf(routeOf(w.href), w.under); }, wants: (a, b) => a.cur === null || b.sel === a.sel, free: ["sel"] }, // a new page: with no row selected it selects the first one it draws,
].map((s) => ({ ...s, post: (a, b, p) => only(s.name, s.free)(a, b) ?? (s.wants(a, b, p) ? null : "it did not do it") }));
const INVARIANTS3 = [
  { name: "a value is one of the table's", holds: (v) => Object.entries(WHERE).every(([k, list]) => list.includes(v[k])) },
  { name: "only Home shows only what needs me", holds: (v) => !v.needs || v.view === "home" },
  { name: "the address of a list gives the same place", holds: ({ view, repo, group, needs, shape }) => { const at = { view, repo, group, needs, ...(shape ? { shape } : {}) }; return same(placeOf(routeOf(placeHref(at))), at); } },
  { name: "the list and the Floor show the same tracks", holds: (v) => v.same },
  { name: "with only what needs me on, no other track is drawn", holds: (v) => v.needsAll },
  { name: "a Floor that is not offered is not drawn, and one that is offered and chosen is", holds: (v) => (v.drawn === "floor") === (v.offered && v.shape === "floor") },
  { name: "a row that the person did not select on another view is not stored as the selected one", holds: (v) => v.cur !== "i1" },
  { name: "the rail is icons only exactly when the person chose it or the width forces it", holds: (v) => (v.rail === "slim") === (v.picked === "slim" || v.forced) },
  { name: "each column of a drawn Floor has room", holds: (v) => v.drawn === "list" || v.width - 56 >= FLOOR },
];
const LIVE3 = WHERE.view.map((v) => ({ name: `${v} can be reached with every repository`, by: STEPS3.map((s) => s.name), from: () => true, to: (x) => x.page === "list" && x.view === v && x.repo === null }));
// Two walks, as each value beside each other one would be too many states: every view with the theme, the rail and the narrow windows; and Home with List or Floor, the peek, the selection and a typed text.
const steps3 = (part, steps = STEPS3) => steps.filter((s) => part[s.name]?.length !== 0).map((s) => ({ ...s, params: part[s.name] ?? s.params }));
const VIEWS3 = { "switch List or Floor": [], "switch List or Floor and go Back": [], "another tab switches": [], "select a row": [], "open or close the peek": [], "type in an open row": [], resize: [1280, 820, 390] }, FLOOR3 = { "pick a view": ["home", "backlog"], "flip the theme": [], "open a track": [], "pick a repository": [null, "/r/b"], resize: [2200, 1650, 1280, 820, 390] };
const walkF = (logic, live = [{ name: "a Floor that was chosen can always be drawn again", by: ["pick a view", "come back", "resize", "open or close the peek"], from: (v) => v.shape === "floor", to: (v) => v.drawn === "floor" }], steps, until) => walk({ init: () => place3(1650, logic, null), view: view3, actions: steps3(FLOOR3, steps), invariants: INVARIANTS3, liveness: live, until });
const seen3 = walk({ init: () => place3(), view: view3, actions: steps3(VIEWS3), invariants: INVARIANTS3, liveness: LIVE3 }), seenF = walkF();

test("where: Needs you leaves Done and closes its peek", () => {
  const w = place3(), step = STEPS3.find((s) => s.name === "switch what needs me");
  visit(w, "/done?peek=/w/i1&tab=plan&q=fix");
  const before = view3(w);
  step.apply(w);
  assert.deepEqual([before.peek, view3(w).peek], [true, false]);
  assert.equal(step.post(before, view3(w)), null);
});

test("where: no step breaks its rule, and the filter, the grouping and List or Floor survive each other step", () => assert.deepEqual([...seen3.fails, ...seenF.fails].slice(0, 5), []));

test("where: the walk makes each step of the table and no other, and reaches each value", (t) => {
  // Walk filters separately to keep the width and theme walks small.
  const filters = walk({ init: () => place3(), view: at3, actions: [
    { name: "filter tracks", params: [{ q: "a" }, { status: "work" }], apply: moves((at, pick) => ({ ...at, ...pick })), post: only("filter tracks") },
    { name: "clear filters", params: [0], apply: moves(clearFilters), post: only("clear filters") },
  ], invariants: [], liveness: [] });
  assert.deepEqual(filters.fails, []);
  assert.equal(filters.nodes.size, 4);
  for (const { to } of filters.edges.filter((e) => e.action === "clear filters")) assert.deepEqual(to, at3(place3()));
  const all = [seen3, seenF, filters];
  t.diagnostic(all.map((s) => `${s.nodes.size} states, ${s.edges.length} steps`).join("; "));
  assert.deepEqual([...new Set(all.flatMap((s) => s.edges.map((e) => e.action)))].sort(), WHERE_STEPS.map(([n]) => n).sort());
  for (const [k, list] of Object.entries(WHERE)) assert.deepEqual(list.filter((x) => !all.some((s) => [...s.nodes.values()].some((n) => n.view[k] === x))), [], k);
  assert.equal(seen3.nodes.size, 3 * (2 + 1 + 1) * 3 * 2 * 3 * 2 * 2); // page, view with needs, repo, group, width, theme, the person's rail: every combination
});

test("where: the walk sees a defect: a view that forgets the filter", () => {
  const broken = STEPS3.map((s) => (s.name === "pick a view" ? { ...s, apply: moves((at, v) => ({ ...toView(at, v), repo: null })) } : s));
  const until = fault("postcondition: pick a view", "it changed repo");
  assert.ok(walk({ init: () => place3(), view: view3, actions: steps3(VIEWS3, broken), invariants: INVARIANTS3, liveness: [], until }).fails.some(until));
});

test("where: the walk sees a defect: a Floor with no room, one that is dropped with its room, a choice that a resize forgets, an address that names no view, a rail that the width does not force, a choice of the rail that a resize drops, a Back that leads to the new view, a row of the Backlog that is stored for Home, and a view that goes with the filter", () => {
  const fails = (name, logic, steps) => assert.ok(walkF(logic, [], steps, fault(name)).fails.some((f) => f.name === name), name);
  const drawn = (f) => ({ shownAt(...asked) { const s = shownAt(...asked); return { ...s, ...f.call(this, s) }; } });
  fails("each column of a drawn Floor has room", drawn((s) => drawnOf(s.at, s.width + FLOOR + 56)));
  fails("a Floor that is not offered is not drawn, and one that is offered and chosen is", drawn((s) => ({ floor: s.at.shape === "floor" })));
  fails("a Floor that is not offered is not drawn, and one that is offered and chosen is", drawn(function (s) { this.gone ||= !s.offered; return { floor: s.floor && !this.gone }; })); // the choice is forgotten where there was no room
  fails("postcondition: another tab switches", drawn(function (s) { return drawnOf({ ...s.at, shape: this.shape ?? s.at.shape }, s.width); }));
  fails("postcondition: switch List or Floor and go Back", { leftAs: (route) => route });
  for (const name of ["switch List or Floor", "resize"]) fails("postcondition: " + name, { swapped: () => false }); // the drawn default is not stored, so another row is the selected one
  fails("a row that the person did not select on another view is not stored as the selected one", { swapped: (was, next) => next.at.view === "home" && next.floor !== was.floor }); // from the Backlog to the Floor is no swap
  fails("the rail is icons only exactly when the person chose it or the width forces it", { railOf: ({ chosen }) => ({ slim: chosen === "slim" }) }); // the width forces nothing
  fails("postcondition: resize", {}, STEPS3.map((s) => (s.name === "resize" ? { ...s, apply: (w, p) => { s.apply(w, p); w.rail = "full"; } } : s))); // the person's choice of the rail does not survive another step
  fails("postcondition: pick a repository", {}, STEPS3.map((s) => (s.name === "pick a repository" ? { ...s, apply: moves(({ shape, ...at }, p) => toRepo({ ...at, shape: "list" }, p)) } : s)));
});

test("drawnOf: the Floor has room from 1100 px of window, with a peek or without; it is always by repository", () => {
  const at = { view: "home", repo: null, group: "status", needs: false, shape: "floor" }, of = (width, over) => { const d = drawnOf({ ...at, ...over }, width); return [d.offered, d.floor, d.group]; }, peek = { peek: "/w/a" };
  assert.deepEqual([of(1099), of(1100), of(1099, peek), of(1100, peek)], [[false, false, "status"], [true, true, "repo"], [false, false, "status"], [true, true, "repo"]]);
  assert.deepEqual([of(2200, { shape: "list" }), of(2200, { view: "backlog" })], [[true, false, "status"], [false, false, "status"]]);
});

test("railOf: the rail is icons when the person chose it or the width forces it", () => {
  const of = (chosen, width, floor, peek) => railOf({ chosen, width, floor, peek });
  assert.deepEqual([of("full", 1512, true, true), of("full", 1280, true, false), of("full", 1100, false, true), of("full", 1280, false, true), of("slim", 1512, false, false), of("full", 0, false, false)],
    [{ slim: false, forced: false }, { slim: true, forced: true }, { slim: true, forced: true }, { slim: false, forced: false }, { slim: true, forced: false }, { slim: false, forced: false }]);
});

test("shownAt: a resize changes only what is drawn: a Floor that lost its room is there again with it, and the address keeps the choice", () => {
  const route = routeOf("/?view=floor"), of = (px, r = route, under = "/") => { const s = shownAt(r, under, (min) => px >= min); return [s.width, s.floor, s.at.shape]; };
  assert.deepEqual([1650, 1336, 1280, 1100, 1099, 390, 2200].map((px) => of(px)), [[1512, true, "floor"], [1280, true, "floor"], [1280, true, "floor"], [1100, true, "floor"], [0, false, "floor"], [0, false, "floor"], [1512, true, "floor"]]);
  assert.deepEqual([of(1650, routeOf("/start?repo=/r/a"), "/?view=floor"), of(1650, routeOf("/?view=floor&peek=/w/a"))], [[1512, true, "floor"], [1512, true, "floor"]]); // a dialog lies over the list it was opened from
  assert.deepEqual([99, 1100, 1279, 1280, 1511, 1512].map((px) => widthAt((min) => px >= min)), [0, 1100, 1100, 1280, 1280, 1512]);
});

test("leftAs: the address that a switch leaves names the view that it drew, so Back leads to it whatever this browser chose last", () => {
  assert.deepEqual([["/", "/?view=floor"], ["/?repo=/r/a&view=floor", "/?repo=/r/a&view=list"]].map(([a, b]) => hrefOf(leftAs(routeOf(a), routeOf(b)))), ["/?view=list", "/?repo=%2Fr%2Fa&view=floor"]);
});

test("named: an address that names no view takes the one chosen last, and one that names it is left alone", () => {
  const of = (href, saved) => hrefOf(named(routeOf(href), saved));
  assert.deepEqual([of("/", null), of("/?needs=1", "floor"), of("/?view=list", "floor"), of("/?view=x", "list"), of("/backlog", "floor"), of("/", "x")], ["/", "/?needs=1&view=floor", "/?view=list", "/?view=list", "/backlog", "/"]);
  assert.equal(named(null, "floor"), null);
});

// The data of each line of WHERE_DATA, as the server sends it: two repositories, /r/a and /r/b.
const served = async (change = () => {}, repos = ["/r/a", "/r/b"]) => {
  const f = fakeCore(); seed(f);
  const files = f.store.get("forge.muster.").files, now = Math.floor(Date.now() / 1000), wt = (root) => "/w/" + root.at(-1);
  Object.assign(files, { runs: [], requests: [] });
  f.core.repos = repos.map((root) => ({ root, on: null, error: null, data: { ...emptyData(), nwo: "o/" + root.at(-1), repoUrl: "https://github.com/o/" + root.at(-1), worktrees: [{ path: root, branch: "main", main: true }] } }));
  for (const root of repos) f.store.set(f.core.issuesKey(null, root), { at: Date.now(), data: [] });
  const track = (root, merged = false) => { const d = f.core.repos.find((r) => r.root === root).data, path = wt(root) + (merged ? "m" : ""); d.worktrees.push({ path, branch: "feat/" + path.at(-1), main: false }); d.docs[path] = { design: null, plan: null, designText: null }; d.ages[path] = now; d.ahead[path] = 1;
    if (merged) d.prs = [{ id: "P", number: 4, title: "Merged", body: "", url: "https://github.com/o/a/pull/4", isDraft: false, state: "MERGED", mergedAt: new Date().toISOString(), headRefName: "feat/" + path.at(-1) }]; };
  await change({ f, files, track });
  f.core.homeIssues = () => {}; // no read behind the answer: what is known here is what the case says
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" }), get = async (path, q) => JSON.parse((await app({ method: "GET", path, query: new URLSearchParams(q), form: new URLSearchParams(""), headers: {} })).body);
  const home = await get("/api/home", {});
  return { home, backlogs: Object.fromEntries(await Promise.all(home.repos.map(async (r) => [r.root, await get("/api/backlog", { repo: r.root })]))) };
};
const ISSUE = { number: 7, title: "Seven", url: "https://github.com/o/a/issues/7", createdAt: "2026-12-01T00:00:00Z", labels: [], author: null, body: "" };
const nothing = await served(), DATA3 = {
  "nothing read yet": {},
  "the first read failed": { failed: true },
  "no repositories": await served(() => {}, []),
  "the engine is down": await served(({ files }) => Object.assign(files, { ok: false, error: "status exited 1" })),
  "the issues are loading": { home: nothing.home, backlogs: {} },
  "GitHub did not answer": { home: nothing.home, backlogs: { "/r/a": "failed", "/r/b": { ...nothing.backlogs["/r/b"], stale: true } } },
  "one repository's issues failed": { home: nothing.home, backlogs: { "/r/a": { ...nothing.backlogs["/r/a"], total: 1, rows: [{ number: 7, title: "Seven" }] }, "/r/b": "failed" } },
  "not known": await served(({ f }) => { f.core.homeErr = "gh failed"; }),
  "nothing to show": nothing,
  // /r/a has one of each; /r/b has nothing, so its filter is an idle repository.
  rows: await served(({ f, files, track }) => { track("/r/a"); track("/r/a", true); f.store.set(f.core.issuesKey(null, "/r/a"), { at: Date.now(), data: [ISSUE] });
    files.runs.push({ card: "c1", backend: "files", state: "reviewed", title: "Ring", repo: "o/a", clone: "/r/a", branch: "feat/ring", base: "main" });
    files.requests.push({ id: "q1", kind: "question", backend: "files", run_card: "c1", questions: [{ text: "Retry?" }], choices: [["Retry", "Skip"]] }); }),
};
// A linked machine with a needs row and a done row, and no repository here.
const bare = await served(() => {}, []), far = (key, lane, group) => ({ key, lane, machine: "mini", old: false, title: key, href: "https://mini.example/done", acts: [], ask: null, deliveries: [], t: { repo: { root: null, label: "far", icon: "box" }, status: { group, sub: null }, line: "", last: 1 } });
DATA3["another machine cannot be read"] = { ...nothing, home: { ...nothing.home, machines: [{ name: "mini", why: "it did not answer in time.", note: null, old: false, at: null, reading: false, rows: [] }] } };
DATA3["only another machine has work"] = { ...bare, home: { ...bare.home, machines: [{ name: "mini", why: null, note: null, old: false, at: null, reading: false, rows: [far("asks", "needs", "needs"), far("merged", "done", "done")] }] } };
const lists = [...new Map([...seen3.nodes.values()].filter((n) => n.view.page === "list").map(({ view: { view, repo, group, needs } }) => [JSON.stringify([view, repo, group, needs]), { view, repo, group, needs }])).values()];

test("where: every list with every data shows rows or exactly one empty state, never a blank page", () => {
  assert.deepEqual(Object.keys(DATA3), Object.keys(WHERE_DATA));
  assert.equal(lists.length, 24);
  for (const [name, data] of Object.entries(DATA3)) for (const at of lists) {
    const s = screenOf(at, data), what = `${name}, ${placeHref(at)}`;
    if (s.kind === "rows") assert.ok(s.groups.some((g) => g.rows.length || g.failed || (at.view === "home" && (g.root && g.label || g.none))), what);
    else { assert.ok(s.title && !s.groups, what); if (s.kind !== "loading") assert.ok(s.act?.label && ["href", "again", "start"].filter((k) => k in s.act).length === 1, what); }
    if (!at.repo && !at.needs) assert.equal(s.kind, WHERE_DATA[name][at.view] ?? "rows", what);
  }
});

test("where: Home never says that nothing is there when it cannot know: it says Can't tell, with the server's reason", () => {
  const { home, backlogs } = DATA3["not known"], at = { view: "home", repo: null, group: "repo", needs: false }, one = DATA3.rows.home;
  assert.deepEqual([home.countKnown, home.warns], [false, ["gh failed"]]);
  const says = (over, data = { home, backlogs }) => { const s = screenOf({ ...at, ...over }, data); return [s.title, s.text, s.act.label]; };
  assert.deepEqual(says({}), ["Can't tell if an agent is at work.", "gh failed", "Try again"]);
  assert.deepEqual(says({ repo: "/r/b" }), ["Can't tell if an agent is at work in b.", "gh failed", "Try again"]);
  assert.deepEqual(says({ view: "done" }), ["Can't tell what was merged this week.", "gh failed", "Try again"]);
  // A linked machine that is not read: this one is known, so each text that says nothing is there names it, and a count has a plus.
  const far = DATA3["another machine cannot be read"], words = "Counts may leave out work of mini";
  assert.deepEqual(screenOf(at, far).groups.map((g) => g.idle), ["Idle on this machine", "Idle on this machine"]);
  assert.deepEqual(screenOf({ ...at, group: "status" }, far).groups.map((g) => g.none), ["Nothing on this machine needs you.", "No agent is working on this machine."]);
  const quiet = screenOf({ ...at, needs: true }, far);
  assert.deepEqual([quiet.kind, quiet.title], ["quiet", "Nothing on this machine needs you."]);
  assert.deepEqual([null, "/r/b"].map((repo) => screenOf({ ...at, view: "done", repo }, far)).map((s) => [s.kind, s.title]), [["nodone", "Nothing from this machine was merged this week."], ["nodone", "Nothing from this machine was merged in b this week."]]);
  assert.deepEqual([needsSay(0, far.home), countOf("home", null, far.home), countOf("done", null, far.home)], [["0+", words], 0, 0]);
  assert.deepEqual(["home", "done", "backlog"].map((view) => countSay(view, null, far.home, far.backlogs)), ["0+", "0+", countOf("backlog", null, far.home, far.backlogs)]);
  // A read of this machine that failed wins: the local texts, and no plus.
  const both = { backlogs: far.backlogs, home: { ...far.home, countKnown: false, warns: ["gh failed"] } };
  assert.deepEqual([says({}, both), says({ view: "done" }, both)], [["Can't tell if an agent is at work.", "gh failed", "Try again"], ["Can't tell what was merged this week.", "gh failed", "Try again"]]);
  assert.deepEqual([partial(both.home), needsSay(0, both.home), countSay("home", null, both.home)], [null, ["?", "Can't tell what needs you: gh failed"], null]);
  // Rows are there, and none of them waits: the rest may.
  const part = { ...one, countKnown: false, warns: ["gh failed"], lanes: one.lanes.map((l) => (l.key === "needs" ? { ...l, rows: [] } : l)) };
  assert.deepEqual(says({ needs: true }, { home: part }), ["Can't tell what needs you.", "gh failed", "Show all tracks"]);
  assert.deepEqual(screenOf({ ...at, group: "status" }, { home: part }).groups.map((g) => g.none ?? null), ["Can't tell: gh failed", "Can't tell: gh failed", null]);
  assert.deepEqual(screenOf(at, { home: part }).groups.map((g) => g.idle), ["Can't tell", "Can't tell"]);
  assert.deepEqual([countOf("home", "/r/b", part), countOf("done", "/r/b", part), countOf("home", null, part)], [null, null, 1]); // no number is better than a wrong 0
  assert.deepEqual([needsSay(0, part), needsSay(2, part), needsSay(0, one), needsSay(2, one)], [["?", "Can't tell what needs you: gh failed"], ["2+", "Can't tell if more needs you: gh failed"], ["0", null], ["2", null]]);
});

test("where: rows that are drawn before the first load ends say no zero and no \"nothing\"", () => {
  const { home } = DATA3.rows, at = { view: "home", repo: null, group: "status", needs: false }, early = { ...home, loaded: false, countKnown: false, warns: [], lanes: home.lanes.map((l) => (l.key === "needs" ? { ...l, rows: [] } : l)) };
  assert.deepEqual([needsSay(0, early), needsSay(2, early), needsSay(0, null)], [["?", "Can't tell what needs you: Home is still loading"], ["2+", "Can't tell if more needs you: Home is still loading"], ["0", null]]);
  assert.equal(needsSay(0, { ...early, warns: ["gh failed"] })[1], "Can't tell what needs you: gh failed");
  assert.equal(needsSay(0, { ...early, loaded: true })[1], "Can't tell what needs you: a read failed");
  assert.deepEqual(screenOf(at, { home: early }).groups.map((g) => g.none ?? null), ["Can't tell: Home is still loading", "Can't tell: Home is still loading", null]);
  assert.deepEqual(screenOf({ ...at, group: "repo" }, { home: early }).groups.map((g) => g.idle), ["Can't tell", "Can't tell"]);
  const quiet = screenOf({ ...at, needs: true }, { home: early });
  assert.deepEqual([quiet.title, quiet.text], ["Can't tell what needs you.", "Home is still loading"]);
  for (const view of ["home", "done"]) assert.equal(screenOf({ ...at, view }, { home: { ...early, lanes: [] } }).kind, "loading"); // with no rows it only loads
});

test("where: a repository whose issues could not be read is drawn with its name, never left out", () => {
  const { home, backlogs } = DATA3["one repository's issues failed"], at = { view: "backlog", repo: null, group: "repo", needs: false }, says = (b) => screenOf(at, { home, backlogs: b }).groups?.map((g) => [g.label, g.rows.length, !!g.failed]);
  assert.deepEqual(says(backlogs), [["a", 1, false], ["b", 0, true]]);
  assert.deepEqual(says({ "/r/a": nothing.backlogs["/r/a"], "/r/b": { ...nothing.backlogs["/r/b"], stale: true } }), [["b", 0, true]]); // also when the others have none
  assert.equal(screenOf({ ...at, repo: "/r/b" }, { home, backlogs }).title, "Home cannot read the issues of b.");
});

test("where: the empty states with a filter, and their words", () => {
  const says = (name, over) => { const s = screenOf({ view: "home", repo: null, group: "repo", needs: false, ...over }, DATA3[name]); return [s.kind, s.title, s.text ?? null, s.act?.label ?? null, s.link?.label ?? null]; };
  assert.deepEqual(screenOf({ view: "home", repo: "/r/b", group: "repo", needs: false }, DATA3.rows).groups.map((g) => [g.label, g.rows.length, g.idle]), [["b", 0, "Idle"]]);
  assert.deepEqual(screenOf({ view: "home", repo: null, group: "repo", needs: false }, DATA3["nothing to show"]).groups.map((g) => [g.label, g.rows.length, g.idle]), [["a", 0, "Idle"], ["b", 0, "Idle"]]);
  assert.deepEqual(says("rows", { view: "done", repo: "/r/b" }), ["nodone", "Nothing was merged in b this week.", "A track shows here after its change is merged and live.", "See what is running now", null]);
  assert.deepEqual(says("nothing to show", { view: "done" }).slice(0, 2), ["nodone", "Nothing was merged this week."]);
  assert.deepEqual(says("rows", { view: "backlog", repo: "/r/b" }), ["noissues", "No open issues in b.", "You can describe the work instead.", "Start work", "Open issues on GitHub"]);
  assert.deepEqual(says("nothing to show", { view: "backlog" }), ["noissues", "No open issues in any repo.", "You can describe the work instead.", "Start work", null]);
  assert.deepEqual(says("the engine is down", {}), ["engine", "Home can’t reach your agents.", "Check that Forge is running on this machine.", "Try again", null]);
  assert.deepEqual(says("the first read failed", {}), ["unreached", "Web Home does not answer.", "Home cannot read its data, so it cannot show what your agents are doing.", "Try again", null]);
  assert.deepEqual(says("no repositories", {}), ["norepos", "No repos found.", "Add a repo to see its issues and start work in Home.", "Add repo", null]);
  assert.deepEqual(says("the issues are loading", { view: "backlog" }).slice(0, 2), ["loading", "Loading issues"]);
  const { home, backlogs } = DATA3.rows, calm = { backlogs, home: { ...home, lanes: home.lanes.map((l) => (l.key === "needs" ? { ...l, rows: [] } : l)) } }, at = { view: "home", repo: null, group: "status", needs: false };
  assert.deepEqual([screenOf({ ...at, needs: true }, calm).title, screenOf({ ...at, needs: true }, calm).act.href], ["Nothing needs you.", "/?group=status"]);
  assert.deepEqual(screenOf(at, calm).groups.map((g) => [g.label, g.none ?? null]), [["Needs you", "Nothing needs you."], ["Working", "No agent is working."], ["Idle", null]]);
  const none = screenOf({ ...at, view: "backlog" }, { home, backlogs: { "/r/a": { ...backlogs["/r/a"], rows: [], invite: "No issue matches \"x\"" }, "/r/b": backlogs["/r/b"] } });
  assert.deepEqual([none.kind, none.title, none.act.label], ["nomatch", "No issue matches \"x\".", "Clear the search"]);
});

test("where: the count beside a view is the number of rows that its list shows for that filter, and the title names the filter", () => {
  for (const [name, data] of Object.entries(DATA3)) for (const at of lists.filter((x) => !x.needs)) {
    const s = screenOf(at, data), n = countOf(at.view, at.repo, data.home, data.backlogs), drawn = s.groups?.reduce((k, g) => k + g.rows.length, 0) ?? 0;
    if (n !== null) assert.equal(n, drawn, `${name}, ${placeHref(at)}`); else assert.ok(!drawn || s.groups.some((g) => g.failed));
  }
  const { home } = DATA3.rows, label = { null: "", "/r/a": " · a", "/r/b": " · b" };
  for (const at of lists) assert.equal(titleOf(at, home, 2), "(2) " + { home: "Home", backlog: "Backlog", done: "Done this week" }[at.view] + label[at.repo]);
  assert.deepEqual([headOf({ view: "backlog", repo: "/r/gone" }, home), headOf({ view: "backlog", repo: "/x/new" }, null)], [{ view: "Backlog", repo: null }, { view: "Backlog", repo: "new" }]); // a repository Home does not know filters nothing; before the data the address is believed
  const all = screenOf({ view: "home", repo: null, group: "repo", needs: true }, DATA3.rows);
  assert.ok(all.groups.flatMap((g) => g.rows).every(needsMe));
});

// --- Table 4: the Start work dialog ---
// GET /api/start's own answers, from the real server: two repositories, with the Herdr window open and closed (Forge is open in both, and has no Codex). /r/a has two issues, #7 and #9; its list is also there with #7 closed, with none, and not read (GitHub did not answer).
const SHAPES = { listed: [ISSUE, { ...ISSUE, number: 9, title: "Nine" }], closed: [{ ...ISSUE, number: 9, title: "Nine" }], empty: [], unread: null };
const offers = {};
for (const [machine, up] of [["open", () => true], ["closed", (how) => how === "forge"]]) for (const [issues, list] of Object.entries(SHAPES)) {
  const f = fakeCore({ up }); seed(f);
  f.core.repos = ["/r/a", "/r/b"].map((root) => ({ ...f.core.repos[0], root }));
  for (const [root, data] of [["/r/a", list], ["/r/b", []]]) f.store.set(f.core.issuesKey(null, root), { at: Date.now(), data });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
  for (const repo of ["/r/a", "/r/b", ""]) offers[machine + issues + repo] = JSON.parse((await app({ method: "GET", path: "/api/start", query: new URLSearchParams(repo ? { repo } : {}), form: new URLSearchParams(""), headers: {} })).body);
}
const DOORS = [{}, { repo: "/r/a" }, { repo: "/r/b" }, { repo: "/r/a", issue: "7" }], TEXT = "Fix it";
const SAYS = { place: "off", kind: "off", what: "That was started already." };
// The world as main.js keeps it: the address (params, null: closed), the pick, the last read of what is offered, the kept texts, localStorage's text, what the last start said, and the one start on its way.
// issues: which of SHAPES the list is now. slow: an answer of the server is a step of its own ("the choices come"), else it is there at once. refused: what a refusal does to the kept texts, nothing. keeps: makes the kept texts.
const world4 = (logic = {}) => ({ fill: startFill, choose: startChoose, refused: () => {}, slow: false, issues: "listed", ...logic, machine: "open", params: null, pick: null, data: null, drafts: (logic.keeps ?? startDrafts)(), saved: null, said: null, tap: null });
const read4 = (w) => { w.data = offers[w.machine + w.issues + (w.pick.repo ?? "")]; w.pick = w.fill(w.data, w.pick, w.saved); };
const choose4 = (name) => (w, value) => {
  const list = { place: w.data?.places, kind: startSays(w.data, w.pick).kinds }[name];
  if (list?.find((x) => x.key === value).off) return; // the browser's own rule: a choice that is off takes no tap
  // w.data is the same Start answer main.js passes to startChoose.
  const was = w.pick; Object.assign(w, w.choose(w, name, value)); w.pick = w.drafts.keep(w.params, w.pick, was);
  if (name === "repo") read4(w);
};
const RESULT4 = {
  ran: () => ({ ok: true, toast: toastOf({ done: { text: "Agent started in /w" } }), location: "/" }),
  refused: (field) => ({ ok: false, field, toast: toastOf({ done: { text: SAYS[field], bad: true } }) }),
  lost: () => unanswered(undefined),
};
const HOME4 = { page: "home", repo: undefined, path: undefined }, DIALOG = { page: "start", repo: undefined, path: undefined };
const answer4 = (how) => (w, field) => {
  const { tap } = w, there = w.params !== null && tap.there, now = there ? DIALOG : HOME4, result = RESULT4[how](field); w.tap = null;
  if (result.ok) w.drafts.ran(tap.params, tap.pick); else w.refused(w.drafts, tap);
  const next = answered(result, { at: DIALOG, now, openConfirm: null, own: null, route: { page: there ? "start" : "home", params: w.params ?? {} }, under: { page: "home", params: {} }, start: true, offScreen: !there });
  if (next.stays) { w.said = startSaid(result); if (!result.lost) read4(w); }
  if (next.go) close4(w);
};
// A dialog has one picture at most here. A picture is its key and its state, so each rule that compares two views sees one that is lost or that went to the wrong repository: a new one takes a key that no kept one has. Its id is made from its key.
const KEYS = ["k1", "k2"], id4 = (key) => "id-" + key, pics4 = (pick) => pick.pics.map((p) => p.key + ":" + p.state);
const view4 = (w) => {
  const s = w.pick && startSays(w.data, w.pick), at = s && w.data?.places?.find((p) => p.key === w.pick.place), list = w.data?.issues;
  const state = !w.params ? "closed" : w.tap ? "starting" : w.said ? (w.said.lost ? "lost" : "refused") : { load: "loading", issue: "issue-closed", what: "open-empty", place: "place-off", kind: "kind-off", up: "picture-up", bad: "picture-bad" }[s.need] ?? (s.need ? "need: " + s.need : "open-ready");
  return { state, machine: w.machine, issues: w.issues, loading: !!w.pick && !w.data, door: w.params && startKey(w.params), key: w.params && startKey(w.params, w.pick.repo), asks: !!w.pick && w.pick.repo === null, pick: w.pick && { repo: w.pick.repo, text: w.pick.text, issue: w.pick.issue, place: w.pick.place, kind: w.pick.kind, pics: pics4(w.pick) },
    // what the data itself says, worked out here and not by startSays
    given: !!w.pick && (w.pick.issue === null ? !!w.pick.text : !list || list.some((i) => i.number === w.pick.issue)), placeOff: at?.off ?? (at ? null : "none"), kindOff: at ? (at.kinds.find((k) => k.key === w.pick.kind)?.off ?? (at.kinds.some((k) => k.key === w.pick.kind) ? null : "missing")) : null,
    plates: s?.issues.map((i) => i.number) ?? [], plate: (s?.issues.includes(s.issue) && s.issue?.number) || null, // the issues that are drawn, and the one that is drawn as picked
    on: !!s && !s.need, label: s?.label ?? null, body: s && startBody(w.data, w.pick), sent: w.tap?.body ?? null, said: w.said?.field ?? null,
    texts: DOORS.map((d) => w.drafts.open(d).text), pics: DOORS.map((d) => pics4(w.drafts.open(d))), saved: w.saved };
};
const on4 = (v) => v.state !== "closed" && v.state !== "starting", read = (v) => on4(v) && !v.asks && !v.loading, place4 = (body) => (body.way === "sandboxed" ? "sandboxed" : body.how), blank = (v) => ({ ...v, said: null, saved: null });
const offIn = (machine, body) => { const p = offers[machine + "listed" + body.repo].places.find((x) => x.key === place4(body)); return p.off ? "place" : p.kinds.find((k) => k.key === body.agent).off ? "kind" : null; };
const kept4 = (a, b) => same([a.texts, a.pics], [b.texts, b.pics]); // what each dialog opens with is as before
const same4 = (keys) => (a, b) => keys.filter((k) => !same(a.pick[k], b.pick[k])).map((k) => k + " changed").join() || null;
// The place a dialog has to open with: the person's last one in that repository, else the server's (the terminal); when it is off, none.
const place4of = (v) => { const want = JSON.parse(v.saved ?? "{}")[v.pick.repo]?.place ?? "terminal"; return offers[v.machine + v.issues + v.pick.repo].places.find((p) => p.key === want).off ? null : want; };
const open4 = (w, p) => { w.params = p; w.pick = w.drafts.open(p); if (!w.slow) read4(w); }, close4 = (w) => Object.assign(w, { params: null, pick: null, data: null, said: null });
const opened4 = (b) => {
  if (b.asks || b.loading) return null;
  if (b.pick.place !== place4of(b)) return "a place was chosen for the person";
  const remembered = JSON.parse(b.saved ?? "{}")[b.pick.repo]?.kind;
  return b.pick.place && b.kindOff && (remembered !== b.pick.kind || b.on || b.body !== null) ? "it opened with a choice that is off" : null;
};
// The end of the upload comes from the server, so it can find the dialog closed or at another repository. to: the state of the picture after it.
const uploaded4 = (patch) => (w, key) => { w.drafts.uploaded(key, patch(key)); if (w.pick) w.pick = withPicture(w.pick, key, patch(key)); };
const picture4 = (to) => (a, b, key) => { const ended = (list) => list.map((p) => (p === key + ":up" ? key + ":" + to : p));
  return !same(b.pics, a.pics.map(ended)) ? "the kept picture is not " + to : !same(a.texts, b.texts) ? "a text changed" : !a.pick ? (b.pick ? "it opened" : null) : !same(b.pick.pics, ended(a.pick.pics)) ? "the picture is not " + to : same4(["repo", "text", "issue", "place", "kind"])(a, b); };
// The person adds or removes one. It is kept for the repository that is picked, which is then the last one too, so the dialog that names none (DOORS[0]) opens with it. Each other door has what it had.
const picked4 = (right) => (a, b) => { const mine = (d, i) => startKey(d) === b.key || (i === 0 && b.key === b.pick.repo);
  return !right(a, b.pick.pics) ? "it does not have those pictures" : !same(b.pics, a.pics.map((l, i) => (mine(DOORS[i], i) ? b.pick.pics : l))) ? "the pictures are not kept, or another dialog's changed" : !same(b.texts, a.texts.map((t, i) => (mine(DOORS[i], i) ? b.pick.text : t))) ? "a text changed" : same4(["repo", "text", "issue", "place", "kind"])(a, b); };
const STEPS4 = [
  { name: "open", params: DOORS, can: (v) => v.state === "closed" && !v.sent, apply: open4,
    post: (a, b, p) => (b.pick.text !== a.texts[DOORS.indexOf(p)] ? "the typed text is not there again" : !same(b.pick.pics, a.pics[DOORS.indexOf(p)]) ? "the pictures are not there again" : !b.asks && ((p.repo && b.pick.repo !== p.repo) || (p.issue && b.pick.issue !== 7)) ? "it is not what was tapped" : opened4(b)) },
  { name: "the choices come", params: [0], can: (v) => v.loading, apply: read4, post: (a, b) => (b.loading ? "it still loads" : same4(["repo", "text", "issue", "pics"])(a, b) ?? opened4(b)) },
  { name: "type", params: [TEXT, ""], can: on4, apply: choose4("text"), post: (a, b, p) => (b.pick.text !== p ? "not typed" : same4(["repo", "issue", "place", "kind", "pics"])(a, b)) },
  { name: "pick an issue", params: [7], can: (v, p) => on4(v) && v.plates.includes(p), apply: choose4("issue"), post: (a, b, p) => (b.pick.issue !== (a.pick.issue === p ? null : p) ? "not picked" : same4(["repo", "text", "place", "kind", "pics"])(a, b)) },
  { name: "pick a repo", params: ["/r/a", "/r/b"], can: on4, apply: choose4("repo"), post: (a, b, p) => {
    if (b.pick.repo !== p) return "not picked";
    if (a.pick.repo === p) return same4(["text", "pics"])(a, b);
    const to = DOORS.findIndex((d) => d.repo === p), own = a.texts[to] || a.pics[to].length > 0, was = DOORS.findIndex((d) => d.repo === a.pick.repo); // the text and the pictures go along, or that repository's own come and these stay with their repository
    return b.pick.text !== (own ? a.texts[to] : a.pick.text) ? "a text is gone" : !same(b.pick.pics, own ? a.pics[to] : a.pick.pics) ? "a picture is gone" : own && was >= 0 && !same([b.texts[was], b.pics[was]], [a.pick.text, a.pick.pics]) ? "the other repo's text or picture is gone" : b.pick.issue ? "the issue stayed" : opened4(b);
  } },
  { name: "pick a place", params: ["terminal", "forge", "sandboxed"], can: read, apply: choose4("place"), post: (a, b, p) => (b.pick.place !== p && b.pick.place !== a.pick.place ? "another one is picked" : same4(["repo", "text", "issue", "pics"])(a, b) || (a.pick.kind !== b.pick.kind && ((a.pick.place === "sandboxed") === (b.pick.place === "sandboxed") || JSON.parse(a.saved ?? "{}")[a.pick.repo]?.kind) ? "an explicit agent changed" : null)) },
  { name: "pick an agent", params: ["claude", "codex"], can: read, apply: choose4("kind"), post: same4(["repo", "text", "issue", "place", "pics"]) },
  { name: "add a picture", params: [0], can: (v) => on4(v) && !v.pick.pics.length, apply: (w) => { const used = DOORS.flatMap((d) => w.drafts.open(d).pics.map((p) => p.key)); choose4("pics")(w, [{ key: KEYS.find((k) => !used.includes(k)), name: "a.png", url: "blob:a", state: "up" }]); }, post: picked4((a, pics) => pics.length === 1 && KEYS.some((k) => pics[0] === k + ":up" && !a.pics.flat().join().includes(k))) },
  { name: "a picture is saved", params: KEYS, can: (v, p) => v.pics.flat().includes(p + ":up"), apply: uploaded4((key) => ({ state: "ok", id: id4(key) })), post: picture4("ok") },
  { name: "a picture is not saved", params: KEYS, can: (v, p) => v.pics.flat().includes(p + ":up"), apply: uploaded4(() => ({ state: "bad", why: "That is no picture." })), post: picture4("bad") },
  { name: "remove a picture", params: [0], can: (v) => on4(v) && v.pick.pics.length > 0, apply: (w) => choose4("pics")(w, []), post: picked4((a, pics) => !pics.length) },
  { name: "a place opens or closes", params: [0], apply: (w) => { w.machine = w.machine === "open" ? "closed" : "open"; }, post: (a, b) => (same({ ...a, machine: 0 }, { ...b, machine: 0 }) ? null : "it changed the dialog") },
  { name: "the picked issue closes", params: [0], can: (v) => ["listed", "unread"].includes(v.issues) && (v.pick?.issue === 7 || v.sent?.issue === 7), apply: (w) => { w.issues = "closed"; }, post: (a, b) => (same({ ...a, issues: 0 }, { ...b, issues: 0 }) ? null : "it changed the dialog") },
  { name: "press Start", params: [0], can: on4, pre: (v) => v.on, apply: (w) => { const body = startBody(w.data, w.pick); if (body) { w.said = null; w.tap = { body, params: w.params, pick: w.pick, there: true }; } },
    post: (a, b) => (b.state !== "starting" ? "it did not start" : !same(b.sent, a.body) || (b.sent.issue ?? null) !== a.plate ? "it sent something else than it showed" : null) },
  { name: "the answer: ran", params: [0], can: (v) => v.sent && !offIn(v.machine, v.sent), apply: answer4("ran"), post: (a, b) => (b.state !== "closed" ? "it is still open" : b.texts.includes(a.sent.title || a.sent.brief || null) && b.texts.filter(Boolean).length >= a.texts.filter(Boolean).length ? "its text is still kept" : a.sent.image && b.pics[DOORS.findIndex((d) => d.repo === a.sent.repo)].length ? "its pictures are still kept" : null) },
  { name: "the answer: refused", params: ["place", "kind", "what"], can: (v, p) => v.sent && (offIn(v.machine, v.sent) ?? "what") === p, apply: answer4("refused"), // the server refuses what is off on the machine now (start.test.js asks the real one)
    post: (a, b, p) => (!kept4(a, b) ? "a text or a picture is gone" : a.state === "closed" ? null : !same(a.pick, b.pick) ? "a value changed" : b.said !== p ? "it does not say what it is about" : null) },
  { name: "close, then open again", params: [0], can: (v) => v.state === "refused", apply: (w) => { const p = w.params.repo && w.params.repo !== w.pick.repo ? { repo: w.pick.repo } : w.params; close4(w); open4(w, p); }, post: (a, b) => (b.pick.text !== a.pick.text || !same(a.texts, b.texts) ? "the typed text is gone" : !same(b.pick.pics, a.pick.pics) || !kept4(a, b) ? "a picture is gone" : b.said ? "the old reason is still there" : opened4(b)) },
  { name: "the answer: lost", params: [0], can: (v) => !!v.sent, apply: answer4("lost"), post: (a, b) => (!kept4(a, b) || (a.state !== "closed" && !same(a.pick, b.pick)) ? "a value changed" : null) },
  { name: "close", params: [0], can: (v) => v.state !== "closed", pre: (v) => v.state !== "starting", apply: (w) => { if (!w.tap) close4(w); }, post: (a, b) => (kept4(a, b) ? null : "a text or a picture is gone") },
  { name: "go back", params: [0], can: (v) => v.state === "starting", apply: (w) => { w.tap.there = false; close4(w); }, post: (a, b) => (kept4(a, b) ? null : "a text or a picture is gone") },
];
const INVARIANTS4 = [
  { name: "the button is on only when there is something to do, the place and the agent that are picked are on, and each picture is saved", holds: (v) => v.state === "closed" || v.asks || v.on === (!v.loading && v.given && !v.placeOff && !v.kindOff && v.pick.pics.every((p) => p.endsWith(":ok"))) },
  { name: "with the button off nothing can be sent", holds: (v) => v.state === "closed" || v.on === (v.body !== null) },
  { name: "the button says Start or what is missing", holds: (v) => v.state === "closed" || (v.label === "Start") === (v.on || v.loading) },
  { name: "the picked issue is always drawn as picked", holds: (v) => v.state === "closed" || v.pick.issue === v.plate },
  { name: "the issue sent equals the issue plate shown, or none", holds: (v) => !v.body || (v.body.issue ?? null) === v.plate },
  { name: "the pictures that go out are the ones that are drawn", holds: (v) => !v.body || same(v.body.image ?? [], v.pick.pics.map((p) => id4(p.split(":")[0]))) },
  { name: "what goes out is the place and the agent that are drawn as picked", holds: (v) => !v.body || (place4(v.body) === v.pick.place && v.body.agent === v.pick.kind && v.body.repo === v.pick.repo) },
  { name: "a place or an agent that the dialog knows is off is never sent", holds: (v) => !v.body || (!v.placeOff && !v.kindOff) },
  { name: "the dialog without a repo asks for one", holds: (v) => !v.asks || v.label === "Pick a repo first" },
];
const LIVE4 = [
  { name: "a start on its way always ends", by: STEPS4.map((s) => s.name).filter((n) => n.startsWith("the answer")), from: (v) => !!v.sent, to: (v) => !v.sent },
  { name: "every open dialog can come to a start", by: ["the choices come", "type", "pick an issue", "pick a repo", "pick a place", "pick an agent", "remove a picture", "press Start"], from: on4, to: (v) => v.state === "starting" },
  { name: "the dialog can always be closed", by: ["close", ...STEPS4.map((s) => s.name).filter((n) => n.startsWith("the answer"))], from: () => true, to: (v) => v.state === "closed" },
];
// More than one walk, so that none has too many states: one repository with every place, agent and machine; two repositories with their own last choices; the picked issue with each shape of the list, while each answer takes its time; and the pictures, with nothing else that changes: in one repository, there again while the answer takes its time, and in two.
const NOPICS = { "add a picture": [], "a picture is saved": [], "a picture is not saved": [], "remove a picture": [] };
const ONE = { ...NOPICS, open: [DOORS[1], DOORS[3]], "pick a repo": [], "the picked issue closes": [] }, TWO = { ...NOPICS, open: [DOORS[0], DOORS[2]], type: [TEXT, "And that", ""], "pick an agent": [], "pick a place": ["terminal", "sandboxed"], "the picked issue closes": [], "a place opens or closes": [] };
const LIST = { ...NOPICS, open: [DOORS[1], DOORS[3]], "pick a repo": [], "pick an issue": [7, 9], "pick a place": [], "pick an agent": [], "a place opens or closes": [] };
const PICS = { open: [DOORS[1]], type: [TEXT, ""], "pick a repo": [], "pick an issue": [], "pick a place": [], "pick an agent": [], "a place opens or closes": [], "the picked issue closes": [] }, PICS2 = { ...PICS, open: [DOORS[1], DOORS[2]], "pick a repo": ["/r/a", "/r/b"] };
const walk4 = (part, logic, until) => walk({ init: () => world4(logic), view: view4, actions: STEPS4.map((s) => ({ ...s, params: part[s.name] ?? s.params })), invariants: INVARIANTS4, liveness: until ? [] : LIVE4, until });
const seen4 = [walk4(ONE), walk4(TWO), ...Object.keys(SHAPES).map((issues) => walk4(LIST, { issues, slow: true })), walk4(PICS), walk4(PICS, { slow: true }), walk4(PICS2)], nodes4 = seen4.flatMap((s) => [...s.nodes.values()]), edges4 = seen4.flatMap((s) => s.edges);

test("an unavailable remembered agent is kept and blocked on reopening", () => {
  const w = world4();
  open4(w, DOORS[1]);
  choose4("text")(w, TEXT);
  choose4("kind")(w, "codex");
  choose4("place")(w, "forge");
  close4(w); open4(w, DOORS[1]);
  const v = view4(w);
  assert.equal(v.state, "kind-off");
  assert.equal(v.pick.kind, "codex");
  assert.equal(opened4(v), null);
  assert.equal(opened4({ ...v, saved: JSON.stringify({ "/r/a": { place: "forge" } }) }), "it opened with a choice that is off");
  assert.equal(opened4({ ...v, on: true }), "it opened with a choice that is off");
  assert.equal(opened4({ ...v, body: {} }), "it opened with a choice that is off");
  w.data = { ...w.data, places: w.data.places.map((p) => ({ ...p, kinds: p.kinds.filter((k) => k.key !== "codex") })) };
  const missing = view4(w);
  assert.equal(missing.kindOff, "missing");
  assert.equal(missing.state, "kind-off");
  assert.equal(opened4(missing), null);
});

test("start work: no step breaks its rule, and every start that is on its way ends", () => assert.deepEqual(seen4.flatMap((s) => s.fails).slice(0, 5), []));

test("start work: the walk makes each step of the table and no other, from and to each state it lists", (t) => {
  t.diagnostic(`${nodes4.length} states, ${edges4.length} steps`);
  assert.deepEqual([...new Set(nodes4.map((n) => (n.view.asks && n.view.state.startsWith("need") ? "closed" : n.view.state)))].sort(), Object.keys(START_STATES).sort());
  const edges = edges4.filter((e) => !e.from.asks && !e.to.asks && !same(e.from, e.to)); // a step that is refused changes nothing: it is no step
  assert.deepEqual([...new Set(edges.map((e) => e.action))].sort(), START_STEPS.map(([n]) => n).sort());
  for (const [name, from, to] of START_STEPS) for (const [side, list] of [["from", from], ["to", to]])
    assert.deepEqual([...new Set(edges.filter((e) => e.action === name).map((e) => e[side].state))].sort(), [...list].sort(), name + ", " + side);
});

test("start work: the walk sees a defect: a dialog that opens with a last choice that is off, a choice that takes the text, a refusal that forgets it, an issue that closed and is dropped, typing that drops the pictures, and another repo whose own pictures do not come", () => {
  const fails = (part, logic, name, why) => {
    const until = fault(name, why);
    assert.ok(walk4(part, logic, until).fails.some(until), name);
  };
  const swaps = (data, pick, saved) => { const next = startFill(data, pick, saved); return next === pick || next.place ? next : { ...next, place: data.places.find((p) => !p.off).key }; };
  fails(ONE, { fill: swaps }, "postcondition: open", "a place was chosen for the person");
  const forgets = (at, name, value) => { const next = startChoose(at, name, value); return name === "place" ? { ...next, pick: { ...next.pick, text: "" } } : next; };
  fails(ONE, { choose: forgets }, "postcondition: pick a place", "text changed");
  fails(ONE, { refused: (drafts, tap) => drafts.ran(tap.params, tap.pick) }, "postcondition: close, then open again", "the typed text is gone");
  const drops = (data, pick, saved) => { const next = startFill(data, pick, saved); return data.issues && !data.issues.some((i) => i.number === next.issue) ? { ...next, issue: null } : next; };
  fails(LIST, { fill: drops }, "postcondition: the answer: refused", "a value changed");
  const loses = (at, name, value) => { const next = startChoose(at, name, value); return name === "text" ? { ...next, pick: { ...next.pick, pics: [] } } : next; };
  fails(PICS, { choose: loses }, "postcondition: type", "pics changed");
  const mixes = () => { const d = startDrafts(); return { ...d, keep(params, pick, was) { const next = d.keep(params, pick, was); return next === pick ? next : d.keep(params, { ...next, pics: pick.pics }); } }; };
  fails(PICS2, { keeps: mixes }, "postcondition: pick a repo", "a picture is gone");
});

// --- Table 5: an open track ---
// The world is what main.js keeps: the address, the last list, the window, the selected row and what the browser stores (disk). Each step calls the functions that main.js calls, in its order. "a" has a chat, "b" is Sandboxed and has none, "none" is a row with no track.
const PATHS5 = { a: "/w/a", b: "/w/b" }, name5 = (path) => Object.keys(PATHS5).find((k) => PATHS5[k] === path) ?? "none", text5 = (path) => "for " + path;
const world5 = (logic = {}) => ({ toPeek, chatShown, keep: true, ...logic, disk: new Map(), href: "/", under: "/", width: 1650, alive: { a: true, b: true }, saved: "a", focus: "list", acted: null, chat: null, asked: null, data: null, gone: false, form: null });
const typed5 = (w) => typedOf({ querySelectorAll: () => (w.form ? [w.form.form] : []) }, savedMap("k", () => ({ getItem: (k) => (w.keep ? w.disk.get(k) ?? null : null), setItem: (k, v) => w.disk.set(k, v) })));
const form5 = (path) => { const text = { name: "text", type: "text", value: "" }, form = { closest: (s) => (s === "[data-row]" ? null : form), getAttribute: () => "/reply", querySelectorAll: (s) => (s === "input[type=hidden]" ? [{ name: "card", value: "c" }, { name: "track", value: path }, { name: "tab", value: "x" }] : [text]) }; text.closest = () => form; return { text, form }; };
const route5 = (w) => routeOf(w.href), rows5 = (w) => [["a", w.alive.a], ["none", true], ["b", w.alive.b]].filter(([, on]) => on).map(([key]) => ({ key, path: PATHS5[key] ?? null, lane: "flight" }));
// GET /api/track's answer, and the draw after it.
const read5 = (w) => {
  let o = openOf(route5(w)); const there = !!o?.path && w.alive[name5(o.path)];
  if (there && o.tab === undefined) { w.href = hrefOf(toTab(route5(w), name5(o.path) === "a" ? "chat" : "overview")); o = openOf(route5(w)); }
  w.gone = !!o?.path && !there;
  w.data = there ? { place: { repo: "/r", track: o.path, tab: o.tab }, chat: name5(o.path) === "a" ? { id: "s1" } : null, pane: { kind: o.tab === "chat" ? "chat" : "doc" } } : null;
  w.chat = w.chatShown(w.chat, w.data);
  w.asked = there && (o.tab === "chat" || w.asked === o.path) ? o.path : null; // the track whose chat tab was shown since it opened, worked out here and not by chatShown
  w.form = there && o.tab !== "chat" ? form5(o.path) : null; // the chat's own box is chat.js's
  typed5(w).draw();
  if (!w.form) w.focus = "list";
};
const go5 = (w, route) => { if (!route) return; w.href = hrefOf(route); w.under = underOf(route5(w), w.under); read5(w); };
const sel5 = (w) => { const rows = rows5(w), key = selectedOf(rows, route5(w), w.saved); return rows.some((r) => r.key === key) ? key : null; };
const key5 = (key) => (w) => {
  const was = w.acted; w.acted = null;
  const rows = rows5(w), r = homeKey(key, rows, sel5(w), { typing: w.focus === "field", inside: w.focus === "pane", reading: w.focus === "pane", track: !!openOf(route5(w)) });
  if (r?.act === "leave") w.focus = "list";
  if (r?.act === "close") go5(w, toClosed(route5(w), w.under));
  if (r?.act === "peek") { const to = toggled(route5(w), rows.find((x) => x.key === sel5(w))?.path); if (to) go5(w, to); else w.acted = was; }
  if (r?.act === "run") w.acted = sel5(w);
  if (r?.cur) { w.saved = r.cur; w.focus = "list"; if (openOf(route5(w))) go5(w, w.toPeek(route5(w), rows.find((x) => x.key === r.cur).path)); }
};
const place5 = (w) => { const route = route5(w), o = openOf(route); return { where: frameOf(route, w.width), track: o && name5(o.path), tab: o && o.tab, screen: o && trackScreen({ path: o.path, data: w.data, gone: w.gone }).kind, repo: placeOf(listRoute(w.under)).repo }; };
const load5 = (w) => { const n = { ...w, chat: null, asked: null, focus: "list", acted: null, form: null, data: null, gone: false }; n.under = underOf(route5(n), n.under); read5(n); return n; }; // what a reload makes of the address and of what the browser stores
const kept5 = (w) => Object.values(PATHS5).filter((path) => { const at = { ...w, form: form5(path) }; typed5(at).draw(); return at.form.text.value; }).map(name5).join("");
const view5 = (w) => { const p = place5(w), o = openOf(route5(w)), n = load5(w); return { ...p, wide: w.width >= PEEK_MIN, focus: w.focus, typed: kept5(w), sel: sel5(w), acted: w.acted, asked: w.asked, stream: [streamOf({ home: {}, track: w.data }) && "page", w.chat && "chat"].filter(Boolean).join("+"),
  alive: Object.keys(w.alive).filter((k) => w.alive[k]).join(""), again: same(place5(n), p) && kept5(n) === kept5(w) && sel5(n) === sel5(w), field: w.form ? w.form.text.value === (kept5(w).includes(name5(o.path)) ? text5(o.path) : "") : null }; };
const listed = (v) => v.where !== "page", shown5 = (v) => v.screen === "track", nav = (f) => (w, p) => { w.acted = null; go5(w, f(route5(w), p, w)); };
const STEPS5 = [
  { name: "Space", params: [0], can: listed, pre: (v) => v.focus === "list" && (v.track !== null || !["none", null].includes(v.sel)), apply: key5(" "), wants: (a, b) => (a.track ? b.track === null : b.track === a.sel && b.tab === (b.track === "a" ? "chat" : "overview")) },
  { name: "click a title", params: ["a", "b"], can: (v, p) => listed(v) && v.alive.includes(p), apply: (w, p) => { w.acted = null; w.saved = p; w.focus = "list"; go5(w, w.toPeek(route5(w), PATHS5[p])); }, wants: (a, b, p) => b.track === p && b.sel === p && (!a.tab || b.tab === a.tab) },
  { name: "j or k", params: ["j", "k"], can: listed, pre: (v) => v.focus !== "field", apply: (w, p) => key5(p)(w), wants: (a, b) => !!a.track === !!b.track && (!b.track || b.track === b.sel) },
  { name: "an arrow key", params: ["ArrowDown", "End"], can: listed, pre: (v) => v.focus === "list", apply: (w, p) => key5(p)(w), wants: (a, b) => !!a.track === !!b.track && (!b.track || b.track === b.sel) },
  { name: "click in the track", params: [0], can: (v) => shown5(v) && v.tab !== "chat", apply: (w) => { w.acted = null; w.focus = "pane"; }, wants: (a, b) => b.focus === "pane" },
  { name: "Enter", params: [0], can: listed, apply: key5("Enter"), wants: (a, b) => b.acted === (a.focus === "list" ? a.sel : null) },
  { name: "Escape", params: [0], apply: key5("Escape"), wants: (a, b) => (a.focus === "field" ? b.focus === "list" && b.track === a.track : b.track === null) },
  { name: "open the full page", params: [0], can: (v) => v.where === "peek" && v.track !== "none", apply: nav(toFull), wants: (a, b) => b.where === "page" },
  { name: "the way back", params: [0], can: (v) => v.where === "page", apply: nav((r, _, w) => toClosed(r, w.under)), wants: (a, b) => b.where === "list" },
  { name: "pick a tab", params: TRACK.tab.filter(Boolean), can: shown5, apply: nav(toTab), wants: (a, b, p) => b.tab === p },
  { name: "pick a repository", params: [null, "/r"], can: listed, apply: nav((r, p) => routeOf(placeHref(toRepo(placeOf(r), p)))), wants: (a, b, p) => b.repo === p },
  { name: "resize", params: [1650, PEEK_MIN, PEEK_MIN - 1, 390], apply: (w, p) => { w.acted = null; w.width = p; }, wants: (a, b, p) => b.wide === p >= PEEK_MIN },
  { name: "reload", params: [0], apply: (w) => Object.assign(w, load5(w)), wants: () => true },
  { name: "the track goes", params: ["a", "b"], can: (v, p) => v.alive.includes(p), apply: (w, p) => { w.acted = null; w.alive = { ...w.alive, [p]: false }; read5(w); }, wants: (a, b, p) => a.track !== p || b.screen === "gone" },
  { name: "the track comes back", params: ["a", "b"], can: (v, p) => !v.alive.includes(p), apply: (w, p) => { w.acted = null; w.alive = { ...w.alive, [p]: true }; read5(w); }, wants: (a, b, p) => a.track !== p || b.screen === "track" },
  { name: "new data arrives", params: [0], apply: (w) => { w.acted = null; read5(w); }, wants: () => true },
  { name: "type", params: [0], can: (v) => shown5(v) && v.tab !== "chat", apply: (w) => { w.acted = null; w.focus = "field"; w.form.text.value = text5(openOf(route5(w)).path); typed5(w).note(w.form.text); }, wants: (a, b) => b.typed.includes(a.track) && b.focus === "field" },
  { name: "send", params: [0], can: (v) => v.focus === "field" && v.typed.includes(v.track), apply: (w) => { w.acted = null; typed5(w).forget(formName(w.form.form), sentOf(w.form.form)); w.form.text.value = ""; w.focus = "list"; }, wants: (a, b) => !b.typed.includes(a.track) },
].map((s) => ({ ...s, post: (a, b, p) => { const can = [...TRACK_STEPS.find(([n]) => n === s.name)[1], "alive", "again", "field", "asked", ...(b.acted === null ? ["acted"] : [])], bad = Object.keys(a).filter((k) => !same(a[k], b[k]) && !can.includes(k)); return bad.length ? "it changed " + bad : s.wants(a, b, p) ? null : "it did not do it"; } }));
const INVARIANTS5 = [
  { name: "a value is one of the table's", holds: (v) => Object.entries(TRACK).every(([k, list]) => list.includes(v[k])) },
  { name: "the address alone gives the same place again, and the kept texts are there", holds: (v) => v.again },
  { name: "a chat stream only for the open track, and only when that track has a chat", holds: (v) => v.stream === "page" || (v.track === "a" && v.screen === "track") },
  { name: "no chat stream before the chat tab was shown", holds: (v) => v.stream === "page" || !!v.asked },
  { name: "the open chat tab has its stream", holds: (v) => !(v.track === "a" && v.screen === "track" && v.tab === "chat") || v.stream === "page+chat" },
  { name: "something stands where the track is drawn, and never a track that is gone", holds: (v) => (v.where === "list") === (v.screen === null) && (v.screen !== "track" || v.alive.includes(v.track)) },
  { name: "the text field has its own track's text", holds: (v) => v.field !== false },
  { name: "the row of the open track is the selected one", holds: (v) => !["a", "b"].includes(v.track) || !v.alive.includes(v.track) || v.sel === v.track },
  { name: "beside the list only where the list keeps its width", holds: (v) => v.where !== "peek" || v.wide },
];
const LIVE5 = [{ name: "the list can always be reached with Escape alone", by: ["Escape"], from: () => true, to: (v) => v.where === "list" }, { name: "and with the way back from every page", by: ["the way back"], from: (v) => v.where === "page", to: (v) => v.where === "list" }];
const walk5 = (logic, until) => walk({ init: () => world5(logic), view: view5, actions: STEPS5, invariants: INVARIANTS5, liveness: until ? [] : LIVE5, until });
const seen5 = walk5();

test("an open track: no step breaks its rule, and there is always a way back", () => assert.deepEqual(seen5.fails.slice(0, 5), []));

test("an open track: the walk makes each step of the table and no other, and reaches each value", (t) => {
  t.diagnostic(`${seen5.nodes.size} states, ${seen5.edges.length} steps`);
  assert.deepEqual([...new Set(seen5.edges.map((e) => e.action))].sort(), TRACK_STEPS.map(([n]) => n).sort());
  for (const [k, list] of Object.entries(TRACK)) assert.deepEqual(list.filter((x) => ![...seen5.nodes.values()].some((n) => n.view[k] === x)), [], k);
});

test("an open track: the walk sees a defect: a peek that forgets its tab, a text that only the page's memory has, and a chat that is mounted before its tab was shown", () => {
  const fails = (logic, name, why) => {
    const until = fault(name, why);
    assert.ok(walk5(logic, until).fails.some(until), name);
  };
  fails({ toPeek: (r, path) => toPeek(toTab(r, undefined), path) }, "postcondition: j or k", "it changed tab");
  fails({ keep: false }, "the text field has its own track's text");
  fails({ chatShown: (_, d) => (d?.chat ? "s1" : null) }, "no chat stream before the chat tab was shown");
});

test("table 5: the selected row is the open track's; with that row gone, or filtered away, none is", () => {
  const rows = [{ key: "a", path: "/w/a" }, { key: "b", path: null }], on = (href) => selectedOf(rows, routeOf(href), "b");
  assert.deepEqual([on("/"), on("/?peek=%2Fw%2Fa"), on("/?peek=%2Fw%2Fgone"), on("/?peek=")], ["b", "a", "", "b"]);
});
