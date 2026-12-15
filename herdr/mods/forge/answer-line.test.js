// Where Home draws the line that an answer or a Reply printed, and who has the keyboard when a slow command ends.
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, question, slowExec, home, REPLY } from "./fake-herdr.js";

const LINE = "PRINTED LINE", SAID = `Answered: A · ${LINE}`; // what the fake prints, and the line Home draws for a pick of A
const prints = (code = 0) => { herdr.exec = async () => ({ code, stdout: LINE, stderr: "" }); };
const two = () => home({ runs: [runRow("t_1"), runRow("t_2")], requests: [question("q1", "t_1"), question("q2", "t_2")] });
const pick = (v, id) => v.h.sendAnswer(v.q(id), null, { picks: ["A"] }, cx);
const between = (d, line, a, b) => { const i = d.indexOf(line); assert.ok(i > d.indexOf(a), `${line} is after ${a}: ${d}`); assert.ok(i < d.indexOf(b), `${line} is before ${b}: ${d}`); assert.equal(d.filter((x) => x === line).length, 1); };

test("the line is at its request while that request is open", async () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1"), question("q2", "t_1")] });
  v.draw(); v.open("t_1"); v.draw(); prints(1); await pick(v, "q1");
  between(v.draw(), LINE, "q1 text 0", "q2 text 0");
});
test("the request is gone: the line is under the row of the same run", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_1"), runRow("t_2")], requests: [question("q2", "t_2")] };
  between(v.draw(), SAID, "Run t_1", "Run t_2");
});
test("the request is gone, another of the same run is open: the line is under the row, not at the other request", async () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1"), question("q2", "t_1")] });
  v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_1")], requests: [question("q2", "t_1")] };
  between(v.draw(), SAID, "Run t_1", "q2 text 0");
});
test("the run left the lists: the line still shows, and Escape takes it away", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_2")], requests: [question("q2", "t_2")] };
  assert.ok(v.draw().includes(SAID));
  assert.equal(v.h.homeKey({ keystroke: "escape" }, cx), true);
  assert.ok(!v.draw().includes(SAID));
  assert.equal(v.h.homeKey({ keystroke: "escape" }, cx), false); // nothing left to close: Escape is not Home's
});
test("opening another block takes the line away", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); prints(); await pick(v, "q1");
  v.box.status = { runs: [runRow("t_1"), runRow("t_2")], requests: [question("q2", "t_2")] };
  v.draw(); v.open("t_2");
  assert.ok(!v.draw().includes(SAID));
});
test("a slow answer that ends under another open block: its line is with its own run only, and Escape takes it away with no block open", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); const end = slowExec(), slow = pick(v, "q1");
  v.open("t_2"); v.draw(); end(LINE, 1); await slow;
  between(v.draw(), LINE, "Run t_1", "Run t_2"); // t_1 is still in the lists
  v.box.status = { runs: [runRow("t_2")], requests: [question("q2", "t_2")] };
  const d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.ok(!d.includes(SAID)); // t_1 left: never beside q2
  v.open("t_2"); assert.ok(!v.draw().includes(SAID)); // closing a block takes the line away too
  Object.assign(v.h.ask, { open: null, said: { id: "q1", card: "t_1", text: LINE, bad: true } });
  assert.ok(v.draw().includes(LINE)); v.h.homeKey({ keystroke: "escape" }, cx); assert.ok(!v.draw().includes(LINE));
});
test("the end of a slow answer leaves the keyboard with the field or the terminal the person uses", async () => {
  let v = two(); v.draw(); v.open("t_1"); v.draw(); let end = slowExec(), slow = pick(v, "q1");
  v.open("t_2"); v.draw(); v.h.ask.notes.q2.ons.focus(); end(LINE); await slow;
  assert.equal(v.h.ask.typing, "q2"); assert.equal(v.h.focused, 0);
  v = two(); v.draw(); v.open("t_1"); v.draw(); end = slowExec(); slow = pick(v, "q1");
  herdr.terminal = "x"; end(LINE); await slow; herdr.terminal = null;
  assert.equal(v.h.focused, 0);
});
test("an answer typed in its own field gives the keyboard back to Home", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); const s = v.h.ask.notes.q1; s.ons.focus(); s.v = "yes"; prints();
  await v.h.sendAnswer(v.q("q1"), null, { text: s.value() }, cx);
  assert.equal(v.h.ask.typing, false); assert.equal(v.h.focused, 1);
});
test("the blur of one field does not clear the focus of the next", () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1"), question("q2", "t_1")] }); v.draw(); v.open("t_1");
  const { q1, q2 } = v.h.ask.notes; q1.ons.focus(); q2.ons.focus(); q1.ons.blur();
  assert.equal(v.h.ask.typing, "q2");
});
test("the end of one answer does not stop the spinner of another", async () => {
  const v = two(); v.draw(); v.open("t_1"); v.draw(); const end1 = slowExec(), first = pick(v, "q1");
  v.open("t_2"); v.draw(); const end2 = slowExec(), second = pick(v, "q2");
  end1(LINE); await first; assert.deepEqual([...v.h.ask.busy], ["q2"]);
  end2(LINE); await second; assert.equal(v.h.ask.busy.size, 0);
});
test("Reply: the line is at its field, and a slow Reply leaves another run's Reply field alone", async () => {
  const runs = [runRow("t_1", { reply: true }), runRow("t_2", { reply: true })], v = home({ runs, requests: [] });
  v.draw(); v.open("t_1"); prints(); await v.h.sendReply(v.row("t_1").run, null, "go on", cx);
  let d = v.draw(); between(d, LINE, REPLY, "Run t_2");
  const end = slowExec(), slow = v.h.sendReply(v.row("t_1").run, null, "go on", cx);
  v.open("t_2"); v.draw(); const field = v.h.ask.notes.reply; field.ons.focus(); field.v = "half a mess";
  assert.ok(v.draw().includes(REPLY)); // t_1 sends: t_2's field is not a spinner
  end(LINE); await slow;
  assert.equal(field.v, "half a mess"); assert.equal(v.h.ask.typing, "t_2"); assert.equal(v.h.focused, 1); // 1: the first Reply, which ended in its own block
  d = v.draw(); between(d, LINE, "Run t_1", "Run t_2");
});
