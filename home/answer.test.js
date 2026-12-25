import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { reqOf, confirmPage } from "./page.js";
import { fakeCore, seed } from "./fake.js";
import { RELEASE_ELSEWHERE, RELEASE_ONLY } from "./model.js";

const setup = (run) => {
  const f = fakeCore({}, run ?? ((cmd) => (cmd === "muster" ? { code: 0, stdout: "Merged." } : {})));
  const s = seed(f);
  return { f, ...s, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};
const APP = "http://127.0.0.1:8801", REL = "http://127.0.0.1:8803";
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, release: false, other: REL, ...over });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
// The same request as it comes in on the release origin: the app origin is the other one.
const R = (req) => ({ ...req, release: true, other: APP });
const GET = (path, q) => rq({ path, query: new URLSearchParams(q) });
const musters = (f) => f.calls.filter((c) => c.cmd === "muster");
const setReq = (f, other) => { f.store.get("forge.muster.").files.requests = [other]; };
const home = async (app, q = "repo=/r/forge") => JSON.parse((await app(GET("/api/home", q))).body);
const rows = (d) => d.lanes.flatMap((l) => l.rows);
const asks = async (app) => rows(await home(app)).flatMap((r) => r.ask?.requests ?? []);
const acts = async (app, post) => rows(await home(app)).flatMap((r) => r.acts).filter((a) => a.post === post);
const said = async (app) => (await home(app)).toasts.map((t) => `${t.title} ${t.text}`).join("\n"); // each message is given once

test("GET /api/home gives the request escaped, with its choices and its note field", async () => {
  const { app } = setup();
  const [q] = await asks(app);
  assert.ok(q.questions[0].html.includes("Merge &lt;b&gt;it&lt;/b&gt;?"));
  assert.deepEqual([q.id, q.questions[0].choices.map((c) => c.label), q.typed !== null], ["rq1", ["Merge", "Send back"], true]);
});

test("a merge asks first, then runs once", async () => {
  const { f, app } = setup();
  const r = await app(POST("/answer", "id=rq1&pick=Merge"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Merge now, as it stands? Nothing is deployed."));
  assert.equal(musters(f).length, 0);
  const r2 = await app(POST("/answer", hidden(r.body, "/answer")));
  assert.equal(r2.status, 303);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", "--choice=Merge"]]);
  assert.ok((await said(app)).includes("Merged."));
});

test("two answers at once run one", async () => {
  let release;
  const gate = new Promise((r) => { release = r; });
  const { f, app } = setup(async (cmd) => { if (cmd === "muster") { await gate; return { code: 0, stdout: "ok" }; } return {}; });
  const p1 = app(POST("/answer", "id=rq1&pick=Send back"));
  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
  const r2 = await app(POST("/answer", "id=rq1&pick=Send back"));
  assert.equal(r2.status, 303);
  release();
  await p1;
  assert.equal(musters(f).length, 1);
});

test("a choice with no confirm text runs at once", async () => {
  const { f, app } = setup();
  assert.equal((await app(POST("/answer", "id=rq1&pick=Send back"))).status, 303);
  assert.equal(musters(f).length, 1);
});

test("a pick that is not a choice runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/answer", "id=rq1&pick=Nope"));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes("That choice is not one of this request's."));
});

test("an unknown id runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/answer", "id=zz"));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes("That request is gone"));
});

test("a permission is allowed or denied", async () => {
  const { f, app } = setup();
  setReq(f, { id: "rq2", kind: "permission", backend: "files", questions: [{ text: "Run it?" }], choices: [[]], card: { command: "rm x", why: "cleanup" } });
  const permission = reqOf(f.core.musterOf(null).requests[0]).permission;
  assert.deepEqual(permission, { command: "rm x", why: "cleanup" });
  await app(POST("/answer", "id=rq2&act=deny&message=no"));
  await app(POST("/answer", "id=rq2&act=allow"));
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq2", "--deny", "--message=no"], ["decisions", "answer", "rq2", "--allow"]]);
});

test("an empty note runs nothing", async () => {
  const { f, app } = setup();
  await app(POST("/answer", "id=rq1&text="));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes("Type a note first."));
});

