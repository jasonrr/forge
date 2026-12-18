// GET /api/home (Home as data) and the JSON answer of every POST: what the app in the browser reads.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { EMPTY, RELEASE_ELSEWHERE } from "./model.js";
import { fakeCore, seed } from "./fake.js";
import { emptyData } from "./load.js";

const REL = "http://127.0.0.1:8803", JSON_TYPE = "application/json";
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, release: false, other: REL, ...over });
const setup = ({ over = {}, run = (cmd) => (cmd === "muster" ? { code: 0, stdout: "Done." } : {}), release = false, full = null } = {}) => {
  const f = fakeCore(over, run);
  seed(f, { release });
  const files = f.store.get("forge.muster.").files;
  if (full) files.runs.push({ card: "f1", backend: "files", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", title: "Full access run", repo: "o/forge", clone: "/r/forge", worktree: "/w/full-x", branch: "feat/full-x", base: "main", ...full });
  return { f, files, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", links: [{ name: "mini", url: "https://mini.example" }] }) };
};
const home = async (app, q = "repo=/r/forge") => {
  const r = await app(rq({ path: "/api/home", query: new URLSearchParams(q) }));
  assert.equal(r.status, 200);
  assert.equal(r.headers["content-type"], JSON_TYPE);
  return JSON.parse(r.body);
};
const form = (path, body, headers = {}) => rq({ method: "POST", path, form: new URLSearchParams(body), headers });
const send = async (app, path, body) => {
  const r = await app(form(path, body, { accept: JSON_TYPE }));
  assert.equal(r.status, 200, path);
  assert.equal(r.headers["content-type"], JSON_TYPE, path);
  return JSON.parse(r.body);
};
const lane = (d, key) => d.lanes.find((l) => l.key === key);
const rowOf = (d, key) => d.lanes.flatMap((l) => l.rows).find((r) => r.key === key);
const musters = (f) => f.calls.filter((c) => c.cmd === "muster").map((c) => c.args);
const launchFailed = (files) => { files.runs = files.runs.map((r) => (r.card === "c2" ? { ...r, runState: "launch-failed", actor: "human", why: "the launch failed" } : r)); };
const ACTIVATE = { backend: "files", card: "t_m:activation", kind: "needs_input", text: "Merged; activation not verified.", title: "Activate · x (PR #1)", at: 0, run: "t_m" };

test("GET /api/home gives the page's own facts", async () => {
  const { app } = setup();
  const d = await home(app);
  assert.equal(d.title, "(2) Home · forge");
  assert.deepEqual(d.here, { root: "/r/forge", name: "forge" });
  assert.deepEqual(d.repos, [{ root: "/r/forge", label: "forge" }]);
  assert.deepEqual([d.countKnown, d.loaded, d.refreshing, d.up, d.codeChanged], [true, true, false, true, false]);
  assert.deepEqual([d.warns, d.toasts, d.links], [[], [], [{ name: "mini", url: "https://mini.example" }]]);
  assert.deepEqual(d.lanes.map((l) => l.key), ["needs", "flight", "backlog", "done"]);
  assert.deepEqual(d.picks["/r/forge"].map((p) => [p.key, p.name, p.models[0]]), [["claude", "Claude Code", { value: "claude:", label: "Default" }], ["codex", "Codex", { value: "codex:", label: "Default" }]]);
});

test("two folders with one name get a longer label", async () => {
  const { f, app } = setup();
  f.core.repos.push({ ...f.core.repos[0], root: "/q/forge", data: { ...f.core.repos[0].data, worktrees: [], drafts: [] } });
  assert.deepEqual((await home(app)).repos, [{ root: "/r/forge", label: "r/forge" }, { root: "/q/forge", label: "q/forge" }]);
});

test("a request in Needs you is data: its html, its choices, its typed answer", async () => {
  const { files, app } = setup();
  Object.assign(files.requests[0], { tool: "t", note: "n", unready: { label: "Send back", why: "no", stuck: false } });
  files.requests[0].questions[0].hints = ["all of it", ""];
  const [q] = rowOf(await home(app), "run::c1:/r/forge").ask.requests;
  assert.deepEqual({ ...q, questions: undefined }, { id: "rq1", kind: "build", caption: "Review", tool: "t", note: "n", permission: null, questions: undefined, typed: "or type what to change: it is sent back", cleanup: null });
  assert.equal(q.questions[0].multi, false);
  assert.ok(q.questions[0].html.includes("Merge &lt;b&gt;it&lt;/b&gt;?"));
  assert.deepEqual(q.questions[0].choices, [{ label: "Merge", hint: "all of it", rec: true, disabled: false }, { label: "Send back", hint: "", rec: false, disabled: true }]);
});

test("a permission and a kept workspace are data too", async () => {
  const { files, app } = setup();
  files.requests = [{ id: "p1", kind: "permission", backend: "files", run_card: "c1", tool: "Bash", card: { command: "rm x", why: "old" }, questions: [], choices: [] },
    { id: "k1", kind: "cleanup", backend: "files", worktree: "/w/kept", workspace: "w1", questions: [{ text: "Kept." }], choices: [["Try again", "Leave it"]] }];
  const reqs = (await home(app)).lanes.flatMap((l) => l.rows).flatMap((r) => r.ask?.requests ?? []), by = (id) => reqs.find((q) => q.id === id);
  assert.deepEqual([by("p1").caption, by("p1").permission, by("p1").questions, by("p1").typed], ["Permission", { command: "rm x", why: "old" }, [], null]);
  assert.deepEqual([by("k1").typed, by("k1").cleanup], [null, { worktree: "/w/kept", workspace: "w1", guidance: "Commit and push work you want to keep, then retry cleanup." }]);
});

test("Release now is a link to the release origin, and no other choice is", async () => {
  const { app } = setup({ release: true });
  const choices = rowOf(await home(app), "run::c1:/r/forge").ask.requests.flatMap((q) => q.questions.flatMap((x) => x.choices));
  assert.deepEqual(choices.filter((c) => c.href).map((c) => c.label), ["Release now"]);
  const u = new URL(choices.find((c) => c.href).href);
  assert.equal(u.origin + u.pathname, REL + "/release");
  assert.deepEqual(Object.fromEntries(u.searchParams), { id: "rel1", repo: "/r/forge", pick: "Release now" });
});

test("a Full access row gives its reply, its questions or its approval", async () => {
  const ask = async (full) => (await home(setup({ full }).app)).lanes.flatMap((l) => l.rows).find((r) => r.key.startsWith("run::f1")).ask;
  assert.deepEqual(await ask({}), { reply: { card: "f1", expectAsk: "", questions: [] } });
  const questions = [{ text: "Which?", options: ["A", "B"] }];
  assert.deepEqual(await ask({ ask: { id: "a1", questions } }), { reply: { card: "f1", expectAsk: "a1", questions } });
  assert.deepEqual(await ask({ reply: false, runState: "asking", approve: { text: "Bash: touch <x>", id: "s1" } }), { approve: { card: "f1", id: "s1", text: "Bash: touch <x>" } });
});

test("a Full access run's why is plain text in its card: its markup stays as typed", async () => {
  const why = "the agent asks you: <b>x</b> & [a](http://b)";
  const row = (await home(setup({ full: { runState: "asking", why } }).app)).lanes.flatMap((l) => l.rows).find((r) => r.key.startsWith("run::f1"));
  assert.ok(row.meta.includes("full access"));
  assert.ok(row.card.text.includes("<b>x</b> & [a](http://b)"), row.card.text);
});

test("rows carry their place, their card and their buttons", async () => {
  const { files, app } = setup();
  launchFailed(files);
  files.problems = [ACTIVATE];
  const d = await home(app), track = rowOf(d, "t::/w/feat-x"), issue = rowOf(d, "backlog:#7"), repo = "/r/forge";
  assert.equal(track.href, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x");
  assert.equal(track.lane, "flight"); assert.equal(track.root, repo); assert.equal(track.card.title, track.title);
  assert.deepEqual(track.acts, [{ label: "Start", post: "/next", fields: { key: "t::/w/feat-x", repo, branch: "feat/x", step: "Start" }, pick: true }]);
  assert.deepEqual([issue.card, issue.dense, issue.ref, issue.url, issue.urlLabel, issue.ask], [null, true, "#7", "https://github.com/o/forge/issues/7", "Open on GitHub", null]);
  assert.deepEqual(issue.acts, [{ label: "Start", cls: "btn", href: "/start?repo=%2Fr%2Fforge&issue=7" }]);
  assert.deepEqual(rowOf(d, "run::c2:/r/forge").acts, [{ label: "Try again", post: "/retry", fields: { card: "c2", repo } }, { label: "Archive", post: "/archive", fields: { card: "c2", repo } }]);
  assert.deepEqual(d.lanes.flatMap((l) => l.rows).find((r) => r.key.includes("t_m:activation")).acts, [{ label: "Done", post: "/activated", fields: { card: "t_m:activation", repo }, nokey: true }]);
});

test("a link that is not https is not in the data", async () => {
  const { f, app } = setup();
  f.store.get(f.core.issuesKey(null, "/r/forge")).data[0].url = "javascript:alert(1)";
  assert.equal(rowOf(await home(app), "backlog:#7").url, null);
});

test("the lanes say what is empty, loading and left out", async () => {
  const { f, app } = setup(), key = f.core.issuesKey(null, "/r/forge"), one = f.store.get(key).data[0];
  f.store.set(key, { at: Date.now(), data: Array.from({ length: 11 }, (_, i) => ({ ...one, number: 20 + i })) });
  let b = lane(await home(app), "backlog");
  assert.deepEqual([b.title, b.count, b.rows.length, b.more, b.loading, b.notes], ["Backlog · forge", 11, 8, 3, false, []]);
  f.store.set(key, { at: Date.now(), data: [] });
  assert.deepEqual(lane(await home(app), "backlog").notes, ["No open issues."]);
  f.store.set(key, null);
  b = lane(await home(app), "backlog");
  assert.deepEqual([b.loading, b.notes, b.more], [true, ["Loading…"], 0]);
});

test("an empty Needs you, In progress and Done say so; a failed source is named", async () => {
  const { f, files, app } = setup();
  Object.assign(files, { runs: [], requests: [] });
  Object.assign(f.core.repos[0].data, { drafts: [], worktrees: [] });
  const d = await home(app);
  assert.deepEqual([lane(d, "needs").notes, lane(d, "needs").empty], [[EMPTY.needs], null]);
  assert.deepEqual(lane(d, "flight").empty, { title: EMPTY.flightTitle, text: EMPTY.flightText });
  assert.deepEqual(lane(d, "done").notes, [EMPTY.done]);
  f.core.homeErr = "gh failed";
  const e = await home(app);
  assert.deepEqual([lane(e, "needs").notes, e.warns[0], e.countKnown], [["Can't tell: gh failed"], "gh failed", false]);
  f.core.loaded = false;
  assert.deepEqual(lane(await home(app), "needs").notes, ["Loading…"]);
});

test("a tap's message shows once, and auto=1 leaves it unread", async () => {
  const { app } = setup();
  await app(form("/answer", "id=zz"));
  assert.deepEqual((await home(app, "repo=/r/forge&auto=1")).toasts, []);
  const { toasts } = await home(app);
  assert.equal(toasts.length, 1); assert.equal(toasts[0].tone, "stop"); assert.equal(toasts[0].sticky, true);
  assert.deepEqual((await home(app)).toasts, []);
  assert.match((await home(app, "gone=1")).toasts[0].title, /That track is gone/);
});

test("no form and no button in the data, and markup only under html", async () => {
  const { files, app } = setup({ release: true, full: { reply: false, runState: "asking", approve: { text: "<form>".slice(1), id: "s1" } } });
  launchFailed(files);
  files.problems = [ACTIVATE];
  files.requests[0].questions[0].text = "**Merge** <form><button>it</button></form>?";
  let html = 0;
  const walk = (v, key) => {
    if (typeof v === "string") { assert.ok(!v.includes("<form") && !v.includes("<button"), v); if (key === "html") html++; else assert.ok(!/<\/?[a-z]/i.test(v), key + ": " + v); }
    else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) walk(x, k);
  };
  walk(await home(app), "");
  assert.equal(html, 2);
});

test("a POST that asks first gives its confirm as data, and its fields sent back run it", async () => {
  const { f, files, app } = setup({ run: (cmd, args) => (cmd !== "muster" ? {} : { code: 0, stdout: args[0] === "stop" ? JSON.stringify({ card: "s1", stop: "requested", text: "Stop requested" }) : "Done." }) });
  files.problems = [ACTIVATE];
  files.runs.push({ card: "s1", backend: "files", kind: "sandboxed", runState: "working", actor: "agent", state: "working", title: "S", repo: "o/forge", clone: "/r/forge", branch: "feat/s", base: "main", canStop: true });
  for (const [path, body, text, label, argv] of [
    ["/answer", "id=rq1&pick=Send+back", null, null, "decisions"],
    ["/answer", "id=rq1&pick=Merge", /^Backlog shows every label: Merge now, as it stands/, "Merge", "decisions"],
    ["/archive", "card=c2", /^Stuck run: Archive this run/, "Archive", "archive"],
    ["/stop", "card=s1&label=Stop", /./, "Stop", "stop"],
    ["/activated", "card=t_m:activation", /^.+: Mark this change as done/, "Done", "activated"],
  ]) {
    f.calls.length = 0;
    let r = await send(app, path, body + "&repo=/r/forge");
    if (text) {
      assert.deepEqual([r.ok, Object.keys(r.confirm), r.confirm.action, r.confirm.label], [false, ["text", "action", "fields", "label"], path, label]);
      assert.match(r.confirm.text, text);
      assert.ok(r.confirm.fields.confirmed); assert.equal(r.confirm.fields.repo, "/r/forge");
      assert.deepEqual(musters(f).filter((a) => a[0] === argv), [], path + " ran before the yes");
      r = await send(app, path, r.confirm.fields);
    }
    assert.equal(r.ok, true, path); assert.equal(r.location, "/?repo=%2Fr%2Fforge");
    assert.equal(musters(f).filter((a) => a[0] === argv).length, 1, path);
    if (path === "/answer") assert.deepEqual(r.toast, { tone: "done", title: `Answered: ${text ? "Merge" : "Send back"} · Done.`, text: "", sticky: false });
  }
  assert.deepEqual((await home(app)).toasts, []); // each toast went with its own answer
});

test("a refused POST says so in its own answer", async () => {
  const { f, app } = setup({ release: true });
  const r = await send(app, "/answer", "id=rel1&pick=Release+now");
  assert.deepEqual(r, { ok: false, toast: { tone: "stop", title: "That failed", text: RELEASE_ELSEWHERE, sticky: true }, location: "/" });
  assert.deepEqual(musters(f), []);
  assert.deepEqual((await home(app)).toasts, []);
  for (const [path, body] of [["/archive", "card=no"], ["/stop", "card=no"], ["/activated", "card=no"], ["/retry", "card=no"], ["/focus", "key=no"], ["/reply", "card=f1"], ["/approve", "card=no"], ["/next", "key=no"], ["/pause", "track=/no"]]) {
    const x = await send(app, path, body);
    assert.equal(x.ok, false, path); assert.equal(x.toast.tone, "stop", path);
  }
});

test("a second action while one runs is refused as JSON", async () => {
  let release; const gate = new Promise((r) => { release = r; });
  const { f, app } = setup({ run: async (cmd) => { if (cmd !== "muster") return {}; await gate; return { code: 0, stdout: "ok" }; } });
  const first = send(app, "/answer", "id=rq1&pick=Send+back");
  while (!musters(f).length) await new Promise((r) => setTimeout(r, 1));
  const no = await send(app, "/answer", "id=rq1&pick=Send+back");
  assert.equal(no.ok, false); assert.match(no.toast.text, /Another action is running/);
  const doc = await send(app, "/doc", "track=/w/feat-x&tab=design");
  assert.deepEqual(doc, { ok: false, said: "Another action is running. Wait, then try again." }); // /doc keeps its own shape (home.js)
  release();
  assert.deepEqual(await first, { ok: true, toast: { tone: "done", title: "Answered: Send back · ok", text: "", sticky: false }, location: "/" });
});

test("focus, reply, approve, retry and refresh answer ok, toast and location", async () => {
  const focused = [], agents = () => [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }];
  const a = setup({ over: { agents, focus: async (x) => { focused.push(x); } }, full: {} });
  launchFailed(a.files);
  assert.deepEqual(rowOf(await home(a.app), "t::/w/feat-x").acts, [{ label: "Open agent", focus: { key: "t::/w/feat-x", repo: "/r/forge" } }]);
  const location = "/?repo=%2Fr%2Fforge";
  assert.deepEqual(await send(a.app, "/focus", "repo=/r/forge&key=t::/w/feat-x"), { ok: true, toast: null, location });
  assert.deepEqual(focused, ["t3"]);
  const done = { tone: "done", title: "Done.", text: "", sticky: false };
  assert.deepEqual(await send(a.app, "/reply", "repo=/r/forge&card=f1&text=hi&expectAsk="), { ok: true, toast: done, location });
  const r = await send(a.app, "/retry", "repo=/r/forge&card=c2");
  assert.deepEqual([r.ok, r.toast.tone, r.location], [true, "done", location]);
  assert.deepEqual(await send(a.app, "/refresh", "repo=/r/forge"), { ok: true, toast: null, location });
  const b = setup({ full: { reply: false, runState: "asking", approve: { text: "x", id: "s1" } } });
  assert.deepEqual(await send(b.app, "/approve", "repo=/r/forge&card=f1&expect=s1&act=allow"), { ok: true, toast: done, location });
  const t = await send(b.app, "/refresh", "repo=/r/forge&track=/w/feat-x&tab=plan");
  assert.equal(t.location, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=plan");
});

test("a tap that worked is ok though an older message still waited", async () => {
  const { app } = setup({ over: { agents: () => [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }] } });
  await app(form("/answer", "id=zz")); // a page with no JSON left its refusal unread
  const r = await send(app, "/focus", "repo=/r/forge&key=t::/w/feat-x");
  assert.equal(r.ok, true); assert.equal(r.toast, null);
  assert.equal((await home(app)).toasts[0].tone, "stop", "the older message still waits for its page");
});

test("a refused Start is JSON with its reason, never the form", async () => {
  const { app } = setup(), body = { repo: "/r/forge", from: "scratch", title: "", way: "full-access", mode: "auto", agent: "codex" };
  for (const brief of ["short", "x".repeat(9000)]) {
    const r = await send(app, "/start", { ...body, brief });
    assert.deepEqual(r, { ok: false, toast: { tone: "stop", title: "That failed", text: "Pick an issue or type a title.", sticky: true } });
  }
  assert.deepEqual((await home(app)).toasts, []);
  assert.deepEqual(await send(app, "/nothing", ""), { ok: false, toast: { tone: "stop", title: "Nothing ran.", text: "", sticky: false } });
});

test("without the JSON header, and on the release origin, a POST answers as before", async () => {
  const { app } = setup({ release: true });
  assert.equal((await app(form("/answer", "id=rq1&pick=Send+back"))).status, 303);
  assert.match((await app(form("/answer", "id=rq1&pick=Merge"))).body, /^<!doctype html>/);
  const r = await app({ ...form("/answer", "id=rel1&pick=Merge", { accept: JSON_TYPE }), release: true });
  assert.match(r.body, /^<!doctype html>/);
});

// GET /api/backlog. The issues are backlog.test.js's.
const mk = (i) => ({ url: `https://github.com/o/forge/issues/${i.number}`, createdAt: "2026-12-01T00:00:00Z", body: "", ...i });
const ISSUES = [
  mk({ number: 1, title: "Alpha", labels: [{ name: "bug" }] }),
  mk({ number: 2, title: "Beta", labels: [{ name: "bug" }, { name: "ui" }] }),
  mk({ number: 3, title: "Paused: Gamma", labels: [{ name: "paused" }], body: "Branch: `feat/gamma`" }),
  mk({ number: 4, title: "[p2] Agent made", labels: [], body: "Found in review.\nFrom PR #9", author: { login: "bot" } }),
];
const blApp = (repos = ["/r/forge"]) => {
  const f = fakeCore();
  f.core.repos = repos.map((root) => ({ root, on: null, error: null, data: { ...emptyData(), nwo: "o/" + root.split("/").pop() } }));
  f.core.loaded = true;
  f.A.cache.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: ISSUES });
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" }) };
};
const backlog = async (app, q = "repo=/r/forge") => {
  const r = await app(rq({ path: "/api/backlog", query: new URLSearchParams(q) }));
  assert.equal(r.status, 200);
  assert.equal(r.headers["content-type"], JSON_TYPE);
  return JSON.parse(r.body);
};
const nums = (d) => d.rows.map((r) => r.number);

