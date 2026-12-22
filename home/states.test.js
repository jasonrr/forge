// Home's UI state map (states.js), walked with Home's own code. A known difference is a `todo`: it shows in the output and fails no run.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runs, tracks, homeRow, statusOf, toneOf, toastOf, trackState } from "./model.js";
import { TONES } from "./design.js";
import { tapsOf } from "./app/taps.js";
import { answered, unanswered } from "./app/logic.js";
import { STATUSES, ROW_STATUS, MODIFIERS, DIFFERS, TAP_STATES, TAP_STEPS } from "./states.js";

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

for (const r of rows) test(`row status: ${nameOf(r)} is ${r.status}`, () => assert.equal(said(trackOf(r.kind, r.row, {}, r.own)), r.status));

for (const m of MODIFIERS) test(`row status: ${m.name}`, () => {
  assert.ok(takes(m).length);
  for (const r of takes(m)) assert.equal(said(trackOf(r.kind, r.row, m, r.own)), made(m, r), nameOf(r));
});

test("row status: the statuses are the ones Home gives, and each has a tone of design.js", () => {
  const none = tracks({ worktrees: [{ path: PATH, branch: "feat/ring", main: false }], prs: [], agents: [], now: NOW, root: "/r", nwo: "me/r" })[0]; // a track with no run
  assert.equal(said(none), "hold/idle");
  const given = [said(none), ...rows.map((r) => r.status), ...MODIFIERS.flatMap((m) => takes(m).map((r) => made(m, r)))];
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
  assert.deepEqual(says("full-access", "idle", "nobody"), ["Nobody is working", "Nobody is working"]);
  for (const [kind, state] of [["full-access", "idle"], ["full-access", "merged"], ["sandboxed", "merged"], ["sandboxed", "recommended"]]) assert.notEqual(homeRow("flight", of(kind, state, "nobody"), NOW).icon, "loader", kind + " " + state);
  assert.equal(homeRow("flight", of("full-access", "working", "session"), NOW).icon, "loader");
});

// --- Table 2: a tap's life ---
// Visits every state that a model can reach, breadth first. A world holds real objects that cannot be copied, so each state is made again from its steps.
// actions: { name, params, can?, pre?, apply, post? }. can false: it cannot happen there, and is not tried. pre false: it is tried, and must change nothing.
// post gives what is wrong, or null. liveness: { name, by, from, to }: from each state with from, the actions named in by must be able to reach one with to.
function walk({ init, view, actions, invariants, liveness }) {
  const first = view(init()), nodes = new Map([[JSON.stringify(first), { view: first, steps: [], next: [] }]]), edges = [], fails = [];
  const fail = (name, steps, why) => fails.push({ name, why, steps: steps.map(([a, p]) => a.name + " " + JSON.stringify(p)) });
  for (const node of nodes.values()) { // the Map grows while it is read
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

// The page of plain objects of app.test.js: what taps.js reads of a form and its buttons.
const button = (label, { name = "", value = "", off = false } = {}) => { const b = { name, value, disabled: off, isConnected: true, firstChild: { nodeType: 3, data: label }, classes: new Set(), attrs: {},
  classList: { add: (c) => b.classes.add(c), remove: (c) => b.classes.delete(c) }, setAttribute: (k, v) => { b.attrs[k] = v; }, removeAttribute: (k) => { delete b.attrs[k]; } }; return b; };
const formOf = ({ row, action, hidden }, buttons) => ({ buttons, closest: () => (row === null ? null : { dataset: { row } }), getAttribute: () => action,
  querySelectorAll: (sel) => (sel.startsWith("input") ? Object.entries(hidden).map(([name, value]) => ({ name, value })) : sel.includes(":not(:disabled)") ? buttons.filter((b) => !b.disabled) : buttons) });

// The same form of two rows, with the same buttons, and the confirm that an answer to one of them opens. The third button is off before any tap.
const CHOICES = [["Merge", { name: "pick", value: "Merge" }], ["Send back", { name: "pick", value: "Send back" }], ["Later", { name: "pick", value: "Later", off: true }]];
const FORMS = {
  A: { row: "r1", action: "/answer", hidden: { id: "q1" }, buttons: CHOICES },
  B: { row: "r2", action: "/answer", hidden: { id: "q2" }, buttons: CHOICES },
  confirm: { row: null, action: "/answer", hidden: { id: "q1", yes: "1" }, buttons: [["Merge", {}]] },
};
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
const gone = (w, f) => { for (const b of w.on[f]?.buttons ?? []) b.isConnected = false; delete w.on[f]; };
const draw = (w, f) => { gone(w, f); w.on[f] = formOf(FORMS[f], FORMS[f].buttons.map(([label, more], i) => button(i ? label : w.labels[f], more))); w.taps.draw(); };
const press = (w, [f, i]) => {
  const form = w.on[f], by = form.buttons[i], me = w.form[f];
  if (by.disabled) return; // the browser's own rule: a button that is off submits nothing, by a click or by Enter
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
    buttons: w.on[f]?.buttons.map((b) => ({ text: b.firstChild.data, off: b.disabled, going: b.classes.has("going"), busy: b.attrs["aria-busy"] ?? null })) ?? null }];
})) });
const pending = (v, f) => v.forms[f].taps.length > 0, shown = (v, f) => v.forms[f].buttons !== null;
const free = (v, f) => (f === "confirm" ? v.confirm !== null : v.confirm === null); // the confirm is modal: under it nothing is pressed
const drawn = (v, f) => FORMS[f].buttons.map(([label, { off = false }], i) => ({ text: i ? label : v.forms[f].label, off, going: false, busy: null })); // the form with no tap
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const others = (a, b, f) => names.filter((x) => x !== f).every((x) => same(a.forms[x], b.forms[x])); // the other forms are as they were
const to = (state) => (_, b, f) => (b.forms[f].state === state ? null : "it is " + b.forms[f].state);
const all = (...checks) => (a, b, p) => checks.map((c) => c(a, b, p)).find(Boolean) ?? null;
const onlyOf = (f, a, b) => (others(a, b, f) ? null : "it changed another form");
const settled = (kind, title) => all(to(kind), (a, b, f) => (pending(b, f) ? "the tap still runs" : !same(b.forms[f].toast, title) ? "the toast says " + b.forms[f].toast
  : b.here !== a.here ? "the place changed" : f === "confirm" ? (b.confirm === null && b.forms[a.confirm].state === "idle" ? null : "the confirm stays open") : b.confirm !== a.confirm ? "the confirm changed" : onlyOf(f, a, b)));
