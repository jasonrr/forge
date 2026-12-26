import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { movesOf, grownFrom, look, TIME } from "./app/motion.js";
import { traceOf } from "./app/logic.js";
import { CSS } from "./page.js";

const at = (place, rows) => ({ place, rows: new Map(Object.entries(rows).map(([key, [group, left, top]]) => [key, { group, left, top }])) });

test("movesOf: when a row changed its group, every row that stands elsewhere goes there from its old place", () => {
  const was = at("/ 1650", { a: ["g-work", 10, 100], b: ["g-work", 10, 50], c: ["g-idle", 10, 150] });
  assert.deepEqual(movesOf(was, at("/ 1650", { a: ["g-needs", 10, 50], b: ["g-work", 10, 100], c: ["g-idle", 10, 150] })), [{ key: "a", x: 0, y: 50 }, { key: "b", x: 0, y: -50 }]); // c did not move
  assert.deepEqual(movesOf(was, at("/ 1650", { a: ["g-work4", 300, 80], n: ["g-work", 10, 50] })), [{ key: "a", x: -290, y: 20 }]); // another column of the Floor; a new row just stands there
});

test("movesOf: a sort, a new row, a filter and another width draw with no motion", () => {
  const was = at("/ 1650", { a: ["g-work", 10, 100], b: ["g-work", 10, 50] });
  assert.deepEqual(movesOf(was, at("/ 1650", { a: ["g-work", 10, 50], b: ["g-work", 10, 100] })), []);
  assert.deepEqual(movesOf(was, at("/ 1650", { n: ["g-needs", 10, 50], a: ["g-work", 10, 150], b: ["g-work", 10, 100] })), []);
  for (const place of ["/?needs=1 1650", "/ 1280"]) assert.deepEqual(movesOf(was, at(place, { a: ["g-needs", 10, 50] })), [], place);
});

test("movesOf: while a row still moves, the next draw takes it on from where it is, though no row changed its group", () => {
  const was = at("/ 1650", { a: ["g-needs", 10, 80], b: ["g-work", 10, 100] }), now = at("/ 1650", { a: ["g-needs", 10, 50], b: ["g-work", 10, 100] });
  assert.deepEqual(movesOf(was, now, true), [{ key: "a", x: 0, y: 30 }]);
  assert.deepEqual(movesOf(was, at("/ 1280", { a: ["g-needs", 10, 50] }), true), []); // another width still just draws
});

test("grownFrom: the newest bar grows from the height it had, a new bucket from nothing, and one that is the same not at all", () => {
  const bar = (n) => { const tools = Array(24).fill(0); tools[3] = 9; tools[23] = n; return Object.fromEntries(traceOf({ step: 300, end: 0, tools, failed: Array(24).fill(0), waiting: Array(24).fill(0), commits: Array(24).fill(0) }).paths).now; };
  assert.equal(bar(0), undefined);
  assert.match(bar(9), /^M69 6h2v14h-2z$/);
  assert.deepEqual([grownFrom(undefined, bar(9)), grownFrom(bar(1), bar(9)), grownFrom(bar(9), bar(1)), grownFrom(bar(9), bar(9)), grownFrom(bar(9), undefined)], [0, 5 / 14, 0, null, null]);
});

test("each motion is under 250 ms and changes only transform and opacity; with reduced motion none runs", () => {
  const src = readFileSync(new URL("./app/motion.js", import.meta.url), "utf8");
  for (const [name, ms] of Object.entries(TIME)) assert.ok(ms < 250, name);
  assert.equal(src.split(".animate(").length, 2); // run() is the one place
  assert.ok(src.includes(".finished.then(gone, gone)")); // a ghost goes also when its motion was cancelled
  for (const [, frame] of src.matchAll(/\{ ((?:transform|opacity)[^}]*(?:\}[^}]*)?) \}/g)) assert.doesNotMatch(frame, /width|height|margin|\btop:|\bleft:/);
  assert.ok(src.indexOf("prefers-reduced-motion:reduce") > 0 && src.indexOf("prefers-reduced-motion:reduce") < src.indexOf("movesOf(was, now, moving))"));
});

test("look: the peek is copied only for a draw that closes it, unless it has a live terminal or motion is reduced", (t) => {
  let reduced = false;
  globalThis.matchMedia = () => ({ matches: reduced });
  globalThis.getComputedStyle = () => ({ transform: "none" });
  t.after(() => { delete globalThis.matchMedia; delete globalThis.getComputedStyle; });
  const peek = { cloneNode: () => "copy", querySelector: () => null, querySelectorAll: () => [] }, root = { querySelector: (s) => (s === ".track.peek" ? peek : null) };
  assert.deepEqual([look(root, "/", false, true).copy, look(root, "/", false, false).copy], ["copy", null]);
  reduced = true;
  assert.equal(look(root, "/", false, true).copy, null);
  reduced = false;
  peek.querySelector = (s) => s === ".terminal iframe" ? {} : null;
  assert.equal(look(root, "/", false, true).copy, null);
});

test("the animations of the CSS change only transform and opacity too, and a lamp glows only while an agent works", () => {
  const frames = [...CSS.matchAll(/@keyframes ([\w-]+)\{((?:[^{}]*\{[^{}]*\})+)\}/g)];
  assert.ok(frames.length >= 4);
  for (const [, name, body] of frames) for (const [, css] of body.matchAll(/\{([^{}]*)\}/g)) for (const part of css.split(";").filter(Boolean)) assert.match(part.trim(), /^(transform|opacity):/, name);
  const lamps = [...CSS.matchAll(/([^{}]*\.(?:now|g-)[^{}]*)\{([^{}]*)\}/g)].filter(([, , css]) => css.includes("animation:")).map(([, sel]) => sel.trim());
  assert.deepEqual(lamps, [".hph .now.g-work", ".hph .now.g-wrap::before", ".tph .g-work::after", ".tph .g-wrap::before"]);
  assert.ok(!CSS.includes("@starting-style{.dlg")); // it ran on the first paint of /start too
});
