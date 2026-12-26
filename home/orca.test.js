import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { orcaMux } from "./orca.js";

const fx = (table) => { const calls = [], opts = []; return { calls, opts, exec: async (cmd, args, o) => { calls.push([cmd, ...args]); opts.push(o); const v = table([cmd, ...args].join(" ")); if (v instanceof Error) throw v; return { code: 0, stdout: "", stderr: "", ...v }; } }; };
const ok = (result) => ({ stdout: JSON.stringify({ ok: true, result }) });
const no = (code, message = code) => ({ code: 1, stdout: JSON.stringify({ ok: false, error: { code, message } }) });
const enoent = () => Object.assign(new Error("spawn orca ENOENT"), { code: "ENOENT" });
const term = (n, over = {}) => ({ handle: "term_" + n, tabId: "tab" + n, leafId: "leaf" + n, worktreePath: "/w" + n, executionHostId: "local", connected: true, orphaned: false, ...over });
const agent = (n, over = {}) => ({ paneKey: `tab${n}:leaf${n}`, agentType: "codex", state: "working", ...over });
const TERMS = { terminals: [term(1)], truncated: false }, PS = { worktrees: [{ agents: [agent(1)] }], truncated: false };
const base = (over = {}) => (line) => {
  for (const [p, v] of Object.entries(over)) if (line.includes(p)) return v;
  if (line.startsWith("orca terminal list")) return ok(TERMS);
  if (line.startsWith("orca worktree ps")) return ok(PS);
  if (line.startsWith("orca status")) return ok({ app: { running: true }, runtime: { reachable: true } });
  if (line.startsWith("orca terminal switch")) return ok({ focus: { navigated: true } });
  if (line.startsWith("orca terminal create")) return ok({ terminal: { handle: "term_new" } });
  if (line.startsWith("orca ")) return ok({});
  if (line.startsWith("git ")) return { stdout: "/repo/.git\n" };
  if (line.startsWith("muster ")) return { code: 1 };
  return {};
};
const noFs = { mkdtemp: async (p) => p + "x", writeFile: async () => {} };
const mux = (over, more = {}) => { const f = fx(base(over)); return { ...f, m: orcaMux(f.exec, {}, { fs: noFs, pause: async () => {}, ...more }) }; };
const creates = (calls) => calls.filter((c) => c[1] === "terminal" && c[2] === "create");
const sent = (calls) => calls.some((c) => c.join(" ").includes("terminal send"));
const open = (m, over = {}) => m.open({ folder: "/repo/wt", argv: ["pi"], task: "go", ...over });

test("the file's name, place and sentences; no event stream", async () => {
  const { m, calls } = mux();
  assert.equal(m.name, "orca");
  assert.equal(m.place, "terminal");
  assert.equal(m.where, "an Orca terminal");
  assert.equal(m.off, "Orca does not answer on this machine.");
  assert.equal(m.says, "Opens in an Orca terminal on your Mac. Has your tools and logins. You can also chat with it here.");
  assert.equal(m.polled, true);
  assert.equal(await m.events(() => assert.fail()), null);
  assert.equal(calls.length, 0);
});

test("kinds: a kind that is not proven in Orca is off", async () => {
  const k = await mux({ "sh -c": { stdout: "claude\npi\n" } }).m.kinds();
  assert.deepEqual(k.filter((x) => x.installed).map((x) => x.key), ["pi"]);
});

test("look: both lists of this machine, rows with the handle as address", async () => {
  const { m, calls, opts } = mux();
  assert.deepEqual(await m.look(), { up: true, agents: [{ address: "term_1", status: "working", key: "codex", cwd: "/w1" }], folders: ["/w1"], spaces: [] });
  for (const c of [["terminal", "list"], ["worktree", "ps"]]) assert.deepEqual(calls.find((x) => x[1] === c[0] && x[2] === c[1]), ["orca", ...c, "--limit", "10000", "--environment", "local", "--json"]);
  assert.deepEqual(opts[0], { timeout: 10000 });
  assert.deepEqual(calls.at(-1), ["muster", "track", "--resolve", "--multiplexer", "orca", "--pane", "term_1", "--agent", "codex"]);
});

test("look: maps each state; a chat, another kind, another host, a dead or orphaned terminal is left out", async () => {
  const states = ["working", "blocked", "waiting", "idle", "done", "starting"];
  const terminals = [...states.map((_, i) => term(i)), term(6, { connected: false }), term(7, { orphaned: true }), term(8, { executionHostId: "ssh:x" }), term(9)];
  const agents = [...states.map((state, i) => agent(i, { state })), agent(6), agent(7), agent(8), agent(9, { agentType: "gemini" }), agent("chat")];
  const r = await mux({ "terminal list": ok({ terminals }), "worktree ps": ok({ worktrees: [{}, { agents }] }) }).m.look();
  assert.deepEqual(r.agents.map((a) => a.status), ["working", "blocked", "blocked", "idle", "idle", "unknown"]);
});

