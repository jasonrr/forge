import { test } from "node:test";
import assert from "node:assert/strict";
import { run, nodeAdapter, stream } from "./adapter.js";
import { createLoader } from "./load.js";
import { muxes } from "./server.js";
import { dirname, join } from "node:path";
import { mkdir, mkdtemp, readFile, readdir, realpath, rm, stat, symlink, readlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";

const file = (name, place, more = {}) => ({ name, place, off: `${name} is off.`, look: async () => ({ up: true, agents: [], folders: [], spaces: [] }), ...more });
const fsNone = { readText: async () => "", readdir: async () => [] };
const adapter = (...muxes) => nodeAdapter({ env: { HOME: "/h" }, muxes, fs: fsNone });
const agent = { address: "t1", status: "idle", key: "claude", cwd: "/a" };
const mkMux = () => {
  const m = { name: "m", place: "terminal", off: "Off.", opened: [], look: async () => ({ up: true, agents: [agent], folders: ["/a"], spaces: [] }), kinds: async () => [], open: async (x) => { m.opened.push(x); return x; } };
  return m;
};
const fakeFs = { readText: async () => "~/code/x # mine\n", readdir: async () => { throw new Error("no"); } };
const env = { HOME: "/home/u" };

test("run: exit codes, rejections, timeout, closed stdin", async () => {
  assert.deepEqual(await run("sh", ["-c", "printf hi; exit 3"]), { code: 3, stdout: "hi", stderr: "" });
  assert.equal((await run("sh", ["-c", "printf ok"])).code, 0);
  await assert.rejects(run("no-such-program-forge", []));
  await assert.rejects(run("true", [], { on: "mini" }), /own machine/);
  const t = Date.now();
  await assert.rejects(run("sleep", ["5"], { timeout: 200 }));
  assert.ok(Date.now() - t < 2000);
  const c = await run("cat", []);
  assert.equal(c.code, 0);
  assert.equal(c.stdout, "");
  assert.equal((await run("sh", ["-c", "exit 7"], { input: "x".repeat(1024 * 1024) })).code, 7);
});

test("readText: a file over the limit is refused without being read", async () => {
  let reads = 0;
  const A = nodeAdapter({ muxes: [mkMux()], env, fs: { stat: async () => ({ size: 11 }), readText: async () => { reads += 1; return "text"; }, readdir: async () => [] } });
  await assert.rejects(A.readText("/x", null, 10), /\/x is over the limit of 10 bytes/);
  assert.equal(reads, 0);
  assert.equal(await A.readText("/x", null, 11), "text");
  assert.equal(await A.readText("/x"), "text");
  const dir = await mkdtemp(join(tmpdir(), "forge-limit-")); // the real file system: the default fs has stat
  try {
    await writeFile(join(dir, "f"), "12345");
    const real = nodeAdapter({ muxes: [mkMux()], env });
    await assert.rejects(real.readText(join(dir, "f"), null, 4), /over the limit/);
    assert.equal(await real.readText(join(dir, "f"), null, 5), "12345");
  } finally { await rm(dir, { recursive: true, force: true }); }
});

test("folders, agents, up", async () => {
  const A = nodeAdapter({ exec: async () => ({ code: 1, stdout: "", stderr: "" }), muxes: [mkMux()], fs: fakeFs, env });
  assert.deepEqual(A.agents(null), []);
  assert.equal(A.up(), false);
  assert.deepEqual(await A.folders(), { groups: [{ on: null, paths: ["/a"] }, { on: null, paths: ["/home/u/code/x"] }], machines: [], ready: true });
  assert.equal(A.agents(null).length, 1);
  assert.deepEqual(A.agents("mini"), []);
  assert.equal(A.up(), true);
  assert.equal(A.home(), "/home/u");
  await assert.rejects(A.readText("/x", "mini"), /own machine/);
  const B = nodeAdapter({ muxes: [mkMux()], fs: fakeFs, env });
  await B.look();
  assert.equal(B.up(), true);
  assert.equal(B.agents(null).length, 1);
});

test("cache and openAgent", async () => {
  const mux = mkMux();
  const A = nodeAdapter({ muxes: [mux], fs: fakeFs, env });
  A.cache.set("k", 1);
  assert.equal(A.cache.get("k"), 1);
  A.cache.set("k", null);
  assert.equal(A.cache.get("k"), undefined);
  await assert.rejects(A.openAgent({ folder: "/w", on: "mini", argv: [], task: "" }));
  await A.openAgent({ folder: "/w", on: null, argv: [], task: "" });
  assert.deepEqual(mux.opened, [{ folder: "/w", argv: [], task: "" }]);
  assert.equal(await A.agentKinds("mini"), null);
});

test("the core takes it", async () => {
  const L = createLoader(nodeAdapter({ exec: async () => ({ code: 1, stdout: "", stderr: "" }), muxes: [mkMux()], fs: fakeFs, env }));
  const r = await L.discoverRepos();
  assert.deepEqual(r.repos, []);
  assert.equal(r.ready, true);
});

test("a terminal list that cannot be read keeps the last agents", async () => {
  const a = { address: "t9", status: "working", key: "claude", cwd: "/w" }; let agents = [a];
  const A = adapter(file("m", "terminal", { look: async () => ({ up: true, agents, folders: [], spaces: [] }) }));
  await A.look(); assert.deepEqual(A.agents(null, true), [{ ...a, mux: "m" }]);
  agents = null; await A.look(); assert.deepEqual(A.agents(null), [{ ...a, mux: "m" }]);
  assert.deepEqual(A.agents(null, true), []);
  assert.equal(A.offOf("m"), null); // it answered: only its list was not read
  await A.folders(); assert.deepEqual(A.agents(null), [{ ...a, mux: "m" }]);
  agents = []; await A.look(); assert.deepEqual(A.agents(null), []);
});

test("each row has its file's name in mux", async () => {
  const row = (address) => async () => ({ up: true, agents: [{ address, mux: "what the file said" }], folders: [`/${address}`], spaces: [] });
  const A = adapter(file("a", "terminal", { look: row("1") }), file("b", "forge", { look: row("2") }), file("c", "terminal", { look: row("3") }));
  await A.look();
  assert.deepEqual(A.agents(null), [{ address: "1", mux: "a" }, { address: "2", mux: "b" }, { address: "3", mux: "c" }]);
  assert.deepEqual((await A.folders()).groups, ["/1", "/2", "/3"].map((p) => ({ on: null, paths: [p] })));
});

test("a file that cannot be read keeps its own last agents, and is off when its look rejected", async () => {
  let n = 0, second = async () => ({ up: true, agents: [{ address: "b1" }], folders: [], spaces: [] });
  const A = adapter(file("a", "terminal", { look: async () => ({ up: true, agents: [{ address: `a${++n}` }], folders: [], spaces: [] }) }), file("b", "terminal", { look: () => second() }));
  await A.look();
  for (const [fails, off] of [[async () => ({ up: true, agents: null, folders: [], spaces: [] }), null], [async () => { throw new Error("x"); }, "b is off."]]) {
    second = fails; await A.look();
    assert.deepEqual(A.agents(null), [{ address: `a${n}`, mux: "a" }, { address: "b1", mux: "b" }]);
    assert.equal(A.offOf("b"), off);
  }
  assert.equal(A.offOf("a"), null);
  assert.equal(A.offOf("nobody"), "No program opens that agent.");
});

test("a relay list that cannot be read keeps the last one", async () => {
  const relays = [{ id: "r1", state: "idle" }]; let now = relays;
  const A = adapter(file("m", "terminal"), file("relay", "forge", { look: async () => ({ up: now !== null, agents: now && [], relays: now, folders: [], spaces: [] }) }));
  assert.deepEqual(A.relays(), []);
  await A.look(); now = null; await A.look();
  assert.deepEqual(A.relays(), relays);
});

test("focus goes to the file of that name, and to no other", async () => {
  const focused = [], mk = (name) => file(name, "terminal", { look: async () => ({ up: true, agents: [{ address: "t1" }], folders: [], spaces: [] }), focus: async (address) => { focused.push([name, address]); } });
  const A = adapter(mk("a"), mk("b"));
  await A.focus("t1", "b");
  assert.deepEqual(focused, [["b", "t1"]]);
  await assert.rejects(A.focus("t1", "nobody"), /^Error: No program opens that agent\.$/);
  assert.equal(focused.length, 1);
});

test("events: one stream for each file that has one, and none for a file that is followed already (#643)", async () => {
  const asked = [], mk = (name, cmd, more) => file(name, "terminal", { events: async (stream) => { asked.push(name); return cmd && stream(cmd, []); }, ...more });
  const A = adapter(mk("a", "true", { eventsStartWithList: true }), mk("b", null), mk("c", "true"), file("d", "terminal", { events: async () => { throw new Error("x"); } }));
  const all = await A.events();
  assert.deepEqual(all.map((e) => [e.name, e.skipFirst, typeof e.stream.onLine]), [["a", true, "function"], ["c", false, "function"]]);
  asked.length = 0;
  const rest = await A.events(new Set(["a"]));
  assert.deepEqual([asked, rest.map((e) => e.name)], [["b", "c"], ["c"]]);
  [...all, ...rest].forEach((e) => e.stream.stop());
});

test("openAgent says which file started the agent", async () => {
  const A = adapter(file("a", "terminal", { open: async ({ folder }) => ({ folder, address: "t1" }) }));
  assert.deepEqual(await A.openAgent({ folder: "/w", on: null, argv: [], task: "" }), { folder: "/w", address: "t1", mux: "a" });
});

test("the default place is the first entry's, and its starting file is the first entry of that place", async () => {
  const down = file("a", "terminal", { look: async () => ({ up: false, agents: [], folders: [], spaces: [] }) });
  const A = adapter(down, file("b", "terminal"), file("relay", "forge"));
  await A.look();
  assert.deepEqual([A.first, A.up(), A.up("terminal"), A.up("forge")], ["terminal", false, false, true]);
});

test("digest: sha1 in hex, the token of a confirm page", () => {
  assert.equal(nodeAdapter({ exec: async () => ({ code: 0, stdout: "", stderr: "" }) }).digest("a"), "86f7e437faa5a7fce15d1ddcb9eaeaea377667b8");
});

test("look asks both multiplexers at once", async () => {
  let release; const gate = new Promise((r) => { release = r; }); let asked = false;
  const A = nodeAdapter({ env: {}, muxes: [{ name: "a", place: "terminal", look: async () => { await gate; return { up: true, agents: [], folders: [], spaces: [] }; } }, { name: "b", place: "forge", look: async () => { asked = true; release(); return { agents: [] }; } }], fs: { readText: async () => "", readdir: async () => [] } });
  await Promise.race([A.look(), new Promise((r) => setTimeout(r, 500))]);
  assert.equal(asked, true);
});

test("two openers: each place has its own up, kinds and open, and the folders of both are repositories", async () => {
  const opened = [], mk = (name, more) => ({ name, off: "Off.", look: async () => ({ up: true, agents: [], folders: [], spaces: [] }), kinds: async () => [{ key: name }], open: async (o) => { opened.push([name, o]); return { address: name }; }, ...more });
  let herdrUp = true;
  const herdr = mk("herdr", { place: "terminal", look: async () => ({ up: herdrUp, agents: [], folders: ["/f"], spaces: [] }) }), relay = mk("relay", { place: "forge", look: async () => ({ up: true, agents: [], relays: [], folders: [], spaces: [] }) });
  const job = { folder: "/w", on: null, argv: ["claude"], task: "x" };
  for (const [mux, also, first] of [[herdr, relay, "terminal"], [relay, herdr, "forge"]]) {
    const A = nodeAdapter({ env: { HOME: "/h" }, muxes: [mux, also], fs: { readText: async () => "", readdir: async () => [] } });
    assert.equal(A.first, first);
    assert.deepEqual([A.up("terminal"), A.up("forge")], [false, false]); // nobody looked yet
    herdrUp = false; await A.look();
    assert.deepEqual([A.up("terminal"), A.up("forge"), A.up()], [false, true, first === "forge"]);
    herdrUp = true;
    assert.deepEqual((await A.folders()).groups, [{ on: null, paths: ["/f"] }]);
    assert.equal(A.up("terminal"), true);
    assert.deepEqual([await A.kindsOf("terminal"), await A.kindsOf("forge")], [[{ key: "herdr" }], [{ key: "relay" }]]);
    opened.length = 0;
    for (const how of ["terminal", "forge", undefined]) await A.openAgent({ ...job, how });
    assert.deepEqual(opened.map(([name]) => name), ["herdr", "relay", first === "terminal" ? "herdr" : "relay"]);
    assert.deepEqual(opened[1][1], { folder: "/w", argv: ["claude"], task: "x" });
    await assert.rejects(A.openAgent({ ...job, how: "moon" }), /No program opens an agent there/);
  }
  const one = nodeAdapter({ env: { HOME: "/h" }, muxes: [herdr], fs: { readText: async () => "", readdir: async () => [] } });
  await one.look();
  assert.deepEqual([one.up("forge"), await one.kindsOf("forge")], [false, null]);
  await assert.rejects(one.openAgent({ ...job, how: "forge" }), /No program opens an agent there/);
});

test("run passes input on stdin", async () => {
  assert.equal((await run("cat", [], { input: "abc" })).stdout, "abc");
});

test("web Home's adapter keeps checkCode", () => {
  assert.equal(typeof nodeAdapter({ exec: async () => ({ code: 0, stdout: "", stderr: "" }) }).checkCode, "function");
});

async function saveFolder(t) {
  const dir = await mkdtemp(join(tmpdir(), "forge-doc-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return realpath(dir);
}

async function competingSaves(a, b, path, alias, base, texts) {
  const results = await Promise.allSettled([a.writeText(path, texts[0], base), b.writeText(alias, texts[1], base)]);
  const won = results.findIndex((r) => r.status === "fulfilled");
  assert.notEqual(won, -1);
  const { recovery, concurrent, warning } = results[won].value;
  assert.equal(await readFile(recovery, "utf8"), base);
  assert.equal(concurrent, false);
  assert.equal(warning, null);
  const other = results[1 - won];
  assert.equal(other.status, "rejected");
  assert.equal(other.reason.code, "STALE");
  assert.equal(await readFile(path, "utf8"), texts[won]);
  return texts[won];
}

test("writeText queues canonical paths across aliases and adapters, and retains prior saves", async (t) => {
  const dir = await saveFolder(t), path = join(dir, "a.md"), alias = join(dir, "alias.md");
  const leftover = join(dir, ".a.md.forge-999999999-1"), otherSave = await mkdtemp(join(dir, ".forge-save-"));
  await writeFile(path, "one");
  await writeFile(leftover, "old temp");
  await writeFile(join(otherSave, "previous.md"), "other version");
  await symlink("a.md", alias);
  const a = nodeAdapter({ env }), b = nodeAdapter({ env });
  const won = await competingSaves(a, a, path, alias, "one", ["two", "three"]);
  await competingSaves(a, b, `${dir}/./a.md`, alias, won, ["four", "five"].map((text) => text + "\r\n"));
  assert.equal(await readlink(alias), "a.md");
  assert.equal(await readFile(leftover, "utf8"), "old temp");
  assert.equal(await readFile(join(otherSave, "previous.md"), "utf8"), "other version");
  assert.equal((await readdir(dir)).filter((name) => name.startsWith(".forge-save-")).length, 3);
});

test("writeText creates through a symlink parent and creates merge scratch files", async (t) => {
  const dir = await saveFolder(t), parent = join(dir, "new"), link = join(dir, "link");
  await mkdir(parent);
  await symlink(parent, link);
  const a = nodeAdapter({ env, fs: { realpath, mkdtemp, mkdir: async () => {} } });
  const input = "$() '\r\n☃";
  assert.deepEqual(await a.writeText(join(link, "doc.md"), input, null), { recovery: null, concurrent: false, warning: null });
  assert.equal(await readFile(join(parent, "doc.md"), "utf8"), input);
  assert.deepEqual(await readdir(parent), ["doc.md"]);
  assert.equal(await readlink(link), parent);
  assert.match(await a.scratch(), /forge-merge$/);
});

test("writeText propagates typed helper failures and reports possible publication on unknown outcomes", async (t) => {
  const dir = await saveFolder(t), path = join(dir, "a.md");
  await writeFile(path, "base");
  let directory;
  const payload = (result) => ({ code: 0, stdout: JSON.stringify(result), stderr: "" });
  const a = nodeAdapter({ exec: async (cmd, [script], { input }) => {
    assert.equal(cmd, "python3");
    assert.match(script, /save-document\.py$/);
    const data = JSON.parse(input);
    ({ directory } = data);
    assert.deepEqual(data, { path, text: "mine", expected: "base", directory });
    assert.equal(dirname(directory), dir);
    assert.equal((await stat(directory)).mode & 0o777, 0o700);
    return payload({ ok: false, code: "EACCES", message: "permission denied" });
  } });
  await assert.rejects(a.writeText(path, "mine", "base"), { code: "EACCES", message: "permission denied" });
  for (const invoke of [
    async () => ({ code: 2, stdout: "", stderr: "helper crashed" }),
    async () => { throw Object.assign(new Error("helper timed out"), { killed: true }); },
    async () => ({ code: 0, stdout: "garbled", stderr: "" }),
    async () => payload({ ok: true, recovery: "/wrong", concurrent: false, warning: null }),
    async () => payload({ ok: false, code: "STALE" }),
  ]) {
    const a = nodeAdapter({ exec: async (_cmd, _args, { input }) => {
      ({ directory } = JSON.parse(input));
      return invoke();
    } });
    await assert.rejects(a.writeText(path, "mine", "base"), (e) => {
      assert.match(e.message, /may have been saved/i);
      assert.ok(e.message.includes(directory));
      assert.equal(a.isStale(e), false);
      return true;
    });
    assert.ok((await stat(directory)).isDirectory());
  }
});

test("writeText says python3 is required when the executable is missing", async (t) => {
  const dir = await saveFolder(t), path = join(dir, "new.md");
  const a = nodeAdapter({ exec: (_cmd, args, options) => run("missing-python3-forge-test", args, options) });
  await assert.rejects(a.writeText(path, "x".repeat(1024 * 1024), null), { code: "ENOENT", message: /requires python3/ });
  assert.deepEqual(await readdir(dir), []);
});

test("stream: an onEnd added after the end still runs", async () => {
  const s = stream("true", []);
  await new Promise((r) => s.onEnd(r));
  let late = 0; s.onEnd(() => late++);
  assert.equal(late, 1);
});

test("stream: lines that come before the first listener are held for it, and the end comes after them", async () => {
  const s = stream("sh", ["-c", "echo a; echo b"]), seen = [];
  s.onEnd(() => seen.push("end"));
  await new Promise((r) => setTimeout(r, 300)); // the command has ended, and nothing listens for its lines yet
  s.onLine((l) => seen.push(l));
  s.onEnd(() => seen.push("late end"));
  assert.deepEqual(seen, ["a", "b", "end", "late end"]);
});

test("setTerminal: the named terminal file starts the Terminal place; every file is still read", async () => {
  const opened = [], mux = (name, place) => file(name, place, {
    look: async () => ({ up: name !== "herdr-app", agents: [{ ...agent, address: name }], folders: [], spaces: [] }),
    kinds: async () => [name], open: async () => { opened.push(name); return {}; },
  });
  const A = adapter(mux("herdr-app", "terminal"), mux("relay", "forge"), mux("rex", "terminal"));
  A.setTerminal("relay"); A.setTerminal("orca"); // no terminal file of that name: nothing changes
  assert.equal(A.terminal().name, "herdr-app");
  A.setTerminal("rex");
  assert.equal(A.terminal().name, "rex");
  await A.look();
  await A.openAgent({ how: "terminal" });
  await A.openAgent({});
  assert.deepEqual(opened, ["rex", "rex"]);
  assert.deepEqual([await A.kindsOf("terminal"), await A.agentKinds(null), A.up("terminal"), A.up()], [["rex"], ["rex"], true, true]);
  assert.deepEqual(A.agents(null).map((a) => a.mux), ["herdr-app", "relay", "rex"]);
  assert.equal(A.first, "terminal");
  A.setTerminal("herdr-app");
  assert.equal(A.terminal().name, "herdr-app");
});

test("all six adapters at once: equal addresses never mix, a failed program loses only its own, an unknown name is refused", async () => {
  const calls = [], out = (v) => ({ code: 0, stdout: JSON.stringify(v), stderr: "" });
  const row = { address: "same", kind: "claude", cwd: "/a", status: "idle" };
  let broken = "";
  const exec = async (cmd, args) => {
    const line = [cmd === "python3" ? args[0].split("/").pop() : cmd, ...(cmd === "python3" ? args.slice(1) : args)].join(" ");
    calls.push(line);
    if (broken && line.startsWith(broken)) return { code: 1, stdout: "", stderr: "no" };
    if (line === "hc ls --json") return out({ terminals: [{ address: "same", state: "live", cwd: "/a", agent: "claude" }] });
    if (line === "herdr-app ls") return out({ spaces: [] });
    if (line === "muster relay list --json") return out({ relays: [{ id: "same", state: "idle", kind: "claude", cwd: "/a" }] });
    if (line === "rex.py list" || line === "tmux.py list") return out({ up: true, agents: [row] });
    if (line.startsWith("orca terminal list")) return out({ ok: true, result: { terminals: [{ handle: "same", tabId: "t", leafId: "l", worktreePath: "/a", executionHostId: "local", connected: true }] } });
    if (line.startsWith("orca worktree ps")) return out({ ok: true, result: { worktrees: [{ agents: [{ paneKey: "t:l", agentType: "claude", state: "idle" }] }] } });
    if (line.startsWith("orca ")) return out({ ok: true, result: {} });
    if (line === "herdr agent list") return out({ result: { agents: [{ pane_id: "same", terminal_id: "T", agent: "claude", cwd: "/a", agent_status: "idle" }] } });
    if (line.startsWith("herdr agent get")) return out({ result: { agent: { terminal_id: "T" } } });
    if (line.startsWith("herdr ")) return out({ result: {} });
    if (cmd === "muster") return { code: 1, stdout: "", stderr: "" };
    return out({});
  };
  const all = muxes(undefined, exec, {}), A = nodeAdapter({ env: { HOME: "/h" }, muxes: all, fs: fsNone });
  const names = ["herdr-app", "relay", "rex", "tmux", "orca", "herdr"], rows = () => A.agents(null).map((a) => [a.mux, a.address]);
  await A.look();
  assert.deepEqual(rows(), names.map((n) => [n, "same"]));

  const focus = {
    "herdr-app": [/^hc label same forge\.open=\d+$/, /^herdr-app do agent\.focus --terminal same$/], relay: [],
    rex: [/^rex\.py focus same claude$/], tmux: [/^tmux\.py focus same claude$/],
    orca: [/^orca terminal switch --terminal same --environment local --json$/], herdr: [/^herdr agent get same$/, /^herdr agent focus same$/],
  };
  for (const name of names) {
    calls.length = 0;
    if (name === "relay") await assert.rejects(A.focus("same", name), /has no tab/);
    else await A.focus("same", name);
    assert.equal(calls.length, focus[name].length, `${name}: ${calls}`);
    focus[name].forEach((re, i) => assert.match(calls[i], re, name));
  }
  calls.length = 0;
  await assert.rejects(A.focus("same", "zellij"), /No program opens that agent/);
  assert.equal(calls.length, 0);

  broken = "tmux.py";
  await A.look();
  assert.deepEqual(rows(), names.map((n) => [n, "same"])); // its own last row stays
  assert.deepEqual(names.filter((n) => A.offOf(n)), ["tmux"]);
});

test("setTerminal: a default place of Forge stays", async () => {
  const A = adapter(file("relay", "forge", { kinds: async () => ["relay"] }), file("herdr-app", "terminal"), file("rex", "terminal"));
  A.setTerminal("rex");
  assert.deepEqual([A.first, await A.agentKinds(null)], ["forge", ["relay"]]);
});

test("poll: only the polled file is read, one read at a time; the other files' rows, up and folders stay", async () => {
  let release, reads = { a: 0, rex: 0 }, status = "idle", broken = false;
  const seen = (name, more) => ({ up: true, agents: [{ ...agent, address: name, status }], folders: ["/" + name], spaces: [], ...more });
  const A = nodeAdapter({ env: { HOME: "/h" }, fs: fsNone, muxes: [
    file("rex", "terminal", { polled: true, look: async () => { reads.rex++; await new Promise((r) => { release = r; }); if (broken) throw new Error("x"); return seen("rex"); } }),
    file("a", "forge", { look: async () => { reads.a++; return seen("a"); } }),
  ] });
  const first = A.look(); release(); await first;
  status = "working";
  const one = A.poll(), two = A.poll();
  release(); await Promise.all([one, two]);
  assert.deepEqual(reads, { a: 1, rex: 2 });
  assert.deepEqual(A.agents(null).map((a) => [a.mux, a.status]), [["rex", "working"], ["a", "idle"]]);
  assert.deepEqual([A.up("terminal"), A.up("forge")], [true, true]);
  broken = true;
  const bad = A.poll(); release(); await bad; // it does not reject
  assert.deepEqual(A.agents(null).map((a) => a.address), ["rex", "a"]);
  assert.deepEqual([A.up("terminal"), A.up("forge")], [false, true]);
  broken = false;
  const last = A.folders(); release();
  assert.deepEqual((await last).groups.map((g) => g.paths[0]), ["/rex", "/a"]);
  const after = A.poll(); release(); await after;
  assert.deepEqual(reads, { a: 2, rex: 5 });
});

test("look: a polled file that hangs holds it back for a short time only, and its late read is taken", async () => {
  let release, hang = false, status = "idle";
  const rows = () => [{ ...agent, status }];
  const A = nodeAdapter({ env: { HOME: "/h" }, fs: fsNone, wait: 10, muxes: [
    file("rex", "terminal", { polled: true, look: async () => { if (hang) await new Promise((r) => { release = r; }); return { up: true, agents: rows(), folders: [] }; } }),
    file("a", "forge", { look: async () => ({ up: true, agents: rows(), folders: [] }) }),
  ] });
  await A.look();
  hang = true; status = "working";
  const reading = A.look();
  assert.equal(A.agents(null, true)[0].mux, "rex");
  await reading;
  assert.deepEqual(A.agents(null).map((a) => [a.mux, a.status]), [["rex", "idle"], ["a", "working"]]);
  assert.deepEqual(A.agents(null, true).map((a) => a.mux), ["a"]);
  status = "blocked";
  release(); await A.poll(); // the poll that runs is shared
  assert.equal(A.agents(null)[0].status, "blocked");
  assert.deepEqual(A.agents(null, true), A.agents(null));
});

test("look: the first one waits for the whole read of a polled file", async () => {
  let release, seen = false;
  const A = nodeAdapter({ env: { HOME: "/h" }, fs: fsNone, wait: 1, muxes: [file("rex", "terminal", { polled: true, look: () => new Promise((r) => { release = () => r({ up: true, agents: [agent], folders: [] }); }) })] });
  const first = A.look().then(() => { seen = true; });
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(seen, false);
  release(); await first;
  assert.equal(A.agents(null).length, 1);
});

test("poll: a polled file that hangs holds up no other", async () => {
  let status = "idle", hang = false, running = 0;
  const A = nodeAdapter({ env: { HOME: "/h" }, fs: fsNone, wait: 10, muxes: [
    file("orca", "terminal", { polled: true, look: async () => { if (hang) { running++; await new Promise(() => {}); } return { up: true, agents: [], folders: [] }; } }),
    file("rex", "terminal", { polled: true, look: async () => ({ up: true, agents: [{ ...agent, status }], folders: [] }) }),
  ] });
  await A.look();
  hang = true;
  // false: a timer that ran out, so a wait that does not end fails the test and does not hang it
  const inTime = (p) => Promise.race([p.then(() => true), new Promise((r) => setTimeout(r, 500, false).unref())]);
  for (const next of ["working", "blocked"]) {
    status = next;
    assert.equal(await inTime(A.poll()), true);
    assert.equal(A.agents(null)[0].status, next);
  }
  status = "done";
  assert.equal(await inTime(A.look()), true);
  assert.equal(A.agents(null)[0].status, "done");
  assert.equal(running, 1);
});

test("poll: with no polled file, nothing is read", async () => {
  await adapter(file("a", "terminal", { look: async () => assert.fail("read") })).poll();
});