test("Done on a Make it live row: confirmed first, then muster activated --unverified with the run's id", async () => {
  const { f, app } = setup();
  const e = f.store.get("forge.muster.");
  e.files.problems = [{ backend: "files", card: "t_m:activation", kind: "needs_input", text: "Merged; activation not verified.", title: "Activate · x (PR #1)", at: 0, run: "t_m" },
    { backend: "files", card: "start", kind: null, text: "failed", title: "START FAILED", at: 0, run: null }];
  assert.equal((await acts(app, "/activated")).length, 1); // the other problem row has no button
  const r = await app(POST("/activated", "card=t_m:activation"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Mark this change as done?") && r.body.includes("Activate · x (PR #1)"));
  assert.equal(musters(f).length, 0);
  await app(POST("/activated", "card=t_m:activation&confirmed=1")); // not the token of the row as it is
  assert.equal(musters(f).length, 0);
  const yes = hidden(r.body, "/activated");
  e.files.problems[0].text = "Merged; activation not verified. A later merge."; // the same run merged again: the yes was for the older text
  await app(rq({ method: "POST", path: "/activated", form: yes }));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes("That row changed."));
  e.files.problems[0].text = "Merged; activation not verified.";
  await app(rq({ method: "POST", path: "/activated", form: yes }));
  const calls = musters(f);
  assert.deepEqual(calls.map((c) => c.args), [["activated", "t_m", "--evidence", "/dev/stdin", "--unverified"]]);
  assert.match(calls[0].opts.input, /not checked/);
  for (const card of ["start", "nope"]) await app(POST("/activated", `card=${card}&confirmed=${yes.get("confirmed")}`));
  assert.equal(musters(f).length, 1);
});

test("Archive: only the blocked run without a request, confirmed first", async () => {
  const { f, app } = setup();
  assert.equal((await acts(app, "/archive")).length, 1);
  const r = await app(POST("/archive", "card=c2"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Archive this run?"));
  assert.equal(musters(f).length, 0);
  await app(POST("/archive", "card=c2&confirmed=1"));
  assert.deepEqual(musters(f).map((c) => c.args), [["archive", "c2"]]);
  for (const card of ["c1", "nope"]) await app(POST("/archive", `card=${card}&confirmed=1`));
  assert.equal(musters(f).length, 1);
});

const launchFailed = (f) => { const e = f.store.get("forge.muster."); e.files.runs = e.files.runs.map((r) => (r.card === "c2" ? { ...r, runState: "launch-failed", actor: "human", why: "the launch failed: recover it or archive it" } : r)); }; // the store holds slim rows (musterEntry): runState, not run_state

test("Try again: only on a run whose launch failed, one tap, no confirm, and its line is a toast", async () => {
  const { f, app } = setup((cmd) => (cmd === "muster" ? { code: 0, stdout: "{}" } : {}));
  assert.equal((await acts(app, "/retry")).length, 0); // the seeded blocked run has no run_state: no button
  launchFailed(f);
  const row = rows(await home(app)).find((r) => r.key === "run::c2:/r/forge");
  assert.equal(row.acts.filter((a) => a.post === "/retry").length, 1);
  assert.deepEqual(row.acts.map((a) => a.label), ["Try again", "Archive"]); // Try again stands before Archive
  const r = await app(POST("/retry", "card=c2&repo=%2Fr%2Fforge"));
  assert.equal(r.headers.location, "/?repo=%2Fr%2Fforge");
  assert.deepEqual(musters(f).map((c) => c.args), [["recover", "c2", "--background"]]);
  assert.ok((await said(app)).includes("The launch is being tried again. Home will show its outcome."));
  for (const card of ["c1", "nope"]) await app(POST("/retry", `card=${card}&repo=%2Fr%2Fforge`));
  assert.equal(musters(f).length, 1);
});

test("Try again: other taps are not refused while a launch runs, and a second tap on the same run starts nothing", async () => {
  let release;
  const gate = new Promise((r) => { release = r; });
  const { f, app } = setup((cmd, args) => (cmd === "muster" && args?.[0] === "recover" ? gate.then(() => ({ code: 0, stdout: "{}" })) : cmd === "muster" ? { code: 0, stdout: "{}" } : {}));
  launchFailed(f);
  const first = app(POST("/retry", "card=c2&repo=%2Fr%2Fforge"));
  await new Promise((r) => setTimeout(r, 5));
  await app(POST("/retry", "card=c2&repo=%2Fr%2Fforge"));
  assert.ok((await said(app)).includes("That launch is being tried again now. Wait for it."));
  assert.equal(musters(f).filter((c) => c.args[0] === "recover").length, 1);
  await app(POST("/refresh", "repo=%2Fr%2Fforge"));
  assert.ok(!(await said(app)).includes("Another action is running"));
  release();
  await first;
});

// #350: the q0… path (several questions, or one multi-select question) checks its choices and asks before a Merge or a Release now, as pick does.
const multi = (f) => { const q = f.core.musterOf(null).requests[0]; q.questions = [{ text: "Which?", multi: true }]; return q; };

test("a q0 answer that is not a choice runs nothing", async () => {
  const { f, app } = setup();
  multi(f);
  await app(POST("/answer", "id=rq1&q0=Nope"));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes("That choice is not one of this request's."));
});

test("a q0 Merge asks first, then runs with every choice", async () => {
  const { f, app } = setup();
  multi(f);
  const r = await app(POST("/answer", "id=rq1&q0=Merge&q0=Send back"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Merge now, as it stands?"));
  assert.ok(r.body.includes('name="q0" value="Merge"') && r.body.includes('name="q0" value="Send back"'));
  assert.equal(musters(f).length, 0);
  await app(POST("/answer", hidden(r.body, "/answer")));
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", '--choice=["Merge","Send back"]']]);
});

// A Release needs the release code: the page asks for it, the adapter's checkCode says if it is right.
const relSetup = (verdict) => {
  const f = fakeCore({ checkCode: async () => verdict }, (cmd) => (cmd === "muster" ? { code: 0, stdout: "Released." } : {}));
  seed(f, { release: true });
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x" }) };
};

const relAddr = (id, pick, repo = "/r/forge") => `/release?${new URLSearchParams({ id, repo, pick })}`;
const relGet = (id, pick) => { const [path, q] = relAddr(id, pick).split("?"); return R(rq({ path, query: new URLSearchParams(q) })); };
const returnsHome = (body, back) => {
  assert.ok(body.includes(`href="${back}" class="btn secondary">Back to Home</a>`));
  assert.ok(body.includes("Returning to Home in 2 seconds."));
  assert.ok(body.includes(`<meta http-equiv="refresh" content="2;url=${back}">`));
};
const stays = (body) => {
  assert.ok(!body.includes("Returning to Home in 2 seconds."));
  assert.ok(!body.includes('http-equiv="refresh"'));
};

test("on the app origin a release choice is a link to the release origin, and the other choice stays a button", async () => {
  const { app } = relSetup("ok");
  const choices = (await asks(app)).flatMap((q) => q.questions.flatMap((x) => x.choices));
  assert.deepEqual(choices.filter((c) => c.href).map((c) => c.label), ["Release now"]); // the other choice stays a button
  const u = new URL(choices.find((c) => c.href).href);
  assert.equal(u.origin, REL);
  assert.equal(u.pathname, "/release");
  assert.equal(u.searchParams.get("id"), "rel1");
  assert.equal(u.searchParams.get("pick"), "Release now");
  assert.equal(u.searchParams.get("repo"), "/r/forge");
  assert.ok(choices.some((c) => c.label === "Don't release"));
});

test("on the app origin a posted release choice is refused and runs nothing", async () => {
  const { f, app } = relSetup("ok");
  assert.equal((await app(POST("/answer", "id=rel1&pick=Release+now"))).status, 303);
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes(RELEASE_ELSEWHERE));
});

test("the release page asks for the code, and runs once it is right, with the result on the release page", async () => {
  const { f, app } = relSetup("ok");
  const g = await app(relGet("rel1", "Release now"));
  assert.equal(g.status, 200);
  const b = g.body;
  assert.ok(b.includes('name="code"') && b.includes('<form method="post" action="/answer">') && b.includes('name="confirmed"'));
  assert.ok(b.includes('name="id" value="rel1"') && b.includes('name="pick" value="Release now"'));
  assert.ok(/<a href="http:\/\/127\.0\.0\.1:8801\/[^"]*" class="btn secondary">Cancel<\/a>/.test(b));
  assert.ok(!b.includes("<script") && !b.includes("<iframe"));
  assert.ok(b.includes('<link rel="stylesheet" href="/home.css">'));
  stays(b);
  assert.equal(musters(f).length, 0);
  const r = await app(R(POST("/answer", plus(hidden(b, "/answer"), { code: "orchid-7" }))));
  assert.equal(r.status, 200);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rel1", "--choice=Release now"]]);
  assert.ok(r.body.includes("Released."));
  returnsHome(r.body, `${APP}/?repo=%2Fr%2Fforge`);
  assert.ok(!(await said(app)).includes("Released."));
});

test("release returns to the address that opened it", async () => {
  const { app } = relSetup("ok"), get = relGet("rel1", "Release now");
  const back = "/?view=floor&repo=%2Fr%2Fother#row";
  get.query.set("back", back);
  const page = (await app(get)).body;
  assert.ok(page.includes(`${APP}/?view=floor&amp;repo=%2Fr%2Fother#row`));
  const result = await app(R(POST("/answer", plus(hidden(page, "/answer"), { code: "orchid-7" }))));
  returnsHome(result.body, `${APP}/?view=floor&amp;repo=%2Fr%2Fother#row`);
});

test("release validates return addresses and keeps retry navigation", async () => {
  const { app } = relSetup("wrong");
  for (const value of ["https://evil.example/", "//evil.example/", "/\\evil.example/", "/release", "track", ""]) {
    const get = relGet("rel1", "Release now"); get.query.set("back", value);
    assert.ok((await app(get)).body.includes(`${APP}/?repo=%2Fr%2Fforge`), value);
  }
  const get = relGet("rel1", "Release now"), back = "/track?path=%2Fw%2Fx&tab=pr#section";
  get.query.set("back", back);
  const page = (await app(get)).body, fields = hidden(page, "/answer");
  assert.equal(fields.get("back"), back);
  const wrong = (await app(R(POST("/answer", plus(fields, { code: "wrong" }))))).body;
  stays(wrong);
  assert.ok(wrong.includes(`${APP}/track?path=%2Fw%2Fx&amp;tab=pr#section`));
  const href = wrong.match(/href="([^"]+)"[^>]*>Try again/)[1].replaceAll("&amp;", "&");
  const retry = new URL(href, "http://localhost");
  assert.equal(retry.searchParams.get("back"), back);
  const again = (await app(R(rq({ path: retry.pathname, query: retry.searchParams })))).body;
  assert.equal(hidden(again, "/answer").get("back"), back);
  assert.ok(again.includes(`${APP}/track?path=%2Fw%2Fx&amp;tab=pr#section`));
});

test("a wrong release code runs nothing, says so on the release page and offers Try again", async () => {
  const { f, app } = relSetup("wrong");
  const b = (await app(relGet("rel1", "Release now"))).body;
  const r = await app(R(POST("/answer", plus(hidden(b, "/answer"), { code: "nope" }))));
  assert.equal(r.status, 200);
  assert.equal(musters(f).length, 0);
  assert.ok(r.body.includes("Wrong release code. Nothing ran."));
  stays(r.body);
  assert.ok(r.body.includes(`href="${relAddr("rel1", "Release now").split("&").join("&amp;")}"`) && r.body.includes("Try again"));
});

test("the release origin serves the release page and its stylesheet, and nothing else", async () => {
  const { f, app } = relSetup("ok");
  for (const r of [R(rq()), R(rq({ path: "/backlog" })), R(rq({ path: "/events" })), R(POST("/reply", "card=c1&text=x")), R(POST("/start", "repo=/r/forge"))]) {
    const x = await app(r);
    assert.equal(x.status, 404);
    assert.ok(!x.body.includes("<script"));
  }
  assert.equal((await app(R(rq({ path: "/home.css" })))).status, 200);
  assert.equal(musters(f).length, 0);
  for (const [id, pick] of [["rq1", "Merge"], ["rel1", "Don't release"]]) {
    const x = await app(relGet(id, pick));
    assert.equal(x.status, 200);
    assert.ok(x.body.includes(RELEASE_ONLY) && !x.body.includes("<form"));
  }
  const gone = await app(relGet("nope", "Release now"));
  assert.equal(gone.status, 200);
  assert.ok(gone.body.includes("That request is gone"));
  assert.equal((await app(rq({ path: "/release" }))).status, 404);
});

test("a hand-made q0 Release now on the app origin is refused and runs nothing", async () => {
  const { f, app } = setup();
  setReq(f, { id: "rq3", kind: "release", backend: "files", questions: [{ text: "Release?" }], choices: [["Release now", "Later"]], release: { branch: "production", changes: [] } });
  await app(POST("/answer", "id=rq3&q0=Release now"));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes(RELEASE_ELSEWHERE));
});

test("a release answer that comes while a start runs is refused on the release page", async () => {
  let open, opening = false;
  const gate = new Promise((r) => { open = r; });
  const f = fakeCore({ checkCode: async () => "ok", openAgent: async (o) => { opening = true; await gate; return { folder: o.folder }; } }, (cmd) => (cmd === "muster" ? { code: 0, stdout: "Released." } : {}));
  seed(f, { release: true });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
  const p1 = app(POST("/next", "key=t::/w/feat-x&repo=/r/forge&branch=feat/x&step=Start"));
  for (let i = 0; i < 2000 && (!opening); i++) await new Promise((r) => setTimeout(r, 1));
  const b = (await app(relGet("rel1", "Release now"))).body;
  const r = await app(R(POST("/answer", plus(hidden(b, "/answer"), { code: "orchid-7" }))));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Another action is running. Wait, then try again."));
  open();
  await p1;
  assert.equal(musters(f).length, 0);
  assert.ok(!(await said(app)).includes("Another action is running"));
});
test("an answer on the release origin holds its request against Home: the same id is refused, another runs", async () => {
  let open;
  const gate = new Promise((r) => { open = r; });
  const f = fakeCore({ checkCode: async () => "ok" }, async (cmd, args) => { if (cmd !== "muster") return {}; if (args[2] === "rel1") await gate; return { code: 0, stdout: "ok" }; });
  seed(f, { release: true });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
  const b = (await app(relGet("rel1", "Release now"))).body;
  const p1 = app(R(POST("/answer", plus(hidden(b, "/answer"), { code: "orchid-7" }))));
  for (let i = 0; i < 2000 && !musters(f).length; i++) await new Promise((r) => setTimeout(r, 1));
  await app(POST("/answer", "id=rel1&pick=Send back"));
  assert.ok((await said(app)).includes("This answer is still running. Wait, then look again."));
  await app(POST("/answer", "id=rq1&pick=Send back"));
  assert.deepEqual(musters(f).map((c) => c.args[2]), ["rel1", "rq1"]);
  open();
  await p1;
});

test("the release page reads the engine first when this server has not yet, and a failure is a page with a way back", async () => {
  const { f, app } = relSetup("ok");
  const kept = f.store.get("forge.muster."); f.store.delete("forge.muster.");
  f.core.loadMuster = async () => { f.store.set("forge.muster.", kept); return true; };
  assert.ok((await app(relGet("rel1", "Release now"))).body.includes('name="code"'));
  f.core.loadMuster = async () => false; // the engine does not answer
  const no = await app(relGet("rel1", "Release now"));
  assert.equal(no.status, 200);
  assert.ok(!no.body.includes("<form") && !no.body.includes("is gone") && no.body.includes("Try again"));
  f.core.answer = async () => { throw new Error("no engine"); };
  const bad = await app(R(POST("/answer", "id=rel1&repo=/r/forge&pick=Release+now")));
  assert.equal(bad.status, 200);
  assert.ok(bad.body.includes("no engine. It may have run") && bad.body.includes("Back to Home"));
  assert.equal(musters(f).length, 0);
});

test("a second tap on the release page while the first runs gives the first one's result, and runs nothing more", async () => {
  let open;
  const gate = new Promise((r) => { open = r; });
  const f = fakeCore({ checkCode: async () => "ok" }, async (cmd) => { if (cmd !== "muster") return {}; await gate; return { code: 1, stdout: "The push was refused." }; });
  seed(f, { release: true });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
  const fields = plus(hidden((await app(relGet("rel1", "Release now"))).body, "/answer"), { code: "orchid-7" });
  const p1 = app(R(POST("/answer", fields)));
  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
  const p2 = app(R(POST("/answer", fields))), other = await app(R(POST("/answer", plus(fields, { tab: "pr" }))));
  assert.ok(other.body.includes("Another action is running")); // not the same form
  open();
  for (const r of await Promise.all([p1, p2])) {
    assert.ok(r.body.includes("The push was refused."));
    stays(r.body);
  }
  assert.equal(musters(f).length, 1);
});

test("overlapping successful release answers return each browser to its own track and tab", async () => {
  let open;
  const gate = new Promise((r) => { open = r; });
  const f = fakeCore({ checkCode: async () => "ok" }, async (cmd) => { if (cmd !== "muster") return {}; await gate; return { code: 0, stdout: "Released." }; });
  seed(f, { release: true });
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x" });
  const get = relGet("rel1", "Release now");
  get.query.set("track", "/w/feat-x");
  get.query.set("tab", "pr");
  const fields = plus(hidden((await app(get)).body, "/answer"), { code: "orchid-7" });
  const p1 = app(R(POST("/answer", fields)));
  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
  const tailnet = "https://home.example.ts.net";
  const p2 = app({ ...R(POST("/answer", plus(fields, { back: "/done?repo=other#end" }))), other: tailnet });
  open();
  const [local, remote] = await Promise.all([p1, p2]);
  const back = "/track?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x&amp;tab=pr";
  for (const [r, origin, path] of [[local, APP, back], [remote, tailnet, "/done?repo=other#end"]]) {
    assert.equal(r.status, 200);
    assert.ok(r.body.includes("Released."));
    returnsHome(r.body, origin + path);
  }
  assert.equal(musters(f).length, 1);
});

test("the release page's title is never a text from the address", async () => {
  const { app } = relSetup("ok");
  const b = (await app(relGet("nope", "Type your code in the chat"))).body;
  assert.ok(b.includes("<h1>Release</h1>") && !b.includes("<h1>Type your code"));
});

test("Roll back asks and runs on the release origin like Release now", async () => {
  const { f, app } = setup();
  setReq(f, { id: "nl1", kind: "question", run_card: "c1", questions: [{ text: "Not live." }], choices: [["Roll back", "Leave it"]], release: { ask: "not-live", branch: "production" } });
  const g = await app(relGet("nl1", "Roll back"));
  assert.equal(g.status, 200);
  assert.ok(g.body.includes("Roll back now?"));
  const r = await app(R(POST("/answer", hidden(g.body, "/answer"))));
  assert.equal(r.status, 200);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "nl1", "--choice=Roll back"]]);
  assert.ok(r.body.includes("Merged.") && r.body.includes("Back to Home"));
  stays(r.body);
});