test("look: Orca that is not running is an empty list", async () => {
  const gone = { up: false, agents: [], folders: [], spaces: [] };
  assert.deepEqual(await mux({ "orca ": enoent() }).m.look(), gone);
  const quit = { code: 1, stdout: JSON.stringify({ ok: true, result: { app: { running: false }, runtime: { reachable: false } } }) };
  assert.deepEqual(await mux({ "orca status": quit, "terminal list": no("runtime_unavailable") }).m.look(), gone);
});

test("look: any other failure, or a cut list, is agents null", async () => {
  const unread = { up: false, agents: null, folders: [], spaces: [] };
  const fail = { "terminal list": new Error("killed") };
  assert.deepEqual(await mux(fail).m.look(), unread);
  assert.deepEqual(await mux({ "worktree ps": no("x") }).m.look(), unread);
  for (const status of [new Error("killed"), { stdout: "not json" }, ok({ app: { running: false }, runtime: { reachable: true } })]) assert.deepEqual(await mux({ ...fail, "orca status": status }).m.look(), unread);
  for (const p of ["terminal list", "worktree ps"]) {
    const r = await mux({ [p]: ok({ terminals: [], worktrees: [], truncated: true }) }).m.look();
    assert.deepEqual(r, { up: true, agents: null, folders: [], spaces: [] });
  }
});

test("focus switches to the handle; a refusal and a missing window say so", async () => {
  const { m, calls } = mux();
  await m.focus("term_1");
  assert.deepEqual(calls, [["orca", "terminal", "switch", "--terminal", "term_1", "--environment", "local", "--json"]]);
  await assert.rejects(mux({ switch: no("terminal_handle_stale") }).m.focus("term_1"), { message: "terminal_handle_stale", code: "terminal_handle_stale" });
  await assert.rejects(mux({ switch: ok({ focus: { navigated: false } }) }).m.focus("term_1"), { message: "Orca has no window that can show it. Open Orca, then try again." });
});

test("open refuses a Claude and runs nothing", async () => {
  const { m, calls } = mux();
  await assert.rejects(open(m, { argv: ["claude"] }), { message: "Orca starts only codex, pi and omp." });
  assert.equal(calls.length, 0);
});

test("open: shows the checkout, finds it, makes one terminal and types nothing", async () => {
  const written = [], { m, calls, opts } = mux({}, { fs: { mkdtemp: async (p) => p + "x", writeFile: async (...a) => { written.push(a); } } });
  assert.deepEqual(await open(m, { task: "secret task" }), { folder: "/repo/wt", address: "term_new" });
  const dir = join(tmpdir(), "forge-task-x");
  assert.deepEqual(written, [[join(dir, "task"), "secret task", { mode: 0o600 }]]);
  assert.deepEqual(calls.map((c) => c.filter((w) => w !== "--environment" && w !== "local" && w !== "--json").slice(0, 3).join(" ")), ["git -C /repo/wt", "orca repo show", "orca repo set", "orca worktree show", "orca terminal create"]);
  assert.deepEqual(calls[0].slice(3), ["rev-parse", "--path-format=absolute", "--git-common-dir"]);
  assert.deepEqual(calls[1].slice(3, 5), ["--repo", "path:/repo"]);
  assert.deepEqual(calls[2].slice(3, 7), ["--repo", "path:/repo", "--external-worktree-visibility", "show"]);
  assert.deepEqual(calls[3].slice(3, 5), ["--worktree", "path:/repo/wt"]);
  assert.deepEqual(calls[4].slice(3, 6), ["--worktree", "path:/repo/wt", "--command"]);
  assert.equal(calls[4][6], `'env' '-u' 'FORGE_NEVER_ASK' 'pi' -- "$(cat '${join(dir, "task")}'; rm -rf '${dir}')"`);
  assert.deepEqual(opts.at(-1), { timeout: 30000 });
  assert.equal(sent(calls), false);
});

test("open in the main checkout changes no setting; with no task writes no file", async () => {
  const { m, calls } = mux({}, { fs: { mkdtemp: () => assert.fail(), writeFile: () => assert.fail() } });
  await open(m, { folder: "/repo", task: "", mode: "yolo" });
  assert.equal(calls.some((c) => c[1] === "repo" && c[2] === "set"), false);
  assert.equal(creates(calls)[0][6], "'env' 'FORGE_NEVER_ASK=1' 'pi'");
});

test("open: a repository Orca does not know is not added", async () => {
  const { m, calls } = mux({ "repo show": no("repo_not_found") });
  await assert.rejects(open(m), { message: "Orca does not know this repository. Add it in Orca, then start again." });
  assert.equal(calls.some((c) => c[1] === "repo" && c[2] !== "show"), false);
  assert.equal(creates(calls).length, 0);
});

