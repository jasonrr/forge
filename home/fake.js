// Test helper: a real loader core over a fake adapter. The pattern of fake() in load.test.js, copied here: importing a test file would run its tests.
import { digest } from "./adapter.js";
import { createLoader, emptyData } from "./load.js";
import { PLACES } from "./model.js";

// run(cmd, args, opts) gives a part of { code, stdout, stderr }, or an Error to reject with. The default command exits 1: a failed command changes nothing in the core.
export function fakeCore(over = {}, run = () => ({})) {
  const store = new Map(), calls = [], opened = [], focused = [], files = new Map();
  const A = {
    exec: async (cmd, args, opts = {}) => { calls.push({ cmd, args, opts }); const v = await run(cmd, args, opts); if (v instanceof Error) throw v;
      if (cmd === "git" && args.includes("--show-current")) return { code: 0, stdout: core.repos.flatMap((r) => r.data.worktrees).find((w) => w.path === opts.cwd)?.branch ?? "", stderr: "", ...(v.branch != null ? { stdout: v.branch } : {}) }; // the branch the seeded data names; { branch } gives another
      return { code: 1, stdout: "", stderr: "", ...v }; },
    cache: { get: (k) => store.get(k), set: (k, v) => { if (v === null) store.delete(k); else store.set(k, v); } },
    home: () => "/home/u",
    directoryId: async (path) => path,
    readText: async (path) => { if (files.has(path)) return files.get(path); throw Object.assign(new Error("no file " + path), { code: "ENOENT" }); },
    isStale: (e) => e?.code === "STALE",
    writeText: async (path, text, expected) => { if ((files.get(path) ?? null) !== expected) throw Object.assign(new Error("stale"), { code: "STALE" }); files.set(path, text); },
    scratch: async () => "/tmp/s",
    folders: async () => ({ groups: [], machines: [], ready: true }),
    agents: () => [],
    agentKinds: async () => null,
    first: "terminal",
    terminal: () => ({ name: "herdr-app", where: "a Herdr pane", off: PLACES.terminal.off, says: PLACES.terminal.text }),
    setTerminal: () => {},
    kindsOf: async () => [{ key: "claude", name: "Claude Code", run: ["claude"], installed: true }],
    openAgent: async (o) => { opened.push(o); return { folder: o.folder }; },
    focus: async (address) => { focused.push(address); },
    offOf: () => null,
    events: async () => [],
    up: () => true,
    missed: () => [],
    relays: () => [],
    stream: (cmd, args) => fakeStream().make(cmd, args),
    look: async () => {},
    poll: async () => {},
    digest,
    ...over,
  };
  const core = createLoader(A), load = core.loadMuster.bind(core);
  // The default command fails, and Pause and the next step refuse after a failed read: a test of that gives its own loadMuster. A failed read here
  // leaves the seeded entry as it was (the real one marks it, #867): the seeded entry stands for the engine's answer.
  core.loadMuster = async (on, ...a) => { const k = "forge.muster." + (on ?? ""), was = store.get(k); if (await load(on, ...a) === false) A.cache.set(k, was ?? null); };
  return { core, A, store, calls, opened, focused, files };
}

// A fake of the adapter's stream(cmd, args): make(cmd, args) plays the given lines to onLine (then calls onEnd when end is true) and records the stream in made.
export function fakeStream(lines = [], { end = false } = {}) {
  const made = [];
  const make = (cmd, args) => {
    const fns = { line: [], end: [] }, s = { cmd, args, stopped: false, onLine: (fn) => fns.line.push(fn), onEnd: (fn) => fns.end.push(fn), stop() { s.stopped = true; },
      emit(line) { fns.line.forEach((fn) => fn(line)); }, finish() { fns.end.forEach((fn) => fn()); } };
    setTimeout(() => { lines.forEach((l) => s.emit(l)); if (end) s.finish(); }, 0);
    made.push(s);
    return s;
  };
  return { make, made };
}

// One repository /r/forge with: a linked worktree /w/feat-x (a track with no agent: its next step is "Start"), a draft "web-home", one run that waits on a
// review request (rq1, run c1), one run the engine marked blocked (run c2, it can be archived), the engine answering, two agent kinds,
// and one open issue #7. Checked against load.js and model.js on 2026-12-06: homeLanes({ root: "/r/forge", on: null }) gives the lanes needs (2 run rows,
// keys "run::c1:/r/forge" and "run::c2:/r/forge"), flight (the draft "draft::/r/forge:web-home" and the track "t::/w/feat-x") and backlog ("backlog:#7").
export function seed({ core, store }, { release = false } = {}) {
  const now = Math.floor(Date.now() / 1000);
  core.repos = [{ root: "/r/forge", on: null, error: null, data: { ...emptyData(), nwo: "o/forge",
    worktrees: [{ path: "/r/forge", branch: "main", main: true }, { path: "/w/feat-x", branch: "feat/x", main: false }],
    docs: { "/w/feat-x": { design: null, plan: null, designText: null, mockups: [] } }, ages: { "/w/feat-x": now - 3600 }, ahead: { "/w/feat-x": 1 }, prs: [],
    drafts: [{ slug: "web-home", design: "docs/decisions/2026-12-06-web-home.md", plan: null }] } }];
  core.loaded = true;
  const req = { id: "rq1", kind: "build", backend: "files", run_card: "c1", questions: [{ text: "Merge <b>it</b>?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"], recommended: "merge" };
  const run = { card: "c1", backend: "files", state: "reviewed", title: "Backlog shows every label", repo: "o/forge", clone: "/r/forge", branch: "feat/labels", base: "main", pr: "https://github.com/o/forge/pull/9" };
  const stuck = { card: "c2", backend: "files", state: "blocked", blocked: true, title: "Stuck run", repo: "o/forge", clone: "/r/forge", branch: "feat/stuck", base: "main" };
  const rel1 = { id: "rel1", kind: "question", run_card: "c1", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "waiting", branch: "production", changes: [] } };
  store.set("forge.muster.", { at: Date.now(), files: { ok: true, has: ["mode"], runs: [run, stuck], requests: release ? [req, rel1] : [req] } });
  store.set("forge.agents", { "": [{ key: "claude", name: "Claude Code", run: ["claude"], installed: true }, { key: "codex", name: "Codex", run: ["codex", "--no-daemon"], installed: true }] });
  store.set(core.issuesKey(null, "/r/forge"), { at: Date.now(), data: [{ number: 7, title: "Seven", url: "https://github.com/o/forge/issues/7", createdAt: "2026-12-01T00:00:00Z", labels: [], author: null, body: "" }] });
  return { req, run, stuck };
}
