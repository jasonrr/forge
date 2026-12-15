// The track pane's REQUESTS rail keeps the same rules as Home's Answer block (answer-block.test.js, answer-line.test.js).
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { EMPTY } from "./model.js";
import { herdr, cx, runRow, question, find, view, walk, drawing, FIELD, actions } from "./fake-herdr.js";

const LINE = "PRINTED LINE", SAID = `Answered: A · ${LINE}`; // what the fake prints, and the line Home draws for a pick of A
const ask = (id) => ({ ...question(id, "t_1"), backend: "files" });
function rail(...ids) {
  const tr = { slug: "x", branch: "fix/x", path: "/w/x", group: "needs", reason: "waits", design: null, plan: null, pr: null, merged: false, issues: [], agents: [], requests: ids.map(ask), run: { ...runRow("t_1"), backend: "files" } };
  const h = view({ core: actions(() => ({ runs: [runRow("t_1")], requests: tr.requests })), tab: "design", docs: {}, issueInfo: {}, log: [], data: { worktrees: [], drafts: [] }, base: "origin/main", track: () => tr, runTab: () => null, next: () => null, button: () => null, link: () => null, agentMenu: () => [] });
  let el; const draw = () => walk(el = drawing(() => h.renderDetail(cx)));
  return { h, tr, draw, tap: () => find(el, "rail-ask").click({}, cx), set: (...next) => { tr.requests = next.map(ask); } };
}
const answer = async (v, i, code = 0) => { herdr.exec = async () => ({ code, stdout: LINE, stderr: "" }); await v.h.sendAnswer(v.tr.requests[i], null, { picks: ["A"] }, cx); };

test("the rail: a later request does not open by itself, and the line stays until the button is tapped", async () => {
  const v = rail("q1"); v.draw(); v.tap(); assert.ok(v.draw().includes("q1 text 0"));
  await answer(v, 0); v.set(); let d = v.draw();
  assert.ok(d.includes(SAID)); assert.ok(d.includes("Close")); assert.equal(v.h.ask.open, null);
  v.set("q2"); d = v.draw(); assert.ok(!d.includes("q2 text 0")); assert.ok(d.includes(SAID)); assert.ok(d.includes("Answer"));
  v.tap(); d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.ok(!d.includes(SAID));
});
test("the rail: with no request left, Close takes the line away", async () => {
  const v = rail("q1"); v.draw(); v.tap(); v.draw(); await answer(v, 0); v.set(); v.draw();
  v.tap(); const d = v.draw();
  assert.ok(!d.includes(SAID)); assert.ok(!d.includes("REQUESTS")); assert.equal(v.h.ask.open, null);
});
test("the rail: each open request has a field, and the line is at its own request", async () => {
  const v = rail("q1"); v.draw(); v.tap(); v.draw(); v.set("q1", "q2");
  assert.equal(v.draw().filter((x) => x === FIELD).length, 2);
  await answer(v, 0, 1); const d = v.draw();
  assert.ok(d.indexOf("q1 text 0") < d.indexOf(LINE) && d.indexOf(LINE) < d.indexOf("q2 text 0")); assert.equal(d.filter((x) => x === LINE).length, 1);
});
test("the rail: another run's line does not show in this pane", () => {
  const v = rail(); v.h.ask.said = { id: "q9", card: "t_OTHER", text: LINE, bad: false };
  const d = v.draw();
  assert.ok(!d.includes(SAID)); assert.ok(!d.includes("REQUESTS"));
});

// The pane the rail test draws with the real button and next step; trOver and hOver change the track and the view.
function pane(trOver = {}, hOver = {}) {
  const tr = { slug: "x", branch: "fix/x", path: "/w/x", group: "needs", reason: "waits", design: null, plan: null, pr: null, merged: false, issues: [], agents: [], requests: [], run: null, ...trOver };
  const h = view({ core: actions(() => ({ runs: [], requests: [] })), tab: "design", docs: {}, issueInfo: {}, log: [], data: { worktrees: [], drafts: [] }, base: "origin/main", track: () => tr, ...hOver });
  const el = drawing(() => h.renderDetail(cx));
  return { strings: walk(el), el };
}
const after = (s, from) => s.slice(s.indexOf(from));
const inOrder = (s, words) => words.reduce((at, w) => { const i = s.indexOf(w, at); assert.ok(i >= at, `${w} is missing or out of order`); return i + 1; }, 0);

test("the pane: the state, then plan, pull request, agents and latest commit", () => {
  const ask = { ...question("q1", "t_1"), backend: "files" };
  const { strings } = pane({ requests: [ask], run: { ...runRow("t_1"), backend: "files" } });
  inOrder(after(strings, "Your move"), ["Your move", "Answer the request", "waits", "Plan", "Pull request", "Agents", "Latest commit"]);
});
test("the pane: a track with nothing yet says so in each section", () => {
  const { strings } = pane();
  for (const w of [EMPTY.plan, EMPTY.pr, "No agent is on this track.", EMPTY.commit]) assert.ok(strings.includes(w), w);
});
test("the pane: a failed check is named", () => {
  const pr = { number: 7, isDraft: false, state: "OPEN", title: "t", body: "", url: "u", checks: { passed: 3, failed: 1, running: 0 } };
  assert.ok(pane({ pr }).strings.includes("1 failed"));
});
test("the pane: the old section words are gone", () => {
  const { strings } = pane({ agents: [{ address: "t1", status: "working" }] }, { log: [["abc", "a subject", "1h ago"]] });
  for (const w of ["WAITING ON", "NEXT STEP", "AGENTS ON THIS TRACK", "ACTIVITY"]) assert.ok(!strings.includes(w), w);
});
test("the pane: an empty design tab with an agent step has the button, an empty pr tab has none", () => {
  const d = pane();
  assert.ok(find(d.el, "mk-design")); assert.ok(d.strings.includes(EMPTY.tab.design[0])); assert.ok(d.strings.includes(EMPTY.tab.design[1]));
  const p = pane({}, { tab: "pr" });
  assert.equal(find(p.el, "mk-pr"), undefined); assert.ok(p.strings.includes(EMPTY.tab.pr[0])); assert.ok(p.strings.includes(EMPTY.tab.pr[1]));
});
test("the pane: the latest commit and the count of all of them", () => {
  const { strings } = pane({}, { log: [["abc", "first subject", "1h ago"], ["def", "second", "2h ago"]] });
  assert.ok(strings.includes("first subject")); assert.ok(strings.includes("All 2 commits"));
});
