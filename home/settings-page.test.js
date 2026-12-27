import test from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, seed } from "./fake.js";
import { RELEASE_CODE, PLACES } from "./model.js";
import { NOWHERE } from "./app/logic.js";

test("Settings has an app shell and its own script, with the usual theme", async () => {
  const f = fakeCore();
  seed(f);
  const app = createApp({ core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh" });
  for (const path of ["/settings", "/app/settings.js"]) {
    const r = await app({ method: "GET", path, query: new URLSearchParams(), form: new URLSearchParams(), headers: {} });
    assert.equal(r.status, 200);
    if (path === "/settings") assert.match(r.body, /theme.js.*settings.js/s);
    else assert.match(r.body, /"project", "Local project"/);
  }
});

test("Start and the release page use product language", () => {
  assert.doesNotMatch(JSON.stringify([RELEASE_CODE, PLACES, NOWHERE]), /muster/i);
});

test("a new checkout gets independent defaults and an existing file keeps its implicit choices", async () => {
  const { initialHooks, changed } = await import("./app/settings.js");
  const values = { routing: "on", tracking: "off", mode: "", "build-with": "" };
  assert.deepEqual(initialHooks({ configured: true, values }), values);
  assert.deepEqual(changed(values, { ...values, routing: "off" }), { routing: "off" });
  assert.deepEqual(initialHooks(null), { tracking: "on", routing: "off", mode: "ask", "build-with": "full-access" });
});

test("sharing a personal file previews mappings and inline lenses alongside the edit", async () => {
  const { personalPreview } = await import("./app/settings.js");
  const values = { mode: "ask", "pi-models": "opus=test/model", lenses: "- rules: Follow AGENTS.md", icon: "" };
  assert.deepEqual(personalPreview(values, { mode: "auto" }), [["pi-models", "opus=test/model"], ["lenses", "- rules: Follow AGENTS.md"]]);
});

test("service comparisons distinguish a stale form from an external plist change", async () => {
  const { saveInstalled } = await import("./service-settings.js");
  const current = { enabled: true, port: 8801, allow: [], links: [], name: "", multiplexer: "relay" };
  const A = { home: () => "/h", exec: async () => ({ code: 0, stdout: '["node","server.js","--port","8802"]' }) };
  await assert.rejects(saveInstalled(A, current, { previous: {}, service: current }), { code: "STALE" });
  await assert.rejects(saveInstalled(A, current, { previous: current, service: current }, () => []), (e) => !e.code && /Restart Home/.test(e.message));
});

test("service changes cannot swap app and release origins", async () => {
  const { saveInstalled } = await import("./service-settings.js");
  for (const allow of [[], ["you@example.org"]]) {
    const current = { enabled: true, port: 8801, allow, links: [], name: "home.ts.net", multiplexer: "relay" };
    for (const port of [8799, 8803, 8811]) {
      await assert.rejects(saveInstalled({}, current, { previous: current, service: { ...current, port } }, () => []), /separate.*8805/);
    }
  }
});

test("several permitted moves cannot put the release page on an earlier app origin", async () => {
  const { saveInstalled } = await import("./service-settings.js");
  let current = { enabled: true, port: 8801, allow: [], links: [], name: "", multiplexer: "relay" };
  const A = { home: () => "/h", exec: async () => ({ code: 0, stdout: JSON.stringify(["node", "server", "--port", String(current.port), "--multiplexer", "relay"]) }) };
  const save = (port) => saveInstalled(A, current, { previous: current, service: { ...current, port } }, () => [], async () => {});
  for (const port of [8805, 8812]) {
    await save(port);
    current = { ...current, port };
  }
  await assert.rejects(save(8799), /separate/);
});

test("general settings forward assistant model and access to muster", async () => {
  const { settings } = await import("./settings.js");
  const calls = [];
  const values = { assistant_enabled: true, assistant_model: "openai/gpt-5.4", assistant_access: ["runs", "project", "tests"] };
  const A = { exec: async (_cmd, _args, { input }) => {
    calls.push(JSON.parse(input));
    return { code: 0, stdout: JSON.stringify({ version: "v", values: {}, repos: [] }) };
  } };
  const { api } = settings({ A, repositories: {}, refresh: async () => {} });
  const form = new URLSearchParams({ data: JSON.stringify({ action: "general", version: "v", values }) });
  assert.deepEqual(await api({ path: "/settings", form }), { ok: true });
  assert.deepEqual(calls.at(-1), { version: "v", values });
});
