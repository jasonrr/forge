import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "./server.js";
import { fakeCore, fakeStream, seed } from "./fake.js";
import { actsHere, routeOf } from "./app/logic.js";

const GENERAL = "assistant-general", RUN = "assistant-c1", WORKER = "ab12cd34";
const track = "/w/feat-x", repo = "/r/forge";

const setup = ({ pictures, sandbox = true, enabled = true, state = "idle", why = null, review = null, streamEnd = false, launch = () => ({ code: 0, stdout: JSON.stringify({ worktree: "/w/web-home" }) }), offer = () => ({ code: 0 }),
  lines = [], devLoop = null, auto = false } = {}) => {
  const settings = { enabled, state, review, failOpen: false };
  const line = JSON.stringify({ kind: "said", n: 1, q: 1, text: "Transcript", queued: false });
  const stream = fakeStream([line, ...lines], { end: streamEnd });
  const session = { id: WORKER, track, state: "idle", kind: "codex" };
  const f = fakeCore({ relays: () => [session], stream: stream.make }, (cmd, args, opts) => {
    if (cmd === "git") return { code: args.includes("show-ref") ? 1 : args.includes("ls-remote") ? 2 : 0 };
    if (cmd === "gh" && args[0] === "issue" && args[1] === "list") return { code: 0, stdout: JSON.stringify([{ number: 7, title: "Seven" }]) };
    if (cmd === "cat") return devLoop ? { code: 0, stdout: "dev-loop.sh" } : {};
    if (cmd === "bash") return devLoop && opts.cwd === repo ? { code: 0, stdout: devLoop } : {};
    if (cmd !== "muster") return {};
    if (args[0] === "relay" && args[1] === "offer") {
      const r = offer(args);
      if (r.code === 0 && args.includes("taken") && r.stdout === undefined) {
        if (args[2] !== (settings.offerChat ?? GENERAL)) return { code: 1, stdout: "that start is no longer open" };
        return { ...r, stdout: JSON.stringify(settings.proposal ?? { offer: "5-1", access: "Full access", repo: "o/forge", brief: "Add a search" }) };
      }
      return r;
    }
    if (args[0] === "launch") return launch();
    const [area, op, scope] = args;
    if (area === "assistant" && op === "info") {
      const data = settings.enabled ? { ok: true, scope, id: "assistant-" + scope, state: settings.state, why, model: "openai/test", seq: 1,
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
  const app = createApp({ ...f, auto, pictures, script: "/x" });
  const req = (path, fields = {}, method = "GET") => app({ method, path, query: new URLSearchParams(method === "GET" ? fields : {}), form: new URLSearchParams(method === "POST" ? fields : {}),
    headers: { accept: "application/json" } });
  const json = async (...args) => JSON.parse((await req(...args)).body);
  const commands = (...areas) => f.calls.filter((c) => c.cmd === "muster" && areas.includes(c.args[0])).map((c) => c.args);
  return { ...f, app, req, json, commands, run, settings, stream };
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

test("after a normal end the chat shows no error, and the next message opens the same chat and goes to it", async () => {
  const s = setup({ state: "gone", why: "ended" });
  const { chat } = await s.json("/api/assistant");
  assert.doesNotMatch(chat.html, /The assistant paused|name="text"[^>]*disabled/);
  assert.equal((await s.json("/chat/send", { repo: "", track: "", chat: chat.id, text: "Go on" }, "POST")).ok, true);
  const calls = s.commands("assistant", "relay").filter((a) => a[1] !== "info");
  assert.deepEqual(calls.map((a) => a.slice(0, 3)), [["assistant", "open", "general"], ["relay", "send", GENERAL]]);
});

test("an assistant killed at work tells an open page why, and one that ended normally shows no error", async () => {
  for (const [why, shown] of [["the assistant stopped unexpectedly", true], ["ended", false]]) {
    const s = setup({ state: "gone", why, streamEnd: true, lines: [JSON.stringify({ kind: "state", n: 2, state: "working", why: null })] });
    const events = await s.req("/chat/events", { chat: GENERAL }), out = [], closers = [];
    events.stream((line) => out.push(line), (fn) => closers.push(fn));
    await new Promise((done) => setTimeout(done, 30));
    closers.forEach((fn) => fn());
    const status = out.filter((l) => l.startsWith("event: piece")).map((l) => JSON.parse(l.split("data: ")[1])).filter((p) => p.id === "status").at(-1).html;
    assert.doesNotMatch(status, /data-working/);
    assert.equal(status.includes("The assistant paused") && status.includes(why), shown);
    assert.equal(out.at(-1), "event: gone\ndata: {}\n\n");
  }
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
  const retry = { repo, track, chat: RUN, failure: "1234" };
  assert.equal((await s.json("/chat/retry-review", retry, "POST")).ok, false);
  s.settings.review = { state: "failed", failure: "1234", why: "Review failed" };
  assert.equal((await s.json("/chat/retry-review", retry, "POST")).ok, true);
  assert.deepEqual(s.commands("relay"), [["relay", "retry-review", RUN, "--failure", "1234"]]);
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

test("Needs you opens the waiting Sandboxed run's Chat outside Herdr, without starting anything", async () => {
  for (const enabled of [true, false]) {
    const s = setup({ enabled });
    s.A.relays = () => [];
    s.A.agents = () => [{ address: "t3", mux: "herdr-app", status: "idle", cwd: track, key: "claude" }];
    s.A.offOf = () => null;
    const files = s.store.get("forge.muster.").files;
    Object.assign(s.run, { state: "waiting", runState: "asking", actor: "human", pr: null });
    Object.assign(files.requests[0], { kind: "question", questions: [{ text: "What next?" }], choices: [["Stop the run"]] });
    Object.assign(files.runs[1], { kind: "sandboxed", runState: "asking", actor: "human" });
    const home = await s.json("/api/home", { repo });
    const row = home.lanes.find((lane) => lane.key === "needs").rows.find((row) => row.key.includes(":c1:"));
    assert.match(row.ask.requests[0].questions[0].html, /What next/);
    assert.deepEqual(s.commands("assistant"), []);
    const open = actsHere(row.acts, false).find((a) => a.label === "Open agent");
    const { params } = routeOf(open.href);
    assert.equal(params.tab, "chat");
    const data = await s.json("/api/track", params);
    if (enabled) assert.equal(data.chat.id, RUN);
    else assert.match(data.chat.off, /disabled in Settings/);
    assert.deepEqual(s.commands("assistant", "launch", "relay"), [["assistant", "info", "c1"]]);
    assert.deepEqual(s.opened, []);
    assert.deepEqual(s.focused, []);
    const inside = actsHere(row.acts, true).find((a) => a.label === "Open agent");
    assert.equal(inside.focus.key, row.key);
    await s.req("/focus", inside.focus, "POST");
    assert.deepEqual(s.focused, ["t3"]);
  }
});

test("a Sandboxed row without a local worktree opens its own read-only Chat page", async () => {
  const s = setup();
  s.core.repos[0].data.worktrees.pop();
  const home = await s.json("/api/home");
  const row = home.lanes.flatMap((lane) => lane.rows).find((row) => row.key.includes(":c1:"));
  assert.ok(row.href);
  assert.equal(actsHere(row.acts, false).find((a) => a.label === "Open agent").href, row.href);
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
const approve = (s, text, fields = {}) => {
  const [, access, repo, brief] = /^Start (Full access|Sandboxed) in (.+?):([\s\S]*)$/.exec(text);
  s.settings.proposal = { offer: "5-1", access, repo, brief: brief.trim().replaceAll("\r\n", "\n") };
  return start(s, text, { offer: "5-1", ...fields });
};
const homeLink = "/?repo=%2Fr%2Fforge";

test("Assistant starts a Full access brief in the usual worktree and shares Start work's duplicate check", async () => {
  const s = setup();
  const worktree = "/home/u/.forge/worktrees/forge/feat-add-a-search";
  const command = "Start Full access in O/Forge: Add a search\r\nKeep the page size.\r\nInclude empty results.";
  const r = await approve(s, command);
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
  assert.ok(s.commands("relay").every((args) => args[1] === "offer"));
});

test("chat and Start work cannot open agents concurrently", { timeout: 5000 }, async () => {
  const s = setup(), open = s.A.openAgent;
  const { promise: entered, resolve: entering } = Promise.withResolvers();
  const { promise: held, resolve: release } = Promise.withResolvers();
  s.A.openAgent = async (args) => { entering(); await held; return open(args); };
  const launch = approve(s, "Start Full access in o/forge: Add a search");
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
  const issue = await approve(s, "Start Sandboxed in o/forge: #7");
  assert.equal(issue.ok, true);
  assert.match(issue.said, /intake agent for #7/);
  assert.equal(issue.location, homeLink);
  assert.equal(s.opened.length, 1);
  assert.equal(s.opened[0].folder, repo);
  assert.match(s.opened[0].task, /#7 --mode ask --sandboxed --agent claude$/);
  const draft = await approve(s, "Start Sandboxed in o/forge: draft web-home");
  assert.equal(draft.ok, true);
  assert.match(draft.said, /run started on the branch feat\/web-home/i);
  assert.equal(draft.location, "/track?repo=%2Fr%2Fforge&path=%2Fw%2Fweb-home");
  assert.equal(s.opened.length, 1);
  assert.equal(s.commands("launch").length, 1);
  assert.ok(s.commands("launch")[0].includes("docs/decisions/2026-12-06-web-home.md"));
  assert.ok(s.commands("relay").every((args) => args[1] === "offer"));
});

test("Assistant opens a Full access draft's agent in the repo before a track exists", async () => {
  const s = setup();
  const r = await approve(s, "Start Full access in o/forge: draft web-home");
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
    [command, { image: "x" }, /file/i],
    ["Start Sandboxed in o/other: #7", {}, /connected repository/i],
    ["Start Sandboxed in o/forge: #0", {}, /issue number/],
    ["Start Sandboxed in o/forge: #9007199254740992", {}, /issue number/],
    ["Start Sandboxed in o/forge: #8", {}, /issue/i],
    ["Start Sandboxed in o/forge: draft missing", {}, /draft/i],
    ["Start Sandboxed in o/forge:  ", {}, /brief/i],
  ]) {
    const r = await approve(s, text, fields);
    assert.equal(r.ok, false, text);
    assert.match(r.said, reason, text);
  }
  s.core.repos.push({ ...s.core.repos[0], root: "/r/other" });
  assert.match((await approve(s, command)).said, /more than one|ambiguous/i);
  s.settings.enabled = false;
  assert.match((await approve(s, command)).said, /disabled/);
  s.settings.enabled = true;
  for (const text of ['"' + command + '"', "Example: " + command]) assert.equal((await start(s, text)).ok, true);
  assert.equal((await start(s, command, { repo, track, chat: RUN })).ok, true);
  assert.equal(s.commands("relay").filter((args) => args[1] === "send").length, 3);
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
    const r = await approve(s, command);
    assert.equal(r.ok, false);
    assert.equal(r.lost, true);
    assert.equal(r.location, homeLink);
    assert.match((await approve(s, command)).said, /started already/);
    assert.equal(attempts, 1);
  }

  const s = setup({ launch: () => killed });
  const r = await approve(s, "Start Sandboxed in o/forge: draft web-home");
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
  const receipt = await approve(s, "Start Sandboxed in o/forge: draft web-home");
  assert.equal(receipt.ok, false);
  assert.equal(receipt.lost, undefined);
  assert.equal(receipt.said, "first role did not take its brief");
  assert.equal(receipt.location, homeLink);
  assert.equal(s.commands("launch").length, 1);
  assert.ok(s.commands("relay").every((args) => args[1] === "offer"));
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
  const receipt = await approve(s, command);
  assert.equal(receipt.ok, false);
  assert.equal(receipt.lost, undefined);
  assert.equal(receipt.said, "branch check timed out");
  assert.deepEqual(s.commands("launch"), []);
  assert.equal((await approve(s, command)).ok, true);
  assert.equal(s.commands("launch").length, 1);
});

const STEP = (how, link) => ["relay", "offer", GENERAL, "--offer", "5-1", "--how", how, ...(link ? ["--link", link] : [])];
const AT = "/track?repo=%2Fr%2Fforge&path=" + encodeURIComponent("/home/u/.forge/worktrees/forge/feat-add-a-search"); // where the started track is: the card's link
const tap = (s, text = "Start Full access in o/forge: Add a search", offer = "5-1", fields = {}) => start(s, text, { offer, ...fields });

test("Start on a proposed start takes the offer before it opens the agent, then says started", async () => {
  const s = setup(), open = s.A.openAgent;
  let before;
  s.A.openAgent = async (args) => { before = s.commands("relay"); return open(args); };
  const r = await tap(s);
  assert.equal(r.ok, true);
  assert.equal(r.launch, true);
  assert.equal(r.location, "/track?repo=%2Fr%2Fforge&path=" + encodeURIComponent("/home/u/.forge/worktrees/forge/feat-add-a-search"));
  assert.deepEqual(before, [STEP("taken")]);
  assert.deepEqual(s.commands("relay"), [STEP("taken"), STEP("started", AT)]);
  assert.equal(s.opened.length, 1);
});

test("an offer that cannot be taken starts nothing", async () => {
  for (const [offer, why, again] of [[() => ({ code: 1, stdout: "that start is no longer open" }), /no longer open/, [STEP("taken")]], [() => new Error("spawn muster ENOENT"), /did not answer/, [STEP("taken"), STEP("refused")]]]) {
    const s = setup({ offer });
    const r = await tap(s);
    assert.equal(r.ok, false);
    assert.match(r.said, why);
    assert.equal(s.opened.length, 0);
    assert.deepEqual(s.commands("relay"), again);
  }
});

test("a refused start opens the offer again, and a lost one does not", async () => {
  const refused = setup();
  await refused.json("/start", { repo, title: "Add a search", way: "full-access" }, "POST");
  assert.equal((await tap(refused)).ok, false);
  assert.deepEqual(refused.commands("relay"), [STEP("taken"), STEP("refused")]);
  assert.equal(refused.opened.length, 1);
  const lost = setup();
  lost.A.openAgent = async () => { throw Object.assign(new Error("no answer"), { uncertain: true }); };
  assert.equal((await tap(lost)).lost, true);
  assert.deepEqual(lost.commands("relay"), [STEP("taken"), STEP("lost")]);
});

test("the outcome of a start is said again when the relay gave no answer", async () => {
  let calls = 0;
  const s = setup({ offer: () => (++calls === 2 ? new Error("timed out") : { code: 0 }) });
  assert.equal((await tap(s)).ok, true);
  assert.deepEqual(s.commands("relay"), [STEP("taken"), STEP("started", AT), STEP("started", AT)]); // a slow answer does not cost the card its link
  calls = 0;
  const old = setup({ offer: () => (++calls === 2 ? { code: 2, stderr: "unrecognized arguments: --link" } : { code: 0 }) }); // a muster that knows no --link still hears the end
  assert.equal((await tap(old)).ok, true);
  assert.deepEqual(old.commands("relay"), [STEP("taken"), STEP("started", AT), STEP("started")]);
  calls = 0;
  const refused = setup({ offer: () => (++calls === 2 ? new Error("timed out") : { code: 0 }) });
  await refused.json("/start", { repo, title: "Add a search", way: "full-access" }, "POST");
  assert.equal((await tap(refused)).ok, false);
  assert.deepEqual(refused.commands("relay"), [STEP("taken"), STEP("refused")]); // once: said again, it could open an offer that a second tap launches now
});

test("a message goes to the assistant while Start on a card opens the agent", { timeout: 5000 }, async () => {
  const s = setup(), open = s.A.openAgent;
  const { promise: entered, resolve: entering } = Promise.withResolvers();
  const { promise: held, resolve: release } = Promise.withResolvers();
  s.A.openAgent = async (args) => { entering(); await held; return open(args); };
  const launch = tap(s);
  await entered;
  try {
    assert.equal((await start(s, "Thanks")).ok, true);
    assert.equal((await s.json("/chat/stop", { chat: GENERAL }, "POST")).ok, true);
  } finally { release(); }
  assert.equal((await launch).ok, true);
  assert.equal(s.opened.length, 1);
});

test("two taps of one offer at once open one agent", async () => {
  const s = setup();
  const both = await Promise.all([tap(s), tap(s)]);
  assert.equal(both.filter((r) => r.ok).length, 1);
  assert.equal(s.opened.length, 1);
});

test("an offer that names no usable start leaves it open and starts nothing", async () => {
  const s = setup();
  assert.match((await tap(s, "Start Full access in o/other: Add a search")).said, /connected repository/);
  for (const [text, token] of [["Start Full access in o/forge: Add a search", "nope"], ["Start Full access in o/forge: Add a search", ""], ["yes, start it", "5-1"]]) {
    assert.equal((await tap(s, text, token)).ok, false);
  }
  assert.equal((await tap(s, "Start Full access in o/forge: Add a search", "5-1", { chat: RUN, repo, track })).ok, false);
  assert.deepEqual(s.commands("relay"), [["relay", "offer", RUN, "--offer", "5-1", "--how", "taken"]]);
  assert.equal(s.opened.length, 0);
});

test("Not now declines the offer", async () => {
  const s = setup();
  assert.equal((await s.json("/chat/decline", { chat: GENERAL, offer: "5-1" }, "POST")).ok, true);
  assert.deepEqual(s.commands("relay"), [STEP("declined")]);
  assert.equal((await s.req("/chat/decline", { chat: GENERAL, offer: "x" }, "POST")).status, 400);
  assert.deepEqual(s.commands("relay"), [STEP("declined")]);
});

const OFFER = JSON.stringify({ kind: "offer", n: 2, offer: "5-1", repo: "o/forge", access: null, brief: "Add a search" });
const drawn = async (s) => {
  const events = await s.req("/chat/events", { chat: GENERAL });
  const out = [], close = [];
  events.stream((line) => out.push(line), (fn) => close.push(fn));
  await new Promise((done) => setTimeout(done, 20));
  close.forEach((fn) => fn());
  return out.join("");
};

test("the general chat's card takes the repository's build-with line, else Full access", async () => {
  const sand = setup({ lines: [OFFER], devLoop: "build-with: sandboxed\n" });
  assert.match(await drawn(sand), /Start Sandboxed in o\/forge: Add a search/);
  const unknown = setup({ lines: [OFFER.replace("o/forge", "o/other")], devLoop: "build-with: sandboxed\n" });
  assert.match(await drawn(unknown), /Start Full access in o\/other: Add a search/);
  const unset = setup({ lines: [OFFER], devLoop: "routing: on\n" });
  assert.doesNotMatch(await drawn(unset), /could not be read/);
  const unread = await drawn(setup({ lines: [OFFER] })); // the dev-loop file cannot be read: the card says so, it never passes the guess off as the repository's choice
  assert.match(unread, /Start Full access in o\/forge/);
  assert.match(unread, /own choice could not be read/);
});

test("after a restart of Home the card waits for the repositories, and is not drawn without them", async () => {
  const late = setup({ lines: [OFFER], devLoop: "build-with: sandboxed\n", auto: true });
  const repos = late.core.repos;
  late.core.repos = [];
  late.core.loaded = false;
  late.core.refreshHome = async () => { late.core.repos = repos; late.core.loaded = true; };
  assert.match(await drawn(late), /Start Sandboxed in o\/forge/);
  const never = setup({ lines: [OFFER], auto: true });
  never.core.repos = [];
  never.core.loaded = false;
  assert.equal((await never.req("/chat/events", { chat: GENERAL })).status, 404);
  assert.equal(never.stream.made.length, 0);
});

test("worker permission answers go only to the selected chat", async () => {
  const s = setup();
  const answer = { repo, track, chat: RUN, request: "7-2", answer: "allow" };
  assert.equal((await s.json("/chat/answer", answer, "POST")).ok, true);
  assert.equal((await s.json("/chat/answer", { ...answer, chat: WORKER }, "POST")).ok, false);
  assert.equal((await s.json("/chat/answer", { ...answer, track: "", chat: GENERAL }, "POST")).ok, false);
  assert.equal((await s.json("/chat/answer", { ...answer, repo: "", track: "", chat: GENERAL }, "POST")).ok, true);
  assert.deepEqual(s.commands("relay"), [RUN, GENERAL].map((id) => ["relay", "answer", id, "--request", "7-2", "--allow"]));
});

test("a fresh Assistant page offers sent files in this chat only, never draft uploads or document contents", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "assistant-files-")), pictures = async () => ({ dir });
  t.after(() => rm(dir, { recursive: true, force: true }));
  const s = setup({ pictures });
  const add = async (name) => JSON.parse((await s.app({ method: "POST", path: "/chat/upload", query: new URLSearchParams({ chat: GENERAL, name }), form: new URLSearchParams(), headers: {}, body: Buffer.from("private text") })).body);
  const sent = await add("test.log"), draft = await add("draft.log");
  assert.ok(sent.ok && draft.ok);
  assert.ok((await s.json("/chat/send", { chat: GENERAL, text: "Take a look", image: sent.id }, "POST")).ok);
  const other = setup({ pictures });
  assert.deepEqual((await other.json("/api/assistant")).chat.files, [{ id: sent.id, name: "test.log", kind: "text" }]);
  assert.deepEqual((await other.json("/api/track", { repo, path: track, tab: "chat" })).chat.files, []);
});

test("typed commands are ordinary messages in either chat and cannot approve a start", async () => {
  const s = setup();
  for (const address of [{ chat: GENERAL }, { chat: RUN, repo, track }]) {
    for (const text of ["Start Full access in o/forge: Add a search", "Tell t_abcdef01: try again", "Retry review", "Please get someone started"]) {
      const result = await s.json("/chat/send", { ...address, text }, "POST");
      assert.equal(result.ok, true);
      assert.equal(result.launch, undefined);
      assert.deepEqual(s.commands("relay").at(-1), ["relay", "send", address.chat, "--text=" + text]);
    }
  }
  assert.equal(s.opened.length, 0);
});

test("a changed start cannot use the token of a different proposal", async () => {
  const s = setup({ offer: () => ({ code: 0, stdout: JSON.stringify({ offer: "5-1", repo: "o/forge", access: "Sandboxed", brief: "Other work" }) }) });
  assert.equal((await tap(s)).ok, false);
  assert.equal(s.opened.length, 0);
});

test("only selected, previously sent files go to a start with the same document preview", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "start-files-")), pictures = async () => ({ dir });
  t.after(() => rm(dir, { recursive: true, force: true }));
  const s = setup({ pictures });
  const upload = async (name, bytes) => JSON.parse((await s.app({ method: "POST", path: "/chat/upload", query: new URLSearchParams({ chat: GENERAL, name }), form: new URLSearchParams(), headers: {}, body: Buffer.from(bytes) })).body);
  const doc = await upload("details.log", "first\nsecond"), draft = await upload("draft.txt", "private");
  const png = await upload("shot.png", [137, 80, 78, 71, 13, 10, 26, 10]);
  const preview = (id) => s.json("/chat/preview", { chat: GENERAL, image: id }, "POST");
  for (const f of [doc, png]) assert.ok((await start(s, "Look", { image: f.id })).ok);
  assert.equal((await preview(draft.id)).block, undefined);
  const block = (await preview(doc.id)).block;
  assert.match(block, /details.log\nfirst\nsecond/);
  assert.equal((await tap(s, undefined, undefined, { image: draft.id })).ok, false);
  assert.equal((await approve(s, "Start Full access in o/forge: draft web-home", { image: doc.id })).ok, false);
  assert.equal(s.opened.length, 0);
  const result = await approve(s, "Start Full access in o/forge: #7", { image: doc.id });
  assert.ok(result.ok, result.said);
  assert.ok(s.opened[0].task.includes(block.trim()));
  assert.doesNotMatch(s.opened[0].task, /private|Picture:/);
  assert.ok((await approve(s, "Start Sandboxed in o/forge: Another", { image: png.id })).ok);
  assert.ok(s.opened[1].task.includes("Picture: " + join(dir, png.id)));
  await rm(join(dir, png.id));
  assert.match((await approve(s, "Start Sandboxed in o/forge: Missing", { image: png.id })).said, /missing/);
  assert.equal(s.opened.length, 2);
});

test("a run can approve a start in its own repo and a stale review button cannot retry another failure", async () => {
  const s = setup({ review: { state: "failed", failure: "1234" } });
  s.settings.offerChat = RUN;
  const fields = { repo, track, chat: RUN };
  assert.ok((await approve(s, "Start Full access in o/forge: Add a search", fields)).ok);
  assert.equal((await s.json("/chat/retry-review", { ...fields, failure: "1233" }, "POST")).ok, false);
});

test("issue approval sends only selected indexes and validated files to the relay", async () => {
  const s = setup(), f = { chat: GENERAL, request: "2-1", answer: "allow", change: "1" };
  const approve = (fields) => s.json("/chat/answer", fields, "POST");
  assert.equal((await approve({ ...f, "image1": "gone" })).ok, false);
  assert.equal((await approve({ ...f, change: "-1" })).ok, false);
  assert.equal((await approve(f)).ok, true);
  assert.deepEqual(s.commands("relay").at(-1).slice(-2), ["--changes", "[[1,[]]]"]);
});

test("only sent images can be shared with GitHub, in the matching chat and selected row", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "issue-share-")), s = setup({ pictures: async () => ({ dir }) });
  t.after(() => rm(dir, { recursive: true, force: true }));
  const upload = async (name, bytes) => JSON.parse((await s.app({ method: "POST", path: "/chat/upload", query: new URLSearchParams({ chat: GENERAL, name }), form: new URLSearchParams(), headers: {}, body: Buffer.from(bytes) })).body);
  const pic = await upload("shot.png", [137, 80, 78, 71, 13, 10, 26, 10]), note = await upload("private.log", "private");
  const approve = (image0, fields = {}) => s.json("/chat/answer", { chat: GENERAL, answer: "allow", change: "0", request: "2-2", image0, ...fields }, "POST");
  assert.equal((await approve(pic.id)).ok, false);
  for (const image of [pic.id, note.id]) assert.ok((await start(s, "Check", { image })).ok);
  assert.equal((await approve(note.id)).ok, false);
  assert.equal((await approve(pic.id, { chat: RUN, repo, track })).ok, false);
  assert.ok((await approve(pic.id)).ok);
  assert.deepEqual(JSON.parse(s.commands("relay").at(-1).at(-1)), [[0, [join(dir, pic.id)]]]);
});

