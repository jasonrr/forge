import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";

const setup = (over = {}, run) => {
  const f = fakeCore({}, run ?? ((cmd) => (cmd === "muster" ? { code: 0, stdout: "Allowed." } : {})));
  seed(f);
  const files = f.store.get("forge.muster.").files;
  files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "asking", actor: "human", why: "the agent asks you to approve: Bash: touch <x>", reply: false, approve: { text: "Bash: touch <x>", id: "s1" },
    state: "running", title: "Full access run", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main", ...over });
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const home = async (app) => JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body);
const askOf = async (app) => (await home(app)).lanes.flatMap((l) => l.rows).find((r) => r.key.startsWith("run::f1"))?.ask;
const said = async (app) => (await home(app)).toasts.map((t) => `${t.title} ${t.text}`).join("\n"); // each message is given once
const musters = (f) => f.calls.filter((c) => c.cmd === "muster" && c.args[0] === "approve");


test("a run with an approval shows Allow and Deny under its row; one without shows none", async () => {
  const a = setup();
  assert.deepEqual(await askOf(a.app), { approve: { card: "f1", id: "s1", text: "Bash: touch <x>" } }); // its card and expect id; no reply form
  const n = setup({ approve: null });
  assert.ok(!(await askOf(n.app))?.approve);
});

test("POST /approve runs muster approve, redirects, and the next page shows the output", async () => {
  const { f, app } = setup();
  const r = await app(POST("/approve", "card=f1&expect=s1&act=allow&message=ignored"));
  assert.equal(r.status, 303);
  assert.equal(r.headers.location, "/");
  assert.deepEqual(musters(f).map((m) => m.args), [["approve", "f1", "--expect=s1", "--allow"]]);
  assert.ok((await said(app)).includes("Allowed."));
});

test("Deny sends the reason; a form with no act sends nothing", async () => {
  const { f, app } = setup();
  await app(POST("/approve", "card=f1&expect=s1&act=deny&message=use mv"));
  assert.deepEqual(musters(f).map((m) => m.args), [["approve", "f1", "--expect=s1", "--deny", "--message=use mv"]]);
  const b = setup();
  await b.app(POST("/approve", "card=f1&expect=s1"));
  assert.equal(musters(b.f).length, 0);
});

test("a page drawn for another command sends nothing and says so", async () => {
  const { f, app } = setup();
  const r = await app(POST("/approve", "card=f1&expect=s0&act=allow"));
  assert.equal(musters(f).length, 0);
  assert.ok(((r.body ?? "") + (await said(app))).includes("The agent asks for another command now. Look again before you answer."));
});

test("an approval that is gone runs nothing and says so", async () => {
  const { f, app } = setup({ approve: null });
  const r = await app(POST("/approve", "card=f1&expect=s1&act=allow"));
  assert.equal(musters(f).length, 0);
  assert.ok(r.status === 303 || r.status === 200);
  assert.ok(((r.body ?? "") + (await said(app))).includes("That approval is gone. Nothing was sent."));
});
