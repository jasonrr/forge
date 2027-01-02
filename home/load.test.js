import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as load from "./load.js";
import * as model from "./model.js";
const { createLoader, emptyData } = load;

// A fake adapter. run: (cmd, args, opts) => {code, stdout, stderr} | throws (a throw is a rejected exec).
export function fake(run = () => ({ code: 0, stdout: "", stderr: "" }), over = {}) {
  const store = new Map(), calls = [], opened = [];
  const A = {
    exec: async (cmd, args, opts = {}) => { calls.push({ cmd, args, opts }); return run(cmd, args, opts); },
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => "/home/u",
    directoryId: async (path) => path,
    readText: async (path) => { throw new Error("no file " + path); },
    folders: async () => ({ groups: [], machines: [], ready: true }),
    agents: () => [],
    missed: () => [],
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

// A repository with the main checkout and one linked worktree on feat/x; gh answers what `gh` gives for (args).
const SH = "@@base main\n@@worktrees\nworktree /r\nHEAD a\nbranch refs/heads/main\n\nworktree /r/w\nHEAD b\nbranch refs/heads/feat/x\n@@status\n";
const ID = { url: "https://ghe.example.test/o/r", nameWithOwner: "o/r" };
const repoOf = (gh, sh = () => SH) => fake((cmd, args) => cmd === "sh" ? ok(sh()) : args[0] === "repo" ? ok(ID) : gh(args));
test("loadRepo reads the open pull requests of the tracks' branches only, in one call, with checks and review (#873)", async () => {
  const node = { id: "P1", number: 7, title: "t", body: "closes #3", url: "u", isDraft: false, state: "OPEN", headRefName: "feat/x", mergedAt: null, updatedAt: "2026-12-01T00:00:00Z", author: { login: "me" }, reviewDecision: "APPROVED",
    commits: { nodes: [{ commit: { statusCheckRollup: { contexts: { nodes: [{ __typename: "CheckRun", status: "COMPLETED", conclusion: "SUCCESS" }, { __typename: "StatusContext", state: "FAILURE" }] } } } }] } };
  const f = repoOf((args) => ok(args[0] === "api" ? { data: { repository: { b0: { nodes: [node] } } } } : []));
  const r = await createLoader(f.A).loadRepo("/r", null);
  const gh = f.calls.filter((c) => c.cmd === "gh").map((c) => c.args);
  assert.ok(!gh.some((a) => a.includes("open")), "no list of every open pull request");
  const api = gh.filter((a) => a[0] === "api"); assert.equal(api.length, 1);
  assert.equal(api[0][api[0].indexOf("b0=feat/x") - 1], "-f"); // raw: a branch is never typed or read as a file
  assert.deepEqual(api[0].slice(0, 8), ["api", "graphql", "--hostname", "ghe.example.test", "-f", "owner=o", "-f", "name=r"]); // the repository's own host: gh api alone asks github.com
  assert.match(api[0].at(-1), /^query=.*headRefName:\$b0,states:OPEN.*reviewDecision.*statusCheckRollup/s); assert.doesNotMatch(api[0].at(-1), /feat\/x/);
  assert.equal(gh.filter((a) => a[1] === "list").length, 1); // the person's own merged ones, as before
  assert.deepEqual(r.prs.map((p) => [p.number, p.headRefName, p.reviewDecision, p.checks, p.commits]), [[7, "feat/x", "APPROVED", { passed: 1, failed: 1, running: 0 }, undefined]]);
  assert.equal(r.prErr, null);
});
test("loadRepo: a failed pull request read says GitHub's reason, and a new branch is asked for at once (#873)", async () => {
  const f = repoOf(() => ({ code: 1, stdout: "", stderr: "HTTP 502: 502 Bad Gateway (https://api.github.com/graphql)" }));
  assert.equal((await createLoader(f.A).loadRepo("/r", null)).prErr, "GitHub did not answer (502) — PRs may be stale");
  assert.equal((await createLoader(repoOf(() => bad).A).loadRepo("/r", null)).prErr, "gh unavailable — PRs may be stale");
  assert.equal(model.ghWhy("HTTP 404: Not Found"), "GitHub refused the read (404)"); assert.equal(model.ghWhy("GraphQL: API rate limit exceeded"), "GitHub's rate limit is reached");
  let sh = SH, down = false; const g = repoOf((args) => down ? bad : ok(args[0] === "api" ? { data: { repository: {} } } : []), () => sh), L = createLoader(g.A), asked = () => g.calls.filter((c) => c.args[0] === "api").length;
  await L.loadRepo("/r", null); await L.loadRepo("/r", null); assert.equal(asked(), 1); // kept while the branches are the same
  sh = SH.replace("feat/x", "feat/y"); await L.loadRepo("/r", null); assert.equal(asked(), 2);
  sh = SH; down = true; const r = await L.loadRepo("/r", null); // the kept list is of feat/y: a failed read for feat/x must not pass it off as read
  assert.equal(r.prs, null); assert.equal(r.prErr, "gh unavailable — PRs may be stale");
});
test("loadRepo: with no track no open read is made, and the snapshot still has the merged pull requests (#873)", async () => {
  const f = repoOf((args) => ok(args[1] === "list" ? [{ number: 2, state: "MERGED", headRefName: "feat/old" }] : []), () => SH.split("\n\n")[0] + "\n@@status\n"), L = createLoader(f.A);
  const r = await L.loadRepo("/r", null); L.saveRepo("/r", null, r, r.base);
  assert.ok(!f.calls.some((c) => c.args[0] === "api")); assert.equal(r.prs.length, 1); assert.equal(L.snap("/r", null).data.prs.length, 1);
});
test("openPrsOf: this repository's branch and the person's fork come before a stranger's fork with the same head name", () => {
  const n = (number, cross, owner) => ({ number, headRefName: "patch-1", isCrossRepository: cross, headRepositoryOwner: { login: owner } });
  const got = model.openPrsOf({ data: { repository: { b0: { nodes: [n(9, true, "stranger"), n(8, true, "me"), n(7, false, "o")] } } } }, "me");
  assert.deepEqual(got.map((p) => p.number), [8, 7, 9]); assert.ok(!("isCrossRepository" in got[0]) && !("headRepositoryOwner" in got[0]));
});

test("loadRepo on a remote runs its gh calls one at a time", async () => {
  const dir = mkdtempSync(join(tmpdir(), "load-"));
  const git = (...a) => execFileSync("git", a, { cwd: dir, stdio: "pipe" });
  git("init", "-q"); writeFileSync(join(dir, "f"), "x"); git("add", "f");
  git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "one");
  git("worktree", "add", "-q", "-b", "feat/x", join(dir, "w")); // a track: its open pull request is the third gh call
  const sh = execFileSync("sh", ["-c", model.REPO_SCRIPT], { cwd: dir }).toString();
  let now = 0, max = 0;
  const f = fake(async (cmd, a) => {
    if (cmd === "sh") return ok(sh);
    if (a[0] === "repo") return ok({ url: "https://github.com/o/r", nameWithOwner: "o/r" });
    now++; max = Math.max(max, now); await Promise.resolve(); await Promise.resolve(); now--;
    return ok([]);
  });
  const d = await createLoader(f.A).loadRepo(dir, "box");
  assert.equal(d.ok, true); assert.equal(max, 1);
  assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 3);
});

const fx = JSON.parse(readFileSync(new URL("../engine/tests/contract/status/files.json", import.meta.url), "utf8"));
test("loadMuster: reads, stores, skips when fresh; a read with no answer changes no run and is recorded", async () => {
  const f = fake(() => ok("@@files 0\n" + JSON.stringify(fx) + "\n")), L = createLoader(f.A);
  await L.loadMuster("box", f.call);
  assert.deepEqual(f.calls[0].args, ["-c", model.MUSTER_SCRIPT]); assert.deepEqual(f.calls[0].opts, { on: "box", timeout: 20000 });
  assert.ok(f.store.get("forge.muster.box").at); assert.equal(f.changes(), 1);
  await L.loadMuster("box", f.call); assert.equal(f.calls.length, 1);
  await L.loadMuster("box", f.call, true); assert.equal(f.calls.length, 2);
  L.force = true; await L.loadMuster("box", f.call); assert.equal(f.calls.length, 3);
  for (const run of [() => bad, boom]) {
    const g = fake(run), G = createLoader(g.A);
    assert.equal(await G.loadMuster(null, g.call), false); // false: the status could not be read
    assert.equal(g.changes(), 1); assert.equal(model.musterView(g.store.get("forge.muster.")), null); // #867: no runs known, and the entry says why
    assert.deepEqual(model.musterErrors(g.store.get("forge.muster.")), [`run start: ${model.NO_ANSWER}`]);
    assert.equal(await G.loadMuster(null, g.call), false); assert.equal(g.calls.length, 2); assert.equal(g.changes(), 1); // asked again at once; the same failure draws nothing new
  }
  const h = fake(() => ok("@@files 0\n" + JSON.stringify(fx) + "\n")), H = createLoader(h.A);
  await H.loadMuster(null, h.call); const runs = model.musterView(h.store.get("forge.muster.")).runs.length;
  h.A.exec = async () => bad; assert.equal(await H.loadMuster(null, h.call, true), false);
  assert.equal(model.musterView(h.store.get("forge.muster.")).runs.length, runs); assert.equal(model.musterErrors(h.store.get("forge.muster.")).length, 1); // the old runs stay, marked
  h.A.exec = async () => ok("@@files 0\n" + JSON.stringify(fx) + "\n"); assert.equal(await H.loadMuster(null, h.call), true); // not held back by the fresh-read rule
  assert.deepEqual(model.musterErrors(h.store.get("forge.muster.")), []);
  const lone = fake(() => bad), LL = createLoader(lone.A); await LL.loadMuster(null, lone.call);
  assert.deepEqual(LL.homeLanes(null).musterErrs, [`run start: ${model.NO_ANSWER}`]); // with no repository known yet, this machine's failed read is still said
  assert.equal(await L.loadMuster("box", f.call, true), true);
  assert.equal(await createLoader(fake(() => ok("")).A).loadMuster(null, f.call), true); // no engine on this machine is an answer
});

