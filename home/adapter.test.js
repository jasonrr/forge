import { test } from "node:test";
import assert from "node:assert/strict";
import { run, nodeAdapter, stream } from "./adapter.js";
import { createLoader } from "../herdr/mods/forge/load.js";
import { join } from "node:path";
import { tmpdir } from "node:os";

const agent = { address: "t1", status: "idle", key: "claude", cwd: "/a" };
const mkMux = () => {
  const m = { opened: [], look: async () => ({ up: true, agents: [agent], folders: ["/a"], spaces: [] }), kinds: async () => [], open: async (x) => { m.opened.push(x); return x; } };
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
});

test("folders, agents, up", async () => {
  const A = nodeAdapter({ exec: async () => ({ code: 1, stdout: "", stderr: "" }), mux: mkMux(), fs: fakeFs, env });
  assert.deepEqual(A.agents(null), []);
  assert.equal(A.up(), false);
  assert.deepEqual(await A.folders(), { groups: [{ on: null, paths: ["/a"] }, { on: null, paths: ["/home/u/code/x"] }], machines: [], ready: true });
  assert.equal(A.agents(null).length, 1);
  assert.deepEqual(A.agents("mini"), []);
  assert.equal(A.up(), true);
  assert.equal(A.home(), "/home/u");
  await assert.rejects(A.readText("/x", "mini"), /own machine/);
  const B = nodeAdapter({ mux: mkMux(), fs: fakeFs, env });
  await B.look();
  assert.equal(B.up(), true);
  assert.equal(B.agents(null).length, 1);
});

test("cache and openAgent", async () => {
  const mux = mkMux();
  const A = nodeAdapter({ mux, fs: fakeFs, env });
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
  const L = createLoader(nodeAdapter({ exec: async () => ({ code: 1, stdout: "", stderr: "" }), mux: mkMux(), fs: fakeFs, env }));
  const r = await L.discoverRepos();
  assert.deepEqual(r.repos, []);
  assert.equal(r.ready, true);
});

test("a terminal list that cannot be read keeps the last agents", async () => {
  const a = { address: "t9", status: "working", key: "claude", cwd: "/w" }; let agents = [a];
  const A = nodeAdapter({ env: { HOME: "/h" }, mux: { look: async () => ({ up: true, agents, folders: [], spaces: [] }) }, fs: { readText: async () => "", readdir: async () => [] } });
  await A.look(); agents = null; await A.look(); assert.deepEqual(A.agents(null), [a]);
  await A.folders(); assert.deepEqual(A.agents(null), [a]);
  agents = []; await A.look(); assert.deepEqual(A.agents(null), []);
});

test("a first multiplexer that cannot be read keeps its last agents, and the second's are added once", async () => {
  const a = { address: "t9", status: "working", key: "claude", cwd: "/w" }, b = { address: "r1", status: "idle", key: "pi", cwd: "/v", mux: "relay" };
  let agents = null;
  const A = nodeAdapter({ env: { HOME: "/h" }, mux: { look: async () => ({ up: true, agents, folders: [], spaces: [] }) }, also: { look: async () => ({ up: true, agents: [b], relays: [], folders: [], spaces: [] }) }, fs: { readText: async () => "", readdir: async () => [] } });
  await A.look(); assert.deepEqual(A.agents(null), [b]);
  agents = [a]; await A.look(); agents = null; await A.look(); await A.look();
  assert.deepEqual(A.agents(null), [a, b]);
});

test("a relay list that cannot be read keeps the last one", async () => {
  const relays = [{ id: "r1", state: "idle" }]; let now = relays;
  const A = nodeAdapter({ env: { HOME: "/h" }, mux: { look: async () => ({ up: true, agents: [], folders: [], spaces: [] }) }, also: { look: async () => ({ up: now !== null, agents: now && [], relays: now, folders: [], spaces: [] }) }, fs: { readText: async () => "", readdir: async () => [] } });
  await A.look(); now = null; await A.look();
  assert.deepEqual(A.relays(), relays);
});

test("digest: sha1 in hex, the token of a confirm page", () => {
  assert.equal(nodeAdapter({ exec: async () => ({ code: 0, stdout: "", stderr: "" }) }).digest("a"), "86f7e437faa5a7fce15d1ddcb9eaeaea377667b8");
});

test("look asks both multiplexers at once", async () => {
  let release; const gate = new Promise((r) => { release = r; }); let asked = false;
  const A = nodeAdapter({ env: {}, mux: { look: async () => { await gate; return { up: true, agents: [], folders: [], spaces: [] }; } }, also: { look: async () => { asked = true; release(); return { agents: [] }; } }, fs: { readText: async () => "", readdir: async () => [] } });
  await Promise.race([A.look(), new Promise((r) => setTimeout(r, 500))]);
  assert.equal(asked, true);
});

