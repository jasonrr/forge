import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, mkdtempSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as load from "./load.js";
import * as model from "./model.js";
const { createLoader } = load;

// A fake adapter. run: (cmd, args, opts) => {code, stdout, stderr} | throws (a throw is a rejected exec).
export function fake(run = () => ({ code: 0, stdout: "", stderr: "" }), over = {}) {
  const store = new Map(), calls = [], opened = [];
  const A = {
    exec: async (cmd, args, opts = {}) => { calls.push({ cmd, args, opts }); return run(cmd, args, opts); },
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => "/home/u",
    readText: async (path) => { throw new Error("no file " + path); },
    folders: async () => ({ groups: [], machines: [], ready: true }),
    agents: () => [],
    agentKinds: async () => null,
    openAgent: (o) => { opened.push(o); },
    ...over,
  };
  let changed = 0; const tasks = [];
  const call = { changed: () => { changed++; }, spawn: (fn) => { tasks.push(Promise.resolve().then(() => fn(call))); } };
  return { A, store, calls, opened, call, changes: () => changed, settle: async () => { while (tasks.length) await tasks.shift(); } };
}
const ok = (v) => ({ code: 0, stdout: typeof v === "string" ? v : JSON.stringify(v), stderr: "" });
const bad = { code: 1, stdout: "", stderr: "" };
const boom = () => { throw new Error("no"); };

test("gh: parses, empty is [], failure and rejection are null", async () => {
  assert.deepEqual(await createLoader(fake(() => ok('[{"a":1}]')).A).gh([], "/r", null), [{ a: 1 }]);
  assert.deepEqual(await createLoader(fake(() => ok("")).A).gh([], "/r", null), []);
  assert.equal(await createLoader(fake(() => bad).A).gh([], "/r", null), null);
  assert.equal(await createLoader(fake(boom).A).gh([], "/r", null), null);
});

test("git: prefixes GIT, strips trailing newlines, marks a rejection failed", async () => {
  const f = fake(() => ok("abc\n\n")), L = createLoader(f.A);
  assert.deepEqual(await L.git(["status"], "/r", null), { ok: true, out: "abc" });
  assert.deepEqual(f.calls[0].args.slice(0, 3), ["--no-optional-locks", "-c", "core.fsmonitor=false"]);
  const r = await createLoader(fake(() => bad).A).git(["x"], "/r", null);
  assert.equal(r.ok, false); assert.equal(r.out, ""); assert.equal(r.failed, undefined);
  assert.deepEqual(await createLoader(fake(boom).A).git(["x"], "/r", null), { ok: false, out: "", failed: true });
});

test("cachedGh: caches, forces, keeps the last good data, maps before storing", async () => {
  let res = ok([{ n: 1 }]);
  const f = fake(() => res), L = createLoader(f.A);
  assert.deepEqual(await L.cachedGh("k", ["a"], "/r", null), [{ n: 1 }]);
  const e = f.store.get("forge.gh.k"); assert.ok("at" in e && "data" in e && "since" in e);
  assert.deepEqual(await L.cachedGh("k", ["a"], "/r", null), [{ n: 1 }]);
  assert.equal(f.calls.length, 1);
  L.force = true; res = bad;
  assert.deepEqual(await L.cachedGh("k", ["a"], "/r", null), [{ n: 1 }]);
  assert.equal(f.calls.length, 2);
  const g = fake(() => bad), M = createLoader(g.A);
  assert.equal(await M.cachedGh("z", ["a"], "/r", null), null);
  assert.equal(g.store.size, 0);
  const h = fake(() => ok([{ n: 1, big: "x" }])), N = createLoader(h.A);
  await N.cachedGh("m", ["a"], "/r", null, undefined, (xs) => xs.map((x) => ({ n: x.n })));
  assert.deepEqual(h.store.get("forge.gh.m").data, [{ n: 1 }]);
});

test("loadRepo: failures read as errors", async () => {
  assert.deepEqual(await createLoader(fake(boom).A).loadRepo("/r", null), { ok: false, error: "can't run git" });
  assert.ok((await createLoader(fake(boom).A).loadRepo("/r", "box")).error.startsWith("can't reach box"));
  const prev = { ...load.emptyData(), worktrees: [{ path: "/r" }] };
  assert.ok((await createLoader(fake(boom).A).loadRepo("/r", null, prev)).error.endsWith(" — showing the last data"));
  assert.ok((await createLoader(fake(() => bad).A).loadRepo("/r", null)).error.startsWith("git worktree list failed"));
});

test("loadRepo on a remote runs its gh calls one at a time", async () => {
  const dir = mkdtempSync(join(tmpdir(), "load-"));
  const git = (...a) => execFileSync("git", a, { cwd: dir, stdio: "pipe" });
  git("init", "-q"); writeFileSync(join(dir, "f"), "x"); git("add", "f");
  git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "one");
  const sh = execFileSync("sh", ["-c", model.REPO_SCRIPT], { cwd: dir }).toString();
  let now = 0, max = 0;
  const f = fake(async (cmd) => {
    if (cmd === "sh") return ok(sh);
    now++; max = Math.max(max, now); await Promise.resolve(); await Promise.resolve(); now--;
    return ok([]);
  });
  const d = await createLoader(f.A).loadRepo(dir, "box");
  assert.equal(d.ok, true); assert.equal(max, 1);
  assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 3);
});

