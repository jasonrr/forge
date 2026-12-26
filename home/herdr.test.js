import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, realpathSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { herdrMux } from "./herdr.js";

const ok = (result) => ({ stdout: JSON.stringify({ result }) });
const no = (code, message = code) => ({ code: 1, stderr: JSON.stringify({ error: { code, message } }) });
const fx = (table) => { const calls = [], opts = []; return { calls, opts, exec: async (cmd, args, o) => { calls.push([cmd, ...args]); opts.push(o); const v = table([cmd, ...args].join(" ")); if (v instanceof Error) throw v; return { code: 0, stdout: "", stderr: "", ...v }; } }; };
const agent = (o) => ({ agent: "pi", pane_id: "w1:p1", terminal_id: "t1", cwd: "/a", agent_status: "idle", ...o });
const base = (over = {}) => (line) => {
  for (const [p, v] of Object.entries(over)) if (line.includes(p)) return v;
  if (line === "herdr agent list") return ok({ agents: [agent()] });
  if (line.startsWith("herdr agent get")) return ok({ agent: agent() });
  if (line === "herdr agent focus w1:p1") return ok({ agent: agent() });
  if (line === "herdr pane list") return ok({ panes: [{ workspace_id: "w2", cwd: "/other" }, { workspace_id: "w3", cwd: "/r/repo" }] });
  if (line.startsWith("herdr workspace create")) return ok({ workspace: { workspace_id: "w9" } });
  if (line.startsWith("python3 ")) return { stdout: "w3:p4\n" };
  if (line.startsWith("muster track")) return { code: 1 };
  return {};
};
const starts = (calls) => calls.filter((c) => c[0] === "python3");

test("the file's name, place and sentences", async () => {
  const m = herdrMux(fx(base()).exec);
  assert.equal(m.name, "herdr");
  assert.equal(m.place, "terminal");
  assert.equal(m.where, "a pane of Herdr in the terminal");
  assert.equal(m.off, "No Herdr server runs in a terminal on this machine.");
  assert.equal(m.says, "Opens in a pane of Herdr in the terminal on your Mac. Has your tools and logins. You can also chat with it here.");
  assert.equal(m.polled, true);
  assert.equal(await m.events(), null);
});

test("look: the agents of the four kinds, their status and folder", async () => {
  const agents = [
    agent({ agent_status: "working", foreground_cwd: "/fg" }),
    agent({ agent: "claude", pane_id: "w1:p2", agent_status: "blocked", cwd: "/b" }),
    agent({ agent: "codex", pane_id: "w1:p3", agent_status: "done", cwd: "/c" }),
    agent({ agent: "omp", pane_id: "w1:p4", agent_status: "weird", cwd: "/c" }),
    agent({ agent: "gemini", pane_id: "w1:p5" }),
  ];
  const f = fx(base({ "agent list": ok({ agents }), "--pane w1:p1": { stdout: "/fg/w\n" } }));
  const r = await herdrMux(f.exec).look();
  assert.deepEqual(r, { up: true, agents: [
    { address: "w1:p1", status: "working", key: "pi", cwd: "/fg", track: "/fg/w" },
    { address: "w1:p2", status: "blocked", key: "claude", cwd: "/b" },
    { address: "w1:p3", status: "idle", key: "codex", cwd: "/c" },
    { address: "w1:p4", status: "unknown", key: "omp", cwd: "/c" },
  ], folders: ["/fg", "/b", "/c"], spaces: [] });
  assert.deepEqual(f.opts[0], { timeout: 10000 });
});

test("look: no server or no command is down with no agents; any other failure is agents null", async () => {
  const none = { up: false, agents: [], folders: [], spaces: [] };
  assert.deepEqual(await herdrMux(fx(base({ "agent list": no("server_not_running") })).exec).look(), none);
  assert.deepEqual(await herdrMux(fx(base({ "agent list": Object.assign(new Error("spawn herdr ENOENT"), { code: "ENOENT" }) })).exec).look(), none);
  for (const v of [no("internal"), new Error("killed"), { stdout: "not json" }, { stdout: "" }, ok({})]) {
    assert.deepEqual(await herdrMux(fx(base({ "agent list": v })).exec).look(), { ...none, agents: null });
  }
});

test("kinds: only pi and omp are offered", async () => {
  const k = await herdrMux(fx(base({ "sh -c": { stdout: "claude\npi\n" } })).exec).kinds();
  assert.deepEqual(k.filter((x) => x.installed).map((x) => x.key), ["pi"]);
});

test("focus checks the terminal of the last good look, then focuses", async () => {
  const f = fx(base());
  const m = herdrMux(f.exec);
  await m.look();
  await m.focus("w1:p1");
  assert.deepEqual(f.calls.slice(-2), [["herdr", "agent", "get", "w1:p1"], ["herdr", "agent", "focus", "w1:p1"]]);
});

