import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { herdrApp } from "./herdr-app.js";

const fx = (table) => { const calls = []; return { calls, exec: async (cmd, args) => { calls.push([cmd, ...args]); const v = table([cmd, ...args].join(" ")); if (v instanceof Error) throw v; return { code: 0, stdout: "", stderr: "", ...v }; } }; };

const HC = '{"hidden_finished":0,"terminals":[{"address":"t2f","agent":"claude-code","cwd":"/path","state":"live","status":"working","turn":1,"where":"a / b"},{"address":"t7s","agent":"zsh","cwd":"/shell","state":"live","turn":0,"where":"a / 1"},{"address":"mini/t9","agent":"claude-code","cwd":"/far","state":"live","status":"idle","turn":1,"where":"x / y"},{"address":"t8","agent":"codex","cwd":"/gone","state":"finished","turn":1,"where":"x / z"}]}';
const LS = '{"spaces":[{"id":"sp1","name":"a","folder":"/space","machine":null,"tabs":[]},{"id":"sp2","name":"b","folder":"/far2","machine":"mini","tabs":[]}]}';
const base = (over = {}) => (line) => {
  for (const [p, v] of Object.entries(over)) if (line.startsWith(p)) return v;
  if (line.startsWith("hc ls")) return { stdout: HC };
  if (line.startsWith("herdr-app ls")) return { stdout: LS };
  return {};
};

test("look reads agents, folders, spaces", async () => {
  const r = await herdrApp(fx(base()).exec).look();
  assert.equal(r.up, true);
  assert.deepEqual(r.agents, [{ address: "t2f", status: "working", key: "claude", cwd: "/path" }]);
  assert.deepEqual([...r.folders].sort(), ["/path", "/shell", "/space"]);
  assert.deepEqual(r.spaces, [{ id: "sp1", folder: "/space" }]);
});

const trackPath = "/path/.claude/worktrees/a";
const start = "Thu Dec 17 10:00:00 2026";
const labeled = (pid, proof) => ({ stdout: JSON.stringify({
  foreground: { pid }, labels: { "forge.track": trackPath, "forge.track-owner": proof },
}) });
const owner = JSON.stringify({ path: trackPath, pid: 7, started: start });

test("look gives an agent the forge.track label owned by its foreground process", async () => {
  const f = fx(base({ "hc get t2f --json": labeled(7, owner), "env LC_ALL=C TZ=UTC0 ps -o lstart= -p 7": { stdout: start } }));
  const r = await herdrApp(f.exec).look();
  assert.equal(r.agents[0].track, trackPath);
  assert.deepEqual(f.calls.filter((c) => c[0] === "hc" && c[1] === "get"), [["hc", "get", "t2f", "--json"]]);
});

test("look ignores a label with missing, unreadable or replacement owner proof", async () => {
  for (const [pid, proof, stdout] of [[7, undefined, start], [7, "bad JSON", start], [8, owner, start],
    [7, owner, ""], [7, owner, "Fri Dec 18 10:00:00 2026"], [7, JSON.stringify({ path: "/other", pid: 7, started: start }), start]]) {
    const f = fx(base({ "hc get": labeled(pid, proof), "env LC_ALL=C TZ=UTC0 ps": { stdout } }));
    assert.equal((await herdrApp(f.exec).look()).agents[0].track, undefined);
  }
});

test("look: no label, an empty label or a failed hc get leaves the row as it was", async () => {
  for (const v of [{ stdout: '{"labels":{}}' }, { stdout: '{"labels":{"forge.track":""}}' }, { code: 3 }, new Error("no hc"), { stdout: "not json" }]) {
    const r = await herdrApp(fx(base({ "hc get": v })).exec).look();
    assert.deepEqual(r.agents, [{ address: "t2f", status: "working", key: "claude", cwd: "/path" }]);
  }
});

test("look survives failures", async () => {
  assert.equal((await herdrApp(fx(base({ "herdr-app status": { code: 1 } })).exec).look()).up, false);
  assert.deepEqual((await herdrApp(fx(base({ "hc ls": new Error("x") })).exec).look()).agents, null);
  assert.deepEqual((await herdrApp(fx(base({ "hc ls": { stdout: "not json" } })).exec).look()).agents, null);
});

