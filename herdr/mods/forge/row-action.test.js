// The walk of a row's action (docs/decisions/2026-12-13-home-engine-actions.md, items 6 and 7): every kind of row goes through model.js rowAction, then through
// the real code of each Home. A kind that a Home neither does nor names as "nothing" fails here.
import test, { beforeEach } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { rowAction, STEP_KINDS } from "./model.js";
import { actOf, WEB_STEPS } from "../../../home/server.js";
import { home, herdr, cx, tap, walk, find, drawing, lastToast } from "./fake-herdr.js";

const here = { root: "/r/forge", on: null };
const track = (over = {}) => ({ path: "/w/x", branch: "feat/x", root: "/r/forge", on: null, agents: [], issues: [], merged: false, pr: null, design: null, plan: null, ...over });
const bare = (over = {}) => ({ path: null, root: "/r/forge", on: null, agents: [], issues: [], ...over });
const post = (key, label, branch) => ({ label, post: "/next", fields: { key, repo: "/r/forge", ...(branch ? { branch } : {}), step: label } });
const focus = (key, label) => ({ label, post: "/focus", fields: { key, repo: "/r/forge" } });
const Q = { id: "q1", kind: "question", run_card: "t_ask", questions: [{ text: "?" }], choices: [["A", "B"]] };
// One case for each kind of row. lane, row: what homeLanes gives. ask, kind, label, archive: what rowAction says (kind and label are the step's).
// web: what actOf gives when the multiplexer answers. native: the label of the row's button in native Home, or null.
// A row is shaped as load.js homeLanes makes it: a backlog row has an issue and no item; every other row has its item, on and run.
const C = (name, lane, key, item, says, extra = {}) => ({ name, lane: { key: lane }, row: item ? { key, item, on: item.on ?? null, run: item.run ?? null, ...extra } : { key, ...extra }, ask: null, kind: null, label: null, archive: false, retry: false, web: null, native: null, ...says });
export const CASES = [
  C("an issue of the backlog", "backlog", "backlog:#7", undefined, { kind: "issue", label: "Start", web: { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" }, native: "Start" }, { issue: { number: 7, title: "Seven", labels: [], body: "" } }),
  C("a paused issue on web Home's Backlog page", "backlog", "backlog:#3", undefined, { kind: "issue", label: "Resume", web: { label: "Resume", href: "/start?repo=%2Fr%2Fforge&issue=3" }, native: "Resume" }, { issue: { number: 3, title: "Paused: three", labels: [{ name: "paused" }], body: "Branch: `feat/three`" } }), // homeLanes drops a paused issue from the backlog lane: only GET /backlog draws this row
  C("a paused issue in Up next", "planned", "planned:#8", { issue: { number: 8 }, paused: true, root: "/r/forge", on: null }, { kind: "issue", label: "Resume", web: { label: "Resume", href: "/start?repo=%2Fr%2Fforge&issue=8" }, native: "Resume" }),
  C("an issue in Up next", "planned", "planned:#9", { issue: { number: 9 }, paused: false, root: "/r/forge", on: null }, { kind: "issue", label: "Start", web: { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=9" }, native: "Start" }),
  C("an issue in Up next of a repository Home does not have", "planned", "planned:#11", { issue: { number: 11 }, paused: false, root: null, on: null }, {}),
  C("design needed", "needs", "needed::o/forge#10", bare({ needed: { kind: "design-needed", issue: 10, repo: "o/forge" }, issues: [10] }), { kind: "design", label: "Write the design", web: post("needed::o/forge#10", "Write the design"), native: "Write the design" }),
  C("start needed", "needs", "needed::o/forge#12", bare({ needed: { kind: "start-needed", issue: 12, repo: "o/forge" }, issues: [12] }), { kind: "design", label: "Start it with Full access", web: post("needed::o/forge#12", "Start it with Full access"), native: "Start it with Full access" }),
  C("design needed in a repository Home does not have", "needs", "needed::o/other#13", bare({ root: null, needed: { kind: "design-needed", issue: 13, repo: "o/other" } }), {}),
  C("a draft", "flight", "draft::/r/forge:ring", bare({ draft: true, slug: "ring", design: "docs/decisions/ring.md", plan: null }), { kind: "draft", label: "Plan", web: { label: "Plan", href: "/start?repo=%2Fr%2Fforge&draft=ring" }, native: "Plan" }),
  C("a draft with its plan", "flight", "draft::/r/forge:lamp", bare({ draft: true, slug: "lamp", design: "docs/decisions/lamp.md", plan: "docs/plans/lamp.md" }), { kind: "draft", label: "Dispatch", web: { label: "Dispatch", href: "/start?repo=%2Fr%2Fforge&draft=lamp" }, native: "Dispatch" }),
  C("a run that owns its worktree", "flight", "run::t_own:/r/forge", track({ path: "/w/own", run: { card: "t_own", state: "working" }, agents: [{ address: "t1", status: "working" }] }), { kind: "tab", label: "Open tab", web: focus("run::t_own:/r/forge", "Open agent"), native: "Open agent" }),
  C("a run with no worktree", "flight", "run::t_bare:/r/forge", bare({ run: { card: "t_bare", state: "working" } }), { kind: "tab", label: "Open tab" }), // native Home finds no tab to open: no button
  C("a track whose agent works", "flight", "t::/w/busy", track({ path: "/w/busy", agents: [{ address: "t2", status: "working" }] }), { kind: "focus", label: "Open agent", web: focus("t::/w/busy", "Open agent"), native: "Open agent" }),
  { ...C("a track whose agent is a relay", "flight", "t::/w/relay", track({ path: "/w/relay", agents: [{ address: "r1", status: "working" }] }), { kind: "focus", label: "Open agent", web: { label: "Open agent", href: "/track?repo=%2Fr%2Fforge&path=%2Fw%2Frelay&tab=chat" }, native: "Open agent" }), mux: "relay" },
  C("a track whose agent asks", "needs", "t::/w/asks", track({ path: "/w/asks", agents: [{ address: "t3", status: "blocked" }] }), { kind: "focus", label: "Open agent", web: focus("t::/w/asks", "Open agent"), native: "Open agent" }),
  C("a merged track", "done", "t::/w/old", track({ path: "/w/old", branch: "feat/old", merged: true }), { kind: "remove", label: "Remove worktree", web: post("t::/w/old", "Remove worktree", "feat/old"), native: "Remove worktree" }),
  C("a track with no agent", "flight", "t::/w/x", track(), { kind: "agent", label: "Start", web: post("t::/w/x", "Start", "feat/x"), native: "Start" }),
  C("a merged run that still deploys keeps its worktree", "done", "run::t_dep:/r/forge", track({ path: "/w/dep", merged: true, run: { card: "t_dep", state: "deploying" } }), { kind: "tab", label: "Open tab" }),
  C("a covered run that an agent works on", "flight", "run::t_cov:/r/forge", track({ path: "/w/cov", run: { card: "t_cov", runState: "working", actor: "agent" } }), { kind: "tab", label: "Open tab" }),
  C("a covered run that is merged and cleaned up", "done", "run::t_gone:/r/forge", track({ path: "/w/gone", branch: "feat/gone", merged: true, run: { card: "t_gone", runState: "merged", actor: "cleanup" } }), { kind: "remove", label: "Remove worktree", web: post("run::t_gone:/r/forge", "Remove worktree", "feat/gone"), native: "Remove worktree" }),
  C("a merged pull request with no worktree", "done", "pr::/r/forge#5", bare({ pr: { url: "https://github.com/o/forge/pull/5", number: 5 }, merged: true }), {}), // its title links to the pull request: no step
  C("a run problem", "needs", "problem::t_p", bare({ problem: { card: "t_p", kind: "k", at: 1, text: "x" }, run: undefined }), {}),
  C("a run with an open request", "needs", "run::t_ask:/r/forge", bare({ run: { card: "t_ask", state: "waiting" }, requests: [Q] }), { ask: "answer", kind: "tab", label: "Open tab", native: "Answer" }, { requests: [Q] }),
  C("a workspace that cleanup kept", "needs", "cleanup::k1", bare({ root: null, cleanup: { ...Q, id: "k1", kind: "cleanup" }, run: undefined }), { ask: "answer", native: "Answer" }, { requests: [{ ...Q, id: "k1", kind: "cleanup" }] }),
  C("a Full access run that takes a Reply", "flight", "run::t_rep:/r/forge", track({ path: "/w/rep", branch: "feat/rep", run: { card: "t_rep", state: "turn", reply: true } }), { ask: "reply", kind: "agent", label: "Start", web: post("run::t_rep:/r/forge", "Start", "feat/rep"), native: "Reply" }, { reply: "t_rep" }),
  C("a Full access run whose Codex agent asks to approve a command", "needs", "run::t_apr:/r/forge", track({ path: "/w/apr", branch: "feat/apr", run: { card: "t_apr", state: "asking", runState: "asking", actor: "human", kind: "full-access", reply: false, approve: { text: "Bash: touch x", id: "s1" } }, agents: [{ address: "t9", status: "blocked" }] }), { ask: "approve", kind: "tab", label: "Open tab", web: focus("run::t_apr:/r/forge", "Open agent"), native: "Answer" }, { approve: { card: "t_apr", text: "Bash: touch x", id: "s1" } }),
  C("a blocked run with nothing asked", "needs", "run::t_stuck:/r/forge", bare({ run: { card: "t_stuck", state: "ended", blocked: "the session ended" }, requests: [] }), { kind: "tab", label: "Open tab", archive: true }),
  C("a run whose launch failed", "needs", "run::t_fail:/r/forge", bare({ run: { card: "t_fail", state: "ended", runState: "launch-failed", actor: "human", blocked: "The coding agent did not start" }, requests: [] }), { kind: "tab", label: "Open tab", archive: true, retry: true }),
  C("a Full access run whose session ended (#662)", "needs", "run::t_end:/r/forge", bare({ run: { card: "t_end", state: "ended-session", runState: "ended-session", actor: "human", kind: "full-access", reply: false }, requests: [] }), { kind: "tab", label: "Open tab", archive: true }),
];

test("the walk, model.js: rowAction says what each kind of row offers", () => {
  for (const c of CASES) {
    const a = rowAction(c.lane, c.row, here);
    assert.deepEqual({ ask: a.ask, kind: a.step?.kind ?? null, label: a.step?.label ?? null, archive: a.archive, retry: a.retry }, { ask: c.ask, kind: c.kind, label: c.label, archive: c.archive, retry: c.retry }, c.name);
    assert.ok(!a.step || STEP_KINDS.includes(a.step.kind), c.name + ": a step kind that STEP_KINDS does not name");
  }
  const step = (name) => { const c = CASES.find((x) => x.name === name); return rowAction(c.lane, c.row, here).step; };
  assert.deepEqual(step("an issue of the backlog"), { kind: "issue", label: "Start", issue: 7, root: "/r/forge", on: null });
  assert.deepEqual(step("a paused issue in Up next"), { kind: "issue", label: "Resume", issue: 8, root: "/r/forge", on: null });
  assert.deepEqual(step("design needed").task.skill, "brainstorm"); assert.deepEqual(step("start needed").task, { skill: "start", args: "#12 --build-with full-access" });
  assert.deepEqual(step("a draft"), { kind: "draft", label: "Plan", slug: "ring", root: "/r/forge" });
  assert.deepEqual(step("a track whose agent asks"), { kind: "focus", label: "Open agent", address: "t3" });
  assert.match(step("a merged track").task, /git worktree remove "\/w\/old"/);
  assert.deepEqual(step("a track with no agent"), { kind: "agent", label: "Start", path: "/w/x", task: { skill: "start" } });
});

test("the walk covers every step kind, and no other", () => {
  assert.deepEqual([...new Set(CASES.map((c) => c.kind).filter(Boolean))].sort(), [...STEP_KINDS].sort());
});

// The human's request of 2026-12-13: a part that stays in a shared file says that it can move out, and when. Do not delete the comment; move it with the code.
test("rowAction says in model.js when it moves to a file of its own", () => {
  const text = readFileSync(new URL("./model.js", import.meta.url), "utf8");
  assert.match(text, /ponytail: a row's action \(rowAction, its step kinds\) lives in model\.js/);
  assert.match(text, /candidate for a file of its own\. Move it out when/);
});

test("the walk, web Home: actOf maps each row to its link, its post or nothing", () => {
  for (const c of CASES) {
    const agents = (c.row.item?.agents ?? []).map((a) => ({ ...a, key: "claude", cwd: c.row.item.path, ...(c.mux ? { mux: c.mux } : {}) }));
    assert.deepEqual(actOf(c.lane, c.row, { here, up: true, agents }), c.web, c.name);
    assert.equal(actOf(c.lane, c.row, { here, up: false, agents }), null, c.name + ", with no multiplexer");
  }
  const at = (name) => CASES.find((x) => x.name === name);
  const again = (c, key) => actOf(c.lane, c.row, { here, up: true, started: (k) => k === key });
  assert.deepEqual(again(at("a track with no agent"), "track:/w/x"), { label: "Started", done: true }); // a tap is remembered by the track's worktree
  assert.deepEqual(again(at("an issue of the backlog"), "issue:/r/forge#7"), { label: "Started", done: true });
  assert.deepEqual(again(at("a draft"), "draft:/r/forge:ring"), { label: "Started", done: true });
  assert.deepEqual(Object.keys(WEB_STEPS).sort(), [...STEP_KINDS].sort()); // web Home names every kind: a link, a post, or nothing
  assert.ok(Object.values(WEB_STEPS).every((how) => ["link", "post", "focus", "none"].includes(how)));
});

test("the walk, native Home: homeView gives each row its button, and Archive where it is offered", () => {
  const v = home({ runs: [], requests: [] });
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here }); // data: spaceAt (runTab, the Remove dialog) reads data.worktrees
  for (const c of CASES) {
    v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
    const r = v.h.homeView().lanes[0].rows[0];
    assert.equal(r.act?.label ?? null, c.native, c.name);
    assert.equal(r.drop?.label ?? null, c.archive ? "Archive" : null, c.name + ": Archive");
    assert.equal(r.again?.label ?? null, c.retry ? "Try again" : null, c.name + ": Try again");
  }
  assert.deepEqual(Object.keys(v.h.stepTaps()).sort(), [...STEP_KINDS].sort()); // native Home has a tap for every kind
});

// Pull request 3 of the design: a step that starts an agent, and Pause, run in the loader core. These run the real main.js on fake-herdr.js.
beforeEach(() => { herdr.shared = {}; }); // no tap of an earlier test
const forget = () => { herdr.shared = {}; }; // a minute went by: no tap is remembered
const branchIs = (name) => async (_cmd, args) => ({ code: 0, stdout: args.includes("--show-current") ? name + "\n" : "", stderr: "" });
const caseOf = (name) => CASES.find((x) => x.name === name);
// A track pane over one track, drawn by the real renderDetail. p.tr: the track as the data has it now. p.el: the last drawing.
function pane(over = {}) {
  const v = home({ runs: [], requests: [] }), p = { h: v.h, el: null, opened: [], tr: track({ slug: "x", group: "planned", reason: "waits", requests: [], ...over }) };
  Object.assign(v.h, { tab: "design", docs: {}, issueInfo: {}, log: [], seq: 0, data: { worktrees: [], drafts: [] }, base: "origin/main", track: () => p.tr });
  v.h.core.openAgent = async (folder, task) => { p.opened.push([folder, task.skill]); };
  p.draw = () => walk(p.el = drawing(() => v.h.renderDetail(cx)));
  p.tap = (id) => { p.draw(); return tap((cx) => find(p.el, id).click({}, cx)); };
  return p;
}

test("native Home: a step that starts an agent goes through the loader core's checks, and a refusal is one of Home's warnings", async () => {
  const v = home({ runs: [], requests: [] }), opened = [], empty = v.h.core.homeLanes;
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here });
  v.h.core.openAgent = async (folder, task, o) => { opened.push([folder, typeof task === "string" ? "text" : task.skill, o.agent?.key ?? null, !!o.track]); };
  const show = (c) => { v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] }); return v.h.homeView().lanes[0].rows[0]; };
  herdr.exec = branchIs("feat/x");
  await show(caseOf("a track with no agent")).act.go(cx, { key: "codex" });
  assert.deepEqual(opened, [["/w/x", "start", "codex", true]]); assert.equal(lastToast(v.h), null);
  forget(); herdr.exec = branchIs("feat/other"); // the worktree left the branch that Home showed
  const button = show(caseOf("a track with no agent")).act; await button.go(cx);
  assert.equal(opened.length, 1); assert.equal(lastToast(v.h), "That worktree is now on feat/other, not on feat/x. Nothing ran. Try again after the next refresh.");
  herdr.exec = branchIs("feat/x"); show(caseOf("a track whose agent works")); // the row that the button was drawn for is gone
  await button.go(cx);
  assert.equal(opened.length, 1); assert.equal(lastToast(v.h), "That row has no step to start now.");
  v.h.toasts = []; await show(caseOf("design needed")).act.go(cx);
  assert.deepEqual(opened[1], ["/r/forge", "brainstorm", null, false]); assert.equal(lastToast(v.h), null); // a good start clears the line
  herdr.exec = branchIs("feat/old"); // a merged track with no space of its own: an agent removes the worktree, from the main checkout
  const remove = show(caseOf("a merged track")).act; assert.equal(remove.pick, undefined); await remove.go(cx);
  assert.deepEqual(opened[2], ["/r/forge", "text", null, true]);
  v.h.core.homeLanes = empty; v.h.toast({ refused: "A LINE FOR HOME" }, cx);
  assert.ok(v.draw().some((x) => x.includes("A LINE FOR HOME"))); // drawn as a toast
});

