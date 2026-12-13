// The track pane's REQUESTS rail keeps the same rules as Home's Answer block (answer-block.test.js, answer-line.test.js).
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, question, find, view, walk, drawing, FIELD, actions } from "./fake-herdr.js";

const LINE = "PRINTED LINE";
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
  assert.ok(d.includes(LINE)); assert.ok(d.includes("Close")); assert.equal(v.h.ask.open, null);
  v.set("q2"); d = v.draw(); assert.ok(!d.includes("q2 text 0")); assert.ok(d.includes(LINE)); assert.ok(d.includes("Answer"));
  v.tap(); d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.ok(!d.includes(LINE));
});
test("the rail: with no request left, Close takes the line away", async () => {
  const v = rail("q1"); v.draw(); v.tap(); v.draw(); await answer(v, 0); v.set(); v.draw();
  v.tap(); const d = v.draw();
  assert.ok(!d.includes(LINE)); assert.ok(!d.includes("REQUESTS")); assert.equal(v.h.ask.open, null);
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
  assert.ok(!d.includes(LINE)); assert.ok(!d.includes("REQUESTS"));
});
