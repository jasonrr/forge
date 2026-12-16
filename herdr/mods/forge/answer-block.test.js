// The open Answer block belongs to the requests the person opened, not to the row it is drawn under.
// Design: docs/decisions/2026-12-11-home-answer-block-follows-its-request.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, runRow, question, find, home, FIELD, REPLY, walk, lastToast } from "./fake-herdr.js";

const LINE = "PRINTED LINE", SAID = `Answered: A · ${LINE}`; // what the fake prints, and the line Home draws for a pick of A
const one = (...ids) => ({ runs: [runRow("t_1")], requests: ids.map((id) => question(id, "t_1")) });
const opened = (...ids) => { const v = home(one(...ids)); v.draw(); v.open("t_1"); v.draw(); return v; };
const answer = async (v, id) => { herdr.exec = async () => ({ code: 0, stdout: LINE, stderr: "" }); await v.h.sendAnswer(v.q(id), null, { picks: ["A"] }, cx); };
const fields = (d) => d.filter((x) => x === FIELD).length;

test("#448: the row left the lists: the block is closed, its line stays, and a later request of the run does not open by itself", async () => {
  const v = opened("q1"), field = v.h.ask.notes.q1; await answer(v, "q1");
  v.box.status = { runs: [], requests: [] };
  assert.ok(v.draw().includes(SAID)); assert.equal(v.h.ask.open, null); assert.equal(v.h.ask.card, null); assert.equal(field.released, false); // a render releases nothing
  v.box.status = one("q2"); const d = v.draw();
  assert.ok(!d.includes("q2 text 0")); assert.ok(d.indexOf(SAID) > d.indexOf("Run t_1")); // the old line, under its run's row
  v.open("t_1"); const e = v.draw(); assert.ok(e.includes("q2 text 0")); assert.equal(fields(e), 1); assert.ok(!e.includes(SAID));
  assert.equal(field.released, true); // the next tap does
});
test("#448: the same when the row stays with no request for a while", async () => {
  const v = opened("q1"); await answer(v, "q1");
  v.box.status = { runs: [runRow("t_1", { state: "working" })], requests: [] };
  assert.ok(v.draw().includes(SAID)); assert.ok(v.row("t_1")); assert.equal(v.h.ask.open, null);
  v.box.status = one("q2"); assert.ok(!v.draw().includes("q2 text 0"));
});
test("#448: the same when the next status has a new request in place of the old one", () => {
  const v = opened("q1"); v.box.status = one("q2");
  assert.ok(!v.draw().includes("q2 text 0")); assert.equal(v.h.ask.open, null);
});
test("#130: a request that comes while the block is open gets its own field, and typed text stays", () => {
  const v = opened("q1"), field = v.h.ask.notes.q1; field.v = "half an ans";
  v.box.status = one("q1", "q2"); const d = v.draw(); assert.ok(d.includes("q2 text 0")); assert.equal(fields(d), 2);
  v.draw(); assert.equal(v.h.ask.notes.q1, field); assert.equal(field.v, "half an ans"); assert.equal(field.released, false);
  v.box.status = one("q2"); assert.ok(v.draw().includes("q2 text 0")); // the person saw q2 in the open block: it stays open
  assert.deepEqual(Object.keys(v.h.ask.notes), ["q2"]); assert.equal(field.released, false);
  v.open("t_1"); assert.equal(v.h.ask.open, null); assert.equal(field.released, true); assert.deepEqual(v.h.ask.dropped, []); // closing releases all of them
});
test("#130: a new field sends the answer of its own request", async () => {
  const v = opened("q1"); v.box.status = one("q1", "q2"); v.draw();
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args.join(" ")); return { code: 0, stdout: LINE, stderr: "" }; };
  const s = v.h.ask.notes.q2; s.v = "yes"; await s.ons.submit({}, cx);
  assert.equal(seen.length, 1); assert.match(seen[0], /q2/);
});
test("two requests that come before the next tap: the first takes the spare field, the second gets its field from a button", async () => {
  const v = opened("q1"); v.box.status = one("q1", "q2", "q3"); let d = v.draw();
  assert.ok(d.includes("q3 text 0")); assert.equal(fields(d), 2); assert.equal(v.h.ask.notes.q3, undefined);
  const kept = v.h.ask.notes.q2; kept.v = "half an ans";
  find(v.h.requestBlock(v.q("q3"), null), "rq-q3-write").click({}, cx);
  d = v.draw(); assert.equal(fields(d), 3); assert.equal(v.h.ask.notes.q2, kept); assert.equal(kept.v, "half an ans");
  assert.equal(find(v.h.requestBlock(v.q("q3"), null), "rq-q3-write"), undefined); // the button is gone
  v.box.status = one("q1", "q2", "q3", "q4"); assert.equal(fields(v.draw()), 4); // that tap made a new spare too
});
test("an unready choice is a disabled button: its click runs nothing, the other choice still answers", () => {
  const v = opened("q1"), ran = []; herdr.exec = async (...a) => { ran.push(a); return { code: 0, stdout: LINE, stderr: "" }; };
  v.box.status = { runs: [runRow("t_1")], requests: [{ ...question("q1", "t_1"), unready: { label: "A", why: "x", stuck: false } }] }; v.draw();
  const dead = find(v.h.requestBlock(v.q("q1"), null), "rq-q1-0-0"), live = find(v.h.requestBlock(v.q("q1"), null), "rq-q1-0-1");
  if (dead.click) dead.click({}, cx); else assert.equal(typeof dead.click, "undefined");
  assert.equal(ran.length, 0); live.click({}, cx); assert.equal(ran.length, 1);
});
test("a later request gets the field of its own kind", () => {
  const v = opened("q1"), late = (id, over) => ({ ...question(id, "t_1"), ...over });
  v.box.status = { runs: [runRow("t_1")], requests: [question("q1", "t_1"), late("p1", { kind: "permission", questions: [], choices: [] }), late("b1", { kind: "build" })] };
  const d = v.draw(); assert.ok(d.includes("[field reason, if you deny]")); assert.ok(d.includes("[field or type what to change: it is sent back]")); assert.equal(fields(d), 1);
});
test("a request with many questions has no note field and no button for one", () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1", 2)] }); v.draw(); v.open("t_1");
  assert.equal(fields(v.draw()), 0); assert.equal(find(v.h.requestBlock(v.q("q1"), null), "rq-q1-write"), undefined);
});
test("a focused field whose request left gives Home's keys back, and only that field", () => {
  const v = opened("q1", "q2"); v.h.ask.notes.q1.ons.focus(); v.box.status = one("q2"); v.draw(); assert.equal(v.h.ask.typing, false);
  const w = opened("q1", "q2"); w.h.ask.notes.q2.ons.focus(); w.box.status = one("q2"); w.draw(); assert.equal(w.h.ask.typing, "q2");
});
test("#130: a pick is kept by request id, then question", () => {
  const v = home({ runs: [runRow("t_1")], requests: [question("q1", "t_1", 2), question("q2", "t_1", 2)] }); v.draw(); v.open("t_1");
  find(v.h.requestBlock(v.q("q1"), null), "rq-q1-1-1").click({ }, cx);
  const p = v.h.ask.picks; assert.equal(p.q1[1], "B"); assert.equal(p.q1[0], undefined); assert.equal(p.q2, undefined);
});
test("a request that comes while a Reply field is open does not open by itself", () => {
  const v = home({ runs: [runRow("t_1", { reply: true })], requests: [] }); v.draw(); v.open("t_1"); assert.ok(v.draw().includes(REPLY));
  v.box.status = one("q1"); const d = v.draw();
  assert.ok(!d.includes("q1 text 0")); assert.ok(!d.includes(REPLY)); assert.equal(v.h.ask.open, null);
});
test("the block follows its run to the row's new key", () => {
  const v = opened("q1"), key = v.h.ask.open; v.h.ask.open = "t::/wt/gone";
  assert.ok(v.draw().includes("q1 text 0")); assert.equal(v.h.ask.open, key);
});