test("GET /api/backlog: every issue, its cells, the filters and the chips", async () => {
  const { app } = blApp(), d = await backlog(app);
  assert.deepEqual(nums(d), [1, 2, 3, 4]);
  assert.deepEqual([d.here, d.repos, d.up, d.stale, d.by, d.q, d.total, d.invite], [{ root: "/r/forge", name: "forge" }, [{ root: "/r/forge", label: "forge" }], true, false, "all", "", 4, "No issue matches"]);
  assert.deepEqual(d.filters, [{ key: "all", label: "All", on: true }, { key: "agent", label: "Created by agents", on: false }]); // no login: no Yours
  assert.deepEqual(d.labels, [{ name: "bug", count: 2, on: false }, { name: "paused", count: 1, on: false }, { name: "ui", count: 1, on: false }]);
  const [one, , gamma, agent] = d.rows;
  assert.deepEqual(one, { number: 1, ref: "#1", url: "https://github.com/o/forge/issues/1", title: "Alpha", sub: "", labels: ["bug"], from: null, by: "", age: one.age, start: "Start", text: "1 alpha  bug" });
  assert.match(one.age, /^\d+[mhd]$/);
  assert.equal(gamma.start, "Resume");
  assert.deepEqual([agent.sub, agent.from, agent.by, agent.text], ["Found in review.", "From PR #9", "agent", "4 [p2] agent made found in review. "]);
});

