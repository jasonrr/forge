// What a tap on a row of Home opens: the track for Needs you and In progress, the worktree's space for a done row.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, view, drawing, find } from "./fake-herdr.js";

const it = { path: "/w/a", branch: "feat/a", repo: "forge", root: "/r/forge", on: null, agents: [], issues: [], group: "flight" };
function tapRow(key, spaces = []) {
  const ran = [], h = view({ doneOpen: true });
  Object.assign(herdr, { run: (...a) => ran.push(a), spaces });
  h.core = { loaded: true, repos: [], knownRepos: () => [], agentList: () => null, musterOf: () => null, homeLanes: () => ({ errs: [], musterErrs: [], lanes: [{ key, title: key, count: 1, rows: [{ key: "k", lane: key, title: "A", meta: "", item: it }] }] }) };
  Object.assign(h, { data: { worktrees: [] }, drawn: new Set(), hereRepo: () => null, syncBadge() {} });
  find(drawing(() => h.renderHome(cx)), "r-k").click(null, cx);
  return ran;
}
const opened = ["tab.new", { name: "forge · feat/a", mod: "forge", props: { view: "track", track: "/w/a", root: "/r/forge", on: null } }];

for (const key of ["needs", "flight"]) test(`${key}: a tap opens the track, and selects its tab when it is open`, () => {
  assert.deepEqual(tapRow(key), [opened]);
  assert.deepEqual(tapRow(key, [{ id: "s", tabs: [{ id: "t9", named: true, name: "forge · feat/a" }] }]), [["tab.select", { id: "t9" }]]);
});
test("done: a tap still goes to the worktree's space", () => assert.deepEqual(tapRow("done"), [["space.new", { folder: "/w/a", machine: "" }]]));