const late = (v) => !v.here || v.confirm !== null; // an answer that asks first can open no confirm

const ACTIONS = [
  { name: "press", params: [["A", 0], ["A", 1], ["A", 2], ["B", 0], ["confirm", 0]], can: (v, [f]) => shown(v, f) && !pending(v, f) && free(v, f), pre: (v, [f, i]) => !FORMS[f].buttons[i][1].off, apply: press,
    post: (a, b, [f, i]) => { const word = WORDS[a.forms[f].buttons[i].text]; return to("pressed")(a, b, f) ?? (b.forms[f].buttons[i].text !== word ? `the button says ${b.forms[f].buttons[i].text}, not ${word}` : onlyOf(f, a, b)); } },
  { name: "press again", params: [["A", 0], ["A", 1], ["A", 2], ["B", 0], ["confirm", 0]], can: (v, [f]) => shown(v, f) && pending(v, f) && free(v, f), pre: () => false, apply: press },
  { name: "a step of this tap", params: names, can: pending, apply: (w, f) => { const t = w.form[f].taps[0]; t.step = "Step of " + f + "…"; w.form[f].state = "step"; w.taps.step(t.id, t.step); },
    post: all(to("step"), (a, b, f) => onlyOf(f, a, b)) },
  { name: "a step of another tap", params: names, pre: () => false, apply: (w) => w.taps.step("another page's", "Step of another page…") },
  { name: "a step after the answer", params: names, can: (v, f) => !pending(v, f), pre: () => false, apply: (w, f) => w.taps.step(w.form[f].last ?? "none", "Late step…") },
  { name: "the label is drawn", params: ["A"], can: shown, apply: (w, f) => { w.labels[f] = w.labels[f] === "Merge" ? "Merge PR #7" : "Merge"; w.on[f].buttons[0].firstChild.data = w.labels[f]; w.taps.draw(); },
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
  { name: "invariant: a form with a tap on its way has every button off", holds: each((x) => !x.taps.length || (x.buttons ?? []).every((b) => b.off)) },
  { name: "invariant: the pressed button says its doing-word or the step of its own tap, and no other button changes", holds: each((x, v, f) => !x.taps.length || !x.buttons || x.buttons.every((b, i) => { const [t] = x.taps, me = i === t.by;
    return b.text === (me ? t.step ?? t.word : drawn(v, f)[i].text) && b.going === me && b.busy === (me ? "true" : null); })) },
  { name: "invariant: a form with no tap on its way is as Home drew it", holds: each((x, v, f) => x.taps.length || !x.buttons || same(x.buttons, drawn(v, f))) }, // the postcondition of each answer: every button the tap turned off is as it was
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

{
  const w = page();
  press(w, ["A", 0]);
  w.on.A.buttons[1].disabled = true; // new data: Preact turns "Send back" off while the tap runs
  answer("refused")(w, "A");
  known("a tap: a button that Home turned off while the tap ran stays off after the answer", "issue #853", () => assert.equal(w.on.A.buttons[1].disabled, true));
}
