import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { relayMux } from "./relay.js";

const fx = (table) => { const calls = []; return { calls, exec: async (cmd, args) => { calls.push([cmd, ...args]); const v = table([cmd, ...args].join(" ")); if (v instanceof Error) throw v; return { code: 0, stdout: "", stderr: "", ...v }; } }; };
const fixture = (n) => readFileSync(new URL(`../engine/tests/contract/relay/${n}`, import.meta.url), "utf8");
const LIST = fixture("list.json");

test("look: agents from live relays, every relay kept", async () => {
  const r = await relayMux(fx((l) => (l === "muster relay list --json" ? { stdout: LIST } : {})).exec).look();
  const all = JSON.parse(LIST).relays;
  assert.equal(r.up, true);
  assert.deepEqual(r.relays, all);
  assert.deepEqual([r.folders, r.spaces], [[], []]);
  const live = all.filter((x) => x.state !== "gone");
  assert.deepEqual(r.agents.map((a) => a.address), live.map((x) => x.id));
  const want = { working: "working", blocked: "blocked", idle: "idle", starting: "idle" };
  for (const a of r.agents) {
    const x = all.find((y) => y.id === a.address);
    assert.deepEqual(a, { address: x.id, status: want[x.state], key: x.kind, cwd: x.cwd, mux: "relay", track: x.track });
  }
  const unknown = await relayMux(fx(() => ({ stdout: JSON.stringify({ relays: [{ ...all[1], track: null }] }) })).exec).look();
  assert.deepEqual(unknown.agents, []);
  assert.equal(unknown.relays.length, 1);
  const moved = await relayMux(fx(() => ({ stdout: JSON.stringify({ relays: [{ ...all[1], track: "/w/next" }] }) })).exec).look();
  assert.equal(moved.agents[0].track, "/w/next"); // the worktree the agent moved into, as a terminal's forge.track label
  assert.ok(all.some((x) => x.state === "gone"));
});

test("look: a failing command is unread, not empty", async () => {
  for (const v of [{ code: 1 }, new Error("no muster"), { stdout: "nope" }]) {
    assert.deepEqual(await relayMux(fx(() => v).exec).look(), { up: false, agents: null, relays: null, folders: [], spaces: [] });
  }
});

test("kinds: both the agent and its adapter, and no kind the gate failed", async () => {
  const gate = JSON.parse(fixture("gate.json"));
  const t = (out) => relayMux(fx((l) => (l.startsWith("sh -c") ? { stdout: out } : {})).exec).kinds();
  const a = await t("claude\nclaude-agent-acp\npi\nomp\ncodex\ncodex-acp\n");
  assert.deepEqual(a.map((k) => [k.key, k.run, k.installed]), [["claude", ["claude"], true], ["pi", ["pi"], false], ["omp", ["omp"], true]]);
  assert.deepEqual(a.map((k) => k.key), Object.keys(gate).filter((k) => !gate[k]["hooks-fire"].startsWith("fail")).sort((x, y) => ["claude", "pi", "omp"].indexOf(x) - ["claude", "pi", "omp"].indexOf(y)));
  assert.equal(await relayMux(fx(() => ({ code: 1 })).exec).kinds(), null);
});

test("open: start, then send the task as one argument", async () => {
  const f = fx((l) => (l.startsWith("muster relay start") ? { stdout: "ab12cd34\n" } : {}));
  const r = await relayMux(f.exec).open({ folder: "/w", argv: ["claude", "--model", "opus"], task: "do x" });
  assert.deepEqual(r, { folder: "/w", address: "ab12cd34" });
  assert.deepEqual(f.calls, [["muster", "relay", "start", "--kind", "claude", "--cwd", "/w", "--model", "opus"], ["muster", "relay", "send", "ab12cd34", "--text=do x"]]);
  const h = fx((l) => (l.startsWith("muster relay start") ? { stdout: "ab12cd34\n" } : {}));
  await relayMux(h.exec).open({ folder: "/w", argv: ["claude"], task: "" });
  assert.deepEqual(h.calls, [["muster", "relay", "start", "--kind", "claude", "--cwd", "/w"]]);
  const g = fx((l) => (l.startsWith("muster relay start") ? { stdout: "ab12cd34\n" } : {}));
  await relayMux(g.exec).open({ folder: "/w", argv: ["pi"], task: "" });
  assert.equal(g.calls.length, 1);
});

test("open: an agent that never asks gets --mode (#880)", async () => {
  const f = fx(() => ({ stdout: "ab12cd34\n" }));
  await relayMux(f.exec).open({ folder: "/w", argv: ["claude", "--model", "opus"], task: "", mode: "auto" });
  assert.deepEqual(f.calls, [["muster", "relay", "start", "--kind", "claude", "--cwd", "/w", "--model", "opus", "--mode", "auto"]]);
});

test("open throws with the output of a command that fails", async () => {
  await assert.rejects(relayMux(fx(() => ({ code: 1, stdout: "a relay is live here" })).exec).open({ folder: "/w", argv: ["claude"], task: "x" }), /a relay is live here/);
  const f = fx((l) => (l.startsWith("muster relay send") ? { code: 1, stdout: "refused" } : { stdout: "id1\n" }));
  await assert.rejects(relayMux(f.exec).open({ folder: "/w", argv: ["claude"], task: "x" }), /refused/);
  assert.deepEqual(f.calls.at(-1), ["muster", "relay", "end", "id1"]); // a start without its message must not hold the folder
  const h = fx((l) => (l.startsWith("muster relay send") ? { code: 1, stdout: "refused" } : l.startsWith("muster relay end") ? new Error("gone") : { stdout: "id1\n" }));
  await assert.rejects(relayMux(h.exec).open({ folder: "/w", argv: ["claude"], task: "x" }), /refused/); // the end's own failure is ignored
});

test("the words a person can see say Forge, never relay", async () => {
  const refused = relayMux(async () => ({ code: 1, stdout: "", stderr: "" }));
  await assert.rejects(refused.open({ folder: "/w", argv: ["claude"], task: "x" }), { message: "The session in Forge did not start, and gave no reason." });
  await assert.rejects(refused.focus("r1"), { message: "A session in Forge has no tab. Use its chat." });
  const server = readFileSync(new URL("./server.js", import.meta.url), "utf8");
  for (const text of ["This agent runs in a terminal. That action is for a session in Forge.", "The session in Forge refused, and gave no reason."]) assert.ok(server.includes(JSON.stringify(text)), text);
  assert.ok(!/"[^"\n]*[Rr]elay (session|refused)[^"\n]*"/.test(server));
});

test("events: the relay has no stream of changes, so nothing runs (#643)", async () => {
  const calls = [];
  assert.equal(await relayMux(async (...a) => { calls.push(a); return { code: 0, stdout: "" }; }).events(() => { throw new Error("no stream"); }), null);
  assert.equal(calls.length, 0);
});
