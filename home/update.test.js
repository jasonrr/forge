// Update and restart from Home. Every command here is a stand-in: nothing updates, restarts or touches launchd.
import test from "node:test";
import assert from "node:assert/strict";
import { checked, makeUpdate, startedByLaunchd } from "./update.js";

const CHECK = `available: Forge checkout (2c6b177ffebc → 6fbf37b5346f; ancestry requires a fetch)
pending: Web Home (loaded; source changes unknown)
  If Web Home still uses old code, restart it: forge restart home
pending: muster (editable source); existing muster serve processes keep their imports (add --agents for idle ones)
current: Claude Code (6fbf37b5346f)
manual: Codex (preserve them first)
available: pi (2c6b177ffebc → 6fbf37b5346f)
observed: pi CLI (1.11.0)
not installed: relay adapter x
installed: show (forge update pulls it)
Restart pi to load it.
`;
const UPDATED = "updated: Forge checkout (2c6b177ffebc → 6fbf37b5346f)\n";

test("checked reads what an update would do", () => {
  assert.deepEqual(checked(CHECK), { refused: null, from: "2c6b177", to: "6fbf37b", now: null, update: true, will: ["Forge checkout", "Web Home", "muster", "pi", "show"], hand: ["Codex: preserve them first", "Restart pi to load it."], same: ["Claude Code"] });
});

test("checked says why a checkout is refused", () => {
  const got = checked("manual: Forge checkout (working tree is not clean: a.json)\nblocked: Web Home (loaded)\navailable: pi (a → b)\n");
  assert.equal(got.refused, "working tree is not clean: a.json");
  assert.equal(got.update, false);
  assert.deepEqual(got.will, []);
  assert.deepEqual(got.hand, []);
});

test("checked with everything current has nothing to update", () => {
  const got = checked("current: Forge checkout (6fbf37b5346f)\ninstalled: show (forge update pulls it)\n");
  assert.equal(got.update, false);
  assert.deepEqual(got.will, []);
  assert.equal(got.now, "6fbf37b");
  assert.deepEqual(got.same, ["Forge checkout"]);
});

test("checked keeps a state it does not know", () => {
  assert.deepEqual(checked("advisory: legacy native Home (remove it)\n").hand, ["legacy native Home: remove it"]);
});

test("checked refuses text with no state line", () => {
  assert.throws(() => checked("Forge requires uv and Python 3.11 or newer.\n"));
});

// answers: a command's name ("update", "restart relay", "node", "restart home") to its stand-in result.
function rig(answers = {}, shut = async () => {}) {
  const calls = [], opened = [];
  const exec = async (cmd, args) => {
    const name = cmd === "forge" ? args.join(" ") : cmd;
    calls.push(`${cmd === "forge" ? "forge " : ""}${name}`);
    const answer = answers[name];
    return { code: 0, stdout: "", stderr: "", ...(typeof answer === "function" ? await answer() : answer) };
  };
  const u = makeUpdate({ exec, launchd: true, forge: "forge", server: "/server.js", node: "node", wait: async () => {} });
  const gate = { shut: async () => { calls.push("gate.shut"); await shut(); }, open: () => opened.push(true) };
  return { u, gate, calls, opened };
}

test("start updates, shuts the gate, restarts the engine, tries the code and restarts Home last", async () => {
  let seen;
  const r = rig({ update: { stdout: UPDATED }, "restart home": () => { seen = r.u.state().run.result.title; return {}; } });
  await r.u.start(true, r.gate);
  assert.deepEqual(r.calls, ["forge update", "gate.shut", "forge restart relay", "node", "forge restart home"]);
  assert.equal(seen, "Forge is updated to 6fbf37b.");
});

test("start without an update only restarts", async () => {
  let seen;
  const r = rig({ "restart home": () => { seen = r.u.state().run.result.title; return {}; } });
  await r.u.start(false, r.gate);
  assert.ok(!r.calls.includes("forge update"));
  assert.equal(seen, "Home restarted.");
});

test("a start check that fails leaves Home running", async () => {
  const r = rig({ node: { code: 1 } });
  await r.u.start(false, r.gate);
  assert.ok(!r.calls.includes("forge restart home"));
  assert.equal(r.opened.length, 1);
  assert.equal(r.u.state().run.done, true);
  assert.equal(r.u.state().run.title, "The new Home code does not start, so Home was not restarted.");
});

test("a failed restart of Home is said", async () => {
  const r = rig({ "restart home": { code: 1, stdout: "failed: Web Home (launchctl kickstart exit 3)\n" } });
  await r.u.start(false, r.gate);
  assert.equal(r.u.state().run.done, true);
  assert.equal(r.opened.length, 1);
  assert.ok(r.u.state().run.hand.includes("Web Home: launchctl kickstart exit 3"));
});