test("loadMuster: two reads that overlap leave what the same two reads leave one after the other, whichever ends first (#869)", async () => {
  const said = (title) => ok("@@files 0\n" + JSON.stringify({ ...fx, runs: [{ ...fx.runs[0], title }] }) + "\n"), KINDS = { good: said, none: () => ok(""), error: () => ok("@@files 1\nmuster: boom\n"), bad: () => bad };
  // Starts read "older" and then read "newer", and ends them in the order given; overlap false: the older one ends before the newer one starts.
  const after = async (older, newer, { stored, first = 0, overlap = true }) => {
    const f = fake(() => said("stored")), L = createLoader(f.A), ends = [], results = [KINDS[older]("older"), KINDS[newer]("newer")];
    if (stored) await L.loadMuster(null, f.call);
    f.A.exec = () => new Promise((done) => ends.push(done));
    const reads = [L.loadMuster(null, f.call, true)];
    if (!overlap) { ends[0](results[0]); await reads[0]; }
    reads.push(L.loadMuster(null, f.call, true));
    if (overlap) { ends[first](results[first]); await reads[first]; }
    const between = f.store.get("forge.muster.");
    ends[1 - first](results[1 - first]);
    const gave = await Promise.all(reads), entry = f.store.get("forge.muster.");
    return { gave, between: model.musterView(between)?.runs[0]?.title ?? null, left: { runs: model.musterView(entry)?.runs.map((r) => r.title) ?? null, errors: model.musterErrors(entry), fresh: !!entry?.at } };
  };
  for (const stored of [false, true]) for (const older of Object.keys(KINDS)) for (const newer of Object.keys(KINDS)) {
    const want = await after(older, newer, { stored, overlap: false });
    for (const first of [0, 1]) {
      const got = await after(older, newer, { stored, first }), name = `${stored ? "a stored entry" : "no entry"}, older ${older}, newer ${newer}, ${first ? "newer" : "older"} ends first`;
      assert.deepEqual(got.left, want.left, name);
      assert.deepEqual(got.gave, [older !== "bad", newer !== "bad"], name); // each read says whether it had an answer itself
    }
  }
  assert.equal((await after("good", "bad", { stored: false, first: 0 })).between, "older"); // a newer read that still waits holds back no older answer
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
  const fs = { readText: async () => "# c\n~/a\n\n/b # x\n", readdir: async (p) => dirs[p] ?? [] };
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
test("localFolders: forge's folder first, then Herdr's, each repository a group", async () => {
  const f = "/home/u/.forge/worktrees", h = "/home/u/.herdr/worktrees";
  const dirs = { [f]: [entry("forge")], [f + "/forge"]: [entry("feat-new")], [h]: [entry("forge")], [h + "/forge"]: [entry("feat-old")] };
  const fs = { readText: async () => "", readdir: async (p) => { if (!dirs[p]) throw new Error("no such folder"); return dirs[p]; } };
  assert.deepEqual(await load.localFolders(fs, "/home/u", "/list"), [{ on: null, paths: [f + "/forge", f + "/forge/feat-new"] }, { on: null, paths: [h + "/forge", h + "/forge/feat-old"] }]);
  delete dirs[f];
  assert.deepEqual(await load.localFolders(fs, "/home/u", "/list"), [{ on: null, paths: [h + "/forge", h + "/forge/feat-old"] }]);
});

test("discoverRepos: dedupes by root, tries a group's paths in order, sorts by folder name", async () => {
  const f = fake(gitAt({ "/z/b": "/z/b", "/y/b": "/z/b", "/a/c": "/a/c", "/q": "/q" }), {
    folders: async () => ({ groups: [{ on: null, paths: ["/z/b"] }, { on: null, paths: ["/y/b"] }, { on: null, paths: ["/nope", "/a/c", "/q"] }], machines: [], ready: true }) });
  const d = await createLoader(f.A).discoverRepos();
  assert.deepEqual(d.repos, [{ root: "/z/b", on: null }, { root: "/a/c", on: null }]);
  assert.equal(d.repos.length, 2);
  assert.ok(!f.calls.some((c) => c.opts.cwd === "/q"));
  assert.equal(d.ready, true);
});
test("discoverRepos: adds the engine's listed clones that are repositories, after the adapter's folders", async () => {
  const f = fake(gitAt({ "/r/forge": "/r/forge", "/c/rcai": "/c/rcai" }), { folders: async () => ({ groups: [{ on: null, paths: ["/r/forge"] }], machines: [], ready: true }) });
  f.A.cache.set(load.MUSTER, { files: { ok: true, runs: [], requests: [], clones: ["/c/rcai", "/c/gone", "/r/forge"] }, at: Date.now() });
  assert.deepEqual((await createLoader(f.A).discoverRepos()).repos, [{ root: "/r/forge", on: null }, { root: "/c/rcai", on: null }]);
});
test("discoverRepos: a repository from the adapter's folders stays before every one known only from the engine", async () => {
  const f = fake(gitAt({ "/r/forge": "/r/forge", "/c/RC-Data-Tools": "/c/RC-Data-Tools", "/c/aaa": "/c/aaa" }), { folders: async () => ({ groups: [{ on: null, paths: ["/r/forge"] }], machines: [], ready: true }) });
  f.A.cache.set(load.MUSTER, { files: { ok: true, runs: [], requests: [], clones: ["/c/RC-Data-Tools", "/c/aaa"] }, at: Date.now() });
  assert.deepEqual((await createLoader(f.A).discoverRepos()).repos.map((r) => r.root), ["/r/forge", "/c/RC-Data-Tools", "/c/aaa"]);
});
test("refreshHome reads the engine before the first discovery, once when there is no engine", async () => {
  const isM = (c) => c.cmd === "sh" && c.args[1] === model.MUSTER_SCRIPT;
  const status = { api: 3, runs: [], requests: [], repos: [{ repo: "o/rcai", path: "/c/rcai" }] };
  const git = gitAt({ "/c/rcai": "/c/rcai" });
  const f = fake((cmd, args, opts) => (cmd === "sh" && args[1] === model.MUSTER_SCRIPT ? ok("@@files 0\n" + JSON.stringify(status) + "\n") : git(cmd, args, opts)));
  const L = createLoader(f.A); await L.refreshHome(f.call, () => null);
  assert.ok(f.calls.findIndex(isM) >= 0 && f.calls.findIndex(isM) < f.calls.findIndex((c) => c.cmd === "git"));
  assert.ok(L.repos.some((r) => r.root === "/c/rcai"));
  const g = fake((cmd, args, opts) => (cmd === "sh" && args[1] === model.MUSTER_SCRIPT ? ok("") : git(cmd, args, opts)));
  const N = createLoader(g.A); await N.refreshHome(g.call, () => null);
  const one = g.calls.filter(isM).length; await N.refreshHome(g.call, () => null);
  assert.ok(g.calls.filter(isM).length - one <= 1);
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
  assert.equal(await L.refreshHome(f.call, () => null), null); await new Promise((r) => setTimeout(r, 0)); assert.equal(asked, 1); // the early engine read comes first
  release(); await p1; assert.equal(L.force, false); assert.equal(L.refreshing, false);
  const g = fake(undefined, { folders: async () => { throw new Error("x"); } }), M = createLoader(g.A);
  await assert.rejects(M.refreshHome(g.call, () => null)); assert.equal(M.refreshing, false);
});
test("refreshHome returns its result and saves Home; a new loader seeds from it", async () => {
  const { f, L, here, dir } = repoFixture();
  const status = { api: 3, backend: "files", runs: [{ backend: "files", card: "t_1", repo: "o/r", clone: dir, branch: "muster/1", state: "working", text: "", pr: "https://github.com/o/r/pull/7", at: 1, tasks: null, blocked: null, release: null, run_state: "working", actor: "agent" }], requests: [], reviews: [], blocked: [] };
  f.store.set(load.MUSTER, { ...model.musterEntry("@@files 0\n" + JSON.stringify(status) + "\n"), at: Date.now() });
  const r = await L.refreshHome(f.call, here);
  assert.ok(!f.calls.some((c) => c.args.includes("pr") && c.args.includes("view"))); // the engine's run_state is the merged state: no pull request lookup per run
  assert.ok(typeof L.runMerged === "undefined" && typeof L.prsWithRuns === "undefined");
  assert.equal(r.repos.length, 1); assert.ok(r.unreachable instanceof Set); assert.equal(r.ready, true);
  const h = f.store.get("forge.home");
  assert.deepEqual(h.repos, [{ root: dir, on: null, error: null }]); assert.ok("found" in h && "meBy" in h);
  f.store.set("forge.home", { ...h, found: { assigned: [], paused: [], merged: [{ url: "a", run: true }, { url: "b" }] } }); // a Home saved before this change
  const N = createLoader(f.A); N.seedHome();
  assert.equal(N.loaded, true); assert.deepEqual(N.repos.map((x) => x.root), [dir]);
  assert.deepEqual(N.found.merged.map((p) => p.url), ["b"]);
});
test("homeIssues: nothing without a repo, one gh call per GH_TTL, an error line on failure", async () => {
  const f = fake(() => ok([])), L = createLoader(f.A), here = () => ({ root: "/r", on: null });
  L.homeIssues(f.call, () => null); await f.settle(); assert.equal(f.calls.length, 0);
  L.homeIssues(f.call, here); await f.settle(); assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 1);
  L.homeIssues(f.call, here); await f.settle(); assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 1);
  const g = fake(() => bad), M = createLoader(g.A);
  M.homeIssues(g.call, here); await g.settle();
  assert.equal(M.homeLanes(here()).errs[0], "gh unavailable — the backlog may be stale");
});
test("homeLanes: two local repos with one nwo: the issue is Up next once, not also in the first one's backlog", () => {
  const f = fake(), L = createLoader(f.A);
  const issue = { repository: { name: "x", nameWithOwner: "o/x" }, number: 5, title: "t", url: "u", labels: [], author: "a", createdAt: "2026-01-01T00:00:00Z" };
  L.repos = [{ root: "/own/x", on: null, data: { ...load.emptyData(), nwo: "o/x" } }, { root: "/clone/x", on: null, data: { ...load.emptyData(), nwo: "o/x" } }];
  L.found = { assigned: [issue], paused: [], merged: [] };
  const here = { root: "/own/x", on: null };
  f.A.cache.set(L.issuesKey(here.on, here.root), { at: Date.now(), data: [issue] });
  const v = L.homeLanes(here);
  assert.equal(v.lanes.find((l) => l.key === "planned").rows[0].item.root, "/own/x");
  assert.equal(v.lanes.find((l) => l.key === "backlog").rows.length, 0);
});
test("homeLanes: rows carry the item and no act; the backlog sits after planned; Done waits for the first load", () => {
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
  assert.equal(b.rows.length, 8);
  L.homeErr = "boom"; v = L.homeLanes(here);
  assert.deepEqual(v.errs, ["boom"]);
});

const src = (f) => readFileSync(new URL(f, import.meta.url), "utf8");
test("load.js holds no Herdr name", () => {
  const t = src("./load.js").replace(/\/\/.*$/gm, "");
  assert.doesNotMatch(t, /from "(herdr|gpui-kit|gpui-base|fs|fs\/promises|node:[^"]*)"/);
  assert.doesNotMatch(t, /(?<![.\w])(shared|setShared|exec|home|appHome|spaces|panes|agents|focused|knownAgents|readTextFile|writeTextFile|readFile|readdir|run|props|openOverlay|closeOverlay|setBadge)\(|\bcx\b/);
});