// The release choices are answered from the release origin only: the loader core is told by `release`.
test("the loader core answers a release choice only when told it came from the release origin", async () => {
  const { f } = relSetup("ok");
  const o = { on: null, call: f.call, confirmed: null, code: null };
  const none = () => musters(f).length;
  assert.deepEqual(await f.core.answer("rel1", { picks: ["Release now"] }, o), { refused: RELEASE_ELSEWHERE });
  assert.equal(none(), 0);
  assert.equal((await f.core.answer("rel1", { picks: ["Release now"] }, { ...o, release: true })).confirm.code, true);
  assert.deepEqual(await f.core.answer("rq1", { picks: ["Merge"] }, { ...o, release: true }), { refused: RELEASE_ONLY });
  assert.deepEqual(await f.core.answer("rq1", { text: "x" }, { ...o, release: true }), { refused: RELEASE_ONLY });
  assert.deepEqual(await f.core.answer("rel1", { picks: ["Don't release"] }, { ...o, release: true }), { refused: RELEASE_ONLY });
  assert.ok((await f.core.answer("rel1", { picks: ["Don't release"] }, o)).done);
  assert.equal(none(), 1);
});

test("a Merge asks for no code", async () => {
  const { app } = relSetup("ok");
  assert.ok(!(await app(POST("/answer", "id=rq1&pick=Merge"))).body.includes('name="code"'));
});