test("GET /api/backlog: a label, a search and the agent filter narrow the rows", async () => {
  const { app } = blApp();
  const bug = await backlog(app, "repo=/r/forge&label=bug");
  assert.deepEqual(nums(bug), [1, 2]);
  assert.deepEqual(bug.labels.filter((l) => l.on), [{ name: "bug", count: 2, on: true }]);
  assert.deepEqual(nums(await backlog(app, "repo=/r/forge&q=alpha")), [1]);
  const none = await backlog(app, "repo=/r/forge&q=nothing&label=bug");
  assert.deepEqual([nums(none), none.invite], [[], 'No issue matches "nothing" with bug']);
  const agent = await backlog(app, "repo=/r/forge&by=agent");
  assert.deepEqual([nums(agent), agent.by, agent.filters.map((f) => f.on)], [[4], "agent", [false, true]]);
  assert.deepEqual(nums(await backlog(app, "repo=/r/forge&by=yours")), [1, 2, 3, 4]); // no login: Yours is All
});

test("GET /api/backlog waits for the first load, as Home does, so a real repository is not a 404", async () => {
  const f = fakeCore();
  f.core.loaded = false;
  f.core.repos = [];
  f.A.cache.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: ISSUES });
  f.core.refreshHome = async () => { await new Promise((r) => setTimeout(r, 40)); f.core.repos = [{ root: "/r/forge", on: null, error: null, data: { ...emptyData(), nwo: "o/forge" } }]; f.core.loaded = true; };
  const app = createApp({ core: f.core, A: f.A, auto: true, script: "/x/dev-loop.sh" });
  assert.deepEqual(nums(await backlog(app)), [1, 2, 3, 4]);
});

