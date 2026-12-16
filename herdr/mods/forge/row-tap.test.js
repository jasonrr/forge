// What a tap on a row of Home opens: the track for Needs you and In progress, the worktree's space for a done row. And each live row's button to its tab.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, view, drawing, find } from "./fake-herdr.js";

const it = { path: "/w/a", branch: "feat/a", repo: "forge", root: "/r/forge", on: null, agents: [], issues: [], group: "flight" };
// One row with that item in the lane `key`, drawn by the real renderHome.
function home(key, item = it, tabs = []) {
  const ran = [], h = view({ doneOpen: true });
  Object.assign(herdr, { run: (...a) => ran.push(a), spaces: [{ id: "s", active: true, tabs }] });
  h.core = { loaded: true, repos: [], knownRepos: () => [], agentList: () => null, musterOf: () => null, homeLanes: () => ({ errs: [], musterErrs: [], lanes: [{ key, title: key, count: 1, rows: [{ key: "k", lane: key, title: "A", meta: "", item }] }] }) };
  Object.assign(h, { data: { worktrees: [] }, drawn: new Set(), hereRepo: () => null, spaceAt: () => null, syncBadge() {} });
  const el = drawing(() => h.renderHome(cx));
  return { ran, tap: () => { find(el, "r-k").click(null, cx); return ran; }, row: () => h.order[0] };
}
const NAME = "feat/a · /w/a";

for (const key of ["needs", "flight"]) test(`${key}: a tap opens the track, and selects its tab when it is open`, () => {
  assert.deepEqual(home(key).tap(), [["tab.new", { name: NAME, mod: "forge", props: { view: "track", track: "/w/a", root: "/r/forge", on: null } }]]);
  assert.deepEqual(home(key, it, [{ id: "t9", named: true, name: NAME }]).tap(), [["tab.select", { id: "t9" }]]);
});
test("the open tab of another track with the same branch name, or on another machine, is not this track's", () => {
  for (const name of ["feat/a · /w/b", "feat/a · mini:/w/a"]) assert.equal(home("flight", it, [{ id: "t9", named: true, name }]).tap()[0][0], "tab.new", name);
});
test("done: a tap still goes to the worktree's space", () => assert.deepEqual(home("done").tap(), [["space.new", { folder: "/w/a", machine: "" }]]));
test("a live row whose own button does not go to its tab has an Open tab button", () => {
  const idle = home("flight", { ...it, agents: [{ address: "t1", status: "idle" }] });
  assert.equal(idle.row().tab.label, "Open agent");
  idle.row().tab.go(); assert.deepEqual(idle.ran, [["agent.focus", { terminal: "t1" }]]);
  const none = home("flight"); assert.equal(none.row().tab.label, "Open tab"); none.row().tab.go(); assert.equal(none.ran[0][0], "space.new");
  assert.equal(home("flight", { ...it, agents: [{ address: "t1", status: "working" }] }).row().tab, null); // its own button is Open tab
  assert.equal(home("done").row().tab, null);
});
