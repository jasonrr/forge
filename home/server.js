// Web Home: Home in a browser. A node:http server on 127.0.0.1 that draws the loader core's lanes as HTML. Design: docs/decisions/2026-12-06-web-home.md.
import { AsyncLocalStorage } from "node:async_hooks";
import { homedir, hostname } from "node:os";
import http from "node:http";
import { REMOVE_WARNING } from "./app/logic.js";
import { terminalFor, openShell } from "./shell.js";
import { codeChanged } from "./code-check.js";
import { readFileSync } from "node:fs";
import { basename, isAbsolute, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createLoader, GH_TTL, CLAUDE, MUSTER, MOCK_MAX } from "./load.js";
import { nodeAdapter, run } from "./adapter.js";
import { settings, multiplexerOf } from "./settings.js";
import { listModels } from "./model-list.js";
import { installedArgs, saveInstalled } from "./service-settings.js";
import { makeUpdate, startedByLaunchd } from "./update.js";
import { follow } from "./watch.js";
import { herdrApp } from "./herdr-app.js";
import { assistantCommand, relayMux } from "./relay.js";
import { rexMux } from "./rex.js";
import { tmuxMux } from "./tmux.js";
import { orcaMux } from "./orca.js";
import { herdrMux } from "./herdr.js";
import { fetchHome, makeMachines } from "./machines.js";
import { attachment, attachmentBlock, markSent, sentFiles, MAX_PICTURE, pathOf, read, save, sweep, uploadsDir } from "./pictures.js";
import { ID, makePush, subscriptionOf, waitingOf } from "./push.js";
import { chatState, pieces, queueToken, chatTab, CHAT_CSS } from "./chat-page.js";
import { CSS, esc, link, layout, pickRows, httpsOnly, confirmPage, releasePage, askFor, problemParts, trackParts, trackHref, TABS } from "./page.js";
import { releaseOf, age, toastOf, countKnown, repoLabel, repoIcon, repoCounts, trackFacts, matchQ, RELEASE_ONLY, RELEASE_PICKS, archivable, retryable, stoppable, RETRY, ACTIVATED, rowAction, draftStep, pausable, pickAgent, kindFor, canStartRun, wayOf, modeFor,
  MODES, PLACES, NO_KIND, NO_OPENER, noPlace, notHere, NONE_PROVEN, REFUSED, modelsOf, noModels, MOCK_ID, pickedModel, lead, withLabels, slugify, sameRepo, BACKLOG_FILTERS, backlogPass, backlogCells, backlogRow, labelCounts, pickValue, humanize, sandboxedLine, pausedBranch, EMPTY, OPEN_AGENT, unavailable, deliveryLines, buildWith, withArt } from "./model.js";

// The lock (docs/decisions/2026-12-06-web-home.md). Each control, and the threat it stops:
// - every port listens on 127.0.0.1 only (serve). Threat: anyone on the local network taps Release now.
// - tailnet ports: the request must carry a Tailscale-User-Login from the allow list. Threat: the tailnet's second user, or a tagged device, merges or releases.
//   Tailscale Serve strips this header from what a client sends, and the port listens on 127.0.0.1 only, so only Serve can set it.
// - any POST: its Origin must be one of this port's own addresses. Threat: a web page open in the person's browser posts to this server.
// - local port: the Host must be this port's own name. Threat: a web page the person visits points its own name at 127.0.0.1 (DNS rebinding) and reads Home:
//   issue titles, the command line of a permission request. Not in the design's list; added in the plan review, one line.
export function gate(req, { tailnet, allow, origins, names }) {
  if (tailnet) {
    const who = String(req.headers["tailscale-user-login"] ?? "").trim().toLowerCase();
    if (!who || !allow.includes(who)) return { status: 403, body: "Not allowed." };
  } else if (!names.includes(String(req.headers.host ?? ""))) return { status: 403, body: "Wrong address." };
  if (req.method === "GET") return null;
  if (req.method !== "POST") return { status: 405, body: "Method not allowed." };
  return origins.includes(String(req.headers.origin ?? "")) ? null : { status: 403, body: "Wrong origin." };
}

// Every answer's policy. default-src 'none' blocks anything not named below; script-src and style-src 'self' let only Home's own scripts and styles run (no inline script or style anywhere);
// img-src 'self' blob: loads only Home's own pictures; manifest-src 'self' loads only Home's own manifest; connect-src and form-action 'self' let a script fetch and post only to Home; base-uri 'none' stops an injected <base>;
// frame-ancestors 'self' stops every other site framing Home. frame-src 'self' allows the sandboxed Design mockup. Only the app shell adds configured terminal origins.
export const CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; manifest-src 'self'; connect-src 'self'; frame-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self'";
// Only an origin can go into frame-src. A wildcard or a semicolon could change the policy.
const terminalMuxes = ["herdr-app", "tmux", "herdr"];
function terminalOrigins(read) {
  const origins = new Map();
  let text;
  try { text = read(); } catch { return origins; }
  for (const line of text.split("\n")) {
    const [mux, address, extra] = line.trim().split(/\s+/);
    if (!terminalMuxes.includes(mux) || extra || !/^https?:\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\])(?::\d+)?\/?$/i.test(address)) continue;
    if (!URL.canParse(address)) continue;
    const u = new URL(address);
    if (u.protocol === "https:" || ["localhost", "[::1]"].includes(u.hostname) || /^127\.\d+\.\d+\.\d+$/.test(u.hostname)) origins.set(mux, u.origin);
  }
  return origins;
}
// The policy of an HTML mockup (GET /mockup), which an agent writes. sandbox takes away its origin, scripts and forms; default-src 'none' lets it load nothing but its own style and data: pictures.
const MOCKUP_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'";
// The release page (Release now, Roll back) runs no script, loads only Home's own CSS, posts only to itself and is framed by nobody.
export const RELEASE_CSP = "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'";
// The address of the other origin: the same address with the port moved by `by` (the release origin is the app's ports plus 2).
export const otherOrigin = (origin, by) => { const u = new URL(origin); const port = Number(u.port) + by; if (!u.port) throw new Error("--origin needs a port"); if (port < 1 || port > 65535) throw new Error("--origin needs a port of 65533 or lower"); u.port = String(port); return u.origin; }; // a port out of range is ignored by URL, which would give the app's own origin back

// tapKey: what a tap on a row is remembered by. A track's is its worktree, never the row's key, which changes when an engine run for its branch appears.
const tapKey = (row) => (row.item.path ? `track:${row.item.path}` : row.key);

// How web Home does each step kind of a row (model.js rowAction, STEP_KINDS): a link to the Start form, a post to /next, or nothing for what only shows a
// Herdr window. row-action.test.js fails when a kind has no entry here.
export const WEB_STEPS = { issue: "link", draft: "link", design: "post", remove: "post", agent: "post", tab: "focus", focus: "focus" };
// An address alone names no agent: two multiplexers can give the same one.
const sameAgent = (a, b) => a.address === b.address && a.mux === b.mux;
// The agent (a row of the adapter's agents) that a tab or focus step goes to, or null: the step's own agent, else the track's lead agent, else the agent in the run's worktree.
export function agentOf(row, step, agents) {
  if (!agents) return null;
  const from = step.address ? step : row.item?.agents ? lead(row.item) : null; // address and mux from one of them, never one from each
  if (from?.address) return agents.find((a) => sameAgent(a, from)) ?? null;
  const w = row.item?.run?.worktree;
  return w ? agents.find((a) => (a.track ?? a.cwd) === w) ?? null : null;
}
// A button that opens or shows an agent, while the place it needs is down: its label and the reason (why), and nothing to send. The page draws it disabled, so it is never a button that went away. "Remove worktree" (nokey) opens no agent and needs no place.
const offAct = (a, why) => (why && (a?.post || a?.focus) && !a.nokey ? { label: a.label, off: why, ...(a.raise ? { raise: true } : {}) } : a);
// The second button of an empty track (rowAction's remove), or null: drawn only while the row's own step is still a live post to /next (not "Started", not a link).
export const removeAct = (a, o) => (o?.remove && a?.post === "/next" ? { label: o.remove.label, post: "/next", fields: { ...a.fields, step: o.remove.label }, nokey: true } : null);
// A row's step on the page: null, a link, a post to /next, "Started", or { label, off: why } while the server's default place can open no agent (up is false; why: its reason).
// What the row offers is model.js rowAction; this only maps it. A link to Start work or to a chat needs no default place. A row with open requests shows its Answer form, and no step.
// tab: why no agent's tab can be shown now, or null. A tab is the terminal's also when the default place is Forge.
export const actOf = (lane, row, { up, why = NO_OPENER, tab = up ? null : why, ...at }) => { const a = stepOf(lane, row, at); return offAct(a, a?.post === "/focus" ? tab : up ? null : why); };
function stepOf(lane, row, { here, started = () => false, agents = null }) {
  const a = rowAction(lane, row, here), s = a.step;
  const waitingWorker = row.run?.kind === "sandboxed" && s?.kind === "tab" && row.requests?.some((q) => q.kind === "question");
  if (!s || (a.ask === "answer" && !waitingWorker)) return null;
  const once = (key, v, what) => (started(key, what) ? { label: "Started", done: true } : v);
  const how = WEB_STEPS[s.kind];
  if (how === "link") return s.kind === "issue" ? once(`issue:${s.root}#${s.issue}`, { label: s.label, href: `/start?repo=${encodeURIComponent(s.root)}&issue=${s.issue}` })
    : once(`draft:${s.root}:${s.slug}`, { label: s.label, href: `/start?repo=${encodeURIComponent(s.root)}&draft=${encodeURIComponent(s.slug)}` });
  if (how === "focus") {
    const a = agentOf(row, s, agents);
    if (!a) return null;
    if (a.mux === "relay") return { label: OPEN_AGENT, href: trackHref(here.root, row.item.path, "chat") };
    // raise: an agent of another terminal program than the Herdr app: the tap shows it in its program, also from a browser outside Herdr
    return { label: OPEN_AGENT, post: "/focus", fields: { key: row.key, repo: here?.root ?? "" }, ...(a.mux && a.mux !== "herdr-app" ? { raise: true } : {}) };
  }
  if (how !== "post") return null;
  // label: the one shown; branch: the one the row's worktree is on. Both are sent back only as a check (POST /next acts when they still hold), never as what runs.
  const it = row.item;
  return once(tapKey(row), { label: s.label, post: "/next", fields: { key: row.key, repo: here?.root ?? "", ...(it.path ? { branch: it.branch } : {}), step: s.label, ...(s.waiting ? { waiting: "1" } : {}) }, ...(s.kind === "remove" ? { nokey: true } : {}), ...(s.waiting ? { waiting: true } : {}) }, s.label);
}

// Every button of a row as data, in the order Home draws them: the step, "Remove worktree", Stop, Try again, Archive, Done. The pages draw their HTML from this list and GET /api/home sends it.
// Each is { label } with done (a text: the step was started), href (a link), post and fields (a form), focus (the fields of a POST /focus), or off (why it cannot run now: it is drawn disabled, with nothing to send).
// nokey: Enter never presses it (app/main.js). pick: the agent menu stands beside it. extra: the Track page's place, so that a tap there comes back there.
// chat: on Open agent only, the address of the track's Chat tab when it has a chat: what the button does in a browser outside Herdr.
export function actsOf(lane, row, { here, up, why = NO_OPENER, tab = up ? null : why, started, agents, extra = {}, chat = null }) {
  const withChat = (a) => (chat && step?.focus ? { ...a, chat } : a);
  const a = stepOf(lane, row, { here, started, agents }), o = rowAction(lane, row, here), r = removeAct(o.step?.kind !== "tab" ? a : { post: "/next", fields: { key: row.key, repo: here?.root ?? "", branch: row.item?.branch } }, o), f = { card: row.item?.run?.card, repo: here?.root ?? "", ...extra };
  const off = up ? null : why, step = !a ? null : a.done ? a : a.href ? { label: a.label, cls: "btn", href: a.href } : a.post === "/focus" ? { label: a.label, focus: { ...a.fields, ...extra }, ...(a.raise ? { raise: true } : {}) }
    : { label: a.label, post: a.post, fields: { ...a.fields, ...extra }, ...(a.nokey ? { nokey: true } : { pick: true }), ...(a.waiting ? { waiting: true } : {}) };
  return [withChat(offAct(step, step?.focus ? tab : off)),
    r && { ...r, fields: { ...r.fields, ...extra } },
    o.stop && { label: o.stop, post: "/stop", fields: { ...f, label: o.stop }, nokey: true },
    o.retry && { label: RETRY.label, post: "/retry", fields: f },
    o.archive && { label: "Archive", post: "/archive", fields: f },
    o.activated && { label: ACTIVATED.label, post: "/activated", fields: { ...f, card: row.item.problem.card }, nokey: true }].filter(Boolean);
}

// What a second tap on the same request, run or row is told while the first one still runs (guard).
const STILL = {
  "/answer": "This answer is still running. Wait, then look again.",
  "/reply": "A reply to this run is still being sent. Wait, then look again.",
  "/approve": "An answer to this command is still being sent. Wait, then look again.",
  "/archive": "This run is still being archived. Wait, then look again.",
  "/stop": "This run is still being stopped. Wait, then look again.",
  "/activated": "Done is still being recorded for this change. Wait, then look again.",
  "/focus": "The tab of this agent is still being opened. Wait, then look again.",
};

// The Terminal place's program, from muster's own multiplexer setting: its own file, else the Herdr app (herdr-core, relay).
// A read that gives no value changes nothing: one failed read must not move Terminal from Rex to the Herdr app.
export const pickTerminal = async (A) => { const v = await multiplexerOf(A); if (v) A.setTerminal(["rex", "tmux", "orca", "herdr"].includes(v) ? v : "herdr-app"); };

// The id the app gave a tap (the form field `tap`), or null for anything that is not a UUID. It is only a label in the progress events: nothing is looked up by it.
// Threat: a value from a form that is written into an event stream could end the event and start one of its own.
const tapId = (v) => (/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(v ?? "") ? v : null);

const JSON_HEAD = { "content-type": "application/json" };
// The app in the browser asks for JSON with this header; a form's own POST never has it.
const wantsJson = (req) => String(req.headers?.accept ?? "").includes("application/json");

// The chat's routes: each gives { args } to run, { empty }, { ask, args } (asks first), or a string (a bad value: 400).
const START_PREVIEW = /^Start (Full access|Sandboxed) in ([a-z0-9-]+\/[a-z0-9._-]+):([\s\S]*)$/i;
const CHAT = {
  "/chat/send": (f, id, pics = []) => (f.get("text")?.trim() || pics.length ? { args: ["relay", "send", id, `--text=${f.get("text") ?? ""}`, ...pics.map((p) => `--image=${p}`)] } : { empty: true }),
  "/chat/stop": (f, id) => ({ args: ["relay", "cancel", id] }),
  "/chat/retry-review": (f, id) => ({ args: ["relay", "retry-review", id, "--failure", f.get("failure")] }),
  "/chat/force": (f, id) => (queueToken(f.get("q")) ? { args: ["relay", "force", id, "--q", f.get("q")] } : "Bad message token."),
  "/chat/unqueue": (f, id) => (queueToken(f.get("q")) ? { args: ["relay", "unqueue", id, "--q", f.get("q")] } : "Bad message token."),
  "/chat/answer": (f, id) => {
    const request = f.get("request") ?? "", how = f.get("answer"), pick = ["relay", "answer", id, "--request", request];
    if (!/^\d+-\d+$/.test(request)) return "Bad answer.";
    if (["allow", "deny"].includes(how)) return { args: [...pick, `--${how}`] };
    return how === "choice" && /^\d+$/.test(f.get("choice") ?? "") ? { args: [...pick, "--choice", f.get("choice")] } : "Bad answer.";
  },
  "/chat/decline": (f, id) => (queueToken(f.get("offer")) ? { args: ["relay", "offer", id, "--offer", f.get("offer"), "--how", "declined"] } : "Bad start token."),
  "/chat/restart": (f, id) => ({ args: ["relay", "restart", id] }),
  "/chat/end": (f, id) => ({ ask: "End this session? The agent stops and its chat is closed.", args: ["relay", "end", id] }),
};