test("GET /api/backlog: Yours with a login, no data, no multiplexer, two repositories, an unknown one", async () => {
  const { f, app } = blApp(["/r/forge", "/c/rcai"]);
  f.A.cache.set("forge.gh.me:", { data: "bot" });
  f.A.cache.set("forge.repo.:/r/forge", { worktrees: [] });
  const yours = await backlog(app, "repo=/r/forge&by=yours");
  assert.deepEqual([nums(yours), yours.filters.map((x) => x.key), yours.repos], [[4], ["all", "agent", "yours"], [{ root: "/r/forge", label: "forge" }, { root: "/c/rcai", label: "rcai" }]]);
  f.core.loadIssues = async () => undefined; // gh unavailable: nothing cached
  const empty = await backlog(app, "repo=/c/rcai");
  assert.deepEqual([empty.stale, empty.total, empty.invite, empty.rows], [true, 0, null, []]);
  const r = await app(rq({ path: "/api/backlog", query: new URLSearchParams("repo=/nope") }));
  assert.deepEqual([r.status, r.headers["content-type"], JSON.parse(r.body)], [404, JSON_TYPE, { error: "No such repository." }]);
});

test("GET /api/backlog and /api/start: a first load that has not ended is a 503, not an unknown repository", async () => {
  const f = fakeCore();
  f.core.repos = [];
  f.core.loaded = false;
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  for (const path of ["/api/backlog", "/api/start"]) for (const q of ["repo=/r/forge", ""]) {
    const r = await app(rq({ path, query: new URLSearchParams(q) }));
    assert.deepEqual([r.status, r.headers["content-type"], JSON.parse(r.body)], [503, JSON_TYPE, { error: "Home is still loading." }], path + "?" + q);
  }
});

