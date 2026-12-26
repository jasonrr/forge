// The forge.open mark, read by the forge-open mod (docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md): web Home's tap changes a label on the agent's terminal, and this mod's look in each Herdr window shows that agent.
import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

// A stand-in for Herdr's modules, as herdr/mods/forge/fake-herdr.js does it: main.js imports "gpui-kit" and "herdr", which only exist inside Herdr.
const herdr = globalThis.FAKE_HERDR = {};
const STUB = `
export class View {}
export const div = () => ({ div: true });
const H = () => globalThis.FAKE_HERDR;
export const checking = () => H().checking;
export const terminals = () => H().terminals;
export const run = (...a) => H().run(...a);
export const exec = (...a) => H().exec(...a);
`;
registerHooks({
  resolve: (s, c, n) => (["gpui-kit", "herdr"].includes(s) ? { url: "stub:herdr", format: "module", shortCircuit: true } : n(s, c)),
  load: (u, c, n) => (u === "stub:herdr" ? { format: "module", source: STUB, shortCircuit: true } : n(u, c)),
});
const { default: ForgeOpen } = await import("./main.js"); // after the hooks: a static import would load first
const { openMarks } = await import("./marks.js");

const T = (address, v) => ({ address, labels: v === undefined ? {} : { "forge.open": v } });
function looker({ checking = false } = {}) {
  const ran = [], execs = [], timers = [];
  Object.assign(herdr, { checking, terminals: [], run: (...a) => ran.push(a), exec: async (...a) => { execs.push(a); return { code: 0, stdout: "", stderr: "" }; } });
  const v = new ForgeOpen();
  v.init({}, { timer: { every: (ms, f) => timers.push([ms, f]) } });
  return { v, ran, execs, timers, look: (terminals) => { herdr.terminals = terminals; v.look(); } };
}

test("openMarks: a first sight only remembers, a changed value goes, lowest value first", () => {
  const a = openMarks(new Map(), [T("t1", "5"), T("t2")]);
  assert.deepEqual(a.go, []);
  const b = openMarks(a.seen, [T("t1", "7"), T("t2", "6"), T("t3", "9")]);
  assert.deepEqual(b.go, ["t2", "t1"]); // t3 is a first sight
  for (const terminals of [[T("t1", "9"), T("t2", "10")], [T("t2", "10"), T("t1", "9")]]) {
    assert.deepEqual(openMarks(new Map([["t1", null], ["t2", null]]), terminals).go, ["t1", "t2"]);
  }
  assert.deepEqual(openMarks(b.seen, null), { seen: new Map(), go: [] });
});
test("init starts one look each second, and its callback looks", () => {
  const l = looker();
  assert.equal(l.timers.length, 1); assert.equal(l.timers[0][0], 1000);
  herdr.terminals = [T("t1")]; l.timers[0][1]();
  herdr.terminals = [T("t1", "1")]; l.timers[0][1]();
  assert.deepEqual(l.ran, [["agent.focus", { terminal: "t1" }]]);
});
test("under herdr-app check, init starts no timer", () => {
  assert.deepEqual(looker({ checking: true }).timers, []);
});
test("render draws an empty block", () => {
  assert.deepEqual(looker().v.render(), { div: true });
});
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
  for (const terminals of [[T("t1", "9"), T("t2", "10")], [T("t2", "10"), T("t1", "9")]]) {
    const l = looker();
    l.look([T("t1"), T("t2")]);
    l.look(terminals);
    assert.deepEqual(l.ran, [["agent.focus", { terminal: "t2" }]]);
  }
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
