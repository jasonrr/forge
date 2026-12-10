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

// --- Task 3: finding repositories and refreshing Home ---
const entry = (name) => ({ name, isDirectory: () => true });
test("localFolders: the list file, then each worktrees entry with its sub-directories", async () => {
  const dirs = { "/home/u/.herdr/worktrees": [entry("forge"), entry("other")], "/home/u/.herdr/worktrees/forge": [entry("feat-x"), entry("fix-y")], "/home/u/.herdr/worktrees/other": [] };
  const fs = { readText: async () => "# c\n~/a\n\n/b # x\n", readdir: async (p) => dirs[p] };
  const w = "/home/u/.herdr/worktrees";
  assert.deepEqual(await load.localFolders(fs, "/home/u", "/list"), [{ on: null, paths: ["/home/u/a"] }, { on: null, paths: ["/b"] },
    { on: null, paths: [w + "/forge", w + "/forge/feat-x", w + "/forge/fix-y"] }, { on: null, paths: [w + "/other"] }]);
  const no = async () => { throw new Error("x"); };
  assert.deepEqual(await load.localFolders({ readText: no, readdir: no }, "/home/u", "/list"), []);
});

const gitAt = (roots) => (cmd, args, opts) => {
  if (cmd === "git") { const r = roots[opts.cwd]; if (r === undefined) return bad; if (r === null) throw new Error("gone"); return ok(r + "/.git"); }
  if (cmd === "true") { if (opts.on === "dead") throw new Error("down"); return ok(""); }
  return bad;
};
test("discoverRepos: dedupes by root, tries a group's paths in order, sorts by folder name", async () => {
  const f = fake(gitAt({ "/z/b": "/z/b", "/y/b": "/z/b", "/a/c": "/a/c", "/q": "/q" }), {
    folders: async () => ({ groups: [{ on: null, paths: ["/z/b"] }, { on: null, paths: ["/y/b"] }, { on: null, paths: ["/nope", "/a/c", "/q"] }], machines: [], ready: true }) });
  const d = await createLoader(f.A).discoverRepos();
  assert.deepEqual(d.repos, [{ root: "/z/b", on: null }, { root: "/a/c", on: null }]);
  assert.equal(d.repos.length, 2);
  assert.ok(!f.calls.some((c) => c.opts.cwd === "/q"));
  assert.equal(d.ready, true);
});
test("discoverRepos: a machine is unreachable only when git and 'true' both reject", async () => {
  const mk = (on) => fake(gitAt({ "/r": null }), { folders: async () => ({ groups: [{ on, paths: ["/r"] }], machines: [on], ready: true }) });
  assert.deepEqual([...(await createLoader(mk("dead").A).discoverRepos()).unreachable], ["dead"]);
  assert.deepEqual([...(await createLoader(mk("box").A).discoverRepos()).unreachable], []);
});

// One local repo that really is a git repo; run answers git, sh and gh like the real programs.
function repoFixture(over = {}) {
  const dir = mkdtempSync(join(tmpdir(), "load-"));
  const git = (...a) => execFileSync("git", a, { cwd: dir, stdio: "pipe" });
  git("init", "-q"); writeFileSync(join(dir, "f"), "x"); git("add", "f");
  git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "one");
  const sh = execFileSync("sh", ["-c", model.REPO_SCRIPT], { cwd: dir }).toString();
  const st = { sh: true, search: true, issues: true };
  const run = (cmd, args, opts) => {
    if (cmd === "git") return ok(dir + "/.git");
    if (cmd === "sh") { if (args[1] !== model.REPO_SCRIPT) return bad; if (!st.sh) throw new Error("no"); return ok(sh); }
    if (cmd === "gh") { if (args[0] === "search" && !st.search) return bad; if (args[0] === "issue" && !st.issues) return bad; return ok(args[0] === "repo" ? { url: "u", nameWithOwner: "o/r" } : args[0] === "api" ? "" : []); }
    return bad;
  };
  const f = fake(run, { folders: async () => ({ groups: [{ on: null, paths: [dir] }], machines: [], ready: true }), ...over });
  return { dir, st, f, L: createLoader(f.A), here: () => null };
}

