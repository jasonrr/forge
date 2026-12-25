import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, fakeStream, seed } from "./fake.js";
import { routeOf } from "./app/logic.js";

const GENERAL = "assistant-general", RUN = "assistant-c1", WORKER = "ab12cd34";
const track = "/w/feat-x", repo = "/r/forge";

const setup = ({ sandbox = true, enabled = true, state = "idle", review = null, streamEnd = false } = {}) => {
  const settings = { enabled, state, review, failOpen: false };
  const line = JSON.stringify({ kind: "said", n: 1, q: 1, text: "Transcript", queued: false });
  const stream = fakeStream([line], { end: streamEnd });
  const session = { id: WORKER, track, state: "idle", kind: "codex" };
  const f = fakeCore({ relays: () => [session], stream: stream.make }, (cmd, args) => {
    if (cmd !== "muster") return {};
    const [area, op, scope] = args;
    if (area === "assistant" && op === "info") {
      const data = settings.enabled ? { ok: true, scope, id: "assistant-" + scope, state: settings.state, model: "openai/test", seq: 1,
        ...(scope !== "general" && settings.review ? { review: settings.review } : {}) }
        : { ok: false, why: "The Forge assistant is disabled in Settings." };
      return { code: data.ok ? 0 : 1, stdout: JSON.stringify(data) };
    }
    if (area === "assistant" && op === "open") {
      const data = settings.failOpen ? { ok: false, why: "Provider refused the model." } : { ok: true, id: "assistant-" + scope };
      return { code: data.ok ? 0 : 1, stdout: JSON.stringify(data) };
    }
    if (area === "relay") return { code: 0 };
    return {};
  });
  const { run } = seed(f);
  Object.assign(run, { kind: sandbox ? "sandboxed" : "full-access", branch: "feat/x", worktree: track });
  const app = createApp({ ...f, auto: false, script: "/x" });
  const req = (path, fields = {}, method = "GET") => app({ method, path, query: new URLSearchParams(method === "GET" ? fields : {}), form: new URLSearchParams(method === "POST" ? fields : {}),
    headers: { accept: "application/json" } });
  const json = async (...args) => JSON.parse((await req(...args)).body);
  const commands = (...areas) => f.calls.filter((c) => c.cmd === "muster" && areas.includes(c.args[0])).map((c) => c.args);
  return { ...f, req, json, commands, run, settings, stream };
};

test("Assistant has a general chat independent of repositories and opening its page is read-only", async () => {
  const s = setup({ state: "gone" });
  s.core.repos.length = 0;
  assert.deepEqual(routeOf("/assistant"), { page: "assistant", params: {} });
  assert.equal((await s.req("/assistant")).status, 200);
  const data = await s.json("/api/assistant", { scope: "c1", repo });
  assert.equal(data.chat.id, GENERAL);
  assert.match(data.chat.html, /Message the assistant/);
  assert.doesNotMatch(data.chat.html, /End session|name="text"[^>]*disabled/);
  assert.deepEqual(s.commands("assistant", "relay"), [["assistant", "info", "general"]]);
});

test("a Sandboxed run keeps its own chat and the existing review decision when its worker is gone", async () => {
  const s = setup({ state: "gone", review: { state: "failed", why: "Review failed at the provider." } });
  s.A.relays = () => [];
  const data = await s.json("/api/track", { repo, path: track, tab: "chat" });
  assert.equal(data.chat.id, RUN);
  assert.deepEqual(data.chat.review, s.settings.review);
  assert.equal(data.tabs.find(({ key }) => key === "chat").empty, false);
  assert.equal(data.rail.ask.requests[0].id, "rq1");
  assert.deepEqual(s.commands("assistant", "relay"), [["assistant", "info", "c1"]]);
});

