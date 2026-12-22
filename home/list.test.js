// The list views: the rules of a row (logic.js) and what the components draw (views.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { buttonOf, iconOf, phaseWord, whereOf, ago, traceOf, startOff, screenOf, talliesOf, rowsOf } from "./app/logic.js";
import { ICONS } from "./app/icons.js";
import { askFor } from "./page.js";

const T = (group, sub = null, over = {}) => ({ repo: { root: "/r/a", label: "a", icon: "hammer" }, branch: "feat/x", status: { group, sub }, title: "X", line: "it waits", phase: null, plan: null, issue: null, runs: { where: null, model: null }, pr: null, last: null, activity: null, ...over });
const ROW = (t, over = {}) => ({ key: "run::x", lane: "needs", root: "/r/a", title: "X", href: "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx", url: null, urlLabel: "Open on GitHub", dense: false, ref: "", meta: "", icon: "circle", tone: null, card: { tone: "you", label: "Needs you", text: "", facts: [] }, deliveries: [], acts: [], ask: null, t, ...over });
const Q = (over = {}) => ({ id: "q1", kind: "build", caption: "Review", tool: null, note: null, permission: null, typed: null, cleanup: null, questions: [{ html: "<p>Go?</p>", multi: false, choices: [{ label: "Merge", hint: "", rec: true, disabled: false, ...((over.kind ?? "build") === "build" ? { merge: true } : {}) }, { label: "Send back", hint: "", rec: false, disabled: false }] }], ...over });
const NEXT = { label: "Start", post: "/next", fields: { key: "k", repo: "/r/a", step: "Start" }, pick: true }, STOP = { label: "Stop", post: "/stop", fields: { card: "c" }, nokey: true };