// GET /api/start. The setups are start.test.js's.
const LOOP = "build-model: opus\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\n";
const gitOk = (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : {});
const withLoop = (text, run = () => ({})) => (cmd, args, opts) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: text } : run(cmd, args, opts));
const start = async (app, q = "repo=/r/forge", status = 200) => {
  const r = await app(rq({ path: "/api/start", query: new URLSearchParams(q) }));
  assert.equal(r.status, status);
  assert.equal(r.headers["content-type"], JSON_TYPE);
  return JSON.parse(r.body);
};

test("GET /api/start: the issues, both questions, the agent kinds and their models", async () => {
  const d = await start(setup({ run: withLoop(LOOP) }).app);
  assert.deepEqual([d.repo, d.repos, d.draft, d.q, d.picked, d.fromIssue, d.way, d.mode, d.agent], [{ root: "/r/forge", name: "forge" }, [{ root: "/r/forge", label: "forge" }], null, "", null, true, "full-access", "ask", "claude"]);
  assert.deepEqual(d.issues.map((i) => [i.number, i.title, typeof i.meta]), [[7, "Seven", "string"]]);
  assert.deepEqual([d.where, d.modeQ], ["Where does it work?", "How much may it decide without you?"]);
  assert.deepEqual([d.ways.map((w) => w[0]), d.modes.map((m) => m[0])], [["full-access", "sandboxed"], ["ask", "auto", "yolo"]]);
  assert.ok([...d.ways, ...d.modes].every((x) => x.length === 3 && x[2]));
  assert.match(d.sandNote, /^This model is for the agent that opens\./);
  assert.deepEqual(d.kinds.map((k) => [k.key, k.name, k.on]), [["claude", "Claude Code", true], ["codex", "Codex", false]]);
  assert.deepEqual(d.kinds[1].models, [{ value: "haiku:gpt-6-luna", label: d.kinds[1].models[0].label, on: false }, { value: "opus:gpt-6.2-sol", label: d.kinds[1].models[1].label, on: true }]);
  assert.equal(d.kinds[1].none, null);
});