test("native Home: Pause goes through the loader core's checks, and a refusal is the track pane's line", async () => {
  const v = home({ runs: [], requests: [] }), opened = [], shown = caseOf("a track with no agent").row.item; let now = shown;
  v.h.track = () => now;
  v.h.core.openAgent = async (folder, task, o) => { opened.push([folder, task.skill, o.agent?.key ?? null]); };
  herdr.exec = branchIs("feat/x");
  await v.h.pause(shown, cx, { key: "codex" });
  assert.deepEqual(opened, [["/w/x", "pause", "codex"]]); assert.equal(lastToast(v.h), null);
  forget(); now = { ...shown, run: { card: "t_own", state: "working" } }; // a run took the worktree since the pane was drawn
  await v.h.pause(shown, cx);
  assert.equal(opened.length, 1); assert.equal(lastToast(v.h), "That track cannot be paused now.");
  now = shown; herdr.exec = branchIs("feat/other");
  await v.h.pause(shown, cx);
  assert.equal(opened.length, 1); assert.match(lastToast(v.h), /^That worktree is now on feat\/other, not on feat\/x\./);
});

test("native Home: a step, Pause and Archive use no cx of the tap after an await, so a refusal is drawn", async () => {
  const v = home({ runs: [], requests: [] }), c = caseOf("a track with no agent"), it = c.row.item;
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here, track: () => it });
  v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
  v.h.core.loadMuster = async (_on, call) => { await null; call.changed(); return true; }; // as the real read does: it draws after its await
  herdr.exec = branchIs("feat/other");
  await tap((cx) => v.h.homeView().lanes[0].rows[0].act.go(cx)); assert.match(lastToast(v.h), /^That worktree is now on feat\/other/);
  v.h.toasts = []; await tap((cx) => v.h.pause(it, cx)); assert.match(lastToast(v.h), /^That worktree is now on feat\/other/);
  v.h.core.archive = async (_card, { call }) => { await null; call.changed(); return { refused: "NO" }; };
  await tap((cx) => v.h.archive({ card: "t_1" }, null, cx)); await tap((cx) => v.h.archive({ card: "t_1" }, null, cx));
  assert.equal(lastToast(v.h), "NO");
  v.h.toasts = []; v.h.core.retry = async (_card, { call }) => { await null; call.changed(); return { refused: "NO AGAIN" }; };
  await tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); assert.equal(lastToast(v.h), "NO AGAIN"); // one tap: no arming
  v.h.toasts = []; v.h.core.retry = async () => ({ done: { text: "The run started again.", bad: false } });
  await tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); assert.equal(v.h.toasts.at(-1)?.title, "The run started again."); // a done line is a toast too
  let n = 0; v.h.core.retry = async () => { n++; await new Promise((r) => setTimeout(r, 5)); return { done: { text: "x", bad: false } }; };
  const first = tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); await tap((cx) => v.h.retry({ card: "t_1" }, null, cx)); await first;
  assert.equal(n, 1); assert.ok(v.h.toasts.some((t) => t.text === "That launch is being tried again now. Wait for it.")); // a second tap while the first runs starts nothing and says so
  const gate = {}; v.h.core.retry = async (card) => { if (card === "t_2" && !gate.go) await new Promise((r) => { gate.go = r; }); else await new Promise((r) => setTimeout(r, 1)); return { done: { text: "x", bad: false } }; };
  const slow = tap((cx) => v.h.retry({ card: "t_2" }, null, cx)); await tap((cx) => v.h.retry({ card: "t_3" }, null, cx)); // t_3 ends while t_2 still runs
  v.h.toasts = []; await tap((cx) => v.h.retry({ card: "t_2" }, null, cx)); assert.equal(v.h.toasts.at(-1)?.text, "That launch is being tried again now. Wait for it."); // the guard of t_2 holds
  gate.go(); await slow;
});

