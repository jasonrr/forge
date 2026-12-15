// A refusal or a done line is a toast on the view: it stays until closed (a refusal) or until TOAST_MS ends (a done line).
// Design: docs/decisions/2026-12-15-home-clarity-redesign.md.
import test from "node:test";
import assert from "node:assert/strict";
import { herdr, cx, tap, home, find, drawing } from "./fake-herdr.js";
import { TOAST_MS } from "./design.js";

const REFUSED = "An agent already works in this worktree.";
const fresh = () => { herdr.shared = {}; herdr.sleeps = []; return home({ runs: [], requests: [] }); };
const refuse = (v, text = REFUSED) => tap((c) => v.h.startOnce({ root: "/r", slug: "s" }, null, c, "The step", async () => ({ refused: text })));
const tick = () => new Promise((r) => setTimeout(r, 0));

test("a refused step is a toast that a refresh render does not remove", async () => {
  const v = fresh(); await refuse(v);
  let d = v.draw(); assert.ok(d.includes("That did not run")); assert.ok(d.includes(REFUSED));
  d = v.draw(); assert.ok(d.includes(REFUSED));
});
test("a tap on its close button removes it", async () => {
  const v = fresh(); await refuse(v); v.draw();
  find(drawing(() => v.h.renderHome(cx)), "toast-x-1").click({}, cx);
  assert.ok(!v.draw().includes(REFUSED));
});
test("a done line goes when its wait of TOAST_MS ends", async () => {
  const v = fresh(); v.h.toast({ done: { text: "Sent", bad: false } }, cx);
  assert.ok(v.draw().includes("Sent"));
  const w = herdr.sleeps.find((s) => s.ms === TOAST_MS); assert.ok(w); w.go(); await tick();
  assert.ok(!v.draw().includes("Sent"));
});
test("the same refusal twice is one toast", async () => {
  const v = fresh(); await refuse(v); await refuse(v);
  assert.equal(v.draw().filter((x) => x === REFUSED).length, 1);
});
test("Escape with no open Answer block closes the newest toast", async () => {
  const v = fresh(); await refuse(v, "first"); await refuse(v, "second"); v.draw();
  assert.equal(v.h.homeKey({ keystroke: "escape" }, cx), true);
  const d = v.draw(); assert.ok(d.includes("first")); assert.ok(!d.includes("second"));
});