test("kinds", async () => {
  const t = (env, v) => herdrApp(fx(base({ "sh -c": v })).exec, env).kinds();
  const a = await t({}, { stdout: "claude\ncodex\npi\n" });
  assert.deepEqual(a.map((k) => [k.key, k.installed]), [["claude", true], ["codex", true], ["omp", false], ["pi", true]]);
  assert.deepEqual(a[3].run, ["pi"]); // Herdr's own command for pi: no values needed
  assert.deepEqual(a[1].run, ["codex", "--no-daemon"]);
  const b = await t({ PI_PROVIDER: "x", PI_MODEL: "y" }, { stdout: "pi\n" });
  const pi = b.find((k) => k.key === "pi");
  assert.equal(pi.installed, true);
  assert.deepEqual(pi.run, ["pi", "--provider", "x", "--model", "y"]);
  assert.equal(await t({}, { code: 1 }), null);
});

test("focus puts the forge.open mark on the terminal, then runs agent.focus", async () => {
  const f = fx(base());
  await herdrApp(f.exec).focus("t7");
  const mark = f.calls.at(-2);
  assert.deepEqual(mark.slice(0, 3), ["hc", "label", "t7"]);
  assert.match(mark[3], /^forge\.open=\d{13}$/);
  assert.equal(mark.length, 4);
  assert.deepEqual(f.calls.at(-1), ["herdr-app", "do", "agent.focus", "--terminal", "t7"]);
});
test("open starts a Codex with its own app-server and its task as the start argument, with nothing typed", async () => {
  const codex = ["codex", "--no-daemon", "--dangerously-bypass-approvals-and-sandbox"];
  for (const [task, tail] of [["- fix the login", ["--", "- fix the login"]], ["", []]]) {
    const f = fx(base());
    await herdrApp(f.exec).open({ folder: "/w", argv: codex, task });
    const call = f.calls.at(-1);
    assert.ok(!call.includes("--task"));
    const argv = JSON.parse(call[call.indexOf("--argv") + 1]);
    assert.equal(argv[0], "sh");
    assert.ok(argv[1].endsWith("/multiplexers/codex-start.sh") && existsSync(argv[1]), argv[1]);
    assert.deepEqual(argv.slice(2), [...codex, ...tail]);
    assert.deepEqual(call.slice(-2), ["--focus", "false"]);
  }
});

test("open: an agent that never asks starts under env FORGE_NEVER_ASK=1 (#880)", async () => {
  const f = fx((line) => (line === "herdr-app ls" ? { stdout: LS } : {}));
  const sent = async (argv) => { await herdrApp(f.exec).open({ folder: "/w", argv, task: "t", mode: "yolo" }); const call = f.calls.at(-1); return JSON.parse(call[call.indexOf("--argv") + 1]); };
  assert.deepEqual(await sent(["claude"]), ["env", "FORGE_NEVER_ASK=1", "claude", "--", "t"]);
  assert.deepEqual(await sent(["other"]), ["env", "FORGE_NEVER_ASK=1", "other"]);
});

test("focus fails only when the mark and agent.focus both fail, with agent.focus's text", async () => {
  const refused = { code: 1, stdout: '{"error":"no such terminal"}' };
  await herdrApp(fx(base({ "herdr-app do agent.focus": refused })).exec).focus("t7"); // no window on this machine: the mark is enough
  await herdrApp(fx(base({ "herdr-app do agent.focus": new Error("spawn herdr-app ENOENT") })).exec).focus("t7");
  await herdrApp(fx(base({ "hc label": { code: 1, stderr: "x" } })).exec).focus("t7"); // the window here was moved
  await assert.rejects(herdrApp(fx(base({ "herdr-app do agent.focus": refused, "hc label": { code: 1, stderr: "x" } })).exec).focus("t7"), /no such terminal/);
  await assert.rejects(herdrApp(fx(base({ "herdr-app do agent.focus": refused, "hc label": new Error("spawn hc ENOENT") })).exec).focus("t7"), /no such terminal/);
});