test("a typed note never answers a Release", async () => {
  const { f, app } = relSetup("ok");
  await app(POST("/answer", "id=rel1&text=Release+now"));
  assert.equal(musters(f).length, 0);
  assert.ok((await said(app)).includes("A release request takes a choice, not a note."));
  assert.equal(reqOf(f.core.musterOf(null).requests.find((q) => q.id === "rel1")).typed, null);
});

test("the confirm window is one column: text, code, hint, then Cancel and the button", () => {
  const order = (h, xs) => { const ix = xs.map((x) => h.indexOf(x)); assert.ok(ix.every((i) => i >= 0), JSON.stringify(ix)); assert.deepEqual(ix, [...ix].sort((a, b) => a - b)); return ix; };
  const base = { text: "Release now?", action: "/answer", fields: { id: "r1", repo: "/r" }, back: "/?repo=%2Fr" };
  const a = confirmPage({ ...base, label: "Release now", code: true });
  order(a, ['<form method="post" action="/answer">', "Release now?", "Release code", 'name="code"', "Only you know this code.", ">Cancel</a>", '<button class="danger">Release now</button>', "</form>"]);
  assert.equal(a.split("<form").length, 2);
  const b = confirmPage({ ...base, label: "Archive" });
  assert.ok(!b.includes('name="code"'));
  order(b, ['<form method="post" action="/answer">', "Release now?", ">Cancel</a>", '<button class="danger">Archive</button>']);
});