// docs/learnings/home.md, forge-home: a missing import can throw only at live render.
const imported = (text, from) => new Set([...text.matchAll(/import \{([^}]*)\} from "([^"]+)"/g)].filter((m) => m[2] === from).flatMap((m) => m[1].split(",").map((s) => s.trim()).filter(Boolean)));
// Export names that a file also uses as a local word (a variable, a word in a string). Checked by hand; keep it short.
const LOCAL = { "./load.js": ["runs"], "./actions.js": [] };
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
test("approve: the command, its refusals and its printed line", async () => {
  const run = { card: "t_1", approve: { text: "Bash: touch x", id: "s1" } }, x = { expect: "s1" };
  let e = engineOf([], [run]);
  assert.deepEqual(await e.L.approve("t_1", { ...x, allow: true }, e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(await e.L.approve("t_1", { ...x, deny: true, message: "  use mv " }, e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(await e.L.approve("t_1", { ...x, deny: true, message: " " }, e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(e.sent(), [["approve", "t_1", "--expect=s1", "--allow"], ["approve", "t_1", "--expect=s1", "--deny", "--message=use mv"], ["approve", "t_1", "--expect=s1", "--deny"]]);
  assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 60000 }); assert.equal(e.reads(), 3);
  assert.deepEqual(await e.L.approve("t_1", x, e.o), { refused: "Allow or deny." });
  assert.deepEqual(await e.L.approve("t_1", { expect: "s0", allow: true }, e.o), { refused: "The agent asks for another command now. Look again before you answer." });
  assert.deepEqual(await e.L.approve("t_1", { allow: true }, e.o), { refused: "The agent asks for another command now. Look again before you answer." });
  assert.deepEqual(await e.L.approve("t_9", { ...x, allow: true }, e.o), { refused: "That approval is gone. Nothing was sent." });
  assert.equal(e.sent().length, 3); // no refusal ran a command
  e = engineOf([], [{ card: "t_1", approve: null }]);
  assert.deepEqual(await e.L.approve("t_1", { ...x, allow: true }, e.o), { refused: "That approval is gone. Nothing was sent." }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [run], (cmd) => (cmd === "muster" ? { code: 1, stdout: "Not sent: look", stderr: "" } : bad));
  assert.deepEqual(await e.L.approve("t_1", { ...x, allow: true }, e.o), { done: { text: "Not sent: look", bad: true } });
});

test("load.js imports every model.js name it uses, and only names model.js exports", () => {
  assert.deepEqual(unimported("./load.js", model, "./model.js"), []);
  for (const n of imported(src("./load.js"), "./model.js")) assert.ok(n in model, n);
});
test("actions.js imports every model.js name it uses, and only names model.js exports", () => {
  assert.deepEqual(unimported("./actions.js", model, "./model.js"), []);
  for (const n of imported(src("./actions.js"), "./model.js")) assert.ok(n in model, n);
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
  assert.deepEqual(await createLoader(f.A).devLoop("/r", null, "/s.sh"), { buildWith: model.buildWith(text), fileMode: model.modeOf(text), startHarness: null, startPlace: null, text });
  const defaults = "start-harness: codex\nstart-place: forge\n";
  const h = fake((cmd) => (cmd === "cat" ? ok("echo") : ok(defaults)));
  assert.deepEqual(await createLoader(h.A).devLoop("/r", null, "/s.sh"), { buildWith: null, fileMode: null, startHarness: "codex", startPlace: "forge", text: defaults });
  const g = fake((cmd) => (cmd === "cat" ? bad : ok(text)));
  assert.equal(await createLoader(g.A).devLoop("/r", null, "/s.sh"), null);
  assert.ok(!g.calls.some((c) => c.cmd === "bash"));
});
test("openAgent: Claude when no kinds, string task as is, a rejected check still opens", async () => {
  let f = fake(); await createLoader(f.A).openAgent("/p", { skill: "start", args: "#7" });
  assert.deepEqual(f.opened[0].argv, model.launchArgv(load.CLAUDE));
  assert.equal(f.opened[0].task, model.taskFor("claude", "start", "#7")); assert.equal(f.opened[0].folder, "/p");
  f = fake(); await createLoader(f.A).openAgent("/p", "do it"); assert.equal(f.opened[0].task, "do it");
  f = fake(); await createLoader(f.A).openAgent("/p", "t", { how: "forge" }); assert.equal(f.opened.at(-1).how, "forge"); // the place the person picked goes on to the adapter
  f = fake(); await createLoader(f.A).openAgent("/p", "t"); assert.equal("how" in f.opened.at(-1), false);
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
  assert.deepEqual(await ps(L, { way: "sandboxed", issue: paused }), { ok: false, field: "place", message: "This issue was paused with work on its branch. Pick Terminal or In Forge to resume it." });
});
test("prepareStart Full access: free branch", async () => {
  const f = fake((cmd, args) => (args.includes("show-ref") ? bad : ok(""))), L = createLoader(f.A), b = model.branchFor(issue5, "Add ring");
  const r = await ps(L), path = "/home/u/.forge/worktrees/forge/" + b.replace(/\//g, "-");
  assert.deepEqual(SS(f), ["fetch -q origin main", `show-ref --verify --quiet refs/heads/${b}`, `show-ref --verify --quiet refs/heads/${b}`, `worktree add --no-track -b ${b} ${path} origin/main`]);
  assert.equal(r.ok, true); assert.equal(r.path, path);
});
test("prepareStart: both ways ask for the issue that was ticked", async () => {
  const L = () => createLoader(fake((cmd, args) => (args.includes("show-ref") ? bad : ok(""))).A);
  for (const way of ["sandboxed", "full-access"]) assert.match((await ps(L(), { way, issue: null, alsoIssue: true })).task.args, /Also open a GitHub issue/, way);
});
test("prepareStart: both ways name the pictures to the agent", async () => {
  const pictures = ["/t/a.png"];
  const boxed = await ps(createLoader(fake().A), { way: "sandboxed", pictures });
  assert.equal(boxed.task.args, model.startArgs({ issue: issue5, title: "Add ring", mode: "ask", agent: "claude", pictures }));
  const open = await ps(createLoader(fake((cmd, args) => (args.includes("show-ref") ? bad : ok(""))).A), { pictures });
  assert.equal(open.task.args, model.startArgs({ issue: issue5, title: "Add ring", mode: "ask", pictures }));
  assert.match(open.task.args, /Picture: \/t\/a\.png/);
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
const fxs = JSON.parse(readFileSync(new URL("../engine/tests/contract/status/files.json", import.meta.url), "utf8"));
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

// --- engine actions (docs/decisions/2026-12-13-home-engine-actions.md) ---
// A loader core whose engine says these requests and runs. The status script fails, so a read of the engine changes nothing; the engine command prints "done".
// readOk: that failed read still counts as a good one (true), so an action that reads first goes on. false gives the action a failed read.
const engineOf = (requests, runs = [], run = (cmd) => (cmd === "muster" ? ok("done") : bad), over = {}, readOk = true) => {
  const f = fake(run, over), L = createLoader(f.A), load = L.loadMuster.bind(L);
  f.store.set("forge.muster.", { at: Date.now(), files: { ok: true, has: [], runs, requests } });
  if (readOk) L.loadMuster = async (on, ...a) => { const k = "forge.muster." + (on ?? ""), was = f.store.get(k); if (await load(on, ...a) === false) f.A.cache.set(k, was ?? null); return true; }; // the seeded entry stays unmarked (#867)
  return { f, L, o: { on: null, call: f.call }, sent: () => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args), reads: () => f.calls.filter((c) => c.cmd === "sh" && c.args[1] === model.MUSTER_SCRIPT).length };
};
const perm = { id: "p1", kind: "permission", run_card: "c1", questions: [], choices: [] };
const qn = (n) => ({ id: "q1", kind: "question", run_card: "c1", questions: Array.from({ length: n }, () => ({ text: "?", multi: false })), choices: Array.from({ length: n }, () => ["A", "B", "C", "Retry"]) });
const build = (over = {}) => ({ id: "b1", kind: "build", run_card: "c1", questions: [{ text: "Merge?" }], actions: ["merge", "send-back", "nothing"], choices: [["Merge PR #7", "Send back", "Leave PR open"]], release: null, ...over });
const c1 = { card: "c1", base: "main" };

test("answer: the exact decisions answer arguments per kind, the printed line, and one read of the engine after", async () => {
  const send = async (q, input) => { const e = engineOf([q]); return { r: await e.L.answer(q.id, input, e.o), sent: e.sent(), e }; };
  const base = (q) => ["decisions", "answer", q.id];
  const first = await send(perm, { allow: true });
  assert.deepEqual(first.sent, [[...base(perm), "--allow"]]); assert.deepEqual(first.r, { done: { text: "Answered: Allowed", bad: false } }); assert.equal(first.e.reads(), 1);
  assert.deepEqual(first.e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 120000 });
  assert.deepEqual((await send(perm, { deny: true, message: " no " })).sent, [[...base(perm), "--deny", "--message=no"]]);
  assert.deepEqual((await send(perm, { deny: true })).sent, [[...base(perm), "--deny"]]);
  assert.deepEqual((await send(qn(1), { picks: ["Retry"] })).sent, [[...base(qn(1)), "--choice=Retry"]]);
  assert.deepEqual((await send(qn(2), { picks: ["A", ["B", "C"]] })).sent, [[...base(qn(2)), "--choice=A", '--choice=["B","C"]']]);
  assert.deepEqual((await send(qn(1), { text: " -v first " })).sent, [[...base(qn(1)), "--text=-v first"]]);
  assert.deepEqual((await send(qn(1), (q) => ({ picks: [q.choices[0][3]] }))).sent, [[...base(qn(1)), "--choice=Retry"]]); // input as a function of the request
  const sparse = []; sparse[1] = "B";
  for (const [q, input, re] of [[qn(2), { text: "x" }, /one question/], [qn(2), { picks: ["A"] }, /each of the 2/], [qn(2), { picks: sparse }, /each of the 2/], [qn(1), { picks: [[]] }, /Pick/], [qn(1), { text: "  " }, /Type/], [perm, {}, /Allow or deny/]]) {
    const x = await send(q, input); assert.match(x.r.refused, re); assert.deepEqual(x.sent, []);
  }
  let e = engineOf([qn(1)], [], (cmd) => (cmd === "muster" ? { code: 1, stdout: " a ", stderr: " b\n" } : bad));
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { done: { text: "a · b", bad: true } });
  e = engineOf([qn(1)], [], (cmd) => (cmd === "muster" ? { code: 0, stdout: "", stderr: "" } : bad));
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { done: { text: "Answered: A", bad: false } });
  e = engineOf([qn(1)], [], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { done: { text: "The answer could not be sent: no", bad: true } }); assert.equal(e.reads(), 1);
});

test("answer: a request that is gone and a pick that is not a choice run nothing", async () => {
  let e = engineOf([qn(1)]);
  assert.deepEqual(await e.L.answer("nope", { picks: ["A"] }, e.o), { refused: "That request is gone: it was answered or it ended." });
  assert.deepEqual(await e.L.answer("q1", { picks: ["Zed"] }, e.o), { refused: "That choice is not one of this request's." });
  assert.deepEqual(await e.L.answer("q1", { picks: [["A", "Zed"]] }, e.o), { refused: "That choice is not one of this request's." });
  assert.deepEqual(e.sent(), []);
  e = engineOf([{ ...qn(1), unready: { label: "A", why: "CI still runs on c7", stuck: false } }]);
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { refused: "Not now: CI still runs on c7" });
  assert.deepEqual(await e.L.answer("q1", { text: " A " }, e.o), { refused: "Not now: CI still runs on c7" }); // a note equal to the label is that choice
  assert.deepEqual(e.sent(), []);
  assert.ok(!(await e.L.answer("q1", { picks: ["B"] }, e.o)).refused);
  e = engineOf([]); e.f.store.delete("forge.muster."); // no engine on this machine
  assert.deepEqual(await e.L.answer("q1", { picks: ["A"] }, e.o), { refused: "That request is gone: it was answered or it ended." });
});

test("answer: Merge, Release now, Roll back and Back up and remove ask first, with the words Home shows", async () => {
  const ask = async (q, pick) => { const e = engineOf([q], [{ ...c1, title: "ALPHA" }]); return { ...(await e.L.answer(q.id, { picks: [pick] }, { ...e.o, release: ["Release now", "Roll back"].includes(pick) })), sent: e.sent() }; };
  const asks = async (q, pick, text) => { const r = await ask(q, pick); assert.equal(r.confirm.text, text); assert.equal(r.confirm.label, pick); assert.equal(r.confirm.again, false); assert.deepEqual(r.sent, []); };
  const runs = async (q, pick) => { const r = await ask(q, pick); assert.ok(r.done, pick); assert.equal(r.sent.length, 1); };
  await asks(build(), "Merge PR #7", "ALPHA: Merge now, as it stands? Nothing is deployed.");
  await runs(build(), "Send back");
  await runs(build({ actions: ["send-back", "merge", "nothing"] }), "Merge PR #7"); // the action decides, not the label
  await asks(build({ release: { ask: "merge", branch: "main" } }), "Merge PR #7", "ALPHA: Merge now, as it stands? main deploys: the deploy starts.");
  await asks(build({ release: { ask: "merge", branch: "production" } }), "Merge PR #7", "ALPHA: Merge now, as it stands? Nothing is deployed until it is released to production.");
  await asks(build({ checks: "passed" }), "Merge PR #7", "ALPHA: Merge now, as it stands? Nothing is deployed. Checks: passed.");
  const rel = { id: "r1", kind: "question", actions: null, questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "release", branch: "production", changes: [{}, {}, {}] }, checks: "passed" };
  await asks(rel, "Release now", "Release now? This moves production and starts the deploy. It releases 3 changes."); // checks are named for a Merge only
  await runs(rel, "Don't release");
  await asks({ id: "r2", kind: "question", actions: null, questions: [{ text: "Not live." }], choices: [["Roll back", "Fix it", "Leave it"]], release: { ask: "not-live", branch: "production" } }, "Roll back", "Roll back now? What that release carried is reverted, and production moves again.");
  await asks({ id: "k1", kind: "cleanup", run_card: "c1", questions: [{ text: "2 files" }], choices: [["Back up and remove", "Keep it"]] }, "Back up and remove", "ALPHA: Back up and remove? The run is archived, and its workspace is removed after a backup.");
  await runs({ id: "q9", kind: "question", actions: null, questions: [{ text: "?" }], choices: [["Retry", "Skip"]], release: null }, "Retry");
});

test("answer: a Release asks for the code when the adapter can check one", async () => {
  const rel = (over = {}) => ({ id: "rel1", kind: "question", run_card: "c1", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "waiting", branch: "production", changes: [] }, ...over });
  const pick = { picks: ["Release now"] }, rel_ = { release: true };
  let e = engineOf([rel()], [c1]);
  const first = await e.L.answer("rel1", pick, { ...e.o, ...rel_ }); assert.equal(first.confirm.code, undefined);
  assert.deepEqual(await e.L.answer("rel1", pick, { ...e.o, ...rel_, confirmed: first.confirm.token }), { done: { text: "Answered: Release now", bad: false } });
  let got = [], verdict = "ok";
  const check = async (code) => { got.push(code); return verdict; };
  e = engineOf([rel()], [c1], undefined, { checkCode: check });
  const t = (await e.L.answer("rel1", pick, { ...e.o, ...rel_ })).confirm; assert.equal(t.code, true); assert.deepEqual(got, []);
  assert.deepEqual(await e.L.answer("rel1", pick, { ...e.o, ...rel_, confirmed: t.token, code: "orchid-7" }), { done: { text: "Answered: Release now", bad: false } });
  assert.deepEqual(got, ["orchid-7"]); assert.equal(e.sent().length, 1);
  for (const v of ["wrong", "unset", "locked", "failed"]) {
    verdict = v; e = engineOf([rel()], [c1], undefined, { checkCode: check });
    assert.deepEqual(await e.L.answer("rel1", pick, { ...e.o, ...rel_, confirmed: t.token, code: "x" }), { refused: model.RELEASE_CODE[v] }); assert.deepEqual(e.sent(), []);
  }
  assert.match(model.RELEASE_CODE.wrong, /^Wrong release code/);
  got = []; verdict = "ok"; e = engineOf([rel()], [c1], undefined, { checkCode: check });
  assert.ok((await e.L.answer("rel1", { picks: ["Don't release"] }, e.o)).done); assert.deepEqual(got, []); // no confirm, no code
  const note = { refused: "A release request takes a choice, not a note." };
  for (const over of [{}, { checkCode: check }]) for (const text of ["Release now", "anything"]) {
    e = engineOf([rel()], [c1], undefined, over); assert.deepEqual(await e.L.answer("rel1", { text }, e.o), note); assert.deepEqual(e.sent(), []);
  }
  // #629: a roll back moves the deploy branch too, so it asks for the code like a Release
  const back = { id: "nl1", kind: "question", run_card: "c1", questions: [{ text: "Not live." }], choices: [["Roll back", "Leave it"]], release: { ask: "not-live", branch: "production" } };
  verdict = "ok"; got = []; e = engineOf([back], [c1], undefined, { checkCode: check });
  const bt = (await e.L.answer("nl1", { picks: ["Roll back"] }, { ...e.o, ...rel_ })).confirm; assert.equal(bt.code, true);
  verdict = "wrong"; assert.deepEqual(await e.L.answer("nl1", { picks: ["Roll back"] }, { ...e.o, ...rel_, confirmed: bt.token, code: "x" }), { refused: model.RELEASE_CODE.wrong }); assert.deepEqual(e.sent(), []);
  verdict = "ok"; assert.ok((await e.L.answer("nl1", { picks: ["Roll back"] }, { ...e.o, ...rel_, confirmed: bt.token, code: "orchid-7" })).done); assert.equal(e.sent().length, 1);
  e = engineOf([back], [c1], undefined, { checkCode: check }); got = []; assert.ok((await e.L.answer("nl1", { picks: ["Leave it"] }, e.o)).done); assert.deepEqual(got, []);
  e = engineOf([build()], [c1], undefined, { checkCode: check });
  assert.equal((await e.L.answer("b1", { picks: ["Merge PR #7"] }, e.o)).confirm.code, undefined); got = [];
  assert.ok((await e.L.answer("b1", { picks: ["Merge PR #7"] }, { ...e.o, confirmed: (await e.L.answer("b1", { picks: ["Merge PR #7"] }, e.o)).confirm.token })).done); assert.deepEqual(got, []); // a Merge never asks
  e = engineOf([rel()], [c1], undefined, { checkCode: check }); got = [];
  assert.equal((await e.L.answer("rel1", pick, { ...e.o, ...rel_, confirmed: "stale", code: "x" })).confirm.again, true); assert.deepEqual(got, []); // a changed request: no check
  let e2; e2 = engineOf([rel()], [c1], undefined, { checkCode: async () => { e2.f.store.get("forge.muster.").files.requests = [rel({ release: { ask: "waiting", branch: "production", changes: [{}] } })]; return "ok"; } });
  const t2 = (await e2.L.answer("rel1", pick, { ...e2.o, ...rel_ })).confirm;
  const r2 = await e2.L.answer("rel1", pick, { ...e2.o, ...rel_, confirmed: t2.token, code: "x" }); assert.equal(r2.confirm.again, true); assert.deepEqual(e2.sent(), []); // changed while the check ran
});

