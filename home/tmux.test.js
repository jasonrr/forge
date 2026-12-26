import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { tmuxMux } from "./tmux.js";

const fx = (table) => { const calls = []; return { calls, exec: async (cmd, args) => { calls.push([cmd, ...args]); return { code: 0, stdout: "", stderr: "", ...table([cmd, ...args].join(" ")) }; } }; };
const A1 = 'tmux:{"pane_id":"%1"}';
const table = (line) => {
  if (line.endsWith(" list")) return { stdout: JSON.stringify({ up: true, agents: [{ address: A1, kind: "claude", cwd: "/a", status: "unknown", pid: 11 }] }) };
  if (line.includes(" launch ")) return { stdout: "tmux:{}\n" };
  if (line.startsWith("muster track")) return { code: 1 };
  return {};
};

test("the file's name, place and sentences", () => {
  const m = tmuxMux(fx(table).exec);
  assert.equal(m.name, "tmux");
  assert.equal(m.place, "terminal");
  assert.equal(m.where, "a tmux session");
  assert.equal(m.off, "tmux does not answer on this machine.");
  assert.equal(m.says, "Opens in a tmux session on your Mac. Has your tools and logins. You can also chat with it here.");
  assert.equal(m.polled, true);
});

test("look passes an unknown status through, from the tmux helper", async () => {
  const f = fx(table);
  const r = await tmuxMux(f.exec).look();
  assert.deepEqual(r.agents, [{ address: A1, status: "unknown", key: "claude", cwd: "/a" }]);
  assert.match(f.calls[0][1], /\/multiplexers\/tmux\.py$/);
  assert.ok(existsSync(f.calls[0][1]));
});

test("open calls the helper's launch once", async () => {
  const f = fx(table);
  const r = await tmuxMux(f.exec).open({ folder: "/r", argv: ["claude"], task: "go" });
  assert.deepEqual(r, { folder: "/r", address: "tmux:{}" });
  assert.equal(f.calls.length, 1);
  assert.deepEqual(f.calls[0].slice(2), ["launch", "/r", "claude", JSON.stringify(["env", "-u", "FORGE_NEVER_ASK", "claude", "--", "go"])]);
});
