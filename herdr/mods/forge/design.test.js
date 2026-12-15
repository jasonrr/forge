import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cssVars, TONES, TONE_LABEL } from "./design.js";

test("cssVars writes the sizes web Home reads", () => {
  const v = cssVars();
  for (const s of ["--r-md:6px", "--t-base:13px", "--t-xxl:20px", "--s-4:16px", "--rail:340px"]) assert.ok(v.includes(s), s);
});

test("every tone has a label", () => {
  for (const t of TONES) assert.ok(TONE_LABEL[t], t);
});

test("design.js imports nothing", () => {
  assert.doesNotMatch(readFileSync(new URL("./design.js", import.meta.url), "utf8"), /\bimport\b/);
});