test("answer: a yes counts only for the request as it was shown", async () => {
  const pick = { picks: ["Merge PR #7"] }, set = (e, q) => { e.f.store.get("forge.muster.").files.requests = [q]; };
  let e = engineOf([build({ checks: "passed" })], [c1]);
  const first = await e.L.answer("b1", pick, e.o); assert.equal(e.reads(), 0); // no read before the first ask
  assert.equal(first.confirm.token, JSON.stringify(["c1: Merge now, as it stands? Nothing is deployed. Checks: passed.", "Merge PR #7", [{ text: "Merge?" }], [["Merge PR #7", "Send back", "Leave PR open"]], null]));
  set(e, build({ checks: "the check lint did not pass" }));
  const second = await e.L.answer("b1", pick, { ...e.o, confirmed: first.confirm.token });
  assert.equal(e.reads(), 1); // a yes reads the engine first
  assert.deepEqual({ text: second.confirm.text, again: second.confirm.again, label: second.confirm.label }, { text: "c1: Merge now, as it stands? Nothing is deployed. Checks: the check lint did not pass.", again: true, label: "Merge PR #7" });
  assert.deepEqual(e.sent(), []);
  assert.deepEqual(await e.L.answer("b1", pick, { ...e.o, confirmed: second.confirm.token }), { done: { text: "Answered: Merge PR #7", bad: false } });
  assert.deepEqual(e.sent(), [["decisions", "answer", "b1", "--choice=Merge PR #7"]]);
  e = engineOf([build()], [c1]);
  const made = await e.L.answer("b1", pick, { ...e.o, confirmed: "1" }); assert.equal(made.confirm.again, true); assert.deepEqual(e.sent(), []); // a made-up token
  const shown = (await e.L.answer("b1", pick, e.o)).confirm.token;
  set(e, build({ kind: "question", actions: null })); // the same pick needs no confirm now
  assert.deepEqual(await e.L.answer("b1", pick, { ...e.o, confirmed: shown }), { refused: "That request changed. Nothing ran. Read it again, then answer." }); assert.deepEqual(e.sent(), []);
  e = engineOf([build()], [c1], undefined, { digest: (s) => "d" + s.length });
  assert.match((await e.L.answer("b1", pick, e.o)).confirm.token, /^d\d+$/); // the adapter's digest makes the token
});

test("reply: the command, its refusals and its printed line", async () => {
  const run = { card: "t_1", reply: true };
  let e = engineOf([], [run]);
  assert.deepEqual(await e.L.reply("t_1", "  go on ", e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(await e.L.reply("t_1", "-x", e.o), { done: { text: "done", bad: false } });
  assert.deepEqual(e.sent(), [["reply", "t_1", "--text=go on"], ["reply", "t_1", "--text=-x"]]);
  assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 60000 }); assert.equal(e.reads(), 2);
  assert.deepEqual(await e.L.reply("t_1", " ", e.o), { refused: "Type a message first." });
  assert.deepEqual(await e.L.reply("t_9", "x", e.o), { refused: "A reply cannot be sent to that run now." });
  e = engineOf([], [{ card: "t_1", reply: false }]);
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { refused: "A reply cannot be sent to that run now." }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [{ card: "t_1", reply: false, replyWhy: "No inbox." }]);
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { refused: "No inbox." });
  e = engineOf([], [{ card: "t_1", reply: true, chat: { id: "s1", agent: "pi", reply: false, replyWhy: "No inbox." } }]);
  assert.deepEqual(await e.L.reply("t_1", "x", { ...e.o, session: "s1" }), { refused: "No inbox." }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [run], (cmd) => (cmd === "muster" ? { code: 1, stdout: "", stderr: "" } : bad));
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { done: { text: "the reply command exited 1", bad: true } });
  e = engineOf([], [run], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.reply("t_1", "x", e.o), { done: { text: "The reply could not be sent: no", bad: true } });
});

test("archive: a read of the engine, only a run that archivable allows, then the command and one more read", async () => {
  const stuck = { card: "t_1", state: "ended", blocked: "the session ended" };
  let e = engineOf([], [stuck]);
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { done: { text: null, bad: false } });
  assert.deepEqual(e.sent(), [["archive", "t_1"]]); assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 30000 }); assert.equal(e.reads(), 2);
  assert.deepEqual(await e.L.archive("t_9", { ...e.o, confirmed: "1" }), { refused: "That run cannot be archived now." });
  e = engineOf([{ id: "q1", kind: "question", run_card: "t_1", questions: [], choices: [] }], [stuck]);
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { refused: "That run cannot be archived now." }); assert.deepEqual(e.sent(), []); // an open request keeps its run
  e = engineOf([{ id: "k1", kind: "cleanup", run_card: "t_1", questions: [], choices: [] }], [stuck]);
  assert.ok((await e.L.archive("t_1", { ...e.o, confirmed: "1" })).done); // a cleanup request is a row of its own: it does not keep the run
  e = engineOf([], [{ card: "t_1", state: "ended", blocked: null }]);
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { refused: "That run cannot be archived now." });
  e = engineOf([], [stuck], (cmd) => (cmd === "muster" ? { code: 1, stdout: "", stderr: "x\n" } : bad));
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { done: { text: "Archive failed: x", bad: true } });
  e = engineOf([], [stuck], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { done: { text: "Archive failed: no", bad: true } }); assert.equal(e.reads(), 2);
});

test("retry: a read of the engine, only a run whose launch failed, then muster recover and one more read", async () => {
  const failed = { card: "t_1", state: "ended", runState: "launch-failed", blocked: "The coding agent did not start" };
  let e = engineOf([], [failed]);
  assert.deepEqual(await e.L.retry("t_1", e.o), { done: { text: "The launch is being tried again. Home will show its outcome.", bad: false } });
  assert.deepEqual(e.sent(), [["recover", "t_1", "--background"]]); assert.deepEqual(e.f.calls.find((c) => c.cmd === "muster").opts, { on: null, timeout: 30000 }); assert.equal(e.reads(), 2);
  assert.deepEqual(await e.L.retry("t_9", e.o), { refused: "That launch cannot be tried again now." });
  e = engineOf([{ id: "q1", kind: "question", run_card: "t_1", questions: [], choices: [] }], [failed]);
  assert.deepEqual(await e.L.retry("t_1", e.o), { refused: "That launch cannot be tried again now." }); assert.deepEqual(e.sent(), []); // an open request keeps its run
  e = engineOf([], [{ ...failed, runState: "stopped" }]);
  assert.deepEqual(await e.L.retry("t_1", e.o), { refused: "That launch cannot be tried again now." }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [failed], (cmd) => (cmd === "muster" ? { code: 1, stdout: "", stderr: "recover t_1: failed at tab: no window\n" } : bad));
  assert.deepEqual(await e.L.retry("t_1", e.o), { done: { text: "Try again failed: recover t_1: failed at tab: no window", bad: true } }); assert.equal(e.reads(), 2);
  e = engineOf([], [failed], (cmd) => { if (cmd === "muster") throw new Error("no"); return bad; });
  assert.deepEqual(await e.L.retry("t_1", e.o), { done: { text: "Try again failed: no", bad: true } });
  e = engineOf([], [failed], undefined, {}, false); // the read of the engine failed
  assert.deepEqual(await e.L.retry("t_1", e.o), { refused: `The runs on this machine could not be read (run start: ${model.NO_ANSWER}). Nothing ran. Try again.` }); assert.deepEqual(e.sent(), []);
});

test("#571, #572: a failed read of the engine stops a confirmed answer and an archive", async () => {
  const pick = { picks: ["Merge PR #7"] };
  let e = engineOf([build()], [c1], undefined, {}, false);
  const first = await e.L.answer("b1", pick, e.o); assert.ok(first.confirm); assert.equal(e.reads(), 0); // the first ask reads nothing
  assert.deepEqual(await e.L.answer("b1", pick, { ...e.o, confirmed: first.confirm.token }), { refused: `The runs on this machine could not be read (run start: ${model.NO_ANSWER}). Nothing ran. Try again.` });
  assert.deepEqual(e.sent(), []); assert.equal(e.reads(), 1);
  e = engineOf([qn(1)], [], undefined, {}, false);
  assert.ok((await e.L.answer("q1", { picks: ["A"] }, e.o)).done); // an answer that asks nothing first reads nothing first, as before
  const stuck = { card: "t_1", state: "ended", blocked: "the session ended" };
  e = engineOf([], [stuck], undefined, {}, false);
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { refused: `The runs on this machine could not be read (run start: ${model.NO_ANSWER}). Nothing ran. Try again.` }); assert.deepEqual(e.sent(), []);
  e = engineOf([], [stuck]); // the run works again when the engine is read
  e.L.loadMuster = async () => { e.f.store.get("forge.muster.").files.runs = [{ card: "t_1", state: "working", blocked: null }]; return true; };
  assert.deepEqual(await e.L.archive("t_1", { ...e.o, confirmed: "1" }), { refused: "That run cannot be archived now." }); assert.deepEqual(e.sent(), []);
});

// --- Pause and a row's step (pull request 3 of that design) ---
const aTrack = (over = {}) => ({ path: "/w/x", branch: "feat/x", root: "/r", on: null, merged: false, agents: [], issues: [], pr: null, design: null, plan: null, ...over });
const onBranch = (name) => (cmd, args) => (cmd === "git" && args.includes("--show-current") ? ok(name + "\n") : bad);
const rowOf = (item, lane = "flight") => () => ({ lane: { key: lane }, row: { key: "k", item } });
const openedBy = (e) => e.f.opened.map((o) => [o.folder, o.task]);
const gitCalls = (e) => e.f.calls.filter((c) => c.cmd === "git");