// The app's own files (GET /app/<name>.js): a name outside this list is 404, and a request path is never joined into a file path.
const SHELL = { "/settings": "Settings", "/": "Home", "/backlog": "Backlog", "/done": "Done this week", "/assistant": "Assistant", "/start": "Start work", "/track": "Track" }; // the app's shell: one page for each address, with its title
const APP_FILES = ["settings.js", "theme.js", "icons.js", "logic.js", "taps.js", "chat.js", "views.js", "motion.js", "main.js"];
// Home's own icon, for a tab and for Home installed as an app. icon-full.png has no margin or corners: the system cuts its shape.
const ICONS = { "/app/icon.svg": "image/svg+xml", "/app/icon.png": "image/png", "/app/icon-full.png": "image/png" };
const MANIFEST = { id: "/", start_url: "/", display: "standalone", icons: [
  { src: "/app/icon.png", sizes: "512x512", type: "image/png" },
  { src: "/app/icon-full.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
] };
export function createApp({ core, A, auto = true, script, watch = null, every = setInterval, never = clearInterval, links = [], changedCode = codeChanged, pictures = uploadsDir, update = null, service = {}, repositories, probePort, readHome = fetchHome, readTerminal = () => "", push = null, waiting = waitingOf(A.exec), modelList = listModels }) {
  const machine = service.name || hostname();
  const manifest = JSON.stringify({ ...MANIFEST, name: `${machine} · Forge`, short_name: machine.split(".")[0] });
  let last = 0, pending = Promise.resolve(), said = null, busy = false;
  const machines = makeMachines({ links, read: readHome });
  // The message of a tap belongs to that tap. A POST that asked for JSON runs with a store of its own, so two at once never take each other's message; any other request uses `said`, the one-time line that the next page shows.
  const tap = new AsyncLocalStorage(); // { said, id, step }: id is the tap id the app sent, or null; step is the last step that say told, or none
  const told = () => (tap.getStore() ?? { said }).said;
  const tell = (v) => { const own = tap.getStore(); if (own) own.said = v; else said = v; };
  const retrying = new Set(); // cards whose Try again runs now
  // What each button started: a second tap must not start it again. For one minute a tap stops every button of its key, because the data still shows the old state.
  // After that it stops only its own button (what: Pause, or the step's label), and only while the agent it opened is at work.
  // ponytail: in memory, so a restart of the server forgets it; an agent that stopped with a plain-text question reads as done. A label on the terminal when that hurts.
  const taps = new Map();
  const tapped = (key, what, agent) => taps.set(`${key}\n${what}`, { key, what, at: Date.now(), address: agent?.address ?? null, mux: agent?.mux });
  const atWork = (t) => t.address !== null && A.agents(null).some((a) => sameAgent(a, t) && ["working", "blocked", "unknown"].includes(a.status)); // unknown: nobody can say it stopped
  const started = (key, what = "") => [...taps.values()].some((t) => t.key === key && (Date.now() - t.at < 60000 || (t.what === what && atWork(t))));
  // The step a tap's work is at now, told to every open page: the app that sent the tap knows it by its id, and any other one ignores it. A tap with no id says nothing.
  // A page can send a tap before its stream is open, or while it opens another one: running holds each tap until its answer, and a stream that opens gets their steps (#894).
  const running = new Set(); // the stores of tap
  const tellStep = (s, { id, step }) => s.write(`event: progress\ndata: ${JSON.stringify({ tap: id, text: step })}\n\n`);
  const say = (text) => { const own = tap.getStore(); if (!own?.id) return; own.step = text; for (const s of pageStreams) tellStep(s, own); };
  const call = { changed() {}, say, spawn(fn) { Promise.resolve().then(() => fn(call)).catch(() => {}); } }; // a page is drawn once: nothing to redraw
  const hereOf = (params) => { const r = core.repos.find((x) => x.root === params.get("repo")) ?? core.repos[0]; return r ? { root: r.root, on: null } : null; };
  const go = (path, params = {}) => { const q = Object.entries(params).filter(([, v]) => v !== "" && v != null).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&"); return { status: 303, headers: { location: q ? `${path}?${q}` : path } }; };
  // The way back to Home from a form's or an address's repository, track and tab (a path and query).
  const homeOf = (get) => (get("track") ? go("/track", { repo: get("repo"), path: get("track"), tab: get("tab") }) : go("/", { repo: get("repo") })).headers.location;
  const refresh = (here) => {
    if (core.refreshing) return pending;
    last = Date.now();
    pending = core.refreshHome(call, () => here).catch((e) => tell({ text: `Refresh failed: ${e?.message ?? e}`, bad: true }));
    return pending;
  };
  const fresh = async (here) => { if (core.refreshing) await pending; await refresh(here); };
  // A person's picture, for a chat or a start: raw bytes in, its id out, or why not.
  const saved = async (body, chat, name) => {
    const { dir, off } = await pictures();
    if (off) return { ok: false, said: off };
    const r = await save(dir, body, undefined, chat, name).catch((e) => ({ refused: `The picture was not saved: ${e.message}` })); // a full disk
    return r.refused ? { ok: false, said: r.refused } : { ok: true, ...r };
  };
  // The paths of the pictures a form names by id, or why not. A path is never the form's. one: what carries them, for the words.
  const pathsOf = async (ids, one) => {
    if (ids.length > 4) return { no: `At most 4 pictures in one ${one}.` };
    if (!ids.length) return { paths: [] };
    const { dir, off } = await pictures();
    if (off) return { no: off };
    const paths = await Promise.all(ids.map((id) => pathOf(dir, id)));
    return paths.includes(null) ? { no: `Picture ${paths.indexOf(null) + 1} is missing. Remove it and add it again.` } : { paths }; // its number: the page still draws each one
  };
  const attachmentsOf = async (form, chat) => {
    const ids = form.getAll("image");
    let text = form.get("text") ?? "";
    if (!ids.length) return { paths: [], files: [], text };
    if (ids.length > 4) return { no: "At most 4 files in one message." };
    const { dir, off } = await pictures();
    if (off) return { no: off };
    const files = await Promise.all(ids.map((id) => attachment(dir, id, chat)));
    if (files.includes(null)) return { no: `File ${files.indexOf(null) + 1} is missing. Remove it and add it again.` };
    for (const file of files) if (file.text) text += attachmentBlock(file.name, file.text);
    if (Buffer.byteLength(text) > 65536) return { no: "Keep the message and extracted text under 64 KiB." };
    return { paths: files.filter((f) => f.kind === "image").map((f) => f.path), files, text };
  };
  // One at a time, for what makes or changes a checkout, opens an agent or reads everything again (/start, /next, /remove-worktrees, /pause, /doc, /terminal, /refresh), and for the release origin's answer.
  // refuse(text): the answer to a tap that comes while another action runs.
  const act = async (fn, refuse) => {
    if (busy) return refuse("Another action is running. Wait, then try again.");
    busy = true; try { return await fn(); } finally { busy = false; }
  };
  // An update restarts Home, which ends every command that Home started. So it holds act from its start, and before the restart it lets no POST in and waits for those on their way.
  let posts = 0, shut = false;
  const restartGate = {
    async shut() { shut = true; while (posts > 0) await new Promise((r) => setTimeout(r, 50)); },
    open() { shut = false; busy = false; },
  };
  const off = update ? update.state().off : "This Home was not started by launchd. Change its startup command instead.";
  const current = { port: 8801, allow: [], name: "", links, multiplexer: "herdr-app", ...service, enabled: !off, off };
  const config = settings({ A, core, script, repositories, service: current,
    async refresh() {
      await pending;
      await engineRead;
      await refreshEngine(true); // discovery uses the configured clones from this read
      loops.clear();
      await pickTerminal(A); // a changed multiplexer setting needs no restart
      core.force = true;
      await fresh(null);
    },
    async saveService(data, other) {
      const local = await saveInstalled(A, current, data, linksOf, probePort);
      const { name, port, allow } = data.service;
      const address = other.startsWith("https:") && allow.length ? `https://${name}:${port + 1}` : local;
      update.start(false, restartGate, { homeOnly: true });
      return { address, boot: update.state().boot };
    },
  });
  const RESTARTS = "Home is restarting. Nothing ran.";
  const openingShells = new Map(); // duplicate visits share the start before act can refuse a second one
  // What only tells the engine something about one run or one request (STILL's routes) is held by its own id: a second tap on the same one is refused, and any other tap runs at once, also beside an act.
  const inFlight = new Set(); // "<route>:<id>"
  const guard = async (path, id, fn, refuse) => {
    const key = path + ":" + (id ?? "");
    if (inFlight.has(key)) return refuse(STILL[path]);
    inFlight.add(key); try { return await fn(); } finally { inFlight.delete(key); }
  };
  // ponytail: the dev-loop text of a repository is read again after 60 s, so a changed <kind>-models line shows in the ▾ up to a minute late. A file watch when that hurts.
  const loops = new Map(); // root -> { at, text }
  const loopText = async (root) => {
    const c = loops.get(root);
    if (c && Date.now() - c.at < 60000) return c.text;
    const text = root ? await core.devLoopText(root, null, script).catch(() => null) : null; // root: the shown repository's or a row's own, always from the server's own data
    if (text === null) { // never over a newer good read that ended while this one ran
      const now = loops.get(root);
      if (now !== c) return now?.text ?? null;
      if (root) loops.set(root, { at: Date.now() - 55000, text: c?.text ?? null });
      return c?.text ?? null;
    } // a failed read keeps the last good text and is tried again after 5 s, not 60: a draw must not wait on each row for a read that hangs
    loops.set(root, { at: Date.now(), text });
    return text;
  };
  // The dev-loop text of each repository that has a row, by root: a row's menu shows its own repository's models, which is what a tap on it starts.
  const loopTexts = async (here) => {
    const roots = [...new Set([here?.root, ...core.homeLanes(here).lanes.flatMap((l) => l.rows.map((r) => r.item?.root))].filter(Boolean))];
    return new Map(await Promise.all(roots.map(async (r) => [r, await loopText(r)])));
  };
  const rootOf = (row, here) => row?.item?.root ?? here?.root ?? null;
  const offered = (text) => kindsNow().map((a) => { const models = modelsOf(a, text); return { key: a.key, name: a.name, models, why: models.length ? "" : noModels(a, text) }; });
  // The agent kind and model name of the ▾ button that sent the form; { agent: null, model: null } for the step's own button (the loader core then picks).
  // refused: the form named a kind that is not installed, or a model that kind no longer offers under that name (model.js pickedModel). root: the row's repository.
  // loop: the text the pick was checked against; the start maps the name with it and reads no second time.
  const pickedOf = async (form, root) => {
    if (!form.has("pick")) return { agent: null, model: null, loop: null };
    const v = form.get("pick"), i = v.indexOf(":"), agent = kindsNow().find((a) => a.key === (i < 0 ? v : v.slice(0, i))) ?? null, rest = i < 0 ? "" : v.slice(i + 1);
    if (!agent) return { refused: "That agent is not offered. Try again." };
    if (!rest) return { agent, model: null, loop: null };
    const loop = await loopText(root), m = pickedModel(agent, rest, loop);
    return m.refused ? { refused: m.refused } : { agent, model: m.name, loop };
  };
  // A place's words. The Terminal place's text and off reason are its program's.
  const placeWords = (how) => (how === "terminal" ? { ...PLACES.terminal, text: A.terminal().says, off: A.terminal().off } : PLACES[how]);
  // Why the tab of the row's agent cannot be shown now, or null: by the program of that agent; a row with none, by the terminal's.
  const tabOff = (lane, row, here, agents) => {
    const step = rowAction(lane, row, here).step, a = step && agentOf(row, step, agents);
    return a ? A.offOf(a.mux) : A.up("terminal") ? null : placeWords("terminal").off;
  };
  const hasChat = (row) => { const c = chatOf(row); return !!c && c.state !== "gone"; };
  // Why the server's own place can open no agent now, or null. A list that is not known yet changes nothing.
  const ownOff = () => {
    if (!A.up()) return placeWords(A.first).off;
    const kinds = core.agentList(null) ?? [];
    return kinds.some((a) => a.why) && !kinds.some((a) => a.installed) ? NONE_PROVEN : null;
  };
  const rowActs = (lane, row, here, extra = {}) => {
    const agents = A.agents(null), chat = chatHref(row, here);
    const acts = actsOf(lane, row, { here, up: !ownOff(), why: ownOff(), tab: tabOff(lane, row, here, agents), started, agents, extra, chat });
    if (chat && assistantScope(row) && !row.run.stop && (!row.item.path || row.requests?.some((q) => q.kind === "question")) && !acts.some((a) => a.label === OPEN_AGENT))
      acts.unshift({ label: OPEN_AGENT, cls: "btn", href: chat });
    return acts;
  };
  // The row of the track in this worktree, or null. path comes from an address or a form: it is only compared with the server's own rows, never opened.
  const trackOf = (here, path) => {
    for (const lane of core.homeLanes(here).lanes) for (const row of lane.rows) if (path && row.item?.path === path) return { lane, row };
    return null;
  };
  // The chat of a Full access run whose agent is in a terminal (the run's own `chat`, from the engine), drawn like a relay. Its state is the engine's own (chat.state_of): working, blocked or idle. reply: the chat's own (its session takes a message now); the run's with an engine that has none.
  const termOf = (row) => { const run = row.run, c = run?.chat; return !c || row.item.worktreeUnavailable || unavailable(run) ? null : { id: c.id, state: c.state, why: null, kind: c.agent, cwd: row.item.path, term: true, card: run.card, lines: c.lines, interrupt: c.interrupt, reply: c.reply ?? run.reply, noReply: c.reply === undefined || c.reply === null ? run.replyWhy : c.replyWhy }; };
  // The relay in a track's worktree: the server's own find, never a form's id. The newest when there are several. track: the worktree the engine says its agent moved into; cwd is only where it started.
  const relayOf = (row) => row.item.worktreeUnavailable || unavailable(row.run) ? null
    : A.relays().filter((r) => (Object.hasOwn(r, "track") ? r.track : r.cwd) === row.item.path).sort((a, b) => (b.at ?? 0) - (a.at ?? 0))[0] ?? null;
  const chatOf = (row) => { const r = relayOf(row); return r && r.state !== "gone" ? r : termOf(row) ?? r; }; // a live relay wins when a track has both; an ended one does not hide the terminal chat
  const assistantScope = (row) => row?.run?.kind === "sandboxed" ? row.run.card : null;
  const runChat = (row) => { const scope = assistantScope(row); return scope ? "run:" + scope : null; };
  const chatHref = (row, here) => {
    if (!row.item || releaseOf(row.item)) return null;
    if (here && row.item?.path && (assistantScope(row) || hasChat(row))) return trackHref(here.root, row.item.path, "chat");
    return runChat(row) ? trackHref(here?.root ?? "", runChat(row), "chat") : null;
  };
  // A run without a local worktree can show its chat. Its address is never resolved by the worktree actions.
  const chatTrackOf = (here, path) => {
    if (path?.startsWith("run:")) {
      for (const lane of core.homeLanes(here).lanes) for (const row of lane.rows) if (runChat(row) === path) return { lane, row, chatOnly: path };
      return null;
    }
    return trackOf(here, path);
  };
  const assistantInfo = async (scope) => ({ ...await assistantCommand(A.exec, "info", scope), assistant: scope, kind: "Forge assistant" });
  const chatAt = (params, key) => {
    const here = hereOf(params), track = params.get(key), found = track ? chatTrackOf(here, track) : null;
    const scope = track ? assistantScope(found?.row) : params.get("repo") ? null : "general";
    return { here, found, scope };
  };
  const chatData = async (relay, place) => relay && (relay.off ? { off: relay.off } : {
    id: relay.id, html: chatTab({ place: { ...place, chat: relay.id, assistant: relay.assistant }, relay }),
    ...(relay.assistant ? { assistant: true, review: relay.review, files: await sentFiles((await pictures()).dir, relay.id).catch(() => []) } : {}),
  });
  const generalData = async () => ({ chat: await chatData(await assistantInfo("general"), { repo: "", track: "" }) });
  // What the Track page of a found row is drawn from (GET /api/track and its stream). edit: true opens the form with the file as read; { text, base, file, branch } opens it with those. steps: the row's own buttons; acts: those and Pause.
  const trackLoad = async (at, { lane, row, chatOnly }, tab, edit) => {
    const here = { ...at, root: rootOf(row, at) }; // the track's own repository: the address of a track beside the list may name another one, or none
    const it = { ...row.item }, scope = assistantScope(row), relay = scope ? await assistantInfo(scope) : chatOf(row);
    tab ??= relay && !relay.off && relay.state !== "gone" ? "chat" : "overview";
    if (chatOnly) return { lane, row, relay, chatOnly, place: { repo: here.root ?? "", track: chatOnly, tab: "chat" },
      detail: { text: null, issues: [] }, steps: [], acts: [], step: null, text: null, edit: null };
    const text = (await loopTexts(here)).get(rootOf(row, here)) ?? null, extra = { track: it.path, tab }, place = { repo: here.root, ...extra };
    const detail = await core.trackDetail(it, tab === "chat" ? "" : tab); // the chat needs no design text
    const overview = tab === "overview" ? detail : await core.trackDetail(it, "overview", { background: true });
    if (edit === true) edit = detail.text !== null && !detail.text.includes("\r") ? { text: detail.text, base: detail.text, file: it[tab], branch: it.branch } : null; // a CRLF file gets no form: a browser sends back \n
    const steps = rowActs(lane, row, here, extra), paused = started(tapKey(row), "pause");
    const pause = !pausable(it) || (paused && steps[0]?.done) ? [] : [paused ? { label: "Started", done: true } : ownOff() ? { label: "Pause → issue", off: ownOff() } : { label: "Pause → issue", cls: "secondary", post: "/pause", fields: { ...place, branch: it.branch }, pick: true }];
    const step = rowAction(lane, row, here).step;
    const terminal = await terminalFor(A, it);
    return { lane, row, place, relay, terminal, text, detail, overview, edit, steps, acts: [...steps, ...pause], step };
  };
  // The dev-loop text of a repository with no row, which only its icon needs: the text that is kept, or null. No draw waits for it: the read runs beside the draw, one at a time, and a later draw has what it gave.
  const reading = new Set(); // the roots that are read now
  const keptText = (root) => {
    const c = loops.get(root);
    if (!(c && Date.now() - c.at < 60000) && !reading.has(root)) { reading.add(root); loopText(root).finally(() => reading.delete(root)); }
    return c?.text ?? null;
  };
  // The repositories as the rows and the list name them. texts: loopTexts', of the repositories that have a row.
  const reposOf = (texts) => core.repos.map((r) => ({ root: r.root, label: repoLabel(r, core.repos), icon: repoIcon(r.root, texts.has(r.root) ? texts.get(r.root) : keptText(r.root)) }));
  // A row's facts (its `t`). A row whose repository has no folder here names it with root null.
  const factsOf = (lane, row, repos, own = false) => trackFacts(lane.key, row, { own, relay: row.item?.path ? relayOf(row) : null,
    repo: repos.find((r) => r.root === row.item?.root) ?? (row.item?.repo ? { root: null, label: row.item.repo, icon: repoIcon(row.item.repo) } : null) });
  // The Track page as data (GET /api/track), in the order it is drawn. Markup is only in pane.html, a question's html (in the rail's ask) and chat.html (chatTab's, the same on every tab). picks: the agent menu of a button with pick.
  const trackData = async (here, found, tab, { quiet, edit = null, releaseBase = "" }) => {
    const v = await trackLoad(here, found, tab, edit), { title, sub, tabs, error, pane, state, deliveries } = trackParts(v), { relay, place } = v;
    const toasts = [toastOf(quiet ? null : told())].filter(Boolean);
    if (!quiet) tell(null);
    const overview = v.chatOnly ? null : { ...trackParts({ ...v, place: { ...place, tab: "overview" }, detail: v.overview }).pane, error: v.overview.error };
    return { title, sub, place, t: factsOf(v.lane, v.row, reposOf(await loopTexts(here)), true), tabs: v.chatOnly ? tabs.filter((item) => item.key === "chat") : tabs, error, toasts, refreshing: core.refreshing, codeChanged: changedCode(), pane, overview,
      chat: await chatData(relay, place), picks: pickRows(offered(v.text)),
      rail: { state, deliveries, ask: askFor(v.lane, v.row, place, releaseBase), acts: v.acts } };
  };
  const streams = new Map(); // relay id -> open event streams (at most 4: one person's tabs, not a flood)
  const sending = new Set(); // the chats with a Send on its way: a second one is refused, so a slow send never types the prompt twice (#743)
  // What each page that shows the rows does first: look at the multiplexer, and load when the data is old. Gives the shown repository.
  const open = async (query) => {
    await A.look();
    const here = hereOf(query);
    if (auto && Date.now() - last > GH_TTL) refresh(here);
    if (!auto || core.loaded) return here;
    await Promise.race([pending, new Promise((r) => setTimeout(r, 8000))]);
    return hereOf(query);
  };
  // Home as data (GET /api/home): every text, link, button and field, in the order the app draws them. Only a question's html and a problem card's parts[].html hold markup.
  // The caller has opened the page already (open): this starts no refresh. issues: false for a stream's draw, which must start no gh command at all.
  const homeData = async (here, query, { quiet, issues = true, releaseBase = "" }) => {
    const texts = await loopTexts(here), repos = reposOf(texts);
    // gone: a Track page led here because its track is gone. The address says it, not `said`, which would wait and then show on another track's page.
    // wait: a notification led here, and what it told of waits no longer.
    const lost = query.get("gone") === "wait" ? { text: "That does not wait for you now.", bad: false } : query.get("gone") !== "1" ? null : { text: core.loaded ? "That track is gone (paused, merged or removed)." : "Still loading. Open the track again in a moment.", bad: false };
    if (issues) core.homeIssues(call, () => here);
    const view = { ...core.homeLanes(here), here, repos: core.repos, loaded: core.loaded, refreshing: core.refreshing, up: HOWS.some((how) => A.up(how)), said: (quiet ? null : told()) ?? lost, links, codeChanged: changedCode() }; // a line that waits says more: what the tap that ended the track did
    if (!quiet) tell(null);
    const rowData = (lane) => (row) => ({ key: row.key, lane: lane.key, t: factsOf(lane, row, repos), title: row.title, href: row.item?.path && here && !releaseOf(row.item) ? trackHref(here.root, row.item.path) : runChat(row) ? chatHref(row, here) : null, url: httpsOnly(row.url), urlLabel: row.urlLabel ?? "Open on GitHub", root: rootOf(row, here),
      card: row.item?.problem ? { parts: problemParts(row.item.problem.text) } : null, deliveries: deliveryLines(row.item?.run), acts: rowActs(lane, row, here), ask: askFor(lane, row, here?.root ?? "", releaseBase) });
    const lanes = view.lanes.map((lane) => ({ key: lane.key, rows: lane.rows.map(rowData(lane)) }));
    const facts = lanes.flatMap((l) => l.rows.map((r) => r.t));
    const own = repos.map((r) => ({ ...r, url: httpsOnly(core.repos.find((x) => x.root === r.root)?.data.repoUrl), counts: repoCounts(r.root, facts) }));
    return {
      countKnown: countKnown(view), here: here && { root: here.root, name: here.root.split("/").pop() }, repos: own,
      loaded: !!view.loaded, refreshing: !!view.refreshing, up: !!view.up, codeChanged: !!view.codeChanged, warns: [...view.errs, ...view.musterErrs], engineDown: !!A.cache.get(MUSTER)?.files?.error, links: view.links, machines: machines.view(own, lanes),
      toasts: [toastOf(view.said)].filter(Boolean), picks: Object.fromEntries([...texts].map(([root, text]) => [root, pickRows(offered(text))])),
      lanes,
    };
  };
  // The pages' own streams (GET /events): each tells its page when it would now draw differently. One follower, three timers, all only while a stream is open.
  const pageStreams = new Set();
  let follower = null, timers = [], checking = false, again = false;
  const tabOf = (query) => (!query.has("tab") ? null : TABS.includes(query.get("tab")) ? query.get("tab") : TABS[0]);
  // What the clock alone moves in a row's facts stays out of the digest. A run's activity is 24 buckets that end now, so at each read the same work can stand in an older bucket: its sums stand for it, without the seconds of waiting.
  // last is the text that the page draws from it ("5m"), so a row's last change tells the page once a minute at most.
  const steady = (k, v) => (k === "last" ? age(v / 1000) : k === "activity" && v ? [v.tools, v.failed, v.commits].map((list) => list.reduce((a, b) => a + b, 0)) : v);
  const draw = async (s) => {
    const here = hereOf(s.query);
    // The Backlog page listens to this stream too, and Home's data holds only the first issues: so the whole kept list is in the digest.
    const home = async (keep) => JSON.stringify([await homeData(here, s.query, { quiet: true, issues: false }), here && A.cache.get(core.issuesKey(here.on, here.root))?.data], keep), but = (...drop) => (k, v) => (drop.includes(k) ? undefined : steady(k, v));
    if (s.at === "home") return home(steady);
    if (s.at === "assistant") return await home(steady) + JSON.stringify(await generalData());
    const found = chatTrackOf(here, s.query.get("path"));
    // what a read changes with no change of the track leaves out: toasts, the refreshing flag, and the texts that count time ("Last change 5m ago", a commit's age)
    const still = ["toasts", "refreshing", "since", "when", "last"];
    return found ? await home(but(...still)) + JSON.stringify(await trackData(here, found, tabOf(s.query), { quiet: true }), but(...still)) : "gone"; // a page that shows a track shows Home's list or its rail beside it: one stream is for both
  };
  const check = async () => {
    if (checking) { again = true; return; }
    checking = true;
    try {
      do {
        again = false;
        for (const s of [...pageStreams]) {
          if (s.last === undefined) continue; // still opening
          try { const d = A.digest(await draw(s)); if (d !== s.last) { s.last = d; s.write("event: changed\ndata: {}\n\n"); } } catch { /* this stream, this time */ }
        }
      } while (again);
    } finally { checking = false; }
  };
  const paths = () => [...pageStreams].filter((s) => s.path).flatMap((s) => [`${s.path}/docs`, ...(s.logDir ? [s.logDir] : [])]);
  let engineRead = null, engineAt = 0;
  const refreshEngine = (force = false) => {
    if (engineRead) return engineRead;
    if (!force && Date.now() - engineAt < 5000) return Promise.resolve();
    engineAt = Date.now();
    engineRead = core.loadMuster(null, call, true).catch(() => false).finally(() => { engineRead = null; });
    return engineRead;
  };
  const rereadEngine = async () => { await engineRead; return refreshEngine(true); }; // after a change: a read that is under way began before it
  const readMachines = (force) => machines.refresh(() => check(), force); // the other machines (--link); a read holds back nothing else
  const startTimers = () => {
    readMachines().catch(() => {});
    // ponytail: the engine is read each 5 s while a page is open. A watch on its data dir was tried in the plan and cut: the dir holds every run's sandbox, changes without stop, and its layout is the engine's own. Upgrade when muster can say "changed" itself.
    timers = [
      every(() => Promise.all([refreshEngine().then(check), A.poll().then(check).then(() => follower?.sync()), readMachines()]), 5000), // each on its own: a multiplexer that hangs holds back no news of the engine. poll: a multiplexer whose events do not tell every change; sync: a multiplexer that came up since is followed (#643)

      every(async () => {
        if (auto) for (const root of new Set([...pageStreams].map((s) => hereOf(s.query)?.root))) { const here = root && { root, on: null }; if (here && Date.now() - last > GH_TTL) refresh(here); }
        await pending; await check();
      }, GH_TTL),
      every(() => pageStreams.forEach((s) => s.write(": keep\n\n")), 25000),
    ];
  };
  const onChange = async () => { await A.look().catch(() => {}); await check(); follower?.sync(); };

  const startedText = (folder, how = A.first) => ({ text: `Agent started in ${folder}. ${how === "forge" ? "It runs in Forge, with no terminal window. Chat with it here." : `It runs in ${A.terminal().where} on this machine. You can also chat with it here.`}`, bad: false });
  // The agent kinds installed for the server's own place. Only a list that is not known yet gives CLAUDE; a known list with none installed is empty.
  const ownKinds = () => { const k = core.agentList(null); return k?.length ? k.filter((a) => a.installed) : [CLAUDE]; };
  const kindsNow = () => { const k = ownKinds(); return k.length ? k : [CLAUDE]; };
  // The two places an agent opens. openerOf: the agent kinds one place can start now, those not proven there (unproven, each with its why), and why it can start none (off), or null.
  const HOWS = ["terminal", "forge"];
  const openerOf = async (how) => {
    const all = how === A.first ? core.agentList(null) ?? [] : (await A.kindsOf(how).catch(() => null)) ?? [];
    const kinds = how === A.first ? ownKinds() : all.filter((a) => a.installed), unproven = all.filter((a) => a.why);
    return { how, kinds, unproven, off: !A.up(how) ? placeWords(how).off : kinds.length ? null : unproven.length ? NONE_PROVEN : NO_KIND };
  };
  // Every kind the dialog's terminal and Forge places list: those installed for some place, then those only known as not proven. Each once.
  const listed = (sand) => [...sand.kinds, ...sand.openers.flatMap((o) => o.unproven)].filter((a, i, all) => all.findIndex((b) => b.key === a.key) === i);
  // Why a place cannot start a kind: that it is not proven there, when the place said so.
  const offIn = ({ how, unproven }, a) => unproven.find((k) => k.key === a.key)?.why ?? notHere(how, a.name);
  // A Sandboxed start. kinds: every agent kind that is installed for some place, once, as the first open place knows it (#862: the server's own place alone can miss one).
  // A draft's run opens no agent, so a kind that is only not proven in a terminal (it has a why, and is installed) counts as installed.
  // With no draft an agent opens to start the run: howOf(kind) is the place it opens in, the first one (the server's own first) that is up and can start that kind,
  // and why(kind) the reason when there is none (#859). A draft's run opens no agent, so no place's kinds hold it.
  const sandOf = async ({ draft, muster }) => {
    const openers = await Promise.all([A.first, ...HOWS.filter((how) => how !== A.first)].map(openerOf)), open = openers.filter((o) => !o.off);
    const unproven = draft ? openers.flatMap((o) => o.unproven).map(({ why: _, ...k }) => ({ ...k, installed: true })) : [];
    const kinds = [...[...open, ...openers.filter((o) => o.off)].flatMap((o) => o.kinds), ...unproven].filter((a, i, all) => all.findIndex((b) => b.key === a.key) === i);
    const howOf = (a) => (draft ? null : open.find((o) => o.kinds.some((k) => k.key === a.key))?.how ?? null), why = (a) => (draft || howOf(a) ? null : noPlace(a.name));
    return { openers, kinds, howOf, why, off: !muster ? PLACES.sandboxed.off : !kinds.length ? NO_KIND : kinds.every(why) ? NO_OPENER : null };
  };
  // The repository a Start form or address names. With no name, the only one; a name that is not known is never another one.
  const repoOf = (params) => core.repos.find((r) => r.root === params.get("repo")) ?? (!params.get("repo") && core.repos.length === 1 ? core.repos[0] : null);
  // What GET /api/backlog draws from: null when no repository is known.
  const backlogOf = async (query) => {
    const here = hereOf(query);
    if (!here) return null;
    let all = A.cache.get(core.issuesKey(null, here.root))?.data;
    if (all === undefined) { await core.loadIssues(here.root, null); all = A.cache.get(core.issuesKey(null, here.root))?.data; }
    const issues = all ?? [], picked = query.getAll("label"), q = query.get("q") ?? "";
    const me = core.snap(here.root, null)?.data?.me ?? null, asked = query.get("by"), by = BACKLOG_FILTERS.some(([k]) => k === asked) && (asked !== "yours" || me) ? asked : "all";
    return { here, issues, shown: withLabels(issues.filter((i) => backlogPass(i, by, me)), picked).filter((i) => matchQ(i, q)), picked, q, by, me, stale: !all };
  };
  // What GET /api/start draws from: { repos } when no repository is picked, { gone } for a draft that is gone, else the form's facts.
  // A value in the address that is not a choice gives the default.
  const startOf = async (query) => {
    const repo = repoOf(query);
    if (!repo) return { repos: core.repos };
    const sent = Object.fromEntries(query), one = (list, v) => (list.some(([k]) => k === v) ? v : null), dl = await core.devLoop(repo.root, null, script);
    let draft = null, issues = null;
    if (query.get("draft")) { draft = draftOf(repo, query.get("draft")); if (!draft) return { gone: true }; }
    else {
      let all = A.cache.get(core.issuesKey(null, repo.root))?.data;
      if (all === undefined) all = await core.loadIssues(repo.root, null);
      issues = all ?? null; // all of them: the app searches as the person types
    }
    const way = wayOf(["full-access", "sandboxed"].includes(sent.way) ? sent.way : null, dl?.buildWith ?? null), agent = ["claude", "codex", "pi", "omp"].includes(sent.agent) ? sent.agent : null;
    return { repo, draft, issues, text: dl?.text ?? null, places: await placesOf({ draft, muster: !!core.musterOf(null)?.starts }),
      defaultHarness: agent ?? dl?.startHarness ?? null, agent: agent ?? pickAgent(kindsNow())?.key, how: sent.how ?? dl?.startPlace, way, mode: modeFor(one(MODES, sent.mode), dl?.fileMode ?? null) };
  };
  // Every place of the Start dialog, also one that is off: { key, kinds, off }. Each has every kind that is installed for some place: one it cannot start is sent off with its reason, never left out (#861). Terminal and Forge also list each kind that is not proven.
  const placesOf = async ({ draft, muster }) => {
    const sand = await sandOf({ draft, muster });
    return [...HOWS.map((how) => sand.openers.find((o) => o.how === how)).map((o) => ({ key: o.how, off: o.off, kinds: listed(sand).map((a) => o.kinds.find((k) => k.key === a.key) ?? { ...a, off: offIn(o, a) }) })),
      { key: "sandboxed", off: sand.off, kinds: sand.kinds.filter((a) => canStartRun({ muster: true, kind: kindFor(a.key) })).map((a) => ({ ...a, off: sand.why(a) })) }];
  };
  // Those facts as data, with the defaults: the place, the mode, and the agent kind of each place (on). The place is the wanted one, also when it is off: no other place is chosen for the person.
  const startData = (v) => {
    const repos = reposOf(new Map()), now = Date.now();
    if (!v.repo) return { repo: null, repos };
    const kindData = (a, on) => { const list = modelsOf(a, v.text); return { key: a.key, name: a.name, on, off: a.off ?? null, none: list.length ? null : noModels(a, v.text), models: list.map((m) => ({ value: pickValue(m), label: m.label })) }; };
    const kindsData = (list, strict) => { const can = list.filter((a) => !a.off), on = can.find((a) => a.key === (strict ? v.defaultHarness : v.agent)) ?? (strict ? null : can[0]); return list.map((a) => kindData(a, a === on)); }; // An explicit Full access agent is never replaced when this place cannot start it.
    return { repo: { root: v.repo.root, name: v.repo.root.split("/").pop() }, repos, draft: v.draft && { slug: v.draft.slug, title: humanize(v.draft.slug), line: sandboxedLine({ draft: v.draft }) },
      issues: v.issues && v.issues.map((i) => ({ number: i.number, title: i.title, meta: backlogRow(i, now).meta })),
      places: v.places.map((p) => ({ key: p.key, label: PLACES[p.key].label, text: placeWords(p.key).text, off: p.off, kinds: kindsData(p.kinds, p.key !== "sandboxed" && !!v.defaultHarness) })),
      defaultHarness: v.defaultHarness, place: v.way === "sandboxed" ? "sandboxed" : HOWS.includes(v.how) ? v.how : A.first, modes: MODES, mode: v.mode,
      sandNote: v.draft ? "A Sandboxed run from a draft uses the engine's model." : "This model is for the agent that opens. The Sandboxed run it starts uses the engine's model." };
  };
  // An API's answer for what is not there. While the first load still runs nobody knows, so it is not a 404: the app offers Try again.
  const missing = (error, status = 404, more = {}) => { const known = core.loaded; return { status: known ? status : 503, headers: JSON_HEAD, body: JSON.stringify(known ? { error, ...more } : { error: "Home is still loading." }) }; };
  const draftOf = (repo, slug) => repo.data.drafts.find((d) => d.slug === slug) ?? null;
  const startWork = (form, shared = null) => act(async () => {
    let key = null, opening = false;
    const back = (text, field, leave = false) => ({ ok: false, text, field, leave });
    try {
      await A.look();
      const repo = repoOf(form);
      if (!repo) return back("That repository is not known now. Nothing started.", "repo");
      const slug = form.get("draft"), from = form.get("from");
      key = slug ? `draft:${repo.root}:${slug}` : from === "issue" ? `issue:${repo.root}#${Number(form.get("issue"))}` : `scratch:${repo.root}:${slugify((form.get("title") ?? "").trim()) || (form.get("title") ?? "").trim()}`;
      if (key && started(key)) return back("That was started already.", "what", true);
      const sandboxed = form.get("way") === "sandboxed", dl = await core.devLoop(repo.root, null, script), named = (!sandboxed && (form.get("how") || dl?.startPlace)) || A.first; // the place that was picked, "terminal" or "forge"; none: the server's own
      if (!HOWS.includes(named)) return back("That place is not known. Nothing started.", "place");
      // Sandboxed names no place: with no draft its agent opens in a place that is up and can start the picked kind, else the start is refused with the reason GET /api/start gave.
      const sand = sandboxed ? await sandOf({ draft: slug, muster: !!core.musterOf(null)?.starts }) : null;
      const opener = sand ?? await openerOf(named), { kinds, off } = opener;
      if (off) return back(off, "place");
      const wantedAgent = form.get("agent") || (!sandboxed && dl?.startHarness);
      const agent = kinds.find((a) => a.key === wantedAgent) ?? (wantedAgent ? null : pickAgent(sand ? kinds.filter((a) => !sand.why(a)) : kinds) ?? CLAUDE);
      if (agent && sand?.why(agent)) return back(sand.why(agent), "kind");
      const how = (agent && sand?.howOf(agent)) || named;
      const listedKind = agent || sandboxed ? null : listed(await sandOf({ muster: true })).find((a) => a.key === wantedAgent); // a kind the dialog showed here, off
      if (!agent) return back(listedKind ? offIn(opener, listedKind) : "That agent is not installed now. Pick again.", "kind"); // never another kind in its place: the model radio the form sent is the other kind's
      const mode = MODES.some(([k]) => k === form.get("mode")) ? form.get("mode") : modeFor(null, dl?.fileMode ?? null);
      const sent = form.get("custom") === "1" ? form.get("model." + agent.key) || null : null, loop = dl?.text ?? null;
      const pm = sent ? pickedModel(agent, sent, loop) : { name: null }; // the name must still start the model the page showed
      if (pm.refused) return back(pm.refused, "model");
      const model = pm.name;
      if (sandboxed && !canStartRun({ muster: !!core.musterOf(null)?.starts, kind: kindFor(agent.key) })) return back(REFUSED, "kind");
      const done = async (text, opened, track = null, chatText = text) => {
        if (key) tapped(key, "", key.startsWith("scratch:") ? null : opened); // the same title later can be other work
        await fresh({ root: repo.root, on: null });
        return { ok: true, text, root: repo.root, track, chatText };
      };
      if (slug) {
        const draft = draftOf(repo, slug);
        if (!draft) return back("That draft is gone.", undefined, true);
        const bad = await core.checkDraft({ root: repo.root, on: null, draft, call });
        if (bad) return back(bad);
        if (!sandboxed) {
          say("Opening the agent…");
          opening = true;
          const opened = await core.openAgent(repo.root, draftStep(draft, mode).task, { agent, on: null, model, script, loop, how, mode });
          return done(startedText(repo.root, how).text, opened, null, "Opened an agent to continue the draft.");
        }
        const r = await core.draftRun({ root: repo.root, on: null, draft, agent, mode, say, call, willLaunch: () => { opening = true; } });
        if (r.ok === false) return back(r.message);
        return done(r.message ?? `The run started on the branch ${r.branch}. It carries on when you leave. Its questions and finished work appear in Home; a coordinator can check and report them when you ask.`, null, r.worktree);
      }
      let issue = null;
      if (from === "issue") {
        const all = await core.loadIssues(repo.root, null);
        if (!all) return back("gh unavailable — try again.", "what");
        issue = all.find((i) => i.number === Number(form.get("issue"))) ?? null;
      }
      const title = issue ? issue.title : (form.get("title") ?? "").trim();
      if (!title) return back("Pick an issue or type a title.", "what");
      const kept = shared ?? await pathsOf(form.getAll("image"), "start");
      if (kept.no) return back(kept.no, "what");
      const p = await core.prepareStart({ root: repo.root, on: null, base: core.snap(repo.root, null)?.base ?? "origin/main", repoName: repo.root.split("/").pop(), issue, title,
        brief: (form.get("brief") ?? "").trim(), alsoIssue: !issue && form.get("also") === "on", mode, agent, way: sandboxed ? "sandboxed" : "full-access", say, call, pictures: kept.paths });
      if (!p.ok) return back(p.message, p.field);
      if (!sandboxed) say("Opening the agent…"); // a Sandboxed start said it in prepareStart
      opening = true;
      const opened = await core.openAgent(p.path, p.task, { agent, on: null, model, script, loop, how, mode });
      return done(startedText(p.path, how).text, opened, sandboxed ? null : p.path,
        sandboxed ? `Opened an intake agent for ${issue ? "#" + issue.number : title}.` : undefined);
    } catch (e) {
      const lost = !!(e?.uncertain || (opening && (e?.killed || e?.signal || e?.code === "ERR_CHILD_PROCESS_STDIO_MAXBUFFER")));
      if (lost && key) tapped(key, ""); // the agent may run: hold Start as after a start
      return { ...back(String(e?.message ?? e)), lost };
    }
  }, (text) => ({ ok: false, text }));
  let releasing = null; // the release answer that runs now: { key, answer }
  // The release origin: the release page and its stylesheet, nothing else. Every outcome is a 200 page of its own and never the server's `said`, so the app origin shows no toast for it.
  // Threat: a release server that served the whole app would let a script in any page reach the release code's page. Controls: RELEASE_CSP, this route list, and core.answer's `release` flag.
  const releaseApp = async ({ method, path, query, form, other = "" }) => {
    if (method === "GET" && path === "/home.css") return { status: 200, headers: { "content-type": "text/css; charset=utf-8" }, body: CSS };
    if (!(path === "/release" && method === "GET") && !(path === "/answer" && method === "POST")) return { status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Not here." };
    const get = (k) => (method === "GET" ? query : form).get(k) ?? "";
    const id = get("id"), pick = get("pick");
    let returnPath = homeOf(get), validBack = "";
    try {
      const value = get("back"), base = "http://localhost", url = new URL(value, base);
      if (value.startsWith("/") && !value.startsWith("//") && !value.startsWith("/\\") && url.origin === base && ["/", "/backlog", "/done", "/track"].includes(url.pathname)) validBack = returnPath = url.pathname + url.search + url.hash;
    } catch {}
    const back = other + returnPath;
    const keep = Object.fromEntries(["id", "repo", "track", "tab", "pick"].map((k) => [k, get(k)]).filter(([, v]) => v !== ""));
    if (validBack) keep.back = validBack;
    const page = (said) => ({ status: 200, body: releasePage({ title: RELEASE_PICKS.includes(pick) ? pick : "Release", said, back }) });
    const refuse = (text, retry = true) => page({ text, again: retry ? `/release?${new URLSearchParams(keep)}` : null });
    const ask = (confirmed, code) => core.answer(id, { picks: [pick] }, { on: null, call, confirmed, code, release: true });
    const show = (r) => {
      if (r.confirm) return { status: 200, body: releasePage({ title: r.confirm.label, text: (r.confirm.again ? "This request changed. Nothing ran yet. " : "") + r.confirm.text, fields: { ...keep, confirmed: r.confirm.token }, label: r.confirm.label, back, code: r.confirm.code === true }) };
      if (r.refused) return refuse(r.refused, r.refused !== RELEASE_ONLY && !r.refused.startsWith("That request is gone"));
      if (r.done) return page(toastOf(r.done));
      return { status: 500, body: "Nothing should have run: tell the developer." };
    };
    try {
      if (method === "GET") return show(await ask(null, null));
      // a reload of the result page posts the form again: harmless, the request is gone by then and the answer is "That request is gone…"
      // A second tap while the first runs gets the first one's result: the browser shows only the last answer, and Home shows none.
      const keyFields = new URLSearchParams(form); keyFields.delete("back");
      const key = keyFields.toString();
      if (releasing?.key === key) return show(await releasing.answer);
      return await act(() => guard("/answer", id, async () => {
        releasing = { key, answer: ask(form.get("confirmed"), form.get("code")) };
        try { return show(await releasing.answer); } finally { releasing = null; }
      }, refuse), (text) => refuse(text));
    } catch (e) { return page({ title: "That failed", text: `${e?.message ?? e}. It may have run: look at Home before you try again.` }); }
  };
  // ponytail: one `said` line for every browser; with two devices open, the device that loads first shows it. Per-device lines when that hurts.
  // A POST that asked for JSON gets JSON: what the page flow would redirect, ask or draw. Its toast travels in the answer, so the next page does not show it again.
  // It runs inside the tap's own store: a tap that said nothing of its own worked, and an older message that waits in `said` stays for the next page.
  // gone(): the connection of the tap was lost, so nobody got its answer. Its message then waits in `said` too: after a long tap it is the only word of what was kept.
  const asJson = (r) => {
    if (r.headers?.["content-type"] === JSON_HEAD["content-type"]) return r;
    const json = (body) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(body) });
    if (r.confirm) return json({ ok: false, confirm: r.confirm });
    const toast = toastOf(told()), ok = !told()?.bad, field = told()?.field; // field: what a refused Start is about ("repo", "what", "place", "kind" or "model"), for the app to say the reason there
    return json(r.status === 303 ? { ok, toast, location: r.headers.location } : { ok: false, ...(field ? { field } : {}), toast: toast ?? { tone: "stop", title: "Nothing ran.", text: "", sticky: false } });
  };
  const answer = async (req) => {
    if (req.method !== "POST" || req.release || !wantsJson(req)) return route(req);
    const own = { said: null, id: tapId(req.form.get("tap")), step: null };
    running.add(own); try { return await tap.run(own, async () => asJson(await route(req))); } finally { if (own.said && req.gone?.()) said = own.said; running.delete(own); }
  };
  // An update or a restart passes a shut gate: while a run is on it only answers ok, so a second device follows the same work. A check would start a command that the restart cuts off.
  return async (req) => {
    if (req.method !== "POST") return answer(req);
    if (shut && !(req.path === "/update" && req.form.get("act") !== "check")) return !req.release && wantsJson(req)
      ? { status: 200, headers: JSON_HEAD, body: JSON.stringify({ ok: false, ...(req.path === "/settings" && { error: RESTARTS }), said: RESTARTS, toast: { tone: "stop", title: RESTARTS, text: "Try again when Home is back.", sticky: false } }) }
      : { status: 503, headers: { "content-type": "text/plain; charset=utf-8" }, body: RESTARTS };
    posts++; try { return await answer(req); } finally { posts--; }
  };
  async function route(req) {
    const { method, path, query, form } = req, release = req.release === true, other = req.other ?? "";
    if (release && path === "/settings-review" && ["GET", "POST"].includes(method)) {
      const review = async () => ({ status: 200, body: await config.review(req) });
      return method === "GET" ? review() : act(review, (text) => ({ status: 200, body: releasePage({ title: "Settings", said: { text }, back: other + "/settings" }) }));
    }
    if (release) return releaseApp(req);
    if (method === "GET" && path === "/api/settings/models") {
      let data;
      try { data = { models: await modelList(query.get("kind")) }; } catch { data = { error: "Models could not be read. Enter a model yourself." }; }
      return { status: 200, headers: JSON_HEAD, body: JSON.stringify(data) };
    }
    if ((method === "GET" && ["/api/settings", "/api/settings/repo"].includes(path)) || (method === "POST" && path === "/settings")) {
      const json = (data) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(data) });
      const run = async () => {
        const r = await config.api(req);
        if (r.error || method !== "GET") return json(r);
        if (path !== "/api/settings") return json(withArt(r, [r.values?.icon]));
        // A folder that hangs or cannot be read holds up nothing: its name picks the icon.
        const icons = Object.fromEntries(await Promise.all([...new Set([...r.repos.map((x) => x.path), ...r.folders])].map(async (root) =>
          [root, repoIcon(root, await Promise.race([loopText(root).catch(() => null), new Promise((done) => setTimeout(done, 1000, null))]))])));
        return json(withArt({ ...r, push: push && { key: push.key ?? null, origin: push.origin }, icons }, Object.values(icons)));
      };
      return method === "GET" ? run() : act(run, (error) => json({ ok: false, error }));
    }
    // Notifications on this device (push.js). A device is kept only for the address that a notification opens, so the local port refuses it.
    if (method === "POST" && ["/push/on", "/push/off", "/push/test"].includes(path)) {
      const json = (data) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(data) }), sub = subscriptionOf(form);
      if (!push || req.headers.origin !== push.origin) return json({ ok: false, said: "Open Home at its Tailscale address first." });
      if (!sub) return json({ ok: false, said: "This browser gave no Apple push address." });
      if (path === "/push/test") {
        const sent = await push.test(sub.endpoint);
        return json({ ok: true, sent: sent === "accepted" && !(await waiting()) ? "blind" : sent });
      }
      if (path === "/push/on") { push.on(sub); push.look(); } else push.off(sub.endpoint);
      return json({ ok: true });
    }
    // The address in a notification. It reads the engine: with every page closed, the rows here are old.
    if (method === "GET" && path === "/request") {
      const id = query.get("id") ?? "", found = await waiting(), one = found?.find((w) => w.id === id);
      if (found && !one) return go("/", { gone: "wait" });
      const rowOf = () => { const rows = core.homeLanes(hereOf(query)).lanes.flatMap((l) => l.rows); return rows.find((r) => one.request && r.requests?.some((q) => q.id === one.request)) ?? rows.find((r) => r.run?.card === one.run_card) ?? null; };
      let row = null;
      if (one) {
        if (auto && !core.loaded) await open(query);
        const read = await rereadEngine();
        row = rowOf();
        if (auto && !row?.item?.path && read !== false) { await Promise.race([fresh(hereOf(query)), new Promise((r) => setTimeout(r, 8000).unref())]); row = rowOf(); } // a worktree made since the last read
      }
      if (!row) return { status: 503, body: layout("Home", `<main><h1>Home cannot tell now</h1><p>Home could not read what waits for you. It can still be open.</p><p>${ID.test(id) ? link(`/request?id=${id}`, "Try again") : ""} ${link("/", "Home")}</p></main>`) };
      const at = row.item?.path && !releaseOf(row.item) ? trackHref(rootOf(row, null) ?? "", row.item.path) : runChat(row) && !releaseOf(row.item) ? trackHref(rootOf(row, null) ?? "", runChat(row), "chat") : null;
      return { status: 303, headers: { location: at ? `${at}#q-${one.request ?? ""}` : `/#r-${encodeURIComponent(row.key)}` } };
    }
    if (path === "/release") return { status: 404, body: link("/", "Home") };
    // The server keeps no page state: each form sends the repository it was drawn for, and each way back to Home (a redirect, Cancel) names it again.
    // A form on the Track page also sends its worktree (track) and tab: the way back is that page.
    const place = Object.fromEntries(["track", "tab"].filter((k) => form.get(k)).map((k) => [k, form.get(k)]));
    const home = place.track ? go("/track", { repo: form.get("repo"), path: place.track, tab: place.tab }) : go("/", { repo: form.get("repo") ?? query.get("repo") });
    const gone = (text) => { tell({ text, bad: true }); return home; };
    // Asks first: the confirm page, and the same as data for asJson. Nothing has run.
    const asks = ({ text, action, fields, label, code = false }) => ({ status: 200, body: confirmPage({ text, action, fields, label, back: home.headers.location, code }), confirm: { text, action, fields, label } });
    if (method === "GET" && path === "/api/home") {
      const here = await open(query);
      const data = await homeData(here, query, { quiet: query.get("auto") === "1", releaseBase: other });
      return { status: 200, headers: JSON_HEAD, body: JSON.stringify(withArt(data, data.repos.map((r) => r.icon))) };
    }
    if (method === "GET" && path === "/api/assistant") return { status: 200, headers: JSON_HEAD, body: JSON.stringify(await generalData()) };
    // The Backlog as data. A repository that is named and unknown is a 404, not the first one.
    if (method === "GET" && path === "/api/backlog") {
      await (core.loaded ? A.look() : open(query)); // before the first load has ended the repositories are not known yet: wait for it as Home does
      const b = core.repos.some((r) => r.root === query.get("repo")) || !query.has("repo") ? await backlogOf(query) : null;
      if (!b) return missing("No such repository.");
      const { here, issues, shown, picked, q, by, me, stale } = b, now = Date.now(), up = HOWS.some((how) => A.up(how));
      const rows = shown.map((i) => {
        const c = backlogCells(i, { me, now });
        return { number: i.number, ref: c.ref, url: typeof c.url === "string" && c.url.startsWith("https://") ? c.url : null, title: c.title, body: i.body ?? "", sub: c.sub, labels: c.labels, from: c.from, by: c.by, age: c.age,
          start: pausedBranch(i) !== null ? "Resume" : "Start", text: `${i.number} ${c.title} ${c.sub} ${c.labels.join(" ")}`.toLowerCase() };
      });
      return { status: 200, headers: JSON_HEAD, body: JSON.stringify({
        here: { root: here.root, name: here.root.split("/").pop() }, issuesUrl: httpsOnly(core.repos.find((r) => r.root === here.root)?.data.repoUrl + "/issues"), repos: core.repos.map((r) => ({ root: r.root, label: repoLabel(r, core.repos) })), up, stale, by, q,
        filters: BACKLOG_FILTERS.filter(([k]) => k !== "yours" || me).map(([key, label]) => ({ key, label, on: key === by })),
        labels: labelCounts(issues).map(([name, count]) => ({ name, count, on: picked.includes(name) })), total: issues.length,
        invite: issues.length ? EMPTY.backlog(q, picked.join(" + ")) : null, rows }) };
    }
    // The Start form as data. A repository that is named and unknown is a 404, a draft that is gone a 410 (its repository is still there).
    if (method === "GET" && path === "/api/start") {
      await (core.loaded ? A.look() : open(query));
      const v = await startOf(query);
      if (v.gone) return missing("That draft is gone.", 410);
      if (!v.repo && (query.get("repo") || !core.loaded)) return missing("No such repository.");
      const data = startData(v);
      return { status: 200, headers: JSON_HEAD, body: JSON.stringify(withArt(data, data.repos.map((r) => r.icon))) };
    }
    if (method === "GET" && SHELL[path]) {
      const frames = [...terminalOrigins(readTerminal).values()];
      return { status: 200, csp: frames.length ? CSP.replace("frame-src 'self'", "frame-src 'self' " + frames.join(" ")) : CSP, body: layout(SHELL[path], '<div id="app"></div>', `<meta name="forge-boot" content="${esc(update?.state().boot ?? "")}"><script src="/app/theme.js"></script><link rel="icon" type="image/png" sizes="512x512" href="/app/icon.png"><link rel="icon" type="image/svg+xml" href="/app/icon.svg"><link rel="apple-touch-icon" href="/app/icon-full.png"><link rel="manifest" href="/manifest.webmanifest"><link rel="stylesheet" href="/chat.css"><script type="module" src="/app/${path === "/settings" ? "settings" : "main"}.js"></script>`) };
    }
    if (method === "GET" && path === "/events") {
      const text = (status, body) => ({ status, headers: { "content-type": "text/plain; charset=utf-8" }, body });
      const site = req.headers["sec-fetch-site"];
      if (site !== undefined && site !== "same-origin") return text(403, "Wrong site.");
      if (!watch) return text(404, "No events here.");
      await A.look();
      const here = hereOf(query), at = query.get("at"), found = at === "track" ? chatTrackOf(here, query.get("path")) : null;
      if (!["home", "assistant"].includes(at) && !(at === "track" && found)) return text(404, "No page here.");
      if (pageStreams.size >= 8) return text(429, "Too many open pages.");
      return { stream: (write, onClose, closed = () => false) => {
        const s = { at, query, write, path: found?.chatOnly ? null : found?.row.item.path, logDir: null, last: undefined };
        onClose(() => { // first: a start that fails still gives back its place
          pageStreams.delete(s);
          if (pageStreams.size) return follower?.sync();
          follower?.stop(); follower = null; timers.forEach((t) => never(t)); timers = [];
        });
        if (closed()) return; // the server runs the handlers at once
        if (!pageStreams.size) { follower = watch({ paths, onChange }); startTimers(); }
        pageStreams.add(s);
        write(": ok\n\n");
        for (const own of running) if (own.step) tellStep(s, own);
        (async () => {
          if (s.path) {
            try { // a commit or a branch change in this worktree appends to its own HEAD log; "logs/HEAD", not "logs": the latter is the main checkout's shared folder
              const g = await A.exec("git", ["-C", s.path, "rev-parse", "--path-format=absolute", "--git-path", "logs/HEAD"]);
              if (g.code === 0 && g.stdout.trim().endsWith("/HEAD")) s.logDir = g.stdout.trim().slice(0, -5);
            } catch { /* that folder is left out */ }
          }
          try { s.last = A.digest(await draw(s)); } catch { s.last = null; }
          if (pageStreams.has(s)) write("event: changed\ndata: {}\n\n"); // the app read its data before this digest: what changed in between is in no later one, so it reads again
          follower?.sync();
        })();
      } };
    }
    if (method === "GET" && path === "/api/track") {
      const here = await open(query), found = chatTrackOf(here, query.get("path"));
      if (!found) {
        const away = go("/", { repo: query.get("repo"), auto: query.get("auto"), gone: "1" }); // auto: maybe nobody reads Home either
        return missing("That track is gone (paused, merged or removed).", 404, { location: away.headers.location });
      }
      const tab = tabOf(query), o = { quiet: query.get("auto") === "1", releaseBase: other, edit: query.get("edit") === "1" && (tab === "design" || tab === "plan") };
      const data = await trackData(here, found, tab, o);
      return { status: 200, headers: JSON_HEAD, body: JSON.stringify(withArt(data, [data.t?.repo?.icon])) };
    }
    if (method === "GET" && path === "/vendor/lucide.json") return { status: 200, headers: { "content-type": "application/json; charset=utf-8" }, body: readFileSync(new URL("./vendor/lucide.json", import.meta.url), "utf8") };
    if (method === "GET" && path === "/vendor/htm-preact.mjs") return { status: 200, headers: { "content-type": "text/javascript; charset=utf-8" }, body: readFileSync(new URL("./vendor/htm-preact.mjs", import.meta.url), "utf8") };
    const appFile = method === "GET" ? /^\/app\/([a-z]+\.js)$/.exec(path)?.[1] : undefined;
    if (appFile && APP_FILES.includes(appFile)) return { status: 200, headers: { "content-type": "text/javascript; charset=utf-8" }, body: readFileSync(new URL("./app/" + appFile, import.meta.url), "utf8") };
    if (method === "GET" && Object.hasOwn(ICONS, path)) return { status: 200, headers: { "content-type": ICONS[path] }, body: readFileSync(new URL("." + path, import.meta.url)) };
    if (method === "GET" && path === "/manifest.webmanifest") return { status: 200, headers: { "content-type": "application/manifest+json" }, body: manifest };
    if (method === "GET" && path === "/favicon.ico") return { status: 204, body: "" }; // a browser asks for it on every load: no picture, and no 404 line in its log
    if (method === "GET" && path === "/home.css") return { status: 200, headers: { "content-type": "text/css; charset=utf-8" }, body: CSS };
    if (method === "GET" && path === "/chat.css") return { status: 200, headers: { "content-type": "text/css; charset=utf-8" }, body: CHAT_CSS };
    if (method === "GET" && path === "/chat/events") {
      const site = req.headers["sec-fetch-site"];
      if (site !== undefined && site !== "same-origin") return { status: 403, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Wrong site." };
      if (query.get("path")) await open(query);
      const { here, found, scope } = chatAt(query, "path");
      // A proposed start with no run type takes its repository's build-with line, so the repositories come first: a 404 is tried again after 5 s.
      if (scope && !core.loaded) await open(query);
      if (scope && !core.loaded) return { status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "No chat here." };
      const relay = scope ? await assistantInfo(scope) : found && chatOf(found.row);
      if (!relay?.id || query.get("chat") !== relay.id) return { status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "No chat here." };
      if (scope) await Promise.all(core.repos.filter((r) => !r.on).map((r) => loopText(r.root))); // never rejects: a failed read gives the kept text or null
      if ((streams.get(relay.id) ?? 0) >= 4) return { status: 429, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Too many open chats." };
      const { root, branch, path } = found?.row.item ?? {}, track = found?.chatOnly ?? path;
      const at = { repo: found ? here?.root ?? "" : "", track: track ?? "", chat: relay.id, branch, assistant: scope, repoUrl: core.repos.find(r => r.root === root)?.data.repoUrl, ...(relay.term ? { term: true, interrupt: relay.interrupt, reply: relay.reply, noReply: relay.noReply } : {}) };
      if (relay.term) { // reply changes while the stream is open (the agent asks, then works): each piece reads it from the server's own current row
        Object.defineProperty(at, "reply", { enumerable: true, get() { const row = trackOf(hereOf(query), query.get("path")), now = row && chatOf(row.row); return now?.term ? now.reply : relay.reply; } });
        Object.defineProperty(at, "noReply", { enumerable: true, get() { const row = trackOf(hereOf(query), query.get("path")), now = row && chatOf(row.row); return now?.term ? now.noReply : relay.noReply; } });
      }
      if (scope) {
        at.runHref = (name, card) => {
          if (!card || (scope !== "general" && scope !== card)) return null;
          for (const lane of core.homeLanes(null).lanes) for (const row of lane.rows) {
            if (row.on || row.run?.card !== card || !sameRepo(row.run.repo, name) || releaseOf(row.item)) continue;
            const repo = core.repos.find((r) => !r.on && r.root === row.item.root && sameRepo(r.data.nwo, name));
            if (repo) return row.item.path ? trackHref(repo.root, row.item.path) : chatHref(row, repo);
          }
          return null;
        };
        at.wayOf = (name) => {
          const repo = core.repos.find((r) => !r.on && sameRepo(r.data.nwo, name));
          const text = repo ? keptText(repo.root) : null;
          return text === null ? null : wayOf(null, buildWith(text)) === "sandboxed" ? "Sandboxed" : "Full access"; // null: the line could not be read, and the card says so
        };
      }
      return { stream: (write, onClose, closed = () => false) => {
        let timer = null, poll = null, child = null, ended = false, quiet = null, caught = false, heard = false, starting = false;
        const opened = Date.now();
        const state = chatState(relay), sent = new Map(), held = new Map();
        const cleanup = () => { ended = true; clearTimeout(timer); clearTimeout(poll); clearTimeout(quiet); held.clear(); child?.stop(); };
        onClose(() => { cleanup(); streams.set(relay.id, streams.get(relay.id) - 1); }); // first: a start that fails still gives back its place
        streams.set(relay.id, (streams.get(relay.id) ?? 0) + 1); // counted here, after the handler: a reader that left while Home looked never runs its handlers
        if (closed()) return; // the server runs the handlers at once
        child = A.stream("muster", relay.term ? ["chat", "watch", relay.card, `--session=${relay.id}`] : ["relay", "watch", relay.id, ...(scope ? [] : ["--track", at.track])]);
        let assistantNow = relay;
        const current = () => {
          const now = chatAt(query, "path");
          return scope ? now.scope === scope && assistantNow : !now.scope && now.found && chatOf(now.found.row);
        };
        const owned = () => { const now = current(); return now?.id === relay.id && !!now.term === !!relay.term; };
        const changed = () => {
          if (!ended) {
            cleanup();
            write('event: gone\ndata: {"changed":true}\n\n', true);
          }
          return false;
        };
        const check = () => !ended && (owned() || changed());
        const look = async () => {
          if (!scope) await A.look().catch(() => null);
          if (relay.term || (scope && track)) await refreshEngine();
          if (scope) assistantNow = await assistantInfo(scope);
          if (scope) for (const r of core.repos) if (!r.on) keptText(r.root); // a Settings save or a new repository: its line is read before the next proposed start
        };
        const refresh = async () => {
          await look();
          if (check()) { poll = setTimeout(refresh, 1000); poll.unref(); }
        };
        poll = setTimeout(refresh, 1000); poll.unref();
        const out = (p) => { if (!check()) return; write(`event: piece\ndata: ${JSON.stringify(p)}\n\n`); sent.set(p.id, Date.now()); };
        // A piece of an id goes at once when none went in the last 100 ms. Else it is held (the newest per id) and goes after 100 ms,
        // or at once and first when a piece of another id goes out: the page never shows a tool row above the message that came before it.
        const flush = () => { clearTimeout(timer); timer = null; const list = [...held.values()]; held.clear(); list.forEach(out); };
        const push = (p) => {
          if (!check()) return;
          if (held.has(p.id) || Date.now() - (sent.get(p.id) ?? -1e9) < 100) { held.set(p.id, p); timer ??= setTimeout(flush, 100); return; }
          flush();
          out(p);
        };
        // ready: the replay is over, so the page can put this chat in place of its saved copy. Once for a connection.
        const ready = () => {
          clearTimeout(quiet);
          // !heard: no line of this chat came, or only that its agent is gone. starting: a restarted relay sends its
          // history as new events, or the restart failed. Either way the stream lacks the chat, so the saved copy stays.
          if (caught || !heard || starting) return;
          flush();
          if (!check()) return;
          caught = true;
          write("event: ready\ndata: {}\n\n");
        };
        child.onLine((line) => {
          let ev; try { ev = JSON.parse(line); } catch { return; }
          if (ev.changed === true || (ev.kind === "track" && !ev.replay && ev.track !== at.track)) return changed();
          if (ev.kind !== "state" || ev.state !== "gone") heard = true;
          if (ev.kind === "state" && ev.state !== "gone") starting = ev.state === "starting"; // a gone keeps it: a failed restart
          if (!relay.term && ev.at * 1000 >= opened) ready(); // a relay sends its whole replay first
          pieces(state, ev, at).forEach(push);
          if (relay.term && ev.kind === "state") ready(); // a terminal's watch sends its state after its first read
          if (!caught && !ended) { clearTimeout(quiet); quiet = setTimeout(ready, ev.n < relay.seq ? 5000 : 1000); quiet.unref(); }
        });
        // The watch ends when the relay ends, and also when muster serve stops. Only a relay that is gone says gone: else the browser connects again by itself.
        child.onEnd(async () => {
          if (ended) return;
          clearTimeout(quiet); // no ready during the look, for a relay that may still run
          await look();
          if (!check()) return;
          const now = current();
          if (now.state === "gone" && !relay.term) pieces(state, { kind: "state", state: "gone", why: now.why }, at).forEach(push); // a relay that was killed sent no last state
          flush();
          if (ended) return;
          if (now.state === "gone") ready();
          cleanup();
          write(now.state === "gone" ? "event: gone\ndata: {}\n\n" : "", true);
        });
      } };
    }
    // A picture that a chat's log names. Threat: an agent, or a page elsewhere, gets a file that is no picture of this chat out of Home. Every refusal is the same answer.
    // It runs no command: the row and the relay's record are what Home already holds.
    if (method === "GET" && path === "/chat/image") {
      const notHere = { status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Not here." };
      const site = req.headers["sec-fetch-site"], f = query.get("f");
      if (site !== undefined && site !== "same-origin") return notHere;
      const { found, scope } = chatAt(query, "path");
      const chat = scope ? await assistantInfo(scope) : found && chatOf(found.row);
      if (!chat || query.get("chat") !== chat.id || f === null) return notHere;
      const tree = found?.row.item.path, { dir } = await pictures();
      const kept = typeof chat.pictures === "string" && basename(chat.pictures) === `pictures-${chat.id}` ? chat.pictures : null; // the engine's name for the relay's folder; any other value is ignored
      const picture = await read(isAbsolute(f) ? f : join(tree ?? dir, f), [tree, dir, kept].filter(Boolean));
      if (!picture) return notHere;
      return { status: 200, headers: { "content-type": picture.mime, "x-content-type-options": "nosniff", "content-disposition": "inline", "cross-origin-resource-policy": "same-origin" }, body: picture.data };
    }
    // An HTML mockup of a track, for the Design tab's frame. Threat: the agent that wrote it runs a script, a form or a link with Home's origin, which could tap Release now.
    // MOCKUP_CSP takes that away; the id must be one of a fresh list of the track's own worktree, so no path of the address is opened. Every refusal is the same answer.
    if (method === "GET" && path === "/mockup") {
      const refused = { status: 404, headers: { "content-type": "text/plain; charset=utf-8" }, body: "Not here." };
      const site = req.headers["sec-fetch-site"], f = query.get("f");
      if (site !== undefined && site !== "same-origin") return refused;
      const item = trackOf(hereOf(query), query.get("path"))?.row.item;
      if (!item || !f?.endsWith(".html") || !MOCK_ID.test(f) || !(await core.mockupList(item, item.on ?? null))?.includes(f)) return refused;
      const text = await A.readText(`${item.path}/docs/decisions/${f}`, item.on ?? null, MOCK_MAX).catch(() => null);
      if (text === null || Buffer.byteLength(text) > MOCK_MAX) return refused;
      return { status: 200, headers: { "content-type": "text/html; charset=utf-8", "x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin" }, body: text, csp: MOCKUP_CSP };
    }
    // A person's picture for a chat: raw bytes in, the id of a file in Home's own folder out. What names the chat is in the address, because the body is the picture.
    if (method === "POST" && path === "/chat/upload") {
      const answer = (value) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(value) }), no = (text) => answer({ ok: false, said: text });
      const card = query.get("card"), name = query.get("name") ?? "";
      if (card && !query.get("chat")) {
        await refreshEngine(true);
        if (!core.musterOf(null)?.runs.some((run) => run.card === card && run.kind === "full-access" && run.reply)) return no("That run cannot receive a reply.");
        return answer(await saved(req.body, "reply:" + card, name));
      }
      if (query.get("track")) await open(query);
      const { found, scope } = chatAt(query, "track");
      const chat = scope ? await assistantInfo(scope) : found && chatOf(found.row);
      if (!chat || query.get("chat") !== chat.id) return no("That chat is gone.");
      return answer(await saved(req.body, chat.id, name));
    }
    // Only documents already sent in this conversation can be previewed for sharing.
    if (method === "POST" && path === "/chat/preview") {
      if (form.get("track")) await open(form);
      const { scope } = chatAt(form, "track"), chat = scope && await assistantInfo(scope);
      const id = form.get("image"), { dir } = await pictures();
      if (!chat?.id || chat.id !== form.get("chat") || !(await sentFiles(dir, chat.id)).some((f) => f.id === id)) return missing("File unavailable.");
      const file = await attachment(dir, id, chat.id);
      if (!file?.text) return missing("File unavailable.");
      return { status: 200, headers: JSON_HEAD, body: JSON.stringify({ block: attachmentBlock(file.name, file.text) }) };
    }
    // A picture for a start, which has no chat to name. Not through act or guard: four pictures upload at once.
    if (method === "POST" && path === "/start/upload") return { status: 200, headers: JSON_HEAD, body: JSON.stringify(await saved(req.body)) };
    // Relay chat buttons bypass act so a slow Start work cannot refuse an Allow tap. An Assistant start uses the shared Start work action.
    // The relay is the server's own find (relayOf), never the form's. The form's chat (the relay the page was drawn for) is only compared with it:
    // a newer relay in the same worktree is another chat, and a tap meant for the old one runs nothing (#603).
    if (method === "POST" && CHAT[path]) {
      const json = wantsJson(req);
      const answer = (text, status = 200) => (json ? { status, headers: JSON_HEAD, body: JSON.stringify(text ? { ok: false, said: text, toast: toastOf({ refused: text }) } : { ok: true }) }
        : text ? (tell({ text, bad: true }), status === 200 ? back : { status, headers: { "content-type": "text/plain; charset=utf-8" }, body: text }) : back);
      const back = place.track ? go("/track", { repo: form.get("repo"), path: place.track, tab: "chat" }) : go("/assistant");
      if (place.track) await open(form);
      const { here, found, scope } = chatAt(form, "track");
      if (scope) {
        if (found) await refreshEngine(true);
        const relay = await assistantInfo(scope);
        if (relay.off) return answer(relay.off);
        const stale = () => form.get("chat") !== relay.id || chatAt(form, "track").scope !== scope;
        if (stale()) return answer("This chat changed since the page was drawn. Nothing ran. Look at it again.");
        const send = path === "/chat/send", retry = path === "/chat/retry-review";
        if (retry && (relay.review?.state !== "failed" || !relay.review.failure || form.get("failure") !== relay.review.failure)) return answer("This chat has no failed review to retry.");
        if (!send && !retry && path !== "/chat/answer" && !["/chat/stop", "/chat/unqueue", "/chat/decline"].includes(path)) return answer("That action is unavailable in Forge Assistant.", 400);
        if (sending.has(relay.id)) return answer("A message in this chat is still being sent.");
        sending.add(relay.id);
        let held = true;
        try {
          const token = send && form.has("offer") ? form.get("offer") : null; // Start on a proposed start, never a typed command
          const launch = token !== null && START_PREVIEW.exec(form.get("text") ?? "");
          if (token !== null && (!launch || !queueToken(token))) return answer("That start could not be read. Nothing started. Ask for it again.", 400);
          const offer = (how, link) => A.exec("muster", ["relay", "offer", relay.id, "--offer", token, "--how", how, ...(link ? ["--link", link] : [])]).catch(() => null);
          if (launch) {
            const [, access, name, brief] = launch, target = brief.trim().replaceAll("\r\n", "\n");
            if (!target) return answer("Name an issue, a draft or write a brief.");
            if (!core.loaded) await open(form);
            if (!core.loaded) return answer("Home is still loading.");
            const repos = core.repos.filter((r) => !r.on && sameRepo(r.data.nwo, name));
            if (repos.length !== 1) return answer(repos.length ? "More than one local checkout matches that repository." : "Choose a connected repository.");
            const start = new URLSearchParams({ repo: repos[0].root, way: access.toLowerCase() === "sandboxed" ? "sandboxed" : "full-access" });
            if (/^#\d+$/.test(target)) {
              const n = Number(target.slice(1));
              if (!Number.isSafeInteger(n) || n < 1) return answer("Choose a valid issue number.");
              start.set("from", "issue");
              start.set("issue", n);
            } else if (/^draft [^\s]+$/.test(target)) {
              start.set("draft", target.slice(6));
            } else {
              const [title, ...detail] = target.split("\n");
              start.set("title", title.trim());
              start.set("brief", detail.join("\n"));
            }
            if (start.has("draft") && form.has("image")) return answer("Draft starts cannot take files.");
            const selection = new URLSearchParams();
            for (const id of form.getAll("image")) selection.append("image", id);
            const shared = await attachmentsOf(selection, relay.id);
            if (shared.no) return answer(shared.no);
            if (shared.files.length) {
              const sent = await sentFiles((await pictures()).dir, relay.id);
              if (shared.files.some((f) => !sent.some((s) => s.id === f.id))) return answer("Share only files already sent to this chat.");
              start.set("brief", (start.get("brief") ?? "") + shared.text);
            }
            { // taken first, and only once: a second tab, a late tap or a crash of Home never starts it again
              const took = await offer("taken");
              if (!took) await offer("refused"); // no answer, so it may be taken: nothing starts here, and the card opens again
              if (took?.code !== 0) return answer(`Nothing started: ${(took?.stdout || took?.stderr || "").split("\n").find((l) => l.trim()) ?? "Forge Assistant did not answer. Ask for it again."}`);
              let stored;
              try { stored = JSON.parse(took.stdout); } catch { /* an older relay did not return the approved start */ }
              const loop = stored && !stored.access ? await loopText(repos[0].root) : null;
              const way = stored?.access ?? (wayOf(null, buildWith(loop ?? "")) === "sandboxed" ? "Sandboxed" : "Full access");
              if (stale() || stored?.offer !== token || stored.repo !== name || stored.brief !== target || way !== access) {
                await offer("refused");
                return answer("The proposed start changed. Nothing started. Ask for it again.");
              }
              sending.delete(relay.id); // the relay holds a second Start of this offer, so Send and Stop work while the agent opens
              held = false;
            }
            const r = await startWork(start, shared);
            const location = r.track ? trackHref(r.root, r.track) : go("/", { repo: repos[0].root }).headers.location;
            if (token) {
              const how = r.ok ? "started" : r.lost ? "lost" : "refused", link = r.ok ? location : null; // link: the card then leads to what started
              let told = await offer(how, link);
              if (how !== "refused") { // an end is safe to say twice. refused is not: a second tap may launch the offer now
                if (!told) told = await offer(how, link); // no answer
                if (link && told?.code === 2) await offer(how); // a muster that knows no --link (argparse exits 2): the end counts more than the link
              }
            }
            const said = r.lost ? `The start could not be confirmed. Check Home before trying again. ${r.text}` : r.chatText ?? r.text;
            if (!json) {
              tell({ text: said, bad: !r.ok });
              return back;
            }
            return { status: 200, headers: JSON_HEAD, body: JSON.stringify({ ok: r.ok, launch: true, said, location, ...(r.lost ? { lost: true } : {}) }) };
          }
          const { no, paths: pics, text: content, files } = send ? await attachmentsOf(form, relay.id) : { paths: [] };
          if (no) return answer(no);
          if (send) form.set("text", content);
          const a = CHAT[path](form, relay.id, pics);
          if (typeof a === "string") return answer(a, 400);
          if (a.empty) return answer("Not sent: the message is empty");
          if (path === "/chat/answer" && form.has("change")) {
            const picks = form.getAll("change"), selected = [];
            if (form.get("answer") !== "allow" || new Set(picks).size !== picks.length || picks.some((n) => !/^(?:[0-9]|1[0-9])$/.test(n))) return answer("Invalid issue selection.");
            const sent = await sentFiles((await pictures()).dir, relay.id);
            for (const n of picks) {
              const images = new URLSearchParams();
              for (const id of form.getAll("image" + n)) {
                if (!sent.some((f) => f.id === id && f.kind === "image")) return answer("Choose images already sent in this chat.");
                images.append("image", id);
              }
              const shared = await attachmentsOf(images, relay.id);
              if (shared.no) return answer(shared.no);
              selected.push([Number(n), shared.paths]);
            }
            a.args.push("--changes", JSON.stringify(selected));
          }
          if (stale()) return answer("This chat changed since the page was drawn. Nothing ran. Look at it again.");
          if (send || retry) {
            const opened = await assistantCommand(A.exec, "open", scope);
            if (opened.off) return answer(opened.off);
            if (found) await refreshEngine(true);
            if (stale()) return answer("This chat changed since the page was drawn. Nothing ran. Look at it again.");
          }
          const r = await A.exec("muster", a.args);
          if (send && !r.code && files.length) await Promise.allSettled(files.map(markSent)); // the send succeeded even if a file expired
          return answer(r.code === 0 ? "" : ((r.stdout || r.stderr || "").split("\n").find((l) => l.trim()) ?? "Forge Assistant refused, and gave no reason."));
        } finally { if (held) sending.delete(relay.id); }
      }
      if (path === "/chat/retry-review") return answer("This chat has no failed review to retry.");
      if (found && ["/chat/send", "/chat/force", "/chat/answer", "/chat/restart"].includes(path)) {
        const it = found.row.item, no = await core.checkWorktree({ root: it.root, path: it.path, branch: it.branch }, call);
        if (no) return answer(no);
      }
      const current = found && trackOf(here, found.row.item.path), relay = current && chatOf(current.row);
      if (assistantScope(current?.row)) return answer("This chat changed since the page was drawn. Nothing ran. Look at it again.");
      if (!relay) return answer("That chat is gone.");
      if (form.get("chat") !== relay.id) return answer("This chat changed since the page was drawn. Nothing ran. Look at it again.");
      const send = path === "/chat/send";
      if (send && sending.has(relay.id)) return answer("Not sent: the message before it is still being sent.");
      if (send) sending.add(relay.id);
      try {
      const { no, paths: pics, text: content } = send ? await attachmentsOf(form, relay.id) : { paths: [] };
      if (no) return answer(no);
      if (send) form.set("text", content);
      if (relay.term) { // a terminal chat: the engine's reply and interrupt, for this session only; the other chat routes are the relay's
        if (!["/chat/send", "/chat/stop"].includes(path)) return answer("This agent runs in a terminal. That action is for a session in Forge.", 400);
        const text = form.get("text") ?? "";
        if (send && !text.trim() && !pics.length) return answer("Not sent: the message is empty");
        const r = send ? await core.reply(relay.card, text, { on: null, call, session: relay.id, images: pics }) : await core.interrupt(relay.card, { on: null, call, session: relay.id });
        return answer(r.refused ?? (r.done.bad ? r.done.text : ""));
      }
      const a = CHAT[path](form, relay.id, pics);
      if (typeof a === "string") return answer(a, 400);
      if (a.empty) return answer("Not sent: the message is empty");
      if (a.ask && form.get("confirmed") !== "1") {
        const confirm = { text: a.ask, action: path, fields: { repo: form.get("repo") ?? "", ...place, tab: "chat", chat: relay.id, confirmed: "1" }, label: "End session" };
        return json ? { status: 200, headers: JSON_HEAD, body: JSON.stringify({ ok: false, confirm }) } : { status: 200, body: confirmPage({ ...confirm, back: back.headers.location }) };
      }
      const r = await A.exec("muster", [...a.args, "--track", current.row.item.path]);
      return answer(r.code === 0 ? "" : ((r.stdout || r.stderr || "").split("\n").find((l) => l.trim()) ?? "The session in Forge refused, and gave no reason."));
      } finally { if (send) sending.delete(relay.id); }
    }
    if (method === "POST" && path === "/pause") return act(async () => {
      await A.look();
      const here = hereOf(form), rowNow = () => trackOf(here, form.get("track"))?.row ?? null, was = rowNow();
      const p = await pickedOf(form, rootOf(was, here)); if (p.refused) return gone(p.refused);
      if (was && started(tapKey(was), "pause")) return gone("That was started already."); // the tap memory is web Home's own
      let row = null; // the loader core reads the engine first, then asks for the track: a run can own the worktree since the last read
      const r = await core.pause(() => { row = ownOff() ? null : rowNow(); return row?.item ?? null; }, { branch: form.get("branch") ?? "", agent: p.agent, model: p.model, loop: p.loop, script, on: null, call });
      if (r.refused) return gone(r.refused);
      if (!r.done.bad || r.done.uncertain) tapped(tapKey(row), "pause", r.done.opened); // the key of the row's next step: for a minute, Pause and the step stop each other. uncertain: the agent may run
      tell(r.done.bad ? { text: r.done.text, bad: true } : startedText(r.done.folder));
      return home;
    }, gone);
    const json = wantsJson(req), answer = (value) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(value) });
    if (method === "POST" && path === "/terminal") {
      const key = form.get("key"), track = form.get("track"), repo = form.get("repo"), id = JSON.stringify([repo, track, key]);
      if (openingShells.has(id)) return openingShells.get(id);
      const no = (why) => answer({ ok: false, why });
      const opening = act(async () => {
        await engineRead;
        const why = core.unread(null, await refreshEngine(true));
        if (why) return no(why);
        const it = trackOf(hereOf(form), track)?.row.item;
        if (!key || it?.root !== repo || (await terminalFor(A, it)).key !== key) return no("This track changed or is unavailable. Reopen it.");
        return answer(await openShell(A, it, key, terminalOrigins(readTerminal)));
      }, no).catch((e) => no(e.message)).finally(() => openingShells.delete(id));
      openingShells.set(id, opening);
      return opening;
    }
    if (method === "POST" && path === "/doc") return act(async () => {
      await A.look();
      // A refusal loses nothing: the app keeps its editor and shows the reason; a plain form post gets the reason as text.
      const no = (text) => (json ? answer({ ok: false, said: text }) : { status: 409, headers: { "content-type": "text/plain; charset=utf-8" }, body: text });
      const here = hereOf(form), found = trackOf(here, form.get("track"));
      if (!found) return no("That track is gone (paused, merged or removed). Nothing was saved.");
      const tab = form.get("tab"), text = (form.get("text") ?? "").replaceAll("\r\n", "\n"), base = (form.get("base") ?? "").replaceAll("\r\n", "\n"); // a browser sends a textarea's line ends as CRLF
      const r = !form.get("branch") || form.get("branch") !== found.row.item.branch ? { refused: "The branch changed or was not recorded. Nothing was saved. Copy your text and reopen the editor." } : Buffer.byteLength(text) > 1048576 || Buffer.byteLength(base) > 1048576 ? { refused: "The document and its original version must each be at most 1 MiB. Nothing was saved." } : await core.saveDoc(found.row.item, tab, text, base, { on: null, file: form.get("file") ?? "", script });
      const problem = r.refused ?? (r.done?.bad ? r.done.text : null);
      if (problem) return no(problem);
      core.force = true; try { await core.trackDetail(found.row.item, tab); } finally { core.force = false; }
      if (json) return answer({ ok: true, location: home.headers.location, said: r.done.text }); // its message travels in the answer: `said` stays as it was
      tell({ text: r.done.text, bad: r.done.bad });
      return home;
    }, (text) => (json ? answer({ ok: false, said: text }) : gone(text)));
    if (method === "GET" && path === "/api/update") return { status: 200, headers: JSON_HEAD, body: JSON.stringify(update ? update.state() : { boot: null, off: "This Home cannot update itself.", run: null }) };
    if (method === "POST" && path === "/update") {
      const says = (body) => ({ status: 200, headers: JSON_HEAD, body: JSON.stringify(body) }), no = (said) => says({ ok: false, said }), what = form.get("act");
      if (!update) return no("This Home cannot update itself.");
      if (what === "check") return update.check().then((check) => says({ ok: true, check }), (e) => no(e.message));
      if (what !== "update" && what !== "restart") return no("Nothing ran.");
      if (update.state().off) return no(update.state().off);
      const boot = update.state().boot; // the server that does the work: a page may still know an earlier one
      if (update.running()) return says({ ok: true, boot }); // a second tap, or another device: the same work
      if (busy) return no("Another action is running. Wait, then try again.");
      busy = true;
      update.start(what === "update", restartGate);
      return says({ ok: true, boot });
    }
    if (method === "POST" && path === "/refresh") return act(async () => {
      const here = hereOf(form);
      core.force = true;
      readMachines(true).catch(() => {});
      await refresh(here);
      if (core.force) await refresh(here);
      const it = trackOf(here, place.track)?.row.item;
      if (it) { core.force = true; try { await core.trackDetail(it, place.tab); } finally { core.force = false; } } // the Track page's open tab has its own reads
      return home;
    }, gone);
    if (method === "POST" && path === "/answer") return guard(path, form.get("id"), async () => {
      const what = form.get("act");
      let input; // the answer as the form gives it for the request of now: the loader core reads the engine first when the tap is a confirmed yes
      const shape = (q) => (input = what === "allow" ? { allow: true } : what === "deny" ? { deny: true, message: form.get("message") ?? "" }
        : form.has("text") ? { text: form.get("text") } : form.has("pick") ? { picks: [form.get("pick")] }
        : { picks: q.questions.map((x, i) => (x.multi ? form.getAll("q" + i) : form.get("q" + i))) });
      const r = await core.answer(form.get("id"), shape, { on: null, call, confirmed: form.get("confirmed"), code: form.get("code") });
      if (r.refused) return gone(r.refused);
      if (r.confirm) {
        // The confirm page sends back the token of what it asked about: a yes counts only for that. A request that changed since is asked again, or runs nothing.
        const named = form.has("pick") ? [["pick", input.picks[0]]] : input.picks.map((p, i) => ["q" + i, p]);
        const fields = { id: form.get("id"), repo: form.get("repo") ?? "", ...place, ...Object.fromEntries(named.filter(([, v]) => v != null)), confirmed: r.confirm.token };
        return asks({ text: r.confirm.again ? `This request changed. Nothing ran yet. ${r.confirm.text}` : r.confirm.text, action: "/answer", fields, label: r.confirm.label, code: r.confirm.code === true });
      }
      tell(r.done);
      return home;
    }, gone);
    if (method === "POST" && path === "/reply") return guard(path, form.get("card"), async () => {
      const expectAsk = form.get("expectAsk");
      if (expectAsk === null) return gone("The Reply form changed. Load the page again.");
      const choices = [...form].filter(([name]) => /^q[0-9]+$/.test(name));
      const card = form.get("card");
      const { no, paths, text } = await attachmentsOf(form, "reply:" + card);
      if (no) return gone(no);
      if (choices.length && paths.length) return gone("Send files with a free reply.");
      const r = await core.reply(card, text, { on: null, call, expectAsk, choices, images: paths });
      if (r.refused) return gone(r.refused);
      tell(r.done);
      return home;
    }, gone);
    if (method === "POST" && path === "/approve") return guard(path, form.get("card"), async () => {
      const how = form.get("act");
      const expect = form.get("expect") ?? "";
      const r = await core.approve(form.get("card"), how === "allow" ? { expect, allow: true } : how === "deny" ? { expect, deny: true, message: form.get("message") ?? "" } : { expect }, { on: null, call });
      if (r.refused) return gone(r.refused);
      tell(r.done);
      return home;
    }, gone);
    if (method === "POST" && path === "/archive") return guard(path, form.get("card"), async () => {
      const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && archivable(r.item.run, r.item.requests ?? []));
      if (!row) return gone("That run cannot be archived now.");
      const r = await core.archive(row.run.card, { on: null, call, confirmed: form.get("confirmed") });
      if (r.refused) return gone(r.refused);
      if (r.confirm) return asks({ text: r.confirm.text, action: "/archive", fields: { card: row.run.card, repo: form.get("repo") ?? "", ...place, confirmed: r.confirm.token }, label: "Archive" });
      if (r.done.text) tell(r.done);
      return home;
    }, gone);
    if (method === "POST" && path === "/stop") return guard(path, form.get("card"), async () => {
      const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && stoppable(r.run));
      if (!row) return gone("That run cannot be stopped now.");
      const r = await core.stop(row.run.card, { on: null, call, confirmed: form.get("confirmed"), label: form.get("label") });
      if (r.refused) return gone(r.refused);
      if (r.confirm) return asks({ text: r.confirm.text, action: "/stop", fields: { card: row.run.card, repo: form.get("repo") ?? "", ...place, label: r.confirm.label, confirmed: r.confirm.token }, label: r.confirm.label });
      tell(r.done);
      return home;
    }, gone);
    // Done on a Make it live row: asks first, no release code (it moves no branch). The row is found again in the server's own rows.
    if (method === "POST" && path === "/activated") return guard(path, form.get("card"), async () => {
      const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.item?.problem?.run && r.item.problem.card === form.get("card"));
      if (!row) return gone(ACTIVATED.refused);
      const r = await core.activated(row.item.problem.card, { on: null, call, confirmed: form.get("confirmed") });
      if (r.refused) return gone(r.refused);
      if (r.confirm) return asks({ text: r.confirm.text, action: "/activated", fields: { card: row.item.problem.card, repo: form.get("repo") ?? "", ...place, confirmed: r.confirm.token }, label: r.confirm.label });
      if (r.done.bad) tell(r.done);
      return home;
    }, gone);
    // Try again on a run whose launch failed: no confirm (a retry removes nothing) and no release code (it moves no deploy branch). The card is found again in the server's own rows.
    // Not through act: a launch can take minutes, and its busy flag would refuse another start for that time.
    // retrying holds the cards whose launch runs now, so a second tap on the same run starts nothing; the engine's launch lock is behind it.
    if (method === "POST" && path === "/retry") {
      const row = core.homeLanes(hereOf(form)).lanes.flatMap((l) => l.rows).find((r) => r.run?.card === form.get("card") && retryable(r.item.run, r.item.requests ?? []));
      if (!row) return gone(RETRY.refused);
      if (retrying.has(row.run.card)) return gone(RETRY.running);
      retrying.add(row.run.card);
      try { const r = await core.retry(row.run.card, { on: null, call }); if (r.refused) return gone(r.refused); tell(r.done); return home; }
      finally { retrying.delete(row.run.card); }
    }
    if (method === "POST" && path === "/focus") return guard(path, form.get("key"), async () => {
      await A.look();
      const here = hereOf(form), key = form.get("key"), agents = A.agents(null);
      for (const lane of core.homeLanes(here).lanes) {
        const row = lane.rows.find((x) => x.key === key);
        if (!row || actOf(lane, row, { here, up: A.up(), tab: tabOff(lane, row, here, agents), agents })?.post !== "/focus") continue;
        const agent = agentOf(row, rowAction(lane, row, here).step, agents);
        try { await A.focus(agent.address, agent.mux); } catch (e) { return gone(`The tab did not open: ${e?.message ?? e}`); }
        return home;
      }
      return gone("That row has no agent tab now. Nothing ran.");
    }, gone);
    if (method === "POST" && path === "/next") return act(async () => {
      await A.look();
      const here = hereOf(form), key = form.get("key"), label = form.get("step") ?? "";
      const p = await pickedOf(form, rootOf(core.homeLanes(here).lanes.flatMap((l) => l.rows).find((x) => x.key === key), here)); if (p.refused) return gone(p.refused);
      let at = null; // the row with that key, when web Home still draws a post for that button, or for another one when the row has this one no more (the step says what changed): the multiplexer answers, and no tap is remembered for it
      const find = () => {
        for (const lane of core.homeLanes(here).lanes) { const row = lane.rows.find((x) => x.key === key); if (row) { const acts = rowActs(lane, row, here), own = acts.find((a) => a.label === label); at = (own ? own.post === "/next" : acts.some((a) => a.post === "/next")) ? { lane, row } : null; return at; } }
        return null;
      };
      const r = await core.step(find, { label, confirmed: form.get("confirmed"), branch: form.get("branch") ?? "", waiting: form.get("waiting") === "1", agent: p.agent, model: p.model, loop: p.loop, on: null, call, script });
      if (r.refused) return gone(r.refused);
      if (r.confirm) return asks({ text: `${at.row.title}: Remove worktree ${at.row.item.path}? ${r.confirm.waiting ? "Its agent has a question. " : ""}${REMOVE_WARNING}`,
        action: "/next", fields: { key, repo: form.get("repo") ?? "", branch: form.get("branch") ?? "", step: label, ...place, ...(r.confirm.waiting ? { waiting: "1" } : {}), confirmed: r.confirm.token }, label });
      if (r.done.bad) { if (r.done.uncertain) tapped(tapKey(at.row), label); tell({ text: r.done.text, bad: true }); return home; }
      if (r.done.text) { await Promise.all([rereadEngine(), fresh(here)]); tell(r.done); return home; } // Home did the step itself (Remove worktree)
      tapped(tapKey(at.row), label, r.done.opened);
      await fresh(here);
      tell(startedText(r.done.folder)); // after the read: a read that failed says so in the same place, and the agent did start
      return home;
    }, gone);
    // Many finished worktrees at once, from the list on Done this week. Each track is the key and the branch that the page showed: a check, never a path that runs.
    if (method === "POST" && path === "/remove-worktrees") return act(async () => {
      const here = hereOf(form), picked = new Map();
      for (const text of form.getAll("track")) {
        let one = null; try { one = JSON.parse(text); } catch { /* not ours */ }
        if (!Array.isArray(one) || one.length !== 3 || typeof one[0] !== "string" || typeof one[1] !== "string" || typeof one[2] !== "boolean") return gone("That list could not be read. Nothing ran.");
        picked.set(one[0], { key: one[0], branch: one[1], waiting: one[2] });
      }
      if (!picked.size) return gone("No worktree is ticked. Nothing ran.");
      if (picked.size > 200) return gone("That is more than 200 worktrees. Nothing ran.");
      const find = (key) => { for (const lane of core.homeLanes(here).lanes) { const row = lane.key === "done" ? lane.rows.find((x) => x.key === key) : null; if (row) return { lane, row }; } return null; };
      const r = await core.removeMany(find, [...picked.values()], { on: null, call, look: () => A.look() });
      if (r.refused) return gone(r.refused);
      await Promise.all([rereadEngine(), fresh(here)]); // the engine too: its last read still has the worktrees
      const n = r.removed, k = r.kept.length;
      tell({ title: (n ? `${n} worktree${n === 1 ? "" : "s"} removed.` : "No worktree was removed.") + (n && k ? ` ${k} ${k === 1 ? "was" : "were"} kept.` : ""), text: [...r.kept, ...r.left].join("\n"), bad: !n, part: k + r.left.length > 0 });
      return home;
    }, gone);
    // A refused start. The app keeps its form. A form posted with no JSON header (an old page that was left open) goes back to Start with its values in the address, and the app draws them.
    const back = (text, field) => {
      tell({ text, bad: true, field });
      if (json) return { status: 200, body: "" }; // the app keeps its form as it is: asJson sends the reason alone
      const { brief = "", image, ...sent } = Object.fromEntries(form); // no image in the address: a repeated field would keep only its last value
      return go("/start", encodeURIComponent(brief).length > 8000 ? sent : { ...sent, brief }); // Node refuses an address near 16 KB (431): then the reason shows and the brief is gone
    };
    const no = json ? back : gone; // a refusal that leads the page Home: the app's form gets the reason
    if (method === "POST" && path === "/start") {
      const r = await startWork(form);
      if (r.ok) {
        tell({ text: r.text, bad: false });
        return go("/", { repo: r.root });
      }
      if (!json && r.field === "repo") return go("/start");
      return (r.leave ? no : back)(r.text, r.field);
    }
    return { status: 404, body: link("/", "Home") };
  };
}

