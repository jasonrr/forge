// Draws web Home's pages from a seeded server in headless Chrome at a phone width, a desktop width and a phone held sideways, and fails on the layout faults no other test sees.
// node home/layout-check.mjs [--part layout|interactions] [--require] [--shots <dir>]. Exit 0: every rule holds (or no Chrome, unless --require). Exit 1: one line for each broken rule.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { parseArgs } from "node:util";
import zlib from "node:zlib";
import { delimiter, join } from "node:path";
import { createApp, serve } from "./server.js";
import { fakeCore, fakeStream, seed } from "./fake.js";
import { emptyData } from "./load.js";
import { MOCK_LIST, withArt } from "./model.js";

let part, require, shots;
try {
  ({ values: { part, require, shots } } = parseArgs({ options: { part: { type: "string" }, require: { type: "boolean" }, shots: { type: "string" } } }));
  if (part !== undefined && !["layout", "interactions"].includes(part)) throw new Error("Unknown part");
} catch {
  console.error("Usage: node home/layout-check.mjs [--part layout|interactions] [--require] [--shots <dir>]");
  process.exit(2);
}

const SIZES = [{ w: 390, h: 844 }, { w: 360, h: 800, only: "terminal" }, { w: 1280, h: 844 }, { w: 844, h: 390 }, { w: 1280, h: 500 }, { w: 390, h: 500, only: "chat" }]; // a phone, a desktop, a phone held sideways, a low desktop window, a phone with its keyboard up (only: the pages whose name ends so)

const findChrome = () => {
  const named = [process.env.CHROME, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
  for (const n of ["google-chrome", "chromium", "chromium-browser"]) for (const d of (process.env.PATH ?? "").split(delimiter)) named.push(join(d, n));
  return named.find((p) => p && existsSync(p));
};

// The seed: Home with a Needs-you request, the Full access track /w/feat-x (pull request, tasks, agent, relay chat), and twelve backlog issues.
// A second repository has one issue and no track; one merged change is Done this week. Two more, harbor and quarry, have six tracks each, so that a phone's list is much longer than its screen.
// The editors need a run that no longer owns the tree: their walk sets the run to "reviewed" and back.
const RELAY = { id: "ab12cd34", cwd: "/w/feat-x", state: "idle", why: null, kind: "claude", at: 5 };
const upd = (n, update) => JSON.stringify({ n, at: 1, kind: "update", update });
const command = "tail -15 /tmp/" + "long-directory/".repeat(24) + "run.log";
const tool = (n, id, sessionUpdate = "tool_call", status = "completed") => upd(n, { sessionUpdate, toolCallId: id, title: id === "a" ? "A long helper name ".repeat(10) + "› " + command : command, kind: "execute", status });
const chatOf = (png) => [
  JSON.stringify({ n: 1, at: 1, kind: "said", q: 1, text: "Please make the phone layout use one side margin everywhere.", queued: false, images: [png] }),
  upd(2, { sessionUpdate: "agent_message_chunk", content: { type: "text", text: "I read the stylesheet first.\n\n- the bar uses 12 px\n- the chat uses 4 px\n\n" + "```js\nconst margin = 16;\n```\nThe picture is " + png + "\n" } }),
  tool(3, "a"),
  upd(4, { sessionUpdate: "agent_thought_chunk", content: { type: "text", text: "Checking the margins" } }),
  tool(5, "c", "tool_call", "in_progress"),
];
// Two mockups of the track: a page whose script must not run (it would post "ran" to Home's page), and markdown with a fenced line that must not widen the pane.
const MOCKS = { "x-mockup/page.html": '<!doctype html><style>body{margin:0;padding:16px;font:16px sans-serif;color:#124}</style><h1>MOCKUP-SEED</h1><script>parent.postMessage("ran", "*")</script>', "x-mockup/note.md": "# A note\n\n- one\n- two\n\n```sh\n" + "run --a-long-flag ".repeat(14) + "\n```\n" };
const FILES = {
  "/r/forge/.git/worktrees/feat-x/gitdir": "/w/feat-x/.git",
  "/r/forge/.git/worktrees/bare/gitdir": "/w/bare/.git",
  ...Object.fromEntries(Object.entries(MOCKS).map(([id, text]) => ["/w/feat-x/docs/decisions/" + id, text])), "/w/feat-x/docs/decisions/x.md": "# The design\n\nOne margin on a phone.\n\n- one\n- two\n", "/w/feat-x/docs/plans/x.md": "# Plan\n\n## Task 1\n**First**\n\n## Task 2\n**Second**\n\n## Task 3\n**Third**\n" };
const LONG = "A backlog title that runs on and on so that it has to wrap on a phone and still keep its margin, and then goes past one hundred and twenty characters";
const issue = (number, title, labels) => ({ number, title, url: "https://github.com/o/forge/issues/" + number, createdAt: "2026-12-01T00:00:00Z", labels: labels.map((name) => ({ name })), author: null, body: number === 1 ? "First line\nSecond line" : "" });

const CLOSE = [775, 389, 87, 211].map((number, i) => ({ repo: "o/forge", action: "close", number, titleBefore: i % 2 ? "[p3] Stop a run" : "[p2] " + LONG + (i ? "" : " " + "averylongunbrokenword".repeat(8)) }));
const CARDS = [
  { kind: "request", request: "2-1", tool: { kind: "issues" }, changes: CLOSE },
  { kind: "request", request: "2-2", tool: { kind: "issues" }, changes: CLOSE }, { kind: "request-ended", request: "2-2", how: "allowed" },
  { kind: "request", request: "2-3", tool: { kind: "issues" }, changes: CLOSE }, { kind: "request-ended", request: "2-3", how: "denied" },
  { kind: "issue-results", results: [{ repo: "o/forge", number: 775, action: "close", ok: true, text: "Applied" }, { repo: "o/forge", number: 87, action: "close", ok: false, text: "The issue changed after the preview, so nothing was written. Review it again." }] },
  { kind: "request", request: "2-4", tool: { kind: "worker_message", title: "Keep the page size." }, repo: "o/forge", card: "c7" },
  { kind: "request", request: "2-5", tool: { kind: "worker_message", title: "Run the tests." }, repo: "o/forge", card: "c7" }, { kind: "request-ended", request: "2-5", how: "allowed" },
  { kind: "request", request: "2-6", tool: { title: "Which repository?" }, options: [{ name: LONG, kind: "allow_once" }, { name: "o/other", kind: "allow_once" }] },
  { kind: "request", request: "2-7", tool: { title: "Which branch?" }, options: [{ name: "main", kind: "allow_once" }, { name: "next", kind: "allow_once" }] }, { kind: "request-ended", request: "2-7", how: "allowed" },
  { kind: "request", request: "2-8", tool: { kind: "worker_message", title: "Stop here." }, repo: "o/forge", card: "c7" }, { kind: "request-ended", request: "2-8", how: "denied" },
  { kind: "request", request: "2-9", tool: { kind: "execute", title: "git status" } },
  { kind: "request", request: "2-10", tool: { kind: "delete", title: "rm notes.md" } },
  { kind: "offer", offer: "2-11", repo: "o/forge", access: null, brief: "Add a filter" }, { kind: "offer-ended", offer: "2-11", how: "declined" },
].map((line, i) => JSON.stringify({ n: 5 + i, at: 1, ...line }));

function build(png, dir) {
  const st = fakeStream(chatOf(png)), slow = { open: null }, hooks = {}, down = new Set(); // down: the places that are off (terminal, forge); slow.open: ends the engine command that a tap walk holds; hooks.onChange: what a watched file's change does; hooks.hold: a promise that GET /events waits for
  const assistant = { enabled: true, state: {}, review: null, streams: [], sent: [], ended: null, cards: [] }; // ended: the line that ends the proposed start; cards: more lines, one for each kind and state of a card
  const lines = (id) => {
    const title = id === "assistant-general" ? "General test results" : "Run test results";
    const issues = JSON.stringify({ n: 4, at: 1, kind: "request", request: "1-2", tool: { kind: "issues" }, changes: [
      { repo: "o/forge", action: "create", title: "Search does not open", related: [{ kind: "issue", title: "Search bug", state: "OPEN", number: 9 }] },
      { repo: "o/forge", action: "edit", number: 7, add_labels: ["bug"] }] });
    const offer = JSON.stringify({ n: 2, at: 1, kind: "offer", offer: "1-1", repo: "o/forge", access: null, brief: "Add a search to the list\nKeep the page size.\nSee " + "averylongunbrokenword".repeat(8) + "\nInclude empty results." });
    return [upd(1, { sessionUpdate: "agent_message_chunk", content: { type: "text", text: "**" + title + "**\n\n- Passed: setup retained its provider.\n- Skipped: signed-in browser." } }), ...(id === "assistant-general" ? [offer, ...(assistant.ended ? [assistant.ended] : []), issues, ...assistant.cards] : [])];
  };
  const assistantCommand = (args) => {
    const [area, op, target, message] = args;
    if (area === "assistant") {
      const id = "assistant-" + target;
      const reply = assistant.enabled ? { ok: true, id, scope: target, model: "openai/test", seq: 1, state: assistant.state[id] ?? "idle",
        ...(target !== "general" && assistant.review ? { review: assistant.review } : {}) } : { ok: false, why: "The Forge assistant is disabled in Settings." };
      if (reply.ok && op === "open") assistant.state[id] = "idle";
      return { code: reply.ok ? 0 : 1, stdout: JSON.stringify(reply) };
    }
    if (area === "relay" && target?.startsWith("assistant-")) {
      if (op === "answer") assistant.selection = args.at(-1);
      if (op === "send" || op === "retry-review") {
        assistant.sent.push([target, op === "retry-review" ? op : message]);
        if (op === "retry-review") assistant.review = { state: "waiting" };
      }
      return { code: 0, stdout: "" };
    }
    return null;
  };
  let emit;
  const stream = (...args) => {
    const id = args[1][2];
    if (id?.startsWith("assistant-")) {
      const gone = assistant.state[id] === "gone";
      const source = fakeStream(gone ? [] : lines(id), { end: gone }).make(...args);
      assistant.streams.push(source);
      return source;
    }
    const source = st.make(...args);
    return { ...source, onLine(fn) { emit = fn; source.onLine(fn); } };
  };
  const f = fakeCore({ checkCode: async () => "ok", openAgent: (o) => new Promise((r) => { slow.open = () => r({ folder: o.folder }); }), relays: () => [RELAY], stream, up: (how) => !down.has(how), agents: () => [{ mux: "herdr-app", address: "t3", status: "idle", key: "claude", cwd: "/w/feat-x" }],
    readText: async (p) => { if (p in FILES) return FILES[p]; throw new Error("no file " + p); } },
  (cmd, args) => cmd === "sh" && args[1] === MOCK_LIST ? { code: 0, stdout: args[3] === "/w/feat-x" ? Object.keys(MOCKS).join("\n") : "" } : cmd === "git" ? args.includes("--show-current") ? {} : { code: 0, stdout: "a1b2c3d\t2 hours ago\tAdd the margin\n" } : cmd === "muster" ? (assistantCommand(args) ?? (args[2] === "rq1" ? new Promise((r) => { slow.open = () => r({ code: 0, stdout: "ok" }); }) : { code: 0, stdout: "ok" })) : args[0] === "pr" ? { code: 0, stdout: '{"body":"- [ ] T1"}' } : args[0] === "issue" && args[1] === "view" ? { code: 0, stdout: '{"number":7,"title":"Seven","url":"https://github.com/o/forge/issues/7","state":"OPEN"}' } : {});
  const exec = f.A.exec;
  f.A.exec = async (cmd, args, opts) => {
    if (cmd === "git" && args.includes("--show-toplevel")) return { code: 0, stdout: opts.cwd + "\n/r/forge/.git\n/r/forge/.git/worktrees/" + opts.cwd.split("/").at(-1) + "\n" };
    if (cmd === "git" && args.includes("--porcelain")) return { code: 0, stdout: "worktree /r/forge\nbranch refs/heads/main\n\nworktree /w/feat-x\nbranch refs/heads/feat/x\n\nworktree /w/bare\nbranch refs/heads/feat/bare\n" };
    if (cmd === "hc") return { code: 0, stdout: JSON.stringify({ name: args[1], state: "live" }) };
    return exec(cmd, args, opts);
  };
  seed(f, { release: true }); // rel1: Home's Release now link, and the release page
  const d = f.core.repos[0].data, files = f.store.get("forge.muster.").files;
  d.drafts.push({ slug: "lamp", design: "docs/decisions/lamp.md", plan: "docs/plans/lamp.md" });
  d.docs["/w/feat-x"] = { design: "docs/decisions/x.md", plan: "docs/plans/x.md", designText: "Closes #1022\nIssues: #1020, #1021, #1022, #1023 and #1024", mockups: Object.keys(MOCKS) };
  d.prs = [{ id: "P12", number: 12, title: "Feature x", body: "- [ ] T1\n- [ ] T2\n- [ ] T3\ncloses #7", url: "https://github.com/o/forge/pull/12", isDraft: true, state: "OPEN", headRefName: "feat/x" }];
  files.runs.push({ card: "c5", backend: "files", state: "waiting", title: "Released", repo: "o/forge", clone: "/r/forge", branch: "feat/live", base: "main" });
  files.requests.find((r) => r.id === "rel1").run_card = "c5"; // a run of its own: its row links to the release page, and c1's row has Merge
  files.requests.find((r) => r.id === "rel1").release.changes = [{ number: 8, title: "The first change", sha: "a".repeat(40) }, { number: 9, title: "The second change", sha: "b".repeat(40) }]; // the row is the release's: no branch, no pull request (#915)
  f.core.homeIssues = () => {}; // gh is a fake that fails: with its read Home could not tell what needs the person, and would say so
  files.runs.find((r) => r.card === "c2").deliveries = [{ phase: "failed", reason: "Its session ended before the answer arrived" }];
  files.runs.push({ card: "c6", backend: "files", kind: "full-access", state: "working", runState: "asking", actor: "human", reply: true, title: "Two questions", why: "Asks two things", repo: "o/forge", clone: "/r/forge", branch: "feat/two", base: "main", ask: { id: "a1", questions: [{ text: "Which one?", options: ["The first", "The second"] }, { text: "Why?", options: [] }] } });
  files.runs.push({ card: "c7", backend: "files", kind: "sandboxed", lockedIn: true, state: "working", runState: "working", actor: "engine", step: "coder", title: "A Sandboxed run with no button", why: "Writing the guard", repo: "o/forge", clone: "/r/forge", branch: "feat/guard", base: "main", tasks: { done: 1, total: 4 } });
  const run = { card: "c9", backend: "files", kind: "full-access", state: "working", phase: "build", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", pr: "https://github.com/o/forge/pull/12", tasks: { done: 0, total: 3 } };
  files.runs.push(run);
  const steps = "Merge triggers: nothing. Verified: .github/workflows/bot-service-deploy.yml runs on pull requests (tests) and on a `canary` tag push or manual dispatch (canary / promote-canary), not on a merge to main. Steps: 1) Deploy bot-service as usual: push the `canary` tag (or run bot-service-deploy.yml with canary), then promote-canary. No new setting, secret, migration or dependency in the diff (verified). Who: Jason (or whoever runs bot-service deploys). Verify live: `gcloud run revisions list --service bot-service-api --region us-west1` shows a new revision serving traffic after the merge; Sentry project bot_service shows no new events from load_access_token. Rollback: promote the previous revision in Cloud Run, or revert the PR and redeploy. ";
  files.problems = [...(files.problems ?? []), { backend: "files", card: "t_live:activation", kind: "needs_input", text: "Merged. Not confirmed live. Follow the steps below.\nhttps://github.com/Radical-Candor-LLC/radicalcandorai/pull/736\n" + steps.repeat(2).slice(0, 1400), title: "Make it live · DBAPIError... (PR #736)", at: 0, run: "t_live" },
    // a fenced command with one long line, in the unlabelled lead: it must not widen a narrow card
    { backend: "files", card: "t_fence:activation", kind: "needs_input", text: "Merged. Run this:\n```sh\ngcloud run services update-traffic bot-service-api --region=us-west1 --to-revisions=bot-service-api-00042-abcdefghijklmnopqrstuvwxyz=100,--project=example-production\n```\nSteps: restart", title: "Make it live · fenced command (PR #737)", at: 0, run: "t_fence" }];
  run.activity = { step: 300, end: Math.floor(Date.now() / 1000), tools: Array.from({ length: 24 }, (_, i) => (i > 3 ? i % 7 : 0)), failed: Array.from({ length: 24 }, (_, i) => +(i === 9)), waiting: Array.from({ length: 24 }, (_, i) => (i > 20 ? 300 : 0)), commits: Array.from({ length: 24 }, (_, i) => +(i === 9 || i === 15)) };
  f.core.repos.push({ root: "/r/second-repository", on: null, error: null, data: { ...emptyData(), nwo: "o/second", repoUrl: "https://github.com/o/second", worktrees: [{ path: "/r/second-repository", branch: "main", main: true }] } });
  f.store.set(f.core.issuesKey(null, "/r/second-repository"), { at: Date.now(), data: [issue(3, "An issue of the second repository", [])] });
  const tall = "Asks one thing" + "\nThe last answer had no effect, so the run waits.".repeat(60); // an open part of more than a phone's screen
  for (const name of ["harbor", "quarry"]) {
    f.core.repos.push({ root: "/r/" + name, on: null, error: null, data: { ...emptyData(), nwo: "o/" + name, repoUrl: "https://github.com/o/" + name, worktrees: [{ path: "/r/" + name, branch: "main", main: true }] } });
    f.store.set(f.core.issuesKey(null, "/r/" + name), { at: Date.now(), data: [] });
    for (let i = 1; i <= 6; i++) files.runs.push({ card: name + i, backend: "files", kind: "full-access", state: "working", runState: "asking", actor: "human", reply: true, title: "Track " + i + " of " + name, why: i % 3 === 0 ? tall : "Asks one thing", repo: "o/" + name, clone: "/r/" + name, branch: "feat/" + name + i, base: "main" });
  }
  d.worktrees.push({ path: "/w/bare", branch: "feat/bare", main: false }); d.docs["/w/bare"] = { design: null, plan: null, designText: null };
  d.worktrees.push({ path: "/w/done", branch: "feat/done", main: false }); d.docs["/w/done"] = { design: null, plan: null, designText: null };
  d.prs.push({ id: "P13", number: 13, title: "A change that is merged", body: "", url: "https://github.com/o/forge/pull/13", isDraft: false, state: "MERGED", mergedAt: new Date().toISOString(), headRefName: "feat/done" });
  d.worktrees.push({ path: "/w/done-2", branch: "feat/done-2", main: false }); d.docs["/w/done-2"] = { design: null, plan: null, designText: null };
  d.prs.push({ id: "P14", number: 14, title: "A second change that is merged, with a title that is long enough to wrap in the list of worktrees on a phone and in the dialog", body: "", url: "https://github.com/o/forge/pull/14", isDraft: false, state: "MERGED", mergedAt: new Date().toISOString(), headRefName: "feat/done-2" });
  const labels = [["bug"], ["ui", "design"], ["bug", "ui", "paused"]];
  f.store.set(f.core.issuesKey(null, "/r/forge"), { at: Date.now(), data: Array.from({ length: 12 }, (_, i) => issue(i + 1, i === 3 || i === 8 ? LONG : "Issue number " + (i + 1), labels[i % 3])) });
  const check = { refused: null, from: "2c6b177", to: "6fbf37b", now: null, update: true, will: ["Forge checkout", "Claude Code plugin", "Codex plugin", "muster"], hand: ["pi: the checkout at /Users/someone/" + "long-directory/".repeat(8) + "forge has local changes; run git status there"], same: ["omp plugin"] };
  const update = { state: () => ({ boot: "b1", off: null, run: null }), check: async () => check, running: () => false, start() {} };
  const app = createApp({ changedCode: () => false, readTerminal: () => "herdr-app http://127.0.0.1:1", core: f.core, A: f.A, auto: false, script: "/x/dev-loop.sh", update, links: [{ name: "mini", url: "https://mini.example" }], readHome: async () => hooks.machine ?? { loaded: true, countKnown: true, repos: [], lanes: [] }, watch: ({ onChange }) => { hooks.onChange = onChange; return { sync() {}, stop() {} }; }, every: () => 0, never() {}, pictures: async () => ({ dir }) });
  // Keep writes in memory. The server contract has its own tests with fake external commands.
  const settings = { first: false, saved: null, push: null, pushed: [], icon: undefined };
  function settingsResponse(req) {
    const info = { path: "/r/harbor", slug: "o/harbor", base: "main" };
    const repo = { version: "one", configured: true, base: "main", values: { tracking: "on", routing: "on", mode: "ask", lenses: "- Rules: Check the rules." } };
    const icon = settings.icon, chosen = icon && { ...repo, values: { ...repo.values, icon } };
    if (req.path === "/api/settings/models") return { models: req.query.get("kind") === "codex" ? ["gpt-one", "gpt-two"] : ["provider/model"] };
    if (req.path === "/api/settings/repo") return withArt(chosen || repo, [icon]);
    if (req.path === "/api/settings") return withArt({
      exists: !settings.first, available: true, home: "/r", machine: "Mac", user: { login: "alice" }, version: "first",
      repos: settings.first ? [] : [{ path: "/r/forge", slug: "o/forge", base: "main" }], folders: [info.path],
      values: { agent_kind: "codex", multiplexer: "herdr", branch_prefix: "feature/" },
      service: { port: 8801, links: [], allow: [], enabled: true, multiplexer: "relay" }, push: settings.push,
      icons: { "/r/forge": icon ?? "hammer" },
    }, [icon]);
    const data = JSON.parse(req.form.get("data"));
    if (data.action === "inspect") return { ok: true, ...info, repo: { version: "new", configured: false, values: {} } };
    if (data.action === "add" && data.approver_login === "pat") return { ok: false, error: "Check the approver." };
    const stale = settings.saved?.action !== data.action && data.action !== "general";
    settings.saved = data;
    if (!stale && data.values?.icon !== undefined) settings.icon = data.values.icon || undefined;
    return stale ? { ok: false, stale: true, error: "Settings changed." } : { ok: true, path: data.path };
  }
  return { assistant, settings, emit: line => emit(line), app: async (req) => {
    if (req.path.startsWith("/push/")) { settings.pushed.push(req.path.slice(6) + " " + req.form.get("endpoint")); return { status: 200, headers: { "content-type": "application/json" }, body: JSON.stringify({ ok: true, sent: "accepted" }) }; }
    if (req.path.startsWith("/api/settings") || (req.path === "/settings" && req.method === "POST")) return { status: 200, headers: { "content-type": "application/json" }, body: JSON.stringify(settingsResponse(req)) };
    if (req.path === "/events") await hooks.hold; return app(req); }, run, slow, hooks, files, A: f.A, down, repos: f.core.repos, issues: (data) => { const k = f.core.issuesKey(null, "/r/forge"), was = f.store.get(k); f.store.set(k, { at: Date.now(), data: typeof data === "function" ? data(was.data) : data }); return was.data; } }; // GET /events opens, and nothing changes while a page is drawn
}

// A flat-colour PNG of 2400 x 1600 px: wide enough to overflow a phone if the picture's box does not hold it.
function flatPng(w = 2400, h = 1600) {
  const crc = (b) => zlib.crc32(b), chunk = (type, data) => { const t = Buffer.from(type), n = Buffer.alloc(4), c = Buffer.alloc(4); n.writeUInt32BE(data.length); c.writeUInt32BE(crc(Buffer.concat([t, data]))); return Buffer.concat([n, t, data, c]); };
  const head = Buffer.alloc(13); head.writeUInt32BE(w, 0); head.writeUInt32BE(h, 4); head.set([8, 2, 0, 0, 0], 8); // 8 bits, RGB
  const row = Buffer.alloc(1 + w * 3, 0x4a); row[0] = 0; // filter none, then one colour
  return Buffer.concat([Buffer.from("\x89PNG\r\n\x1a\n", "latin1"), chunk("IHDR", head), chunk("IDAT", zlib.deflateSync(Buffer.concat(Array(h).fill(row)))), chunk("IEND", Buffer.alloc(0))]);
}

// Runs in the page. Returns the broken rules as "<rule>: <element>".
function inPage(width, label) {
  const out = [], de = document.documentElement, cw = de.clientWidth;
  const name = (e) => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).join(".") : "");
  const box = (e) => e.getBoundingClientRect();
  const visible = (e) => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && box(e).width > 0 && box(e).height > 0;
  const clipped = (e) => { for (let a = e.parentElement; a && a !== document.body && a !== de; a = a.parentElement) { const s = getComputedStyle(a); if (/auto|scroll|hidden/.test(s.overflowX) && a.scrollWidth > a.clientWidth) return true; } return false; };
  const all = [...document.body.querySelectorAll("*")].filter((e) => !/^(SCRIPT|STYLE|IFRAME)$/.test(e.tagName) && visible(e) && !clipped(e));
  if (de.scrollWidth > cw) out.push("a: page scrolls sideways (" + de.scrollWidth + " > " + cw + "): html");
  for (const e of all) if (getComputedStyle(e).position !== "fixed" && box(e).right > cw + 0.5) out.push("b: reaches past the right edge (" + Math.round(box(e).right) + "): " + name(e));
  if (width < 600) for (const e of all) {
    const t = [...e.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim());
    if (!t.length) continue;
    const r = document.createRange(); let l = Infinity, rt = -Infinity;
    for (const n of t) { r.selectNodeContents(n); for (const q of r.getClientRects()) { l = Math.min(l, q.left); rt = Math.max(rt, q.right); } }
    const style = getComputedStyle(e);
    if (style.textOverflow === "ellipsis" && style.overflowX === "hidden") rt = Math.min(rt, box(e).right);
    const inset = e.closest(".track .thd") ? 11.5 : 15.5;
    if (l < inset || rt > cw - inset) out.push("c: text " + Math.round(l) + " px from the left and " + Math.round(cw - rt) + " px from the right: " + name(e));
  }
  if (width < 600) for (const sel of [".chat .asst p", ".chat .tools"]) { // the chat's own text has the same 16 px as every page: rule c alone lets 24 pass
    const n = document.querySelector(sel);
    if (!n || !visible(n)) continue;
    const l = box(n).left;
    if (Math.abs(l - 16) > 0.5) out.push("c: chat text starts " + Math.round(l * 10) / 10 + " px from the left, not 16: " + name(n));
  }
  for (const part of document.querySelectorAll(".hopen")) { // the open part of a row reaches the foot of its row (on the Floor, of its own panel), and nothing in it is empty space
    const kids = [...part.children].filter(visible), gap = box(part.closest("[data-row]")).bottom - Math.max(box(part).top, ...kids.map((k) => box(k).bottom));
    if (!kids.length || gap > 30) out.push("d: empty gap of " + Math.round(gap) + " px in the open row: " + name(part));
  }
  for (const dl of document.querySelectorAll(".hopen dl.hand")) { // a handoff label is above its value in a narrow list, beside it in a wide one
    const dt = dl.querySelector("dt"), dd = dt.nextElementSibling;
    if (box(dl.closest(".hlist")).width <= 560) { if (box(dd).top < box(dt).bottom - 1) out.push("d: a handoff label not above its value: " + name(dl)); }
    else if (box(dd).left < box(dt).right || box(dd).left - box(dl).left >= 200) out.push("d: a handoff label not beside its value: " + name(dl));
  }
  if (width < 600) for (const d of document.querySelectorAll(".dlg")) {
    const b = box(d);
    if (visible(d) && (b.left !== 0 || b.right !== cw || b.top !== 0)) out.push("e: dialog is not the whole screen (" + [b.left, b.top, b.right].map(Math.round) + "): " + name(d));
  }
  for (const e of document.body.querySelectorAll("*")) if (getComputedStyle(e).position === "fixed" && visible(e) && (box(e).left < 0 || box(e).right > cw || (width < 600 && !(box(e).left === 0 && box(e).right === cw) && (box(e).left < 15.5 || box(e).right > cw - 15.5)))) out.push("f: fixed element outside the screen or nearer than 16 px to its edge (" + Math.round(box(e).left) + " to " + Math.round(box(e).right) + " of " + cw + "): " + name(e));
  const list = document.querySelector(".hlist"), dialog = document.querySelector(".dlg");
  if (list && !dialog) { // a list view: it scrolls inside the window, and at its end the floating bars of a phone cover nothing of it
    if (de.scrollHeight > innerHeight + 0.5) out.push("i: the page scrolls, not the list (" + de.scrollHeight + " > " + innerHeight + "): html");
    list.scrollTop = 1e6;
    const last = Math.max(...[...list.children].filter(visible).map((e) => box(e).bottom)), bar = document.querySelector("#hbar"), top = visible(bar) ? box(bar).top : innerHeight;
    if (last > top + 0.5) out.push("i: the list's end (" + Math.round(last) + ") is under the bars (" + Math.round(top) + "): .hlist");
    if (visible(bar) !== width < 640) out.push("i: the phone's bars are " + (visible(bar) ? "" : "not ") + "drawn: #hbar");
    const rows = [...document.querySelectorAll(".hrow:not(.hon):not(:has(.hdl))")].map((r) => Math.round(box(r).height)); // an answer that did not arrive has a line of its own
    if (width < 640 && new Set(rows).size > 1) out.push("o: the rows of a phone are not of one height (" + rows.join(", ") + "): .hrow");
    const more = width < 640 ? visible(document.querySelector("[data-picker=controls]")) : [...document.querySelectorAll(".halso a")].some(visible);
    if (!more) out.push("i: the links to the other machines are not drawn: .halso");
    for (const t of document.querySelectorAll(".toasts")) t.remove(); // measured above
    if (width < 600) for (const e of document.querySelectorAll(".hm :is(a[href],button,input)")) if (e.type !== "hidden" && visible(e)) { // m: 44 px high to a finger, with what its ::after adds
      e.scrollIntoView({ block: "center", inline: "center" });
      if (e.closest("dd, p")) continue; // a link inside a sentence
      const b = box(e), x = (Math.max(b.left, 0) + Math.min(b.right, cw)) / 2, y = (b.top + b.bottom) / 2, mine = (dy) => { const hit = document.elementFromPoint(x, y + dy); return !!hit && (hit === e || e.contains(hit)); };
      let up = 0, down = 0; while (up < 44 && mine(-up - 1)) up++; while (down < 44 && mine(down + 1)) down++;
      if (!mine(0)) out.push("m: something is drawn over " + name(e) + " '" + e.textContent.trim().slice(0, 20) + "'");
      else if (up + down + 1 < 43) out.push("m: a target of " + (up + down + 1) + " px, under 44: " + name(e) + " '" + e.textContent.trim().slice(0, 20) + "'");
    }
    for (const row of document.querySelectorAll(".hrow, .hrow2, .ftok, .fhd")) { // u: each control of a row can be seen, and a tap on its middle hits it and nothing that lies over it. A token shows its own while it is the selected one
      const other = !row.classList.contains("cur"); if (other) row.classList.add("cur");
      for (const e of row.querySelectorAll("a[href], button")) if (e.checkVisibility() && !e.disabled && !e.closest(".hopen :is(p, dd, li)")) {
        e.scrollIntoView({ block: "center", inline: "center" }); // to the middle: at the list's right edge an overlay scroll bar lies over it for a moment
        const b = box(e), hit = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2);
        if (e.matches(".hrow .hact .hb,.his .hb")) {
          const style = getComputedStyle(e), face = b.height - parseFloat(style.borderTopWidth) - parseFloat(style.borderBottomWidth);
          if (b.height < 44 || face !== 30 || style.boxShadow !== "none") out.push("row button size: " + e.textContent + " " + b.height + "/" + face);
        }
        if (e.matches(".hrow .hmore,.hdn .hmore") && (b.height < 44 || b.width < 44)) out.push("small disclosure: " + e.textContent);
        if (!visible(e) || !(hit === e || e.contains(hit))) out.push("u: a tap on " + name(e) + " '" + (e.textContent.trim() || e.ariaLabel) + "' of " + (row.dataset.row ?? "a repository") + " hits " + (hit ? name(hit) : "nothing"));
      }
      if (other) row.classList.remove("cur");
    }
    if (document.querySelector(".floor") || label === "home") for (const h of document.querySelectorAll(".fhd:has(h2 .i), .hgh:has(> .i)")) { // v: each repository has its Start work at its name, or the reason why it is off
      const s = h.querySelector("[aria-label^='Start work in ']"); if (!s || !visible(s) || !(s.href || (s.disabled && s.title))) out.push("v: no Start work at " + h.querySelector("h2").textContent);
    }
    list.scrollTop = 0;
  }
  if (label.startsWith("track")) { // the open track alone: at every size it fits the window under its own header, one part of it scrolls, and no bar of a phone lies over it
    const track = document.querySelector(".track.page"), pane = [...document.querySelectorAll(".track .tpane")].find(visible), body = document.querySelector(".tbd"), scrolls = (e) => !!e && /^(auto|scroll)$/.test(getComputedStyle(e).overflowY);
    if (!track || box(track).bottom > innerHeight + 0.5 || de.scrollHeight > innerHeight + 0.5) out.push("j: the open track ends at " + (track ? Math.round(box(track).bottom) : "none") + ", below the window (" + innerHeight + "): .track");
    if (track && box(track).bottom < innerHeight - 0.5) out.push("j: the open track ends at " + Math.round(box(track).bottom) + ", above the end of the window (" + innerHeight + "): .track");
    const nav = document.querySelector(".track .tabs"), bottom = nav && visible(nav) ? box(nav).top : innerHeight;
    for (const e of document.querySelectorAll(".track > .tft, .track .compose")) if (visible(e) && !e.closest("[inert]") && Math.abs(box(e).bottom - bottom) > 2) out.push("j: the message bar does not end above navigation: " + name(e));
    if (document.querySelector("#hbar") || document.querySelector(".hmain")) out.push("j: the list or its bars are drawn with a track that is alone");
    for (const e of document.querySelectorAll(".track .tcd *")) if (visible(e) && e.textContent.trim() === "Open agent") out.push("j: Open agent is in the card, not only in the foot: " + name(e));
    for (const e of document.querySelectorAll(".tft :is(button,a,input)")) if (visible(e) && box(e).right > innerWidth + 0.5) out.push("j: a control of the foot ends outside the window: " + name(e));
    const overview = document.querySelector(".toverview");
    if (!label.endsWith("chat") && ![pane, body, overview].some((e) => e && visible(e) && scrolls(e))) out.push("j: the open sheet does not scroll");
    if (overview && visible(overview) && track.clientWidth >= 860 && label !== "track overview" && visible(pane) && box(overview).left < box(pane).right - 0.5) out.push("j: Overview lies over the open view");
    for (const e of document.querySelectorAll(width < 600 ? ".track :is(a,button,summary,select,textarea,.attach,input[type=text])" : matchMedia("(pointer:coarse)").matches ? ".track :is(button,.btn,.tabs a,.tbk,textarea,.attach)" : "x-none") /* on a phone held sideways: its controls */) if (visible(e) && !e.closest(".doc, .asst p, .asst li") /* a link in a sentence */ && box(e).height < 43.5) out.push("m: a target of " + Math.round(box(e).height) + " px, under 44: " + name(e) + " '" + e.textContent.trim().slice(0, 20) + "'");
    for (const e of document.querySelectorAll(".tft textarea, .compose textarea, #answer textarea")) if (visible(e) && !e.closest("[inert]")) { const b = box(e), hit = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2); if (hit !== e || b.bottom > innerHeight) out.push("j: the reply box is covered or below the window: " + name(e)); }
    const log = document.querySelector(".clog");
    if (label.endsWith("chat") && log && box(log).height < 120) out.push("j: the chat log is " + Math.round(box(log).height) + " px high, under 120: .clog"); // with the question, a phone's keyboard or both
    if (label === "track chat" && width >= 900) {
      const warning = document.querySelector("[data-code-warning]");
      if (!warning || !visible(warning) || !log || box(warning).height === 0 || box(warning).bottom > box(log).top + 0.5) out.push("j: the code warning is not visible above the chat log");
    }
    if (label === "track asks chat") {
      if (!log?.querySelector(".tfo[open] .tcd form")) out.push("j: the expanded question is not in the chat scroll: .tcd");
      const question = [...document.querySelectorAll(".track .q")].filter((e) => e.textContent.includes("archived invoices"));
      if (question.length !== 1 || !visible(question[0])) out.push("j: the question is not visible exactly once");
      for (const b of log?.querySelectorAll(".tcd button[name=pick]") ?? []) if (box(b).width < box(b.parentElement).width - 2) out.push("j: a choice does not fill the card");
    }
  }
  if (label.endsWith("start")) { // at every size: the issue list can be used, and nothing is drawn over a control
    const list = document.querySelector(".wis");
    if (!list?.children.length || !visible(list) || box(list).height < Math.min(88, list.scrollHeight)) out.push("g: issue list is not visible or is under 88 px high (" + (list ? Math.round(box(list).height) : "none") + "): .wis");
    // Boxes do not tell it: a part squeezed to no height still draws its controls over the next part. So ask what a tap in the middle of each control hits.
    for (const e of document.querySelectorAll(".wk :is(input,button,textarea,select,a)")) if (visible(e) && !e.disabled) {
      e.scrollIntoView({ block: "center" });
      const b = box(e), hit = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2);
      if (!hit || !(hit === e || e.contains(hit) || e.closest("label")?.contains(hit))) out.push("h: a tap on " + name(e) + " '" + (e.dataset.pick ?? e.textContent.trim()) + "' hits " + (hit ? name(hit) : "nothing"));
    }
    if (width < 600) for (const e of document.querySelectorAll(".wk :is(button,a,select,textarea,label,input[type=search])")) if (visible(e) && box(e).height < 43.5) out.push("m: a target of " + Math.round(box(e).height) + " px, under 44: " + name(e) + " '" + (e.dataset.pick ?? e.textContent.trim()) + "'");
    for (const e of document.querySelectorAll(".wb, .wis")) e.scrollTop = 0; // the picture shows the top
  }
  if (label === "pictures start") { // four pictures: each inside the dialog's width, and the button of the foot on the screen
    const d = box(document.querySelector(".dlg.wk")), imgs = [...document.querySelectorAll(".wth img")], go = document.querySelector(".wfoot button");
    if (imgs.length !== 4) out.push("p: " + imgs.length + " pictures are drawn, not 4");
    for (const e of imgs) if (box(e).left < d.left - 0.5 || box(e).right > d.right + 0.5) out.push("p: a picture reaches outside the dialog: " + name(e));
    if (!visible(go) || box(go).bottom > innerHeight + 0.5 || box(go).top < 0) out.push("p: the button of the foot is not on the screen");
  }
  if (label === "terminal start") { // the menus, styled as the terminal browser styles them: the arrow stays on the line of the words
    if (!CSS.supports("appearance", "base-select")) out.push("l: this Chrome has no base-select, so the menus of the terminal browser are not checked");
    else for (const e of document.querySelectorAll(".wk select")) {
      const s = getComputedStyle(e), height = Math.round(box(e).height);
      if (s.appearance !== "base-select" || s.display !== "flex" || Math.abs(box(e).height - parseFloat(s.minHeight)) > 1) out.push("l: the arrow of a menu is not on the line of its words (" + height + " px high): " + name(e));
    }
  }
  if (label === "track chat") {
    const summaries = [...document.querySelectorAll(".trow > summary")];
    for (const status of ["Ran", "Running"]) {
      const text = summaries.flatMap((s) => [...s.childNodes]).find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim() === status);
      if (!text) { out.push("k: tool status not drawn: " + status); continue; }
      const summary = text.parentElement, range = document.createRange();
      range.selectNodeContents(text);
      if (range.getClientRects().length !== 1) out.push("k: tool status wraps: " + status);
      if (range.getBoundingClientRect().right > box(summary).right + 0.5) out.push("k: tool status is clipped: " + status);
      const target = summary.querySelector(".target");
      if (!target.clientWidth || target.scrollWidth <= target.clientWidth || box(target).right > box(summary).right + 0.5) out.push("k: long command does not truncate within the row: " + status);
    }
    // Pictures load, stay inside their message, and every control to add or remove one can be tapped.
    for (const i of document.querySelectorAll(".pic img")) {
      const m = i.closest(".user, .asst");
      if (!i.naturalWidth) out.push("k: a picture of the log did not load: " + name(i));
      else if (m && box(i).width > box(m).width + 0.5) out.push("k: a picture is wider than its message (" + Math.round(box(i).width) + " > " + Math.round(box(m).width) + "): " + name(i));
    }
    for (const e of document.querySelectorAll(".thumb button, .attach")) if (visible(e) && (box(e).width < 31.5 || box(e).height < 31.5)) out.push("k: a control for pictures is under 32 px (" + Math.round(box(e).width) + " x " + Math.round(box(e).height) + "): " + name(e));
    for (const e of document.querySelectorAll(".thumb button")) {
      const b = box(e);
      if (document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2) !== e) out.push("k: covered remove picture button");
    }
    const th = document.querySelector(".thumbs"), ta = document.querySelector(".compose textarea"), form = document.querySelector(".shell form");
    if (!th || !visible(th)) out.push("k: the thumbs are not drawn: .thumbs");
    else if (width < 600 && (box(th).bottom > box(ta).top + 0.5 || box(th).left < 15.5 || box(th).right > cw - 15.5)) out.push("k: the thumbs are not above the box or not inside the 16 px margins: .thumbs");
    for (const e of document.querySelectorAll(".entry > *, .chatmeta > *")) if (visible(e) && (box(e).left < box(form).left - 0.5 || box(e).right > box(form).right + 0.5)) out.push("k: outside the reply field: " + name(e));
    if (box(form).right - box(document.querySelector(".entry .round:not([hidden])")).right > 1) out.push("k: action does not reach the right of the field");
    for (const e of document.querySelectorAll(".entry button,#more")) if (visible(e) && width < 600 && box(e).width < 44) out.push("k: narrow control: " + name(e));
  }
  for (const v of window.__csp ?? []) out.push("csp: " + v);
  return out;
}

