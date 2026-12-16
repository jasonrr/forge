import { test } from "node:test";
import assert from "node:assert/strict";
import { keep, holdReload, refreshPlan, matches, startLabel, homeKey, TOAST_KEY } from "./home.js";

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

test("homeKey: moves, acts, and keys that are not Home's", () => {
  const rows = [{ key: "a", lane: "needs" }, { key: "b", lane: "flight" }, { key: "c", lane: "done" }];
  const k = (key, cur, o) => homeKey(key, rows, cur, o);
  for (const [key, cur, to] of [["j", "a", "b"], ["ArrowDown", "a", "b"], ["k", "b", "a"], ["ArrowUp", "b", "a"], ["k", "a", "a"], ["j", "c", "c"], ["Home", "c", "a"], ["End", "a", "c"], ["j", "zz", "b"]]) assert.deepEqual(k(key, cur), { cur: to }, key + " from " + cur);
  assert.deepEqual(k("Enter", "a"), { act: "run" });
  assert.deepEqual(k("Enter", "c"), {});
  assert.deepEqual(k("o", "a"), { act: "open" });
  assert.deepEqual(k("r", "a"), { act: "refresh" });
  assert.deepEqual(k("Escape", "a", { toast: true }), { act: "toast" });
  assert.equal(k("Escape", "a", { toast: false }), null);
  assert.deepEqual(k("j", "a", { held: true }), { cur: "b" });
  for (const key of ["Enter", "o", "r", "Home"]) assert.deepEqual(k(key, "a", { held: true }), {}, key);
  assert.equal(k("x", "a"), null);
  for (const key of ["j", "k", "Enter", "o", "Home", "End", "ArrowDown", "x"]) assert.equal(homeKey(key, [], null), null, key);
  assert.deepEqual(homeKey("r", [], null), { act: "refresh" });
  assert.deepEqual(homeKey("Escape", [], null, { toast: true }), { act: "toast" });
});