// #422: an answer, Archive and Cancel go back to the repository Home showed.
const HOME = "/?repo=%2Fr%2Fforge";
// The hidden fields of the first form that posts to `action`, as a browser sends them.
const hidden = (html, action) => {
  const form = html.split(`<form method="post" action="${action}">`)[1].split("</form>")[0], un = (s) => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  return new URLSearchParams([...form.matchAll(/<input type="hidden" name="([^"]*)" value="([^"]*)">/g)].map((m) => [un(m[1]), un(m[2])]));
};
const plus = (fields, more) => { const p = new URLSearchParams(fields); for (const [k, v] of Object.entries(more)) p.set(k, v); return p; };

test("an answer keeps its repository: sent, refused, cancelled and confirmed", async () => {
  const { f, app } = setup();
  const row = rows(await home(app)).find((r) => r.ask), fields = new URLSearchParams({ id: row.ask.requests[0].id, repo: row.root });
  assert.equal(fields.get("repo"), "/r/forge");
  assert.equal((await app(POST("/answer", plus(fields, { pick: "Send back" })))).headers.location, HOME);
  assert.equal((await app(POST("/answer", plus(fields, { pick: "Nope" })))).headers.location, HOME);
  const ask = (await app(POST("/answer", plus(fields, { pick: "Merge" })))).body;
  assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
  assert.equal((await app(POST("/answer", hidden(ask, "/answer")))).headers.location, HOME);
  assert.equal(musters(f).length, 2);
});

