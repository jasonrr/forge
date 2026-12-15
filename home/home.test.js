import { test } from "node:test";
import assert from "node:assert/strict";
import { keep, holdReload, refreshPlan, matches, startLabel, TOAST_KEY } from "./home.js";

const t = (title, sticky = true, text = "") => ({ tone: "stop", title, text, sticky, key: title + text });

test("keep: a sticky toast is kept, a non-sticky one is not", () => {
  assert.deepEqual(keep([], [t("a"), t("b", false)], null).map((x) => x.key), ["a"]);
});
test("keep: the same key is kept once", () => {
  assert.equal(keep([t("a")], [t("a"), t("a")], null).length, 1);
});
test("keep: a closed key is gone", () => {
  assert.deepEqual(keep([t("a"), t("b")], [t("c")], "a").map((x) => x.key), ["b", "c"]);
});
test("keep: stored that is not an array counts as empty", () => {
  for (const s of [null, undefined, "x", {}]) assert.deepEqual(keep(s, [t("a")], null).map((x) => x.key), ["a"]);
});
test("holdReload: a reply that is open or holds text stops the reload", () => {
  assert.equal(holdReload(false, false), false);
  assert.equal(holdReload(true, false), true);
  assert.equal(holdReload(false, true), true);
  assert.equal(holdReload(false, false, true), true); // a live stream does the swapping: no reload
});
test("refreshPlan: seconds and the address to load, or the same address", () => {
  assert.deepEqual(refreshPlan("60;url=/?repo=%2Fr&auto=1"), { ms: 60000, url: "/?repo=%2Fr&auto=1" });
  assert.deepEqual(refreshPlan("60"), { ms: 60000, url: null });
  assert.equal(refreshPlan("x"), null);
  assert.equal(refreshPlan(null), null);
});
test("the key of the store", () => assert.equal(TOAST_KEY, "forge.toasts"));
test("matches: every word must be in the text; an empty search matches all", () => {
  assert.equal(matches("614 the engine suite fails bug", "engine  FAILS"), true);
  assert.equal(matches("614 the engine suite", "engine relay"), false);
  assert.equal(matches("614 the engine", "#614"), true);
  for (const q of ["", "  ", null]) assert.equal(matches("x", q), true);
});
test("startLabel names the issue", () => {
  assert.equal(startLabel(614), "Start on #614");
  assert.equal(startLabel("614"), "Start on #614");
  assert.equal(startLabel(null), "Start");
  assert.equal(startLabel(undefined), "Start");
});