test("a cleanup request is a row of its own: its Answer block asks before Back up and remove, and its run's row has no Answer", async () => {
  const kept = { id: "k1", kind: "cleanup", run_card: "t_1", run: { repo: "o/forge", branch: "fix/t_1" }, questions: [{ text: "2 files are not committed in fix/t_1", multi: false }], choices: [["Back up and remove", "Keep it"]] };
  const v = home({ runs: [runRow("t_1", { state: "working" })], requests: [kept] }); v.draw();
  assert.notEqual(v.row("t_1").act?.label, "Answer"); assert.deepEqual(v.row("t_1").requests, []);
  const row = v.h.order.find((r) => r.key === "cleanup::k1");
  assert.equal(row.title, "Workspace kept in forge"); assert.equal(row.act.label, "Answer");
  row.act.go(cx); assert.ok(v.draw().includes("2 files are not committed in fix/t_1"));
  assert.equal(find(v.h.requestBlock(v.q("k1"), null), "rq-k1-write"), undefined); assert.equal(fields(v.draw()), 0); // it takes a choice only
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  find(v.h.requestBlock(v.q("k1"), null), "rq-k1-0-0").click({}, cx);
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(v.h.ask.confirm, "k1"); assert.ok(v.draw().includes("Back up and remove? The run is archived, and its workspace is removed after a backup.")); assert.deepEqual(seen, []);
  find(v.h.requestBlock(v.q("k1"), null), "rq-k1-merge").click({}, cx);
  await new Promise((r) => setTimeout(r, 10));
  assert.deepEqual(seen, [["decisions", "answer", "k1", "--choice=Back up and remove"]]);
});