test("open", async () => {
  let f = fx(base());
  assert.deepEqual(await herdrApp(f.exec).open({ folder: "/w", argv: ["claude"], task: "/forge:start #1" }), { folder: "/w", address: null });
  assert.deepEqual(f.calls.at(-1), ["herdr-app", "do", "space.new", "--folder", "/w", "--argv", '["claude","--","/forge:start #1"]', "--focus", "false"]);

  f = fx(base());
  await herdrApp(f.exec).open({ folder: "/w", argv: ["pi"], task: "/skill:start #1" });
  assert.deepEqual(f.calls.at(-1), ["herdr-app", "do", "space.new", "--folder", "/w", "--argv", '["pi","--","/skill:start #1"]', "--focus", "false"]);

  f = fx(base());
  await herdrApp(f.exec).open({ folder: "/w", argv: ["omp"], task: "/skill:start #1" });
  assert.deepEqual(f.calls.at(-1), ["herdr-app", "do", "space.new", "--folder", "/w", "--argv", '["omp","--","/skill:start #1"]', "--focus", "false"]);

  f = fx(base({ "herdr-app ls": { stdout: '{"spaces":[{"id":"sp1","folder":"/w","machine":null}]}' } }));
  await herdrApp(f.exec).open({ folder: "/w", argv: ["claude"], task: "t" });
  assert.deepEqual(f.calls.at(-1).slice(0, 7), ["herdr-app", "do", "tab.new", "--space", "sp1", "--folder", "/w"]);

  f = fx(base({ "herdr-app do": { stdout: '{\n  "space": "sp1",\n  "tab": "tb1",\n  "terminal": "t9"\n}\n' } }));
  assert.deepEqual(await herdrApp(f.exec).open({ folder: "/w", argv: ["claude"], task: "t" }), { folder: "/w", address: "t9" });

  f = fx(base({ "herdr-app do": { code: 1, stderr: "no window" } }));
  await assert.rejects(herdrApp(f.exec).open({ folder: "/w", argv: [], task: "t" }), /no window/);

  const task = 'a "q" $(x)\nb';
  f = fx(base());
  await herdrApp(f.exec).open({ folder: "/w", argv: [], task });
  assert.equal(f.calls.at(-1)[f.calls.at(-1).indexOf("--task") + 1], task);

  f = fx(base());
  await herdrApp(f.exec).open({ folder: "/w", argv: ["claude"], task });
  assert.deepEqual(JSON.parse(f.calls.at(-1)[f.calls.at(-1).indexOf("--argv") + 1]), ["claude", "--", task]);
  assert.ok(!f.calls.at(-1).includes("--task"));
});

test("events: hc events --json when the app is up, nothing when herdr-app status fails or cannot run (#643)", async () => {
  const made = [], stream = (cmd, args) => { made.push([cmd, ...args]); return "s"; };
  assert.equal(await herdrApp(fx(base()).exec).events(stream), "s");
  assert.deepEqual(made, [["hc", "events", "--json"]]);
  assert.equal(await herdrApp(fx(base({ "herdr-app status": { code: 1 } })).exec).events(stream), null);
  assert.equal(await herdrApp(fx(base({ "herdr-app status": new Error("ENOENT") })).exec).events(stream), null);
  assert.equal(made.length, 1);
});

test("look retains valid native activity timestamps", async () => {
  for (const value of [123456, null, "bad", -1]) {
    const hc = JSON.parse(HC); hc.terminals[0].status_ms = value;
    const r = await herdrApp(fx(base({ "hc ls": { stdout: JSON.stringify(hc) } })).exec).look();
    assert.equal(r.agents[0].status_ms, value === 123456 ? value : undefined);
  }
});

test("look reads activity from terminal details", async () => {
  for (const value of [123456, "bad"]) {
    const detail = { status_ms: value, labels: {} };
    const r = await herdrApp(fx(base({ "hc get": { stdout: JSON.stringify(detail) } })).exec).look();
    assert.equal(r.agents[0].status_ms, value === 123456 ? value : undefined);
  }
});