test("GET /api/start: a kind with no models says why; picks that were sent come back as the defaults", async () => {
  const { app } = setup({ run: withLoop("build-model: opus\n") });
  const codex = (await start(app)).kinds.find((k) => k.key === "codex");
  assert.deepEqual([codex.models, codex.none], [[], "Codex has no codex-models line in .claude/dev-loop.md."]);
  const d = await start(setup({ run: withLoop(LOOP) }).app, "repo=/r/forge&from=scratch&way=sandboxed&mode=yolo&agent=codex&model.codex=haiku:gone");
  assert.deepEqual([d.fromIssue, d.way, d.mode, d.agent, d.kinds[1].models.map((m) => m.on)], [false, "sandboxed", "yolo", "codex", [true, false]]);
});

test("GET /api/start: a picked issue, a search with no match, a draft, no engine", async () => {
  const { f, app } = setup();
  assert.deepEqual([(await start(app, "repo=/r/forge&issue=7")).picked, (await start(app, "repo=/r/forge&issue=7&q=zzz")).issues.map((i) => i.number)], [7, [7]]); // the picked issue stays in the list
  const none = await start(app, "repo=/r/forge&q=zzz");
  assert.deepEqual([none.issues, none.q, none.fromIssue], [[], "zzz", true]);
  const d = await start(app, "repo=/r/forge&draft=web-home");
  assert.deepEqual([d.draft.slug, d.draft.title, d.issues], ["web-home", "Web home", null]);
  assert.match(d.draft.line, /It starts from the approved design docs\/decisions\/2026-12-06-web-home\.md\./);
  assert.equal(d.sandNote, "A Sandboxed run from a draft uses the engine's model.");
  assert.deepEqual(await start(app, "repo=/r/forge&draft=gone", 410), { error: "That draft is gone." });
  f.store.delete("forge.muster.");
  assert.deepEqual((await start(app)).ways.map((w) => w[0]), ["full-access"]);
});

