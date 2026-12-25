import { test } from "node:test";
import assert from "node:assert/strict";
import { follow } from "./watch.js";

const tick = () => new Promise((r) => setImmediate(r));
function rig(initial = ["/a"], gone = [], up = true) {
  const timers = [], streams = [], watches = [], changes = [];
  let paths = initial, absent = new Set(gone);
  const st = (fn, ms) => { const t = { fn, ms, cleared: false }; timers.push(t); return t; };
  const ct = (t) => { t.cleared = true; };
  const stream = (cmd, args) => {
    const s = { cmd, args, lines: [], ends: [], stopped: false };
    s.push = (l) => s.lines.forEach((f) => f(l));
    s.end = () => s.ends.forEach((f) => f());
    streams.push(s);
    return { onLine: (f) => s.lines.push(f), onEnd: (f) => s.ends.push(f), stop: () => { s.stopped = true; } };
  };
  const watchDir = (p, onEvent, onGone) => {
    if (absent.has(p)) throw new Error("ENOENT");
    const w = { p, fire: onEvent, gone: onGone, closed: false };
    watches.push(w);
    return { close: () => { w.closed = true; } };
  };
  const events = async (have) => (r.up && !have.has("herdr-app") ? [{ name: "herdr-app", stream: stream("hc", ["events", "--json"]), skipFirst: true }] : []);
  const r = { up };
  const f = follow({ events, watchDir, paths: () => paths, onChange: () => changes.push(1), wait: 500, setTimeout: st, clearTimeout: ct });
  return Object.assign(r, { f, timers, streams, watches, changes, setPaths: (p) => { paths = p; }, absent });
}
const pending = (r) => r.timers.filter((t) => !t.cleared && !t.fired);
const fire = (t) => { t.fired = true; t.fn(); };

test("the first hc events line is no change, the second is one", async () => {
  const r = rig(); await tick();
  assert.deepEqual([r.streams[0].cmd, r.streams[0].args], ["hc", ["events", "--json"]]);
  r.streams[0].push('{"seq":1,"terminals":[]}');
  assert.equal(r.timers.length, 0);
  r.streams[0].push('{"seq":2}');
  assert.equal(r.timers.length, 1);
  fire(r.timers[0]);
  assert.equal(r.changes.length, 1);
});

test("three events inside wait give one onChange and one timer", () => {
  const r = rig();
  r.watches[0].fire(); r.watches[0].fire(); r.watches[0].fire();
  assert.equal(r.timers.length, 1);
  assert.equal(r.timers[0].ms, 500);
  fire(r.timers[0]);
  assert.equal(r.changes.length, 1);
});

test("an event after the timer fired starts a new timer", () => {
  const r = rig();
  r.watches[0].fire(); fire(r.timers[0]);
  r.watches[0].fire();
  assert.equal(r.timers.length, 2);
  fire(r.timers[1]);
  assert.equal(r.changes.length, 2);
});

test("sync opens a new path, closes one that left, never opens twice", () => {
  const r = rig(["/a"]);
  r.f.sync();
  assert.equal(r.watches.length, 1);
  r.setPaths(["/b"]);
  r.f.sync(); r.f.sync();
  assert.deepEqual(r.watches.map((w) => [w.p, w.closed]), [["/a", true], ["/b", false]]);
});

test("a watchDir that throws is tried again at the next sync", () => {
  const r = rig(["/a"], ["/a"]);
  r.f.sync();
  assert.equal(r.watches.length, 0);
  r.absent.clear();
  r.f.sync();
  assert.equal(r.watches.length, 1);
});

test("a stream that ends starts again at the next sync, and its first line is no change", async () => {
  const r = rig(); await tick();
  r.streams[0].push("full");
  r.streams[0].end();
  assert.equal(pending(r).length, 0);
  r.f.sync(); await tick();
  assert.equal(r.streams.length, 2);
  r.streams[1].push("full again");
  assert.equal(pending(r).length, 0);
  r.streams[1].push("change");
  assert.equal(pending(r).length, 1);
});

test("after stop nothing calls onChange; the stream and each watch are closed", async () => {
  const r = rig(); await tick();
  r.watches[0].fire();
  r.f.stop();
  assert.equal(r.timers[0].cleared, true);
  assert.equal(r.streams[0].stopped, true);
  assert.equal(r.watches[0].closed, true);
  r.streams[0].end();
  r.watches[0].fire();
  r.streams[0].push("a"); r.streams[0].push("b");
  assert.equal(pending(r).length, 0);
  assert.equal(r.changes.length, 0);
  r.f.sync();
  assert.equal(r.watches.length, 1);
});

test("a watch that failed (its folder removed) is opened again at the next sync", () => {
  const r = rig(["/a"]);
  r.watches[0].gone();
  r.f.sync();
  assert.deepEqual(r.watches.map((w) => w.p), ["/a", "/a"]);
});

test("with no multiplexer up nothing is started, and no timer runs (#643)", async () => {
  const r = rig(["/a"], [], false); await tick();
  assert.equal(r.streams.length, 0);
  assert.equal(pending(r).length, 0);
  r.up = true; r.f.sync(); await tick(); // the app came up: the next sync follows it
  assert.equal(r.streams.length, 1);
});

test("a stop while events() is still answering stops the streams it gives", async () => {
  let give;
  const s = { stopped: false, onLine: () => {}, onEnd: () => {}, stop: () => { s.stopped = true; } };
  const f = follow({ events: () => new Promise((res) => { give = res; }), watchDir: () => ({ close() {} }), paths: () => [], onChange() {} });
  f.stop(); give([{ name: "a", stream: s, skipFirst: true }]); await tick();
  assert.equal(s.stopped, true);
});

// Two files with a stream (skipFirst: only the first line of "a" is a full list) and one, "none", that never has one.
function many() {
  const made = [], changes = [], timers = [];
  const make = (name) => { const s = { name, lines: [], ends: [], onLine: (f) => s.lines.push(f), onEnd: (f) => s.ends.push(f), stop() {} }; made.push(s); return s; };
  const events = async (have) => ["a", "none", "b"].filter((n) => !have.has(n)).flatMap((name) => (name === "none" ? [] : [{ name, stream: make(name), skipFirst: name === "a" }]));
  const f = follow({ events, paths: () => [], onChange: () => changes.push(1), setTimeout: (fn) => { timers.push(fn); return fn; }, clearTimeout: () => {} });
  const push = (i) => { made[i].lines.forEach((fn) => fn("line")); const n = timers.length; timers.splice(0).forEach((fn) => fn()); return n; };
  return { f, made, changes, push };
}

test("a line on either stream is a change, and only a stream with skipFirst drops its first", async () => {
  const m = many(); await tick();
  assert.deepEqual([m.push(0), m.push(0)], [0, 1]);
  assert.equal(m.push(1), 1);
  assert.equal(m.changes.length, 2);
});

test("each sync starts only what is not followed: each stream once, and an ended one again", async () => {
  const m = many(); await tick();
  for (let i = 0; i < 3; i++) { m.f.sync(); await tick(); }
  assert.deepEqual(m.made.map((s) => s.name), ["a", "b"]);
  m.made[1].ends.forEach((fn) => fn());
  m.f.sync(); await tick();
  assert.deepEqual(m.made.map((s) => s.name), ["a", "b", "b"]);
});