test("native Home: a run whose launch failed is drawn with Try again beside Archive", () => {
  const v = home({ runs: [], requests: [] }), c = caseOf("a run whose launch failed");
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here });
  v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
  const el = drawing(() => v.h.renderHome(cx));
  assert.ok(find(el, "g-" + c.row.key)); assert.ok(find(el, "d-" + c.row.key));
});

test("the track pane: a refusal is a toast, not in the line under the tabs, and a refresh does not clear it; a save's message keeps the line", async () => {
  const p = pane(); herdr.exec = branchIs("feat/other");
  await p.tap("rnx"); p.h.saveMsg = "save failed: x"; p.draw();
  const line = () => walk(find(p.el, "pane-msg"));
  assert.deepEqual(line(), ["save failed: x"]);
  assert.ok(p.draw().includes("That worktree is now on feat/other, not on feat/x. Nothing ran. Try again after the next refresh.")); // in a toast
  assert.deepEqual(p.opened, []);
  p.h.core.loadRepo = async () => ({ ok: false, error: "x" });
  await p.h.refresh(cx); p.draw(); assert.deepEqual(line(), ["save failed: x"]); assert.ok(p.draw().includes("That worktree is now on feat/other, not on feat/x. Nothing ran. Try again after the next refresh."));
  p.h.saveMsg = null; p.draw(); assert.equal(find(p.el, "pane-msg"), undefined);
});