test("GET /api/start: no repository named gives the list, or the only one; an unknown one is a 404, also when there is only one", async () => {
  const { f, app } = setup();
  assert.equal((await start(app, "")).repo.root, "/r/forge");
  assert.deepEqual(await start(app, "repo=/nope", 404), { error: "No such repository." });
  f.core.repos.push({ ...f.core.repos[0], root: "/q/forge" });
  assert.deepEqual(await start(app, ""), { repo: null, repos: [{ root: "/r/forge", label: "r/forge" }, { root: "/q/forge", label: "q/forge" }] });
  assert.deepEqual(await start(app, "repo=/nope", 404), { error: "No such repository." });
});

const SCRATCH = { repo: "/r/forge", from: "scratch", title: "Fix the thing", way: "full-access", mode: "auto", agent: "codex" };

test("POST /start as JSON: a start that works says so and leads Home", async () => {
  const { f, app } = setup({ run: gitOk }), r = await send(app, "/start", { ...SCRATCH, brief: "x".repeat(9000) });
  assert.equal(f.opened.length, 1);
  assert.deepEqual([r.ok, r.toast.tone, r.location], [true, "done", "/?repo=%2Fr%2Fforge"]);
  assert.match(r.toast.title, /^Agent started in /);
  seed(f); // the fake's read of Home's data found nothing
  assert.deepEqual(await send(app, "/start", SCRATCH), { ok: false, toast: { tone: "stop", title: "That failed", text: "That was started already.", sticky: true } });
});

