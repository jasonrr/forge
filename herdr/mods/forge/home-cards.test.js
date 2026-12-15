// Native Home draws Needs you and In progress rows as cards, and the empty lanes with EMPTY's words.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, view, drawing, find, walk } from "./fake-herdr.js";
import { EMPTY } from "./model.js";

const it = { path: "/w/a", branch: "feat/a", repo: "forge", root: "/r/forge", on: null, agents: [], issues: [], group: "needs", reason: "Review the design", progress: { done: 1, total: 3 } };
function home(lanes, over = {}) {
  const opened = [], h = view({ doneOpen: true, openStart: (...a) => opened.push(a) });
  Object.assign(herdr, { run: () => {}, spaces: [{ id: "s", active: true, tabs: [] }] });
  h.core = { loaded: true, repos: [], knownRepos: () => [], agentList: () => null, musterOf: () => null, homeLanes: () => ({ errs: [], musterErrs: [], lanes }) };
  Object.assign(h, { data: { worktrees: [] }, drawn: new Set(), hereRepo: () => null, spaceAt: () => null, syncBadge() {}, ...over });
  return { h, opened, el: drawing(() => h.renderHome(cx)) };
}
const lane = (key, rows) => ({ key, title: key, count: rows.length, rows });
const row = (key, l, item = it) => ({ key, lane: l, title: "Title " + key, meta: "m", item });

test("a Needs you row draws the tone label, title, reason and each fact", () => {
  const text = walk(home([lane("needs", [row("k", "needs")])]).el);
  const at = (s) => text.indexOf(s);
  assert.ok(at("Your move") >= 0 && at("Your move") < at("Title k") && at("Title k") < at("Review the design") && at("Review the design") < at("forge") && at("forge") < at("1 of 3 tasks"), text.join("|"));
});
test("a backlog row and a done row draw no tone label", () => {
  const text = walk(home([lane("backlog", [{ key: "b", lane: "backlog", dense: true, title: "Issue", meta: "m", ref: "#1", issue: { number: 1 } }]), lane("done", [row("d", "done", { ...it, group: "done", merged: true, pr: { number: 1, state: "MERGED" } })])]).el);
  assert.ok(!text.includes("Done") && !text.includes("Your move") && !text.includes("Agent's move"), text.join("|"));
});
test("empty lanes say what to do", () => {
  const { el, opened } = home([lane("needs", [])]);
  const text = walk(el);
  for (const s of [EMPTY.needs, EMPTY.flightTitle, EMPTY.flightText, EMPTY.done]) assert.ok(text.includes(s), s);
  find(el, "empty-start").click(null, cx);
  assert.deepEqual(opened, [[null, null, null]]);
  assert.ok(find(el, "empty-start"));
});
test("a tap on a card still opens the track", () => {
  const { el } = home([lane("needs", [row("k", "needs")])]);
  assert.ok(find(el, "r-k").click && find(el, "x-k"));
});