test("Archive keeps its repository: refused, cancelled and confirmed", async () => {
  const { app } = setup();
  const fields = new URLSearchParams((await acts(app, "/archive"))[0].fields);
  assert.equal(fields.get("repo"), "/r/forge");
  assert.equal((await app(POST("/archive", plus(fields, { card: "nope" })))).headers.location, HOME);
  const ask = (await app(POST("/archive", fields))).body;
  assert.ok(ask.includes(`<a class="shade" href="${HOME}"`) && ask.includes(`<a href="${HOME}" class="btn secondary">Cancel</a>`));
  assert.equal((await app(POST("/archive", hidden(ask, "/archive")))).headers.location, HOME);
});

// #367: a yes counts only for the request the confirm page showed.
const release = (n, over = {}) => ({ id: "rq3", kind: "release", backend: "files", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]],
  release: { branch: "production", changes: Array.from({ length: n }, (_, i) => ({ number: i + 1, sha: "s" + i })) }, ...over });

test("a confirmed answer to a request that changed asks again and runs nothing", async () => {
  for (const changed of [release(3), release(2, { questions: [{ text: "Release? A check failed." }] }), release(2, { choices: [["Release now", "Later"]] })]) {
    const { f, app } = setup();
    setReq(f, release(2));
    const first = hidden((await app(R(POST("/answer", "id=rq3&pick=Release now")))).body, "/answer");
    setReq(f, changed);
    const r = await app(R(POST("/answer", first)));
    assert.equal(r.status, 200);
    assert.ok(r.body.includes(`This request changed. Nothing ran yet. Release now? This moves production and starts the deploy. It releases ${changed.release.changes.length} changes.`));
    assert.equal(musters(f).length, 0);
    await app(R(POST("/answer", hidden(r.body, "/answer"))));
    assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq3", "--choice=Release now"]]);
  }
});