const MAX_BODY = 64 * 1024, MAX_DOC_BODY = 20 * 1024 * 1024;
const UPLOADS = ["/chat/upload", "/start/upload"]; // their body is a picture's bytes
const maxBody = (path) => (path === "/doc" ? MAX_DOC_BODY : UPLOADS.includes(path) ? MAX_PICTURE : MAX_BODY);

function handler(app, opts) {
  return async (request, response) => {
    const csp = opts.release ? RELEASE_CSP : CSP;
    const send = (status, headers, body, own) => { response.writeHead(status, { "content-type": "text/html; charset=utf-8", ...headers, "cache-control": "no-store", "content-security-policy": opts.release ? RELEASE_CSP : own ?? CSP }); response.end(body); };
    let url;
    try { url = new URL(request.url, "http://x"); } catch { return send(400, { "content-type": "text/plain; charset=utf-8" }, "Bad address."); }
    const req = { method: request.method, path: url.pathname, query: url.searchParams, form: new URLSearchParams(""), headers: request.headers, release: opts.release === true, gone: () => response.destroyed };
    const no = gate(req, opts);
    if (no) return send(no.status, { "content-type": "text/plain; charset=utf-8" }, no.body);
    // a local server's gate has checked that the host is its own name: 127.0.0.1 or localhost
    req.other = opts.tailnet ? opts.other : `http://${String(request.headers.host ?? "").split(":")[0]}:${opts.otherPort}`;
    if (req.method === "POST") {
      const chunks = []; let size = 0;
      try {
        for await (const c of request.iterator({ destroyOnReturn: false })) {
          size += c.length;
          if (size > maxBody(req.path)) { send(413, { "content-type": "text/plain; charset=utf-8", connection: "close" }, "Too large."); request.resume(); return; }
          chunks.push(c);
        }
      } catch { return; }
      const body = Buffer.concat(chunks);
      if (UPLOADS.includes(req.path)) req.body = body; // a picture is bytes, not a form
      else req.form = new URLSearchParams(body.toString("utf8"));
    }
    try {
      const r = await app(req);
      if (r.stream) {
        response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store", "content-security-policy": csp });
        response.flushHeaders();
        const closers = [], closeAll = () => closers.splice(0).forEach((fn) => fn());
        response.on("close", closeAll);
        try { r.stream((text, end = false) => { if (!response.writableEnded) { response.write(text); if (end) response.end(); } }, (fn) => closers.push(fn), () => response.destroyed); }
        catch { return response.end(); } // the head is out: send() would throw; ending the answer runs the close handlers
        if (response.destroyed) closeAll(); // the reader left while the app worked: its close event came before the listener
        return;
      }
      send(r.status, r.headers ?? {}, r.body ?? "", r.csp);
    } catch (e) { send(500, {}, esc(e?.message ?? e)); }
  };
}

