import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";

const PLAN = "# Plan\n\n## Task 1\n**First <b>thing</b>**\n\n## Task 2\n**Second thing**\n";
const FILES = { "/w/feat-x/docs/decisions/x.md": "# The design\n\n<script>alert(1)</script>", "/w/feat-x/docs/plans/x.md": PLAN };
// The seeded track /w/feat-x with a design, a plan, a draft pull request #12 that closes #7, and an agent. run: an engine run on its branch.
const setup = ({ run = null, request = null, agents = [], up = true } = {}) => {
  const f = fakeCore({ readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); }, agents: () => agents, up: () => up }, (cmd, args) =>
    cmd === "git" ? { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd <i>it</i>\n" } : cmd === "muster" ? { code: 0, stdout: "Merged." }
      : args[0] === "pr" ? { code: 0, stdout: '{"body":"About **it**"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  seed(f);
  const d = f.core.repos[0].data;
  d.docs["/w/feat-x"] = { design: "docs/decisions/x.md", plan: "docs/plans/x.md", designText: "" };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  const files = f.store.get("forge.muster.").files;
  if (run) files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", ...run });
  if (request) files.requests.push({ id: "rq9", kind: "build", backend: "files", run_card: "c9", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" });
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const GET = (path, q = {}) => rq({ path, query: new URLSearchParams(q) });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const at = { repo: "/r/forge", path: "/w/feat-x" }, from = { repo: "/r/forge", track: "/w/feat-x", tab: "plan" };
const back = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan";

test("a track row links to its page; a draft row and a run with no worktree do not", async () => {
  const b = (await setup().app(GET("/"))).body;
  assert.ok(b.includes('<a href="/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x" class="t">Feature x</a>'));
  assert.equal(b.split('href="/track?').length, 2);
});

test("the page shows the design, the agents and the commits, and escapes them", async () => {
  const { app } = setup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] });
  const r = await app(GET("/track", at)), b = r.body;
  assert.equal(r.status, 200);
  for (const s of ["<h1>The design</h1>", "&lt;script&gt;", "forge · feat/x", "t3", "a1b2c3d", "Add &lt;i&gt;it&lt;/i&gt;", "2 hours ago", "Plan 1/2", "PR #12 (draft)", "Issues (1)", 'action="/pause"', 'action="/next"']) assert.ok(b.includes(s), s);
  assert.ok(!b.includes("<script"));
  assert.ok(b.includes('http-equiv="refresh" content="60;url=/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x&amp;tab=design&amp;auto=1"'));
});

test("each tab shows its own part, and an unknown tab is the design", async () => {
  const { app } = setup(), tab = async (t) => (await app(GET("/track", { ...at, tab: t }))).body;
  const plan = await tab("plan");
  for (const s of ["✓ T1", "First &lt;b&gt;thing&lt;/b&gt;", "○ T2", "<h1>Plan</h1>"]) assert.ok(plan.includes(s), s);
  assert.ok((await tab("pr")).includes("About <strong>it</strong>"));
  assert.ok((await tab("issues")).includes('href="https://github.com/o/forge/issues/7"'));
  assert.ok((await tab("nope")).includes("<h1>The design</h1>"));
});

test("a path that is no track of the server reads nothing and goes Home", async () => {
  const { f, app } = setup();
  const r = await app(GET("/track", { repo: "/r/forge", path: "/etc" }));
  assert.equal(r.status, 303); assert.equal(r.headers.location, "/?repo=%2Fr%2Fforge");
  assert.equal(f.calls.length, 0);
  assert.ok((await app(GET("/"))).body.includes("That track is gone"));
});

test("a missing file says so", async () => {
  const { f, app } = setup();
  f.core.repos[0].data.docs["/w/feat-x"] = { design: null, plan: "docs/plans/gone.md", designText: "" };
  assert.ok((await app(GET("/track", at))).body.includes("no design on this branch yet"));
  assert.ok((await app(GET("/track", { ...at, tab: "plan" }))).body.includes("can&#39;t read docs/plans/gone.md"));
});

test("Pause starts the pause skill in the worktree once, and comes back to the page", async () => {
  const { f, app } = setup();
  const r = await app(POST("/pause", from));
  assert.equal(r.headers.location, back);
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/w/feat-x"); assert.equal(f.opened[0].task, "/forge:pause");
  const b = (await app(GET("/track", at))).body;
  assert.ok(b.includes("Agent started in /w/feat-x")); assert.ok(!b.includes('action="/pause"'));
  await app(POST("/pause", from));
  assert.equal(f.opened.length, 1);
});

test("Pause is refused for an unknown path, with no multiplexer, and while a run owns the worktree", async () => {
  for (const [opts, track] of [[{}, "/etc"], [{ up: false }, "/w/feat-x"], [{ run: { state: "working" } }, "/w/feat-x"]]) {
    const { f, app } = setup(opts);
    assert.ok(!((await app(GET("/track", { repo: "/r/forge", path: track }))).body ?? "").includes('action="/pause"'));
    await app(POST("/pause", { ...from, track }));
    assert.equal(f.opened.length, 0);
  }
});

test("a request is answered on the page: its confirm page, Cancel and the answer all come back to it", async () => {
  const { f, app } = setup({ run: {}, request: true });
  const b = (await app(GET("/track", { ...at, tab: "plan" }))).body;
  assert.ok(b.includes('name="id" value="rq9"><input type="hidden" name="repo" value="/r/forge"><input type="hidden" name="track" value="/w/feat-x"><input type="hidden" name="tab" value="plan">'));
  assert.ok(!b.includes('http-equiv="refresh"')); // it has a note field
  const c = await app(POST("/answer", { ...from, id: "rq9", pick: "Merge" }));
  assert.equal(c.status, 200);
  assert.ok(c.body.includes('name="track" value="/w/feat-x"')); assert.ok(c.body.includes(`href="${back.replace(/&/g, "&amp;")}"`));
  const yes = /name="confirmed" value="([^"]+)"/.exec(c.body)[1];
  assert.equal((await app(POST("/answer", { ...from, id: "rq9", pick: "Merge", confirmed: yes }))).headers.location, back);
  assert.equal(f.calls.filter((x) => x.cmd === "muster").length, 1);
});

test("a step from the page comes back to it, and a line waits for the page that is read", async () => {
  const { f, app } = setup();
  const r = await app(POST("/next", { ...from, key: "t::/w/feat-x", step: "Nope" }));
  assert.equal(r.headers.location, back); assert.equal(f.opened.length, 0);
  assert.ok(!(await app(GET("/track", { ...at, frame: "1" }))).body.includes("This row changed"));
  assert.ok((await app(GET("/track", at))).body.includes("This row changed"));
});

test("when a tap ends the track, Home shows what the tap did", async () => {
  const { f, app } = setup();
  await app(POST("/pause", from));
  f.core.repos[0].data.worktrees.pop();
  await app(GET("/track", at));
  const b = (await app(GET("/"))).body;
  assert.ok(b.includes("Agent started in /w/feat-x")); assert.ok(!b.includes("That track is gone"));
});
