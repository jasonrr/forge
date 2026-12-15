import { test } from "node:test";
import assert from "node:assert/strict";
import { keep, holdReload, refreshPlan, TOAST_KEY } from "./home.js";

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
});
test("refreshPlan: seconds and the address to load, or the same address", () => {
  assert.deepEqual(refreshPlan("60;url=/?repo=%2Fr&auto=1"), { ms: 60000, url: "/?repo=%2Fr&auto=1" });
  assert.deepEqual(refreshPlan("60"), { ms: 60000, url: null });
  assert.equal(refreshPlan("x"), null);
  assert.equal(refreshPlan(null), null);
});
test("the key of the store", () => assert.equal(TOAST_KEY, "forge.toasts"));