test("native Home: one tap starts one agent, in whichever view the second tap is, until a minute went by", async () => {
  const v = home({ runs: [], requests: [] }), c = caseOf("a track with no agent"), p = pane(), AGAIN = "An agent is starting there, or started less than a minute ago. Nothing ran. Look for its tab, or try again in a minute.";
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here });
  v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
  v.h.core.openAgent = async (folder, task) => { p.opened.push([folder, task.skill]); };
  let free; v.h.core.loadMuster = () => new Promise((r) => { free = () => r(true); });
  herdr.exec = branchIs("feat/x");
  const step = () => tap((cx) => v.h.homeView().lanes[0].rows[0].act.go(cx)), one = [["/w/x", "start"]];
  const first = step(); await p.tap("pause"); // the other view, while the first tap still reads the engine
  assert.equal(lastToast(p.h), AGAIN); free(); await first; assert.deepEqual(p.opened, one); assert.equal(lastToast(v.h), null);
  await step(); await p.tap("rnx"); assert.deepEqual(p.opened, one); assert.equal(lastToast(v.h), AGAIN); // the start was sent, and the new agent does not show yet
  const key = Object.keys(herdr.shared["forge.taps"])[0]; assert.equal(key, ":/w/x");
  const left = () => herdr.shared["forge.taps"][key] - Date.now(); assert.ok(left() > 50000 && left() <= 60000, String(left())); // a minute from the end of the start
  herdr.shared["forge.taps"] = { [key]: Date.now() - 1, ":/w/old": Date.now() - 1 }; // a minute went by
  await p.tap("pause"); assert.deepEqual(p.opened, [...one, ["/w/x", "pause"]]); assert.deepEqual(Object.keys(herdr.shared["forge.taps"]), [key]); // an old mark goes with the next write
});