function detailMeasures(selector) {
  const row = document.querySelector(selector), detail = row?.querySelector(".hopen");
  if (!detail) return null;
  const outer = row.getBoundingClientRect(), inner = detail.getBoundingClientRect();
  return { left: inner.left - outer.left, right: outer.right - inner.right, controls: [...detail.querySelectorAll("a, button")].map((el) => { const r = el.getBoundingClientRect(); return { height: r.height, left: r.left - outer.left, right: outer.right - r.right }; }) };
}

// Runs in the page, at each width of the sweep: no two texts or controls of one line lie over each other, each pull request has a link, and no sideways scroll. What an ancestor clips is cut off first.
function overlaps() {
  const out = [], de = document.documentElement;
  if (de.scrollWidth > de.clientWidth) out.push("a: page scrolls sideways (" + de.scrollWidth + " > " + de.clientWidth + "): html");
  for (const r of document.querySelectorAll(".hrow")) if (r.querySelector(".k-pr[href]") && ![...r.querySelectorAll(".k-pr[href], .hpl")].some((a) => a.checkVisibility())) out.push("p: no link to the pull request is drawn: " + r.dataset.row);
  for (const t of document.querySelectorAll(".ftok")) { // t: a token stands in its own column, over no other, and its valve is free
    const b = t.getBoundingClientRect(), c = t.closest(".fcell").getBoundingClientRect(), head = document.querySelectorAll(".fcols b")[+t.dataset.column].getBoundingClientRect(), under = t.parentElement.nextElementSibling?.getBoundingClientRect(), valve = t.parentElement.querySelector(".fvl")?.getBoundingClientRect();
    const action = t.querySelector(".hact .hb")?.getBoundingClientRect(), title = t.querySelector(".htt").getBoundingClientRect();
    if (action?.width && (Math.abs(action.left - title.left) > 1 || Math.abs(action.right - title.right) > 1 || action.top < t.querySelector(".hsb").getBoundingClientRect().bottom)) out.push("t: action is not a full-width footer: " + t.dataset.row);
    if (Math.abs(c.left - head.left) > 1 || b.left < c.left || b.right > c.right || (under && b.bottom > under.top + 0.5) || (valve && (valve.left < b.right - 2 || valve.right > c.right + 0.5))) out.push("t: a token is not in its column: " + t.dataset.row);
  }
  for (const line of document.querySelectorAll(".ftok, .fcols, .fhd, .hrow, .hrow2, .hgh, .hcols, .htop, .hnav, .hfilter")) {
    if (!line.checkVisibility()) continue;
    const boxes = [], walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
    const cut = (r, from) => { let { left, right, top, bottom } = r; for (let a = from; a && a !== document.body; a = a.parentElement) { const s = getComputedStyle(a); if (s.overflowX !== "visible" || s.overflowY !== "visible") { const c = a.getBoundingClientRect(); left = Math.max(left, c.left); right = Math.min(right, c.right); top = Math.max(top, c.top); bottom = Math.min(bottom, c.bottom); } if (a === line) break; } return { left, right, top, bottom }; };
    while (walk.nextNode()) { const n = walk.currentNode, e = n.parentElement; if (!n.textContent.trim() || !e.checkVisibility({ visibilityProperty: true }) || e.closest("button, .hb")) continue;
      const r = document.createRange(); r.selectNodeContents(n); for (const q of r.getClientRects()) { const h = Math.max(0, (q.bottom - q.top - parseFloat(getComputedStyle(e).fontSize)) / 2); boxes.push({ ...cut({ left: q.left, right: q.right, top: q.top + h, bottom: q.bottom - h }, e), text: n.textContent.trim().slice(0, 30), n }); } }
    for (const e of line.querySelectorAll(".hb, .hmore, .hph, .htr, .hgl, .i, .hsw, .hplus")) if (e.checkVisibility({ opacityProperty: true }) /* a token that is not selected keeps its controls unseen */ && !line.matches(".hnav") && /* the narrow rail: a count sits on its icon's corner */ !e.parentElement.closest(".hb, .hmore, .hplus")) { const q = e.matches(".hmore") ? e.querySelector("svg").getBoundingClientRect() : e.getBoundingClientRect(); if (q.width) boxes.push({ ...cut(q, e), text: "." + [...e.classList].join("."), n: e }); }
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i], b = boxes[j], w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (a.n !== b.n && w > 1 && h > 1 && a.right - a.left > 1 && b.right - b.left > 1) out.push("n: '" + a.text + "' lies over '" + b.text + "' (" + Math.round(w) + " x " + Math.round(h) + " px) in " + line.className.split(" ")[0]); }
  }
  return out;
}

// Runs in the page, on Home grouped by repository. counts: how many rows each group had before. key: the row that was just opened, or null after a scroll. Every group keeps all its rows, each with its height; nothing but a stuck heading and the bars covers a row; and a heading that is stuck at the top has rows of its own group under it.
function groupsHold(counts, key) {
  const out = [], box = (e) => e.getBoundingClientRect(), list = document.querySelector(".hlist"), bar = document.querySelector("#hbar"), top = box(list).top, foot = box(bar).height ? box(bar).top : innerHeight;
  const at = " (scrolled " + Math.round(list.scrollTop) + ")", groups = [...document.querySelectorAll(".hgrp")];
  if (groups.map((g) => g.querySelectorAll(".hrow").length).join() !== counts) out.push("q: the groups have lost rows, " + counts + " before" + at);
  for (const g of groups) {
    const head = g.querySelector(".hgh"), name = head.querySelector("h2").textContent, rows = [...g.querySelectorAll(".hrow")], h = box(head);
    for (const r of rows) {
      const b = box(r), x = b.left + b.width / 2;
      if (b.height < 40) out.push("q: a row of " + name + " is " + Math.round(b.height) + " px high" + at);
      for (let y = Math.max(b.top + 2, top); y < Math.min(b.bottom - 2, foot); y += 12) { const hit = document.elementFromPoint(x, y); if (!r.contains(hit) && !hit?.closest("#hbar") && !(hit?.closest(".hgh") === head && h.top < top + 1)) { out.push("q: '" + r.querySelector(".htt").textContent + "' is covered by " + (hit?.className || hit?.tagName) + at); break; } }
    }
    if (rows.length && Math.abs(h.top - top) < 1 && box(rows.at(-1)).bottom < h.bottom + 40) out.push("r: the heading " + name + " is stuck at the top with no row of its group under it" + at);
  }
  const row = key && document.querySelector("[data-row='" + key + "']");
  if (key && !row?.querySelector(".hopen")) out.push("q: the row did not open: " + key);
  else if (key) { const t = box(row.querySelector(".htt")); if (!row.contains(document.elementFromPoint(t.left + 20, t.top + 4))) out.push("s: the title of the opened row is out of sight: " + row.querySelector(".htt").textContent + at); }
  return out;
}

// The message shown at once, on its way and refused: what app/chat.js draws.
const BUBBLES = '<div class="user pend"><div>One side margin, also here.</div><span class="mono">Sending…</span></div><div class="user failed"><div>And the same in the editor.</div><span class="mono">Not sent: the worktree is on another branch than the page showed, /w/feat-x/a/long/path/that/has/no/space/to/wrap/at</span></div>';
const THUMBS = '<div class="thumb ok" role="listitem"><img alt="a.png"><button type="button" class="gh" aria-label="Remove picture a.png">×</button></div>'.repeat(4); // what app/chat.js draws for four pictures; no src (a data: address is blocked by the CSP)
const TOAST = '<div class="toasts"><output class="toast"><b>Saved</b><p>The design was saved to docs/decisions.</p></output></div>';
// Each page's selectors must be present once it has loaded: a 404, a load that timed out or a chat that never filled is "not drawn", not a pass.
// The lists: Home both ways, a repository where nobody works, the Backlog of one repository and of all, and Done. "open" is Home with the row of a problem open.
const LISTS = [["home", "/", [".hrow[data-row]", ".hrow form[action='/answer']", ".hidle"]], ["status", "/?group=status", [".hrow.hst", ".hgh .i"]], ["empty", "/?repo=/r/second-repository", [".hidle h2", ".hidle a[aria-label='Start work in second-repository']"]], ["backlog", "/backlog?repo=/r/forge", ["#bl .hrow2", ".hsearch"]], ["backlogs", "/backlog", ["#bl .hgh"]], ["done", "/done", [".hdn"]]];
const PAGES = [...LISTS, ["assistant chat", "/assistant", [".assistant-page .chat .asst", ".compose form[action='/chat/send']"]], ["open", "/", [".hopen dl.hand"]], ["start", "/start?repo=/r/forge", [".dlg", "form.start", ".hrow"]], ["terminal start", "/start?repo=/r/forge", [".dlg", "form.start", ".wtwo select"]], ["pictures start", "/start?repo=/r/forge", [".dlg", "form.start", ".wadd", ".wis button", ".wtwo select"]], ["track editor", "/track?repo=/r/forge&path=/w/feat-x&tab=design&edit=1", ["form.docedit .dbar"], "reviewed"],
  ...[["overview", ".tsp"], ["design", ".tms + .doc"], ["plan", ".ttk li"], ["pr", ".tpane .row .ref"], ["terminal", ".terminal iframe"]].map(([tab, must]) => ["track " + tab, "/track?repo=/r/forge&path=/w/feat-x&tab=" + tab, [must]]), ["peek terminal", "/?peek=/w/feat-x&tab=terminal", [".terminal iframe", ".terminal a"]], ["peek design", "/?peek=/w/feat-x&tab=design", [".track .tms + .doc"]], ["track chat", "/track?repo=/r/forge&path=/w/feat-x&tab=chat", [".chat .user", ".chat .asst p", ".chat .trow ~ .trow", ".compose form[action='/chat/send']", ".user .pic img", ".asst .pic img"]],
  ["track asks chat", "/track?repo=/r/forge&path=/w/feat-x&tab=chat", [".chat .user", ".tcd form[action='/answer']"]],
  // A track that has nothing yet: each tab says so. And one that is not there any more.
  ["track bare terminal", "/track?repo=/r/forge&path=/w/bare&tab=terminal", [".terminal iframe"]], ...["chat", "plan", "design", "pr"].map((tab) => ["track no " + tab, "/track?repo=/r/forge&path=/w/bare&tab=" + tab, ["[data-empty=" + tab + "]"]]), ["track gone", "/track?repo=/r/forge&path=/w/nowhere", ["[data-empty=gone]", ".tbk"]],
  // The fifth field "release": drawn from the release server's own port.
  ["release", "/release?id=rel1&repo=/r/forge&pick=Release+now", ["form .danger", '[name="code"]'], "working", "release"]];

async function loaded(events) {
  for (let i = 0; i < 200; i++) {
    if (events.some((e) => e.method === "Page.loadEventFired")) return;
    await new Promise((r) => setTimeout(r, 50));
  }
  throw new Error("Chrome did not finish loading the page");
}

