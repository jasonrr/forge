// GET /api/home (Home as data) and the JSON answer of every POST: what the app in the browser reads.
import { test } from "node:test";
import assert from "node:assert/strict";
import { openShell } from "./shell.js";
import { createApp, actsOf } from "./server.js";
import { readFileSync } from "node:fs";
import { RELEASE_ELSEWHERE, repoIcon } from "./model.js";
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

test("GET /api/home: t holds a row's facts, null for an issue, and the Track page has the same", async () => {
  const activity = { step: 300, end: 1000, tools: [2], failed: [0], waiting: [0], commits: [1] };
  const { f, app } = setup({ full: { worktree: "/w/feat-x", branch: "feat/x", runState: "working", actor: "session", phase: "build", activity }, over: { relays: () => [{ id: "a1", state: "working", track: "/w/feat-x", model: "opus" }, { id: "a2", state: "idle", track: null, model: "fable" }] } });
  const d = await home(app), t = rowOf(d, "run::f1:/r/forge").t, repo = { root: "/r/forge", label: "forge", icon: "hammer" };
  assert.deepEqual(t, { repo, branch: "feat/x", status: { group: "work", sub: null }, title: "Full access run", line: "it waits", phase: { at: 2, word: "Building" }, plan: null, issue: null, issues: [], issueRepo: "o/forge", runs: { where: "forge", model: "opus" }, pr: null, last: t.last, activity });
  assert.ok(Number.isInteger(t.last));
  assert.deepEqual(rowOf(d, "run::c1:/r/forge").t.status, { group: "needs", sub: "merge" });
  assert.deepEqual(rowOf(d, "run::c1:/r/forge").t.runs, { where: null, model: null }); // it has no worktree: a relay with no track is not its own
  assert.deepEqual(rowOf(d, "run::c2:/r/forge").t.status, { group: "stuck", sub: null });
  assert.deepEqual([rowOf(d, "draft::/r/forge:web-home").t.status.group, rowOf(d, "draft::/r/forge:web-home").t.phase], ["idle", { at: 0, word: "Designing" }]);
  assert.equal(rowOf(d, "backlog:#7").t, null);
  assert.deepEqual(d.repos[0].counts, { working: 1, needs: 2 });
  const track = JSON.parse((await app(rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x") }))).body);
  assert.deepEqual(track.t, t);
  f.store.get("forge.muster.").files.requests.push({ backend: "files", id: "k1", kind: "cleanup", run_card: null, questions: [{ text: "Keep it?" }], choices: [["Back up and remove"]], repo: "o/gone" });
  const kept = (await home(app)), row = rowOf(kept, "cleanup::k1");
  assert.deepEqual([row.t.repo.root, row.t.repo.label, row.t.status], [null, "gone", { group: "needs", sub: "other" }]);
  assert.deepEqual(kept.repos[0].counts, { working: 1, needs: 2 }); // a row with no root counts for no repository
});

test("GET /api/home: a repository's icon line is read for each repository, also one with no row, once a minute", async () => {
  const landed = () => new Promise((r) => setTimeout(r, 20));
  const run = (cmd, args, opts) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: opts.cwd === "/r/show" ? "icon: anchor\n" : "icon: rocket\n" } : {});
  const { f, app } = setup({ run });
  f.core.repos.push({ ...f.core.repos[0], root: "/r/show", data: { ...emptyData() } });
  assert.deepEqual((await home(app)).repos.map((r) => r.icon), ["rocket", "leaf"]); // it has no row: its read runs beside the draw, and its name picks the icon until then
  await landed();
  const d = await home(app);
  assert.deepEqual([d.repos.map((r) => r.icon), Object.keys(d.art)], [["rocket", "anchor"], ["rocket"]]); // anchor is one of the 12
  await landed();
  assert.deepEqual(f.calls.filter((c) => c.cmd === "bash").map((c) => c.opts.cwd).sort(), ["/r/forge", "/r/show"]);
});

test("GET /api/home: a dev-loop read that never ends holds up no draw for a repository with no row", async () => {
  const run = (cmd, args, opts) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? opts.cwd === "/r/show" ? new Promise(() => {}) : { code: 0, stdout: "" } : {});
  const { f, app } = setup({ run });
  f.core.repos.push({ ...f.core.repos[0], root: "/r/show", data: { ...emptyData() } });
  for (let i = 0; i < 3; i++) assert.deepEqual((await home(app)).repos.map((r) => r.icon), ["hammer", "leaf"]);
  assert.equal(f.calls.filter((c) => c.cmd === "bash" && c.opts.cwd === "/r/show").length, 1); // the next draws start no second read
});

test("up of GET /api/home and /api/backlog is true when any place can open an agent; a button that needs the default place is there, off with its reason, while that one is down", async () => {
  for (const [up, want, first] of [[(how) => how === "forge", true, "off"], [(how) => how !== "forge", true, "post"], [() => false, false, "off"]]) {
    const { app } = setup({ over: { up } });
    const h = await home(app), step = h.lanes.flatMap((l) => l.rows).find((r) => r.key === "t::/w/feat-x").acts[0];
    assert.deepEqual([h.up, step.label, first in step], [want, "Start", true]);
    if (step.off) assert.deepEqual(step, { label: "Start", off: "No Herdr window is open on this machine." }); // nothing to send
    assert.equal(JSON.parse((await app(rq({ path: "/api/backlog", query: new URLSearchParams("repo=/r/forge") }))).body).up, want);
    for (const path of ["/next", "/pause"]) assert.equal((await send(app, path, { repo: "/r/forge", key: "t::/w/feat-x", track: "/w/feat-x", branch: "feat/x", step: "Start" })).ok, path === "/next" && !step.off, path); // the step's tap goes first, so Pause is refused also where it could run
  }
});

test("GET /api/home gives the page's own facts", async () => {
  const { app } = setup();
  const d = await home(app);
  assert.deepEqual(d.here, { root: "/r/forge", name: "forge" });
  assert.deepEqual(d.repos, [{ root: "/r/forge", label: "forge", icon: "hammer", url: null, counts: { working: 0, needs: 2 } }]);
  assert.deepEqual(d.machines.map((m) => [m.name, m.reading, m.rows]), [["mini", true, []]]); // no page is open: nothing read it
  assert.deepEqual([d.countKnown, d.loaded, d.refreshing, d.up, d.codeChanged], [true, true, false, true, false]);
  assert.deepEqual([d.warns, d.toasts, d.links], [[], [], [{ name: "mini", url: "https://mini.example" }]]);
  assert.deepEqual(d.lanes.map((l) => l.key), ["needs", "flight", "planned", "backlog", "done"]);
  assert.deepEqual(d.picks["/r/forge"].map((p) => [p.key, p.name, p.models[0]]), [["claude", "Claude Code", { value: "claude:", label: "Default" }], ["codex", "Codex", { value: "codex:", label: "Default" }]]);
});