test("focus refuses a pane id that another terminal has, or that no look saw, or that is gone", async () => {
  const gone = { message: "That agent is not in Herdr now." };
  for (const over of [{ "agent get": ok({ agent: agent({ terminal_id: "t2" }) }) }, { "agent get": no("agent_not_found") }]) {
    const f = fx(base(over));
    const m = herdrMux(f.exec);
    await m.look();
    await assert.rejects(() => m.focus("w1:p1"), gone);
    assert.equal(f.calls.some((c) => c[2] === "focus"), false);
  }
  const f = fx(base());
  await assert.rejects(() => herdrMux(f.exec).focus("w1:p1"), gone);
  assert.deepEqual(f.calls, []);
});

test("focus gives herdr's own error", async () => {
  const m = herdrMux(fx(base({ "agent focus": no("no_client", "no client is attached") })).exec);
  await m.look();
  await assert.rejects(() => m.focus("w1:p1"), { message: "no client is attached" });
});

test("open starts once, in the workspace whose pane is in the folder", async () => {
  const f = fx(base());
  const r = await herdrMux(f.exec).open({ folder: "/r/repo", argv: ["pi"], task: "-do it" });
  assert.deepEqual(r, { folder: "/r/repo", address: "w3:p4" });
  assert.equal(f.calls.some((c) => c[1] === "workspace"), false);
  const [s, ...more] = starts(f.calls);
  assert.equal(more.length, 0);
  assert.match(s[1], /\/multiplexers\/harness\.py$/);
  assert.ok(existsSync(s[1]));
  assert.deepEqual(s.slice(2, 5), ["herdr-start", "w3", "/r/repo"]);
  assert.match(s[5], /^forge-pi-[0-9a-f]{8}$/);
  assert.deepEqual(s.slice(6), ["--", "env", "-u", "FORGE_NEVER_ASK", "pi", "--", "-do it"]);
});

test("open finds the workspace of a folder that is named through a link", async () => {
  const real = realpathSync(mkdtempSync(join(tmpdir(), "herdr-"))), link = `${real}/link`;
  symlinkSync(real, link);
  try {
    const f = fx(base({ "pane list": ok({ panes: [{ workspace_id: "w3", cwd: real }] }) }));
    await herdrMux(f.exec).open({ folder: link, argv: ["pi"] });
    assert.equal(f.calls.some((c) => c[1] === "workspace"), false);
    assert.equal(starts(f.calls)[0][3], "w3");
  } finally { rmSync(real, { recursive: true }); }
});

test("open makes a workspace named after the folder when no pane is there", async () => {
  const f = fx(base());
  await herdrMux(f.exec).open({ folder: "/x/new", argv: ["omp"] });
  assert.deepEqual(f.calls[1], ["herdr", "workspace", "create", "--cwd", "/x/new", "--label", "new", "--no-focus"]);
  assert.equal(starts(f.calls)[0][3], "w9");
});

test("open refuses a kind that is not proven, before any call", async () => {
  const f = fx(base());
  await assert.rejects(() => herdrMux(f.exec).open({ folder: "/r", argv: ["claude"] }), { message: "Herdr starts only pi and omp." });
  assert.deepEqual(f.calls, []);
});

test("open: exit 1 is refused; anything else is uncertain; never a second start", async () => {
  const refused = fx(base({ "python3 ": { code: 1, stderr: "start refused: herdr: no server at its socket\n" } }));
  await assert.rejects(() => herdrMux(refused.exec).open({ folder: "/x", argv: ["pi"] }), (e) => e.message === "start refused: herdr: no server at its socket" && !e.uncertain);
  assert.equal(starts(refused.calls).length, 1);
  for (const v of [{ code: 2 }, { code: 139 }, new Error("killed")]) {
    const f = fx(base({ "python3 ": v }));
    await assert.rejects(() => herdrMux(f.exec).open({ folder: "/x", argv: ["pi"] }), (e) => e.uncertain === true && /Herdr did not confirm/.test(e.message));
    assert.equal(starts(f.calls).length, 1);
  }
});

test("open: a herdr command before the start that ran out of time is no lost start", async () => {
  const late = Object.assign(new Error("Command failed: herdr"), { killed: true, signal: "SIGTERM" });
  const f = fx(base({ "pane list": late }));
  await assert.rejects(herdrMux(f.exec).open({ folder: "/r/repo", argv: ["pi"] }), (e) => e.message === "Herdr did not answer in time." && !e.killed && !e.signal);
  assert.equal(starts(f.calls).length, 0);
});

test("look: a pane id of a new server does not get the track of the old one", async () => {
  let list = ok({ agents: [agent()] }), track = { stdout: "/wt\n" };
  const f = fx((line) => (line === "herdr agent list" ? list : line.startsWith("muster track") ? track : base()(line))), m = herdrMux(f.exec);
  assert.equal((await m.look()).agents[0].track, "/wt");
  track = { code: 3 };
  assert.equal((await m.look()).agents[0].track, "/wt"); // the same terminal
  list = ok({ agents: [agent({ terminal_id: "t2" })] });
  assert.equal((await m.look()).agents[0].track, undefined);
});