test("POST /start as JSON: a start that worked is ok, also when the read of Home's data after it failed", async () => {
  const { f, app } = setup({ run: gitOk });
  f.core.refreshHome = async () => { throw new Error("gh down"); };
  const r = await send(app, "/start", SCRATCH);
  assert.equal(f.opened.length, 1);
  assert.deepEqual([r.ok, r.toast.tone], [true, "done"]);
});

test("POST /start as JSON: every refusal is its reason alone, and nothing starts", async () => {
  for (const [over, why] of [[{ agent: "omp" }, "That agent is not installed now. Pick again."], [{ title: "" }, "Pick an issue or type a title."], [{ repo: "/nope" }, "That repository is not known now. Nothing started."],
    [{ draft: "gone" }, "That draft is gone."], [{ custom: "1", "model.codex": "haiku:gpt-old" }, "haiku is now gpt-6-luna for Codex, not the model the page showed. Nothing started. Pick again."]]) {
    const { f, app } = setup({ run: withLoop(LOOP, gitOk) });
    assert.deepEqual(await send(app, "/start", { ...SCRATCH, ...over }), { ok: false, toast: { tone: "stop", title: "That failed", text: why, sticky: true } });
    assert.equal(f.opened.length, 0, why);
  }
});

test("GET /, /backlog and /start answer the app's shell with the page's title; /app is gone", async () => {
  const { app } = setup();
  const get = (path, q = "repo=/r/forge") => app(rq({ path, query: new URLSearchParams(q) }));
  const shells = [];
  for (const [path, title] of [["/", "Home"], ["/backlog", "Backlog"], ["/start", "Start work"]]) {
    const r = await get(path);
    assert.equal(r.status, 200, path);
    assert.ok(r.body.includes(`<title>${title}</title>`), path);
    assert.ok(r.body.includes('<div id="app"></div>') && r.body.includes('<script type="module" src="/app/main.js"></script>'), path);
    assert.ok(!r.body.includes("/home.js") && !r.body.includes("<iframe"), path);
    shells.push(r.body.replace(/<title>.*<\/title>/, ""));
  }
  assert.equal(new Set(shells).size, 1);
  for (const p of ["/app", "/app/backlog", "/app/start"]) assert.equal((await get(p)).status, 404, p);
});

test("a message that waits for Home (a track that is gone) shows as a toast in the first GET /api/home, once", async () => {
  const { app } = setup();
  const lost = await app(rq({ path: "/track", query: new URLSearchParams("repo=/r/forge&path=/w/nope") }));
  assert.equal(lost.status, 303);
  const to = new URL(lost.headers.location, "http://x");
  const first = await home(app, to.searchParams.toString());
  assert.equal(first.toasts.length, 1);
  assert.match(first.toasts[0].title, /gone/);
});