test("pausable: a track with a worktree, not merged, whose worktree no run owns", () => {
  assert.equal(model.pausable(aTrack()), true);
  assert.equal(model.pausable(aTrack({ run: { card: "c9", state: "finished" } })), true);
  for (const it of [null, aTrack({ path: null }), aTrack({ merged: true }), aTrack({ run: { card: "c9", state: "working" } }), aTrack({ run: { card: "c9", runState: "working", actor: "agent" } })]) assert.equal(model.pausable(it), false);
});

test("pause: reads the engine, checks the track and its branch, then starts the pause skill", async () => {
  let e = engineOf([], [], onBranch("feat/x")), readsAtFind = -1;
  assert.deepEqual(await e.L.pause(() => { readsAtFind = e.reads(); return aTrack(); }, { ...e.o, branch: "feat/x" }), { done: { text: null, bad: false, folder: "/w/x", opened: undefined } });
  assert.equal(readsAtFind, 1); assert.equal(e.reads(), 1); // the track is looked up after the read, and nothing is read after the start
  assert.deepEqual(openedBy(e), [["/w/x", "/forge:pause"]]);
  for (const it of [null, aTrack({ merged: true }), aTrack({ path: null }), aTrack({ run: { card: "c9", state: "working" } })]) {
    e = engineOf([], [], onBranch("feat/x"));
    assert.deepEqual(await e.L.pause(() => it, { ...e.o, branch: "feat/x" }), { refused: "That track cannot be paused now." }); assert.deepEqual(openedBy(e), []);
  }
  e = engineOf([], [], onBranch("feat/other"));
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "That worktree is now on feat/other, not on feat/x. Nothing ran. Try again after the next refresh." });
  e = engineOf([], [], onBranch(""));
  assert.match((await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" })).refused, /^That worktree is now on \(detached\), not on feat\/x\./);
  e = engineOf([], [], onBranch("feat/x"));
  assert.match((await e.L.pause(() => aTrack(), e.o)).refused, /not on the branch the page showed\. Nothing ran\./); // no branch given
  e = engineOf([], []); // git fails
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "The branch of that worktree could not be read. Nothing ran." }); assert.deepEqual(openedBy(e), []);
  e = engineOf([], [], onBranch("feat/x"), {}, false); // the read of the engine failed
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: `The runs on this machine could not be read (run start: ${model.NO_ANSWER}). Nothing ran. Try again.` });
  assert.deepEqual(gitCalls(e), []); assert.deepEqual(openedBy(e), []); // nothing more is asked after a failed read
  e = engineOf([], [], onBranch("feat/x")); e.f.store.get("forge.muster.").files.error = "status exited 1";
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { refused: "The runs on this machine could not be read (run start: status exited 1). Nothing ran. Try again." });
  e = engineOf([], [], onBranch("feat/x"), { openAgent: () => { throw new Error("no window"); } });
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), { done: { text: "The agent did not start: no window", bad: true } });
  e = engineOf([], [], onBranch("feat/x"), { openAgent: (o) => ({ address: "t9", task: o.task }) });
  const picked = await e.L.pause(() => aTrack(), { ...e.o, on: "mini", branch: "feat/x", agent: { key: "codex", name: "Codex", run: ["codex"], installed: true } });
  assert.deepEqual(picked.done.opened, { address: "t9", task: "$forge:pause" }); // the picked agent kind, and what the adapter gave back
  assert.equal(gitCalls(e)[0].opts.on, "mini"); assert.equal(gitCalls(e)[0].opts.cwd, "/w/x");
});

