import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { PLACES } from "./model.js";

const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const POST = (form) => rq({ method: "POST", path: "/focus", form: new URLSearchParams({ repo: "/r/forge", ...form }) });
// The seeded track /w/feat-x, with an agent in its worktree that works.
const setup = ({ agents = [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }], focus, ...over } = {}) => {
  const focused = [];
  const f = fakeCore({ agents: () => agents, focus: focus ?? (async (a) => { focused.push(a); }), ...over });
  // Each agent with no mux of its own is the Herdr file's, which is up when the terminal is.
  f.A.offOf = over.offOf ?? (() => (f.A.up("terminal") ? null : PLACES.terminal.off));
  seed(f);
  return { focused, app: createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" }), f };
};
const KEY = "t::/w/feat-x";
const home = async (app) => JSON.parse((await app(rq({ path: "/api/home", query: new URLSearchParams("repo=/r/forge") }))).body);
const said = async (app) => (await home(app)).toasts.map((t) => `${t.title} ${t.text}`).join("\n"); // each message is given once

test("POST /focus opens the tab of the row's agent and says nothing", async () => {
  const { app, focused } = setup();
  const r = await app(POST({ key: KEY }));
  assert.equal(r.status, 303);
  assert.deepEqual(focused, ["t3"]);
  assert.ok(!(await said(app)).includes("did not open"));
});

test("the row of a track with an agent has the Open agent button", async () => {
  const { app } = setup();
  const row = (await home(app)).lanes.flatMap((l) => l.rows).find((r) => r.key === KEY);
  assert.deepEqual(row.acts.filter((a) => a.focus), [{ label: "Open agent", focus: { key: KEY, repo: "/r/forge" } }]);
});

test("Open agent needs the terminal, also when the server's default place is Forge", async () => {
  const only = (open) => setup({ first: "forge", up: (how = "forge") => how === open }), actsOf = async (app) => rowOf(await home(app)).acts.map((a) => [a.label, a.off ?? null]);
  const rowOf = (j) => j.lanes.flatMap((l) => l.rows).find((r) => r.key === KEY);
  const a = only("terminal"); // muster does not answer, the Herdr window is open
  assert.deepEqual(await actsOf(a.app), [["Open agent", null]]);
  await a.app(POST({ key: KEY }));
  assert.deepEqual(a.focused, ["t3"]);
  const b = only("forge"); // the window is closed
  assert.deepEqual(await actsOf(b.app), [["Open agent", "No Herdr window is open on this machine."]]);
  await b.app(POST({ key: KEY }));
  assert.deepEqual(b.focused, []);
});

test("a Full access question keeps its Answer form without a Sandboxed Chat shortcut", async () => {
  const { app, f } = setup();
  const files = f.store.get("forge.muster.").files;
  Object.assign(files.runs[0], { kind: "full-access", branch: "feat/x", worktree: "/w/feat-x", state: "waiting", actor: "human", runState: "asking", pr: null });
  Object.assign(files.requests[0], { kind: "question", choices: [["Yes", "No"]] });
  const row = (await home(app)).lanes.flatMap((l) => l.rows).find((r) => r.key.includes(":c1:"));
  assert.ok(row.ask.requests.length);
  assert.ok(!row.acts.some((a) => a.label === "Open agent"));
});

test("Open agent of a track with a chat carries the address of its Chat tab", async () => {
  const chat = "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=chat", key = "run::c9:/r/forge";
  for (const [open, act] of [[true, { focus: { key, repo: "/r/forge" } }], [false, { off: "No Herdr window is open on this machine." }]]) {
    const { app, f } = setup({ first: "forge", up: (how = "forge") => open || how === "forge" });
    f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", chat: { id: "s1", agent: "claude", lines: true, interrupt: true } });
    const row = (await home(app)).lanes.flatMap((l) => l.rows).find((r) => r.key === key);
    assert.deepEqual(row.acts.filter((a) => a.label === "Open agent"), [{ label: "Open agent", ...act, chat }]);
  }
});

test("POST /focus of a row with no agent runs nothing and says so", async () => {
  const { app, focused } = setup({ agents: [] });
  assert.equal((await app(POST({ key: KEY }))).status, 303);
  assert.deepEqual(focused, []);
  assert.ok((await said(app)).includes("That row has no agent tab now. Nothing ran."));
});

test("a form's address is ignored", async () => {
  const { app, focused } = setup();
  await app(POST({ key: KEY, address: "t9" }));
  assert.deepEqual(focused, ["t3"]);
});

test("a focus that throws says the tab did not open", async () => {
  const { app } = setup({ focus: async () => { throw new Error("no such terminal"); } });
  await app(POST({ key: KEY }));
  assert.ok((await said(app)).includes("The tab did not open: no such terminal"));
});

test("Open agent is off by the program of the row's own agent", async () => {
  const offOf = (mux) => (mux === "herdr-app" ? PLACES.terminal.off : null);
  const actsOf = async (app) => (await home(app)).lanes.flatMap((l) => l.rows).find((r) => r.key === KEY).acts.map((a) => [a.label, a.off ?? null]);
  const agent = (mux) => [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x", mux }];
  const other = setup({ agents: agent("other"), offOf, up: () => false }); // the Herdr file, which starts in the terminal, is down
  assert.deepEqual(await actsOf(other.app), [["Open agent", null]]);
  await other.app(POST({ key: KEY }));
  assert.deepEqual(other.focused, ["t3"]);
  const herdr = setup({ agents: agent("herdr-app"), offOf });
  assert.deepEqual(await actsOf(herdr.app), [["Open agent", "No Herdr window is open on this machine."]]);
  await herdr.app(POST({ key: KEY }));
  assert.deepEqual(herdr.focused, []);
});

test("POST /focus sends the agent's own mux with its address", async () => {
  const calls = [];
  const { app } = setup({ agents: [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x", mux: "x" }], focus: async (...a) => { calls.push(a); } });
  await app(POST({ key: KEY, mux: "y" }));
  assert.deepEqual(calls, [["t3", "x"]]);
});

test("a row whose agent has a mux keeps its Open tab step", async () => {
  const { app, f } = setup({ agents: [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x", mux: "herdr-app" }] });
  f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "working", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main" });
  const row = (await home(app)).lanes.flatMap((l) => l.rows).find((r) => r.key === "run::c9:/r/forge");
  assert.deepEqual(row.acts.filter((a) => a.focus).map((a) => a.label), ["Open agent"]);
});

test("a row whose agent is in Rex reaches the Rex file's focus", async () => {
  const seen = [];
  const { app } = setup({ agents: [{ address: "b7", status: "working", key: "claude", cwd: "/w/feat-x", mux: "rex" }], focus: async (address, mux) => { seen.push([address, mux]); }, offOf: () => null });
  await app(POST({ key: KEY }));
  assert.deepEqual(seen, [["b7", "rex"]]);
});