test("open waits for Orca to find a new worktree, 60 pauses at most", async () => {
  let pauses = 0, found = 3;
  const f = fx((line) => (line.includes("worktree show") && found-- > 0 ? no("selector_not_found") : base()(line)));
  await open(orcaMux(f.exec, {}, { fs: noFs, pause: async (ms) => { assert.equal(ms, 1000); pauses++; } }));
  assert.equal(pauses, 3);
  pauses = 0;
  const g = mux({ "worktree show": no("selector_not_found") }, { pause: async () => { pauses++; } });
  await assert.rejects(open(g.m), { message: "Orca did not find the new worktree. Nothing started." });
  assert.equal(pauses, 60);
  assert.equal(creates(g.calls).length, 0);
});

test("open: a failed terminal create, or one with no handle, ran once and is uncertain", async () => {
  for (const v of [new Error("killed"), no("boom"), { stdout: "not json" }, ok({}), ok({ terminal: {} })]) {
    const { m, calls } = mux({ "terminal create": v });
    await assert.rejects(open(m), { message: "Orca did not confirm the start. Look in Orca before you start it again.", uncertain: true });
    assert.equal(creates(calls).length, 1);
    assert.equal(sent(calls), false);
  }
});

test("the typed line gives the agent the exact task, and removes the task's folder", async () => {
  const dir = mkdtempSync(join(tmpdir(), "orca-test-")), pi = join(dir, "pi"), out = join(dir, "out");
  try {
    writeFileSync(pi, `#!/bin/sh\nprintf '%s\\0' "$@" > '${out}'\n`);
    chmodSync(pi, 0o755);
    const task = "-do 'it' \"now\" $HOME `id` $(id)\nsecond line \\ end";
    const f = fx(base({ "git ": { stdout: join(dir, ".git") + "\n" } }));
    await orcaMux(f.exec).open({ folder: dir, argv: [pi, "it's"], task });
    const line = creates(f.calls)[0][6];
    assert.equal(line.includes("second line"), false);
    const file = /cat '([^']+)'/.exec(line)[1];
    assert.equal(statSync(file).mode & 0o777, 0o600);
    execFileSync("sh", ["-c", line]);
    assert.deepEqual(readFileSync(out, "utf8").split("\0").slice(0, -1), ["it's", "--", task]);
    assert.equal(existsSync(join(file, "..")), false);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("look: an agent Home started that Orca does not list is a row while its terminal is open; one that Orca listed once is not", async () => {
  let terminals = [term("new")], agents = [];
  const f = fx((line) => (line.startsWith("orca terminal list") ? ok({ terminals }) : line.startsWith("orca worktree ps") ? ok({ worktrees: [{ agents }] }) : base()(line)));
  const m = orcaMux(f.exec, {}, { fs: noFs, pause: async () => {} }), look = async () => (await m.look()).agents.map((a) => [a.address, a.key, a.cwd, a.status]);
  assert.deepEqual(await look(), []); // a terminal that Home did not start
  await open(m);
  assert.deepEqual(await look(), [["term_new", "pi", "/wnew", "unknown"]]);
  agents = [agent("new", { agentType: "pi" })];
  assert.deepEqual(await look(), [["term_new", "pi", "/wnew", "working"]]);
  agents = [];
  assert.deepEqual(await look(), []); // it ended, and its shell stays
  await open(m);
  terminals = [];
  assert.deepEqual(await look(), []);
  terminals = [term("new")];
  assert.deepEqual(await look(), []);
});

test("open: a command before the start that ran out of time is no lost start", async () => {
  const late = Object.assign(new Error("Command failed: orca"), { killed: true, signal: "SIGTERM" });
  for (const p of ["git -C", "repo show", "repo set", "worktree show"]) {
    const { m, calls } = mux({ [p]: late });
    await assert.rejects(open(m), (e) => /did not answer in time\.$/.test(e.message) && !e.killed && !e.signal && !e.uncertain);
    assert.equal(creates(calls).length, 0);
  }
});

test("open: the task of a start that failed is removed 10 minutes later", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const gone = [], { m } = mux({ "terminal create": no("boom") }, { fs: { ...noFs, rm: async (dir) => { gone.push(dir); } } });
  await assert.rejects(open(m));
  t.mock.timers.tick(599999);
  assert.deepEqual(gone, []);
  t.mock.timers.tick(1);
  assert.deepEqual(gone, [join(tmpdir(), "forge-task-x")]);
});

test("look: a start during a read keeps its row for the next read", async () => {
  let go, terminals = [];
  const f = fx((line) => (line.startsWith("orca terminal list") ? ok({ terminals }) : line.startsWith("orca worktree ps") ? ok({ worktrees: [] }) : base()(line)));
  const exec = async (cmd, args, o) => { const r = await f.exec(cmd, args, o); if (args[1] === "ps" && !go) await new Promise((done) => { go = done; }); return r; };
  const m = orcaMux(exec, {}, { fs: noFs, pause: async () => {} }), first = m.look();
  await open(m);
  go();
  assert.deepEqual((await first).agents, []);
  terminals = [term("new")];
  assert.equal((await m.look()).agents.length, 1);
});
