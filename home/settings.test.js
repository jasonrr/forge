import test from "node:test";
import { mkdtemp, realpath, rm, symlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";
import { createApp, serve, RELEASE_CSP } from "./server.js";
import { makeUpdate } from "./update.js";

const slug = "org/app", path = "/h/app", version = "v", info = { slug, path, base: "main" };
const repo = { version: "r", shared: true, values: { tracking: "on" } };
const add = { action: "add", ...info, clone: false, version, repoVersion: "r", values: {}, share: false, approver_login: "alice", multiplexer: "relay" };
const release = { action: "release", slug, version, values: { release_rule: "by-itself", live_check: "echo <safe>" } };
function fixture(first = false) {
  const state = { version, exists: !first, user: null, repos: first ? [] : [info], values: {
    repos: first ? [] : [slug + "@main"], deploy_branch: first ? [] : [slug + "=production"], live_check: [], release_rule: ["org/b=never"], role_prepare: ["org/b=make"],
  } };
  const writes = [], calls = [], saves = [], terminals = [];
  const A = {
    setTerminal: (name) => terminals.push(name),
    home: () => "/h", cache: { set() {} }, checkCode: async (code) => code === "123" ? "ok" : "wrong",
    async exec(cmd, args, { input } = {}) {
      calls.push([cmd, ...args]);
      if (cmd === "muster") {
        const request = JSON.parse(input);
        if (request.values && !request.check) { writes.push(request.values); state.exists = true; } // as muster: a write makes the settings file
        return { code: 0, stdout: JSON.stringify(state) };
      }
      if (cmd === "gh") return { code: 0, stdout: JSON.stringify({ login: "alice", id: 42 }) };
      return { code: 0 };
    },
  };
  const core = { repos: [{ root: path }], async loadMuster() {}, async refreshHome() { this.refreshed = this.force; } };
  const repositories = { inspect: async () => info, read: async () => repo, save: async (o) => { saves.push(o); return {}; }, clone: async () => info };
  const build = (options) => createApp({ A, core, repositories, auto: false, ...options });
  const request = async (url, fields, other = "http://localhost:3", app = buildApp) => {
    const { pathname, searchParams } = new URL(url, other);
    return (await app({ path: pathname, query: searchParams, form: new URLSearchParams(fields), headers: { accept: "application/json" }, method: fields ? "POST" : "GET", release: other.endsWith(":1"), other })).body;
  };
  const buildApp = build();
  const get = async (url = "/api/settings", app) => JSON.parse(await request(url, null, undefined, app));
  const post = async (data, app) => JSON.parse(await request("/settings", { data: JSON.stringify(data) }, undefined, app));
  const review = (url, fields) => request(url, fields, "http://localhost:1");
  return { get, post, review, build, state, A, repositories, core, writes, calls, saves, terminals };
}

test("a settings write that can change the multiplexer names the terminal again", async () => {
  const general = fixture();
  general.state.values.multiplexer = "rex";
  await general.post({ action: "general", version, values: { multiplexer: "rex" } });
  assert.deepEqual(general.terminals, ["rex"]);
  const first = fixture(true);
  first.state.values.multiplexer = "rex";
  await first.post(add);
  assert.deepEqual(first.terminals, ["rex"]);
});

test("discovered folders stay distinct from configured repos and add checks both versions", async () => {
  const { get, post, core, saves, writes } = fixture(true);
  const data = await get();
  assert.deepEqual(data.folders, [path]);
  assert.equal(data.exists, false);
  assert.match(data.service.off, /launchd/);
  assert.equal((await get("/api/settings/repo?path=/unknown")).ok, false);
  assert.deepEqual((await post({ action: "inspect", path, clone: false })).repo, repo);
  assert.equal((await post({ ...add, repoVersion: "old" })).stale, true);
  assert.equal(writes.length, 0);
  assert.equal((await post(add)).path, path);
  assert.deepEqual(writes, [{ repos: ["org/app=/h/app@main"], approver_login: "alice", approver_id: 42, multiplexer: "relay" }]);
  assert.deepEqual(saves, []);
  assert.equal(core.refreshed, true);
});

test("a cloned shared file is never silently overwritten, and a failed PR keeps its recovery link", async () => {
  const { post, repositories, saves } = fixture(true);
  const cloned = await post({ ...add, clone: true, repoVersion: undefined, values: { tracking: "off" } });
  assert.equal(cloned.path, path);
  assert.equal(saves.length, 0);
  repositories.save = async () => { throw Object.assign(new Error("secret"), { pr: "https://github.com/org/app/compare/main...branch" }); };
  const r = await post({ action: "repo", path, version: "r", values: { tracking: "off" }, share: true });
  assert.match(r.pr, /compare/);
  assert.doesNotMatch(r.error, /secret/);
});

test("missing software still allows local settings and errors never echo command output", async () => {
  const { get, post, A } = fixture();
  A.exec = async () => { throw Object.assign(new Error("secret"), { code: "ENOENT" }); };
  assert.equal((await get()).available, false);
  assert.equal((await post({ action: "repo", path, version: "r", share: false, values: { icon: "star" } })).ok, true);
  A.exec = async () => ({ code: 1, stdout: '{"error":"secret"}' });
  const result = await get();
  assert.equal(result.ok, false);
  assert.doesNotMatch(result.error, /secret/);
});

test("reject smuggled policy, IDs, versions and commands, resolve bot IDs and scope changes", async () => {
  const { post, writes } = fixture();
  for (const values of [{ release_rule: [] }, { repos: [] }, { approver_id: 2 }, { clone_root: "bad" }])
    assert.equal((await post({ action: "general", version, values })).ok, false);
  for (const data of [{ ...release, code: "123" }, { ...release, slug: "other/app" }, { ...release, values: { live_check: "x\ny" } }])
    assert.equal((await post(data)).ok, false);
  assert.equal((await post({ ...release, version: "old" })).stale, true);
  assert.deepEqual(writes, []);
  await post({ action: "general", version, values: { auto_approvers: [{ login: "alice", repos: [slug] }] } });
  assert.equal(writes[0].auto_approvers[0].id, 42);
  await post({ action: "checkout", ...info, version, role_prepare: "npm ci" });
  assert.deepEqual(writes[1], { role_prepare: ["org/b=make", "org/app=npm ci"] });
  assert.ok((await post({ action: "checkout", ...info, version, base: "next" })).location);
  assert.ok((await post({ action: "general", version, values: { clone_root: "/other" } })).location);
  assert.equal(writes.length, 2);
});

test("review every change on a separate origin, reject tampering, wrong codes, replay and stale forms", async () => {
  const { post, review, state, writes } = fixture();
  const { location } = await post(release);
  assert.match(location, /^http:\/\/localhost:3\/settings-review\?id=[\w-]+$/);
  const id = new URL(location).searchParams.get("id");
  const html = await review(location);
  assert.match(html, /org\/app/);
  assert.match(html, /automatic/i);
  assert.match(html, /Enter your code to authorize this change/);
  assert.match(html, /echo &lt;safe&gt;/);
  assert.doesNotMatch(html, /script|muster|live_check|by-itself/);
  await review(location, { id, code: "123", slug: "x/y" });
  assert.match(await review(location, { id, code: "no" }), /Incorrect/);
  assert.deepEqual(writes, []);
  assert.match(await review(location, { id, code: "123" }), /http-equiv="refresh"/);
  await review(location, { id, code: "123" });
  assert.deepEqual(writes, [{ release_rule: ["org/b=never", "org/app=by-itself"], live_check: ["org/app=echo <safe>"] }]);
  const next = (await post(release)).location;
  state.version = "new";
  await review(next, { id: new URL(next).searchParams.get("id"), code: "123" });
  assert.equal(writes.length, 1);
});

test("HTTP gate and script-free policy also cover settings", async (t) => {
  const { build, post } = fixture();
  const app = build();
  let server;
  try { server = await serve({ port: 0, app }); } catch (e) { if (e.syscall === "listen" && (e.code === "EPERM" || e.code === "EACCES")) return t.skip("no local port can be opened here (a sandbox); CI runs this test"); throw e; }
  t.after(() => server.close());
  const origin = "http://127.0.0.1:" + server.servers[0].address().port;
  const other = "http://127.0.0.1:" + server.release[0].address().port;
  const body = new URLSearchParams({ data: JSON.stringify(release) });
  assert.equal((await fetch(origin + "/settings", { method: "POST", body, headers: { origin: other } })).status, 403);
  const url = new URL((await post(release, app)).location);
  assert.equal((await fetch(origin + url.pathname + url.search)).status, 404);
  const page = await fetch(other + url.pathname + url.search);
  assert.equal(page.headers.get("content-security-policy"), RELEASE_CSP);
  assert.match(await page.text(), /type="password"/);
  assert.equal((await fetch(other + url.pathname, { method: "POST", body, headers: { origin } })).status, 403);
});

test("installed service validates, refuses unrelated forwards and restarts through the existing gate", async () => {
  const { get, post, build, A, calls } = fixture();
  const installed = ["node", "server", "--port", "8801", "--multiplexer", "relay"];
  let status = { TCP: { 8804: { HTTPS: true } }, Web: { "mac.ts.net:8804": { Handlers: { "/": { Proxy: "http://127.0.0.1:42" } } } } };
  const exec = A.exec;
  A.exec = async (cmd, args, opts) => {
    if (cmd === "plutil" && args[0] === "-extract") return { code: 0, stdout: JSON.stringify(installed) };
    if (cmd === "tailscale" && args[0] === "status") return { code: 0, stdout: JSON.stringify({ Self: { DNSName: "mac.ts.net." } }) };
    if (cmd === "tailscale" && args[1] === "status") return { code: 0, stdout: JSON.stringify(status) };
    if (args[0] === "restart") return { code: 1, stdout: "" };
    return exec(cmd, args, opts);
  };
  const update = makeUpdate({ exec: A.exec, launchd: true, wait: async () => {} });
  const app = build({ update, probePort: async () => {}, service: { port: 8801, multiplexer: "relay", allow: [], links: [], name: "" } });
  const previous = (await get(undefined, app)).service;
  const service = { ...previous, allow: ["me@example.com"], name: "mac.ts.net" };
  const save = (changes) => post({ action: "service", previous, service: { ...service, ...changes } }, app);
  for (const bad of [{ port: 65534 }, { links: [{ name: "x", url: "https://u:p@x" }] }, { allow: ["*"] }, {}]) assert.equal((await save(bad)).ok, false);
  assert.equal(calls.some(([cmd]) => cmd === "plutil" || cmd === "tailscale"), false);
  status = {};
  assert.equal((await save({ name: "other.ts.net" })).ok, false);
  assert.equal((await save({})).boot, update.state().boot);
  assert.equal(calls.filter(([cmd]) => cmd === "tailscale").length, 2);
  assert.ok(calls.some(([cmd, op]) => cmd === "plutil" && op === "-replace"));
  assert.equal((await post(release, app)).ok, false);
  while (update.running()) await new Promise((resolve) => setTimeout(resolve, 10));
  assert.equal(update.state().run.bad, true);
  assert.equal(calls.some((argv) => argv.some((arg) => arg.includes("restart relay"))), false);
  assert.ok((await post(release, app)).location);
});

test("empty checkout paths use the clone folder and need release review", async () => {
  const { post, review, state, writes, repositories } = fixture();
  state.values.repos = ["org/app=@main"];
  const { location } = await post({ action: "general", version, values: { clone_root: "/other" } });
  assert.deepEqual(writes, []);
  assert.match(await review(location), /\/other\/app/);
  repositories.inspect = async () => ({ ...info, path: "/other/app" });
  await review(location, { id: new URL(location).searchParams.get("id"), code: "123" });
  assert.deepEqual(writes, [{ clone_root: "/other" }]);
});

test("reject padded automatic rules before showing a misleading review", async () => {
  const { post, writes } = fixture();
  for (const key of ["release_rule", "merge_rule", "rollback_rule", "review_rule"]) {
    assert.equal((await post({ ...release, values: { [key]: " by-itself " } })).ok, false);
  }
  assert.deepEqual(writes, []);
});

test("a changed checkout identity blocks a reviewed checkout, base or clone folder change", async () => {
  for (const data of [release, { action: "checkout", slug, path: "/other/app" }, { action: "checkout", slug, base: "next" },
    { action: "general", values: { clone_root: "/other" } }]) {
    const { post, review, writes, repositories } = fixture();
    repositories.inspect = async ({ path }) => ({ ...info, path });
    const { location } = await post({ ...data, version });
    assert.ok(location);
    repositories.inspect = async ({ path }) => ({ ...info, path, slug: "org/other" });
    const page = await review(location, { id: new URL(location).searchParams.get("id"), code: "123" });
    assert.deepEqual(writes, []);
    assert.doesNotMatch(page, /http-equiv="refresh"/);
  }
});

test("release rules accept only the exact choices and blank clears", async () => {
  const { post, review, state } = fixture();
  for (const values of [{ release_rule: "\u0085by-itself" }, { release_rule: "unknown" }, { merge_rule: "never" },
    { rollback_rule: "never" }, { review_rule: "always" }, { review_rule: "by-itself" }, { live_check: "echo\u0090ok" }]) {
    assert.equal((await post({ ...release, values })).ok, false);
  }
  state.values.release_rule.push(slug + "=ask-me");
  for (const release_rule of ["", "never"]) assert.ok((await post({ ...release, values: { release_rule } })).location);
  for (const [review_rule, shown] of [["on-tap", "On my Merge tap"], ["never", "Never"]]) {
    const { location } = await post({ ...release, values: { review_rule } });
    assert.match(await review(location), new RegExp("Approve on the Merge tap · Not set → " + shown));
  }
});

test("reject parent components before clone folder expansion can collapse a symlink", async () => {
  const { post, writes } = fixture();
  for (const clone_root of ["/designated/alias/..", "~/alias/../checkout"]) {
    assert.equal((await post({ action: "general", version, values: { clone_root } })).ok, false);
  }
  assert.deepEqual(writes, []);
});

test("review recognizes the same checkout through a path alias and different GitHub capitalization", async (t) => {
  const { state, repositories, post, review, writes } = fixture();
  const dir = await mkdtemp(join(tmpdir(), "settings-checkout-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const alias = join(dir, "alias");
  await symlink(dir, alias);
  state.repos = [{ ...info, path: alias }];
  state.values.repos = [slug + "=" + alias + "@main"];
  repositories.inspect = async () => ({ ...info, slug: "Org/App", path: await realpath(dir) });
  const { location } = await post(release);
  await review(location, { id: new URL(location).searchParams.get("id"), code: "123" });
  assert.equal(writes.length, 1);
});

test("clearing a deploy branch also removes the explicit default hidden by Ask me", async () => {
  const { state, post, review, writes } = fixture();
  state.values.release_rule.push(slug + "=ask-me");
  const { location } = await post({ ...release, values: { deploy_branch: "" } });
  assert.match(await review(location), /Ask me → Not set/);
  await review(location, { id: new URL(location).searchParams.get("id"), code: "123" });
  assert.deepEqual(writes, [{ deploy_branch: [], release_rule: ["org/b=never"] }]);
});

test("checkout review cancels to the old path and returns to the saved one", async () => {
  const { post, review, repositories } = fixture();
  repositories.inspect = async ({ path }) => ({ ...info, path });
  const { location } = await post({ action: "checkout", slug, version, path: "/other/app" });
  assert.match(await review(location), /repo=%2Fh%2Fapp&amp;tab=branch/);
  const saved = await review(location, { id: new URL(location).searchParams.get("id"), code: "123" });
  assert.match(saved, /http-equiv="refresh"[^>]+repo=%2Fother%2Fapp&amp;tab=branch/);
});

test("a concurrent edit during setup reports both registration and recovery", async () => {
  const { post, repositories } = fixture(true);
  repositories.save = async () => { throw Object.assign(new Error("secret"), { publicMessage: "Check /tmp/previous.md." }); };
  const result = await post({ ...add, values: { mode: "auto" }, share: true });
  assert.match(result.error, /added to Home.*previous\.md/);
  assert.equal(result.path, path);
});

test("approving on the Merge tap without a bot login says what is missing", async () => {
  const { post, A } = fixture();
  const exec = A.exec;
  A.exec = async (cmd, args, o) => JSON.parse(o?.input ?? "{}").values ? { code: 1, stdout: '{"error":"muster: review_rule org/app=on-tap needs gh_config_dir"}' } : exec(cmd, args, o);
  assert.match((await post({ ...release, values: { review_rule: "on-tap" } })).error, /bot login/);
});
