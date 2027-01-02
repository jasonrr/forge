import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createApp, actOf } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { orcaMux } from "./orca.js";
import { repoIcon, REFUSED, PLACES, NO_KIND, NO_OPENER, NONE_PROVEN, noPlace, notHere } from "./model.js";
import { CSS } from "./page.js";
import { startDrafts, startFill, startChoose, startSays, startBody, startSaid, withPicture, unanswered, removables } from "./app/logic.js";

const here = { root: "/r/forge", on: null };
const setup = (over = {}, run, pictures) => {
  const f = fakeCore(over, run);
  seed(f);
  return { f, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", pictures }) };
};
const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const GET = (path, q = {}) => rq({ path, query: new URLSearchParams(q) });
const POST = (path, body) => rq({ method: "POST", path, form: new URLSearchParams(body) });
const rowsOf = (f) => f.core.homeLanes(here).lanes.flatMap((lane) => lane.rows.map((row) => ({ lane, row })));
const find = (f, key) => rowsOf(f).find((x) => x.row.key === key);
const act = (f, key, opts = {}) => { const { lane, row } = find(f, key); return actOf(lane, row, { here, up: true, ...opts }); };
const json = async (app, path, q = {}) => JSON.parse((await app(GET(path, q))).body);
const home = (app) => json(app, "/api/home");
const said = async (app) => (await home(app)).toasts.map((t) => t.title + " " + t.text).join("\n");
const rowOf = (j, key) => j.lanes.flatMap((l) => l.rows).find((r) => r.key === key);
const from = (r) => new URL(r.headers.location, "http://x").searchParams;
const scratch = { repo: "/r/forge", from: "scratch", title: "Fix the thing", way: "full-access", mode: "auto", agent: "codex" };
const LOOP = "build-model: opus\ncodex-models: haiku=gpt-6-luna opus=gpt-6.2-sol\n";
const withLoop = (text, run = () => ({})) => (cmd, args, opts) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: text } : run(cmd, args, opts));
const gitOk = (cmd, args) => (cmd === "git" ? { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 } : {});