test("the server routes watch and send to the chat for the requested page, never to a supplied scope or stale id", async () => {
  const s = setup();
  for (const [fields, id, scope] of [[{}, GENERAL, "general"], [{ repo, track }, RUN, "c1"]]) {
    const q = fields.track ? { repo, path: track } : {};
    const bad = id === GENERAL ? RUN : GENERAL;
    for (const chat of [bad, WORKER]) {
      assert.equal((await s.req("/chat/events", { ...q, chat })).status, 404);
      assert.equal((await s.json("/chat/send", { ...fields, chat, text: "Spoofed" }, "POST")).ok, false);
    }
    const events = await s.req("/chat/events", { ...q, chat: id, scope: "other" });
    const lines = [], close = [];
    events.stream((line) => lines.push(line), (fn) => close.push(fn));
    await new Promise((done) => setTimeout(done, 20));
    close.forEach((fn) => fn());
    assert.match(lines.join(""), /Transcript/);
    assert.deepEqual(s.stream.made.at(-1).args, ["relay", "watch", id]);
    assert.equal((await s.json("/chat/send", { ...fields, chat: id, scope: "other", text: "Hello" }, "POST")).ok, true);
    assert.deepEqual(s.commands("assistant", "relay").filter((a) => a[1] !== "info").slice(-2),
      [["assistant", "open", scope], ["relay", "send", id, "--text=Hello"]]);
    assert.equal((await s.json("/chat/stop", { ...fields, chat: id }, "POST")).ok, true);
    assert.deepEqual(s.commands("relay").at(-1), ["relay", "cancel", id]);
  }
});

test("disabled assistant, failed open, and obsolete review commands do not send", async () => {
  const s = setup({ enabled: false });
  assert.match((await s.json("/api/assistant")).chat.off, /disabled in Settings/);
  assert.equal((await s.json("/chat/send", { chat: GENERAL, text: "Hi" }, "POST")).ok, false);
  assert.equal((await s.req("/chat/events", { chat: GENERAL })).status, 404);
  s.settings.enabled = true;
  s.settings.failOpen = true;
  assert.match((await s.json("/chat/send", { chat: GENERAL, text: "Hi" }, "POST")).said, /Provider refused/);
  s.settings.failOpen = false;
  const retry = { repo, track, chat: RUN };
  assert.equal((await s.json("/chat/retry-review", retry, "POST")).ok, false);
  s.settings.review = { state: "failed", why: "Review failed" };
  assert.equal((await s.json("/chat/retry-review", retry, "POST")).ok, true);
  assert.deepEqual(s.commands("relay"), [["relay", "send", RUN, "--text=Retry review"]]);
});

test("Full access keeps its bound relay and cannot use the assistant routes for that track", async () => {
  const s = setup({ sandbox: false });
  const data = await s.json("/api/track", { repo, path: track, tab: "chat" });
  assert.equal(data.chat.id, WORKER);
  assert.equal((await s.json("/chat/send", { repo, track, chat: RUN, text: "Hi" }, "POST")).ok, false);
  assert.equal((await s.json("/chat/send", { repo, track, chat: WORKER, text: "Hi" }, "POST")).ok, true);
  assert.equal((await s.json("/chat/retry-review", { repo, track, chat: WORKER }, "POST")).ok, false);
  assert.deepEqual(s.commands("assistant", "relay"), [["relay", "send", WORKER, "--text=Hi", "--track", track]]);
});

test("a Sandboxed row without a local worktree opens its own read-only Chat page", async () => {
  const s = setup();
  s.core.repos[0].data.worktrees.pop();
  const home = await s.json("/api/home");
  const row = home.lanes.flatMap((lane) => lane.rows).find((row) => row.key.includes(":c1:"));
  assert.ok(row.href);
  const { params } = routeOf(row.href);
  assert.equal(params.tab, "chat");
  const data = await s.json("/api/track", params);
  assert.equal(data.chat.id, RUN);
  assert.deepEqual(data.tabs.map((tab) => tab.key), ["chat"]);
  assert.deepEqual(data.rail.acts, []);
  assert.equal((await s.req("/api/track", { ...params, path: "run:missing" })).status, 404);
  assert.equal((await s.req("/mockup", { ...params, f: "mockup.html" })).status, 404);
  assert.equal((await s.json("/chat/send", { repo, track: params.path, chat: RUN, text: "Hi" }, "POST")).ok, true);
  assert.deepEqual(s.commands("relay"), [["relay", "send", RUN, "--text=Hi"]]);
});

test("a run replacement ends its old stream before another piece can be sent", async () => {
  const s = setup();
  const events = await s.req("/chat/events", { repo, path: track, chat: RUN });
  const out = [], closers = [];
  events.stream((line) => out.push(line), (close) => closers.push(close));
  const source = s.stream.made[0];
  s.run.card = "replacement";
  source.emit(JSON.stringify({ kind: "said", n: 2, q: 2, text: "Old turn", queued: false }));
  assert.deepEqual(out, ['event: gone\ndata: {"changed":true}\n\n']);
  assert.equal(source.stopped, true);
  for (const close of closers) close();
});
