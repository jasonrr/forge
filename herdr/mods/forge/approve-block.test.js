// The approval block: Allow and Deny for a Full access run whose Codex agent asks to approve a command (docs/decisions/2026-12-16-codex-approve-from-home.md).
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, find, home } from "./fake-herdr.js";

const FIELD = "[field reason, if you deny]", LINE = "Allowed.";
const run = (approve = { text: "Bash: touch x", id: "s1" }) => runRow("t_apr", { kind: "full-access", run_state: "asking", actor: "human", why: "the agent asks you to approve: Bash: touch x", reply: false, approve });
const opened = () => { const v = home({ runs: [run()], requests: [] }); v.draw(); v.open("t_apr"); return v; };
const prints = (seen = []) => { herdr.exec = async (_cmd, args) => { seen.push(args.slice(args.indexOf("approve"))); return { code: 0, stdout: LINE, stderr: "" }; }; return seen; };
const block = (v) => v.h.approveBlock(v.row("t_apr").approve, v.row("t_apr").approve, null);

test("the row's button is Answer; a tap draws the block, a second tap closes it", () => {
  const v = home({ runs: [run()], requests: [] }); v.draw();
  assert.equal(v.h.homeView().lanes.flatMap((l) => l.rows).find((r) => r.run?.card === "t_apr").act.label, "Answer");
  v.open("t_apr"); const d = v.draw();
  for (const t of ["Permission", "Bash: touch x", "Allow", "Deny", FIELD]) assert.ok(d.includes(t), t + ": " + d);
  assert.equal(d.filter((x) => x === FIELD).length, 1);
  v.open("t_apr"); const e = v.draw(); assert.ok(!e.includes("Permission")); assert.ok(!e.includes(FIELD)); assert.equal(v.h.ask.open, null);
});
test("Allow runs the command once and the printed line is drawn under the row", async () => {
  const v = opened(), seen = prints(); v.draw();
  find(block(v), "ap-allow").click({}, cx); await new Promise((r) => setImmediate(r));
  assert.deepEqual(seen, [["approve", "t_apr", "--expect=s1", "--allow"]]);
  assert.ok(v.draw().includes(LINE));
});
test("Deny sends the typed reason", async () => {
  const v = opened(), seen = prints(); v.draw(); v.h.ask.notes.approve.v = "use mv";
  find(block(v), "ap-deny").click({}, cx); await new Promise((r) => setImmediate(r));
  assert.deepEqual(seen, [["approve", "t_apr", "--expect=s1", "--deny", "--message=use mv"]]);
});
test("a newer command is drawn, and Allow sends its id", async () => {
  const v = opened(), seen = prints(); v.draw();
  v.box.status = { runs: [run({ text: "Bash: rm -rf y", id: "s2" })], requests: [] };
  const d = v.draw(); assert.ok(d.includes("Bash: rm -rf y")); assert.ok(!d.includes("Bash: touch x"));
  find(block(v), "ap-allow").click({}, cx); await new Promise((r) => setImmediate(r));
  assert.deepEqual(seen, [["approve", "t_apr", "--expect=s2", "--allow"]]);
});
test("the approval left: no block, and Home's keys work again", () => {
  const v = opened(); v.h.ask.notes.approve.ons.focus(); assert.equal(v.h.ask.typing, "t_apr");
  v.box.status = { runs: [run(null)], requests: [] };
  const d = v.draw(); assert.ok(!d.includes("Permission")); assert.ok(!d.includes(FIELD));
  assert.equal(v.h.ask.typing, false); assert.equal(v.h.ask.open, null);
});
test("a render makes and releases no field", () => {
  const v = opened(); const f = v.h.ask.notes.approve; v.draw(); v.draw();
  assert.equal(v.h.ask.notes.approve, f); assert.equal(f.released, false);
  v.box.status = { runs: [run(null)], requests: [] }; v.draw(); assert.equal(f.released, false); // the next tap releases it
});