test("actOf gives each row its step", () => {
  const { f } = setup();
  assert.deepEqual(act(f, "backlog:#7"), { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" });
  assert.deepEqual(act(f, "backlog:#7", { up: false }), { label: "Start", href: "/start?repo=%2Fr%2Fforge&issue=7" }); // the dialog says which place is off
  assert.deepEqual(act(f, "t::/w/feat-x", { up: false, why: "No window." }), { label: "Start", off: "No window." });
  assert.equal(act(f, "run::c1:/r/forge"), null);
  assert.equal(act(f, "run::c2:/r/forge"), null);
  assert.deepEqual(act(f, "t::/w/feat-x"), { label: "Start", post: "/next", fields: { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" } });
  assert.deepEqual(act(f, "draft::/r/forge:web-home"), { label: "Plan", href: "/start?repo=%2Fr%2Fforge&draft=web-home" });
  assert.deepEqual(act(f, "t::/w/feat-x", { started: (k) => k === "track:/w/feat-x" }), { label: "Started", done: true });
  const g = setup({ agents: () => [{ address: "t1", status: "working", key: "claude", cwd: "/w/feat-x" }] }).f;
  assert.equal(act(g, "t::/w/feat-x"), null);
});

test("GET /api/home has the steps", async () => {
  const j = await home(setup().app);
  assert.equal(rowOf(j, "backlog:#7").acts[0].href, "/start?repo=%2Fr%2Fforge&issue=7");
  assert.equal(rowOf(j, "t::/w/feat-x").acts[0].post, "/next");
});

test("POST /next starts the track's agent once", async () => {
  const { f, app } = setup();
  const r = await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.equal(r.status, 303);
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/w/feat-x");
  assert.deepEqual(f.opened[0].argv, ["claude"]);
  assert.equal(f.opened[0].task, "/forge:start --build-in current-session");
  assert.ok((await said(app)).includes("Agent started in /w/feat-x"));
  seed(f);
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.equal(f.opened.length, 1);
});

test("POST /next says the agent started, also when the read of Home after it fails", async () => {
  const { app } = setup({ folders: async () => { throw new Error("boom"); } });
  const r = await app({ ...POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }), headers: { accept: "application/json" } });
  const { ok, toast } = JSON.parse(r.body);
  assert.equal(ok, true);
  assert.match(toast.title + toast.text, /Agent started in \/w\/feat-x/);
});

test("POST /next with an unknown key starts nothing", async () => {
  const { f, app } = setup();
  await app(POST("/next", { key: "t::/nope", repo: "/r/forge" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await said(app)).includes("That row has no step to start now."));
});

test("POST /next says why an agent did not start", async () => {
  const { app } = setup({ openAgent: async () => { throw new Error("no window"); } });
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.ok((await said(app)).includes("The agent did not start: no window"));
});

test("GET /api/start gives the modes and the issues; with no engine Sandboxed is there, off", async () => {
  const { f, app } = setup(), sand = (j) => placeOf(j, "sandboxed").off;
  const r = await app(GET("/api/start", { repo: "/r/forge" }));
  assert.equal(r.status, 200);
  const j = JSON.parse(r.body);
  assert.deepEqual(j.modes.map(([k, label]) => [k, label]), [["ask", "Ask me"], ["auto", "Auto: small choices"], ["yolo", "Yolo: everything"]]);
  assert.deepEqual(j.issues.map((i) => i.title), ["Seven"]);
  assert.equal(sand(j), null);
  f.store.delete("forge.muster.");
  assert.equal(sand(await json(app, "/api/start", { repo: "/r/forge" })), "Forge can’t reach agents on this machine.");
});

test("GET /api/start asks which repository", async () => {
  const { f, app } = setup();
  f.core.repos.push({ ...f.core.repos[0], root: "/r/other" });
  const j = await json(app, "/api/start");
  assert.equal(j.repo, null);
  assert.deepEqual(j.repos.map((r) => r.root), ["/r/forge", "/r/other"]);
  const r = await app(GET("/api/start", { repo: "/not/known" }));
  assert.equal(r.status, 404);
  assert.equal(JSON.parse(r.body).error, "No such repository.");
});

test("POST /start from scratch makes one worktree and keeps the build in the terminal session", async () => {
  const { f, app } = setup({}, gitOk);
  const r = await app(POST("/start", { ...scratch, how: "terminal" }));
  assert.equal(r.status, 303);
  assert.equal(f.calls.filter((c) => c.cmd === "git" && c.args.includes("worktree") && c.args.includes("add")).length, 1);
  assert.equal(f.opened.length, 1);
  assert.equal(f.opened[0].folder, "/home/u/.forge/worktrees/forge/feat-fix-the-thing");
  assert.deepEqual(f.opened[0].argv, ["codex", "--no-daemon", "--dangerously-bypass-approvals-and-sandbox"]);
  assert.equal(f.opened[0].task, "$forge:start Fix the thing\n\n--mode auto --build-with full-access --build-in current-session");
  assert.ok((await said(app)).includes("Agent started in /home/u/.forge/worktrees/forge/feat-fix-the-thing"));
});

const JSONS = { headers: { accept: "application/json" } };
const placeOf = (j, key) => j.places.find((p) => p.key === key);
test("GET /api/start gives each place with its words, its agent kinds, and the reason when it is off", async () => {
  const j = await json(setup().app, "/api/start", { repo: "/r/forge" });
  assert.deepEqual(j.places.map(({ key, label, text, off }) => [key, label, text, off]), [
    ["terminal", "Terminal", "Opens in a Herdr pane on your Mac. Has your tools and logins. You can also chat with it here.", null],
    ["forge", "In Forge", "No terminal window. You chat with it here, from any device. Has your tools and logins.", null],
    ["sandboxed", "Sandboxed", "Works on a copy of the code with no internet and no logins. Each step is checked. Keeps going when you leave.", null]]);
  assert.deepEqual(j.places.map((p) => p.kinds.map((k) => k.key)), Array(3).fill(["claude", "codex"])); // every kind in every place: one it cannot start has its reason
  assert.deepEqual(j.places.map((p) => p.kinds.map((k) => k.off)), [[null, null], [null, "Forge cannot start Codex. Pick another agent or another place."], [null, null]]);
  assert.deepEqual(j.repos, [{ root: "/r/forge", label: "forge", icon: repoIcon("/r/forge") }]);
  assert.deepEqual(placeOf(j, "forge").kinds[0], placeOf(j, "terminal").kinds[0]);
  assert.equal(j.place, "terminal");
  assert.deepEqual([(await json(setup().app, "/api/start", { repo: "/r/forge", how: "forge" })).place, (await json(setup().app, "/api/start", { repo: "/r/forge", way: "sandboxed", how: "forge" })).place], ["forge", "sandboxed"]);
  const picked = await json(setup().app, "/api/start", { repo: "/r/forge", agent: "codex" });
  assert.deepEqual(picked.places.map((p) => p.kinds.find((k) => k.on)?.key ?? null), ["codex", null, "codex"]); // Forge cannot start Codex; nothing else is selected
});

test("GET /api/start: a place that cannot start is there with its reason", async () => {
  const off = async (over, gone = false, q = {}) => { const { f, app } = setup(over); if (gone) f.store.delete("forge.muster."); const j = await json(app, "/api/start", { repo: "/r/forge", ...q }); return [j.place, ...j.places.map((p) => p.off)]; };
  const none = "No agent that can start there is installed on this machine.", window = "No Herdr window is open on this machine.", silent = "Forge can’t reach agents on this machine.";
  assert.deepEqual(await off({ up: (how) => how === "forge" }), ["terminal", window, null, null]); // the wanted place, also when it is off: no other one is chosen for the person
  assert.deepEqual(await off({ up: (how) => how !== "forge" }), ["terminal", null, silent, null]);
  assert.deepEqual(await off({ kindsOf: async () => [{ key: "pi", name: "Pi", run: ["pi"], installed: false }] }), ["terminal", null, none, null]);
  assert.deepEqual(await off({ kindsOf: async () => { throw new Error("x"); } }), ["terminal", null, none, null]);
  assert.deepEqual(await off({}, true), ["terminal", null, null, silent]);
  assert.deepEqual(await off({ up: () => false }), ["terminal", window, silent, "An agent starts it, and none can open now: not in a terminal and not in Forge."]);
  assert.deepEqual(await off({ up: () => false }, false, { draft: "web-home" }), ["terminal", window, silent, null]); // a draft's run is started by Home itself
  assert.deepEqual(await off({ first: "forge", up: (how) => how === "terminal" }), ["forge", null, silent, null]);
  const wants = setup({}, withLoop("build-with: sandboxed\n")); wants.f.store.delete("forge.muster."); // the repo's build-with is the wanted place, also with no engine: no other one is chosen for the person
  const built = await json(wants.app, "/api/start", { repo: "/r/forge" });
  assert.deepEqual([built.place, built.places[2].off], ["sandboxed", silent]);
});

test("POST /start opens the agent in the place that was picked, and in the server's own with none", async () => {
  const start = async (over, body) => { const { f, app } = setup(over, gitOk), r = JSON.parse((await app({ ...POST("/start", { ...scratch, agent: "claude", ...body }), ...JSONS })).body); return { f, r }; };
  const forge = await start({}, { how: "forge" });
  assert.deepEqual([forge.f.opened.length, forge.f.opened[0].how, forge.r.ok], [1, "forge", true]);
  assert.match(forge.r.toast.title + forge.r.toast.text, /Agent started in \/home\/u\/\S+feat-fix-the-thing\. It runs in Forge, with no terminal window\. Chat with it here\./);
  const terminal = await start({ first: "forge" }, { how: "terminal" });
  assert.equal(terminal.f.opened[0].how, "terminal");
  assert.match(terminal.r.toast.title + terminal.r.toast.text, /It runs in a Herdr pane on this machine\. You can also chat with it here\./);
  assert.equal((await start({}, {})).f.opened[0].how, "terminal");
  assert.equal((await start({ first: "forge" }, {})).f.opened[0].how, "forge");
  assert.equal((await start({ up: (how) => how === "forge" }, { way: "sandboxed" })).f.opened[0].how, "forge"); // Sandboxed names no place: the one that can open now
  for (const [over, body, why] of [[{}, { how: "moon" }, "That place is not known. Nothing started."], [{ up: (how) => how !== "forge" }, { how: "forge" }, "Forge can’t reach agents on this machine."],
    [{}, { how: "forge", agent: "codex" }, notHere("forge", "Codex")]]) {
    const { f, r } = await start(over, body);
    assert.deepEqual([f.opened.length, r.ok], [0, false]);
    assert.ok((r.toast.title + r.toast.text).includes(why), why);
  }
});

test("POST /start in a terminal with no Herdr window is refused with the reason, and every form value comes back", async () => {
  const { f, app } = setup({ up: (how) => how === "forge" }), sent = { ...typed, way: "full-access", how: "terminal" };
  const r = await app(POST("/start", sent));
  assert.equal(r.status, 303);
  assert.equal(f.opened.length, 0);
  for (const [k, v] of Object.entries(sent)) assert.equal(from(r).get(k), v, k);
  assert.ok((await said(app)).includes("No Herdr window is open on this machine."));
  const old = await app(POST("/start", { ...sent, how: "" })); // the old form names no place: the server's own is refused the same way
  assert.equal(old.status, 303); assert.equal(f.opened.length, 0);
});

test("a Sandboxed start with no draft opens its agent only in a place that can start the picked kind: Herdr is closed, Forge has no Codex (#859)", async () => {
  const only = { up: (how) => how === "forge" }, run = (cmd, args) => (cmd === "muster" ? { code: 0, stdout: JSON.stringify({ worktree: "/w/web-home" }) } : gitOk(cmd, args));
  const why = noPlace("Codex"), shape = (p) => [p.key, p.off, p.kinds.map((k) => [k.key, k.on, k.off])];
  const boxed = (await json(setup(only).app, "/api/start", { repo: "/r/forge", draft: "web-home", way: "sandboxed", agent: "codex" })).places[2];
  assert.deepEqual(shape(boxed), ["sandboxed", null, [["claude", false, null], ["codex", true, null]]]); // a draft's run opens no agent: free of any place's kinds
  for (const up of [only.up, () => false]) { // also with both places closed
    const { f, app } = setup({ up }, run);
    const r = JSON.parse((await app({ ...POST("/start", { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "ask", agent: "codex" }), ...JSONS })).body);
    assert.equal(r.ok, true, JSON.stringify(r.toast));
    assert.ok(f.calls.find((c) => c.args?.includes("launch")).args.includes("codex"));
    assert.equal(f.opened.length, 0);
  }
  // with no draft an agent opens: Codex is shown, off with its reason, and never picked
  const bare = (await json(setup(only).app, "/api/start", { repo: "/r/forge", way: "sandboxed", agent: "codex" })).places[2];
  assert.deepEqual(shape(bare), ["sandboxed", null, [["claude", true, null], ["codex", false, why]]]);
  const { f, app } = setup(only, gitOk);
  const no = JSON.parse((await app({ ...POST("/start", { ...scratch, way: "sandboxed" }), ...JSONS })).body);
  assert.deepEqual([no.ok, f.opened.length, f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree"))], [false, 0, false]);
  assert.ok((no.toast.title + no.toast.text).includes(why), JSON.stringify(no.toast));
  const opens = async (over, agent) => { const s = setup(over, gitOk); await s.app(POST("/start", { ...scratch, way: "sandboxed", agent })); return [s.f.opened.length, s.f.opened[0]?.how, s.f.opened[0]?.argv[0]]; };
  assert.deepEqual(await opens(only, "claude"), [1, "forge", "claude"]);
  assert.deepEqual(await opens({}, "codex"), [1, "terminal", "codex"]);
  assert.deepEqual(await opens({ first: "forge" }, "claude"), [1, "forge", "claude"]); // both are open: the server's own place first
  assert.deepEqual(await opens({ first: "forge", up: (how) => how === "terminal" }, "claude"), [1, "terminal", "claude"]);
  const none = setup({ ...only, kindsOf: async () => [] }, gitOk); // no kind can open anywhere: the whole place is off
  assert.equal((await json(none.app, "/api/start", { repo: "/r/forge" })).places[2].off, NO_OPENER);
  const shut = setup({ up: () => false }, gitOk);
  assert.deepEqual((await json(shut.app, "/api/start", { repo: "/r/forge", way: "sandboxed" })).places[2].kinds.map((k) => [k.on, !!k.off]), [[false, true], [false, true]]); // every kind is off: none is the picked one
  await shut.app(POST("/start", { ...scratch, way: "sandboxed" }));
  assert.equal(shut.f.opened.length, 0);
  assert.ok((await said(shut.app)).includes(NO_OPENER));
});

test("Sandboxed offers every agent kind that an open place can start, whichever place is the server's own (#862)", async () => {
  const claude = { key: "claude", name: "Claude Code", run: ["claude"], installed: true }, codex = { key: "codex", name: "Codex", run: ["codex", "--no-daemon"], installed: true };
  const forgeFirst = (up = () => true) => { const s = setup({ first: "forge", up, kindsOf: async () => [claude, codex] }, gitOk); s.f.store.set("forge.agents", { "": [claude] }); return s; }; // Forge has no Codex, the terminal has
  const boxed = async (s) => (await json(s.app, "/api/start", { repo: "/r/forge" })).places.map((p) => [p.key, p.kinds.map((k) => [k.key, k.off])]);
  assert.deepEqual(await boxed(forgeFirst()), [["terminal", [["claude", null], ["codex", null]]], ["forge", [["claude", null], ["codex", notHere("forge", "Codex")]]], ["sandboxed", [["claude", null], ["codex", null]]]]);
  const s = forgeFirst();
  await s.app(POST("/start", { ...scratch, way: "sandboxed" }));
  assert.deepEqual([s.f.opened.length, s.f.opened[0].how, s.f.opened[0].argv[0]], [1, "terminal", "codex"]);
  const shut = forgeFirst((how) => how === "forge"); // the terminal is closed: Codex is shown, off
  assert.deepEqual((await boxed(shut))[2], ["sandboxed", [["claude", null], ["codex", noPlace("Codex")]]]);
  const draft = forgeFirst((how) => how === "forge"); // a draft's run opens no agent
  assert.deepEqual((await json(draft.app, "/api/start", { repo: "/r/forge", draft: "web-home" })).places[2].kinds.map((k) => [k.key, k.off]), [["claude", null], ["codex", null]]);
});

// What the dialog shows and what a tap does are one rule: each kind in each place, with each set of open places.
test("POST /start refuses exactly the kinds and places that GET /api/start gives as off, with the same reason and what it is about", async () => {
  for (const [name, up] of [["both open", () => true], ["only Forge", (how) => how === "forge"], ["only the terminal", (how) => how === "terminal"], ["none", () => false]]) {
    const places = (await json(setup({ up }).app, "/api/start", { repo: "/r/forge" })).places;
    for (const p of places) for (const k of p.kinds) {
      const { f, app } = setup({ up }, gitOk), way = p.key === "sandboxed" ? { way: "sandboxed" } : { way: "full-access", how: p.key };
      const r = JSON.parse((await app({ ...POST("/start", { ...scratch, ...way, agent: k.key }), ...JSONS })).body), off = p.off ?? k.off;
      assert.deepEqual([r.ok, r.field ?? null, f.opened.length], [!off, p.off ? "place" : k.off ? "kind" : null, off ? 0 : 1], [name, p.key, k.key].join());
      if (off) assert.equal(r.toast.text, off);
    }
  }
});

test("the words of a place never say relay", () => assert.ok(!/relay/i.test(JSON.stringify(PLACES))));

test("POST /start with no title starts nothing", async () => {
  const { f, app } = setup();
  await app(POST("/start", { ...scratch, title: "" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await said(app)).includes("Pick an issue or type a title."));
});

test("POST /start refuses Sandboxed with the reason GET /api/start gives when muster does not answer", async () => {
  for (const over of [{}, { up: () => false }]) {
    const { f, app } = setup(over);
    f.store.delete("forge.muster.");
    const why = placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "sandboxed").off;
    await app(POST("/start", { ...scratch, way: "sandboxed" }));
    assert.equal(f.opened.length, 0);
    const told = await said(app);
    assert.ok(told.includes(why) && !told.includes(REFUSED), told);
  }
});

test("POST /start refuses Sandboxed for a kind that cannot start a run while muster answers", async () => {
  const { f, app } = setup();
  f.store.set("forge.agents", { "": [{ key: "zz", name: "Zz", run: ["zz"], installed: true }] });
  await app(POST("/start", { ...scratch, way: "sandboxed", agent: "zz" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await said(app)).includes(REFUSED));
});

test("the default place with no agent kind installed is off before a start makes anything; a list not read yet still offers Claude", async () => {
  const { f, app } = setup({ kindsOf: async () => [] }, gitOk);
  f.store.set("forge.agents", { "": [{ key: "pi", name: "Pi", run: ["pi"], installed: false }] });
  assert.equal(placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "terminal").off, NO_KIND);
  const r = JSON.parse((await app({ ...POST("/start", { ...scratch, agent: "claude" }), ...JSONS })).body);
  assert.deepEqual([r.ok, f.opened.length, f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree"))], [false, 0, false]);
  assert.ok((r.toast.title + r.toast.text).includes(NO_KIND));
  assert.equal(placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "sandboxed").off, NO_KIND);
  const boxed = JSON.parse((await app({ ...POST("/start", { ...scratch, way: "sandboxed", agent: "claude" }), ...JSONS })).body);
  assert.deepEqual([boxed.ok, f.opened.length, (boxed.toast.title + boxed.toast.text).includes(NO_KIND)], [false, 0, true]);
  f.store.delete("forge.agents");
  const unread = placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "terminal");
  assert.deepEqual([unread.off, unread.kinds.map((k) => k.key)], [null, ["claude"]]);
});

test("POST /start Sandboxed opens the agent in the main checkout", async () => {
  const { f, app } = setup();
  await app(POST("/start", { ...scratch, way: "sandboxed", agent: "claude" }));
  assert.ok(!f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree")));
  assert.equal(f.opened[0].folder, "/r/forge");
  assert.ok(f.opened[0].task.includes("--sandboxed --agent claude"));
});

test("POST /start gives the prepared worktree's Claude the picked mode (#880)", async () => {
  const { f, app } = setup({}, gitOk);
  await app(POST("/start", { ...scratch, agent: "claude" }));
  assert.equal(f.opened[0].mode, "auto");
});

test("a draft: GET /api/start names it, POST /start plans it", async () => {
  const { f, app } = setup();
  const d = (await json(app, "/api/start", { repo: "/r/forge", draft: "web-home" })).draft;
  assert.equal(d.title, "Web home");
  assert.ok(d.line.includes("It starts from the approved design docs/decisions/2026-12-06-web-home.md."));
  await app(POST("/start", { repo: "/r/forge", draft: "web-home", way: "full-access", mode: "yolo", agent: "claude" }));
  assert.equal(f.opened[0].folder, "/r/forge");
  assert.equal(f.opened[0].task, "/forge:plan docs/decisions/2026-12-06-web-home.md --mode yolo --build-with full-access --build-in current-session");
  assert.equal(f.opened[0].mode, "yolo"); // the picked mode, not the dev-loop file's (#880)
});

test("an issue: POST /start reads it from GitHub", async () => {
  const issues = [{ number: 7, title: "Seven", body: "", url: "https://github.com/o/forge/issues/7", labels: [], author: { login: "u" }, createdAt: "2026-12-01T00:00:00Z" }];
  const { f, app } = setup({}, (cmd) => (cmd === "gh" ? { code: 0, stdout: JSON.stringify(issues) } : {}));
  const form = { repo: "/r/forge", from: "issue", issue: "7", way: "sandboxed", mode: "ask", agent: "claude" };
  await app(POST("/start", form));
  assert.equal(f.opened[0].task, "/forge:start #7 --mode ask --sandboxed --agent claude");
  const h = setup({}, (cmd) => (cmd === "gh" ? { code: 0, stdout: JSON.stringify(issues) } : {})); // what the person typed beside the issue goes along
  await h.app(POST("/start", { ...form, brief: " Keep the old route. " }));
  assert.equal(h.f.opened[0].task, "/forge:start #7\n\nKeep the old route.\n\n--mode ask --sandboxed --agent claude");
  const g = setup();
  await g.app(POST("/start", form));
  assert.equal(g.f.opened.length, 0);
  assert.ok((await said(g.app)).includes("gh unavailable"));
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
  assert.ok((await said(app)).includes("This row changed. It now shows “Start”. Nothing ran."));
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge" }));
  assert.equal(f.opened.length, 0);
});

test("Remove worktree is a nokey button; Start is not", async () => {
  const { app } = setup();
  assert.ok(!rowOf(await home(app), "t::/w/feat-x").acts[0].nokey);
  const g = setup(), at = new Date().toISOString();
  g.f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: at, updatedAt: at, body: "" }];
  const a = rowOf(await home(g.app), "t::/w/feat-x").acts[0];
  assert.deepEqual([a.label, a.nokey], ["Remove worktree", true]);
});

test("a merged track whose relay agent holds an old question offers Remove worktree, marked waiting", async () => {
  const { f, app } = setup({ agents: () => [{ mux: "relay", address: "ab12", status: "blocked", key: "claude", cwd: "/w/feat-x" }] }, gitOk), at = new Date().toISOString();
  f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: at, updatedAt: at, body: "" }];
  f.store.get("forge.muster.").files.runs.push({ card: "c3", backend: "files", kind: "full-access", runState: "live", actor: "cleanup", state: "merged", title: "X", repo: "o/forge", clone: "/r/forge", branch: "feat/x", pr: "https://github.com/o/forge/pull/5", at: Math.floor(Date.now() / 1000) });
  const a = (await home(app)).lanes.flatMap((l) => l.rows).flatMap((r) => r.acts).find((x) => x.label === "Remove worktree");
  assert.deepEqual([a.post, a.nokey, a.waiting], ["/next", true, true]);
  const [line, ...more] = removables((await home(app)).lanes.find((l) => l.key === "done").rows);
  assert.deepEqual([line.value, line.ref, line.waiting, more], [JSON.stringify([a.fields.key, "feat/x", true]), "#5", true, []]);
  const { waiting, ...old } = a.fields; await app(POST("/next", old)); // the button as it was drawn before the question
  assert.match(await said(app), /has a new question/); assert.ok(!f.calls.some((c) => c.args.includes("remove")));
  const { confirm } = JSON.parse((await app({ ...POST("/next", a.fields), ...JSONS })).body);
  assert.match(confirm.text, /question/);
  await app(POST("/next", confirm.fields));
  assert.ok(f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree") && c.args.includes("remove")), await said(app));
});

test("POST /remove-worktrees removes each picked worktree of a merged track, and keeps the rest with a reason", async () => {
  const at = new Date().toISOString(), pr = (n, branch) => ({ number: n, title: branch, url: `https://github.com/o/forge/pull/${n}`, state: "MERGED", isDraft: false, headRefName: branch, mergedAt: at, updatedAt: at, body: "" });
  // Two merged tracks, /w/feat-x and /w/feat-y. refuse: the path git keeps.
  const two = (over = {}, refuse) => {
    const g = setup(over, (cmd, args) => (cmd === "git" && args.includes("remove") && args.at(-1) === refuse ? { code: 128, stderr: "fatal: it contains modified or untracked files" } : { code: cmd === "git" || cmd === "muster" ? 0 : 1 })), d = g.f.core.repos[0].data;
    d.worktrees.push({ path: "/w/feat-y", branch: "feat/y", main: false }); d.docs["/w/feat-y"] = d.docs["/w/feat-x"]; d.ages["/w/feat-y"] = d.ages["/w/feat-x"]; d.ahead["/w/feat-y"] = 1;
    d.prs = [pr(5, "feat/x"), pr(6, "feat/y")];
    return g;
  };
  const pick = (name, waiting = false) => JSON.stringify([`t::/w/feat-${name}`, `feat/${name}`, waiting]);
  const post = async (app, tracks) => JSON.parse((await app({ ...POST("/remove-worktrees", [["repo", "/r/forge"], ...tracks.map((t) => ["track", t])]), ...JSONS })).body);
  const removes = (f) => f.calls.filter((c) => c.cmd === "git" && c.args.includes("remove")).map((c) => c.args.at(-1));
  let g = two(), r = await post(g.app, [pick("x"), pick("y"), pick("x")]); // the same track twice goes once
  assert.deepEqual([r.ok, r.toast], [true, { tone: "done", title: "2 worktrees removed.", text: "", sticky: false }]);
  assert.deepEqual(removes(g.f), ["/w/feat-x", "/w/feat-y"]); assert.equal(g.f.opened.length, 0);
  g = two();
  Object.assign(g.f.core.repos[0].data.worktrees[1], { fullAccess: true, card: "t_archived" });
  const archived = rowOf(await home(g.app), "t::/w/feat-x");
  assert.match(archived.t.line, /Archived/);
  assert.deepEqual(archived.acts.map((a) => a.label), ["Start", "Remove worktree"]);
  r = await post(g.app, [pick("x")]);
  assert.deepEqual(removes(g.f), ["/w/feat-x"]);
  g = two({}, "/w/feat-y"); r = await post(g.app, [pick("x"), pick("y")]);
  assert.deepEqual([r.ok, r.toast.title, r.toast.tone], [true, "1 worktree removed. 1 was kept.", "stop"]);
  assert.match(r.toast.text, /feat.y.*: it has changes that are not committed\./i);
  g = two({}, "/w/feat-y"); await g.app({ ...POST("/remove-worktrees", ["x", "y"].map((n) => ["track", pick(n)])), ...JSONS, gone: () => true }); // the phone lost its connection
  assert.match(await said(g.app), /1 was kept\. .*not committed/); assert.equal(await said(g.app), ""); // the next page says it, once
  g = two({ missed: () => ["relay"], agents: () => [{ mux: "relay", address: "ab12", status: "idle", key: "claude", cwd: "/w/feat-x" }] }); r = await post(g.app, [pick("x")]); // the read of the agents failed
  assert.equal(r.ok, false); assert.match(r.toast.text, /could not read its agent now/); assert.deepEqual(removes(g.f), []);
  g = two({}, "/w/feat-x"); r = await post(g.app, [pick("x")]);
  assert.deepEqual([r.ok, r.toast.title], [false, "No worktree was removed."]);
  for (const [tracks, why] of [[[], "No worktree is ticked."], [["{"], "could not be read"], [['["a","b"]'], "could not be read"], [['["a","b",1]'], "could not be read"], [Array.from({ length: 201 }, (_, i) => pick(i)), "more than 200"]]) {
    g = two(); r = await post(g.app, tracks);
    assert.equal(r.ok, false); assert.ok((r.toast.title + r.toast.text).includes(why), why); assert.deepEqual(g.f.calls.filter((c) => c.cmd === "git"), []);
  }
  g = two(); g.f.core.repos[0].data.prs = []; g.f.core.repos[0].data.ahead["/w/feat-x"] = 0; // an empty track offers Remove worktree on Home, and is not done
  r = await post(g.app, [pick("x"), pick("gone")]);
  assert.equal(r.ok, false); assert.deepEqual(removes(g.f), []);
  g = two({ agents: () => [{ mux: "relay", address: "ab12", status: "blocked", key: "claude", cwd: "/w/feat-x" }] });
  g.f.store.get("forge.muster.").files.runs.push({ card: "c3", backend: "files", kind: "full-access", runState: "live", actor: "cleanup", state: "merged", title: "X", repo: "o/forge", clone: "/r/forge", branch: "feat/x", pr: "https://github.com/o/forge/pull/5", at: Math.floor(Date.now() / 1000) });
  r = await post(g.app, [pick("x", true)]);
  assert.equal(r.ok, true, r.toast.text);
  const end = g.f.calls.findIndex((c) => c.cmd === "muster" && c.args[1] === "end");
  assert.deepEqual(g.f.calls[end]?.args, ["relay", "end", "ab12", "--track", "/w/feat-x"]);
  assert.ok(end > g.f.calls.findIndex((c) => c.cmd === "git" && c.args.includes("remove")));
});

test("POST /next refuses a Start that is off now, also when the row has a live Remove worktree", async () => {
  const { f, app } = setup({ up: () => false });
  f.core.repos[0].data.ahead = { "/w/feat-x": 0 };
  assert.deepEqual(rowOf(await home(app), "t::/w/feat-x").acts.map((a) => [a.label, !!a.off]), [["Start", true], ["Remove worktree", false]]);
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.equal(f.opened.length, 0); assert.ok((await said(app)).includes("That row has no step to start now."));
});

test("Remove worktree runs git and opens no agent, also with no place that can open one (#915)", async () => {
  for (const up of [true, false]) for (const merged of [true, false]) {
    const { f, app } = setup({ up: () => up }, (cmd, args) => ({ code: 0, stdout: cmd === "git" && args.includes("--show-current") ? "feat/x\n" : "" })), at = new Date().toISOString();
    if (merged) f.core.repos[0].data.prs = [{ number: 5, title: "X", url: "https://github.com/o/forge/pull/5", state: "MERGED", isDraft: false, headRefName: "feat/x", mergedAt: at, updatedAt: at, body: "" }];
    else f.core.repos[0].data.ahead = { "/w/feat-x": 0 };
    const a = rowOf(await home(app), "t::/w/feat-x").acts.find((x) => x.label === "Remove worktree");
    assert.deepEqual([a.post, a.nokey, a.pick], ["/next", true, undefined]);
    const { confirm } = JSON.parse((await app({ ...POST("/next", a.fields), ...JSONS })).body);
    assert.match(confirm.text, /branch.*agent.*not committed.*ignores/);
    assert.ok(!f.calls.some((c) => c.args.includes("remove")));
    await app(POST("/next", { ...confirm.fields, confirmed: "stale" }));
    assert.ok(!f.calls.some((c) => c.args.includes("remove")));
    await app(POST("/next", confirm.fields));
    assert.ok((await said(app)).includes("Worktree removed. Branch feat/x deleted."), `up ${up}, merged ${merged}`); assert.equal(f.opened.length, 0);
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
  assert.ok((await said(app)).includes("That was started already."));
});

test("a start that Rex did not confirm holds its button as a start does, and no text says that nothing started", async () => {
  for (const [path, body] of [["/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }], ["/pause", { repo: "/r/forge", track: "/w/feat-x", branch: "feat/x" }], ["/start", scratch]]) {
    let opens = 0;
    const { f, app } = setup({ openAgent: async () => { opens++; throw Object.assign(new Error("Rex did not confirm the start. Look in Rex before you start it again."), { uncertain: true }); } }, gitOk);
    f.core.moved = async () => null; // the fake git names no branch
    await app(POST(path, body));
    const first = await said(app);
    assert.ok(first.includes("Rex did not confirm the start. Look in Rex before you start it again."), path + ": " + first);
    assert.doesNotMatch(first, /did not start|nothing started|no agent started/i);
    seed(f);
    await app(POST(path, body));
    assert.equal(opens, 1, path);
    assert.ok((await said(app)).includes(path === "/next" ? "That row has no step to start now." : "That was started already."), path); // a held step is no button
  }
});

// #423: a start that fails comes back with everything the person typed and picked.
const noWindow = { openAgent: async () => { throw new Error("no window"); } };
const typed = { repo: "/r/forge", from: "scratch", title: 'Fix <the> "thing"', brief: "\nLine one\nLine & </textarea>", also: "on", way: "sandboxed", mode: "yolo", agent: "codex", custom: "1", "model.codex": "haiku:gpt-6-luna" };
test("a refused start with no JSON and a very long brief still comes back: Node refuses an address near 16 KB, so the brief stays out of it", async () => {
  const { app } = setup(), r = await app(POST("/start", { ...scratch, title: "", brief: "x".repeat(20000) }));
  assert.equal(r.status, 303); assert.ok(r.headers.location.length < 8000); assert.equal(from(r).get("mode"), "auto");
  assert.match(await said(app), /Pick an issue or type a title/);
});

test("a failed start keeps the tab, the text and every choice", async () => {
  const { app } = setup(noWindow, withLoop(LOOP));
  const r = await app(POST("/start", typed));
  assert.equal(r.status, 303);
  assert.ok((await said(app)).includes("no window"));
  const q = from(r), j = await json(app, "/api/start", Object.fromEntries(q));
  for (const k of ["from", "title", "brief", "also", "way", "mode", "agent", "custom", "model.codex"]) assert.equal(q.get(k), typed[k], k);
  assert.deepEqual([j.place, j.mode, placeOf(j, "sandboxed").kinds.find((k) => k.on).key], ["sandboxed", "yolo", "codex"]);
});

test("GET /api/start: a value that is no choice gives the default", async () => {
  const j = await json(setup().app, "/api/start", { repo: "/r/forge", way: "x", how: "x", mode: "x", agent: "x" });
  assert.deepEqual([j.place, j.mode, placeOf(j, "terminal").kinds.find((k) => k.on).key], ["terminal", "ask", "claude"]);
});

test("GET /api/start has every open issue: the app searches them as the person types", async () => {
  const { f, app } = setup();
  const one = f.store.get(f.core.issuesKey(null, "/r/forge")).data[0];
  f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 60 }, (_, i) => ({ ...one, number: i + 1 })) });
  assert.equal((await json(app, "/api/start", { repo: "/r/forge" })).issues.length, 60);
});

test("GET /api/start: each mode says what happens, and each agent kind has its models", async () => {
  const d = await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge" }), [claude, codex] = placeOf(d, "terminal").kinds;
  assert.deepEqual(d.modes.find(([k]) => k === "yolo"), ["yolo", "Yolo: everything", "It also merges when the tests and the review pass."]);
  assert.deepEqual(claude.models.map((m) => m.value), ["haiku:haiku", "sonnet:sonnet", "opus:opus", "fable:fable"]);
  assert.deepEqual(codex.models, [{ value: "haiku:gpt-6-luna", label: "gpt-6-luna" }, { value: "opus:gpt-6.2-sol", label: "gpt-6.2-sol" }]);
});

test("an agent kind with no models line shows the reason", async () => {
  const { app } = setup({}, withLoop("build-model: opus\n"));
  const codex = placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "terminal").kinds.find((k) => k.key === "codex");
  assert.deepEqual(codex.models, []);
  assert.equal(codex.none, "Codex has no codex-models line in .claude/dev-loop.md.");
});

test("a draft shows why a Sandboxed run takes no model", async () => {
  const { app } = setup();
  const line = "A Sandboxed run from a draft uses the engine's model.";
  assert.equal((await json(app, "/api/start", { repo: "/r/forge", draft: "web-home" })).sandNote, line);
  const plain = (await json(app, "/api/start", { repo: "/r/forge" })).sandNote; // #733: an issue or a brief keeps the model, and says whose it is
  assert.ok(!plain.includes("A Sandboxed run from a draft"));
  assert.equal(plain, "This model is for the agent that opens. The Sandboxed run it starts uses the engine's model.");
});

test("a Sandboxed start from a draft sends no model to muster launch", async () => {
  const { f, app } = setup({}, withLoop(LOOP, (cmd, args) => (cmd === "muster" ? { code: 0, stdout: JSON.stringify({ worktree: "/w/web-home" }) } : gitOk(cmd, args))));
  await app(POST("/start", { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "ask", agent: "claude", custom: "1", "model.claude": "sonnet:sonnet" }));
  const launch = f.calls.find((c) => c.args?.includes("launch"));
  assert.ok(launch, JSON.stringify(f.calls.map((c) => [c.cmd, c.args])));
  assert.ok(!launch.args.some((a) => /model/.test(a)));
});

test("POST /start passes the picked model name, or none for Default", async () => {
  const argv = async (form) => { const { f, app } = setup({}, withLoop(LOOP, gitOk)); await app(POST("/start", { ...scratch, ...form })); return f.opened[0]?.argv; };
  assert.deepEqual(await argv({ agent: "claude", custom: "1", "model.claude": "sonnet:sonnet" }), ["claude", "--model", "sonnet"]);
  assert.deepEqual((await argv({ agent: "codex", custom: "1", "model.codex": "opus:gpt-6.2-sol" })).slice(-2), ["--model", "gpt-6.2-sol"]);
  assert.deepEqual(await argv({ agent: "claude", custom: "", "model.claude": "sonnet:sonnet" }), ["claude"]);
  assert.equal(await argv({ agent: "codex", custom: "1", "model.codex": "opus:gpt-old" }), undefined); // #737: the line changed since the page was drawn
  const { f, app } = setup({}, withLoop(LOOP, gitOk));
  const r = await app(POST("/start", { ...scratch, agent: "claude", custom: "1", "model.claude": "gpt-9:gpt-9" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await said(app)).includes("Claude Code has no model gpt-9 now. Nothing started. Pick again."));
  assert.equal(from(r).get("custom"), "1");
});

test("POST /next starts the agent kind and model the person picked, and the default for none", async () => {
  const argvOf = async (extra) => {
    const { f, app } = setup({}, withLoop("codex-models: haiku=gpt-6-luna\n"));
    const r = await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start", ...extra }));
    return { argv: f.opened[0]?.argv, n: f.opened.length, body: r.body ?? "" };
  };
  const plain = await argvOf({});
  assert.deepEqual(plain.argv, ["claude"]);
  const h = await argvOf({ pick: "codex:haiku:gpt-6-luna" });
  assert.equal(h.argv[0], "codex"); assert.deepEqual(h.argv.slice(-2), ["--model", "gpt-6-luna"]);
  const d = await argvOf({ pick: "codex:" });
  assert.equal(d.argv[0], "codex"); assert.ok(!d.argv.includes("--model"));
  for (const [pick, why] of [["codex:fable:x", "Codex has no model fable now. Nothing started. Pick again."], ["nope:", "That agent is not offered. Try again."], ["codex:haiku:gpt-old", "haiku is now gpt-6-luna for Codex, not the model the page showed. Nothing started. Pick again."], ["codex:haiku", "That button is from an older page. Nothing started. Load the page again."]]) {
    const { f, app } = setup({}, withLoop("codex-models: haiku=gpt-6-luna\n"));
    await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start", pick }));
    assert.equal(f.opened.length, 0, pick);
    assert.ok((await said(app)).includes(why), pick);
  }
});

test("GET /api/home puts the agent kind and model menu in the step's form only", async () => {
  const { f, app } = setup({}, withLoop("codex-models: haiku=gpt-6-luna\n"));
  f.store.get("forge.muster.").files.requests = []; // an answer form has a text field, which holds the tag back by itself
  const j = await home(app), acts = j.lanes.flatMap((l) => l.rows.flatMap((r) => r.acts));
  assert.equal(rowOf(j, "t::/w/feat-x").acts[0].pick, true);
  const models = Object.fromEntries(j.picks["/r/forge"].map((k) => [k.key, k.models]));
  assert.deepEqual(models.claude.slice(0, 1), [{ value: "claude:", label: "Default" }]);
  assert.ok(models.claude.some((m) => m.value === "claude:opus:opus"));
  assert.deepEqual(models.codex.find((m) => m.value === "codex:haiku:gpt-6-luna"), { value: "codex:haiku:gpt-6-luna", label: "gpt-6-luna" });
  for (const a of ["/refresh", "/archive", "/retry", "/focus"]) assert.ok(acts.filter((x) => x.post === a).every((x) => !x.pick), a);
});

test("with one installed agent kind the menu still offers its models", async () => {
  const { f, app } = setup();
  f.store.set("forge.agents", { "": [{ key: "claude", name: "Claude Code", run: ["claude"], installed: true }] });
  const j = await home(app);
  assert.equal(rowOf(j, "t::/w/feat-x").acts[0].pick, true);
  assert.ok(j.picks["/r/forge"].find((k) => k.key === "claude").models.some((m) => m.value === "claude:haiku:haiku"));
});

// #734: Home keeps one dev-loop text for each repository, and a row's menu and its tap use the row's own.
test("a row of another repository shows and starts that repository's models", async () => {
  const run = (cmd, args, opts) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 0, stdout: opts?.cwd?.startsWith("/r/other") || opts?.cwd?.startsWith("/w/other") ? "codex-models: opus=x/other-model haiku=y\n" : "codex-models: opus=x/forge-model\n" } : {});
  const { f, app } = setup({}, run);
  const one = f.core.repos[0];
  f.core.repos.push({ ...one, root: "/r/other", data: { ...one.data, nwo: "o/other", worktrees: [{ path: "/r/other", branch: "main", main: true }, { path: "/w/other-y", branch: "feat/y", main: false }], docs: { "/w/other-y": { design: null, plan: null, designText: null } }, ages: { "/w/other-y": one.data.ages["/w/feat-x"] }, ahead: { "/w/other-y": 1 }, drafts: [] } });
  const j = await home(app), vals = (root, kind) => j.picks[root].find((k) => k.key === kind).models.map((m) => m.value);
  assert.equal(rowOf(j, "t::/w/other-y").root, "/r/other");
  assert.ok(vals("/r/other", "codex").includes("codex:opus:x/other-model") && vals("/r/other", "codex").includes("codex:haiku:y") && !vals("/r/other", "codex").some((v) => v.includes("forge-model")));
  assert.ok(vals("/r/forge", "codex").includes("codex:opus:x/forge-model")); // the shown repository's own row keeps its own
  await app(POST("/next", { key: "t::/w/other-y", repo: "/r/forge", branch: "feat/y", step: "Start", pick: "codex:opus:x/other-model" }));
  assert.deepEqual(f.opened[0]?.argv.slice(-2), ["--model", "x/other-model"]);
});

// #736: a failed read of the dev-loop file is not kept for a minute.
test("a failed read of the dev-loop file is read again at the next draw, and the menu does not say that the line is missing", async () => {
  let ok = false;
  const { app } = setup({}, (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? (ok ? { code: 0, stdout: "codex-models: haiku=gpt-6-luna\n" } : { code: 1, stdout: "" }) : {}));
  const codex = async (a) => (await home(a)).picks["/r/forge"].find((k) => k.key === "codex");
  const bad = await codex(app);
  assert.ok(bad.why.includes("The dev-loop file could not be read.") && !bad.why.includes("no codex-models line"));
  const tap = await setup({}, (cmd) => (cmd === "cat" ? { code: 0, stdout: "echo" } : cmd === "bash" ? { code: 1, stdout: "" } : {}));
  await tap.app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start", pick: "codex:haiku:gpt-6-luna" }));
  assert.equal(tap.f.opened.length, 0);
  assert.ok((await said(tap.app)).includes("The dev-loop file could not be read, so the model is not known. Nothing started. Try again.")); // not "Codex has no model haiku now"
  ok = true;
  const now = Date.now; Date.now = () => now() + 6000; // a failed read is tried again after 5 s
  try { assert.ok((await codex(app)).models.some((m) => m.value === "codex:haiku:gpt-6-luna")); } finally { Date.now = now; }
  ok = false; // a later failed read keeps the last good text
  assert.ok((await codex(app)).models.some((m) => m.value === "codex:haiku:gpt-6-luna"));
});

// #738: on a phone the row menu keeps its 12 px margin (.pop.down.r alone would win with right:0).
test("the phone rule of the model menu is as specific as the rule that opens it to the right", async () => {
  const { app } = setup();
  assert.ok(CSS.includes(".pop.grid,.pop.grid.down.r{position:fixed;left:12px;right:12px;"));
});

test("POST /start refuses an agent kind that is not installed now, and starts no other kind in its place", async () => {
  const { f, app } = setup({}, withLoop(LOOP, gitOk));
  const r = await app(POST("/start", { ...scratch, agent: "omp", custom: "1", "model.omp": "opus:x", "model.claude": "haiku:haiku" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await said(app)).includes("That agent is not installed now. Pick again."));
  assert.equal(from(r).get("agent"), "omp");
});

test("Start lists agent kinds in order and gives a reason for an empty model list", async () => {
  const { kinds } = placeOf(await json(setup({}, withLoop(LOOP)).app, "/api/start", { repo: "/r/forge" }), "terminal");
  assert.deepEqual(kinds.map((k) => k.key), ["claude", "codex"]);
  assert.ok(kinds.every((k) => k.models.length === 0 ? typeof k.none === "string" : k.none === null));
});

// The dialog's own rules (app/logic.js) on the server's real answer. states.test.js walks them; here are the values.
const offer = async (q = {}, over, run = withLoop(LOOP)) => json(setup(over, run).app, "/api/start", { repo: "/r/forge", ...q });
const opened = (data, params = { repo: "/r/forge" }, saved = null) => startFill(data, startDrafts().open(params), saved);
const chosen = (pick, ...steps) => steps.reduce((at, [name, value]) => startChoose(at, name, value), { pick });

test("the dialog opens with the server's choices, or the person's last ones in that repository where they can still be made", async () => {
  const data = await offer(), made = (p) => [p.place, p.mode, p.kind, p.model];
  assert.deepEqual(made(opened(data)), ["terminal", "ask", "claude", ""]);
  const { saved } = chosen(opened(data), ["place", "sandboxed"], ["mode", "yolo"], ["kind", "codex"], ["model", "haiku"]);
  assert.deepEqual(JSON.parse(saved), { "/r/forge": { place: "sandboxed", mode: "yolo", kind: "codex", model: "haiku", modelKind: "codex" } });
  assert.deepEqual(made(opened(data, undefined, saved)), ["sandboxed", "yolo", "codex", "haiku"]);
  assert.deepEqual(made(opened(await offer({}, {}, withLoop("build-model: opus\ncodex-models: opus=gpt-6.2-sol\n")), undefined, saved)), ["sandboxed", "yolo", "codex", ""]); // that model is gone
  assert.deepEqual(made(opened(await offer({}, { up: (how) => how === "forge" }), undefined, saved)), ["sandboxed", "yolo", "claude", ""]); // no open place can start Codex
  const other = JSON.stringify({ "/r/forge": { place: "terminal", mode: "moon", kind: "codex", model: "" }, "/r/other": { place: "sandboxed" } });
  assert.deepEqual(made(opened(await offer({}, { up: (how) => how === "forge" }), undefined, other)), [null, "ask", "codex", ""]); // the terminal is closed: no other place is chosen for the person
  for (const bad of [null, "", "{", "null", "[]", '{"/r/forge":null}']) assert.deepEqual(made(opened(data, undefined, bad)), ["terminal", "ask", "claude", ""], String(bad));
  assert.equal(opened(await offer({}, { up: () => false })).place, null); // no place is on: none is picked
});

test("when the wanted place is off the dialog picks none, whichever place it is, and says so; the last choice is kept", async () => {
  const last = (place) => JSON.stringify({ "/r/forge": { place, mode: "ask", kind: "claude", model: "" } }), s = setup({}, withLoop(LOOP)); s.f.store.delete("forge.muster.");
  const noMuster = await json(s.app, "/api/start", { repo: "/r/forge" });
  for (const [name, data, wanted, saved] of [["Sandboxed", noMuster, "sandboxed", last("sandboxed")], ["Terminal", await offer({}, { up: (how) => how === "forge" }), "terminal", last("terminal")],
    ["In Forge", await offer({}, { up: (how) => how === "terminal" }), "forge", last("forge")], ["the server's own", await offer({}, { up: (how) => how === "forge" }), "terminal", null]]) {
    const pick = chosen(opened(data, undefined, saved), ["text", "Fix it"]).pick, says = startSays(data, pick);
    assert.ok(data.places.some((p) => !p.off), name); // another place could be picked
    assert.deepEqual([pick.place, says.need, says.label, startBody(data, pick), pick.kind], [null, "place", "Pick where it works", null, "claude"], name);
    const mode = startChoose({ pick, saved }, "mode", "yolo"); // another choice does not forget the wanted place
    assert.equal(JSON.parse(mode.saved)["/r/forge"].place ?? "terminal", wanted, name);
  }
});

test("only a choice that the person made is remembered: a repo file that changes its mode later is still followed", async () => {
  const pick = opened(await offer({}, {}, withLoop("mode: yolo\n"))), { saved } = startChoose({ pick }, "place", "sandboxed");
  assert.equal(pick.mode, "yolo");
  assert.deepEqual(JSON.parse(saved), { "/r/forge": { place: "sandboxed" } });
  const later = opened(await offer({}, {}, withLoop("mode: ask\n")), undefined, saved);
  assert.deepEqual([later.place, later.mode], ["sandboxed", "ask"]);
  assert.deepEqual(JSON.parse(startChoose({ pick, saved }, "model", "haiku").saved)["/r/forge"], { place: "sandboxed", model: "haiku", modelKind: "claude" }); // a model is its agent's
});

test("while another repo's choices load, no choice of the one before is taken or saved as the new one's", async () => {
  const saved = JSON.stringify({ "/r/other": { place: "sandboxed", mode: "ask", kind: "claude", model: "" } }), moved = startChoose({ pick: opened(await offer(), undefined, saved), saved }, "repo", "/r/other");
  for (const [name, value] of [["place", "terminal"], ["mode", "yolo"], ["kind", "codex"], ["model", "opus"]]) assert.deepEqual(startChoose(moved, name, value), moved, name);
  assert.equal(startChoose(moved, "text", "Fix it").pick.text, "Fix it"); // typing goes on
  assert.equal(moved.saved, saved);
});

test("a text field of Start work is 16 px on each touch screen, so an iPhone does not zoom, also when it is held sideways", () => assert.match(CSS, /@media\(pointer:coarse\)\{\.wk :is\(textarea,select,\.wq\)\{font-size:16px\}\}/));

test("a later answer of the server moves no choice, also when it is off now; the button says what is missing", async () => {
  const pick = chosen(opened(await offer()), ["text", "Fix it"], ["kind", "codex"]).pick, shut = await offer({}, { up: (how) => how === "forge" });
  assert.equal(startFill(shut, pick), pick);
  const says = (data, p) => { const s = startSays(data, p); return [s.label, s.need, startBody(data, p) === null]; };
  assert.deepEqual(says(await offer(), pick), ["Start", null, false]);
  assert.deepEqual(says(shut, pick), ["Pick where it works", "place", true]);
  assert.deepEqual(says(shut, chosen(pick, ["place", "forge"]).pick), ["Pick another agent", "kind", true]);
  assert.deepEqual(says(await offer(), chosen(pick, ["text", "  "]).pick), ["Say what to do first", "what", true]);
  assert.deepEqual(says(null, startDrafts().open({})), ["Start", "load", true]);
  assert.deepEqual(says({ repo: null, repos: [] }, startDrafts().open({})), ["Pick a repo first", "repo", true]);
  assert.deepEqual(says(await offer(), chosen(pick, ["repo", "/r/other"]).pick), ["Start", "load", true]); // the other repository is still read
  assert.deepEqual(says(await offer({}, {}, withLoop("codex-models: opus=gpt-6.2-sol\n")), chosen(pick, ["model", "haiku"]).pick), ["Pick another model", "model", true]);
});

test("the issues of the dialog: every word counts, at most 50 are drawn, and the picked one stays in sight", async () => {
  const data = await offer(), issues = Array.from({ length: 60 }, (_, i) => ({ number: i + 1, title: i % 2 ? "Fix the build" : "Seven", meta: "" })), many = { ...data, issues }, at = (p, q, d = many) => startSays(d, { ...p, q });
  const pick = opened(data), picked = chosen(pick, ["issue", 60]).pick;
  assert.deepEqual([at(pick, "").issues.length, at(pick, "BUILD fix").issues.length, at(pick, "#12").issues.map((i) => i.number)], [50, 30, [12]]);
  assert.deepEqual([at(picked, "").issues[0].number, at(picked, "").issues.length, at(picked, "zzz").issues.map((i) => i.number), at(picked, "zzz").none, at(pick, "zzz").none], [60, 51, [60], true, true]);
  const shown = (d) => { const s = startSays(d, { ...picked, text: "Fix it" }), b = d && startBody(d, { ...picked, text: "Fix it" }); return [s.issue.number, s.issues.includes(s.issue), !!s.issue.closed, s.label, b?.issue ?? null, !!b]; };
  for (const [name, d, want] of [["listed", many, [false, "Start", 60, true]], ["not read", { ...data, issues: null }, [false, "Start", 60, true]], ["none open", { ...data, issues: [] }, [true, "Pick an open issue, or remove #60", null, false]],
    ["closed", { ...data, issues: issues.slice(0, 9) }, [true, "Pick an open issue, or remove #60", null, false]], ["loading", null, [false, "Start", null, false]]]) assert.deepEqual(shown(d), [60, true, ...want], name); // what is sent is what is drawn, or nothing
  const closed = { ...data, issues: [] }, off = chosen(picked, ["text", "Fix it"], ["issue", 60]).pick;
  assert.deepEqual([startSays(closed, off).label, startBody(closed, off).title], ["Start", "Fix it"]); // the person removed it: now it is new work
  assert.equal(chosen(picked, ["issue", 60]).pick.issue, null); // the picked one again lets it go
});

test("what the dialog sends: the text's first line is the title and the rest the brief, an issue takes the text along, and Sandboxed names no place", async () => {
  const data = await offer(), body = (...steps) => startBody(data, chosen(opened(data), ...steps).pick), base = { repo: "/r/forge", way: "full-access", how: "terminal", mode: "ask", agent: "claude" };
  assert.deepEqual(body(["text", " Fix it "]), { ...base, from: "scratch", title: "Fix it", brief: "" });
  assert.deepEqual(body(["text", "Fix it\n\nOnly on a phone.\n"], ["also", true], ["place", "forge"]), { ...base, how: "forge", from: "scratch", title: "Fix it", brief: "Only on a phone.", also: "on" });
  assert.deepEqual(body(["issue", 7]), { ...base, from: "issue", issue: 7 });
  const { how: _, ...boxed } = { ...base, way: "sandboxed", mode: "auto", agent: "codex", custom: "1", "model.codex": "haiku:gpt-6-luna" };
  assert.deepEqual(body(["text", "Keep the old route"], ["issue", 7], ["place", "sandboxed"], ["mode", "auto"], ["kind", "codex"], ["model", "haiku"]), { ...boxed, from: "issue", issue: 7, brief: "Keep the old route" });
  const draft = await offer({ draft: "web-home" }), planned = chosen(opened(draft), ["model", "opus"], ["place", "sandboxed"]).pick;
  assert.deepEqual(startBody(draft, planned), { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "ask", agent: "claude" }); // that run uses the engine's model
});

test("the text of a repo is there again when its dialog opens again and never in another repo's, each issue has its own, and a start that ran ends it", () => {
  const drafts = startDrafts(), top = { repo: "/r/a" }, row = { repo: "/r/a", issue: "7" }, typed = { ...drafts.open(top), text: "Fix it", issue: 9 };
  drafts.keep(top, typed);
  assert.deepEqual([drafts.open(top).text, drafts.open(top).first, drafts.open(top).issue, drafts.open({}).repo, drafts.open({}).text], ["Fix it", "Fix it", 9, "/r/a", "Fix it"]);
  assert.deepEqual([drafts.open({ repo: "/r/b" }).text, drafts.open({ repo: "/r/b" }).issue], ["", null]);
  drafts.keep({ repo: "/r/b" }, { ...drafts.open({ repo: "/r/b" }), text: "For b" });
  assert.deepEqual([drafts.open(top).text, drafts.open({ repo: "/r/b" }).text], ["Fix it", "For b"]);
  drafts.ran({ repo: "/r/b" }, drafts.open({ repo: "/r/b" })); // only its own
  assert.deepEqual([drafts.open(top).text, drafts.open({ repo: "/r/b" }).text, drafts.open({}).repo], ["Fix it", "", null]);
  assert.deepEqual([drafts.open(row).text, drafts.open(row).issue], ["", 7]);
  drafts.keep(row, { ...drafts.open(row), issue: null, text: "And that" });
  assert.deepEqual([drafts.open(row).text, drafts.open(row).issue, drafts.open(top).text], ["And that", 7, "Fix it"]); // the row that was tapped names the issue
  drafts.ran(top, { ...typed, text: "Older text" }); assert.equal(drafts.open(top).text, "Fix it"); // typed since
  drafts.ran(top, typed); assert.equal(drafts.open(top).text, "");
  assert.deepEqual([drafts.open({ repo: "/r/a", title: "T", brief: "B\nC", also: "on" }).text, drafts.open({ also: "on" }).also], ["T\nB\nC", true]); // an address of a form that was posted with no app
});

test("another repo in the dialog: the text goes along, unless that repo has its own; no text is lost", () => {
  const drafts = startDrafts(), a = { repo: "/r/a" }, b = { repo: "/r/b" }, type = (params, text) => drafts.keep(params, { ...drafts.open(params), text }), to = (params, pick, repo) => drafts.keep(params, startChoose({ pick }, "repo", repo).pick, pick);
  const moved = to(a, type(a, "Fix it"), "/r/b");
  assert.deepEqual([moved.text, moved.repo, drafts.open(b).text, drafts.open(a).text], ["Fix it", "/r/b", "Fix it", ""]); // typed first, then the repo
  type(a, "For a");
  const back = to(b, drafts.open(b), "/r/a");
  assert.deepEqual([back.text, back.first, drafts.open(a).text, drafts.open(b).text], ["For a", "For a", "For a", "Fix it"]);
});

test("a repo that is not there any more is forgotten: none is picked, the text stays, and the next dialog does not ask for it", () => {
  const none = startDrafts(), b = { repo: "/r/b" };
  none.keep({}, { ...none.open({}), text: "Fix it" }); none.keep(b, { ...none.open(b), text: "For b" }); // typed before a repo was picked, then another dialog
  assert.deepEqual([none.open({}).repo, none.open({}).text], ["/r/b", "For b"]); // the last one typed comes first
  none.keep(b, { ...none.open(b), text: "" });
  assert.deepEqual([none.open({}).repo, none.open({}).text], [null, "Fix it"]); // and the other one is not lost
  const drafts = startDrafts(), a = { repo: "/r/a" }, pick = drafts.keep(a, { ...drafts.open(a), text: "Fix it", issue: 9 }), left = drafts.gone(a, pick);
  assert.deepEqual([left.repo, left.issue, left.text], [null, null, "Fix it"]);
  assert.deepEqual([drafts.open({}).repo, drafts.open({}).text, drafts.open(a).text], [null, "Fix it", ""]);
});

const pic = (key, state = "ok") => ({ key, name: key + ".png", url: "blob:" + key, state, ...(state === "ok" ? { id: "id-" + key } : {}) });
test("the pictures of a dialog are kept as its text is: there again, along to a repo with nothing kept, and never mixed with another repo's", () => {
  const a = { repo: "/r/a" }, b = { repo: "/r/b" }, add = (d, params, ...pics) => d.keep(params, { ...d.open(params), pics }), to = (d, params, pick, repo) => d.keep(params, startChoose({ pick }, "repo", repo).pick, pick), keys = (d, params) => d.open(params).pics.map((p) => p.key).join();
  const one = startDrafts();
  assert.deepEqual(one.open(a).pics, []);
  const pick = add(one, a, pic("k1")); // no text
  assert.deepEqual([keys(one, a), keys(one, {}), keys(one, b)], ["k1", "k1", ""]);
  assert.deepEqual([to(one, a, pick, "/r/b").pics.map((p) => p.key), keys(one, b), keys(one, a)], [["k1"], "k1", ""]); // it went along
  for (const own of [{ text: "For b", pics: [] }, { text: "", pics: [pic("k2")] }]) { // its own text or its own pictures
    const two = startDrafts(); two.keep(b, { ...two.open(b), ...own });
    const moved = to(two, a, add(two, a, pic("k1")), "/r/b");
    assert.deepEqual([moved.text, moved.pics, moved.swaps, keys(two, a)], [own.text, own.pics, 1, "k1"]);
  }
  const none = startDrafts(); add(none, {}, pic("k1")); none.keep(b, { ...none.open(b), text: "For b" }); none.keep(b, { ...none.open(b), text: "" });
  assert.deepEqual([none.open({}).repo, keys(none, {})], [null, "k1"]); // added before a repo was picked: the only way back to it
  const gone = startDrafts(), left = gone.gone(a, add(gone, a, pic("k1")));
  assert.deepEqual([left.repo, left.pics.length, keys(gone, {}), keys(gone, a)], [null, 1, "k1", ""]);
});

test("an upload that ends after the repo changed or the dialog closed is in the dialog that has the picture", () => {
  const drafts = startDrafts(), a = { repo: "/r/a" }, b = { repo: "/r/b" };
  drafts.keep(b, { ...drafts.open(b), text: "For b" });
  const pick = drafts.keep(a, { ...drafts.open(a), pics: [pic("k1", "up"), pic("k2", "up")] });
  drafts.keep(a, startChoose({ pick }, "repo", "/r/b").pick, pick);
  drafts.uploaded("k1", { state: "ok", id: "id-k1" }); drafts.uploaded("k2", { state: "bad", why: "Too big" }); drafts.uploaded("k9", { state: "ok" }); // k9: removed meanwhile
  assert.deepEqual(drafts.open(a).pics, [pic("k1"), { ...pic("k2", "up"), state: "bad", why: "Too big" }]);
  assert.deepEqual([drafts.open(b).pics, pick.pics[0].state, withPicture(pick, "k1", { state: "ok" }).pics.map((p) => p.state)], [[], "up", ["ok", "up"]]); // no list is changed in place
});

test("a start that ran ends the text and its pictures, and keeps them when a picture was added since", () => {
  const drafts = startDrafts(), a = { repo: "/r/a" }, sent = drafts.keep(a, { ...drafts.open(a), text: "Fix it", pics: [pic("k1")] });
  drafts.keep(a, { ...sent, pics: [pic("k1"), pic("k2", "up")] });
  drafts.ran(a, sent);
  assert.deepEqual([drafts.open(a).text, drafts.open(a).pics.length], ["Fix it", 2]);
  drafts.keep(a, { ...sent, pics: [...sent.pics] }); // another list of the same pictures
  drafts.ran(a, sent);
  assert.deepEqual([drafts.open(a).text, drafts.open(a).pics], ["", []]);
});

test("the pictures in what the dialog says and sends: one on its way or failed holds the start, the ids go in order, and a draft's start sends none", async () => {
  const data = await offer(), at = (d, pics, text = "Fix it") => { const { pick } = chosen(opened(d), ["text", text], ["pics", pics]), s = startSays(d, pick); return [s.need, s.label, startBody(d, pick)?.image]; };
  assert.deepEqual(at(data, [pic("k1", "bad"), pic("k2", "up")]), ["up", "A picture is still uploading", undefined]);
  assert.deepEqual(at(data, [pic("k1"), pic("k2", "bad")]), ["bad", "Remove the picture that failed", undefined]);
  assert.deepEqual(at(data, [pic("k2"), pic("k1")]), [null, "Start", ["id-k2", "id-k1"]]);
  assert.deepEqual(at(data, [pic("k1", "up")], "")[0], "what"); // every other need comes first, and a picture alone does not say what to do
  assert.deepEqual(startBody(data, chosen(opened(data), ["issue", 7], ["pics", [pic("k1")]]).pick).image, ["id-k1"]); // an issue does
  assert.ok(!("image" in startBody(data, chosen(opened(data), ["text", "Fix it"]).pick)));
  const draft = await offer({ draft: "web-home" });
  for (const state of ["ok", "up", "bad"]) assert.deepEqual(at(draft, [pic("k1", state)]), [null, "Start", undefined]);
});

test("startSaid: a refusal is its reason and its question; a lost answer says that it may have run", () => {
  const toast = { title: "That failed", text: "That draft is gone." };
  assert.deepEqual(startSaid({ ok: false, field: "place", toast }), { text: "That draft is gone.", bad: true, lost: false, field: "place" });
  const lost = startSaid(unanswered(undefined));
  assert.deepEqual([lost.lost, lost.field, lost.text], [true, null, "Could not reach web Home. It may have run: look at Home before you try again."]);
  const pick = startDrafts().open({});
  assert.deepEqual([startChoose({ pick, said: lost }, "text", "x").said, startChoose({ pick, said: { ...lost, lost: false } }, "text", "x").said], [lost, null]);
});

test("POST /start names each saved picture to the agent, by a path the server made from its id", async (t) => {
  const dir = await realpath(await mkdtemp(join(tmpdir(), "forge-start-")));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const pictures = async () => ({ dir }), ids = ["0", "1", "2", "3", "4"].map((n) => `00000000-0000-0000-0000-00000000000${n}.png`);
  for (const id of ids) await writeFile(join(dir, id), "x");
  const start = async (images, over = {}) => {
    const issue = { number: 7, title: "Seven", body: "", url: "https://github.com/o/forge/issues/7", labels: [], author: { login: "u" }, createdAt: "2026-12-01T00:00:00Z" };
    const { f, app } = setup({}, (cmd, args) => (cmd === "gh" ? { code: 0, stdout: JSON.stringify([issue]) } : gitOk(cmd, args)), pictures), body = new URLSearchParams({ ...scratch, ...over });
    for (const id of images) body.append("image", id);
    const r = await app({ ...POST("/start", body), headers: { accept: "application/json" } });
    return { f, r: JSON.parse(r.body) };
  };
  const named = `\n\nPicture: ${join(dir, ids[0])}\nPicture: ${join(dir, ids[1])}\n\n`;
  for (const over of [{}, { from: "issue", issue: "7" }, { way: "sandboxed" }]) {
    const { f, r } = await start(ids.slice(0, 2), over);
    assert.equal(r.ok, true, JSON.stringify(r));
    assert.ok(f.opened[0].task.includes(named), f.opened[0].task);
    assert.ok(f.opened[0].task.indexOf(named) < f.opened[0].task.indexOf("--mode auto"));
  }
  for (const no of [ids, ["00000000-0000-0000-0000-000000000009.png"], ["../x"], ["a.png"]]) {
    const { f, r } = await start(no);
    assert.deepEqual([r.ok, r.field], [false, "what"], JSON.stringify(no));
    assert.equal(f.calls.some((c) => c.args?.includes("worktree") && c.args.includes("add")), false);
    assert.equal(f.opened.length, 0);
  }
  assert.equal((await start(ids)).r.toast.text.includes("At most 4 pictures in one start."), true);
});

const REX = { name: "rex", where: "a Rex block", off: "Rex does not answer on this machine.", says: "Opens in a Rex block on your Mac. Has your tools and logins. You can also chat with it here." };
test("with Rex as the terminal, the Terminal place says Rex, also when it is off", async () => {
  const rex = async (over) => placeOf(await json(setup({ terminal: () => REX, ...over }).app, "/api/start", { repo: "/r/forge" }), "terminal");
  assert.deepEqual([(await rex()).text, (await rex()).off], [REX.says, null]);
  assert.equal((await rex({ up: (how) => how === "forge" })).off, REX.off);
  const { app } = setup({ terminal: () => REX }, gitOk);
  const r = JSON.parse((await app({ ...POST("/start", { ...scratch, agent: "claude" }), ...JSONS })).body);
  assert.match(r.toast.title + " " + r.toast.text, /It runs in a Rex block on this machine\./);
});

// An agent whose status nobody knows may still work: a second tap after a minute starts no second agent.
test("a tap is held while the agent it opened has a status nobody knows", async (t) => {
  const real = Date.now;
  t.after(() => { Date.now = real; });
  let agents = [], opened = 0;
  const { f, app } = setup({ agents: () => agents, openAgent: async (o) => { opened++; return { folder: o.folder, address: "t9", mux: "tmux" }; } }, gitOk);
  f.core.moved = async () => null;
  const body = { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" };
  await app(POST("/next", body));
  seed(f);
  agents = [{ address: "t9", mux: "tmux", status: "unknown", key: "claude", cwd: "/elsewhere" }];
  Date.now = () => real() + 61000;
  await app(POST("/next", body));
  assert.equal(opened, 1);
});

const WHY = "Claude Code is not proven to start here.";
const UNPROVEN = { key: "claude", name: "Claude Code", run: ["claude"], installed: false, why: WHY };
const CODEX = { key: "codex", name: "Codex", run: ["codex"], installed: true };
const unproven = (own, over = {}) => { const s = setup(over, gitOk); s.f.store.set("forge.agents", { "": own }); return s; };

test("a kind that is not proven is shown, off, with that reason, and POST /start refuses it", async () => {
  for (const forge of [[{ ...UNPROVEN, installed: true, why: undefined }], [CODEX]]) { // In Forge has Claude, or no place has it
    const there = forge[0].key === "claude";
    const make = () => unproven([UNPROVEN, CODEX], { kindsOf: async () => forge });
    const j = await json(make().app, "/api/start", { repo: "/r/forge" });
    const claude = (key) => placeOf(j, key).kinds.find((k) => k.key === "claude");
    assert.equal(claude("terminal").off, WHY);
    assert.equal(claude("forge").off, there ? null : notHere("forge", "Claude Code"));
    assert.equal(!!claude("sandboxed"), there); // the Sandboxed place does not change
    for (const [how, off] of [["terminal", WHY], ...(there ? [] : [["forge", notHere("forge", "Claude Code")]])]) {
      const { f, app } = make();
      const r = JSON.parse((await app({ ...POST("/start", { ...scratch, how, agent: "claude" }), ...JSONS })).body);
      assert.deepEqual([r.ok, r.field, f.opened.length, f.calls.some((c) => c.cmd === "git" && c.args.includes("worktree"))], [false, "kind", 0, false], how);
      assert.equal(r.toast.text, off);
    }
  }
});

test("a place that can start no kind, each one unproven, is off with that reason; so are the server's own buttons", async () => {
  const own = () => unproven([UNPROVEN]);
  const j = await json(own().app, "/api/start", { repo: "/r/forge" });
  assert.equal(placeOf(j, "terminal").off, NONE_PROVEN);
  const other = await json(unproven([CODEX], { kindsOf: async () => [UNPROVEN] }).app, "/api/start", { repo: "/r/forge" });
  assert.equal(placeOf(other, "forge").off, NONE_PROVEN);

  const { f, app } = own();
  const no = JSON.parse((await app({ ...POST("/start", { ...scratch, agent: "claude" }), ...JSONS })).body);
  assert.deepEqual([no.ok, no.field, no.toast.text, f.opened.length], [false, "place", NONE_PROVEN, 0]);
  f.core.repos[0].data.ahead = { "/w/feat-x": 0 };
  const acts = rowOf(await home(app), "t::/w/feat-x").acts;
  assert.deepEqual(acts.map((a) => [a.label, a.off ?? null]), [["Start", NONE_PROVEN], ["Remove worktree", null]]);
  await app(POST("/next", { key: "t::/w/feat-x", repo: "/r/forge", branch: "feat/x", step: "Start" }));
  assert.equal(f.opened.length, 0);
  assert.ok((await said(app)).includes("That row has no step to start now."));
  const { confirm } = JSON.parse((await app({ ...POST("/next", acts[1].fields), ...JSONS })).body);
  await app(POST("/next", confirm.fields));
  assert.ok((await said(app)).includes("Worktree removed."));
  assert.equal(f.opened.length, 0);
});

test("with no kind proven for the server's own place, Pause is off and Open agent stays live", async () => {
  const { f, app } = unproven([UNPROVEN], { agents: () => [{ address: "t3", status: "unknown", key: "claude", cwd: "/w/feat-x", mux: "tmux" }] });
  const j = await json(app, "/api/track", { repo: "/r/forge", path: "/w/feat-x" });
  const acts = rowOf(await home(app), "t::/w/feat-x").acts;
  assert.deepEqual(acts.map((a) => [a.label, a.off ?? null]), [["Open agent", null]]);
  assert.ok(JSON.stringify(j).includes(JSON.stringify({ label: "Pause → issue", off: NONE_PROVEN })), JSON.stringify(j));
  await app(POST("/pause", { repo: "/r/forge", track: "/w/feat-x", branch: "feat/x" }));
  assert.equal(f.opened.length, 0);
});

test("with Orca as the terminal, Claude is shown off there as not proven, and the started text says where", async () => {
  const orca = orcaMux(async () => ({ code: 0, stdout: "claude\ncodex\n", stderr: "" }), {});
  const { app } = unproven(await orca.kinds(), { terminal: () => orca, kindsOf: async () => [] });
  const terminal = placeOf(await json(app, "/api/start", { repo: "/r/forge" }), "terminal");
  assert.equal(terminal.text, orca.says);
  assert.deepEqual(terminal.kinds.map((k) => [k.key, k.off]), [["codex", null], ["claude", "Claude Code is not proven there. Pick another agent or another place."]]);
  const r = JSON.parse((await app({ ...POST("/start", scratch), ...JSONS })).body);
  assert.match(r.toast.title + " " + r.toast.text, /It runs in an Orca terminal on this machine\./);
});

test("a draft's Sandboxed start opens no agent, so a kind that is only not proven counts as installed", async () => {
  const run = (cmd, args) => (cmd === "muster" ? { code: 0, stdout: JSON.stringify({ worktree: "/w/web-home" }) } : gitOk(cmd, args));
  const make = () => { const s = setup({ kindsOf: async () => [] }, run); s.f.store.set("forge.agents", { "": [UNPROVEN] }); return s; };
  const { app } = make();
  const sand = async (q) => placeOf(await json(app, "/api/start", { repo: "/r/forge", ...q }), "sandboxed");
  const drafted = await sand({ draft: "web-home" });
  assert.deepEqual([drafted.off, drafted.kinds.map((k) => [k.key, k.off])], [null, [["claude", null]]]);
  assert.equal((await sand({})).off, NO_KIND); // an agent would have to open
  const r = JSON.parse((await make().app({ ...POST("/start", { repo: "/r/forge", draft: "web-home", way: "sandboxed", mode: "ask", agent: "claude" }), ...JSONS })).body);
  assert.equal(r.ok, true, r.toast.text);
});

test('repo Full access defaults reach Start and omitted launch inputs', async () => {
  const { f, app } = setup({}, withLoop('start-harness: codex\nstart-place: terminal\n', gitOk));
  const data = await json(app, '/api/start', { repo: '/r/forge' });
  assert.equal(data.place, 'terminal');
  assert.equal(data.places.find((p) => p.key === 'terminal').kinds.find((k) => k.on).key, 'codex');
  const response = await app({ ...POST('/start', { repo: '/r/forge', from: 'scratch', title: 'Repo defaults', way: 'full-access' }), headers: { accept: 'application/json' } });
  assert.equal(JSON.parse(response.body).ok, true);
  assert.equal(f.opened[0].argv[0], 'codex');
});

test('remembered place and harness independently override repo defaults', async () => {
  const { app } = setup({}, withLoop('start-harness: codex\nstart-place: forge\n'));
  const data = await json(app, '/api/start', { repo: '/r/forge' });
  const open = () => startDrafts().open({ repo: '/r/forge' });
  let pick = startFill(data, open(), JSON.stringify({ '/r/forge': { place: 'terminal' } }));
  assert.equal(pick.place, 'terminal'); assert.equal(pick.kind, 'codex');
  pick = startFill(data, open(), JSON.stringify({ '/r/forge': { kind: 'missing' } }));
  assert.equal(pick.kind, 'missing');
  assert.equal(startSays(data, { ...pick, text: 'Work' }).need, 'kind');
});

test('a model choice alone does not pin the default harness', async () => {
  const first = opened(await offer({}, {}, withLoop('start-harness: codex\ncodex-models: haiku=gpt-6\n')));
  const { saved } = startChoose({ pick: first }, 'model', 'haiku');
  const next = opened(await offer({}, {}, withLoop('start-harness: claude\n')), undefined, saved);
  assert.equal(next.kind, 'claude');
  assert.equal(next.model, '');
});

test('address agent overrides repo harness and a saved sandbox uses the machine agent', async () => {
  const run = withLoop('start-harness: codex\nstart-place: terminal\n');
  const explicit = await offer({ agent: 'claude' }, {}, run);
  assert.equal(opened(explicit).kind, 'claude');
  const data = await offer({}, {}, run);
  assert.equal(opened(data, undefined, JSON.stringify({ '/r/forge': { place: 'sandboxed' } })).kind, 'claude');
});

test('repo defaults and explicit choices stay independent across starts and repositories', async () => {
  const first = await offer({}, {}, withLoop('start-harness: claude\nstart-place: terminal\n'));
  const initial = opened(first), placeOnly = startChoose({ pick: initial }, 'place', 'forge');
  const nextData = await offer({}, {}, withLoop('start-harness: codex\nstart-place: terminal\n'));
  const next = opened(nextData, undefined, placeOnly.saved);
  assert.deepEqual([next.place, next.kind], ['forge', 'codex']);
  assert.equal(startSays(nextData, { ...next, text: 'Work' }).need, 'kind'); // Codex cannot open in Forge
  const harnessOnly = startChoose({ pick: initial }, 'kind', 'codex');
  const later = opened(await offer({}, {}, withLoop('start-harness: claude\nstart-place: forge\n')), undefined, harnessOnly.saved);
  assert.deepEqual([later.place, later.kind], ['forge', 'codex']);
  assert.equal(startFill(nextData, next, placeOnly.saved), next); // another fetch never changes an open choice
  const other = { ...nextData, repo: { ...nextData.repo, root: '/r/other' } };
  assert.deepEqual([opened(other, { repo: '/r/other' }, placeOnly.saved).place, opened(other, { repo: '/r/other' }, placeOnly.saved).kind], ['terminal', 'codex']);
  const removed = opened({ ...nextData, places: nextData.places.map((p) => ({ ...p, kinds: p.kinds.filter((k) => k.key !== 'codex') })) });
  assert.equal(removed.kind, 'codex');
  assert.equal(startSays(nextData, { ...removed, text: 'Work' }).need, null);
  assert.equal(startSays({ ...nextData, places: nextData.places.map((p) => ({ ...p, kinds: p.kinds.filter((k) => k.key !== 'codex') })) }, { ...removed, text: 'Work' }).need, 'kind');
});

test('a remembered Full access place uses repo harness when repo defaults to Sandboxed', async () => {
  const data = await offer({}, {}, withLoop('build-with: sandboxed\nstart-harness: codex\nstart-place: forge\n'));
  const pick = opened(data, undefined, JSON.stringify({ '/r/forge': { place: 'terminal' } }));
  assert.deepEqual([pick.place, pick.kind], ['terminal', 'codex']);
});

test('explicit launch choices override repo defaults and sandboxed ignores them', async () => {
  const loop = withLoop('start-harness: codex\nstart-place: forge\n', gitOk);
  const explicit = setup({}, loop);
  const response = await explicit.app({ ...POST('/start', { ...scratch, title: 'Explicit', agent: 'claude', how: 'terminal' }), headers: { accept: 'application/json' } });
  assert.equal(JSON.parse(response.body).ok, true);
  assert.deepEqual([explicit.f.opened[0].argv[0], explicit.f.opened[0].how], ['claude', 'terminal']);
  const sandbox = setup({}, loop);
  const boxed = await sandbox.app({ ...POST('/start', { repo: '/r/forge', from: 'scratch', title: 'Sandbox', way: 'sandboxed' }), headers: { accept: 'application/json' } });
  assert.equal(JSON.parse(boxed.body).ok, true);
  assert.deepEqual([sandbox.f.opened[0].argv[0], sandbox.f.opened[0].how], ['claude', 'terminal']);
});

test('switching Sandboxed recomputes only an implicit agent and resets its model', async () => {
  const data = await offer({}, {}, withLoop('start-harness: codex\ncodex-models: haiku=gpt-6\n'));
  const first = opened(data);
  const model = startChoose({ pick: first, data }, 'model', 'haiku');
  const boxed = startChoose({ ...model, data }, 'place', 'sandboxed');
  assert.deepEqual([boxed.pick.kind, boxed.pick.model], ['claude', '']);
  const full = startChoose({ ...boxed, data }, 'place', 'terminal');
  assert.deepEqual([full.pick.kind, full.pick.model], ['codex', '']);
  const explicit = startChoose({ pick: first, data }, 'kind', 'codex');
  const kept = startChoose({ ...explicit, data }, 'place', 'sandboxed');
  assert.equal(kept.pick.kind, 'codex');
  assert.equal(startChoose({ ...kept, data }, 'place', 'terminal').pick.kind, 'codex');
});
