import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, fakeStream, seed } from "./fake.js";
import { routeOf } from "./app/logic.js";

const GENERAL = "assistant-general", RUN = "assistant-c1", WORKER = "ab12cd34";
const track = "/w/feat-x", repo = "/r/forge";

const setup = ({ sandbox = true, enabled = true, state = "idle", review = null, streamEnd = false, launch = () => ({ code: 0, stdout: JSON.stringify({ worktree: "/w/web-home" }) }) } = {}) => {
  const settings = { enabled, state, review, failOpen: false };
  const line = JSON.stringify({ kind: "said", n: 1, q: 1, text: "Transcript", queued: false });
  const stream = fakeStream([line], { end: streamEnd });
  const session = { id: WORKER, track, state: "idle", kind: "codex" };
  const f = fakeCore({ relays: () => [session], stream: stream.make }, (cmd, args) => {
    if (cmd === "git") return { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 };
    if (cmd === "gh" && args[0] === "issue" && args[1] === "list") return { code: 0, stdout: JSON.stringify([{ number: 7, title: "Seven" }]) };
    if (cmd !== "muster") return {};
    if (args[0] === "launch") return launch();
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
  f.core.refreshHome = async () => {}; // keep the fake repo inventory across starts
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


const start = (s, text, fields = {}) => s.json("/chat/send", { chat: GENERAL, text, ...fields }, "POST");
const homeLink = "/?repo=%2Fr%2Fforge";

test("Assistant starts a Full access brief in the usual worktree and shares Start work's duplicate check", async () => {
  const s = setup();
  const worktree = "/home/u/.forge/worktrees/forge/feat-add-a-search";
  const command = "Start Full access in O/Forge: Add a search\r\nKeep the page size.\r\nInclude empty results.";
  const r = await start(s, command);
  assert.equal(r.ok, true);
  assert.match(r.said, /Agent started/);
  assert.equal(r.location, "/track?repo=%2Fr%2Fforge&path=" + encodeURIComponent(worktree));
  assert.equal(s.opened.length, 1);
  assert.equal(s.opened[0].folder, worktree);
  assert.match(s.opened[0].task, /Add a search\n\nKeep the page size.\nInclude empty results.\n\n--mode ask --build-with full-access --build-in current-session$/);
  const duplicate = await s.json("/start", { repo, title: "Add a search", way: "full-access" }, "POST");
  assert.equal(duplicate.ok, false);
  assert.match(duplicate.toast.text, /started already/);
  assert.equal(s.opened.length, 1);
  assert.deepEqual(s.commands("relay"), []);
});

test("chat and Start work cannot open agents concurrently", { timeout: 5000 }, async () => {
  const s = setup(), open = s.A.openAgent;
  const { promise: entered, resolve: entering } = Promise.withResolvers();
  const { promise: held, resolve: release } = Promise.withResolvers();
  s.A.openAgent = async (args) => { entering(); await held; return open(args); };
  const launch = start(s, "Start Full access in o/forge: Add a search");
  await entered;
  try {
    const duplicate = await s.json("/start", { repo, title: "Add a search", way: "full-access" }, "POST");
    assert.equal(duplicate.ok, false);
    assert.match(duplicate.toast.text, /Another action is running/);
  } finally { release(); }
  assert.equal((await launch).ok, true);
  assert.equal(s.opened.length, 1);
});

test("Assistant opens Sandboxed intake for an issue and launches a Sandboxed draft directly", async () => {
  const s = setup();
  const issue = await start(s, "Start Sandboxed in o/forge: #7");
  assert.equal(issue.ok, true);
  assert.match(issue.said, /intake agent for #7/);
  assert.equal(issue.location, homeLink);
  assert.equal(s.opened.length, 1);
  assert.equal(s.opened[0].folder, repo);
  assert.match(s.opened[0].task, /#7 --mode ask --sandboxed --agent claude$/);
  const draft = await start(s, "Start Sandboxed in o/forge: draft web-home");
  assert.equal(draft.ok, true);
  assert.match(draft.said, /run started on the branch feat\/web-home/i);
  assert.equal(draft.location, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Fweb-home");
  assert.equal(s.opened.length, 1);
  assert.equal(s.commands("launch").length, 1);
  assert.ok(s.commands("launch")[0].includes("docs/decisions/2026-12-06-web-home.md"));
  assert.deepEqual(s.commands("relay"), []);
});

test("Assistant opens a Full access draft's agent in the repo before a track exists", async () => {
  const s = setup();
  const r = await start(s, "Start Full access in o/forge: draft web-home");
  assert.equal(r.ok, true);
  assert.match(r.said, /continue the draft/);
  assert.equal(r.location, homeLink);
  assert.equal(s.opened.length, 1);
  assert.equal(s.opened[0].folder, repo);
});

test("Assistant refuses unsafe or unknown launch targets and keeps ordinary chat on the relay", async () => {
  const s = setup();
  const command = "Start Sandboxed in o/forge: #7";
  for (const [text, fields, reason] of [
    [command, { chat: RUN }, /chat changed/],
    [command, { image: "x" }, /picture/i],
    ["Start Sandboxed in o/other: #7", {}, /connected repository/i],
    ["Start Sandboxed in o/forge: #0", {}, /issue number/],
    ["Start Sandboxed in o/forge: #9007199254740992", {}, /issue number/],
    ["Start Sandboxed in o/forge: #8", {}, /issue/i],
    ["Start Sandboxed in o/forge: draft missing", {}, /draft/i],
    ["Start Sandboxed in o/forge:  ", {}, /brief/i],
  ]) {
    const r = await start(s, text, fields);
    assert.equal(r.ok, false, text);
    assert.match(r.said, reason, text);
  }
  s.core.repos.push({ ...s.core.repos[0], root: "/r/other" });
  assert.match((await start(s, command)).said, /more than one|ambiguous/i);
  s.settings.enabled = false;
  assert.match((await start(s, command)).said, /disabled/);
  s.settings.enabled = true;
  for (const text of ['"' + command + '"', "Example: " + command]) assert.equal((await start(s, text)).ok, true);
  assert.equal((await start(s, command, { repo, track, chat: RUN })).ok, true);
  assert.equal(s.commands("relay").length, 3);
  assert.equal(s.opened.length, 0);
  assert.deepEqual(s.commands("launch"), []);
});

test("Assistant holds the Start work key when an opener or launch loses its acknowledgement", async () => {
  const killed = Object.assign(new Error("launch timed out"), { killed: true, signal: "SIGTERM" });
  for (const failure of [killed, Object.assign(new Error("opener did not confirm"), { uncertain: true })]) {
    const s = setup();
    let attempts = 0;
    s.A.openAgent = async () => { attempts++; throw failure; };
    const command = "Start Full access in o/forge: Add a search";
    const r = await start(s, command);
    assert.equal(r.ok, false);
    assert.equal(r.lost, true);
    assert.equal(r.location, homeLink);
    assert.match((await start(s, command)).said, /started already/);
    assert.equal(attempts, 1);
  }

  const s = setup({ launch: () => killed });
  const r = await start(s, "Start Sandboxed in o/forge: draft web-home");
  assert.equal(r.ok, false);
  assert.equal(r.lost, true);
  assert.equal(r.location, homeLink);
  const duplicate = await s.json("/start", { repo, draft: "web-home", way: "sandboxed" }, "POST");
  assert.equal(duplicate.ok, false);
  assert.match(duplicate.toast.text, /started already/);
  assert.equal(s.commands("launch").length, 1);
});

test("Assistant reports a refused engine launch and links to Home", async () => {
  const s = setup({ launch: () => ({ code: 1, stderr: "muster launch: first role did not take its brief" }) });
  const receipt = await start(s, "Start Sandboxed in o/forge: draft web-home");
  assert.equal(receipt.ok, false);
  assert.equal(receipt.lost, undefined);
  assert.equal(receipt.said, "first role did not take its brief");
  assert.equal(receipt.location, homeLink);
  assert.equal(s.commands("launch").length, 1);
  assert.deepEqual(s.commands("relay"), []);
});

test("a timed-out draft branch check leaves the launch available to retry", async () => {
  const s = setup(), exec = s.A.exec;
  let fail = true;
  s.A.exec = async (cmd, args, opts) => {
    if (fail && cmd === "git" && args.includes("ls-remote")) {
      fail = false;
      throw Object.assign(new Error("branch check timed out"), { killed: true, signal: "SIGTERM" });
    }
    return exec(cmd, args, opts);
  };
  const command = "Start Sandboxed in o/forge: draft web-home";
  const receipt = await start(s, command);
  assert.equal(receipt.ok, false);
  assert.equal(receipt.lost, undefined);
  assert.equal(receipt.said, "branch check timed out");
  assert.deepEqual(s.commands("launch"), []);
  assert.equal((await start(s, command)).ok, true);
  assert.equal(s.commands("launch").length, 1);
});