test("related work opens only the matching Home track, never a model-supplied address", async () => {
  const render = (name, card, sandbox = true) => drawn(setup({ sandbox, lines: [JSON.stringify({
    kind: "request", n: 2, request: "1-1", tool: { kind: "issues" },
    changes: [{ action: "create", title: "Search", repo: name, related: [{ kind: "run", card, href: "https://elsewhere.test", title: "Current work" }] }],
  })] }));
  for (const sandbox of [true, false]) {
    const page = await render("o/forge", "c1", sandbox);
    assert.match(page, /\/track\?repo=%2Fr%2Fforge&amp;path=%2Fw%2Ffeat-x/);
    assert.doesNotMatch(page, /elsewhere\.test/);
  }
  for (const [name, card] of [["o/forge", "unknown"], ["o/wrong", "c1"]]) {
    assert.doesNotMatch(await render(name, card), /\/track\?|elsewhere\.test/);
  }
});

test('Assistant approval uses repo defaults and reopens an unavailable offer for retry', async () => {
  const good = setup({ devLoop: 'start-harness: claude\nstart-place: forge\n' });
  assert.equal((await tap(good)).ok, true);
  assert.equal(good.opened[0].how, 'forge');
  assert.equal(good.opened[0].argv[0], 'claude');
  const unavailable = setup({ devLoop: 'start-harness: codex\nstart-place: forge\n' });
  assert.equal((await tap(unavailable)).ok, false);
  assert.equal(unavailable.opened.length, 0);
  assert.deepEqual(unavailable.commands('relay'), [STEP('taken'), STEP('refused')]);
  unavailable.A.kindsOf = async () => [{ key: 'claude', name: 'Claude Code', run: ['claude'], installed: true }, { key: 'codex', name: 'Codex', run: ['codex'], installed: true }];
  unavailable.store.set('forge.agents', { '': [{ key: 'claude', name: 'Claude Code', run: ['claude'], installed: true }, { key: 'codex', name: 'Codex', run: ['codex'], installed: true }] });
  assert.equal((await tap(unavailable)).ok, true);
  assert.equal(unavailable.opened[0].argv[0], 'codex');
});