test("native Home: a start that takes longer than a minute keeps its guard until it ends", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 1e12 });
  const p = pane(), free = []; p.h.core.loadMuster = () => new Promise((r) => free.push(() => r(true))); herdr.exec = branchIs("feat/x");
  const first = p.tap("rnx"); t.mock.timers.setTime(1e12 + 100000); // a slow remote machine
  p.tap("pause"); assert.equal(free.length, 1); free[0](); await first; assert.deepEqual(p.opened, [["/w/x", "start"]]);
  t.mock.timers.setTime(1e12 + 159000); p.tap("pause"); assert.equal(free.length, 1);
  t.mock.timers.setTime(1e12 + 160000); const next = p.tap("pause"); assert.equal(free.length, 2); free[1](); await next;
  herdr.shared["forge.taps"] = { ":/w/x": 2e12 }; const back = p.tap("rnx"); assert.equal(free.length, 3); free[2](); await back; // the clock was set back: the mark holds nothing
});

test("native Home: a start that did not happen frees its button, and a draft's button has the same guard", async () => {
  const p = pane(); herdr.exec = branchIs("feat/other");
  await p.tap("pause"); assert.deepEqual(herdr.shared["forge.taps"], {}); // refused
  herdr.exec = branchIs("feat/x"); p.h.core.openAgent = async () => { throw new Error("no"); };
  await p.tap("rnx"); assert.equal(lastToast(p.h), "The agent did not start: no"); assert.deepEqual(herdr.shared["forge.taps"], {});
  p.tr = { ...p.tr, merged: true }; p.h.removeDialog = async () => true; // Herdr's own dialog: the person can cancel it
  p.h.toasts = []; await p.tap("rnx"); assert.equal(lastToast(p.h), null); assert.deepEqual(herdr.shared["forge.taps"], {});
  const opened = [], draft = (slug) => p.h.draftAct({ slug, design: `docs/decisions/${slug}.md`, plan: null }, "/r/forge", null);
  p.h.core.openAgent = async (folder, task) => { opened.push(task.args); };
  await draft("ring").go(cx); await draft("ring").go(cx); await draft("bell").go(cx);
  assert.deepEqual(opened, ["docs/decisions/ring.md", "docs/decisions/bell.md"]);
});