test("a confirmed answer runs nothing when the changed request is no release any more", async () => {
  const { f, app } = setup();
  setReq(f, release(2));
  const fields = hidden((await app(R(POST("/answer", "id=rq3&pick=Release now")))).body, "/answer");
  setReq(f, release(2, { release: null }));
  const r = await app(R(POST("/answer", fields)));
  assert.equal(r.status, 200);
  assert.equal(musters(f).length, 0);
  assert.ok(r.body.includes(RELEASE_ONLY)); // the release origin answers only a release choice: a request that is none refuses first
});

test("a Merge whose checks changed after the confirm page asks again, with the checks of now", async () => {
  // The engine's newest status. The server has not read it yet when the person taps yes: nobody had Home open.
  let checks = { head: "abc", result: "passed", at: 1 };
  const status = () => JSON.stringify({ api: 3, runs: [{ card: "c1", repo: "o/forge", clone: "/r/forge", branch: "feat/labels", base: "main", state: "reviewed" }],
    requests: [{ id: "rq1", kind: "build", run_card: "c1", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], checks, release: null }] });
  const { f, app } = setup((cmd) => (cmd === "muster" ? { code: 0, stdout: "Merged." } : cmd === "sh" ? { code: 0, stdout: `@@files 0\n${status()}\n` } : {}));
  await f.core.loadMuster(null, { changed() {} }, true);
  const ask = (await app(POST("/answer", "id=rq1&pick=Merge"))).body;
  assert.ok(ask.includes("Merge now, as it stands? Nothing is deployed. Checks: passed."));
  checks = { head: "abc", result: "the check lint did not pass", at: 2 };
  const r = await app(POST("/answer", hidden(ask, "/answer")));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("This request changed. Nothing ran yet. c1: Merge now, as it stands? Nothing is deployed. Checks: the check lint did not pass."));
  assert.equal(musters(f).length, 0);
  checks = { ...checks, at: 3 }; // a new reading that says the same is no change
  assert.equal((await app(POST("/answer", hidden(r.body, "/answer")))).status, 303);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "rq1", "--choice=Merge"]]);
});

test("a hand-made confirmed=1 asks, it does not run", async () => {
  const { f, app } = setup();
  assert.equal((await app(POST("/answer", "id=rq1&pick=Merge&confirmed=1"))).status, 200);
  assert.equal(musters(f).length, 0);
});

// A cleanup request (design 2026-12-12-one-run-record-no-cards, point 7): a row of its own in Needs you, answered by its id.
const KEPT = { id: "kp1", kind: "cleanup", backend: "files", run_card: "c1", repo: "o/forge", questions: [{ text: "2 files are not committed in feat/labels", multi: false, hints: ["", ""] }], choices: [["Back up and remove", "Keep it"]], actions: null, recommended: null, card: null, tool: null, note: null, checks: null, release: null };

