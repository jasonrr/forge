// The walk of a row's action (docs/decisions/2026-12-13-home-engine-actions.md, items 6 and 7): every kind of row goes through model.js rowAction, then through
// Web Home’s real action map. A kind that the map neither handles nor names as "none" fails here.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { rowAction, statusOf, trackFacts, STEP_KINDS } from "./model.js";
import { actOf, actsOf, removeAct, WEB_STEPS } from "./server.js";

const here = { root: "/r/forge", on: null };
const track = (over = {}) => ({ path: "/w/x", branch: "feat/x", root: "/r/forge", on: null, agents: [], issues: [], merged: false, pr: null, design: null, plan: null, ...over });
const bare = (over = {}) => ({ path: null, root: "/r/forge", on: null, agents: [], issues: [], ...over });
const post = (key, label, branch) => ({ label, post: "/next", fields: { key, repo: "/r/forge", ...(branch ? { branch } : {}), step: label } });
const focus = (key, label) => ({ label, post: "/focus", fields: { key, repo: "/r/forge" } });
const Q = { id: "q1", kind: "question", run_card: "t_ask", questions: [{ text: "?" }], choices: [["A", "B"]] };
// One case for each kind of row. lane, row: what homeLanes gives. ask, kind, label, archive: what rowAction says (kind and label are the step's).
// web: what actOf gives when the multiplexer answers.
// A row is shaped as load.js homeLanes makes it: a backlog row has an issue and no item; every other row has its item, on and run.
const C = (name, lane, key, item, says, extra = {}) => ({ name, lane: { key: lane }, row: item ? { key, item, on: item.on ?? null, run: item.run ?? null, ...extra } : { key, ...extra }, ask: null, kind: null, label: null, archive: false, retry: false, web: null, ...says });
const CASES = [
  C("an issue of the backlog", "backlog", "backlog:#7", undefined, { kind: "issue", label: "Start", web: { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" } }, { issue: { number: 7, title: "Seven", labels: [], body: "" } }),
  C("a paused issue on web Home's Backlog page", "backlog", "backlog:#3", undefined, { kind: "issue", label: "Resume", web: { label: "Resume", href: "/start?repo=%2Fr%2Fforge&issue=3" } }, { issue: { number: 3, title: "Paused: three", labels: [{ name: "paused" }], body: "Branch: `feat/three`" } }), // homeLanes drops a paused issue from the backlog lane: only GET /backlog draws this row
  C("a paused issue in Up next", "planned", "planned:#8", { issue: { number: 8 }, paused: true, root: "/r/forge", on: null }, { kind: "issue", label: "Resume", web: { label: "Resume", href: "/start?repo=%2Fr%2Fforge&issue=8" } }),
  C("an issue in Up next", "planned", "planned:#9", { issue: { number: 9 }, paused: false, root: "/r/forge", on: null }, { kind: "issue", label: "Start", web: { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=9" } }),
  C("an issue in Up next of a repository Home does not have", "planned", "planned:#11", { issue: { number: 11 }, paused: false, root: null, on: null }, {}),
  C("design needed", "needs", "needed::o/forge#10", bare({ needed: { kind: "design-needed", issue: 10, repo: "o/forge" }, issues: [10] }), { kind: "design", label: "Write the design", web: post("needed::o/forge#10", "Write the design") }),
  C("start needed", "needs", "needed::o/forge#12", bare({ needed: { kind: "start-needed", issue: 12, repo: "o/forge" }, issues: [12] }), { kind: "design", label: "Start it with Full access", web: post("needed::o/forge#12", "Start it with Full access") }),
  C("design needed in a repository Home does not have", "needs", "needed::o/other#13", bare({ root: null, needed: { kind: "design-needed", issue: 13, repo: "o/other" } }), {}),
  C("a draft", "flight", "draft::/r/forge:ring", bare({ draft: true, slug: "ring", design: "docs/decisions/ring.md", plan: null }), { kind: "draft", label: "Plan", web: { label: "Plan", href: "/start?repo=%2Fr%2Fforge&draft=ring" } }),
  C("a draft with its plan", "flight", "draft::/r/forge:lamp", bare({ draft: true, slug: "lamp", design: "docs/decisions/lamp.md", plan: "docs/plans/lamp.md" }), { kind: "draft", label: "Dispatch", web: { label: "Dispatch", href: "/start?repo=%2Fr%2Fforge&draft=lamp" } }),
  C("a run that owns its worktree", "flight", "run::t_own:/r/forge", track({ path: "/w/own", run: { card: "t_own", state: "working" }, agents: [{ address: "t1", status: "working" }] }), { kind: "tab", label: "Open tab", web: focus("run::t_own:/r/forge", "Open agent") }),
  C("a run with no worktree", "flight", "run::t_bare:/r/forge", bare({ run: { card: "t_bare", state: "working" } }), { kind: "tab", label: "Open tab" }),
  C("a track whose agent works", "flight", "t::/w/busy", track({ path: "/w/busy", agents: [{ address: "t2", status: "working" }] }), { kind: "focus", label: "Open agent", web: focus("t::/w/busy", "Open agent") }),
  C("a track whose agent is a relay", "flight", "t::/w/relay", track({ path: "/w/relay", agents: [{ address: "r1", status: "working", mux: "relay" }] }), { kind: "focus", label: "Open agent", web: { label: "Open agent", href: "/track?repo=%2Fr%2Fforge&path=%2Fw%2Frelay&tab=chat" } }),
  C("a track whose agent asks", "needs", "t::/w/asks", track({ path: "/w/asks", agents: [{ address: "t3", status: "blocked", mux: "herdr-app" }] }), { kind: "focus", label: "Open agent", web: focus("t::/w/asks", "Open agent") }),
  C("a Full access run whose Codex agent asks to approve a command", "needs", "run::t_apr:/r/forge", track({ path: "/w/apr", branch: "feat/apr", run: { card: "t_apr", state: "asking", runState: "asking", actor: "human", kind: "full-access", reply: false, approve: { text: "Bash: touch x", id: "s1" } }, agents: [{ address: "t9", status: "blocked" }] }), { ask: "approve", kind: "tab", label: "Open tab", web: focus("run::t_apr:/r/forge", "Open agent") }, { approve: { card: "t_apr", text: "Bash: touch x", id: "s1" } }),
  C("a merged track", "done", "t::/w/old", track({ path: "/w/old", branch: "feat/old", merged: true }), { kind: "remove", label: "Remove worktree", web: { ...post("t::/w/old", "Remove worktree", "feat/old"), nokey: true } }),
  C("a track with no agent", "flight", "t::/w/x", track(), { kind: "agent", label: "Start", web: post("t::/w/x", "Start", "feat/x") }),
  C("a merged run that still deploys keeps its worktree", "done", "run::t_dep:/r/forge", track({ path: "/w/dep", merged: true, run: { card: "t_dep", state: "deploying" } }), { kind: "tab", label: "Open tab" }),
  C("a covered run that an agent works on", "flight", "run::t_cov:/r/forge", track({ path: "/w/cov", run: { card: "t_cov", runState: "working", actor: "agent" } }), { kind: "tab", label: "Open tab" }),
  C("a covered run that is merged and cleaned up", "done", "run::t_gone:/r/forge", track({ path: "/w/gone", branch: "feat/gone", merged: true, run: { card: "t_gone", runState: "merged", actor: "cleanup" } }), { kind: "remove", label: "Remove worktree", web: { ...post("run::t_gone:/r/forge", "Remove worktree", "feat/gone"), nokey: true } }),
  C("a merged run whose worktree is removed", "done", "run::t_rm:/r/forge", bare({ merged: true, run: { card: "t_rm", kind: "full-access", runState: "merged", actor: "cleanup", worktreePresence: "removed" } }), {}), // the engine lists it until its next sweep
  C("a merged pull request with no worktree", "done", "pr::/r/forge#5", bare({ pr: { url: "https://github.com/o/forge/pull/5", number: 5 }, merged: true }), {}), // its title links to the pull request: no step
  C("a run problem", "needs", "problem::t_p", bare({ problem: { card: "t_p", kind: "k", at: 1, text: "x" }, run: undefined }), {}),
  C("a run with an open request", "needs", "run::t_ask:/r/forge", bare({ run: { card: "t_ask", state: "waiting" }, requests: [Q] }), { ask: "answer", kind: "tab", label: "Open tab" }, { requests: [Q] }),
  C("a workspace that cleanup kept", "needs", "cleanup::k1", bare({ root: null, cleanup: { ...Q, id: "k1", kind: "cleanup" }, run: undefined }), { ask: "answer" }, { requests: [{ ...Q, id: "k1", kind: "cleanup" }] }),
  C("a Full access run that takes a Reply", "flight", "run::t_rep:/r/forge", track({ path: "/w/rep", branch: "feat/rep", run: { card: "t_rep", state: "turn", reply: true } }), { ask: "reply", kind: "agent", label: "Start", web: post("run::t_rep:/r/forge", "Start", "feat/rep") }, { reply: "t_rep" }),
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
  assert.deepEqual(step("design needed").task.skill, "brainstorm"); assert.deepEqual(step("start needed").task, { skill: "start", args: "#12 --build-with full-access --build-in current-session" });
  assert.deepEqual(step("a draft"), { kind: "draft", label: "Plan", slug: "ring", root: "/r/forge" });
  assert.deepEqual(step("a track whose agent asks"), { kind: "focus", label: "Open agent", address: "t3", mux: "herdr-app" });
  assert.deepEqual(step("a merged track"), { kind: "remove", label: "Remove worktree" });
  assert.deepEqual(step("a track with no agent"), { kind: "agent", label: "Start", path: "/w/x", task: { skill: "start", args: "--build-in current-session" } });
});

test("a Make it live row offers Done and no step; another problem row offers nothing", () => {
  const p = (run) => ({ key: "problem::x", item: bare({ problem: { card: "t_m:activation", kind: "needs_input", text: "Merged; activation not verified.", at: 0, run } }), on: null, run: null });
  assert.deepEqual(rowAction({ key: "needs" }, p("t_m"), here), { ask: null, step: null, remove: null, archive: false, retry: false, activated: true });
  assert.equal(rowAction({ key: "needs" }, p(null), here).activated, false);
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
    const agents = (c.row.item?.agents ?? []).map((a) => ({ ...a, key: "claude", cwd: c.row.item.path }));
    assert.deepEqual(actOf(c.lane, c.row, { here, up: true, agents }), c.web, c.name);
    const why = "No window.", down = actOf(c.lane, c.row, { here, up: false, why, agents }); // the default place is down: a link still leads and Remove worktree opens no agent, any other button is there with the reason and nothing to send
    assert.deepEqual(down, c.web?.post && c.kind !== "remove" ? { label: c.web.label, off: why } : c.web, c.name + ", with the default place down");
  }
  const at = (name) => CASES.find((x) => x.name === name);
  const again = (c, key) => actOf(c.lane, c.row, { here, up: true, started: (k) => k === key });
  assert.deepEqual(again(at("a track with no agent"), "track:/w/x"), { label: "Started", done: true }); // a tap is remembered by the track's worktree
  assert.deepEqual(again(at("an issue of the backlog"), "issue:/r/forge#7"), { label: "Started", done: true });
  assert.deepEqual(again(at("a draft"), "draft:/r/forge:ring"), { label: "Started", done: true });
  assert.deepEqual(Object.keys(WEB_STEPS).sort(), [...STEP_KINDS].sort()); // web Home names every kind: a link, a post, or nothing
  assert.ok(Object.values(WEB_STEPS).every((how) => ["link", "post", "focus", "none"].includes(how)));
});

test("the walk, web Home: actsOf gives each row's buttons as data, in the order step, Try again, Archive", () => {
  for (const c of CASES) {
    const agents = (c.row.item?.agents ?? []).map((a) => ({ ...a, key: "claude", cwd: c.row.item.path }));
    const w = c.web, f = { card: c.row.run?.card, repo: "/r/forge" };
    const step = !w ? [] : w.href ? [{ label: w.label, cls: "btn", href: w.href }] : w.post === "/focus" ? [{ label: w.label, focus: w.fields }] : [{ ...w, ...(c.kind === "remove" ? {} : { pick: true }) }];
    const rest = [...(c.retry ? [{ label: "Try again", post: "/retry", fields: f }] : []), ...(c.archive ? [{ label: "Archive", post: "/archive", fields: f }] : [])];
    assert.deepEqual(actsOf(c.lane, c.row, { here, up: true, agents }), [...step, ...rest], c.name);
    assert.deepEqual(actsOf(c.lane, c.row, { here, up: false, why: "No window.", agents }), [...(w?.post && c.kind !== "remove" ? [{ label: w.label, off: "No window." }] : step), ...rest], c.name + ", with the default place down");
  }
  const lane = { key: "flight" }, row = (item) => ({ key: "t::/w/x", item, on: null, run: item.run ?? null }), labels = (r, o = {}) => actsOf(lane, r, { here, up: true, ...o }).map((a) => a.label);
  const next = (step) => ({ key: "t::/w/x", repo: "/r/forge", branch: "feat/x", step, track: "/w/x", tab: "plan" });
  assert.deepEqual(actsOf(lane, row(track({ ahead: 0 })), { here, up: false, why: "No window." }), [{ label: "Start", off: "No window." }, { label: "Remove worktree", post: "/next", fields: { key: "t::/w/x", repo: "/r/forge", branch: "feat/x", step: "Remove worktree" }, nokey: true }]); // it opens no agent, so it needs no place
  assert.deepEqual(actsOf(lane, row(track({ ahead: 0 })), { here, up: true, extra: { track: "/w/x", tab: "plan" } }), [{ label: "Start", post: "/next", fields: next("Start"), pick: true }, { label: "Remove worktree", post: "/next", fields: next("Remove worktree"), nokey: true }]);
  assert.deepEqual(actsOf(lane, row(track({ ahead: 0 })), { here, up: true, started: () => true }), [{ label: "Started", done: true }]);
  const run = { card: "t_stop", runState: "working", kind: "sandboxed", stop: null, canStop: true };
  assert.deepEqual(actsOf(lane, row(track({ run })), { here, up: false, why: "No window." }), [{ label: "Start", off: "No window." }, { label: "Stop", post: "/stop", fields: { card: "t_stop", repo: "/r/forge", label: "Stop" }, nokey: true }]);
  assert.deepEqual(labels(row(track({ run: { ...run, canStop: false, stop: { phase: "stopped" } } })), { up: false }), ["Archive"]);
  const problem = { key: "problem::x", item: bare({ problem: { card: "t_m:activation", kind: "needs_input", text: "x", at: 0, run: "t_m" } }), on: null, run: null };
  assert.deepEqual(actsOf({ key: "needs" }, problem, { here, up: true }), [{ label: "Done", post: "/activated", fields: { card: "t_m:activation", repo: "/r/forge" }, nokey: true }]);
});

test("an empty track also offers Remove worktree", () => {
  const lane = { key: "flight" };
  const rowOfT = (item) => ({ key: "t::/w/x", item, on: null, run: item.run ?? null });
  const item = track({ ahead: 0 }), row = rowOfT(item);
  const o = rowAction(lane, row, here);
  assert.equal(o.step.kind, "agent"); assert.equal(o.step.label, "Start");
  assert.deepEqual(o.remove, { kind: "remove", label: "Remove worktree" });
  const none = [track(), track({ ahead: null }), track({ ahead: 1 }), track({ ahead: 0, pr: { number: 1, isDraft: true, url: "u" } }), track({ ahead: 0, agents: [{ status: "idle", address: "a" }] }),
    track({ ahead: 0, run: { card: "t_x", state: "working" } }), track({ ahead: 0, merged: true })];
  for (const it of none) assert.equal(rowAction(lane, rowOfT(it), here).remove, null, JSON.stringify(it));
  assert.equal(rowAction({ key: "backlog" }, { key: "backlog:#7", issue: { number: 7, title: "S", labels: [], body: "" } }, here).remove, null);
  const a = actOf(lane, row, { here, up: true });
  assert.deepEqual(a, post("t::/w/x", "Start", "feat/x"));
  assert.deepEqual(removeAct(a, o), { label: "Remove worktree", post: "/next", fields: { ...a.fields, step: "Remove worktree" }, nokey: true });
  assert.equal(removeAct(actOf(lane, rowOfT(track()), { here, up: true }), rowAction(lane, rowOfT(track()), here)), null);
  assert.equal(removeAct(null, o), null);
  assert.equal(removeAct({ label: "Started", done: true }, o), null);
});

test("Stop is offered only when the engine admits it or shutdown needs an explicit retry", () => {
  const lane = { key: "flight" };
  for (const [stop, canStop, label, archive] of [
    [null, false, null, false],
    [null, true, "Stop", false],
    [{ phase: "requested" }, true, null, false],
    [{ phase: "stopping" }, true, null, false],
    [{ phase: "failed" }, false, "Retry stop", false],
    [{ phase: "stopped" }, false, null, true],
    [{ phase: "merged" }, false, null, true],
  ]) {
    const run = { card: "t_stop", runState: "working", kind: "sandboxed", stop, canStop };
    const action = rowAction(lane, { item: track({ run }) }, here);
    assert.equal(action.stop ?? null, label);
    assert.equal(action.archive, archive);
    if (stop) assert.notEqual(action.step?.kind, "agent");
  }
});

test("an archived folder with commits offers Start and Remove worktree", () => {
  const item = track({ archived: true, ahead: 3, design: "d.md" });
  const acts = actsOf({ key: "flight" }, { key: "t::/w/x", item }, { here, up: true });
  assert.deepEqual(acts.map((a) => a.label), ["Start", "Remove worktree"]);
});

test("an idle waiting Full access chat offers Reply and optional removal", () => {
  const run = { card: "t_idle", kind: "full-access", runState: "waiting", actor: "human", reply: true, worktree: "/w/x", worktreeOwn: true, worktreePresence: "available", branch: "feat/x", chat: { id: "s1", state: "idle", reply: true } };
  const item = track({ ahead: 0, run });
  const row = { key: "run::t_idle:/r/forge", item, run, reply: "t_idle", requests: [] };
  item.group = "needs";
  assert.deepEqual(statusOf(item), { group: "needs", sub: "agent-idle" });
  assert.match(trackFacts("needs", row).line, /Reply to continue, or choose Remove worktree/);
  const action = rowAction({ key: "needs" }, row, here);
  assert.equal(action.ask, "reply");
  assert.deepEqual(action.remove, { kind: "remove", label: "Remove worktree" });
  const remove = actsOf({ key: "needs" }, row, { here, up: true }).find((a) => a.label === "Remove worktree");
  assert.deepEqual(remove, { label: "Remove worktree", post: "/next", fields: { key: row.key, repo: here.root, branch: "feat/x", step: "Remove worktree" }, nokey: true });
  for (const status of ["idle", "done"]) {
    item.agents = [{ mux: "relay", status }];
    assert.ok(rowAction({ key: "needs" }, row, here).remove);
  }
  for (const status of ["working", "blocked", "unknown"]) {
    item.agents = [{ status }];
    assert.equal(rowAction({ key: "needs" }, row, here).remove, null);
  }
  item.agents = [];
  for (const change of [{ dirty: true }, { pr: { number: 1 } }, { requests: [{}] }, { ahead: 1 }]) {
    assert.equal(rowAction({ key: "needs" }, { ...row, item: { ...item, ...change } }, here).remove, null);
  }
});
