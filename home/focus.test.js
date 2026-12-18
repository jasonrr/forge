import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";

const rq = (over = {}) => ({ method: "GET", path: "/", query: new URLSearchParams(""), form: new URLSearchParams(""), headers: {}, ...over });
const POST = (form) => rq({ method: "POST", path: "/focus", form: new URLSearchParams({ repo: "/r/forge", ...form }) });
// The seeded track /w/feat-x, with an agent in its worktree that works.
const setup = ({ agents = [{ address: "t3", status: "working", key: "claude", cwd: "/w/feat-x" }], focus } = {}) => {
  const focused = [];
  const f = fakeCore({ agents: () => agents, focus: focus ?? (async (a) => { focused.push(a); }) });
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
