import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { rexMux } from "./rex.js";

const fx = (table) => { const calls = [], opts = []; return { calls, opts, exec: async (cmd, args, o) => { calls.push([cmd, ...args]); opts.push(o); const v = table([cmd, ...args].join(" ")); if (v instanceof Error) throw v; return { code: 0, stdout: "", stderr: "", ...v }; } }; };

const helper = (line) => line.startsWith("python3 ") && line.includes("/multiplexers/rex.py ");
const A1 = 'rex:{"block_id":"b1"}', A2 = 'rex:{"block_id":"b2"}';
const LIST = JSON.stringify({ up: true, agents: [
  { address: A1, kind: "claude", cwd: "/a", status: "working", pid: 11 },
  { address: A2, kind: "codex", cwd: "/b", status: "idle", pid: 12 },
] });
const base = (over = {}) => (line) => {
  for (const [p, v] of Object.entries(over)) if (line.includes(p)) return v;
  if (helper(line) && line.endsWith(" list")) return { stdout: LIST };
  if (helper(line) && line.includes(" launch ")) return { stdout: "rex:{}\n" };
  if (line.startsWith("muster track")) return { code: 1, stdout: "/not/a/track\n" };
  return {};
};
const typed = (calls) => calls.some((c) => c.some((w) => ["send", "send-key", "write"].includes(w)));

test("the file's name, place and sentences", () => {
  const m = rexMux(fx(base()).exec);
  assert.equal(m.name, "rex");
  assert.equal(m.place, "terminal");
  assert.equal(m.where, "a Rex block");
  assert.equal(m.off, "Rex does not answer on this machine.");
  assert.equal(m.says, "Opens in a Rex block on your Mac. Has your tools and logins. You can also chat with it here.");
  assert.equal(m.eventsStartWithList, undefined);
  assert.equal(m.polled, true); // rex events tells no change of status
});

test("look reads the helper's list as rows and folders", async () => {
  const f = fx(base());
  const r = await rexMux(f.exec).look();
  assert.deepEqual(r, { up: true, agents: [
    { address: A1, status: "working", key: "claude", cwd: "/a" },
    { address: A2, status: "idle", key: "codex", cwd: "/b" },
  ], folders: ["/a", "/b"], spaces: [] });
  assert.ok(existsSync(f.calls[0][1]));
});

test("look gives an agent the track muster resolves for its block, and none when muster says no or is missing", async () => {
  const f = fx(base({ ["--pane " + A1]: { stdout: "/a/.claude/worktrees/x\n" }, ["--pane " + A2]: new Error("no muster") }));
  const r = await rexMux(f.exec).look();
  assert.equal(r.agents[0].track, "/a/.claude/worktrees/x");
  assert.equal("track" in r.agents[1], false);
  assert.deepEqual(f.calls[1], ["muster", "track", "--resolve", "--multiplexer", "rex", "--pane", A1, "--agent", "claude", "--reporter", "11"]);
  assert.equal((await rexMux(fx(base()).exec).look()).agents[0].track, undefined);
});

test("look asks muster for all the agents' tracks at once", async () => {
  const f = fx(base()), waiting = [];
  const exec = async (cmd, args, o) => {
    if (cmd === "muster") await new Promise((r) => { waiting.push(r); if (waiting.length === 2) waiting.forEach((go) => go()); });
    return f.exec(cmd, args, o);
  };
  const late = new Promise((r) => setTimeout(r, 500, "one by one").unref());
  assert.notEqual(await Promise.race([rexMux(exec).look(), late]), "one by one");
});

test("look: a failed, rejected or unreadable list is agents null, never an empty list", async () => {
  for (const v of [{ code: 1 }, new Error("killed"), { stdout: "not json" }, { stdout: "" }]) {
    const r = await rexMux(fx(base({ " list": v })).exec).look();
    assert.equal(r.agents, null);
    assert.equal(r.up, false);
    assert.deepEqual(r.folders, []);
  }
});

test("kinds is the list herdr-app.js gives", async () => {
  const k = await rexMux(fx(base({ "sh -c": { stdout: "claude\n" } })).exec).kinds();
  assert.deepEqual(k.map((x) => [x.key, x.installed]), [["claude", true], ["codex", false], ["omp", false], ["pi", false]]);
});

test("open launches through the helper once, with the task after -- and 120 s to answer", async () => {
  const f = fx(base());
  const r = await rexMux(f.exec).open({ folder: "/r", argv: ["claude"], task: "-do it" });
  assert.deepEqual(r, { folder: "/r", address: "rex:{}" });
  assert.equal(f.calls.length, 1);
  assert.equal(typed(f.calls), false);
  assert.deepEqual(f.calls[0].slice(2), ["launch", "/r", "claude", JSON.stringify(["env", "-u", "FORGE_NEVER_ASK", "claude", "--", "-do it"])]);
  assert.deepEqual(f.opts[0], { timeout: 120000 });
});