test("the track pane: an empty doc tab shows the track's next step, with its checks", async () => {
  const p = pane(), label = () => { p.draw(); return walk(find(p.el, `mk-${p.h.tab}`)); };
  herdr.exec = branchIs("feat/other"); assert.deepEqual(label(), ["Start"]);
  await p.tap("mk-design"); assert.deepEqual(p.opened, []); assert.match(lastToast(p.h), /^That worktree is now on feat\/other/);
  herdr.exec = branchIs("feat/x"); await p.tap("mk-design"); assert.deepEqual(p.opened, [["/w/x", "start"]]);
  p.tr = { ...p.tr, design: "docs/decisions/x.md" }; p.h.tab = "plan"; assert.deepEqual(label(), ["Plan"]);
  p.tr = { ...p.tr, agents: [{ address: "t2", status: "working" }] }; assert.deepEqual(label(), []); // no second agent beside one that works: tabStep gives no step, so the tab draws no button (task 11)
  p.tr = { ...p.tr, agents: [], merged: true }; assert.deepEqual(label(), []); assert.deepEqual(walk(find(p.el, "rnx")), ["Remove worktree"]);
  p.tr = { ...p.tr, merged: false, run: { card: "t_own", state: "working" } }; assert.deepEqual(label(), []); // a run owns the worktree
});

