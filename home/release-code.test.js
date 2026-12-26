import { test } from "node:test";
import assert from "node:assert/strict";
import { makeCheck } from "./release-code.js";

const fake = (...results) => {
  const calls = [];
  const exec = async (...a) => {
    calls.push(a);
    const r = results.length > 1 ? results.shift() : results[0];
    if (r instanceof Error) throw r;
    return { code: r, stdout: "", stderr: "" };
  };
  return { exec, calls };
};

test("exit 0 is ok and the code goes on stdin only", async () => {
  const { exec, calls } = fake(0);
  assert.equal(await makeCheck(exec)("orchid-7"), "ok");
  assert.deepEqual(calls[0], ["muster", ["release-code", "check"], { input: "orchid-7\n", timeout: 10000 }]);
  assert.ok(!calls[0][1].some((a) => a.includes("orchid")));
});

test("exit 1 is wrong, exit 2 is unset", async () => {
  assert.equal(await makeCheck(fake(1).exec)("x"), "wrong");
  assert.equal(await makeCheck(fake(2).exec)("x"), "unset");
});

test("any other exit, or a throw, is failed and does not count", async () => {
  const f = fake(3);
  const check = makeCheck(f.exec);
  for (let i = 0; i < 6; i++) assert.equal(await check("x"), "failed");
  assert.equal(await makeCheck(fake(new Error("boom")).exec)("x"), "failed");
  assert.equal(f.calls.length, 6);
});

test("a bad code is wrong without calling exec and does not count", async () => {
  const f = fake(0);
  const check = makeCheck(f.exec);
  for (const c of [7, null, "", "a\nb"]) assert.equal(await check(c), "wrong");
  for (let i = 0; i < 3; i++) await check(undefined);
  assert.equal(f.calls.length, 0);
  assert.equal(await check("good"), "ok");
});

test("five wrong lock until more than 15 minutes after the oldest failure", async () => {
  let t = 1000;
  const results = [1, 1, 1, 1, 1, 0, 0];
  const f = fake(...results);
  const check = makeCheck(f.exec, () => t);
  const oldest = t;
  for (let i = 0; i < 5; i++) { assert.equal(await check("x"), "wrong"); t += 10 * 1000; }
  for (const elapsed of [50 * 1000, 2 * 60 * 1000, 15 * 60 * 1000 - 1, 15 * 60 * 1000]) {
    t = oldest + elapsed;
    assert.equal(await check("right"), "locked", `elapsed ${elapsed}ms`);
    assert.equal(f.calls.length, 5);
  }
  t = oldest + 15 * 60 * 1000 + 1;
  assert.equal(await check("right"), "ok");
  assert.equal(f.calls.length, 6);
});

test("an ok empties the count", async () => {
  const check = makeCheck(fake(1, 1, 1, 1, 0, 1, 1, 1, 1, 0).exec);
  for (let i = 0; i < 4; i++) await check("x");
  assert.equal(await check("x"), "ok");
  for (let i = 0; i < 4; i++) assert.equal(await check("x"), "wrong");
  assert.equal(await check("x"), "ok");
});

test("a parallel burst of wrong codes lets at most five reach exec", async () => {
  let n = 0;
  const exec = async () => { n++; await new Promise((r) => setTimeout(r, 5)); return { code: 1, stdout: "", stderr: "" }; };
  const check = makeCheck(exec);
  await Promise.all(Array.from({ length: 50 }, () => check("x")));
  assert.ok(n <= 5);
});

test("exit 4 is an unreadable stored code", async () => {
  assert.equal(await makeCheck(fake(4).exec)("x"), "unreadable");
});