const fx = JSON.parse(readFileSync(new URL("../../../engine/tests/contract/status/files.json", import.meta.url), "utf8"));
test("loadMuster: reads, stores, skips when fresh, ignores failures", async () => {
  const f = fake(() => ok("@@files 0\n" + JSON.stringify(fx) + "\n")), L = createLoader(f.A);
  await L.loadMuster("box", f.call);
  assert.deepEqual(f.calls[0].args, ["-c", model.MUSTER_SCRIPT]); assert.deepEqual(f.calls[0].opts, { on: "box", timeout: 20000 });
  assert.ok(f.store.get("forge.muster.box").at); assert.equal(f.changes(), 1);
  await L.loadMuster("box", f.call); assert.equal(f.calls.length, 1);
  await L.loadMuster("box", f.call, true); assert.equal(f.calls.length, 2);
  L.force = true; await L.loadMuster("box", f.call); assert.equal(f.calls.length, 3);
  for (const run of [() => bad, boom]) {
    const g = fake(run); await createLoader(g.A).loadMuster(null, g.call);
    assert.equal(g.changes(), 0); assert.equal(g.store.size, 0);
  }
});

test("loadAgentKinds: stores per machine, writes on change only, swallows rejection", async () => {
  let list = [{ key: "a" }];
  const f = fake(), L = createLoader({ ...f.A, agentKinds: async () => list });
  f.store.set("forge.agents", { other: [1] });
  await L.loadAgentKinds(null, f.call);
  assert.deepEqual(f.store.get("forge.agents"), { other: [1], "": [{ key: "a" }] });
  const before = f.store.get("forge.agents"); await L.loadAgentKinds(null, f.call);
  assert.equal(f.store.get("forge.agents"), before);
  list = null; await L.loadAgentKinds(null, f.call); assert.equal(f.store.get("forge.agents"), before);
  await createLoader({ ...f.A, agentKinds: async () => { throw new Error("x"); } }).loadAgentKinds("m", f.call);
  assert.equal(f.store.get("forge.agents"), before);
});

test("issuesKey follows the snapshot's name", () => {
  const f = fake(), L = createLoader(f.A);
  assert.equal(L.issuesKey(null, "/r"), "forge.issues.:/r");
  f.A.cache.set(load.repoKey(null, "/r"), { nwo: "o/r" });
  assert.equal(L.issuesKey(null, "/r"), "forge.issues.o/r");
});

test("snap: null without a snapshot; prs only when both lists exist", () => {
  const f = fake(), L = createLoader(f.A);
  assert.equal(L.snap("/r", null), null);
  f.A.cache.set(load.repoKey(null, "/r"), { worktrees: [] });
  f.A.cache.set("forge.gh.pr-open::/r", { data: [{ n: 1 }] });
  assert.deepEqual(L.snap("/r", null).data.prs, []);
  f.A.cache.set("forge.gh.pr-merged::/r", { data: [{ n: 2 }] });
  assert.deepEqual(L.snap("/r", null).data.prs, [{ n: 1 }, { n: 2 }]);
});

const src = (f) => readFileSync(new URL(f, import.meta.url), "utf8");
test("load.js holds no Herdr name", () => {
  const t = src("./load.js").replace(/\/\/.*$/gm, "");
  assert.doesNotMatch(t, /from "(herdr|gpui-kit|gpui-base|fs|fs\/promises|node:[^"]*)"/);
  assert.doesNotMatch(t, /(?<![.\w])(shared|setShared|exec|home|appHome|spaces|panes|agents|focused|knownAgents|readTextFile|writeTextFile|readFile|readdir|run|props|openOverlay|closeOverlay|setBadge)\(|\bcx\b/);
});

// learnings.md line 41: a name used but not imported throws only at render, which no check sees.
const imported = (text, from) => new Set([...text.matchAll(/import \{([^}]*)\} from "([^"]+)"/g)].filter((m) => m[2] === from).flatMap((m) => m[1].split(",").map((s) => s.trim()).filter(Boolean)));
// Export names that a file also uses as a local word (a variable, a word in a string). Checked by hand; keep it short.
const LOCAL = { "./main.js": ["linked"], "./load.js": [] };
function unimported(file, mod, from) {
  const text = src(file), have = imported(text, from), body = text.replace(/^import .*$/gm, "").replace(/\/\/.*$/gm, "");
  return Object.keys(mod).filter((n) => !have.has(n) && !LOCAL[file].includes(n) && new RegExp("(?<![.\\w$\"'`])" + n + "\\b(?![\"'`:])").test(body));
}
test("main.js keeps no copy of the loader's base", () => {
  const text = src("./main.js");
  for (const re of [/async cachedGh\(/, /async loadRepo\(/, /async loadMuster\(/, /async loadIssues\(/, /async loadAgents\(/, /^const (GIT|PR_FIELDS|GH_TTL|DAY|ISSUE_ARGS|AGENTS|MUSTER|CLAUDE|oneByOne|emptyData|repoKey) =/m]) assert.doesNotMatch(text, re);
  assert.match(text, /from "\.\/load\.js"/);
  assert.deepEqual(unimported("./main.js", load, "./load.js"), []);
  assert.deepEqual(unimported("./main.js", model, "./model.js"), []);
  for (const n of imported(text, "./load.js")) assert.ok(n in load, n);
});
test("load.js imports every model.js name it uses, and only names model.js exports", () => {
  assert.deepEqual(unimported("./load.js", model, "./model.js"), []);
  for (const n of imported(src("./load.js"), "./model.js")) assert.ok(n in model, n);
});