test("native Home: the agent that removes a worktree starts on haiku", async () => {
  const v = home({ runs: [], requests: [] }), c = caseOf("a merged track"), opened = [];
  v.h.data = { worktrees: [] }; v.h.core.openAgent = async (...a) => { opened.push(a); };
  herdr.exec = branchIs("feat/old");
  await v.h.stepAct(rowAction(c.lane, c.row, here).step, c.row.item, null, () => ({ lane: c.lane, row: c.row })).go(cx);
  assert.equal(opened[0][0], "/r/forge"); assert.equal(opened[0][2].model, "haiku"); assert.match(opened[0][2].script, /hooks\/dev-loop\.sh$/);
});

test("native Home: a second tap on a step or Pause starts nothing while the first one still reads the engine", async () => {
  const v = home({ runs: [], requests: [] }), c = caseOf("a track with no agent"), it = c.row.item, opened = [];
  Object.assign(v.h, { data: { worktrees: [] }, hereRepo: () => here, track: () => it });
  v.h.core.homeLanes = () => ({ errs: [], musterErrs: [], lanes: [{ key: c.lane.key, title: "", count: 1, rows: [c.row] }] });
  v.h.core.openAgent = async (_folder, task) => { opened.push(task.skill); };
  herdr.exec = branchIs("feat/x");
  let read; v.h.core.loadMuster = () => new Promise((r) => { read = () => r(true); });
  const step = () => v.h.homeView().lanes[0].rows[0].act.go(cx), pause = () => v.h.pause(it, cx);
  for (const [first, second, skill] of [[step, step, "start"], [pause, pause, "pause"], [step, pause, "start"]]) {
    forget(); opened.length = 0; const a = first(), free = read, b = second(); free(); read(); await Promise.all([a, b]);
    assert.deepEqual(opened, [skill]);
  }
  forget(); v.h.core.loadMuster = async () => { throw new Error("x"); }; await step(); assert.equal(lastToast(v.h), "The step did not start: x");
  v.h.core.loadMuster = async () => true; opened.length = 0; await step(); assert.deepEqual(opened, ["start"]); // a failed start gives the button back
});