test("two folders with one name get a longer label", async () => {
  const { f, app } = setup();
  f.core.repos.push({ ...f.core.repos[0], root: "/q/forge", data: { ...f.core.repos[0].data, worktrees: [], drafts: [] } });
  assert.deepEqual((await home(app)).repos.map((r) => [r.root, r.label, r.icon, r.counts]), [["/r/forge", "r/forge", "hammer", { working: 0, needs: 2 }], ["/q/forge", "q/forge", "hammer", { working: 0, needs: 0 }]]); // a repository with no row has zeros
});

test("a request in Needs you is data: its html, its choices, its typed answer", async () => {
  const { files, app } = setup();
  Object.assign(files.requests[0], { tool: "t", note: "n", unready: { label: "Send back", why: "no", stuck: false } });
  files.requests[0].questions[0].hints = ["all of it", ""];
  const [q] = rowOf(await home(app), "run::c1:/r/forge").ask.requests;
  assert.deepEqual({ ...q, questions: undefined }, { id: "rq1", kind: "build", caption: "Review", tool: "t", note: "n", permission: null, questions: undefined, typed: "or type what to change: it is sent back", cleanup: null });
  assert.equal(q.questions[0].multi, false);
  assert.ok(q.questions[0].html.includes("Merge &lt;b&gt;it&lt;/b&gt;?"));
  assert.deepEqual(q.questions[0].choices, [{ label: "Merge", hint: "all of it", rec: true, disabled: false, merge: true }, { label: "Send back", hint: "", rec: false, disabled: true, off: "<p>no.</p>\n", stuck: false }]);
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

test("a Full access run's why is plain text in its facts: its markup stays as typed", async () => {
  const why = "the agent asks you: <b>x</b> & [a](http://b)";
  const row = (await home(setup({ full: { runState: "asking", why } }).app)).lanes.flatMap((l) => l.rows).find((r) => r.key.startsWith("run::f1"));
  assert.ok(row.t.line.includes("<b>x</b> & [a](http://b)"), row.t.line);
});

test("rows carry their place, their card and their buttons", async () => {
  const { files, app } = setup();
  launchFailed(files);
  files.problems = [ACTIVATE];
  const d = await home(app), track = rowOf(d, "t::/w/feat-x"), issue = rowOf(d, "backlog:#7"), repo = "/r/forge";
  assert.equal(track.href, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x");
  assert.equal(track.lane, "flight"); assert.equal(track.root, repo); assert.equal(track.card, null);
  assert.deepEqual(track.acts, [{ label: "Start", post: "/next", fields: { key: "t::/w/feat-x", repo, branch: "feat/x", step: "Start" }, pick: true }]);
  assert.deepEqual([issue.card, issue.t, issue.url, issue.urlLabel, issue.ask], [null, null, "https://github.com/o/forge/issues/7", "Open on GitHub", null]);
  assert.deepEqual(issue.acts, [{ label: "Start", cls: "btn", href: "/start?repo=%2Fr%2Fforge&issue=7" }]);
  assert.deepEqual(rowOf(d, "run::c2:/r/forge").acts, [{ label: "Try again", post: "/retry", fields: { card: "c2", repo } }, { label: "Archive", post: "/archive", fields: { card: "c2", repo } }]);
  const activate = d.lanes.flatMap((l) => l.rows).find((r) => r.key.includes("t_m:activation"));
  assert.deepEqual(activate.acts, [{ label: "Done", post: "/activated", fields: { card: "t_m:activation", repo }, nokey: true }]);
  assert.deepEqual(activate.card.parts.map((p) => p.label), [null]); assert.ok(activate.card.parts[0].html.includes("Merged; activation not verified."));
});

test("a link that is not https is not in the data", async () => {
  const { f, app } = setup();
  f.store.get(f.core.issuesKey(null, "/r/forge")).data[0].url = "javascript:alert(1)";
  assert.equal(rowOf(await home(app), "backlog:#7").url, null);
});

// What app/ reads of Home's data. A text that no page draws goes stale unseen, and a later change is made in it (#871): a new field needs its reader in app/ first.
test("GET /api/home sends only what a page reads", async () => {
  const { files, app } = setup();
  files.problems = [ACTIVATE];
  const d = await home(app);
  assert.deepEqual(Object.keys(d).sort(), ["codeChanged", "countKnown", "engineDown", "here", "lanes", "links", "loaded", "machines", "picks", "refreshing", "repos", "toasts", "up", "warns"]);
  assert.equal(d.repos[0].url, null); // the fake repository has no GitHub address
  for (const l of d.lanes) assert.deepEqual(Object.keys(l), ["key", "rows"], l.key);
  for (const r of d.lanes.flatMap((l) => l.rows)) {
    assert.deepEqual(Object.keys(r).sort(), ["acts", "ask", "card", "deliveries", "href", "key", "lane", "root", "t", "title", "url", "urlLabel"], r.key);
    if (r.card) assert.deepEqual(Object.keys(r.card), ["parts"], r.key);
  }
  const src = ["logic", "main", "views"].map((n) => readFileSync(new URL(`./app/${n}.js`, import.meta.url), "utf8")).join("\n");
  for (const k of Object.keys(d)) assert.match(src, new RegExp(`\\bhome\\??\\.${k}\\b`), k);
});

test("with no work the lanes are empty; a failed source is named, and its count is not known", async () => {
  const { f, files, app } = setup();
  Object.assign(files, { runs: [], requests: [] });
  Object.assign(f.core.repos[0].data, { drafts: [], worktrees: [] });
  const d = await home(app);
  assert.deepEqual(["needs", "flight", "done"].map((k) => lane(d, k).rows.length), [0, 0, 0]);
  assert.deepEqual([d.warns, d.countKnown], [[], true]);
  f.core.homeErr = "gh failed";
  const e = await home(app);
  assert.deepEqual([e.warns[0], e.countKnown], ["gh failed", false]);
  f.core.loaded = false;
  assert.equal((await home(app)).loaded, false);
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
  assert.equal(html, 3);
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

test("a second start while one runs, and a second answer to one request, are refused as JSON", async () => {
  let release, opening = false; const gate = new Promise((r) => { release = r; });
  const { f, app } = setup({ over: { openAgent: async (o) => { opening = true; await gate; return { folder: o.folder }; } }, run: async (cmd) => { if (cmd !== "muster") return {}; await gate; return { code: 0, stdout: "ok" }; } });
  const start = send(app, "/next", "key=t::/w/feat-x&repo=/r/forge&branch=feat/x&step=Start"), first = send(app, "/answer", "id=rq1&pick=Send+back");
  for (let i = 0; i < 2000 && (!musters(f).length || !opening); i++) await new Promise((r) => setTimeout(r, 1));
  const no = await send(app, "/answer", "id=rq1&pick=Send+back");
  assert.equal(no.ok, false); assert.match(no.toast.text, /This answer is still running/);
  const busy = await send(app, "/refresh", "repo=/r/forge");
  assert.equal(busy.ok, false); assert.match(busy.toast.text, /Another action is running/);
  const doc = await send(app, "/doc", "track=/w/feat-x&tab=design");
  assert.deepEqual(doc, { ok: false, said: "Another action is running. Wait, then try again." }); // /doc keeps its own shape: { ok, said }
  release();
  assert.equal((await start).ok, true);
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
    assert.deepEqual(r, { ok: false, field: "what", toast: { tone: "stop", title: "That failed", text: "Pick an issue or type a title.", sticky: true } });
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
  assert.deepEqual(one, { number: 1, ref: "#1", url: "https://github.com/o/forge/issues/1", title: "Alpha", body: "", sub: "", labels: ["bug"], from: null, by: "", age: one.age, start: "Start", text: "1 alpha  bug" });
  assert.match(one.age, /^\d+[mhd]$/);
  assert.equal(gamma.start, "Resume");
  assert.equal(agent.body, "Found in review.\nFrom PR #9");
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

test("GET /api/start: the issues, the modes, the places, and their agent kinds and models", async () => {
  const d = await start(setup({ run: withLoop(LOOP) }).app), kinds = d.places[0].kinds;
  assert.deepEqual(Object.keys(d).sort(), ["defaultHarness", "draft", "issues", "mode", "modes", "place", "places", "repo", "repos", "sandNote"]);
  assert.deepEqual([d.repo, d.repos, d.draft, d.place, d.mode], [{ root: "/r/forge", name: "forge" }, [{ root: "/r/forge", label: "forge", icon: repoIcon("/r/forge") }], null, "terminal", "ask"]);
  assert.deepEqual(d.issues.map((i) => [i.number, i.title, typeof i.meta]), [[7, "Seven", "string"]]);
  assert.deepEqual([d.places.map((p) => p.key), d.modes.map((m) => m[0])], [["terminal", "forge", "sandboxed"], ["ask", "auto", "yolo"]]);
  assert.ok(d.places.every((p) => p.label && p.text) && d.modes.every((x) => x.length === 3 && x[2]));
  assert.match(d.sandNote, /^This model is for the agent that opens\./);
  assert.deepEqual(kinds.map((k) => [k.key, k.name, k.on]), [["claude", "Claude Code", true], ["codex", "Codex", false]]);
  assert.deepEqual([kinds[1].models.map((m) => m.value), kinds[1].none], [["haiku:gpt-6-luna", "opus:gpt-6.2-sol"], null]);
});

test("GET /api/start and /api/track carry the drawing of a chosen icon", async () => {
  const landed = () => new Promise((r) => setTimeout(r, 20));
  const { app } = setup({ run: withLoop("icon: rocket\n"), full: { worktree: "/w/feat-x", branch: "feat/x" } });
  await start(app); await landed();
  const d = await start(app), track = JSON.parse((await app(rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x") }))).body);
  assert.deepEqual([d.repos[0].icon, Object.keys(d.art), track.t.repo.icon, Object.keys(track.art)], ["rocket", ["rocket"], "rocket", ["rocket"]]);
});

test("GET /api/settings names each folder's icon with its drawing, and a folder that hangs holds up nothing", async () => {
  const state = { version: "v", exists: true, user: null, values: {}, repos: [{ slug: "o/forge", path: "/r/forge" }, { slug: "o/slow", path: "/r/slow" }] };
  const run = (cmd, args, opts) => (cmd === "muster" ? { code: 0, stdout: JSON.stringify(state) } : cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? (opts.cwd === "/r/slow" ? new Promise(() => {}) : { code: 0, stdout: "icon: rocket\n" }) : { code: 0, stdout: "" });
  const { app } = setup({ run });
  const d = JSON.parse((await app(rq({ path: "/api/settings" }))).body);
  assert.deepEqual([d.icons, Object.keys(d.art)], [{ "/r/forge": "rocket", "/r/slow": repoIcon("/r/slow") }, ["rocket"]]);
});

test("GET /api/settings/repo carries the drawing of its own icon", async () => {
  for (const [icon, art] of [["rocket", ["rocket"]], ["anchor", null], [undefined, null], ["nope", null]]) {
    const f = fakeCore(); seed(f);
    const app = createApp({ core: f.core, A: { ...f.A, exec: async () => ({ code: 0, stdout: JSON.stringify({ repos: [{ path: "/r/forge" }], values: {} }) }) }, auto: false, script: "/x/dev-loop.sh", repositories: { read: async () => ({ version: "r", values: { icon } }) } });
    const d = JSON.parse((await app(rq({ path: "/api/settings/repo", query: new URLSearchParams("path=/r/forge") }))).body);
    assert.deepEqual(d.art && Object.keys(d.art), art ?? undefined, String(icon));
  }
});

test("GET /api/start: a kind with no models says why; picks that were sent come back as the defaults", async () => {
  const { app } = setup({ run: withLoop("build-model: opus\n") });
  const codex = (await start(app)).places[0].kinds.find((k) => k.key === "codex");
  assert.deepEqual([codex.models, codex.none], [[], "Codex has no codex-models line in .claude/dev-loop.md."]);
  const d = await start(setup({ run: withLoop(LOOP) }).app, "repo=/r/forge&way=sandboxed&mode=yolo&agent=codex");
  assert.deepEqual([d.place, d.mode, d.places[2].kinds.map((k) => k.on)], ["sandboxed", "yolo", [false, true]]);
});

test("GET /api/start: a draft, no engine", async () => {
  const { f, app } = setup();
  const d = await start(app, "repo=/r/forge&draft=web-home");
  assert.deepEqual([d.draft.slug, d.draft.title, d.issues], ["web-home", "Web home", null]);
  assert.match(d.draft.line, /It starts from the approved design docs\/decisions\/2026-12-06-web-home\.md\./);
  assert.equal(d.sandNote, "A Sandboxed run from a draft uses the engine's model.");
  assert.deepEqual(await start(app, "repo=/r/forge&draft=gone", 410), { error: "That draft is gone." });
  f.store.delete("forge.muster.");
  assert.deepEqual((await start(app)).places.map((p) => !p.off), [true, true, false]);
});

test("GET /api/start: no repository named gives the list, or the only one; an unknown one is a 404, also when there is only one", async () => {
  const { f, app } = setup();
  assert.equal((await start(app, "")).repo.root, "/r/forge");
  assert.deepEqual(await start(app, "repo=/nope", 404), { error: "No such repository." });
  f.core.repos.push({ ...f.core.repos[0], root: "/q/forge" });
  assert.deepEqual(await start(app, ""), { repo: null, repos: [{ root: "/r/forge", label: "r/forge", icon: repoIcon("/r/forge") }, { root: "/q/forge", label: "q/forge", icon: repoIcon("/q/forge") }] });
  assert.deepEqual(await start(app, "repo=/nope", 404), { error: "No such repository." });
});

const SCRATCH = { repo: "/r/forge", from: "scratch", title: "Fix the thing", way: "full-access", mode: "auto", agent: "codex" };

test("POST /start as JSON: a start that works says so and leads Home", async () => {
  const { f, app } = setup({ run: gitOk }), r = await send(app, "/start", { ...SCRATCH, brief: "x".repeat(9000) });
  assert.equal(f.opened.length, 1);
  assert.deepEqual([r.ok, r.toast.tone, r.location], [true, "done", "/?repo=%2Fr%2Fforge"]);
  assert.match(r.toast.title, /^Agent started in /);
  seed(f); // the fake's read of Home's data found nothing
  assert.deepEqual(await send(app, "/start", SCRATCH), { ok: false, field: "what", toast: { tone: "stop", title: "That failed", text: "That was started already.", sticky: true } });
});

test("POST /start as JSON: a start that worked is ok, also when the read of Home's data after it failed", async () => {
  const { f, app } = setup({ run: gitOk });
  f.core.refreshHome = async () => { throw new Error("gh down"); };
  const r = await send(app, "/start", SCRATCH);
  assert.equal(f.opened.length, 1);
  assert.deepEqual([r.ok, r.toast.tone], [true, "done"]);
});

test("POST /start as JSON: every refusal is its reason alone, and nothing starts", async () => {
  for (const [over, why, field] of [[{ agent: "omp" }, "That agent is not installed now. Pick again.", "kind"], [{ title: "" }, "Pick an issue or type a title.", "what"], [{ repo: "/nope" }, "That repository is not known now. Nothing started.", "repo"],
    [{ draft: "gone" }, "That draft is gone."], [{ custom: "1", "model.codex": "haiku:gpt-old" }, "haiku is now gpt-6-luna for Codex, not the model the page showed. Nothing started. Pick again.", "model"]]) {
    const { f, app } = setup({ run: withLoop(LOOP, gitOk) });
    assert.deepEqual(await send(app, "/start", { ...SCRATCH, ...over }), { ok: false, ...(field ? { field } : {}), toast: { tone: "stop", title: "That failed", text: why, sticky: true } });
    assert.equal(f.opened.length, 0, why);
  }
});

test("GET /, /backlog, /done and /start answer the app's shell with the page's title; /app is gone", async () => {
  const { app } = setup();
  const get = (path, q = "repo=/r/forge") => app(rq({ path, query: new URLSearchParams(q) }));
  const shells = [];
  for (const [path, title] of [["/", "Home"], ["/backlog", "Backlog"], ["/done", "Done this week"], ["/start", "Start work"]]) {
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
  const lost = await app(rq({ path: "/api/track", query: new URLSearchParams("repo=/r/forge&path=/w/nope") }));
  assert.equal(lost.status, 404);
  const to = new URL(JSON.parse(lost.body).location, "http://x");
  const first = await home(app, to.searchParams.toString());
  assert.equal(first.toasts.length, 1);
  assert.match(first.toasts[0].title, /gone/);
});

// GET /api/track. The track is track.test.js's: /w/feat-x with a design, a plan, pull request #12 that closes #7.
const PLAN = "# Plan\n\n## Task 1\n**First thing**\n\n## Task 2\n**Second thing**\n", PLACE = { repo: "/r/forge", track: "/w/feat-x" };
const TRACK_AT = (tab = "design") => `/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=${tab}`;
const trackSetup = ({ readTerminal, texts = {}, docs, run = null, requests = [], relays = [], agents = [], up = true, mockups = [], sh = { code: 0, stdout: mockups.join("\n") + "\n" } } = {}) => {
  const f = fakeCore({ readText: async (p) => { const t = { "/w/feat-x/d.md": "# The design\n\n**bold**", "/w/feat-x/p.md": PLAN, ...texts }[p]; if (t === undefined) throw new Error("no file " + p); return t; }, relays: () => relays, agents: () => agents, up: () => up }, (cmd, args) =>
    cmd === "sh" ? sh : cmd === "git" ? (args.includes("--show-current") ? {} : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd it\nb2\t3 hours ago\tFirst\n" }) : cmd === "muster" ? { code: 0, stdout: "Done." }
      : args[0] === "pr" ? { code: 0, stdout: '{"body":"About **it**"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  seed(f);
  const d = f.core.repos[0].data, files = f.store.get("forge.muster.").files;
  d.docs["/w/feat-x"] = { ...(docs ?? { design: "d.md", plan: "p.md", designText: "" }), mockups };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [x] T1\n- [ ] T2\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  if (run) files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", ...run });
  files.requests.push(...requests);
  return { f, d, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x", readTerminal }) };
};
const track = async (app, q = {}, status = 200) => {
  const r = await app(rq({ path: "/api/track", query: new URLSearchParams({ repo: "/r/forge", path: "/w/feat-x", tab: "design", ...q }) }));
  assert.equal(r.status, status);
  assert.equal(r.headers["content-type"], JSON_TYPE);
  return JSON.parse(r.body);
};
const FULL = { card: "f1", kind: "full-access", runState: "waiting", actor: "human", why: "it waits", reply: true, state: "running", worktree: "/w/feat-x" };
const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
const MERGE = { id: "rq9", kind: "build", backend: "files", run_card: "c9", questions: [{ text: "Merge it?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" };

test("GET /api/track: missing tab follows chat availability, explicit and invalid tabs do not", async () => {
  const read = async (app, tab) => {
    const query = new URLSearchParams({ repo: PLACE.repo, path: PLACE.track });
    if (tab !== undefined) query.set("tab", tab);
    return JSON.parse((await app(rq({ path: "/api/track", query }))).body).place.tab;
  };
  const chat = trackSetup({ relays: [RELAY] }).app, noChat = trackSetup().app;
  assert.deepEqual(await Promise.all([read(chat), read(noChat), read(chat, "overview"), read(chat, "invalid")]), ["chat", "overview", "overview", "overview"]);
});

test("GET /api/track: chat has its own overview facts", async () => {
  const { app, f } = trackSetup({ relays: [RELAY] });
  f.store.set("forge.gh.issue::/r/forge:7", { at: Date.now(), data: { number: 7, title: "Seven", url: "https://github.com/o/forge/issues/7", state: "OPEN" } });
  const d = await track(app, { tab: "chat" });
  assert.equal(d.pane.kind, "chat");
  assert.deepEqual(d.overview.tasks.map((t) => t.title), ["First thing", "Second thing"]);
  assert.equal(d.overview.issues[0].url, "https://github.com/o/forge/issues/7");
});

test("GET /api/track: the Overview read error stays separate from the open view", async () => {
  const { app } = trackSetup({ relays: [RELAY], docs: { design: "d.md", plan: "missing.md", designText: "" } });
  for (const tab of ["chat", "design", "plan", "overview"]) {
    const d = await track(app, { tab });
    assert.match(d.overview.error, /^can't read missing\.md:/, tab);
    if (tab === "overview" || tab === "plan") assert.equal(d.error, d.overview.error);
    else assert.equal(d.error, null, tab);
  }
});

test("GET /api/track: the bar, the tabs, the design and the rail", async () => {
  const { app } = trackSetup({ agents: [{ address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }] }), d = await track(app);
  assert.deepEqual([d.title, d.sub, d.place, d.error, d.toasts, d.refreshing, d.codeChanged, d.chat], ["Feature x", "forge · feat/x", { ...PLACE, tab: "design" }, null, [], false, false, null]);
  assert.deepEqual(d.tabs.map((t) => [t.key, t.label, t.count, t.on, t.empty]), [["overview", "Overview", "", false, false], ["chat", "Chat", "", false, true], ["terminal", "Terminal", "", false, false], ["plan", "Plan", "1/2", false, false], ["design", "Design", "", true, false], ["pr", "PR", "#12", false, false]]);
  assert.deepEqual({ ...d.pane, html: "" }, { kind: "doc", html: "", editable: true, edit: null, tasks: [], mockups: [], step: false });
  assert.ok(d.pane.html.includes("<h1>The design</h1>") && d.pane.html.includes("<strong>bold</strong>"));
  const s = d.rail.state;
  assert.deepEqual([s.plan, s.pr.number, s.agents], [{ done: 1, total: 2, current: null }, 12, [{ address: "t3", status: "idle", tone: "idle" }]]);
  assert.ok(s.label && s.headline && typeof s.text === "string");
  assert.deepEqual([d.rail.deliveries, d.rail.ask], [[], null]);
  assert.deepEqual(d.picks.map((p) => p.key), ["claude", "codex"]);
  const over = await track(app, { tab: "nope" });
  assert.deepEqual([over.place.tab, over.tabs.find((t) => t.on).key, over.pane, over.rail.state.plan.current], ["overview", "overview", { kind: "overview", issues: [{ ref: "#7", title: "Seven", meta: "open", url: "https://github.com/o/forge/issues/7" }], tasks: [{ n: 1, title: "First thing", done: true }, { n: 2, title: "Second thing", done: false }] }, "Second thing"]);
});

test("GET /api/track: six tabs on every track, the mockups are in the Design tab's pane, and tab=mockups is no tab", async () => {
  const six = ["overview", "chat", "terminal", "plan", "design", "pr"], ids = ["x-mockup/n.md", "x-mockup/a.html"];
  const texts = { "/w/feat-x/docs/decisions/x-mockup/n.md": "# n", "/w/feat-x/docs/decisions/x-mockup/a.html": "<b>one</b>" };
  const { app } = trackSetup({ texts, mockups: ids });
  for (const tab of six) assert.deepEqual((await track(app, { tab })).tabs.map((t) => t.key), six, tab);
  const design = await track(app);
  assert.deepEqual([design.pane.mockups.map((m) => m.id), design.tabs[4].count, design.tabs[4].empty], [ids, "", false]);
  assert.ok(design.pane.html.includes("<h1>The design</h1>"));
  assert.deepEqual((await track(app, { tab: "plan" })).pane.mockups, []);
  const gone = await track(app, { tab: "mockups" });
  assert.deepEqual([gone.place.tab, gone.pane.kind], ["overview", "overview"]);
});

test("GET /api/track: mockups with no design: the Design tab is not empty, from every tab", async () => {
  const docs = { design: null, plan: null, designText: "" }, id = "x-mockup/n.md", texts = { ["/w/feat-x/docs/decisions/" + id]: "# n" };
  const { app } = trackSetup({ texts, docs, mockups: [id] });
  for (const tab of ["overview", "design"]) assert.equal((await track(app, { tab })).tabs[4].empty, false, tab);
  const d = await track(app);
  assert.deepEqual([d.error, d.pane.html, d.pane.editable, d.pane.mockups.map((m) => m.id)], [null, null, false, [id]]);
  const bare = await track(trackSetup({ docs }).app);
  assert.deepEqual([bare.tabs[4].empty, bare.pane.mockups], [true, []]);
});

test("GET /api/track: a mockup list that failed is in the Design tab's pane, the tab is not empty, and GET /mockup is not there", async () => {
  const { app } = trackSetup({ docs: { design: null, plan: null, designText: "" }, sh: { code: 1 } }), d = await track(app);
  assert.deepEqual([d.pane.mockupsError, d.pane.mockups, d.tabs[4].empty], ["The mockups could not be listed.", [], false]);
  const r = await app(rq({ path: "/mockup", query: new URLSearchParams({ repo: "/r/forge", path: "/w/feat-x", f: "x-mockup/a.html" }) }));
  assert.equal(r.status, 404);
});

test("GET /api/track: a mockup is markdown as locked HTML, an HTML file as an address that changes with its text, or the reason it cannot be read", async () => {
  const ids = ["x-mockup/n.md", "x-mockup/a.html", "x-mockup/gone.html"];
  const texts = { "/w/feat-x/docs/decisions/x-mockup/n.md": "<script>x</script>\n\n![p](a.png)\n\n**bold**", "/w/feat-x/docs/decisions/x-mockup/a.html": "<b>one</b>" };
  const read = async (t) => (await track(trackSetup({ texts: t, mockups: ids }).app)).pane.mockups;
  const [md, html, gone] = await read(texts);
  assert.deepEqual([md.id, md.name, md.kind, Object.keys(md)], ["x-mockup/n.md", "n.md", "md", ["id", "name", "kind", "html"]]);
  assert.ok(md.html.includes("<strong>bold</strong>") && !md.html.includes("<script") && !md.html.includes("<img"), md.html);
  const { src, ...rest } = html;
  assert.deepEqual(rest, { id: "x-mockup/a.html", name: "a.html", kind: "html" });
  assert.match(src, /^\/mockup\?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&f=x-mockup%2Fa\.html&v=[0-9a-z]+$/);
  assert.deepEqual([gone.id, gone.name, gone.kind, Object.keys(gone)], ["x-mockup/gone.html", "gone.html", "html", ["id", "name", "kind", "error"]]);
  assert.equal((await read(texts))[1].src, src);
  assert.notEqual((await read({ ...texts, "/w/feat-x/docs/decisions/x-mockup/a.html": "<b>two</b>" }))[1].src, src);
});

test("GET /api/track: the plan, the pull request and the issues", async () => {
  const { app } = trackSetup(), plan = await track(app, { tab: "plan" }), pr = await track(app, { tab: "pr" }), issues = await track(app, { tab: "issues" });
  assert.deepEqual([plan.pane.kind, plan.pane.tasks], ["doc", [{ n: 1, title: "First thing", done: true }, { n: 2, title: "Second thing", done: false }]]);
  assert.equal(plan.rail.state.plan.current, "Second thing");
  assert.deepEqual(pr.pane, { kind: "pr", row: { ref: "#12", title: "Feature x", meta: "open", url: "https://github.com/o/forge/pull/12" }, html: pr.pane.html });
  assert.ok(pr.pane.html.includes("<strong>it</strong>"));
  assert.equal(issues.place.tab, "overview");
  assert.deepEqual(issues.pane.tasks, plan.pane.tasks);
  assert.equal(issues.pane.issues[0].ref, "#7");
});

test("GET /api/track: an empty tab is marked as empty, and only the one the step fills has the step", async () => {
  const { d, app } = trackSetup({ docs: { design: null, plan: null, designText: "" } });
  d.prs = [];
  assert.deepEqual((await track(app)).pane, { kind: "doc", html: null, editable: false, edit: null, tasks: [], mockups: [], step: true });
  for (const tab of ["chat", "plan", "pr"]) { const t = await track(app, { tab }); assert.deepEqual([t.tabs.find((x) => x.on).empty, !!t.pane.step], [true, false], tab); }
  assert.equal((await track(app, { tab: "pr" })).pane.row, null);
});

test("GET /api/track: edit=1 gives the file as read; a CRLF file and a tab with no file give no form; a file that cannot be read says so", async () => {
  const { app } = trackSetup(), plan = (await track(app, { tab: "plan", edit: "1" })).pane;
  assert.deepEqual([plan.edit, plan.html, plan.editable], [{ text: PLAN, base: PLAN, file: "p.md", branch: "feat/x" }, null, true]);
  assert.equal(plan.tasks.length, 2);
  const crlf = (await track(trackSetup({ texts: { "/w/feat-x/d.md": "# A\r\nb" } }).app, { edit: "1" })).pane;
  assert.deepEqual([crlf.edit, crlf.editable, typeof crlf.html], [null, false, "string"]);
  assert.equal((await track(trackSetup({ docs: { design: null, plan: null, designText: "" } }).app, { edit: "1" })).pane.edit, null);
  const gone = await track(trackSetup({ docs: { design: "no.md", plan: null, designText: "" } }).app, { edit: "1" });
  assert.match(gone.error, /^can't read no\.md/);
  assert.deepEqual([gone.pane.html, gone.pane.edit, gone.tabs.find((t) => t.on).empty], [null, null, false]);
});

test("GET /api/track: the chat is there on every tab, the same one; with none, the Chat tab is there and empty", async () => {
  for (const [opts, id, text] of [[{ relays: [RELAY] }, "ab12cd34", "Message claude…"], [{ run: { ...FULL, chat: { id: "s1", agent: "claude", lines: true, interrupt: true, state: "idle" } } }, "s1", "claude · terminal"]]) {
    const { app } = trackSetup(opts), on = await track(app, { tab: "chat" }), off = await track(app);
    assert.deepEqual([on.tabs[1], on.pane, on.place.tab, on.chat.id], [{ key: "chat", label: "Chat", count: "", on: true, empty: false }, { kind: "chat" }, "chat", id]);
    assert.ok(on.chat.html.includes(text) && on.chat.html.includes('action="/chat/send"'));
    assert.deepEqual([off.chat, off.pane.kind, off.tabs[1].on], [on.chat, "doc", false]);
  }
  const none = await track(trackSetup().app, { tab: "chat" });
  assert.deepEqual([none.chat, none.place.tab, none.pane, none.tabs[1].empty, none.rail.acts[0].fields.tab], [null, "chat", { kind: "chat" }, true, "chat"]);
});

test("GET /api/track: the buttons are the rows' own list and Pause, each with the track's place", async () => {
  const { f, app } = trackSetup(), d = await track(app, { tab: "plan" }), here = { root: "/r/forge", on: null };
  const [lane, row] = f.core.homeLanes(here).lanes.flatMap((l) => l.rows.map((r) => [l, r])).find(([, r]) => r.item?.path === "/w/feat-x");
  const place = { ...PLACE, tab: "plan" };
  assert.deepEqual(d.rail.acts, JSON.parse(JSON.stringify([...actsOf(lane, row, { here, up: true, started: () => false, agents: [], extra: { track: "/w/feat-x", tab: "plan" } }),
    { label: "Pause → issue", cls: "secondary", post: "/pause", fields: { ...place, branch: "feat/x" }, pick: true }])));
  assert.equal(d.rail.acts.length, 2);
  for (const a of d.rail.acts) for (const [k, v] of Object.entries(place)) assert.equal(a.fields[k], v, a.label + " " + k);
  assert.equal((await send(app, "/pause", d.rail.acts[1].fields)).location, TRACK_AT("plan"));
  assert.deepEqual((await track(app)).rail.acts, [{ label: "Started", done: true }]);
  assert.deepEqual((await track(trackSetup({ up: false }).app)).rail.acts, ["Resume", "Pause → issue"].map((label) => ({ label, off: "No Herdr window is open on this machine." })));
});

test("GET /api/track: a request, a reply and an approval, and each answer comes back to the Track page", async () => {
  const ask = async (opts) => { const s = trackSetup(opts), d = await track(s.app, { tab: "plan" }); return { ...s, ask: d.rail.ask, place: d.place }; };
  const a = await ask({ run: {}, requests: [MERGE, { id: "rel9", kind: "question", run_card: "c9", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "waiting", branch: "production", changes: [] } }] });
  assert.deepEqual(a.ask.requests[0].questions[0].choices.map((c) => [c.label, c.rec]), [["Merge", true], ["Send back", false]]);
  assert.deepEqual(Object.fromEntries(new URL(a.ask.requests[1].questions[0].choices[0].href).searchParams), { id: "rel9", ...a.place, pick: "Release now" });
  const c = await send(a.app, "/answer", { ...a.place, id: "rq9", pick: "Merge" });
  assert.deepEqual([c.ok, c.confirm.fields.track, c.confirm.fields.tab], [false, "/w/feat-x", "plan"]);
  assert.equal((await send(a.app, "/answer", c.confirm.fields)).location, TRACK_AT("plan"));
  const r = await ask({ run: FULL });
  assert.deepEqual(r.ask, { reply: { card: "f1", expectAsk: "", questions: [] } });
  assert.equal((await send(r.app, "/reply", { ...r.place, card: "f1", expectAsk: "", text: "hi" })).location, TRACK_AT("plan"));
  const p = await ask({ run: { ...FULL, reply: false, runState: "asking", approve: { text: "Bash: ls", id: "s1" } } });
  assert.deepEqual(p.ask, { approve: { card: "f1", id: "s1", text: "Bash: ls" } });
  assert.equal((await send(p.app, "/approve", { ...p.place, card: "f1", expect: "s1", act: "allow" })).location, TRACK_AT("plan"));
});

test("GET /api/track: a message shows once, and auto=1 leaves it unread", async () => {
  const { app } = trackSetup();
  await app(form("/answer", "id=zz"));
  assert.deepEqual((await track(app, { auto: "1" })).toasts, []);
  assert.deepEqual((await track(app)).toasts.map((t) => t.tone), ["stop"]);
  assert.deepEqual((await track(app)).toasts, []);
});

test("GET /api/track: a track that is not the server's own row is a 404 that leads Home and keeps the waiting message; before the first load it is a 503", async () => {
  const { f, app } = trackSetup();
  await app(form("/answer", "id=zz"));
  const no = await track(app, { path: "/etc" }, 404);
  assert.equal(no.location, "/?repo=%2Fr%2Fforge&gone=1");
  assert.match(no.error, /gone/);
  assert.equal((await track(app, { path: "/etc", auto: "1" }, 404)).location, "/?repo=%2Fr%2Fforge&auto=1&gone=1");
  assert.equal(f.calls.length, 0);
  assert.equal((await home(app)).toasts.length, 1);
  f.core.loaded = false;
  assert.deepEqual(await track(app, { path: "/etc" }, 503), { error: "Home is still loading." });
});

test("GET /api/track: no form and no button outside the html", async () => {
  const { app } = trackSetup({ run: {}, requests: [{ ...MERGE, questions: [{ text: "**Merge** <form><button>it</button></form>?" }] }], relays: [RELAY], docs: { design: "d.md", plan: null, designText: "" } });
  const walk = (v, key) => { if (typeof v === "string") { if (key !== "html") assert.ok(!v.includes("<form") && !v.includes("<button"), key + ": " + v); } else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) walk(x, k); };
  for (const tab of ["overview", "chat", "terminal", "design", "plan", "pr"]) {
    const d = await track(app, { tab });
    walk(d, "");
    for (const h of [d.pane.html ?? "", d.rail.ask.requests[0].questions[0].html]) assert.ok(!h.includes("<form") && !h.includes("<button"), tab);
  }
});

test("GET /api/home says when the engine's last read failed, and only then: a list that is cut short is a warning", async () => {
  const { f, app } = setup(), down = async () => { const d = JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body); return [d.engineDown, d.warns.filter((w) => /^run/i.test(w)).length]; };
  assert.deepEqual(await down(), [false, 0]);
  const was = f.store.get("forge.muster.");
  f.store.set("forge.muster.", { ...was, files: { ...was.files, omitted: 2 } });
  assert.deepEqual(await down(), [false, 1]);
  f.store.set("forge.muster.", { ...was, files: { ...was.files, ok: false, error: "status exited 1" } });
  assert.deepEqual(await down(), [true, 1]);
  f.store.delete("forge.muster.");
  assert.deepEqual(await down(), [false, 0]); // no engine on this machine: Home works with git and gh
});

test("GET /api/backlog names the page of the repository's issues on GitHub, or null", async () => {
  const { f, app } = blApp();
  assert.equal((await backlog(app)).issuesUrl, null);
  f.core.repos[0].data.repoUrl = "https://github.com/o/forge";
  assert.equal((await backlog(app)).issuesUrl, "https://github.com/o/forge/issues");
  f.core.repos[0].data.repoUrl = "http://git.example/o/forge";
  assert.equal((await backlog(app)).issuesUrl, null);
});

test("chat stream keeps relay label through metadata updates", async () => {
  const { f, app } = trackSetup({ relays: [{ ...RELAY, model: "claude-fable-5-2" }] });
  let line;
  f.A.stream = () => ({ onLine: (fn) => { line = fn; }, onEnd() {}, stop() {} });
  const r = await app(rq({ path: "/chat/events", query: new URLSearchParams("repo=/r/forge&path=/w/feat-x&chat=ab12cd34") }));
  const out = [], close = [];
  r.stream((s) => out.push(s), (fn) => close.push(fn));
  line(JSON.stringify({ n: 1, at: 1, kind: "update", update: { sessionUpdate: "usage_update", used: 1, size: 2 } }));
  assert.match(out.join(""), /claude · Fable 5.2 · 50% of context/);
  close.forEach((fn) => fn());
});

test("a tap is remembered by the agent's address and mux: one minute later its button stays off only for that agent", async (t) => {
  const real = Date.now;
  t.after(() => { Date.now = real; });
  for (const [mux, again] of [["x", 1], ["y", 2]]) {
    let agents = [], opened = 0;
    Date.now = real;
    const { f, app } = setup({ run: gitOk, over: { agents: () => agents, openAgent: async (o) => { opened++; return { folder: o.folder, address: "t9", mux: "x" }; } } });
    const tap = () => send(app, "/next", "key=t::/w/feat-x&repo=/r/forge&branch=feat/x&step=Start");
    assert.equal((await tap()).ok, true);
    seed(f);
    agents = [{ address: "t9", mux, status: "working", key: "claude", cwd: "/elsewhere" }];
    Date.now = () => real() + 61000;
    assert.equal((await tap()).ok, again === 2, mux);
    assert.equal(opened, again, mux);
  }
});

const REX = { name: "rex", off: "Rex does not answer on this machine.", says: "Opens in a Rex block." };
test("GET /api/home with Rex as the terminal: a button that is off says Rex", async () => {
  const { app } = setup({ over: { terminal: () => REX, up: () => false } });
  assert.deepEqual(rowOf(await home(app), "t::/w/feat-x").acts[0], { label: "Start", off: REX.off });
});

test("GET /api/home: Open agent of a Rex row is marked raise, a Herdr row's is not", async () => {
  const open = async (mux, up = true) => rowOf(await home(setup({ over: { agents: () => [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x", mux }], offOf: () => (up ? null : REX.off) } }).app), "t::/w/feat-x").acts.find((a) => a.label === "Open agent");
  const focus = { key: "t::/w/feat-x", repo: "/r/forge" };
  assert.deepEqual(await open("rex"), { label: "Open agent", focus, raise: true });
  assert.deepEqual(await open("herdr-app"), { label: "Open agent", focus });
  assert.deepEqual(await open("rex", false), { label: "Open agent", off: REX.off, raise: true });
});

const admin = "/r/forge/.git/worktrees/feat-x";
const shellSetup = async ({ run, readTerminal = () => "herdr-app https://mac.example" } = {}) => {
  const { app, f, d } = trackSetup({ run, readTerminal, texts: { [admin + "/gitdir"]: "/w/feat-x/.git\n" }, relays: run ? [RELAY] : [] });
  const native = [], git = { code: 0, stdout: "worktree /r/forge\nbranch refs/heads/main\n\nworktree /w/feat-x\nbranch refs/heads/feat/x\n" };
  const exec = f.A.exec;
  f.core.loadMuster = async (_, call, force) => { assert.equal(force, true); return true; };
  f.A.exec = async (cmd, args, opts) => {
    if (cmd === "git" && args.includes("--show-toplevel")) {
      assert.equal(opts.cwd, PLACE.track);
      assert.deepEqual(args, ["rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", "--absolute-git-dir"]);
      return { code: 0, stdout: f.checkout ?? `/w/feat-x\n/r/forge/.git\n${admin}\n` };
    }
    if (cmd === "git" && args.includes("--porcelain")) { assert.equal(opts.cwd, PLACE.repo); return git; }
    if (!["hc", "env", "herdr"].includes(cmd)) return exec(cmd, args, opts);
    native.push([cmd, ...args]);
    return f.respond(cmd, args);
  };
  const pane = async () => (await track(app, { tab: "terminal" })).pane;
  const { key } = await pane();
  assert.match(key, /^[a-f0-9]{40}$/);
  assert.deepEqual(native, []);
  return { f, d, native, git, key, pane, name: "forge-" + key.slice(0, 16), open: (over) => send(app, "/terminal", { ...PLACE, key, ...over }) };
};

test("Terminal in Forge opens one named shell concurrently, reuses it and starts again after exit", async () => {
  const { f, d, native, git, key, name, pane, open } = await shellSetup({ run: { ...FULL, worktreeOwn: true } });
  let live = false;
  f.respond = (_, args) => {
    if (args[0] === "get" && !live) return { code: 3, stderr: '{"error":{"kind":"not_found"}}' };
    live = true;
    return { code: 0, stdout: JSON.stringify({ name, state: "live", address: "t3" }) };
  };
  const a = { ok: true, url: "https://mac.example/?arg=" + name };
  const get = ["hc", "get", name], start = ["hc", "run", "--bg", "--rm", "--no-notify", "--no-parent", "--name", name, "--cwd", PLACE.track];
  assert.deepEqual(await Promise.all([open({ cwd: "/", command: "evil", mux: "tmux", url: "https://evil.example" }), open()]), [a, a]);
  assert.deepEqual(native, [get, start]);
  for (const branch of [null, "changed"]) {
    d.worktrees[1].branch = branch;
    git.stdout = git.stdout.replace(/(branch refs\/heads\/feat\/x|detached)\n$/, branch ? "branch refs/heads/changed\n" : "detached\n");
    assert.equal((await pane()).key, key);
    assert.deepEqual(await open(), a);
  }
  live = false;
  assert.deepEqual(await open(), a);
  assert.deepEqual(native, [get, start, get, get, get, start]);
});

test("Terminal rejects a new worktree at the same path and branch", async () => {
  const { open, pane, key, f, native } = await shellSetup();
  f.A.directoryId = async () => "replacement";
  assert.notEqual((await pane()).key, key);
  assert.equal((await open()).ok, false);
  assert.deepEqual(native, []);
});

test("Terminal rejects folders swapped between worktrees of the same repository", async () => {
  const { open, f, native } = await shellSetup({ run: { ...FULL, worktreeOwn: true } });
  f.A.readText = async () => "/w/other/.git\n";
  assert.match((await open()).why, /no longer/);
  assert.deepEqual(native, []);
});

test("Terminal rejects stale, missing, detached, unavailable and replaced targets before launch", async () => {
  const { open, git, native, f } = await shellSetup();
  for (const over of [{ key: "" }, { track: "run:f1" }, { track: "/" }, { repo: "/elsewhere" }]) assert.equal((await open(over)).ok, false);
  git.stdout = git.stdout.replace("branch refs/heads/feat/x", "detached");
  assert.equal((await open()).ok, false);
  git.stdout = "";
  assert.equal((await open()).ok, false);
  assert.deepEqual([native, f.opened], [[], []]);
  for (const change of [{ card: "replacement" }, { worktreePresence: "unavailable" }, null]) {
    const s = await shellSetup({ run: { ...FULL, worktreeOwn: true } });
    s.f.core.loadMuster = async () => {
      if (!change) return false;
      Object.assign(s.f.store.get("forge.muster.").files.runs.at(-1), change);
      return true;
    };
    assert.equal((await s.open()).ok, false);
    assert.deepEqual(s.native, []);
  }
});

test("Terminal needs no agent, reports missing setup and native errors, and uses exact tmux sessions", async () => {
  let config = "";
  const { open, f, name, native } = await shellSetup({ readTerminal: () => config });
  assert.match((await open()).why, /set up/i);
  config = "tmux http://localhost:7682\nherdr-app https://mac.example";
  f.respond = () => ({ code: 1, stderr: "Permission denied" });
  assert.match((await open()).why, /Permission denied/);
  assert.deepEqual(native.splice(0), [["hc", "get", name]]);
  f.A.terminal = () => ({ name: "tmux" });
  f.respond = (_, args) => ({ code: args.includes("has-session") ? 1 : 0, stderr: "" });
  assert.equal((await open()).url, "http://localhost:7682/?arg=%3D" + name);
  const tmux = ["env", "-u", "TMUX", "-u", "TMUX_TMPDIR", "tmux", "-L", "default"];
  assert.deepEqual(native.splice(0), [[...tmux, "has-session", "-t", "=" + name], [...tmux, "new-session", "-d", "-s", name, "-c", PLACE.track]]);
  config = "herdr http://localhost:7683";
  let workspaces = [];
  f.respond = (_, args) => ({ code: 0, stdout: JSON.stringify({ result: args[1] === "list" ? { workspaces } : { workspace: { workspace_id: "w1" } } }) });
  assert.match((await open()).hint, new RegExp(name));
  workspaces = [{ label: name }];
  assert.equal((await open()).url, "http://localhost:7683/");
  assert.deepEqual(native, [["herdr", "workspace", "list"], ["herdr", "workspace", "create", "--cwd", PLACE.track, "--label", name, "--no-focus"], ["herdr", "workspace", "list"]]);
});

test("tmux cannot silently fall back to home for a missing path or expand # in the folder", async () => {
  const it = { root: "/repo", path: "/tree/a#S", branch: "(detached)" };
  const A = { terminal: () => ({ name: "tmux" }), readText: async () => "../../../../tree/a#S/.git\n", exec: async (cmd, args, opts) => {
    if (cmd === "git" && args.includes("--show-toplevel")) return { code: 0, stdout: "/tree/a#S\n/repo/.git\n/repo/.git/worktrees/a\n" };
    if (cmd === "git") return { code: 0, stdout: "worktree /repo\n\nworktree /tree/a#S\ndetached\nlocked\n" };
    if (args.includes("has-session")) return { code: 1 };
    assert.equal(args.at(-1), "/tree/a##S");
    assert.equal(opts.cwd, it.path);
    return { code: 0 };
  } };
  assert.ok((await openShell(A, it, "abc", new Map([["tmux", "https://mac.example"]]))).ok);
});

test("Terminal refuses a registered worktree replaced by an ordinary folder or a different checkout", async () => {
  const { f, open, native } = await shellSetup();
  for (const checkout of [`/w\n/r/forge/.git\n${admin}\n`, `/w/feat-x\n/other/.git\n${admin}\n`]) {
    f.checkout = checkout;
    assert.equal((await open()).ok, false);
    assert.deepEqual(native, []);
  }
});

test("GET /api/settings/models rejects unknown harnesses safely and stays off the release origin", async () => {
  const { app } = setup();
  const query = new URLSearchParams("kind=unknown");
  const r = await app(rq({ path: "/api/settings/models", query }));
  assert.match(JSON.parse(r.body).error, /model/i);
  const release = await app(rq({ path: "/api/settings/models", query, release: true }));
  assert.notEqual(release.status, 200);
});

test("GET /api/settings/models returns model data and masks command failures", async () => {
  const f = fakeCore(); seed(f);
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", modelList: async (kind) => { if (kind === "pi") throw Error("secret stderr"); return ["gpt-one"]; } });
  const get = async (kind) => JSON.parse((await app(rq({ path: "/api/settings/models", query: new URLSearchParams({ kind }) }))).body);
  assert.deepEqual(await get("codex"), { models: ["gpt-one"] });
  assert.doesNotMatch(JSON.stringify(await get("pi")), /secret/);
});