const listen = (server, port) => new Promise((resolve, reject) => { server.once("error", reject); server.listen(port, "127.0.0.1", () => resolve(server.address().port)); });

// The multiplexer files. The first one's place is the default an agent opens in: what a start that names no place, the row's next step, Pause and a conflict agent use. The others list their agents too, Start work can name a place (how), and muster's setting picks the file of the Terminal place (pickTerminal).
export function muxes(multiplexer, exec, env) {
  if (multiplexer !== undefined && multiplexer !== "herdr-app" && multiplexer !== "relay") throw new Error("--multiplexer is herdr-app or relay");
  const app = herdrApp(exec, env), relay = relayMux(exec), others = [rexMux, tmuxMux, orcaMux, herdrMux].map((make) => make(exec, env));
  return multiplexer === "relay" ? [relay, app, ...others] : [app, relay, ...others];
}

// --link <name>=<address>, any number of times: the other machines' web Homes, shown in Home's bar, and their rows shown in Home (machines.js). Throws on a value that is not a name and an http(s) address.
export function linksOf(argv) {
  const out = [];
  argv.forEach((a, i) => {
    if (a !== "--link") return;
    const v = argv[i + 1] ?? "", at = v.indexOf("="), name = v.slice(0, Math.max(0, at)), url = v.slice(at + 1);
    let ok = false;
    try { const u = new URL(url); ok = /^[A-Za-z0-9._-]+$/.test(name) && !/\s/.test(url) && ["http:", "https:"].includes(u.protocol) && !u.username && !u.password; } catch { /* not an address */ } // no user name or password: the address is drawn into the page. scripts/install-home.sh runs this function on each --link, so it is the one rule
    if (!ok) throw new Error("--link is <name>=<http or https address>");
    out.push({ name, url });
  });
  return out;
}

