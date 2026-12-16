// The forge.open mark (docs/decisions/2026-12-16-web-home-agent-link.md): web Home's tap changes a label on the agent's terminal, and Home's look in each Herdr window shows that agent.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, view } from "./fake-herdr.js";

const T = (address, v) => ({ address, labels: v === undefined ? {} : { "forge.open": v } });
function looker(execs = []) {
  const ran = [], h = view({ openSeen: new Map() });
  Object.assign(herdr, { run: (...a) => ran.push(a), exec: async (...a) => { execs.push(a); return { code: 0, stdout: "", stderr: "" }; }, terminals: [] });
  return { ran, execs, look: (terminals) => { herdr.terminals = terminals; h.followOpen(); } };
}

test("a new mark shows the agent and brings the Herdr window to the front", () => {
  const l = looker();
  l.look([T("t1", "5"), T("mini/t2")]);
  assert.deepEqual(l.ran, []); assert.deepEqual(l.execs, []); // the first look only remembers
  l.look([T("t1", "5"), T("mini/t2", "6")]);
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "mini/t2" }]]);
  assert.deepEqual(l.execs, [["open", ["-b", "dev.herdr.app"]]]);
  l.look([T("t1", "5"), T("mini/t2", "6")]);
  assert.equal(l.ran.length, 1); // the same value is no second tap
});
test("two new marks in one look: only the newest is shown", () => {
  const l = looker();
  l.look([T("t1"), T("t2")]);
  l.look([T("t1", "9"), T("t2", "8")]);
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "t1" }]]);
});
test("a machine with no open program still shows the agent", async () => {
  const l = looker();
  herdr.exec = async () => { throw new Error("spawn open ENOENT"); };
  l.look([T("t1")]); l.look([T("t1", "1")]);
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "t1" }]]);
  await new Promise((r) => setTimeout(r, 0)); // the rejected exec is caught: an unhandled rejection would fail this test file
});
test("a look where Herdr throws loses only that look", () => {
  const l = looker();
  l.look([T("t1")]);
  herdr.run = () => { throw new Error("no such terminal"); };
  l.look([T("t1", "1")]); // the terminal closed before the look: no throw out of the timer
  const ran = []; herdr.run = (...a) => ran.push(a);
  l.look([T("t1", "2")]);
  assert.deepEqual(ran, [["agent.focus", { terminal: "t1" }]]);
});
