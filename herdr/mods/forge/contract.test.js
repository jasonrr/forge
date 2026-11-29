// The formats forge and the engine share, read from engine/tests/contract/ (engine/tests/test_contract.py reads the same files).
// Tests only: model.js imports nothing. Paths are relative to this file, as model.test.js reads skills/start/SKILL.md.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { planTasks, progress } from "./model.js";

const fixture = (...p) => readFileSync(new URL(`../../../engine/tests/contract/${p.join("/")}`, import.meta.url), "utf8");
const skill = (name) => readFileSync(new URL(`../../../skills/${name}/SKILL.md`, import.meta.url), "utf8");

test("plan: planTasks reads the valid fixture as the engine does", () => {
  const want = JSON.parse(fixture("plan", "valid.tasks.json")).map((t) => ({ n: t.n, title: t.title, done: false }));
  assert.deepEqual(planTasks(fixture("plan", "valid.md"), null), want);
});

test("plan: the plan skill checks the plan with muster when muster is installed", () => {
  const text = skill("plan");
  assert.match(text, /command -v muster/);
  assert.match(text, /muster plan check "\$ROOT\/docs\/plans\/<plan-file>"/);
  // The step is a paragraph, not a bullet, so it sets ROOT in its own command: unset, the check exits 2 and is skipped.
  assert.match(text, /`ROOT=\$\(dirname [^`]*; muster plan check "\$ROOT/);
});

test("checklist: progress and planTasks read every writer's body", () => {
  const plan = "## Task 1\n**a**\n\n## Task 2\n**b**\n\n## Task 3\n**c**\n";
  for (const c of JSON.parse(fixture("checklist", "cases.json"))) {
    assert.deepEqual(progress(c.body), c.progress, c.name);
    assert.deepEqual(planTasks(plan, c.body).filter((t) => t.done).map((t) => t.n), c.ticked, c.name);
  }
});

test("checklist: the build skill still writes and ticks the fixture's line shape", () => {
  const text = skill("build");
  assert.ok(text.includes('echo "- [$box] T$n — $title'));
  assert.ok(text.includes('sed "s/^- \\[ \\] T$N /- [x] T$N /"'));
});