const tick = () => new Promise((r) => setTimeout(r, 0));
const mergeReq = (result) => ({ id: "b1", kind: "build", run_card: "t_1", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], checks: { head: "abc", result, at: 1 }, release: null });

test("a Merge on a request that changed runs nothing and asks again, with the checks of now (design 2026-12-13)", async () => {
  const v = home({ runs: [runRow("t_1", { base: "main" })], requests: [mergeReq("passed")] }); v.draw(); v.open("t_1"); v.draw();
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-0-0").click({}, cx); await tick();
  assert.equal(v.h.ask.confirm, "b1"); assert.ok(v.draw().includes("Merge now, as it stands? Nothing is deployed. Checks: passed.")); assert.deepEqual(seen, []);
  v.box.status = { runs: [runRow("t_1", { base: "main" })], requests: [mergeReq("the check lint did not pass")] }; v.draw();
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-merge").click({}, cx); await tick();
  const d = v.draw();
  assert.deepEqual(seen, []); assert.ok(d.includes("Merge now, as it stands? Nothing is deployed. Checks: the check lint did not pass.")); assert.ok(d.includes("This request changed. Nothing ran yet."));
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-merge").click({}, cx); await tick();
  assert.deepEqual(seen, [["decisions", "answer", "b1", "--choice=Merge"]]); assert.equal(v.h.ask.confirm, null);
});

test("a pick that is not one of the request's choices runs nothing and says so", async () => {
  const v = opened("q1"), seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  await v.h.sendAnswer(v.q("q1"), null, { picks: ["Zed"] }, cx);
  assert.deepEqual(seen, []); assert.deepEqual(v.h.ask.said, { id: "q1", card: "t_1", text: "That choice is not one of this request's.", bad: true });
});