test("also: its agents are appended, and mux alone speaks for up, kinds and openAgent", async () => {
  const a = { address: "t9", status: "working", key: "claude", cwd: "/w" }, b = { address: "r1", status: "idle", key: "pi", cwd: "/v", mux: "relay" };
  const relays = [{ id: "r1" }];
  let alsoLook = async () => ({ up: false, agents: [b], relays, folders: [], spaces: [] });
  const mux = { look: async () => ({ up: true, agents: [a], folders: ["/f"], spaces: [] }), kinds: async () => [{ key: "k" }], open: async () => ({ address: "m" }) };
  const A = nodeAdapter({ env: { HOME: "/h" }, mux, also: { look: () => alsoLook() }, fs: { readText: async () => "", readdir: async () => [] } });
  assert.deepEqual(A.relays(), []);
  await A.look();
  assert.deepEqual(A.agents(null), [a, b]);
  assert.deepEqual(A.relays(), relays);
  assert.equal(A.up(), true);
  assert.deepEqual(await A.agentKinds(null), [{ key: "k" }]);
  assert.deepEqual(await A.openAgent({ folder: "/w", on: null, argv: [], task: "" }), { address: "m" });
  for (const f of [async () => { throw new Error("x"); }, async () => ({ up: true, agents: null, relays: null, folders: [], spaces: [] })]) {
    alsoLook = f; await A.look();
    assert.deepEqual(A.agents(null), [a]);
    assert.deepEqual(A.relays(), relays);
  }
});

test("run passes input on stdin", async () => {
  assert.equal((await run("cat", [], { input: "abc" })).stdout, "abc");
});

test("web Home's adapter keeps checkCode", () => {
  assert.equal(typeof nodeAdapter({ exec: async () => ({ code: 0, stdout: "", stderr: "" }) }).checkCode, "function");
});

test("writeText writes when the file is as expected, else throws stale; scratch makes its folder", async () => {
  const disk = new Map([["/d/a.md", "one"]]);
  const fs = { readText: async (p) => { if (disk.has(p)) return disk.get(p); throw Object.assign(new Error("gone"), { code: "ENOENT" }); },
    writeFile: async (p, t) => { disk.set(p, t); }, rename: async (a, b) => { disk.set(b, disk.get(a)); disk.delete(a); }, rm: async () => {}, mkdir: async () => {}, readdir: async () => [] };
  const a = nodeAdapter({ env, fs });
  await a.writeText("/d/a.md", "two", "one");
  assert.equal(disk.get("/d/a.md"), "two");
  await assert.rejects(a.writeText("/d/a.md", "three", "one"), /stale/);
  await a.writeText("/d/new.md", "x", null);
  assert.equal(disk.get("/d/new.md"), "x");
  await assert.rejects(a.writeText("/d/new.md", "y", null), /stale/);
  assert.match(await a.scratch(), /forge-merge$/);
});

test("writeText on disk: two saves from the same text, one wins; a crash's temp file is gone after the next save (#642)", async () => {
  const { mkdtemp, writeFile, readFile, readdir } = await import("node:fs/promises");
  const dir = await mkdtemp(join(tmpdir(), "forge-642-")), doc = join(dir, "a.md");
  await writeFile(doc, "one");
  const a = nodeAdapter({ env });
  const r = await Promise.allSettled([a.writeText(doc, "two", "one"), a.writeText(doc, "three", "one")]);
  assert.deepEqual(r.map((x) => x.status).sort(), ["fulfilled", "rejected"]);
  assert.match(r.find((x) => x.status === "rejected").reason.message, /stale/);
  const won = r[0].status === "fulfilled" ? "two" : "three";
  assert.equal(await readFile(doc, "utf8"), won);
  await writeFile(join(dir, ".a.md.forge-999999999-1"), "half"); // what a crash of a server between the temp write and the rename leaves
  await writeFile(join(dir, `.a.md.forge-${process.ppid}-1`), "busy"); // a server still running: its temp stays
  await a.writeText(join(dir, "x", "..", "a.md"), "four", won); // another spelling of the same document waits in the same queue
  assert.deepEqual((await readdir(dir)).sort(), [`.a.md.forge-${process.ppid}-1`, "a.md"]);
  assert.equal(await readFile(doc, "utf8"), "four");
  const b = nodeAdapter({ env }); // another queue: its own temp names, so no rename moves the other's text or fails on it
  const r2 = await Promise.allSettled([a.writeText(doc, "five", "four"), b.writeText(doc, "six", "four")]);
  for (const x of r2) if (x.status === "rejected") assert.match(x.reason.message, /stale/);
  assert.ok(["five", "six"].includes(await readFile(doc, "utf8")));
  assert.deepEqual((await readdir(dir)).sort(), [`.a.md.forge-${process.ppid}-1`, "a.md"]);
});

test("events: the first multiplexer's stream, else the second's, else null (#643)", async () => {
  const m = (s) => ({ look: async () => ({ up: true, agents: [], folders: [], spaces: [] }), events: async (stream) => s && stream(...s) });
  const spawned = (a) => a && typeof a.onLine === "function";
  assert.equal(await nodeAdapter({ mux: m(null), also: m(null) }).events(), null);
  assert.equal(await nodeAdapter({ mux: m(null) }).events(), null);
  const s = await nodeAdapter({ mux: m(null), also: m(["true", []]) }).events();
  assert.ok(spawned(s)); s.stop();
});

test("stream: an onEnd added after the end still runs", async () => {
  const s = stream("true", []);
  await new Promise((r) => s.onEnd(r));
  let late = 0; s.onEnd(() => late++);
  assert.equal(late, 1);
});