async function main() {
  const chrome = findChrome();
  if (!chrome) { console.log("layout-check: no Chrome found, skipped"); return require ? 1 : 0; }
  if (shots) mkdirSync(shots, { recursive: true });
  const lines = [];
  if (part !== "interactions") await check(chrome, layout);
  if (part !== "layout") { await check(chrome, assistantWalk); await check(chrome, interactions); await check(chrome, settingsWalk); await check(chrome, machinesWalk); await check(chrome, unreadWalk); }
  for (const l of new Set(lines)) console.log(l);
  return lines.length ? 1 : 0;

  async function layout({ seeded, asks, base, releaseBase, events, send, run, until }) {
    for (const { w: width, h: height, only = "" } of SIZES) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 900 });
      await send("Emulation.setTouchEmulationEnabled", { enabled: width < 900 }); // a finger: pointer:coarse
      for (const [label, path, must, state = "working", origin] of PAGES.filter(([l]) => l.endsWith(only))) {
        seeded.run.state = state;
        asks(label === "track asks chat");
        events.length = 0;
        await send("Page.navigate", { url: (origin === "release" ? releaseBase : base) + path });
        await loaded(events);
        if (label === "open") { const more = "document.querySelector(" + JSON.stringify("[data-row*='t_live'] [data-open]") + ")"; await until("!!" + more); await run(more + "?.click()"); }
        const present = (sel) => "!!document.querySelector(" + JSON.stringify(sel) + ")";
        await until(must.map(present).join(" && "));
        if (label === "track asks chat") await run("document.querySelector('.track .tfo:not([open]) > summary')?.click()");
        for (const sel of must) if (!(await run(present(sel)))) lines.push(width + " " + label + ": not drawn: " + sel);
        if (label === "home" && !await run("document.querySelector('.hrow[data-row*=c9] .hstatus')?.checkVisibility()")) lines.push(width + " home: missing working status");
        if (label === "home" && !await run("[...document.querySelectorAll('.hrow .hmore')].every((b) => b.closest('.hprogress') && b.textContent.trim())")) lines.push(width + " home: disclosure is not the status");
        if (label === "home") await run("document.body.insertAdjacentHTML('beforeend'," + JSON.stringify(TOAST) + ")");
        // terminal-browser puts this rule in every page (SELECT_PICKER_PRELOAD of terminal-browser 0.19.0), and such a select lays out its words and its arrow by its own display. A constructed sheet: the CSP refuses a <style>.
        if (label === "terminal start") await run("(() => { const s = new CSSStyleSheet(); s.replaceSync('select, ::picker(select) { appearance: base-select !important }'); document.adoptedStyleSheets = [s]; })()");
        if (label === "pictures start") { // the real upload, into the folder that build gives createApp
          await run("(async () => { const data = new DataTransfer(), input = document.querySelector('input[data-pics]'); for (let i = 0; i < 4; i++) { const c = document.createElement('canvas'); c.width = 300; c.height = 200; const x = c.getContext('2d'); x.fillStyle = 'hsl(' + i * 90 + ' 60% 50%)'; x.fillRect(0, 0, 300, 200); data.items.add(new File([await new Promise((r) => c.toBlob(r))], 'shot ' + i + '.png', { type: 'image/png' })); } input.files = data.files; input.dispatchEvent(new Event('change', { bubbles: true })); })()");
          const drawn = "(() => { const l = [...document.querySelectorAll('.wth.ok img')]; return l.length === 4 && l.every((i) => i.complete && i.naturalWidth > 0); })()";
          await until(drawn, 5000);
          if (!(await run(drawn))) lines.push(width + " " + label + ": four pictures were not uploaded and drawn");
        }
        if (label === "track chat") {
          if (width >= 900) await run("document.querySelector('[data-code-warning]').hidden = false");
          await run("document.querySelector('.tools > details').open = true");
          await run("document.querySelector('#chat').insertAdjacentHTML('beforeend'," + JSON.stringify(BUBBLES) + ")");
          await run("(() => { const t = document.querySelector('#thumbs'); t.insertAdjacentHTML('beforeend'," + JSON.stringify(THUMBS) + "); t.hidden = false; for (const i of t.querySelectorAll('img')) i.src = document.querySelector('.pic img').src; for (const i of document.querySelectorAll('.pic img')) { i.loading = 'eager'; i.scrollIntoView(); } })()");
          await until("(() => { const l = [...document.querySelectorAll('.pic img')]; return l.length >= 2 && l.every((i) => i.complete && i.naturalWidth > 0); })()", 5000);
        }
        if (label === "track design") {
          if (await run(present("#chat"))) lines.push(width + " " + label + ": a chat nobody opened is drawn");
          const tap = (text) => run("[...document.querySelectorAll('.tabs a')].find((x) => x.textContent.includes(" + JSON.stringify(text) + "))?.click()");
          await tap("Chat"); // the chat mounts when its tab is first shown, and stays hidden on the tabs after it
          await until(present("#chat"));
          await tap("Design");
          await until("!!document.querySelector('.doc') && !!document.querySelector('#chat')");
          const held = await run("(() => { const p = document.querySelector('#chat')?.closest('.tpane'); return p && p.inert && (p.closest('.track').clientWidth < 860 || p.getBoundingClientRect().height === 0); })()");
          if (!held) lines.push(width + " " + label + ": the other chat is not inert or is visible on a wide track");
        }
        await run("document.documentElement.classList.add('still')");
        await until("document.getAnimations().length === 0");
        for (const l of await run("(" + inPage + ")(" + width + "," + JSON.stringify(label) + ")")) lines.push(width + " " + label + ": " + l);
        if (label === "track design" || label === "peek design") { // the HTML mockup is served locked, is drawn, and cannot reach Home's page
          const at = () => events.findLast((e) => e.method === "Network.responseReceived" && new URL(e.params.response.url).pathname === "/mockup")?.params;
          for (let i = 0; i < 100 && !(at() && events.some((e) => e.method === "Network.loadingFinished" && e.params.requestId === at().requestId)); i++) await new Promise((r) => setTimeout(r, 50));
          const got = at(), header = got && Object.entries(got.response.headers).find(([k]) => k.toLowerCase() === "content-security-policy")?.[1];
          if (got?.response.status !== 200 || header !== "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'") lines.push(width + " " + label + ": the mockup's answer is " + got?.response.status + " with the policy " + header);
          let body = got && (await send("Network.getResponseBody", { requestId: got.requestId }).catch(() => null))?.body;
          if (got && !body) { // Chrome can give a sandboxed frame a process of its own: the page's session then has no body, so read it in the frame's target
            const frameTarget = (await send("Target.getTargets", { filter: [{ type: "iframe" }] })).targetInfos.find((t) => new URL(t.url).pathname === "/mockup");
            if (frameTarget) { const { sessionId } = await send("Target.attachToTarget", { targetId: frameTarget.targetId, flatten: true }); body = (await send("Runtime.evaluate", { expression: "document.documentElement.outerHTML", returnByValue: true }, sessionId)).result.value; await send("Target.detachFromTarget", { sessionId }); }
          }
          if (!body?.includes("MOCKUP-SEED")) lines.push(width + " " + label + ": the frame did not get the mockup: " + body);
          const frame = await run("(() => { const f = document.querySelector('.tmf'), b = f.getBoundingClientRect(), p = f.closest('.tpane').getBoundingClientRect(); return { high: b.height, wide: b.width, pane: p.width, sealed: f.contentDocument === null }; })()");
          if (frame.high < 200 || frame.wide > frame.pane + 0.5) lines.push(width + " " + label + ": the frame is " + Math.round(frame.wide) + " x " + Math.round(frame.high) + " px in a pane of " + Math.round(frame.pane));
          if (!frame.sealed) lines.push(width + " " + label + ": the frame has Home's origin");
          // The same inline script runs on load at every size. Give its message time to arrive once per embedding.
          if (width === SIZES[0].w) await new Promise((r) => setTimeout(r, 500));
          if (await run("__messages.includes('ran')")) lines.push(width + " " + label + ": the mockup's script ran");
        }
        for (const { method, params: p } of events) {
          if (method === "Runtime.exceptionThrown") lines.push(width + " " + label + ": script: " + [p.exceptionDetails.text, p.exceptionDetails.exception?.description].filter(Boolean).join(" "));
          if (method === "Log.entryAdded" && p.entry.level === "error" && !p.entry.url?.endsWith("/favicon.ico") && !p.entry.url?.includes("nowhere")) lines.push(width + " " + label + ": script: " + p.entry.text);
        }
        if (shots) writeFileSync(join(shots, label.replaceAll(" ", "-") + "-" + width + "x" + height + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      }
    }
    // Every width between a small phone and a wide desktop: no text of a row over another.
    for (const [label, path, [must]] of LISTS.filter(([l]) => l !== "empty")) {
      await send("Page.navigate", { url: base + path });
      await until("!!document.querySelector(" + JSON.stringify(must) + ")");
      for (let width = 360; width <= 1800; width += 40) {
        await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
        await run("new Promise((r) => requestAnimationFrame(() => setTimeout(r, 50)))"); // the app draws for the new width: until then the header has the last width's switches
        for (const l of await run("(" + overlaps + ")()")) lines.push(width + " " + label + ": " + l);
        if (label === "home" && !await run(`(() => { const row = document.querySelector('.hrow[data-row*=c9]'), links = [...row?.querySelectorAll('.k-is a') ?? []]; return links.length === 6 && [7, 1022, 1020, 1021, 1023, 1024].every((n, i) => links[i].href === "https://github.com/o/forge/issues/" + n && links[i].checkVisibility()); })()`)) lines.push(width + " home: design issue links missing, hidden or incorrect");
      }
    }
  }

  async function assistantWalk({ seeded, base, events, send, run, until }) {
    const need = async (label, expression) => {
      await until(expression, 7000);
      if (!await run(expression)) lines.push(label + ": " + await run("document.body.innerText.slice(-300)"));
    };
    const a = seeded.assistant, marker = (title) => "document.querySelector('.chat .asst')?.textContent.includes(" + JSON.stringify(title) + ")";
    const composer = "document.querySelector('.chatbox textarea')";
    for (const width of [1280, 390]) {
      a.enabled = false;
      a.review = { state: "failed", failure: "1234", why: "Review timed out." };
      seeded.files.requests = seeded.files.requests.filter((r) => r.id !== "assistant-review");
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 640 });
      await send("Emulation.setTouchEmulationEnabled", { enabled: width < 640 });
      await send("Page.navigate", { url: base });
      const selector = (width < 640 ? ".hviews" : ".hrail") + " [data-view=assistant]";
      const nav = "document.querySelector(" + JSON.stringify(selector) + ")";
      await need("Assistant after Done at " + width, nav + "?.previousElementSibling.dataset.view === 'done'");
      await run(nav + "?.click()");
      await need("Assistant disabled at " + width, "location.pathname === '/assistant' && document.querySelector('[role=status]')?.textContent.includes('disabled') && !document.querySelector('.chatbox') && !!document.querySelector('a[href=\"/settings?section=agents\"]')");
      a.enabled = true;
      await seeded.hooks.onChange?.();
      await run(nav + "?.click()");
      await need("Assistant results at " + width, marker("General test results"));
      await need("Issue review at " + width, "document.querySelector('.issues')?.textContent.includes('Draft start for #9') && !!document.querySelector('.issues input[name=change]')");
      await run(composer + ".value='Keep this detail'; document.querySelector('.issues [data-prompt]')?.click()");
      await need("Update selected issue at " + width, composer + ".value.includes('Update o/forge #9') && " + composer + ".value.endsWith('Keep this detail')");
      await run(composer + ".value=''; " + composer + ".dispatchEvent(new Event('input',{bubbles:true})); document.querySelector('.issues input[name=change]')?.click()");
      await need("Selected changes at " + width, "document.querySelector('.issues .primary')?.textContent === 'Apply 1 change' && document.documentElement.scrollWidth <= innerWidth");
      a.selection = null;
      await run("document.querySelector('.issues .primary')?.click()");
      await until("!document.querySelector('.issues .primary')?.disabled");
      await need("Proposed start at " + width, "(() => { const c = document.querySelector('.chat .offer'), b = [...(c?.querySelectorAll('button') ?? [])].find((n) => n.textContent === 'Start')?.getBoundingClientRect(); return !!c && c.textContent.includes('Start this work?') && b?.width > 0 && b.left >= 0 && b.right <= innerWidth && document.documentElement.scrollWidth <= innerWidth; })()");
      await run("document.querySelector('.chat .offer')?.scrollIntoView({ block: 'center' })");
      if (shots) writeFileSync(join(shots, "offer-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await run(`{ const input = document.querySelector("#files"), files = new DataTransfer();
        files.items.add(new File(["Safari only"], "mobile.log", { type: "text/plain" })); input.files = files.files;
        input.dispatchEvent(new Event("change", { bubbles: true })); }`);
      await need("Assistant file ready at " + width, "!!document.querySelector('#thumbs .thumb.ok')");
      await run("document.querySelector('.compose button[aria-label=Send]')?.click()");
      await need("Share only on opt in at " + width, "!!document.querySelector('.offer .share-files input:not(:checked)')");
      await run("document.querySelector('.offer .share-files input')?.click()");
      await need("Start previews document at " + width, "document.querySelector('.offer .share-files pre')?.textContent.includes('Safari only') && document.documentElement.scrollWidth <= innerWidth");
      if (a.selection !== "[[1,[]]]") lines.push("Wrong GitHub issue selection at " + width + ": " + a.selection);
      a.ended = JSON.stringify({ n: 3, at: 1, kind: "offer-ended", offer: "1-1", how: "started", link: "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x" }); // a start that worked: the card leads to it, and has no button left
      await send("Page.navigate", { url: base + "/assistant" });
      await need("Started link at " + width, "(() => { const c = document.querySelector('.chat .offer'), l = c?.querySelector('a[href^=\"/track?\"]'), b = l?.getBoundingClientRect(); return !!l && l.textContent === 'View run' && !c.querySelector('button') && b.width > 0 && b.left >= 0 && b.right <= innerWidth && (innerWidth >= 640 || b.height >= 44); })()");
      await run("document.querySelector('.chat .offer')?.scrollIntoView({ block: 'center' })");
      if (shots) writeFileSync(join(shots, "offer-started-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      a.ended = null;
      a.cards = CARDS;
      await send("Page.navigate", { url: base + "/assistant" });
      await need("Every Assistant card at " + width, "document.querySelectorAll('.chat .paper').length === 14 && document.querySelector('.chat').textContent.includes('1 of 2 applied')");
      // Text and controls of a card stay 8 px or more inside each edge.
      lines.push(...(await run(`[...document.querySelectorAll('.chat .paper')].flatMap((card) => {
        const box = card.getBoundingClientRect(), walk = document.createTreeWalker(card, NodeFilter.SHOW_TEXT), rects = [...card.querySelectorAll('button, input, a')].map((n) => n.getBoundingClientRect());
        for (let n; (n = walk.nextNode());) if (n.data.trim()) { const range = document.createRange(); range.selectNodeContents(n); rects.push(...range.getClientRects()); }
        const gap = Math.min(...rects.filter((r) => r.width && r.height).flatMap((r) => [r.left - box.left, box.right - r.right, r.top - box.top, box.bottom - r.bottom]));
        return gap >= 8 ? [] : ["Card content " + Math.round(gap) + " px from its edge at " + innerWidth + ": " + card.textContent.trim().slice(0, 40)];
      })`)));
      await need("Assistant cards fit at " + width, "document.documentElement.scrollWidth <= innerWidth");
      if (shots) for (const [i, name] of ["offer", "issues", "batch", "approved", "cancelled", "applied", "worker", "allowed", "question", "answered", "denied", "tool", "risky", "declined"].entries()) {
        await run("document.querySelectorAll('.chat .paper')[" + i + "]?.scrollIntoView({ block: 'center' })");
        writeFileSync(join(shots, "card-" + name + "-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      }
      a.cards = [];
      await need("No filtering in Assistant at " + width, "!document.querySelector('.hfilter, .hlist') && [...document.querySelectorAll('[data-start]')].some(n=>n.checkVisibility())");
      await run("[...document.querySelectorAll('[data-start]')].find(n=>n.checkVisibility())?.click()");
      await need("Start is separate at " + width, "!!document.querySelector('.assistant-page') && !!document.querySelector('form.start')");
      await run("document.querySelector('.dlg [data-close]')?.click()");
      await need("Start returns to Assistant at " + width, "location.pathname === '/assistant' && !document.querySelector('form.start')");
      await run(composer + ".value = 'General draft';" + composer + ".dispatchEvent(new Event('input',{bubbles:true}))");
      await run("document.querySelector(" + JSON.stringify((width < 640 ? ".hviews" : ".hrail") + " [data-view=home]") + ")?.click()");
      const row = "[data-row*='c7'] a.htt";
      await need("Sandboxed run chat link at " + width, "document.querySelector(" + JSON.stringify(row) + ")?.href.includes('run%3Ac7')");
      await run("document.querySelector(" + JSON.stringify(row) + ")?.click()");
      await need("Run transcript at " + width, marker("Run test results") + " && " + composer + "?.value === '' && !!document.querySelector('.assistant-review') && !document.querySelector('.assistant-review').hidden");
      const before = a.sent.length;
      await run("document.querySelector('form[action=\"/chat/retry-review\"] button')?.click()");
      await need("Retry review at " + width, "document.querySelector('.assistant-review')?.textContent.includes('Waiting for review')");
      if (JSON.stringify(a.sent[before]) !== JSON.stringify(["assistant-c7", "retry-review"])) lines.push("Retry went to the wrong chat at " + width);
      a.review = null;
      seeded.files.requests.push({ ...seeded.files.requests.find((r) => r.id === "rq1"), id: "assistant-review", run_card: "c7" });
      await seeded.hooks.onChange?.();
      await need("Review decision at " + width, "document.querySelector('[data-question]')?.textContent === 'View review decision' && !!document.querySelector('#decision form[action=\"/answer\"] [value=\"assistant-review\"]')");
      await send("Page.navigate", { url: base + "/assistant" });
      await need("General draft at " + width, marker("General test results") + " && " + composer + "?.value === 'General draft'");
      a.state["assistant-general"] = "gone";
      for (const s of a.streams.filter((s) => s.args[2] === "assistant-general" && !s.stopped)) s.finish();
      await run("document.querySelector('.compose button[aria-label=Send]')?.click()");
      await need("General chat reconnect at " + width, marker("General test results") + " && " + composer + "?.value === ''");
      if (!a.sent.slice(before + 1).some(([id, text]) => id === "assistant-general" && text === "--text=General draft")) lines.push("General send did not resume at " + width);
    }
    // A page left open through a restart of Home has the stylesheet and the app of the old code. When its stream opens again and another server answers, it loads again by itself.
    await send("Page.navigate", { url: base });
    await need("Home before a restart", "!!document.querySelector('.hviews [data-view=assistant]')");
    await run(`(() => {
      const f = window.fetch;
      window.fetch = (u, o) => {
        if (u === '/api/update') return new Promise(resolve => { window.restart = () => resolve(Response.json({ boot: 'another' })); });
        if (String(u).endsWith('/chat/send')) return new Promise(resolve => { window.sent = () => resolve(Response.json({ ok: true })); });
        return f(u, o);
      };
      window.__old = true;
      document.querySelector('.hviews [data-view=assistant]').click();
    })()`);
    await need("Assistant before a restart", "!!window.restart && " + marker("General test results"));
    await run(composer + ".value = 'Once';" + composer + ".form.requestSubmit(); window.restart()");
    const waiting = "document.querySelector('#toasts')?.textContent.includes('Waiting for a chat response before reloading.')";
    await need("Home explains why it waits during Send", "window.__old && !!window.sent && " + waiting);
    events.length = 0;
    await run("window.sent?.()");
    await loaded(events); // Evaluating the next check in the outgoing page can lose its answer to the reload.
    await need("An open page loads again after a restart without restoring sent text", "!window.__old && !" + waiting + " && !!document.querySelector('#toasts')?.textContent.includes('Home restarted.') && " + composer + "?.value === ''");
  }

  // The rows of another machine (--link), with a long title: its name is in sight in each view, and its title leads to its own Home.
  async function machinesWalk({ seeded, base, events, send, run, until, settle }) {
    const row = (key, lane, group, title) => ({ key, lane, title, href: "/track?repo=%2Fr&path=%2Fw%2F" + key, url: null, deliveries: [], t: { repo: { root: "/m/forge", label: "forge" }, branch: "feat/" + key, status: { group, sub: group === "needs" ? "answer" : null }, line: "it says what it does", phase: { at: 2, word: "Building" }, plan: null, issue: 636, runs: { where: "terminal", model: null }, pr: null, last: Date.now(), activity: null } });
    seeded.hooks.machine = { loaded: true, countKnown: true, repos: [{ root: "/m/forge", label: "forge", url: null }], lanes: [{ key: "needs", rows: [row("far-asks", "needs", "needs", "A very long title of work on the other machine that must not push its name out of the row, however narrow the window is")] }, { key: "flight", rows: [row("far-works", "flight", "work", "Works there")] }, { key: "done", rows: [row("far-done", "done", "done", "Merged there, with a title that is also long enough to fill the whole line of a list")] }] };
    for (const [width, path] of [[390, "/"], [390, "/done"], [1280, "/"], [1280, "/?view=floor"], [1280, "/done"]]) {
      const what = "machine " + width + " " + path + ": ";
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 900 });
      await send("Emulation.setTouchEmulationEnabled", { enabled: width < 900 });
      events.length = 0;
      await send("Page.navigate", { url: base + path });
      await until("!!document.querySelector('[data-row*=far-] .hmc')", 7000);
      await settle();
      const seen = await run("(() => { const rows = [...document.querySelectorAll('[data-row*=far-]')]; return { n: rows.length, names: rows.filter((r) => { const m = r.querySelector('.hmc'), b = m?.getBoundingClientRect(), o = r.getBoundingClientRect(); return m?.checkVisibility() && m.textContent === '· mini' && b.width > 20 && b.left >= o.left - 0.5 && b.right <= o.right + 0.5; }).length, away: rows.filter((r) => (r.dataset.href || r.querySelector('a.htt, a.hti')?.href || '').startsWith('https://mini.example/')).length }; })()");
      if (seen.n !== (path === "/done" ? 1 : 2) || seen.names !== seen.n || seen.away !== seen.n) lines.push(what + "rows " + seen.n + ", with the name in sight " + seen.names + ", with a link to its Home " + seen.away);
      for (const l of await run("(" + overlaps + ")()")) lines.push(what + l);
      // Enter's link opens a new tab, which would take the window from the walk: held after the app's own handlers.
      await run("window.__out = ''; addEventListener('click', (e) => { window.__out = e.target.closest('a')?.href ?? ''; e.preventDefault(); })");
      const key = async (name, code, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: name, windowsVirtualKeyCode: code, ...(type === "keyDown" ? { text } : {}) }); };
      for (let i = 0; i < 60 && !(await run("!!document.querySelector('.cur[data-row*=far-]')")); i++) await key("j", 74, "j");
      await key("Enter", 13, "\r");
      await settle();
      if (path !== "/done" && !(await run("window.__out.startsWith('https://mini.example/')"))) lines.push(what + "Enter on its row does not open its Home");
      if (path === "/done") {
        await run("document.querySelector('[data-row*=far-done] .hin strong').click()");
        await until("!!document.querySelector('[data-row*=far-done] .hopen .hti')");
        const detail = await run("(() => { const r = document.querySelector('[data-row*=far-done]'); return { href: r.querySelector('.hti').href, forms: r.querySelectorAll('form').length, expanded: r.querySelector('[data-open]').getAttribute('aria-expanded') }; })()");
        if (!detail.href.startsWith("https://mini.example/") || detail.forms || detail.expanded !== "true") lines.push(what + "remote detail has wrong destination or actions");
        if (shots) writeFileSync(join(shots, "machine-done-open-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      }
      for (const { method, params: p } of events) if (method === "Runtime.exceptionThrown") lines.push(what + "script: " + p.exceptionDetails.exception?.description);
      if (shots) writeFileSync(join(shots, ("machine " + width + " " + path).replace(/[^\w]+/g, "-") + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    }
    seeded.hooks.machine = null;
  }

  // A linked machine that is not read in full: the headings name this machine, and the longer text neither is cut nor pushes Start work out of its line.
  // A walk of its own, with a new server: that keeps a machine's last read for 15 s, and a Refresh here ends in a failed read of this machine (gh is a fake that fails).
  async function unreadWalk({ seeded, base, events, send, run, until, settle }) {
    seeded.hooks.machine = { loaded: true, countKnown: false, warns: ["a read failed"], repos: [], lanes: [] };
    for (const [width, path] of [[390, "/"], [1280, "/"], [1280, "/?view=floor"]]) {
      const what = "machine not read " + width + " " + path + ": ";
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 900 });
      await send("Emulation.setTouchEmulationEnabled", { enabled: width < 900 });
      events.length = 0;
      await send("Page.navigate", { url: base + path });
      await until("!!document.querySelector('.hwarn[data-machine]') && [...document.querySelectorAll('.hcnt')].some((c) => c.textContent === 'Idle on this machine')", 7000);
      await settle();
      const seen = await run("(() => { const idle = [...document.querySelectorAll('.hcnt')].filter((c) => c.textContent === 'Idle on this machine'); return { line: !!document.querySelector('.hwarn[data-machine]'), n: idle.length, bad: idle.filter((c) => { const line = c.closest('.hgh, .fhd'), o = line.getBoundingClientRect(); return c.scrollWidth > c.clientWidth || [c, ...line.querySelectorAll('.hb, .hplus')].some((e) => { const b = e.getBoundingClientRect(); return b.left < o.left - 0.5 || b.right > o.right + 0.5 || b.top < o.top - 0.5 || b.bottom > o.bottom + 0.5; }); }).length }; })()");
      if (!seen.line || !seen.n || seen.bad) lines.push(what + "line " + seen.line + ", headings that say it " + seen.n + ", cut or pushed out " + seen.bad);
      for (const l of await run("(" + overlaps + ")()")) lines.push(what + l);
      for (const { method, params: p } of events) if (method === "Runtime.exceptionThrown") lines.push(what + "script: " + p.exceptionDetails.exception?.description);
      if (shots) await run("[...document.querySelectorAll('.hcnt')].find((c) => c.textContent === 'Idle on this machine')?.scrollIntoView({ block: 'center' })"); // the picture is of the text it is about
      if (shots) writeFileSync(join(shots, ("machine unread " + width + " " + path).replace(/[^\w]+/g, "-") + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    }
  }

  async function settingsWalk({ seeded, asks, base, send, run, until }) {
    // The dev-loop text of /r/forge for the seeded app's own answers (Home, Start, Track): from the walk's first load, since the server keeps the text for a minute.
    const exec = seeded.A.exec;
    seeded.A.exec = async (cmd, args, opts) => (cmd === "cat" && args[0] === "/x/dev-loop.sh" ? { code: 0, stdout: "loop-text" }
      : cmd === "bash" && args[1] === "loop-text" && opts?.cwd === "/r/forge" ? { code: 0, stdout: "icon: rocket\n" } : exec(cmd, args, opts));
    const open = async (query, ready = "form h1") => {
      await send("Page.navigate", { url: base + "/settings" + query });
      await until("location.search === " + JSON.stringify(query) + " && !!document.querySelector(" + JSON.stringify(ready) + ")");
      const failed = await run(`!document.querySelector("${ready}") || [document.documentElement, document.querySelector(".settings main")].some(e => e.scrollWidth > e.clientWidth) || /muster/i.test(document.body.innerText)`);
      if (failed) lines.push("Settings layout or copy: " + query + " " + await run("document.body.innerText.slice(-100)"));
    };
    const expect = async (expr, message) => {
      await until(expr);
      if (!await run(expr)) lines.push("Settings: " + message + " · " + await run("document.body.innerText.slice(-120)"));
    };
    const save = () => run("document.querySelector('button[type=submit]')?.click()");
    const input = async (label, value) => run(`(() => { const el = document.querySelector('[aria-label="${label}"]'); el.value = ${JSON.stringify(value)}; el.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    for (const width of [390, 1280]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width === 390 });
      await open("?section=home");
      await input("Theme", width === 390 ? "dark" : "light");
      for (const section of ["agents", "github", "folders", "sandbox"]) await open("?section=" + section);
      await expect("document.documentElement.dataset.theme === " + JSON.stringify(width === 390 ? "dark" : "light"), "browser theme");
      for (const tab of ["hooks", "models", "branch", "release"]) {
        await open("?repo=/r/forge&tab=" + tab);
        if (tab === "models") {
          await expect("!!document.querySelector('[aria-label=\"Codex haiku\"] option[value=\"gpt-one\"]')", "model options load");
          await run(`(() => { for (const [name, value] of [["haiku", "gpt-one"], ["opus", "gpt-two"]]) { const el = document.querySelector('[aria-label="Codex ' + name + '"]'); el.value = value; el.dispatchEvent(new Event("change", { bubbles: true })); } })()`);
          await expect("document.querySelector('[aria-label=\"Codex haiku\"]').value === 'gpt-one' && document.querySelector('[aria-label=\"Codex opus\"]').value === 'gpt-two'", "multiple model picks");
        }
      }
      await expect("document.body.innerText.includes('Choose Never')", "release explanation");
      if (shots) writeFileSync(join(shots, "settings-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    }
    seeded.settings.saved = { action: "repo" };
    await open("?repo=/r/forge&tab=models");
    await expect("!!document.querySelector('[aria-label=\"Codex haiku\"] option[value=\"gpt-one\"]')", "edit model options");
    await run(`(() => { for (const [name, value] of [["haiku", "gpt-one"], ["opus", "gpt-two"]]) { const el = document.querySelector('[aria-label="Codex ' + name + '"]'); el.value = value; el.dispatchEvent(new Event("change", { bubbles: true })); } })()`);
    await input("Default harness", "codex");
    await input("Full access opens in", "forge");
    await save();
    await expect("document.body.innerText.includes('Saved on')", "save model edits");
    if (seeded.settings.saved?.values?.["start-harness"] !== "codex" || seeded.settings.saved?.values?.["start-place"] !== "forge") lines.push("Settings: repo defaults lost");
    if (seeded.settings.saved?.values?.["codex-models"] !== "haiku=gpt-one opus=gpt-two") lines.push("Settings: multiple model edits lost");
    seeded.settings.saved = null; // The next repo save exercises a stale version.
    // Notifications: the browser's push is a stand-in, since only Safari has the real one. What it cannot do is said; then on, test and off, at both widths.
    const { identifier: pushes } = await send("Page.addScriptToEvaluateOnNewDocument", { source: `(() => { let sub = null; const one = { toJSON: () => ({ endpoint: "https://web.push.apple.com/a", keys: { p256dh: "p", auth: "a" } }), unsubscribe: async () => { sub = null; return true; } };
      window.pushManager = { getSubscription: async () => sub, subscribe: async (o) => { window.__key = o.applicationServerKey; return (sub = one); } }; Object.defineProperty(window, "Notification", { value: { permission: "default" } }); })()` });
    for (const width of [390, 1280]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width === 390 });
      const row = "document.querySelector('.push')", tap = (text) => run(`[...document.querySelectorAll('.push button')].find((b) => b.textContent === ${JSON.stringify(text)} && !b.disabled)?.click()`);
      const wide = async (what) => { if (await run("document.documentElement.scrollWidth > innerWidth || [...document.querySelectorAll('.push button')].some((b) => b.getBoundingClientRect().height < 24 || b.scrollWidth > b.clientWidth)")) lines.push("Settings: the notifications row does not fit at " + width + ": " + what); };
      seeded.settings.push = null; seeded.settings.pushed = [];
      await open("?section=home", ".push");
      await expect(row + ".textContent.includes('Set up access from other devices first') && " + row + ".querySelector('button').disabled", "notifications without an address");
      seeded.settings.push = { key: "K", origin: "https://mac.example" };
      await open("?section=home", ".push a");
      if (await run(row + ".querySelector('a').getAttribute('href')") !== "https://mac.example/settings?section=home") lines.push("Settings: no way to the Tailscale address");
      seeded.settings.push = { key: "K", origin: base };
      await open("?section=home", ".push button:not(:disabled)");
      await wide("off"); await tap("Turn on");
      await expect(row + ".textContent.includes('On. To answer') && window.__key === 'K'", "notifications on");
      await tap("Send a test");
      await expect("document.body.innerText.includes('Test sent. It can take a few seconds.')", "a test notification");
      await wide("on");
      if (await run("!document.querySelector('form button[type=submit]').disabled")) lines.push("Settings: notifications made the form changed");
      if (shots) writeFileSync(join(shots, "settings-push-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await tap("Turn off");
      await expect(row + ".textContent.includes('Get told when') && !!" + row + ".querySelector('button:not(:disabled)')", "notifications off");
      if (seeded.settings.pushed.join() !== ["on", "test", "off"].map((x) => x + " https://web.push.apple.com/a").join()) lines.push("Settings: notifications sent " + seeded.settings.pushed);
    }
    await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: pushes });
    // The address of a notification: the question is in sight and open, on whichever tab it is; a row on Home opens.
    const lands = async (path, ready) => { // by way of another page: a step to only another hash loads nothing. 12 s: with this many pages in a row the chat can meet the limit of 4 streams (429), and tries again after 5 s
      await open("?section=folders"); await send("Page.navigate", { url: base + path }); await until(ready, 12000); if (!await run(ready)) lines.push("notification: " + path + " does not show its question: " + await run("location.href + ' ' + document.body.innerText.slice(0, 200)")); };
    const seen = (el) => `(() => { const e = ${el}, b = e?.getBoundingClientRect(); return !!b && b.height > 0 && b.top >= 0 && b.top < innerHeight; })()`;
    asks(true);
    for (const width of [390, 1280]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width === 390 });
      for (const tab of ["", "&tab=design"]) for (const id of ["", "nothing"]) await lands("/track?repo=/r/forge&path=/w/feat-x" + tab + "#q-" + id, "!!document.querySelector('.track .chatpane:not(.chatheld) [data-ready=true]') && " + seen("document.querySelector('.track .tpane:not(.chatheld) .tfo[open]')")); // ready: while the chat draws its messages the card leaves the window for a moment
      const key = await (async () => { await lands("/", "!!document.querySelector('[data-row*=c6]')"); return run("document.querySelector('[data-row*=c6]').dataset.row"); })();
      await lands("/#r-" + encodeURIComponent(key), seen("document.querySelector('[data-row*=c6] .hopen')"));
    }
    asks(false);
    await open("?repo=/r/forge");
    await run("document.querySelector('.schoice input').focus()");
    for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: " ", code: "Space", windowsVirtualKeyCode: 32, ...(type === "keyDown" && { text: " " }) });
    await save();
    await expect("!!document.querySelector('[role=alert]')", "stale save");
    await run("document.querySelector('[role=alert] button')?.click()");
    await expect("document.querySelector('h1')?.textContent === 'The saved settings changed'", "compare settings");
    await save();
    await save();
    await expect("document.body.innerText.includes('Saved on')", "save after comparing");
    if (JSON.stringify(seeded.settings.saved?.values) !== '{"tracking":"off"}') lines.push("Settings: tracking changed routing or another setting");
    await iconWalk({ lines, seeded, base, send, run, until, open, expect, save, input });
    await open("?section=folders");
    await input("Branch prefix for GitHub issues", "");
    await save();
    await expect("document.body.innerText.includes('Saved on')", "restore default prefix");
    if (seeded.settings.saved?.values?.branch_prefix !== "muster/") lines.push("Settings: branch prefix did not reset");
    await open("?section=home");
    await input("Local port", "8805");
    await save();
    await save();
    await expect("!!document.querySelector('[role=alert] button')", "compare service changes");
    await run("document.querySelector('[role=alert] button')?.click()");
    await expect("document.querySelector('h1')?.textContent === 'The saved settings changed'", "compare choices");
    await save();
    await save();
    await expect("document.body.innerText.includes('Saved on')", "save after comparing Home settings");
    if (seeded.settings.saved?.service?.port !== 8805) lines.push("Settings: local port lost");
    seeded.settings.first = true;
    await open("?add=found");
    await input("GitHub approver", "pat");
    await input("Terminal multiplexer", "tmux");
    await save();
    for (const i of [1, 2, 0]) await run("document.querySelectorAll('nav a')[" + i + "]?.click()");
    await run("document.querySelector('.setting button')?.click()");
    await expect("document.body.innerText.includes('Set up harbor')", "setup");
    await expect("!!document.querySelector('[aria-label=\"Codex haiku\"] option[value=\"gpt-one\"]')", "setup model options");
    await run(`(() => { const el = document.querySelector('[aria-label="Codex haiku"]'); el.value = "gpt-one"; el.dispatchEvent(new Event("change", { bubbles: true })); })()`);
    await input("Default harness", "pi");
    await input("Full access opens in", "terminal");
    await save();
    await expect("document.body.innerText.includes('Default harness') && document.body.innerText.includes('Full access opens in') && document.body.innerText.includes('pi') && document.body.innerText.includes('Terminal')", "setup defaults preview");
    await expect("document.body.innerText.includes('pat can approve work') && document.body.innerText.includes('haiku=gpt-one') && !document.body.innerText.includes('Use the default →')", "setup summary, model and approver");
    await save();
    await expect("document.body.innerText.includes('Check the approver.')", "approver error");
    await run("document.querySelector('footer button')?.click()");
    await input("GitHub approver", "sam");
    await save();
    await save();
    await expect("!!document.querySelector('[role=alert] button')", "compare changed setup");
    await run("document.querySelector('[role=alert] button')?.click()");
    await expect("document.querySelector('h1')?.textContent === 'The saved settings changed'", "compare choices");
    await save();
    await save();
    await expect("!!document.querySelector('a[href^=\"/start?\"]')", "add repo");
    if (await run("document.querySelector('aside').textContent.includes('Set up')")) lines.push("Settings: added repo still needs setup");
    const saved = seeded.settings.saved;
    if (saved?.multiplexer !== "tmux" || saved.approver_login !== "sam" || saved.values.routing !== "off" || saved.values.tracking !== "on" || saved.values["codex-models"] !== "haiku=gpt-one" || saved.values["start-harness"] !== "pi" || saved.values["start-place"] !== "terminal" || saved.share) lines.push("Settings: first setup choices");
    await run("document.querySelector('a[href^=\"/start?\"]')?.click()");
    await expect("document.querySelector('[data-pick=repo][aria-pressed=true]')?.value === '/r/harbor'", "Start work opens the new repo");
  }

  async function interactions({ seeded, asks, base, png, events, send, run, until, settle }) {
    for (const [width, height] of [[390, 844], [768, 1024], [1024, 768]]) for (const top of [24, 0]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: true });
      await send("Emulation.setSafeAreaInsetsOverride", { insets: { top, bottom: 0, left: 0, right: 0 } });
      for (const [path, selector] of [["/", ".hmain"], ["/track?path=/w/feat-x", ".track"], ["/assistant", ".assistant-page"], ["/settings", ".settings header"]]) {
        await send("Page.navigate", { url: base + path });
        await until("!!document.querySelector(" + JSON.stringify(selector) + ")"); await settle();
        const fault = await run("(() => { const e = document.querySelector(" + JSON.stringify(selector) + "), r = e.getBoundingClientRect(); const rail = document.querySelector('.hrail'), rr = rail?.getBoundingClientRect(); return r.top < " + top + " || r.top > " + top + " + 1 || (rr?.height && Math.abs(rr.top - " + top + ") > 1) || document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight; })()");
        if (fault !== false) lines.push(width + " " + path + ": top inset or viewport overflow (" + top + ")");
      }
    }
    for (const width of [600, 1024]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 700, deviceScaleFactor: 1, mobile: true });
      await send("Emulation.setSafeAreaInsetsOverride", { insets: { top: 24, bottom: 0, left: 0, right: 0 } });
      await send("Page.navigate", { url: base + "/start" }); await until("!!document.querySelector('.wk .whead')"); await settle();
      if (await run("document.querySelector('.wk .whead').getBoundingClientRect().top < 24") !== false) lines.push(width + " start: header under top inset");
    }
    await send("Emulation.setSafeAreaInsetsOverride", { insets: { top: 0, bottom: 0, left: 0, right: 0 } });
    // A phone: opening a row, by a tap (in the middle on the title, where that is no link) and by Enter, near the top, the middle and the end of the first, a middle and the last group, never hides a row of another group.
    await send("Emulation.setTouchEmulationEnabled", { enabled: false }); // the walks press with a mouse and keys
    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
    await send("Page.navigate", { url: base + "/" });
    await until("document.querySelectorAll('.hrow').length > 12");
    const bare = "document.querySelector('[data-row$=bare] .hmore')";
    await run(bare + ".click()");
    await until("!!document.querySelector('.hopen .why')");
    if (await run("document.querySelector('.hopen .acts').offsetTop > document.querySelector('.hopen .why').offsetTop")) lines.push("390: the short summary and Start should share a line");
    await run(bare + ".click()");
    const counts = await run("[...document.querySelectorAll('.hgrp')].map((g) => g.querySelectorAll('.hrow').length).join()"), hold = async (what, key) => { for (const l of await run("(" + groupsHold + ")(" + JSON.stringify(counts) + "," + JSON.stringify(key) + ")")) lines.push("390 " + what + ": " + l); };
    const rowAt = (key) => "document.querySelector(\"[data-row='" + key + "']\")";
    const targets = await run("[...document.querySelectorAll('.hgrp:has(.hrow)')].flatMap((g) => { const l = [...g.querySelectorAll('.hrow:has([data-open])')]; return [l[0], l[l.length >> 1], l.at(-1), g.querySelector(\"[data-row*='t_live']\")].filter(Boolean).map((e) => e.dataset.row); })");
    if (new Set(targets).size < 9) lines.push("390 open: too few rows to open: " + targets.join());
    for (const key of new Set(targets)) for (const how of ["under the heading", "middle", "Enter"]) {
      const what = "open " + key + " (" + how + ")";
      if (how === "Enter") {
        await run("document.activeElement.blur()");
        for (const k of ["Home", ...Array(40).fill("j")]) { if ((await run("document.querySelector('.cur')?.dataset.row")) === key) break; await send("Input.dispatchKeyEvent", { type: "keyDown", key: k, ...(k === "j" ? { text: k } : {}) }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: k }); }
        if (!(await run("!!" + rowAt(key) + ".querySelector('button[data-open][data-do]')"))) continue; // Enter would run its step
        await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", text: "\r", windowsVirtualKeyCode: 13 }); await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", windowsVirtualKeyCode: 13 });
      } else {
        const p = await run("(() => { const l = document.querySelector('.hlist'), r = " + rowAt(key) + "; l.scrollTop += r.getBoundingClientRect().top - l.getBoundingClientRect().top - " + (how === "middle" ? 300 : 24) + "; const b = (" + (how === "middle") + " && r.querySelector('span.htt') || r.querySelector('[data-open]')).getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()");
        for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, ...p, button: "left", clickCount: 1 });
      }
      await until("!!" + rowAt(key) + ".querySelector('.hopen')"); await settle();
      await hold(what, key);
      if (shots) writeFileSync(join(shots, ("groups " + what).replace(/[^\w]+/g, "-") + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      if (how === "middle") for (const l of await run("(() => { const list = document.querySelector('.hlist'), out = [], hold = " + groupsHold + "; for (let y = 0; y <= list.scrollHeight - list.clientHeight; y += 13) { list.scrollTop = y; out.push(...hold(" + JSON.stringify(counts) + ", null)); } return [...new Map(out.map((l) => [l.split(' (scrolled')[0], l])).values()]; })()")) lines.push("390 " + what + ", scrolled: " + l);
      await run(rowAt(key) + ".querySelector('.hmore').click()"); await until("!document.querySelector('.hopen')");
    }
    // A drag that marks the text of a title that is no link is no tap: the row stays closed.
    const text = await run("(() => { const e = document.querySelector(\"[data-row*='t_live'] span.htt\"); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: b.left + 4, y: b.top + 9 }; })()"), drag = (type, by) => send("Input.dispatchMouseEvent", { type, x: text.x + by, y: text.y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1 });
    await drag("mousePressed", 0); await drag("mouseMoved", 40); await drag("mouseMoved", 90); await drag("mouseReleased", 90); await settle();
    if (!(await run("getSelection().toString()"))) lines.push("390 a drag over a title marks no text");
    if (await run("!!document.querySelector('.hopen')")) lines.push("390 a drag that marks the text of a title opens its row");
    await run("getSelection().removeAllRanges()");
    // The same while the row above it is open with its tall part, which closes: also in a browser that does not hold the scroll place by itself.
    const [above, below] = ["run::harbor6:/r/harbor", "run::quarry1:/r/quarry"], openRow = async (key) => { await run(rowAt(key) + ".querySelector('[data-open]').click()"); await until("!!" + rowAt(key) + ".querySelector('.hopen')"); await settle(); };
    for (const anchor of ["auto", "none"]) {
      await run("document.querySelector('.hlist').style.overflowAnchor = '" + anchor + "'");
      await openRow(above); await openRow(below);
      await hold("open " + below + " while " + above + " was open (overflow-anchor " + anchor + ")", below);
      await run(rowAt(below) + ".querySelector('.hmore').click()"); await until("!document.querySelector('.hopen')");
    }
    if (shots) { // the place where the first group ends under its heading
      await run("(() => { const l = document.querySelector('.hlist'), g = document.querySelector('.hgrp'); l.scrollTop += g.getBoundingClientRect().bottom - l.getBoundingClientRect().top - 50; })()"); await settle();
      writeFileSync(join(shots, "groups-end-of-first.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    }
    // No page load: from Home into a track, over its tabs and back, one document the whole way.
    seeded.run.state = "working";
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    events.length = 0;
    await send("Page.navigate", { url: base + "/" });
    await loaded(events);
    const click = (sel, text = "") => run("(() => { const e = [...document.querySelectorAll(" + JSON.stringify(sel) + ")].find((x) => x.textContent.includes(" + JSON.stringify(text) + ")); e?.click(); return !!e; })()");
    const step = async (what, sel, ready) => {
      if (sel[0] === "#repos a") await click(".hrepos");
      if (!(await click(sel[0], sel[1]))) return lines.push("walk: nothing to tap for " + what);
      await until(ready);
      if (!(await run(ready))) lines.push("walk: " + what + " did not draw " + ready);
    };
    await until("!!document.querySelector('.hrow')");
    await run("window.__same = 1");
    // Where the person is: the filter stays over the views, the grouping is in the address, and a track goes back to the list it was opened from.
    const at = (search, more = "true") => "location.pathname + location.search === " + JSON.stringify(search) + " && " + more;
    await step("the repository", ["#repos a", "forge"], at("/?repo=%2Fr%2Fforge", "document.title.endsWith('Home · forge')"));
    await step("Backlog", [".hrail a.hnav", "Backlog"], at("/backlog?repo=%2Fr%2Fforge", "document.querySelectorAll('#bl li').length === 12"));
    await step("Home from the rail", [".hrail a.hnav", "Home"], at("/?repo=%2Fr%2Fforge", "!!document.querySelector('.hrow')"));
    await step("Status", [".hflip a.hfw", "Status"], at("/?repo=%2Fr%2Fforge&group=status", "!!document.querySelector('.hrow.hst')"));
    await run("document.querySelector('.hrail button.hsw').click()");
    const theme = await run("[document.documentElement.dataset.theme, localStorage.getItem('forge.theme'), getComputedStyle(document.body).colorScheme || getComputedStyle(document.documentElement).colorScheme].join()");
    if (!/^(dark|light),\1/.test(theme)) lines.push("walk: the theme switch gave " + theme);
    await run("localStorage.removeItem('forge.theme')");
    await step("the row", ["a.htt[href*='feat-x']"], "!!document.querySelector('.track.peek .tabs')");
    await step("the full page", [".track a[aria-label='Open full page']"], "!!document.querySelector('.track.page .tabs') && !document.querySelector('.hmain')");
    await step("Plan", [".tabs a", "Plan"], "!!document.querySelector('.ttk li')");
    await step("Chat", [".tabs a", "Chat"], "!!document.querySelector('.chat .user')");
    await run("window.__chat = document.querySelector('#chat')");
    await step("Plan again", [".tabs a", "Plan"], "!!document.querySelector('.ttk li')");
    await step("Chat again", [".tabs a", "Chat"], "!!document.querySelector('.chat .user')");
    if (!(await run("document.querySelector('#chat') === window.__chat"))) lines.push("walk: the chat was drawn again after a tab");
    await step("the way back", ["a.tbk", "Home"], at("/?repo=%2Fr%2Fforge&group=status", "!!document.querySelector('.hrow.hst')"));
    if ((await run("window.__same")) !== 1) lines.push("walk: the page loaded again");
    // The peek at each kind of width: beside the list with nothing over it, or, where the list has no room, alone at the same address.
    // A tap at the moment the first draw is in the page, before a frame: the app hears it (#948).
    const { identifier: early } = await send("Page.addScriptToEvaluateOnNewDocument", { source: "new MutationObserver((_, o) => { const b = document.querySelector('button[data-update=open]'); if (b) { o.disconnect(); window.__early = 1; b.click(); } }).observe(document, { childList: true, subtree: true })" });
    await send("Page.navigate", { url: base + "/" });
    await until("!!document.querySelector('.dlg.upd')");
    if (!(await run("window.__early === 1 && !!document.querySelector('.dlg.upd')"))) lines.push("walk: a tap on Update right after the first draw is lost");
    await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: early });
    // The Update box, from the button that is drawn at each width; Escape closes it and the focus goes back.
    for (const width of [1280, 390]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 900 });
      await send("Page.navigate", { url: base + "/" });
      const open = width < 640 ? "document.querySelector('#controls button[data-update=open]')" : "[...document.querySelectorAll('button[data-update=open]')].find((b) => b.offsetParent !== null)";
      if (width < 640) {
        await until("!!document.querySelector('[data-picker=controls]')");
        await run("document.querySelector('[data-picker=controls]').click()");
        const controls = "document.querySelector('#controls')";
        if (!(await run("['a[href=\"/settings\"]','[data-shortcuts]','[data-update=open]','form[action=\"/refresh\"] button','[data-flip=Theme]','.halso a'].every(s => " + controls + ".querySelector(s)?.checkVisibility())"))) lines.push("phone controls: a control is hidden");
        if (!(await run("[..." + controls + ".querySelectorAll('.hfw')].every(b => b.getBoundingClientRect().width >= 44 && b.getBoundingClientRect().height >= 44)"))) lines.push("phone controls: theme target is too small");
        const theme = await run(controls + ".querySelector('[data-theme-to]').dataset.themeTo");
        await run(controls + ".querySelector('[data-theme-to]').click()");
        await until(controls + ".querySelector('[data-flip=Theme] [aria-pressed=true]')?.textContent.toLowerCase() === '" + theme + "'");
        if (!(await run(controls + ".querySelector('[data-flip=Theme] [aria-pressed=true]')?.textContent.toLowerCase() === '" + theme + "'"))) lines.push("phone controls: theme did not change");
        await run(controls + ".querySelector('[data-theme-to]').click()");
        await run(controls + ".querySelector('[data-dismiss]').click()");
        if (!(await run("!document.querySelector('#controls[open]') && document.activeElement === document.querySelector('[data-picker=controls]')"))) lines.push("phone controls: close did not return focus");
        await run("document.querySelector('[data-picker=controls]').click()");
        await send("Emulation.setDeviceMetricsOverride", { width: 320, height: 844, deviceScaleFactor: 1, mobile: true });
        if (!(await run("document.documentElement.scrollWidth <= innerWidth && document.querySelector('#controls').scrollWidth <= document.querySelector('#controls').clientWidth"))) lines.push("phone controls: narrow width overflows");
        await send("Emulation.setDeviceMetricsOverride", { width: 640, height: 844, deviceScaleFactor: 1, mobile: true });
        await until("!document.querySelector('#controls[open]')");
        if (!(await run("!document.querySelector('#controls[open]')"))) lines.push("phone controls: resize did not close the sheet");
        await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: true });
        await run("document.querySelector('[data-picker=controls]').click()");
        await run(controls + ".querySelector('[data-shortcuts]').click()");
        await until("document.querySelector('.shortcuts')?.contains(document.activeElement)");
        for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
        await until("!document.querySelector('.shortcuts') && document.activeElement === document.querySelector('[data-picker=controls]')");
        if (!(await run("document.activeElement === document.querySelector('[data-picker=controls]')"))) lines.push("phone controls: Shortcuts did not return focus");
        await run("document.querySelector('[data-picker=controls]').click()");
      }
      await until("!!" + open);
      await run(open + "?.scrollIntoView({ block: 'center' })");
      await run(open + "?.click()");
      await until("document.querySelector('.dlg.upd')?.contains(document.activeElement) && !!document.querySelector('.dlg [data-update=update]')");
      if (!(await run("!!document.querySelector('.dlg [data-update=update]')"))) lines.push(width + " update: the box is not drawn");
      await until("document.querySelector('.dlg.upd')?.getAnimations().length === 0"); // measure after the box eases in
      for (const l of await run("(" + inPage + ")(" + width + ",'update')")) lines.push(width + " update: " + l);
      if (shots) writeFileSync(join(shots, "update-" + width + "x844.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
      const closed = "!document.querySelector('.dlg') && document.activeElement === " + (width < 640 ? "document.querySelector('[data-picker=controls]')" : open); // the focus comes after the draw
      await until(closed);
      if (!(await run(closed))) lines.push(width + " update: Escape does not close the box and put the focus back on its button");
      if (width < 640) { await run("document.querySelector('[data-picker=controls]').click()"); }
      // A double tap: the second one lands where the box now is, on the shade or on ✕, and leaves it open.
      const at = await run("(({ x, y, width, height }) => [x + width / 2, y + height / 2])(" + open + ".getBoundingClientRect())");
      for (const clickCount of [1, 2]) { for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: at[0], y: at[1], button: "left", clickCount }); await new Promise((r) => setTimeout(r, 90)); }
      if (!(await run("!!document.querySelector('.dlg')"))) lines.push(width + " update: a double tap closes the box again");
    }
    // The list of finished worktrees on Done this week: its ticks, its one box for all, Escape and the focus, and a POST with what is ticked, which keeps the dialog until the answer.
    for (const width of [1280, 390]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 900 });
      await send("Page.navigate", { url: base + "/done" });
      const button = "document.querySelector('button[data-remove-worktrees]')", red = "document.querySelector('.dlg.many button.danger')", box = (i) => "document.querySelectorAll('.dlg.many input[name=track]')[" + i + "]", all = "document.querySelector('.dlg.many [data-all]')";
      const must = async (what, cond) => { await until(cond); if (!(await run(cond))) lines.push(width + " remove: " + what); };
      const escape = async () => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 }); await settle(); };
      const open = async () => { await run(button + "?.click()"); await must("the list opens with 2 ticked lines", "document.querySelectorAll('.dlg.many input[name=track]:checked').length === 2 && " + red + "?.textContent === 'Remove 2 worktrees'"); await until("document.querySelector('.dlg.many').getAnimations().length === 0"); };
      await must("the button is there", "!!" + button);
      await run("document.querySelector('.hdn [data-open]').click()");
      await must("a local Done row opens", "!!document.querySelector('.hdn .hopen .acts button')");
      const detail = await run("(" + detailMeasures + ")('.hdn.hon')"), inset = width < 640 ? 12 : 16;
      if (!detail || Math.abs(detail.left - inset) > 0.5 || Math.abs(detail.right - inset) > 0.5 || !detail.controls.length || detail.controls.some((c) => c.height < 44 || c.left < inset - 0.5 || c.right < inset - 0.5)) lines.push(width + " Done detail: " + JSON.stringify(detail));
      else console.log("Done detail " + width + ": " + JSON.stringify(detail));
      if (shots) writeFileSync(join(shots, "done-local-open-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await open();
      for (const l of await run("(" + inPage + ")(" + width + ",'remove')")) lines.push(width + " remove: " + l);
      if (shots) writeFileSync(join(shots, "remove-" + width + "x844.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await run(box(0) + ".click()");
      await must("one unticked: the red button, the heading and All say so", red + ".textContent === 'Remove 1 worktree' && document.querySelector('.dlg.many h1').textContent === 'Remove 1 worktree?' && " + all + ".indeterminate");
      await run(all + ".click()"); await must("All ticks every line", "document.querySelectorAll('.dlg.many input[name=track]:checked').length === 2");
      await run(all + ".click()"); await must("nothing ticked: the red button is off", red + ".disabled && !document.querySelector('.dlg.many input[name=track]:checked')");
      await escape(); await must("Escape closes it and the focus is on the button again", "!document.querySelector('.dlg') && document.activeElement === " + button);
      await open();
      await run("(() => { const f = window.fetch; window.fetch = (u, o) => (u === '/remove-worktrees' ? new Promise((done) => { window.__posted = [...o.body].filter(([k]) => k === 'track').map(([, v]) => v); window.__removed = () => done(new Response(JSON.stringify({ ok: true }), { headers: { 'content-type': 'application/json' } })); }) : f(u, o)); })()");
      const kept = await run(box(1) + ".value");
      await run(box(0) + ".click()"); await run(box(1) + ".focus()");
      for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Enter", windowsVirtualKeyCode: 13, ...(type === "keyDown" ? { text: "\r" } : {}) });
      await settle(); if (await run("!!window.__removed")) lines.push(width + " remove: Enter on a tick sends the list");
      await run(red + ".click()"); await must("the POST runs", "!!window.__removed");
      if ((await run("JSON.stringify(window.__posted)")) !== JSON.stringify([kept])) lines.push(width + " remove: the POST does not hold exactly the ticked track: " + await run("JSON.stringify(window.__posted)"));
      await must("no tick can change while it runs", "document.querySelectorAll('.dlg.many input:disabled').length === 3");
      await escape(); await must("Escape does not close it while it runs", "!!document.querySelector('.dlg.many') && " + red + ".classList.contains('going')");
      await run("window.__removed()"); await must("it is closed after the answer", "!document.querySelector('.dlg')");
    }
    for (const width of [1650, 1280, 1100, 1099, 390]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width < 900 });
      await send("Page.navigate", { url: base + "/?peek=/w/feat-x&tab=plan" });
      await until("!!document.querySelector('.ttk li')");
      for (const l of await run("(" + ((width) => {
        const out = [], b = (sel) => document.querySelector(sel)?.getBoundingClientRect(), track = b(".track"), list = b(".hmain"), rail = b(".hrail"), beside = width >= 1100;
        if (document.documentElement.scrollWidth > innerWidth) out.push("the page scrolls sideways");
        if (!!list !== beside || !document.querySelector(beside ? ".track.peek" : ".track.page")) out.push("the track is " + document.querySelector(".track")?.className);
        if (beside && (list.right > track.left + 0.5 || rail.right > list.left + 0.5 || Math.round(track.right) !== innerWidth || Math.round(track.width) !== 410 || track.bottom > innerHeight + 0.5 || list.width < 600)) out.push("the rail, the list and the track are not side by side: " + [rail.right, list.left, list.right, track.left, track.right].map(Math.round));
        if (beside && !document.querySelector(".cur")?.dataset.row.includes("c9")) out.push("the row of the open track is not the selected one: " + document.querySelector(".cur")?.dataset.row);
        const on = getComputedStyle(document.querySelector(".tabs .on"));
        if (!parseFloat(on.borderTopLeftRadius) || !document.querySelector(".tabs .on svg")) out.push("the selected destination has no rounded icon");
        if (beside) {
          if (getComputedStyle(document.querySelector(".track")).boxShadow === "none") out.push("the peek has no shadow beside the list");
          for (const sel of [".cur .hph .now", ".tph .now"]) if (!getComputedStyle(document.querySelector(sel)).clipPath.startsWith("polygon")) out.push(sel + " has no chevron");
          const count = document.querySelector(".cur .hpn");
          if (!count.checkVisibility() || count.textContent !== "0/3" || count.scrollWidth > count.clientWidth) out.push("missing List progress: " + count.textContent);
          const widths = [...document.querySelectorAll(".hrow .hact .hb")].map((e) => e.offsetWidth).filter(Boolean);
          if (!widths.length || new Set(widths).size !== 1) out.push("different List action widths: " + widths);
        }
        const tabs = document.querySelector(".tabs"); if (tabs.scrollWidth > tabs.clientWidth) out.push("the tabs do not fit: " + tabs.scrollWidth + " > " + tabs.clientWidth);
        return out;
      }) + ")(" + width + ")")) lines.push(width + " peek: " + l);
      if (width >= 1100) for (const l of await run("(" + overlaps + ")()")) lines.push(width + " peek: " + l);
      if (shots) writeFileSync(join(shots, "peek-" + width + "x844.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    }
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: base + "/" });
    await until("!!document.querySelector('.hrow')");
    seeded.run.reply = true;
    // The peek with keys: Space, j and k, a text that waits, Enter in its box, the arrows of the tabs, Escape.
    const KEYS = { Enter: 13, " ": 32, Escape: 27, End: 35, Home: 36, ArrowLeft: 37, ArrowRight: 39, ArrowDown: 40 }, tap = async (key, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key, code: key === " " ? "Space" : key, windowsVirtualKeyCode: KEYS[key] ?? key.toUpperCase().charCodeAt(0), ...(type === "keyDown" && text ? { text } : {}) }); };
    const sure = async (what, ready) => { await until(ready); if (!(await run(ready))) lines.push("peek: " + what + ": " + (await run("location.search + ' ' + document.querySelector('.cur')?.dataset.row + ' ' + document.querySelector('.ttt')?.textContent"))); };
    const shows = (path, more = "true") => "new URLSearchParams(location.search).get('peek') === " + JSON.stringify(path) + " && " + more, reply = "document.querySelector('.track .tft textarea')", words = "keep these words j";
    const toRow = async (id) => { await tap("Home"); for (let i = 0; i < 20 && !(await run("(document.querySelector('.cur')?.dataset.row ?? '').includes('" + id + "')")); i++) { await tap("j", "j"); await new Promise((r) => setTimeout(r, 30)); } };
    await toRow("c9");
    await tap(" "); await sure("Space opens the selected row", shows("/w/feat-x", "document.querySelector('.track.peek .ttt')?.textContent === 'Feature x' && !!document.querySelector('.track .tabs')"));
    await tap(" "); await sure("a second Space closes", "!location.search && !document.querySelector('.track')");
    await tap(" "); await sure("the tabs", "!!document.querySelector('.track .tabs')");
    await run("[...document.querySelectorAll('.track .tabs a')].find(a => a.textContent === 'Plan').click()");
    await sure("Plan for the reply", "new URLSearchParams(location.search).get('tab') === 'plan' && !!" + reply);
    const alt = await run("!!" + reply); if (!alt) lines.push("peek: no Reply box in the foot of the peek");
    await run(reply + "?.focus()"); await send("Input.insertText", { text: words.slice(0, -1) });
    await tap("j", "j"); await sure("a letter typed in the box is a letter", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words)));
    await tap("Escape"); await sure("Escape leaves the box first", shows("/w/feat-x", "document.activeElement === document.body"));
    await tap("j", "j"); await sure("j takes the peek along", "new URLSearchParams(location.search).get('peek') !== '/w/feat-x' && !!document.querySelector('.track')");
    await tap("k", "k"); await sure("k brings it back with its text", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words)));
    await send("Page.reload"); await sure("a reload keeps the peek, its row and the text", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words) + " && document.querySelector('.cur')?.dataset.row.includes('c9')"));
    await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; } " + reply + ".focus()");
    await tap("Enter", "\r"); await new Promise((r) => setTimeout(r, 200));
    if ((await run("__posts.join() + !!document.querySelector('.hopen, .dlg')")) !== "/replyfalse") lines.push("peek: Enter in the Reply box did more than send it: " + (await run("__posts.join()")));
    await send("Page.reload"); await sure("the text of an answer that never came is there again", shows("/w/feat-x", reply + "?.value === " + JSON.stringify(words)));
    await run("{ const f = " + reply + "; f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('.tabs [aria-selected=true]').focus(); }");
    await tap("ArrowRight"); await sure("the right arrow opens the next tab", shows("/w/feat-x", "document.activeElement.textContent === 'PR' && document.querySelector('.tabs [aria-selected=true]').textContent === 'PR'"));
    await tap("ArrowRight"); await sure("Terminal opens in Peek", "!!document.querySelector('.terminal iframe')");
    await tap("End"); await sure("End opens the last tab", "document.querySelector('.tabs [aria-selected=true]').textContent.startsWith('Terminal')");
    await tap("ArrowRight"); await sure("the right arrow goes round", "document.querySelector('.tabs [aria-selected=true]').textContent === 'Chat' && [...document.querySelectorAll('.tabs a')].filter((a) => a.tabIndex === 0).length === 1");
    // The track goes while it is open: its place says so, and leads back.
    const all = seeded.repos[0].data.worktrees, kept9 = [...all];
    all.splice(all.findIndex((w) => w.path === "/w/feat-x"), 1);
    await seeded.hooks.onChange();
    await sure("a track that is gone says so", shows("/w/feat-x", "!!document.querySelector('.track [data-empty=gone]') && !document.querySelector('.track .tabs')"));
    all.splice(0, all.length, ...kept9);
    await seeded.hooks.onChange(); await send("Page.reload");
    await sure("and it is drawn again when it is back", "!!document.querySelector('.track .tabs')");
    await tap("Escape"); await sure("Escape closes the peek", "!location.search && !document.querySelector('.track') && !!document.querySelector('.hrow')");
    // The person reads in the peek: after a click there the keys that scroll are its own, and the selection stays. j still moves it.
    const go = async (path, ready = "!!document.querySelector('.track .tabs')") => { await send("Page.navigate", { url: base + path }); await sure("open " + path, ready); }, size = async (width, height) => { await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false }); await settle(); }; /* the rail's width is drawn by the script, so a check waits for that frame */
    // The foot of a track: inside Herdr the Reply box and Open agent are on one line; elsewhere Open agent is a link to the chat.
    const replied = seeded.run.reply, send9 = ".tft form[action='/reply'] .round", open9 = ".tft form[action='/focus'] button", foot9 = "/track?repo=/r/forge&path=/w/feat-x&tab=plan";
    seeded.run.reply = true;
    for (const [width, mobile] of [[390, true], [1280, false]]) {
      await send("Emulation.setTouchEmulationEnabled", { enabled: mobile });
      await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile });
      await go(foot9 + "&in=herdr", "!!document.querySelector(" + JSON.stringify(send9) + ") && !!document.querySelector(" + JSON.stringify(open9) + ")");
      const wrong = await run("(() => { const s = document.querySelector(" + JSON.stringify(send9) + ")?.getBoundingClientRect(), o = document.querySelector(" + JSON.stringify(open9) + ")?.getBoundingClientRect(); return [location.search.includes('in=') && 'the address keeps the mark', (!s || !o || o.left < s.right) && 'Open agent is not right of Send', s && o && Math.abs(s.top + s.bottom - o.top - o.bottom) > 4 && 'Open agent is not on the line of Send'].filter(Boolean).join(', '); })()");
      if (wrong) lines.push("foot " + width + ": " + wrong);
      for (const l of await run("(" + inPage + ")(" + width + ",'track plan')")) lines.push("foot " + width + ": " + l);
      if (shots) writeFileSync(join(shots, "track-foot-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await run("sessionStorage.removeItem('forge.herdr')");
      await go(foot9, "[...document.querySelectorAll(\".tft a[href*='tab=chat']\")].some((a) => a.textContent === 'Open agent')");
    }
    // The Chat tab: inside Herdr Open agent stands right of Send in the chat's own box, also over a phone's keyboard; elsewhere it is not drawn.
    const chat9 = "/track?repo=/r/forge&path=/w/feat-x&tab=chat", shown9 = "!!document.querySelector('.toagent')?.checkVisibility()";
    // Open Plan over Chat, then return without losing its draft.
    await size(421, 760); await go(chat9, "!!document.querySelector('.chatbox')");
    await run("document.querySelector('.entry textarea').value = 'A draft kept across sheets'; document.querySelector('.entry textarea').dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('.tabs a[href*=plan]').click()");
    await sure("Plan over Chat", "!!document.querySelector('.t-plan .chatheld') && !!document.querySelector('.tft textarea')");
    await run("document.querySelector('.tft textarea').focus()"); await settle();
    if (!(await run("document.activeElement.matches('.tft textarea') && getComputedStyle(document.activeElement).outlineStyle === 'none' && getComputedStyle(document.activeElement).borderWidth === '0px'"))) lines.push("Plan has a box inside the focused reply field");
    if (await run("document.querySelector('.tft a')?.checkVisibility()")) lines.push("Plan repeats the Chat tab beside Send");
    await run("document.querySelector('.tsheethead a[aria-label=Close]').click()");
    await sure("return to Chat with draft", "document.querySelector('.t-chat .entry textarea')?.value === 'A draft kept across sheets'");
    await run("const keptDraft = document.querySelector('.entry textarea'); keptDraft.value = ''; keptDraft.dispatchEvent(new Event('input', { bubbles: true }))");
    // beside: in the peek, the narrowest box of a wide window. The meta is a terminal chat's longest usual one: the relay of the seed has a short one.
    for (const [width, height, mobile, beside = false] of [[390, 844, true], [360, 639, true], [410, 640, true], [390, 500, true], [1280, 844, false], [1280, 844, false, true]]) {
      await send("Emulation.setTouchEmulationEnabled", { enabled: mobile });
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
      const path9 = beside ? "/?peek=/w/feat-x&tab=chat" : chat9, size9 = width + "x" + height + (beside ? "-peek" : "");
      await go(path9 + "&in=herdr", shown9);
      await run("document.querySelector('#meta').textContent = 'claude · Sonnet 5.6 · terminal · 42% of context'");
      const placeholderOverflow = await run("(" + (() => {
        const field = document.querySelector(".entry textarea"), original = field.placeholder;
        field.placeholder = "Message claude… It reaches the agent when this turn ends.";
        const overflow = field.scrollHeight - field.clientHeight;
        field.placeholder = original;
        return overflow;
      }) + ")()");
      if (placeholderOverflow > 0) lines.push("chat " + size9 + ": the empty message field scrolls by " + placeholderOverflow + " px");
      await settle(); // Open agent and the placeholder can resize the composer after mount.
      if (mobile) for (const fault of await run("(" + (() => {
        const box = (s) => document.querySelector(s).getBoundingClientRect(), label = document.querySelector("#reconnecting");
        const height = box("#log").height, faults = [];
        if (box(".chatmeta").top < box(".shell").bottom || getComputedStyle(document.querySelector(".chatmeta")).textAlign !== "center") faults.push("metadata is not centered below the reply field");
        if (box("#log").bottom < box(".tabs").bottom - 1) faults.push("transcript does not extend behind navigation");
        if (getComputedStyle(document.querySelector(".shell")).backdropFilter === "none") faults.push("reply field has no glass");
        const shell = document.querySelector(".shell"), tabs = document.querySelector(".tabs"), log = document.querySelector("#log");
        if (getComputedStyle(tabs).backdropFilter === "none") faults.push("navigation has no glass");
        if (getComputedStyle(document.querySelector("#meta")).fontSize !== "11px") faults.push("metadata is not 11px");
        const end = document.createElement("div"); end.textContent = "END"; log.append(end); log.scrollTop = log.scrollHeight;
        if (end.getBoundingClientRect().bottom > shell.getBoundingClientRect().top + 1) faults.push("end content is under the controls");
        end.remove();
        label.hidden = false;
        if (box("#log").height !== height || box("#meta").top !== box("#reconnecting").top) faults.push("connection status takes a separate line");
        label.hidden = true;
        return faults;
      }) + ")()")) lines.push("chat " + size9 + ": " + fault);
      const wrong = await run("(() => { const s = document.querySelector('.compose .round').getBoundingClientRect(), o = document.querySelector('.toagent').getBoundingClientRect(), c = document.querySelector('.compose').getBoundingClientRect(), k = document.querySelector('.chatmeta').getBoundingClientRect(), nav = document.querySelector('.track .tabs'), bottom = nav.checkVisibility() ? nav.getBoundingClientRect().top : innerHeight; return [c.right > innerWidth + 0.5 && 'the chat box ends outside the window', k.height > 48 && 'metadata wraps', !" + shown9 + " && 'Open agent is not drawn', o.left < s.right && 'Open agent is not right of Send', o.right > innerWidth + 0.5 && 'Open agent ends outside the window', Math.abs(s.top + s.bottom - o.top - o.bottom) > 4 && 'Open agent is not on the line of Send', Math.abs(c.bottom - bottom) > 1 && 'the chat box overlaps navigation'].filter(Boolean).join(', '); })()");
      if (wrong) lines.push("chat " + size9 + ": " + wrong);
      if (!beside) for (const l of await run("(" + inPage + ")(" + width + ",'track plan chat')")) lines.push("chat " + size9 + ": " + l);
      for (const [button, menu, side] of [["#more", "options", "right"], [".attach", "images", "left"]]) {
        const at = await run("(() => { const b = document.querySelector('" + button + "'), m = document.getElementById('" + menu + "'); b.click(); const x = b.getBoundingClientRect(), y = m.getBoundingClientRect(); m.hidePopover(); return Math.abs(y.bottom - x.top) < 2 && Math.abs(y." + side + " - x." + side + ") < 2 ? '' : [y.left, y.top].map(Math.round).join(); })()");
        if (at) lines.push("chat " + size9 + ": the menu of " + button + " opens at " + at + ", not above its button");
      }
      if (shots) writeFileSync(join(shots, "track-chat-herdr-" + size9 + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; } document.querySelector('.toagent').click()");
      await sure("a tap on the chat's Open agent is held, " + size9, "document.querySelector('.toagent').ariaDisabled === 'true' && __posts.join() === '/focus'");
      await run("sessionStorage.removeItem('forge.herdr')");
      await go(path9, "!!document.querySelector('.chat .user')");
      if (await run(shown9)) lines.push("chat " + size9 + ": Open agent is drawn outside Herdr");
    }
    await send("Emulation.setTouchEmulationEnabled", { enabled: false });
    await size(410, 640);
    await go(chat9, "!!document.querySelector('.items .thought')");
    await run("document.querySelector('.tools summary').click(); window.focusedRow = document.querySelector('.items summary'); focusedRow.click(); focusedRow.focus(); document.querySelector('#log').scrollTop = 10");
    seeded.emit(JSON.stringify({ n: 6, kind: "state", state: "working" }));
    seeded.emit(tool(7, "c", "tool_call_update", "failed"));
    await sure("live activity keeps the nested focus and reading position", "!!document.querySelector('.items .bad') && document.activeElement === focusedRow && focusedRow.parentElement.open && Math.abs(document.querySelector('#log').scrollTop - 10) < 2");
    await sure("working without a draft", "document.querySelector('#stop:enabled').checkVisibility()");
    seeded.emit(JSON.stringify({ n: 8, kind: "said", q: "1-1", text: "A long queued message ".repeat(20), queued: true, images: [png] }));
    await sure("queued message offers Force send", "!!document.querySelector('#queued form[action=\"/chat/force\"] button:enabled')");
    const queueFits = await run("(() => { const row = document.querySelector('.qit'), r = row.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && [...row.querySelectorAll('button')].every(b => { const x = b.getBoundingClientRect(); return x.left >= r.left && x.right <= r.right; }); })()");
    if (!queueFits) lines.push("chat 410x640: queued message or its controls overflow");
    seeded.emit(JSON.stringify({ n: 9, kind: "state", state: "blocked" }));
    await sure("Force send is disabled while blocked", "document.querySelector('#queued form[action=\"/chat/force\"] button:disabled')");
    seeded.emit(JSON.stringify({ n: 10, kind: "state", state: "working" }));
    await sure("Force send resumes", "document.querySelector('#queued form[action=\"/chat/force\"] button:enabled')");
    seeded.emit(JSON.stringify({ n: 11, kind: "unqueued", q: "1-1" }));
    await sure("removed queue item leaves", "!document.querySelector('.qit')");
    await run("document.querySelector('.entry textarea').focus()");
    await tap("Enter", "\r");
    await sure("Enter never stops", "document.querySelector('#stop:enabled').checkVisibility() && !document.querySelector('.pend')");
    await send("Input.insertText", { text: "Long reply ".repeat(100) });
    await sure("a long draft scrolls and restores Send", "document.querySelector('.entry .round:enabled').checkVisibility() && document.querySelector('#stop').hidden && ((field) => field.scrollHeight > 400 && field.scrollHeight > field.clientHeight)(document.querySelector('.entry textarea'))");
    await run("document.querySelector('#more').click();document.querySelector('#stopDraft').focus()");
    seeded.emit(JSON.stringify({ n: 12, kind: "state", state: "idle" }));
    await sure("a disappearing Stop gives focus back", "document.activeElement.id === 'more' && !document.querySelector(':popover-open')");
    await run("const draft = document.querySelector('.entry textarea');draft.value='';draft.dispatchEvent(new Event('input',{bubbles:true})); document.querySelector('.attach').focus();document.querySelector('.attach').click()");
    await sure("picture picker opens", "document.activeElement.id === 'choose'");
    await tap("Escape");
    await sure("Escape returns to the attachment button", "document.activeElement.matches('.attach') && !document.querySelector(':popover-open')");
    if (shots) {
      await sure("idle clears the live tail", "document.querySelector('#live').hidden");
      await run("document.activeElement.blur();document.querySelector('#latest').click()");
      for (const value of ["light", "dark"]) {
        await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value }] });
        writeFileSync(join(shots, "chat-" + value + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      }
      await send("Emulation.setEmulatedMedia", { features: [] });
    }
    seeded.run.reply = replied;
    // The saved chat (every walk before this one sees no saved copy: see the script at the start). A line that draws nothing, each 400 ms, holds the swap back while the copy is looked at.
    {
      const nothing = () => seeded.emit(JSON.stringify({ n: 6, at: 1, kind: "update", update: { sessionUpdate: "session_info_update" } }));
      let holding;
      const hold = async () => { holding = setInterval(nothing, 400); await go(chat9, "!!document.querySelector('.chat[inert] .user')"); };
      // Until the first scroll event after the copy came, the page takes its reader for one at the end, and a picture that loads then scrolls there. No person scrolls that soon, but this walk can, on a slow machine.
      const still = async () => { await until("[...document.querySelectorAll('.chat[inert] img')].every((i) => i.complete)"); await settle(); };
      const swapped = "!document.querySelector('.chat[inert]') && !!document.querySelector('#chat .user')?.checkVisibility() && document.querySelector('#reconnecting').hidden";
      const gap = "(() => { const l = document.querySelector('#log'); return l.scrollHeight - l.scrollTop - l.clientHeight; })()";
      await size(390, 500);
      await run("sessionStorage['walk.saved'] = '1'");
      await go(chat9, "!!document.querySelector('.chat .user')");
      await sure("the seeded chat is higher than its log", "document.querySelector('#log').scrollHeight > document.querySelector('#log').clientHeight");
      await sure("the chat is saved", "caches.open('forge.chats').then((c) => c.keys()).then((k) => k.length === 1)");
      await hold();
      console.log("layout-check: the saved chat shows " + await run("Math.round(performance.now())") + " ms after navigation");
      await sure("the copy has no ids, says that it catches up, and the message box is on", "!document.querySelector('.chat[inert] [id]') && document.querySelector('#reconnecting').textContent === 'Catching up…' && document.querySelector('#reconnecting').checkVisibility() && !document.querySelector('.entry textarea').disabled");
      clearInterval(holding);
      await sure("the fresh chat takes the copy's place, at its end", swapped + " && " + gap + " < 40");
      await hold(); await still();
      await run("document.querySelector('#log').scrollTop = 10"); await settle();
      clearInterval(holding);
      await sure("a reader above the end stays there at the swap", swapped + " && Math.abs(document.querySelector('#log').scrollTop - 10) <= 2");
      await run("sessionStorage.removeItem('walk.saved'); caches.delete('forge.chats')");
    }
    // A very low window keeps the question and composer reachable.
    asks(true);
    for (const height of [260, 500]) {
      await size(844, height); await go("/track?repo=/r/forge&path=/w/feat-x&tab=chat", "!!document.querySelector('.tcd button[value=Merge]')");
      await run("document.querySelector('.track .tfo:not([open]) > summary')?.click()");
      if (!(await run("(() => { const e = document.querySelector('.tcd button[value=Merge]'); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return e.contains(document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2)); })()"))) lines.push("foot 844x" + height + ": the question cannot be answered");
      if (!(await run("!!document.querySelector('.compose')?.checkVisibility()"))) lines.push("foot 844x" + height + ": the composer is missing beside a question");
    }
    asks(false);
    const press1 = async (sel) => { const p = await run("(() => { const b = document.querySelector(" + JSON.stringify(sel) + ").getBoundingClientRect(); return { x: b.left + 4, y: b.top + 4 }; })()"); for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, ...p, button: "left", clickCount: 1 }); };
    await size(1280, 420); await go("/?peek=/w/feat-x&tab=design", "!!document.querySelector('.track .tms + .doc')");
    await run("document.querySelector('.track .tms + .doc').style.minHeight = '1800px'");
    const heading = "document.querySelector('.track .tpane h3').getBoundingClientRect().top", startY = await run(heading);
    for (const y of [260, 150, 0]) {
      await run("document.querySelector('.track .tpane:not(.chatpane)').scrollTop = " + y); await settle();
      if (Math.abs(startY - await run(heading) - y) > 1) lines.push("peek: the heading jumped at " + y + "px");
    }
    await run("document.querySelector('.track .tms + .doc').style.minHeight = ''");
    const top9 = "document.querySelector('.track .tpane:not(.chatpane)').scrollTop", same9 = shows("/w/feat-x", "document.querySelector('.cur').dataset.row.includes('c9')");
    // A key that scrolls, until the scroll has ended (scrollend): scrollTop has its last value some frames before, and Chrome drops a key that comes in between.
    const scrolls = async (key, what, ready) => { await run("window.__end = new Promise((r) => { addEventListener('scrollend', r, { capture: true, once: true }); setTimeout(r, 3000); }); 0"); await tap(...[key].flat()); await sure(what, ready); await run("window.__end.then(() => 0)"); };
    for (const [what, sel] of [["the text", ".track .tpane h3"], ["the header", ".track .ttt"], ["a tab", ".track .tabs .on"]]) {
      await press1(sel); await scrolls("ArrowDown", "ArrowDown after a click on " + what + " scrolls the peek", same9 + " && " + top9 + " > 0");
      await scrolls("Home", "Home scrolls it back", same9 + " && " + top9 + " === 0");
    }
    await press1(".track .tpane h3"); await scrolls([" ", " "], "Space scrolls it and does not close it", same9 + " && " + top9 + " > 0"); // with its character: a key with none scrolls nothing
    await tap("j", "j"); await sure("j leaves the peek's text and moves the selection", "!(" + same9 + ") && document.activeElement === document.body");
    // A text that is typed stays when the window crosses the width of the peek, and back: the reply and the chat's box, in the peek and on the page.
    for (const [path, sel] of [["/?peek=/w/feat-x&tab=plan", ".tft textarea"], ["/?peek=/w/feat-x&tab=chat", ".compose textarea"], ["/track?path=/w/feat-x&tab=plan", ".tft textarea"], ["/track?path=/w/feat-x&tab=chat", ".compose textarea"]]) {
      const box = "document.querySelector('.track " + sel + "')";
      await size(1280, 800); await go(path, "!!" + box);
      await run(box + ".focus()"); await send("Input.insertText", { text: "typed before" });
      for (const width of [900, 1280, 390, 1280]) { await size(width, 800); await sure("typed text after a resize to " + width + ", " + path, "!!document.querySelector('.track." + (width < 1100 || path[1] === "t" ? "page" : "peek") + "') && " + box + "?.value === 'typed before'"); }
      await run("{ const f = " + box + "; f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); }");
    }
    await size(1280, 900); await go("/?view=floor", "!!document.querySelector('.fgo a')");
    await run("document.querySelector('.ftok[data-row*=c9] [data-open]').click()");
    await sure("Floor reply controls align and Send stays round", `(() => {
      const entry = document.querySelector(".fopen .replybox .entry");
      return !!entry && getComputedStyle(entry.querySelector(".round")).borderRadius === "50%" &&
        [...entry.querySelectorAll("button")].every(b => b.offsetWidth === b.offsetHeight && b.offsetHeight === entry.querySelector("textarea").offsetHeight);
    })()`);
    await tap("Escape");
    await sure("Floor release returns to All repos", "new URL(document.querySelector('.fgo a').href).searchParams.get('back') === '/?view=floor'");
    await step("select forge on the Floor", [".floor a.fnm", "forge"], "!!document.querySelector('.fgo a') && new URLSearchParams(location.search).get('repo') === '/r/forge'");
    await sure("Floor release returns to the selected repo", "new URL(document.querySelector('.fgo a').href).searchParams.get('back') === location.pathname + location.search + location.hash");
    // The Floor. Its switch is there from a window of 1100 px, where each of the six columns has 145 px; an open peek takes no room from the Floor, it lies over its right end. The choice stays in the address and in the browser.
    const floorNow = "[+!!document.querySelector('.floor'), +!!document.querySelector('[data-flip=View]'), +!!document.querySelector('[data-flip=Group]'), +!!document.querySelector('.track')].join('')", keysNow = "[...document.querySelectorAll('[data-row]:not(.fopen)')].map((e) => e.dataset.row).sort().join()";
    // whole: the thing is whole inside the list's box, so the peek hides no part of it.
    const whole = (sel) => "(() => { const t = document.querySelector(" + JSON.stringify(sel) + ")?.getBoundingClientRect(), l = document.querySelector('.hlist').getBoundingClientRect(); return !!t && t.left >= l.left && t.right <= l.right; })()", floorWide = "document.querySelector('.floor').getBoundingClientRect().width", wide = {};
    for (const [width, path, want] of [[390, "/?view=floor", "0000"], [1099, "/?view=floor", "0010"], [1100, "/?view=floor", "1100"], [1280, "/?view=floor", "1100"], [1336, "/?view=floor", "1100"], [1650, "/?view=floor", "1100"], [2200, "/?view=floor", "1100"], [1100, "/?view=floor&peek=/w/feat-x", "1101"], [1650, "/?view=floor&peek=/w/feat-x", "1101"], [2200, "/?view=floor&peek=/w/feat-x", "1101"], [1650, "/?view=list", "0110"]]) {
      await size(width, 900); await go(path, "!!document.querySelector('.ftok, .hrow, .track')");
      if (width === 390) { if (await run("!!document.querySelector('.floor, [data-flip=View]')")) lines.push("floor: a phone offers the Floor"); continue; }
      await sure("the Floor, its switch, the Group switch and the peek at " + width + " " + path, floorNow + " === '" + want + "'");
      if (want[0] === "0") continue;
      const narrow = await run("Math.min(...[...document.querySelectorAll('.fcols b')].map((e) => e.getBoundingClientRect().width)) + ((l) => l.offsetWidth - l.clientWidth)(document.querySelector('.hlist')) / 6"); /* a scroll bar that takes room is shared by the six */ if (!(narrow >= 145)) lines.push(width + " floor: a column is " + narrow + " px wide, under 145");
      if (!path.includes("peek")) wide[width] = await run(floorWide);
      else { // before overlaps and inPage, which scroll each token into view and so the list sideways too
        if (await run("getComputedStyle(document.querySelector('.track.peek')).boxShadow === 'none'")) lines.push(width + " Floor: the peek has no shadow");
        await sure("the selected token is beside the peek at " + width, whole(".ftok.cur"));
        const got = await run("[" + floorWide + ", ((l) => l.scrollWidth - l.clientWidth)(document.querySelector('.hlist')), document.documentElement.scrollWidth - innerWidth, ((b) => [b.width, innerWidth - b.right])(document.querySelector('.track.peek').getBoundingClientRect())].flat()"), [floor, scrolls, page, peek, past] = got;
        if (!(Math.abs(floor - wide[width]) <= 1 && scrolls >= 409 && page <= 0 && peek === 410 && past === 0)) lines.push(width + " floor behind the peek: its width, the list's sideways scroll, the page's, the peek's width and its gap to the edge are " + got + "; without the peek the Floor has " + wide[width]);
      }
      for (const l of [...await run("(" + overlaps + ")()"), ...await run("(" + inPage + ")(" + width + ",'floor')")]) lines.push(width + " floor: " + l);
      await run("document.querySelector('.hlist').scrollLeft = 0");
      if (shots) writeFileSync(join(shots, "floor-" + width + (path.includes("peek") ? "-peek" : "") + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    }
    await go("/?view=floor", "!!document.querySelector('.ftok')");
    for (let width = 1100; width <= 2300; width += 60) { await size(width, 900); for (const l of await run("(" + overlaps + ")()")) lines.push(width + " floor: " + l); }
    // A token's plan count or "no phase" is whole or wrapped out of sight, never cut; from 1336 px it is always in sight. "gone": its words stand below its one line.
    for (const width of [1100, 1336]) { await size(width, 900); const bad = await run("[...document.querySelectorAll('.fst .hpn')].filter((e) => e.checkVisibility() && e.textContent).filter((e) => { const r = document.createRange(); r.selectNodeContents(e); const gone = r.getBoundingClientRect().top >= e.getBoundingClientRect().bottom - 1; return gone ? " + (width >= 1336) + " : e.scrollWidth > e.clientWidth; }).map((e) => e.textContent)"); if (bad.length) lines.push(width + " floor: a token's phase is cut or not drawn: " + bad); }
    // Every token as the selected one, with its controls: no text over another. And each Start work off, with its reason, while no place can open an agent.
    for (const width of [1100, 1336, 1440, 1650]) { await size(width, 900); await run("for (const t of document.querySelectorAll('.ftok')) t.classList.add('cur')"); for (const l of await run("(" + overlaps + ")()")) lines.push(width + " floor, selected: " + l);
      if (!await run("[...document.querySelectorAll('.ftok.cur .hpn')].some(e => e.textContent === '0/3' && e.checkVisibility() && e.clientWidth && e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight)")) lines.push(width + " floor: selected token loses its plan count");
      // Its buttons stay inside the token, and from 1336 px each shows its words whole: the Range is the words' own width, to the part of a pixel that scrollWidth rounds away.
      const got = await run("(() => { const all = [...document.querySelectorAll('.ftok')].flatMap((t) => { t.classList.add('cur'); return [...t.querySelectorAll('.hmore, .hact .hb')]; }).filter((e) => e.checkVisibility()), words = all.filter((e) => e.matches('.hb')); return { more: all.filter((e) => e.matches('.hmore')).length, buttons: words.length, out: all.map((e) => { const b = e.getBoundingClientRect(), t = e.closest('.ftok').getBoundingClientRect(); return Math.max(t.left - b.left, b.right - t.right); }).filter((px) => px > 0.5), cut: words.filter((e) => { const r = document.createRange(), s = getComputedStyle(e); r.selectNodeContents(e); return r.getBoundingClientRect().width > e.getBoundingClientRect().width - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - parseFloat(s.borderLeftWidth) - parseFloat(s.borderRightWidth) + 0.05; }).map((e) => e.textContent.trim()) }; })()");
      if (!got.more || !got.buttons) lines.push(width + " floor, selected: measured " + got.more + " chevrons and " + got.buttons + " buttons, so the check of them proves nothing");
      if (got.out.length) lines.push(width + " floor, selected: " + got.out.length + " buttons stick out of their token, by up to " + Math.max(...got.out) + " px");
      if (width >= 1336 && got.cut.length) lines.push(width + " floor, selected: a button's words are cut: " + got.cut.join(", "));
      // Beside its button a status word is whole or wrapped out of sight, never cut to a letter, and never out of sight where it has room.
      const words = await run("[...document.querySelectorAll('.ftok .fst>.hstatus')].filter((e) => e.checkVisibility() && e.textContent).filter((e) => { const r = document.createRange(); r.selectNodeContents(e); const t = r.getBoundingClientRect(), b = e.getBoundingClientRect(); return t.top >= b.bottom - 1 ? t.width <= b.width : t.width > b.width + 0.05; }).map((e) => e.textContent)"); if (words.length) lines.push(width + " floor, selected: a status word is cut, or not drawn with room for it: " + words); }
    // At 1100 px Space on a token of the right-most column that has a track brings it beside the peek, and it stays in sight when the peek closes. The seed's right columns hold no track, so c9 asks for its merge, which puts it in Merge, for the walks that need one.
    asks(true); await seeded.hooks.onChange();
    await size(1100, 900); await go("/?view=floor", "document.querySelector(\".ftok[data-row*='c9']\")?.dataset.column === '4'");
    const farTok = await run("[...document.querySelectorAll('.ftok:has(a.htt)')].sort((a, b) => b.getBoundingClientRect().left - a.getBoundingClientRect().left)[0].dataset.row"), farTokIs = "document.querySelector('.ftok.cur')?.dataset.row === " + JSON.stringify(farTok) + " && " + whole(".ftok.cur");
    await toRow(farTok); await tap(" "); await sure("Space on a token of the right-most column", "!!document.querySelector('.track.peek') && " + farTokIs + " && ((t) => { const b = t.querySelector('.htt').getBoundingClientRect(); return t.contains(document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2)); })(document.querySelector('.ftok.cur'))");
    await tap(" "); await sure("and it is in sight after the peek", "!document.querySelector('.track') && !!document.querySelector('.floor') && " + farTokIs);
    // Back to the first column with h, the peek still open: the list is at its start again, so the head of each line (the repository's name, its counts, its +) is in sight.
    await tap(" "); await sure("the peek again, the list scrolled", "!!document.querySelector('.track.peek') && document.querySelector('.hlist').scrollLeft > 0");
    for (let i = 0; i < 6 && !(await run("document.querySelector('.cur').dataset.column === '0'")); i++) { await tap("h", "h"); await settle(); }
    await sure("h back to the first column beside the peek", "document.querySelector('.cur').dataset.column === '0' && document.querySelector('.hlist').scrollLeft === 0 && " + whole(".fline:has(.ftok.cur) .fhd"));
    await tap(" "); await sure("the peek closes", "!document.querySelector('.track')");
    asks(false); await seeded.hooks.onChange();
    await size(1100, 900); await go("/?view=floor&needs=1&peek=/w/feat-x", "!!document.querySelector('.track.peek') && !!document.querySelector('.ftok')");
    await sure("Needs you stays active beside the peek", "document.querySelector('.hneeds[aria-current]')?.checkVisibility() && " + whole(".hsearch"));
    for (const l of await run("(" + overlaps + ")()")) lines.push("1100 floor, needs, peek: " + l);
    // The panel stays fixed while its pointer follows the open card, including a stack of equal statuses.
    for (const width of [1100, 1650]) {
      await size(width, 900); await go("/?view=floor", "!!document.querySelector('.ftok[data-row*=harbor1] [data-open]')");
      let previous;
      for (const id of ["harbor1", "harbor2"]) {
        await run("document.querySelector('.ftok[data-row*=" + id + "] [data-open]').click()"); await until("document.querySelector('.fopen')?.dataset.row.includes('" + id + "')"); await settle();
        const panel = await run(`(() => {
          const token = document.querySelector('.ftok.fon'), cell = token.closest('.fcell'), panel = document.querySelector('.fpanel'), open = document.querySelector('.fopen');
          if (!panel) return null;
          const t = token.getBoundingClientRect(), c = cell.getBoundingClientRect(), p = panel.getBoundingClientRect(), o = open.getBoundingClientRect(), arrow = getComputedStyle(cell, '::after'), style = getComputedStyle(panel);
          return { left: o.left, right: o.right, pointer: arrow.content !== 'none' && arrow.backgroundColor === style.borderTopColor && Math.abs(c.left + parseFloat(arrow.left) - (t.left + t.right) / 2) < 1 && Math.abs(c.bottom - p.top) < 1, tint: style.backgroundColor === getComputedStyle(token).backgroundColor, border: getComputedStyle(token).boxShadow.includes(style.borderTopColor) };
        })()`);
        if (!panel || !panel.pointer || !panel.tint || !panel.border || (previous && (Math.abs(panel.left - previous.left) > 1 || Math.abs(panel.right - previous.right) > 1))) lines.push(width + " floor: panel, pointer or status does not match " + id + ": " + JSON.stringify(panel));
        previous = panel;
      }
      // Probe a different status and the last column without changing the seeded data.
      await run("{ const t = document.querySelector('.ftok.fon'), line = t.closest('.fline'); t.classList.remove('g-needs'); t.classList.add('g-work'); line.insertBefore(t.closest('.fcell'), line.querySelector('.fpanel')); }");
      for (const theme of ["light", "dark"]) {
        await run("document.documentElement.dataset.theme = '" + theme + "'");
        const at = await run("(() => { const t = document.querySelector('.ftok.fon'); t.scrollIntoView({ block: 'center' }); const b = t.getBoundingClientRect(); return { x: (b.left + b.right) / 2, y: (b.top + b.bottom) / 2 }; })()");
        await send("Input.dispatchMouseEvent", { type: "mouseMoved", ...at });
        const ok = await run(`(() => { const t = document.querySelector('.ftok.fon'), c = t.closest('.fcell'), p = document.querySelector('.fpanel'), a = getComputedStyle(c, '::after'), b = t.getBoundingClientRect(), cs = getComputedStyle(t), ps = getComputedStyle(p); return Math.abs(c.getBoundingClientRect().left + parseFloat(a.left) - (b.left + b.right) / 2) < 1 && cs.backgroundColor === ps.backgroundColor && cs.boxShadow.includes(ps.borderTopColor); })()`);
        if (!ok) lines.push(width + " floor: last column or work tint under " + theme + " hover");
      }
      await run("delete document.documentElement.dataset.theme");
    }
    // The open part of a token, beside the peek: inside the part of the list that is in sight, with the list at its start and at its end. c6 stands in the first column, so at 1100 px its open part has the whole list to fill.
    await size(1100, 900); await go("/?view=floor&peek=/w/feat-x", "!!document.querySelector(\".ftok[data-row*='c6'] [data-open]\")"); await run("document.querySelector(\".ftok[data-row*='c6'] [data-open]\").click()"); await until("!!document.querySelector('.fopen')"); await settle();
    for (const at of [0, 410]) { await run("document.querySelector('.hlist').scrollLeft = " + at); await sure("the open part beside the peek, the list at " + at, whole(".fopen")); }
    for (const how of ["terminal", "forge"]) seeded.down.add(how);
    await go("/?view=floor", "!!document.querySelector('.fhd .hplus:disabled')"); for (const l of await run("(" + inPage + ")(1650,'floor')")) lines.push("floor, no place: " + l);
    seeded.down.clear();
    // The approved mockup's own tracks: its map is 740 px high at 1650 px when no window stretches it. Ours is at most 15% higher, and the five repositories stand in a window of 900 px with no scroll.
    const mine = [seeded.repos, seeded.files.runs, seeded.files.requests, seeded.files.problems].map((l) => [l, [...l]]), rel1 = seeded.files.requests.find((r) => r.id === "rel1");
    for (const [l] of mine) l.length = 0;
    for (const n of ["forge", "RC-Data-Tools", "radicalcandorai", "radicalcandorwebsite", "hermes-rc-engineering-intake"]) seeded.repos.push({ root: "/r/" + n, on: null, error: null, data: { ...emptyData(), nwo: "o/" + n, repoUrl: "https://github.com/o/" + n, worktrees: [{ path: "/r/" + n, branch: "main", main: true }] } });
    const ASK = { runState: "asking", actor: "human", phase: "build", ask: { id: "a1", questions: [{ text: "Which one?", options: ["One", "Two"] }] } }, SHUT = { kind: "sandboxed", lockedIn: true, actor: "engine" };
    for (const [i, [n, title, why, over, done, total]] of [["forge", "Home redesign", "Drawing three directions", { phase: "brainstorm" }], ["forge", "tmux pairs", "Writing the close guard", { ...SHUT, step: "coder" }, 4, 7], ["forge", "Agent restart when idle", "3 reviewers still running", { phase: "review", runState: "wrapping", actor: "nobody" }, 5, 5], ["forge", "Stop button says why it is off", "Checks passed, reviewed", { phase: "review", runState: "ready", actor: "human" }, 3, 3], ["forge", "Release 2 changes to production", "", { state: "waiting", runState: "merged", actor: "human" }],
      ["RC-Data-Tools", "Weekly notes race", "Asks how to handle two saves at once", ASK, 2, 4], ["RC-Data-Tools", "Inbound never engaged", "bq query --dry_run", ASK, 1, 2], ["RC-Data-Tools", "Apollo newest first", "Sorting the import by date", { phase: "build" }, 1, 3], ["radicalcandorai", "December dependency updates", "Sorting 14 updates by risk", { ...SHUT, step: "planner" }], ["radicalcandorai", "Coach memory", "Tests failed 3 times on task 2", { ...SHUT, state: "blocked", blocked: true, actor: "human", step: "coder" }, 2, 6], ["radicalcandorwebsite", "Pricing call to action", "Ready for your review", { phase: "review", runState: "waiting", actor: "human" }, 2, 2]].entries())
      seeded.files.runs.push({ card: "m" + i, backend: "files", kind: "full-access", state: "working", runState: "working", actor: "session", title, why, repo: "o/" + n, clone: "/r/" + n, branch: "feat/m" + i, base: "main", ...(total ? { tasks: { done, total } } : {}), ...over });
    seeded.files.requests.push({ ...rel1, run_card: "m4" }, { ...mine[2][1].find((r) => r.id === "rq1"), id: "m3", run_card: "m3" });
    await size(1650, 300); await go("/?view=floor", "document.querySelectorAll('.ftok').length === 11 && document.querySelectorAll('.fline').length === 5");
    const high = await run("Math.round(document.querySelector('.floor').getBoundingClientRect().height)"); if (!(high <= 740 * 1.15)) lines.push("floor: the mockup's tracks take " + high + " px, over " + Math.round(740 * 1.15));
    await size(1650, 900); if (await run("(({ scrollHeight: a, clientHeight: b }) => a > b)(document.querySelector('.hlist'))")) lines.push("floor: five repositories do not fit in 1650 x 900");
    if (shots) writeFileSync(join(shots, "floor-mockup-1650.png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    // The first switch of the view, from an address that names none and with no row selected: the same row is the selected one, and one Back leads to the list again.
    await size(1650, 900); await run("sessionStorage.removeItem('forge.cur')"); await go("/", "!!document.querySelector('.hrow.cur')");
    const first = await run("document.querySelector('.cur').dataset.row"), firstIs = "document.querySelector('.cur')?.dataset.row === " + JSON.stringify(first);
    await run("document.querySelector('[data-flip=View] a.hfw[href]').click()"); await sure("the first switch keeps the selected row", "!!document.querySelector('.floor') && " + firstIs);
    if (await run("document.querySelector('.ftok').dataset.row === " + JSON.stringify(first))) lines.push("floor: the first token is the list's first row, so the walk of the selected row proves nothing");
    await run("history.back()"); await sure("one Back after the first switch leads to the list", "location.search === '?view=list' && !!document.querySelector('.hrow') && !document.querySelector('.floor') && " + firstIs);
    await run("history.forward()"); await sure("and Forward to the Floor", "location.search === '?view=floor' && !!document.querySelector('.floor') && " + firstIs);
    for (const [l, was] of mine) l.splice(0, l.length, ...was);
    await run("localStorage.removeItem('forge.view')"); await go("/", "!!document.querySelector('.hrow')");
    const listed = await run(keysNow), drawnAs = (view, more = "true") => "new URLSearchParams(location.search).get('view') === '" + view + "' && !!document.querySelector('.floor') === " + (view === "floor") + " && " + more;
    await step("Floor", ["[data-flip=View] a.hfw", "Floor"], drawnAs("floor", keysNow + " === " + JSON.stringify(listed))); // the same tracks in both
    await go("/?view=floor&needs=1", "!!document.querySelector('.ftok')"); await sure("only what needs me, on the Floor", drawnAs("floor", "document.querySelectorAll('.ftok').length > 0 && [...document.querySelectorAll('.ftok')].every((t) => t.matches('.g-needs, .g-stuck'))"));
    await step("all again", [".hneeds"], keysNow + " === " + JSON.stringify(listed));
    await size(1099, 900); await sure("the Floor with no room is the list", "!!document.querySelector('.hrow') && !document.querySelector('.floor, [data-flip=View]') && location.search === '?view=floor'");
    await size(1650, 900); await sure("and comes back with its room", drawnAs("floor"));
    await go("/", drawnAs("floor")); await sure("an address that names no view takes the last choice and says so", drawnAs("floor"));
    await step("the logo on Home leaves no second entry for Back", ["a.hlogo"], drawnAs("floor", "navigation.currentEntry.key === " + JSON.stringify(await run("navigation.currentEntry.key"))));
    await step("a repo on the Floor", [".floor a.fnm", "forge"], drawnAs("floor", "document.querySelectorAll('.fline').length === 1 && location.search.includes('repo=')"));
    await step("a repo where nobody works", ["#repos a", "second-repository"], drawnAs("floor", `document.querySelectorAll('.fline').length === 1 && !!document.querySelector('.fidle .hb[aria-label="Start work in second-repository"]') && !!document.querySelector('[data-flip=View]')`));
    await step("All repos", ["#repos a", "All repos"], drawnAs("floor", "document.querySelectorAll('.fline').length >= 2 && !!document.querySelector('.fidle .hb')"));
    // From the Backlog to the Floor no list and Floor take each other's place: with no row selected, the Backlog's marked row is not stored as the selected one.
    await run("sessionStorage.removeItem('forge.cur')"); await go("/", drawnAs("floor"));
    await step("the Backlog before any row is selected", [".hrail a.hnav", "Backlog"], "!!document.querySelector('[data-row].cur') && !document.querySelector('.floor')");
    const bl = await run("document.querySelector('.cur').dataset.row");
    await step("Home after the Backlog", [".hrail a.hnav", "Home"], drawnAs("floor", "!!document.querySelector('.ftok.cur') && sessionStorage['forge.cur'] !== " + JSON.stringify(bl)));
    // Its keys are the list's, with h and l between the columns; Space opens the peek, and the Floor is there again after it.
    const curAt = "(({ line, column, row }) => ({ line: +line, column: +column, row }))(document.querySelector('.cur').dataset)";
    await tap("Home"); const from = await run(curAt); await tap("l", "l"); const right = await run(curAt); await tap("h", "h"); const again = await run(curAt);
    if (!(right.column > from.column && again.column < right.column)) lines.push("floor: l and h go " + [from, right, again].map((x) => x.line + "/" + x.column).join(" -> "));
    await tap("End"); const end = await run(curAt); await tap("k", "k"); const before = await run(curAt); if (before.row === end.row || before.line * 6 + before.column > end.line * 6 + end.column) lines.push("floor: k does not go back in reading order");
    await toRow("c9"); await tap(" "); await sure("Space on the Floor", floorNow + " === '1101' && new URLSearchParams(location.search).get('peek') === '/w/feat-x' && location.search.includes('view=floor')");
    await tap(" "); await sure("the Floor after the peek, with its row", drawnAs("floor", "document.querySelector('.ftok.cur')?.dataset.row.includes('c9')"));
    // A text in the open part of a token is the row's: it is there in the list, on the Floor and after each width.
    // A finger on a token at rest, where its button would be: it opens the track, and presses nothing that nobody saw.
    asks(true); await seeded.hooks.onChange(); await send("Emulation.setTouchEmulationEnabled", { enabled: true });
    for (const dx of [60, 40, 14]) { // from the edge: the button, its end and the chevron
      await go("/?view=floor", "document.querySelector(\".ftok[data-row*='c9'] [data-do]\")?.textContent === 'Merge'"); await toRow("c6");
      await run("window.__sent = 0; addEventListener('submit', (e) => { __sent++; e.preventDefault(); e.stopImmediatePropagation(); }, true)");
      const p = await run("(() => { const b = document.querySelector(\".ftok[data-row*='c9']\").getBoundingClientRect(); return { x: b.right - " + dx + ", y: b.top + 15 }; })()");
      await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [p] }); await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      await sure("a finger on a token at rest, " + dx + " px from its edge", "!!document.querySelector('.track') && !document.querySelector('.hopen') && !__sent");
    }
    await go("/?view=floor", "!!document.querySelector('.ftok')"); await toRow("c9");
    const small = await run("[...document.querySelectorAll('.ftok.cur :is(.hact .hb, .hmore)')].map((b) => b.getBoundingClientRect()).map((b) => Math.round(b.width) + 'x' + Math.round(b.height)).filter((s) => +s.split('x')[0] < 28 || +s.split('x')[1] < 36)");
    if (small.length) lines.push("floor: a control of a token is too small for a finger: " + small);
    asks(false); await seeded.hooks.onChange(); await send("Emulation.setTouchEmulationEnabled", { enabled: false }); await go("/?view=floor", "!!document.querySelector('.ftok')");
    // The selected token shows its button, and Enter presses it. A pointer over another one shows its own, and a click there opens it.
    await toRow("c1"); await sure("the selected token shows its button", "document.querySelector('.ftok.cur [data-do]')?.textContent === 'Merge' && document.querySelector('.ftok.cur [data-do]').checkVisibility({ opacityProperty: true })");
    await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; }");
    await tap("Enter", "\r"); await sure("Enter on the selected token", "__posts.join() === '/answer'"); await go("/?view=floor", "!!document.querySelector('.ftok')");
    // The second click of a double click on a title: the peek may stand there now, with its button under the pointer. It presses nothing.
    asks(true); seeded.run.phase = "merge"; await seeded.hooks.onChange(); await go("/?view=floor", "document.querySelector(\".ftok[data-row*='c9'] [data-do]\")?.textContent === 'Merge'"); await size(1650, 900);
    await run("window.__sent = 0; addEventListener('submit', (e) => { __sent++; e.preventDefault(); e.stopImmediatePropagation(); }, true)");
    const mid = (sel) => run("(() => { const b = document.querySelector(" + JSON.stringify(sel) + ").getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()"), clickAt = async (p, clickCount) => { for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, ...p, button: "left", clickCount }); };
    await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') __posts.push(u); return f(u, o); }; }");
    const p = await mid(".ftok[data-row*='c9'] .htt");
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", ...p });
    if ((await mid(".ftok[data-row*='c9'] .htt")).y !== p.y) lines.push("floor: revealing the action moved the title under the pointer");
    const peekInPlace = "document.querySelector('.track.peek')?.getBoundingClientRect().right <= innerWidth && !!document.querySelector('.floor')";
    await clickAt(p, 1); await sure("a click on a title of the Floor", peekInPlace);
    if (!(await run("!!document.elementFromPoint(" + p.x + ", " + p.y + ").closest('.track')"))) lines.push("floor: the peek does not stand where the title was, so the walk of the second click proves nothing");
    const submit = ".track form button:not(:disabled)"; await sure("a button of the peek that submits", "!!document.querySelector('" + submit + "')?.checkVisibility()");
    const q = await mid(submit); await clickAt(q, 2); if (await run("__sent || __posts.length || !location.search.includes('peek=')")) lines.push("floor: the second click of a double click presses the button that came under it");
    await clickAt(q, 1); await sure("a click of its own presses it", "__sent === 1");
    // The same for a choice of a request, whose label is no button: the second click of a double click on a title does not pick it.
    await go("/?view=floor", "!!document.querySelector('.ftok')"); await clickAt(await mid(".ftok[data-row*='c9'] .htt"), 1); await sure("the peek, for the label", peekInPlace);
    await run("document.querySelector('.track').insertAdjacentHTML('afterbegin', '<label id=probe style=\\'display:block\\'><input type=radio> A choice</label>')");
    const at4 = await mid("#probe"); await clickAt(at4, 2); if (await run("document.querySelector('#probe input').checked")) lines.push("floor: the second click of a double click picks the choice that came under it");
    await clickAt(at4, 1); await sure("a click of its own picks it", "document.querySelector('#probe input').checked"); asks(false); seeded.run.phase = "build"; await seeded.hooks.onChange(); await go("/?view=floor", "!!document.querySelector('.ftok')");
    const spot6 = (sel) => run("(() => { const e = document.querySelector(\".ftok[data-row*='c6']" + sel + "\"); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return { x: (b.left + b.right) / 2, y: (b.top + b.bottom) / 2 }; })()"), point = async (type, p) => send("Input.dispatchMouseEvent", { type, ...p, ...(type === "mouseMoved" ? {} : { button: "left", clickCount: 1 }) });
    if (await run("matchMedia('(hover:hover) and (not (any-pointer:coarse))').matches")) { await point("mouseMoved", await spot6("")); const opener6 = await spot6(" [data-open]"); for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await point(type, opener6); }
    else await run("document.querySelector(\".ftok[data-row*='c6'] [data-open]\").click()"); // a machine with no mouse
    await sure("the open part of a token", "!!document.querySelector('.fopen .hopen') && document.querySelector('.ftok.cur')?.dataset.row.includes('c6')");
    await run("document.querySelector('.hopen [name=q1]').focus()"); await send("Input.insertText", { text: "typed on the floor" }); await tap("Escape");
    const kept6 = "document.querySelector('.hopen [name=q1]')?.value === 'typed on the floor' && document.querySelector('.cur')?.dataset.row.includes('c6')";
    await tap("f", "f"); await sure("f is the switch, and the text is in the list's row", drawnAs("list", "!!document.querySelector('.hrow .hopen') && " + kept6));
    await tap("f", "f"); await sure("and on the Floor again", drawnAs("floor", kept6));
    // While the person types, the swap at a resize gives the field the focus again, at the same place in the text.
    await run("{ const f = document.querySelector('.hopen [name=q1]'); f.focus(); f.setSelectionRange(3, 8); }");
    for (const width of [1099, 1650]) { await size(width, 900); await sure("and at " + width + ", with the focus and the caret", (width === 1650 ? "" : "!") + "document.querySelector('.floor') && " + kept6 + " && ((f) => f.name === 'q1' && f.selectionStart === 3 && f.selectionEnd === 8)(document.activeElement)"); }
    await run("{ const f = document.querySelector('.hopen [name=q1]'); f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); f.focus(); }");
    await tap("Escape"); await tap("Escape"); await sure("Escape closes the open part, and the focus is on its token", "!document.querySelector('.hopen') && !!document.activeElement.closest('.ftok')?.dataset.row.includes('c6')");
    await run("localStorage.removeItem('forge.view')"); await size(1280, 800);
    // The rail's button: icons only or full. The choice stays in the browser; a track beside the list, or the Floor, with no room for the full rail forces icons.
    const railIs = (px, more = "true") => "Math.round(document.querySelector('.hrail')?.getBoundingClientRect().width) === " + px + " && " + more, hrb = ".hrail button.hrb", forced = hrb + "[disabled][title='No room for the full rail at this width']";
    const pressRail = () => run("document.querySelector('.hrail button.hrb').click()"), snapRail = async (name) => { if (shots) writeFileSync(join(shots, name), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64")); };
    await size(1650, 900); await go("/", "!!document.querySelector('.hrow')"); await sure("the full rail at 1650", railIs(232)); await snapRail("rail-full-1650.png");
    await pressRail(); await sure("the button makes the rail icons only", railIs(56, "localStorage['forge.rail'] === 'slim' && !!document.querySelector('.hm.slim') && [...document.querySelectorAll('.halso a')].some((a) => a.checkVisibility())"));
    await go("/", "!!document.querySelector('.hrow')"); await sure("icons only after a load", railIs(56)); await snapRail("rail-slim-1650.png");
    for (const l of await run("(" + overlaps + ")()")) lines.push("1650 slim rail: " + l);
    await pressRail(); await go("/backlog", "!!document.querySelector('#bl li')");
    for (const [from, to] of [[232, 56], [56, 232]]) { // a real double click: the rail changes its width at the first, so a link comes under the second
      await sure("the rail before a double click", railIs(from)); const b = await mid(hrb);
      for (const n of [1, 2]) { await clickAt(b, n); await settle(); }
      await sure("a double click on the rail's button at " + from + " presses it once and nothing else", railIs(to, "location.pathname + location.search === '/backlog'"));
    }
    await pressRail(); await go("/track?path=/w/feat-x"); await sure("a track alone with icons only", railIs(56, "!!document.querySelector('" + hrb + "')"));
    await pressRail(); await sure("and its full rail", railIs(232)); await go("/", "!!document.querySelector('.hrow')");
    for (const [width, path, ready, px] of [[1280, "/?view=floor", ".ftok", 56], [1512, "/?view=floor", ".ftok", 232], [1100, "/?peek=/w/feat-x", ".track.peek", 56], [1280, "/?peek=/w/feat-x", ".track.peek", 232]]) {
      await size(width, 900); await go(path, "!!document.querySelector('" + ready + "')");
      await sure("the rail at " + width + " " + path, railIs(px, px === 56 ? "!!document.querySelector(\"" + forced + "\")" : "!document.querySelector('" + hrb + "').disabled"));
    }
    for (const [width, height] of [[820, 900], [390, 844]]) { await size(width, height); await go("/", "!!document.querySelector('.hrow')"); if (await run("!!document.querySelector('.hrb')?.checkVisibility()")) lines.push("walk: the rail's button is drawn at " + width); }
    await size(1650, 900); await send("Emulation.setTouchEmulationEnabled", { enabled: true }); await go("/", "!!document.querySelector('.hrow')");
    const finger = await run("Math.round(document.querySelector('.hrail button.hrb').getBoundingClientRect().height)"); if (!(finger >= 36)) lines.push("walk: the rail's button is " + finger + " px high for a finger");
    await send("Emulation.setTouchEmulationEnabled", { enabled: false }); await run("localStorage.removeItem('forge.rail')"); await size(1280, 800); await go("/?view=list", "!!document.querySelector('.hrow')"); await run("localStorage.removeItem('forge.view')");
    // Motion: a track that comes to need the person goes to its new place; the end is the same with and without motion, and only transform and opacity move.
    const looked = "((e) => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round).join() + ' ' + getComputedStyle(e).color; })";
    const seenNow = "(() => { window.__runs = []; window.__ghosts = []; const f = Element.prototype.animate; if (!f.__ours) { Element.prototype.animate = function (frames, o) { __runs.push({ id: o.id, ms: o.duration, row: this.dataset?.row ?? null, empty: this.matches('.ghost.track:not(:has(.tabs))'), css: [...new Set(frames.flatMap(Object.keys))].join() }); const a = f.call(this, frames, o); if (o.id === 'ghost') __ghosts.push(" + looked + "(this)); return a; }; Element.prototype.animate.__ours = true; } window.__first = document.getAnimations().filter((a) => a.id).length; })()";
    const spots = "JSON.stringify([...document.querySelectorAll('.hrow, .ftok')].map((e) => { const b = e.getBoundingClientRect(); return [e.dataset.row, Math.round(b.left), Math.round(b.top)]; }))", ends = {};
    for (const view of ["list", "floor"]) for (const reduced of [false, true]) {
      await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }] });
      const name = view + (reduced ? ", reduced motion" : "");
      await size(1650, 900); await go("/?view=" + view, "!!document.querySelector('[data-row*=c9]')"); await run(seenNow);
      if (await run("window.__first")) lines.push("motion: something moves on the first draw: " + name);
      const spot = "getComputedStyle(document.querySelector('[data-row*=c9]')).transform";
      await run("window.__styles = []; (function t() { window.__styles.push(" + spot + "); if (__styles.length < 60) requestAnimationFrame(t); })()");
      seeded.run.activity.tools[23] = 0; seeded.run.activity.waiting[23] = 0; await seeded.hooks.onChange(); await new Promise((r) => setTimeout(r, 300));
      const column = "document.querySelector('[data-row*=c9]').dataset.column", from9 = await run(column);
      asks(true); seeded.run.activity.tools[23] = 6; await seeded.hooks.onChange();
      await sure("the track needs the person, " + name, "document.querySelector('[data-row*=c9]').matches('.g-needs')");
      const to9 = await run(column); if (view === "floor" && (from9 !== "2" || to9 !== "4")) lines.push("motion: the token went from column " + from9 + " to " + to9 + ", not from Build to Merge");
      await until("!document.querySelector('.ghost') && document.getAnimations().every((a) => !a.id)"); await until("__styles.length >= 60"); // a ghost goes when its motion is over, a moment after
      const ran = await run("__runs"), moved = await run("__styles.some((s) => s !== 'none')"), ids = [...new Set(ran.map((r) => r.id))];
      if (reduced ? ran.length || moved : !moved || !["move", "icon", ...(view === "list" ? ["grow"] : [])] /* a token has no strip */.every((x) => ids.includes(x))) lines.push("motion: " + name + ": " + (moved ? "the row moved" : "the row did not move") + ", ran: " + ids);
      for (const r of ran) if (r.ms >= 250 || !/^(transform|opacity|transform,opacity)$/.test(r.css)) lines.push("motion: " + r.id + " takes " + r.ms + " ms and changes " + r.css);
      if ((await run(spot)) !== "none" || (await run("!!document.querySelector('.ghost')"))) lines.push("motion: something is left over: " + name);
      ends[view] ??= await run(spots); if (ends[view] !== (await run(spots))) lines.push("motion: another end with reduced motion: " + view);
      await go("/?view=" + view, "!!document.querySelector('[data-row*=c9]')"); if (ends[view] !== (await run(spots))) lines.push("motion: the end is not what a reload draws: " + view);
      // The ghost of the old icon starts as that icon was: its place, size and colour, which the row's CSS set. On a phone the list's icon has a margin too.
      if (!reduced) for (const [w, h] of view === "list" ? [[1650, 900], [390, 844]] : [[1650, 900]]) {
        asks(true); await seeded.hooks.onChange();
        await size(w, h); await go("/?view=" + view, "!!document.querySelector('[data-row*=c9].g-needs .hgl')"); await run(seenNow);
        const icon = await run(looked + "(document.querySelector('[data-row*=c9] .hgl'))");
        asks(false); seeded.run.activity.waiting[23] = 300; await seeded.hooks.onChange();
        await sure("the old icon is drawn once more, " + view + " at " + w, "__ghosts.length > 0");
        const ghosts = await run("__ghosts"); if (!ghosts.includes(icon)) lines.push("motion: the ghost of " + view + " at " + w + " is " + ghosts.join(" / ") + ", the icon was " + icon);
        await until("!document.querySelector('.ghost')");
      }
      asks(false); seeded.run.activity.waiting[23] = 300; await seeded.hooks.onChange();
    }
    // What opens eases in, what closes slides out, the working lamp glows; and not one of them with reduced motion.
    for (const reduced of [false, true]) {
      await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }] });
      const runs = async (what, id) => { await new Promise((r) => setTimeout(r, 60)); const ids = await run("__runs.splice(0).map((r) => r.id + (r.ms < 250 ? '' : ' too long')).join()"); if (ids !== (reduced ? "" : id)) lines.push("motion: " + what + (reduced ? ", reduced motion" : "") + " ran '" + ids + "'"); await until("!document.querySelector('.ghost') && document.getAnimations().every((a) => !a.id)"); if (await run("!!document.querySelector('.ghost') || document.documentElement.scrollWidth > innerWidth")) lines.push("motion: something is left over after " + what); };
      await go("/start?repo=/r/forge", "!!document.querySelector('.dlg form.start')"); await run(seenNow); if (await run("__first")) lines.push("motion: a dialog that the address opens moves on the first draw");
      await go("/?peek=/w/feat-x", "!!document.querySelector('.track.peek .tabs')"); await run(seenNow); if (await run("__first")) lines.push("motion: a peek that the address opens moves on the first draw");
      await tap("Escape"); await sure("Escape closes the peek at once", "!document.querySelector('#app .track')"); if (await run("__runs.some((r) => r.empty)")) lines.push("motion: the peek that slides out is empty"); await runs("the peek that closes", "ghost");
      await tap(" "); await sure("the peek", "!!document.querySelector('#app .track.peek')"); await runs("the peek that opens", "peek"); await tap("Escape"); await runs("the peek that closes again", "ghost");
      // A peek that turns back goes on from where it is: each motion is held 60 ms in, and the next one starts there.
      if (!reduced) {
        await run("window.__at = []; { const f = window.__f = Element.prototype.animate; Element.prototype.animate = function (frames, o) { const a = f.call(this, frames, o); if (o.id === 'peek' || o.id === 'ghost') { a.pause(); const x = () => Math.round(this.getBoundingClientRect().x), from = x(); a.currentTime = 60; __at.push([from, x()]); } return a; }; }");
        for (const [i, key] of [" ", "Escape", " "].entries()) { await tap(key); await sure("the peek turns back, step " + i, "__at.length > " + i); }
        const [a, b, c] = await run("__at"); if (Math.abs(b[0] - a[1]) > 1 || Math.abs(c[0] - b[1]) > 1) lines.push("motion: a peek that turns back jumps: " + JSON.stringify([a, b, c]));
        await run("Element.prototype.animate = window.__f; document.getAnimations().forEach((x) => x.id && x.finish())"); await tap("Escape"); await until("!document.querySelector('#app .track, .ghost')"); await run("__runs.length = 0");
      }
      await run("document.querySelector(\"[data-row*='c6'] [data-open]\").click()"); await sure("the open part", "!!document.querySelector('.hopen')"); await runs("the open part", "open");
      await run("document.querySelector('.htop a[data-start]').click()"); await sure("the dialog", "!!document.querySelector('.dlg')"); await runs("the dialog", "dialog");
      const mid = await run("(() => { const b = document.querySelector('.dlg').getBoundingClientRect(); return Math.abs(b.left + b.right - innerWidth) < 2 && Math.abs(b.top + b.bottom - innerHeight) < 2; })()"); if (!mid) lines.push("motion: the dialog does not end in the middle");
      await tap("Escape"); await sure("the dialog closes", "!document.querySelector('.dlg')");
      const lamp = await run("getComputedStyle(document.querySelector('.hph .now.g-work')).animationName + ' ' + getComputedStyle(document.querySelector('.hph .now.g-needs')).animationName"); if (lamp !== (reduced ? "none none" : "horb none")) lines.push("motion: the lamps have " + lamp);
      // The header of a wrapping-up track: its glow is as large as its lamp, and stands still with the rest.
      await go("/?peek=/w/feat-x", "!!document.querySelector('.tph .now')");
      const glow = await run("(() => { const li = document.querySelector('.tph .now'), was = li.className; li.className = 'now g-wrap'; const s = (p) => getComputedStyle(li, p), out = [s('::before').animationName, s('::before').position, s('::before').height === s(null).height, s('::before').width === s(null).width].join(); li.className = was; return out; })()"); if (glow !== (reduced ? "none" : "hglow") + ",absolute,true,true") lines.push("motion: the wrap-up lamp of the header has " + glow);
    }
    await send("Emulation.setEmulatedMedia", { features: [] });
    // One request, drawn in the row and in the card of its open track: one tap turns both off, and sends one POST.
    asks(true); await seeded.hooks.onChange();
    const both = "[...document.querySelectorAll('.cur [data-do], .track .tcd button')]", tapped = both + ".length >= 3 && " + both + ".every((b) => b.ariaDisabled === 'true') && ";
    for (const [what, first, second] of [["the card, then Enter", ".track .tcd button[value='Merge']", null], ["the row, then the card", ".cur [data-do]", ".track .tcd button[value='Send back']"], ["Send back in the card, then the row", ".track .tcd button[value='Send back']", ".cur [data-do]"]]) {
      await go("/?peek=/w/feat-x", "!!document.querySelector('.track .tcd button') && document.querySelector('.cur [data-do]')?.textContent === 'Merge'");
      await run("document.querySelector('.track .tfo:not([open]) > summary')?.click()");
      await run("window.__posts = []; { const f = window.fetch; window.fetch = (u, o) => { if (o?.method === 'POST') { __posts.push(u); return new Promise(() => {}); } return f(u, o); }; } document.querySelector(" + JSON.stringify(first) + ").click()");
      await sure("one request is off in both places: " + what, tapped + (what.startsWith("Send") ? "document.querySelector('.cur [data-do]').textContent === 'Merge'" : both + ".filter((b) => b.textContent === 'Merging…').length === 2"));
      if (second) await run("document.querySelector(" + JSON.stringify(second) + ").click()"); else await tap("Enter", "\r");
      await new Promise((r) => setTimeout(r, 100));
      if ((await run("__posts.join()")) !== "/answer") lines.push("peek: one request was answered twice: " + what + ": " + (await run("__posts.join()")));
    }
    // A phone whose keyboard is up: the page ends above it, and the expanded question shares the log.
    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
    await go("/track?path=/w/feat-x&tab=chat", "!!document.querySelector('.chat .user') && !!document.querySelector('.tcd')");
    await run("document.querySelector('.track .tfo:not([open]) > summary')?.click()");
    await run("Object.defineProperty(visualViewport, 'height', { configurable: true, get: () => innerHeight - 344 }); visualViewport.dispatchEvent(new Event('resize'))");
    const over = "document.querySelector('.compose textarea').getBoundingClientRect().bottom <= 500";
    await sure("the chat over a phone's keyboard", over + " && document.querySelector('.clog').clientHeight >= 120 && !!document.querySelector('.clog .tfo[open]')");
    asks(false); await seeded.hooks.onChange(); await go("/track?path=/w/feat-x&tab=chat", "!!document.querySelector('.chat .user') && !document.querySelector('#decision .tfo')");
    await run("document.activeElement.blur(); document.querySelector('#log').scrollTop = document.querySelector('#log').scrollHeight"); await settle();
    const tailGap = "(() => { const l = document.querySelector('#log'); return l.scrollHeight - l.clientHeight - l.scrollTop; })()";
    await run("document.querySelector('#chat').style.minHeight = '1800px'");
    await run("document.querySelector('#log').scrollTop = document.querySelector('#log').scrollHeight"); await settle();
    await run("(() => { const s = document.querySelector('#said'); s.textContent = 'Agent started.'; s.hidden = false; })()"); await settle();
    if (await run(tailGap + " > 1")) lines.push("track: a line under Chat left its reader above the end");
    await run("document.querySelector('#said').hidden = true"); await settle();
    for (const gap of [0, 155, 165, 20, 0]) {
      await run("document.querySelector('#log').scrollTop += " + tailGap + " - " + gap); await settle();
      const actual = await run(tailGap);
      if (Math.abs(actual - gap) > 1) lines.push("track: Chat jumped from " + gap + "px to " + actual + "px above the end");
    }
    await run("document.querySelector('#chat').style.minHeight = ''");
    await run("document.querySelector('#log').scrollTop = 0"); await settle();
    const longAsk = { id: "long-ask", questions: [{ text: "Which mockup should we use for the narrow Peek and the full Track page? " + "You can mix options or describe changes. ".repeat(30), options: ["One-line question, keep the track title", "Tabs become the header and give the document maximum reading room", "Question and choices visible immediately", "Read first, answer last"] }] };
    Object.assign(seeded.run, { runState: "asking", actor: "human", reply: true, ask: longAsk });
    await seeded.hooks.onChange();
    await sure("the incoming question", "!!document.querySelector('#decision button[name=text]')");
    if (!(await run("document.querySelector('#log').scrollTop < 2 && !document.querySelector('#latest').hidden"))) lines.push("peek: an incoming question moved a reader in history or hid the jump");
    seeded.run.ask = undefined; await seeded.hooks.onChange(); await until("!document.querySelector('#decision button[name=text]')");
    await run("document.querySelector('#log').scrollTop = document.querySelector('#log').scrollHeight"); await settle();
    seeded.run.ask = longAsk; await seeded.hooks.onChange(); await sure("the question at the tail", "!!document.querySelector('#decision button[name=text]')"); await settle();
    const reveal = async () => {
      await sure("the long question is open", "!!document.querySelector('#decision .tfo[open]')");
      await run("document.querySelector('[data-question]').click()"); await settle();
    };
    await reveal();
    if (!(await run("(() => { const l = document.querySelector('#log'), q = document.querySelector('#decision'); return q.offsetHeight > l.clientHeight && Math.abs(q.getBoundingClientRect().top - l.getBoundingClientRect().top) < 45; })()"))) lines.push("peek: a reader at the tail did not follow the tall question to its start");
    const questionTop = await run("document.querySelector('#log').scrollTop");
    for (let i = 0; i < 3; i++) { await run("document.querySelector('#log').scrollTop += 20"); await settle(); }
    if (!(await run("!document.querySelector('.track').classList.contains('compact') && Math.abs(document.querySelector('#log').scrollTop - " + (questionTop + 60) + ") < 2"))) lines.push("peek: scrolling inside a tall question collapsed the header or moved the reader");
    await run("document.querySelector('#log').scrollTop = " + questionTop); await settle();
    const answer = "document.querySelector('#answer textarea[name=text]')", options = "document.querySelectorAll('#decision button[name=text]')";
    const fitsAnswer = await run(`(() => {
      const stop = document.querySelector("#stop"), hidden = stop.hidden;
      const box = document.querySelector("#answer .replybox"), right = document.querySelector(".compose").getBoundingClientRect().right - 16;
      stop.hidden = true;
      const fills = Math.abs(box.getBoundingClientRect().right - right) < 1;
      stop.hidden = false;
      const a = box.getBoundingClientRect(), b = stop.getBoundingClientRect();
      stop.hidden = hidden;
      return fills && a.right <= b.left && b.left - a.right < 12 && b.top >= a.top && b.bottom <= a.bottom;
    })()`);
    if (!fitsAnswer) lines.push("peek: the answer should fill the row and share it with Stop when working");
    await run(`{ const input = document.querySelector("#answer input[type=file]"), files = new DataTransfer();
      files.items.add(new File(["first\\nsecond"], "trace.log", { type: "text/plain" })); input.files = files.files;
      input.dispatchEvent(new Event("change", { bubbles: true })); }`);
    await sure("a question attachment belongs only to its own reply", "!!document.querySelector('#answer .thumb.ok') && !document.querySelector('#thumbs .thumb') && !document.querySelector('#answer .round').disabled");
    await run("document.querySelector('#answer .thumb button')?.click()");
    await run(answer + ".value = 'My custom answer'; " + answer + ".dispatchEvent(new Event('input', { bubbles: true })); " + answer + ".focus(); " + answer + ".setSelectionRange(3, 3)");
    await step("Plan with a question", [".tabs a", "Plan"], "!!document.querySelector('.tsheethead') && !document.querySelector('.tpane:not(.chatpane) .ask')");
    await run("document.querySelector('.tpane:not(.chatpane)').appendChild(Object.assign(document.createElement('div'), { style: 'height: 2000px' }))");
    const collapsedHeight = await run("document.querySelector('.tpane:not(.chatpane)').getBoundingClientRect().height");
    await run("document.querySelector('[data-expand-sheet]').click()");
    await sure("expand the sheet", "document.querySelector('[data-expand-sheet]').getAttribute('aria-expanded') === 'true' && document.querySelector('.track').classList.contains('sheet-expanded')");
    if (!(await run("document.querySelector('.tpane:not(.chatpane)').getBoundingClientRect().height > " + collapsedHeight + " + 10"))) lines.push("peek: expanding a long sheet did not give it more room");
    await step("Switch expanded sheet", [".tabs a", "Design"], "!!document.querySelector('.tsheethead')");
    await sure("the new sheet starts collapsed", "document.querySelector('[data-expand-sheet]').getAttribute('aria-expanded') === 'false' && document.querySelector('[data-expand-sheet]').getAttribute('aria-label') === 'Expand sheet' && !document.querySelector('.track').classList.contains('sheet-expanded')");
    await step("Back to the question", [".tabs a", "Chat"], answer + "?.value === 'My custom answer'");
    await sure("answer focus returns", "document.activeElement === " + answer + " && " + answer + ".selectionStart === 3");
    await send("Page.reload"); await until(answer + "?.value === 'My custom answer'");
    if (!(await run(answer + "?.value === 'My custom answer'"))) lines.push("peek: custom answer was not restored after refresh");
    await reveal(); // The history check below needs the tall question open again after reload.
    await run("document.activeElement.blur(); document.querySelector('#log').scrollTop = document.querySelector('#log').scrollHeight"); await settle();
    await run("document.querySelector('#log').scrollTop = 0"); await settle();
    if (!(await run("document.querySelector('.track').classList.contains('compact')"))) lines.push("peek: scrolling into history did not compact the header");
    if (!(await run("(() => { const a = document.querySelector('.tabs').getBoundingClientRect(), b = document.querySelector('.compose').getBoundingClientRect(); return Math.abs(a.top - b.bottom) < 1; })()"))) lines.push("peek: compact navigation is not below the composer");
    await run("document.querySelector('[data-question]').click()"); await settle();
    if (!(await run("(() => { const q = document.querySelector('#decision .tfo'), l = document.querySelector('#log'), top = q.getBoundingClientRect().top, box = l.getBoundingClientRect(); return q.open && top >= box.top - 2 && top < box.bottom; })()"))) lines.push("peek: Needs you did not reveal the question in the log");
    const last = options + "[" + options + ".length - 1]";
    await run(last + ".scrollIntoView({block:'center'})"); await settle();
    if (!(await run("(() => { const b = " + last + ".getBoundingClientRect(), hit = document.elementFromPoint((b.left+b.right)/2,(b.top+b.bottom)/2); return hit === " + last + " || " + last + ".contains(hit); })()"))) lines.push("peek: the last choice is covered");
    await run("window.__answerPosts = []; { const f = window.fetch; window.fetch = (u, o) => { if (u === '/reply') __answerPosts.push(new URLSearchParams(o.body).get('text')); return f(u, o); }; } " + last + ".click()");
    await until("__answerPosts.length > 0");
    if (!(await run("__answerPosts.length === 1 && __answerPosts[0].includes('Read first, answer last')"))) lines.push("peek: the choice did not submit its actual answer");
    seeded.run.ask = { ...longAsk, id: "custom-ask" }; await seeded.hooks.onChange();
    await sure("the new question owns its answer", "document.querySelector('#answer input[name=expectAsk]')?.value === 'custom-ask' && " + answer + "?.value === ''");
    await reveal();
    await run(answer + ".value = 'A custom choice'; " + answer + ".dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('#answer form .round').click()");
    await until("__answerPosts.length === 2");
    if (!(await run("__answerPosts[1] === 'A custom choice'"))) lines.push("peek: the custom answer was not submitted");
    seeded.run.ask = { id: "two-asks", questions: [{ text: "Which layout?", options: ["One", "Two"] }, { text: "Which colour?", options: ["Dark", "Light"] }] };
    await seeded.hooks.onChange(); await go("/track?path=/w/feat-x&tab=chat", "!!document.querySelector('#decision input[type=radio]')");
    await reveal();
    await run("document.querySelector('#decision input[name=q0][value=\"1\"]').click()");
    await step("Plan with a radio choice", [".tabs a", "Plan"], "!!document.querySelector('.tsheethead') && !document.querySelector('.tpane:not(.chatpane) .ask')");
    await step("Back to the radio choice", [".tabs a", "Chat"], "document.querySelector('#decision input[name=q0][value=\"1\"]')?.checked");
    await send("Page.reload"); await until("document.querySelector('#decision input[name=q0][value=\"1\"]')?.checked");
    if (!(await run("document.querySelector('#decision input[name=q0][value=\"1\"]')?.checked"))) lines.push("peek: radio choice was not restored after refresh");
    seeded.run.ask = { ...longAsk, id: "peek-ask" }; await seeded.hooks.onChange();
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    await go("/?peek=/w/feat-x&tab=chat", "!!document.querySelector('.track.peek #decision button[name=text]')");
    await reveal();
    if (!(await run("(() => { const l = document.querySelector('#log'), q = l.querySelector('.tfo'), buttons = [...q.querySelectorAll('button[name=text]')]; return q.open && buttons.length === 4 && buttons.every(b => b.getBoundingClientRect().width >= b.parentElement.getBoundingClientRect().width - 2) && !document.querySelector('.track .tpane:not(:has(.chatbox)) .tfo'); })()"))) lines.push("peek: the question and its full-width choices do not share the chat log");
    if (!(await run("(() => { const l = document.querySelector('#log'), b = [...l.querySelectorAll('#decision button[name=text]')].at(-1); l.scrollTop = l.scrollHeight; const r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2)); })()"))) lines.push("peek: the final question action is covered");
    const command = "Bash: set -e\n" + "echo line\n".repeat(40) + "echo <tail>";
    Object.assign(seeded.run, { reply: false, ask: undefined, approve: { text: command, id: "long" } });
    await seeded.hooks.onChange();
    await sure("the new approval", "document.querySelector('#decision form')?.getAttribute('action') === '/approve'");
    await reveal();
    if (!(await run("document.querySelector('#decision code')?.textContent === " + JSON.stringify(command) + " && [...document.querySelectorAll('#decision form button')].filter(b => b.offsetWidth).length >= 2"))) lines.push("peek: the expanded approval lost its tail or buttons");
    delete seeded.run.approve;
    Object.assign(seeded.run, { reply: true, ask: { ...longAsk, id: "peek-ask" } }); await seeded.hooks.onChange();
    // The compact header leaves the floating destinations reachable on narrow tracks.
    const foldFaults = (page, asks) => {
      const track = document.querySelector(".track"), nav = track?.querySelector(".tabs"), faults = [];
      if (!track || !nav) return ["track or navigation missing"];
      if (track.clientWidth < 860) {
        for (const a of nav.querySelectorAll("a")) {
          const b = a.getBoundingClientRect(), hit = document.elementFromPoint((b.left+b.right)/2, (b.top+b.bottom)/2);
          if (b.width < 44 || b.height < 44 || !a.contains(hit) || !a.querySelector("svg") || !a.querySelector("small")) faults.push("destination is not reachable: " + a.textContent);
        }
      }
      if (track.querySelectorAll("[data-question]").length !== (asks ? 1 : 0) || !!track.querySelector(".thd [data-question]") !== asks) faults.push("Needs you does not match the question");
      const jump = track.querySelector(".thd [data-question]"); if (jump) { const b = jump.getBoundingClientRect(); if (!jump.contains(document.elementFromPoint((b.left+b.right)/2, (b.top+b.bottom)/2))) faults.push("Needs you is covered"); }
      return faults;
    };
    const scrollFolds = async (what) => {
      await run("document.activeElement.blur(); document.querySelector('.track .tms + .doc').style.minHeight = '1800px'"); await settle();
      await run("document.querySelector('.track .tpane:not(.chatpane)').scrollTop = 600");
      await sure(what, "document.querySelector('.track').classList.contains('compact')");
    };
    const foldAt = async (width, height, frame, tab, asks) => {
      const what = "compact " + frame + " " + tab + " " + width + "x" + height, chat = tab === "chat";
      await size(width, height);
      await go((frame === "page" ? "/track?path=" : "/?peek=") + "/w/feat-x&tab=" + tab, chat ? "!!document.querySelector('.track .chat .user')" : "!!document.querySelector('.track .tms + .doc')");
      if (!chat) await scrollFolds(what);
      await settle();
      for (const fault of await run("(" + foldFaults + ")(" + (frame === "page") + "," + asks + ")")) lines.push(what + ": " + fault);
    };
    for (const width of [360, 375, 390, 1132, 1280, 1920]) await foldAt(width, 844, "page", "design", true);
    await foldAt(1280, 500, "page", "chat", true);
    await foldAt(1280, 844, "peek", "design", true); await foldAt(1280, 500, "peek", "chat", true);
    for (const tab of ["design", "overview"]) {
      await size(390, 844); await go("/track?path=/w/feat-x&tab=" + tab, "!!document.querySelector('.thd [data-question]')");
      for (const fault of await run("(" + foldFaults + ")(true,true)")) lines.push(tab + ": " + fault);
      await run("document.querySelector('.thd [data-question]').click()");
      await sure(tab + " question jump", "new URLSearchParams(location.search).get('tab') === 'chat' && !!document.querySelector('#decision')");
    }
    Object.assign(seeded.run, { runState: undefined, actor: undefined, reply: false, ask: undefined }); await seeded.hooks.onChange();
    for (const width of [360, 375, 390]) await foldAt(width, 844, "page", "design", false);
    // The graph uses the track's width, including the 410 px Peek inside a wide window.
    await send("Emulation.setFocusEmulationEnabled", { enabled: true });
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: 0, y: 0 });
    for (const [width, peek] of [[360, false], [390, false], [1280, true], [1280, false]]) {
      await size(width, 800);
      await go(peek ? "/?peek=/w/feat-x&tab=plan" : "/track?path=/w/feat-x&tab=plan", "!!document.querySelector('.tactivity .tsp')");
      const fault = await run(`(() => {
        const track = document.querySelector('.track'), wrap = track.querySelector('.tactivity'), graph = wrap.querySelector('.tsp'), count = track.querySelector('.tcount'), phases = track.querySelector('.tph'), narrow = track.clientWidth < 860;
        if (!narrow) return getComputedStyle(wrap).display !== 'none' ? 'graph visible wide' : '';
        const w = wrap.getBoundingClientRect(), g = graph.getBoundingClientRect();
        if (!graph.checkVisibility() || Math.abs(g.width / w.width - .75) > .02) return 'graph width or visibility';
        if (!graph.getAttribute('aria-label').startsWith('Working.')) return 'missing accessible status';
        if (count && phases && (Math.abs(count.getBoundingClientRect().bottom - phases.getBoundingClientRect().bottom) > 2 || Math.abs(g.bottom - phases.getBoundingClientRect().bottom) > 2)) return 'count and phases are not aligned';
        if ([...track.querySelectorAll('.tsp')].filter(x => x.checkVisibility()).length !== 1) return 'duplicate visible graph';
        for (const i of [graph.querySelector('i'), graph.querySelector('i:last-child')]) { i.focus(); const b = i.querySelector('span').getBoundingClientRect(); if (!i.querySelector('span').checkVisibility() || b.left < 0 || b.right > innerWidth || !i.textContent.includes(' to ')) return 'bucket details outside the window'; }
        return '';
      })()`);
      if (fault) lines.push("activity " + width + (peek ? " peek" : "") + ": " + fault);
    }
    await send("Emulation.setFocusEmulationEnabled", { enabled: false });
    // A legacy Overview address resolves both on entry and on resizing a wide track.
    await size(1280, 800); await go("/track?path=/w/feat-x&tab=overview", "!!document.querySelector('.t-overview.has-chat')");
    // A failed refresh leaves the last track visible and must not block the resize redirect.
    await run(`window.__trackFetch = window.fetch; window.__failedTrack = false; window.fetch = (url, opts) => { if (String(url).startsWith('/api/track?')) { window.fetch = window.__trackFetch; window.__failedTrack = true; return Promise.reject(new Error('offline')); } return window.__trackFetch(url, opts); }`);
    await run("dispatchEvent(new PopStateEvent('popstate'))"); await sure("track refresh failed", "window.__failedTrack && !!document.querySelector('.t-overview.has-chat')");
    await size(390, 800); await sure("wide Overview returns to Chat when narrow", "new URLSearchParams(location.search).get('tab') === 'chat' && !!document.querySelector('.t-chat')");
    await go("/track?path=/w/feat-x&tab=overview", "new URLSearchParams(location.search).get('tab') === 'chat' && !!document.querySelector('.t-chat')");
    await go("/track?path=/w/bare&tab=overview", "!!document.querySelector('.t-overview:not(.has-chat)')");
    // Hold Design so Escape lands between the address change and the sheet arriving.
    await run("const readTab = window.fetch; window.fetch = (url, opts) => String(url).includes('tab=design') ? new Promise(resolve => { window.resumeDesign = () => resolve(readTab(url, opts)); }) : readTab(url, opts)");
    await run("document.activeElement.blur()"); await tap("]", "]"); await sure("next from card", "new URLSearchParams(location.search).get('tab') === 'design' && !!window.resumeDesign");
    await tap("Escape"); await sure("return to card", "new URLSearchParams(location.search).get('tab') === 'overview'");
    await run("window.fetch = readTab; window.resumeDesign()");
    await run("document.activeElement.blur()"); await tap("[", "["); await sure("previous from card", "new URLSearchParams(location.search).get('tab') === 'terminal'");
    const priorStatus = seeded.run.text;
    seeded.run.text = "Checking " + "the build ".repeat(30);
    await size(390, 800); await go("/track?path=/w/feat-x&tab=overview", "!!document.querySelector('.tln')");
    if (!(await run("document.querySelector('.tactivity .tsp').getBoundingClientRect().width > 100"))) lines.push("track: a long status leaves no room for activity");
    if (!(await run("(() => { const d = document.querySelector('.tln'), s = d.querySelector('summary'), h = d.offsetHeight; if (!s?.querySelector('.i')?.getBoundingClientRect().width || h > 24 || s.getBoundingClientRect().height < 44 || Math.abs(s.querySelector('.i').getBoundingClientRect().top - s.querySelector('.ell').getBoundingClientRect().top) > 4) return false; const b = s.getBoundingClientRect(), hit = document.elementFromPoint((b.left+b.right)/2,(b.top+b.bottom)/2); if (!s.contains(hit)) return false; s.click(); const grew = d.offsetHeight > h && d.getBoundingClientRect().width >= d.parentElement.getBoundingClientRect().width - 1; s.click(); return grew && d.offsetHeight === h; })()"))) lines.push("track: a wrapping status cannot expand and collapse");
    seeded.run.text = priorStatus;
    // j and k pass many tracks with the Chat tab open: the streams open when the steps rest.
    await size(1280, 800); await go("/?peek=/w/feat-x&tab=chat", "!!document.querySelector('.chat .user')");
    await run("document.activeElement.blur(); window.__es = 0");
    for (let i = 0; i < 8; i++) { await tap(i < 6 ? "j" : "k", i < 6 ? "j" : "k"); await new Promise((r) => setTimeout(r, 60)); }
    await new Promise((r) => setTimeout(r, 600));
    const opened8 = await run("__es"); if (!(opened8 >= 1 && opened8 <= 2)) lines.push("peek: 8 steps of j and k opened " + opened8 + " streams, not 1 or 2");
    // The plan editor and draft dispatch stay usable in a short phone window.
    await size(390, 500); await go("/", "!!document.querySelector('[data-row*=lamp]')");
    const usable = async (what, selector) => {
      if (!(await run("(() => { const e = document.querySelector(" + JSON.stringify(selector) + "); if (!e) return false; e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && e.contains(document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2)); })()"))) lines.push("390x500: " + what + " is covered or overflows");
    };
    await usable("Dispatch", "[data-row*=lamp] a[href*='draft=lamp']");
    await step("Dispatch draft", ["[data-row*=lamp] a[href*='draft=lamp']"], "location.pathname === '/start' && new URLSearchParams(location.search).get('draft') === 'lamp'");
    seeded.run.state = "reviewed"; await go("/?peek=/w/feat-x&tab=plan", "!!document.querySelector('.ted a')");
    await usable("Edit plan", ".ted a"); await step("Edit plan", [".ted a"], "!!document.querySelector('.docedit textarea')");
    await sure("plan filename", "document.querySelector('.docedit [name=file]')?.value === 'docs/plans/x.md'");
    await usable("plan text", ".docedit textarea"); await run("document.querySelector('.docedit textarea').focus()"); await send("Input.insertText", { text: "PLAN EDIT " });
    await sure("plan takes text", "document.activeElement === document.querySelector('.docedit textarea') && document.activeElement.value.includes('PLAN EDIT ')");
    await usable("Cancel plan", ".docedit a"); await step("Cancel plan", [".docedit a", "Cancel"], "!document.querySelector('.docedit')");
    await size(1280, 800);
    // The editor is no place of its own: one Back leaves its tab, also with a text that is not saved, and the text is there when the tab opens again.
    seeded.run.state = "reviewed"; await go("/?peek=/w/feat-x");
    const editor = "document.querySelector('.docedit textarea')", onTab = (tab) => "new URLSearchParams(location.search).get('tab') === " + JSON.stringify(tab);
    await step("Design in the peek", [".tabs a", "Design"], "!!document.querySelector('.ted a')"); await step("Edit", [".ted a"], "!!" + editor);
    await run(editor + ".focus()"); await send("Input.insertText", { text: "EDITED " });
    await run("history.back()"); await sure("one Back leaves the editor", onTab("chat") + " && !document.querySelector('.docedit') && !!document.querySelector('.track.peek')");
    await step("Design again", [".tabs a", "Design"], editor + "?.value.includes('EDITED ')"); await step("Cancel", [".docedit a", "Cancel"], "!document.querySelector('.docedit') && !!document.querySelector('.ted a')");
    await run("history.back()"); await sure("one Back after Cancel leaves the tab", onTab("chat"));
    // The person leaves the tab while its save runs, comes back and types on: the newer text stays, on the text that was saved.
    await step("Design once more", [".tabs a", "Design"], "!!document.querySelector('.ted a')"); await step("Edit once more", [".ted a"], "!!" + editor);
    await run(editor + ".focus()"); await send("Input.insertText", { text: "SENT " });
    await run("{ const f = window.fetch; window.fetch = (u, o) => (u === '/doc' ? new Promise((done) => { window.__saved = () => done(new Response(JSON.stringify({ ok: true, said: 'Saved.' }))); }) : f(u, o)); }");
    await step("Save", [".docedit button", "Save"], "!!window.__saved"); await step("Plan while it saves", [".tabs a", "Plan"], "!document.querySelector('.docedit')"); await step("Design while it saves", [".tabs a", "Design"], editor + "?.value.includes('SENT ')");
    await run(editor + ".focus()"); await send("Input.insertText", { text: "NEWER " }); await run("__saved()");
    await sure("a save that ends keeps the newer text", "document.querySelector('.docedit [name=base]')?.value.includes('SENT ') && !document.querySelector('.docedit [name=base]').value.includes('NEWER ') && " + editor + ".value.includes('NEWER ')");
    await step("Plan after the save", [".tabs a", "Plan"], "!document.querySelector('.docedit')"); await step("Design after the save", [".tabs a", "Design"], editor + "?.value.includes('NEWER ')"); await step("Cancel at the end", [".docedit a", "Cancel"], "!document.querySelector('.docedit')");
    // Typed on in the same editor, then another tab, and only then the answer: opened again it has the newer text, on the text that was saved.
    await step("Edit again", [".ted a"], "!!" + editor);
    await run(editor + ".focus()"); await send("Input.insertText", { text: "AGAIN " }); await run("delete window.__saved");
    await step("Save again", [".docedit button", "Save"], "!!window.__saved");
    await run(editor + ".focus()"); await send("Input.insertText", { text: "MORE " });
    await step("Plan before the answer", [".tabs a", "Plan"], "!document.querySelector('.docedit')"); await run("__saved()"); await new Promise((r) => setTimeout(r, 200));
    await step("Design after the answer", [".tabs a", "Design"], "!!" + editor);
    await sure("a save that ends on another tab is the base of the newer text", editor + ".value.includes('MORE ') && document.querySelector('.docedit [name=base]').value.includes('AGAIN ') && !document.querySelector('.docedit [name=base]').value.includes('MORE ')");
    await step("Cancel the second save", [".docedit a", "Cancel"], "!document.querySelector('.docedit')");
    await tap("Escape"); await sure("Escape closes the toast of that save first", "!document.querySelector('.toast') && !!document.querySelector('.track.peek')");
    seeded.run.state = "working";
    // Escape closes the innermost open thing: a menu, the open part of a row, the peek. The focus goes back to the row.
    await go("/?peek=/w/bare", "!!document.querySelector('.track details.menu') && !!document.querySelector('.cur .hmore')");
    await run("document.querySelector('.cur .hmore').click()"); await sure("the open part of the row", "!!document.querySelector('.hopen')");
    await run("document.querySelector('.track details.menu summary').click()");
    const things = "[document.querySelector('details.menu[open]'), document.querySelector('.hopen'), document.querySelector('.track')].map((x) => +!!x).join('')";
    await sure("a menu, a row and the peek are open", things + " === '111'");
    for (const left of ["011", "001", "000"]) { await tap("Escape"); await sure("Escape leaves " + left, things + " === '" + left + "'"); }
    await sure("the focus is on the row the peek came from", "document.activeElement.matches('[data-row].cur') && document.activeElement.dataset.row.includes('/w/bare')");
    // A toast goes before an open menu.
    await go("/?peek=/w/bare", "!!document.querySelector('.track details.menu')");
    // A live update can read Home and the track before Escape. Failing those reads adds another toast.
    await run("{ const real = window.fetch; window.fetch = (u, o) => String(u) === '/refresh' ? Promise.reject(new Error('no answer')) : real(u, o); }");
    await tap("r", "r"); await sure("a refresh with no answer says so", "!!document.querySelector('.toast')");
    await run("document.querySelector('.track details.menu summary').click()");
    const toasts9 = "document.querySelectorAll('.toast').length", many = await run(toasts9);
    await tap("Escape"); await sure("Escape closes a toast before the menu", toasts9 + " === " + (many - 1) + " && !!document.querySelector('details.menu[open]')");
    // A row far down, opened by its address, is in sight. Closed while the focus is elsewhere, it is still the selected one. Space on another row's title, or on a link of the rail, opens nothing.
    await size(1280, 420); await go("/", "!!document.querySelector('.hrow')");
    const far = await run("new URL([...document.querySelectorAll('a.htt')].at(-1).href).searchParams.get('path')"), inSight = "(() => { const r = document.querySelector('.cur').getBoundingClientRect(), l = document.querySelector('.hlist').getBoundingClientRect(); return r.top >= l.top && r.bottom <= l.bottom; })()";
    await toRow("c9"); await go("/?peek=" + encodeURIComponent(far)); await sure("the row of a peek that was opened by its address is in sight", "document.querySelector('.hlist').scrollTop > 0 && " + inSight);
    const farKey = await run("document.querySelector('.cur').dataset.row");
    await run("document.querySelector('.hlogo').focus()"); await tap("Escape"); await sure("a closed peek leaves its row selected", "!document.querySelector('.track') && document.querySelector('.cur')?.dataset.row === " + JSON.stringify(farKey));
    await run("document.activeElement.blur()"); await toRow("c9");
    for (const sel of ["a.htt[href*='bare']", ".hrail a.hnav"]) { await run("document.querySelector(" + JSON.stringify(sel) + ").focus()"); await tap(" "); await new Promise((r) => setTimeout(r, 200)); if (await run("!!document.querySelector('.track')")) lines.push("peek: Space on " + sel + " opened the selected row"); }
    await size(1280, 800); await send("Page.navigate", { url: base + "/" }); await until("!!document.querySelector('.hrow')");
    // Where the list has no room for it the same step opens the track alone, and the way back finds the list where it was.
    await send("Emulation.setDeviceMetricsOverride", { width: 900, height: 420, deviceScaleFactor: 1, mobile: false });
    await run("document.querySelector('.hlist').scrollTop = 60"); await new Promise((r) => setTimeout(r, 100));
    const top = await run("document.querySelector('.hlist').scrollTop");
    await run("document.querySelector(\"a.htt[href*='feat-x']\").click()"); await sure("a title in a narrow window", shows("/w/feat-x", "!!document.querySelector('.track.page .tabs') && !document.querySelector('.hmain')"));
    await run("document.querySelector('.tbk').click()"); await sure("the way back in a narrow window", "!location.search && !!document.querySelector('.hrow')");
    const back = await run("document.querySelector('.hlist').scrollTop"); if (!(top > 0) || Math.abs(back - top) > 45) lines.push("peek: the list came back at " + back + ", not at " + top);
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    await run("window.__same = 1");
    // What a person types and picks in an open row outlives everything that draws the row anew, and Enter acts only on the row they opened.
    await step("the logo of the rail", ["a.hlogo"], at("/"));
    await run("(() => { const f = window.fetch; window.__posts = []; window.fetch = (u, o) => { if (o?.method === 'POST') __posts.push(u); return f(u, o); }; })()");
    const press = async (key, text) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: key === "Enter" ? 13 : key.toUpperCase().charCodeAt(0), ...(type === "keyDown" ? { ...(text ? { text } : {}) } : {}) }); };
    const cur = "document.querySelector('.cur')?.dataset.row ?? ''", opener = "[data-row*='c6'] button[data-open]", opened = "!!document.querySelector(\"[data-row*='c6'] .hopen\")", idle = "document.activeElement === document.querySelector('.hopen')";
    await press("Home");
    for (let i = 0; i < 20 && !(await run("(" + cur + ").includes('c1')")); i++) { await press("j", "j"); await new Promise((r) => setTimeout(r, 30)); }
    if (!(await run("(" + cur + ").includes('c1')"))) lines.push("walk: j does not reach the row of Merge: " + (await run(cur)));
    await step("a row, while another is selected", [opener], opened + " && " + idle);
    if (!(await run("(" + cur + ").includes('c6')"))) lines.push("walk: the row that a person opened is not the selected one");
    await press("Enter", "\r"); await new Promise((r) => setTimeout(r, 300));
    if (await run("__posts.length || !!document.querySelector('.dlg')")) lines.push("walk: Enter after a row was opened acted: " + (await run("__posts.join()")));
    await press("j", "j");
    if (!(await run("document.activeElement === document.body && !(" + cur + ").includes('c6')"))) lines.push("walk: j does not leave the open row");
    await run("(() => { const p = document.querySelector('.hopen'); p.querySelector('input[type=radio][value=\"1\"]').click(); p.querySelector('[name=q1]').focus(); })()");
    await send("Input.insertText", { text: "not on live data" });
    await run("document.activeElement.blur()");
    const kept = opened + " && document.querySelector('.hopen [name=q1]').value === 'not on live data' && document.querySelector('.hopen input[type=radio]:checked')?.value === '1'";
    if (!(await run(kept))) lines.push("walk: a row does not take what is typed");
    for (const [what, ...taps] of [
      ["closed", [[opener], "!document.querySelector('.hopen')"], [[opener]]],
      ["grouped by status and back", [[".hflip a.hfw", "Status"], at("/?group=status")], [[".hflip a.hfw", "Repo"]]],
      ["filtered away by another repository", [["#repos a", "second-repository"], at("/?repo=%2Fr%2Fsecond-repository")], [["#repos a", "All repos"]]],
      ["under Needs you", [[".hneeds"], at("/?needs=1")], [[".hneeds"]]],
      ["closed by another row", [["[data-row*='c1'] .hmore"], "!!document.querySelector(\"[data-row*='c1'] .hopen\")"], [[opener]]],
      ["left for the Backlog", [[".hrail a.hnav", "Backlog"], at("/backlog")], [[".hrail a.hnav", "Home"]]],
    ]) for (const [sel, ready = kept] of taps) await step("typed text, " + what, sel, ready);
    if (await run("__posts.length")) lines.push("walk: a look at the rows posted " + (await run("__posts.join()")));
    await run("(() => { const f = document.querySelector('.hopen [name=q1]'); f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); })()");
    await step("the row, closed again", [opener], "!document.querySelector('.hopen')");
    // A key pressed in the Backlog's search box is the box's own, and the box holds no new data back.
    await step("the Backlog", [".hrail a.hnav", "Backlog"], at("/backlog", "document.querySelectorAll('#bl li').length > 12"));
    await run("document.querySelector('.hsearch [name=q]').focus()");
    for (const k of "jknor") await press(k, k);
    for (const k of ["Home", "End", "ArrowDown", "Escape"]) await press(k);
    await new Promise((r) => setTimeout(r, 200));
    const typedIn = await run("[document.querySelector('.hsearch [name=q]').value, location.pathname, !!document.querySelector('.dlg'), __posts.length].join()");
    if (typedIn !== ",/backlog,false,0") lines.push("walk: keys in the search box, then Escape, gave " + typedIn);
    for (const k of "jknor") await press(k, k);
    if ((await run("document.querySelector('.hsearch [name=q]').value")) !== "jknor") lines.push("walk: the search box did not take j k n o r");
    seeded.files.runs.find((r) => r.card === "c6").title = "Two questions, renamed";
    await seeded.hooks.onChange();
    await new Promise((r) => setTimeout(r, 500));
    if (await run("!!document.querySelector('#newdata')")) lines.push("walk: the search box holds new data back");
    await press("Enter", "\r");
    await until(at("/backlog?q=jknor"));
    if (!(await run(at("/backlog?q=jknor", "!document.querySelector('.dlg') && __posts.length === 0")))) lines.push("walk: Enter in the search box gave " + (await run("location.pathname + location.search")));
    await step("Home from a search", [".hrail a.hnav", "Home"], at("/", "document.querySelector('.hlist').textContent.includes('Two questions, renamed')"));
    // Between a phone and a desktop the rail has no room for the links to the other machines.
    await send("Emulation.setDeviceMetricsOverride", { width: 820, height: 800, deviceScaleFactor: 1, mobile: false });
    if (!(await run("[...document.querySelectorAll('.halso a')].some((a) => a.checkVisibility())"))) lines.push("walk: at 820 px no link to another machine is drawn");
    if ((await run("window.__same")) !== 1) lines.push("walk: the page loaded again");
    // The same picker and search at desktop and phone widths. Hit each control where it is painted.
    const hitFilter = async (sel, ready) => {
      await run("document.querySelector(" + JSON.stringify(sel) + ")?.scrollIntoView({block:'nearest'})");
      const p = await mid(sel);
      if (!p || !(p.x > 0 && p.y > 0)) return lines.push("filters: cannot reach " + sel);
      await clickAt(p, 1);
      await sure(sel, ready);
    };
    const editing = "document.activeElement.matches('.hsearch input')", noMatch = "!!document.querySelector('[data-empty=nomatch]')";
    for (const width of [1280, 360]) {
      await size(width, 500); await go("/", "!!document.querySelector('.hrow')");
      await hitFilter(".hrepos", "document.querySelector('#repos').open");
      await tap("Escape"); await sure("Escape returns focus", "document.activeElement.matches('.hrepos')");
      await hitFilter(".hrepos", "document.querySelector('#repos').open");
      await hitFilter(".hlookup input", "document.activeElement.matches('.hlookup input')");
      await send("Input.insertText", { text: "second" });
      await sure("find a repo", "document.querySelectorAll('#repos a:not([hidden])').length === 1");
      await hitFilter("#repos a:not([hidden])", `document.querySelectorAll('.hgrp').length === 1 && !!document.querySelector('.hidle .hb[aria-label="Start work in second-repository"]')`);
      await hitFilter(".hrepos", "document.querySelector('#repos').open");
      await hitFilter("#repos a", "!!document.querySelector('.hrow')");
      await hitFilter(".hadd", "document.querySelector('#filters').open");
      await hitFilter("#filters summary", "!!document.querySelector('#filters details[open]')");
      await hitFilter("#filters a[href*='phase=build']", "!!document.querySelector('.hremove') && !!document.querySelector('.hrow')");
      await hitFilter(".hfilter>.hremove", "!location.search.includes('phase')");
      if (width < 640) await hitFilter(".hglass", editing);
      else { await tap("/", "/"); await sure("search shortcut", editing); }
      await send("Input.insertText", { text: "unmatched" }); await sure("empty search", noMatch + " && " + editing);
      if (width < 640) {
        await run("document.documentElement.style.setProperty('--kb','190px')");
        await sure("search replaces both bars above keyboard", "!document.querySelector('.hviews').checkVisibility() && document.querySelector('.hsearch').getBoundingClientRect().bottom <= 310");
        await hitFilter(".hfinish", "document.querySelector('.hsaved').textContent.includes('unmatched') && document.querySelector('.hviews').checkVisibility()");
        await run("document.documentElement.style.removeProperty('--kb')");
        await hitFilter(".hsaved .herase", "!!document.querySelector('.hrow')");
      } else {
        await tap("Enter", "\r"); await sure("Enter stays on Home", "location.pathname === '/' && " + noMatch);
        await run("history.back()"); await sure("Back restores rows", "!!document.querySelector('.hrow') && !document.querySelector('.hsearch input').value");
      }
    }
    for (const width of [390, 1280]) {
      await size(width, 800);
      await go("/backlog?repo=/r/forge", "!!document.querySelector('.his [data-open]')");
      await run("document.querySelector('.his strong').click()");
      await sure("Backlog opens cached text", "document.querySelector('.his .hbody')?.textContent === 'First line\\nSecond line'");
      const detail = await run("(" + detailMeasures + ")('.his.hon')"), inset = width < 640 ? 12 : 16;
      if (!detail || Math.abs(detail.left - inset) > 0.5 || Math.abs(detail.right - inset) > 0.5 || detail.controls.some((c) => c.left < inset - 0.5 || c.right < inset - 0.5)) lines.push(width + " Backlog detail: " + JSON.stringify(detail));
      else console.log("Backlog detail " + width + ": " + JSON.stringify(detail));
      if (shots) writeFileSync(join(shots, "backlog-open-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      await tap("Escape");
      await sure("Escape folds Backlog", "!document.querySelector('.his .hopen')");
    }
    await size(1280, 800);
    await go("/done", "!!document.querySelector('.hdn')");
    await tap("j", "j"); await tap(" ", " ");
    await sure("Space peeks from a closed Done row", "location.search.includes('peek=') && !document.querySelector('.hdn .hopen')");
    await tap("Escape");
    await go("/done", "!!document.querySelector('.hdn')");
    await tap("/", "/"); await send("Input.insertText", { text: "unmatched" }); await tap("Enter", "\r");
    await sure("Enter stays on Done", "location.pathname === '/done' && " + noMatch);
    for (const clear of [".hsearch .herase", ".hnil .hlink"]) {
      await go("/backlog?repo=%2Fr%2Fforge&by=agent&label=bug&q=unmatched", "location.pathname === '/backlog' && " + noMatch);
      await hitFilter(clear, at("/backlog?repo=%2Fr%2Fforge&by=agent&label=bug"));
    }
    await size(900, 600);
    await go("/", "!!document.querySelector('.hrow') && window.__es");
    await hitFilter(".hrepos", "document.querySelector('#repos').open");
    await hitFilter(".hlookup input", "document.activeElement.matches('.hlookup input')");
    await send("Input.insertText", { text: "unmatched" });
    seeded.repos.push({ root: "/r/another", on: null, error: null, data: emptyData() });
    await seeded.hooks.onChange();
    await sure("repo search survives refresh", "!!document.querySelector('#repos[open] [data-repo=another]') && !document.querySelector('#repos a:not([hidden])') && !document.querySelector('#repos p').hidden");
    seeded.repos.pop();
    const issuesShown = "document.querySelectorAll('#bl li:not([hidden])').length";
    await go("/backlog?repo=/r/forge&q=number+2", issuesShown + " === 1");
    await tap("/", "/"); await tap("Escape"); await tap("Escape");
    await sure("Escape clears submitted issue search", at("/backlog?repo=%2Fr%2Fforge", issuesShown + " === 12"));
    await go("/backlog?repo=/r/forge", issuesShown + " === 12");
    await tap("/", "/"); await send("Input.insertText", { text: "number 2" });
    await hitFilter(".htop h1", issuesShown + " === 2");
    await size(390, 600);
    await sure("narrowing hides no draft issue filter", "!document.querySelector('.hsearch').checkVisibility() && " + issuesShown + " === 12");
    await size(390, 600); await go("/backlog?repo=/r/forge", "document.querySelectorAll('#bl li').length === 12");
    await sure("Done counts across repos", "document.querySelector('.hviews [data-view=done] .num')?.textContent === '2'");
    await hitFilter(".hglass", editing); await send("Input.insertText", { text: "number 2" });
    await hitFilter(".htop h1", "document.querySelector('.hviews').checkVisibility() && !document.querySelector('.hsearch [name=q]').value && document.querySelectorAll('#bl li:not([hidden])').length === 12");
    await hitFilter(".hrepos", "document.querySelector('#repos').open");
    await hitFilter("#repos a", "document.querySelectorAll('#bl li:not([hidden])').length === 13");
    await go("/backlog?repo=/r/forge&label=bug", "!!document.querySelector('#bl li')");
    await hitFilter(".hglass", editing); await send("Input.insertText", { text: "Issue number 2" });
    await sure("live issue count", "document.querySelector('.htop .hresult').textContent.startsWith('1 of ')");
    await hitFilter(".hsearch .herase", "document.querySelector('.htop .hresult').textContent.startsWith('8 of ')");
    await hitFilter(".hfinish", "document.querySelector('.hviews').checkVisibility()");
    await hitFilter(".hneeds", "location.pathname === '/' && location.search.includes('needs=1')");

    await go("/?repo=/r/second-repository&phase=build&pr=yes&q=unmatched", "!!document.querySelector('.hextra')");
    await size(360, 380);
    await sure("all hidden filters are counted", "document.querySelector('.hextra').textContent === '+2' && document.querySelector('.hfilter').scrollWidth <= document.querySelector('.hfilter').clientWidth");
    await hitFilter(".hextra", "document.querySelector('#filters').open");
    await size(1100, 600);
    await sure("open filters survive a resize", "document.querySelector('#filters').contains(document.activeElement)");
    await size(360, 380);
    await hitFilter("#filters .hreset", "!location.search && !!document.querySelector('.hrow')");
    await hitFilter("a.hlogo2", at("/"));
    // Direct keys use the controls drawn at each width, and the guide owns focus until Escape.
    await size(1280, 800); await go("/", "!!document.querySelector('.hrow')");
    await run("(() => { const f = window.fetch; window.fetch = (u, o) => String(u).startsWith('/api/track?') ? new Promise((resolve) => { window.__track = () => resolve(f(u, o)); }) : f(u, o); })()");
    await run("document.querySelector(\"a.htt[href*='feat-x']\").click()"); await until("!!window.__track");
    await press("?", "?"); await sure("guide while track loads", "!!document.querySelector('.shortcuts')"); await run("window.__track()");
    await sure("guide gains tabs when track loads", "document.querySelector('.shortcuts')?.textContent.includes('track tab')");
    await press("Escape"); await sure("guide closes after load", "!document.querySelector('.dlg')");
    await size(1280, 800); await go("/", "!!document.querySelector('.hrow')");
    await run("(() => { const f = window.fetch; window.fetch = (u, o) => o?.method === 'POST' && u === '/answer' ? new Promise((resolve) => { window.__confirm = () => resolve(new Response(JSON.stringify({ ok: false, confirm: { text: 'Delayed question', action: '/answer', fields: {}, label: 'Continue' } }), { headers: { 'Content-Type': 'application/json' } })); }) : f(u, o); })()");
    await run("document.querySelector(\".hrow form[action='/answer'] button\").click()"); await until("!!window.__confirm");
    await press("?", "?"); await sure("guide before confirm", "!!document.querySelector('.shortcuts')"); await run("window.__confirm()");
    await sure("confirm replaces guide and takes focus", "document.querySelectorAll('[role=dialog]').length === 1 && !!document.querySelector('.dlg button.danger') && document.querySelector('.dlg').contains(document.activeElement)");
    await press("Escape"); await sure("Escape closes confirm", "!document.querySelector('.dlg')");
    await go("/", "!!document.querySelector('.hrow')");
    // Click in the same task as the stub so the stream's open handler cannot take the first /api/update answer.
    await run(`(() => {
      const fetch = window.fetch, boot = document.querySelector('meta[name=forge-boot]').content;
      const calls = window.__updateCalls = [];
      window.fetch = (u, o) => {
        if (u !== '/api/update') return fetch(u, o);
        calls.push(new Error().stack);
        if (calls.length === 1) return Promise.resolve(Response.json({ boot, run: { done: false, step: 'Waiting' } }));
        return new Promise(resolve => { window.__update = () => resolve(Response.json({ boot, run: { done: true, title: 'Finished', hand: [] } })); });
      };
      document.querySelector('button[data-update=open]').click();
    })()`);
    await until("!!window.__update"); await press("Escape"); await sure("Update closed", "!document.querySelector('.dlg')");
    await press("?", "?"); await sure("guide before Update popup", "!!document.querySelector('.shortcuts')"); await run("window.__update()");
    const focusedUpdate = "document.querySelectorAll('[role=dialog]').length === 1 && document.querySelector('.dlg.upd')?.contains(document.activeElement)";
    await until(focusedUpdate);
    if (!(await run(focusedUpdate))) lines.push("peek: Update replaces guide and takes focus: " + await run(`JSON.stringify({
      calls: window.__updateCalls ?? null, dialogs: [...document.querySelectorAll('[role=dialog]')].map(d => d.className),
      focus: document.activeElement.tagName + ' ' + document.activeElement.className
    })`));
    await press("Escape"); await sure("Escape closes Update", "!document.querySelector('.dlg')");
    for (const width of [1280, 900, 390]) {
      await size(width, 800); await go("/", "!!document.querySelector('.hrow')");
      await press("?", "?"); await sure("guide takes focus", "!!document.querySelector('.shortcuts') && document.querySelector('.shortcuts').contains(document.activeElement)");
      if (!(await run("document.querySelectorAll('[role=dialog]').length === 1 && document.querySelector('.shortcuts').contains(document.activeElement) && document.querySelector('#page').inert"))) lines.push("keys: guide focus at " + width);
      await press("Escape"); await sure("guide closes with Escape", "!document.querySelector('.shortcuts')");
      for (const [key, path] of [["2", "/backlog"], ["3", "/done"], ["1", "/"]]) { await press(key, key); await until("location.pathname === " + JSON.stringify(path)); if (!(await run("location.pathname === " + JSON.stringify(path)))) lines.push("keys: " + key + " at " + width); }
    }
    await size(1280, 800); await go("/", "!!document.querySelector('.hrow')");
    await press("g", "g"); await sure("group switches", "location.search.includes('group=status')");
    await press("t", "t"); if (!(await run("!!localStorage.getItem('forge.theme')"))) lines.push("keys: theme");
    await press("\\", "\\"); if (!(await run("localStorage.getItem('forge.rail') === 'slim'"))) lines.push("keys: rail");
    await run("localStorage.removeItem('forge.theme'); localStorage.removeItem('forge.rail')");
    await go("/", "!!document.querySelector('.hrow')");
    await run("document.querySelector(\"a.htt[href*='feat-x']\").click()"); await until("!!document.querySelector('.track.peek [role=tab]')");
    await press("]", "]"); await sure("next tab", "document.querySelector('[role=tab][aria-selected=true]')?.textContent.includes('Design')");
    await press("[", "["); await sure("back to Chat", "document.querySelector('[role=tab][aria-selected=true]')?.textContent.includes('Chat')");
    const marks = await run(`(() => {
      const chat = document.querySelector('.chat'), live = document.querySelector('#live');
      const links = [...document.querySelectorAll('[data-content="design"]')], old = [chat.dataset.ready, live.outerHTML];
      chat.dataset.ready = 'false'; live.hidden = false; live.dataset.target = 'design';
      const replay = links.map(a => getComputedStyle(a, '::after').content);
      chat.dataset.ready = 'true';
      const active = links.map(a => [getComputedStyle(a, '::after').content, getComputedStyle(a.querySelector('.i')).color, getComputedStyle(a.querySelector('.content-status'), '::after').content]);
      chat.dataset.ready = old[0]; live.outerHTML = old[1];
      return { replay, active };
    })()`);
    if (!marks || marks.replay.some(x => x.includes('◔')) || marks.active.some(x => !x[0].includes('◔') || !x[2].includes('active'))) lines.push("track: live markers and replay " + JSON.stringify(marks));
    await sure("chat is ready to type", "!!document.querySelector('.compose textarea') && document.querySelector('.compose textarea').checkVisibility()");
    await run("document.querySelector('.compose textarea').focus()");
    await sure("chat takes focus", "document.activeElement === document.querySelector('.compose textarea')");
    for (const key of "123[]xgt?") await press(key, key);
    await sure("chat owns shortcuts", "document.querySelector('.compose textarea')?.value.includes('123[]xgt?') && !document.querySelector('.dlg') && location.search.includes('tab=chat')");
    await run("document.activeElement.blur()");
    await press("[", "["); await sure("previous tab wraps", "document.querySelector('[role=tab][aria-selected=true]') === document.querySelector('[role=tab]:last-child')");
    await press("[", "["); await sure("previous tab", "document.querySelector('[role=tab][aria-selected=true]')?.textContent.includes('PR')");
    await press("]", "]"); await sure("next tab", "document.querySelector('[role=tab][aria-selected=true]')?.textContent.includes('Terminal')");
    await press("]", "]"); await sure("Chat before expansion", "document.querySelector('[role=tab][aria-selected=true]')?.textContent.includes('Chat')");
    await sure("Chat restores draft focus", "document.activeElement === document.querySelector('.compose textarea') && document.activeElement.value.includes('123[]xgt?')");
    await press("Escape"); await sure("Escape leaves the draft", "!document.activeElement.matches('textarea') && !!document.querySelector('.track.peek')");
    await press("x", "x"); await sure("expansion preserves tab", "!!document.querySelector('.track.page') && location.search.includes('tab=chat')");
    if (!(await run("!!document.querySelector('.track.page')"))) lines.push("keys: full page");
    await go("/", "!!document.querySelector('.hrow')");
    await run("(() => { const f = window.fetch; window.__posts = []; window.fetch = (u, o) => { if (o?.method === 'POST') __posts.push(u); return f(u, o); }; })()");
    // A tap on its way: Merge, its confirm, and Merge again. The button says so at once, follows the step, and keeps the look when the row under it is drawn again.
    const said = (text) => "(() => { const b = document.querySelector('.dlg.small button.danger'); return b?.textContent === " + JSON.stringify(text) + " && b.ariaDisabled === 'true' && b.classList.contains('going') && b.getAttribute('aria-busy') === 'true'; })()";
    await step("Merge", [".hrow form[action='/answer'] button", "Merge"], "!!document.querySelector('.dlg.small button.danger')");
    await size(390, 500);
    await sure("Merge confirmation focus and background", "document.activeElement.matches('.dlg.small .confirm a[data-close]') && document.querySelector('#page').inert");
    await usable("Cancel Merge", ".dlg.small .confirm a[data-close]"); await usable("confirm Merge", ".dlg.small button.danger");
    await step("Cancel Merge", [".dlg.small .confirm a", "Cancel"], "!document.querySelector('.dlg.small')");
    await size(1280, 800); await step("Merge again", [".hrow form[action='/answer'] button", "Merge"], "!!document.querySelector('.dlg.small button.danger')");
    const now = await run("(() => { document.querySelector('.dlg.small button.danger').click(); return " + said("Merging…") + "; })()");
    if (!now) lines.push("walk: a pressed Merge does not say Merging… at once");
    await until(said("Merging on GitHub…"));
    if (!(await run(said("Merging on GitHub…")))) lines.push("walk: a pressed Merge does not show the step of its tap");
    seeded.files.runs.find((r) => r.card === "c1").title = "Drawn again";
    await seeded.hooks.onChange();
    await until("document.querySelector('main').textContent.includes('Drawn again')");
    if (!(await run(said("Merging on GitHub…")))) lines.push("walk: a draw of the page took the look of a tap away");
    seeded.slow.open?.();
    await until("!document.querySelector('.dlg.small') && !document.querySelector('.going')");
    if (await run("!!document.querySelector('.dlg.small, .going, [aria-busy]')")) lines.push("walk: an answered tap still looks as if it runs");
    // A note whose row is closed while its POST runs: sent text does not come back, and text typed after the send stays.
    const more = ["[data-row*='c1'] .hmore"], note = "document.querySelector(\"[data-row*='c1'] .hopen :is(textarea, input[type=text])\")", shut = "!document.querySelector('.hopen')";
    const type = async (text) => { await run(note + ".focus()"); await send("Input.insertText", { text }); };
    const posted = () => until("!document.querySelector('.going') && window.__answered === true");
    await run("(() => { const f = window.fetch; window.fetch = async (u, o) => { if (o?.method !== 'POST') return f(u, o); window.__answered = false; const r = await f(u, o); setTimeout(() => { window.__answered = true; }, 200); return r; }; })()");
    for (const [what, meanwhile, want] of [
      ["closed", async () => {}, ""],
      ["closed and opened again", async () => { await step("the row, again", more, "!!" + note); }, ""],
      ["closed, with newer text", async () => { await step("the row, again", more, "!!" + note); await settle(); await run(note + ".select()"); await type("newer"); }, "newer"],
      ["closed, with newer text and closed again", async () => { await step("the row, again", more, "!!" + note); await settle(); await run(note + ".select()"); await type("newest"); await step("the row, closed again", more, shut); }, "newest"],
    ]) {
      await step("the row of a note", more, "!!" + note);
      await settle();
      await run(note + ".select()"); await type("please fix X");
      seeded.slow.open = null;
      await step("Send note", [".hopen .rq button", "Send note"], "!!document.querySelector('.going')");
      await step("the row, closed", more, shut);
      await meanwhile();
      for (let i = 0; i < 60 && !seeded.slow.open; i++) await new Promise((r) => setTimeout(r, 50));
      seeded.slow.open?.();
      await posted();
      await settle();
      if (await run(shut)) await step("the row, after its answer", more, "!!" + note);
      await settle();
      const got = await run(note + "?.value");
      if (got !== want) lines.push("walk: a note sent from a row that was " + what + " leaves '" + got + "' in the box, not '" + want + "'");
      await step("the row, closed at the end", more, shut);
    }
    // The same on a button in a row, with no confirm.
    await step("the row of Merge", ["[data-row*='c1'] .hmore"], "!!document.querySelector('.hopen .rq')");
    await step("Send back", [".hopen .rq form[action='/answer'] button", "Send back"], "[...document.querySelectorAll('[data-row] .going')].some((b) => b.textContent === 'Send back…')");
    seeded.slow.open?.();
    await until("!document.querySelector('.going')");
    if (await run("[...document.querySelectorAll('.rq button')].some((b) => b.textContent === 'Send back…')")) lines.push("walk: an answered Send back kept its doing word");
    // No place is up: Home is read again each minute, also with no "changed", so a place that comes up turns Start work on. While the default place is down, a row's button is there, off, with its reason.
    await send("Page.addScriptToEvaluateOnNewDocument", { source: "const si=window.setInterval;window.setInterval=(f,ms)=>{if(ms===60000)window.__minute=f;return si(f,ms)};const sf=window.fetch;window.fetch=async(u,o)=>{if(window.__fail&&String(u).startsWith('/api/backlog'))throw new Error('down');if(window.__noTrack&&String(u).startsWith('/api/track')){window.__tries=(window.__tries||0)+1;throw new Error('down')}return sf(u,o)}" });
    const allUp = seeded.A.up, down = () => false, startOn = "!!document.querySelector('.htop a.hb.key')", startsOff = "!!document.querySelector('.htop button.hb.key[disabled]')";
    const minute = async () => { await run("__minute()"); await new Promise((r) => setTimeout(r, 300)); };
    seeded.A.up = down;
    await send("Page.navigate", { url: base + "/" });
    await until(startsOff);
    if (!(await run(startsOff))) lines.push("walk: with no place up, Start work is not off");
    seeded.A.up = (how) => how === "forge";
    await minute(); await until(startOn);
    if (!(await run(startOn))) lines.push("walk: a place that came up left Start work off");
    const stepOff = "!!document.querySelector('[data-row] button[disabled][title=\"No Herdr window is open on this machine.\"]')";
    if (!(await run(stepOff))) lines.push("walk: with the default place down, no row's button is off with its reason");
    seeded.A.up = allUp;
    // A track whose read failed is read again on the minute, also while the stream is open and says nothing.
    const { identifier } = await send("Page.addScriptToEvaluateOnNewDocument", { source: "window.__noTrack=true" });
    await send("Page.navigate", { url: base + "/track?repo=/r/forge&path=/w/feat-x" });
    const lost = "!!document.querySelector('.track.page [data-empty=failed]')", drawn = "!!document.querySelector('.track.page .tabs')";
    await until("window.__tries >= 2"); // the load, then the one "changed" of the new stream: after it only the minute reads again
    await settle();
    await run("window.__noTrack = false"); await new Promise((r) => setTimeout(r, 300));
    if (!(await run(lost))) lines.push("walk: a failed read of a track does not say so");
    await minute(); await until(drawn);
    if (!(await run(drawn))) lines.push("walk: the minute did not read a track whose read failed");
    // The rail beside a track has a Refresh of its own: it reads again and leads nowhere. The answer is the server's own words for it; a real one would read the seeded repositories anew.
    const spun = "document.querySelector('.hrail form[action=\"/refresh\"] button')";
    await run("{ const real = window.fetch; window.fetch = (u, o) => (String(u) === '/refresh' ? (window.__spun = true, Promise.resolve(new Response(JSON.stringify({ ok: true, location: '/?repo=%2Fr%2Fforge' }), { headers: { 'content-type': 'application/json' } }))) : real(u, o)); }");
    await run(spun + ".click()"); await until("window.__spun && !" + spun + "?.ariaDisabled"); await settle();
    if (!(await run("location.pathname === '/track' && " + drawn))) lines.push("walk: Refresh in the rail left the track");
    await send("Page.removeScriptToEvaluateOnNewDocument", { identifier });
    // The Backlog: a failed read keeps the rows of the same search, and never the rows of another one.
    await send("Page.navigate", { url: base + "/backlog" });
    const issues = "document.querySelectorAll('#bl li').length", unread = "!!document.querySelector('.hnil[data-empty=unread]')";
    await until(issues + " > 12");
    await run("window.__fail = true"); await minute();
    if (!(await run(issues + " > 12"))) lines.push("walk: a failed read of the same search dropped the rows");
    await run("document.querySelector('.hsearch [name=q]').focus()");
    await send("Input.insertText", { text: "number" }); await press("Enter", "\r");
    await until(unread);
    if (!(await run(unread))) lines.push("walk: a search whose read failed keeps the rows of the earlier one");
    // Enter never presses the button of a selected row that the search box hides.
    await send("Page.navigate", { url: base + "/backlog" });
    await until(issues + " > 12");
    await press("j", "j");
    await run("window.__cur = document.querySelector('.cur').dataset.row"); // by its key: a draw takes the mark from a hidden row
    await run("document.querySelector('.hsearch [name=q]').focus()");
    await send("Input.insertText", { text: "number 7" });
    await run("document.activeElement.blur()");
    const curHid = "[...document.querySelectorAll('[data-row]')].some((e) => e.dataset.row === window.__cur && e.hidden)";
    await until(curHid);
    if (!(await run(curHid))) lines.push("walk: the search box does not hide the selected row");
    await press("Enter", "\r"); await new Promise((r) => setTimeout(r, 300));
    if (await run("location.pathname !== '/backlog' || !!document.querySelector('.dlg')")) lines.push("walk: Enter pressed the button of a hidden row");
    // The Start work dialog on a wide screen and on a phone with its keyboard up: what is off says why, the button says what is missing, and it is always on the screen.
    const say = "document.querySelector('.wfoot button').textContent + (document.querySelector('.wfoot button').disabled ? ' (off)' : '')", field = "document.querySelector('.wk textarea')";
    const is = async (what, expr, want) => { await until("(" + expr + ") === " + JSON.stringify(want), 3000); const got = await run(expr); if (got !== want) lines.push("start: " + what + ": " + JSON.stringify(got) + ", not " + JSON.stringify(want)); };
    const place = (key) => "document.querySelector('.wk [data-pick=place][value=" + key + "]')", typeIn = (text) => run("(() => { const t = " + field + "; t.value = " + JSON.stringify(text) + "; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
    const notes = "[...document.querySelectorAll('.wk .wbad')].map((n) => n.textContent).join()", plate = "[...document.querySelectorAll('.wis [aria-pressed=true]')].map((n) => n.textContent).join()", closed = "!document.querySelector('.wk')";
    // A place that is off looks off, in the theme that is drawn: its name has less contrast than that of a place that is on, its reason has at least 4.5:1, and the pointer changes nothing.
    const looks = "(() => { const px = (c) => { const x = new OffscreenCanvas(1, 1).getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3); }, lum = (c) => px(c).map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0), css = (e) => getComputedStyle(e), back = lum(css(document.querySelector('.wk')).backgroundColor), ratio = (e) => { const l = lum(css(e).color); return (Math.max(l, back) + 0.05) / (Math.min(l, back) + 0.05); }; const off = document.querySelector('.wwh :disabled'), on = document.querySelector('.wwh button:not(:disabled):not([aria-pressed=true])'); return [ratio(off.querySelector('b')) < ratio(on.querySelector('b')) / 2, ratio(off.querySelector('small')) >= 4.5, css(off).cursor, css(off).backgroundColor].join(' '); })()";
    const snap = async (what, width) => { if (shots) for (const theme of ["dark", "light"]) { await run("document.documentElement.dataset.theme = " + JSON.stringify(theme) + "; new Promise((r) => setTimeout(r, 300))"); writeFileSync(join(shots, ["start", what, width, theme].join("-") + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64")); } };
    for (const [width, height, keyboard] of [[1280, 800, 0], [390, 844, 336]]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 900 });
      seeded.down.add("forge");
      await run("localStorage.removeItem('forge.start')"); // the last choices of the walk before
      await send("Page.navigate", { url: base + "/start?repo=/r/forge" });
      await is("In Forge when it is off, " + width, place("forge") + "?.disabled + ' ' + " + place("forge") + "?.querySelector('small').textContent", "true Forge can’t reach agents on this machine.");
      const spot = await run("(() => { const b = " + place("forge") + ".getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()");
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", ...spot });
      for (const theme of ["light", "dark"]) { await run("document.documentElement.dataset.theme = " + JSON.stringify(theme)); await is("a place that is off looks off, its reason can be read and the pointer changes nothing, " + theme + " " + width, looks, "true true not-allowed rgba(0, 0, 0, 0)"); }
      await run("delete document.documentElement.dataset.theme");
      await is("the button of an empty dialog, " + width, say, "Say what to do first (off)");
      await is("the text box has the focus, " + width, "document.activeElement === " + field, true);
      await typeIn("Fix the margin");
      await is("the button with text, " + width, say, "Start");
      // A pasted picture: it is saved, what is sent names it, it is still there when the dialog opens again, and its x takes it away. The upload goes to the server, the start does not.
      const shown = "[...document.querySelectorAll('.wth.ok img')].map((i) => i.alt).join()";
      await run("window.__sent = window.__id = null; window.__fetch ??= window.fetch; window.fetch = async (u, o) => { if (o?.method !== 'POST') return window.__fetch(u, o); if (String(u) === '/start/upload') { const r = await window.__fetch(u, o); window.__id = (await r.clone().json()).id; return r; } window.__sent = String(o.body); return new Response(JSON.stringify({ ok: false, toast: { title: 'No', text: 'No.' } }), { headers: { 'content-type': 'application/json' } }); }");
      await run("(async () => { const c = document.createElement('canvas'), data = new DataTransfer(); data.items.add(new File([await new Promise((r) => c.toBlob(r))], 'pasted.png', { type: 'image/png' })); " + field + ".dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true })); })()");
      await is("a pasted picture is saved, " + width, shown, "pasted.png");
      await is("Start with a picture, " + width, say, "Start");
      await run("document.querySelector('.wfoot button').click()"); await until("window.__sent !== null");
      await is("what is sent names the picture, " + width, "new URLSearchParams(window.__sent).getAll('image').join() === window.__id && !!window.__id", true);
      await run("window.fetch = window.__fetch");
      await press("Escape"); await until(closed);
      await is("the focus when a dialog that no control opened closes, " + width, "document.activeElement.tagName", "H1");
      await press("n", "n");
      await is("the picture is there when the dialog opens again, " + width, shown, "pasted.png");
      await run("document.querySelector('.wth button').click()");
      await is("its x takes it away, " + width, "document.querySelectorAll('.wth').length", 0);
      await is("Start after it, " + width, say, "Start"); // the choices of the dialog that opened again have come: until then the button is off, and the next tap would do nothing
      if (keyboard) {
        const covered = (px) => run("Object.defineProperty(visualViewport, 'height', { configurable: true, get: () => innerHeight - " + px + " }); visualViewport.dispatchEvent(new Event('resize'))"), foot = "Math.round(document.querySelector('.wk').getBoundingClientRect().bottom)";
        await covered(keyboard);
        await is("the end of the dialog above a keyboard", foot, height - keyboard);
        await is("the button above a keyboard", "(() => { const b = document.querySelector('.wfoot button'), r = b.getBoundingClientRect(), x = document.querySelector('.wx').getBoundingClientRect(), t = " + field + ".getBoundingClientRect(); return b.contains(document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2)) && r.bottom <= " + (height - keyboard) + " && x.top >= 0 && t.top >= x.bottom && t.bottom <= r.top; })()", true);
        await run("document.querySelector('.wb').scrollTop = 9999; window.__at = document.querySelector('.wb').scrollTop; visualViewport.dispatchEvent(new Event('scroll'))");
        await is("a scroll with the keyboard up does not go back to the text box", "window.__at > 0 && document.querySelector('.wb').scrollTop === window.__at", true);
        await covered(0);
        await is("the end of the dialog with no keyboard", foot, height);
      }
      // The terminal closes after the dialog was read: the refusal is under its question, and nothing that was typed goes, not even when the dialog closes.
      seeded.down.delete("forge"); seeded.down.add("terminal");
      await run("document.querySelector('.wfoot button').click()");
      await is("a refusal at its question, " + width, "document.querySelector('.wk [aria-label=\"Where it works\"] .wbad')?.textContent", "No Herdr window is open on this machine.");
      await is("the button after it, " + width, say, "Pick where it works (off)");
      await run("document.querySelector('.wx').click()"); // directly after the refusal, before any other choice
      await until(closed);
      await press("n", "n");
      await is("the text when it opens again directly after a refusal, " + width, field + "?.value", "Fix the margin");
      await is("no other place is picked for the person, " + width, say, "Pick where it works (off)");
      await run(place("forge") + ".click()");
      await is("another place, " + width, say, "Start");
      await is("the reason of an agent that Forge has not, " + width, "[...document.querySelectorAll('.wk .wnote')].map((n) => n.textContent).join()", "Forge cannot start Codex. Pick another agent or another place.");
      // The picked issue has its plate while the list is not read, and one that closes stays picked, marked, until the person taps it.
      const issues = seeded.issues(null);
      await send("Page.navigate", { url: base + "/start?repo=/r/forge&issue=5" });
      await is("the plate of an issue while GitHub does not answer, " + width, plate, "#5 ");
      seeded.issues(issues);
      seeded.down.clear();
      await send("Page.navigate", { url: base + "/start?repo=/r/forge&issue=5" });
      await is("the plate of the picked issue, " + width, plate, "#5 Issue number 5");
      await run(place("terminal") + ".click()");
      await is("the button with an issue, " + width, say, "Start");
      await typeIn("Keep the old route");
      seeded.issues((list) => list.filter((i) => i.number !== 5)); seeded.down.add("terminal");
      await run("document.querySelector('.wfoot button').click()");
      await is("the plate of an issue that closed, " + width, plate, "#5 is not open now");
      await is("the button then, " + width, say, "Pick an open issue, or remove #5 (off)");
      await run("document.querySelector('.wis [aria-pressed=true]').click()");
      await is("the plate after a tap, " + width, plate, "");
      await run(place("forge") + ".click()");
      await is("the text alone, " + width, say, "Start");
      await is("the text after all that, " + width, field + ".value", "Keep the old route");
      seeded.issues(issues); seeded.down.clear();
      // The reason that the button names is on the screen, not under the fold: an agent that the place cannot start, and a refusal.
      const inSight = (sel) => "(() => { const n = document.querySelector(" + JSON.stringify(sel) + "), b = document.querySelector('.wb').getBoundingClientRect(), r = n?.getBoundingClientRect(); return !!n && r.height > 0 && r.top >= b.top - 1 && r.bottom <= b.bottom + 1; })()", top = () => run("document.querySelector('.wb').scrollTop = 0");
      await send("Page.navigate", { url: base + "/start?repo=/r/forge" });
      await until("!!" + place("terminal"));
      await typeIn("Fix the margin");
      await run("(() => { const s = document.querySelector('.wk select[data-pick=kind]'); s.value = 'codex'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
      await run(place("terminal") + ".click()");
      await is("the button with Codex in the terminal, " + width, say, "Start");
      await snap("ready", width);
      await top();
      await run(place("forge") + ".click()");
      await is("the button with an agent that is off, " + width, say, "Pick another agent (off)");
      await is("the reason of that agent stands beside the button, once, on the screen, " + width, "(() => { const p = document.querySelector('.wfoot .said'), r = p.getBoundingClientRect(), hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return p.textContent + (hit === p && r.bottom <= innerHeight ? '' : ' (hidden)') + document.querySelectorAll('.wk .wnote').length; })()", "Forge cannot start Codex. Pick another agent or another place.0");
      await snap("agent-off", width);
      await run(place("terminal") + ".click()");
      await is("the button with the terminal again, " + width, say, "Start");
      await run("document.querySelector('.wb').scrollTop = 9999");
      seeded.down.add("terminal");
      await run("document.querySelector('.wfoot button').click()");
      await is("the button after a refusal, " + width, say, "Pick where it works (off)");
      await is("a refusal is on the screen, " + width, inSight(".wk .wbad"), true);
      await snap("refused", width);
      await send("Page.navigate", { url: base + "/start?repo=/r/forge" });
      await is("the button when the place is off from the start, " + width, field + "?.value + ' ' + " + say, " Say what to do first (off)");
      await typeIn("Fix the margin");
      await is("the button with text then, " + width, say, "Pick where it works (off)");
      await snap("place-off", width);
      seeded.down.clear();
      // Closing gives the focus back to what opened the dialog. A text stays with its own repository.
      const opens = async (what, path, sel) => {
        await send("Page.navigate", { url: base + path });
        await until("!!document.querySelector(" + JSON.stringify(sel) + ")");
        await run("(window.__from = document.querySelector(" + JSON.stringify(sel) + ")).click()");
        await is(what + " opens the dialog", "!!" + field, true);
        await until("!document.querySelector('.wbones')");
        await press("Escape");
        await until(closed);
        await is("the focus after " + what + ", " + width, "document.activeElement === window.__from", true);
      };
      const second = "[aria-label='Start work in second-repository']";
      if (keyboard) await opens("the round +", "/", ".hbar a.round");
      else for (const [what, path, sel] of [["the top button", "/", ".htop a[data-start]"], ["a Backlog row", "/backlog", ".his a[data-do]"], ["a repo's +", "/", "a.hplus"]]) await opens(what, path, sel);
      await opens("an idle repo's button", "/", second);
      await run("window.__from.click()"); await until("!!" + field); await typeIn("For the second");
      await press("Escape"); await until(closed);
      await run("document.querySelector(\"[aria-label='Start work in forge']\").click()");
      await is("another repo's text, " + width, field + "?.value", "");
      await press("Escape"); await until(closed);
      await run("window.__from.click()");
      await is("a repo's own text, " + width, field + "?.value", "For the second");
      // Each repository has its own text and its own tick at "Also open an issue": what the dialog shows after a tap on another repo is what is sent, also when both texts are the same and the fields were used.
      const tick = "document.querySelector('.walso input')", repoPlate = (root) => "document.querySelector('.wk [data-pick=repo][value=\"" + root + "\"]')", loaded = "!!document.querySelector('.wwh')";
      const roots = seeded.repos.slice(0, 2).map((r) => r.root);
      await run("window.__sent = null; window.__fetch ??= window.fetch; window.fetch = (u, o) => o?.method === 'POST' ? (window.__sent = String(o.body), Promise.resolve(new Response(JSON.stringify({ ok: false, toast: { title: 'No', text: 'No.' } }), { headers: { 'content-type': 'application/json' } }))) : window.__fetch(u, o)");
      await until(loaded); await typeIn("Same words"); await run(tick + ".click()"); // the second repository: ticked
      await press("Escape"); await until(closed);
      await run("document.querySelector(\"[aria-label='Start work in forge']\").click()"); await until(loaded);
      await typeIn("Same words"); await run(tick + ".click()"); await run(tick + ".click()"); // the first one: ticked, then not
      await press("Escape"); await until(closed);
      await run("document.querySelector(\"[aria-label='Start work in forge']\").click()"); await until(loaded);
      await typeIn("Same words and more"); await run(tick + ".click()"); await run(tick + ".click()");
      await run(repoPlate(roots[1]) + ".click()"); await until(loaded);
      await is("the text and the tick of the other repo, " + width, field + ".value + ' ' + " + tick + ".checked", "Same words true");
      await is("its button, " + width, say, "Start");
      await run("document.querySelector('.wfoot button').click()"); await until("window.__sent !== null");
      await is("what is sent is what is shown, " + width, "(() => { const b = new URLSearchParams(window.__sent); return b.get('repo') + ' ' + b.get('title') + ' ' + b.get('also'); })()", roots[1] + " Same words on");
      await run("window.fetch = window.__fetch");
      await press("Escape"); await until(closed);
      await run("window.__from.click()"); await until(loaded); await typeIn("For the second"); // as it was
      // The repository goes away while its dialog is open, and its button with it: the focus goes to the heading. The next dialog forgets that repository, says so, and stays open.
      const gone = seeded.repos.splice(1, 1);
      await seeded.hooks.onChange();
      await until("!document.querySelector(" + JSON.stringify(second) + ")");
      await press("Escape"); await until(closed);
      await is("the focus when what opened the dialog is gone, " + width, "document.activeElement.tagName", "H1");
      await press("n", "n");
      await is("a repo that is gone, " + width, notes, "second-repository is not here any more. Pick another repo.");
      await until("!document.querySelector('.wbones')");
      await is("no repo is picked, and the dialog stays, " + width, say + " + document.querySelectorAll('.wk [data-pick=repo][aria-pressed=true]').length + " + field + ".value", "Pick a repo first (off)0For the second");
      seeded.repos.splice(1, 0, ...gone);
    }
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    const stray = await run("JSON.parse(sessionStorage['forge.typed'] ?? '[]').map(([k]) => JSON.parse(JSON.parse(k)[0])).filter((name) => name.length < 3).length"); if (stray) lines.push("walk: " + stray + " typed texts are kept under a name that no form has");
    // Start work: the button follows the step, and the line beside it says nothing: a step is said in one place. Last: the refresh after it empties the seed.
    const starts = "(() => { const b = document.querySelector('form.start .wfoot button'); return b?.textContent === 'Opening the agent…' && b.classList.contains('going') && document.querySelector('form.start .said').textContent === ''; })()";
    // The page's stream opens only after the tap is at its step, as on a slow machine (#894).
    let letGo; seeded.hooks.hold = new Promise((r) => { letGo = r; }); seeded.slow.open = null;
    await send("Page.navigate", { url: base + "/start?repo=/r/forge&draft=web-home" });
    await until("document.querySelector('form.start .wfoot button')?.disabled === false"); // drawn first, and on once the dialog's data came
    if (!(await run("(() => { const b = document.querySelector('form.start .wfoot button'); b.click(); return b.textContent === 'Starting…' && b.ariaDisabled === 'true'; })()"))) lines.push("walk: a pressed Start does not say Starting… at once");
    for (let i = 0; i < 60 && !seeded.slow.open; i++) await new Promise((r) => setTimeout(r, 50));
    letGo();
    await until(starts);
    if (!(await run(starts))) lines.push("walk: Start work does not show the step of its tap");
    seeded.slow.open?.();
    await until("!document.querySelector('form.start')");
    if (await run("!!document.querySelector('form.start')")) lines.push("walk: a start that worked left its dialog open");
  }
}

// The icon picker (part of the Settings walk): every icon is seen, found by a word, tapped and saved, and each page draws the chosen one.
async function iconWalk({ lines, seeded, base, send, run, until, open, expect, save, input }) {
  const lucide = JSON.parse(readFileSync(new URL("./vendor/lucide.json", import.meta.url), "utf8")), longest = Object.keys(lucide).reduce((a, b) => (b.length > a.length ? b : a));
  const size = async (width) => { await send("Emulation.setTouchEmulationEnabled", { enabled: width === 390 }); await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: width === 390 }); };
  // Whether every element of the list draws the rocket of the vendored file, and there is one.
  const rockets = (list) => `(() => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.innerHTML = ${JSON.stringify(lucide.rocket[0])}; const all = ${list}; return all.length > 0 && all.every((e) => e && e.innerHTML === s.innerHTML); })()`;
  const button = (text) => `[...document.querySelectorAll(".inow button, .ipick button")].find((b) => b.textContent === ${JSON.stringify(text)})`;
  const radio = (name) => `document.querySelector('.igrid input[aria-label="${name}"]')`;
  const rail = `[...document.querySelectorAll('.settings aside a[href*="repo=%2Fr%2Fforge"] svg.i')]`;
  // A click at the middle: what lies on top there gets it.
  const clickAt = async (el) => {
    const { x, y } = await run(`(() => { const e = ${el}; e.scrollIntoView({ block: "center" }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; })()`);
    for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
  };
  const enter = async (el) => {
    await run(el + ".focus()");
    for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, ...(type === "keyDown" && { text: "\r" }) });
  };
  for (const width of [390, 1280]) {
    seeded.settings.icon = undefined;
    await size(width);
    await open("?repo=/r/forge", ".inow");
    if (width === 1280) await expect(rail + ".length === 1 && !!" + rail + "[0].innerHTML", "the rail draws no icon of the repository");
    const blocked = width === 390; // once: the file cannot be read, then it can
    if (blocked) await send("Network.setBlockedURLs", { urls: ["*/vendor/lucide.json"] });
    await clickAt(button("Change"));
    if (blocked) {
      await expect("!!" + button("Try again"), "no way to read the icons again");
      await send("Network.setBlockedURLs", { urls: [] });
      await clickAt(button("Try again"));
    }
    const all = "document.querySelectorAll('.igrid input').length > 2000";
    await until(all, 8000);
    await expect(all, "the picker shows too few icons");
    const small = await run(`[...document.querySelectorAll(".igrid label")].slice(0, 12).filter((l) => { l.scrollIntoView({ block: "center" }); const b = l.getBoundingClientRect(); return b.width < 44 || b.height < 44 || document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2) !== l.querySelector("input"); }).map((l) => l.title).join()`);
    if (small) lines.push("Settings: icons too small to tap, or covered, at " + width + ": " + small);
    if (await run("[document.documentElement, document.querySelector('.settings main')].some((e) => e.scrollWidth > e.clientWidth)")) lines.push("Settings: the open picker scrolls sideways at " + width);
    await input("Find an icon", "launch");
    await expect("!!" + radio("rocket") + " && document.querySelectorAll('.igrid input').length < 100", "launch does not find rocket");
    await clickAt(radio("rocket"));
    await expect("document.querySelector('.inow b').textContent === 'rocket' && !!document.querySelector('.inow svg').innerHTML", "a tap does not pick rocket at " + width);
    if (shots) writeFileSync(join(shots, "settings-icons-" + width + ".png"), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    const before = seeded.settings.saved;
    await enter(radio("rocket"));
    await enter("document.querySelector('.ipick input[type=search]')");
    await new Promise((r) => setTimeout(r, 300));
    if (seeded.settings.saved !== before) lines.push("Settings: Enter in the picker sent the form");
    await save();
    await until("!!document.querySelector('h1') && /^(Review|Saved on)/.test(document.querySelector('h1').textContent)");
    if (await run("document.querySelector('h1').textContent.startsWith('Review')")) await save();
    await expect("document.body.innerText.includes('Saved on')", "save the icon");
    if (JSON.stringify(seeded.settings.saved?.values) !== '{"icon":"rocket"}') lines.push("Settings: the icon save sent " + JSON.stringify(seeded.settings.saved?.values));
    if (width === 1280) await expect(rockets(rail), "the rail does not follow the saved icon");
  }
  seeded.settings.icon = longest;
  await size(390);
  await open("?repo=/r/forge", ".inow");
  if (!await run(`(() => { const e = ${button("Change")}; e.scrollIntoView({ block: "center" }); const b = e.getBoundingClientRect(); return b.left >= 0 && b.right <= innerWidth && document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2) === e; })()`)) lines.push("Settings: Change is out of reach beside " + longest);
  // A fresh page with no picker opened: only the answer's art can draw the icon.
  seeded.settings.icon = "rocket";
  await size(1280);
  for (const [path, list] of [
    ["/", `[...document.querySelectorAll("#repos a, .hgh, .fnm")].filter((e) => e.textContent.trim().startsWith("forge")).map((e) => e.querySelector("svg.i"))`],
    ["/start?repo=/r/forge", `[document.querySelector('.wpl button[value="/r/forge"] svg.i')].filter((e) => e)`],
    ["/track?repo=/r/forge&path=/w/feat-x", `[document.querySelector(".thd .tl b")?.previousElementSibling].filter((e) => e)`],
    ["/settings?repo=/r/forge", rail + ".concat([...document.querySelectorAll('.inow svg')])"],
  ]) {
    await send("Page.navigate", { url: base + path });
    await until(rockets(list), 8000);
    if (!await run(rockets(list))) lines.push("Settings: " + path + " does not draw the rocket: " + await run(list + ".map((e) => e?.outerHTML.slice(0, 200)).join(' | ')"));
  }
}

async function check(chrome, walk) {
  const dir = mkdtempSync(join(tmpdir(), "layout-check-")), picDir = mkdtempSync(join(tmpdir(), "layout-pictures-")), png = join(realpathSync(picDir), "shot.png");
  writeFileSync(png, flatPng());
  let server, proc, ws;
  try {
    const seeded = build(png, realpathSync(picDir));
    server = await serve({ port: 0, allow: [], origin: "", app: seeded.app });
    const base = "http://127.0.0.1:" + server.servers[0].address().port, releaseBase = "http://127.0.0.1:" + server.release[0].address().port;
    proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + dir, "--no-first-run", "--no-sandbox", "--disable-gpu", "about:blank"], { stdio: "ignore" });
    let port;
    for (let i = 0; i < 300 && !port; i++) { await new Promise((r) => setTimeout(r, 100)); try { port = readFileSync(join(dir, "DevToolsActivePort"), "utf8").split("\n")[0]; } catch {} }
    if (!port) throw new Error("Chrome did not start");
    const pages = await (await fetch("http://127.0.0.1:" + port + "/json")).json();
    ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = () => j(new Error("DevTools socket failed")); });
    let id = 0; const wait = new Map(), events = [];
    ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id) { wait.get(d.id)?.(d); wait.delete(d.id); } else events.push(d); };
    const send = async (method, params = {}, sessionId) => {
      const reply = await new Promise((resolve) => { wait.set(++id, resolve); ws.send(JSON.stringify({ id, method, params, sessionId })); });
      if (reply.error) throw new Error(method + ": " + reply.error.message);
      return reply.result;
    };
    const run = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;
    const settle = () => run("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 50))))"); // Preact's effects run after the next frame
    const until = async (cond, ms = 3000) => { const t = Date.now(); while (Date.now() - t < ms && !(await run(cond))) await new Promise((r) => setTimeout(r, 50)); };
    await send("Page.enable"); await send("Log.enable"); await send("Runtime.enable"); await send("Network.enable");
    await send("Page.addScriptToEvaluateOnNewDocument", { source: "window.__es=0;window.EventSource=class extends EventSource{constructor(u){super(u);window.__es++}};window.__csp=[];addEventListener('securitypolicyviolation',e=>__csp.push(e.violatedDirective+' blocked '+(e.blockedURI||'inline')));window.__messages=[];addEventListener('message',e=>__messages.push(e.data));if(!sessionStorage['walk.saved'])Object.defineProperty(window,'caches',{value:{open:()=>Promise.reject(new Error('off'))}})" });
    // The track waits for an answer to a request of its own (rq9), or not.
    const asks = (on) => { const l = seeded.files.requests, i = l.findIndex((r) => r.id === "rq9"); if (i >= 0) l.splice(i, 1); if (on) l.push({ ...l.find((r) => r.id === "rq1"), id: "rq9", run_card: "c9", questions: [{ text: "The preview is ready. Should the change include archived invoices from every account, including accounts that are no longer active?" }] }); Object.assign(seeded.run, { runState: on ? "ready" : undefined, actor: on ? "human" : undefined }); };
    await walk({ seeded, asks, base, releaseBase, png, events, send, run, until, settle });
  } finally {
    try { ws?.close(); } catch {}
    proc?.kill();
    if (server) { server.servers.forEach((s) => s.closeAllConnections?.()); await server.close(); }
    await new Promise((r) => setTimeout(r, 300));
    rmSync(picDir, { recursive: true, force: true });
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); // Chrome can still write there for a moment
  }
}

process.exit(await main());