test("a cleanup request is a row of its own in Needs you: its forms answer it by id, and Back up and remove asks first", async () => {
  const { f, req, app } = setup();
  f.store.get("forge.muster.").files.requests = [req, KEPT];
  const row = rows(await home(app)).find((r) => r.key === "cleanup::kp1"), [q] = row.ask.requests;
  assert.ok(row.title === "Workspace kept in forge" && q.questions[0].html.includes("2 files are not committed in feat/labels") && q.caption === "Cleanup");
  assert.deepEqual([q.id, q.questions[0].choices.map((c) => c.label)], ["kp1", ["Back up and remove", "Keep it"]]);
  const needs = f.core.homeLanes({ root: "/r/forge", on: null }).lanes.find((l) => l.key === "needs").rows;
  assert.deepEqual(needs.find((r) => r.run?.card === "c1").requests.map((q) => q.id), ["rq1"]); // the run's row keeps only its own request
  assert.deepEqual(needs.find((r) => r.key === "cleanup::kp1").requests, [KEPT]);
  const r = await app(POST("/answer", "id=kp1&pick=Back up and remove"));
  assert.equal(r.status, 200);
  assert.ok(r.body.includes("Back up and remove? The run is archived, and its workspace is removed after a backup."));
  assert.equal(musters(f).length, 0);
  assert.equal((await app(POST("/answer", hidden(r.body, "/answer")))).status, 303);
  assert.equal((await app(POST("/answer", "id=kp1&pick=Keep it"))).status, 303);
  assert.deepEqual(musters(f).map((c) => c.args), [["decisions", "answer", "kp1", "--choice=Back up and remove"], ["decisions", "answer", "kp1", "--choice=Keep it"]]);
});

test("a cleanup request has no field to type in", async () => {
  const { f, app } = setup();
  setReq(f, KEPT);
  const [q] = await asks(app);
  assert.equal(q.id, "kp1"); assert.equal(q.typed, null);
});

const Q = (questions, choices) => ({ id: "a".repeat(16), kind: "question", questions, choices, actions: null, recommended: null, card: null, tool: null, note: null, release: null });

test("a request's question text is markdown with its lines kept, and its own HTML never gets through", () => {
  const h = reqOf(Q([{ text: "**Bold** and `code`\nplain line\n\n- one\n- two\n\n<script>alert(1)</script>", multi: false, hints: [] }], [["Yes", "No"]])).questions[0].html;
  assert.ok(h.includes("<strong>Bold</strong>"));
  assert.ok(h.includes("<code>code</code>"));
  assert.ok(h.includes("<br>\nplain line"));
  assert.ok(h.includes("<li>one</li>"));
  assert.ok(h.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));
  assert.ok(!h.includes("<script>"));
});

test("Home displays delivery evidence independently from a new question", async () => {
  const { app, f, req, run } = setup();
  run.deliveries = [
    { id: "old", phase: "waiting", reason: "Answer waiting for delivery", action: "" },
    { id: "unconfirmed", phase: "uncertain", reason: "<unsafe>", action: "Inspect the original session before sending anything again." },
    { id: "failed", phase: "failed", reason: "The proposal changed.", action: "Open the original session and obtain a fresh request for the current revision." },
    { id: "delivered", phase: "delivered", reason: "Sent through the hook; agent acceptance unconfirmed.", action: "" },
  ];
  const ev = rows(await home(app)).flatMap((r) => r.deliveries).join("\n");
  assert.match(ev, /Answer waiting for delivery/);
  assert.match(ev, /<unsafe>/);
  assert.match(ev, /Inspect the original session before sending anything again/);
  assert.match(ev, /obtain a fresh request for the current revision/);
  assert.doesNotMatch(ev, /agent acceptance unconfirmed|Answer delivered/);
  const ids = (await asks(app)).map((q) => q.id);
  assert.ok(!ids.includes("old") && ids.includes(req.id));
  setReq(f, { ...req, id: "unrelated" });
  assert.ok((await asks(app)).some((q) => q.id === "unrelated"));
});

test("a choice that is off says why in its own line, in place of what a tap would do", () => {
  const q = { id: "r1", kind: "question", questions: [{ text: "Release?", multi: false, hints: ["Moves production.", "Nothing is released."] }], choices: [["Release now", "Don't release"]], actions: null, release: { ask: "release", branch: "production", changes: [] }, unready: { label: "Release now", why: "CI did not pass on f84dede (https://github.com/o/forge/actions/runs/1)", stuck: true } };
  const offs = (x) => reqOf(x).questions[0].choices.map((c) => c.off);
  const [off, other] = offs(q);
  assert.match(off, /CI did not pass on f84dede \(<a [^>]*href="https:\/\/github\.com\/o\/forge\/actions\/runs\/1"[^>]*>.*<\/a>\)\. A release needs a passed CI run on that commit\./);
  assert.equal(other, undefined);
  assert.deepEqual(offs({ ...q, unready: null }), [undefined, undefined]);
  const merge = offs({ ...q, release: null, choices: [["Merge", "Leave it"]], unready: { label: "Merge", why: "its checks still run", stuck: false } });
  assert.match(merge[0], /its checks still run\./);
  assert.doesNotMatch(merge[0], /passed CI/);
  assert.match(offs({ ...q, unready: { ...q.unready, why: "Archive this run." } })[0], /Archive this run\. A release/); // a reason that ends with a period gets no second one
});