test("open puts codex-start.sh in front of a Codex, and env in front of an agent that never asks", async () => {
  const f = fx(base());
  await rexMux(f.exec).open({ folder: "/r", argv: ["/bin/codex", "--no-daemon"], task: "go", mode: "yolo" });
  const argv = JSON.parse(f.calls[0].at(-1));
  assert.equal(f.calls[0].at(-2), "codex");
  assert.deepEqual(argv.slice(0, 3), ["env", "FORGE_NEVER_ASK=1", "sh"]);
  assert.match(argv[3], /\/multiplexers\/codex-start\.sh$/);
  assert.ok(existsSync(argv[3]));
  assert.deepEqual(argv.slice(4), ["/bin/codex", "--no-daemon", "--", "go"]);
  await rexMux(f.exec).open({ folder: "/r", argv: ["pi"], task: "" });
  assert.deepEqual(JSON.parse(f.calls[1].at(-1)), ["env", "-u", "FORGE_NEVER_ASK", "pi"]); // a Rex server's own FORGE_NEVER_ASK reaches no agent that may ask
  assert.equal(typed(f.calls), false);
});

test("open refuses another kind and runs nothing", async () => {
  const f = fx(base());
  await assert.rejects(rexMux(f.exec).open({ folder: "/r", argv: ["zsh"], task: "x" }), { message: "Rex starts only claude, codex, pi and omp." });
  assert.equal(f.calls.length, 0);
});

test("open: a start that is not confirmed says so and is not tried again; a refusal gives the helper's line", async () => {
  for (const v of [{ code: 2, stderr: "uncertain" }, new Error("killed")]) {
    const f = fx(base({ " launch ": v }));
    await assert.rejects(rexMux(f.exec).open({ folder: "/r", argv: ["claude"] }), { message: "Rex did not confirm the start. Look in Rex before you start it again.", uncertain: true });
    assert.equal(f.calls.length, 1);
  }
  const f = fx(base({ " launch ": { code: 1, stderr: "rex: operation refused\n" } }));
  await assert.rejects(rexMux(f.exec).open({ folder: "/r", argv: ["claude"] }), (e) => e.message === "rex: operation refused" && !e.uncertain);
  assert.equal(f.calls.length, 1);
});

test("focus gives the helper the address and the kind of the last good look", async () => {
  let list = { stdout: LIST };
  const f = fx((line) => (line.endsWith(" list") ? list : base()(line)));
  const m = rexMux(f.exec);
  await m.look();
  list = { code: 1 };
  await m.look();
  await m.focus(A2);
  assert.deepEqual(f.calls.at(-1).slice(2), ["focus", A2, "codex"]);
  assert.equal(typed(f.calls), false);
});

test("focus of an address that is not listed runs nothing; a failed focus gives the helper's line", async () => {
  const f = fx(base({ " focus ": { code: 1, stderr: "rex: identity changed\n" } }));
  const m = rexMux(f.exec);
  await assert.rejects(m.focus(A1), { message: "That agent is not in Rex now." });
  assert.equal(f.calls.length, 0);
  await m.look();
  const n = f.calls.length;
  await assert.rejects(m.focus("rex:{}"), { message: "That agent is not in Rex now." });
  assert.equal(f.calls.length, n);
  await assert.rejects(m.focus(A1), { message: "rex: identity changed" });
});

test("events follows rex only after a look that found the server up", async () => {
  const asked = [], stream = (cmd, args) => { asked.push([cmd, ...args]); return { onLine() {} }; };
  let list = { stdout: '{"up":false,"agents":[]}' };
  const f = fx((line) => (line.endsWith(" list") ? list : {}));
  const m = rexMux(f.exec);
  assert.equal(await m.events(stream), null);
  await m.look();
  assert.equal(await m.events(stream), null);
  assert.deepEqual(asked, []);
  assert.equal(f.calls.length, 1); // only the list: events runs no rex
  list = { stdout: LIST };
  await m.look();
  assert.ok(await m.events(stream));
  assert.deepEqual(asked, [["rex", "--autostart=false", "events", "--json"]]);
  assert.equal(typed([...f.calls, ...asked]), false);
  list = { code: 1 };
  await m.look();
  assert.equal(await m.events(stream), null);
});

test("events drops the lines that say a client came or went, which every look causes", async () => {
  let line;
  const onEnd = () => {}, stop = () => {};
  const m = rexMux(fx(base()).exec);
  await m.look();
  const s = await m.events(() => ({ onLine: (fn) => { line = fn; }, onEnd, stop }));
  const got = [];
  s.onLine((l) => got.push(l));
  const event = (type) => JSON.stringify({ type: "session_event", payload: { session_id: "session:1", event: { type, payload: {} } } });
  const pass = ['{"type":"session_created","payload":{}}', event("state_changed"), "not json", "null"];
  for (const l of [event("client_connected"), ...pass, event("client_disconnected")]) line(l);
  assert.deepEqual(got, pass);
  assert.equal(s.onEnd, onEnd);
  assert.equal(s.stop, stop);
});
