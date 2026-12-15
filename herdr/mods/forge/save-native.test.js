// Native Home saves a track's design or plan through the loader core's saveDoc (docs/decisions/2026-12-15-web-home-live-and-edit.md).
// These run the real main.js on fake-herdr.js.
import test from "node:test";
import assert from "node:assert/strict";
import { home, cx, lastToast } from "./fake-herdr.js";

const TR = { path: "/w/x", branch: "feat/x", design: "docs/decisions/d.md", plan: null, agents: [] };
function editing(result) {
  const h = home({ runs: [], requests: [] }).h, calls = [];
  Object.assign(h, { track: () => TR, tab: "design", editing: true, editor: { value: () => "new" }, editBase: "old", docs: { design: { rel: TR.design, text: "old" } }, toasts: [] });
  h.core.saveDoc = async (...a) => { calls.push(a); return result; };
  h.loadDoc = () => {};
  return { h, calls };
}

test("save gives the track, the tab, the text and the base to the core, and leaves the editor on done", async () => {
  const { h, calls } = editing({ done: { text: "Saved.", bad: false } });
  await h.save(cx);
  assert.equal(calls.length, 1);
  const [it, tab, text, base] = calls[0];
  assert.deepEqual([it, tab, text, base], [TR, "design", "new", "old"]);
  assert.equal(h.editing, false); assert.equal(h.saveMsg, "Saved.");
});

test("a refusal from the core keeps the editor and is one toast", async () => {
  const { h } = editing({ refused: "x" });
  await h.save(cx);
  assert.equal(h.editing, true); assert.ok(h.editor); assert.equal(h.editBase, "old");
  assert.equal(h.toasts.length, 1); assert.equal(lastToast(h), "x");
});