test("refreshHome keeps the last data when git cannot run", async () => {
  const { f, L, st, here, dir } = repoFixture();
  await L.refreshHome(f.call, here);
  assert.equal(L.repos.length, 1); assert.equal(L.repos[0].root, dir);
  const before = L.repos[0].data.worktrees; assert.ok(before.length > 0);
  st.sh = false; L.force = true;
  await L.refreshHome(f.call, here);
  assert.deepEqual(L.repos[0].data.worktrees, before);
  assert.ok(L.repos[0].error.startsWith("can't run git"));
});
test("refreshHome keeps remote repos that are unreachable or whose machine closed; a local one only while the layout loads", async () => {
  const seed = (L, on) => { L.repos = [{ root: "/r", on, data: load.emptyData() }, { root: "/l", on: null, data: load.emptyData() }]; };
  const go = async (on, folders) => { const f = fake(gitAt({ "/x": null }), { folders: async () => folders }), L = createLoader(f.A); seed(L, on); await L.refreshHome(f.call, () => null); return L.repos; };
  const down = await go("dead", { groups: [{ on: "dead", paths: ["/x"] }], machines: ["dead"], ready: false });
  assert.equal(down.find((r) => r.root === "/r").error, "can't reach dead — showing the last data");
  assert.ok(down.some((r) => r.root === "/l")); // ready false: kept
  const closed = await go("box", { groups: [], machines: [], ready: true });
  assert.equal(closed.find((r) => r.root === "/r").error, "can't reach box — showing the last data");
  assert.ok(!closed.some((r) => r.root === "/l")); // ready: dropped
});
test("refreshHome: a failing gh search says so and keeps the previous found", async () => {
  const { f, L, st, here } = repoFixture();
  const row = { repository: { nameWithOwner: "o/r" }, number: 1, title: "t", url: "u", labels: [], createdAt: "2026-01-01T00:00:00Z" };
  L.found = { assigned: [row], paused: [], merged: [] };
  st.search = false;
  await L.refreshHome(f.call, here);
  assert.equal(L.homeErr, "gh search unavailable — Up next/Done may be stale");
  assert.deepEqual(L.found, { assigned: [row], paused: [], merged: [] });
});
test("refreshHome: one at a time, the force flag is cleared, the flag drops when discovery throws", async () => {
  let release; const gate = new Promise((r) => { release = r; });
  let asked = 0;
  const f = fake(undefined, { folders: async () => { asked++; await gate; return { groups: [], machines: [], ready: true }; } });
  const L = createLoader(f.A); L.force = true;
  const p1 = L.refreshHome(f.call, () => null);
  assert.equal(await L.refreshHome(f.call, () => null), null); assert.equal(asked, 1);
  release(); await p1; assert.equal(L.force, false); assert.equal(L.refreshing, false);
  const g = fake(undefined, { folders: async () => { throw new Error("x"); } }), M = createLoader(g.A);
  await assert.rejects(M.refreshHome(g.call, () => null)); assert.equal(M.refreshing, false);
});
test("refreshHome returns its result and saves Home; a new loader seeds from it", async () => {
  const { f, L, here, dir } = repoFixture();
  const r = await L.refreshHome(f.call, here);
  assert.equal(r.repos.length, 1); assert.ok(r.unreachable instanceof Set); assert.equal(r.ready, true);
  const h = f.store.get("forge.home");
  assert.deepEqual(h.repos, [{ root: dir, on: null, error: null }]); assert.ok("found" in h && "meBy" in h);
  const N = createLoader(f.A); N.seedHome();
  assert.equal(N.loaded, true); assert.deepEqual(N.repos.map((x) => x.root), [dir]);
});
test("homeIssues: nothing without a repo, one gh call per GH_TTL, an error line on failure", async () => {
  const f = fake(() => ok([])), L = createLoader(f.A), here = () => ({ root: "/r", on: null });
  L.homeIssues(f.call, () => null); await f.settle(); assert.equal(f.calls.length, 0);
  L.homeIssues(f.call, here); await f.settle(); assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 1);
  L.homeIssues(f.call, here); await f.settle(); assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 1);
  const g = fake(() => bad), M = createLoader(g.A);
  M.homeIssues(g.call, here); await g.settle();
  assert.equal(M.hereErr, "gh unavailable — the backlog may be stale");
});
test("homeLanes: rows carry the item and no act; the backlog sits after planned; an error keeps empty lanes", () => {
  const f = fake(), L = createLoader(f.A);
  const row = { repository: { nameWithOwner: "o/r" }, number: 1, title: "t", url: "u", labels: [], createdAt: "2026-01-01T00:00:00Z" };
  L.found = { assigned: [row], paused: [], merged: [{ repository: { nameWithOwner: "o/r" }, number: 2, title: "m", url: "v", closedAt: new Date().toISOString() }] };
  let v = L.homeLanes(null);
  assert.ok(!v.lanes.some((l) => l.key === "done"));
  const planned = v.lanes.find((l) => l.key === "planned");
  assert.ok(planned && planned.rows.length === 1); assert.ok("item" in planned.rows[0]); assert.ok(!("act" in planned.rows[0]));
  const here = { root: "/r", on: null };
  const issues = Array.from({ length: 10 }, (_, i) => ({ number: 100 + i, title: "i" + i, url: "u", labels: [], author: "a", createdAt: "2026-01-01T00:00:00Z" }));
  f.A.cache.set(L.issuesKey(here.on, here.root), { at: Date.now(), data: issues });
  v = L.homeLanes(here);
  const keys = v.lanes.map((l) => l.key), b = v.lanes.find((l) => l.key === "backlog");
  assert.equal(keys.indexOf("backlog"), keys.indexOf("planned") + 1);
  assert.equal(b.count, 10); assert.equal(b.rows.length, 8);
  assert.ok(!v.lanes.some((l) => l.key === "flight")); // empty lane hidden
  L.homeErr = "boom"; v = L.homeLanes(here);
  assert.deepEqual(v.errs, ["boom"]); assert.ok(v.lanes.some((l) => l.key === "flight"));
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
// The names of `names` that `body` uses as a bare word. A member access (a.name) and a quoted word do not count; a spread (...name) counts (#343).
const missing = (body, names) => names.filter((n) => new RegExp("(?<![\\w$\"'`])(?<!(?<!\\.\\.)\\.)" + n + "\\b(?![\"'`:])").test(body));
function unimported(file, mod, from) {
  const text = src(file), have = imported(text, from), body = text.replace(/^import .*$/gm, "").replace(/\/\/.*$/gm, "");
  return missing(body, Object.keys(mod).filter((n) => !have.has(n) && !LOCAL[file].includes(n)));
}
test("the import guard sees a name after a spread, and still skips a member access", () => {
  assert.deepEqual(missing("x = [...backlogRow(i)]", ["backlogRow"]), ["backlogRow"]);
  assert.deepEqual(missing("backlogRow(i)", ["backlogRow"]), ["backlogRow"]);
  assert.deepEqual(missing("a.backlogRow(i)", ["backlogRow"]), []);
  assert.deepEqual(missing('say("linked")', ["linked"]), []);
  assert.deepEqual(missing("{ run: 1 }", ["run"]), []);
});
test("main.js keeps no copy of the loader's base", () => {
  const text = src("./main.js");
  for (const re of [/async cachedGh\(/, /async loadRepo\(/, /async loadMuster\(/, /async loadIssues\(/, /async loadAgents\(/, /^const (GIT|PR_FIELDS|GH_TTL|DAY|ISSUE_ARGS|AGENTS|MUSTER|CLAUDE|oneByOne|emptyData|repoKey) =/m]) assert.doesNotMatch(text, re);
  for (const re of [/async discoverRepos\(/, /saveHome\(\) \{/, /seedHome\(\) \{/, /homeModel\(\) \{/, /homeIssues\(cx\) \{/]) assert.doesNotMatch(text, re);
  for (const re of [/async hasBranch\(/, /async onOrigin\(/, /async homeOn\(/, /async startRun\(/, /"worktree", "add"/, /This branch is merged/]) assert.doesNotMatch(text, re);
  for (const re of [/this\.core\.refreshHome\(/, /this\.core\.homeLanes\(/, /this\.core\.prepareStart\(/, /this\.core\.draftRun\(/, /this\.core\.devLoop\(/, /nextStep\(/, /draftStep\(/, /designStep\(/]) assert.match(text, re);
  assert.match(text, /from "\.\/load\.js"/);
  assert.deepEqual(unimported("./main.js", load, "./load.js"), []);
  assert.deepEqual(unimported("./main.js", model, "./model.js"), []);
  for (const n of imported(text, "./load.js")) assert.ok(n in load, n);
});
test("load.js imports every model.js name it uses, and only names model.js exports", () => {
  assert.deepEqual(unimported("./load.js", model, "./model.js"), []);
  for (const n of imported(src("./load.js"), "./model.js")) assert.ok(n in model, n);
});

const SS = (f) => f.calls.filter((c) => c.cmd === "git").map((c) => c.args.slice(3).join(" "));
test("onOrigin: 0 true, 2 false, other throws", async () => {
  const mk = (code) => createLoader(fake(() => ({ code, stdout: "", stderr: "x" })).A);
  assert.equal(await mk(0).onOrigin("/r", null, "b"), true);
  assert.equal(await mk(2).onOrigin("/r", null, "b"), false);
  await assert.rejects(mk(128).onOrigin("/r", null, "b"), (e) => e.message.startsWith("can't check origin for b"));
});
test("devLoop: reads through cat then bash; a failed cat runs no bash", async () => {
  const text = "mode: auto\nbuild-with: sandboxed\n";
  const f = fake((cmd) => (cmd === "cat" ? ok("echo") : ok(text)));
  assert.deepEqual(await createLoader(f.A).devLoop("/r", null, "/s.sh"), { buildWith: model.buildWith(text), fileMode: model.modeOf(text) });
  const g = fake((cmd) => (cmd === "cat" ? bad : ok(text)));
  assert.equal(await createLoader(g.A).devLoop("/r", null, "/s.sh"), null);
  assert.ok(!g.calls.some((c) => c.cmd === "bash"));
});
test("openAgent: Claude when no kinds, string task as is, a rejected check still opens", async () => {
  let f = fake(); await createLoader(f.A).openAgent("/p", { skill: "start", args: "#7" });
  assert.deepEqual(f.opened[0].argv, model.launchArgv(load.CLAUDE));
  assert.equal(f.opened[0].task, model.taskFor("claude", "start", "#7")); assert.equal(f.opened[0].folder, "/p");
  f = fake(); await createLoader(f.A).openAgent("/p", "do it"); assert.equal(f.opened[0].task, "do it");
  f = fake(undefined, { agentKinds: async () => { throw new Error("x"); } }); await createLoader(f.A).openAgent("/p", "t");
  assert.deepEqual(f.opened[0].argv, model.launchArgv(load.CLAUDE));
});
const issue5 = { number: 5, title: "Add ring", labels: [], body: "" }, claude = { key: "claude" };
const ps = (L, o = {}) => L.prepareStart({ root: "/r", on: null, base: "origin/main", repoName: "forge", issue: issue5, title: "Add ring", brief: "", alsoIssue: false, mode: "ask", agent: claude, way: "full-access", say: () => {}, ...o });
test("prepareStart Sandboxed: no command; a paused issue is refused", async () => {
  const f = fake(), L = createLoader(f.A), r = await ps(L, { way: "sandboxed" });
  assert.equal(f.calls.length, 0); assert.equal(r.path, "/r");
  assert.equal(r.task.args, model.startArgs({ issue: issue5, title: "Add ring", brief: "", mode: "ask", agent: "claude" }));
  const paused = { number: 6, title: "Paused: x", labels: [], body: "Branch: `feat/x`" }; assert.notEqual(model.pausedBranch(paused), null);
  assert.deepEqual(await ps(L, { way: "sandboxed", issue: paused }), { ok: false, message: "This issue was paused with work on its branch. Choose Full access to resume it." });
});
test("prepareStart Full access: free branch", async () => {
  const f = fake((cmd, args) => (args.includes("show-ref") ? bad : ok(""))), L = createLoader(f.A), b = model.branchFor(issue5, "Add ring");
  const r = await ps(L), path = "/home/u/.herdr/worktrees/forge/" + b.replace(/\//g, "-");
  assert.deepEqual(SS(f), ["fetch -q origin main", `show-ref --verify --quiet refs/heads/${b}`, `show-ref --verify --quiet refs/heads/${b}`, `worktree add --no-track -b ${b} ${path} origin/main`]);
  assert.equal(r.ok, true); assert.equal(r.path, path);
});
test("prepareStart Full access: taken branches", async () => {
  const b = model.branchFor(issue5, "Add ring");
  const f = fake((cmd, args) => (args.includes("show-ref") ? (args.at(-1) === `refs/heads/${b}-3` ? bad : ok("")) : args.includes("ls-remote") ? { code: 2, stdout: "", stderr: "" } : ok(""))), L = createLoader(f.A);
  const r = await ps(L); assert.ok(r.path.endsWith(b.replace(/\//g, "-") + "-3"));
  assert.ok(SS(f).at(-1).startsWith(`worktree add --no-track -b ${b}-3 `));
  await assert.rejects(ps(createLoader(fake((cmd, args) => (args.includes("show-ref") ? ok("") : { code: 2, stdout: "", stderr: "" })).A)), (e) => e.message.endsWith("pick another title."));
});
test("prepareStart: a failed worktree add is a message", async () => {
  const L = createLoader(fake((cmd, args) => (args.includes("show-ref") ? bad : args.includes("worktree") ? { code: 1, stdout: "", stderr: "fatal: x\n" } : ok(""))).A);
  assert.deepEqual(await ps(L), { ok: false, message: "fatal: x" });
});
const fxs = JSON.parse(readFileSync(new URL("../../../engine/tests/contract/status/files.json", import.meta.url), "utf8"));
const dr = (L, o = {}) => L.draftRun({ root: "/r", on: null, draft: { slug: "ring", design: "docs/decisions/ring.md", plan: null }, agent: claude, mode: "ask", say: () => {}, call: { changed() {} }, ...o });
test("draftRun", async () => {
  const mk = (run, over, engine = true) => { const f = fake(run, over); if (engine) f.store.set("forge.muster.", { ...model.musterEntry("@@files 0\n" + JSON.stringify(fxs) + "\n"), at: Date.now() }); return f; };
  const launchCalls = (f) => f.calls.filter((c) => c.cmd === "muster");
  const free = (extra) => (cmd, args) => (args.includes("show-ref") ? bad : args.includes("ls-remote") ? { code: 2, stdout: "", stderr: "" } : cmd === "muster" ? extra : ok(""));
  let f = mk((cmd, args) => (args.includes("show-ref") ? ok("") : ok("")));
  assert.ok(createLoader(f.A).musterOf(null).starts);
  assert.match((await dr(createLoader(f.A))).message, /^The branch .* already exists/); assert.equal(launchCalls(f).length, 0);
  f = mk(free(ok("")), undefined, false);
  assert.match((await dr(createLoader(f.A))).message, /^Nothing on this machine/);
  f = mk(free({ code: 1, stdout: "", stderr: "muster launch: no" }));
  assert.equal((await dr(createLoader(f.A))).message, "no");
  f = mk(free(ok('{"worktree": "/w"}')));
  const before = () => f.calls.filter((c) => c.cmd === "sh" && c.args[1] === model.MUSTER_SCRIPT).length;
  const r = await dr(createLoader(f.A)); assert.equal(r.worktree, "/w"); assert.equal(r.started, true); assert.equal(before(), 1);
  f = mk(free(ok("not json")));
  const r2 = await dr(createLoader(f.A)); assert.equal(r2.started, true); assert.match(r2.message, /could not be read/);
  f = mk(free(ok("")));
  await assert.rejects(dr(createLoader(f.A), { draft: { slug: "ring", design: "d", plan: "docs/plans/ring.md" } }));
});

test("the agent files and the glossary say how Home is built", () => {
  const rd = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
  const mod = rd("./AGENTS.md");
  assert.match(mod, /load\.js/);
  assert.match(mod, /herdrAdapter/);
  assert.match(rd("../../../AGENTS.md"), /need not be looking at/);
  assert.match(rd("../../../GLOSSARY.md"), /^\*\*Adapter\*\*:$/m);
});

test("openAgent gives back the adapter's result, and its failure", async () => {
  const agent = { key: "claude", name: "Claude Code", run: ["claude"], installed: true };
  const good = fake(undefined, { openAgent: async (o) => ({ opened: o.folder }) });
  assert.deepEqual(await createLoader(good.A).openAgent("/w", "hello", { agent }), { opened: "/w" });
  const bad = fake(undefined, { openAgent: async () => { throw new Error("no window"); } });
  await assert.rejects(createLoader(bad.A).openAgent("/w", "hello", { agent }), /no window/);
});

test("runMerged: asks GitHub for each run's own PR by URL, returns the merged ones as search rows, keeps a merged answer", async () => {
  const urls = ["https://github.com/o/r/pull/7", "https://github.com/o/r/pull/8"];
  const f = fake((cmd, args) => cmd === "gh" && args[0] === "pr" && args[1] === "view"
    ? ok(args[2].endsWith("/7") ? { id: "PR_7", url: args[2], number: 7, title: "Bug", state: "MERGED", mergedAt: "2026-12-07T18:13:19Z", headRefName: "muster/0" } : { url: args[2], number: 8, title: "Open", state: "OPEN", mergedAt: null })
    : bad);
  const L = createLoader(f.A);
  L.repos = [{ root: "/r", on: null }];
  L.musterOf = () => ({ runs: urls.map((pr, i) => ({ branch: "muster/" + i, pr, card: "t_" + i })).concat([{ branch: "x", pr: null, card: "t_x" }]), requests: [] });
  assert.deepEqual(await L.runMerged(), { rows: [{ repository: { name: "r", nameWithOwner: "o/r" }, id: "PR_7", card: "t_0", number: 7, title: "Bug", url: urls[0], closedAt: "2026-12-07T18:13:19Z", headRefName: "muster/0", run: true }], missing: 0 });
  assert.equal(f.calls.length, 2);
  const at = f.store.get("forge.gh.run-pr:t_0").at;
  f.store.set("forge.gh.run-pr:t_0", { ...f.store.get("forge.gh.run-pr:t_0"), at: at - 2 * load.GH_TTL });
  f.store.set("forge.gh.run-pr:t_1", { ...f.store.get("forge.gh.run-pr:t_1"), at: at - 2 * load.GH_TTL });
  await L.runMerged();
  assert.deepEqual(f.calls.slice(2).map((c) => c.args[2]), [urls[1]]); // the merged one is not asked again; the open one is
});

test("runMerged: a closed PR is asked again (it can reopen), an unread one is counted missing; a worktree on a merged run's branch is Done, once", async () => {
  let state = "CLOSED";
  const f = fake((cmd, args) => (args[2].endsWith("/9") ? bad : ok({ url: args[2], number: 7, title: "Bug", state, mergedAt: state === "MERGED" ? "2026-12-07T18:13:19Z" : null, headRefName: "muster/696" })));
  const L = createLoader(f.A);
  L.repos = [{ root: "/r", on: null, data: { ...load.emptyData(), nwo: "o/r", worktrees: [{ path: "/r", branch: "main", main: true }, { path: "/h/muster-696", branch: "muster/696", main: false }] } }];
  const run = { backend: "files", card: "t_1", repo: "o/r", clone: "/r", branch: "muster/696", state: "ended", text: "", pr: "https://github.com/o/r/pull/7", at: 1, tasks: null, blocked: null, release: null };
  L.musterOf = (m) => (m ? null : { runs: [run, { ...run, card: "t_2", branch: "b", pr: "https://github.com/o/r/pull/9" }], requests: [] });
  assert.deepEqual(await L.runMerged(), { rows: [], missing: 1 });
  const k = "forge.gh.run-pr:t_1";
  f.store.set(k, { ...f.store.get(k), at: f.store.get(k).at - 2 * load.GH_TTL });
  state = "MERGED";
  const { rows } = await L.runMerged();
  assert.equal(rows.length, 1);
  L.found = { assigned: [], paused: [], merged: rows };
  const g = L.homeModel(), lane = (key) => g.find((x) => x.key === key).items;
  assert.deepEqual(lane("flight").map((t) => t.branch), ["b"]); // the run whose PR gh could not read stays where it was
  assert.deepEqual(lane("done").map((t) => [t.path, t.pr.url]), [["/h/muster-696", run.pr]]);
});

test("prsWithRuns: the newest run's merged PR replaces an open copy; a newer run on the same branch name hides the old PR", async () => {
  const f = fake(), L = createLoader(f.A), url = "https://github.com/o/r/pull/7";
  f.store.set("forge.gh.run-pr:t_1", { at: Date.now(), data: { url, number: 7, title: "Bug", state: "MERGED", mergedAt: "2026-12-07T18:13:19Z", headRefName: "muster/696" } });
  const old = { branch: "muster/696", pr: url, at: 1, repo: "o/r", card: "t_1" }, data = { nwo: "o/r", prs: [{ url, number: 7, state: "OPEN", headRefName: "muster/696" }] };
  L.musterOf = () => ({ runs: [old], requests: [] });
  assert.deepEqual(L.prsWithRuns(null, data).map((p) => [p.url, p.state]), [[url, "MERGED"]]);
  L.musterOf = () => ({ runs: [old, { branch: "muster/696", pr: null, at: 2, repo: "o/r" }], requests: [] });
  assert.deepEqual(L.prsWithRuns(null, data), data.prs);
  assert.deepEqual(L.prsWithRuns(null, { ...data, nwo: "o/other" }), data.prs);
  L.musterOf = () => ({ runs: [{ ...old, repo: "o/old-name", clone: "/r" }], requests: [] }); // a renamed repository: origin still has the old name
  assert.equal(L.prsWithRuns(null, data, "/r")[0].state, "MERGED");
  L.musterOf = () => ({ runs: [old, { branch: "muster/696", pr: null, at: 2, repo: "o/other" }], requests: [] }); // the same branch name in another repository
  const full = { ...data.prs[0], body: "Closes #12", author: { login: "bot" } };
  assert.deepEqual(L.prsWithRuns(null, { ...data, prs: [full] }), [{ title: "Bug", ...full, isDraft: false, state: "MERGED", mergedAt: "2026-12-07T18:13:19Z" }]);
});

test("prsWithRuns: a renamed repository's merged PR (new url, same id) is returned once, merged", () => {
  const f = fake(), L = createLoader(f.A), oldUrl = "https://github.com/old/x/pull/5", url = "https://github.com/new/x/pull/5";
  f.store.set("forge.gh.run-pr:t_5", { at: Date.now(), data: { id: "PR_5", url, number: 5, title: "Bug", state: "MERGED", mergedAt: "2026-12-07T18:13:19Z", headRefName: "muster/5" } });
  L.musterOf = () => ({ runs: [{ branch: "muster/5", pr: oldUrl, at: 1, repo: "new/x", card: "t_5" }], requests: [] });
  const got = L.prsWithRuns(null, { nwo: "new/x", prs: [{ id: "PR_5", url, number: 5, state: "OPEN", headRefName: "muster/5" }] });
  assert.deepEqual(got.map((p) => [p.url, p.state]), [[url, "MERGED"]]);
});