test("buttonOf: a tap that needs no reading is the button itself, and the rest stands behind it", () => {
  const of = (sub, over) => { const { button: b, more } = buttonOf(ROW(T("needs", sub), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
  assert.deepEqual(buttonOf(ROW(T("needs", "merge"), { ask: { requests: [Q()] } }), "/r/a"), { button: { kind: "post", label: "Merge", action: "/answer", fields: { id: "q1", repo: "/r/a" }, name: "pick", value: "Merge" }, more: true });
  const off = Q(); off.questions[0].choices[0].disabled = true;
  assert.deepEqual(of("merge", { ask: { requests: [off] } }), ["open", "Answer…", false]); // the choice that is recommended cannot run now
  const release = Q({ kind: "question", questions: [{ html: "x", multi: false, choices: [{ label: "Release now", rec: false, disabled: false, href: "http://127.0.0.1:8803/release?id=q1" }, { label: "Don't release", disabled: false }] }] });
  assert.deepEqual(buttonOf(ROW(T("needs", "release"), { ask: { requests: [release] } })).button, { kind: "link", label: "Release now", href: "http://127.0.0.1:8803/release?id=q1" }); // the release code is asked on its own page
  assert.deepEqual(of("review", { ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), ["link", "Review", true]);
  assert.equal(buttonOf(ROW(T("needs", "review"))).button.href, "/track?repo=%2Fr%2Fa&path=%2Fw%2Fx&tab=pr");
});

test("buttonOf: of the server's own requests, only a recommended merge acts at once; each other recommendation is read first", () => {
  const LABEL = { merge: "Merge PR #7", "send-back": "Send back with this feedback", nothing: "Leave PR open", approve: "Approve the design", revise: "Send back…" };
  const ask = (kind, actions, recommended, over = {}) => askFor("needs", { requests: [{ id: "q1", kind, questions: [{ text: "Go?" }], actions, recommended, choices: [actions.map((a) => LABEL[a])], ...over }] }, "/r/a", "http://rel");
  const of = (a) => { const { button: b } = buttonOf(ROW(T("needs", "merge"), { ask: a }), "/r/a"); return [b.kind, b.label, b.value ?? null]; }, BUILD = ["merge", "send-back", "nothing"];
  assert.deepEqual(ask("build", BUILD, "merge").requests[0].questions[0].choices.map((c) => c.merge ?? "no key"), [true, "no key", "no key"]);
  assert.ok(ask("design", ["merge", "revise"], "merge").requests[0].questions[0].choices.every((c) => !("merge" in c))); // only a build request merges
  assert.deepEqual(of(ask("build", BUILD, "merge")), ["post", "Merge PR #7", "Merge PR #7"]);
  assert.deepEqual(of(ask("build", ["send-back", "merge", "nothing"], "send-back")), ["open", "Answer…", null]); // the person has not seen the feedback
  assert.deepEqual(of(ask("build", BUILD, "nothing")), ["open", "Answer…", null]);
  assert.deepEqual(of(ask("build", BUILD, null)), ["open", "Answer…", null]);
  assert.deepEqual(of(ask("build", BUILD, "merge", { unready: { label: "Merge PR #7", why: "CI runs" } })), ["open", "Answer…", null]);
  assert.deepEqual(of(ask("design", ["approve", "revise"], "approve")), ["open", "Answer…", null]);
  const release = (choices) => ask("question", [], null, { choices: [choices], release: { branch: "production" } });
  assert.deepEqual(of(release(["Release now", "Don't release"])), ["link", "Release now", null]);
  assert.deepEqual(of(release(["Roll back", "Record it", "Dismiss it"])), ["open", "Answer…", null]); // what went wrong is read first
});

test("buttonOf: a question or a command is read before it is answered, so its button opens the row", () => {
  const of = (ask, over = {}) => { const { button: b, more } = buttonOf(ROW(T("needs", "answer"), { ask, ...over }), "/r/a"); return [b?.kind, b?.label, more]; };
  assert.deepEqual(of({ requests: [Q({ kind: "question" })] }), ["open", "Answer…", false]);
  assert.deepEqual(of({ requests: [Q(), Q({ id: "q2" })] }), ["open", "Answer…", false]);
  assert.deepEqual(of({ requests: [Q({ kind: "cleanup" })] }), ["open", "Answer…", false]);
  assert.deepEqual(of({ requests: [Q({ kind: "permission", permission: { command: "rm x", why: null }, questions: [] })] }), ["open", "Allow…", false]);
  assert.deepEqual(of({ approve: { card: "c", id: "s1", text: "ls" } }), ["open", "Allow…", false]);
  assert.deepEqual(of({ reply: { card: "c", expectAsk: "a1", questions: [{ text: "A?", options: [] }] } }), ["open", "Answer…", false]);
  assert.deepEqual(of({ reply: { card: "c", expectAsk: "", questions: [] } }, { acts: [NEXT] }), ["open", "Reply", false]);
  assert.deepEqual(of({ noReply: { card: "c", why: "Its session ended." } }), ["off", "Reply", true]);
  assert.deepEqual(of(null, { acts: [{ label: "Done", post: "/activated", fields: {}, nokey: true }] }), ["open", "Open", false]); // never the button that Enter must not press
});

test("buttonOf: a row that nobody waits for has its next step or none, and Stop, Archive, Try again and a Reply stand behind it", () => {
  const of = (group, over) => { const { button: b, more } = buttonOf(ROW(T(group), over), "/r/a"); return [b?.kind ?? null, b?.label ?? null, more]; };
  assert.deepEqual(of("idle", { acts: [NEXT] }), ["post", "Start", true]); // more: the agent menu
  assert.deepEqual(buttonOf(ROW(T("idle"), { acts: [{ label: "Open agent", focus: { key: "k", repo: "/q" } }] }), "/r/a").button, { kind: "post", label: "Open agent", action: "/focus", fields: { key: "k", repo: "/q" } });
  assert.deepEqual(of("idle", { acts: [{ label: "Start", cls: "btn", href: "/start?issue=7" }] }), ["link", "Start", false]);
  assert.deepEqual(of("work", { acts: [STOP], ask: { reply: { card: "c", expectAsk: "", questions: [] } } }), [null, null, true]);
  assert.deepEqual(of("work", { acts: [{ label: "Started", done: true }] }), [null, null, false]);
  assert.deepEqual(of("stuck", { acts: [{ label: "Try again", post: "/retry", fields: {} }, { label: "Archive", post: "/archive", fields: {} }] }), ["open", "Open", false]);
  assert.deepEqual(of("work", { deliveries: ["Not delivered"] }), [null, null, true]);
});

test("a row's small texts: the phase in one word, where it runs, and how long ago", () => {
  assert.deepEqual(["Designing", "Planning", "Building", "Debugging", "Reviewing", "Merging", "Merged", "Release", "Live"].map((word) => phaseWord({ at: 0, word })), ["Design", "Plan", "Build", "Debug", "Review", "Merge", "Merged", "Release", "Live"]);
  assert.equal(phaseWord(null), "");
  assert.deepEqual([whereOf({ runs: { where: "forge", model: "opus" } }), whereOf({ runs: { where: null, model: null } })], [{ place: "Forge", model: "opus" }, { place: "", model: "" }]);
  const now = 1e12, min = 60000;
  assert.deepEqual([null, now, now - 59 * min, now - 60 * min, now - 23 * 60 * min, now - 49 * 60 * min].map((t) => ago(t, now)), ["", "now", "59m", "1h", "23h", "2d"]);
});

test("traceOf: 24 buckets as bars, a cross for a failed tool, a tick for a commit, yellow where the run waited; no activity is a quiet line", () => {
  const zero = () => Array(24).fill(0), a = { step: 300, end: 0, tools: zero(), failed: zero(), waiting: zero(), commits: zero() }, count = (t, k) => (Object.fromEntries(t.paths)[k]?.match(/M/g) ?? []).length;
  const none = traceOf(null);
  assert.deepEqual([none.width, none.paths.map(([k]) => k), count(none, "base")], [72, ["base"], 24]);
  a.tools[4] = 9; a.tools[6] = 1; a.failed[4] = 1; a.commits[6] = 2; a.waiting[7] = 300; a.waiting[8] = 300; a.waiting[9] = 20;
  const one = traceOf(a), two = traceOf(a, 2);
  assert.deepEqual(["base", "work", "quiet", "wait", "failed", "commit"].map((k) => count(one, k)), [4, 2, 16, 1, 2, 1]); // a cross is two strokes
  assert.deepEqual([two.width, count(two, "work"), count(two, "wait")], [144, 4, 1]);
  for (const [, d] of [...one.paths, ...two.paths]) assert.doesNotMatch(d, /NaN|undefined/);
});

const HOME = (rows, over = {}) => ({ loaded: true, countKnown: !over.engineDown, engineDown: false, up: true, here: { root: "/r/a", name: "a" }, repos: [{ root: "/r/a", label: "a", icon: "hammer" }, { root: "/r/b", label: "b", icon: "leaf" }], links: [], warns: [], picks: {}, refreshing: false, codeChanged: false, lanes: [{ key: "needs", rows }], ...over });
const AT = { view: "home", repo: null, group: "repo", needs: false };

test("the groups: by status in the page's order, by repository with what needs the person first, and a row with no repository of Home's is never lost", () => {
  const make = (key, group, sub, over) => ROW(T(group, sub, over), { key }), rows = [make("w", "work"), make("rel", "needs", "release"), make("s", "stuck"), make("i", "idle"), make("a", "needs", "answer"), make("v", "wrap"), make("lost", "needs", "other", { repo: null }), make("else", "work", null, { repo: { root: null, label: "far", icon: "box" } })], home = HOME(rows);
  const by = (over) => screenOf({ ...AT, ...over }, { home }).groups.map((g) => [g.label, g.rows.map((r) => r.key).join(" ")]);
  assert.deepEqual(by({ group: "status" }), [["Answer", "a"], ["Release", "rel"], ["Other", "lost"], ["Stuck", "s"], ["Wrapping up", "v"], ["Working", "w else"], ["Idle", "i"]]);
  assert.deepEqual(by({}), [["a", "a rel s v w i"], ["b", ""], ["No repo", "lost"], ["far", "else"]]);
  assert.deepEqual(by({ needs: true }), [["a", "a rel s"], ["No repo", "lost"]]);
  assert.deepEqual(by({ repo: "/r/a", group: "status", needs: true }).map(([l]) => l), ["Answer", "Release", "Stuck"]);
  assert.deepEqual([talliesOf(home), talliesOf(home, "/r/a"), rowsOf(home, "home").length], [{ needs: 4, working: 3 }, { needs: 3, working: 2 }, 8]);
  for (const r of rows) if (iconOf(r)) assert.ok(iconOf(r) in ICONS, iconOf(r));
});

test("startOff: Start work is off with its reason when there is nothing to start in, or no place can open an agent; an engine that does not answer turns nothing off", () => {
  const off = [{ key: "terminal", off: "No window." }, { key: "forge", off: "Relay is off." }];
  assert.equal(startOff(HOME([])), null);
  assert.equal(startOff(HOME([], { engineDown: true })), null); // a Full access start needs no engine
  assert.equal(startOff(HOME([], { repos: [] })), "No repo to start work in");
  assert.equal(startOff(null), "Home has not loaded yet");
  assert.equal(startOff(HOME([], { up: false })), null); // the places are not read yet
  assert.equal(startOff(HOME([], { up: false }), [off[0], { key: "forge", off: null }]), null);
  assert.equal(startOff(HOME([], { up: false }), off), "No window. Relay is off.");
});