export async function serve({ port, allow = [], origin, app, multiplexer, links = [], name = "", push = null }) {
  if (!app) {
    if (allow.length) try { push = makePush({ dir: join(homedir(), ".forge/push"), origin, waiting: waitingOf(run) }); } catch (e) { process.stderr.write(`Notifications are off: ${e.message}\n`); push = { origin: null, start() {}, stop() {} }; } // Settings says it: no key
    uploadsDir().then(({ dir }) => dir && sweep(dir)).catch(() => {}); // old pictures go; a failure stops nothing
    const A = nodeAdapter({ muxes: muxes(multiplexer, run, process.env) }); const core = createLoader(A);
    await pickTerminal(A); // before the first request, so none opens an agent in the wrong program
    app = createApp({ core, A, readTerminal: () => readFileSync(join(homedir(), ".forge/person-terminal"), "utf8"), script: fileURLToPath(new URL("../hooks/dev-loop.sh", import.meta.url)), push, watch: (o) => follow({ ...o, events: A.events }), links, service: { port, allow, name: origin ? new URL(origin).hostname : name, multiplexer: multiplexer ?? "herdr-app" }, update: makeUpdate({ exec: run }) });
  }
  const local = { tailnet: false, allow: [], names: [], origins: [], release: false };
  const servers = [http.createServer(handler(app, local))];
  const up = (s, at) => listen(s, at).catch((e) => { servers.forEach((x) => x.close()); throw e; }); // one port in use: none stays open
  const p = await up(servers[0], port);
  local.names.push(`127.0.0.1:${p}`, `localhost:${p}`);
  local.origins.push(`http://127.0.0.1:${p}`, `http://localhost:${p}`);
  const list = allow.map((x) => x.trim().toLowerCase());
  if (allow.length) {
    const s = http.createServer(handler(app, { tailnet: true, allow: list, names: [], origins: [origin], other: otherOrigin(origin, 2) }));
    servers.push(s);
    await up(s, port === 0 ? 0 : port + 1);
  }
  const rel = { tailnet: false, allow: [], names: [], origins: [], release: true, otherPort: p };
  const release = [http.createServer(handler(app, rel))];
  servers.push(release[0]);
  const rp = await up(release[0], port === 0 ? 0 : port + 2);
  rel.names.push(`127.0.0.1:${rp}`, `localhost:${rp}`);
  rel.origins.push(`http://127.0.0.1:${rp}`, `http://localhost:${rp}`);
  local.otherPort = rp;
  if (allow.length) {
    const s = http.createServer(handler(app, { tailnet: true, allow: list, names: [], origins: [otherOrigin(origin, 2)], release: true, other: origin }));
    release.push(s); servers.push(s);
    await up(s, port === 0 ? 0 : port + 3);
  }
  push?.start();
  const close = () => (push?.stop(), Promise.all(servers.map((s) => new Promise((r) => { s.close(() => r()); s.closeAllConnections?.(); }))));
  return { servers, release, close };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const argv = startedByLaunchd() ? (await installedArgs(run, process.env.HOME)).slice(2) : process.argv.slice(2), arg = (name) => { const i = argv.indexOf(name); return i < 0 ? undefined : argv[i + 1]; };
  const fail = (text) => { process.stderr.write(text + "\n"); process.exit(2); };
  const portText = arg("--port") ?? "8801", port = Number(portText);
  if (!/^\d+$/.test(portText) || port < 1 || port > 65532) fail("--port must be 1 to 65532");
  const allow = (arg("--allow") ?? "").split(",").map((s) => s.trim()).filter(Boolean), origin = arg("--origin");
  if (allow.length && !origin) fail("--origin is required with --allow");
  if (allow.length) try { otherOrigin(origin, 2); } catch (e) { fail(e.message); }
  const multiplexer = arg("--multiplexer");
  try { muxes(multiplexer, run, process.env); } catch (e) { fail(e.message); }
  let links;
  try { links = linksOf(argv); } catch (e) { fail(e.message); }
  let s;
  try { s = await serve({ port, allow, origin, multiplexer, links, name: arg("--name") }); } catch (e) { fail("web Home could not listen: " + e.message); }
  process.stdout.write(`Web Home on http://127.0.0.1:${s.servers[0].address().port}${allow.length ? ` and the tailnet port ${s.servers[1].address().port}` : ""}; Release and Roll back on port ${s.release[0].address().port}${allow.length ? ` and the tailnet port ${s.release[1].address().port}` : ""}\n`);
}
