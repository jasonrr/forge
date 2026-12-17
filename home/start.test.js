import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp, actOf } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { REFUSED } from "./model.js";

const here = { root: "/r/forge", on: null };
const setup = (over = {}, run) => {
  const f = fakeCore(over, run);
  seed(f);
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const GET = (path, q = {}) => rq({ path, query: new URLSearchParams(q) });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const rowsOf = (f) => f.core.homeLanes(here).lanes.flatMap((lane) => lane.rows.map((row) => ({ lane, row })));
const find = (f, key) => rowsOf(f).find((x) => x.row.key === key);
const act = (f, key, opts = {}) => { const { lane, row } = find(f, key); return actOf(lane, row, { here, up: true, ...opts }); };
const page = async (app) => (await app(rq())).body;
const scratch = { repo: "/r/forge", from: "scratch", title: "Fix the thing", way: "full-access", mode: "auto", agent: "codex" };
const LOOP = "build-model: opus\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\n";
const withLoop = (text, run = () => ({})) => (cmd, args, opts) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: text } : run(cmd, args, opts));
const gitOk = (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : {});

test("actOf gives each row its step", () => {
  const { f } = setup();
  assert.deepEqual(act(f, "backlog:#7"), { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" });
  assert.equal(act(f, "backlog:#7", { up: false }), null);
  assert.equal(act(f, "run::c1:/r/forge"), null);
  assert.equal(act(f, "run::c2:/r/forge"), null);
  assert.deepEqual(act(f, "t::/w/feat-x"), { label: "Start", post: "/next", fields: { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" } });
  assert.deepEqual(act(f, "draft::/r/forge:web-home"), { label: "Plan", href: "/start?repo=%2Fr%2Fforge&draft=web-home" });
  assert.deepEqual(act(f, "t::/w/feat-x", { started: (k) => k === "track:/w/feat-x" }), { label: "Started", done: true });
  const g = setup({ agents: () => [{ address: "t1", status: "working", key: "claude", cwd: "/w/feat-x" }] }).f;
  assert.equal(act(g, "t::/w/feat-x"), null);
});

test("GET / draws the steps and Start work", async () => {
  const { app } = setup();
  const b = await page(app);
  assert.ok(b.includes("/start?repo=%2Fr%2Fforge&amp;issue=7"));
  assert.ok(b.includes('action="/next"'));
  assert.ok(b.includes('href="/start?repo=%2Fr%2Fforge" class="btn primary">'));
});

test("POST /next starts the track's agent once", async () => {
  const { f, app } = setup();
  const r = await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.equal(r.status, 303);
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/w/feat-x");
  assert.deepEqual(f.opened[0].argv, ["claude"]);
  assert.equal(f.opened[0].task, "/forge:start");
  assert.ok((await page(app)).includes("Agent started in /w/feat-x"));
  seed(f);
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.equal(f.opened.length, 1);
});

test("POST /next with an unknown key starts nothing", async () => {
  const { f, app } = setup();
  await app(POST("/next", { key: "t::/nope", repo: "/r/forge" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await page(app)).includes("That row has no step to start now."));
});

test("POST /next says why an agent did not start", async () => {
  const { app } = setup({ openAgent: async () => { throw new Error("no window"); } });
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.ok((await page(app)).includes("The agent did not start: no window"));
});

test("GET /start asks both questions", async () => {
  const { f, app } = setup();
  const r = await app(GET("/start", { repo: "/r/forge" }));
  assert.equal(r.status, 200);
  for (const s of ["Where does it work?", "How much may it decide without you?", 'value="sandboxed"', "Seven", 'value="codex"']) assert.ok(r.body.includes(s), s);
  f.store.delete("forge.muster.");
  assert.ok(!(await app(GET("/start", { repo: "/r/forge" }))).body.includes('value="sandboxed"'));
});

test("GET /start asks which repository", async () => {
  const { f, app } = setup();
  f.core.repos.push({ ...f.core.repos[0], root: "/r/other" });
  const b = (await app(GET("/start", { repo: "/not/known" }))).body;
  assert.ok(b.includes("Start work in…"));
  assert.ok(b.includes('href="/start?repo=%2Fr%2Fother"'));
});

test("POST /start from scratch makes a worktree and opens the agent", async () => {
  const { f, app } = setup({}, gitOk);
  const r = await app(POST("/start", scratch));
  assert.equal(r.status, 303);
  assert.ok(f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree") && c.args.includes("add")));
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/home/u/.herdr/worktrees/forge/feat-fix-the-thing");
  assert.deepEqual(f.opened[0].argv, ["codex", "--no-daemon", "--dangerously-bypass-approvals-and-sandbox"]);
  assert.equal(f.opened[0].task, "$forge:start Fix the thing\n\n--mode auto --build-with full-access");
  assert.ok((await page(app)).includes("Agent started in /home/u/.herdr/worktrees/forge/feat-fix-the-thing"));
});

test("POST /start with no title starts nothing", async () => {
  const { f, app } = setup();
  await app(POST("/start", { ...scratch, title: "" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await page(app)).includes("Pick an issue or type a title."));
});

test("POST /start refuses Sandboxed where no run can start", async () => {
  const { f, app } = setup();
  f.store.delete("forge.muster.");
  await app(POST("/start", { ...scratch, way: "sandboxed" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await page(app)).includes(REFUSED));
});

test("POST /start Sandboxed opens the agent in the main checkout", async () => {
  const { f, app } = setup();
  await app(POST("/start", { ...scratch, way: "sandboxed", agent: "claude" }));
  assert.ok(!f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree")));
  assert.equal(f.opened[0].folder, "/r/forge");
  assert.ok(f.opened[0].task.includes("--sandboxed --agent claude"));
});

test("a draft: GET /start names it, POST /start plans it", async () => {
  const { f, app } = setup();
  const b = (await app(GET("/start", { repo: "/r/forge", draft: "web-home" }))).body;
  assert.ok(b.includes("Web home"));
  assert.ok(b.includes("It starts from the approved design docs/decisions/2026-12-06-web-home.md."));
  await app(POST("/start", { repo: "/r/forge", draft: "web-home", way: "full-access", mode: "ask", agent: "claude" }));
  assert.equal(f.opened[0].folder, "/r/forge");
  assert.equal(f.opened[0].task, "/forge:plan docs/decisions/2026-12-06-web-home.md --mode ask --build-with full-access");
});

test("an issue: POST /start reads it from GitHub", async () => {
  const issues = [{ number: 7, title: "Seven", body: "", url: "https://github.com/o/forge/issues/7", labels: [], author: { login: "u" }, createdAt: "2026-12-01T00:00:00Z" }];
  const { f, app } = setup({}, (cmd) => (cmd === "gh" ? { code: 0, stdout: JSON.stringify(issues) } : {}));
  const form = { repo: "/r/forge", from: "issue", issue: "7", way: "sandboxed", mode: "ask", agent: "claude" };
  await app(POST("/start", form));
  assert.equal(f.opened[0].task, "/forge:start #7 --mode ask --sandboxed --agent claude");
  const g = setup();
  await g.app(POST("/start", form));
  assert.equal(g.f.opened.length, 0);
  assert.ok((await page(g.app)).includes("gh unavailable"));
});

test("two starts at once open one agent", async () => {
  let open; const gate = new Promise((r) => { open = r; });
  const { f, app } = setup({}, async (cmd, args) => { if (cmd === "git" && args.includes("fetch")) await gate; return gitOk(cmd, args); });
  const first = app(POST("/start", scratch));
  await new Promise((r) => setImmediate(r));
  const second = await app(POST("/start", scratch));
  assert.equal(second.status, 303);
  open();
  await first;
  assert.equal(f.opened.length, 1);
});

// #349: the Next form carries the step it showed; a tap acts only when the row still shows that step.
test("POST /next refuses when the row now shows another step", async () => {
  const { f, app } = setup();
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Remove worktree" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await page(app)).includes("This row changed. It now shows “Start”. Nothing ran."));
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge" }));
  assert.equal(f.opened.length, 0);
});

test("Remove worktree is a nokey button; Start is not", async () => {
  const { f, app } = setup();
  assert.ok((await page(app)).includes('<button class="nokey">Start</button>') === false);
  const g = setup(), at = new Date().toISOString();
  g.f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: at, updatedAt: at, body: "" }];
  assert.ok((await page(g.app)).includes('<button class="nokey">Remove worktree</button>'));
});

test("Remove worktree starts its agent on haiku; another step names no model", async () => {
  const { f, app } = setup();
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.deepEqual(f.opened[0].argv, ["claude"]);
  const g = setup(), at = new Date().toISOString();
  g.f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: at, updatedAt: at, body: "" }];
  await g.app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Remove worktree" }));
  assert.deepEqual(g.f.opened[0].argv, ["claude", "--model", "haiku"]); assert.equal(g.f.opened[0].folder, "/r/forge");
  const remove = { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Remove worktree" };
  for (const [pick, argv] of [["claude:opus", ["claude", "--model", "opus"]], ["claude:", ["claude", "--model", "haiku"]]]) {
    const h = setup(), t = new Date().toISOString();
    h.f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: t, updatedAt: t, body: "" }];
    await h.app(POST("/next", { ...remove, pick }));
    assert.deepEqual(h.f.opened[0].argv, argv, pick);
  }
});

// #351: a From-scratch start is guarded for one minute by its title, as an issue or a draft start is.
test("two From-scratch starts with the same title start one worktree", async () => {
  const { f, app } = setup({}, gitOk);
  await app(POST("/start", scratch));
  seed(f);
  await app(POST("/start", { ...scratch, title: " Fix the thing " }));
  assert.equal(f.opened.length, 1);
  assert.equal(f.calls.filter((c) => c.cmd === "git" && c.args.includes("worktree") && c.args.includes("add")).length, 1);
  assert.ok((await page(app)).includes("That was started already."));
});

// #423: a start that fails comes back with everything the person typed and picked.
const noWindow = { openAgent: async () => { throw new Error("no window"); } };
const typed = { repo: "/r/forge", from: "scratch", title: 'Fix <the> "thing"', brief: "\nLine one\nLine & </textarea>", also: "on", way: "sandboxed", mode: "yolo", agent: "codex", custom: "1", "model.codex": "haiku" };
const keepsAll = (b) => {
  assert.ok(b.includes("no window"));
  for (const s of ['name="from" id="from-scratch" value="scratch" checked', 'name="title" value="Fix &lt;the&gt; &quot;thing&quot;"', 'name="also" checked',
    'name="way" value="sandboxed" checked', 'name="mode" value="yolo" checked', 'value="codex" checked', 'name="custom" value="1" checked', 'name="model.codex" value="haiku" checked']) assert.ok(b.includes(s), s);
};

test("a failed start keeps the tab, the text and every choice", async () => {
  const { app } = setup(noWindow, withLoop(LOOP));
  const r = await app(POST("/start", typed));
  assert.equal(r.status, 303);
  const b = (await app(rq({ path: "/start", query: new URL(r.headers.location, "http://x").searchParams }))).body;
  keepsAll(b);
  assert.ok(b.includes('rows="5">\n\nLine one\nLine &amp; &lt;/textarea&gt;</textarea>')); // a browser drops the first line break after the tag
});

test("a failed start with a brief too long for an address answers with the form itself", async () => {
  const { app } = setup(noWindow, withLoop(LOOP));
  const brief = "é".repeat(5000), r = await app(POST("/start", { ...typed, brief }));
  assert.equal(r.status, 200);
  keepsAll(r.body);
  assert.ok(r.body.includes(brief));
  assert.ok(!(await page(app)).includes("no window")); // the form showed the line
});

test("GET /start: a value that is no choice gives the default", async () => {
  const { app } = setup();
  const b = (await app(GET("/start", { repo: "/r/forge", way: "x", mode: "x", agent: "x" }))).body;
  for (const s of ['name="way" value="full-access" checked', 'name="mode" value="ask" checked', 'value="claude" checked']) assert.ok(b.includes(s), s);
  const m = (await setup({}, withLoop(LOOP)).app(GET("/start", { repo: "/r/forge", "model.codex": "x" }))).body;
  assert.ok(m.includes('name="model.codex" value="opus" checked'));
});

test("GET /start draws the picked issue when it is past the first 50", async () => {
  const { f, app } = setup();
  const one = f.store.get(f.core.issuesKey(null, "/r/forge")).data[0];
  f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 60 }, (_, i) => ({ ...one, number: i + 1 })) });
  const b = (await app(GET("/start", { repo: "/r/forge", from: "issue", issue: "60" }))).body;
  assert.ok(b.includes('name="issue" value="60" checked'));
  assert.equal(b.split('name="issue"').length - 1, 51);
});

test("Where and How much are segments, each with one hint that the picked segment shows", async () => {
  const { app } = setup();
  const b = (await app(GET("/start", { repo: "/r/forge", from: "scratch" }))).body;
  assert.ok(b.includes('<div class="seg"><label><input type="radio" name="way" value="full-access" checked><span>Full access</span></label>'));
  assert.ok(b.includes('<div class="seg"><label><input type="radio" name="mode" value="ask" checked><span>Ask</span></label>'));
  assert.ok(b.includes('<p class="seg-hint" data-for="yolo">It also merges when the tests and the review pass.</p>'));
  assert.ok(b.includes('.seg:has(input[value="yolo"]:checked) ~ .seg-hint[data-for="yolo"]{display:block}'));
  assert.ok(!b.includes('class="lb"'));
  assert.ok(b.includes('<button class="primary">Start</button>'));
  const c = setup({}, withLoop(LOOP));
  const d = (await c.app(GET("/start", { repo: "/r/forge", from: "scratch" }))).body;
  for (const s of ['<input type="radio" name="agent" value="claude" checked>', 'name="custom" value="" checked', 'name="model.claude" value="opus" checked', 'name="model.codex" value="opus" checked', "gpt-6.2-sol"]) assert.ok(d.includes(s), s);
  assert.ok(!d.includes('<details class="menu">'));
});

test("an agent kind with no models line shows the reason", async () => {
  const { app } = setup({}, withLoop("build-model: opus\n"));
  const b = (await app(GET("/start", { repo: "/r/forge", from: "scratch" }))).body;
  assert.ok(!b.includes('name="model.codex"'));
  assert.ok(b.includes("Codex has no codex-models line in .claude/dev-loop.md. It starts with its own model."));
});

test("a draft shows why a Sandboxed run takes no model", async () => {
  const { app } = setup();
  const line = "A Sandboxed run from a draft uses the engine's model.";
  assert.ok((await app(GET("/start", { repo: "/r/forge", draft: "web-home" }))).body.includes(line));
  assert.ok(!(await app(GET("/start", { repo: "/r/forge" }))).body.includes("A Sandboxed run from a draft"));
});

test("a Sandboxed start from a draft sends no model to muster launch", async () => {
  const { f, app } = setup({}, withLoop(LOOP, (cmd, args) => (cmd === "muster" ? { code: 0, stdout: JSON.stringify({ worktree: "/w/web-home" }) } : gitOk(cmd, args))));
  await app(POST("/start", { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "ask", agent: "claude", custom: "1", "model.claude": "sonnet" }));
  const launch = f.calls.find((c) => c.args?.includes("launch"));
  assert.ok(launch, JSON.stringify(f.calls.map((c) => [c.cmd, c.args])));
  assert.ok(!launch.args.some((a) => /model/.test(a)));
});

test("POST /start passes the picked model name, or none for Default", async () => {
  const argv = async (form) => { const { f, app } = setup({}, withLoop(LOOP, gitOk)); await app(POST("/start", { ...scratch, ...form })); return f.opened[0]?.argv; };
  assert.deepEqual(await argv({ agent: "claude", custom: "1", "model.claude": "sonnet" }), ["claude", "--model", "sonnet"]);
  assert.deepEqual((await argv({ agent: "codex", custom: "1", "model.codex": "opus" })).slice(-2), ["--model", "gpt-6.2-sol"]);
  assert.deepEqual(await argv({ agent: "claude", custom: "", "model.claude": "sonnet" }), ["claude"]);
  const { f, app } = setup({}, withLoop(LOOP, gitOk));
  const r = await app(POST("/start", { ...scratch, agent: "claude", custom: "1", "model.claude": "gpt-9" }));
  assert.equal(f.opened.length, 0);
  const b = (await app(rq({ path: "/start", query: new URL(r.headers.location, "http://x").searchParams }))).body;
  assert.ok(b.includes("Claude Code has no model gpt-9."));
  assert.ok(b.includes('name="custom" value="1" checked'));
});

test("POST /next starts the agent kind and model the person picked, and the default for none", async () => {
  const argvOf = async (extra) => {
    const { f, app } = setup({}, withLoop("codex-models: haiku=gpt-6-luna\n"));
    const r = await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start", ...extra }));
    return { argv: f.opened[0]?.argv, n: f.opened.length, body: r.body ?? "" };
  };
  const plain = await argvOf({});
  assert.deepEqual(plain.argv, ["claude"]);
  const h = await argvOf({ pick: "codex:haiku" });
  assert.equal(h.argv[0], "codex"); assert.deepEqual(h.argv.slice(-2), ["--model", "gpt-6-luna"]);
  const d = await argvOf({ pick: "codex:" });
  assert.equal(d.argv[0], "codex"); assert.ok(!d.argv.includes("--model"));
  for (const pick of ["codex:fable", "nope:"]) {
    const { f, app } = setup({}, withLoop("codex-models: haiku=gpt-6-luna\n"));
    await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start", pick }));
    assert.equal(f.opened.length, 0, pick);
    assert.ok((await page(app)).includes("That agent or model is not offered. Try again."), pick);
  }
});

test("GET / puts the agent kind and model menu in the step's form only, and keeps the reload tag", async () => {
  const { f, app } = setup({}, withLoop("codex-models: haiku=gpt-6-luna\n"));
  f.store.get("forge.muster.").files.requests = []; // an answer form has a text field, which holds the tag back by itself
  const b = await page(app), form = (a) => b.match(new RegExp(`<form[^>]*action="${a}".*?</form>`, "s"))?.[0] ?? "";
  const n = form("/next");
  for (const s of ['<details class="menu pick">', '<button name="pick" value="claude:">Default</button>', 'value="claude:opus"', 'value="codex:haiku"', "gpt-6-luna"]) assert.ok(n.includes(s), s);
  assert.ok(!n.includes('type="radio"'));
  for (const a of ["/refresh", "/archive", "/retry", "/focus"]) assert.ok(!form(a).includes("menu pick"), a);
  assert.ok(b.includes('name="forge-refresh"'));
});

test("with one installed agent kind the menu still offers its models", async () => {
  const { f, app } = setup();
  f.store.set("forge.agents", { "": [{ key: "claude", name: "Claude Code", run: ["claude"], installed: true }] });
  const b = await page(app);
  assert.ok(b.includes('<details class="menu pick">') && b.includes('value="claude:haiku"'));
});