test("a restart of Home that answers 0 and does not end this process is said", async () => {
  const r = rig();
  await r.u.start(false, r.gate);
  assert.equal(r.u.state().run.done, true);
  assert.equal(r.u.state().run.title, "Home did not restart.");
});

test("an update that does not end still restarts", async () => {
  const r = rig({ update: () => Promise.reject(new Error("timeout")) });
  await r.u.start(true, r.gate);
  assert.ok(r.calls.includes("forge restart home"));
  assert.ok(r.u.state().run.hand.some((line) => line.includes("the update did not end")));
});

test("an update that did not run is said", async () => {
  for (const stdout of ["failed: Forge update lock (busy or unavailable)\n", ""]) {
    let seen;
    const r = rig({ update: { code: 1, stdout }, "restart home": () => { seen = r.u.state().run.result; return {}; } });
    await r.u.start(true, r.gate);
    assert.equal(seen.title, "The update did not run. Home restarted.");
    assert.equal(seen.bad, true);
  }
});

test("a Home that is not installed keeps the whole line", async () => {
  const line = "not installed: Web Home (run scripts/install-home.sh)";
  const r = rig({ "restart home": { code: 1, stdout: `${line}\n` } });
  await r.u.start(false, r.gate);
  assert.ok(r.u.state().run.hand.includes(line));
});

test("a gate that fails to shut never stays shut", async () => {
  const r = rig({}, () => Promise.reject(new Error("no")));
  await r.u.start(false, r.gate);
  assert.equal(r.u.state().run.done, true);
  assert.equal(r.opened.length, 1);
});

test("two checks at once run the command once", async () => {
  const r = rig({ "update --check": { stdout: CHECK } });
  const [a, b] = await Promise.all([r.u.check(), r.u.check()]);
  assert.equal(a, b);
  assert.deepEqual(r.calls, ["forge update --check"]);
});

test("startedByLaunchd needs both the name and launchd as the parent", () => {
  assert.equal(startedByLaunchd({ XPC_SERVICE_NAME: "com.forge.home" }, 1), true);
  assert.equal(startedByLaunchd({ XPC_SERVICE_NAME: "com.other" }, 1), false);
  assert.equal(startedByLaunchd({}, 1), false);
  assert.equal(startedByLaunchd({ XPC_SERVICE_NAME: "com.forge.home" }, 4242), false);
});

test("each step ends before the next one begins, and the pages get their time before Home goes", async () => {
  const log = [], slow = async (name, out) => { log.push(name); await new Promise((r) => setTimeout(r, 2)); log.push(name + " ended"); return out; };
  const u = makeUpdate({ launchd: true, forge: "forge", server: "/server.js", node: "node", wait: (ms) => slow("wait " + ms),
    exec: (cmd, args) => slow(cmd === "forge" ? args.join(" ") : cmd, { code: 0, stdout: "", stderr: "" }) });
  await u.start(true, { shut: () => slow("shut"), open: () => log.push("open") });
  assert.deepEqual(log, [...["update", "shut", "restart relay", "node", "wait 3000", "restart home", "wait 30000"].flatMap((x) => [x, x + " ended"]), "open"]);
});

test("a check after another one runs again", async () => {
  const r = rig({ "update --check": { stdout: CHECK } });
  await r.u.check(); await r.u.check();
  assert.equal(r.calls.length, 2);
});

test("an update of the plugins only is no failure", async () => {
  let seen;
  const r = rig({ update: { stdout: "current: Forge checkout (6fbf37b5346f)\nupdated: pi (a → b)\n" }, "restart home": () => { seen = r.u.state().run.result; return {}; } });
  await r.u.start(true, r.gate);
  assert.deepEqual(seen, { title: "Updated: pi.", hand: [], bad: false });
});

test("a part that stops with only a trace on stderr is said", async () => {
  let seen;
  const r = rig({ update: { code: 1, stdout: UPDATED, stderr: "Traceback (most recent call last):\n" }, "restart relay": { code: 1, stderr: "Forge requires uv" }, "restart home": () => { seen = r.u.state().run.result; return {}; } });
  await r.u.start(true, r.gate);
  assert.equal(seen.bad, true);
  assert.deepEqual(seen.hand, ["Forge: the update stopped before its end; open this box again to see what is left", "muster serve: the restart failed"]);
});

test("parentheses that do not hold the whole reason stay", () => {
  const rest = "(refresh exited 2); existing processes keep their imports (add --agents for idle ones)";
  assert.deepEqual(checked("failed: muster " + rest + "\nmanual: Orca (runtime 1.4 (old); check it)\n").hand, ["muster: " + rest, "Orca: runtime 1.4 (old); check it"]);
});