test("step: reads the engine, checks the row, its label and its branch, then starts the step's agent", async () => {
  let e = engineOf([], [], onBranch("feat/x"));
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" }), { done: { text: null, bad: false, folder: "/w/x", opened: undefined } });
  assert.equal(e.reads(), 1); assert.deepEqual(openedBy(e), [["/w/x", "/forge:start --build-in current-session"]]);
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Build", branch: "feat/x" }), { refused: "This row changed. It now shows “Start”. Nothing ran." });
  for (const find of [() => null, rowOf(aTrack({ run: { card: "c9", state: "working" } })), rowOf(aTrack({ agents: [{ address: "t1", status: "working" }] })), rowOf(aTrack({ path: null, pr: { url: "u" } }))]) {
    e = engineOf([], [], onBranch("feat/x"));
    assert.deepEqual(await e.L.step(find, { ...e.o, label: "Start", branch: "feat/x" }), { refused: "That row has no step to start now." }); assert.deepEqual(openedBy(e), []);
  }
  e = engineOf([], [], onBranch("feat/other"));
  assert.match((await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" })).refused, /^That worktree is now on feat\/other, not on feat\/x\. Nothing ran\./);
  e = engineOf([], [], onBranch("feat/x"), {}, false);
  assert.match((await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" })).refused, /could not be read \(run start: .+\)\. Nothing ran\. Try again\.$/); assert.deepEqual(gitCalls(e), []);
  // the design-needed start: in the main checkout, with no worktree to ask git about
  e = engineOf([], []);
  const needed = { needed: { kind: "design-needed", issue: 10, repo: "o/f" }, root: "/r", on: null, path: null, agents: [], issues: [10] };
  assert.equal((await e.L.step(rowOf(needed, "needs"), { ...e.o, label: "Write the design" })).done.folder, "/r");
  assert.equal(openedBy(e)[0][0], "/r"); assert.match(openedBy(e)[0][1], /^\/forge:brainstorm issue #10/); assert.deepEqual(gitCalls(e), []);
  e = engineOf([], [], onBranch("feat/x"), { openAgent: () => { throw new Error("no window"); } });
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" }), { done: { text: "The agent did not start: no window", bad: true } });
  const empty = aTrack({ ahead: 0, merged: false, pr: null, run: null, agents: [] });
  e = engineOf([], [], onBranch("feat/x"));
  await e.L.step(rowOf(empty), { ...e.o, label: "Start", branch: "feat/x" }); assert.equal(openedBy(e)[0][0], "/w/x");
});

test("pause, step and a saved conflict: a start that is not confirmed is told as it is, and marked", async () => {
  const unsure = () => { throw Object.assign(new Error("Rex did not confirm the start. Look in Rex before you start it again."), { uncertain: true }); };
  const done = { done: { text: "Rex did not confirm the start. Look in Rex before you start it again.", bad: true, uncertain: true } };
  const e = engineOf([], [], onBranch("feat/x"), { openAgent: unsure });
  assert.deepEqual(await e.L.pause(() => aTrack(), { ...e.o, branch: "feat/x" }), done);
  assert.deepEqual(await e.L.step(rowOf(aTrack()), { ...e.o, label: "Start", branch: "feat/x" }), done);
  const f = fake((cmd) => (cmd === "git" ? { code: 1, stdout: "conflicts", stderr: "" } : ok(""))), loader = createLoader(f.A); let writes = 0;
  loader.loadMuster = async () => true; loader.homeModel = () => [{ items: [{ path: "/w/x", run: null }] }]; loader.moved = async () => null; loader.openAgent = async () => unsure();
  f.A.scratch = async () => "/tmp"; f.A.readText = async () => "theirs";
  f.A.writeText = async (path) => { if (path === "/w/x/d" && ++writes === 1) throw Error("stale"); };
  const saved = await loader.saveDoc({ path: "/w/x", branch: "feat/x", design: "d" }, "design", "mine", "base");
  assert.equal(saved.done.text.split(" The earlier")[0].startsWith("Saved with conflict markers. Rex did not confirm the start. Look in Rex before you start it again."), true, saved.done.text);
  assert.equal(saved.done.bad, true);
});

test("step, Remove worktree: Home runs git itself and starts no agent (#915)", async () => {
  // git: what each git command gives, by a word of it. The rest is the branch, no commit of its own, and done.
  const git = (over = {}, now = "feat/x") => (cmd, args) => (cmd !== "git" ? bad : Object.entries(over).find(([w]) => args.includes(w))?.[1] ?? ok(args.includes("--show-current") ? now + "\n" : ""));
  const no = (stderr) => ({ code: 128, stdout: "", stderr }), changes = (e) => gitCalls(e).filter((c) => ["remove", "-d"].some((w) => c.args.includes(w))).map((c) => [c.opts.cwd, c.args]);
  const confirmedStep = async (e, item, lane, over = {}) => {
    const send = (confirmed) => e.L.step(rowOf(item, lane), { ...e.o, label: "Remove worktree", branch: "feat/x", ...over, confirmed });
    const first = await send();
    return first.confirm ? send(first.confirm.token) : first;
  };
  const tap = async (item, run, lane = "done", over = {}) => { const e = engineOf([], [], run, { openAgent: () => { throw new Error("a relay already runs in this folder: 0df551c1"); } }); return { e, r: await confirmedStep(e, item, lane, over) }; };
  const merged = aTrack({ merged: true }), empty = aTrack({ ahead: 0 }), both = [["/r", ["-c", "status.showUntrackedFiles=normal", "worktree", "remove", "/w/x"]], ["/r", ["branch", "-d", "feat/x"]]];
  for (const [item, lane] of [[merged, "done"], [empty, "flight"]]) {
    const { e, r } = await tap(item, git(), lane);
    assert.deepEqual(r, { done: { text: "Worktree removed. Branch feat/x deleted.", bad: false } }); assert.deepEqual(changes(e), both);
  }
  assert.equal(changes((await tap(merged, git(), "done", { root: "/main" })).e)[0][0], "/main"); // the caller's own main checkout
  let x = await tap(merged, git({ remove: no("fatal: '/w/x' contains modified or untracked files, use --force to delete it") })); // never --force, and the branch stays
  assert.deepEqual(x.r, { done: { text: "The worktree was not removed: it has changes that are not committed.", bad: true } }); assert.equal(changes(x.e).length, 1);
  x = await tap(merged, git({ remove: no("fatal: cannot remove a locked working tree;\nuse 'remove -f -f' to override or unlock first") }));
  assert.deepEqual(x.r, { done: { text: "The worktree was not removed: cannot remove a locked working tree", bad: true } });
  x = await tap(merged, git({ "-d": no("error: the branch 'feat/x' is not fully merged\nhint: run 'git branch -D feat/x'") }));
  assert.deepEqual(x.r, { done: { text: "Worktree removed. Branch feat/x stays: the branch 'feat/x' is not fully merged", bad: false, branch: "Branch feat/x stays: the branch 'feat/x' is not fully merged" } });
  x = await tap(merged, git({ "-d": no("warning: not deleting branch 'feat/x' that is not yet merged to\n         'refs/remotes/origin/feat/x', even though it is merged to HEAD\nerror: the branch 'feat/x' is not fully merged") }));
  assert.match(x.r.done.text, /stays: the branch 'feat\/x' is not fully merged$/); // the reason, not the warning before it
  x = await tap(merged, git({ "-d": no("error: branch 'feat/x' not found") }));
  assert.deepEqual(x.r, { done: { text: "Worktree removed.", bad: false } }); // its branch was gone already
  for (const lost of [ok("abc123\n"), bad]) { // commits that only HEAD holds, or a check that failed: nothing goes
    x = await tap(merged, git({ "rev-list": lost })); assert.match(x.r.refused, /Nothing ran\.$/); assert.deepEqual(changes(x.e), []);
  }
  x = await tap(aTrack({ merged: true, branch: "(detached)", run: { card: "c9", branch: "feat/x", runState: "live", actor: "cleanup" } }), git({}, ""), "done", { branch: "(detached)" }); // HEAD left the run's branch: that branch goes
  assert.deepEqual(changes(x.e), both);
  x = await tap(aTrack({ ahead: 0, branch: "(detached)" }), git({}, ""), "flight", { branch: "(detached)" }); // no branch is known
  assert.deepEqual(x.r, { done: { text: "Worktree removed.", bad: false } });
  // Its relay agents end after the folder is gone. A terminal's agent stays, and so does a relay that moved to another worktree.
  const manned = aTrack({ merged: true, agents: [{ address: "ab12", status: "idle", mux: "relay", track: "/w/x" }, { address: "t1", status: "idle", mux: "herdr-app" }, { address: "cd34", status: "idle", mux: "relay", track: "/elsewhere" }] });
  const relayed = (answer, over) => (cmd, args) => (cmd === "muster" && args[1] === "end" ? answer : git(over)(cmd, args)), ends = (e) => e.f.calls.filter((c) => c.cmd === "muster" && c.args[1] === "end");
  x = await tap(manned, relayed(ok("")));
  assert.deepEqual(x.r, { done: { text: "Worktree removed. Branch feat/x deleted.", bad: false } }); assert.deepEqual(ends(x.e).map((c) => c.args), [["relay", "end", "ab12", "--track", "/w/x"]]);
  assert.ok(x.e.f.calls.indexOf(ends(x.e)[0]) > x.e.f.calls.findIndex((c) => c.cmd === "git" && c.args.includes("remove")));
  x = await tap(manned, relayed(ok(""), { remove: no("fatal: '/w/x' contains modified or untracked files") })); assert.deepEqual(ends(x.e), []);
  const alive = "Its agent did not stop: the relay did not end (muster relay end ab12)";
  x = await tap(manned, relayed({ code: 1, stdout: "the relay did not end", stderr: "" }));
  assert.deepEqual(x.r, { done: { text: `Worktree removed. Branch feat/x deleted. ${alive}`, bad: false, agent: alive } });
  x = await tap(manned, relayed({ code: 1, stdout: "the relay did not end", stderr: "" }, { "-d": no("error: the branch 'feat/x' is not fully merged") }));
  const stays = "Branch feat/x stays: the branch 'feat/x' is not fully merged";
  assert.deepEqual(x.r, { done: { text: `Worktree removed. ${stays}. ${alive}`, bad: false, agent: alive, branch: stays } });
  for (const said of ["no such relay", "This relay changed tracks. Load the track again."]) assert.equal((await tap(manned, relayed({ code: 1, stdout: said + "\n", stderr: "" }))).r.done.agent, undefined, said); // nothing of this track runs
  x = await tap(manned, (cmd, args) => { if (cmd === "muster" && args[1] === "end") throw Object.assign(new Error("Command failed: muster relay end\nmore"), { killed: true }); return git()(cmd, args); });
  assert.equal(x.r.done.agent, "Its agent did not stop: muster did not answer in 30 s (muster relay end ab12)");
  // An agent that was not read, and a worktree inside this one: nothing goes.
  for (const [item, name] of [[manned, "herdr-app"], [aTrack({ merged: true, run: { card: "c9", branch: "feat/x", runState: "live", actor: "cleanup" } }), "relay"]]) {
    const e = engineOf([], [], git(), { missed: () => [name] }), res = await confirmedStep(e, item, "done");
    assert.equal(res.refused, "Home could not read its agent now. Nothing ran."); assert.deepEqual(changes(e), []);
  }
  for (const inside of [ok("worktree /r\n\nworktree /w/x\n\nworktree /w/x/.claude/worktrees/n\n"), bad]) { x = await tap(merged, git({ list: inside })); assert.match(x.r.refused, /Nothing ran\.$/); assert.deepEqual(changes(x.e), []); }
  assert.match((await tap(merged, git({}, "feat/other"))).r.refused, /^That worktree is now on feat\/other/);
  assert.match((await tap(aTrack({ ahead: 1 }), git(), "flight")).r.refused, /This row changed/);
});

test("single removal confirmation follows directory and agent identity", async () => {
  let directory = "original", item = aTrack({ merged: true });
  const e = engineOf([], [], (cmd, args) => cmd === "git" ? ok(args.includes("--show-current") ? "feat/x\n" : "") : bad,
    { directoryId: async () => { if (directory === null) throw new Error("stat failed"); return directory; } });
  const send = (confirmed) => e.L.step(() => rowOf(item, "done")(), { ...e.o, label: "Remove worktree", branch: "feat/x", confirmed });
  const first = await send();
  directory = "replacement";
  assert.match((await send(first.confirm.token)).refused, /changed/);
  directory = "original";
  item = aTrack({ merged: true, agents: [{ address: "new", status: "idle", mux: "relay", track: "/w/x" }] });
  assert.match((await send(first.confirm.token)).refused, /changed/);
  item = aTrack({ merged: true, run: { card: "c9", branch: "feat/x", runState: "releasing", actor: "engine", release: { state: "merged" } } });
  assert.equal((await send(first.confirm.token)).refused, "That row has no step to start now.");
  item = aTrack({ merged: true });
  directory = null;
  assert.match((await send(first.confirm.token)).refused, /Nothing ran/);
  directory = "original";
  e.f.A.missed = () => ["relay"];
  item = aTrack({ merged: true });
  assert.match((await send(first.confirm.token)).refused, /Nothing ran/);
  assert.deepEqual(gitCalls(e).filter((c) => c.args.includes("remove") || c.args.includes("-d")), []);
});

test("removeMany: one read of the engine, every check for each worktree, and one that is kept stops nothing", async () => {
  const live = { kind: "full-access", backend: "files", runState: "live", actor: "cleanup" }, relay = (status) => [{ address: "ab12", status, mux: "relay" }];
  // git: the branch each worktree is on now; over(args, cwd) gives another answer. ends: what muster relay end gives.
  const git = (over = () => null, ends = ok("")) => (cmd, args, opts) => {
    if (cmd === "muster") return ends;
    if (cmd !== "git") return bad;
    return over(args, opts.cwd) ?? ok(args.includes("--show-current") ? `feat/${opts.cwd.split("/").pop()}\n` : "");
  };
  const at = (name, over = {}) => ({ lane: { key: "done" }, row: { key: name, title: name.toUpperCase(), item: aTrack({ path: `/w/${name}`, branch: `feat/${name}`, merged: true, ...over }) } });
  const run = async (rows, keys, answer = git(), { readOk = true, waiting = false } = {}) => {
    const e = engineOf([], [], answer, {}, readOk), said = []; let looks = 0;
    const r = await e.L.removeMany((key) => rows.find((x) => x.row.key === key) ?? null, keys.map((key) => ({ key, branch: `feat/${key}`, waiting })),
      { call: { ...e.f.call, say: (t) => said.push(t) }, look: async () => { looks++; } });
    return { r, e, said, looks, removes: gitCalls(e).filter((c) => c.args.includes("remove")).map((c) => c.args.at(-1)), ends: e.sent().filter((a) => a[1] === "end") };
  };
  const dirty = { code: 128, stdout: "", stderr: "fatal: '/w/b' contains modified or untracked files, use --force to delete it" };
  let x = await run([at("a"), at("b"), at("c")], ["a", "b", "c"], git((args) => (args.includes("remove") && args.at(-1) === "/w/b" ? dirty : null)));
  assert.deepEqual(x.r, { removed: 2, kept: ["B: it has changes that are not committed."], left: [] });
  assert.equal(x.e.reads(), 1); assert.equal(x.looks, 3);
  assert.deepEqual(x.said, [1, 2, 3].map((n) => `Removing worktree ${n} of 3…`));
  x = await run([at("a", { run: { ...live, runState: "merged", release: { state: "held", carriedBy: 5 } } }),
    at("b", { run: { ...live, runState: "releasing", actor: "engine", release: { state: "merged" } } }), at("c", { run: live })], ["a", "b", "c"]);
  assert.deepEqual(x.removes, ["/w/c"]);
  x = await run([at("busy", { agents: relay("working") }), at("moved")], ["gone", "busy", "moved"], git((args, cwd) => (cwd === "/w/moved" && args.includes("--show-current") ? ok("feat/other\n") : null)));
  assert.equal(x.r.removed, 0); assert.deepEqual(x.removes, []);
  assert.deepEqual(x.r.kept.slice(0, 2), ["feat/gone: its row changed, so nothing ran for it.", "BUSY: its row changed, so nothing ran for it."]);
  assert.match(x.r.kept[2], /^MOVED: That worktree is now on feat\/other/);
  const asks = at("a", { run: live, agents: relay("blocked") });
  x = await run([asks], ["a"]); // the list did not show its question
  assert.deepEqual(x.r, { removed: 0, kept: ["A: its agent has a new question."], left: [] }); assert.deepEqual([x.removes, x.ends], [[], []]);
  x = await run([asks], ["a"], git(), { waiting: true });
  assert.deepEqual(x.r, { removed: 1, kept: [], left: [] }); assert.deepEqual(x.ends, [["relay", "end", "ab12", "--track", "/w/a"]]);
  x = await run([at("a"), at("b")], ["a", "b"], git((args, cwd) => { if (cwd === "/w/a" && args.includes("--show-current")) throw new Error("boom"); return null; }));
  assert.equal(x.r.removed, 1); assert.match(x.r.kept[0], /^A: /); assert.deepEqual(x.removes, ["/w/b"]);
  const e = engineOf([], [], git()), r = await e.L.removeMany(() => at("a"), [{ key: "a", branch: "feat/a", waiting: false }, { key: "b", branch: "feat/b", waiting: false }], { look: async () => { throw new Error("no window"); } });
  assert.deepEqual(r, { removed: 0, kept: ["feat/a: no window", "feat/b: no window"], left: [] });
  x = await run([at("a")], ["a"], git(), { readOk: false });
  assert.match(x.r.refused, /could not be read/); assert.deepEqual([gitCalls(x.e), x.looks], [[], 0]);
  x = await run([at("a", { agents: relay("idle") }), at("b")], ["a", "b"], git((args, cwd) => (cwd === "/r" && args.includes("-d") && args.at(-1) === "feat/b" ? { code: 1, stdout: "", stderr: "error: the branch 'feat/b' is not fully merged" } : null), { code: 1, stdout: "the relay did not end", stderr: "" }));
  assert.deepEqual(x.r, { removed: 2, kept: [], left: ["A: Its agent did not stop: the relay did not end (muster relay end ab12)", "B: Branch feat/b stays: the branch 'feat/b' is not fully merged"] });
});

// The human's request of 2026-12-13: a part that stays in a shared file says that it can move out, and when. Do not delete the comment; move it with the code.
test("the engine actions are in actions.js, and load.js keeps none", () => {
  const a = src("./actions.js"), l = src("./load.js");
  assert.match(a, /The engine actions of Home \(docs\/decisions\/2026-12-13-home-engine-actions\.md\)/);
  for (const name of ["answer", "reply", "interrupt", "approve", "archive", "retry", "pause", "step", "removeMany"]) { assert.match(a, new RegExp(`^ +async ${name}\\(`, "m"), name); assert.doesNotMatch(l, new RegExp(`^ +async ${name}\\(`, "m"), name); }
  assert.match(l, /\.\.\.engineActions\(A\)/);
  assert.doesNotMatch(a, /from "(herdr|gpui-kit|gpui-base|fs|fs\/promises|node:[^"]*)"/); // as load.js: no module of Herdr or Node
  assert.deepEqual([...a.matchAll(/from "([^"]+)"/g)].map((m) => m[1]), ["./model.js"]); // it imports nothing but model.js
});

test("the agent files and the glossary say how Home is built", () => {
  const rd = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
  const map = rd("./AGENTS.md"), dir = new URL("./docs/", import.meta.url);
  for (const name of ["server-and-safety", "lists", "track-page", "start", "keys", "design"]) {
    assert.ok(existsSync(new URL(`${name}.md`, dir)), name);
    assert.ok(map.includes(`](docs/${name}.md) — Read when `), name);
  }
  const home = [map, ...readdirSync(dir).filter((f) => f.endsWith(".md")).map((f) => rd(`./docs/${f}`))].join("\n");
  assert.match(home, /load\.js/);
  assert.match(rd("../AGENTS.md"), /need not be looking at/);
  assert.match(rd("../GLOSSARY.md"), /^\*\*Adapter\*\*:$/m);
  assert.match(rd("../GLOSSARY.md"), /^\*\*Action\*\*:$/m);
  assert.match(home, /prepares a start and runs the engine actions/);
  assert.match(home, /The loader core's .answer. makes that digest/);
  assert.match(home, /each row's action \(.rowAction.:/);
  assert.match(home, /.actOf. in .server\.js. only maps its step kinds \(.WEB_STEPS.\)/);
  assert.match(home, /The engine actions are .answer., .reply., .interrupt., .approve., .archive., .activated., .stop., .retry., .pause. and .step./);
  assert.match(home, /run in the loader core \(.pause. and .step. in .actions\.js.\)/);
});

test("openAgent gives back the adapter's result, and its failure", async () => {
  const agent = { key: "claude", name: "Claude Code", run: ["claude"], installed: true };
  const good = fake(undefined, { openAgent: async (o) => ({ opened: o.folder }) });
  assert.deepEqual(await createLoader(good.A).openAgent("/w", "hello", { agent }), { opened: "/w" });
  const bad = fake(undefined, { openAgent: async () => { throw new Error("no window"); } });
  await assert.rejects(createLoader(bad.A).openAgent("/w", "hello", { agent }), /no window/);
});

test("openAgent: a Claude that never asks opens with its mode (#880)", async () => {
  const dev = (text) => fake((cmd) => (cmd === "cat" ? ok("echo") : ok(text)));
  const opens = async (o, f = dev("")) => { await createLoader(f.A).openAgent("/p", "t", o); return f.opened[0]; };
  assert.equal((await opens({ mode: "yolo" })).mode, "yolo");
  assert.equal("mode" in await opens({ mode: "ask", script: "/s.sh" }, dev("mode: yolo\n")), false);
  assert.equal((await opens({ loop: "mode: auto" })).mode, "auto");
  assert.equal((await opens({ script: "/s.sh" }, dev("mode: yolo\n"))).mode, "yolo");
  assert.equal("mode" in await opens({ script: "/s.sh" }, fake(boom)), false);
  for (const key of ["pi", "codex"]) assert.equal("mode" in await opens({ agent: { key, run: [key] }, mode: "yolo" }), false);
});

test("openAgent with a model name: the kind's model, and a failed read still opens", async () => {
  const codex = { key: "codex", run: ["codex", "--no-daemon"] }, plain = model.launchArgv(codex), o = { agent: codex, model: "haiku", script: "/s.sh", on: "mini" };
  const f = fake((cmd) => (cmd === "cat" ? ok("echo") : ok("codex-models: haiku=luna\n"))), L = createLoader(f.A);
  await L.openAgent("/r", "t", o);
  assert.deepEqual(f.opened[0].argv, [...plain, "--model", "luna"]);
  assert.equal(f.calls[1].opts.cwd, "/r"); assert.equal(f.calls[1].opts.on, "mini");
  await L.openAgent("/r", "t", { ...o, model: null }); assert.deepEqual(f.opened[1].argv, plain); assert.equal(f.calls.length, 2); // no model name: nothing is read
  await L.openAgent("/r", "t", { ...o, agent: load.CLAUDE }); assert.deepEqual(f.opened[2].argv, ["claude", "--model", "haiku"]); assert.equal(f.calls.length, 4); // Claude reads the file for its mode (#880)
  for (const run of [boom, () => bad]) { const g = fake(run); await createLoader(g.A).openAgent("/r", "t", o); assert.deepEqual(g.opened[0].argv, plain); }
});

// The Track page of web Home (docs/decisions/2026-12-12-web-home-track-page.md).
test("trackDetail: reads only the open tab without a commit log", async () => {
  const log = "a1b2c3d\t2 hours ago\tAdd a\ttab\nb2c3d4e\t3 days ago\tStart\n";
  const f = fake((cmd, args) => (cmd === "git" ? ok(log) : args[0] === "pr" ? ok({ body: "Full text" }) : args[2] === "8" ? bad : args[2] === "6" ? ok({ number: 6, title: "A PR", url: "https://github.com/o/r/pull/6", state: "OPEN" }) : ok({ number: 5, title: "Five", url: "https://github.com/o/r/issues/5", state: "OPEN" })), { readText: async (p) => "text of " + p });
  const L = createLoader(f.A), t = { path: "/w/x", root: "/r", on: null, design: "docs/decisions/x.md", plan: null, pr: { number: 9, body: "#5" }, issues: [5, 6, 8] };
  L.repos = [{ root: "/r", on: null, data: { nwo: "o/r" } }];
  const d = await L.trackDetail(t, "design");
  assert.equal(d.text, "text of /w/x/docs/decisions/x.md");
  assert.equal(f.calls.filter((c) => c.cmd === "git").length, 0);
  assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 0);
  const p = await L.trackDetail(t, "plan");
  assert.equal(p.text, null); assert.equal(p.error, null);
  assert.equal((await L.trackDetail(t, "pr")).text, "Full text");
  assert.ok(f.store.has("forge.gh.prbody::/r:9"));
  assert.deepEqual((await L.trackDetail(t, "overview")).issues.map((i) => [i.number, !!i.failed, i.url]), [[5, false, "https://github.com/o/r/issues/5"], [8, true, "https://github.com/o/r/issues/8"]]); // #6 is a pull request
});

test("trackDetail: says what it could not read", async () => {
  const L = createLoader(fake(() => bad).A), t = { path: "/w/x", root: "/r", on: null, design: "d.md", plan: null, pr: { number: 9 }, issues: [] };
  const d = await L.trackDetail(t, "design");
  assert.equal(d.text, null); assert.match(d.error, /^can't read d\.md: no file/);
  assert.equal((await L.trackDetail(t, "pr")).error, "couldn't load the description");
});

test("trackDetail: background Overview returns cached issues without waiting for GitHub", async () => {
  let finish;
  const f = fake(() => new Promise((resolve) => { finish = resolve; }), { readText: async () => "# Plan" });
  const L = createLoader(f.A), t = { path: "/w/x", root: "/r", on: null, plan: "p.md", issues: [7] };
  L.repos = [{ root: "/r", on: null, data: { nwo: "o/r" } }];
  const detail = await L.trackDetail(t, "overview", { background: true });
  assert.equal(detail.text, "# Plan");
  assert.deepEqual(detail.issues.map((i) => [i.number, i.failed]), [[7, true]]);
  assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 1);
  await L.trackDetail(t, "overview", { background: true });
  assert.equal(f.calls.filter((c) => c.cmd === "gh").length, 1);
  finish(ok({ number: 7, title: "Seven", url: "https://github.com/o/r/issues/7", state: "OPEN" }));
});

test("trackDetail: the design tab reads the new mockups of the worktree, with no design too", async () => {
  const printed = "x-mockup/a.html\nx-mockup/b.md\nx-mockup/big.html\nx-mockup/huge.html\n../../etc/passwd\nx-mockup/Bad Name.html\nx-mockup/../y.html\n", read = [];
  const limits = [];
  const f = fake((cmd) => (cmd === "sh" ? ok(printed) : bad), { readText: async (p, on, limit) => { read.push(p); limits.push(limit); if (p.endsWith("huge.html")) throw Object.assign(new Error(p + " is over the limit"), { code: "TOO_BIG" }); return p.endsWith("big.html") ? "é".repeat(131073) : "text of " + p; } });
  const d = await createLoader(f.A).trackDetail({ path: "/w/x y", root: "/r", on: null, design: null, issues: [] }, "design");
  assert.deepEqual(d.mockups.map(({ error, ...m }) => m), [
    { id: "x-mockup/a.html", name: "a.html", kind: "html", text: "text of /w/x y/docs/decisions/x-mockup/a.html" },
    { id: "x-mockup/b.md", name: "b.md", kind: "md", text: "text of /w/x y/docs/decisions/x-mockup/b.md" },
    { id: "x-mockup/big.html", name: "big.html", kind: "html", text: null },
    { id: "x-mockup/huge.html", name: "huge.html", kind: "html", text: null },
  ]);
  assert.match(d.mockups[2].error, /256 KiB/); assert.equal(read.length, 4);
  assert.equal(d.mockups[3].error, "huge.html is over 256 KiB"); assert.deepEqual(limits, Array(4).fill(256 * 1024));
  assert.deepEqual([d.text, d.error], [null, null]);
  assert.deepEqual(f.calls.find((c) => c.cmd === "sh").args.slice(2), ["sh", "/w/x y", "origin/main"]);
  f.calls.length = 0;
  assert.equal((await createLoader(f.A).trackDetail({ path: "/w/x", root: "/r", on: null, plan: null, issues: [] }, "plan")).mockups, undefined);
  assert.ok(!f.calls.some((c) => c.cmd === "sh"));
  for (const held of [{ worktreeUnavailable: true }, { run: { kind: "full-access", worktreePresence: "unavailable" } }]) {
    const g = fake(undefined, { readText: async () => assert.fail("read a held worktree") });
    assert.deepEqual((await createLoader(g.A).trackDetail({ path: "/w/x", root: "/r", on: null, issues: [], ...held }, "design")).mockups, []);
    assert.equal(g.calls.length, 0);
  }
});

test("trackDetail: a mockup list that failed says so; one that found nothing does not", async () => {
  const detail = (answer, more = {}) => createLoader(fake((cmd) => (cmd === "sh" ? answer : bad)).A).trackDetail({ path: "/w/x", root: "/r", on: null, issues: [], ...more }, "design");
  for (const answer of [bad, new Error("timed out")]) {
    const d = await detail(answer);
    assert.deepEqual([d.mockups, d.mockupsError], [[], "The mockups could not be listed."]);
  }
  for (const [answer, more] of [[ok(""), {}], [bad, { worktreeUnavailable: true }]]) assert.equal((await detail(answer, more)).mockupsError, undefined);
});

test("cleanup confirmation includes its locations", async () => {
  const q = { id: "k", kind: "cleanup", run_card: "c1", questions: [{ text: "dirty" }], choices: [["Back up and remove", "Keep it"]], worktree: "/one", workspace: "one" };
  const e = engineOf([q]);
  const first = await e.L.answer("k", { picks: ["Back up and remove"] }, e.o);
  assert.match(first.confirm.text, /\/one/);
  q.worktree = "/two";
  const again = await e.L.answer("k", { picks: ["Back up and remove"] }, { ...e.o, confirmed: first.confirm.token });
  assert.ok(again.confirm?.again); assert.match(again.confirm.text, /\/two/); assert.match(again.confirm.text, /one/); assert.deepEqual(e.sent(), []);
});

test("pause uses the completed checklist review criterion", () => {
  assert.ok(readFileSync("skills/pause/SKILL.md", "utf8").includes("Review if the PR is open and either not draft or has a nonempty T checklist with every task ticked (x or X)"));
});

test("backlog failures and throttling belong to each checkout and machine", async () => {
  let fail; const f = fake((cmd, args, opts) => opts.on === "a" ? new Promise((resolve) => { fail = resolve; }) : ok([]));
  const L = createLoader(f.A), a = { root: "/r", on: "a" }, b = { root: "/r", on: "b" };
  f.store.set(load.repoKey("a", "/r"), { nwo: "o/r" }); f.store.set(load.repoKey("b", "/r"), { nwo: "o/r" });
  L.homeIssues(f.call, () => a); L.homeIssues(f.call, () => b);
  await new Promise((resolve) => setImmediate(resolve)); fail(bad); await f.settle();
  assert.equal(f.calls.length, 2);
  assert.deepEqual(L.homeLanes(b).errs, []);
  assert.deepEqual(L.homeLanes(a).errs, ["gh unavailable — the backlog may be stale"]);
});

test("saveDoc refuses when a run owns the worktree before writing", async () => {
  const f = fake(), loader = createLoader(f.A);
  loader.loadMuster = async () => true;
  loader.homeModel = () => [{ items: [{ path: "/w/x", run: { state: "waiting" } }] }];
  loader.moved = async () => null;
  let wrote = false; f.A.writeText = async () => { wrote = true; };
  const result = await loader.saveDoc({ path: "/w/x", branch: "feat/x", design: "d" }, "design", "new", "old");
  assert.ok(result.refused);
  assert.equal(wrote, false);
});

test("saveDoc checks again before merge publication and conflict agent", async () => {
  for (const acquireAt of [2, 3]) {
    const f = fake((cmd) => cmd === "git" ? { code: 1, stdout: "conflicts", stderr: "" } : ok(""));
    const loader = createLoader(f.A); let checks = 0, targetWrites = 0, opened = 0;
    loader.loadMuster = async () => { checks++; return true; };
    loader.homeModel = () => [{ items: [{ path: "/w/x", run: checks >= acquireAt ? { state: "waiting" } : null }] }];
    loader.moved = async () => null; loader.openAgent = async () => { opened++; };
    f.A.scratch = async () => "/tmp";
    f.A.readText = async () => "theirs";
    f.A.writeText = async (path) => { if (path === "/w/x/d" && ++targetWrites === 1) throw Error("stale"); };
    const result = await loader.saveDoc({ path: "/w/x", branch: "feat/x", design: "d" }, "design", "mine", "base");
    if (acquireAt === 2) { assert.ok(result.refused); assert.equal(targetWrites, 1); }
    else { assert.match(result.done.text, /Saved with conflict markers\. No agent started/); assert.equal(result.done.bad, true); assert.equal(targetWrites, 2); }
    assert.equal(opened, 0);
  }
});

test("saveDoc refuses an unread engine or moved branch before writing", async () => {
  for (const unread of [true, false]) {
    const f = fake(), loader = createLoader(f.A); let wrote = false;
    loader.loadMuster = async () => !unread;
    loader.homeModel = () => [{ items: [{ path: "/w/x" }] }];
    loader.moved = async () => "branch moved";
    f.A.writeText = async () => { wrote = true; };
    const result = await loader.saveDoc({ path: "/w/x", branch: "feat/x", design: "d" }, "design", "mine", "base");
    assert.match(result.refused, unread ? /could not be read/ : /branch moved/);
    assert.equal(wrote, false);
  }
});

test("stop refreshes, confirms the current action, and reads the engine outcome", async () => {
  const run = { card: "t_1", kind: "sandboxed", runState: "working", canStop: true, branch: "feat/x" };
  const e = engineOf([], [run], (cmd) => cmd === "muster" ? ok(JSON.stringify({ card: run.card, stop: "requested", text: "Stop requested" })) : bad);
  const first = (await e.L.stop(run.card, e.o)).confirm;
  assert.equal(first.label, "Stop");
  assert.deepEqual(e.sent(), []);
  const store = e.f.store.get("forge.muster.").files;
  store.runs = [{ ...run, runState: "merged", canStop: false }];
  assert.match((await e.L.stop(run.card, { ...e.o, confirmed: first.token })).refused, /cannot be stopped/);
  store.runs = [{ ...run, stop: { phase: "failed", error: "pane uncertain" } }];
  assert.match((await e.L.stop(run.card, { ...e.o, label: "Stop" })).refused, /changed/);
  assert.match((await e.L.stop(run.card, { ...e.o, confirmed: first.token })).refused, /changed/);
  assert.deepEqual(e.sent(), []);
  const retry = (await e.L.stop(run.card, e.o)).confirm;
  assert.equal(retry.label, "Retry stop");
  assert.deepEqual(await e.L.stop(run.card, { ...e.o, confirmed: retry.token }), { done: { text: "Stop requested", bad: false } });
  assert.deepEqual(e.sent(), [["stop", run.card]]);
  assert.equal(e.reads(), 7);
});

test("stop fails closed on unread status and displays a failed engine outcome", async () => {
  const run = { card: "t_1", kind: "sandboxed", runState: "launch-failed", stop: { phase: "failed" } };
  const unread = engineOf([], [run], undefined, {}, false);
  assert.match((await unread.L.stop(run.card, unread.o)).refused, /could not be read/);
  assert.deepEqual(unread.sent(), []);
  const text = "Stopping failed — original session could not be confirmed";
  const failed = engineOf([], [run], (cmd) => cmd === "muster" ?
    { code: 1, stdout: JSON.stringify({ card: run.card, stop: "failed", text }), stderr: "" } : bad);
  const { confirm } = await failed.L.stop(run.card, failed.o);
  assert.deepEqual(await failed.L.stop(run.card, { ...failed.o, confirmed: confirm.token }), { done: { text, bad: true } });
});

test("draft design text replaces its design-needed row", async () => {
  const f = fake((cmd) => ok(cmd === "sh" ? "@@base main\n@@worktrees\nworktree /r\nHEAD a\nbranch refs/heads/main\n@@status\n?? docs/decisions/2026-12-17-x.md\n" : []),
    { readText: async () => "Issue: #12\n" });
  const data = await createLoader(f.A).loadRepo("/r", null);
  const groups = model.homeGroups({ repos: [{ root: "/r", on: null, nwo: "o/r", tracks: [], drafts: data.drafts }],
    muster: { "": { runs: [], requests: [], needed: [{ repo: "o/r", issue: 12, card: "t_1", kind: "design-needed" }] } } });
  assert.equal(groups.find((g) => g.key === "flight").items.filter((i) => i.draft).length, 1);
  assert.equal(groups.find((g) => g.key === "needs").items.filter((i) => i.needed).length, 0);
});

test("homeModel: a worktree that the engine calls removed is no idle track while Home's list of worktrees is older", () => {
  const { A, store } = fake(), L = createLoader(A), wt = (path, branch) => ({ path, branch, main: false });
  const pr = { number: 6, title: "X", body: "", url: "https://github.com/o/r/pull/6", state: "MERGED", headRefName: "feat/x", mergedAt: new Date().toISOString() };
  const run = { card: "c1", kind: "full-access", branch: "feat/x", repo: "o/r", clone: "/r", worktree: "/w/x", at: Date.now() / 1000, worktreeOwn: false, worktreePresence: "removed" };
  const paths = (over, runs = [{ ...run, ...over }]) => { store.set("forge.muster.", { at: Date.now(), files: { ok: true, has: [], runs, requests: [] } }); return L.homeModel().flatMap((g) => g.items).map((it) => it.path); };
  for (const over of [{ runState: "ended", actor: null }, { runState: "merged", actor: "cleanup", pr: pr.url }]) {
    L.repos = [{ root: "/r", on: null, data: { ...emptyData(), nwo: "o/r", prs: over.pr ? [pr] : [], worktrees: [{ path: "/r", branch: "main", main: true }, wt("/w/x", "feat/x"), wt("/w/y", "feat/y")] } }];
    L.saveRepo("/r", null, L.repos[0].data, "origin/trunk");
    L.saveHome();
    assert.deepEqual(paths(over).filter(Boolean), ["/w/y"], over.runState);
    assert.deepEqual(paths({}, []).filter(Boolean), ["/w/y"], over.runState + ", after the sweep retired the run"); // the older list must not bring it back
    const restored = createLoader(A);
    restored.seedHome();
    assert.deepEqual(restored.homeModel().flatMap((g) => g.items.map((i) => i.path)).filter(Boolean), ["/w/y"]);
  }
  // A worktree made again on that path: the list is newer than the engine's read, or that read failed and kept the old runs.
  const again = (over) => { L.repos = [{ root: "/r", on: null, data: { ...emptyData(), nwo: "o/r", worktrees: [wt("/w/x", "feat/x")], ...over } }]; };
  again({ seen: 1 });
  L.saveRepo("/r", null, L.repos[0].data, "origin/trunk");
  // A refresh saved an identical replacement before it finished loading the other repos.
  const replacement = { ...structuredClone(L.repos[0].data), seen: Date.now() + 1000 };
  L.saveRepo("/r", null, replacement, "origin/trunk");
  assert.deepEqual(paths({ runState: "ended" }).filter(Boolean), []);
  assert.deepEqual(L.snap("/r", null).data.worktrees.map((w) => w.path), ["/w/x"]);
  L.repos[0].data = replacement;
  assert.deepEqual(paths({ runState: "ended", actor: null }).filter(Boolean), ["/w/x"]);
  again({ seen: 1 }); store.set("forge.muster.", { at: Date.now(), files: { ok: true, has: [], runs: [{ ...run, runState: "ended", actor: null }], requests: [], error: "no answer" } });
  assert.deepEqual(L.homeModel().flatMap((g) => g.items).map((it) => it.path), ["/w/x"]);
});

test("retirement between polls rereads git even after an omission and a failed list", async () => {
  let status = { api: 3, runs: [{ card: "t_a", branch: "feat/x", worktree: "/r/w", clone: "/r", kind: "full-access" }], requests: [] };
  let git = bad;
  const f = fake((cmd) => cmd === "sh" ? ok("@@files 0\n" + JSON.stringify(status) + "\n") : git), L = createLoader(f.A);
  const data = { ...emptyData(), worktrees: [{ path: "/r/w", branch: "feat/x", card: "t_a" }] };
  L.repos = [{ root: "/r", on: null, data }];
  const poll = () => L.loadMuster(null, f.call, true);
  await poll();
  L.refreshing = true;
  status = { ...status, runs: [], complete: false, omitted: ["t_a: unreadable"] };
  await poll();
  const row = () => L.homeModel().flatMap((g) => g.items).find((i) => i.path === "/r/w");
  assert.equal(model.nextStep(row()), null);
  status = { ...status, complete: true, omitted: [] };
  await poll();
  assert.ok(row());
  const stale = { ...data, worktrees: [...data.worktrees] };
  L.repos = [{ root: "/r", on: null, data: stale }];
  git = ok("worktree /r\nHEAD a\nbranch refs/heads/main\n");
  await poll();
  assert.equal(row(), undefined);
  L.repos = [{ root: "/r", on: null, data }];
  L.refreshing = false;
  L.saveRepo("/r", null, data, "origin/trunk");
  await poll();
  assert.equal(row(), undefined);
  assert.deepEqual(L.snap("/r", null).data.worktrees, []);
});

test("retained Full access cards and dirty files survive a repository snapshot", async () => {
  const f = repoOf(() => ok([]), () => SH + '@@wt /r/w\n@@card {"card":"t_a","kind":"full-access"}\n@@dirty\n');
  const L = createLoader(f.A), data = await L.loadRepo("/r", null);
  L.saveRepo("/r", null, data, data.base);
  L.repos = [{ root: "/r", on: null, ...L.snap("/r", null) }];
  const item = (extra) => {
    f.store.set(load.MUSTER, { at: Date.now(), files: { ok: true, runs: [], requests: [], ...extra } });
    return L.homeModel().flatMap((g) => g.items)[0];
  };
  assert.equal(item({}).archived, true);
  assert.equal(item({}).dirty, true);
  assert.equal(model.nextStep(item({ omitted: 1 })), null);
  assert.ok(!item({ error: "timeout" }).archived);
  item({ runs: [{ worktreeOwn: true, worktree: "/r/w", branch: "feat/x", pr: "https://ghe.example.test/o/r/pull/79" }] });
  await L.loadRepo("/r", null);
  assert.ok(f.calls.filter((c) => c.args[0] === "api").at(-1).args.includes("p0=79"));
});

test("a stale tap reads the current card during an incomplete poll", async () => {
  const f = fake(() => ok('@@card {"card":"t_new"}\n')), L = createLoader(f.A);
  for (const [card, blocked] of [["t_new", true], ["runs", true], ["t_other", false]]) {
    f.store.set(load.MUSTER, { files: { omitted: 1, omittedCards: [card] } });
    assert.equal(!!await L.omittedRefusal("/r/w", null), blocked);
  }
});

test("Archive of a stuck Full access merge confirms the current request and keeps the folder", async () => {
  const run = { ...c1, kind: "full-access", runState: "waiting", actor: "human", worktreePresence: "available", reply: false };
  const q = build({ unready: { stuck: true, why: "conflict" } });
  const e = engineOf([q], [run]);
  const { confirm } = await e.L.archive("c1", e.o);
  assert.match(confirm.text, /leaves Home.*folder stays/i);
  assert.doesNotMatch(confirm.text, /bundle/);
  const yes = () => e.L.archive("c1", { ...e.o, confirmed: confirm.token });
  q.id = "b2";
  assert.ok((await yes()).refused);
  assert.deepEqual(e.sent(), []);
  assert.match((await e.L.archive("c1", { ...e.o, confirmed: (await e.L.archive("c1", e.o)).confirm.token })).done.text, /archived.*folder/i);
  assert.deepEqual(e.sent(), [["archive", "c1"]]);
  for (const over of [{ reply: true }, { chat: { id: "live" } }, { worktreePresence: "unavailable" }, { release: { state: "merged" } }])
    assert.equal(model.archivable({ ...run, ...over }, [q]), false);
  assert.equal(model.archivable(run, [q, perm]), false);
});

test("idle chat removal rechecks base, pull requests and session", async () => {
  const run = { card: "c9", branch: "feat/x", kind: "full-access", runState: "waiting", actor: "human", reply: true, worktree: "/w/x", worktreeOwn: true, worktreePresence: "available", chat: { id: "s1", state: "idle", reply: true } };
  const item = aTrack({ ahead: 0, run, requests: [] });
  let ahead = "0", prs = "[]", ghFailed = false;
  const e = engineOf([], [], (cmd, args) => cmd === "git" ? ok(args.includes("--show-current") ? "feat/x\n" : args.includes("--count") ? ahead : "") : cmd === "gh" ? (ghFailed ? bad : ok(prs)) : bad);
  e.L.saveRepo("/r", null, { worktrees: [] }, "origin/main");
  e.L.repos = [{ root: "/r", on: null, data: e.L.snap("/r", null).data }];
  const send = (confirmed) => e.L.step(rowOf(item, "needs"), { ...e.o, label: "Remove worktree", branch: "feat/x", confirmed });
  const first = await send();
  assert.ok(first.confirm);
  ahead = "1"; assert.ok((await send(first.confirm.token)).refused);
  ahead = "0"; prs = '[{"number":1}]'; assert.ok((await send(first.confirm.token)).refused);
  prs = "[]"; ghFailed = true; assert.ok((await send(first.confirm.token)).refused); ghFailed = false;
  run.runState = "asking"; assert.ok((await send(first.confirm.token)).refused);
  run.runState = "waiting"; run.chat.state = "working"; assert.ok((await send(first.confirm.token)).refused);
  run.chat.state = "idle"; run.chat.id = "s2"; assert.ok((await send(first.confirm.token)).refused);
  run.chat.id = "s1";
  e.L.saveRepo("/r", null, { worktrees: [] }, null);
  e.L.repos[0].data = e.L.snap("/r", null).data;
  assert.match((await send(first.confirm.token)).refused, /base could not be read/);
  e.L.saveRepo("/r", null, { worktrees: [] }, "origin/main");
  e.L.repos[0].data = e.L.snap("/r", null).data;
  assert.ok((await send(first.confirm.token)).done);
  assert.ok(gitCalls(e).some((c) => c.args.includes("origin/main..HEAD")));
});