test("Archive: the second tap runs it through the loader core, and a refusal shows in Home's warnings", async () => {
  const v = home({ runs: [runRow("t_1", { state: "ended" })], blocked: [{ card: "t_1", reason: "the session ended" }], requests: [] }); v.draw(); // model.js runs() reads a run's blocked reason from the status's blocked list
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: "", stderr: "" }; };
  await v.h.archive({ card: "t_1" }, null, cx); assert.deepEqual(seen, []); // the first tap arms
  await v.h.archive({ card: "t_1" }, null, cx); assert.deepEqual(seen, [["archive", "t_1"]]); assert.equal(lastToast(v.h), null);
  v.box.status = { runs: [runRow("t_1", { state: "working" })], requests: [] };
  await v.h.archive({ card: "t_1" }, null, cx); await v.h.archive({ card: "t_1" }, null, cx);
  assert.equal(lastToast(v.h), "That run cannot be archived now."); assert.equal(seen.length, 1);
});

test("two taps before the block is drawn again send one answer, and one Reply", async () => {
  const v = home({ runs: [runRow("t_1", { reply: true })], requests: [question("q1", "t_1")] }); v.draw(); v.open("t_1"); v.draw();
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); await tick(); return { code: 0, stdout: LINE, stderr: "" }; };
  const q = v.q("q1"), pick = { picks: [q.choices[0][0]] };
  await Promise.all([v.h.sendAnswer(q, null, pick, cx), v.h.sendAnswer(q, null, pick, cx)]); assert.equal(seen.length, 1);
  await Promise.all([v.h.sendReply({ card: "t_1" }, null, "go", cx), v.h.sendReply({ card: "t_1" }, null, "go", cx)]); assert.equal(seen.length, 2);
  assert.equal(v.h.ask.busy.size, 0);
});

test("a tap on one request frees no other that still sends, and an answer that ends closes only its own confirm", async () => {
  const v = home({ runs: [runRow("t_1", { base: "main" })], requests: [question("q1", "t_1"), mergeReq("passed")] }); v.draw(); v.open("t_1"); v.draw();
  let end; const seen = []; herdr.exec = (_cmd, args) => { seen.push(args[2]); return new Promise((r) => { end = () => r({ code: 0, stdout: LINE, stderr: "" }); }); };
  const q = v.q("q1"), pick = { picks: [q.choices[0][0]] }, first = v.h.sendAnswer(q, null, pick, cx);
  find(v.h.requestBlock(v.q("b1"), null), "rq-b1-0-0").click({}, cx); await tick(); // only asks
  assert.equal(v.h.ask.confirm, "b1"); assert.ok(walk(v.h.requestBlock(q, null)).includes("Sending…"));
  await v.h.sendAnswer(q, null, pick, cx); assert.deepEqual(seen, ["q1"]);
  end(); await first; assert.equal(v.h.ask.confirm, "b1"); assert.equal(v.h.ask.busy.size, 0);
});

test("#573: a picked choice that left a multi-pick request is dropped when the answer is sent", async () => {
  const multi = (choices) => ({ id: "m1", kind: "question", run_card: "t_1", questions: [{ text: "Which?", multi: true }, { text: "And?" }], choices: [choices, ["X", "Y"]] });
  const v = home({ runs: [runRow("t_1")], requests: [multi(["A", "B"])] }); v.draw(); v.open("t_1"); v.draw();
  const tap = (name) => find(v.h.requestBlock(v.q("m1"), null), `rq-m1-${name}`).click({}, cx);
  tap("0-0"); tap("0-1"); tap("1-0"); // A and B, then X
  v.box.status = { runs: [runRow("t_1")], requests: [multi(["A", "C"])] }; v.draw(); // B is gone from the request
  const seen = []; herdr.exec = async (_cmd, args) => { seen.push(args); return { code: 0, stdout: LINE, stderr: "" }; };
  tap("answer"); await tick();
  assert.deepEqual(seen, [["decisions", "answer", "m1", '--choice=["A"]', "--choice=X"]]);
});
