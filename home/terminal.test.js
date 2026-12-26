import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PROVEN, kindsIn, mustStart, rowsOf, startLine, trackOf } from "./terminal.js";

const gate = JSON.parse(readFileSync(new URL("../engine/tests/contract/launch/gate.json", import.meta.url), "utf8"));

test("PROVEN is the kinds whose plain row passes in gate.json", () => {
  for (const [mux, kinds] of Object.entries(PROVEN)) {
    assert.deepEqual([...kinds].sort(), Object.keys(gate[mux]).filter((k) => gate[mux][k].plain?.result === "pass").sort(), mux);
  }
});

test("kindsIn: an installed kind that is not proven there counts as not installed, with why", async () => {
  const kinds = await kindsIn("orca", async () => ({ code: 0, stdout: "claude\ncodex\nomp\npi\n" }), {});
  const claude = kinds.find((k) => k.key === "claude");
  assert.equal(claude.installed, false);
  assert.equal(claude.why, "Claude Code is not proven there. Pick another agent or another place.");
  assert.deepEqual(kinds.filter((k) => k.installed).map((k) => k.key), ["codex", "omp", "pi"]);
  const none = await kindsIn("orca", async () => ({ code: 0, stdout: "" }), {});
  assert.equal(none.some((k) => "why" in k), false);
  assert.equal(await kindsIn("orca", async () => ({ code: 1, stdout: "" }), {}), null);
});

test("mustStart refuses a kind that is not proven there", () => {
  assert.throws(() => mustStart("herdr", ["codex"], "Herdr"), { message: "Herdr starts only pi and omp." });
  assert.equal(mustStart("herdr", ["/bin/pi"], "Herdr"), "pi");
});

test("startLine takes FORGE_NEVER_ASK out unless there is a mode, and keeps a task after --", () => {
  assert.deepEqual(startLine({ argv: ["pi"], task: "" }), ["env", "-u", "FORGE_NEVER_ASK", "pi"]);
  assert.deepEqual(startLine({ argv: ["pi"], task: "-x", mode: "yolo" }), ["env", "FORGE_NEVER_ASK=1", "pi", "--", "-x"]);
  const codex = startLine({ argv: ["codex"], task: "go" });
  assert.deepEqual(codex.slice(0, 4), ["env", "-u", "FORGE_NEVER_ASK", "sh"]);
  assert.match(codex[4], /\/multiplexers\/codex-start\.sh$/);
  assert.deepEqual(codex.slice(5), ["codex", "--", "go"]);
});

test("trackOf leaves out --reporter with no pid", async () => {
  const calls = [];
  const exec = async (cmd, args) => { calls.push([cmd, ...args]); return { code: 0, stdout: "/w\n" }; };
  assert.equal(await trackOf(exec, "orca", { address: "a", kind: "pi" }), "/w");
  assert.deepEqual(calls, [["muster", "track", "--resolve", "--multiplexer", "orca", "--pane", "a", "--agent", "pi"]]);
});

test("rowsOf keeps an agent's track while muster cannot prove its owner, and drops it when there is no track", async () => {
  const known = new Map(), list = [{ address: "a", kind: "pi", cwd: "/repo", status: "idle" }];
  const track = async (answer) => (await rowsOf(async () => { if (answer instanceof Error) throw answer; return { stdout: "", ...answer }; }, "orca", list, known))[0].track;
  const bound = { code: 0, stdout: "/repo/wt\n" };
  assert.equal(await track({ code: 3 }), undefined);
  for (const none of [{ code: 1 }, { code: 2 }]) { // 2: the binding was released, or its worktree is gone
    assert.equal(await track(bound), "/repo/wt");
    assert.equal(await track({ code: 3 }), "/repo/wt");
    assert.equal(await track(new Error("killed")), "/repo/wt");
    assert.equal(await track(none), undefined);
    assert.equal(await track({ code: 3 }), undefined);
  }
});
